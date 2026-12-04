"""The guards (plan 3, 9.10, 14): the blind, the frozen files, the data seal, and "write only into the output folder"."""
import json
import os
import re
import subprocess

import pytest

import run_analysis
from emgstudy import guard, out as O
from emgstudy import settings as S


def test_which_codes_are_participants():
    """A participant's code in any case, and also inside a longer name (review C18)."""
    assert all(guard.is_participant(c) for c in ("P01", "P07", "P12", " P03 ", "p03", "P03_copy", "copy of p11", "x-P05"))
    assert not any(guard.is_participant(c) for c in ("PILOT1", "REH1", "REH4", "T01", "P1", "P001", "XP01", "SP12", ""))


def test_a_round_header_with_a_participants_code_is_refused_in_a_blind_run():
    """The second lock, under the entry point: whatever the folder and the session record are called."""
    session = {"code": "REH9", "rounds": [{"meta": {"study_code": "REH9"}}, {"meta": {"study_code": "P06"}}]}
    with pytest.raises(guard.BlindError):
        guard.refuse_participant_headers(session, blind=True)
    guard.refuse_participant_headers(session, blind=False)
    guard.refuse_participant_headers({"code": "REH9", "rounds": [{"meta": {"study_code": "REH9"}}]}, blind=True)


def test_the_real_run_passes_no_switch(tmp_path):
    """Plan 13.1, 14: with the freeze commit P07's electrode is taken from settings.py; a switch is refused."""
    d = tmp_path / "T01"
    d.mkdir()
    (d / "session.json").write_text(json.dumps({"code": "T01", "runs": []}))
    with pytest.raises(guard.BlindError, match="passes no switch"):
        run_analysis.run([str(d)], str(tmp_path / "out"), freeze_commit="abc1234", p07_same_electrode="yes")
    assert not (tmp_path / "out").exists()
    assert not hasattr(S, "MOTOR_NOISE")                  # 4.8: motor noise has no branch and no switch


def test_the_freeze_commit_is_given_by_its_hash_not_by_a_name():
    for name in ("HEAD", "main", "freeze", "HEAD~1"):
        with pytest.raises(guard.BlindError, match="by its hash"):
            guard.check_frozen(name)


def test_a_participant_is_refused_without_the_freeze_commit():
    assert guard.require_allowed(["PILOT1", "REH2"], None) is True              # a blind run
    with pytest.raises(guard.BlindError):
        guard.require_allowed(["PILOT1", "P03"], None)
    assert guard.require_allowed(["P03"], "abc123") is False


def test_the_entry_point_refuses_a_participant_before_reading_anything(tmp_path):
    """Refused on the session's own code, and also on a folder merely named like a participant."""
    for folder, code_in_record in (("P03", "P03"), ("anything", "P11"), ("P05", "REH9")):
        d = tmp_path / folder
        d.mkdir(exist_ok=True)
        (d / "session.json").write_text(json.dumps({"code": code_in_record, "runs": []}))
        with pytest.raises(guard.BlindError):
            run_analysis.run([str(d)], str(tmp_path / "out"), seal=False)
        assert run_analysis.main(["--out", str(tmp_path / "out"), "--no-seal", str(d)]) == 2
    assert not (tmp_path / "out").exists()                                       # nothing was written


def test_the_output_folder_may_not_lie_in_the_data(tmp_path):
    with pytest.raises(guard.SealError):
        guard.check_out_dir(os.path.join(guard.DATA_ROOTS[0], "P01", "analysis"))
    with pytest.raises(guard.SealError):
        guard.check_out_dir(os.path.join(guard.DATA_ROOTS[1], "x"))
    for frozen in (guard.CODE_DIR, guard.PLAN_DIR):                  # a file there would break the frozen-files check
        with pytest.raises(guard.SealError):
            guard.check_out_dir(os.path.join(frozen, "out"))
    session = tmp_path / "T01"
    session.mkdir()
    with pytest.raises(guard.SealError):
        guard.check_out_dir(str(session / "out"), [str(session)])
    assert guard.check_out_dir(str(tmp_path / "out"), [str(session)]) == str(tmp_path / "out")


