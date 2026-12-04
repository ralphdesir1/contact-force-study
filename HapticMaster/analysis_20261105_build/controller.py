"""One reading of the whole controller, in order (CONTROLLER_PARTS_1_TO_7.html, "One reading, in order"):

    read, part 1 F_env, part 3 touching, part 2 the guess, part 4 the press, part 5 the stroke, part 6 the switches and the
    hand-back, then the safety layer, then send.

    F_r = (g_calm g_wall) (h g_touch g_guess (-P_r n_hat + S_r))

Labels:
    CONTROL LAW   law.py, called here in order; h, g_touch and g_guess are here
    SAFETY LAYER  safety.py, g_calm and g_wall; U is safe() below
    TEST SETUP    Cfg's choices that exist only for a test: the known normal, the referee guard, t1_law, pending settings

The law is pure in the sense that matters for testing: step() takes a reading and a time, and never touches a device, a
screen or a clock of its own, so the pytest checks run it against the stand-in device in virtual time.
"""
import dataclasses
import math
import sys
import time
from dataclasses import dataclass

import numpy as np

sys.dont_write_bytecode = True
from setup_scene import (GUARD_DEG, TOUCH, angle_up, depth_into_pipe, fence_distance, known_normal, scene)  # noqa: E402
from surface_normal_estimator import GeometricComplementaryEstimator  # noqa: E402
from stroke_window_law import STROKE_MAX, V_MOVE, fade, stroke_A  # noqa: E402
from law import (DS_HOLD, F_D, FADE_HI, FADE_LO, GAP_SKIP, M_PULL, N_ON, P_MAX, RAMP_S, T_BACK, T_END, T_TRUST, V_HOLD, WINDOW,  # noqa: E402
                 EndRamp, GuessGate, HandBack, HoldGuess, Touch, f_env, press_D, press_fill, weight_force, weight_push)
from safety import GUARD_DAMPER, ShakeGuard, g_wall  # noqa: E402

G_STUDY = 0.2         # LEANING: the value both 4 Nov checks allow (DECISIONS.md part 5 row; part 5's dial 0.15 to 0.3)
MUST_TAKE = ("set state", "set inertia", "create damper", "set hpdamper", "create biasforce", "set grav")   # never gone past: U needs them
SEND_DN = 0.05        # N of change before a new bias is sent (stroke_window_test.py); setup: fewer sets, more reads
FD_RATE = 5.0         # N/s, GUESS: requirement 6k says a setting changes only off the surface, or ramped; 5 N in 1 s
W_RAMP_S = 1.0        # s, GUESS: the tool weight comes on and goes off over this, as D3's end ramp; a step of 24.5 N
#                       would drop a held tool before the hand catches it
G_D_RATE = 1.0 / 3.0  # per s, GUESS: the same 5 N/s under a 15 N press, for test 6's steering gain

COLUMNS_T1 = ["time_s", "pos_x", "pos_y", "pos_z", "vel_x", "vel_y", "vel_z", "force_x", "force_y", "force_z",
              "holding", "g", "f_d", "p_h", "p_r", "stroke_on", "stroke_share", "stroke_x", "stroke_y", "stroke_z",
              "contact_N", "weight_N", "acc_x", "acc_y", "acc_z", "bias_x", "bias_y", "bias_z",
              "pipe_on", "damper", "read_ok", "fenv_x", "fenv_y", "fenv_z", "guess_x", "guess_y", "guess_z",
              "known_x", "known_y", "known_z", "guess_err_deg", "guard", "help_k", "mu_hat", "fade", "phase",
              "c_share", "fric_help", "n_read"]         # the same columns and order as stroke_window_test.py
COLUMNS_NEW = ["gap_ms", "read_skip", "touch_b2", "touch_b", "touch_used",
               "hold_x", "hold_y", "hold_z", "hold_err_deg", "hold_trusted", "hold_updated", "hold_beta", "hold_s_since",
               "c_x", "c_y", "c_z", "c_err_deg",
               "gate_untrusted", "gate_ehat", "gate_tpd", "gate_turn50",
               "sigma_s", "g_calm", "guard_fired", "g_wall", "d_wall",
               "hand_back", "ceiling", "pull", "leave_rule", "end_ramp", "pulse_ms", "in_band", "link_ok", "after_trust",
               "step_us", "q_pos_ms", "q_vel_ms", "q_acc_ms", "q_force_ms", "q_pot_ms", "set_to_acc_ms", "pot1"]
