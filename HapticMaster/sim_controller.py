"""
HapticMaster Simulator — Controller Module.

Implements the combo control architectures from the lab journal.
Each controller reads simulated sensor data (position, velocity, force)
and outputs a bias force command — exactly as it would on the real device.

The controller code is IDENTICAL to what will run on the real HapticMaster.
Only the data source changes (simulator vs TCP).

Combo architectures:
    0: No control (baseline — pure admittance, no bias force)
    1: Liu-Extended (Paper 2 + DoulgeriGuidedGeo estimator)
    2: DoulgeriPHRI (Paper 312 + human port — normal regulated, tangential amplified)
    4: Quality-Gated (novel — estimation confidence as authority trigger)
    5: Estimator-only (estimate n_hat but don't apply control forces)
    6: TangentialAssist (pure tangential power assist, no normal regulation)
    7: ForceFollower (amplifies human's normal force — robot does the pressing)
"""

import numpy as np
from surface_normal_estimator import (
    DoulgeriGuidedGeometricEstimator,
    GeometricComplementaryEstimator,
    normalize,
)


# ===========================================================================
# 3-Layer Contact Quality Signal
# ===========================================================================

class QualitySignal:
    """3-layer contact quality signal.

    Layer 1: Geometric contact (binary — from contact detection)
    Layer 2: Force quality — logistic sigmoid on |F_env|
    Layer 3: Sliding quality — rejects bouncing (v parallel to n)

    Combined: q = contact * P_force * P_sliding

    Hysteresis: contact loss is held for `hold_samples` before quality decays.
    This prevents brief dropouts (e.g. fast sphere movement) from releasing
    the controller. Contact gain is always immediate.
    """

    def __init__(self, F_mid=2.0, F_steep=3.0,
                 slide_mid=0.5, slide_steep=8.0,
                 vel_min=0.005, hold_samples=30, q_floor=0.0):
        self.F_mid = F_mid
        self.F_steep = F_steep
        self.slide_mid = slide_mid
        self.slide_steep = slide_steep
        self.vel_min = vel_min
        self.hold_samples = hold_samples  # ~50ms at 580Hz — hysteresis on release
        self.q_floor = q_floor            # minimum authority while in contact
                                          # prevents full release during bad F_env estimation
                                          # (e.g. fast movement → M*a ≈ F_human → F_env ≈ 0)

        # Smoothed quality for stability
        self._q_smooth = 0.0
        self._ema_rate = 0.05  # low = heavy smoothing

        # Hysteresis state
        self._hold_counter = 0  # counts down when contact is lost

    def compute(self, F_env: np.ndarray, velocity: np.ndarray,
                n_hat_estimate: np.ndarray, in_contact: bool) -> float:
        """Compute quality signal q in [0, 1].

        Args:
            F_env: environment contact force (N)
            velocity: end-effector velocity (m/s)
            n_hat_estimate: current normal estimate (for sliding check)
            in_contact: whether geometric contact is detected

        Returns:
            q: quality signal in [0, 1]
        """
        actual_in_contact = in_contact  # save before hysteresis modifies it

        if in_contact:
            # Contact made — reset hold counter immediately
            self._hold_counter = self.hold_samples
        else:
            if self._hold_counter > 0:
                # Hysteresis: brief dropout — pretend still in contact
                self._hold_counter -= 1
                in_contact = True  # treat as in contact for this sample
            else:
                # Hold expired — actually release
                self._q_smooth *= 0.95
                return self._q_smooth

        # Layer 2: Force quality
        fenv_mag = np.linalg.norm(F_env)
        P_force = 1.0 / (1.0 + np.exp(-self.F_steep * (fenv_mag - self.F_mid)))

        # Layer 3: Sliding quality
        vel_mag = np.linalg.norm(velocity)
        if vel_mag > self.vel_min:
            # How much velocity is along the normal (bouncing) vs tangent (sliding)
            v_hat = velocity / vel_mag
            v_normal_ratio = abs(np.dot(v_hat, n_hat_estimate))
            P_sliding = 1.0 / (1.0 + np.exp(self.slide_steep * (v_normal_ratio - self.slide_mid)))
        else:
            P_sliding = 1.0  # can't tell when stationary, assume OK

        # Combined
        q_raw = P_force * P_sliding

        # Smooth for stability (avoid chattering authority)
        self._q_smooth += self._ema_rate * (q_raw - self._q_smooth)
        q_out = np.clip(self._q_smooth, 0.0, 1.0)

        # Floor: never fully release while genuinely in contact.
        # Prevents bad F_env estimation (fast movement → M*a ≈ F_human → F_env ≈ 0)
        # from dropping authority to zero when the arm is clearly on the surface.
        if actual_in_contact:
            q_out = max(q_out, self.q_floor)

        return q_out

    def reset(self):
        self._q_smooth = 0.0
        self._hold_counter = 0


