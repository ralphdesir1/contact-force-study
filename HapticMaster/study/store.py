"""The session folder (PLAN section 7): its names, session.json, session_log.csv, the answers, the TLX, notes and the
TV's record. No window, no process: the engine calls it, and so do the tests.

    <root>/<code>/                          session_dir
      session.json                          where the session is, for a restart: written whole, then put in place
      session_log.csv                       every step, key, answer, lamp and decision, with its time
      screen.csv                            what the TV showed outside the rounds
      <code>_<nn>_<part>_<setting>_a<k>/    one folder per round attempt (nn: the round's place in the drawn order);
                                            extra rounds <code>_x<m>_<part>_<setting>_a1
        answer.csv, screen.csv, notes       written here; the round's own process, the beat and the helper add theirs
      <code>_gap_<nnn>/                     EMG and sync between the rounds
      <code>_tlx_group<g>.csv               the six TLX answers of one group
      SUMMARY.md                            at the end step: for the session sheet and the journal (render_summary)

Nothing recorded is ever overwritten or renamed. A folder name that is taken moves on to the next number (the attempt,
or the gap's number), and is made at once so that nothing else can take it. A file that exists already makes the next
free name (answer_2.csv, ...).

Every write catches OSError, so a file that cannot be written (disk full, folder gone, no permission) never stops a
session (BUILD_PLAN, review focus 4): the failure is kept, the engine shows it on the laptop, and it goes into
session_log.csv with the session log's own lines that could not be written, in their order, as soon as the log can be
written again. Only the log's lines wait in memory; a lost answer or TV line is named in the log, not kept.
"""
from __future__ import annotations

import csv
import datetime
import itertools
import json
import os
import re
import time
from pathlib import Path

import settings as S

LOG_FILE = "session_log.csv"
STATE_FILE = "session.json"
SCREEN_FILE = "screen.csv"
ANSWER_FILE = "answer.csv"
SUMMARY_FILE = "SUMMARY.md"
LOG_COLUMNS = ("time_iso", "perf_s", "event", "fields")
# what the TV showed and when (PLAN section 7): the time in the round's robot time base (perf_counter minus the round's
# t0, as samples.csv) and in perf_counter seconds; the step's state and the phase sent to the robot; then the screen as
# shown: its texts, the strip in use, the paint left on each strip and the patch's clean share
SCREEN_COLUMNS = ("time_s", "perf_s", "state", "phase", "screen", "big", "words", "warning", "timer", "number", "strips",
                  "active", "paint1_left", "paint2_left", "patch_clean", "question", "marker", "message")


def _iso() -> str:
    return datetime.datetime.now().isoformat(timespec="milliseconds")


def now_iso() -> str:
    """The wall clock as the session log writes it: the summary's start and end."""
    return _iso()


