"""Map the HapticMaster in YOUR frame, in a live window: which way your right, forward and up point in
device coordinates, where your chest-height working spot is, and what stops each reach (2026-10-16).

Passive: inertia 3 kg, damper 10 Ns/m, no other effects and no controller. The robot never pushes,
except at its own end stops (5000 N/m springs at the joint limits).

Device geometry (results/workspace_map.json, 2026-03-09, 8260 points, fits to 0.1 mm; the device's
workspace_r readback [-0.209, 0.5, 0.209] gives the 0.5 m):
    x = (0.5 + R) cos(phi) - 0.5,   y = (0.5 + R) sin(phi),   z = z
    R   [-0.209, +0.209] m    arm in and out
    phi [-0.537, +0.420] rad  arm swing about a vertical pivot 0.5 m behind the workspace centre
    z   [-0.225, +0.225] m    lift

The window shows the workspace from above with the robot at the top, the handle as a live dot, a
height gauge, the list of steps and one big status line. ENTER (or the NEXT button) moves on, R (or
REDO) redoes the last step, Esc stops early and saves. Each step: three beeps, recording, two beeps.
    sensor   2 s   hands off: the sensor offset (R checks again, e.g. after re-zeroing)
    home     4 s   hold the handle where you would start work: in front of your chest, elbows relaxed
    right    8 s   straight to YOUR right as far as it goes, then back to the start
    left, away, toward (stop before it touches you), up, down: 8 s each, the same way
    edge    40 s   at chest height, along the edge of everything the handle can reach, all the way round
    comfort 25 s   at chest height, the area you could work in for 10 minutes without strain
Redone takes stay in the CSV (column take); the summary uses the last take of each step.

Output: experiments/workspace_orientation_<date>_<time>/ with orientation_map.csv (every sample),
summary.json (your frame, the reaches and what stopped them, the edge and comfort extents) and
orientation_map.png (the window at the end).

Usage:  python map_orientation.py [--dry-run]
    --dry-run  no device: a simulated person facing the arm tip does every step, short and automatic
"""
import argparse
import csv
import json
import math
import os
import queue
import sys
import tempfile
import threading
import time
from collections import deque

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

AXIS_TO_CENTER = 0.5                    # m, pivot to workspace centre
LIMITS = {"R": (-0.209, 0.209), "phi": (-0.537, 0.420), "z": (-0.225, 0.225)}
M, B = 3.0, 10.0

STEPS = [
    ("home", 4.0, "Hold the handle where you would start working: in front of your chest, elbows relaxed. Keep still."),
    ("right", 8.0, "Move straight to YOUR RIGHT as far as it goes, then back to the start."),
    ("left", 8.0, "Move straight to your LEFT as far as it goes, then back to the start."),
    ("away", 8.0, "Move straight AWAY from you as far as it goes, then back to the start."),
    ("toward", 8.0, "Move straight TOWARD you (stop before it touches you), then back to the start."),
    ("up", 8.0, "Move straight UP as far as it goes, then back to the start."),
    ("down", 8.0, "Move straight DOWN as far as it goes, then back to the start."),
    ("edge", 40.0, "At chest height, slide along the edge of everything the handle can reach, all the way round."),
    ("comfort", 25.0, "At chest height, trace the area you could work in for 10 minutes without strain."),
]
DIRECTION_STEPS = ("right", "left", "away", "toward", "up", "down")
COLUMNS = ["step", "take", "time_s", "pos_x", "pos_y", "pos_z", "vel_x", "vel_y", "vel_z",
           "force_x", "force_y", "force_z", "R", "phi"]


# ---------------------------------------------------------------------------
# Geometry (pure, tested in tests/test_map_orientation.py)
# ---------------------------------------------------------------------------

def joint_coords(pos, axis=AXIS_TO_CENTER):
    """(R, phi, z) of a Cartesian device position."""
    x, y, z = (float(v) for v in pos[:3])
    return math.hypot(x + axis, y) - axis, math.atan2(y, x + axis), z


def limit_hit(pos, limits=LIMITS, tol_m=0.005, tol_rad=0.01):
    """Names of the joint limits the position is within tolerance of (empty if none)."""
    R, phi, z = joint_coords(pos)
    hits = []
    for name, val, tol in (("R", R, tol_m), ("phi", phi, tol_rad), ("z", z, tol_m)):
        lo, hi = limits[name]
        if val <= lo + tol:
            hits.append(name + "_low")
        if val >= hi - tol:
            hits.append(name + "_high")
    return hits


