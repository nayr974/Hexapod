"""The `social` ledger rows' names, one constant per name, shared by writer and reader.

CLAUDE.md: "a reader and a writer share the key as one constant, never as two
strings." Every row here is written under `source = SOURCE` (migration 0018)
and carries kinds, rungs, times and target keys, never words
(`docs/architecture/social-autonomy-design.md`, 3.9).
"""

from __future__ import annotations

import math
import sys

from mind import receptivity as _receptivity

from .. import row_keys as _row_keys

#: The ledger source (migration 0018). Kept out of recall's `LEDGER_SOURCES`.
SOURCE = "social"

#: TASK 142 PART 0: PERCEPTION'S ledger source, which this module READS and
#: never writes -- `moment.MomentTask` drains `person.key_migrated` rows so a
#: focus level follows him across a re-key.
#:
#: **A DELIBERATE DUPLICATE** of `brain/mind_loop/presence.py`'s `SOURCE`, held
#: equal by a test, and the same arrangement `turn/states.py`'s `SOCIAL_SOURCE`
#: has with this module's `SOURCE` above and for the same reason: importing
#: `mind_loop.presence` from `social/` to read one string would pull the whole
#: wake consumer in behind it. One of the two has to carry the word; the test is
#: what keeps them from drifting.
PERCEPTION_SOURCE = "perception"

#: A1: the gaze policy changed. Keys: `event`, `policy`, `from`, and `who`,
#: `dwell_s`, `ttl_s` when the policy carries them (`gaze_policy.describe`).
GAZE_POLICY = "social.gaze_policy"

#: TASK 242: THE QUANTITY EVERY GAZE DECISION READS, ON THE DECISION'S OWN ROW.
#:
#: `best_f` goes to `openness_for` and to `render` and decided every one of
#: these rows, and it appeared on NONE of them (0 of 16,582 on gx10-1,
#: 2026-10-20) -- so an exchange in which the head followed the wrong person
#: for a quarter of its length could be read only by reconstructing the
#: decider's input from other rows. That is the 2026-10-14 `rest_factor`
#: shape, where a local that decides was `getattr`-ed to a safe default and
#: read 0 for ever with nothing on any row to contradict it: a local that
#: decides is written on the decision's row or it cannot be measured.
#:
#: `best_who` is a ROSTER KEY, which `scene.py:person`'s own rule admits on a
#: `social` row ("`who` is the roster key as `room_now` already carries it
#: ... the design's rule is that `social` rows carry no WORDS, which a roster
#: key is not"), and this row already carried `who` from `describe()`.
#: `best_band` is the DISCRETE thing every consumer acts on (`render` reads
#: `band(best_f)`, not `best_f`), on the row beside the continuous value for
#: `MOMENT_FOCUS_KEYS`' own reason. `present_n` is a SIZE and never the keys:
#: the brief asks for the size of `present`, and 124 keys standing for one man
#: is exactly the reading that needs a denominator rather than a list.
GAZE_POLICY_BEST_WHO = "best_who"
GAZE_POLICY_BEST_F = "best_f"
GAZE_POLICY_BEST_BAND = "best_band"
GAZE_POLICY_PRESENT_N = "present_n"

#: The keys a `GAZE_POLICY` row may carry, for the round-trip test.
#:
#: **`bearing_deg` WAS UNDECLARED FROM TASK 226 UNTIL 242, AND THE ARM COULD
#: NOT SEE IT.** `Brain._gaze_aside_row` writes `bearing_deg` on every aside
#: row and this set never held it; the round-trip arm
#: (`test_social_gaze_policy.py:474`) is a CONTAINMENT (`<=`) and drives only
#: `_gaze_policy_row`, never the aside writer, so an undeclared key on a row
#: kind the arm does not produce is invisible in both directions. Equality
#: cannot be used here (the two writers carry different subsets by design), so
#: 242 adds the arm that drives the aside writer instead -- the declaration is
#: only as good as the row shapes something actually builds.
#: BRIEF 378: the aside row is written at the aside's END and says where the
#: head was sent back to (`return_deg`, null when there was nothing to return
#: to or a policy change cut it off) and whether the conversation flag was open
#: when it began (`conversation`).
GAZE_ASIDE_RETURN_DEG = "return_deg"
GAZE_ASIDE_CONVERSATION = "conversation"

GAZE_POLICY_KEYS = frozenset({
    "event", "policy", "from", "who", "dwell_s", "ttl_s", "bearing_deg",
    #: BRIEF 452 (6): an object glance's label (never its bearing).
    "label",
    GAZE_ASIDE_RETURN_DEG, GAZE_ASIDE_CONVERSATION,
    GAZE_POLICY_BEST_WHO, GAZE_POLICY_BEST_F, GAZE_POLICY_BEST_BAND,
    GAZE_POLICY_PRESENT_N,
})

# ------------------------------------------------------------------ task 131
# B1: the scene and its openings. Design 3.2, with the feed corrected against
# the code on 2026-10-02 (the hook is `(table, key)` on table `state`, and it
# can fire off the loop -- see `scene.py`'s header).

#: `state.social.scene`: the scene as the brain last computed it. Written on
#: CHANGE, not on every `room_now`, so the row's `ts` is when the scene moved
#: and not when perception last wrote.
SCENE_STATE = "social.scene"

#: **THE SESSION THE SCENE IS ABOUT** (task 220, on gx10-1's live reading of
#: 2026-10-17 21:10Z). The scene models ONE conversation -- the robot's with the
#: room -- and that conversation is session `reachy`. Both of the clauses that
#: read a per-session quantity take this: the quiet window
#: (`SceneTask._since_last_turn_end`) and the run count
#: (`SceneTask._runs_in_flight`).
#:
#: It is named here rather than defaulted per reader because the SELF-FEED it
#: stops needed both: the inner life's own pass runs in `reachy-iv`, and its
#: wake turn is a `role='user'` row (`source IS NULL`, the unlabelled internal
#: path) that fed the faculty its own false-to-true edge three times in 8 min
#: 29 s. A source filter alone leaves it, because that row's source is NULL and
#: NULL is also a person on an unrecognised channel; the session is what says
#: the row belongs to a conversation the scene is not about.
SCENE_SESSION = "reachy"

#: The two fields task 132's gist fold fills (B1.1). Named constants and not
#: literals because three places key on them now -- this set, the row builder,
#: and the reader that takes the previous scene's activity up at a restart -- and
#: they are deliberately the SAME WORDS as perception's `GIST_ACTIVITY` /
#: `GIST_INTERRUPTIBLE`, since the scene carries the fold's value unchanged.
SCENE_ACTIVITY = "activity"
SCENE_INTERRUPTIBLE = "interruptible"

#: The scene row's keys. Everything, because each is one of the questions the
#: row exists to answer. `activity`/`interruptible` were present-and-unknown from
#: B1 until task 132 put them on the gist's fold and B1.1 filled them from it --
#: present rather than absent all along, because a field that appears later is a
#: parser surprise and a reader cannot tell "not computed" from "not carried".
SCENE_KEYS = frozenset({
    "event", "ts", "people", "conversation", SCENE_ACTIVITY, SCENE_INTERRUPTIBLE,
})

#: One person in the scene. `identity` is the CLASS (named / anon / stranger),
#: never the name; `who` carries the roster key, which for a named person is
#: `id:<name>` and is the one place a name appears, as `room_now` already has it.
SCENE_PERSON_KEYS = frozenset({
    "who", "identity", "since", "bearing_deg", "attentive",
    "attentive_since", "absence_before_s",
})

#: The conversation half. `ended` is the conjunction below; the three before it
#: are the readings it is built from, kept on the row so a reader can see WHY
#: `ended` is what it is without re-deriving it from four sources.
SCENE_CONVERSATION_KEYS = frozenset({
    "state", "ended", "runs_in_flight", "speaking", "onset_busy",
    "since_last_turn_end_s", "muted",
    #: BRIEF 387: the onset under way was ruled overheard (not his turn).
    "onset_overheard",
})

#: The identity classes, closed. A fourth is a fourth constant here.
IDENTITY_NAMED = "named"
IDENTITY_ANON = "anon"
IDENTITY_STRANGER = "stranger"
IDENTITY_CLASSES: tuple[str, ...] = (IDENTITY_NAMED, IDENTITY_ANON, IDENTITY_STRANGER)

#: The conversation states, closed.
CONVERSATION_IDLE = "idle"
CONVERSATION_SPEAKING = "speaking"
CONVERSATION_TO_ROBOT = "to_robot"
CONVERSATION_TO_ROOM = "to_room"
CONVERSATION_STATES: tuple[str, ...] = (
    CONVERSATION_IDLE, CONVERSATION_SPEAKING, CONVERSATION_TO_ROBOT,
    CONVERSATION_TO_ROOM,
)
#: TASK 156 (b): the states that count as A CONVERSATION IN PROGRESS, derived from
#: the closed set rather than typed, so a fifth state is active-by-default and a
#: reader cannot disagree with the vocabulary. The brief's wording is
#: `conversation.state != idle` and this is that, spelled once.
#:
#: **`CONVERSATION_TO_ROOM` HAS NO WRITER.** `scene.conversation_block` can only
#: ever produce three of these four -- `speaking`, `to_robot` or `idle` -- so any
#: reader branching on `to_room` is dead today. It is kept in the vocabulary
#: deliberately (a fourth state is a fourth constant here) and
#: `test_the_conversation_states_REACHABLE_BY_THE_WRITER_are_exactly_three` pins the
#: reachable set, so the day it gains a writer the pin reds and somebody decides
#: whether a conversation in the ROOM should flatten the robot's facing channel --
#: rather than it becoming active by this derivation with nobody choosing.
CONVERSATION_ACTIVE_STATES: frozenset[str] = (
    frozenset(CONVERSATION_STATES) - {CONVERSATION_IDLE})

#: `social.opening` ledger rows: a moment at which the robot COULD act. The
#: scene writes them and `MomentTask` answers each one and asks the gate at it.
OPENING = "social.opening"

#: The opening kinds, CLOSED. A departure is not one.
OPENING_ATTENTIVE = "attentive_episode"
OPENING_ARRIVAL = "arrival"
OPENING_PAUSE_AFTER_SPEECH = "pause_after_speech"
OPENING_AMBIENT_GATE = "ambient_gate"
#: TASK 131 B1.1, added once task 132 put the enum on the gist's fold: design
#: 3.2's "a finished activity". It fires on a CONFIRMED change of the enum --
#: perception has already required two consecutive gists to agree, so this
#: consumer adds no second hold and says so, where the attentive opening had to
#: add one because the raw flip had none.
OPENING_ACTIVITY_CHANGE = "activity_change"
#: BRIEF 455 (4): a present person's focus band crossing into `silent` with no
#: turn in flight -- an EDGE on his state, never a clock (personality.md:40-42).
OPENING_QUIET_SETTLED = "quiet_settled"
#: BRIEF 458 (3): the subconscious had a thought strong enough to ask the gate
#: NOW (strength 7 or more, or any `connect`; `mind.attention.opens_now`),
#: written by `brain.mind_loop.subconscious`. A FULL occasion; the bid rides
#: the attention or connect candidate, never this opening's own answer
#: (`bid.rung_for` is None for it).
OPENING_NOTICED = "noticed"
OPENING_KINDS: tuple[str, ...] = (
    OPENING_ATTENTIVE, OPENING_ARRIVAL, OPENING_PAUSE_AFTER_SPEECH,
    OPENING_AMBIENT_GATE, OPENING_ACTIVITY_CHANGE, OPENING_QUIET_SETTLED,
    OPENING_NOTICED,
)
#: BRIEF 455 (3): the openings at which the gate offers only the glance and
#: emotion rungs. The robot answering overheard speech waits for the complete
#: stack (Ryan's standing word), and a pause is his to fill first.
WORDLESS_OPENINGS: frozenset[str] = frozenset({OPENING_AMBIENT_GATE,
                                               OPENING_PAUSE_AFTER_SPEECH})
#: BRIEF 455 (2): his turn ended this long ago with the robot silent, no onset
#: and no run in flight -- the pause, once per turn.
PAUSE_AFTER_SPEECH_S = 5.0
#: BRIEF 452 (2): the arrival opening is written once per key per this long,
#: perception's own re-greet window (`perception.people.REGREET_AFTER_SECONDS`)
#: MIRRORED here because the brain never imports perception, and held equal by
#: `tests/rules/test_452_the_room_gets_a_wordless_answer.py`.
ARRIVAL_REGREET_S = 300.0
#: BRIEF 452 (3): the `why` of the glance a sub-band scene arming gets.
WHY_SCENE_ARM = "scene_arm"
#: BRIEF 452 RULING (8): the `why` of the one emotion a track start gets.
WHY_MUSIC_START = "music_start"

# ---- the windows the detectors measure over. NOT env knobs (brief 131's
# ruling, 2026-10-02): a knob here would be a second place to look when the
# opening rate is wrong, and the rate is the thing being measured.

#: **CORRECTED 2026-10-03 (133 A.2, results 130 s5.7): the ~100 is the RE-ADMISSION
#: LOOP'S figure, not attention's.** Three samples, gx10-1's: a1a2 101 enters / 211
#: flips in 2 h (2.09 per enter), a quiet present hour 6 / 15 (2.50), a second present
#: hour 62 / 117 (1.89). Per HOUR spans 15 to 117 and tracks the enter rate (6 to 62 an
#: hour); per ENTER spans only 1.89 to 2.50, so per-enter is the quantity that survives
#: and an hourly rate is not a design constant. **The reasoning below holds whatever the
#: rate is**: the rule is to read the opening ROW and never the raw flip, which is true
#: at 117 an hour and at 15.
#: TASK 130 s1 MEASURED THE RAW FLIP AND IT IS NOT ATTENTION. On a seated Ryan
#: `person.attentive_flip` fires about 100 times per PRESENT HOUR, dwell median
#: 13.9 s, p25 6.6 s -- so the raw flip is head-pose jitter as much as looking,
#: and nothing consumed it. Ruled: the row stays telemetry and **the hold lives
#: here, in the consumer**. An opening needs the look to have been ABSENT this
#: long first:
ATTENTIVE_AWAY_S = 10.0
#: ...and then HELD this long. Without this, a 6.6 s p25 jitter spike is an
#: "opening" a hundred times an hour.
ATTENTIVE_HELD_S = 5.0

#: `ended`: how long after the last turn's end the conversation is over. The
#: other three clauses are instantaneous readings; this is the only window.
#:
#: **AND THE TURN IS HIS** (task 220). A conversation is an exchange with a
#: PERSON: the robot's own greetings and remarks are `role='user'` rows too
#: (migration 0020, task 163) and they neither begin a conversation nor end
#: one, so the window is measured from the newest turn carrying
#: `row_keys.HIS_TURN_SOURCES` and never from the newest `role='user'` row.
#: Measured from any row, every autonomous utterance opened a conversation of
#: nobody's and closed it this many seconds later.
ENDED_QUIET_S = 25.0