def replace_file(src, dst) -> None:
    """os.replace, tried again (settings.REPLACE_TRIES, REPLACE_PAUSE_S apart) while Windows refuses it with a
    PermissionError: another program (the virus scanner, the search indexer, an editor) has the target open for a
    moment; the end-to-end check saw it once on session.json. Any other error, or the last refusal, is raised."""
    for k in range(S.REPLACE_TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if k >= S.REPLACE_TRIES - 1:
                raise
            time.sleep(S.REPLACE_PAUSE_S)


def _mmss(s) -> str:
    m, sec = divmod(int(round(abs(float(s or 0.0)))), 60)        # 60 s a minute
    return "%d:%02d" % (m, sec)


def _cell(v) -> str:
    """A value as one Markdown table cell: one line, no bar."""
    return " ".join(str("" if v is None else v).split()).replace("|", "/")


def _lamps_text(run: dict) -> str:
    if run.get("lamps_ok") is None:
        return "pending"                                    # not in when the summary was written (the session ended)
    return "OK" if run.get("lamps_ok") else "RED: " + str(run.get("lamps_why") or "")


def render_summary(d: dict) -> str:
    """SUMMARY.md's text, from the engine's summary (Engine._summary): the code and its kind, the date, the start and
    the end, the outcome; the order with every planned round's result; the settings and the fingerprints; every run
    with its folder, lamps and outcome; every repeat with its reason; the cuts, H, the pauses and the extra rounds;
    every red line seen and every file not written. For the session sheet and the journal entry."""
    runs, planned = d.get("runs") or [], d.get("planned") or []
    od, appr = d.get("order") or {}, d.get("approval") or {}
    started, ended = str(d.get("started") or ""), str(d.get("ended") or "")
    status = [p.get("status") for p in planned]
    extras = [r for r in runs if r.get("extra_nr") is not None]
    reds, fails = d.get("reds") or [], d.get("failures") or []
    wd = d.get("help_withdrawn")
    out = ["# Session %s: summary" % d.get("code", "?"), "",
           "For the session sheet and the journal. Written by the session program at the end step.", "",
           "- Code: %s (%s), on %s" % (d.get("code"), d.get("kind"), "the stand-in (no robot)" if d.get("dry")
                                       else "the robot"),
           "- Date: %s; started %s, ended %s (%s minutes)" % (started[:10], started[11:19], ended[11:19],
                                                             d.get("minutes")),
           "- Outcome: %s" % d.get("outcome"),
           "- Planned rounds: %d: %d done, %d lost, %d cut, %d failed and left, %d not run" % (
               len(planned), status.count("done"), status.count("lost"), status.count("cut"), status.count("failed"),
               status.count("not run")),
           "- Runs: %d; repeats: %d; extra rounds: %d" % (len(runs), len(d.get("repeats") or []), len(extras)),
           "- Help off for this person (H): %s" % (
               "yes, after %s, at %s of the session" % (wd.get("after"), _mmss(wd.get("at_s"))) if wd else "no"),
           "- Version: controller %s, study %s; at the start: %s%s" % (
               d.get("build_fp") or "?", d.get("study_fp") or "?", appr.get("level", "not checked"),
               ": " + appr["text"] if appr.get("text") else ""),
           "- Version warnings during the session: %s" % ("; ".join(d.get("mid_warnings") or []) or "none"),
           "- Red lines seen: %d; files not written: %d" % (len(reds), len(fails)), "",
           "## The order", "",
           "Main %s, free job %s, weight block %s; %s steps." % (od.get("main"), od.get("free"),
                                                                 "run" if od.get("weight_block") else "skipped",
                                                                 od.get("steps")), "",
           "| Step | Round | Kind | Help | Runs | Result |", "|---|---|---|---|---|---|"]
    cols = ("step_nr", "round_nr", "kind", "setting", "runs", "result")
    out += ["| %s | %s | %s | %s | %s | %s |" % tuple(_cell(p.get(k)) for k in cols) for p in planned]
    out += ["", "## Settings", "", "| Name | Value | Status |", "|---|---|---|"]
    out += ["| %s | %s | %s |" % (_cell(n), _cell(v), _cell(s)) for n, v, s in d.get("settings") or []]
    ctrl = d.get("controller") or {}
    out += ["", "Controller (settings.CONTROLLER): " + ", ".join("%s %s" % (k, v) for k, v in ctrl.items()) + ".", "",
            "## Every run", "", "| Folder | Kind | Help | Attempt | Lamps | 0 to 10 | Outcome |",
            "|---|---|---|---|---|---|---|"]
    out += ["| %s | %s | %s | %s | %s | %s | %s |" % (
        _cell(r.get("folder")), _cell(r.get("kind")), _cell(r.get("setting")), _cell(r.get("attempt")),
        _cell(_lamps_text(r)), _cell(r.get("answer")), _cell(r.get("outcome"))) for r in runs]
    out += ["", "## Repeats", ""]
    out += ["- %s: %s%s; %s" % (p["folder"], "R, reason %s, " % p["key"] if p.get("key") else "", p["reason"],
                                 p.get("then", "")) for p in d.get("repeats") or []] or ["None."]
    out += ["", "## Cuts", ""]
    out += ["- Step %s (round %s, %s), cut rank %s: cut %s behind the plan, at %s of the session" % (
        c.get("step_nr"), c.get("round_nr"), c.get("part"), c.get("rank"), _mmss(c.get("behind_s")),
        _mmss(c.get("at_s"))) for c in d.get("cuts") or []] or ["None."]
    out += ["", "## Pauses and extra rounds", ""]
    out += (["- Pause at %s of the session, %s long" % (_mmss(p.get("at_s")), _mmss(p.get("s")))
             for p in d.get("pauses") or []]
            + ["- Extra round %s (one more %s round, help %s), not analysed: %s" % (
                r.get("folder"), r.get("base_kind"), r.get("setting"), r.get("outcome")) for r in extras]) or ["None."]
    out += ["", "## Red lines seen", ""]
    out += ["- %s: %s" % (_mmss(t), line) for t, line in reds] or ["None."]
    out += ["", "## Files not written", ""]
    out += ["- %s: %s (%s), %s times" % (f.get("what"), f.get("path"), f.get("error"), f.get("count"))
            for f in fails] or ["None."]
    zero = d.get("zero")
    out += ["", "Sensor zero check after group 2: %s" % (
        ("OK" if zero.get("ok") else "NOT OK") + ": " + str(zero.get("text")) if zero else "not run"), ""]
    return "\n".join(out)


class Store:
    def __init__(self, root, code: str):
        self.root = Path(root)
        self.code = str(code)
        self.session_dir = self.root / self.code
        self.failures: list[dict] = []          # every distinct failed write: what, path, error, count, time
        self.fail_count = 0                     # failed writes so far, repeats included
        self._open: dict = {}                   # failures not yet in the log, by (what, path, error type)
        self._pending: list = []                # log rows and failures waiting to be written, in their order
        self._now = 0.0                         # the perf time of the last log line asked for
        try:
            self.session_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._fail("the session folder", self.session_dir, e)

    # ---- names ----------------------------------------------------------------------------------------------------
    def round_dir(self, step, attempt: int, extra_nr: int | None = None, setting: str | None = None) -> Path:
        """<code>_<nn>_<part>_<setting>_a<k>, or <code>_x<m>_<part>_<setting>_a<k> for an extra round, from attempt k on:
        the first name nobody has, made now. setting is the round's own unless given (Task 7's "withdrawn")."""
        setting = setting or step.round.setting
        if extra_nr is None:
            head = "%s_%02d_%s_%s" % (self.code, step.round_nr, step.part, setting)
        else:
            head = "%s_x%d_%s_%s" % (self.code, extra_nr, step.part, setting)
        return self._new_dir(lambda k: "%s_a%d" % (head, k), attempt, "a round folder")

    def gap_dir(self, n: int) -> Path:
        """<code>_gap_<nnn> from n on: the first number nobody has, made now."""
        return self._new_dir(lambda k: "%s_gap_%03d" % (self.code, k), n, "a gap folder")

    def _new_dir(self, name, first: int, what: str) -> Path:
        for k in itertools.count(max(1, int(first))):
            path = self.session_dir / name(k)
            try:
                path.mkdir(parents=True, exist_ok=False)       # made here and now: a name taken a moment ago moves on
                return path
            except FileExistsError:
                continue
            except OSError as e:                               # not made: the round goes on, its writes fail and log
                self._fail(what, path, e)
                return path

    @staticmethod
    def number_of(folder) -> int:
        """The number a folder name ends with: a round folder's attempt (..._a<k>), a gap folder's number."""
        m = re.search(r"(\d+)$", Path(folder).name)
        return int(m.group(1)) if m else 0

    # ---- the state ------------------------------------------------------------------------------------------------
    def save_state(self, d: dict) -> bool:
        """session.json, whole: written to a temporary file first, then put in place, so a crash never leaves half. A
        moment's refusal of the replace by Windows is tried again (replace_file)."""
        path = self.session_dir / STATE_FILE
        tmp = self.session_dir / (STATE_FILE + ".tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(d, fh, indent=1, default=str)
            replace_file(tmp, path)
            return True
        except OSError as e:
            self._fail("the session state", path, e)
            try:
                tmp.unlink()
            except OSError:
                pass
            return False

    def load_state(self) -> dict | None:
        """The last state saved, or None: no state yet, or one that cannot be read (named in the failures)."""
        path = self.session_dir / STATE_FILE
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as e:
            self._fail("reading the session state", path, e)
            return None
        return d if isinstance(d, dict) else None

    # ---- the session log ------------------------------------------------------------------------------------------
    def log(self, event: str, now: float, **fields) -> bool:
        """One line: the wall clock, perf_counter seconds, the event, its fields as JSON. A line that cannot be written
        waits in memory with any failure before it, and goes in with the next line that can."""
        self._now = now
        self._pending.append([_iso(), "%.6f" % now, event, json.dumps(fields, sort_keys=True, default=str)])
        return self._flush()

    def _flush(self) -> bool:
        path = self.session_dir / LOG_FILE
        try:
            new = not path.exists()
            with open(path, "a", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                if new:
                    w.writerow(LOG_COLUMNS)
                w.writerows(self._row(p) for p in self._pending)
        except OSError as e:
            self._fail("the session log", path, e)
            return False
        for p in self._pending:
            if isinstance(p, dict):
                self._open.pop(p["key"], None)
        self._pending.clear()
        return True

    @staticmethod
    def _row(p):
        if isinstance(p, list):
            return p
        fields = {k: p[k] for k in ("what", "path", "error", "count")}
        return [p["iso"], "%.6f" % p["perf"], "write_failed", json.dumps(fields, sort_keys=True)]

    def _fail(self, what: str, path, err: OSError) -> None:
        """A write that failed: counted, kept, and queued for the log. The same failure again before the log could take
        it only raises its count."""
        self.fail_count += 1
        key = (what, str(path), type(err).__name__)
        if key in self._open:
            self._open[key]["count"] += 1
            return
        f = {"key": key, "what": what, "path": str(path), "error": "%s: %s" % (type(err).__name__, err), "count": 1,
             "iso": _iso(), "perf": self._now}
        self._open[key] = f
        self.failures.append(f)
        self._pending.append(f)

    @property
    def last_failure(self) -> str:
        if not self.failures:
            return ""
        f = self.failures[-1]
        return "%s: %s (%s)" % (f["what"], f["path"], f["error"])

    # ---- files in a folder ----------------------------------------------------------------------------------------
    def write_answer(self, folder, row: dict) -> bool:
        """answer.csv: the 0 to 10 answer and every key on the way, one row."""
        return self._write_new(Path(folder), ANSWER_FILE, [row], "the answer")

    def write_tlx(self, label: str, rows: list) -> bool:
        """<code>_tlx_<label>.csv: the six scales of one TLX. A main group's label is "group2" (P07_tlx_group2.csv, as
        before); a free-job round's is "free_round21" (13 November, after the pilot: a TLX after each free-job round)."""
        return self._write_new(self.session_dir, "%s_tlx_%s.csv" % (self.code, label), rows, "the TLX answers")

    def write_note(self, folder, name: str, text: str) -> bool:
        """A small text file beside a round's files (a repeat's reason); never over one that is there."""
        try:
            with self._create(Path(folder), name, newline=None) as fh:
                fh.write(text)
            return True
        except OSError as e:
            self._fail("a note", Path(folder) / name, e)
            return False

    def write_summary(self, summary: dict) -> bool:
        """SUMMARY.md (render_summary) at the end step; never over a summary that is there (a restart that reaches the
        end step again writes SUMMARY_2.md)."""
        text = render_summary(summary)
        try:
            with self._create(self.session_dir, SUMMARY_FILE, newline=None) as fh:
                fh.write(text)
            return True
        except OSError as e:
            self._fail("the summary", self.session_dir / SUMMARY_FILE, e)
            return False

    def write_screen(self, folder, row: dict) -> bool:
        """One line of screen.csv in the folder (SCREEN_COLUMNS; a column the row leaves out stays empty)."""
        path = Path(folder) / SCREEN_FILE
        try:
            new = not path.exists()
            with open(path, "a", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=SCREEN_COLUMNS, restval="")
                if new:
                    w.writeheader()
                w.writerow(row)
            return True
        except OSError as e:
            self._fail("the TV record", path, e)
            return False

    def _write_new(self, folder: Path, name: str, rows: list, what: str) -> bool:
        try:
            with self._create(folder, name) as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
            return True
        except OSError as e:
            self._fail(what, folder / name, e)
            return False

    @staticmethod
    def _create(folder: Path, name: str, newline=""):
        """A new file: name, else name_2, name_3, ... ; opened "x", so a file that is there is never written over."""
        for k in itertools.count(1):
            path = folder / numbered(name, k)
            try:
                return open(path, "x", newline=newline, encoding="utf-8")
            except FileExistsError:
                continue


def numbered(name: str, k: int) -> str:
    """name for k 1, else name_k before its extension: beats.csv, beats_2.csv, beats_3.csv, ..."""
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    return name if k == 1 else "%s_%d%s%s" % (stem, k, dot, ext)


def free_name(path) -> Path:
    """The first of path, path_2, path_3, ... that does not exist (another process makes the file: it opens it "x")."""
    path = Path(path)
    for k in itertools.count(1):
        cand = path.with_name(numbered(path.name, k))
        if not cand.exists():
            return cand


__all__ = ["Store", "LOG_FILE", "STATE_FILE", "SCREEN_FILE", "ANSWER_FILE", "SUMMARY_FILE", "LOG_COLUMNS",
           "SCREEN_COLUMNS", "now_iso", "render_summary", "replace_file", "numbered", "free_name"]
