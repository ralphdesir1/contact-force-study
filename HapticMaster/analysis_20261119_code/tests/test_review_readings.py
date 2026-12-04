"""How the numbers reach the reading rules: the cases the freeze review found without a made-up test that would fail if
the rule were coded wrongly (analysis_20261115_plan/checks/FREEZE_REVIEW_code_readings_2026-11-19.md, B1, B3 a to h,
C13). Hand-made people and hand-made robot logs only."""
import math

import numpy as np
import pytest

import fake
from test_checks import rnd
from emgstudy import checks, parts, readings as rd, report, robot, sens, study
from emgstudy import settings as S


def make_person(code, half="off_first", main=None, weight=None, mvc=2000.0, floor=0.0, hand=(15.0, 6.0), n=100,
                group_factor=None, jitter=0.0):
    """A hand-made person: four groups of two main rounds, and with `weight` one weight round per group letter.
    main, weight: {muscle: (help off, help on)} in microvolt, the same for every value of a round (a muscle left out
    sits at 12 microvolt). group_factor: {group: factor on that group's levels}. jitter: a small made-up scatter
    between rounds."""
    order = "ABBA" if half == "off_first" else "BAAB"
    made = []

    def one(kind, help_on, group, k, levels, nr):
        f = (group_factor or {}).get(group, 1.0) * (1.0 + jitter * ((nr * 7) % 5 - 2))
        arr = {"env_" + m: np.full(n, f * levels.get(m, (12.0, 12.0))[1 if help_on else 0]) for m in S.MUSCLES}
        arr.update(v_on_pipe=np.ones(n, bool), v_phase=np.full(n, 5, np.int8), v_N=np.full(n, 15.0), v_theta=np.zeros(n),
                   v_y=np.zeros(n), v_dir=np.ones(n, np.int8), v_reached=np.zeros(n, bool))
        facts = {"kind": kind, "help": help_on, "group": group, "in_group": k, "after_switch": k == 1,
                 "tech": {"failure": [], "fs": 2000.0}, "checks": {"dose": 1.0, "hand_press": hand[1] if help_on else hand[0]},
                 "place": {}, "name": "%s_%02d_%s" % (code, nr, kind), "nr": nr, "weight_N": S.W_TOOL if kind == "weight" else 0.0}
        made.append((facts, arr))

    nr = 8
    for g, c in enumerate(order, start=1):
        for k in (1, 2):
            one("main", c == "B", g, k, main or {}, nr)
            nr += 1
    if weight is not None:
        for g, c in enumerate(order, start=1):
            one("weight", c == "B", None, 1, weight, 16 + g)
    levels = {"floor": {m: floor for m in S.MUSCLES}, "mvc": {m: {"main": mvc, "own_test": mvc, "mean_of_test": mvc} for m in S.MUSCLES}}
    return {"session": {"code": code, "half": half}, "levels": levels, "rounds": made}


def twelve(main, weight=None, prefix="T", **kw):
    """Twelve hand-made people, six in each order half; person i has every level (1 + i / 100) times the given one."""
    people = []
    for i in range(12):
        k = 1.0 + 0.01 * i
        scale = lambda lv: None if lv is None else {m: (a * k, b * k) for m, (a, b) in lv.items()}      # noqa: E731
        people.append(make_person("%s%02d" % (prefix, i + 1), "off_first" if i % 2 == 0 else "on_first", scale(main), scale(weight), **kw))
    return people


K = 1.055          # the 9.2 estimate of the factors 1.00 to 1.11: the mean of the two halves' means (1.05 and 1.06)
LIGHT = {"deltoid": (100.0, 75.0), "biceps": (50.0, 50.0)}                 # the shoulder at 5 % of maximum with the help off
HEAVY = {"deltoid": (300.0, 240.0), "biceps": (100.0, 138.0)}              # at 15 %; the biceps rises by 1.9 points


# ---- section 7: the weight block ----------------------------------------------------------------------------------

