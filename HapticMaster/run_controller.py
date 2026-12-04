"""
Real-device controller for HapticMaster.

Runs the combo control architectures (from sim_controller.py) on the real
HapticMaster over TCP. This is the bridge between the simulator-validated
controllers and the actual hardware.

Architecture:
    1. Read sensors: pos, vel, acc, force (4 TCP commands)
    2. Run controller: sim_controller.py step() method
    3. Write bias force: set <name> force [x,y,z] (1 TCP command)
    4. Record data: CSV with full metadata

The controller code is IDENTICAL to what runs in the simulator. Only the
data source changes (TCP reads vs simulated physics).

Safety features:
    - Starts with Combo 5 (EstimatorOnly) by default — no forces applied
    - Combo 0 also safe (NoControl — no forces)
    - Combos 1/4 apply forces — use only after verifying Combo 5 works
    - Emergency stop: Ctrl+C clears all forces and stops device
    - End-stop proximity alarm (Z < -0.20 or Z > 0.20)
    - Max bias force clamp (30N default, configurable)
    - Force ramp-up on start (avoids sudden jolts)

Usage:
    python run_controller.py --combo 5 --surface flat      # EstimatorOnly (SAFE START)
    python run_controller.py --combo 0 --surface sphere    # NoControl baseline
    python run_controller.py --combo 1 --surface flat      # LiuExtended
    python run_controller.py --combo 4 --surface flat      # QualityGated (novel)
    python run_controller.py --combo 4 --surface sphere --duration 60
    python run_controller.py --combo 4 --F-desired 15      # Custom target force
    python run_controller.py --dry-run --combo 4           # Test without device
"""

import socket
import struct
import time
import sys
import os
import csv
import argparse
import threading
import numpy as np

from sim_controller import (
    create_controller, CONTROLLERS, ControllerOutput, BaseController,
)

HAPTIC_IP = "10.30.203.58"
HAPTIC_PORT = 7654

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "experiments")

# Virtual mass and damping — MUST match device settings
M_VIRTUAL = 3.0
DAMPING = [10.0, 10.0, 10.0]


# ===========================================================================
# TCP Connection (same as record_experiments.py)
# ===========================================================================