LIMIT_WORDS = {"R_low": "arm fully in", "R_high": "arm fully out", "phi_low": "swing limit",
               "phi_high": "swing limit", "z_low": "lift bottom", "z_high": "lift top"}


def limit_words(hits):
    """limit_hit() names in plain words."""
    return " + ".join(LIMIT_WORDS[h] for h in hits) if hits else "you stopped"


def fit_direction(start, pts):
    """Main direction of an out-and-back move from start: (unit vector toward the far end,
    the farthest recorded point along it, its distance from start along it in m)."""
    start = np.asarray(start, float)
    D = np.asarray(pts, float)[:, :3] - start
    d = np.linalg.svd(D, full_matrices=False)[2][0]
    s = D @ d
    if abs(s.min()) > abs(s.max()):
        d, s = -d, -s
    i = int(np.argmax(s))
    return d, start + D[i], float(s[i])


def start_of(t, P):
    """Where a move started: the median position over its first 0.1 s (before a quick reaction)."""
    t = np.asarray(t, float)
    return np.median(np.asarray(P, float)[t - t[0] < 0.1], axis=0)


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def combine(d_pos, d_neg):
    """One unit direction from a pair of opposite moves (right and left, say); either may be None."""
    v = np.zeros(3)
    if d_pos is not None:
        v += _unit(d_pos)
    if d_neg is not None:
        v -= _unit(d_neg)
    return _unit(v)


def _angle_deg(a, b):
    c = float(_unit(a) @ _unit(b))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def user_frame(right, forward, up=None):
    """Your frame in device coordinates. Up is the device's lift axis (+z, vertical); forward is the
    horizontal part of the measured forward; right = forward x up. Also how far the measured right
    and up are off it."""
    u = np.array([0.0, 0.0, 1.0])
    f = np.asarray(forward, float).copy()
    f[2] = 0.0
    f = _unit(f)
    r = np.cross(f, u)
    rh = np.asarray(right, float).copy()
    rh[2] = 0.0
    out = {"right": r, "forward": f, "up": u, "right_off_deg": _angle_deg(rh, r)}
    if up is not None:
        out["up_off_deg"] = _angle_deg(up, u)
    return out


# ---------------------------------------------------------------------------
# Summary of a session
# ---------------------------------------------------------------------------

def _last_takes(rows):
    """{step: (times, positions)} for the last take of each step."""
    last = {}
    for r in rows:
        last[r[0]] = max(last.get(r[0], 0), r[1])
    out = {}
    for name, take in last.items():
        sel = [r for r in rows if r[0] == name and r[1] == take]
        out[name] = (np.array([r[2] for r in sel]), np.array([r[3:6] for r in sel], float))
    return out


def summarize(rows):
    steps = _last_takes(rows)
    res = {"steps_recorded": sorted(steps)}
    home = None
    if "home" in steps:
        home = np.median(steps["home"][1], axis=0)
        res["home"] = {"pos": home, "joint": joint_coords(home)}
    dirs = {}
    for name in DIRECTION_STEPS:
        if name not in steps or len(steps[name][1]) < 50:
            continue
        t, P = steps[name]
        start = start_of(t, P)
        d, far, reach = fit_direction(start, P)
        dirs[name] = d
        res["reach_" + name] = {"direction": d, "reach_m": reach, "start": start, "far_point": far,
                                "far_joint": joint_coords(far),
                                "stopped_by": limit_hit(far) or ["you (no device limit within 5 mm)"]}
    pairs = {k: (dirs.get(a), dirs.get(b)) for k, a, b in
             (("right", "right", "left"), ("forward", "away", "toward"), ("up", "up", "down"))}
    have = {k: combine(*v) for k, v in pairs.items() if v[0] is not None or v[1] is not None}
    if "right" in have and "forward" in have:
        frame = user_frame(have["right"], have["forward"], have.get("up"))
        res["frame"] = frame
        origin = home if home is not None else np.zeros(3)
        for name in ("edge", "comfort"):
            if name in steps and len(steps[name][1]) >= 50:
                rel = steps[name][1] - origin
                res["extent_" + name] = {k: (float((rel @ frame[k]).min()), float((rel @ frame[k]).max()))
                                         for k in ("right", "forward", "up")}
    return res


def _jsonable(o):
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, np.ndarray)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return round(float(o), 5)
    return o


