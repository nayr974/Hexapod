"""Task 135 Part A's mutation audit: C1's focus and openness, C2's answering.

`bench/134/mutate_134.py`'s shape, with the lesson 134 paid for: EVERY ANCHOR IS
CHECKED FOR UNIQUENESS before the run, because `if my_factor <= 0.0: return`
appeared four times in one file and the mutant patched a function no test was
watching -- scoring a hole that was really an aiming error.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"moment": pathlib.Path("brain/src/brain/social/moment.py"),
     "bid": pathlib.Path("brain/src/brain/social/bid.py"),
     "rows": pathlib.Path("brain/src/brain/social/rows.py")}
SNAP = pathlib.Path(sys.argv[1])
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.135").write_text(OK[k])

TM = "tests/rules/test_social_moment.py"
TA = "tests/rules/test_social_answer.py"


def write(f: pathlib.Path, text: str) -> None:
    f.write_text(text)
    cache = f.parent / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob(f"{f.stem}.*.pyc"):
            pyc.unlink()
    stamp = time.time() + 2.0
    os.utime(f, (stamp, stamp))


def run(tf, test):
    return subprocess.run([".venv/bin/python", "-m", "pytest", f"{tf}::{test}",
                           "-p", "no:warnings", "-q"], capture_output=True, text=True)


M = [
 # ---- C1: focus --------------------------------------------------------
 ("a glance raises F (the plan's named mutant)", "moment",
  '    raise ValueError(f"not a reason F rises for: {reason!r}")',
  '    return max(0.0, min(1.0, float(f) + 0.3))',
  TM, "test_a_LOOK_in_silence_is_answered_with_a_glance_and_does_NOT_raise_F"),
 ("an answered bid SETS instead of adding", "moment",
  '        return max(0.0, min(1.0, float(f) + rows.FOCUS_ANSWERED_BID))',
  '        return 1.0',
  TM, "test_an_answered_bid_ADDS_where_being_addressed_SETS"),
 ("the decay is linear, not a half-life", "moment",
  '    return max(0.0, min(1.0, float(f) * math.pow(0.5, elapsed_s / float(half_life_s))))',
  '    return max(0.0, min(1.0, float(f) - elapsed_s / float(half_life_s) * 0.5))',
  TM, "test_a_conversation_leaves_FOLLOW_in_about_15s_and_EXPLORE_by_about_40s"),
 ("the band edges are swapped", "moment",
  '    if f >= rows.FOCUS_FOLLOW_F:\n        return rows.FOCUS_BAND_HIGH',
  '    if f >= rows.FOCUS_TRAILING_F:\n        return rows.FOCUS_BAND_HIGH',
  TM, "test_a_conversation_leaves_FOLLOW_in_about_15s_and_EXPLORE_by_about_40s"),
 ("social.focus is written per tick, not per edge", "moment",
  '            if was != now_band:',
  '            if True:',
  TM, "test_social_focus_is_written_on_a_BAND_EDGE_and_never_per_tick"),
 # ---- C1: openness and rest -------------------------------------------
 ("a withdrawal is outranked by focus", "moment",
  '    if withdrawn:\n        return rows.OPENNESS_WITHDRAWN',
  '    if withdrawn and best_f < rows.FOCUS_FOLLOW_F:\n        return rows.OPENNESS_WITHDRAWN',
  TM, "test_the_openness_table_is_driven_in_its_own_PRECEDENCE_ORDER"),
 # REPLACED 2026-10-02: the `absorbed` arm was REMOVED (interruptible is
 # telemetry; it agreed with itself 3 times in 19 on identical frames). The
 # mutant now attacks the removal itself -- putting the arm back must be caught,
 # because an unstable number driving a state is the fault that was fixed.
 ("interruptible drives the openness again", "moment",
  '    del interruptible                     # read for the row, not for the state\n'
  '    return rows.OPENNESS_AVAILABLE',
  '    if interruptible_reading(interruptible) == rows.INTERRUPTIBLE_OCCUPIED:\n'
  '        return rows.OPENNESS_ABSORBED\n    return rows.OPENNESS_AVAILABLE',
  TM, "test_interruptible_DOES_NOT_MOVE_THE_OPENNESS_at_any_value"),
 ("interruptible is thresholded instead of mapped", "moment",
  '        return rows.INTERRUPTIBLE_WORDS.get(value.strip().lower(),\n'
  '                                            rows.INTERRUPTIBLE_UNKNOWN)',
  '        return rows.INTERRUPTIBLE_FREE',
  TM, "test_interruptible_is_a_PASS_THROUGH_mapped_to_a_closed_vocabulary"),
 ("a bool is read as a number", "moment",
  '    if isinstance(value, bool):          # bools are ints; a bool is not a reading\n'
  '        return rows.INTERRUPTIBLE_UNKNOWN',
  '    if False:\n        return rows.INTERRUPTIBLE_UNKNOWN',
  TM, "test_interruptible_is_a_PASS_THROUGH_mapped_to_a_closed_vocabulary"),
 ("rest pushes a policy instead of nothing", "moment",
  '    if openness == rows.OPENNESS_RESTING or rest_factor <= 0.0:\n        return None',
  '    if False:\n        return None',
  TM, "test_rest_SCALES_the_glance_cadence_and_then_SILENCES_the_policy"),
 ("the rest cadence does not scale", "moment",
  '    return (low / rest_factor, high / rest_factor)',
  '    return (low, high)',
  TM, "test_rest_SCALES_the_glance_cadence_and_then_SILENCES_the_policy"),
 ("an absent rest scalar reads ASLEEP", "moment",
  '        if self._rest is None:\n            return 1.0',
  '        if self._rest is None:\n            return 0.0',
  TM, "test_the_rest_factor_comes_from_the_SCALAR_and_an_absent_one_reads_AWAKE"),
 # ---- C1: the reload ---------------------------------------------------
 ("the reload decays the level twice", "moment",
  '            self._focus[who] = (decay(float(f), stale),',
  '            self._focus[who] = (float(f),',
  TM, "test_a_restart_continues_the_DECAY_rather_than_restarting_it"),
 ("a restart extends the withdrawal", "moment",
  '            if isinstance(left, (int, float)) and float(left) - stale > 0:\n'
  '                self._withdrawn[str(who)] = now + float(left) - stale',
  '            if isinstance(left, (int, float)) and float(left) > 0:\n'
  '                self._withdrawn[str(who)] = now + float(left)',
  TM, "test_a_withdrawal_renders_AWAY_and_survives_a_RESTART_with_its_expiry"),
 ("the moment row is written every tick", "moment",
  '        if self._last_row is not None and _same_moment(self._last_row, row):',
  '        if False:',
  TM, "test_the_moment_row_is_written_on_change_and_its_clocks_do_not_count"),
 # ---- C2 ---------------------------------------------------------------
 ("an act is taken while speaking", "bid",
  '    if speaking or resting:\n        return False',
  '    if False:\n        return False',
  TA, "test_no_act_while_the_robot_is_SPEAKING"),
 ("the cooldown is ignored", "bid",
  '    return cooldown_left_s <= 0.0',
  '    return True',
  TA, "test_a_second_look_inside_the_cooldown_is_not_answered_again"),
 # The kind check moved OUT of `answerable` after this mutant scored a hole:
 # `rung_for` already refused every unmapped kind, so the two guards covered the
 # same ground. The mutant now attacks the ONE place that decides.
 ("an unknown opening kind is answered", "bid",
  '    if kind != rows.OPENING_ATTENTIVE:\n        return None',
  '    if False:\n        return None',
  TA, "test_a_kind_C2_does_not_answer_is_IGNORED_rather_than_answered"),
 ("a glance is sent even while already following", "bid",
  '    if policy_kind == "follow":\n        return None\n    return rows.RUNG_GLANCE',
  '    return rows.RUNG_GLANCE',
  TA, "test_a_glance_is_SKIPPED_when_the_head_is_already_following"),
 ("rung 1 fires on an unknown episode length", "bid",
  '    if episode_s is not None and episode_s >= rows.EPISODE_RUNG1_S:',
  '    if episode_s is None or episode_s >= rows.EPISODE_RUNG1_S:',
  TA, "test_an_episode_length_of_NONE_is_not_a_short_one"),
 # ANCHORED ON THE ANSWER PATH'S OWN NEIGHBOUR: task 136 D3 added `initiate`,
 # which repeats these two lines verbatim, and the harness's uniqueness check
 # REFUSED the old anchors rather than patching whichever came first -- 134's
 # lesson doing its job on the very next task.
 ("delivered is the decision, not the queued count", "bid",
  '            rung=rung, who=who, why=kind, opening=opening.get("event"),\n'
  '            delivered=queued > 0, clients=queued,',
  '            rung=rung, who=who, why=kind, opening=opening.get("event"),\n'
  '            delivered=True, clients=queued,',
  TA, "test_an_act_with_NO_ROBOT_CLIENT_is_undelivered_and_gets_no_outcome"),
 ("an undelivered act is scored anyway", "bid",
  '        if queued > 0:\n            self.delivered += 1\n'
  '            #: ONLY A DELIVERED ACT GETS AN OUTCOME',
  '        if True:\n            self.delivered += 1\n'
  '            #: ONLY A DELIVERED ACT GETS AN OUTCOME',
  TA, "test_an_act_with_NO_ROBOT_CLIENT_is_undelivered_and_gets_no_outcome"),
 ("an absent reading is scored NEGATIVE", "bid",
  '    if attentive_after is None:\n        return rows.OUTCOME_NEUTRAL',
  '    if attentive_after is None:\n        return rows.OUTCOME_NEGATIVE',
  TA, "test_a_person_who_LOOKED_AWAY_reads_negative_and_an_ABSENT_one_neutral"),
 ("the outcome is scored before its window closes", "bid",
  '        due = [(deadline, row) for deadline, row in self._pending if now >= deadline]',
  '        due = list(self._pending)',
  TA, "test_an_outcome_on_a_HELD_gaze_reads_positive_on_the_LEVEL"),
 ("the verdict vocabulary is open", "bid",
  '    if verdict not in rows.OUTCOME_VERDICTS:\n'
  '        raise ValueError(f"not a verdict: {verdict!r}")',
  '    if False:\n'
  '        raise ValueError(f"not a verdict: {verdict!r}")',
  TA, "test_the_outcome_goes_to_the_ANSWERED_posterior_and_never_a_pooled_one"),
 # ---- the loop ---------------------------------------------------------
 ("the hook fires on every state key", "moment",
  '        if key != rows.SCENE_STATE:\n            self.skipped += 1\n            return',
  '        if False:\n            self.skipped += 1\n            return',
  TM, "test_the_task_is_registered_on_state_and_a_LEDGER_append_does_not_fire_it"),
 ("the same opening is answered twice", "moment",
  '            if not isinstance(row_id, int) or row_id <= self._seen_opening_id:',
  '            if not isinstance(row_id, int):',
  TM, "test_the_task_answers_each_OPENING_exactly_once"),
]

#: UNIQUENESS FIRST (134's lesson): an anchor that matches twice patches whichever
#: came first, which is an aiming error that scores as a hole.
bad = [(n, w) for n, w, a, _b, _tf, _t in M if OK[w].count(a) != 1]
if bad:
    for name, which in bad:
        print(f"ANCHOR  {name}: not unique in {which} "
              f"({OK[which].count([m for m in M if m[0] == name][0][2])} matches)")
    sys.exit(2)

holes = broken = 0
for name, which, a, b, tf, test in M:
    r0 = run(tf, test)
    if r0.returncode != 0:
        print(f"BASELINE RED for {test}\n" +
              "\n".join(ln for ln in r0.stdout.splitlines()
                        if ln.startswith(("FAILED ", "ERROR "))))
        sys.exit(2)
    write(F[which], OK[which].replace(a, b, 1))
    r = run(tf, test)
    write(F[which], OK[which])
    print(("HOLE    " if r.returncode == 0 else "caught  ") + name)
    holes += r.returncode == 0

for k, f in F.items():
    write(f, OK[k])
    assert f.read_text() == (SNAP / f"{k}.135").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s), {broken} broken")
sys.exit(1 if holes or broken else 0)
