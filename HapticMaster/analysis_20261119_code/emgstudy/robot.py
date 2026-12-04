"""The robot's side, per sample of its log (plan 4.6; symbols of Annex A 5.0).

| Symbol | Meaning                                                              | From                              |
| w      | time weight: the time to the next sample, at most 5 ms               | time_s, on the whole file         |
| theta  | the place around the pipe, deg, 0 at its middle, positive up         | atan2(pos_z, pos_x + 0.124 m)     |
| n      | the true surface direction, out of the surface                       | known_x, known_y, known_z         |
| e      | the angle between the guess and the true direction, deg              | guess_err_deg                     |
| N      | the contact force: k_s z - c_s (v . n), never below 0                | contact_N (= k_s z), vel, known   |
| a      | the hand's press along the true direction, with its sign: -F_h . n   | force, known                      |
| F_t    | the hand's force along the surface: F_h + a n                        |                                   |
| f_par  | its part along the motion: F_t . t, t the unit of v - (v . n) n      |                                   |
| P_out  | the robot's press that went out: g_wall x p_r                        | g_wall, p_r                       |
| H      | the help is fully on: touch_used 1 and g, help_k, end_ramp, g_wall each at 0.999 or more               |
"""
from __future__ import annotations

import numpy as np
from scipy.signal import find_peaks

from . import settings as S


def time_weights(t):
    """4.6: the time to the next sample, at most 5 ms, taken on the whole file. The last sample has no next one: 0."""
    w = np.zeros(len(t))
    if len(t) > 1:
        w[:-1] = np.clip(np.diff(t), 0.0, S.W_CAP_S)
    return w


def turning_points(t, x, t_from, t_to, stand_out):
    """4.6: the highest and lowest points of x that stand out by more than stand_out, looked for on a 10 ms grid inside
    the phase (walkthrough/make_figs.py, stroke_direction). Returns (the times of the turns with t_from and t_to at the
    two ends, the direction of each stretch between them: +1 rising, -1 falling, 0 flat)."""
    if t_to - t_from <= 2 * S.TURN_GRID_S or len(t) < 2:
        return np.array([t_from, t_to]), np.array([0])
    grid = np.arange(t_from, t_to, S.TURN_GRID_S)
    xg = np.interp(grid, t, x)
    hi, _ = find_peaks(xg, prominence=stand_out)
    lo, _ = find_peaks(-xg, prominence=stand_out)
    turns = np.concatenate([[t_from], np.sort(np.concatenate([grid[hi], grid[lo]])), [t_to]])
    return turns, np.sign(np.diff(np.interp(turns, t, x))).astype(int)


