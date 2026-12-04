"""Rules of plan 2.6, 4.1 to 4.8, 8 and 9.10 that the freeze review found without a made-up test that would fail if the
rule were coded wrongly (analysis_20261115_plan/checks/FREEZE_REVIEW_code_signals_2026-11-19.md, B12, B13).
Made-up signals and made-up people only."""
import csv
import json
import math
import os

import numpy as np
import pytest

import fake
from test_session import make_session
from test_switches import person
from emgstudy import clock, files, level, muscle, out as O, parts, report, robot, rounds, session, study
from emgstudy import settings as S

FS = 2000.0
# a clock on which sample i of the muscle recording lies at robot time i / FS
FIT = {"emg": {"a": 0.0, "b": FS}, "robot": {"a": S.ROBOT_EDGE_DELAY_S, "b": 1.0}}


def as_round(folder, nr=8):
    """The entry session.load_session makes for one round, from the round's own header."""
    meta, _c, _n = files.robot_header(os.path.join(folder, "samples.csv"))
    ident = files.round_identity(meta)
    return {"nr": nr, "folder": folder, "name": os.path.basename(folder), "kind": ident["kind"], "help": ident["help"],
            "weight_N": ident["weight_N"], "meta": meta}


def make_round(root, name="T01_08_main_off_a1", kind="main", help_on=False, meta_edit=None, **kw):
    """One made-up round on disk (12 s of strokes), as an entry for rounds.process_round."""
    rng = np.random.default_rng(11)
    folder = os.path.join(str(root), name)
    cols, _f = fake.robot_table(help_on, kind=kind, rng=rng)
    levels = fake.activity_profile(cols, {"deltoid": 100.0, "biceps": 50.0, "triceps": 12.0})
    meta = fake.header("T01", name, kind, help_on, 0.0)
    if meta_edit:
        meta_edit(meta)
    fake.write_round(folder, cols, levels, meta, rng, **kw)
    return as_round(folder)


def read_table(out_dir, name):
    with open(os.path.join(str(out_dir), "tables", name + ".csv"), encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(line for line in fh if not line.startswith("#")))
    return [dict(zip(rows[0], r)) for r in rows[1:]]


# ---- 4.1 the technical failures, through the reading of one round -------------------------------------------------

def test_a_whole_round_has_no_failure(tmp_path):
    facts, arr = rounds.process_round(make_round(tmp_path))
    assert facts["tech"]["failure"] == [] and facts["counts"]["values_that_count"] > 1000 and "env_deltoid" in arr
    assert study.rounds_of({"rounds": [(facts, arr)]}, "main") == [(facts, arr)]


def test_a_robot_file_without_its_end_line_leaves_the_run_out(tmp_path):
    facts, arr = rounds.process_round(make_round(tmp_path, meta_edit=lambda m: m.pop("end")))
    assert any("not complete" in x for x in facts["tech"]["failure"])
    assert study.rounds_of({"rounds": [(facts, arr)]}, "main") == []


def test_a_sample_not_whole_leaves_the_run_out_only_inside_the_strips(tmp_path):
    def not_whole_in(phase):
        def edit(cols):
            cols["read_ok"][np.flatnonzero(cols["phase"] == phase)[10]] = 0.0
        return edit
    facts, _a = rounds.process_round(make_round(tmp_path / "in", edit_cols=not_whole_in(5)))
    assert facts["tech"]["not_whole_in_strips"] == 1 and any("not whole" in x for x in facts["tech"]["failure"])
    facts, _a = rounds.process_round(make_round(tmp_path / "out", edit_cols=not_whole_in(2)))
    assert facts["tech"]["not_whole"] == 1 and facts["tech"]["failure"] == []        # counted; the run stays


