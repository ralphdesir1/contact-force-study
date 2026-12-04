"""CONTROL LAW pieces of the build of 2026-11-05. Pure functions and small state classes, no device, no screen.

    F_r = (g_calm g_wall) (h g_touch g_guess (-P_r n_hat + S_r))        CONTROLLER_PARTS_1_TO_7.html, the whole law

Everything in this file is the bracket on the right, the part labelled "control law". The safety layer (g_calm,
g_wall) is in safety.py; test setup (scene, referee, steps) is in setup_scene.py and steps.py.

Status words: DECIDED (Ralph, on record), LEANING, GUESS (no source yet, a placeholder), DRAFT (D5's and D6's numbers:
recommended, not decided, off by default).

Every number below has its source next to it. Where a law needs a number that is not set yet the number is an
argument with the placeholder as its default, so the lab can change it from the command line without an edit.
"""
import collections
import math

import numpy as np

# --- Part 1, the surface's push: SETTLED 2026-10-30 ----------------------------------------------------------------
F_C = 0.05          # N, the device's own friction against the motion (device model, journal 2026-09-24)
V_F_C = 1e-3        # m/s, v_hat is 0 below this (CONTROLLER_PARTS_1_TO_7.html, under the whole law)

# --- Part 3, touching: LEANING B2 (CONTROLLER_MATRIX.md part 3, DECISIONS.md) ---------------------------------------
F_ON = 1.5          # N, below the lightest press that counts (2 N), above the air noise (0.92 N max)
F_OFF = 0.5         # N, above the air noise (0.41 N p99)
N_ON = 2            # readings in a row to switch on: a real contact lasts many readings, a mixed reading one
GAP_SKIP = 0.005    # s, a reading after a gap over this is a bad read (touch_heldout.py); setup: our PC, not the method

# --- Part 2, hold: DECIDED 2026-11-05 (CORR-77); its NUMBERS are set by the T2 replay, so all are GUESSES here --------
V_HOLD = 0.01       # m/s, GUESS: journal 2026-11-05 "below v_hold (about 1 cm/s)"; to be set by T2's replay
FADE_LO = 0.005     # m/s, GUESS: journal 2026-11-05: "fades that start at or below 1 cm/s and are at most 1 cm/s wide"
FADE_HI = 0.01      # m/s, GUESS: the fade ends at v_hold, so a held guess comes from a reading at beta 1. If the fade ended
#                     above v_hold, the last updates before the hold would carry the friction: the whole 21.8 deg lean at
#                     friction 0.4 (test_law.py). With these two numbers an update is only ever made at beta 1: hold is a
#                     hard switch at v_hold, not the "low narrow fade" of CORR-77. Ralph's call, with T2's replay
DS_HOLD = 0.016     # m, GUESS: 4.6 deg over a radius of 0.20 m (journal 2026-11-05: "about 16 mm"). This bound is the
#                     pipe's own curvature, so it must be stated as a bound in the thesis or replaced; T2's replay sets it
T_TRUST = 0.15      # s, GUESS (Claude, 2026-11-05 build; CORR-77 says every new contact starts untrusted, and how trust comes
#                     back was D5's job): sliding this long at full fade makes a new contact trusted. The motion into the
#                     surface after a landing is over by half a damped contact ring, 51 ms at T 14.1 ms and zeta 0.5; the
#                     rebound by a whole ring, 102 ms. So the number rests on replays, not on the ring. replay_trust.py, four
#                     used runs, the pipe's open face: 100 ms none of 49 over 15 deg, worst 4.8; 150 ms none of 47, worst
#                     10.5. replay_t2.py, T2's landings, held out until 2026-11-06: 100 ms 1 of 12 over 15 deg, worst 27.0;
#                     150 ms none of 12, worst 4.7. Was 100 ms until that replay. Ralph's call; a look, not a test
WINDOW = 30         # readings in hold's mean, DECIDED 2026-11-11 (DECISIONS.md, part 2's slow band; about 42 ms at 699 to 727
#                     readings/s). Was 5, GeometricComplementaryEstimator's default; test 9b ran 30 live (83 to 95 %)

# --- Part 4, the press: LEANING C, level DECIDED (D2) ----------------------------------------------------------------
F_D = 15.0          # N, DECIDED: D2, the job's force, set by the experimenter (DECISIONS.md, Settled)
M_PULL = 3.0        # N, status "to test": pulls filled up to 3 N (matrix part 4, replay); D2's 18 N assumes it
P_MAX = 30.0        # N, status "to test": journal 2026-11-05 (D2): at least F_d + m = 18 N, 30 N to test
RAMP_S = 0.3        # s, the ramp of the help coming on; as run in every spike (stroke_window_test.py RAMP_S). 6f asks
#                     for no step over w F_d when the help comes back; 15 N in 0.3 s is 0.05 N per ms

