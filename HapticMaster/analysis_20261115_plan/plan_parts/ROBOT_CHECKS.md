## 5. The robot's side: the dose and the four machine claims (C1, C4, C2, C3)

**Where this annex and section 5 of the plan differ, section 5 holds.** Since this annex was written, the plan changed three recipes in its main text: what a landing is (5.1), the push per newton of contact (5.4) and C2 per strip (5.4); it also added the guess's plain error (5.2), force keeping with the help against without (5.3), stability (5.6) and the job done (5.7). Two more differences: in place of the lab scorer's open-face set, line 1 is also printed over all such time on the pipe (5.2); and "under 1 s gives no result" holds for every speed band, C1's three lines as well as C4's two (5). "On the pipe" is one thing throughout: the contact force `contact_N` at 2 N or more (4.6).

Written 2026-11-18 from the code and the project's records; each statement names its file and line (short names at the end). No recording of the study or the pilot was opened, and nothing was computed from one.

**Summary**
1. Five checks of the machine in the study's own rounds, each scored from `samples.csv` per round, then per person: the dose (was the help really on), C1 (the guess), C4 (the contact force), C2 (the stroke push), C3 (who presses).
2. Scored on the main rounds, strip phases 4 and 5, every reading weighted by its time. Help-on rounds carry the lines.
3. Pass lines, all written before the first participant (13 November):
   - dose: help fully on for at least 80 % of the time on the pipe (a proposal of 10 November, never agreed);
   - C1: guess within 4.6 deg in at least 95 % of slow or still held time; sliding median at most 0.5 deg worse than guess C; stray push P_r sin e at most 1.2 N;
   - C4: |N - 15 N| at most 1.2 N in at least 90 % of the time the robot fills, sliding and still apart;
   - C2: the hand's rms push along the surface at least 13 % lower than with help off (ratio at most 0.87);
   - C3: the robot presses at least 5 N for at least half of the held time.
4. No line was fixed for the study's rounds (BB 319). Lab record: C1's slow line missed three times (91.1, 81.8, 94.7 %); C4's missed once, with the known normal (80 % still); C2 one look; C3's check and the dose never run.
5. Physics predicts: dose near 99 %; C1 about 1 deg of lag on the curve, the risk sits at stops; C4 0.3 N low on the curve; C2 a ratio of 0.85 over whole strokes (0.83 only where the help is full); C3 is behaviour.
6. Worst traps: `help_k` also runs with help off; `holding` is not "the robot presses"; `p_r` is before the fence; `touch_used` is force only; `contact_N` has no damper term; `p_h` is along the guess; three speed lines.
7. Section 5.7: 14 corrections to the outline, 10 to the file map. Section 5.8: five open points for Ralph.

### 5.0 What all five checks share

- **Rounds and rows.** The eight main rounds of a person (header `study_kind: main`), the analysed run of each (4.1). Help on or off comes from the header `study_help`, never from the folder name. Rows: `phase` 4 (sideways strip, 18 s, 9 strokes) or 5 (up-and-down strip, 36 s, 18 strokes) (EN 816-828; SE 17-21), `pipe_on` 1, `read_ok` 1.
- **Weight.** w = the time to the next reading, at most 5 ms, taken on the whole file before rows are dropped (4.6). A share is the sum of w over the rows that meet a condition, over the sum of w of the set. Medians are weighted the same way.
- **One number.** Per round first; a person's number is the mean of that person's four main rounds of the setting. A person passes when it meets the line. The group passes when all twelve do; otherwise the count and the worst person are given (PO 144-145). The first-try pair, the weight block and the free job (phase 7) get the same recipes, printed apart.
- **Kind of a number:** physics (a law, or measured on the device), estimate (from other data), convention (borrowed from the literature), judgement (chosen here).

