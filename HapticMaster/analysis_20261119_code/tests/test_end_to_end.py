"""The whole analysis on a made-up study: twelve made-up people in the real file format, with planted effects, through
the one entry point. Slow (minutes): run with  python -m pytest tests -m slow.

Planted, per person (fake.write_session): with the help on the deltoid's own signal is (1 - saving_i) of its help-off
size and 0.7 of that low on the pipe; the hand gives up uptake_i of the press; every level doubles with the heavy tool;
each main group adds 2 % (the place in the session). Six people run off-on-on-off, six on-off-off-on.
"""
import csv
import hashlib
import json
import math
import os
import re

import numpy as np
import pytest

import fake
import run_analysis
from emgstudy import guard, out as O
from emgstudy import readings as rd
from emgstudy import settings as S

pytestmark = pytest.mark.slow
N = 12
LOW = 0.7
# the share of a round's counted time in each place: the sideways strip, the rest at the low end, and the sine strokes
TIME = {"side": fake.T_SIDE, "rest_low": fake.STILL_S, "low": 0.408 * fake.T_UPDOWN, "other": 0.592 * fake.T_UPDOWN}
PLACE_MIX = (TIME["side"] + LOW * (TIME["rest_low"] + TIME["low"]) + TIME["other"]) / sum(TIME.values())      # 0.8985


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    root = tmp_path_factory.mktemp("made_up_study")
    rng = np.random.default_rng(2026)
    planted, dirs = {}, []
    for i in range(N):
        code = "T%02d" % (i + 1)
        planted[code] = fake.write_session(
            str(root / "study"), str(root / "recordings"), code, order="ABBA" if i % 2 == 0 else "BAAB", seed=100 + i,
            saving=0.25 + rng.normal(0, 0.03), uptake=0.6 + rng.normal(0, 0.05), low_factor=LOW,
            person_level=rng.uniform(0.8, 1.2))
        dirs.append(str(root / "study" / code))
    # the study's order table and the approved program version, as the conduct table reads them (2.6, 2.4)
    os.makedirs(str(root / "program"))
    with open(str(root / "program" / "ORDER_TABLE.csv"), "w", encoding="utf-8") as fh:
        fh.write("code,kind,main,free\n" + "".join("%s,participant,%s,off-on\n" % (c, p["order"]) for c, p in planted.items()))
    with open(str(root / "study" / "approval.json"), "w", encoding="utf-8") as fh:
        json.dump({"build_fp": "fake", "study_fp": "fake", "date": "2025-12-31T12:00:00", "note": "made up"}, fh)
    old = S.QUICK_LOOK, S.LEFT_HANDED
    S.QUICK_LOOK, S.LEFT_HANDED = ("T01", "T02", "T03", "T04"), ("T04",)
    said1, said2 = [], []
    kw = dict(seal=False, recordings_dir=str(root / "recordings"), study_dir=str(root / "program"))
    # the same made-up study once more with a (made-up) freeze commit: every table is written with its rows. The real
    # run is the first one on real data; it may not also be the first time a table is written in full.
    seal = {"unchanged": 3, "changed": 0, "missing": 0, "new": 0,
            "text": "files in the list: 3; unchanged: 3; CHANGED: 0; MISSING: 0; new since the list: 0"}
    kept = guard.check_frozen, guard.seal_check
    try:                                      # the two commands of the real run (plan 14, step 5), into one output folder
        run_analysis.run(dirs, str(root / "out"), upto="conduct", log=said1.append, **kw)
        res = run_analysis.run(dirs, str(root / "out"), log=said2.append, **kw)
        guard.check_frozen, guard.seal_check = (lambda commit, *a, **k: COMMIT), (lambda *a, **k: dict(seal))
        opened = run_analysis.run(dirs, str(root / "out_open"), freeze_commit=COMMIT[:7], log=lambda *a: None,
                                  **dict(kw, seal=True))
    finally:
        S.QUICK_LOOK, S.LEFT_HANDED = old
        guard.check_frozen, guard.seal_check = kept
    return {"res": res, "planted": planted, "out": str(root / "out"), "said": (said1, said2), "opened": opened,
            "out_open": str(root / "out_open")}


