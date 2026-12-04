"""
Surface Normal Estimator — Core algorithm module for thesis C1 component.

Implements estimation approaches from the literature:
  Level 0: Raw force direction  (Paper 287, Lu & Wen 2015)
  Level 1: Friction-compensated (Paper 89, Nasiri & Wang 2024)
  Level 2: Motion-based adaptive (Paper 312, Doulgeri & Karayiannidis 2008)

Plus novel contributions (no precedent in 71-paper corpus):
  Level 3: EKF fusion — Extended Kalman Filter fusing force + motion constraints
  Level 4: Hybrid complementary filter (Level 1 + Level 2)
  Level 5: Velocity eigenvector analysis — PCA on velocity covariance
  Level 6: Human intent — surface normal from human pushing direction (F_human)
  Level 7: Kazerooni 2D — fixed-mu friction correction (Paper 60, 1988)
  Level 8: Friction gradient — predictive normal from dF_tangential/dt
  Level 9: ADAPTIVE DUAL — geometry-adaptive fusion of Doulgeri + FrictionComp (THESIS C1)
  Level 10: GEOMETRIC COMPLEMENTARY — velocity-orthogonal force projection (THESIS C1)
  Level 11: CURVATURE-ADAPTIVE GEOMETRIC — GeometricComp + adaptive temporal smoothing (THESIS C1)
  Level 12: DOULGERI-GUIDED GEOMETRIC — GeometricComp + Doulgeri curvature detection (THESIS C1)

SIGN CONVENTION (all estimators except HumanIntentEstimator):
  Input:  F_env = environment contact force (points OUTWARD from surface)
  Output: n_hat = outward surface normal (same direction as F_env for pure normal contact)
  Therefore: n_hat = normalize(F_env) is the force-direction baseline

  HumanIntentEstimator: Input is F_HUMAN (raw sensor force, points INTO surface).

All estimators share a common interface:
  state = estimator.update(force, position, velocity, dt)
  state.n_hat → estimated outward surface normal unit vector ∈ R³

Usage:
    from surface_normal_estimator import (
        ForceDirectionEstimator,
        FrictionCompensatedEstimator,
        MotionAdaptiveEstimator,
        EKFEstimator,
        HybridEstimator,
        VelocityEigenvectorEstimator,
        HumanIntentEstimator,
        Kazerooni2DEstimator,
        FrictionGradientEstimator,
        AdaptiveDualEstimator,
        GeometricComplementaryEstimator,
        CurvatureAdaptiveGeometricEstimator,
        DoulgeriGuidedGeometricEstimator,
        decompose_force,
    )
"""

import numpy as np
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def normalize(v):
    """Normalize a vector, returning zero vector if magnitude is too small."""
    mag = np.linalg.norm(v)
    if mag < 1e-10:
        return np.zeros_like(v)
    return v / mag


def decompose_force(force, n_hat):
    """Decompose force into normal and tangential components.

    Uses the standard tangent projector Q = I - n̂n̂ᵀ (Paper 51).

    Args:
        force: 3D force vector [Fx, Fy, Fz]
        n_hat: estimated surface normal (unit vector)

    Returns:
        f_normal: force component along normal
        f_tangent: force component in tangent plane
    """
    n = normalize(n_hat)
    f_n_mag = np.dot(force, n)
    f_normal = f_n_mag * n
    f_tangent = force - f_normal
    return f_normal, f_tangent


@dataclass
class EstimatorState:
    """Common output state for all estimators."""
    n_hat: np.ndarray          # estimated surface normal (unit vector)
    confidence: float = 0.0    # 0-1, how confident the estimate is
    in_contact: bool = False   # whether we think we're in contact
    f_normal: float = 0.0      # normal force magnitude (N)
    f_tangent: float = 0.0     # tangential force magnitude (N)
    friction_coeff: float = 0.0  # estimated friction coefficient


# ---------------------------------------------------------------------------
# Level 0: Raw Force Direction (Paper 287)
# ---------------------------------------------------------------------------

class ForceDirectionEstimator:
    """Estimate surface normal from force direction.

    n̂ = F_env / ||F_env||

    The simplest possible estimator. F_env (environment contact force)
    points along the outward surface normal in the absence of friction.

    Paper 287 (Lu & Wen 2015) — tested on flat whiteboard only.
    """

    def __init__(self, force_threshold=0.5, smoothing_window=5):
        """
        Args:
            force_threshold: minimum force magnitude to consider "in contact" (N)
            smoothing_window: number of samples for moving average filter
        """
        self.force_threshold = force_threshold
        self.smoothing_window = smoothing_window
        self._history = []
        self._n_hat = np.array([0.0, 0.0, 1.0])  # default: upward

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate with new sensor readings.

        Args:
            force: measured force vector [Fx, Fy, Fz] (N)
            position: end-effector position (unused in this estimator)
            velocity: end-effector velocity (unused in this estimator)
            dt: time step (s)

        Returns:
            EstimatorState with current estimate
        """
        f = np.asarray(force, dtype=float)
        f_mag = np.linalg.norm(f)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # F_env already points along outward normal
            n_raw = normalize(f)

            # Moving average filter for smoothing
            self._history.append(n_raw)
            if len(self._history) > self.smoothing_window:
                self._history.pop(0)

            # Average and re-normalize
            n_avg = np.mean(self._history, axis=0)
            self._n_hat = normalize(n_avg)

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=min(f_mag / (self.force_threshold * 5), 1.0) if in_contact else 0.0,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._history.clear()
        self._n_hat = np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------------------
# Level 1: Friction-Compensated (Paper 89)
# ---------------------------------------------------------------------------

class FrictionCompensatedEstimator:
    """Estimate surface normal with Coulomb friction compensation.

    From Paper 89 (Nasiri & Wang 2024), using iterative refinement:
        1. Initial normal from force direction: n0 = normalize(F_env)
        2. Normal force: F_n = dot(F, n0) * n0
        3. Tangential force: F_t = F - F_n
        4. Friction estimate: F_friction = mu * |F_n| * v_hat
        5. Compensated: n1 = normalize(F - F_friction)

    The key insight: raw force direction is biased by friction.
    By estimating mu from the Coulomb ratio |F_t|/|F_n| and subtracting
    the friction force, we recover a cleaner normal estimate.
    """

    def __init__(self, force_threshold=0.5, vel_threshold=0.001,
                 friction_window=20, smoothing_window=5,
                 initial_friction=0.3):
        """
        Args:
            force_threshold: min force to consider contact (N)
            vel_threshold: min velocity for friction estimation (m/s)
            friction_window: samples for friction coefficient averaging
            smoothing_window: samples for normal smoothing
            initial_friction: initial guess for friction coefficient
        """
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.friction_window = friction_window
        self.smoothing_window = smoothing_window
        self._mu_history = [initial_friction]
        self._n_history = []
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._mu_bar = initial_friction

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate with Coulomb friction compensation.

        Args:
            force: F_env (environment force, outward from surface) (N)
            position: end-effector position [x,y,z] (m) -- unused
            velocity: end-effector velocity [vx,vy,vz] (m/s) -- REQUIRED
            dt: time step (s)
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            if v_mag > self.vel_threshold:
                v_hat = v / v_mag

                # Step 1: Use PREVIOUS estimate as reference normal for decomposition
                # (Using normalize(f) would give zero tangential component trivially)
                n_ref = self._n_hat

                # Step 2: Decompose force into normal and tangential using previous normal
                f_n_mag = np.dot(f, n_ref)
                f_normal_vec = f_n_mag * n_ref
                f_tangent_vec = f - f_normal_vec
                f_t_mag = np.linalg.norm(f_tangent_vec)

                # Step 3: Estimate friction coefficient (Coulomb ratio |F_t|/|F_n|)
                if abs(f_n_mag) > 0.5:
                    mu_inst = f_t_mag / abs(f_n_mag)
                    mu_inst = np.clip(mu_inst, 0.0, 2.0)

                    self._mu_history.append(mu_inst)
                    if len(self._mu_history) > self.friction_window:
                        self._mu_history.pop(0)

                weights = np.linspace(0.5, 1.0, len(self._mu_history))
                self._mu_bar = np.average(self._mu_history, weights=weights)

                # Step 4: Subtract estimated friction force (opposes motion)
                # F_env = F_normal + F_friction, where F_friction ≈ -mu*|F_n|*v_hat
                # So F_normal ≈ F_env - F_friction = F_env + mu*|F_n|*v_hat
                f_compensated = f + self._mu_bar * abs(f_n_mag) * v_hat

                # Step 5: Compensated normal
                n_raw = normalize(f_compensated)
            else:
                # Low velocity: fall back to raw force direction (no friction)
                n_raw = normalize(f)

            # Smoothing filter
            self._n_history.append(n_raw)
            if len(self._n_history) > self.smoothing_window:
                self._n_history.pop(0)

            n_avg = np.mean(self._n_history, axis=0)
            self._n_hat = normalize(n_avg)

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=min(f_mag / (self.force_threshold * 5), 1.0) if in_contact else 0.0,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
            friction_coeff=self._mu_bar,
        )

    def reset(self):
        self._n_history.clear()
        self._mu_history = [0.3]
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._mu_bar = 0.3


# ---------------------------------------------------------------------------
# Level 2: Motion-Based Adaptive (Paper 312)
# ---------------------------------------------------------------------------

class MotionAdaptiveEstimator:
    """Estimate surface normal from motion variables via adaptive law.

    From Paper 312 (Doulgeri & Karayiannidis 2008):
        dn̂/dt = -γ · Q̂ · (ṗ + α·Δp)

    where Q̂ = I - n̂n̂ᵀ is the tangent projector.

    Key property: preserves unit norm of the estimate (||n̂|| = 1 for all t).
    Does NOT require force measurement for the adaptation — only position
    and velocity. This is advantageous in pHRI because it avoids the
    human/environment force separation problem.

    Stabilization fixes (vs. Paper 312 original):
    - Sliding-window reference point to prevent position error drift
    - Velocity gating (only adapt when actually sliding)
    - Update step clamping for numerical stability at low sample rates
    """

    def __init__(self, gamma=1.0, alpha=0.5, force_threshold=0.5,
                 vel_threshold=0.005, initial_normal=None,
                 max_step=0.1, ref_decay=0.95):
        """
        Args:
            gamma: adaptation gain (lower = more stable)
            alpha: position error gain
            force_threshold: min force for contact detection (N)
            vel_threshold: min velocity to activate adaptation (m/s)
            initial_normal: initial guess or None for [0,0,1]
            max_step: max |dn*dt| per step (clamp for stability)
            ref_decay: exponential decay for reference position (0.95 = 20-sample half-life)
        """
        self.gamma = gamma
        self.alpha = alpha
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.max_step = max_step
        self.ref_decay = ref_decay
        self._n_hat = normalize(np.asarray(initial_normal or [0, 0, 1], dtype=float))
        self._p_ref = None  # exponential moving average reference position
        self._in_contact_prev = False

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update normal estimate using stabilized motion-based adaptive law.

        Args:
            force: force vector — used only for contact detection
            position: end-effector position [x,y,z] (m) — REQUIRED
            velocity: end-effector velocity [vx,vy,vz] (m/s) — REQUIRED
            dt: time step (s)
        """
        f = np.asarray(force, dtype=float)
        p = np.asarray(position, dtype=float) if position is not None else np.zeros(3)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # Initialize or update reference position (EMA to prevent drift)
            if not self._in_contact_prev or self._p_ref is None:
                self._p_ref = p.copy()
            else:
                self._p_ref = self.ref_decay * self._p_ref + (1 - self.ref_decay) * p

            # Only adapt when actually sliding (velocity gating)
            if v_mag > self.vel_threshold:
                # Tangent projector
                Q = np.eye(3) - np.outer(self._n_hat, self._n_hat)

                # Position error from reference
                delta_p = p - self._p_ref

                # Adaptive law: dn/dt = -gamma * Q * (v + alpha * delta_p)
                dn = -self.gamma * Q @ (v + self.alpha * delta_p)

                # Clamp update step for stability
                dn_mag = np.linalg.norm(dn * dt)
                if dn_mag > self.max_step:
                    dn = dn * (self.max_step / (dn_mag / dt + 1e-10))

                # Euler integration
                n_new = self._n_hat + dn * dt

                # Re-normalize to preserve unit norm
                n_new_norm = normalize(n_new)
                if np.linalg.norm(n_new_norm) > 0.5:
                    self._n_hat = n_new_norm

        self._in_contact_prev = in_contact

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=min(f_mag / (self.force_threshold * 5), 1.0) if in_contact else 0.0,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._p_ref = None
        self._in_contact_prev = False


