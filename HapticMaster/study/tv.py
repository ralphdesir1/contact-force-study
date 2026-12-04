"""The sanding screen on a matplotlib Figure: no window, no keys. A later task embeds the figure in Tk.

The look is the build's TV window (analysis_20261105_build/window.py): the pipe seen from elev 12, azim -90 on the same
limits, box aspect and zoom 1.45, shaded 0.55 + 0.45 cos(1.2 theta), the ball, the dashed line to the pipe. The colours
(settings.TV_LOOK, since 12 November): the pipe's body is the lab tests' red, the paint to sand off is yellow and what
shows under it is steel; the strip not in use is drawn at 45 %; the words are bold in the lab window's amber and a
warning is dark on an amber box. For depth, looks only: a band of shine on the pipe, darker rims at its two ends, a
small shine on the ball, and the ball's shadow on the pipe only while the tool is off it. The pipe is drawn flat: the build's 3D view is projected ONCE from a hidden 3D axes, and every frame is 2D polygons,
so a frame stays fast. The projection is scaled by one uniform factor and moved by one offset to fill the TV's pipe box.

The view carries only the paint arrays (`StripPaint.p`, `PatchPaint.p`); the cell polygons are built once from the same
settings geometry (STRIP_SIDE, STRIP_UPDOWN, PATCH, PAINT_GRID) through paint.py, so the geometry has one source.

The participant never sees a force number except when `view.number` is set (the two learn rounds), and never a red alarm:
the program shows "Please wait" through screen="wait" instead. Fonts are sized in pixels from the figure's height (as
emg/tv_panel.py), so a text that fits on one screen fits on another.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon, Rectangle
from matplotlib.text import Text

import settings as S
import geometry
import paint as paintmod
import words as wordsmod

LOOK, SLOT, ASK, FONT = S.TV_LOOK, S.TV_SLOT, S.TV_ASK, S.TV_FONT
SCREENS = ("pipe", "question", "tlx", "message", "wait", "pause", "blank")
# slot name -> (font key, top share, floor share): where a text of that kind sits and how far down it may reach
SLOTS = {"big": ("big", SLOT["big_top"], SLOT["words_top"]),
         "words": ("words", SLOT["words_top"], SLOT["words_floor"]),
         "warning": ("warning", SLOT["warn_top"], SLOT["number_top"]),
         "number": ("number", SLOT["number_top"], SLOT["text_floor"])}


@dataclass
class TvView:
    """What the TV shows now. Strings are the words themselves (the engine looks them up in words.md)."""
    screen: str = "blank"                      # one of SCREENS
    words: str = ""                            # the line under the big one
    big: str = ""                              # the big line at the top
    warning: str = ""                          # the short warning, in its fixed place; "" = none
    warning_key: str = ""                      # its words key: the box is blue for warn.press_harder, orange for
                                               # warn.press_lighter, grey for the others (TV_LOOK, Ralph, 12 November)
    timer: tuple | None = None                 # (seconds gone, seconds in all); None = no bar
    number: float | None = None                # force in N, only in the two learn rounds
    strips: str = "both"                       # "both", "patch", "none"
    active: int = 0                            # 0 = both as they are, 1 = the sideways strip, 2 = the up-and-down strip
    paint1: object = None                      # StripPaint.p of the sideways strip
    paint2: object = None                      # StripPaint.p of the up-and-down strip
    patch: object = None                       # PatchPaint.p of the free job
    tool: tuple | None = None                  # (theta in deg, y in m from the middle, metres outward of the surface)
    touching: bool = False
    question: dict | None = None               # title, low, high, n_marks, marker, hint (and text, for the TLX)
    message: str = ""


def warning_box(key: str) -> str:
    """The colour of the warning's box (Ralph, 12 November, after the pilot: told apart from the corner of the eye):
    blue for "Press harder", orange for "Press lighter", light grey for the two strip warnings."""
    return {"warn.press_harder": LOOK["warning_harder"], "warn.press_lighter": LOOK["warning_lighter"]}.get(
        key, LOOK["warning"])


def _whole(x: float) -> int:
    return int(math.floor(x + 0.5))


def _renderer(fig):
    return fig.canvas.get_renderer()


def _wrap(probe, renderer, text: str, width_px: float) -> str:
    """Break each paragraph of `text` at spaces so no line is wider than width_px, as the probe measures it."""
    out = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            trial = word if not line else line + " " + word
            probe.set_text(trial)
            if line and probe.get_window_extent(renderer).width > width_px:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    return "\n".join(out)


def _probe(fig, font_key: str, weight: str = "normal"):
    px = FONT[font_key] * fig.bbox.height
    t = Text(0, 0, "", fontsize=px * 72.0 / fig.dpi, weight=weight, linespacing=SLOT["line_space"] - 0.2)
    t.set_figure(fig)                  # measures like the real text, but is never added to the figure (an invisible text measures nothing)
    return t


def measure_overflow(fig, texts: list[str], slot: str = "words") -> list[str]:
    """The texts that would leave the figure or reach the timer bar when shown in `slot` ("big", "words", "warning",
    "number"): wrapped to the text column, its height from the slot's top must stay above the slot's floor."""
    font_key, top, floor = SLOTS[slot]
    renderer = _renderer(fig)
    W, H = fig.bbox.width, fig.bbox.height
    probe = _probe(fig, font_key, "bold" if slot in ("big", "warning", "words", "number") else "normal")
    bad = []
    try:
        for text in texts:
            shown = _wrap(probe, renderer, text.replace("|", " "), SLOT["left_w"] * W)
            probe.set_text(shown)
            box = probe.get_window_extent(renderer)
            lines = shown.count("\n") + 1
            height = max(box.height, lines * FONT[font_key] * H * SLOT["line_space"])
            if box.width > SLOT["left_w"] * W + 1 or top * H - height < floor * H or floor < S.TV_SLOT["bar_y"] + S.TV_SLOT["bar_h"]:
                bad.append(text)
    finally:
        pass
    return bad


class _Projection:
    """The build's 3D view as a 4 x 4 matrix and a 2D affine, from a hidden 3D axes. Points come out in units of the
    hidden axes' side (the square the 3D axes is drawn in), so the figure's size does not matter."""

    def __init__(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        V = S.TV_VIEW
        fig = Figure(figsize=V["ref_inches"], dpi=100)
        FigureCanvasAgg(fig)
        ax = fig.add_axes(list(SLOT["pipe_box"]), projection="3d")
        ax.set_axis_off()
        R, XA, ZA, EX = geometry.R, geometry.X_A, geometry.Z_A, geometry.EXPO
        zt = R * math.sin(math.radians(EX))
        ax.set_xlim(geometry.Y_L, geometry.Y_R)
        ax.set_ylim(-(XA + R) - V["pad_y"], -(XA + R * math.cos(math.radians(EX))) + V["pad_y_far"])
        ax.set_zlim(ZA - zt - V["pad_z"], ZA + zt + V["pad_z"])
        ax.set_box_aspect((geometry.Y_R - geometry.Y_L, ax.get_ylim()[1] - ax.get_ylim()[0], 2 * zt + 2 * V["pad_z"]),
                          zoom=V["zoom"])
        ax.view_init(elev=V["elev"], azim=V["azim"])
        fig.canvas.draw()
        self.M = np.array(ax.get_proj())
        self.A = np.array(ax.transData.get_affine().get_matrix())
        box = ax.bbox
        self.x0, self.y0, self.side = box.x0, box.y0, box.width

    def unit(self, pts) -> np.ndarray:
        """Device points (x toward the person, y along, z up), shape (..., 3), to unit coordinates (..., 2)."""
        p = np.asarray(pts, float)
        plot = np.stack([p[..., 1], -p[..., 0], p[..., 2], np.ones(p.shape[:-1])], axis=-1)   # window.py's axes
        h = plot @ self.M.T
        x2, y2 = h[..., 0] / h[..., 3], h[..., 1] / h[..., 3]
        px = self.A[0, 0] * x2 + self.A[0, 1] * y2 + self.A[0, 2]
        py = self.A[1, 0] * x2 + self.A[1, 1] * y2 + self.A[1, 2]
        return np.stack([(px - self.x0) / self.side, (py - self.y0) / self.side], axis=-1)


_PROJ = None


def _projection() -> _Projection:
    global _PROJ
    if _PROJ is None:
        _PROJ = _Projection()
    return _PROJ


def _surface(theta_deg, y_rel, off=0.0) -> np.ndarray:
    """Device points on the pipe, broadcast over theta (deg) and y (m from the middle)."""
    th = np.radians(np.asarray(theta_deg, float))
    y = np.asarray(y_rel, float)
    th, y = np.broadcast_arrays(th, y)
    r = geometry.R + off
    return np.stack([geometry.X_A + r * np.cos(th), geometry.Y_C + y, geometry.Z_A + r * np.sin(th)], axis=-1)


def _light(theta_deg):
    """The pipe's light around its section, the same for its body and every painted cell: the build's shading (0.55 +
    0.45 cos(1.2 theta)) times the colour, and a band of shine added on top where the light from above glances off
    (looks only: TV_LOOK shine_gain, shine_deg, shine_width_deg)."""
    th = np.asarray(theta_deg, float)
    shade = LOOK["light_base"] + LOOK["light_gain"] * np.cos(np.radians(th) * LOOK["light_rate"])
    shine = LOOK["shine_gain"] * np.exp(-0.5 * ((th - LOOK["shine_deg"]) / LOOK["shine_width_deg"]) ** 2)
    return shade, shine


def _colours(p, theta_centres, dim: float) -> np.ndarray:
    paint = np.asarray(LOOK["paint"])
    steel = np.asarray(LOOK["steel"])
    shade, shine = _light(theta_centres)
    c = p[..., None] * paint + (1.0 - p[..., None]) * steel
    return np.clip((c * shade[:, None, None] + shine[:, None, None]) * dim, 0.0, 1.0).reshape(-1, 3)


class _Grid:
    """One painted area: its cell grid from paint.py (the settings geometry) and the PolyCollection that draws it."""

    def __init__(self, ax, theta_range, y_range, zorder):
        probe = paintmod.StripPaint(theta_range, y_range)         # only for the edges; the arrays come with the view
        self.te, self.ye = probe.edges()
        self.shape = probe.p.shape
        self.tc = 0.5 * (self.te[:-1] + self.te[1:])
        self.coll = PolyCollection([], antialiaseds=False)
        self.coll.set_zorder(zorder)
        ax.add_collection(self.coll)
        self.last = None
        self.last_dim = None

    def layout(self, to_px):
        t, y = np.meshgrid(self.te, self.ye, indexing="ij")
        v = to_px(_surface(t, y))                                   # (nt+1, ny+1, 2)
        polys = np.stack([v[:-1, :-1], v[1:, :-1], v[1:, 1:], v[:-1, 1:]], axis=2)     # (nt, ny, 4, 2)
        self.coll.set_verts(polys.reshape(-1, 4, 2))
        self.last = None

    def colours(self, p, dim):
        return _colours(p, self.tc, dim)

    def update(self, p, dim):
        if p is None:
            self.coll.set_visible(False)
            return
        p = np.asarray(p, float)
        if p.shape != self.shape:
            raise ValueError("paint array %s does not fit the cells %s" % (p.shape, self.shape))
        self.coll.set_visible(True)
        if self.last is not None and self.last_dim == dim and np.array_equal(self.last, p):
            return
        c = self.colours(p, dim)
        self.coll.set_facecolor(c)
        self.coll.set_edgecolor(c)
        self.last, self.last_dim = p.copy(), dim


class TvScreen:
    """Builds every artist once; show(view) only updates them. Pixels are the axes' data units (y up)."""

    def __init__(self, fig, words: wordsmod.Words | None = None):
        self.fig = fig
        self.words = words or wordsmod.load()
        self._timer_fmt = self.words.get("tv.timer").tv[0]
        self._number_fmt = self.words.get("tv.number").tv[0]
        self._wait = self.words.get("tv.please_wait").tv[0]
        self._pause = self.words.get("tv.pause").tv[0]
        fig.set_facecolor(LOOK["background"])
        self.ax = fig.add_axes([0, 0, 1, 1])
        self.ax.set_axis_off()
        self.ax.set_facecolor(LOOK["background"])
        self.proj = _projection()
        self._size = None
        self._wrapped = {}
        # the painted areas, from the settings geometry
        side_t, side_y = paintmod.strip_ranges(S.STRIP_SIDE)
        up_t, up_y = paintmod.strip_ranges(S.STRIP_UPDOWN)
        self.base = []
        n_base = max(1, int(round(2 * geometry.EXPO / S.PAINT_GRID["cell_deg"])))
        self.base_te = np.linspace(-geometry.EXPO, geometry.EXPO, n_base + 1)
        self.base_coll = PolyCollection([], antialiaseds=False)
        self.base_coll.set_zorder(1)
        self.ax.add_collection(self.base_coll)
        self.grids = {1: _Grid(self.ax, side_t, side_y, 2), 2: _Grid(self.ax, up_t, up_y, 2),
                      3: _Grid(self.ax, (S.PATCH["theta_from"], S.PATCH["theta_to"]),
                               (S.PATCH["y_from"], S.PATCH["y_to"]), 2)}
        self._ranges = {1: (side_t, side_y), 2: (up_t, up_y)}
        # end marks, the tool
        self.marks = [Line2D([], [], color=LOOK["end_mark"], solid_capstyle="butt", zorder=5) for _ in range(4)]
        for m in self.marks:
            self.ax.add_line(m)
        self.gap = Line2D([], [], color=LOOK["ink"], zorder=8)
        self.ax.add_line(self.gap)
        # looks only: darker rims at the pipe's two ends; the ball as a sphere (a shadow under it, a small shine on it)
        rim = tuple(np.asarray(LOOK["pipe"]) * LOOK["edge_share"])
        self.rims = [Line2D([], [], color=rim, solid_capstyle="butt", zorder=4) for _ in range(2)]
        self.ball_shadow = Line2D([], [], marker="o", ls="none", mfc="black", mec="none", alpha=LOOK["ball_shadow"],
                                  zorder=9)
        self.ball = Line2D([], [], marker="o", ls="none", mfc=LOOK["ball"], mec=LOOK["background"], zorder=10)
        self.ball_shine = Line2D([], [], marker="o", ls="none", mfc="white", mec="none", zorder=11)
        for a in (*self.rims, self.ball_shadow, self.ball, self.ball_shine):
            self.ax.add_line(a)
            a.set_clip_on(False)
        # texts
        kw = dict(va="top", ha="left", transform=self.ax.transData, zorder=20)
        self.t_big = self.ax.text(0, 0, "", color=LOOK["ink"], weight="bold", **kw)
        self.t_words = self.ax.text(0, 0, "", color=LOOK["words"], weight="bold", **kw)       # the lab window's amber
        self.t_warn = self.ax.text(0, 0, "", color=LOOK["warning_ink"], weight="bold", **kw)  # dark on an amber box:
        self.t_warn.set_bbox(dict(boxstyle="round,pad=%g" % LOOK["warning_pad"], fc=LOOK["warning"], ec="none"))
        self.t_number = self.ax.text(0, 0, "", color=LOOK["soft"], weight="bold", **kw)       # apart from the words
        self.t_timer = self.ax.text(0, 0, "", color=LOOK["soft"], va="bottom", ha="left", zorder=20)
        self.t_center = self.ax.text(0, 0, "", color=LOOK["ink"], weight="bold", va="center", ha="center", zorder=20)
        self.t_title = self.ax.text(0, 0, "", color=LOOK["ink"], weight="bold", va="top", ha="center", zorder=20)
        self.t_text = self.ax.text(0, 0, "", color=LOOK["soft"], va="top", ha="center", zorder=20)
        self.t_low = self.ax.text(0, 0, "", color=LOOK["soft"], va="top", ha="left", zorder=20)
        self.t_high = self.ax.text(0, 0, "", color=LOOK["soft"], va="top", ha="right", zorder=20)
        self.t_hint = self.ax.text(0, 0, "", color=LOOK["soft"], va="top", ha="center", zorder=20)
        self.t_digits = [self.ax.text(0, 0, "", color=LOOK["soft"], va="top", ha="center", zorder=20) for _ in range(11)]
        self.scale_line = LineCollection([], colors=LOOK["soft"], zorder=6)
        self.ax.add_collection(self.scale_line)
        self.pointer = Polygon([[0, 0]], closed=True, fc=LOOK["marker"], ec="none", zorder=7)
        self.ax.add_patch(self.pointer)
        self.bar_back = Rectangle((0, 0), 1, 1, fc=LOOK["bar_back"], ec="none", zorder=4)
        self.bar_fill = Rectangle((0, 0), 0, 1, fc=LOOK["bar_fill"], ec="none", zorder=5)
        self.ax.add_patch(self.bar_back)
        self.ax.add_patch(self.bar_fill)
        self._share = 0.0
        self._last = {}
        self._view = None
        self._relayout()

    # ---- geometry -----------------------------------------------------------------------------------------------
    def _relayout(self):
        """Everything that depends on the figure's size: the fit of the pipe, the polygons, the fonts, the bar."""
        W, H = self.fig.bbox.width, self.fig.bbox.height
        self._size = (W, H, self.fig.dpi)
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(0, H)
        # the pipe's unit-square projection, fitted into the pipe box: one uniform scale, one offset
        theta = np.linspace(-geometry.EXPO, geometry.EXPO, 25)
        half = (geometry.Y_R - geometry.Y_L) / 2
        ys = np.array([geometry.Y_L - geometry.Y_C, geometry.Y_R - geometry.Y_C])
        edge = self.proj.unit(_surface(theta[:, None], ys[None, :])).reshape(-1, 2)
        lo, hi = edge.min(axis=0), edge.max(axis=0)
        bx, by, bw, bh = SLOT["pipe_box"]
        m = 1.0 - 2.0 * SLOT["pipe_margin"]
        self.scale = min(bw * W * m / (hi[0] - lo[0]), bh * H * m / (hi[1] - lo[1]))
        centre = np.array([(bx + bw / 2) * W, (by + bh / 2) * H])
        self.offset = centre - self.scale * (lo + hi) / 2
        for g in self.grids.values():
            g.layout(self._to_px)
        t, y = np.meshgrid(self.base_te, ys, indexing="ij")
        v = self._to_px(_surface(t, y))
        self.base_coll.set_verts(np.stack([v[:-1, :-1], v[1:, :-1], v[1:, 1:], v[:-1, 1:]], axis=2).reshape(-1, 4, 2))
        self.base_tc = 0.5 * (self.base_te[:-1] + self.base_te[1:])
        for rim, y_end in zip(self.rims, ys):               # the pipe's two ends, along its section
            e = self._to_px(_surface(theta, y_end))
            rim.set_data(e[:, 0], e[:, 1])
            rim.set_linewidth(LOOK["edge_px"] * H * 72.0 / self.fig.dpi)
        self._last.pop("base", None)
        for g in self.grids.values():
            g.last = None
        # fonts in pixels from the height, as emg/tv_panel.py
        for name, key in (("t_big", "big"), ("t_words", "words"), ("t_warn", "warning"), ("t_number", "number"),
                          ("t_timer", "timer"), ("t_center", "message"), ("t_title", "title"), ("t_text", "words"),
                          ("t_low", "scale"), ("t_high", "scale"), ("t_hint", "hint")):
            getattr(self, name).set_fontsize(self._pt(key))
        for d in self.t_digits:
            d.set_fontsize(self._pt("digit"))
        for name, text in (("t_big", "big"), ("t_words", "words"), ("t_warn", "warning"), ("t_number", "number")):
            top = SLOTS[text][1]
            getattr(self, name).set_position((SLOT["left_x"] * W, top * H))
            getattr(self, name).set_linespacing(SLOT["line_space"] - 0.2)
        self.t_timer.set_position((SLOT["left_x"] * W, SLOT["timer_text_y"] * H))
        self.bar_back.set_bounds(SLOT["bar_x"] * W, SLOT["bar_y"] * H, SLOT["bar_w"] * W, SLOT["bar_h"] * H)
        self.bar_fill.set_bounds(SLOT["bar_x"] * W, SLOT["bar_y"] * H, self._share * SLOT["bar_w"] * W, SLOT["bar_h"] * H)
        self.t_center.set_position((0.5 * W, ASK["message_y"] * H))
        self.t_title.set_position((0.5 * W, ASK["title_top"] * H))
        self.t_text.set_position((0.5 * W, ASK["text_top"] * H))
        self.t_hint.set_position((0.5 * W, ASK["hint_top"] * H))
        self.t_low.set_position((ASK["scale_x0"] * W, ASK["end_top"] * H))
        self.t_high.set_position((ASK["scale_x1"] * W, ASK["end_top"] * H))
        for t in (self.t_title, self.t_text, self.t_low, self.t_high, self.t_hint, self.t_center):
            t.set_linespacing(SLOT["line_space"] - 0.2)
        for m_ in self.marks:
            m_.set_linewidth(LOOK["mark_px"] * H * 72.0 / self.fig.dpi)
        self.gap.set_linewidth(LOOK["gap_px"] * H * 72.0 / self.fig.dpi)
        self.gap.set_dashes(LOOK["dash"])
        self.ball.set_markersize(LOOK["ball_px"] * H * 72.0 / self.fig.dpi)
        self.ball_shadow.set_markersize(LOOK["ball_px"] * H * 72.0 / self.fig.dpi)
        self.ball_shine.set_markersize(LOOK["ball_shine_share"] * LOOK["ball_px"] * H * 72.0 / self.fig.dpi)
        self.ball.set_markeredgewidth(LOOK["ball_edge_px"] * H * 72.0 / self.fig.dpi)
        self.scale_line.set_linewidth(LOOK["scale_px"] * H * 72.0 / self.fig.dpi)
        self._wrapped.clear()
        self._last.clear()
        self._probes = {}

    def _pt(self, key: str) -> float:
        return FONT[key] * self.fig.bbox.height * 72.0 / self.fig.dpi

    def _to_px(self, pts) -> np.ndarray:
        return self.proj.unit(pts) * self.scale + self.offset

    def project(self, theta_deg: float, y_rel: float, off: float = 0.0) -> tuple[float, float]:
        """Pixel position (x right, y up) of a point at theta and y on the pipe, `off` m outward of the surface."""
        v = self._to_px(_surface(theta_deg, y_rel, off))
        return float(v[0]), float(v[1])

    # ---- reads for the tests -------------------------------------------------------------------------------------
    def bar_fill_share(self) -> float:
        return self._share

    def strip_colours(self, k: int) -> np.ndarray:
        """The face colours the strip's cells have now, shape (cells, 3)."""
        return np.asarray(self.grids[k].coll.get_facecolor())[:, :3]

    # ---- drawing ------------------------------------------------------------------------------------------------
    def _wrap_to(self, key: str, text: str, width_share: float, weight: str = "normal") -> str:
        ck = (key, text, width_share, weight)
        if ck not in self._wrapped:
            pk = (key, weight)                              # one probe per font and weight: bold is wider
            if pk not in self._probes:
                self._probes[pk] = _probe(self.fig, key, weight)
                self._probes[pk].set_text("")
            self._wrapped[ck] = _wrap(self._probes[pk], _renderer(self.fig), text, width_share * self.fig.bbox.width)
        return self._wrapped[ck]

    def _set(self, art, key: str, text: str):
        if self._last.get(key) != text:
            art.set_text(text)
            self._last[key] = text

    def _show_only(self, names: set):
        every = {"pipe": [self.base_coll, self.gap, self.ball, self.ball_shadow, self.ball_shine, *self.rims,
                          *self.marks, *[g.coll for g in self.grids.values()]],
                 "left": [self.t_big, self.t_words, self.t_warn, self.t_number],
                 "ask": [self.t_title, self.t_text, self.t_low, self.t_high, self.t_hint, self.scale_line, self.pointer,
                         *self.t_digits],
                 "center": [self.t_center]}
        for group, arts in every.items():
            for a in arts:
                a.set_visible(group in names)

    def show(self, view: TvView) -> None:
        if view.screen not in SCREENS:
            raise ValueError("unknown screen %r" % view.screen)
        if (self.fig.bbox.width, self.fig.bbox.height, self.fig.dpi) != self._size:
            self._relayout()
        self._view = view
        sc = view.screen
        if sc == "pipe":
            self._show_only({"pipe", "left"})
            self._pipe(view)
        elif sc in ("question", "tlx"):
            self._show_only({"ask"})
            self._ask(view)
        else:
            self._show_only({"center"})
            text = {"message": view.message, "wait": self._wait, "pause": self._pause, "blank": ""}[sc]
            self._set(self.t_center, "center", self._wrap_to("message", text, ASK["wide"], "bold"))
        self._timer(view.timer if sc in ("pipe", "message") else None)

    def _timer(self, timer):
        W = self.fig.bbox.width
        if timer is None:
            self.t_timer.set_visible(False)
            self.bar_back.set_visible(False)
            self.bar_fill.set_visible(False)
            self._share = 0.0
            return
        s, total = timer
        self._share = min(1.0, max(0.0, s / total)) if total > 0 else 0.0
        for a in (self.t_timer, self.bar_back, self.bar_fill):
            a.set_visible(True)
        self.bar_fill.set_width(self._share * SLOT["bar_w"] * W)
        self._set(self.t_timer, "timer", self._timer_fmt.format(s=_whole(s), total=_whole(total)))

    def _pipe(self, v: TvView):
        W, H = self.fig.bbox.width, self.fig.bbox.height
        left_w = SLOT["left_w"]
        self._set(self.t_big, "big", self._wrap_to("big", v.big, left_w, "bold"))
        self._set(self.t_words, "words", self._wrap_to("words", v.words, left_w, "bold"))
        self._set(self.t_warn, "warn", self._wrap_to("warning", v.warning, left_w, "bold"))
        box = warning_box(v.warning_key)                    # blue: press harder; orange: press lighter (12 November)
        if self._last.get("warn_box") != box:
            self.t_warn.get_bbox_patch().set_facecolor(box)
            self._last["warn_box"] = box
        self._set(self.t_number, "number",
                  self._number_fmt.format(n=_whole(v.number)) if v.number is not None else "")
        # the pipe's body in its own colour and brightness (TV_LOOK pipe, pipe_share), lit as the cells: they draw over it
        body = (tuple(LOOK["pipe"]), LOOK["pipe_share"])
        if self._last.get("base") != body:
            shade, shine = _light(self.base_tc)
            c = np.clip((np.asarray(LOOK["pipe"])[None, :] * shade[:, None] + shine[:, None]) * LOOK["pipe_share"],
                        0.0, 1.0)
            self.base_coll.set_facecolor(c)
            self.base_coll.set_edgecolor(c)
            self._last["base"] = body
        dim = LOOK["inactive_share"]
        for g in self.grids.values():
            g.coll.set_visible(False)
        marks_for = None
        if v.strips == "both":
            for k, arr in ((1, v.paint1), (2, v.paint2)):
                use = v.active in (0, k)
                self.grids[k].update(arr, 1.0 if use else dim)
                self.grids[k].coll.set_zorder(3 if v.active == k else 2)
            if v.active in (1, 2):
                marks_for = v.active
        elif v.strips == "patch":
            self.grids[3].update(v.patch, 1.0)
        self._end_marks(marks_for)
        self._tool(v)

    def _end_marks(self, k):
        """Marks on the strip in use only. Visibility is set on every call: _show_only re-shows the whole pipe group each
        frame, so a cache of "hidden" would let old marks reappear at the old strip's ends."""
        for m in self.marks:
            m.set_visible(False)
        if k is None:
            return
        if self._last.get("marks") != k:
            (t0, t1), (y0, y1) = self._ranges[k]
            over = LOOK["mark_over"]
            tc, yc = 0.5 * (t0 + t1), 0.5 * (y0 + y1)
            ends = []
            if k == 1:                                    # strokes run along y; a bar across the width at each end
                ths = tc + (t1 - t0) / 2 * over * np.linspace(-1, 1, 5)
                for ye in (y0, y1):
                    ends.append(self._to_px(_surface(ths, ye)))
            else:                                         # strokes run around the pipe; a bar across the y width
                ys = yc + (y1 - y0) / 2 * over * np.linspace(-1, 1, 5)
                for te in (t0, t1):
                    ends.append(self._to_px(_surface(te, ys)))
            for i in range(2):
                self.marks[i].set_data(ends[i][:, 0], ends[i][:, 1])
            self._last["marks"] = k
        for m in self.marks[:2]:
            m.set_visible(True)

    def _tool(self, v: TvView):
        if v.tool is None:
            for a in (self.ball, self.ball_shadow, self.ball_shine, self.gap):
                a.set_visible(False)
            return
        theta, y, off = v.tool
        bx, by = self.project(theta, y, off)
        H = self.fig.bbox.height
        d, s = LOOK["ball_shadow_off"] * H, LOOK["ball_shine_off"] * H
        self.ball.set_data([bx], [by])
        self.ball_shine.set_data([bx - s], [by + s])        # looks only: its small shine
        for a in (self.ball, self.ball_shine):
            a.set_visible(True)
        if v.touching:                                      # on the pipe: no shadow (Ralph, 12 November, on the real
            self.gap.set_visible(False)                     # TV: a shadow under a touching ball made it look lifted)
            self.ball_shadow.set_visible(False)
        else:                                               # off the pipe: the dashed line to the surface, and the
            sx, sy = self.project(theta, y, 0.0)            # shadow on the surface where the tool would land
            self.gap.set_data([bx, sx], [by, sy])
            self.gap.set_visible(True)
            self.ball_shadow.set_data([sx + d], [sy - d])
            self.ball_shadow.set_visible(True)

    def _ask(self, v: TvView):
        W, H = self.fig.bbox.width, self.fig.bbox.height
        q = v.question or {}
        self._set(self.t_title, "title", self._wrap_to("title", q.get("title", ""), ASK["wide"], "bold"))
        self._set(self.t_text, "text", self._wrap_to("words", q.get("text", ""), ASK["wide"]))
        self._set(self.t_low, "low", self._wrap_to("scale", q.get("low", ""), ASK["end_w"]))
        self._set(self.t_high, "high", self._wrap_to("scale", q.get("high", ""), ASK["end_w"]))
        self._set(self.t_hint, "hint", self._wrap_to("hint", q.get("hint", ""), ASK["wide"]))
        n = int(q.get("n_marks", 0))
        if n < 2:
            self._last.pop("ticks", None)                 # the segments are cleared: draw them again when a scale returns
            self.scale_line.set_segments([])
            self.pointer.set_visible(False)
            for d in self.t_digits:
                d.set_visible(False)
            return
        x0, x1, y = ASK["scale_x0"] * W, ASK["scale_x1"] * W, ASK["scale_y"] * H
        xs = x0 + (x1 - x0) * np.arange(n) / (n - 1)
        half = ASK["tick_half"] * H
        segs = [[(x0, y), (x1, y)]] + [[(x, y - half), (x, y + half)] for x in xs]
        if self._last.get("ticks") != (n, W, H):
            self.scale_line.set_segments(segs)
            self._last["ticks"] = (n, W, H)
        mk = min(max(int(q.get("marker", 0)), 0), n - 1)
        mh = ASK["marker_half"] * H
        self.pointer.set_xy([(xs[mk], y + half * 1.15), (xs[mk] - mh, y + half * 1.15 + 1.6 * mh),
                             (xs[mk] + mh, y + half * 1.15 + 1.6 * mh)])
        self.pointer.set_visible(True)
        for i, d in enumerate(self.t_digits):
            show = n <= len(self.t_digits) and i < n
            d.set_visible(show)
            if show:
                d.set_position((xs[i], ASK["digit_top"] * H))
                self._set(d, "digit%d" % i, str(i))
