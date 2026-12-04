"""TEST SETUP: what each test asks for, step by step, and how each run is set up.

    configure(mode, args)   the Cfg of a test: which pieces act, which are logged, which are off (the grid of the map)
    make_session(cfg, ctrl) the steps and trials of a test: short TV lines, keys, when a step may end

A session runs inside the loop process and talks to the window by short text messages only, so a blind test cannot
leak its state through the window: the window is never told. TV lines are short and are measured against the TV window
in test_modes.py: on 4 November two steps were lost, and on 5 November text ran off the screen.

Keys: SPACE press on or off, S stroke help on or off, E ramp the press off over 1 s (D3), M next step, U safe (help off,
damper 50), Esc end and save. T1's law and the blind tests use fewer; the TV's key line shows what works in each.
"""
import random

import numpy as np

from controller import Cfg
from setup_scene import TOP_BAND, TOUCH, depth_into_pipe, known_normal, scene

SHAKE_STEPS = [("light", 0.0), ("light", 0.20), ("light", 0.35), ("light", 0.50),
               ("firm", 0.0), ("firm", 0.20), ("firm", 0.35), ("firm", 0.50)]    # T1's steps (stroke_window_test.py)
MIN_STEP_S = 15.0        # s of stroking in the band before M ends a step in T1 (stroke_window_test.py, version 4)
TARGET_L = 0.20          # m between the two stroke target lines (stroke_window_test.py)
PULSE_MS = (0.0, 1.0, 2.0, 5.0, 10.0, 20.0)     # matrix part 3: 1, 2, 5, 10, 20 ms; 0 ms = catch trials (added in the map)
PULSE_REPS = 5           # trials per length and condition, GUESS: 60 trials take about 5 minutes
PULSE_AFTER_S = (1.5, 3.0)   # s from "feel for it" to the pulse, GUESS: the moment cannot be guessed, and the line can be read
ANSWER_AFTER_S = 1.0     # s from the pulse to the answer, GUESS
ARM_S = 2.0              # s the conditions must hold before a trial starts, GUESS: time to read the trial's line (Ralph,
#                          2026-11-11: at 0.5 s the text went by too fast)
AIR_PUSH_N = 15.0        # N, a false "touching" in the air would push the level, F_d (matrix part 3, P6)
AIR_CLEAR = 0.03         # m clear of every surface in the air block, GUESS: a pulse moves the tool 1 mm at most
AIR_STILL = 0.02         # m/s, the speed that counts as still (part 5's V_MOVE)
PRESS_MIN = 5.0          # N of robot press before a pressed trial starts, GUESS: enough to feel it go
READY_S = 0.5            # s the press must be on before a lift-off counts, GUESS: enough for the ramp and a relax
V_AFTER_S = 0.1          # s after the 1 mm line that the speed away is read: test P3 of 2026-11-03 read it so
LEAVE_CLEAR = 0.02       # m off the pipe that ends a lift-off, GUESS (LAB_TESTS L4: lift 2 to 3 cm)
KEY_GUARD_S = 1.0        # s, GUESS, Windows' longest delay before a held key repeats: M has no way back
AIR_MOVE_S = 20.0        # s moving in the air in test 0, GUESS: enough readings to see the gaps
RELAX_S = 10.0           # s of the first press in test 0, GUESS
AIR_B2_S = 30.0          # s of fast moves in the air in test 4, GUESS
STEER_STROKE_S = 30.0    # s of strokes per step in test 6, GUESS: part 4's check names no time
CAP_STROKE_S = 20.0      # s of strokes per step in test 8, GUESS
LEAVE_EACH = 10          # lift-offs per rule in test 1 (LAB_TESTS_2026-11-05.md, L3)
END_RAMPS = 3            # end ramps after them, GUESS: D3 asks for the check, not a count
DRY_LEAVE_EACH, DRY_END_RAMPS = 3, 1      # a dry run is short
W_LAB = 24.5             # N, the 2.5 kg weight tested at the lab on 2026-10-29 (DECISIONS.md, the tool weight rows)
WEIGHT_STILL_S = 15.0    # s before M ends the weight's still hold, GUESS: 10 s still plus the slide that earns trust
# the blind friction test (TEST SETUP): one trial per run, the friction set by friction_blind.py when the run starts
FEEL_STROKE_S = 20.0     # s of sideways strokes per trial, GUESS: 10 strokes at 30 a minute
FEEL_DEG = 0.0           # deg up the pipe of its strip: the pipe's middle, where step 1 lands (Ralph felt it moving sideways, 10 Nov)
STRIP_M = 0.30           # m, a sideways strip's length (STUDY_NOW_2026-11-10.md: strips 30 cm long)
RATINGS = {"1": "too slippery", "2": "about right", "3": "too sticky"}     # the rule of the README counts "3"
# the course check (TEST SETUP): the study's help-on round on its two strips (DESIGN_HANDOFF_2026-11-06.md, checks 4 and 5)
UPDOWN_DEG = (-40.0, 30.0)   # deg, the up-and-down strip at the pipe's middle (STUDY_NOW_2026-11-10.md, the code's defaults)
SIDE_DEG = -20.0             # deg, the sideways strip (STUDY_NOW_2026-11-10.md)
COURSE_STROKES = 10          # strokes per strip and grip, GUESS: 20 s at 30 a minute
COURSE_STROKE_S = 15.0       # s of stroking before M ends a strip, GUESS: 10 strokes take 20 s, the turns are slow
LIMP_DEG = (-35.0, 0.0, 30.0)    # deg, the limp arm's spots (DESIGN_HANDOFF_2026-11-06.md, check 5)
LIMP_S = 10.0                # s of each limp rest, GUESS: the handoff names no time