# --- Part 6, leaving: DECIDED (D3), its times checked at L3 ----------------------------------------------------------
T_BACK = 0.3        # s, DECIDED, D3: the press is gone within 0.3 s of a separation
T_END = 1.0         # s, DECIDED, D3: at a trial's end the press ramps to 0 over 1 s while the tool still touches

# --- The guess gate D5: DRAFT, off by default. Why off: Ralph has not decided D5; the numbers are the reviewer's, shaped
# on six runs at friction 0.1, and at 0.4 the slow branch cannot see a steady lean (journal 2026-11-05). ----------------
GATE_K = 15000.0    # N/m, the pipe's stiffness, as a stated value (DRAFT; "needs k or a lower bound on it")
GATE_V_MOVING = 0.02   # m/s, a6_gate3.py
GATE_E_GOOD, GATE_E_BAD = 10.0, 15.0        # deg, a6_gate3.py
GATE_K_GOOD, GATE_K_BAD = 40.0, 60.0        # 1/m, a6_gate3.py: a radius of 2.5 and 1.7 cm
GATE_T_GOOD, GATE_T_BAD = 5.0, 8.0          # deg per 50 ms, a6_gate3.py, the slow branch
GATE_N_GOOD, GATE_N_BAD = 10, 15            # readings in a row, a6_gate3.py
GATE_PATH_MIN = 0.0003                      # m, a6_gate3.py: under this the turn per distance is not read


def f_env(a, f_h, bias, v, M=3.0, B=0.0, fc=F_C):
    """Part 1. F_env = M a - F_h - bias + B v + fc v_hat. bias = the push in effect for this reading (CORR-03)."""
    sp = float(np.linalg.norm(v))
    out = M * a - f_h - bias + B * v
    if sp > V_F_C:
        out = out + fc * v / sp
    return out


class Touch:
    """Part 3. Two lines, n_on readings in a row to switch on. n_on 2 is B2, n_on 1 is plain B (touch_heldout.rule).
    A skipped reading (after a freeze, or a failed read) neither counts nor resets, and keeps the last answer (3f)."""

    def __init__(self, f_on=F_ON, f_off=F_OFF, n_on=N_ON):
        self.f_on, self.f_off, self.n_on = f_on, f_off, n_on
        self.state, self.n_hi = False, 0

    def update(self, s, skip=False):
        if not skip:
            self.n_hi = self.n_hi + 1 if s > self.f_on else 0
            if not self.state and self.n_hi >= self.n_on:
                self.state = True
            elif self.state and s < self.f_off:
                self.state = False
        return self.state


def beta_cubic(speed, lo, hi):
    """Part 2. 0 at or below lo, 1 at or above hi, 3 t^2 - 2 t^3 between. The shape is the code's from March; the
    2026-11-04 test found it not needed and not worse, and it was not changed (matrix part 2)."""
    if speed <= lo:
        return 0.0
    if speed >= hi:
        return 1.0
    t = (speed - lo) / (hi - lo)
    return t * t * (3.0 - 2.0 * t)


