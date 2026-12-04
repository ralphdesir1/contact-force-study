"""The guards (plan 3, 9.10, 14): the blind, the data seal, and "write only into the output folder".

- A session of a participant (code P01 to P12) is refused unless the freeze commit's hash is given, and the frozen
  files are checked against that commit.
- Without the hash the run is blind: every number that belongs to one setting or compares the two is hidden (out.py).
- The data seal is checked before and after a run (data_seal/seal.py check).
- Every file the code writes goes through out.Writer, which refuses a path outside the output folder; and the output
  folder may not lie inside a data folder.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_DIR = os.path.dirname(HERE)                          # analysis_20261119_code/
HM_DIR = os.path.dirname(CODE_DIR)                        # HapticMaster/
DATA_ROOTS = (os.path.join(HM_DIR, "experiments", "study"), os.path.join(HM_DIR, "emg", "recordings"))
PLAN_DIR = os.path.join(HM_DIR, "analysis_20261115_plan")
FROZEN = (CODE_DIR, os.path.join(PLAN_DIR, "ANALYSIS_PLAN.md"), os.path.join(PLAN_DIR, "arm_model_calls.py"),
          os.path.join(PLAN_DIR, "checks", "sim_moved_reading.py"),
          os.path.join(PLAN_DIR, "checks", "check_critique_2026-11-19.py"))       # plan 14, step 4


class BlindError(RuntimeError):
    """The run would open a participant's data before the freeze."""


class SealError(RuntimeError):
    """The data seal shows a changed or missing file, or a file that appeared during the run."""


def is_participant(code: str) -> bool:
    """True for a participant's code (P and two digits), in any case and also inside a longer name ("p03",
    "P03_copy"). "PILOT1", "REH2" and "P001" are not participants."""
    return re.search(r"(?i)(?<![a-z0-9])p\d\d(?!\d)", str(code).strip()) is not None


def require_allowed(codes, freeze_commit) -> bool:
    """Returns True when the run is blind (no freeze commit). Raises BlindError for a participant without one."""
    blind = not freeze_commit
    held = sorted(c for c in codes if is_participant(c))
    if blind and held:
        raise BlindError("the study is blind until the plan and the code are frozen: %s cannot be run without "
                         "--freeze-commit <hash> (plan, section 14)" % ", ".join(held))
    return blind


def inside(path: str, folder: str) -> bool:
    p = os.path.normcase(os.path.realpath(path))
    f = os.path.normcase(os.path.realpath(folder))
    return p == f or p.startswith(f + os.sep)


def check_out_dir(out_dir: str, session_dirs=()) -> str:
    """The output folder may not lie inside a data folder or a session folder, nor inside the code folder or the plan
    folder: a file written there would make the frozen files differ from the freeze commit."""
    out_dir = os.path.abspath(out_dir)
    for root in tuple(DATA_ROOTS) + tuple(session_dirs):
        if inside(out_dir, root):
            raise SealError("the output folder %s lies inside the data folder %s" % (out_dir, root))
    for root in (CODE_DIR, PLAN_DIR):
        if inside(out_dir, root):
            raise SealError("the output folder %s lies inside the frozen folder %s" % (out_dir, root))
    return out_dir


def _git(args, cwd):
    r = subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True, text=True)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def check_frozen(freeze_commit: str, repo_dir: str = HM_DIR, frozen=FROZEN) -> str:
    """The frozen files (the code folder, the plan, the arm model) must equal the freeze commit, and the commit must be
    the one checked out. Returns the commit's full hash."""
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", str(freeze_commit)):
        raise BlindError("the freeze commit must be given by its hash (7 to 40 hex digits), not by a name: %r" % (freeze_commit,))
    code, full, err = _git(["rev-parse", "--verify", freeze_commit + "^{commit}"], repo_dir)
    if code != 0:
        raise BlindError("the freeze commit %r is not in this repository (%s)" % (freeze_commit, err))
    code, head, err = _git(["rev-parse", "HEAD"], repo_dir)
    if code != 0 or head != full:
        raise BlindError("the freeze commit %s is not the commit checked out (%s)" % (full[:12], head[:12]))
    code, out, err = _git(["status", "--porcelain", "--"] + [os.path.relpath(p, repo_dir) for p in frozen], repo_dir)
    if code != 0:
        raise BlindError("git status failed: " + err)
    changed = [l for l in out.splitlines() if l.strip() and not l.rstrip().endswith("__pycache__/")
               and "/__pycache__/" not in l and ".pytest_cache" not in l]
    if changed:
        raise BlindError("the frozen files differ from the freeze commit:\n  " + "\n  ".join(changed[:20]))
    return full


def seal_check(seal_script: str | None = None) -> dict:
    """Runs data_seal/seal.py check. Returns {"unchanged", "changed", "missing", "new", "text"}; raises SealError on a
    changed or missing file."""
    seal_script = seal_script or os.path.join(HM_DIR, "data_seal", "seal.py")
    r = subprocess.run([sys.executable, "-B", seal_script, "check"], cwd=os.path.dirname(os.path.dirname(seal_script)),
                       capture_output=True, text=True)
    text = r.stdout or ""
    m = re.search(r"unchanged: (\d+); CHANGED: (\d+); MISSING: (\d+); new since the list: (\d+)", text)
    if not m:
        raise SealError("the seal check gave no result:\n" + text + (r.stderr or "")[-2000:])
    res = {"unchanged": int(m.group(1)), "changed": int(m.group(2)), "missing": int(m.group(3)),
           "new": int(m.group(4)), "text": text.strip()}
    if res["changed"] or res["missing"]:
        raise SealError("the data seal is broken:\n" + text)
    return res


def refuse_participant_headers(session, blind: bool) -> None:
    """A second lock under the entry point: in a blind run no round may carry a participant's code in its own header,
    whatever the folder and the session record are called."""
    if not blind:
        return
    codes = {session.get("code", "")} | {r.get("meta", {}).get("study_code", "") for r in session.get("rounds", [])}
    held = sorted(c for c in codes if c and is_participant(c))
    if held:
        raise BlindError("the study is blind until the freeze: a round's own header names %s" % ", ".join(held))


def compare_seals(before: dict, after: dict) -> None:
    """After the run nothing may have changed, gone missing or appeared."""
    for key in ("unchanged", "changed", "missing", "new"):
        if before[key] != after[key]:
            raise SealError("the data changed during the run: %s was %d and is %d" % (key, before[key], after[key]))