class Step:
    def __init__(self, text, settings=None, min_moving=0.0, min_wait=0.0):
        self.text, self.settings = text, settings or {}
        self.min_moving, self.min_wait = min_moving, min_wait


def configure(mode, a):
    """The test's Cfg from the command line `a` (argparse namespace). The grid of the map, in code."""
    base = dict(mode=mode, dry=a.dry_run, mu=a.mu, seed=a.seed, out=a.out or "", v_hold=a.v_hold, fade_lo=a.fade_lo,
                fade_hi=a.fade_hi, ds_hold=a.ds_hold, t_trust=a.t_trust, window=a.window, gate_acts=a.gate_acts, guard_acts=a.guard_on,
                inject_freeze=a.inject_freeze, firm_only=a.firm_only, top_27=a.top_27, gains=tuple(a.gains or ()),
                go_on_refused=a.go_on_refused, blind=getattr(a, "blind", False), label=getattr(a, "label", "") or "")
    if a.normal and mode != "leave":
        raise SystemExit("--normal is for --leave only: the other tests are set as in the map, and only these are dry-run")
    if a.no_referee and mode != "hold":
        raise SystemExit("--no-referee is for --hold only: wherever else hold is live the referee stays on")
    t1 = mode in ("guard", "third")
    if a.tool_weight is not None and mode != "weight":
        raise SystemExit("--tool-weight is for --weight only: the other tests' rules assume no weight (a press at the level plus "
                         "3 N, help off pressing nothing, a pulse that replaces the whole push)")
    W = a.tool_weight if a.tool_weight is not None else (W_LAB if mode == "weight" else 0.0)
    if mode == "weight" and W <= 0.0:
        raise SystemExit("--weight checks the tool weight: give it more than 0 N")
    base["W"] = W
    if t1 and a.joined:
        raise SystemExit("T1 ran five queries: the third cause's test changes only the loop")
    joined = (a.joined or mode == "b2") and not a.no_joined      # test 4's check asks for one query (journal 2026-10-31)
    base["joined"] = joined
    if mode == "bringup":
        return Cfg(F_d=5.0, normal="known", **base)              # 5 N, GUESS: the first press on the new loop, low
    if mode == "leave":
        return Cfg(normal=a.normal or "known", referee=a.normal == "hold", **base)   # hold live always has the referee
    if mode == "fence":
        return Cfg(normal="hold", referee=True, **base)          # the referee acts only on the pipe, so g_wall still shows
    if mode == "guard":
        return Cfg(normal="known", t1_law=True, press="off", referee=True, fence=False, **base)   # as T1 ran: --known
    if mode == "b2":
        return Cfg(normal="known", **base)
    if mode == "switch":
        return Cfg(normal="known", **base)
    if mode == "steer":
        return Cfg(press="D", normal="known", **base)
    if mode == "third":                                          # T1 as it ran: --shake --mu 0.4 --band 45 60 --known
        return Cfg(normal="known", t1_law=True, press="off", referee=True, fence=False, band=TOP_BAND, **base)
    if mode == "cap":
        return Cfg(normal="known", **base)
    if mode == "hold":
        return Cfg(normal="hold", referee=not a.no_referee, **base)
    if mode == "weight":                                         # the weight block's law: hold live, as test 9
        return Cfg(normal="hold", referee=True, **base)
    if mode in ("feel", "course", "emgpress"):                   # the study's controller: hold live, as tests 9 and 10;
        refuse_changes(mode, a)                                  # emgpress (test 13) switches both helps off in its session
        return Cfg(normal="hold", referee=True, **base)
    raise ValueError(mode)


