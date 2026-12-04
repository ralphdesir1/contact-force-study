"""The stand-in, no robot (PLAN section 9): the build's FakeDevice with the sync signal on its pot1 input, and a scripted
participant who follows the round's phases. A cartoon for the plumbing: it says nothing about the robot or a real hand
(the stand-in's friction sticks hard at zero speed where the robot creeps, and its hand is a spring).

    StandInDevice     FakeDevice, and pot1 = STAND_IN_POT1 times the sync board's PRBS level at the wall-clock time, the
                      same made-up signal as the stand-in EMG trigger and the stand-in sync log (prbs.level_at)
    participant_hand  waits for the loop to attach the session; holds clear in the air (arm); lands on the side strip's
                      left end (ready) and rests there pressing (countin); strokes the side strip end to end once per
                      beat period (strip1); slides to the up-and-down strip's lower end and strokes it once per period
                      (strip2); scrubs the patch in rows (free: the free job, and the feel round's bare pipe);
                      relaxes while the press ramps off, pulls off clear_m clear and holds in the air (ending).
                      Presses press_off_n with the help off, press_on_n with it on.
                      In the weight block it carries the tool weight so that the contact stays the planned one (_carry)
    dipping_hand      the same person, who also presses only dip_n for dip_s once in each strip: to show the warning
    KeyboardDriver    the scripted participant and routine experimenter at the keys (session.py --auto): Space, the
                      answers, N at the steps that wait for it
    FaultScript       the scripted experimenter's faults on purpose (session.py --faults): R with a reason, U, P, X, H,
                      Q, C, Y (the approval), a flat EMG pair, a round of the dipping hand, the program killed

Every number is in settings.STAND_IN_HAND, settings.DRIVER, settings.STRIP_SIDE, STRIP_UPDOWN, PATCH and PAINT_GRID, or
the build's.
"""
from __future__ import annotations

import math
import random
import time

import numpy as np

import prbs
import settings
from dry_scripts import START                     # the build's dry-run start: clear of the pipe, so the scene comes on
from fake_device import ARM_B, ARM_K, FakeDevice, land, pull_off, surface_force
from law import T_END
from setup_scene import TOUCH, angle_up, depth_into_pipe, known_normal, scene

HAND = settings.STAND_IN_HAND
SIDE, UPDOWN, PATCH = settings.STRIP_SIDE, settings.STRIP_UPDOWN, settings.PATCH


class StandInDevice(FakeDevice):
    def __init__(self, hand, start, prbs_epoch: float, clock=None, seed=1):
        super().__init__(hand=hand, start=start, clock=clock, seed=seed)
        self.prbs_epoch = prbs_epoch

    def read_state(self):
        s = super().read_state()
        if s is not None:
            s["pot1"] = settings.STAND_IN_POT1 * prbs.level_at(time.time(), self.prbs_epoch)
        return s


def make_connection(cfg, hand=None):
    """loop.make_connection on the stand-in (round_proc swaps it in only when cfg.dry)."""
    return StandInDevice(hand or participant_hand, START, getattr(cfg, "prbs_epoch", 0.0))


# --- the scripted participant -------------------------------------------------------------------------------------------

def participant_hand(st):
    home = st.p.copy()
    while st.session is None or st.ctrl is None:  # until the loop has attached them (as dry_scripts.plan_for)
        yield ARM_K * (home - st.p) - ARM_B * st.v
    name, plan = None, None
    while True:
        phase = getattr(st.session, "phase_name", "arm")
        if phase != name:
            name = phase
            plan = PLANS.get(name, _hold)(st)
        yield next(plan) + _carry(st)


def dipping_hand(st):
    st.press_dip = True
    yield from participant_hand(st)


def _hold(st):
    """Still in the air, where the tool is."""
    home = st.p.copy()
    while True:
        yield ARM_K * (home - st.p) - ARM_B * st.v