def test_a_flat_pair_and_a_pair_without_a_usable_sample_leave_the_run_out(tmp_path):
    def flat(rec):
        rec[:, 2 + 5] = rec[:, 2 + 4]                  # the triceps' two inputs carry the same signal
    facts, _a = rounds.process_round(make_round(tmp_path / "flat", edit_rec=flat))
    assert any("triceps pair is flat" in x for x in facts["tech"]["failure"]) and len(facts["tech"]["failure"]) == 1

    def gone(rec):
        rec[:, 2 + 0] = np.nan                         # one input of the deltoid is missing in every sample
    facts, arr = rounds.process_round(make_round(tmp_path / "gone", edit_rec=gone))
    assert any("deltoid pair has no usable sample" in x for x in facts["tech"]["failure"]) and arr == {}


def test_a_failed_sync_leaves_the_run_out_and_a_free_rounds_reason_carries_no_count(tmp_path):
    def dead(rec):
        rec[:, 8] = 2                                  # the trigger never moves
    facts, _a = rounds.process_round(make_round(tmp_path, edit_rec=dead))
    assert any("the sync fails" in x for x in facts["tech"]["failure"]) and "failed" in facts["tech"]["sync"]
    # plan 8: a free round's length is a result. In a blind run its reasons are fixed words, without a count
    free = {"kind": "free", "tech": {"failure": ["the sync fails: too few steps of the robot match the board's log: 100 of 431",
                                                 "3 samples of the robot's log in the strips are not whole", "something new 77"]}}
    blind = rounds.failure_words(free, True)
    assert not any(ch.isdigit() for ch in blind) and "the sync fails" in blind and "a technical failure" in blind
    assert "100 of 431" in rounds.failure_words(free, False)
    assert "100 of 431" in rounds.failure_words(dict(free, kind="main"), True)       # a paced round has no closed length


# ---- 4.2 the clock ------------------------------------------------------------------------------------------------

def board(n_chips=1400, tick0=1000, t0=100.0):
    """A made-up board log, 20 chips a second: the steps up of the pattern as (step numbers, wall-clock times)."""
    ticks = tick0 + np.arange(n_chips)
    lv = clock.prbs15(int(ticks.max()) + 2)[ticks]
    up = np.flatnonzero((lv[1:] == 1) & (lv[:-1] == 0)) + 1
    return ticks[up], t0 + 0.05 * up


def recorder(n_true, n_false, seed=3):
    """A recorder that shows n_true of the board's steps and n_false steps that are not the board's (each 25 ms from
    any chip edge, at chips drawn by chance). Its own clock starts at the wall-clock time 100 s."""
    tick, pc = board()
    chips = np.random.default_rng(seed).choice(np.arange(600, 1380), n_false, replace=False)
    edges = np.sort(np.concatenate([pc[:n_true], 100.0 + 0.05 * chips + 0.025]))
    return edges - 100.0, edges, tick, pc


def test_a_step_counts_as_matched_within_5_ms_of_the_line():
    tick, pc = board()
    x = pc - 100.0
    x[50] += 0.004
    x[60] += 0.006
    n, _chips, sel = clock.match(100.0 + x, x, 1.0, pc, tick)
    assert 50 in sel and 60 not in sel and n == len(x) - 1


def test_the_line_drops_a_step_further_than_3_standard_deviations():
    rng = np.random.default_rng(5)
    x = np.arange(200.0)
    y = 3.0 + 0.05 * x + rng.normal(0.0, 1e-4, 200)
    y[5] += 0.05                                       # a stray step near the start, 500 times the scatter
    a, b, _r, mask = clock.robust_line(x, y)
    assert not mask[5] and mask.sum() >= 195
    assert a == pytest.approx(3.0, abs=5e-5) and b == pytest.approx(0.05, abs=1e-6)
    a_all = np.polyfit(x, y, 1)[1]
    assert abs(a_all - 3.0) > 2 * abs(a - 3.0)         # with the stray step left in, the line's start is further off


