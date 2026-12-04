"""Cleaning the muscle signal (plan 4.3) and the envelope (4.4, step 1).

    muscle = one electrode minus the other
    disturbed: either input missing, or more than 50 mV from that input's middle value over the recording
    the hole is filled with a straight line, the mean is taken off, the band-pass 20 to 450 Hz is run forwards and
    backwards, and every filtered sample within T_g of a disturbed one is masked (set to NaN here)
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy import signal

from . import settings as S


def _sos(fs):
    return signal.butter(S.FILTER_ORDER, list(S.BAND_HZ), btype="bandpass", fs=fs, output="sos")


def bandpass(x, fs):
    """emg_process.bandpass: the recording's mean is taken off; Butterworth band-pass of order 4, forwards and backwards."""
    return signal.sosfiltfilt(_sos(fs), x - np.mean(x))


@lru_cache(maxsize=4)
def guard_time(fs=2000.0) -> float:
    """T_g (4.3): the longest time before or after a step of 200 mV at which the filter's answer, run forwards and
    backwards, is still 1 microvolt or more. Computed once; the number goes into the plan at the freeze."""
    n = int(round(40.0 * fs))                          # 20 s on each side of the step: far from the ends
    x = np.zeros(n)
    k = n // 2
    x[k:] = S.GUARD_STEP_UV
    y = signal.sosfiltfilt(_sos(fs), x)
    edge = int(round(2.0 * fs))                        # the filter's own start and end are not the step's answer
    idx = np.flatnonzero(np.abs(y[edge:n - edge]) >= S.GUARD_LEVEL_UV) + edge
    if len(idx) == 0:
        return 0.0
    before, after = (k - idx.min()) / fs, (idx.max() - k) / fs
    return float(max(before, after, 0.0))


def disturbed_samples(pos, neg):
    """4.3: a sample is disturbed when either input of the pair is missing or more than 50 mV from that input's middle
    value over the recording."""
    bad = np.zeros(len(pos), bool)
    for ch in (pos, neg):
        ok = np.isfinite(ch)
        bad |= ~ok
        if ok.any():
            bad |= np.abs(ch - np.median(ch[ok])) > S.DISTURBED_UV
    return bad


def fill_line(x, bad):
    """The hole is filled with a straight line between the good samples on each side."""
    x = np.asarray(x, float).copy()
    if bad.all():
        raise ValueError("every sample of the pair is disturbed")
    if bad.any():
        good = np.flatnonzero(~bad)
        x[bad] = np.interp(np.flatnonzero(bad), good, x[good])
    return x


def widen(bad, n_guard):
    """True for every sample within n_guard samples of a True one, on both sides."""
    if not bad.any() or n_guard <= 0:
        return bad.copy()
    idx = np.flatnonzero(bad)
    lo = np.clip(idx - n_guard, 0, len(bad))
    hi = np.clip(idx + n_guard + 1, 0, len(bad))
    d = np.zeros(len(bad) + 1, np.int64)
    np.add.at(d, lo, 1)
    np.add.at(d, hi, -1)
    return np.cumsum(d[:-1]) > 0


def clean_pair(pos, neg, fs):
    """One muscle of one recording. Returns {"v": the cleaned signal with masked samples as NaN, "raw": the pair's
    difference (holes filled), "disturbed": the count, "masked": the mask}."""
    bad = disturbed_samples(pos, neg)
    raw = fill_line(np.asarray(pos, float) - np.asarray(neg, float), bad)
    v = bandpass(raw, fs)
    masked = widen(bad, int(np.ceil(guard_time(float(fs)) * fs)))
    v = v.copy()
    v[masked] = np.nan
    return {"v": v, "raw": raw, "disturbed": int(bad.sum()), "masked": masked}


def clean_all(emg):
    """All three muscles of files.read_emg's dict."""
    return {m: clean_pair(emg["ch"][p], emg["ch"][n], emg["fs"]) for m, (p, n) in S.MUSCLES.items()}


def envelope(v, fs, window_s=S.ENV_WINDOW_S, step_s=S.ENV_STEP_S):
    """4.4: env(t) = sqrt(mean of v^2 over the window around t), one value every step (emg_process.rms_envelope).
    A window with a masked sample is not used (NaN). Returns (the windows' middles in samples from the recording's first
    sample, the values)."""
    n_w = int(round(window_s * fs))
    n_s = max(1, int(round(step_s * fs)))
    if len(v) < n_w:
        return np.zeros(0), np.zeros(0)
    bad = ~np.isfinite(v)
    cs = np.concatenate([[0.0], np.cumsum(np.where(bad, 0.0, v) ** 2)])
    cb = np.concatenate([[0], np.cumsum(bad)])
    starts = np.arange(0, len(v) - n_w + 1, n_s)
    env = np.sqrt(np.maximum(cs[starts + n_w] - cs[starts], 0.0) / n_w)
    env[(cb[starts + n_w] - cb[starts]) > 0] = np.nan
    return starts + n_w / 2.0, env


def count_tugs(raw, fs, inside=None):
    """Electrode tugs (4.3): a step of the offset of more than 300 microvolt within 100 ms, "the health check's line".
    The recipe is the health check's own (analysis_20261118_health/health_check.py, pair_counts): the offset is the
    pair's difference low-passed at 5 Hz (Butterworth of order 2, forwards and backwards); its change over 100 ms is
    looked at every 10 ms; moments less than 0.5 s apart are one tug. inside: True per sample inside the strokes.
    Returns (tugs in the recording, tugs that touch the strokes)."""
    span, hop = int(round(S.TUG_S * fs)), max(1, int(round(S.TUG_HOP_S * fs)))
    if len(raw) <= 3 * span:
        return 0, 0
    base = signal.sosfiltfilt(signal.butter(2, S.TUG_LOWPASS_HZ, btype="low", fs=fs, output="sos"), raw)
    i0 = np.arange(0, len(raw) - span, hop)
    hits = i0[np.abs(base[i0 + span] - base[i0]) > S.TUG_UV]
    if len(hits) == 0:
        return 0, 0
    breaks = np.flatnonzero(np.diff(hits) >= int(round(S.TUG_JOIN_S * fs)))      # under 0.5 s apart: one tug
    first = np.concatenate([[hits[0]], hits[breaks + 1]])
    last = np.concatenate([hits[breaks], [hits[-1]]])
    n_in = 0 if inside is None else sum(1 for a, b in zip(first, last) if inside[a:b + span].any())
    return int(len(first)), int(n_in)