COMMIT = "abc1234" + "0" * 33                 # a made-up hash; guard.check_frozen is switched off for that one run


def read(study, *rel, out="out"):
    with open(os.path.join(study[out], *rel), encoding="utf-8", newline="") as fh:
        return fh.read()


def table(study, name, out="out"):
    rows = list(csv.reader(line for line in read(study, "tables", name + ".csv", out=out).splitlines() if not line.startswith("#")))
    return [dict(zip(rows[0], r)) for r in rows[1:]]


def half_average(planted, value):
    a = [value(p) for p in planted.values() if p["order"] == "ABBA"]
    b = [value(p) for p in planted.values() if p["order"] == "BAAB"]
    return (np.mean(a) + np.mean(b)) / 2


def test_everyone_enters_and_no_round_fails(study):
    res = study["res"]
    assert len(res["entering"]) == N and res["not_entering"] == [] and res["blind"] is True
    for p in res["people"]:
        assert p["session"]["problems"] == [] and len(p["rounds"]) == 24
        assert all(not f["tech"]["failure"] for f, _a in p["rounds"])
        assert p["session"]["half"] == ("off_first" if p["session"]["main_order"] == "ABBA" else "on_first")


def test_clock_floor_and_maximum_are_found(study):
    for p in study["res"]["people"]:
        for f, _a in p["rounds"]:
            sy = f["tech"]["sync"]
            assert sy["emg"]["matched"] == sy["emg"]["steps"] and sy["emg"]["left_rms_ms"] < 0.2 and sy["robot"]["left_rms_ms"] < 1.0
        for m in S.MUSCLES:
            assert p["levels"]["floor"][m] == pytest.approx(fake.FLOOR_UV[m], rel=0.12)
            assert fake.MVC_UV[m] < p["levels"]["mvc"][m]["main"] < 1.15 * fake.MVC_UV[m]
        not_used = [(a["test"], a["attempt"]) for a in p["levels"]["mvc_attempts"]["deltoid"] if not a["used"]]
        assert not_used == [("D", 1)]                                   # the lead fault: not used for the deltoid ...
        assert all(a["used"] for a in p["levels"]["mvc_attempts"]["triceps"])       # ... and usable for the triceps
        assert p["levels"]["mvc"]["deltoid"]["from"] == "test A, attempt 2"


def test_the_uptake_and_the_band_come_first(study):
    res, planted = study["res"], study["planted"]
    up = res["uptake"]
    for code, p in planted.items():
        assert up["per_person"][code] == pytest.approx(p["uptake"], abs=0.005)
    assert up["U"]["est"] == pytest.approx(half_average(planted, lambda p: p["uptake"]), abs=0.003)
    assert up["shown"] and up["third_or_more"] == N
    assert up["band"]["low"] == pytest.approx(up["U"]["lo"] * 0.31) and up["band"]["high"] == pytest.approx(up["U"]["hi"] * 0.67)
    # the proof left on disk (14, step 5): the band's fingerprint is in the record before the muscle stage, and on the page
    record = read(study, "order_of_work.txt")
    band_hash = hashlib.sha256(read(study, "band.json").encode("utf-8")).hexdigest()
    assert "band.json SHA-256 %s" % band_hash in record and band_hash in read(study, "04_muscles.md")
    assert record.index("band.json SHA-256") < record.index("stage muscles is written")


def test_the_two_commands_leave_their_record(study):
    """14, step 5: the first command ends with the conduct table; the second does not wipe what the first left."""
    record = read(study, "order_of_work.txt")
    assert record.count("command: upto conduct") == 1 and record.count("command: upto sensitivity") == 1
    assert re.findall(r"stage (\w+) is written", record) == ["quality", "conduct"] + list(run_analysis.STAGES)
    said1, said2 = study["said"]
    assert sum(s.endswith(": read") for s in said1) == N * 24 and not any("from the cache" in s for s in said1)
    assert sum(s.endswith(": from the cache") for s in said2) == N * 24 and not any(s.endswith(": read") for s in said2)
    body = lambda text: [line for line in text.splitlines() if "freeze commit:" not in line]      # noqa: E731  without the stamp
    for name in ("01_quality", "02_conduct"):
        first, last = read(study, name + "_first.md"), read(study, name + ".md")
        assert first != last and body(first) == body(last)             # the first command's page is kept as it was


