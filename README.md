# contact-force-study

The materials of the user study in the MSc thesis "A Control Strategy for Contact Force Regulation on Unknown Surfaces
in Assistive Human-Robot Co-Manipulation: Design and EMG Evaluation on a Haptic Robot" (TU Delft): the program that ran
the sessions on a Moog HapticMaster, the session protocol and its forms, the files for printing the handle, and the
analysis plan and code.

## Quick start

### Without the robot: a practice run

1. Windows, with Python 3.14 and the packages in `requirements.txt`:
   `python -m pip install -r requirements.txt`
2. Double-click `HapticMaster/study/PRACTICE_SESSION.bat` and type the code `REH1`. A whole session runs on a stand-in
   device, with made-up EMG and sync; its files go to `HapticMaster/study/dry_runs/REH1/`. The same code resumes its
   session, so a new practice run takes a new code: `REH2` to `REH4` or `PILOT1` to `PILOT4`.
3. For a short walk-through, from a terminal in `HapticMaster/study`: `.\PRACTICE_SESSION.bat --one-of-each --skip`,
   then the code `REH1`. It runs one trial of each kind, and N also skips ahead.

### At the robot

1. The robot: a Moog HapticMaster on the laptop's network. Its address is the one line to change for another robot:
   `HAPTIC_IP` in `HapticMaster/run_controller.py`. That file is part of the controller's fingerprint (below), so after
   the change the program asks once to approve the new version: `.\START_SESSION.bat --approve-build`.
2. The EMG: a TMSi Porti7 with the TMSi PC driver (version 7.2.144), and the TMSi Python interface from Bas Wingen's
   repository, https://github.com/baswingen/Thesis (the version used: commit 9dbed6c). Clone that repository into
   `HapticMaster/emg/external/Thesis`, so that `HapticMaster/emg/external/Thesis/tmsi-python-interface` exists. The
   EMG tools run in their own environment, `HapticMaster/emg/.venv`, with Python 3.12 and the packages in
   `requirements-emg.txt`.
3. The sync box: a Raspberry Pi Pico 2 with MicroPython 1.29.0 and `HapticMaster/emg/micropython/main.py` copied onto
   it as `main.py` (for example `mpremote cp HapticMaster/emg/micropython/main.py :main.py`), wired as in
   `HapticMaster/emg/docs/sync_wiring.svg`.
4. The participant's screen: a television as the laptop's second screen; the program shows the sanding screen full
   screen on it.
