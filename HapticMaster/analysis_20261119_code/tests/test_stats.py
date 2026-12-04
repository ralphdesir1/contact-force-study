"""Plan 9.2, 9.4, 9.6, 9.8 h and m: the estimate and its interval against cases worked by hand."""
import math

import numpy as np
import pytest

from emgstudy import stats


def by_hand(a, b, t):
    """9.2 written out: D, and the half-width t x s x sqrt(1/n1 + 1/n2) / 2."""
    a, b = np.array(a, float), np.array(b, float)
    D = (a.mean() + b.mean()) / 2
    s = math.sqrt((((a - a.mean()) ** 2).sum() + ((b - b.mean()) ** 2).sum()) / (len(a) + len(b) - 2))
    return D, t * s * math.sqrt(1 / len(a) + 1 / len(b)) / 2, s


SIX_A = [-0.30, -0.10, -0.20, -0.25, -0.15, -0.20]      # mean -0.20
SIX_B = [-0.40, -0.20, -0.30, -0.35, -0.25, -0.30]      # mean -0.30


def test_six_and_six_worked_by_hand():
    e = stats.estimate(SIX_A, SIX_B)
    D, half, s = by_hand(SIX_A, SIX_B, 2.228)
    assert e["est"] == pytest.approx(-0.25)
    assert e["s"] == pytest.approx(s)
    assert e["t"] == pytest.approx(2.228, abs=5e-4)
    assert (e["hi"] - e["lo"]) / 2 == pytest.approx(2.228 * s / math.sqrt(12), rel=3e-4)      # the plan's own form
    assert (e["n1"], e["n2"], e["df"]) == (6, 6, 10)


def test_six_and_five_worked_by_hand():
    e = stats.estimate(SIX_A, SIX_B[:5])
    D, half, s = by_hand(SIX_A, SIX_B[:5], 2.262)
    assert e["est"] == pytest.approx(D)
    assert e["t"] == pytest.approx(2.262, abs=5e-4)
    assert (e["hi"] - e["lo"]) / 2 == pytest.approx(2.262 * s * 0.303, rel=2e-3)             # the plan: 2.262 x s x 0.303
    assert e["df"] == 9


def test_four_and_four_worked_by_hand():
    e = stats.estimate(SIX_A[:4], SIX_B[:4])
    D, half, s = by_hand(SIX_A[:4], SIX_B[:4], 2.447)
    assert e["est"] == pytest.approx(D)
    assert e["t"] == pytest.approx(2.447, abs=5e-4)
    assert (e["hi"] - e["lo"]) / 2 == pytest.approx(2.447 * s / math.sqrt(8), rel=3e-4)
    assert e["df"] == 6


def test_missing_values_and_small_halves():
    e = stats.estimate([0.1, float("nan"), None, 0.3], [0.2])
    assert (e["n1"], e["n2"]) == (2, 1) and e["df"] == 1 and math.isfinite(e["lo"])
    e = stats.estimate([0.1], [0.3])
    assert e["est"] == pytest.approx(0.2) and math.isnan(e["lo"])           # no interval without spare people
    assert math.isnan(stats.estimate([], [0.3])["est"])


def test_the_place_in_the_session_drops_out():
    """9.2: an effect of the place in the session, the same in both halves, is removed by averaging the halves.
    Off-first people: on sits in the middle groups; on-first people: on sits in the outer groups."""
    rng = np.random.default_rng(1)
    place = np.array([0.00, 0.08, 0.11, 0.20])              # any shape, on the log scale
    help_effect = -0.22

    def person(order):
        base = rng.normal(1.6, 0.3)
        lv = np.exp(base + place + help_effect * np.array([c == "B" for c in order]))
        on = np.array([c == "B" for c in order])
        return math.log(lv[on].mean() / lv[~on].mean())

    e = stats.estimate([person("ABBA") for _ in range(6)], [person("BAAB") for _ in range(6)])
    assert e["est"] == pytest.approx(help_effect, abs=1e-12)