class FastHapticConnection:
    """Optimized TCP connection for high-frequency control loop."""

    # The device takes a 'set' into its model up to 0.75 ms after the reply (diag_run4.py test 2,
    # 2026-09-24: 63 % of modelacc reads within 0.5 ms still used the previous bias, 17 % at
    # 0.5-0.75 ms, none of ~3900 at 0.75 ms or later). read_state() waits this long after the
    # last set before reading modelacc, so the F_env recovery subtracts the bias really in effect.
    MIN_SET_TO_ACC_S = 1.0e-3

    def __init__(self, ip=HAPTIC_IP, port=HAPTIC_PORT):
        self.ip = ip
        self.port = port
        self.sock = None
        self._t_last_set = None   # perf_counter time of the last 'set' reply

    def connect(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(5.0)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            self.sock.connect((self.ip, self.port))
            return True
        except Exception as e:
            print(f"  Connection failed: {e}")
            self.sock = None
            return False

    def _recv_exact(self, n):
        data = b''
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                return None
            data += chunk
        return data

    def send(self, command):
        result = self._transport(command)
        if command.startswith("set "):
            self._t_last_set = time.perf_counter()
        return result

    def _transport(self, command):
        if not self.sock:
            return None
        try:
            cmd_bytes = command.encode('ascii')
            header = struct.pack('>I', len(cmd_bytes))
            self.sock.sendall(header + b'\x00\x00\x00\x00' + cmd_bytes)
            resp_hdr = self._recv_exact(4)
            if not resp_hdr:
                return None
            result_len = struct.unpack('>I', resp_hdr)[0]
            prefix = self._recv_exact(4)
            if not prefix:
                return None
            if 0 < result_len < 100000:
                body = self._recv_exact(result_len)
                if not body:
                    return None
                result = body.decode('ascii', errors='replace')
                if result.startswith('"') and result.endswith('"'):
                    result = result[1:-1]
                return result
            return ""
        except socket.timeout:
            return None
        except Exception:
            return None

    def _wait_after_set(self):
        """Busy-wait until MIN_SET_TO_ACC_S after the last set reply; return that gap in ms."""
        if self._t_last_set is None:
            return float("nan")
        # Loop on the gap itself: with a large perf_counter value, t_last + 1 ms rounds, and a loop on the
        # absolute time could stop at 0.99999999 ms (seen on the lab laptop, 2026-10-20).
        while time.perf_counter() - self._t_last_set < self.MIN_SET_TO_ACC_S:
            pass
        return (time.perf_counter() - self._t_last_set) * 1000.0

    def read_state(self):
        """Read pos, vel, acc, force (4 sequential TCP commands)."""
        pos = self.send("get modelpos")
        vel = self.send("get modelvel")
        gap_ms = self._wait_after_set()  # modelacc must reflect the last bias (see MIN_SET_TO_ACC_S)
        acc = self.send("get modelacc")
        force = self.send("get measforce")
        pot = self.send("get pot1dir")   # sync input (Pico PRBS via 4N35), added 2026-09-16
        if pos is None or force is None:
            return None
        try:
            pot1 = float(pot)
        except (TypeError, ValueError):
            pot1 = float("nan")
        return {
            "pos": parse_vec3(pos),
            "vel": parse_vec3(vel) if vel else [0.0, 0.0, 0.0],
            "acc": parse_vec3(acc) if acc else [0.0, 0.0, 0.0],
            "force": parse_vec3(force),
            "pot1": pot1,
            "set_to_acc_ms": gap_ms,
        }

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


class DryRunConnection:
    """Fake connection for testing without device."""

    def __init__(self):
        self._pos = [0.0, 0.0, 0.0]
        self._t = 0.0

    def connect(self):
        print("  [DRY RUN] Simulating device connection")
        return True

    def send(self, command):
        # Simulate basic responses
        if command == "get state":
            return "3"
        if command.startswith("get model"):
            return "[0.0,0.0,0.0]"
        if command.startswith("get meas"):
            return "[0.0,0.0,0.0]"
        return ""

    def read_state(self):
        self._t += 0.001
        # Simulate gentle sinusoidal motion with light contact force
        z_offset = 0.01 * np.sin(2 * np.pi * 0.5 * self._t)
        return {
            "pos": [0.05 * np.sin(self._t), 0.0, z_offset],
            "vel": [0.05 * np.cos(self._t), 0.0, 0.01 * np.cos(self._t)],
            "acc": [0.0, 0.0, 0.0],
            "force": [0.0, 0.0, -2.0],  # light push
            "pot1": 0.015,
            "set_to_acc_ms": float("nan"),
        }

    def close(self):
        print("  [DRY RUN] Connection closed")


# ===========================================================================
# Helpers
# ===========================================================================

def parse_vec3(s):
    if not s:
        return [0.0, 0.0, 0.0]
    try:
        parts = s.strip().strip('[]').split(',')
        return [float(p.strip()) for p in parts]
    except (ValueError, IndexError):
        return [0.0, 0.0, 0.0]


def fmt(v):
    return f"[{v[0]:.6f},{v[1]:.6f},{v[2]:.6f}]"


def beep(n=1):
    for _ in range(n):
        try:
            import winsound
            winsound.Beep(1000, 200)
        except Exception:
            print('\a', end='', flush=True)
        if n > 1:
            time.sleep(0.15)


# ===========================================================================
# Live Matplotlib Display (runs in main thread, control loop in worker)
# ===========================================================================

class LiveDisplay:
    """Matplotlib live display showing arm position relative to surface.

    Runs in the main thread. The control loop runs in a worker thread and
    updates a shared state dict atomically (GIL-safe reference swap).
    """

    def __init__(self, surface_name, surface_meta, arm_start):
        self.surface_name = surface_name
        self.surface_meta = surface_meta
        self.arm_start = np.array(arm_start)
        self._state = None  # shared with worker thread (atomic swap)
        self._running = True

    def update_state(self, pos, vel, force, n_hat, quality, authority,
                     bias_force, elapsed, hz, in_contact):
        """Called from worker thread — atomic reference swap."""
        self._state = {
            "pos": pos.copy(), "vel": vel.copy(), "force": force.copy(),
            "n_hat": n_hat.copy(), "quality": quality, "authority": authority,
            "bias": bias_force.copy(), "elapsed": elapsed, "hz": hz,
            "in_contact": in_contact,
        }

    def stop(self):
        self._running = False

    def run(self):
        """Run the matplotlib animation loop (blocking, call from main thread)."""
        import matplotlib
        matplotlib.use('TkAgg')
        import matplotlib.pyplot as plt
        from matplotlib.patches import Rectangle, Circle

        fig, (ax_top, ax_side) = plt.subplots(1, 2, figsize=(12, 6))
        fig.canvas.manager.set_window_title('HapticMaster Live Controller')
        plt.subplots_adjust(left=0.08, right=0.95, bottom=0.08, top=0.92)

        # Parse surface geometry
        surf_pos = [0, 0, 0]
        if 'surface_pos' in self.surface_meta:
            try:
                surf_pos = [float(x) for x in
                            self.surface_meta['surface_pos'].strip('[]').split(',')]
            except Exception:
                pass

        def draw_frame():
            s = self._state
            if s is None:
                return

            ax_top.clear()
            ax_side.clear()

            pos = s["pos"]
            force = s["force"]
            n_hat = s["n_hat"]

            # --- TOP-DOWN VIEW (X-Y plane) ---
            ax_top.set_title(f'Top View (X-Y)  t={s["elapsed"]:.0f}s  {s["hz"]:.0f}Hz')
            ax_top.set_xlim(-0.22, 0.22)
            ax_top.set_ylim(-0.22, 0.22)
            ax_top.set_aspect('equal')
            ax_top.set_xlabel('X (m)')
            ax_top.set_ylabel('Y (m)')
            ax_top.grid(True, alpha=0.3)

            # Draw surface boundary (top-down)
            if self.surface_name == "flat":
                rect = Rectangle((surf_pos[0] - 0.15, surf_pos[1] - 0.15),
                                 0.30, 0.30, fill=True, alpha=0.2,
                                 color='cyan', ec='blue', lw=2)
                ax_top.add_patch(rect)
                ax_top.text(surf_pos[0], surf_pos[1] - 0.16, 'FLAT SURFACE',
                           ha='center', fontsize=8, color='blue')
            elif self.surface_name == "sphere":
                radius = float(self.surface_meta.get('surface_radius', '0.08'))
                circ = Circle((surf_pos[0], surf_pos[1]), radius, fill=True,
                             alpha=0.2, color='orange', ec='red', lw=2)
                ax_top.add_patch(circ)
                ax_top.text(surf_pos[0], surf_pos[1] - radius - 0.02, 'SPHERE',
                           ha='center', fontsize=8, color='red')

            # Draw arm position
            color = 'red' if s["in_contact"] else 'green'
            ax_top.plot(pos[0], pos[1], 'o', color=color, ms=10, zorder=5)

            # Force arrow (top-down projection)
            f_scale = 0.005
            ax_top.arrow(pos[0], pos[1], force[0]*f_scale, force[1]*f_scale,
                        head_width=0.005, head_length=0.003, fc='red', ec='red',
                        alpha=0.7, zorder=4)

            # Status text
            f_mag = np.linalg.norm(force)
            contact_str = 'CONTACT' if s["in_contact"] else 'free'
            ax_top.text(0.02, 0.98,
                       f'|F|={f_mag:.1f}N  q={s["quality"]:.2f}  a={s["authority"]:.2f}\n'
                       f'{contact_str}  |bias|={np.linalg.norm(s["bias"]):.1f}N',
                       transform=ax_top.transAxes, va='top', fontsize=9,
                       fontfamily='monospace',
                       bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))

            # --- SIDE VIEW (X-Z plane) ---
            ax_side.set_title('Side View (X-Z)')
            ax_side.set_xlim(-0.22, 0.22)
            ax_side.set_ylim(-0.20, 0.15)
            ax_side.set_aspect('equal')
            ax_side.set_xlabel('X (m)')
            ax_side.set_ylabel('Z (m)')
            ax_side.grid(True, alpha=0.3)

            # Draw surface (side view)
            if self.surface_name == "flat":
                ax_side.plot([-0.15 + surf_pos[0], 0.15 + surf_pos[0]],
                            [surf_pos[2], surf_pos[2]], 'b-', lw=3)
                ax_side.fill_between(
                    [-0.15 + surf_pos[0], 0.15 + surf_pos[0]],
                    [surf_pos[2] - 0.02, surf_pos[2] - 0.02],
                    [surf_pos[2], surf_pos[2]], color='cyan', alpha=0.3)
                ax_side.text(surf_pos[0], surf_pos[2] - 0.025,
                            f'Z={surf_pos[2]:.3f}', ha='center', fontsize=8, color='blue')
            elif self.surface_name == "sphere":
                radius = float(self.surface_meta.get('surface_radius', '0.08'))
                theta = np.linspace(0, 2*np.pi, 50)
                cx = surf_pos[0] + radius * np.cos(theta)
                cz = surf_pos[2] + radius * np.sin(theta)
                ax_side.plot(cx, cz, 'r-', lw=2)
                ax_side.fill(cx, cz, color='orange', alpha=0.2)

            # Draw arm position
            ax_side.plot(pos[0], pos[2], 'o', color=color, ms=10, zorder=5)

            # Force arrow (side view)
            ax_side.arrow(pos[0], pos[2], force[0]*f_scale, force[2]*f_scale,
                        head_width=0.005, head_length=0.003, fc='red', ec='red',
                        alpha=0.7, zorder=4)

            # Normal estimate arrow
            n_scale = 0.04
            if s["quality"] > 0.1:
                ax_side.arrow(pos[0], pos[2], n_hat[0]*n_scale, n_hat[2]*n_scale,
                            head_width=0.004, head_length=0.003, fc='green', ec='green',
                            alpha=s["quality"], zorder=4)

            fig.canvas.draw_idle()
            fig.canvas.flush_events()

        plt.ion()  # interactive mode
        plt.show(block=False)

        while self._running:
            try:
                draw_frame()
                plt.pause(0.05)  # ~20 FPS
            except Exception:
                break

        plt.close(fig)