def derive(tab):
    """Everything the checks and the muscle numbers need from one robot log (files.read_robot's dict).
    Returns a dict of arrays, one value per sample, plus "strokes": per strip phase the turning points and directions."""
    t = tab["time_s"]
    n = np.column_stack([tab["known_x"], tab["known_y"], tab["known_z"]])
    v = np.column_stack([tab["vel_x"], tab["vel_y"], tab["vel_z"]])
    F = np.column_stack([tab["force_x"], tab["force_y"], tab["force_z"]])
    vn = np.einsum("ij,ij->i", v, n)
    v_tan = v - vn[:, None] * n
    slide = np.linalg.norm(v_tan, axis=1)                     # the true speed along the surface
    with np.errstate(invalid="ignore", divide="ignore"):
        t_hat = np.where(slide[:, None] > 0, v_tan / slide[:, None], 0.0)
    a = -np.einsum("ij,ij->i", F, n)
    F_t = F + a[:, None] * n
    N = np.where(tab["contact_N"] > 0, np.maximum(tab["contact_N"] - S.C_S * vn, 0.0), 0.0)
    theta = np.degrees(np.arctan2(tab["pos_z"], tab["pos_x"] - S.PIPE_AXIS_X))
    phase = np.rint(tab["phase"]).astype(int)
    out = {
        "t": t, "w": time_weights(t), "phase": phase, "theta": theta, "y": tab["pos_y"],
        "on_pipe": tab["contact_N"] >= S.ON_PIPE_N, "contact_N": tab["contact_N"], "N": N,
        "speed": np.linalg.norm(v, axis=1), "slide": slide, "a": a, "push": np.linalg.norm(F_t, axis=1),
        "f_par": np.einsum("ij,ij->i", F_t, t_hat), "e": tab["guess_err_deg"], "c_err": tab["c_err_deg"],
        "P_out": tab["g_wall"] * tab["p_r"], "p_h": tab["p_h"], "p_r": tab["p_r"], "f_d": tab["f_d"],
        "v_theta": -tab["vel_x"] * np.sin(np.radians(theta)) + tab["vel_z"] * np.cos(np.radians(theta)),
        "H": (tab["touch_used"] >= 0.5) & (tab["g"] >= S.FULL) & (tab["help_k"] >= S.FULL)
             & (tab["end_ramp"] >= S.FULL) & (tab["g_wall"] >= S.FULL),
        "whole": (tab["pipe_on"] >= 0.5) & (tab["read_ok"] >= 0.5),
        "stray_along": -(tab["g_wall"] * tab["p_r"]) * np.einsum(
            "ij,ij->i", np.column_stack([tab["guess_x"], tab["guess_y"], tab["guess_z"]]), t_hat),   # -P_out (n_hat . t)
        "stroke_help": np.linalg.norm(np.column_stack([tab["stroke_x"], tab["stroke_y"], tab["stroke_z"]]), axis=1),
        "v_y": tab["vel_y"],
        "n_z": n[:, 2],        # 7.2: W n_z is the weight's own push into the pipe (plus at the top, minus low on the pipe)
    }
    for name in ("holding", "after_trust", "guard", "touch_used", "g", "help_k", "end_ramp", "g_wall", "stroke_on",
                 "fade", "sigma_s", "guard_fired", "gap_ms", "read_ok", "weight_N"):
        out[name] = tab[name]
    # strokes: per strip the turning points, and for every sample its stroke number and direction
    out["direction"] = np.zeros(len(t), int)
    out["stroke"] = np.full(len(t), -1, int)
    out["strokes"] = {}
    count = 0
    for ph, series, stand_out in ((S.PHASE_SIDE, out["y"], S.TURN_M), (S.PHASE_UPDOWN, theta, S.TURN_DEG)):
        m = phase == ph
        if m.sum() < 2:
            continue
        t_from, t_to = float(t[m][0]), float(t[m][-1])
        turns, dirs = turning_points(t, series, t_from, t_to, stand_out)
        seg = np.clip(np.searchsorted(turns, t[m], side="right") - 1, 0, len(dirs) - 1)
        out["direction"][m] = dirs[seg]
        out["stroke"][m] = count + seg
        count += len(dirs)
        out["strokes"][ph] = {"turns": turns, "dirs": dirs}
    return out


def strip_rows(d, phases=(S.PHASE_SIDE, S.PHASE_UPDOWN)):
    """Annex A 5.0: the rows the checks use: the strip phases, the pipe switched on, the reading whole."""
    return np.isin(d["phase"], phases) & d["whole"]


def last_at_or_before(t_robot, t):
    """For every moment t the number of the last robot sample at or before it (-1 when there is none)."""
    return np.searchsorted(t_robot, t, side="right") - 1


def wshare(w, cond, base):
    """A share by time: the sum of w where cond holds, over the sum of w of the set. NaN for an empty set."""
    tot = float(w[base].sum())
    return float(w[base & cond].sum() / tot) if tot > 0 else float("nan")


def wmean(w, x, base):
    tot = float(w[base].sum())
    return float((w[base] * x[base]).sum() / tot) if tot > 0 else float("nan")


def wrms(w, x, base):
    tot = float(w[base].sum())
    return float(np.sqrt((w[base] * x[base] ** 2).sum() / tot)) if tot > 0 else float("nan")


def wquantile(w, x, base, q):
    """A percentile weighted by time (Annex A 5.0: medians are weighted the same way)."""
    xs, ws = x[base], w[base]
    ok = np.isfinite(xs) & (ws > 0)
    xs, ws = xs[ok], ws[ok]
    if len(xs) == 0:
        return float("nan")
    order = np.argsort(xs)
    xs, ws = xs[order], ws[order]
    c = np.cumsum(ws) - 0.5 * ws
    return float(np.interp(q * ws.sum(), c, xs))
