"""The `social` ledger rows' names, one constant per name, shared by writer and reader.

CLAUDE.md: "a reader and a writer share the key as one constant, never as two
strings." Every row here is written under `source = SOURCE` (migration 0018)
and carries kinds, rungs, times and target keys, never words
(`docs/architecture/social-autonomy-design.md`, 3.9).
"""

from __future__ import annotations

#: The ledger source (migration 0018). Kept out of recall's `LEDGER_SOURCES`.
SOURCE = "social"

#: A1: the gaze policy changed. Keys: `event`, `policy`, `from`, and `who`,
#: `dwell_s`, `ttl_s` when the policy carries them (`gaze_policy.describe`).
GAZE_POLICY = "social.gaze_policy"

#: The keys a `GAZE_POLICY` row may carry, for the round-trip test.
GAZE_POLICY_KEYS = frozenset({"event", "policy", "from", "who", "dwell_s", "ttl_s"})

# ------------------------------------------------------------------ task 131
# B1: the scene and its openings. Design 3.2, with the feed corrected against
# the code on 2026-10-02 (the hook is `(table, key)` on table `state`, and it
# can fire off the loop -- see `scene.py`'s header).

#: `state.social.scene`: the scene as the brain last computed it. Written on
#: CHANGE, not on every `room_now`, so the row's `ts` is when the scene moved
#: and not when perception last wrote.
SCENE_STATE = "social.scene"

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

#: `social.opening` ledger rows: a moment at which the robot COULD speak. B1
#: writes them and nothing reads them yet -- the row is the measurement that
#: decides whether the detector is worth acting on, and acting is C1's.
OPENING = "social.opening"

#: The opening kinds B1 detects, CLOSED. The activity change waits for task 132;
#: a departure and "the room went quiet" are not in B1 (brief, Not in scope).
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
OPENING_KINDS: tuple[str, ...] = (
    OPENING_ATTENTIVE, OPENING_ARRIVAL, OPENING_PAUSE_AFTER_SPEECH,
    OPENING_AMBIENT_GATE, OPENING_ACTIVITY_CHANGE,
)

# ---- the windows the detectors measure over. NOT env knobs (brief 131's
# ruling, 2026-10-02): a knob here would be a second place to look when the
# opening rate is wrong, and the rate is the thing being measured.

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
ENDED_QUIET_S = 25.0

#: An ambient gate row is an opening only if the room has been quiet this long,
#: and the next two inside this window are suppressed -- the gate fires on its
#: own cadence and three openings in a minute would be the detector counting the
#: gate rather than the room.
AMBIENT_QUIET_S = 300.0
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

__all__ = [
    "ACTIVITY_CADENCE_S",
    "AMBIENT_QUIET_S",
    "AMBIENT_SUPPRESS_N",
    "ATTENTIVE_AWAY_S",
    "ATTENTIVE_HELD_S",
    "CONVERSATION_IDLE",
    "CONVERSATION_SPEAKING",
    "CONVERSATION_STATES",
    "CONVERSATION_TO_ROBOT",
    "CONVERSATION_TO_ROOM",
    "ENDED_QUIET_S",
    "GAZE_POLICY",
    "GAZE_POLICY_KEYS",
    "IDENTITY_ANON",
    "IDENTITY_CLASSES",
    "IDENTITY_NAMED",
    "IDENTITY_STRANGER",
    "OPENING",
    "OPENING_AMBIENT_GATE",
    "OPENING_ARRIVAL",
    "OPENING_ACTIVITY_CHANGE",
    "OPENING_ATTENTIVE",
    "OPENING_KEYS",
    "OPENING_KINDS",
    "OPENING_PAUSE_AFTER_SPEECH",
    "SCENE_ACTIVITY",
    "SCENE_CONVERSATION_KEYS",
    "SCENE_INTERRUPTIBLE",
    "SCENE_KEYS",
    "SCENE_PERSON_KEYS",
    "SCENE_STATE",
    "SOURCE",
    "UNKNOWN",
]
