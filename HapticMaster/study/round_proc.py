"""The round's process (PLAN section 3): the build's loop, with three of its names swapped in this process only.

    loop.make_session      the round's steps: RoundSession
    loop.save_run          the study's saver: the round's own folder and the study's header lines
    loop.make_connection   the stand-in device, and only on the stand-in (cfg.dry)

Everything else is the build's, unchanged: the controller, U, the watchdog, the end ramp (D3), the link-loss handling,
the shutdown. run_loop looks the three names up as the loop module's globals when it runs, so a swap made here, inside
the round's own process, changes nothing in the build's files and nothing in any other process. check_hooks() says when
the build no longer allows it; the program checks it at start and refuses to start if anything is gone.

Before the loop, the round's process also (the final review of 12 November):
    leaves the program's console (M7): closing that window, or Ctrl+C in it, reaches every process on it, and so killed
        the robot loop mid-round; the loop then ends the build's way once the program is gone. What it prints goes to
        console.txt in its own folder.
    hashes the controller files it loaded (I4), right after its imports: approvals.CONTROLLER_FILES, as the approval
        does, and every file modules.txt lists; it says so to the program ("loaded") and the header holds both, with the
        session start's value beside them.
"""
from __future__ import annotations

import csv
import dis
import importlib
import itertools
import os
import sys
import time
from dataclasses import dataclass

import numpy as np

sys.dont_write_bytecode = True
HM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))         # HapticMaster
STUDY = os.path.join(HM, "study")
BUILD = os.path.join(HM, "analysis_20261105_build")
if BUILD not in sys.path:                                               # read only, after everything already on the path
    sys.path.append(BUILD)
import settings  # noqa: E402
import loop  # noqa: E402
from controller import Cfg, LOG_COLUMNS  # noqa: E402
from round_session import RoundSession  # noqa: E402

SWAPPED = ("make_session", "save_run", "make_connection")
HOOKS = ("loop.make_session", "loop.save_run", "loop.make_connection", "loop.run_loop", "loop.Shared", "steps.Session",
         "controller.Controller.stop_press", "controller.Controller.safe")
SAVER_FILES = ("keys.csv", "trials.csv", "samples.npy", "samples.csv", "modules.txt")
# the loop.STATUS names the program reads by name besides engine.Live's fields (session.py; the final review's M6:
# a renamed one raised in every tick; check_hooks refuses the start instead)
SHELL_STATUS = ("beat_window", "beat_loop", "ready", "stopped", "finished", "unconfirmed", "missed", "link_ok", "t0",
                "readings", "scene_on", "x", "y", "z")
CONSOLE_FILE = "console.txt"                    # what the round's process prints, in its own folder (M7)
NOT_KNOWN = "not known: the round's process did not hash its files (it never got that far)"


@dataclass
class StudyCfg(Cfg):
    """The build's Cfg and the round's own labels; all of it goes into the header as cfg_<name>."""
    code: str = ""
    round_label: str = ""
    help: bool = False
    kind: str = ""
    attempt: int = 1
    repeat_of: str = ""
    prbs_epoch: float = 0.0
    build_fp: str = ""
    study_fp: str = ""


def make_cfg(spec, code: str, folder: str, attempt: int, dry: bool, build_fp: str, study_fp: str,
             help_withdrawn: bool = False, repeat_of: str = "", prbs_epoch: float = 0.0) -> StudyCfg:
    """The round's Cfg: the study's controller settings (settings.CONTROLLER, DECIDED), the tool weight in the weight
    block only, the help as the order says unless H withdrew it. Every other field keeps the build's own value."""
    c = settings.CONTROLLER
    folder = os.path.normpath(str(folder))
    return StudyCfg(mode="study", dry=bool(dry), normal=c["normal"], referee=c["referee"], G=c["G"], F_d=c["F_d"],
                    mu=c["mu"], window=c["window"], press=c["press"], gate_acts=c["gate_acts"],
                    guard_acts=c["guard_acts"], joined=c["joined"], fence=c["fence"],
                    W=settings.W_BLOCK if spec.weight else 0.0, out=folder, code=code,
                    round_label=os.path.basename(folder), help=bool(spec.help and not help_withdrawn), kind=spec.kind,
                    attempt=int(attempt), repeat_of=repeat_of, prbs_epoch=float(prbs_epoch), build_fp=build_fp,
                    study_fp=study_fp)


