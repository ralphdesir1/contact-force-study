"""TEST SETUP, dry run only: FakeDevice stands in for the HapticMaster, with the device model inside, and a scripted hand.

Why more than map_orientation.FakeHM: the new tests close the loop through the law (a hand-back only means something if
the bias moves the tool), so the stand-in has to be the device model:

    M a = F_hand + bias + F_env - B v - 0.05 v_hat          the device model (journal 2026-09-24), 2048 Hz (API manual p. 16)

with the scene of feel_pipe_across.py: pipe and box faces as spring and damper (15000 N/m, 212 Ns/m measured at 3 kg),
Coulomb friction with a hard stick at zero speed (the real device creeps instead, T3b: 0.31 mm/s per N up to the limit,
never true stick), a set landing up to 0.75 ms after its reply, sensor noise 0.03 N (journal 2026-09-27), 0.22 ms per
query (guess, from 1.0 to 1.5 ms for the five queries of a reading).

What this cannot show: anything about the real device's timing, the real arm, or the slow drift under a leaning push. A
dry run checks the logic and the plumbing, not the robot.

The hand is a generator: resumed at every device tick with the tool's state, it yields the hand's force. Its stiffness
and damping are guesses, only there to make the tool move.
"""
import math
import os
import re
import sys
import time

import numpy as np

sys.dont_write_bytecode = True
from setup_scene import scene, depth_into_pipe, known_normal, angle_up  # noqa: E402
from map_orientation import FakeHM  # noqa: E402

DEVICE_HZ = 2048                # API manual p. 16: the real-time loop runs at 2048 Hz
C_SURFACE = 212.0               # Ns/m, measured at 3 kg (journal 2026-10-30 night)
MU_BLOCK = 0.1                  # the device's default friction, left on the box faces
SENSOR_NOISE = 0.03             # N, hands off (journal 2026-09-27)
SET_DELAY = 0.00075             # s, the longest a set takes to reach the model (journal 2026-09-24)
QUERY_S = 0.00022               # s per query, guess: five queries take 1.0 to 1.5 ms between freezes
ARM_K, ARM_B = 400.0, 40.0      # N/m and Ns/m, guess, only to move the tool in a dry run
STICK_V = 2e-4                  # m/s, below this a surface can stick (a model choice)


class RealClock:
    def __call__(self):
        return time.perf_counter()

    def wait(self, dt):
        end = time.perf_counter() + dt
        while time.perf_counter() < end:
            time.sleep(0)                 # gives the core away: a dry run may share the laptop with a live script


class VirtualClock:
    """For the pytest checks: time moves only when the device says so, so a minute takes seconds."""

    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t

    def wait(self, dt):
        self.t += dt


def still_hand(st):
    """A hand that holds the handle where it is."""
    home = st.p.copy()
    while True:
        yield ARM_K * (home - st.p) - ARM_B * st.v


class HandState:
    """What a scripted hand can see: the tool, and whatever the script was given."""

    def __init__(self):
        self.t, self.p, self.v = 0.0, np.zeros(3), np.zeros(3)
        self.ctrl, self.session = None, None


