# The plan owner's own check of the code chat's critique (PLAN_CRITIQUE_2026-11-19.md), written apart from that
# chat's scripts. Made-up numbers and the arm model only. No study file is read.
# Run from the plan folder: python checks/check_critique_2026-11-19.py
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import arm_model_calls as m

rng = np.random.default_rng(20261119)
T12 = 2.228


def needs(st, ma, ri, th, press, f_tan=0.0):
    """Shoulder and elbow need (Nm) with an extra force on the hand along the surface, f_tan newtons in the
    direction of rising theta (the pipe's friction on the hand: against the motion)."""
    lu = 0.186 * st
    l_wrist = 0.146 * st
    lf = l_wrist + 0.07
    m_upper, m_fore, m_hand = 0.028 * ma, 0.016 * ma, 0.006 * ma
    hand0 = np.array([m.R_PIPE, 0.0])
    elbow0 = hand0 + np.array([np.sqrt(lf ** 2 - ri ** 2), -ri])
    shoulder = elbow0 + np.array([0.0, lu])
    t = np.radians(th)
    n = np.array([np.cos(t), np.sin(t)])
    tan = np.array([-np.sin(t), np.cos(t)])
    hand = m.R_PIPE * n
    d = hand - shoulder
    dist = np.linalg.norm(d)
    a = (lu ** 2 - lf ** 2 + dist ** 2) / (2 * dist)
    h = np.sqrt(max(lu ** 2 - a ** 2, 0.0))
    mid = shoulder + a * d / dist
    perp = np.array([-d[1], d[0]]) / dist
    elbow = min([mid + h * perp, mid - h * perp], key=lambda e: e[1])
    com_fore = elbow + (0.430 * l_wrist / lf) * (hand - elbow)
    com_upper = shoulder + 0.436 * (elbow - shoulder)
    on_hand = press * n + f_tan * tan
    g = m.G
    elbow_need = (m.cross(hand - elbow, on_hand) + m.cross(com_fore - elbow, [0, -m_fore * g])
                  + m.cross(hand - elbow, [0, -m_hand * g]))
    shoulder_need = (m.cross(hand - shoulder, on_hand) + m.cross(com_fore - shoulder, [0, -m_fore * g])
                     + m.cross(hand - shoulder, [0, -m_hand * g]) + m.cross(com_upper - shoulder, [0, -m_upper * g]))
    return shoulder_need, elbow_need


def job_with_friction(push):
    """Whole job, average body, hand presses 15 N, the hand's push along the stroke is `push` newtons.
    Going up the pipe's friction on the hand points down the surface (-push), going down it points up (+push).
    The sideways strip's friction lies out of the model's plane and is left out."""
    st, ma, ri = m.BODIES["average, 1.75 m"]
    tt = np.linspace(0.0, 1.0, 2001)
    theta = -5.0 - 35.0 * np.cos(2 * np.pi * tt)
    going_up = np.sin(2 * np.pi * tt) > 0
    ud = np.array([needs(st, ma, ri, th, m.P_JOB, -push if up else push) for th, up in zip(theta, going_up)])
    sw = needs(st, ma, ri, -20.0, m.P_JOB)
    pos = lambda v: np.clip(v, 0.0, None)
    sh = (18 * max(sw[0], 0) + 36 * pos(ud[:, 0]).mean()) / 54
    bi = (18 * max(sw[1], 0) + 36 * pos(ud[:, 1]).mean()) / 54
    tr = (18 * max(-sw[1], 0) + 36 * pos(-ud[:, 1]).mean()) / 54
    return sh, bi, tr


print("1. The stroke's friction and the stroke help in the arm model (average body, whole job, Nm)")
for name, push in (("no friction (the plan's model)", 0.0), ("help off: push 6 N", 6.0), ("stroke help alone: push 5 N", 5.0)):
    sh, bi, tr = job_with_friction(push)
    print(f"   {name:32s} deltoid {sh:.2f}  biceps side {bi:.2f}  triceps side {tr:.2f}")
a, b = job_with_friction(6.0), job_with_friction(5.0)
print(f"   change from the stroke help alone: {b[0] - a[0]:+.2f}  {b[1] - a[1]:+.2f}  {b[2] - a[2]:+.2f}")
st, ma, ri = m.BODIES["average, 1.75 m"]
for name, lo, hi in (("low", -40, -15), ("middle", -15, 5), ("top", 5, 30)):
    ths = np.arange(lo, hi + 0.01, 1.0)
    up = np.mean([needs(st, ma, ri, th, m.P_JOB, -6.0)[0] for th in ths])
    dn = np.mean([needs(st, ma, ri, th, m.P_JOB, +6.0)[0] for th in ths])
    up5 = np.mean([needs(st, ma, ri, th, m.P_JOB, -5.0)[0] for th in ths])
    dn5 = np.mean([needs(st, ma, ri, th, m.P_JOB, +5.0)[0] for th in ths])
    print(f"   deltoid, {name:6s}: up stroke {up:.1f}, down stroke {dn:.1f} Nm; their difference {up - dn:+.1f} -> {up5 - dn5:+.1f} with the stroke help")