| Symbol | Meaning (column) | Value | Kind | From |
|---|---|---|---|---|
| F_h, v | hand's force as the sensor reports it (`force_*`); velocity of the device's model (`vel_*`) | | physics (measured) | LP 139, 150 |
| n; n_hat; e | true normal of the pipe (`known_*`); the guess (`guess_*`); their angle (`guess_err_deg`) | | | SC 31-35; CT 299-300 |
| theta | angle around the pipe, atan2(pos_z, pos_x + 0.124 m); 0 = front, + up | | physics | SC 43-45 |
| k_s, c_s | spring and damper of the rendered pipe | 15000 N/m; 212 Ns/m | judgement; physics (measured) | scene 28; TH 5, 17 |
| z, N | depth = `contact_N` / k_s; contact force N = k_s z - c_s (v . n) where z > 0 and this is positive, else 0 | | physics | S2 94; SCO 784-794 |
| on the pipe | `contact_N` at 2 N or more (the screen's own line) | 2 N | judgement | SE 40; 4.6 |
| a; F_t; f_par | hand's true press -F_h . n; its push along the surface F_h + a n; along the motion F_t . t, t the unit of v - (v . n) n | | physics | S2 25 |
| P_out | the robot's press that went out: `g_wall` x `p_r` | | | CT 348, 409-410 |
| H | help fully on: `touch_used` 1 and `g`, `help_k`, `end_ramp`, `g_wall` each at 0.999 or more | 0.999 | convention (the lab scorer's, plus the fence) | SCO 472; SF 32-38 |
| M; R; mu; F_d | virtual mass; pipe radius; pipe friction; the job's force | 3 kg; 0.20 m; 0.4; 15 N | judgement; judgement; convention; convention (both borrowed) | scene 20, 29; DE 16, 22 |
| w; w F_d; asin w | smallest felt change of force; the force and the angle tolerance | 0.08; 1.2 N; 4.6 deg | convention (Feyzabadi 2013); physics from w | MX 666; S2 163 |

**Traps that hit every check.**
1. `help_k`, `guard`, `hold_trusted`, `after_trust`, `fade`, `f_d` (15) and `stroke_share` (0.2) are computed with help off exactly as with help on (CT 305, 311-326, 426). Only `g`, `holding`, `stroke_on`, `p_r` and `stroke_*` differ.
2. `holding` = the press is switched on and the controller says touching (CT 426). It is 1 while the robot presses nothing: before trust, under a cut, with the hand above 15 N.
3. `p_r`, `stroke_*` and `hand_back` are logged before the fence factor (CT 348, 389, 409-410). `bias_*` is the force in effect while the reading was taken: one reading behind, and sent again only after a change over 0.05 N (CT 34, 260, 267).
4. `touch_used` is abs(F_env) against two thresholds (LW 79-94; CT 290): 1 on any surface, also the box and the wall behind the pipe. One reading under 0.5 N drops it, which empties the guess's mean and ends the trust (LW 143-147).
5. `contact_N` is k_s z with no damper term (CT 420); the screen's 12 to 18 N window and the paint used it (EN 625). `p_h`, `pull`, `n_read` and `fade` are along or across the guess, not the true normal (CT 337, 364-372, 421).
6. The reading rate depends on the setting: a changed force costs a `set` and a 1 ms wait (run_controller.py 135-141). Lab: 846 to 971 a second with help off, 699 to 727 with help on (J 12858, 12532). Row counts are not time.
7. Phase 6 holds the 1 s end ramp; after U (`u_presses` in the header) `g` is 0 (CT 195-204). `guard_fired` latches and `g_calm` is 1 in every row (CT 394-405): read shakes from `sigma_s`.

### 5.1 The dose

**Claim.** In help-on rounds the help was fully on for most of the time the tool was on the pipe. It answers no clause alone: it is the condition under which "maintain ... while providing ..." was tested with people, and C5 is read with it.

**As built** (CT 305-326, 348, 389, 409-410; S3 21-29). The force sent is F_r = g_wall F_a, with

    F_a = kappa (-g r_end Pi n_hat + S)     touch = 1                                  (Pi: 5.3; S: 5.4)
        = -P_b n_sep                        touch = 0 and the hand-back runs (at most 0.3 s)
        = 0                                 otherwise
    kappa = 0 at once when touch = 0 or guard = 1; else it rises at 1/T_r while trusted and falls at 1/T_r while not
    guard = 1 when touch = 1, the tool is within 1 mm of the pipe and e > 15 deg

| Symbol | Meaning (column) | Value | Kind | From |
|---|---|---|---|---|
| touch | 1 after two readings with abs(F_env) over 1.5 N, 0 under 0.5 N (`touch_used`) | 1.5; 0.5 N | judgement, on one run | LW 24-26 |
| trusted | this contact moved at 1 cm/s or more for 150 ms unbroken, and the tool is within 16 mm of the last update (`hold_trusted`) | 1 cm/s; 150 ms; 16 mm | judgement (guess); judgement (set on recorded landings); physics, 0.20 m x sin 4.6 deg | LW 30, 36-44, 173-186 |
| kappa, T_r | the trust ramp (`help_k`) and its time | 0.3 s | judgement | LW 52; CT 314-324 |
| g; r_end | the press's switch ramp, set at the round's start (`g`); 1, then 1 to 0 over 1 s after the round's end (`end_ramp`) | 0.3 s; 1 s | judgement | RS 32; CT 325-326; LW 57 |
| g_wall | 0 within 1 cm of a face of the box, 1 from 2 cm (`g_wall`) | 1; 2 cm | judgement | SF 18-19 |
| guard | the referee (`guard`) | 15 deg | judgement, no stated reason | SC 25-26 |

- **The line.** One number exists. EC 40 (2026-11-10): "Every cut counts as a failure of the guess. Proposed: help active under 80 % of a help-on round's contact time: one repeat". J 12609-12610 (2026-11-11) repeats it. It was a rule to repeat a round, marked proposed (EC 10), never agreed and never built: the program's help lamp is red only when the help never started (lamps.py 494-495). "Active" is not defined. Lab: no dose number; test 9 (6 November, one operator, mean of 5) had `help_k` under 1 in 1.9 % of the held time and 62 referee trips, test 9b 20 trips (J 12645, 12531), in runs with holds, creeps, wall stops and landings made on purpose. The study has paced strokes on two strips.
- **Prediction** (physics of the law). A contact gets no help until 150 ms of motion, then 0.3 s of ramp: 0.45 s. One contact per round, made before the count-in, gives 100 % if trust lasts through the 6 s count-in (the tool must creep under 16 mm; at the device's 0.31 mm/s per N, RD 636, a 2 N sideways load gives 4 mm: an estimate), else 1 - 0.45/54 = 99 %. Each further landing costs at least 0.45 s (0.8 %), each cut its length plus 0.3 s. Under 80 % takes 10.8 s without full help: 24 landings, or 10 s of cuts.
- **Recipe.** Help-on main rounds; rows with the tool on the pipe. Each row takes the first state that fits: full (H); cut (`guard` 1); stopped (`g` or `end_ramp` under 0.999: U or the loop's own stop); fenced (`g_wall` under 0.999); ramping (`touch_used` 1, `help_k` between 0 and 0.999); waiting (`touch_used` 1, `help_k` 0: no trust yet, or trust lost); not seen (`touch_used` 0). D = time full / time on the pipe, per round. Pass: D at least 0.80 in each help-on main round (the line is per round); the person's mean beside. Beside: all seven shares; contacts and cuts per round (a cut: `guard` rises and `help_k` was over 0 in the row before); time on the pipe as a share of the two phases (EC 21 proposed 70 %); the same states with help off, `g` left out ("would the help have been on").
- **Traps.** `touch_used` as the denominator hides the "not seen" time and adds fence time. The lamp's `help_share` in `lamps.json` counts rows with `p_r` over 1 N, unweighted (lamps.py 476-480): it falls when the hand presses hard and is not the dose. A hand above 15 N gives P_r = 0 at full help: the override (5.5), not lost dose. A cut is no latch: the help returns over 0.3 s once e is under 15 deg, if the guess is still trusted (CT 317-324).
- **Cannot show:** that the help was taken (5.5); the dose without the referee; that a full dose had a good guess (under 15 deg is full).

### 5.2 C1, the guess

**Claim.** The guess of the surface direction, made online from force and motion alone, is close enough to the true normal wherever the robot presses. Clause: "when surface geometry is unknown and must be estimated online from force-motion interaction".

**As built** (LW 70-76, 139-186; CT 276-300; S3 118-133).

    F_env = M a - F_h - F_r[k-1] + B v + f_c v/|v|
    u[k]  = F_perp / |F_perp|,   F_perp = F_env - (F_env . v/|v|) v/|v|                      (at an update)
    n_hat[k] = the unit vector of the sum of u over the last n_m updates of this contact     at an update
             = n_hat[k-1]                                                                    otherwise
    update: touch = 1, the reading not skipped, and |v| >= v_hold

| Symbol | Meaning | Value | Kind | From |
|---|---|---|---|---|
| B; f_c | device damper in a round; device friction (0 under 1 mm/s) | 0; 0.05 N | judgement; physics (read from the device) | CT 218; LW 20-21 |
| v_hold | below it the guess is held; taken on the full speed abs(v), not the sliding speed | 1 cm/s | judgement (guess) | LW 30, 150 |
| n_m, T_m | length of the mean, in readings and in time | 30; about 42 ms with help on, 32 ms with help off | judgement (chosen on test 9); physics from the loop rate, an estimate until read per round | DE 23; S3 133 |
| skipped | a reading after a pause over 5 ms, or not whole (`read_skip`) | 5 ms | judgement (setup) | LW 27; CT 280 |

- **The lines.**
  - (a) J 12272-12274 (2026-11-05, CORR-77's check): "while the press is held and the tool is slow (under 5 cm/s) or still, the guess stays within 4.6 deg of the known normal (asin w, w = 0.08; 1.2 N sideways at 15 N) in at least 95 % of samples; while sliding its median error is at most 0.5 deg worse than guess C's." "Held" was fixed before test 9 (RD 443-444): "`holding` 1 and `after_trust` 1". Written for a lab recording with holds, creeps, scrubs and landings by one operator; counted in samples, unweighted (SCO 380-399).
  - (b) MX 675 (2026-10-31), requirement 4d: "the robot's sideways push <= w F_d and inside the friction cone (2b)". No share is written. The paper's sentences on P_r sin e and "wherever the robot presses" (S2 163; S3 115) are of 14 November, after P01 to P04.
  - (c) V2 46 (2026-11-06, advice only): wrong if "Under 95 % of sliding within 5 deg". (d) MX 281-282 (2026-10-30), 2b: within atan(mu) of the normal, 21.8 deg at 0.4: the loosest. Strictest: 4.6 deg; (a) has a share but covers slow or still only, (b) covers every speed and has no share.
  - Missed in the lab, (a)'s slow line, each time it was scored: T2's replay 91.1 % (99.7 % on the pipe's open face), test 9 81.8 % (83.2 %), test 9b 94.7 % of 74117 samples (95.2 %), kept as an override, CORR-80 (J 12428-12429, 12527-12528, 12579-12585). Its sliding line passed each time (0.12 against 0.12, 0.14 against 0.14, 0.22 against 0.11 deg). Both live runs had the referee on.
  - The study differs: paced strokes with stops only at stroke ends; strips that end 20 and 30 deg short of the wall; twelve people who do not know the design.
- **Prediction.**
  - One update is off by atan(|v_n| / v_t), the angle at which the motion leaves the surface (physics, S2 133-137).
  - Around the pipe the mean lags by v_theta T_m / (2R): 0.73 deg at the mean 12.2 cm/s and 1.15 deg at the peak 19.2 cm/s of a sine stroke with help on, a quarter less with help off; 0 on the sideways strip. Always behind the motion.
  - Sinking: v_n = (dN/dt) / k_s. The outline's "0.3 deg at 15 cm/s" takes dN/dt = 12.5 N/s, the median of the 30 October runs with the hand pressing (MX 258): an estimate for help off. It gives 0.95 deg at 5 cm/s and 4.6 deg at 1 cm/s. With help on the fill holds N; the curve alone gives under 0.9 N/s.
  - Held (under 1 cm/s): the last mean, plus the pipe's turn over the distance moved, up to 4.6 deg at 16 mm (0 on the sideways strip).
  - A sine stroke is under 5 cm/s for 13.6 % (sideways) and 16.8 % (up and down) of its time, and under 1 cm/s for 2.7 and 3.3 % (54 and 66 ms per stroke): physics for a sine, an estimate for people. So sliding should pass 4.6 deg (about 1.5 deg at worst); the slow line is where the lab missed.
- **Recipe.** Help-on main rounds are judged; help-off rounds are described beside and never pooled (T_m differs). Set A, as (a) is written: `holding` 1 and `after_trust` 1 (help off: `touch_used` 1 and `after_trust` 1).
  - A1, slow or still: rows of A with abs(v) under 5 cm/s; the share of time with e at most 4.6 deg; pass at 0.95 or more.
  - A2, sliding: rows of A with abs(v) at 5 cm/s or more; median of `guess_err_deg` minus median of `c_err_deg`; pass at 0.5 deg or less.
  - A3, the stray push: rows of A; s = P_out sin e; a row with `guard` 1 is a miss; the share of time with s at most 1.2 N and `guard` 0; pass at 0.95 or more (the share is borrowed from (a): open point 2). The mean P_out is printed with it, so an idle robot shows.
  - Beside: the share within 4.6 deg while sliding (and within 5 deg, line c); A1 split at 1 cm/s; per strip; the unweighted sample shares (the letter of (a)); per stop (each run of abs(v) under 1 cm/s is one event, frozen over 4.6 deg or not: the samples of one stop are one fact); cuts and time under `guard`; the open-face set of the lab scorer (SCO 379) beside the as-written set.
- **Traps.** `guess_err_deg` and `hold_err_deg` are the same number. `c_err_deg` is guess C with a mean of 5, updated in the air too (SNE 1624-1625). Under a cut the stray push is 0, so cuts are counted, not skipped. `after_trust` starts again when `touch_used` drops for one reading. The bands use abs(v), not `fade`.
- **Cannot show:** that the method works on a real surface (F_env is exact only because the pipe lives in the device's model, behind the sensor; friction is rendered exactly against the motion, as the method assumes; one radius, one stiffness, one friction); the law without the referee (it was on in every help-on round; each cut is a moment at which the law alone would have pressed more than 15 deg off); landings before the first trust. "True" is the programmed cylinder; the 16 mm and the 30 carry its radius.

### 5.3 C4, the contact force

**Claim.** While the robot presses, the contact force along the normal stays at the job's 15 N, whatever the hand does below 15 N. Clause: "maintain desired contact force along the surface normal".

**As built** (LW 189-201; CT 337-352; S3 154-164). With Ph = -F_h . n_hat (`p_h`) and P_bar = F_d + m_p = 18 N:

    Pi = 0             Ph > F_d
       = F_d - Ph      F_d - P_bar <= Ph <= F_d          (from a 3 N pull to a 15 N press)
       = P_bar         Ph < F_d - P_bar
    P_r = g kappa r_end Pi  (`p_r`), only with touch = 1; it is sent along -n_hat, times g_wall

| Symbol | Meaning | Value | Kind | From |
|---|---|---|---|---|
| m_p | pull margin | 3 N | judgement, recorded as tight | LW 50; DE 49 |
| P_max | cap; above P_bar, so never reached without a tool weight | 30 N | judgement | LW 51, 189-191 |

- **The lines.**
  - (a) MX 666-667 (2026-10-31), requirement 4a: "the level holds: while the robot fills, abs(N - F_d) <= w F_d with w = 0.08 (Feyzabadi 2013, shoulder; outside the corpus), in at least 90 % of the held time, sliding and still apart (the 90 % is a choice)." Two lab scorers read it. Tests 8 and 10: rows with the help fully on and `p_h` at most `f_d` (SCO 352, 472; RD 480-481). Test 12, written for the study's strips and never run at the robot: all `holding` rows on the pipe (SCO 731; RD 566), which is stricter: cuts, waits and a hand above 16.2 N count as misses. Both take N with the damper term and split sliding from still at 2 cm/s of abs(v) (SCO 48-51; TH 46).
  - (b) V2 46 (2026-11-06, advice only): wrong if "over 5 % off 15 +/- 1.5 N". (c) The review's 0.5 N (S2 163). (a) is stricter in the band (1.2 against 1.5 N), (b) in the share (95 against 90 %). (a) is the recorded requirement.
  - Missed in the lab: test 8 (6 November, known normal, one operator), within 8 % for 92 % sliding and 80 % still at 15 N; by a reading made after the run every miss was a pull past 3 N (J 12641). With the guess live: 84.6 to 96.9 % sliding on 30 October at friction 0.1 (MX 705-706); at the study's settings no number before the study (BB 591).
  - The study differs: the guess is live, the friction is 0.4, the strokes are paced over the curve, the people are not the designer.
- **Prediction** (physics; N = P_h + P_r + M a_n, S2 22).
  - Exact guess, middle row: N = F_d - M v_theta^2 / R on the up-and-down strip. A sine stroke is 0.55 N low at its peak and 0.28 N low on average (the mean of v^2; the mean speed would give 0.22 N). Sideways strip: N = F_d.
  - A guess leaning e toward the push: N = F_d + f_s e, f_s = mu F_d = 6 N in a steady stroke, 0.10 N per degree (S3 168). The lag leans the guess back: 0.08 to 0.12 N low.
  - Bottom row (a pull past 3 N): N = P_h + 18 N. Top row: N = P_h. No help (the first 0.45 s of a contact, a cut): N = P_h.
  - A resting arm presses W_a sin theta (V2 28; W_a 7 to 10 N, an estimate): a pull past 3 N below -17 to -25 deg, and N under 13.8 N below -25 deg (10 N) or -37 deg (7 N). The low end of the up-and-down strip can miss the band.
  - So while the robot fills, every predicted miss lies below 15 N, and none passes 1.2 N unless the hand pulls past 3 N.
- **Recipe.** Help-on main rounds. Set F, "the robot fills": on the pipe, H, and `p_h` at most `f_d`. Two bands: sliding (abs(v) at 2 cm/s or more) and still. Per band the share of time with |N - 15 N| at most 1.2 N; a band with under 1 s in a round gives no result. Pass: both bands at 0.90 or more. Beside: per strip; the same share over all `holding` time on the pipe (test 12's reading) and over all time on the pipe in both settings (what the job got); mean and RMS of N - 15 N; the shares within 1.5 N and 0.5 N; the same with `contact_N`; every missed moment in the first class that fits: pull (`p_h` under -3 N), curve (N + M v_theta^2 / R is inside the band, v_theta = -vel_x sin theta + vel_z cos theta), guess (e over 4.6 deg), other.
- **Traps.** Four numbers look like the contact force: `contact_N` (no damper), N (with it), `fenv` along `known` (the controller's reading, with read noise), `n_read` (along the guess). The damper term is 0.2 N per mm/s. "Fills" is decided on `p_h`, the controller's own reading.
- **Cannot show:** a force measured at a surface (N is the spring and damper of the device's own model); that 15 N is the right force for the job; the level with a tool weight.

### 5.4 C2, the stroke push

**Claim.** With the help on, the hand's push along the surface for the same stroke is lighter. Clause: "providing power-assist in tangential directions".

**As built** (SW 12-32; CT 371-389; S3 226-244). With Ft = F_h - (F_h . n_hat) n_hat and vt = |v - (v . n_hat) n_hat|:

    phi = 0                              vt <= v_off
        = (vt - v_off) / (v_on - v_off)  v_off < vt < v_on
        = 1                              vt >= v_on
    S = kappa G phi Ft                   G phi |Ft| <= S_max
      = kappa S_max Ft / |Ft|            otherwise;      S = 0 without touch or with the stroke switch off

| Symbol | Meaning (column) | Value | Kind | From |
|---|---|---|---|---|
| G | gain on the hand's push (`stroke_share`) | 0.2 | judgement | DE 28; SE 101 |
| v_off, v_on | the two speeds of the fade (`fade` = phi) | 2; 4 cm/s | judgement (guess) | SW 12 |
| S_max | cap, reached at a push of 25 N | 5 N | judgement (guess) | SW 13 |

- **The lines.**
  - (a) MX 975-976 (2026-11-02), requirement 5c: "for the same stroke, the rms of the hand's push along the surface drops by at least 13 % (the largest Weber fraction; 8 % if only the shoulder counts). The study paces the strokes."
  - (b) MX 1134-1135 (2026-11-02, pre-registered check 3): "Effort, paced: the hand's push rms and the deltoid EMG with A against no help. Under 13 % less push, or no change in the EMG: the stroke help does not serve C5 on this device, and that is reported."
  - (c) V2 47 (2026-11-06, advice only): wrong if "FULL/OFF push outside 0.75 to 0.90". (a) and (b) are stricter at the top (0.87 against 0.90); (c) adds a floor. Neither says "where the help is full".
  - Lab: one look, not paced, one operator, run 175041: 19 % less at G 0.2 and friction 0.4 (MX 1152-1153). Never missed; the EMG half never ran. The study differs: the press help is on at the same time, so N is 15 N with help and the person's own without.
- **Prediction** (physics; along the motion (1 + G phi) f_par = mu N + M a_t - P_out sin d, with d the lag of the guess).
  - Where phi = 1, per newton of contact: f_par / N = (mu - s_r sin d) / (1 + G), with s_r the robot's share of the press. Sideways: 0.333, a ratio of 0.83. Up and down: 0.317 to 0.333, a ratio of 0.79 to 0.83; the outline's "about 0.80" is the end where the robot carries the whole press.
  - Whole strokes, as the line is written: a sine stroke is under 4 cm/s for 10.8 % (sideways) and 13.4 % (up and down) of its time, half of that under 2 cm/s. The rms ratio is 0.85 on both strips: 2 points inside the line. Longer stops use that up (an estimate for people).
  - The stroke is friction: mu N = 6 N against M a_rms of 0.6 to 0.8 N, so the saving is 1 N. The raw push scales with N: 1 N more contact with help off lowers the ratio by 6 %.
- **Recipe.** Both settings, main rounds, rows on the pipe. Per round q = sqrt(sum of w |F_t|^2 / sum of w). Per person R = (mean q, help on) / (mean q, help off). Pass: R at most 0.87. Beside, the law against the physics: m = (sum of w f_par) / (sum of w N) over rows with the true sliding speed at 4 cm/s or more (help on: also H, `stroke_on` 1, `fade` at 0.999 or more), the two directions of a strip averaged with equal weight (a sensor offset flips sign with the direction); m with help off against 0.40 and with help on against 0.33, and their ratio; the rms of |F_t| / N, on against off; per stroke the mean and peak speed and the time under 4 cm/s; the mean stray push along the motion, -P_out (n_hat . t); the time at the 5 N cap.
- **Traps.** `stroke_share` is 0.2 in every row. `fade` is taken across the guess and is logged with help off too. The cap acts before `help_k` (SW 30-31; CT 389). The force has no software zero. The press's lean along the stroke lightens the push as well: a C1 error, not stroke help.
- **Cannot show:** that people feel it (13 % is a borrowed felt fraction); how a lighter push splits between the stroke help, the press's lean, a different N and a different stroke; anything about real friction.

### 5.5 C3, who presses

**Claim.** The robot takes over the press level and the person keeps the motion. Not in the question's words: the problem statement's "negotiates human/robot authority".

**As built.** The press law of 5.3 sets who presses from the hand alone: in its middle row the robot's share of the contact is 1 - Ph / F_d. A press above 15 N reaches the surface in full, the robot never pulls (P_r >= 0), and a pull of 18 N lifts the tool. No act of the person switches the help on; it follows contact and trust (5.1). The experimenter holds F_d, G, the switch and the stop (S3 278). Symbols and values: the tables of 5.0, 5.1 and 5.3.

- **The lines.**
  - (a) MX 763-765 (2026-11-02, pre-registered check 1): "With the you-against-robot display on and the instruction "let the robot press", sand 5 minutes under C: if the robot carries less than a third of the level for more than half of the held time, C helps the muscles less than D would, and C is reconsidered." Never run (DE 51). A third is the most the rival law, power steering, could carry (MX 697). The study has no such display (the contact force is a number on the screen in the two learn rounds only, words.md 52), one taught sentence (words.md 101) and 60 s rounds.
  - (b) V2 87-94, 72, 36 (2026-11-06, advice only): U = 1 - P_h,FULL / P_h,OFF; "U under 0.5 | Offered, not taken"; "One retry if P_h stays above 7.5 N"; "count only P_h above 0 as press". (c) V2 47 (advice only): "path 1 cm worse", written for a moving gate that the study does not have.
  - (b) is stricter (a mean press near 7.5 N) than (a) (a press of 10 N or less for half of the time). Only (a) was pre-registered.
- **Prediction.** Physics gives the law, not the person. P_out >= 5 N needs Ph <= 10 N. A hand that keeps its help-off press of 12 to 18 N gets 0 to 3 N and fails; a resting arm passes everywhere on the strips. Between a 6 N pull and an 18 N press the contact stays inside the screen's 12 to 18 N, so nothing seen or felt says that the hand may press less (S3 358): the uptake is an outcome.
- **Recipe.** Help-on main rounds; rows on the pipe with `holding` 1. h = the share of time with P_out at 5 N or more. Pass: h at least 0.5. Beside: the uptake U = 1 - (mean a, help on) / (mean a, help off) over the time on the pipe, signed, and with only a above 0 counted; the robot's share (sum of w P_out) / (sum of w N); the override, the share of held time with `p_h` over 15 N (and that `p_r` is 0 there); pulls, the share with `p_h` under -3 N. Motion kept, per setting and strip: the distance from the strip's middle line (sideways R |theta + 20 deg|, up and down |pos_y + 0.035 m|; SE 48-49), rms and 95th percentile; the time more than 3 cm outside the strip (paint.py 97-102; SE 42); strokes made against 9 and 18; the stroke period against 2 s.
- **Traps.** `holding` and P_out (5.0). U mixes the law and the person, uses the true press a and not `p_h`, and can be negative. The hand's press holds the arm's weight. The help lamp says only that the help started.
- **Cannot show:** authority graded by the guess's confidence (not built); whether people hand over the press when nobody tells them; that the motion kept is the motion wanted (the strip is the only path given).

### 5.6 The five checks in one table

| Item | Columns needed (besides `time_s`, `phase`, `pipe_on`, `read_ok`, `contact_N`, header `study_kind`, `study_help`) | Pass line, per person; the group: all twelve |
|---|---|---|
| Dose | `touch_used`, `g`, `help_k`, `end_ramp`, `g_wall`, `guard` | fully on for at least 80 % of the time on the pipe, in each help-on round |
| C1 | `holding`, `after_trust`, `vel_*`, `guess_err_deg`, `c_err_deg`, `guard`, `p_r`, `g_wall`, `known_*` | A1 at least 95 % within 4.6 deg; A2 at most 0.5 deg over guess C; A3 at least 95 % with P_out sin e at most 1.2 N |
| C4 | the dose's, `p_h`, `f_d`, `holding`, `pos_*`, `vel_*`, `known_*` | at least 90 % within 1.2 N of 15 N while the robot fills, sliding and still |
| C2 | `force_*`, `known_*`, `vel_*`, in both settings; beside: `fade`, `stroke_on`, `stroke_*`, `guess_*` | rms push with help on at most 0.87 of help off |
| C3 | `holding`, `p_r`, `g_wall`; beside: `force_*`, `known_*`, `p_h`, `pos_*` | at least 5 N of robot press for at least half of the held time |

### 5.7 Where the outline and the file map are wrong or loose against the code

**PLAN_OUTLINE, sections 2 and 3.**
1. PO 133, "full help at 4 cm/s or more; partial from 1 to 4 cm/s; held under 1 cm/s": wrong. The stroke help is 0 up to 2 cm/s and partial to 4 (speed across the guess, SW 12-18). The press has no speed band. 1 cm/s, on abs(v), is where the guess stops updating (LW 150). The C1 line's own band is 5 cm/s.
2. PO 147, "help full (`help_k` = 1)": `help_k` is 1 with help off too and leaves out `g`, `end_ramp` and `g_wall`. Use H.
3. PO 152-153: add that trust needs 150 ms of motion, and that the mean is emptied when contact drops, not at a stop.
4. PO 154-155, "about 0.3 deg at 15 cm/s": an estimate from 12.5 N/s with the hand pressing, not physics for help on.
5. PO 157, "grows as 1/v_t below 4 cm/s": it grows as 1/v at every speed; 4 cm/s plays no part in the guess.
6. PO 159, "(part 2, CORR-80)": the line is J 12272-12274, CORR-77's check; CORR-80 is the override of its miss. Its slow band is under 5 cm/s, "held" is `holding` and `after_trust`, and it counts samples.
7. PO 163, "The paper's requirement": that sentence is of 14 November; the earlier records are MX 675 (no share) and J 12273. P_r goes up to 18 N, where 1.2 N is reached at 3.8 deg.
8. PO 175, "0.2 to 0.3 N low on average": 0.28 N for a sine stroke.
9. PO 179-180: "while the hand presses less than 15 N" is one lab scorer's reading of "while the robot fills"; a second, stricter one exists (5.3).
10. PO 185, "help_k x G phi F_h,t, at most 5 N": the cap comes before `help_k`; phi is on the speed across the guess.
11. PO 188-189, "about 0.80 on the up-and-down strip": 0.79 to 0.83, by how much of the press the robot carries.
12. PO 191, "at least 13 % less push where the help is full": 5c and check 3 say "for the same stroke", the whole stroke. Over whole sine strokes physics gives 15 %, not 17 %.
13. PO 206, the three ramps: right for the press. The stroke help has `help_k` and an on-off switch only (CT 387-389).
14. Three small ones. PO 105: the lab scorer took N from position and velocity, not from `fenv` along `known`. PO 107-108: a cut is a rising `guard` with `help_k` over 0 before it (`p_r` can be 0 with the help on). PO 485, "Written before the study (facts): the four machine lines": none was fixed for the study's rounds, the dose's is a proposal, and C3's is a check that never ran.

**FILE_MAP, section 4.**
1. `help_k` (FM 152): add "computed in help-off rounds too".
2. `guard` (FM 158): also 1 with help off and before trust, where nothing is cut; "touches the pipe" is `touch_used` and within 1 mm of the pipe's surface (CT 282-284, 305).
3. `fade` (FM 116): from the speed across the direction in use, in every row, also in the air.
4. `pull` (FM 120): along the separation normal while a hand-back runs (CT 364-366).
5. `p_r` (FM 124): after `g`, `help_k` and the end ramp; the hand-back's press is in `hand_back`.
6. `stroke_*` (FM 125): the 5 N cap is applied before `help_k`.
7. `hold_trusted` (FM 143): "slid" is any motion at 1 cm/s or more, also into the surface.
8. `hold_beta` (FM 144): 0 or 1 only; the fade never acts (LW 30-35).
9. `known_*` (FM 140): in every row, true only on the pipe. `c_*` (FM 145): a mean of 5.
10. FM 326, "What went out is `bias_*`": the row's `bias_*` is the force sent before that reading, and a change under 0.05 N is not sent.

### 5.8 Open points that only Ralph can decide

Where these stand in the plan: point 2 was decided by Ralph on 19 November (the plan's 13.1). Points 1, 3, 4 and 5 are in the plan's
13.3: the proposal stands unless he overrules it. The plan also has a sixth check, stability with twelve grips
(its 5.6), and "was the same job done" (its 5.7); both are described in the plan itself and have no recipe here.

1. **The dose's line.** The 80 % was a proposal for repeating rounds and was never agreed. Proposal: use it as the pass line, on "fully on" (H), per round, and say in the text that it was a proposal.
2. **C1's judge.** First proposal (18 November): A1 and A2 (the recorded check) and A3 (the stray push, with the check's 95 %) all judge. Changed on 19 November after the plan's review, and this is what the plan now proposes (5.2, 13.2): A3, the stray push, judges; A1 and A2 are scored and reported beside it with their lab record. Ralph decided this on 19 November, and changed it later the same day (the plan's 5.2 and 13.1): no single judge. A1 and A2 answer "is the guess accurate", A3 answers "did its error reach the hand", and the count of people in each of the four cells is the result. In all of these, the as-written set is used and the open-face set is printed beside (DE 44 is still open).
3. **C2's 13 %.** As written it is the raw rms push over whole strokes, predicted at 15 %, with N not the same in both settings. Proposal: judge it as written, and print the push per newton of contact and the full-help ratio beside.
4. **C3's line.** Check 1 was written for a display and 5 minutes and was never run. Proposal: use its number, 5 N for at least half of the held time, name the difference, and describe the motion kept without a tolerance (the 1 cm was advice for a moving gate).
5. **C4's rows.** "While the robot fills" has two lab readings. Proposal: help fully on and `p_h` at most 15 N judges (4a's own words); all held time is printed beside; N is taken with the damper term; a resting arm's miss low on the strip stays a miss.

**Short names.** In `analysis_20261105_build/`: CT `controller.py`, LW `law.py`, SF `safety.py`, SC `setup_scene.py`, LP `loop.py`, SCO `score.py`, RD `README.md`. SW `analysis_20261104/stroke_window_law.py`. TH `analysis_20261031/touch_heldout.py`. scene `analysis_20261020/feel_pipe_across.py`. SNE `surface_normal_estimator.py`. In `study/`: SE `settings.py`, RS `round_session.py`, EN `engine.py`. MX `CONTROLLER_MATRIX.md`. DE `DECISIONS.md`. J `lab_journal.md` (before line 12990). S2, S3 `thesis/sections/s2_task.tex`, `s3_controller.tex`. BB `thesis/BACKBONE.md`. V2 `analysis_20261106_design/council2/verdict2.md`. EC `EDGE_CASES_2026-11-10.md` (same folder). PO `PLAN_OUTLINE_2026-11-15.md`. FM `walkthrough/FILE_MAP.md`.
