"""P07's deltoid electrode (plan 4.5, 13.1; answered by Ralph, final in settings.py), coded with both branches. Motor
noise (4.8): no label on any number. Also the doubted maximum (4.5) and the per-person numbers on hand-made people."""
import math

import numpy as np
import pytest

from emgstudy import report, study
from emgstudy import settings as S


def person(code="T01", half="off_first", off=100.0, on=75.0, mvc=2000.0, floor=0.0, biceps=(50.0, 50.0)):
    """A hand-made person: four groups of two main rounds, every envelope value the same within a round."""
    order = "ABBA" if half == "off_first" else "BAAB"
    rounds = []
    for g, c in enumerate(order, start=1):
        for k in (1, 2):
            help_on = c == "B"
            n = 100
            arr = {"env_deltoid": np.full(n, on if help_on else off, np.float32), "env_biceps": np.full(n, biceps[1] if help_on else biceps[0], np.float32),
                   "env_triceps": np.full(n, 12.0, np.float32), "v_on_pipe": np.ones(n, bool), "v_phase": np.full(n, 5, np.int8),
                   "v_N": np.full(n, 15.0, np.float32), "v_theta": np.zeros(n, np.float32), "v_y": np.zeros(n, np.float32),
                   "v_dir": np.ones(n, np.int8), "v_reached": np.zeros(n, bool)}
            facts = {"kind": "main", "help": help_on, "group": g, "in_group": k, "after_switch": k == 1, "tech": {"failure": [], "fs": 2000.0},
                     "checks": {"dose": 1.0, "hand_press": 6.0 if help_on else 15.0}, "place": {}, "name": "%s_main_%d_%d" % (code, g, k), "nr": 7 + 2 * (g - 1) + k,
                     "weight_N": 0.0}
            rounds.append((facts, arr))
    levels = {"floor": {m: floor for m in S.MUSCLES}, "mvc": {m: {"main": mvc, "own_test": mvc * 0.9, "mean_of_test": mvc * 0.8} for m in S.MUSCLES}}
    return {"session": {"code": code, "half": half}, "levels": levels, "rounds": rounds}


def test_numbers_of_one_person():
    n = study.numbers(person(), "deltoid", study.opts())
    assert n["ratio"] == pytest.approx(0.75) and n["d"] == pytest.approx(math.log(0.75))
    assert n["A_off"] == pytest.approx(5.0) and n["A_on"] == pytest.approx(3.75) and n["x"] == pytest.approx(-1.25)
    # the floor is removed from every value: sqrt(100^2 - 60^2) = 80, sqrt(75^2 - 60^2) = 45
    n = study.numbers(person(floor=60.0), "deltoid", study.opts())
    assert n["A_off_uv"] == pytest.approx(80.0) and n["A_on_uv"] == pytest.approx(45.0)
    assert study.numbers(person(floor=60.0), "deltoid", study.opts(floor=False))["ratio"] == pytest.approx(0.75)      # 9.8 d
    assert study.numbers(person(), "deltoid", study.opts(mvc="own_test"))["A_off"] == pytest.approx(100 * 100 / 1800)  # 9.8 e
    assert study.numbers(person(), "deltoid", study.opts(mvc="own_test"))["ratio"] == pytest.approx(0.75)             # the ratio is not touched


def test_p07_branches(monkeypatch):
    """4.5: if the same electrode was not clipped back, or it is not known, P07's deltoid enters the ratio and is left
    out of every deltoid number in points and of the moved line. If it was, P07 enters as everyone."""
    p07 = person("P07")
    for answer in ("unknown", "no"):
        monkeypatch.setattr(S, "P07_SAME_ELECTRODE", answer)
        n = study.numbers(p07, "deltoid", study.opts())
        assert n["ratio"] == pytest.approx(0.75) and math.isnan(n["x"]) and math.isnan(n["A_off"])
        assert math.isfinite(study.numbers(p07, "biceps", study.opts())["x"])            # the other muscles are not touched
        assert math.isfinite(study.numbers(person("P06"), "deltoid", study.opts())["x"])  # nor is anyone else
        assert math.isfinite(study.numbers(p07, "deltoid", study.opts(p07="as_everyone"))["x"])      # 9.8 i
    monkeypatch.setattr(S, "P07_SAME_ELECTRODE", "yes")
    assert study.numbers(p07, "deltoid", study.opts())["x"] == pytest.approx(-1.25)