class FakeDevice(FakeHM):
    def __init__(self, hand=still_hand, start=(0.15, -0.035, 0.0), clock=None, seed=1, noise=SENSOR_NOISE):
        super().__init__()
        self.clock = clock or RealClock()
        self.rng = np.random.default_rng(seed)
        self.p = np.array(start, float)
        self.v = np.zeros(3)
        self.a = np.zeros(3)
        self.F_read = np.zeros(3)
        self.bias = np.zeros(3)
        self.bias_next = []                  # (time it lands, bias)
        self.B = 0.0
        self.M = 3.0
        self.mu = 0.1
        self.noise = noise
        self.effects = set()
        self.state = "stop"
        self.t_sim = self.clock()
        self.t_last_set = None
        self.st = HandState()
        self.hand_plan = hand(self.st)
        self.sent, self.dead = [], False
        self.fault = None                    # a function of nothing that returns "none", "zeros" or None
        self.hook = None                     # called between the queries of a reading, as TimedConnection does
        self.N_pipe = 0.0                    # the pipe's push now, for the checks

    # --- the wire ---------------------------------------------------------------------------------------------------
    def connect(self):
        print("  [DRY RUN] FakeDevice: the device model in Python, no robot, no socket")
        return True

    def send(self, cmd):
        self.clock.wait(QUERY_S)
        self.sent.append(cmd)
        if cmd == "get state":
            return self.state
        m = re.match(r"set (\w+) (\w+) \[([^\]]*)\]", cmd)
        if cmd.startswith("set state "):
            self.state = cmd.split()[-1]
            return "state set"
        if cmd == "remove all":
            self.effects.clear()
            self.bias, self.bias_next = np.zeros(3), []
            self.B = 0.0
            return "all removed"
        if m and m.group(2) == "force":
            b = np.array([float(x) for x in m.group(3).split(",")])
            self.t_last_set = self.clock()
            # up to 0.75 ms in all: the tick itself adds up to one period, so the draw takes that off
            late = float(self.rng.uniform(0.0, SET_DELAY - 1.0 / DEVICE_HZ))
            self.bias_next.append((self.clock() + late, b))
            return "force set"
        if m and m.group(2) == "dampcoef":
            self.B = float(m.group(3).split(",")[0])
            return "dampcoef set"
        q = cmd.split()
        if len(q) == 3 and q[0] == "set" and q[2] == "enable":
            self.effects.add(q[1])
            return "effect enabled"
        if cmd.startswith("set pipe friction"):
            self.mu = float(q[-1])
            return "Shape's friction mu set"
        if cmd == "get pipe friction":
            return str(self.mu)
        return ""

    def read_state(self):
        """The same reading as FastHapticConnection.read_state, plus per-query times as TimedConnection has them."""
        q = []
        pos = self._query(q)
        vel = self._query(q, self.v)
        gap = float("nan")
        if self.t_last_set is not None:
            wait = 0.001 - (self.clock() - self.t_last_set)
            if wait > 0.0:
                self.clock.wait(wait)
            gap = (self.clock() - self.t_last_set) * 1000.0
        acc = self._query(q, self.a)
        force = self._query(q, self.F_read)
        self._query(q)
        fault = self.fault() if self.fault else None
        if fault == "none":
            return None
        micro = 1e-7 * self.rng.standard_normal(3)     # the real device never reports exact zeros (read_ok 100 %)
        s = {"pos": [float(c) for c in pos], "vel": [float(c) for c in vel + micro], "acc": [float(c) for c in acc + micro],
             "force": [float(c) for c in force], "pot1": 0.0, "set_to_acc_ms": gap, "q_ms": q}
        if fault == "zeros":
            s["vel"], s["acc"] = [0.0] * 3, [0.0] * 3
        return s

    def _query(self, q, value=None):
        t0 = self.clock()
        self.clock.wait(QUERY_S)
        self.advance()
        q.append((self.clock() - t0) * 1000.0)
        if self.hook is not None:
            self.hook(len(q) - 1)
        return (self.p if value is None else value).copy()

    def close(self):
        pass

    # --- the device model ------------------------------------------------------------------------------------------
    def advance(self):
        now = self.clock()
        n = int((now - self.t_sim) * DEVICE_HZ)
        for _ in range(min(n, DEVICE_HZ)):
            self.t_sim += 1.0 / DEVICE_HZ
            self._tick(self.t_sim)
        if n > DEVICE_HZ:
            self.t_sim = now

    def surfaces(self):
        """(depth, outward normal, friction) of every surface the tool is in."""
        if not self.effects:
            return []
        x, y, z = self.p
        found = []
        if "pipe" in self.effects:
            d = scene.R - math.hypot(x - scene.X_A, z - scene.Z_A)
            if d > 0.0:
                found.append((d, known_normal(self.p), self.mu))
        for name, d, n in (("wall", scene.X_W - x, (1.0, 0.0, 0.0)), ("floor", scene.Z_FLOOR - z, (0.0, 0.0, 1.0)),
                           ("ceil", z - scene.Z_CEIL, (0.0, 0.0, -1.0)), ("endl", scene.Y_L - y, (0.0, 1.0, 0.0)),
                           ("endr", y - scene.Y_R, (0.0, -1.0, 0.0))):
            if d > 0.0 and name in self.effects:
                found.append((d, np.array(n), MU_BLOCK))
        for name, f in zip(scene.CHEST, scene.PHI_K):
            d = (x + scene.A) * math.cos(f) + y * math.sin(f) - scene.RHO_T
            if d > 0.0 and name in self.effects:
                found.append((d, np.array([-math.cos(f), -math.sin(f), 0.0]), MU_BLOCK))
        return found

    def _tick(self, t):
        dt = 1.0 / DEVICE_HZ
        while self.bias_next and self.bias_next[0][0] <= t:
            self.bias = self.bias_next.pop(0)[1]
        self.st.t, self.st.p, self.st.v = t, self.p, self.v
        hand = next(self.hand_plan) if not self.dead else np.zeros(3)
        hand = hand + self.noise * self.rng.standard_normal(3)
        self.F_read = hand                            # measforce goes into the model as reported
        F = hand + self.bias - self.B * self.v
        sp = float(np.linalg.norm(self.v))
        if sp > 1e-3:
            F = F - 0.05 * self.v / sp
        self.N_pipe = 0.0
        stick = []
        for d, n, mu in self.surfaces():
            vn = float(self.v @ n)
            N = max(0.0, scene.K * d - C_SURFACE * vn)
            if mu == self.mu:
                self.N_pipe = N
            F = F + N * n
            vt = self.v - vn * n
            vts = float(np.linalg.norm(vt))
            if vts > STICK_V:
                F = F - mu * N * vt / vts
            else:
                stick.append((N, n, mu))
        for N, n, mu in stick:                        # static friction takes up to mu N of the sideways force
            Ft = F - float(F @ n) * n
            mag = float(np.linalg.norm(Ft))
            if mag <= mu * N:
                F = F - Ft
                self.v = float(self.v @ n) * n
            elif mag > 0.0:
                F = F - mu * N * Ft / mag
        self.a = F / self.M
        self.v = self.v + self.a * dt
        self.p = self.p + self.v * dt