# ---------------------------------------------------------------------------
# Level 3: Extended Kalman Filter (NOVEL — no precedent in corpus)
# ---------------------------------------------------------------------------

class EKFEstimator:
    """Surface normal estimation via Extended Kalman Filter.

    Novel contribution: no paper in the 71-paper corpus uses an EKF
    for online surface normal estimation during physical human-robot
    interaction.

    State:     x = [nx, ny, nz]^T  (unit normal, constrained to S²)
    Process:   x_{k+1} = x_k + w_k  (slow random walk on unit sphere)

    Measurements (fused):
      z1: Force direction   n_meas = F_env / ||F_env||
          Observation: z1 = x + v1,  H1 = I,  R1 = sigma_f²(|F|,|v|) * I
          Available when |F_env| > threshold.

      z2: Motion constraint  v^T * n ≈ 0  (velocity ⊥ normal during surface contact)
          Observation: z2 = v^T * x ≈ 0,  H2 = v^T,  R2 = sigma_m²(|v|)
          Available when |v| > threshold.

    Key advantages over heuristic blending:
      - Covariance tracks estimation uncertainty → principled confidence metric
      - Noise-adaptive: trusts force more at high force, motion more at high velocity
      - Handles intermittent measurements gracefully (lost contact, zero velocity)
      - The Kalman gain automatically handles the force-vs-motion tradeoff

    Implementation note: we work in R³ and re-project to S² after each update.
    This is standard practice in unit-vector Kalman filtering (Markley 2003).
    """

    def __init__(self, force_threshold=1.0, vel_threshold=0.005,
                 process_noise=0.001, force_noise_base=0.1,
                 motion_noise_base=0.01, initial_normal=None):
        """
        Args:
            force_threshold: min |F_env| for force measurement (N)
            vel_threshold: min |v| for motion constraint (m/s)
            process_noise: Q diagonal (how fast the normal can change)
            force_noise_base: base R1 (lower = trust force more)
            motion_noise_base: base R2 (lower = trust motion constraint more)
            initial_normal: initial guess or None for [0,0,1]
        """
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.q_base = process_noise
        self.r_force_base = force_noise_base
        self.r_motion_base = motion_noise_base

        # State
        self._n_hat = normalize(np.asarray(initial_normal or [0, 0, 1], dtype=float))
        # Covariance (start uncertain)
        self._P = np.eye(3) * 1.0

        # For friction estimation (reuse Paper 89 logic)
        self._mu_history = [0.3]
        self._mu_bar = 0.3
        self._friction_window = 20

        # Track previous contact state
        self._in_contact_prev = False
        self._p_contact = None

    def _predict(self, dt):
        """EKF predict step: constant normal + process noise."""
        # State prediction: n stays the same (constant model)
        # x_{k+1|k} = x_{k|k}  (no dynamics)

        # Process noise: scales with dt (more uncertainty over longer gaps)
        # Project Q into tangent plane of current estimate (noise only changes direction)
        Q_tangent = np.eye(3) - np.outer(self._n_hat, self._n_hat)
        Q = self.q_base * dt * Q_tangent
        self._P = self._P + Q

    def _update_force(self, force, velocity):
        """EKF update with force direction measurement."""
        f = np.asarray(force, dtype=float)
        f_mag = np.linalg.norm(f)

        if f_mag < self.force_threshold:
            return False

        # Measurement: n_meas = -F_env / ||F_env|| (outward normal from env force)
        # We negate because F_env points INTO the surface (reaction pushes outward)
        # Wait — F_env is the environment force which pushes AWAY from surface
        # So n_hat = F_env / ||F_env||
        # But in our convention (estimators use -F because measforce = F_human ≈ -F_env):
        # When we feed F_env to the estimator, the normal IS the force direction
        z = normalize(f)  # F_env already points along outward normal

        # Innovation
        y = z - self._n_hat
        H = np.eye(3)

        # Adaptive measurement noise:
        # - More force = more confident (lower noise)
        # - More velocity = friction corruption (higher noise when sliding fast)
        v_mag = np.linalg.norm(velocity) if velocity is not None else 0.0
        force_confidence = min(f_mag / (self.force_threshold * 5), 1.0)
        friction_penalty = 1.0 + 2.0 * min(v_mag / 0.1, 1.0)  # friction corrupts at high v

        r_force = self.r_force_base / (force_confidence + 0.01) * friction_penalty
        R = r_force * np.eye(3)

        # Kalman gain
        S = H @ self._P @ H.T + R
        try:
            K = self._P @ H.T @ np.linalg.inv(S)
        except np.linalg.LinAlgError:
            return False

        # State update
        self._n_hat = self._n_hat + K @ y
        self._n_hat = normalize(self._n_hat)
        if np.linalg.norm(self._n_hat) < 0.5:
            self._n_hat = np.array([0.0, 0.0, 1.0])
            return False

        # Covariance update (Joseph form for numerical stability)
        IKH = np.eye(3) - K @ H
        self._P = IKH @ self._P @ IKH.T + K @ R @ K.T

        return True

    def _update_motion(self, velocity, force_mag=0.0):
        """EKF update with motion constraint: v^T * n ≈ 0."""
        v = np.asarray(velocity, dtype=float)
        v_mag = np.linalg.norm(v)

        if v_mag < self.vel_threshold:
            return False

        # Measurement: v^T * n should be ≈ 0 (velocity perpendicular to normal)
        z = 0.0  # expected measurement
        h = np.dot(v, self._n_hat)  # predicted measurement
        y = z - h  # innovation (scalar)
        H = v.reshape(1, 3)  # Jacobian (1x3)

        # Adaptive noise: the motion constraint is more reliable when:
        # 1. Velocity is high (actually sliding, not just drifting)
        # 2. Force is high (deep contact, really on the surface)
        # 3. The innovation is small (motion is consistent with current estimate)
        velocity_confidence = min(v_mag / 0.05, 1.0)
        force_confidence = min(force_mag / (self.force_threshold * 3), 1.0)
        consistency = max(0.1, 1.0 - abs(y) / (v_mag + 0.01))

        r_motion = self.r_motion_base / (velocity_confidence * force_confidence * consistency + 0.01)
        R = np.array([[r_motion]])

        # Kalman gain (3x1)
        S = H @ self._P @ H.T + R  # (1x1)
        s_val = S[0, 0]
        if abs(s_val) < 1e-12:
            return False

        K = (self._P @ H.T) / s_val  # (3x1)

        # State update
        self._n_hat = self._n_hat + (K * y).flatten()
        self._n_hat = normalize(self._n_hat)
        if np.linalg.norm(self._n_hat) < 0.5:
            self._n_hat = np.array([0.0, 0.0, 1.0])
            return False

        # Covariance update
        IKH = np.eye(3) - K @ H
        self._P = IKH @ self._P @ IKH.T + K @ R @ K.T

        return True

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Full EKF update cycle: predict → update(force) → update(motion).

        Args:
            force: force vector (F_env after admittance compensation, or raw)
            position: end-effector position [x,y,z] (m)
            velocity: end-effector velocity [vx,vy,vz] (m/s)
            dt: time step (s)
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        p = np.asarray(position, dtype=float) if position is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # EKF predict
            self._predict(dt)

            # EKF update with force direction
            self._update_force(f, v)

            # EKF update with motion constraint (only during sliding)
            if np.linalg.norm(v) > self.vel_threshold:
                self._update_motion(v, force_mag=f_mag)

        self._in_contact_prev = in_contact

        # Confidence from covariance trace (lower trace = more confident)
        # Exponential mapping: always positive, decays smoothly
        trace_P = np.trace(self._P)
        confidence = min(1.0, np.exp(-trace_P)) if in_contact else 0.0

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=confidence,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._P = np.eye(3) * 1.0
        self._in_contact_prev = False
        self._p_contact = None

    @property
    def covariance(self):
        """Current 3x3 estimation covariance matrix."""
        return self._P.copy()

    @property
    def uncertainty_deg(self):
        """1-sigma angular uncertainty in degrees (from covariance trace)."""
        # Approximate: sqrt(trace) of tangent-plane covariance ≈ angular std
        Q_tangent = np.eye(3) - np.outer(self._n_hat, self._n_hat)
        P_tangent = Q_tangent @ self._P @ Q_tangent
        return np.degrees(np.sqrt(np.trace(P_tangent)))


