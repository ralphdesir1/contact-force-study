#!/usr/bin/env python
"""
tv_panel.py - the participant's screen for the guided session tools: a big word, a small line and a live bar.

    Panel()     full screen on the second monitor (the TV) if there is one, else a window on the laptop
    NoPanel()   nothing on any screen: for the tests, and the fallback if a window cannot open

The laptop's console keeps the keyboard: the panel never asks for the focus, and a key that lands on it anyway is passed on
through key(). Sizes are in pixels, worked out from the height of the screen, so a text that fits on one screen fits on
another (journal 2026-11-05: fonts in points overflowed on the TV).
"""
from __future__ import annotations

FONT = "Segoe UI"
# the study TV's look (study/settings.TV_LOOK, Ralph, 12 November): its dark background, the big word bold in its amber,
# the small line in its soft grey, the bar in its timer bar's colours, and "your best" in its marker's amber
BACK, WORDS, SOFT, BAR_BACK, BAR_FILL, BEST = "#1e2329", "#FAC775", "#c9d1d9", "#39424c", "#7FE7C4", "#FAC775"
LAPTOP_WINDOW = (960, 540)      # px, the size of the window when there is no TV


def dpi_aware():
    """Tell Windows this program counts real pixels, so the TV's real size is what it gets."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:           # noqa: BLE001  an older Windows, or already set
        pass


def other_monitor():
    """(left, top, width, height) of a monitor that is not the main one, or None."""
    import ctypes
    from ctypes import wintypes
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def one(_monitor, _dc, rect, _data):
        r = rect.contents
        found.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True
    ctypes.windll.user32.EnumDisplayMonitors(None, None, proto(one), 0)
    others = [m for m in found if (m[0], m[1]) != (0, 0)]
    return others[0] if others else None


def never_take_focus(root):
    """The console must keep the keys: on Windows a window with this style is not activated."""
    import ctypes
    GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000
    user32 = ctypes.windll.user32
    hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, user32.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_NOACTIVATE)


class NoPanel:
    """The same calls as Panel, and nothing on any screen."""

    def show(self, big="", small="", bar=None, best=None):
        pass

    def tick(self):
        pass

    def key(self):
        return None

    def close(self):
        pass


class Panel:
    def __init__(self, title="Session", hidden=False):
        import ctypes
        import tkinter as tk
        dpi_aware()
        monitor = None if hidden else other_monitor()
        console = ctypes.windll.user32.GetForegroundWindow()
        self.root = tk.Tk()
        self.root.title(title)
        if hidden:                                    # for measuring text: never on any screen
            self.root.withdraw()
            self.w, self.h = 1920, 1080
        elif monitor:
            x, y, self.w, self.h = monitor
            self.root.overrideredirect(True)
            self.root.geometry(f"{self.w}x{self.h}+{x}+{y}")
        else:
            self.w, self.h = LAPTOP_WINDOW
            self.root.geometry(f"{self.w}x{self.h}+60+60")
        self.canvas = tk.Canvas(self.root, width=self.w, height=self.h, bg=BACK, highlightthickness=0)
        self.canvas.pack()
        self.keys = []
        self.root.bind("<Key>", self._on_key)
        self.shown = None
        self.root.update()
        if not hidden:
            try:
                never_take_focus(self.root)
                ctypes.windll.user32.SetForegroundWindow(console)   # opening took the keyboard: give it back
            except Exception:                         # noqa: BLE001  keys that land here still work, through key()
                pass

    def _on_key(self, event):
        self.keys.append("enter" if event.keysym == "Return" else (event.char or "").lower())

    def key(self):
        return self.keys.pop(0) if self.keys else None

    def show(self, big="", small="", bar=None, best=None):
        """big: the word; small: the line above it; bar: from 0 to 1, or None for no bar; best: the mark on the bar, 0 to 1."""
        now = (big, small, None if bar is None else round(bar, 2), None if best is None else round(best, 2))
        if now == self.shown:
            return
        self.shown = now
        w, h, c = self.w, self.h, self.canvas
        c.delete("all")
        c.create_text(w / 2, h * 0.14, text=small, fill=SOFT, font=(FONT, -int(h * 0.07)), tags="text")
        c.create_text(w / 2, h * 0.42, text=big, fill=WORDS, font=(FONT, -int(h * 0.27), "bold"), tags="text")
        if bar is not None:
            left, right, top, bottom = w * 0.1, w * 0.9, h * 0.70, h * 0.84
            c.create_rectangle(left, top, right, bottom, fill=BAR_BACK, outline="")
            c.create_rectangle(left, top, left + (right - left) * min(max(bar, 0.0), 1.0), bottom, fill=BAR_FILL,
                               outline="")
            if best:
                x = left + (right - left) * min(best, 1.0)
                c.create_line(x, top - h * 0.02, x, bottom + h * 0.02, fill=BEST, width=max(4, int(h * 0.006)))
                c.create_text(x, bottom + h * 0.06, text="your best", fill=BEST, font=(FONT, -int(h * 0.04)), tags="text")

    def text_fits(self):
        """True if every text of the last show() stays on the screen."""
        for item in self.canvas.find_withtag("text"):
            x0, y0, x1, y1 = self.canvas.bbox(item)
            if x0 < 0 or y0 < 0 or x1 > self.w or y1 > self.h:
                return False
        return True

    def tick(self):
        self.root.update()

    def close(self):
        self.root.destroy()


def open_panel(title="Session"):
    """The panel, or NoPanel if no window can open: the guided tools go on without the TV."""
    try:
        return Panel(title)
    except Exception as exc:                          # noqa: BLE001
        print(f"  No window on the TV ({exc!r}). Going on without it.")
        return NoPanel()