def check_workspace(pos):
    """Return warning strings if near workspace boundaries.

    Measured workspace (2026-03-09, 8260 pts):
      X: [-0.25, +0.21], Y: [-0.36, +0.29], Z: [-0.225, +0.225]
    Warns with 3cm margin from measured limits.
    """
    warnings = []
    x, y, z = pos[0], pos[1], pos[2]
    if z < -0.195:
        warnings.append(f"Z={z:.3f} near BOTTOM end-stop (-0.225)")
    if z > 0.195:
        warnings.append(f"Z={z:.3f} near TOP end-stop (+0.225)")
    if x < -0.22:
        warnings.append(f"X={x:.3f} near LEFT boundary (-0.25)")
    if x > 0.18:
        warnings.append(f"X={x:.3f} near RIGHT boundary (+0.21)")
    if y < -0.33:
        warnings.append(f"Y={y:.3f} near FORWARD boundary (-0.36)")
    if y > 0.26:
        warnings.append(f"Y={y:.3f} near BACK boundary (+0.29)")
    return warnings


# ===========================================================================
# Surface Setup
# ===========================================================================

def setup_surface(conn, surface_name, arm_pos):
    """Create a haptic surface object. Returns metadata dict.

    Surfaces are placed at the WORKSPACE CENTER (0, 0, Z) rather than
    at the arm position, because the HapticMaster workspace is a
    cylindrical sector (shield shape) — placing surfaces at the arm
    position puts half of them in unreachable space.

    Surface Z is clamped to stay within reachable workspace with margin:
      flat:   floor_z >= -0.18 (3cm above Z end-stop at -0.225, with block half-height)
      sphere: sphere_z <= +0.14 (so top of r=0.08 sphere is within reach)
    """
    WS_Z_MIN = -0.225
    WS_Z_MAX = 0.225

    if surface_name == "flat":
        floor_z = arm_pos[2] - 0.08
        # Clamp: floor center must be above WS_Z_MIN + margin (block half-height + 2cm clearance)
        floor_z_min = WS_Z_MIN + 0.04  # = -0.185
        if floor_z < floor_z_min:
            print(f"  !! Floor Z={floor_z:.3f} below reachable limit, clamping to {floor_z_min:.3f}")
            floor_z = floor_z_min
        floor_pos = [0.0, 0.0, floor_z]
        conn.send("create block floor")
        conn.send(f"set floor pos {fmt(floor_pos)}")
        conn.send("set floor size [0.20,0.20,0.02]")
        conn.send("set floor stiffness 20000")
        conn.send("set floor dampfactor 0.6")
        conn.send("set floor enable")
        return {
            "surface": "flat",
            "surface_pos": fmt(floor_pos),
            "surface_normal": "[0,0,1]",
            "stiffness": "20000",
        }

    elif surface_name == "sphere":
        sphere_pos = [0.0, 0.0, arm_pos[2] + 0.05]
        # Clamp: sphere top must be below WS_Z_MAX - margin
        sphere_z_max = WS_Z_MAX - 0.08 - 0.02  # radius + clearance = 0.125
        if sphere_pos[2] > sphere_z_max:
            print(f"  !! Sphere Z={sphere_pos[2]:.3f} above reachable limit, clamping to {sphere_z_max:.3f}")
            sphere_pos[2] = sphere_z_max
        conn.send("create sphere curved")
        conn.send(f"set curved pos {fmt(sphere_pos)}")
        conn.send("set curved radius 0.08")
        conn.send("set curved stiffness 12000")
        conn.send("set curved dampfactor 0.4")
        conn.send("set curved enable")
        return {
            "surface": "sphere",
            "surface_pos": fmt(sphere_pos),
            "surface_radius": "0.08",
            "stiffness": "12000",
        }

    elif surface_name == "cylinder":
        cyl_pos = [0.0, 0.0, arm_pos[2]]
        # Clamp within Z workspace
        cyl_z_min = WS_Z_MIN + 0.06
        cyl_z_max = WS_Z_MAX - 0.06
        cyl_pos[2] = max(cyl_z_min, min(cyl_z_max, cyl_pos[2]))
        cyl_radius = 0.06
        cyl_length = 0.20
        conn.send("create cylinder curved")
        conn.send(f"set curved pos {fmt(cyl_pos)}")
        conn.send(f"set curved radius {cyl_radius}")
        conn.send(f"set curved length {cyl_length}")
        conn.send("set curved stiffness 15000")
        conn.send("set curved dampfactor 0.5")
        conn.send("set curved enable")
        return {
            "surface": "cylinder",
            "surface_pos": fmt(cyl_pos),
            "cyl_radius": str(cyl_radius),
            "cyl_length": str(cyl_length),
            "stiffness": "15000",
        }

    elif surface_name == "torus":
        torus_pos = [0.0, 0.0, arm_pos[2]]
        # Clamp: torus must fit within Z workspace
        torus_z_min = WS_Z_MIN + 0.04
        torus_z_max = WS_Z_MAX - 0.04
        torus_pos[2] = max(torus_z_min, min(torus_z_max, torus_pos[2]))
        ring_radius = 0.10   # major radius (center of tube to center of torus)
        tube_radius = 0.03   # tube cross-section
        conn.send("create torus curved")
        conn.send(f"set curved pos {fmt(torus_pos)}")
        conn.send(f"set curved ringradius {ring_radius}")
        conn.send(f"set curved tuberadius {tube_radius}")
        conn.send("set curved stiffness 15000")
        conn.send("set curved dampfactor 0.5")
        conn.send("set curved enable")
        return {
            "surface": "torus",
            "surface_pos": fmt(torus_pos),
            "ring_radius": str(ring_radius),
            "tube_radius": str(tube_radius),
            "stiffness": "15000",
        }

    elif surface_name == "none":
        return {"surface": "none"}

    else:
        raise ValueError(f"Unknown surface: {surface_name}")