#: An ambient gate row is an opening only if the room has been quiet this long,
#: and the next two inside this window are suppressed -- the gate fires on its
#: own cadence and three openings in a minute would be the detector counting the
#: gate rather than the room.
#: BRIEF 487 (3): PRESSURE (class a), and 486's KEPT was wrong: an opening is
#: answered with a glance (`bid.py`: "one place decides how often the room's
#: talk is worth a look"), so the window refused that look. Now the HALF-LIFE:
#: the last opening leaves `AMBIENT_W` halving every `AMBIENT_QUIET_S`, and a
#: gate row is an opening while its want clears it -- `AMBIENT_WANT` for room
#: talk (alone, the old five minutes), `AMBIENT_ID_WANT` when a roster key
#: spoke (2 * 2^(-t/300) <= 1.5 at about 125 s). Still the room, not the gate:
#: the gate's own cadence (seconds) never clears 2.0 down to either want.
AMBIENT_QUIET_S = 300.0
AMBIENT_W = 2.0
AMBIENT_WANT = 1.0
AMBIENT_ID_WANT = 1.5
AMBIENT_SUPPRESS_N = 2

#: TASK 131 B1.1: the activity-change opening's window, which is a CADENCE and
#: not a hold. The gist runs every 60 s and the confirm needs two of them to
#: agree, so a change the scene sees is already at least one cadence old and at
#: most two -- design 3.2 states that lag is fine for a STATE. The number is on
#: the row as `window_s` so a reader of the opening knows how stale the evidence
#: behind it can be, and it is perception's cadence restated here rather than a
#: threshold this side enforces: there is nothing for this consumer to hold.
ACTIVITY_CADENCE_S = 60.0

#: What the scene publishes when it has no reading. ONE word for three different
#: silences -- the knob is off, the fold is absent or too old, the row carries no
#: such key -- because a consumer's decision is the same for all three (do not
#: act on the activity) and the three are told apart by the FOLD, which is on
#: `state.room_now` beside the scene and not something this row should restate.
UNKNOWN = "unknown"

#: An opening row's keys. `detector` names the clause that fired so a census can
#: group by it; `window_s` is the window the clause measured over. NO WORDS and
#: no bearing beyond `room_now`'s, per design 3.9 -- the row-keys test asserts
#: this set, which is what keeps a text field from arriving later.
OPENING_KEYS = frozenset({
    "event", "ts", "kind", "strength", "detector", "window_s", "who",
})

# =====================================================================
# TASK 135 PART A: C1's openness and focus, C2's answering
# =====================================================================
#
# C1 holds three things and persists them in one row: the OPENNESS (what the
# robot's body is saying), the FOCUS per present person (how engaged it is with
# each), and the bookkeeping C2 and D need (episodes, cooldowns, the boredom
# clock). C2 turns a person's bid into an ACT at rung 0 or 1 and scores it.
#
# NOTHING HERE SPEAKS. The acts are a glance and an antenna emotion; speech is
# D3's and is not in this task.

#: The five openness states, CLOSED (design 3.3). `resting` is one of them
#: rather than a separate flag, because the body is already continuous in rest
#: depth and a second boolean would be a second truth about the same thing.
OPENNESS_AVAILABLE = "available"
OPENNESS_ENGAGED = "engaged"
OPENNESS_ABSORBED = "absorbed"
OPENNESS_WITHDRAWN = "withdrawn"
OPENNESS_RESTING = "resting"
OPENNESS_STATES: tuple[str, ...] = (
    OPENNESS_AVAILABLE, OPENNESS_ENGAGED, OPENNESS_ABSORBED,
    OPENNESS_WITHDRAWN, OPENNESS_RESTING,
)

#: `state.social.moment`: everything C1 holds, written ON CHANGE and loaded at
#: boot. One row and not five, because the five are read together on every
#: decision and a reader that had to join them could see a focus from one tick
#: beside an openness from another.
#: `social.pressure_ceiling`: written when the pressure dict's SAFETY ceiling fires
#: (task 139.2b). Counts and ages, never a want's key: the keys are slugs but there are a
#: thousand of them and a row that listed them would be a census wearing a warning's name.
#: It exists because 139.2's silent 32-cap starved 85 % of gx10-1's wants and nothing said
#: so; a bound that acts without a row is the same fault in a larger size.
#: `social.initiate`: **ONE ROW PER OCCASION, answering "was the gate asked"** (task 139.6,
#: ruled after the arming's first hour). Until this row existed, a gate that REFUSED and a
#: gate that was never ASKED were indistinguishable from outside: `drained`, `decided`,
#: `held`, `performed` and the gate's own `refused` dict live only in `describe()`, the log
#: carries exactly two `social moment:` lines (built and attached) with no periodic describe,
#: `/health` has no social block, and a refused decision writes nothing because
#: `perform.py:66` returns `not_chosen` before any act row. gx10-1 nearly filed "nothing is
#: flowing" from the boot's zeros; the real answer was that every occasion was being skipped
#: before a candidate reached the gate.
#:
#: COUNTS AND SLUGS ONLY, and no per-want detail: the occasion's kind, how many candidates
#: each origin produced, how many reached a decision, what the refusals were by reason, and
#: how many went to the held queue. A row per occasion rather than per candidate, because the
#: question is about the path and not about any one want. This is the `filtered_absent`
#: lesson (`sev.py:2661-2667` writes a row for its decline and `:2673-2684` does not, so
#: 36 minutes of SEV decisions left no trace) applied to the whole initiate path.
INITIATE = "social.initiate"
#: TASK 206: THE OCCASION ROW'S THIRD STATE. The comment above names two
#: readings, "the gate refused" and "the gate was never asked"; there is a
#: third the row could not express -- the occasion arose and `_initiate`
#: declined at its early return, before the drain, so no row was written at
#: all. On a sleeping robot that is the whole night: 0 rows against 1,927
#: all-time, with `notified` and `ticks` climbing in lockstep (results 202
#: section 3b). The record was ABSENT with a mechanism, which is the
#: `filtered_absent` shape this very comment cites as the thing to prevent.
#:
#: **THE REASONS ARE DATA, NEVER A BRANCH** (the `ADDRESSED_SUPPRESSING`
#: rule): a reader counts by iterating this tuple, so a third door added to
#: `_initiate` without a reason here cannot quietly report as one of these two.
INITIATE_KIND_OCCASION = "occasion"
INITIATE_KIND_DECLINED = "declined"
DECLINE_ASLEEP = "asleep"
DECLINE_SPEAKING = "speaking"
#: **A NAME COLLISION, NAMED HERE SO A GREP IS NOT A JOIN.**
#: `brain/gateway_voice/anchors.py:75` has its own `DECLINE_REASONS` — task
#: 44's decline instrument, "every way an offer can fail to be dated" — and the
#: two are unrelated. Neither module imports the other and each is correct in
#: its own namespace, so this is not a conflict; but `grep -rn DECLINE_REASONS`
#: returns two definitions with different subjects, and a reader who takes the
#: first is reading about offer dating while thinking about sleep. One spelling
#: for two subjects is the two-spellings-for-one-subject fault reflected.
#: BRIEF 453 x 459: QUIET IS ITS OWN REASON. The drain shuts on
#: `Moment.quiet()` (depth 0.3, latched), and the row called the whole band
#: below full sleep `asleep`; `asleep` is full sleep only now.
DECLINE_QUIET = "quiet"
DECLINE_REASONS = (DECLINE_ASLEEP, DECLINE_SPEAKING, DECLINE_QUIET)

INITIATE_KEYS = frozenset({"event", "ts", "occasion", "opening", "who",
                           "skipped_answered", "drained", "drained_total", "decided",
                           #: TASK 171: see `SUBMIT_ROW_KEYS`. The two rows the
                           #: initiate path writes both carry it now.
                           "refused", "held", "rest_factor",
                           #: TASK 206, and TOTAL ON EVERY ROW rather than added
                           #: when they apply. A key present only sometimes
                           #: collapses two causes into one blank -- the
                           #: `gaze_policy.py:307-322` fault, where `who` vanished
                           #: under an unkeyed policy and a 6-key list was twice
                           #: reported as "the surface carries no who". `why` is
                           #: None on an ordinary occasion and
                           #: `declined_since_last` is None when nothing was
                           #: declined since the last row, which a reader can tell
                           #: from a run of zero because the key is always there.
                           "kind", "why", "declined_since_last",
                           #: BRIEF 453: the welcome each decision of this
                           #: occasion drew, in decision order; [] when none.
                           "welcome",
                           #: BRIEF 481 (4): the mull's verdict and its terms;
                           #: None when the mull was not offered.
                           "mull",
                           #: BRIEF 500: the refusals each pressure term held
                           #: (`said`, an origin's bar, `subject`); {} when none.
                           "held_by",
                           #: BRIEF 505 (4): the candidate the occasion performed
                           #: first and the best one it passed over, each with its
                           #: want, floor and every pressure by name; None when
                           #: there was none (`moment.choice_of`).
                           "chosen", "passed_over"})

#: BRIEF 453: THE KEYS `refused` MAY CARRY, one per reason `Gate._refuse` can
#: return, held equal to it by test. Until 453 every live row's `refused` was
#: `{}` (4,870 of 4,870 over 14 robot-days): `_decide` returned None on a
#: refusal and the occasion loop counted only what came back.
#: BRIEF 505 (2): `acted_this_episode` is no longer one -- it is the episode's
#: said-pressure on the floor, refused as `cost` and named in `held_by`.
#: BRIEF 690 (4): `words_in_flight` -- a spoken rung for a want whose words
#: call is decided and not yet done (a STATE, `Gate._words_pending`); and (3)
#: `kept_for_next_opening` -- a spoken rung for a want whose words were not
#: heard at this opening (preempted, an error, a refusal, a dropped line).
GATE_REFUSALS = ("resting", "speaking", "booting", "rung_not_built",
                 "words_in_flight", "kept_for_next_opening",
                 "no_drive", "posterior", "cost")

PRESSURE_CEILING = "social.pressure_ceiling"
PRESSURE_CEILING_KEYS = frozenset({"event", "ts", "size", "oldest_age_s", "dropped",
                                   "stale"})

MOMENT_STATE = "social.moment"
#: BRIEF 503: the `person.key_migrated` drain's cursor, `{"id": <ledger id>,
#: "ts"}`, written by `MomentTask` when it moves, so a restart resumes where the
#: last process stopped instead of adopting the present and stranding the rows
#: that landed while it was down.
MIGRATION_CURSOR_STATE = "social.migration_cursor"
MOMENT_KEYS = frozenset({
    "event", "ts", "openness", "openness_since_s", "focus", "policy",
    "withdrawn", "episodes", "cooldowns", "boredom_s", "held", "pressure",
})
#: **KEYS A ROW WRITTEN BY AN OLDER BUILD MAY LACK** (task 139.2, which added
#: `pressure`). `Moment._load` refused anything but an EXACT key set, so adding a key
#: would have made the first boot after the landing DISCARD the row the previous
#: process wrote -- openness, the held queue and the episodes with it, on a live
#: store, for one new field. An absent optional key reads as its empty value.
#:
#: EXTRA keys are still refused: a row from a FUTURE build is a row this process does
#: not understand, and taking up the parts it recognises would be guessing.
MOMENT_OPTIONAL_KEYS = frozenset({"pressure"})
#: One person's entry under `focus`. `f` is the level and `since_s` how long
#: since the interaction that raised it, BOTH AS OF THE ROW'S OWN `ts` -- the row
#: is written on a discrete change and `f` decays continuously between writes, so
#: a reader that wants the level NOW re-derives it from `f`, `since_s` and `ts`
#: rather than trusting the number. `band` is the discrete thing to act on.
MOMENT_FOCUS_KEYS = frozenset({"who", "f", "raised_by", "since_s", "band"})

#: `social.openness` on change, and `social.focus` only when a person's `F`
#: CROSSES a band edge -- never per tick. A row per tick would make the ledger
#: a sampler of a continuous variable, which is what `state` rows are for.
OPENNESS_ROW = "social.openness"
OPENNESS_ROW_KEYS = frozenset({"event", "ts", "openness", "from", "why",
                               "policy", "interruptible"})

#: TASK 242: `why`, AS A CLOSED VOCABULARY, AND THE TWO WORDS THAT WERE ONE.
#:
#: The expression in `Moment.tick` had four arms and its last two were both
#: the literal `focus`, so EVERY non-rest, non-withdrawn, non-engaged row read
#: `focus` -- collapsing "there is nobody here to be open to" and "somebody is
#: here and their `F` is under the edge" into one word, which are the two
#: readings a person asking why the robot was not engaged actually needs told
#: apart. One is an empty room and the other is a man in the room the robot is
#: not attending to.
#:
#: Declared as a set for `MIGRATION_DIRECTIONS`' reason: so a reader can check
#: a value it did not expect and a producer cannot add a sixth word in
#: silence. `activity` stays although `OPENNESS_ABSORBED` is unreachable today
#: (`interruptible` is telemetry by ruling, `openness_for`'s own note) --
#: which is exactly where a wrong value waits through a green gate, so it is
#: declared and pinned rather than dropped.
OPENNESS_WHY_REST = "rest"
OPENNESS_WHY_WITHDRAWN = "withdrawn"
OPENNESS_WHY_FOCUS = "focus"
OPENNESS_WHY_ACTIVITY = "activity"
OPENNESS_WHY_NOBODY_PRESENT = "nobody_present"
OPENNESS_WHY_BELOW_EDGE = "below_edge"
OPENNESS_WHYS: frozenset[str] = frozenset({
    OPENNESS_WHY_REST, OPENNESS_WHY_WITHDRAWN, OPENNESS_WHY_FOCUS,
    OPENNESS_WHY_ACTIVITY, OPENNESS_WHY_NOBODY_PRESENT,
    OPENNESS_WHY_BELOW_EDGE,
})


# ------------------------------------------------- task 228: the addressing state
#: WHO THE ROBOT IS TALKING TO, AND WHETHER IT IS TALKING AT ALL (design 3.2,
#: brief 228 step 1). The state machine is `social/addressing.py`; this block is
#: its vocabulary, declared where every other `social.*` row is declared.
#:
#: **DEVIATION, RECORDED: brief 228 says "declared in `row_keys`" and this is
#: `social/rows.py`.** Every `social.*` row in the brain is declared here
#: (`OPENNESS_ROW`, `MOMENT_FOCUS_KEYS`, `GAZE_POLICY_KEYS`), and
#: `brain/row_keys.py` carries the perception mirror plus the body and health
#: surfaces. Splitting one layer's rows across two modules is the two-spellings
#: fault with no misspelling in it, so the layer's own module wins and the
#: brief's intent -- a DECLARED row, not a dict typed at the writer -- is met.

#: The state key and the ledger event share one literal deliberately: the row
#: and the state are two readings of one thing, and a reader who finds
#: `state.social.addressing` should find `social.addressing` rows beside it.
ADDRESSING_KEY = "social.addressing"
ADDRESSING_EVENT = ADDRESSING_KEY

