"""TEST SETUP, dry run only: one scripted person per test. Each script does the test's steps on the stand-in device and
presses the keys through the same queue as the window, so a dry run walks through a whole test and ends itself with Esc.

Times are short: a dry run checks the logic and the plumbing, not the robot. The hand's numbers are guesses.
"""
import math

import numpy as np

from setup_scene import angle_up, depth_into_pipe, known_normal
from fake_device import (ARM_B, ARM_K, air_to, hold_air, land, on_pipe, pull_off, rest, scene, stroke_theta, stroke_y,
                         surface_force)

START = (0.15, -0.035, 0.0)      # clear of the pipe: the scene switches on by itself
Y = scene.Y_C                    # the pipe's middle
LEFT, RIGHT = Y - 0.10, Y + 0.10 # the stroke target lines, 20 cm apart (stroke_window_test.py)
TOP = 52.0                       # deg up the pipe: inside T1's top band


def wait_for(st, cond, force):
    """Yield `force()` until cond() is true."""
    while not cond():
        yield force()


def keep(st, theta, y, press):
    return lambda: surface_force(st, y, theta, press)


def done(st):
    """The end of every script: Esc, then hold whatever comes."""
    st.press("esc")
    home = st.p.copy()
    while True:
        yield ARM_K * (home - st.p) - ARM_B * st.v


def next_step(st, i):
    """Press M, and wait for step i to be in effect."""
    st.press("m")


def press_m_until(st, i, force):
    """M until the session reaches step i (M is held back until the step's time is in)."""
    s = st.session
    t = st.t
    st.press("m")
    while s.i < i and not s.done:
        if st.t - t > 1.2:                                   # a key pressed again within 1 s counts as held down
            t = st.t
            st.press("m")
        yield force()


def slide_y(st, theta, y_to, press, speed=0.08):
    """Slide along the pipe to y_to at a set speed."""
    y0, t0 = float(st.p[1]), st.t
    T = abs(y_to - y0) / speed
    sign = 1.0 if y_to > y0 else -1.0
    while st.t - t0 < T:
        y = y0 + sign * speed * (st.t - t0)
        yield surface_force(st, y, theta, press, vy=sign * speed)


def bringup(st):
    s = st.session
    yield from hold_air(st, 0.3)
    yield from press_m_until(st, 1, keep_air(st))
    yield from land(st, 0.0, Y, 6.0)
    st.press(" ")
    yield from rest(st, 0.5, 0.0, Y, 3.0)                  # keeps pressing until the robot has taken over
    yield from rest(st, 1.0, 0.0, Y, 0.0)
    yield from press_m_until(st, 2, keep(st, 0.0, Y, 0.0))
    yield from pull_off(st, 0.0, Y, rate=30.0, top=12.0)
    yield from land(st, 0.0, Y, 3.0)
    yield from rest(st, 0.6, 0.0, Y, 0.0)
    yield from pull_off(st, 0.0, Y, rate=30.0, top=12.0)
    yield from press_m_until(st, 3, keep_air(st))
    yield from land(st, 0.0, Y, 3.0)
    yield from rest(st, 0.5, 0.0, Y, 2.0)
    st.press("e")
    yield from rest(st, 1.4, 0.0, Y, 2.0)
    yield from press_m_until(st, 4, keep(st, 0.0, Y, 2.0))
    yield from done(st)


def keep_air(st):
    home = st.p.copy()
    return lambda: ARM_K * (home - st.p) - ARM_B * st.v


def leave(st):
    s = st.session
    yield from hold_air(st, 0.2)
    while s.state in ("land", "pull", "away"):
        yield from land(st, 0.0, Y, 6.0)
        if st.ctrl.cfg.normal == "hold":                     # hold joins only after a slide
            yield from stroke_y(st, 0.8, 0.0, Y - 0.05, Y + 0.05, 8.0, period=0.8)
        yield from wait_for(st, lambda: s.state != "land", keep(st, 0.0, float(st.p[1]), 0.0))
        yield from pull_off(st, 0.0, Y, rate=60.0, top=25.0, clear=0.03)
        yield from hold_air(st, 0.15)
    while not s.done:
        yield from land(st, 0.0, Y, 6.0)
        if st.ctrl.cfg.normal == "hold":
            yield from stroke_y(st, 0.8, 0.0, Y - 0.05, Y + 0.05, 8.0, period=0.8)
        yield from wait_for(st, lambda: st.ctrl.k >= 1.0 and st.ctrl.g >= 1.0, keep(st, 0.0, Y, 2.0))
        yield from rest(st, 0.2, 0.0, Y, 2.0)
        st.press("e")
        yield from wait_for(st, lambda: s.state != "ramps", keep(st, 0.0, Y, 2.0))
        yield from wait_for(st, lambda: s.state != "ramping" or s.done, keep(st, 0.0, Y, 2.0))
        if not s.done:
            yield from pull_off(st, 0.0, Y, rate=30.0, top=6.0, clear=0.03)
            yield from hold_air(st, 0.2)
    yield from done(st)