# ===========================================================================
# Controller State (returned to simulator for logging)
# ===========================================================================

class ControllerOutput:
    """Output of one controller step — for logging and visualization."""

    def __init__(self):
        self.n_hat = np.array([0.0, 0.0, 1.0])   # estimated normal
        self.quality = 0.0                          # quality signal q
        self.authority = 0.0                        # alpha (0=human, 1=robot)
        self.F_bias = np.zeros(3)                   # commanded bias force
        self.F_normal_reg = np.zeros(3)             # normal regulation component
        self.F_tangent_assist = np.zeros(3)         # tangential assist component
        self.F_env_estimated = np.zeros(3)          # estimated environment force
        self.estimation_error_deg = 0.0             # error vs ground truth (if known)


# ===========================================================================
# Base Controller
# ===========================================================================

class BaseController:
    """Base class for all combo controllers."""

    def __init__(self, m_virtual=3.0, damping=None, use_bv=True):
        self.m_virtual = m_virtual
        self.use_bv = use_bv  # if False: disable +B*v damping compensation (for comparison)
        # Device damping coefficients (known — we set them)
        self._damping = np.array(damping if damping is not None else [10.0, 10.0, 10.0])
        # The bias force the device model is using, for the F_env recovery. step() stores the
        # commanded bias; a runner that applies something else (start ramp, not sent) must
        # report it with note_applied_bias().
        self._prev_F_bias = np.zeros(3)

    def step(self, position: np.ndarray, velocity: np.ndarray,
             acceleration: np.ndarray, F_measured: np.ndarray,
             in_contact: bool, dt: float) -> ControllerOutput:
        """One control cycle.

        Args:
            position: end-effector position [x,y,z] (m)
            velocity: end-effector velocity [vx,vy,vz] (m/s)
            acceleration: model acceleration [ax,ay,az] (m/s²)
            F_measured: measforce reading = F_human (N)
            in_contact: contact flag
            dt: time since last call (s)

        Returns:
            ControllerOutput with bias force and diagnostics
        """
        raise NotImplementedError

    def reset(self):
        """Reset controller state."""
        self._prev_F_bias = np.zeros(3)

    def note_applied_bias(self, F_applied: np.ndarray):
        """Tell the recovery which bias the device was given this cycle (after ramp, clipping,
        or zero when nothing was sent). The next step() subtracts exactly this."""
        self._prev_F_bias = np.array(F_applied, dtype=float).copy()

    def _recover_F_env(self, acceleration: np.ndarray,
                       F_measured: np.ndarray,
                       velocity: np.ndarray) -> np.ndarray:
        """Recover environment (contact) force from sensor readings.

        On the real device, modelacc includes ALL forces:
            M * a = F_meas + F_contact + F_bias + F_damping + ...

        To get F_contact, subtract known forces:
            F_contact = M*a - F_meas - F_bias_prev + B*v
            (F_damping = -B*v, so subtracting it means adding B*v)

        F_meas is used exactly as the device reports it. The device model integrates measforce
        with its offset (verified 2026-09-24: free-air residual 0.00 +- 0.01 N with no zero, in
        8 runs and a hands-off test), so subtracting a start-up zero here would add that zero
        back as a phantom contact force. Sensor offsets belong in the device's own
        CalibrateForceSensor (web interface), where the model sees them too.

        F_bias_prev must be the bias the device model was using when modelacc was read: the one
        the runner applied (note_applied_bias) and that the device had taken in (the connection
        waits 1 ms after a set before reading modelacc; the device needs up to 0.75 ms).

        Without this correction, the estimator sees its own bias force
        output, creating a positive feedback loop that corrupts estimates.

        NOTE: M here MUST equal the actual device virtual mass (self.m_virtual).
        Using a different value does NOT improve estimation — it adds (M_wrong - M_real)*a
        of spurious force, corrupting the estimate. Tested: m_est=20 with M=3 → 50° error
        vs 5.6° with correct mass. "Decoupled mass" is a theoretical dead end.
        To get better estimation, run the device at higher virtual mass.
        """
        if self.use_bv:
            F_damping_correction = self._damping * velocity  # +B*v cancels device damping
        else:
            F_damping_correction = np.zeros(3)  # no compensation (baseline comparison)
        return (self.m_virtual * acceleration - F_measured
                - self._prev_F_bias + F_damping_correction)


