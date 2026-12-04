"""Putting the two recordings on one clock (plan 4.2).

A small board sends an irregular on/off pattern to both recorders. Each recorder's time is fitted against the
pattern's step number with a straight line:

    muscle recorder:  sample = a_e + b_e x step
    robot:            time_s = a_r + b_r x step

The code follows the session program's own matcher (study/lamps.py, _match and _sync_core) and emg/sync_align.py;
where the two differ, lamps.py decides. One thing is added here and not in those tools: 8.5 ms is taken off the
robot's side.
"""
from __future__ import annotations

import numpy as np

from . import settings as S


class SyncFailure(ValueError):
    """The sync fails (4.2): a recorder shows fewer than 20 steps up, or fewer than half of them match."""


def prbs15(n, seed=S.PRBS_SEED):
    """The board's pattern: a 15-bit shift register, taps 14 and 13 (emg/sync_align.py)."""
    out = np.empty(n, dtype=np.int8)
    s = seed
    for i in range(n):
        nb = ((s >> 14) & 1) ^ ((s >> 13) & 1)
        s = ((s << 1) | nb) & 0x7FFF
        out[i] = nb
    return out


def board_steps_up(t_pc, tick, level):
    """The steps up of the board's own log: (step numbers, rough wall-clock times). The levels must equal the pattern
    made again from its start value (lamps.py tries a shift of one, then none)."""
    seq = prbs15(int(tick.max()) + 2)
    for shift in (1, 0):
        if np.array_equal(seq[tick - shift], level):
            break
    else:
        raise SyncFailure("the board's log does not match the pattern made again from its start value")
    lv = seq[tick - shift]
    up = np.concatenate([[False], (lv[1:] == 1) & (lv[:-1] == 0) & (np.diff(tick) == 1)])
    return tick[up], t_pc[up]


def trigger_bit(raw):
    """The bit of the trigger channel that changes most often (sync_align.read_emg)."""
    best_bit, best = None, 0
    for bit in range(16):
        b = (raw >> bit) & 1
        tr = int(np.abs(np.diff(b)).sum()) if len(b) > 1 else 0
        if tr > best:
            best_bit, best = bit, tr
    if best_bit is None:
        return np.zeros(len(raw), np.int8)
    return ((raw >> best_bit) & 1).astype(np.int8)


def steps_up_bits(bits):
    """Muscle recorder: where the trigger bit goes from 0 to 1; the step is put half a sample before the first high one."""
    return np.flatnonzero(np.diff(bits.astype(np.int8)) == 1) + 1 - 0.5


def steps_up_analog(t, v):
    """Robot: where pot1 crosses half way between its low and high level (1st and 99th percentile), timed between two
    readings. Returns (times, low, high)."""
    ok = np.isfinite(v)
    t, v = t[ok], v[ok]
    lo, hi = np.percentile(v, 1), np.percentile(v, 99)
    th = 0.5 * (lo + hi)
    above = v > th
    idx = np.flatnonzero((~above[:-1]) & above[1:]) + 1
    t0, t1, v0, v1 = t[idx - 1], t[idx], v[idx - 1], v[idx]
    frac = (th - v0) / np.where(v1 - v0 == 0, 1e-9, v1 - v0)
    return t0 + frac * (t1 - t0), float(lo), float(hi)


def match_edges(edge_pc, chip_pc, chip_ids, scan=S.MATCH_SCAN_S, step=S.MATCH_SCAN_STEP_S, tol=S.MATCH_WINDOW_S):
    """sync_align.match_edges: the shift of the rough times at which most steps land on a step up of the board."""
    chip_pc = np.asarray(chip_pc)
    best = (-1, 0.0)
    for off in np.arange(-scan, scan + step, step):
        j = np.clip(np.searchsorted(chip_pc, edge_pc + off), 1, len(chip_pc) - 1)
        d = np.minimum(np.abs(chip_pc[j] - (edge_pc + off)), np.abs(chip_pc[j - 1] - (edge_pc + off)))
        n = int((d < tol).sum())
        if n > best[0]:
            best = (n, off)
    n_best, off = best
    j = np.clip(np.searchsorted(chip_pc, edge_pc + off), 1, len(chip_pc) - 1)
    dj, djm = np.abs(chip_pc[j] - (edge_pc + off)), np.abs(chip_pc[j - 1] - (edge_pc + off))
    pick = np.where(dj < djm, j, j - 1)
    ok = np.minimum(dj, djm) < tol
    return off, n_best, chip_ids[pick[ok]], np.flatnonzero(ok)