def fence(st):
    s = st.session
    yield from hold_air(st, 0.2)
    yield from land(st, 0.0, Y, 8.0)
    yield from stroke_y(st, 1.5, 0.0, Y - 0.06, Y + 0.06, 8.0, period=1.5)
    yield from rest(st, 0.5, 0.0, float(st.p[1]), 0.0)
    yield from press_m_until(st, 1, keep(st, 0.0, float(st.p[1]), 0.0))
    yield from slide_y(st, 0.0, scene.Y_L + 0.002, 2.0)
    yield from slide_y(st, 0.0, Y, 2.0)
    yield from press_m_until(st, 2, keep(st, 0.0, Y, 2.0))
    yield from slide_y(st, 0.0, scene.Y_R - 0.002, 2.0)
    yield from slide_y(st, 0.0, Y, 2.0)
    yield from press_m_until(st, 3, keep(st, 0.0, Y, 2.0))
    yield from pull_off(st, 0.0, Y, rate=60.0, top=25.0)
    # the floor
    yield from air_to(st, (0.05, Y, scene.Z_FLOOR + 0.02))
    yield from push_face(st, (0.05, Y, scene.Z_FLOOR - 0.001), (0.0, 0.08, 0.0))
    yield from press_m_until(st, 4, keep_air(st))
    yield from air_to(st, (0.05, Y, scene.Z_CEIL - 0.02))
    yield from push_face(st, (0.05, Y, scene.Z_CEIL + 0.001), (0.0, 0.08, 0.0))
    yield from press_m_until(st, 5, keep_air(st))
    x_c = scene.chest_x(0.0)
    yield from air_to(st, (x_c - 0.02, 0.0, 0.0))
    yield from push_face(st, (x_c + 0.001, 0.0, 0.0), (0.0, 0.0, 0.08))
    yield from press_m_until(st, 6, keep_air(st))
    yield from air_to(st, (0.1, scene.Y_L + 0.02, 0.0))
    yield from push_face(st, (0.1, scene.Y_L - 0.001, 0.0), (0.0, 0.0, 0.0))
    yield from air_to(st, (0.1, scene.Y_R - 0.02, 0.0))
    yield from push_face(st, (0.1, scene.Y_R + 0.001, 0.0), (0.0, 0.0, 0.0))
    yield from press_m_until(st, 7, keep_air(st))
    # up past the pipe's top on to the wall behind
    yield from air_to(st, on_pipe(40.0, Y, off=0.02))
    yield from land(st, 40.0, Y, 8.0)
    yield from stroke_theta(st, 1.2, Y, 40.0, 58.0, 8.0, period=1.2)
    t0 = st.t                                      # past the top edge: a push up and a little in, then back down
    while st.t - t0 < 0.8:
        yield np.array([-4.0, ARM_K * (Y - st.p[1]), 9.0]) - ARM_B * st.v
    t0 = st.t
    while st.t - t0 < 0.5:
        yield np.array([-4.0, ARM_K * (Y - st.p[1]), -9.0]) - ARM_B * st.v
    yield from press_m_until(st, 8, keep_air(st))
    yield from done(st)


def push_face(st, target, slide):
    """Into a face and along it, on the arm's spring."""
    target = np.asarray(target, float)
    yield from air_to(st, target, speed=0.08, tol=0.004)
    t0 = st.t
    drift = np.asarray(slide, float)
    while st.t - t0 < 0.6:
        x_d = target + drift * (st.t - t0)
        yield ARM_K * (x_d - st.p) - ARM_B * (st.v - drift)