def summary_lines(res):
    v = lambda a: "[" + ", ".join(f"{c:+.3f}" for c in a) + "]"  # noqa: E731
    out = []
    if "home" in res:
        R, phi, z = res["home"]["joint"]
        out.append(f"home (chest height)  {v(res['home']['pos'])}   R {R:+.3f} m  phi {phi:+.3f} rad  z {z:+.3f} m")
    if "frame" in res:
        f = res["frame"]
        out.append(f"your right    = {v(f['right'])}   (your 'straight right' was {f['right_off_deg']:.0f} deg off it)")
        out.append(f"your forward  = {v(f['forward'])}")
        up = f"   (your 'straight up' was {f['up_off_deg']:.0f} deg off vertical)" if "up_off_deg" in f else ""
        out.append(f"up            = {v(f['up'])}{up}")
    for name in DIRECTION_STEPS:
        r = res.get("reach_" + name)
        if r:
            out.append(f"{name:7s} reach {r['reach_m']:.3f} m  to {v(r['far_point'])}  stopped by: {', '.join(r['stopped_by'])}")
    for name in ("edge", "comfort"):
        e = res.get("extent_" + name)
        if e:
            out.append(f"{name:7s} from home: right {e['right'][0]:+.3f} to {e['right'][1]:+.3f} m, "
                       f"forward {e['forward'][0]:+.3f} to {e['forward'][1]:+.3f} m, up {e['up'][0]:+.3f} to {e['up'][1]:+.3f} m")
    return out


AXIS_WORDS = {("x", 1): "arm going out, +x", ("x", -1): "arm going in, -x",
              ("y", 1): "arm swing to +y", ("y", -1): "arm swing to -y"}


def axis_words(v):
    """The robot motion a horizontal direction is closest to, and how far off it is."""
    h = np.array([v[0], v[1], 0.0], float)
    i = int(np.argmax(np.abs(h[:2])))
    sign = 1 if h[i] > 0 else -1
    axis = np.zeros(3)
    axis[i] = sign
    return f"{AXIS_WORDS[('xy'[i], sign)]} ({_angle_deg(h, axis):.0f} deg off)"


def plain_summary(res):
    """The summary in words, for the window."""
    out = []
    if "frame" in res:
        f = res["frame"]
        out.append(f"YOUR RIGHT    {axis_words(f['right'])}")
        out.append(f"YOUR FORWARD  {axis_words(f['forward'])}")
        up = f", your 'up' {f['up_off_deg']:.0f} deg" if "up_off_deg" in f else ""
        out.append(f"(your 'right' was {f['right_off_deg']:.0f} deg off{up})")
    reaches = [(n, res["reach_" + n]) for n in DIRECTION_STEPS if "reach_" + n in res]
    if reaches:
        out += ["", "Reach from the start of each move:"]
        for name, r in reaches:
            out.append(f"  {name:8s}{100 * r['reach_m']:3.0f} cm   {limit_words(limit_hit(r['far_point']))}")
    for name in ("edge", "comfort"):
        e = res.get("extent_" + name)
        if e:
            out.append(f"{name:8s}{100 * (e['right'][1] - e['right'][0]):3.0f} cm wide (your right), "
                       f"{100 * (e['forward'][1] - e['forward'][0]):.0f} cm deep")
    return out


def save(rows, meta, out_root, dry):
    """Write the CSV and summary.json; returns (folder, summary), or (None, {}) with nothing recorded."""
    if not rows:
        return None, {}
    out_dir = os.path.join(out_root, "workspace_orientation_" + time.strftime("%Y%m%d_%H%M%S")
                           + ("_dryrun" if dry else ""))
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "orientation_map.csv")
    with open(path, "w", newline="") as fh:
        for k, val in meta.items():
            fh.write(f"# {k}: {val}\n")
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        for r in rows:
            R, phi, _ = joint_coords(r[3:6])
            w.writerow(r + [round(R, 6), round(phi, 6)])
    res = summarize(rows)
    with open(os.path.join(out_dir, "summary.json"), "w") as fh:
        json.dump(_jsonable({"meta": meta, **res}), fh, indent=2)
    print(f"\n  saved {path} ({len(rows)} samples)")
    print("\n  === Summary (device: x = arm in/out, y = arm swing, z = up) ===")
    for line in summary_lines(res):
        print("  " + line)
    return out_dir, res


