"""SAFETY LAYER of the build of 2026-11-05: g_wall (D4, decided) and g_calm (D6, not decided).

    F_r = (g_calm g_wall) (control law)                                  CONTROLLER_PARTS_1_TO_7.html

g_wall is decided: Ralph 2026-11-05, DECISIONS.md, D4. It uses the fence's known shape (setup_scene.fence_distance).

g_calm is the shake guard of D6. NOT DECIDED, so it is a switch that is off by default (--guard-on). Why off: D6 waits on
T1's cause (journal 2026-11-05); its numbers were tuned only on holds with the 2.5 kg weight. Off means the guard still
runs and logs what it would have done, and g_calm stays 1. The test "provoked shake" turns it on.
"""
import collections
import math

import numpy as np
from scipy.signal import butter

# --- D4, the fence: DECIDED ------------------------------------------------------------------------------------------
WALL_OFF = 0.01     # m, no help within 1 cm of a face (D4)
WALL_FADE = 0.01    # m, fading in linearly over the next 1 cm (D4)

# --- D6, the shake guard: DRAFT, all from a9_shake.py and the parts 6 and 7 draft ------------------------------------
BAND_HZ = (12.0, 25.0)   # Hz: recorded shakes sat at 16 to 19 Hz (journal 2026-10-29); the band of a9_shake.py
BAND_ORDER = 4           # butter(4, ...) in a9_shake.py, which ran it forwards and backwards; here forwards only
BAND_FS = 1000.0         # Hz, a9_shake.py resampled the force to 1 kHz; the reading rate varies, so this does too
RMS_WINDOW_S = 0.2       # s, a9_shake.py
GUARD_LINE_N = 1.5       # N, a9_shake.py: recorded shakes stayed above it 2.85 to 24 s, sanding at most 0.5 s
GUARD_HOLD_S = 1.5       # s, a9_shake.py: between the longest jab (1.0 s) and the shortest shake (2.85 s)
GUARD_FALL_S = 0.3       # s, parts 6 and 7 draft: the help falls to 0 within 0.3 s
GUARD_DAMPER = 50.0      # Ns/m, parts 6 and 7 draft: the same damper as U


def g_wall(d, off=WALL_OFF, fade=WALL_FADE):
    """D4. 0 within `off` of a face, rising linearly to 1 over the next `fade`."""
    if d <= off:
        return 0.0
    if d >= off + fade:
        return 1.0
    return (d - off) / fade


class LiveBand:
    """The band of a9_shake.py made causal: the hand force is interpolated onto a 1 kHz grid (the readings come at an
    uneven rate), each axis goes through the same 4th-order Butterworth band-pass as second-order sections run forwards
    only, and the output is the rms of the vector over the last 200 ms.

    Offline a9_shake.py ran the filter both ways, which cannot be done live. On run 172721 the two gave the same time
    above 1.5 N within 0.03 s, the live one starting about 0.1 s later (replay, 2026-11-05)."""

    def __init__(self):
        self.sos = [tuple(float(c) for c in s) for s in butter(BAND_ORDER, BAND_HZ, btype="band", fs=BAND_FS, output="sos")]
        self.z = [[[0.0, 0.0] for _ in self.sos] for _ in range(3)]
        self.tick = 1.0 / BAND_FS
        self.n_win = int(round(RMS_WINDOW_S * BAND_FS))
        self.powers = collections.deque(maxlen=self.n_win)
        self.total = 0.0
        self.t_grid, self.t_last, self.f_last, self.f0 = None, None, None, None
        self.last = np.zeros(3)
        self.rms = 0.0

    def _filter_axis(self, axis, x):
        z = self.z[axis]
        for sec, state in zip(self.sos, z):
            b0, b1, b2, _, a1, a2 = sec
            y = b0 * x + state[0]
            state[0] = b1 * x - a1 * y + state[1]
            state[1] = b2 * x - a2 * y
            x = y
        return x

    def update(self, t, f):
        f = [float(f[0]), float(f[1]), float(f[2])]
        if self.t_grid is None:
            self.t_grid, self.t_last, self.f_last, self.f0 = t, t, f, f
            return self.rms
        span = t - self.t_last
        while self.t_grid + self.tick <= t + 1e-12:
            self.t_grid += self.tick
            w = (self.t_grid - self.t_last) / span if span > 0.0 else 1.0
            y = [self._filter_axis(i, self.f_last[i] + w * (f[i] - self.f_last[i]) - self.f0[i]) for i in range(3)]
            p = y[0] * y[0] + y[1] * y[1] + y[2] * y[2]
            if len(self.powers) == self.n_win:
                self.total -= self.powers[0]
            self.powers.append(p)
            self.total += p
            self.last[:] = y
        self.t_last, self.f_last = t, f
        if len(self.powers) == self.n_win:
            self.rms = math.sqrt(max(self.total, 0.0) / self.n_win)
        return self.rms


class ShakeGuard:
    """D6, DRAFT. g_calm = 1 until the first moment t_shake the signal has stayed above the line for GUARD_HOLD_S, then
    falls to 0 within GUARD_FALL_S and stays 0: the help does not come back by itself. The caller turns the damper on at
    the moment `fired` goes true and flags the trial."""

    def __init__(self, line=GUARD_LINE_N, hold=GUARD_HOLD_S, fall=GUARD_FALL_S):
        self.band = LiveBand()
        self.line, self.hold, self.fall = line, hold, fall
        self.t_above = None
        self.fired, self.t_shake = False, None
        self.sigma = 0.0

    def update(self, t, f):
        self.sigma = self.band.update(t, f)
        if not self.fired:
            if self.sigma > self.line:
                self.t_above = t if self.t_above is None else self.t_above
                if t - self.t_above >= self.hold:
                    self.fired, self.t_shake = True, t
            else:
                self.t_above = None
        if not self.fired:
            return 1.0
        return max(0.0, 1.0 - (t - self.t_shake) / self.fall)
