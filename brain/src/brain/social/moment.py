"""TASK 135 PART A, plan C1: openness, focus, and `state.social.moment`.

WHAT THIS MODULE IS. The robot's own side of the social state: how open it is
(design 3.3's five states), how engaged it is with each present person (3.1's
focus level `F`), and the bookkeeping C2 and phase D read. It holds the
VARIABLES and their PERSISTENCE; the rendering table turns them into a gaze
policy and nothing here pushes a frame.

**NOTHING HERE SPEAKS OR MOVES BY ITSELF.** It decides a policy and hands it to
`GazeRelay.set_policy` (`gaze_relay.py:636`, A1's own seam -- C1 adds no seam),
and the relay is the one writer of the gaze slot. Both knobs default off.

FOUR DEVIATIONS FROM THE PLAN'S C1 TEXT, each a ruling already taken:

  1. THE EXPLORE BANDS ARE RYAN'S AND ARE NAMED, NOT RESTATED. He asked on
     2026-10-02 for the idle head to be halved (RYAN-DECISIONS 32): "the pause
     between looks doubles (it was 4 to 10 seconds, becomes 8 to 20)". That
     landing is gx10-1's and at the time of writing is held, so this module
     imports `EXPLORE_PERIOD_S`, `CHECKIN_S` and `CHECKIN_DWELL_S` from
     `gaze_policy` and restates no number -- the table follows the halving the
     moment it lands, with no edit here. The SLEW is deliberately not referenced
     at all: it is the relay's business, and its constants do not exist in this
     tree yet.
  2. REST SCALES AND THEN SILENCES EVERY IDLE POLICY (s2.3, RYAN-DECISIONS 33).
     The factor is `1 - depth` read from the in-process `RestScalar`, never from
     the `body.rest` row: one reader, and the row is a record rather than a
     source. At `resting` the openness IS `resting`, `Orient` is off and this
     module pushes nothing.
     **CORRECTED 2026-10-03 (133 A.2, results 130 s5.7): the ~100 is the RE-ADMISSION
     LOOP'S figure, not attention's.** Three samples, gx10-1's: a1a2 101 enters / 211
     flips in 2 h (2.09 per enter), a quiet present hour 6 / 15 (2.50), a second present
     hour 62 / 117 (1.89). Per HOUR spans 15 to 117 and tracks the enter rate (6 to 62
     an hour); per ENTER spans only 1.89 to 2.50, so per-enter is the quantity that
     survives and an hourly rate is not a design constant. **The reasoning below holds
     whatever the rate is**: the rule is to read the opening ROW and never the raw flip,
     which is true at 117 an hour and at 15.
  3. THE ATTENTIVE OPENING CARRIES ITS HOLD (131). C2 fires on the
     `social.opening` ROW, never on `person.attentive_flip`, so the ~100 raw
     flips an hour (results 130 s1) never reach a policy.
  4. `interruptible` IS A PASS-THROUGH (131 B1.1). The table maps VALUES to
     openness with an explicit anything-else arm, because task 132 may re-ask
     the question as a three-level word and a threshold at 0.5 would then
     compare a string with a float.
"""

from __future__ import annotations

import datetime as _dt
import logging
import math
import random
import re
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

#: TASK 136 D2: the gate's arithmetic, imported rather than re-implemented. The
#: import is lazy-free (module level) because every tick needs it and `mind` is a
#: hard dependency of the brain already.
from mind import gate as gate_math
from mind import receptivity

from ..body.gaze_policy import (
    BUCKET_RANGE_DEG,
    CHECKIN_DWELL_S,
    CHECKIN_S,
    EXPLORE_PERIOD_S,
    N_BUCKETS,
    Away,
    Explore,
    Follow,
    Policy,
)
from . import overheard_talk, rows

log = logging.getLogger("brain.social.moment")

#: The `writer` on every row this module writes.
WRITER = "brain.social.moment"

#: The knob, in the ALLOWLIST form (`app._on`): only 1, true, yes and on turn it
#: on, so a typo leaves it off. Every older `BRAIN_*` flag is a denylist and
#: fails the other way (CLAUDE.md, 2026-10-02).
MOMENT_ENV = "BRAIN_SOCIAL_MOMENT"


# ---------------------------------------------------------------- focus
#
# Pure functions of readings already taken, so every clause can be driven
# without a store, a loop or a clock.


def decay(f: float, elapsed_s: float, *, half_life_s: float = rows.FOCUS_HALF_LIFE_S) -> float:
    """`F` after `elapsed_s` of silence. A half-life, not a linear ramp.

    Design 3.1's 20 s half-life, which is what makes the numbers in the table
    mean what the design says they mean: a conversation that stops leaves
    `follow` in about 15 s (0.6 of 1.0) and reaches `explore` by about 40 s
    (0.25), "close to the scene's `ended` field at 25 s".
    """
    if elapsed_s <= 0.0:
        return max(0.0, min(1.0, float(f)))
    return max(0.0, min(1.0, float(f) * math.pow(0.5, elapsed_s / float(half_life_s))))


def band(f: float) -> str:
    """Which of design 3.1's three rows `f` is in. The ONE place the edges live."""
    if f >= rows.FOCUS_FOLLOW_F:
        return rows.FOCUS_BAND_HIGH
    if f >= rows.FOCUS_TRAILING_F:
        return rows.FOCUS_BAND_TRAILING
    return rows.FOCUS_BAND_SILENT


def _band_rank(name: str) -> int:
    """How strong a band is, as a number. HIGHER IS STRONGER. Task 242.

    `rows.FOCUS_BANDS` is declared strongest-first, so the rank is read off its
    position and the EDGES stay in `band()` alone -- a second expression over
    the same quantity is how `bid.py:316` and `submit.py:139-140` came to
    disagree about one robot.

    A name this tuple does not hold ranks below all of them, `key_rung`'s
    reason: this feeds a comparison inside a gaze decision and must not raise.
    """
    try:
        return len(rows.FOCUS_BANDS) - rows.FOCUS_BANDS.index(name)
    except ValueError:
        return -1


def hold_window_s(f: float, *, half_life_s: float = rows.FOCUS_HALF_LIFE_S) -> float:
    """Seconds until `f` decays OUT OF THE TRAILING BAND. `decay`'s inverse.

    **THIS IS THE IDLE PERIOD, AND IT IS DERIVED AND NEVER TYPED** (brief 146's
    acceptance, as amended by gx10-2's 142 Part 2 reading). Ryan's words are
    "only after periods of idle should it start looking around", and the instant
    looking around RESUMES is the instant `render` stops returning `Follow`,
    which is `F` crossing `FOCUS_TRAILING_F` and not `FOCUS_FOLLOW_F`:

        F crosses FOCUS_FOLLOW_F   0.60  at  300.0 s  -- the ENGAGED openness
                                                         is let go of, and
                                                         `render`'s trailing arm
                                                         STILL returns Follow
        F crosses FOCUS_TRAILING_F 0.25  at  814.1 s  -- `render` stops
                                                         returning Follow at all

    The two differ by eight and a half minutes, and brief 142 Part 2 and brief
    146's first draft both named the first where they meant the second. A test
    that waits 300 s and expects explore finds Follow and fails for the right
    reason -- or, worse, gets "fixed" by loosening its assertion.

    From `f == 1.0` this is `FOCUS_HALF_LIFE_S * log2(1 / FOCUS_TRAILING_F)`,
    which today is 814.14 s. **Nothing in this repo may type that number**:
    `FOCUS_HALF_LIFE_S` went 20.0 -> 407.07 and `EXPLORE_PERIOD_S` went (8,20)
    -> (16,40) within four days, two tests went red on exactly that, and 142's
    own prose still quotes 20.0 in a section nobody re-derived.

    A level already at or under the trailing edge returns 0.0 -- "the window has
    closed" -- rather than a negative, so a caller can add it to a clock reading
    without checking the sign.
    """
    if f <= rows.FOCUS_TRAILING_F:
        return 0.0
    return float(half_life_s) * math.log2(float(f) / rows.FOCUS_TRAILING_F)


def raise_to(f: float, reason: str, *, amount: float | None = None) -> float:
    """`F` after an interaction. Addressed or a reply SETS 1; an answered bid ADDS.

    The asymmetry is the design's and it matters: being spoken to is not a
    quantity that accumulates, while answering a bid is a nudge toward
    engagement that several of in a row should be able to reach.

    **A LOOK IS HERE NOW, AND IT WAS NOT, AND THAT IS RYAN'S CALL AND NOT A
    LOOSENING** (task 142 Part 2). Design 3.1 said "A look from him in silence is
    answered with a `glance`, which does not raise `F`; only an exchange does", and
    this function's closed vocabulary was the pin on it. RYAN-DECISIONS 43
    (2026-10-05, unprompted, verbatim) names three further inputs in his own words:
    "noticing attention from a person (looking at the robot), hearing sound from a
    person, or it's own thoughts about a present person". His ruling is three days
    newer than the sentence it overturns, and CLAUDE.md's rule for two design
    statements that disagree is to check RYAN-DECISIONS before calling either open.
    The glance half of 3.1 stands: a look is still ANSWERED with a glance.

    So the vocabulary is still closed and still the pin -- it is five names now and a
    sixth still raises `ValueError`. The ADDS come from `rows.FOCUS_RAISE_ADDS` rather
    than being listed here, because the set of adding reasons and their amounts spelled
    in two places is the `row_keys` pair with nothing holding it equal.

    **AND A LOOK'S AMOUNT IS NO LONGER A CONSTANT (TASK 227, RYAN-DECISIONS 93).** It is
    `look_credit(held_s)` on the scene's own hold, so `FOCUS_RAISED_LOOK` is NOT in
    `rows.FOCUS_RAISE_ADDS` and this function REQUIRES `amount` for it. A default here
    -- 0.0 or the saturated credit -- would be the getattr-default fault in arithmetic:
    a caller that forgot to measure the hold would be indistinguishable from a glance
    that earned nothing, for ever and in the quiet direction. It raises instead.
    """
    if reason in (rows.FOCUS_RAISED_ADDRESSED, rows.FOCUS_RAISED_REPLY):
        return 1.0
    if reason == rows.FOCUS_RAISED_LOOK:
        if amount is None:
            raise ValueError(
                "a look's amount is the HELD duration's credit "
                "(`look_credit`), and it has no default: pass `amount=`")
        return max(0.0, min(1.0, float(f) + float(amount)))
    adds = rows.FOCUS_RAISE_ADDS.get(reason)
    if adds is not None:
        return max(0.0, min(1.0, float(f) + adds))
    raise ValueError(f"not a reason F rises for: {reason!r}")


def look_credit(held_s: float) -> float:
    """What one attentive episode held `held_s` seconds has earned IN TOTAL.

    **TASK 227 / RYAN-DECISIONS 93, and the shape is Ryan's sentence.** "A brief glance
    should barely register. Prolonged looking for 5-10 seconds might strongly increase
    it's rate" (2026-10-18 22:3xZ, verbatim). Before 227 a look was a flat
    `FOCUS_LOOK` 0.2 per EPISODE EDGE, so his 0.89 s flap of perception's flag earned
    what ten seconds of looking earned, 31 times in fifty minutes.

        credit(h) = FOCUS_LOOK_FULL * x ** FOCUS_LOOK_CURVE
        x         = clamp((h - FOCUS_LOOK_FLOOR_S)
                          / (FOCUS_LOOK_FULL_S - FOCUS_LOOK_FLOOR_S), 0, 1)

    with today's constants (floor 2.0 s, full 5.0 s, full credit 0.6, curve 2.0):

        1 s  -> 0.0000   the band stays SILENT; a glance earns NOTHING, not a little
        2 s  -> 0.0000   the floor itself
        3 s  -> 0.0667   silent
        4 s  -> 0.2667   trailing
        5 s  -> 0.6000   FOLLOW, by construction -- `FOCUS_LOOK_FULL` is the band edge
        60 s -> 0.6000   saturated, so a minute of staring is one held look and no more

    **IT IS A TOTAL AND NOT AN INCREMENT, and that is what makes it tick-rate
    independent.** `MomentTask._raise_for_looks` pays only the DIFFERENCE between this
    and what the current episode has already been credited, so a 1 Hz tick and a 5 Hz
    tick leave the same level -- which the per-edge raise could only do by refusing to
    look at the duration at all. A rate expressed per tick is the "a rate over an
    edge-driven writer" fault waiting for the loop period to change.

    **THE SHAPE IS CONVEX ON PURPOSE**: `d(credit)/d(held)` is 0 at the floor and
    greatest at saturation, which is the arithmetic of "attentive should accelerate".
    A negative or unreadable hold earns 0.0 rather than raising: the scene's
    `attentive_since` is `None` when it did not say, and the caller skips that case
    before it ever gets here, but a float that went backwards inside an episode is a
    reading and not a credit.
    """
    try:
        held = float(held_s)
    except (TypeError, ValueError):
        return 0.0
    span = rows.FOCUS_LOOK_FULL_S - rows.FOCUS_LOOK_FLOOR_S
    if not span > 0.0:
        #: A floor at or past saturation is a misconfiguration, not a cliff: the
        #: look is all-or-nothing at the floor rather than dividing by zero.
        return rows.FOCUS_LOOK_FULL if held >= rows.FOCUS_LOOK_FULL_S else 0.0
    x = (held - rows.FOCUS_LOOK_FLOOR_S) / span
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return rows.FOCUS_LOOK_FULL
    return rows.FOCUS_LOOK_FULL * math.pow(x, rows.FOCUS_LOOK_CURVE)


def his_onset(conversation: Mapping[str, Any]) -> bool:
    """BRIEF 387: is the speech ONSET under way his -- busy, and not ruled overheard?

    `onset_busy` is the microphone's effective onset, which any voice in the room
    drives: the "Fix You" lyrics of 2026-11-06 (18:03-18:51Z) held it busy for
    most of 48 minutes, because an utterance the classifier stores as
    `overheard` buys no run and so nothing clears the onset before its 30 s
    ceiling. The onset still counts UNTIL THE CLASSIFIER HAS SPOKEN, so nothing
    talks over a turn that has not been ruled; once the scene's
    `onset_overheard` says it was ruled overheard it is not his. A new onset is
    a new ruling. A missing `onset_overheard` (a row written before 387) is
    "not ruled", which is the deferring direction.
    """
    if not isinstance(conversation, Mapping):
        return False
    return (bool(conversation.get("onset_busy"))
            and not bool(conversation.get("onset_overheard")))


def his_turn_live(conversation: Mapping[str, Any]) -> bool:
    """Is the conversation the scene is reporting HIS? TASK 227 STEP 1.

    **RYAN-DECISIONS 93: "only your turn resets focus (the robot's own greetings and
    remarks no longer do)".** `_raise_focus` set `F` to 1.0 on the scene's conversation
    STATE, and both of the states it fires on can be produced by the robot talking to
    itself:

      `speaking`  is `speaking_state.writer().describe()["busy"]`, a BARE BOOLEAN about
                  the robot's own audio going out. It carries no source, no role and no
                  session -- the row underneath it has `session_id` and `run_id`, and
                  the scene projects neither -- so a presence greeting, a social remark
                  and an inner-life remark are all indistinguishable from a reply here.
      `to_robot`  is `runs_in_flight > 0 or onset_busy` on `rows.SCENE_SESSION`, and a
                  social remark (`social/submit.remark_turn`) and a presence greeting
                  (`mind_loop/loop.py:1155`) are BOTH submitted on that same `reachy`
                  session, so each of them puts a run in flight and reads as his turn.
                  (The inner life's own pass is already excluded, on the session, by
                  task 220.)

    So neither state is evidence about WHOSE turn it is, and the brief's "a turn whose
    `source` is in `HIS_TURN_SOURCES`" has no turn and no source to read at that call
    site. The evidence that does exist is on the row already, and it is the scene's,
    filtered by that very owner:

      `onset_busy`               the microphone's effective onset. Only a PERSON drives
                                 it; the robot's own audio is `speaking`, never this.
      `since_last_turn_end_s`    the age of the newest `turns` row with
                                 `role=TURN_ROLE_HIS` AND `source IN HIS_TURN_SOURCES`
                                 on this session (`SceneTask._since_last_turn_end`,
                                 task 220). The robot's own rows carry `social`,
                                 `presence`, `iv_proposal*` or NULL and cannot reach it.

    **`None` IS "NO EVIDENCE", AND IT ANSWERS FALSE.** A missing key and "no turn of his
    has ever been seen" are the same answer here on purpose, and it is the fail-closed
    one: the level is not reset by something we cannot attribute to him. That is the
    opposite direction from a `.get(..., 0.0)`, which would read every absence as a turn
    that just ended.

    The window is `rows.ENDED_QUIET_S`, the scene's OWN definition of when a
    conversation is over -- not a new knob, and not one of RYAN-DECISIONS 95's five.
    Inside it the robot's reply IS his exchange, which is why step 1 needs no separate
    allowance for a reply: his turn that caused it is what the window sees.
    """
    if not isinstance(conversation, Mapping):
        return False
    if his_onset(conversation):
        return True
    since = conversation.get("since_last_turn_end_s")
    if not isinstance(since, (int, float)) or isinstance(since, bool):
        return False
    return float(since) <= rows.ENDED_QUIET_S


def focus_keys(*, resolved: Sequence[str], present: Sequence[str]) -> list[str]:
    """Which PERSON KEYS a turn raises focus on. TASK 142 PART 0, ruled.

    **THE THREE KEY SPACES DISAGREE, AND THIS FUNCTION IS WHERE THAT IS FACED.**

      ``turns.speaker``            ``speaker_1`` / ``speaker_2`` -- the diarizer's
                                   own tag, a label on a voice.
      ``room_now.identity_states`` ``{"Ryan": "present"}`` -- keyed by BARE NAME.
      the social layer's `present` ``id:Ryan``, ``anon:450ed9`` -- PERSON KEYS,
                                   which is what `best_focus` matches and what
                                   `Moment.note` must therefore be given.

    A naive fix writes a level under a diarizer tag or a bare name, `best_focus`
    matches nothing, and the row changes while the behaviour does not. So the
    rule is the brief's, verbatim, in three arms:

      1. **the speaker's key**, when the roster's own resolution gives EXACTLY
         ONE present key for that speaker (`resolved`);
      2. otherwise, when EXACTLY ONE person is present, that key -- the common
         case in this room, and NO JOIN INVENTED;
      2a. otherwise, when any present key is on the `id:` rung, THE `id:` KEYS
         ONLY -- task 242, and the argument is below;
      3. otherwise EVERY present key -- a conversation in a room, where the
         robot is in it with all of them and guessing which one spoke would be
         the invented join arm 2 exists to refuse.

    **ARM 2a, TASK 242: ONE MAN, ONE FOCUS.** Arm 3's premise is a GROUP -- the
    robot in a conversation with everyone in the room -- and that premise is
    false for the case that produced it here. On 2026-10-20 gx10-1 measured an
    exchange of fifteen of Ryan's turns in which the head never left Follow and
    was aimed at SOMEONE ELSE for a quarter of it (`who` was `id:Ryan` for
    70.3 percent of 337.5 s; Follow on `tr:257cc2` for 41.9 s and `tr:5de475`
    for 25.8 s, with two of his turns inside a 63.2 s absence), because arm 3
    raised every present key to 1.0 and `best_focus`'s max then went to
    whichever duplicate handle of the one man had been raised last. The focus
    map held 124 keys (`tr:` 100, `anon:` 23, `id:` 1) for a house with one man
    in it.

    **AND THERE IS NO RESOLUTION TO NARROW BY, WHICH IS WHY THIS IS BY RUNG.**
    Brief 242 asks for the raise to skip a bare key "the roster or `entities`
    resolves to the same person", and nothing can: `people.entity_key` is a
    LADDER OVER ONE TRACK (`id:` else `anon:<pid>` else `tr:<id>`), so one
    entity has one key and two keys for one man are two ENTITIES -- and `tr:`
    is the no-pid rung by construction, so neither `room_now.roster`'s `pid`
    nor the `entities` table can join an unembedded track to `id:Ryan`. That
    join is brief 241's subject and it is perception's. The scene row this
    module actually reads carries less still: `scene.person` publishes `who`
    and `identity`, and `identity` is the CLASS, never a name and never a pid.
    So the only discriminator in hand is the rung.

    **THE COST OF THE OTHER DIRECTION, STATED, BECAUSE IT IS A REAL COST.** A
    genuine second person standing on a bare key does not get their `F` raised
    by Ryan's turn. That is the smaller error in both directions: `F` is the
    robot's engagement with a PERSON and his turn is evidence about HIM, a
    stranger still gets raises from their own looks (`_raise_for_looks` is per
    roster entry and keyed by the entry's own `who`), and the moment either of
    them says anything the diarizer resolution arm 1 is waiting for resolves
    it. The error this replaces aims the head at a stale `tr:` bearing for a
    quarter of a conversation, every time, in a house with one man in it.

    **WHEN NO `id:` KEY IS PRESENT NOTHING CHANGES** -- arm 3 carries every
    present key exactly as before, which is 224's case (a `tr:` track nobody
    has resolved stays followable) and the brief's own clause.

    `resolved` IS THE ROSTER'S ANSWER, NOT A JOIN THIS FUNCTION MAKES. It is
    "the present person keys the roster resolves for this turn's speaker", and
    arm 1 takes it only when there is exactly one, because two is not a
    resolution. **The caller passes `()` today**, and that is the honest state
    rather than an omission: `room_now`'s roster carries `key`, `identity` and
    `pid` and NO speaker field (`row_keys.ROSTER_*`), so the roster resolves no
    diarizer tag to a key at all, and the only speaker-to-person resolution in
    the tree is `turn/binder.py`'s FaceSpeakerBinder, which is per-turn state
    inside the engine and reaches the social layer nowhere. Arm 1 is therefore
    where that resolution lands the day perception or the binder publishes one,
    and until then arms 2 and 3 carry every turn -- which is the brief's own
    reading of its rule, since it says what to do when the roster gives nothing.

    Keys are returned in `present`'s own order with duplicates dropped, so a
    caller that notes them gets one note per person.
    """
    seen = [key for key in present if isinstance(key, str) and key]
    unique = list(dict.fromkeys(seen))
    one_resolved = [key for key in dict.fromkeys(
        k for k in resolved if isinstance(k, str) and k) if key in unique]
    if len(one_resolved) == 1:
        return one_resolved
    if len(unique) == 1:
        return unique
    #: ARM 2a. The `id:` rung is `KEY_RUNG_PREFIXES[0]`, read from the
    #: declaration rather than typed, so the brain holds no fourth spelling of
    #: rules 5's ladder.
    named = [key for key in unique
             if key.startswith(rows.ID_RUNG_PREFIX)]
    if named:
        return named
    return unique


def interruptible_word(value: Any) -> str:
    """ONE gist's `interruptible`, as one of three WORDS. Never arithmetic.

    BRIEF 774: renamed from `interruptible_reading`, which is now the
    two-gist reading below; this is the word each gist is read as.

    DEVIATION 4, and the whole point is the last arm. Task 132 writes a number
    today and may be re-asked as `low`/`medium`/`high`; a float threshold would
    compare a string under `<` in that case -- which in Python 3 raises, and in
    the version of this code that used `>=` with a default would have quietly
    put every word in one band. Mapping VALUES to a closed vocabulary, with
    anything unrecognised reading `unknown`, is the form that survives either.
    """
    if isinstance(value, bool):          # bools are ints; a bool is not a reading
        return rows.INTERRUPTIBLE_UNKNOWN
    if isinstance(value, (int, float)):
        if value >= rows.INTERRUPTIBLE_FREE_AT:
            return rows.INTERRUPTIBLE_FREE
        if value <= rows.INTERRUPTIBLE_OCCUPIED_AT:
            return rows.INTERRUPTIBLE_OCCUPIED
        return rows.INTERRUPTIBLE_UNKNOWN
    if isinstance(value, str):
        return rows.INTERRUPTIBLE_WORDS.get(value.strip().lower(),
                                            rows.INTERRUPTIBLE_UNKNOWN)
    return rows.INTERRUPTIBLE_UNKNOWN


#: BRIEF 774 (step 1): the gist rows the reading is taken from: perception's
#: `gist.ROW_CALL` on its own source, newest first.
GIST_CALL_EVENT = "gist_call"
GIST_SOURCE = "perception"


def _gist_epoch(row: Mapping[str, Any] | None) -> float | None:
    from ..context.blocks import as_epoch

    return as_epoch((row or {}).get("ts")) if isinstance(row, Mapping) else None


def interruptible_reading(newer: Mapping[str, Any] | None,
                          older: Mapping[str, Any] | None, *, now: float) -> str:
    """BRIEF 774 (step 1): HOW FREE HE LOOKS, from two consecutive gists. PURE.

    `occupied` or `free` ONLY when both gists answered (`ok`), both read as
    that word (`interruptible_word`) and the newer is inside
    `blocks.GIST_MAX_AGE_S` of `now`; anything else is `unknown`, which has
    no effect anywhere. One gist moves nothing: results 132 A2 measured one
    reading agreeing with itself 3 of 19 on the old model; results 774 found
    the confirmed reading 18 of 19 with no wrong value on the current one.
    """
    from ..context.blocks import GIST_MAX_AGE_S

    words = []
    for row in (newer, older):
        if not isinstance(row, Mapping) or row.get("ok") is False:
            return rows.INTERRUPTIBLE_UNKNOWN
        words.append(interruptible_word(row.get(rows.SCENE_INTERRUPTIBLE)))
    if words[0] != words[1] or words[0] == rows.INTERRUPTIBLE_UNKNOWN:
        return rows.INTERRUPTIBLE_UNKNOWN
    seen = _gist_epoch(newer)
    if seen is None or not 0.0 <= float(now) - seen <= GIST_MAX_AGE_S:
        return rows.INTERRUPTIBLE_UNKNOWN
    return words[0]


def recent_gists(store: Any, n: int = 2) -> list[dict[str, Any]]:
    """BRIEF 774: the newest `n` gist rows, newest first. [] when unread.
    Indexed read, newest first, as `l4._echoed`'s. Never raises."""
    import json as _json

    try:
        found = store.read_sql(
            "SELECT json FROM ledger WHERE source = ? "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT ?",
            (GIST_SOURCE, GIST_CALL_EVENT, int(n)))
    except Exception:  # noqa: BLE001 - an unread gist is no reading
        log.debug("moment: the gist rows could not be read", exc_info=True)
        return []
    out: list[dict[str, Any]] = []
    for (payload,) in found or ():
        try:
            body = _json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            body = None
        out.append(dict(body) if isinstance(body, Mapping) else {"ok": False})
    return out


def openness_for(
    *, resting: bool, withdrawn: bool, best_f: float, interruptible: Any,
    present: bool,
) -> str:
    """Design 3.3's five states, in the order they outrank each other.

    THE ORDER IS THE TABLE. `resting` first because the body is already resting
    and a different openness would be a second opinion about the same body;
    `withdrawn` next because it is a cooldown this module owns and a person's
    focus must not cancel it; then engagement by `F`; then the activity reading,
    which can only make the robot LESS available, never more.
    """
    if resting:
        return rows.OPENNESS_RESTING
    if withdrawn:
        return rows.OPENNESS_WITHDRAWN
    if present and best_f >= rows.FOCUS_FOLLOW_F:
        return rows.OPENNESS_ENGAGED
    #: THE `absorbed` ARM IS GONE, AND `interruptible` IS TELEMETRY (ruled
    #: 2026-10-02 after the frames run, results 132 addendum A2). It used to read:
    #: an `occupied` reading makes the robot `absorbed`. The measurement that
    #: removed it is a determinism check on BYTE-IDENTICAL input -- 19 duplicated
    #: frames, run by accident and kept on purpose -- where `interruptible`
    #: agreed with itself **3 times out of 19**, including 1.0 against 0.0 on the
    #: same image. `activity` agreed 14 of 19 and `people_in_frame` 17 of 19 -- **and that
    #: 17 of 19 is the CAMERA ARM'S, corrected 2026-10-04 (gx10-1): `results/132:247` is the
    #: only line that qualifies it, and the GIST arm never measured a count at all, so the
    #: gist's own `people_in_frame` parse rate is UNMEASURED.** The variance is this field's
    #: and not the engine's in general.
    #:
    #: A number whose variance is as wide as its range cannot drive a STATE: the
    #: openness would have flipped between ticks on a room that had not changed,
    #: and a consumer thresholding it would be thresholding noise. So the field
    #: stays on the scene row and on the openness row as a READING, and nothing
    #: acts on it. **The arm returns when a confirm across readings is shown to
    #: stabilise the number on a duplicate-input arm** -- the same evidence
    #: `activity` already has from perception's two-gist rule, which is why the
    #: enum remains the table's input and this does not.
    #:
    #: `OPENNESS_ABSORBED` itself stays in the vocabulary (design 3.3's five
    #: states): what is withdrawn is its INPUT, not the state, and a later
    #: faculty with a stable reading can reach it without a vocabulary change.
    del interruptible                     # read for the row, not for the state
    return rows.OPENNESS_AVAILABLE


def render(
    *, openness: str, who: str | None, best_f: float, robot_speaking: bool,
    rest_factor: float, restless: float = 0.5, dwell: bool = False,
) -> Policy | None:
    """The gaze policy an openness renders as (design 3.3's middle column).

    `None` means PUSH NOTHING, which is not the same as a policy: at `resting`
    the relay is left alone entirely (deviation 2), because a policy pushed at
    rest is the robot moving while Ryan has asked for it to be still.

    The explore bands come from `gaze_policy`'s own constants and are not
    restated here (deviation 1), so Ryan's halving reaches this table with no
    edit. `rest_factor` scales the glance-aside CADENCE on the way down, which
    is the "scales and then silences" half of deviation 2.
    """
    if openness == rows.OPENNESS_RESTING or rest_factor <= 0.0:
        return None
    if openness == rows.OPENNESS_WITHDRAWN:
        return Away(who=who)
    if openness == rows.OPENNESS_ENGAGED and who is not None:
        return Follow(who=who)
    if band(best_f) == rows.FOCUS_BAND_TRAILING and who is not None:
        #: "`follow`, with a look aside every 6-12 s" -- still Follow: the
        #: looks aside are the relay's glances, not a different policy.
        return Follow(who=who)
    #: TASK 142 ITEM 3: NO FIXED PERIOD ANYWHERE. This was `EXPLORE_PERIOD_S`
    #: itself, a constant pair for every openness and every drive state; it is now
    #: the band `explore_period_s` derives from the restless LEVEL, with the
    #: dwell extension folded into the same call so there is ONE place a cadence
    #: is decided. `restless` defaults to the mid level, which is exactly the old
    #: constant -- so a caller that does not pass it gets today's behaviour and
    #: the default is the thing it replaced rather than a new guess.
    return Explore(period_s=explore_period_s(restless=restless,
                                             rest_factor=rest_factor, dwell=dwell),
                   checkin_s=CHECKIN_S, checkin_dwell_s=CHECKIN_DWELL_S)


def glance_aside_period_s(
    *, f: float, robot_speaking: bool, rest_factor: float = 1.0,
    engagement: float = 0.0,
) -> tuple[float, float] | None:
    """The band a look aside is drawn from, or None when there are none.

    Design 3.1's two bands plus its one modifier: "somewhat more often while the
    robot speaks (a speaker looks away to think; a listener looks at the
    speaker)". `rest_factor` stretches the period as the robot sinks, so the
    cadence scales to nothing rather than stopping at a cliff.
    """
    where = band(f)
    if where == rows.FOCUS_BAND_HIGH:
        low, high = rows.GLANCE_ASIDE_HIGH_S
    elif where == rows.FOCUS_BAND_TRAILING:
        low, high = rows.GLANCE_ASIDE_TRAILING_S
    else:
        return None                       # Explore has check-ins, not asides
    if robot_speaking:
        low *= rows.GLANCE_ASIDE_SPEAKING_MUL
        high *= rows.GLANCE_ASIDE_SPEAKING_MUL
    if rest_factor <= 0.0:
        return None
    #: BRIEF 633 (4): at raised engagement the head holds on him longer
    #: between asides (`mind.engagement.aside_period_factor`, 1.0 at baseline).
    from mind.engagement import aside_period_factor

    k = aside_period_factor(engagement)
    return (low * k / rest_factor, high * k / rest_factor)


def glance_aside_dwell_s(*, engagement: float = 0.0) -> tuple[float, float]:
    """BRIEF 633 (4): the look-aside's dwell band: `rows.GLANCE_ASIDE_DWELL_S`
    at baseline, shorter at raised engagement, so it returns to him sooner
    (`mind.engagement.aside_dwell_factor`)."""
    from mind.engagement import aside_dwell_factor

    k = aside_dwell_factor(engagement)
    low, high = rows.GLANCE_ASIDE_DWELL_S
    return (low * k, high * k)


#: TASK 142 PART 3: THE SPAN IS RYAN'S OWN RANGE AND IS NEVER TYPED. The explore
#: period's two ends are `EXPLORE_PERIOD_S` = (16, 40) after he doubled (8, 20)
#: for a calmer head, so the ratio BETWEEN them -- 2.5 -- is the only magnitude
#: this file has ever been given about looking around. Every number below is that
#: ratio raised to a power, so there is no second constant to keep in step with
#: his and nothing to re-tune if he moves the pair again (deviation 1's rule:
#: the explore bands come from `gaze_policy`'s constants and are not restated).
EXPLORE_SPAN = EXPLORE_PERIOD_S[1] / EXPLORE_PERIOD_S[0]


def explore_period_s(
    *, restless: float, rest_factor: float = 1.0, dwell: bool = False,
) -> tuple[float, float]:
    """The band between explore goals, from the restless drive's LEVEL.

    Task 142 item 3: "set by the restless drive's level, high restlessness
    meaning sooner, low meaning the head rests where it is, with (16, 40) s as
    the range at the drive's mid level so the doubled cadence is the centre, and
    no fixed period anywhere."

    **THE MAPPING IS ONE EXPONENT AND THE RANGES TILE.** `k = SPAN ** (1 - 2r)`
    is 1.0 at `r = 0.5`, `SPAN` at `r = 0` and `1 / SPAN` at `r = 1`, so:

        r = 0.0   (40, 100) s   -- the low end lands exactly on the mid band's TOP
        r = 0.5   (16,  40) s   -- his doubled cadence, the centre, untouched
        r = 1.0   (6.4,  16) s  -- the high end lands exactly on the mid band's FLOOR

    which is what the brief's two acceptance bounds ask for ("restlessness low: no
    new goal for longer than 40 s; restlessness high: sooner than 16 s") and it
    meets them AT EQUALITY rather than by a margin somebody chose. That is the
    point of deriving the base from his own pair: the three bands touch and do not
    overlap, so no restlessness produces a cadence that another restlessness could
    also have produced. A typed 2.0 or 3.0 would have left a gap or an overlap and
    there would be no reading to say which was meant.

    `rest_factor` divides, the `glance_aside_period_s` convention exactly -- the
    cadence stretches as the robot sinks. It does NOT silence here: `render`
    already returns `None` at `rest_factor <= 0.0` and that is s2.3's cliff,
    unchanged.

    **WHAT THIS CANNOT DO, SAID RATHER THAN IMPLIED.** It is a function of the
    LEVEL (`mind/drives.py`'s `restless_level`, a ramp over time since
    engagement). The F1 discharge below moves the route's PRESSURE, a different
    quantity on a different row, so a discharge does not feed back into this
    cadence. Both are named by the brief and they are not the same number; a
    reader comparing them would otherwise expect a loop that is not there.
    """
    r = max(0.0, min(1.0, float(restless)))
    k = EXPLORE_SPAN ** (1.0 - 2.0 * r)
    low, high = EXPLORE_PERIOD_S[0] * k, EXPLORE_PERIOD_S[1] * k
    if dwell:
        #: BOUNDED, AND THE BOUND IS ONE SPAN STEP. "The dwell on that goal
        #: extends (bounded)" -- so an interesting view is worth exactly what one
        #: step down the restlessness scale is worth, which is the only unit this
        #: function has. It cannot compound: `dwell` is a bool, applied once, so
        #: the longest any cadence reaches is the `r = 0` band's own top.
        low, high = low * EXPLORE_SPAN, high * EXPLORE_SPAN
    if rest_factor <= 0.0:
        return (low, high)
    return (low / rest_factor, high / rest_factor)


#: The bearing half-width that counts as "the direction it is looking". The
#: explore buckets are `BUCKET_RANGE_DEG` (120) over `N_BUCKETS` (12), so one
#: bucket is 10 deg and half of it is the most an object can sit off-centre and
#: still be in the bucket the head is pointed at. Derived from the policy's own
#: grid rather than typed, for `EXPLORE_SPAN`'s reason.
#:
#: **AND IT IS COMPARED AGAINST ZERO, BECAUSE THE BEARING IS ALREADY
#: HEAD-RELATIVE.** An object's `bearing_deg` is in `IDENTITY_TF`, which is
#: `head_camera` -- the camera's own optical frame (`perception/objects.py:69`)
#: -- and the camera is on the head. So "in the direction it is looking" is
#: `abs(bearing_deg) <= VIEW_NEAR_DEG` and needs no head pose at all.
#:
#: MY FIRST VERSION READ A HEAD YAW OFF THE RELAY AND COMPARED THE TWO, which
#: was wrong twice over. `GazeRelay.snapshot()` publishes NO yaw key, so the
#: reading was always `None` and the object half was inert -- the `room_now`
#: fault again, in the same commit, caught only because gx10-1's 149 changed
#: that snapshot and made me look at it. And had it worked it would have been
#: WORSE: subtracting a BODY_FRAME yaw (the object row's own `yaw_deg`, which is
#: `head.yaw_deg - bearing`) from a `head_camera` bearing is two frames in one
#: subtraction -- the same fault as judging a DOCUMENT's age against a FRAME's
#: ttl, which I had flagged in the relay that morning. A test pins the absence
#: of a yaw key on the snapshot so the comparison cannot come back.
VIEW_NEAR_DEG = (BUCKET_RANGE_DEG / N_BUCKETS) / 2.0


#: BRIEF 277 (Ryan, RYAN-DECISIONS 111: "what's the purpose of the object
#: curiosities? they seem like noise" -> "Narrow the writer for now").
#: HOW LONG A LABEL MUST HAVE BEEN OUT OF THE ROOM BEFORE ITS RETURN IS NEW.
#:
#: DERIVED, from results 277 section "Step 0 (gx10-1)": the all-time
#: distribution of gaps between a label LEAVING the room payload and
#: RETURNING, folded from `object.enter`/`object.leave` -- `room_now.objects`
#: is `objects.model.admitted()` and nothing else, so that pair per label IS
#: room presence. n = 1,037 gaps over 42 days, nearest-rank. **This value is
#: the p90: 10,578.2 s.**
#:
#: WHY p90 AND NOT THE MEDIAN. The bound governs RETURNS ONLY. A label absent
#: from the map has never been seen since the map was seeded and is new
#: whatever this number says, so a large bound cannot suppress a genuinely
#: first-time object -- it can only delay re-asking about something the robot
#: has already seen, which is precisely the noise Ryan named. The cost of
#: this number is therefore ONE-SIDED, and the generous direction is up.
#:
#: SENSITIVITY, not the basis (gx10-1's instruction): the last-7-day series
#: (n 84) has p50 640.8 s against all-time 188.0 s, a 3.4x difference that is
#: temporal rather than compositional, and its p90 is 25,702.3 s -- higher
#: than this bound, so under recent conditions this value admits MORE than
#: the recent data would. It errs toward arming, not away.
#:
#: THE CAUTION THAT TRAVELS WITH IT (results 277 section 0.3.4): the
#: distribution comes from 8 labels and five of them never armed anything.
#: 22 of the 25 `view.object` arms are for labels with exactly ONE room
#: interval and NO gap at all -- never absent once in 42 days -- and they
#: hold 5,012 of 5,020 arming events (99.84%); `glasses` armed 1,931 times
#: for a label that has never left the room. So a bound of ANY size inverts
#: this population rather than trimming it, and the exact value matters far
#: less than its existence. It is written from the measured series anyway,
#: because a number chosen by analogy is the thing the rule forbids.
#: BRIEF 486: KEPT (class c): the MEASURED definition of "new" (results 277's
#: series), not a refusal: a label away this long is a new sight.
VIEW_NEW_AFTER_S = 10578.2


def seen_labels(room: Any) -> set[str]:
    """Every object LABEL in a room payload. The map's unit, and the edge's.

    A KEY is not an object: the tracker re-keys a static shelf whenever its
    track drops and re-forms, which is fault (1) in brief 277. The label is
    what the question is about and what the person in the room would call
    the same thing, so the memory is per label.
    """
    if not isinstance(room, dict):
        return set()
    out = set()
    for entry in room.get("objects") or []:
        if not isinstance(entry, dict):
            continue
        label = entry.get("label") or entry.get("key")
        if label:
            out.add(str(label))
    return out


#: `entities.kind` for the object rows the boot seed reads. Perception's own
#: spelling is `perception/objects.py`'s `ENTITY_KIND`; it is not imported
#: because `brain/` does not import `perception/` anywhere, and the value is a
#: column in `docs/contracts/store.md` rather than that module's private
#: choice. `tests/rules/test_284_*` drives the WRITER and asserts the seed sees
#: its rows, so a divergence is a red test and not a silent zero.
VIEW_SEED_KIND = "object"

#: How many `entities` object rows the seed reads, newest first. The read is
#: `last_seen desc`, so the FIRST row carrying a label is that label's newest
#: sighting and the cap can only lose labels whose every row is older than the
#: 1,000th -- which are, by that ordering, the ones most likely to be past
#: `VIEW_NEW_AFTER_S` anyway. gx10-1's table held 662 object rows over 26
#: labels on 2026-09-13 (`perception/objects.py:_rehydrate_once`'s own count),
#: so this is above the measured population and `capped` says so when it is
#: not.
VIEW_SEED_SCAN = 1000


def seed_label_last_seen(
    store: Any, *, wall_now: float, scan: int = VIEW_SEED_SCAN,
) -> tuple[dict[str, float], dict[str, Any]]:
    """What this process already knew about the room before it started.

    **BRIEF 284, AND IT IS `perception/tick.py`'s `identity_seed` ONE TABLE
    OVER.** `_label_last_seen` is process memory, so a fresh brain cannot tell
    "never seen" from "seen four minutes ago" and `new_to_the_room` takes the
    absent entry as an absence of unbounded length. Measured: the `mouse` arm
    of 2026-10-25T18:20:08Z fired 8.46 s after the brain restarted, through the
    `last is None` branch, for a label that had been in the room until
    18:16:32Z -- a 216 s gap against a bound of 10,578.2 s. 277's first-payload
    seed cannot reach it, because the label was not in the room at boot.

    **THE STAMP, NAMED.** `entities` rows of kind `object` are written by
    `perception.objects.ObjectsStage._write_entities` out of `entity_rows()`,
    whose `last_seen` column is `_iso(wall - (now - entity.last_seen))` -- the
    wall instant of that entity's last SIGHTING, not of the write. One row per
    tracker KEY and the map's unit is the LABEL, so the fold is a max per
    label, which the `last_seen desc` ordering makes the first hit.

    **EVERY OBJECT ROW COUNTS, MERGED AND RETIRED INCLUDED.** `_rehydrate_once`
    refuses those two because re-adopting a retired ENTITY would undo the
    consolidation that retired it; this asks a different question -- "when was
    something of this label last in the room" -- and a merged key's sighting
    was a sighting. The direction is also the safe one: a seeded label can only
    SUPPRESS an arm, never create one.

    A stamp in the FUTURE is skipped rather than trusted (`people.py`'s
    `seed_identity_last_seen` again: this box has had a 5 h 21 m NTP jump), an
    unreadable one is skipped, and both are counted, so a seed that silently
    did nothing is visible rather than assumed. A store with no `query` -- the
    log fallback, a double, a socket that is down -- seeds nothing and SAYS
    which, which is the state the robot ran in before this function existed.
    """
    #: ONE SHAPE ON EVERY PATH, including the two that return early: a reader
    #: of this record must not have to know which branch produced it, and a
    #: `KeyError` on `labels` is how a boot line stops printing on exactly the
    #: run worth reading.
    record: dict[str, Any] = {
        "seeded": 0, "scanned": 0, "capped": False, "error": None,
        "labels": [],
        "skipped": {"unparseable": 0, "in_the_future": 0, "no_label": 0},
        "why": ("entities.last_seen on the kind='object' rows, so the first "
                "sighting after a restart is a return and not a novelty"),
    }
    query = getattr(store, "query", None)
    if not callable(query):
        record["error"] = ("the store has no query: the view memory starts "
                           "empty and every label in the room can arm once")
        return {}, record
    try:
        rows = list(query("entities", where={"kind": VIEW_SEED_KIND},
                          order="last_seen desc", limit=int(scan) + 1))
    except Exception as exc:  # noqa: BLE001 -- a read that fails costs an arm, not the tick
        record["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("moment: the view memory could not be seeded", exc_info=True)
        return {}, record
    record["capped"] = len(rows) > int(scan)
    rows = rows[:int(scan)]
    record["scanned"] = len(rows)
    seeded: dict[str, float] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        label = row.get("label")
        if not isinstance(label, str) or not label:
            record["skipped"]["no_label"] += 1
            continue
        when = _stamp(row.get("last_seen"))
        if when is None:
            record["skipped"]["unparseable"] += 1
            continue
        if when > wall_now:
            record["skipped"]["in_the_future"] += 1
            continue
        #: `max` and not "first wins": the ORDER is the store's promise and
        #: this is the assertion that does not depend on it being kept.
        if label not in seeded or when > seeded[label]:
            seeded[label] = when
    record["seeded"] = len(seeded)
    record["labels"] = sorted(seeded)
    return seeded, record


def interesting_view(
    *, room: Any, previous: Any,
    label_last_seen: Mapping[str, float] | None = None,
    activity_last_seen: Mapping[str, float] | None = None,
    now: float | None = None,
    new_after_s: float = VIEW_NEW_AFTER_S,
) -> tuple[bool, str | None, str | None]:
    """Does the room report a change worth staring at? -> (yes, why, subject).

    Task 142 item 3: "when the gist reports an activity or object change in the
    direction it is looking, or a curiosity is armed about something in view".

    **THE DIRECTION FILTER APPLIES TO OBJECTS AND CANNOT APPLY TO THE ACTIVITY,
    and that asymmetry is the data's rather than a shortcut.** An admitted object
    carries `bearing_deg` in the `head_camera` frame (`perception/room.py:_objects`,
    "Bearings only"), so it is already measured from where the head is pointed and
    an object change can be tested for being in view. The gist's
    `activity` is ONE confirmed reading for the whole room with no bearing
    anywhere on it (`perception/row_keys.py`'s `GIST_ACTIVITY`, a sibling of
    `text`), so an activity change is room-wide or it is nothing. Filtering it by
    a direction it does not carry would have been a reading invented at the
    consumer -- the thing this layer keeps being caught doing.

    `previous` is the last room payload this moment saw, not a stored row: the
    comparison is an EDGE and the caller owns the memory of it.
    """
    if not isinstance(room, dict) or not isinstance(previous, dict):
        #: NO PREVIOUS ROOM IS NOT A CHANGE. A change needs a before, and the
        #: first tick after a boot has none -- without this the robot stares at
        #: whatever happens to be in frame when it wakes and notes a curiosity
        #: about it, which reads exactly like a working detector.
        return (False, None, None)
    gist = room.get("gist") if isinstance(room.get("gist"), dict) else {}
    was = previous
    was_gist = was.get("gist") if isinstance(was.get("gist"), dict) else {}

    def new_to_the_room(seen: Mapping[str, float] | None, name: str) -> bool:
        """BRIEF 277: new means new TO THE ROOM, not new to the tracker.

        A name absent from the map has not been seen since the map was
        seeded, so it is new. A name the map holds is new only if it has
        been gone at least the bound -- which is what makes a re-keyed shelf
        stop earning a question, since its last sighting is this tick or the
        one before.

        With no map or no clock this falls back to REFUSING, not admitting:
        an unbuilt memory must not re-open the thing it was built to close.

        **BRIEF 284 STEP 2 GAVE THE ACTIVITY THE SAME PREDICATE**, which is
        why this takes its map as an argument instead of closing over the one
        object map. 277 scoped the rule to the object loop, so the 7
        `view.activity` arms never met it and an activity that oscillates
        (gx10-1's census: `idle` armed 451 times, `desk` 332, and `unknown`
        -- the gist's own "could not tell" -- 114) re-armed on every flip
        back. A change is still required first; this adds that the thing
        changed TO must also be something the room has not held lately.
        """
        if seen is None or now is None:
            return False
        last = seen.get(name)
        if last is None:
            return True
        return (now - float(last)) >= float(new_after_s)

    activity = gist.get("activity")
    if (activity and was_gist.get("activity")
            and activity != was_gist.get("activity")
            and new_to_the_room(activity_last_seen, str(activity))):
        return (True, "activity", str(activity))

    def near(entry: Any) -> bool:
        #: AGAINST ZERO: the bearing is in `head_camera` and the camera is on the
        #: head, so off-centre by less than half a bucket IS "where it is
        #: looking". No head pose enters this comparison, deliberately -- see
        #: `VIEW_NEAR_DEG`. A missing or non-numeric bearing is NOT in view:
        #: an object perception could not place must not hold the head.
        if not isinstance(entry, dict):
            return False
        at = entry.get("bearing_deg")
        if not isinstance(at, (int, float)):
            return False
        return abs(float(at)) <= VIEW_NEAR_DEG

    objects = [o for o in (room.get("objects") or []) if isinstance(o, dict)]
    #: THE KEY COMPARISON IS GONE. It was `key not in before`, and a new key
    #: is not a new object: `perception/objects.py` re-mints a key for a
    #: label it already holds (its own `object.re_mint` row counts 246,183 of
    #: them, 57.8% with `since_last_seen_s` exactly 0.0), so furniture
    #: re-asked the same question for ever.
    from ..row_keys import ROOM_OBJECT_THING_NEW

    for entry in objects:
        label = str(entry.get("label") or entry.get("key"))
        #: BRIEF 702b (c): NEW MEANS A NEW THING. Perception says of each
        #: object whether it is one -- minted where no thing was known, never
        #: renamed, its name confirmed (not a trial name) -- and a `False`
        #: there raises nothing, however new the WORD is to the room: a new
        #: word for a known thing is not a new thing. A row without the field
        #: (a perception before 702b) keeps the label rule alone.
        if entry.get(ROOM_OBJECT_THING_NEW) is False:
            continue
        if near(entry) and new_to_the_room(label_last_seen, label):
            return (True, "object", label)
    return (False, None, None)


#: THE POLICY KINDS THAT CARRY A `who`. `Follow`, `Glance` and `Away` are keyed;
#: `Explore` and `Orient` are not (`gaze_policy.py:253-293`). Named as a set so the
#: reader below can tell "this kind has no key" from "this kind should have had one".
KEYED_POLICY_KINDS = frozenset({"follow", "glance", "away"})

#: What `policy_who` reads when a keyed policy somehow has no readable `who`. It is
#: a VISIBLY WRONG string and never `None`, which is the whole point.
POLICY_WHO_UNREADABLE = "<unreadable>"


def policy_who(policy: Any) -> str | None:
    """The `who` a pushed policy carries, or None for a kind that has no key.

    **A MISSING ATTRIBUTE MUST NOT RENDER AS THE PERMISSIVE VALUE.** `gaze_policy`'s
    own frame test is `passes = policy.who is None or who == policy.who`, so `None`
    means MATCH EVERYTHING. A bare `getattr(policy, "who", None)` therefore turns a
    renamed or misspelled attribute into "follow anybody" rather than into an error,
    and it would do it silently — the denylist-knob failure mode (a typo leaves it
    ON) in an attribute lookup. gx10-1 flagged the shape at `gaze_policy.py:315`,
    where the `getattr` spans a genuine union and is defensible; here it would not
    be, because this function exists to REPORT the key and reporting `None` for a
    keyed policy is the one wrong answer that reads as healthy.

    So the union is explicit: a kind outside `KEYED_POLICY_KINDS` returns None
    because it genuinely has no key, and a kind inside it with no readable `who`
    returns `POLICY_WHO_UNREADABLE`, which no roster key can equal and which a
    reader cannot mistake for "unkeyed".
    """
    kind = getattr(policy, "kind", None)
    if kind not in KEYED_POLICY_KINDS:
        return None
    who = getattr(policy, "who", POLICY_WHO_UNREADABLE)
    if who is None:
        #: A keyed kind MAY legitimately carry no who: `Follow(None)` is the boot
        #: policy, "every face passed". That is a real state and reads as None --
        #: which is exactly why the UNREADABLE case above must not share it.
        return None
    return str(who)


# ---------------------------------------------------------------- the rows


def focus_entry(*, who: str, f: float, raised_by: str | None,
                since_s: float | None) -> dict[str, Any]:
    """One person under the moment row's `focus`."""
    return {"who": who, "f": round(float(f), 4), "raised_by": raised_by,
            "since_s": None if since_s is None else round(float(since_s), 3),
            "band": band(f)}


def moment_row(
    *, ts: str, openness: str, openness_since_s: float | None,
    focus: list[dict[str, Any]], policy: str | None, withdrawn: dict[str, Any],
    episodes: dict[str, Any], cooldowns: dict[str, Any], boredom_s: float | None,
    held: list[dict[str, Any]], pressure: dict[str, float] | None = None,
) -> dict[str, Any]:
    """`state.social.moment`'s payload. Written on change, loaded at boot.

    NO WORDS AND NO NAMES BEYOND THE ROSTER KEYS the scene already publishes,
    which is the same rule `social.scene` keeps: `who` is `id:<name>` because
    `room_now` already has it there, and nothing else about a person appears.
    """
    return {
        "event": rows.MOMENT_STATE,
        "ts": ts,
        "openness": openness,
        "openness_since_s": (None if openness_since_s is None
                             else round(float(openness_since_s), 3)),
        "focus": focus,
        "policy": policy,
        "withdrawn": withdrawn,
        "episodes": episodes,
        "cooldowns": cooldowns,
        "boredom_s": None if boredom_s is None else round(float(boredom_s), 3),
        "held": held,
        #: TASK 139.2. The pressure as of this row's own `ts`, like `focus`'s `f`:
        #: it decays continuously, so a reader ages it by the row's stamp rather
        #: than trusting the number, and the keys are slugs (`source:target:why`).
        "pressure": {k: round(float(v), 4)
                     for k, v in sorted((pressure or {}).items())},
    }


def initiate_row(*, ts: str, occasion: str, opening: str | None, who: str | None,
                 skipped_answered: int, drained: dict[str, int], decided: int,
                 refused: dict[str, int], held: int,
                 drained_total: dict[str, int] | None = None,
                 rest_factor: float | None = None,
                 kind: str = rows.INITIATE_KIND_OCCASION,
                 why: str | None = None,
                 declined_since_last: Mapping[str, Any] | None = None,
                 welcome: Sequence[float] | None = None,
                 mull: Mapping[str, Any] | None = None,
                 held_by: Mapping[str, int] | None = None,
                 chosen: Mapping[str, Any] | None = None,
                 passed_over: Mapping[str, Any] | None = None,
                 ) -> dict[str, Any]:
    """`social.initiate`: one row per occasion, so a non-act leaves a trace (task 139.6).

    `who` is the person whose opening was answered this tick and whose own candidates were
    therefore skipped -- NULL when nobody was. A roster key, which the scene already
    publishes, and nothing else about a person. `drained` and `refused` are counts by origin
    and by reason; no want's key, value or words appear, because this row answers "was the
    gate asked" and not "what does the robot want".

    **TASK 206: `kind` NAMES WHICH OF THREE STATES THIS ROW IS.**
    `occasion` is the ordinary row -- the gate was asked, and `decided`/`refused`
    say what it said. `declined` is an occasion that never reached the drain
    because `_initiate` returned at its early door, with `why` in
    `rows.DECLINE_REASONS`; its `drained`, `decided` and `refused` are empty by
    construction and not by accident, because nothing ran.

    ONE ROW PER DECLINE EPISODE, not per declined occasion: at an occasion every
    ~13 s a night of sleep is about 2,700 identical rows, which is the excessive
    instrumentation Ryan has ruled against. The count is carried instead by
    `declined_since_last` on the NEXT row of any kind -- counts by reason and the
    first and last declined stamps -- so a night reads as two rows and a count.

    `why` and `declined_since_last` are None on an ordinary occasion and the keys
    are still present: a reader must be able to tell "not declined" from "the
    writer did not say", which a `.get()` on an absent key cannot.
    """
    return {
        "event": rows.INITIATE, "ts": ts, "occasion": occasion, "opening": opening,
        "who": who, "skipped_answered": int(skipped_answered),
        #: THIS TICK'S counts by origin (the drain runs once a tick and every occasion in
        #: it shares the candidates), and the process's running total beside them
        #: under its own name -- the two were one field and the field was the total.
        "drained": {str(k): int(v) for k, v in sorted(drained.items())},
        "drained_total": {str(k): int(v)
                          for k, v in sorted((drained_total or {}).items())},
        "decided": int(decided),
        "refused": {str(k): int(v) for k, v in sorted(refused.items())},
        "held": int(held),
        #: TASK 171: the rest factor at the occasion. `None` when the caller
        #: did not supply one, NEVER 1.0, so "nobody recorded it" cannot be
        #: read as "awake" -- the fault this field exists because of wore
        #: awake's own value for four weeks.
        "rest_factor": (None if rest_factor is None else round(float(rest_factor), 4)),
        #: TASK 206. `kind` is always a string; the other two are explicitly None
        #: rather than absent (see the docstring).
        "kind": str(kind),
        "why": (None if why is None else str(why)),
        "declined_since_last": _declined_since_last(declined_since_last),
        #: BRIEF 453: the welcome each decision drew, so a census can see the
        #: draw is a draw (with no rng every one was the prior's mean, 0.5).
        "welcome": [round(float(w), 4) for w in (welcome or [])],
        #: BRIEF 481 (4): the mull at this occasion -- None when it was not
        #: offered, else `mull_verdict`: the term that held it (`why`, or
        #: "act") and the numbers that term compared.
        "mull": (None if mull is None else dict(mull)),
        #: BRIEF 500: the refusals a pressure term HELD (the gate's `held_by`:
        #: `said`, an origin's bar, `subject`), counted by the term's name.
        "held_by": {str(k): int(v) for k, v in sorted((held_by or {}).items())},
        #: BRIEF 505 (4): what the occasion performed first and the best it
        #: passed over, each `choice_of`'s numbers; None when there was none.
        "chosen": None if chosen is None else dict(chosen),
        "passed_over": None if passed_over is None else dict(passed_over),
    }


#: BRIEF 505 (4): the decision fields `choice_of` carries beside its offer's.
CHOICE_FIELDS = ("rung", "value", "want", "floor", "dampers", "damper_why",
                 "welcome", "why", "held_by", "pressures",
                 #: BRIEF 716 (d): "said N min ago: <its line>".
                 "said_lately",
                 #: BRIEF 698b: the flat gain and the ONE affect term.
                 "gain", "affect")


def _said_lately_words(said: Any) -> str:
    """BRIEF 716 (d): `subject.said_lately_words`, "" for none. Pure."""
    if not said:
        return ""
    from mind import subject

    return subject.said_lately_words(said)


def choice_of(candidate: Any, decision: Mapping[str, Any]) -> dict[str, Any]:
    """BRIEF 505 (4): one candidate as the gate weighed it, for the occasion
    row: what it was (source, origin, why, subject, store key), its want
    (`act_p`), the floor and every term of it by name, and the verdict. Pure."""
    meta = getattr(candidate, "meta", None) or {}
    out: dict[str, Any] = {
        "source": str(getattr(candidate, "source", "") or ""),
        "origin": str(meta.get("origin") or ""),
        "candidate_why": str(getattr(candidate, "why", "") or "")[:80],
        "subject": str(meta.get("subject") or "")[:80],
        "store_key": str(meta.get("store_key") or "")[:120],
    }
    for name in CHOICE_FIELDS:
        value = decision.get(name)
        out[name] = dict(value) if isinstance(value, Mapping) else value
    out["margin"] = round(float(decision.get("want") or 0.0)
                          - float(decision.get("floor") or 0.0), 4)
    return out


def topic_turn_decision_row(*, ts: str, occasion: str, candidate: Any,
                            decision: Mapping[str, Any]) -> dict[str, Any]:
    """BRIEF 723: `social.topic_turn`, the gate's decision on one lull topic
    turn, as `choice_of` reads an occasion's choice (rung, value, want, floor
    and its terms, welcome, affect, margin) with its item, its verdict and
    711's worth and 712's yield already inside the value. Pure."""
    meta = getattr(candidate, "meta", None) or {}
    return {"event": rows.TOPIC_TURN_DECISION, "ts": ts, "occasion": occasion,
            "agenda_id": str(meta.get("agenda_id") or ""),
            "act": bool(decision.get("act")), "act_p": decision.get("act_p"),
            "worth": decision.get("worth"), "yield": decision.get("yield"),
            **choice_of(candidate, decision)}


def afterthought_decision_row(*, ts: str, occasion: str, candidate: Any,
                              decision: Mapping[str, Any]) -> dict[str, Any]:
    """BRIEF 693b: `social.afterthought`, the gate's verdict on one
    afterthought offer at one occasion: its item and kind, acted or the
    refusal and the damper blamed, the want against the floor, and the
    floor's rung and reply terms. Pure."""
    meta = getattr(candidate, "meta", None) or {}
    pressures = decision.get("pressures") if isinstance(decision.get("pressures"),
                                                         Mapping) else {}
    return {"event": rows.AFTERTHOUGHT_DECISION, "ts": ts, "occasion": occasion,
            "agenda_id": str(meta.get("agenda_id") or ""),
            "kind": str(getattr(candidate, "why", "") or ""),
            "act": bool(decision.get("act")), "why": decision.get("why"),
            "damper_why": decision.get("damper_why") or "",
            "dampers": decision.get("dampers"), "value": decision.get("value"),
            "pressure": decision.get("pressure"), "want": decision.get("want"),
            "floor": decision.get("floor"), "welcome": decision.get("welcome"),
            "held_by": decision.get("held_by") or "",
            "rung_cost": pressures.get("rung_cost"),
            "reply_s": decision.get("reply_s"), "reply_cost": decision.get("reply_cost"),
            #: BRIEF 693c: why the mute did not hold a correction of its reply.
            "mute_exempt": decision.get("mute_exempt") or ""}


def best_first(priced: Sequence[tuple[Any, Mapping[str, Any] | None]]) -> list[Any]:
    """BRIEF 505 (1): the occasion's candidates, the most want after its
    pressures first (`want - floor`, the gate's own `price`); ties and an
    unpriced candidate keep the order they were offered in. Pure."""
    def margin(pair: tuple[int, tuple[Any, Mapping[str, Any] | None]]) -> tuple[float, int]:
        index, (_candidate, decision) = pair
        if not decision:
            return (math.inf, index)
        return (-(float(decision.get("want") or 0.0) - float(decision.get("floor") or 0.0)),
                index)

    return [c for _i, (c, _d) in sorted(enumerate(priced), key=margin)]


#: BRIEF 481 (4): the decision fields `mull_verdict` carries, the numbers each
#: refusal compares: `no_drive` is `act_p` (value + pressure - dampers) <= 0;
#: `cost` is `act_p` <= `floor`; `posterior` is `benefit` <= `intrude`.
MULL_VERDICT_FIELDS = ("why", "value", "pressure", "dampers", "damper_why", "act_p",
                       "floor", "welcome", "benefit", "intrude")


def _chosen_and_passed(weighed: Sequence[tuple[Any, Mapping[str, Any]]]
                       ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """BRIEF 505 (4): `(the first act, the best refusal)` of an occasion, as
    `choice_of` reads them; None for either the occasion did not have."""
    acted = [(c, d) for c, d in weighed if d.get("act")]
    refused = [(c, d) for c, d in weighed if not d.get("act")]
    chosen = choice_of(*acted[0]) if acted else None
    passed = None
    if refused:
        best = max(refused, key=lambda pair: float(pair[1].get("want") or 0.0)
                   - float(pair[1].get("floor") or 0.0))
        passed = choice_of(*best)
    return chosen, passed


def mull_verdict(decision: Mapping[str, Any] | None,
                 wants: Sequence[str] = ()) -> dict[str, Any] | None:
    """BRIEF 481 (4): what the gate said about the mull, and why. Pure."""
    if not decision:
        return None
    out = {k: decision.get(k) for k in MULL_VERDICT_FIELDS}
    out["wants"] = [str(w) for w in wants]
    return out


def _declined_since_last(run: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Normalise 206's run summary: EVERY reason present, including the zeros.

    A run that declined only for sleep still publishes `speaking: 0`, so a
    reader never has to tell an absent reason from a reason that did not fire --
    the same argument as the keys being total, one level down. The stamps are
    passed through as written; `None` for the whole value means no decline has
    been recorded since the last row, which is not the same as a run of zeros
    and is why this returns None rather than an empty dict.
    """
    if run is None:
        return None
    out: dict[str, Any] = {r: int(run.get(r, 0) or 0) for r in rows.DECLINE_REASONS}
    out["first"] = run.get("first")
    out["last"] = run.get("last")
    return out


def openness_row(*, ts: str, openness: str, previous: str | None, why: str,
                 policy: str | None, interruptible: Any) -> dict[str, Any]:
    """`social.openness`, on CHANGE. `interruptible` as the reading, not raw."""
    return {"event": rows.OPENNESS_ROW, "ts": ts, "openness": openness,
            "from": previous, "why": why, "policy": policy,
            "interruptible": interruptible_word(interruptible)}


def focus_row(*, ts: str, who: str, f: float, from_band: str | None,
              raised_by: str | None) -> dict[str, Any]:
    """`social.focus`, only when a band EDGE is crossed."""
    return {"event": rows.FOCUS_ROW, "ts": ts, "who": who,
            "f": round(float(f), 4), "from_band": from_band, "band": band(f),
            "raised_by": raised_by}


def _stamp(ts: Any) -> float | None:
    """An ISO stamp as epoch seconds, or None when it cannot be read.

    **THE SAME PARSE AS `_epoch`, WITH THE UNREADABLE CASE STILL VISIBLE.**
    `_epoch` answers 0.0, which every one of its callers wants: an undatable
    row decays to nothing. The boot seed (brief 284) wants the opposite --
    seeding a label at the epoch would make it 56 years absent and therefore
    NEW, which is the noise the seed exists to end -- so it needs to tell
    "1970" from "I cannot read this" and count the second. One parser, two
    endings, rather than a second spelling of `fromisoformat`.
    """
    if not isinstance(ts, str) or not ts:
        return None
    try:
        return _dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _epoch(ts: Any) -> float:
    """An ISO stamp as epoch seconds, or 0.0 when it cannot be read.

    0.0 makes the gap enormous, so an unreadable stamp decays every level to
    nothing and drops every cooldown -- the fail-closed direction: the robot
    forgets rather than inventing an engagement or extending a withdrawal it
    cannot date.
    """
    value = _stamp(ts)
    return 0.0 if value is None else value


def _iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


__all__ = [
    "EPSILON_PER_PERSON_DAY",
    "EPSILON_HL_S",
    "EPSILON_W",
    "EPSILON_WANT",
    "Gate",
    "OBLIGATION_REMARK_COST",
    "RUNG_COST",
    "HOOK_NAME",
    "HOOK_TABLES",
    "MIGRATION_BATCH",
    "MOMENT_ENV",
    "Moment",
    "MomentTask",
    "WRITER",
    "band",
    "decay",
    "focus_entry",
    "focus_keys",
    "focus_row",
    "gate_rng",
    "glance_aside_dwell_s",
    "glance_aside_period_s",
    "his_onset",
    "his_turn_live",
    "hold_window_s",
    "interruptible_reading",
    "interruptible_word",
    "recent_gists",
    "look_credit",
    "moment_row",
    "openness_for",
    "openness_row",
    "raise_to",
    "register",
    "render",
]


# ------------------------------------------------------------- the holder


#: BRIEF 557: `_answer_new_openings`' one read, spelled once (`hold_tick_reads`).
OPENINGS_READ: tuple[tuple[Any, ...], dict[str, Any]] = (
    ("ledger",), {"where": {"source": rows.SOURCE}, "order": "id desc", "limit": 20})
#: BRIEF 557: the scrobbles the track-start emote reads (`_scrobbles`).
SCROBBLES_LIMIT = 5


class Moment:
    """C1's variables, their persistence, and the policy they render.

    ONE OBJECT AND ONE ROW. The five things C1 holds are read together on every
    decision, so a reader that had to join five rows could see a focus from one
    tick beside an openness from another.

    THE REST FACTOR COMES FROM THE IN-PROCESS SCALAR, never the `body.rest` row
    (deviation 2): one reader, and the row is a record rather than a source. The
    factor is `1 - depth`, so an idle policy SCALES as the robot sinks and is
    SILENT at depth 1 -- `render` returns None there and nothing is pushed.

    NOTHING IS WRITTEN UNTIL `tick`. Raising focus is a note; the row, the
    openness edge and the policy all move on the tick, so a burst of notes
    inside one turn costs one write and one policy change.
    """

    def __init__(
        self, store: Any, *, relay: Any = None, rest: Any = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self._store = store
        #: BRIEF 557: the tick's reads, taken ahead from the first prefetch.
        hold_tick_reads(store)
        #: BRIEF 632: `mind.engagement`'s state, held HERE and nowhere else (the
        #: gate reads it, `MomentTask._fold_engagement` folds into it off the
        #: loop). None until the first fold loads it: the level is then 0.
        self.engagement: dict[str, Any] | None = None
        self._relay = relay
        #: **TASK 171: AN OBJECT WITHOUT `depth` IS REFUSED HERE, AT BOOT.**
        #: `None` is still accepted and still reads awake (`rest_factor`'s own
        #: docstring says why), but a WRONG object is a wiring bug and must not
        #: be able to wear awake's value: `app.py` passed the `RestWatcher` for
        #: as long as this class existed, `getattr(..., "depth", 0.0)` returned
        #: the fail-open default on every call, and `rest_factor()` was 1.0 at
        #: every depth with nothing anywhere able to say so. One line, at the
        #: one instant the two cases are still distinguishable.
        if rest is not None and not hasattr(rest, "depth"):
            raise TypeError(
                "Moment(rest=...) needs the RestScalar (gates.rest), which has "
                f"`depth` and `asleep`; got {type(rest).__name__}, which has "
                "neither -- `rest_factor()` would read 1.0 at every depth"
            )
        self._rest = rest
        self._clock = clock
        self._wall = wall
        #: who -> (f at the last raise, the reason, the monotonic instant)
        self._focus: dict[str, tuple[float, str, float]] = {}
        self._bands: dict[str, str] = {}
        self.openness = rows.OPENNESS_AVAILABLE
        self._openness_at = clock()
        self._policy_kind: str | None = None
        #: The `who` of the last policy actually PUSHED (task 152). `None`
        #: means unkeyed or nothing pushed yet; the two are told apart by
        #: `_policy_kind` beside it, which is why both are published.
        self._policy_who: str | None = None
        #: **THE QUANTITY EVERY GAZE DECISION READS, AND UNTIL NOW THE ONE
        #: NOTHING COULD SEE.** `tick` calls `best_focus(present)` and hands the
        #: pair to `openness_for` and `render`; neither the level nor the person
        #: was stored, written to `moment_row`, or published, so RYAN-DECISIONS
        #: 59 cost gx10-1 a sampler, a source read and an INFERENCE to reach a
        #: number that was in a local variable the whole time.
        #:
        #: **`_best_who` IS None FOR THE OPPOSITE REASON `_policy_who` IS.**
        #: There, `None` would mean "match everything" on a pushed policy, so an
        #: unreadable key renders `POLICY_WHO_UNREADABLE` instead. Here `None` is
        #: a REAL reading -- `best_focus` returns `(None, 0.0)` from an empty
        #: roster -- and it is the exact reading 59 is about. Two conventions in
        #: one dict is a trap, so the difference is stated rather than inferred.
        self._best_who: str | None = None
        self._best_f: float = 0.0
        #: How many keys the last tick was decided over. 0 before the first
        #: tick, which is the honest reading and not a missing one.
        self._present_n: int = 0
        #: GX10-1, 2026-10-13: **`MomentTask.migrated` COUNTED THE ATTEMPT, NOT
        #: THE MOVE**, and published the total under a comment reading "the
        #: levels that followed a re-key". A successful move and a total no-op
        #: produced the same increment, so a reader asking "is the migration
        #: follower working?" got a reassuring non-zero from a mechanism that
        #: had never once worked on the row shape it was answering about (0 of
        #: 7 `was_key='id:Ryan'` down-migrations that evening moved anything).
        #: There was no state of the system that would make that number
        #: different, which is "name the state that would change this number"
        #: failing -- the same family as `motion.sfx.accepted` 70 beside
        #: `dropped_no_audio` 70, and as `turns.spoken_ms` 640 beside
        #: `samples_out` 0. A count of the wrong verb.
        #:
        #: So `migrate` counts ITS OWN OUTCOMES, at the three lines that decide
        #: them, and the follower reads the deltas rather than its own attempts.
        #: The three are exhaustive for a call that gets past the two guards,
        #: and they are kept apart because they send a reader to three
        #: different places:
        #:
        #:   `migrations_moved`   a level landed on the survivor. The verb the
        #:                        follower exists for.
        #:   `migrations_empty`   the retired key held nothing. On a row whose
        #:                        direction is inverted this is EVERY call, so
        #:                        it is the discriminator for the fault above
        #:                        and not a quiet success.
        #:   `migrations_stale`   the retired key held a level and the
        #:                        survivor's own was fresher, so it was
        #:                        dropped. Healthy: `best_focus` already
        #:                        matches, and nothing followed because
        #:                        nothing needed to.
        #:
        #: They are counters on the OBJECT and not rows: raising and moving
        #: focus are notes, and `Moment`'s own rule is that nothing is written
        #: until `tick`.
        self.migrations_moved = 0
        self.migrations_empty = 0
        self.migrations_stale = 0
        #: who -> the dismissal's monotonic instant plus its half-life (BRIEF
        #: 484: the pressure's; the persisted remaining seconds are unchanged)
        self._withdrawn: dict[str, float] = {}
        #: who -> that withdrawal's half-life, when this process was given it.
        self._withdraw_hl: dict[str, float] = {}
        self._episodes: dict[str, Any] = {}
        self._cooldowns: dict[str, float] = {}
        self._boredom_at: float | None = None
        self._held: list[dict[str, Any]] = []
        #: TASK 142 PART 3: THE LAST ROOM PAYLOAD THIS MOMENT SAW, for the
        #: interesting-view EDGE. Held in the process and never written: it is the
        #: previous value of somebody else's row, which is not a fact about the
        #: robot and has no business in the store. `None` means the first tick,
        #: where there is no edge by construction -- a change needs a before.
        self._room_seen: dict[str, Any] | None = None
        #: BRIEF 277: THE MEMORY LIVES WHERE THE EDGE LIVES. `_room_seen` is
        #: the last payload; this is when each LABEL was last in one, on the
        #: brain's clock. Both are this process's, so both are seeded on the
        #: first payload after boot -- see `_interesting_view`.
        self._label_last_seen: dict[str, float] = {}
        self._labels_seeded = False
        #: BRIEF 284 STEP 2: the same memory for the gist's ACTIVITY, keyed by
        #: the activity string. A SECOND map and not a second namespace in the
        #: first, because the two vocabularies are different populations --
        #: `seen_labels` reads object labels and nothing else -- and one map
        #: holding both would let an object called `idle` answer the activity's
        #: question. Seeded from the first payload only; see `_interesting_view`.
        self._activity_last_seen: dict[str, float] = {}
        #: BRIEF 284 STEP 1: has the boot seed been taken out of `entities`
        #: yet? Separate from `_labels_seeded`, which is the FIRST PAYLOAD's
        #: flag: the store read must happen on the first tick whether or not
        #: `state.room_now` could be read, and a tick that found no room
        #: payload must not leave the memory unseeded for the life of the
        #: process.
        self._store_seeded = False
        #: What that read found, for the boot line and for a reader asking
        #: afterwards whether it saw anything: `perception/tick.py`'s
        #: `identity_seed` record, one table over. `None` until the first tick.
        self.view_seed: dict[str, Any] | None = None
        #: The subject of the curiosity already noted for the CURRENT interesting
        #: view, so a thing it is still staring at is not re-noted every tick.
        #: "one curiosity is noted, not one per tick" is the brief's own
        #: acceptance line, and `note_curiosity` appends a ledger row per call --
        #: so a per-tick note would make the memory family a sampler.
        self._view_noted: str | None = None
        #: THE DWELL IS A BOUNDED WINDOW, NOT A TICK. A one-tick dwell was my
        #: first version and it was wrong in a way the tests caught: the next
        #: tick re-rendered the policy with the SHORTER period, and a changed
        #: `period_s` is a different `Explore`, so `set_policy` would push it and
        #: the relay could re-draw a goal -- undoing the very dwell the view was
        #: supposed to create. The window is held here so the policy stays still
        #: for as long as the robot is meant to be looking.
        self._dwell_until: float | None = None
        self._dwell_why: str | None = None
        self._dwell_subject: str | None = None
        #: Counters for `/health`'s social block, where this part is readable.
        self.views_held = 0
        #: BRIEF 521: the restless level the last tick read, for `describe`
        #: (`/health`, on the loop outside the read-ahead); BRIEF 522: the
        #: constructor's reading (below) before the first tick.
        self._restless_read: float | None = None
        self.curiosities_noted = 0
        self.discharges = 0
        #: TASK 139.2: `source:target:why` -> cost units, and per key the monotonic
        #: instant it was last decayed. PER KEY rather than one tick stamp, because
        #: the gate refuses several candidates in one tick and a single stamp would
        #: give the whole gap to whichever was refused first and nothing to the rest.
        self._pressure: dict[str, float] = {}
        self._pressure_at: dict[str, float] = {}
        #: BRIEF 367 (3b): `(key, wall)` per DELIVERED want-less initiation, on
        #: the moment because the gate prices with it and the answerer writes
        #: it, and both already share this object. Keys are `empty_bid.key_for`'s.
        #: BRIEF 389: taken up from `state.social.empty_bid_run` below.
        self._empty_bids: list[tuple[str, float]] = []
        self.empty_bids_noted = 0
        #: BRIEF 374: the room's RUN of want-less bids delivered and not taken
        #: up, which raises the same term (`empty_bid.Run`). **BRIEF 387: KEPT
        #: IN STATE** (`state.social.empty_bid_run`), written on every change
        #: and taken up here: a restart that forgot the run began every boot at
        #: step 0, and nine restarts were nine bid bursts.
        from . import empty_bid as _empty_bid

        _stored = _empty_bid.load_row(store)
        self._empty_run = _empty_bid.run_from_row(_stored) or _empty_bid.Run()
        self.empty_run_loaded = self._empty_run.step > 0 or self._empty_run.last_at is not None
        self.empty_run_writes = 0
        #: BRIEF 389: AND THE 367 TERM'S RECENT ACTS, from the same row. Until
        #: 389 `_empty_bids` began every process empty, so the first want-less
        #: act after a restart paid none of the acts the minute before it.
        self._empty_bids = _empty_bid.recent_from_row(_stored, now=self._wall())
        self.empty_bids_loaded = len(self._empty_bids)
        self._last_row: dict[str, Any] | None = None
        #: BRIEF 380 (3): the wall instant the newest DUE reaction item's shelf
        #: runs out, or None -- set by `MomentTask._agenda_candidates` from the
        #: agenda's own `due` each tick, read by the gate. While it is ahead, a
        #: want-less bid is held: the robot has something to say about what he
        #: just did, and a wordless glance would spend the moment on nothing.
        self._reaction_due_until: float | None = None
        self.writes = 0
        self.openness_rows = 0
        #: TASK 242: how many focus keys this process has forgotten. A map that
        #: only ever grew is why 124 keys stood for one man, and a prune with
        #: no counter would be a silent one -- `asides`' own lesson: a number
        #: that says the mechanism ran, beside the map size `describe()` already
        #: renders.
        self.focus_pruned = 0
        self.focus_rows = 0
        self.policy_sets = 0
        self.loaded = self._load()
        #: BRIEF 522: the level read HERE, with the constructor's other reads
        #: (the app builds the moment on a worker thread), so `describe` before
        #: the first tick -- the boot's `social moment: attached` line, on the
        #: loop -- publishes it without a store read.
        self._restless_read = self._restless_level()

    # ---- the readings ------------------------------------------------

    def engagement_level(self) -> float:
        """BRIEF 632: the level of the person it is talking with, now (wall)."""
        from mind import engagement as engagement_mod

        return engagement_mod.level_of(getattr(self, "engagement", None), self._wall())

    def rest_factor(self) -> float:
        """`1 - depth` from the in-process scalar, or 1.0 when there is none.

        A missing scalar reads AWAKE rather than asleep: the robot's default is
        to be available, and a reader that treated an absent instrument as
        sleep would silence a robot nobody had put to bed. **That policy is
        right and it is not what broke** (task 171).

        **WHAT BROKE IS THAT `getattr(obj, "depth", 0.0)` CANNOT REPORT
        ABSENT.** The fail-open default and the wrong-object case collapse onto
        the same value, so "the scalar says depth 0" and "this argument has no
        depth at all" were spelled identically -- and the one that means
        MIS-WIRED wore awake's own number for as long as the line existed. The
        explicit `None` branch below catches the only absence the author
        imagined; `app.py` passed the `RestWatcher`, which has no `depth`, and
        nothing could say so. The check moved to the CONSTRUCTOR, which refuses
        such an object in one line at boot, so this reader can stay a reader.
        """
        if self._rest is None:
            return 1.0
        try:
            depth = float(self._rest.depth or 0.0)
        except Exception:  # noqa: BLE001 - a reading never costs a tick
            log.warning("moment: rest depth read failed", exc_info=True)
            return 1.0
        return max(0.0, min(1.0, 1.0 - depth))

    def asleep(self) -> bool:
        """FULL SLEEP, forwarded from the scalar that owns it.

        `RestScalar.asleep` (`turn/gates.py`) is `enabled and resting` --
        full sleep only (decision 69; this docstring said `resting or depth >
        0.0`, which the code had stopped implementing, and brief 459 made it
        true). Forwarded rather than recomputed here from `rest_factor`,
        because a second expression over the same quantity is how `bid.py:316`
        and `submit.py:139-140` came to disagree about the same robot.

        **NO BID'S DOOR READS THIS ANY MORE** (brief 459): they read `quiet`
        below, which is true from the first heavy blink and latched.

        No scalar reads AWAKE, for `rest_factor`'s own reason above.
        """
        if self._rest is None:
            return False
        try:
            return bool(self._rest.asleep)
        except Exception:  # noqa: BLE001 - a reading never costs a tick
            log.warning("moment: rest asleep read failed", exc_info=True)
            return False

    def quiet(self) -> bool:
        """**BRIEF 459: `RestScalar.quiet`, forwarded** -- the one predicate
        every bid's door in this package reads (the answer, the act, the
        occasion's drain, social submit). True from depth 0.3 (the eyes' heavy
        blink), latched until a wake; see `RestScalar.quiet` for the contract.

        No scalar reads NOT quiet, for `rest_factor`'s own reason above.
        """
        if self._rest is None:
            return False
        try:
            return bool(self._rest.quiet)
        except Exception:  # noqa: BLE001 - a reading never costs a tick
            log.warning("moment: rest quiet read failed", exc_info=True)
            return False

    def focus_of(self, who: str, now: float | None = None) -> float:
        """`F(p)` as of `now`, decayed. The stored value is the last RAISE."""
        entry = self._focus.get(who)
        if entry is None:
            return 0.0
        f, _reason, at = entry
        return decay(f, (self._clock() if now is None else now) - at)

    def best_focus(self, present: list[str], now: float | None = None) -> tuple[str | None, float]:
        """The present person to attend to, and their `F`. **BAND, THEN RUNG, THEN `F`.**

        TASK 242. This used to be `max` over `F` alone with a strict `>`, and
        for a house with one man in it under three handles that is a coin toss
        decided by raise order: on 2026-10-20 the head followed `tr:257cc2` for
        41.9 s and `tr:5de475` for 25.8 s of a 337.5 s exchange with Ryan,
        aimed at a track that was his own face unembedded while `id:Ryan` sat
        present with a level a hair lower.

        **THE BRIEF SAYS "AMONG TIED KEYS" AND EXACT TIES ARE NOT THE CASE.**
        The old code's fault is NOT a tie-break: `focus_of` DECAYS the stored
        level from its own raise instant, so two keys raised to 1.0 by one turn
        never sit at 1.0 together -- the later raise is simply worth more now,
        and the live reading was `anon:450ed9` at 0.3268 against `id:Ryan` at
        0.3086, raise instants 33 s apart. A preference that fired only on
        float equality would therefore almost never fire, and worse, the one
        place it WOULD fire is a frozen test clock. So "tied" has to mean tied
        in the thing a consumer acts on, which is the BAND: `render` reads
        `band(best_f)` and not `best_f`, `openness_for` reads a threshold, and
        `_availability` reads `band == HIGH`.

        So the order is `(band, rung, f)`:

          * **band first**, so a genuinely engaged second person in the high
            band still outranks a forgotten `id:` key decayed to silence. A
            rung-dominant rule would have pinned the head on a named person
            the robot had not spoken to in twenty minutes while someone else
            was talking to it, which is the same fault with the sign flipped.
          * **rung second**, so inside one band the strongest handle for a
            person wins and a duplicate `tr:`/`anon:` key can never take the
            head off `id:Ryan`.
          * **`F` last**, which is what it was.

        `FOCUS_BANDS` is ordered strongest-first and is read for the rank
        rather than restated, so the edges stay in `band()` alone.

        `(None, 0.0)` from an empty roster is unchanged and is a REAL reading,
        not a failure: see `_best_who`'s block in `__init__`.
        """
        best: tuple[str | None, float] = (None, 0.0)
        best_key: tuple[int, int, float] | None = None
        for who in present:
            f = self.focus_of(who, now)
            #: `f > 0.0` KEEPS THE OLD READING EXACTLY. The pre-242 loop was
            #: `f > best[1]` from a 0.0 seed, so a roster of keys that hold no
            #: level at all returned `(None, 0.0)` -- and `describe()`'s
            #: `best_who` block names that None as the reading that says the
            #: ROSTER was empty rather than the levels. A comparison seeded
            #: below zero would have made every present key a candidate and
            #: retired that instrument in silence.
            if f <= 0.0:
                continue
            key = (_band_rank(band(f)), rows.key_rung(who), f)
            if best_key is None or key > best_key:
                best, best_key = (who, f), key
        return best

    # ---- the notes ---------------------------------------------------

    def note(self, who: str, reason: str, *,
             amount: float | None = None) -> float:
        """An interaction with `who`. Returns the new `F`. Writes nothing.

        A LOOK IS NOT A REASON (design 3.1), so a caller that wants to answer a
        look calls C2's glance and not this -- `raise_to` raises `ValueError` on
        anything outside the three reasons, which is what makes "a glance raises
        F" a mutant this module's vocabulary refuses rather than a number to get
        wrong.

        `amount` is forwarded and never defaulted here: since task 227 a look's
        amount is `look_credit(held_s)` on the scene's hold, and `raise_to` is
        the one place that decides what a missing amount means (it refuses).
        """
        now = self._clock()
        f = raise_to(self.focus_of(who, now), reason, amount=amount)
        self._focus[who] = (f, reason, now)
        return f

    def migrate(self, key: str, retired_from: str) -> float:
        """Move the focus held under a RETIRED person key onto the surviving one.

        TASK 142 PART 0's second half, and it is the SAME FAULT ONE STEP LATER:
        a level raised on `anon:450ed9` and left there when perception re-keys
        him to `id:Ryan` is a level `best_focus(present)` can never match, so
        Follow is never rendered for exactly the reason Part 0 exists. Perception
        re-keys him many times an hour -- FOURTEEN `person.key_migrated` rows in
        one evening, every one of them toward `id:Ryan`
        (`brain/mind_loop/presence.py`'s task 133 Part B note) -- so this is the
        common case and not an edge.

        **THE SURVIVOR'S OWN LEVEL IS NEVER LOWERED.** Both keys can hold a
        level (he was seen as a stranger and as himself in one episode), so the
        two are compared DECAYED TO NOW and the higher one survives, carried as
        the whole stored triple so its raise instant and reason travel with it.
        Taking the retired key's value unconditionally would walk a fresh 1.0
        backwards onto a minutes-old one; taking the survivor's would throw away
        the raise this function exists to rescue.

        The band is carried too, or the next tick reads a band edge the person
        never crossed and writes a `social.focus` row about a migration.

        Returns the surviving key's `F` after the move. Writes no row: raising
        and moving focus are notes, and the row moves on the tick (`Moment`'s
        own rule, "NOTHING IS WRITTEN UNTIL `tick`").
        """
        if not isinstance(key, str) or not key or key == retired_from:
            return self.focus_of(key) if isinstance(key, str) and key else 0.0
        if not isinstance(retired_from, str) or not retired_from:
            return self.focus_of(key)
        leaving = self._focus.pop(retired_from, None)
        self._bands.pop(retired_from, None)
        if leaving is None:
            self.migrations_empty += 1
            return self.focus_of(key)
        now = self._clock()
        staying = self._focus.get(key)
        if staying is None or decay(leaving[0], now - leaving[2]) > decay(
                staying[0], now - staying[2]):
            self._focus[key] = leaving
            self._bands[key] = band(decay(leaving[0], now - leaving[2]))
            self.migrations_moved += 1
        else:
            self.migrations_stale += 1
        return self.focus_of(key, now)

    def prune_focus(self, present: list[str], now: float | None = None) -> int:
        """Forget keys that are gone AND decayed below anything that acts. Task 242.

        **THE MAP WAS PRUNED NOWHERE.** Before 242 `_focus` was written by
        `note`, `migrate` and `load` and popped ONLY by a migration, and the
        whole of it is persisted into `state.social.moment` and restored, so it
        accumulated across every restart: 124 keys on gx10-1 on 2026-10-20
        (`tr:` 100, `anon:` 23, `id:` 1) for a house with one man in it, every
        one of them rendered on `/health` by `describe()`.

        **THE BOUND IS A LEVEL, NOT AN AGE, AND IT IS DERIVED.** Brief 242 asks
        for "longer than the focus half-life"; a time bound has to assume what
        the raise was worth, and `migrate` and `load` both install levels that
        are already decayed. The level that matters is the lowest one any
        consumer acts on, which is `FOCUS_TRAILING_F`: `render`'s second Follow
        arm is the last thing that reads a level at all, `band()` calls
        everything under it `silent`, and `hold_window_s` is written against
        exactly that edge. So a key goes when it is ABSENT from `present` and
        its decayed level is under `FOCUS_TRAILING_F` -- which from a 1.0 raise
        is 814.1 s, two half-lives (407.07 s), so the brief's bound is met and
        exceeded without naming a second constant.

        **ABSENT FROM `present` IS THE OTHER HALF AND IT IS NOT REDUNDANT.** A
        present person's level is allowed to decay to silence and come back on
        their next word; dropping it would cost them their history mid-room.
        The pair is "gone AND spent".

        **`_bands` GOES WITH IT.** Leaving the band behind is the fault
        `migrate`'s own docstring names: the next time that key returns, the
        stale band makes the tick write a `social.focus` row about an edge the
        person never crossed.

        Nothing is pruned that could change a decision: a key under
        `FOCUS_TRAILING_F` cannot win `best_focus` against anything in a higher
        band, and when every present key is that low the policy is `Explore`
        either way. Returns how many went.
        """
        at = self._clock() if now is None else now
        here = {w for w in present if isinstance(w, str)}
        spent = [who for who in self._focus
                 if who not in here
                 and self.focus_of(who, at) < rows.FOCUS_TRAILING_F]
        for who in spent:
            self._focus.pop(who, None)
            self._bands.pop(who, None)
        self.focus_pruned += len(spent)
        return len(spent)

    def hold_candidate(self, candidate: Any) -> bool:
        """TASK 136 D1: put a candidate on the held queue. False if it bypassed it.

        AN OBLIGATION BYPASSES THE QUEUE (plan D1) and this returns False for it
        without holding it: an obligation is something the robot said it would do,
        and holding one behind four curiosities until an opening is how a promise
        quietly becomes a lie. The caller flushes it at once.
        """
        from mind.candidates import hold
        if getattr(candidate, "obligation", False):
            return False
        self._held = hold(self._held, candidate, now=self._clock())
        return True

    # ---- the pressure (139.2) ----------------------------------------

    def _decayed(self, key: str, at: float) -> float:
        """This want's pressure at `at`, through route's own decay. PURE.

        **IT MUTATES NOTHING, and the first version did.** It dropped a key whose
        decayed value fell under route's 0.05 floor -- and the gate READS the pressure
        before it decides and WRITES it only on a cost refusal, so the read kept
        deleting the stamp the accrual measures its gap against, the gap was 0 every
        tick, and nothing ever accrued. The symptom was a want refused on cost for 900
        s with its pressure pinned at 0.0; the cause was a reader with a side effect.
        A read answers, a `press` decides what to keep.
        """
        from mind.candidates import decay_pressure
        value = self._pressure.get(key)
        if value is None:
            return 0.0
        return float(decay_pressure({key: value}, at, self._pressure_at.get(key))
                     .get(key, 0.0))

    def wall_now(self) -> float:
        """The moment's OWN wall clock, for a row the task stamps (task 139.6).

        The task has only a monotonic clock, and `social.initiate`'s `ts` is a wall stamp
        like every other row's. Borrowing the moment's clock rather than giving the task a
        second one keeps ONE wall clock behind every `social` row: two would be the
        clock-domain crossing this file has paid for twice (0019's `strftime('%s','now')`,
        138's cap against `ledger.ts`).
        """
        return self._wall()

    def note_empty_bid(self, key: str, *, at: float | None = None) -> None:
        """BRIEF 367 (3b): a want-less act was DELIVERED toward `key`."""
        from . import empty_bid

        now = self._wall() if at is None else float(at)
        self._empty_bids = empty_bid.prune(self._empty_bids, now=now)
        self._empty_bids.append((str(key or empty_bid.ROOM), now))
        self.empty_bids_noted += 1
        #: BRIEF 374: and the run takes a step.
        empty_bid.note_run(self._empty_run, now=now)
        #: BRIEF 387: and the step is kept.
        self._save_empty_run()

    def _save_empty_run(self) -> None:
        """BRIEF 387: the run's row, on every change. Never raises.

        BRIEF 389: with the 367 ledger beside it (`recent`), so both are one
        write and a reader of the row sees the two as they were together.
        """
        from . import empty_bid

        if empty_bid.save_run(self._store, self._empty_run, writer=WRITER,
                              recent=self._empty_bids):
            self.empty_run_writes += 1
        else:
            log.warning("moment: the empty-bid run was not written")

    def empty_bid_run(self, *, at: float | None = None) -> dict[str, Any]:
        """BRIEF 374: the run as of `at` (`empty_bid.run_state`). A pure read."""
        from . import empty_bid

        now = self._wall() if at is None else float(at)
        return empty_bid.run_state(self._empty_run, now=now)

    def empty_bid_hold(self, *, at: float | None = None) -> float:
        """BRIEF 374: the run's part of the empty-bid term now. A pure read."""
        from . import empty_bid

        now = self._wall() if at is None else float(at)
        return empty_bid.hold(self._empty_run, now=now)

    def reset_empty_bid_run(self, cause: str, *, at: float | None = None) -> bool:
        """BRIEF 374: his take-up, his turn or an arrival ends the run."""
        from . import empty_bid

        now = self._wall() if at is None else float(at)
        ended = empty_bid.reset_run(self._empty_run, cause, at=now)
        if ended:
            #: BRIEF 387: a reset is a change, and is kept like a step.
            self._save_empty_run()
        return ended

    def note_reaction_due(self, until: float | None) -> None:
        """BRIEF 380 (3): a reaction item is due until `until` (None: none is)."""
        self._reaction_due_until = None if until is None else float(until)

    def reaction_due(self, *, at: float | None = None) -> bool:
        """BRIEF 380 (3): is a reaction item due now? A pure read."""
        until = self._reaction_due_until
        now = self._wall() if at is None else float(at)
        return until is not None and now < until

    def empty_bid_term(self, key: str, *, at: float | None = None) -> float:
        """BRIEF 367 (3b): what a want-less act toward `key` pays on top of its
        rung's cost now. A pure read."""
        from . import empty_bid

        now = self._wall() if at is None else float(at)
        return empty_bid.term(self._empty_bids, str(key or empty_bid.ROOM), now=now)

    def pressure_of(self, key: str, *, now: float | None = None) -> float:
        """This want's pressure NOW, decayed. A pure read: it accrues nothing."""
        return self._decayed(key, self._clock() if now is None else float(now))

    def drop_pressure(self, key: str) -> bool:
        """TASK 310: forget what this want has accumulated. Returns whether it had any.

        **THE ONE CALLER IS THE COOLING** (`_agenda_candidates` below), and it
        is the whole reason this exists: design 3.4's rule is that wants below
        threshold ACCUMULATE rather than vanish, which is right for a want that
        keeps being refused by the room and wrong for one he was offered in
        words and did not answer. Without this a cooled topic's value would
        halve while its pressure kept climbing at 0.02/s, and the pressure
        would win back the drive the cooling just took -- the cooling would
        read as working and change nothing.

        THE STAMP GOES WITH THE VALUE, unlike `_decayed`'s reader-with-a-side-
        effect fault: dropping the value and keeping the stamp would make the
        next `press` integrate a zero gap, which is 139.2's nothing-ever-
        accrues bug. A dropped want starts over, stamp and all.
        """
        had = self._pressure.pop(key, None) is not None
        self._pressure_at.pop(key, None)
        return had

    def press(self, key: str, *, now: float | None = None) -> float:
        """Integrate ONE refusal of this want, and return its pressure after it.

        Called by the gate on a `cost` refusal and on no other: design 3.4's rule is
        that wants BELOW THRESHOLD accumulate, so a want refused because the robot is
        resting or speaking is blocked rather than unaffordable and accrues nothing. A
        want that was admitted never reaches here at all.

        THE FIRST OFFERING ACCRUES NOTHING and plants the stamp instead, because an
        integral needs an interval: the second offering is the first one with a gap to
        integrate over. That is why the stamps are kept separately from the values --
        a want seen once has a stamp and no pressure, and discarding the stamp with the
        sub-floor value is exactly the fault `_decayed` records above.
        """
        from mind.candidates import (
            PRESSURE_FLOOR,
            PRESSURE_STAMP_TTL_S,
            prune_pressure,
        )
        from mind.candidates import (
            press as press_pressure,
        )
        at = self._clock() if now is None else float(now)
        last = self._pressure_at.get(key)
        current = self._decayed(key, at)
        #: The gap is since this want was last SEEN, capped inside `candidates.press`:
        #: a want that went away for an hour has decayed in the meantime, and crediting
        #: the whole absence to the ADD would clear everything at once.
        gap = 0.0 if last is None else max(0.0, at - last)
        bag: dict[str, float] = {key: current} if current > 0.0 else {}
        press_pressure(bag, key, gap_s=gap)
        value = float(bag.get(key, 0.0))
        #: **699: THE STAMP IS THE LAST CREDITED INSTANT.** A result under the floor is
        #: not kept, and its time is NOT used up: moving the stamp past a dropped press
        #: (139.2 to 698) meant offerings under ~2.5 s apart banked nothing, for ever --
        #: the more often a want was asked, the less it banked. The floor prunes what
        #: has DECAYED (`_decayed`); a sub-floor ADD is carried by leaving the stamp, so
        #: the next press integrates the whole gap. The first offering still plants it.
        if value >= PRESSURE_FLOOR:
            self._pressure[key] = value
            self._pressure_at[key] = at
        else:
            self._pressure.pop(key, None)
            if last is None:
                self._pressure_at[key] = at
        #: **BOTH DICTS ARE BOUNDED BY AGE, NOT BY COUNT** (139.2b's ruling, and 139.2's
        #: own fault twice over). A count bound evicts the oldest-SEEN want, which in a
        #: round-robin larger than the bound is always the one about to be offered next:
        #: 139.2's stamp cap made NOTHING accrue for ANY want (measured at 40 wants), and
        #: its value cap left ~85 % of gx10-1's 207 wants structurally unreachable. Age
        #: starves nobody, and the ceiling below is a safety net that SAYS when it fires.
        reading = prune_pressure(self._pressure, self._pressure_at, now=at)
        stale_before = at - PRESSURE_STAMP_TTL_S
        for k, seen in list(self._pressure_at.items()):
            if seen < stale_before and k not in self._pressure:
                self._pressure_at.pop(k, None)
        if reading.get("over_ceiling"):
            #: NEVER SILENT. A log line for a reader of `brain.log` and a ledger row for a
            #: census, carrying counts and the oldest age -- never the keys, which would
            #: make a warning into a census of what the robot wants.
            log.warning("moment: the pressure ceiling fired (size %s, oldest %ss)",
                        reading.get("size"), reading.get("oldest_age_s"))
            self._append({"event": rows.PRESSURE_CEILING, "ts": _iso(self._wall()),
                          "size": int(reading.get("size") or 0),
                          "oldest_age_s": float(reading.get("oldest_age_s") or 0.0),
                          "dropped": int(reading.get("dropped_oldest") or 0),
                          "stale": int(reading.get("stale") or 0)})
        return value

    def _pressure_now(self, now: float) -> dict[str, float]:
        """Every want's pressure decayed to `now`, for the row. Drops what the floor
        drops, so the row carries what a fresh process would take up."""
        out = {}
        for key in sorted(self._pressure):
            value = self._decayed(key, now)
            if value > 0.0:
                out[key] = value
        return out

    def flush_held(self) -> list[dict[str, Any]]:
        """The live held entries, oldest first, and the queue EMPTIED.

        TAKEN, not read (the `_audio_run_id` rule): a flush that left the queue in
        place would offer the same candidates at the next opening too, and the
        gates are re-checked per flush precisely because a candidate that was
        worth doing then may not pass now. Expired entries are dropped here rather
        than returned, so an opening never acts on something stale.
        """
        from mind.candidates import due
        now = self._clock()
        live = due(self._held, now=now)
        self._held = []
        return live

    def withdraw(self, who: str, *, for_s: float) -> None:
        """Hold `who` at arm's length (design 3.3). BRIEF 484 (12): `for_s` is
        the HALF-LIFE of the withdrawal's pressure, no longer a deadline.

        `_withdrawn[who]` stays `at + for_s` (so the persisted remaining seconds
        and a restart's correction are unchanged) and `at` is read back from it
        with the half-life this process was given (`addressing.WITHDRAW_S` for
        one it was not: the only production value)."""
        half = max(0.0, float(for_s))
        self._withdrawn[who] = self._clock() + half
        self._withdraw_hl[who] = half

    def withdraw_pressure(self, who: str) -> float:
        """BRIEF 484 (12): the withdrawal's pressure on `who` now, 0.0 with none.

        `WITHDRAW_W` at the dismissal, halving every half-life (the old 30
        minutes), and from his next voice turn after it (`since_his_turn_s`,
        the one reader of a turn of his) every `WITHDRAW_ANSWERED_HL_S`: he
        took the robot up again, so it comes back within a minute or two.
        """
        until = self._withdrawn.get(who)
        if until is None:
            return 0.0
        from mind.common import pressure

        from . import addressing

        half = self._withdraw_hl.get(who, addressing.WITHDRAW_S)
        now = self._clock()
        at = until - half
        answered = None
        try:
            from ..mind_loop.inner_life import since_his_turn_s

            since = since_his_turn_s(self._store, now=self._wall())
            if since is not None and now - since > at + WITHDRAW_TURN_GRACE_S:
                answered = now - since
        except Exception:  # noqa: BLE001 - a reading never costs the withdrawal
            log.warning("moment: his turn could not be read for the withdrawal",
                        exc_info=True)
        return pressure(at, now=now, weight=WITHDRAW_W, half_life=half,
                        answered_at=answered, answered_half_life=WITHDRAW_ANSWERED_HL_S)

    def withdrawn_from(self, who: str) -> bool:
        """BRIEF 484 (12): withdrawn while the pressure is at or over
        `WITHDRAW_WANT` (was: until the 30 minutes ended)."""
        if who not in self._withdrawn:
            return False
        if self.withdraw_pressure(who) < WITHDRAW_WANT:
            self._withdrawn.pop(who, None)
            self._withdraw_hl.pop(who, None)
            return False
        return True

    # ---- task 142 part 3: restlessness, the view, and the discharge ----

    def _restless_level(self, *, default: float | None = 0.5) -> float | None:
        """`state.mind.drives`'s `levels.restless`, or `default` with no row.

        **TASK 202 MADE THE DEFAULT A PARAMETER RATHER THAN ADDING A SECOND
        READER.** The mull candidate wants the same number and must NOT take
        0.5 from a cold store -- for the cadence below, 0.5 is the known-good
        constant this part replaced, and for a want it would be half a want
        invented out of a missing row. Two readers of one key is how
        `pcm_sec`/`pcm_seconds` happened, so there is still exactly one, and
        each caller declares what an absent row means to it. `None` says
        ABSENT, which is the distinction a float default cannot carry (the
        `getattr(..., 0.0)` lesson of decision 67).

        **THE DEFAULT IS THE MID LEVEL BECAUSE THE MID LEVEL IS THE OLD
        CONSTANT.** With no drives row -- a cold store, `BRAIN_MIND_LOOP=0`, a
        nightly job that has not run -- `explore_period_s` at 0.5 returns exactly
        the `EXPLORE_PERIOD_S` this part replaced. So a missing reading falls back
        to the behaviour Ryan already approved rather than to 0.0, which would
        read as "perfectly settled" and give the calmest cadence in the range to
        a robot nobody has measured. `competence_level` records the same fix in
        the other direction: "a MISSING growth ledger must not fake a mid need".
        Here the mid IS the known-good, so it is the honest default and the
        difference is worth the two lines of comment.
        """
        from mind.common import read_state
        row = read_state(self._store, "mind.drives")
        levels = (row or {}).get("levels") if isinstance(row, dict) else None
        value = (levels or {}).get("restless") if isinstance(levels, dict) else None
        if not isinstance(value, (int, float)):
            return default
        return max(0.0, min(1.0, float(value)))

    def _restless_published(self) -> float:
        """BRIEF 521: `describe`'s restless level, the one the last tick read
        (BRIEF 522: or the constructor, before the first tick); never a store
        read, since `describe` runs on the loop."""
        value = self._restless_read
        return 0.5 if value is None else float(value)

    def _own_activity(self) -> tuple[str, Policy] | None:
        """318: the activity in force and its BODY SIGNATURE, or None.

        **THIS IS WHAT MAKES `OPENNESS_ABSORBED` REACHABLE.** `openness_for`'s
        own comment has said since results 132's addendum that the absorbed arm
        waits for "a later faculty with a stable reading", the `interruptible`
        one having agreed with itself 3 times in 19 on byte-identical frames.
        `state.mind.activity` is that reading and it is not a model's: one
        writer (`mind_loop/activities.py`), one name out of a closed set of
        four, rewritten only when the activity changes.

        **AND IT IS WHY THE TWO LAYERS DO NOT FIGHT OVER THE HEAD.** The
        picker pushes its signature the instant it chooses, through this
        relay's own `set_policy`; this tick would otherwise push `render`'s
        `Explore` straight back over it within 100 ms and the signature would
        be a thing that is true in a test and false in the room. Reading the
        row here means the decider RENDERS the signature, so the push is
        idempotent (`GazePolicyDriver.set` answers False for a policy already
        in force) and no second writer exists.

        The signature table is the picker's own (`activities.SIGNATURES`),
        imported rather than restated: two spellings of one body signature
        would be two signatures. The import is inside the call because
        `brain.mind_loop` imports the whole inner voice and this module is
        imported by it -- the same reason `_interesting_view` imports
        `turn.gates` here and not at the top.
        """
        from mind.common import read_state

        from ..mind_loop import activities as activities_mod

        row = read_state(self._store, activities_mod.STATE)
        name = str((row or {}).get("activity") or "") if isinstance(row, dict) else ""
        signature = activities_mod.SIGNATURES.get(name)
        if not name or signature is None:
            return None
        return (name, signature)

    def _interesting_view(self) -> tuple[bool, str | None, str | None]:
        """`interesting_view` against `state.room_now`, holding the edge.

        **THROUGH `turn/gates.read_room`, WHICH IS THE BRAIN'S READER FOR THIS
        ROW.** My first version used `mind.common.read_state("room_now")` and got
        `None` on every tick: `state_key` prepends the mind's own prefix, so it
        was reading `state.mind.room_now`, a row nothing writes. The reader
        returned None, `interesting_view` fell to its not-a-dict branch, and the
        whole feature was silently inert -- with no error anywhere, because
        `read_state` fails open by design. A second spelling of a row's name is
        the fault this project keeps finding (`id:Ryan` against `Ryan` this
        morning); the repair is the same one: use the existing reader, so the key
        is spelled once by the thing that owns it.
        """
        from ..turn.gates import read_room
        room = read_room(self._store)
        now = self._wall()
        #: **WHAT THE ROOM HELD BEFORE THIS PROCESS STARTED** (brief 284 step
        #: 1). Taken once, on the first tick, BEFORE the first-payload seed
        #: below, so a label that is in the room right now is stamped `now` by
        #: that branch and a label that is NOT -- the `mouse` case, out of the
        #: room 216 s when the brain restarted -- keeps its own last sighting
        #: instead of being absent and therefore new. Independent of whether
        #: there is a payload at all, because the store read does not need one.
        if not self._store_seeded:
            self._store_seeded = True
            seeded, record = seed_label_last_seen(self._store, wall_now=now)
            self._label_last_seen.update(seeded)
            self.view_seed = record
            log.info(
                "moment: the view memory seeded %d object labels from "
                "entities (scanned %d, capped %s, skipped %s, error %s)",
                record["seeded"], record["scanned"], record["capped"],
                record["skipped"], record["error"])
        #: **THE FIRST PAYLOAD AFTER BOOT SEEDS THE MAP AND IS NOT AN EDGE**
        #: (planning's ruling, 277 amendment 2). Without this a restart finds
        #: an empty map, every label in the room is "never seen", and the
        #: robot re-asks about the furniture -- the exact failure the brief
        #: exists to end, reintroduced by the fix. It is the same rule
        #: `interesting_view` already applies to a missing `previous`, and
        #: the seed happens even when that branch would have returned early.
        if isinstance(room, dict) and not self._labels_seeded:
            self._labels_seeded = True
            self._stamp_seen(room, now)
            return (False, None, None)
        verdict = interesting_view(
            room=room, previous=self._room_seen,
            label_last_seen=self._label_last_seen,
            activity_last_seen=self._activity_last_seen, now=now)
        #: STAMPED AFTER THE VERDICT, never before: the comparison is against
        #: the PREVIOUS sighting, so stamping first would make every label
        #: zero seconds old and nothing would ever be new.
        if isinstance(room, dict):
            self._stamp_seen(room, now)
        return verdict

    def _stamp_seen(self, room: dict[str, Any], now: float) -> None:
        """This payload's labels and activity are in the room AT `now`.

        One writer for both maps and for `_room_seen`, called from the seeding
        branch and from the post-verdict stamp: three sites stamping two maps
        by hand is how one of them ends up a tick behind the other.
        """
        for label in seen_labels(room):
            self._label_last_seen[label] = now
        gist = room.get("gist")
        activity = gist.get("activity") if isinstance(gist, dict) else None
        if isinstance(activity, str) and activity:
            self._activity_last_seen[activity] = now
        self._room_seen = room

    def _note_view(self, *, why: str, subject: str | None) -> None:
        """ONE curiosity for this view, through the existing `note_curiosity`.

        Task 142 item 3: "a curiosity is noted for the inner voice through the
        existing `note_curiosity` path, so a thing it stared at is a thing it can
        think about". Deduplicated on the SUBJECT: `mind.residents.note_curiosity`
        keys on `curiosity_key(question)` and appends a ledger row on every call,
        so calling it per tick would leave the question right and the ledger a
        sampler -- `times` climbing by one a second for as long as the robot
        looks. The brief's acceptance line asks for exactly this ("one curiosity
        noted, not one per tick").

        No new row and no new knob (RYAN-DECISIONS 41): this is the memory
        family's own writer, reached on the path the tools already use.
        """
        token = f"{why}:{subject or ''}"
        if self._view_noted == token:
            return
        self._view_noted = token
        wall = self._wall()
        #: BRIEF 702c: the names the thing may have been held under, taken
        #: here from the payload this verdict was read on (no store read).
        names = self._former_names(subject) if why == "object" else ()
        if self._in_served_tick():
            #: BRIEF 557 (follow-up): THE ARM IS MADE AFTER THE TICK, OFF THE
            #: LOOP. Its reads are under keys built from the label (the
            #: entities rows, `curiosity.view.<why>.<label>`) that no prefetch
            #: can know, and its compare-and-set (`common.cas_row`) must read
            #: the row as it is: live 2026-11-18 22:29:17Z it was the one read
            #: on the loop 557's guard named. `MomentTask._tick_read_ahead`
            #: runs it on a worker thread as soon as the tick returns, at the
            #: tick's own instant (`wall`).
            self._after_tick_calls().append(
                lambda: self._arm_view(why, subject, wall, names))
            return
        self._arm_view(why, subject, wall, names)

    def _former_names(self, subject: str | None) -> tuple[str, ...]:
        """BRIEF 702c: A THING KNOWN BY A FORMER NAME IS NOT NEW TO THE ROOM.
        The other names `subject` may have been held under, from the room
        payload last seen (`_room_seen`): each object's name history
        (`room_now.objects[].names`) and the live alias table
        (`room_now.object_aliases`; the fixed entries when it carries none),
        and (BRIEF 702f) the kind relations (`room_now.object_relations`),
        through `mind.labels.former_names`. Never raises; () when unreadable."""
        if not subject:
            return ()
        try:
            from mind.labels import former_names, resolve

            from ..row_keys import (
                ROOM_OBJECT_ALIASES,
                ROOM_OBJECT_NAMES,
                ROOM_OBJECT_RELATIONS,
            )
        except Exception:
            return ()
        room = getattr(self, "_room_seen", None)
        room = room if isinstance(room, dict) else {}
        aliases = room.get(ROOM_OBJECT_ALIASES)
        want = resolve(subject, aliases)
        history: list[object] = []
        for entry in room.get("objects") or ():
            if (isinstance(entry, dict)
                    and resolve(entry.get("label"), aliases) == want):
                history.extend(n for n in entry.get(ROOM_OBJECT_NAMES) or ()
                               if isinstance(n, str))
        #: BRIEF 702f revision (B)(i): and every name related to it by kind.
        return former_names(subject, aliases=aliases, names=history,
                            relations=room.get(ROOM_OBJECT_RELATIONS))[1:]

    def _in_served_tick(self) -> bool:
        """BRIEF 557: is this the social moment's tick, served on the loop?"""
        from ..store.read_ahead import ReadAhead

        store = self._store
        return isinstance(store, ReadAhead) and store.serving_on_the_loop()

    def _after_tick_calls(self) -> list[Callable[[], None]]:
        calls = getattr(self, "_after_tick", None)
        if calls is None:
            calls = self._after_tick = []
        return calls

    def take_after_tick(self) -> list[Callable[[], None]]:
        """BRIEF 557: the work this tick left for a worker thread, handed over
        once (`MomentTask._tick_read_ahead`)."""
        calls, self._after_tick = self._after_tick_calls(), []
        return calls

    def _arm_view(self, why: str, subject: str | None, wall: float,
                  names: tuple[str, ...] = ()) -> None:
        """`_note_view`'s arm: its label reads and the compare-and-set. On a
        worker thread after a served tick (BRIEF 557), inline otherwise."""
        try:
            from mind.residents import VIEW_ORIGIN

            from mind import residents
        except Exception:
            return
        what = subject or why
        #: BRIEF 277 STEP 2: THE QUESTION NAMES THE EVENT. **BRIEF 444: AND
        #: THE EVENT IS A LABEL NEW TO THE ROOM**, i.e. one the `entities`
        #: table never held before this sighting. 438 found all 9 live glance
        #: rows calling the room's fixtures new (headphones: 10,685 rows).
        question = (f"I haven't seen a {what} in this room before."
                    if why == "object"
                    else f"What is going on with {what}?")
        #: A STABLE `arm_id`, not a timestamped one. `loom.py:201` builds
        #: `f"{prefix}{int(now*1000):x}"` because each realization is a new
        #: thought; a VIEW is a thing in the room that comes back, so the id is
        #: the thing -- one key per subject, `times` climbing on each return,
        #: and a restart cannot duplicate it. That is also the only dedupe that
        #: survives this process, which the in-memory `_view_noted` does not.
        arm_id = f"view.{why}.{re.sub(r'[^a-z0-9]+', '-', what.lower()).strip('-')}"
        if why == "object":
            #: BRIEF 444 (2): A KNOWN LABEL RETURNING after 277's gap re-arms
            #: its OPEN row, keeping that row's words, and otherwise writes
            #: nothing. An unreadable table (None) is not "new".
            #: BRIEF 448: "held" now means seen within `VIEW_FORGOTTEN_S`
            #: (30 days), so a long absence makes the label new again, and the
            #: question names the gap ("... in here since <month> <day>.").
            #: The 3 h window stays the re-arm rule for an OPEN row only.
            #: BRIEF 702c: under any name the thing was held by (`names`).
            held = residents.label_held_before(self._store, what, wall, names=names)
            if held is not False:
                row = residents.open_row(
                    self._store, f"{residents.CURIOSITY_PREFIX}{arm_id}")
                if row is None:
                    return
                #: BRIEF 668: the label a close look did not find this row's
                #: thing by does not re-arm it (`sighting.distrusts`).
                from mind import sighting

                if sighting.distrusts(row, f"label:{what.lower()}"):
                    return
                question = str(row.get("question") or question)
            else:
                question = residents.new_label_question(
                    what, residents.label_last_seen(self._store, what, wall,
                                                    names=names))
        try:
            #: **BRIEF 295 STEP 1: THE GLANCE SAYS SO ON ITS OWN ROW.** The
            #: kind comes from `residents.VIEW_KINDS`, which owns the map
            #: from this file's `why` (`interesting_view` returns exactly
            #: `"object"` and `"activity"`) to the vocabulary the budget and
            #: the console read. A `why` the map does not hold falls through
            #: as `view.<why>`, which `curiosity_kind` reports UNREADABLE and
            #: the `view.` prefix fallback then classes as an arm anyway --
            #: three states, and the reading never worse than before 295.
            kind = residents.VIEW_KINDS.get(why, f"view.{why}")
            residents.arm_curiosity(
                self._store, now=wall, faculty=WRITER, kind=kind,
                arm_id=arm_id,
                question=question, watch_terms=[what],
                #: DERIVED FROM THE CADENCE IT SITS IN: the slowest the head ever
                #: holds one goal is the `r = 0` band's top, so a view cannot
                #: re-arm faster than the longest it could have been looked at.
                #: One number, one source -- `EXPLORE_SPAN` again.
                refractory_s=EXPLORE_PERIOD_S[1] * EXPLORE_SPAN,
                about=what,
                #: BRIEF 277 STEP 2: A GLANCE IS NOT A THOUGHT, and a reader
                #: must be able to tell them apart. `arm_curiosity` defaults
                #: `origin` to the FACULTY, which for every arm from this
                #: file is `brain.social.moment` -- true, and useless to the
                #: reading faculty, which wants to know how the question was
                #: born rather than which module typed it.
                origin=VIEW_ORIGIN,
                #: BRIEF 449 (6): ephemeral, so two opportunities promote it.
                ephemeral=why == "object")
        except Exception:
            #: A curiosity that cannot be written must not cost the tick: this
            #: runs inside `Store.set`'s hook chain, where an exception delays
            #: every other brain task. COUNTED rather than logged below ERROR, so
            #: `curiosities_noted` flat beside `views_held` climbing is the
            #: readable form of this failing -- the rule this layer keeps earning.
            return
        self.curiosities_noted += 1

    def _discharge_on_explore(self, policy: Policy | None) -> None:
        """F1, on the EDGE into explore: looking around discharges a little.

        Task 142 item 3: "looking at something new discharges a little
        restlessness (the design's F1 discharge, brought forward for this one
        act)".

        **IT IS ONE DISCHARGE PER EXPLORE EPISODE, NOT PER GOAL, AND THAT IS A
        LIMIT OF WHAT IS PUBLISHED RATHER THAN A CHOICE.** The relay owns the
        goal timer and its `snapshot()` carries no goal count, so from here the
        only observable event is the policy BECOMING `explore` -- the act of
        starting to look around. A per-goal discharge needs the relay to publish
        a goal counter, which is `gaze_relay.py` and gx10-1's; it is named in the
        results as owed rather than reached into.

        The discharge moves the route's PRESSURE, which is a different quantity
        from the level `explore_period_s` reads, so it does not shorten the next
        interval. Both are the brief's and they do not form a loop.
        """
        kind = None if policy is None else getattr(policy, "kind", None)
        was, self._policy_was = getattr(self, "_policy_was", None), kind
        if kind != "explore" or was == "explore":
            return
        try:
            from mind.route import discharge
            discharge(self._store, drive="restless", now=self._wall())
        except Exception:
            return
        self.discharges += 1

    # ---- the tick ----------------------------------------------------

    def tick(self, *, present: list[str], interruptible: Any = rows.UNKNOWN,
             robot_speaking: bool = False) -> dict[str, Any] | None:
        """Decay, decide, render, and write ON CHANGE. Returns the row or None.

        The order is the design's: the rest factor first (it can silence
        everything), then the openness table, then the policy, then the rows --
        so a policy is never pushed for an openness the row does not carry.
        """
        now = self._clock()
        factor = self.rest_factor()
        #: TASK 242: BEFORE the decision, so `/health`'s focus map and this
        #: tick's `best_who` are the same set of keys. It cannot change the
        #: decision -- every key it drops is absent from `present` and below
        #: every edge -- which is what makes the order free to choose, so it
        #: is chosen for the reader.
        self.prune_focus(present, now)
        who, best = self.best_focus(present, now)
        #: STASHED HERE AND NOT AT THE PUSH. `_policy_who` is set inside the
        #: `set_policy` branch, which only ticks that reach a push ever enter --
        #: and the ticks 59 is about are exactly the ones that DO NOT, falling
        #: through both Follow arms to Explore. A reading taken only on the
        #: ticks that succeeded cannot show the ticks that did not.
        self._best_who, self._best_f = who, best
        #: TASK 242: THE SIZE, never the keys. The gaze rows carry it so a
        #: `best_who` of `id:Ryan` can be read against how many handles were
        #: in the roster at that instant -- the 124-key reading needs a
        #: denominator, and the keys themselves are the roster's to publish.
        self._present_n = len(present)
        resting = factor <= 0.0
        withdrawn_who = next((p for p in present if self.withdrawn_from(p)), None)
        openness = openness_for(
            resting=resting, withdrawn=withdrawn_who is not None,
            best_f=best, interruptible=interruptible, present=bool(present))
        #: TASK 142 PART 3. The restless LEVEL and the view, read before the
        #: render because the policy is what carries them. `drives.tick` writes
        #: nothing (rule 97, its own docstring), so the level comes off
        #: `state.mind.drives` where `residents.drives_tick` puts it -- this file
        #: never touches `mind/drives.py`.
        restless = self._restless_level()
        self._restless_read = restless
        edge, why, subject = self._interesting_view()
        if edge and why is not None:
            #: THE BOUND, DERIVED: the longest the relay could hold one goal
            #: under the dwelled band. So the window and the period it widens
            #: cannot disagree, and the dwell can never outlast the cadence it
            #: was drawn from.
            self._dwell_until = now + explore_period_s(
                restless=restless, rest_factor=factor, dwell=True)[1]
            self._dwell_why, self._dwell_subject = why, subject
            self._note_view(why=why, subject=subject)
        dwelling = self._dwell_until is not None and now < self._dwell_until
        if not dwelling and self._dwell_until is not None:
            #: The window closed: forget the subject so the NEXT change is
            #: notable again. Without this the robot notes one curiosity ever,
            #: which is the opposite failure to one per tick.
            self._dwell_until = None
            self._dwell_why = self._dwell_subject = None
            self._view_noted = None
        if dwelling:
            self.views_held += 1
        #: **318: THE ROBOT'S OWN BUSINESS, WHICH THE TABLE HAS ALWAYS HAD A
        #: ROW FOR.** `absorbed` only ever outranks `available` here --
        #: `resting`, `withdrawn` and `engaged` are all above it in
        #: `openness_for`'s order and none of them is touched -- so a person
        #: the robot is attending to still takes the head, and the activity's
        #: signature reaches the relay only when nobody has it. See
        #: `_own_activity` for why the render and not a second push.
        own = self._own_activity()
        if own is not None and openness == rows.OPENNESS_AVAILABLE:
            openness = rows.OPENNESS_ABSORBED
        policy = render(openness=openness, who=withdrawn_who or who,
                        best_f=best, robot_speaking=robot_speaking,
                        rest_factor=factor, restless=restless, dwell=dwelling)
        if own is not None and openness == rows.OPENNESS_ABSORBED and policy is not None:
            policy = own[1]
        self._discharge_on_explore(policy)
        previous_openness = self.openness
        if openness != previous_openness:
            self.openness = openness
            self._openness_at = now
            self._append(openness_row(
                ts=_iso(self._wall()), openness=openness,
                previous=previous_openness,
                #: TASK 242: THE LAST TWO ARMS WERE BOTH `focus`. An empty
                #: room and a man in the room the robot is not attending to
                #: are the two readings somebody asking why it was not engaged
                #: actually needs told apart, and they were one word on every
                #: non-rest row. `present` is the same `bool(present)` the
                #: openness table was just decided on, so the row says which
                #: of the two it was from the decider's own input.
                why=(rows.OPENNESS_WHY_REST if resting else
                     rows.OPENNESS_WHY_WITHDRAWN if withdrawn_who else
                     rows.OPENNESS_WHY_FOCUS
                     if openness == rows.OPENNESS_ENGAGED else
                     rows.OPENNESS_WHY_ACTIVITY
                     if openness == rows.OPENNESS_ABSORBED else
                     rows.OPENNESS_WHY_BELOW_EDGE if present else
                     rows.OPENNESS_WHY_NOBODY_PRESENT),
                policy=None if policy is None else policy.kind,
                interruptible=interruptible))
            self.openness_rows += 1
        #: A BAND EDGE, not a tick: `social.focus` exists to say when a person
        #: moved between the design's three rows, and a row per tick would make
        #: the ledger a sampler of a continuous variable.
        for person in present:
            now_band = band(self.focus_of(person, now))
            was = self._bands.get(person)
            if was != now_band:
                self._bands[person] = now_band
                if was is not None:
                    entry = self._focus.get(person)
                    self._append(focus_row(
                        ts=_iso(self._wall()), who=person,
                        f=self.focus_of(person, now), from_band=was,
                        raised_by=None if entry is None else entry[1]))
                    self.focus_rows += 1
        if policy is not None and self._relay is not None:
            try:
                if self._relay.set_policy(policy, now=now):
                    self.policy_sets += 1
                    self._policy_kind = policy.kind
                    #: TASK 152: THE KEY THE DECIDER CHOSE, kept rather than thrown
                    #: away. This line used to keep only `.kind`, so `/health` read
                    #: `policy: 'follow'` for BOTH `Follow(None)` -- passing every
                    #: frame and testing nothing -- and the keyed
                    #: `Follow('id:Ryan')` the frame_who fix exists to make work.
                    #: Two states, one reading, and the relay could not supply the
                    #: difference either: `Follow` carries both fields
                    #: (`gaze_policy.py:252-253`), so the key was in hand at the
                    #: push and discarded here. The decider publishes what it
                    #: decided; the relay merely received it.
                    self._policy_who = policy_who(policy)
            except Exception:  # noqa: BLE001 - the head never costs a tick
                log.warning("moment: set_policy failed", exc_info=True)
        row = self._row(now)
        if self._last_row is not None and _same_moment(self._last_row, row):
            return None
        self._last_row = row
        try:
            self._store.set("state", rows.MOMENT_STATE, {"json": row}, writer=WRITER)
            self.writes += 1
        except Exception:  # noqa: BLE001
            log.warning("moment: state write failed", exc_info=True)
            return None
        return row

    # ---- the row and its persistence ---------------------------------

    def _row(self, now: float) -> dict[str, Any]:
        focus = [
            focus_entry(who=who, f=self.focus_of(who, now), raised_by=reason,
                        since_s=now - at)
            for who, (_f, reason, at) in sorted(self._focus.items())
        ]
        return moment_row(
            ts=_iso(self._wall()), openness=self.openness,
            openness_since_s=now - self._openness_at, focus=focus,
            policy=self._policy_kind,
            withdrawn={who: round(until - now, 3)
                       for who, until in sorted(self._withdrawn.items())},
            episodes=dict(sorted(self._episodes.items())),
            cooldowns={who: round(until - now, 3)
                       for who, until in sorted(self._cooldowns.items())},
            boredom_s=None if self._boredom_at is None else now - self._boredom_at,
            held=list(self._held),
            #: DECAYED TO `now` FIRST, so the row's numbers are as of its own `ts`
            #: and a reader that ages them by the stamp is right (135's three
            #: restart faults were all a level aged against another row's clock).
            pressure=self._pressure_now(now))

    def _append(self, row: dict[str, Any]) -> None:
        try:
            self._store.append("ledger", {"source": rows.SOURCE, "json": row},
                               writer=WRITER)
        except Exception:  # noqa: BLE001 - a row never costs a decision
            log.warning("moment: ledger append failed", exc_info=True)

    def _load(self) -> bool:
        """Take up the moment the previous process left. Never raises.

        A RESTART MID-WITHDRAWAL MUST STAY WITHDRAWN, which is the plan's own
        test and the reason this exists: the withdrawal is a cooldown measured in
        wall seconds and a fresh process would otherwise greet someone it had
        just turned away from. The remaining seconds come back, not the absolute
        instant -- a monotonic deadline from a dead process means nothing here,
        exactly as the scene's attentive episode found (131 B1.1).
        """
        try:
            stored = self._store.get("state", rows.MOMENT_STATE)
        except Exception:  # noqa: BLE001
            log.warning("moment: reload read failed", exc_info=True)
            return False
        payload = (stored or {}).get("json")
        if not isinstance(payload, dict):
            return False
        #: TASK 139.2: AN OLDER ROW IS TAKEN UP, A NEWER ONE IS NOT. Before this the
        #: test was `set(payload) != MOMENT_KEYS`, so adding `pressure` would have
        #: made the first boot after the landing throw away the row the previous
        #: process wrote -- openness, the held queue and the episodes with it -- for
        #: one new field. A row MISSING only optional keys loads and they read empty;
        #: a row with keys this build does not know is still refused, because taking
        #: up the parts it recognises would be guessing at the rest.
        missing = rows.MOMENT_KEYS - set(payload)
        if set(payload) - rows.MOMENT_KEYS or missing - rows.MOMENT_OPTIONAL_KEYS:
            return False
        now = self._clock()
        #: THE GAP BETWEEN THE ROW AND NOW comes from the row's own WALL stamp,
        #: because `_clock` is monotonic and a monotonic reading from a dead
        #: process means nothing here (131 B1.1's lesson, in C1's fields). Every
        #: quantity below is as-of that stamp, so every one is aged by this.
        stale = max(0.0, self._wall() - _epoch(payload.get("ts")))
        openness = payload.get("openness")
        if openness in rows.OPENNESS_STATES:
            self.openness = openness
        for entry in payload.get("focus") or []:
            if not isinstance(entry, dict):
                continue
            who = str(entry.get("who") or "")
            f = entry.get("f")
            if not who or not isinstance(f, (int, float)):
                continue
            #: `f` ON THE ROW IS ALREADY DECAYED -- it is the level as of `ts`, not
            #: the value the raise set. My first version read it as the raise
            #: value and decayed it again from `since_s`, which halved it twice:
            #: 0.5 came back as 0.25 after one half-life. So the level is aged by
            #: the WALL gap only, and anchored at now.
            self._focus[who] = (decay(float(f), stale),
                                str(entry.get("raised_by") or ""), now)
            self._bands[who] = band(self.focus_of(who, now))
        for who, left in (payload.get("withdrawn") or {}).items():
            #: A cooldown's REMAINING seconds, less the time the box was away: a
            #: restart must not extend a withdrawal, which is what anchoring the
            #: remainder at `now` without the gap would do.
            if isinstance(left, (int, float)) and float(left) - stale > 0:
                self._withdrawn[str(who)] = now + float(left) - stale
        for who, left in (payload.get("cooldowns") or {}).items():
            if isinstance(left, (int, float)) and float(left) - stale > 0:
                self._cooldowns[str(who)] = now + float(left) - stale
        episodes = payload.get("episodes")
        if isinstance(episodes, dict):
            self._episodes = dict(episodes)
        held = payload.get("held")
        if isinstance(held, list):
            self._held = list(held)
        #: AGED BY THE WALL GAP, like `f` above and for the same reason: the row's
        #: numbers are as of its `ts`, and a process that re-decayed them from their
        #: own stamps would halve them twice.
        stored_pressure = payload.get("pressure")
        if isinstance(stored_pressure, dict):
            from mind.candidates import decay_pressure, prune_pressure
            raw = {str(k): float(v) for k, v in stored_pressure.items()
                   if isinstance(v, (int, float))}
            #: ROUTE'S OWN DECAY, with `last_tick_at` set a wall gap behind `now`, so
            #: the half-life and the 0.05 floor are the ones the live loop uses rather
            #: than a second spelling here.
            self._pressure = dict(decay_pressure(raw, now, now - stale))
            self._pressure_at = dict.fromkeys(self._pressure, now)
            #: THE CEILING APPLIES TO A LOADED ROW TOO, and every stamp here is `now`, so
            #: nothing can be stale: a row carrying more keys than the ceiling is a row an
            #: older build with a different bound wrote, and it is pruned with a row of its
            #: own rather than taken up whole.
            prune_pressure(self._pressure, self._pressure_at, now=now)
            self._pressure_at = dict.fromkeys(self._pressure, now)
        self._policy_kind = payload.get("policy")
        #: NOT restored from the row: the moment row carries the policy KIND
        #: and never the key (`moment_row`'s own "no names beyond the roster
        #: keys" rule), and inventing one here would publish a key nothing
        #: pushed. A reload reports no key until the next tick pushes one.
        self._policy_who = None
        #: Same rule, same reason: the moment row carries no focus level, so a
        #: reload that published one would publish a level no tick computed.
        self._best_who, self._best_f = None, 0.0
        #: Same rule: a reload publishes no roster size, because the row
        #: carries none and inventing one would be a count no tick took.
        self._present_n = 0
        self._last_row = payload
        return True

    def best_f_reading(self) -> float | None:
        """`best_f` WHEN IT IS A READING ABOUT A PERSON, and None when it is not.

        **260: ABSENT IS NOT ZERO, AND `_best_f` CANNOT TELL THEM APART.** It
        is a bare `float` seeded 0.0, and three different things leave it
        there: the ticks before the first one, a `load` (which resets it
        because the moment row carries no focus level), and `best_focus`
        returning its documented `(None, 0.0)` -- a roster in which NO key
        held a level at all, which is what a re-keyed track looks like from
        here the instant the old key is pruned and the new one has nothing
        stored yet (results 259 Section 3.2: nine leaves and twelve re-key
        enters for one track in fifteen minutes).

        `addressing.step_tick`'s decay arm already draws the distinction --
        "`best_f is None` closes nothing: an absent reading is not a low
        one" -- and its one producer was handing it a 0.0 for all three,
        so the contract was written and violated at the same time. A 0.0
        that no key stands behind is not a measurement of anybody's gaze,
        and closing a live conversation on it is the fault RYAN-DECISIONS
        103 is about reached by the other arm.

        **THE DISCRIMINATOR IS `_best_who`, NOT THE NUMBER.** `best_focus`
        takes a key only on `f > 0.0`, so a named `_best_who` is exactly the
        case where some present key holds a level, and `_best_who is None`
        is exactly the case where none does. A named method and not a
        `getattr` default, for the reason `gaze_decision` below is one.
        """
        if self._best_who is None:
            return None
        return self._best_f

    def gaze_decision(self) -> dict[str, Any]:
        """The decider's own inputs, for the row a gaze change writes. Task 242.

        One method rather than three `getattr`s at the writer, because the
        writer is `brain/app.py` and reaches this object LATE-BOUND (the
        `_aside_band` arrangement: the social block is built far below the
        relay). A `getattr` with a safe default over a duck-typed object is
        what read `rest_factor` 1.0 for ever on 2026-10-14 -- it can never
        report ABSENT -- so this is a named method and a writer that cannot
        find it writes no fields rather than four zeros.

        `best_band` is derived here and not stored, so it can never disagree
        with `best_f` on the same row.
        """
        return {
            rows.GAZE_POLICY_BEST_WHO: self._best_who,
            rows.GAZE_POLICY_BEST_F: round(self._best_f, 4),
            rows.GAZE_POLICY_BEST_BAND: band(self._best_f),
            rows.GAZE_POLICY_PRESENT_N: int(self._present_n),
        }

    def describe(self) -> dict[str, Any]:
        return {"openness": self.openness, "writes": self.writes,
                "openness_rows": self.openness_rows,
                #: TASK 242, beside `focus` below: the map's SIZE is readable
                #: from `focus` and this says whether the prune is running, so
                #: a large map and a dead prune cannot read like a busy room.
                "focus_pruned": self.focus_pruned,
                "focus_rows": self.focus_rows, "policy_sets": self.policy_sets,
                "policy": self._policy_kind,
                #: TASK 152. `policy` is the KIND and cannot distinguish
                #: `Follow(None)` from `Follow(id:Ryan)`; this is the key.
                #: Together they are the reading 152 item 3's exit clause
                #: needs: a NAMED follow with `passed` climbing and
                #: `policy_dropped` 0. `policy_who` null under a keyed kind
                #: is the boot policy passing everything, which is armed and
                #: testing nothing.
                "policy_who": self._policy_who, "loaded": self.loaded,
                #: Published together because neither is a reading alone: a
                #: `best_f` of 0.9985 beside `policy explore` is the 59 shape,
                #: and `best_who` None beside a non-empty `focus` map below is
                #: what says the ROSTER was empty rather than the levels.
                #:
                #: **ONLY INTERPRETABLE BESIDE THE SCENE'S AGE.** `Scene.tick`
                #: writes on change only and `compute()` returns None when there
                #: is no `room_now` to read, so the roster `tick` reads can be
                #: STALE rather than wrong -- and these two keys cannot tell a
                #: genuine dropout from a frozen scene. gx10-1's sampler carries
                #: `scene_age_s` and `scene_write_age_s` as two separate clocks
                #: for that (never one falling back to the other: a real age of
                #: 0.0 is falsy and an `or` would read the wrong clock).
                "best_who": self._best_who, "best_f": round(self._best_f, 4),
                "focus": {who: round(self.focus_of(who), 4) for who in self._focus},
                "withdrawn": sorted(self._withdrawn),
                "rest_factor": round(self.rest_factor(), 4),
                #: BRIEF 367 (3b): the want-less acts noted, and what the next
                #: want-less act toward the ROOM would pay (every counter).
                "empty_bids_noted": self.empty_bids_noted,
                "empty_bid_room_term": round(self.empty_bid_term("room"), 4),
                #: BRIEF 374: the run -- its step, the spacing it asks for, the
                #: hold still owed, and what last reset it.
                "empty_bid_run": self.empty_bid_run(),
                #: BRIEF 387: whether this process took a run up from state,
                #: and how many times it has written the run's row.
                "empty_bid_run_loaded": self.empty_run_loaded,
                "empty_bid_run_writes": self.empty_run_writes,
                #: BRIEF 389: how many of the 367 term's recent acts this
                #: process took up from the same row at boot.
                "empty_bids_loaded": self.empty_bids_loaded,
                #: TASK 142 PART 3, AND ON `/health` THE SAME COMMIT THAT WRITES
                #: THEM. The part before this one was the arming reads with no
                #: surface: `describe()` existed, nothing rendered it, and two
                #: results files told the next session to read four numbers that
                #: could not be read. These three are published through
                #: `/health.social.moment` from the start, so "is the restless
                #: cadence doing anything" is answerable without a store query.
                #:
                #: The PAIR is the reading, as always here. `views_held` climbing
                #: with `curiosities_noted` flat is `arm_curiosity` failing inside
                #: the hook's `except` -- the one failure mode of `_note_view`
                #: that writes no line at any level. `views_held` 0 with a person
                #: in a changing room is the detector broken rather than a dull
                #: room, which is `looks_raised`'s lesson from Part 2. And
                #: `restless` beside `period_s` is what says the cadence followed
                #: the drive rather than sitting at the mid default: the default
                #: IS the old constant, so those two agreeing at 0.5 and (16, 40)
                #: is indistinguishable from a drives row that was never read.
                "views_held": self.views_held,
                "curiosities_noted": self.curiosities_noted,
                "discharges": self.discharges,
                #: BRIEF 521: the last tick's reading, not a store read once a
                #: tick has run: `describe` is `/health`'s, on the loop outside
                #: the read-ahead.
                "restless": round(self._restless_published(), 4),
                #: `period_s` IS THE DRIVE'S ASK, NOT WHAT IS IN FORCE, and the
                #: two differ exactly while a view holds the head. Both are
                #: published because a reader cannot derive either from the other:
                #: `dwelling` false with `views_held` climbing is a window that
                #: closes faster than the ticks, and `period_s` alone would read
                #: as the cadence when the pushed policy was a wider band. My own
                #: test asserted the wrong one of these as a precondition, which
                #: is the argument for publishing both rather than picking.
                "period_s": [round(x, 2) for x in explore_period_s(
                    restless=self._restless_published(),
                    rest_factor=self.rest_factor())],
                "dwelling": self._dwell_until is not None,
                "dwell_subject": self._dwell_subject}


def _same_moment(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Two moment rows equal apart from the clocks that always move.

    `ts`, `openness_since_s`, `boredom_s` and each person's `since_s` advance
    every tick by construction, and `f` DECAYS CONTINUOUSLY -- so the comparison
    is on the BAND and not on `f`. My first version rounded `f` to two decimals
    and wrote a row every second: a 20 s half-life moves the second decimal in
    under a second at the top of the range, which made a `state` row into the
    sampler it exists not to be.
    """
    def shape(row: dict[str, Any]) -> Any:
        #: TASK 139.2: PRESSURE IS COMPARED AT WHOLE COST UNITS, the `band(f)` rule in
        #: another costume. It decays and accrues continuously, so comparing the raw
        #: number would write a `state` row every tick and make it the sampler it
        #: exists not to be; comparing nothing would mean a want's pressure is only
        #: ever persisted when something else happens to change. At 0.02 a second a
        #: unit is ~50 s of asking, which is the granularity a restart needs.
        #: The BAND is the discrete thing a consumer acts on; `f` and `since_s`
        #: ride the row as the level AS OF its `ts`, and a reader that wants the
        #: level now re-derives it from those three. The edge crossings have their
        #: own ledger row, which is where a continuous variable's history belongs.
        focus = [
            {"who": p.get("who"), "band": p.get("band"),
             "raised_by": p.get("raised_by")}
            for p in row.get("focus") or []
        ]
        return (row.get("openness"), row.get("policy"), focus,
                sorted(row.get("withdrawn") or {}),
                sorted(row.get("cooldowns") or {}),
                row.get("episodes"), row.get("held"),
                {k: round(float(v)) for k, v in (row.get("pressure") or {}).items()})
    return shape(a) == shape(b)


#: TASK 142 PART 0: how many `person.key_migrated` rows one tick applies. It is
#: a bound and not a budget: perception wrote FOURTEEN in one evening, so the
#: batch has to clear a burst in one tick, and a cursor that falls behind would
#: strand exactly the levels this drain exists to move.
MIGRATION_BATCH = 64

#: BRIEF 503: WHERE A STORE WITH NO KEPT CURSOR STARTS ITS DRAIN. From this
#: instant on gx10-1 (the first "the key migrations could not be read",
#: 2026-11-15 23:34:54Z, on the first `person.key_migrated` row after that
#: boot) no migration applied until this build: `read_ahead` could not copy
#: the `sqlite3.Row` answer. So the first boot with no
#: `MIGRATION_CURSOR_STATE` row starts after the newest migration row BEFORE
#: this instant and applies the ones the defect stranded; a store holding no
#: row before it (a fresh one) adopts its newest row, as the drain always meant
#: to. Read only while no cursor is kept: once the drain has run, the kept
#: cursor is where every later boot resumes.
MIGRATIONS_STRANDED_SINCE = "2026-11-15T23:34:54.000Z"


# ------------------------------------------------------- the drive loop


#: The hook's name in the store's registry, and the tables it watches. The
#: moment is driven by the SCENE's writes, not by `room_now` directly: B1 already
#: coalesces perception's every-tick writes into a scene that changes far less
#: often, and a second drainer on the same table would do that work twice and
#: could see a different roster than the scene published.
HOOK_NAME = "social.moment"
HOOK_TABLES: tuple[str, ...] = ("state",)


def _settled_log(task: Any) -> None:
    """BRIEF 693 (b): a perform that failed after its line was voiced is
    logged as the loop logged it before (`MomentTask.run`)."""
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        log.warning("moment: performing a decision failed", exc_info=exc)


class MomentTask:
    """Ticks the `Moment` when the scene changes, and answers its openings.

    THE SHAPE IS B1's FEED AND FOR ITS REASONS (`social/scene.py`): the hook
    compares one key, schedules, and returns -- `_fire_view_hooks` runs inside
    `Store.set` before it returns, so work there delays every other brain task;
    the queue is unbounded, because a bounded one would turn a slow consumer into
    a dropped notification inside a write whose exceptions are swallowed; and the
    enqueue goes through `call_soon_threadsafe` because `tools/memory.py:407`
    writes `state` from a worker thread.

    IT READS THE SCENE AND NOTHING ELSE. Present people, the activity reading and
    whether the robot is speaking all come off the scene row B1 publishes, so the
    moment and the scene cannot disagree about the room -- and the openings it
    answers are the rows B1 wrote, which is deviation 3: the hold is upstream.
    """

    def __init__(
        self, store: Any, moment: Moment, *, answerer: Any = None,
        gate: Any = None,
        clock: Callable[[], float] = time.monotonic,
        circadian: Callable[[], bool] | None = None,
    ) -> None:
        self._store = store
        hold_tick_reads(store)
        self._moment = moment
        self._answerer = answerer
        #: TASK 139: D2's gate, passed in rather than built here so one process has
        #: ONE gate -- its `_acted`, its welcome draws and its epsilon budget are
        #: per-instance state, and
        #: a second gate would hand out a second draw per episode and a second
        #: exploration per person per day.
        self._gate = gate
        #: BRIEF 690 (4): this task performs the gate's spoken decisions and
        #: tells it when each is done (`_words_settled`), so the gate keeps
        #: their wants in flight until then. A gate no task performs for (a
        #: test asking `decide` alone) keeps nothing in flight.
        if gate is not None:
            try:
                gate.track_words = True
            except AttributeError:
                pass
        #: What the performer needs, injected rather than imported: the engine for a
        #: words call, the yield valve, a TTS probe, and the speech knob as a CALLABLE
        #: so it is read at the moment of use. All None on a process that wired none of
        #: them, which is every box until the app passes them -- and `perform` then
        #: refuses rather than guessing.
        self._engine: Any = None
        self._hold: Any = None
        self._tts_ok: Any = None
        self._speech: Any = None
        #: TASK 158 D3: the worth decider, injected the same way and None on every
        #: process that did not wire it -- which is every box with
        #: `BRAIN_DECIDE_WORTH` off, since `perform` then asks nobody and the act
        #: path is bit-for-bit today's.
        self._decider: Any = None
        #: TASK 202: the inner life, injected the same way and None on every
        #: process that did not wire it -- which is every box with
        #: `BRAIN_MIND_INNER_LIFE` off, since `perform` then records
        #: `no_muller` rather than guessing at a faculty.
        self._muller: Any = None
        #: BRIEF 665: the warm of his prefix a bid waits for (`Brain.
        #: restore_prefix`), bound by `bind_restore`; None on a task built
        #: without a brain, and then a bid waits for nothing.
        self._restore: Any = None
        #: 228 STEP 1b: the addressing state machine's TICK and REMARK
        #: producers, injected by `Brain._bind_social_addressing` and None on
        #: a task built without a brain. Two callables and not a gate-stack
        #: reference, for `_bind_social_mull`'s stated reason -- the gate is
        #: built before this task and a captured object cannot be rebound --
        #: and because this module must owe `turn.gates` nothing.
        #:
        #: WITHOUT THEM `step_tick` AND `step_robot_spoke` HAVE NO PRODUCTION
        #: CALLER AT ALL, which is the hole gx10-1 measured: an OPEN state
        #: held through a 2 h 45 m 48 s hard mute, and 89 `person.leave` rows
        #: that closed nothing.
        self._note_addressing_tick: Any = None
        self._note_robot_spoke: Any = None
        #: TASK 212: `BRAIN_REST_CIRCADIAN`, as a CALLABLE for the same reason
        #: `self._speech` is one -- read at the moment of use, never captured
        #: at boot. It is consulted on ONE path only: `_mull_candidates`'
        #: cold-store fallback, where `state.mind.drives` has not been written
        #: yet and the ramp is asked directly. Everywhere else the level comes
        #: off that row, which `residents.drives_tick` already computed under
        #: the knob, so there is one reader of the knob per path and no second
        #: spelling. `None` reads OFF, which is the code default everywhere in
        #: 212 and the way back.
        self._circadian: Callable[[], bool] | None = circadian
        #: TASK 158 D2: the response decider, injected the same way and consulted
        #: only inside `Answerer.score`. Separate object from D3's because the two
        #: questions have their own knob, their own floor and their own counters,
        #: and one object answering both would make a fallback on one read as a
        #: fallback on the other.
        self._response_decider: Any = None
        self.performed = 0
        #: Per-origin counts, so a census can say which faculty the robot acted on
        #: rather than only that it acted.
        self.drained: dict[str, int] = {}
        self.decided = 0
        self.held = 0
        #: BRIEF 481: the term the mull's own occasion was last held by, so it
        #: writes a row on a change only.
        self._mull_last_term: Any = None
        #: BRIEF 382: ticks an immediate reaction waited for his turn's end.
        self.reactions_deferred = 0
        #: BRIEF 382: idents already judged spoken or dropped, this process.
        self._reactions_judged: set[str] = set()
        self.dropped: dict[str, int] = {}
        #: TASK 206: THE DECLINES, running and by reason, so `/health` answers
        #: "did sleep hold the mull" live rather than from an absence. Seeded
        #: with every reason at zero, because a reason that has never fired and
        #: a reason this build does not know about must not read alike.
        self.declined: dict[str, int] = {r: 0 for r in rows.DECLINE_REASONS}
        self.declined_episodes = 0
        #: The episode guard's own state. `_decline_prev` is the reason the
        #: PREVIOUS decline was written for, or None when the last thing that
        #: happened was a row; `_decline_run` accumulates the current run and is
        #: TAKEN (emptied) by the next row of any kind, never merely read.
        self._decline_prev: str | None = None
        self._decline_run: dict[str, int] = {}
        self._decline_first: str | None = None
        self._decline_last: str | None = None
        #: BRIEF 467 (3): THE DAY'S DECLINES BY REASON, kept in the store by
        #: robot-day (`DECLINES_STATE`) with the open run, so a restart neither
        #: zeroes the day nor drops a run no row has reported yet -- 462's 19:24
        #: restart lost 73 minutes of asleep declines and the next row's
        #: `declined_since_last` was null.
        self._declines_day: str | None = None
        self._declines_today: dict[str, int] = {}
        self._clock = clock
        self._load_declines()
        #: TASK 164: the last tick's "a conversation is in progress" reading, for
        #: `_perform` -- which runs AFTER `tick` returns (`_run` awaits each
        #: decision) and so cannot see the local. Stashed rather than put on the
        #: decision dict for two reasons: the act happens at `_perform`, so the
        #: honest question is whether a conversation is in progress AT THE ACT and
        #: not what was true when the gate decided; and a new key on a gate
        #: decision is a key on a declared row surface (`rows_act` already read
        #: one that never existed and put `""` on 2,274 rows). The precedent is
        #: `_best_who`/`_best_f` six hundred lines down, stashed for the same
        #: reason: a reading taken only where it is used cannot show the path that
        #: did not use it. FALSE until the first tick, which is the permissive
        #: default 156(b) argues for -- a process that has never read the scene
        #: animates in full.
        self._in_conversation = False
        #: TASK 316: WHO IS IN THE ROOM, STASHED FOR `_perform` for the same
        #: reason the line above is -- `_perform` runs out of `run`, one await
        #: after the tick that read the scene, so the roster it needs does not
        #: exist in its own scope. EMPTY until the first tick, and empty is the
        #: honest default here (unlike `in_conversation`'s): a ritual beat about
        #: a named person must not be claimed for a room this process has never
        #: looked at.
        self._present_keys: list[str] = []
        self._loop: Any = None
        self.queue: Any = None
        self.notified = 0
        self.skipped = 0
        self.ticks = 0
        self.answered = 0
        #: TASK 141 commit 2: outcome rows written, for the census that asks whether
        #: the posteriors are being fed at all.
        self.scored = 0
        self._seen_opening_id = 0
        #: BRIEF 455 (4): this tick's opening kinds, set in `tick` before the drain.
        self._tick_kinds: set[str] = set()
        #: BRIEF 452 (3): the inner life's scene arming last glanced at, by its
        #: ledger id. Adopted from the cursor at construction, so a restart does
        #: not glance a second time at an arming the last process already saw.
        self._seen_arming_id = self._live_scene_arming_id()
        #: BRIEF 452 RULING (8): the newest scrobble row taken up, by ledger id,
        #: adopted at construction for the arming's reason; and the last track
        #: answered, so one track logged twice is one start.
        self._seen_scrobble_id, self._last_track = self._newest_scrobble()
        #: TASK 142 PART 0: the `person.key_migrated` cursor, by ROW ID and for
        #: `_answer_new_openings`'s reason -- a timestamp cutoff on rows this
        #: module did not write is a race with the writer's clock. 0 means "not
        #: yet read"; the first read adopts the present rather than walking every
        #: perception row ever written (`presence.newest_id`'s reason).
        self._seen_migration_id = 0
        #: BRIEF 503: has the drain found where to start (`_migration_start`)?
        #: Until it has, `_seen_migration_id` means nothing.
        self._migration_started = False
        #: BRIEF 503: the cursor last kept in the store, so it is written only
        #: when it moves.
        self._kept_migration_id: int | None = None
        #: GX10-1, 2026-10-13: `migrated` IS THE MOVES, and `migration_rows` is
        #: its denominator. See `Moment.__init__`'s note for why it had to stop
        #: being the attempts. `migrations_empty` is carried beside them because
        #: it is the DISCRIMINATOR: `migration_rows` above zero with `migrated`
        #: zero is either a follower that is working on rows it has nothing to
        #: move (healthy) or a follower reading the direction backwards (the
        #: fault), and only the empty count tells a reader which, without
        #: another session. `migrations_stale` is the third and is NOT a
        #: fault: the retired key held a level and the survivor's own was
        #: fresher, so nothing needed to follow. It is published rather than
        #: left to subtraction because this repo's own headline test for the
        #: feature turns out to exercise exactly that case -- the roster
        #: re-keys, the tick raises the new key before the migration row is
        #: drained, and the move the test is named for never happens because it
        #: does not need to. A reader who had to derive that outcome would read
        #: `migrated` 0 on a working follower and go looking.
        self.migrated = 0
        self.migration_rows = 0
        self.migrations_empty = 0
        self.migrations_stale = 0
        self.focus_raised = 0
        #: TASK 142 PART 2: the two inputs RYAN-DECISIONS 43 named, each counted so a
        #: census can say which one is doing the work -- and so `looks_raised` 0 with
        #: people attentive reads as the look input being broken rather than as a
        #: quiet room, which is the fault 142 Part 0 was. Since 227 it counts the TICKS
        #: THAT PAID the ramp and not the episodes; `describe()` carries the warning.
        self.looks_raised = 0
        self.thoughts_raised = 0
        #: TASK 227 STEP 1: THE TURNS THAT WERE NOT HIS. A conversation state the
        #: robot produced by talking to itself -- a presence greeting, a social
        #: remark, an inner-life remark -- no longer sets `F` to 1.0, and this is
        #: the reading that says so on a live box. `focus_not_his` climbing while
        #: `focus_raised` does not is the fix working; both flat with him in frame
        #: and speaking is the raise having stopped altogether, which is the
        #: opposite fault and reads identically in `focus_raised` alone.
        #:
        #: **IT COUNTS TICKS AND NOT UTTERANCES**, because `_raise_focus` is
        #: sampled on the scene's cadence and not fired on an edge (see its
        #: docstring): one social remark the robot takes eight ticks to say is
        #: eight here, exactly as the raise it replaces would have been eight
        #: `focus_raised`. A publish read that wants the number of REMARKS reads
        #: the `social.submit` rows, not this.
        self.focus_not_his = 0
        #: TASK 146 ITEM 1: ticks the hold was ARMED on and ticks it was
        #: RELEASED on, counted apart because the pair is the only thing that
        #: distinguishes "no conversation happened" from "the hold never armed".
        #: `hold_ticks` 0 with `focus_raised` above zero is this item broken;
        #: `hold_ticks` above zero with the relay's `hold_offers` at 0 is an idle
        #: window and says nothing about whether the hold refuses anything
        #: (brief 146's "every acceptance window must CONTAIN the trigger").
        #:
        #: **NAMED `hold_*` AND NOT `held`, BECAUSE `self.held` IS ALREADY TAKEN**
        #: by task 139's gate counter ("candidates it is holding for a better
        #: moment"). The first version of this item called it `held`, which
        #: silently rebound 139's attribute AND put two `"held"` keys in one
        #: `describe()` dict literal where the second wins -- so `/health` would
        #: have reported this hold under 139's name with 139's reading gone and
        #: nothing failing. Caught by `make lint`'s F601, which is the only
        #: instrument in the stack that could see it: both counters are ints,
        #: both only climb, and a counter whose MEANING changes under the same
        #: name is the instrument arriving in disguise.
        self.hold_ticks = 0
        self.hold_releases = 0
        self.hold_episodes = 0
        #: **THE LOOK'S EPISODE, keyed by person: `(attentive_since, credited)`.**
        #: The scene publishes attention as a LEVEL (`attentive`) with a HELD DURATION
        #: beside it; the duration is monotone WITHIN an episode and resets at a new
        #: one, so a DROP in it (or its first appearance) is the episode edge -- the
        #: same shape as the opening cursor, without a second reader of the ledger.
        #:
        #: **TASK 227 PUT A SECOND NUMBER IN HERE AND IT IS WHAT BOUNDS THE RAMP.** The
        #: raise is no longer once per edge: `look_credit(held)` is a TOTAL for the
        #: episode and each tick pays `total - credited`, so a held look accelerates
        #: toward `FOCUS_LOOK_FULL` and stops there however long it is held and however
        #: fast this task ticks. Pre-227 this held the stamp alone and one flat
        #: `FOCUS_LOOK` was added per edge, which is the 0.89-s-flap-earns-0.2 defect
        #: RYAN-DECISIONS 93 names.
        self._attentive_seen: dict[str, tuple[float, float]] = {}
        #: The thought's once-per-(person, episode), keyed as the gate's `_acted` is and
        #: for the same reason: a want sits in the held queue and is re-offered every
        #: tick until it acts or expires, so one raise per offer would ramp too.
        self._thought_raised: dict[tuple[str, str], bool] = {}
        self._detached = False

    def bind_speech(self, *, engine: Any = None, hold: Any = None,
                    tts_ok: Any = None, speech: Any = None) -> None:
        """Give the task what performing a rung 4 or 5 needs. TASK 139.

        One call rather than four constructor arguments, because the app has the engine
        and the yield valve only AFTER the scheduler is built, and a constructor that
        demanded them would force the task to be built late -- when it must be built
        early, with the store, to reload the moment the previous process left.
        """
        self._engine = engine
        self._hold = hold
        self._tts_ok = tts_ok
        self._speech = speech

    def bind_mull(self, muller: Any) -> None:
        """Give the task what performing a rung 6 needs: the inner life. TASK 202.

        A SEAM WITH A TEST ON IT, for `bind_speech`'s own reason and 143 item
        1's: an unbound `muller` is indistinguishable from
        `BRAIN_MIND_INNER_LIFE` being off -- the robot decides to think and
        records `no_muller` for ever -- which is precisely the shape that cost
        799 remarks over eighteen hours with the voice box answering.

        **A CALLABLE IS ALLOWED AND IS WHAT THE APP PASSES.** The faculty does
        not exist when this task is built: `inner_life.register_jobs` sets
        `mind.inner_life` during the scheduler build, which happens after the
        social block. `perform` resolves the callable at the moment of use, so
        a knob flipped between boot and the first mull is read correctly rather
        than captured as `None`.
        """
        self._muller = muller

    def bind_restore(self, restore: Any) -> None:
        """BRIEF 665: what a bid awaits before it goes out -- the warm of his
        prefix, so his answer to it meets a resident prefix. An async callable
        taking no arguments."""
        self._restore = restore

    def bind_deciders(self, *, worth: Any = None, response: Any = None) -> None:
        """TASK 158: the two decision-engine consumers. A SEAM WITH A TEST ON IT.

        A method and not two constructor arguments for `bind_speech`'s reason and
        for task 143 item 1's: four keyword arguments buried in `_lifespan` were
        asserted by nobody, `tts_ok=None` went unnoticed, and the robot refused
        799 consecutive remarks `tts_down` over eighteen hours with the voice box
        answering. Both of these default to None and None is the robot's whole
        behaviour today, so a bind that silently did not happen would look
        exactly like the knobs being off -- which is the failure mode that story
        is about. `tests/rules/test_social_decide_bind.py` drives it.
        """
        self._decider = worth
        self._response_decider = response

    def bind_loop(self, loop: Any) -> None:
        import asyncio
        self._loop = loop
        if self.queue is None:
            self.queue = asyncio.Queue()

    def hook(self, table: str, key: str | None) -> None:
        """The view hook. Compare, schedule, return. Never raises."""
        if self._detached:
            return
        if key != rows.SCENE_STATE:
            self.skipped += 1
            return
        self.notified += 1
        loop, queue = self._loop, self.queue
        if loop is None or queue is None:
            return
        try:
            loop.call_soon_threadsafe(queue.put_nowait, (table, key))
        except RuntimeError:
            log.debug("moment: loop closed, notification dropped")

    def detach(self) -> None:
        """Make the registration inert: `Store` has no unregister (131 B1.1)."""
        self._detached = True

    def tick(self) -> dict[str, Any] | None:
        """One scene reading, one moment tick, and any openings answered."""
        #: BRIEF 690 (4): `run` performs every decision of a tick before the
        #: next, so a want still in flight at a tick's start is one no perform
        #: will settle (a decision never performed): it is released here.
        pending = getattr(getattr(self, "_gate", None), "_words_pending", None)
        if isinstance(pending, dict):
            pending.clear()
        scene = self._scene()
        present = [p.get("who") for p in (scene.get("people") or [])
                   if isinstance(p, dict) and p.get("who")]
        conversation = scene.get("conversation") or {}
        #: TASK 142 PART 0, AND THE ORDER IS THE WHOLE POINT. The migrations go
        #: first, so a level already held moves onto the surviving key before
        #: anything reads it; the raise goes second, so `best_focus` inside
        #: `Moment.tick` below sees it and the policy this tick renders is
        #: Follow. A raise after the tick would be a row that says `follow` one
        #: tick later than the turn it is about, which is the fault by a second.
        self._apply_migrations()
        self._raise_focus(conversation,
                          [w for w in present if isinstance(w, str)],
                          people=[p for p in (scene.get("people") or [])
                                  if isinstance(p, dict)])
        #: TASK 146 ITEM 1, AND THE ORDER IS THE WHOLE POINT, exactly as it is
        #: for the two lines above. The hold goes THIRD: after the migrations
        #: (so the level is on the surviving key) and after the raise (so `F` is
        #: already pinned at 1.0 and `best_focus` answers the person this turn is
        #: about), and BEFORE `Moment.tick` -- whose own `set_policy(Follow(who))`
        #: must find the hold already in force, because `follow` is what the
        #: hold KEEPS and a hold armed one line later would refuse nothing this
        #: tick and arrive a tick late for the turn it is about.
        self._hold_head(conversation, [w for w in present if isinstance(w, str)])
        row = self._moment.tick(
            present=[w for w in present if isinstance(w, str)],
            interruptible=scene.get(rows.SCENE_INTERRUPTIBLE, rows.UNKNOWN),
            robot_speaking=bool(conversation.get("speaking")))
        self.ticks += 1
        #: 228 STEP 1b: THE ADDRESSING TIMEOUTS, DRIVEN FROM HERE AND FROM
        #: NOWHERE ELSE. Immediately after `Moment.tick`, because `_best_f`
        #: is the figure that tick just computed and a second `best_focus`
        #: call would be a second reading of one question inside one tick.
        #: Before the answers and the initiations below, so an act decided
        #: this tick sees a state that has already closed if it was going to
        #: -- a remark made into a conversation the mute ended is the shape
        #: this wiring exists to stop.
        self._tick_addressing(present=[w for w in present if isinstance(w, str)],
                              scene=scene)
        speaking = bool(conversation.get("speaking"))
        #: TASK 156 (b): IS A CONVERSATION IN PROGRESS. Read from the scene's
        #: own `state` (`scene.conversation_block`), never re-derived from
        #: `speaking` and `runs_in_flight` here -- that would make this a second
        #: speller of the writer's verdict, which is the fault both boxes paid
        #: for on 2026-10-09. An UNREADABLE or absent state is NOT a
        #: conversation, so a missing reading leaves the animation unbounded:
        #: Ryan asked for the full ranges back, so the failure must fall on the
        #: side of animating, never on the side of flattening.
        #: TASK 167 moved this expression into `scene.in_conversation` so the
        #: emotion tap can ask the SAME question without a second spelling of
        #: the state set: it reaches the ONE `emotion_tap(` call in `app.py`
        #: as that call's `in_conversation=` argument, which
        #: `tests/rules/test_emotion_tap_facing.py` pins by AST -- grep the
        #: call, not a line number. Read from the row this tick already has
        #: rather than re-fetching it: the helper's own read is for callers
        #: with no scene in hand, and two reads of one row inside one tick
        #: could disagree.
        in_conversation = (
            str(conversation.get("state") or "") in rows.CONVERSATION_ACTIVE_STATES)
        #: TASK 164: STASHED FOR `_perform`, which is the only animating path on
        #: this robot. Until 164 this reading reached `Answerer.answer` alone --
        #: and `answer` gets no `episode_s`, so `rung_for` can never give it an
        #: emotion-bearing rung and in a conversation the hold above has already
        #: made the policy `follow`, where that arm declines outright. So the one
        #: wired consumer could never animate and `facing: false` was never sent
        #: by anything (results 152 section 1.2, measured through this tick).
        self._in_conversation = in_conversation
        #: TASK 316: the same tick's roster, stashed beside it and for the same
        #: reason. These are ROSTER KEYS, which is what the scene's `people`
        #: carry and what `_note_spoke` already reads off a decision's `who` (520).
        self._present_keys = [w for w in present if isinstance(w, str)]
        openings: list[tuple[int, dict[str, Any]]] = []
        answered: set[str] = set()
        if self._answerer is not None:
            openings, answered = self._answer_new_openings(
                speaking=speaking, in_conversation=in_conversation)
            #: BRIEF 452 (3): a scene arming below the speech band gets a glance.
            self._glance_at_scene_arming(speaking=speaking)
            #: BRIEF 452 (8): a track start while he is present, one emotion.
            self._emote_at_track_start(speaking=speaking,
                                       in_conversation=in_conversation)
        #: TASK 139: **ANSWERING FIRST, THEN INITIATING** (design 4: the robot is
        #: reciprocal from day one and its initiations are not trained by its
        #: answers). The openings come from the answer path's own read because that
        #: read advances the cursor; initiating never re-reads them.
        #: BRIEF 455 (4): the kinds this tick's openings carry, for the agenda's
        #: moment (`_opening_kind`) -- set before the drain `_initiate` runs.
        self._tick_kinds = {str(o.get("kind") or "") for _row_id, o in openings}
        decisions = self._initiate(
            scene=scene, present=[w for w in present if isinstance(w, str)],
            speaking=speaking, answered=answered, openings=openings,
            his_turn=his_speech_live(conversation))
        #: TASK 141 commit 2: **THE OUTCOMES ARE SCORED HERE, AND BEFORE THIS NOTHING
        #: CALLED `score` AT ALL.** `Bid.score` had no production caller anywhere in
        #: `brain/` -- the acts went onto `_pending` and the window closed on a list
        #: nobody read -- so `social.outcome` has never been written outside the tests
        #: and BOTH posteriors were fed by nothing however long the robot ran. Found
        #: while wiring the posterior that reads those rows, which is the only reason
        #: it was found at all: the same unwired-entry-point shape as the words job,
        #: the social stack and the availability penalty.
        #:
        #: AFTER the answers and the initiations, so an act performed this tick is
        #: never scored in the same tick it was made -- its window has not closed and
        #: `score` would read the level at the instant of the act, which is the EDGE
        #: this design deliberately does not score (plan C2's mutant).
        #:
        #: The roster's reading is a LEVEL taken NOW from the scene, per person, and a
        #: person the scene does not carry is absent from the dict rather than False:
        #: `verdict_for` reads a missing person as NEUTRAL, which moves no posterior,
        #: and reading "gone" as "did not like it" would teach the robot that
        #: answering drives people away.
        #: TASK 158 D2: the response decider rides into `score`, which is where the
        #: outcome's class is decided. None with the knob off, and then `score` is
        #: bit-for-bit today's.
        if self._answerer is not None:
            self.scored += len(self._answerer.score(
                decider=self._response_decider, attentive={
                    str(p.get("who")): bool(p.get("attentive"))
                    for p in (scene.get("people") or [])
                    if isinstance(p, dict) and isinstance(p.get("who"), str)}))
        #: **THE DECISIONS ARE RETURNED, NOT PERFORMED** (ruled 2026-10-03). `perform`
        #: is async and this is not: `run()` awaits each one. A copy of the row, so
        #: the extra key cannot reach the row that was stored -- readers assert the
        #: moment row's key set exactly, and `_load` refuses a row that carries more.
        if row is None:
            return {"decisions": decisions} if decisions else None
        return dict(row) | {"decisions": decisions}

    def _initiate(self, *, scene: dict[str, Any], present: list[str], speaking: bool,
                  answered: set[str],
                  openings: list[tuple[int, dict[str, Any]]],
                  his_turn: bool = False) -> list[dict[str, Any]]:
        """TASK 139: candidates in, gate decisions out. Performs nothing.

        **THE GATE IS ASKED ONLY AT AN OPENING, OR FOR AN OBLIGATION.** Never on a bare
        tick: the bid rate has to be the posterior's and not the tick's (HRI 2), and the
        episode the one-draw rule keys on is the opening's. An obligation bypasses the
        wait because D1 says it bypasses the queue -- holding a promise until the room
        happens to offer an opening is how it quietly becomes a lie.

        **THE EPISODE ID IS THE OPENING'S LEDGER ROW ID**, which is sound because the
        scene arms an attentive opening ONCE PER EPISODE: "the stamp moves forward so
        the next tick does not re-fire the same look. Without this a held look writes an
        opening every tick for as long as it is held" (`scene.py:730-733`). So one
        opening row is one episode, and `Gate._acted`'s `(who, rung, episode)` key does
        what the design asks of it.
        """
        if self._gate is None:
            return []
        #: Resting and speaking initiate nothing, checked here as well as in the gate
        #: and the act: the gate clamps the gain at any depth and `initiate` refuses
        #: again at the act's own door, and this is the cheapest of the three -- it
        #: stops the candidate drain, which is three store reads.
        #: TASK 171 STEP 2: `asleep()`, not `rest_factor() <= 0.0`. Same
        #: three doors, same predicate at each of them now.
        #: **TASK 206: THE DECLINE IS RECORDED, not merely taken.** Evaluated
        #: into a local so the reason is read once and keeps this expression's
        #: own short-circuit: `speaking` wins, and `asleep()` is not called when
        #: the robot is talking, exactly as before.
        #: BRIEF 459: `quiet()` -- the drain shuts from the first heavy blink.
        #: BRIEF 660 (planning's ruling): an afterthought CORRECTION waiting on
        #: the agenda is the one want decided while the robot speaks; the drain
        #: then offers it alone (`corrects_the_reply`) and the held queue stays
        #: where it is. Read only while speaking, and only the agenda.
        ahead = speaking and self._correction_waiting()
        asleep = (not speaking or ahead) and self._moment.quiet()
        if (speaking and not ahead) or asleep:
            #: BRIEF 453 x 459: full sleep is `asleep`; quiet short of it is
            #: `quiet`, under its own name.
            self._note_decline(
                rows.DECLINE_SPEAKING if speaking
                else (rows.DECLINE_ASLEEP if self._moment.asleep()
                      else rows.DECLINE_QUIET))
            return []
        #: SNAPSHOT BEFORE THE DRAIN, because the drain is ONCE PER TICK and every
        #: occasion in the tick shares its candidates -- so the row's `drained` is this
        #: TICK's counts, which is the honest scope. My first fix snapshotted inside the
        #: occasions loop, where the drain had already happened and every delta was 0: the
        #: window was right and the reading was empty, which is the same family as the
        #: cumulative total it replaced.
        drained_before = dict(self.drained)
        fresh = self._drain(scene)
        if ahead:
            fresh = [c for c in fresh if corrects_the_reply(c)]
        #: **BRIEF 382: NEVER OVER HIS SPEECH.** An immediate reaction is an
        #: obligation and would get its own occasion this tick; while his turn
        #: is live (`his_speech_live`) it is held out of the tick instead -- not
        #: queued, it is re-drained from the agenda next tick -- and the
        #: deferral is recorded, so a shelf that runs out under his speech is
        #: counted `dropped_speech` and not `dropped_shelf`.
        if his_turn:
            waiting = [c for c in fresh if _immediate_reaction(c)]
            if waiting:
                fresh = [c for c in fresh if not _immediate_reaction(c)]
                self._note_reactions_deferred(
                    [str((c.meta or {}).get("agenda_id") or "") for c in waiting])
        obligations = [c for c in fresh if getattr(c, "obligation", False)]
        #: TASK 142 PART 2, RYAN-DECISIONS 43's third input: "or it's own thoughts about
        #: a present person". A drained candidate IS one of the robot's own thoughts --
        #: an agenda item, a curiosity, a rhythm deviation -- and the ones that are about
        #: somebody in the room are the ones he means. Raised here, where the candidates
        #: are, rather than by a second drain in `tick`: the drain is once per tick by
        #: design and a second one would be a second comparator.
        #:
        #: **THE COST IS ONE TICK OF LAG**, named rather than hidden: `Moment.tick` has
        #: already rendered this tick's policy by the time the drain happens, so a
        #: thought's raise reaches the policy on the NEXT tick. Acceptable on the
        #: weakest of the three inputs and on the one that is about the robot rather
        #: than the room; moving the drain above the tick would disturb the
        #: migrations-then-raise-then-tick order Part 0 established for a reason.
        self._raise_for_thoughts(queued_and_fresh=fresh, present=present)
        mulls = [c for c in fresh if getattr(c, "source", "") == "mull"]
        own_mull = bool(mulls) and not obligations \
            and not any(_full_occasion(o) for _row_id, o in openings)
        if not openings and not obligations and not own_mull:
            return []

        decisions: list[dict[str, Any]] = []
        #: **THE HELD QUEUE IS FLUSHED FIRST, oldest first, every gate re-checked**
        #: (D1). Taken rather than read, so one opening cannot act on the same held
        #: candidate twice, and re-gated through `candidates.from_row` because a
        #: candidate that was worth doing then may not pass now.
        from mind.candidates import from_row, resolve_refs

        #: BRIEF 455 (3): a tick whose every occasion is wordless leaves the held
        #: queue where it is -- a held want flushed at an occasion that cannot
        #: offer it would be taken and never re-held. An obligation's own
        #: occasion is a full one.
        #: **BRIEF 632 (rider 2): A TURN OF TOPIC WAITS FOR THE LULL.** The pause
        #: after its reply (`pause_after_speech`, wordless by 455) is a FULL
        #: occasion while the level is raised and nothing of its own was said
        #: for that reply (660's afterthought); the lowered bar then decides,
        #: and what it says there is said as a change of subject.
        openings = self._lulls(openings)
        full = any(_full_occasion(o) for _row_id, o in openings)
        queued = ([c for c in (from_row(e) for e in self._moment.flush_held()) if c]
                  if (full or obligations) and not ahead else [])
        #: **THE AGENDA JOIN IS RESOLVED HERE, from the opaque ref the held row
        #: carries.** The row stores `agenda_ref` (a hash) and never the ident,
        #: because the ident carries the subject as readable text and the held row
        #: is persisted under the `social` source; the lookup is built from the
        #: AGENDA's own state, which already holds each ident durably, so the
        #: subject is restored in process memory from the store that legitimately
        #: has it. Before this, every held candidate came back with `meta={}` and
        #: `perform` passed `agenda_id=""` to `l4.words` for all of them -- the
        #: join was lost on exactly the wants that waited for an opening.
        #:
        #: AFTER the flush and before the gate, so a re-offered want is decided
        #: with its own id on it: 158's D3 state is the subject and the origin,
        #: and a consumed `drop` needs the id to mark the item for the day.
        queued = resolve_refs(queued, self._agenda_rows())
        occasions: list[tuple[str, dict[str, Any] | None]] = [
            (f"op{row_id}", opening) for row_id, opening in openings]
        if obligations and not full:
            #: An obligation with no opening gets its own occasion, keyed by the
            #: moment's clock so it is still ONE draw rather than one per tick.
            occasions = [*occasions, (f"ob{int(self._clock())}", None)]
        if own_mull:
            occasions = [*occasions, (f"{MULL_OCCASION_PREFIX}{int(self._clock())}", None)]

        for episode, opening in occasions:
            mull_own = episode.startswith(MULL_OCCASION_PREFIX) and opening is None
            who = (opening or {}).get("who")
            #: **THE SKIP IS SCOPED TO THE ANSWERED PERSON, NOT THE WHOLE OCCASION**
            #: (task 139.6, ruled 2026-10-03 after the arming's first hour). An initiation
            #: AT the person whose opening was just answered would be the robot talking over
            #: the exchange it joined -- that still goes. But `continue` discarded the
            #: occasion, and with it an obligation, a want aimed at somebody else in the
            #: room, and every untargeted candidate (rhythm's `target=None`), none of which
            #: can talk over anything. On gx10-1's box, where ANSWER answers every attentive
            #: opening whose policy is not already `follow`, that made the initiate path
            #: structurally starved: 4 openings, 4 answers, `Gate.decide` never called.
            answered_who = who if isinstance(who, str) and who in answered else None
            skipped = 0
            decided_here = 0
            refused_here: dict[str, int] = {}
            #: BRIEF 500: the refusals each pressure term held, by its name.
            held_here: dict[str, int] = {}
            #: BRIEF 453: every gate decision of this occasion, act or refusal.
            seen: list[dict[str, Any]] = []
            #: **THIS TICK'S OWN COUNTS** (fixed 2026-10-05). `self.drained` is a
            #: process-lifetime counter, and the first version of this row wrote it as
            #: though it were this occasion's -- so the first arming read 17 -> 1054 ->
            #: 1853 -> 2397 across 2.5 minutes and looked like a drain rate of a thousand a
            #: minute, when it was the running total and the real per-occasion numbers were
            #: five, four and two drains of a 207-row store. The cumulative-counter-in-a-
            #: window fault, in the row I added to stop a different blindness.
            #: BRIEF 467 (1): and, at a wordless occasion, its own glance and
            #: emotion, after the queue's.
            offered = (list(mulls) if mull_own
                       else _offered_at(opening, queued + fresh))
            if not _full_occasion(opening):
                offered = offered + wordless_candidates(
                    opening, emotion=mood_emotion(self._store))
            #: BRIEF 481 (4): the gate's decision on the mull at this occasion.
            mull_seen: dict[str, Any] | None = None
            mull_wants: list[str] = []
            if answered_who is not None:
                kept = [c for c in offered
                        if getattr(c, "target", None) != answered_who]
                skipped = len(offered) - len(kept)
                offered = kept
            #: **BRIEF 505 (1): THE BEST THING IT HAS GOES FIRST.** Every
            #: candidate is priced together (`Gate.price`, nothing committed)
            #: and decided in order of its want after its pressures, so a
            #: lesser remark the drain listed first does not act and then
            #: price the finding out with its said-pressure.
            offered = best_first([(c, self._price(c, episode=episode, present=present,
                                                  opening=opening, speaking=speaking))
                                  for c in offered])
            #: BRIEF 505 (4): each decided candidate beside its decision.
            weighed: list[tuple[Any, dict[str, Any]]] = []
            for candidate in offered:
                before = len(seen)
                decision = self._decide(candidate, episode=episode, present=present,
                                        opening=opening, speaking=speaking, seen=seen)
                if len(seen) > before:
                    weighed.append((candidate, seen[-1]))
                if getattr(candidate, "source", "") == "mull" and len(seen) > before:
                    mull_seen = seen[-1]
                    mull_wants = list((getattr(candidate, "meta", None) or {})
                                      .get("wants") or ())
                if decision is not None:
                    spoken = int(decision.get("rung") or 0) in (rows.RUNG_WORDS, rows.RUNG_OPEN)
                    if ((opening or {}).get(LULL_KEY) and spoken
                            and not getattr(candidate, "obligation", False)):
                        decision[TOPIC_TURN_KEY] = True
                        #: BRIEF 723: ITS DECISION ROW, whichever act of the
                        #: occasion `chosen` names.
                        self._append(topic_turn_decision_row(
                            ts=_iso(self._moment.wall_now()), occasion=episode,
                            candidate=candidate,
                            decision=seen[-1] if len(seen) > before else decision))
                    decisions.append(decision)
            chosen, passed_over = _chosen_and_passed(weighed)
            #: BRIEF 693b: AN OFFER ALWAYS LEAVES A ROW WITH ITS REASON: the
            #: gate's verdict on each afterthought this occasion weighed.
            for candidate, gated in weighed:
                if continues_exchange(candidate):
                    self._append(afterthought_decision_row(
                        ts=_iso(self._moment.wall_now()), occasion=episode,
                        candidate=candidate, decision=gated))
            #: **BRIEF 453: COUNTED OFF THE GATE'S OWN DECISIONS.** `_decide`
            #: returns None for every refusal (held or dropped), so counting
            #: what it returned gave `refused == {}` on all 4,870 live rows and
            #: `decided` counted acts only.
            welcomes: list[float] = []
            for gated in seen:
                decided_here += 1
                welcomes.append(float(gated.get("welcome") or 0.0))
                if not gated.get("act"):
                    why = str(gated.get("why") or "")
                    refused_here[why] = refused_here.get(why, 0) + 1
                    term = str(gated.get("held_by") or "")
                    if term:
                        held_here[term] = held_here.get(term, 0) + 1
            mull = mull_verdict(mull_seen, mull_wants)
            if mull_own:
                #: BRIEF 481: THE MULL'S OWN OCCASION WRITES ON A CHANGE ONLY --
                #: an act, or a refusal held by a different term than the last
                #: one -- because it is asked every tick (206's one-row-per-
                #: episode rule); the count between rides `decided`.
                term = (mull or {}).get("why")
                if term != "act" and term == self._mull_last_term:
                    continue
                self._mull_last_term = term
            #: **THE ROW FOR A NON-ACT** (139.6): written for every occasion, whether or not
            #: anything was performed, so "the gate refused" and "the gate was never asked"
            #: are different readings at last. Counts and slugs; never a want's own detail.
            self._append(initiate_row(
                ts=_iso(self._moment.wall_now()), occasion=episode,
                opening=(opening or {}).get("event"), who=answered_who,
                skipped_answered=skipped,
                drained={k: v - drained_before.get(k, 0)
                         for k, v in self.drained.items()
                         if v - drained_before.get(k, 0) > 0},
                drained_total=dict(self.drained),
                decided=decided_here, refused=refused_here, held=self.held,
                held_by=held_here,
                #: TASK 171: read HERE, at the occasion, and not in
                #: `initiate_row` -- the row records what the decision saw.
                rest_factor=self._moment.rest_factor(),
                #: TASK 206: the ordinary kind, and the run of declines since
                #: the last row of any kind -- TAKEN here, so the counts are
                #: reported exactly once and on the first row that follows them.
                kind=rows.INITIATE_KIND_OCCASION, why=None,
                declined_since_last=self._take_declined_run(),
                welcome=welcomes, mull=mull,
                chosen=chosen, passed_over=passed_over))
        return decisions

    def _lulls(self, openings: list[tuple[int, dict[str, Any]]]
               ) -> list[tuple[int, dict[str, Any]]]:
        """BRIEF 632 (rider 2): each pause after its reply marked a lull
        (`LULL_KEY`, a full occasion) when `mind.engagement.lull_open` and no
        afterthought waits on the agenda. Every other opening as it was."""
        if not any(str(o.get("kind") or "") == rows.OPENING_PAUSE_AFTER_SPEECH
                   for _r, o in openings):
            return openings
        from mind.agenda import AFTERTHOUGHT_ORIGIN

        from mind import engagement as engagement_mod

        state = getattr(self._moment, "engagement", None)
        open_ = engagement_mod.lull_open(state, self._moment._wall())
        if open_ and any(str(r.get("origin") or "") == AFTERTHOUGHT_ORIGIN
                         for r in self._agenda_rows()):
            open_ = False
        if not open_:
            return openings
        return [(r, dict(o, **{LULL_KEY: True})
                 if str(o.get("kind") or "") == rows.OPENING_PAUSE_AFTER_SPEECH else o)
                for r, o in openings]

    def _price(self, candidate: Any, *, episode: str, present: list[str],
               opening: dict[str, Any] | None,
               speaking: bool) -> dict[str, Any] | None:
        """BRIEF 505 (1): `Gate.price` with `_decide`'s arguments; None when it
        raised (that candidate keeps its place). Commits nothing."""
        try:
            opening_who = (opening or {}).get("who")
            muted, unmuted_at = self._mute_reading()
            return self._gate.price(candidate, episode=episode, present=present,
                                    muted=muted, unmuted_at=unmuted_at,
                                    speaking=speaking,
                                    availability_penalty=self._penalty_for(candidate),
                                    opening_who=(opening_who
                                                 if isinstance(opening_who, str)
                                                 else None))
        except Exception:  # noqa: BLE001 - an unpriced candidate keeps its place
            log.warning("moment: the gate could not price a candidate", exc_info=True)
            return None

    def _correction_waiting(self) -> bool:
        """BRIEF 660: does the agenda hold an afterthought correction now?"""
        from mind.agenda import AFTERTHOUGHT_ORIGIN

        from ..turn.afterthought import CORRECTION

        return any(str(r.get("origin") or "") == AFTERTHOUGHT_ORIGIN
                   and str(r.get("why") or "") == CORRECTION for r in self._agenda_rows())

    def _agenda_rows(self) -> list[Mapping[str, Any]]:
        """Every agenda row now, for `resolve_refs`'s lookup.

        READ FRESH AT THE FLUSH and never cached: an item swept or expired while
        its candidate waited must NOT resolve, because the honest answer for a
        want whose agenda row is gone is that nobody can name its subject any
        more -- `resolve_refs` leaves such a candidate carrying only its ref, and
        158's D3 then reads `unknown` rather than being handed a subject that is
        not its own. BRIEF 809: in a served tick "fresh" is the agenda loaded
        on the worker thread just before it (`_tick_agenda`), never an earlier
        tick's; its first touch is off the loop.

        An unreadable agenda is an EMPTY lookup, so every ref fails to resolve
        and every held candidate is still offered. The failure direction is a
        missed join, never a wrong one.
        """
        try:
            #: BRIEF 809: in a served tick, the agenda loaded ahead of it.
            state = self._tick_agenda()
        except Exception:  # noqa: BLE001 - an unreadable agenda is an empty lookup
            log.warning("moment: the agenda could not be read for the held join",
                        exc_info=True)
            return []
        return [row for row in (state.get("items") or ())
                if isinstance(row, Mapping) and row.get("id")]

    def _raise_for_thoughts(self, *, queued_and_fresh: list[Any],
                            present: list[str]) -> int:
        """One raise per (person, want) for the robot's own thoughts. TASK 142 PART 2.

        **THE TARGET MUST BE A KEY THAT IS PRESENT, which is a MEMBERSHIP TEST and not
        a join.** A candidate's `target` is a roster key where its producer resolved one
        (`rituals.py:569` through `people.roster_key_for`; curiosity takes it straight
        off the scene's `who`), and it is `None` for the untargeted (rhythm's). A
        producer that stored a NAME rather than a key simply matches nothing here, so
        the failure mode is a MISSED raise and never a raise on the wrong person --
        which is the only acceptable direction, because inventing `"id:" + slug` is the
        join this repo has paid for twice. A missed raise is that producer's bug to fix
        in its own module, recorded in results 142 rather than papered over here.

        ONCE PER (person, want), keyed by the want's own `why` slug, because a candidate
        sits in the held queue and is re-offered on every tick until it acts or expires:
        one raise per offer would ramp a single standing thought to 1.0 in ten ticks and
        would make the robot's own agenda louder than being spoken to. The gate's
        `_acted` is keyed the same way for the same reason.
        """
        raised = 0
        for candidate in queued_and_fresh:
            who = getattr(candidate, "target", None)
            if not isinstance(who, str) or who not in present:
                continue
            key = (who, str(getattr(candidate, "why", "") or
                            getattr(candidate, "source", "")))
            if self._thought_raised.get(key):
                continue
            self._thought_raised[key] = True
            try:
                self._moment.note(who, rows.FOCUS_RAISED_OWN_THOUGHT)
            except Exception:  # noqa: BLE001 - a note never costs a tick
                log.warning("moment: raising focus for a thought failed",
                            exc_info=True)
                continue
            self.thoughts_raised += 1
            self.focus_raised += 1
            raised += 1
        return raised

    def _mute_reading(self) -> tuple[bool, float | None]:
        """BRIEF 453: `(muted, unmuted_at)` from the console's mute state.

        `state.mute` is the one row `body.mute.MuteSwitch` writes (the console's
        button and the double tap both go through it). `unmuted_at` is the
        row's `updated_at` when it reads unmuted, moved onto THIS task's clock
        (the gate's `now` is monotonic, the row's stamp is wall), so the gate's
        post-unmute damper can fade from it (brief 695); None when there is no row, the row
        reads muted, or the stamp cannot be read. An unreadable row is not a
        mute (the fail-open every mute reader takes). Never raises.
        """
        from ..body.mute import MUTE_STATE_KEY, MUTE_STATE_TABLE, muted_from_row

        try:
            row = self._store.get(MUTE_STATE_TABLE, MUTE_STATE_KEY)
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("moment: the mute state could not be read", exc_info=True)
            return False, None
        if muted_from_row(row):
            return True, None
        at = _epoch((row or {}).get("updated_at"))
        if not at:
            return False, None
        age = max(0.0, self._moment.wall_now() - at)
        return False, self._clock() - age

    def _decide(self, candidate: Any, *, episode: str, present: list[str],
                opening: dict[str, Any] | None, speaking: bool,
                seen: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
        """One candidate through the gate; held, dropped or returned to be performed.

        BRIEF 453: `seen`, when given, receives the gate's own decision whether
        it acted or refused, which is what `social.initiate`'s `refused` counts.
        """
        try:
            opening_who = (opening or {}).get("who")
            #: BRIEF 453: THE MUTE, which this call never passed, so the gate's
            #: post-unmute damper (`Gate._dampers`) had no production caller.
            muted, unmuted_at = self._mute_reading()
            decision = self._gate.decide(candidate, episode=episode, present=present,
                                         muted=muted, unmuted_at=unmuted_at,
                                         speaking=speaking,
                                         availability_penalty=self._penalty_for(candidate),
                                         opening_who=(opening_who
                                                      if isinstance(opening_who, str)
                                                      else None))
        except Exception:  # noqa: BLE001 - one bad candidate is not a dead tick
            log.warning("moment: the gate raised on a candidate", exc_info=True)
            return None
        if seen is not None:
            seen.append(decision)
        self.decided += 1
        if decision.get("act"):
            return dict(decision) | {
                "opening": (opening or {}).get("kind"),
                "source": getattr(candidate, "source", ""),
                "agenda_id": (getattr(candidate, "meta", None) or {}).get("agenda_id", ""),
                #: TASK 158 D3: the want's own words, for the decision engine's
                #: state. EMPTY for a curiosity or rhythm candidate, which carry
                #: no subject and no origin -- `source` above says which kind
                #: this is, so a reader can tell "this producer has none" from
                #: "the agenda item had none", and D3's state builder says
                #: `unknown` rather than inventing one.
                "subject": _want_subject(candidate),
                "origin": (getattr(candidate, "meta", None) or {}).get("origin", ""),
                #: TASK 219 step 1: THE PRODUCING FACULTY'S EXACT STORE KEY, and
                #: it travels for one reason: `subject` above is the SLUGGED
                #: subject (`agenda.Item.as_row` stores `slug(subject)`), so for
                #: a loom or reverie item it is `curiosity loom <hex>` and
                #: resolves to nothing. This is the key verbatim, and
                #: `perform._words` resolves the note from it.
                #:
                #: "" for every candidate whose producer has no row to point at,
                #: which is most of them (curiosity and rhythm candidates have no
                #: meta at all; becoming, intentions, rituals and the spool carry
                #: no key), and `words_frame` reads that as "quote the subject,
                #: as before". It is a JOIN KEY and is never spoken.
                #:
                #: BRIEF 367: A CURIOSITY'S `store_key` IS ITS CAUSE AND NOT A
                #: WANT, so it is NOT this key (which `perform._want_of` resolves
                #: into words to say); it rides as `cause_source` below.
                "store_key": ("" if getattr(candidate, "source", "") == "curiosity"
                              else (getattr(candidate, "meta", None) or {})
                              .get("store_key", "")),
                #: BRIEF 367 (1): THE CAUSE, FROM THE CANDIDATE, so the act and
                #: `last_bid` carry what really caused it: the candidate's own
                #: `why` (the gate's is `act`), where it came from (the
                #: curiosity's key, the agenda ident, the drive's kind), its
                #: words as the producer put them, and the opening's kind and
                #: who. The gate's terms (`value`, `floor`, `pressure`,
                #: `act_p`, `empty_bid`) are already on the decision.
                "candidate_why": str(getattr(candidate, "why", "") or ""),
                "cause_source": _cause_source(candidate),
                #: BRIEF 380 (3): a reaction's bound scene event, which
                #: `bid.cause_of` names as the cause. "" for every other want.
                "event_id": str((getattr(candidate, "meta", None) or {})
                                .get("event_id") or ""),
                "event_text": str((getattr(candidate, "meta", None) or {})
                                  .get("event_text") or ""),
                #: BRIEF 382: which threshold made a reaction immediate, and
                #: the conversational match, for the cause. "" otherwise.
                "immediate": str((getattr(candidate, "meta", None) or {})
                                 .get("immediate") or ""),
                "immediate_match": str((getattr(candidate, "meta", None) or {})
                                       .get("immediate_match") or ""),
                "why_text": str((getattr(candidate, "meta", None) or {})
                                .get("why_text") or ""),
                "opening_who": (opening or {}).get("who"),
                #: BRIEF 467 (1): a wordless emotion's tag (the mood's); ""
                #: for every other candidate, whose rung 1 is `RUNG1_TAG`.
                "emotion": str((getattr(candidate, "meta", None) or {})
                               .get("emotion") or ""),
                #: BRIEF 458 (2): the thing an attention look is AT (a scene
                #: object's label, 452's look-at-object glance); None for a
                #: person, whose glance is the existing one.
                "look_label": _look_label(candidate),
                #: BRIEF 458 (2): the attention target the act spends.
                "attention_target": str((getattr(candidate, "meta", None) or {})
                                        .get("target") or "")
                if getattr(candidate, "source", "") == "attention" else "",
                #: **THE CANDIDATE OBJECT ITSELF TRAVELS, and this is the one key on
                #: a decision that is not data.** TASK 158 D3 needs it: a consumed
                #: `hold` "returns the candidate to the held queue with its reason"
                #: (brief 158 step 5), `Moment.hold_candidate` takes a CANDIDATE, and
                #: this line is the last place in the process where one exists --
                #: `tick` returns dicts and `perform` takes a `Mapping`, so without
                #: this the act site could implement `raise` and `drop` and not
                #: `hold`, and two options of three is worse than none (a `hold`
                #: served as a `drop` retires a want the engine meant to defer, the
                #: one direction with no way back).
                #:
                #: IT IS ROW-SAFE BY CONSTRUCTION, not by care at the call sites:
                #: `perform.rows_act` selects the keys it writes BY NAME
                #: (`openness`, `value`), `initiate_row` takes explicit arguments,
                #: and `tick` returns `dict(row) | {"decisions": ...}` precisely so
                #: the decisions cannot reach the moment row that is stored. No
                #: reader serialises a decision whole; if one ever does, it will
                #: fail on this key loudly rather than leak, because a `Candidate`
                #: is not JSON.
                "candidate": candidate,
            }
        why = str(decision.get("why") or "")
        #: **HELD ONLY WHEN AVAILABILITY WAS THE WHOLE OF THE REFUSAL** (D1: "a
        #: candidate that loses only to availability is held"). That is a `cost`
        #: refusal with the availability penalty ABOVE 1 -- the person was busy, so the
        #: rung's price was multiplied. A `cost` refusal at penalty 1 is the candidate
        #: simply not being worth its rung, which no later opening changes, and holding
        #: it would fill the queue with wants that can never pass.
        #: BRIEF 467 (1): a wordless occasion's own candidate is never held --
        #: it belongs to the occasion that offered it, and a held glance would
        #: be flushed at a later, full one.
        #: BRIEF 756: nor is a reaction's -- it is about his words now, and a
        #: held one would be performed at a later opening, out of time.
        if why == "cost" and float(decision.get("penalty") or 1.0) > 1.0 \
                and getattr(candidate, "source", "") not in (WORDLESS_SOURCE,
                                                             REACT_SOURCE):
            if self._moment.hold_candidate(candidate):
                self.held += 1
                return None
        self.dropped[why] = self.dropped.get(why, 0) + 1
        return None

    def decide_reaction(self, candidate: Any, *, episode: str, present: list[str],
                        who: str | None) -> dict[str, Any]:
        """BRIEF 756: `social.react`'s act goes through THE ONE DECIDER's own path,
        `_decide` (the mute, the availability penalty, the counts), never a second
        call of the gate. Returns the decision whether it acted or refused (the
        enriched one when it acted); `{"act": False, "why": "failed"}` when the gate
        raised. Never raises."""
        seen: list[dict[str, Any]] = []
        got = self._decide(candidate, episode=episode, present=present,
                           opening={"kind": "react", "who": who} if who else None,
                           speaking=False, seen=seen)
        if got is not None:
            return got
        return dict(seen[-1]) if seen else {"act": False, "why": "failed"}

    async def perform_reaction(self, decision: dict[str, Any]) -> dict[str, Any]:
        """BRIEF 756: `social.react`'s decided act through THE ONE PERFORMER's
        path (`_perform` -> `perform.perform`, the one funnel to
        `bid.initiate`), as a reaction. Its result is perform's."""
        return await self._perform(decision, reaction=True)

    def _penalty_for(self, candidate: Any) -> float:
        """Design 3.6's `availability_penalty(p)`: 1 idle, 3 in focus (section 7).

        **TASK 139.5 WIRED IT. `Gate.decide` has taken this argument since 136 and NOTHING
        EVER PASSED ONE**, so the floor was `cost(rung) x 1.0` on every decision and the
        focused state cost a want nothing -- a term the design priced and the code defaulted
        away, the `pressure=0.0` family again.

        FOCUS IS THE PERSON'S, so an untargeted want (rhythm's) is never "in focus": there is
        nobody to interrupt. A targeted want reads the moment's own BAND for that person
        (`FOCUS_BAND_HIGH` is design 3.1's active conversation at `f >= 0.6`), which is the
        discrete thing a consumer acts on rather than the continuous `f` -- the rule the
        focus row already keeps.

        RYAN-DECISIONS 38, "looser" (2026-10-03): at this penalty a full-strength curiosity
        (8.0, so `act_p` 10.0 at a lone present person) affords rung 2's floor of 9.0 and not
        rung 3's 15.0. His ruling is implemented by the design's existing figure rather than
        by a constant chosen to produce it.
        """
        who = getattr(candidate, "target", None)
        if not isinstance(who, str) or not who:
            return rows.AVAILABILITY_IDLE
        if _answers_his_turn(candidate):
            return rows.AVAILABILITY_IDLE
        try:
            in_focus = band(self._moment.focus_of(who)) == rows.FOCUS_BAND_HIGH
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("moment: the focus band could not be read", exc_info=True)
            return rows.AVAILABILITY_IDLE
        return rows.AVAILABILITY_FOCUSED if in_focus else rows.AVAILABILITY_IDLE

    def _note_decline(self, why: str) -> None:
        """TASK 206: one row per decline EPISODE, and a count for the rest.

        **A DECLINED ROW IS ABOUT THE TICK, NOT ABOUT AN OCCASION**, and its
        `occasion` is keyed by the clock to say so (`dc<clock>`, the shape
        `_initiate` already uses for an obligation with no opening). The early
        return sits ABOVE the occasion loop, so nothing here has chosen an
        occasion yet; a tick can carry none, one or several openings, and
        naming one of several as "the occasion" would be a half-truth of the
        kind this row exists to stop telling. `opening` is None for the same
        reason, and the openings that were live at this stamp remain readable
        from the `social.opening` rows at that stamp.

        **IT DELIBERATELY DOES NOT CARRY AN OPENINGS COUNT.** A first draft of
        this docstring said it did, which it never has -- a comment asserting a
        property the line does not implement, written into the commit whose
        whole subject is a record that did not exist. The count would be worth
        having (a decline on a tick with no opening would have initiated nothing
        anyway, which matters to step 4's query), but it is a new key on a
        pinned row surface that brief 206 does not ask for, and it is
        recoverable from the opening rows. Named here so the next reader adds it
        on purpose rather than discovering the gap.

        An episode BOUNDARY is a decline whose reason differs from the previous
        decline's, where "previous" means since the last row this task wrote. A
        run that continues only increments; a run that changes reason, or that
        starts after a row, writes one `declined` row carrying the run that just
        ended.

        **A WAKE THAT WRITES NO ROW DOES NOT END THE RUN**, and that is
        deliberate. `_initiate` can return at `not openings and not obligations`
        without writing anything, so clearing the run on waking would strand the
        counts where no row ever reports them -- the absence this task exists to
        remove, reintroduced one door along. The run is cleared only by
        `_take_declined_run`, which is called exactly where a row is written, so
        every decline reaches exactly one row.
        """
        stamp = _iso(self._moment.wall_now())
        self.declined[why] = self.declined.get(why, 0) + 1
        today = self._robot_day()
        if self._declines_day != today:
            self._declines_day, self._declines_today = today, {}
        self._declines_today[why] = self._declines_today.get(why, 0) + 1
        if self._decline_prev == why:
            self._decline_run[why] = self._decline_run.get(why, 0) + 1
            self._decline_last = stamp
            self._save_declines()
            return
        #: The boundary: the run that just ended is reported on THIS row, and
        #: the new run starts at one.
        ending = self._take_declined_run()
        self._decline_prev = why
        self._decline_run = {why: 1}
        self._decline_first = self._decline_last = stamp
        self.declined_episodes += 1
        self._append(initiate_row(
            ts=stamp, occasion=f"dc{int(self._clock())}", opening=None, who=None,
            skipped_answered=0, drained={}, drained_total=dict(self.drained),
            decided=0, refused={}, held=self.held,
            rest_factor=self._moment.rest_factor(),
            kind=rows.INITIATE_KIND_DECLINED, why=why,
            declined_since_last=ending))
        self._save_declines()

    def _robot_day(self) -> str:
        from mind.common import DEFAULT_TZ
        from mind.reach_out import robot_day

        return robot_day(self._moment.wall_now(), DEFAULT_TZ)

    def _declines_now(self) -> dict[str, Any]:
        """BRIEF 467 (3): `/health`'s `declined_today`: the robot-day and each
        reason declined on it (none on a day with no decline yet)."""
        today = self._robot_day()
        counts = self._declines_today if self._declines_day == today else {}
        return {"day": today, **{k: int(v) for k, v in sorted(counts.items()) if v}}

    def _save_declines(self) -> None:
        """BRIEF 467 (3): the day's counts and the open run, into the store.
        One small state row, rewritten per decline. Never raises."""
        from mind.common import write_state

        row = {"day": self._declines_day, "counts": dict(self._declines_today),
               "run": dict(self._decline_run), "prev": self._decline_prev,
               "first": self._decline_first, "last": self._decline_last}
        try:
            write_state(self._store, DECLINES_STATE, row, writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs a tick
            log.warning("moment: the declines row was not written", exc_info=True)

    def _load_declines(self) -> None:
        """BRIEF 467 (3): take up the day's counts (today's only) and the run
        the last process left open. Never raises."""
        from mind.common import read_state

        try:
            row = read_state(self._store, DECLINES_STATE)
            if not isinstance(row, Mapping):
                return
            counts = row.get("counts")
            if row.get("day") == self._robot_day() and isinstance(counts, Mapping):
                self._declines_day = str(row["day"])
                self._declines_today = {str(k): int(v) for k, v in counts.items()
                                        if isinstance(v, int) and not isinstance(v, bool)}
            run = row.get("run")
            if isinstance(run, Mapping) and run:
                self._decline_run = {str(k): int(v) for k, v in run.items()
                                     if isinstance(v, int) and not isinstance(v, bool)}
                prev = row.get("prev")
                self._decline_prev = prev if isinstance(prev, str) else None
                self._decline_first = row.get("first") if isinstance(row.get("first"),
                                                                     str) else None
                self._decline_last = row.get("last") if isinstance(row.get("last"),
                                                                   str) else None
        except Exception:  # noqa: BLE001 - a fresh tally is the fallback
            log.warning("moment: the declines row could not be read", exc_info=True)

    def _take_declined_run(self) -> dict[str, Any] | None:
        """The run of declines since the last row, TAKEN: read and cleared.

        None when nothing has been declined since the last row, which a reader
        tells apart from a run of zeros because the key is always present and
        the zeros are spelled out when there was a run at all.
        """
        if not self._decline_run:
            self._decline_prev = None
            return None
        out: dict[str, Any] = dict(self._decline_run)
        out["first"] = self._decline_first
        out["last"] = self._decline_last
        self._decline_run = {}
        self._decline_first = self._decline_last = None
        self._decline_prev = None
        #: BRIEF 467 (3): reported, so a restart does not report it again.
        self._save_declines()
        return out

    def _append(self, row: dict[str, Any]) -> None:
        """One `social` ledger row from the task's own side. Never costs a tick.

        `Moment` has the same shape for the rows it owns; this is the task's, because
        `social.initiate` is a fact about an OCCASION the task iterates and not about the
        moment's own state. Same source, same writer, same swallow-and-log: a row never
        costs a decision (task 139.6).
        """
        try:
            self._store.append("ledger", {"source": rows.SOURCE, "json": row},
                               writer=WRITER)
        except Exception:  # noqa: BLE001 - a row never costs a decision
            log.warning("moment: the initiate row could not be appended", exc_info=True)

    def _drain(self, scene: dict[str, Any]) -> list[Any]:
        """The three candidate sources, each by the signature it has.

        **NONE OF THEM IS RE-IMPLEMENTED HERE.** The agenda's items come through its own
        `to_candidate`, curiosity's through `candidates(store, now, scene)`, and
        rhythm's through `candidates_from_row` over the RIPENED deviations `rhythm.tick`
        already wrote -- not by comparing again, which would be a second comparator and
        would bypass rhythm's own ripening (ruled 2026-10-03).

        One source raising costs its own candidates and not the tick.
        """
        out: list[Any] = []
        now = self._clock()
        for origin, source in (("agenda", self._agenda_candidates),
                               ("curiosity", self._curiosity_candidates),
                               ("rhythm", self._rhythm_candidates),
                               #: **THE MULL (202).** A fourth source, offered
                               #: like the others and spent by the same gate.
                               #: Until now the inner life fired on its own
                               #: behind five hard doors; it is a WANT now.
                               ("mull", self._mull_candidates),
                               #: **BRIEF 458 (2): ATTENTION, THE FIFTH.** The
                               #: subconscious's notices about one target add
                               #: up; the strongest above the floor is one
                               #: candidate whose cheapest form is a look.
                               ("attention", self._attention_candidates)):
            try:
                got = source(scene, now) or []
            except Exception:  # noqa: BLE001
                log.warning("moment: the %s candidates could not be read", origin,
                            exc_info=True)
                continue
            self.drained[origin] = self.drained.get(origin, 0) + len(got)
            out.extend(got)
        return out

    def _reactions_row(self) -> dict[str, Any]:
        from mind.common import read_state

        try:
            row = read_state(self._store, REACTIONS_STATE)
        except Exception:  # noqa: BLE001 - a reading never costs a tick
            log.warning("moment: the reactions row could not be read", exc_info=True)
            return {}
        return dict(row) if isinstance(row, Mapping) else {}

    def _save_reactions(self, row: dict[str, Any]) -> None:
        from mind.common import write_state

        for name in ("deferred", "done"):
            row[name] = list(row.get(name) or ())[-REACTIONS_KEPT:]
        try:
            write_state(self._store, REACTIONS_STATE, row, writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs a tick
            log.warning("moment: the reactions row was not written", exc_info=True)

    def _note_reactions_deferred(self, idents: list[str]) -> None:
        """BRIEF 382: these immediate reactions waited for his turn's end."""
        row = self._reactions_row()
        deferred = list(row.get("deferred") or ())
        new = [i for i in idents if i and i not in deferred]
        self.reactions_deferred += len(idents)
        if not new:
            return
        row["deferred"] = deferred + new
        self._save_reactions(row)

    def _observe_reactions(self, state: Mapping[str, Any], wall: float) -> None:
        """BRIEF 382: SPOKEN or DROPPED, once per immediate reaction. Never raises.

        Read off the agenda state this tick already loaded: an immediate
        reaction raised today was SPOKEN (`perform` marks a raise only when the
        robot said it); one whose shelf has run out unraised was DROPPED --
        `dropped_speech` if his turn ever deferred it, else `dropped_shelf`.
        Each is judged once: its ident joins the row's `done` (persisted, so a
        restart counts nothing twice) and this process's own set, so a judged
        reaction kept on the list for its day costs no further read. The tally
        is `REACTIONS_STATE`, this task its one writer;
        `/health.mind.inner_life.scene` reads it.
        """
        from mind.common import as_float

        from mind import agenda

        try:
            rows_ = [r for r in (state.get("items") or ())
                     if isinstance(r, Mapping) and agenda.is_immediate(r)
                     and str(r.get("id") or "") not in self._reactions_judged]
            if not rows_:
                return
            row = self._reactions_row()
            tally = reaction_tally(row, now=wall)
            done = list(row.get("done") or ())
            deferred = set(row.get("deferred") or ())
            changed = False
            for item in rows_:
                ident = str(item.get("id") or "")
                if not ident or ident in done:
                    self._reactions_judged.add(ident)
                    continue
                created = as_float(item.get("created_ts"))
                shelf = float(item.get("shelf_life_s") or agenda.REACTION_SHELF_S)
                if agenda.spent_today(state, ident, now=wall):
                    outcome = REACTION_SPOKEN
                elif wall - created >= shelf:
                    outcome = (REACTION_DROPPED_SPEECH if ident in deferred
                               else REACTION_DROPPED_SHELF)
                else:
                    continue
                tally[outcome] = int(tally.get(outcome, 0)) + 1
                done.append(ident)
                self._reactions_judged.add(ident)
                changed = True
                log.info("moment: immediate reaction %s", outcome)
            if changed:
                row.update(tally)
                row["done"] = done
                self._save_reactions(row)
        except Exception:  # noqa: BLE001 - accounting never costs a tick
            log.warning("moment: the immediate reactions could not be observed",
                        exc_info=True)

    def _agenda_candidates(self, scene: dict[str, Any], now: float) -> list[Any]:
        from mind.candidates import pressure_key
        from mind.common import as_float

        from mind import agenda, motive_gains

        #: BRIEF 809: loaded ahead of the tick, off the loop (`_tick_agenda`).
        state = self._tick_agenda()
        #: **BRIEF 325: ONE STATE READ PER TICK, AND THE GAINS TRAVEL AS AN
        #: ARGUMENT.** `mind/agenda.py` has no store handle in `due` or
        #: `to_candidate` -- that is why `store_key` and `topic_key` are fields
        #: on the item -- so the learned multiplier is read HERE, once, and
        #: handed to every candidate built in this tick. A lookup inside
        #: `to_candidate` would be one `state` read per agenda row per tick and
        #: a second reader of a row this loop already has in hand.
        #:
        #: `motive_gains.read` is also the ONE PLACE
        #: `BRAIN_MIND_MOTIVE_GAINS` is read: off, it answers `{}` and every
        #: gain reads 1.0 while the nightly fold still writes the row above it.
        gains = motive_gains.read(self._store)
        wall = self._moment._wall()
        from ..turn.gates import read_room
        #: BRIEF 745 (4): the scene's people, unless the room row under them is
        #: past room-sense's bound -- then nobody is known present.
        present = agenda_present(scene, read_room(self._store), wall)
        due = agenda.due(state, now=wall,
                         moment=_opening_kind(scene, self._tick_kinds),
                         present=present)
        #: BRIEF 711: THE WORTH ROW IS READ ONCE A TICK, as the gains are
        #: (`mind.ask_worth`: each kind's standing, each record's joins).
        from mind import worth

        worth_state = worth.read(self._store)
        worths = [worth.factor(row, worth_state, now=wall) for row in due]
        #: BRIEF 380 (3): a DUE reaction holds every want-less bid until its
        #: shelf runs out, read off the agenda's own `due` and never re-derived.
        #: BRIEF 726b: one refused words (on the camera alone, through neither
        #: door, `worth.shut`) holds nothing: it keeps its wordless acts.
        until = [as_float(r.get("created_ts")) + float(r.get("shelf_life_s") or 0.0)
                 for r, w in zip(due, worths, strict=True)
                 if agenda.is_reaction(r) and not worth.shut(w)]
        self._moment.note_reaction_due(max(until) if until else None)
        #: BRIEF 382: what became of each immediate reaction, read off the
        #: same state: spoken (raised today), or dropped unsaid at its shelf.
        self._observe_reactions(state, wall)
        #: **TASK 310: THE COOLING IS READ ONCE AND SPENT TWICE**, on the bid's
        #: value and on the want's accumulated pressure. `agenda.due` has
        #: already ORDERED by the same multiplier; reading it again here rather
        #: than having `due` return it keeps `due`'s signature (a list of rows)
        #: and keeps `agenda.cooling_factor` the one speller of the arithmetic.
        #: BRIEF 712: AND THE RECENT-YIELD ROW, once a tick (each worked
        #: record's yield and factor, `mind.recent_yield`).
        from mind import recent_yield

        yield_state = recent_yield.read(self._store)
        #: BRIEF 740 (1): THE PRICE SETTINGS, ONE READ PER TICK (`mind.prices`),
        #: so a setting written on the console moves the next tick's price.
        from mind import prices as mind_prices

        prices = mind_prices.read(self._store)
        out: list[Any] = []
        for row, worth_of in zip(due, worths, strict=True):
            mult = agenda.cooling_factor(state, row, now=wall)
            candidate = agenda.to_candidate(row, now=wall, cooling_mult=mult,
                                            gains=gains, worth_of=worth_of,
                                            yield_of=recent_yield.of_item(row, yield_state),
                                            prices=prices)
            if candidate is None:
                continue
            if mult < 1.0:
                #: Design 3.5's "its pressure for that key dropped to zero".
                #: Every tick it is still cool, not once at the cooling: the
                #: gate presses on each cost refusal in between, and a one-shot
                #: drop would be refilled by the next refusal within a minute.
                self._moment.drop_pressure(pressure_key(candidate))
            out.append(candidate)
        return out

    def _attention_candidates(self, scene: dict[str, Any], now: float) -> list[Any]:
        """BRIEF 458 (2): at most one `attention` candidate (`mind.attention`).

        The rung is the gate's ordinary arithmetic, handed in rather than
        re-derived: `RUNG_COST` and the dampers standing now (`Gate._dampers`,
        the mute reading included), so a person's words need the level to
        clear rung 4's cost under them; a thing is looked at. Asleep or quiet
        nothing is drained at all (`_initiate`'s door, 459)."""
        from mind import attention

        damper = 0.0
        if self._gate is not None:
            muted, unmuted_at = self._mute_reading()
            damper, _why = self._gate._dampers(now=self._clock(), muted=muted,
                                               unmuted_at=unmuted_at, speaking=False)
        return list(attention.candidates(self._store, self._moment._wall(), scene,
                                         costs=RUNG_COST, damper=damper))

    def _curiosity_candidates(self, scene: dict[str, Any], now: float) -> list[Any]:
        from mind import curiosity

        return list(curiosity.candidates(self._store, self._moment._wall(), scene))

    def _mull_candidates(self, scene: dict[str, Any], now: float) -> list[Any]:
        """The inner life's want: one `mull` candidate, or none (202).

        **IT IS A CANDIDATE AND NOT A TRIGGER.** The value is the stimulation
        need's own level plus whatever pressure the events have accumulated,
        so a conversation ending no longer FIRES a pass -- it raises a want
        that the gate may or may not afford, and that keeps rising if it is
        refused. RYAN-DECISIONS 83: "no hard counters or timers, only triggers
        and pressure up or down on needs".

        Returning nothing when the need is flat is not a door: a want with no
        value is not a want held back, it is no want (the same reasoning that
        excludes `posterior` from the pressure accrual).
        """
        #: THE LOCAL IMPORTS THIS FILE USES FOR `mind`, matching `:1133`'s
        #: idiom rather than adding module-level ones: `moment` is imported by
        #: the app at boot and `mind` pulls in five modules behind it.
        from mind.candidates import Candidate
        from mind.common import as_float, read_state
        from mind.drives import VALUE_PER_EVENT, VALUE_PER_RESTLESS, restless_level

        wall = self._moment._wall()
        #: ONE READER FOR THE LEVEL (`Moment._restless_level`), with `None`
        #: meaning the drives row is ABSENT rather than the need being zero.
        value = self._moment._restless_level(default=None)
        if value is None:
            #: FALL BACK TO THE RAMP ITSELF when the drives row has not been
            #: written yet -- `drives.tick` computes the row from this same
            #: function, and this asks it directly.
            #:
            #: **NAMED AND NOT NUMBERED, because 202's own insertions moved
            #: the lines these comments first cited.** They said
            #: `drives.py:288-298` for the tick and `:292` for the read; the
            #: `VALUE_PER_RESTLESS` and `VALUE_PER_EVENT` blocks this task
            #: added above them pushed the tick to `:339` and the read to
            #: `:348`, so both were wrong the moment they were written -- 167's
            #: case exactly, a citation taken from a pre-edit read of a file
            #: the same change is editing, which the author cannot catch by
            #: re-reading because the lines moved under their own hand.
            #: gx10-1 found them and its replacement was itself one line off
            #: (`:347`), which is the argument for naming rather than
            #: renumbering: `drives.tick`'s `last_engaged_at=` keyword is the
            #: read, and it stays the read wherever it sits.
            #:
            #: **THE ANCHOR IS `state.mind.mood`'s `last_engaged_at`, NOT
            #: ANY ROW CALLED `engagement`.** My first version read
            #: `mind.engagement`, which is the invented key CLAUDE.md records
            #: by name ("a route read `mind.engagement`, a valve this stack
            #: does not have"); `read_state` fails open, so it would have
            #: returned `None` for ever and this fallback would have been
            #: silently dead. `mood.fresh_state` initialises the field,
            #: `mood.mark_engaged` and `mood.tick`'s presence-change branch
            #: move it, and `drives.tick` is the one other reader.
            engaged = as_float((read_state(self._store, "mind.mood") or {})
                               .get("last_engaged_at")) or None
            #: **AND IT FOLLOWS THE NIGHT CURVE'S KNOB** (task 212): this is
            #: the same function `drives.tick` calls, so asking it with a
            #: different `circadian` than the row would have carried would make
            #: the cold-store want larger than the warm one at 4 a.m. -- the
            #: two-spellings fault in a fallback. `_circadian` is None on every
            #: process that wired nothing, which reads OFF.
            value = restless_level(
                engaged, wall,
                circadian=bool(self._circadian() if self._circadian else False),
            )
        #: **THE CONVERSION INTO THE GATE'S UNITS**, the one line 139.1's fault
        #: was missing: the level is 0 to 1 and the table it is spent in prices
        #: this rung at 11.0. `drives.VALUE_PER_RESTLESS` carries the arithmetic
        #: and what the number means.
        worth = float(value) * VALUE_PER_RESTLESS
        #: **PLUS WHAT THE PENDING EVENTS ADD**, which is the other half of the
        #: brief's value: "a conversation ending, a briefing arriving". Those
        #: used to FIRE a pass; under 83 they raise a want, and because the
        #: inner life's cursor holds an event armed until a pass thinks about
        #: it, the term ACCUMULATES rather than firing once. Read from that
        #: cursor and not re-derived: `inner_life.arm` is the one writer, and a
        #: second reading of the scene would be the two-spellings fault.
        armed = self._armed_kinds()
        worth += VALUE_PER_EVENT * len(armed)
        #: **BRIEF 481 (2): A HELD WANT IS DRIVE** (`inner_life.held_wants`):
        #: a stepless focus goal, a goal whose step is due, an interest with an
        #: open question, each `VALUE_PER_HELD` less what a mull that ran about
        #: it has spent. The keys ride on the candidate so the mull works the
        #: want that raised it and its row can say which.
        held = getattr(self, "_held_ahead", None)
        self._held_ahead = None
        if held is None:
            #: LOOPHOLD: only a tick no worker thread went ahead of (a plain
            #: store, or the work ahead raised) works them out here.
            from ..mind_loop.inner_life import held_wants

            held = held_wants(self._store, wall)
        worth += sum(v for _k, v in held)
        if worth <= 0.0:
            return []
        wants = ([MULL_WANT_RESTLESS] if float(value) > 0.0 else []) \
            + [f"armed:{k}" for k in armed] + [k for k, v in held if v > 0.0]
        return [Candidate(source="mull", target=None, value=worth,
                          lowest_rung=rows.RUNG_MULL,
                          why="the stimulation need",
                          meta={"wants": wants})]

    def _armed_events(self) -> int:
        """How many triggers are armed and unthought-about (`_armed_kinds`)."""
        return len(MomentTask._armed_kinds(self))

    def _armed_kinds(self) -> list[str]:
        """How many of the inner life's triggers are armed and unthought-about.

        THE CURSOR IS THE INNER LIFE'S and is read, never written, here: `arm`
        folds the levels in and `_disarm` spends one when a pass considers it,
        so this is a pure read of somebody else's bookkeeping.

        **ONLY THE TRIGGERS THAT STILL EXIST COUNT.** A cursor written before
        RYAN-DECISIONS 75 can still carry `armed['scene_change']`, which
        nothing arms any more and which `choose_trigger` deliberately ignores;
        counting it would let a stale key from a disabled trigger raise the
        want for ever. `inner_life.TRIGGERS` is that set and is imported, not
        typed.
        """
        from mind.common import read_state as _read

        from ..mind_loop.inner_life import STATE as IV_STATE
        from ..mind_loop.inner_life import live_armed

        armed = (_read(self._store, IV_STATE) or {}).get("armed")
        #: BRIEF 380: the inner life's own reader of what is armed, so a stale
        #: scene key (the pre-75 object id, or an arming past its window)
        #: raises no want here either.
        moment = getattr(self, "_moment", None)
        now = moment._wall() if moment is not None else time.time()
        return list(live_armed(armed, now=now))

    def _rhythm_candidates(self, scene: dict[str, Any], now: float) -> list[Any]:
        from mind.common import read_state

        from mind import rhythm

        return list(rhythm.candidates_from_row(read_state(self._store, "mind.rhythm_now")))

    async def run(self) -> None:
        """Drain, coalesce, tick. B1's loop, for B1's reasons."""
        import asyncio
        while True:
            await self.queue.get()
            while True:
                try:
                    self.queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
            try:
                decided = await self._tick_read_ahead()
            except Exception:  # noqa: BLE001 - the task outlives one bad tick
                log.warning("moment: tick failed", exc_info=True)
                continue
            #: TASK 139: `tick` is synchronous and decides; performing is async, so it
            #: happens here. One `await` per decision, in the order the gate made them.
            for decision in (decided or {}).get("decisions") or ():
                try:
                    await self._perform(decision)
                except Exception:  # noqa: BLE001 - one failed act is not a dead task
                    log.warning("moment: performing a decision failed", exc_info=True)

    async def _tick_read_ahead(self) -> dict[str, Any] | None:
        """BRIEF 490 (3): `tick` with its store reads taken ahead, off the loop.

        `app.py` hands the moment, the gate, the answerer and this task one
        `store.read_ahead.ReadAhead` over the store: the reads the last tick
        made are made again on a worker thread, and the tick, still one
        synchronous call on the loop, is answered from them wherever nothing
        has been written to what they read since. Any other read is live, as
        before. A plain store (the tests' rigs) ticks as it always did.
        """
        import asyncio

        from ..store.read_ahead import ReadAhead
        ahead = self._store
        if not isinstance(ahead, ReadAhead):
            #: BRIEF 632: a plain store folds the level here, before the tick.
            await asyncio.to_thread(self._fold_engagement)
            return self.tick()
        before = getattr(self, "_before_tick", None)

        gate = getattr(self, "_gate", None)

        def ahead_of_tick() -> int:
            #: BRIEF 557: what the tick will read whose ARGUMENT is only known
            #: from a read (the drain's cursor) is placed first, here, on the
            #: worker thread; then the prefetch takes every held and recent call.
            if callable(before):
                before()
            #: BRIEF 650: and the gate's subject matching, with its offers'
            #: note reads held, before the prefetch takes them.
            prepare = getattr(gate, "ahead_of_tick", None)
            if callable(prepare):
                prepare()
            return ahead.prefetch()

        await asyncio.to_thread(ahead_of_tick)
        try:
            with ahead.serving():
                decided = self.tick()
        finally:
            #: BRIEF 911s: the lines matched ahead are this tick's only.
            done = getattr(gate, "after_tick", None)
            if callable(done):
                done()
        if getattr(self, "_agenda_ahead", None) is not None:
            #: BRIEF 809: the agenda loaded ahead is this tick's only.
            self._agenda_ahead = None
            #: BRIEF 811: on the read-ahead too (it serves one block only).
            from mind import agenda

            ahead.keep_ahead(agenda.STATE, None)
        moment = getattr(self, "_moment", None)
        after = moment.take_after_tick() if moment is not None else []
        if after:
            #: BRIEF 557 (follow-up): what the tick left for a worker thread
            #: (a view's curiosity arm), before its decisions are performed.
            await asyncio.to_thread(_run_after_tick, after)
        return decided

    def _before_tick(self) -> None:
        """BRIEF 557: on the prefetch's worker thread, before each tick: the
        key-migration drain's cursor is placed (its start reads, once per
        process: the kept cursor, else the newest rows) and the read of the
        rows past it is held, so the first tick after boot reads neither on
        the loop. Never raises: a start not placed here is placed in the tick
        as before."""
        try:
            if not self._migration_started:
                self._start_migrations()
            self._hold_migration_rows()
        except Exception:  # noqa: BLE001 - the tick's own read will say
            log.warning("moment: the key migrations' cursor could not be placed "
                        "ahead of the tick", exc_info=True)
        self._fold_engagement()
        self._hold_wants_ahead()
        self._load_agenda_ahead()
        #: BRIEF 898: the overheard-talk damper's reads (`Gate._dampers`),
        #: held from the first tick. Never raises.
        from mind.interests import live_session

        overheard_talk.hold_ahead(self._store, live_session())

    def _load_agenda_ahead(self) -> None:
        """BRIEF 809: on the prefetch's worker thread, before the tick (and
        before the gate holds each item's record, `Gate._hold_record_reads`):
        the agenda is LOADED here (`agenda.load`, its first touch included --
        `drop_closed_sources`' record reads, `sighting.stamp`, `worth.stamp`'s
        grounds through `telling.record_grounds` and `_stamp_camera`, each
        saved), and kept for this tick's reads of it (`_tick_agenda`). Live
        12-04/05 an item the mind loop wrote while the prefetch ran was first
        touched INSIDE the tick, on the loop: 45 of the day's 60
        `not taken ahead` lines. Its reads are keyed by each new item (its
        record, its words, his turns, the tool calls, the ledger), so they
        are not held: the load that makes them leaves the loop. Never raises:
        on a failure the tick loads it itself, as before."""
        self._agenda_ahead = None
        from mind import agenda

        keep = getattr(self._store, "keep_ahead", None)
        try:
            if callable(keep):
                #: BRIEF 811: never an earlier tick's, whatever happens below.
                keep(agenda.STATE, None)
            self._agenda_ahead = agenda.load(self._store)
            if callable(keep):
                #: BRIEF 811: and EVERY `agenda.load` inside this tick's
                #: `serving()` on the loop is handed it (`agenda.kept_ahead`):
                #: `last_bid`, `own_line`, `thread_note`, `say`'s immediate
                #: record, `decide`'s drop and `perform`'s reads, each of
                #: which loaded -- and first-touched -- it there before 811.
                keep(agenda.STATE, self._agenda_ahead)
        except Exception:  # noqa: BLE001 - the tick's own load will say
            log.warning("moment: the agenda could not be loaded ahead of the tick",
                        exc_info=True)

    def _tick_agenda(self) -> dict[str, Any]:
        """BRIEF 809: the agenda a SERVED tick reads (its drain,
        `_agenda_candidates`, and the held join and the correction's look,
        `_agenda_rows`): the one loaded ahead (`_load_agenda_ahead`), unless
        the tick itself has written the agenda's row since (498: a tick reads
        its own writes). Every other read -- outside `serving()`, on a tick no
        worker went ahead of -- is `agenda.load` as before. An item another
        writer added while the prefetch ran is the next tick's, as 498 serves
        any answer someone else's write made stale. Each caller gets its own
        state and items list (the rows are shared, read only)."""
        from mind.common import state_key

        from mind import agenda, topics

        ahead = getattr(self, "_agenda_ahead", None)
        wrote = getattr(self._store, "tick_wrote", None)
        if (ahead is not None and topics.served_on_the_loop(self._store)
                and not (callable(wrote) and wrote("state", state_key(agenda.STATE)))):
            return {**ahead, "items": list(ahead.get("items") or ())}
        return agenda.load(self._store)

    def _hold_wants_ahead(self) -> None:
        """LOOPHOLD (decision 216): on the prefetch's worker thread, before the
        tick, the mull's held wants (`inner_life.held_wants`) are worked out and
        kept for the tick's `_mull_candidates`, which takes them once. Live, its
        day want (`goals.day_want` <- `risen_interest` <- `_carried`, every risen
        interest's subject matched against every open goal's) held the loop up
        to 405 ms inside the tick. Never raises: on a failure the tick works
        them out itself, as before."""
        self._held_ahead = None
        try:
            from ..mind_loop.inner_life import held_wants

            self._held_ahead = held_wants(self._store, self._moment._wall())
        except Exception:  # noqa: BLE001 - the tick's own call will say
            log.warning("moment: the held wants could not be worked out ahead of "
                        "the tick", exc_info=True)

    def _fold_engagement(self) -> list[dict[str, Any]]:
        """BRIEF 632: his new turns, its own lines, 628's judgements, the mute
        and rest into `mind.engagement`, OFF THE LOOP (the prefetch's worker
        thread, before the tick). Each move a ledger row. Never raises."""
        try:
            from mind.interests import live_session

            from mind import engagement as engagement_mod

            state = self._moment.engagement
            if state is None:
                state = engagement_mod.load(self._store)
                self._moment.engagement = state
            muted, _unmuted = self._mute_reading()
            return engagement_mod.fold(
                self._store, state, now=self._moment._wall(), session=live_session(),
                muted=bool(muted), resting=self._moment.quiet())
        except Exception:  # noqa: BLE001 - the level never costs a tick
            log.warning("moment: the engagement fold failed", exc_info=True)
            return []

    async def _perform(self, decision: dict[str, Any], *,
                       reaction: bool = False) -> dict[str, Any]:
        """One decision through E3.1's `perform`, which is the ONE performer.

        The knobs it needs are read HERE from the live config rather than captured at
        construction, because a knob read in one place and acted on in another is how
        `BRAIN_PREFIX_BLOCK` came to be pinned for an engine that had changed. The
        speech knob is the only one that gates rungs 4 and 5; with it off `perform`
        records `speech_off` and this path's live effect is rungs 0 to 3.
        """
        import asyncio

        self.performed += 1
        #: 228 STEP 1b: THE ROBOT'S OWN UTTERANCE OPENS THE REPLY WINDOW.
        #: `step_robot_spoke` had no production caller, so `spoke_at` was
        #: stamped only by the voice path -- the 20 s window existed for
        #: replies the robot made to being spoken to and not for the remarks
        #: it started, which are exactly the ones step 4 means to wait after.
        #:
        #: **BRIEF 385: AFTER THE AWAIT, ON WHAT WAS SAID.** From 228 to 385
        #: this stamp ran BEFORE `perform`, on the decision's rung, and so a
        #: decision that said nothing opened a 95 s `remark` window: a refused
        #: one (`act` false still reaches here), a remark whose reply came back
        #: as a glance (`instead`, `overlong`), a `stay_silent`, a mull, and a
        #: remark to an empty room -- 26 of the 33 flag windows of 11-06/07.
        #: `perform` returns at the words run's TERMINAL, before the first PCM
        #: (0.41 to 0.59 s later, task 75 Part B), so the stamp still precedes
        #: the audio and `step_speech_ended` re-stamps the base as before. What
        #: is given up is a turn of his DURING the words run, before a word
        #: exists: it is judged against CLOSED, which is right -- there was
        #: nothing yet to reply to.
        #: BRIEF 693 (b), PLANNING'S RULING: THE LOOP DOES NOT WAIT FOR THE
        #: AUDIO. The words job follows a line's audio to its end (`l4.
        #: follow_audio`) and calls `voiced` at the run's FINAL, before the
        #: first PCM. There the reply window opens (as it did when perform
        #: returned at the FINAL, so a turn of his over the line is not judged
        #: against CLOSED) and this method RETURNS: the rest of perform -- the
        #: follow, then the outcome's bookkeeping (charged or not, raised or
        #: not, the want kept) and the gate's settle below -- runs on in its own
        #: task (`_settling`), so the loop ticks on through the audio (glances,
        #: the gaze, pressure, an arrival's reactions); the speaking gates stop
        #: anything else being said meanwhile. Cancelled at shutdown
        #: (`aclose`); the follow settles on the speech outcome alone, his onset
        #: only marking it (`l4.on_onset`).
        voiced_at = asyncio.Event()
        #: BRIEF 693b: an afterthought's follow-up waiting at the submit for
        #: the robot's own audio to end (`submit`'s `wait_s`): the loop does
        #: not wait with it, and the reply window opens only when it is voiced.
        floor_at = asyncio.Event()

        def voiced(text: str) -> None:
            if not voiced_at.is_set():
                voiced_at.set()
                self._note_spoke(decision, {"performed": True, "words": {"text": text}})

        task = asyncio.ensure_future(self._perform_to_end(decision, voiced, voiced_at,
                                                          floor_at.set, reaction=reaction))
        waiting = asyncio.ensure_future(voiced_at.wait())
        holding = asyncio.ensure_future(floor_at.wait())
        try:
            await asyncio.wait([task, waiting, holding], return_when=asyncio.FIRST_COMPLETED)
        except asyncio.CancelledError:
            task.cancel()
            raise
        finally:
            waiting.cancel()
            holding.cancel()
        if task.done():
            return task.result()
        settling = getattr(self, "_settling", None)
        if settling is None:
            settling = self._settling = set()
        settling.add(task)
        task.add_done_callback(settling.discard)
        task.add_done_callback(_settled_log)
        return {"performed": True, "reason": "", "rung": decision.get("rung"),
                "settling": True}

    async def _perform_to_end(self, decision: dict[str, Any], voiced: Any,
                              voiced_at: Any, waiting: Any = None, *,
                              reaction: bool = False) -> dict[str, Any]:
        """BRIEF 693 (b): perform, then what follows it, on its own task once
        the line is voiced (`_perform`). Its result is perform's.

        BRIEF 756: `reaction` is `social.react`'s act on his own words while he
        speaks: in conversation by definition, no beeps, not speaking, and no
        warm of his prefix awaited first (it answers him now)."""
        import asyncio

        from . import perform as perform_mod

        result = None
        try:
            result = await perform_mod.perform(
                decision, store=self._store, engine=self._engine,
                answerer=self._answerer, speech_enabled=self._speech_enabled(),
                rest_factor=self._moment.rest_factor(),
                #: TASK 171 / DECISION 69: the ONE predicate, read at the occasion
                #: and threaded from here -- the single site that computes it for
                #: the whole act path, exactly as `in_conversation` is threaded
                #: (`perform.py`'s own "one funnel" reasoning).
                #: BRIEF 459: the QUIET predicate rides this parameter, so the
                #: act and social submit shut from the first heavy blink.
                asleep=self._moment.quiet(), hold=self._hold,
                tts_ok=self._tts_ok, opening=decision.get("opening"),
                decider=self._decider,
                #: The act row's openness band. Read from the moment HERE because the
                #: decision does not carry one -- `rows_act` read a key that has never
                #: existed on a gate decision, so every remark row carried `""` (2,274
                #: of 2,274 on gx10-1's store). `bid.initiate` has always read the same
                #: attribute for rungs 0 to 3, which is why those rows were right.
                openness=self._moment.openness,
                #: TASK 202: rung 6's performer, resolved at the act by `perform`.
                muller=self._muller,
                #: BRIEF 665: the bid goes out when this warm has finished.
                #: Through `getattr`: a task assembled without `__init__` (the
                #: social tests' doubles) has no binding and waits for nothing.
                restore=None if reaction else getattr(self, "_restore", None),
                #: TASK 164. The read is the LAST TICK'S, taken microseconds ago by
                #: `_run`'s own await, and it is the freshest reading that exists:
                #: the scene row is only re-read on the next tick, so there is no
                #: newer answer to prefer.
                in_conversation=True if reaction else self._in_conversation,
                beeps=not reaction, speaking=False,
                #: TASK 316: THE LAST TICK'S ROSTER, for the ritual claim. The read
                #: is the same one `in_conversation` above travels on and is the
                #: freshest that exists: the scene row is only re-read on the next
                #: tick, so there is no newer answer to prefer.
                present=self._present_keys,
                voiced=voiced, waiting=waiting,
                now=self._moment._wall())
        finally:
            #: BRIEF 690 (2)-(4): the want is no longer in flight; nothing
            #: heard (not by the model's choice) takes back the episode's
            #: charge and keeps the want for the next opening.
            self._words_settled(decision, result)
        if not voiced_at.is_set():
            self._note_spoke(decision, result)
        #: BRIEF 521: the attention spend reads the store, and this runs after
        #: the tick, outside the read-ahead's `serving()`: a worker thread.
        await asyncio.to_thread(self._note_attention, decision, result)
        return result

    async def aclose(self) -> None:
        """BRIEF 693 (b): cancel every perform still following its line's
        audio and wait for each to finish. Always returns."""
        import asyncio
        import contextlib

        tasks = [t for t in (getattr(self, "_settling", None) or ()) if not t.done()]
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    def _words_settled(self, decision: Mapping[str, Any],
                       result: Mapping[str, Any] | None) -> None:
        """BRIEF 690: tell the gate a spoken decision's perform returned, and
        whether anything was heard (`perform`'s `heard`; a perform that
        returned before the words, or raised, heard nothing). Never raises."""
        if not decision.get("act") or int(decision.get("rung") or 0) not in (
                rows.RUNG_WORDS, rows.RUNG_OPEN):
            return
        gate = getattr(self, "_gate", None)
        done = getattr(gate, "words_done", None)
        if not callable(done):
            return
        got = result if isinstance(result, Mapping) else {}
        heard = bool(got.get("heard")) if "heard" in got else bool(got.get("performed"))
        try:
            done(decision, heard=heard)
        except Exception:  # noqa: BLE001 - the gate's bookkeeping never costs an act
            log.warning("moment: the words outcome was not settled", exc_info=True)

    def _note_attention(self, decision: Mapping[str, Any],
                        result: Mapping[str, Any] | None) -> str:
        """BRIEF 458 (2) and (5): a PERFORMED act on an attention candidate, or
        on a connect's agenda item, spends its target and arms the let-pass
        check (`mind.attention.note_act`). Nothing for any other act, nothing
        for one that was not performed. Never raises."""
        if not (result or {}).get("performed"):
            return ""
        source = str(decision.get("source") or "")
        origin = str(decision.get("origin") or "")
        if source != "attention" and origin != "connect":
            return ""
        try:
            from mind import attention

            return attention.note_act(
                self._store, now=self._moment._wall(),
                target=str(decision.get("attention_target") or ""),
                agenda_id=str(decision.get("agenda_id") or "") if origin == "connect" else "",
                origin=source if source == "attention" else origin,
                session_id=self._attention_session(),
                #: BRIEF 571 (a): room speech answers only a spoken rung.
                spoken=int(decision.get("rung") or 0) in (rows.RUNG_WORDS, rows.RUNG_OPEN))
        except Exception:  # noqa: BLE001 - accounting never costs an act
            log.warning("moment: the attention spend failed", exc_info=True)
            return ""

    def _attention_session(self) -> str:
        """The robot's session, which his reply must land on (cooling's rule)."""
        return str(getattr(self._answerer, "_session_id", "") or "")

    def _note_spoke(self, decision: Mapping[str, Any],
                    result: Mapping[str, Any] | None = None) -> None:
        """Tell the addressing state machine what the robot's act SAID.

        The person is the decision's `who` (520; it read `target`, which no
        decision carries), which is the roster key the act is aimed at; None
        for an act aimed at the room, which
        `step_robot_spoke` takes -- an OPENING with no `who` is the robot
        talking to nobody in particular and the window is still the window.

        **BRIEF 385: A WINDOW OPENS ONLY ON WORDS THAT WERE SAID.** `result`
        is `perform`'s return. A `remark` window opens for a spoken rung
        (`rows.WINDOW_SPOKEN_RUNGS`) whose words job delivered a non-empty
        line to a room with somebody in it; everything else steps nothing
        and is counted by why (`rows.WINDOW_NONE_REASONS`): a refused
        decision, a wordless bid (359), a spoken rung that said nothing, a
        rung that is not speech, an empty room. None for `result` is "nothing
        was said", never "assume it was".

        **BRIEF 394: A SPOKEN ACT'S WINDOW IS AIMED AT THE PERSON IT WAS FOR.**
        When a window opens, `who` is the item's person (the decision's
        `who`), else the one known person on the act's roster, else the
        known person there its LOOK names, else None -- `_window_who`. A None
        `who` is still decision 138's opening aimed at nobody.

        Never raises: a missed stamp costs a reply window, never an act.
        """
        if self._note_robot_spoke is None:
            return
        try:
            #: **BRIEF 520: `who`, THE DECISION'S OWN KEY.** This read
            #: `target`, which is the CANDIDATE's attribute and a key no
            #: decision carries (`_decide` builds `{"who": who, ...}`), so the
            #: item's person never reached a window: `who_source: item` on 0
            #: of 31 remark rows on gx10-1 since 394, and at 05:25:17Z on
            #: 2026-11-17 "Who's Allison?" to `id:Ryan` opened on nobody and
            #: his answer was ruled `no_who`.
            who = decision.get("who")
            who = str(who) if isinstance(who, str) and who else None
            none = self._no_window_reason(decision, result)
            if none == rows.WINDOW_NONE_BID:
                #: **359 / DECISION 138: A WORDLESS BID OPENS NO WINDOW.** The
                #: producer counts `bid_no_window` and steps nothing.
                self._note_robot_spoke(who, bid=True)
            elif none is not None:
                self._note_robot_spoke(who, none=none)
            else:
                who, source = self._window_who(who, result)
                self._note_robot_spoke(who, who_source=source)
        except Exception:  # noqa: BLE001 - one failed stamp is not a dead task
            log.warning("moment: the robot's utterance was not noted", exc_info=True)

    def _window_who(self, target: str | None,
                    result: Mapping[str, Any] | None) -> tuple[str | None, str]:
        """BRIEF 394: the person a spoken act's window is aimed at, and how.

        1. the item's person: the decision's `who` (520);
        2. else the ONE known person (`id:` roster key) on `_present_keys`,
           the roster this act was decided on -- at 17:26Z on 2026-11-07 the
           want-less remark had no target, he was the one known face, and
           his reply was refused `no_who`;
        3. else the known person on that roster the words' first
           `[LOOK:<name>]` names (case-insensitive on the name after `id:`).
           Matched against a key that is THERE and never minted from the tag
           (task 142's "inventing `id:` + slug" rule), so a LOOK at somebody
           not present, or with no known person present, names nobody;
        4. else None, `none`: decision 138 then refuses a reply as written.
        """
        if target is not None:
            return target, rows.WHO_SOURCE_ITEM
        present = getattr(self, "_present_keys", None)
        known = [k for k in (present if isinstance(present, list) else ())
                 if isinstance(k, str) and k.startswith("id:") and len(k) > 3]
        if len(known) == 1:
            return known[0], rows.WHO_SOURCE_KNOWN_PRESENT
        words = (result or {}).get("words")
        text = str((words or {}).get("text") or "") if isinstance(words, Mapping) else ""
        if known and text:
            from ..body.look import LOOK_LABEL
            from ..context.emotion_tags import parse_tags

            #: The one parser for the tag grammar, as `LookAtTap` reads it.
            ref = next((t.param for t in parse_tags(text)[1]
                        if t.label == LOOK_LABEL and t.param), None)
            if ref:
                named = [k for k in known if k[3:].strip().lower() == ref.strip().lower()]
                if len(named) == 1:
                    return named[0], rows.WHO_SOURCE_LOOK
        return None, rows.WHO_SOURCE_NONE

    def _no_window_reason(self, decision: Mapping[str, Any],
                          result: Mapping[str, Any] | None) -> str | None:
        """BRIEF 385: why this act opens NO window, or None when it opens one.

        In order: the gate refused it; it is a wordless bid (rungs 0 to 3,
        359's rule); it is not a spoken rung (the mull, no rung); its words
        were not delivered or were empty (`perform`'s `performed` and the
        words job's `text`); nobody was on the last tick's roster. The roster
        is `_present_keys`, the reading `perform` itself is handed, set by
        the tick that made the decision; an object with no such reading is
        not read as an empty room.
        """
        if not decision.get("act"):
            return rows.WINDOW_NONE_REFUSED
        rung = decision.get("rung")
        if not isinstance(rung, int) or isinstance(rung, bool):
            return rows.WINDOW_NONE_WORDLESS
        if rows.RUNG_GLANCE <= rung <= rows.RUNG_VALENCE:
            return rows.WINDOW_NONE_BID
        if rung not in rows.WINDOW_SPOKEN_RUNGS:
            return rows.WINDOW_NONE_WORDLESS
        words = (result or {}).get("words")
        text = str((words or {}).get("text") or "") if isinstance(words, Mapping) else ""
        if not (result or {}).get("performed") or not text.strip():
            return rows.WINDOW_NONE_UNDELIVERED
        present = getattr(self, "_present_keys", None)
        if isinstance(present, list) and not present:
            return rows.WINDOW_NONE_EMPTY_ROOM
        return None

    def bind_addressing(self, *, tick: Any = None, robot_spoke: Any = None) -> None:
        """228 step 1b: wire the two addressing producers this task drives.

        A METHOD SO A TEST CAN DRIVE IT, which is task 143 item 1's whole
        story and the reason `_bind_social_speech` and `_bind_social_mull`
        are methods: a bind buried in the lifespan is asserted by nobody,
        and an unwired producer reads exactly like a state machine that had
        nothing to close.
        """
        if tick is not None:
            self._note_addressing_tick = tick
        if robot_spoke is not None:
            self._note_robot_spoke = robot_spoke

    def _tick_addressing(self, *, present: list[str], scene: Mapping[str, Any]) -> None:
        """Hand this tick's room to the addressing state machine. 228 step 1b.

        **THE TIMEOUTS HAVE NO OTHER PRODUCER.** `step_tick` is where the
        mute close, the departure close, the silence window and the decay
        close live, and until this call it was reached by tests alone.

        `best_f` is the moment's OWN figure, taken from the tick that just
        ran (`Moment.tick` stashes `_best_f` at the read `best_focus` made)
        and read through `best_f_reading`, which is None when no present key
        held a level -- 260's "absent is not zero", and the reason the decay
        arm's own "an absent reading is not a low one" was unreachable until
        now. `follow_f` is `rows.FOCUS_FOLLOW_F` passed IN -- `step_tick`'s
        docstring requires both to be arguments so that `addressing.py`
        holds no fourth spelling of rules 5's ladder, and passing them from
        here is what honours it.

        **AN UNREADABLE MUTE IS NOT A MUTE.** `scene["muted"]` is three-state
        -- True, False, or None when the row could not be read -- and None
        becomes False here, which means "do not close". That is the
        direction every failure in this layer takes (RYAN-DECISIONS 98's
        reasoning: the failure that leaves the robot listening is the one he
        can correct by saying something), and it is written down because a
        bare `bool(...)` over a three-state field is otherwise an absence
        silently read as a value.

        Never raises: a close that does not happen must not cost the tick.
        """
        if self._note_addressing_tick is None:
            return
        try:
            self._note_addressing_tick(
                present=bool(present),
                muted=bool(scene.get("muted")),
                best_f=self._moment.best_f_reading(),
                follow_f=rows.FOCUS_FOLLOW_F,
            )
        except Exception:  # noqa: BLE001 - the task outlives one bad tick
            log.warning("moment: the addressing tick failed", exc_info=True)

    def _speech_enabled(self) -> bool:
        """`BRAIN_SOCIAL_SPEECH`, read LIVE through the callable the app gives it.

        A CALLABLE and not a captured bool: the app reads its config once at start-up,
        but a knob consulted at the moment of use cannot be stale, and this path's one
        irreversible act -- speaking to Ryan -- is the last place to act on a value
        somebody set an hour ago. With nothing injected it is False, so a process that
        did not wire the knob cannot speak.
        """
        if self._speech is None:
            return False
        try:
            return bool(self._speech())
        except Exception:  # noqa: BLE001 - an unreadable knob is an off knob
            log.warning("moment: the speech knob could not be read", exc_info=True)
            return False

    def _scene(self) -> dict[str, Any]:
        try:
            stored = self._store.get("state", rows.SCENE_STATE)
        except Exception:  # noqa: BLE001
            log.warning("moment: scene read failed", exc_info=True)
            return {}
        payload = (stored or {}).get("json")
        return payload if isinstance(payload, dict) else {}

    def _answer_new_openings(self, *, speaking: bool, in_conversation: bool = False
                            ) -> tuple[list[tuple[int, dict[str, Any]]], set[str]]:
        """Every `social.opening` row since the last tick, answered once.

        **RETURNS WHAT IT SAW** (task 139): the openings with their row ids, and the
        people whose opening was ANSWERED. The initiate path needs both and must not
        re-read the rows -- this method advances `_seen_opening_id`, so a second
        reader after it would find nothing and silently never initiate. One reader,
        one cursor, and the answer path keeps its place as the first.

        BY ROW ID AND NOT BY TIME, so a row written while this was mid-tick is
        answered on the next one rather than missed or answered twice -- the
        `last seen id` form, because a timestamp cutoff on rows this module did
        not write is a race with the writer's clock.
        """
        try:
            found = self._store.query(*OPENINGS_READ[0], **OPENINGS_READ[1])
        except Exception:  # noqa: BLE001
            log.warning("moment: opening read failed", exc_info=True)
            return [], set()
        fresh = []
        for stored in found:
            row_id = stored.get("id")
            payload = stored.get("json") or {}
            if not isinstance(row_id, int) or row_id <= self._seen_opening_id:
                continue
            if payload.get("event") == rows.OPENING:
                fresh.append((row_id, payload))
        if found:
            highest = max((s.get("id") or 0) for s in found)
            self._seen_opening_id = max(self._seen_opening_id, int(highest))
        seen: list[tuple[int, dict[str, Any]]] = []
        answered: set[str] = set()
        for row_id, opening in sorted(fresh):
            seen.append((row_id, opening))
            if self._answerer.answer(
                    opening, speaking=speaking,
                    in_conversation=in_conversation) is not None:
                self.answered += 1
                who = opening.get("who")
                if isinstance(who, str):
                    answered.add(who)
        return seen, answered

    def _scene_arming(self) -> dict[str, Any] | None:
        """The inner life's live `armed[scene_change]`, read and never written."""
        from mind.common import read_state as _read

        from ..mind_loop.inner_life import STATE as IV_STATE
        from ..mind_loop.inner_life import TRIGGER_SCENE, _scene_arming_live

        try:
            armed = (_read(self._store, IV_STATE) or {}).get("armed") or {}
        except Exception:  # noqa: BLE001 - a reading never costs the tick
            log.warning("moment: the inner life's cursor could not be read",
                        exc_info=True)
            return None
        value = armed.get(TRIGGER_SCENE) if isinstance(armed, dict) else None
        moment = getattr(self, "_moment", None)
        now = moment._wall() if moment is not None else time.time()
        return value if _scene_arming_live(value, now) else None

    def _live_scene_arming_id(self) -> int:
        arming = self._scene_arming()
        return int(arming["ledger_id"]) if arming else 0

    def _glance_at_scene_arming(self, *, speaking: bool) -> dict[str, Any] | None:
        """BRIEF 452 (3): ONE wordless glance per scene arming below the band.

        An arming AT or above `IMMEDIATE_BAND` on both scores is the inner
        life's immediate reaction (382) and is left to it; below, the speech
        band takes nothing, so the social decider answers it with a glance
        toward its source (the arming's actor, as the roster keys a name),
        through the Answerer's own doors and per-who refractory. The arming is
        taken up whether or not the glance is refused, so one arming is never
        looked at twice; the inner life's cursor and its day's cap are not
        touched.
        """
        from ..mind_loop.inner_life import IMMEDIATE_BAND
        from ..row_keys import KEY_RUNG_PREFIXES

        arming = self._scene_arming()
        if not arming or int(arming["ledger_id"]) <= self._seen_arming_id:
            return None
        self._seen_arming_id = int(arming["ledger_id"])
        novelty, salience = arming.get("novelty"), arming.get("salience")
        if isinstance(novelty, (int, float)) and isinstance(salience, (int, float)) \
                and float(novelty) >= IMMEDIATE_BAND[0] and float(salience) >= IMMEDIATE_BAND[1]:
            return None
        actor = str(arming.get("actor") or "").strip()
        who = None
        if actor:
            who = actor if actor.startswith(KEY_RUNG_PREFIXES) \
                else f"{rows.ID_RUNG_PREFIX}{actor}"
        return self._answerer.scene_glance(arming, who=who, speaking=speaking)

    def _scrobbles(self, *, limit: int = SCROBBLES_LIMIT) -> list[tuple[int, dict[str, Any]]]:
        """The newest `scrobble` ledger rows (`mind.music.scrobble`), oldest first."""
        from mind import music

        try:
            found = self._store.query("ledger", where={"source": music.LEDGER_SOURCE},
                                      order="id desc", limit=limit)
        except Exception:  # noqa: BLE001 - a reading never costs the tick
            log.warning("moment: the scrobble read failed", exc_info=True)
            return []
        out = [(int(r["id"]), r.get("json") or {}) for r in found
               if isinstance(r.get("id"), int)
               and (r.get("json") or {}).get("event") == "scrobble"]
        return sorted(out, key=lambda pair: pair[0])

    @staticmethod
    def _track_key(row: Mapping[str, Any]) -> tuple[str, str]:
        """`music.is_change`'s identity of a track: title and artist."""
        return (str(row.get("title") or "").strip().lower(),
                str(row.get("artist") or "").strip().lower())

    def _newest_scrobble(self) -> tuple[int, tuple[str, str] | None]:
        got = self._scrobbles(limit=1)
        if not got:
            return 0, None
        row_id, row = got[-1]
        return row_id, self._track_key(row)

    def _emote_at_track_start(self, *, speaking: bool,
                              in_conversation: bool = False) -> dict[str, Any] | None:
        """BRIEF 452 RULING (8): one emotion per track start while he is present.

        A NEW track is a scrobble past the cursor whose title and artist differ
        from the last one answered (`music.is_change`'s identity), so a track
        logged twice is one start. Nobody named present: taken up, not answered.
        """
        acted = None
        for row_id, row in self._scrobbles():
            if row_id <= self._seen_scrobble_id:
                continue
            self._seen_scrobble_id = row_id
            track = self._track_key(row)
            if not track[0] or track == self._last_track:
                continue
            self._last_track = track
            named = [w for w in self._present_keys
                     if isinstance(w, str) and w.startswith(rows.ID_RUNG_PREFIX)]
            if not named:
                continue
            acted = self._answerer.music_start(
                row, who=named[0] if len(named) == 1 else None, ledger_id=row_id,
                speaking=speaking, in_conversation=in_conversation) or acted
        return acted

    def _hold_head(self, conversation: dict[str, Any], present: list[str]) -> bool:
        """**A CONVERSATION HOLDS THE HEAD.** Task 146 item 1. True when held.

        RYAN, 2026-10-06 03:3xZ (RYAN-DECISIONS 46), verbatim: *"regardless of
        any bug in the intended logic my original direction was that the robot
        should track me and do nothing else whenever there is active
        conversation, only after periods of idle should it start looking
        around"*, softened in the same breath to *"I would soften that language
        from being a hard rule but it's the expected behavior essentially"*.

        **ONE READING, COMPOSED FROM THE TWO HALVES THAT ALREADY EXIST, and no
        new source of truth and no new knob** (RYAN-DECISIONS 41):

          WHETHER  `conversation.state != CONVERSATION_IDLE` -- the scene's own
                   `conversation_block`, the same reading `_raise_focus` fires
                   on, so the hold and the level cannot disagree about whether
                   anyone is talking;
          WHOM     `best_focus(present)` -- the same call `Moment.tick` makes
                   one line later to choose `Follow`'s target, so the hold
                   holds exactly who the policy follows.

        **THE THREE CLAUSES, and the middle one is the idle period:**

          ARM      an active conversation and a person to hold onto. A hold is
                   never armed without a conversation: a person merely PRESENT,
                   or one who has looked twice, is not somebody the robot is
                   talking with, and Ryan's sentence is about conversation.
          SUSTAIN  the hold is already in force on this same person and their
                   level has not fallen out of the trailing band. **This is
                   what carries the hold through the idle period**, and it is
                   why there is no second mechanism and no timer: the expiry is
                   `hold_window_s`, so the head is let go of at the instant
                   `render` stops returning `Follow` for them -- 814 s from a
                   level of 1.0, derived (see `hold_window_s`).
          RELEASE  anything else: nobody present to hold onto, or the level has
                   decayed into `FOCUS_BAND_SILENT`. Explicit and idempotent,
                   because the social layer can know the hold is over before the
                   clock does -- a person who left the roster has no level to
                   wait out, and holding the head on an empty chair for 814 s is
                   not what he asked for.

        **WHY THE EXPIRY IS PUSHED DOWN AND NOT A TTL.** This task is
        hook-driven (`hook`, fired only when `social.scene` CHANGES), so there
        is no tick period to size a TTL against. The relay holds an expiry it
        did not compute and compares it to its clock; every band, edge and
        vocabulary stays in `social/`, which is the direction the cycle allows
        (`_raise_focus`'s docstring has the whole argument).

        **WHAT THIS DOES NOT HOLD, said plainly because the census is what cost
        the most on 2026-10-06:** the emotion specs' head pulls. They are
        applied on the Pi, below the brain, through `motion/bus.pull` as
        competing WEIGHTED pulls on the same channel (`happy`'s chin-up carries
        weight 2.0 and the comment "to dominate gaze tracking"), and they do not
        pass through `set_policy` at all. Every brain-side writer behaved
        correctly through the fifteen minutes Ryan was complaining about and the
        head still left his face. That is brief 146 item 3, it is gated on 145
        section 5a's commanded-goal instrument, and it is NOT in this slice.
        """
        relay = getattr(self._moment, "_relay", None)
        if relay is None or not hasattr(relay, "hold_head"):
            return False
        now = self._clock()
        who, level = self._moment.best_focus(present, now)
        active = str(conversation.get("state") or "") != rows.CONVERSATION_IDLE
        #: BRIEF 378: AND THE CONVERSATION FLAG. The scene's state is MOMENTARY
        #: (speaking, a run in flight, mic onset) and goes idle in every pause
        #: between his turns while the addressing gate is still OPEN; armed on
        #: it alone the hold was in force 262 ticks of 8,037. The flag arms it
        #: and keeps it through his level's decay, for as long as it is open.
        #: BRIEF 385: THE FLAG IS READ IN THREE STATES. CLOSED releases (one
        #: row, at the close) and never arms; OPEN arms once and holds to the
        #: close, through his level's decay and a tick with nobody on the
        #: roster; "cannot say" (the gate not enforcing) is 146's rule below.
        reading_of = getattr(relay, "conversation_reading", None)
        flag_read = getattr(relay, "conversation_flag", None)
        try:
            if callable(reading_of):
                reading = reading_of()
            elif callable(flag_read):
                reading = True if flag_read() else None
            else:
                reading = None
        except Exception:  # noqa: BLE001 - the head never costs a tick
            reading = None
        flag = reading is True
        armed = getattr(relay, "hold", None)
        if reading is False or (flag and who is None):
            if flag:
                #: Open with nobody on this tick's roster: the window keeps
                #: its hold (the departure close is what ends it).
                return bool(armed is not None and armed.who is not None)
            try:
                relay.release_head(now=now)
            except Exception:  # noqa: BLE001 - the head never costs a tick
                log.warning("moment: releasing the head failed", exc_info=True)
                return False
            self.hold_releases += 1
            return False
        in_force = bool(armed is not None and armed.in_force(now)
                        and armed.who == who)
        if who is None or (band(level) == rows.FOCUS_BAND_SILENT and not flag) \
                or not (active or in_force or flag):
            try:
                relay.release_head(now=now)
            except Exception:  # noqa: BLE001 - the head never costs a tick
                log.warning("moment: releasing the head failed", exc_info=True)
                return False
            self.hold_releases += 1
            return False
        try:
            fresh = relay.hold_head(who=who, until=now + hold_window_s(level),
                                    now=now)
        except Exception:  # noqa: BLE001 - the head never costs a tick
            log.warning("moment: holding the head failed", exc_info=True)
            return False
        self.hold_ticks += 1
        if fresh:
            self.hold_episodes += 1
        return True

    def _raise_focus(self, conversation: dict[str, Any], present: list[str], *,
                     people: list[dict[str, Any]] | None = None) -> int:
        """**HIS TURN** raises focus to 1.0 on a person key. TASK 142 PART 0, 227 STEP 1.

        **AND A LOOK FROM THE PERSON RAISES IT BY `look_credit(held_s)`** (142 Part 2,
        RYAN-DECISIONS 43's "noticing attention from a person (looking at the robot)";
        the amount became a ramp on the HELD duration in task 227 and was a flat
        `FOCUS_LOOK` 0.2 per EPISODE EDGE before that). Read from the scene's own
        `attentive` / `attentive_since` pair and from nothing else, which is this task's
        own rule -- see `_raise_for_looks`. It is additive and never a gate, so a turn
        still dominates it: a turn SETS 1.0 where a full held look adds the follow band.

        **THE FAULT THIS CLOSES.** `Moment.note` is the only writer of the focus
        map and had NO PRODUCTION CALLER anywhere in `brain/src` or `mind/src`.
        Live on 2026-10-05, with him identified and present
        (`room_now.n_present=1`, `identity_states={"Ryan":"present"}`),
        `state.social.moment` read `focus=[]`, so `best_focus(present)` returned
        `(None, 0.0)`, `openness_for`'s `present and best_f >=
        rows.FOCUS_FOLLOW_F` was never true, Follow was never rendered, and all
        40 `social.gaze_policy` rows of a fifteen-minute stretch read `explore`
        and none `follow`. In his words: "the robot is in active conversation
        with me and still looking around all over the place."

        **THE TRIGGER IS THE SCENE'S OWN CONVERSATION READING, and that is a
        stated deviation from the brief's two named instants.** The brief says
        "his voice turn admitted; the robot's reply starting"; both of those live
        in `turn/`, which `social/` must not reach into -- `turn/states.py`'s
        `SOCIAL_SOURCE` comment records that `turn/` importing `social/` would be
        a cycle, and a hook from the engine into the social layer is a new
        coupling this task has no mandate to add. The scene already carries both
        instants, as the ONE reading the whole social layer shares
        (`scene.conversation_block`):

          `to_robot`  a run in flight on his session, or speech onset -- HIS
                      TURN, from the moment he starts speaking rather than from
                      the admission, which is earlier and therefore better.
          `speaking`  the robot's audio going out -- ITS REPLY.
          `idle`      neither, and nothing is raised.

        So "a turn by either party" is read off the row that exists to say so,
        and the moment and the scene cannot disagree about whether anyone is
        talking (`MomentTask`'s own rule: "IT READS THE SCENE AND NOTHING ELSE").
        The cost of reading a state rather than an edge is that the raise is
        SAMPLED at the scene's cadence instead of fired once -- which is why it
        raises on every tick the state holds, so a conversation keeps `F` pinned
        at 1.0 for its whole length and the decay starts when the talking stops.
        That is the design's own shape ("addressed or a reply SETS 1"), and
        `Moment.tick` writes on change, so a held level costs no rows.

        The REASON is the design's closed vocabulary, `rows.FOCUS_RAISED_*`, so a
        census can tell a level raised by his voice from one raised by the
        robot's reply.

        **AND SINCE TASK 227 THE TURN HAS TO BE HIS** (RYAN-DECISIONS 93: "only your
        turn resets focus (the robot's own greetings and remarks no longer do)"). The
        state alone could not say whose turn it was: `speaking` is a bare boolean about
        the robot's own audio, and `to_robot` is a run in flight on `rows.SCENE_SESSION`
        -- which a social remark and a presence greeting both produce, because both are
        submitted on that same session. `his_turn_live` is the whole discriminator and
        its docstring carries the argument and the two readings it is built from. A
        state the robot produced on its own is counted in `focus_not_his` and raises
        nothing, so the greeting at 21:30:17Z and the remark at 21:30:56Z that reset
        their own clock on him would now leave the level where his last turn left it.

        **THE REPLY ARM STAYS AND IT IS NOT AN EXCEPTION.** A reply carries NONE of his
        source at this call site, so it is admitted by HIS TURN being inside the scene's
        own conversation window and not by being a reply: `FOCUS_RAISED_REPLY` keeps its
        writer and the census keeps the distinction, and the robot speaking with no turn
        of his behind it is refused by the same clause that refuses `to_robot`.
        """
        raised = self._raise_for_looks(people or [], present)
        state = conversation.get("state")
        if state == rows.CONVERSATION_SPEAKING:
            reason = rows.FOCUS_RAISED_REPLY
        elif state == rows.CONVERSATION_TO_ROBOT:
            reason = rows.FOCUS_RAISED_ADDRESSED
        else:
            return raised
        if not his_turn_live(conversation):
            self.focus_not_his += 1
            return raised
        #: `resolved=()`: the roster resolves no diarizer tag to a person key and
        #: this module invents no join. `focus_keys`'s docstring has the whole
        #: argument and the arm the resolution lands in when one exists.
        keys = focus_keys(resolved=(), present=present)
        for who in keys:
            try:
                self._moment.note(who, reason)
            except Exception:  # noqa: BLE001 - a note never costs a tick
                log.warning("moment: raising focus for %r failed", reason,
                            exc_info=True)
                continue
            self.focus_raised += 1
        return raised + len(keys)

    def _raise_for_looks(self, people: list[dict[str, Any]],
                         present: list[str]) -> int:
        """A look is worth ITS HELD DURATION, per person. TASK 142 PART 2, 227 STEP 2.

        **THE EPISODE IS STILL A DROP IN `attentive_since`, OR ITS FIRST APPEARANCE, AND
        THE AMOUNT IS NO LONGER THE EDGE.** The scene publishes attention as a level with
        a duration beside it; the duration grows within an episode and resets when a new
        one begins (`scene.py`'s `_attentive_since`), so a decrease is a new episode and
        an increase is the same look still being held.

        Until 227 the edge was the whole input: one flat `FOCUS_LOOK` 0.2 per episode, so
        a 0.89 s flap of perception's flag earned what ten seconds of looking earned, and
        31 episodes in fifty minutes pinned `F` at 1.000 (RYAN-DECISIONS 93: "I've barely
        looked directly at it and it's done nothing at all except stare directly at me
        for 45 minutes"). Now each tick pays the DIFFERENCE between `look_credit(held)`
        and what this episode has already been credited:

          * a glance under `FOCUS_LOOK_FLOOR_S` pays EXACTLY ZERO, for ever, however
            often it repeats -- "a brief glance should barely register";
          * a hold accelerating toward `FOCUS_LOOK_FULL_S` pays the convex ramp, so the
            RATE rises with the hold -- "attentive should accelerate";
          * at saturation it stops: `credited` reaches `FOCUS_LOOK_FULL` and the episode
            pays nothing more however long it is held -- which is the bound that keeps a
            level read per tick from being the ramp-to-1.0 trap (task 135's family) this
            function's own edge rule was written to avoid.

        **TICK-RATE INDEPENDENT BY CONSTRUCTION**, because the credit is a TOTAL on the
        hold and not a rate per tick: halve the loop period and the same held look leaves
        the same level. A per-tick amount would have made the loop period a focus knob.

        A PERSON WHO IS NOT PRESENT IS NOT LOOKED AT: the key must be in `present`, so a
        stale scene row cannot raise the level of somebody who has gone. And
        `attentive_since` of `None` means "the scene did not say", which is not zero
        seconds and is not a hold -- it is skipped rather than guessed, the
        null-is-not-zero rule the scene's own builder states for `absence_before_s`.
        `looks_raised` counts the TICKS THAT PAID, so it no longer equals the episode
        count: `/health`'s `looks_raised` 0 with people attentive still means the input
        is dead, and the pair to read it against is now the ramp's own arithmetic.
        """
        raised = 0
        for person in people:
            who = person.get("who")
            if not isinstance(who, str) or who not in present:
                continue
            if not person.get("attentive"):
                #: The episode is over, so the next one starts from zero credit.
                #: Forgetting the stamp here is what makes look, away, look TWO
                #: episodes rather than one held look.
                self._attentive_seen.pop(who, None)
                continue
            since = person.get("attentive_since")
            if since is None:
                continue
            try:
                since = float(since)
            except (TypeError, ValueError):
                continue
            seen = self._attentive_seen.get(who)
            #: A DROP (or a first appearance) is a new episode, so the credit starts
            #: again; an increase is the same look and keeps what it has been paid.
            credited = 0.0 if seen is None or since < seen[0] else seen[1]
            owed = look_credit(since) - credited
            if owed <= 0.0:
                self._attentive_seen[who] = (since, credited)
                continue
            try:
                self._moment.note(who, rows.FOCUS_RAISED_LOOK, amount=owed)
            except Exception:  # noqa: BLE001 - a note never costs a tick
                log.warning("moment: raising focus for a look failed", exc_info=True)
                #: The cursor still moves to the new episode: a failed note that
                #: left `credited` behind would pay the same hold again next tick.
                self._attentive_seen[who] = (since, credited)
                continue
            self._attentive_seen[who] = (since, credited + owed)
            self.looks_raised += 1
            self.focus_raised += 1
            raised += 1
        return raised

    def _apply_migrations(self) -> int:
        """Every `person.key_migrated` row since the last tick, applied once.

        TASK 142 PART 0's second half. Perception re-keys him many times an hour
        and a focus level left under a retired key is the Part 0 fault one step
        later, so the level FOLLOWS the key: `Moment.migrate` moves it.

        **BOTH SUPERSEDED NAMES ON THE ROW ARE HONOURED, because perception
        writes two and they mean different things.** `retired_from` is written by
        `perception/room.py:_ledger_event` when the room's own redirect table
        rewrote this row's `key` (the brief names this one); `was_key` is the
        event's own field, the key the track migrated FROM
        (`perception/people.py:823`). Either can be the key a level sits under,
        both are read off the live rows (`event,at,key,identity,pid,was_key,
        retired_from`, 2026-10-05), and applying only one would leave the other's
        levels stranded.

        BY ROW ID, ASCENDING, so several migrations in one tick compose in the
        order perception made them (`anon:A -> anon:B -> id:Ryan` must carry the
        level the whole way, which it does not if they are applied backwards).

        The read is the indexed one (`ledger_source_event_id` on `(source,
        json_extract(json,'$.event'), id DESC)`, migration 0016) as raw SQL on
        a read connection (`store.read_sql`, brief 491), as `l4.used_this_hour`
        does, because `query`'s `where` cannot reach inside the json and a scan
        of every perception row would grow with the day.

        **AND ON A ROW CARRYING `retired_from` THE DIRECTION IS NOT IN THE ROW,
        SO THIS LOOP MOVES NOTHING** (gx10-1's measurement, 2026-10-13: 0 of 7
        `was_key='id:Ryan'` down-migrations that evening moved a level). The
        shape it cannot read:

            {"event": "person.key_migrated", "key": "id:Ryan",
             "retired_from": "anon:450ed9", "was_key": "id:Ryan"}

        `people.py:821` emits the event with `key` = the key migrated TO and
        `was_key` = the key migrated FROM, which is correct and is the case this
        loop was written for. `room.py:1278-1283` then CANONICALISES the row
        through the redirect table: where `_redirect(key) != key` it rewrites
        `key` to the redirect's target and stamps the event's own key as
        `retired_from`. A DEMOTION of `id:Ryan` down to `anon:450ed9` comes out
        of that rewrite reading like a promotion of `anon:450ed9` up to
        `id:Ryan`, and the two calls this loop then makes are both no-ops:
        `migrate("id:Ryan", "anon:450ed9")` finds nothing under a key the level
        was never on, and `migrate("id:Ryan", "id:Ryan")` takes the `key ==
        retired_from` early return.

        **WHAT IS NOT FIXED HERE, AND WHY.** Recovering the true direction wants
        `COALESCE(retired_from, key)` against `was_key` COMPARED BY RUNG, which
        is a rule about perception's key ladder living in perception, not a
        guess made by its reader; and on gx10-1's closed count of all 1,311
        migration rows 52.0 percent go DOWN (`tr: -> anon:` 466 UP, `anon: ->
        tr:` 429, `id: -> anon:` 252, `anon: -> anon:` 164 lateral) against a
        `people.py` docstring asserting an entity "only ever migrates up the
        list", so the ladder itself is not what this loop was written against.
        RYAN-DECISIONS 60 ("let's fix that bug instead of a workaround") puts
        the repair at the root, which is gx10-1's: `entity_key`'s top rung
        tests `track.status == STATUS_KNOWN and track.label` while `track.py`'s
        identity-linger clause sets those to `STATUS_UNCERTAIN, None` the
        instant the gallery vote lets go, so the key drops to `anon:<pid>` for a
        person perception can still name. A direction heuristic here would be
        the workaround he ruled against, and it would go on being wrong in a
        file nobody would think to re-read once the root is fixed.

        **WHAT IS TRUE OF THIS LOOP MEANWHILE:** it is correct, and does move
        levels, on every row the redirect table did NOT rewrite -- a row with no
        `retired_from`, which is the clean `tr: -> anon:` and `anon: -> id:`
        case the tests drive. The counters are what changed: `migrated` counts
        the MOVES, so the no-op above reads as `migration_rows` 7, `migrated` 0,
        `migrations_empty` 7 instead of as a confident `migrated` 14.
        """
        from ..row_keys import PERSON_KEY_MIGRATED
        from ..store.read_ahead import read_via

        try:
            if not self._migration_started:
                #: BRIEF 503: FIRST READ, AND IT NO LONGER ADOPTS THE OLDEST
                #: BATCH. It took `id > 0 ORDER BY id ASC LIMIT 64` and kept
                #: that batch's newest id, so every boot walked the store's
                #: whole history 64 rows a tick. It starts at the kept cursor,
                #: or (no cursor kept) `MIGRATIONS_STRANDED_SINCE`'s row, or
                #: the newest row (`presence.newest_id`'s reason). BRIEF 557:
                #: placed ahead of the tick on a worker thread
                #: (`_before_tick`); here only for a caller that ticks bare.
                self._start_migrations()
            #: BRIEF 557: kept here, on the loop, as before (a no-op unless
            #: the cursor moved since it was last kept).
            self._keep_migration_cursor()
            #: BRIEF 490 (3): through the tick's read-ahead, so it is taken
            #: off the loop before the tick when nothing has landed since.
            #: BRIEF 557: scoped to perception's rows, and held past the
            #: cursor (`_hold_migration_rows`) so it is taken from boot.
            found = read_via(self._store, _migration_rows, PERSON_KEY_MIGRATED,
                             self._seen_migration_id, tables=("ledger",),
                             sources=(rows.PERCEPTION_SOURCE,))
        except Exception:  # noqa: BLE001 - a reading never costs a tick
            log.warning("moment: the key migrations could not be read",
                        exc_info=True)
            return 0
        if not found:
            return 0
        import json as _json

        moved_before = self._moment.migrations_moved
        empty_before = self._moment.migrations_empty
        stale_before = self._moment.migrations_stale
        seen = 0
        first = int(found[0]["id"])
        for row in found:
            row_id, payload = row["id"], row["json"]
            self._seen_migration_id = max(self._seen_migration_id, int(row_id))
            try:
                body = _json.loads(payload) if isinstance(payload, str) else payload
            except (TypeError, ValueError):
                continue
            if not isinstance(body, dict):
                continue
            key = body.get("key")
            if not isinstance(key, str) or not key:
                continue
            seen += 1
            for name in ("retired_from", "was_key"):
                old = body.get(name)
                if isinstance(old, str) and old and old != key:
                    self._moment.migrate(key, old)
        moved = self._moment.migrations_moved - moved_before
        self.migration_rows += seen
        self.migrations_empty += self._moment.migrations_empty - empty_before
        self.migrations_stale += self._moment.migrations_stale - stale_before
        self.migrated += moved
        #: BRIEF 557: the next tick reads past the new cursor: held now, so
        #: the next prefetch takes it.
        self._hold_migration_rows()
        #: BRIEF 503: one line per drain that read rows (a few an hour), the
        #: line a landing counts: rows read, ids, and the three outcomes.
        log.info("moment: key migrations applied: %d row(s), ledger ids %d..%d "
                 "(moved %d, empty %d, stale %d)", len(found), first,
                 self._seen_migration_id, moved,
                 self._moment.migrations_empty - empty_before,
                 self._moment.migrations_stale - stale_before)
        self._keep_migration_cursor()
        return moved

    def _start_migrations(self) -> None:
        """BRIEF 503's start of the drain, once per process. BRIEF 557: its
        reads are taken on the worker thread ahead of the first tick
        (`_before_tick`); the cursor is kept by the tick."""
        from ..row_keys import PERSON_KEY_MIGRATED

        self._seen_migration_id, how = self._migration_start(PERSON_KEY_MIGRATED)
        self._migration_started = True
        log.info("moment: key migrations resume after ledger id %d (%s)",
                 self._seen_migration_id, how)

    def _hold_migration_rows(self) -> None:
        """BRIEF 557: hold the drain's read past the cursor as it stands."""
        from ..row_keys import PERSON_KEY_MIGRATED
        from ..store.read_ahead import hold

        hold(self._store, "moment.migrations", "read", _migration_rows,
             PERSON_KEY_MIGRATED, self._seen_migration_id, tables=("ledger",),
             sources=(rows.PERCEPTION_SOURCE,))

    def _migration_start(self, event: str) -> tuple[int, str]:
        """BRIEF 503: where the drain starts, and which rule said so."""
        kept = self._store.get("state", rows.MIGRATION_CURSOR_STATE)
        payload = (kept or {}).get("json")
        if isinstance(payload, dict) and isinstance(payload.get("id"), int):
            self._kept_migration_id = int(payload["id"])
            return self._kept_migration_id, "the kept cursor"
        before = _migration_newest(self._store, event, MIGRATIONS_STRANDED_SINCE)
        if before is not None:
            return before, f"no kept cursor: the newest row before {MIGRATIONS_STRANDED_SINCE}"
        return (_migration_newest(self._store, event, None) or 0,
                "no kept cursor: the newest row")

    def _keep_migration_cursor(self) -> None:
        """BRIEF 503: the cursor into `state`, when it has moved. Never raises:
        a cursor not kept is one a restart starts behind, which is safe."""
        if self._kept_migration_id == self._seen_migration_id:
            return
        try:
            self._store.set("state", rows.MIGRATION_CURSOR_STATE,
                            {"json": {"id": int(self._seen_migration_id),
                                      "ts": _iso(time.time())}}, writer=WRITER)
            self._kept_migration_id = self._seen_migration_id
        except Exception:  # noqa: BLE001 - a cursor never costs a tick
            log.warning("moment: the key migrations' cursor was not kept",
                        exc_info=True)

    def describe(self) -> dict[str, Any]:
        return {"notified": self.notified, "skipped": self.skipped,
                "ticks": self.ticks, "answered": self.answered,
                #: TASK 141 commit 2: `scored` 0 with `answered` above zero means the
                #: posteriors are not being fed, which is what was true on every box
                #: until this commit gave `Bid.score` a caller.
                "scored": self.scored,
                #: TASK 142 PART 0: `focus_raised` 0 with people present is the
                #: fault this part fixed, back again; `migrated` is the levels
                #: that followed a re-key -- the MOVES, since 2026-10-13, and
                #: read against `migration_rows` and `migrations_empty`, which
                #: are here so that this one cannot read as working on its own.
                "focus_raised": self.focus_raised, "migrated": self.migrated,
                "migration_rows": self.migration_rows,
                "migrations_empty": self.migrations_empty,
                "migrations_stale": self.migrations_stale,
                #: TASK 142 PART 2: which of RYAN-DECISIONS 43's inputs is doing the
                #: work. `looks_raised` 0 with people attentive is the look input
                #: broken, not a quiet room. **SINCE 227 IT COUNTS THE TICKS THAT
                #: PAID, NOT THE EPISODES**: a held look pays over several ticks of
                #: the ramp and a sub-floor glance pays on none, so it is no longer
                #: an episode count and a census that reads it as one over-counts
                #: the long looks and misses the short ones entirely. The episode
                #: rate lives on `person.attentive_flip`.
                "looks_raised": self.looks_raised,
                "thoughts_raised": self.thoughts_raised,
                #: TASK 227 STEP 1: the conversation states the robot produced on
                #: its own, refused. Read BESIDE `focus_raised`: this climbing with
                #: that flat is the robot no longer resetting its own clock on him;
                #: both flat while he talks is the raise gone.
                "focus_not_his": self.focus_not_his,
                #: TASK 146 ITEM 1. The pair is the reading: `held` 0 with
                #: `focus_raised` above zero is the hold never arming, and
                #: `hold_episodes` is how many conversations it has held across.
                #: **THE REFUSAL COUNTS ARE THE RELAY'S** (`/health`'s
                #: `body.gaze_relay.counters.hold_*`), with `hold_offers` as
                #: their denominator, because the relay is where the bound is
                #: and a second copy here would be a second thing to keep equal.
                "hold_ticks": self.hold_ticks,
                "hold_releases": self.hold_releases,
                "hold_episodes": self.hold_episodes,
                "detached": self._detached,
                "queued": (0 if self.queue is None else self.queue.qsize()),
                #: TASK 139: EVERY CANDIDATE SOURCE COUNTED BY ORIGIN, plus what the
                #: gate did with them. `/health` is where "the robot is not initiating"
                #: becomes answerable: `drained` empty means no faculty offered
                #: anything, `decided` above zero with `dropped` full means the gate is
                #: refusing, and `held` means it is waiting for a better moment. Three
                #: different silences that look identical from outside.
                "drained": dict(sorted(self.drained.items())),
                "decided": self.decided, "held": self.held,
                #: TASK 206: the FOURTH silence, and the one the three above
                #: could not express. `drained` empty with `declined` climbing is
                #: a robot that is asleep or talking, which reads identically to
                #: "no faculty offered anything" without this pair.
                #: `declined_episodes` is the row count a census should find.
                "declined": dict(sorted(self.declined.items())),
                "declined_episodes": self.declined_episodes,
                #: BRIEF 467 (3): the robot-day's declines by reason, from the
                #: store, so a restart does not zero them (`declined` above is
                #: this process's).
                "declined_today": self._declines_now(),
                #: **THE OPEN RUN, because the LEDGER CANNOT SEE IT.** A run is
                #: reported on the next row of any kind, so a run still open
                #: when somebody reads is in no row at all -- which on a robot
                #: that sleeps all night and is still asleep at the morning
                #: read is the whole night. Found by driving a synthetic night
                #: through this writer and running step 4's query over it: a
                #: 270-occasion speaking run read 0 in the ledger and 270 here.
                #: So the morning answer to "did sleep hold the mull" is this
                #: key plus the query, and neither alone.
                "declined_open": _declined_since_last(
                    None if not self._decline_run
                    else {**self._decline_run, "first": self._decline_first,
                          "last": self._decline_last}),
                "performed": self.performed,
                "dropped": dict(sorted(self.dropped.items(),
                                       key=lambda kv: -kv[1])),
                #: TASK 149 SIDE: THE ANSWERER, because `plainer` lives at
                #: `bid.py:517` and nothing in this repo reached it. This dict
                #: carried the gate and the moment and NOT the thing that does the
                #: answering, so `answered` was readable here while what the answer
                #: was rounded DOWN to was not -- and results 141 §0's arming read
                #: asks for `plainer` by name, which made it a reader with no
                #: writer. `None` means no answerer was built
                #: (`BRAIN_SOCIAL_ANSWER=0`, an `_on()` allowlist like MOMENT's), and
                #: that reads differently from an answerer sitting at `plainer` 0.
                "answerer": (None if self._answerer is None
                             else self._answerer.describe()),
                "gate": None if self._gate is None else self._gate.describe(),
                #: TASK 158: THE TWO DECIDERS' OWN COUNTERS, under their own
                #: names. `WorthDecider.describe()`'s docstring has promised
                #: "the counts, for `/health`'s social block" since it was
                #: written and HAD NO CALLER, and `ResponseDecider.describe()`
                #: had none either -- this dict's own task 139 fault, one level
                #: down: counters written, correct, and readable nowhere.
                #:
                #: Each under its OWN key because the two questions have their
                #: own knob, their own floor and their own counters, and one
                #: block for both would make a fallback on D3 read as a
                #: fallback on D2. `None` is a decider that was never bound
                #: (`bind_deciders` not called, or called with None on a box
                #: with the knob off), which reads differently from a bound
                #: decider sitting at `asked` 0 -- the `answerer` entry's
                #: distinction above, for the same reason, and the key is
                #: always present so a reader's `.get()` can tell "not wired"
                #: from "not published".
                "worth": None if self._decider is None else self._decider.describe(),
                "response": (None if self._response_decider is None
                             else self._response_decider.describe()),
                "moment": self._moment.describe(),
                #: BRIEF 805: the tick's read-ahead -- its prefetches, the rows
                #: stepped and bytes read by the last and on average, and how
                #: each held call was answered (kept, by its marked keys,
                #: whole). None on a plain store (a rig).
                "read_ahead": self._read_ahead_health()}

    def _read_ahead_health(self) -> dict[str, Any] | None:
        describe = getattr(self._store, "describe", None)
        from ..store.read_ahead import ReadAhead

        if not isinstance(self._store, ReadAhead) or not callable(describe):
            return None
        return describe()


#: **BRIEF 382: THE DECIDER'S TALLY OF IMMEDIATE REACTIONS**, one state row,
#: this module its one writer (`MomentTask._observe_reactions`): today's
#: `spoken`, `dropped_shelf` and `dropped_speech`, and the idents deferred by
#: his speech and already judged (the newest `REACTIONS_KEPT` of each).
REACTIONS_STATE = "social.reactions"
#: BRIEF 467 (3): the day's declines by reason and the open run
#: (`MomentTask._save_declines`), this task its one writer.
DECLINES_STATE = "social.declines"
REACTION_SPOKEN = "spoken"
REACTION_DROPPED_SHELF = "dropped_shelf"
REACTION_DROPPED_SPEECH = "dropped_speech"
REACTION_OUTCOMES: tuple[str, ...] = (REACTION_SPOKEN, REACTION_DROPPED_SHELF,
                                      REACTION_DROPPED_SPEECH)
REACTIONS_KEPT = 32


def _migration_rows(store: Any, event: str, seen: int) -> list[dict[str, Any]]:
    """`MomentTask._apply_migrations`' read: the `person.key_migrated` rows past
    `seen`, oldest first (its docstring says why through the connection).

    BRIEF 503: PLAIN DICTS, `{"id", "json"}`. `read_sql` hands back
    `sqlite3.Row`, which the read-ahead's copy cannot take; that is what kept
    every migration from applying from 2026-11-15 23:34:54Z."""
    return [{"id": r["id"], "json": r["json"]} for r in store.read_sql(
        "SELECT id, json FROM ledger WHERE source = ? "
        "AND json_extract(json, '$.event') = ? AND id > ? "
        "ORDER BY id ASC LIMIT ?",
        (rows.PERCEPTION_SOURCE, event, seen, MIGRATION_BATCH))]


def _migration_newest(store: Any, event: str, before_ts: str | None) -> int | None:
    """BRIEF 503: the newest `event` row's id (before `before_ts`, a ledger
    `ts`, when given), or None. Once per process, at the drain's first read."""
    sql = ("SELECT MAX(id) AS id FROM ledger WHERE source = ? "
           "AND json_extract(json, '$.event') = ?")
    params: tuple[Any, ...] = (rows.PERCEPTION_SOURCE, event)
    if before_ts is not None:
        sql += " AND ts < ?"
        params += (before_ts,)
    found = store.read_sql(sql, params)
    value = found[0]["id"] if found else None
    return None if value is None else int(value)


def reaction_tally(row: Mapping[str, Any], *, now: float) -> dict[str, Any]:
    """Today's outcome counts off `REACTIONS_STATE`, zero on a new day. PURE."""
    from mind.common import DEFAULT_TZ, local_date

    today = local_date(now, DEFAULT_TZ)
    if row.get("day") != today:
        return {"day": today, **{k: 0 for k in REACTION_OUTCOMES}}
    return {"day": today, **{k: int(row.get(k, 0) or 0) for k in REACTION_OUTCOMES}}


def his_speech_live(conversation: Mapping[str, Any]) -> bool:
    """BRIEF 382: must an immediate reaction wait -- is HIS turn under way?

    `onset_busy` is the microphone's effective onset, which only a person
    drives (`his_turn_live`'s own evidence); `runs_in_flight > 0` is a turn
    being answered. The second can also be one of the robot's own remarks on
    the same session (`his_turn_live`'s docstring says why), and waiting for
    that is the safe direction: an immediate reaction is never spoken over a
    turn, his or the reply to it. Read off the scene's own conversation
    readings (`scene.conversation_block`), never re-derived. The robot's own
    audio is `speaking`, which already initiates nothing.
    """
    if not isinstance(conversation, Mapping):
        return False
    try:
        runs = int(conversation.get("runs_in_flight") or 0)
    except (TypeError, ValueError):
        runs = 0
    #: BRIEF 387: an onset ruled overheard is not his speech (`his_onset`).
    return his_onset(conversation) or runs > 0


def _immediate_reaction(candidate: Any) -> bool:
    """BRIEF 382: is this candidate an immediate reaction (`agenda.is_immediate`)?"""
    from mind import agenda

    meta = getattr(candidate, "meta", None) or {}
    return (getattr(candidate, "obligation", False)
            and str(meta.get("origin") or "") == agenda.REACTION_ORIGIN
            and str(meta.get("immediate") or "") in agenda.IMMEDIATE_KINDS)


def _want_subject(candidate: Any) -> str:
    """The want's words for the decision (`subject`). BRIEF 458 (6), decision
    141: an agenda item of origin `connect` quotes its THOUGHT (`event_text`,
    stored verbatim), never `as_row`'s slug of it; an attention candidate's
    thought already rides `meta["subject"]`. Every other candidate: as before."""
    meta = getattr(candidate, "meta", None) or {}
    if str(meta.get("origin") or "") == "connect" and str(meta.get("event_text") or ""):
        return str(meta.get("event_text"))
    #: BRIEF 592: a notice quotes what it saw (`event_text`, verbatim) as a
    #: remark that needs no answer, tied to what recall found (its `why`).
    if str(meta.get("origin") or "") == "notice" and str(meta.get("event_text") or ""):
        from ..mind_loop.notice import remark

        return remark(str(meta.get("event_text")), str(getattr(candidate, "why", "") or ""))
    #: BRIEF 646: an afterthought is said as the continuation of the reply it
    #: follows (`afterthought.phrase`: its kind is the item's `why`, its gist
    #: the verbatim `event_text`).
    from mind.agenda import AFTERTHOUGHT_ORIGIN

    if str(meta.get("origin") or "") == AFTERTHOUGHT_ORIGIN and str(meta.get("event_text") or ""):
        from ..turn.afterthought import bears_on_of, exchange_of, phrase

        #: The exchange it continues: his turn and the reply as spoken, by the
        #: reply's run (the item's `event_id`); BRIEF 660: and the words of it
        #: the follow-up bears on.
        run = str(meta.get("event_id") or "")
        heard, said = exchange_of(run) or ("", "")
        return phrase(str(getattr(candidate, "why", "") or ""), str(meta.get("event_text")),
                      heard, said, bears_on_of(run))
    return str(meta.get("subject") or "")


def continues_exchange(candidate: Any) -> bool:
    """BRIEF 646: is this want the robot adding to the reply it just gave (an
    agenda item of origin `afterthought`)? Such a want pays no `W_HIS_TURN`:
    that damper keeps the robot's OWN subjects off the two minutes after his
    turn, and an afterthought is that turn's exchange still going -- with the
    damper it could never clear inside its minute's shelf (22 at his turn, 11
    a minute later, against a correction's 11 over rung 4's 5)."""
    if getattr(candidate, "source", "") != "agenda":
        return False
    from mind.agenda import AFTERTHOUGHT_ORIGIN

    meta = getattr(candidate, "meta", None) or {}
    return str(meta.get("origin") or "") == AFTERTHOUGHT_ORIGIN


#: BRIEF 693b (2): the name of the reply's term of the floor (`pressures`,
#: `held_by`).
REPLY_HELD_BY = "reply"

#: **BRIEF 756: A MOVEMENT WHILE HE TALKS** (the follower design's F3; his
#: answer 3: "A movement from it is welcome in the middle of my sentences").
#: A wordless act the slim pass named on a partial of his speech
#: (`social.react`, source `REACT_SOURCE`) pays, on its floor, `REACT_ACT_W`
#: for each act already performed in the same utterance and `REACT_AWAY_W`
#: while he is looking away: a price that grows, never a cap, so a strong
#: want still clears it. It pays no `W_HIS_TURN` (the act is his turn still
#: going). Working values: the first act at a neutral welcome clears its rung
#: (`WORDLESS_MARGIN` 1.0 over the cost), a second needs twice that margin.
REACT_SOURCE = "react"
REACT_ACT_W = 2.0
REACT_AWAY_W = 2.0
REACT_HELD_BY = "react"


def is_react(candidate: Any) -> bool:
    """BRIEF 756: an act on his words as he speaks (`social.react`)."""
    return getattr(candidate, "source", "") == REACT_SOURCE


def _answers_his_turn(candidate: Any) -> bool:
    """BRIEF 756, planning's ruling: AVAILABILITY_FOCUSED prices INTERRUPTING a
    conversation; a wordless act (rungs 0-3) answering his own words while he
    speaks -- a `REACT_SOURCE` candidate whose cause is his current utterance
    (its `utterance_id`) -- is listening, so it takes AVAILABILITY_IDLE. Every
    spoken rung and every other origin keeps the focused price; the floor's
    other terms (`react_term`, the said-and-done floor) still apply. PURE."""
    if getattr(candidate, "source", "") != REACT_SOURCE:
        return False
    try:
        rung = int(getattr(candidate, "lowest_rung", rows.RUNG_WORDS))
    except (TypeError, ValueError):
        return False
    if rung > rows.RUNG_VALENCE:
        return False
    uid = (getattr(candidate, "meta", None) or {}).get("utterance_id")
    return isinstance(uid, str) and bool(uid.strip())


def react_term(candidate: Any) -> float:
    """BRIEF 756: the act's own floor term: `REACT_ACT_W` per act already made
    in this utterance plus `REACT_AWAY_W` when he looks away; 0.0 for any other
    candidate. PURE."""
    if not is_react(candidate):
        return 0.0
    meta = getattr(candidate, "meta", None) or {}
    prior = meta.get("react_prior_acts")
    prior = int(prior) if isinstance(prior, int) and not isinstance(prior, bool) \
        and prior > 0 else 0
    return REACT_ACT_W * prior + (REACT_AWAY_W if meta.get("react_looking_away") else 0.0)


def _reply_term(candidate: Any) -> tuple[float | None, float]:
    """BRIEF 693b (2): `(the reply's seconds, its floor term)` for an
    afterthought want (`afterthought.reply_cost_of`, by its agenda item);
    `(None, 0.0)` for every other want. Never raises."""
    if not continues_exchange(candidate):
        return None, 0.0
    try:
        from ..turn.afterthought import reply_cost, reply_cost_of

        meta = getattr(candidate, "meta", None) or {}
        reply_s, _stored = reply_cost_of(str(meta.get("agenda_id") or ""))
        return reply_s, reply_cost(str(getattr(candidate, "why", "") or ""), reply_s)
    except Exception:  # noqa: BLE001 - an unread length costs nothing
        log.debug("gate: the reply's seconds were not read", exc_info=True)
        return None, 0.0


#: BRIEF 693c: the decision row's and the chat log's reason a correction of
#: its own reply was not damped by the mute or the quiet after it.
MUTE_EXEMPT_WHY = "a correction of its own reply: the mute doesn't hold it"


def corrects_its_own_reply(candidate: Any) -> bool:
    """BRIEF 693c: an afterthought CORRECTION (`corrects_the_reply`) offered
    on its reply's OWN exchange (`afterthought.of_its_own_exchange`: that
    reply still the newest). It finishes the reply's turn; it starts none.
    Never raises."""
    if not corrects_the_reply(candidate):
        return False
    try:
        from ..turn.afterthought import of_its_own_exchange

        meta = getattr(candidate, "meta", None) or {}
        return of_its_own_exchange(str(meta.get("agenda_id") or ""))
    except Exception:  # noqa: BLE001 - not known is not exempt
        log.debug("gate: the correction's exchange was not read", exc_info=True)
        return False


def corrects_the_reply(candidate: Any) -> bool:
    """BRIEF 660 (planning's ruling): is this want an afterthought CORRECTION
    (an agenda item of origin `afterthought`, kind `correction`)? The one want
    the decider takes while the robot speaks: his ruling for corrections is
    "At once", so its words are written and voiced while the reply plays. An
    addition, a question, an undone act and every other want still wait."""
    if not continues_exchange(candidate):
        return False
    from ..turn.afterthought import CORRECTION

    return str(getattr(candidate, "why", "") or "") == CORRECTION


def _look_label(candidate: Any) -> str | None:
    """BRIEF 458 (2): the label an attention candidate's look is at, or None."""
    meta = getattr(candidate, "meta", None) or {}
    if getattr(candidate, "source", "") != "attention" or meta.get("look") != "object":
        return None
    label = str(meta.get("target") or "").strip()
    return label or None


def _opening_kind(scene: dict[str, Any], kinds: Any = ()) -> str:
    """The moment an agenda item is matched against, from the scene.

    The agenda matches on the OPENING's kind and the scene does not carry one, so this
    is the scene's own conversation state read as a moment: an attentive episode when
    somebody is attending, `MOMENT_ANY`'s partner otherwise. It is deliberately NOT the
    opening row's kind -- `agenda.due` is asked once per tick for all occasions, and
    passing one occasion's kind would filter the others' items out.

    BRIEF 455 (4): ONE opening's kind IS the moment, when the tick carries a
    `quiet_settled` (`kinds`) and nobody is attending: an `any` item matches it as
    it matches `any`, so nothing the other occasions would have offered is lost.

    BRIEF 458 (3): and `noticed` the same way, ahead of `quiet_settled` -- the
    subconscious asked the gate now, and a connect's item (`any`) is due at it.
    """
    from mind.agenda import (
        MOMENT_ANY,
        MOMENT_ATTENTIVE,
        MOMENT_NOTICED,
        MOMENT_QUIET_SETTLED,
    )

    people = scene.get("people") or []
    attending = any(isinstance(p, dict) and p.get("attentive") for p in people)
    if attending:
        return MOMENT_ATTENTIVE
    if MOMENT_NOTICED in kinds:
        return MOMENT_NOTICED
    return MOMENT_QUIET_SETTLED if MOMENT_QUIET_SETTLED in kinds else MOMENT_ANY


#: BRIEF 455 (3): the rungs the gate is offered at a wordless opening -- the
#: glance and the emotion rungs (`KIND_FOR_RUNG`), never speech.
WORDLESS_OCCASION_RUNGS: frozenset[int] = frozenset(
    r for r, k in rows.KIND_FOR_RUNG.items() if k in (rows.ACT_GLANCE, rows.ACT_EMOTION))


#: BRIEF 632 (rider 2): the mark a lull's pause carries (`MomentTask._lulls`),
#: and the decision key that has its words said as a change of subject.
LULL_KEY = "lull"
TOPIC_TURN_KEY = "topic_turn"


def _full_occasion(opening: Mapping[str, Any] | None) -> bool:
    """BRIEF 455 (3): may the gate offer speech at this occasion? BRIEF 632:
    a lull's pause may (`LULL_KEY`)."""
    if (opening or {}).get(LULL_KEY):
        return True
    return str((opening or {}).get("kind") or "") not in rows.WORDLESS_OPENINGS


def _offered_at(opening: Mapping[str, Any] | None, candidates: list[Any]) -> list[Any]:
    """BRIEF 455 (3): the candidates the gate is asked about at this occasion.

    Every one at a full occasion; at an ambient gate or a pause only the glance and
    emotion rungs, because the robot answering overheard speech waits for the
    complete stack (Ryan's standing word) and a pause is his to fill first.
    """
    if _full_occasion(opening):
        return candidates
    return [c for c in candidates
            if int(getattr(c, "lowest_rung", -1)) in WORDLESS_OCCASION_RUNGS]


#: BRIEF 467 (1): the producer name of a wordless occasion's own candidates.
WORDLESS_SOURCE = "wordless"
#: What each of them is worth ABOVE its own rung's cost (`RUNG_COST`), so a
#: glance and an emotion clear their rung at a neutral welcome and are refused
#: only by the gate's ordinary terms: the dampers, the empty-bid price and
#: hold, the boot hold, the refractories and a low welcome.
WORDLESS_MARGIN = 1.0


def mood_emotion(store: Any) -> str:
    """BRIEF 467 (1): the low emotion a wordless occasion draws from the mood.

    `state.mind.mood`'s `suggested_emotion` (rule 35's dominant episode), else
    the grid's first `lean`, else rung 1's own tag. A tag outside the eleven,
    or the startle rung 3 forbids (`RUNG3_FORBIDDEN_TAG`), is skipped. Never
    raises: an unreadable mood is rung 1's tag.
    """
    from mind.common import read_state

    from ..body.emotion import EMOTION_TAGS
    from .bid import RUNG1_TAG

    try:
        mood = read_state(store, "mind.mood") or {}
    except Exception:  # noqa: BLE001 - a reading never costs an occasion
        return RUNG1_TAG
    lean = mood.get("lean") if isinstance(mood, Mapping) else None
    for tag in (mood.get("suggested_emotion") if isinstance(mood, Mapping) else None,
                *(lean if isinstance(lean, (list, tuple)) else ())):
        if isinstance(tag, str) and tag in EMOTION_TAGS \
                and tag != rows.RUNG3_FORBIDDEN_TAG:
            return tag
    return RUNG1_TAG


def wordless_candidates(opening: Mapping[str, Any] | None, *,
                        emotion: str) -> list[Any]:
    """BRIEF 467 (1): A WORDLESS OCCASION HAS ITS OWN CANDIDATES. PURE.

    At a `pause_after_speech` or an `ambient_gate` opening the gate is offered
    a glance toward who spoke (rung 0, only when the opening names somebody)
    and one low emotion drawn from the mood (rung 1, `emotion`), with no queue
    item: 462's five pauses drained 20 curiosity, agenda and mull candidates,
    none a glance or an emotion, and decided 0. Nothing at a full occasion.
    Neither is a want (`empty_bid.has_want` is false), so both pay the
    want-less price.
    """
    from mind.candidates import Candidate

    kind = str((opening or {}).get("kind") or "")
    if kind not in rows.WORDLESS_OPENINGS:
        return []
    who = (opening or {}).get("who")
    out: list[Any] = []
    if isinstance(who, str) and who:
        out.append(Candidate(source=WORDLESS_SOURCE, target=who,
                             value=RUNG_COST[rows.RUNG_GLANCE] + WORDLESS_MARGIN,
                             lowest_rung=rows.RUNG_GLANCE, why=kind))
    out.append(Candidate(source=WORDLESS_SOURCE, target=None,
                         value=RUNG_COST[rows.RUNG_EMOTION] + WORDLESS_MARGIN,
                         lowest_rung=rows.RUNG_EMOTION, why=kind,
                         meta={"emotion": str(emotion or "")}))
    return out


def _run_after_tick(calls: list[Callable[[], None]]) -> None:
    """BRIEF 557: each call a served tick left, in order; one that raises
    costs only itself."""
    for call in calls:
        try:
            call()
        except Exception:  # noqa: BLE001 - one arm never costs the next
            log.warning("moment: work left by the tick failed", exc_info=True)


def hold_tick_reads(store: Any) -> None:
    """BRIEF 557: hold the social moment's tick's reads in its read-ahead
    (`store.read_ahead.ReadAhead.hold`), so they are taken on the prefetch's
    worker thread from the FIRST tick after boot, and never dropped between
    the openings that price them. Nothing on a plain store. Idempotent: the
    moment, its gate and its task each call it at construction.

    Each is spelled as its reader makes it -- the same function, the same
    constant -- because a held call that differs from the call made by one
    argument is a different call, read on the loop and (under test) refused
    by 521's door (`ReadAhead._missed`), which is how a drift here is found.
    BRIEF 557c: A READ WHOSE ARGUMENT IS ONLY KNOWN IN THE TICK is held too,
    never left to 498's keep (which answers a call from its second making
    only, so its first met the loop: live, a curiosity's row under the key a
    candidate carried, `mind.people` for a named person, his turns in a
    spoken act's window). A row of a keyed table picked by a key the tick
    finds is answered from a held SCAN of every row it could be
    (`ReadAhead.hold_scan`): the curiosity rows (`residents.note_for_key`'s
    and `read_curiosities`'), every `person` entity (`people.
    record_key_for`'s, the price's person). The drain's cursor is re-held as
    it moves (`MomentTask._hold_migration_rows`); the answerer holds its own
    reply-window read (`bid.Answerer`, by its session).
    """
    from ..store.read_ahead import ReadAhead

    if not isinstance(store, ReadAhead):
        return
    from mind import goals, interests, music, people, residents, subject

    from ..mind_loop.inner_life import ARRIVAL_WAKE_SOURCE, _arrival_wake, his_turn_ts

    #: The gate's price: its dampers' and its run's reads of his turn and the
    #: arrival wake, the recent-act term, the conversation's lines.
    store.hold("moment.his_turn", "read", his_turn_ts, tables=("turns",))
    #: BRIEF 695b: the gate's dampers count his turns in the live session only.
    store.hold("moment.his_turn_session", "read", his_turn_ts, interests.live_session(),
               tables=("turns",))
    store.hold("moment.arrival", "read", _arrival_wake, tables=("ledger",),
               sources=(ARRIVAL_WAKE_SOURCE,))
    store.hold("moment.recent_acts", "query", *RECENT_ACT_READ[0], **RECENT_ACT_READ[1])
    store.hold("moment.newest_turn", "read", subject.max_turn_id, tables=("turns",))
    store.hold("moment.lines", "read", subject.session_turns, interests.live_session(),
               tables=("turns",))
    #: BRIEF 740 (1): the price settings, read once a tick (`mind.prices.READ`).
    from mind import prices as mind_prices

    store.hold("moment.prices", "query", *mind_prices.READ[0], **mind_prices.READ[1])
    #: The tick's `state` rows, by the key each reader asks for.
    for key in tick_state_keys():
        store.hold(f"moment.state.{key}", "get", "state", key)
    #: The tick's other fixed reads: the openings (`_answer_new_openings`),
    #: the scrobbles (`_scrobbles`), the room's labels (`seed_label_last_seen`),
    #: the open curiosities (`residents.read_curiosities`) and his turns of
    #: the day (`goals.his_subject_turn`, under `inner_life.held_wants`).
    store.hold("moment.openings", "query", *OPENINGS_READ[0], **OPENINGS_READ[1])
    store.hold("moment.scrobbles", "query", "ledger",
               where={"source": music.LEDGER_SOURCE}, order="id desc",
               limit=SCROBBLES_LIMIT)
    store.hold("moment.view_seed", "query", "entities", where={"kind": VIEW_SEED_KIND},
               order="last_seen desc", limit=VIEW_SEED_SCAN + 1)
    #: BRIEF 557c: and a scan, so a curiosity's own row (`note_for_key`, under
    #: the key a candidate carries) is answered from it. BRIEF 648: the scan
    #: is the LIVE rows (`read_live_curiosities`' own call, which the tick's
    #: open rows, arms and digest read), not the ledger's whole history --
    #: a candidate's key is a live row's; a get of a closed one is read by
    #: its key. The settled, merged and stamped reads are held beside it.
    store.hold_scan("moment.curiosities", "state",
                    where=residents.curiosity_where(status=residents.LIVE_STATUSES),
                    order="key")
    store.hold("moment.curiosities.resolved", "query", "state",
               where=residents.curiosity_where(status=residents.RESOLVED_STATUSES),
               order="key", limit=None)
    for field in residents.CARRIED_FIELDS:
        store.hold(f"moment.curiosities.{field}", "query", "state",
                   where=residents.curiosity_where(carrying=field), order="key", limit=None)
    #: BRIEF 557c: every person entity, so the price's person, in the scene
    #: or not, is resolved from it (`people.record_key_read`).
    store.hold_scan("moment.people", people.RECORD_TABLE, where=people.RECORD_WHERE)
    live = interests.live_session()
    for source in goals.HIS_SOURCES:
        store.hold(f"moment.day_turns.{source}", "query", "turns",
                   where={"role": "user", "session_id": live, "source": source},
                   order="id desc", limit=goals.WANT_TURN_SCAN)


def tick_state_keys() -> tuple[str, ...]:
    """BRIEF 557: the `state` keys the tick reads, as each reader asks for
    them (`read_state` prefixes a bare name with `mind.`, a `get` does not)."""
    from mind.common import state_key

    from mind import (
        agenda,
        attention,
        correspond,
        intentions,
        motive_gains,
        people,
        reach_out,
        recent_yield,
        rhythm,
        route,
        spent,
        subject,
        worth,
    )

    from ..body.mute import MUTE_STATE_KEY
    from ..mind_loop import activities, inner_life
    from ..row_keys import ROOM_STATE_KEY
    from . import last_bid

    return (rows.SCENE_STATE, ROOM_STATE_KEY, MUTE_STATE_KEY, last_bid.STATE_KEY,
            reach_out.STATE,
            *(state_key(n) for n in (
                "mind.drives", "mind.mood", activities.STATE, route.STATE,
                inner_life.STATE, agenda.STATE, motive_gains.STATE, rhythm.NOW_STATE,
                #: BRIEF 943 (d): the standing goals row beside the whole one
                #: (an off-turn writer in the tick still loads it whole).
                subject.GOALS_STATE, subject.GOALS_STANDING_STATE,
                subject.INTERESTS_STATE, attention.STATE,
                #: BRIEF 557c: the price's person's record (`receptivity`), and
                #: the fixed rows `note_for_key` resolves a carried key through.
                people.STATE, correspond.STATE, intentions.STATE,
                #: BRIEF 557c: the reactions row, read only when his turn
                #: defers an immediate reaction (`_note_reactions_deferred`).
                REACTIONS_STATE,
                #: BRIEF 698: the gain's need row. BRIEF 707: the taste's
                #: readings (`mind.spent`); the agenda and the goals are above.
                NEED_STATE, spent.STATE,
                #: BRIEF 711: each kind's standing and each record's joins.
                worth.STATE,
                #: BRIEF 712: each worked record's recent yield.
                recent_yield.STATE)))




def register(store: Any, task: MomentTask) -> None:
    """Attach `task.hook` to `state` writes. One place, so the test asserts
    what production does."""
    store.register_view_hook(HOOK_NAME, task.hook, tables=HOOK_TABLES)


# ================================================== TASK 136 D2: the gate
#
# THE ARITHMETIC IS `mind/gate.py`'s AND THERE IS ONE OF IT. This class decides
# WHETHER and at which rung; the formula, the five dampers and the hard gates are
# imported, so the knob-on path and the mind loop's knob-off router cannot drift
# in how they compute a drive (task 136 D2, planning's amended ruling).


#: The shared prior on `welcome`, Beta(4, 4) -- mean 0.5, "learning down from
#: 'not now'" (design 7's starting values). A STRANGER SITS ON IT at every rung
#: (RYAN-DECISIONS 26.3: strangers may start conversations), so there is no
#: per-class prior and no rung at which being unknown is itself a refusal.
PRIOR_ALPHA = 4.0
PRIOR_BETA = 4.0

#: Exploration: a draw this often per person per day even when the posterior says
#: no, so a person the robot has learned to leave alone is re-tested rather than
#: written off for ever (design 7, "epsilon-bids never zero").
EPSILON_PER_PERSON_DAY = 0.05
#: **BRIEF 486 (days): THE BUDGET IS PRESSURE, NOT A UTC DAY.** The one
#: exploration decision per person was keyed by `wall // 86400`, so a decision
#: at 23:59Z left a fresh one at 00:00Z. Now the last decision for a person
#: leaves `EPSILON_W` halving every `EPSILON_HL_S` (12 h, the brief's day-long
#: rule; a working value; `Gate.epsilon_pressure`), and a new decision is
#: drawn only while it is at or under `EPSILON_WANT`: about one decision per
#: person per 12 h, so the rate stays well inside the simulated hour's band
#: (above 0, under 1 per person-day at 0.05 a draw). Exploration has no want
#: of its own to out-bid it with: a bid strong enough needs none, it clears
#: the posterior and the cost itself.
EPSILON_W = 2.0
EPSILON_HL_S = 12 * 3600.0
EPSILON_WANT = 1.0


#: BRIEF 650: the read-ahead slot an offer's curiosity row is held in, by key.
OFFER_NOTE_SLOT = "moment.offer_note."
#: BRIEF 798 (2): the slots of the record reads held ahead of a tick, the
#: fields a want or an agenda item names its record by (`spent.record_of`,
#: `agenda.source_of`), and `topics.follow`'s hops.
RECORD_SLOT = "moment.record."
RECORD_KEY_FIELDS = ("store_key", "family", "until_told")
FOLLOW_HOPS = 4


def _words_sig(offer: frozenset[str]) -> tuple[Any, ...]:
    """BRIEF 650: an offer's words as a key, its initials and runs with them
    (`subject.Words` compares as its plain set)."""
    phrases = getattr(offer, "phrases", None) or {}
    return (frozenset(offer), frozenset(getattr(offer, "initials", ()) or ()),
            tuple(sorted(phrases.items())))


def gate_rng(seed: int | None = None) -> random.Random:
    """BRIEF 453: THE PRODUCTION GATE'S RNG, seeded from the clock at boot.

    `app.py` built the Gate with no rng, so `_welcome_for` returned the
    prior's mean (0.5) on every decision and `_epsilon` never fired. A test
    passes `seed` and gets the same draws every run.
    """
    return random.Random(time.time_ns() if seed is None else seed)

#: **THE COST LADDER, design 3.6's rung table, column 5.** A rung's cost is what
#: the drive must EXCEED to reach it, and it is the whole reason a rung
#: distribution is a PYRAMID rather than flat: every rung is equally easy without
#: it, which is exactly what the simulated hour measured before this existed
#: (rung 0 406, rung 1 420, rung 2 424, rung 3 432 -- inverted, over 80 hours).
#:
#: The numbers are the design's own, not scaled: 0 for a glance, 1 for antennas,
#: 3 for a vocal bid, 5 for a display, and **5 and 14 for the two SPEECH rungs**
#: (a remark 8 until 696: Ryan, 2026-11-29, "Let's go with 5."),
#: carried here although nothing in task 136 can reach them, so the ladder a reader
#: sees is the whole ladder rather than the part one task implements.
#:
#: **CORRECTED 2026-10-03: THE SPEECH RUNGS ARE 8 AND 14 BY RYAN'S OWN RULING, AND
#: THIS CONSTANT HAD 12 AND 20.** Design 3.6's rung table still says 12 and 20;
#: section 7's starting values say 8 and 14; and RYAN-DECISIONS 26.1 settles it --
#: his word on 2026-09-30 was "1. Warm.", recorded as design revision 4's action:
#: "Warm: the shared prior on `welcome` is Beta(4, 4) and rungs 4-5 cost 8 and 14;
#: it learns downward from 'not now'." So the ruling is the LATER statement and the
#: rung table is the stale half, not the reverse.
#:
#: The first version of this comment reasoned the other way and even wrote down the
#: answer it then failed to use ("8/14 is the warmed value"), which is the shape
#: worth naming: a discrepancy "named rather than silently resolved" is the right
#: move only when nobody has resolved it, and here somebody had -- three days
#: before this was written, in the file this repo keeps for exactly that. **A
#: discrepancy between two design statements is checked against RYAN-DECISIONS
#: before it is called open.**
#:
#: It is not academic: rungs 4 and 5 are SPEECH and task 138 builds them, so a
#: ladder priced 50 % high would have made the robot speak less than the man asked
#: for, under a word that was specifically "Warm".
#: **BRIEF 484 (12): A DISMISSAL'S WITHDRAWAL IS PRESSURE, NOT 30 MINUTES**
#: (decisions 83 and 187; RYAN-DECISIONS 94 and 98 set the 30 minutes, which
#: is now the half-life, `addressing.WITHDRAW_S`). `WITHDRAW_W` at the
#: dismissal against `WITHDRAW_WANT`: left alone it lasts the old 30 minutes;
#: once he speaks to the robot again (a voice turn more than
#: `WITHDRAW_TURN_GRACE_S` after it) what is left halves every
#: `WITHDRAW_ANSWERED_HL_S`. Working values.
WITHDRAW_W = 2.0
WITHDRAW_WANT = 1.0
WITHDRAW_ANSWERED_HL_S = 60.0
WITHDRAW_TURN_GRACE_S = 10.0

#: **BRIEF 484: THE ORIGINS WHOSE OWN LAST ACT RAISES THEIR BAR**, `origin ->
#: (module, reader(store, *, now) -> float, the term's name on the decision)`.
#: Each was a refusal 483's survey found (decisions 83 and 187).
ORIGIN_BARS: dict[str, tuple[str, str, str]] = {
    #: (1) the focus goal's 3-day `PROACTIVE_COOLDOWN_S`.
    "goal": ("mind.goals", "raised_pressure_of", "goal_raised"),
}

#: BRIEF 500: `held_by` when the subject's pressure held the bid
#: (`mind.subject.SUBJECT_BAR`, held equal by test).
SUBJECT_HELD_BY = "subject"
#: BRIEF 730 (3): `held_by` when a private follow-up's weight held the bid,
#: and how far back the talk in hand reaches (the lines of the last five
#: minutes: `mind.reach.OPEN_S`).
PRIVATE_HELD_BY = "private"
TALK_IN_HAND_S = 300.0

#: **BRIEF 505 (2): WHAT IT HAS ALREADY DONE AT THIS OPENING IS PRESSURE, NOT A
#: RULE** (decisions 83 and 187). `acted_this_episode` refused every second act
#: of a (subject, rung) in an episode outright, so at his arrival the first
#: remark the drain happened to list went and the finding behind it was refused
#: whatever it was worth (84 of 61 occasions' refusals on 2026-11-16 15:40Z
#: on). Now each act this episode leaves 477's said-pressure on what follows:
#: `EPISODE_W` halving every `EPISODE_HL_S` (`mind.common.pressure`, held equal
#: to `reach_out.W_SAID` and `SAID_HL_S` by test). A SPOKEN act weighs on every
#: later spoken rung of the episode (the line is said, whoever it was about:
#: 477's own reach, before the line's row exists for 477 to read); a wordless
#: act on its own (subject, rung), as the rule did. A strong want clears it; a
#: weak one is refused `cost` with the term named in `held_by` (`said` on a
#: spoken rung, `EPISODE_HELD_BY` on a wordless one).
EPISODE_W = 6.0
EPISODE_HL_S = 1800.0
EPISODE_HELD_BY = "acted_this_episode"
#: The acts the gate remembers (one per act; an opening's episode is decided
#: inside one tick, so the bound only keeps the process's memory flat).
EPISODE_ACTS_KEPT = 512

RUNG_COST = {rows.RUNG_GLANCE: 0.0, rows.RUNG_EMOTION: 1.0,
             rows.RUNG_COMPOSED: 3.0, rows.RUNG_VALENCE: 5.0,
             #: **A REMARK, 5.0** (696, Ryan 2026-11-29: "Let's go with 5.";
             #: was 8.0, RYAN-DECISIONS 26.1). Level with rung 3's emotion: the
             #: ladder is a floor, so equal rungs are allowed (monotone, not
             #: strict); 632's lull bar is a factor on this floor and follows.
             4: 5.0, 5: 14.0,
             #: **THE MULL, 11.0** (202; the planning session's figure, from
             #: results 106 and 181). Between a remark's 5.0 and an opening's
             #: 14.0 because a pass costs the engine more than a sentence and
             #: less than starting a conversation: a pass's median is 13.3 s of
             #: engine time against a describe's 3.17 s, and a turn of his
             #: landing inside one pays about +1,230 ms of TTFT.
             #:
             #: **IT IS A REVIEWED NUMBER AND MOVES AS ONE.** The first day's
             #: `mull` rate is read against it and it is changed by a ruling
             #: with its reason, never trimmed by a counter -- a cost that a
             #: tally adjusts is a budget wearing a price's name, which is the
             #: thing 83 removed.
             rows.RUNG_MULL: 11.0}
#: **BRIEF 696 (planning's ruling): AN OBLIGATION'S REMARK KEEPS 8.0.** Rung 4
#: at 5.0 would change WHEN an obligation is spoken, not only its arithmetic:
#: under a damper of 22 to 25 (his turn at full, or his turn with the
#: post-unmute fade) a 30.0 obligation clears 5.0 and is held by 8.0 -- at gain
#: 0, `30 - 22 = 8` is refused at 8.0 the instant he stops and acted at 5.0.
#: Obligations stand, so the floor an obligation's rung-4 offer pays is this,
#: its own constant, and not `RUNG_COST[4]`.
OBLIGATION_REMARK_COST = 8.0

#: **BRIEF 481: THE REFRACTORY IS GONE, AND ITS SPACING IS A PRESSURE.** It
#: was a 60 s timer per (who, rung) over `social.act` that REFUSED, and
#: decision 83 ("no hard counters or timers, only triggers and pressure up or
#: down on needs") and 187 ("no hard limits just pressure gates") rule a timer
#: out. What spaced the acts in time is now a term on the rung's FLOOR: a fresh
#: act at the same (who, rung) adds `RECENT_ACT_COST`, fading linearly to
#: nothing by the rung's `RECENT_ACT_FADE_S` (his turn's idiom, decision 85).
#: A strong want still clears it; a weak one is refused as `cost` and banks
#: its pressure. Still read by QUERY over `social.act`, so a restart keeps it.
RECENT_ACT_FADE_S = {rows.RUNG_GLANCE: 60.0, rows.RUNG_EMOTION: 60.0,
                     rows.RUNG_COMPOSED: 60.0, rows.RUNG_VALENCE: 60.0}
RECENT_ACT_COST = 5.0
#: BRIEF 557: `Gate._recent_act_term`'s one read, `(args, kwargs)` of a
#: `query`, spelled once so `hold_tick_reads` holds exactly this call.
RECENT_ACT_READ: tuple[tuple[Any, ...], dict[str, Any]] = (
    ("ledger",), {"where": {"source": rows.SOURCE}, "order": "id desc", "limit": 40})

#: Mute is a STATE and not an exception, with a damper that outlives it: after
#: an unmute the robot stays quieter than usual, because the unmute is not an
#: invitation (design 7: "post-unmute 10 for 1800 s"). `POST_UNMUTE_DAMPER` is
#: also the WHILE-MUTED damper, flat for as long as the mute stands.
#:
#: **BRIEF 695: THE QUIET AFTER AN UNMUTE FADES** (Ryan: "Make it fade."). It
#: was the flat 10.0 for 1,800 s and then nothing, and over 14 days 27 rung-4
#: `no_drive` refusals came after an unmute (median 181 s after it, 11 s to
#: 1,787 s). Now a pressure that HALVES, as told_silent's does
#: (`half_life_scale` of the time since): `POST_UNMUTE_DAMPER` at the unmute,
#: half every `POST_UNMUTE_HL_S` -- 5.0 at 2 min, 0.31 at 10 min -- with no
#: cut-off instant, whichever way the mute ended (his leaving, the console or
#: his voice: all are `state.mute`'s one row, whose `updated_at` is the unmute).
#:
#: **BRIEF 695b: HIS TALKING TO IT ENDS IT** (Ryan: "If I decide to talk to
#: it, that refutes the assumption that I don't"). 0 from his first turn TO
#: THE ROBOT later than that row, and 0 until the next mute ends: read off the
#: his-turn damper's own read (`Gate._his_turn_since`, `inner_life.
#: since_his_turn_s`: role user, `source IN HIS_TURN_SOURCES`, the live
#: session only), so a bench or `reachy-iv` turn, a line it
#: overheard (`overheard`), a turn the addressing gate refused (no `turns`
#: row) and its own remark (`social`) are not his turn and it fades as 695.
POST_UNMUTE_DAMPER = 10.0
POST_UNMUTE_HL_S = 120.0


def post_unmute_damper(since_s: float) -> float:
    """BRIEF 695: the post-unmute damper `since_s` after the unmute. Pure.

    `POST_UNMUTE_DAMPER` halving every `POST_UNMUTE_HL_S`; the full weight at
    or before the unmute (a stamp a hair ahead of the clock is not a fade)."""
    return POST_UNMUTE_DAMPER * gate_math.half_life_scale(
        POST_UNMUTE_HL_S, max(0.0, float(since_s)))


#: **BRIEF 698: HOW IT FEELS SCALES HOW READILY IT SPEAKS, AT HALF STRENGTH**
#: (Ryan, 2026-11-29: "Wire in mood, but half the suggested effect."). The
#: gain on a want whose person is present was a flat `GAIN_PRESENT`; it is now
#: `GAIN_PRESENT` times the three affect terms `mind/gate.py` computes, each
#: as the factor `1 + AFFECT_SHARE x term` (`affect_terms`), so each term's
#: excursion from 1.0 is `AFFECT_SHARE` of the design's. With the gate's own
#: functions and their constants (G_MOOD 0.50, G_NEED 0.45, K_TASTE 0.40):
#:
#:   mood  (readiness -1..1)            designed 0.50..1.50    here 0.75..1.25
#:   need  (connection level 0..1)      designed 1.00..1.315   here 1.00..1.1575
#:   taste (gated charge -1..1 x conf)  designed 0.60..1.40    here 0.80..1.20
#:   product                            designed 0.30..2.7615  here 0.60..1.73625
#:
#: so the gain runs 0.15..0.434 (flat 0.25) and a want's `act_p` its drive
#: times 1.15..1.434 (flat 1.25). It scales a want and never supplies one:
#: `act_probability` multiplies the drive, so no drive is refused at every
#: mood; absent and any rest depth stay 0. ONE NUMBER: his next word on it is
#: `AFFECT_SHARE` (1.0 is the design's full effect, 0.0 the flat gain).
#: BRIEF 698b MOVED THE PRODUCT from this gain to every want's VALUE while a
#: known person is present (`affect_why`, `felt_drive`); the gain is the flat
#: `GAIN_PRESENT` again and the terms and ranges above stand.
GAIN_PRESENT = 0.25
AFFECT_SHARE = 0.5
#: A want toward a present person is the connection lane's (`LANE_OF_DRIVE`).
GAIN_DRIVE = "social"
#: `residents.NEED_STATE`, the row the router read the need through
#: (`route_effects.context_for`), held per tick.
NEED_STATE = "mind.need_lane"
#: BRIEF 698b: `residents.DRIVES_STATE`, whose `social_sources` (705) is the
#: need's source on the row.
DRIVES_STATE = "mind.drives"
#: **BRIEF 707: TASTE COMES FROM WHAT IT HAS SPENT ITSELF ON, AND FROM ITS
#: OPINIONS** (`mind/spent.py`). The appraiser stays retired (decisions 49,
#: 71, 173), so the term no longer reads `mind.appraisal` or `mind.taste`:
#: a want from a record (a topic, a curiosity, a goal) reads that record's
#: history by its id at the gate, and a want with no record reads the opinion
#: reading made when it was made (`mind.want_taste`, by its ref). The term is
#: `K_TASTE x` the taste in (-1, 1), so designed 0.6..1.4 and here 0.8..1.2,
#: as 698 stated it. Its source rides the row: `record`, `opinion`, `none`
#: (neither: 1.0), `unmeasured` (no reading yet: 1.0) or `no source`, which
#: is now a FAULT (a record the want names that cannot be read: 1.0).
TASTE_NO_SOURCE = "no source"


def affect_terms(*, mood: Mapping[str, Any] | None, need: Mapping[str, Any] | None,
                 now: float, taste: Mapping[str, Any] | None = None,
                 need_sources: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """BRIEF 698: the gain's three terms, each `1 + AFFECT_SHARE x` its
    `mind/gate.py` term, and their product. `now` is wall seconds (the need's
    `acted_at` is). BRIEF 707: `taste` is the want's reading (`mind.spent`:
    `{taste, source, of}`); None is a want with no source of taste, `none`.
    BRIEF 698b: `need_sources` is the drives row's `social_sources` (705),
    shown as the need's source. Pure; an absent row is 1.0."""
    from mind.common import DEFAULT_TZ, quiet_hours

    from mind import mood as mood_mod
    from mind import spent

    readiness = mood_mod.readiness(mood if isinstance(mood, Mapping) else {})
    need = need if isinstance(need, Mapping) else {}
    raw_need, _lane = gate_math.need_gain(
        GAIN_DRIVE, dict(need.get("levels") or {}), now=now,
        need_acted_at=dict(need.get("acted_at") or {}))
    reading = dict(taste) if isinstance(taste, Mapping) else {"source": spent.SOURCE_NONE}
    charge = max(-1.0, min(1.0, float(reading.get("taste") or 0.0)))
    terms = {"mood": 1.0 + AFFECT_SHARE * gate_math.mood_gain(readiness),
             "need": 1.0 + AFFECT_SHARE * raw_need,
             "taste": 1.0 + AFFECT_SHARE * gate_math.K_TASTE * charge}
    product = terms["mood"] * terms["need"] * terms["taste"]
    #: **RULE 140: AT NIGHT AFFECT MAY ONLY SUBTRACT** (planning's ruling on
    #: 698). Night is the router's, read the way `route_effects.context_for`
    #: reads it (`mind.common.quiet_hours(now, tz=DEFAULT_TZ)`, the window
    #: `gate.clamp_gains` is given as `quiet`); the gate decides initiations,
    #: so nothing here is `addressed_strong`. The product is capped at 1.0: a
    #: keyed-up robot gets the flat gain at night, a flat one still less.
    night = quiet_hours(now, tz=DEFAULT_TZ)
    if night:
        product = min(product, 1.0)
    out: dict[str, Any] = {
        **{k: round(v, 4) for k, v in terms.items()}, "product": round(product, 6),
        "readiness": round(readiness, 4), "share": AFFECT_SHARE, "night": night,
        #: BRIEF 698b: whether the readiness was a mood row's (703 B's mood).
        "mood_source": (MOOD_SOURCE_ROW if isinstance(mood, Mapping) and mood
                        else MOOD_SOURCE_NONE),
        "taste_source": str(reading.get("source") or spent.SOURCE_NONE),
        #: BRIEF 698b: the connection level the need term read, and what that
        #: level was read from (705's presence samples; 0 is an empty read).
        "connection": round(float((need.get("levels") or {}).get("connection") or 0.0), 4),
        "need_source": need_source(need_sources)}
    #: BRIEF 707: what the taste came from: the record's key or the opinion's
    #: (identifiers, the robot's own), with the cosine for an opinion.
    if reading.get("of"):
        out["taste_of"] = str(reading["of"])
    if reading.get("similarity") is not None:
        out["taste_similarity"] = reading["similarity"]
    return out


#: BRIEF 698b: the need's source as the row and Speaking up name it.
MOOD_SOURCE_ROW = "mood"
MOOD_SOURCE_NONE = "no mood row"
NEED_SOURCE_PRESENCE = "presence"
NEED_SOURCE_EMPTY = "no presence samples"
NEED_SOURCE_UNREAD = "unread"


def need_source(sources: Mapping[str, Any] | None) -> str:
    """BRIEF 698b: `presence` when 705's drives row walked any presence
    sample, `no presence samples` on an empty read (the level is 0 by
    absence), `unread` with no `social_sources` at all. Pure."""
    if not isinstance(sources, Mapping) or "samples" not in sources:
        return NEED_SOURCE_UNREAD
    try:
        return NEED_SOURCE_PRESENCE if int(sources.get("samples") or 0) > 0 \
            else NEED_SOURCE_EMPTY
    except (TypeError, ValueError):
        return NEED_SOURCE_UNREAD


#: **BRIEF 698b: HOW IT FEELS SCALES EVERY REMARK** (Ryan: "Mood should scale
#: every remark."). `affect_terms`' product (mood, need and taste at
#: `AFFECT_SHARE`, rule 140's night clamp inside it) MULTIPLIES THE VALUE of
#: every want of its own while a known person is present, aimed or not. It
#: replaces 698's aimed-only gain, which is the flat `GAIN_PRESENT` again, so
#: the product is applied ONCE. A known person is a roster key the robot holds
#: a face for, `id:` or `anon:` (696's population; a raw `tr:` track is not).
#: Exempt: an obligation (what it owes him is not a matter of mood: its value
#: and its cost of 8 stand) and a correction of its own reply
#: (`corrects_its_own_reply`, it starts nothing). Absent and resting stay as
#: they are (no known person; any rest depth: neither is scaled). It scales a
#: want and never supplies one: a drive the dampers zero at the want's own
#: value stays zero at every mood (`felt_drive`).
KNOWN_PREFIXES = ("id:", "anon:")
AFFECT_APPLIED = "known person present"
AFFECT_NO_KNOWN = "no known person present"
AFFECT_OBLIGATION = "obligation"
AFFECT_CORRECTION = "correction of its own reply"
AFFECT_RESTING = "resting"


def agenda_present(scene: Mapping[str, Any], room: Any, now: float) -> list[str]:
    """BRIEF 745 (4): who the agenda may raise an item to, off the scene.

    `SceneTask.compute` renders `state.room_now`'s roster with no bound and
    writes on change only, so a frozen row's people stay in the scene for as
    long as the row is frozen. A room row older than room-sense's bound
    (`mind.vitals.ROOM_UNKNOWN_AFTER_S`) is unknown: nobody is known present.
    No row at all keeps the scene's people, as before."""
    from mind.vitals import room_unknown

    if room_unknown(room, now):
        return []
    return [p.get("who") for p in (scene.get("people") or [])
            if isinstance(p, dict) and isinstance(p.get("who"), str)]


def known_present(present: Sequence[Any] | None) -> bool:
    """BRIEF 698b: is a known person (`KNOWN_PREFIXES`) on the roster? Pure."""
    return any(isinstance(k, str) and k.startswith(KNOWN_PREFIXES)
               and len(k) > len(k.split(":", 1)[0]) + 1 for k in (present or ()))


def affect_why(candidate: Any, present: Sequence[Any] | None, *, own: bool,
               resting: bool = False) -> str:
    """BRIEF 698b: why the product does or does not scale this want's value:
    `AFFECT_APPLIED`, or the exemption (`AFFECT_OBLIGATION`,
    `AFFECT_CORRECTION`, `AFFECT_RESTING`, `AFFECT_NO_KNOWN`), in that order.
    `own` is `corrects_its_own_reply(candidate)`, read once by the caller;
    `resting` is any rest depth. Pure."""
    if getattr(candidate, "obligation", False):
        return AFFECT_OBLIGATION
    if own:
        return AFFECT_CORRECTION
    if resting:
        return AFFECT_RESTING
    return AFFECT_APPLIED if known_present(present) else AFFECT_NO_KNOWN


def felt_drive(*, value: float, factor: float, pressure: float,
               damper_total: float) -> float:
    """BRIEF 698b: the drive with the want's value scaled by `factor`. A
    drive that is zero at the want's own value is zero at every factor: the
    damper invariant (`gate.drive_net`) holds at every mood. Pure."""
    bare = gate_math.drive_net(bid_value=value, pressure=pressure,
                               damper_total=damper_total)
    if bare <= 0.0:
        return 0.0
    return gate_math.drive_net(bid_value=value * float(factor), pressure=pressure,
                               damper_total=damper_total)

#: **HIS TURN'S RECENCY, AS A FADING DAMPER** (task 202 step 2; RYAN-DECISIONS
#: 85, "let's go with your recommendation for 85"). It replaces the inner
#: life's `MIN_SINCE_HIS_TURN_S = 120.0`, which was a hard door: under 120 s,
#: no pass, whatever the robot wanted. 83 forbids hard doors on the inner
#: life, so the two minutes become a weight that is full the instant he stops
#: and gone by `HIS_TURN_FADE_S`.
#:
#: **NOT `W_CONVERSING`, WHOSE WINDOW IS 10 s** (`gate.py:63,171`): a mull
#: could start eleven seconds after he stops talking, which is what the two
#: minutes existed to prevent. The reason the door existed at all is engine
#: contention -- a turn of his landing inside a pass pays about +1,230 ms of
#: TTFT (results 106) -- and that cost does not end at ten seconds.
#:
#: **LINEAR AND NOT A HALF-LIFE**, because 85's wording is "gone by about 120
#: s" and a half-life never gets there: it would leave a small permanent
#: damper on every want for ever, which is the floor-underflow question
#: `_told_silent_damper` has to carry and this one should not have.
#:
#: **WHY 22.0, which is a band and not a minimum.** The weight has to hold the
#: strongest mull that can exist and let the strongest OBLIGATION through,
#: because an obligation is priced at "value enough to clear any availability
#: short of a hard refusal" (design section 7) and a door on it would be the
#: thing 83 removed wearing a damper's clothes. Driven, not reasoned:
#:
#:   * a fully starved mull (16.0, untargeted, floor 11.0, no pressure) is
#:     held at 30 s and at 90 s and clears at 150 s, which is the brief's own
#:     test, and that needs W >= 20.0;
#:   * a full obligation (30.0, its rung-4 floor 8.0, `OBLIGATION_REMARK_COST`,
#:     kept there by 696; 0.25 gain at a present person) must still act at 0 s,
#:     which needs W < 23.6.
#:
#: 22.0 sits inside [20.0, 23.6) and is the magnitude design section 7 already
#: uses for a strong-but-not-absolute damper (`W_QUIET` and `W_RESTING` are
#: both 22.0), so it is the table's own figure rather than one chosen to
#: produce an answer. A starting value, moved by a ruling with its reason.
W_HIS_TURN = 22.0
HIS_TURN_FADE_S = 120.0

#: BRIEF 632: the name of the level's term on the floor (`pressures`).
ENGAGEMENT_TERM = "engagement"


def _engagement_of(moment: Any) -> float:
    """BRIEF 632: the moment's level, 0.0 for a double that holds none."""
    reader = getattr(moment, "engagement_level", None)
    try:
        return float(reader()) if callable(reader) else 0.0
    except Exception:  # noqa: BLE001 - a reading never costs a decision
        log.warning("gate: the engagement level could not be read", exc_info=True)
        return 0.0


def _bar_factor(level: float) -> float:
    from mind.engagement import bar_factor

    return bar_factor(level)


def _his_turn_factor(level: float) -> float:
    from mind.engagement import his_turn_factor

    return his_turn_factor(level)

#: BRIEF 481: the want key the stimulation need rides under on the mull.
MULL_WANT_RESTLESS = "restless"
#: **BRIEF 481 (1): THE MULL HAS ITS OWN OCCASION.** The mull is the robot's
#: own want and intrudes on nobody (rung 6 is a private pass), so it does not
#: wait for a person's opening: on a tick with no full opening and no
#: obligation, the drained mull candidate is decided at an occasion of its own,
#: `mu<clock>`. Before 481 it was drained every tick and decided only at an
#: opening -- 4,648 drains and 36 decisions on 2026-11-14 15:30-19:25Z.
MULL_OCCASION_PREFIX = "mu"


def _cause_source(candidate: Any) -> str:
    """BRIEF 367 (1): where a candidate's cause lives, by its producer.

    A curiosity's own row key (`meta.store_key`), an agenda item's ident
    (`meta.agenda_id`), and for every other producer its `why` -- rhythm's
    deviation kind, the mull's need -- which is that drive's own name.
    """
    meta = getattr(candidate, "meta", None) or {}
    source = str(getattr(candidate, "source", "") or "")
    if source == "curiosity":
        return str(meta.get("store_key") or "")
    if source == "agenda":
        return str(meta.get("agenda_id") or "")
    return str(getattr(candidate, "why", "") or "")


class Gate:
    """D2's gate: one draw per episode, refractories by query, epsilon, the clamps.

    **MUTE MEANS STOP LISTENING ONLY** (RYAN-DECISIONS 27), so a muted robot may
    still initiate at rungs 0 to 3 -- a glance, antennas, a tick. What mute blocks
    is rungs 4 and 5, which are SPEECH and are phase E; this task cannot reach
    them, so the mute check here is the post-unmute DAMPER and not a veto. A gate
    that refused every rung while muted would make the robot go blank when Ryan
    muted the microphone, which is not what muting a microphone means.

    **THE GAIN CLAMPS TO <= 0 WHILE REST DEPTH > 0** (RYAN-DECISIONS 26.2 and 33).
    There is no deep-night gate: night reaches the decision through A6's energy
    and the rest damper, so a sleeping robot initiates nothing without a clock
    rule anywhere in it -- and a robot awake at 3 a.m. is not refused for the
    hour's sake.
    """

    def __init__(self, store: Any, moment: Moment, *,
                 clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], float] = time.time,
                 rng: Any = None, booted_at: float | None = None) -> None:
        self._store = store
        hold_tick_reads(store)
        self._moment = moment
        self._clock = clock
        self._wall = wall
        self._rng = rng
        #: BRIEF 387: the process's boot instant ON THIS GATE'S CLOCK, or None
        #: (a gate with no boot, every test double). Inside
        #: `empty_bid.BOOT_HOLD_S` of it no want-less bid is delivered: the
        #: room is being re-read, and the nine boots of 2026-11-06 each began
        #: with a burst (3 acts inside 0.2 s at 17:21:01Z).
        self._booted_at = None if booted_at is None else float(booted_at)
        #: (who, rung, episode) -> True, so a draw happens ONCE per episode.
        #: Keyed by the episode's own identity rather than by a timestamp, because
        #: "once per episode" is a fact about the episode and a time window would
        #: redraw whenever the window rolled.
        #: **RENAMED FROM `_drawn` BY 141 (commit 1), because it never held a draw.** It
        #: records that an act was PERFORMED for `(who, rung, episode)`, which is what the
        #: `acted_this_episode` refusal reads; design 3.6's "ONE draw per (person, rung) per
        #: episode" is the welcome draw, and that now has its own cache below. One name, one
        #: meaning: the old one described the design's draw and implemented the act.
        #: BRIEF 505 (2): and WHEN, so the act is a pressure on what follows
        #: (`EPISODE_W` halving every `EPISODE_HL_S`), never a refusal.
        self._acted: dict[tuple[str, int, str], list[float]] = {}
        #: BRIEF 690 (4): want key -> episode, for each want a SPOKEN rung was
        #: decided for and whose words call is not yet done (`words_done`).
        #: A STATE, not a timer: set at the commit, cleared when its perform
        #: returns. And (3): want key -> the episode its words went unheard at.
        self._words_pending: dict[str, str] = {}
        self._words_kept: dict[str, str] = {}
        #: Set by the `MomentTask` that performs this gate's decisions.
        self.track_words = False
        #: **THE WELCOME DRAW, cached per `(who, rung, episode)`** (141 commit 1, design
        #: 3.6: "ONE draw per (person, rung) per episode"). A draw per candidate would let
        #: a person's welcome be re-rolled until it said yes, which is the opposite of
        #: learning; a draw per tick would do the same more slowly.
        self._welcome: dict[tuple[str, int, str], float] = {}
        #: who -> the wall instant its last exploration decision was made
        #: (BRIEF 486: was the day number).
        self._epsilon_spent: dict[str, float] = {}
        #: `(monotonic instant, damper)` for 139.3's told_silent read: one state read per
        #: tick however many candidates the drain produced.
        self._told_silent_cache: tuple[float, float] | None = None
        #: 202's his-turn damper, memoised the same way and for the same
        #: reason: one store read per tick however many candidates the drain
        #: produced.
        #: BRIEF 695b: the read itself, `(instant, seconds since his turn)`,
        #: so the post-unmute damper's end is the same one read a tick.
        self._his_since_cache: tuple[float, float | None] | None = None
        #: BRIEF 898: the overheard-talk damper, memoised per tick likewise.
        self._overheard_cache: tuple[float, float] | None = None
        #: BRIEF 910: the overheard reading itself (`overheard_talk.reading`),
        #: made on the moment's worker thread (`ahead_of_tick`); the tick only
        #: weighs it at its own instant. None: no read-ahead (a plain store).
        self._overheard_ahead: dict[str, Any] | None = None
        #: BRIEF 477: the said pressure, memoised per tick the same way.
        self._said_cache: tuple[float, float] | None = None
        #: BRIEF 698: the affect terms (`_affect`), memoised per tick the same way.
        self._affect_cache: tuple[float, dict[str, float]] | None = None
        #: BRIEF 484: each origin's own pressure (`ORIGIN_BARS`), memoised per tick.
        self._origin_bar_cache: dict[str, tuple[float, float]] = {}
        #: BRIEF 500: the conversation's lines (`mind.subject.lines_of`), kept
        #: until a newer turn lands (`(newest turn id, lines)`), the newest id
        #: read once per instant, and each offer's words by its key per instant.
        self._subject_lines: tuple[int | None, list[dict[str, Any]]] | None = None
        #: BRIEF 730 (3): the turns those lines were made of (`_conversation_lines`).
        self._subject_turns: list[dict[str, Any]] = []
        #: BRIEF 504: the store's lexicon (`mind.subject.lexicon`), re-read
        #: with the lines (when a newer turn has landed).
        self._subject_lexicon: Any = None
        self._subject_newest: tuple[float, int | None] | None = None
        self._offer_words_cache: dict[str, tuple[float, frozenset[str]]] = {}
        #: BRIEF 650: THE SUBJECT MATCHING IS DONE AHEAD OF THE TICK, on the
        #: moment's worker thread (`ahead_of_tick`), as 557's reads are: each
        #: offer's matched lines (`mind.subject.subject_matches`) for the lines
        #: held now, by the offer's words, emptied when newer lines are read;
        #: the words of each text an offer is made of; and the offers the last
        #: pricing tick weighed (the next one weighs them again), with the
        #: slots that hold their notes' reads in the read-ahead.
        self._subject_found: dict[tuple[Any, ...], list[Any]] = {}
        self._text_words: dict[str, frozenset[str]] = {}
        self._offers_seen: dict[str, Any] = {}
        self._offers_known: dict[str, Any] = {}
        self._note_slots: set[str] = set()
        #: BRIEF 798 (2): the record reads held ahead (`_hold_record_reads`).
        self._record_slots: set[str] = set()
        #: BRIEF 730 (3): whether a private follow-up's subject is in the talk
        #: in hand, by offer key, decided ahead of the tick (`_private_term`).
        self._in_talk: dict[str, bool] = {}
        #: BRIEF 911s: the lines `ahead_of_tick` matched on the worker, which
        #: the tick after it weighs (`_conversation_lines`) instead of
        #: re-reading the newest turn id at its own instant. None outside a
        #: served tick (a plain store, every test double, the ahead raised).
        self._lines_ahead: list[dict[str, Any]] | None = None
        #: Set by the first `ahead_of_tick`: until then (a plain store, every
        #: test double) nothing is noted for it, so nothing is kept between ticks.
        self._matching_ahead = False
        self.draws = 0
        self.refused: dict[str, int] = {}

    # ---- the decision -------------------------------------------------

    def decide(self, candidate: Any, *, episode: str, present: list[str],
               muted: bool = False, unmuted_at: float | None = None,
               speaking: bool = False,
               availability_penalty: float = 1.0,
               #: BRIEF 367 (3b): the opening's `who`, for the act's key when
               #: the candidate names nobody (`empty_bid.key_for`).
               opening_who: str | None = None) -> dict[str, Any]:
        """One candidate in; a decision dict out. Writes nothing.

        Returned rather than acted on, so a test can read the WHOLE decision --
        drive, gain, the damper that got the blame, the rung, the refusal -- the
        way `route.resolve` returns its own. A decision nobody can inspect is a
        number nobody can argue with.

        BRIEF 505: `price` and then the commit (epsilon, the act's record, the
        refusal's count, the banked pressure) -- `price` alone is what the
        occasion weighs its candidates by before any of them is decided.
        """
        decision = self.price(candidate, episode=episode, present=present,
                              muted=muted, unmuted_at=unmuted_at, speaking=speaking,
                              availability_penalty=availability_penalty,
                              opening_who=opening_who)
        return self._commit(candidate, decision)

    def price(self, candidate: Any, *, episode: str, present: list[str],
              muted: bool = False, unmuted_at: float | None = None,
              speaking: bool = False,
              availability_penalty: float = 1.0,
              opening_who: str | None = None) -> dict[str, Any]:
        """BRIEF 505 (1): the decision `decide` would make, COMMITTING NOTHING:
        no act recorded, no refusal counted, no pressure banked, no epsilon
        spent. The welcome draw is cached as `decide` caches it (one draw per
        episode either way)."""
        who = getattr(candidate, "target", None)
        rung = int(getattr(candidate, "lowest_rung", 0))
        value = float(getattr(candidate, "value", 0.0))
        now = self._clock()
        factor = self._moment.rest_factor()
        depth = 1.0 - factor
        #: BRIEF 660 (planning's ruling): the robot's own speech neither damps
        #: nor refuses an afterthought CORRECTION (`corrects_the_reply`): it is
        #: the reply's exchange still going, decided while the reply plays.
        speaking = bool(speaking) and not corrects_the_reply(candidate)

        #: **BRIEF 632: A LIVELY EXCHANGE LOWERS THE BAR FOR SPEAKING UP.** The
        #: level of the person it is talking with (`mind.engagement`) is ONE
        #: factor, `bar_factor`, on the bar of a SPOKEN rung the ROBOT starts:
        #: his turn's damper and the rung's floor. Not on an obligation, an
        #: afterthought (the reply's exchange still going), a wordless rung or
        #: the mull; never on the hard gates (mute, rest, speaking).
        engagement = _engagement_of(self._moment)
        starts = (rung in (rows.RUNG_WORDS, rows.RUNG_OPEN)
                  and not getattr(candidate, "obligation", False)
                  and not continues_exchange(candidate))
        bar_factor = _bar_factor(engagement) if starts else 1.0
        #: Planning's ruling (a): his turn's damper by `1 - level`.
        his_factor = _his_turn_factor(engagement) if starts else 1.0
        #: **BRIEF 693c: A CORRECTION FINISHES ITS OWN TURN UNDER THE MUTE.**
        #: The mute and the quiet after it damp what the robot STARTS (Ryan:
        #: mute "usually means there's someone else"); a correction of the
        #: reply it just spoke, on that reply's own exchange, starts nothing
        #: (`corrects_its_own_reply`), so neither arm applies to it. An
        #: addition, a question, an undone act and a correction of an older
        #: exchange keep both. Named on the row (`mute_exempt`).
        own = corrects_its_own_reply(candidate)
        mute_exempt = MUTE_EXEMPT_WHY if own and (muted or unmuted_at is not None) else ""
        damper_total, damper_why = self._dampers(
            now=now, muted=muted and not own, unmuted_at=None if own else unmuted_at,
            speaking=speaking,
            his_turn=not continues_exchange(candidate) and not is_react(candidate),
            his_scale=his_factor, overheard=starts)
        #: **TASK 139.2: THIS WAS THE LITERAL `0.0`.** D1 built the pressure, design
        #: 3.4 says "wants below threshold accumulate rather than vanish", and the one
        #: production call passed zero, so the whole mechanism reached no decision on
        #: any box and three of six agenda origins could never clear rung 4 at any
        #: gain (results 139 s7c). The pressure is per WANT (`source:target:why`) and
        #: lives on the moment, so it survives a restart with its own half-life.
        from mind.candidates import pressure_key
        key = pressure_key(candidate)
        pressure = self._moment.pressure_of(key, now=now)
        #: **BRIEF 698b: HOW IT FEELS SCALES EVERY REMARK.** The affect product
        #: multiplies this want's VALUE while a known person is present, aimed
        #: or not; an obligation and a correction of its own reply are exempt
        #: (`affect_why`). A drive zero at the want's own value stays zero.
        affect = dict(self._affect(candidate))
        affect["why"] = affect_why(candidate, present, own=own, resting=depth > 0.0)
        affect["applied"] = affect["why"] == AFFECT_APPLIED
        affect["factor"] = float(affect["product"]) if affect["applied"] else 1.0
        affect["value"] = round(value * affect["factor"], 4)
        drive = felt_drive(value=value, factor=affect["factor"], pressure=pressure,
                           damper_total=damper_total)
        #: THE CLAMP IS ON THE GAIN AND THE max IS ALREADY INSIDE `drive_net`, so
        #: a dominating damper zeroes the drive at every gain -- the invariant a
        #: gain-first mutant breaks.
        gain = 0.0 if depth > 0.0 else self._gain(who, present)
        act_p = gate_math.act_probability(drive=drive, gains_total=gain,
                                          act_mult=1.0)

        #: THE AVAILABILITY PENALTY MULTIPLIES THE COST, which is where design
        #: 3.6's formula puts it (`intrude = cost(r) x availability_penalty(p) x
        #: (1 - welcome)`) -- not a discount on the candidate's VALUE, which is
        #: where the bench's first version put it. Both make a focused person
        #: bid less and they are not the same claim: on the cost side the penalty
        #: scales what the rung must be WORTH, so a rung 0 glance stays free
        #: however busy the person is, and on the value side it would make a
        #: glance at a busy person cost drive it never spent.
        floor = self._cost_of(candidate, rung) * max(0.0, float(availability_penalty))
        #: **BRIEF 367 (3b): A WANT-LESS ACT PAYS FOR THE ONES JUST BEFORE IT.**
        #: Added to the rung's cost and not scaled by the penalty: it is a price
        #: on THIS kind of act, and a focused person already triples the base.
        #: Only a wordless rung (0 to 3) with no want pays it; a candidate with
        #: something to say, and every spoken rung, pay nothing here.
        from . import empty_bid

        wantless = (not empty_bid.has_want(candidate)
                    and rows.RUNG_GLANCE <= rung <= rows.RUNG_VALENCE)
        bid_key = empty_bid.key_for(who, opening_who)
        empty_term = self._moment.empty_bid_term(bid_key) if wantless else 0.0
        #: **BRIEF 374: AND THE RUN'S HOLD, ON THE SAME TERM.** A want-less bid
        #: delivered and not taken up is a step; until the step's spacing is out
        #: the next want-less bid pays `RUN_HOLD_COST` on top (`empty_bid.Run`).
        #: The resets are read first, off the rows that say so. A want pays none.
        run_step, run_hold = 0, 0.0
        if wantless:
            self._reset_empty_bid_run()
            run_step = int(self._moment.empty_bid_run()["step"])
            run_hold = self._moment.empty_bid_hold()
        #: **BRIEF 380 (3): AND HELD WHILE A REACTION IS DUE**, on the same
        #: hold and at its price: the robot has something to say about what he
        #: just did, so a bid with nothing to say waits (refused as `cost`, its
        #: pressure banked) until the reaction is raised or its 120 s are out.
        #: A want pays none, the reaction least of all.
        reaction_due = bool(wantless and getattr(self._moment, "reaction_due",
                                                 lambda: False)())
        if reaction_due:
            from . import empty_bid as _eb

            run_hold = max(run_hold, _eb.RUN_HOLD_COST)
        empty_term += run_hold
        floor += empty_term
        #: **BRIEF 477: WHAT IT HAS ALREADY SAID UNPROMPTED RAISES THE BAR.**
        #: Decision 187 (no limit, only pressure) and 83: `mind.reach_out.pressure`,
        #: each line spoken up with adding `W_SAID` that decays with time and
        #: falls faster once he took it up. Added to a SPOKEN rung's floor (a
        #: line is what it prices), not scaled by the penalty, so a strong want
        #: still clears it and a weak one is refused as `cost` -- and banks its
        #: own pressure below, so it waits rather than being refused for good.
        said = self._said_pressure(now)
        spoken = rung in (rows.RUNG_WORDS, rows.RUNG_OPEN)
        #: BRIEF 505 (2): AND WHAT IT HAS ALREADY DONE AT THIS OPENING, as the
        #: same pressure (`EPISODE_W`); was the `acted_this_episode` refusal.
        subject = (who if isinstance(who, str) and who
                   else f"origin:{getattr(candidate, 'source', '') or '-'}")
        episode_said = self._episode_pressure(subject=subject, rung=rung,
                                              episode=episode, now=now)
        said_added = (said + episode_said) if spoken else 0.0
        episode_added = 0.0 if spoken else episode_said
        floor += said_added + episode_added
        #: BRIEF 481: what the refractory was, as a price (`RECENT_ACT_COST`).
        recent_added = self._recent_act_term(who, rung)
        floor += recent_added
        #: **BRIEF 484: WHAT AN ORIGIN HAS JUST DONE RAISES ITS OWN BAR**
        #: (decisions 83 and 187). Each refusal 483's survey found standing in
        #: a faculty whose want passes through this gate is the same kind of
        #: term as `said`: `ORIGIN_BARS` names the origin's reader, its value is
        #: added to the floor (not scaled by the penalty), and `held_by` names
        #: it when it is what refused the bid. A strong want still clears it.
        bar, bar_by = self._origin_bar(candidate)
        floor += bar
        #: **BRIEF 500 (1): WHAT IT HAS JUST SAID ON THIS SUBJECT RAISES THE
        #: BAR FOR ANYTHING ELSE ON IT**, whatever offers it (decision 189:
        #: "fixated on one topic (magic card sleeves) and kept bringing it up").
        #: `mind.subject.pressure_on` over the conversation's own lines: one on
        #: the offer's subject adds `W_SUBJECT`, decaying slowly while he did
        #: not take it up and faster once he did, and nothing once he raised
        #: it himself. A SPOKEN rung's floor, as `said`; an offer on another
        #: subject pays none. Named `held_by` "subject" when it held the bid.
        subject_p, subject_words, said_lately = (self._subject_pressure(candidate)
                                                 if rung in (rows.RUNG_WORDS, rows.RUNG_OPEN)
                                                 else (0.0, [], None))
        floor += subject_p
        #: **BRIEF 730 (3): A PRIVATE FOLLOW-UP IS HELD FOR HIM ALONE.** A
        #: follow-up flagged health, a person or work (`meta.private`) pays
        #: `followups.PRIVATE_W` on a spoken rung's floor while anyone else is
        #: present, and none when its subject is in the talk in hand (his
        #: ruling, answer 5: "It holds them, unless topics that are already in
        #: discussion"). Named `held_by` "private" when it held the bid.
        private_added, private_why = (self._private_term(candidate, present)
                                      if rung in (rows.RUNG_WORDS, rows.RUNG_OPEN)
                                      else (0.0, ""))
        floor += private_added
        #: **BRIEF 693b (2): AN ADDITION COSTS MORE AFTER A LONG REPLY.** The
        #: seconds the reply it follows spoke raise its floor
        #: (`afterthought.reply_cost`: nothing to the median reply, 2.7 a
        #: second past it), an ordinary term of the floor; a correction pays
        #: none. Named `held_by` "reply" when it is what held the bid.
        reply_s, reply_added = _reply_term(candidate)
        floor += reply_added
        #: BRIEF 756: an act on his words as he speaks pays for the ones before
        #: it in the utterance and for his looking away. Named `held_by`
        #: "react" when it is what held the act.
        react_added = react_term(candidate)
        floor += react_added
        #: BRIEF 632: the level's cut, as a (negative) term of the floor.
        engagement_cut = floor * (1.0 - bar_factor)
        floor -= engagement_cut
        #: BRIEF 387: AND NONE IN THE FIRST MINUTE AFTER BOOT. A rule, not a
        #: price: refused as `booting`, ahead of the economics, so it banks no
        #: pressure and epsilon cannot override it. A want pays none.
        booting = bool(wantless and self.boot_hold_left(now) > 0.0)
        #: **DESIGN 3.6's COMPARISON, AT LAST** (141 commit 1): `benefit = drive x (1 +
        #: gain) x welcome` against `intrude = cost x penalty x (1 - welcome)`. `act_p` is
        #: the first product already, so benefit is `act_p x welcome`; at a welcome of 0.5
        #: the inequality is `act_p > floor`, which is exactly what this gate compared
        #: before the term existed.
        #: **THE SUBJECT A REFRACTORY AND A ONE-ACT-PER-EPISODE RULE ARE KEYED BY** (task
        #: 142 Part 4, ruled 2026-10-05 after FOURTEEN composed rung-2 acts in ONE SECOND in
        #: front of Ryan, each a tone and an eye change). Both rules were guarded by
        #: `isinstance(who, str)`, and every untargeted act carries `who IS NULL` -- all 799
        #: remarks and 595 rung-2 acts in the store's life -- so neither rule had ever
        #: applied to any of them. A want about the ROOM still has a subject: the faculty
        #: that raised it. BRIEF 505: the subject is read above, for the
        #: episode's pressure; the refusal it keyed is gone.
        welcome = self._welcome_for(who, rung, episode)
        benefit = act_p * welcome
        intrude = floor * (1.0 - welcome)
        refusal = self._refuse(who=who, rung=rung,
                               now=now, depth=depth, speaking=speaking, act_p=act_p,
                               floor=floor, benefit=benefit, intrude=intrude,
                               booting=booting,
                               held_words=self._words_held(candidate, rung, episode))
        #: BRIEF 477: the said term HELD it when the same bid clears its rung
        #: without it (the economic refusals only; a rule is not a price).
        bare = floor - said_added
        held_by = ("said" if refusal in ("cost", "posterior") and said_added > 0.0
                   and act_p > bare and benefit > bare * (1.0 - welcome) else "")
        #: BRIEF 484: and the origin's own term, by the same test.
        bare = floor - bar
        if (not held_by and refusal in ("cost", "posterior") and bar > 0.0
                and act_p > bare and benefit > bare * (1.0 - welcome)):
            held_by = bar_by
        #: BRIEF 500: and the subject's, by the same test.
        bare = floor - subject_p
        if (not held_by and refusal in ("cost", "posterior") and subject_p > 0.0
                and act_p > bare and benefit > bare * (1.0 - welcome)):
            held_by = SUBJECT_HELD_BY
        #: BRIEF 730 (3): and a private follow-up's, by the same test.
        bare = floor - private_added
        if (not held_by and refusal in ("cost", "posterior") and private_added > 0.0
                and act_p > bare and benefit > bare * (1.0 - welcome)):
            held_by = PRIVATE_HELD_BY
        #: BRIEF 693b (2): and the reply's seconds, by the same test.
        bare = floor - reply_added
        if (not held_by and refusal in ("cost", "posterior") and reply_added > 0.0
                and act_p > bare and benefit > bare * (1.0 - welcome)):
            held_by = REPLY_HELD_BY
        #: BRIEF 756: and an act on his words, by the same test.
        bare = floor - react_added
        if (not held_by and refusal in ("cost", "posterior") and react_added > 0.0
                and act_p > bare and benefit > bare * (1.0 - welcome)):
            held_by = REACT_HELD_BY
        #: BRIEF 505 (2): and a wordless rung's own acts this episode.
        bare = floor - episode_added
        if (not held_by and refusal in ("cost", "posterior") and episode_added > 0.0
                and act_p > bare and benefit > bare * (1.0 - welcome)):
            held_by = EPISODE_HELD_BY
        decision = {
            "who": who, "rung": rung, "value": round(value, 4),
            "dampers": round(damper_total, 4), "damper_why": damper_why,
            "drive": round(drive, 4), "gain": round(gain, 4),
            #: BRIEF 698b: the ONE affect term. Its mood, need and taste factors
            #: and their `product` (`affect_terms`: readiness, share, night,
            #: taste_source / taste_of), `why` it applied or not, `applied`,
            #: the `factor` the value was multiplied by (the product, or 1.0)
            #: and the `value` it made; `value` above is the want's own.
            #: `gain` is the flat `GAIN_PRESENT` at an aimed present person.
            "affect": affect,
            #: BRIEF 711: the worth already inside `value` (a passing moment's
            #: shelf, the joins score, the kind's standing), for the row; the
            #: affect above multiplies after it.
            "worth": dict((getattr(candidate, "meta", None) or {}).get("worth") or {}) or None,
            #: BRIEF 712: the record's recent yield already inside `value`.
            "yield": dict((getattr(candidate, "meta", None) or {}).get("yield") or {}) or None,
            #: ON THE DECISION so a census can tell a want that cleared on its own
            #: value from one that cleared because it had been asking for ten minutes
            #: -- the two are the same `act` row otherwise.
            "pressure": round(pressure, 4),
            "act_p": round(act_p, 4), "depth": round(depth, 4),
            "floor": round(floor, 4), "penalty": round(float(availability_penalty), 4),
            #: 141: the draw and the two sides it decided, so a census can tell a refusal
            #: that was the PERSON'S from one that was the rung's price.
            "welcome": round(welcome, 4), "benefit": round(benefit, 4),
            "intrude": round(intrude, 4),
            "episode": episode, "act": refusal is None, "why": refusal or "act",
            "epsilon": False,
            #: BRIEF 367 (3b): whether this candidate had nothing to say, the
            #: key its act is counted under, and what that cost it (in `floor`).
            "wantless": wantless, "bid_key": bid_key,
            "empty_bid": round(empty_term, 4),
            #: BRIEF 374: the run's step this bid was priced at (want-less bids
            #: delivered before it and not taken up) and the hold's part of
            #: `empty_bid`.
            "empty_bid_step": run_step, "empty_bid_hold": round(run_hold, 4),
            #: BRIEF 756: an act on his words' own term of `floor`.
            "react_term": round(react_added, 4),
            #: BRIEF 380 (3): whether the hold was a due reaction's.
            "reaction_due": reaction_due,
            #: BRIEF 387: whether it fell inside the minute after boot.
            "booting": booting,
            #: BRIEF 477: the pressure of what it has said unprompted (`said`),
            #: what it added to this rung's bar (`said_added`, in `floor`), and
            #: `held_by` "said" when that term is what refused the bid.
            "said": round(said, 4), "said_added": round(said_added, 4),
            "held_by": held_by,
            #: BRIEF 481: what a fresh act at this (who, rung) added to `floor`.
            "recent_added": round(recent_added, 4),
            #: BRIEF 484: the origin's own pressure (in `floor`) and its name.
            "bar": round(bar, 4), "bar_by": bar_by if bar > 0.0 else "",
            #: BRIEF 500: the subject's pressure (in `floor`) and the words the
            #: offer shares with what was said.
            "subject_pressure": round(subject_p, 4), "subject_words": subject_words,
            #: BRIEF 716 (d): the line it weighs on, "said N min ago: <its
            #: line>" with its weight, when the said-lately subject term applies.
            "said_lately": _said_lately_words(said_lately),
            #: BRIEF 505 (2): what its acts this episode added (in `said_added`
            #: on a spoken rung, else on its own), and the subject they key.
            "episode_said": round(episode_said, 4), "episode_subject": subject,
            #: BRIEF 505 (4): THE WANT AND EVERY TERM OF THE FLOOR, BY NAME, so
            #: the occasion's row says why without a guess. `want` is `act_p`
            #: (value + pressure - dampers, times the gain); the floor is the
            #: sum of `pressures`.
            "want": round(act_p, 4),
            "pressures": {
                "rung_cost": round(self._cost_of(candidate, rung)
                                   * max(0.0, float(availability_penalty)), 4),
                "empty_bid": round(empty_term, 4),
                "said": round(said if spoken else 0.0, 4),
                "episode_said": round(episode_said, 4),
                "recent_act": round(recent_added, 4),
                (bar_by or "origin_bar"): round(bar, 4),
                SUBJECT_HELD_BY: round(subject_p, 4),
                ENGAGEMENT_TERM: round(-engagement_cut, 4),
            },
            #: BRIEF 632: the level it was priced at and the factor on its bar.
            "engagement": round(engagement, 4), "bar_factor": round(bar_factor, 4),
            "his_turn_factor": round(his_factor, 4),
        }
        if private_why:
            #: BRIEF 730 (3): on a flagged follow-up's decision only: what the
            #: private weight added (in `floor`) and why it did or did not.
            decision["private"] = round(private_added, 4)
            decision["private_why"] = private_why
            decision["pressures"][PRIVATE_HELD_BY] = round(private_added, 4)
        if continues_exchange(candidate):
            #: BRIEF 693b (2): the reply's seconds and what they added (in
            #: `floor`), on an afterthought's decision only.
            decision["reply_s"] = reply_s
            decision["reply_cost"] = round(reply_added, 4)
            decision["pressures"][REPLY_HELD_BY] = round(reply_added, 4)
            #: BRIEF 693c: why the mute did not hold it, or "".
            decision["mute_exempt"] = mute_exempt
        return decision

    def _commit(self, candidate: Any, decision: dict[str, Any]) -> dict[str, Any]:
        """BRIEF 505: `decide`'s writes, on the decision `price` made."""
        from mind.candidates import pressure_key

        who = decision.get("who")
        rung = int(decision.get("rung") or 0)
        episode = str(decision.get("episode") or "")
        subject = str(decision.get("episode_subject") or "")
        refusal = None if decision.get("act") else decision.get("why")
        key = pressure_key(candidate)
        now = self._clock()
        #: EPSILON OVERRIDES THE ECONOMIC REFUSALS AND ONLY THOSE. `posterior` and
        #: `cost` are both "the robot judged it not worth doing", which is exactly
        #: the judgement exploration exists to re-test; `resting`, `speaking`,
        #: `booting` and `rung_not_built` are RULES, and an exploration that
        #: overrode one would be exploring the robot's own constraints rather
        #: than the person's welcome. (BRIEF 505: `acted_this_episode` is a
        #: price now, so a `cost` it caused is re-tested like any other.)
        if refusal in ("posterior", "cost") and self._epsilon(who):
            decision.update(act=True, why="epsilon", epsilon=True)
        if decision["act"]:
            #: BRIEF 505 (2): the act's instant, which prices what follows.
            self._acted.setdefault((subject, rung, episode), []).append(float(now))
            #: BRIEF 690: the stamp and the want, so an unheard outcome can
            #: take the charge back (`words_done`); and (4) the words call is
            #: pending until its perform returns.
            decision["acted_at"] = float(now)
            decision["want_key"] = key
            if rung in (rows.RUNG_WORDS, rows.RUNG_OPEN) and getattr(self, "track_words", False):
                pending = getattr(self, "_words_pending", None)
                if pending is None:
                    pending = self._words_pending = {}
                pending[key] = episode
            if len(self._acted) > EPISODE_ACTS_KEPT:
                self._acted.pop(next(iter(self._acted)))
            self.draws += 1
        else:
            self.refused[decision["why"]] = self.refused.get(decision["why"], 0) + 1
        #: **THE ACCRUAL, ON `cost` AND ON NOTHING ELSE** (139.2). `cost` is the one
        #: refusal that means "wanted, and not enough for this rung", which is design
        #: 3.4's "below threshold"; `resting`, `speaking`, `refractory`,
        #: `acted_this_episode` and `rung_not_built` are RULES, and a want that
        #: accumulated through them would be integrating the robot's constraints
        #: rather than its own wanting. `posterior` is excluded too: no drive at all
        #: is not a want held back, it is no want. Read `decision["why"]` rather than
        #: `refusal`, so an epsilon exploration that overrode the refusal does not
        #: also bank pressure for it.
        if decision["why"] == "cost":
            self._moment.press(key, now=now)
        return decision

    # ---- the pieces ---------------------------------------------------

    def _reset_empty_bid_run(self) -> str | None:
        """BRIEF 374: end the want-less run if he took a bid up, spoke to the
        robot, or somebody arrived SINCE ITS LAST BID. Returns the cause.

        **READ OFF THE ROWS, NOT WIRED AS CALLBACKS**, for the refractory's
        reason: the rows are the record, and a hook nobody drives is the
        green-and-unreachable shape this codebase has paid for twice. Three
        reads, and only while a run is going:

        * `state.social.last_bid`'s `taken_up_at` (355's take-up stamp);
        * his last turn by `inner_life.since_his_turn_s` -- the one reader of
          "a turn of his" (`HIS_TURN_SOURCES`), so the robot's own remark is not;
        * perception's newest `arrival:*` wake (`inner_life._newest_arrival`).

        Each is compared against the run's last bid on the WALL clock, which is
        what every one of them is stamped in. An unreadable row resets nothing.
        """
        from . import empty_bid, last_bid

        run = self._moment.empty_bid_run()
        last = run.get("last_at")
        if not run.get("step") or last is None:
            return None
        wall = self._wall()
        cause: str | None = None
        try:
            kept = last_bid.read(self._store) or {}
            up = kept.get("taken_up_at")
            if kept.get("taken_up") and isinstance(up, (int, float)) and up >= last:
                cause = empty_bid.RESET_TAKE_UP
            if cause is None:
                from ..mind_loop.inner_life import _newest_arrival, since_his_turn_s

                since = since_his_turn_s(self._store, now=wall)
                if since is not None and wall - since >= last:
                    cause = empty_bid.RESET_ADDRESSED
                if cause is None:
                    ts, _kind = _newest_arrival(self._store)
                    at = _epoch(ts) if ts else 0.0
                    if at and at >= last:
                        cause = empty_bid.RESET_ARRIVAL
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("gate: the empty-bid run's resets could not be read",
                        exc_info=True)
            return None
        if cause is not None:
            self._moment.reset_empty_bid_run(cause, at=wall)
        return cause

    def _dampers(self, *, now: float, muted: bool, unmuted_at: float | None,
                 speaking: bool, his_turn: bool = True,
                 his_scale: float = 1.0, overheard: bool = False) -> tuple[float, str]:
        """The dampers this gate applies, and the one that gets the blame.

        `mind/gate.py`'s `dampers` is the mind loop's, keyed to its own state
        shape; what this needs is the subset the social path has evidence for, and
        naming the blamed one is the half that makes a refusal readable.
        """
        total, why = 0.0, ""
        if muted:
            #: NOT A VETO. Mute means stop listening (RYAN-DECISIONS 27), so the
            #: robot is quieter while muted and not silent -- rungs 0 to 3 remain
            #: available and only speech, which this task cannot reach, is blocked.
            total += POST_UNMUTE_DAMPER
            why = "muted"
        elif unmuted_at is not None:
            #: The unmute is not an invitation, and the quiet after it FADES
            #: (brief 695): `POST_UNMUTE_DAMPER` halving every
            #: `POST_UNMUTE_HL_S` from the unmute, no window and no cut-off.
            #: BRIEF 695b: and ENDS at his first turn to it after the unmute
            #: (his turn's age under the unmute's): the his-turn damper's
            #: own memoised read, no other.
            since_unmute = now - unmuted_at
            since_his = self._his_turn_since(now)
            spoke = since_his is not None and since_his < since_unmute
            post = 0.0 if spoke else post_unmute_damper(since_unmute)
            total += post
            #: Blamed while the decision row shows it (`dampers` is kept to 4
            #: places), so a refusal hours later is not put on an unmute whose
            #: share of the arithmetic has faded to nothing.
            if round(post, 4) > 0.0:
                why = "post_unmute"
        if speaking:
            total += gate_math.W_CONVERSING
            why = why or "speaking"
        #: **TASK 139.3: TOLD_SILENT REACHES THE INITIATE PATH AT LAST.** Until this, the
        #: 26-unit damper and `TOLD_SILENT_RE` lived in the mind loop and the gate the robot
        #: would initiate through had never read them -- so a person who said "not now"
        #: damped nothing here, and pressure did not need to outlast told_silent because
        #: told_silent was not there (results 139 s7d's finding). GLOBAL, from route's one
        #: stamp: `capture_told_silent` writes a single `told_silent_at` with no person in
        #: it, and design section 7 prices "told_silent 26 decaying at 600 s" with no person
        #: either. "Not now" in a room is about the room.
        #: **TASK 202 / RYAN-DECISIONS 85: HIS TURN'S RECENCY.** Added here and
        #: not left in the inner life, because this gate is now the one place
        #: every want is priced -- a mull included -- and a door inside one
        #: faculty is the second decider 83 removed.
        #: BRIEF 646: not on an afterthought (`continues_exchange`).
        #: BRIEF 632: times `1 - level` on a spoken rung it starts (ruling (a)).
        his = self._his_turn_damper(now) * float(his_scale) if his_turn else 0.0
        if his > 0.0:
            total += his
            why = why or "his_turn"
        #: **BRIEF 898 (decision 380): TALK IT OVERHEARD, BESIDE HIS TURN.** How
        #: much speech not said to it there was lately, each utterance's
        #: seconds decayed by its age (`social.overheard_half_life_s`), as a
        #: weight saturating at `overheard_talk.W_OVERHEARD`
        #: (`overheard_talk.damper`). On a spoken line it STARTS only
        #: (`overheard`). A weight and never a refusal: pressure outweighs it.
        #: Talk before his newest arrival is not counted.
        heard = self._overheard_damper(now) if overheard else 0.0
        if heard > 0.0:
            total += heard
            #: Blamed while the row shows it (4 places), as the unmute's.
            if round(heard, 4) > 0.0:
                why = why or overheard_talk.DAMPER_WHY
        told = self._told_silent_damper(now)
        if told > 0.0:
            total += told
            #: TOLD_SILENT TAKES THE BLAME WHEN IT IS PRESENT, before mute and speaking,
            #: because it is the largest damper the gate applies (26 against 20 and 10) and
            #: `damper_why` exists so a census can read WHY the robot stayed quiet. A
            #: refusal blamed on `post_unmute` while a told_silent dominated the arithmetic
            #: would send a reader to the wrong rule.
            why = "told_silent"
        return total, why

    def _said_pressure(self, now: float) -> float:
        """BRIEF 477: `mind.reach_out.pressure_of`, aged on the WALL clock.

        The lines are stamped in wall seconds (`perform._words`' `row_at`), so
        they are aged against `self._wall()` for `_told_silent_damper`'s reason.
        ONE READ PER TICK, memoised on the monotonic instant the same way.
        """
        cached = self._said_cache
        if cached is not None and cached[0] == now:
            return cached[1]
        from mind import reach_out

        value = reach_out.pressure_of(self._store, now=self._wall())
        self._said_cache = (now, value)
        return value

    def _origin_bar(self, candidate: Any) -> tuple[float, str]:
        """BRIEF 484: `(term, name)` for the candidate's origin, else `(0.0, "")`.

        The origin is the agenda's (`meta.origin`, or `why` on a held
        candidate, whose meta is not kept). Read on the WALL clock (the stamps
        are wall seconds) and memoised per instant. Never raises.
        """
        if getattr(candidate, "source", "") != "agenda":
            return 0.0, ""
        meta = getattr(candidate, "meta", None) or {}
        origin = str(meta.get("origin") or getattr(candidate, "why", "") or "")
        entry = ORIGIN_BARS.get(origin)
        if entry is None:
            return 0.0, ""
        module, reader, name = entry
        wall = self._wall()
        cached = self._origin_bar_cache.get(origin)
        if cached is not None and cached[0] == wall:
            return cached[1], name
        try:
            import importlib

            value = float(getattr(importlib.import_module(module), reader)(
                self._store, now=wall))
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("gate: the %s pressure could not be read", origin, exc_info=True)
            value = 0.0
        value = max(0.0, value)
        self._origin_bar_cache[origin] = (wall, value)
        return value, name

    def _subject_pressure(self, candidate: Any) -> tuple[float, list[str], Any]:
        """BRIEF 500 (1): `(pressure, shared words, said)` of what the
        conversation has said on this offer's subject (`mind.subject`). Read
        on the WALL clock (the turns are stamped in it). The lines are re-read
        only when a newer turn has landed. Never raises.

        BRIEF 650: the lines matched against the offer's words are the ones
        `ahead_of_tick` matched on the worker thread (`_subject_found`); here
        they are only aged (`subject.pressure_from`). An offer nothing matched
        ahead (one first weighed in this tick, or lines newer than the ones
        matched) is matched here once and kept for the rest of the tick.

        BRIEF 716 (a): AND BY MEANING. The lines the meaning tick found near
        this offer's item (`subject.MEANING_STATE`, read ahead of the tick)
        weigh as matches of the same weight and half-lives, less any already
        matched by words; `said` is the line weighing most (716 (d))."""
        from mind import subject

        offer = self._offer_words(candidate)
        wall = self._wall()
        try:
            lines = self._conversation_lines(wall)
            found = list(self._matched(lines, offer)) if offer else []
            ids = self._meaning_ids(candidate)
            if ids:
                found += subject.meaning_matches(lines, ids, lexicon=self._subject_lexicon,
                                                 skip=[m[0] for m in found])
            if not found:
                return 0.0, [], None
            p, words = subject.pressure_from(found, now=wall)
            return p, words, subject.said_lately(lines, found, now=wall)
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("gate: the subject pressure could not be read", exc_info=True)
            return 0.0, [], None

    def _private_term(self, candidate: Any, present: Any) -> tuple[float, str]:
        """BRIEF 730 (3): `(weight, why)` for a flagged follow-up; `(0, "")`
        for any other candidate. The flag rides the candidate (`meta.private`)
        and whether its subject is in the talk in hand was matched ahead of the
        tick (`_in_talk`), so this reads no row. Never raises."""
        meta = getattr(candidate, "meta", None) or {}
        flag = str(meta.get("private") or "")
        if not flag:
            return 0.0, ""
        try:
            from mind.followups import PRIVATE_W

            target = getattr(candidate, "target", None)
            here = [p for p in (present or ()) if isinstance(p, str) and p]
            others = ([p for p in here if p != target] if isinstance(target, str) and target
                      else here[1:] if len(set(here)) > 1 else [])
            if not others:
                return 0.0, f"{flag}: no one else here"
            key = self._offer_key(candidate)
            in_talk = self._in_talk.get(key)
            if in_talk is None:
                in_talk = self._subject_in_talk(candidate)
            if in_talk:
                return 0.0, f"{flag}: its subject is in the talk"
            return float(PRIVATE_W), f"{flag}: someone else is here"
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("gate: the private weight could not be read", exc_info=True)
            return 0.0, ""

    def _subject_in_talk(self, candidate: Any) -> bool:
        """BRIEF 730 (3): is the offer's subject in the talk in hand: a line
        of the robot's, or a turn of his, of the last `TALK_IN_HAND_S` on it
        by 716's words matcher? Raises."""
        from mind import subject

        wall = self._wall()
        offer = self._offer_words(candidate)
        if not offer:
            return False
        self._conversation_lines(wall)
        since = wall - TALK_IN_HAND_S
        lexicon = getattr(self, "_subject_lexicon", None)
        for turn in getattr(self, "_subject_turns", None) or ():
            if float(turn.get("at") or 0.0) < since:
                continue
            said = subject.words(turn.get("text"))
            if said and subject.match_words(said, offer, lexicon):
                return True
        return False

    def _meaning_ids(self, candidate: Any) -> frozenset[int]:
        """BRIEF 716 (a): the spoken lines near this offer's item in meaning,
        from the row read ahead of the tick. Never raises."""
        from mind.candidates import ref_for

        from mind import subject

        meta = getattr(candidate, "meta", None) or {}
        ident = str(meta.get("agenda_id") or "")
        if not ident:
            return frozenset()
        try:
            return subject.meaning_ids(getattr(self, "_meaning_row", None), ref_for(ident))
        except Exception:  # noqa: BLE001 - an unread table is no meaning match
            return frozenset()

    def _matched(self, lines: list[dict[str, Any]], offer: frozenset[str]) -> list[Any]:
        """BRIEF 650: the offer's `subject.subject_matches` over `lines`, kept
        by the offer's words until newer lines are read. Raises."""
        from mind import subject

        sig = _words_sig(offer)
        found = self._subject_found.get(sig)
        if found is None:
            found = subject.subject_matches(lines, offer, lexicon=self._subject_lexicon)
            self._subject_found[sig] = found
        return found

    def _conversation_lines(self, wall: float) -> list[dict[str, Any]]:
        """The live session's lines, cached on its newest turn id. Raises.

        BRIEF 911s: in the tick after `ahead_of_tick`, the lines it matched
        on the worker (`_lines_ahead`), weighed at the tick's own instant as
        910's overheard reading is: the tick's newest-id read was the
        prefetch's, and a turn landing while the worker matched made it newer
        than the matched lines, so every offer was re-matched ON THE LOOP
        (588 ms at 2026-12-09 07:21:58Z, 891 ms on 12-08)."""
        from mind import interests, subject

        ahead = self._lines_ahead
        if ahead is not None:
            return ahead
        session = interests.live_session()
        cached = self._subject_newest
        if cached is not None and cached[0] == wall:
            newest = cached[1]
        else:
            newest = subject.newest_turn_id(self._store, session=session)
            self._subject_newest = (wall, newest)
        held = self._subject_lines
        if held is not None and held[0] == newest:
            return held[1]
        turns = subject.read_turns(self._store, now=wall, session=session)
        lines = subject.lines_of(turns)
        #: BRIEF 730 (3): the turns themselves, his and its own, for the talk
        #: in hand (`_subject_in_talk`), kept with the lines they made.
        self._subject_turns = turns
        #: BRIEF 504: the one matcher's lexicon, read when the lines are.
        lexicon = subject.lexicon(self._store)
        #: BRIEF 650: what was matched against the old lines goes with them.
        self._subject_found = {}
        self._subject_lexicon = lexicon
        self._subject_lines = (newest, lines)
        return lines

    def _offer_texts(self, candidate: Any) -> list[str]:
        """BRIEF 500 -> 716: the texts an offer would raise, by the one
        speller (`subject.offer_texts`). Never raises."""
        from mind import subject

        return subject.offer_texts(self._store, getattr(candidate, "meta", None) or {})

    @staticmethod
    def _offer_key(candidate: Any) -> str:
        """The offer's own identity (its agenda row, its store key, its
        subject); `pressure_key` is per origin and would merge two items."""
        from mind.candidates import pressure_key

        meta = getattr(candidate, "meta", None) or {}
        return "|".join([*(str(meta.get(k) or "") for k in ("agenda_id", "store_key",
                                                            "subject", "event_text")),
                         pressure_key(candidate)])

    def _offer_words(self, candidate: Any) -> frozenset[str]:
        """BRIEF 500: the content words of what an offer would raise
        (`_offer_texts`). Memoised per instant by the offer's key. Never
        raises. BRIEF 650: each text's words as `ahead_of_tick` made them on
        the worker thread (`_text_words`, the same pure `subject.words`), and
        the offer noted for the next one."""
        from mind import subject

        key = self._offer_key(candidate)
        if self._matching_ahead:
            self._offers_seen[key] = candidate
        wall = self._wall()
        cached = self._offer_words_cache.get(key)
        if cached is not None and cached[0] == wall:
            return cached[1]
        found = subject.union(*(self._words_of(t) for t in self._offer_texts(candidate) if t))
        if len(self._offer_words_cache) > 256:
            self._offer_words_cache.clear()
        self._offer_words_cache[key] = (wall, found)
        return found

    def _words_of(self, text: str) -> frozenset[str]:
        """`subject.words(text)`, from what `ahead_of_tick` made of it."""
        got = self._text_words.get(text)
        if got is None:
            from mind import subject

            got = subject.words(text)
            if self._matching_ahead:
                #: Kept for the rest of the tick (price, then decide).
                self._text_words[text] = got
        return got

    # ---- BRIEF 650: the subject matching, ahead of the tick ------------

    def ahead_of_tick(self) -> None:
        """BRIEF 650: on the moment's worker thread, BEFORE the read-ahead's
        prefetch (`MomentTask._tick_read_ahead`): what the tick's subject
        pressure would match on the loop, matched here.

        The offers are those the next tick will weigh: the ones the last
        pricing tick weighed, every agenda item and every held want. For each,
        its notes' reads are held in the read-ahead (`_hold_offer_notes`, so
        the tick's `note_for_key` is served -- a closed curiosity's row was
        read on the loop), its texts' words are made, and the conversation's
        lines (read here when a newer turn has landed) are matched against
        its words. The tick then only ages what matched (`_subject_pressure`);
        its answer is the one it would have computed, since the matching and
        the words are pure and keyed by what they are made of. Never raises.
        """
        #: BRIEF 898: the overheard-talk damper's reads, held from the first
        #: tick (also from `MomentTask._before_tick`; one slot each).
        from mind.interests import live_session

        overheard_talk.hold_ahead(self._store, live_session())
        #: BRIEF 911s: the lines are read and matched afresh here.
        self._lines_ahead = None
        #: BRIEF 910: and the reading made HERE, off the loop: its parse of
        #: up to 1,800 stamps held the loop 210 ms inside the tick (gx10-1
        #: 12-09 06:21:28Z, `epoch` <- `read_spans`).
        self._overheard_ahead = None
        try:
            self._overheard_ahead = overheard_talk.reading(
                self._store, now=self._wall(), session=live_session())
        except Exception:  # noqa: BLE001 - the tick reads it itself
            log.warning("gate: the overheard talk could not be read ahead of the tick",
                        exc_info=True)
        try:
            from mind import subject

            self._matching_ahead = True
            wall = self._wall()
            if self._offers_seen:
                self._offers_known, self._offers_seen = self._offers_seen, {}
            offers = {**self._offers_known, **self._upcoming_offers(wall)}
            self._hold_offer_notes(list(offers.values()))
            self._hold_record_reads(list(offers.values()))
            lines = self._conversation_lines(wall)
            made: dict[str, frozenset[str]] = {}
            for candidate in offers.values():
                texts = [t for t in self._offer_texts(candidate) if t]
                for text in texts:
                    if text not in made:
                        made[text] = self._text_words.get(text) or subject.words(text)
                offer = subject.union(*(made[t] for t in texts))
                if offer:
                    self._matched(lines, offer)
            self._text_words = made
            #: BRIEF 730 (3): a private follow-up's subject against the talk
            #: in hand, matched here and not in the tick.
            self._in_talk = {}
            for key, candidate in offers.items():
                if (getattr(candidate, "meta", None) or {}).get("private"):
                    self._in_talk[key] = self._subject_in_talk(candidate)
            #: BRIEF 716 (a): the meaning tick's table, read here, off the loop.
            from mind.common import read_state

            self._meaning_row = read_state(self._store, subject.MEANING_STATE)
            #: BRIEF 911s: the tick weighs THESE lines and what was matched
            #: against them (`_conversation_lines`), never a newer read.
            self._lines_ahead = lines
        except Exception:  # noqa: BLE001 - the tick matches what is not ready
            log.warning("gate: the subject matching could not be done ahead of the tick",
                        exc_info=True)

    def after_tick(self) -> None:
        """BRIEF 911s: the tick `ahead_of_tick` went ahead of is over: what it
        matched is not held past it (`_lines_ahead`). Never raises."""
        self._lines_ahead = None

    def _upcoming_offers(self, wall: float) -> dict[str, Any]:
        """BRIEF 650: the wants a tick drains or flushes before it weighs
        them -- every agenda item as `agenda.to_candidate` makes it, and the
        held queue as `_initiate` resolves it -- by offer key. Reads only."""
        from mind.candidates import from_row, resolve_refs
        from mind.common import read_state

        from mind import agenda

        row = read_state(self._store, agenda.STATE)
        items = [r for r in ((row or {}).get("items") or ()) if isinstance(r, Mapping)]
        found = [c for c in (agenda.to_candidate(r, now=wall) for r in items) if c]
        items = [r for r in items if r.get("id")]
        held = [c for c in (from_row(e) for e in list(getattr(self._moment, "_held", ())))
                if c]
        if held:
            found += resolve_refs(held, items)
        return {self._offer_key(c): c for c in found}

    def _hold_offer_notes(self, offers: list[Any]) -> None:
        """BRIEF 650: hold each offer's curiosity row read (`note_for_key`'s
        `get`) in the read-ahead, so this tick's prefetch takes it; a slot
        whose offer is gone is released. Nothing on a plain store."""
        from ..store.read_ahead import ReadAhead

        if not isinstance(self._store, ReadAhead):
            return
        from mind import reach, residents

        #: BRIEF 730: a producer's note is read off its one row, held here.
        rows_of = reach.NOTE_ROWS
        want: dict[str, str] = {}
        for candidate in offers:
            key = str((getattr(candidate, "meta", None) or {}).get("store_key") or "")
            if key.startswith(residents.CURIOSITY_PREFIX):
                want[f"{OFFER_NOTE_SLOT}{key}"] = key
            for prefix, row in rows_of.items():
                if key.startswith(prefix):
                    want[f"{OFFER_NOTE_SLOT}{row}"] = row
        for slot in self._note_slots - set(want):
            self._store.release(slot)
        for slot, key in want.items():
            self._store.hold(slot, "get", "state", key)
        self._note_slots = set(want)

    def _hold_record_reads(self, offers: list[Any]) -> None:
        """BRIEF 798 (2): on the worker thread, before the prefetch: hold the
        `get` of every curiosity record a tick reads by a key it only finds in
        the tick -- each agenda item's source (`agenda.drop_closed_sources`,
        under every `agenda.load`) and each want's record, through every
        `merged_into` hop `topics.follow` takes (`_taste_of`'s
        `residents._raw`). A record that was merged, resolved or dropped is
        not in the held scan of the live rows, so before this its row was read
        on the loop inside `serving()` (794: 19 warnings; 301 ms at the 22:34Z
        boot). The hops are read here, off the loop, as `follow` reads them.
        Never raises; nothing on a plain store."""
        from ..store.read_ahead import ReadAhead

        if not isinstance(self._store, ReadAhead):
            return
        try:
            from mind.common import read_state

            from mind import agenda, residents, topics

            prefix = residents.CURIOSITY_PREFIX
            row = read_state(self._store, agenda.STATE)
            items = [r for r in ((row or {}).get("items") or ()) if isinstance(r, Mapping)]
            keys = {agenda.source_of(r) for r in items} - {""}
            for source in [*(dict(getattr(c, "meta", None) or {}) for c in offers), *items]:
                for name in RECORD_KEY_FIELDS:
                    key = str(source.get(name) or "")
                    if key.startswith(prefix):
                        keys.add(key)
            want: dict[str, str] = {}
            for key in sorted(keys):
                current = key
                for _ in range(FOLLOW_HOPS):
                    want[f"{RECORD_SLOT}{current}"] = current
                    got = residents._raw(self._store, current)
                    nxt = str((got or {}).get(topics.MERGED_INTO_FIELD) or "")
                    if not nxt or f"{RECORD_SLOT}{nxt}" in want:
                        break
                    current = nxt
            for slot in self._record_slots - set(want):
                self._store.release(slot)
            for slot, key in want.items():
                self._store.hold(slot, "get", "state", key)
            self._record_slots = set(want)
        except Exception:  # noqa: BLE001 - the tick reads what is not held
            log.warning("gate: the records' reads could not be held ahead of the tick",
                        exc_info=True)

    def _his_turn_damper(self, now: float) -> float:
        """`W_HIS_TURN`, fading linearly to nothing by `HIS_TURN_FADE_S`. 202.

        **THE READER IS THE INNER LIFE'S `since_his_turn_s` AND NOT A QUERY
        TYPED HERE**, which is CLAUDE.md's rule about a check a tracked tool
        can already answer. That function carries the one thing this must not
        get wrong: `role='user'` IS NOT HIS TURN -- the social layer writes
        `role='user'` rows with `source='social'`, so a reader that took them
        for his would let the robot's own remark damp its own next want. The
        quiet gate paid exactly that on 2026-10-13, reading his quiet as 255 s
        when his last voice turn was 71 minutes old.

        **`None` IS NO CONSTRAINT, not "he has never spoken"**, which is the
        permissive direction the source function chose and the one that
        matches a gate with no such term at all: an unreadable `turns` table
        must not damp every want for ever.

        ONE READ PER TICK, memoised on the monotonic instant exactly as
        `_told_silent_damper` is and for its reason: a tick decides every
        candidate the drain produced (207 on gx10-1's store) and this is a
        store query each time. Keyed on `now` rather than timed out, so it
        cannot serve a stale answer into a later tick.
        """
        since = self._his_turn_since(now)
        if since is not None and since < HIS_TURN_FADE_S:
            return W_HIS_TURN * (1.0 - since / HIS_TURN_FADE_S)
        return 0.0

    def _overheard_damper(self, now: float) -> float:
        """BRIEF 898: `overheard_talk.damper_now` on the wall clock, in the
        live session, memoised on the monotonic instant: ONE READ PER TICK.
        0.0 when it cannot be read. Never raises."""
        cached = self._overheard_cache
        if cached is not None and cached[0] == now:
            return cached[1]
        value = 0.0
        try:
            ahead = self._overheard_ahead
            if ahead is not None:
                #: BRIEF 910: read on the worker; weighed at the tick's instant.
                value = overheard_talk.damper_of(ahead, now=self._wall())
            else:
                from mind.interests import live_session

                value = overheard_talk.damper_now(self._store, now=self._wall(),
                                                  session=live_session())
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("moment: the overheard talk could not be read", exc_info=True)
            value = 0.0
        self._overheard_cache = (now, value)
        return value

    def _his_turn_since(self, now: float) -> float | None:
        """Seconds since his last turn IN THE LIVE SESSION (`inner_life.
        since_his_turn_s` with `interests.live_session()`, on the wall clock:
        a bench or `reachy-iv` turn is not his turn), memoised on the
        monotonic instant: ONE READ PER TICK for the his-turn damper and the
        post-unmute damper's end (brief 695b). None when he has none or it
        cannot be read. Never raises."""
        cached = self._his_since_cache
        if cached is not None and cached[0] == now:
            return cached[1]
        since: float | None = None
        try:
            from mind.interests import live_session

            from ..mind_loop.inner_life import since_his_turn_s

            since = since_his_turn_s(self._store, now=self._wall(),
                                     session=live_session())
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("moment: his turn's recency could not be read", exc_info=True)
            since = None
        self._his_since_cache = (now, since)
        return since

    def _told_silent_damper(self, now: float) -> float:
        """Route's `told_silent_at`, decayed, in the gate's units. 0.0 when absent.

        **THE STAMP IS IN WALL SECONDS AND THIS AGES IT AGAINST `self._wall()`.**
        `capture_told_silent` is called with the mind loop's `now`, and `loop.py:292` is
        `clock or time.time`, so the stamp is epoch seconds. `self._clock` here is
        MONOTONIC. Ageing it against the monotonic clock would read a fresh boot's few
        hundred seconds against an epoch stamp, make the age hugely negative, clamp to 0 and
        return the FULL 26 for ever -- or, the other way on a long-running process, make it
        decades and underflow the scale to nothing, so **the damper would silently not
        exist**. Green offline either way: the clock-domain crossing CLAUDE.md records at
        0019's `strftime('%s','now')` and at 138's cap, in the one damper whose absence
        nobody would notice until Ryan said "not now" and the robot carried on bidding.

        ONE READ PER TICK, memoised on the monotonic instant: a tick decides every candidate
        the drain produced -- 207 on gx10-1's store -- and `route.load` is a state read each
        time. The memo is keyed on `now` rather than timed out, so it cannot serve a stale
        answer into a later tick.
        """
        cached = self._told_silent_cache
        if cached is not None and cached[0] == now:
            return cached[1]
        value = 0.0
        try:
            from mind import route as route_engine
            state = route_engine.load(self._store, self._wall())
            stamp = state.get("told_silent_at")
            if isinstance(stamp, (int, float)) and float(stamp) > 0.0:
                age = max(0.0, self._wall() - float(stamp))
                scaled = gate_math.W_TOLD_SILENT * gate_math.half_life_scale(
                    gate_math.TOLD_SILENT_HL_S, age)
                #: Route's own floor: under it the damper is GONE rather than a small
                #: number, so "quiet because he said so" and "quiet for no reason" are not
                #: the same state for a census.
                value = scaled if scaled >= gate_math.TOLD_SILENT_FLOOR else 0.0
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("gate: told_silent could not be read", exc_info=True)
            value = 0.0
        self._told_silent_cache = (now, value)
        return value

    def _welcome_for(self, who: Any, rung: int, episode: str) -> float:
        """design 3.6's `welcome`: `P(p receives rung r well)`, ONE draw per episode.

        **TASK 141 COMMIT 1 BUILT THIS. `welcome` was in design 3.6's formula, named in
        three comments here, given a prior (`PRIOR_ALPHA`/`PRIOR_BETA`, reported in
        `describe()`) -- and NOTHING EVER DREW IT.** `grep betavariate` over `brain/` and
        `mind/` was empty; the gate compared `act_p > cost x penalty`, which is 3.6's
        comparison only at a welcome of exactly 0.5. So the term was the sixth piece of this
        phase declared and unwired, after the words job, the social stack, `pressure=0.0`,
        the availability penalty and told_silent.

        **AT THE PRIOR'S MEAN THE DECISION IS UNCHANGED**, which is what makes this safe to
        land on an armed robot: Beta(4, 4) has mean 0.5, and `benefit > intrude` with
        `w = 0.5` reduces to `act_p > floor` exactly. What the draw adds is VARIANCE -- the
        robot is sometimes bolder and sometimes shyer with the same drive -- and, once 141's
        posteriors feed it, a per-person mean that moves with how its acts have landed.

        ONE DRAW PER `(who, rung, episode)`, cached: a draw per candidate would let a
        person's welcome be re-rolled until it said yes, which is the opposite of learning.
        An untargeted want has no person, so it draws per `(rung, episode)` under the
        shared prior -- rhythm's deviations are about the room.

        WITH NO RNG THE MEAN IS USED rather than a draw, so every test that builds a gate
        with `rng=None` sees today's arithmetic exactly, and a sequence that wants to see
        the variance passes a seeded `random.Random`.
        """
        key = (str(who) if isinstance(who, str) else "-", int(rung), str(episode))
        cached = self._welcome.get(key)
        if cached is not None:
            return cached
        alpha, beta = self._welcome_params(who, rung)
        if self._rng is None:
            drawn = alpha / (alpha + beta)
        else:
            try:
                drawn = float(self._rng.betavariate(alpha, beta))
            except Exception:  # noqa: BLE001 - a draw never costs a decision
                log.warning("gate: the welcome draw failed", exc_info=True)
                drawn = alpha / (alpha + beta)
        drawn = min(1.0, max(0.0, drawn))
        self._welcome[key] = drawn
        #: `self.draws` COUNTS ACTS and keeps doing so -- my first version incremented it
        #: here too, which doubled it (a `NO_DAILY_CAP` test asserting 30 read 60) and would
        #: have made "draws" mean two things in one counter. The welcome draws are counted
        #: by `len(self._welcome)` in `describe()` under their own name.
        return drawn

    def _welcome_params(self, who: Any, rung: int) -> tuple[float, float]:
        """The Beta the draw comes from: **this person's own INITIATED posterior**.

        RYAN-DECISIONS 26.1's "warm": Beta(4, 4), mean 0.5, learning downward from "not
        now". A STRANGER SITS ON IT at every rung (26.3), so there is no per-class prior and
        no rung at which being unknown is itself a refusal. TASK 141 COMMIT 2 replaces
        commit 1's `del who, rung` with the person's own posterior once it has
        `PER_PERSON_ROWS` outcomes, and the shared prior remains the answer for everybody
        else -- which is most people, most of the time, and is why this is safe on an armed
        robot: the arithmetic at the prior is unchanged.

        **INITIATED AND NEVER ANSWERED, because this gate only ever decides initiations.**
        Reading the answered posterior here is the one inference design 3.4 refuses: a
        person who answers the robot warmly would teach it to interrupt him.

        The RUNG is the context cell, which is the only context today. A cell needs
        `PER_PERSON_ROWS` rows of its OWN before it is used, so a person with thirty
        outcomes spread over three rungs reads their pooled posterior and not a cell of
        ten; `receptivity.posterior` applies that hierarchy and this passes the cell.
        """
        try:
            return receptivity.posterior(
                self._store, who, receptivity.KIND_INITIATED,
                context=f"rung{int(rung)}")
        except Exception:  # noqa: BLE001 - an unreadable posterior is the shared prior
            log.warning("gate: the initiated posterior could not be read",
                        exc_info=True)
            return PRIOR_ALPHA, PRIOR_BETA

    def _gain(self, who: Any, present: list[str]) -> float:
        """The gain, which is applied AFTER the drive's own max.

        A stranger sits on the shared prior, so `who` being unknown changes
        nothing here; the only thing presence buys is the availability penalty's
        absence, and that penalty lives in the candidate's value rather than here.

        BRIEF 698b: the flat `GAIN_PRESENT` at a present person, 0 otherwise.
        698's affect product on this gain is REPLACED by the product on every
        want's value (`price`, `affect_why`), so it is applied once.
        """
        if who is None or who not in present:
            return 0.0
        return GAIN_PRESENT

    def _affect(self, candidate: Any = None) -> dict[str, Any]:
        """BRIEF 698: `affect_terms` over the mood and need rows, ONE READ PER
        TICK (memoised on the monotonic instant, as `_said_pressure`); BRIEF
        707: and this candidate's taste (`_taste_of`). Never raises: an
        unread row is a term of 1.0."""
        now = self._clock()
        cached = getattr(self, "_affect_cache", None)
        if cached is None or cached[0] != now:
            from mind.common import read_state

            from mind import agenda, spent, subject
            from mind import mood as mood_mod

            rows_read: dict[str, Any] = {}
            #: BRIEF 943 (d): the goals' standing row, never the whole one.
            for name in (mood_mod.STATE, NEED_STATE, agenda.STATE, spent.STATE,
                         subject.GOALS_STANDING_STATE, DRIVES_STATE):
                try:
                    rows_read[name] = read_state(self._store, name)
                except Exception:  # noqa: BLE001 - a reading never costs a decision
                    log.warning("gate: the %s row could not be read", name, exc_info=True)
                    rows_read[name] = None
            cached = (now, rows_read, {})
            self._affect_cache = cached
        _at, rows_read, tastes = cached
        from mind.candidates import pressure_key

        from mind import mood as mood_mod

        key = pressure_key(candidate) + "|" + str(
            ((getattr(candidate, "meta", None) or {}).get("agenda_id")) or "")
        if key not in tastes:
            tastes[key] = self._taste_of(candidate, rows_read)
        drives = rows_read.get(DRIVES_STATE)
        return affect_terms(mood=rows_read[mood_mod.STATE], need=rows_read[NEED_STATE],
                            taste=tastes[key], now=self._wall(),
                            need_sources=(drives.get("social_sources")
                                          if isinstance(drives, Mapping) else None))

    def _taste_of(self, candidate: Any, rows_read: Mapping[str, Any]) -> dict[str, Any]:
        """BRIEF 707: this want's taste (`mind.spent`). From its record by the
        record's id (its history read here, no text matched), else the
        opinion reading made at its making (by the item's ref), else none.
        Never raises: a failure is the fault reading, 1.0."""
        from mind import agenda, spent, subject, topics

        try:
            meta = dict(getattr(candidate, "meta", None) or {})
            agenda_id = str(meta.get("agenda_id") or "")
            state = rows_read.get(agenda.STATE) or {}
            item = next((r for r in state.get("items") or ()
                         if isinstance(r, Mapping) and agenda_id
                         and str(r.get("id")) == agenda_id), None)
            record = spent.record_of(meta, item)
            if record is not None:
                kind, key = record
                if kind == spent.KIND_CURIOSITY:
                    key = topics.follow(self._store, key)
                return spent.record_reading(
                    #: BRIEF 809: in the tick, from the held sets (`topics.record_row`).
                    kind, key, read_row=lambda k: topics.record_row(self._store, k),
                    goals_state=rows_read.get(subject.GOALS_STANDING_STATE), agenda_state=state,
                    family=str((item or {}).get("family") or ""),
                    topic_key=str((item or {}).get("topic_key") or ""), now=self._wall())
            if agenda_id or meta.get("agenda_ref"):
                from mind.candidates import ref_for

                ref = ref_for(agenda_id) if agenda_id else str(meta.get("agenda_ref"))
                got = spent.reading_of(rows_read.get(spent.STATE), ref)
                return got if got is not None else {"taste": 0.0,
                                                    "source": spent.SOURCE_UNMEASURED}
            return {"taste": 0.0, "source": spent.SOURCE_NONE}
        except Exception:  # noqa: BLE001 - a taste never costs a decision
            log.warning("gate: the taste could not be read", exc_info=True)
            return {"taste": 0.0, "source": TASTE_NO_SOURCE}

    def boot_hold_left(self, now: float | None = None) -> float:
        """BRIEF 387: seconds left of the boot hold on this gate's clock, or 0."""
        from . import empty_bid

        at = self._clock() if now is None else float(now)
        return empty_bid.boot_hold_left(self._booted_at, at)

    def _words_held(self, candidate: Any, rung: int, episode: str) -> str:
        """BRIEF 690 (3), (4): `words_in_flight`, `kept_for_next_opening` or ""
        for this candidate at this rung. A STATE read: the pending and kept
        tables `_commit` and `words_done` write. A kept want at ANOTHER
        opening is released here, at the first look."""
        if rung not in (rows.RUNG_WORDS, rows.RUNG_OPEN):
            return ""
        from mind.candidates import pressure_key

        key = pressure_key(candidate)
        if key in (getattr(self, "_words_pending", None) or {}):
            return "words_in_flight"
        kept = getattr(self, "_words_kept", None) or {}
        if key in kept:
            if kept[key] == episode:
                return "kept_for_next_opening"
            kept.pop(key, None)
        return ""

    def words_done(self, decision: Mapping[str, Any], *, heard: bool) -> bool:
        """BRIEF 690: a spoken decision's perform has returned. Its want is no
        longer in flight (4); and when NOTHING WAS HEARD, not by the model's
        choice (`l4.UNHEARD`, or a perform that never reached the words), the
        episode's charge `_commit` stamped is taken back (2) and the want waits
        for the next opening (3). Returns whether a charge was taken back."""
        key = str(decision.get("want_key") or "")
        if not key:
            return False
        (getattr(self, "_words_pending", None) or {}).pop(key, None)
        if heard:
            return False
        episode = str(decision.get("episode") or "")
        kept = getattr(self, "_words_kept", None)
        if kept is None:
            kept = self._words_kept = {}
        kept[key] = episode
        while len(kept) > EPISODE_ACTS_KEPT:
            kept.pop(next(iter(kept)))
        at = decision.get("acted_at")
        slot = (str(decision.get("episode_subject") or ""),
                int(decision.get("rung") or 0), episode)
        stamps = self._acted.get(slot)
        if not stamps or not isinstance(at, (int, float)):
            return False
        try:
            stamps.remove(float(at))
        except ValueError:
            return False
        if not stamps:
            self._acted.pop(slot, None)
        return True

    def _episode_pressure(self, *, subject: str, rung: int, episode: str,
                          now: float) -> float:
        """BRIEF 505 (2): what this episode's acts leave on this candidate.

        `EPISODE_W` per act, halving every `EPISODE_HL_S` (`mind.common.
        pressure`). On a spoken rung every spoken act of the episode counts
        (a line said is said, whoever it was about); on a wordless rung the
        acts of its own (subject, rung), as the rule it replaces keyed them.
        """
        from mind.common import pressure

        spoken = (rows.RUNG_WORDS, rows.RUNG_OPEN)
        total = 0.0
        for (subj, r, ep), stamps in self._acted.items():
            if ep != episode:
                continue
            if rung in spoken:
                if r not in spoken:
                    continue
            elif (subj, r) != (subject, rung):
                continue
            total += sum(pressure(at, now=now, weight=EPISODE_W, half_life=EPISODE_HL_S)
                         for at in stamps)
        return total

    def _refuse(self, *, who: Any, rung: int, now: float,
                depth: float, speaking: bool, act_p: float,
                floor: float, benefit: float, intrude: float,
                booting: bool = False, held_words: str = "") -> str | None:
        """The first refusal, in the order they outrank each other, or None."""
        if depth > 0.0:
            return "resting"
        if speaking:
            return "speaking"
        if booting:
            from . import empty_bid

            return empty_bid.BOOT_REFUSAL
        if rung not in rows.BUILT_RUNGS:
            #: **WIDENED TO 0-5 BY TASK 138 E3** (ruled 2026-10-03), which built the
            #: two speech rungs. Until then this refused 4 and 5 with a REASON rather
            #: than silently, so a census could see that phase E was wanted; the
            #: refusal stays for anything outside the set, which is now any rung
            #: nobody has designed.
            #:
            #: **MUTE DOES NOT COME BACK AS A VETO WITH THE WIDENING.** The plan's
            #: "mute blocks rungs 4-5" is struck: RYAN-DECISIONS 27 makes mute a
            #: stop-LISTENING state and 137's ruling kept it as the
            #: post-unmute damper above (fading since 695), nothing more. A
            #: muted robot may remark, and
            #: a test drives exactly that through this gate to the words job.
            return "rung_not_built"
        #: BRIEF 690 (4): NOT RE-DECIDED WHILE ITS WORDS CALL IS IN FLIGHT --
        #: the same want at a spoken rung, decided and not yet performed (live
        #: 11-26 23:04:24: one tick, six openings, "red box" decided three
        #: times and "existence" three, the later four refused by l4's own
        #: pressure). (3): and a want whose words went unheard at this
        #: opening waits for the next. RULES, so they bank no pressure.
        if held_words == "words_in_flight":
            return "words_in_flight"
        if held_words == "kept_for_next_opening":
            return "kept_for_next_opening"
        #: BRIEF 505 (2): `acted_this_episode` WAS HERE, a rule keyed by the
        #: (subject, rung, episode) -- 142 Part 4's fourteen curiosities in one
        #: tick. It is the episode's said-pressure on the floor now
        #: (`_episode_pressure`), so the burst is still one act and a strong
        #: want is let through.
        #: THE TWO ECONOMIC REFUSALS, IN THIS ORDER, and the order is the whole
        #: distinction a census needs. Adding the cost made `posterior` unreachable
        #: at first -- every cost is >= 0, so `act_p <= cost` fired before
        #: `act_p <= 0` could -- and collapsing them would have lost the difference
        #: between "wanted nothing" and "wanted something, but not enough for THIS
        #: rung". So `posterior` is tested first and means no drive at all; `cost`
        #: means there was drive and the rung was too expensive for it.
        if act_p <= 0.0:
            #: **RENAMED FROM `posterior` BY 141, which is what it was never about.** No
            #: drive at all means the dampers took it -- told_silent, the post-unmute
            #: damper, conversing -- and calling that a posterior put the person's welcome
            #: in a census row where a damper belonged. The welcome's own refusal is below.
            return "no_drive"
        if benefit <= intrude:
            #: **THE TWO ECONOMIC REFUSALS, SPLIT BY WHAT ACTUALLY DECIDED** (141). At a
            #: neutral welcome the comparison is `act_p > floor`, so: if it would have
            #: passed there, the DRAW is what refused it and the reason is the person's
            #: `posterior`; if it would have failed there too, the rung was too expensive
            #: whatever the person thinks, and the reason is `cost`. A census that could
            #: not tell those apart would read a shy robot and an expensive rung alike.
            return "posterior" if act_p > floor else "cost"
        if act_p <= floor:
            #: A FLOOR ON `act_p`, not a subtraction from the value: subtracting
            #: would let a large gain buy a rung the drive never earned, which is
            #: the damper invariant's own mistake one level up.
            return "cost"
        return None

    def _cost(self, rung: int) -> float:
        """The design's cost for `rung` (3.6's table). Unknown rungs cost infinity,
        which refuses: a rung nobody has priced is not one to act on."""
        return RUNG_COST.get(rung, float("inf"))

    def _cost_of(self, candidate: Any, rung: int) -> float:
        """BRIEF 696: `_cost`, except an OBLIGATION's remark, which keeps its own
        `OBLIGATION_REMARK_COST`."""
        if rung == rows.RUNG_WORDS and getattr(candidate, "obligation", False):
            return OBLIGATION_REMARK_COST
        return self._cost(rung)

    def _recent_act_term(self, who: Any, rung: int) -> float:
        """BRIEF 481: `RECENT_ACT_COST`, fading to 0 by the rung's fade, BY QUERY.

        What the refractory spaced, as a price on the floor rather than a
        refusal (decision 83). `who` MAY BE None (142 Part 4): an untargeted
        act row carries `who IS NULL`, so None matches those rows. A rung with
        no fade (speech, the mull) pays nothing here. A row whose stamp cannot
        be read is treated as FRESH (the full term). Never raises.
        """
        fade = RECENT_ACT_FADE_S.get(rung)
        if not fade:
            return 0.0
        try:
            found = self._store.query(*RECENT_ACT_READ[0], **RECENT_ACT_READ[1])
        except Exception:  # noqa: BLE001 - a reading never costs a decision
            log.warning("gate: the recent-act read failed", exc_info=True)
            return 0.0
        wall_now = self._wall()
        for stored in found:
            payload = stored.get("json") or {}
            if payload.get("event") != rows.ACT or payload.get("who") != who:
                continue
            if int(payload.get("rung", -1)) != rung:
                continue
            stamp = _epoch(payload.get("ts"))
            age = wall_now - stamp
            if age < 0 or stamp == 0.0:
                return RECENT_ACT_COST
            return RECENT_ACT_COST * max(0.0, 1.0 - age / float(fade))
        return 0.0

    def _epsilon(self, who: Any) -> bool:
        """Does exploration fire for `who` now? **0.05 per person per DAY.**

        THE RATE IS PER PERSON-DAY AND THE FIRST VERSION MADE IT PER DECISION, which
        the simulated hour caught: drawing `random() < 0.05` on every posterior
        refusal produced **9.3 epsilon bids per person-day** over 80 simulated
        hours, against a pre-registered band of "above 0 and under 1". A rate is
        not a probability per call -- the same quantity divided by a cadence nobody
        wrote down -- and this is the shape of it that a bench could see and a unit
        test could not.
        
        So it is a BUDGET: one exploration decision per person, then none while
        that decision's pressure holds (BRIEF 486; was the day the wall clock is
        in), and the 0.05 decides whether each one is spent at all. The budget
        is held per person in this process.

        `rng` is injected so a test can drive both arms; with none, the draw is
        deterministic FALSE rather than random, because a bench that drew randomly
        could not be compared against a pre-registered band.
        """
        if not isinstance(who, str) or self._rng is None:
            return False
        #: BRIEF 486: the last decision's pressure, not the UTC day.
        if self.epsilon_pressure(who) > EPSILON_WANT:
            return False
        #: SPENT WHETHER OR NOT IT FIRES: the budget is one DECISION per person-day,
        #: not one success -- otherwise a person whose coin keeps coming up tails is
        #: re-drawn on every refusal for the rest of the day, which is the
        #: per-decision rate again wearing a budget's name.
        self._epsilon_spent[who] = float(self._wall())
        return bool(self._rng.random() < EPSILON_PER_PERSON_DAY)

    def epsilon_pressure(self, who: str) -> float:
        """BRIEF 486: what `who`'s last exploration decision leaves on the next."""
        from mind.common import pressure

        return pressure(self._epsilon_spent.get(who), now=float(self._wall()),
                        weight=EPSILON_W, half_life=EPSILON_HL_S)

    def describe(self) -> dict[str, Any]:
        return {"draws": self.draws, "refused": dict(self.refused),
                "episodes_acted": len(self._acted),
                "welcome_draws": len(self._welcome),
                "prior": [PRIOR_ALPHA, PRIOR_BETA],
                "epsilon": EPSILON_PER_PERSON_DAY,
                #: BRIEF 387: what is left of the minute after boot.
                "boot_hold_left_s": round(self.boot_hold_left(), 3)}
