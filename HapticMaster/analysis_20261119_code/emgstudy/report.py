"""The tables and the report pages. Each function takes results and a Writer, writes its tables as .csv and one page
as .md.

Blind rule (out.py): a table marked by_setting is written without its rows in a blind run. So that the files of a
blind run cannot show a result in any other way, every table of every page is ALWAYS written (also when its group is
empty), every title is fixed text, and whatever is made from the data sits in the rows or in the note.
"""
from __future__ import annotations

import os

from . import checks, clean, files, out as O, readings as rd
from . import settings as S
from .study import MUSCLES, code, half

T = O.Table
# 4.8, 13.1: named once, on the muscles' page. No number and no reading carries a label for it.
MOTOR_NOISE_LIMIT = ("Motor noise was not checked (4.8): the lab was no longer available. The data are taken as they are. It "
                     "could only matter for the triceps, which is nearly idle and is read as description (6.3); this is a "
                     "limit of the triceps numbers. The triceps' three cells that the arm model predicts idle (table "
                     "m_places) show whether it rises with the help on; such a rise would fit motor noise or stiffening, "
                     "which cannot be told apart.")

# 2.6: the conduct table reads only named events and named fields of the session's log. The log's answer, tlx, lamps,
# round_end and run_done events hold results (for free rounds: how and when the round ended) and are never read.
CONDUCT_EVENTS = (
    "session_start", "session_end", "session_over", "session_resume", "ended_early", "quit", "repeat", "repeat_chosen",
    "round_lost", "round_broke", "extra_start", "extra_set", "extra_cancelled", "extra_dropped", "stop_u", "loop_safe_stop",
    "u_sent_first", "u_sent_straight", "fault_script", "help_withdrawn", "cut", "step_cut", "pause", "pause_end",
    "pause_left_over", "restart_carry_on", "restart_hold", "restored_complete", "program_closed", "program_closes",
    "interrupted", "emergency_save", "emergency_save_failed", "helper_exit", "helper_silent", "helper_silent_end",
    "beat_died", "loop_log_full", "zero_check_not_run", "zero_check_skipped", "version", "version_mid", "approve",
    "approval_written")
CONDUCT_FIELDS = ("folder", "round_nr", "extra_nr", "reason", "key", "kind", "like_step", "step_nr", "back", "state", "to",
                  "then", "code", "main", "free", "level", "cause", "changed", "rank", "part")


def iv(e):
    """An interval as three cells: the estimate and the two ends."""
    if not e:
        return [None, None, None]
    return [e.get("est"), e.get("lo"), e.get("hi")]


def page(writer, name, title, tables, lines=(), keep_first=False):
    """One report page: the tables as they were written, with the stamp on top. keep_first: the first time this page
    is written into an output folder a copy <name>_first.md is kept, which a later command does not overwrite."""
    parts = ["# %s" % title, "", writer.stamp_line(), ""]
    if writer.blind:
        parts += ["Blind run: every table that holds a number or a word of one setting, or one that compares the two, is "
                  "written without its rows.", ""]
    parts += [l for l in lines] + ([""] if lines else [])
    for t in tables:
        parts.append(O.markdown(writer.table("tables", t)))
    text = "\n".join(parts)
    writer.text(name + ".md", text)
    if keep_first and not writer.exists(name + "_first.md"):
        writer.text(name + "_first.md", text)


# ---- the quality report (4.8): splits nothing by setting ----------------------------------------------------------