# ---------------------------------------------------------------------------
# Hybrid: Friction-Compensated Force + Motion-Based Adaptive (NOVEL)
# ---------------------------------------------------------------------------

class HybridEstimator:
    """Novel hybrid estimator combining force-based and motion-based approaches.

    No precedent in the 71-paper literature corpus.

    Architecture:
    1. Paper 89's friction-compensated force direction provides a fast but
       noisy "measurement" of the surface normal
    2. Paper 312's motion-based adaptive law provides a smooth, stable
       "prediction" of the surface normal
    3. A complementary filter blends them: high-frequency from force,
       low-frequency from motion adaptation

    The blending uses estimation confidence:
    - High force + moving → trust friction-compensated estimate more
    - Low velocity / low force → trust motion adaptation more
    - The result is smoother than pure force-direction and faster-converging
      than pure motion-based
    """

    def __init__(self, gamma=1.0, alpha=0.5, force_threshold=0.5,
                 vel_threshold=0.005, blend_alpha=0.3,
                 friction_window=20, smoothing_window=3):
        """
        Args:
            gamma: motion adaptation gain
            alpha: position error gain
            force_threshold: contact detection threshold (N)
            vel_threshold: min velocity for friction estimation (m/s)
            blend_alpha: max motion weight at high velocity (0=always force, 1=always motion)
            friction_window: samples for friction averaging
            smoothing_window: samples for final normal smoothing
        """
        self._force_est = FrictionCompensatedEstimator(
            force_threshold=force_threshold,
            vel_threshold=vel_threshold,
            friction_window=friction_window,
            smoothing_window=1,  # no internal smoothing; we blend externally
        )
        self._motion_est = MotionAdaptiveEstimator(
            gamma=gamma,
            alpha=alpha,
            force_threshold=force_threshold,
            vel_threshold=vel_threshold,
        )
        self.blend_alpha = blend_alpha
        self.smoothing_window = smoothing_window
        self._n_history = []
        self._n_hat = np.array([0.0, 0.0, 1.0])

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update hybrid estimate.

        Blends friction-compensated force direction with motion-based
        adaptive law using a complementary filter.
        """
        # Get both estimates
        force_state = self._force_est.update(force, position, velocity, dt)
        motion_state = self._motion_est.update(force, position, velocity, dt)

        in_contact = force_state.in_contact

        if in_contact:
            # Adaptive blending based on velocity
            v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
            v_mag = np.linalg.norm(v)

            # At v=0: trust force (no friction contamination, clean normal)
            # At high v: blend in motion estimate (friction compensation helps)
            motion_weight = self.blend_alpha * min(v_mag / 0.05, 1.0)

            # Blend on the unit sphere (linear interpolation + renormalize)
            n_blended = ((1 - motion_weight) * force_state.n_hat +
                         motion_weight * motion_state.n_hat)
            n_blended = normalize(n_blended)

            # Final smoothing
            self._n_history.append(n_blended)
            if len(self._n_history) > self.smoothing_window:
                self._n_history.pop(0)
            self._n_hat = normalize(np.mean(self._n_history, axis=0))

        f = np.asarray(force, dtype=float)
        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=max(force_state.confidence, motion_state.confidence),
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
            friction_coeff=force_state.friction_coeff,
        )

    def reset(self):
        self._force_est.reset()
        self._motion_est.reset()
        self._n_history.clear()
        self._n_hat = np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------------------
# Level 5: Velocity Eigenvector Analysis (NOVEL)
# ---------------------------------------------------------------------------

class VelocityEigenvectorEstimator:
    """Estimate surface normal from velocity covariance eigenvector analysis.

    Novel contribution: uses the geometric constraint that during surface
    contact, the end-effector velocity is confined to the tangent plane.
    The direction of LEAST motion (smallest eigenvalue of the velocity
    covariance matrix) corresponds to the surface normal.

    Algorithm:
        1. Collect velocity vectors in a sliding window during contact
        2. Compute the 3x3 covariance matrix: C = (1/N) * sum(v_i * v_i^T)
        3. Eigendecompose: C = V * diag(lambda) * V^T
        4. The eigenvector with the smallest eigenvalue is the direction
           of least variance — i.e., the constrained direction = normal
        5. Maintain sign consistency with previous estimate

    Advantages:
        - Does NOT require force measurement for the normal estimate
        - Works purely from kinematics (velocity)
        - Robust to friction (friction changes force direction but not
          the velocity constraint)
        - Natural confidence metric: eigenvalue ratio indicates how
          well-constrained the normal direction is

    Limitations:
        - Requires sufficient motion in the tangent plane to build statistics
        - Latency: needs min_samples before first estimate
        - Assumes contact is maintained throughout the window
        - At 50 Hz, a 50-sample window = 1 second of data
    """

    def __init__(self, window_size=50, force_threshold=0.5,
                 vel_threshold=0.005, min_samples=10):
        """
        Args:
            window_size: sliding window size for velocity collection
            force_threshold: min force to consider contact (N)
            vel_threshold: min velocity magnitude to include sample (m/s)
            min_samples: min samples before producing an estimate
        """
        self.window_size = window_size
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.min_samples = min_samples
        self._vel_buffer = []
        self._n_hat = np.array([0.0, 0.0, 1.0])

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate using velocity covariance eigenvector analysis.

        Args:
            force: force vector — used only for contact detection (N)
            position: end-effector position (unused)
            velocity: end-effector velocity [vx, vy, vz] (m/s) — REQUIRED
            dt: time step (s)

        Returns:
            EstimatorState with current estimate
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # Only collect samples with meaningful velocity (actually sliding)
            if v_mag > self.vel_threshold:
                self._vel_buffer.append(v.copy())
                if len(self._vel_buffer) > self.window_size:
                    self._vel_buffer.pop(0)

            # Need enough samples for meaningful covariance
            if len(self._vel_buffer) >= self.min_samples:
                # Build velocity matrix (N x 3)
                V_mat = np.array(self._vel_buffer)

                # Covariance matrix (3 x 3)
                cov = V_mat.T @ V_mat / len(V_mat)

                # Eigendecomposition (eigh returns ascending eigenvalues)
                eigenvalues, eigenvectors = np.linalg.eigh(cov)

                # Smallest eigenvalue = least motion direction = surface normal
                n_new = eigenvectors[:, 0]  # column 0 has smallest eigenvalue

                # Maintain sign consistency with previous estimate
                if np.dot(n_new, self._n_hat) < 0:
                    n_new = -n_new

                n_new = normalize(n_new)
                if np.linalg.norm(n_new) > 0.5:
                    self._n_hat = n_new
        else:
            # Not in contact: clear buffer (contact region changed)
            self._vel_buffer.clear()

        # Confidence: fraction of buffer filled
        confidence = min(len(self._vel_buffer) / self.window_size, 1.0) if in_contact else 0.0

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=confidence,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._vel_buffer.clear()
        self._n_hat = np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------------------
# Level 6: Human Intent Estimator (NOVEL — F_human as surface cue)
# ---------------------------------------------------------------------------

class HumanIntentEstimator:
    """Estimate surface normal from human pushing force direction.

    Novel contribution: exploits the fact that on the HapticMaster,
    the raw sensor force (measforce) is the HUMAN force, F_human.
    When a human presses a tool against a surface, they push INTO
    the surface. Therefore:

        n_hat ≈ -normalize(F_human)

    This is conceptually different from all other estimators:
    - Force-direction estimators use F_env (environment reaction force)
    - Motion-based estimators use velocity constraints
    - This estimator uses the HUMAN'S intent, encoded in their push direction

    The human has visual perception of the surface and naturally aligns
    their pushing force with the surface normal. This provides a
    zero-latency estimate (no history or convergence needed), though
    it is noisy because human force application is imprecise.

    Algorithm:
        1. During contact, compute -normalize(F_human) at each step
        2. Collect in a sliding window for averaging
        3. Average and renormalize for smoothed estimate

    Advantages:
        - Zero latency: immediate estimate from first contact sample
        - Does not require velocity (works while stationary on surface)
        - Implicitly friction-compensated: the human pushes normal to
          the surface regardless of friction (their intent is normal force)
        - Works as a bootstrap for other estimators

    Limitations:
        - Requires F_human (raw sensor force), NOT F_env
        - Noisy: human force direction varies with grip, posture, fatigue
        - Assumes the human is intentionally pressing into the surface
          (breaks down for tangential wiping motions)
        - Cannot distinguish surface normal from human intent if the
          human deliberately pushes at an angle
    """

    def __init__(self, window_size=100, force_threshold=0.5):
        """
        Args:
            window_size: sliding window for averaging push directions
            force_threshold: min |F_human| to consider contact (N)
        """
        self.window_size = window_size
        self.force_threshold = force_threshold
        self._direction_buffer = []
        self._n_hat = np.array([0.0, 0.0, 1.0])

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate from human pushing force direction.

        IMPORTANT: the 'force' argument must be F_HUMAN (raw sensor force),
        NOT F_env. On HapticMaster, this is the value from 'get measforce'.

        Args:
            force: F_human — human force on the sensor (N)
                   Points INTO the surface when human presses against it.
            position: end-effector position (unused)
            velocity: end-effector velocity (unused)
            dt: time step (s)

        Returns:
            EstimatorState with current estimate
        """
        f = np.asarray(force, dtype=float)
        f_mag = np.linalg.norm(f)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # F_human points INTO surface → outward normal = -F_human direction
            n_sample = normalize(-f)

            if np.linalg.norm(n_sample) > 0.5:
                self._direction_buffer.append(n_sample)
                if len(self._direction_buffer) > self.window_size:
                    self._direction_buffer.pop(0)

            # Average and renormalize
            if len(self._direction_buffer) > 0:
                n_avg = np.mean(self._direction_buffer, axis=0)
                n_avg = normalize(n_avg)
                if np.linalg.norm(n_avg) > 0.5:
                    self._n_hat = n_avg
        else:
            # Not in contact: clear buffer
            self._direction_buffer.clear()

        # Confidence: based on buffer fill and force magnitude
        confidence = 0.0
        if in_contact and len(self._direction_buffer) > 0:
            fill_ratio = min(len(self._direction_buffer) / self.window_size, 1.0)
            force_confidence = min(f_mag / (self.force_threshold * 5), 1.0)
            confidence = fill_ratio * force_confidence

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=confidence,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._direction_buffer.clear()
        self._n_hat = np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------------------
