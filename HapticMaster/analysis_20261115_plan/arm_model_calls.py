#!/usr/bin/env python
"""
arm_model_calls.py - the arm model behind the three calls of the analysis plan (2026-11-15).

No study data. Two links (upper arm, forearm with hand) in the plane of the up-and-down strip, standing still, in
the protocol's posture: at the pipe's middle the upper arm hangs straight down and the hand is `rise` above the
elbow (protocol 4.2: 11 to 15 cm). Segment lengths and masses are fractions of height and body mass (textbook
values; the source is cited in the plan). The pipe pushes the hand with P along the normal; that line runs
through the pipe's axis.

Coordinates: x toward the participant, z up, origin on the pipe's axis. theta is the angle around the axis, 0 at
the pipe's middle, positive up.

Sign: a positive number is what the muscles that bend the joint must hold (shoulder: lifting the arm forward,
front deltoid; elbow: biceps side). A negative elbow number is held by the triceps side.

Run: python arm_model_calls.py

Changed 2026-11-18 after two independent checks (checks/CHECK_A_stage2, CHECK_B_stage2, CHECK_C_sources): the
forearm's centre of mass sits at 0.430 of elbow-to-wrist (it was taken along elbow-to-grip, 3 cm too far out); the
shoulder's place fore and aft can be varied; the newton-metre reading of M is withdrawn and its block removed.
"""
import numpy as np

G = 9.81
R_PIPE = 0.20          # m, the pipe's radius
P_JOB = 15.0           # N, the job's force
W_TOOL = 24.5          # N, the 2.5 kg tool of the weight block
BODIES = {"small, 1.60 m": (1.60, 58.0, 0.11), "average, 1.75 m": (1.75, 75.0, 0.13), "tall, 1.90 m": (1.90, 90.0, 0.15)}
WINDOW = range(-35, -4, 5)          # the proposed primary window, -35 to -5 deg


def cross(u, w):
    return u[0] * w[1] - u[1] * w[0]


def joint_needs(stature, mass, rise, theta_deg, press, tool_weight=0.0, shoulder_behind_hand=None):
    """(shoulder, elbow) in Nm: what each joint's muscles must hold, hand at theta, hand pressing `press` newtons.
    shoulder_behind_hand: None = the upper arm hangs straight down at the pipe's middle (the protocol's words);
    a number = the shoulder sits that many metres behind the hand at the pipe's middle (the stool stands on one
    spot for everyone, so the upper arm tilts as it must)."""
    lu = 0.186 * stature                 # shoulder to elbow (Winter, 4th ed., Fig. 4.1)
    l_wrist = 0.146 * stature            # elbow to wrist
    lf = l_wrist + 0.07                  # elbow to the middle of the grip (US Army 1988: 6.6 to 7.0 cm)
    m_upper, m_fore, m_hand = 0.028 * mass, 0.016 * mass, 0.006 * mass
    hand0 = np.array([R_PIPE, 0.0])
    elbow0 = hand0 + np.array([np.sqrt(lf ** 2 - rise ** 2), -rise])
    if shoulder_behind_hand is None:
        shoulder = elbow0 + np.array([0.0, lu])
    else:
        sx = R_PIPE + shoulder_behind_hand
        shoulder = np.array([sx, elbow0[1] + np.sqrt(max(lu ** 2 - (sx - elbow0[0]) ** 2, 0.0))])
    t = np.radians(theta_deg)
    n = np.array([np.cos(t), np.sin(t)])
    hand = R_PIPE * n
    d = hand - shoulder
    dist = np.linalg.norm(d)
    a = (lu ** 2 - lf ** 2 + dist ** 2) / (2 * dist)
    h = np.sqrt(max(lu ** 2 - a ** 2, 0.0))
    mid = shoulder + a * d / dist
    perp = np.array([-d[1], d[0]]) / dist
    elbow = min([mid + h * perp, mid - h * perp], key=lambda e: e[1])      # the elbow hangs low
    com_fore = elbow + (0.430 * l_wrist / lf) * (hand - elbow)      # 0.430 of elbow-to-wrist
    com_upper = shoulder + 0.436 * (elbow - shoulder)
    on_hand = press * n + np.array([0.0, -tool_weight])                    # the pipe's push, and the tool's weight
    elbow_need = (cross(hand - elbow, on_hand) + cross(com_fore - elbow, [0, -m_fore * G])
                  + cross(hand - elbow, [0, -m_hand * G]))
    shoulder_need = (cross(hand - shoulder, on_hand) + cross(com_fore - shoulder, [0, -m_fore * G])
                     + cross(hand - shoulder, [0, -m_hand * G]) + cross(com_upper - shoulder, [0, -m_upper * G]))
    return shoulder_need, elbow_need, np.degrees(np.arctan2(shoulder[1], shoulder[0]))