# ===========================================================================
# Control Loop
# ===========================================================================

def run_control_loop(conn, controller, surface_meta, duration, output_path,
                     ramp_seconds=2.0, display=None):
    """Main real-time control loop.

    Args:
        conn: TCP connection to HapticMaster
        controller: BaseController instance (from sim_controller.py)
        surface_meta: dict of surface metadata
        duration: trial duration in seconds
        output_path: CSV file path for recording
        ramp_seconds: seconds to ramp authority from 0 to 1 (safety)
        display: LiveDisplay instance (or None for no visualization)
    """
    # Create biasforce object (will be updated every cycle)
    has_biasforce = False
    applies_force = not isinstance(controller,
        type(create_controller(0)) if True else None)

    # Check if this controller actually outputs force
    combo_name = type(controller).__name__
    applies_force = combo_name in ("LiuExtendedController", "QualityGatedController")

    if applies_force:
        r = conn.send("create biasforce ctrlforce")
        if r is None or "Error" in str(r or ""):
            print("  ERROR: Failed to create biasforce object!")
            print("  Falling back to estimation-only mode (no forces)")
            applies_force = False
        else:
            conn.send("set ctrlforce force [0,0,0]")
            conn.send("set ctrlforce enable")
            has_biasforce = True
            print(f"  Biasforce object created (ramping over {ramp_seconds}s)")

    # Recording storage
    samples = []
    columns = [
        "time_s",
        "pos_x", "pos_y", "pos_z",
        "vel_x", "vel_y", "vel_z",
        "acc_x", "acc_y", "acc_z",
        "force_x", "force_y", "force_z",
        "est_nx", "est_ny", "est_nz",
        "quality", "authority",
        "bias_fx", "bias_fy", "bias_fz",
        "F_env_x", "F_env_y", "F_env_z",
        "in_contact",
        "pot1",
        "set_to_acc_ms",
    ]

    print(f"\n  {'='*50}")
    print(f"  CONTROL LOOP STARTING")
    print(f"  Controller: {combo_name}")
    print(f"  Duration: {duration}s")
    print(f"  Applies force: {applies_force}")
    print(f"  {'='*50}")
    print(f"  Press Ctrl+C to stop early (safe shutdown)\n")

    t_start = time.time()
    t_prev = t_start
    count = 0
    alarm_last = 0.0
    prev_bias = np.zeros(3)
    ramp_factor = 0.0  # ramps 0→1 over ramp_seconds

    try:
        while True:
            t_now = time.time()
            elapsed = t_now - t_start
            if elapsed >= duration:
                break

            dt = t_now - t_prev
            t_prev = t_now
            if dt <= 0:
                dt = 0.001  # avoid div-by-zero on first iteration

            # --- 1. READ SENSORS ---
            state = conn.read_state()
            if state is None:
                continue

            pos = np.array(state["pos"])
            vel = np.array(state["vel"])
            acc = np.array(state["acc"])
            F_measured = np.array(state["force"])

            # Simple contact detection: Z below surface + force magnitude
            # (Controller handles this internally via quality signal,
            #  but we need a rough flag for logging)
            in_contact = np.linalg.norm(F_measured) > 1.0

            # --- 2. RUN CONTROLLER ---
            out = controller.step(pos, vel, acc, F_measured, in_contact, dt)

            # --- 3. APPLY BIAS FORCE (with safety ramp) ---
            if applies_force and has_biasforce:
                # Ramp authority over first N seconds to avoid jolts
                if elapsed < ramp_seconds:
                    ramp_factor = elapsed / ramp_seconds
                else:
                    ramp_factor = 1.0

                F_cmd = out.F_bias * ramp_factor

                # Send force command to device
                conn.send(f"set ctrlforce force [{F_cmd[0]:.4f},{F_cmd[1]:.4f},{F_cmd[2]:.4f}]")
                prev_bias = F_cmd.copy()
            else:
                F_cmd = np.zeros(3)
            # The recovery must subtract what the device got (ramped, or nothing), not out.F_bias
            controller.note_applied_bias(F_cmd)

            # --- 4. RECORD ---
            samples.append({
                "time_s": round(elapsed, 5),
                "pos_x": pos[0], "pos_y": pos[1], "pos_z": pos[2],
                "vel_x": vel[0], "vel_y": vel[1], "vel_z": vel[2],
                "acc_x": acc[0], "acc_y": acc[1], "acc_z": acc[2],
                "force_x": F_measured[0], "force_y": F_measured[1], "force_z": F_measured[2],
                "est_nx": out.n_hat[0], "est_ny": out.n_hat[1], "est_nz": out.n_hat[2],
                "quality": round(out.quality, 4),
                "authority": round(out.authority, 4),
                "bias_fx": round(F_cmd[0], 4), "bias_fy": round(F_cmd[1], 4), "bias_fz": round(F_cmd[2], 4),
                "F_env_x": round(out.F_env_estimated[0], 4),
                "F_env_y": round(out.F_env_estimated[1], 4),
                "F_env_z": round(out.F_env_estimated[2], 4),
                "in_contact": 1 if in_contact else 0,
                "pot1": state.get("pot1", float("nan")),
                "set_to_acc_ms": round(state.get("set_to_acc_ms", float("nan")), 3),
            })
            count += 1

            # --- 5. UPDATE LIVE DISPLAY ---
            if display is not None:
                display.update_state(
                    pos, vel, F_measured, out.n_hat,
                    out.quality, out.authority, F_cmd,
                    elapsed, count / (elapsed + 0.001), in_contact,
                )

            # --- 6. SAFETY CHECKS ---
            z = pos[2]
            if (z < -0.20 or z > 0.20) and (t_now - alarm_last > 0.5):
                alarm_last = t_now
                print(f"    !! END-STOP ALARM: Z={z:.3f} — move away!")
                beep(2)

            # --- 7. PROGRESS DISPLAY ---
            if count > 0 and count % 500 == 0:
                f_mag = np.linalg.norm(F_measured)
                v_mag = np.linalg.norm(vel)
                bias_mag = np.linalg.norm(F_cmd)
                pct = min(elapsed / duration, 1.0)
                bar = '#' * int(20 * pct) + '-' * (20 - int(20 * pct))
                est_err_str = f"{out.estimation_error_deg:.1f}°" if out.estimation_error_deg > 0 else "n/a"
                print(f"    [{bar}] {elapsed:.0f}s  "
                      f"|F|={f_mag:.1f}N  |v|={v_mag:.3f}  "
                      f"q={out.quality:.2f}  a={out.authority:.2f}  "
                      f"|bias|={bias_mag:.1f}N  est={est_err_str}  "
                      f"({count/(elapsed+0.001):.0f}Hz)")

    except KeyboardInterrupt:
        print("\n\n  Ctrl+C — stopping control loop...")

    finally:
        # Stop display
        if display is not None:
            display.stop()
        # CRITICAL: Always clear forces on exit
        if has_biasforce:
            conn.send("set ctrlforce force [0,0,0]")
            conn.send("set ctrlforce disable")
            conn.send("remove ctrlforce")
            print("  Biasforce cleared and removed")

    actual_hz = count / elapsed if elapsed > 0 else 0
    print(f"\n  Control loop ended: {count} cycles in {elapsed:.1f}s ({actual_hz:.0f} Hz)")

    # Save CSV
    if samples and output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        metadata = {
            "experiment": "controller_test",
            "controller": combo_name,
            "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "t_start_pc": f"{t_start:.6f}",   # time.time() at loop start; time_s = time.time() - t_start
            "duration_s": f"{elapsed:.1f}",
            "actual_hz": f"{actual_hz:.0f}",
            "m_virtual": str(M_VIRTUAL),
            "damping": str(DAMPING),
            "applies_force": str(applies_force),
        }
        metadata.update(surface_meta)

        # Add controller-specific params
        if hasattr(controller, 'F_desired'):
            metadata["F_desired"] = str(controller.F_desired)
        if hasattr(controller, 'K_p'):
            metadata["K_p"] = str(controller.K_p)
            metadata["K_i"] = str(controller.K_i)
        if hasattr(controller, 'b_normal'):
            metadata["b_normal"] = str(controller.b_normal)
        if hasattr(controller, 'estimator'):
            metadata["estimator"] = type(controller.estimator).__name__

        with open(output_path, 'w', newline='') as f:
            for key, val in metadata.items():
                f.write(f"# {key}: {val}\n")
            f.write(f"# samples: {len(samples)}\n")

            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(samples)

        size_kb = os.path.getsize(output_path) / 1024
        print(f"  Saved: {output_path} ({len(samples)} samples, {size_kb:.0f} KB)")

    return samples