ADDRESSING_CLOSED = "closed"
ADDRESSING_OPENING = "opening"
ADDRESSING_OPEN = "open"
#: Declared strongest-last so a reader sees the progression; the set is what
#: `from_row` validates against, so a value nobody declared reads as CLOSED
#: rather than travelling into the gate as a live state.
ADDRESSING_STATES: tuple[str, ...] = (
    ADDRESSING_CLOSED, ADDRESSING_OPENING, ADDRESSING_OPEN,
)

#: THE OPENERS. `name` is brief 228's opener 1 (the live wake list plus
#: `robot`), `arrival` opener 2, `wake` opener 3 (a touch or a console action),
#: `addressed` opener 4 (the no-name opener, ON by his word, built in step 3 and
#: declared here so step 1's row vocabulary is complete rather than growing
#: under a reader). `reply` and `remark` are not openers in the brief's sense:
#: they are the two ways an OPENING resolves, kept distinct so "he answered the
#: greeting" and "the robot opened its own conversation" are one query each.
ADDRESSING_BY_NAME = "name"
ADDRESSING_BY_ARRIVAL = "arrival"
ADDRESSING_BY_WAKE = "wake"
ADDRESSING_BY_ADDRESSED = "addressed"
ADDRESSING_BY_REPLY = "reply"
ADDRESSING_BY_REMARK = "remark"

#: THE CLOSES. `decay` is the engaged band ending (`F` under
#: `FOCUS_FOLLOW_F`), `dismissal` a `TOLD_SILENT_RE` hit, `departure` the
#: person gone, `mute` Ryan's hand, `silence` a reply window that ran out on
#: an OPENING state, `unanswered` the same window running out on an OPEN
#: one. Six words because step 6's publish read is "closes by reason", and a
#: seventh cause arriving as a blank would be unreadable (the openness row's
#: own `why` fault, task 242).
ADDRESSING_BY_DECAY = "decay"
ADDRESSING_BY_DISMISSAL = "dismissal"
ADDRESSING_BY_DEPARTURE = "departure"
ADDRESSING_BY_MUTE = "mute"
ADDRESSING_BY_SILENCE = "silence"

#: **271, DECISION 104 (b): THE OPEN CONVERSATION'S OWN SILENCE.** His word
#: was "Yes." to: *"close 30 s after its last speech with no reply, so it
#: stops answering unaddressed speech sooner."*
#:
#: **A SEPARATE WORD FROM `silence`, AND THAT IS THE POINT.** The two fire
#: on the same quantity -- `REPLY_WINDOW_S` since `spoke_at` -- from two
#: different states, and `window_left` answers only for OPENING by a
#: contract 228 step 1b set and this change keeps (`None` is not `0.0` on
#: the health surface). Collapsing them into one reason would make "how
#: often did a named conversation time out" unanswerable from the rows,
#: which is the whole question 104 was asked to settle.
ADDRESSING_BY_UNANSWERED = "unanswered"

#: **BRIEF 520 / DECISION 194: HIS ANSWER TO THE ROBOT'S OWN QUESTION.** An
#: open, from CLOSED or an OPENING the ordinary rules would not admit him
#: from (aimed at nobody, or past its window): the robot's spoken question is
#: pending and his line is its answer (`question_floor`).
ADDRESSING_BY_QUESTION = "question"

#: **BRIEF 532 / DECISION 196: HIS REPLY TO ANY LINE THE ROBOT SPOKE.** The
#: same open as `question` for a line that asked nothing, inside its reply
#: window (`question_floor`'s `spoke`); a separate word so a reader can tell
#: an answered question from a reply to a remark.
ADDRESSING_BY_SPOKE = "spoke"

#: **BRIEF 801: HIS CONSOLE UNMUTE, WEIGHED.** An open where `question` and
#: `spoke` open, when his unmute's fading weight with the line's other
#: evidence reaches `unmute_evidence.ADMIT_AT` (Ryan: "yes, if I unmute it's
#: probably _to_ talk to the robot"). The gate row's
#: `detail.addressing.unmute` carries what was weighed.
ADDRESSING_BY_UNMUTE = "unmute"

#: **BRIEF 843c / DECISION 368: DOUBT.** Several of his lines in a row that
#: did not fit the conversation, with nothing direct for them, reached the
#: console's level (`hearing.doubt_lines`, `social/doubt.py`): the
#: conversation closes, and that line and what follows are overheard
#: (why `doubt`) until something direct opens it again.
ADDRESSING_BY_DOUBT = "doubt"

ADDRESSING_REASONS: frozenset[str] = frozenset({
    ADDRESSING_BY_NAME, ADDRESSING_BY_ARRIVAL, ADDRESSING_BY_WAKE,
    ADDRESSING_BY_ADDRESSED, ADDRESSING_BY_REPLY, ADDRESSING_BY_REMARK,
    ADDRESSING_BY_DECAY, ADDRESSING_BY_DISMISSAL, ADDRESSING_BY_DEPARTURE,
    ADDRESSING_BY_MUTE, ADDRESSING_BY_SILENCE, ADDRESSING_BY_UNANSWERED,
    ADDRESSING_BY_QUESTION, ADDRESSING_BY_SPOKE, ADDRESSING_BY_UNMUTE,
    ADDRESSING_BY_DOUBT,
})

#: **BRIEF 385: A WINDOW OPENS ON SPEECH OR ON HIM, AND NOTHING ELSE.** The
#: reasons that take addressing out of CLOSED -- `/health.social.windows`
#: counts each one -- and the five ways the robot's own act opens NOTHING.
#: The evening read of 2026-11-07: 26 of 33 flag windows since 17:20Z were
#: `remark` OPENINGs (chars 0) opened by a `social.initiate` decided 1 whose
#: act said nothing -- a refused decision, a remark that came back as a
#: glance (`instead`/`overlong`), a mull, one on an empty room -- because
#: `MomentTask._note_spoke` ran BEFORE `perform` and read the decision's rung,
#: not what was said.
WINDOW_OPENERS: tuple[str, ...] = (
    ADDRESSING_BY_NAME, ADDRESSING_BY_ARRIVAL, ADDRESSING_BY_WAKE,
    ADDRESSING_BY_ADDRESSED, ADDRESSING_BY_REMARK,
)
#: 359's wordless bid (rungs 0 to 3), counted beside its old `bid_no_window`.
WINDOW_NONE_BID = "bid"
#: The gate decided and refused (`act` false): nothing was tried.
WINDOW_NONE_REFUSED = "refused"
#: A spoken rung that said nothing: speech off, a worth hold, `stay_silent`,
#: a refusal at submit, or a reply that became a glance.
WINDOW_NONE_UNDELIVERED = "undelivered"
#: A rung that is not speech and not a bid (the mull, or no rung at all).
WINDOW_NONE_WORDLESS = "wordless"
#: A delivered remark with nobody on the roster to reply.
WINDOW_NONE_EMPTY_ROOM = "empty_room"
WINDOW_NONE_REASONS: tuple[str, ...] = (
    WINDOW_NONE_BID, WINDOW_NONE_REFUSED, WINDOW_NONE_UNDELIVERED,
    WINDOW_NONE_WORDLESS, WINDOW_NONE_EMPTY_ROOM,
)
#: **BRIEF 394: HOW A SPOKEN ACT'S WINDOW CHOSE ITS `who`.** In order: the
#: agenda item's person (the decision's `who`, 520); else the ONE known person
#: (`id:` roster key) on the act's roster; else the known person on that
#: roster its `[LOOK:<name>]` names; else nobody, `who` null, and decision
#: 138 refuses a reply as it always has. On the `social.addressing` row as
#: `who_source` and counted on `/health.social.windows.who`. At 17:26Z on
#: 2026-11-07 a want-less remark to him, the one known face present, opened
#: with `who` null and his reply 14.8 s on was dropped `addressing:no_who`.
WHO_SOURCE_ITEM = "item"
WHO_SOURCE_KNOWN_PRESENT = "known_present"
WHO_SOURCE_LOOK = "look"
WHO_SOURCE_NONE = "none"
WHO_SOURCES: tuple[str, ...] = (
    WHO_SOURCE_ITEM, WHO_SOURCE_KNOWN_PRESENT, WHO_SOURCE_LOOK, WHO_SOURCE_NONE,
)
#: THE VERDICT WORDS, which are NOT reasons: a reason is why the state changed
#: and a `why` is why one utterance was admitted or overheard. They are
#: separate vocabularies because the common case -- an utterance admitted
#: inside an open conversation -- changes no state and writes no row, and
#: reading that as a transition reason would invent an event per turn.
ADDRESSING_WHY_IN_FLIGHT = "in_flight"
ADDRESSING_WHY_OPEN = "open"
ADDRESSING_WHY_CLOSED = "closed"
ADDRESSING_WHY_OVERHEARD = "overheard"
#: Prefixed with the roster's own word at the writer (`cannot_tell:no-row`), so
#: the three blind causes stay distinguishable. A bare `cannot_tell` would be
#: the collapsed-blank fault this landing exists to remove.
ADDRESSING_WHY_CANNOT_TELL = "cannot_tell"
#: **359 / DECISION 138: AN OPENING WITH NO `who` ADMITS NOBODY.** At
#: 19:01:57Z on 2026-11-01 an OPENING whose `who` was NULL took his own
#: speaker_1 line, 63.5 s on, as its `reply`. A window aimed at nobody has
#: nobody to answer it; the line stays overheard and the window stands.
ADDRESSING_WHY_NO_WHO = "no_who"
#: **643 / DECISION 243: WITH NOBODY IN VIEW IT ANSWERS ONLY TO ITS NAME.** A
#: fresh room row, the camera working, nobody in it and nobody held present
#: (`turn.gates.GateStack._room_word`): a line without the robot's name is
#: overheard whatever else would have admitted it -- a waiting question, an
#: open conversation, a reply window. At 03:17:51Z on 2026-11-26 a nameless
#: "Okay." in such a room was answered as the reply to a question 1 h 43 m
#: old. Also the word a robot-own spoken turn is refused by in such a room.
#: It is `presence_decision`'s own word, so the room reading and the verdict
#: say the same thing.
ADDRESSING_WHY_NOBODY_VISIBLE = "nobody-visible"
#: **671 (RYAN: "ONLY A DIRECT CALL WAKES IT"): WITH NOBODY IN VIEW, A NAME
#: THAT IS NOT A CALL.** `addressing.name_call` found the name but in no
#: calling position (alone, opening, closing): "The one that Reachy likes."
#: is told about the robot, and is overheard like any line in an empty room.
ADDRESSING_WHY_NAME_MENTIONED = "name-mentioned"
#: **BRIEF 843: IN AN OPEN CONVERSATION, HIS LINE ON ITS OWN EVIDENCE.** A
#: line admitted inside OPEN because it carried evidence of its own (a
#: pending question of the robot's it answers, 801's unmute, his gaze), which
#: renews the conversation for the robot's next reply (`renewal` `his`).
ADDRESSING_WHY_RENEWED = "renewed"
#: **843: IN AN OPEN CONVERSATION, A LINE NOTHING HELD A PLACE FOR.** The
#: answer the robot's last whole reply held open was already given, or its
#: last line kept no window (`renewal` `spent`), or the floor read this line
#: as not the answer to the robot's line (`replied`), and it carries no
#: evidence of its own: overheard. 12-06 02:36Z to 03:36Z: 375 of 387 voice turns of
#: a game's voice chat were admitted `open`, each reply renewing the window
#: the next room line fell into.
#: **843b: NO LONGER WRITTEN.** Inside OPEN a line is admitted unless there
#: is evidence against it (`ADDRESSING_WHY_NAMES_ANOTHER`,
#: `ADDRESSING_WHY_SECOND_VOICE`); kept so 843's rows of 12-06 still read.
ADDRESSING_WHY_UNRENEWED = "unrenewed"
#: **843: THE LINE CALLS SOMEBODY ELSE BY NAME** ("Can't hear you,
#: Allison."): evidence against, read before everything but the robot's own
#: name and a confirmed dismissal (`addressing.other_call`).
ADDRESSING_WHY_NAMES_ANOTHER = "names-another"
#: **BRIEF 843b: A SECOND VOICE IN AN OPEN CONVERSATION.** The conversation
#: was opened with one diarizer tag and this line is another (`speaker_2`
#: against `speaker_1`): evidence against, overheard
#: (`addressing.second_voice`).
ADDRESSING_WHY_SECOND_VOICE = "second-voice"
ADDRESSING_WHYS: frozenset[str] = frozenset({
    ADDRESSING_WHY_IN_FLIGHT, ADDRESSING_WHY_OPEN, ADDRESSING_WHY_CLOSED,
    ADDRESSING_WHY_OVERHEARD, ADDRESSING_WHY_CANNOT_TELL,
    ADDRESSING_WHY_NO_WHO, ADDRESSING_WHY_NOBODY_VISIBLE,
    ADDRESSING_WHY_NAME_MENTIONED, ADDRESSING_WHY_RENEWED,
    ADDRESSING_WHY_UNRENEWED, ADDRESSING_WHY_NAMES_ANOTHER,
    ADDRESSING_WHY_SECOND_VOICE,
})

#: **BRIEF 843, AND SINCE 843b A RECORD THAT REFUSES NOTHING: WHO SPOKE
#: LAST IN THIS OPEN CONVERSATION.** `Addressing.renewal`, None outside OPEN:
#:
#: * `his` -- the conversation has just opened (by any opener), or a line of
#:   his was admitted inside it;
#: * `answer` -- the robot replied to him (a whole reply, or since 843b one
#:   he cut off: his barge-in is him talking to it);
#: * `replied` -- written by 843 only (a reply after a line on the window
#:   alone); kept so its rows still read;
#: * `spent` -- the robot's last line was not a reply to him (a canned fault
#:   line, an engine-down notice, a withheld or silent run): it moved no
#:   base, so the window runs from the last real reply.
#:
#: 843 refused a line on `spent` and on `replied` read off its subject;
#: replayed over his 745 exchange lines of 11-29 to 12-06 that refused 156
#: (20.9%) of them, and 843b removed both refusals (personality.md 3.2). The
#: gate row carries the value (`detail.addressing.renewal`), which also
#: tells `mind.becoming` a day was gated by 843 or after it.
ADDRESSING_RENEWAL_HIS = "his"
ADDRESSING_RENEWAL_ANSWER = "answer"
ADDRESSING_RENEWAL_REPLIED = "replied"
ADDRESSING_RENEWAL_SPENT = "spent"
ADDRESSING_RENEWALS: frozenset[str] = frozenset({
    ADDRESSING_RENEWAL_HIS, ADDRESSING_RENEWAL_ANSWER, ADDRESSING_RENEWAL_REPLIED,
    ADDRESSING_RENEWAL_SPENT,
})
#: **843 (a): WHAT THE ROBOT'S LINE WAS, at its falling edge.** `reply` ran
#: to its end and keeps the window open for his answer; `cut` was cancelled
#: (the gateway's `reply_cancelled`, a barge) and since 843b is read as a
#: reply, its window running from the moment it was cut; `not_a_reply` is no
#: evidence a conversation is under way -- a canned fault line, 842's
#: engine-down notice -- and opens and renews nothing. (A withheld or silent
#: run has no falling edge; its END is `addressing.ended_without_reply`.)
ADDRESSING_LINE_REPLY = "reply"
ADDRESSING_LINE_CUT = "cut"
ADDRESSING_LINE_NOT_A_REPLY = "not_a_reply"
ADDRESSING_LINES: frozenset[str] = frozenset({
    ADDRESSING_LINE_REPLY, ADDRESSING_LINE_CUT, ADDRESSING_LINE_NOT_A_REPLY,
})
#: The evidence a line inside OPEN carried (`Step.evidence`, the gate row's
#: `detail.addressing.evidence`). `question`, `spoke` and `unmute` are the
#: reasons' own words.
ADDRESSING_EVIDENCE_GAZE = "gaze"