def run_round(cfg, shared, keys, msgs, hand=None) -> None:
    """The target of the round's process, and only of it: the swap holds for the whole process. Under the tests
    (settings.TEST_GUARD_ENV) a round that is not the stand-in's raises at once: no test can reach the robot. Then it
    leaves the program's console, and once its imports are done it hashes what it loaded and says so first (see the
    module's words)."""
    if not cfg.dry and os.environ.get(settings.TEST_GUARD_ENV):
        raise RuntimeError("a round that is not the stand-in's never runs under the tests (%s is set)"
                           % settings.TEST_GUARD_ENV)
    leave_console(cfg.out)
    loop.make_session = lambda cfg, ctrl, say: RoundSession(cfg, ctrl, say)
    loop.save_run = study_save_run
    if cfg.dry:
        import stand_in                                   # never loaded at the robot
        loop.make_connection = stand_in.make_connection
    hash_loaded(cfg)
    if msgs is not None:
        msgs.put(("loaded", cfg.loaded_build_fp, cfg.loaded_fp, len(cfg.loaded_files)))
    loop.run_loop(cfg, shared, keys, msgs, hand)


def _free_console() -> None:
    """Windows' FreeConsole: this process leaves the console it shares with the program (no console: nothing)."""
    try:
        import ctypes
        ctypes.windll.kernel32.FreeConsole()
    except (OSError, AttributeError):
        pass


def leave_console(folder) -> str:
    """The round's process leaves the program's console (the final review's M7): closing that window sends every
    process on it the close event, which ends them at once, and Ctrl+C there sends them KeyboardInterrupt; either killed
    the robot loop mid-round, without its shutdown. Off the console the loop is not reached by them: it ends the build's
    way once the program is gone (its watchdog: the parent gone), and saves. What it prints (the build's set-up, its
    shutdown's replies and errors) goes to console.txt in the round's folder, a new file (console_2.txt, ... when one
    is there); to nowhere if none can be made. Returns the file's path, or ""."""
    out, path = None, ""
    try:
        from store import numbered
        for k in itertools.count(1):
            path = os.path.join(str(folder), numbered(CONSOLE_FILE, k))
            try:
                out = open(path, "x", buffering=1, encoding="utf-8", errors="replace")
                break
            except FileExistsError:
                continue
    except OSError:
        out, path = None, ""
    if out is None:
        out = open(os.devnull, "w", encoding="utf-8")
    sys.stdout = sys.stderr = out
    _free_console()
    return path


def hash_loaded(cfg) -> None:
    """The fingerprints of the controller files this round's process loaded, taken right after its imports (the final
    review's I4: every header carried the session start's): loaded_build_fp over approvals.CONTROLLER_FILES, the
    approval's list, and loaded_fp over every file modules.txt lists (loaded_modules: on the stand-in the stand-in
    device's build files too). Kept on cfg for the saver; the header says whether a module was loaded after it."""
    import approvals
    cfg.loaded_files = loaded_modules()
    cfg.loaded_build_fp = approvals.fingerprint(approvals.controller_files())
    cfg.loaded_fp = approvals.fingerprint([os.path.join(HM, p) for p in cfg.loaded_files])


def new_shared(ctx, minutes: float = settings.LOG_MINUTES) -> loop.Shared:
    return loop.Shared(ctx, minutes=minutes)


def check_hooks() -> list[str]:
    """What the study needs from the build and no longer finds: a missing name, a run_loop that no longer looks one of
    the three swapped names up as the loop module's global when it runs (then the swap would do nothing), or a status
    field the program reads by name (every engine.Live field and SHELL_STATUS) that loop.STATUS no longer has (the final
    review's M6: it raised in every tick). Empty when all is there. Called by the program at start, never in a round's
    process (engine is imported here only)."""
    gone = []
    for name in HOOKS:
        mod, *attrs = name.split(".")
        try:
            obj = importlib.import_module(mod)
            for a in attrs:
                obj = getattr(obj, a)
        except (ImportError, AttributeError):
            gone.append(name)
    if "loop.run_loop" not in gone:
        try:
            used = {i.argval for i in dis.get_instructions(importlib.import_module("loop").run_loop)
                    if i.opname == "LOAD_GLOBAL"}
        except TypeError:
            used = set()
        gone += [f"loop.run_loop no longer looks up {n} when it runs" for n in SWAPPED if n not in used]
    import dataclasses

    import engine
    status = getattr(importlib.import_module("loop"), "I", None) or {}
    wanted = [f.name for f in dataclasses.fields(engine.Live)] + [n for n in SHELL_STATUS]
    gone += [f"loop.STATUS has no {n} (the program reads it)" for n in dict.fromkeys(wanted) if n not in status]
    return gone


# --- the study's saver ------------------------------------------------------------------------------------------------------