# ===========================================================================
# Combo 0: No Control (pure admittance baseline)
# ===========================================================================

class NoController(BaseController):
    """Baseline: no bias force applied. Pure isotropic admittance."""

    def step(self, position, velocity, acceleration, F_measured,
             in_contact, dt):
        out = ControllerOutput()
        out.F_env_estimated = self._recover_F_env(acceleration, F_measured, velocity)
        out.F_bias = np.zeros(3)
        self._prev_F_bias = np.zeros(3)
        return out


# ===========================================================================
# Combo 5: Estimator Only (estimate n_hat, no control forces)
# ===========================================================================

class EstimatorOnlyController(BaseController):
    """Estimates n_hat but does NOT apply any control forces.

    Use this to verify the estimator works in the control loop before
    trusting it to drive forces.
    """

    def __init__(self, m_virtual=3.0, estimator=None, use_bv=True, **kwargs):
        super().__init__(m_virtual, use_bv=use_bv)
        self.estimator = estimator or DoulgeriGuidedGeometricEstimator()
        self.quality_signal = QualitySignal()

    def step(self, position, velocity, acceleration, F_measured,
             in_contact, dt):
        out = ControllerOutput()

        F_env = self._recover_F_env(acceleration, F_measured, velocity)
        out.F_env_estimated = F_env

        # Run estimator
        state = self.estimator.update(F_env, position, velocity, dt)
        out.n_hat = state.n_hat.copy()

        # Compute quality (for monitoring)
        out.quality = self.quality_signal.compute(F_env, velocity, out.n_hat, in_contact)

        # NO bias force — estimator only
        out.F_bias = np.zeros(3)
        self._prev_F_bias = np.zeros(3)
        return out

    def reset(self):
        super().reset()
        self.estimator = DoulgeriGuidedGeometricEstimator()
        self.quality_signal.reset()


# ===========================================================================
# Combo 4: Quality-Gated Controller (NOVEL CONTRIBUTION)
# ===========================================================================