#: THE STATE ROW'S FIELDS (`state.social.addressing`).
ADDRESSING_STATE = "state"
ADDRESSING_WHO = "who"
ADDRESSING_SINCE = "since"
ADDRESSING_OPENED_BY = "opened_by"
ADDRESSING_TOKEN = "token"
ADDRESSING_OVERHEARD = "overheard"
ADDRESSING_SPOKE_AT = "spoke_at"
#: **260: THE FIRST ABSENT TICK'S STAMP, so a detection gap is not a
#: departure.** On the row because the alternative is a conversation that
#: survives a restart and then closes on the first empty tick after it, which
#: is the fault 260 fixes wearing a restart for a disguise.
ADDRESSING_ABSENT_SINCE = "absent_since"
#: **260 AMENDMENT (2026-10-24): WHICH RUN'S AUDIO THE BASE BELONGS TO.**
#:
#: The re-stamp arrives on the Pi's `speaker_report`, which is keyed by
#: `run_id` and by nothing else, and the brain has runs the body never spoke
#: and runs the body started without it (contract invariant 11). Without this
#: field the only way to match a report to the base in force would be "the
#: most recent one", which is `turn/played.py`'s per-session slot -- the
#: silent, cumulative failure that module exists to refuse: a reply whose own
#: report never came would quietly take the NEXT reply's.
#:
#: None when the base is the occasion's (`step_robot_spoke` fires before
#: `perform` and no run has been named yet) or when there is no base at all.
ADDRESSING_SPOKE_RUN = "spoke_run"
#: **260 AMENDMENT (2026-10-24): WHICH INSTANT `spoke_at` IS, in one word.**
#: `gateway` is this process's drain, `speaker` the Pi's report. None iff
#: `spoke_at` is None, so the pair can never say "a base of no kind".
#:
#: It is also the idempotence guard: a second report for a run already
#: re-stamped is refused here rather than walking the base forward, because
#: `window_left` subtracts this stamp from a live `now` and a base that
#: drifts later on a duplicate frame is a window that quietly grows.
ADDRESSING_SPOKE_BASE = "spoke_base"
#: **296: WHEN THE ROBOT'S CURRENT AUDIO STARTED, None when it is not
#: speaking.** The twin of `spoke_at`, which is where the audio ENDED, and
#: the field that stops the reply window from running during the robot's own
#: sentence: the close measured at 2026-10-29T03:50:45.891Z fired 11.189 s
#: before the robot's last audible frame and the reply 6.662 s after that
#: frame was stored `overheard` (results 296 section 0).
#:
#: On the row and not only in memory for `absent_since`'s reason -- the
#: console and `/health` read this row to say what the state is waiting for,
#: and "the robot is still talking" is the answer on the whole of a 54 s
#: reply. `from_row` drops it with the other monotonic stamps.
ADDRESSING_SPEAKING_SINCE = "speaking_since"
#: **843: WHO RENEWS THIS OPEN CONVERSATION NEXT** (`ADDRESSING_RENEWALS`),
#: None outside OPEN. A word, not a stamp, so `/health` publishes it as is.
ADDRESSING_RENEWAL = "renewal"
#: **843c: THE CONVERSATION'S DOUBT** (`social/doubt.py`): a number in lines,
#: 0 with none. On a CLOSED state it is the doubt the conversation closed
#: on, and while it stands only a direct opener opens it again. `doubt_at`
#: is the monotonic stamp it last moved at; `from_row` drops it.
ADDRESSING_DOUBT = "doubt"
ADDRESSING_DOUBT_AT = "doubt_at"
#: **BRIEF 904 (c): THE RUN WHOSE AUDIO SET `speaking_since`**, so the Pi's
#: drain report for it ends a mark whose gateway falling edge was lost.
ADDRESSING_SPEAKING_RUN = "speaking_run"
ADDRESSING_STATE_KEYS: frozenset[str] = frozenset({
    ADDRESSING_STATE, ADDRESSING_WHO, ADDRESSING_SINCE, ADDRESSING_OPENED_BY,
    ADDRESSING_TOKEN, ADDRESSING_OVERHEARD, ADDRESSING_SPOKE_AT,
    ADDRESSING_ABSENT_SINCE, ADDRESSING_SPOKE_RUN, ADDRESSING_SPOKE_BASE,
    ADDRESSING_SPEAKING_SINCE, ADDRESSING_RENEWAL, ADDRESSING_DOUBT,
    ADDRESSING_DOUBT_AT, ADDRESSING_SPEAKING_RUN,
})

#: THE TWO BASES, AND THE KEY THE `body.speaker` ROW CARRIES THEM UNDER.
#:
#: The key is ALIASED from `row_keys` rather than spelled again: the row is
#: written in `brain/body/telemetry.py`, which must not import this package
#: (personality.md 3.2, the same direction `body.gaze_asides`' window is
#: handed down across), so one of the two sides has to hold the string and the
#: other has to import it. `row_keys` is where `body.speaker`'s other keys
#: already live, and the alias is what makes "reader and writer share the key
#: as one constant" true across that boundary instead of nearly true.
ADDRESSING_BASE_GATEWAY = "gateway"
ADDRESSING_BASE_SPEAKER = "speaker"
ADDRESSING_BASES: frozenset[str] = frozenset({
    ADDRESSING_BASE_GATEWAY, ADDRESSING_BASE_SPEAKER,
})
ADDRESSING_BASE_KEY = _row_keys.BODY_SPEAKER_WINDOW_BASE

#: THE TRANSITION ROW'S FIELDS (`social.addressing` in the ledger). `chars` is
#: the utterance's LENGTH and the row carries no text, ever (CLAUDE.md: a
#: service row records what it handled, not what was said). An EQUALITY set,
#: like `GAZE_ASIDES_WRITES`: a writer that starts writing a sixth field fails
#: the contract test rather than publishing an undeclared key.
ADDRESSING_FROM = "from"
ADDRESSING_TO = "to"
ADDRESSING_REASON = "reason"
ADDRESSING_CHARS = "chars"
ADDRESSING_ROSTER = "roster"
#: **260 AMENDMENT (2026-10-24): HOW LONG THE ROOM HAD READ EMPTY.** Results
#: 266: `absent_for_s` was on 0 of 313 `social.addressing` rows -- it lived on
#: `/health` only, and `absent_since` on a state row that keeps no history, so
#: a departure close could not be read back for how long the person was gone.
#: The quantity that DECIDED the close now travels on the row that records it.
#:
#: None on every close that is not a departure, and None is the honest value:
#: a dismissal judged no absence, and 0.0 there would read as "they were
#: present", which is a measurement nobody took.
ADDRESSING_ABSENT_FOR_S = "absent_for_s"
#: **336: WHICH TURN CAUSED THIS TRANSITION, OR NULL BECAUSE NONE DID.**
#:
#: Results 334 finding 3: this row carried no joinable key at all, and
#: `social.addressing` is a TRANSITION row rather than a per-turn record --
#: 2,117 of them over the span against 1,276 asks, with only 91 of those asks
#: holding a transition inside the two-second window every read had to use.
#: So the read "what did the addressing layer do with this turn" was wrong on
#: 93% of the asks, and 333 measured that a time join picks a different
#: population than a key join.
#:
#: **ALIASED FROM `row_keys` AND NOT SPELLED AGAIN**, the arrangement
#: `ADDRESSING_BASE_KEY` above already uses: the same literal is on the body's
#: rows and on `turn_dropped`, so one join reaches all of them.
#:
#: **NULL IS A VALUE HERE AND IT IS THE HONEST ONE.** A departure, a decay, a
#: tick's timeout and the robot opening its own conversation are transitions
#: no turn caused, and they keep the null; a reader therefore counts "the
#: transitions his turns caused" without any date arithmetic. The robot's
#: speech edges are handed a `run_id` of their own and it does not reach this
#: row -- that id is the audio's, not the turn's.
#:
#: **THERE IS NO `turn_id` BESIDE IT, DELIBERATELY.** The gate chain runs
#: BEFORE admission, so no `turns` row exists when this row is written, and a
#: dropped turn never gets one at all. A `turn_id` column here would be null
#: in production on every row, which is worse than no column: the next reader
#: joins on it and gets silence.
ADDRESSING_RUN_ID = _row_keys.TURN_KEY_RUN_ID
#: **BRIEF 394: WHICH OF `WHO_SOURCES` CHOSE THIS ROW'S `who`.** Set on a
#: `remark` row (the robot's own spoken act); null on every other row, whose
#: `who` comes from a turn, a wake or the state it closes.
ADDRESSING_WHO_SOURCE = "who_source"
ADDRESSING_ROW_KEYS: frozenset[str] = frozenset({
    ADDRESSING_FROM, ADDRESSING_TO, ADDRESSING_REASON, ADDRESSING_WHO,
    ADDRESSING_TOKEN, ADDRESSING_CHARS, ADDRESSING_ROSTER,
    ADDRESSING_OVERHEARD, ADDRESSING_ABSENT_FOR_S, ADDRESSING_RUN_ID,
    ADDRESSING_WHO_SOURCE,
})

#: `robot`, added to the wake list by opener 1 and declared here rather than
#: typed at the gate. THE CENSUS SIZED IT BEFORE IT LANDED: `\brobot\b` is in
#: 48 of 492 of his turns (9.8 percent) against the name's 11 (2.2 percent), so
#: opener 1 is a 5.4x widening of what opens a conversation -- a sizing figure
#: and not a false-open count, since all 492 were answered under the bypass
#: this landing removes (results 228's census part).
ADDRESSING_ROBOT_TOKEN = "robot"


# ------------------------------------------------- TASK 253, the dismissal row

#: `social.dismissal` in the ledger: ONE ROW PER CANDIDATE, confirmed or not.
#: Separate from `social.addressing` because the two answer different
#: questions -- the transition row says what the state did, and this says
#: what the decision engine was asked and whether its answer acted. Pooling
#: them would make "the robot withdrew" and "a phrase was heard and refused"
#: one event with a nullable field, which is the shape task 242 took out of
#: the openness row.
DISMISSAL_EVENT = "social.dismissal"

#: The matched phrase as its INDEX into `mind.route.DISMISSAL_CANDIDATE_PHRASES`,
#: never the phrase and never the sentence. Step 5's read counts false friends
#: by index, and an index cannot carry a fragment of what Ryan said -- which
#: matters more on this row than on any other in the layer, because the
#: utterances it samples are by construction the ones where he is telling the
#: robot to go away.
DISMISSAL_PHRASE_INDEX = "phrase_index"
DISMISSAL_CHARS = "chars"
DISMISSAL_WHO = "who"
#: What the engine chose (`dismissal` / `not_dismissal` / `unclear`), or None
#: when it gave no answer at all. A NULL here and `not_dismissal` are
#: different facts and the fallback field says which.
DISMISSAL_VERDICT = "verdict"
DISMISSAL_P = "p"
DISMISSAL_MS = "ms"
DISMISSAL_FALLBACK = "fallback"
#: Whether the answer ACTED. Under 253 `verdict == 'dismissal'` with
#: `withdrew` false was the floor refusing a hedge, and that pair was the
#: whole reason the floor was readable from the rows rather than only from
#: the env. **271 ENDS THAT PAIRING**: the floor no longer gates this
#: question (decision 106 (a)), so `withdrew` false now means one thing
#: only -- the engine said `not_dismissal`. `DISMISSAL_BRANCH` below is
#: where the discrimination went.
DISMISSAL_WITHDREW = "withdrew"
DISMISSAL_FOR_S = "for_s"

#: **271: WHICH BRANCH ACTED, IN ONE WORD.** Decision 106 (a) makes five
#: different situations withdraw, and `verdict` can only speak for the two
#: where an answer arrived. A row with `verdict` NULL and `withdrew` true
#: would otherwise be three distinct facts wearing one shape -- the engine
#: answered nothing, the engine was unreachable, no engine was configured --
#: and the first is a model problem while the third is a deployment one.
#:
#: NULL on the one row where nothing acted (`not_dismissal`), which is the
#: only verdict 271 leaves saving.
DISMISSAL_BRANCH = "branch"

#: The closed vocabulary for that key, so a sixth branch cannot be added at
#: the gate without this list and its test seeing it. The order is the order
#: `_dismissal_confirmed` reaches them.
DISMISSAL_BRANCH_CONFIRMED = "confirmed"
DISMISSAL_BRANCH_HEDGE = "hedge"
DISMISSAL_BRANCH_NO_ANSWER = "no_answer"
DISMISSAL_BRANCH_UNREACHABLE = "unreachable"
DISMISSAL_BRANCH_UNCONFIGURED = "unconfigured"

DISMISSAL_BRANCHES: tuple[str, ...] = (
    DISMISSAL_BRANCH_CONFIRMED,
    DISMISSAL_BRANCH_HEDGE,
    DISMISSAL_BRANCH_NO_ANSWER,
    DISMISSAL_BRANCH_UNREACHABLE,
    DISMISSAL_BRANCH_UNCONFIGURED,
)

#: **BRIEF 886: WHICH ROUTE READ IT.** `phrase`: the candidate list above,
#: read at the gate ahead of the model (every row before 886 was this one).
#: `tool`: the reply's `go_quiet` call on his words when the list missed
#: them; that row has no `phrase_index` and no verdict (the engine was not
#: asked: his words quoted from his own turn are the confirmation), it
#: withdrew, and its `branch` is `confirmed`.
DISMISSAL_ROUTE = "route"
DISMISSAL_ROUTE_PHRASE = "phrase"
DISMISSAL_ROUTE_TOOL = "tool"

DISMISSAL_ROW_KEYS: frozenset[str] = frozenset({
    DISMISSAL_PHRASE_INDEX, DISMISSAL_CHARS, DISMISSAL_WHO, DISMISSAL_VERDICT,
    DISMISSAL_P, DISMISSAL_MS, DISMISSAL_FALLBACK, DISMISSAL_WITHDREW,
    DISMISSAL_FOR_S, DISMISSAL_BRANCH, DISMISSAL_ROUTE,
})


#: TASK 242: the rungs by name, derived from the one declaration so the brain
#: holds no further spelling of rules 5's ladder. `ID_RUNG_PREFIX` is what
#: `focus_keys` arm 2a and `best_focus`'s preference are written against.
ID_RUNG_PREFIX = _row_keys.KEY_RUNG_PREFIXES[0]


