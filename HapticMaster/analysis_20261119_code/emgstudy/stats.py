"""Statistics (plan section 9). The unit is the person (9.1).

9.2, for a per-person number d_i with the two order halves (off-first, on-first):

    D = ( mean of d_i in the off-first half + mean of d_i in the on-first half ) / 2
    95 % interval:  D +/- t_95 x s x sqrt(1/n1 + 1/n2) / 2

    s     the spread of d_i between people, around each half's own mean, pooled over the two halves
    t_95  the factor for n1 + n2 - 2 degrees of freedom (2.228 for twelve people)
"""
from __future__ import annotations

from functools import lru_cache
from itertools import combinations

import numpy as np
from scipy import optimize
from scipy import stats as st

from . import settings as S

NAN = float("nan")


def estimate(first_half, second_half, confidence=S.CONFIDENCE):
    """9.2. first_half, second_half: the per-person numbers of the off-first and the on-first half (NaN values are left
    out). Returns {"est", "lo", "hi", "s", "se", "n1", "n2", "df", "t", "p"}; p is the two-sided p-value of the estimate
    against zero with the same t factor (9.4). Without two people more than halves there is no interval (NaN)."""
    a = np.asarray([v for v in first_half if v is not None and np.isfinite(v)], float)
    b = np.asarray([v for v in second_half if v is not None and np.isfinite(v)], float)
    n1, n2 = len(a), len(b)
    out = {"est": NAN, "lo": NAN, "hi": NAN, "s": NAN, "se": NAN, "n1": n1, "n2": n2, "df": n1 + n2 - 2, "t": NAN, "p": NAN}
    if n1 == 0 or n2 == 0:
        return out
    D = (a.mean() + b.mean()) / 2.0
    out["est"] = float(D)
    df = n1 + n2 - 2
    if df < 1:
        return out
    s = np.sqrt((((a - a.mean()) ** 2).sum() + ((b - b.mean()) ** 2).sum()) / df)
    se = s * np.sqrt(1.0 / n1 + 1.0 / n2) / 2.0
    t = st.t.ppf(0.5 + confidence / 2.0, df)
    out.update(s=float(s), se=float(se), t=float(t), lo=float(D - t * se), hi=float(D + t * se),
               p=float(2 * st.t.sf(abs(D) / se, df)) if se > 0 else NAN)
    return out


def as_ratio(e):
    """A log-scale estimate as a ratio: R = exp(D), the interval's two ends likewise."""
    return {**e, "est": float(np.exp(e["est"])), "lo": float(np.exp(e["lo"])), "hi": float(np.exp(e["hi"]))}


def plain_interval(values, confidence=S.CONFIDENCE):
    """9.6: mean +/- t x spread / sqrt(n) over the people of one half (2.571 for six people)."""
    v = np.asarray([x for x in values if x is not None and np.isfinite(x)], float)
    n = len(v)
    out = {"est": NAN, "lo": NAN, "hi": NAN, "n": n}
    if n == 0:
        return out
    out["est"] = float(v.mean())
    if n >= 2:
        h = st.t.ppf(0.5 + confidence / 2.0, n - 1) * v.std(ddof=1) / np.sqrt(n)
        out.update(lo=float(v.mean() - h), hi=float(v.mean() + h))
    return out


# ---- 9.8 m: without the bell curve --------------------------------------------------------------------------------

@lru_cache(maxsize=64)
def rank_sum_tail(n1, n2):
    """P(U <= k) for k = 0, 1, ... under no difference, by full count of the splits (exact)."""
    counts = {}
    total = 0
    for comb in combinations(range(n1 + n2), n1):
        u = sum(r - i for i, r in enumerate(comb))
        counts[u] = counts.get(u, 0) + 1
        total += 1
    cum, tail = 0, []
    for u in range(n1 * n2 + 1):
        cum += counts.get(u, 0)
        tail.append(cum / total)
    return tuple(tail)


