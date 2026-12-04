"""Plan 4.1 and 9.2 on made-up session records: which runs enter, the header decides kind, setting and weight, the last
complete run counts, the order half, the groups, the first round after a switch; and the readers' tolerance."""
import json
import os

import numpy as np
import pytest

import fake
from emgstudy import files, session, study
from emgstudy import settings as S


def make_session(root, code, order="ABBA", per_group=2, edit=None, headers=None):
    """A session folder with session.json and, per round, a samples.csv that holds its header only."""
    sdir = os.path.join(str(root), code)
    os.makedirs(sdir, exist_ok=True)
    plan = [("feel", False, 0.0), ("learn", False, 0.0), ("learn", False, 0.0), ("first", False, 0.0), ("first", True, 0.0),
            ("teach", True, 0.0), ("teach", True, 0.0)]
    plan += [("main", c == "B", 0.0) for c in order for _ in range(per_group)]
    plan += [("weight_warmup", False, S.W_TOOL)] + [("weight", c == "B", S.W_TOOL) for c in order]
    runs = []
    for nr, (kind, help_on, weight) in enumerate(plan, start=1):
        part = "weight" if kind == "weight_warmup" else kind
        name = "%s_%02d_%s_%s_a1" % (code, nr, part, "on" if help_on else "off")
        runs.append({"round_nr": nr, "kind": kind, "base_kind": kind, "setting": "on" if help_on else "off", "help": help_on,
                     "attempt": 1, "extra_nr": None, "repeat_of": "", "folder": name, "fault": "", "fatal": "",
                     "safe_stop": "", "lost": False})
    if edit:
        edit(runs)
    for r in runs:
        os.makedirs(os.path.join(sdir, r["folder"]), exist_ok=True)
        h = fake.header(code, r["folder"], r["kind"], r["help"], S.W_TOOL if "weight" in r["kind"] else 0.0, r["attempt"])
        if headers and r["folder"] in headers:
            h.update(headers[r["folder"]])
        with open(os.path.join(sdir, r["folder"], "samples.csv"), "w", encoding="utf-8") as fh:
            fh.write("".join("# %s: %s\n" % kv for kv in h.items()) + "time_s,pot1\n")
    with open(os.path.join(sdir, "session.json"), "w", encoding="utf-8") as fh:
        json.dump({"code": code, "main": order, "free": "off-on", "runs": runs, "help_withdrawn": False}, fh)
    return sdir


def test_kind_setting_and_weight_come_from_the_header_not_the_name(tmp_path):
    s = session.load_session(make_session(tmp_path, "T01"))
    warm = [r for r in s["rounds"] if r["nr"] == 16][0]
    assert "weight_off" in warm["name"] and warm["kind"] == "weight_warmup" and warm["weight_N"] == S.W_TOOL
    assert [r["kind"] for r in s["rounds"]].count("weight") == 4 and s["problems"] == []


def test_as_assigned_when_the_header_and_the_order_table_differ(tmp_path):
    """4.1: every round counts under the setting the order table gave it. A main round and a weight round whose header
    says another setting count as assigned; what the header said is kept, and the difference is reported."""
    main_name, weight_name = "T02_10_main_on_a1", "T02_18_weight_on_a1"
    s = session.load_session(make_session(tmp_path, "T02", headers={main_name: {"study_help": "False"}, weight_name: {"study_help": "False"}}))
    for name in (main_name, weight_name):
        r = [x for x in s["rounds"] if x["name"] == name][0]
        assert r["help"] is True and r["help_as_run"] is False
    assert sum("counts as assigned" in p for p in s["problems"]) == 2
    clean = session.load_session(make_session(tmp_path, "T02b"))
    assert clean["problems"] == [] and not any("help_as_run" in r for r in clean["rounds"])


def test_the_last_complete_run_counts(tmp_path):
    def edit(runs):
        first = [r for r in runs if r["round_nr"] == 5][0]
        first.update(lost=True)                                                  # the first run broke
        runs.append(dict(first, attempt=2, lost=False, folder=first["folder"].replace("_a1", "_a2"), repeat_of=first["folder"]))
        runs.append(dict(first, attempt=3, lost=False, safe_stop="U", folder=first["folder"].replace("_a1", "_a3")))   # a later run that was stopped
        [r for r in runs if r["round_nr"] == 9][0].update(fault="link lost")     # a round with no complete run at all
    s = session.load_session(make_session(tmp_path, "T03", edit=edit))
    r5 = [r for r in s["rounds"] if r["nr"] == 5][0]
    assert r5["name"].endswith("_a2") and r5["n_runs"] == 3 and r5["attempt"] == 2
    assert 9 not in [r["nr"] for r in s["rounds"]] and any("round 9 has no complete run" in p for p in s["problems"])
    assert len(s["runs"]) == 20 + 2                                              # every run stays in the conduct facts


