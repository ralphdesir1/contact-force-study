# Made-up numbers only: how often each moved reading comes out with twelve people (six and six), for the
# per-person line w_i = x_i - 0.20 S_i (plan 6.5). No study file is read.
# Run: python checks/sim_moved_reading.py
#
# One muscle: the two conditions of 6.5 for a single elbow muscle.
# Both muscles: "not moved" needs the biceps AND the triceps (same spread, drawn apart); a rise needs either one.
# Biceps both ways: the reading "as predicted" of 6.3 (smaller than the line in both directions).
import numpy as np

rng = np.random.default_rng(20261119)
T = 2.228   # t(0.975; 10)
N = 200000


def ci(v):
    """v: (N, 12), two halves of six. Estimate = mean of the halves' means; spread pooled within the halves (9.2)."""
    a, b = v[:, :6], v[:, 6:]
    est = (a.mean(1) + b.mean(1)) / 2
    s2 = (((a - a.mean(1, keepdims=True)) ** 2).sum(1) + ((b - b.mean(1, keepdims=True)) ** 2).sum(1)) / 10
    hw = T * np.sqrt(s2) / np.sqrt(12)
    return est, est - hw, est + hw


print("deltoid level S (mean), its spread between people (share), spread of an elbow muscle's change x (points),")
print("true rise (in units of the line 0.20 S)")
for Smean in (5.5, 10.0):
    for sdS in (0.5,):
        for sdx in (0.5, 1.0, 1.5, 2.0):
            for rise in (0.0, 1.0):
                sig = np.sqrt(np.log(1 + sdS ** 2))
                mu = np.log(Smean) - sig ** 2 / 2
                S = rng.lognormal(mu, sig, (N, 12))
                res = []
                for _ in range(2):                       # two elbow muscles, drawn apart
                    x = rng.normal(rise * 0.2 * Smean, sdx, (N, 12))
                    ew, lw, uw = ci(x - 0.2 * S)
                    ev, lv, uv = ci(x + 0.2 * S)
                    ex, lx, ux = ci(x)
                    res.append(dict(notm=uw < 0, rise=(lx > 0) & (ew >= 0), both_ways=(uw < 0) & (lv > 0)))
                one_not = res[0]["notm"].mean()
                both_not = (res[0]["notm"] & res[1]["notm"]).mean()
                one_rise = res[0]["rise"].mean()
                either_rise = (res[0]["rise"] | res[1]["rise"]).mean()
                print(f"S {Smean:4.1f} sdS {sdS:.1f} sdx {sdx:.1f} rise {rise:.0f}: "
                      f"one muscle: line ruled out {one_not:.2f}, rise at the line or more {one_rise:.2f} | "
                      f"both muscles: not moved {both_not:.2f}, a rise in either {either_rise:.2f} | "
                      f"biceps 'as predicted' (both ways) {res[0]['both_ways'].mean():.2f}")