def t1_strokes(st, theta, shake_from=None):
    """T1's steps: strokes from line to line until the step's time is in, M, the next one."""
    s = st.session
    c = st.ctrl
    yield from hold_air(st, 0.2)
    yield from land(st, theta, LEFT, 6.0)
    while not s.done:
        i = s.i
        th = TOP if s.steps[i].text.find("green line") >= 0 else theta

        def shaker(t):
            big = shake_from is not None and c.G >= shake_from
            return np.array([0.0, 4.0 * math.sin(2 * math.pi * 18.0 * t), 0.0]) if big else np.zeros(3)
        t0 = st.t
        while s.i == i and not s.done:
            yield from stroke_y(st, 1.3, th, LEFT, RIGHT, 6.0, period=2.0, wiggle=shaker)
            if st.t - t0 > 1.6 and not c.flagged:
                st.press("m")
        yield from rest(st, 0.3, th, float(st.p[1]), 6.0)
    yield from done(st)


def guard(st):
    yield from t1_strokes(st, 0.0, shake_from=0.50)      # T1 at friction 0.4: calm at G 0.35, shaking at 0.50


def third(st):
    yield from t1_strokes(st, TOP)


def b2(st):
    s = st.session
    yield from hold_air(st, 0.2)
    home = st.p.copy()
    t0 = st.t
    while st.t - t0 < 3.2:                                   # step 1: fast in the air
        x_d = home + 0.03 * np.array([math.sin(9 * (st.t - t0)), math.cos(7 * (st.t - t0)), 0.0])
        yield ARM_K * (x_d - st.p) - ARM_B * st.v
    yield from press_m_until(st, 1, keep_air(st))
    for _ in range(3):                                       # step 2: light touches
        yield from land(st, 0.0, Y, 2.0, speed=0.05)
        yield from rest(st, 0.15, 0.0, Y, 2.0)
        yield from pull_off(st, 0.0, Y, rate=30.0, top=6.0, clear=0.015)
    yield from press_m_until(st, 2, keep_air(st))
    for _ in range(3):                                       # step 3: hard by hand, away fast
        yield from land(st, 0.0, Y, 12.0)
        yield from rest(st, 0.25, 0.0, Y, 12.0)
        yield from pull_off(st, 0.0, Y, rate=200.0, top=20.0, clear=0.05)
        yield from hold_air(st, 0.1)
    yield from press_m_until(st, 3, keep_air(st))
    for _ in range(2):                                       # step 4: the robot presses, given back, away fast
        yield from land(st, 0.0, Y, 6.0)
        st.press(" ")
        yield from rest(st, 1.2, 0.0, Y, 2.0)
        st.press(" ")
        yield from rest(st, 0.4, 0.0, Y, 2.0)
        yield from pull_off(st, 0.0, Y, rate=200.0, top=20.0, clear=0.05)
        yield from hold_air(st, 0.1)
    yield from press_m_until(st, 4, keep_air(st))
    yield from done(st)


def switch(st):
    s = st.session
    rng = np.random.default_rng(4)
    yield from hold_air(st, 0.2)
    yield from land(st, 0.0, Y, 6.0)
    while not s.done:
        block = s.trials[min(s.i, len(s.trials) - 1)][0]
        if block == "air" and float(st.p[0]) < scene.X_FRONT + 0.03:
            yield from pull_off(st, 0.0, Y, rate=60.0, top=25.0, clear=0.03)
            yield from air_to(st, on_pipe(0.0, Y, off=0.05), speed=0.15, tol=0.005)
            yield from hold_air(st, 0.3, target=on_pipe(0.0, Y, off=0.05))
        i = s.i
        force = keep(st, 0.0, Y, 2.0) if block == "pressed" else keep_air(st)   # a light hold: it lands again
        yield from wait_for(st, lambda: s.state == "answer" or s.done, force)
        if not s.done:
            st.press("y" if rng.random() < 0.5 else "n")
        yield from wait_for(st, lambda: s.i != i or s.done, force)
    yield from done(st)


def steer(st):
    s = st.session
    yield from hold_air(st, 0.2)
    yield from land(st, 0.0, LEFT, 8.0)
    for i in (1, 2, 3):
        t0 = st.t
        while s.i < i:
            yield from stroke_y(st, 1.3, 0.0, LEFT, RIGHT, 8.0, period=2.0)
            if st.t - t0 > 1.6:
                st.press("m")
        yield from rest(st, 0.3, 0.0, float(st.p[1]), 8.0)
    yield from done(st)