def test_the_sync_fails_under_20_steps_or_under_half_of_them():
    for n_true, n_false, good in ((20, 0, True), (20, 20, True), (19, 0, False), (19, 19, False), (20, 21, False)):
        x, edges, tick, pc = recorder(n_true, n_false)
        if good:
            fit = clock._fit_recorder("the robot", x, edges, 1.0, tick, pc)
            assert (fit["steps"], fit["matched"]) == (n_true + n_false, n_true)
        else:
            with pytest.raises(clock.SyncFailure):
                clock._fit_recorder("the robot", x, edges, 1.0, tick, pc)


def test_a_hole_in_the_robots_sync_input_is_carried_by_the_line(tmp_path):
    """4.2 (P09 to P11): the line is fitted on the steps that were seen and used for the whole round."""
    def holes(cols):
        t = cols["time_s"]
        cols["pot1"][(t >= 4.0) & (t < 6.5)] = np.nan      # the input is not read for 2.5 s ...
        cols["pot1"][(t >= 9.0) & (t < 11.0)] = 0.015      # ... and later stays low for 2 s
    facts, _a = rounds.process_round(make_round(tmp_path, edit_cols=holes, emg_offset=0.731, emg_rate=1.00003))
    sy = facts["tech"]["sync"]
    assert facts["tech"]["failure"] == []
    assert S.SYNC_MIN_EDGES <= sy["robot"]["matched"] < 0.8 * sy["emg"]["matched"]
    i = np.array([0.0, 10_000.0, 22_000.0, 30_000.0])     # before, inside and after the holes
    assert clock.emg_sample_to_robot_time(i, sy) == pytest.approx(-0.731 + i / (FS * 1.00003), abs=4e-4)


# ---- 4.5 the maximum ----------------------------------------------------------------------------------------------

def attempts(*rows):
    return [{"test": t, "attempt": str(a), "answer": ans, "start_sample": str(s), "end_sample": str(e)} for t, a, ans, s, e in rows]


def test_the_maximums_window_is_placed_by_its_middle():
    """4.5: the highest 500 ms value whose window MIDDLE lies between "Go" (sample 4500) and "And relax" (8500)."""
    v = np.zeros(12000)
    v[4000:4500] = 1000.0                              # the last half second before "Go"
    rows = attempts(("A", 1, "yes", 4500, 8500))
    peak = level.attempt_peaks(v, FS, 0.0, rows)[0]
    assert peak["used"] and peak["peak_uv"] == pytest.approx(1000.0 * math.sqrt(0.5), rel=1e-6)      # half of that window
    # a masked sample makes the attempt unusable exactly when a window with its middle in the push holds it
    for at, used in ((4200, False), (3980, True), (8990, False), (9010, True)):
        w = v.copy()
        w[at] = np.nan
        assert level.attempt_peaks(w, FS, 0.0, rows)[0]["used"] is used, at


def test_a_maximum_may_come_from_another_muscles_test_and_from_an_attempt_answered_no():
    v = np.zeros(40000)
    v[2000:8000], v[12000:18000], v[22000:28000] = 100.0, 300.0, 900.0
    peaks = level.attempt_peaks(v, FS, 0.0, attempts(("A", 1, "yes", 2000, 8000), ("B", 2, "no", 12000, 18000),
                                                     ("D", 1, "stopped", 22000, 28000)))
    mx, best = level.maximum(peaks)
    assert [(p["test"], p["attempt"]) for p in peaks] == [("A", 1), ("B", 2)]         # a stopped attempt is not used
    assert mx == pytest.approx(300.0) and (best["test"], best["attempt"], best["answer"]) == ("B", 2, "no")
    assert level.maximum_own_test(peaks, "deltoid") == pytest.approx(100.0)            # 9.8 e: its own test only


# ---- 4.6, 4.7 on the pipe, the values that count, the places ------------------------------------------------------

def hand_log(seconds=30.0, rate=500.0):
    """What the muscle functions read of robot.derive(), made by hand: phase 2, on the pipe, at the pipe's middle."""
    n = int(round(seconds * rate))
    return {"t": np.arange(n) / rate, "phase": np.full(n, 2), "on_pipe": np.ones(n, bool), "theta": np.zeros(n),
            "y": np.zeros(n), "direction": np.ones(n, int), "N": np.full(n, 15.0), "slide": np.full(n, 0.1)}