def quality(people, writer):
    from . import rounds as _rounds, study
    tech = T("q_rounds", "The robot's loop and the sync, per round (4.8)",
             ["person", "round", "kind", "samples a second", "late samples", "samples not whole", "robot rows dropped while reading",
              "muscle rows", "muscle rows dropped while reading", "muscle samples missing", "steps matched (muscle)",
              "left over ms (muscle)", "steps matched (robot)", "left over ms (robot)", "disturbed", "tugs in the recording",
              "tugs touching the strokes", "left out because"])
    pipe = T("q_on_pipe", "Time on the pipe and the values that count, per round (4.7, 4.8)",
             ["person", "round", "share of the strips on the pipe", "values that count", "share whose window reached outside"],
             by_setting=True, note="Listed per round, so it is not written in a blind run.")
    floors = T("q_floors", "Resting levels (4.4), microvolt", ["person", "muscle", "pauses with a floor", "lowest", "highest", "the session's floor"])
    pauses = T("q_pauses", "Resting level of every pause but the first (4.4), microvolt; the pause's number is its folder's own",
               ["person", "pause"] + list(MUSCLES))
    maxima = T("q_maxima", "The maxima (4.5), microvolt",
               ["person", "muscle", "maximum", "from", "own test only", "mean of that test", "attempts not used", "doubted"])
    for p in people:
        c = code(p)
        for facts, _arr in p["rounds"]:
            t = facts["tech"]
            sy = t.get("sync", {})
            e, r = sy.get("emg", {}), sy.get("robot", {})
            # 8: a free round's length is a result. In a blind run every cell that shows how long its recording ran (rows,
            # counts of steps or of samples, a failure text with a count) is hidden; the shares stay.
            closed = writer.blind and facts["kind"] == "free"
            hide = lambda v: (O.HIDDEN if (closed and v not in (None, "")) else v)      # noqa: E731
            steps = lambda x: ("%s of %s" % (x.get("matched"), x.get("steps")) if not closed else      # noqa: E731
                               "%.3f of them" % (x.get("matched", 0) / x["steps"]) if x.get("steps") else "")
            tugs = t.get("tugs") or {}
            tech.add(c, facts["name"], facts["kind"], t.get("robot_rate"), hide(t.get("late")), hide(t.get("not_whole")),
                     hide(t.get("robot_dropped_rows")), hide(t.get("emg_rows")), hide(t.get("emg_dropped_rows")),
                     hide(sum((t.get("emg_missing") or {}).values()) if t.get("emg_missing") else None),
                     steps(e) if e else ("the sync fails" if sy.get("failed") else ""), e.get("left_rms_ms"),
                     steps(r) if r else "", r.get("left_rms_ms"),
                     hide(sum((t.get("disturbed") or {}).values()) if t.get("disturbed") else None),
                     hide(sum(v[0] for v in tugs.values()) if tugs else None), hide(sum(v[1] for v in tugs.values()) if tugs else None),
                     _rounds.failure_words(facts, writer.blind))
            if facts["counts"]:
                pipe.add(c, facts["name"], facts["checks"].get("on_pipe_share"), facts["counts"].get("values_that_count"),
                         facts["counts"].get("reached_out_share"))
        lv = p["levels"]
        numbers = lv.get("pause_numbers") or []
        for k, number in enumerate(numbers):
            pauses.add(c, number, *[(lv["pause_floors"][m][k] if k < len(lv["pause_floors"][m]) else None) for m in MUSCLES])
        for m in MUSCLES:
            pf = [f for f in lv["pause_floors"].get(m, []) if f is not None]
            floors.add(c, m, len(pf), min(pf) if pf else None, max(pf) if pf else None, lv["floor"].get(m))
            mv = lv["mvc"].get(m, {})
            not_used = ["test %s attempt %s: %s" % (a["test"], a["attempt"], a["why"]) for a in lv["mvc_attempts"].get(m, []) if not a["used"]]
            maxima.add(c, m, mv.get("main"), mv.get("from"), mv.get("own_test"), mv.get("mean_of_test"), "; ".join(not_used),
                       study.doubted(p, m))
    lines = ["Guard time T_g (4.3): %.4f s at 2000 samples a second." % clean.guard_time(2000.0),
             "P07's deltoid electrode (4.5, 13.1): %s. Motor noise (4.8, 13.1): not checked; the data are taken as they are."
             % S.P07_SAME_ELECTRODE,
             "The flat rule of 4.1 (a pair under 1 microvolt over the strokes) is not applied to a free round: it has no strokes. "
             "A pair with no usable sample at all leaves a free round out like any other.",
             "A session without a resting floor for a muscle is named below; its floor is then taken as zero."]
    for p in people:
        lines += ["%s: %s" % (code(p), x) for x in p["session"].get("problems", []) + p["levels"].get("problems", [])]
    page(writer, "01_quality", "Quality report (plan 4.8): it splits nothing by setting", [tech, pipe, floors, maxima, pauses], lines,
         keep_first=True)


# ---- the conduct table (2.6) --------------------------------------------------------------------------------------