def cap(st):
    s = st.session
    yield from hold_air(st, 0.2)
    yield from land(st, 0.0, LEFT, 8.0)
    n = len(s.steps)
    for i in range(1, n + 1):
        t0 = st.t
        press = 8.0 if i == 1 else 1.0
        while s.i < i:
            yield from stroke_y(st, 1.3, 0.0, LEFT, RIGHT, press, period=2.0)
            if i > 1:                                       # pull gently: a filled pull up to the margin
                yield from rest(st, 0.4, 0.0, float(st.p[1]), -2.0)
            if st.t - t0 > 1.6:
                st.press("m")
        yield from rest(st, 0.4, 0.0, float(st.p[1]), press)
    yield from done(st)


def hold(st):
    s = st.session
    yield from hold_air(st, 0.2)
    yield from land(st, 0.0, Y, 8.0)
    yield from stroke_y(st, 1.2, 0.0, Y - 0.06, Y + 0.06, 8.0, period=1.2)     # the first slide
    yield from rest(st, 0.4, 0.0, float(st.p[1]), 0.0)
    yield from press_m_until(st, 1, keep(st, 0.0, float(st.p[1]), 0.0))
    for y in (LEFT, Y, RIGHT):                                                 # block 1: holds
        yield from stroke_y(st, 0.9, 0.0, y - 0.04, y + 0.04, 0.0, period=0.9)
        yield from rest(st, 0.5, 0.0, float(st.p[1]), 0.0)
    yield from press_m_until(st, 2, keep(st, 0.0, float(st.p[1]), 0.0))
    y = float(st.p[1])
    yield from stroke_theta(st, 2.4, y, -40.0, 40.0, 0.0, period=2.4)          # block 2: around the pipe
    yield from rest(st, 0.5, -40.0, y, 0.0)
    yield from press_m_until(st, 3, keep(st, -40.0, y, 0.0))
    yield from slide_theta(st, y, -40.0, -31.0, 0.0, rate_deg=1.8)             # block 3: creep, about 6 mm/s
    yield from rest(st, 0.5, -31.0, y, 0.0)
    yield from press_m_until(st, 4, keep(st, -31.0, y, 0.0))
    yield from stroke_theta(st, 1.5, y, -36.0, -26.0, 0.0, period=0.5)         # block 4: scrubs
    yield from rest(st, 0.5, -31.0, y, 0.0)
    yield from press_m_until(st, 5, keep(st, -31.0, y, 0.0))
    for rate in (60.0, 600.0):                                                 # block 5: landings, a slow pull and a fast one
        yield from pull_off(st, -31.0, y, rate=rate, top=25.0, clear=0.02)
        yield from land(st, -31.0, y, 8.0)
        yield from stroke_y(st, 0.5, -31.0, y - 0.03, y + 0.03, 8.0, period=0.5)
    yield from press_m_until(st, 6, keep(st, -31.0, y, 0.0))
    yield from done(st)


GREEN_DEG = -20.0                 # the green strip's angle (window.SIDE_DEG): test 10's still holds and its sideways strokes
HOLD_CHANGE_S = 1.0               # s a scripted hand takes to relax or take the weight, GUESS (a person, not one reading)