def test_the_conduct_table_of_the_made_up_study(study):
    rows = table(study, "c_sessions")
    assert len(rows) == N
    for row in rows:
        want = study["planted"][row["person"]]["order"]
        assert row["main order"] == want == row["the order table's"] and row["free order"] == row["the order table's "]
        assert (row["rounds that count"], row["runs"], row["rounds run again"], row["extra rounds (not analysed)"]) == ("24", "24", "", "")
        assert row["equals the approved version"] == "yes" and row["rounds whose header names another version"] == ""
        assert row["half"] == ("off_first" if want == "ABBA" else "on_first")
    version = {r["what"]: r["value"] for r in table(study, "c_version")}
    assert version["2.4: the approval is dated before the first session's start"] == "yes"
    assert len(table(study, "c_runs")) == N * 24


def test_the_robot_lines(study):
    side = study["res"]["robot"]
    for key in ("dose", "c1_line1", "c1_line2", "c1_line3", "c4", "c2", "c3"):
        assert (side["lines"][key]["held"], side["lines"][key]["judged"]) == (N, N), key
    assert len(side["c1_cells"]["the guess held"]) == N and len(side["met_chain_lines"]) == N
    # where the stroke help is full the push per newton falls from 0.40 to 0.33; over whole strokes a little less
    assert 0.83 < side["per_newton"]["est"] < 0.87 and side["per_newton_under_1"] == N
    assert side["force_mean_diff"]["est"] == pytest.approx(0.0, abs=0.05)


def test_the_three_numbers_and_their_readings(study):
    res, planted = study["res"], study["planted"]
    three = res["muscles"]["three"]
    want_D = half_average(planted, lambda p: math.log((1 - p["saving"]) * PLACE_MIX))
    assert three["muscles"]["deltoid"]["log_ratio"]["est"] == pytest.approx(want_D, abs=0.02)
    assert three["muscles"]["deltoid"]["log_ratio"]["n1"] == 6 and three["muscles"]["deltoid"]["log_ratio"]["df"] == 10
    for code, p in planted.items():
        assert three["per_person"]["deltoid"][code]["ratio"] == pytest.approx((1 - p["saving"]) * PLACE_MIX, rel=0.04)
        assert three["per_person"]["deltoid"][code]["A_off_uv"] == pytest.approx(100 * p["base"]["deltoid"] / 100 * 1.03, rel=0.05)
    R = three["readings"]
    assert R["deltoid"] == rd.FALL and R["reference_row"] == 1 and "at least 20 %" in R["reference"]
    assert R["press"] == rd.NOT_CONTRADICTED and "not support" in R["press_sentence"]
    assert R["biceps"] == rd.AS_PREDICTED and R["triceps"] == "no rise shown"
    assert R["moved"] == rd.NOT_MOVED and "no rise of the moved line's size" in R["c5"]
    # the biceps and the triceps were planted with the same 10 % fall from the place factor alone
    assert three["muscles"]["biceps"]["ratio"]["est"] == pytest.approx(PLACE_MIX, rel=0.03)


def test_the_mechanism_reading_and_the_places(study):
    places = study["res"]["muscles"]["places"]
    assert places["LT"]["est"] == pytest.approx(math.log(LOW), abs=0.04) and places["mechanism"] == rd.AS_PREDICTED
    assert places["no_LT"] == []
    assert places["strips"]["est"] == pytest.approx(-math.log((LOW * 20 + 10) / 30), abs=0.05)    # -35..-15 at 0.7, -15..-5 at 1 (by angle; the stroke's own timing is close)
    assert places["named_6_november"]["ratio"]["hi"] < 1