def key_rung(key: str) -> int:
    """Which rung of rules 5's ladder `key` sits on. HIGHER IS A STRONGER HANDLE.

    TASK 242. `perception.people.key_rung` is this ladder's owner and the brain
    must not import `perception`, so this is the brain-side spelling of the
    same order, read off `row_keys.KEY_RUNG_PREFIXES` (declared in both key
    modules and pinned against the owner's own ordering by
    `tests/rules/test_row_keys.py`).

    **THE SCALE IS NOT PERCEPTION'S AND IS NOT COMPARED ACROSS THE BOUNDARY.**
    The owner's `key_rung` returns 0/1/2 bottom-up and feeds a MIGRATION
    DIRECTION; this feeds a PREFERENCE and is read top-down from the tuple, so
    the two numbers are deliberately different quantities with the same name
    on two sides of a boundary nothing carries a number across. What is pinned
    equal is the ORDER, which is the thing that would be a fault if it drifted.

    `-1` for a key this ladder does not recognise -- not a raise, for
    `people.key_rung`'s own reason: this feeds a comparison inside a gaze
    decision, and an instrument that raises stops the tick it was added to
    improve. A `-1` is weaker than every real rung, so an unrecognised key
    loses a tie to a recognised one and never wins by being unreadable.
    """
    for rung, prefix in enumerate(reversed(_row_keys.KEY_RUNG_PREFIXES)):
        if key.startswith(prefix):
            return rung
    return -1

FOCUS_ROW = "social.focus"
FOCUS_ROW_KEYS = frozenset({"event", "ts", "who", "f", "from_band", "band",
                            "raised_by"})

#: THE BANDS, from design 3.1's focus table. Named so the table and the tests
#: read the same constant, and so a change moves both.
FOCUS_FOLLOW_F = 0.6          # >= this: an active conversation
FOCUS_TRAILING_F = 0.25       # >= this: trailing off; under it: silence
FOCUS_BAND_HIGH = "high"
FOCUS_BAND_TRAILING = "trailing"
FOCUS_BAND_SILENT = "silent"
FOCUS_BANDS: tuple[str, ...] = (FOCUS_BAND_HIGH, FOCUS_BAND_TRAILING,
                                FOCUS_BAND_SILENT)

#: **THE AVAILABILITY PENALTY, design section 7's own two numbers given a spelling for the
#: first time** (task 139.5, RYAN-DECISIONS 38 "looser", 2026-10-03). Not new tuning
#: constants: section 7 has said "availability penalty 1 idle, 3 in focus" since the design
#: was written, and `Gate.decide` has taken an `availability_penalty` argument since 136 --
#: with **no caller ever passing one**, so the penalty was 1.0 in production and the focused
#: state cost nothing. The same family as the `pressure=0.0` literal and the knob that was
#: read but never consulted: a term declared, priced in the design, and unwired.
#:
#: WHY 3 IS THE NUMBER THAT IMPLEMENTS HIS RULING. The floor is `cost(rung) x penalty`, and
#: a full-strength curiosity (value 8.0 after 139.1) at a lone present person's gain of 0.25
#: reaches `act_p` 10.0. At penalty 3: rung 2's floor is 9.0, so **the glance-plus-ask is
#: afforded** (10.0 > 9.0), and rung 3's is 15.0, so **the composed act is not** (10.0 <=
#: 15.0) -- which is "looser" exactly as he ruled, and it falls out of section 7's figure
#: rather than out of a constant chosen to produce it. The admissible band is 2.0 <= penalty
#: < 3.333; 3 sits in it with room on both sides.
AVAILABILITY_IDLE = 1.0
AVAILABILITY_FOCUSED = 3.0

#: Interaction raises `F`; silence decays it from the LATER of the last `turn_end` and the
#: end of the robot's own speech (RYAN-DECISIONS 26.6, design 3.1). A look in silence does
#: NOT raise it -- only an exchange does -- which is the difference between answering a look
#: and being engaged by one.
#:
#: **THE HALF-LIFE IS DERIVED FROM THE BEHAVIOUR RYAN ASKED FOR, not chosen** (task 142
#: Part 1, RYAN-DECISIONS 43): a level raised to 1.0 by an exchange should still be in the
#: `follow` band about **300 seconds** later, so the head keeps looking at the person for
#: about five minutes after a turn rather than fifteen seconds. It was 20 s, at which
#: `follow` ended at **14.7 s** -- "the head stops following about fifteen seconds after a
#: turn", which is what he was objecting to.
#:
#: Solving `1.0 x 0.5 ** (300 / HL) = FOCUS_FOLLOW_F` gives `HL = 300 / log2(1 /
#: FOCUS_FOLLOW_F)`, and it is written that way so the INTENT is the number in the file and
#: the half-life follows: move the crossing or the band edge and the decay re-derives
#: itself. The two timings that fall out, and that
#: `tests/rules/test_social_moment.py` drives as a sequence:
#:
#:   * `follow` ends (F crosses 0.6) at **300 s**, by construction;
#:   * the room policy returns (F crosses 0.25) at **814 s**, about 13.6 minutes.
#:
#: **AND THE FOCUS BAND NOW LONG OUTLIVES THE SCENE'S `ended`**, which is 25 s after the
#: last `turn_end` (3.2). That was "close to" the old 40 s and is nowhere near the new 814
#: s. The two are different questions -- `ended` is about the conversation, `F` is about
#: where the head looks -- and his ask is precisely that the head keep looking after the
#: conversation has ended. Named here rather than reconciled, because reconciling them
#: would undo what he asked for.
FOCUS_FOLLOW_CROSS_S = 300.0
FOCUS_HALF_LIFE_S = FOCUS_FOLLOW_CROSS_S / math.log2(1.0 / FOCUS_FOLLOW_F)
FOCUS_ADDRESSED = 1.0         # an addressed utterance, or a reply of the robot's
FOCUS_ANSWERED_BID = 0.3      # an answered bid adds this

#: **TASK 142 PART 2: THE TWO INPUTS RYAN NAMED THAT THE LEVEL LACKED, and the first
#: one CONTRADICTS DESIGN 3.1 ON HIS OWN WORD.** 3.1 says "A look from him in silence
#: is answered with a `glance`, which does not raise `F`; only an exchange does", and
#: `tests/rules/test_social_moment.py` pinned exactly that. RYAN-DECISIONS 43
#: (2026-10-05, unprompted, verbatim) supersedes it: "there should be 'attention
#: pressure' that a conversation spikes, but other things also influence, such as
#: noticing attention from a person (looking at the robot), hearing sound from a
#: person, or it's own thoughts about a present person."
#:
#: Two design statements that disagree are checked against RYAN-DECISIONS before
#: either is called open (CLAUDE.md), and his ruling is three days newer than the
#: sentence it overturns. The glance half of 3.1 stands -- a look is still ANSWERED
#: with a glance; what changes is that it also raises the level.
#:
#: **BOTH ADD AND NEITHER GATES.** A set would make a look as strong as being spoken
#: to, which is the one reading his "also influence" rules out.
#:
#: **TASK 227, RYAN-DECISIONS 93: A LOOK IS THE HELD DURATION NOW, NOT THE EDGE.**
#: Ryan, 2026-10-18 22:3xZ, verbatim: "35 degrees is too wide. In my opinion as well,
#: attentive should accelerate. A breif glace should barely register. Prolonged looking
#: for 5-10 seconds might strongly increase it's rate".
#:
#: Until 227 every attentive EPISODE EDGE added a flat `FOCUS_LOOK` 0.2, so a 0.89 s
#: flap of perception's flag earned exactly what ten seconds of looking earned. With 31
#: episodes in 3,041 s on his track (gx10-1's step 0, 2026-10-18), 7 of them under 5 s,
#: the equilibrium `0.2 / (1 - 0.5 ** (T / HALF_LIFE))` sat at 1.289 clamped to 1.000 and
#: the head followed him 54 min 42 s unbroken.
#:
#: **THE CADENCE `T` IS EPISODE START-TO-START AND NOTHING ELSE**, mean 99.05 s and
#: median 64.64 s over that window: a raise is paid per EPISODE, so the away gap (median
#: 23.47 s) and the any-edge gap (median 22.55 s) count instants at which nothing is
#: paid. Brief 227's published "median gap between episodes 46.1 s" does not reproduce
#: as any of the four cuts and is retracted (gx10-1, 2026-10-19); the brief's other
#: figure, "one episode per 98 s", is the mean start-to-start and does.
#:
#: So the amount is a CREDIT ON THE HOLD -- `moment.look_credit(held_s)`, read from the
#: scene's own `attentive_since` and paid per tick as it grows, bounded per episode so a
#: stare SATURATES instead of climbing. Four numbers, each with its reason:
#:
#:   * `FOCUS_LOOK_FLOOR_S` -- under this hold a look earns EXACTLY ZERO. "A brief
#:     glance should barely register", and his "about a second or two" is the floor's
#:     whole derivation. At 2.0 s it retires 4 of his 31 measured episodes (0.89, 1.02,
#:     1.37, 1.73 s) outright and leaves the three between 2 and 3 s earning under 0.06.
#:     ZERO rather than "next to nothing", because a floor that still pays a fraction is
#:     a floor that a high enough flap rate climbs through -- which is the whole fault.
#:   * `FOCUS_LOOK_FULL_S` -- the hold at which a look earns its FULL credit, DERIVED
#:     AND NOT PICKED: `ATTENTIVE_HELD_S`, the hold the scene already requires before it
#:     will call a look an OPENING (`:171`). One definition of "a held look" in this
#:     file, so the two cannot drift. It lands at the BOTTOM of his "5 to 10 seconds",
#:     which is the end that has to be honoured: the pin is that a hold anywhere in 5 to
#:     10 s reaches the follow band, so the full credit must be in hand BY five seconds.
#:   * `FOCUS_LOOK_FULL` -- what a full held look is worth: `FOCUS_FOLLOW_F`, so ONE look
#:     held past `FOCUS_LOOK_FULL_S` reaches the follow band and the head goes to a
#:     person who really is watching it. His "might strongly increase it's rate" is this
#:     number, and the old flat 0.2 was a THIRD of it. **CARRIED BACK ACROSS THE RAMP
#:     WINDOW, and that factor is DERIVED, NOT A MARGIN SOMEBODY TUNED**: the credit is
#:     paid in pieces as the hold grows, so the first pieces have been DECAYING for up
#:     to `FOCUS_LOOK_FULL_S - FOCUS_LOOK_FLOOR_S` seconds by the time the last one
#:     lands. A saturation credit of exactly `FOCUS_FOLLOW_F` therefore arrives at
#:     0.5992 and leaves the follow band unreached -- measured, not feared. Dividing by
#:     the decay across the window makes the WORST case (every piece paid at the floor)
#:     land exactly on the edge and the real convex case land just above it; the
#:     correction is 0.51 percent, 0.6031 against 0.6.
#:   * `FOCUS_LOOK_CURVE` -- the exponent, which is what ACCELERATE means in arithmetic:
#:     the credit is `FULL * x ** CURVE` over the normalised hold `x`, so at 2.0 the RATE
#:     `d(credit)/d(held)` is zero at the floor and greatest at saturation. A LINEAR ramp
#:     would pay a 3 s look a third of a full one; this pays it a ninth.
#:
#: **AND `FOCUS_LOOK_FULL` CARRIES THE SAME DELIBERATE EPSILON `FOCUS_LOOK` DID**, for a
#: band edge rather than for repeated addition: the saturated credit is handed to
#: `band()`, whose test is `f >= FOCUS_FOLLOW_F`, and a credit EQUAL to the edge asserts
#: a tie. A few float steps, behaviourally nil at 1.8e-15 against a band width of 0.35,
#: make "a full held look reaches follow" true STRICTLY.
#:
#: **RYAN-DECISIONS 46'S THREE-LOOKS RULE SURVIVES A FORTIORI**, which `FOCUS_LOOK_REACHES
#: = 3` used to carry: three HELD looks still reach follow, because ONE does. The other
#: half of 46's derivation -- "a passer-by's single glance does not capture the head" --
#: moves from the COUNT to the FLOOR, and is carried more tightly than before: a glance
#: earns 0.0 where it used to earn 0.2. `tests/rules/test_social_focus_inputs.py` asserts
#: both halves off these constants, so moving a band edge re-derives them.
#:
#: **WHAT THE RAMP DOES NOT BUY, stated here because the arithmetic is the honest part.**
#: It does NOT release the head against his measured attention rate. 24 of his 31
#: episodes are held past 5 s, so they earn `FOCUS_LOOK_FULL` 0.603 where they used to
#: earn 0.2: the mean credit per episode RISES from 0.200 to 0.469 and the even-spacing
#: equilibrium goes from 1.289 to 3.022 at the mean start-to-start cadence of 99.05 s
#: (4.500 at the 64.64 s median), all clamped to 1.000, and no gap exists at which it
#: releases at all -- one full held look alone is more than twice `FOCUS_TRAILING_F`,
#: where the old 0.2 had a break-even gap of 945 s. What the ramp buys is an HONEST look
#: input -- the flag's sub-2 s flapping now earns nothing at all, where 7 flaps in ten
#: minutes used to leave F at 0.893 and still following 150 s later -- and
#: that is the class Ryan was complaining about ("I've barely looked directly at it").
#: The genuine held looks it counts harder are 227 step 3's subject (the cone that
#: decides whether a desk-facing head is "attentive" at all) and 226's (the glances away
#: inside following). RYAN-DECISIONS 95 holds the three knobs that would release it.
FOCUS_LOOK_FLOOR_S = 2.0
FOCUS_LOOK_FULL_S = ATTENTIVE_HELD_S
FOCUS_LOOK_CURVE = 2.0
FOCUS_LOOK_FULL = (
    FOCUS_FOLLOW_F / math.pow(0.5, (FOCUS_LOOK_FULL_S - FOCUS_LOOK_FLOOR_S)
                              / FOCUS_HALF_LIFE_S)
    + 8.0 * sys.float_info.epsilon)

#: WHY THE ROBOT'S OWN THOUGHT IS `FOCUS_FOLLOW_F / 6`, and deliberately the smallest
#: input: a thought is evidence about the ROBOT, not about the person engaging with it,
#: so it should colour where the head rests and never capture it. At 0.1 a thought alone
#: never reaches even the trailing band and it takes six to reach follow.
#:
#: **THE DERIVATION MOVED IN 227 AND THE NUMBER DID NOT.** It was `FOCUS_LOOK / 2.0`
#: ("half a look") and `FOCUS_LOOK` is gone, so it is written as the property the old
#: comment already claimed for it -- six reach follow -- which is the same 0.1 to within
#: 9e-16. It is NOT re-derived from `FOCUS_LOOK_FULL`: half of a full HELD look would be
#: 0.3, which is above `FOCUS_TRAILING_F`, and a thought that starts the head trailing
#: toward a person on its own is the one thing this constant exists to refuse. The
#: epsilon is `FOCUS_LOOK`'s, for its original reason: the property is about repeated
#: ADDITION, and `FOLLOW_F / 6` summed six times can land one float step below the edge.
#:
#: **AND IT IS THE ONE INPUT THAT CAN FEED BACK ON ITSELF**, which is the real reason
#: it is the smallest: a thought raises the level, a raised level affords an act
#: (`AVAILABILITY_FOCUSED` prices the focused state, and the gate's gain reads the
#: focus band), and an act is a thing the robot can then have thoughts about. The other
#: inputs are driven from outside the robot and cannot loop. Bounded by `raise_to`'s
#: clamp and by one raise per person per episode, never by this number alone.
FOCUS_OWN_THOUGHT_REACHES = 6   # ... in this many thoughts, the amount's derivation
FOCUS_OWN_THOUGHT = (FOCUS_FOLLOW_F / FOCUS_OWN_THOUGHT_REACHES
                     + 8.0 * sys.float_info.epsilon)