def weight(st):
    """Test 10 with the weight block's law (Ralph, 2026-11-11, "you hold the tool"; README test 10). In the air the hand
    carries all of the tool's weight. CARRIED (steps 1 and 3): on the pipe too, so its push along the normal is the weight's
    own and the gap fill on hand plus weight gives 15 N. RELAXED (steps 2 and 4): the hand holds only the weight's pull along
    the surface, so below the middle the press, at most F_d + m, is all that holds the tool on (NOTE_2026-11-11: 9.6 N at
    -20 deg). The rounds press 4 N by hand as well. Step 5: the let-go, the hand off 1.5 s, then back."""
    c = st.ctrl

    def weight_up():
        return np.array([0.0, 0.0, c.W_now])

    def relaxed():
        W = weight_up()
        if depth_into_pipe(st.p) > -0.003:
            n = known_normal(st.p)
            return W - float(W @ n) * n
        return W

    def with_(hand, gen):
        for f in gen:
            yield f + hand()

    def blend(gen, frm, to, T=HOLD_CHANGE_S):
        """The hand changes its hold over T s, as a person relaxes or takes the weight: a hand that lets go of the
        weight's 8 N along the normal in one reading knocks the stand-in's tool off the pipe (dry run, 2026-11-12)."""
        t0 = st.t
        for f in gen:
            s = min((st.t - t0) / T, 1.0)
            yield f + (1.0 - s) * frm() + s * to()

    yield from with_(weight_up, hold_air(st, 1.2))                               # the weight comes on in the air, over 1 s
    yield from with_(weight_up, land(st, GREEN_DEG, Y, 8.0))
    yield from with_(weight_up, stroke_y(st, 1.2, GREEN_DEG, Y - 0.06, Y + 0.06, 8.0, period=1.2))   # earns trust
    y = float(st.p[1])
    yield from with_(weight_up, rest(st, 1.6, GREEN_DEG, y, 0.0))                # step 1: still, carried
    yield from press_m_until(st, 1, lambda: keep(st, GREEN_DEG, y, 0.0)() + weight_up())
    yield from blend(rest(st, 1.6, GREEN_DEG, y, 0.0), weight_up, relaxed)      # step 2: still, relaxed
    yield from press_m_until(st, 2, lambda: keep(st, GREEN_DEG, y, 0.0)() + relaxed())
    prev = relaxed
    for step, hand in ((3, weight_up), (4, relaxed)):                            # steps 3 and 4: a round each
        yield from blend(stroke_y(st, 1.8, GREEN_DEG, Y - 0.15, Y + 0.15, 4.0, period=1.0), prev, hand)   # the strip's centre
        yield from with_(hand, slide_theta(st, Y, GREEN_DEG, -40.0, 4.0, rate_deg=20.0))
        yield from with_(hand, stroke_theta(st, 2.4, Y, -40.0, 30.0, 4.0, period=1.2))
        yield from with_(hand, slide_theta(st, Y, -40.0, GREEN_DEG, 4.0, rate_deg=20.0))
        yield from press_m_until(st, step, lambda hand=hand: keep(st, GREEN_DEG, Y, 4.0)() + hand())
        prev = hand
    # step 5: to the middle, a short slide to earn trust, then the hand comes off
    yield from blend(slide_theta(st, Y, GREEN_DEG, 0.0, 4.0, rate_deg=20.0), prev, weight_up)
    yield from with_(weight_up, stroke_y(st, 0.6, 0.0, Y - 0.03, Y + 0.03, 4.0, period=0.6))
    yield from with_(weight_up, rest(st, 0.8, 0.0, float(st.p[1]), 0.0))
    t0 = st.t
    while st.t - t0 < 1.5:                                                       # hand off: the tool goes where it goes
        yield np.zeros(3)
    yield from with_(weight_up, hold_air(st, 0.4))                               # the hand takes the handle again
    yield from press_m_until(st, 5, lambda: ARM_K * (st.p.copy() - st.p) - ARM_B * st.v + weight_up())
    yield from with_(weight_up, done(st))


def feel(st):
    """One friction trial: land and slide so the guess earns trust, relax so the robot presses, M, sideways strokes along the
    green strip until the session moves on by itself, then the answers 2 and N. No Esc: the run must end by itself."""
    s, c = st.session, st.ctrl
    yield from hold_air(st, 0.2)
    yield from land(st, 0.0, Y, 8.0)
    yield from stroke_y(st, 1.2, 0.0, Y - 0.06, Y + 0.06, 8.0, period=1.2)     # the slide that earns trust
    y = float(st.p[1])
    yield from wait_for(st, lambda: c.k >= 1.0 and c.g >= 1.0, keep(st, 0.0, y, 0.0))
    yield from rest(st, 0.3, 0.0, y, 0.0)
    t = st.t
    st.press("m")
    while s.state == "start":
        if st.t - t > 1.2:
            t = st.t
            st.press("m")
        yield keep(st, 0.0, y, 0.0)()
    while s.state == "strokes":                                                  # 30 cm, as the strip on the TV
        yield from stroke_y(st, 1.0, 0.0, Y - 0.15, Y + 0.15, 0.0, period=2.0)
    yield from rest(st, 0.3, 0.0, float(st.p[1]), 0.0)
    st.press("2")
    yield from wait_for(st, lambda: s.state != "rating", keep(st, 0.0, float(st.p[1]), 0.0))
    st.press("n")
    home = st.p.copy()
    while True:                                                                  # holds on; the run ends by itself
        yield ARM_K * (home - st.p) - ARM_B * st.v


