"""The laptop panel (PLAN section 1, "You, on the laptop"): what the experimenter reads during a session, as Tk labels in
the program's own window, which also holds the keyboard (session.py binds the keys).

From the top: the red lines (the shell's own in the build's order, then the engine's), each with what to do; the code;
the step ("14 of 41: main, group 2, round 2 of 3, help ON"); the clock against the plan; the words to say, with a DRAFT
tag beside words nobody has approved yet; what to do; the prompt (what the program waits for); what comes next; the
live line in a round; the last round's lamps; the keys that act now.

The live line follows the spec: the contact force, the hand's own press, the robot's press, help on or off, the guess's
error and the referee's trips, the shake reading against the guard's line and "the guard would have fired" once it has
(it only logs, D6), readings a second and gaps, and per muscle only a dot, alive or flat, no EMG size.

The texts are made by plain functions (view_texts and the ones it calls), so the tests read them without a window.
Every size is in settings.LAPTOP.
"""
from __future__ import annotations

import re

import settings as S

L = S.LAPTOP
COLOURS = {"background": "#1e2329", "ink": "#f2f4f6", "soft": "#c9d1d9", "red_back": "#9b1c1c", "red_ink": "#ffffff",
           "prompt": "#FAC775", "draft_back": "#d9822b", "draft_ink": "#1e2329", "live": "#7FE7C4"}
FONT = "Segoe UI"
NUMBER = re.compile(r"[-+]?\d+(?:[.,:]\d+)*")          # a number, a decimal or a clock time such as 1:48
MUSCLES = ("AD", "BB", "TB")                     # the three pairs (emg_config.MUSCLES), shown as dots
DOT_ALIVE, DOT_FLAT = "●", "○"         # a filled dot, an empty dot


def alive_dots(alive: dict) -> str:
    """Per muscle a dot: filled while its pair is alive, empty when flat or not heard from yet. No EMG size."""
    if not alive:
        return "EMG: no status yet"
    return "EMG " + "  ".join("%s %s" % (m, DOT_ALIVE if alive.get(m) else DOT_FLAT) for m in MUSCLES)


def live_text(live: dict, guard_line: float | None = None) -> str:
    """The round's live values (engine._live_view), a few short lines; only the dots between rounds."""
    dots = alive_dots(live.get("alive") or {})
    if "contact_N" not in live:
        return dots
    shake = "shake %.2f N" % live["sigma_N"] + (" (guard line %.1f N)" % guard_line if guard_line is not None else "")
    lines = ["contact %.1f N   hand %.1f N   robot %.1f N   help %s" % (live["contact_N"], live["hand_N"],
                                                                         live["robot_N"], live["help"]),
             "guess %.1f deg off, trips %d   %s" % (live["err_deg"], int(live["trips"]), shake),
             "%.0f readings a second, gaps over 5 ms %d%s   %s" % (live["rate"], int(live["gaps"]),
                                                                  "" if live.get("link_ok", True) else "   LINK NOT OK",
                                                                  dots)]
    if live.get("W"):
        lines[0] += "   tool weight %.1f N" % live["W"]
    if live.get("safe"):                         # "(U)" only when U was pressed (the final review's I1)
        why = live.get("safe_why") or ""
        lines.append("SAFE%s: help off, damper 50" % (" (U)" if why == "U" else " (the robot loop's own stop: %s)" % why
                                                       if why else ""))
    if live.get("shake_would_fire"):
        lines.append("The shake guard would have fired in this round (it only logs, D6).")
    return "\n".join(lines)


def lamps_text(lamps: dict) -> str:
    """The last round's lamps (engine._lamps_view)."""
    if not lamps:
        return "Lamps: no round yet."
    if lamps.get("recorded"):                    # a run that had failed already: its lamps ask for nothing (lamps.json)
        return "Lamps %s: recorded only (the run failed)" % lamps.get("folder", "")
    if "all_ok" not in lamps:
        return "Lamps %s: %s" % (lamps.get("folder", ""), "being checked" if lamps.get("pending") else "not asked yet")
    parts = ["%s %s" % (name, lamps[name]) for name in ("robot", "emg", "sync", "help") if name in lamps]
    return "Lamps %s: %s%s" % (lamps["folder"], "OK" if lamps.get("all_ok") else "REDO",
                              ("   " + ", ".join(parts)) if parts else "")


def view_texts(view, guard_line: float | None = None) -> dict:
    """Every label's text for an engine.LaptopView (the shell has put its own red lines on top of the engine's)."""
    return {"red": view.red, "title": view.title, "step": view.step, "clock": view.clock, "say": "\n".join(view.say),
            "draft": "DRAFT" if view.draft else "", "do": "\n".join(view.do), "prompt": view.prompt,
            "next": view.next, "live": live_text(view.live or {}, guard_line), "lamps": lamps_text(view.lamps or {}),
            "keys": "Keys: " + view.keys if view.keys else ""}