# Level 7: Kazerooni 2D Method — Fixed-mu Friction Correction (Paper 60)
# ---------------------------------------------------------------------------

class Kazerooni2DEstimator:
    """Surface normal estimation with fixed friction coefficient correction.

    Based on Paper 60 (Kazerooni 1988), which estimates surface contact
    angle from force component ratios in 2D. Extended here to 3D.

    The original 2D formulation for each axis pair (i, j):
        tan(alpha) = (mu * F_j - F_i) / (mu * F_i + F_j)

    For 3D, the simplest practical approach is a fixed-mu friction
    correction on the force direction:

        n_corrected = F + mu * |F_n| * v_hat

    This removes the friction bias from the measured force direction,
    similar to FrictionCompensatedEstimator but WITHOUT adaptive mu
    estimation. The friction coefficient is assumed known a priori
    (e.g., from material data sheets or a calibration step).

    Advantages over FrictionCompensatedEstimator:
        - Simpler: no recursive mu estimation, fewer parameters
        - No convergence delay for mu
        - Appropriate when the surface material is known in advance

    Disadvantages:
        - Fixed mu is wrong if the surface material changes
        - Cannot adapt to wear, lubrication, or multi-material surfaces
        - Less accurate than adaptive methods on unknown surfaces

    Historical significance: Kazerooni (1988) was one of the earliest
    works on force-based surface estimation for robotic polishing.
    This estimator serves as a FOUNDATIONAL baseline.
    """

    def __init__(self, friction_coeff=0.3, force_threshold=0.5,
                 vel_threshold=0.005, smoothing_window=5):
        """
        Args:
            friction_coeff: assumed Coulomb friction coefficient (fixed)
            force_threshold: min force for contact detection (N)
            vel_threshold: min velocity for friction correction (m/s)
            smoothing_window: samples for moving average filter
        """
        self.friction_coeff = friction_coeff
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.smoothing_window = smoothing_window
        self._n_history = []
        self._n_hat = np.array([0.0, 0.0, 1.0])

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate with fixed-mu friction correction.

        Args:
            force: F_env (environment force, outward from surface) (N)
            position: end-effector position (unused)
            velocity: end-effector velocity [vx, vy, vz] (m/s) — used
                      for friction correction direction
            dt: time step (s)

        Returns:
            EstimatorState with current estimate
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            if v_mag > self.vel_threshold:
                v_hat = v / v_mag

                # Estimate normal force magnitude from current estimate
                f_n_mag = abs(np.dot(f, self._n_hat))

                # Fixed-mu friction correction:
                # F_measured = F_normal + F_friction
                # F_friction ≈ -mu * |F_n| * v_hat  (Coulomb, opposes motion)
                # F_normal ≈ F_measured + mu * |F_n| * v_hat
                f_compensated = f + self.friction_coeff * f_n_mag * v_hat

                n_raw = normalize(f_compensated)
            else:
                # Low velocity: no friction, use raw force direction
                n_raw = normalize(f)

            # Moving average smoothing
            self._n_history.append(n_raw)
            if len(self._n_history) > self.smoothing_window:
                self._n_history.pop(0)

            n_avg = np.mean(self._n_history, axis=0)
            self._n_hat = normalize(n_avg)

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=min(f_mag / (self.force_threshold * 5), 1.0) if in_contact else 0.0,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
            friction_coeff=self.friction_coeff,
        )

    def reset(self):
        self._n_history.clear()
        self._n_hat = np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------------------
# Level 8: Friction Gradient Estimator (NOVEL — predictive curvature)
# ---------------------------------------------------------------------------