def conduct(people, writer, order_table=None, approval=None):
    """order_table: {code: row} of the study's order table (study/ORDER_TABLE.csv); approval: the approved program
    version (approval.json beside the session folders), or None."""
    order_table, approval = order_table or {}, approval or {}
    ses = T("c_sessions", "The conduct table: one row per session (2.6)",
            ["person", "started", "ended", "main order", "the order table's", "free order", "the order table's ", "half",
             "rounds that count", "runs", "runs not complete, help off", "runs not complete, help on", "rounds run again",
             "extra rounds (not analysed)", "help switched off", "pauses", "cuts", "zero check", "controller", "session program",
             "equals the approved version", "rounds whose header names another version", "rounds counted as assigned, not as run"])
    runs = T("c_runs", "Every run, also the failed ones (2.6)",
             ["person", "round", "kind", "setting as assigned", "attempt", "extra round", "repeat of", "lost", "fault", "stopped", "folder"])
    events = T("c_events", "The log's start, end, repeat, stop and fault events (2.6): named events and named fields only",
               ["person", "time", "event", "fields"])
    version = T("c_version", "The program version (2.4, 2.6): the approved version against each session",
                ["what", "value"])
    version.add("approved controller fingerprint", approval.get("build_fp"))
    version.add("approved session-program fingerprint", approval.get("study_fp"))
    version.add("approved on", approval.get("date"))
    version.add("the approval's note", approval.get("note"))
    first_start = None
    for p in people:
        s = p["session"]
        log_path = os.path.join(s["dir"], "session_log.csv")
        start = end = ""
        if os.path.isfile(log_path):
            for time_iso, _perf, event, fields in files.read_log(log_path):
                if event == "session_start":
                    start = start or time_iso
                elif event == "session_end":
                    end = time_iso
                if event in CONDUCT_EVENTS:
                    events.add(s["code"], time_iso, event,
                               "; ".join("%s=%s" % (k, fields[k]) for k in CONDUCT_FIELDS if k in fields)[:200])
        start = start or s.get("started") or ""
        first_start = min([x for x in (first_start, start) if x], default=None)
        plain = [r for r in s["runs"] if r.get("extra_nr") is None]
        bad = [r for r in plain if r.get("lost") or r.get("fault") or r.get("fatal") or r.get("safe_stop")]
        by_round = {}
        for r in plain:
            by_round.setdefault(r.get("round_nr"), []).append(r)
        again = sorted(str(nr) for nr, rs in by_round.items() if len(rs) > 1)
        row = order_table.get(s["code"])
        other = sorted(f["name"] for f, _a in p["rounds"]
                       if (f.get("build_fp"), f.get("study_fp")) != (s.get("build_fp"), s.get("study_fp")))
        as_assigned = sorted(f["name"] for f, _a in p["rounds"] if f.get("help_as_run") is not None)
        approved = None if not approval else bool(s.get("build_fp") == approval.get("build_fp") and s.get("study_fp") == approval.get("study_fp"))
        ses.add(s["code"], start, end, s.get("main_order"), row.get("main") if row else "not in the order table",
                s.get("free_order"), row.get("free") if row else "not in the order table", s.get("half"), len(s["rounds"]),
                len(s["runs"]), sum(1 for r in bad if not r.get("help")), sum(1 for r in bad if r.get("help")), ", ".join(again),
                ", ".join(str(r.get("folder")) for r in s.get("extras", [])), s.get("help_withdrawn"), len(s.get("pauses") or []),
                len(s.get("cuts") or []), (s.get("zero") or {}).get("text", "")[:120], s.get("build_fp"), s.get("study_fp"),
                approved, ", ".join(other), ", ".join(as_assigned))
        if row and (row.get("main"), row.get("free")) != (s.get("main_order"), s.get("free_order")):
            version.add("%s: the session's order differs from the order table" % s["code"],
                        "%s, %s against %s, %s" % (s.get("main_order"), s.get("free_order"), row.get("main"), row.get("free")))
        for r in s["runs"]:
            runs.add(s["code"], r.get("round_nr"), r.get("kind"), r.get("setting"), r.get("attempt"),
                     r.get("extra_nr") is not None, r.get("repeat_of"), bool(r.get("lost")), r.get("fault") or r.get("fatal") or "",
                     r.get("safe_stop") or "", r.get("folder"))
    version.add("first session started", first_start)
    version.add("2.4: the approval is dated before the first session's start",
                None if not (approval.get("date") and first_start) else bool(str(approval["date"]) <= str(first_start)))
    page(writer, "02_conduct", "Conduct table (plan 2.6)", [ses, version, runs, events],
         ["Closed and not read here: the answers and the workload marks, the lamps' muscle size, help share and contact share, "
          "SUMMARY.md, the screen logs, and for free rounds how and when the round ended (2.6).",
          "Before the second run command: the rounds run again and the extra rounds above must show what plan 2.5 has on "
          "record (P04 round 7, P10 round 5, P06's extra round)."], keep_first=True)


# ---- the robot's side (5) -----------------------------------------------------------------------------------------

ROBOT_ON = ("dose", "c1_line1", "c1_line2", "c1_line3", "c1_mean_P_out", "c1_err_mid_slide", "c1_err_p95_slide", "c1_err_mid_slow",
            "c1_err_p95_slow", "c1_within_slide", "c1_miss_cut", "c1_miss_slide", "c1_miss_slow", "c4_slide", "c4_still",
            "c4_held_all", "c4_miss_pull", "c4_miss_curve", "c4_miss_guess", "c4_miss_other", "c3_h", "c3_robot_share",
            "c3_override", "c3_pull", "c3_press_below_zero", "c3_p_h_below_zero", "cuts", "time_under_cut_s", "c1_stops",
            "c1_stops_over", "c1_line1_under_1cm", "c1_line1_1_to_5cm", "c1_within5_slide", "c1_line1_samples", "c1_line1_on_pipe")
