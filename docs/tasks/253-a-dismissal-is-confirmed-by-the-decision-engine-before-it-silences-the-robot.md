# 253: a dismissal is confirmed by the decision engine before it silences the robot

Box: **gx10-2** (`brain/decision/questions.py`, `brain/social/addressing.py`, `mind/route.py`'s `TOLD_SILENT_RE`); **gx10-1** publishes and reads. Author: the planning session, 2026-10-22 17:03Z, on Ryan's answer to RYAN-DECISIONS 98 (verbatim: "add 'I'm busy', but I'm worried these words / phrases will get caught out of turn. Can we use the decision engine to decide if the given sentance is telling the robot to silence?"). Serves **`docs/architecture/personality.md` section 3.3** (answering; a dismissal withdraws the robot) and section 2.5 (hearing), and section 14's rule. Third person. Order on gx10-2: after 244, before 252.

## What Ryan ruled

RULED 2026-10-22 17:15Z (Ryan, verbatim: "let's make it not 15 minutes, let's make it 30 minutes"): the withdrawal is THIRTY minutes, `Moment.withdraw(who, for_s=1800)`; 228 step 1's 900 s is changed to 1,800 s in this landing, as one constant with its test, and every '15 minutes' below reads 30.

A phrase match alone no longer buys 15 minutes of silence. The phrase list (`TOLD_SILENT_RE`, the live seven plus "I'm busy") is the CANDIDATE trigger: a sentence that matches is put to the decision engine with the question "is this person telling the robot to be quiet or leave them alone?", and only a confirmed answer at or above its floor takes `Moment.withdraw(who, for_s=1800)` (thirty minutes, Ryan's word above; the 900 first written here was the planning session's error). An unconfirmed or `unclear` candidate withdraws nothing and writes a row saying so, so "stop the music" and "I'm busy tomorrow, remind me" stop costing a quarter of an hour. The model is asked only on a candidate, so the cost is bounded by the phrase rate, not the turn rate.

## Steps

0. **Re-read the premises** (the one reader of `TOLD_SILENT_RE` that withdraws, `addressing.py:265-267` after 228 step 1, and `route_effects.py:432`'s older reader of the same regex, which must agree or be named as a second path; how 158's `Question` is asked and consumed, `questions.py:98-146`, the floors in `DEFAULT_MIN_P`, the `consume` asymmetry written as data; the decision engine's reproducibility record for closed vocabularies (results 132 and 138: a cannot-tell value clears an agreement rule by arithmetic, so the rule has two clauses). Record what does not reproduce.

1. **The question**: a new `Question` beside `ADDRESSED`, closed vocabulary (`dismissal`, `not_dismissal`, `unclear`), its floor in `DEFAULT_MIN_P` (0.9, read from the env like the others), its instructions naming the robot and the person; the consuming side written as DATA (only `dismissal` can withdraw; `unclear` and `not_dismissal` withdraw nothing), the one-sidedness asserted as a set.

2. **The wiring**: the phrase match becomes `candidate`; a candidate asks the question; `dismissal` at the floor takes the withdrawal 228 step 1 wired; any other outcome, a timeout or an unreachable engine takes NOTHING and writes a `social.dismissal` row (candidate yes, verdict, p, ms, the utterance's LENGTH never its text, the matched phrase as its index in the list). "I'm busy" joins the list. The 2026-10-13 shape: a decision's own numbers on its row.

3. **The reproducibility arm before the floor is trusted** (the 2026-10-02 rule): twenty constructed sentences, ten dismissals aimed at the robot and ten false friends containing the phrases ("stop the music", "quiet please, the baby's asleep", "I'm busy Thursday"), each asked twice; the pre-registered rule has two clauses, raw agreement and agreement given an informative first answer; a kind that fails it is telemetry and the withdrawal falls back to candidate-only with the row saying so. Written in results 253 BEFORE the run.

4. **Tests**: the question's consumption driven with each option and with `None` (engine down); a reverse-apply showing the pre-fix regex alone withdrawing on "stop the music"; the row built by calling the writer.

5. **The read** (gx10-1, after the publish): the first week's `social.dismissal` rows, candidates against confirmations against withdrawals, with his false friends counted by index; put to Ryan with the phrase list as it then stands.

## Acceptance

Results 253; receipt LIGHT by the classifier (brain, mind), announced to gx10-1. The 3.3 row annotated; RYAN-DECISIONS 98 points here.

STEP 0 AND RULING 2026-10-22 17:22Z (gx10-2's premise; the planning session's ruling): `TOLD_SILENT_RE` has THREE live readers, not two: `addressing.py:265` (the dismissal that withdraws, the one 253 gates), `route_effects.py:432` `capture_told_silent` (a GLOBAL damper stamp, ungated, behavioural) and `decide.py:683` (158's sibling flag, observational). Widening the shared regex would land "I'm busy" on the ungated damper, Ryan's own worry at a site the confirmation cannot see. RULED: one tuple `TOLD_SILENT_PHRASES` (the live seven) in `mind/route.py`; `TOLD_SILENT_RE` built from it unchanged, so the damper and the flag keep their behaviour byte for byte; `DISMISSAL_CANDIDATE_RE` built from the tuple plus "I'm busy", read only by `addressing.py` as the candidate behind the Question. The global damper does not take the confirmation in 253 (a model call in the mind loop is its own brief if Ryan's worry reaches it); results 253 records the three readers and the fork. `WITHDRAW_S` 900.0 to 1800.0 as one constant with its test.
