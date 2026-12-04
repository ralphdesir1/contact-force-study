"""The round inside the build's loop: what runs in the loop process in place of the build's steps (PLAN section 3).

It uses only what the build's own tests use: the help switches through ctrl.pending (set while the tool is still, the
build's rule 6k), U through the build's common_key, the end ramp through ctrl.stop_press (D3), and ctrl.note. It never
switches the help on by itself after it is made, never beeps, and puts nothing on the build's TV line.

Keys from the program (all noted in keys.csv with the full key string as the key):
    u                                   the build's U: help off at once, damper 50; nothing brings the help back
    end                                 the round's end: ctrl.stop_press once (D3: in contact the press ramps to 0 over 1 s)
    phase:<n>:<name>                    the phase column of every sample from now on (PHASES below)
    beat:<t_b>:<period>:<n_count>:<n1>:<n2>   the beat the program started, t_b in perf_counter seconds
Esc never comes here: the build's loop handles it (stop_press again, then the shutdown and the save).
"""
from __future__ import annotations

from steps import Session

# The phase numbers written into the samples' phase column (BUILD_PLAN Task 3; the engine of Task 6 sends them).
PHASES = {1: "arm", 2: "ready", 3: "countin", 4: "strip1", 5: "strip2", 6: "ending", 7: "free"}
HELP_KEYS = ("h_press", "h_stroke")


class RoundSession(Session):
    """One round. The help is set once, at creation, for the whole round; the controller switches it in at the first
    reading where the tool is still, as every build session does."""

    def __init__(self, cfg, ctrl, say):
        super().__init__(cfg, ctrl, say)
        self.phase_name = "arm"
        self.beat: tuple[float, float, int, int, int] | None = None
        self.t_end = None                    # perf_counter time of the "end" key, None before
        ctrl.pending = dict(h_press=cfg.help, h_stroke=cfg.help, phase=1)

    def key_line(self):
        return ""

    def on_key(self, key, now):
        c = self.ctrl
        if key == "u":
            c.note(now, key, "U again: already safe" if c.is_safe else "U: help off at once, damper 50")
            self.common_key(key, now)                     # the build's U, unchanged
            return
        if key == "end":
            self._end(now)
            return
        parts = str(key).split(":")                     # nothing a key holds may raise inside the robot's loop
        if parts[0] == "phase":
            self._phase(key, parts, now)
        elif parts[0] == "beat":
            self._beat(key, parts, now)
        else:
            c.note(now, key, "ignored: not a key of the round")

    def _end(self, now):
        c = self.ctrl
        if self.t_end is not None:
            c.note(now, "end", "ignored: the round has already ended")
            return
        self.t_end = now
        c.note(now, "end", "the round's end: the press ramps off in contact (D3)")
        if c.pending is not None:            # a help setting still waiting for a still tool must not switch on after the end
            left = {k: v for k, v in c.pending.items() if k not in HELP_KEYS}
            c.pending = left or None
        c.stop_press(now)

    def _phase(self, key, parts, now):
        c = self.ctrl
        try:
            n = int(parts[1])
            ok = len(parts) == 3 and PHASES.get(n) == parts[2]
        except (IndexError, ValueError):
            ok = False
        if not ok:
            c.note(now, key, "ignored: not a phase of the round")
            return
        c.phase = n
        if c.pending is not None and "phase" in c.pending:
            c.pending["phase"] = n           # or a setting still waiting would put an older phase back later
        self.phase_name = parts[2]
        c.note(now, key, f"phase {n}, {parts[2]}")

    def _beat(self, key, parts, now):
        c = self.ctrl
        try:
            if len(parts) != 6:
                raise ValueError(key)
            beat = (float(parts[1]), float(parts[2]), int(parts[3]), int(parts[4]), int(parts[5]))
            if not beat[1] > 0.0 or min(beat[2:]) < 0:
                raise ValueError(key)
        except ValueError:
            c.note(now, key, "ignored: not a beat")
            return
        self.beat = beat
        c.note(now, key, f"first tick at {beat[0] - c.t0:.4f} s of this run, every {beat[1]:g} s, "
                         f"{beat[2]} count-in, {beat[3]} and {beat[4]} strokes")

    def after_reading(self, now):
        self.ctrl.switched = False           # the build beeps here; the round does not: the help switches in silence


__all__ = ["RoundSession", "PHASES"]