def refuse_changes(mode, a):
    """Tests 11 and 12 run the study's controller as study/settings.py sets it: a flag that changes the controller is a
    different test, so it is refused (independent review, 2026-11-11). The friction is the scene, not the controller."""
    from law import DS_HOLD, FADE_HI, FADE_LO, T_TRUST, V_HOLD, WINDOW
    changed = [flag for flag, on in (("--gate-acts", a.gate_acts), ("--guard-on", a.guard_on), ("--joined", a.joined),
                                     ("--no-joined", a.no_joined), ("--inject-freeze", a.inject_freeze),
                                     ("--firm-only", a.firm_only), ("--gains", bool(a.gains)), ("--top-27", a.top_27),
                                     ("--window", a.window != WINDOW), ("--v-hold", a.v_hold != V_HOLD),
                                     ("--fade-lo", a.fade_lo != FADE_LO), ("--fade-hi", a.fade_hi != FADE_HI),
                                     ("--ds-hold", a.ds_hold != DS_HOLD), ("--t-trust", a.t_trust != T_TRUST)) if on]
    if changed:
        raise SystemExit(f"{', '.join(changed)}: not for --{mode}, which runs the study's controller as study/settings.py sets it")


class Session:
    """One test's progress. Lives in the loop process; owns nothing but steps, trials and TV lines."""

    def __init__(self, cfg, ctrl, say):
        self.cfg, self.ctrl, self.say = cfg, ctrl, say
        self.done = False
        self.results = []
        self.pulse_request = None
        self.scale = 0.1 if cfg.dry else 1.0     # dry runs are short; nothing else differs
        self.t_key = {}

    def key_line(self):
        return "U stop     Esc end"

    def need_s(self):
        return 0.0

    def finish(self, now, why):
        self.done = True
        self.ctrl.pending = dict(phase=99, h_stroke=False)
        self.ctrl.note(now, "end", why)

    def stop(self, now, why):
        """U, and the window going silent: everything off, and the run is over. Nothing brings the help back."""
        self.ctrl.safe(now, why)
        self.ctrl.beep(1)
        if not self.done:
            self.finish(now, f"stopped: {why}")
        self.say("Stopped: press Esc.", "")

    def repeated(self, key, now):
        """A held key repeats, and a double tap is two: M has no way back, and SPACE would toggle twice. Every press
        counts as the last one, so a key held for seconds fires once."""
        last = self.t_key.get(key, -1e9)
        self.t_key[key] = now
        return now - last < KEY_GUARD_S

    def common_key(self, key, now):
        """U works in every state of every test."""
        if key == "u":
            if not self.ctrl.is_safe:
                self.stop(now, "U")
            return True
        return False

    def on_key(self, key, now):
        self.common_key(key, now)

    def after_reading(self, now):
        c = self.ctrl
        if c.switched:
            c.switched = False
            if not self.done:
                c.beep(1)


class StepSession(Session):
    """Steps in order. M ends a step once its time is in; the next step's settings go in while the tool is still."""

    def __init__(self, cfg, ctrl, say, steps):
        super().__init__(cfg, ctrl, say)
        self.steps = steps
        self.i = 0
        self.t_step = None
        ctrl.pending = dict(steps[0].settings, phase=1)
        self.show()

    def key_line(self):
        if self.cfg.t1_law:
            return "M next step     U stop     Esc end"
        return "SPACE press   S help   E ramp off   M next step   U stop   Esc end"

    def need_s(self):
        return self.steps[self.i].min_moving * self.scale if self.i < len(self.steps) else 0.0

    def show(self, note=""):
        self.say(f"Step {self.i + 1} of {len(self.steps)}\n{self.steps[self.i].text}", note)

    def on_key(self, key, now):
        if self.common_key(key, now):
            return
        c = self.ctrl
        if self.done or not c.scene_on or self.repeated(key, now):
            return
        step = self.steps[self.i]
        if key == "m":
            if c.pending is not None:
                return
            if self.t_step is None:
                self.t_step = now
            waited = now - self.t_step
            if c.moving_s < step.min_moving * self.scale:
                self.show(f"keep going: {c.moving_s:.0f} of {step.min_moving * self.scale:.0f} s so far")
                return
            if waited < step.min_wait * self.scale:
                self.show(f"keep going: {waited:.0f} of {step.min_wait * self.scale:.0f} s so far")
                return
            c.note(now, "m", f"end of step {self.i + 1}")
            c.beep(2)
            self.i += 1
            self.t_step = None
            if self.i < len(self.steps):
                c.pending = dict(self.steps[self.i].settings, phase=self.i + 1)
                self.show()
            else:
                self.finish(now, "all steps done")
                self.say("All done: press Esc.", "")
        elif self.cfg.t1_law:
            return                                       # as T1: only M, U and Esc
        elif key == " ":
            if c.h_press:
                c.h_press = False
                c.note(now, "space", "press off")
            else:
                c.request_help("press")
                c.note(now, "space", "press on")
            c.beep(1)
        elif key == "s":
            if c.h_stroke:
                c.h_stroke = False
                c.note(now, "s", "stroke help off")
            else:
                c.request_help("stroke")
                c.note(now, "s", "stroke help on")
            c.beep(1)
        elif key == "e" and c.h_press:
            c.start_end_ramp(now)
            c.beep(1)

    def after_reading(self, now):
        super().after_reading(now)
        c = self.ctrl
        if self.t_step is None and c.pending is None and c.scene_on and not self.done:
            self.t_step = now                            # M does nothing before the scene is on, so neither does a wait
        if c.flagged and not self.done:
            self.finish(now, "shake guard fired")
            self.say("Guard fired: help off, damper on.\nPress Esc.", "")


