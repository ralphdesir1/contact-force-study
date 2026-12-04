"""Which runs enter (plan 4.1), the order of off and on, the groups (9.2), and the conduct facts (2.6).

A round's kind, help setting and tool weight come from the header of its samples.csv, never from a folder name.
The session record (session.json, runs[]) says which runs there are and which of them are complete.
"""
from __future__ import annotations

import os

from . import files

CONDUCT_FIELDS = ("round_nr", "kind", "base_kind", "analysed", "setting", "help", "attempt", "extra_nr", "repeat_of",
                  "folder", "fault", "fatal", "safe_stop", "lost", "skipped", "repeat", "u", "shake", "log_full")
# Not read here: a run's "answer" and "lamps", and for free rounds how and when the round ended (results; plan 2.6).


def run_is_complete(run) -> bool:
    """4.1: the run is not lost, has no fault and was not stopped."""
    return not run.get("lost") and not run.get("fault") and not run.get("fatal") and not run.get("safe_stop")


def load_session(session_dir):
    """The session as a dict: its code, the order, every run (conduct fields only), and for every round number the run
    that counts: the last complete one (4.1), with its identity read from the header of its samples.csv."""
    rec = files.read_json(os.path.join(session_dir, "session.json"))
    code = rec.get("code") or os.path.basename(os.path.normpath(session_dir))
    runs = [{k: r.get(k) for k in CONDUCT_FIELDS} for r in rec.get("runs", [])]
    by_round = {}
    for r in runs:
        if r.get("extra_nr") is not None:            # extra rounds are not analysed (4.1)
            continue
        by_round.setdefault(int(r["round_nr"]), []).append(r)
    rounds, problems = [], []
    for nr in sorted(by_round):
        complete = [r for r in by_round[nr] if run_is_complete(r)]
        if not complete:
            problems.append("round %d has no complete run" % nr)
            continue
        run = sorted(complete, key=lambda r: int(r.get("attempt") or 1))[-1]      # the last one: the highest attempt
        folder = os.path.join(session_dir, run["folder"])
        csv_path = os.path.join(folder, "samples.csv")
        if not os.path.isfile(csv_path):
            problems.append("round %d: %s has no samples.csv" % (nr, run["folder"]))
            continue
        meta, _cols, _n = files.robot_header(csv_path)
        ident = files.round_identity(meta)
        if ident["help"] != bool(run.get("help")) or ident["kind"] != (run.get("kind") or ""):
            problems.append("round %d: the header says %s, help %s; the session record says %s, help %s"
                            % (nr, ident["kind"], ident["help"], run.get("kind"), run.get("help")))
        rounds.append({"nr": nr, "folder": folder, "name": run["folder"], "n_runs": len(by_round[nr]),
                       "kind": ident["kind"], "help": ident["help"], "weight_N": ident["weight_N"],
                       "attempt": ident["attempt"], "end": ident["end"], "meta": meta,
                       "build_fp": ident["build_fp"], "study_fp": ident["study_fp"]})
    extras = [r for r in runs if r.get("extra_nr") is not None]      # extra rounds: never analysed (4.1); named in 2.6
    out = {"code": code, "dir": os.path.abspath(session_dir), "main_order": rec.get("main", ""), "extras": extras,
           "free_order": rec.get("free", ""), "runs": runs, "rounds": rounds, "problems": problems,
           "help_withdrawn": bool(rec.get("help_withdrawn")), "pauses": rec.get("pauses", []),
           "cuts": rec.get("cuts", []), "zero": rec.get("zero", {}), "approval": rec.get("approval", {}),
           "build_fp": rec.get("build_fp", ""), "study_fp": rec.get("study_fp", ""), "started": rec.get("started_iso", "")}
    out.update(order_and_groups(out))
    return out


def of_kind(session, kind):
    return [r for r in session["rounds"] if r["kind"] == kind]


def order_and_groups(session):
    """The order half (9.2) and each main round's group and place in its group.

    A group is the rounds of one letter of the session's main order (ABBA or BAAB: A = help off, B = help on). The
    groups and "the first round after a switch of setting" are taken from the session as it was planned (every round
    number of the session record with the setting it was assigned), so that a round without a complete run does not
    shift the others (9.9). The order table's letter and the header's help setting must agree; if they do not, that is
    reported, the header decides the setting and the group stays the letter's."""
    order = (session.get("main_order") or "").upper()
    info = {"half": None, "n_groups": 0, "per_group": 0}
    planned = {}                                     # round number -> (kind, help as assigned)
    for r in session["runs"]:
        if r.get("extra_nr") is None and r.get("round_nr") is not None:
            planned.setdefault(int(r["round_nr"]), (r.get("kind"), bool(r.get("help"))))
    by_nr = {r["nr"]: r for r in session["rounds"]}
    prev = None
    for nr in sorted(planned):                       # the first round after a switch of setting (9.2, 9.8 c and h)
        if nr in by_nr:
            by_nr[nr]["after_switch"] = prev is not None and planned[nr][1] != prev
        prev = planned[nr][1]
    main = of_kind(session, "main")
    main_nrs = [nr for nr in sorted(planned) if planned[nr][0] == "main"]
    n_groups = len(order)
    if not main:
        pass
    elif n_groups and main_nrs and len(main_nrs) % n_groups == 0 and all(r["nr"] in main_nrs for r in main):
        per = len(main_nrs) // n_groups
        for r in main:
            i = main_nrs.index(r["nr"])
            r["group"], r["in_group"] = i // per + 1, i % per + 1
            _as_assigned(session, r, order[i // per] == "B")
        info.update(n_groups=n_groups, per_group=per)
        if order in ("ABBA", "BAAB"):
            info["half"] = "off_first" if order == "ABBA" else "on_first"
    else:                                            # no usable order table (a rehearsal): groups by runs of a setting
        g, k, last = 0, 0, None
        for r in main:
            if r["help"] != last:
                g, k, last = g + 1, 0, r["help"]
            k += 1
            r["group"], r["in_group"] = g, k
        info.update(n_groups=g, per_group=0)
    # the weight block runs in the main order, one round per letter (section 7)
    weight_nrs = [nr for nr in sorted(planned) if planned[nr][0] == "weight"]
    if len(order) and len(weight_nrs) == len(order):
        for r in of_kind(session, "weight"):
            if r["nr"] in weight_nrs:
                _as_assigned(session, r, order[weight_nrs.index(r["nr"])] == "B")
    return info


def _as_assigned(session, r, letter_on):
    """4.1, "as assigned": every round counts under the setting the order table gave it, also if the help had been
    switched off or stopped. When the header says another setting than the order table, the round counts as assigned,
    what the header said is kept as "help_as_run", and the difference is reported."""
    if letter_on != r["help"]:
        session["problems"].append("round %d: the order table gave help %s, the header says %s; the round counts as assigned (4.1)"
                                   % (r["nr"], "on" if letter_on else "off", "on" if r["help"] else "off"))
        r["help_as_run"], r["help"] = r["help"], letter_on


def enters_main(session) -> bool:
    """9.9: a person enters with at least one complete main round in each of the four groups."""
    groups = {r.get("group") for r in of_kind(session, "main")}
    return session.get("half") is not None and groups >= {1, 2, 3, 4}