BOTH = ("dose", "dose_cut", "dose_stopped", "dose_fenced", "dose_ramping", "dose_waiting", "dose_not_seen", "landings",
        "on_pipe_share", "shake_share", "shake_would_fire", "shake_longest_s", "guard_fired_logged", "force_mean", "force_within",
        "force_err_size", "force_err_mean", "force_window", "force_within_1p5", "force_within_0p5", "force_within_no_damper",
        "c2_push", "c2_per_newton", "c2_m", "hand_press", "hand_press_bare", "strokes_side", "strokes_updown",
        "stroke_time_side", "stroke_time_updown", "slide_speed_side", "slide_speed_updown", "dist_size_side",
        "dist_size_updown", "dist_p95_side", "dist_p95_updown", "off_strip_side", "off_strip_updown", "free_slide_speed",
        "free_along_share", "free_covered")
STRIPS = ("c1_line1", "c1_line2", "c1_line3", "c1_err_mid_slide", "c1_err_p95_slide", "c1_err_mid_slow", "c1_err_p95_slow",
          "c1_within_slide", "c4_slide", "c4_still", "c2_push", "c2_per_newton", "c2_m", "c2_stray_along")
C1_CELL_ORDER = ((True, False), (False, False), (True, True), (False, True))


def robot(people, side, uptake, writer, name="03_robot", title="The robot's side (plan section 5): main rounds"):
    per = side["per_person"]
    lines_t = T(name + "_lines", "The lines: how many people held each (5, 5.8)",
                ["line", "held", "of judged", "not judged", "worst person", "its number"], by_setting=True,
                note="Strokes asked: %d sideways and %d up and down, %g s each (5.5)."
                     % (S.STROKES_ASKED[S.PHASE_SIDE], S.STROKES_ASKED[S.PHASE_UPDOWN], S.STROKE_S))
    for key, l in side["lines"].items():
        lines_t.add(l["name"], l["held"], l["judged"], ", ".join(l["not_judged"]), l["worst"][0] if l["worst"] else None,
                    l["worst"][1] if l["worst"] else None)
    cells = T(name + "_c1_cells", "C1: two questions, four cells (5.2)", ["cell", "people", "who"], by_setting=True)
    for key in C1_CELL_ORDER:
        who = side["c1_cells"].get(checks.C1_CELLS[key], [])
        cells.add(checks.C1_CELLS[key], len(who), ", ".join(who))
    who = side["c1_cells"].get("not judged", [])
    cells.add("in no cell: not judged on a question", len(who), ", ".join(who))
    q1, q2 = side["c1_question1"], side["c1_question2"]
    cells.add("question 1 alone: the guess is accurate", q1["yes"], "of %d judged" % q1["judged"])
    cells.add("question 2 alone: its error reached the hand", q2["yes"], "of %d judged" % q2["judged"])
    pp = T(name + "_people", "Per person: lines and the uptake",
           ["person", "half", "dose", "C1 line 1", "C1 line 2", "C1 line 3", "C4", "C2", "C3", "C1 accurate", "C1 error reached the hand",
            "met the chain's lines", "uptake U", "U counting only presses", "push ratio", "push per newton ratio", "worst round's dose",
            "C4 lower band"], by_setting=True)
    on_t = T(name + "_help_on", "Per person, help-on rounds (the mean of the rounds)", ["person"] + list(ROBOT_ON), by_setting=True)
    both = T(name + "_both", "Per person and setting (with the help off the dose columns say whether the help would have been on)",
             ["person", "setting"] + list(BOTH), by_setting=True)
    strips = T(name + "_strips", "Per strip, per person and setting", ["person", "setting", "strip"] + list(STRIPS) +
               ["push ratio on over off", "push per newton ratio"], by_setting=True)
    for p in people:
        c = code(p)
        r = per[c]
        L = r["lines"]
        pp.add(c, half(p), L["dose"], L["c1_line1"], L["c1_line2"], L["c1_line3"], L["c4"], L["c2"], L["c3"], r["c1_accurate"],
               r["c1_reached_hand"], r["met_chain_lines"], r["U"], r["U_plus"], r["push_ratio"], r["per_newton_ratio"],
               r["dose_worst_round"], r["c4_worst_band"])
        on_t.add(c, *[r["on"].get(k) for k in ROBOT_ON])
        for sname in ("off", "on"):
            both.add(c, sname, *[r[sname].get(k) for k in BOTH])
            for tag in ("_side", "_updown"):
                strips.add(c, sname, tag[1:], *[r[sname].get(k + tag) for k in STRIPS],
                           r["push_ratio" + tag] if sname == "on" else None, r["per_newton_ratio" + tag] if sname == "on" else None)
    over = T(name + "_over", "Over the people (9.2)", ["what", "estimate", "low", "high", "note"], by_setting=True)
    if uptake is not None:
        over.add("uptake U", *iv(uptake["U"]), "an uptake is shown: %s; %d handed over a third or more" % (O.fmt(uptake["shown"]), uptake["third_or_more"]))
        over.add("predicted band for the deltoid's saving (6.2)", None, uptake["band"]["low"], uptake["band"]["high"], "written down before the muscle numbers")
    over.add("C4, share within 1.2 N of 15 N, on minus off (5.3)", *iv(side["force_within_diff"]), "supporting, no line")
    over.add("C4, size of the force error, on minus off, N (5.3)", *iv(side["force_err_size_diff"]), "")
    over.add("mean contact force (with the damper term), on minus off, N (5.7, 9.8)", *iv(side["force_mean_diff"]), "")
    over.add("C2, push per newton of contact, on over off (5.4)", *iv(side["per_newton"]), "%d people under 1" % side["per_newton_under_1"])
    over.add("C2, raw push, on over off (5.4)", *iv(side["push"]), "the line is on each person's own ratio")
    for strip, st in side["strips"].items():
        over.add("C2 on the %s strip, push per newton, on over off (5.4)" % strip, *iv(st["per_newton"]), "%d people under 1" % st["per_newton_under_1"])
        over.add("C2 on the %s strip, raw push, on over off (5.4)" % strip, *iv(st["push"]), "")
        for key, h in st["lines"].items():
            over.add("%s on the %s strip: people who hold it" % (key, strip), h["held"], None, None, "of %d judged" % h["judged"])
    for k, e in side["motion_diff"].items():
        over.add("motion kept, %s, on minus off (5.5)" % k, *iv(e), "")
    page(writer, name, title, [lines_t, cells, pp, over, on_t, both, strips])