def test_p07_is_left_out_of_the_moved_line_and_stays_in_the_ratio(monkeypatch):
    monkeypatch.setattr(S, "P07_SAME_ELECTRODE", "unknown")
    people = [person("P%02d" % i, "off_first" if i % 2 else "on_first", off=100 + i, on=75 + i) for i in range(1, 13)]
    three = study.three_numbers(people)
    assert three["muscles"]["deltoid"]["log_ratio"]["n1"] + three["muscles"]["deltoid"]["log_ratio"]["n2"] == 12      # the ratio: all twelve
    assert three["muscles"]["deltoid"]["n_points"] == 11                                                              # points: without P07
    assert three["lines"]["biceps"]["n"] == 11 and three["lines"]["biceps"]["left_out"] == ["P07"]                    # no S_i for P07
    monkeypatch.setattr(S, "P07_SAME_ELECTRODE", "yes")
    assert study.three_numbers(people)["lines"]["biceps"]["n"] == 12


def test_a_doubted_maximum_is_treated_like_p07(monkeypatch):
    """4.5: the maximum is doubted when the envelope of a main or weight round passes 100 % of it."""
    p = person(off=100.0, mvc=90.0)
    assert study.doubted(p, "deltoid") and not study.doubted(p, "triceps")
    n = study.numbers(p, "deltoid", study.opts())
    assert math.isnan(n["x"]) and n["ratio"] == pytest.approx(0.75)
    assert not study.doubted(person(off=100.0, mvc=101.0), "deltoid")


def test_motor_noise_puts_no_label_on_a_triceps_number():
    """4.8, 13.1: motor noise was not checked; the data are taken as they are. The triceps' word is 6.3's own, and the
    limit is named once, in one fixed line of the muscles' page."""
    people = [person("T%02d" % i, "off_first" if i % 2 else "on_first", off=100 + i, on=75 + i) for i in range(1, 13)]
    three = study.three_numbers(people)
    tri = [r for r in report.three_table("t", "t", three).rows if r[0] == "triceps"][0]
    assert tri[-1] in ("a rise is shown", "no rise shown") and tri[-1] == three["readings"]["triceps"]
    assert "not checked" in report.MOTOR_NOISE_LIMIT and "taken as they are" in report.MOTOR_NOISE_LIMIT


def test_sensitivity_selections():
    p = person()
    f, a = p["rounds"][0]                       # a help-off round
    a["v_N"][:40] = 11.0                        # 40 values with the contact force outside 15 +/- 1.2 N
    a["v_on_pipe"][90:] = False                 # 10 values off the pipe
    assert study.selection(f, a, study.opts()).sum() == 90                           # 4.7
    assert study.selection(f, a, study.opts(select="all_time")).sum() == 100         # 9.8 l
    assert study.selection(f, a, study.opts(select="force_window")).sum() == 50      # 9.8 k: help off only
    f_on, a_on = p["rounds"][2]
    a_on["v_N"][:40] = 11.0
    assert study.selection(f_on, a_on, study.opts(select="force_window")).sum() == 100
    assert [study.keep_round(f, study.opts(rounds="second")) for f, _a in p["rounds"]] == [False, True] * 4      # 9.8 c
    f_on["checks"]["dose"] = 0.7
    assert not study.keep_round(f_on, study.opts(rounds="dose80")) and study.keep_round(f, study.opts(rounds="dose80"))
