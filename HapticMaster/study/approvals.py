"""Call 1: the same controller and the same study numbers for every participant (PLAN section 10, call 1).

    fingerprint   a short sha256 over the files' relative paths and bytes, written into every round's header
    approval      a JSON file: the approved fingerprints, each file's own hash, the date, a note, and every earlier approval
    verdict       participant codes: no approval asks, a different version is refused and the changed files are named;
                  pilot and rehearsal codes only warn; during a session (mid) a difference only warns, it never stops a
                  session halfway (Ralph, 11 November)

The controller files are every file of HapticMaster outside study/ that a round loads (the manifest check in
tests/test_round.py reads a real round's modules.txt against this list). The study files are every study module that
runs in a session, and the words and the order table (study_files).
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import settings
from store import replace_file

HM = Path(__file__).resolve().parent.parent          # HapticMaster
CONTROLLER_FILES = (
    "analysis_20261105_build/loop.py", "analysis_20261105_build/controller.py", "analysis_20261105_build/law.py",
    "analysis_20261105_build/safety.py", "analysis_20261105_build/setup_scene.py", "analysis_20261105_build/steps.py",
    "run_controller.py", "surface_normal_estimator.py", "map_orientation.py", "analysis_20261104/stroke_window_law.py",
    "analysis_20261020/feel_pipe_across.py",
    "sim_controller.py",                              # not in the plan's list: run_controller.py imports it, so every round
)                                                     # loads it (the manifest check found it)
STUDY_DATA = ("words.md", "ORDER_TABLE.csv")
STUDY_NOT_IN_A_SESSION = ("stand_in.py", "check_end_to_end.py")      # the stand-in and its checks only
MISSING = "missing"


def controller_files() -> list[Path]:
    return [HM / p for p in CONTROLLER_FILES]


def study_files(folder=None) -> list[Path]:
    """Every study module that runs in a session, found by glob so that a module added later counts at once: every .py
    in study/ (not in tests/) but the stand-in's, and the words and the order table. round_session.py and round_proc.py
    run inside the robot's process; the lock is about every participant getting the same session (controller ruling,
    11 November). `folder` is study/ unless a check gives a copy."""
    folder = HM / "study" if folder is None else Path(folder)
    found = sorted(p for p in folder.glob("*.py") if p.name not in STUDY_NOT_IN_A_SESSION)
    return found + [folder / name for name in STUDY_DATA]


def _rel(path, root) -> str:
    p = Path(path).resolve()
    try:
        return p.relative_to(Path(root).resolve()).as_posix()
    except ValueError:                                # outside the root: the whole path, still the same every time
        return p.as_posix()


def _read(path) -> bytes | None:
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        return None


def fingerprint(paths, root=None) -> str:
    """sha256 over the files sorted by their path relative to `root` (HapticMaster by default): each path, then its
    bytes. A missing file counts as the word "missing". Moving the whole folder does not change it."""
    root = HM if root is None else root
    h = hashlib.sha256()
    for rel, p in sorted({_rel(p, root): p for p in paths}.items()):
        data = _read(p)
        h.update(rel.encode("utf-8") + b"\0")
        h.update(MISSING.encode("ascii") if data is None else str(len(data)).encode("ascii") + b"\0" + data)
        h.update(b"\0")
    return h.hexdigest()[:settings.FINGERPRINT_HEX]


def file_hashes(paths, root=None) -> dict[str, str]:
    """Each file's own short hash by its relative path, so a verdict can name what changed."""
    root = HM if root is None else root
    out = {}
    for p in paths:
        data = _read(p)
        out[_rel(p, root)] = MISSING if data is None else hashlib.sha256(data).hexdigest()[:settings.FINGERPRINT_HEX]
    return out


def load(path) -> dict | None:
    """The approval, or None when there is none or it cannot be read (a participant code then asks again)."""
    try:
        with open(path, encoding="utf-8") as fh:
            a = json.load(fh)
    except (OSError, ValueError):
        return None
    return a if isinstance(a, dict) else None


def approve(path, build_fp: str, study_fp: str, files: dict, note: str) -> None:
    """Writes the new approval; the one before it, readable or not, goes into the history. Written to a temporary file
    first and then put in place, so a crash never leaves half a file; a moment's refusal of the replace by Windows is
    tried again (store.replace_file), and one that lasts raises."""
    history = []
    try:
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
    except FileNotFoundError:
        raw = None
    if raw is not None:
        try:
            old = json.loads(raw)
        except ValueError:
            old = None
        if isinstance(old, dict):
            history = list(old.get("history") or [])
            history.append({k: v for k, v in old.items() if k != "history"})
        else:
            history.append({"unreadable": raw})
    new = {"build_fp": build_fp, "study_fp": study_fp, "files": dict(files), "note": note,
           "date": time.strftime("%Y-%m-%dT%H:%M:%S"), "history": history}
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(new, fh, indent=1)
    replace_file(tmp, path)


@dataclass
class Verdict:
    level: str                       # "ok", "ask", "refuse" or "warn"
    text: str
    changed: list[str] = field(default_factory=list)


def changed_files(now: dict, then: dict) -> list[str]:
    return sorted(k for k in set(now) | set(then) if now.get(k) != then.get(k))


def verdict(code_kind: str, build_fp: str, study_fp: str, files: dict, approval: dict | None, mid: bool) -> Verdict:
    """Pilot and rehearsal codes never lock (Ralph, 11 November): they warn. Any other kind is held to the participant
    rule. During a session (mid) the check only warns and logs."""
    strict = code_kind not in ("pilot", "rehearsal") and not mid
    here = f"controller {build_fp}, study {study_fp}"
    if approval is None:
        if strict:
            return Verdict("ask", f"No approved version yet ({here}).")
        return Verdict("warn", f"No approved version on file ({here}).")
    if approval.get("build_fp") == build_fp and approval.get("study_fp") == study_fp:
        return Verdict("ok", f"The approved version of {approval.get('date', '?')} ({here}).")
    changed = changed_files(files, approval.get("files") or {})
    what = ", ".join(changed) if changed else "the fingerprints differ"
    text = f"Not the version approved on {approval.get('date', '?')}: {what}."
    if strict:                                        # the words of the controller ruling of 12 November (engine.py)
        return Verdict("refuse", text + " Q closes the program. Approve with --approve-build, then start this code "
                                        "again.", changed)
    return Verdict("warn", text, changed)


__all__ = ["HM", "controller_files", "study_files", "fingerprint", "file_hashes", "load", "approve", "Verdict",
           "verdict", "changed_files"]
