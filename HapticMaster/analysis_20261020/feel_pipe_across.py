"""Feel test of 2026-10-20 (kept as the record of the scene that was felt; journal entry 2026-10-20). Half pipe
ACROSS the participant (axis along device y, his left-right), r 0.20 m, exposed +/-60 deg, wall behind, front at
x 0.076. Invisible box just inside the end stops: floor z -0.20, ceiling +0.21, ends y -0.27 / +0.20, and a CURVED
face toward the chest (five blocks turned about z, tangent to a circle 1.5 cm inside the arm-out stop).
Keys (last version): G steps through PRESETS of (tool mass, robot inertia), a tool weighs mass x 9.81 N and falls
at true g when the two are equal; D turns the vertical damper off and on; U = safe reset (no tool, 3 kg, damper on).
Earlier versions that day: G = bias 0 / 2 / 5 / 29.4 N; then tools 0 / 1.1 / 2 / 3 kg with I / U stepping the
inertia 3.0 to 1.1 kg; then presets with 2.3 kg. No controller, nothing recorded. Esc: remove all, state stop.
Also imported by damper_test.py for the scene (SETUP, ENABLE, clearance)."""
import math
import sys
import time

HM = r"C:\Users\ralph\Desktop\Master Literature Review\Lit_Review_V2_ContactForce\HapticMaster"
sys.path.insert(0, HM)
from run_controller import FastHapticConnection  # noqa: E402
from map_orientation import Reader, FakeHM, shutdown, beep_async  # noqa: E402

A = 0.5                                               # pivot to workspace centre
R, EXPO = 0.20, 60.0
X_FRONT, Y_C, Z_A = 0.076, -0.035, 0.0                # pipe front pushed 5 cm away (was 0.126)
X_A = X_FRONT - R                                     # pipe axis x -0.124
X_W = X_A + R * math.cos(math.radians(EXPO))          # wall face x -0.024
Z_FLOOR, Z_CEIL = -0.20, 0.21
Y_L, Y_R = -0.27, 0.20                                # ends: 1.1 cm from the swing stops at the wall
RHO_T = 0.694                                         # chest faces: tangent to this circle about the pivot
PHI_K = (-0.40, -0.225, -0.05, 0.125, 0.30)
K, DAMP = 15000, 0.5
M, B, G = 3.0, 10.0, 9.81
PRESETS = ((0.0, 3.0), (2.6, 2.6), (2.5, 2.5), (3.0, 3.0))   # (tool kg, robot inertia kg); G steps through them


def block(name, pos, size, att=None):
    cmds = [f"create block {name}", f"set {name} pos [{pos[0]:.4f},{pos[1]:.4f},{pos[2]:.4f}]",
            f"set {name} size [{size[0]},{size[1]},{size[2]}]"]
    if att:
        cmds.append(f"set {name} att [{att[0]:.5f},{att[1]:.5f},{att[2]:.5f},{att[3]:.5f}]")
    return cmds + [f"set {name} stiffness {K}", f"set {name} dampfactor {DAMP}"]


CHEST = [f"chest{k}" for k in range(len(PHI_K))]
SETUP = ["set state force", f"set inertia {M}", "create damper hpdamper", f"set hpdamper dampcoef [{B},{B},{B}]",
         "set hpdamper enable",
         "create cylinder pipe", f"set pipe pos [{X_A:.4f},{Y_C},{Z_A}]", f"set pipe radius {R}", "set pipe length 1.2",
         "set pipe att [0.7071,0,0,0.7071]", f"set pipe stiffness {K}", f"set pipe dampfactor {DAMP}"]