def window_means(stature, mass, rise, tool_weight=0.0, shoulder_behind_hand=None):
    off = np.array([joint_needs(stature, mass, rise, th, P_JOB, tool_weight, shoulder_behind_hand)[:2] for th in WINDOW])
    on = np.array([joint_needs(stature, mass, rise, th, 0.0, tool_weight, shoulder_behind_hand)[:2] for th in WINDOW])
    return off.mean(axis=0), on.mean(axis=0)


def crossing(stature, mass, rise, which, press_only, shoulder_behind_hand=None):
    """theta (deg) where a quantity changes sign: which = 0 shoulder, 1 elbow; press_only = the press's own moment
    (help off minus help on), else what the joint must hold with help off."""
    prev = None
    for th10 in range(-400, 301):
        th = th10 / 10.0
        off = joint_needs(stature, mass, rise, th, P_JOB, 0.0, shoulder_behind_hand)[which]
        on = joint_needs(stature, mass, rise, th, 0.0, 0.0, shoulder_behind_hand)[which]
        v = off - on if press_only else off
        if prev is not None and prev * v <= 0:
            return th
        prev = v
    return float("nan")


def main():
    print("1. What each joint must hold, help off / help on (a hand that gives the whole press to the robot), Nm")
    for label, (st, ma, ri) in BODIES.items():
        phi = joint_needs(st, ma, ri, 0, P_JOB)[2]
        print(f"   {label}: the shoulder is seen from the pipe's axis at {phi:.1f} deg")
        print("     theta   shoulder off / on    elbow off / on")
        for th in range(-40, 31, 5):
            so, eo, _ = joint_needs(st, ma, ri, th, P_JOB)
            sn, en, _ = joint_needs(st, ma, ri, th, 0.0)
            print(f"     {th:5d}   {so:6.2f} / {sn:5.2f}      {eo:6.2f} / {en:5.2f}")
    print()
    print("2. The primary window, -35 to -5 deg: the press's share of the shoulder's load (kappa)")
    load_avg = None
    for label, (st, ma, ri) in BODIES.items():
        off, on = window_means(st, ma, ri)
        kappa = (off[0] - on[0]) / off[0]
        offw, onw = window_means(st, ma, ri, W_TOOL)
        kappa_w = (offw[0] - onw[0]) / offw[0]
        if "average" in label:
            load_avg = off[0]
        print(f"   {label}: shoulder {off[0]:.2f} -> {on[0]:.2f} Nm, kappa {kappa:.2f}; "
              f"saving at uptake 1/3: {100 * kappa / 3:.0f} %, 1/2: {100 * kappa / 2:.0f} %, 1: {100 * kappa:.0f} %")
        print(f"      with the 2.5 kg tool: shoulder {offw[0]:.2f} -> {onw[0]:.2f} Nm, kappa {kappa_w:.2f}; "
              f"saving at uptake 1/3: {100 * kappa_w / 3:.0f} %")
    print()
    print("3. If a share c0 of the deltoid's help-off activity is something the help cannot touch")
    for c0 in (0.0, 0.15, 0.30):
        k = 0.65 * (1 - c0)
        print(f"   c0 {c0:.2f}: kappa {k:.2f}; a third of the press saves {100 * k / 3:.0f} %; "
              f"a saving of 20 % needs an uptake of {0.2 / k:.2f}")
    print()
    print("4. The lines (deg): where the press stops loading the shoulder; where it changes sides at the elbow;")
    print("   where the elbow starts to need the triceps with help off")
    for label, (st, ma, ri) in BODIES.items():
        print(f"   {label}: shoulder line {crossing(st, ma, ri, 0, True):+.0f}, elbow line {crossing(st, ma, ri, 1, True):+.0f}, "
              f"triceps line {crossing(st, ma, ri, 1, False):+.0f}")
    print()
    print("5. The shoulder's place fore and aft was not measured. The stool stands on one spot, about 0.32 m behind")
    print("   the pipe's front. Press share in the window if the shoulder sits X behind the hand:")
    for x in (0.27, 0.32, 0.37):
        ks, loads, lines = [], [], []
        for label, (st, ma, ri) in BODIES.items():
            off, on = window_means(st, ma, ri, 0.0, x)
            ks.append((off[0] - on[0]) / off[0]); loads.append(off[0]); lines.append(crossing(st, ma, ri, 0, True, x))
        print(f"   X = {x:.2f} m: kappa {min(ks):.2f} to {max(ks):.2f}; load help off {min(loads):.1f} to {max(loads):.1f} Nm; "
              f"shoulder line {min(lines):+.0f} to {max(lines):+.0f} deg")