class QualityGatedController(BaseController):
    """Quality-Gated anisotropic force control.

    Novel architecture: estimation confidence (quality signal q) serves as
    the shared control authority trigger. No paper in the 71-paper corpus
    uses estimation confidence this way.

    q ≈ 0: isotropic admittance (human owns everything)
    q ≈ 1: anisotropic (robot regulates normal force + assists tangentially)

    Bias force computation (admittance reformulation of Paper 312):
        error = F_env_normal - F_desired
        F_normal_reg = n_hat * (K_p * error + K_i * integral(error))
        F_extra_damp = -n_hat * (b_normal - b_base) * (n_hat^T * v)
        F_tangent_assist = tangent_damping_reduction * b_base * v_tangent
        F_bias = alpha * (F_normal_reg + F_extra_damp + F_tangent_assist)

    where alpha = q (quality signal = authority)

    Sign convention for admittance devices:
        F_env_normal = F_contact dot n > 0 during contact (surface pushes arm out)
        When F_env_normal > F_desired: too much force, bias pushes arm OUT (+n)
        When F_env_normal < F_desired: too little force, bias pushes arm IN (-n)

    PI gains: K_p=1.0, K_i=1.0 (tuned via simulation sweep).
        K_p>1 amplifies F_env noise → oscillation → contact drops to 30%.
        K_i=1 eliminates steady-state error without windup (clamped at 10N).
    """

    def __init__(self, m_virtual=3.0, estimator=None, use_bv=True,
                 F_desired=10.0,           # target normal force (N)
                 K_p=1.0,                  # proportional gain for normal force regulation
                 K_i=1.0,                  # integral gain (eliminates steady-state error)
                 b_normal=50.0,            # normal damping (Ns/m)
                 b_base=10.0,              # base device damping (Ns/m)
                 k_tangent=0.0,            # tangential spring (N/m) — 0 = pure power-assist
                 tangent_damping_reduction=0.8,  # how much to reduce tangential damping (0-1)
                 max_bias_force=30.0,      # safety limit (N)
                 authority_override=None,  # None=use quality, float=force authority to this value
                 authority_ceiling=None):  # None=no cap, float=cap quality at this value
        super().__init__(m_virtual, use_bv=use_bv)
        self.estimator = estimator or DoulgeriGuidedGeometricEstimator()
        self.quality_signal = QualitySignal()

        self.F_desired = F_desired
        self.K_p = K_p
        self.K_i = K_i
        self.b_normal = b_normal
        self.b_base = b_base
        self.k_tangent = k_tangent
        self.tangent_damping_reduction = tangent_damping_reduction
        self.max_bias_force = max_bias_force
        self.authority_override = authority_override
        self.authority_ceiling = authority_ceiling

        # EMA-filtered F_env_normal to reduce noise-driven bias oscillation
        self._F_env_normal_filtered = 0.0
        self._fenv_ema_rate = 0.1  # 0.1 = moderate smoothing
        # Integral state for force error (clamped to prevent windup)
        self._force_error_integral = 0.0
        self._integral_max = 10.0  # anti-windup clamp (N)

    def step(self, position, velocity, acceleration, F_measured,
             in_contact, dt):
        out = ControllerOutput()

        # Recover environment force (subtracts our previous bias + damping)
        F_env = self._recover_F_env(acceleration, F_measured, velocity)
        out.F_env_estimated = F_env

        # Run estimator
        state = self.estimator.update(F_env, position, velocity, dt)
        out.n_hat = state.n_hat.copy()
        n = out.n_hat

        # Compute quality / authority
        q = self.quality_signal.compute(F_env, velocity, n, in_contact)
        out.quality = q
        if self.authority_override is not None:
            q = self.authority_override  # bypass quality gating (for ablation)
        if self.authority_ceiling is not None:
            q = min(q, self.authority_ceiling)  # cap authority (preserves quality-gating safety)
        out.authority = q  # authority = quality (the novel part)

        if q < 0.01 or not in_contact:
            # Below threshold: pure isotropic, no intervention
            out.F_bias = np.zeros(3)
            self._prev_F_bias = np.zeros(3)
            return out

        # --- Anisotropic control, scaled by authority alpha = q ---

        # Tangent projector: Q = I - n*n^T
        Q = np.eye(3) - np.outer(n, n)

        # 1. Normal force regulation
        # F_env_normal > 0 means surface pushes arm outward (normal contact).
        # Filter to reduce noise from F_env recovery (TCP timing mismatch).
        F_env_normal_raw = np.dot(F_env, n)
        self._F_env_normal_filtered += self._fenv_ema_rate * (
            F_env_normal_raw - self._F_env_normal_filtered)
        F_env_normal = self._F_env_normal_filtered

        # Admittance sign: when F_env_normal > F_desired, push arm OUT to reduce force
        force_error = F_env_normal - self.F_desired

        # PI controller: proportional + integral
        F_p = self.K_p * force_error
        self._force_error_integral += force_error * dt
        self._force_error_integral = np.clip(
            self._force_error_integral, -self._integral_max, self._integral_max)
        F_i = self.K_i * self._force_error_integral

        F_normal_reg = n * (F_p + F_i)
        out.F_normal_reg = F_normal_reg

        # 2. Extra normal damping (makes normal direction stiff)
        v_normal = np.dot(velocity, n)
        F_extra_damp = -n * (self.b_normal - self.b_base) * v_normal

        # 3. Tangential power-assist (reduce tangential damping via negative bias)
        # This effectively makes the tangential direction feel lighter
        v_tangent = Q @ velocity
        F_tangent_assist = self.tangent_damping_reduction * self.b_base * v_tangent
        out.F_tangent_assist = F_tangent_assist

        # Combine and scale by authority
        F_bias = q * (F_normal_reg + F_extra_damp + F_tangent_assist)

        # Safety clamp
        bias_mag = np.linalg.norm(F_bias)
        if bias_mag > self.max_bias_force:
            F_bias *= self.max_bias_force / bias_mag

        out.F_bias = F_bias
        self._prev_F_bias = F_bias.copy()
        return out

    def reset(self):
        super().reset()
        self.estimator = DoulgeriGuidedGeometricEstimator()
        self.quality_signal.reset()
        self._F_env_normal_filtered = 0.0
        self._force_error_integral = 0.0


