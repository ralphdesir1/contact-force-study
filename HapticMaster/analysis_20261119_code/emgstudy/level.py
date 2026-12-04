"""From the cleaned signal to "how hard the muscle works" (plan 4.4), and each muscle's maximum (4.5).

    env(t) = sqrt( mean of v^2 over the 500 ms around t )
    own(t) = sqrt( env(t)^2 - floor^2 )   when env(t) > floor,     own(t) = 0   otherwise
    a(t)   = 100 x own(t) / MVC
"""
from __future__ import annotations

import numpy as np

from . import clean
from . import settings as S


def own_part(env, floor):
    """4.4, step 2: the muscle's own part, with the resting floor removed. NaN stays NaN."""
    env = np.asarray(env, float)
    out = np.sqrt(np.maximum(env ** 2 - floor ** 2, 0.0))
    return np.where(np.isfinite(env), out, np.nan)


def percent_of_maximum(env, floor, mvc):
    """4.4, step 3: a = 100 x own / MVC. No maximum (None or NaN) gives NaN."""
    if mvc is None or not np.isfinite(mvc) or mvc <= 0:
        return np.full(np.shape(env), np.nan)
    return 100.0 * own_part(env, floor) / mvc


def pause_floor(v, fs):
    """4.4, the floor's recipe for one pause: the size of the cleaned signal in windows of 1 s, one every 10 ms;
    windows with a masked sample or a size under 1 microvolt are left out; the lowest value. None when no window is left."""
    _c, size = clean.envelope(v, fs, window_s=S.FLOOR_WINDOW_S, step_s=S.ENV_STEP_S)
    ok = np.isfinite(size) & (size >= S.FLAT_UV)
    return float(size[ok].min()) if ok.any() else None


def session_floor(pause_floors):
    """4.4: the session's floor is the middle value over its pauses. None when no pause gave one."""
    vals = [f for f in pause_floors if f is not None]
    return float(np.median(vals)) if vals else None


# ---- the maximum (4.5) --------------------------------------------------------------------------------------------

def attempt_peaks(v, fs, first_sample, attempts):
    """For one muscle of the maximum-effort recording (v: the cleaned signal of the whole recording, masked samples NaN;
    first_sample: the recording's first sample number). attempts: rows of mvc_attempts.csv.
    Per attempt that is not "stopped": the highest 500 ms envelope value whose window middle lies between "Go" and
    "And relax". An attempt is not used when such a window holds a masked sample.
    Returns a list of {"test", "attempt", "answer", "peak_uv" (None when not used), "used"}."""
    centres, env = clean.envelope(v, fs)
    centres = centres + first_sample
    out = []
    for a in attempts:
        if a.get("answer") == "stopped":
            continue
        inside = (centres >= int(a["start_sample"])) & (centres <= int(a["end_sample"]))
        row = {"test": a["test"], "attempt": int(a["attempt"]), "answer": a.get("answer", ""), "peak_uv": None,
               "used": False, "why": ""}
        if not inside.any():
            row["why"] = "no window inside the attempt"
        elif not np.isfinite(env[inside]).all():
            row["why"] = "a masked sample inside the push (a lead fault)"
        else:
            row.update(peak_uv=float(env[inside].max()), used=True)
        out.append(row)
    return out


def maximum(peaks):
    """4.5: the highest value over every usable attempt of every test. Returns (the maximum or None, the attempt's row)."""
    used = [p for p in peaks if p["used"]]
    if not used:
        return None, None
    best = max(used, key=lambda p: p["peak_uv"])
    return best["peak_uv"], best


def maximum_own_test(peaks, muscle):
    """9.8 e, first form: the maximum from the muscle's own test only. A muscle with no usable attempt left in its own
    test keeps its main maximum."""
    own = [p for p in peaks if p["used"] and p["test"] in S.MVC_OWN_TESTS[muscle]]
    if not own:
        return maximum(peaks)[0]
    return max(p["peak_uv"] for p in own)


def maximum_mean_of_test(peaks):
    """9.8 e, second form: the mean of the attempts of the test that holds the highest attempt (the usable ones)."""
    _m, best = maximum(peaks)
    if best is None:
        return None
    same = [p["peak_uv"] for p in peaks if p["used"] and p["test"] == best["test"]]
    return float(np.mean(same))