# --- the tests made of plain steps ----------------------------------------------------------------------------------------

def bringup_steps():
    return [Step(f"Hold the handle in the air.\nMove around for {AIR_MOVE_S:.0f} s. Then press M.", min_wait=AIR_MOVE_S),
            Step(f"Press on the pipe's middle.\nPress SPACE: the robot presses 5 N.\nRelax for {RELAX_S:.0f} s. Then press M.",
                 min_wait=RELAX_S),
            Step("Lift off slowly. Land again.\nLift off again. Then press M."),
            Step("Land. If the press is off, press SPACE.\nPress E: the press ramps off.\nThen press M.")]


def t1_steps(firm_only=False, gains=()):
    pairs = [(g, G) for g in ("light", "firm") for G in gains] if gains else SHAKE_STEPS
    steps = []
    for grip, G in pairs:
        if firm_only and grip != "firm":
            continue
        hand = "LIGHT grip (fingertips)" if grip == "light" else "FIRM grip (whole hand)"
        how = "Help OFF" if G == 0 else f"Stroke help G {G:.2f}"
        steps.append(Step(f"{hand}\n{how}\nStrokes from line to line, one per beat.\nKeep the ball ABOVE the green line.\n"
                          "At 15 of 15 s: stop, then press M.", dict(G=G, h_stroke=G > 0), min_moving=MIN_STEP_S))
    return steps


def guard_steps():
    def top(G):
        return Step(f"FIRM grip (whole hand)\nStroke help G {G:.2f}\nStrokes from line to line, one per beat.\n"
                    "Keep the ball ABOVE the green line.\nAt 15 of 15 s: stop, then press M.",
                    dict(G=G, h_stroke=True, band=TOP_BAND), min_moving=MIN_STEP_S)
    return [Step("FIRM grip (whole hand)\nStroke help G 0.20\nStrokes from line to line, one per beat,\n"
                 "in the MIDDLE of the pipe.\nAt 15 of 15 s: stop, then press M.",
                 dict(G=0.20, h_stroke=True, band=None), min_moving=MIN_STEP_S), top(0.35), top(0.50)]


def fence_steps():
    on = dict(h_press=True, h_stroke=True)
    return [Step("Go to the pipe's middle.\nStroke until the robot presses.\nThen press M.", on),
            Step("Slide LEFT along the pipe, slowly,\ninto the end wall. Come back.\nThen press M.", on),
            Step("Slide RIGHT along the pipe, slowly,\ninto the end wall. Come back.\nThen press M.", on),
            Step("Lift off.\nTouch the FLOOR and slide on it.\nThen press M.", on),
            Step("Touch the CEILING and slide on it.\nThen press M.", on),
            Step("Touch the CHEST-SIDE face\nand slide on it.\nThen press M.", on),
            Step("Touch the LEFT end wall from the air.\nThen the RIGHT end wall.\nThen press M.", on),
            Step("On the pipe: slide up past its top\nonto the wall behind. Come back down.\nThen press M.", on)]


def b2_steps():
    return [Step(f"In the air, touch nothing.\nMove fast, shake, stop. {AIR_B2_S:.0f} s.\nThen press M.", min_wait=AIR_B2_S),
            Step("Light touches.\nTap the pipe 20 times at about 2 N\n(contact shows it). Then press M."),
            Step("Press about 15 N by hand.\nPull away FAST, brake.\n20 times. Then press M."),
            Step("SPACE: the robot presses. Relax.\nSPACE: given back. Pull away FAST.\n10 times. Then press M.")]


def steer_steps():
    s = f"{STEER_STROKE_S:.0f} s"
    return [Step(f"Help OFF.\nPress about 15 N by hand.\nStrokes from line to line, {s}.\nThen press M.",
                 dict(G_D_target=0.0, h_press=True), min_moving=STEER_STROKE_S),
            Step(f"Steering G 0.5.\nThe same strokes, {s}.\nIf it shakes: U. If calm: press M.",
                 dict(G_D_target=0.5, h_press=True), min_moving=STEER_STROKE_S),
            Step(f"Steering G 1.\nThe same strokes, {s}.\nIf it shakes: U. Then press M.",
                 dict(G_D_target=1.0, h_press=True), min_moving=STEER_STROKE_S)]