def test_on_the_pipe_from_2_N_through_the_robots_columns():
    cols, _f = fake.robot_table(False, rng=np.random.default_rng(1))
    i = np.flatnonzero(cols["phase"] == 5)[:3]
    cols["contact_N"][i] = [1.999, 2.0, 2.001]
    assert list(robot.derive(dict(cols))["on_pipe"][i]) == [False, True, True]


def test_a_value_counts_by_the_middle_of_its_window():
    """4.7: the middle decides, nothing is asked of the rest of the window. The strip runs from 10 s to 20 s."""
    d = hand_log()
    d["phase"][(d["t"] >= 10.0) & (d["t"] < 20.0)] = 4
    d["on_pipe"][(d["t"] >= 12.0) & (d["t"] < 12.1)] = False
    centres = np.arange(500, 60000 - 500 + 1, 20)                  # the windows' middles, as clean.envelope gives them
    vals = muscle.envelope_values(centres, FIT, d, (4,))
    assert vals["t"].min() == pytest.approx(10.0, abs=0.011) and vals["t"].max() == pytest.approx(19.99, abs=0.011)
    assert len(vals["index"]) == pytest.approx(1000, abs=2)
    assert int((~vals["on_pipe"]).sum()) == pytest.approx(10, abs=1)       # the robot's last sample at or before decides
    t = vals["t"]
    assert vals["reached_out"][(t < 10.235) | (t > 19.765)].all()          # reported, and the value still counts
    assert not vals["reached_out"][((t > 10.265) & (t < 11.73)) | ((t > 12.37) & (t < 19.735))].any()


def test_by_place_samples_off_the_pipe_are_not_used_and_the_floor_is_removed():
    d = hand_log(20.0)
    t = d["t"]
    d["phase"][:] = 5
    d["theta"] = np.where(t < 10.0, -30.0, 20.0)                   # low on the pipe, then at the top
    d["direction"] = np.where(np.floor(t) % 2 == 0, 1, -1)
    d["on_pipe"] = ~((t >= 2.0) & (t < 4.0))                       # off the pipe for 2 s, low on the pipe
    ts = np.arange(int(20 * FS)) / FS
    v = np.where((ts >= 2.1) & (ts < 3.9), 1000.0, 10.0)           # a large signal while the tool is off the pipe
    sums = muscle.place_sums(v, 0.0, FIT, d)
    assert sum(n for _ss, n in sums["low"].values()) / FS == pytest.approx(8.0, abs=0.01)
    assert muscle.place_value(sums["low"], FS, 0.0) == pytest.approx(10.0, rel=1e-6)
    assert muscle.place_value(sums["low"], FS, 6.0) == pytest.approx(8.0, rel=1e-6)       # sqrt(10^2 - 6^2)
    assert muscle.place_value(sums["top"], FS, 6.0) == pytest.approx(8.0, rel=1e-6)


def test_every_round_weighs_the_same_whatever_its_count_of_values():
    p = person(off=100.0, on=75.0)
    _f, a = [r for r in p["rounds"] if not r[0]["help"]][0]
    for k in list(a):
        a[k] = np.concatenate([a[k]] * 3)              # one help-off round holds three times the values ...
    a["env_deltoid"][:] = 200.0                        # ... at twice the level
    off, on = study.person_levels(p, "deltoid", study.opts())
    assert off == pytest.approx(125.0) and on == pytest.approx(75.0)       # all values pooled would give 150


