#!/usr/bin/env python
"""The one entry point of the analysis (plan 9.10, 14).

    python run_analysis.py --out <output folder> <session folder> [<session folder> ...]

Without --freeze-commit the run is BLIND: a session of a participant (P01 to P12) is refused, and every table that
holds a number or a word of one setting, or one that compares the two, is written without its rows. With
--freeze-commit <hash> the frozen files (this folder, the plan, the arm model, the two scripts behind the plan's 9.7)
must equal that commit; the hash is stamped into every output file. The real run passes no switch: the answer to
the fact of plan 13.1 that has two branches (P07's electrode) is in emgstudy/settings.py, inside the freeze commit.

The order of work is the plan's (section 14, step 5):
    1 quality     the quality report; it splits nothing by setting (4.8)
    2 conduct     the conduct table (2.6)
    3 robot       the robot's side (5); the uptake, and from it the predicted band, written down (6.2)
    4 muscles     the three muscle numbers with every reading (6)
    5 support     the weight block (7), the free job (8), teaching (6.9), felt effort (6.10)
    6 sensitivity the sensitivity analyses a to m (9.8)
--upto <stage> stops after that stage. The real run is two commands: the first with --upto conduct, the second
without --upto; the conduct table is read against plan 2.5 between the two, and no commit is made between them.
The data seal is checked before and after (data_seal/seal.py check), also when a stage fails; the code writes only
into the output folder. From PowerShell, at low priority:
    cmd /c "start /low /b /wait python run_analysis.py --out <folder> <sessions>"
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import os
import platform
import sys

sys.dont_write_bytecode = True

import numpy  # noqa: E402
import scipy  # noqa: E402

from emgstudy import files, guard, out as O, parts, report, rounds, sens, study  # noqa: E402
from emgstudy import settings as S  # noqa: E402

STAGES = ("quality", "conduct", "robot", "muscles", "support", "sensitivity")
ORDER_FILE = "order_of_work.txt"


def session_code(session_dir):
    """The session's code from its record; the folder's own name must not be a participant's either."""
    rec = files.read_json(os.path.join(session_dir, "session.json"))
    return str(rec.get("code") or os.path.basename(os.path.normpath(session_dir)))


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def run(session_dirs, out_dir, freeze_commit=None, seal=True, upto="sensitivity", recordings_dir=None, log=print,
        p07_same_electrode=None, use_cache=True, study_dir=None):
    """Runs the analysis. Returns the results as a dict (also in a blind run; what is WRITTEN is hidden then).
    study_dir: where the study's order table lies (ORDER_TABLE.csv); the default is HapticMaster/study."""
    session_dirs = [os.path.abspath(d) for d in session_dirs]
    codes = [session_code(d) for d in session_dirs] + [os.path.basename(os.path.normpath(d)) for d in session_dirs]
    blind = guard.require_allowed(codes, freeze_commit)
    if not blind and p07_same_electrode is not None:
        raise guard.BlindError("the real run passes no switch: the answer to P07's electrode is taken from "
                               "emgstudy/settings.py, inside the freeze commit (plan 13.1, 14)")
    kept = S.P07_SAME_ELECTRODE
    try:
        if p07_same_electrode is not None:
            S.P07_SAME_ELECTRODE = p07_same_electrode
        return _run(session_dirs, out_dir, freeze_commit, blind, seal, upto, recordings_dir, log, use_cache, study_dir)
    finally:
        S.P07_SAME_ELECTRODE = kept


def _run(session_dirs, out_dir, freeze_commit, blind, seal, upto, recordings_dir, log, use_cache, study_dir):
    stamp = {"plan": "analysis_20261115_plan/ANALYSIS_PLAN.md", "run": now(),
             "freeze commit": freeze_commit or "none: a blind run", "P07 same electrode": S.P07_SAME_ELECTRODE,
             "code": rounds.code_fingerprint(),
             "versions": "python %s, numpy %s, scipy %s" % (platform.python_version(), numpy.__version__, scipy.__version__)}
    if not blind:
        stamp["freeze commit"] = guard.check_frozen(freeze_commit)
        if not seal:
            raise guard.SealError("a run on the participants must check the data seal")
    writer = O.Writer(out_dir, blind=blind, stamp=stamp, session_dirs=session_dirs)
    recordings_dir = recordings_dir or guard.DATA_ROOTS[1]
    study_dir = study_dir or os.path.join(guard.HM_DIR, "study")
    # the record of the order of work: added to, never overwritten, so that the first command's lines stay (14, step 5)
    writer.append(ORDER_FILE, "%s  command: upto %s; sessions %s; %s\n"
                  % (now(), upto, ", ".join(sorted(set(session_code(d) for d in session_dirs))), writer.stamp_line()))
    seal_before = None
    if seal:
        log("checking the data seal ...")
        seal_before = guard.seal_check()
        log("  " + (seal_before["text"].splitlines()[-1] if seal_before["text"] else ""))
        writer.append(ORDER_FILE, "%s  the data seal before: %s\n" % (now(), seal_before["text"].splitlines()[-1]))
    results = {"blind": blind, "stamp": stamp}
    try:
        _stages(session_dirs, writer, results, upto, recordings_dir, study_dir, log, use_cache)
    finally:                                            # the seal is checked after the run, also when a stage fails
        if seal and seal_before is not None:
            log("checking the data seal again ...")
            after = guard.seal_check()
            writer.text("seal.txt", "%s\n\nbefore:\n%s\n\nafter:\n%s\n" % (writer.stamp_line(), seal_before["text"], after["text"]))
            writer.append(ORDER_FILE, "%s  the data seal after: %s\n" % (now(), after["text"].splitlines()[-1]))
            guard.compare_seals(seal_before, after)
    return results


