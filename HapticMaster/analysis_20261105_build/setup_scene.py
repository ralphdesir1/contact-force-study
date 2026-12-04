"""TEST SETUP of the build of 2026-11-05: the scene and the referee. Nothing here is the control law.

The scene is analysis_20261020/feel_pipe_across.py, imported unchanged (pipe across the participant, r 0.20 m, in the
invisible box). The known pipe is the referee only: it logs how far off a guess is and, in the tests that say so,
supplies the normal so that a test of something else cannot be confused by the guess.

Label of every function: test setup, except fence_distance, which is the safety layer's one known shape (D4: the fence
is apparatus with a known shape, like the robot's own end stops, so using it does not use the pipe's geometry).
"""
import math
import os
import sys

import numpy as np

sys.dont_write_bytecode = True                 # no __pycache__ next to the record scripts this build imports
HERE = os.path.dirname(os.path.abspath(__file__))
HM = os.path.dirname(HERE)
for folder in (os.path.join(HM, "analysis_20261104"), os.path.join(HM, "analysis_20261029"),
               os.path.join(HM, "analysis_20261020"), HM):
    if folder not in sys.path:
        sys.path.insert(0, folder)
import feel_pipe_across as scene  # noqa: E402

TOUCH = -0.001                 # m, the spike's "touching the known pipe" line (stroke_window_test.py); test setup
GUARD_DEG = 15.0               # deg, the referee guard against the known pipe (stroke_window_test.py); test setup,
#                                never in the controller (CONTROLLER_PARTS_1_TO_7.html, "Method or setup?")
TOP_BAND = (45.0, 60.0)        # deg up the pipe, the top band of T1 (LAB_TESTS_2026-11-05.md)


def known_normal(p):
    """Outward normal of the pipe at the handle (from the axis to the handle, across the pipe). Referee."""
    dx, dz = p[0] - scene.X_A, p[2] - scene.Z_A
    r = math.hypot(dx, dz) or 1e-9
    return np.array([dx / r, 0.0, dz / r])


def depth_into_pipe(p):
    """m, positive while pressing into the pipe. Referee."""
    return scene.R - math.hypot(p[0] - scene.X_A, p[2] - scene.Z_A)


def angle_up(p):
    """deg around the pipe's axis, 0 = front, + up. Referee."""
    return math.degrees(math.atan2(p[2] - scene.Z_A, p[0] - scene.X_A))


def fence_distance(p):
    """Distance (m) from the tool to the nearest of the five faces of D4: floor, ceiling, the chest-side face, the two
    end walls. The pipe and the back wall are not fence faces (DECISIONS.md, D4)."""
    x, y, z = p[0], p[1], p[2]
    chest = min(scene.RHO_T - ((x + scene.A) * math.cos(f) + y * math.sin(f)) for f in scene.PHI_K)
    return min(z - scene.Z_FLOOR, scene.Z_CEIL - z, y - scene.Y_L, scene.Y_R - y, chest)