FOCUS_RAISED_ADDRESSED = "addressed"
FOCUS_RAISED_REPLY = "reply"
FOCUS_RAISED_ANSWERED_BID = "answered_bid"
FOCUS_RAISED_LOOK = "look"
FOCUS_RAISED_OWN_THOUGHT = "own_thought"
#: Asserted EQUAL by a test, so a sixth reason and a deleted fifth both go red.
FOCUS_RAISED_REASONS: tuple[str, ...] = (
    FOCUS_RAISED_ADDRESSED, FOCUS_RAISED_REPLY, FOCUS_RAISED_ANSWERED_BID,
    FOCUS_RAISED_LOOK, FOCUS_RAISED_OWN_THOUGHT,
)
#: The reasons that ADD A FIXED AMOUNT to the level rather than setting it. `raise_to`
#: reads this rather than listing the names a second time: the set and the arithmetic in
#: two places is the `row_keys` pair with nothing holding it equal.
#:
#: **`FOCUS_RAISED_LOOK` IS NOT IN HERE SINCE 227, AND ITS ABSENCE IS THE DECLARATION**
#: that a look has no fixed amount any more: it is `moment.look_credit(held_s)` on the
#: scene's own hold, so a table entry for it would be a number that disagrees with every
#: raise the ramp actually makes. `raise_to` therefore REQUIRES an explicit `amount` for
#: a look and raises `ValueError` without one, rather than reading a default out of here.
FOCUS_RAISE_ADDS: dict[str, float] = {
    FOCUS_RAISED_ANSWERED_BID: FOCUS_ANSWERED_BID,
    FOCUS_RAISED_OWN_THOUGHT: FOCUS_OWN_THOUGHT,
}

#: The glances-aside bands of design 3.1's table, per focus band. A DWELL and a
#: PERIOD each, as the design writes them.
GLANCE_ASIDE_DWELL_S = (0.6, 1.5)
GLANCE_ASIDE_HIGH_S = (15.0, 40.0)        # F >= 0.6, while he speaks
GLANCE_ASIDE_TRAILING_S = (6.0, 12.0)     # 0.25 <= F < 0.6
#: "somewhat more often while the robot speaks (a speaker looks away to think;
#: a listener looks at the speaker)" -- a multiplier on the period, not a second
#: band, so there is one band table and one modifier.
GLANCE_ASIDE_SPEAKING_MUL = 0.5

#: TASK 242: HOW LONG A WINDOW OF ASIDE COUNTERS HAS TO BE TO MEAN ANYTHING.
#:
#: The five aside counters are boot-wide, so a past window has no delta
#: (`row_keys.BODY_GAZE_ASIDES_EVENT` has the whole argument). The window
#: length is the one number that decision needs, and it is DERIVED from the
#: cadence it measures rather than typed: at the slow end of the engaged band
#: one aside is due every `GLANCE_ASIDE_HIGH_S[1]` seconds, so a window of
#: that length holding zero asides says nothing at all. Times
#: `ASIDE_WINDOW_PERIODS`, a quiet window is quiet against at least that many
#: due asides -- and Ryan moving the bands moves the window with them, which
#: is deviation 1's rule (the explore and aside bands are never restated).
#:
#: Eight because the row rate is what it buys: 320 s is about 270 rows a day,
#: against the 691,200 a per-poll row would be, and eight due asides is a
#: denominator a reader can divide by. It lives HERE and not in
#: `body/gaze_relay.py` because `body/` must not import `social/` and a number
#: defaulted there would be a second copy of a constant that already has a
#: home -- `GazePolicyDriver.aside_dwell`'s own arrangement.
ASIDE_WINDOW_PERIODS = 8.0
ASIDE_WINDOW_S = GLANCE_ASIDE_HIGH_S[1] * ASIDE_WINDOW_PERIODS

#: C1 reads the scene's `interruptible` as a PASS-THROUGH (131 B1.1, ruled into
#: brief 135 as deviation 4). The openness table maps VALUES to openness, with
#: an explicit anything-else arm: task 132 may re-ask the question as a
#: three-level word, and a threshold at 0.5 would then compare a string with a
#: float -- or, worse, succeed silently under `<` and land in a band.
INTERRUPTIBLE_FREE = "free"
INTERRUPTIBLE_OCCUPIED = "occupied"
INTERRUPTIBLE_UNKNOWN = "unknown"
#: The numeric form 132 writes today, as RANGES and not a threshold: a reader of
#: this table can see that 0.5 is deliberately in neither arm.
INTERRUPTIBLE_FREE_AT = 0.7
INTERRUPTIBLE_OCCUPIED_AT = 0.3
#: The words a three-level patch would write, mapped once here so C1's table
#: never grows a second opinion about them.
INTERRUPTIBLE_WORDS = {
    "high": INTERRUPTIBLE_FREE, "free": INTERRUPTIBLE_FREE,
    "medium": INTERRUPTIBLE_UNKNOWN, "mid": INTERRUPTIBLE_UNKNOWN,
    "low": INTERRUPTIBLE_OCCUPIED, "occupied": INTERRUPTIBLE_OCCUPIED,
}

# ---- E2: the proactive submitter -------------------------------------------

#: `social.submit`: one row per ATTEMPT to say something first, delivered or not.
#: Task 137 E2's acceptance criterion is that every undelivered remark carries a
#: reason, so the row exists on the refusals too -- a remark that did not happen
#: leaves a row saying which door was shut, because "it did not speak" is not a
#: measurement and "`tts_down` 14 times today" is.
SUBMIT = "social.submit"
SUBMIT_ROW_KEYS = frozenset({
    "event", "delivered", "reason", "admission", "run_id", "agenda_id", "why",
    "directive_chars", "shut",
    #: TASK 171: the rest factor at the attempt. A number, ours. It is here
    #: because the quantity every social decision depends on was on NO row at
    #: all (0 of 1,618,285 ledger rows), published only through `/health`,
    #: which reads NOW -- so four weeks of decisions taken by a robot that
    #: believed it was awake left nothing that could have shown it.
    "rest_factor",
})

# ---- E3: L4's three jobs ---------------------------------------------------

#: `social.l4`: one row per ATTEMPT by any of design 3.8's three deliberation
#: jobs, admitted or refused. The row is also the PRESSURE'S OWN RECORD (484;
#: was the cap's): it is derived from these rows, never from a counter this
#: process holds, so a restart reloads it instead of starting again.
L4 = "social.l4"
L4_WORDS = "words"
L4_INTERPRET = "interpret"
L4_THOUGHT = "thought"
#: THOUGHT IS NAMED AND NOT BUILT. Loom and reverie are the stream of thought and
#: task 138 touches neither; the name exists so a census can say the third job is
#: somebody else's rather than missing.
L4_JOBS: tuple[str, ...] = (L4_WORDS, L4_INTERPRET, L4_THOUGHT)

#: THE HOURLY WINDOW the `used` count on each row is a fact over (design 3.8
#: numbered its caps by it). BRIEF 484 (11): no count over it refuses.
L4_WINDOW_S = 3600.0
#: **BRIEF 484 (11): THE HOURLY CAPS AND THE 600 s SPACING ARE PRESSURE**
#: (decisions 83 and 187; were `L4_CAPS` words 6/h, derived from
#: `RUNG4_REFRACTORY_S` 600 s, which was also the words spacing, and interpret
#: 6/h). Each admitted call leaves `L4_W[job]` on the next call of its job,
#: halving every `L4_HL_S` (the old refractory), a words call from his take-up
#: of its line on at `L4_ANSWERED_HL_S`. A call goes while its want clears the
#: sum (`l4.pressure_of`): a remark's want is how far the gate's act cleared
#: its floor (`act_p / floor`, at least 1), an interpretation's 1. WORKING
#: VALUES: one remark holds a plain want for one half-life, as the spacing
#: did, and a want twice its floor clears it at any time; interpretations
#: settle about ten an hour with a burst of three.
L4_HL_S = 600.0
L4_ANSWERED_HL_S = 300.0
L4_W: dict[str, float] = {
    L4_WORDS: 2.0,
    L4_INTERPRET: 0.5,
}

#: What an interpretation may conclude: a CLOSED vocabulary, because a
#: model-produced field consumed by anything has to be checked for reproducibility
#: first (task 132's `interruptible`, which agreed with itself 3 times in 19 on
#: byte-identical input), and a closed set survives the model's variance where a
#: free string cannot. Part B's reading rule decides whether even this is consumed
#: or stays telemetry.
INTERPRET_KINDS: tuple[str, ...] = (
    "settled_in", "about_to_leave", "focused_on_something", "looking_for_something",
    "resting", "with_someone_else", "unclear",
)
#: The honest default. A model that cannot tell says so rather than picking.
INTERPRET_UNCLEAR = "unclear"
#: The note is OURS -- one line about the scene, in the robot's own words, never a
#: quote of his -- and the row carries its LENGTH, not the line.
INTERPRET_NOTE_CHARS = 160

L4_ROW_KEYS = frozenset({
    #: `ts` is the JOB'S own stamp in epoch seconds, which the hourly cap ages
    #: against -- not `ledger.ts`, which the store writes when the row lands. In
    #: production the two agree; under any injected clock they do not, which is how
    #: a cap read off the column turned out to be untestable (task 138).
    #: BRIEF 484 (11): `pressure` and `strength` (the job's pressure and the
    #: want weighed against it) where `cap` was.
    "event", "ts", "job", "admitted", "reason", "pressure", "strength", "used",
    "kind", "rung",
    "note_chars", "call_ms", "tier", "run_id", "opening", "who",
    #: TASK 213: the want's LENGTH and its shelf, never the want. `None` on a job
    #: that has no want (`interpret`, `thought`); `0` on a words row whose
    #: decision carried no subject, which is a reading and not an absence.
    "subject_chars", "origin",
    #: TASK 219 step 1: the FRAME's own verdict on the want, as a count. "" when
    #: the frame carried a want it could speak, `want_unresolved` when the item
    #: carried its producing faculty's exact store key and the note resolved to
    #: nothing (the structural refusal), `None` on a job with no want at all and
    #: on a words row refused at the gate, before any frame existed.
    #:
    #: It is a SECOND COLUMN and not a value of `reason` on purpose: `perform`
    #: reads `reason == ""` as `spoke` and marks the agenda item raised on it, so
    #: a refusal spelled there would stop the once-a-day mark. The two answer
    #: different questions -- this one is about the frame the call was given,
    #: `reason` is about what the reply was.
    "want",
    #: BRIEF 690: the words call's outcome, NAMED (`l4.OUTCOMES`; None on a job
    #: with no words), a dropped line's reason (`unspeakable`), whether the row
    #: weighs on the job's next call (`charged`: an admitted call nothing was
    #: heard from, not by the model's choice, does not) and whether the line was
    #: asked for twice (`retried`).
    "outcome", "unspeakable", "charged", "retried",
    #: BRIEF 693 (b): what of a followed line was heard (`l4.heard_of`):
    #: milliseconds, clauses and characters, counts only; None where the
    #: line's audio was not followed.
    "heard_ms", "heard_clauses", "heard_chars",
    #: BRIEF 827 (1): a retried line's first run and why it was withheld, and
    #: a retry withdrawn because the first line was heard.
    "withheld_run_id", "withheld_reason", "retry_withdrawn",
})

# ---- C2: the acts and their outcomes --------------------------------------

#: `social.act`: one row per act the robot TRIED, delivered or not. Rungs 0 and
#: 1 only in this task (design 3.4); a rung is a NUMBER so D3's rungs 2 and 3
#: extend the vocabulary without renaming these.
ACT = "social.act"
#: BRIEF 693b: THE DECIDER'S VERDICT ON AN AFTERTHOUGHT OFFER, one row per
#: occasion that weighed it (`moment.afterthought_decision_row`): acted or
#: refused, and why, with its floor and the reply's term of it. Before it the
#: occasion row named only the best candidate, and an addition refused under
#: the mute damper left no row naming it (11-29 22:53:29Z, 23:29:52Z,
#: 23:42:12Z, 23:48:29Z).
AFTERTHOUGHT_DECISION = "social.afterthought"
#: BRIEF 723: THE GATE'S DECISION ON A LULL TOPIC TURN, one row per topic turn
#: it acted on (`moment.topic_turn_decision_row`): the whole price, worth and
#: affect included. Before it the occasion row named only its FIRST act, and
#: the lull topic turn of turn 47892 (act ledger 8031611) followed the mull at
#: its occasion and left no row with its decision on it.
TOPIC_TURN_DECISION = "social.topic_turn"
#: The act row's keys, DECLARED (task 138 E3.1). Every other row in this module has a
#: key set and this one did not, which a test discovered by naming a constant that was
#: not there. It matters more now than it did: `perform` writes an act row for a
#: remark that `bid` did not compose, so two writers produce this shape and a declared
#: set is what stops them drifting -- `test_social_answer.py` holds `act_row`'s own
#: output equal to it.
#: `delivered` comes from the QUEUED COUNT of `broadcast_robot`, never from the fact that
#: the act was decided: a robot with no client takes every decision and reaches nobody, and
#: an outcome scored on such an act would be scoring the brain's own intention (plan C2).
#:
#: **DEFINED ONCE, and it was defined TWICE until 139.2b.** The second copy sat 60 lines
#: below with the same contents, so nothing was broken and the two could not diverge
#: visibly -- but the LAST assignment wins in Python, so the documented declaration here
#: was the dead branch and an edit to it would have vanished silently. Worse than a pair
#: that disagrees at runtime, which at least shows. `test_row_shapes.py` now parses this
#: module and every other and refuses a module-level constant assigned twice.
ACT_KEYS = frozenset({
    "event", "ts", "kind", "rung", "who", "why", "opening", "delivered", "clients",
    "openness", "f",
    #: D3: what the act was COMPOSED of (frame types, never their contents) and whether
    #: any part of it is a stand-in. Present on every act row from task 136 on, `[]` and
    #: None at rungs 0 and 1, because a field that appears later is a parser surprise.
    "parts", "render",
    #: TASK 213: the want's LENGTH and its shelf, never the want. 0 and "" at the
    #: rungs that have no agenda item behind them, by the same rule as `parts`.
    "subject_chars", "origin",
    #: TASK 355: the want IN WORDS (`l4.want_text`), "" where there is none.
    "want",
    #: BRIEF 367 (1): WHAT CAUSED THE ACT, as `bid.cause_row` builds it -- the
    #: candidate's kind, its source, its own words, the gate's terms and the
    #: opening's kind -- or for an answer, the look it answered. None only on an
    #: act whose caller had no cause to give (a words-job fallback).
    "cause",
    #: BRIEF 473: WHERE THE HEAD WAS TURNED BEFORE A LINE THE ROBOT SPOKE UP
    #: WITH -- `ADDRESS_LOOKS`, and the bearing it was turned to (degrees, the
    #: command frame), None on `none`. Both None on an act that speaks no line
    #: (rungs 0 to 3), for `parts`' reason: on every row, never sometimes.
    "look", "look_bearing_deg",
    #: BRIEF 632: whether the bid was decided at a RAISED engagement level (a
    #: lowered bar). False on every act it did not lower, rungs 0 to 3 among them.
    "engaged",
    #: BRIEF 690 (1): what became of a spoken act's words call (`l4.OUTCOMES`),
    #: and a dropped line's reason (`l4.UNSPEAKABLE`); both None on an act that
    #: asked for no words (rungs 0 to 3), for `parts`' reason.
    "outcome", "unspeakable",
})
#: BRIEF 473: the addressing look's three readings. `live`: the listener's live
#: face track; `last_seen`: the newest stored bearing for him, whatever its age
#: (decision 83); `none`: no bearing of his was ever stored, and the line was
#: spoken as before.
ADDRESS_LOOK_LIVE = "live"
ADDRESS_LOOK_LAST_SEEN = "last_seen"
ADDRESS_LOOK_NONE = "none"
ADDRESS_LOOKS: tuple[str, ...] = (ADDRESS_LOOK_LIVE, ADDRESS_LOOK_LAST_SEEN,
                                  ADDRESS_LOOK_NONE)
