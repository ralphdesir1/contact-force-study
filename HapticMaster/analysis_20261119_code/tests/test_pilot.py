"""The code on real files: the pilot and the four rehearsals, never a participant. Run with
    python -m pytest tests -m pilot --assert=plain --tb=line -q -p no:cacheprovider
(--assert=plain: a failing check then says only which line failed and never prints a value of a round.)

BLIND RULES OF THIS FILE. Nothing here prints or asserts a number that compares help off with help on. What is
checked: facts that have no setting (the clock, the loop, the floors, the maxima, T_g, file shapes), that every
per-setting table on disk has no rows, and one help-off round (PILOT1 round 8) against the numbers another program made
of the same round (analysis_20261115_plan/walkthrough/figs/FACTS.md; that round was already seen by the plan's builder
and is listed in the plan's section 12). For a free round neither its length nor its share cleaned is printed.
"""
import csv
import os
import re
import sys

import numpy as np
import pytest

import run_analysis
from emgstudy import clean, clock, files, guard, out as O, parts, study
from emgstudy import settings as S

pytestmark = pytest.mark.pilot
STUDY = guard.DATA_ROOTS[0]
CODES = ("PILOT1", "REH1", "REH2", "REH3", "REH4")
# written anew after the freeze review (A1: the file list of the first blind output, pilot_blind, showed three yes/no
# facts; that folder is not opened and not written into again)
OUT = os.path.join(guard.HM_DIR, "analysis_20261119_out", "pilot_blind_v2")
OPEN_TABLES = ("q_rounds", "q_floors", "q_maxima", "q_pauses", "c_sessions", "c_runs", "c_events", "c_version")
R8 = "PILOT1_08_main_off_a1"          # the one help-off round of FACTS.md


@pytest.fixture(scope="module")
def res():
    dirs = [os.path.join(STUDY, c) for c in CODES]
    if not all(os.path.isdir(d) for d in dirs):
        pytest.skip("the pilot and rehearsal folders are not on this machine")
    return run_analysis.run(dirs, OUT, seal=False, log=lambda *a: None)


def person(res, code):
    return [p for p in res["people"] if study.code(p) == code][0]


def round_(res, code, name):
    return [(f, a) for f, a in person(res, code)["rounds"] if f["name"] == name][0]


def test_it_is_a_blind_run_and_only_the_pilot_enters(res):
    assert res["blind"] is True and res["entering"] == ["PILOT1"]
    assert sorted(res["not_entering"]) == ["REH1", "REH2", "REH3", "REH4"]       # a rehearsal has no four groups
    assert not any(guard.is_participant(study.code(p)) for p in res["people"])


def test_the_pilots_layout_is_read_from_its_headers(res):
    p = person(res, "PILOT1")
    kinds = [f["kind"] for f, _a in p["rounds"]]
    assert len(kinds) == 26 and kinds.count("main") == 12 and kinds.count("weight") == 4 and kinds.count("weight_warmup") == 1
    assert kinds.count("free") == 2 and kinds.count("first") == 2 and kinds.count("teach") == 2 and kinds.count("learn") == 2
    assert p["session"]["per_group"] == 3 and p["session"]["half"] == "off_first" and p["session"]["problems"] == []
    warm = [f for f, _a in p["rounds"] if f["kind"] == "weight_warmup"][0]
    assert "weight" in warm["name"] and warm["weight_N"] == 24.5              # the folder's name hides the warm-up (4.1)


def test_every_pilot_round_reads_whole_and_lines_up(res):
    for f, _a in person(res, "PILOT1")["rounds"]:
        t = f["tech"]
        assert t["failure"] == [], f["name"]
        assert t["not_whole"] == 0 and t["robot_dropped_rows"] == 0 and t["emg_dropped_rows"] == 0
        sy = t["sync"]
        assert sy["emg"]["steps"] >= S.SYNC_MIN_EDGES and sy["emg"]["matched"] >= 0.95 * sy["emg"]["steps"]
        assert sy["robot"]["matched"] >= 0.95 * sy["robot"]["steps"]      # the plan's own line is half of them (4.2)
        assert sy["emg"]["left_rms_ms"] < 0.2 and sy["robot"]["left_rms_ms"] < 0.5        # the plan: 0.14 ms and 0.25 to 0.31 ms
        assert 600 < t["robot_rate"] < 1000