# ---- the muscles (6) ----------------------------------------------------------------------------------------------

THREE_COLUMNS = ["muscle", "ratio on over off", "low", "high", "people in the ratio", "points on minus off", "low ", "high ",
                 "people in the points", "p", "reading"]


def three_table(name, title, three, with_reading=True, listed=False, note=""):
    """The three numbers as one table. with_reading: True (every muscle's word and its p-value), "deltoid" (the
    deltoid's word only: the weight block, 7.2), or False (numbers beside the main ones: no reading and no p-value;
    5.8, 6.8). listed: a half has fewer than two people: no estimate and no interval either (the people's own numbers
    are in the per-person table). three: None gives a table without rows."""
    t = T(name, title, THREE_COLUMNS, by_setting=True, note=note)
    if not three:
        return t
    for m in MUSCLES:
        mm = three["muscles"][m]
        if listed:
            t.add(m, None, None, None, mm["n_ratio"], None, None, None, mm["n_points"], None, None)
            continue
        word, p = None, None
        if with_reading is True or (with_reading == "deltoid" and m == "deltoid"):
            word = three["readings"].get(m, "")
            p = mm["log_ratio"]["p"] if m == "deltoid" else mm["points"]["p"]
        ratio = iv(mm["ratio"]) if mm["ratio"] else ["not defined", None, None]
        t.add(m, *ratio, mm["n_ratio"], *iv(mm["points"]), mm["n_points"], p, word)
    return t


def group_table(name, title, group, empty_note):
    """A table for a group of people (5.8, 6.8): numbers beside the main ones, with no reading. Always written."""
    if not group or not group.get("three"):
        return three_table(name, title, None, note=(group or {}).get("note") or empty_note)
    note = "people: " + ", ".join(group["people"])
    if group.get("left_out"):
        note += "; left out and named: " + ", ".join(group["left_out"])
    if group["listed_without_interval"]:
        note += "; a half has fewer than two such people, so their numbers are listed per person (table m_people) without an interval"
    return three_table(name, title, group["three"], with_reading=False, listed=group["listed_without_interval"], note=note)