def cap_steps(top_27):
    s = f"{CAP_STROKE_S:.0f} s"
    steps = [Step(f"Help OFF.\nPress about 15 N by hand.\nStrokes from line to line, {s}.\nThen press M.",
                  dict(h_press=False, h_stroke=False), min_moving=CAP_STROKE_S)]
    for fd in (15.0, 20.0) + ((27.0,) if top_27 else ()):
        steps.append(Step(f"Level {fd:.0f} N. Relax your hand.\nStrokes from line to line, {s}.\nStop. Pull gently, 3 times."
                          "\nThen press M.", dict(F_d_target=fd, h_press=True, h_stroke=True), min_moving=CAP_STROKE_S))
    return steps


def hold_steps():
    on = dict(h_press=True, h_stroke=True)
    return [Step("START\nGo to the pipe's middle.\nStroke until the robot presses.\nRelax, just steer. Then press M.", on),
            Step("HOLDS\n3 strokes along the pipe. Stop. Hold 5 s.\nDo this at the left end, the middle,\n"
                 "and the right end. Then press M.", on),
            Step("UP AND DOWN\nSlowly bottom to top and back.\nDo this 3 times.\nHold 5 s at the top, 5 s at the bottom.\n"
                 "Then press M.", on),
            Step("VERY SLOW\nMove up the pipe about 3 cm, under 1 cm/s\n(watch the speed). Stop. Hold still 5 s.\n"
                 "Do the same going down.\nDo all of this twice. Then press M.", on),
            Step("SHORT SCRUBS\n10 short scrubs up and down, 5 cm long.\nStop. Hold still 5 s.\n"
                 "10 short scrubs left and right, 5 cm long.\nStop. Hold still 5 s. Then press M.", on),
            Step("LANDINGS\nLift the tool 2 to 3 cm off the pipe.\nLand. Stroke a little.\nDo this 10 times,\n"
                 "at different spots. Then press M.", on)]


def weight_steps():
    """Test 10 with the weight block's law (Ralph, 2026-11-11, "you hold the tool"): the robot presses and never holds the
    tool's weight. Still holds and rounds with the tool carried, then relaxed; the let-go last."""
    on = dict(h_press=True, h_stroke=True)
    carry = "CARRY the tool's whole weight\nyourself. The robot only presses."
    # relaxed: the hand still holds the tool up along the surface and lets go of its push against the pipe, slowly: a
    # hand that lets go in under about 0.1 s knocks the tool off low on the pipe (independent review, 2026-11-12)
    relax = "RELAX SLOWLY, over a second: stop\nholding it against the pipe. Only\nkeep it from sliding down."
    return [Step(f"STILL HOLD, CARRIED, TOOL 2.5 kg\n{carry}\nGreen strip: stroke until it presses.\n"
                 "Hold still 10 s. Then press M.", on, min_wait=WEIGHT_STILL_S),
            Step(f"STILL HOLD, RELAXED\n{relax}\nSame spot. Hold still 10 s. Then M.", on, min_wait=WEIGHT_STILL_S),
            Step(f"ROUND, CARRIED\n{carry}\nMetronome 30 a minute. Green: 9\nstrokes. Yellow, up and down: 18. M.", on),
            Step(f"ROUND, RELAXED\n{relax}\nGreen: 9 strokes. Yellow: 18. Then M.", on),
            Step("LET GO\nPipe's middle: stroke until it presses.\nOpen your hand, 2 cm above the handle,\n"
                 "10 s. It will drop: keep your hand clear.\nTake the handle again. Then press M.", on)]


def course_steps():
    """The course check: the study's help-on round on its two strips, drawn on the TV (yellow up and down, green sideways),
    light grip then firm, then a limp arm at three spots."""
    on = dict(h_press=True, h_stroke=True)
    beat = f"{COURSE_STROKES} strokes on the beat (30 a minute)."
    up = f"UP AND DOWN the yellow strip,\n{UPDOWN_DEG[0]:+.0f} to {UPDOWN_DEG[1]:+.0f} deg."
    side = f"SIDEWAYS along the green strip,\nat {SIDE_DEG:+.0f} deg, {100 * STRIP_M:.0f} cm."
    steps = [Step("START\nGo to the pipe's middle.\nStroke until the robot presses.\nThen press M.", on)]
    for grip in ("LIGHT grip (fingertips)", "FIRM grip (whole hand)"):
        steps += [Step(f"{grip}\n{up}\n{beat}\nThen press M.", on, min_moving=COURSE_STROKE_S),
                  Step(f"{grip}\n{side}\n{beat}\nThen press M.", on, min_moving=COURSE_STROKE_S)]
    where = {LIMP_DEG[0]: "just above the yellow strip's low end",
             LIMP_DEG[1]: "the pipe's middle", LIMP_DEG[2]: "the yellow strip's top end"}
    for deg in LIMP_DEG:
        steps.append(Step(f"LIMP ARM at {deg:+.0f} deg,\n{where[deg]}.\nSlide there on the pipe.\n"
                          f"Rest your arm on the handle,\nno effort, {LIMP_S:.0f} s. Then press M.", on, min_wait=LIMP_S))
    return steps