def test_p_value_is_the_two_sided_t_test():
    from scipy import stats as st
    e = stats.estimate(SIX_A, SIX_B)
    assert e["p"] == pytest.approx(2 * st.t.sf(abs(e["est"]) / e["se"], 10))
    r = stats.as_ratio(e)
    assert r["est"] == pytest.approx(math.exp(-0.25)) and r["lo"] < r["est"] < r["hi"]


def test_plain_interval_of_one_half():
    v = [1.0, 1.2, 0.9, 1.1, 1.05, 0.95]
    e = stats.plain_interval(v)
    assert (e["hi"] - e["lo"]) / 2 == pytest.approx(2.571 * np.std(v, ddof=1) / math.sqrt(6), rel=3e-4)      # 9.6


def test_rank_estimate_six_and_six():
    """9.8 m: the 6th smallest to the 6th largest of the 36 averages, exact coverage 95.9 %."""
    e = stats.rank_estimate(SIX_A, SIX_B)
    av = np.sort([(a + b) / 2 for a in SIX_A for b in SIX_B])
    assert e["rank"] == 6 and e["coverage"] == pytest.approx(1 - 2 * 19 / 924)
    assert e["est"] == pytest.approx(np.median(av)) and e["lo"] == pytest.approx(av[5]) and e["hi"] == pytest.approx(av[-6])


def test_rank_estimate_fewer_people():
    e = stats.rank_estimate(SIX_A, SIX_B[:5])
    assert e["rank"] == 4 and e["coverage"] == pytest.approx(1 - 2 * 7 / 462)
    e = stats.rank_estimate(SIX_A[:4], SIX_B[:4])
    assert e["rank"] == 1 and e["coverage"] == pytest.approx(1 - 2 / 70)


def _rounds(n_people, rng, beta_help=-0.2, s_u=0.3, s_v=0.1, s=0.05):
    y, person, X, slope = [], [], [], []
    for i in range(n_people):
        order = "ABBA" if i % 2 == 0 else "BAAB"
        u, v = rng.normal(0, s_u), rng.normal(0, s_v)
        for g, c in enumerate(order):
            for r in (0, 1):
                on = float(c == "B")
                y.append(1.0 + (beta_help + v) * on + 0.03 * g + u + rng.normal(0, s))
                person.append(i)
                X.append([1.0, on, float(g == 1), float(g == 2), float(g == 3)])
                slope.append(on)
    return np.array(y), person, np.array(X), np.array(slope)


def test_mixed_model_finds_the_planted_numbers():
    y, person, X, slope = _rounds(300, np.random.default_rng(3))
    m = stats.mixed_model(y, person, X, slope, ["level", "help", "g2", "g3", "g4"])
    assert m["beta"]["help"] == pytest.approx(-0.2, abs=0.02)
    assert m["s_u"] == pytest.approx(0.3, abs=0.04) and m["s_v"] == pytest.approx(0.1, abs=0.02)
    assert m["s"] == pytest.approx(0.05, abs=0.005)


def test_mixed_model_equals_the_plain_estimate_when_all_rounds_are_there():
    """With every round present and the groups in the model, the help effect of the model is the estimate of 9.2 made on
    each person's mean over rounds (here on the log values themselves)."""
    y, person, X, slope = _rounds(12, np.random.default_rng(5))
    m = stats.mixed_model(y, person, X, slope, ["level", "help", "g2", "g3", "g4"])
    d = []
    for i in range(12):
        mine = np.array(person) == i
        d.append(y[mine & (slope == 1)].mean() - y[mine & (slope == 0)].mean())
    e = stats.estimate(d[0::2], d[1::2])
    assert m["beta"]["help"] == pytest.approx(e["est"], abs=1e-6)
    assert m["t"] == pytest.approx(2.228, abs=5e-4)