def course(st):
    """The course check: both strips with the robot pressing, twice (the stand-in has one hand, so light and firm are the
    same here), then the limp arm at three spots, its weight resting on the handle."""
    s, c = st.session, st.ctrl
    yield from hold_air(st, 0.2)
    yield from land(st, 0.0, Y, 8.0)
    yield from stroke_y(st, 1.2, 0.0, Y - 0.06, Y + 0.06, 8.0, period=1.2)     # the slide that earns trust
    y = float(st.p[1])
    yield from wait_for(st, lambda: c.k >= 1.0 and c.g >= 1.0, keep(st, 0.0, y, 0.0))
    yield from press_m_until(st, 1, keep(st, 0.0, y, 0.0))

    def settle():
        """After M: hold still until the next step is in, as the TV asks ("Hold still: next step coming")."""
        here, y_here = angle_up(st.p), float(st.p[1])
        yield from wait_for(st, lambda: c.pending is None, keep(st, here, y_here, 0.0))

    def go(deg, y_to):
        """Around the pipe to deg where it is, then along it to y_to: no jump in the hand's spring."""
        yield from settle()
        yield from slide_theta(st, float(st.p[1]), angle_up(st.p), deg, 0.0, rate_deg=40.0)
        yield from slide_y(st, deg, y_to, 0.0)

    def m_key():
        """M, then a moment still so the key reaches the session before the hand decides what comes next."""
        st.press("m")
        yield from rest(st, 0.05, angle_up(st.p), float(st.p[1]), 0.0)

    for _grip in range(2):
        yield from go(-40.0, Y)
        i, t0 = s.i, st.t
        while s.i == i:                                                          # up and down, -40 to +30 deg
            yield from stroke_theta(st, 2.0, Y, -40.0, 30.0, 0.0, period=2.0)
            if st.t - t0 > 1.6:
                yield from m_key()
        yield from go(-20.0, Y - 0.15)
        i, t0 = s.i, st.t
        while s.i == i:                                                          # sideways at -20 deg, 30 cm
            yield from stroke_y(st, 2.0, -20.0, Y - 0.15, Y + 0.15, 0.0, period=2.0)
            if st.t - t0 > 1.6:
                yield from m_key()
    arm = np.array([0.0, 0.0, -5.0])                                             # the limp arm's weight on the handle, GUESS
    for k, deg in enumerate((-35.0, 0.0, 30.0)):
        yield from go(deg, Y)
        t0 = st.t
        while st.t - t0 < 1.2:                                                   # the rest: a dry run's steps are a tenth
            yield keep(st, deg, Y, 0.0)() + arm
        yield from press_m_until(st, 6 + k, lambda d=deg: keep(st, d, Y, 0.0)() + arm)
    yield from settle()
    yield from done(st)


def slide_theta(st, y, th_a, th_b, press, rate_deg=2.0):
    t0 = st.t
    T = abs(th_b - th_a) / rate_deg
    sign = 1.0 if th_b > th_a else -1.0
    while st.t - t0 < T:
        th = th_a + sign * rate_deg * (st.t - t0)
        yield surface_force(st, y, th, press, vth=math.radians(sign * rate_deg))


def emgpress(st):
    """Test 13's scripted hand: emgpress.py keeps it with the test (imported here, when it runs: no import loop)."""
    from emgpress import script
    yield from script(st)


SCRIPTS = {"emgpress": emgpress,
           "weight": weight, "bringup": bringup, "leave": leave, "fence": fence, "guard": guard, "third": third, "b2": b2, "switch": switch,
           "steer": steer, "cap": cap, "hold": hold, "feel": feel, "course": course}


def plan_for(mode):
    script = SCRIPTS[mode]

    def plan(st):
        while st.session is None or st.ctrl is None:         # until the loop has attached them
            yield ARM_K * (st.p.copy() - st.p) - ARM_B * st.v
        yield from script(st)
    return plan