def test_the_weight_block(study):
    w = study["res"]["support"]["weight"]
    assert len(w["people"]) == N and w["seen"]
    assert w["known_load"]["deltoid"]["ratio"]["est"] == pytest.approx(2.0 / 1.03, rel=0.04)          # the main rounds carry the drift
    assert w["known_load"]["deltoid"]["reading"] == "seen" and w["known_load"]["biceps"]["reading"] == "seen"
    assert w["prediction1"]["reading"] == rd.FALL
    assert w["prediction2"]["reading"] == rd.AS_PREDICTED and w["prediction2"]["n"] == N
    assert w["uptake_heavy"]["U"]["est"] == pytest.approx(study["res"]["uptake"]["U"]["est"], abs=0.01)


def test_the_free_job_counts(study):
    fr = study["res"]["support"]["free"]
    for tool in ("light", "heavy"):
        c = fr["counts"][tool]
        assert (c["people"], c["finished_sooner"], c["third_or_more"], c["lower_workload"], c["lower_effort"]) == (N, N, N, N, N)
    rows = fr["per_person"]["T01"]
    assert len(rows) == 4 and sum(r["heavy"] for r in rows) == 2
    heavy_off = [r for r in rows if r["heavy"] and not r["help"]][0]
    assert not heavy_off["reached"] and heavy_off["time_s"] == pytest.approx(8.0, abs=0.05)             # it ran out of time


def test_teaching_felt_effort_and_the_screen(study):
    sup, planted = study["res"]["support"], study["planted"]
    row = sup["teaching"]["per_person"]["T03"]
    assert row["U_first_against_partner"] == pytest.approx(planted["T03"]["uptake"], abs=0.01)
    assert [label for label, _nr, _u in row["uptake_line"]] == ["first try", "taught", "taught", "main", "main", "main", "main"]
    assert len(row["practice"]["deltoid"]) == 3
    felt = sup["felt"]["T03"]
    assert felt["answer_main_on"] == 3 and felt["answer_main_off"] == 5 and felt["workload_on"] == 6 and felt["workload_off"] == 10
    assert sup["screen"]["T03"]["warning_s_off"] == {"Press harder": pytest.approx(1.0)} and sup["screen"]["T03"]["warning_s_on"] == {}


def test_the_sensitivity_analyses(study):
    sens, three = study["res"]["sensitivity"], study["res"]["muscles"]["three"]
    assert sorted(sens) == sorted(["a", "b", "c", "d", "e1", "e2", "f", "g", "h", "i", "j", "k", "l", "m"])
    assert sens["a"]["people"] == 8 and sens["b"]["people"] == 11
    main_R = three["muscles"]["deltoid"]["ratio"]["est"]
    for letter in ("a", "b", "c", "e1", "e2", "k", "l"):
        c = sens[letter]["compare"]["deltoid"]
        assert c["ratio"]["est"] == pytest.approx(main_R, rel=0.03) and c["reading"] == rd.FALL and not c["contradicts"], letter
    assert sens["d"]["compare"]["deltoid"]["ratio"]["est"] >= main_R - 1e-9            # a floor left in pulls a ratio toward 1 (9.3)
    assert sens["e1"]["compare"]["biceps"]["points"]["est"] == pytest.approx(three["muscles"]["biceps"]["points"]["est"], rel=1e-6)
    assert sens["h"]["result"]["deltoid"]["ratio"]["est"] == pytest.approx(main_R, rel=0.03)
    assert sens["m"]["result"]["deltoid"]["ratio"]["rank"] == 6 and sens["m"]["result"]["deltoid"]["ratio"]["coverage"] == pytest.approx(0.9589, abs=1e-4)
    assert sens["m"]["result"]["deltoid"]["ratio"]["est"] == pytest.approx(main_R, rel=0.03)
    assert "not needed" in sens["i"]["result"]
    assert set(sens["f"]["result"]["moved_line"]) == {"1.0", "2.0", "3.0"} and len(sens["f"]["result"]["reference"]) == 2
    assert sens["j"]["compare"]["deltoid"]["reading"] == rd.FALL


PAGES = ("03_robot", "03b_robot_first_try", "03c_robot_weight", "03d_robot_free_heavy", "03e_robot_free_light", "04_muscles",
         "05_support", "06_sensitivity")
OPEN_TABLES = ("q_rounds", "q_floors", "q_maxima", "q_pauses", "c_sessions", "c_runs", "c_events", "c_version")