LOG_COLUMNS = COLUMNS_T1 + COLUMNS_NEW
# guess_* = the robot's guess in use (hold in hold tests, else guess C, logged even when the known normal is used);
# hold_* and c_* = both guesses, always; guard = the 15 deg referee guard (test setup); guard_fired = D6 would fire or
# fired; mu_hat, c_share and fric_help stay 0: the friction help left the study, the columns stay for the old scoring;
# holding = the press is switched on and the tool touches; after_trust = this contact has been trusted at some moment. The
# check on hold counts samples with both: landings before the first trust are out of scope (DECISIONS.md), and a guess
# that loses trust later still counts, so that hold cannot pass by dropping its bad samples.


@dataclass
class Cfg:
    """Everything a run sets. Written into the header of samples.csv."""
    mode: str = "bringup"
    dry: bool = False
    # control law
    F_d: float = F_D                # N, D2
    m: float = M_PULL               # N, status "to test"
    P_max: float = P_MAX            # N, status "to test"
    G: float = G_STUDY              # stroke gain, leaning
    G_D: float = 0.0                # power steering gain, test 6 only
    press: str = "fill"             # "off", "fill", or "D" (test 6 only)
    leave: str = "d3"               # "d3", or "cut" (only as test 1's comparison)
    # part 2 numbers: placeholders until T2's replay (law.py)
    normal: str = "known"           # "hold" (the law), or test setup: "known", "c"
    v_hold: float = V_HOLD
    fade_lo: float = FADE_LO
    fade_hi: float = FADE_HI
    ds_hold: float = DS_HOLD
    t_trust: float = T_TRUST
    window: int = WINDOW            # readings in hold's mean, decided 2026-11-11: 30
    W: float = 0.0                  # N, the tool weight the device renders: 0 in the main rounds, 24.5 in the weight block
    #                                 (STUDY_NOW_2026-11-10). The law's two terms use it (4i, 5j); the weight itself is setup
    # switches that are off by default because the choice is not decided
    gate_acts: bool = False         # D5: Ralph has not decided it; shaped on runs at friction 0.1 (journal 2026-11-05)
    guard_acts: bool = False        # D6: waits on T1's cause; tuned only on holds with the weight (journal 2026-11-05)
    # D7, the start and stop act: not built. Why: not decided. Off means no participant act: h is the experimenter's keys
    # safety layer
    fence: bool = True              # D4, on; off only in T1's law, which never had it
    # test setup
    t1_law: bool = False            # the exact law of stroke_window_test.py (tests 3 and 7)
    referee: bool = False           # the 15 deg guard against the known pipe
    mu: float = 0.4                 # the pipe's friction, settled 2026-11-04
    joined: bool = False            # all four in one query (O2 passed 2026-11-05): on for test 4, which asks for it; off
    #                                 elsewhere: the law's numbers were measured on five queries, and T1's law keeps them
    inject_freeze: bool = False     # test 7: 14.5 ms every 62 ms (journal 2026-10-31), to bring T1's rhythm back
    seed: int = 0
    firm_only: bool = False         # test 7: only T1's firm-grip steps
    gains: tuple = ()               # test 7: only these G, as T1's --gains
    band: tuple = None              # deg up the pipe: strokes count only inside it (T1 as it ran, --band 45 60)
    go_on_refused: bool = False     # a refused surface does not stop the run; state, mass, damper and bias always do. Why off:
    #                                 a refusal is a real fault until shown harmless. Why it exists: the old scripts could not
    #                                 see "--- ERROR", so nobody knows the scene's replies are clean, and an edit at the lab is a wait
    top_27: bool = False            # test 8: the step at F_d 27 N. Why off: the safe top is still open (D2 note)
    blind: bool = False             # the blind friction test: the friction is not printed or shown (it stays in the header)
    label: str = ""                 # a line the TV shows above a trial, as "Trial 3 of 12" (the blind friction test)
    out: str = ""

    def as_dict(self):
        return dataclasses.asdict(self)