class FrictionGradientEstimator:
    """Predictive surface normal estimation from friction force gradients.

    Novel contribution: no paper in the 71-paper corpus uses the rate
    of change of friction force components to predict surface normal
    changes. This estimator adds PREDICTIVE capability — it anticipates
    where the normal is going, rather than reacting after it has changed.

    Key insight: when sliding along a curved surface, the tangent plane
    rotates at a rate proportional to the surface curvature times the
    sliding speed. This rotation changes the decomposition of contact
    force into normal and tangential components. By tracking dF_tangential/dt,
    we can infer the direction and rate of normal rotation.

    Algorithm:
        1. Bootstrap: start with force-direction estimate of the normal
        2. At each step, decompose force into normal + tangential using
           the current n_hat estimate
        3. Store tangential (friction) force in a buffer
        4. Compute dF_tangential/dt via finite differences
        5. The component of dF_tangential/dt that is decreasing indicates
           that axis is becoming aligned with the normal (tangent plane
           is rotating away from it)
        6. Apply a predictive correction to the current normal estimate:
           n_predicted = n_current + gain * f(dF_t/dt)

    Physical reasoning:
        - On a flat surface: F_tangential is constant → dF_t/dt ≈ 0 → no correction
        - On a convex curve: as we slide, F_tangential components shift as the
          tangent plane rotates. The rate of change = curvature * sliding_speed.
        - The component of dF_t/dt perpendicular to both n_hat and v gives
          the rotation axis; the magnitude gives the rotation rate.

    Advantages:
        - Predictive: anticipates normal changes on curved surfaces
        - Combines well with force-direction baseline (refines rather than replaces)
        - Physically grounded in differential geometry (curvature tensor)

    Limitations:
        - Requires sliding motion (dF_t/dt is meaningless when stationary)
        - Sensitive to force noise (finite differences amplify noise)
        - The prediction gain must be tuned for the expected curvature range
        - Bootstrap phase uses simple force-direction (inherits its limitations)
    """

    def __init__(self, window_size=20, force_threshold=0.5,
                 vel_threshold=0.005, prediction_gain=0.1,
                 smoothing_window=5):
        """
        Args:
            window_size: buffer size for tangential force history
            force_threshold: min force for contact detection (N)
            vel_threshold: min velocity for prediction (m/s)
            prediction_gain: how aggressively to apply predictive correction
            smoothing_window: samples for output smoothing
        """
        self.window_size = window_size
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.prediction_gain = prediction_gain
        self.smoothing_window = smoothing_window
        self._ft_buffer = []       # tangential force history
        self._n_history = []       # output smoothing buffer
        self._n_hat = np.array([0.0, 0.0, 1.0])

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate with predictive friction gradient correction.

        Args:
            force: F_env (environment force, outward from surface) (N)
            position: end-effector position (unused)
            velocity: end-effector velocity [vx, vy, vz] (m/s) — used
                      for prediction gating and direction
            dt: time step (s)

        Returns:
            EstimatorState with current estimate
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # Step 1: Bootstrap normal from force direction
            n_bootstrap = normalize(f)

            # Step 2: Decompose force using CURRENT estimate
            f_normal_vec, f_tangent_vec = decompose_force(f, self._n_hat)

            # Step 3: Store tangential force in buffer
            self._ft_buffer.append(f_tangent_vec.copy())
            if len(self._ft_buffer) > self.window_size:
                self._ft_buffer.pop(0)

            # Step 4: Compute dF_tangential/dt via finite differences
            n_raw = n_bootstrap  # default: fall back to force direction

            if len(self._ft_buffer) >= 3 and v_mag > self.vel_threshold:
                # Central difference on the last few samples
                ft_recent = np.array(self._ft_buffer[-3:])
                # dF_t/dt ≈ (F_t[k] - F_t[k-2]) / (2*dt)
                dft_dt = (ft_recent[-1] - ft_recent[0]) / (2 * dt)

                # Step 5: The component of dF_t/dt that is shrinking
                # indicates the tangent plane is rotating so that axis
                # becomes more aligned with the normal.
                #
                # Predictive correction: the normal is rotating TOWARD
                # the direction where tangential force is decreasing.
                # Project dft_dt onto the tangent plane (remove normal component)
                dft_tangent = dft_dt - np.dot(dft_dt, self._n_hat) * self._n_hat
                dft_tangent_mag = np.linalg.norm(dft_tangent)

                if dft_tangent_mag > 0.01:
                    # The normal is moving toward -dft_tangent direction
                    # (tangential force decreasing = that direction becoming normal)
                    correction = -normalize(dft_tangent) * dft_tangent_mag

                    # Scale by prediction gain and normalize by force magnitude
                    # to make the correction dimensionless
                    correction_scaled = self.prediction_gain * correction / (f_mag + 1e-6)

                    # Apply correction to bootstrap estimate
                    n_predicted = n_bootstrap + correction_scaled * dt
                    n_predicted = normalize(n_predicted)

                    if np.linalg.norm(n_predicted) > 0.5:
                        n_raw = n_predicted

            # Step 6: Output smoothing
            self._n_history.append(n_raw)
            if len(self._n_history) > self.smoothing_window:
                self._n_history.pop(0)

            n_avg = np.mean(self._n_history, axis=0)
            n_smooth = normalize(n_avg)
            if np.linalg.norm(n_smooth) > 0.5:
                self._n_hat = n_smooth
        else:
            # Not in contact: clear buffers
            self._ft_buffer.clear()
            self._n_history.clear()

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=min(f_mag / (self.force_threshold * 5), 1.0) if in_contact else 0.0,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._ft_buffer.clear()
        self._n_history.clear()
        self._n_hat = np.array([0.0, 0.0, 1.0])


# ---------------------------------------------------------------------------
# Level 9: Adaptive Dual Estimator (THESIS C1 CONTRIBUTION)
# ---------------------------------------------------------------------------