def test_prediction_3_uses_the_shoulder_level_with_the_heavy_tool():
    """7.2: the moved rule with S_heavy,i in the place of S_i. The line is 0.20 x 15 = 3.0 points, so a rise of 1.9
    points reads "not moved"; with the light tool's level (line 1.0) the same rise would read "moved"."""
    people = twelve(LIGHT, HEAVY)
    w = parts.weight_block(people)
    assert w["prediction1"]["reading"] == rd.FALL
    e = w["prediction3"]["elbow"]["biceps"]
    assert e["line"] == pytest.approx(3.0 * K) and e["x"]["est"] == pytest.approx(1.9 * K) and e["n"] == 12
    assert w["prediction3"]["reading"] == rd.NOT_MOVED and w["prediction3"]["muscles"] == []
    wrong = study.three_numbers(people, kind="weight", line_share=S.MOVED_SHARE * 5.0 / 15.0)      # what S_light would give
    assert wrong["readings"]["moved"] == rd.MOVED
    # 7.1 reads the deltoid and the biceps; the triceps gets no word. 7.2's table carries the deltoid's word only (B1)
    assert w["known_load"]["triceps"]["reading"] is None and w["known_load"]["deltoid"]["reading"] == "seen" and w["seen"] is True
    rows = {r[0]: r for r in report.three_table("s", "t", w["block"], with_reading="deltoid").rows}
    assert rows["deltoid"][10] == rd.FALL and rows["deltoid"][9] is not None
    assert (rows["biceps"][9], rows["biceps"][10], rows["triceps"][9], rows["triceps"][10]) == (None, None, None, None)


def test_prediction_2_takes_its_line_from_the_light_tool():
    """7.2: y_i = the saving in points with the heavy tool minus the saving with the light one, against 0.20 S_i of the
    main help-off rounds. y = 3.0 - 1.25 = 1.75 points against a line of 1.0: "not as predicted". The heavy tool's
    level would put the line at 3.0 and read "as predicted"."""
    w = parts.weight_block(twelve(LIGHT, HEAVY))
    assert w["prediction2"]["y"]["est"] == pytest.approx(1.75 * K) and w["prediction2"]["n"] == 12
    assert w["prediction2"]["reading"] == rd.NOT_AS_PREDICTED
    assert w["percent_factor"]["T01"] == pytest.approx(100.0 / 300.0)
    assert w["uptake_heavy"]["U"]["est"] == pytest.approx(1 - 6.0 / 15.0)


# ---- 5.8, 6.8 a group of people; 9.3 a ratio that is not defined --------------------------------------------------

def test_a_group_with_a_thin_half_is_listed_without_estimate_interval_or_reading():
    people = [make_person("T%02d" % i, "off_first" if i <= 3 else "on_first", {"deltoid": (100.0 + i, 75.0)}) for i in range(1, 5)]
    group = study.numbers_for(people, lambda p: True)                # three people in one half, one in the other
    assert group["listed_without_interval"] is True and group["people"] == ["T01", "T02", "T03", "T04"]
    t = report.group_table("m_x", "fixed title", group, "nobody is in this group")
    assert t.title == "fixed title" and "listed per person" in t.note
    for row in t.rows:
        assert row[1:4] == [None] * 3 and row[5:8] == [None] * 3 and row[9] is None and row[10] is None
        assert row[4] == 4 and row[8] == 4                           # the counts stay
    people.append(make_person("T05", "on_first", {"deltoid": (105.0, 75.0)}))
    t = report.group_table("m_x", "fixed title", study.numbers_for(people, lambda p: True), "nobody is in this group")
    row = [r for r in t.rows if r[0] == "deltoid"][0]
    assert math.isfinite(row[1]) and math.isfinite(row[2]) and row[9] is None and row[10] is None      # numbers beside: no reading
    t = report.group_table("m_x", "fixed title", study.numbers_for(people, lambda p: False), "nobody is in this group")
    assert t.rows == [] and t.note == "nobody is in this group" and t.by_setting      # always a table, also when empty


def test_a_ratio_is_not_defined_when_one_persons_level_is_zero_after_the_floor():
    """9.3: a muscle's ratio is printed only when every person's A_off and A_on are above zero after the floor is
    removed. The points and the reading are still made on all twelve."""
    people = twelve({"deltoid": (100.0, 75.0)}, floor=10.0)
    people[3] = make_person("T04", "on_first", {"deltoid": (103.0, 77.0), "triceps": (12.0, 9.0)}, floor=10.0)      # under the floor
    three = study.three_numbers(people)
    tri = three["muscles"]["triceps"]
    assert tri["ratio"] is None and tri["ratio_defined"] is False and (tri["n_ratio"], tri["n_points"]) == (11, 12)
    assert three["readings"]["triceps"] == "no rise shown" and three["muscles"]["deltoid"]["ratio"] is not None
    row = [r for r in report.three_table("t", "t", three).rows if r[0] == "triceps"][0]
    assert row[1] == "not defined" and math.isfinite(row[5])