class Controller:
    def __init__(self, cfg, clock=time.perf_counter):
        if cfg.W > 0.0 and cfg.press != "fill":     # the weight term lives in the gap fill only (independent review, 2026-11-12)
            raise ValueError(f"a tool weight needs the gap fill press, not {cfg.press!r}: the weight would go unanswered")
        self.cfg, self.clock = cfg, clock
        self.t0 = clock()
        self.t_last = None
        self.sent = np.zeros(3)
        self.cmds, self.events, self.notify = [], [], []
        # setup state
        self.scene_on = False
        self.B = float(scene.B)              # the damper in effect: 10 before the scene is on, 0 after, 50 after U
        self.phase = 0
        self.pending, self.switched = None, False
        self.moving_s = 0.0
        self.trips, self.trips0, self.guarded = 0, 0, False
        self.err = 0.0
        # control law state
        self.touch_b2, self.touch_b = Touch(n_on=N_ON), Touch(n_on=1)
        self.est = GeometricComplementaryEstimator()
        self.c_guess = np.array([0.0, 0.0, 1.0])
        self.hold = HoldGuess(cfg.v_hold, cfg.fade_lo, cfg.fade_hi, cfg.ds_hold, cfg.t_trust, cfg.window)
        self.gate = GuessGate()
        self.hb, self.end = HandBack(T_BACK), EndRamp(T_END)
        self.h_press, self.h_stroke = False, False
        self.ended = False
        self.g, self.k = 0.0, (1.0 if cfg.t1_law else 0.0)
        self.G, self.G_D, self.G_D_target = cfg.G, cfg.G_D, cfg.G_D
        self.band, self.theta, self.in_band = cfg.band, 0.0, True
        self.F_d = 0.0 if cfg.t1_law else cfg.F_d
        self.F_d_target = self.F_d
        self.W_now, self.W_target = 0.0, 0.0     # the tool weight rendered now, and where it is going (W_RAMP_S)
        self.leave = cfg.leave
        self.was_touching, self.P_last, self.n_last = False, 0.0, np.array([0.0, 0.0, 1.0])
        # safety layer state
        self.guard = ShakeGuard()
        self.guard_seen, self.flagged, self.is_safe = False, False, False
        # what the window and the session read
        self.P_r, self.P_h, self.P_hb, self.vt_sp, self.touching = 0.0, 0.0, 0.0, 0.0, False
        self.S_r = np.zeros(3)
        self.pos, self.fc, self.gw, self.gc, self.d_w = np.zeros(3), 0.0, 1.0, 1.0, 1.0
        self.vel = np.zeros(3)
        self.pull = 0.0
        self.P_sep, self.n_sep_seen = 0.0, np.array([0.0, 0.0, 1.0])
        self.pulse_ms = 0.0
        self.link_ok, self.missed = True, 0
        self.after_trust = False
        self.row = None

    # --- keys and events ------------------------------------------------------------------------------------------------
    def note(self, t, key, what):
        self.events.append((round(t - self.t0, 5), key, what))

    def beep(self, n):
        self.notify.append(("beep", n))

    def request_help(self, kind):
        """The experimenter's h. Nothing brings the help back after U or the guard (D6: no return by itself)."""
        if self.is_safe or self.flagged:
            return
        if kind == "press":
            self.h_press, self.ended = True, False
        else:
            self.h_stroke = True

    def start_end_ramp(self, t):
        """D3, a trial's end: the press ramps to 0 over 1 s while the tool still touches."""
        self.end.start(t)
        self.note(t, "ramp", "press ramps to 0 over 1 s")

    def stop_press(self, t):
        """The run ends: in contact the press ramps off (D3); in the air there is nothing to ramp, so it is disarmed at
        once, or a landing in the last second would press and then be cut by `remove all`. The tool weight goes off over
        W_RAMP_S: `remove all` would take 24.5 N away in one step."""
        self.W_target = 0.0
        self.h_stroke = False
        if self.h_press and self.touching:
            self.start_end_ramp(t)
        else:
            self.h_press, self.g = False, 0.0

    def safe(self, t, why):
        """U: help off at once, damper 50. Safety layer; the stop rule (DECISIONS.md, D1 and CORR-74)."""
        self.h_press, self.h_stroke, self.g = False, False, 0.0
        self.hb.stop()
        self.end.reset()
        self.P_last = 0.0                    # or the next separation would hand a press back after U
        self.is_safe = True
        self.B = 50.0
        self.cmds.append("set hpdamper dampcoef [50,50,50]")
        self.note(t, "safe", why)

    def maybe_scene_on(self, conn, p, now):
        """As stroke_window_test.py: the pipe and box switch on by themselves once the handle is clear of them."""
        if self.scene_on or self.is_safe or self.flagged or scene.clearance(p) < 0.01:
            return
        patient = getattr(conn, "patient", None)          # the scene's replies have never been timed
        if patient:
            patient(True)
        for cmd in scene.ENABLE:
            self.send_checked(conn, cmd)
        self.send_checked(conn, "set hpdamper dampcoef [0,0,0]")
        if patient:
            patient(False)
        self.scene_on, self.B = True, 0.0
        self.W_target = self.cfg.W           # the tool weight comes on with the scene, over W_RAMP_S
        self.beep(2)
        self.note(now, "scene", "pipe and box on, damper 0")

    # --- one reading ------------------------------------------------------------------------------------------------------
    def one_reading(self, conn):
        self.send_cmds(conn)                 # a key's command goes out before the reading that uses its B
        s = conn.read_state()
        if s is None:                        # a missing reply: the last push stays (3f), unless the help was stopped
            self.missed += 1
            if self.is_safe and np.any(self.sent - weight_force(self.W_now)):
                self.flush(conn, weight_force(self.W_now))          # U keeps the tool weight: it is the tool, not help
            return None
        self.missed = 0
        now = self.clock()
        self.maybe_scene_on(conn, s["pos"], now)
        bias = self.step(now, s)
        self.flush(conn, bias)
        return self.row

    def send_checked(self, conn, cmd):
        """No reply means the link failed; a reply with an error means the device refused. Either way the TV must say
        so: U showing SAFE while the push stayed was the worst finding of the independent review."""
        reply = conn.send(cmd)
        ok = reply is not None and "error" not in str(reply).lower()              # the manual's form: "--- ERROR: ..."
        if not ok and reply is not None and self.cfg.go_on_refused and not self.scene_on and not cmd.startswith(MUST_TAKE):
            print(f"  refused, gone on: {cmd} => {reply}")
            self.note(self.t_last if self.t_last is not None else self.clock(), "refused", f"gone on: {cmd} => {reply}")
            return True
        if not ok and self.link_ok:          # once: the flag stays down, and a dead link must not flood the log
            self.note(self.t_last if self.t_last is not None else self.clock(), "refused", f"{cmd} => {reply}")
        self.link_ok = self.link_ok and ok
        return ok

    def send_cmds(self, conn):
        for cmd in self.cmds:
            self.send_checked(conn, cmd)
        self.cmds.clear()

    def flush(self, conn, bias):
        self.send_cmds(conn)
        if np.max(np.abs(bias - self.sent)) > SEND_DN or (not np.any(bias) and np.any(self.sent)):
            if self.send_checked(conn, f"set grav force [{bias[0]:.3f},{bias[1]:.3f},{bias[2]:.3f}]"):
                self.sent = bias

    def step(self, now, s):
        t_in = time.perf_counter()
        c = self.cfg
        in_effect = self.sent.copy()         # the bias this reading was made with (CORR-03)
        gap = 0.0 if self.t_last is None else now - self.t_last
        dt = min(gap, 0.01)
        self.t_last = now
        p, f, v = s["pos"], np.asarray(s["force"], float), np.asarray(s["vel"], float)
        acc = np.asarray(s.get("acc", [0.0, 0.0, 0.0]), float)
        read_ok = bool(np.any(acc)) and bool(np.any(v))     # read_state gives exact zeros for a missing reply

        # part 1
        fenv = f_env(acc, f, in_effect, v, M=scene.M, B=self.B)

        # part 3: one answer per reading; B2 acts, plain B is logged beside it for test 4
        s_mag = float(np.linalg.norm(fenv))
        skip = gap > GAP_SKIP or not read_ok
        tb2, tb = self.touch_b2.update(s_mag, skip), self.touch_b.update(s_mag, skip)
        depth = depth_into_pipe(p)
        known = known_normal(p)
        on_pipe = depth > TOUCH
        if c.t1_law:
            touching = self.scene_on and on_pipe                   # T1 read touching from the known pipe
        elif c.normal == "known":
            touching = self.scene_on and tb2 and on_pipe           # the known normal exists only on the pipe
        else:
            touching = self.scene_on and tb2

        # part 2
        if read_ok:
            self.c_guess = self.est.update(fenv, position=p, velocity=v, dt=dt).n_hat
        if not c.t1_law:                     # a skipped reading is a bad read for every part, not only for part 3
            self.hold.update(now, fenv, p, v, bool(self.scene_on and tb2), not skip)
            if not skip:
                self.gate.update(now, p, v, self.hold.n_hat, float(fenv @ self.hold.n_hat), bool(self.scene_on and tb2))
        guess = self.hold.n_hat if c.normal == "hold" else self.c_guess
        err = math.degrees(math.acos(max(-1.0, min(1.0, float(guess @ known)))))
        self.err = err
        nrm = known if c.normal == "known" else guess

        # the referee guard against the known pipe: test setup, never in the controller
        guard = bool(touching and on_pipe and c.referee and c.normal != "known" and err > GUARD_DEG)   # no normal off the pipe
        if guard and not self.guarded:
            self.trips += 1
            self.note(now, "guard", f"guess {err:.0f} deg off: robot help off")
        self.guarded = guard

        # g_guess and the help's ramp. A guess that is off by the referee's 15 deg cuts at once; a guess that has only run
        # out of trust steps back over the ramp: 4f, no step over w F_d, and a press that vanishes in one reading throws
        # a relaxed tool off the surface, which is D3's own reason
        ramp_k = dt / RAMP_S
        if c.t1_law:
            self.k = 0.0 if guard else min(1.0, self.k + ramp_k)
        elif not touching or guard:
            self.k = 0.0
        else:
            if c.normal != "hold":
                g_guess = True
            else:
                g_guess = self.hold.trusted and not (c.gate_acts and self.gate.untrusted)
            self.k = min(1.0, self.k + ramp_k) if g_guess else max(0.0, self.k - ramp_k)
        target, ramp = (1.0 if self.h_press else 0.0), dt / RAMP_S
        self.g = min(target, self.g + ramp) if self.g < target else max(target, self.g - ramp)
        if self.F_d != self.F_d_target:      # a level changes ramped (6k)
            self.F_d += max(-FD_RATE * dt, min(FD_RATE * dt, self.F_d_target - self.F_d))
        if self.W_now != self.W_target:      # the tool weight comes on and goes off over W_RAMP_S (setup)
            rate = self.cfg.W / W_RAMP_S       # N/s: the whole weight in W_RAMP_S
            dW = rate * dt
            self.W_now = self.W_target if rate <= 0.0 else self.W_now + max(-dW, min(dW, self.W_target - self.W_now))
        if self.G_D != self.G_D_target:      # so does the steering gain
            self.G_D += max(-G_D_RATE * dt, min(G_D_RATE * dt, self.G_D_target - self.G_D))

        # part 4
        self.P_h = float(-f @ nrm)
        if c.press == "fill":
            # 4i, the weight block's law (Ralph, 2026-11-11, "you hold the tool"; analysis_20261111_weight_band/NOTE): the
            # gap fill reads the hand's push plus the weight's push, W n_z, so the robot only presses and never holds the
            # tool's weight; the press stays between 0 and F_d + m. At W = 0 this is the main rounds' law exactly.
            P = press_fill(self.P_h + weight_push(self.W_now, nrm), self.F_d, c.m, c.P_max)
        elif c.press == "D":                 # test 6 only; the tool weight is refused outside test 10 (steps.configure)
            P = press_D(self.P_h, self.G_D, c.P_max)
        else:
            P = 0.0
        end_value = self.end.value(now)
        P = P * self.g * self.k * end_value if touching else 0.0
        if self.end.done:                    # the ramp is over: the press stays off until the experimenter asks again
            self.end.reset()
            self.h_press, self.g, self.ended = False, 0.0, True
            P = 0.0

        # part 6, leaving: D3 skips g_touch and g_guess for its 0.3 s (the whole law's g_guess = 0 at touch = 0 would
        # end the press on the very reading the hand-back starts)
        if self.was_touching and not touching:
            self.P_sep, self.n_sep_seen = self.P_last, self.n_last.copy()      # every separation, with a press or not
            if self.P_last > 0.0 and not c.t1_law:
                self.note(now, "separation", f"press {self.P_last:.2f} N, rule {self.leave}")
                if self.leave == "d3":
                    self.hb.start(now, self.P_last, self.n_last.copy())
        if touching:
            self.hb.stop()
        n_pull = self.hb.n_sep if self.hb.active else nrm
        pull = float(f @ n_pull)
        self.pull = pull
        ceiling = self.hb.ceiling(now) if self.hb.active else 0.0
        P_hb = self.hb.press(now, pull)

        # settings wait until the tool is still (6k): as stroke_window_test.py
        vt = v - float(v @ nrm) * nrm
        self.vt_sp = float(np.linalg.norm(vt))
        fd_any = fade(self.vt_sp)
        if self.pending is not None and self.vt_sp < V_MOVE:
            for key, value in self.pending.items():
                if not (value and key in ("h_press", "h_stroke") and (self.is_safe or self.flagged)):
                    setattr(self, key, value)    # nothing brings the help back after a stop
            self.pending, self.switched, self.moving_s, self.trips0 = None, True, 0.0, self.trips
            self.note(now, "switch", f"phase {self.phase} in effect at {100 * self.vt_sp:.1f} cm/s")
        self.theta = angle_up(p)
        self.in_band = self.band is None or self.band[0] <= self.theta <= self.band[1]
        if touching and fd_any > 0 and self.in_band:
            self.moving_s += dt

        # part 5
        stroke = np.zeros(3)
        if touching and self.h_stroke and self.k > 0:
            stroke, _ = stroke_A(f + weight_force(self.W_now), v, nrm, self.G, STROKE_MAX, V_MOVE)   # 5j: F_h,t + W_t
            stroke = stroke * self.k

        # the safety layer
        d_w = fence_distance(p)
        gw = g_wall(d_w) if c.fence else 1.0
        gc_raw = self.guard.update(now, f)
        if self.guard.fired and not self.guard_seen:
            self.guard_seen = True
            self.note(now, "shake", f"guard {'acts' if c.guard_acts else 'would act (logged only)'}: "
                                    f"sigma {self.guard.sigma:.2f} N")
            if c.guard_acts:
                self.flagged = True
                self.B = GUARD_DAMPER
                self.cmds.append("set hpdamper dampcoef [50,50,50]")
                self.note(now, "flag", "trial flagged: shake guard")
                self.beep(3)
        gc = gc_raw if c.guard_acts else 1.0
        if c.guard_acts and self.guard.fired and gc == 0.0:
            self.h_press, self.h_stroke = False, False

        help_force = -P_hb * self.hb.n_sep if P_hb > 0.0 else -P * nrm + stroke
        bias = gc * gw * help_force + weight_force(self.W_now)     # the tool weight is setup, not help: no gate touches it

        self.after_trust = touching and (self.after_trust or self.hold.trusted)

        # what the next reading and the window need
        self.was_touching, self.touching = touching, touching
        self.P_last, self.n_last = P * gc * gw, nrm.copy()
        self.P_r, self.P_hb, self.S_r = P, P_hb, stroke
        self.gw, self.gc, self.d_w = gw, gc, d_w
        self.pos, self.vel = p, v
        self.fc = max(0.0, scene.K * depth)
        n_read = max(0.0, float(fenv @ nrm))
        q = s.get("q_ms") or (float("nan"),) * 5
        hold = self.hold
        pulse_ms, self.pulse_ms = self.pulse_ms, 0.0
        self.row = (now - self.t0, p[0], p[1], p[2], v[0], v[1], v[2], f[0], f[1], f[2],
                    float(self.h_press and touching), self.g, self.F_d, self.P_h, P, float(self.h_stroke), self.G,
                    stroke[0], stroke[1], stroke[2], self.fc, self.W_now, acc[0], acc[1], acc[2],
                    in_effect[0], in_effect[1], in_effect[2], float(self.scene_on), self.B, float(read_ok),
                    fenv[0], fenv[1], fenv[2], guess[0], guess[1], guess[2], known[0], known[1], known[2], err,
                    float(guard), self.k, 0.0, fd_any, float(self.phase), 0.0, 0.0, n_read,
                    gap * 1000.0, float(skip), float(tb2), float(tb), float(touching),
                    hold.n_hat[0], hold.n_hat[1], hold.n_hat[2],
                    math.degrees(math.acos(max(-1.0, min(1.0, float(hold.n_hat @ known))))),
                    float(hold.trusted), float(hold.updated), hold.beta, hold.s_since,
                    self.c_guess[0], self.c_guess[1], self.c_guess[2],
                    math.degrees(math.acos(max(-1.0, min(1.0, float(self.c_guess @ known))))),
                    float(self.gate.untrusted), self.gate.ehat, self.gate.tpd, self.gate.turn50,
                    self.guard.sigma, gc, float(self.guard.fired), gw, d_w,
                    P_hb, ceiling, pull, (1.0 if self.leave == "d3" else 2.0), end_value, pulse_ms,
                    float(self.in_band), float(self.link_ok), float(self.after_trust),
                    (time.perf_counter() - t_in) * 1e6, q[0], q[1], q[2], q[3], q[4],
                    s.get("set_to_acc_ms", float("nan")), s.get("pot1", float("nan")))
        return bias