def test_a_persons_place_value_is_the_mean_over_the_rounds_that_have_one():
    p = person()
    off = [f for f, _a in p["rounds"] if not f["help"]]

    def cell(size, n):
        return {"1": [size ** 2 * n, n], "-1": [size ** 2 * n, n]}
    off[0]["place"] = {"deltoid": {"low": cell(10.0, 2000)}}
    off[1]["place"] = {"deltoid": {"low": cell(99.0, 900)}}        # under 0.5 s in both directions: no value
    off[2]["place"] = {"deltoid": {"low": cell(20.0, 2000)}}
    off[3]["place"] = {"deltoid": {}}
    lv_off, lv_on = study.place_levels(p, "deltoid", "low", study.opts())
    assert lv_off == pytest.approx(15.0) and math.isnan(lv_on)


# ---- section 8: the free job --------------------------------------------------------------------------------------

def free_person(root, code, spec, mvc=2000.0):
    """A hand-made person with free rounds only. spec: [(help on, heavy, envelope values in microvolt, seconds, share
    cleaned)]. The screen's log of each round holds the share cleaned in its last row."""
    sdir = os.path.join(str(root), code)
    made = []
    for k, (help_on, heavy, env, seconds, cleaned) in enumerate(spec):
        name = "%s_%02d_free_%s_a1" % (code, 21 + k, "on" if help_on else "off")
        os.makedirs(os.path.join(sdir, name))
        with open(os.path.join(sdir, name, "screen.csv"), "w", encoding="utf-8") as fh:
            fh.write("time_s,patch_clean\n0.0,0.0\n1.0,%.3f\n" % cleaned)
        arr = {"env_" + m: np.asarray(env, np.float32) for m in S.MUSCLES}
        arr["v_on_pipe"] = np.ones(len(env), bool)
        facts = {"name": name, "nr": 21 + k, "kind": "free", "help": help_on, "weight_N": S.W_TOOL if heavy else 0.0,
                 "tech": {"failure": []}, "checks": {"hand_press": 5.0 if help_on else 15.0}, "phase_s": {"7": seconds}}
        made.append((facts, arr))
    levels = {"floor": {m: 0.0 for m in S.MUSCLES}, "mvc": {m: {"main": mvc} for m in S.MUSCLES}}
    return {"session": {"code": code, "dir": sdir, "half": "off_first"}, "levels": levels, "rounds": made}


def test_the_effort_to_finish_and_its_twin_as_numbers(tmp_path):
    """8: E = the sum of a(t) x 10 ms over the round, per percent cleaned; the twin puts the middle value in a(t)'s place."""
    env = [40.0] * 150 + [280.0] * 50                  # 2 % and 14 % of a maximum of 2000 microvolt, 2 s in all
    p = free_person(tmp_path, "T01", [(False, False, env, 2.0, 0.5)])
    row = parts.free_round(p, *p["rounds"][0], study.opts())
    assert row["E_deltoid"] == pytest.approx((150 * 2 + 50 * 14) * 0.01 / 50)          # 0.2 %MVC s per percent cleaned
    assert row["E_mid_deltoid"] == pytest.approx(2.0 * 200 * 0.01 / 50)                # the middle value is 2 %
    assert row["E_uv_deltoid"] == pytest.approx((150 * 40 + 50 * 280) * 0.01 / 50)
    assert row["cleaned_pct"] == pytest.approx(50.0) and row["time_s"] == 2.0 and row["reached"] is False