def test_round_8_against_the_walkthroughs_numbers(res):
    """FACTS.md, made by another program (walkthrough/make_figs.py) from the same help-off round."""
    f, a = round_(res, "PILOT1", R8)
    t = f["tech"]
    assert t["robot_rows"] == 61456 and t["emg_rows"] == 135544
    e, r = t["sync"]["emg"], t["sync"]["robot"]
    assert (e["steps"], e["matched"], e["kept"]) == (341, 341, 341) and (r["steps"], r["matched"], r["kept"]) == (332, 332, 332)
    assert e["a"] == pytest.approx(-56443301.62, abs=0.02) and e["b"] == pytest.approx(100.00635, abs=1e-5)
    assert r["a"] == pytest.approx(-28221.2659, abs=1e-4) and r["b"] == pytest.approx(0.050001344, abs=1e-9)
    assert e["left_rms_ms"] == pytest.approx(0.143, abs=0.001) and r["left_rms_ms"] == pytest.approx(0.274, abs=0.001)
    assert f["checks"]["on_pipe_share"] == pytest.approx(1.0) and f["checks"]["strokes_updown"] == 20        # 19 turns inside the strip
    lv = person(res, "PILOT1")["levels"]
    for m, mvc, src in (("deltoid", 1869.5, "test C, attempt 3"), ("biceps", 841.0, "test B, attempt 4"), ("triceps", 1204.4, "test D, attempt 1")):
        assert lv["mvc"][m]["main"] == pytest.approx(mvc, abs=0.1) and lv["mvc"][m]["from"] == src
        assert all(x["used"] for x in lv["mvc_attempts"][m])        # the pilot's 46 disturbances all lie outside the attempts
    # percent of maximum per strip, the floor left in (as FACTS.md has it): sideways, up and down
    want = {"deltoid": (5.71, 5.41), "biceps": (6.32, 6.18), "triceps": (0.80, 1.12)}
    for m, (side, ud) in want.items():
        pct = 100 * a["env_" + m] / lv["mvc"][m]["main"]
        assert pct[a["v_phase"] == 4].mean() == pytest.approx(side, rel=0.02)
        assert pct[a["v_phase"] == 5].mean() == pytest.approx(ud, rel=0.02)
    # by place: seconds, and the size over all samples in contact, in percent of maximum
    facts_place = {"low": (13.57, 6.85, 9.19, 1.44), "middle": (8.53, 6.38, 7.56, 1.03), "top": (13.92, 4.23, 4.13, 1.16)}
    for place, (seconds, *pcts) in facts_place.items():
        for m, want_pct in zip(("deltoid", "biceps", "triceps"), pcts):
            cell = f["place"][m][place]
            ss, n = cell["1"][0] + cell["-1"][0], cell["1"][1] + cell["-1"][1]
            assert n / t["fs"] == pytest.approx(seconds, abs=0.12)
            assert 100 * np.sqrt(ss / n) / lv["mvc"][m]["main"] == pytest.approx(want_pct, rel=0.03)


def test_floors_and_the_pilots_guard_time(res):
    lv = person(res, "PILOT1")["levels"]
    for m in S.MUSCLES:
        assert 1.0 < lv["floor"][m] < 4.0                        # the plan: 1.7 to 2.9 microvolt in the twelve
        assert len([x for x in lv["pause_floors"][m] if x is not None]) >= 20
    assert clean.guard_time(2000.0) == pytest.approx(0.2215, abs=0.002)