def _start_mark(st):
    """ready and countin: on the side strip's left end, pressing."""
    mark = (SIDE["theta_deg"], _y(SIDE["y_from"]))
    press = _steady(st)
    yield from _get_to(st, mark, press)
    while True:
        yield surface_force(st, mark[1], mark[0], press())


def _strip1(st):
    a, b = (SIDE["theta_deg"], _y(SIDE["y_from"])), (SIDE["theta_deg"], _y(SIDE["y_to"]))
    press = _pressing(st)
    yield from _get_to(st, a, press)
    yield from _strokes(st, a, b, press)


def _strip2(st):
    a, b = (UPDOWN["theta_from"], _y(UPDOWN["y"])), (UPDOWN["theta_to"], _y(UPDOWN["y"]))
    press = _pressing(st)
    yield from _get_to(st, a, press)
    yield from _strokes(st, a, b, press)


def _free(st):
    """Rows along the pipe, one per beat period, a brush's reach apart (PAINT_GRID), up the patch and back down."""
    press = _steady(st)
    step = settings.PAINT_GRID["brush_deg"]
    rows = [PATCH["theta_from"] + k * step for k in range(int((PATCH["theta_to"] - PATCH["theta_from"]) // step) + 1)]
    ends = (_y(PATCH["y_from"]), _y(PATCH["y_to"]))
    th, y = _here(st)
    i = min(range(len(rows)), key=lambda k: abs(rows[k] - th))
    j = 0 if abs(y - ends[0]) <= abs(y - ends[1]) else 1
    yield from _get_to(st, (rows[i], ends[j]), press)
    di, period = 1, _period(st)
    while True:
        yield from _line(st, (rows[i], ends[j]), (rows[i], ends[1 - j]), period, press)
        j = 1 - j
        if not 0 <= i + di < len(rows):
            di = -di
        if 0 <= i + di < len(rows):
            a, i = (rows[i], ends[j]), i + di
            yield from _line(st, a, (rows[i], ends[j]), _slide_s(a, (rows[i], ends[j])), press)


def _ending(st):
    """Relaxed while the press ramps off (D3's T_END), then straight off until clear_m clear, then still in the air."""
    if _on_pipe(st):
        th, y = _here(st)
        t0 = st.t
        while st.t - t0 < T_END:
            yield surface_force(st, y, th, 0.0)
    th, y = _here(st)
    yield from pull_off(st, th, y, clear=HAND["clear_m"])
    yield from _hold(st)


PLANS = {"arm": _hold, "ready": _start_mark, "countin": _start_mark, "strip1": _strip1, "strip2": _strip2, "free": _free,
         "ending": _ending}


# --- the pieces --------------------------------------------------------------------------------------------------------

def _y(rel):
    return scene.Y_C + rel


def _here(st):
    return angle_up(st.p), float(st.p[1])


def _on_pipe(st):
    return depth_into_pipe(st.p) > TOUCH


def _helped(st):
    return bool(getattr(st.ctrl.cfg, "help", False))


def _steady(st):
    """The round's press: press_on_n with the help on, press_off_n with it off."""
    n = HAND["press_on_n"] if _helped(st) else HAND["press_off_n"]
    return lambda: n


def _pressing(st):
    """The press of one strip: steady, or with press_dip once dip_n for dip_s, from dip_after_s into the strip. With the
    help on the robot fills the gap, so the contact stays in the window: no warning, as with a real person."""
    steady = _steady(st)
    if not getattr(st, "press_dip", False):
        return steady
    a = st.t + HAND["dip_after_s"]
    b = a + HAND["dip_s"]
    return lambda: HAND["dip_n"] if a <= st.t < b else steady()


def _period(st):
    """The beat the program started (the round's beat key), else the study's tempo."""
    beat = getattr(st.session, "beat", None)
    return beat[1] if beat and beat[1] > 0.0 else 60.0 / settings.TEMPO_PER_MIN


def _line(st, a, b, T, press):
    """On the surface from a to b, each (theta deg, y m), along a smooth cosine over T s; always one reading at least."""
    t0 = st.t
    (tha, ya), (thb, yb) = a, b
    while True:
        u = (st.t - t0) / T if T > 0.0 else 1.0
        if u >= 1.0:
            yield surface_force(st, yb, thb, press())
            return
        k = 0.5 - 0.5 * math.cos(math.pi * u)
        dk = 0.5 * math.pi * math.sin(math.pi * u) / T
        th, vy, vth = tha + (thb - tha) * k, (yb - ya) * dk, math.radians(thb - tha) * dk
        yield surface_force(st, ya + (yb - ya) * k, th, press(), vy=vy, vth=vth) + _drag(st, th, vy, vth)


def _drag(st, th_deg, vy, vth):
    """The push a hand adds along its stroke against the pipe's friction: mu times the contact force, K times the depth
    as the build's TV reads it. Without it the stand-in's spring trails its target by mu N / ARM_K, 1.5 cm at 15 N, and a
    stroke stops short of the strip's ends."""
    depth = depth_into_pipe(st.p)
    th = math.radians(th_deg)
    v = np.array([-scene.R * vth * math.sin(th), vy, scene.R * vth * math.cos(th)])
    sp = float(np.linalg.norm(v))
    if depth <= 0.0 or sp <= 0.0:
        return 0.0
    return getattr(st.ctrl.cfg, "mu", 0.0) * scene.K * depth * v / sp


def _strokes(st, a, b, press):
    """End to end once per beat period, for as long as the phase lasts."""
    period = _period(st)
    while True:
        yield from _line(st, a, b, period, press)
        yield from _line(st, b, a, period, press)


def _slide_s(a, b):
    return math.hypot(scene.R * math.radians(b[0] - a[0]), b[1] - a[1]) / HAND["slide_mps"]


def _get_to(st, target, press):
    """Onto the pipe at target: a slide when the tool is on the pipe, else a landing from the air (the build's land)."""
    if _on_pipe(st):
        here = _here(st)
        yield from _line(st, here, target, _slide_s(here, target), press)
    else:
        yield from land(st, target[0], target[1], press())


def _carry(st):
    """The tool weight the device renders (W straight down), carried as a person keeping the planned contact would:

        in the air               all of it
        on the pipe, help off    all of it as well, so the person's own press is the contact: they press less where the
                                 weight pushes the tool into the pipe and more where it pulls the tool off
        on the pipe, help on     its pull along the surface and its pull off the pipe; its push into the pipe rests there,
                                 and the robot's gap fill counts it with the hand's push (4i: press_fill(P_h +
                                 weight_push(W, n)), the build's law since 12 November). The build's weight script
                                 (test 10) has two hands instead: carried, all of it, and relaxed, only the pull along the
                                 surface; this one is the relaxed hand above the pipe's middle and the carried one below

    Below the pipe's middle (theta < 0) the weight pulls the tool off by W sin(-theta): 8.4 N at the start mark (-20 deg),
    15.7 N at -40 deg. A hand that let it go lost the start mark, and with the help on hold never earned the trust the
    robot needs before it presses (review of 11 November, fix round 1). 0 in every round but the weight block's."""
    W = float(getattr(st.ctrl, "W_now", 0.0))
    if W <= 0.0:
        return 0.0
    up = np.array([0.0, 0.0, W])
    if not _on_pipe(st) or not _helped(st):
        return up
    n = known_normal(st.p)
    return up - max(0.0, float(up @ n)) * n


# --- the scripted keyboard and the fault script (BUILD_PLAN Task 10) ----------------------------------------------------

DRIVE = settings.DRIVER
EPS = 1e-9                     # s: a float's rounding on the tick grid; a time counts as reached within it
N_STATES = ("checks", "words", "chat", "group_start", "break", "zero_check", "restarted")   # the routine N
CTL = {"r": "repeat", "h": "help_off", "q": "quit"}            # the experimenter's key and the question it opens
FAULT_ACTIONS = ("r1", "r2", "r3", "r4", "u", "p", "x", "h", "q", "c", "y", "flat_AD", "dip", "kill")


class KeyboardDriver:
    """The stand-in's participant and routine experimenter at the keys (session.py --auto, stand-in only):

        ready                 Space once the tool has rested on the start mark for rest_s: touching, and within mark_m
                              of the sideways strip's first end on the surface
        question, tlx         a random mark within answer_s: the first arrow after first_key_s, the arrows
                              arrow_every_s apart (over ARROW_GUARD_S), Enter enter_gap_s after the last
        checks, words, chat, group start, break, zero check, a restart's hold
                              N after n_after_s, and again every n_again_s while the same step still waits (an
                              approval not yet given refuses N)
        end                   N once every run's lamps are in, or after end_wait_s: the session ends by itself

    It never presses a digit, Y or Esc (they answer or cancel the experimenter's questions) and waits while such a
    question is open (engine.asking). Every key waits past the engine's guard after its own last press, as a person
    would: a press inside the guard does nothing but arm it again. press(name, now) is the shell's key (engine.key, then
    the commands); the default is engine.key."""

    def __init__(self, engine, live_source, seed=0, press=None):
        self.engine, self.live_source = engine, live_source
        self.rng = random.Random(seed)
        self.press = press if press is not None else engine.key
        self.last = {}                     # key name -> the time of this driver's last press of it
        self.place, self.t_place = None, 0.0
        self.plan = None                   # the answer's keys still to press: (time, key)
        self.t_touch = None
        self.spaced = False
        self.t_n = None

    def _can(self, name, now):
        guard = settings.ARROW_GUARD_S if name in ("left", "right") else settings.KEY_GUARD_S
        return now - self.last.get(name, -math.inf) > guard + EPS

    def _key(self, name, now):
        self.last[name] = now
        self.press(name, now)

    def tick(self, now):
        e = self.engine
        st, run = e.state, e.run
        q = e.tv().question if st in ("question", "tlx") else None
        place = (e.i, st, run.folder.name if run is not None else "", (q or {}).get("title"))
        if place != self.place:            # a new step, state, run or scale: its own keys from now
            self.place, self.t_place = place, now
            self.plan, self.t_touch, self.spaced, self.t_n = None, None, False, None
        if e.asking is not None:
            return
        dt = now - self.t_place
        if st in N_STATES:
            self._n(now, dt)
        elif st == "end":
            if all(r.lamps is not None for r in e.runs if r.lamps_sent) or dt >= DRIVE["end_wait_s"] - EPS:
                self._n(now, dt)
        elif st == "ready":
            self._space(now, run)
        elif q is not None:
            self._answer(now, q)

    def _n(self, now, dt):
        if dt < DRIVE["n_after_s"] - EPS or not self._can("n", now):
            return
        if self.t_n is not None and now - self.t_n < DRIVE["n_again_s"] - EPS:
            return
        self.t_n = now
        self._key("n", now)

    def _space(self, now, run):
        if self.spaced or run is None or run.t_b is not None:
            return
        live = self.live_source()
        if live is None or not live.touching or not self.on_mark(live):
            self.t_touch = None
            return
        if self.t_touch is None:
            self.t_touch = now
        if now - self.t_touch >= DRIVE["rest_s"] - EPS and self._can("space", now):
            self.spaced = True
            self._key("space", now)

    @staticmethod
    def on_mark(live) -> bool:
        """The tool within mark_m of the start mark (the sideways strip's first end, where the hand lands), measured on
        the surface: around the pipe R times the angle, along it the distance in y."""
        p = np.array([live.x, live.y, live.z])
        around = scene.R * math.radians(angle_up(p) - SIDE["theta_deg"])
        return math.hypot(around, float(p[1]) - _y(SIDE["y_from"])) <= DRIVE["mark_m"]

    def _answer(self, now, q):
        if self.plan is None:
            n, mark = int(q["n_marks"]), int(q["marker"])
            reach = int((DRIVE["answer_s"] - DRIVE["first_key_s"] - DRIVE["enter_gap_s"]) / DRIVE["arrow_every_s"]
                        + EPS) + 1                 # the arrows that still let Enter come within answer_s
            target = self.rng.randint(max(0, mark - reach), min(n - 1, mark + reach))
            key = "right" if target > mark else "left"
            times = [self.t_place + DRIVE["first_key_s"] + k * DRIVE["arrow_every_s"] for k in range(abs(target - mark))]
            t_enter = times[-1] + DRIVE["enter_gap_s"] if times else self.t_place + DRIVE["first_key_s"]
            self.plan = [(t, key) for t in times] + [(t_enter, "enter")]
        if self.plan and now >= self.plan[0][0] - EPS and self._can(self.plan[0][1], now):
            self._key(self.plan.pop(0)[1], now)


class FaultScript:
    """The scripted experimenter's faults on purpose (session.py --faults, stand-in only). Each event is (when,
    round_nr, action) and fires once, the first tick the engine is in the state `when` during that round (round_nr 0:
    any round). One fires a tick, and none while an experimenter's question is open or a key of the last one is still
    to come.

        "r1" to "r4"   R, then the reason's digit ctl_after_s later
        "u", "p", "x"  the key
        "y"            Y alone: the approval at a participant code's start checks (call 1), as at P01
        "h", "q"       H or Q, then Y ctl_after_s later
        "c"            the clock is set behind the plan by BEHIND_OFFER_S and behind_margin_s (engine.t_clock), then C
        "flat_AD"      act("flat_AD"): the shell flattens the stand-in EMG's AD pair until its next round starts
        "dip"          act("dip"): the next round that starts has dipping_hand, which presses too lightly once per
                       strip, so the TV shows its warning (the usual hand never leaves the force window)
        "kill"         act("kill"): the shell ends the program at once, as a crash would

    press(name, now) presses a key; act(name) is the shell's, for what is not a key."""

    def __init__(self, events):
        self.events = []
        for ev in events:
            when, nr, action = ev
            if action not in FAULT_ACTIONS:
                raise ValueError("unknown fault action %r: one of %s" % (action, ", ".join(FAULT_ACTIONS)))
            self.events.append((str(when), int(nr), str(action)))
        self.fired = [False] * len(self.events)
        self.follow = None                 # the key that completes the last action: (key, time, question it answers)
        self.log = []                      # (time, when, round_nr, action) as fired

    def tick(self, now, engine, press, act=None):
        if self.follow is not None:
            key, at, need = self.follow
            if now >= at - EPS:
                self.follow = None
                if need is None or engine.asking == need:
                    press(key, now)
            return
        if engine.asking is not None:
            return
        st, run = engine.state, engine.run
        nr = run.step.round_nr if run is not None else engine.step.round_nr
        for k, (when, rnd, action) in enumerate(self.events):
            if self.fired[k] or when != st or (rnd and rnd != nr):
                continue
            if action == "c" and engine.t_clock is None:          # the clock starts after the start checks
                continue
            self.fired[k] = True
            self.log.append((now, when, rnd, action))
            self._do(action, now, engine, press, act)
            return

    def _do(self, action, now, engine, press, act):
        later = now + DRIVE["ctl_after_s"]
        if action[0] == "r":
            press("r", now)
            self.follow = (action[1:], later, CTL["r"])
        elif action in ("h", "q"):
            press(action, now)
            self.follow = ("y", later, CTL[action])
        elif action == "c":
            short = settings.BEHIND_OFFER_S + DRIVE["behind_margin_s"] - engine.behind_s()
            if short > 0.0:
                engine.t_clock -= short                           # the session fell this far behind its plan
            self.follow = ("c", later, None)
        elif action in ("flat_AD", "dip", "kill"):
            if act is not None:
                act(action)
        else:
            press(action, now)


__all__ = ["StandInDevice", "make_connection", "participant_hand", "dipping_hand", "PLANS", "KeyboardDriver",
           "FaultScript", "FAULT_ACTIONS"]