def test_a_blind_run_writes_no_number_of_a_setting(study):
    """What is on disk after a blind run: the quality report and the conduct table in full; every other table without
    its rows."""
    for name in PAGES:
        lines = read(study, name + ".md").splitlines()
        assert O.BLIND_NOTE in lines, name
        for k, line in enumerate(lines[:-1]):
            if line.startswith("|---"):
                assert not lines[k + 1].startswith("|"), "a row is on disk in %s" % name
        for word in (rd.FALL, rd.NOT_CONTRADICTED, "| seen |", "| not seen |"):
            assert word not in "\n".join(lines), (name, word)
    assert "hidden" in read(study, "band.json") and '"lo"' not in read(study, "band.json")
    q = read(study, "01_quality.md")
    assert "Guard time T_g (4.3): 0.2215 s" in q and "T12_24_free" in q
    assert "freeze commit: none: a blind run" in q
    # plan 8: a free round's length is a result; the cells that would show it are hidden in a blind run
    free = [r for r in table(study, "q_rounds") if r["kind"] == "free"]
    assert len(free) == N * 4
    for r in free:
        assert r["muscle rows"] == O.HIDDEN and r["late samples"] in ("", O.HIDDEN)
        assert "of them" in r["steps matched (muscle)"] and "of them" in r["steps matched (robot)"]
    paced = [r for r in table(study, "q_rounds") if r["kind"] == "main"]
    assert len(paced) == N * 8 and all(r["muscle rows"].isdigit() for r in paced)


def test_blind_tables_have_no_rows(study):
    """Every table of a setting is on disk with its title, its columns and the fixed note, and with nothing else."""
    names = sorted(f[:-4] for f in os.listdir(os.path.join(study["out"], "tables")))
    closed = [n for n in names if n not in OPEN_TABLES]
    assert len(closed) >= 50 and all(n in names for n in OPEN_TABLES)
    assert all(n in names for n in ("m_chain", "m_third", "m_dose80", "q_on_pipe"))       # always written, whatever the result
    for n in closed:
        lines = read(study, "tables", n + ".csv").splitlines()
        assert "# " + O.BLIND_NOTE in lines and len([x for x in lines if not x.startswith("#")]) == 1, n
        assert len([x for x in lines if x.startswith("#")]) == 3, n            # the title, the stamp, the fixed note
    for n in OPEN_TABLES:
        assert len(table(study, n)) >= 1, n