def test_a_rehearsal_has_no_maximum_and_still_gives_ratios(res):
    """REH4 wore electrodes and has no maximum-effort recording: ratios can be made, numbers in points cannot."""
    p = person(res, "REH4")
    assert p["levels"]["mvc"]["deltoid"]["main"] is None and p["levels"]["floor"]["deltoid"] is not None
    n = study.numbers(p, "deltoid", study.opts())
    assert np.isfinite(n["ratio"]) and np.isnan(n["x"]) and np.isnan(n["A_off"])        # no points without a maximum


def test_rehearsals_without_electrodes_are_left_out_not_crashed_on(res):
    """REH2 and REH3 ran with no electrodes on: every input is missing in every sample. Such a round is a named
    technical failure (PLAN_GAPS 33) and gives no muscle number; its robot checks and its sync are still made."""
    for code in ("REH2", "REH3"):
        p = person(res, code)
        with_emg = [f for f, _a in p["rounds"] if f["tech"].get("emg_rows") and f["kind"] in ("main", "weight", "free", "learn")]
        assert with_emg and all(any("no usable sample" in x for x in f["tech"]["failure"]) for f in with_emg)
        assert all(f["tech"]["sync"]["emg"]["matched"] >= S.SYNC_MIN_EDGES for f in with_emg)
        assert study.rounds_of(p, "main") == [] and p["levels"]["floor"]["deltoid"] is None
        assert any(f["checks"] for f in with_emg)


def test_the_patch_column_runs_from_0_to_1(res):
    """Plan section 8: whether patch_clean runs from 0 to 1 or from 0 to 100 is checked on the pilot's and the
    rehearsals' free rounds. Nothing is printed."""
    seen = 0
    for p in res["people"]:
        for f, _a in study.rounds_of(p, "free"):
            path = os.path.join(p["session"]["dir"], f["name"], "screen.csv")
            if not os.path.isfile(path):
                continue
            vals = []
            for row in files.read_csv_rows(path):
                try:
                    vals.append(float(row["patch_clean"]))
                except (KeyError, ValueError):
                    pass
            assert vals and 0.0 <= min(vals) and max(vals) <= 1.0
            assert max(vals) > 0.02                               # a column from 0 to 100 would not stay under 1
            seen += 1
            assert 0.0 <= parts._last_patch_clean(os.path.join(p["session"]["dir"], f["name"])) <= 1.0
    assert seen >= 4


def test_every_stage_ran_and_the_free_job_and_weight_block_gave_rows(res):
    assert set(res) >= {"muscles", "support", "sensitivity", "uptake", "robot"}
    assert len(res["support"]["free"]["per_person"]["PILOT1"]) == 2 and res["support"]["weight"]["people"] == ["PILOT1"]
    assert sorted(res["sensitivity"]) == sorted(["a", "b", "c", "d", "e1", "e2", "f", "g", "h", "i", "j", "k", "l", "m"])


def test_a_free_rounds_length_is_not_on_disk(res):
    """Plan section 8: the length of a free round is a result. In a blind run the quality report hides the cells that
    would show it (rows, counts of steps and of samples), and a free round's reason for being left out has no count."""
    with open(os.path.join(OUT, "tables", "q_rounds.csv"), encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.reader(l for l in fh if not l.startswith("#"))]
    head = rows[0]
    free = [r for r in rows[1:] if r[head.index("kind")] == "free"]
    assert len(free) >= 5
    for r in free:
        for col in ("muscle rows", "late samples", "samples not whole", "muscle samples missing", "disturbed"):
            assert r[head.index(col)] in ("", O.HIDDEN)
        for col in ("steps matched (muscle)", "steps matched (robot)"):
            assert r[head.index(col)] in ("", "the sync fails") or "of them" in r[head.index(col)]
        assert not any(ch.isdigit() for ch in r[head.index("left out because")])
    paced = [r for r in rows[1:] if r[head.index("kind")] == "main"]
    assert paced and all(r[head.index("muscle rows")].isdigit() for r in paced if r[head.index("left out because")] == "")