def robust_line(x, y):
    """sync_align.robust_line: least squares; steps further than 3 standard deviations from the line are dropped from
    the fit. Returns (a, b, residuals of all, the mask of the steps kept)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    mask = np.ones(len(x), bool)
    for _ in range(3):
        A = np.vstack([np.ones(mask.sum()), x[mask]]).T
        (a, b), *_ = np.linalg.lstsq(A, y[mask], rcond=None)
        r = y - (a + b * x)
        new = np.abs(r) < max(3 * r[mask].std(), 1e-9)
        if new.sum() == mask.sum():
            break
        mask = new
    return a, b, r, mask


def match(edge_pc, x, scale, rise_pc, rise_tick):
    """lamps._match. edge_pc: the steps' rough wall-clock times; x: the same steps on the recorder's own clock (samples,
    or robot seconds); scale: x units a second. A step counts as matched within 5 ms of the fitted line.
    Returns (number matched, their step numbers, their indices)."""
    _off, n1, chips, sel = match_edges(edge_pc, rise_pc, rise_tick, tol=S.MATCH_COARSE_TOL_S, step=S.MATCH_COARSE_STEP_S)
    if len(sel) < 3:
        return int(n1), chips, sel
    shift = float(np.median(rise_pc[np.searchsorted(rise_tick, chips)] - edge_pc[sel]))
    _o, n2, chips2, sel2 = match_edges(edge_pc + shift, rise_pc, rise_tick, scan=0.0)
    if len(sel2) < 3:
        return int(n2), chips2, sel2
    a, b, _r, _m = robust_line(chips2, x[sel2])
    if not np.isfinite(b) or b == 0:
        return 0, chips2[:0], sel2[:0]
    j = np.clip(np.searchsorted(rise_tick, (x - a) / b), 1, len(rise_tick) - 1)
    pick = np.where(np.abs(x - (a + b * rise_tick[j])) < np.abs(x - (a + b * rise_tick[j - 1])), j, j - 1)
    ok = np.abs(x - (a + b * rise_tick[pick])) / scale < S.MATCH_TOL_S
    return int(ok.sum()), rise_tick[pick[ok]], np.flatnonzero(ok)


def _fit_recorder(name, edges_x, edges_pc, scale, rise_tick, rise_pc):
    total = int(len(edges_x))
    if total < S.SYNC_MIN_EDGES:
        raise SyncFailure("%s shows only %d steps up (at least %d are needed)" % (name, total, S.SYNC_MIN_EDGES))
    n, chips, sel = match(edges_pc, edges_x, scale, rise_pc, rise_tick)
    if n < S.SYNC_MIN_EDGES or n < S.SYNC_MIN_SHARE * total or len(sel) < 3:
        raise SyncFailure("too few steps of %s match the board's log: %d of %d" % (name, n, total))
    a, b, r, m = robust_line(chips, edges_x[sel])
    res = r[m] / scale
    return {"a": float(a), "b": float(b), "steps": total, "matched": int(n), "kept": int(m.sum()),
            "left_rms_ms": float(np.sqrt(np.mean(res ** 2)) * 1e3), "left_max_ms": float(np.abs(res).max() * 1e3)}


def fit(prbs, emg, robot_time, robot_pot1, t_start_pc):
    """Both clock lines of one round. prbs: (t_pc, t_dev, tick, level); emg: files.read_emg's dict; robot_time, robot_pot1:
    the robot's time_s and pot1; t_start_pc: the wall-clock time of time_s = 0 (the header).
    Returns {"emg": {...}, "robot": {...}} with a, b, steps, matched, kept and the leftover error. Raises SyncFailure."""
    t_pc, _t_dev, tick, level = prbs
    rise_tick, rise_pc = board_steps_up(t_pc, tick, level)
    if len(rise_tick) < S.SYNC_MIN_EDGES:
        raise SyncFailure("the board's log shows only %d steps up" % len(rise_tick))
    rise = steps_up_bits(trigger_bit(emg["trigger"])) + float(emg["sample_index"][0])     # as sample numbers
    ch = emg["chunks"]
    rise_pc_emg = np.interp(rise, ch[:, 0] + ch[:, 1] - 1, ch[:, 2])
    out = {"emg": _fit_recorder("the muscle recorder", rise, rise_pc_emg, emg["fs"], rise_tick, rise_pc)}
    rise_r, lo, hi = steps_up_analog(robot_time, robot_pot1)
    out["robot"] = _fit_recorder("the robot", rise_r, t_start_pc + rise_r, 1.0, rise_tick, rise_pc)
    out["robot"]["levels"] = [lo, hi]
    out["fs"] = float(emg["fs"])
    return out


def emg_sample_to_robot_time(sample, fit_):
    """A sample number of the muscle recording as a time on the robot's clock, with the 8.5 ms taken off (4.2):

        step = (sample - a_e) / b_e ;   t = (a_r - 0.0085 s) + b_r x step
    """
    e, r = fit_["emg"], fit_["robot"]
    return (r["a"] - S.ROBOT_EDGE_DELAY_S) + r["b"] * (np.asarray(sample, float) - e["a"]) / e["b"]