class HoldGuess:
    """Part 2, DECIDED 2026-11-05 (CORR-77): guess C while sliding, no update below v_hold, a held guess trusted only
    up to a set distance from the place of its last update, every new contact untrusted.

    With D5 off, a contact is trusted once the tool has slid for t_trust at full fade. With D5 acting the gate must agree
    as well: hold's frozen guess gives the gate's slow branch nothing to see, so the gate cannot replace the wait.

    Known limit, left to D5: any reading over v_hold updates the guess, whatever the direction of the motion, and guess C
    is blind when the motion is into or out of the surface. So a lift-off, a hard press-in or a jab can turn a trusted guess
    (numbers in the README, finding 4). A rule that refused readings leaving the guess's own plane was tried and taken
    out: on six old runs it kept guesses 5 to 27 deg off by refusing good readings, 29 times, and it was not decided. With
    hold live the referee cuts the help at 15 deg on the pipe (test 9 can take it off with --no-referee).

    update() takes one reading. After it:
      n_hat    the guess (it always has an answer: the last one, 2g)
      trusted  this contact has seen t_trust of sliding at full fade, and the tool is within ds_hold of its last update
      updated  this reading moved the guess
      beta     the fade used
      s_since  the distance (m) from the place of the last update: the normal belongs to the place, so a straight line
               and not the path (journal 2026-11-05, first principle 3)
    """

    def __init__(self, v_hold=V_HOLD, fade_lo=FADE_LO, fade_hi=FADE_HI, ds_hold=DS_HOLD, t_trust=T_TRUST, window=WINDOW):
        self.v_hold, self.fade_lo, self.fade_hi = v_hold, fade_lo, fade_hi
        self.ds_hold, self.t_trust = ds_hold, t_trust
        self.units = collections.deque(maxlen=window)
        self.n_hat = np.array([0.0, 0.0, 1.0])
        self.trusted, self.updated = False, False
        self.beta, self.s_since = 0.0, 0.0
        self.p_update, self.t_slide = None, None

    def update(self, t, fenv, pos, vel, touching, read_ok=True):
        self.updated = False
        if not read_ok:                                       # 3f: a failed read keeps every answer
            return self.n_hat
        if not touching:                                      # the next contact starts untrusted and from nothing
            self.units.clear()
            self.trusted, self.p_update, self.t_slide = False, None, None
            self.s_since, self.beta = 0.0, 0.0
            return self.n_hat
        pos = np.asarray(pos, float)
        speed = float(np.linalg.norm(vel))
        if speed < self.v_hold:                               # hold: no information at rest
            self.t_slide, self.beta = None, 0.0
            self._distance(pos)
            return self.n_hat
        # guess C, with the unit vector of each reading and the mean of the last few, as the class in the estimator file
        beta = beta_cubic(speed, self.fade_lo, self.fade_hi)
        self.beta = beta
        f = np.asarray(fenv, float)
        if beta > 0.0:
            vh = np.asarray(vel, float) / speed
            f = f - beta * float(f @ vh) * vh
        mag = float(np.linalg.norm(f))
        if mag < 1e-10:
            self._distance(pos)
            return self.n_hat
        self.units.append(f / mag)
        mean = np.sum(self.units, axis=0)
        mag = float(np.linalg.norm(mean))
        if mag >= 1e-10:
            self.n_hat = mean / mag
            self.updated = True
            self.p_update = pos.copy()
            self.s_since = 0.0
        if beta >= 1.0:
            self.t_slide = t if self.t_slide is None else self.t_slide
            if t - self.t_slide >= self.t_trust - 1e-9:
                self.trusted = True
        else:
            self.t_slide = None
        return self.n_hat

    def _distance(self, pos):
        if self.p_update is None:
            return
        self.s_since = float(np.linalg.norm(pos - self.p_update))
        if self.s_since > self.ds_hold:
            self.trusted, self.t_slide = False, None


def p_bar(F_d, m, P_max):
    """Part 4. The most the robot ever presses."""
    return min(F_d + m, P_max)


def press_fill(P_h, F_d, m=M_PULL, P_max=P_MAX):
    """Part 4, gap fill C. 0 above the level; F_d - P_h in the band; P_bar below it (CONTROLLER_PARTS_1_TO_7.html)."""
    top = p_bar(F_d, m, P_max)
    if P_h > F_d:
        return 0.0
    if P_h < F_d - top:
        return top
    return F_d - P_h


def press_D(P_h, G, P_max=P_MAX):
    """Part 4, option D, power steering, for its check 2 only: P_r = G P_h, never pulling, capped at P_max."""
    if P_h <= 0.0:
        return 0.0
    return min(G * P_h, P_max)


# --- The tool weight (STUDY_NOW_2026-11-10.md, "For the lab chat: the weight terms"; matrix 4i and 5j) -------------------
# W is a setting like F_d: 0 in the main rounds, 24.5 N in the weight block. The two terms are always in the law and vanish
# at W = 0. Where they act: the press (controller.py, part 4) and the stroke (part 5); the bias the device renders carries the
# weight, so the surface guess, which subtracts the bias in effect, reads the surface and not the weight.

def weight_force(W):
    """TEST SETUP: the tool weight the device renders, straight down, -W z. It stands in for a real tool's weight (24.5 N for
    the 2.5 kg weight tested on 2026-10-29). Never help: nothing in the law's gates touches it."""
    return np.array([0.0, 0.0, -float(W)])


def weight_push(W, n):
    """Part 4, 4i, a known force: how hard the tool weight pushes the tool into the surface along the normal n, W n_z
    (negative where it pulls the tool off). Zero at W = 0. The gap fill reads it together with the hand's push,
    press_fill(P_h + W n_z): the robot presses and never holds the tool's weight (Ralph, 2026-11-11, "you hold the tool";
    analysis_20261111_weight_band/NOTE_2026-11-11.md). Before that, the press took it off afterwards, which carried the part
    of the weight that pulls the tool off the pipe, in help-on rounds only."""
    return float(W) * float(n[2])