def _stages(session_dirs, writer, results, upto, recordings_dir, study_dir, log, use_cache):
    def done(stage, more=""):
        writer.append(ORDER_FILE, "%s  stage %s is written%s\n" % (now(), stage, more))
        return STAGES.index(stage) >= STAGES.index(upto)

    # ---- reading: each round once. The robot's checks and the envelope values of a round are made here, per round, and
    # kept; no number over rounds or over people exists before the stages below (14, step 5)
    people = []
    for d in session_dirs:
        log("reading %s" % d)
        people.append(rounds.process_session(d, recordings_dir, writer, log=log, use_cache=use_cache))
    results["people"] = people
    report.quality(people, writer)
    if done("quality"):
        return
    approval_path = os.path.join(os.path.dirname(session_dirs[0]), "approval.json")
    approval = files.read_json(approval_path) if os.path.isfile(approval_path) else None
    report.conduct(people, writer, files.read_order_table(os.path.join(study_dir, "ORDER_TABLE.csv")), approval)
    if done("conduct"):
        return
    # ---- the robot's side; the uptake first, and from it the band (6.2)
    entering = [p for p in people if study.enters(p)]
    results["entering"] = [study.code(p) for p in entering]
    results["not_entering"] = [study.code(p) for p in people if not study.enters(p)]
    uptake = study.uptake_of_the_people(entering)
    side = study.robot_side(people)
    results.update(uptake=uptake, robot=side)
    band_text = writer.json("band.json", {"uptake": uptake["U"], "band": uptake["band"], "uptake_shown": uptake["shown"],
                                          "people": results["entering"]}, by_setting=True)
    band_hash = hashlib.sha256(band_text.encode("utf-8")).hexdigest()
    report.robot(people, side, uptake, writer)
    report.robot(people, study.robot_side(people, "first"), None, writer, name="03b_robot_first_try",
                 title="The robot's side: the first-try pair (printed apart)")
    report.robot(people, study.robot_side(people, "weight"), None, writer, name="03c_robot_weight",
                 title="The robot's side: the weight block (printed apart, 7.3)")
    report.robot(people, study.robot_side(people, "free", heavy=True), None, writer, name="03d_robot_free_heavy",
                 title="The robot's side: the free job with the 2.5 kg tool (printed apart, 8)")
    report.robot(people, study.robot_side(people, "free", heavy=False), None, writer, name="03e_robot_free_light",
                 title="The robot's side: the free job with the light tool (printed apart, 8)")
    if done("robot", "; band.json SHA-256 %s, written before any muscle number over the people is made" % band_hash):
        return
    # ---- the muscles (6): only now are the muscle numbers made
    three = study.three_numbers(entering, uptake=uptake)
    met = set(side["met_chain_lines"])
    dose80 = {"three": None, "note": "not made: nobody missed the dose line"}
    if side["lines"]["dose"]["held"] < side["lines"]["dose"]["judged"]:
        stay, left = study.dose_set(entering)
        a, b = study.split(stay, lambda p: 1)
        dose80 = {"people": [study.code(p) for p in stay], "left_out": left, "listed_without_interval": len(a) < 2 or len(b) < 2,
                  "three": study.three_numbers(stay, study.opts(rounds="dose80")) if stay else None}
    results["muscles"] = {
        "three": three, "uptake": uptake, "places": study.by_place(entering),
        "person_by_person": study.person_by_person(entering, three, uptake),
        "three_side": study.three_numbers(entering, phase=S.PHASE_SIDE), "three_updown": study.three_numbers(entering, phase=S.PHASE_UPDOWN),
        "chain": study.numbers_for(entering, lambda p: study.code(p) in met),
        "third": study.numbers_for(entering, lambda p: uptake["per_person"].get(study.code(p), -1) >= S.THIRD),
        "dose80": dose80, "nothing": study.nothing_check(entering), "stiffening": study.stiffening(entering),
        "contact_force": study.contact_force_share(side),
    }
    report.muscles(entering, results["muscles"], writer, band_hash)
    if done("muscles"):
        return
    # ---- the supporting parts
    results["support"] = {"weight": parts.weight_block(entering, uptake_main=uptake), "free": parts.free_job(people),
                          "teaching": parts.teaching(people), "felt": parts.felt_effort(people), "screen": parts.screen_job(people)}
    report.support(people, results["support"], writer)
    if done("support"):
        return
    results["sensitivity"] = sens.all_of_them(entering, three, uptake)
    report.sensitivity(results["sensitivity"], writer)
    done("sensitivity")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sessions", nargs="+", help="session folders (each holds session.json)")
    ap.add_argument("--out", required=True, help="the output folder; nothing is written anywhere else")
    ap.add_argument("--freeze-commit", default=None, help="the hash of the freeze commit; without it the run is blind")
    ap.add_argument("--upto", default="sensitivity", choices=STAGES, help="stop after this stage")
    ap.add_argument("--no-seal", action="store_true", help="skip the data seal check (a blind run only)")
    ap.add_argument("--no-cache", action="store_true", help="read every round again")
    ap.add_argument("--p07-same-electrode", choices=("yes", "no", "unknown"), default=None,
                    help="plan 4.5, 13.1; for blind runs and tests only: the real run takes it from settings.py")
    a = ap.parse_args(argv)
    try:
        res = run(a.sessions, a.out, freeze_commit=a.freeze_commit, seal=not a.no_seal, upto=a.upto,
                  p07_same_electrode=a.p07_same_electrode, use_cache=not a.no_cache)
    except (guard.BlindError, guard.SealError) as exc:
        print("REFUSED: %s" % exc)
        return 2
    print("done: %s%s" % (os.path.abspath(a.out), " (a blind run: per-setting tables have no rows)" if res["blind"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