def test_the_writer_writes_only_inside_its_folder(tmp_path):
    w = O.Writer(str(tmp_path / "out"))
    w.text("a/b.txt", "x")
    assert (tmp_path / "out" / "a" / "b.txt").read_text() == "x"
    with pytest.raises(guard.SealError):
        w.path("..", "escape.txt")
    with pytest.raises(guard.SealError):
        w.path(os.path.join(guard.DATA_ROOTS[0], "P01", "x.txt"))


def test_no_file_is_opened_for_writing_outside_the_writer():
    """Every write of the code goes through out.Writer: no other file of the code opens a file for writing."""
    code_dir = guard.CODE_DIR
    paths = [os.path.join(code_dir, "run_analysis.py")] + [os.path.join(code_dir, "emgstudy", f)
                                                           for f in os.listdir(os.path.join(code_dir, "emgstudy")) if f.endswith(".py")]
    write_call = re.compile(r"""open\([^)\n]*,\s*["'][wax+][bt+]?["']|\.write_text\(|\.write_bytes\(|np\.save|savetxt|os\.remove|os\.rename|shutil\.|os\.makedirs|\.mkdir\(""")
    for p in paths:
        text = open(p, encoding="utf-8").read()
        if os.path.basename(p) == "out.py":
            continue
        assert not write_call.search(text), "%s writes a file outside out.Writer" % os.path.basename(p)


def test_a_blind_table_hides_numbers_and_words():
    t = O.Table("t", "title", ["person", "muscle", "ratio", "reading", "note"], [["T01", "deltoid", 0.8, "a fall is shown", ""],
                                                                                   ["T02", "biceps", float("nan"), True, None]], by_setting=True, note="seen: yes")
    h = t.hidden()
    assert h.rows == [] and h.note == O.BLIND_NOTE and h.title == t.title and h.columns == t.columns
    other = O.Table("t", "title", t.columns, [["T09", "triceps", 1.0, "moved", "x"]] * 7, by_setting=True, note="other").hidden()
    assert (other.rows, other.note) == (h.rows, h.note)             # nothing of the data is left: not a row, not a count


def test_writer_hides_only_in_a_blind_run_and_only_per_setting_tables(tmp_path):
    t_set = O.Table("s", "per setting", ["person", "value"], [["T01", 1.5]], by_setting=True)
    t_free = O.Table("q", "quality", ["person", "value"], [["T01", 2.5]])
    blind = O.Writer(str(tmp_path / "blind"), blind=True)
    blind.table("tables", t_set); blind.table("tables", t_free); blind.json("band.json", {"U": 0.6}, by_setting=True)
    assert "1.5" not in (tmp_path / "blind" / "tables" / "s.csv").read_text() and "T01" not in (tmp_path / "blind" / "tables" / "s.csv").read_text()
    assert O.BLIND_NOTE in (tmp_path / "blind" / "tables" / "s.csv").read_text()
    assert "2.5" in (tmp_path / "blind" / "tables" / "q.csv").read_text()
    assert "0.6" not in (tmp_path / "blind" / "band.json").read_text()
    openly = O.Writer(str(tmp_path / "open"), blind=False, stamp={"freeze commit": "abc"})
    openly.table("tables", t_set); openly.json("band.json", {"U": 0.6}, by_setting=True)
    text = (tmp_path / "open" / "tables" / "s.csv").read_text()
    assert "1.5" in text and "freeze commit: abc" in text                      # the hash is in every output file
    assert "0.6" in (tmp_path / "open" / "band.json").read_text() and "abc" in (tmp_path / "open" / "band.json").read_text()


def _git(args, cwd):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"] + args, cwd=cwd, capture_output=True, text=True)