# ===========================================================================
# Combo 1: Liu-Extended (safest full architecture)
# ===========================================================================

class LiuExtendedController(BaseController):
    """Liu-Extended architecture (Paper 2 extended with DoulgeriGuidedGeo).

    Simpler than Quality-Gated: uses a fixed authority threshold instead of
    continuous quality gating. Safer for first hardware tests.

    When quality > threshold: apply anisotropic control
    When quality <= threshold: isotropic (no intervention)
    """

    def __init__(self, m_virtual=3.0, estimator=None, use_bv=True,
                 F_desired=10.0,
                 K_p=1.0,
                 K_i=1.0,
                 b_normal=50.0,
                 b_base=10.0,
                 quality_threshold=0.5,    # binary switch instead of continuous
                 tangent_damping_reduction=0.8,
                 max_bias_force=30.0):
        super().__init__(m_virtual, use_bv=use_bv)
        self.estimator = estimator or DoulgeriGuidedGeometricEstimator()
        self.quality_signal = QualitySignal()

        self.F_desired = F_desired
        self.K_p = K_p
        self.K_i = K_i
        self.b_normal = b_normal
        self.b_base = b_base
        self.quality_threshold = quality_threshold
        self.tangent_damping_reduction = tangent_damping_reduction
        self.max_bias_force = max_bias_force

        # EMA-filtered F_env_normal (same as QualityGated)
        self._F_env_normal_filtered = 0.0
        self._fenv_ema_rate = 0.1
        self._force_error_integral = 0.0
        self._integral_max = 10.0

    def step(self, position, velocity, acceleration, F_measured,
             in_contact, dt):
        out = ControllerOutput()

        F_env = self._recover_F_env(acceleration, F_measured, velocity)
        out.F_env_estimated = F_env

        state = self.estimator.update(F_env, position, velocity, dt)
        out.n_hat = state.n_hat.copy()
        n = out.n_hat

        q = self.quality_signal.compute(F_env, velocity, n, in_contact)
        out.quality = q

        # Binary authority: on or off
        if q < self.quality_threshold or not in_contact:
            out.authority = 0.0
            out.F_bias = np.zeros(3)
            self._prev_F_bias = np.zeros(3)
            return out

        out.authority = 1.0

        # Same force computation as Quality-Gated but at full authority
        Q = np.eye(3) - np.outer(n, n)

        # Filter F_env_normal to reduce noise
        F_env_normal_raw = np.dot(F_env, n)
        self._F_env_normal_filtered += self._fenv_ema_rate * (
            F_env_normal_raw - self._F_env_normal_filtered)
        F_env_normal = self._F_env_normal_filtered

        # PI force regulation (same as QualityGated)
        force_error = F_env_normal - self.F_desired
        F_p = self.K_p * force_error
        self._force_error_integral += force_error * dt
        self._force_error_integral = np.clip(
            self._force_error_integral, -self._integral_max, self._integral_max)
        F_i = self.K_i * self._force_error_integral

        F_normal_reg = n * (F_p + F_i)
        out.F_normal_reg = F_normal_reg

        v_normal = np.dot(velocity, n)
        F_extra_damp = -n * (self.b_normal - self.b_base) * v_normal

        v_tangent = Q @ velocity
        F_tangent_assist = self.tangent_damping_reduction * self.b_base * v_tangent
        out.F_tangent_assist = F_tangent_assist

        F_bias = F_normal_reg + F_extra_damp + F_tangent_assist

        bias_mag = np.linalg.norm(F_bias)
        if bias_mag > self.max_bias_force:
            F_bias *= self.max_bias_force / bias_mag

        out.F_bias = F_bias
        self._prev_F_bias = F_bias.copy()
        return out

    def reset(self):
        super().reset()
        self.estimator = DoulgeriGuidedGeometricEstimator()
        self.quality_signal.reset()
        self._F_env_normal_filtered = 0.0
        self._force_error_integral = 0.0


