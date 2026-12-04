"""The pipe, read from the build's scene (analysis_20261020/feel_pipe_across.py, imported through setup_scene, never
edited). Depth and angle are the build's own: setup_scene.depth_into_pipe and angle_up, as the paint spike's contact().

Coordinates: device x toward the participant, y along the pipe, z up. The axis runs along y at (X_A, Z_A). theta is the
angle around the axis, 0 at the front (facing the person), positive up. y here is in metres from the pipe's middle Y_C.
"""
from __future__ import annotations

import math

import numpy as np

from setup_scene import scene

R = scene.R
K = scene.K
X_A = scene.X_A
Z_A = scene.Z_A
Y_C = scene.Y_C
Y_L = scene.Y_L
Y_R = scene.Y_R
EXPO = scene.EXPO


def contact(p) -> tuple[float, float, float]:
    """(depth in m, positive while pressing into the pipe; theta in deg, 0 front, + up; y in m from the middle Y_C)."""
    dx, dz = p[0] - X_A, p[2] - Z_A
    return R - math.hypot(dx, dz), math.degrees(math.atan2(dz, dx)), p[1] - Y_C


def contact_force(p) -> float:
    """N: K times the depth while pressing, else 0 (the spike's rule, F = K x depth)."""
    depth = contact(p)[0]
    return K * depth if depth > 0.0 else 0.0


def point_on_pipe(theta_deg: float, y_rel: float, off: float = 0.0) -> np.ndarray:
    """The point at angle theta and y_rel on the surface; off is metres outward from the surface (negative = into it)."""
    a = math.radians(theta_deg)
    r = R + off
    return np.array([X_A + r * math.cos(a), Y_C + y_rel, Z_A + r * math.sin(a)])
