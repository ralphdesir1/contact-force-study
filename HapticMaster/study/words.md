<!--
Every word the experimenter says or does and every line the TV shows, one block per key.
Fields: source (required), say (spoken), do (an action for the experimenter), tv (shown on the TV or laptop screen).
A field may repeat: each repeat is one more line. A literal \n inside a line is a line break.
source: DRAFT means no approved wording exists yet; Ralph reads and changes these. Any other source names where the words
come from. The loader ignores this comment block.
"protocol 6.4" is that step of HapticMaster/protocol/SESSION_PROTOCOL.md, version 0.3 (11 November); its Appendix G names
the step for each key. A step's Say, Do and screen lines are copied as they stand, without the markdown marks, the list
numbers and the notes on who decided or how sure it is, such as "(Ralph, 9 November)". An If line of a step is copied
only into the key that is its case (stop.after_u, extra.round).
-->

## checks.start
source: protocol 4.0
do: During the rest of 3.6: double-click study/START_SESSION.bat, type the code, and check the order it shows against the session sheet.
do: The start checks. The program checks what it can and asks you about the rest; N when all are done:\n- the robot reachable and initialised, the force sensor zeroed (hands-off force under 0.1 N);\n- the Porti7 open, and the three pairs alive;\n- the sync board's signal arriving;\n- the pipe on the TV, and the tick heard from the laptop's speaker;\n- at least 15 GB free on the disk, and the laptop on mains power.
do: At the first participant code without an approved version (normally P01) only: approve the controller version and the study's numbers with Y (The session program).

## sit.down
source: protocol 4.1 to 4.3, 4.5, Appendix D
say: Thank you. Please come to the robot and sit on this chair. Please don't move the chair.
say: Hold the handle the way you would hold a tool. Sit up straight and let your elbow hang down by your side.
do: Move the chair to the participant's line: the right-handed or the left-handed line of Appendix D. The leads stay connected: they reach.
do: Adjust the seat height until:\n- the hand, at the pipe's middle, is at chest height (111 cm above the floor, fixed by the robot);\n- the upper arm hangs straight down, elbow low;\n- the hand is 10 to 15 cm above the elbow;\n- the forearm is neutral;\n- the feet rest on the foot ring.
do: To set the height quickly, stand the 1 m metal rod on the floor next to the elbow. The experimenter holds it and says up or down. Right is the elbow tip level with the top of the rod, or up to 4 cm below it: 96 to 100 cm, so the hand, fixed at 111 cm, is 11 to 15 cm above the elbow.
do: Stand the stool with its two marked legs on their white floor stickers: the leg with the red band at the back, away from the robot, and the leg with the white band at the front (4.4).
do: Measure numbers 1 to 3 of Appendix D, the chair settings.
do: 1 Chair line: right-handed or left-handed
do: 2 Chair position: the scale reading at the chair's centre column
do: 3 Seat height: floor to the top of the seat
do: Write down: Those three. They are part of the session's set-up.

## sit.stop_rule
source: protocol 4.7
say: If you notice in the first 20 seconds that you started wrong, say wait, and we start a new one. If you want to stop, say stop, and I stop the robot.

## feel.intro
source: protocol 5.0
say: Move the tool over the pipe and feel its shape: the top, the bottom and both ends. Press Space with your other hand to start. After a minute the screen says stop. Then lift the tool off the pipe, and keep holding the handle.
do: The TV says "Pull the handle toward you, in front of the pipe. The pipe switches on by itself: two beeps." Then it shows the bare pipe, with no paint and no strips, and the line "Feel the pipe: the top, the bottom and both ends." The count-in, then 60 s with no beat, no warnings and a timer. Then 10 s of rest. No question.

## feel.round
source: protocol 5.0
tv: Feel the pipe: the top, the bottom and both ends.

## learn.intro
source: protocol 5.1
say: You are going to sand paint off a pipe. There is no real pipe: the robot lets you feel it through the handle.
say: On the screen you see the pipe with a painted strip and a white mark at each end. Sand the strip from one mark to the other, one stroke for each tick you hear. Three ticks count you in first. After a while a second strip lights up that goes up and down over the pipe. Sand that one the same way.
say: The paint only comes off when you press right: about 15 newtons, about the weight of a full one-and-a-half litre bottle. Under 12 or over 18, the screen says press harder or press lighter.
say: Each round takes one minute. The bar at the bottom shows the time. You start a round by pressing Space with your other hand. When the time is up, the screen says stop. Then lift the tool off the pipe, and keep holding the handle.
say: In the next two rounds the screen also shows your press as a number, so you can learn what 15 feels like. Later rounds don't.
tv: Sand the strip, end to end, on the beat.