def rank_estimate(first_half, second_half, confidence=S.CONFIDENCE):
    """9.8 m. The estimate is the middle value of the n1 x n2 averages (d_i + d_j) / 2, person i from the off-first half
    and person j from the on-first half. Its interval runs from the k-th smallest to the k-th largest of them, k the
    largest rank whose exact coverage is still the confidence or more (six and six: k = 6, 95.9 %). When even k = 1
    covers less, k = 1 is used and the coverage is stated."""
    a = np.asarray([v for v in first_half if v is not None and np.isfinite(v)], float)
    b = np.asarray([v for v in second_half if v is not None and np.isfinite(v)], float)
    n1, n2 = len(a), len(b)
    out = {"est": NAN, "lo": NAN, "hi": NAN, "n1": n1, "n2": n2, "rank": None, "coverage": NAN}
    if n1 == 0 or n2 == 0:
        return out
    av = np.sort(((a[:, None] + b[None, :]) / 2.0).ravel())
    out["est"] = float(np.median(av))
    tail = rank_sum_tail(n1, n2)
    k = 1
    while k < len(av) // 2 and 1 - 2 * tail[k] >= confidence:     # rank k + 1 leaves P(U <= k) on each side
        k += 1
    out.update(rank=k, coverage=float(1 - 2 * tail[k - 1]), lo=float(av[k - 1]), hi=float(av[-k]))
    return out


# ---- 9.8 h: a model on single rounds ------------------------------------------------------------------------------

def mixed_model(y, person, X, slope, names, n_people_df=None):
    """9.8 h, fitted by restricted maximum likelihood.

        y_ir = X_ir . beta + u_i + v_i x slope_ir + e_ir
        u_i ~ N(0, s_u^2)   a person's own level
        v_i ~ N(0, s_v^2)   a person's own help effect, independent of u_i
        e_ir ~ N(0, s^2)

    y: one value per round (the log of the round's mean activity); person: the person of each round; X: the fixed terms
    (n x p); slope: the help setting of each round (0 or 1); names: the fixed terms' names.
    Returns {"beta": {name: value}, "se": {name: value}, "s_u", "s_v", "s", "n", "people"}; the interval of a term uses
    the t factor of the main analysis, with people - 2 degrees of freedom (2.228 for twelve)."""
    y, X, slope = np.asarray(y, float), np.asarray(X, float), np.asarray(slope, float)
    ids = sorted(set(person))
    groups = [np.flatnonzero(np.asarray(person) == i) for i in ids]
    n, p = X.shape

    def pieces(theta):
        tu, tv = theta
        xvx, xvy, yvy, logdet = np.zeros((p, p)), np.zeros(p), 0.0, 0.0
        for g in groups:
            sg = slope[g]
            V = np.eye(len(g)) + tu * np.ones((len(g), len(g))) + tv * np.outer(sg, sg)
            Vi = np.linalg.inv(V)
            logdet += np.linalg.slogdet(V)[1]
            xvx += X[g].T @ Vi @ X[g]
            xvy += X[g].T @ Vi @ y[g]
            yvy += y[g] @ Vi @ y[g]
        return xvx, xvy, yvy, logdet

    def criterion(theta):
        theta = np.maximum(theta, 0.0)
        xvx, xvy, yvy, logdet = pieces(theta)
        sign, ld_xvx = np.linalg.slogdet(xvx)
        if sign <= 0:
            return 1e12
        beta = np.linalg.solve(xvx, xvy)
        rss = yvy - xvy @ beta
        if rss <= 0:
            return 1e12
        return (n - p) * np.log(rss / (n - p)) + logdet + ld_xvx

    best = None
    for start in ((1.0, 0.1), (0.1, 0.01), (5.0, 1.0), (0.0, 0.0)):
        r = optimize.minimize(criterion, start, method="L-BFGS-B", bounds=((0.0, None), (0.0, None)))
        if best is None or r.fun < best.fun:
            best = r
    theta = np.maximum(best.x, 0.0)
    xvx, xvy, yvy, _ld = pieces(theta)
    beta = np.linalg.solve(xvx, xvy)
    s2 = float((yvy - xvy @ beta) / (n - p))
    cov = s2 * np.linalg.inv(xvx)
    df = (n_people_df if n_people_df is not None else len(ids)) - 2
    t = float(st.t.ppf(0.5 + S.CONFIDENCE / 2.0, df)) if df >= 1 else NAN
    return {"beta": dict(zip(names, beta.tolist())), "se": dict(zip(names, np.sqrt(np.diag(cov)).tolist())),
            "s_u": float(np.sqrt(theta[0] * s2)), "s_v": float(np.sqrt(theta[1] * s2)), "s": float(np.sqrt(s2)),
            "n": int(n), "people": len(ids), "t": t}