SETUP += block("wall", (X_W - 0.2, Y_C, 0), (0.4, 1.2, 0.8))
SETUP += block("floor", (0, Y_C, Z_FLOOR - 0.2), (1.2, 1.2, 0.4))
SETUP += block("ceil", (0, Y_C, Z_CEIL + 0.2), (1.2, 1.2, 0.4))
SETUP += block("endl", (0, Y_L - 0.2, 0), (1.2, 0.4, 0.8))
SETUP += block("endr", (0, Y_R + 0.2, 0), (1.2, 0.4, 0.8))
for name, f in zip(CHEST, PHI_K):
    SETUP += block(name, (-A + (RHO_T + 0.15) * math.cos(f), (RHO_T + 0.15) * math.sin(f), 0), (0.3, 0.2, 0.8),
                   (0.0, 0.0, math.sin(f / 2), math.cos(f / 2)))
SETUP += ["create biasforce grav", "set grav force [0,0,0]", "set grav enable"]
READBACK = ["get pipe pos", "get pipe att", "get wall pos", "get floor pos", "get ceil pos", "get endl pos",
            "get endr pos"] + [f"get {n} {q}" for n in CHEST for q in ("pos", "att")]
ENABLE = [f"set {n} enable" for n in ["floor", "ceil", "endl", "endr", *CHEST, "wall", "pipe"]]


def chest_x(y):
    """x of the chest face at this y (the nearest of the five tangent faces)."""
    return min((RHO_T - y * math.sin(f)) / math.cos(f) for f in PHI_K) - A


def clearance(p):
    x, y, z = p[:3]
    chest = min(RHO_T - ((x + A) * math.cos(f) + y * math.sin(f)) for f in PHI_K)
    return min(math.hypot(x - X_A, z - Z_A) - R, x - X_W, z - Z_FLOOR, Z_CEIL - z, y - Y_L, Y_R - y, chest)