## round.words
source: protocol 6.4, 5.1
tv: Sand the strip, end to end, on the beat.

## round.hold_handle
source: protocol 6.4
tv: Pull the handle toward you,\nin front of the pipe.\nThe pipe switches on by itself: two beeps.

## round.to_start
source: protocol 6.4
tv: Put the tool on the start mark. Press Space when you are ready.

## round.lift
source: protocol 6.4
tv: Stop. Lift the tool off the pipe.

## round.silent
source: protocol 6.5
do: Stay silent. Watch the laptop: the contact force, the hand's own press, the robot's press, help on or off, the guess's error and the referee's trips, the shake reading, readings per second, and a dot per muscle (alive or flat). Keep a hand near U and the E-stop, with the participant in the corner of the eye.

## round.helps
source: protocol 6.9, 6.10 (O40)
say: This round: the robot helps
tv: This round: the robot helps

## round.no_help
source: protocol 6.9, 6.10 (O40)
say: This round: no help
tv: This round: no help

## remind.hold
source: protocol Appendix E
say: Keep holding the handle until the round ends.

## first.intro
source: protocol 5.4
say: Two more rounds of the same job.
do: Say nothing about the help. The screen shows no help line. The first round runs with help off, the second with help on.

## first.ask_change
source: protocol 5.4
say: Did anything change?
do: Listen. Write their answer on the session sheet: yes, no or not sure, and what they say changed.

## teach.sentence
source: protocol 5.5
say: The robot can press for you. Try it before you press Space: put the tool on the pipe and make a short stroke. Feel the robot take over the press. Then you can just hold the handle, relax your hand and guide the tool along the strip. Lift the tool off, put it back, stroke again: it does it again.
do: Two rounds with help on.

## main.intro
source: protocol 5.6
say: Now the main part: four groups of two rounds, the same job as before. At the start of each group the screen tells you whether the robot helps.
say: After each round the screen asks one quick question: how hard did your arm and shoulder work, from 0 to 10? After each group it asks six more about how that group felt. Move the marker with the A and D keys and press Enter. There are no right or wrong answers.

## question.effort
source: protocol 6.6
tv: How hard did your arm and shoulder work in this round?
tv: 0: no effort at all
tv: 10: the hardest you can

## question.keys
source: protocol 5.6
tv: Move the marker with the A and D keys and press Enter.

## tlx.mental
source: protocol 6.7
tv: Mental Demand
tv: How mentally demanding was the task?
tv: Very Low|Very High

## tlx.physical
source: protocol 6.7
tv: Physical Demand
tv: How physically demanding was the task?
tv: Very Low|Very High

## tlx.temporal
source: protocol 6.7
tv: Temporal Demand
tv: How hurried or rushed was the pace of the task?
tv: Very Low|Very High

## tlx.performance
source: protocol 6.7
tv: Performance
tv: How successful were you in accomplishing what you were asked to do?
tv: Perfect|Failure

## tlx.effort
source: protocol 6.7
tv: Effort
tv: How hard did you have to work to accomplish your level of performance?
tv: Very Low|Very High

## tlx.frustration
source: protocol 6.7
tv: Frustration
tv: How insecure, discouraged, irritated, stressed, and annoyed were you?
tv: Very Low|Very High

## rest
source: protocol 6.6, 6.4
tv: Rest. {s} s left.

## group.on
source: protocol 6.2
say: This group: the robot helps.
tv: This group: the robot helps

## group.off
source: protocol 6.2
say: This group: no help.
tv: This group: no help

## group.posture
source: protocol 6.2
do: The stool's feet against the stickers; posture as in 4.2, with the rod.

## group.ready
source: protocol 6.2
say: Ready for the next group?
do: Start only on a yes.

## break.say
source: protocol 6.8
say: You have a break now. You can stand up, walk around, sit on the other chair, look at the lab or use your phone. The next group takes about four minutes, then you get another break.
do: N goes on to the next step while they rest.

## break.last
source: protocol 6.8
say: You have a break now. You can stand up, walk around, sit on the other chair, look at the lab or use your phone. Two more parts are left, about fifteen minutes in all.
do: N goes on to the next step while they rest.

