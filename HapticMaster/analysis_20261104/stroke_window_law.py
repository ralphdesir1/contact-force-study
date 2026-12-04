"""Law A of controller part 5 (CONTROLLER_MATRIX.md, 2026-11-02, corrected by CORR-72) and the blind schedule for the
lab check of G's window (2026-11-04). Pure functions, tested in test_stroke_window_law.py.

S_r = cap_5N[ G fade(|v_t|) P_t F_h ], P_t = I - n n^T: the hand's push along the surface, times G, faded out when the
tool is still. No friction part (c = 0) and no weight term (the tests run with the weight off).
"""
import math
import random

import numpy as np

V_MOVE = 0.02        # m/s: the gain fades in between V_MOVE and 2 V_MOVE (the speed fade of part 5's analysis)
STROKE_MAX = 5.0     # N, cap on the stroke help


def fade(sp, v_move=V_MOVE):
    """0 below v_move, 1 above 2 v_move, a straight ramp in between."""
    return min(1.0, max(0.0, (sp - v_move) / v_move))


def stroke_A(f, v, n, G, cap=STROKE_MAX, v_move=V_MOVE):
    """The robot's stroke push for hand force f and velocity v on a surface with unit normal n.
    Returns (S_r, fade value)."""
    f, v, n = np.asarray(f, float), np.asarray(v, float), np.asarray(n, float)
    ft = f - (f @ n) * n
    vt = v - (v @ n) * n
    fd = fade(float(np.linalg.norm(vt)), v_move)
    s = G * fd * ft
    mag = float(np.linalg.norm(s))
    if mag > cap:
        s = s * (cap / mag)
    return s, fd


def stroke_AB(f, v, n, G, c, mu_hat, N_read, cap=STROKE_MAX, v_move=V_MOVE):
    """Law A plus a partial friction help (option B of part 5): c times the friction the robot reads, mu_hat N_read,
    along the motion in the surface, faded out when still. Returns (S_r, fade value)."""
    f, v, n = np.asarray(f, float), np.asarray(v, float), np.asarray(n, float)
    ft = f - (f @ n) * n
    vt = v - (v @ n) * n
    sp = float(np.linalg.norm(vt))
    fd = fade(sp, v_move)
    s = G * fd * ft
    if sp > 1e-9:
        s = s + c * fd * mu_hat * max(N_read, 0.0) * vt / sp
    mag = float(np.linalg.norm(s))
    if mag > cap:
        s = s * (cap / mag)
    return s, fd


def update_mu(mu, fenv, n, v, dt, tau=0.5, n_min=2.0, v_move=V_MOVE):
    """The robot's own friction estimate: while sliding (over 2 v_move) and pressed (over n_min), move toward the
    surface's push against the motion over its push out of the surface, with time constant tau; else hold."""
    fenv, n, v = np.asarray(fenv, float), np.asarray(n, float), np.asarray(v, float)
    vt = v - (v @ n) * n
    sp = float(np.linalg.norm(vt))
    N_read = float(fenv @ n)
    if sp < 2 * v_move or N_read < n_min:
        return mu
    ratio = max(0.0, -float((fenv - (fenv @ n) * n) @ (vt / sp))) / N_read
    return min(1.0, max(0.0, mu + min(1.0, dt / tau) * (ratio - mu)))


def blind_schedule(levels=(0.2, 0.35), n=10, seed=None):
    """One block per level, in the order given; in each block half the trials have the help on, shuffled."""
    rng = random.Random(seed)
    trials = []
    for block, G in enumerate(levels, start=1):
        states = [True] * (n // 2) + [False] * (n - n // 2)
        rng.shuffle(states)
        for i, on in enumerate(states, start=1):
            trials.append({"trial": len(trials) + 1, "block": block, "in_block": i, "G": G, "on": on})
    return trials


def binom_tail(k, n):
    """P(at least k right out of n) by guessing (p = 0.5)."""
    return sum(math.comb(n, j) for j in range(k, n + 1)) / 2 ** n