# ---------------------------------------------------------------------------------------------------------------
# The whole job (added 2026-11-19 for the analysis plan, sections 6 and 7).
# Weighting: one round is 18 s on the sideways strip at theta = -20 deg and 36 s on the up-and-down strip, where
# theta swings as a sine between -40 and +30 deg (equal time steps along the sine). Each muscle side holds only the
# sign of load it can hold: shoulder forward lift (deltoid), elbow bending (biceps side), elbow straightening
# (triceps side).
# ---------------------------------------------------------------------------------------------------------------
_T = np.linspace(0.0, 1.0, 2001)
_THETA_UD = -5.0 - 35.0 * np.cos(2 * np.pi * _T)


def job(stature, mass, rise, uptake, tool_weight=0.0, shoulder_behind_hand=None):
    """(deltoid, biceps side, triceps side) in Nm, time-weighted over one round, the hand giving up `uptake`."""
    P = P_JOB * (1.0 - uptake)
    sw = joint_needs(stature, mass, rise, -20.0, P, tool_weight, shoulder_behind_hand)[:2]
    ud = np.array([joint_needs(stature, mass, rise, th, P, tool_weight, shoulder_behind_hand)[:2] for th in _THETA_UD])
    pos = lambda v: np.clip(v, 0.0, None)
    sh = (18 * max(sw[0], 0.0) + 36 * pos(ud[:, 0]).mean()) / 54
    bi = (18 * max(sw[1], 0.0) + 36 * pos(ud[:, 1]).mean()) / 54
    tr = (18 * max(-sw[1], 0.0) + 36 * pos(-ud[:, 1]).mean()) / 54
    return sh, bi, tr


def place(stature, mass, rise, uptake, lo, hi, tool_weight=0.0):
    """A place on the pipe, weighted by the stroke's own timing: the moments a sine stroke spends between lo and hi
    (it dwells at its ends). Changed 2026-11-19: before, every degree had the same weight, which is not how the
    data are made (the size over the samples of a place)."""
    ths = [lo] if lo == hi else [th for th in _THETA_UD[::4] if lo <= th <= hi]
    r = np.array([joint_needs(stature, mass, rise, th, P_JOB * (1.0 - uptake), tool_weight)[:2] for th in ths])
    return np.clip(r[:, 0], 0, None).mean(), np.clip(r[:, 1], 0, None).mean(), np.clip(-r[:, 1], 0, None).mean()