class AdaptiveDualEstimator:
    """Geometry-adaptive surface normal estimator that fuses velocity-based
    and force-based approaches depending on detected surface curvature.

    THESIS CONTRIBUTION — no paper in the 71-paper corpus combines online
    curvature detection with estimator switching for unknown surface geometry.

    Motivation (from estimator shootout on 887 Hz HapticMaster data):
      - Doulgeri (velocity-based):  8 deg on flat, 56 deg on curved
      - FrictionComp (force-based): 28 deg on both flat and curved
      - No single estimator works for both geometries.

    Architecture:
      1. PRIMARY: MotionAdaptiveEstimator (Doulgeri) — runs continuously.
         Excellent on constant-normal surfaces because the velocity constraint
         v perp n is exact. Fails on curved surfaces where n changes faster
         than the adaptive law can track.

      2. SECONDARY: FrictionCompensatedEstimator — runs in parallel.
         Uses F_env with Coulomb compensation. Noisier but geometry-agnostic
         since it estimates the instantaneous normal from the current force.

      3. CONSISTENCY DETECTOR: two complementary signals determine blend weight:

         a) DISAGREEMENT: angular difference between Doulgeri and FrictionComp.
            On flat surfaces both converge to [0,0,1] so disagreement is low.
            On curved surfaces Doulgeri locks onto one direction while
            FrictionComp tracks the changing normal — disagreement grows.
            This is the PRIMARY switching signal.

         b) VELOCITY RESIDUAL: |v . n_doulgeri| should be ~0 if the Doulgeri
            normal is correct (velocity is tangent to surface). Large residual
            means Doulgeri's estimate is inconsistent with observed motion.
            This catches cases where both estimators happen to agree but
            Doulgeri is wrong (e.g., just after contact on a new surface).

      4. BLENDING: soft fusion via consistency-dependent weight alpha:
           n_hat = alpha * n_doulgeri + (1 - alpha) * n_friction
         where alpha = 1 when Doulgeri is consistent (flat) and
         alpha -> 0 when inconsistent (curved/wrong).

      5. HUMAN INTENT PRIOR (optional): when both estimators have low
         confidence, use -normalize(F_human) as a tiebreaker. Humans
         instinctively push roughly normal to surfaces (35 deg accuracy
         from shootout data).

    The blending is continuous and smooth — no hard mode switching.
    """

    def __init__(self,
                 # Doulgeri params
                 gamma=1.0, alpha_doulgeri=0.5,
                 # FrictionComp params
                 initial_friction=0.3,
                 # Secondary estimator selection
                 secondary="friction",  # "friction" or "geometric"
                 # Consistency detector
                 disagree_window=30,
                 disagree_threshold_low=15.0,
                 disagree_threshold_high=45.0,
                 residual_weight=0.3,
                 # Blending
                 blend_smoothing=0.05,
                 # Shared
                 force_threshold=0.5,
                 vel_threshold=0.005,
                 smoothing_window=5,
                 # Human intent
                 use_human_intent=False,
                 human_intent_weight=0.15):
        """
        Args:
            gamma: Doulgeri adaptation gain
            alpha_doulgeri: Doulgeri position error gain
            initial_friction: initial mu for FrictionComp
            secondary: which force-based estimator to use as secondary
                       "friction" = FrictionCompensatedEstimator (original)
                       "geometric" = GeometricComplementaryEstimator (cofounders)
            disagree_window: samples for disagreement averaging
            disagree_threshold_low: below this (deg), fully trust Doulgeri
            disagree_threshold_high: above this (deg), fully trust FrictionComp/GeometricComp
            residual_weight: weight of velocity residual in consistency score (0-1)
            blend_smoothing: exponential smoothing for blend weight (0-1, lower=slower)
            force_threshold: min force for contact (N)
            vel_threshold: min velocity for adaptation (m/s)
            smoothing_window: output smoothing filter length
            use_human_intent: enable F_human prior as tiebreaker
            human_intent_weight: max weight for human intent when both estimators low-conf
        """
        # Sub-estimators
        self._doulgeri = MotionAdaptiveEstimator(
            gamma=gamma,
            alpha=alpha_doulgeri,
            force_threshold=force_threshold,
            vel_threshold=vel_threshold,
        )
        self._secondary_type = secondary
        if secondary == "geometric":
            self._secondary = GeometricComplementaryEstimator(
                force_threshold=force_threshold,
                vel_threshold=vel_threshold,
                smoothing_window=3,
            )
        else:
            self._secondary = FrictionCompensatedEstimator(
                force_threshold=force_threshold,
                vel_threshold=vel_threshold,
                initial_friction=initial_friction,
                smoothing_window=3,  # less smoothing — we smooth the blend output
            )

        # Consistency detector state
        self._disagree_window = disagree_window
        self._disagree_history = []
        self._residual_history = []
        self._disagree_lo = disagree_threshold_low
        self._disagree_hi = disagree_threshold_high
        self._residual_weight = residual_weight

        # Blending state
        self._alpha = 1.0  # start trusting Doulgeri (flat prior)
        self._blend_smoothing = blend_smoothing

        # Output smoothing
        self._smoothing_window = smoothing_window
        self._n_history = []
        self._n_hat = np.array([0.0, 0.0, 1.0])

        # Human intent
        self._use_human_intent = use_human_intent
        self._human_intent_weight = human_intent_weight

        # Contact threshold
        self._force_threshold = force_threshold

        # Diagnostics
        self.disagreement_deg = 0.0
        self.velocity_residual = 0.0
        self.consistency_score = 0.0
        self.blend_alpha = 1.0

    def update(self, force, position=None, velocity=None, dt=0.02,
               f_human=None):
        """Update the adaptive estimate.

        Args:
            force: F_env (environment contact force, outward from surface)
            position: end-effector position [x,y,z] (m)
            velocity: end-effector velocity [vx,vy,vz] (m/s)
            dt: time step (s)
            f_human: raw human force (optional, for intent prior)

        Returns:
            EstimatorState with fused estimate
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)
        in_contact = f_mag > self._force_threshold

        # --- Step 1: Run both sub-estimators in parallel ---
        state_d = self._doulgeri.update(force, position, velocity, dt)
        state_f = self._secondary.update(force, position, velocity, dt)

        n_doulgeri = state_d.n_hat
        n_friction = state_f.n_hat

        if not in_contact:
            # Not in contact: reset consistency buffers, hold last estimate
            self._disagree_history.clear()
            self._residual_history.clear()
            self.disagreement_deg = 0.0
            self.velocity_residual = 0.0
            self.blend_alpha = self._alpha

            f_normal, f_tangent = decompose_force(f, self._n_hat)
            return EstimatorState(
                n_hat=self._n_hat.copy(),
                confidence=0.0,
                in_contact=False,
                f_normal=np.linalg.norm(f_normal),
                f_tangent=np.linalg.norm(f_tangent),
                friction_coeff=getattr(state_f, 'friction_coeff', 0.0),
            )

        # --- Step 2: Consistency detection ---

        # Signal A: Angular disagreement between Doulgeri and FrictionComp
        dot_val = np.clip(np.dot(n_doulgeri, n_friction), -1.0, 1.0)
        disagree_deg = np.degrees(np.arccos(abs(dot_val)))  # 0-90 range

        self._disagree_history.append(disagree_deg)
        if len(self._disagree_history) > self._disagree_window:
            self._disagree_history.pop(0)

        # Use EMA of disagreement (recent matters more)
        if len(self._disagree_history) >= 3:
            weights = np.linspace(0.5, 1.0, len(self._disagree_history))
            disagree_smooth = np.average(self._disagree_history, weights=weights)
        else:
            disagree_smooth = disagree_deg
        self.disagreement_deg = disagree_smooth

        # Signal B: Velocity residual — |v . n_doulgeri| / |v|
        # Should be ~0 if Doulgeri is correct (velocity tangent to surface)
        if v_mag > 0.005:
            vel_residual = abs(np.dot(v, n_doulgeri)) / v_mag  # 0-1 range
        else:
            vel_residual = 0.0

        self._residual_history.append(vel_residual)
        if len(self._residual_history) > self._disagree_window:
            self._residual_history.pop(0)
        residual_smooth = np.mean(self._residual_history) if self._residual_history else 0.0
        self.velocity_residual = residual_smooth

        # Combined consistency score: weighted sum of both signals
        # Normalize residual to degrees-like scale (residual of 0.5 ~ 30 deg)
        residual_as_deg = residual_smooth * 60.0  # scale to comparable range
        consistency_metric = ((1.0 - self._residual_weight) * disagree_smooth +
                              self._residual_weight * residual_as_deg)
        self.consistency_score = consistency_metric

        # --- Step 3: Compute blend weight alpha ---
        # alpha = 1 -> trust Doulgeri, alpha = 0 -> trust FrictionComp
        if consistency_metric <= self._disagree_lo:
            alpha_target = 1.0  # consistent: Doulgeri is reliable
        elif consistency_metric >= self._disagree_hi:
            alpha_target = 0.0  # inconsistent: fall back to force
        else:
            # Linear interpolation in the transition zone
            t = (consistency_metric - self._disagree_lo) / (self._disagree_hi - self._disagree_lo)
            alpha_target = 1.0 - t

        # Exponential smoothing of alpha (prevent chattering)
        self._alpha += self._blend_smoothing * (alpha_target - self._alpha)
        self._alpha = np.clip(self._alpha, 0.0, 1.0)
        self.blend_alpha = self._alpha

        # --- Step 4: Weighted blend ---
        n_blend = self._alpha * n_doulgeri + (1.0 - self._alpha) * n_friction
        n_blend = normalize(n_blend)

        # --- Step 5: Human intent prior (optional tiebreaker) ---
        if self._use_human_intent and f_human is not None:
            fh = np.asarray(f_human, dtype=float)
            fh_mag = np.linalg.norm(fh)
            if fh_mag > self._force_threshold:
                # Human pushes INTO surface, so -F_human points along outward normal
                n_human = normalize(-fh)

                # Weight human intent by disagreement between sub-estimators
                # High disagreement = uncertain = lean on human
                disagreement_norm = np.clip(disagree_smooth / 90.0, 0.0, 1.0)
                w_human = self._human_intent_weight * disagreement_norm

                n_blend = (1.0 - w_human) * n_blend + w_human * n_human
                n_blend = normalize(n_blend)

        # --- Step 6: Output smoothing ---
        if np.linalg.norm(n_blend) > 0.5:
            self._n_history.append(n_blend)
            if len(self._n_history) > self._smoothing_window:
                self._n_history.pop(0)

            n_avg = np.mean(self._n_history, axis=0)
            n_smooth = normalize(n_avg)
            if np.linalg.norm(n_smooth) > 0.5:
                self._n_hat = n_smooth

        # --- Confidence: blend of sub-estimator confidences ---
        conf = self._alpha * state_d.confidence + (1.0 - self._alpha) * state_f.confidence

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=conf,
            in_contact=True,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
            friction_coeff=getattr(state_f, 'friction_coeff', 0.0),
        )

    def reset(self):
        self._doulgeri.reset()
        self._secondary.reset()
        self._disagree_history.clear()
        self._residual_history.clear()
        self._n_history.clear()
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._alpha = 1.0
        self.disagreement_deg = 0.0
        self.velocity_residual = 0.0
        self.consistency_score = 0.0
        self.blend_alpha = 1.0


# ---------------------------------------------------------------------------
# Level 10: Geometric Complementary Estimator (THESIS C1 CONTRIBUTION)
# ---------------------------------------------------------------------------

class GeometricComplementaryEstimator:
    """Surface normal estimation via velocity-orthogonal force projection.

    THESIS CONTRIBUTION — a parameter-free, memoryless friction elimination
    that exploits the structural complementarity of two physical signals:

      Force:    F_env points along n (corrupted by friction when sliding)
      Velocity: v lies in the tangent plane (exact, but useless when v ~ 0)

    These two signals have COMPLEMENTARY failure modes:
      - Force fails when sliding (friction tilts the estimate)
      - Velocity fails when stationary (no tangent direction available)
      - Force is exact when stationary (no friction)
      - Velocity is exact when sliding (kinematic constraint)

    The geometric construction:
      When sliding (|v| > threshold):
        n_hat = normalize(F_env - (F_env . v_hat) * v_hat)

      This projects F_env onto the plane perpendicular to velocity.
      Since friction is along v_hat (Coulomb model), the projection
      REMOVES friction exactly, leaving only the normal component.
      No friction coefficient estimation needed. Zero parameters.

      When stationary (|v| ~ 0):
        n_hat = normalize(F_env)

      No friction to compensate. Raw force direction is the normal.

    The blend between regimes is continuous: as |v| -> 0, the projection
    approaches identity (projecting out nothing), so the formula is:

        proj = F_env - beta * (F_env . v_hat) * v_hat
        n_hat = normalize(proj)

    where beta = smooth_step(|v|) transitions from 0 (static) to 1 (sliding).

    Mathematical guarantee (under Coulomb friction during sliding contact):
      F_env = F_n * n + mu * |F_n| * (-v_hat)
      v . n = 0  (velocity tangent to surface)
      => (F_env . v_hat) = -mu * |F_n|  (pure friction component)
      => F_env - (F_env . v_hat) * v_hat = F_n * n  (exact normal recovery)

    Advantages over FrictionComp (Paper 89):
      - No mu estimation (zero parameters vs. friction_window + initial_mu)
      - Exact for any friction coefficient (works with mu = 0.1 or mu = 2.0)
      - Truly memoryless (no history buffers beyond output smoothing)
      - Simpler computation (one dot product + one subtraction)

    Limitations:
      - Assumes Coulomb friction model (breaks for viscous/anisotropic friction)
      - Needs |v| > 0 for friction elimination (but gracefully degrades)
      - Assumes sliding contact (v tangent to surface) — violated during
        penetration or separation transients
    """

    def __init__(self, force_threshold=0.5, vel_threshold=0.01,
                 vel_saturation=0.05, smoothing_window=5):
        """
        Args:
            force_threshold: min |F_env| for contact detection (N)
            vel_threshold: below this, beta = 0 (static mode) (m/s)
            vel_saturation: above this, beta = 1 (full projection) (m/s)
            smoothing_window: output moving average length
        """
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.vel_saturation = vel_saturation
        self.smoothing_window = smoothing_window
        self._n_history = []
        self._n_hat = np.array([0.0, 0.0, 1.0])

        # Diagnostics
        self.beta = 0.0  # current projection strength (0=static, 1=sliding)
        self.friction_removed_N = 0.0  # magnitude of removed friction component

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate with geometric friction elimination.

        Args:
            force: F_env (environment contact force, outward from surface)
            position: end-effector position (unused)
            velocity: end-effector velocity [vx,vy,vz] (m/s) — REQUIRED
            dt: time step (unused, estimator is memoryless)

        Returns:
            EstimatorState with current estimate
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # Compute projection strength beta via smooth step
            if v_mag <= self.vel_threshold:
                beta = 0.0
            elif v_mag >= self.vel_saturation:
                beta = 1.0
            else:
                # Smooth hermite interpolation (smoothstep: 3t^2 - 2t^3)
                t = (v_mag - self.vel_threshold) / (self.vel_saturation - self.vel_threshold)
                beta = t * t * (3.0 - 2.0 * t)
            self.beta = beta

            if beta > 0.0 and v_mag > 1e-8:
                v_hat = v / v_mag

                # Project out the velocity-parallel component of force
                f_along_v = np.dot(f, v_hat)
                f_projected = f - beta * f_along_v * v_hat

                self.friction_removed_N = abs(beta * f_along_v)
            else:
                # Static: raw force direction (friction is zero)
                f_projected = f
                self.friction_removed_N = 0.0

            n_raw = normalize(f_projected)

            # Output smoothing
            self._n_history.append(n_raw)
            if len(self._n_history) > self.smoothing_window:
                self._n_history.pop(0)

            n_avg = np.mean(self._n_history, axis=0)
            n_smooth = normalize(n_avg)
            if np.linalg.norm(n_smooth) > 0.5:
                self._n_hat = n_smooth

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=min(f_mag / (self.force_threshold * 5), 1.0) if in_contact else 0.0,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._n_history.clear()
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self.beta = 0.0
        self.friction_removed_N = 0.0


# ---------------------------------------------------------------------------
# Level 11: Curvature-Adaptive Geometric Estimator (THESIS C1)
# ---------------------------------------------------------------------------

class CurvatureAdaptiveGeometricEstimator:
    """GeometricComp with curvature-adaptive temporal smoothing.

    THESIS CONTRIBUTION — combines the two complementary strengths:
      - GeometricComp excels on curved surfaces (instantaneous, tracks curvature)
      - Temporal smoothing excels on flat surfaces (noise reduction)

    Key insight: the angular velocity of the instantaneous estimate reveals
    whether the surface is curved (high omega) or flat (low omega). This
    determines how much temporal smoothing to apply.

    Algorithm:
      1. Compute instantaneous estimate via GeometricComp projection:
         n_instant = normalize(F_env - (F_env . v_hat) * v_hat)

      2. Apply exponential smoothing to get the output:
         n_output = normalize(alpha * n_instant + (1 - alpha) * n_output_prev)

      3. Measure angular velocity of the SMOOTHED OUTPUT (not instantaneous):
         omega_out = arccos(n_output . n_output_prev) / dt   [rad/s]
         Using the output avoids noise-feeds-noise: on flat, the smoothed
         output is stable → low omega → more smoothing → stays stable
         (self-reinforcing stability). On curved surfaces, the real curvature
         propagates through smoothing → moderate omega → less smoothing.

      4. EMA-smooth omega itself to suppress transients:
         omega_smooth = (1 - omega_ema) * omega_smooth + omega_ema * omega_out

      5. Adapt smoothing rate via sigmoid on curvature signal:
         curvature_signal = omega_smooth * |v|
         alpha = alpha_min + (alpha_max - alpha_min) * sigmoid(curvature - threshold)

    The feedback loop:
      Flat: stable output → low omega_smooth → low alpha → heavy smoothing
            → even more stable output (positive feedback = noise suppression)
      Curved: changing output → moderate omega_smooth → high alpha → light
              smoothing → tracks curvature (balanced feedback)
    """

    def __init__(self, force_threshold=0.5, vel_threshold=0.01,
                 vel_saturation=0.05,
                 alpha_min=0.02, alpha_max=0.5,
                 omega_threshold=1.0, omega_steepness=3.0,
                 omega_ema=0.05):
        """
        Args:
            force_threshold: min |F_env| for contact detection (N)
            vel_threshold: below this, beta=0 (static mode) (m/s)
            vel_saturation: above this, beta=1 (full projection) (m/s)
            alpha_min: smoothing rate on flat surfaces (low = heavy smoothing)
            alpha_max: smoothing rate on curved surfaces (high = responsive)
            omega_threshold: curvature signal midpoint for sigmoid (rad*m/s)
            omega_steepness: sigmoid steepness (higher = sharper transition)
            omega_ema: EMA rate for smoothing omega itself (lower = more stable)
        """
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.vel_saturation = vel_saturation
        self.alpha_min = alpha_min
        self.alpha_max = alpha_max
        self.omega_threshold = omega_threshold
        self.omega_steepness = omega_steepness
        self.omega_ema = omega_ema

        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._n_hat_prev = np.array([0.0, 0.0, 1.0])
        self._omega_smooth = 0.0
        self._initialized = False

        # Diagnostics
        self.beta = 0.0
        self.omega = 0.0         # angular velocity of smoothed output
        self.omega_smooth = 0.0  # EMA-smoothed omega
        self.curvature_sig = 0.0 # omega_smooth * |v|
        self.alpha_current = 0.0 # current adaptive smoothing rate

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate with curvature-adaptive smoothing.

        Args:
            force: F_env (environment contact force, outward from surface)
            position: end-effector position (unused)
            velocity: end-effector velocity [vx,vy,vz] (m/s) — REQUIRED
            dt: time step (seconds)

        Returns:
            EstimatorState with current estimate
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # --- Step 1: GeometricComp projection ---
            if v_mag <= self.vel_threshold:
                beta = 0.0
            elif v_mag >= self.vel_saturation:
                beta = 1.0
            else:
                t = (v_mag - self.vel_threshold) / (self.vel_saturation - self.vel_threshold)
                beta = t * t * (3.0 - 2.0 * t)
            self.beta = beta

            if beta > 0.0 and v_mag > 1e-8:
                v_hat = v / v_mag
                f_along_v = np.dot(f, v_hat)
                f_projected = f - beta * f_along_v * v_hat
            else:
                f_projected = f

            n_instant = normalize(f_projected)
            if np.linalg.norm(n_instant) < 0.5:
                n_instant = self._n_hat.copy()

            # --- Step 2: Adaptive alpha from PREVIOUS output's angular velocity ---
            # Use the smoothed output's change rate, not the instantaneous estimate.
            # This creates self-reinforcing stability on flat surfaces.
            if self._initialized:
                cos_angle = np.clip(np.dot(self._n_hat, self._n_hat_prev), -1.0, 1.0)
                angle_rad = np.arccos(cos_angle)
                omega_out = angle_rad / max(dt, 1e-6)
            else:
                omega_out = 0.0
                self._initialized = True
            self.omega = omega_out

            # EMA-smooth omega to suppress transients
            self._omega_smooth = ((1.0 - self.omega_ema) * self._omega_smooth
                                  + self.omega_ema * omega_out)
            self.omega_smooth = self._omega_smooth

            # Curvature signal = omega_smooth * |v|
            self.curvature_sig = self._omega_smooth * v_mag

            # Sigmoid: alpha_min when flat, alpha_max when curved
            x = self.omega_steepness * (self.curvature_sig - self.omega_threshold)
            sigmoid_val = 1.0 / (1.0 + np.exp(-np.clip(x, -20, 20)))
            alpha = self.alpha_min + (self.alpha_max - self.alpha_min) * sigmoid_val
            self.alpha_current = alpha

            # --- Step 3: Apply smoothing ---
            self._n_hat_prev = self._n_hat.copy()
            n_blended = alpha * n_instant + (1.0 - alpha) * self._n_hat
            n_out = normalize(n_blended)
            if np.linalg.norm(n_out) > 0.5:
                self._n_hat = n_out

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=min(f_mag / (self.force_threshold * 5), 1.0) if in_contact else 0.0,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._n_hat_prev = np.array([0.0, 0.0, 1.0])
        self._omega_smooth = 0.0
        self._initialized = False
        self.beta = 0.0
        self.omega = 0.0
        self.omega_smooth = 0.0
        self.curvature_sig = 0.0
        self.alpha_current = 0.0


# ---------------------------------------------------------------------------
# Level 12: Doulgeri-Guided Geometric Estimator (THESIS C1)
# ---------------------------------------------------------------------------

class DoulgeriGuidedGeometricEstimator:
    """GeometricComp with Doulgeri-disagreement-controlled smoothing.

    THESIS CONTRIBUTION — uses Doulgeri purely as a curvature detector,
    never blending its estimate into the output. This quarantines Doulgeri's
    catastrophic sphere error (93.9 deg) while harvesting its flat-detection
    ability.

    Architecture:
      1. GeometricComp runs as the SOLE estimator producing n_output.
         Its velocity-orthogonal projection removes friction exactly.

      2. Doulgeri runs IN PARALLEL as a curvature detector only.
         Its estimate is NEVER blended into n_output.

      3. The disagreement angle between Doulgeri and GeometricComp controls
         the smoothing rate applied to GeometricComp's output:

         disagreement = angle(n_doulgeri, n_geocomp)

         Low disagreement → flat surface → smooth heavily → noise reduction
         High disagreement → curved surface → trust GeometricComp raw

    Why this works:
      - Flat: Doulgeri converges to [0,0,1] quickly (8.1 deg standalone).
        GeometricComp oscillates around [0,0,1] at 19.3 deg. They AGREE →
        low disagreement → heavy smoothing → GeometricComp output converges.

      - Sphere: Doulgeri locks onto a wrong fixed direction (93.9 deg).
        GeometricComp tracks the changing normal (6.0 deg). They DISAGREE →
        high disagreement → no smoothing → GeometricComp preserved at ~6 deg.

    Critical difference from DualGeo:
      DualGeo: n_out = alpha * n_doulgeri + (1-alpha) * n_geocomp
        → Doulgeri's 93.9 deg sphere error contaminates the output
      This class: n_out = smooth(n_geocomp, rate=f(disagreement))
        → Doulgeri's estimate stays quarantined, only controls smoothing
    """

    def __init__(self, force_threshold=0.5, vel_threshold=0.01,
                 vel_saturation=0.05,
                 # Doulgeri params (for curvature detection)
                 gamma=1.0, alpha_doulgeri=0.5,
                 # Smoothing params
                 alpha_min=0.01, alpha_max=0.5,
                 disagree_threshold_low=10.0,
                 disagree_threshold_high=50.0,
                 disagree_ema=0.05):
        """
        Args:
            force_threshold: min |F_env| for contact detection (N)
            vel_threshold: below this, beta=0 (static mode) (m/s)
            vel_saturation: above this, beta=1 (full projection) (m/s)
            gamma: Doulgeri adaptation gain
            alpha_doulgeri: Doulgeri position error gain
            alpha_min: smoothing rate when flat (low = heavy smoothing)
            alpha_max: smoothing rate when curved (high = responsive)
            disagree_threshold_low: below this (deg), fully flat mode
            disagree_threshold_high: above this (deg), fully curved mode
            disagree_ema: EMA rate for smoothing disagreement signal
        """
        self.force_threshold = force_threshold
        self.vel_threshold = vel_threshold
        self.vel_saturation = vel_saturation
        self.alpha_min = alpha_min
        self.alpha_max = alpha_max
        self.disagree_threshold_low = disagree_threshold_low
        self.disagree_threshold_high = disagree_threshold_high
        self.disagree_ema = disagree_ema

        # Sub-estimators
        self._doulgeri = MotionAdaptiveEstimator(
            gamma=gamma,
            alpha=alpha_doulgeri,
            force_threshold=force_threshold,
            vel_threshold=vel_threshold * 0.5,
        )

        # Output state
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._disagree_smooth = 0.0

        # Diagnostics
        self.beta = 0.0
        self.disagreement = 0.0
        self.disagree_smooth = 0.0
        self.alpha_current = 0.0
        self.n_doulgeri = np.array([0.0, 0.0, 1.0])

    def update(self, force, position=None, velocity=None, dt=0.02):
        """Update estimate.

        Args:
            force: F_env (environment contact force, outward from surface)
            position: end-effector position [x,y,z] (m) — REQUIRED
            velocity: end-effector velocity [vx,vy,vz] (m/s) — REQUIRED
            dt: time step (seconds)

        Returns:
            EstimatorState with current estimate
        """
        f = np.asarray(force, dtype=float)
        v = np.asarray(velocity, dtype=float) if velocity is not None else np.zeros(3)
        p = np.asarray(position, dtype=float) if position is not None else np.zeros(3)
        f_mag = np.linalg.norm(f)
        v_mag = np.linalg.norm(v)

        in_contact = f_mag > self.force_threshold

        if in_contact:
            # --- Step 1: GeometricComp projection (instantaneous estimate) ---
            if v_mag <= self.vel_threshold:
                beta = 0.0
            elif v_mag >= self.vel_saturation:
                beta = 1.0
            else:
                t = (v_mag - self.vel_threshold) / (self.vel_saturation - self.vel_threshold)
                beta = t * t * (3.0 - 2.0 * t)
            self.beta = beta

            if beta > 0.0 and v_mag > 1e-8:
                v_hat = v / v_mag
                f_along_v = np.dot(f, v_hat)
                f_projected = f - beta * f_along_v * v_hat
            else:
                f_projected = f

            n_geo = normalize(f_projected)
            if np.linalg.norm(n_geo) < 0.5:
                n_geo = self._n_hat.copy()

            # --- Step 2: Update Doulgeri in parallel (curvature detector) ---
            state_d = self._doulgeri.update(f, p, v, dt)
            self.n_doulgeri = state_d.n_hat.copy()

            # --- Step 3: Compute disagreement ---
            cos_disagree = np.clip(np.dot(n_geo, self.n_doulgeri), -1.0, 1.0)
            disagreement_deg = np.degrees(np.arccos(cos_disagree))
            self.disagreement = disagreement_deg

            # EMA-smooth disagreement to suppress transients
            self._disagree_smooth = ((1.0 - self.disagree_ema) * self._disagree_smooth
                                     + self.disagree_ema * disagreement_deg)
            self.disagree_smooth = self._disagree_smooth

            # --- Step 4: Adaptive smoothing rate from disagreement ---
            # Low disagreement → flat → alpha_min (heavy smoothing)
            # High disagreement → curved → alpha_max (responsive)
            if self._disagree_smooth <= self.disagree_threshold_low:
                blend = 0.0
            elif self._disagree_smooth >= self.disagree_threshold_high:
                blend = 1.0
            else:
                t = ((self._disagree_smooth - self.disagree_threshold_low)
                     / (self.disagree_threshold_high - self.disagree_threshold_low))
                blend = t * t * (3.0 - 2.0 * t)  # smoothstep

            alpha = self.alpha_min + (self.alpha_max - self.alpha_min) * blend
            self.alpha_current = alpha

            # --- Step 5: Apply adaptive smoothing to GeometricComp output ---
            n_blended = alpha * n_geo + (1.0 - alpha) * self._n_hat
            n_out = normalize(n_blended)
            if np.linalg.norm(n_out) > 0.5:
                self._n_hat = n_out

        f_normal, f_tangent = decompose_force(f, self._n_hat)

        return EstimatorState(
            n_hat=self._n_hat.copy(),
            confidence=min(f_mag / (self.force_threshold * 5), 1.0) if in_contact else 0.0,
            in_contact=in_contact,
            f_normal=np.linalg.norm(f_normal),
            f_tangent=np.linalg.norm(f_tangent),
        )

    def reset(self):
        self._n_hat = np.array([0.0, 0.0, 1.0])
        self._disagree_smooth = 0.0
        self._doulgeri.reset()
        self.beta = 0.0
        self.disagreement = 0.0
        self.disagree_smooth = 0.0
        self.alpha_current = 0.0
        self.n_doulgeri = np.array([0.0, 0.0, 1.0])