# ---- 9.6 a check that should show nothing -------------------------------------------------------------------------

def test_the_nothing_check_is_the_later_help_off_group_over_the_earlier_per_half():
    """Off-first: the help-off groups are 1 and 4; on-first: 2 and 3."""
    people = [make_person("T%02d" % i, half, {"deltoid": (100.0, 75.0)}, group_factor=gf)
              for i, (half, gf) in enumerate([("off_first", {4: 1.15}), ("on_first", {3: 1.0476})] * 6, start=1)]
    nc = study.nothing_check(people)
    a, b = nc[("off_first", "deltoid")], nc[("on_first", "deltoid")]
    assert a["ratio"]["est"] == pytest.approx(1.15) and a["points"]["est"] == pytest.approx(0.75) and a["ratio"]["n"] == 6
    assert b["ratio"]["est"] == pytest.approx(1.0476) and b["points"]["est"] == pytest.approx(100 * 4.76 / 2000.0)


# ---- 5.1, 5.3, 5.9 through the robot's own columns ----------------------------------------------------------------

@pytest.fixture(scope="module")
def log():
    cols, _f = fake.robot_table(True, rng=np.random.default_rng(2))
    return cols, int(np.flatnonzero(cols["phase"] == 5)[100])


def changed(cols, i, **values):
    c = dict(cols)
    for k, v in values.items():
        c[k] = cols[k].copy()
        c[k][i] = v
    return c


def test_the_contact_force_carries_the_damper_term_with_its_sign(log):
    """5.3, 5.9: N = k_s z - c_s (v . n), n out of the surface. Sinking at 1 cm/s with 15 N of spring force: 17.12 N."""
    cols, i = log
    n = [cols[k][i] for k in ("known_x", "known_y", "known_z")]
    sink = changed(cols, i, vel_x=-0.01 * n[0], vel_y=-0.01 * n[1], vel_z=-0.01 * n[2])
    rise = changed(cols, i, vel_x=0.01 * n[0], vel_y=0.01 * n[1], vel_z=0.01 * n[2])
    assert robot.derive(sink)["N"][i] == pytest.approx(15.0 + S.C_S * 0.01) and robot.derive(sink)["N"][i] == pytest.approx(17.12)
    assert robot.derive(rise)["N"][i] == pytest.approx(15.0 - S.C_S * 0.01)
    assert robot.derive(changed(sink, i, contact_N=0.0))["N"][i] == 0.0          # off the pipe: no contact force


def test_the_robots_press_is_taken_after_the_wall_factor(log):
    """5.9: the log holds the robot's press before the wall factor. What went out is g_wall x p_r."""
    cols, i = log
    d = robot.derive(changed(cols, i, g_wall=0.5, p_r=9.0))
    assert d["P_out"][i] == pytest.approx(4.5)
    assert abs(d["stray_along"][i]) == pytest.approx(4.5 * math.sin(math.radians(1.0)), rel=1e-3)     # the guess is 1 deg off


def test_fully_on_needs_each_of_its_five_parts(log):
    cols, i = log
    assert robot.derive(dict(cols))["H"][i]
    for key in ("touch_used", "g", "help_k", "end_ramp", "g_wall"):
        d = robot.derive(changed(cols, i, **{key: 0.0 if key == "touch_used" else 0.9985}))
        assert not d["H"][i] and d["H"][i + 1], key
        assert robot.derive(changed(cols, i, **{key: 1.0 if key == "touch_used" else S.FULL}))["H"][i], key
    fenced = dict(cols)
    fenced["g_wall"] = np.where(np.isin(cols["phase"], (4, 5)), 0.5, 1.0)      # at a wall of the box for the whole strips
    d = robot.derive(fenced)
    r = checks.dose(d, True, robot.strip_rows(d))
    assert r["dose"] == 0.0 and r["dose_fenced"] == pytest.approx(1.0)


