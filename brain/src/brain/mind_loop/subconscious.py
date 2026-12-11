"""The subconscious: a small mind that notices. BRIEF 457.

`docs/architecture/subconscious-design.md` sections 4 to 9 are the design of
record; decisions 173, 174 and 175. One knob, `BRAIN_MIND_SUBCONSCIOUS`,
default OFF in code.

**A PASS IS STARTED BY A ROW, NEVER BY A TICK** (design section 4). The job
below runs every `WATCH_S` only to READ the rows written since its cursor --
the `intentions.arm` shape -- and a read that finds no starting row starts
nothing and writes nothing. The starting rows: an emitted `sev_event`, a
confirmed activity change and an attentive-look opening (`social.opening`),
`person.enter` / `leave` / `reappear`, a turn of his or an overheard one, a
scrobble, a `view.object` glance arm (a label new to the room), a rhythm
deviation, a soma beat, an inner-life pass ending, a conversation ending.
A line the robot spoke is NEVER a starting row (BRIEF 464): only his words,
the camera and the room start a pass.

**IT HEARS WHAT THE ROBOT SAID** (BRIEF 464): the robot's own replies and
unprompted lines enter as TEXT, from the saved reply on the live session's
`turns` rows with the tags stripped -- never from the microphone, so the echo
cut (its own voice heard back) stands. BRIEF 956: both sides are ONE list,
THE TALK, numbered in order, each line labelled with who spoke it from the
row (the robot's own `me`, `my reply` or `unasked`) and a repeat marked by
code; the day's stream keeps each of its own lines once, as `I said: ...` /
`I said, unasked: ...`. A thought cites the line numbers it rests on, one
list per side (his, mine, another's), and the scenes (`seen`) apart, and
code keeps only what the pass was shown and what the rows say (`check_cites`).

Three rules shape the flow, none of them a counter (decision 83):

1. ONE PASS AT A TIME. Rows that arrive during a pass wait; the next pass
   takes the `TAKE` most salient. The call's own length is the only spacing.
2. AN UNCHANGED BRIEF KEY STARTS NOTHING (`brief.brief_key`, reused).
3. ENERGY THINS IT. The salience an event needs rises with rest depth;
   quiet (459's `RestScalar.quiet`, from the first heavy blink), or nobody
   present, no pass.
4. IT GETS USED TO THINGS (BRIEF 466): the salience a change of one event
   kind needs rises by `HABIT_STEP` with each pass of that kind that ended
   `nothing` or filed, and falls back to the rest bar when a pass of that kind
   yields strength `HABIT_RESET_STRENGTH` or more, or when the kind was absent
   (a whole pass ran with no row of it read) and returns. An edge, no clock;
   the state is `habit` on the stream's own row and `/health.subconscious.bar`
   shows it. A change in a food's or object's NAME alone is no change
   (`scene_key`).
5. A SIGHT ALREADY SEEN STARTS NO PASS (BRIEF 468): before the call, a
   change whose description overlaps (`overlaps`, the duplicate guard's rule)
   one already put to a pass during this VISIT starts nothing and is counted
   `seen`; the visit ends on an edge (a named person leaving, a new named
   arrival, the room empty), never on a clock. His speech, a new object, a
   named arrival and a track start are never `seen`. The kind's bar (4) is
   compared with each event's salience where the pass is STARTED, so an
   event admitted under an older bar starts nothing once the bar has risen
   (`below_bar`). While a named person is present an unnamed face is not told
   to the model (`phantom`).

**PAUSED DURING SPEECH** (decision 174): from his speech onset until the
robot's reply has finished playing no pass starts, and one in flight closes
its own socket on a NEW onset sequence number -- the gist's way, through
`tools/camera.py`'s onset helpers. The gateway cannot abort a Tier B call
(`gateway._register_ambient` is Tier A only), so this consumer cancels its own
request task, which closes its connection.

**THE CALL** reuses the retired appraiser's shape (`appraise.py`: one
`complete_json`, a flat schema, a `validate` that makes an invalid line
`nothing`) under a new consumer tag; the old jobs stay retired.

**EVERY ROW IS ITS OWN** (design section 9): the ledger row is
`subconscious.thought` under the retired appraiser's ledger source with
`origin: subconscious`, the mood episode's source and the curiosity's origin
are `subconscious`, and `mind.common.REFLECTIVE_SOURCES` holds the name so the
nightly pass never reads any of it as lived ground.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import json
import logging
import math
import os
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from mind.common import (
    DEFAULT_TZ,
    HIS_NAME,
    append_ledger,
    as_float,
    as_int,
    epoch,
    local_date,
    read_room,
    read_state,
    truncate,
    write_state,
)

from ..context.blocks import (
    NOTICED_FRESH_MIN_STRENGTH,
    NOTICED_FROM_BOTH,
    NOTICED_FROM_CAMERA,
    NOTICED_FROM_HIS,
    NOTICED_FROM_OVERHEARD,
    NOTICED_FROM_OWN,
    NOTICED_RECENT,
    NOTICED_SOURCE,
    SUBCONSCIOUS_SURFACE_KEY,
)
from ..gateway import AmbientAborted, AmbientHeld, BadJson, JsonRequest, deferrable
from ..row_keys import (
    EYE_A,
    EYE_B,
    EYE_NONE,
    HIS_TURN_SOURCES,
    LOOK_EVENT,
    LOOK_EYE,
    LOOK_TIER,
    is_his_words,
    is_superseded,
)
from ..scheduler.hold import wait_to_start
from ..turn import sampling as _sampling
from . import brief as brief_mod
from . import look as look_mod

log = logging.getLogger("brain.mind_loop.subconscious")

ENABLED_ENV = "BRAIN_MIND_SUBCONSCIOUS"
ENABLED_DEFAULT = False

JOB = "mind_subconscious"
#: How often the rows are READ. Not a pass cadence: a read with no new
#: starting row makes no call and writes nothing.
WATCH_S = 2
WRITER = "brain.mind_loop"
#: The tag on every row this faculty writes (`REFLECTIVE_SOURCES` holds it).
SOURCE = "subconscious"
#: The retired appraiser's ledger source (the CHECK list holds no new one);
#: the event name and `origin` say whose row it is.
LEDGER_SOURCE = "appraiser"
LEDGER_EVENT = "subconscious.thought"
#: BRIEF 738 (5): a pass his speech (or a reply coming) paused: its own row,
#: where until 738 it went to `/health` alone (737: "not recorded").
PAUSED_EVENT = "subconscious.paused"
STATE = "mind.subconscious"
#: The row reader's own row (cursor, the empty clock), so a pass in flight
#: and the reader never write one row from two stale copies.
CURSOR_STATE = "mind.subconscious.cursor"
PROMPT_FILE = "subconscious.md"

#: THE CALL (brief 457 (2)).
TIER = "b"
PRIORITY = 1
DEADLINE_S = 3.0
#: BRIEF 467 (2): `MAX_TOKENS` is DERIVED below (`token_cap`), after the
#: schema it must fit: it was a typed 60, and 462's third post-wake call was
#: cut there (`finish_reason: length` at 60 completion tokens), so no thought
#: was made in the minutes after he woke it.
#: BRIEF 721: sampled as THINKING (`turn/sampling.py`, `TABLE`); no temperature of its own.
FRAME_PX = 640
ONSET_POLL_S = 0.05
#: A pass closed by a new onset (the gist's word, `gist.py:280`), and one the
#: gateway's speech hold refused: both wait for the speech to end, neither is
#: a failure that needs a new row.
ABORTED = "aborted_for_voice"
HELD = "held_for_speech"

KIND_NOTHING = "nothing"
KIND_FEEL = "feel"
KIND_NOTICE = "notice"
KIND_CONNECT = "connect"
KIND_WONDER = "wonder"
KIND_MULL = "mull"
KINDS = (KIND_NOTHING, KIND_FEEL, KIND_NOTICE, KIND_CONNECT, KIND_WONDER, KIND_MULL)
#: WHO READS EACH KIND (design section 7). A kind with no reader fails
#: `tests/rules/test_457_the_subconscious_notices.py`.
READERS: dict[str, str] = {
    KIND_NOTHING: "the stream (habituation): mind.subconscious.stream",
    KIND_FEEL: "mood: route_effects.apply_emotion -> state.mind.mood.episodes",
    KIND_NOTICE: "attention: mind.attention.add -> state.mind.subconscious.attention",
    KIND_CONNECT: "attention: mind.attention.connect -> one agenda item of origin connect",
    KIND_WONDER: "curiosity: mind.curiosity.add -> state.curiosity.*",
    KIND_MULL: "the inner life: inner_life.TRIGGER_SUBCONSCIOUS",
}
THOUGHT_WORDS = 14
#: The episode's intensity (brief 457 (5)).
FEEL_BASE = 0.2
FEEL_PER_STRENGTH = 0.04
#: **BRIEF 703 (1): A FEELING'S CAUSE IS WHAT THE THOUGHT IS ABOUT.** 700's
#: read: every affectionate thought pushed the fast mood under one cause,
#: `subconscious:affectionate`, so "he looks at me", "he holds the mug" and
#: "he sits back" built one trace (2.89 live) and pushed at five times their
#: nominal. The cause is now `"<who>:<act>"` (`feel_cause`): the who is the
#: thought's `touches` (lower-cased), else the pass's one named actor, else
#: `FEEL_WHO_NONE`; the act is the thought's first `ACT_WORDS` content words
#: in its own order, the who's own words and his pronouns left out. A thought
#: with no content word keys on its feeling for its who. The same thing seen
#: again in other words is the same cause (`same_thing`): a live trace of the
#: same who whose act shares more than `DUP_OVERLAP` of its content words
#: (443's containment, the duplicate guard's own test) is the cause pushed.
ACT_WORDS = 4
FEEL_WHO_NONE = "someone"
#: The subject words an act leaves out, beside `mind.curiosity`'s stopwords.
_ACT_SKIP = frozenset("he his him she her hers they them their".split())
_ACT_SUFFIXES = ("ing", "ed", "s")
#: **BRIEF 703 (2): A FILED DUPLICATE IS FELT ONCE.** 700's read: 528 thoughts
#: the guard had filed as repeats still raised a feeling, a fifth of the
#: subconscious's mood movement. A duplicate's feeling now REFRESHES its
#: episode (`mood.refresh_episode`) and makes no push; the row's
#: `effect.feel` says so. Other filings (overheard, stranger, not his) are not
#: repeats of anything and keep their raise.
FEEL_REFRESHED = "refreshed"

#: Up to this many waiting events go into one pass.
TAKE = 5
#: Part 2, up to twelve lines.
WANTS_MAX = 12
#: Part 3's reset: the room empty this long, or the stream past this size.
EMPTY_RESET_S = 1800.0
STREAM_TOKENS = 8000
CARRY_LINES = 6
#: Part 4: his turns of the last half hour, by turn id.
HIS_TURNS_S = 1800.0
HIS_TURNS_MAX = 8
#: BRIEF 464: the robot's own lines, from the saved reply (never the
#: microphone, so the echo cut stands). The day's stream keeps each as one
#: `I said: ...` line.
I_SAID = "I said:"
I_SAID_UNASKED = "I said, unasked:"
#: **BRIEF 956 (a): THE TALK IS ONE LIST IN ORDER.** Ryan, 12-11: the noticed
#: lines "are often slightly incorrect ... Sometimes it inverses me and the
#: robot". 956's read: HE SAID cut his eight turns and the robot's eight
#: replies APART (`his[-8:] + mine[-8:]`) and sorted them, his lines carried
#: no speaker, a cut line did not say it was cut, and his turn was shown twice
#: (an EVENTS line at one cut and a HE SAID line at another); the measure's
#: who-swaps all inverted who repeated whom. Now the exchange is ONE sequence
#: under `TALK_LABEL`: the last `TALK_MAX` lines of both sides cut TOGETHER,
#: oldest first. A line longer than `LINE_CHARS` is cut at a word and ends
#: `CUT_MARK`; the cut holds a sentence. A turn that started the pass is
#: pointed at from EVENTS by its line number, never re-rendered.
#:
#: **BRIEF 956 REWORK (1): COUNTS AND ORDER COME FROM CODE.** The bar of
#: 1ccdc384f: the misreads left were counts and order ("again", "for the
#: seventh time", "after I already answered" when the repeat came first). The
#: shown lines are NUMBERED 1..N in the order said, `<n>. <ago>, <who>
#: (<how>): <words>`, and a line whose words were said before among the shown
#: lines (`same_utterance`, the one rule) carries `[same words as line k]`
#: (every earlier k), so a repeat and its count are read off the marks.
#: (2): THE SPEAKER IS THE ROW'S. The who and its side come from the row:
#: the robot's own `ME`; his (`SIDE_HIS`) when the row's bound name is
#: `HIS_NAME`, or it carries no diarizer tag (a typed line is his: the
#: console is his); any other bound name or unbound tag, and an overheard
#: line, another speaker's (`SIDE_OTHER`), shown under that label.
TALK_LABEL = "THE TALK"
#: (3): THE BUDGET: twelve lines (was sixteen) to hold the 3 s deadline.
TALK_MAX = 12
LINE_CHARS = 280
CUT_MARK = "[cut]"
ME = "me"
OTHER_DEFAULT = "someone else"
HOW = {"voice": "spoken", "web": "typed"}
HOW_REPLY = "my reply"
HOW_UNASKED = "unasked"
HOW_OVERHEARD = "overheard, not said to you"
IN_TALK = "in THE TALK below"
SAME_MARK = "same words as line"
#: How many of the session's newest rows the exchange is read from: the
#: `TALK_MAX` lines and the robot's own note rows between them.
EXCHANGE_SCAN = TALK_MAX * 4
EVENT_CHARS = LINE_CHARS
#: **BRIEF 956 (b), (c): A THOUGHT CITES WHAT IT RESTS ON, HEARD AND SEEN
#: APART.** REWORK (2), (3): the heard cites are LINE NUMBERS in three lists
#: by whose line it is (`his_lines`, `my_lines`, `other_lines`: the closed
#: set); the model writes no name. CODE keeps only what the pass was shown
#: (`check_cites`): a number not shown is dropped, and a thought that files a
#: line under a speaker other than its ROW's is dropped whole (`FILED_WHO`).
#: `seen` is the scenes, an EVENTS line's `e<id>`, `room` or `frame`; a turn
#: there is dropped.
CITES_MAX = 4
LINE_NUMBER_MAX = 99
SCENE_REF_CHARS = 12
SCENE_ROOM = "room"
SCENE_FRAME = "frame"
FILED_WHO = "who"
SIDE_HIS = "his"
SIDE_MINE = "mine"
SIDE_OTHER = "other"
#: The cite lists, by side, in the order the engine writes them.
LINE_FIELDS = {"his_lines": SIDE_HIS, "my_lines": SIDE_MINE, "other_lines": SIDE_OTHER}
DROP_NOT_SHOWN = "not shown"
DROP_A_TURN_IS_HEARD = "a turn is heard, not seen"
#: **BRIEF 956c: A REPEAT AND AN ORDER ARE CLAIMED IN FIELDS, AND CODE CHECKS
#: THEM.** The rework's bar: 12 of 17 small misreads claimed a repeat, an
#: "again" or a count with no same-words mark on any cited line, and the rest
#: stated an order against the numbers. The reply now says, in closed fields,
#: whether it claims a repeat (`repeat`) and, when it places one thing before
#: another, which cited line is the earlier (`earlier_line`) and which the
#: later (`later_line`; 0 and 0 when it places nothing). Code drops a thought
#: claiming a repeat when none of its cited lines carries a same-words mark
#: (`FILED_REPEAT`), and one whose earlier line is not a cited line said
#: before its later line (`FILED_ORDER`). No word list.
FILED_REPEAT = "repeat without a mark"
FILED_ORDER = "order against the numbers"
CLAIM_FIELDS = ("repeat", "earlier_line", "later_line")
#: (6): the duplicate guard. BRIEF 460 (1): AT EVERY STRENGTH AND KIND --
#: 457's `DUP_MAX_STRENGTH = 3` let one strength-6 sentence through three
#: times in 75 s on the first present hour.
DUP_WINDOW_S = 600.0
DUP_OVERLAP = 0.5
FILED_DUPLICATE = "duplicate"
#: BRIEF 460 (2): ONE CONNECT PER WANT. A `connect` whose `meets` already has
#: a connect today is filed `met` until that want's row changes (raised, let
#: pass, resolved, its text changed): an EDGE on the want, never a clock, so
#: there is no seconds constant here. `state.mind.subconscious.met` holds, per
#: met want (its row's ref, or the turn id), the day and the want's mark as
#: it stood after the connect that passed.
FILED_MET = "met"
#: BRIEF 654 (3): a thought on the subject of a raise his turn in the same
#: exchange did not recognise or would not take ("I don't know what you're
#: talking about") is filed, so it arms no new want on that subject: no
#: question, no attention, no connect, no mull.
FILED_NOT_HIS = "not his subject"
MET_KEY = "met"
#: **BRIEF 486 (days): "TODAY" IS PRESSURE.** The record held for the local
#: day, so a connect at 23:59 left the want free at 00:00 and one at 00:01
#: held it for a day, whatever the second one's strength. Now the connect that
#: passed leaves `MET_W` halving every `MET_HL_S` (12 h, the brief's day-long
#: rule; a working value; `met_pressure`) against the next connect's want
#: (`met_want`: its strength over `HABIT_RESET_STRENGTH`): a connect at 6 is
#: filed for about 9 h, one at 10 passes at once. The want's row changing is
#: still the edge that frees it. A record is kept `MET_KEPT_S`.
MET_W = 2.0
MET_HL_S = 12 * 3600.0
MET_KEPT_S = 4 * MET_HL_S
#: The want row's fields that ARE the want (its words and its standing); a
#: field named for a raise, a let-pass or a resolve counts too. Salience,
#: spikes and touch stamps are not here: the connect itself moves those.
MARK_FIELDS = frozenset({"question", "title", "do", "next_step", "status", "trigger",
                         "text", "steps"})
MARK_WORDS = ("raised", "let_pass", "resolved", "asked")
#: BRIEF 460 (5): the reply that was not JSON, counted by cause on
#: `/health.subconscious.bad_json` (a nested key; `HEALTH_WRITES` unchanged).
BAD_JSON = "bad_json"
#: BRIEF 467 (2): a reply the cap cut (`BadJson.finish_reason == "length"`),
#: counted beside `bad_json` and never in it; and a pass his speech cancelled
#: (or the gateway's speech hold refused), whose events are carried.
TRUNCATED = "truncated"
PAUSED = "paused"
#: BRIEF 466 (1): HABITUATION. Each pass of a kind that ended `nothing` or
#: filed raises that kind's bar by this much, up to `HABIT_MAX` (so his turn,
#: 0.9, still starts a pass awake); a pass of the kind at this strength or
#: more, or the kind's return after an absent pass, puts it back.
HABIT_KEY = "habit"
HABIT_STEP = 0.1
#: BRIEF 468 (2): to the top of the scale (was 0.6, under the look's 0.7 and
#: an arrival's 0.8, so those kinds could never be habituated: "Ryan is looking
#: at me, waiting" eight times in an hour). His speech is never barred by
#: habit (`UNBARRED`), so the old cap's one reason is kept by name.
HABIT_MAX = 1.0
HABIT_RESET_STRENGTH = 5
#: (5): the line in his turn.
SURFACE_MIN_STRENGTH = 5
SURFACE_MAX_AGE_S = 600.0
#: BRIEF 463 (1): every non-`nothing` thought of strength 3 or more is kept on
#: the surface row's `recent` list, newest last, this many; the tail line picks
#: the strongest made since the robot's previous reply. Cleared at the
#: empty-room stream reset, so a night's last thought is not the morning's.
SURFACE_FRESH_MIN_STRENGTH = NOTICED_FRESH_MIN_STRENGTH
SURFACE_RECENT_MAX = 12

#: **BRIEF 753: A REPEAT REINFORCES, IT IS NOT A NEW THOUGHT.** 737's audit:
#: 844 of 1,223 thoughts in a week were near-repeats of an earlier one by the
#: embedder at `mind.subject.MEANING_BAR`, and 436 rode his reply as "Just
#: noticed:"; the word guard above catches only a repeat in the same words.
#: Every new thought (not `nothing`, not filed) is kept on the stream's row
#: under `KEPT_KEY` with its vector, a count and a last-seen time. A later
#: thought at `REPEAT_BAR` or over to one still HELD reinforces it (count + 1,
#: last seen now; one `REPEAT_EVENT` row naming it) and is no thought: no
#: `LEDGER_EVENT` row, no surface line (so it rides no reply), no attention,
#: no curiosity, no mull, no connect; a feeling it carries only refreshes its
#: episode, 703 (2)'s rule for a repeat. The hold is a half-life, not a cap:
#: `hold` = the weight at its last sighting halving every
#: `REPEAT_HALF_LIFE_S`, a sighting adding 1 to the weight left, so a thing
#: seen once is held one half-life and a thing seen often longer; an entry
#: under `REPEAT_HOLD_FLOOR` is let go and its next sighting is new. With no
#: vector (no embedder, a failure) nothing is reinforced and the word guard
#: stands alone. The half-life is a working value (737 gave the bar, not the
#: span).
REPEAT_EVENT = "subconscious.reinforced"
REPEAT_BAR = 0.78  # == mind.subject.MEANING_BAR, held equal by test 753
REPEAT_HALF_LIFE_S = 1800.0
REPEAT_HOLD_FLOOR = 0.5
KEPT_KEY = "kept"
REPEAT_CONSUMER = "subconscious.repeat"
REPEAT_EMBED_DEADLINE_S = 2.0
#: Vectors are kept rounded: the cosine needs no more, and the row stays small.
REPEAT_VECTOR_DIGITS = 4

#: The starting events.
EV_SEV = "sev"
EV_ACTIVITY = "activity"
EV_ENTER = "enter"
EV_LEAVE = "leave"
EV_REAPPEAR = "reappear"
EV_LOOK = "look"
EV_HIS_TURN = "his_turn"
EV_OVERHEARD = "overheard"
EV_TRACK = "track"
EV_LABEL = "label"
EV_DEVIATION = "deviation"
EV_SOMA = "soma"
EV_INNER = "inner_life"
EV_ENDED = "ended"
#: A visual start carries one frame (brief 457 (2)); nothing else does.
VISUAL_EVENTS = frozenset({EV_SEV, EV_LABEL, EV_ENTER, EV_REAPPEAR, EV_ACTIVITY})
#: Each event's salience, 0 to 1; a sev event carries its own.
SALIENCE = {
    EV_HIS_TURN: 0.9, EV_ENTER: 0.8, EV_REAPPEAR: 0.7, EV_ENDED: 0.7, EV_LOOK: 0.7,
    EV_LEAVE: 0.6, EV_ACTIVITY: 0.6, EV_LABEL: 0.6, EV_DEVIATION: 0.6,
    EV_OVERHEARD: 0.5, EV_INNER: 0.5, EV_TRACK: 0.4, EV_SOMA: 0.4, EV_SEV: 0.5,
}
#: BRIEF 468 (1): A SIGHT ALREADY SEEN. The descriptions put to a pass during
#: this visit (`state.mind.subconscious.cursor.visit`), at most `VISIT_MAX`,
#: oldest dropped; and the robot-day's counts of what the screen held back.
SEEN = "seen"
BELOW_BAR = "below_bar"
VISIT_KEY = "visit"
VISIT_MAX = 200
SCREENED_KEY = "screened"
#: Never `seen`: his speech, a new object, a track starting (a named arrival
#: too: `never_seen`).
NEVER_SEEN = frozenset({EV_HIS_TURN, EV_LABEL, EV_TRACK})
#: BRIEF 468 (2): never barred by habit (the rest bar still thins it).
UNBARRED = frozenset({EV_HIS_TURN})
#: BRIEF 468 (3): the kinds whose `who` is a person, so an unnamed one beside a
#: named person is his own face under a new id, never told to the model.
PERSON_EVENTS = frozenset({EV_ENTER, EV_REAPPEAR, EV_LEAVE, EV_LOOK})
#: (6): what an overheard-only pass may be, and an unidentified-only one.
OVERHEARD_KINDS = frozenset({KIND_NOTHING, KIND_FEEL, KIND_WONDER, KIND_MULL})
STRANGER_KINDS = frozenset({KIND_NOTHING, KIND_FEEL})

LEDGER_SCAN = 500
#: BRIEF 687: the brain's one tuple (`row_keys.HIS_TURN_SOURCES`), not a copy.
#: A row of his words is `row_keys.is_his_words`; this names whose RUN a
#: reply answered (`exchange`), which a superseded row never has.
HIS_SOURCES = HIS_TURN_SOURCES
OVERHEARD_SOURCE = "overheard"

USER_SUFFIX = "\n\nRespond with ONLY the JSON."

def enabled(env: Mapping[str, str] | None = None) -> bool:
    """`BRAIN_MIND_SUBCONSCIOUS`, the allowlist form; unset is OFF."""
    raw = (os.environ if env is None else env).get(ENABLED_ENV)
    if raw is None or not str(raw).strip():
        return ENABLED_DEFAULT
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


def _emotions() -> tuple[str, ...]:
    from mind.mood import EMOTION_TAGS

    return tuple(EMOTION_TAGS)


def schema() -> dict[str, Any]:
    """The fields (appraise.py's `additionalProperties: false`). BRIEF 956:
    the cites right after the thought, so it names what it rests on before
    it judges it, each bounded (`CITES_MAX`); REWORK: the heard cites are
    line numbers, one list per side (`LINE_FIELDS`), no name written."""
    lines = {"type": "array", "maxItems": CITES_MAX,
             "items": {"type": "integer", "minimum": 1, "maximum": LINE_NUMBER_MAX}}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(REPLY_ORDER),
        "properties": {
            "thought": {"type": "string"},
            **{name: dict(lines) for name in LINE_FIELDS},
            "seen": {"type": "array", "maxItems": CITES_MAX,
                     "items": {"type": "string", "maxLength": SCENE_REF_CHARS}},
            #: BRIEF 956c: the claims code checks against the marks and numbers.
            "repeat": {"type": "boolean"},
            "earlier_line": {"type": "integer", "minimum": 0, "maximum": LINE_NUMBER_MAX},
            "later_line": {"type": "integer", "minimum": 0, "maximum": LINE_NUMBER_MAX},
            "kind": {"type": "string", "enum": list(KINDS)},
            "strength": {"type": "integer", "minimum": 0, "maximum": 10},
            "touches": {"type": "string"},
            #: THE RULING (2026-11-12): what a `connect` met -- a turn id
            #: `t<id>` from HE SAID or a want's id -- and empty on every other
            #: kind, so a connection names both its ends.
            "meets": {"type": "string"},
            "feeling": {"type": "string", "enum": ["", *_emotions()]},
        },
    }


# ------------------------------------------------------------- the events


@dataclass(frozen=True)
class Event:
    """One starting row: where it is, what it is, in its own words."""

    kind: str
    table: str
    row_id: int
    text: str
    salience: float
    at: float
    labels: tuple[str, ...] = ()
    who: str = ""
    #: BRIEF 703 (3): a turn's own words, untruncated, so an overheard row can
    #: be told to be the same utterance as his turn. Empty on a ledger event.
    words: str = ""

    @property
    def ref(self) -> str:
        return f"{'t' if self.table == 'turns' else 'e'}{self.row_id}"

    def cite(self) -> dict[str, Any]:
        return {"table": self.table, "id": self.row_id, "kind": self.kind}


def _payload(row: Mapping[str, Any]) -> dict[str, Any] | None:
    body = row.get("json")
    if isinstance(body, str):
        import json

        try:
            body = json.loads(body)
        except ValueError:
            return None
    return body if isinstance(body, dict) else None


def _who_of(body: Mapping[str, Any]) -> str:
    identity = str(body.get("identity") or "").strip()
    if identity and identity.lower() != "none":
        return identity
    key = str(body.get("key") or "")
    if key.startswith("id:") and key[3:]:
        return key[3:]
    return "someone unfamiliar"


def is_gist_on_a(row: Mapping[str, Any]) -> bool:
    """BRIEF 476 (4): perception's `gist_call` row for a gist that went to
    Tier A. PURE."""
    if str(row.get("source") or "") != "perception":
        return False
    body = _payload(row)
    return bool(body) and body.get("event") == "gist_call" and body.get(LOOK_TIER) == "a"


def classify_ledger(row: Mapping[str, Any], *, now: float) -> Event | None:
    """A ledger row as a starting event, or None. PURE."""
    body = _payload(row)
    row_id = row.get("id")
    if body is None or not isinstance(row_id, int):
        return None
    source = str(row.get("source") or "")
    event = str(body.get("event") or "")
    at = epoch(row.get("ts")) or now

    def ev(kind: str, text: str, *, salience: float | None = None,
           labels: tuple[str, ...] = (), who: str = "") -> Event:
        return Event(kind, "ledger", row_id, truncate(text, EVENT_CHARS),
                     SALIENCE[kind] if salience is None else salience, at, labels, who)

    if source == "perception":
        if event == "sev_event":
            if body.get("emitted") is not True or not str(body.get("text") or "").strip():
                return None
            actor = body.get("actor") if isinstance(body.get("actor"), dict) else {}
            return ev(EV_SEV, str(body.get("text")),
                      salience=max(0.0, min(1.0, as_float(body.get("salience"), 0.5))),
                      who=str(actor.get("name") or ""))
        if event in ("person.enter", "person.reappear", "person.leave"):
            who = _who_of(body)
            kind = {"person.enter": EV_ENTER, "person.reappear": EV_REAPPEAR,
                    "person.leave": EV_LEAVE}[event]
            verb = {EV_ENTER: "came in", EV_REAPPEAR: "came back", EV_LEAVE: "left"}[kind]
            return ev(kind, f"{who} {verb}", who=who)
        return None
    if source == "social" and event == "social.opening":
        kind = str(body.get("kind") or "")
        who = str(body.get("who") or "")
        if kind == "attentive_episode":
            return ev(EV_LOOK, f"{who or 'someone'} is looking at you", who=who)
        if kind == "activity_change":
            return ev(EV_ACTIVITY, "what he is doing changed", who=who)
        return None
    if source == "integration" and event == "scrobble":
        title = str(body.get("title") or "").strip()
        artist = str(body.get("artist") or "").strip()
        if not title:
            return None
        return ev(EV_TRACK, f"a track started: {title}" + (f" by {artist}" if artist else ""))
    if source == "memory" and event == "note_curiosity" and body.get("kind") == "view.object":
        label = str(body.get("key") or "").rsplit("view.object.", 1)[-1].replace("-", " ")
        if not label.strip():
            return None
        return ev(EV_LABEL, f"something new to the room: {label}", labels=(label,))
    #: BRIEF 713 (3): a confident belief broken -- the situation arose and
    #: what it expected of him did not follow -- is a departure, read as one.
    if source == "belief" and event == "belief.broken":
        words = str(body.get("words") or "").strip()
        return ev(EV_DEVIATION, f"expected and did not happen: {words}") if words else None
    if source == "rhythm" and event == "deviation":
        return ev(EV_DEVIATION, f"expected and not happening: {body.get('kind') or 'a habit'}")
    if source == "soma" and event == "beat":
        text = str(body.get("text") or body.get("kind") or "").strip()
        return ev(EV_SOMA, f"in its body: {text}") if text else None
    if source == "route":
        if event == "mind.inner_life" and body.get("trigger") != SOURCE:
            gist = str(body.get("gist") or "").strip()
            return ev(EV_INNER, "the inner life finished a thought"
                      + (f": {gist}" if gist else ""))
        if event == "mind.inner_life.armed" and body.get("trigger") == "conversation_ended":
            return ev(EV_ENDED, "the conversation ended")
    return None


def classify_turn(row: Mapping[str, Any], *, now: float) -> Event | None:
    """A `turns` row as a starting event: his, or overheard. Never the robot's:
    a reply or an unprompted line is read by `exchange` and starts nothing
    (BRIEF 464 (2))."""
    row_id = row.get("id")
    if row.get("role") != "user" or not isinstance(row_id, int):
        return None
    text = str(row.get("text") or "").strip()
    if not text or is_superseded(row):
        #: BRIEF 687: a line he talked past starts nothing; the merged row,
        #: which carries its words, does.
        return None
    at = epoch(row.get("ts")) or now
    source = str(row.get("source") or "")
    if is_his_words(row):
        return Event(EV_HIS_TURN, "turns", row_id,
                     truncate(f'[t{row_id}] he said to you: "{text}"', EVENT_CHARS),
                     SALIENCE[EV_HIS_TURN], at, words=text)
    if source == OVERHEARD_SOURCE:
        return Event(EV_OVERHEARD, "turns", row_id,
                     truncate(f'overheard: "{text}"', EVENT_CHARS),
                     SALIENCE[EV_OVERHEARD], at, words=text)
    return None


#: **BRIEF 703 (3): ONE UTTERANCE IS SHOWN ONCE.** 700's read: 6 passes were
#: shown one utterance as both overheard and his turn -- the transcriber's
#: partials ("What's going on, buddy bot?", "Preachy, what's going on, buddy
#: bot?") filed overheard, then the turn itself ("Reachy, what's going on,
#: buddy bot?"), and the pass read it as him saying it again ("he calls me
#: buddy bot again, ignoring the boundary"). An overheard row this close to a
#: turn of his whose words hold its words is that turn, and is not shown.
SAME_UTTERANCE = "his turn"
SAME_UTTERANCE_S = 30.0
SAME_UTTERANCE_SHARE = 0.75
_WORD = re.compile(r"[a-z0-9']+")


def _words_of(text: str) -> list[str]:
    return _WORD.findall(str(text or "").lower().replace("\u2019", "'"))


def same_utterance(overheard: str, his: str) -> bool:
    """Is the overheard text a piece of his turn's? Its words in order inside
    his, or at least `SAME_UTTERANCE_SHARE` of its words among his (one
    misheard word, "Preachy" for "Reachy", is still the same line). PURE."""
    heard, said = _words_of(overheard), _words_of(his)
    if not heard or not said:
        return False
    if " ".join(heard) in " ".join(said) or " ".join(said) in " ".join(heard):
        return True
    inside = sum(1 for w in heard if w in set(said))
    return inside / len(heard) >= SAME_UTTERANCE_SHARE


def without_his_echo(events: Sequence[Event], talk: Sequence[Said]) -> list[Event]:
    """The events less every overheard row that is the same utterance as a
    turn of his (in these events or under HE SAID) inside `SAME_UTTERANCE_S`:
    one utterance is never shown as both overheard and his turn."""
    his = [(e.at, e.words) for e in events if e.kind == EV_HIS_TURN and e.words]
    his += [(s.at, s.words) for s in talk if not s.mine and s.words]
    return [e for e in events
            if not (e.kind == EV_OVERHEARD
                    and any(abs(e.at - at) <= SAME_UTTERANCE_S and same_utterance(e.words, w)
                            for at, w in his))]


def salience_needed(rest_depth: float) -> float:
    """Energy thins it: the salience an event needs is the rest depth."""
    return max(0.0, min(1.0, float(rest_depth)))


# -------------------------------------------------------------- the output


@dataclass
class Thought:
    thought: str
    kind: str
    strength: int
    touches: str = ""
    feeling: str = ""
    valid: bool = True
    filed: str = ""
    meets: str = ""
    #: BRIEF 466 (4): a filed thought is strength 0; the model's number is here.
    was: int | None = None
    #: BRIEF 956: what it rests on. `heard`: `{line, side}` as the reply filed
    #: it (REWORK: a line number under the side's list) and, once checked, the
    #: row's `turn` (`t<id>`) and `who`; `seen`: scene refs. `dropped`: each
    #: cite code took off, with why.
    heard: list[dict[str, str]] = field(default_factory=list)
    seen: list[str] = field(default_factory=list)
    dropped: list[dict[str, Any]] = field(default_factory=list)
    #: BRIEF 956c: the claims, as the reply made them.
    repeat: bool = False
    earlier_line: int = 0
    later_line: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {"thought": self.thought, "kind": self.kind, "strength": self.strength,
                "touches": self.touches, "meets": self.meets, "feeling": self.feeling,
                "heard": [dict(h) for h in self.heard], "seen": list(self.seen),
                "repeat": self.repeat, "earlier_line": self.earlier_line,
                "later_line": self.later_line}


def met_want(strength: int | float) -> float:
    """BRIEF 486: a connect's want against a met want's pressure. PURE."""
    return float(strength) / float(HABIT_RESET_STRENGTH)


def nothing(why: str) -> Thought:
    return Thought("", KIND_NOTHING, 0, valid=False, filed=why)


#: A turn id (`t<id>`): never what a `connect` meets (BRIEF 466 (2)).
_TURN_ID = re.compile(r"t\d+")

FIELDS = ("thought", "kind", "strength", "touches", "meets", "feeling")
#: BRIEF 956: the cites, required by the schema and read when present (a
#: reply without them cites nothing).
CITE_FIELDS = (*LINE_FIELDS, "seen")
#: The reply's fields in the order the engine writes them.
REPLY_ORDER = (FIELDS[0], *CITE_FIELDS, *CLAIM_FIELDS, *FIELDS[1:])


def validate(obj: Any, *, touchable: Sequence[str] = (),
             meetable: Sequence[str] = ()) -> Thought:
    """The six fields, or `nothing` (brief 457 (4) and its `meets` ruling).
    Never raises.

    `meets` is required on a `connect` and must be one of `meetable` (the want
    ids the pass was shown; BRIEF 466 (2): never a turn id -- 13 of 457's 15
    connects met one of his turns, not a want); a `connect` without one, a
    turn id, or any other kind WITH one, is filed as `nothing`.

    A `touches` outside what the pass was shown is dropped to empty rather
    than invalidating the thought: the model pointing at a thing it cannot
    name is a weaker thought, not a broken one.
    """
    if not isinstance(obj, dict):
        return nothing("not an object")
    if any(k not in obj for k in FIELDS):
        return nothing("missing field")
    kind = obj.get("kind")
    if kind not in KINDS:
        return nothing("kind")
    strength = obj.get("strength")
    if isinstance(strength, bool) or not isinstance(strength, (int, float)) \
            or not 0 <= strength <= 10 or int(strength) != strength:
        return nothing("strength")
    feeling = obj.get("feeling")
    if not isinstance(feeling, str) or (feeling and feeling not in _emotions()):
        return nothing("feeling")
    text = obj.get("thought")
    if not isinstance(text, str):
        return nothing("thought")
    words = text.split()
    text = " ".join(words[:THOUGHT_WORDS])
    if not text and kind != KIND_NOTHING:
        return nothing("empty thought")
    if kind == KIND_NOTHING:
        #: BRIEF 460 (3): `nothing` is strength 0, whatever the model wrote
        #: (457's first hour held a `nothing` at 5).
        strength = 0
    touches = obj.get("touches")
    touches = touches.strip() if isinstance(touches, str) else ""
    allowed = {t.lower() for t in touchable if t}
    if touches and touches.lower() not in allowed:
        touches = ""
    meets = obj.get("meets")
    if not isinstance(meets, str):
        return nothing("meets")
    meets = meets.strip()
    if kind == KIND_CONNECT:
        if not meets or _TURN_ID.fullmatch(meets) \
                or meets not in {m for m in meetable if m}:
            return nothing("meets")
    elif meets:
        return nothing("meets")
    heard, seen = read_cites(obj)
    repeat, earlier, later = read_claims(obj)
    if kind == KIND_NOTHING:
        heard, seen, repeat, earlier, later = [], [], False, 0, 0
    return Thought(text, str(kind), int(strength), touches, feeling, meets=meets,
                   heard=heard, seen=seen, repeat=repeat, earlier_line=earlier,
                   later_line=later)


def read_claims(obj: Mapping[str, Any]) -> tuple[bool, int, int]:
    """BRIEF 956c: the reply's closed claims: `repeat` (True only when the
    reply says so), and the earlier and later line it orders (0 when it
    orders nothing, or when the number is no line number). PURE."""

    def line(name: str) -> int:
        n = obj.get(name)
        return n if isinstance(n, int) and not isinstance(n, bool) \
            and 0 < n <= LINE_NUMBER_MAX else 0

    return obj.get("repeat") is True, line("earlier_line"), line("later_line")


def read_cites(obj: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """BRIEF 956: the reply's line cites (`LINE_FIELDS`, each number filed
    under the side its list names) and `seen`, each entry in its shape or
    left out, at most `CITES_MAX` a list; absent is none. PURE."""
    raw_seen = obj.get("seen")
    heard: list[dict[str, Any]] = []
    for name, side in LINE_FIELDS.items():
        raw = obj.get(name)
        got = 0
        for n in raw if isinstance(raw, list) else ():
            if isinstance(n, bool) or not isinstance(n, int) or got >= CITES_MAX:
                continue
            if all(h["line"] != n or h["side"] != side for h in heard):
                heard.append({"line": n, "side": side})
                got += 1
    seen: list[str] = []
    for s in raw_seen if isinstance(raw_seen, list) else ():
        ref = str(s or "").strip().strip("[]").lower()
        if ref and ref not in seen:
            seen.append(ref)
    return heard, seen[:CITES_MAX]


@dataclass(frozen=True)
class Speaker:
    """BRIEF 956: who spoke a line the pass was shown, FROM ITS ROW: the label
    shown, the side (`SIDE_HIS`, `SIDE_MINE`, `SIDE_OTHER`) and the turn."""

    who: str
    side: str
    turn_id: int = 0
    #: BRIEF 956c: the earlier lines its same-words mark names (none: no mark).
    same_as: tuple[int, ...] = ()


def check_cites(t: Thought, shown: Mapping[int, Speaker], scenes: Sequence[str]) -> Thought:
    """BRIEF 956 (b), (c): the thought's cites against what the pass was
    shown (`shown`: line number to the row's speaker). A line number not
    shown is dropped; a seen cite that is a turn, or not one of `scenes`, is
    dropped; a thought that files a line under a side other than its ROW's is
    dropped WHOLE: filed `FILED_WHO`, no feeling, no effect. A kept cite
    carries its row's turn and who. PURE."""
    if t.kind == KIND_NOTHING:
        return t
    dropped: list[dict[str, Any]] = list(t.dropped)
    heard: list[dict[str, Any]] = []
    wrong: list[dict[str, Any]] = []
    for h in t.heard:
        speaker = shown.get(h["line"])
        if speaker is None:
            dropped.append({"heard": dict(h), "why": DROP_NOT_SHOWN})
            continue
        if speaker.side != h["side"]:
            wrong.append({"heard": dict(h), "why": FILED_WHO, "row_who": speaker.who,
                          "row_side": speaker.side, "turn": f"t{speaker.turn_id}"})
            continue
        heard.append({**h, "turn": f"t{speaker.turn_id}", "who": speaker.who})
    seen: list[str] = []
    allowed = {str(s).lower() for s in scenes}
    for ref in t.seen:
        if _TURN_ID.fullmatch(ref):
            dropped.append({"seen": ref, "why": DROP_A_TURN_IS_HEARD})
        elif ref not in allowed:
            dropped.append({"seen": ref, "why": DROP_NOT_SHOWN})
        else:
            seen.append(ref)
    filed, claim = "", {}
    if wrong:
        filed, dropped = FILED_WHO, dropped + wrong
    else:
        cited = {h["line"] for h in heard}
        if t.repeat and not any(shown[n].same_as for n in cited):
            filed, claim = FILED_REPEAT, {"repeat": True, "lines": sorted(cited)}
        elif (t.earlier_line or t.later_line) and not (
                t.earlier_line in cited and t.later_line in cited
                and t.earlier_line < t.later_line):
            filed, claim = FILED_ORDER, {"earlier_line": t.earlier_line,
                                         "later_line": t.later_line, "lines": sorted(cited)}
        if filed:
            dropped = [*dropped, {**claim, "why": filed}]
    kept = Thought(t.thought, t.kind, t.strength, t.touches, t.feeling, valid=t.valid,
                   filed=t.filed, meets=t.meets, was=t.was, heard=heard, seen=seen,
                   dropped=dropped, repeat=t.repeat, earlier_line=t.earlier_line,
                   later_line=t.later_line)
    #: BRIEF 956c: a wrong speaker, a repeat with no mark, an order against
    #: the numbers: the thought is dropped whole (no feeling, no effect).
    return _filed(kept, filed, keep_feeling=False) if filed else kept


def cited_source(t: Thought) -> str:
    """BRIEF 956 (c): where a thought came from, BY ITS OWN CITES: his words
    (a heard cite of his side), the camera (a seen cite), both, words
    overheard, or its own (only its own lines heard); "" when it cites
    nothing, and the starting rows say (`noticed_source`). PURE."""
    sides = {h.get("side") for h in t.heard}
    his, camera = SIDE_HIS in sides, bool(t.seen)
    if his and camera:
        return NOTICED_FROM_BOTH
    if his:
        return NOTICED_FROM_HIS
    if camera:
        return NOTICED_FROM_CAMERA
    if SIDE_OTHER in sides:
        return NOTICED_FROM_OVERHEARD
    if SIDE_MINE in sides:
        return NOTICED_FROM_OWN
    return ""


def overlaps(a: str, b: str) -> bool:
    """443's overlap function: content words shared by MORE than half."""
    from mind.curiosity import containment, keywords

    return containment(keywords(a), keywords(b)) > DUP_OVERLAP


def filed_by_noise(t: Thought, events: Sequence[Event], stream: Sequence[Mapping[str, Any]],
                   *, now: float, only_strangers: bool) -> Thought:
    """Brief 457 (6), in order: the duplicate guard, overheard, strangers.

    BRIEF 460 (1): the guard holds at EVERY strength and kind, against every
    thought in the stream inside the window (a repeat already filed included:
    the third saying of a sentence is a repeat too)."""
    if t.kind == KIND_NOTHING:
        return t
    for entry in stream:
        if now - as_float(entry.get("at")) > DUP_WINDOW_S:
            continue
        said = str(entry.get("thought") or "")
        if said and overlaps(t.thought, said):
            return _filed(t, FILED_DUPLICATE)
    if events and all(e.kind == EV_OVERHEARD for e in events) and t.kind not in OVERHEARD_KINDS:
        return _filed(t, "overheard")
    if only_strangers and t.kind not in STRANGER_KINDS:
        return _filed(t, "stranger")
    return t


def act_words(text: str, who: str = "") -> list[str]:
    """BRIEF 703 (1): a thought's content words in its own order, once each,
    without the who's own words or his pronouns. PURE."""
    from mind.common import slug
    from mind.curiosity import _STOPWORDS

    skip = set(slug(who).split()) | _ACT_SKIP | _STOPWORDS
    out: list[str] = []
    for w in slug(text).split():
        if len(w) > 2 and w not in skip and w not in out:
            out.append(w)
    return out


def _stem(word: str) -> str:
    for suffix in _ACT_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def feel_cause(t: Thought, events: Sequence[Event]) -> str:
    """BRIEF 703 (1): the cause key of a thought's feeling, `"<who>:<act>"`
    (`ACT_WORDS`). PURE."""
    who = (t.touches or "").strip().lower()
    if not who:
        whos = {e.who.strip().lower() for e in events if e.who and e.who.strip()}
        who = next(iter(whos)) if len(whos) == 1 else FEEL_WHO_NONE
    act = act_words(t.thought, who)[:ACT_WORDS]
    return f"{who}:{' '.join(act) if act else t.feeling}"


def same_thing(cause: str, live: Sequence[str]) -> str:
    """BRIEF 703 (1): the live cause `cause` is the same thing as -- one of
    the same who whose act shares more than `DUP_OVERLAP` of its content
    words, stems compared, the closest first -- else `cause` itself. PURE."""
    from mind.curiosity import containment

    who, _, act = cause.partition(":")
    mine = {_stem(w) for w in act.split()}
    best, score = cause, DUP_OVERLAP
    for held in live:
        h_who, _, h_act = str(held).partition(":")
        if h_who != who:
            continue
        if held == cause:
            return cause
        got = containment(mine, {_stem(w) for w in h_act.split()})
        if got > score:
            best, score = str(held), got
    return best


def _live_causes(mood_row: Mapping[str, Any], now: float) -> list[str]:
    """The mood row's causes with a live trace at `now`, strongest first."""
    from mind import mood

    return [c["cause"] for c in mood.live_causes(mood_row, now)]


def _filed(t: Thought, why: str, *, keep_feeling: bool = True) -> Thought:
    """BRIEF 466 (4): a filed thought is strength 0 (460's forty held one at
    8); the model's own number rides as `was`."""
    return Thought(t.thought, KIND_NOTHING, 0, t.touches,
                   t.feeling if keep_feeling else "", valid=t.valid, filed=why, meets="",
                   was=t.strength, heard=list(t.heard), seen=list(t.seen),
                   dropped=list(t.dropped), repeat=t.repeat, earlier_line=t.earlier_line,
                   later_line=t.later_line)


def kept_entry(ledger_id: int | None, text: str, vector: Sequence[float], *,
               now: float) -> dict[str, Any]:
    """BRIEF 753: a new thought as it is held: seen once, now. PURE."""
    return {"ledger_id": ledger_id, "thought": str(text), "first_at": float(now),
            "last_seen": float(now), "count": 1, "weight": 1.0,
            "vector": [round(float(x), REPEAT_VECTOR_DIGITS) for x in vector]}


def hold(entry: Mapping[str, Any], now: float) -> float:
    """BRIEF 753: how strongly a kept thought is still held at `now`: its
    weight at its last sighting halving every `REPEAT_HALF_LIFE_S`. PURE."""
    age = max(0.0, float(now) - as_float(entry.get("last_seen")))
    return as_float(entry.get("weight"), 1.0) * 0.5 ** (age / REPEAT_HALF_LIFE_S)


def reinforce(entry: Mapping[str, Any], now: float) -> dict[str, Any]:
    """BRIEF 753: the kept thought seen again: count + 1, last seen `now`,
    the weight left plus one. PURE."""
    return {**entry, "count": as_int(entry.get("count"), 1) + 1, "last_seen": float(now),
            "weight": round(hold(entry, now) + 1.0, 6)}


def still_held(kept: Sequence[Any], now: float) -> list[dict[str, Any]]:
    """BRIEF 753: the kept thoughts not yet let go (`REPEAT_HOLD_FLOOR`). PURE."""
    return [dict(e) for e in kept
            if isinstance(e, Mapping) and hold(e, now) >= REPEAT_HOLD_FLOOR]


def repeat_of(vector: Sequence[float] | None, kept: Sequence[Any], now: float
              ) -> tuple[dict[str, Any], float] | None:
    """BRIEF 753: the held thought `vector` repeats -- the nearest at
    `REPEAT_BAR` or over among those still held -- with its cosine, or None.
    PURE."""
    if not vector:
        return None
    best: tuple[dict[str, Any], float] | None = None
    for entry in kept:
        if not isinstance(entry, Mapping) or hold(entry, now) < REPEAT_HOLD_FLOOR:
            continue
        got = cosine(vector, entry.get("vector") or ())
        if got >= REPEAT_BAR and (best is None or got > best[1]):
            best = (entry, got)  # type: ignore[assignment]
    return best


def _mark_view(row: Mapping[str, Any] | None) -> dict[str, Any]:
    """The part of a want's row whose change is an edge (`MARK_FIELDS`)."""
    if not isinstance(row, Mapping):
        return {"gone": True}
    return {k: v for k, v in row.items()
            if k in MARK_FIELDS or any(w in str(k) for w in MARK_WORDS)}


# ------------------------------------------------------------- the prompt


_BUILDER_NOTE = re.compile(r"\A\s*<!--.*?-->\s*", re.DOTALL)


def load_prompt(root: str = "prompts") -> str:
    import pathlib

    text = (pathlib.Path(root).expanduser() / PROMPT_FILE).read_text(encoding="utf-8")
    #: The draft's builder note is for the builder, never the model.
    return _BUILDER_NOTE.sub("", text, count=1).lstrip()


#: BRIEF 466 (2): a want's id is its kind's letter and this many hex digits of
#: its row's id (a collision inside one pass takes more digits).
WANT_ID_HEX = 4


def want_id(prefix: str, ref: str, *, digits: int = WANT_ID_HEX) -> str:
    """A want's id, DERIVED FROM ITS ROW (BRIEF 466 (2)): the curiosity, goal,
    intention or topic row id hashed, so the same want has the same id on
    every pass and across stream resets -- 460's one connect per want could
    not hold on positional ids. Letters and digits after the kind's letter;
    never `t<digits>` (that is a turn id) because the prefix is never `t`."""
    import hashlib

    return prefix + hashlib.sha1(str(ref).encode("utf-8")).hexdigest()[:digits]


#: BRIEF 697c (2): a want's line is `<kind>: <its words>`; a want carried from
#: before 697c has no `name` and is named by the words after the kind (and a
#: goal's before its next step).
_WANT_KIND_RE = re.compile(r"^(?:question|goal|intention|topic):\s*")
_WANT_NEXT_RE = re.compile(r"\s*\(next: [^)]*\)\s*$")


def want_name(state: Mapping[str, Any], meets: str) -> str:
    """697c (2): the met want's own words -- what a connect's item is named
    by -- or "" when `meets` names no want shown. PURE."""
    for want in state.get("wants") or ():
        if isinstance(want, Mapping) and str(want.get("id")) == str(meets or ""):
            name = str(want.get("name") or "").strip()
            if name:
                return name
            line = _WANT_KIND_RE.sub("", str(want.get("line") or "").strip())
            return _WANT_NEXT_RE.sub("", line).strip()
    return ""


#: **BRIEF 715 (ii): WHO SAYS A CONNECT MEETS A WANT: THE PASS, BY ITS ID.**
#: A connect meets a want ONLY when the pass named that want's id (`meets`)
#: AND the id was among the wants it was shown (`validate`'s `meetable`, and
#: `attend` reads it again off the pass's own `wants`). No word matcher ever
#: stands in for it (bench/715: all ten labelled pairs, the nine real meets
#: and the instance's false one, were matched by the pass's id).
#:
#: 707's EMBEDDER IS ONLY A FLOOR THAT REFUSES THE ABSURD. It cannot judge a
#: meet: it put the instance's false one (0.7192) above eight of the nine real
#: ones. The floor sits AT OR UNDER THE LOWEST real meet of the labelled sample
#: (bench/715/bar715.py over labels715.json: lowest real 0.5883 -> 0.58), so
#: no real meet of the sample is refused; it refuses 16 of its 33 wrong pairs.
#: Under the floor the connect touches no want and is named by its own
#: thought (`attention.connect(unmet=)`); no vector (no embedder, a failure)
#: refuses nothing: the pass's id stands.
CONNECT_MEET_FLOOR = 0.58
WHY_UNMET = "under the meaning floor"


def want_line(state: Mapping[str, Any], meets: str) -> str:
    """BRIEF 715 (ii): the line the pass was shown for the want `meets` names
    (`question: ...`, `goal: ...`), or "" when it names none. PURE."""
    for want in state.get("wants") or ():
        if isinstance(want, Mapping) and str(want.get("id")) == str(meets or ""):
            return str(want.get("line") or "").strip()
    return ""


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """The cosine of two vectors (707's are unit vectors already). PURE."""
    dot = sum(float(x) * float(y) for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(float(x) * float(x) for x in a))
    nb = math.sqrt(sum(float(y) * float(y) for y in b))
    return dot / (na * nb) if na and nb else 0.0


def lent_name(state: Mapping[str, Any], meets: str) -> str:
    """**BRIEF 715 (2): A WANT LENDS ITS NAME ONLY WHEN IT IS A LINE TO HIM**
    by 697 B's rule (`residents.to_him_line`: to him, short, not of him in the
    third person nor of the robot in the first) and recounts nothing that
    passed between them (`mind.recount`): "I asked you that one straight and
    you gave me the name of the thing ..." is not a name. "" otherwise, and
    the connect is named by its own thought. PURE."""
    from mind import recount, residents

    name = want_name(state, meets)
    line, _why = residents.to_him_line(name)
    if not line or recount.is_recount(line):
        return ""
    return line


def build_wants(store: Any, now: float) -> list[dict[str, str]]:
    """Part 2: up to twelve wants, each with an id derived from its row
    (`want_id`). Never raises."""
    out: list[dict[str, str]] = []

    def add(prefix: str, line: str, ref: str, name: str = "") -> None:
        if len(out) < WANTS_MAX and line.strip():
            taken = {o["id"] for o in out}
            digits = WANT_ID_HEX
            ident = want_id(prefix, ref or line, digits=digits)
            while ident in taken and digits < 40:
                digits += 2
                ident = want_id(prefix, ref or line, digits=digits)
            #: BRIEF 697c (2): the want's own words, which a connect that
            #: meets it is named by (`want_name`).
            out.append({"id": ident, "line": truncate(line, 140), "ref": ref,
                        "name": truncate(str(name or "").strip(), 140)})

    try:
        from mind.curiosity import effective_salience, open_rows

        rows = sorted(open_rows(store), key=lambda kr: -effective_salience(kr[1], now))
        for key, row in rows[:5]:
            add("q", f"question: {row.get('question') or key}", key,
                str(row.get("question") or ""))
    except Exception:  # noqa: BLE001 - every want is best-effort
        log.debug("subconscious: curiosities unreadable", exc_info=True)
    try:
        from mind import goals

        #: BRIEF 590: BY WANT. Three of the active goals, and no count keeps
        #: the active list at five any more (live 11-22: 31 open goals), so
        #: the first three in row order would be the OLDEST; the freshest by
        #: the ladder's own measure (`goals.goal_charge`) instead.
        for g in sorted(goals.active_goals(goals.load(store)),
                        key=lambda g: -goals.goal_charge(g, now))[:3]:
            step = str(g.get("next_step") or "").strip()
            add("g", f"goal: {g.get('title') or g.get('id')}"
                + (f" (next: {step})" if step else ""), str(g.get("id") or ""),
                str(g.get("title") or ""))
    except Exception:  # noqa: BLE001
        log.debug("subconscious: goals unreadable", exc_info=True)
    try:
        from mind import intentions

        for row in (intentions.load(store).get("intentions") or [])[:6]:
            if isinstance(row, dict) and row.get("status") == "open":
                on = (row.get("trigger") or {}).get("on") or "the moment comes"
                add("n", f"intention: when {on}, {row.get('do')}", str(row.get("id") or ""),
                    str(row.get("do") or ""))
    except Exception:  # noqa: BLE001
        log.debug("subconscious: intentions unreadable", exc_info=True)
    try:
        from mind import topics

        work = topics.next_to_work(store, now)
        if work:
            #: "p", not the draft's "t": `t<id>` is a turn id.
            add("p", f"topic: {work.get('question') or work.get('key')}",
                str(work.get("key") or ""), str(work.get("question") or ""))
    except Exception:  # noqa: BLE001
        log.debug("subconscious: topics unreadable", exc_info=True)
    return out


#: The three headings the draft prompt names (`prompts/subconscious.md`'s
#: builder note), in cache order after the fixed text.
H_WANTS = "## WHAT YOU WANT NOW"
H_DAY = "## YOUR DAY SO FAR"
H_FRESH = "## WHAT JUST CHANGED"
#: The fresh part's labels, each omitted when it has nothing; the scenario
#: fixtures speak exactly these.
FRESH_LABELS = ("EVENTS", "ROOM", "HERE", TALK_LABEL, "EXPECTED BUT NOT", "ME")
FRAME_LINE = "FRAME: attached"
#: BRIEF 476 (1): the large model's account of the frame, in place of the
#: image, closing WHAT JUST CHANGED.
SEEN_LABEL = "SEEN:"
#: BRIEF 476 (1): why a frame went to the small model instead (no Tier A
#: look): the switch's reasons, and a pass carrying a cancelled look's events.
OFF_CARRIED = "carried"


def render_wants(wants: Sequence[Mapping[str, str]]) -> str:
    lines = [H_WANTS]
    if not wants:
        lines.append("(nothing in particular)")
    lines += [f"[{w['id']}] {w['line']}" for w in wants]
    return "\n".join(lines)


def render_stream(carry: Sequence[str], stream: Sequence[Mapping[str, Any]]) -> str:
    lines = [H_DAY]
    lines += [f"- earlier: {line}" for line in carry]
    for entry in stream:
        if entry.get("said"):
            #: BRIEF 464: a line the robot spoke, one line of the day.
            lines.append(f"- {entry['said']}")
            continue
        lines.append(f"- changed: {entry.get('changed') or ''}")
        lines.append(f"  thought ({entry.get('kind')} {entry.get('strength')}): "
                     f"{entry.get('thought') or '(none)'}")
    if not carry and not stream:
        lines.append("(nothing yet)")
    return "\n".join(lines)


def stream_tokens(stream: Sequence[Mapping[str, Any]]) -> int:
    chars = sum(len(str(e.get("changed") or "")) + len(str(e.get("thought") or ""))
                + len(str(e.get("said") or "")) + (4 if e.get("said") else 40)
                for e in stream)
    return chars // 4


def carry_over(stream: Sequence[Mapping[str, Any]], carry: Sequence[str] = ()) -> list[str]:
    """At most six lines, built in code from the highest-strength thoughts."""
    kept = [e for e in stream if e.get("kind") != KIND_NOTHING and e.get("thought")]
    kept.sort(key=lambda e: (-as_int(e.get("strength")), -as_float(e.get("at"))))
    lines = [str(e["thought"]) for e in kept[:CARRY_LINES]]
    for line in carry:
        if len(lines) >= CARRY_LINES:
            break
        if line not in lines:
            lines.append(line)
    return lines[:CARRY_LINES]


def cut_line(text: Any, limit: int = LINE_CHARS) -> str:
    """BRIEF 956 (a): one line of the talk, whitespace folded; past `limit`
    cut at a word and ending `CUT_MARK`, so a cut line says it is cut. PURE."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    room = limit - len(CUT_MARK) - 1
    head = flat[:room]
    if " " in head and flat[room] != " ":
        head = head.rsplit(" ", 1)[0]
    return f"{head.rstrip()} {CUT_MARK}"


def robot_line(text: Any) -> str:
    """BRIEF 464: the saved reply as it was spoken: tags stripped by the one
    parser (`emotion_tags.strip_tags`, `SAY:` and unknown brackets with them).
    BRIEF 956: cut by the talk's one rule (`cut_line`), as his lines are."""
    from ..context.emotion_tags import strip_tags

    return cut_line(strip_tags(str(text or ""), head=True))


def speaker_label(store: Any, row: Mapping[str, Any], default: str) -> str:
    """BRIEF 956 (a): who spoke a user row, FROM THE ROW: the bound name for
    its diarizer tag (`binder.label_for`), else the tag, else `default` (a
    typed turn carries no tag). Never raises."""
    speaker = row.get("speaker")
    if not speaker:
        return default
    try:
        from ..turn import binder

        got = binder.label_for(store, speaker, row.get("speaker_epoch"), row.get("turn_seq"))
    except Exception:  # noqa: BLE001 - a label never costs the pass
        log.debug("subconscious: speaker label unresolved", exc_info=True)
        got = None
    return " ".join(str(got or speaker).split()) or default


def _ago(now: float, at: float) -> str:
    minutes = int(max(0.0, now - at) // 60)
    return "just now" if minutes <= 0 else f"{minutes} min ago"


def _unasked_sources() -> frozenset[str]:
    """The sources of the robot's own SPOKEN turns on his session (a remark,
    a greeting, a delivered idea): `turn/states.py`'s one table."""
    from ..turn.states import ROBOT_TURN_SOURCES, SPOKEN_ROBOT_TRIGGERS

    return frozenset(ROBOT_TURN_SOURCES[t] for t in SPOKEN_ROBOT_TRIGGERS)


@dataclass(frozen=True)
class Said:
    """One line of the exchange: his turn (`mine` False, its id meetable) or
    the robot's own spoken line (`mine` True, its id the stream's cursor)."""

    turn_id: int
    line: str
    mine: bool = False
    at: float = 0.0
    #: BRIEF 703 (3): on his line, his words untruncated (`without_his_echo`).
    words: str = ""
    #: BRIEF 956 (a): who spoke it, from the row (`ME` on its own), and how
    #: it came (`HOW`, `HOW_REPLY`, `HOW_UNASKED`).
    who: str = ""
    how: str = ""
    #: BRIEF 464: its own line as the day's stream keeps it (`I said: ...`).
    day: str = ""
    #: BRIEF 956 REWORK: the row's side (`SIDE_HIS`, `SIDE_MINE`,
    #: `SIDE_OTHER`), and once numbered (`number_talk`) its line number.
    side: str = ""
    n: int = 0
    #: BRIEF 956c: the earlier lines its same-words mark names.
    same_as: tuple[int, ...] = ()

    @property
    def ref(self) -> str:
        return f"t{self.turn_id}"

    @property
    def speaker(self) -> Speaker:
        return Speaker(self.who, self.side or (SIDE_MINE if self.mine else SIDE_HIS),
                       self.turn_id, self.same_as)


def talk_line(ago: str, who: str, how: str, text: str) -> str:
    """BRIEF 956 (a): one line of THE TALK before its number. PURE."""
    return f"{ago}, {who} ({how}): {text}"


def row_speaker(store: Any, row: Mapping[str, Any], default: str) -> Speaker:
    """BRIEF 956 REWORK (2): who spoke a user row and on which side, FROM THE
    ROW: `HIS_NAME`'s side when its bound name is his, or (a turn of his
    words) it carries no diarizer tag -- a typed line is his, the console is
    his; any other bound name or unbound tag is another speaker's, shown
    under that label. Never raises."""
    tagged = bool(row.get("speaker"))
    label = speaker_label(store, row, HIS_NAME if is_his_words(row) else default)
    his = label.lower() == HIS_NAME.lower() or (is_his_words(row) and not tagged)
    return Speaker(HIS_NAME if his else label, SIDE_HIS if his else SIDE_OTHER,
                   as_int(row.get("id")))


def exchange(store: Any, now: float, *, session: str,
             until_id: int | None = None) -> list[Said]:
    """THE TALK, both sides in ONE list, oldest first (BRIEF 956 (a)): the
    session's last `TALK_MAX` lines of the last half hour, his and the
    robot's cut TOGETHER, each labelled with who spoke it from the row and
    how it came (his `spoken`/`typed`; its own `my reply`/`unasked`).

    The robot's lines are its SAVED REPLIES on this session's `turns` rows,
    never a transcript: the echo cut (the mic hearing its own voice) stands,
    and nothing here can make the robot's words his. Overheard speech is an
    EVENTS line of its own; the robot's directive rows (a remark's "nothing
    was said to you") are notes, never lines. `until_id` reads the talk as
    it stood at that turn (the bar's rebuild); a row stamped after `now` is
    not yet said."""
    where: dict[str, Any] = {"session_id": session}
    if until_id is not None:
        where["id"] = {"<=": int(until_id)}
    try:
        rows = store.query("turns", where=where, order="id desc", limit=EXCHANGE_SCAN)
    except Exception:  # noqa: BLE001
        log.debug("subconscious: turns unreadable", exc_info=True)
        return []
    rows = [r for r in reversed(rows or []) if isinstance(r.get("id"), int)]
    by_run = {r.get("run_id"): str(r.get("source") or "") for r in rows
              if r.get("role") == "user" and r.get("run_id")}
    unasked = _unasked_sources()
    talk: list[Said] = []
    for row in rows:
        at = epoch(row.get("ts"))
        if at is None or now - at > HIS_TURNS_S or (until_id is not None and at > now):
            continue
        tid = int(row["id"])
        if is_his_words(row):
            who = row_speaker(store, row, HIS_NAME)
            how = HOW.get(str(row.get("source") or ""), "spoken")
            words = str(row.get("text") or "").strip()
            talk.append(Said(tid, talk_line(_ago(now, at), who.who, how, cut_line(words)),
                             at=at, words=words, who=who.who, how=how, side=who.side))
        elif row.get("role") == "assistant":
            text = robot_line(row.get("text"))
            source = by_run.get(row.get("run_id")) if row.get("run_id") else None
            if not text:
                continue
            if source in unasked:
                how, day = HOW_UNASKED, f"{I_SAID_UNASKED} {text}"
            elif source is None or source in HIS_SOURCES:
                how, day = HOW_REPLY, f"{I_SAID} {text}"
            else:
                continue
            talk.append(Said(tid, talk_line(_ago(now, at), ME, how, text), True, at,
                             words=strip_said(row.get("text")), who=ME, how=how, day=day,
                             side=SIDE_MINE))
    return talk[-TALK_MAX:]


def strip_said(text: Any) -> str:
    """The robot's saved reply as spoken, uncut (tags stripped)."""
    from ..context.emotion_tags import strip_tags

    return " ".join(strip_tags(str(text or ""), head=True).split())


def overheard_speakers(store: Any, events: Sequence[Event]) -> dict[str, Speaker]:
    """BRIEF 956: who spoke each overheard EVENTS line, from its row
    (`row_speaker`, else `OTHER_DEFAULT`). Never raises."""
    out: dict[str, Speaker] = {}
    for e in events:
        if e.kind != EV_OVERHEARD or e.table != "turns":
            continue
        try:
            rows = store.query("turns", where={"id": int(e.row_id)}, limit=1)
        except Exception:  # noqa: BLE001
            rows = []
        out[e.ref] = row_speaker(store, rows[0] if rows else {"id": e.row_id}, OTHER_DEFAULT)
    return out


def read_talk(store: Any, now: float, *, session: str, events: Sequence[Event] = (),
              until_id: int | None = None) -> tuple[list[Said], dict[str, Speaker]]:
    """The talk and the overheard lines' speakers: one read, for a worker
    thread (BRIEF 600)."""
    return (exchange(store, now, session=session, until_id=until_id),
            overheard_speakers(store, events))


def number_talk(talk: Sequence[Said], events: Sequence[Event] = (),
                heard_as: Mapping[str, Speaker] | None = None, *, now: float | None = None
                ) -> list[Said]:
    """BRIEF 956 REWORK (1): THE TALK as shown, numbered 1..N in the order
    said: the exchange's lines and each overheard EVENTS line (its speaker
    from `heard_as`), by turn id. A line whose words were said before among
    the shown lines (`same_utterance`, either way round) carries `[same words
    as line k]`, every earlier k, so a repeat, its count and its order are
    the code's, read off the rows. PURE."""
    lines = list(talk)
    for e in events:
        if e.kind != EV_OVERHEARD or e.table != "turns":
            continue
        who = (heard_as or {}).get(e.ref) or Speaker(OTHER_DEFAULT, SIDE_OTHER, e.row_id)
        ago = _ago(now if now is not None else e.at, e.at)
        lines.append(Said(e.row_id, talk_line(ago, who.who, HOW_OVERHEARD,
                                              cut_line(e.words or e.text)),
                          at=e.at, words=e.words or e.text, who=who.who, how=HOW_OVERHEARD,
                          side=who.side))
    lines.sort(key=lambda s: s.turn_id)
    out: list[Said] = []
    for i, s in enumerate(lines, start=1):
        before = [k.n for k in out
                  if same_utterance(s.words, k.words) or same_utterance(k.words, s.words)]
        mark = f" [{SAME_MARK} {', '.join(str(k) for k in before)}]" if before else ""
        out.append(Said(s.turn_id, f"{i}. {s.line}{mark}", s.mine, s.at, s.words, s.who,
                        s.how, s.day, s.side, i, tuple(before)))
    return out


def shown_lines(lines: Sequence[Said]) -> dict[int, Speaker]:
    """BRIEF 956 (b): every line the pass was shown, by its number, with its
    row's speaker. PURE."""
    return {s.n: s.speaker for s in lines if s.n}


def scenes_shown(events: Sequence[Event], *, room: bool, frame: bool) -> list[str]:
    """BRIEF 956 (c): what a `seen` cite may name: each camera EVENTS line's
    `e<id>`, `room` when ROOM or HERE was shown, `frame` when the image or
    its SEEN account was. PURE."""
    out = [e.ref for e in events if e.kind in CAMERA_EVENTS and e.table == "ledger"]
    if room:
        out.append(SCENE_ROOM)
    if frame:
        out.append(SCENE_FRAME)
    return out


#: BRIEF 703 (5): the starting rows the camera gave (a scene event, a look, an
#: arrival, a departure, an activity change, a new object's label).
CAMERA_EVENTS = VISUAL_EVENTS | {EV_LOOK, EV_LEAVE}


def noticed_source(events: Sequence[Event]) -> str:
    """BRIEF 703 (5): where a thought came from, for the reply's line: his
    words, the camera's account, both, words overheard, or its own (an inner
    life pass, a conversation ending, a rhythm, its body, a track); "" for a
    thought with no starting row, whose line renders as before 703. PURE."""
    if not events:
        return ""
    kinds = {e.kind for e in events}
    his, camera = EV_HIS_TURN in kinds, bool(kinds & CAMERA_EVENTS)
    if his and camera:
        return NOTICED_FROM_BOTH
    if his:
        return NOTICED_FROM_HIS
    if camera:
        return NOTICED_FROM_CAMERA
    if EV_OVERHEARD in kinds:
        return NOTICED_FROM_OVERHEARD
    return NOTICED_FROM_OWN


def his_turns(store: Any, now: float, *, session: str) -> list[tuple[int, str]]:
    """His turns of the last half hour, `(turn id, line)`, oldest first: the
    meetable half of `exchange`."""
    return [(s.turn_id, s.line) for s in exchange(store, now, session=session) if not s.mine]


def event_line(e: Event, *, in_talk: Mapping[str, int] | None = None) -> str:
    """BRIEF 956: one EVENTS line. A turn in THE TALK (his, or overheard) is
    pointed at by its line number, never rendered a second time; a camera
    line carries its `[e<id>]`, the id a `seen` cite names. PURE."""
    n = (in_talk or {}).get(e.ref) if e.table == "turns" else None
    if n:
        return f"- line {n}, {IN_TALK}"
    if e.kind in CAMERA_EVENTS and e.table == "ledger":
        return f"- [{e.ref}] {e.text}"
    return f"- {e.text}"


def render_fresh(events: Sequence[Event], *, room: str, here: Sequence[str],
                 turns: Sequence[str], expected: Sequence[str] = (),
                 me: Sequence[str] = (), in_talk: Mapping[str, int] | None = None) -> str:
    """Part 4 under the draft's labels, a label omitted when it is empty.
    BRIEF 956: `turns` is THE TALK's numbered lines (`number_talk`),
    `in_talk` each shown turn's ref to its line number."""
    lines = [H_FRESH]
    for label, items in (("EVENTS", [event_line(e, in_talk=in_talk) for e in events]),
                         #: The room block's own `## ...` heading is dropped:
                         #: the prompt's three headings are the only ones.
                         ("ROOM", [x for x in room.strip().splitlines()
                                   if x.strip() and not x.startswith("## ")]),
                         ("HERE", [f"- {h}" for h in here]),
                         (TALK_LABEL, list(turns)),
                         ("EXPECTED BUT NOT", [f"- {x}" for x in expected]),
                         ("ME", list(me))):
        if items:
            lines += [label, *items]
    return "\n".join(lines)


def build_messages(prompt: str, state: Mapping[str, Any], *, fresh: str,
                   frame: str | None = None, seen: str | None = None
                   ) -> list[dict[str, Any]]:
    """The pass's messages: the prompt (system), then wants, stream and the
    fresh part as one user message (`Subconscious.messages`; BRIEF 956's bar
    rebuilds a pass through it). PURE."""
    tail = (f"\n{FRAME_LINE}" if frame else "") + (f"\n{SEEN_LABEL} {seen}" if seen else "")
    user = "\n\n".join([render_wants(list(state.get("wants") or [])),
                        render_stream(list(state.get("carry") or []),
                                      list(state.get("stream") or [])),
                        fresh + tail]) + USER_SUFFIX
    content: Any = user
    if frame:
        content = [{"type": "text", "text": user},
                   {"type": "image_url", "image_url": {"url": frame}}]
    return [{"role": "system", "content": prompt}, {"role": "user", "content": content}]


_REF = re.compile(r"\[[et]\d+\]")


#: BRIEF 466 (1): A NAME ALONE IS NO CHANGE. The thing a hand eats, drinks,
#: holds or uses is masked to `something` -- the noun phrase after one of these
#: verbs, up to a clause boundary -- so "eats a slice of pizza while wearing
#: headphones" and "eats cereal while wearing headphones" are one scene (460's
#: forty: the vision's name for his lunch went pizza, taco, sandwich, bagel,
#: cereal in ten minutes, and each name started a pass). The doing (the verb)
#: and the people stay in the key.
_HANDLING = (r"eat|eats|eating|ate|drink|drinks|drinking|drank|sip|sips|sipping"
             r"|chew|chews|chewing|munch|munches|munching|nibble|nibbles|nibbling"
             r"|bite|bites|biting|snack|snacks|snacking|hold|holds|holding|held"
             r"|use|uses|using|pick up|picks up|picking up|picked up"
             r"|take a bite of|takes a bite of|taking a bite of"
             r"|snack on|snacks on|snacking on")
_THING = re.compile(
    rf"\b(?P<verb>{_HANDLING})\s+(?:from\s+|on\s+|into\s+)?"
    r"(?P<thing>(?!something\b)[^,.;:!?\n()\[\]\"]+?)"
    r"(?=\s+(?:while|and|with|at|in|on|from|as|by|near|beside|over|to|for|then"
    r"|before|after|but|or)\b|[,.;:!?\n()\[\]\"]|$)",
    re.IGNORECASE)


def mask_names(text: str) -> str:
    """The handled thing's name masked to `something` (BRIEF 466 (1))."""
    return _THING.sub(lambda m: f"{m.group('verb').lower()} something", text or "")


def scene_key(fresh: str) -> str:
    """The unchanged-brief key: `brief.brief_key`'s normalisation (relative
    ages and the clock stripped) over the fresh part, with the starting rows'
    own ids stripped too -- the same thing seen again under a new row id is
    not a change -- and the name of what is eaten, drunk or held masked
    (`mask_names`): a food's name changing alone is no change."""
    return brief_mod.brief_key(mask_names(_REF.sub("", fresh or "")))


# ------------------------------------------------------- the cap (467 (2))

#: The lengths the longest valid line is built from: a long English word, and
#: the longest thing `touches` names (a roster name, an object label or a
#: want id). Lengths of text the model writes, never a token count.
LONG_WORD_CHARS = 12
TOUCH_CHARS = 32
#: Characters per token for the estimate: JSON's quotes, colons and braces
#: tokenize near one each, English near four, so a low ratio over-counts.
CHARS_PER_TOKEN = 2.5
#: The room above the longest valid line: whitespace the engine may put
#: between the fields, and a word the estimate under-counts.
TOKEN_MARGIN = 24
#: BRIEF 956: the longest line is indented as the engine writes a reply
#: (`mind.position.REPLY_INDENT`, held equal by test): the cites nest, and
#: their whitespace is characters too.
LINE_INDENT = 2


def longest_line() -> str:
    """BRIEF 467 (2): the longest line `validate` keeps, as the engine would
    write it (one field to a line): `THOUGHT_WORDS` long words, a `connect`
    (the kind with a `meets`), strength 10, the longest touch, a want id one collision step long
    (`build_wants` adds two digits per step) and the longest feeling. PURE."""
    obj = {
        #: BRIEF 956: every cite at its bound (REWORK: line numbers).
        **{name: [LINE_NUMBER_MAX] * CITES_MAX for name in LINE_FIELDS},
        "seen": ["e" + "9" * (SCENE_REF_CHARS - 1) for _ in range(CITES_MAX)],
        #: BRIEF 956c: the claims at their widest.
        "repeat": False,
        "earlier_line": LINE_NUMBER_MAX,
        "later_line": LINE_NUMBER_MAX,
        "thought": " ".join(["w" * LONG_WORD_CHARS] * THOUGHT_WORDS),
        #: the one kind that carries `meets`
        "kind": KIND_CONNECT,
        "strength": 10,
        "touches": "x" * TOUCH_CHARS,
        "meets": want_id("q", "longest", digits=WANT_ID_HEX + 2),
        "feeling": max(_emotions(), key=len),
    }
    return json.dumps({k: obj[k] for k in REPLY_ORDER}, indent=LINE_INDENT)


def line_tokens(text: str) -> int:
    """The token estimate of `text` (`CHARS_PER_TOKEN`). PURE."""
    return math.ceil(len(text) / CHARS_PER_TOKEN)


def token_cap() -> int:
    """The call's `max_tokens`: the schema's longest valid line plus the
    margin. Derived, so a field, a kind or a word more moves it."""
    return line_tokens(longest_line()) + TOKEN_MARGIN


MAX_TOKENS = token_cap()


# ------------------------------------------------------------ the faculty


@dataclass
class Health:
    last_pass_ts: float | None = None
    last_error: str | None = None
    counters: dict[str, int] = field(default_factory=lambda: {
        "passes": 0, "aborted": 0, "failed": 0, "deduped": 0, "waited": 0,
        PAUSED: 0, BAD_JSON: 0, TRUNCATED: 0})


def _onset() -> tuple[bool, int | None]:
    from ..tools.camera import onset_state

    busy, seq, _detail = onset_state()
    return busy, seq


def _robot_speaking() -> bool:
    try:
        from ..speaking_state import writer

        return bool(writer().describe().get("busy"))
    except Exception:  # noqa: BLE001 - an unknown is not speaking
        return False


class Subconscious:
    """The faculty. One pass at a time; rows that arrive during a pass wait."""

    def __init__(self, mind: Any, *, onset: Callable[[], tuple[bool, int | None]] | None = None,
                 speaking: Callable[[], bool] | None = None,
                 frame: Callable[[], Any] | None = None,
                 room_text: Callable[[float], str] | None = None) -> None:
        self.mind = mind
        self.store = mind.store
        self.onset = onset or _onset
        self.speaking = speaking or _robot_speaking
        self._frame = frame
        self._room_text = room_text
        self.waiting: list[Event] = []
        self._task: asyncio.Task[Any] | None = None
        self._need_row = False
        self.health_state = Health()
        self._prompt: str | None = None
        #: BRIEF 466 (1): the event kinds READ since the last pass, admitted or
        #: under the bar: a kind with none through a whole pass was absent.
        self._seen_kinds: set[str] = set()
        #: BRIEF 467 (2): the events of a pass his speech cancelled, by key,
        #: still in `waiting`: the next pass takes every one of them beside
        #: its own most salient, so what started the cancelled pass is in the
        #: first WHAT JUST CHANGED after he stops speaking.
        self._carried: list[tuple[str, int]] = []
        #: BRIEF 476 (3): the events of a pass whose Tier A look his onset
        #: cancelled. Their next pass does not look on Tier A again: a
        #: cancelled look is dropped, never re-sent.
        self._no_look: set[tuple[str, int]] = set()
        #: BRIEF 476 (4): the warm guard is re-armed once per process.
        self._rearmed = False

    # -- seams -----------------------------------------------------------

    def now(self) -> float:
        return float(self.mind.now())

    @property
    def prompt(self) -> str:
        if self._prompt is None:
            root = getattr(getattr(self.mind, "config", None), "prompts_root", "prompts")
            self._prompt = load_prompt(root)
        return self._prompt

    def _tz(self) -> str:
        return str(getattr(getattr(self.mind, "config", None), "tz", DEFAULT_TZ) or DEFAULT_TZ)

    def _session(self) -> str:
        return str(getattr(getattr(self.mind, "config", None), "session_id", "reachy"))

    def _state(self) -> dict[str, Any]:
        return dict(read_state(self.store, STATE) or {})

    def _save(self, state: Mapping[str, Any]) -> None:
        write_state(self.store, STATE, state, writer=WRITER)

    def present(self, now: float) -> tuple[list[str], int]:
        return brief_mod.present_roster(read_room(self.store), now)

    def quiet(self) -> bool:
        """BRIEF 459's `RestScalar.quiet` (`turn/gates.py`), read through the
        mind loop's door: `app._build_mind` wires `asleep=lambda:
        self.gates.rest.quiet`. Latched from depth 0.3 (the first heavy
        blink) until a wake of his; a stir does not clear it; the rest knob
        off reads not quiet. No double door: this is the one predicate."""
        door = getattr(self.mind, "asleep", None)
        try:
            return bool(door()) if callable(door) else False
        except Exception:  # noqa: BLE001
            return False

    def rest_depth(self) -> float:
        depth = getattr(self.mind, "rest_depth", None)
        try:
            return float(depth()) if callable(depth) else 0.0
        except Exception:  # noqa: BLE001
            return 0.0

    # -- BRIEF 476: the look and the warm guard --------------------------

    def _warm_last(self) -> Any:
        door = getattr(self.mind, "warm_last", None)
        try:
            return door() if callable(door) else None
        except Exception:  # noqa: BLE001 - no warm reading is no guard reading
            return None

    def _rearm(self) -> None:
        """The latch and any pending check are this process's: cleared once,
        before the first look is noted or the first warm judged."""
        if not self._rearmed:
            self._rearmed = True
            look_mod.rearm(self.store)

    def _note_look(self) -> None:
        try:
            self._rearm()
            look_mod.note_look(self.store, self._warm_last(), ended_at=time.time())
        except Exception:  # noqa: BLE001
            log.warning("subconscious: the look guard could not note a look", exc_info=True)

    def check_warm(self) -> str | None:
        """BRIEF 476 (4): re-arm once per process, then judge the first warm
        after a Tier A look (`look.check_warm`). Never raises."""
        try:
            self._rearm()
            return look_mod.check_warm(self.store, self._warm_last())
        except Exception:  # noqa: BLE001
            log.warning("subconscious: the warm guard could not be read", exc_info=True)
            return None

    def why_not_look(self, events: Sequence[Event]) -> str | None:
        """None when this pass's frame goes to Tier A; else why not."""
        if any((e.table, e.row_id) in self._no_look for e in events):
            return OFF_CARRIED
        try:
            busy, _seq = self.onset()
        except Exception:  # noqa: BLE001
            busy = False
        return look_mod.why_not_tier_a(self.store, onset_busy=bool(busy))

    async def _look(self, frame: str, now: float) -> look_mod.Look:
        """One Tier A look, its ledger row, and the warm guard's note."""
        gateway = getattr(self.mind, "gateway", None)
        if gateway is None:
            return look_mod.Look(error="no gateway")
        warm = self._warm_last()
        #: BRIEF 599: the Tier A look is deferrable too: a reply coming (not
        #: only his onset) closes it on gx10-1, and the pass carries its events.
        with deferrable.deferrable(look_mod.CONSUMER, nested=True):
            got = await look_mod.look(gateway, frame, onset=self.onset)
        try:
            self._rearm()
            look_mod.note_look(self.store, warm, ended_at=time.time())
        except Exception:  # noqa: BLE001
            log.warning("subconscious: the look guard could not note a look", exc_info=True)
        append_ledger(self.store, LEDGER_SOURCE, {
            "event": LOOK_EVENT, "origin": SOURCE, "at": now, **got.row(),
            "warm_before": look_mod.warm_point(warm)}, writer=WRITER)
        return got

    def in_speech(self) -> bool:
        """His onset to the end of the robot's reply playing (decision 174)."""
        try:
            busy, _seq = self.onset()
        except Exception:  # noqa: BLE001
            busy = False
        return bool(busy) or bool(self.speaking())

    # -- the rows --------------------------------------------------------

    def fetch_rows(self) -> tuple[dict[str, Any], Any, Any] | None:
        """BRIEF 490 (1): `read_rows`' store reads alone, so `run` can take
        them on a worker thread: the cursor row and the two scans past it.
        None when the cursor has never been written (`read_rows` adopts, once,
        on a first start); a failed scan is no rows, the next tick's."""
        state = dict(read_state(self.store, CURSOR_STATE) or {})
        cursor = dict(state.get("cursor") or {})
        if "ledger" not in cursor:
            return None
        try:
            ledger = self.store.query("ledger", where={"id": {">": as_int(cursor["ledger"])}},
                                      order="id asc", limit=LEDGER_SCAN)
            turns = self.store.query("turns", where={"id": {">": as_int(cursor.get("turns"))}},
                                     order="id asc", limit=LEDGER_SCAN)
        except Exception:  # noqa: BLE001 - a missed read is the next one's
            log.warning("subconscious: the rows could not be read", exc_info=True)
            return state, [], []
        return state, ledger, turns

    def read_rows(self, now: float,
                  fetched: tuple[dict[str, Any], Any, Any] | None = None) -> list[Event]:
        """The starting rows since the cursor, oldest first. A cursor that has
        never been written ADOPTS the newest ids and starts nothing, so a
        first start does not think about the whole ledger.

        `fetched` is `fetch_rows`' answer, read off the loop; without one the
        reads are taken here, as before 490."""
        if fetched is not None:
            state, ledger, turns = fetched
            state = dict(state)
            cursor = dict(state.get("cursor") or {})
            return self._events(now, state, cursor, ledger, turns)
        state = dict(read_state(self.store, CURSOR_STATE) or {})
        cursor = dict(state.get("cursor") or {})
        try:
            if "ledger" not in cursor:
                newest = self.store.query("ledger", order="id desc", limit=1)
                turns = self.store.query("turns", order="id desc", limit=1)
                cursor = {"ledger": as_int((newest or [{}])[0].get("id")),
                          "turns": as_int((turns or [{}])[0].get("id"))}
                state["cursor"] = cursor
                write_state(self.store, CURSOR_STATE, state, writer=WRITER)
                return []
            ledger = self.store.query("ledger", where={"id": {">": as_int(cursor["ledger"])}},
                                      order="id asc", limit=LEDGER_SCAN)
            turns = self.store.query("turns", where={"id": {">": as_int(cursor.get("turns"))}},
                                     order="id asc", limit=LEDGER_SCAN)
        except Exception:  # noqa: BLE001 - a missed read is the next one's
            log.warning("subconscious: the rows could not be read", exc_info=True)
            return []
        return self._events(now, state, cursor, ledger, turns)

    def _events(self, now: float, state: dict[str, Any], cursor: dict[str, Any],
                ledger: Any, turns: Any) -> list[Event]:
        """The rows read past the cursor, as events; the cursor moved past them."""
        events: list[Event] = []
        a_looks = 0
        for row in ledger or ():
            got = classify_ledger(row, now=now)
            if got is not None:
                events.append(got)
            elif is_gist_on_a(row):
                a_looks += 1
        if a_looks:
            #: BRIEF 476 (4): the gist's Tier A look is guarded by the same
            #: warm check as this faculty's own.
            self._note_look()
        session = self._session()
        for row in turns or ():
            if row.get("session_id") != session:
                continue
            got = classify_turn(row, now=now)
            if got is not None:
                events.append(got)
        if ledger or turns:
            if ledger:
                cursor["ledger"] = as_int(ledger[-1].get("id"))
            if turns:
                cursor["turns"] = as_int(turns[-1].get("id"))
            state["cursor"] = cursor
            write_state(self.store, CURSOR_STATE, state, writer=WRITER)
        return events

    def offer_reads(self) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any]]:
        """BRIEF 885 (3): `offer`'s store reads alone -- the cursor row, the
        room, this faculty's own row -- so `run` takes them on a worker thread.
        The live hold lines of 12-08 named `subconscious.offer ->
        common.read_state -> store.get` on the loop, every `WATCH_S` that
        brought rows."""
        return (dict(read_state(self.store, CURSOR_STATE) or {}), read_room(self.store),
                self._state())

    def offer(self, events: Sequence[Event], now: float,
              reads: tuple[dict[str, Any], dict[str, Any] | None, dict[str, Any]] | None = None
              ) -> int:
        """Events into the wait. Nobody present: dropped, and the empty clock
        runs. Returns how many now wait.

        `reads` is `offer_reads`' answer, read off the loop; without one the
        reads are taken here, as before 885."""
        if self.quiet():
            #: Quiet: no pass, and nothing waits for one -- what changed
            #: while it dozed is not news when it wakes.
            self.waiting.clear()
            return 0
        if reads is None:
            reads = self.offer_reads()
        cursor_state, room, own = reads
        names, unknowns = brief_mod.present_roster(room, now)
        state = dict(cursor_state)
        if not names and not unknowns:
            #: BRIEF 468 (1): the room empty is the visit's end.
            if state.get("empty_since") is None or state.get(VISIT_KEY):
                state["empty_since"] = state.get("empty_since") or now
                state[VISIT_KEY] = []
                write_state(self.store, CURSOR_STATE, state, writer=WRITER)
            self.waiting.clear()
            return 0
        since = state.get("empty_since")
        if since is not None:
            #: The reset itself is the pass's (it owns the stream row).
            if now - as_float(since) >= EMPTY_RESET_S:
                state["reset_due"] = True
            state["empty_since"] = None
            write_state(self.store, CURSOR_STATE, state, writer=WRITER)
        base = salience_needed(self.rest_depth())
        habit = _habit(dict(own))
        named = named_present(room, names, events)
        #: BRIEF 468 (1): a named person leaving or a new named arrival ends
        #: the visit: what was seen before it is new again.
        if any(visit_edge(e) for e in events) and state.get(VISIT_KEY):
            state[VISIT_KEY] = []
            write_state(self.store, CURSOR_STATE, state, writer=WRITER)
        visit = list(state.get(VISIT_KEY) or [])
        have = {(e.table, e.row_id) for e in self.waiting}
        added = seen = below = 0
        for e in events:
            self._seen_kinds.add(e.kind)
            if (e.table, e.row_id) in have or phantom(e, named):
                #: BRIEF 468 (3): an unnamed face beside a named person is his
                #: own under a new id; it starts nothing and is never told.
                continue
            if e.salience < _bar(base, habit, e.kind):
                below += 1
                continue
            if seen_before(e, visit):
                seen += 1
                continue
            self.waiting.append(e)
            have.add((e.table, e.row_id))
            added += 1
        if seen or below:
            self._count(seen=seen, below=below, now=now)
        if added:
            self._need_row = False
        return len(self.waiting)

    # -- the screen (468) -----------------------------------------------

    def _count(self, *, seen: int, below: int, now: float) -> None:
        """BRIEF 468 (4): the robot-day's `seen` and `below_bar`, on the row
        reader's own row. Never raises."""
        from mind.reach_out import robot_day

        try:
            state = dict(read_state(self.store, CURSOR_STATE) or {})
            day = robot_day(now, self._tz())
            got = dict(state.get(SCREENED_KEY) or {})
            if got.get("day") != day:
                got = {"day": day, SEEN: 0, BELOW_BAR: 0}
            got[SEEN] = as_int(got.get(SEEN)) + int(seen)
            got[BELOW_BAR] = as_int(got.get(BELOW_BAR)) + int(below)
            state[SCREENED_KEY] = got
            write_state(self.store, CURSOR_STATE, state, writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs a pass
            log.warning("subconscious: the screen's counts were not written", exc_info=True)

    def screened(self, now: float) -> dict[str, int]:
        """BRIEF 468 (4): `{seen, below_bar}` for the robot-day now."""
        from mind.reach_out import robot_day

        got = (read_state(self.store, CURSOR_STATE) or {}).get(SCREENED_KEY) or {}
        if not isinstance(got, Mapping) or got.get("day") != robot_day(now, self._tz()):
            return {SEEN: 0, BELOW_BAR: 0}
        return {SEEN: as_int(got.get(SEEN)), BELOW_BAR: as_int(got.get(BELOW_BAR))}

    def screen(self, now: float) -> int:
        """BRIEF 468 (1) and (2), WHERE THE PASS IS STARTED: each waiting event
        is held to its kind's bar as it stands now (a pass that ended
        `nothing` since it was admitted raised it) and to this visit's
        descriptions (a pass since may have put the same sight to the
        model). Events a cancelled pass carried are its own (467). Returns
        how many were held back."""
        if not self.waiting:
            return 0
        visit = list((read_state(self.store, CURSOR_STATE) or {}).get(VISIT_KEY) or [])
        base = salience_needed(self.rest_depth())
        habit = _habit(self._state())
        carried = set(self._carried)
        kept: list[Event] = []
        seen = below = 0
        for e in self.waiting:
            if (e.table, e.row_id) in carried:
                kept.append(e)
            elif e.salience < _bar(base, habit, e.kind):
                below += 1
            elif seen_before(e, visit):
                seen += 1
            else:
                kept.append(e)
        if seen or below:
            self.waiting = kept
            self._count(seen=seen, below=below, now=now)
        return seen + below

    def put_to_pass(self, events: Sequence[Event]) -> None:
        """BRIEF 468 (1): the descriptions of a pass's events join the visit
        (never-seen kinds aside), once each by row."""
        new = [e for e in events if not never_seen(e)]
        if not new:
            return
        state = dict(read_state(self.store, CURSOR_STATE) or {})
        visit = [v for v in state.get(VISIT_KEY) or () if isinstance(v, Mapping)]
        refs = {str(v.get("ref")) for v in visit}
        for e in new:
            ref = f"{e.table}:{e.row_id}"
            if ref not in refs:
                visit.append({"ref": ref, "text": e.text, "kind": e.kind})
                refs.add(ref)
        state[VISIT_KEY] = visit[-VISIT_MAX:]
        write_state(self.store, CURSOR_STATE, state, writer=WRITER)

    # -- habituation (466) ----------------------------------------------

    def bar(self, kind: str) -> float:
        """The salience a row of `kind` needs now: the rest bar plus the
        kind's habit (none while the kind is marked absent: its return is the
        edge)."""
        return _bar(salience_needed(self.rest_depth()), _habit(self._state()), kind)

    def habituate(self, state: dict[str, Any], events: Sequence[Event], t: Thought) -> None:
        """BRIEF 466 (1), after a pass that made a call: each kind in its
        events steps up on a `nothing` or a filed thought and falls back on
        strength `HABIT_RESET_STRENGTH` or more; a kind with habit that was
        neither in this pass, nor waiting, nor read since the last pass is
        marked absent, and its next row comes in at the rest bar."""
        habit = _habit(state)
        kinds = {e.kind for e in events}
        present = kinds | {e.kind for e in self.waiting} | self._seen_kinds
        self._seen_kinds = set()
        for kind in list(habit):
            if kind not in present:
                habit[kind] = {**habit[kind], "absent": True}
        quiet = t.kind == KIND_NOTHING or bool(t.filed)
        for kind in kinds:
            if not quiet and t.strength >= HABIT_RESET_STRENGTH:
                habit.pop(kind, None)
                continue
            lift = 0.0 if (habit.get(kind) or {}).get("absent") \
                else as_float((habit.get(kind) or {}).get("lift"))
            if quiet:
                lift = min(HABIT_MAX, round(lift + HABIT_STEP, 6))
            if lift > 0:
                habit[kind] = {"lift": lift, "absent": False}
            else:
                habit.pop(kind, None)
        state[HABIT_KEY] = habit

    def reset_stream(self, state: dict[str, Any], now: float) -> None:
        """Part 3 reset; part 2 is rewritten here and only here."""
        state["carry"] = carry_over(list(state.get("stream") or []),
                                    list(state.get("carry") or []))
        state["stream"] = []
        state["wants"] = build_wants(self.store, now)
        state["stream_started"] = now

    def clear_recent(self) -> None:
        """BRIEF 463: the empty-room reset drops the fresh list (an edge, not a
        clock); the standing line keeps its own age cap."""
        surface = read_state(self.store, SUBCONSCIOUS_SURFACE_KEY)
        if isinstance(surface, Mapping) and surface.get(NOTICED_RECENT):
            write_state(self.store, SUBCONSCIOUS_SURFACE_KEY,
                        {**surface, NOTICED_RECENT: []}, writer=WRITER)

    # -- the flow --------------------------------------------------------

    @property
    def in_flight(self) -> bool:
        return self._task is not None and not self._task.done()

    def _paused_row(self, events: Sequence[Any], *, why: str, at: str, now: float) -> None:
        """BRIEF 738 (5): one `subconscious.paused` row for a pass his speech
        (or a reply coming) paused: why, where (the look or the call), and the
        changes it carries into the next pass. Never raises."""
        try:
            append_ledger(self.store, LEDGER_SOURCE, {
                "event": PAUSED_EVENT, "why": str(why), "where": at,
                "carried": len(events), "kinds": sorted({str(e.kind) for e in events}),
                "at": round(float(now), 3)}, writer=WRITER)
        except Exception:  # noqa: BLE001 - accounting never costs a pass
            log.warning("subconscious: the paused row was not written", exc_info=True)

    def can_start(self, now: float, *, chained: bool = False) -> bool:
        """`chained` is the running pass asking for its successor, so its own
        task does not count as one in flight."""
        if (self.in_flight and not chained) or not self.waiting or self._need_row:
            return False
        if self.quiet():
            self.waiting.clear()
            return False
        names, unknowns = self.present(now)
        if not names and not unknowns:
            self.waiting.clear()
            return False
        self.screen(now)
        if not self.waiting:
            return False
        if self.in_speech():
            #: A pass not started while speech is in flight (not `paused`,
            #: which is a pass his speech cancelled, BRIEF 467 (2)).
            self.health_state.counters["waited"] += 1
            return False
        return True

    def maybe_start(self, now: float) -> bool:
        """Start the pass task if the wait holds a row and nothing forbids it."""
        if not self.can_start(now):
            return False
        #: TAKEN NOW, before the task runs, so a row read while the pass is in
        #: flight waits for the next pass and never joins this one.
        self._task = asyncio.ensure_future(self._chain(self.take()))
        return True

    async def _chain(self, events: list[Event]) -> None:
        """One pass, then the next while rows wait (each started by its rows)."""
        while True:
            #: BRIEF 599 (decision 216): a pass does not START while a reply is
            #: coming or being spoken (598's hold, `wait_to_start`); one a reply
            #: aborted in flight (its call is deferrable, `_call`) put its
            #: events back, and its successor waits here and runs after.
            await wait_to_start(getattr(self.mind, "_hold", None), tier_b=True)
            await self.pass_once(self.now(), events)
            if not self.can_start(self.now(), chained=True):
                return
            events = self.take()

    async def run(self) -> dict[str, Any]:
        """The job: read the rows, offer them, start a pass if one may."""
        now = self.now()
        #: BRIEF 476 (4): the first warm after a Tier A look, against the one
        #: before it.
        self.check_warm()
        #: BRIEF 458 (5): the let-pass checks whose window has closed, judged
        #: by the agenda cooling's own watcher over the attention row.
        self.settle_attention(now)
        #: BRIEF 490 (1): the two scans past the cursor, every `WATCH_S`, off
        #: the loop; classifying and moving the cursor stay on it.
        fetched = await asyncio.to_thread(self.fetch_rows)
        events = self.read_rows(now, fetched)
        #: BRIEF 885 (3): and `offer`'s reads, after the cursor's write.
        waiting = (self.offer(events, now, await asyncio.to_thread(self.offer_reads))
                   if events else len(self.waiting))
        started = self.maybe_start(now)
        return {"events": len(events), "waiting": waiting, "started": started}

    def take(self) -> list[Event]:
        """The `TAKE` most salient waiting events, out of the wait, and
        (BRIEF 467 (2)) every event a cancelled pass carried, whatever its
        salience: up to `TAKE` more."""
        carried = set(self._carried)
        self._carried = []
        kept = [e for e in self.waiting if (e.table, e.row_id) in carried][:TAKE]
        ranked = sorted((e for e in self.waiting if (e.table, e.row_id) not in carried),
                        key=lambda e: (-e.salience, e.row_id))
        taken = kept + ranked[:TAKE]
        keys = {(e.table, e.row_id) for e in taken}
        self.waiting = [e for e in self.waiting if (e.table, e.row_id) not in keys]
        self.put_to_pass(taken)
        return sorted(taken, key=lambda e: e.at)

    # -- one pass --------------------------------------------------------

    def _room(self, now: float) -> str:
        if self._room_text is not None:
            return self._room_text(now)
        try:
            from ..context.assembly import LiveBlockSource

            return LiveBlockSource(self.store).room(now)
        except Exception:  # noqa: BLE001
            log.debug("subconscious: room unreadable", exc_info=True)
            return ""

    def _standing(self, now: float) -> tuple[list[str], list[str]]:
        """`(EXPECTED BUT NOT, ME)` from brief.py's emitters: the ripe
        deviations, and the mood line with the strongest need."""
        try:
            inp = brief_mod.read_inputs(self.store, now, tz=self._tz())
        except Exception:  # noqa: BLE001
            return [], []

        def lines(emit: Any) -> list[str]:
            try:
                return list(emit(inp))
            except Exception:  # noqa: BLE001
                return []

        expected = [x.strip() for x in lines(brief_mod._expected_block)[1:]]
        me = [x.split(":", 1)[1].strip() if x.startswith(("ME:", "WANTING:")) else x
              for x in lines(brief_mod._me_line) + lines(brief_mod._wanting_line)]
        return expected, me

    def _touchable(self, wants: Sequence[Mapping[str, str]], events: Sequence[Event],
                   names: Sequence[str]) -> list[str]:
        out = [w["id"] for w in wants] + list(names)
        for e in events:
            out += list(e.labels)
            if e.who:
                out.append(e.who)
        room = read_room(self.store) or {}
        for obj in room.get("objects") or ():
            if isinstance(obj, dict) and obj.get("label"):
                out.append(str(obj["label"]))
        return out

    async def _frame_url(self) -> str | None:
        if self._frame is not None:
            got = self._frame()
            return await got if asyncio.iscoroutine(got) else got
        cfg = getattr(self.mind, "camera_config", None)
        if cfg is None:
            return None
        from ..tools.camera import data_url, downscale, fetch_frame

        raw = await fetch_frame(cfg, transport=getattr(self.mind, "camera_transport", None))
        jpeg, _dims = await asyncio.to_thread(downscale, raw, max_px=FRAME_PX,
                                              quality=cfg.camera_jpeg_quality)
        return data_url(jpeg)

    def messages(self, state: Mapping[str, Any], events: Sequence[Event], *, fresh: str,
                 frame: str | None, seen: str | None = None) -> list[dict[str, Any]]:
        """Four parts, cache order: who it is (system), wants, stream, fresh.
        BRIEF 476 (1): `seen` is Tier A's account of the frame, carried as text
        in place of the image."""
        return build_messages(self.prompt, state, fresh=fresh, frame=frame, seen=seen)

    async def _call(self, messages: list[dict[str, Any]], *, budget_s: float
                    ) -> tuple[Any, str | None]:
        """`(reply, error)`. The call is its own task so a new onset can close
        its socket; `error` is `aborted_for_voice`, `deadline` or the
        transport's own words."""
        gateway = getattr(self.mind, "gateway", None)
        if gateway is None:
            return None, "no gateway"
        try:
            _busy, seq0 = self.onset()
        except Exception:  # noqa: BLE001
            seq0 = None
        req = JsonRequest(tier=TIER, priority=PRIORITY, deadline_s=max(0.1, budget_s),
                          messages=messages, schema=schema(), schema_name="subconscious",
                          max_tokens=MAX_TOKENS,
                          **_sampling.request_kwargs(_sampling.THINKING),
                          tags={"consumer": SOURCE})
        #: BRIEF 599: deferrable work, so a reply coming aborts it in flight
        #: (`ModelGateway.abort_deferrable`); the task carries the scope.
        with deferrable.deferrable(SOURCE, nested=True):
            call = asyncio.ensure_future(gateway.complete_json(req))
        watch = asyncio.ensure_future(self._watch_onset(seq0))
        try:
            done, _pending = await asyncio.wait({call, watch}, timeout=max(0.1, budget_s),
                                                return_when=asyncio.FIRST_COMPLETED)
        finally:
            watch.cancel()
        if call in done:
            try:
                return call.result(), None
            except (AmbientHeld, AmbientAborted):
                #: The gateway's own speech hold: the robot is talking. Not a
                #: failure -- the events wait for the speech to end.
                return None, HELD
            except BadJson as exc:
                #: BRIEF 467 (2): a reply the cap cut is its own cause.
                if getattr(exc, "finish_reason", None) == "length":
                    return None, f"{TRUNCATED}: {exc}"
                #: BRIEF 460 (5): counted by its cause.
                return None, f"{BAD_JSON}: {exc}"
            except Exception as exc:  # noqa: BLE001 - a failed call writes no thought
                return None, f"{type(exc).__name__}: {exc}"
        call.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await call
        return None, (ABORTED if watch in done else "deadline")

    async def _watch_onset(self, seq0: int | None) -> None:
        from ..tools.camera import is_new_onset

        while True:
            await asyncio.sleep(ONSET_POLL_S)
            try:
                busy, seq = self.onset()
            except Exception:  # noqa: BLE001
                continue
            if is_new_onset(bool(busy), seq, seq0):
                return

    async def pass_once(self, now: float, events: list[Event] | None = None
                        ) -> dict[str, Any]:
        """One pass over the most salient waiting events. Never raises."""
        if events is None:
            events = self.take()
        if not events:
            return {"ok": False, "why": "nothing waiting"}
        state = self._state()
        cursor = dict(read_state(self.store, CURSOR_STATE) or {})
        if cursor.pop("reset_due", False):
            self.reset_stream(state, now)
            self.clear_recent()
            #: BRIEF 466 (1): the room was empty; everything comes back new.
            state[HABIT_KEY] = {}
            write_state(self.store, CURSOR_STATE, cursor, writer=WRITER)
        elif not state.get("stream_started"):
            self.reset_stream(state, now)
        elif stream_tokens(list(state.get("stream") or [])) > STREAM_TOKENS:
            self.reset_stream(state, now)
        names, unknowns = self.present(now)
        named = named_present(read_room(self.store), names, events)
        #: BRIEF 600 (decision 216, the loop): his half-hour of turns is read
        #: and folded on a worker thread. On the loop it held it 269 ms on
        #: gx10-1 inside a reply (2026-11-23 02:19:57Z, `loop_watch`).
        talk, heard_as = await asyncio.to_thread(read_talk, self.store, now,
                                                 session=self._session(), events=events)
        self.hear_own(state, talk)
        expected, me = self._standing(now)
        #: BRIEF 466 (3): a named person the roster holds in view but the
        #: committed count missed (his face minting an anon id) is HERE.
        #: BRIEF 468 (3): and while one is, no unnamed face is HERE, in the
        #: ROOM or in EVENTS (466's hour: "a stranger sits beside Ryan" at 5
        #: while he sat alone). Nobody named: an unnamed arrival as before.
        if named:
            here = ([n for n in names if not unnamed(n)]
                    + [n for n in named if n not in names])
        else:
            here = list(names) + ["a stranger"] * max(0, int(unknowns))
        shown = [e for e in events if not phantom(e, named)]
        if not shown:
            self._save(state)
            return {"ok": False, "why": "phantom"}
        #: BRIEF 703 (3): an overheard row that is his turn is not shown twice.
        shown = without_his_echo(shown, talk)
        if not shown:
            self._save(state)
            return {"ok": False, "why": SAME_UTTERANCE}
        room_text = without_phantoms(self._room(now), named)
        #: BRIEF 956 REWORK (1): the shown lines, numbered, repeats marked.
        lines = number_talk(talk, shown, heard_as, now=now)
        fresh = render_fresh(shown, room=room_text, here=here,
                             turns=[s.line for s in lines], expected=expected, me=me,
                             in_talk={s.ref: s.n for s in lines})
        #: What a `connect` may meet: a want's id, and only that (BRIEF 466
        #: (2)); his turns stay under HE SAID for a later event to be seen
        #: beside, never as an end of a connection.
        meetable = [w["id"] for w in (state.get("wants") or [])]
        key = scene_key(fresh)
        if key == state.get("last_key"):
            self.health_state.counters["deduped"] += 1
            self._save(state)
            return {"ok": False, "why": "unchanged key"}
        started = time.monotonic()
        frame = None
        seen: str | None = None
        eye = EYE_NONE
        if any(e.kind in VISUAL_EVENTS for e in events):
            try:
                frame = await asyncio.wait_for(self._frame_url(), timeout=DEADLINE_S)
            except Exception as exc:  # noqa: BLE001 - no frame is a text pass
                log.info("subconscious: no frame (%s)", type(exc).__name__)
        if frame:
            eye = EYE_B
            #: BRIEF 476 (1): outside a conversation the frame goes to Tier A
            #: first, and the pass thinks over its account, not the image.
            if self.why_not_look(events) is None:
                got = await self._look(frame, now)
                if got.cancelled:
                    #: (3): his onset closed the look. Dropped, never re-sent:
                    #: the pass waits for the speech to end, as a pass his
                    #: speech cancelled always has, and its events carry.
                    keys = [(e.table, e.row_id) for e in events]
                    self._no_look.update(keys)
                    self.waiting = list(events) + self.waiting
                    self.health_state.last_error = ABORTED
                    self.health_state.counters["aborted"] += 1
                    self.health_state.counters[PAUSED] += 1
                    self._carried = [*keys, *(k for k in self._carried if k not in keys)]
                    await asyncio.to_thread(self._paused_row, events, why=ABORTED, at="look",
                                            now=now)
                    await asyncio.to_thread(self._save, state)
                    return {"ok": False, "why": ABORTED}
                if got.ok:
                    seen, frame, eye = got.text, None, EYE_A
                #: The pass's own budget starts after the look: nobody waits.
                started = time.monotonic()
        budget = DEADLINE_S - (time.monotonic() - started)
        reply, error = await self._call(self.messages(state, events, fresh=fresh, frame=frame,
                                                      seen=seen),
                                        budget_s=budget)
        if error is not None:
            #: A failed or aborted pass writes no thought; its events return.
            self.waiting = list(events) + self.waiting
            self.health_state.last_error = error
            if error in (ABORTED, HELD):
                self.health_state.counters["aborted"] += 1
                #: BRIEF 467 (2): paused, and its change carried into the next
                #: pass rather than left to compete with what arrives during
                #: his speech.
                self.health_state.counters[PAUSED] += 1
                keys = [(e.table, e.row_id) for e in events]
                self._carried = [*keys, *(k for k in self._carried if k not in keys)]
                await asyncio.to_thread(self._paused_row, events, why=error, at="call",
                                            now=now)
            else:
                self.health_state.counters["failed"] += 1
                if error.startswith(BAD_JSON):
                    self.health_state.counters[BAD_JSON] += 1
                elif error.startswith(TRUNCATED):
                    self.health_state.counters[TRUNCATED] += 1
                self._need_row = True
            await asyncio.to_thread(self._save, state)
            return {"ok": False, "why": error}
        latency_ms = int((time.monotonic() - started) * 1000)
        thought = validate(reply, touchable=self._touchable(
            list(state.get("wants") or []), events, names), meetable=meetable)
        #: BRIEF 956 (b), (c): its cites against what this pass was shown.
        thought = check_cites(thought, shown_lines(lines), scenes_shown(
            shown, room=bool(room_text.strip() or here), frame=bool(frame or seen)))
        #: BRIEF 753: a thought near in meaning to one still held reinforces
        #: it and is not a new thought; the held ones decay by half-life.
        meaning = await self._meaning_vector(thought)
        held = still_held(list(state.get(KEPT_KEY) or []), now)
        state[KEPT_KEY] = held
        #: BRIEF 798 (6): a cosine per held thought, on a worker thread.
        match = await asyncio.to_thread(repeat_of, meaning, held, now)
        if match is not None:
            out = self.reinforce_row(state, match[0], thought, events, now=now,
                                     cos=match[1])
            state["last_key"] = key
            self._save(state)
            self.health_state.last_pass_ts = now
            self.health_state.counters["passes"] += 1
            return {"ok": True, **out}
        #: BRIEF 466 (3), 459's rule (4): the stranger filing only when no
        #: named person is present -- an anon id beside him is most often his
        #: own face under changed light.
        thought = filed_by_noise(thought, events, list(state.get("stream") or []), now=now,
                                 only_strangers=not named and not names and unknowns > 0)
        #: BRIEF 906 (a): the met want's mark loads the agenda (and, at its
        #: first touch, every item's grounds), and the declined raise reads
        #: his turn and the agenda: both on a worker thread. On the loop the
        #: mark held it 143.6 s at 12-08 21:55:32Z.
        thought = await asyncio.to_thread(self._filed_off_loop, state, thought, events, now)
        self.habituate(state, events, thought)
        self._no_look.difference_update((e.table, e.row_id) for e in events)
        #: BRIEF 707 (2): a connect's thought is embedded before it is filed,
        #: so its taste is read at its making, before the gate it opens.
        vector = await self._connect_vector(thought)
        meet = await self._meet_cosine(state, thought, vector)
        #: BRIEF 906 (a): the thought's effects -- attention's connect (its
        #: curiosity read, 1,031 ms on the loop at 12-08 21:54:27Z, and its
        #: pursuit's agenda load) and the met want's mark -- on a worker
        #: thread, the route 618 gave the turn's reads.
        out = await asyncio.to_thread(
            functools.partial(self.apply, state, thought, events, now=now, frame=bool(frame),
                              latency_ms=latency_ms, eye=eye, meet_cosine=meet))
        if meaning is not None and thought.kind != KIND_NOTHING and not thought.filed:
            state[KEPT_KEY] = [*held, kept_entry(out.get("ledger_id"), thought.thought,
                                                 meaning, now=now)]
        if vector is not None:
            from . import want_taste

            attention = (out.get("effect") or {}).get("attention") or {}
            if attention.get("ok") and attention.get("agenda_ref"):
                want_taste.note_vector(self.store, str(attention["agenda_ref"]), vector,
                                       now=now)
        state["last_key"] = key
        self._save(state)
        self.health_state.last_pass_ts = now
        self.health_state.counters["passes"] += 1
        return {"ok": True, **out}

    async def _meaning_vector(self, t: Thought) -> list[float] | None:
        """BRIEF 753: a thought's vector through the gateway's embedder (the
        one 737 measured with), for the repeat rule. None for a `nothing`,
        with no gateway embedder, or on any failure: the word guard then
        stands alone. Never raises."""
        text = str(t.thought or "").strip()
        if t.kind == KIND_NOTHING or not text:
            return None
        embed = getattr(getattr(self.mind, "gateway", None), "embed", None)
        if embed is None:
            return None
        try:
            got = await embed([text], deadline_s=REPEAT_EMBED_DEADLINE_S, priority=1,
                              tags={"consumer": REPEAT_CONSUMER})
            return [float(x) for x in got[0]] if got and got[0] else None
        except Exception:  # noqa: BLE001 - an unembedded thought is judged by words
            log.warning("subconscious: the thought was not embedded", exc_info=True)
            return None

    def reinforce_row(self, state: dict[str, Any], entry: Mapping[str, Any], t: Thought,
                      events: Sequence[Event], *, now: float, cos: float) -> dict[str, Any]:
        """BRIEF 753: `t` repeats the held `entry`: the entry's count and last
        seen move, one `REPEAT_EVENT` row names it, and nothing else is done
        -- no thought row, no surface line, no attention, curiosity, mull or
        connect. A feeling refreshes its episode and pushes nothing (703 (2)).
        The pass habituates as a filed one."""
        from . import route_effects

        self.habituate(state, events, _filed(t, REPEAT_EVENT))
        self._no_look.difference_update((e.table, e.row_id) for e in events)
        effect: dict[str, Any] = {}
        if t.feeling:
            took = route_effects.apply_emotion(
                self.store, t.feeling, FEEL_BASE + FEEL_PER_STRENGTH * t.strength, now=now,
                nuance=t.thought, source=SOURCE, tz=self._tz(), refresh=True)
            effect["feel"] = FEEL_REFRESHED if took else False
        again = reinforce(entry, now)
        state[KEPT_KEY] = [again if e is entry else e
                           for e in list(state.get(KEPT_KEY) or [])]
        row = {
            "event": REPEAT_EVENT,
            "origin": SOURCE,
            "at": now,
            "of": entry.get("ledger_id"),
            "count": again["count"],
            "first_at": again["first_at"],
            "last_seen": again["last_seen"],
            "cosine": round(float(cos), 4),
            **t.as_dict(),
            "cites": [e.cite() for e in events],
            "effect": effect,
        }
        ledger_id = append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
        today = dict(state.get("today") or {})
        day = local_date(now, self._tz())
        if today.get("day") != day:
            today = {"day": day, "counts": {}}
        counts = dict(today.get("counts") or {})
        counts[REPEAT_EVENT] = as_int(counts.get(REPEAT_EVENT)) + 1
        today["counts"] = counts
        state["today"] = today
        state["last_pass_ts"] = now
        return {"kind": KIND_NOTHING, "reinforced": entry.get("ledger_id"),
                "count": again["count"], "ledger_id": ledger_id, "effect": effect}

    async def _connect_vector(self, t: Thought) -> list[float] | None:
        """BRIEF 707 (2): a connect's thought, embedded through the gateway
        (the store's embedder, never a turn's). None for any other kind, with
        no gateway, or on any failure. Never raises."""
        if t.kind != KIND_CONNECT or not str(t.thought or "").strip():
            return None
        embed = getattr(getattr(self.mind, "gateway", None), "embed", None)
        if embed is None:
            return None
        try:
            from . import want_taste

            got = await embed([str(t.thought).strip()], deadline_s=want_taste.EMBED_DEADLINE_S,
                              priority=want_taste.EMBED_PRIORITY,
                              tags={"consumer": want_taste.CONSUMER})
            return [float(x) for x in got[0]] if got else None
        except Exception:  # noqa: BLE001 - a taste never costs the thought
            log.warning("subconscious: the connect was not embedded", exc_info=True)
            return None

    async def _meet_cosine(self, state: Mapping[str, Any], t: Thought,
                           vector: Sequence[float] | None) -> float | None:
        """BRIEF 715 (ii): how near in meaning a connect's thought is to the
        want it says it meets (`cosine` of 707's vectors), for the floor; None
        when it cannot be judged (the pass's id then stands) or names no want
        (a turn of his, or no connect at all). Never raises."""
        from mind import attention

        if t.kind != KIND_CONNECT or not t.meets or attention.is_turn_ref(t.meets):
            return None
        line = want_line(state, t.meets)
        embed = getattr(getattr(self.mind, "gateway", None), "embed", None)
        if vector is None or not line or embed is None:
            return None
        try:
            from . import want_taste

            got = await embed([line], deadline_s=want_taste.EMBED_DEADLINE_S,
                              priority=want_taste.EMBED_PRIORITY,
                              tags={"consumer": want_taste.CONSUMER})
            return round(cosine(vector, got[0]), 4) if got else None
        except Exception:  # noqa: BLE001 - an unjudged meet refuses nothing
            log.warning("subconscious: the want was not embedded", exc_info=True)
            return None

    def hear_own(self, state: dict[str, Any], talk: Sequence[Said]) -> int:
        """BRIEF 464 (1): the robot's spoken lines into the day's stream, one
        line each and once each (`said_through`, a turn id, is the cursor),
        under the stream's own token budget. Returns how many were added."""
        through = as_int(state.get("said_through"))
        new = [s for s in talk if s.mine and s.turn_id > through]
        if not new:
            return 0
        state["stream"] = [*list(state.get("stream") or []),
                           *({"at": s.at, "said": s.day or s.line, "turn_id": s.turn_id}
                             for s in new)]
        state["said_through"] = max(s.turn_id for s in new)
        return len(new)

    # -- the effects -----------------------------------------------------

    def apply(self, state: dict[str, Any], t: Thought, events: Sequence[Event], *,
              now: float, frame: bool, latency_ms: int | None = None,
              eye: str | None = None, meet_cosine: float | None = None) -> dict[str, Any]:
        """Brief 457 (5): the stream, one ledger row, and the kind's effect.
        BRIEF 476 (1): `eye` is which eye the pass had (`a`, `b`, `none`).
        BRIEF 715 (ii): `meet_cosine` is how near in meaning a connect is to
        the want it names (`_meet_cosine`), for the floor; None is unjudged
        (the pass's id stands)."""
        from . import route_effects

        effect: dict[str, Any] = {}
        if t.feeling:
            #: BRIEF 628: a raise like any other, so a thought that keeps
            #: returning builds the episode and meets the momentum -- BRIEF 703
            #: (1): the momentum of what it is ABOUT (`feel_cause`, matched to
            #: a live trace by `same_thing`), never of every thought of its tag.
            intensity = FEEL_BASE + FEEL_PER_STRENGTH * t.strength
            if t.filed == FILED_DUPLICATE:
                #: BRIEF 703 (2): the guard ruled it a repeat: felt once.
                took = route_effects.apply_emotion(
                    self.store, t.feeling, intensity, now=now, nuance=t.thought,
                    source=SOURCE, tz=self._tz(), refresh=True)
                effect["feel"] = FEEL_REFRESHED if took else False
            else:
                key = feel_cause(t, events)
                effect["feel"] = route_effects.apply_emotion(
                    self.store, t.feeling, intensity, now=now, nuance=t.thought,
                    source=SOURCE, tz=self._tz(),
                    cause=lambda mood_row: same_thing(key, _live_causes(mood_row, now)))
        if t.kind == KIND_WONDER:
            from mind import curiosity

            labels = sorted({label for e in events for label in e.labels})
            got = curiosity.add(self.store, t.thought, now=now, about=t.touches,
                                ephemeral=True, origin=SOURCE,
                                triggers={"verbs": [], "classes": labels},
                                cites=[e.cite() for e in events])
            effect["wonder"] = {"action": got.get("action"), "key": got.get("key")}
        if t.kind in (KIND_NOTICE, KIND_CONNECT):
            effect["attention"] = self.attend(state, t, events, now=now,
                                              meet_cosine=meet_cosine)
        if t.kind == KIND_CONNECT and t.meets:
            self.note_met(state, t, effect.get("attention") or {}, now=now)
        row = {
            "event": LEDGER_EVENT,
            "origin": SOURCE,
            "at": now,
            **t.as_dict(),
            "filed": t.filed or None,
            #: BRIEF 466 (4): the model's strength on a filed thought.
            **({"was": t.was} if t.was is not None else {}),
            #: Ids only: no text of his rides this row. `cites` is what
            #: STARTED the pass; BRIEF 956: `turn_ids` is the turns the thought
            #: itself rests on (its `heard`), never a turn that only rode in.
            "cites": [e.cite() for e in events],
            "turn_ids": [int(h["turn"][1:]) for h in t.heard
                         if _TURN_ID.fullmatch(h["turn"])],
            **({"dropped": list(t.dropped)} if t.dropped else {}),
            "frame": bool(frame),
            LOOK_EYE: eye or (EYE_B if frame else EYE_NONE),
            "latency_ms": latency_ms,
            "effect": effect,
        }
        ledger_id = append_ledger(self.store, LEDGER_SOURCE, row, writer=WRITER)
        entry = {"at": now, "changed": truncate("; ".join(e.text for e in events), 200),
                 **t.as_dict(), "ledger_id": ledger_id}
        state["stream"] = [*list(state.get("stream") or []), entry]
        today = dict(state.get("today") or {})
        day = local_date(now, self._tz())
        if today.get("day") != day:
            today = {"day": day, "counts": {}}
        counts = dict(today.get("counts") or {})
        counts[t.kind] = as_int(counts.get(t.kind)) + 1
        today["counts"] = counts
        state["today"] = today
        state["last_pass_ts"] = now
        if t.kind != KIND_NOTHING and t.strength >= SURFACE_FRESH_MIN_STRENGTH:
            line = {"text": t.thought, "at": now, "strength": t.strength,
                    "kind": t.kind, "ledger_id": ledger_id,
                    #: BRIEF 956 (c): from its own cites first.
                    NOTICED_SOURCE: cited_source(t) or noticed_source(events)}
            surface = dict(read_state(self.store, SUBCONSCIOUS_SURFACE_KEY) or {})
            recent = [e for e in surface.get(NOTICED_RECENT) or () if isinstance(e, Mapping)]
            surface[NOTICED_RECENT] = [*recent, line][-SURFACE_RECENT_MAX:]
            if t.strength >= SURFACE_MIN_STRENGTH:
                surface.update(line)
            write_state(self.store, SUBCONSCIOUS_SURFACE_KEY, surface, writer=WRITER)
        return {"kind": t.kind, "strength": t.strength, "ledger_id": ledger_id,
                "effect": effect}

    # -- BRIEF 654 (3): a subject he would not take ---------------------

    def filed_by_not_his(self, t: Thought, events: Sequence[Event]) -> Thought:
        """A thought of this exchange on the subject of a raise his turn in it
        declined (`agenda.declined_subjects`, `curiosity.on_subject`) is filed
        `FILED_NOT_HIS`. Never raises: an unread raise files nothing."""
        if t.kind == KIND_NOTHING:
            return t
        try:
            from mind import agenda, curiosity

            text = f"{t.thought} {t.touches}"
            for e in events:
                if e.table != "turns" or e.kind != EV_HIS_TURN:
                    continue
                #: His own words, from his row: the event's text is framed.
                rows = self.store.query("turns", where={"id": int(e.row_id)}, limit=1)
                said = str((rows[0] if rows else {}).get("text") or "")
                for record in agenda.declined_subjects(self.store, said, at=e.at):
                    if curiosity.on_subject(record, text):
                        log.info("subconscious: a %s thought is on %s, which his turn "
                                 "%s did not take; filed", t.kind, record.get("key"),
                                 e.row_id)
                        return _filed(t, FILED_NOT_HIS)
        except Exception:  # noqa: BLE001 - the filing never costs the pass
            log.warning("subconscious: the declined raise was not read", exc_info=True)
        return t

    # -- one connect per want (460) -------------------------------------

    def _met_key(self, state: Mapping[str, Any], meets: str) -> tuple[str, str]:
        """`(key, want ref)`: a want's id is its ROW (ids renumber at a
        stream reset; the row does not); a turn id is itself."""
        for want in state.get("wants") or ():
            if isinstance(want, Mapping) and str(want.get("id")) == meets:
                ref = str(want.get("ref") or "")
                return f"want:{ref or meets}", ref
        return meets, ""

    def _want_row(self, prefix: str, ref: str) -> Mapping[str, Any] | None:
        """The want's row as it stands NOW, or None when it is gone."""
        try:
            if prefix in ("q", "p"):
                #: BRIEF 648: the one row, by its key -- it was the whole
                #: ledger read to pick one entry out of it.
                from mind.residents import CURIOSITY_PREFIX

                if not ref.startswith(CURIOSITY_PREFIX):
                    return None
                payload = (self.store.get("state", ref) or {}).get("json")
                return payload if isinstance(payload, dict) else None
            if prefix == "g":
                from mind import goals

                return goals.find(goals.load(self.store), ref)
            if prefix == "n":
                from mind import intentions

                for row in intentions.load(self.store).get("intentions") or ():
                    if isinstance(row, Mapping) and str(row.get("id")) == ref:
                        return row
        except Exception:  # noqa: BLE001 - an unreadable want is a gone one
            log.debug("subconscious: the want %s is unreadable", ref, exc_info=True)
        return None

    def want_mark(self, state: Mapping[str, Any], meets: str,
                  record: Mapping[str, Any]) -> str:
        """The met want's EDGE: its row's words and standing (`_mark_view`),
        the agenda's raise mark on the item the passing connect offered, and
        attention's spend stamp and let-pass cooling on the thing it was
        about. Any of them moving is the want changing. Never raises."""
        import json

        _key, ref = self._met_key(state, meets)
        mark: dict[str, Any] = {}
        if ref:
            mark["row"] = _mark_view(self._want_row(meets[:1], ref))
        agenda_ref = str(record.get("agenda_ref") or "")
        about = str(record.get("about") or "").strip()
        try:
            from mind.candidates import ref_for

            from mind import agenda, attention, cooling

            if agenda_ref:
                raised = agenda.load(self.store).get("raised") or {}
                mark["raised"] = sorted(str(day) for ident, day in raised.items()
                                        if ref_for(str(ident)) == agenda_ref)
            if about:
                att = attention.load(self.store)
                target = (att.get("targets") or {}).get(about)
                mark["spent_at"] = (target.get("spent_at")
                                    if isinstance(target, Mapping) else None)
                mark["cooling"] = (att.get(cooling.STATE_KEY) or {}).get(about)
        except Exception:  # noqa: BLE001 - an unread mark is the row alone
            log.debug("subconscious: the want's mark is partly unread", exc_info=True)
        return json.dumps(mark, sort_keys=True, default=str)

    def _filed_off_loop(self, state: Mapping[str, Any], t: Thought,
                        events: Sequence[Event], now: float) -> Thought:
        """BRIEF 906 (a): `filed_by_met` then `filed_by_not_his`, run by
        `pass_once` on a worker thread (each reads the agenda)."""
        return self.filed_by_not_his(self.filed_by_met(state, t, now=now), events)

    def filed_by_met(self, state: Mapping[str, Any], t: Thought, *, now: float) -> Thought:
        """BRIEF 460 (2): a `connect` on a want already met today, its row
        unchanged since, is filed `met`: its stream line and nothing else."""
        if t.kind != KIND_CONNECT or not t.meets:
            return t
        key, _ref = self._met_key(state, t.meets)
        record = (state.get(MET_KEY) or {}).get(key)
        if not isinstance(record, Mapping):
            return t
        #: BRIEF 486: the passed connect's pressure against this one's want.
        if self.met_pressure(state, t.meets, now=now) <= met_want(t.strength):
            return t
        if record.get("mark") != self.want_mark(state, t.meets, record):
            return t
        return _filed(t, FILED_MET, keep_feeling=False)

    def met_pressure(self, state: Mapping[str, Any], meets: str, *, now: float) -> float:
        """BRIEF 486: what the connect that passed on this want leaves now."""
        from mind.common import pressure

        key, _ref = self._met_key(state, meets)
        record = (state.get(MET_KEY) or {}).get(key)
        if not isinstance(record, Mapping):
            return 0.0
        at = record.get("at")
        if not isinstance(at, (int, float)) or isinstance(at, bool):
            return 0.0
        return pressure(float(at), now=now, weight=MET_W, half_life=MET_HL_S)

    def note_met(self, state: dict[str, Any], t: Thought, attended: Mapping[str, Any], *,
                 now: float) -> None:
        """The connect that passed: its want's mark as it stands AFTER the
        connect's own effects (the spike, the item, the arm), so only a later
        change is an edge. BRIEF 486: a record is dropped after `MET_KEPT_S`
        (was: yesterday's)."""
        day = local_date(now, self._tz())
        key, _ref = self._met_key(state, t.meets)
        record: dict[str, Any] = {"day": day, "at": now, "meets": t.meets,
                                  "agenda_ref": attended.get("agenda_ref"),
                                  "about": str(attended.get("about") or "")}
        record["mark"] = self.want_mark(state, t.meets, record)
        met = {k: v for k, v in (state.get(MET_KEY) or {}).items()
               if isinstance(v, Mapping) and isinstance(v.get("at"), (int, float))
               and now - float(v["at"]) < MET_KEPT_S}
        met[key] = record
        state[MET_KEY] = met

    # -- attention (458) -------------------------------------------------

    def settle_attention(self, now: float) -> int:
        """BRIEF 458 (5): `mind.attention.settle` over his replies (571: whose
        turn answers is `mind.cooling.reply`'s). Never raises."""
        try:
            from mind import attention

            return len(attention.settle(self.store, now=now))
        except Exception:  # noqa: BLE001 - a missed settle is the next run's
            log.warning("subconscious: the attention checks could not settle",
                        exc_info=True)
            return 0

    def _target(self, state: Mapping[str, Any], ref: str, events: Sequence[Event],
                names: Sequence[str]) -> tuple[str, bool, str]:
        """`(target, identified, want_ref)` for a thought's `touches` (or a
        `meets`): a want's id is that want's row (`ref`); a present person's
        name is their ROSTER KEY (`people.roster_key_for`, the scene's `who`);
        a label is itself. An unnamed person ("someone unfamiliar", a stranger,
        a roster miss) is unidentified. An empty `touches` falls back to the
        pass's own events: the one named actor, else the one label."""
        text = str(ref or "").strip()
        for want in state.get("wants") or ():
            if isinstance(want, Mapping) and str(want.get("id")) == text:
                return str(want.get("ref") or ""), True, str(want.get("ref") or "")
        if not text:
            whos = {e.who for e in events if e.who}
            labels = {label for e in events for label in e.labels}
            if len(whos) == 1:
                text = next(iter(whos))
            elif len(labels) == 1:
                return next(iter(labels)), True, ""
            else:
                return "", True, ""
        if text in names or any(e.who == text for e in events):
            if text.startswith("someone") or text == "a stranger":
                return text, False, ""
            try:
                from mind import people

                key, _why = people.roster_key_for(self.store, text)
            except Exception:  # noqa: BLE001 - a miss is unidentified, never a guess
                key = None
            return (key, True, "") if key else (text, False, "")
        return text, True, ""

    def attend(self, state: Mapping[str, Any], t: Thought, events: Sequence[Event], *,
               now: float, meet_cosine: float | None = None) -> dict[str, Any]:
        """BRIEF 458 (7)'s callers: a `notice` adds to attention, a `connect`
        offers its one item, and a strong thought or any connect writes ONE
        `noticed` opening so the gate is asked at once. An overheard-only pass
        and a stranger-only one were already filed as `nothing`
        (`filed_by_noise`); the flags are passed again so the mind refuses too.
        Quiet, no pass runs at all (459). Never raises."""
        from mind import attention

        out: dict[str, Any] = {}
        try:
            names, _unknowns = self.present(now)
            overheard = bool(events) and all(e.kind == EV_OVERHEARD for e in events)
            target, identified, _want = self._target(state, t.touches, events, names)
            cite = [e.row_id for e in events if e.table == "ledger"]
            if t.kind == KIND_NOTICE:
                got = attention.add(
                    self.store, target, float(t.strength), now=now,
                    gain=attention.affect_gain(self._readiness()), thought=t.thought,
                    cite=cite, identified=identified, overheard=overheard)
                out = {"target": target, "ok": got["ok"], "level": round(got["level"], 3),
                       "why": got["why"]}
                opens = got["ok"] and attention.opens_now(t.kind, t.strength)
            elif t.kind == KIND_CONNECT:
                met_target, _met_ok, want_ref = self._target(state, t.meets, events, names)
                first = max(events, key=lambda e: (e.salience, e.at)) if events else None
                event = (first.row_id if first is not None and first.table == "ledger"
                         else first.ref if first is not None else "")
                his = attention.is_turn_ref(t.meets)
                #: BRIEF 715 (ii): a want is met when the pass named its id
                #: among the wants it was shown, and the meaning floor does not
                #: call it absurd; else the connect touches no want and is
                #: named by its own thought.
                #: `want_ref` is set only for an id among the wants this pass
                #: was shown (`_target`; `validate` refused any other).
                wanted = bool(want_ref) and not his
                met = wanted and (meet_cosine is None or meet_cosine >= CONNECT_MEET_FLOOR)
                unmet = wanted and not met
                got = attention.connect(
                    self.store, thought=t.thought, strength=float(t.strength),
                    event_row=event,
                    met_row=t.meets if his else (event if unmet else (want_ref or t.meets)),
                    now=now, touches="" if unmet else want_ref,
                    target=self._him(names) if his else None,
                    about=target or met_target, identified=identified,
                    overheard=overheard, unmet=unmet,
                    #: BRIEF 697c (2): named by the want it meets -- BRIEF 715
                    #: (2): only when that name is a line to him.
                    name=lent_name(state, t.meets) if met else "")
                out = {"target": target, "ok": got["ok"], "touched": got["kind"],
                       "agenda_ref": got["agenda_ref"], "why": got["why"],
                       "about": target or met_target}
                if wanted:
                    out["meet_cosine"] = meet_cosine
                    out["met"] = met
                opens = bool(got["opening"])
            else:
                return {}
            if opens:
                out["opening"] = self._open(t, target if identified else "", now=now)
        except Exception as exc:  # noqa: BLE001 - attention never costs the thought
            log.warning("subconscious: attention failed", exc_info=True)
            out = {"ok": False, "why": f"{type(exc).__name__}"}
        return out

    def _him(self, names: Sequence[str]) -> str | None:
        """The one named person present, by roster key: whose words were met."""
        named = [n for n in names if not n.startswith("someone")]
        if len(named) != 1:
            return None
        try:
            from mind import people

            key, _why = people.roster_key_for(self.store, named[0])
        except Exception:  # noqa: BLE001
            return None
        return key

    def _readiness(self) -> float:
        try:
            from .route_effects import stance_readiness

            return float(stance_readiness(self.store))
        except Exception:  # noqa: BLE001 - no reading is a gain of 1
            return 0.0

    def _open(self, t: Thought, target: str, *, now: float) -> int | None:
        """ONE `social.opening` of kind `noticed` (brief 458 (3)): strength from
        the thought (0-10 onto the row's 0-1), `who` the roster key when the
        thought was about a person (the row carries no label: `OPENING_KEYS`)."""
        from mind.common import iso

        from ..social import rows
        from ..social.scene import opening_row

        who = target if target.startswith(("id:", "anon:")) else None
        row = opening_row(kind=rows.OPENING_NOTICED,
                          strength=float(t.strength) / 10.0, detector=SOURCE,
                          window_s=0.0, who=who, ts=iso(now))
        return as_int(self.store.append("ledger", {"source": rows.SOURCE, "json": row},
                                        writer=WRITER)) or None

    # -- health ----------------------------------------------------------

    def health(self) -> dict[str, Any]:
        state = self._state()
        today = state.get("today") or {}
        same_day = today.get("day") == local_date(self.now(), self._tz())
        return {
            "enabled": True,
            "last_pass_ts": self.health_state.last_pass_ts or state.get("last_pass_ts"),
            "last_error": self.health_state.last_error,
            "today": dict(today.get("counts") or {}) if same_day else {},
            "waiting": len(self.waiting),
            #: BRIEF 460 (5): replies that were not JSON, since boot.
            BAD_JSON: int(self.health_state.counters.get(BAD_JSON, 0)),
            #: BRIEF 467 (2): replies the cap cut, and passes his speech
            #: cancelled (their events carried), since boot.
            TRUNCATED: int(self.health_state.counters.get(TRUNCATED, 0)),
            PAUSED: int(self.health_state.counters.get(PAUSED, 0)),
            #: BRIEF 458 (8): the three strongest attention targets now.
            "attention": _attention_top(self.store, self.now()),
            #: BRIEF 466 (1): the salience each event kind needs now.
            "bar": self.bars(state),
            #: BRIEF 468 (4): the robot-day's changes held back before the
            #: call: a sight already seen this visit, and one under its bar.
            **self.screened(self.now()),
        }

    def bars(self, state: Mapping[str, Any]) -> dict[str, float]:
        base = salience_needed(self.rest_depth())
        habit = _habit(state)
        return {kind: round(_bar(base, habit, kind), 3) for kind in SALIENCE}


def _habit(state: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    raw = state.get(HABIT_KEY) if isinstance(state, Mapping) else None
    return {str(k): dict(v) for k, v in (raw or {}).items() if isinstance(v, Mapping)}


def _bar(base: float, habit: Mapping[str, Mapping[str, Any]], kind: str) -> float:
    row = habit.get(kind) or {}
    #: BRIEF 468 (2): his speech is never barred by habit.
    lift = 0.0 if row.get("absent") or kind in UNBARRED else as_float(row.get("lift"))
    return max(0.0, min(1.0, base + lift))


def named_present(room: Mapping[str, Any] | None, names: Sequence[str],
                  events: Sequence[Event]) -> list[str]:
    """BRIEF 466 (3): the NAMED people here: the roster's names (never a
    `someone (N)` stand-in), a named roster entry in view (an `id:` key), and
    a named actor on one of the pass's own events. PURE."""
    out: list[str] = []

    def add(name: Any) -> None:
        text = str(name or "").strip()
        if text and not text.startswith("someone") and text != "a stranger" \
                and text not in out:
            out.append(text)

    for name in names:
        add(name)
    for entry in (room or {}).get("roster") or ():
        if isinstance(entry, Mapping) and str(entry.get("key") or "").startswith("id:") \
                and entry.get("in_view") is not False:
            add(entry.get("identity") or str(entry["key"])[3:])
    for e in events:
        add(e.who)
    return out


def unnamed(who: Any) -> bool:
    """BRIEF 468 (3): a person event's `who` that is no name: empty, a
    `someone ...` stand-in, "a stranger", or a handle (`anon:`, `tr:`). PURE."""
    from mind.people import is_stranger_key

    text = str(who or "").strip()
    low = text.lower()
    return (not text or low.startswith("someone") or low in ("a stranger", "none")
            or is_stranger_key(text))


def phantom(e: Event, named: Sequence[str]) -> bool:
    """BRIEF 468 (3): an unnamed person's arrival, leaving, return or look while
    a named person is present -- his own face under a new id -- is never told
    to the model and starts nothing. With nobody named it is told as before."""
    return bool(named) and e.kind in PERSON_EVENTS and unnamed(e.who)


def never_seen(e: Event) -> bool:
    """BRIEF 468 (1): his speech, a new object, a track starting and a named
    arrival always start a pass."""
    return e.kind in NEVER_SEEN or (e.kind == EV_ENTER and not unnamed(e.who))


def visit_edge(e: Event) -> bool:
    """BRIEF 468 (1): the visit's end, an edge: a named person leaving, or a
    new named arrival."""
    return e.kind in (EV_ENTER, EV_LEAVE) and not unnamed(e.who)


def seen_before(e: Event, visit: Sequence[Mapping[str, Any]]) -> bool:
    """BRIEF 468 (1): `e`'s description overlaps one already put to a pass this
    visit (the duplicate guard's `overlaps`). Its own earlier entry (a pass his
    speech cancelled, or a failed one, put it back) is not a sighting. PURE."""
    if never_seen(e):
        return False
    ref = f"{e.table}:{e.row_id}"
    return any(str(v.get("ref")) != ref and overlaps(e.text, str(v.get("text") or ""))
               for v in visit if isinstance(v, Mapping))


#: BRIEF 468 (3): a roster line for an unnamed person, and a line naming one.
_PHANTOM_ROSTER = re.compile(r"^\s*-\s*(?:anon:|tr:|someone\b)[^\n]*\(person\)", re.I)
_PHANTOM_WORDS = re.compile(r"not yet introduced|unfamiliar|\bstrangers?\b"
                            r"|\b(?:anon|tr):[0-9a-z]+", re.I)
_HERE_LINE = re.compile(r"\b(?:is|are) here\.\s*$")


def without_phantoms(room: str, named: Sequence[str]) -> str:
    """BRIEF 468 (3): the room block with no unnamed person in it while a named
    one is present: an unnamed roster line is dropped, and the who-is-here
    sentence is the named people's alone. Nobody named: the block as it is."""
    if not named:
        return room
    out: list[str] = []
    for line in (room or "").splitlines():
        if _PHANTOM_ROSTER.search(line):
            continue
        if _PHANTOM_WORDS.search(line):
            if _HERE_LINE.search(line):
                who = list(named)
                said = who[0] if len(who) == 1 else ", ".join(who[:-1]) + " and " + who[-1]
                out.append(f"{said} {'is' if len(who) == 1 else 'are'} here.")
            continue
        out.append(line)
    return "\n".join(out)


def _attention_top(store: Any, now: float) -> list[dict[str, Any]]:
    try:
        from mind import attention

        return attention.top(store, now=now)
    except Exception:  # noqa: BLE001 - the surface must not take /health down
        return []


#: `/health.subconscious`'s keys, held equal by the tests.
HEALTH_KEYS = frozenset({"enabled", "last_pass_ts", "last_error", "today", "waiting",
                         BAD_JSON, TRUNCATED, PAUSED, "attention", "bar",
                         SEEN, BELOW_BAR})


def health(mind: Any) -> dict[str, Any]:
    """`/health.subconscious`: the running faculty's, or the off block."""
    faculty = getattr(mind, "subconscious", None) if mind is not None else None
    if faculty is None:
        return {"enabled": False, "last_pass_ts": None, "last_error": None,
                "today": {}, "waiting": 0, BAD_JSON: 0, TRUNCATED: 0, PAUSED: 0,
                "bar": {}, SEEN: 0, BELOW_BAR: 0,
                "attention": _attention_top(mind.store, time.time())
                if mind is not None and getattr(mind, "store", None) is not None else []}
    try:
        return faculty.health()
    except Exception as exc:  # noqa: BLE001 - the surface must not take /health down
        return {"enabled": True, "last_pass_ts": None,
                "last_error": f"health: {type(exc).__name__}", "today": {}, "waiting": 0,
                BAD_JSON: 0, TRUNCATED: 0, PAUSED: 0, "attention": [], "bar": {},
                SEEN: 0, BELOW_BAR: 0}


def stream_view(store: Any, *, limit: int = 40) -> list[dict[str, Any]]:
    """The console's stream: the newest entries, oldest first. Never raises."""
    try:
        stream = list((read_state(store, STATE) or {}).get("stream") or [])
    except Exception:  # noqa: BLE001
        return []
    out = []
    for entry in stream[-max(1, int(limit)):]:
        at = as_float(entry.get("at"))
        out.append({"at": at, "kind": entry.get("kind"), "strength": entry.get("strength"),
                    "touches": entry.get("touches"), "thought": entry.get("thought"),
                    "changed": entry.get("said") or entry.get("changed")})
    return out


def register_jobs(scheduler: Any, mind: Any) -> list[str]:
    """The faculty's one job, or nothing when the knob is off."""
    from ..scheduler.jobs import JobSpec

    if not getattr(mind.config, "subconscious", False):
        return []
    faculty = Subconscious(mind)
    mind.subconscious = faculty
    spec = JobSpec(name=JOB, every_s=WATCH_S, handler=JOB, misfire="skip",
                   wall_cap_s=30, quiet=True)
    scheduler.add_job(spec, faculty.run)
    log.info("subconscious: registered, reading rows every %ds", WATCH_S)
    return [JOB]


__all__ = [
    "ENABLED_ENV", "HEALTH_KEYS", "JOB", "KINDS", "LEDGER_EVENT", "LEDGER_SOURCE",
    "KEPT_KEY", "REPEAT_BAR", "REPEAT_EVENT", "REPEAT_HALF_LIFE_S", "REPEAT_HOLD_FLOOR",
    "READERS", "SOURCE", "STATE", "Event", "Said", "Subconscious", "Thought",
    "classify_ledger", "classify_turn", "exchange", "filed_by_noise", "health",
    "named_present", "never_seen", "phantom", "register_jobs", "scene_key", "seen_before",
    "stream_view", "unnamed", "validate", "want_id", "without_phantoms",
    "hold", "kept_entry", "reinforce", "repeat_of", "still_held",
]