def muscles(people, res, writer, band_hash=""):
    three, places, up = res["three"], res["places"], res["uptake"]
    R = three["readings"]
    main = three_table("m_three", "The three numbers over the whole job (6.2, 6.3)", three)
    read = T("m_readings", "The readings (6.3 to 6.8, 6.11)", ["what", "reading"], by_setting=True)
    for k, label in (("deltoid", "deltoid: is a fall shown (6.3)"), ("press", "deltoid: is the press prediction contradicted (6.3)"),
                     ("press_sentence", "the saving against the press (6.8)"), ("reference", "the size against the 20 % reference (6.4)"),
                     ("biceps", "biceps (6.3)"), ("biceps_addition", "biceps, added sentence"), ("triceps", "triceps (6.3, description)"),
                     ("moved", "the moved reading (6.5)"), ("c5", "what the thesis writes for C5 (6.11)")):
        read.add(label, R.get(k))
    read.add("the muscles that rose (6.5)", ", ".join(R["moved_muscles"]))
    for m, l in three["lines"].items():
        read.add("the largest rise the data do not exclude, %s, points (6.5)" % m, l["largest_rise"])
        read.add("the same as a share of the deltoid's saving in points on the same people (6.5)", l["largest_rise_share"])
    read.add("the mechanism reading, low against top (6.6)", places["mechanism"])
    read.add("the uptake of the people: an uptake is shown (6.8)", up["shown"])
    read.add("the five conditions carried by every C5 sentence (6.11)", rd.C5_CONDITIONS)
    lines = T("m_moved_lines", "The moved line: the same people in every condition (6.5)",
              ["muscle", "people", "mean of x", "low", "high", "mean of x minus a fifth of S", "low ", "high ",
               "mean of x plus a fifth of S", "low  ", "high  ", "the mean line", "left out"], by_setting=True)
    for m, l in three["lines"].items():
        lines.add(m, l["n"], *iv(l["x"]), *iv(l["minus"]), *iv(l["plus"]), l["line"], ", ".join(l["left_out"]))
    per = T("m_people", "Per person", ["person", "half", "muscle", "A off %MVC", "A on %MVC", "A off microvolt", "A on microvolt",
                                       "ratio", "points", "uptake U", "band low", "band high", "LT"], by_setting=True)
    for row in res["person_by_person"]:
        for m in MUSCLES:
            n = three["per_person"][m][row["code"]]
            per.add(row["code"], row["half"], m, n["A_off"], n["A_on"], n["A_off_uv"], n["A_on_uv"], n["ratio"], n["x"],
                    row["U"], row["band_low"], row["band_high"], places["LT_per_person"].get(row["code"]) if m == "deltoid" else None)
    place = T("m_places", "By place (6.6, 6.7): not corrected", ["what", "estimate", "low", "high", "note"], by_setting=True)
    place.add("LT = ln(ratio low) - ln(ratio top), deltoid (6.6)", *iv(places["LT"]), "%s; no LT for: %s" % (places["mechanism"], ", ".join(places["no_LT"]) or "nobody"))
    place.add("the same contrast in points (decides nothing)", *iv(places["LT_points"]), "")
    for (m, pl), cell in places["cells"].items():
        want = {-1: "falls", 1: "rises", 0: "about no change", None: "idle"}[cell["predicted"]]
        place.add("%s, %s, points" % (m, pl), *iv(cell["points"]), "predicted: " + want)
    place.add("cells with the predicted sign", places["predicted_sign_in"], None, None, "of the eight with a direction; no word is attached to this count")
    place.add("the two strips: ln(ratio sideways) - ln(ratio up-and-down, -35 to -5 deg)", *iv(places["strips"]), "supporting, no reading")
    place.add("the number named on 6 November, as a ratio (dropped pick, no reading)", *iv(places["named_6_november"]["ratio"]), "")
    place.add("the number named on 6 November, in points (dropped pick, no reading)", *iv(places["named_6_november"]["points"]), "")
    tabs = [main, read, lines, place, per,
            three_table("m_three_side", "The three numbers on the sideways strip (6.2): numbers beside, no reading", res["three_side"], with_reading=False),
            three_table("m_three_updown", "The three numbers on the up-and-down strip (6.2): numbers beside, no reading", res["three_updown"], with_reading=False),
            group_table("m_chain", "For the people who met the chain's lines: the dose, C1's second question, C4, C2 on the raw push, C3 "
                        "(5.8): numbers beside, no reading", res.get("chain"), "nobody is in this group"),
            group_table("m_third", "For the people who handed over a third of the press or more (6.8): numbers beside, no reading",
                        res.get("third"), "nobody is in this group"),
            group_table("m_dose80", "Without the help-on rounds under a dose of 80 % (5.8): numbers beside, no reading",
                        res.get("dose80"), "not made: nobody missed the dose line")]
    nc = T("m_nothing", "A check that should show nothing (9.6): the later help-off group over the earlier",
           ["half", "muscle", "ratio", "low", "high", "points", "low ", "high ", "people"], by_setting=True)
    for (h, m), e in res["nothing"].items():
        nc.add(h, m, *iv(e["ratio"]), *iv(e["points"]), e["ratio"]["n"])
    st = T("m_stiffening", "Stiffening (6.10): description", ["what", "estimate", "low", "high"], by_setting=True)
    means = res["stiffening"]["means"]
    st.add("shared activation, help off, %MVC (mean over the people)", means["shared_off"], None, None)
    st.add("shared activation, help on, %MVC (mean over the people)", means["shared_on"], None, None)
    st.add("shared activation, on minus off, %MVC", *iv(res["stiffening"]["shared_diff"]))
    st.add("index, help off (mean over the people)", means["index_off"], None, None)
    st.add("index, help on (mean over the people)", means["index_on"], None, None)
    st.add("index, on minus off", *iv(res["stiffening"]["index_diff"]))
    cf = T("m_contact_force", "With the contact force (9.8): beside the main numbers", ["what", "value"], by_setting=True)
    cf.add("share of the deltoid's saving the arm model puts on the force difference", res["contact_force"]["share_of_saving"])
    head = ["The uptake and the band were written down first (6.2): band.json, SHA-256 %s (the same hash stands in "
            "order_of_work.txt, written before this page was made)." % (band_hash or "not made in this command")]
    head.append(MOTOR_NOISE_LIMIT)
    page(writer, "04_muscles", "The muscles (plan section 6)", tabs + [nc, st, cf], head)