def shutdown(conn):
    print("\n  --- Safe shutdown ---")
    print(f"  remove all     => {conn.send('remove all')}")
    print(f"  set state stop => {conn.send('set state stop')}")
    conn.close()


def beep_async(n):
    from run_controller import beep
    threading.Thread(target=beep, args=(n,), daemon=True).start()


# ---------------------------------------------------------------------------
# Device reader (own thread) and the dry-run stand-in
# ---------------------------------------------------------------------------

class Reader(threading.Thread):
    """Reads the device as fast as it answers; records into self.rec while that is a list.
    Other commands go through self.cmds, so only this thread talks to the socket."""

    def __init__(self, conn):
        super().__init__(daemon=True)
        self.conn = conn
        self.latest = None            # position of the last read
        self.rec, self.label = None, None
        self.cmds = queue.Queue()
        self.halt = threading.Event()
        self.error = None
        self.rate = 0.0
        self.t0 = time.perf_counter()

    def run(self):
        n, t_rate = 0, time.perf_counter()
        try:
            while not self.halt.is_set():
                while not self.cmds.empty():
                    cmd = self.cmds.get_nowait()
                    print(f"  {cmd:40s} => {self.conn.send(cmd)}")
                s = self.conn.read_state()
                if s is None:
                    continue
                now = time.perf_counter()
                self.latest = s["pos"]
                rec = self.rec
                if rec is not None:
                    rec.append([*self.label, round(now - self.t0, 5), *s["pos"], *s["vel"], *s["force"]])
                n += 1
                if now - t_rate >= 1.0:
                    self.rate, n, t_rate = n / (now - t_rate), 0, now
        except Exception as e:      # shown in the window; the device is still shut down on exit
            self.error = repr(e)

    def start_rec(self, step, take):
        self.label = (step, take)
        self.rec = []

    def stop_rec(self):
        seg, self.rec = self.rec, None
        return seg or []


class FakeHM:
    """Dry run: a simulated person who faces the arm tip (forward -x, right +y) and does each step."""
    MOVES = {"right": (0, 1, 0), "left": (0, -1, 0), "away": (-1, 0, 0), "toward": (1, 0, 0),
             "up": (0, 0, 1), "down": (0, 0, -1)}

    def __init__(self):
        self.step = None              # (name, t_start, duration) while a step records

    def connect(self):
        print("  [DRY RUN] simulated device")
        return True

    def send(self, cmd):
        return "stop" if cmd == "get state" else ""

    def close(self):
        pass

    def read_state(self):
        time.sleep(0.002)
        p = np.zeros(3)
        if self.step:
            name, t0, dur = self.step
            u = min(max(((time.perf_counter() - t0) / dur - 0.2) / 0.8, 0.0), 1.0)   # reacts after 20 %
            if name in self.MOVES:
                p = p + 0.2 * math.sin(math.pi * u) * np.array(self.MOVES[name], float)
            elif name in ("edge", "comfort"):
                a, s = 2 * math.pi * u, (0.2 if name == "edge" else 0.1)
                p = p + [0.8 * s * math.cos(a), s * math.sin(a), 0.0]
        return {"pos": list(p), "vel": [0.0] * 3, "force": [0.01, 0.0, 0.0]}


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------

COLORS = {"home": "#d62728", "right": "#1f77b4", "left": "#17becf", "away": "#2ca02c",
          "toward": "#7bc96f", "up": "#9467bd", "down": "#b9a3d6", "edge": "#555555", "comfort": "#e377c2"}
BOX = {"blue": "#dde8f5", "orange": "#ffe2b8", "red": "#ffc9c9", "green": "#d3f0d8"}
COUNTDOWN_S = 1.2
SENSOR_S = 2.0


def tv(p):
    """Top view as seen facing the arm tip: the robot at the top, device +y to the right."""
    return p[1], -p[0]


def _arc(rho, phis):
    return [tv((rho * math.cos(a) - AXIS_TO_CENTER, rho * math.sin(a))) for a in phis]


