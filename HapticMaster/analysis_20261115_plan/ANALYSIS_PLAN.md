# Analysis plan: the EMG study of the contact-force controller (P01 to P12)

**Status.** Final text, 19 November 2026: the version that is committed together with the analysis code, before
any number comparing help off with help on was computed. The commit's hash is in `FREEZE_RECORD.md` beside this
file (the plan cannot hold the hash of its own commit). Anything changed after that commit is a deviation (section
14).

How it got here: draft 1 was read by two independent reviewers (`checks/PLAN_REVIEW_question_2026-11-19.md`,
`checks/PLAN_REVIEW_logic_2026-11-19.md`) and draft 2 by a third (`checks/PLAN_RECHECK_2026-11-19.md`). Draft 3 was
read critically by the chat that wrote the analysis code (`analysis_20261119_code/PLAN_CRITIQUE_2026-11-19.md`).
Draft 4 and the code were read by three more (`checks/FREEZE_REVIEW_*_2026-11-19.md`): no fault in the planned
core, and a list of smaller ones, which are fixed here. The code chat's list of unclear rules is answered here
(`analysis_20261119_code/PLAN_GAPS.md`, points 1 to 42). The corrections made after the last three reviewers were
set against the code by the code chat, and were not read again by an outside reviewer.

Ralph's decisions and facts are in 13.1; the builder's own choices are in 13.3. Annex A: the robot checks in full
(`plan_parts/ROBOT_CHECKS.md`). Annex B: every study choice with its reason (`plan_parts/STUDY_CHOICES.md`). The
same plan in simple words: `ANALYSIS_PLAN_SIMPLE.md`.

## Summary

- **What the study asks.** Does a controller that guesses the surface, presses for the person and lightens the
  stroke lower the load on the arm's muscles? Five claims follow from the research question, and they form one
  chain (section 1).
- **Two kinds of answer.** Four claims are judged from the robot's own log against lines written before the study
  (section 5): three about the machine, one about who presses. One is about the muscles (section 6). A missed robot
  line has its own sentence and changes no muscle reading.
- **The muscle result.** Three numbers, one per muscle, over the whole job, help on against help off. Each has a
  prediction written first: the front deltoid falls, the biceps stays about the same, the triceps stays the same or
  falls a little. There is no single verdict; a table fixes which words the thesis writes for each outcome (6.11).
- **The size is predicted from the uptake.** How much of the press each person hands to the robot is measured first,
  from the robot's log. The arm model turns it into a band for the deltoid's saving. A saving that lies wholly
  outside the band contradicts the press as its cause. One that overlaps it, with an uptake shown, is "not contradicted", which is not
  support: the band is wide, and the plan says so.
- **The three numbers test the press help.** By the arm model the stroke help changes them by about nothing,
  because the push along the surface turns round with every stroke. The stroke help is tested at the hand only.
- **Moved load.** If the deltoid falls and an elbow muscle rises by a fifth of the person's own shoulder level, the
  load moved. A rise in an elbow muscle while no fall of the deltoid is shown has its own sentence.
- **The mechanism.** A fall alone is also what "relax your hand" would give. The press's lever predicts where
  the saving sits: a larger share low on the pipe than at the top. That contrast is a planned reading. It rules
  out an even relaxing, not a relief that grows with the load.
- **Where the predictions come from.** A still-arm model of where the press's line passes each joint, checked by a
  second, independent model. Directions are firm, sizes are loose, because no body was measured.
- **The heavy tool.** The weight block gives a load of known size, which shows whether the recordings can see a
  load at all, and a second prediction: the same saving in points on about twice the load.
- **The free job** is a side part: every person shown, four fixed counts, no test.
- **The unit is the person.** Twelve comparisons of a person with themselves; the order of off and on is taken out.
- **A small fixed core, the rest open.** Planned results could have failed. Everything else may be explored after
  the freeze and is labelled as such (section 10).
- **Before any look.** The plan and the code are frozen with their date; then the analysis runs once (section 14).

## 0. How to read this plan

Every number in the plan says what kind of number it is:

| Label | Meaning |
|---|---|
| physics | follows from mechanics, exact for the device as built |
| estimate | from a model with assumed inputs (above all the arm model) |
| fixed before the study | written into the protocol or the tools before the first participant |
| convention | a rule of thumb from the literature, with no reason given there |
| judgement | chosen, with its reason beside it |

Every result will be one of three kinds: planned, supporting or explored (section 10). Words and symbols are
listed in section 16; each symbol has one meaning.

## 1. From the question to what is measured

### 1.1 The question and its five claims

> "How can a control strategy for a mechanically coupled assistive device maintain desired contact force along the
> surface normal while providing power-assist in tangential directions, when surface geometry is unknown and must be
> estimated online from force-motion interaction, to reduce operator muscular load during tool-handling tasks?"

| Clause of the question | Claim | What is measured | Judged by |
|---|---|---|---|
| "estimated online from force-motion interaction" | C1: the robot's guess of the surface direction is good enough to press along | the angle between the guess and the true direction, and the stray push it causes | a line written before the study (section 5) |
| "maintain desired contact force along the surface normal" | C4: the contact force stays at the job's 15 N | the contact force while the robot presses | a line written before the study |
| "power-assist in tangential directions" | C2: the push along the surface gets lighter | the hand's push along the stroke over the contact force | a line written before the study, and a prediction |
| the problem statement's "negotiates human/robot authority" | C3: the robot takes over the press; the person keeps the last word | how much of the press the robot carries; how often the person overrules it; the motion, described | a line written before the study (5.5) |
| "to reduce operator muscular load" | C5: muscle activity falls and does not just move | three muscles, help off against help on | predictions written first (section 6) |

### 1.2 The chain, link by link

The five claims are not five separate questions. They are one chain. A muscle saving is therefore read together
with how each link before it held, person by person (5.8).

    the robot guesses the surface direction (C1)
      -> it presses along that guess and the contact force holds (C4); it lightens the stroke (C2)
        -> the person lets the robot press and keeps steering (C3)
          -> the press no longer loads the arm's joints (mechanics, section 6.1)
            -> the muscles that held that load work less, and no other muscle takes it over (C5)

| Link | Its number in this study | If it breaks |
|---|---|---|
| C1 | the guess's error in degrees; the stray push it causes along the stroke, in newton (5.2) | the press pushes along the stroke and the help disturbs the motion |
| C4 | contact force against 15 N | the job is not done as asked, and a saving could be a lighter job |
| C2 | push along the stroke per newton of contact | no stroke help reaches the hand |
| C3 | the uptake U: the share of its own help-off press that the hand gives up to the robot (5.5) | no uptake: the muscles have nothing to follow |
| mechanics | the press's share of each joint's load (arm model) | the predictions for the muscles are wrong |
| C5 | activity of three muscles in percent of maximum | the load did not fall, or it moved |

This is why the Results open with the robot's side (how much of the time the help was really on, called the dose,
and C1 to C4) and why the uptake of every person is printed beside that person's muscle numbers. Stability with
twelve different grips is part of the robot's side too (5.6).

### 1.3 The comparison

| | Help off | Help on |
|---|---|---|
| The device, the tool, the pipe, the paint, the force window, the warnings, the beat | the same | the same |
| Who presses | the person alone | the robot fills the press up to 15 N along its guess |
| The stroke | the person alone | the robot adds 0.2 times the hand's push along the surface |
| The referee that knows the true pipe | runs, cuts nothing | cuts the help when the guess is more than 15 deg off |
| What people know | each group is announced: "no help" | announced: "the robot helps"; taught one sentence before the main part |

So the comparison measures the press help and the stroke help together, as people use them once told and taught, on
this device. For the muscles, the arm model puts the predicted change on the press help alone (5.4, 6.2). Two
consequences are said wherever a result is given:
- Help off is not the same task. With the help off the person must keep the force in the window alone. A saving can
  partly be relief from that task, or expectation. The contact force, the stroke speed and the warnings shown are
  therefore reported per setting, and the direction in which a difference bends the result is said beforehand (5.7).
- The tool has no weight in the main rounds. That stands for a tool carried by a balancer. The weight block
  (section 7) is the hand-held tool.

### 1.4 What the study can and cannot answer

**Can:** whether this controller, on this device and this rendered pipe, held the lines of the four claims that
are judged from the robot's log, with twelve people; whether the muscles then behaved as the arm's mechanics predict; whether load moved to the two elbow muscles
that were measured; how that changes with a 2.5 kg tool.

**Cannot:**
- whether a guessed direction beats a fixed axis or a known surface, with people. Both settings use the same guess,
  and a robot that simply knew the pipe would give the same muscle result as long as the guess holds. So nothing in
  the muscle result depends on the surface being estimated. What bears on that clause is C1 itself, and the two
  strips against each other: on one the surface direction is constant, on the other it turns by 70 deg (6.7);
- what the stroke help does for the muscles. By the arm model its share of the three muscle numbers is about
  nothing: the push along the surface turns round with every stroke, so over an up stroke and a down stroke it
  cancels (5.4). The three numbers therefore test the press help. The stroke help is tested at the hand only (C2);