# ===========================================================================
# Combo 2: DoulgeriPHRI — Paper 312 + Human Port
# ===========================================================================

class DoulgeriPHRIController(BaseController):
    """Doulgeri-pHRI architecture (Combo 2).

    Takes Paper 312's stability-proven normal force control and adds a
    human port: the human's tangential force component is explicitly
    amplified (power assist). Their normal force is overridden by the robot.

    Key architectural difference from Combo 1/4:
    - Combo 1/4 tangential assist: velocity-based (anti-damping: +B*v_tan)
    - Combo 2 tangential assist: force-based (amplify F_human_tan)
      Robot reads the human's tangential intent and helps carry it through.

    When q ≈ 1 and human pushes 3N sideways:
      With assist_gain=3: robot adds 6N sideways → human only needed 3N for 9N effect.
    When q ≈ 1 and normal contact is light:
      Robot pushes in to maintain F_desired — human doesn't need to press.

    """

    def __init__(self, m_virtual=3.0, estimator=None, use_bv=True,
                 F_desired=10.0,
                 K_p=0.5,               # tuned for real device (1.0=unstable, 0.2=too weak)
                 K_i=0.05,              # kept low — integral still dangerous on real device
                 assist_gain=1.5,       # reduced from 2.0 — less tangential amplification of vibration
                 max_bias_force=15.0):  # reduced from 30.0 — hard cap on runaway
        super().__init__(m_virtual, use_bv=use_bv)
        self.estimator = estimator or DoulgeriGuidedGeometricEstimator()
        self.quality_signal = QualitySignal()

        self.F_desired = F_desired
        self.K_p = K_p
        self.K_i = K_i
        self.assist_gain = assist_gain
        self.max_bias_force = max_bias_force

        self._F_env_normal_filtered = 0.0
        self._fenv_ema_rate = 0.03      # slowed from 0.1 — ~55ms time constant at 590Hz
        self._force_error_integral = 0.0
        self._integral_max = 5.0        # tighter clamp from 10.0

    def step(self, position, velocity, acceleration, F_measured,
             in_contact, dt):
        out = ControllerOutput()

        F_env = self._recover_F_env(acceleration, F_measured, velocity)
        out.F_env_estimated = F_env

        state = self.estimator.update(F_env, position, velocity, dt)
        out.n_hat = state.n_hat.copy()
        n = out.n_hat

        q = self.quality_signal.compute(F_env, velocity, n, in_contact)
        out.quality = q
        out.authority = q

        if q < 0.01 or not in_contact:
            out.F_bias = np.zeros(3)
            self._prev_F_bias = np.zeros(3)
            self._force_error_integral = 0.0   # reset integral on contact loss — prevents windup
            self._F_env_normal_filtered = 0.0  # reset filter — stale value causes transient on re-contact
            return out

        Q = np.eye(3) - np.outer(n, n)  # tangent projector

        # 1. Normal force regulation (robot handles pressing)
        F_env_normal_raw = np.dot(F_env, n)
        self._F_env_normal_filtered += self._fenv_ema_rate * (
            F_env_normal_raw - self._F_env_normal_filtered)
        force_error = self._F_env_normal_filtered - self.F_desired
        F_p = self.K_p * force_error
        self._force_error_integral += force_error * dt
        self._force_error_integral = np.clip(
            self._force_error_integral, -self._integral_max, self._integral_max)
        F_i = self.K_i * self._force_error_integral
        F_normal_reg = n * (F_p + F_i)
        out.F_normal_reg = F_normal_reg

        # 2. Tangential: amplify human's tangential force intent
        # Robot adds (assist_gain - 1) × human_tangential so total = assist_gain × human effort
        F_human_tangential = Q @ F_measured
        F_tangent_assist = (self.assist_gain - 1.0) * F_human_tangential
        out.F_tangent_assist = F_tangent_assist

        F_bias = q * (F_normal_reg + F_tangent_assist)

        bias_mag = np.linalg.norm(F_bias)
        if bias_mag > self.max_bias_force:
            F_bias *= self.max_bias_force / bias_mag

        out.F_bias = F_bias
        self._prev_F_bias = F_bias.copy()
        return out

    def reset(self):
        super().reset()
        self.estimator = DoulgeriGuidedGeometricEstimator()
        self.quality_signal.reset()
        self._F_env_normal_filtered = 0.0
        self._force_error_integral = 0.0