def test_an_extra_round_is_not_analysed_and_never_counts_as_a_round(tmp_path):
    """4.1, 2.5 (P06). The shape is the session program's own (study/engine.py, Run.record and extra_spec; store.py,
    round_dir): an extra round is a run with extra_nr set, kind "extra", the round_nr of the round it is like, attempt 1,
    in a folder <code>_x<m>_<part>_<setting>_a1."""
    def edit(runs):
        like = [r for r in runs if r["round_nr"] == 3][0]                       # one more round like round 3 (learn)
        runs.append(dict(like, kind="extra", base_kind="learn", extra_nr=1, attempt=1, folder="T11_x1_learn_off_a1"))
        like8 = [r for r in runs if r["round_nr"] == 8][0]                      # and one like main round 8, with the help ON
        runs.append(dict(like8, kind="extra", base_kind="main", extra_nr=2, attempt=1, setting="on", help=True, folder="T11_x2_main_on_a1"))
    s = session.load_session(make_session(tmp_path, "T11", edit=edit))
    r3, r8 = ([r for r in s["rounds"] if r["nr"] == n][0] for n in (3, 8))
    assert r3["name"] == "T11_03_learn_off_a1" and r3["n_runs"] == 1           # the extra round did not take round 3's place
    assert r8["name"] == "T11_08_main_off_a1" and r8["help"] is False and s["problems"] == []
    assert [e["folder"] for e in s["extras"]] == ["T11_x1_learn_off_a1", "T11_x2_main_on_a1"]
    assert len(s["rounds"]) == 20 and not any("_x" in r["name"] for r in s["rounds"])
    assert (s["half"], s["n_groups"], s["per_group"]) == ("off_first", 4, 2)


def test_a_second_run_counts_also_when_the_first_was_whole(tmp_path):
    """2.5 (P10 round 5): the first run was a complete run that lacked only the sync; the second run counts because it
    is the last. "Last" is the highest attempt, whatever the order of the list (review C4)."""
    def edit(runs):
        first = [r for r in runs if r["round_nr"] == 5][0]
        second = dict(first, attempt=2, folder=first["folder"].replace("_a1", "_a2"), repeat_of=first["folder"] + ": no sync")
        runs.insert(0, second)                                                  # the list is not in order of attempt
    s = session.load_session(make_session(tmp_path, "T12", edit=edit))
    r5 = [r for r in s["rounds"] if r["nr"] == 5][0]
    assert r5["name"].endswith("_a2") and r5["attempt"] == 2 and r5["n_runs"] == 2


def test_run_is_complete():
    ok = {"lost": False, "fault": "", "fatal": "", "safe_stop": ""}
    assert session.run_is_complete(ok)
    for key, val in (("lost", True), ("fault", "x"), ("safe_stop", "U"), ("fatal", "x")):
        assert not session.run_is_complete(dict(ok, **{key: val}))


def test_order_half_groups_and_place_in_group(tmp_path):
    s = session.load_session(make_session(tmp_path, "T04", "ABBA"))
    main = session.of_kind(s, "main")
    assert s["half"] == "off_first" and (s["n_groups"], s["per_group"]) == (4, 2)
    assert [(r["group"], r["in_group"], r["help"]) for r in main] == [(1, 1, False), (1, 2, False), (2, 1, True), (2, 2, True),
                                                                        (3, 1, True), (3, 2, True), (4, 1, False), (4, 2, False)]
    s = session.load_session(make_session(tmp_path, "T05", "BAAB"))
    assert s["half"] == "on_first" and [r["help"] for r in session.of_kind(s, "main")] == [True, True, False, False, False, False, True, True]
    s = session.load_session(make_session(tmp_path, "T06", "ABBA", per_group=3))           # the pilot's layout
    assert (s["n_groups"], s["per_group"]) == (4, 3) and [r["group"] for r in session.of_kind(s, "main")] == [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4]


def test_first_round_after_a_switch_18_help_off_and_12_help_on(tmp_path):
    """Plan 9.2: over twelve people help off has 18 first rounds after a switch of setting and help on has 12, because
    the taught rounds (help on) come before the first group."""
    off = on = 0
    for i in range(12):
        s = session.load_session(make_session(tmp_path, "S%02d" % i, "ABBA" if i < 6 else "BAAB"))
        for r in session.of_kind(s, "main"):
            if r["after_switch"]:
                off += not r["help"]
                on += r["help"]
    assert (off, on) == (18, 12)