def main():
    dry = "--dry-run" in sys.argv
    conn = FakeHM() if dry else FastHapticConnection()
    if not conn.connect():
        sys.exit("Connection failed.")
    st = conn.send("get state")
    print(f"  device state: {st}")
    if st is None or not any(s in str(st).lower() for s in ("stop", "force")):
        conn.close()
        sys.exit(f"Device state '{st}': initialise it first.")
    for cmd in SETUP:
        r = conn.send(cmd)
        print(f"  {cmd:52s} => {r}")
        if r is not None and "rror" in str(r):
            shutdown(conn)
            sys.exit(f"Device refused '{cmd}'.")
    for cmd in READBACK:
        print(f"  {cmd:22s} => {conn.send(cmd)}")
    if dry:
        conn.read_state = lambda: (time.sleep(0.002), {"pos": [0.13, 0.0, -0.10], "vel": [0] * 3, "force": [0] * 3})[1]

    reader = Reader(conn)
    reader.start()
    import matplotlib
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle, Arc, Polygon
    for k in list(plt.rcParams):
        if k.startswith("keymap."):
            plt.rcParams[k] = []
    fig = plt.figure("Half pipe feel test", figsize=(14, 8))
    try:
        plt.get_current_fig_manager().window.state("zoomed")
    except Exception:
        pass
    status = fig.text(0.03, 0.965, "", fontsize=20, weight="bold", va="top",
                      bbox=dict(boxstyle="round,pad=0.5", fc="#ffe2b8", ec="none"))
    wtxt = fig.text(0.03, 0.86, "", fontsize=20, weight="bold", va="top", color="#7a3d00")
    fig.text(0.03, 0.80, "G = next tool preset     D = vertical damper on/off     U = safe reset     Esc = stop",
             fontsize=14, va="top", color="#41505f")

    # side view, cut at the handle's y: x to the right (toward you), z up
    ax = fig.add_axes([0.02, 0.03, 0.55, 0.68])
    ax.add_patch(Rectangle((-0.30, -0.225), 0.509 + 0.30, 0.45, fc="#eef2f6", ec="none"))
    ax.plot([-0.209, 0.209, 0.209, -0.209], [0.225, 0.225, -0.225, -0.225], color="#41505f", lw=2)
    ax.add_patch(Rectangle((-0.30, -0.225), X_W + 0.30, 0.45, fc="#c9ced4", ec="none"))
    ax.add_patch(Circle((X_A, Z_A), R, fc="#cfe9e6", ec="none"))
    ax.add_patch(Arc((X_A, Z_A), 2 * R, 2 * R, theta1=-EXPO, theta2=EXPO, color="#0e5f56", lw=6))
    zt = R * math.sin(math.radians(EXPO))
    ax.plot([X_W, X_W], [zt, Z_CEIL], color="#41505f", lw=3)
    ax.plot([X_W, X_W], [Z_FLOOR, -zt], color="#41505f", lw=3)
    floor_line, = ax.plot([], [], color="#8a5a2b", lw=4)
    box_line, = ax.plot([], [], ls="--", color="#b03a2e", lw=2.5)
    ax.text(X_W - 0.01, 0.19, "wall", fontsize=13, ha="right", weight="bold", color="#41505f")
    ax.text(X_FRONT + 0.006, 0.0, "pipe\nr 20 cm", fontsize=12, color="#0e5f56", weight="bold", va="center")
    ax.text(X_W + 0.01, Z_FLOOR - 0.01, "floor", color="#8a5a2b", fontsize=13, va="top", weight="bold")
    ax.text(0.26, 0.0, "\u2190 YOU", fontsize=14, ha="center", va="center", weight="bold", color="#41505f")
    ax.set_xlim(-0.30, 0.30)
    ax.set_ylim(-0.25, 0.25)
    ax.set_aspect("equal")
    ax.set_title("Side view (you are on the right)", fontsize=14, weight="bold")
    dot, = ax.plot([], [], "o", ms=24, mfc="#ff8c1a", mec="#7a3d00", mew=2, zorder=10)

    # top view as you stand: robot at the top, your right to the right (device +y)
    at = fig.add_axes([0.60, 0.03, 0.38, 0.62])
    tv = lambda x, y: (y, -x)  # noqa: E731
    ph = [-0.537 + i * 0.957 / 80 for i in range(81)]
    fan = [tv(0.709 * math.cos(a) - A, 0.709 * math.sin(a)) for a in ph] + \
          [tv(0.291 * math.cos(a) - A, 0.291 * math.sin(a)) for a in ph[::-1]]
    at.add_patch(Polygon(fan, fc="#eef2f6", ec="#41505f", lw=1.5))
    at.add_patch(Polygon([tv(X_W, Y_L), tv(X_FRONT, Y_L), tv(X_FRONT, Y_R), tv(X_W, Y_R)], fc="#1b9e8f",
                         alpha=0.5, ec="#0e5f56"))
    ys = [Y_L + i * (Y_R - Y_L) / 60 for i in range(61)]
    box = [tv(X_W, Y_L)] + [tv(chest_x(y), y) for y in ys] + [tv(X_W, Y_R), tv(X_W, Y_L)]
    at.plot(*zip(*box), ls="--", color="#b03a2e", lw=2.5)
    at.text(0, -0.235, "YOU", ha="center", fontsize=13, weight="bold", color="#41505f")
    at.text(0, 0.255, "ROBOT \u2191", ha="center", fontsize=12, weight="bold", color="#41505f")
    at.text(*tv(X_W - 0.015, (Y_L + Y_R) / 2), "wall", ha="center", va="bottom", fontsize=11, color="#41505f")
    at.set_xlim(-0.40, 0.33)
    at.set_ylim(-0.25, 0.28)
    at.set_aspect("equal")
    at.axis("off")
    at.set_title("Top view (as you stand)", fontsize=14, weight="bold")
    tdot, = at.plot([], [], "o", ms=18, mfc="#ff8c1a", mec="#7a3d00", mew=2, zorder=10)
    info = fig.text(0.62, 0.76, "", fontsize=13, family="monospace", va="top")
    s = {"on": False, "p": 0, "bz": B}

    def tick():
        p = reader.latest
        if p is None:
            return
        x, y, z = p[:3]
        dot.set_data([x], [z])
        tdot.set_data(*[[v] for v in tv(x, y)])
        xc = chest_x(min(max(y, Y_L), Y_R))
        floor_line.set_data([X_W, xc], [Z_FLOOR, Z_FLOOR])
        box_line.set_data([X_W, xc, xc], [Z_CEIL, Z_CEIL, Z_FLOOR])
        c = clearance(p)
        if not s["on"] and c >= 0.01:
            for cmd in ENABLE:
                reader.cmds.put(cmd)
            s["on"] = True
            beep_async(2)
        m_tool, m_rob = PRESETS[s["p"]]
        if s["on"] and (m_rob < 3.0 or s["bz"] == 0):
            status.set_text(f"TEST: inertia {m_rob:.1f} kg, vertical damper {s['bz']:.0f} Ns/m. "
                            "If it shakes: U at once, or Esc.")
            status.get_bbox_patch().set_facecolor("#ffe2b8")
        elif s["on"]:
            status.set_text("Half pipe ON. Feel it.")
            status.get_bbox_patch().set_facecolor("#d3f0d8")
        else:
            status.set_text("Hold the handle in front of the pipe at chest height,\n"
                            "inside the dashed box. It switches on by itself.")
        w = m_tool * G
        wtxt.set_text(f"Tool {m_tool:.1f} kg ({w:.1f} N)    robot inertia {m_rob:.1f} kg    "
                      + ("weightless" if w == 0 else f"starts falling at {w / m_rob:.1f} m/s\u00b2")
                      + ("  = TRUE g" if w > 0 and abs(m_tool - m_rob) < 1e-9 else "")
                      + ("" if w == 0 else ("   (damper slows it like drag)" if s["bz"] > 0 else "   FREE FALL")))
        info.set_text(f"x {x:+.3f}  y {y:+.3f}  z {z:+.3f} m\n"
                      f"nearest surface {100 * c:+.1f} cm    {reader.rate:.0f} samples/s")
        if reader.error:
            status.set_text(f"Device error: {reader.error}. Esc stops.")
        fig.canvas.draw_idle()

    def go_to(p, bz):
        """Preset p (tool, inertia) and vertical damping bz; the tool is never heavier than the inertia on the way."""
        (t_old, m_old), (t_new, m_new) = PRESETS[s["p"]], PRESETS[p]
        weight = f"set grav force [0,0,{-t_new * G:.2f}]"
        inertia = f"set inertia {m_new}"
        for cmd in ([inertia, weight] if m_new >= m_old else [weight, inertia]):
            reader.cmds.put(cmd)
        if bz != s["bz"]:
            reader.cmds.put(f"set hpdamper dampcoef [{B},{B},{bz}]")
        s["p"], s["bz"] = p, bz

    def on_key(e):
        key = str(e.key).lower()
        if key == "escape":
            plt.close(fig)
        elif not s["on"]:
            return
        elif key == "g":                                   # next preset (tool + inertia together)
            go_to((s["p"] + 1) % len(PRESETS), s["bz"])
        elif key == "d":                                   # vertical damper on / off
            go_to(s["p"], 0.0 if s["bz"] > 0 else B)
        elif key == "u":                                   # safe: no tool, 3 kg, damper on
            go_to(0, B)

    fig.canvas.mpl_connect("key_press_event", on_key)
    timer = fig.canvas.new_timer(interval=50)
    timer.add_callback(tick)
    timer.start()
    try:
        if matplotlib.get_backend().lower() == "agg":          # dry run: a few ticks, G three times, a picture
            keys = {6: "g", 7: "g", 8: "d", 9: "g", 10: "d", 11: "g", 12: "g", 13: "g", 14: "u"}
            for i in range(20):
                tick()
                if i in keys:
                    on_key(type("E", (), {"key": keys[i]}))
                time.sleep(0.05)
            fig.savefig(sys.argv[-1] if sys.argv[-1].endswith(".png") else "feel_pipe_dry.png", dpi=80)
        else:
            plt.show()
    except KeyboardInterrupt:
        pass
    finally:
        reader.halt.set()
        reader.join(timeout=3)
        shutdown(conn)


if __name__ == "__main__":
    main()
