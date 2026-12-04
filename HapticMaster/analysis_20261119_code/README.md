# The analysis code of the EMG study (P01 to P12)

Written from the analysis plan alone (`../analysis_20261115_plan/ANALYSIS_PLAN.md`), on 19 November 2026, by a chat
that had seen no number comparing help off with help on. Changed the same day after the independent review of the
code (`../analysis_20261115_plan/checks/FREEZE_REVIEW_code_signals_2026-11-19.md` and
`FREEZE_REVIEW_code_readings_2026-11-19.md`). **Not run on a participant before the freeze.**

Set against the plan file with SHA-256 `520b289bb69f99170fc573b37554a785c1bc180b76f5b1dedd19a92ccc9fb124` (the final
text, 19 November). The passages that changed after the review (4.4's sentence on the window's middle, 4.5, 4.8,
6.5's limits, 9.9, 12, 13.1, 13.2, 13.3, 14) were read against the code. Plan and code are frozen in one commit; its
hash is in `FREEZE_RECORD.md` beside the plan and in every output file.

## Summary

1. One entry point, `run_analysis.py`: a list of session folders in, one output folder out.
2. It reads each round's kind, help setting and tool weight from the header of `samples.csv`, never from a folder name.
3. It writes only into its output folder and checks the data seal before and after, also when a stage fails.
4. **Blind until the freeze.** Without `--freeze-commit <hash>` a participant's folder is refused, and every table
   that holds a number or a word of one setting, or one that compares the two, is written without its rows. What a
   blind run writes does not depend on a result: every table is always written, titles are fixed text.
5. The order of work is the plan's (section 14, step 5): quality report, conduct table, the robot's side with the
   uptake and the band, the muscles, the supporting parts, the sensitivity analyses.
6. Guard time (plan 4.3): **T_g = 0.2215 s** at 2000 samples a second (443 samples on each side of a disturbed one).
7. The facts of plan 13.1 are final. P07's deltoid electrode is "unknown" in `emgstudy/settings.py` (P07's deltoid
   enters the ratio only). Motor noise was not checked: the data are taken as they are, no number carries a label,
   and the limit is named once, in one fixed line of the muscles' page (4.8). **The real run passes no switch**; with
   `--freeze-commit` a switch is refused.
8. Needs Python with numpy and scipy only (written on Python 3.14, numpy 2.4, scipy 1.17; the versions are stamped
   into every output). Tests need pytest.
9. Where the plan could be coded in two ways: `PLAN_GAPS.md` (35 points, all answered in the plan; what the review
   left open is at its end). A critical read of the plan: `PLAN_CRITIQUE_2026-11-19.md`.

## How to run it

From this folder, in PowerShell, at low priority (this laptop also drives the robot), one job at a time. A blind run
on the pilot:

```
cmd /c "start /low /b /wait python run_analysis.py --out ..\analysis_20261119_out\pilot_blind_v2 ..\experiments\study\PILOT1 ..\experiments\study\REH4"
```

| Option | What it does |
|---|---|
| `--out <folder>` | the output folder (required). It may not lie inside a data folder, a session folder, this code folder or the plan folder |
| `--freeze-commit <hash>` | the freeze commit, given by its hash (7 to 40 characters), not by a name. The frozen files (this folder, the plan, the arm model, the two scripts behind the plan's 9.7) must equal that commit, and it must be the one checked out. Its hash goes into every output file. Without it the run is blind |
| `--upto <stage>` | stop after `quality`, `conduct`, `robot`, `muscles`, `support` or `sensitivity` |
| `--no-seal` | skip the seal check. Allowed in a blind run only |
| `--no-cache` | read every round again (otherwise a round already read by this version of the code is taken from `cache/`) |
| `--p07-same-electrode` | the other branch of P07's fact (plan 4.5, 13.1), for blind runs and tests only. Refused in the real run |

**The one real run, after the freeze** (plan 14, step 5). Two commands into one output folder:

```
cmd /c "start /low /b /wait python run_analysis.py --freeze-commit <hash> --upto conduct --out ..\analysis_20261119_out\study <the twelve session folders>"
cmd /c "start /low /b /wait python run_analysis.py --freeze-commit <hash> --out ..\analysis_20261119_out\study <the twelve session folders>"
```

1. The first command reads, lines up and cleans every round of all twelve and writes the quality report and the
   conduct table. Nothing over rounds or over people that belongs to a setting exists then.
2. Between the two: `02_conduct.md` is read against plan 2.5. P04 (round 7 run again, taught), P10 (round 5 run
   again, the second run counts) and P06 (an extra round, not analysed) must show what is on record. If they do not,
   the second command is not started.
3. The second command takes the rounds from `cache/` and does the rest.
4. No commit is made between the two commands: the freeze commit must stay the one checked out.
5. The commit's hash goes into a short record beside the plan (the plan cannot hold the hash of its own commit; plan
   14, step 4) and, by the code, into every output file.

