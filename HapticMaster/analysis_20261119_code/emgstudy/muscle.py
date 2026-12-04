"""One number per round (plan 4.7) and the numbers by place (4.4, 6.6, 6.7).

Two kinds of number, kept apart on purpose:
- the job's number: the plain mean of the envelope values a(t) that count (500 ms windows, 10 ms apart);
- a place's number: the size (root of the mean of the squares) over all muscle samples that fall in the place. No
  sliding window there, because 500 ms smears a quarter of a stroke.
"""
from __future__ import annotations

import numpy as np

from . import robot
from . import settings as S

PLACES = ("side", "low", "middle", "top", "window", "window_sliding")


def envelope_values(env_centres_sample, clock_fit, d, phases):
    """Which envelope values lie in the given phases (4.7), each with what the robot's log says at that moment.

    env_centres_sample: the windows' middles as sample numbers of the muscle recording. d: robot.derive's dict.
    A value is kept when the middle of its window, put on the robot's clock, lies in one of the phases. Returned per
    kept value: its index, time, phase, on_pipe (the last robot sample at or before it has the tool on the pipe),
    theta, y, stroke direction, contact force N, and "reached_out": its window reached outside the phases or off the
    pipe at some sample."""
    from . import clock
    t = clock.emg_sample_to_robot_time(env_centres_sample, clock_fit)
    k = robot.last_at_or_before(d["t"], t)
    ok = k >= 0
    kk = np.clip(k, 0, len(d["t"]) - 1)
    in_phase = ok & np.isin(d["phase"][kk], phases) & (t <= d["t"][-1])
    idx = np.flatnonzero(in_phase)
    kk = kk[idx]
    good = np.isin(d["phase"], phases) & d["on_pipe"]            # per robot sample: in the phases and on the pipe
    bad_cum = np.concatenate([[0], np.cumsum(~good)])
    half = S.ENV_WINDOW_S / 2.0
    lo = np.clip(np.searchsorted(d["t"], t[idx] - half, side="left"), 0, len(d["t"]))
    hi = np.clip(np.searchsorted(d["t"], t[idx] + half, side="right"), 0, len(d["t"]))
    return {"index": idx, "t": t[idx], "phase": d["phase"][kk], "on_pipe": d["on_pipe"][kk], "theta": d["theta"][kk],
            "y": d["y"][kk], "direction": d["direction"][kk], "N": d["N"][kk],
            "reached_out": (bad_cum[hi] - bad_cum[lo]) > 0}


def place_of(d):
    """For every robot sample, which places it belongs to (boolean per place)."""
    side = d["phase"] == S.PHASE_SIDE
    ud = d["phase"] == S.PHASE_UPDOWN
    th = d["theta"]
    window = ud & (th >= S.WINDOW_DEG[0]) & (th <= S.WINDOW_DEG[1])
    return {"side": side, "low": ud & (th < S.PLACE_LOW_DEG), "middle": ud & (th >= S.PLACE_LOW_DEG) & (th <= S.PLACE_TOP_DEG),
            "top": ud & (th > S.PLACE_TOP_DEG), "window": window, "window_sliding": window & (d["slide"] >= S.SLIDING_6NOV)}


def place_sums(v, first_sample, clock_fit, d):
    """4.4: for one muscle of one round, per place and stroke direction, the sum of squares and the count of the muscle
    samples in that cell. A muscle sample takes the place, the stroke direction and the on-pipe state of the last
    sample of the robot's log at or before it; samples off the pipe and masked samples are not used.
    Returns {place: {+1: (sum of squares, count), -1: (...)}}."""
    from . import clock
    t = clock.emg_sample_to_robot_time(first_sample + np.arange(len(v)), clock_fit)
    k = robot.last_at_or_before(d["t"], t)
    ok = (k >= 0) & (t <= d["t"][-1]) & np.isfinite(v)
    kk = np.clip(k, 0, len(d["t"]) - 1)
    ok &= d["on_pipe"][kk]
    v2 = np.where(ok, np.nan_to_num(v) ** 2, 0.0)
    direction = d["direction"][kk]
    out = {}
    for name, member in place_of(d).items():
        cell = ok & member[kk]
        out[name] = {}
        for sign in (1, -1):
            m = cell & (direction == sign)
            out[name][sign] = (float(v2[m].sum()), int(m.sum()))
    return out


def place_value(sums, fs, floor):
    """4.7, by place: the round's value for a place is the mean of its up value and its down value, each the size over
    the samples of that direction with the floor removed (4.4). A direction with under 0.5 s of signal is left out; if
    neither has 0.5 s the round gives no value (None). Microvolt."""
    vals = []
    for sign in (1, -1):
        ss, n = sums[sign]
        if n / fs >= S.CELL_MIN_S:
            size = np.sqrt(ss / n)
            vals.append(float(np.sqrt(max(size ** 2 - (floor or 0.0) ** 2, 0.0))))
    return float(np.mean(vals)) if vals else None


def flat_pair(v, first_sample, clock_fit, d):
    """4.1: an electrode pair is flat when its size over the strokes (phases 4 and 5) is under 1 microvolt.
    Returns (flat or not, the size)."""
    from . import clock
    t = clock.emg_sample_to_robot_time(first_sample + np.arange(len(v)), clock_fit)
    k = robot.last_at_or_before(d["t"], t)
    kk = np.clip(k, 0, len(d["t"]) - 1)
    m = (k >= 0) & (t <= d["t"][-1]) & np.isin(d["phase"][kk], (S.PHASE_SIDE, S.PHASE_UPDOWN)) & np.isfinite(v)
    if not m.any():
        return True, float("nan")
    size = float(np.sqrt(np.mean(v[m] ** 2)))
    return size < S.FLAT_UV, size