def test_the_free_jobs_counts(tmp_path, monkeypatch):
    low, high = [40.0] * 200, [80.0] * 200
    people = [
        free_person(tmp_path, "T01", [(False, False, high, 80.0, 0.9), (True, False, low, 60.0, 0.9)]),     # sooner
        free_person(tmp_path, "T02", [(False, False, high, 100.0, 0.7), (True, False, low, 95.0, 0.9)]),    # help off ran out
        free_person(tmp_path, "T03", [(False, False, high, 100.0, 0.6), (True, False, low, 99.0, 0.85)]),   # help on ran out
        free_person(tmp_path, "T04", [(False, False, low, 80.0, 0.9), (True, False, high, 90.0, 0.9)]),     # slower, more effort
    ]
    c = parts.free_job(people)["counts"]["light"]
    assert (c["people"], c["finished_sooner"]) == (4, 2)        # count 2: a help-on round that ran out of time never counts
    assert c["lower_effort"] == 3 and c["third_or_more"] == 4 and c["lower_workload"] == 0       # T04 alone needed more
    assert parts.free_job(people)["counts"]["heavy"]["people"] == 0
    # count 1 for a person whose maximum is not used (4.5): made on the level in microvolt, so that person counts too
    monkeypatch.setattr(S, "P07_SAME_ELECTRODE", "unknown")
    p07 = free_person(tmp_path, "P07", [(False, False, high, 80.0, 0.9), (True, False, low, 60.0, 0.9)])
    res = parts.free_job([p07])
    off, on = res["per_person"]["P07"]
    assert math.isnan(on["E_deltoid"]) and math.isfinite(on["E_uv_deltoid"]) and math.isfinite(on["E_biceps"])
    assert (res["counts"]["light"]["people"], res["counts"]["light"]["lower_effort"]) == (1, 1)
    assert parts.lower_effort({"E_deltoid": math.nan, "E_uv_deltoid": math.nan}, off) is None


# ---- 2.6, 2.4 the conduct table -----------------------------------------------------------------------------------

def test_the_conduct_table_shows_what_2_6_and_2_4_name(tmp_path):
    def edit(runs):
        first = [r for r in runs if r["round_nr"] == 10][0]        # a help-on main round: its first run is lost
        first.update(lost=True)
        runs.append(dict(first, attempt=2, lost=False, folder=first["folder"].replace("_a1", "_a2"), repeat_of=first["folder"] + ": lost"))
        like = [r for r in runs if r["round_nr"] == 3][0]
        runs.append(dict(like, kind="extra", base_kind="learn", extra_nr=1, attempt=1, folder="T01_x1_learn_off_a1"))
    other, as_assigned = "T01_08_main_off_a1", "T01_14_main_off_a1"
    sdir = make_session(tmp_path / "study", "T01", edit=edit,
                        headers={other: {"build_fingerprint": "another"}, as_assigned: {"study_help": "True"}})
    path = os.path.join(sdir, "session.json")
    with open(path, encoding="utf-8") as fh:
        rec = json.load(fh)
    rec.update(build_fp="fake", study_fp="fake", started_iso="2026-01-01T10:00:00")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rec, fh)
    with open(os.path.join(sdir, "session_log.csv"), "w", encoding="utf-8", newline="") as fh:
        log = csv.writer(fh)
        log.writerow(["time_iso", "perf_s", "event", "fields"])
        log.writerow(["2026-01-01T10:00:00.000", 0.0, "session_start", json.dumps({"code": "T01"})])
        log.writerow(["2026-01-01T10:20:00.000", 1200.0, "round_end", json.dumps({"folder": "T01_21_free_off_a1", "how": "clean", "t": 55.2})])
        log.writerow(["2026-01-01T10:30:00.000", 1800.0, "repeat", json.dumps({"folder": "T01_10_main_on_a1", "reason": "lost", "answer": 7})])
        log.writerow(["2026-01-01T11:00:00.000", 3600.0, "session_end", json.dumps({"outcome": "complete"})])
    s = session.load_session(sdir)
    p = {"session": s, "levels": {}, "rounds": [({"name": r["name"], "build_fp": r["build_fp"], "study_fp": r["study_fp"],
                                                  "help_as_run": r.get("help_as_run")}, {}) for r in s["rounds"]]}
    approval = {"build_fp": "fake", "study_fp": "fake", "date": "2026-01-01T09:00:00", "note": "made up"}
    check = "2.4: the approval is dated before the first session's start"
    report.conduct([p], O.Writer(str(tmp_path / "out")), {"T01": {"code": "T01", "main": "BAAB", "free": "off-on"}}, approval)
    row = read_table(tmp_path / "out", "c_sessions")[0]
    assert (row["main order"], row["the order table's"], row["free order"], row["the order table's "]) == ("ABBA", "BAAB", "off-on", "off-on")
    assert (row["runs not complete, help off"], row["runs not complete, help on"]) == ("0", "1")
    assert row["rounds run again"] == "10" and row["extra rounds (not analysed)"] == "T01_x1_learn_off_a1"
    assert (row["rounds that count"], row["runs"]) == ("20", "22")
    assert row["equals the approved version"] == "yes" and row["rounds whose header names another version"] == other
    assert row["rounds counted as assigned, not as run"] == as_assigned
    version = {r["what"]: r["value"] for r in read_table(tmp_path / "out", "c_version")}
    assert version[check] == "yes" and any("differs from the order table" in k for k in version)
    runs_t = read_table(tmp_path / "out", "c_runs")
    assert len(runs_t) == 22 and [r["folder"] for r in runs_t if r["extra round"] == "yes"] == ["T01_x1_learn_off_a1"]
    assert [r["folder"] for r in runs_t if r["lost"] == "yes"] == ["T01_10_main_on_a1"]
    assert os.path.isfile(str(tmp_path / "out" / "02_conduct_first.md"))
    # 2.6: named events and named fields only. How and when a round ended, and an answer, are closed and never listed
    events = read_table(tmp_path / "out", "c_events")
    assert [e["event"] for e in events] == ["session_start", "repeat", "session_end"]
    assert events[1]["fields"] == "folder=T01_10_main_on_a1; reason=lost" and events[2]["fields"] == ""
    assert (row["started"], row["ended"]) == ("2026-01-01T10:00:00.000", "2026-01-01T11:00:00.000")
    # another approved version, dated after the session, and a person the order table does not hold
    report.conduct([p], O.Writer(str(tmp_path / "out2")), {}, dict(approval, date="2026-01-02T09:00:00", build_fp="x"))
    row = read_table(tmp_path / "out2", "c_sessions")[0]
    assert row["equals the approved version"] == "no" and row["the order table's"] == "not in the order table"
    assert {r["what"]: r["value"] for r in read_table(tmp_path / "out2", "c_version")}[check] == "no"