def test_per_setting_tables_have_no_rows_on_disk(res):
    """Freeze review A1: what a blind run writes may not depend on a result, not through a cell, a row, a note, a
    title, or which files exist. Every table of a setting is there, with its title, its columns and the fixed note."""
    names = sorted(f[:-4] for f in os.listdir(os.path.join(OUT, "tables")))
    closed = [n for n in names if n not in OPEN_TABLES]
    assert len(closed) >= 50 and all(n in names for n in OPEN_TABLES + ("m_chain", "m_third", "m_dose80"))
    for n in closed:
        with open(os.path.join(OUT, "tables", n + ".csv"), encoding="utf-8", newline="") as fh:
            lines = fh.read().splitlines()
        assert "# " + O.BLIND_NOTE in lines and len([x for x in lines if not x.startswith("#")]) == 1
        assert len([x for x in lines if x.startswith("#")]) == 3
    for page in ("03_robot", "03b_robot_first_try", "03c_robot_weight", "03d_robot_free_heavy", "03e_robot_free_light",
                 "04_muscles", "05_support", "06_sensitivity"):
        with open(os.path.join(OUT, page + ".md"), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        assert O.BLIND_NOTE in lines
        assert not any(a.startswith("|---") and b.startswith("|") for a, b in zip(lines[:-1], lines[1:]))
    band = open(os.path.join(OUT, "band.json"), encoding="utf-8").read()
    assert "hidden" in band and '"lo"' not in band


def test_the_order_of_work_and_the_conduct_table_are_on_disk(res):
    record = open(os.path.join(OUT, "order_of_work.txt"), encoding="utf-8").read()
    last = record[record.rindex("command: upto"):]
    assert re.findall(r"stage (\w+) is written", last) == list(run_analysis.STAGES) and "band.json SHA-256" in last
    with open(os.path.join(OUT, "tables", "c_sessions.csv"), encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.reader(l for l in fh if not l.startswith("#"))]
    assert sorted(r[0] for r in rows[1:]) == sorted(CODES)
    assert os.path.isfile(os.path.join(OUT, "01_quality_first.md")) and os.path.isfile(os.path.join(OUT, "02_conduct_first.md"))


def test_second_opinion_the_session_programs_own_matcher_and_filter(res):
    """The plan (4.2, 4.3): the code follows study/lamps.py and emg/emg_process.py. Same round, both programs."""
    sys.path.insert(0, os.path.join(guard.HM_DIR, "study"))
    sys.path.insert(0, os.path.join(guard.HM_DIR, "emg"))
    try:
        import lamps
        import emg_process
    except Exception as exc:                                       # noqa: BLE001
        pytest.skip("the session tools cannot be imported here: %s" % exc)
    folder = os.path.join(STUDY, "PILOT1", R8)
    theirs = lamps.sync_fit(os.path.join(folder, "sync_prbs.csv"), os.path.join(folder, "emg"), os.path.join(folder, "samples.csv"))
    mine = round_(res, "PILOT1", R8)[0]["tech"]["sync"]
    assert theirs["emg"]["edges_matched"] == mine["emg"]["matched"] and theirs["hm"]["edges_matched"] == mine["robot"]["matched"]
    assert theirs["emg"]["residual_rms_ms"] == pytest.approx(mine["emg"]["left_rms_ms"], abs=1e-9)
    assert theirs["hm"]["residual_rms_ms"] == pytest.approx(mine["robot"]["left_rms_ms"], abs=1e-9)
    gap = files.read_emg(os.path.join(STUDY, "PILOT1", "PILOT1_gap_005", "emg"))
    raw = gap["ch"][0] - gap["ch"][1]
    if np.isfinite(raw).all():
        assert np.allclose(clean.bandpass(raw, gap["fs"]), emg_process.bandpass(raw, gap["fs"]), rtol=0, atol=1e-9)
