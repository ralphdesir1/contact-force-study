"""Strip paint, patch paint and the warnings. numpy only, no drawing.

Cells are a regular grid over (theta in deg, y in m from the pipe's middle). The brush covers every cell whose centre is
within brush_deg of the tool's angle and brush_m of its y. Sizes and the share come from settings.py.
"""
from __future__ import annotations

import math

import numpy as np

import settings as S
from geometry import R


def _grid(rng, step):
    lo, hi = float(rng[0]), float(rng[1])
    n = max(1, int(round((hi - lo) / step)))
    edges = lo + (hi - lo) * np.arange(n + 1) / n
    return edges, 0.5 * (edges[:-1] + edges[1:])


class _Cells:
    def __init__(self, theta_range, y_range, cell_deg, cell_m, brush_deg, brush_m):
        self._te, self._tc = _grid(theta_range, cell_deg)
        self._ye, self._yc = _grid(y_range, cell_m)
        self.brush_deg, self.brush_m = brush_deg, brush_m
        self.p = np.ones((self._tc.size, self._yc.size))

    def edges(self):
        return self._te.copy(), self._ye.copy()

    def _under(self, theta_deg, y_rel):
        rows = np.abs(self._tc - theta_deg) <= self.brush_deg
        cols = np.abs(self._yc - y_rel) <= self.brush_m
        return rows[:, None] & cols[None, :]


class StripPaint(_Cells):
    """One strip. A pass is one visit of a cell by the brush; it counts once, at the first reading of the visit with the
    contact force in the window F_LO to F_HI, and takes `share` of the paint left. Inactive strips never change."""

    def __init__(self, theta_range, y_range, share: float = S.PAINT_SHARE, cell_deg: float = S.PAINT_GRID["cell_deg"],
                 cell_m: float = S.PAINT_GRID["cell_m"], brush_deg: float = S.PAINT_GRID["brush_deg"],
                 brush_m: float = S.PAINT_GRID["brush_m"]):
        super().__init__(theta_range, y_range, cell_deg, cell_m, brush_deg, brush_m)
        self.share = share
        self._counted = np.zeros(self.p.shape, bool)       # this visit has taken its share already
        self._was_under = np.zeros(self.p.shape, bool)

    def feed(self, theta_deg: float, y_rel: float, f_c: float, active: bool) -> None:
        if not active:
            self._counted[:] = False                        # a visit does not carry over a time the strip was not live
            self._was_under[:] = False
            return
        under = self._under(theta_deg, y_rel)
        self._counted &= under                              # leaving a cell ends its visit
        if S.F_LO <= f_c <= S.F_HI:
            take = under & ~self._counted
            self.p[take] *= 1.0 - self.share
            self._counted |= take
        self._was_under = under

    def left(self) -> float:
        return float(np.mean(self.p))


class PatchPaint(_Cells):
    """The free job's patch. A cell under the brush with the force in the window gains dt of work; it is clean after
    spot_s of work. p = 1 - work / spot_s, not below 0."""

    def __init__(self, theta_range, y_range, spot_s: float = S.FREE_SPOT_S, cell_deg: float = S.PAINT_GRID["cell_deg"],
                 cell_m: float = S.PAINT_GRID["cell_m"], brush_deg: float = S.PAINT_GRID["brush_deg"],
                 brush_m: float = S.PAINT_GRID["brush_m"]):
        super().__init__(theta_range, y_range, cell_deg, cell_m, brush_deg, brush_m)
        self.spot_s = spot_s
        self._work = np.zeros(self.p.shape)

    def feed(self, theta_deg: float, y_rel: float, f_c: float, dt: float) -> None:
        if S.F_LO <= f_c <= S.F_HI:
            self._work[self._under(theta_deg, y_rel)] += dt
            self.p = np.clip(1.0 - self._work / self.spot_s, 0.0, 1.0)

    def clean(self) -> float:
        return float(np.mean(1.0 - self.p))


def strip_ranges(strip: dict):
    """(theta_range, y_range) of a strip dict in the settings' two shapes (STRIP_SIDE, STRIP_UPDOWN)."""
    if "theta_deg" in strip:
        t, w = strip["theta_deg"], strip["half_width_deg"]
        return (t - w, t + w), (strip["y_from"], strip["y_to"])
    y, w = strip["y"], strip["half_width_m"]
    return (strip["theta_from"], strip["theta_to"]), (y - w, y + w)


def strip_distance(theta_deg: float, y_rel: float, strip: dict) -> float:
    """m along the surface from the tool's point to the strip's area: the y gap and R times the angle gap; 0 inside."""
    (t0, t1), (y0, y1) = strip_ranges(strip)
    dth = max(0.0, t0 - theta_deg, theta_deg - t1)
    dy = max(0.0, y0 - y_rel, y_rel - y1)
    return math.hypot(dy, R * math.radians(dth))


class Warnings:
    """Which short warning (a key of words.md) shows now, or None. A condition must hold without a break for its delay.
    Once a warning shows it stays at least WARN_SHOW_S, so that it can be read; after that it goes as soon as its
    condition ends. Another warning takes its place at once."""

    def __init__(self, use_proposed: bool = S.USE_PROPOSED_MESSAGES):
        self.use_proposed = use_proposed
        self.reset()

    def reset(self) -> None:
        self._since = {"off_pipe": None, "off_strip": None, "low": None, "high": None}
        self._shown, self._t_shown = None, None             # the warning on the screen, and since when

    def _held(self, name: str, cond: bool, t: float, delay: float) -> bool:
        if not cond:
            self._since[name] = None
            return False
        if self._since[name] is None:
            self._since[name] = t
        return t - self._since[name] >= delay - 1e-9

    def update(self, t: float, f_c: float, off_strip_m: float | None) -> str | None:
        key = self._due(t, f_c, off_strip_m)
        if key is not None:
            if key != self._shown:
                self._shown, self._t_shown = key, t
            return key
        if self._shown is not None and t - self._t_shown < S.WARN_SHOW_S - 1e-9:
            return self._shown                              # its condition has ended; it stays its least time
        self._shown = None
        return None

    def _due(self, t: float, f_c: float, off_strip_m: float | None) -> str | None:
        """The warning whose condition holds now, the worst first; None when none does."""
        off_pipe = self._held("off_pipe", f_c < S.F_OFF_PIPE, t, S.OFF_PIPE_MSG_S)
        off_strip = self._held("off_strip", off_strip_m is not None and off_strip_m > S.OFF_STRIP_M, t, S.OFF_STRIP_S)
        low = self._held("low", S.F_OFF_PIPE <= f_c < S.F_LO, t, S.WARN_DELAY_S)
        high = self._held("high", f_c > S.F_HI, t, S.WARN_DELAY_S)
        if self.use_proposed and off_pipe:
            return "warn.tool_back_on"
        if self.use_proposed and off_strip:
            return "warn.back_to_strip"
        if low:
            return "warn.press_harder"
        if high:
            return "warn.press_lighter"
        return None