def test_the_frozen_files_must_equal_the_freeze_commit(tmp_path):
    repo = tmp_path / "repo"
    (repo / "code").mkdir(parents=True)
    (repo / "code" / "a.py").write_text("x = 1\n")
    (repo / "plan.md").write_text("plan\n")
    if _git(["init", "-q"], str(repo)).returncode != 0:
        pytest.skip("git is not available")
    _git(["add", "-A"], str(repo)); _git(["commit", "-q", "-m", "freeze"], str(repo))
    head = _git(["rev-parse", "HEAD"], str(repo)).stdout.strip()
    frozen = (str(repo / "code"), str(repo / "plan.md"))
    assert guard.check_frozen(head[:10], str(repo), frozen) == head
    with pytest.raises(guard.BlindError):
        guard.check_frozen("0000000", str(repo), frozen)                         # not a commit of this repository
    (repo / "code" / "a.py").write_text("x = 2\n")                              # the code changed after the freeze
    with pytest.raises(guard.BlindError):
        guard.check_frozen(head, str(repo), frozen)
    _git(["checkout", "-q", "--", "code/a.py"], str(repo))
    (repo / "code" / "new.py").write_text("y = 1\n")                            # a file added after the freeze
    with pytest.raises(guard.BlindError):
        guard.check_frozen(head, str(repo), frozen)
    os.remove(str(repo / "code" / "new.py"))
    (repo / "other.txt").write_text("x")
    _git(["add", "-A"], str(repo)); _git(["commit", "-q", "-m", "later"], str(repo))
    with pytest.raises(guard.BlindError):
        guard.check_frozen(head, str(repo), frozen)                              # the freeze commit is not the one checked out


def test_the_seal_is_checked_after_the_run_also_when_a_stage_fails(tmp_path, monkeypatch):
    """Review C15: the check after the run may not be skipped by a failure."""
    calls = []
    res = {"unchanged": 3, "changed": 0, "missing": 0, "new": 0, "text": "files in the list: 3; unchanged: 3; CHANGED: 0; MISSING: 0; new since the list: 0"}
    monkeypatch.setattr(guard, "seal_check", lambda *a, **k: calls.append(1) or dict(res))
    d = tmp_path / "T01"
    d.mkdir()
    (d / "session.json").write_text(json.dumps({"code": "T01", "runs": [{"round_nr": 1, "folder": "T01_01_main_off_a1", "attempt": 1}]}))
    (d / "T01_01_main_off_a1").mkdir()
    (d / "T01_01_main_off_a1" / "samples.csv").write_text("# study_kind: main\ntime_s\n")      # no help setting: the reading fails
    with pytest.raises(ValueError):
        run_analysis.run([str(d)], str(tmp_path / "out"), seal=True, recordings_dir=str(tmp_path / "rec"))
    assert len(calls) == 2
    text = (tmp_path / "out" / "order_of_work.txt").read_text()
    assert "the data seal before" in text and "the data seal after" in text
    assert "freeze commit" in (tmp_path / "out" / "seal.txt").read_text()       # the stamp is in this file too (C16)


def test_the_seal_check_is_read_and_compared(tmp_path):
    (tmp_path / "data_seal").mkdir()
    script = tmp_path / "data_seal" / "seal.py"
    line = "files in the list: 10; unchanged: %d; CHANGED: %d; MISSING: %d; new since the list: %d"
    script.write_text("print('checked against list')\nprint(%r %% (10, 0, 0, 3))\n" % line)
    res = guard.seal_check(str(script))
    assert (res["unchanged"], res["changed"], res["missing"], res["new"]) == (10, 0, 0, 3)
    guard.compare_seals(res, dict(res))
    with pytest.raises(guard.SealError):
        guard.compare_seals(res, dict(res, new=4))                               # a file appeared in the data during the run
    script.write_text("print(%r %% (9, 1, 0, 3))\n" % line)
    with pytest.raises(guard.SealError):
        guard.seal_check(str(script))
    script.write_text("print('nothing')\n")
    with pytest.raises(guard.SealError):
        guard.seal_check(str(script))