def study_save_run(cfg, meta, log, n, events, results, t0=0.0) -> str:
    """The build's file set (loop.save_run) written into the round's own folder, cfg.out, with the study's lines on top
    of the header. The small files first, then the array, then the CSV, as the build: a crash in the slow part keeps the
    rest. A folder that already holds a save (the program saving again after the round's process died) is never written
    into: the next of <out>_saved_again, <out>_saved_again_2, ... is. Returns the folder written.

    t_start_pc is the wall-clock time of the run's time 0 (perf_counter t0), as emg/sync_align.py reads it: the build's
    own, taken at its loop's start, when the meta has it (the final review's M3); else (the program saving after the
    round's process died) worked out here from t0. build_fingerprint is the round's own (hash_loaded, I4), the
    session start's beside it; log_rows is the room of the round's log, so the robot lamp can see a full one (I2)."""
    if not cfg.out:
        raise ValueError("the round has no folder: cfg.out is empty")
    out = free_folder(os.path.normpath(cfg.out))
    os.makedirs(out, exist_ok=True)
    t_start_pc = meta.get("t_start_pc")
    if t_start_pc in (None, ""):
        t_start_pc = time.time() - (time.perf_counter() - t0)
    head = {"experiment": "study session (not exploratory)", "t_start_pc": t_start_pc,
            "study_code": getattr(cfg, "code", ""), "study_round": getattr(cfg, "round_label", ""),
            "study_kind": getattr(cfg, "kind", ""), "study_help": getattr(cfg, "help", ""),
            "study_attempt": getattr(cfg, "attempt", ""), "study_repeat_of": getattr(cfg, "repeat_of", ""),
            "build_fingerprint": getattr(cfg, "loaded_build_fp", "") or NOT_KNOWN,
            "build_fingerprint_at_start": getattr(cfg, "build_fp", ""),
            "loaded_fingerprint": getattr(cfg, "loaded_fp", "") or NOT_KNOWN,
            "study_fingerprint": getattr(cfg, "study_fp", ""), "log_rows": int(log.shape[0])}
    late = sorted(set(loaded_modules()) - set(getattr(cfg, "loaded_files", None) or loaded_modules()))
    if late:                                              # loaded after the hash: modules.txt lists them, the hash not
        head["loaded_after_start"] = ", ".join(late)
    head.update((k, v) for k, v in meta.items() if k not in head)    # the build's header, with its own experiment line out
    with open(os.path.join(out, "keys.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["time_s", "key", "what"])
        w.writerows(events)
    if results:
        with open(os.path.join(out, "trials.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(results[0]))
            w.writeheader()
            w.writerows(results)
    write_modules(out)
    np.save(os.path.join(out, "samples.npy"), log[:n])
    with open(os.path.join(out, "samples.csv"), "w", newline="", encoding="utf-8") as fh:
        for k, v in head.items():
            fh.write(f"# {k}: {' '.join(str(v).splitlines())}\n")         # one line each, whatever a device replied
        fh.write(",".join(LOG_COLUMNS) + "\n")
        np.savetxt(fh, log[:n], fmt=loop.sample_format(), delimiter=",")
    print(f"\n  saved {out} ({n} samples, {len(events)} events)")
    return out


def free_folder(out: str) -> str:
    """out, unless a save is already in it: then the first of <out>_saved_again, <out>_saved_again_2, ... with none."""
    for k in itertools.count(1):
        folder = out if k == 1 else out + "_saved_again" + ("" if k == 2 else f"_{k - 1}")
        if not any(os.path.exists(os.path.join(folder, f)) for f in SAVER_FILES):
            return folder


def loaded_modules() -> list[str]:
    """Every module file this process has loaded from HapticMaster outside study/: relative, forward slashes, sorted."""
    hm, study = os.path.normcase(HM) + os.sep, os.path.normcase(STUDY) + os.sep
    found = set()
    for m in list(sys.modules.values()):
        try:
            f = getattr(m, "__file__", None)
            if not f:
                continue
            p = os.path.abspath(f)
            q = os.path.normcase(p)
            if q.startswith(hm) and not q.startswith(study):
                found.add(os.path.relpath(p, HM).replace(os.sep, "/"))
        except Exception:                                  # an odd module object: not a file of ours
            continue
    return sorted(found)


def write_modules(out: str) -> None:
    """modules.txt. The swap is made only inside a round's own process, so it tells which process is saving: the
    round's, or the program saving what the shared log held after the round's process died."""
    own = loop.save_run is study_save_run
    with open(os.path.join(out, "modules.txt"), "w", encoding="utf-8") as fh:
        fh.write("# loaded by the round's own process\n" if own else
                 "# NOT the round's process: the program saved this after the round's process ended; its own modules\n")
        fh.writelines(f"{m}\n" for m in loaded_modules())


__all__ = ["StudyCfg", "make_cfg", "run_round", "new_shared", "check_hooks", "study_save_run", "free_folder",
           "loaded_modules", "HOOKS", "SHELL_STATUS", "leave_console", "hash_loaded"]