# ---- 9.10 the kept rounds -----------------------------------------------------------------------------------------

def test_a_kept_round_is_used_again_and_made_again_for_another_code_version(tmp_path, monkeypatch):
    sdir = tmp_path / "study" / "T01"
    make_round(sdir)
    with open(str(sdir / "session.json"), "w", encoding="utf-8") as fh:
        json.dump({"code": "T01", "main": "ABBA", "runs": [{"round_nr": 8, "kind": "main", "help": False, "attempt": 1, "extra_nr": None,
                                                            "folder": "T01_08_main_off_a1", "lost": False, "fault": "", "fatal": "",
                                                            "safe_stop": ""}]}, fh)
    writer, said = O.Writer(str(tmp_path / "out")), []

    def go(**kw):
        del said[:]
        return rounds.process_session(str(sdir), str(tmp_path / "no_recordings"), writer, log=said.append, **kw)
    first = go()
    assert said[-1].endswith(": read")
    again = go()
    assert said[-1].endswith(": from the cache")
    assert again["rounds"][0][0]["counts"] == first["rounds"][0][0]["counts"]
    assert np.array_equal(again["rounds"][0][1]["env_deltoid"], first["rounds"][0][1]["env_deltoid"])
    go(use_cache=False)
    assert said[-1].endswith(": read")                             # --no-cache
    monkeypatch.setattr(rounds, "code_fingerprint", lambda: "another version")
    go()
    assert said[-1].endswith(": read")                             # kept by another version of the code: made again
    go()
    assert said[-1].endswith(": from the cache")
    writer.stamp["freeze commit"] = "abc1234"                      # a run with another freeze commit does not take it over
    go()
    assert said[-1].endswith(": read")
    go()
    assert said[-1].endswith(": from the cache")