# ---- the supporting parts (6.9, 6.10, 7, 8) -----------------------------------------------------------------------

def support(people, res, writer):
    w, fr, te, felt, scr = res["weight"], res["free"], res["teaching"], res["felt"], res["screen"]
    tabs = []
    kl = T("s_known_load", "7.1: a load of known size, heavy over light with the help off (read for the deltoid and the biceps)",
           ["muscle", "ratio", "low", "high", "points", "low ", "high ", "reading"], by_setting=True,
           note="seen (in the deltoid and in the biceps): %s; people: %d. The drift inside the main rounds (9.6) is in the table "
                "m_nothing of 04_muscles: set it beside this rise; the reading is not changed by it (7.1)" % (O.fmt(w["seen"]), len(w["people"])))
    for m in MUSCLES:
        k = w["known_load"][m]
        kl.add(m, *iv(k["ratio"]), *iv(k["points"]), k["reading"])
    tabs.append(kl)
    tabs.append(three_table("s_weight_three", "7.2: the three numbers with the heavy tool (the block's own rounds); the deltoid's "
                            "word is prediction 1", w["block"], with_reading="deltoid"))
    pr = T("s_weight_predictions", "7.2: the predictions with the heavy tool", ["prediction", "reading", "number", "low", "high", "note"], by_setting=True)
    pr.add("1: the deltoid falls with the heavy tool too", w["prediction1"]["reading"], w["prediction1"]["largest_saving_not_excluded"], None, None, "the largest saving the data do not exclude")
    pr.add("2: the same saving in points (y)", w["prediction2"]["reading"], *iv(w["prediction2"]["y"]), w["prediction2"]["addition"] or "")
    pr.add("3: biceps and triceps, the moved rule with S_heavy", w["prediction3"]["reading"], None, None, None, ", ".join(w["prediction3"]["muscles"]))
    for m, e in w["prediction3"]["elbow"].items():
        pr.add("3: the %s's change in points, beside 0.20 S_heavy" % m, "", *iv(e["x"]), "0.20 S_heavy, mean: %s; people: %d" % (O.fmt(e["line"]), e["n"]))
    pr.add("the uptake with the heavy tool", "", *iv(w["uptake_heavy"]["U"]), "")
    if w["uptake_light"]:
        pr.add("the uptake with the light tool", "", *iv(w["uptake_light"]["U"]), "")
    tabs.append(pr)
    wp = T("s_weight_people", "The weight block per person", ["person", "muscle", "A off light", "A on light", "A off heavy", "A on heavy", "U heavy", "percent factor"], by_setting=True)
    for c in w["people"]:
        for m in MUSCLES:
            wp.add(c, m, w["light"][m][c]["A_off"], w["light"][m][c]["A_on"], w["heavy"][m][c]["A_off"], w["heavy"][m][c]["A_on"],
                   w["uptake_heavy"]["per_person"].get(c), w["percent_factor"].get(c) if m == "deltoid" else None)
    tabs.append(wp)
    fc = T("s_free_counts", 'Section 8: "In the free job, [n] of the people ..."', ["tool", "people", "had a lower effort to finish in the deltoid", "finished sooner", "handed over a third or more", "gave a lower mean workload"], by_setting=True,
           note="A round ends at 90 %% clean or after %g s. Count 1 is made on E; for a person whose maximum is not used, on the level in microvolt." % S.FREE_LIMIT_S)
    for tool, c in fr["counts"].items():
        fc.add(tool, c["people"], c["lower_effort"], c["finished_sooner"], c["third_or_more"], c["lower_workload"])
    tabs.append(fc)
    fp = T("s_free_people", "The free job per person and round", ["person", "round", "tool", "help", "time s", "cleaned %", "reached 90 %",
                                                               "E deltoid", "E twin deltoid", "E deltoid in microvolt", "E biceps", "E triceps", "uptake", "workload"],
           by_setting=True)
    for c, rows in fr["per_person"].items():
        for r in rows:
            fp.add(c, r["name"], "heavy" if r["heavy"] else "light", r["help"], r["time_s"], r["cleaned_pct"], r["reached"], r["E_deltoid"],
                   r["E_mid_deltoid"], r["E_uv_deltoid"], r["E_biceps"], r["E_triceps"], r.get("uptake"), r["tlx"])
    tabs.append(fp)
    tt = T("s_teaching", "6.9: before and after teaching, per person", ["person", "what", "round", "value"], by_setting=True)
    for c, row in te["per_person"].items():
        tt.add(c, "uptake, first try against its own help-off partner", None, row.get("U_first_against_partner"))
        for label, nr, u in row["uptake_line"]:
            tt.add(c, "uptake, %s round, against the main help-off rounds" % label, nr, u)
        for m in MUSCLES:
            tt.add(c, "first try, %s, ratio on over off" % m, None, row["first"][m]["ratio"])
            tt.add(c, "first try, %s, points" % m, None, row["first"][m]["x"])
            for k, v in enumerate(row["practice"][m]):
                tt.add(c, "practice, %s, %%MVC, help-off round %d of 3" % (m, k + 1), None, v)
    for m in MUSCLES:
        for k, v in enumerate(te["practice_mean"][m]):
            tt.add("all", "practice, %s, %%MVC, help-off round %d of 3" % (m, k + 1), None, v)
    tabs.append(tt)
    ft = T("s_felt", "6.10 felt effort and 5.7 the screen: per person and setting, no test", ["person", "what", "off", "on"], by_setting=True)
    for c, row in felt.items():
        ft.add(c, "0 to 10 answer, main rounds", row["answer_main_off"], row["answer_main_on"])
        ft.add(c, "0 to 10 answer, weight rounds", row["answer_weight_off"], row["answer_weight_on"])
        ft.add(c, "mean of the six workload scales, main groups", row["workload_off"], row["workload_on"])
        s = scr.get(c, {})
        ft.add(c, "paint left at the round's end", s.get("paint_left_off"), s.get("paint_left_on"))
        for text in sorted(set(s.get("warning_s_off", {})) | set(s.get("warning_s_on", {}))):
            ft.add(c, 'seconds a round under "%s"' % text, s["warning_s_off"].get(text, 0.0), s["warning_s_on"].get(text, 0.0))
    tabs.append(ft)
    head = ['The answer to "Did anything change?" after the first try is on the session sheets, not in a file (6.9).']
    page(writer, "05_support", "The supporting parts (plan 6.9, 6.10, 7, 8)", tabs, head)