# --- scripted hands -----------------------------------------------------------------------------------------------------

def on_pipe(theta_deg, y, off=0.0):
    """The point on the pipe's face at angle theta up, y along it, `off` metres out."""
    th = math.radians(theta_deg)
    return np.array([scene.X_A + (scene.R + off) * math.cos(th), y, scene.Z_A + (scene.R + off) * math.sin(th)])


def air_to(st, target, speed=0.25, tol=0.003):
    """Through the air in a straight line, at a set speed, on the arm's spring."""
    target = np.asarray(target, float)
    start, t0 = st.p.copy(), st.t
    span = float(np.linalg.norm(target - start))
    T = span / speed if speed > 0.0 else 0.0
    while True:
        u = min(1.0, (st.t - t0) / T) if T > 0.0 else 1.0
        x_d = start + u * (target - start)
        v_d = (target - start) / T if (T > 0.0 and u < 1.0) else np.zeros(3)
        yield ARM_K * (x_d - st.p) + ARM_B * (v_d - st.v)
        if u >= 1.0 and float(np.linalg.norm(target - st.p)) < tol:
            return


def surface_force(st, y_d, th_d, press, vy=0.0, vth=0.0):
    """The hand on the pipe: a spring along the surface to (y_d, theta_d), and `press` newtons into it (a pull if
    negative). Nothing along the normal but the press: the arm is relaxed that way."""
    n = known_normal(st.p)
    th = math.radians(th_d)
    x_d = np.array([scene.X_A + scene.R * math.cos(th), y_d, scene.Z_A + scene.R * math.sin(th)])
    th_hat = np.array([-math.sin(th), 0.0, math.cos(th)])
    v_d = np.array([0.0, vy, 0.0]) + scene.R * vth * th_hat
    e = ARM_K * (x_d - st.p) + ARM_B * (v_d - st.v)
    return e - float(e @ n) * n - press * n


def land(st, theta, y, press, speed=0.1):
    """From the air onto the pipe, pressing."""
    yield from air_to(st, on_pipe(theta, y, off=0.02))
    target = on_pipe(theta, y, off=-0.002)
    yield from air_to(st, target, speed=speed, tol=0.0021)
    t0 = st.t
    while st.t - t0 < 0.05:
        yield surface_force(st, y, theta, press)


def rest(st, T, theta, y, press):
    t0 = st.t
    while st.t - t0 < T:
        yield surface_force(st, y, theta, press)


def stroke_y(st, T, theta, y_a, y_b, press, period=3.0, wiggle=None):
    """Back and forth along the pipe, a sine from y_a to y_b and back in `period` seconds. `wiggle(t)` is added."""
    t0 = st.t
    mid, amp = 0.5 * (y_a + y_b), 0.5 * (y_b - y_a)
    while st.t - t0 < T:
        w = 2.0 * math.pi / period
        ph = w * (st.t - t0) - math.pi / 2.0
        f = surface_force(st, mid + amp * math.sin(ph), theta, press, vy=amp * w * math.cos(ph))
        yield f if wiggle is None else f + wiggle(st.t)


def stroke_theta(st, T, y, th_a, th_b, press, period=6.0):
    """Up and down the face."""
    t0 = st.t
    mid, amp = 0.5 * (th_a + th_b), 0.5 * (th_b - th_a)
    while st.t - t0 < T:
        w = 2.0 * math.pi / period
        ph = w * (st.t - t0) - math.pi / 2.0
        yield surface_force(st, y, mid + amp * math.sin(ph), press, vth=math.radians(amp) * w * math.cos(ph))


def pull_off(st, theta, y, rate=60.0, top=30.0, clear=0.02):
    """Pull straight out, the pull growing at `rate` N/s up to `top`, until the tool is `clear` off the pipe."""
    t0 = st.t
    while depth_into_pipe(st.p) > -clear:
        pull = min(top, rate * (st.t - t0))
        if depth_into_pipe(st.p) > 0.0:
            yield surface_force(st, y, theta, -pull)
        else:                                            # free: the arm pulls on, as a person's would for a moment
            yield pull * known_normal(st.p) - ARM_B * 0.2 * (st.v - float(st.v @ known_normal(st.p)) * known_normal(st.p))
        if st.t - t0 > 3.0:
            return
    # the hand brakes the tool once it is clear
    t1 = st.t
    while st.t - t1 < 0.2:
        yield -ARM_B * st.v


def hold_air(st, T, target=None):
    target = st.p.copy() if target is None else np.asarray(target, float)
    t0 = st.t
    while st.t - t0 < T:
        yield ARM_K * (target - st.p) - ARM_B * st.v


def forever(st):
    while True:
        yield ARM_K * (st.p.copy() - st.p) - ARM_B * st.v


__all__ = ["FakeDevice", "RealClock", "VirtualClock", "HandState", "on_pipe", "air_to", "surface_force", "land", "rest",
           "stroke_y", "stroke_theta", "pull_off", "hold_air", "still_hand", "forever", "angle_up", "scene", "os"]