def test_with_the_freeze_commit_every_table_is_written_in_full(study):
    """The run after the freeze, on the made-up study: the same files as the blind run, each with the commit's hash, and
    the rows are there. No cell holds a raw Python object."""
    res, opened = study["res"], study["opened"]
    assert opened["blind"] is False and opened["stamp"]["freeze commit"] == COMMIT
    assert opened["muscles"]["three"]["muscles"]["deltoid"]["ratio"]["est"] == res["muscles"]["three"]["muscles"]["deltoid"]["ratio"]["est"]
    names = sorted(f[:-4] for f in os.listdir(os.path.join(study["out_open"], "tables")))
    assert names == sorted(f[:-4] for f in os.listdir(os.path.join(study["out"], "tables")))
    for n in names:
        text = read(study, "tables", n + ".csv", out="out_open")
        assert "freeze commit: " + COMMIT in text.splitlines()[1] and O.BLIND_NOTE not in text, n
        rows = table(study, n, out="out_open")
        assert rows or n == "m_dose80", n                      # nobody missed the dose line: that table has a note and no rows
        for r in rows:
            for cell in r.values():
                assert cell not in ("nan", "None", "inf", O.HIDDEN) and not any(x in cell for x in ("{'", "['", "('", "array(", "dtype")), (n, cell)
    for name in PAGES + ("01_quality", "02_conduct"):
        page = read(study, name + ".md", out="out_open")
        assert "freeze commit: " + COMMIT in page and O.BLIND_NOTE not in page, name
    band = json.loads(read(study, "band.json", out="out_open"))
    assert band["stamp"]["freeze commit"] == COMMIT and band["data"]["band"]["low"] == pytest.approx(res["uptake"]["band"]["low"])
    assert COMMIT in read(study, "seal.txt", out="out_open") and "the data seal after" in read(study, "order_of_work.txt", out="out_open")
    three = {r["muscle"]: r for r in table(study, "m_three", out="out_open")}
    assert three["deltoid"]["reading"] == rd.FALL and three["triceps"]["reading"] == "no rise shown"
    assert float(three["deltoid"]["ratio on over off"]) == pytest.approx(res["muscles"]["three"]["muscles"]["deltoid"]["ratio"]["est"], rel=1e-3)
    assert (three["deltoid"]["people in the ratio"], three["deltoid"]["people in the points"]) == ("12", "12")
    readings = {r["what"]: r["reading"] for r in table(study, "m_readings", out="out_open")}
    assert readings["the moved reading (6.5)"] == rd.NOT_MOVED and "no rise of the moved line's size" in readings["what the thesis writes for C5 (6.11)"]
    assert [r["people"] for r in table(study, "s_free_counts", out="out_open")] == ["12", "12"]
    assert len(table(study, "s_free_people", out="out_open")) == N * 4 and len(table(study, "m_people", out="out_open")) == N * 3
    assert {r["analysis"] for r in table(study, "x_sensitivity", out="out_open")} == {"a", "b", "c", "d", "e1", "e2", "g", "i", "j", "k", "l"} - {"i"}
    # 4.8: motor noise is named once, on the muscles' page, and nowhere as a label
    assert read(study, "04_muscles.md", out="out_open").count("Motor noise was not checked (4.8)") == 1
    for name in ("05_support", "06_sensitivity"):
        assert "floor with the help on" not in read(study, name + ".md", out="out_open")


def files_of(folder):
    found = []
    for base, _dirs, names in os.walk(folder):
        found += [os.path.relpath(os.path.join(base, n), folder).replace("\\", "/") for n in names]
    return sorted(found)


def test_what_a_blind_run_writes_does_not_depend_on_the_results(tmp_path, monkeypatch):
    """Freeze review A1. Two made-up studies that differ in exactly what a blind run may not show: in one the help is
    taken (uptake 0.6, the chain's lines met, a saving), in the other it is not. Their blind outputs hold the same files,
    and every table of a setting, every page from the robot's side on and the record of the order are the same bytes."""
    monkeypatch.setattr(run_analysis, "now", lambda: "2026-01-01T00:00:00")
    runs = {}
    for label, uptake, saving in (("taken", 0.6, 0.25), ("not_taken", 0.1, 0.0)):
        root = tmp_path / label
        dirs = []
        for i, order in enumerate(("ABBA", "BAAB")):
            fake.write_session(str(root / "study"), str(root / "recordings"), "T%02d" % (i + 1), order=order, seed=50 + i,
                               saving=saving, uptake=uptake)
            dirs.append(str(root / "study" / ("T%02d" % (i + 1))))
        res = run_analysis.run(dirs, str(root / "out"), seal=False, recordings_dir=str(root / "recordings"),
                               study_dir=str(root / "no_program"), log=lambda *a: None)
        runs[label] = (res, str(root / "out"))
    (res_a, out_a), (res_b, out_b) = runs["taken"], runs["not_taken"]
    assert res_a["blind"] and res_b["blind"]
    assert res_a["muscles"]["third"]["people"] == ["T01", "T02"] and res_b["muscles"]["third"]["people"] == []
    assert res_a["robot"]["met_chain_lines"] == ["T01", "T02"] and res_b["robot"]["met_chain_lines"] == []
    assert files_of(out_a) == files_of(out_b)

    def same(rel):
        with open(os.path.join(out_a, rel), "rb") as fa, open(os.path.join(out_b, rel), "rb") as fb:
            return fa.read() == fb.read()
    closed = [f for f in files_of(out_a) if f.startswith("tables/") and f[len("tables/"):-4] not in OPEN_TABLES]
    assert len(closed) >= 50
    for rel in closed + [p + ".md" for p in PAGES] + ["band.json", "order_of_work.txt"]:
        assert same(rel), rel