# ===========================================================================
# Combo 6: TangentialAssist — Pure tangential power assist, no normal control
# ===========================================================================

class TangentialAssistController(BaseController):
    """Pure tangential power assist (Combo 6).

    No normal force regulation — robot does NOT try to maintain contact force.
    Only reduces the apparent impedance in the tangent plane.

    Two modes (both active, can enable/disable each):
    - Anti-damping: cancel device's tangential damping (makes sliding free)
    - Force amplification: amplify human's tangential force intent

    Why this matters: current Combos 1/4 include tangential assist but it's
    bundled with normal regulation. This isolates the tangential component
    so we can measure its effect alone. Also useful as a baseline that shows
    "what if we ONLY help tangentially but let the human handle normal force?"

    Decoupled mass supported for better estimation.
    """

    def __init__(self, m_virtual=3.0, estimator=None, use_bv=True,
                 damping_cancel_fraction=1.0,   # 1.0 = fully cancel tangential damping
                 force_amplify_gain=1.0,         # 1.0 = none, 2.0 = double tangential effort
                 max_bias_force=20.0):
        super().__init__(m_virtual, use_bv=use_bv)
        self.estimator = estimator or DoulgeriGuidedGeometricEstimator()
        self.quality_signal = QualitySignal()

        self.damping_cancel_fraction = damping_cancel_fraction
        self.force_amplify_gain = force_amplify_gain
        self.max_bias_force = max_bias_force

    def step(self, position, velocity, acceleration, F_measured,
             in_contact, dt):
        out = ControllerOutput()

        F_env = self._recover_F_env(acceleration, F_measured, velocity)
        out.F_env_estimated = F_env

        state = self.estimator.update(F_env, position, velocity, dt)
        out.n_hat = state.n_hat.copy()
        n = out.n_hat

        q = self.quality_signal.compute(F_env, velocity, n, in_contact)
        out.quality = q
        out.authority = q

        if q < 0.01 or not in_contact:
            out.F_bias = np.zeros(3)
            self._prev_F_bias = np.zeros(3)
            return out

        Q = np.eye(3) - np.outer(n, n)

        # 1. Cancel tangential damping (device applies -B*v_tan, we add +fraction*B*v_tan)
        v_tangent = Q @ velocity
        b_tangential = self._damping  # device damping (isotropic [10,10,10])
        F_damp_cancel = q * self.damping_cancel_fraction * (b_tangential * v_tangent)

        # 2. Amplify tangential human force (if gain > 1)
        F_human_tangential = Q @ F_measured
        F_force_amp = q * (self.force_amplify_gain - 1.0) * F_human_tangential
        out.F_tangent_assist = F_damp_cancel + F_force_amp

        F_bias = F_damp_cancel + F_force_amp

        bias_mag = np.linalg.norm(F_bias)
        if bias_mag > self.max_bias_force:
            F_bias *= self.max_bias_force / bias_mag

        out.F_bias = F_bias
        self._prev_F_bias = F_bias.copy()
        return out

    def reset(self):
        super().reset()
        self.estimator = DoulgeriGuidedGeometricEstimator()
        self.quality_signal.reset()


# ===========================================================================
# Combo 7: ForceFollower — Robot amplifies human's normal pressing force
# ===========================================================================

