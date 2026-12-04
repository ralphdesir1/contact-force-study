"""Compute the two fingerprints of the program that ran the sessions, and compare them with the values in the thesis.

The files are hashed as HapticMaster/study/approvals.py does: a SHA-256 over the files sorted by their path relative to
HapticMaster, each path, then the file's size and bytes (a missing file counts as the word "missing"); the first 16
hexadecimal digits are the fingerprint. Run it from anywhere: python verify_version.py
"""
import hashlib
from pathlib import Path

HM = Path(__file__).resolve().parent / "HapticMaster"
THESIS = {"controller": "a7cc860335843fa8", "session program": "261c987d76a58a8d"}

CONTROLLER_FILES = (
    "analysis_20261105_build/loop.py", "analysis_20261105_build/controller.py", "analysis_20261105_build/law.py",
    "analysis_20261105_build/safety.py", "analysis_20261105_build/setup_scene.py", "analysis_20261105_build/steps.py",
    "run_controller.py", "surface_normal_estimator.py", "map_orientation.py", "analysis_20261104/stroke_window_law.py",
    "analysis_20261020/feel_pipe_across.py", "sim_controller.py",
)
STUDY_DATA = ("words.md", "ORDER_TABLE.csv")
STUDY_NOT_IN_A_SESSION = ("stand_in.py", "check_end_to_end.py")


def controller_files():
    return [HM / p for p in CONTROLLER_FILES]


def study_files():
    """Every .py of the session program (not the stand-in's), and its words and order table."""
    folder = HM / "study"
    found = sorted(p for p in folder.glob("*.py") if p.name not in STUDY_NOT_IN_A_SESSION)
    return found + [folder / name for name in STUDY_DATA]


def fingerprint(paths):
    h = hashlib.sha256()
    for rel, p in sorted({p.resolve().relative_to(HM.resolve()).as_posix(): p for p in paths}.items()):
        data = p.read_bytes() if p.exists() else None
        h.update(rel.encode("utf-8") + b"\0")
        h.update(b"missing" if data is None else str(len(data)).encode("ascii") + b"\0" + data)
        h.update(b"\0")
    return h.hexdigest()[:16]


if __name__ == "__main__":
    found = {"controller": fingerprint(controller_files()), "session program": fingerprint(study_files())}
    for name, value in found.items():
        verdict = "the same" if value == THESIS[name] else "DIFFERENT"
        print(f"{name:16} {value}   thesis: {THESIS[name]}   {verdict}")