# ===========================================================================
# Main
# ===========================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Run combo controllers on the real HapticMaster",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_controller.py --combo 5 --surface flat      # EstimatorOnly (SAFE START)
  python run_controller.py --combo 4 --surface sphere    # QualityGated (novel)
  python run_controller.py --combo 4 --F-desired 15      # Custom target force
  python run_controller.py --dry-run --combo 4           # Test without device

Combo IDs:
  0  NoControl       — pure admittance, no bias force (safe)
  1  LiuExtended     — binary authority threshold (Paper 2)
  4  QualityGated    — continuous quality gating (novel)
  5  EstimatorOnly   — estimates normal, no forces (safe)

Recommended order:
  1. Combo 5 on flat  — verify estimator works on real device
  2. Combo 5 on sphere — verify estimator on curvature
  3. Combo 1 on flat  — first force-applying test (safest)
  4. Combo 4 on flat  — novel contribution
  5. Combo 4 on sphere — full test
""",
    )
    parser.add_argument("--combo", type=int, default=5,
                        choices=list(CONTROLLERS.keys()),
                        help="Controller combo ID (default: 5 = EstimatorOnly)")
    parser.add_argument("--surface", default="flat",
                        choices=["flat", "sphere", "none"],
                        help="Surface type (default: flat)")
    parser.add_argument("--duration", type=float, default=60.0,
                        help="Trial duration in seconds (default: 60)")
    parser.add_argument("--F-desired", type=float, default=10.0,
                        help="Target normal force in N (default: 10)")
    parser.add_argument("--ramp", type=float, default=2.0,
                        help="Force ramp-up time in seconds (default: 2)")
    parser.add_argument("--output-dir", default=None,
                        help=f"Output directory (default: {OUTPUT_DIR})")
    parser.add_argument("--dry-run", action="store_true",
                        help="Test without real device (simulated data)")
    parser.add_argument("--no-record", action="store_true",
                        help="Don't save CSV recording")
    parser.add_argument("--viz", action="store_true",
                        help="Show live matplotlib display (surface + arm position)")
    parser.add_argument("--no-viz", action="store_true",
                        help="Disable live display (terminal only)")
    args = parser.parse_args()

    combo_name = CONTROLLERS[args.combo][0]
    print("=" * 60)
    print("  HapticMaster Real-Time Controller")
    print(f"  Combo {args.combo}: {combo_name}")
    print(f"  Surface: {args.surface}")
    print(f"  Duration: {args.duration}s")
    if args.combo in (1, 4):
        print(f"  F_desired: {args.F_desired} N")
    print("=" * 60)

    # Safety confirmation for force-applying controllers
    if args.combo in (1, 4) and not args.dry_run:
        print(f"\n  !! WARNING: Combo {args.combo} ({combo_name}) APPLIES FORCES !!")
        print("  The arm will push with up to 30N bias force.")
        print("  Make sure:")
        print("    1. Arm is away from end-stops (especially Z)")
        print("    2. You have a firm grip on the handle")
        print("    3. Emergency stop button is within reach")
        confirm = input("\n  Type 'yes' to proceed: ").strip().lower()
        if confirm != "yes":
            print("  Cancelled.")
            return

    # Connect
    if args.dry_run:
        conn = DryRunConnection()
    else:
        conn = FastHapticConnection()

    if not conn.connect():
        print("  Connection failed!")
        sys.exit(1)

    # Check device state
    state = conn.send("get state")
    if state is None and not args.dry_run:
        print("  No response — safety relay not active?")
        conn.close()
        sys.exit(1)
    print(f"  Device state: {state}")

    # Ensure FORCE state
    if not args.dry_run:
        if state and "stop" in str(state).lower():
            conn.send("set state force")
            print("  Switched to FORCE state")
            time.sleep(0.3)

    try:
        # Set virtual mass and damping
        if not args.dry_run:
            conn.send(f"set inertia {M_VIRTUAL}")
            conn.send("create damper sysdamper")
            conn.send(f"set sysdamper dampcoef [{DAMPING[0]},{DAMPING[1]},{DAMPING[2]}]")
            conn.send("set sysdamper enable")
            print(f"  Mass: {M_VIRTUAL} kg, Damping: {DAMPING} Ns/m")

        # Get arm position and set up surface
        if not args.dry_run:
            arm_pos = parse_vec3(conn.send("get modelpos"))
        else:
            arm_pos = [0.0, 0.0, 0.0]

        warnings = check_workspace(arm_pos)
        if warnings:
            print("  !! Workspace warnings:")
            for w in warnings:
                print(f"     {w}")
            if not args.dry_run:
                print("  >> Move arm toward center before continuing!")
                input("  Press ENTER when ready... ")

        print(f"  Arm position: {fmt(arm_pos)}")

        surface_meta = setup_surface(conn, args.surface, arm_pos)
        print(f"  Surface '{args.surface}' created")

        # Create controller
        controller_kwargs = {"F_desired": args.F_desired}
        controller = create_controller(args.combo, m_virtual=M_VIRTUAL,
                                        **controller_kwargs)
        print(f"  Controller created: {type(controller).__name__}")
        if hasattr(controller, 'estimator'):
            print(f"  Estimator: {type(controller.estimator).__name__}")

        # Output path
        if args.no_record:
            output_path = None
        else:
            out_dir = args.output_dir or OUTPUT_DIR
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            session_dir = os.path.join(out_dir, f"controller_{timestamp}")
            fname = f"combo{args.combo}_{combo_name}_{args.surface}.csv"
            output_path = os.path.join(session_dir, fname)

        # Create live display if requested (default: on, unless --no-viz)
        use_viz = args.viz or (not args.no_viz and args.surface != "none")
        display = None
        if use_viz:
            try:
                display = LiveDisplay(args.surface, surface_meta, arm_pos)
                print("  Live display: ON (matplotlib)")
            except Exception as e:
                print(f"  Live display failed: {e} (continuing without)")
                display = None

        # GO
        beep(2)
        if not args.dry_run:
            print("\n  >>> Starting in 3 seconds — hold the arm! <<<")
            for i in range(3, 0, -1):
                print(f"      {i}...")
                time.sleep(1)
        else:
            print("\n  [DRY RUN] Starting immediately")

        if display is not None:
            # Run control loop in worker thread, display in main thread
            # (matplotlib requires main thread on most platforms)
            worker = threading.Thread(
                target=run_control_loop,
                args=(conn, controller, surface_meta, args.duration,
                      output_path),
                kwargs={"ramp_seconds": args.ramp, "display": display},
                daemon=True,
            )
            worker.start()
            display.run()  # blocks main thread until control loop finishes
            worker.join(timeout=5)
        else:
            run_control_loop(conn, controller, surface_meta, args.duration,
                             output_path, ramp_seconds=args.ramp)

    finally:
        # Safe shutdown
        print("\n  --- Safe Shutdown ---")
        if not args.dry_run:
            conn.send("remove all")
            conn.send("set state stop")
        conn.close()
        print("  Device stopped. Safe to leave.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n  Interrupted!")