print()
print("2. The places with the stroke's own timing (a sine stroke dwells at its ends), average body")
tt = np.linspace(0.0, 1.0, 20001)
theta = -5.0 - 35.0 * np.cos(2 * np.pi * tt)
for name, lo, hi in (("low, below -15", -40.01, -15), ("middle, -15 to +5", -15, 5), ("top, above +5", 5, 30.01)):
    ths = theta[(theta >= lo) & (theta < hi)]
    rows = {}
    for u in (0.0, 1 / 3, 1.0):
        r = np.array([m.joint_needs(st, ma, ri, th, m.P_JOB * (1 - u))[:2] for th in ths[::10]])
        rows[u] = (np.clip(r[:, 0], 0, None).mean(), np.clip(r[:, 1], 0, None).mean(), np.clip(-r[:, 1], 0, None).mean())
    o, a3, f = rows[0.0], rows[1 / 3], rows[1.0]
    print(f"   {name:18s} share of the strip's time {len(ths) / len(theta):.2f}; deltoid {a3[0] - o[0]:+.1f} | {f[0] - o[0]:+.1f} ({o[0]:.1f}) = "
          f"{100 * (1 - a3[0] / o[0]):.0f} % | {100 * (1 - f[0] / o[0]):.0f} %;  biceps {a3[1] - o[1]:+.1f} | {f[1] - o[1]:+.1f} ({o[1]:.1f});  "
          f"triceps {a3[2] - o[2]:+.1f} | {f[2] - o[2]:+.1f} ({o[2]:.1f})")


def ci(v):
    a, b = v[:, :6], v[:, 6:]
    est = (a.mean(1) + b.mean(1)) / 2
    s2 = (((a - a.mean(1, keepdims=True)) ** 2).sum(1) + ((b - b.mean(1, keepdims=True)) ** 2).sum(1)) / 10
    hw = T12 * np.sqrt(s2) / np.sqrt(12)
    return est, est - hw, est + hw


N = 100000
print()
print("3. Chance that 'a fall is shown' (the whole interval of R under 1), twelve people")
for sd in (0.15, 0.20, 0.30):
    out = []
    for saving in (0.10, 0.15, 0.19, 0.22, 0.30):
        d = rng.normal(np.log(1 - saving), sd, (N, 12))
        e, lo, hi = ci(d)
        out.append(f"{saving:.0%}: {(hi < 0).mean():.2f}")
    print(f"   spread {sd:.2f}:  " + "   ".join(out))

print()
print("4. Chance that low-against-top reads 'as predicted' (the whole interval of LT under zero)")
for sd in (0.2, 0.3, 0.4, 0.6):
    out = []
    for lt in (-0.26, -0.15):
        d = rng.normal(lt, sd, (N, 12))
        e, lo, hi = ci(d)
        out.append(f"LT {lt:+.2f}: {(hi < 0).mean():.2f}")
    print(f"   spread of LT between people {sd:.1f}:  " + "   ".join(out))

print()
print("5. 'Does not contradict the press' when the saving has nothing to do with the uptake")
print("   (uptake: mean 0.40, spread 0.25 between people; spread of the deltoid's log ratio 0.20)")
for saving in (-0.10, 0.0, 0.05, 0.10, 0.20, 0.30, 0.40, 0.50):
    U = rng.normal(0.40, 0.25, (N, 12))
    d = rng.normal(np.log(1 - saving), 0.20, (N, 12))
    eu, ul, uh = ci(U)
    ed, dl, dh = ci(d)
    s_lo, s_hi = 1 - np.exp(dh), 1 - np.exp(dl)
    b_lo = np.where(ul >= 0, ul * 0.31, ul * 0.67)
    b_hi = np.where(uh >= 0, uh * 0.67, uh * 0.31)
    smaller = s_hi < b_lo
    larger = s_lo > b_hi
    overlap = ~smaller & ~larger
    shown = ul > 0
    print(f"   true saving {saving:+.0%}: not contradicted {(overlap & shown).mean():.2f}, smaller {smaller.mean():.2f}, "
          f"larger {larger.mean():.2f}, cannot tell (no uptake shown) {(overlap & ~shown).mean():.2f}")