RUNG_GLANCE = 0
RUNG_EMOTION = 1
ACT_RUNGS: tuple[int, ...] = (RUNG_GLANCE, RUNG_EMOTION)
ACT_GLANCE = "glance"
ACT_EMOTION = "emotion"
#: TASK 136, plan D3. Rung 2 is a COMPOSITION -- a glance, a stronger emotion and
#: a tick -- and rung 3 an emotion chosen by valence. Both are still wordless;
#: speech is rungs 4 and 5, which are phase E and not built.
ACT_COMPOSED = "composed"
#: TASK 138 E3: the two SPEECH rungs, built at last. 4 is one short sentence and 5 is
#: a question or a topic (design 3.6's table), and the only thing that performs
#: either is `social/l4.py`'s words job -- `bid.compose` returns no parts for them, so
#: `initiate` declines them structurally rather than by a check that could be edited
#: away.
RUNG_WORDS = 4
RUNG_OPEN = 5
#: BRIEF 385: the rungs whose DELIVERED words open a `remark` window.
WINDOW_SPOKEN_RUNGS: tuple[int, ...] = (RUNG_WORDS, RUNG_OPEN)
#: TASK 138 E3.1: the two SPEECH kinds, so a census can tell a remark from a question
#: without reading the rung. Design 3.6 names them: rung 4 is a "remark" (one short
#: sentence, no question) and rung 5 "open" (a question or a topic).
ACT_WORDS = "remark"
ACT_OPEN = "open"
#: TASK 202's kind, spelled HERE so `ACT_KINDS` can name the constant rather than
#: the string. It was a literal `"mull"` in that tuple for one commit, which is the
#: two-spellings fault in the module whose whole job is to be the one place a name
#: lives; `RUNG_MULL`'s block below says what the rung is for.
ACT_MULL = "mull"
ACT_KINDS: tuple[str, ...] = (ACT_GLANCE, ACT_EMOTION, ACT_COMPOSED,
                              ACT_WORDS, ACT_OPEN, ACT_MULL)
RUNG_COMPOSED = 2
RUNG_VALENCE = 3

#: **RUNG 6, THE MULL (task 202, RYAN-DECISIONS 83).** A thought taken between
#: turns, performed on the robot's own hidden session: it says nothing and moves
#: nothing, which is why it is a rung at all rather than a kind of speech -- it
#: is a want the one gate spends, priced like any other.
#:
#: **THE NUMBER IS AN IDENTITY, NOT AN ORDER.** Its cost (11.0) sits BETWEEN
#: rung 4's 5.0 and rung 5's 14.0, so 6 is not "more intrusive than open". That
#: is safe here and the safety was checked rather than assumed: nothing in this
#: tree compares rungs with `<`/`>` or sorts them -- every use is MEMBERSHIP in
#: `BUILT_RUNGS` (`perform.py:103`, `moment.py:3238`). If an escalation ever
#: orders them, this constant is the first thing that breaks and it should.
RUNG_MULL = 6

#: EVERY rung the robot can now reach. The gate refuses anything outside it with
#: `rung_not_built`, which is a refusal a census can read rather than a silence; this
#: tuple is the one place that set lives.
BUILT_RUNGS: tuple[int, ...] = (RUNG_GLANCE, RUNG_EMOTION, RUNG_COMPOSED,
                                RUNG_VALENCE, RUNG_WORDS, RUNG_OPEN, RUNG_MULL)

#: The kind for a rung, which is the ONE place the mapping lives: `perform` writes a
#: row for an act it did not compose, so it must not invent the name.
KIND_FOR_RUNG: dict[int, str] = {
    RUNG_GLANCE: ACT_GLANCE, RUNG_EMOTION: ACT_EMOTION,
    RUNG_COMPOSED: ACT_COMPOSED, RUNG_VALENCE: ACT_EMOTION,
    RUNG_WORDS: ACT_WORDS, RUNG_OPEN: ACT_OPEN, RUNG_MULL: ACT_MULL,
}
#: `rung 2 = Glance + emotion curious 0.4 + sfx face_lock`, and rung 3 is an
#: emotion <= 0.4 BY VALENCE. The intensities are the plan's.
RUNG2_INTENSITY = 0.4
RUNG3_MAX_INTENSITY = 0.4
#: THE TICK IS A STAND-IN AND THE ROW SAYS SO. `face_lock` is a camera fact on
#: the Pi (`body/sfx.py:58`) and the bank D3 wants does not exist yet, so the act
#: row carries `render: standin_tick` -- a rule recorded as untested rather than a
#: sound pretending to be the one the design asked for.
RENDER_STANDIN_TICK = "standin_tick"
SFX_FACE_LOCK = "face_lock"
#: Rung 3 never uses this tag however the valence reads: a surprise is a reflex
#: the body already owns (`SurprisedImpulseVoice`), and an INITIATION that looks
#: like a startle would read as the robot being alarmed by its own idea.
RUNG3_FORBIDDEN_TAG = "surprised"
#: `social.outcome`: scored ONLY on delivered acts, and on the LEVEL rather than
#: the edge -- a held gaze reads positive for as long as it is held, where an
#: edge would score the instant and miss the behaviour (plan C2's mutant).
OUTCOME = "social.outcome"
OUTCOME_POSITIVE = "positive"
OUTCOME_NEUTRAL = "neutral"
OUTCOME_NEGATIVE = "negative"
OUTCOME_VERDICTS: tuple[str, ...] = (OUTCOME_POSITIVE, OUTCOME_NEUTRAL,
                                     OUTCOME_NEGATIVE)
#: The posterior these rows belong to, IMPORTED FROM THE LAYER THAT LEARNS and
#: never respelled here (TASK 141 commit 2). `mind.receptivity` owns the two
#: names because it owns the counts they key; a kind spelled in two packages is
#: the `row_keys` pair this repo keeps honest only by a test, and 141 deleted
#: `RUNG_MAX_BUILT` for being exactly that shape.
#:
#: ANSWERED AND INITIATED ARE NEVER POOLED (design 3.4, HRI 8): the same act
#: answering a bid and starting one are different evidence about different
#: questions, and one posterior over both would learn neither.
POSTERIOR_ANSWERED = _receptivity.KIND_ANSWERED
POSTERIOR_INITIATED = _receptivity.KIND_INITIATED
POSTERIORS: tuple[str, ...] = _receptivity.KINDS
#: TASK 141 commit 2: below this ANSWERED mean the robot answers PLAINLY -- rung 1
#: becomes rung 0 -- and it never answers less than rung 0, because design section 4
#: makes reciprocity foundational: a person who looks is answered, however the
#: posterior reads. 0.40 is a two-thirds majority of negatives over the threshold's
#: own 30 rows (10 wins/20 losses reads 0.368, 12/18 reads 0.421 and does not fire),
#: so it takes a settled pattern and not a bad evening.
WELCOME_PLAIN_BELOW = 0.40
OUTCOME_KEYS = frozenset({
    "event", "ts", "act", "kind", "rung", "who", "verdict", "posterior",
    "window_s", "level",
    #: BRIEF 325: **THE AGENDA ORIGIN THAT RAISED THE ACT, SO THE GAINS FOLD
    #: NEVER JOINS BY TIMESTAMP.** `mind/motive_gains.py` folds one Beta
    #: posterior per origin over these rows, and before this key the only way to
    #: learn which origin an outcome belonged to was to find the `social.act`
    #: row nearest in `ts` -- a join across two clocks (139.3: `told_silent_at`
    #: is wall, `Gate._clock` is monotonic) that would be wrong in exactly the
    #: case the robot was busy. The field carries it instead, read off the act
    #: row, which `perform.rows_act` built from the DECISION.
    #:
    #: `""` when the act was not an agenda raise -- a glance, an emotion or a
    #: composed act -- for `ACT_KEYS`' own `origin` reason: a reading and not an
    #: absence, and present on every row because a key that appears only
    #: sometimes is a parser surprise.
    "origin",
    #: BRIEF 326: **WHICH INSTANT THE WINDOW OPENED AT**, one of
    #: `OUTCOME_WINDOW_FROMS`. A glance's window opens at the act, because the
    #: act IS the frame and it is over the moment it is sent. A REMARK's does
    #: not: `OUTCOME_WINDOW_S` is 4 s and a remark runs twenty, so a window
    #: opened at the act would score the robot's own talking as the answer.
    #: The field is on every row, not only the remark's, for the key-that-
    #: appears-sometimes reason one paragraph up -- and because the two
    #: populations are only comparable if a reader can tell which is which.
    "window_from",
    #: BRIEF 326: **WHICH OF THE THREE DECIDED THIS VERDICT**, one of
    #: `OUTCOME_VERDICT_BYS`. Before 326 there were two (the level, and the
    #: response decider above the floor) and the row named neither, so a
    #: census could not tell an engine verdict from a roster reading. 326 adds
    #: the third and the strongest -- a voice turn of HIS inside the window --
    #: and the field is what keeps the three legible rather than pooled.
    "verdict_by",
    #: BRIEF 632: CARRIED FROM THE ACT ROW. An outcome of a bid made at a
    #: raised engagement level is folded under `receptivity.ENGAGED_CELL` alone
    #: and never moves the quiet-room posterior for being approached.
    "engaged",
})

#: BRIEF 326: **THE TWO INSTANTS A WINDOW CAN OPEN AT.** Spelled as constants
#: and validated in `outcome_row`, in the same discipline as `OUTCOME_VERDICTS`
#: and `POSTERIORS`: a free string here would be two spellings of one fact the
#: first time a second caller appears.
OUTCOME_FROM_ACT = "act"
OUTCOME_FROM_SPEECH_END = "speech_end"
OUTCOME_WINDOW_FROMS: tuple[str, ...] = (OUTCOME_FROM_ACT, OUTCOME_FROM_SPEECH_END)

#: BRIEF 326: **THE THREE DECIDERS OF A VERDICT, IN PRECEDENCE ORDER.** A reply
#: beats the level and beats the engine: design 3.8's answered moment is the
#: lived one, and a person who ANSWERED cannot be scored negative because the
#: roster's attentive level happened to read False at the window's close (he
#: looked at his screen while replying). `level` is `verdict_for`, unchanged
#: since 141. `decider` is 158 D2's answer, used only where it was used before
#: -- consumed above its own floor.
OUTCOME_BY_REPLY = "reply"
OUTCOME_BY_LEVEL = "level"
OUTCOME_BY_DECIDER = "decider"
OUTCOME_VERDICT_BYS: tuple[str, ...] = (OUTCOME_BY_REPLY, OUTCOME_BY_LEVEL,
                                        OUTCOME_BY_DECIDER)

#: BRIEF 326: **HOW LONG A REGISTRATION WAITS FOR ITS RUN'S SPEECH TO END
#: BEFORE IT IS ABANDONED.** A remark's window opens at the falling edge of the
#: robot's own speech, and there are runs that never produce one: measured on
#: gx10-1's live store 2026-10-30, 13 of 294 delivered rung-4 acts have
#: `turns.speech_outcome = 'silent'` and 3 have none at all -- a run whose words
#: were admitted and whose audio never opened, so `SpeakingWriter.note` never
#: changed and no edge fired. Without a horizon those 5.4% would sit on the
#: awaiting map for the life of the process.
#:
#: **180 s, AND THE MARGIN IS THE MEASURED ONE.** The longest reply measured on
#: either box is 137.31 s of wall clock from the turn row to `audio.end`
#: (`bench/21/partB/12-turn-rows.txt` turn 2898, quoted by
#: `mind/residents.py`'s own speech-mark horizon), so this abandons nothing that
#: was still being spoken. It is a LEAK BOUND and never a verdict: an abandoned
#: registration writes no outcome row, because "the audio never happened" is not
#: evidence about how he received it.
AWAIT_SPEECH_END_S = 180.0
#: How long after a delivered act its outcome is read, on the LEVEL.
#:
#: **THIS IS THE FRAME'S WINDOW SINCE BRIEF 329 AND IT IS STILL 4.0.** A rung 0
#: to 3 act is sent and it is over, so the act and the end of the act are one
#: instant, and a turn of his four seconds after a GLANCE is him talking rather
#: than him answering (`bid.score`'s own precedence note). Decision 127 is about
#: replies; see `SPOKEN_OUTCOME_WINDOW_S`.
OUTCOME_WINDOW_S = 4.0
#: **BRIEF 329: HOW LONG A SPOKEN ACT WAITS FOR HIS REPLY.**
#:
#: RYAN, DECISION 127, HIS OWN WORDS: "Learning from your replies: four seconds
#: for a reply is too short, make it 10 seconds."
#:
#: Used for every SPEECH-END entry -- the registration's due instant, the row's
#: `window_s`, and the one `_WindowRead` 327 hands to the decider and to the
#: reply branch alike -- and for nothing else. The number it replaced was
#: `OUTCOME_WINDOW_S`, which `bid.register`'s own note says was sized for a
#: glance, so the window a remark was scored over had never had a ruling of its
#: own behind it.
#:
#: IT IS NOT THE NO-AUDIO ABANDON. `AWAIT_SPEECH_END_S` (180 s) bounds a
#: registration whose speech never ENDED and writes no row; this bounds a
#: window that is open. The two are read together often enough that the
#: distinction is written at both.
SPOKEN_OUTCOME_WINDOW_S = 10.0