# ---- formulas (C13) -----------------------------------------------------------------------------------------------

def test_the_uptake_and_the_push_ratio_are_ratios_of_the_means_over_the_rounds():
    on = [rnd(hand_press=3.0, c2_push=4.0), rnd(hand_press=9.0, c2_push=6.0)]
    off = [rnd(hand_press=10.0, c2_push=5.0), rnd(hand_press=20.0, c2_push=7.0)]
    p = checks.person_checks(on, off)
    assert p["U"] == pytest.approx(1 - 6.0 / 15.0)              # the mean of the two rounds' own uptakes would be 0.625
    assert p["push_ratio"] == pytest.approx(5.0 / 6.0)          # the mean of the two rounds' own ratios would be 0.829


def test_9_8_j_every_cell_weighs_the_same_and_a_thin_cell_is_left_out():
    p = make_person("T01", main={"deltoid": (10.0, 10.0)}, n=400)
    for f, a in p["rounds"]:
        a["v_theta"][:300], a["v_theta"][300:] = -12.0, 12.0     # two bins of 5 deg: 3 s in one, 1 s in the other
        a["env_deltoid"][300:] = 50.0 if f["help"] else 30.0
        thin = 100 if f["help"] else 10                         # a third bin: 0.4 s in all with the help off, so it is left out
        a["v_theta"][:thin], a["env_deltoid"][:thin] = 40.0, 1000.0
    off, on = study.person_levels(p, "deltoid", study.opts(measure="bins"))
    assert off == pytest.approx(20.0) and on == pytest.approx(30.0)       # pooled over the values: 15 and 20, without the thin bin


def test_9_8_f_a_fixed_moved_line_takes_the_place_of_the_persons_own():
    people = twelve({"deltoid": (100.0, 75.0), "biceps": (50.0, 80.0)})      # the biceps rises by 1.5 points; S_i is 5 %
    own = study.three_numbers(people)
    line = own["lines"]["biceps"]
    assert line["line"] == pytest.approx(1.0 * K) and line["minus"]["est"] == pytest.approx(0.5 * K) and own["readings"]["moved"] == rd.MOVED
    # 6.5: the largest rise the data do not exclude, and as a share of the deltoid's saving in points on the same people
    assert line["largest_rise"] == line["x"]["hi"] and line["largest_rise_share"] == pytest.approx(line["x"]["hi"] / (1.25 * K))
    fixed = study.three_numbers(people, fixed_line=2.0)
    assert fixed["lines"]["biceps"]["line"] == pytest.approx(2.0)
    assert fixed["lines"]["biceps"]["minus"]["est"] == pytest.approx(1.5 * K - 2.0) and fixed["readings"]["moved"] == rd.NOT_MOVED
    assert rd.contradicts(None, None, own["readings"]["moved"], fixed["readings"]["moved"])       # moved against not moved


def test_9_8_g_the_level_passed_90_percent_of_the_time_on_the_sideways_strip():
    p = make_person("T01", n=200)
    f, a = p["rounds"][0]
    a["v_phase"][:100] = S.PHASE_SIDE
    a["env_deltoid"][:100] = np.arange(1.0, 101.0)
    a["env_deltoid"][100:] = 500.0                              # the up-and-down strip is not used
    got = study.round_level(f, a, "deltoid", 0.0, study.opts(measure="static_side"))
    assert got == pytest.approx(np.percentile(np.arange(1.0, 101.0), 10)) and got == pytest.approx(10.9)


def test_9_8_i_is_run_when_a_maximum_is_left_out_of_the_points(monkeypatch):
    monkeypatch.setattr(S, "P07_SAME_ELECTRODE", "unknown")
    people = twelve({"deltoid": (100.0, 75.0), "biceps": (50.0, 52.0)}, prefix="P", jitter=0.004)
    up = study.uptake_of_the_people(people)
    main = study.three_numbers(people, uptake=up)
    res = sens.all_of_them(people, main, up)
    assert main["muscles"]["deltoid"]["n_points"] == 11 and main["muscles"]["deltoid"]["n_ratio"] == 12
    i = res["i"]
    assert i["left_out_in_the_main_analysis"] == ["P07 deltoid"]
    assert i["compare"]["deltoid"]["points"]["n1"] + i["compare"]["deltoid"]["points"]["n2"] == 12
    assert res["a"]["people"] == 8 and res["b"]["people"] == 11            # without P01 to P04; without P04
    monkeypatch.setattr(S, "P07_SAME_ELECTRODE", "yes")
    main = study.three_numbers(people, uptake=up)
    assert "not needed" in sens.all_of_them(people, main, up)["i"]["result"]