A crash or a fault in the first command is fixed and written into the deviations list before any result exists.

## What it writes

| File | What | In a blind run |
|---|---|---|
| `01_quality.md` | the robot's loop, the sync, rows dropped while reading, tugs, resting levels per pause, the maxima, T_g; splits nothing by setting (4.8) | in full, but for the time on the pipe per round and, for free rounds, every cell that shows how long the recording ran |
| `02_conduct.md` | one row per session: the order against the order table, runs not complete per setting, rounds run again, extra rounds, the program version against the approved one (2.4), rounds counted as assigned; every run; named log events (2.6) | in full |
| `01_quality_first.md`, `02_conduct_first.md` | the same two pages as the first command wrote them; a later command does not overwrite them | in full |
| `03_robot.md` | the dose, C1 with its two questions and four cells, C4, C2, C3, stability, the job done, the uptake, the band (5), main rounds | no rows |
| `03b_robot_first_try.md`, `03c_robot_weight.md`, `03d_robot_free_heavy.md`, `03e_robot_free_light.md` | the same for the first-try pair, the weight block and the free job per tool, printed apart | no rows |
| `band.json` | the uptake's interval and the predicted band, written before any muscle number over the people is made (6.2) | hidden |
| `04_muscles.md` | the three numbers, every reading, the places, the strips, the number named on 6 November, person by person; the groups of 5.8 and 6.8; the check of 9.6 (6) | no rows |
| `05_support.md` | the weight block (7), the free job (8), teaching (6.9), felt effort (6.10) | no rows |
| `06_sensitivity.md` | the analyses a to m (9.8) | no rows |
| `tables/*.csv` | every table of the pages above | as the page |
| `order_of_work.txt` | one line per command (its options and stamp), the two seal checks, one line per stage when it is written, and the SHA-256 of `band.json` before the muscle stage. Added to, never overwritten | in full |
| `seal.txt` | the two seal checks of the last command | in full |
| `cache/` | per round: what was read, so that a later step does not read the raw files again (binary) | kept, see below |

**The cache of a blind run holds each round's numbers of one setting in full** (the round's setting, the hand's mean
press, the dose, the envelope values, a free round's length). Nothing in it is hidden. It is a packed binary file
that no page shows; it is not opened by hand before the freeze. For the participants it exists only after the freeze.

**What is made while reading.** Each round's robot checks and envelope values are made per round, when the round is
read, before the quality report, and kept in the cache. No number over rounds or over people exists before the
stage that writes it; this is how the plan's order of work is kept (14, step 5).

## Where each plan section is done