# --- the blind friction test: one trial per run; the friction is set when the run starts and nothing here shows it ----------

class FeelSession(Session):
    """One trial: land and let the robot press, 20 s of sideways strokes, then two answers by key, and the run ends by
    itself as Esc would end it. The session never says the friction, and the window hides the help's numbers."""
    blind = True

    def __init__(self, cfg, ctrl, say):
        super().__init__(cfg, ctrl, say)
        self.state = "start"
        self.rating, self.t_rating = None, None
        ctrl.pending = dict(h_press=True, h_stroke=True, phase=1)
        self.show()

    def key_line(self):
        return "M next   1 2 3 how it felt   Y N   U stop   Esc end"

    def need_s(self):
        return FEEL_STROKE_S * self.scale if self.state == "strokes" else 0.0

    def show(self, note=""):
        head = f"{self.cfg.label}\n" if self.cfg.label else ""
        text = {"start": "Go to the pipe's middle.\nStroke until the robot presses.\nThen press M.",
                "strokes": f"SIDEWAYS along the green strip,\n{100 * STRIP_M:.0f} cm, on the beat (30 a minute).\n"
                           f"After {FEEL_STROKE_S:.0f} s it moves on by itself.",
                "rating": "Stop. Hold still.\nHow did the sliding feel?\n1  too slippery\n2  about right\n3  too sticky",
                "catch": "Did it catch or buzz?\nY  yes\nN  no",
                "over": "Thank you.\nThe press goes off now."}[self.state]
        self.say(head + text, note)

    def on_key(self, key, now):
        if self.common_key(key, now):
            return
        c = self.ctrl
        if self.done or not c.scene_on or self.repeated(key, now):
            return
        if self.state == "start" and key == "m" and c.pending is None:
            if not (c.touching and c.k >= 1.0 and c.g >= 1.0):
                self.show("the robot is not pressing yet: stroke a little")
                return
            c.note(now, "m", "end of step 1")
            c.beep(2)
            self.state = "strokes"
            c.pending = dict(phase=2)                    # the count starts once it is in, while the tool is still
            self.show()
        elif self.state == "strokes" and key == "m" and c.pending is None:
            if c.moving_s < self.need_s():
                self.show(f"keep going: {c.moving_s:.0f} of {self.need_s():.0f} s so far")
                return
            self.to_rating(now, by_key=True)
        elif self.state == "rating" and key in RATINGS:
            self.rating, self.t_rating = int(key), now
            c.note(now, key, f"rated: {RATINGS[key]}")
            self.state = "catch"
            self.show()
        elif self.state == "catch" and key in ("y", "n"):
            c.note(now, key, "caught or buzzed" if key == "y" else "no catch or buzz")
            self.results.append(dict(trial=1, rating=self.rating, rating_words=RATINGS[str(self.rating)],
                                     catch=int(key == "y"), stroke_s=round(c.moving_s, 2),
                                     t_rating_s=round(self.t_rating - c.t0, 3), t_catch_s=round(now - c.t0, 3)))
            self.state = "over"
            self.finish(now, "rated: the run ends by itself")
            self.show()
            c.notify.append(("end_run",))               # the window answers with Esc: the press ramps off, the run saves

    def to_rating(self, now, by_key=False):
        c = self.ctrl
        c.note(now, "m" if by_key else "auto", "end of step 2" + ("" if by_key else ", by itself after its time"))
        c.beep(2)
        c.phase = 3                                      # a label for the log only: the help is not touched
        self.state = "rating"
        self.show()

    def after_reading(self, now):
        super().after_reading(now)
        c = self.ctrl
        if self.state == "strokes" and c.pending is None and not self.done and c.moving_s >= self.need_s():
            self.to_rating(now)


# --- test 1, leaving: 20 lift-offs in a shuffled order, hidden from the screen -----------------------------------------------