class Session:
    def __init__(self, reader, conn, meta, out_root, dry):
        self.r, self.conn, self.meta, self.out_root, self.dry = reader, conn, meta, out_root, dry
        self.rows = []
        self.k, self.take = -1, 0                 # k = -1: the sensor check, then STEPS[k]
        self.state, self.t_state = "wait", time.perf_counter()
        self.done = self.closed = False
        self.offset = None
        self.out_dir = None
        self.trail = deque(maxlen=60)             # 3 s at 20 Hz
        self.art = {}                             # step -> artists of its last take
        self.setup_sent = False
        self._build()

    # ----- layout -----
    def _build(self):
        import matplotlib.pyplot as plt
        from matplotlib.patches import Polygon
        from matplotlib.widgets import Button
        for k in list(plt.rcParams):
            if k.startswith("keymap."):
                plt.rcParams[k] = []
        self.plt = plt
        fig = self.fig = plt.figure("HapticMaster workspace mapping", figsize=(14, 8.6))
        try:
            plt.get_current_fig_manager().window.state("zoomed")
        except Exception:
            pass
        self.title = fig.text(0.03, 0.965, "", fontsize=24, weight="bold", va="top")
        self.instr = fig.text(0.03, 0.905, "", fontsize=16, va="top")
        self.status = fig.text(0.03, 0.845, "", fontsize=20, weight="bold", va="top",
                               bbox=dict(boxstyle="round,pad=0.5", fc=BOX["blue"], ec="none"))

        ax = self.ax = fig.add_axes([0.01, 0.06, 0.56, 0.70])
        phis = np.linspace(LIMITS["phi"][0], LIMITS["phi"][1], 120)
        r_in, r_out = AXIS_TO_CENTER + LIMITS["R"][0], AXIS_TO_CENTER + LIMITS["R"][1]
        ax.add_patch(Polygon(_arc(r_out, phis) + _arc(r_in, phis[::-1]), closed=True,
                             fc="#eef2f6", ec="#41505f", lw=2))
        pivot = tv((-AXIS_TO_CENTER, 0.0))
        for a in LIMITS["phi"]:
            ax.plot(*zip(pivot, _arc(r_in, [a])[0]), ":", color="#8a96a3", lw=1.5)
        ax.plot(*pivot, "s", ms=18, color="#41505f")
        ax.text(pivot[0], pivot[1] + 0.03, "ROBOT (arm swings about here)", ha="center", fontsize=13,
                color="#41505f", weight="bold")
        a_lab = -0.3                                      # boundary labels sit outside the fan
        for rho, text, va, dy in ((r_in, "arm fully in", "bottom", 0.008),
                                  (r_out, "arm fully out (arm tip side)", "top", -0.008)):
            x, y = _arc(rho, [a_lab])[0]
            ax.text(x, y + dy, text, ha="center", va=va, fontsize=11, color="#6b7885",
                    rotation=math.degrees(a_lab), rotation_mode="anchor")
        for a, ha in ((LIMITS["phi"][0], "right"), (LIMITS["phi"][1], "left")):
            x, y = _arc(AXIS_TO_CENTER + 0.17, [a])[0]
            ax.text(x + (-0.012 if ha == "right" else 0.012), y, "swing\nlimit", ha=ha, va="center",
                    fontsize=11, color="#6b7885")
        ax.plot([-0.40, -0.30], [-0.255, -0.255], color="#41505f", lw=3)
        ax.text(-0.35, -0.248, "10 cm", ha="center", va="bottom", fontsize=11, color="#41505f")
        ax.set_xlim(-0.45, 0.37)
        ax.set_ylim(-0.27, 0.56)
        ax.set_aspect("equal")
        ax.axis("off")
        self.trail_line, = ax.plot([], [], "-", color="#b5b5b5", lw=2, zorder=5)
        self.live_line, = ax.plot([], [], "-", lw=3, zorder=6)
        self.dot, = ax.plot([], [], "o", ms=22, mfc="#ff8c1a", mec="#7a3d00", mew=2, zorder=10)

        az = self.az = fig.add_axes([0.585, 0.06, 0.04, 0.70])
        az.axhspan(*LIMITS["z"], color="#eef2f6")
        for zl in LIMITS["z"]:
            az.axhline(zl, color="#41505f", lw=2)
        az.set_xlim(0, 1)
        az.set_ylim(-0.26, 0.26)
        az.set_xticks([])
        az.set_yticks([-0.2, -0.1, 0.0, 0.1, 0.2])
        az.set_title("height (m)", fontsize=12)
        self.zdot, = az.plot([], [], "o", ms=20, mfc="#ff8c1a", mec="#7a3d00", mew=2, zorder=10)

        ai = self.ai = fig.add_axes([0.715, 0.24, 0.28, 0.52])
        ai.axis("off")
        names = ["sensor check"] + [s[0] for s in STEPS]
        self.list_txt = [ai.text(0.0, 1.0 - i / len(names), "", fontsize=15, va="top", transform=ai.transAxes)
                         for i in range(len(names))]
        self.names = names
        self.b_next = Button(fig.add_axes([0.715, 0.08, 0.135, 0.10]), "NEXT  (Enter)", color="#cfe3cf", hovercolor="#b5d8b5")
        self.b_redo = Button(fig.add_axes([0.86, 0.08, 0.135, 0.10]), "REDO  (R)", color="#f2d7c4", hovercolor="#ebc3a6")
        for b in (self.b_next, self.b_redo):
            b.label.set_fontsize(15)
        self.b_next.on_clicked(lambda _e: self.key("enter"))
        self.b_redo.on_clicked(lambda _e: self.key("r"))
        self.footer = fig.text(0.03, 0.015, "", fontsize=10, color="#666666")

        fig.canvas.mpl_connect("key_press_event", lambda e: self.key(e.key))
        fig.canvas.mpl_connect("close_event", self._on_close)
        self.timer = fig.canvas.new_timer(interval=50)
        self.timer.add_callback(self.tick)
        self.timer.start()
        self._show()

    # ----- state -----
    def _step(self):
        return STEPS[self.k]

    def _dur(self):
        d = SENSOR_S if self.k < 0 else self._step()[1]
        return d * (0.1 if self.dry else 1.0)

    def _set(self, state):
        self.state, self.t_state = state, time.perf_counter()
        print(f"  [{self.names[self.k + 1]}] {state}" + (f" (take {self.take})" if self.take else ""))
        self._show()

    def _status(self, text, color):
        self.status.set_text(text)
        self.status.get_bbox_patch().set_facecolor(BOX[color])

    def _show(self):
        for i, t in enumerate(self.list_txt):
            j = i - 1
            if self.done or j < self.k:
                t.set_text(f"✓  {self.names[i]}")
                t.set_color("#2a8a3a")
                t.set_weight("normal")
            elif j == self.k:
                t.set_text(f"▶  {self.names[i]}")
                t.set_color("black")
                t.set_weight("bold")
            else:
                t.set_text(f"     {self.names[i]}")
                t.set_color("#9aa3ad")
                t.set_weight("normal")
        if self.done:
            self.title.set_text("Finished")
            self.instr.set_text(f"Saved in experiments/{os.path.basename(self.out_dir)}" if self.out_dir
                                else "Nothing was recorded.")
            self._status("The robot is in STOP. Close this window when you are done looking.", "green")
            return
        if self.k < 0:
            self.title.set_text("Sensor check")
            self.instr.set_text("Take your hands OFF the handle.")
            if self.state == "wait":
                self._status("Hands off, then press ENTER (or click NEXT): 2 s check", "blue")
            elif self.state == "recording":
                self._status("Checking...  hands off", "orange")
            elif self.state == "review":
                mag = float(np.linalg.norm(self.offset))
                if mag <= 0.1:
                    self._status(f"Sensor OK ({mag:.2f} N).  ENTER = start the steps", "green")
                else:
                    self._status(f"Sensor reads {mag:.2f} N with hands off: the arm creeps when you let go.\n"
                                 "Re-zero: web page > HapticMASTER > State > calibrate_force_sensor > start,\n"
                                 "then R to check again.   ENTER = go on anyway", "orange")
            return
        name, dur, text = self._step()
        self.title.set_text(f"Step {self.k + 1} of {len(STEPS)}:   {name.upper()}"
                            + (f"   (take {self.take + (1 if self.state == 'wait' else 0)})" if self.take else ""))
        self.instr.set_text(text)
        if self.state == "wait":
            self._status(f"Hold the handle, then press ENTER (or click NEXT).  It records {dur:.0f} s.", "blue")
        elif self.state == "review":
            self._status("Done.   ENTER = next step      R = redo this step", "green")

    # ----- input -----
    def key(self, key):
        if key in ("enter", "return", " "):
            self.next()
        elif key in ("r", "R"):
            if self.state == "review" and not self.done:
                self._set("wait")
        elif key == "escape" and not self.done:
            self.finish()

    def next(self):
        if self.done:
            self.plt.close(self.fig)
            return
        if self.state == "wait":
            self.take += 1
            if self.k < 0:
                self.r.start_rec("sensor", self.take)
                self._set("recording")
            else:
                beep_async(3)
                self._set("countdown")
        elif self.state == "review":
            if self.k < 0 and not self.setup_sent:
                self._setup_force()
            self.k, self.take = self.k + 1, 0
            if self.k >= len(STEPS):
                self.finish()
            else:
                self._set("wait")

    def _setup_force(self):
        self.setup_sent = True
        for cmd in ("set state force", f"set inertia {M}", "create damper hpdamper",
                    f"set hpdamper dampcoef [{B},{B},{B}]", "set hpdamper enable"):
            self.r.cmds.put(cmd)

    # ----- clock -----
    def tick(self):
        if self.closed:
            return
        now = time.perf_counter()
        el = now - self.t_state
        p = self.r.latest
        if p is not None:
            self.trail.append(tv(p))
            self.trail_line.set_data(*zip(*self.trail))
            self.dot.set_data([tv(p)[0]], [tv(p)[1]])
            self.zdot.set_data([0.5], [p[2]])
            R, phi, _ = joint_coords(p)
            self.footer.set_text(f"handle  x {p[0]:+.3f}  y {p[1]:+.3f}  z {p[2]:+.3f} m      R {R:+.3f} m  "
                                 f"phi {phi:+.3f} rad      {self.r.rate:.0f} samples/s      "
                                 "(x = arm in/out, y = arm swing, z = height)")
        if self.state == "countdown":
            if el >= COUNTDOWN_S:
                name = self._step()[0]
                self.r.start_rec(name, self.take)
                if self.dry:
                    self.conn.step = (name, time.perf_counter(), self._dur())
                self._set("recording")
            else:
                self._status(f"Get ready ...   {3 - int(el / (COUNTDOWN_S / 3))}", "orange")
        elif self.state == "recording":
            if el >= self._dur():
                self._end_recording()
            else:
                if self.k >= 0:
                    self._status(f"● RECORDING     {self._dur() - el:4.1f} s left", "red")
                    seg = self.r.rec or []
                    pts = [tv(q[3:6]) for q in seg[::max(1, len(seg) // 400)]]
                    if pts:
                        self.live_line.set_data(*zip(*pts))
                        self.live_line.set_color(COLORS[self._step()[0]])
        if self.r.error:
            self._status(f"Device connection error: {self.r.error}.  Esc stops.", "red")
        if self.dry and not self.done and self.state in ("wait", "review") and el > 0.4:
            self.next()
            if self.k == 2 and self.state == "wait":
                path = os.path.join(tempfile.gettempdir(), "map_orientation_dryrun_mid.png")
                self.fig.savefig(path, dpi=80)
                print(f"  [DRY RUN] mid-session snapshot {path}")
        self.fig.canvas.draw_idle()

    def _end_recording(self):
        seg = self.r.stop_rec()
        if self.dry:
            self.conn.step = None
        self.rows.extend(seg)
        self.live_line.set_data([], [])
        if self.k < 0:
            f = np.array([q[9:12] for q in seg], float)
            self.offset = f.mean(axis=0) if len(f) else np.full(3, np.nan)
            self.meta["sensor_offset_N"] = "[" + ",".join(f"{c:.3f}" for c in self.offset) + f"] ({len(f)} samples)"
        else:
            self._draw_take(self._step()[0], seg)
            beep_async(2)
        self._set("review")

    def _draw_take(self, name, seg):
        for a in self.art.pop(name, []):
            a.remove()
        if len(seg) < 20:
            return
        t = np.array([q[2] for q in seg])
        P = np.array([q[3:6] for q in seg], float)
        c, ax, art = COLORS[name], self.ax, []
        if name == "home":
            h = np.median(P, axis=0)
            art += ax.plot(*tv(h), "*", ms=24, color=c, zorder=9)
            art.append(ax.text(tv(h)[0] + 0.015, tv(h)[1] + 0.01, "home", color=c, fontsize=13, weight="bold"))
            art.append(self.az.axhline(h[2], color=c, ls="--", lw=2))
            return self.art.__setitem__(name, art)
        art += ax.plot(*zip(*[tv(q) for q in P[::max(1, len(P) // 600)]]), "-", color=c, lw=2, alpha=0.8, zorder=6)
        if name in DIRECTION_STEPS:
            start = start_of(t, P)
            _, far, reach = fit_direction(start, P)
            hits = limit_hit(far)
            label = f"{name} {100 * reach:.0f} cm\n({limit_words(hits)})"
            if name in ("up", "down"):
                art.append(self.az.annotate("", xy=(0.5, far[2]), xytext=(0.5, start[2]),
                                            arrowprops=dict(arrowstyle="-|>", lw=3, color=c)))
                art.append(self.az.text(1.1, far[2], label, color=c, fontsize=11, va="center", weight="bold",
                                        clip_on=False))
            else:
                art.append(ax.annotate("", xy=tv(far), xytext=tv(start),
                                       arrowprops=dict(arrowstyle="-|>", lw=3, color=c, mutation_scale=22), zorder=8))
                art.append(ax.text(*tv(far + 0.03 * _unit(far - start)), label, color=c, fontsize=12,
                                   weight="bold", ha="center", va="center", zorder=8,
                                   bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75)))
        else:
            i = int(np.argmin(P[:, 0]))
            art.append(ax.text(*tv(P[i]), name, color=c, fontsize=12, weight="bold", ha="center", va="bottom"))
        self.art[name] = art

    # ----- end -----
    def finish(self):
        if self.done:
            return
        self.done = True
        self.r.halt.set()
        self.r.join(timeout=3)
        if self.r.rec:                                  # stopped mid-recording: keep what came in
            self.rows.extend(self.r.stop_rec())
        shutdown(self.conn)
        self.out_dir, res = save(self.rows, self.meta, self.out_root, self.dry)
        print(f"  [finished] {self.out_dir}")
        if self.closed:
            return
        self._show()
        self._draw_frame(res)
        if self.out_dir:
            self.fig.savefig(os.path.join(self.out_dir, "orientation_map.png"), dpi=110)
            print(f"  saved {os.path.join(self.out_dir, 'orientation_map.png')}")

    def _draw_frame(self, res):
        if "frame" in res:
            o = res["home"]["pos"] if "home" in res else np.zeros(3)
            for key, c in (("right", "#1f3a93"), ("forward", "#b03a2e")):
                d = res["frame"][key]
                self.ax.annotate("", xy=tv(o + 0.12 * d), xytext=tv(o), zorder=12,
                                 arrowprops=dict(arrowstyle="-|>", lw=5, color=c, mutation_scale=30))
                self.ax.text(*tv(o + 0.155 * d), "YOUR " + key.upper(), color=c, fontsize=15, weight="bold",
                             ha="center", va="center", zorder=12,
                             bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.8))
        for t in self.list_txt:
            t.set_text("")
        lines = plain_summary(res) if res else ["Nothing was recorded."]
        self.ai.text(0.0, 1.0, "\n".join(lines), fontsize=10, va="top", family="monospace",
                     transform=self.ai.transAxes)

    def _on_close(self, _e):
        self.closed = True
        self.timer.stop()
        if not self.done:
            self.finish()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="no device: a simulated person does every step, short and automatic")
    args = ap.parse_args()
    from run_controller import FastHapticConnection, OUTPUT_DIR

    conn = FakeHM() if args.dry_run else FastHapticConnection()
    if not conn.connect():
        sys.exit("Connection failed.")
    meta = {"experiment": "map_orientation", "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "m_virtual": M, "damping": f"[{B},{B},{B}]", "effects": "damper only, no controller",
            "dry_run": args.dry_run, "axis_to_center_m": AXIS_TO_CENTER}
    state = conn.send("get state")
    print(f"  device state: {state}")
    if state is None:
        conn.close()
        sys.exit("No response from the device (safety relay not active?).")
    if "force" in str(state).lower():
        print(f"  set state stop => {conn.send('set state stop')}   (the sensor check needs the arm held)")
        time.sleep(0.3)
    elif "stop" not in str(state).lower():
        conn.close()
        sys.exit(f"Device state is '{state}': initialise it in the web interface first.")
    for cmd in ("get workspace_r", "get workspace_phi", "get workspace_z"):
        meta["readback_" + cmd[4:]] = str(conn.send(cmd)).strip()
        print(f"  {cmd:20s} => {meta['readback_' + cmd[4:]]}")

    reader = Reader(conn)
    reader.start()
    session = Session(reader, conn, meta, OUTPUT_DIR, args.dry_run)
    import matplotlib
    try:
        if matplotlib.get_backend().lower() == "agg":      # headless (tests): drive the clock by hand
            while not session.done:
                session.tick()
                time.sleep(0.05)
        else:
            session.plt.show()
    except KeyboardInterrupt:
        print("\n  Ctrl+C: stopping.")
    finally:
        if not session.done:
            session.closed = True
            session.finish()


if __name__ == "__main__":
    main()