class LaptopPanel:
    """The labels in the Tk root. show(view) changes a label only when its text changed, so nothing flickers."""

    ORDER = ("red", "title", "step", "clock", "say", "do", "prompt", "next", "live", "lamps", "keys")

    def __init__(self, root, guard_line: float | None = None, width_px: int | None = None):
        import tkinter as tk
        self.root, self.guard_line = root, guard_line
        c = COLOURS
        root.configure(bg=c["background"])
        width = width_px or root.winfo_width() or root.winfo_screenwidth()
        wrap = int(L["wrap"] * width)
        pad = L["pad"]
        styles = {"red": (L["red"], "bold", c["red_ink"], c["red_back"]),
                  "title": (L["small"], "normal", c["soft"], c["background"]),
                  "step": (L["step"], "bold", c["ink"], c["background"]),
                  "clock": (L["text"], "normal", c["soft"], c["background"]),
                  "say": (L["say"], "normal", c["ink"], c["background"]),
                  "do": (L["text"], "normal", c["soft"], c["background"]),
                  "prompt": (L["step"], "bold", c["prompt"], c["background"]),
                  "next": (L["text"], "normal", c["soft"], c["background"]),
                  "live": (L["text"], "normal", c["live"], c["background"]),
                  "lamps": (L["text"], "normal", c["ink"], c["background"]),
                  "keys": (L["small"], "normal", c["soft"], c["background"])}
        self.labels, self.shown = {}, {}
        self.fonts = {name: (styles[name][0], styles[name][1]) for name in self.ORDER}
        self.fonts["draft"] = (L["small"], "bold")
        self.scale, self._fit_due = 1.0, None
        for name in self.ORDER:
            size, weight, ink, back = styles[name]
            if name == "say":                         # the words to say, with the DRAFT tag beside them
                self.say_row = tk.Frame(root, bg=back)
                self.labels["say"] = tk.Label(self.say_row, text="", font=(FONT, size, weight), fg=ink, bg=back,
                                              justify="left", anchor="w", wraplength=int(L["say_wrap"] * width))
                self.labels["say"].pack(side="left", fill="x", expand=True)
                self.labels["draft"] = tk.Label(self.say_row, text="", font=(FONT, L["small"], "bold"),
                                                fg=c["draft_ink"], bg=c["draft_back"])
                continue
            self.labels[name] = tk.Label(root, text="", font=(FONT, size, weight), fg=ink, bg=back, justify="left",
                                         anchor="w", wraplength=wrap, padx=pad, pady=pad // 2)
        self._pack()
        root.bind("<Configure>", lambda event: self._fit_soon() if event.widget is root else None, add="+")

    def _fit_soon(self):
        """Fit once the window has settled (a drag or a maximise sends many Configure events)."""
        if self._fit_due is not None:
            self.root.after_cancel(self._fit_due)
        self._fit_due = self.root.after(L["fit_wait_ms"], self._fit)

    def _fit(self):
        """Wrap the text at the window's real width, then make every font smaller in steps until all rows fit the
        window's height above the taskbar (a long step, a maximised or a smaller window), never below L["min_scale"]."""
        self._fit_due = None
        width, height = self.root.winfo_width(), self.root.winfo_height()
        if width <= 1 or height <= 1:                 # not drawn yet: the first Configure fits it
            return
        height = fit_height(height, self.root.winfo_rooty(), work_area_bottom())
        for name, label in self.labels.items():
            label.configure(wraplength=int(L["say_wrap" if name == "say" else "wrap"] * width))
        scale = 1.0
        while True:
            for name, (size, weight) in self.fonts.items():
                self.labels[name].configure(font=(FONT, max(L["min_font"], round(size * scale)), weight))
            self.root.update_idletasks()
            if self.root.winfo_reqheight() <= height or scale <= L["min_scale"]:
                break
            scale = max(L["min_scale"], scale - L["scale_step"])
        self.scale = scale

    def _pack(self):
        """Every row in its order; the red row and the DRAFT tag only while they have text."""
        for name in self.ORDER:
            (self.say_row if name == "say" else self.labels[name]).pack_forget()
        self.labels["draft"].pack_forget()
        for name in self.ORDER:
            if name == "red" and not self.shown.get("red"):
                continue
            if name == "say":
                self.say_row.pack(side="top", fill="x", padx=L["pad"], pady=L["pad"])
                if self.shown.get("draft"):
                    self.labels["draft"].pack(side="left", anchor="n", padx=L["pad"])
                continue
            self.labels[name].pack(side="top", fill="x")

    def show(self, view) -> None:
        texts = view_texts(view, self.guard_line)
        layout = bool(texts["red"]) != bool(self.shown.get("red")) or bool(texts["draft"]) != bool(
            self.shown.get("draft"))
        refit = layout
        for name, text in texts.items():
            if self.shown.get(name) != text:
                self.labels[name].configure(text=text)
                refit = refit or text_shape(text) != text_shape(self.shown.get(name))   # new words, not numbers
                self.shown[name] = text
        if layout:
            self._pack()
        if refit:
            self._fit_soon()


def text_shape(text: str) -> str:
    """A row's text with every number as "#". The panel refits when this changes (new words, a line more or less), not
    when only a countdown or a force reading ticks over (review of 12 November, F4 and F5)."""
    return NUMBER.sub("#", text or "")


def fit_height(window_h: int, root_y: int, work_bottom: int | None) -> int:
    """The height the rows must fit: the window's inside, less any part under the taskbar. work_bottom is where the
    screen's work area ends, in the same pixels as root_y (the inside's top). On this laptop the panel's inside reached
    about 34 px under the taskbar (review of 12 November, F6)."""
    if work_bottom is None:
        return window_h
    visible = work_bottom - root_y
    return min(window_h, visible) if visible > 0 else window_h


def work_area_bottom() -> int | None:
    """Where the primary screen's work area ends, above the taskbar (SPI_GETWORKAREA), or None where it cannot be read
    (then the rows fit the window as it is)."""
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            return int(rect.bottom)
    except (AttributeError, OSError, ValueError):     # not Windows, or no user32
        pass
    return None


__all__ = ["LaptopPanel", "text_shape", "fit_height", "work_area_bottom", "view_texts", "live_text", "lamps_text", "alive_dots", "COLOURS"]