class ForceFollowerController(BaseController):
    """Force-following controller (Combo 7).

    Different philosophy from Combos 1/4: NO fixed F_desired target.
    Instead, robot amplifies whatever normal force the human applies.

    If human presses 3N into surface and amplification=3:
      Robot adds 6N → total contact force = 9N.
    Human only provides steering/intent. Robot does the work.

    Why this is interesting:
    - Closest to "robot applies sanding pressure, human just guides"
    - No need for F_desired calibration — scales with human intent
    - Very low cognitive load: push lightly, get strong contact
    - Potential issue: if human accidentally presses normally (transitioning),
      robot amplifies that. Quality gating handles this.

    Key insight: this is fundamentally different from force regulation.
    Regulation says "maintain X Newtons regardless of human."
    Following says "amplify what human does, just do it better."
    """

    def __init__(self, m_virtual=3.0, estimator=None, use_bv=True,
                 normal_amplification=3.0,      # robot does (amp-1)x what human does normally
                 tangent_amplification=2.0,      # tangential assist too
                 max_bias_force=30.0):
        super().__init__(m_virtual, use_bv=use_bv)
        self.estimator = estimator or DoulgeriGuidedGeometricEstimator()
        self.quality_signal = QualitySignal()

        self.normal_amplification = normal_amplification
        self.tangent_amplification = tangent_amplification
        self.max_bias_force = max_bias_force

    def step(self, position, velocity, acceleration, F_measured,
             in_contact, dt):
        out = ControllerOutput()

        F_env = self._recover_F_env(acceleration, F_measured, velocity)
        out.F_env_estimated = F_env

        state = self.estimator.update(F_env, position, velocity, dt)
        out.n_hat = state.n_hat.copy()
        n = out.n_hat

        q = self.quality_signal.compute(F_env, velocity, n, in_contact)
        out.quality = q
        out.authority = q

        if q < 0.01 or not in_contact:
            out.F_bias = np.zeros(3)
            self._prev_F_bias = np.zeros(3)
            return out

        Q = np.eye(3) - np.outer(n, n)

        # Decompose human force into normal and tangential components
        F_human_normal_scalar = np.dot(F_measured, n)
        F_human_normal_vec = F_human_normal_scalar * n
        F_human_tangential = Q @ F_measured

        # Robot adds (amp - 1) × human force in each direction
        # Total = amp × human, human only provides 1/amp of the load
        F_normal_follow = q * (self.normal_amplification - 1.0) * F_human_normal_vec
        F_tangent_follow = q * (self.tangent_amplification - 1.0) * F_human_tangential

        out.F_normal_reg = F_normal_follow
        out.F_tangent_assist = F_tangent_follow

        F_bias = F_normal_follow + F_tangent_follow

        bias_mag = np.linalg.norm(F_bias)
        if bias_mag > self.max_bias_force:
            F_bias *= self.max_bias_force / bias_mag

        out.F_bias = F_bias
        self._prev_F_bias = F_bias.copy()
        return out

    def reset(self):
        super().reset()
        self.estimator = DoulgeriGuidedGeometricEstimator()
        self.quality_signal.reset()


# ===========================================================================
# Controller Factory
# ===========================================================================

CONTROLLERS = {
    0: ("NoControl", NoController),
    1: ("LiuExtended", LiuExtendedController),
    2: ("DoulgeriPHRI", DoulgeriPHRIController),
    4: ("QualityGated", QualityGatedController),
    5: ("EstimatorOnly", EstimatorOnlyController),
    6: ("TangentialAssist", TangentialAssistController),
    7: ("ForceFollower", ForceFollowerController),
}


def create_controller(combo_id: int, m_virtual=3.0, **kwargs) -> BaseController:
    """Create a controller by combo ID.

    Args:
        combo_id: 0, 1, 4, or 5
        m_virtual: virtual mass (kg)
        **kwargs: passed to controller constructor

    Returns:
        Controller instance
    """
    if combo_id not in CONTROLLERS:
        raise ValueError(f"Unknown combo ID {combo_id}. Available: {list(CONTROLLERS.keys())}")
    name, cls = CONTROLLERS[combo_id]
    return cls(m_virtual=m_virtual, **kwargs)