5. A session follows `HapticMaster/protocol/SESSION_PROTOCOL.md`: the force sensor zeroed with hands off in the robot's
   web interface (http:// and the robot's address; HapticMASTER, State tab, calibrate_force_sensor, start), the signal
   check and the MVC with the click-to-run files in `HapticMaster/protocol/tools/`, then
   `HapticMaster/study/START_SESSION.bat` and the participant's code.

The keys of the session program:

| Who | Key | What |
|---|---|---|
| participant | Space | ready: the count-in starts |
| participant | Left, Right, Enter | move the marker on a question, confirm |
| you | N | next: the words are said or the check is done |
| you | R, then 1 to 4 | repeat this round, with the reason: 1 they said wait, 2 distracted or did not focus, 3 something broke, 4 they said stop |
| you | U | safe stop: help off at once, damper 50 Ns/m; then R, P, Q or H |
| you | H, then Y | after a stop only: help off for this person from here on |
| you | P | pause after this round; P again carries on. In a pause S runs the signal check |
| you | X | one extra practice round of the current kind, not analysed |
| you | Q, then Y | end the session safely |
| you | C | take the cut the laptop offers |
| you | Y | at the zero check: read the hands-off force |

## What is where

| Folder or file | What it holds |
|---|---|
| `HapticMaster/study/` | The session program: every step of a session at the robot, the screen, the trials, EMG and sync, the questions and the checks after each trial. `words.md` holds every sentence it shows or has the experimenter say; `ORDER_TABLE.csv` holds the order of the conditions for each participant code. `stand_in.py` and `PRACTICE_SESSION.bat` run it without the robot. |
| `HapticMaster/run_controller.py`, `sim_controller.py`, `surface_normal_estimator.py`, `map_orientation.py`, and the folders `analysis_20261105_build/`, `analysis_20261104/`, `analysis_20261020/` | The controller that ran each trial, with the scene it renders. `hm_force_zero_check.py` reads the hands-off force. |
| `HapticMaster/emg/` | The EMG tools: the signal check, the MVC guide, the recorder of the Porti7, the logger of the sync signal and its alignment, the program of the sync box (`micropython/`) and its wiring drawing (`docs/`). |
| `HapticMaster/protocol/` | The session protocol, the blank session sheet, the figures it uses (and a picture of the participant's screen during a trial, `figures/screen_round.png`), and the click-to-run tools (`tools/`). |
| `HapticMaster/ethics/` | The blank consent form, with the e-mail addresses blacked out. |
| `HapticMaster/analysis_20261115_plan/` | The analysis plan (`ANALYSIS_PLAN.md`), its Annex A with the robot checks in full (`plan_parts/ROBOT_CHECKS.md`), and the arm model and the two scripts behind numbers of the plan (`arm_model_calls.py`, `checks/`). |
| `HapticMaster/analysis_20261119_code/` | The analysis code and its tests (start at its `README.md`). |
| `handle/` | The files for printing the handle's three parts: `mount.3mf`, `handle.3mf` and `nut.3mf`. |
| `verify_version.py` | Computes the program's two fingerprints from the files here. |
| `requirements.txt`, `requirements-emg.txt` | The Python packages, with their versions, of the two environments. |

## The version that ran

The program that ran the sessions is identified by two fingerprints, given in the thesis (Appendix A): the
controller's files `a7cc860335843fa8` and the session program's files `261c987d76a58a8d`. Each is the first 16
hexadecimal digits of a SHA-256 over the files' paths and bytes, as `HapticMaster/study/approvals.py` computes it.
`python verify_version.py` computes both from the files in this repository. The files are kept byte for byte, line
endings included (`.gitattributes`); a changed file changes its fingerprint.

The EMG tools and the click-to-run files are not part of the fingerprints; they are the files that were used in the
sessions.

## The analysis

The analysis plan and the analysis code are published as they were fixed before the analysis was run. The code's
tests run on made-up signals: `python -m pytest` in `HapticMaster/analysis_20261119_code`. A run on the participants
needs their data (not in this repository) and passes two checks first: the commit it runs from (`--freeze-commit`,
here the commit of this repository that is checked out, `git rev-parse HEAD`) must hold the plan and the code
unchanged, and the raw data are checked against their list of fingerprints (`HapticMaster/data_seal/seal.py check`).
That list of fingerprints comes with the data.

## Words

In the protocol and the program, a round is a trial in the thesis, a strip is a region, the free job is the self-paced
task, and the weight block is the trials with tool weight.

## Notes on the equipment

- The handle: three printed parts (`handle/`), printed in PETG with 0.16 mm layers, 4 walls, 30 % gyroid infill and no
  supports. The mount is screwed onto the robot's force sensor with its two M4 screws. The handle slides onto the
  mount's square bar, against the collar, and was glued there to take out the play; the nut goes on by hand. A grip
  cover was put over the printed grip, so that its edges could not hurt anyone.
- The participant's screen: a Samsung UE40H6400AW television (40 inches) on a stand behind the robot, straight ahead of
  the participant.
- The amplifier: a TMSi Porti7, type 16e4b11ast. The digital filter of its converter cuts off at 0.27 times the sample
  rate: 540 Hz at the 2000 Hz used here.
- The sync box: the resistor before the optocoupler's diode is 430 Ω, as in `HapticMaster/emg/docs/sync_wiring.svg`,
  where two comments in its program (`HapticMaster/emg/micropython/main.py`) still say 330.
- The device's Coulomb friction is 0.05 N, read with the command `get coulombfriction`; the controller uses that value
  (`F_C` in `HapticMaster/analysis_20261105_build/law.py`).

## Data

Measurement data are not in this repository. The de-identified data of the study will be archived separately, in
4TU.ResearchData.

## Licence

The code (`.py`, `.bat`, `.csv` and `.ini` files) is under the MIT licence (`LICENSE`). Everything else (the protocol,
the forms, the figures and drawings, the analysis plan, the files for printing the handle and the other text files) is
under CC BY 4.0 (`LICENSE-docs.md`).

## Questions

Open an issue in this repository.