- anything against bare hands, a real tool or a real surface (the pipe is rendered, so the surface's force is exact);
- other shapes, forces, frictions or stiffnesses;
- trained workers, a working shift, or use beyond a few minutes;
- load moved into the grip, the forearm, the trapezius or the back (not measured);
- the controller without the referee.

### 1.5 Against the review's own plan

The submitted review described the validation it expected (its Phase 4 and three closing questions). Where this
study departs from it, said here once:

| The review asked for | This study | What cannot be shown because of it |
|---|---|---|
| Three conditions: unassisted work, help along a fixed axis, help along the estimate | two: help off and help on, on the same device | that estimating the surface beats a fixed axis |
| Success: "a statistically significant reduction in muscular activation" | readings on a 95 % interval. The deltoid reading "a fall is shown" (its whole interval under 1, 6.3) is the same event as a two-sided test at 5 %, so the review's criterion is met or missed by that reading, against help off only | nothing; the plan adds a size and a moved rule |
| A surface where the direction varies along the path | two strips, one constant and one turning; both in the main numbers, and compared in 6.7 | |
| Question 1: does the estimate hold under human-guided motion? | 5.2, on a rendered pipe with the referee on | the same on a real surface |
| Question 2: a stability proof for the combined system | one result per control loop, for one grip; the twelve grips are described in 5.6 | a single proof for the whole |
| Question 3: does the benefit survive where the surface is uncertain? | the numbers per strip (6.7); no fixed-axis condition | a yes or no on "survives" |

## 2. How the study was run, and why it looks the way it does

Ralph's rule: the research behind a choice should match how much the answer depends on it. The Methods justify every
choice; the Discussion weighs each one by how much the answer hangs on it. The full table, 71 choices with the reason
on record before the study, its source and its strength, is `plan_parts/STUDY_CHOICES.md`.

### 2.1 How strong the reasons are

| Strength of the reason on record | Choices |
|---|---|
| An own test on the robot (one operator, the researcher) | 11 |
| An own measurement on a person (the researcher) | 3 |
| Borrowed from another task or device | 3 |
| A convention of the field | 7 |
| A judgement | 38 |
| A practical or ethical limit | 9 |

Nine of the judgement rows have no reason on record at all; 2.3 names them.

### 2.2 The choices the answer hangs on most

| Choice | Reason on record | Strength | What it could bend | How the plan deals with it |
|---|---|---|---|---|
| Grip: no instruction, not measured | none for dropping the September note's advice to fix it | judgement, no reason | C5: a tighter grip can lower the deltoid and raise the biceps, as large as the expected saving | the biceps is the tell: the moved rule (6.5); named as a limit |
| The referee: on in every help-on round, knows the true pipe, cuts at 15 deg | safety; the 15 deg has no source | judgement | C1, C4, C5 are shown for the law with this net, not for the law alone | every cut is counted against the guess (section 5); the claim says "with the referee" |
| The job's force, 15 N | the best direct measurement found: one MSc thesis, two users, bare steel | borrowed | the size of every saving scales with it (C5, C2) | said with every size; section 11.2 says what a larger press would mean |
| People are told each group's setting and taught one sentence | so they know they can let go | judgement | C3, C5: a taught and expected saving cannot be told from the help's own | the first-try pair (6.9); the claim says "told and taught"; felt effort is flagged |
| The force window 12 to 18 N with warnings | a start value; its tuning to a help-off mean of 15 N is not on record as done | judgement | help off is a force-keeping task that help on removes; the contact force can differ between settings (C5, C4, C2) | the contact force, the stroke speed and the warnings are reported per setting (5.7); the share of the saving that the model puts on a force difference is printed with the result (9.8); sensitivity analyses j and k |
| Pipe friction 0.4 | a belt-grinding ratio from one paper | borrowed | C2: the stroke push and what the stroke help can save | said with C2 |
| Three muscles, no fourth channel | one channel per claimed mechanism | judgement | C5 "does not just move": grip, forearm, trapezius and back are unseen | named in the moved rule and in the claim |
| Two rounds per group, not three | three felt too much; checked on the pilot's own help off against on | judgement, after a look at one person | the main result rests on four rounds per setting | listed under "seen before the freeze" (section 12) |
| The order alternates by arrival; no random draw | none on record | judgement, no reason | an unseen link between who came when and how they respond | the two orders are averaged (9.2); friends and strangers are recorded |
| A tool without weight in the main rounds | it stands for a tool on a balancer; the robot never carries the weight | judgement | C5: the press is a larger share of the load than with a hand-held tool | the weight block (section 7) |
| A rendered surface, 15000 N/m | every lab test ran at it; "a safe range" from March | own robot test, weak | C1 is measured at its best: the surface's force is exact | named in section 5 and in the Discussion |
| The beat, 30 strokes a minute | a placeholder; the planned rule (the rehearsal people's own pace) is not on record as applied | judgement, no reason | stroke speed sets the stroke's load and the time in each place | stroke speed and timing are reported per setting |

### 2.3 Choices with no reason on record

Named plainly, so the thesis does not dress them up.

The nine judgement rows of Annex B without a reason on record: the surface damping; the stroke help's 5 N cap; the
referee's 15 deg; the beat's value; ordering by arrival without a draw; the first-try pair's fixed order; the force
window's 3 N each way; dropping the advice to fix the grip; using the printed handle.

Numbers without a reason inside rows of other kinds: the stroke help's 2 and 4 cm/s; the press cap of 30 N; the
strip widths and the paint's share; the 20 to 450 Hz band (no source cited); "at least eight" people.

Before P01 every run of the task on record was the researcher's own, so the start values that rehearsals with other
people were meant to tune were locked as they stood.

### 2.4 Changes after the rehearsals and the pilot that touch an analysed quantity

- The words name the force (about 15 N, "a full 1.5 litre bottle"): touches the help-off contact force.
- The taught rounds let people try the help before the round starts, and the words became "just hold the handle,
  relax your hand and guide the tool": touches the uptake and perhaps the grip.
- Two rounds per group in place of three; rests of 10, 15 or 30 s in place of 30 s.
- The free job in four rounds, with and without the tool weight.
- The maximum-effort test: always three attempts (dated 13 November).
- From P02 on a sentence about the white dot was spoken in the learning rounds; P01 did not hear it.

Not yet confirmed, and printed with the conduct table (2.6) from `approval.json` and each round's fingerprint:
that the change dated 13 November came before the version was approved at P01.

### 2.5 Deviations on record

- Electrodes 30 mm apart where SENIAM asks 20 mm (declared).
- The 0 to 10 question replaced Borg CR-10.
- The consent letter describes four conditions and 90 s trials; the study has two settings and 60 s rounds.
- The zero check is not recorded for P01 and P02.
- Three rounds broke and were run again: P04 round 7 (taught; only its uptake is used, in 6.9; the last complete run counts), P10 round 5 (first try; the second run
  counts), P06's extra round (not analysed).
- The controller's own checks that were kept with a miss on record: the guess's line (test 9b), the contact check,
  the level in test 8, the end ramp, and the known misses with the tool weight (7.3).

No further deviation is looked for in the data before the freeze. A deviation found after it goes into the
deviations list (section 14).

### 2.6 The conduct table: one row per session

Built by a script that reads only named events and fields:

| Fact | Where from |
|---|---|
| Date, start, end, order | `session_log.csv` (`session_start`, `session_end`), `session.json` (`main`, `free`), checked against the order table |
| Every run, also the failed ones | `session.json` `runs[]`: round, kind, setting, attempt, repeat, lost, fault |
| Repeats with their reasons | the log's `repeat` events; the round's header |
| Stops, faults, a program freeze | the log's stop and fault events |
| Pauses, cuts, the zero check, a help switched off for a person | the log and `session.json` |
| The program version | the log, each round's header, `approval.json` |
| Loop and sync quality | made again from the recordings by the quality report (4.8). `lamps.json` is not opened at all, so its closed parts cannot leak |
| The maximum-effort attempts | `mvc_attempts.csv` |

**Closed until the freeze,** because they hold results: the answers and the workload marks; the lamps' muscle size,
help share and contact share; `SUMMARY.md` (it has a 0 to 10 column); the screen logs (warnings, paint, the
patch's clean share); the session sheets' answers to "Did anything change?"; and for free rounds how and when the
round ended. A failed run keeps its folder, so the table lists every attempt and counts failures per setting: the repeat
rule and the "help off for this person" key could otherwise take controller failures out of sight.

**When it is built.** The full table is built with the quality report, after the freeze. Three conduct facts were
read once before it, on 19 November, because rules of this plan depend on them (4.1, 9.9): the help was switched
off for nobody; no analysed round was stopped; and the three rounds of 2.5 are the only ones that were run again.
That reading is listed in section 12.

## 3. What was recorded, and the state it is in

**The files.** One session leaves one folder with 24 round folders. Each round holds three recordings of the same
minute: the robot's log (`samples.csv`, 92 columns, 700 to 970 lines a second), the muscle recording
(`emg/recording.csv`, 2000 lines a second) and the sync board's log (`sync_prbs.csv`, 20 lines a second). Before the
session: a signal check and a maximum-effort recording. Every file and every column is listed in
`walkthrough/FILE_MAP.md`; the same in simple words with pictures is `walkthrough/WALKTHROUGH_2026-11-18.html`.

**The rounds of one session.**

| Part | Rounds | Help | Tool weight | Enters the analysis as |
|---|---|---|---|---|
| Feel, learn | 3 | off | none | in no planned or supporting muscle number; the learn rounds' levels give the practice trend of 6.9 |
| First try | 2 | off, then on | none | supporting: the help before any teaching (6.9) |
| Taught | 2 | on | none | not in any muscle number; their uptake is used in 6.9 |
| Main | 8, four groups of two | off-on-on-off, or on-off-off-on | none | the planned core (section 6) |
| Weight warm-up | 1 | off | 24.5 N | not analysed |
| Weight block | 4 | the main order, one round each | 24.5 N | a full supporting part (section 7) |
| Free job | 4 | off and on with the weight, then off and on without | 24.5 N, then none | a side part (section 8) |

**The state of the data** (blind health check of 18 November, `analysis_20261118_health/HEALTH_CHECK_2026-11-18.md`;
it split nothing by help off or on and computed no muscle level of a round):
- All twelve sessions are whole: every file is there, the program version is the same in every round, the robot's
  loop kept time, and no muscle sample is missing in any round.
- The two recordings line up to 0.14 ms (muscle recorder) and 0.25 to 0.31 ms (robot) in every analysed round.
- Five points from that check need a rule. Each has one in this plan: reference attempts with a lead fault (4.5),
  which test a reference may come from (4.5), holes in the robot's sync input in P09 to P11 (4.2), electrodes that
  moved in the free job (section 8), and three rounds that were run again (4.1).

**The data are sealed.** The raw files of P01 to P12 are read-only and fingerprinted (`data_seal/`). The analysis
never writes into those folders: every output goes to its own folder, and the seal is checked before and after a run.

## 4. From the files to numbers

Every step has a setting and a reason. A setting marked "fixed before the study" was written into the tools or the
protocol before any participant; it is kept unless a fault is shown. The analysis code writes nothing into a round's
folder: the data are sealed (section 3).

### 4.1 Which runs enter

- A round's kind, its help setting and its tool weight are read from the first lines of `samples.csv`
  (`study_kind`, `study_help`, `tool_weight_N`), never from the folder's name. The name hides the warm-up round and
  the tool weight in two free rounds.
- Analysed kinds: main, weight, first try, free job. In no planned or supporting muscle number: feel, learn,
  taught, warm-up, extra rounds. Two uses remain, both in 6.9: the learn rounds' muscle levels give the practice
  trend, as description, and the taught rounds give an uptake (robot's log).
- **A complete run:** it ran to the normal end of the round. In the session record (`session.json`, `runs[]`) the
  run is not lost, has no fault and was not stopped (`lost`, `fault`, `fatal`, `safe_stop`). A run that was stopped or that
  broke is not complete. The robot's file itself is complete when its header holds its end line (`end:`), which
  is written when the round ended; the code checks both.
- A round that was run again: the last complete run counts. On record among the analysed kinds: P10's round 5
  (first try). Its first run had no sync signal, so no sensitivity analysis with the first run is possible.
- **A technical failure**, the only reason to leave a run out: the robot's file is missing or not complete; any
  sample of the robot's log in the analysed phases (4 and 5; 7 in a free round) is not whole (`read_ok` below 1); an electrode pair is flat (under 1 microvolt over the
  strokes, the session program's own line) or has no usable sample at all in the round; or the sync fails (4.2). The health check found none of these in an
  analysed round, and this list is closed.
- Nothing is left out for how a person worked: not for pressing too hard, not for never letting the robot press, not
  for a help that was cut. Those are counted and reported per setting.
- **As assigned.** Every round counts under the setting the order table gave it, also if the help had been switched
  off or stopped. In this study that never happened: the help was not switched off for anyone, and no analysed round
  was stopped (read from the session records' conduct fields on 19 November). If a round's header and the order
  table ever named different settings, the round would count under the order table's; the header's would be kept
  beside as "as run", and the difference would be named in the quality report. The order table sets the main and
  weight rounds; first-try and free rounds count under the setting in their header.

### 4.2 Putting the two recordings on one clock

A small board sends an irregular on/off pattern to both recorders. Each recorder's time is fitted against the
pattern's step number with a straight line: time = a + b × step. The line's start a and slope b differ per
recorder: a_r, b_r for the robot and a_e, b_e for the muscle recorder.

| Step | Setting | Reason |
|---|---|---|
| Find the steps up of the pattern | muscle recorder: where its trigger bit goes from 0 to 1. Robot: where `pot1` crosses half way between its low and high level (its 1st and 99th percentile), timed between two readings | the robot's input falls slowly, so only steps up are used |
| Give each step its number | from the board's own log; a step counts as matched within 5 ms of the fitted line | the pattern does not repeat for 27 minutes, so there is one fit only |
| Fit one straight line per recorder | steps further than 3 standard deviations from the line are dropped from the fit | two clocks differ by a start and a rate, nothing else |
| Take 8.5 ms off the robot's side | use a_r minus 0.0085 s | the robot's input climbs slowly and is read half way, 8.5 ms after the real step; measured in every session (8.5 to 8.6 ms). The tools used in the sessions do not take it off; the analysis code does |
| Holes in the robot's sync input (P09, P10, P11) | the line is fitted on the steps that were seen and used for the whole round | a line carries across a hole; the health check puts the error at the far end of the largest hole under 0.2 ms (an estimate) |
| A sync fails when | a recorder shows fewer than 20 steps up, or fewer than half of them match; also when the board's own log has under 20 steps or a row of it does not fit the pattern | the session program's own rule, written before the study |

The code follows the session program's own matcher (`study/lamps.py`) and `emg/sync_align.py`; where the two
differ, `lamps.py` decides. What is left over:
0.14 ms (muscle recorder) and 0.25 to 0.31 ms (robot). Not measured: a delay inside the robot arm (a guess of 1 to
2 ms). A muscle's signal leads the force it makes by some tens of milliseconds; that is not corrected (6.7).

### 4.3 Cleaning the muscle signal

| Step | Setting | Reason |
|---|---|---|
| Muscle = one electrode minus the other | deltoid ch0 - ch1, biceps ch2 - ch3, triceps ch4 - ch5 | each single input carries a large part that both share; fixed before the study |
| Filter | the recording's mean is taken off; then a band-pass of 20 to 450 Hz (it keeps the signal between 20 and 450 swings a second), a Butterworth filter of order 4 run forwards and backwards (`emg_process.bandpass`) | the band where muscle signal lives; forwards and backwards leaves no time shift; fixed before the study |
| Mains filter | none | no mains line in any round (health check) |
| Disturbed samples | a sample is disturbed when either input of the pair is missing or more than 50 mV from that input's middle value over the recording | a lead that comes off drives an input far out of range; the samples beside a missing one are off too |
| What is done with them | the hole is filled with a straight line, the filter is run, and every filtered sample within T_g seconds of a disturbed one is masked. T_g, the guard time, is the longest time before or after a step of 200 mV at which the filter's answer is still 1 microvolt or more, with the filter run forwards and backwards as in the row above. The mask covers T_g on both sides of a disturbed sample. The code computes it once: T_g = 0.2215 s at 2000 samples a second (19 November; confirmed at the freeze) | filling alone leaves a spike in the filtered signal. This is a change from the tools as built, which only fill the hole |
| A window with a masked sample | is not used | |
| Electrode tugs (a step of the offset of more than 300 microvolt within 100 ms, the health check's line) | counted per round and reported, by the health check's own recipe (`analysis_20261118_health/health_check.py`, `pair_counts`): the pair's difference low-passed at 5 Hz, its change over 100 ms looked at every 10 ms, moments under 0.5 s apart counted as one tug; given for the whole recording and for the part that touches the strokes. No round is left out | four small ones in the main rounds of one person (P07, biceps), estimated to move a round's mean by under 1 % |

No sample is missing or that far out in any round of the study (health check), so the masking changes nothing in
the rounds. It matters for the
maximum-effort recordings (4.5).

### 4.4 From the cleaned signal to "how hard the muscle works"

1. **The envelope.** With v the cleaned signal of one muscle, the envelope is its size (the root of the mean of
   its squares) in a sliding window of 500 ms, one value every 10 ms:

       env(t) = sqrt( mean of v^2 over the 500 ms around t )

   Fixed before the study, and the same window as the maximum uses. The window's middle is taken half a sample
   late (0.25 ms), as the session tool does.
2. **The resting floor.** Even a muscle at rest shows a small signal from the amplifier and the skin. It is removed:

       own(t) = sqrt( env(t)^2 - floor^2 )   when env(t) > floor,       own(t) = 0   otherwise

   | Symbol | Meaning | Value | Status |
   |---|---|---|---|
   | env | the envelope | microvolt | measured |
   | floor | the resting floor of that muscle in that session | 1.7 to 2.9 microvolt (health check) | measured at the robot, the same for both settings |
   | own | the muscle's own part | microvolt | derived |

   **The floor's recipe.** For each pause between rounds (every gap folder but the first, which holds the
   set-up; that is 2 to 25 in a session without a round run again): the
   pair's difference, filtered as in 4.3; its size in windows of 1 s, one every 10 ms; windows with a masked sample
   or a size under 1 microvolt (a flat input) are left out; the lowest value is that pause's floor. The session's
   floor is the middle value over its pauses.

   Reason: left in, the floor makes small changes look smaller, which helps a "not moved" reading to pass. It hardly
   matters for the deltoid and the biceps (about 100 and 50 microvolt in the pilot's help-off round) and it matters
   for the triceps (about 10). Sensitivity: floor not removed.
3. **Percent of maximum.** a(t) = 100 × own(t) / MVC, with MVC the muscle's maximum from 4.5.

For the numbers by place on the pipe (6.6, 6.7) no sliding window is used, because 500 ms smears a quarter of a
stroke. There the size is taken over all samples that fall in the place, with the same floor removed. A muscle
sample takes the place, the stroke direction and the on-pipe state of the last sample of the robot's log at or
before it; samples off the pipe are not used. So the numbers of the places do not add up to the number of the job.

### 4.5 Each muscle's maximum

| Rule | Setting | Reason |
|---|---|---|
| What the maximum is | the highest 500 ms envelope value whose window middle lies between "Go" and "And relax" of an attempt, with the whole recording filtered first | fixed before the study (protocol 3.5); the tool that works it out afterwards |
| Which attempts | every attempt of every test, also a test meant for another muscle and an attempt the person called "not my maximum". Attempts marked "stopped" are not used | fixed before the study (after Schwartz 2017) |
| Attempts with a lead fault | an attempt is not used for a muscle when a window whose middle lies between "Go" and "And relax" holds a masked sample of that muscle | it removes exactly the five faulty attempts (P02: test C, attempt 1; P07: test D, attempts 1 to 3; P10: test B, attempt 1) and touches none of the other 139. Without it P07's deltoid and triceps maxima would be 18 and 14.5 times too high. P07's triceps pair was disturbed in attempt 1 only: attempts 2 and 3 of test D stay usable for the triceps, and its maximum comes from test C (2 % above its own test's best, health check) |
| The maximum is doubted when | a value that counts (4.7) in a main or weight round passes 100 % of it. The free rounds are not used for this: electrodes were knocked there | then it was not the maximum. In a job at 1 to 6 % of maximum this is not expected to act |

**The direction of the error is not known.** An effort can fall short of the true maximum, which makes the
reference too low. The highest of many noisy values can also sit above it, which makes it too high and shrinks
every number in points. A ratio does not use the maximum at all.

Sensitivity (9.8 e): the maximum from the muscle's own test only (for the deltoid, tests A and C; it changes five
maxima, by up to 29 %); the mean of the three attempts of the test that holds the highest attempt.

**P07's deltoid lead.** What the recording shows (health check): in test D, attempt 1, the deltoid and triceps
pairs jump and drop out; lead 1, one of the deltoid's two, stays missing through attempts 2 and 3 and for about
twelve minutes more, and is back before round 1. No sample is missing in any of P07's rounds. So the deltoid's
maximum comes from the tests before the fall, and every round was recorded after it.

Ralph's account (19 November, from memory; his session sheet and checklist of that day may hold more): the set-up
fell during that attempt; leads 1, 2 and 5 came off; leads 2 and 5 were connected again; lead 1's wire no longer
worked and was replaced by a new one. He thinks the electrode on the skin under lead 1 was replaced too, by a new
one on about the same spot, and he is not sure of it.

**Settled on 19 November.** "A new electrode" and "not known" lead to the same treatment, so the doubt changes
nothing. The deltoid's maximum was recorded before the fall and may have been recorded with another electrode than
the rounds, so it is not used for them. P07's deltoid enters the ratio, which needs no maximum, and is left out of
every deltoid number in points and of the moved line; with it P07 is out of the readings that use S_i (6.5). "P07
as everyone" is a sensitivity analysis (9.8 i): it shows what the numbers would be if the new electrode sat exactly
where the old one did. Had it been certain that only the wire was changed, P07 would have entered as everyone.

P07's biceps was not touched. Its triceps keeps its maximum: lead 5 went back, and the triceps' highest value
before the fall (test C) and after it (its own test, attempts 2 and 3) differ by 2 % (health check), which fits an
electrode that was not changed.

The same holds for any muscle whose maximum is doubted.

### 4.6 The robot's side

| Quantity | How | Reason |
|---|---|---|
| Time weight of a sample of the robot's log | the time to the next sample, at most 5 ms | the samples are uneven (0.8 to 3.7 ms in the pilot round); 5 ms is the logger's own line for a gap, passed twice in the whole study |
| Place around the pipe | theta = the angle of the tool as seen from the pipe's axis, worked out from the tool's position and the axis's position in the scene | the log holds the position, not theta |
| On the pipe | contact force `contact_N` at 2 N or more | the screen's own line for "the tool is on the pipe"; the controller's own touching flag cannot tell the pipe from a wall of the invisible box |
| The two strips | `phase` 4 (sideways) and 5 (up and down). The phase decides, not the tool's place: the slide from one strip to the other at the start of phase 5 is inside | the count-in and the end are not sanding |
| A turning point | a highest or lowest point of theta (phase 5) or of the position along the pipe (phase 4) that stands out by 20 deg or more, or by 5 cm or more. It is looked for on a 10 ms grid inside the phase, as the pilot's script does (`walkthrough/make_figs.py`, `stroke_direction`) | the rule used on the pilot round |
| A stroke | from one turning point to the next. The first and the last stretch of a strip count, although they are partial | |
| The stroke time | from the turning points; the file of the beat's ticks is not needed | |

### 4.7 One number per round, per person

- **Which values count.** A value of a(t) counts when the middle of its window, put on the robot's clock (4.2),
  lies in phase 4 or 5 and the last sample of the robot's log at or before that moment has the tool on the pipe.
  Nothing is
  asked of the rest of the window. Reported per round: how many values count, and the share whose window reached
  outside the strips or off the pipe.
- **Per round and muscle:** the plain mean of the values that count (they are 10 ms apart).
- **Per person, setting and muscle:** the mean over that person's rounds of that setting. Every round weighs the
  same.
- **Help on against help off:** the ratio and the difference in points (section 9).
- **By place:** per round, place and stroke direction, the size over the samples in that cell (4.4); the round's
  value for a place is the mean of its up value and its down value; a direction with under 0.5 s of signal in a
  cell is left out of that round's value. If neither direction has 0.5 s, that round gives no value for the cell,
  and the person's value is the mean over the rounds that have one. On the sideways strip the two directions are
  taken apart in the same way.

### 4.8 Quality checks that are reported with the results

The quality report is made first and splits nothing by setting (section 14). Where a row below says "per setting",
that part is printed with the results.

| Check | What is reported |
|---|---|
| The robot's loop | samples per second, late samples, samples that are not whole, per round |
| The sync | steps matched and the leftover error, per round |
| Resting levels | per pause and muscle, over the session |
| Time on the pipe | share of the two strips with the tool on the pipe, per round; per setting with the results |
| The maxima | which attempt each came from; attempts not used; doubted maxima |
| Motor noise | Not checked: the lab was no longer available (Ralph, 19 November). The data are taken as they are. It could only matter for the triceps, which is nearly idle and is read as description (6.3). It is named once as a limit of the triceps numbers. The triceps' cells where the arm model predicts it idle (6.7) show whether it rises with the help on; such a rise would fit motor noise or stiffening, which cannot be told apart |
| A check that should show nothing | the two help-off groups of each person against each other (9.6). It holds muscle levels, so it is printed with the results, not in the quality report |

## 5. Part A: did the controller do its job with people

Six checks from the robot's own log: the dose, the four claims judged from that log (C1, C4, C2, C3), and
stability. Then two things the muscle result leans on: whether the same job was done in both settings, and what a
missed line means. The exact recipes of the first five checks, with every column, every condition and the code
line each rests on, are Annex A (`plan_parts/ROBOT_CHECKS.md`). Where this section and Annex A differ, this
section holds. Stability (5.6) and the job done (5.7) are given
here.

**What all checks share.**
- Scored on the eight main rounds, in the two strips, with every sample of the log weighted by its time. The help-on rounds
  carry the lines; the help-off rounds are described beside them and never pooled with them.
- One number per round, then the mean of a person's four rounds of that setting. A person passes when that number
  meets the line. The dose is the exception: its line is judged in each round (5.1), and a person passes the dose
  when each of their four help-on rounds meets it. The result is the count of
  people who pass and the worst person. No significance test is used.
- A speed band (C1's three lines, C4's two bands) with under 1 s of time in a round gives no result for that
  round. The person's number is then the mean over the rounds that have one, and "not judged" when none has. The
  dose and C3 are taken over all time on the pipe and all held time, so the rule does not apply to them.
- Counted out, the six checks hold eight scored lines: the dose (1), C1 (3), C4 (2 bands), C2 (1), C3 (1), and
  stability, which has none. C1's three lines answer two questions (5.2). With twelve people and that many lines, at least one miss somewhere is close to
  certain. 5.8 says what each miss means.
- C1 and C4 are also given per strip. The up-and-down strip is the one where the surface direction turns, so it is
  the one that carries the question's "unknown surface".
- The same recipes run on the first-try pair, the weight block and the free job, printed apart.

**An honest note on the lines.** Each number below was written before the first participant, for a lab test with
one operator (the researcher) and other conditions. None was written for the study's own rounds. How each number is
applied to those rounds (which moments count, one number per person, the count over twelve) is fixed in this plan:
after the sessions, before any look. For one line the lab record predicts a miss (5.2); for one the physics does
(5.4).

**Words used below.** The robot's press is P_r. "Trusted": the controller has seen the tool slide for 150 ms on this
contact and so believes its guess. A "ramp": the help fading in or out over 0.3 s. A "landing": the tool coming
onto the pipe. A "cut": the referee switching the help off because the guess is more than 15 deg off. "Held time":
the time the press is switched on and the controller sees contact.

### 5.1 The dose: was the help really on?

- **Asks:** in a help-on round, for what share of the time on the pipe was the help fully on?
- **"Fully on":** the controller sees contact, the guess is trusted, no ramp is running, the referee is not cutting,
  and the tool is not at a wall of the invisible box around the work space.
- **Line:** fully on for at least 80 % of the time on the pipe, in each help-on round. It was a proposal of 10
  November for repeating a round, never agreed and never built.
- **Read against the prediction, not only the line.** Physics predicts about 99 %: one contact per round costs
  0.45 s before the help is full. The 80 % is missed only after about 24 landings or 10 s of cuts in one round, so
  passing it says little. What is reported and read is the number itself against 99 %.
- **Reported with it:** the time in every other state (ramping, waiting for trust, cut, stopped, at a wall), the
  landings and cuts per round, and the same states with the help off ("would the help have been on"). A landing
  is counted where the contact force rises through the 2 N line (4.6) inside the two strips; the contact that
  stands at the start of the first strip is the round's first.
- **Cannot show:** that the help was taken (5.5); the dose without the referee; that the guess was good (a guess up
  to 15 deg off still counts as fully on).

The Results open with the dose. It is never a reason to leave anyone out.

### 5.2 C1: the guess of the surface direction

- **Asks:** wherever the robot presses, is its guess close enough to the true direction?
- **Why 4.6 deg:** a guess that is off by an angle makes the robot's press push along the stroke, with a force of
  P_r times the sine of that angle. People feel a change of force from about 8 % (borrowed from one study of the
  arm). 8 % of 15 N is 1.2 N, which is reached at 4.6 deg.
- **Two questions, no single judge (decided, 13.1).**

  | Question | Asked in | Its lines | What it tests |
  |---|---|---|---|
  | 1. Is the guess accurate? | degrees | the check written on 5 November for a lab recording. Line 1, slow or still (under 5 cm/s), while the press is held and trust has been reached on this contact: within 4.6 deg for at least 95 % of the time. Line 2, sliding: the middle error at most 0.5 deg worse than the plain guess (the simpler guess it was built from) | the estimator itself. It does not depend on how people behave |
  | 2. Did its error reach the hand? | newtons | line 3: the stray push at most 1.2 N for at least 95 % of the time, with every cut by the referee counted as a miss. The 95 % is borrowed from line 1 | the link of the chain, at the press the robot really gave. It is strictest for the people who hand over most |

  Per person each question gets a yes or a no, and the two give four cells:

  | Accurate (lines 1 and 2 both hold) | The error reached the hand (line 3 is missed) | The thesis's words for that person |
  |---|---|---|
  | yes | no | the guess held |
  | no | no | the guess was off [at stops; while sliding], and at the press the robot gave, its error stayed under what a person feels |
  | yes | yes | the guess passed its recorded check, and its error still reached the hand for [x] % of the time. The missed time is given in three parts: under a cut; over the line while sliding; over the line while slow (the robot may press up to 18 N, where 3.8 deg is enough) |
  | no | yes | the guess was off and its error reached the hand |

  The result of C1 is the count of the twelve in each cell. "C1 held" is written for a person only in the first
  cell. A person can have no result on a line ("not judged", above). For question 1: a missed line settles "no";
  one line held with the other not judged gives "not judged". A person who is not judged on at least one of the two questions is in
  no cell and is named. The four cells then add up to fewer than twelve, and each question's own count is printed
  beside them.
- **Why two.** The requirement was a force from the start: the stray push may not pass 1.2 N, the smallest change
  of force a person feels. The 4.6 deg is that requirement worked out for a robot that presses the full 15 N; when
  the hand carries part of the press, the robot presses less, and a larger angle gives the same stray push. So the
  stray push alone is partly a count of behaviour (below), and the angle check alone does not say whether an error
  mattered. Each answers what the other cannot. Decided on 19 November; it replaced a first decision of the same
  day that let the stray push judge alone.
- **Lab record:** line 1 was missed each of the three times it was scored (91.1, 81.8 and 94.7 %) and kept as a
  recorded override. Line 2 passed each time. So the expected cell is the second one: off at stops, with the error
  not felt at the hand unless the robot was pressing hard at those stops.
- **Physics predicts:** about 1 deg of lag on the curve while sliding, none on the sideways strip. The risk sits at
  the stroke ends, where the tool stops and the guess is held.
- **Reported with it:** the result per stop as well as per moment (the moments of one stop are one fact), per strip,
  and every cut. Also, with no line: the guess's plain error (its middle value and its 95th percentile), per strip,
  sliding and slow. It is taken over the lines' own samples (the press held and trust reached on this contact),
  split at a speed of 5 cm/s as lines 1 and 2 are, weighted by time, per round and then as the mean of the
  person's four rounds. That is the direct picture of the estimator. With it: the share of that time within
  4.6 deg, which is what the stray push would have been if the robot had pressed the full 15 N. Annex A's
  "open-face set" of the lab scorer needs the scene's wall and end margins; in its place line 1 is also printed
  over all such time on the pipe (contact force 2 N or more).
- **What the second question cannot show alone.** The stray push is the robot's press times the sine of the error. When a person
  hands over little, the robot presses little, and a large error still passes: at 5 N of robot press the line is
  met up to 14 deg. So the count of people who pass it is partly a count of behaviour. That is why the first
  question stands beside it. And 1.2 N is what a person feels; a push that is not felt still acts on the stroke. It is a fifth of
  the stroke's friction (6 N) and more than the stroke help's whole saving (1 N). So C2 is given per strip, with
  the mean stray push along the motion beside it (5.4).
- **Cannot show:** that the method works on a real surface. Here the surface's force is exact because the pipe
  lives inside the device's own model, and the friction acts exactly against the motion, as the method assumes. The
  referee was on in every help-on round: each cut is a moment at which the controller alone would have pressed more
  than 15 deg off.

### 5.3 C4: the contact force

- **Asks:** while the robot fills the press, does the contact force stay at the job's 15 N?
- **The press law as built** (P_h is the hand's own press, P_r the robot's):

      P_r = 0             when the hand presses more than 15 N
      P_r = 15 N - P_h    from a 3 N pull to a 15 N press
      P_r = 18 N          when the hand pulls more than 3 N

- **Line** (requirement 4a, 31 October): while the robot fills, the contact force is within 1.2 N of 15 N for at
  least 90 % of the time, sliding and still apart. "While the robot fills" is read as: the help is fully on and the
  hand presses at most 15 N.
- **A band without a result.** A missed band settles "no" for the person; one band held with the other not judged
  gives "not judged".
- **The claim is narrower than "the force is held".** Above 15 N the person sets the force, and before trust or
  under a cut nobody fills. So the contact force over all time on the pipe is printed beside, in both settings.
- **The comparison that answers the clause.** On a rendered pipe the 15 N holds by the device's own arithmetic
  while the robot fills, so a pass says little. What bears on "maintain desired contact force" with people is
  whether the force is kept better with the help than by the person alone. So, per person, over all time on the
  pipe: the share within 1.2 N of 15 N and the size of the error (the root of its mean square), help on against
  help off, each with the difference and its interval by 9.2. It is supporting, with no line.
- **Lab record:** missed once, with the known surface (80 % while still); every miss was a pull past 3 N.
- **Physics predicts:** 0.28 N low on average on the curve (the tool's own mass going round the bend), 15 N on the
  sideways strip. Every predicted miss lies below 15 N, and none passes 1.2 N unless the hand pulls past 3 N. A
  resting arm low on the pipe can do that.
- **Reported with it:** every miss sorted by its cause: a pull, the curve, the guess, other.
- **Cannot show:** a force measured at a real surface; that 15 N is the right force for the job.

### 5.4 C2: the stroke push

- **Asks:** is the hand's push along the surface lighter with the help on?
- **The mechanics.** Sliding costs friction: mu times the contact force, with mu = 0.4 for this pipe. The robot adds
  G = 0.2 times the hand's own push. So where the stroke help is full, the hand's push per newton of contact falls
  from mu to mu / (1 + G), from 0.40 to 0.33: a ratio of 0.83.
- **Line** (requirement 5c, 2 November): for the same stroke, the hand's push along the surface is at least 13 %
  lower (a ratio of at most 0.87). The push is taken as its size over a round (the root of the mean square), so
  that pushes in the two stroke directions do not cancel.
- **Physics predicts** a ratio of 0.85 over whole strokes, because at the turnarounds the stroke help is off. So
  the line has 2 points of margin, and longer stops use that up. A miss is a likely result.
- **Two numbers, and which is used where.** The line is on the raw push. With the help off the contact force is
  the person's own, with the help on it is 15 N, and the push scales with it: one newton more contact with the help
  off moves the raw ratio by about 6 %. So the raw ratio is partly set by how hard people press without help. The
  line is judged as written, on the raw push. The chain of section 1 ("the help lightens the stroke") is read on
  the push per newton of contact, which takes that out. That second number has no pass line: it is given as the
  ratio help on over help off with its interval (9.2), and as the count of people for whom it is under 1. Its
  recipe: per round, the size of the hand's force along the surface divided by the size of the contact force
  (each the root of the mean of its squares, over the same samples on the pipe; the contact force with the damper
  term, as in C4); per person, the mean of the four rounds of a setting. It is a quotient of two sizes and not the
  size of a quotient: a sample with little contact would weigh many times a normal one in the second form, and a
  person alone has more such moments than the robot's fill leaves, which would lean the number toward "lighter
  with the help" for a reason that is not the stroke help. With friction alone, size over size gives the friction
  number itself, 0.40, however the contact force varies. Annex A's other number, the mean push over the mean contact force where
  the stroke help is full, against 0.40 and 0.33, is printed beside as the law against the physics.
- **Per strip.** Both numbers are also given per strip. On the up-and-down strip the guess lags the motion, and
  that lean of the press lightens the stroke as well. The sideways strip has no lag and is the clean one. The mean stray
  push along the motion is printed with it.
- **The stroke help and the muscles.** The push along the surface is friction, 0.4 × 15 N = 6 N, and the stroke
  help takes 1 N of it. On the up-and-down strip that push turns round with every stroke: going up it adds to the
  shoulder's load, going down it takes from it. Added to the arm model, the stroke help changes the three whole-job
  numbers by 0.00, -0.02 and -0.02 Nm (`checks/check_critique_2026-11-19.py`). On the sideways strip the push lies
  outside the plane of the three muscles. So the three muscle numbers test the press help, and the stroke help is
  tested at the hand only. Where it could show in a muscle is up strokes against down strokes (section 10).
- **What a miss means, in the words of the record:** "Under 13 % less push ... the stroke help does not serve C5 on
  this device, and that is reported." The other half of that check, the muscle change from the stroke help alone,
  cannot be run: the study has no setting with the stroke help only.
- **Cannot show:** that people feel it; how a lighter push splits between the stroke help, a leaning press and a
  different stroke.

### 5.5 C3: who presses, and who has the last word

- **Asks:** does the robot take over the press, and does the person keep the last word?
- **Line** (check 1 of 2 November): the robot presses at least 5 N, a third of the level, for at least half of the
  held time. It was written for a 5 minute run with a display of who presses, and it never ran. The study has no
  such display and 60 s rounds. The record's consequence of a miss: the press law "is reconsidered".
- **Passing says little alone:** the line is met when the hand gives up only a sixth of the press on average. So the
  uptake is read beside it.
- **Uptake:**

      U = 1 - (the hand's mean press with the help on) / (the hand's mean press with the help off)

  with the press taken along the true surface direction, over the time on the pipe, and with its sign: a pull
  counts as a negative press. Per person, U_i is made from the mean over the four rounds of each setting. The
  uptake of the twelve is made from the twelve U_i as in 9.2, with its 95 % interval. U mixes the law and the person: the
  hand's press also carries the arm's own weight, and U can be below zero. U above 1 means that the hand's mean press is below zero: the arm hangs on the
  handle, the robot presses more than 15 N (the law allows up to 18 N) and so holds up part of the arm, by up to
  3 N. It is the one place where the help carries weight, and the share of held time with the hand's press below
  zero is printed (the press along the true surface direction, as in the uptake; the controller's own reading
  along the guess is printed beside). One count is given with it: how many of
  the twelve handed over a third of the press or more (U_i at or above 1/3). That number is the same judgement as
  the 20 % reference of 6.4. For the twelve, "an uptake is shown" when the whole interval is above zero (6.8).
- **Physics predicts** nothing here: the law leaves the choice to the person. Between a 6 N pull and an 18 N press
  the screen looks the same, so nothing seen or felt tells the hand that it may press less. The uptake is an outcome.
- **The last word.** Two numbers show that the person can overrule the robot: the share of held time with the hand
  pressing above 15 N (the robot then presses nothing), and the share with a pull past 3 N.
- **The motion kept** is description, not a claim that can fail. Per setting and strip: how far the tool was from
  the strip's middle line, the time more than 3 cm beyond the strip's edge (measured sideways; the strips' half widths are 4 deg around
  the pipe for the sideways strip and 2 cm along it for the up-and-down strip, from the session program's
  settings), the strokes made against the 9 and 18 asked, and the stroke time against 2 s (the middle value over
  the whole strokes; the first and the last stretch of a strip are left out) (taken from
  the tool's turning points). The help-off rounds are the yardstick: the difference is given with its interval.
- **Cannot show:** whether people hand over the press when nobody tells them (the first try looks at that);
  authority that changes with the guess's confidence, which was not built.

### 5.6 Stability with twelve grips

The stability analysis was done for one operator's grip. The study is its test with other people. Per round and
setting: the share of time on the pipe with the shake signal above the shake guard's 1.5 N (the column `sigma_s`:
the size of the hand's force between 12 and 25 Hz over the last 0.2 s), the rounds in which
the guard's rule would have fired (`sigma_s` above 1.5 N for 1.5 s without a break, inside the two strips;
the logged flag `guard_fired` is printed beside, because it latches and also runs outside the strips), and every stop by the experimenter with its reason. Help
off beside help on. No line is on record, so this is description. A shake with the help on would also raise muscle
activity, so it is read with section 6.

### 5.7 Was the same job done in both settings?

Help off is not the same task (1.3). So for every person and setting:

| What | From |
|---|---|
| The contact force: its mean, the share of time within 12 to 18 N, the share within 1.2 N of 15 N | the robot's log |
| The time under each warning ("press harder", "press lighter") | the screen's log (closed until the freeze) |
| The paint left at the end of the round | the screen's log (closed until the freeze) |
| Strokes made, stroke time, stroke speed | the robot's log |
| How far the tool was from the strip | the robot's log |

The share within 12 to 18 N is taken on the force the screen used for its window and for the paint (`contact_N`,
without the damper term). The share within 1.2 N of 15 N and the mean are taken on the contact force with the
damper term, as in C4.

**The direction of the bias, said now.** If the help-off contact force sits below 15 N, the help-on job is the
heavier one, which works against a saving. If it sits above 15 N, it works toward one. By the arm model one newton
of difference is 3.9 % of the shoulder's load; that share is printed with the main numbers (9.8). Two sensitivity
analyses are built on this: the three muscle numbers with the help-off moments limited to a contact force within
1.2 N of 15 N (9.8 k), and with every place on the pipe and each stroke direction weighing the same in both
settings (9.8 j).

The zero of the force sensor was not recorded for P01 and P02. An offset of 0.1 N is 0.7 % of the press, and the
push along the stroke is averaged over both stroke directions, where an offset changes sign.

### 5.8 What a missed line means

The checks are not a gate that the muscle result must pass. Four rules, then each miss's own sentence:
- A machine line is the dose, C1, C4 or C2. C3 is the person's side: a miss there means the robot carried less than
  5 N of the press for most of the held time, not that the machine failed.
- A line is missed when at least one of the twelve misses it. The thesis then names the line, the count and the
  worst person, and writes "held for [n] of 12".
- A person who is "not judged" on a line is named, and the count is then "held for [n] of [m] judged".
- No missed line changes a reading of section 6.

| Missed | What the thesis says | What it does to the muscle result |
|---|---|---|
| The dose | the help was fully on for [x] % of the time on the pipe, against 99 % expected, because of [landings, cuts] | the three numbers are given for all rounds and, beside, without the help-on rounds under 80 % (every help-off round stays); that second set is printed only when someone missed the dose line. A person who then has no help-on round left in a group is left out of the second set and named |
| C1, question 1, line 1 (slow or still) | as in the lab, the guess drifts when the tool stops | read with question 2: if the stray push stayed under 1.2 N, the drift did not reach the hand |
| C1, question 1, line 2 (sliding) | while sliding, the guess was more than 0.5 deg worse than the plain guess | read with question 2, as line 1 |
| C1, question 2 (the stray push) | the press pushed along the stroke by more than people feel, for [x] % of the time | a link of the chain is weak: a saving is still a saving, but the help disturbed the stroke |
| C4 | the 15 N was not held for [x] % of the time, because of [pulls, the guess, other] | if the cause is the person's pull, it is behaviour; if it is the guess, it is the controller |
| C2 | the stroke help did not reach its line | by the record, the stroke help does not serve C5 on this device (by the arm model it does not show in the three muscle numbers either way, 5.4); the press help is not touched by this |
| C3 | for [n] of 12 people the robot pressed 5 N or more for less than half of the held time; their uptake was [x] | their uptake is printed beside; 6.2 predicts each person's saving from it |

In every case the count of people who passed is the result. The three muscle numbers are also given for the people
who met the chain's lines (the dose, C1's second question, C4, C2 by its line on the raw push, C3; the table is headed with that list, not with "C1 held", which needs both questions; a person who is not judged on one of these lines is not in it): numbers beside the main ones, with no
reading. If a half has fewer than two such people, their numbers are listed per person without an interval.

### 5.9 Traps in the log

The names of several columns mislead, and each of these would give a wrong score: the trust ramp and the referee's
flag are computed with the help off too; the "holding" flag is 1 while the robot presses nothing; the robot's press
is logged before the wall factor; the controller's own touching flag cannot tell the pipe from a wall; the contact
force column has no damper term; the hand's press column is along the guess, not the true direction. Annex A lists
them with the code lines, and 14 corrections to the outline's statement of these checks.

## 6. Part B: did muscle load fall, and not just move (C5)

Decided by Ralph on 18 November: no single named number. The main result is all three muscles over the whole job,
reported together, each with its prediction written first, plus a rule for when load only moves.

The three muscles: the front deltoid lifts the upper arm forward at the shoulder; the biceps bends the elbow; the
triceps straightens it.

### 6.1 The mechanics behind the predictions

The help takes the press off the hand. What that does to a muscle follows from where the press's line passes the
joint that the muscle moves. A force turns a joint with a moment: the force times its distance from the joint. The
pipe's surface direction points at the pipe's axis everywhere, so the press always points at the axis:

    M_press(theta) = P L sin(phi - theta)

| Symbol | Meaning | Value | Status |
|---|---|---|---|
| M_press | the press's moment about a joint | Nm | derived |
| P | the press | 15 N | settled (the job's force) |
| L | distance from the pipe's axis to the joint | shoulder about 0.54 m, elbow about 0.5 m | estimate; no body was measured |
| phi | the joint's height angle seen from the pipe's axis | shoulder +21 deg; elbow -14 deg (the elbow moves with the hand; this is where the press's line passes through it) | estimate; ranges below |
| theta | the place on the pipe, 0 at its middle, positive up | -40 to +30 deg | set by the strip |

How sure the angles are. Two codes written apart agree on the middle values. Between body sizes the shoulder's
angle is 15 to 25 deg, and 12 to 27 deg if the shoulder also sits 5 cm further back or forward (the second code,
`checks/check_a_model.py`; the plan's own script varies less and gives 17 to 23). The elbow's angle is -19 to
-11 deg (second code; -16 to -13 in the plan's own script), and the place where the triceps starts to hold is
between -7 and +16 deg (second code; +1 to +6 in the plan's own script). The wider range is used wherever a border matters.

Added to the press's moment is what the arm's own weight asks of each joint. Together (average body, still arm, Nm):

| Place | Shoulder must hold: help off / hand gives up all | Elbow must hold: help off / hand gives up all |
|---|---|---|
| The pipe's lowest point on the strip, -40 deg | 10.3 / 3.2 | 5.9 bending / 2.7 bending |
| -20 deg (also the sideways strip) | 7.8 / 2.5 | 3.5 bending / 2.7 bending |
| The pipe's middle, 0 deg | 5.4 / 2.5 | 0.6 bending / 2.5 bending |
| The strip's highest point, +30 deg | 2.9 / 4.1 | 2.6 straightening / 2.0 bending |

"Bending" is held by the biceps side, "straightening" by the triceps side. In words:
- Low on the pipe the press loads the shoulder and the biceps. Taking it away unloads both.
- Around the middle the press was also propping up the forearm. Taking it away unloads the shoulder and hands the
  forearm's weight back to the biceps.
- High on the pipe the press was pushing the arm up and back; the triceps held against it. Taking it away unloads
  the triceps, loads the biceps, and adds a little to the shoulder.

**Over the whole job.** The job is weighted as it was run: 18 s at -20 deg (the sideways strip) and 36 s of a
stroke that swings like a sine between -40 and +30 deg. Over that job the press is 0.58 of the shoulder's still load
for the average body. This share is called kappa.

| kappa over the job | Value |
|---|---|
| average body | 0.58 |
| between the three body sizes | 0.53 to 0.64 |
| also with the shoulder 5 cm further back or forward | 0.44 to 0.67 |

The model is `arm_model_calls.py`. Its block 1 prints the table by angle, its blocks 6 to 10 every other
arm-model number used in sections 6 and 7, and it is frozen with the plan.

**Weak spots of the model**, said wherever a prediction is used:
1. The body is assumed. The protocol fixes the hand's and the elbow's height, not how far forward the shoulder sits.
2. It stands still. One help-off round of the pilot (one person, the researcher) shows up strokes and down strokes
   loading the deltoid and the biceps very differently, which a still arm cannot show. With the stroke's friction
   added, the model gives the deltoid 9.6 against 7.8 Nm low on the pipe (up stroke against down stroke), 7.7
   against 4.3 in the middle and 5.8 against 1.9 at the top (`checks/check_critique_2026-11-19.py`, block 1). The whole-job prediction holds only because up and
   down get the same time; sensitivity analysis j guards that (9.8).
3. It is one plane, without grip. The sideways strip moves the hand out of that plane.
4. Activity is not proportional to load: for the deltoid it is closer to a line with an offset, and nobody measured
   its front part below 20 % of maximum.
5. The front deltoid shares the forward lift with muscles that were not recorded (part of the chest muscle, deeper
   shoulder muscles, the biceps), and its own lever is smallest with the arm near the side. A fall in its signal can
   also be a change in how these share the load. The biceps is a poor meter of elbow load at low levels.
6. No study measured this posture muscle by muscle.

So directions are predicted firmly, sizes loosely.

### 6.2 The three numbers, and what is predicted for each

For each muscle: the mean activity over all time on the pipe in the eight main rounds (4.7), help on against help
off. The same three numbers are printed per strip beside the pooled ones.

**The three numbers test the press help.** By the arm model the stroke help changes them by about nothing (5.4),
so every prediction below comes from the press alone.

**The prediction is a rule, not a number.** The saving depends on how much of the press people hand over:

    predicted saving of the deltoid = U × kappa × (1 - c)

| Symbol | Meaning | Value | Status |
|---|---|---|---|
| U | the uptake: the share of the press the hand gives up (5.5) | measured from the robot's log | measured |
| kappa | the press's share of the shoulder's still load over the job (6.1) | 0.44 to 0.67 | estimate (arm model) |
| c | the share of the deltoid's activity that the help cannot touch (posture, the stroke itself) | 0 to 0.30 | a guess in every file |

**The order of work, fixed here.** The uptake is made first, from the robot's log alone. From it the predicted band
for the twelve is written down. With U_low and U_high the two ends of the 95 % interval of the twelve's uptake
(5.5):

    low end of the band  = U_low × 0.31    when U_low is zero or more;     U_low × 0.67    when U_low is below zero
    high end of the band = U_high × 0.67   when U_high is zero or more;    U_high × 0.31   when U_high is below zero

0.31 is the smallest kappa with the largest untouched share (0.44 × 0.70); 0.67 is the largest kappa with nothing
untouched. For an uptake below zero (a hand that presses harder with the help on) the two swap places, because the
predicted change is then a rise. Only after the band is written down are the muscle numbers made.

| Muscle | Predicted over the job | Size (still arm; 18 s sideways, 36 s of a sine stroke) |
|---|---|---|
| Front deltoid | falls, if the press is handed over | inside the band: 10 to 22 % at an uptake of a third, 31 to 67 % at an uptake of 1, nothing at an uptake of 0 |
| Biceps | about no change | -0.4 to +0.2 Nm on 2.2 to 3.1 Nm: a fall low on the pipe and a rise high on it cancel; the balance differs between people |
| Triceps | no change or a small fall | up to -0.6 Nm, all it holds; it holds little to begin with |

### 6.3 How each number is read

R is the ratio help on over help off (0.80 means 20 % less); the saving is 1 - R. Points are points of %MVC, help on
minus help off. Both come with a 95 % interval (section 9). "The interval contains 1" means that 1 lies between its
two ends. Every line is tested on the numbers before rounding.

**Front deltoid.** Two questions, in this order:

| Question | Reading |
|---|---|
| Is a fall shown? | **a fall is shown:** the whole interval of R is under 1. **a rise is shown:** the whole interval is above 1. **cannot tell:** the interval contains 1 |
| Is the press prediction contradicted? | **smaller than the press predicts:** the interval of the saving lies wholly under the predicted band. **larger than the press predicts:** it lies wholly above the band, a warning sign for expectation. **not contradicted:** the two overlap, and an uptake is shown (6.8). **cannot tell:** the two overlap, and no uptake is shown |

"Not contradicted" is not support. The band is the uptake's interval times a model range that is more than twice
as wide at its top as at its bottom. At an uptake near 0.4, this reading comes out for a saving anywhere between 5
and 30 %, whatever the saving's cause (9.7 gives the numbers). It catches mainly two things: no saving, or a rise,
where an uptake is shown; and a saving far above what the press allows. The band's two ends are printed with it. "As predicted" for the deltoid
means: a fall is shown and the press prediction is not contradicted.

**Biceps.** The prediction is "about no change". "About" needs a size, and the size is the moved line of 6.5: a
fifth of the person's own shoulder level. With x_i the biceps' change in points for person i and S_i that person's
own deltoid level with the help off (6.5):

| Reading | When |
|---|---|
| as predicted | the change is shown to be smaller than the line, both ways: the whole interval of the mean of (x_i - 0.20 S_i) is under zero and the whole interval of the mean of (x_i + 0.20 S_i) is above zero |
| not as predicted: it rose | the whole interval of the mean of x_i is above zero, and the mean of (x_i - 0.20 S_i) is zero or more |
| not as predicted: it fell | the whole interval of the mean of x_i is under zero, and the mean of (x_i + 0.20 S_i) is zero or less. Harmless for "moved". The arm model itself allows a small fall (up to 0.4 Nm on 2.2 Nm); a larger one fits a general relaxing as well as the lever (11.1) |
| cannot tell | anything else |

If the reading is "as predicted" and the interval of the mean of x_i lies wholly on one side of zero, the thesis
adds: "a rise (or a fall) of [x] points is shown; it is under the line".

**Triceps: description, and said so.** In the pilot's help-off round the triceps worked at about 1 % of its maximum.
A line that comes from another muscle can then only be passed by a doubling, so it cannot fail in any useful way,
and a ratio is unstable on a muscle that is nearly idle. The triceps is therefore reported in points, with its
interval, and in words: "a rise is shown" if the whole interval of the mean of x_i (points) is above zero,
otherwise "no rise shown". Its ratio is printed beside when it is defined (9.3). The triceps still enters the
moved rule (6.5).

There is no single verdict on C5. What the thesis writes for each combination is fixed in 6.11.

### 6.4 The reference line for the size: 20 % (decided, 13.1)

When a fall of the deltoid is shown, its size is also read against R = 0.80:

| The interval of R | The thesis says |
|---|---|
| All of it at or under 0.80 | "a saving of at least 20 %" |
| All under 1, estimate at or under 0.80, upper end above 0.80 | "a saving; best estimate [x] %, at or above the reference; the data also fit [1 - upper end] %" |
| All under 1, estimate above 0.80, lower end at or under 0.80 | "a saving; best estimate [x] %, under the reference; the data also fit [1 - lower end] %" |
| All under 1 and all above 0.80 | "a saving, smaller than 20 %: between [1 - upper end] and [1 - lower end] %" |

What 20 % is: a judgement that the mechanics give a meaning to. By the arm model it is the saving of a hand that
gives up about a third of the press: 0.34 for the average body, and 0.30 to 0.65 over the body sizes, the
shoulder's place and the untouched share c (`arm_model_calls.py`, block 9). It sits near three outside marks, none
strong alone: a longer holding time by the endurance models (11.2); the smallest change people notice (24 to 28 %,
back muscles, one group); the usual size of an industrial intervention. It is a reference and not a pass line: no
source says where a saving starts to matter. If the saving reads smaller or larger than the press predicts (6.3), the 20 % loses its
mechanical meaning and is a convention.

### 6.5 The moved rule

Ralph's sentence: "shoulder down and biceps up beyond the prediction means the load moved."

**The moved line (decided, 13.1).** "Moved" should mean that what comes back elsewhere is as large as a saving worth
noting. That is the reference of 6.4 seen in points: a fifth of the shoulder muscle's own working level. It is
taken per person, so that no number over all twelve has to be made first and the line's own error sits inside the interval:

    w_i = x_i - 0.20 × S_i

| Symbol | Meaning | Unit |
|---|---|---|
| x_i | person i's change in the elbow muscle (biceps or triceps), help on minus help off (9.2) | points of that muscle's %MVC |
| S_i | person i's own deltoid level over the job with the help off (4.7) | points of the deltoid's %MVC |
| w_i | how far person i's rise is above (plus) or below (minus) a fifth of their own shoulder level | points |

The interval of 9.2 is made on w_i, for the biceps and for the triceps.

| Reading | When |
|---|---|
| moved | a fall of the deltoid is shown (6.3), and for the biceps or the triceps: the whole interval of the mean of x_i is above zero, and the mean of w_i is zero or more |
| a rise without a saving | no fall of the deltoid is shown, and for the biceps or the triceps the same two conditions hold. A rise is then shown in an elbow muscle and no fall is shown in the shoulder muscle |
| not moved | the whole interval of the mean of w_i is under zero, for the biceps and for the triceps |
| cannot tell | anything else. The largest rise the data do not exclude is given per elbow muscle: the upper end of the interval of the mean of x_i, in points, and as a share of the estimate of the deltoid's saving in points on the same people |

When no fall of the deltoid is shown, the moved reading has two values only: "a rise without a saving", or "no rise
without a saving" (everything else). "Moved", "not moved" and "cannot tell" are then not read, and the elbow
numbers are printed with their intervals.

Five things are said with it:
- "Moved" means: a rise is shown, and its best estimate is the line or more. It does not mean that a rise of the
  line's size is proven. When one elbow muscle's true rise is exactly the line, "moved" comes out in at most
  about half of all studies.
- **The same people in every condition.** Every condition of the moved rule, of the biceps reading (6.3) and of
  predictions 2 and 3 of the weight block (7.2) is made on the same people: those who have an S_i and an x_i for
  that muscle. "The mean" is always the estimate of 9.2. The muscle's number over all twelve is printed beside.
  The deltoid condition is the reading of 6.3 itself (in the weight block: prediction 1), made on everyone who
  enters the ratio; the same-people rule covers the conditions on x_i and w_i.
- "Moved" fires if either elbow muscle rises, so the chance of a false "moved" is up to twice that of one check
  (9.5). "Not moved" needs both.
- Only this line decides. The same readings at a fixed 1, 2 and 3 points are sensitivity analyses (9.8 f).
- The line needs the deltoid in points. A person whose deltoid maximum is not used (4.5: P07) or is doubted
  has no S_i and is left out of these readings, by the rule above. The rule works unchanged for
  fewer people and for prediction 3 of the weight block, where the person's deltoid level with the heavy tool and
  the help off, S_heavy,i, takes the place of S_i (7.2).

What the line is in points: at a working level of 10 %MVC it is 2 points, the size the one published convention
calls the edge of "small and probably insignificant" (Jonsson 1988). In the pilot's help-off round the deltoid
worked at about 5.5 %, which gives about 1.1 points; a fixed 2 points would there allow a rise twice the size of the
saving it is checked against. With twelve people, "cannot tell" is the likely moved reading unless the change's
spread between people is about 1 point or less (9.7).

**What the moved rule cannot see.**
- Grip, forearm, trapezius, back and the deeper shoulder muscles are not measured.
- One %MVC of biceps is not the same load as one %MVC of deltoid.
- A rise can hide behind a predicted fall. The triceps over the job carries a predicted fall, so stiffening there
  is hidden; for the biceps the fall low on the pipe hides a rise there (6.7 shows the places apart).
- The biceps and triceps electrodes can share signal (about 12 % in one study), which blurs a rise in one with a
  fall in the other.
- Whether the robot's motors add noise to the muscle recording was not checked (4.8). Noise that shows only with the help on is a limit, and it could only matter for the triceps.
- A maximum that is too high shrinks every rise in points. The direction of that error is not known (4.5).

### 6.6 The mechanism reading: low on the pipe against the top

A fall of the deltoid is also what "relax your hand", expectation, and relief from the force task would give. What
the press's lever predicts, and an even relaxing does not, is where the saving sits: a large share low on the pipe,
about nothing at the top.
The share matters, not the points: the deltoid works harder low on the pipe to begin with, so a fall of the same
percent everywhere is also larger in points there. A general relaxing gives the same percent everywhere; the lever
does not.

    LT_i = ln( R_low,i ) - ln( R_top,i )

| Symbol | Meaning |
|---|---|
| R_low,i | person i's deltoid ratio, help on over help off, below -15 deg on the up-and-down strip |
| R_top,i | the same above +5 deg |
| LT_i | "low minus top" on the log scale; below zero means the fall is a larger share low on the pipe |

Arm model (average body, each place weighted by the time a sine stroke spends there): 23 % less low on the pipe
against 0 % at the top when the hand gives up a third of the press (LT = -0.26); 69 % against 1 % when it gives up
all (LT = -1.16). So LT is predicted below zero. A fall of the same percent in both places gives LT = 0.

| Reading | When |
|---|---|
| as predicted | the whole interval of the mean of LT_i is under zero |
| not as predicted | the whole interval is above zero |
| cannot tell | the interval contains zero |

**What it rules out, and what it does not.** LT below zero rules out a relaxing that is the same percent
everywhere. It does not rule out a relief that grows with the load: keeping 15 N alone is hardest where the load is
highest, and that is low on the pipe. So "as predicted" supports the lever; it does not prove it. At an uptake near
a third and with people who differ a lot, "cannot tell" is a likely reading (9.7).

Both ratios are made from the size over the samples of each place (4.4), up strokes and down strokes weighing the
same (4.7). A ratio needs no maximum, so P07 enters whatever 4.5 decides. A person whose deltoid is at the resting
floor in one of the two places has no LT_i. The same contrast in points is printed beside and decides nothing.
This reading belongs to the planned core. It is the builder's addition (13.3).

### 6.7 The second layer: by place and by strip

**By place.** Predicted change with help on (Nm, average body; first number a third, second all; in brackets what
the muscle holds with the help off). Each place is weighted by the time a sine stroke spends there: 41 % of the
up-and-down strip low, 18 % in the middle, 41 % at the top:

| Place | Front deltoid | Biceps | Triceps |
|---|---|---|---|
| Sideways strip, -20 deg | falls: -1.8, -5.3 (7.8) | falls a little: -0.3, -0.8 (3.5) | idle |
| Up-and-down, low, below -15 deg | falls: -2.1, -6.3 (9.2) | falls: -0.7, -2.1 (4.9) | idle |
| Up-and-down, middle, -15 to +5 deg | falls less: -1.2, -3.6 (6.0) | rises: +0.4, +1.3 (1.3) | idle |
| Up-and-down, top, above +5 deg | about no change: 0.0, 0.0 (3.6) | rises: +0.1, +2.2 (0.0) | falls: -1.3, -1.9 (1.9) |

- Twelve cells: eight with a predicted direction, three "idle", one "about no change". The four without a direction
  are printed and not counted.
- Every cell is printed with its interval (9.2 on the cell's change in points), labelled "not corrected". Beside
  the table: in how many of the eight the estimate has the predicted sign. No word is attached to that count: six
  of the eight are falls, which a general relaxing gives as well. The mechanism rests on 6.6, not on this count.
- The borders move between people (6.1), so the biceps and triceps cells in the middle and at the top are the least
  sure. At an uptake near a third the predicted rises are small (+0.4 Nm at most in the table), so their absence
  proves nothing.
- A cell's number is the size over all samples in the place (4.4), which is larger than a mean of the envelope
  would be. The cells do not add up to the job's number.
- Muscle activity leads the force by some tens of milliseconds, about 2 to 3 deg at stroke speed, against cells of
  20 deg and more. It is not corrected.
- This layer is printed with the main result, not in an appendix: the biceps number over the job is a fall low and
  a rise high that cancel, and only this table shows the two.

**The two strips against each other.** On the sideways strip the surface direction is constant; on the up-and-down
strip it turns by 70 deg. Between -35 and -5 deg the press's mean moment at the shoulder equals the sideways strip's
to within 2 %. So the deltoid's ratio on the sideways strip is set against its ratio on the up-and-down strip
between -35 and -5 deg. Predicted: the same saving. Both ratios are made from the size over samples (4.4), stroke
directions weighing the same (4.7). Per person: ln(ratio sideways) - ln(ratio up-and-down, -35 to -5 deg); the
estimate and interval of 9.2 on that. It is supporting, with no reading. It is mixed with
the stroke direction, with 18 s against 36 s, and with the sideways strip always coming first in a round; and the
sideways strip is outside the model's plane. It is the study's one look at whether the saving survives where the
surface turns.

**The number named on 6 November.** Before the first participant, one number was named as the main one: the front
deltoid on the up-and-down strip between -35 and -5 deg, while sliding, as a difference in points. It was dropped
on 18 November, after the quick look of 13 November (section 12). It is printed over the twelve beside the three
numbers, as a ratio and in points with its interval, labelled as the dropped pick, with no reading. The earlier
record gives no number for "while sliding"; it is taken as a true speed along the surface of 2 cm/s or more. The
number is made as the place numbers are: the size over the samples in the window (4.4), stroke directions weighing
the same, with the 0.5 s rule of 4.7. A muscle sample is kept when the last sample of the robot's log at or before
it has that speed.

### 6.8 The saving against the press

**For the twelve.** "An uptake is shown" means that the whole 95 % interval of the twelve's uptake is above zero.
The two questions of 6.3 give every outcome exactly one sentence:

| Is the press prediction contradicted (6.3) | Is a fall shown | The thesis reads |
|---|---|---|
| not contradicted | yes | the saving does not contradict what the handed-over press predicts: the data do not tell it from a saving between [the band's low end] and [its high end] %. That is not support for the press as its cause |
| not contradicted | no | no fall is shown; the uptake that was measured predicts a saving between [the band's ends] %, which the data do not exclude |
| smaller than the press predicts | yes or no | the muscles followed the press less than predicted, or not at all. Posture, grip and stiffening cannot be told apart here |
| larger than the press predicts | yes | part of the saving is not the press's: expectation, or relief from the force task |
| larger than the press predicts | no | no fall is shown; the hand pressed harder with the help on (an uptake below zero), and the shoulder muscle rose less than that predicts |
| cannot tell | yes | a fall is shown and no uptake is shown: the data do not show that the saving comes from the press |
| cannot tell | no | no uptake and no fall are shown: the data do not show that the help was taken |

**Person by person.** For every person: the uptake against the deltoid's saving, with that person's band, made
from U_i as in 6.2 (both ends from U_i). Every person is a point. No line is fitted. One count is given with it:
how many of the twelve handed over a third of the press or more (U_i at or above 1/3), the same judgement as the
20 % reference. The three muscle numbers are also printed for those people alone: numbers beside the main ones,
with no reading. If a half has fewer than two such people, their numbers are listed per person without an interval.

A missed robot line does not change any reading of this section; 5.8 says what the thesis writes for each.

### 6.9 Before and after teaching

- **The first try.** Rounds 4 and 5, before anyone explains: help off, then help on, always in that order.
  Predicted: a person who keeps pressing 15 N gets no press help, and the screen looks the same between a 6 N pull
  and an 18 N press, so the uptake should be near zero and the muscles should not change. Reported per person: the
  uptake, the three muscles, and the answer to "Did anything change?" (on the session sheet; closed until the
  freeze; it is on paper, so the code does not report it and the thesis takes it from the sheets). It shows what the help does untaught, mixed with practice, because help on always comes second.
- **How much is practice.** Rounds 2, 3 and 4 are three help-off rounds in a row. Per muscle, the three levels of each
  person and their mean over the twelve are shown, with no fitted slope, as the size of practice that the
  first-try pair is mixed with. One difference is named: in rounds 2 and 3 the
  contact force stood on the screen as a number.
- **What teaching did.** From the robot's log alone: each person's uptake in the first-try help-on round, the two
  taught rounds and the four main help-on rounds, one line per person. Each is taken against the mean of the
  person's four main help-off rounds; the first-try round also against round 4, its own help-off partner. The taught rounds are not analysed for
  muscles: they are practice.

### 6.10 Stiffening and felt effort: description

- **Stiffening.** For every value that counts (4.7), the shared activation is the smaller of the biceps' and the
  triceps' activity at that moment, in %MVC. Per round: the mean shared activation, and the index

      index = 2 × (mean shared activation) / (mean biceps activity + mean triceps activity)

  (Falconer and Winter). Then per person and setting as in 4.7. Both are given per setting, with the difference
  help on minus help off and its interval by 9.2. No line is set and no conclusion named "stiffening" is drawn.
- **Felt effort.** The 0 to 10 answer after each main and weight round, and the plain mean of the six workload
  scales after each main group, in one table per setting, without a test. People were told which setting they were
  in, so these carry expectation. The question's "muscular load" is not answered by them.

### 6.11 What the thesis writes for C5

Every sentence carries five conditions: against the same device without help; with a tool that weighs nothing, as
on a balancer; with people told the setting and taught to let go; on a rendered pipe; with the referee on.

| Deltoid | Moved reading | The thesis writes |
|---|---|---|
| a fall is shown | not moved | "the shoulder muscle's activity was [x] % lower ([interval]), and no rise of the moved line's size was found in the biceps or the triceps" |
| a fall is shown | cannot tell | "the shoulder muscle's activity was [x] % lower ([interval]); whether part of the load moved cannot be told with twelve people: a rise of up to [y] points fits the data" |
| a fall is shown | moved | "the shoulder muscle's activity fell and the [muscle]'s rose by [y] points: by the rule fixed beforehand, the load moved" |
| cannot tell | no rise without a saving | "a lower activity of the shoulder muscle is not shown; the data fit from [a] % less to [b] % more" |
| a rise is shown | no rise without a saving | "the shoulder muscle's activity rose" |
| cannot tell | a rise without a saving | "with the help on, activity rose in the [muscle]; a fall in the shoulder muscle is not shown (the data fit from [a] % less to [b] % more)" |
| a rise is shown | a rise without a saving | "with the help on, activity rose in the [muscle] and in the shoulder muscle" |

The word "reduced" is used for the first two rows only. Each sentence is followed by: the size against the
reference (6.4, when a fall is shown), the biceps and triceps readings (6.3), whether the press prediction is contradicted (6.3, 6.8), the low-against-top reading (6.6), the
uptake of the twelve,
and how many of the twelve passed each robot line.

## 7. The weight block: a full supporting part

Decided by Ralph on 18 November: the weight block is analysed in full, and the light and the heavy tool serve as a
check on each other.

**What it is.** Four rounds with a tool weight of 24.5 N (2.5 kg) on the hand, in the main order, one round per
letter: two with the help off and two with it on. The weight hangs on the hand in both settings; the robot never
carries it. With the main rounds this gives a two-by-two for every muscle:

| | Help off | Help on |
|---|---|---|
| Light tool (main rounds) | 4 rounds | 4 rounds |
| 2.5 kg tool (weight block) | 2 rounds | 2 rounds |

The three numbers are made exactly as in section 4, from the weight block's own rounds: per person and setting the
mean of the two rounds. All numbers of the arm model below are over the whole job, weighted as in 6.1
(`arm_model_calls.py`, block 8).

### 7.1 A load of known size: does the muscle recording see it?

Light tool against heavy tool, both with the help off. The weight is the one load in the study whose size is known
exactly. What each muscle side must hold over the job (average body, Nm):

| | Deltoid | Biceps side | Triceps side |
|---|---|---|---|
| Light tool, help off | 6.8 | 2.6 | 0.5 |
| 2.5 kg tool, help off | 14.5 | 9.5 | 0.0 |
| Heavy over light, over the body sizes and the shoulder's place | 2.0 to 2.2 times | 3.4 to 3.9 times | falls to nothing |

**Prediction:** the deltoid and the biceps both work clearly harder with the heavy tool. In activity the rise will
be less than in proportion, because activity follows load as a line with an offset (6.1). The triceps does not rise.

**How it is made.** For the deltoid and for the biceps, per person:

    z_i = ln( A_off,heavy,i / A_off,light,i )

with A_off,heavy the person's mean activity in the two heavy help-off rounds and A_off,light the mean in the four
main help-off rounds. The estimate and its interval are made as in 9.2 on z_i, with the same two halves. The same
is printed in points.

| Reading | When |
|---|---|
| seen in [muscle] | that muscle's whole 95 % interval of the ratio heavy over light is above 1 |
| not seen in [muscle] | that muscle's interval contains 1 or lies under it |

"Seen", without a muscle, means: seen in the deltoid and in the biceps.

**Why it matters:** if a recording does not show a load this large, it cannot be trusted to show the help's much
smaller effect in that muscle, and the thesis says so beside that muscle's main number. If it does, each person
also gets an "activity per newton metre", which says whether the help's saving in the main rounds has the size its
mechanics predict. That second use is exploration (section 10).

**Its limit: time.** The weight block always comes after the main rounds, after a break and a warm-up round. So
tiredness and practice are mixed into this comparison. This is named and not measured: the drift check of 9.6 is
inside the main rounds and says nothing about the step to a later block. 9.6's number is printed beside the rise so that
the reader can set the two side by side; the reading is not changed by it.

### 7.2 The help with the heavy tool

The help removes the press, and the press is the same 15 N with either tool. The weight adds a load that no setting
removes. Over the job (average body):

| | Light tool | 2.5 kg tool |
|---|---|---|
| Deltoid's load, help off | 6.8 Nm | 14.5 Nm |
| Saving at the shoulder when the hand gives up a third of the press | 1.31 Nm | 1.31 Nm |
| The same as a share of the shoulder's load | 19 % | 9 % |
| The press's share of the shoulder's load (kappa) | 0.58 (0.44 to 0.67) | 0.27 (0.22 to 0.30) |
| Biceps side, help off, a third, all | 2.6, 2.4, 2.5 Nm | 9.5, 9.7, 9.9 Nm |

**Predictions, written first, and how each is read.**

| | Prediction | Reading |
|---|---|---|
| 1 | The deltoid falls with the heavy tool too | "a fall is shown": the whole interval of R is under 1. "a rise is shown": the whole interval is above 1. Otherwise "cannot tell", with the largest saving the data do not exclude. No 20 % line is used in this block |
| 2 | In points the saving is the same as with the light tool | below |
| 3 | The biceps and the triceps: about no change (arm model, average body: the biceps side +0.1 Nm at a third and +0.4 Nm at all, on 9.5 Nm) | the moved rule of 6.5, with S_heavy,i (the person's deltoid level with the heavy tool and the help off) in the place of S_i, and with "a fall of the deltoid is shown" read from prediction 1 of this block |

When prediction 1 does not read "a fall is shown", prediction 3 has no "as predicted": the moved rule then has
its two values only (6.5), and the two elbow changes are printed with their intervals beside 0.20 S_heavy,i.

**Prediction 2 in full.** Per person:

    y_i = (saving in points, heavy tool) - (saving in points, light tool)

with a saving in points = A_off - A_on of the deltoid. The interval of 9.2 is made on y_i. S_i is the person's
deltoid level in the main help-off rounds, so 0.20 S_i is the size of a saving worth noting (6.5).

| Reading | When |
|---|---|
| as predicted | the two savings are shown to differ by less than the line: the whole interval of the mean of (y_i - 0.20 S_i) is under zero and that of (y_i + 0.20 S_i) is above zero |
| not as predicted | a difference is shown and its best estimate is the line or more: the whole interval of the mean of y_i is above zero and the mean of (y_i - 0.20 S_i) is zero or more; or the whole interval is under zero and the mean of (y_i + 0.20 S_i) is zero or less |
| cannot tell | anything else: "the two savings differ by at most [the interval's end furthest from zero] points" |

If the reading is "as predicted" and the interval of the mean of y_i lies on one side of zero, the thesis adds: "a
difference of [x] points is shown; it is under the line".

With two rounds per setting, "cannot tell" is the expected reading. That is stated before the look. A wide interval
that holds zero is not called a confirmation.

**In percent** the saving is then smaller by the factor A_off,light / A_off,heavy, which 7.1 measures: one half if
the activity doubles, more than one half if it does not. This follows from prediction 2 and from 7.1; it is printed
and has no reading of its own.

**The uptake of both blocks is printed with predictions 1 and 2.** They assume it is the same. A person who hands
over less of the press with a heavy tool breaks "the same saving in points" for a reason that is not the mechanics.
In the weight block the surface is pressed by the hand and by the weight, and the robot fills what the two leave.
So the uptake is taken on the sum, along the true surface direction:

    U_heavy = 1 - ( mean of (P_h + W n_z), help on ) / ( mean of (P_h + W n_z), help off )

| Symbol | Meaning | Value |
|---|---|---|
| P_h | the hand's press along the true surface direction, with its sign (5.5; Annex A calls it a) | N, from the robot's log |
| W | the tool's weight | 24.5 N |
| n_z | the part of the surface direction that points down; W n_z is the weight's own push into the pipe | from the tool's place on the pipe |

The thesis may write "the saving is the press's own load and nothing more" only when prediction 2 reads "as
predicted".

### 7.3 The robot's side in the weight block

The force check (C4) and the stroke check (C2) are scored in the weight block's own rounds and printed apart from
the main rounds. Known before the study, and stated before the results:
- the 15 N holds only in a middle band of the pipe: above about 38 deg the weight alone presses harder (that is above the strips, which end at +30 deg, so it can
  act in the free job only), and low on
  the pipe a hand that carries the tool passes the level;
- the stroke help pushed 3.8 to 4.5 N with no hand during falls in the lab (the requirement asks zero);
- the stability analysis does not cover the tool weight.

### 7.4 How much weight this part carries

It is supporting evidence, for four reasons that are said with it:
- two rounds per setting, against four in the main rounds, so the intervals are wider;
- it always comes last;
- the controller's known misses above: a saving that is missing here cannot be pinned on the mechanics alone;
- a predicted saving near 9 % is small against what twelve people can resolve (9.7), so prediction 1 will most
  likely read "cannot tell". That is stated before the look.

What it can still give, and why it is kept in the main text: the known-load check of 7.1 is the study's only test of
whether the recordings see a load at all, and it does not depend on the help.

## 8. The free job: a side part

Decided by Ralph on 18 November: the free job is not one of the main things to analyse; it is a place to learn a
few small things.

**What it is.** Four rounds per person: the 2.5 kg tool with the help off and on, then the light tool with the help
off and on (the order of off and on alternates between people). A painted patch, no beat, any strokes. A round ends
when 90 % of the patch is clean or after 100 s. After each round the six workload scales were asked.

**What it is for.** It is the only part of the study where nobody tells the person how fast to move. So it can show
what the paced rounds cannot:

| Question | Read from | Serves |
|---|---|---|
| Do people still hand over the press when nobody paces them? | the uptake, per person | C3 |
| Does the help go into less effort, or into finishing sooner? | the time to clean, beside the effort to finish | C5 |
| Does the person still steer freely? | stroke speed, stroke direction, the part of the patch covered | C3 |

The third row's numbers are taken in the free part with the tool on the pipe: the mean speed along the surface;
the share of the motion that runs along the pipe (the rest runs around it); and the share of the patch's cells of
5 deg by 5 cm that the tool was in. They are description, printed with the robot's side of the free job.

**The effort to finish.** The rounds differ in length, so the mean activity is not the fair number. The fair number
is the activity added up over the job, per percent of the patch cleaned:

    E = ( sum of a(t) × time step, over the values that count ) / ( percent cleaned )

| Symbol | Meaning | Unit |
|---|---|---|
| a(t) | the muscle's activity in percent of maximum (4.4) | %MVC |
| E | the effort to finish | %MVC × s per percent cleaned |

In a free round a value of a(t) counts when the middle of its window lies in the free part (phase 7 of the robot's
log) and the tool is on the pipe, as in 4.7.

The percent cleaned is the patch's clean share: the column `patch_clean` of the round's screen log (`screen.csv`),
in its last row before the round's end. The robot's log does not hold it. The column's name comes from the session
program's code (`study/store.py`, `SCREEN_COLUMNS`), not from a study file: the screen logs are closed until the
freeze. The code is tested on the pilot's free rounds, without printing a length or a share; whether the column
runs from 0 to 1 or from 0 to 100 is checked there.

**A measure that one spike cannot move.** In the free job the electrodes moved on the skin for some people (P02 and
P07 most; health check). So beside E the plan gives the same number built on the middle value of a(t) times the
time on the pipe (the count of values that count times 10 ms, so that the twin equals E for a steady signal). A single spike moves a sum and does not move a middle value.

**Three catches, said with every free-job number.**
1. The 100 s limit cuts slow rounds off, so the time to clean has a ceiling. A round that ran out of time is shown
   as such, with the share it reached.
2. Paint comes off only between 12 and 18 N. The help holds that force by itself. So a lower effort to finish can
   come from the paint rule and not from the muscles: the uptake and the contact force are shown beside it.
3. Each person did each version once. One round cannot be told from the ordinary difference between two rounds of
   the same person.

**How it is reported.** Every person is shown, help off beside help on, for each tool. No test is run and no claim
is made. The thesis writes these four counts, each for the light tool and for the heavy tool, and nothing else:

| | "In the free job, [n] of 12 people ..." |
|---|---|
| 1 | "... had a lower effort to finish in the deltoid with the help on". It is made on E. A person is compared with themselves, so no maximum is needed: for a person whose maximum is not used (4.5), the comparison is made on the level in microvolt, floor removed, and that person counts. So P07 counts in both branches of 4.5 |
| 2 | "... finished sooner with the help on": the help-on round reached 90 % clean, and either in less time than the help-off round or while the help-off round ran out of time. If the help-on round ran out of time, it does not count. Rounds that ran out of time are shown as such. The time is the length of the free part (phase 7) in the robot's log; "reached 90 % clean" is `patch_clean` at 90 % of the patch or more (0.9 if the column runs from 0 to 1), in the last row before the round's end |
| 3 | "... handed over a third of the press or more" (the uptake as in 5.5; with the heavy tool as in 7.2) |
| 4 | "... gave a lower mean on the six workload scales with the help on" |

The six workload scales after each free round are given in one table per person, tool and setting. People knew the
setting, so the fourth count carries expectation (6.10).

**Closed until the freeze.** The length of a free round and the share cleaned are results. No script prints them
before the freeze.

## 9. Statistics and data rules

### 9.1 The unit is the person

Twelve people, each compared with themselves. The millions of readings are never treated as separate observations:
they are steps toward one number per person. No person is left out for an extreme value.

### 9.2 How a number is made over the twelve people

Six people ran the main rounds as off-on-on-off (the off-first half), six as on-off-off-on (the on-first half).
For one muscle:

    d_i = ln( A_on,i / A_off,i )
    D   = ( mean of d_i in the off-first half + mean of d_i in the on-first half ) / 2
    R   = exp(D)
    95 % interval of D:   D +/- t_95 × s × sqrt(1/n1 + 1/n2) / 2
    95 % interval of R:   exp of the two ends

| Symbol | Meaning |
|---|---|
| A_off,i, A_on,i | person i's mean activity with the help off and on (4.7) |
| ln, exp | the logarithm and its inverse. On the log scale "20 % less" and "25 % more" are the same step in opposite directions, so ratios can be averaged fairly |
| d_i | person i's log ratio; below zero is a saving |
| D, R | the study's estimate, as a log ratio and as a ratio; R = 0.80 means 20 % less |
| n1, n2 | the number of people of each half who enter |
| s | the spread of d_i between people, taken around each half's own mean and pooled over the two halves |
| t_95 | the factor that turns a spread into a 95 % interval for a small number of people. It leaves 2.5 % on each side, and it depends on the number of people minus two (n1 + n2 - 2, the degrees of freedom): 2.228 for twelve people, 2.262 for eleven, 2.447 for eight |

Worked for the cases in this plan:

| People | The interval's half-width |
|---|---|
| six and six (everyone) | 2.228 × s / sqrt(12) |
| six and five (one person out) | 2.262 × s × 0.303 |
| four and four (P05 to P12) | 2.447 × s / sqrt(8) |

The same is done for every other per-person number: the change in points x_i = A_on,i - A_off,i, the uptake U_i,
w_i of the moved rule, LT_i of the mechanism reading, z_i and y_i of the weight block.

**Why the two halves are averaged.** Later rounds differ from earlier ones (tiredness, practice). One half has the
help early and late (on-first), the other has it in the middle (off-first). Averaging the two halves' means removes
an effect of the place in the session, whatever its shape, as long as it is the same in both halves and adds on the
scale in use (the log scale for the ratio, points for the difference).

**What averaging does not remove**, each named with its direction:
- An after-effect of the block before. If a help-on block leaves an after-effect of size q_on on the next group
  and a help-off block one of size q_off, D is off by (q_off - q_on) / 4. A relaxed arm carried over from help on, or
  tiredness carried over from help off, both pull R toward 1: against a saving.
- The first round after a switch of setting. Help off has 18 such rounds and help on 12, because the taught rounds
  come before the first group. An effect of size q on such a round leaves D off by q / 8, toward a saving if those rounds
  cost more effort. Sensitivity analysis c looks at it.
- A help effect that grows or shrinks over the session. D is then its average.
- The order was set by arrival, not drawn by lot. That the place effect is the same in both halves is what a draw
  would have protected; here it is assumed.

### 9.3 Two scales

- **Ratio** for the size of the deltoid's saving. The maximum cancels out of a ratio, so an error in the maximum
  does not touch it. A resting floor that is left in pulls a ratio toward 1, which works against claiming a saving.
- **Points of %MVC** for the biceps, the triceps and the moved rule. A ratio is useless on a muscle that is nearly
  idle, and a floor shrinks a ratio twice as much as a difference, which would help a "not moved" reading.
- Both are printed for every muscle. A muscle's ratio is printed only when every person's A_off and A_on are above
  zero after the floor is removed; otherwise "not defined". This can happen for the triceps.

### 9.4 Intervals carry the readings

Every number comes with a two-sided 95 % interval, and every reading in sections 6 and 7 is defined on that interval.
A p-value is printed for the three planned numbers because readers expect one. It says how often data at least
this far from "no change", in either direction, would turn up if the help truly changed nothing. It is made from D
against zero on the log scale for the deltoid and from the mean of x_i against zero in points for the other two,
with the same t factor as the interval. No reading rests on it.

### 9.5 Many comparisons

The planned core is three muscle numbers, the moved reading and the low-against-top reading.
- The three muscle readings each have their own prediction and their own direction, and no claim of the form "at
  least one of the three" is made. So no correction is applied to them.
- The moved reading is different: "moved" fires if the biceps or the triceps rises. That is an "at least one of
  two", so when in truth nothing changes, the chance of a false "moved" can reach twice that of one check (5 % in
  place of 2.5 %). "Not moved" needs both muscles and needs no correction. This is said with the reading (6.5).
- "Not corrected" means: several comparisons stand side by side and their intervals are not widened for that, so
  one of them can look clear by chance. It is the label of everything outside the planned core. The cells by
  place, the first try and the exploration are read as a pattern, never cell by cell. The weight block has its own
  readings (7.1, 7.2), not corrected. The free job is counts only (section 8).

### 9.6 A check that should show nothing

Each person has two groups with the help off. In the off-first half they are the first and the last group (three
steps apart, each after a help-on block or the taught rounds). In the on-first half they are the two middle groups
(one step apart). These measure different things, so they are not pooled.

- Reported per half and per muscle: the later group over the earlier one, as a ratio and in points, each with a
  plain interval over the six people of that half: mean +/- 2.571 × spread / sqrt(6), for the ratio on the log
  scale as in 9.2.
- No pass and no fail. With six people per half, "the interval contains 1" shows little.
- What it is for: a straight drift cancels inside each person in the main number; this check shows how large the
  drift is. The literature has no such figure for these muscles at low levels.
- Its spread is one group against one group. The main number compares two groups with two, so its round-to-round
  error is about 0.7 times that.

### 9.7 What twelve people can resolve

Worked out before any data. The spread between people is a guess (0.15 to 0.3 of the level, from the methods check;
no source gives it for these muscles at these levels).

**The deltoid's ratio:**

| Spread between people (log ratio) | The 95 % interval is about | Smallest saving found 4 times in 5 |
|---|---|---|
| 0.15 | times or divided by 1.10 | 13 % |
| 0.20 | times or divided by 1.14 | 16 % |
| 0.30 | times or divided by 1.21 | 24 % |

In points the half-width of the interval is 0.64 times the spread: 0.6, 1.3 and 1.9 points at a spread of 1, 2 and
3. A true saving of exactly 20 % reads "at or above the reference" in about half of all studies of this size; that
is how a reference line behaves, and the thesis says so.

**The main reading at the size the plan itself predicts.** 6.2 predicts a saving of 10 to 22 % when people hand
over a third of the press. The chance that "a fall is shown" (made-up numbers,
`checks/check_critique_2026-11-19.py`):

| Spread between people (log ratio) | True saving 10 % | 15 % | 19 % | 22 % | 30 % |
|---|---|---|---|---|---|
| 0.15 | 0.60 | 0.92 | 0.99 | 1.00 | 1.00 |
| 0.20 | 0.38 | 0.72 | 0.91 | 0.97 | 1.00 |
| 0.30 | 0.20 | 0.39 | 0.59 | 0.73 | 0.96 |

Said now, so that it cannot be dressed up later: if people hand over about a third of the press and the true
share of the press is at the low end of the model, "cannot tell" is more likely than "a fall is shown", unless
people differ little (a spread of 0.15). A "cannot
tell" is then what a study of twelve gives for a real saving of that size, not a sign that the help failed; and
"a fall is shown" says that a fall exists, not how large it is.

**The low-against-top reading** (6.6). Chance of "as predicted":

| Spread of LT_i between people | LT = -0.26 (an uptake of a third) | LT = -0.15 |
|---|---|---|
| 0.2 | 0.98 | 0.65 |
| 0.3 | 0.77 | 0.35 |
| 0.4 | 0.53 | 0.22 |
| 0.6 | 0.27 | 0.12 |

LT_i is the difference of two log ratios, each made on a part of the strip, so its spread will be larger than the
whole job's. At an uptake near a third, "cannot tell" is a likely reading here too.

**"Not contradicted"** (6.3), when in truth the saving is the same for everyone and has nothing to do with the
uptake (uptake: mean 0.40, spread 0.25 between people; spread of the log ratio 0.20):

| True saving | "not contradicted" | "smaller than the press predicts" | "larger than the press predicts" |
|---|---|---|---|
| a rise of 10 % | 0.24 | 0.76 | 0.00 |
| 0 % | 0.75 | 0.25 | 0.00 |
| 5 % | 0.92 | 0.08 | 0.00 |
| 10 % | 0.98 | 0.01 | 0.00 |
| 20 % | 1.00 | 0.00 | 0.00 |
| 30 % | 0.99 | 0.00 | 0.01 |
| 40 % | 0.78 | 0.00 | 0.22 |
| 50 % | 0.18 | 0.00 | 0.82 |

So between a saving of 0 and 30 % this reading says "not contradicted" whatever the cause. It is kept because it
can still catch a rise and a saving far too large for the press, and it is never written as support.

**The moved reading**, when in truth nothing changes in either elbow muscle (made-up numbers,
`checks/sim_moved_reading.py`; the deltoid's level differs between people by half its size). "Not moved" needs
the line to be ruled out for both elbow muscles; the first column of each pair is one muscle alone, the second is
both muscles with the same spread:

| Spread of an elbow muscle's change between people | Deltoid at 5.5 %MVC (line about 1.1 points): one muscle | both: "not moved" | Deltoid at 10 %MVC (line about 2 points): one muscle | both: "not moved" |
|---|---|---|---|---|
| 0.5 point | 1.00 | 1.00 | 1.00 | 1.00 |
| 1.0 point | 0.86 | 0.75 | 1.00 | 1.00 |
| 1.5 points | 0.58 | 0.34 | 0.94 | 0.89 |
| 2.0 points | 0.38 | 0.15 | 0.80 | 0.65 |

The triceps is nearly idle, so its spread is likely to be the smaller one; the true chance then lies between the
two columns. The biceps reading "as predicted" (6.3, both ways) comes out in 1.00, 0.73, 0.25 and 0.06 of cases
at the four spreads and a level of 5.5 %MVC. So at the pilot's working level "cannot tell" is a likely reading for
the biceps and for "moved" unless the spread is about 1 point or less. When the true rise is exactly the line, the
line is wrongly ruled out in at most 2 % of cases, and a rise "at the line or more" is found in at most about half.

The number of people is fixed at twelve.

### 9.8 Sensitivity analyses, written now

**The main analysis decides every reading.** The reading of every planned number is the one of the main analysis
(sections 4 and 6 and 9.2, everyone who enters). No sensitivity analysis and no number printed beside changes a
reading. A sensitivity analysis **contradicts** the main one when its estimate lies outside the main 95 % interval,
or when its own reading by the same rule is the opposite one (a fall against a rise; moved against not moved; "it rose" against "it fell"; "as predicted" against "not as predicted"; "seen" against an interval that lies wholly under 1; "smaller than the press predicts" against "larger than the press predicts"). A
change to or from "cannot tell" is reported as that and is not a contradiction. A contradiction is reported in the
same place as the main number.

| | Analysis | What it guards against |
|---|---|---|
| a | P05 to P12 alone | P01 to P04 were looked at in a quick look that was discarded. Its interval is about a third wider, so "cannot tell" with the same estimate is expected |
| b | Without P04, the left-handed participant | a different arm and seat line |
| c | Only the second round of each group | the first round after a switch of setting (18 help-off against 12 help-on) |
| d | Resting floor not removed | the floor rule (4.4) |
| e | The maximum from the muscle's own test only (for the deltoid: tests A and C); the mean of the usable attempts of the test with the highest attempt (three, or fewer if one has a lead fault). A muscle with no usable attempt left in its own test keeps its main maximum | the rule for the maximum (4.5); the ratio is not touched |
| f | The reference at 10 and 30 %; the moved line at a fixed 1, 2 and 3 points, on the same people as the main moved reading (a person without S_i stays out) | the two judgement numbers |
| g | The static level (the level passed 90 % of the time) on the sideways strip | the mean as the measure; the press is a steady load there |
| h | A model on single rounds (below) | drift and the first round after a switch, in one model |
| i | P07 as everyone, if P07's deltoid was left out of the numbers in points (4.5) | the rule for a doubted maximum |
| j | Every 5 deg bin of the pipe on the up-and-down strip, every 5 cm bin along the pipe on the sideways strip, and each stroke direction given the same weight in both settings: per person and setting the plain mean, over the cells, of each cell's mean of the values a(t) that count (4.7), with all rounds of the setting taken together, so that only the weights differ from the main number. A cell is one bin in one stroke direction; bin edges lie at whole multiples of 5 deg and of 5 cm. A cell with under 0.5 s of values for that person in either setting is left out of both | the two settings spending their time in different places. This one guards the main number most: up strokes and down strokes load the deltoid very differently (6.1), and the prediction holds only if both get the same weight |
| k | The help-off moments limited to a contact force within 1.2 N of 15 N | a different contact force with the help off (5.7) |
| l | All time in the two strips, on the pipe or not | whether the tool is on the pipe is itself changed by the help: the robot holds the contact, a person alone can lose it at the stroke ends, so the two settings may be compared on different moments |
| m | The three numbers, each as a ratio and in points, without the bell curve (below) | an interval made with the t factor leans on changes that spread like a bell curve; a muscle near idle cannot go below zero, so its changes are lopsided |

**Model h, in full.** On the log of each main round's mean activity, per muscle. Fixed terms: the setting; the
group (1 to 4, each with its own level); the round within the group (first or second); first round after a switch (yes or no).
Per person: an own level and an own help effect, each taken as spread around the twelve's mean like a bell curve,
and fitted as independent of each other. The fit is the standard one for such models (restricted maximum
likelihood). The help effect's interval uses the same t factor as the main analysis (2.228). With twelve people
the spread of the help effect can fit as zero; that is accepted and reported.

**Analysis m, in full.** Per person the number is d_i (or x_i) as in 9.2. The estimate is the middle value of
the 36 averages (d_i + d_j) / 2, with person i from the off-first half and person j from the on-first half. Its
interval runs from the 6th smallest to the 6th largest of those 36 averages. With six and six that is the exact
interval of the rank-sum test and covers 95.9 %. The place in the session drops out as in 9.2. With fewer than six
people in a half, the code takes the rank whose exact coverage is the smallest that is still 95 % or more, and
states it (four and four: from the 1st to the 16th of the 16 averages, 97.1 %).

**With the contact force (beside the main numbers, not a sensitivity analysis).** The readings are made on the
numbers as defined, whatever the contact force was. Printed with them: the mean contact force per setting (the contact force with the damper term, as in C4) with its
difference and interval, and the share of the deltoid's saving that the arm model puts on that difference:
kappa × difference / 15 N, which is 3.9 % per newton at kappa = 0.58.

The rule "last complete run" needs no sensitivity analysis: the only round with a muscle number that was run twice is P10's
round 5, and its first run has no sync signal.

### 9.9 Missing rounds and people

- A person enters a muscle's number with at least one complete round (4.1) in each of the four groups. The health
  check found all eight main rounds of all twelve people whole, so this rule is not expected to act.
- With a main round missing, model h is reported beside the plain mean.
- Every round counts under the setting the order table gave it (4.1). No help was withdrawn and no analysed round
  was stopped, so "as assigned" and "as run" are the same data.
- An electrode that was replaced during a session: each part uses its own maximum, and that muscle enters only with
  rounds of both settings on each side of the change. For a lead that came off and went back, 4.5 holds. This rule
  is not coded: no electrode replaced between rounds is on record (Ralph, 19 November: none in any session). P07's lead 1 got a new
  electrode before round 1; that is handled by 4.5. If one turns up in the
  conduct table, it is handled by this rule and written into the deviations list.

### 9.10 The code

Written and tested on made-up signals and on the pilot and rehearsal rounds only. It reads the kind of each round
from the file's header, checks the data seal before and after, writes only into its own output folder, and is
frozen with the plan (section 14).

## 10. Exploration: open on purpose

Ralph's worry of 18 November: "if we just box ourselves in, it might actually ruin all the great work we did." The
plan fixes only what is read as a planned result. Everything else may be looked at after the freeze.

| Drawer | What is in it | How the thesis reports it |
|---|---|---|
| Planned | the dose and the four robot claims with their lines (section 5); the three muscle numbers, with the check whether the press prediction is contradicted; the moved rule and the low-against-top reading (section 6) | as a test: it was written down first, so it could have failed |
| Supporting | the cells by place and the two strips (6.7); the uptake person by person (6.8); the first try and what teaching did (6.9); the weight block, with its own readings (section 7); stability and the job done (5.6, 5.7); the check that should show nothing (9.6); felt effort and stiffening (6.10); the free job, as counts (section 8) | as estimates with intervals or as counts, "not corrected", read as a pattern |
| Explored | anything found after the look | as a finding from exploring, said in those words |

Things that are open to explore, among others:
- single strokes: how the muscles follow the place, the direction and the speed;
- up strokes against down strokes: by the arm model the stroke help should shrink their difference in the deltoid
  by a sixth (`checks/check_critique_2026-11-19.py`, block 1). That contrast is mixed with the difference between a muscle that shortens and one that
  lengthens, so it is named here and not planned;
- how the hand's press changes within a round and from round to round, and whether people learn to let go;
- each person's "activity per newton metre" from the weight block, and whether it predicts that person's saving;
- which people take the help and which do not, and what they do differently;
- the turning points of the strokes, where the robot's guess is held;
- the answers and the workload scales against the muscle numbers.

Rules for exploring:
1. It starts after the freeze and after the planned numbers are made.
2. It may not change a planned definition, leave out data, or move a result from this drawer into the first.
3. Agents that read traces with their own eyes are used here and for quality checks.
4. A finding from exploring that contradicts a planned result is reported in the same place as that result.

## 11. What each result would mean

### 11.1 For the thesis

Every sentence below carries the same five conditions, which are part of the result and not a footnote: against the
same device without help; with a tool that weighs nothing, as on a balancer; with people who were told the setting
and taught to let go; on a rendered pipe (a surface the robot makes, not a real one); with the referee on. The exact wording for C5 is fixed in 6.11, and for the size
against the press in 6.8.

The words in the left column are the readings of 6.3 to 6.8, used exactly as defined there. This table is not
complete; 6.8 and 6.11 are.

| What is found | What the thesis may say |
|---|---|
| A fall of the deltoid is shown, the press prediction is not contradicted, the moved reading is "not moved", the low-against-top reading is "as predicted" | Under those conditions the shoulder muscle's activity was lower with the help on, by a larger share where the press's lever is long, without a rise of the moved line's size in the two elbow muscles measured. Given with the count of people for whom each robot line held |
| The same, and the whole interval of the saving is under 20 % (6.4, last row) | The same, with a saving smaller than a hand that gives up a third of the press would give |
| A fall is shown, the moved reading is "cannot tell" | The shoulder muscle's activity fell; whether part of the load moved cannot be told with twelve people |
| A fall is shown, the moved reading is "moved" | By the plan's rule, the load moved |
| "A rise without a saving" (6.5) | The sentence of 6.11 for it: a rise is shown in [muscle], and no fall is shown in the shoulder muscle |
| The saving is "smaller than the press predicts" (6.3) | The muscles did not follow the press. This study cannot tell posture, grip and stiffening apart |
| A fall is shown and the saving is "larger than the press predicts" | Part of the saving is not the press's: read as expectation or relief from the force task |
| The press reading is "cannot tell" and no fall is shown | The data do not show that the help was taken |
| A robot line is missed by some of the twelve | The line, the count, the worst person, and the sentence of 5.8 for that line. No muscle reading changes |

When a prediction that only the arm model makes fails, the model is in question, and with it the meaning of the
20 % reference:

| What is found | What the thesis says |
|---|---|
| A fall of the deltoid is shown, and the low-against-top reading is "not as predicted" (6.6) | The saving is not explained by the press's lever. The 20 % reference then has no mechanical meaning and is a convention |
| The same with the low-against-top reading "cannot tell" | Where the saving sits on the pipe cannot be told; the mechanism is not shown |
| The biceps reads "not as predicted: it fell" (6.3) | Added to the main sentence: "the biceps fell by [x] points, more than the line; a general relaxing fits that as well as the lever" |
| Heavy tool: prediction 2 reads "not as predicted" (7.2) | The saving is not the press's own load alone |
| Heavy tool: prediction 2 reads "as predicted" | The saving is the press's own load and nothing more |
| The known load is "not seen" in a muscle (7.1) | That muscle's recording cannot be trusted to show the help's smaller effect; said beside its main number |

### 11.2 For a worker, in theory

The study is a first step on a rendered surface with untrained people for a few minutes. What follows is reasoning
from mechanics and from the literature, not something the study shows.

**How large is the load at stake?** In the pilot's help-off round (one person, the researcher) the deltoid and the
biceps worked at about 5 to 6 % of their maximum and the triceps at about 1 %. Jonsson's limits for work of an hour
or more ask that the middle level stays under 10 % of maximum (and never above 14 %). So this job, at 15 N with a
tool that weighs nothing, sits under that limit already, and a 20 % saving is about one point of maximum.

**The stroke help.** By the arm model it does about nothing for these three muscles over a pair of strokes, because
the push along the surface turns round with every stroke (5.4). What it lightens is the push itself (C2). Whether
that matters to a worker, for the forearm, the grip or a one-way stroke, was not measured.

**What scales it.** The press's moment at a joint is the press times its lever (6.1), so it grows in step with the
press: that is physics. Which presses real jobs need is outside this study. The project chose 15 N for a bristle
tool from the one direct measurement found; other tools press harder. No other force was tested.

**What a saving buys.** No source gives a size at which a saving starts to matter; every model is smooth. For a
20 % lower activity the two endurance models on file disagree: one gives about 1.5 times the holding time at the
shoulder, the other about 1.05 to 1.1 times. Both were fitted to steady holds above 15 % of maximum, so both are stretched
here. The evidence on disorders is for whole working days and for other muscles (trapezius, forearm).

**What stands between this study and a workplace.**

| Step | Why it is needed | State |
|---|---|---|
| A real surface | here the surface's force is known exactly because the pipe is rendered; a real device must sense or estimate it | not tested |
| No referee | here a referee that knows the true pipe cuts the help when the guess is far off | not tested |
| A stiff contact | steel is far stiffer than the rendered 15000 N/m; the guess gets better, the contact harder to keep stable | not tested |
| The tool's weight | with a hand-held 2.5 kg tool the mechanics predict the same saving in newton metres on twice the load: 9 % in place of 19 %. A device for real work would carry the tool as well | the weight block is the first look |
| The hand-over | the help only works if the person lets the robot press | the uptake of twelve novices, taught one sentence |
| Other muscles | grip, forearm, trapezius, back and the deeper shoulder muscles were not measured | open |
| Time | a working shift, trained workers, weeks of use | open |

So the fair sentence for the Discussion is: the study shows whether the principle works on one device for a few
minutes; if muscle activity follows the joint's load, the saving would grow with the press; and each step in the
table above has to be taken before a worker benefits.

### 11.3 Eleven questions an examiner will ask, and where the answer is

| | Question | Where |
|---|---|---|
| 1 | Which result lets you write "reduced"? | 6.11: the deltoid reading with the moved reading; the table says which words go with which outcome |
| 2 | How do you tell the controller's effect from instruction, expectation and relief from the force task? | Not fully. Three results bear on the press's lever: low against top (6.6: it rules out an even relaxing, not a relief that grows with the load), the saving against the uptake (6.3, 6.8: it can only contradict), the heavy tool (7.2: most likely "cannot tell"). The first try (6.9) and the job done per setting (5.7) bound the rest |
| 3 | What in the muscle result depends on the surface being estimated? | Nothing (1.4). C1 carries that clause, per strip (5.2), with the two strips compared in 6.7 |
| 4 | The guess's slow line was missed three times in the lab. What if it is missed again? | 5.2: expected. C1 has two questions. The first then reads "off at stops"; the second says whether that error reached the hand. Both counts are given, and "C1 held" needs both |
| 5 | Can the triceps reading fail? | Only on a doubling. It is description, and said so (6.3) |
| 6 | What did twelve grips do to stability? | 5.6 |
| 7 | How do you know a lower deltoid signal is less shoulder load? | Not for sure: other muscles share the lift and grip was not measured (6.1, 6.5) |
| 8 | A referee that knows the surface was always on. What is left of "unknown"? | Every cut is counted against the guess (5.1, 5.2); every claim says "with the referee" |
| 9 | Your predictions come from an assumed body. How wrong can they be? | 6.1: directions firm, sizes loose; the ranges with the shoulder 5 cm off |
| 10 | The job is under the published limits already. What is 20 % worth? | 11.2: about one point here; no source says what matters |
| 11 | What did the stroke help do for the muscles? | By the arm model about nothing in the three numbers: the push turns round with every stroke and cancels (5.4). It is tested at the hand only (C2). Up strokes against down strokes is named as exploration (section 10) |

## 12. What was seen before the freeze

The plan is honest only if it says what anyone had seen when it was fixed. A choice that such a look could steer has
to rest on a record older than the look, or on the physics.

| Who | What was seen | What it could steer |
|---|---|---|
| Ralph, and the chat "Statistical analysis plan" | a quick look on 13 November: the shoulder muscle with the help off and on, P01 to P04. Discarded on 14 November | the choice of the main result |
| Ralph | the hand's and the robot's press, live on the laptop, in every session | his expectation of the uptake |
| Ralph | in the room while every 0 to 10 answer and every workload mark was entered on the TV, with the setting announced; he wrote down every answer to "Did anything change?"; the warnings and the paint were on the same TV. After each round the laptop's lamps showed him "OK" or red with a reason, and no number of that round's muscle size or help share (the session program's code, `study/laptop.py` and `study/lamps.py`; his memory agrees) | his expectation of felt effort, of the first try and of the free job |
| Anyone who read `study/settings.py` | one muscle result of the pilot (one person, not one of the twelve) | the same |
| Ralph and the chat that built the session program, 12 November | the pilot's own help off against on, when two rounds per group replaced three | the number of rounds the main result rests on |
| The chat that made the health check (18 November) and its four agents | the maxima and resting levels of all twelve; 3 s of muscle traces around flagged moments (P07's main rounds 14 and 15 among them); the length of the pilot's two free rounds and of seven free rounds of P09, P10 and P11; a count that hinted at how active P01's muscles were, against P01's order of off and on | free-job choices; anything about P01 and P07 |
| The quality check of 15 November (`QC_P01_P04_2026-11-15.md`, asked for by Ralph; read by this chat and by reviewers) | resting levels and maxima of P01 to P04; nothing by setting | the rule for the maximum (4.5), which was fixed before the study |
| The checkers of 18 November (two arm-model checks, one methods check, one check of sources) and the third reviewer of 19 November | by their own notes: no recording and no result file | nothing known |
| The three freeze reviewers of 19 November (section 14, step 3) | by their own notes: no recording, no result file, no run on the pilot or a rehearsal; one of them read the first 14 lines of the quality check of 15 November; one saw, in the source of the code's pilot tests, numbers of the pilot's one help-off round (listed above); one made the code list the folder names under `emg/recordings` by a slip, with no name printed or seen | nothing known |
| Three reviewers on 15 November | "incidental glimpses, none used" is all the record says; of what is not on record | nothing known |
| The two reviewers of this plan, 19 November | one of them: the pilot's help-off round (`walkthrough/figs/FACTS.md`), the health check's maxima and resting levels, and one cut-off comment line in `study/settings.py` about the pilot's level within a group. The other opened no recording and no result file | the reviews' advice on the floor and the places |
| The chat that writes the analysis code, 19 November | the plan and its annexes; folder names and file headers of the pilot and the rehearsals; the key names of the pilot's session record (values hidden); the column line of one pilot robot log; the names of the recording folders; the first 70 characters of each line of the builder's own memory updates of 15 to 18 November; it ran the arm model; no folder of P01 to P12 and no number that compares help off with help on. Three slips while testing, none on P01 to P12 and none a muscle number or a share cleaned: (1) a failing test printed four numbers of the guess's error of one rehearsal round (one setting); (2) a list printed while debugging showed the row counts of the muscle recordings of the free rounds of REH2 to REH4 (all help on), a rough picture of their length; (3) a second such list showed the count of sync steps of the pilot's two free rounds, one help off and one help on, a rough picture of their length side by side, and that chat told Ralph by how much the two differ, not which is longer. Closed off since: the pilot tests print no values when they fail, and a blind run hides every cell that shows a free round's length | nothing known. Its critical read (`analysis_20261119_code/PLAN_CRITIQUE_2026-11-19.md`) led to draft 4 |
| The chat that makes the one run (started 19 November) | nothing before the commit; between its two commands it reads the quality report and the conduct table, which split nothing by setting | nothing: the plan and the code are fixed by then |
| This chat, which builds the plan | the resting levels and maxima of all twelve as printed in the health check; file names and column names of P01; one help-off round of the pilot and the pilot's maxima (`FACTS.md`); on 19 November the conduct fields of the twelve session records (help switched off or not; per run: round, kind, setting, attempt, repeat, stop, loss, fault) | see below |

What the pilot's help-off round steered in this plan, said plainly: the working level used to explain the moved
line (6.5); the split into up strokes and down strokes; the choice to take the size over samples for the places
(4.4); the weight given to the resting floor for the triceps; the triceps read as description (6.3); the
turning-point rule (4.6); and the levels used in 9.7 and 11.2. None of these compares help off with help on.

**On disk and not opened.** The outputs of the blind test runs on the pilot and the rehearsals
(`analysis_20261119_out/`) show, through which of three tables exist, three yes-or-no facts about the pilot (handed
over a third of the press or not; met the chain's lines or not; a help-on round under the dose line or not). Their
cache holds per-round numbers of one setting, not hidden. The chat that wrote the code saw the list of files.
Nobody opened the cache, and it is not opened before the freeze.

What follows from the list:
- The main result changed on 18 November (from one named number to three muscles), after the quick look. The
  reasons are four records older than any data: the research question's own words, the review's Phase 4, the
  journal's rule of March and its rule of September. They are listed in `CALL1_REWORK_2026-11-18.md`.
- The predictions come from an arm model built by a chat that had seen no help-off against help-on number, and were
  checked by a second, independent model.
- The robot's lines were written before the study, for lab tests. How they are applied to the study's rounds was
  fixed in this plan, after the sessions and before any look (section 5).
- The three main numbers are printed for P05 to P12 alone beside all twelve (9.8 a).
- This chat has computed no number that compares help off with help on, for any person or for the pilot.

## 13. Decisions

### 13.1 Decided by Ralph

| Date | Decision |
|---|---|
| 14 November | The quick looks are discarded. All twelve people count |
| 15 November | No picked numbers: every value needs a reason. The plan covers the whole analysis, not only the statistics. The weight block belongs in the main text |
| 18 November | No single named number: three muscles together, predictions first, a rule for moved load. The pick of 6 November is no longer a reason for anything |
| 18 November | The three numbers cover the whole job |
| 18 November | The weight block and the free job are analysed. The weight block is a full part; the free job is a side part |
| 18 November | A small fixed core; the rest stays open to explore |
| 19 November | The 20 % mark is a reference for the size of the deltoid's saving, not a pass line (6.4) |
| 19 November | The moved line is a fifth of the person's own shoulder level, taken per person (6.5) |
| 19 November | C1 is judged by the stray push; the two lines of the lab check are scored and reported beside it. Replaced the same day by the next row |
| 19 November | Fact: after the set-up fell in P07's maximum-effort test, lead 1 got a new wire, and Ralph thinks also a new electrode on about the same spot, without being sure. "New" and "not known" are treated the same: P07's deltoid counts in the ratio only (4.5) |
| 19 November | Fact: the bench check for motor noise is not run, because the lab is no longer available. The data are taken as they are, and it is named once as a limit of the triceps numbers (4.8) |
| 19 November | Fact: no electrode was replaced between rounds in any session |
| 19 November | Fact: the laptop did not show Ralph a round's muscle size or help share. He thinks not, and the session program's code agrees: each lamp reads "OK" or red with a reason |
| 19 November, later | C1 has two questions and no single judge: is the guess accurate (the check of 5 November, in degrees), and did its error reach the hand (the stray push). "C1 held" needs both (5.2) |

The first three decisions of 19 November were given as "yes to all three", on the condition that each had stood up
to critical assessment. The third did not stand: the code chat's critique showed that the stray push alone is
partly a count of behaviour, the builder then recommended two questions, and Ralph decided so. How each was tested,
and what stays weak:

| Decision | How it was tested | What changed under test | What stays weak |
|---|---|---|---|
| 20 % as a reference | two independent reviewers attacked its reasons (18 November); two reviews and one re-check of the plan (19 November) | two of the builder's reasons fell and were withdrawn; the first plan still used it as a hidden pass line, which was removed | the number itself is a judgement; no source says where a saving starts to matter. Nothing passes or fails on it; 10 and 30 % are printed beside (9.8 f) |
| The moved line, per person | the same reviews; a simulation on made-up numbers (`checks/sim_moved_reading.py`) | the first form, one number over all twelve worked out from the data, gave a false "not moved" too often and was replaced; who enters the rule was pinned down | one point of biceps maximum is not the same load as one point of deltoid maximum; the triceps is nearly idle; with twelve people "cannot tell" is likely (9.7); grip and other muscles are unseen |
| The stray push judges C1 (replaced, see above) | both plan reviews said either choice can be defended and that it had to be made before the look; neither attacked the choice itself. It has been tested least of the three | Annex A's first proposal (all three lines judge) was changed | it was chosen knowing that the slow line missed three times out of three in the lab, and the 95 % of the stray-push line is borrowed. The answer: the requirement was a force from the start (1.2 N), all three lines are still scored and printed, and no muscle reading depends on the choice. Added on 19 November after the code chat's critique: the judge moves with the person (at 5 N of robot press a guess 14 deg off still passes), so the count of passes is partly a count of behaviour; the guess's plain error is printed beside it (5.2) |

### 13.2 Waiting for Ralph's word

No fact and no choice. The four facts that waited here are answered and stand in 13.1: P07's electrode (4.5), the
bench check (4.8), the lamps (12), and no electrode replaced between rounds (9.9). What is left is Ralph's OK for
the commit (section 14, step 4) and, apart from that, his go for the one run.

### 13.3 Proposed by the builder; these stand unless Ralph overrules one

| Where | Choice | Reason |
|---|---|---|
| 4.1 | Every round counts under the setting it was assigned; the list of technical failures is closed | the cautious side; neither a withdrawn help nor a failure occurred in an analysed round |
| 4.3 | Disturbed samples: 50 mV, filled, filtered, masked with a guard time | filling alone leaves a spike; it is a change from the tools as built |
| 4.4 | The resting floor is removed; its recipe | left in, it helps a "not moved" reading |
| 4.5 | A reference attempt is not used for a muscle when a masked sample falls in its push | it removes exactly the five faulty attempts |
| 4.5 | A maximum may come from any test | written before the study |
| 4.5 | P07's two branches | a ratio needs no maximum; numbers in points do |
| 4.6, 4.7, 6.6 | The 5 ms cap, the 2 N line for "on the pipe", the turning-point rule, which values count; the borders of the places (-15 and +5 deg, in 6.6 and 6.7) | each has its reason beside it |
| 4.8 | Motor noise is not checked; it is named once as a limit of the triceps numbers | the lab was no longer available, and the triceps is read as description anyway |
| 5.1 | The dose's line: fully on for at least 80 % of the time on the pipe | the only number on record; it was a proposal, and the text says so |
| 5.3 | "While the robot fills" means: help fully on and the hand pressing at most 15 N | the words of the requirement itself; all held time is printed beside |
| 5.4 | C2 is judged as written, on the raw push; the chain is read on the push per newton of contact | the line's own words; the raw push depends on how hard people press without help |
| 5.5 | C3: 5 N of robot press for at least half of the held time; the motion kept is described without a tolerance | the number of the one pre-registered check |
| 5.5, 6.8 | The uptake is signed and made per person; "an uptake is shown" when the interval over the twelve is above zero; one count of people at a third or more | the prediction is a rule in the uptake, so no threshold decides a reading |
| 5.6, 5.7 | Stability with twelve grips, and "was the same job done", as description | recorded and otherwise unused |
| 5.8 | No missed robot line changes a muscle reading; each miss has its own sentence. The muscle numbers are also printed for the people who met the chain's lines, with C1's second question as its line | misses are predicted for two lines; the stray push is the right test of the link, person by person |
| 1.4, 5.4, 6.2 | The three muscle numbers are said to test the press help; the stroke help is tested at the hand only | by the arm model the stroke help changes the three numbers by about nothing |
| 5.2, 5.3, 5.4 | Beside the lines: the guess's plain error; force keeping with the help against without; C2 per strip | each line's pass says less than it seems |
| 6.2, 6.3 | The deltoid is read in two steps: is a fall shown, and is the press prediction contradicted (the band from the uptake). "Not contradicted" is not support, and said so | the saving must depend on how much press was handed over |
| 6.3 | The biceps is read against the moved line; the triceps is description | "about no change" needs a size; the triceps is nearly idle |
| 6.5 | The reading "a rise without a saving" | the worst outcome must have a name |
| 6.6 | The mechanism reading, low on the pipe against the top, as a share (log ratio), in the planned core | a fall of the same percent everywhere is what a general relaxing gives; a larger share low on the pipe is what the lever predicts and an even relaxing does not |
| 6.7 | The two strips against each other | the study's one look at "where the surface turns" |
| 6.7 | The number named on 6 November is printed over the twelve, labelled, with no reading | a pick made before the study and dropped after a look at four people should stay visible |
| 6.11 | Five conditions with every C5 sentence, the tool without weight among them | the press is 0.58 of the shoulder's load without a tool weight and 0.27 with 2.5 kg |
| 7.1, 7.2 | The weight block's readings: "seen", prediction 1 without a 20 % line, prediction 2 against the moved line | the first version could not fail |
| 7.4, 15 | The weight block in the main text, short: one table and one figure | two rounds per setting |
| 8 | The free job: the effort to finish, with a twin built on the middle value; four fixed counts | electrodes moved in the free job; no open sentence |
| 9.2 | The estimate with the two order halves averaged | the place in the session is taken out, on the assumption named in 9.2 |
| 9.8 | The main analysis decides every reading; what "contradicts" means; thirteen sensitivity analyses (a to m) | so that no reading can be picked afterwards |

Every other rule of sections 4 to 9 that is not named in this table is the builder's as well and stands on the
same terms. Any of these can be changed before the freeze. After it, a change is a deviation.

## 14. The freeze, and after

1. Ralph settles the points of 13.2. The answers are written into this plan and into the code's settings before
   the commit, and the real run passes no switch. A fact that is still open then keeps its cautious branch, and
   the plan says so. Done on 19 November: 13.1 holds the answers.
2. The analysis code is written and tested on made-up signals and on the pilot and rehearsal rounds. It prints
   nothing that compares help off with help on while it is being tested. The guard time T_g (4.3) is computed and
   written into the plan. Done on 19 November in a session of its own (`analysis_20261119_code/`; 252 tests: 223 on
   made-up data, 16 slow ones, 13 blind checks on the pilot and the rehearsals); every unclear rule it met is
   answered in this plan (`analysis_20261119_code/PLAN_GAPS.md`, points 1 to 42).
3. An independent reviewer reads the plan and the code. Done on 19 November by three
   (`checks/FREEZE_REVIEW_*_2026-11-19.md`); their points were fixed in the plan and in the code, and the code's
   fixes were tested (the 252 tests above).
4. The plan, the code, the arm model (`arm_model_calls.py`) and the two scripts behind 9.7's tables
   (`checks/sim_moved_reading.py`, `checks/check_critique_2026-11-19.py`) are committed to git with their date.
   The commit's hash goes into a short record beside the plan (the plan cannot hold the hash of its own commit)
   and into every output file.
5. The analysis runs once on all twelve people: first the quality report, which splits nothing by setting; then the
   conduct table (2.6); then the robot's side and the uptake, and from the uptake the predicted band (6.2); then
   the muscle numbers; then the supporting parts; then exploration. It is two commands: the first ends with the
   quality report and the conduct table, and the conduct table is read against 2.5 (P04, P06 and P10 must show
   what is on record) before the second starts. The quality report is read for three things that could not be
   tested before: that the attempts dropped for a lead fault are the five of 4.5, that the holes in the sync input
   of P09 to P11 are bridged, and that no analysed round has a technical failure. If either page shows something
   this plan does not expect, the run stops there, and the point is written into the deviations list before any
   number per setting exists. No other commit is made between the two commands.
6. Anything changed after the freeze is written into a deviations list with its date and reason, and the thesis
   names it.

## 15. Figures and tables that are planned

| | What | Where |
|---|---|---|
| Figure | One help-on round as traces: the guess's error, the hand's and the robot's press, the contact force, the three muscles | main text: the integration in one picture |
| Table | The robot's lines per person: the dose, C1 (its three lines and its cell), C4, C2, C3, each pass or miss; stability beside | main text |
| Table | The job done per setting: contact force, strokes, warnings, paint (5.7) | main text or appendix |
| Figure | The three muscles, help off beside help on, every person a line, with each prediction marked | main text: the main result |
| Table | The three numbers with their intervals and readings, the moved reading and the low-against-top reading; the same for P05 to P12 | main text |
| Figure | The cells by place: predicted direction against what was found | main text |
| Figure | Each person's uptake against the deltoid's saving, with the band the mechanics predict | main text |
| Table and figure | The weight block: the two-by-two per muscle, the known-load check, predictions 1 and 2 | main text, short |
| Figure | The free job: every person, help off beside help on | main text or appendix |
| Tables | The flow of people, rounds and repeats; the quality checks; every sensitivity analysis | appendix |

## 16. Words and symbols

The same with pictures: `walkthrough/WALKTHROUGH_2026-11-18.html` (section 5) and `walkthrough/FILE_MAP.md`
(section 8).

### 16.1 Words

| Word | Meaning |
|---|---|
| Help off, help on | the two settings: the robot only carries its own arm, or it also presses and lightens the stroke |
| Round, group | one minute of sanding; two rounds in a row with the same setting |
| Strip | the painted path: one sideways along the pipe, one up and down around it |
| Stroke, turning point | one pass along a strip; where the tool reverses |
| The press | the force into the surface. The job asks 15 N |
| The push | the force along the surface that moves the tool |
| Contact force | what the surface feels: the hand's press plus the robot's |
| Surface direction, the guess | the direction straight into the surface; the controller's estimate of it |
| The referee, a cut | a safety check that knows the true pipe; it switches the help off while the guess is more than 15 deg wrong |
| Trusted, ramp, landing, held time | defined at the start of section 5 |
| The dose, fully on | the share of time the help was really working (5.1) |
| Stray push | the part of the robot's press that leaks along the stroke when the guess is off |
| Uptake | the share of its own help-off press that the hand gives up to the robot (5.5) |
| Moment, lever | a force's turning effect on a joint: the force times its distance from the joint; that distance |
| Arm model | the calculation of what the shoulder and the elbow must hold (6.1) |
| Electrode pair | the two electrodes on one muscle; the muscle signal is one minus the other |
| Envelope | the smooth line that follows how strong a muscle's signal is |
| Resting floor | the small signal a muscle's recording shows at rest |
| Maximum, %MVC, a point | the muscle's strongest effort in the test before the session; percent of it; one point is one percent of it |
| Disturbed, masked, guard time | a sample spoiled by a lead fault; left out; the time around it that is left out too (4.3) |
| Sync | putting the robot's clock and the muscle recorder's clock on one time line (4.2) |
| Ratio, saving | help on over help off (0.80 means 20 % less); one minus the ratio |
| Spread | how much a number differs between people (the standard deviation) |
| 95 % interval | the range of values the data fit; "contains 1" means 1 lies between its ends |
| Reading | the word a result gets from a rule fixed here, such as "a fall is shown" or "cannot tell" |
| Predicted band | the range of savings the arm model gives for the uptake that was measured (6.2) |
| Not contradicted | the saving's interval overlaps the predicted band, and an uptake is shown. It does not mean the press caused the saving (6.3) |
| Reference line | a mark to read a number against; not a pass line |
| Moved line | the rise in another muscle that counts as "the load moved": a fifth of the person's own shoulder level |
| Mechanism reading | whether the saving is larger low on the pipe than at the top (6.6) |
| Off-first, on-first half | the six people who ran off-on-on-off; the six who ran on-off-off-on |
| Planned, supporting, explored | the three drawers of section 10 |
| Sensitivity analysis | the same number made a second way, to see whether a rule matters |
| The freeze, a deviation | the moment the plan and the code are fixed and dated; any change after it |
| Data seal | the raw files are read-only and fingerprinted |
| C1 to C5 | the five claims of section 1.1 |
| Estimate | in section 0: a number from a model with assumed inputs. In section 9: the study's best number for an effect |
| Bell curve | the normal distribution: most values near the middle, few far out |
| Rank-sum test, exact interval | a test that uses only the order of the values, not their sizes; an interval worked out by counting every possible split of the people |
| Covers 95.9 % | in 95.9 of 100 such studies the interval would hold the true value |
| Low-passed, band-pass | filtered so that only slow changes stay; so that only changes between two speeds stay |
| Latches | once set, it stays set |
| Rendered | made by the robot's own model: the pipe is not a real object |
| Size of a signal | the root of the mean of its squares |
| Middle value | the median: half of the values lie below it |
| Percentile | the value below which that percent of the values lie |
| Degrees of freedom | the number of people minus the numbers already estimated from them; it sets how wide a 95 % interval is |
| p-value | how often data at least this far from "no change", in either direction, would turn up if there were truly no change |
| Not corrected | several comparisons stand side by side and their intervals are not widened for that, so one can look clear by chance |
| Pooled | worked out over both halves together |
| Sample | one line of a recording: of the robot's log, or of the muscle recording |
| The twelve | the twelve participants. "Group" is kept for two rounds in a row |
| SENIAM, Borg CR-10, the lamps | a European guideline for placing electrodes; a 0 to 10 scale for felt effort; the session program's own quick checks after each round |

### 16.2 Symbols

Each symbol has one meaning in sections 0 to 15, with one exception that the table names (P_h). Letters in
square brackets, such as [x] and [n], are blanks for numbers to be filled in, not symbols. Annex A has its own symbol tables; where a letter is used twice,
the annex's table holds there. In formulas the sign × means "times".

| Symbol | Meaning | Where |
|---|---|---|
| P | the press the job asks, 15 N | 6.1 |
| P_h, P_r | the hand's press; the robot's press. In the press law P_h is taken along the guess, everywhere else along the true surface direction | 5.3 |
| W, n_z | the tool's weight, 24.5 N; the part of the surface direction that points down | 7.2 |
| mu, G | the pipe's friction, 0.4; the stroke help's gain, 0.2 | 5.4 |
| theta | the place on the pipe in degrees, 0 at its middle, positive up | 4.6 |
| phi, L | a joint's height angle seen from the pipe's axis; its distance from the axis | 6.1 |
| M_press | the press's moment about a joint | 6.1 |
| kappa | the press's share of the shoulder's still load over the job | 6.1 |
| U, U_i | the uptake, of the twelve and of person i | 5.5 |
| U_low, U_high, U_heavy | the two ends of the uptake's 95 % interval; the uptake with the heavy tool | 6.2, 7.2 |
| c | the share of the deltoid's activity that the help cannot touch | 6.2 |
| v | the cleaned signal of one muscle | 4.4 |
| env, floor, own | the envelope; the resting floor; the muscle's own part | 4.4 |
| MVC | the muscle's maximum | 4.5 |
| a(t) | activity in %MVC at time t | 4.4 |
| A_off,i, A_on,i | person i's mean activity with the help off and on | 9.2 |
| A_off,heavy, A_off,light | the same with the help off, heavy tool and light tool | 7.1 |
| T_g | the guard time around a disturbed sample | 4.3 |
| a, b; a_r, b_r, a_e, b_e | start and rate of a clock line (time = a + b × step); of the robot's and of the muscle recorder's | 4.2 |
| ln, exp | the logarithm and its inverse | 9.2 |
| d_i, D, R | person i's log ratio; the study's estimate; the ratio exp(D) | 9.2 |
| s, t_95, n1, n2 | spread; the factor for a 95 % interval; people in each half | 9.2 |
| x_i | person i's change in points, help on minus help off | 9.2 |
| S_i, S_heavy,i | person i's own deltoid level with the help off: in the main rounds; with the heavy tool | 6.5, 7.2 |
| w_i | x_i minus a fifth of S_i | 6.5 |
| LT_i, R_low,i, R_top,i | the log of the deltoid's ratio low on the pipe minus the log of its ratio at the top; the two ratios | 6.6 |
| z_i, y_i | heavy against light with the help off (log ratio); the saving in points, heavy minus light | 7.1, 7.2 |
| E | the effort to finish in the free job | 8 |
| q, q_on, q_off | made-up sizes of order effects, used only to show their direction | 9.2 |