class LeaveSession(Session):
    blind = True

    def __init__(self, cfg, ctrl, say):
        super().__init__(cfg, ctrl, say)
        n = DRY_LEAVE_EACH if cfg.dry else LEAVE_EACH
        rules = ["d3"] * n + ["cut"] * n
        random.Random(cfg.seed).shuffle(rules)
        self.rules = rules
        self.i, self.state = 0, "land"
        self.t_ready, self.t_sep, self.t_line, self.P_sep, self.n_sep, self.v_sep, self.pull_sep = None, None, None, 0.0, None, None, 0.0
        self.found = None
        self.n_end, self.end_goal = 0, (DRY_END_RAMPS if cfg.dry else END_RAMPS)
        ctrl.pending = dict(h_press=True, phase=1, leave=rules[0])
        self.show()

    def key_line(self):
        return "E ramp off, only when asked     U stop     Esc end"

    def show(self, note=""):
        how = "Land, stroke a little, relax." if self.cfg.normal == "hold" else "Land. Relax."
        self.say(f"Lift-off {self.i + 1} of {len(self.rules)}\n{how}\nWait for the beep.", note)

    def on_key(self, key, now):
        if self.common_key(key, now):
            return
        c = self.ctrl
        if key == "e" and self.state == "ramps" and c.h_press and c.touching and self.n_end < self.end_goal:
            if not self.repeated(key, now):
                c.start_end_ramp(now)
                self.state = "ramping"

    def after_reading(self, now):
        super().after_reading(now)
        c = self.ctrl
        if self.done or c.pending is not None:
            return
        depth = depth_into_pipe(c.pos)
        if self.state == "land":
            ready = c.touching and c.k >= 1.0 and c.g >= 1.0
            self.t_ready = (self.t_ready if self.t_ready is not None else now) if ready else None
            if ready and now - self.t_ready >= READY_S * max(self.scale, 0.5):
                c.beep(1)
                self.say(f"Lift-off {self.i + 1} of {len(self.rules)}\nPull straight off.\nStop 2 cm or more clear.", "")
                self.state = "pull"
        elif self.state == "pull" and not c.touching:
            self.t_sep, self.P_sep, self.n_sep, self.pull_sep = now, c.P_sep, c.n_sep_seen.copy(), c.pull
            self.t_line, self.v_sep, self.found = None, None, None
            self.state = "away"
        elif self.state == "away":
            if c.touching:                            # a hop: it never left. This lift-off does not count
                self.state, self.t_ready = "land", None
                self.show("that was a hop: again")
                return
            if self.v_sep is None and now - self.t_sep >= V_AFTER_S:
                self.v_sep = float(np.asarray(c.vel) @ self.n_sep)
            if self.t_line is None and depth < TOUCH:
                self.t_line = now
            if self.t_line is not None and now - self.t_line >= V_AFTER_S and self.found is None:
                self.found = dict(trial=self.i + 1, rule=self.rules[self.i], t_sep_s=round(self.t_sep - c.t0, 4),
                                  P_sep_N=round(self.P_sep, 3), pull_sep_N=round(self.pull_sep, 3),
                                  v_out_100ms=round(float(np.asarray(c.vel) @ self.n_sep), 4),
                                  v_sep_100ms=round(self.v_sep if self.v_sep is not None else float("nan"), 4))
            if self.found is not None and depth < -LEAVE_CLEAR:
                self.results.append(self.found)       # only now: a hop that lands again counts for nothing
                self.i += 1
                if self.i < len(self.rules):
                    c.leave = self.rules[self.i]      # switched in the air, with no press on
                    c.phase = self.i + 1
                    c.beep(2)
                    self.show()
                    self.state, self.t_ready = "land", None
                else:
                    c.beep(2)
                    self.state = "ramps"
                    self.say(f"End ramps, {self.end_goal} times.\nLand. Relax. Press E.\nKeep a light press. Wait for two beeps.", "")
        elif self.state == "ramping" and c.ended:
            self.n_end += 1
            c.note(now, "end ramp", f"{self.n_end} of {self.end_goal} done")
            c.beep(2)
            if self.n_end >= self.end_goal:
                self.finish(now, "all lift-offs and end ramps done")
                self.say("All done: press Esc.", "")
            else:
                self.state = "lift"
                self.say("Lift off. Land again. Relax.\nPress E. Keep a light press.\nWait for two beeps.", "")
        elif self.state == "lift" and not c.touching:
            c.request_help("press")
            self.state = "ramps"


# --- test 5, does a hand feel a short switch of the push: blind, pressed and in the air -------------------------------------