def main_job():
    print()
    print("6. THE WHOLE JOB (18 s at -20 deg, 36 s of a sine stroke from -40 to +30 deg), Nm")
    print("   what each muscle side holds: help off | hand gives up a third | gives up all")
    for label, (st, ma, ri) in BODIES.items():
        o, a, f = job(st, ma, ri, 0), job(st, ma, ri, 1 / 3), job(st, ma, ri, 1)
        print(f"   {label}: deltoid {o[0]:.2f} | {a[0]:.2f} ({100 * (1 - a[0] / o[0]):.0f} % less) | {f[0]:.2f} "
              f"({100 * (1 - f[0] / o[0]):.0f} % less = the press's share, kappa {1 - f[0] / o[0]:.2f})")
        print(f"      biceps side {o[1]:.2f} | {a[1]:.2f} ({a[1] - o[1]:+.2f}) | {f[1]:.2f} ({f[1] - o[1]:+.2f});  "
              f"triceps side {o[2]:.2f} | {a[2]:.2f} ({a[2] - o[2]:+.2f}) | {f[2]:.2f} ({f[2] - o[2]:+.2f})")
    ks = []
    for label, (st, ma, ri) in BODIES.items():
        for x in (0.27, 0.32, 0.37):
            o, f = job(st, ma, ri, 0, 0.0, x), job(st, ma, ri, 1, 0.0, x)
            ks.append(1 - f[0] / o[0])
    print(f"   kappa over the three bodies with the shoulder 0.27, 0.32 or 0.37 m behind the hand: {min(ks):.2f} to {max(ks):.2f}")
    print()
    print("7. BY PLACE, average body, the stroke's own timing: change with help on, Nm: a third | all   (what the muscle holds with the help off)")
    for name, lo, hi in (("sideways strip, -20 deg", -20, -20), ("up-and-down, low, -40 to -15", -40.01, -15),
                         ("up-and-down, middle, -15 to +5", -15, 5), ("up-and-down, top, +5 to +30", 5, 30.01)):
        o, a, f = (place(1.75, 75.0, 0.13, u, lo, hi) for u in (0, 1 / 3, 1))
        print(f"   {name:32s} deltoid {a[0] - o[0]:+.1f} | {f[0] - o[0]:+.1f} ({o[0]:.1f})   biceps {a[1] - o[1]:+.1f} | "
              f"{f[1] - o[1]:+.1f} ({o[1]:.1f})   triceps {a[2] - o[2]:+.1f} | {f[2] - o[2]:+.1f} ({o[2]:.1f})")
    print()
    print("8. THE HEAVY TOOL OVER THE WHOLE JOB (24.5 N on the hand in both settings), average body, Nm")
    for name, W in (("light tool", 0.0), ("2.5 kg tool", W_TOOL)):
        o, a, f = job(1.75, 75.0, 0.13, 0, W), job(1.75, 75.0, 0.13, 1 / 3, W), job(1.75, 75.0, 0.13, 1, W)
        print(f"   {name:12s} deltoid {o[0]:.1f} | {a[0]:.1f} (saves {o[0] - a[0]:.2f} Nm, {100 * (1 - a[0] / o[0]):.0f} %) | {f[0]:.1f} "
              f"(kappa {1 - f[0] / o[0]:.2f});  biceps side {o[1]:.1f} | {a[1]:.1f} | {f[1]:.1f};  triceps side {o[2]:.1f} | {a[2]:.1f} | {f[2]:.1f}")
    kh, rd, rb = [], [], []
    for label, (st, ma, ri) in BODIES.items():
        for x in (None, 0.27, 0.32, 0.37):
            ol, oh, fh = job(st, ma, ri, 0, 0.0, x), job(st, ma, ri, 0, W_TOOL, x), job(st, ma, ri, 1, W_TOOL, x)
            kh.append(1 - fh[0] / oh[0])
            rd.append(oh[0] / ol[0])
            rb.append(oh[1] / ol[1])
    print(f"   over the three bodies and the shoulder's place: kappa with the 2.5 kg tool {min(kh):.2f} to {max(kh):.2f}; "
          f"help-off load, heavy over light: deltoid {min(rd):.1f} to {max(rd):.1f} times, biceps side {min(rb):.1f} to {max(rb):.1f} times")
    print()
    print("9. THE UPTAKE THAT GIVES A SAVING OF 20 % OVER THE JOB: U = 0.20 / (kappa (1 - c))")
    for k in (0.44, 0.53, 0.58, 0.64, 0.67):
        print(f"   kappa {k:.2f}: " + ", ".join(f"c {c:.2f} -> U {0.2 / (k * (1 - c)):.2f}" for c in (0.0, 0.15, 0.30)))
    print()
    print("10. OTHER NUMBERS THE PLAN QUOTES (average body unless said)")
    st, ma, ri = BODIES["average, 1.75 m"]
    lu, l_wrist = 0.186 * st, 0.146 * st
    lf = l_wrist + 0.07
    elbow0 = np.array([R_PIPE + np.sqrt(lf ** 2 - ri ** 2), -ri])
    shoulder0 = elbow0 + np.array([0.0, lu])
    for name, j in (("shoulder", shoulder0), ("elbow at the pipe's middle", elbow0)):
        print(f"   {name}: {np.linalg.norm(j):.3f} m from the pipe's axis, seen at {np.degrees(np.arctan2(j[1], j[0])):+.1f} deg")
    print("   the deltoid's fall in percent by place (6.6): a third | all")
    ratios = {}
    for name, lo, hi in (("low, -40 to -15", -40.01, -15), ("top, +5 to +30", 5, 30.01)):
        o, a, f = (place(st, ma, ri, u, lo, hi) for u in (0, 1 / 3, 1))
        ratios[name] = (a[0] / o[0], f[0] / o[0])
        print(f"      {name:18s} {100 * (1 - a[0] / o[0]):.0f} % | {100 * (1 - f[0] / o[0]):.0f} %")
    lo_r, top_r = ratios["low, -40 to -15"], ratios["top, +5 to +30"]
    print(f"      LT = ln(ratio low) - ln(ratio top): {np.log(lo_r[0]) - np.log(top_r[0]):+.2f} | {np.log(lo_r[1]) - np.log(top_r[1]):+.2f}")
    share = lambda lo, hi: np.mean([(lo <= th <= hi) for th in _THETA_UD])
    print(f"      share of the up-and-down strip's time: low {share(-40.01, -15):.2f}, middle {share(-15, 5):.2f}, top {share(5, 30.01):.2f}")
    # the press's mean lever at the shoulder: sideways strip against the up-and-down strip between -35 and -5 deg
    lever = lambda th: joint_needs(st, ma, ri, th, P_JOB)[0] - joint_needs(st, ma, ri, th, 0.0)[0]
    side = lever(-20.0)
    eq = np.mean([lever(th) for th in np.arange(-35, -4.99, 0.5)])
    sine = [th for th in _THETA_UD if -35 <= th <= -5]
    sn = np.mean([lever(th) for th in sine])
    print(f"   press's moment at the shoulder, -35 to -5 deg against the sideways strip: {100 * (eq / side - 1):+.1f} % "
          f"(equal time per degree), {100 * (sn / side - 1):+.1f} % (the time a sine stroke spends there)")
    rises3, rises1 = [], []
    for label, (s2, m2, r2) in BODIES.items():
        o, a, f = job(s2, m2, r2, 0, W_TOOL), job(s2, m2, r2, 1 / 3, W_TOOL), job(s2, m2, r2, 1, W_TOOL)
        rises3.append(a[1] - o[1])
        rises1.append(f[1] - o[1])
        if label.startswith("average"):
            print(f"   2.5 kg tool, biceps side: {o[1]:.2f} Nm help off; {a[1] - o[1]:+.2f} at a third, {f[1] - o[1]:+.2f} at all")
    print(f"   the same over the three body sizes: {min(rises3):+.2f} to {max(rises3):+.2f} at a third, "
          f"{min(rises1):+.2f} to {max(rises1):+.2f} at all")


if __name__ == "__main__":
    main()
    main_job()