## zero.check
source: protocol 6.8
do: After group 2, during the break, the zero check. With nobody touching the handle, Y on the laptop reads the hands-off force. Under 0.1 N: N goes on. Over 0.1 N: zero again in the web interface (S2, item 2), then Y again. The zero drifted about 0.07 N in 13 minutes on 24 September.

## weight.intro
source: protocol 6.9
say: Now the tool gets heavier, like a real tool of two and a half kilos. After the two beeps the weight comes on within a second, so hold the handle firmly the whole time, also when you lift the tool off. First one short warm-up round, then four rounds like before.
do: A warm-up round of 30 s with help off, recorded and not analysed.
do: Four rounds of 60 s in the main part's order (6.1), each followed by the 0 to 10 question and 30 s of rest. No TLX.

## weight.remind
source: Ralph, 12 November, at the lab: the laptop says these before each round with the tool weight (the weight block and, from 12 November evening, the free job's first pair), after its help line, so they are never forgotten (lab test 10: a still, relaxed tool on the mark can slip off; protocol 6.9 does not have them yet)
say: Hold the handle before the two beeps.
say: Press Space soon after the tool is on the mark.

## weight.skipped
source: protocol 6.9
do: It runs only after the lab's let-go test with the weight (test 10) has passed: until Ralph switches it on in study/settings.py, the program skips the block and logs that.

## free.intro
source: protocol 6.10
say: Last part, four rounds. The screen shows a painted patch. Clean it your own way: any strokes, any speed. There is no beat. A round ends when the patch is clean, or when the time is up. The first two rounds are with the heavy tool, the last two with the light one. After each round the screen asks the same six questions as after each group.
do: Four rounds: two with the tool weight, then two without; in each pair one with help off and one with help on, in the order of Appendix C. Each round: the count-in, then no beat; the patch from θ = -35° to +35°, 30 cm wide; the warnings as in 6.4. The TV line: "Clean the patch, any way you like." A round ends at 90 % clean, when the TV says "Clean. Lift the tool off the pipe.", or 100 s after the first count-in tick (94 s of cleaning). Then the six TLX questions (6.7), with no rest before them: they are the rest.

## free.light
source: protocol 6.10
say: Now the tool is light again, for the last two rounds.

## free.intro_two
source: protocol 6.10, when the weight block is skipped
say: Last part, two rounds. The screen shows a painted patch. Clean it your own way: any strokes, any speed. There is no beat. A round ends when the patch is clean, or when the time is up. After each round the screen asks the same six questions as after each group.
do: Two rounds, one with help off and one with help on, in the order of Appendix C, without the tool weight. Each round as in 6.10, then the six TLX questions (6.7), with no rest before them.

## free.round
source: protocol 6.10
tv: Clean the patch, any way you like.

## free.done
source: protocol 6.10
tv: Clean. Lift the tool off the pipe.

## end.chat
source: protocol 7.1
say: How did that go for you? Was anything strange or hard?
do: Listen. Nothing is written down. N shows the words of 7.2; after them N ends the session, and the program writes SUMMARY.md in the session folder, for the session sheet and the journal (8.3). Then to the prep table.

## end.done
source: protocol 7.2
say: That was the last one, thank you. I'll take the electrodes off now. It feels like taking off a plaster.

## warn.press_harder
source: protocol 6.4, 5.3
tv: Press harder

## warn.press_lighter
source: protocol 6.4, 5.3
tv: Press lighter

## warn.back_to_strip
source: protocol 6.4, 5.3
tv: Back to the strip

## warn.tool_back_on
source: protocol 6.4, 5.3
tv: Put the tool back on the strip

## tv.number
source: protocol 6.4, 5.3
tv: contact {n} N

## tv.timer
source: protocol 6.4, 5.3
tv: {s} of {total} s

## tv.please_wait
source: protocol The session program
tv: Please wait

## tv.pause
source: protocol The session program
tv: Short pause. Please wait.

## stop.after_u
source: protocol 6.6
say: Are you all right?
do: Stopped. Check the person. Then choose: R repeat (the usual), P pause, Q end the session, or H help off for this person from here on (Y confirms; their remaining help-on rounds run with help off, labelled).

## extra.round
source: protocol 5.5
say: One more practice round, the same as before.
do: Someone needs more practice: X adds one extra round of this kind, recorded and not analysed.