#: TASK 166: how many TICKS an act may wait for the response decider's answer
#: before its posterior is scored on the live verdict anyway.
#:
#: **THREE, AND THE REASON IS THE TWO CADENCES EITHER SIDE OF IT.** The engine
#: answers in p50 109 ms / p95 114 ms (results 157) and the social tick runs on
#: the scene's own changes, about a second apart when anybody is present, so ONE
#: tick is enough whenever the service is healthy and the second and third are
#: for a service that is restarting or loading. Past that the service is down,
#: and the live verdict is the honest answer rather than a posterior held open:
#: `Answerer.verdict_gave_up` counts those and is the only place it shows.
#:
#: It is a count of ASKS and not a wall bound on purpose. The tick's own period
#: is not a constant anywhere -- it is whatever the scene does -- so a seconds
#: bound would be a number with no cadence behind it, and the quantity that
#: matters is how many chances the answer had.
DEFER_MAX_ASKS = 3

#: An attentive episode must last this long before rung 1 is added to rung 0
#: (design 3.4: "antennas at rung 1 if the episode lasts >= 2 s").
EPISODE_RUNG1_S = 2.0

#: Per-person, after an act, so a person who keeps glancing is not answered on
#: every glance. Not a daily cap (D2's ruling). **BRIEF 484 (12): PRESSURE,
#: NOT A 30 s REFRACTORY** (decisions 83 and 187): the last act on a person
#: leaves `ACT_W` halving every `ACT_COOLDOWN_S` (the old refractory, kept as
#: the half-life so the persisted `cooldowns` keep their meaning: `at + 30`).
#: An opening is answered while its want clears it: 1 for a glance, plus one
#: per `EPISODE_RUNG1_S` the attentive episode has lasted, so a glance waits
#: the old 30 s and a look he holds two seconds clears it at any time. Nobody
#: takes a wordless answer up, so it has no answered half-life.
ACT_COOLDOWN_S = 30.0
ACT_W = 2.0


__all__ = [
    "ADDRESSING_BY_ADDRESSED",
    "ADDRESSING_BY_UNANSWERED",
    "ADDRESSING_BY_ARRIVAL",
    "ADDRESSING_WHY_NO_WHO",
    "ADDRESSING_WHY_NOBODY_VISIBLE",
    "ADDRESSING_WHY_NAME_MENTIONED",
    "ADDRESSING_BY_DECAY",
    "ADDRESSING_BY_DEPARTURE",
    "ADDRESSING_BY_DISMISSAL",
    "ADDRESSING_BY_MUTE",
    "ADDRESSING_BY_NAME",
    "ADDRESSING_BY_UNMUTE",
    "ADDRESSING_BY_REMARK",
    "ADDRESSING_BY_REPLY",
    "ADDRESSING_BY_QUESTION",
    "ADDRESSING_BY_SPOKE",
    "ADDRESSING_BY_SILENCE",
    "ADDRESSING_BY_WAKE",
    "ADDRESSING_CHARS",
    "ADDRESSING_CLOSED",
    "ADDRESSING_EVENT",
    "ADDRESSING_FROM",
    "ADDRESSING_KEY",
    "ADDRESSING_OPEN",
    "ADDRESSING_OPENED_BY",
    "ADDRESSING_OPENING",
    "ADDRESSING_OVERHEARD",
    "ADDRESSING_REASON",
    "ADDRESSING_REASONS",
    "WINDOW_NONE_BID",
    "WINDOW_NONE_EMPTY_ROOM",
    "WINDOW_NONE_REASONS",
    "WINDOW_NONE_REFUSED",
    "WINDOW_NONE_UNDELIVERED",
    "WINDOW_NONE_WORDLESS",
    "WINDOW_OPENERS",
    "WINDOW_SPOKEN_RUNGS",
    "WHO_SOURCES",
    "WHO_SOURCE_ITEM",
    "WHO_SOURCE_KNOWN_PRESENT",
    "WHO_SOURCE_LOOK",
    "WHO_SOURCE_NONE",
    "ADDRESSING_WHO_SOURCE",
    "ADDRESSING_ROBOT_TOKEN",
    "ADDRESSING_ABSENT_FOR_S",
    "ADDRESSING_ROSTER",
    "ADDRESSING_ROW_KEYS",
    "ADDRESSING_RUN_ID",
    "DISMISSAL_EVENT",
    "DISMISSAL_PHRASE_INDEX",
    "DISMISSAL_CHARS",
    "DISMISSAL_WHO",
    "DISMISSAL_VERDICT",
    "DISMISSAL_P",
    "DISMISSAL_MS",
    "DISMISSAL_FALLBACK",
    "DISMISSAL_WITHDREW",
    "DISMISSAL_FOR_S",
    "DISMISSAL_BRANCH",
    "DISMISSAL_BRANCH_CONFIRMED",
    "DISMISSAL_BRANCH_HEDGE",
    "DISMISSAL_BRANCH_NO_ANSWER",
    "DISMISSAL_BRANCH_UNREACHABLE",
    "DISMISSAL_BRANCH_UNCONFIGURED",
    "DISMISSAL_BRANCHES",
    "DISMISSAL_ROW_KEYS",
    "DISMISSAL_ROUTE",
    "DISMISSAL_ROUTE_PHRASE",
    "DISMISSAL_ROUTE_TOOL",
    "ADDRESSING_SINCE",
    "ADDRESSING_SPOKE_AT",
    "ADDRESSING_ABSENT_SINCE",
    "ADDRESSING_STATE",
    "ADDRESSING_STATES",
    "ADDRESSING_STATE_KEYS",
    "ADDRESSING_BASE_KEY",
    "ADDRESSING_BASES",
    "ADDRESSING_BASE_SPEAKER",
    "ADDRESSING_BASE_GATEWAY",
    "ADDRESSING_SPEAKING_SINCE",
    "ADDRESSING_RENEWAL",
    "ADDRESSING_DOUBT",
    "ADDRESSING_DOUBT_AT",
    "ADDRESSING_BY_DOUBT",
    "ADDRESSING_SPEAKING_RUN",
    "ADDRESSING_RENEWALS",
    "ADDRESSING_RENEWAL_HIS",
    "ADDRESSING_RENEWAL_ANSWER",
    "ADDRESSING_RENEWAL_REPLIED",
    "ADDRESSING_RENEWAL_SPENT",
    "ADDRESSING_LINES",
    "ADDRESSING_LINE_REPLY",
    "ADDRESSING_LINE_CUT",
    "ADDRESSING_LINE_NOT_A_REPLY",
    "ADDRESSING_EVIDENCE_GAZE",
    "ADDRESSING_WHY_RENEWED",
    "ADDRESSING_WHY_UNRENEWED",
    "ADDRESSING_WHY_SECOND_VOICE",
    "ADDRESSING_WHY_NAMES_ANOTHER",
    "ADDRESSING_SPOKE_BASE",
    "ADDRESSING_SPOKE_RUN",
    "ADDRESSING_TO",
    "ADDRESSING_TOKEN",
    "ADDRESSING_WHO",
    "ADDRESSING_WHYS",
    "ADDRESSING_WHY_CANNOT_TELL",
    "ADDRESSING_WHY_CLOSED",
    "ADDRESSING_WHY_IN_FLIGHT",
    "ADDRESSING_WHY_OPEN",
    "ADDRESSING_WHY_OVERHEARD",
    "ACT",
    "RUNG3_FORBIDDEN_TAG",
    "SFX_FACE_LOCK",
    "WELCOME_PLAIN_BELOW",
    "RENDER_STANDIN_TICK",
    "RUNG3_MAX_INTENSITY",
    "RUNG2_INTENSITY",
    "RUNG_VALENCE",
    "RUNG_COMPOSED",
    "ACT_COMPOSED",
    "ACTIVITY_CADENCE_S",
    "ACT_COOLDOWN_S",
    "ACT_W",
    "ACT_EMOTION",
    "ACT_GLANCE",
    "ACT_KEYS",
    "ACT_OPEN",
    "ADDRESS_LOOKS",
    "ADDRESS_LOOK_LAST_SEEN",
    "ADDRESS_LOOK_LIVE",
    "ADDRESS_LOOK_NONE",
    "ACT_WORDS",
    "KIND_FOR_RUNG",
    "ACT_KEYS",
    "ACT_KINDS",
    "INTERPRET_KINDS",
    "INTERPRET_NOTE_CHARS",
    "INTERPRET_UNCLEAR",
    "L4",
    "L4_ANSWERED_HL_S",
    "L4_HL_S",
    "L4_W",
    "L4_INTERPRET",
    "L4_JOBS",
    "L4_ROW_KEYS",
    "L4_THOUGHT",
    "L4_WINDOW_S",
    "L4_WORDS",
    "ACT_MULL",
    "BUILT_RUNGS",
    "RUNG_MULL",
    "RUNG_OPEN",
    "RUNG_WORDS",
    "SUBMIT",
    "SUBMIT_ROW_KEYS",
    "ACT_RUNGS",
    "AMBIENT_ID_WANT",
    "AMBIENT_QUIET_S",
    "AMBIENT_SUPPRESS_N",
    "AMBIENT_W",
    "AMBIENT_WANT",
    "ATTENTIVE_AWAY_S",
    "ATTENTIVE_HELD_S",
    "CONVERSATION_ACTIVE_STATES",
    "CONVERSATION_IDLE",
    "CONVERSATION_SPEAKING",
    "CONVERSATION_STATES",
    "CONVERSATION_TO_ROBOT",
    "CONVERSATION_TO_ROOM",
    "ENDED_QUIET_S",
    "EPISODE_RUNG1_S",
    "FOCUS_ADDRESSED",
    "FOCUS_ANSWERED_BID",
    "FOCUS_BANDS",
    "FOCUS_LOOK_CURVE",
    "FOCUS_LOOK_FLOOR_S",
    "FOCUS_LOOK_FULL",
    "FOCUS_LOOK_FULL_S",
    "FOCUS_OWN_THOUGHT",
    "FOCUS_OWN_THOUGHT_REACHES",
    "FOCUS_RAISED_LOOK",
    "FOCUS_RAISED_OWN_THOUGHT",
    "FOCUS_RAISE_ADDS",
    "FOCUS_BAND_HIGH",
    "FOCUS_BAND_SILENT",
    "FOCUS_BAND_TRAILING",
    "AVAILABILITY_FOCUSED",
    "AVAILABILITY_IDLE",
    "FOCUS_FOLLOW_CROSS_S",
    "FOCUS_FOLLOW_F",
    "FOCUS_HALF_LIFE_S",
    "FOCUS_RAISED_ADDRESSED",
    "FOCUS_RAISED_ANSWERED_BID",
    "FOCUS_RAISED_REASONS",
    "FOCUS_RAISED_REPLY",
    "FOCUS_ROW",
    "FOCUS_ROW_KEYS",
    "FOCUS_TRAILING_F",
    "GAZE_POLICY",
    "GAZE_ASIDE_CONVERSATION",
    "GAZE_ASIDE_RETURN_DEG",
    "GAZE_POLICY_KEYS",
    "GAZE_POLICY_BEST_BAND",
    "GAZE_POLICY_BEST_F",
    "GAZE_POLICY_BEST_WHO",
    "GAZE_POLICY_PRESENT_N",
    "OPENNESS_WHYS",
    "ID_RUNG_PREFIX",
    "key_rung",
    "OPENNESS_WHY_ACTIVITY",
    "OPENNESS_WHY_BELOW_EDGE",
    "OPENNESS_WHY_FOCUS",
    "OPENNESS_WHY_NOBODY_PRESENT",
    "OPENNESS_WHY_REST",
    "OPENNESS_WHY_WITHDRAWN",
    "GLANCE_ASIDE_DWELL_S",
    "GLANCE_ASIDE_HIGH_S",
    "ASIDE_WINDOW_PERIODS",
    "ASIDE_WINDOW_S",
    "GLANCE_ASIDE_SPEAKING_MUL",
    "GLANCE_ASIDE_TRAILING_S",
    "IDENTITY_ANON",
    "IDENTITY_CLASSES",
    "IDENTITY_NAMED",
    "IDENTITY_STRANGER",
    "INTERRUPTIBLE_FREE",
    "INTERRUPTIBLE_FREE_AT",
    "INTERRUPTIBLE_OCCUPIED",
    "INTERRUPTIBLE_OCCUPIED_AT",
    "INTERRUPTIBLE_UNKNOWN",
    "INTERRUPTIBLE_WORDS",
    "MOMENT_FOCUS_KEYS",
    "MOMENT_KEYS",
    "MOMENT_OPTIONAL_KEYS",
    "DECLINE_ASLEEP",
    "DECLINE_QUIET",
    "DECLINE_REASONS",
    "DECLINE_SPEAKING",
    "GATE_REFUSALS",
    "INITIATE",
    "INITIATE_KEYS",
    "INITIATE_KIND_DECLINED",
    "INITIATE_KIND_OCCASION",
    "PRESSURE_CEILING",
    "PRESSURE_CEILING_KEYS",
    "MOMENT_STATE",
    "MIGRATION_CURSOR_STATE",
    "OPENING",
    "OPENING_ACTIVITY_CHANGE",
    "ARRIVAL_REGREET_S",
    "WHY_SCENE_ARM",
    "WHY_MUSIC_START",
    "OPENING_AMBIENT_GATE",
    "OPENING_QUIET_SETTLED",
    "OPENING_NOTICED",
    "PAUSE_AFTER_SPEECH_S",
    "WORDLESS_OPENINGS",
    "OPENING_ARRIVAL",
    "OPENING_ATTENTIVE",
    "OPENING_KEYS",
    "OPENING_KINDS",
    "OPENING_PAUSE_AFTER_SPEECH",
    "OPENNESS_ABSORBED",
    "OPENNESS_AVAILABLE",
    "OPENNESS_ENGAGED",
    "OPENNESS_RESTING",
    "OPENNESS_ROW",
    "OPENNESS_ROW_KEYS",
    "OPENNESS_STATES",
    "OPENNESS_WITHDRAWN",
    "OUTCOME",
    "OUTCOME_KEYS",
    "OUTCOME_NEGATIVE",
    "OUTCOME_NEUTRAL",
    "OUTCOME_POSITIVE",
    "OUTCOME_VERDICTS",
    "OUTCOME_WINDOW_S",
    #: BRIEF 329: the frame's window above, the spoken act's here.
    "SPOKEN_OUTCOME_WINDOW_S",
    "OUTCOME_WINDOW_FROMS",
    "OUTCOME_FROM_ACT",
    "OUTCOME_FROM_SPEECH_END",
    "OUTCOME_BY_REPLY",
    "OUTCOME_BY_LEVEL",
    "OUTCOME_BY_DECIDER",
    "OUTCOME_VERDICT_BYS",
    "AWAIT_SPEECH_END_S",
    "POSTERIORS",
    "POSTERIOR_ANSWERED",
    "POSTERIOR_INITIATED",
    "RUNG_EMOTION",
    "RUNG_GLANCE",
    "SCENE_ACTIVITY",
    "SCENE_CONVERSATION_KEYS",
    "SCENE_INTERRUPTIBLE",
    "SCENE_KEYS",
    "SCENE_PERSON_KEYS",
    "PERCEPTION_SOURCE",
    "SCENE_SESSION",
    "SCENE_STATE",
    "SOURCE",
    "UNKNOWN",
]