# ---- the sensitivity analyses (9.8) -------------------------------------------------------------------------------

def sensitivity(res, writer):
    t = T("x_sensitivity", "The sensitivity analyses (9.8): the main analysis decides every reading",
          ["analysis", "what", "muscle", "ratio", "low", "high", "points", "low ", "high ", "reading", "contradicts the main analysis"], by_setting=True)
    other = T("x_sensitivity_other", "The sensitivity analyses a (low against top), f, h, i and m", ["analysis", "item", "value", "low", "high", "note"], by_setting=True)
    for letter, r in res.items():
        if "compare" in r:
            for m in MUSCLES:
                c = r["compare"][m]
                t.add(letter, r["what"], m, *(iv(c["ratio"]) if c["ratio"] else ["not defined", None, None]), *iv(c["points"]), c["reading"], c["contradicts"])
            t.add(letter, r["what"], "moved reading", None, None, None, None, None, None, r["compare"]["moved"]["reading"], r["compare"]["moved"]["contradicts"])
            if "low_against_top" in r:
                other.add(letter, "low against top, LT (section 15: the same for P05 to P12)", *iv(r["low_against_top"]["LT"]), r["low_against_top"]["reading"])
            if "left_out_in_the_main_analysis" in r:
                other.add(letter, "left out of the numbers in points in the main analysis", ", ".join(r["left_out_in_the_main_analysis"]), None, None, "")
        elif letter == "f":
            for ref, text in r["result"]["reference"].items():
                other.add("f", "the reference at a ratio of %s" % ref, text, None, None, "")
            for pts, x in r["result"]["moved_line"].items():
                other.add("f", "the moved line at %s points: moved reading" % pts, x["moved"], None, None, "contradicts: %s" % O.fmt(x["contradicts"]))
                other.add("f", "the moved line at %s points: biceps reading" % pts, x["biceps"], None, None, "contradicts: %s" % O.fmt(x["biceps_contradicts"]))
        elif letter == "h":
            for m, fit in r["result"].items():
                if fit is None:
                    other.add("h", m, "not fitted", None, None, "too few people or rounds")
                else:
                    other.add("h", "%s: help effect as a ratio" % m, fit["ratio"]["est"], fit["ratio"]["lo"], fit["ratio"]["hi"],
                              "spread of the level %.3g, of the help effect %.3g, of a round %.3g (log scale); contradicts: %s"
                              % (fit["s_u"], fit["s_v"], fit["s"], O.fmt(fit["contradicts"])))
        elif letter == "m":
            for m, x in r["result"].items():
                if x["ratio"]:
                    other.add("m", "%s: ratio" % m, *iv(x["ratio"]), "rank %s, exact coverage %s; contradicts: %s" % (x["ratio"]["rank"], O.fmt(x["ratio"]["coverage"]), O.fmt(x["contradicts"])))
                else:
                    other.add("m", "%s: ratio" % m, "not defined", None, None, "as in the main analysis (9.3)")
                other.add("m", "%s: points" % m, *iv(x["points"]), "rank %s, exact coverage %s" % (x["points"]["rank"], O.fmt(x["points"]["coverage"])))
        else:
            other.add(letter, r["what"], r.get("result"), None, None, "")
    page(writer, "06_sensitivity", "Sensitivity analyses a to m (plan 9.8)", [t, other])