def test_who_enters(tmp_path):
    person = lambda s: {"session": s, "rounds": [({"kind": r["kind"], "help": r["help"], "group": r.get("group"), "tech": {"failure": []}}, {}) for r in s["rounds"]]}
    s = session.load_session(make_session(tmp_path, "T07"))
    assert study.enters(person(s)) and session.enters_main(s)

    def lose_group_3(runs):
        for r in runs:
            if r["round_nr"] in (12, 13):
                r.update(lost=True)
    s = session.load_session(make_session(tmp_path, "T08", edit=lose_group_3))
    assert not study.enters(person(s))                                          # 9.9: a round in each of the four groups
    p = person(session.load_session(make_session(tmp_path, "T09")))
    p["rounds"][7][0]["tech"]["failure"] = ["the sync fails"]                   # one technical failure: the group still has a round
    assert study.enters(p) and len(study.rounds_of(p, "main")) == 7


def test_a_missing_main_round_keeps_the_groups_of_the_others(tmp_path):
    """9.9: with one main round missing the person still enters, and the other rounds keep their group, their place in
    the group and their "first round after a switch"."""
    def lose_round_10(runs):                      # the first round of group 2 (help on) has no complete run
        [r for r in runs if r["round_nr"] == 10][0].update(fault="link lost")
    s = session.load_session(make_session(tmp_path, "T10", "ABBA", edit=lose_round_10))
    main = session.of_kind(s, "main")
    assert [r["nr"] for r in main] == [8, 9, 11, 12, 13, 14, 15]
    assert [(r["group"], r["in_group"]) for r in main] == [(1, 1), (1, 2), (2, 2), (3, 1), (3, 2), (4, 1), (4, 2)]
    assert s["half"] == "off_first" and (s["n_groups"], s["per_group"]) == (4, 2)
    assert [r["after_switch"] for r in main] == [True, False, False, False, False, True, False]     # round 10 was the switch, and it is gone
    person = {"session": s, "rounds": [({"kind": r["kind"], "help": r["help"], "group": r.get("group"), "tech": {"failure": []}}, {}) for r in s["rounds"]]}
    assert study.enters(person)


def test_header_without_a_help_setting_is_an_error():
    with pytest.raises(ValueError):
        files.round_identity({"study_kind": "main"})
    ident = files.round_identity({"study_kind": "free", "study_help": "False", "tool_weight_N": "24.5", "study_attempt": "2"})
    assert ident == {**ident, "kind": "free", "help": False, "weight_N": 24.5, "attempt": 2}


def test_tables_with_an_empty_field_or_a_cut_last_row(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("# a: 1\na,b,c\n1,2,3\n4,,6\n7,8,9\n10,11")                    # an empty field; a last row that was cut
    arr, dropped = files.load_table(str(p), 2, (0, 1, 2), 3)
    assert dropped == 1 and arr.shape == (3, 3) and np.isnan(arr[1, 1]) and arr[2, 2] == 9
    meta, cols, n = files.robot_header(str(p))
    assert meta == {"a": "1"} and cols == ["a", "b", "c"] and n == 2
    with pytest.raises(KeyError):
        files.read_robot(str(p), want=("a", "pot1"))


def test_finding_the_maximum_effort_recording_and_the_pauses(tmp_path):
    rec = tmp_path / "recordings"
    assert files.find_mvc_folder(str(rec), "T01") is None
    (rec / "20260101_090000_T01_MVC").mkdir(parents=True)
    (rec / "20260101_080000_T01_check").mkdir()
    (rec / "20260101_090000_T011_MVC").mkdir()
    assert files.find_mvc_folder(str(rec), "T01").endswith("20260101_090000_T01_MVC")
    (rec / "20260102_090000_T01_MVC").mkdir()
    with pytest.raises(ValueError):
        files.find_mvc_folder(str(rec), "T01")
    sdir = tmp_path / "T01"
    for k in (1, 2, 3):
        (sdir / ("T01_gap_%03d" % k) / "emg").mkdir(parents=True)
        (sdir / ("T01_gap_%03d" % k) / "emg" / "recording.csv").write_text("x")
    (sdir / "helper_start").mkdir()
    (sdir / "T01_gap_004").mkdir()                                 # a pause folder without a recording keeps its place
    got = files.gap_folders(str(sdir), "T01")
    assert [(n, os.path.basename(g)) for n, g in got] == [(2, "T01_gap_002"), (3, "T01_gap_003"), (4, "T01_gap_004")]    # every one but the first
    for k in range(5, 28):                                         # a session with a round run again has more than 25
        (sdir / ("T01_gap_%03d" % k)).mkdir()
    assert [n for n, _g in files.gap_folders(str(sdir), "T01")] == list(range(2, 28))