| Plan | What | File, function |
|---|---|---|
| 2.4, 2.6 | the conduct table; the approved version | `report.conduct` (named events and named fields only); `session.load_session`; `files.read_order_table` |
| 3, 9.10 | the seal, the output folder, the blind | `guard.seal_check`, `guard.compare_seals`, `guard.check_out_dir`, `guard.require_allowed`, `guard.refuse_participant_headers`, `guard.check_frozen`; `out.Writer`, `out.Table.hidden` |
| 4.1 | which runs enter; kind, setting and weight from the header; "as assigned"; extra rounds | `session.load_session`, `session.run_is_complete`, `files.round_identity`, `session.order_and_groups` (`_as_assigned`); technical failures in `rounds.process_round` |
| 4.2 | one clock; the 8.5 ms | `clock.fit`, `clock.match`, `clock.robust_line`, `clock.emg_sample_to_robot_time` |
| 4.3 | cleaning; disturbed samples; T_g; tugs | `clean.clean_pair`, `clean.disturbed_samples`, `clean.guard_time`, `clean.widen`, `clean.count_tugs` |
| 4.4 | envelope; resting floor; percent of maximum | `clean.envelope`, `level.pause_floor`, `level.session_floor`, `level.own_part`, `level.percent_of_maximum`; `files.gap_folders` |
| 4.5 | the maximum; lead faults; doubted; P07 | `level.attempt_peaks`, `level.maximum`, `study.doubted`, `study.mvc_of` |
| 4.6 | time weights, theta, on the pipe, strips, turning points, strokes | `robot.derive`, `robot.time_weights`, `robot.turning_points` |
| 4.7 | which values count; one number per round and person; by place | `muscle.envelope_values`, `study.round_level`, `study.person_levels`, `muscle.place_sums`, `muscle.place_value`, `study.place_levels` |
| 4.8 | the quality report; motor noise named once as a limit | `report.quality`; `report.MOTOR_NOISE_LIMIT` (on the muscles' page) |
| 5.1 | the dose | `checks.dose` |
| 5.2 | C1: three lines, two questions, four cells, the plain error | `checks.guess`, `checks.c1_question1`, `checks.c1_question2`, `checks.c1_cell` |
| 5.3 | C4 and the comparison that answers the clause | `checks.contact`; `study.robot_side` (the differences with intervals) |
| 5.4 | C2: the raw push, the push per newton, per strip | `checks.stroke`; `study.robot_side` |
| 5.5 | C3, the uptake, the last word, the motion kept | `checks.who_presses`, `checks.uptake`, `checks.motion`, `study.uptake_of_the_people` |
| 5.6 | stability | `checks.stability` |
| 5.7 | the same job in both settings | `checks.contact`, `checks.motion`, `parts.screen_job` |
| 5.8 | what a missed line means; the people who met the chain's lines; the dose set | `checks.person_checks`, `study.robot_side`, `study.numbers_for`, `study.dose_set`; `report.group_table` |
| 6.2 | the three numbers; the band | `study.three_numbers`, `readings.band` |
| 6.3 | the deltoid's two questions; biceps; triceps | `readings.deltoid_fall`, `readings.press_contradicted`, `readings.biceps`, `readings.biceps_addition`, `readings.triceps` |
| 6.4 | the 20 % reference | `readings.reference_size`, `readings.reference_row` |
| 6.5 | the moved rule; the largest rise not excluded | `readings.elbow_rise`, `readings.moved`; the lines per person in `study.three_numbers` |
| 6.6 | the mechanism reading | `study.by_place`, `readings.mechanism` |
| 6.7 | the cells by place; the two strips; the number named on 6 November | `study.by_place` |
| 6.8 | the saving against the press; person by person | `readings.press_sentence`, `study.person_by_person` |
| 6.9 | before and after teaching | `parts.teaching` |
| 6.10 | stiffening; felt effort | `study.stiffening`, `parts.felt_effort` |
| 6.11 | what the thesis writes for C5 | `readings.c5_sentence` |
| 7.1 | a load of known size | `parts.weight_block`, `readings.known_load`, `readings.known_load_seen` |
| 7.2 | the help with the heavy tool | `parts.weight_block`, `readings.heavy_fall`, `readings.same_saving` |
| 7.3 | the robot's side in the weight block | `study.robot_side(people, "weight")` |
| 8 | the free job; "does the person still steer freely" | `parts.free_job`, `parts.free_round`, `parts.lower_effort`; `checks.free_motion` |
| 9.2 | the estimate and its interval | `stats.estimate`, `stats.as_ratio` |
| 9.3 | two scales; "not defined" | `study.three_numbers` (`ratio_defined`) |
| 9.4 | the p-value | `stats.estimate` |
| 9.6 | a check that should show nothing | `study.nothing_check`, `stats.plain_interval` |
| 9.8 | the sensitivity analyses a to m; "contradicts" | `sens.all_of_them`, `sens.compare`, `sens.model_h`, `stats.mixed_model`, `stats.rank_estimate`, `readings.contradicts`, `readings.opposite` |
| 9.9 | who enters; a missing main round does not shift the groups of the others. The rule for an electrode replaced between rounds is not coded: none was replaced (13.1) | `study.enters`, `session.order_and_groups` |
| 14 | the order of work and its record | `run_analysis.run`, `run_analysis._stages` |

Every number of the plan sits in `emgstudy/settings.py`, each with its section.

## Tests

```
python -m pytest                                  the tests on made-up signals and made-up people (seconds)
python -m pytest -m slow                          the whole made-up study in the real file format (minutes)
python -m pytest -m pilot --assert=plain --tb=line    the pilot and the rehearsals, blind
```

`pytest.ini` leaves the pilot tests and the slow ones out of the plain command, switches value-printing asserts off
and writes no cache into this folder. A pilot test is also skipped unless asserts are plain, so that a failing check
never prints a value of a real round. From PowerShell at low priority: `cmd /c "start /low /b /wait python -m pytest -m slow"`.

| File | What it tests |
|---|---|
| `test_stats.py` | 9.2 against cases worked by hand (six and six, six and five, four and four); the place in the session drops out; 9.4; 9.6; 9.8 m by full count; 9.8 h on planted numbers |
| `test_readings.py` | every row of every reading table: 6.2, 6.3, 6.4, 6.5, 6.6, 6.8, 6.11, 7.1, 7.2, 9.8 |
| `test_signal.py` | a known clock offset and rate; T_g; disturbed samples and the mask; the envelope of a sine; a known resting floor; a lead fault in the maximum-effort test; strokes; the values that count; the places |
| `test_checks.py` | the dose, C1, C4, C2, C3, stability and the motion kept on made-up robot logs with a known answer; how a person is judged; C1's four cells; "not judged" |
| `test_session.py` | which runs enter; the header decides kind, setting and weight; "as assigned"; the last complete run counts (the highest attempt); an extra round in the session program's own shape; the order half and the groups; the first rounds after a switch; readers that meet an empty field or a cut last row; which pause folders |
| `test_switches.py` | both branches of P07's electrode; no label on a triceps number; a doubted maximum; the selections of the sensitivity analyses |
| `test_guard.py` | a participant is refused, by the record, the folder's name and a round's header; the real run passes no switch; the freeze commit by its hash; the frozen files; the seal, also when a stage fails; the output folder; the writer; no file is opened for writing outside the writer; a blind table has no rows |
| `test_review_signals.py` | what the review found untested in 2.6, 4.1 to 4.8, 8, 9.10: each technical failure through the reading of one round; a step matched within 5 ms; a stray step dropped; the sync at its two lines; a hole in the robot's sync input; the maximum's window by its middle; a maximum from another test and from an attempt answered "no"; 2 N; a value counts by its window's middle; off the pipe and the floor by place; every round weighs the same; the effort to finish, its twin and the four counts, with a person whose maximum is not used; the conduct table's content; the kept rounds |
| `test_review_readings.py` | what the review found untested on the way to the readings: predictions 2 and 3 of the weight block; a thin half; a ratio that is not defined; the check of 9.6; the damper term, the wall factor and "fully on" through the robot's own columns; the uptake over unequal rounds; 9.8 f, g, i, j; the count of predicted signs; the stiffening index; the contact-force share |
| `test_end_to_end.py` (slow) | twelve made-up people in the real file format with planted effects, through the entry point, in the two commands of the real run; the record of the order of work; that a blind run's files do not depend on the results (two made-up studies, one with the help taken and one without) |
| `test_pilot.py` (pilot) | the pilot and the rehearsals, blind; one help-off round against `walkthrough/figs/FACTS.md`; the session program's own matcher and filter as a second opinion |

**Count on 19 November 2026, after the review fixes: 252 tests, all passing: 223 on made-up signals and people, 16 on the made-up study (slow), 13 on the pilot and the rehearsals (blind).** What was run and what was seen:
`RUN_NOTE_2026-11-19.md`.

**Not tested**, said plainly:
- Nothing over the twelve was run on real data: the pilot is one person. The statistics, the readings and the
  sensitivity analyses ran on made-up people only. Their first run on real data is the real run.
- The seal check itself (`seal.py check` over 60 GB) is not inside a test; `test_guard.py` tests how its answer is
  read. It ran once for real, through the entry point on PILOT1 and REH4: 6501 files unchanged before and after.
- `guard.check_frozen` is tested on a small made-up repository, not on this one (nothing was committed while testing).
- Model h was written by hand (no statsmodels on this laptop) and is tested on planted numbers and against the plain
  estimate; it has not been set against another program. It is a sensitivity analysis and decides no reading.
- The session record of a participant may differ from the pilot's in fields the code does not use. The fields it
  does use were set against P01's file names and headers only (structure, no values).
- An extra round and a round run again are tested in the shape the session program writes them (`study/engine.py`,
  read as code). No real record with either was opened: the first command's conduct table is the check (above).
- A hole in the robot's sync input is tested on a made-up round (the input not read for 2.5 s, and stuck low for 2 s).
  The real holes of P09 to P11 were not looked at.
- Whether the five faulty maximum-effort attempts of plan 4.5 are the ones the code drops needs the data; `q_maxima`
  in the first command's quality report shows it.
- A withdrawn help has no test: the rule is "as assigned" (4.1), so the code does nothing special for it.
- Run time and memory on twelve sessions; other versions of numpy and scipy.
- No figure of plan section 15 is made here.

## Choices the plan leaves to the code

- The robot's log is read from `samples.csv` (the file the plan names), not from `samples.npy`.
- A round is read once and kept in `cache/` under the output folder, with a fingerprint of the code that read it and
  the freeze commit of the run that wrote it; a kept round of another code version or another commit is read again.
- The session tools (`study/`, `emg/`) are not imported by the analysis. The matcher and the filter follow them line
  by line (`clock.py`, `clean.py`); `test_pilot.py` runs both on the same round and asks for the same answer.
- For a blind run, the per-round time on the pipe is not written, although the plan puts it in the quality report:
  listed per round it would show the setting.
- For a blind run, the quality report hides for free rounds every cell that shows how long the recording ran (rows,
  counts of steps and of samples), and gives a free round's reason for being left out in fixed words without a
  count: a free round's length is a result (plan section 8).
- The flat rule of 4.1 is not applied to a free round (it has no strokes); a pair with no usable sample leaves a
  free round out like any other. A session without a resting floor for a muscle is named in the quality report and
  its floor is taken as zero.