class HandBack:
    """Part 6, leaving, DECIDED (D3): after the tool separates while the hand pulls, the press never exceeds the hand's
    pull and is gone within t_back; cut at once if the hand does not pull. The press stays along the last normal
    (the reviewer's "last trusted normal").

    The whole law on CONTROLLER_PARTS_1_TO_7.html sets g_guess = 0 at touch = 0, which would end the press on the very
    reading the hand-back starts; during the window the controller skips g_touch and g_guess (build note, README)."""

    def __init__(self, t_back=T_BACK):
        self.t_back = t_back
        self.active = False
        self.t_s, self.P_sep, self.n_sep = 0.0, 0.0, None

    def start(self, t_s, P_sep, n_sep):
        self.active, self.t_s, self.P_sep, self.n_sep = P_sep > 0.0, t_s, P_sep, n_sep

    def stop(self):
        self.active = False

    def ceiling(self, t):
        return self.P_sep * max(0.0, 1.0 - (t - self.t_s) / self.t_back)

    def press(self, t, pull):
        if not self.active:
            return 0.0
        top = self.ceiling(t)
        if pull <= 0.0 or top <= 0.0:
            self.active = False
            return 0.0
        return min(pull, top)


class EndRamp:
    """Part 6, the end of a trial, DECIDED (D3): the press ramps to 0 over t_ramp while the tool still touches."""

    def __init__(self, t_ramp=T_END):
        self.t_ramp = t_ramp
        self.t0, self.done = None, False

    def start(self, t):
        if self.t0 is None:
            self.t0 = t

    def reset(self):
        self.t0, self.done = None, False

    def value(self, t):
        if self.t0 is None:
            return 1.0
        v = 1.0 - (t - self.t0) / self.t_ramp
        if v <= 0.0:
            self.done = True
            return 0.0
        return v


def _angle_deg(a, b):
    c = float(a @ b) / (float(np.linalg.norm(a)) * float(np.linalg.norm(b)) + 1e-12)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


class GuessGate:
    """D5, the two-stage gate of the independent check (a6_gate3.py), live. DRAFT: not decided. Off by default: the
    controller logs it and acts on it only with the switch --gate-acts.

    Landing stage: untrusted at every new contact until 10 good readings. In contact: untrusted after 15 flagged
    readings in a row, trusted again after 10 good ones. Good while moving: e_hat at most 10 deg and turn per distance
    at most 40 1/m; flagged: over 15 deg or over 60 1/m. Slower: the guess turned at most 5 deg in 50 ms; flagged above
    8 deg. All signals come from the robot's own readings; no known pipe."""

    def __init__(self, k=GATE_K):
        self.k = k
        self.d10, self.d50 = collections.deque(), collections.deque()
        self.untrusted = True
        self.c_bad, self.c_ok = 0, 0
        self.ehat, self.tpd, self.turn50 = 0.0, 0.0, 0.0

    def update(self, t, p, v, n, N, touching):
        p, n = np.asarray(p, float), np.asarray(n, float)
        sample = (t, p, n, N)
        self.d10.append(sample)
        self.d50.append(sample)
        while self.d10[0][0] < t - 0.010:
            self.d10.popleft()
        while self.d50[0][0] < t - 0.050:
            self.d50.popleft()
        t10, p10, n10, N10 = self.d10[0]
        n50 = self.d50[0][2]
        sp = float(np.linalg.norm(v))
        path = float(np.linalg.norm(p - p10))
        self.tpd = math.radians(_angle_deg(n, n10)) / max(path, 1e-9) if path > GATE_PATH_MIN else 0.0
        rate = abs((N - N10) / max(t - t10, 1e-4))
        self.ehat = math.degrees(math.atan(rate / (self.k * max(sp, 1e-6))))
        self.turn50 = _angle_deg(n, n50)
        if sp >= GATE_V_MOVING:
            tight = self.ehat > GATE_E_GOOD or self.tpd > GATE_K_GOOD
            loose = self.ehat > GATE_E_BAD or self.tpd > GATE_K_BAD
        else:
            tight = self.turn50 > GATE_T_GOOD
            loose = self.turn50 > GATE_T_BAD
        if not touching:
            self.untrusted, self.c_bad, self.c_ok = True, 0, 0
        elif self.untrusted:
            self.c_ok = self.c_ok + 1 if not tight else 0
            if self.c_ok >= GATE_N_GOOD:
                self.untrusted, self.c_bad = False, 0
        else:
            self.c_bad = self.c_bad + 1 if loose else 0
            if self.c_bad >= GATE_N_BAD:
                self.untrusted, self.c_ok = True, 0
        return self.untrusted