def place_people(change):
    """Twelve people whose main rounds carry the place sums: per muscle and place the size with the help off and on."""
    base = {("deltoid", "side"): (100, 80), ("deltoid", "low"): (100, 80), ("deltoid", "middle"): (100, 90), ("deltoid", "top"): (100, 100),
            ("biceps", "side"): (50, 45), ("biceps", "low"): (50, 45), ("biceps", "middle"): (50, 55), ("biceps", "top"): (50, 55),
            ("triceps", "side"): (12, 12), ("triceps", "low"): (12, 12), ("triceps", "middle"): (12, 12), ("triceps", "top"): (12, 10),
            ("deltoid", "window"): (100, 80), ("deltoid", "window_sliding"): (100, 70)}
    base.update(change)
    people = twelve({"deltoid": (100.0, 80.0)})
    for p in people:
        for f, _a in p["rounds"]:
            f["place"] = {}
            for (m, pl), (off, on) in base.items():
                size = float(on if f["help"] else off)
                f["place"].setdefault(m, {})[pl] = {"1": [size ** 2 * 2000, 2000], "-1": [size ** 2 * 2000, 2000]}
    return people


def test_6_7_the_cells_with_the_predicted_sign_are_counted_over_the_eight_with_a_direction():
    pl = study.by_place(place_people({}))
    assert pl["predicted_sign_in"] == 8
    assert pl["LT"]["est"] == pytest.approx(math.log(0.8)) and pl["mechanism"] == rd.AS_PREDICTED       # 6.6: low against top
    assert pl["strips"]["est"] == pytest.approx(0.0, abs=1e-12)                                         # sideways against the window
    assert pl["named_6_november"]["ratio"]["est"] == pytest.approx(0.7)
    assert pl["cells"][("biceps", "middle")]["points"]["est"] == pytest.approx(100 * 5 / 2000.0)
    assert study.by_place(place_people({("biceps", "middle"): (50, 45)}))["predicted_sign_in"] == 7      # predicted a rise, it fell
    # the four cells without a direction are printed and never counted: an idle cell that rises, a flat cell that falls
    assert study.by_place(place_people({("triceps", "low"): (12, 30), ("deltoid", "top"): (100, 60)}))["predicted_sign_in"] == 8


def test_6_10_the_shared_activation_and_the_index():
    """Biceps 4 %, triceps 2 % with the help off and 1 % with it on: shared 2 and 1; index 2 x 2 / 6 and 2 x 1 / 5."""
    people = [make_person("T%02d" % i, half, {"biceps": (80.0, 80.0), "triceps": (40.0, 20.0)})
              for i, half in enumerate(["off_first", "on_first"] * 2, start=1)]
    st = study.stiffening(people)
    m = st["means"]
    assert (m["shared_off"], m["shared_on"]) == pytest.approx((2.0, 1.0))
    assert (m["index_off"], m["index_on"]) == pytest.approx((2.0 / 3.0, 0.4))
    assert st["shared_diff"]["est"] == pytest.approx(-1.0) and st["index_diff"]["est"] == pytest.approx(0.4 - 2.0 / 3.0)


def test_9_8_the_share_of_the_saving_put_on_the_contact_force():
    """kappa x difference / 15 N: 3.9 % per newton at kappa = 0.58."""
    assert study.contact_force_share({"force_mean_diff": {"est": 1.0}})["share_of_saving"] == pytest.approx(0.58 / 15.0)
    assert study.contact_force_share({"force_mean_diff": {"est": -2.0}})["share_of_saving"] == pytest.approx(-2 * 0.58 / 15.0)
    assert math.isnan(study.contact_force_share({"force_mean_diff": {"est": math.nan}})["share_of_saving"])