class SwitchSession(Session):
    blind = True

    def __init__(self, cfg, ctrl, say):
        super().__init__(cfg, ctrl, say)
        reps = 1 if cfg.dry else PULSE_REPS
        rng = random.Random(cfg.seed)
        self.trials = []
        for block in ("pressed", "air"):
            ts = [(block, d) for d in PULSE_MS for _ in range(reps)]
            rng.shuffle(ts)
            self.trials += ts
        self.rng = rng
        self.i, self.state = 0, "arm"
        self.t_ok, self.t_pulse, self.t_end, self.width = None, None, None, 0.0
        ctrl.pending = dict(h_press=True, phase=1)
        self.show()

    def key_line(self):
        return "Y felt something     N nothing     U stop     Esc end"

    def show(self, note=""):
        block = self.trials[self.i][0] if self.i < len(self.trials) else ""
        where = ("Tool on the pipe, the robot pressing.\nA light, relaxed hold.\nIts push may drop for a moment." if block == "pressed"
                 else "Hold the handle still in the air,\n3 cm or more clear of everything.\nA short push may come.")
        self.say(f"Trial {self.i + 1} of {len(self.trials)}\n{where}", note)

    def on_key(self, key, now):
        if self.common_key(key, now):
            return
        if self.state != "answer" or key not in ("y", "n") or self.done or self.repeated(key, now):
            return
        c = self.ctrl
        block, d = self.trials[self.i]
        self.results.append(dict(trial=self.i + 1, block=block, planned_ms=d, achieved_ms=round(self.width, 3),
                                 answer_felt=int(key == "y"), t_answer_s=round(now - c.t0, 3)))
        c.note(now, key, f"trial {self.i + 1}")
        self.i += 1
        if self.i >= len(self.trials):
            self.finish(now, "all trials answered")
            self.say("All done: press Esc.", "")
            return
        if self.trials[self.i][0] != block:          # the air block: the press goes off first
            c.h_press = False
        self.state, self.t_ok = "arm", None
        c.phase = self.i + 1
        self.show()

    def after_reading(self, now):
        super().after_reading(now)
        c = self.ctrl
        if self.done or c.pending is not None:
            return
        if self.state == "arm":
            block = self.trials[self.i][0]
            if block == "pressed":
                ok = c.touching and c.k >= 1.0 and c.g >= 1.0 and c.P_r > PRESS_MIN
            else:
                ok = scene.clearance(c.pos) >= AIR_CLEAR and float(np.linalg.norm(c.vel)) < AIR_STILL
            self.t_ok = (self.t_ok if self.t_ok is not None else now) if ok else None
            if ok and now - self.t_ok >= ARM_S:
                self.t_pulse = now + self.rng.uniform(*PULSE_AFTER_S)
                self.t_end = self.t_pulse + ANSWER_AFTER_S
                self.width = 0.0
                c.beep(1)
                what = "a tiny drop of the push" if block == "pressed" else "a tiny knock toward the pipe"
                self.say(f"Trial {self.i + 1} of {len(self.trials)}\nFeel for it now:\n{what}.\nSometimes nothing comes.", "")
                self.state = "wait"
        elif self.state == "wait" and now >= self.t_pulse:
            block, d = self.trials[self.i]
            if d > 0.0:
                if block == "pressed":
                    self.pulse_request = (np.zeros(3), d / 1000.0)          # the robot's push drops for d ms
                else:
                    self.pulse_request = (-AIR_PUSH_N * known_normal(c.pos), d / 1000.0)   # a false touching
            self.state = "after"
        elif self.state == "after" and now >= self.t_end:
            self.state = "answer"
            c.beep(2)
            self.say(f"Trial {self.i + 1} of {len(self.trials)}\nY: felt something\nN: nothing", "")

    def pulse_done(self, ms):
        self.width = ms


def make_session(cfg, ctrl, say):
    if cfg.mode == "leave":
        return LeaveSession(cfg, ctrl, say)
    if cfg.mode == "switch":
        return SwitchSession(cfg, ctrl, say)
    if cfg.mode == "feel":
        return FeelSession(cfg, ctrl, say)
    if cfg.mode == "emgpress":                                   # test 13, the own-arm EMG check: emgpress.py keeps it whole
        from emgpress import EmgPressSession
        return EmgPressSession(cfg, ctrl, say)
    steps = {"bringup": bringup_steps, "guard": guard_steps, "fence": fence_steps, "b2": b2_steps, "steer": steer_steps,
             "third": lambda: t1_steps(cfg.firm_only, cfg.gains), "cap": lambda: cap_steps(cfg.top_27),
             "hold": hold_steps, "weight": weight_steps, "course": course_steps}[cfg.mode]()
    return StepSession(cfg, ctrl, say, steps)


__all__ = ["configure", "make_session", "Session", "StepSession", "LeaveSession", "SwitchSession", "FeelSession", "TARGET_L",
           "Step", "STEER_STROKE_S", "CAP_STROKE_S", "FEEL_STROKE_S", "FEEL_DEG", "STRIP_M", "RATINGS", "UPDOWN_DEG",
           "SIDE_DEG", "LIMP_DEG", "course_steps"]
