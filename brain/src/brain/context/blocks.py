"""The volatile tail: live blocks, the empty slots, and the 500-token budget.

`docs/rules/brain-core.md` section 8:

* live block order ``## Now`` -> ``## Room model (live)`` -> ``## Self
  (live)``, and the rule's reason for the clock's position is carried:
  "Authoritative wall clock first, so it anchors everything below it";
* ``## Now`` format: "weekday, date, 12-hour time, tz label, minute
  granularity" (`self_block.py:86-102`);
* dynamic prefix order: prelude (first turn) -> live -> recall, then the
  user message. Task 11 Part D moves the prelude out of this file: the task
  08 decision (REWRITE-PLAN 6.1) puts it in the *stable prefix* after the
  bootstrap files, because it is stable for the whole session and about 700
  tokens would eat the tail. See `brain/context/prelude.py`. What is left
  here is the volatile tail: ``Now``, ``Room model``, ``Self``, recall, the
  user text and the body's per-turn directive.

REWRITE-PLAN 6.1 sizes that whole tail: "volatile tail at or under 500
tokens, and the tail's contents (room, self, recall, clock, user text)
sized to that".

Two of the three live blocks are sized *before* `fit_tail` sees them, because
their own rules say so and because a block cut mid-word by the tail budget
reads as damage rather than as brevity:

* ``Room model`` is withheld whole when the room state is stale or the camera
  is not ok (rules section 8, "Room model freshness ... blind -> whole body
  withheld": "The 06-10 camera outage put a 21-min-old ghost roster in front
  of the model under a stale header"), and its roster is cut by entities, not
  by words;
* ``Self`` has thirteen conditional line kinds in a fixed order and the port
  note is explicit -- "plan 6.1 sizes the tail to 500 tokens, so this list is
  budgeted, not carried whole" (D13) -- so it is cut by whole lines from the
  end of that order.
"""

from __future__ import annotations

import dataclasses
import datetime as _dt
import logging
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import datetime
from types import MappingProxyType
from typing import Any
from zoneinfo import ZoneInfo

from mind.agenda import STATE as AGENDA_STATE_KEY
from mind.people import is_stranger_key
from mind.reach_out import STATE as REACH_OUT_STATE_KEY
from mind.seen_activity import is_null_mint as _is_refused_mint
from mind.vitals import ROOM_UNKNOWN_AFTER_S

from mind import goals as _goals
from mind import intentions as _intentions
from mind import position as _position
from mind import residents as _residents
from mind import subject as _subject

from ..room_sight import ROOM_FRESH_S, Sight, room_sight
from ..row_keys import (
    ROOM_CAMERA_OK,
    ROOM_DOING,
    ROOM_GIST,
    ROOM_OBJECT_ALIASES,
    ROOM_UNKNOWNS,
    SEV_EMITTED,
    SEV_ID,
    SEV_NOVELTY,
    SEV_SALIENCE,
    SEV_TEXT,
    SEV_TS,
)
from ..social.last_bid import STATE_KEY as LAST_BID_STATE_KEY
from . import sighting as _sighting
from .stamps import when_words

log = logging.getLogger(__name__)

DEFAULT_TZ = "America/Vancouver"
TAIL_BUDGET_TOKENS = 500
#: BRIEF 963 (personality.md 3.6): A TURN THAT ANSWERS NOBODY (a remark, its
#: retry, an afterthought: the `social` trigger) fits its tail to its OWN
#: budget. After 962b its floor (the note ahead of the frame, the urge with its
#: point, the choice) took about 350 of the 500, so the grounds and what he
#: knows of it rode only on a short item. Nobody waits on its first token and
#: his onset still aborts it (decision 216); the cost is about 140 ms on that
#: token. His turns keep `TAIL_BUDGET_TOKENS`. Read in one place
#: (`assembly.ContextAssembler.build`, `remark=True`).
REMARK_TAIL_BUDGET_TOKENS = 800

#: `docs/rules/brain-core.md` section 8, "Room model freshness":
#: ``ROOM_NOW_FRESH_S`` 360 s, port note "verbatim rule; re-derive 360". The
#: value is carried until perception exists to re-derive it against.
#:
#: TASK 230: the number now lives in `brain/room_sight.py` beside the ordering
#: that reads it, and reaches this module by the import above -- `blocks.ROOM_FRESH_S`
#: still resolves, which is what `assembly.py` and four test files use. One owner,
#: the old spelling kept working; the comment stays here because this is where a
#: reader of the room block looks for it.

#: Same section, "Soma freshness": the Body line only when `soma` was updated
#: within 1,500 s -- "never speak a stale `degraded` through a dead soma-tick,
#: the 06-23 scar".
SOMA_FRESH_S = 1500.0

#: Same section, "Realign note age": <= 10 days, notable first.
REALIGN_MAX_DAYS = 10

#: Per-block ceilings inside the 500-token tail. They are ceilings, not
#: reservations: a short block spends less and the rest is available to the
#: user's text. Task 08 measured 355 uncached tokens with `Now` and user text
#: alone and about 145 tokens of headroom; task 11 fills that headroom, so the
#: two blocks that can grow without bound (the roster, the thirteen Self
#: lines) are capped here and the tail budget is the backstop.
#:
#: 110 -> 150 when the Scene line landed inside this block (the gist fold,
#: task 40). `_cap_lines` pays overflow by dropping roster rows from the
#: BOTTOM, so at 110 a five-person roster lost three of its rows to the prose
#: -- silently, and a roster row is a name the model can aim at
#: (`ROOM_MAX_NAMES`'s note). The tail has the room: `TAIL_BUDGET_TOKENS` is
#: 500 and the ceilings here summed to 240 before this change.
#:
#: 150 is measured, not chosen: the Scene line costs 41 tokens at p50 and 49 at
#: its worst over 6,543 real gists (`perception.log`, 2026-09-18), the live
#: block with it is 107, and a five-person live-shaped roster carrying the
#: worst of those lines is 131. **The margin has a named edge**: five long
#: names each carrying a map pose phrase and an `unsure (...)` suffix cost 128
#: tokens with no Scene line at all, so such a roster would lose rows even at
#: 150. It cannot occur on gx10-1 today -- every `entities.x` is NULL (8,113
#: objects, 647 people, read 2026-09-18), so no roster row carries a pose
#: phrase -- and it is recorded as untested rather than guarded. The day `x`
#: and `y` start being written is the day this budget is re-measured.
ROOM_BUDGET_TOKENS = 150
SELF_BUDGET_TOKENS = 130

#: `docs/rules/perception.md` section 9, "Gist fold": the scene one-liner is
#: ``<= 140 chars``. The bound is carried here because the brain clamps what it
#: prints rather than trusting the row: what `state.room_now.gist.text` actually
#: holds is the describe call's prose, p50 333 chars and 99% of it over 140
#: (6,536 gists in `perception.log`, measured 2026-09-18), so the clamp fires on
#: essentially every turn. It cuts on a word boundary -- this module's own
#: reason, from the docstring above: "a block cut mid-word ... reads as damage
#: rather than as brevity". A raw 140-char slice lands mid-word 62% of the time.
GIST_MAX_CHARS = 140

#: How the Scene line OPENS, spelled once for its writer and its two readers.
#:
#: TASK 104 ITEM 4. `_gist_line` builds the line and two places lift it back
#: out of a rendered room block: the console's `ContextAssembler._scene` and
#: the `turn_request` row's grounding field (`blocks.scene_line`). Before this
#: the writer spelled `f"Scene (vlm, ..."` and the reader matched
#: `startswith("Scene (")` -- one reader, one writer, two string literals,
#: which is `pcm_sec`/`pcm_seconds` waiting to happen the day the marker
#: changes. It is `Scene (` and not `Scene (vlm, ` because rules 9 names the
#: instrument inside the parenthesis and a second instrument would change that
#: word without changing what the line IS.
SCENE_PREFIX = "Scene ("

#: Same section: the fold is "withheld when `last_good.ts` older than `180 s`"
#: -- the gist engine's own `SCENE_GIST_MAX_AGE_S`.
#:
#: **180 s here against this block's 360 s `ROOM_FRESH_S` blind window, and the
#: asymmetry is the point.** The room row stays fresh for twice as long as the
#: gist folded into it, so the Scene line can be absent while the block is
#: present and the roster is rendered. That is the rule working, not a missing
#: render, and it is the thing a later reader would otherwise chase.
#:
#: `fold()` already withholds at publish (`perception/gist.py:855-869`), but
#: the row it wrote can itself be up to `ROOM_FRESH_S` old by the time a turn
#: reads it: the fold's `age_s` is perception's age at publish, not the model's
#: age at render. So the age is re-derived here from the gist's own `ts`
#: against this turn's clock, and a `ts` that cannot be read withholds the
#: line -- the same fail-closed direction as the blind block.
GIST_MAX_AGE_S = 180.0

#: The roster is cut by entities before it is cut by words: five is what a
#: room the robot is standing in holds before the list stops being a room and
#: starts being a database.
ROOM_MAX_ENTITIES = 5

#: **BRIEF 380 (1): HAPPENING, THE ROOM BLOCK'S READER OF SEV** (decision 148:
#: about 875 describes of him a day reached a `sev_event` row and an
#: unrendered `room_now.doing`, and nothing read either). RRRobot's consumer
#: (`sev_iv.py:48-102`), ported: the EMITTED events of the last 180 s, the top
#: five by salience, each "strong" or "faint" and with its age.
#:
#: `SEV_EMIT_THRESHOLD` IS THE DETECTOR'S OWN `perception.sev.EMIT_THRESHOLD`,
#: MIRRORED because the brain never imports perception (the two `row_keys`
#: files' bargain) and held equal by
#: `test_380...::test_the_strong_band_is_twice_the_detectors_own_emit_threshold`.
#: `SEV_STRONG` is the strong band RRRobot drew at twice that floor -- "strong
#: ~ 2x the 0.3 sev_emit_threshold floor" -- and it is ALSO the novelty floor
#: the scene trigger is armed above (`inner_life.SCENE_NOVELTY_FLOOR`), so the
#: band and the floor are one number the detector already implies.
SEV_EMIT_THRESHOLD = 0.3
SEV_STRONG = 2.0 * SEV_EMIT_THRESHOLD
#: RRRobot's `sev_iv_event_max_age_s`, and this module's own `GIST_MAX_AGE_S`
#: (below) by coincidence of design: react to what JUST happened.
HAPPENING_MAX_AGE_S = 180.0
HAPPENING_TOP_N = 5
#: One event's line is clamped like the Scene line, on a word boundary.
HAPPENING_EVENT_CHARS = 100
#: The block's ceiling grows by the HAPPENING's own cost, up to this, so the
#: events never cost the roster a name (`_cap_lines` drops from the bottom).
#: Five clamped events at about 20 tokens each.
HAPPENING_BUDGET_TOKENS = 110
HAPPENING_HEADER = "Happening (scene events, last 3 min, strongest first):"
#: BRIEF 720 (b): the steady state is worded as seen, never as an activity.
DOING_PREFIX = "- seen steadily ("
#: The inner life's own block keeps 380's line (`render_room(for_reply=False)`).
DOING_PREFIX_INNER = "Doing ("

#: How recently an `entities` row must have been seen to be one of the people
#: the head names, and -- since task 34 -- one of the people the ROSTER
#: lists (`_roster_admits`). Perception rewrites the row of everyone in view on its 5 s
#: heartbeat (`perception/room.py:HEARTBEAT_S`), so three heartbeats is "the
#: row is being kept up". It matters because `entities` rows are never deleted
#: -- there is no delete in the store's four methods -- so the table holds
#: every `anon:<pid>` the robot has ever seen, and without this an old row
#: carrying a name could be matched to a stranger standing in the room today.
ROOM_PRESENT_S = 15.0

# bench/03/loadgen.py, "TOKEN APPROXIMATION": words = tokens * 0.75. The same
# ratio the task 03 runs sized their prompts by, so a tail budgeted here and a
# tail budgeted there mean the same thing.
WORDS_PER_TOKEN = 0.75

TokenCounter = Callable[[str], int]


def approx_tokens(text: str) -> int:
    """Tokens by word budget, the task 03 convention. No tokenizer, no
    dependency; the real count comes from the gateway's `usage`."""
    return int(round(len(text.split()) / WORDS_PER_TOKEN))


def render_now(now: float, tz: str = DEFAULT_TZ) -> str:
    """The ``## Now`` block: weekday, date, 12-hour time, tz label, minutes."""
    try:
        dt = datetime.fromtimestamp(now, ZoneInfo(tz))
    except Exception:  # noqa: BLE001 - a bad tz name must not cost the turn
        dt = datetime.fromtimestamp(now)
    try:
        stamp = dt.strftime("%A, %B %-d, %Y · %-I:%M %p %Z")
    except ValueError:  # a platform without the '-' flag
        stamp = dt.strftime("%A, %B %d, %Y · %I:%M %p %Z")
    return "## Now\n" + stamp.strip()


# -- timestamps -------------------------------------------------------------
def as_epoch(value: Any) -> float | None:
    """A store timestamp as epoch seconds, or None.

    Store rows carry "UTC ISO 8601 with milliseconds" (`docs/contracts/store.md`),
    perception's own JSON may carry a float, and a fixture may carry either.
    A value that parses as neither is None, which reads downstream as "no
    freshness information" and therefore as stale -- the safe direction, per
    the room rule's reason.
    """
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            dt = _dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            try:
                return float(text)
            except ValueError:
                return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_dt.UTC)
        return dt.timestamp()
    return None


def lasting(seconds: float | None) -> str:
    """A DURATION in `ago`'s buckets, without the "ago": "12 s", "4 min", "3 h".

    Task 230's transition clause says how long the robot was blind, which is a
    span and not an instant; `ago` would have rendered "after 4 min ago blind".
    The two share one bucket table on purpose, so a change to the coarseness
    cannot move only one of them.
    """
    if seconds is None:
        return "an unknown time"
    seconds = max(0.0, seconds)
    if seconds < 90:
        return f"{int(round(seconds))} s"
    if seconds < 5400:
        return f"{int(round(seconds / 60))} min"
    if seconds < 172_800:
        return f"{int(round(seconds / 3600))} h"
    return f"{int(round(seconds / 86_400))} days"


def ago(seconds: float | None) -> str:
    """"12 s ago", "4 min ago", "3 h ago". Coarse on purpose: a per-turn block
    that changes every second is a per-turn block that is never cached."""
    if seconds is None:
        return "at an unknown time"
    return f"{lasting(seconds)} ago"


def _text(value: Any) -> str:
    """One line of prose out of whatever the row holds. A dict is read for the
    keys a renderer would have written; a list becomes a comma list."""
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:g}"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, Mapping):
        for key in ("text", "line", "label", "summary", "name", "value"):
            if value.get(key):
                return _text(value[key])
        return ""
    if isinstance(value, Sequence):
        return ", ".join(x for x in (_text(v) for v in value) if x)
    return ""


def _cap_lines(lines: Sequence[str], header: str, budget: int | None,
               count_tokens: TokenCounter, *, tail: str = "") -> str:
    """`header` plus as many of `lines`, in order, as `budget` holds.

    Whole lines, from the end: the order the rules give is a priority order,
    so what falls off the bottom is what the rule ranked last.

    ``tail`` is a line that is **not** subject to that priority order and is
    never what falls off: it is measured with every candidate and printed last.
    The roster's "(N more not listed.)" is the only one, and it is exempt for
    the reason task 34 gave it: the prompt now tells the model that absence
    from the roster is not absence from the room *because the roster says it is
    truncated*, so a budget that silently ate that line would leave the model
    reading a four-line list as an inventory. Before this, the tail was simply
    the last element of ``lines`` and so was the first line the budget dropped
    -- which is exactly what `ROOM_MAX_NAMES` was cut from 6 to 4 to prevent
    (see its note). Dropping a roster row to keep the tail is the right trade
    in both directions: a row costs the model one name, the tail costs it the
    knowledge that names are missing at all.
    """
    body = [line for line in lines if line.strip()]
    tail = tail.strip()
    if not body:
        return (header + "\n" + tail) if tail else ""
    if budget is None:
        return header + "\n" + "\n".join([*body, *([tail] if tail else [])])
    kept: list[str] = []
    for line in body:
        candidate = "\n".join([header, *kept, line, *([tail] if tail else [])])
        if kept and count_tokens(candidate) > budget:
            break
        kept.append(line)
    if not kept:
        return (header + "\n" + tail) if tail else ""
    return "\n".join([header, *kept, *([tail] if tail else [])])


# -- `## Room model (live)` --------------------------------------------------
ROOM_HEADER = "## Room model (live)"


def room_sight_of(room: Mapping[str, Any] | None, now: float, *,
                  fresh_s: float = ROOM_FRESH_S) -> Sight:
    """What this row lets the block say, parsed with THIS module's `as_epoch`.

    Task 230. `render_room` and its caller both need the verdict -- the block to
    choose its clause, `assembly.LiveBlockSource` to notice the blind-to-seeing
    transition -- and two readings of one row could disagree about the instant,
    since `now` moves between them. One function, called once per block, handed
    to both.

    `brain/room_sight.py` owns the ORDERING; this owns only the parse, which is
    `as_epoch` and not `gates._epoch`, so the block keeps reading exactly the
    stamps it read before 230.
    """
    if not isinstance(room, Mapping):
        return room_sight(has_row=False, age_s=None, camera_ok=False, fresh_s=fresh_s)
    seen = as_epoch(room.get("ts"))
    age = None if seen is None else max(0.0, now - seen)
    return room_sight(has_row=True, age_s=age,
                      camera_ok=bool(room.get(ROOM_CAMERA_OK, False)),
                      fresh_s=fresh_s)


def render_room(room: Mapping[str, Any] | None, entities: Sequence[Mapping[str, Any]] = (),
                *, now: float, fresh_s: float = ROOM_FRESH_S,
                budget: int | None = ROOM_BUDGET_TOKENS,
                count_tokens: TokenCounter = approx_tokens,
                max_entities: int = ROOM_MAX_ENTITIES,
                present_s: float = ROOM_PRESENT_S,
                provisional: Mapping[str, str] = MappingProxyType({}),
                seeing_after_blind_s: float | None = None,
                events: Sequence[Mapping[str, Any]] = (),
                closed: Mapping[str, Any] | None = None,
                shown: list[int] | None = None,
                for_reply: bool = True) -> str:
    """The room the robot believes it is in, or the blind block.

    BRIEF 720: the camera's lines (Scene, the steady state, the scene events)
    ride only as `sighting` allows -- no passing moment about his body or
    posture, no event the detector did not stand behind, nothing his
    correction closed (``closed``, `social.sight_close.reads`) -- and under
    `sighting.SIGHT_HEADER`, worded as seen. ``shown``, when given, receives
    the ledger ids of the scene events that rode, for the turn_request row.
    ``for_reply`` False is the inner life's own pass: its block keeps every
    line as 380 rendered it (a passing moment stays the inner life's).

    ``events`` (BRIEF 380) are `sev_event` ledger rows, newest first as
    `assembly.scan_scene_events` reads them; the HAPPENING lines are rendered
    from them by `happening`, and never on a blind block.

    `docs/rules/brain-core.md` section 8, "Room model freshness":
    ``ROOM_NOW_FRESH_S`` 360 s, "blind -> whole body withheld". The reason is
    dated 2026-06-10 and is the whole of why the roster is not simply headed
    with a staleness note: "The 06-10 camera outage put a 21-min-old ghost
    roster in front of the model under a stale header."

    ``provisional`` is task 32 Part B.2's: entity key -> a name someone has
    said but has not yet confirmed. Such a name is deliberately NOT in
    `entities.label` -- perception's gallery treats every label as an enrolment,
    so a provisional label would be a label (`brain/tools/enrolment.py`, "where
    provisional lives"). It renders as ``probably Ryan`` and nowhere else, so
    the model can use the name while knowing it is a guess.

    ``room`` is the `state.room_now` row's `json` -- the shape task 11 Part B
    froze in `docs/contracts/store.md` (`ts`, `camera_ok`, `people`,
    `unknowns`, and the optional `last_present_ts`, `gaze`, `names`, plus the
    `gist` fold perception adds at publish -- see `_gist_line`) -- and
    ``entities`` are `entities` rows, which the contract names as the roster's
    home ("the roster the `Room model` block renders comes from `entities`").

    Blind means one of THREE things, and task 230 made the block say which,
    testing them in this order (`brain/room_sight.py` owns the ordering):

    * **no row at all**, or a payload that is not an object -- nothing has ever
      been written here.
    * **nothing is watching** -- a `ts` older than ``fresh_s``, or no usable
      `ts`. The reader stopped, or has not published yet. This says NOTHING
      about the camera, and before 230 it was reported as though it did.
    * **the camera is not ok** -- a FRESH row whose ``camera_ok`` is false,
      which is a live reader's statement about now.

    In every one of the three the body is withheld and the block says so,
    which is information the roster is not.

    Note the difference from the presence *gate*, which fails open on exactly
    these conditions (contract, "Staleness and the fail-open rule"): the gate
    admits the turn, and this block tells the model it cannot see. Failing
    open and speaking honestly are the same policy from two sides.
    """
    if not isinstance(room, Mapping):
        return ROOM_HEADER + "\nBlind: no room model has been written yet."
    seen = as_epoch(room.get("ts"))
    age = None if seen is None else max(0.0, now - seen)
    #: BRIEF 745 (planning's addition 1): A REPLY READS THE ROOM UNKNOWN PAST
    #: ROOM-SENSE'S BOUND (60 s), not the 360 s window. At 12-03 00:44:39Z the
    #: robot said "Yeah, I see you" 52 blind minutes in; from 60 s to 360 s a
    #: frozen row's roster, objects and scene rode a reply as the room now.
    if for_reply:
        fresh_s = min(float(fresh_s), ROOM_UNKNOWN_AFTER_S)
    #: TASK 230, AND THE ORDER IS THE FIX. `room_sight` tests the AGE before the
    #: FLAG, because a row left behind by a reader that stopped carries whatever
    #: `camera_ok` that reader last wrote, and the flag is then exactly as stale
    #: as the row. Reversed -- which is what this function did until 230 -- the
    #: robot told Ryan his camera was not ok at 03:18:55.645Z while the Pi served
    #: frames at 30 ms age: perception had been stopped for 2 h 22 m and `room_now`
    #: had frozen on a tick reading `camera_frozen_s` 183.9.
    sight = room_sight_of(room, now, fresh_s=fresh_s)
    if sight.unwatched:
        #: BRIEF 745: in words, that it cannot see, and since about when
        #: (733b's bands); nothing of the row -- people, objects, activity.
        since = when_words(seen, now) if seen is not None else ""
        since = f", and has not been since {since}" if since else ""
        return (ROOM_HEADER + "\nBlind: I cannot see the room right now -- "
                f"nothing is watching the room right now{since}. The room model "
                f"is stale ({ago(age)}, the freshness window is {int(fresh_s)} s), "
                "so it says nothing about the camera. The roster is withheld. So "
                "are the objects and what was happening.")
    if sight.blind:
        return (ROOM_HEADER + "\nBlind: the camera is not ok. The roster is "
                f"withheld (last observation {ago(age)}).")

    #: BRIEF 702b (d): THE ROOM LINE SHOWS THE CONFIRMED NAME. An object row
    #: written under a name since joined to another (or a fixed alias of
    #: today's) renders under the name the table resolves it to.
    entities = confirmed_names(entities, room.get(ROOM_OBJECT_ALIASES))
    ordered_all = sorted(entities, key=_entity_sort_key(now))
    head = f"Seen {ago(age)}. " + _room_sentence(
        room, ordered_all, now=now, provisional=provisional)
    lines = [head]
    #: TASK 230 step 2. The model has the blind sentence in its history and will
    #: go on repeating it -- at 03:18:55Z the robot told Ryan the camera was dark
    #: and then said it again across 25 later turns, long after the roster was
    #: rendering. The block corrects its own earlier sentence ONCE, so Ryan does
    #: not have to. The caller owns the one-shot (`assembly.LiveBlockSource`);
    #: this renders what it is handed and never decides when.
    if seeing_after_blind_s is not None:
        lines.append(f"(Seeing again, after {lasting(seeing_after_blind_s)} blind; "
                     "anything said earlier about not being able to see is out "
                     "of date.)")
    if not for_reply:
        scene = _gist_line(room, now=now)
        if scene:
            lines.append(scene)
        sev_lines = [x for x in (_doing_line(room, now=now, for_reply=False),) if x]
        sev_lines += happening_lines(happening(events, now=now), now=now)
        lines += sev_lines
        if budget is not None and sev_lines:
            budget += min(HAPPENING_BUDGET_TOKENS, count_tokens("\n".join(sev_lines)))
        return _finish_room(lines, ordered_all, now=now, present_s=present_s,
                            max_entities=max_entities, provisional=provisional,
                            budget=budget, count_tokens=count_tokens)
    closed_ids = {int(i) for i in ((closed or {}).get("ids") or ()) if isinstance(i, int)}
    closed_stems = tuple((closed or {}).get("stems") or ())
    scene = _gist_line(room, now=now)
    if scene and not _sight_rides(_text(room.get(ROOM_GIST) or {}), closed_stems):
        scene = ""
    #: BRIEF 380 (1): what the detector says he is doing, and what just
    #: happened. After the Scene line and ABOVE the roster, with the block's
    #: ceiling grown by exactly what these lines cost (up to
    #: `HAPPENING_BUDGET_TOKENS`), so a striking event is never the first line
    #: the budget drops and never costs the roster a name.
    #: BRIEF 720: only what `sighting` lets ride, worded as seen, under the
    #: camera's caution.
    sev_lines = [x for x in (_doing_line(room, now=now, closed_stems=closed_stems),) if x]
    riding = riding_events(events, now=now, closed_ids=closed_ids, closed_stems=closed_stems)
    sev_lines += [f"{_sighting.SEEN_PREFIX}{ago(e['age_s'])}: "
                  f"{_clamp(str(e['text']), HAPPENING_EVENT_CHARS)}" for e in riding]
    if shown is not None:
        shown.extend(e["ledger_id"] for e in riding if isinstance(e.get("ledger_id"), int))
    if scene or sev_lines:
        lines.append(_sighting.SIGHT_HEADER)
        #: the caution is paid for by the block's ceiling, as the HAPPENING
        #: lines are, so it never costs the roster a name
        if budget is not None:
            budget += count_tokens(_sighting.SIGHT_HEADER)
    if scene:
        lines.append(scene)
    lines += sev_lines
    if budget is not None and sev_lines:
        budget += min(HAPPENING_BUDGET_TOKENS, count_tokens("\n".join(sev_lines)))
    return _finish_room(lines, ordered_all, now=now, present_s=present_s,
                        max_entities=max_entities, provisional=provisional,
                        budget=budget, count_tokens=count_tokens)


def _finish_room(lines: list[str],
                 ordered_all: Sequence[Mapping[str, Any]], *, now: float,
                 present_s: float, max_entities: int, provisional: Mapping[str, str],
                 budget: int | None, count_tokens: TokenCounter) -> str:
    """The roster under the head and the camera's lines, capped."""
    collapsed = _collapse_objects(
        [e for e in ordered_all if _roster_admits(e, now=now, present_s=present_s)])
    ordered = collapsed[:max_entities]
    lines += [_entity_line(e, now=now, provisional=provisional, sightings=n)
              for e, n in ordered]
    dropped = max(0, len(collapsed) - len(ordered))
    tail = f"({dropped} more not listed.)" if dropped else ""
    return _cap_lines(lines, ROOM_HEADER, budget, count_tokens, tail=tail)


#: The sentence terminators `_clamp` cuts on when a whole first sentence fits.
#:
#: Measured over **6,550 live gists** read out of `perception.log` on
#: 2026-09-18: **6,486 (99.0%) exceed `GIST_MAX_CHARS`**, so something is always
#: cut and this constant only decides whether the cut lands on a full stop or
#: mid-phrase. Of those, the first sentence fits inside the bound **70.6%** of
#: the time (fitting first-sentence chars p50 **111**, min 13, max 140) -- so
#: the model gets a complete thought on about seven turns in ten and a
#: word-boundary ellipsis on the other three.
#:
#: **The known cost, measured rather than assumed**: a short first sentence
#: spends less of the budget than was available. It is rare -- **47 of the
#: 4,579 fitting cases, 1.0%, are under 60 chars** (the shortest is 13) --
#: which is about seven turns in a thousand, and taking as many whole sentences
#: as fit would recover it. Not done: it is a different rule, and one sentence
#: is the rule `docs/rules/perception.md` section 9 states.
_SENTENCE_END = (". ", "? ", "! ")


def _clamp(text: str, max_chars: int) -> str:
    """`text` inside `max_chars`: a whole first sentence if it fits, else a word.

    The module docstring's rule, applied one level down: "a block cut mid-word
    by the tail budget reads as damage rather than as brevity". A raw slice of
    the live gist lands mid-word 62% of the time (6,536 texts, 2026-09-18).

    Two cuts, in order. A complete first sentence is preferred when it fits --
    it ends on a full stop and needs no ellipsis, so the model is given a whole
    thought rather than a trailing one. Otherwise the word-boundary clamp, which
    is the fallback and not the exception: it still runs on about one turn in
    four. Both stay inside `max_chars` and both are a strict prefix of `text`.
    """
    if len(text) <= max_chars:
        return text
    first = -1
    for mark in _SENTENCE_END:
        at = text.find(mark)
        if at != -1 and (first == -1 or at < first):
            first = at
    if first != -1 and first + 1 <= max_chars:
        return text[: first + 1]
    head = text[:max_chars - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:.\u2014-") + "\u2026"


def _gist_line(room: Mapping[str, Any], *, now: float,
               max_age_s: float = GIST_MAX_AGE_S,
               max_chars: int = GIST_MAX_CHARS) -> str:
    """`docs/rules/perception.md` section 9's Scene line, or ``""``.

    `state.room_now.gist` is what `perception/room.py:_gist_fold` puts on the
    row -- ``{text, ts, age_s, tier, etag}``, and since task 132 also
    ``activity`` (a closed enum, confirmed over two gists) and
    ``interruptible`` (0-1 or None), and since task 133 Part B
    ``people_in_frame`` (a whole number, or None for no reading), none of which
    this line renders: the three are siblings of ``text`` precisely so the
    SENTENCE is all that reaches the
    model here -- from the describe call that has
    run every 60 s since task 31 Part D. Until now nothing in the brain read it:
    `render_room` is the only function that turns `state.room_now` into text for
    the model, and the key appeared in exactly one other place in the whole
    brain (`console/perception_views.py:571`, a JSON field the console fetches
    and does not draw). A builder with no caller, at 1,407 successful calls a
    day.

    Withheld, with no line and no note, when there is no fold, when the text is
    empty, when the `ts` cannot be read, or when the gist is older than
    ``max_age_s`` -- see `GIST_MAX_AGE_S` for why that 180 s is not the block's
    360 s, and why an absent Scene line under a present block is the rule
    working rather than a fault.

    ``vlm`` is rules 9's own marker for what the gist engine contributes
    (`notable_objects` join the Objects line as ``<name> (vlm)``), so the model
    is told which instrument spoke without being told a tier letter.
    """
    gist = room.get(ROOM_GIST)
    if not isinstance(gist, Mapping):
        return ""
    text = _text(gist)
    seen = as_epoch(gist.get("ts"))
    if not text or seen is None:
        return ""
    age = max(0.0, now - seen)
    if age > max_age_s:
        return ""
    return f"{SCENE_PREFIX}vlm, {ago(age)}): {_clamp(text, max_chars)}"


def _payload(row: Any) -> Mapping[str, Any] | None:
    """A `sev_event` payload out of a ledger row (`{id, ts, json}`) or itself."""
    if not isinstance(row, Mapping):
        return None
    body = row.get("json") if "json" in row else row
    return body if isinstance(body, Mapping) else None


def happening(rows: Sequence[Mapping[str, Any]], *, now: float,
              max_age_s: float = HAPPENING_MAX_AGE_S,
              top_n: int = HAPPENING_TOP_N) -> list[dict[str, Any]]:
    """BRIEF 380 (1): the emitted scene events of the last `max_age_s`, top
    `top_n` by salience (the newer first on a tie). PURE.

    Read through `SEV_EVENT_READS`' own keys: `emitted` (only what the
    detector stood behind -- RRRobot's `emitted_only`), `ts` (the payload's
    own stamp, aged against THIS turn's clock, `_gist_line`'s rule), `text`,
    `salience`, `novelty`, `id`. A row with no readable stamp is withheld,
    the fail-closed direction the gist takes.
    """
    out: list[dict[str, Any]] = []
    for row in rows or ():
        body = _payload(row)
        if body is None or body.get(SEV_EMITTED) is not True:
            continue
        text = _text(body.get(SEV_TEXT))
        seen = as_epoch(body.get(SEV_TS))
        if not text or seen is None:
            continue
        age = float(now) - seen
        if age < -5.0 or age > max_age_s:
            continue
        sal = body.get(SEV_SALIENCE)
        sal = float(sal) if isinstance(sal, (int, float)) and not isinstance(sal, bool) else 0.0
        nov = body.get(SEV_NOVELTY)
        nov = float(nov) if isinstance(nov, (int, float)) and not isinstance(nov, bool) else None
        ledger_id = row.get("id") if isinstance(row, Mapping) and "json" in row else None
        out.append({"text": text, "salience": sal, "novelty": nov,
                    "age_s": max(0.0, age), "ts": seen,
                    "strong": sal >= SEV_STRONG, "id": str(body.get(SEV_ID) or ""),
                    "ledger_id": ledger_id if isinstance(ledger_id, int) else None})
    out.sort(key=lambda e: (e["salience"], e["ts"]), reverse=True)
    return out[:max(0, int(top_n))]


def _sight_rides(text: str, closed_stems: Sequence[str] = ()) -> bool:
    """BRIEF 720 (a), (c): a camera line rides unless it is a passing moment
    about his body or posture, or shares a word his correction closed."""
    return bool(text) and not _sighting.passing(text) and not (
        closed_stems and _sighting.overlaps(text, closed_stems))


def riding_events(rows: Sequence[Mapping[str, Any]], *, now: float,
                  closed_ids: Iterable[int] = (), closed_stems: Sequence[str] = (),
                  max_age_s: float = HAPPENING_MAX_AGE_S,
                  top_n: int = HAPPENING_TOP_N) -> list[dict[str, Any]]:
    """BRIEF 720: the scene events that ride a reply. `happening`'s rows (the
    emitted events of the last `max_age_s`), then (b) only those the detector
    stood behind (`sighting.stood_behind`: confirmed, or the describe model's
    own score at `SIGHT_VL_BAR`), (a) no passing moment about his body or
    posture, (c) nothing his correction closed -- all BEFORE the top-`top_n`
    cut, ranked by the model's own score and then recency, never by salience
    (a quarter novelty: the misread toothbrush was promoted by being new).
    PURE."""
    shut = {int(i) for i in closed_ids}
    out: list[tuple[tuple[float, float], dict[str, Any]]] = []
    for row in rows or ():
        body = _payload(row)
        if body is None or not _sighting.stood_behind(body):
            continue
        lid = row.get("id") if isinstance(row, Mapping) and "json" in row else None
        if isinstance(lid, int) and lid in shut:
            continue
        if not _sight_rides(_text(body.get(SEV_TEXT)), closed_stems):
            continue
        for entry in happening([row], now=now, max_age_s=max_age_s, top_n=1):
            out.append((_sighting.rank(body), entry))
    out.sort(key=lambda pair: (pair[0], pair[1]["ts"]), reverse=True)
    aged = [entry for _, entry in out]
    return aged[:max(0, int(top_n))]


def happening_lines(events: Sequence[Mapping[str, Any]], *, now: float) -> list[str]:
    """The HAPPENING header and one line per event, or `[]` when none."""
    del now
    if not events:
        return []
    return [HAPPENING_HEADER] + [
        f"- {_clamp(str(e['text']), HAPPENING_EVENT_CHARS)} "
        f"({'strong' if e.get('strong') else 'faint'}, {ago(e.get('age_s'))})"
        for e in events]


def _doing_line(room: Mapping[str, Any], *, now: float,
                max_age_s: float = GIST_MAX_AGE_S,
                closed_stems: Sequence[str] = (), for_reply: bool = True) -> str:
    """BRIEF 380 (1): `state.room_now.doing` -- SEV's sustained state -- or "".

    `perception/room.py:_sev_fold` withholds it past the detector's liveness
    bound at PUBLISH; the row itself can be older by the time a turn reads it,
    so the age is re-derived from the fold's own `ts`, as the Scene line's is.
    """
    doing = room.get(ROOM_DOING)
    if not isinstance(doing, Mapping):
        return ""
    text = _text(doing.get("text"))
    seen = as_epoch(doing.get("ts"))
    if not text or seen is None:
        return ""
    age = max(0.0, now - seen)
    if age > max_age_s:
        return ""
    if not for_reply:
        return f"{DOING_PREFIX_INNER}sev, {ago(age)}): {_clamp(text, HAPPENING_EVENT_CHARS)}"
    #: BRIEF 720: a steady state rides only once the detector confirmed it
    #: (seen again over its recurrence window) and only when it is no passing
    #: moment about his body or posture -- worded as seen, not as "doing".
    if doing.get("confirmed") is not True or not _sight_rides(text, closed_stems):
        return ""
    return f"{DOING_PREFIX}{ago(age)}): {_clamp(text, HAPPENING_EVENT_CHARS)}"


def scene_line(block: str) -> str:
    """The Scene line out of a RENDERED room block, or ``""``.

    TASK 104 ITEM 4, and the reason it is a lift rather than a re-derivation:
    the question the grounding field answers is what the model was shown, and
    the only artefact that knows that is the block that went into the request.
    A second call to `_gist_line` would answer what the row would render NOW,
    which on a turn where the tail budget trimmed the block is the opposite
    answer (`fit_tail` rejoins a trimmed block with spaces, so a trimmed Scene
    line is not a line any more and this correctly reports it absent).

    Four states all read ``""`` and they are not the same thing -- no gist
    fold, an empty gist, an unreadable `ts`, a gist past `GIST_MAX_AGE_S` --
    plus the blind block and the trim. `ContextAssembler._scene` is the one
    that separates them, for the console; this returns only the line, because
    the ledger row carries presence and length and never the scene.
    """
    for line in block.splitlines():
        if line.startswith(SCENE_PREFIX):
            return line
    return ""


def _count(value: Any) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


# -- who is in the room, in words rather than in counts (task 32 Part C.2) ---
#
# THE LINE THIS REPLACES IS THE ONE THAT MADE THE ROBOT ASK RYAN HIS NAME ON
# EVERY TURN. It read `Seen 2 s ago. 1 person (0 known, 1 unidentified).` and
# it was in front of the model on every single voice turn of 2026-09-12 02:37.
# Nothing anywhere instructed the robot to ask for a name -- `prompts/` has no
# such line, and a grep for one is part of Part C's record. **The standing
# count did the work of an instruction**: told "there is one unidentified
# person here" once a turn, a model does the obvious thing, and it does it
# again on the next turn because the sentence has not changed. He answered; the
# sentence did not change; it asked again.
#
# So the head names people instead of counting them, and an unknown is "one
# person not yet introduced" -- a description of a state, which goes stale on
# its own the moment somebody is introduced, rather than a standing tally that
# reads as a task. The asking belongs to the dwell wake alone (task 31 Part E's
# second gate).

#: `ROOM_PRESENT_S` moved to the head of the module (task 34): `render_room`
#: now takes it as a default argument and a name cannot be defaulted to itself
#: from below. Its note travelled with it.

#: At most this many people are named in one sentence; the rest become "and N
#: others". Four for `ROOM_MAX_ENTITIES`'s own reason -- past a handful a list
#: of people stops being a room and starts being a database -- and because the
#: head is charged to the same `ROOM_BUDGET_TOKENS` (110 then, 150 now) as the
#: roster under it:
#: at six, a twenty-person room spent enough of the budget on names that the
#: "(N more not listed.)" line no longer fitted (measured, not guessed).
#:
#: Task 34 made that line un-droppable (`_cap_lines`'s ``tail``), so the
#: failure this constant was cut to 4 to avoid can no longer happen. It stays
#: at 4 anyway: the head is still charged to the same budget as the roster
#: under it, so a six-name head now costs *roster rows* instead -- and a roster
#: row is a name the model can aim at, which is what this whole task is about.
ROOM_MAX_NAMES = 4

_NUMBER_WORDS = ("no", "one", "two", "three", "four", "five",
                 "six", "seven", "eight", "nine")


def _number(n: int) -> str:
    """Small numbers as words, so the line reads as prose and not as a tally."""
    return _NUMBER_WORDS[n] if 0 <= n < len(_NUMBER_WORDS) else str(n)


def _and_list(items: Sequence[str]) -> str:
    if len(items) <= 1:
        return items[0] if items else ""
    return ", ".join(items[:-1]) + " and " + items[-1]


def _room_sentence(room: Mapping[str, Any], ordered: Sequence[Mapping[str, Any]],
                   *, now: float, provisional: Mapping[str, str]) -> str:
    """Who the robot believes is in the room, named where it can name them.

    The counts (`people`, `unknowns`) are perception's and are authoritative on
    HOW MANY are in view -- they come from the tracker, which sees people the
    brain's rows lag behind. The `entities` rows are what can put a NAME on
    those slots, and they are ahead of the counts at exactly one moment that
    matters: `enrol_face` writes `entities.label` the instant the person
    confirms, and perception's own `room_now` does not learn the name until its
    gallery reload, up to 60 s later (task 32 Part B). For that minute the room
    is "one unidentified person" and the roster row says "Ryan". Reconciling
    the two here is what stops the old sentence coming back for a minute after
    the very moment it was supposed to stop.
    """
    known = [n for n in (_text(v) for v in (room.get("names") or ())) if n]
    people = _count(room.get("people"))
    unknown = _count(room.get(ROOM_UNKNOWNS))
    occupancy = people + unknown
    if occupancy <= 0:
        return "The room is empty."

    named = known[:people] if people else []
    used = {n.casefold() for n in named}
    open_known = max(0, people - len(named))
    open_unknown = unknown
    guessed: list[str] = []
    for row in ordered:
        if open_known + open_unknown <= 0:
            break
        if (row.get("kind") or "person") != "person":
            continue
        # Task 34 Part C: a retired row is the same person as the row that
        # replaced it (migration 0012). Counting it would spend an unknown
        # slot on somebody already named two lines up.
        if str(row.get("merged_into") or "").strip():
            continue
        # BRIEF 826: and a row retired with no survivor (an unnamed stranger
        # expired by the nightly, a phantom bank) is nobody in the room.
        if str(row.get("retired_reason") or "").strip():
            continue
        # **A row with no `last_seen` at all is admitted**, exactly as
        # `_roster_admits` admits one and for the reason written out there:
        # the gate is here to drop rows KNOWN to be old, and a null stamp is
        # not old, it is unstamped. Task 34 Part C made that case the normal
        # one rather than a corner: the confirmed enrolment now writes the
        # name onto `id:<name>`, a row perception has not stamped yet, so
        # requiring a stamp here would say "one person not yet introduced" in
        # the same breath as a roster line reading "Ryan" -- the block
        # contradicting itself at the one moment it must not.
        seen = as_epoch(row.get("last_seen"))
        if seen is not None and (now - seen) > ROOM_PRESENT_S:
            continue
        label = _text(row.get("label"))
        if label:
            if label.casefold() in used:
                continue
            named.append(label)
            used.add(label.casefold())
            # Charged to an unknown slot first: a labelled row that perception
            # has not put in `names` yet IS the enrolment seam above.
            if open_unknown:
                open_unknown -= 1
            else:
                open_known -= 1
        elif open_unknown:
            guess = _text(provisional.get(str(row.get("key") or "")))
            if guess:
                guessed.append(PROVISIONAL_PREFIX + guess)
                open_unknown -= 1

    items = named[:ROOM_MAX_NAMES]
    open_known += len(named) - len(items)
    items += guessed
    if open_unknown:
        items.append(f"{_number(open_unknown)} "
                     f"{'person' if open_unknown == 1 else 'people'} "
                     "not yet introduced")
    if open_known:
        items.append(f"{_number(open_known)} other{'' if open_known == 1 else 's'}")
    if not items:  # pragma: no cover - occupancy > 0 always fills one slot
        items = [f"{_number(occupancy)} {'person' if occupancy == 1 else 'people'}"]
    subject = _and_list(items)
    return subject[0].upper() + subject[1:] + (" is here." if occupancy == 1
                                               else " are here.")


#: Task 34: **a person is on the roster only while their row is being kept up**
#: -- objects are never age-gated, because an object look is defined as
#: reaching "an object you've recently seen, even when it's now off-camera".
#:
#: This gate is new and it is not tidying. `_entity_sort_key` ranks every
#: person above every object with no freshness test, so until today the only
#: thing keeping a stale person row off the roster was that fresher object rows
#: crowded it out of a narrow `last_seen desc` window. That is luck, not a
#: rule, and widening the object scan spent it: on gx10-1 at 01:00Z the roster
#: came back as `Ryan (0 s)`, `Ryan (39 s)`, `anon:5e25b8 (16 min)`,
#: `tr:218035 (24 min)`, `tr:71a5f2 (24 min)` and not one object -- five person
#: lines under a header reading "Seen 0 s ago", four of them people who had
#: left. The 06-10 scar behind the blind rule is precisely this ("a 21-min-old
#: ghost roster in front of the model under a stale header"); the blind rule
#: catches it only when the whole room model is stale, and here the room model
#: was 0 s old and the *rows* were the ghosts.
#:
#: `ROOM_PRESENT_S` is the right window and is already the head's: perception
#: rewrites the row of everyone in view on its 5 s heartbeat, so three
#: heartbeats is "the row is being kept up". Using it here makes the roster
#: agree with the sentence above it -- the head has named only people inside
#: this window since task 32 Part C.2, and a roster line for somebody the head
#: refuses to name is the block contradicting itself. It also makes the person
#: lines exactly the person-look vocabulary: `[LOOK:<name>]` needs "a currently
#: detected identity", because the driver can only track someone on camera now.
#:
#: **A row with no `last_seen` at all is admitted**, and the distinction is the
#: enrolment seam rather than a nicety. The gate is here to drop rows *known*
#: to be old; a null `last_seen` is not old, it is unstamped, and the one thing
#: that writes a person row without stamping it is `brain/tools/enrolment.py`
#: putting a label on a face the instant somebody confirms it -- the very
#: moment the roster must say the name. Perception's `room_now` does not learn
#: that name for up to 60 s (task 32 Part B), so dropping the row here would
#: blank the person out of the roster for exactly the minute the enrolment
#: existed to fill. The 06-10 ghosts were rows carrying *stale timestamps*, and
#: those are what the comparison below removes.
#: Task 34 Part C: **a retired row is never on the roster.** Migration 0012
#: folds the `anon:<pid>` row of a named person into their `id:<name>` row and
#: leaves a `merged_into` pointer behind, because nothing in this system can
#: delete an `entities` row and perception goes on writing that key every time
#: the person is in frame before their face locks -- which is a FRESH
#: `last_seen`, so the age gate above does not catch it. Without this line the
#: roster of 01:00Z comes back for the same reason it did then: `Ryan (0 s)`
#: and `Ryan (39 s)`, one person, two rows, in front of the model.
#: Task 36 Part C.2: **the age gate is asked of an object too.** It was asked
#: of people alone because an object line was one per CLASS, and a class the
#: robot had ever seen was worth naming as look vocabulary however old the
#: newest row was. One line per INSTANCE makes that a different sentence: the
#: roster would list five particular shelves, some of them where the head was
#: pointing eleven hours ago, and `- shelf (object)` would no longer mean "the
#: shelf is here". The window is the same `ROOM_PRESENT_S` and for the same
#: reason -- `perception/objects.py` rewrites an object's row on the same 5 s
#: heartbeat `perception/room.py` uses for a person, so three heartbeats is
#: "the row is being kept up" for both kinds. A row with no `last_seen` is
#: admitted, as before and for the same reason.
def _roster_admits(e: Mapping[str, Any], *, now: float, present_s: float) -> bool:
    if str(e.get("merged_into") or "").strip():
        return False
    #: BRIEF 826: either retirement (migration 0015): a row retired with no
    #: survivor -- an unnamed stranger the nightly expired, whose `last_seen`
    #: may be NULL and so not "known to be old" -- is never on the roster.
    if str(e.get("retired_reason") or "").strip():
        return False
    seen = as_epoch(e.get("last_seen"))
    return seen is None or (now - seen) <= present_s


#: Task 34: **one roster line per object class**, not one per `entities` row.
#:
#: THE LIVE ROSTER OF 2026-09-13 00:52Z IS WHY. The prompt had just been
#: re-pointed at these lines as the look vocabulary ("the object names in your
#: live `## Room model (live)` roster"), and what it pointed at was:
#:
#:     - Ryan (person), seen 3 s ago
#:     - shelf (object), seen 1 s ago, unsure (0.00)
#:     - shelf (object), seen 1 s ago, unsure (0.48)
#:     - armchair (object), seen 2 s ago, unsure (0.25)
#:     - shelf (object), seen 2 s ago, unsure (0.00)
#:     (7 more not listed.)
#:
#: Four object lines, three of them the same word: the model's entire aimable
#: vocabulary was `shelf` and `armchair`, while `entities` held 22 distinct
#: object classes. Asked to look at the poster it emitted no look at all, which
#: was the *right* behaviour on a starved list.
#:
#: The duplicates are not duplicate objects. `perception/objects.py` mints a
#: new `obj:<class>:<n>` key every time a track is re-acquired, so gx10-1's
#: table carries 23 `shelf` rows and 21 `armchair` rows for a room that holds
#: one of each -- they are **sightings**, and the count below is worded that
#: way for exactly that reason. `x23` on a roster line would have told the
#: model there are twenty-three shelves in the room, which is the same kind of
#: false statement task 34 was opened to remove.
#:
#: Two fields of the surviving line are the **class's**, not the representative
#: row's, and deliberately:
#:
#:   * `last_seen` is the class's newest, because the representative IS the
#:     most recent instance;
#:   * `confidence` is the class's **best**, because the number the roster
#:     prints as `unsure (0.00)` has one consumer -- the model deciding whether
#:     a `[LOOK:<class>]` is worth making -- and the number that turn is
#:     actually gated on is `object_bearing`'s `bearing_conf`, which is the max
#:     over the class (`console/perception_views.py:object_bearing` ranks
#:     `(confidence, last_seen)` and returns the best). On the live table the
#:     most recent `keyboard` row carries 0.00 and the best carries 1.00: the
#:     old line would have talked the model out of a turn the robot would have
#:     made without hesitation.
#:
#: **Nothing positional is lost by collapsing.** `_pose_phrase` needs `x`/`y`,
#: and `objects.py` writes neither (`IDENTITY_TF`; the bearing lives in `yaw`,
#: which this block has never rendered) -- every object row in the live store
#: has `x IS NULL`, so an object line carries no direction at all, before or
#: after. The instances of one class are in any case within 9.2 deg of each
#: other across the whole live table, and the Pi turns to `object_bearing`'s
#: pick regardless of which instance this block named.
#: **TASK 36 PART C.2 TURNED THIS FROM ONE LINE PER CLASS INTO ONE LINE PER
#: INSTANCE, and the sentence above is why it was ever one per class.** The
#: duplicates were sightings because `perception/objects.py` minted a new
#: `obj:<class>:<n>` key every time it re-acquired a track, and the only
#: honest thing to do with twenty-three keys for one shelf was to print the
#: word once. C.1 fixed the minting -- a re-sighting now associates to the row
#: it belongs to (a measured bearing-and-size tolerance, and the model is
#: rehydrated from `entities` rather than re-minted at every restart) -- so a
#: row is an instance again and collapsing by CLASS would now hide the second
#: armchair behind the first.
#:
#: Two rows of one class still collapse when they are the same instance:
#: `merged_into` says so, because C.3's consolidation retires a duplicate by
#: pointing it at the row that survived, and `_roster_admits` drops those
#: before they reach here.
def resolve_object_name(name: str, aliases: Any) -> str:
    """BRIEF 702b (d): an object name through `room_now.object_aliases` (label
    spelling: words joined by `_`, lower case), to the name it is confirmed
    under; the name itself when the table does not hold it. A chain is
    followed and a cycle stops."""
    if not isinstance(aliases, Mapping) or not isinstance(name, str):
        return name
    out, seen = name, set()
    while True:
        key = "_".join(out.strip().lower().split())
        nxt = aliases.get(key)
        if not isinstance(nxt, str) or not nxt or key in seen:
            return out
        seen.add(key)
        out = nxt


def confirmed_names(entities: Sequence[Mapping[str, Any]],
                    aliases: Any) -> list[Mapping[str, Any]]:
    """The object rows with each `label` resolved (`resolve_object_name`);
    people untouched, and the rows themselves never mutated."""
    if not isinstance(aliases, Mapping) or not aliases:
        return list(entities)
    out: list[Mapping[str, Any]] = []
    for row in entities:
        label = row.get("label") if isinstance(row, Mapping) else None
        if (isinstance(row, Mapping) and (row.get("kind") or "person") == "object"
                and isinstance(label, str)):
            name = resolve_object_name(label, aliases)
            if name != label:
                out.append({**row, "label": name})
                continue
        out.append(row)
    return out


def _collapse_objects(ordered: Sequence[Mapping[str, Any]]
                      ) -> list[tuple[Mapping[str, Any], int]]:
    r"""`(row, sightings)` pairs: one entry per row, people and objects alike,
    with the FIRST instance of each class ahead of any class's second.

    ``ordered`` must already be in `_entity_sort_key` order (people first, then
    recency); the output keeps that order within each repeat rank.

    WHY THE INTERLEAVE, WHICH IS THE ONE THING THAT IS NOT SIMPLY "DROP THE
    COLLAPSE". `ROOM_MAX_ENTITIES` is 5 and the block is what the prompt files
    call the look vocabulary -- and the model can only ever aim with a CLASS
    token: `[LOOK:(\w+)]` on the Pi cannot carry `obj:shelf:25`, so two lines
    of one class name one aimable thing between them. Listed in plain recency
    a room whose head has panned across a shelving unit spends all five slots
    on `shelf`, which is the 00:52Z roster this file's comment above describes,
    arrived at from the other direction. Ranking by "how many of this class are
    already listed" spends the slots on distinct words first and shows a second
    instance only when there is room for it.

    The `sightings` half of the pair is always 1 now: a row is an instance, so
    there is nothing to count. It is not deleted, because `_entity_line`
    renders it and both prompt files describe the line -- and the day a class
    can legitimately carry a count again (a spatial slice that fuses instances
    across viewpoints), this is where it comes from.
    """
    ranked: list[tuple[int, Mapping[str, Any]]] = []
    per_class: dict[str, int] = {}
    for row in ordered:
        if (row.get("kind") or "person") != "object":
            ranked.append((0, row))         # people are never re-ranked
            continue
        name = _text(row.get("label")).casefold() or str(row.get("key") or "")
        seen = per_class.get(name, 0)
        per_class[name] = seen + 1
        ranked.append((seen, row))
    # A STABLE sort on the repeat rank alone: everything already in front stays
    # in front, and only the second and later instances of a class move back.
    return [(row, 1) for _, row in sorted(ranked, key=lambda pair: pair[0])]


def _entity_sort_key(now: float):
    def key(e: Mapping[str, Any]) -> tuple:
        seen = as_epoch(e.get("last_seen"))
        kind_rank = 0 if (e.get("kind") or "person") == "person" else 1
        return (kind_rank, -(seen or 0.0), str(e.get("label") or e.get("key") or ""))
    return key


#: Task 32 Part B.2, verbatim: 'Provisional labels render as "probably Ryan"'.
#: `brain/tools/enrolment.py:PROVISIONAL_PREFIX` is the other copy of these two
#: words and a test holds the two together; they are not imported across,
#: because a context block reaching into the tool families would invert the
#: dependency for one string.
PROVISIONAL_PREFIX = "probably "


def _entity_line(e: Mapping[str, Any], *, now: float,
                 provisional: Mapping[str, str] = MappingProxyType({}),
                 sightings: int = 1) -> str:
    label = _text(e.get("label"))
    if not label:
        guess = _text(provisional.get(str(e.get("key") or "")))
        if guess:
            label = PROVISIONAL_PREFIX + guess
    label = label or str(e.get("key") or "someone")
    kind = e.get("kind") or "person"
    seen = as_epoch(e.get("last_seen"))
    parts = [f"- {label} ({kind})"]
    # The count goes AFTER `(<kind>)` and never inside it: both prompt files
    # name the `- <name> (object)` line as the look vocabulary, so that prefix
    # is a contract with the model and stays byte-for-byte what it was.
    if sightings > 1:
        parts.append(f"{sightings} sightings")
    where = _pose_phrase(e)
    if where:
        parts.append(where)
    parts.append("seen " + ago(None if seen is None else max(0.0, now - seen)))
    confidence = e.get("confidence")
    if isinstance(confidence, (int, float)) and not isinstance(confidence, bool) \
            and confidence < 0.6:
        parts.append(f"unsure ({confidence:.2f})")
    return ", ".join(parts)


def _pose_phrase(e: Mapping[str, Any]) -> str:
    """The map-frame pose as a phrase a language model can act on.

    Distance and bearing, not `x`/`y`: the pose is stored in the map frame
    (`docs/contracts/store.md`, `entities`) and the model is not holding the
    map. Rounded to a tenth of a metre and to the nearest o'clock-ish word,
    because a block that changes with every centimetre is a block that never
    caches and a precision the fusion does not have.
    """
    x, y = e.get("x"), e.get("y")
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return ""
    dist = math.hypot(float(x), float(y))
    bearing = math.degrees(math.atan2(float(y), float(x)))
    if -22.5 <= bearing <= 22.5:
        side = "ahead"
    elif 22.5 < bearing <= 112.5:
        side = "to the left"
    elif -112.5 <= bearing < -22.5:
        side = "to the right"
    else:
        side = "behind"
    frame = _text(e.get("frame"))
    return f"{dist:.1f} m {side}" + (f" ({frame})" if frame and frame != "map" else "")


# -- `## Self (live)` --------------------------------------------------------
SELF_HEADER = "## Self (live)"

#: Task 12 Part D. One line per **unreachable** integration, from the
#: `state.integration.<name>` rows the probes write
#: (`brain/integrations/base.py`). They are appended *after* the thirteen
#: below, not woven into them: `docs/rules/brain-core.md` section 8 fixes that
#: order and this is a new kind of line, so it takes the lowest priority and
#: `_cap_lines` drops it first.
#:
#: The three names are named here because the Self block is a fixed list of
#: `state` keys and `LiveBlockSource` reads exactly the keys `SELF_LINES`
#: names. The *wording* is not here -- each row carries its own sentence in
#: `line`, written by the integration that owns it ("Music control is
#: unavailable ..."), so the block never has to know what Roon is.
#: `render_self` also renders any other `integration.*` key it is handed, so a
#: source that supplies more rows than this tuple names still gets its line.
INTEGRATION_PREFIX = "integration."
INTEGRATION_LINES: tuple[tuple[str, str], ...] = (
    ("integration.home_assistant", ""),
    ("integration.roon", ""),
    ("integration.briefing", ""),
)

#: **The `state` keys the Self block reads**, in the order
#: `docs/rules/mind-inner-voice.md` section 6 gives its lines, each with a
#: display name for `SELF.md`. This tuple is the read set and nothing else:
#: `LiveBlockSource.self_block` and `views.RenderedViews._self_rows` fetch
#: exactly these keys, and `brain/context/self_block.py` -- which owns the
#: composition, task 14 Part B -- decides which of them become lines.
#:
#: Section 8 of `docs/rules/brain-core.md` gives the same order in one line:
#: "mood line, Stance, Needs, Body (soma, fresh <= 1500 s, knob-gated), Rest,
#: Overheard, taste line, concept line, Lately, Realign (<= 10 days), goal /
#: question, Holding an intent, With you". Order is priority order:
#: `_cap_lines` drops from the end.
#:
#: **TASK 77 PART B REMOVED THE `self.*` TIER FROM THIS TUPLE.** Task 11
#: shipped thirteen `self.*` placeholder keys as a second source per line. On
#: gx10-1 every one of them is a **bench fixture row** -- writer
#: `bench.11.partD.fixture`, `updated_at` 2026-09-06T20:44:06Z, never rewritten
#: -- and because this tuple is the read set, the block handed them to the
#: model as live self-knowledge on every turn for seventeen days ("the kitchen
#: light again", "a delivery at the door around two", "Still turning over the
#: Reich record from last night", "the left front knee servo is running warm").
#: Ryan's rule for task 77: nothing about its own state reaches the model that
#: the brain has not verified this turn or within a bounded time before it. A
#: key with no writer cannot satisfy that, so it is not read.
#: `brain/context/self_block.py` carries the per-line consequences and the
#: wiring each removed line needs before it comes back.
#:
#: `state.rest` is the rest gate's own row, frozen in
#: `docs/contracts/store.md` with `brain.turn.gates` as its sole writer, and
#: `INTEGRATION_LINES` is task 12 Part D's, appended last.
SELF_LINES: tuple[tuple[str, str], ...] = (
    ("mind.mood", "Mood and stance"),     # §6 lines 1-2, `mind.mood`
    #: TASK 355: the bid's want (`brain.social.last_bid`) and the agenda row
    #: whose cooling table can withhold it. THE READ SET, so the line cannot
    #: appear without both entries however `self_block.py` renders it.
    (LAST_BID_STATE_KEY, "Just now"),
    (AGENDA_STATE_KEY, "Agenda (the last bid's cooling)"),
    ("mind.need_lane", "Need lane"),      # §6 line 3, the lane election (Part C)
    ("mind.route", "Route"),
    ("mind.soma", "Body"),                # §6 line 4, `mind.soma`
    ("rest", "Rest"),                     # §6 line 5, `state.rest`
    #: BRIEF 943 (d): the tastes' standing row, never the whole one.
    ("mind.standing.taste", "Taste"),     # §6 lines 7-8, `mind.taste`
    #: TASK 324: §6 line 11, `mind.goals.goal_line`. THIS TUPLE IS THE READ
    #: SET -- `LiveBlockSource.self_block` fetches exactly these keys -- so
    #: the line could not appear without an entry here however `self_block.py`
    #: rendered it, which is the half of task 77 Part B's removal that lived
    #: in this file.
    #: BRIEF 943 (d): the goals' standing row, never the whole one.
    ("mind.standing.goals", "Working toward"),  # §6 line 11, `mind.goals`
    #: BRIEF 449 (4): the render row's resolution counts, for `Questions settled`.
    ("mind.curiosity", "Questions settled"),
    ("mind.route_intents_durable", "Holding an intent"),  # §6 line 13
    #: TASK 170 STEP 2. NOT a §6 line and not an integration line: the
    #: briefing's sentence is keyed on `state.briefing.summary`, the row the
    #: summarise job writes, and NOT on the integration's reachability --
    #: `cbc.ca` answering says the box can reach the news, not that there is
    #: a briefing to read. It sits last before the integration lines because
    #: it is the newest kind and `_cap_lines` drops from the end.
    ("briefing.summary", "Briefing"),
    *INTEGRATION_LINES,
)


#: BRIEF 392: rows the Self block READS that `SELF.md` does not list whole
#: (`mind.people` is a 20 KB card file and `room_now` is the Room view's), for
#: the `Seen:` line. `LiveBlockSource.self_block` and `views._self_rows` add
#: them to the read set.
#: BRIEF 454 -> 477: `proactivity.reach_out`, the row the goal line's hint reads
#: (`self_block._goal`); the hint's other rows are already in the read set.
#: BRIEF 450: `mind.interests`, whose precomputed `line` is the Self block's
#: `Interests:` line (`self_block._interests`).
#: BRIEF 456: `mind.correspond`, the night's note, which the `Overnight:`
#: line reads (`self_block._overnight`); a literal for `mind.people`'s reason.
SELF_EXTRA_KEYS: tuple[str, ...] = ("mind.people", "room_now", REACH_OUT_STATE_KEY,
                                    "mind.interests", "mind.correspond",
                                    #: BRIEF 678b: the briefing job's task.
                                    "mind.intentions",
                                    #: BRIEF 633 (1): 632's level, for the
                                    #: mood line's clause on the talk.
                                    "mind.engagement",
                                    #: BRIEF 713 (3): the beliefs, for the
                                    #: line whose situation is present.
                                    "mind.belief")


def render_self(state: Mapping[str, Any], *, now: float,
                budget: int | None = SELF_BUDGET_TOKENS,
                count_tokens: TokenCounter = approx_tokens,
                soma_enabled: bool = True, tz: str = DEFAULT_TZ,
                inner: bool = False) -> str:
    """The conditional lines of `mind-inner-voice.md` section 6, in its order,
    inside a budget, plus task 12 Part D's integration lines after them.

    The composition is `brain/context/self_block.py` (task 14 Part B), which is
    where section 6's per-line conditions, sources and wording live; this
    function is the sizing half and nothing else. It stays here because the
    budget is a property of the *tail*, not of the self: the block is capped at
    ``budget`` tokens by dropping whole lines from the end of section 6's
    order, which is a priority order (D13, "budgeted, not carried whole"), and
    a block cut mid-word by the tail budget reads as damage rather than as
    brevity.

    ``state`` maps `state` keys (`mind.mood`, `rest`, ...) to the decoded
    `json` of the row -- exactly the keys ``SELF_LINES`` names, plus any other
    `integration.*` row the caller has. A key that is missing, empty, or whose
    freshness rule fails contributes nothing: an absent line is the rule, not a
    placeholder, and a store with no `mind.*` rows in it yet renders exactly
    what task 11 and task 12 rendered from the same `self.*` rows.

    The import is inside the function on purpose: `self_block` imports this
    module's primitives (`_text`, `as_epoch`, `_cap_lines`'s constants), so a
    module-level import here would be a cycle. It costs one `sys.modules` dict
    hit per turn.
    """
    from .self_block import BRIEFING_DUE_PREFIX, FINISHED_PREFIX, compose

    #: BRIEF 465 (1): `inner` is the inner life's pass (`self_block.SPEAKING_LINES`).
    lines = compose(state, now=now, soma_enabled=soma_enabled, tz=tz, inner=inner)
    #: BRIEF 370 (3b): the finished piece is carried WHOLE, so the block's
    #: budget grows by that one line's size while it stands rather than the
    #: piece pushing the other lines out or being dropped itself.
    if budget is not None:
        budget += sum(count_tokens(line) for line in lines
                      if line.startswith((FINISHED_PREFIX, BRIEFING_DUE_PREFIX)))
    return _cap_lines(lines, SELF_HEADER, budget, count_tokens)


@dataclasses.dataclass
class TailBlock:
    """One slot of the volatile tail. Present even when empty, so the order
    is visible and a later slice fills it without moving anything."""

    name: str
    text: str = ""
    protected: bool = False  # trimmed only after every unprotected slot is gone
    #: BRIEF 962: the block's own cut, in whole units (`CutUnit`), for a block
    #: whose last line is an instruction the reply is checked on. None: the
    #: word cut from the end. `assembly._directive_units` sets it on the
    #: directive's slot.
    units: Callable[[str], Sequence[CutUnit] | None] | None = None
    #: BRIEF 962b: the names of the units the cut dropped (`CutUnit.name`).
    dropped: tuple[str, ...] = ()


#: BRIEF 962: a unit the cut never drops and that makes the floor (the urge
#: with its point, the choice). BRIEF 962b: `KEEP` is never dropped either,
#: but is not the floor; a rank above `KEEP` is droppable.
FLOOR = -1
KEEP = 0


@dataclasses.dataclass(frozen=True)
class CutUnit:
    """BRIEF 962: one whole unit of a block cut by units: its text WITH its
    leading separator ("" before the first), its rank and its name. `FLOOR`
    and `KEEP` are never dropped; of the rest the lowest rank goes first, and
    among equal ranks the latest."""

    text: str
    rank: int = FLOOR
    name: str = ""


def cut_units(units: Sequence[CutUnit], keep_tokens: int,
              count_tokens: TokenCounter = approx_tokens) -> tuple[str, tuple[str, ...]]:
    """BRIEF 962, 962b: the text and the names of the units dropped. Whole
    droppable units go until the rest fits `keep_tokens`; never a unit cut
    inside, so never a line cut mid-sentence, and the floor is always there.
    A block whose floor ALONE is over `keep_tokens` goes whole: nothing it
    could drop would make it fit."""
    kept = list(units)

    def joined(us: Sequence[CutUnit]) -> str:
        return "".join(u.text for u in us).strip("\n")

    text = joined(kept)
    if count_tokens(joined([u for u in kept if u.rank == FLOOR])) > keep_tokens:
        return text, ()
    dropped: list[str] = []
    while count_tokens(text) > keep_tokens:
        droppable = [i for i, u in enumerate(kept) if u.rank > KEEP]
        if not droppable:
            break
        least = min(kept[i].rank for i in droppable)
        gone = kept.pop(max(i for i in droppable if kept[i].rank == least))
        if gone.name and gone.name not in dropped:
            dropped.append(gone.name)
        text = joined(kept)
    return text, tuple(dropped)


def fit_tail(blocks: Sequence[TailBlock], *, budget: int = TAIL_BUDGET_TOKENS,
             count_tokens: TokenCounter = approx_tokens) -> tuple[list[TailBlock], int, list[str]]:
    """Cut the tail to `budget` tokens, oldest content first.

    Task 08 Part D.3: "the volatile tail is capped at 500 tokens and
    truncated from the oldest content if exceeded". Oldest is first in the
    assembly order, so the trimming walks front to back. With task 11's slots
    that is, in order::

        room -> self -> recall            (unprotected, front to back)
        system_context -> user -> now     (protected, back to front)

    The protected three are only reached once every unprotected slot is gone,
    and then in reverse: the directive about the turn before the turn's own
    words; the user's words before the clock; the clock last of all, because
    the rule's reason for putting it at the head of the live blocks is that it
    "anchors everything below it" (`self_block.py:155-156`, rules section 8).

    Two things reach this function already sized. ``Room model`` and ``Self``
    carry their own per-block ceilings (`render_room`, `render_self`) and
    recall carries the caps of rules section 8, so in practice the overflow
    that gets here is a long user turn -- which is why the protected order
    runs the way it does. The unprotected order still matters and is still
    the assembly order: what a turn can most afford to lose is the room it can
    see over the memory it had to go and find.

    Returns the fitted blocks, their token count, and the names that lost
    content.
    """
    kept = [dataclasses.replace(b) for b in blocks]
    counts = [count_tokens(b.text) if b.text else 0 for b in kept]
    over = sum(counts) - budget
    truncated: list[str] = []
    order = ([i for i, b in enumerate(kept) if not b.protected]
             + [i for i, b in enumerate(kept) if b.protected][::-1])
    for i in order:
        if over <= 0:
            break
        block = kept[i]
        if not block.text:
            continue
        keep_tokens = max(0, counts[i] - over)
        units = block.units(block.text) if block.units is not None else None
        if units:
            #: BRIEF 962: whole units, the closing instruction kept last;
            #: a floor over its room is sent as it is, and said.
            block.text, block.dropped = cut_units(units, keep_tokens, count_tokens)
            left = count_tokens(block.text)
            if left > keep_tokens:
                log.warning("tail: %s over its room with its floor kept, %d tokens "
                            "against %d (%d chars), dropped %s", block.name, left,
                            keep_tokens, len(block.text), ",".join(block.dropped) or "none")
            if left != counts[i]:
                truncated.append(block.name)
            over -= counts[i] - left
            continue
        if keep_tokens == 0 and not block.protected:
            over -= counts[i]
            block.text = ""
            truncated.append(block.name)
            continue
        words = block.text.split()
        # One word is 1/0.75 tokens under the approximation and about that
        # under a BPE tokenizer, so dropping words converges from above; the
        # count is re-read rather than assumed.
        while words and count_tokens(" ".join(words) + "\u2026") > keep_tokens:
            words.pop()
        block.text = (" ".join(words) + "\u2026") if words else ""
        over -= counts[i] - count_tokens(block.text)
        truncated.append(block.name)
    return kept, sum(count_tokens(b.text) for b in kept if b.text), truncated


#: BRIEF 779 (personality.md 2.5, 7.1): THE OTHER LISTEN'S READING, beside his
#: words when the two listens differed in them (778: each is right where the
#: other is wrong, "Hey Robot." against "A robot?"). In the frame's own voice,
#: the robot's first person, as 775's sentence is; that sentence is the only
#: instruction, and it says such a reading may be shown.
OTHER_READING_LINE = 'My other listen heard: "{other}"'


def render_other_reading(other: str | None) -> str:
    """The one line, or "" when there is no other reading."""
    other = " ".join(str(other or "").split())
    return OTHER_READING_LINE.format(other=other) if other else ""


def render_tail(blocks: Sequence[TailBlock]) -> str:
    """The fitted tail as one user-message body; empty slots contribute
    nothing to the text but stay in the list."""
    return "\n\n".join(b.text.strip() for b in blocks if b.text.strip())


# ------------------------------------------- the robot's own last thought

#: **BRIEF 330, decision 128, in Ryan's words: "Can we include a very short
#: summery of the last internal thought in the next reply prompt? I can appear
#: woven in the conversation log as a distinct internal thought perhaps?"**
#:
#: The header says what it is and, in the same breath, what it is not: the
#: inner life cannot speak, so a line of its thinking carried into a reply
#: prompt with no such label is a line the model may read as something it
#: already said out loud.
THOUGHT_HEADER = "## A thought of its own (not said aloud)"

#: TWO HOURS. The block is the thought the robot had BETWEEN TURNS, and after
#: two hours "between turns" is no longer true of it -- the conversation it
#: would be spoken into is a different one. It is also the bound that keeps a
#: thought from a dead session reaching the first turn of a live one, where the
#: newer-than-the-last-reply rule alone would admit it (that session's
#: `last_turn_at` is its own and may be older still).
THOUGHT_MAX_AGE_S = 7200.0

#: **THE STANDING INSTRUCTION, AND IT IS THE HALF THAT STOPS A MISREADING.**
#: Without it the line is an unattributed sentence sitting under a heading
#: between the room and his words, and the two failures are symmetrical: the
#: model quotes it back as something HE said, or it re-says its own thought as
#: if the thought had been speech. The age is in minutes because that is the
#: resolution the thing has -- a pass is minutes old by the time a turn arrives
#: -- and a per-second stamp would change the tail's bytes every second for no
#: reader.
THOUGHT_STANDING_LINE = (
    "Your own private thought from between turns, {age} -- nobody said it and "
    "nobody heard it. Speak from it if it fits; never quote it as something "
    "anyone said."
)

#: `BRAIN_CONTEXT_LAST_THOUGHT`, the ALLOWLIST form (`app._on`'s four words),
#: and **DEFAULT ON**: decision 128 is Ryan's own ask about his own prompt, so
#: the knob's purpose is the way BACK -- off, the pass still writes its line to
#: `state.mind.inner_life` and the ledger, and no prompt carries it, which is
#: the pre-330 robot exactly.
LAST_THOUGHT_ENV = "BRAIN_CONTEXT_LAST_THOUGHT"
LAST_THOUGHT_DEFAULT = True


def last_thought_on(env: Mapping[str, str] | None = None) -> bool:
    """Whether the prompt carries the inner life's last line. Default ON.

    Read at CALL TIME, like `assembly.recap_tail_lines`: an arm is selected by
    the environment of the process running it, and `/health.context` has to be
    able to say which way the RUNNING CHILD has it (CLAUDE.md's evidence rule:
    never a brief and never a default).

    The ALLOWLIST and not `app._flag`'s denylist, with a default: unset or
    empty is ON, and a SET value is only ON if it is one of the four words --
    so `BRAIN_CONTEXT_LAST_THOUGHT=flase` reads OFF rather than ON, which is
    the polarity `MindConfig.from_env`'s `flag` already uses for every knob
    that is on by default.
    """
    import os

    raw = (env if env is not None else os.environ).get(LAST_THOUGHT_ENV)
    if raw is None or not str(raw).strip():
        return LAST_THOUGHT_DEFAULT
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


def minutes_ago(seconds: float | None) -> str:
    """An age in whole minutes. `ago` above is coarser than this block needs:
    it buckets everything under 90 s to seconds and everything over 90 min to
    hours, and the thought's own line is about minutes."""
    if seconds is None:
        return "at an unknown time"
    minutes = int(max(0.0, seconds) // 60)
    if minutes <= 0:
        return "less than a minute ago"
    return f"{minutes} minute{'s' if minutes != 1 else ''} ago"


def render_thought(thought: Mapping[str, Any] | None, *, now: float,
                   last_turn_at: float | None,
                   max_age_s: float = THOUGHT_MAX_AGE_S) -> str:
    """The thought block, or `""` -- which means NO BLOCK, not an empty one.

    **THE COMPARISON, AND WHERE BOTH SIDES COME FROM.** `thought` is
    `state.mind.inner_life.last_thought` as `inner_life.note_thought` wrote it
    (`text`, `at`, `trigger`); `last_turn_at` is
    `SessionHistory.last_turn_at`, which `append_rows` sets from the terminal
    ASSISTANT row of this session and this session only. A thought is shown
    only when it is NEWER than that -- which is the whole of "shown once":
    nothing marks the thought as spent, the robot's own reply does it, because
    the reply's row moves `last_turn_at` past the thought for ever. There is no
    flag to go stale and no second writer.

    THE STATES, EACH DECIDED HERE AND NONE OF THEM MERGED:

    * no row, or a cursor row with no `last_thought` -- the caller hands None,
      and no pass has ever written a line. Nothing.
    * a row whose `text` is blank. Nothing, and it is a DIFFERENT fact from
      the above: `parse_thought` answers `""` for a THOUGHT line with no words
      and `note_thought` then writes nothing at all, so this brain never makes
      such a row -- it is refused here so that a future writer which did could
      not put an empty heading in front of his words.
    * a row with no readable `at`. Nothing: the comparison has no left-hand
      side, and a thought that cannot be dated cannot be shown ONCE.
    * older than `max_age_s`. Nothing.
    * `at <= last_turn_at`. Nothing: the robot has spoken since, so this
      thought has either had its turn or belongs to a conversation that is
      over.
    * `last_turn_at` is None -- no reply of the robot's in this session at all.
      SHOWN. The right-hand side does not exist, so nothing can have carried
      the thought yet, which is the condition the rule is about; the first
      reply of the session then moves `last_turn_at` past it.

    A FUTURE `at` (a clock that moved, or a pass dated ahead of the reply it
    raced) renders with "less than a minute ago" rather than a negative age:
    the block is about recency and a negative number on this surface would be
    the model's problem to interpret.
    """
    if not isinstance(thought, Mapping):
        return ""
    text = str(thought.get("text") or "").strip()
    if not text:
        return ""
    at = as_epoch(thought.get("at"))
    if at is None:
        return ""
    age = max(0.0, float(now) - at)
    if age > max(0.0, float(max_age_s)):
        return ""
    if last_turn_at is not None and at <= float(last_turn_at):
        return ""
    return "\n".join([
        THOUGHT_HEADER,
        THOUGHT_STANDING_LINE.format(age=minutes_ago(age)),
        text,
    ])


# ------------------------------------------- what the subconscious just noticed

#: **BRIEF 457 (5): THE SUBCONSCIOUS'S LINE IN HIS TURN.** The row the
#: faculty writes (`brain/mind_loop/subconscious.py`) and this renderer reads:
#: its own row, never the inner life's cursor. Declared HERE because the
#: context package never imports the mind loop, and the writer imports this
#: one name rather than spelling the key a second time.
SUBCONSCIOUS_SURFACE_KEY = "mind.subconscious.surface"
#: The STANDING line: the newest thought of strength 5 or more, under ten
#: minutes old (457's rule, kept as the fallback by 463).
NOTICED_MIN_STRENGTH = 5
NOTICED_MAX_AGE_S = 600.0
NOTICED_PREFIX = "Just noticed: "
#: **BRIEF 463 (1): FRESH THOUGHTS SURFACE.** The strongest non-`nothing`
#: thought of strength 3 or more made since the robot's previous reply on this
#: session wins the slot. The edge is the reply row (`SessionHistory.
#: last_turn_at`), never a clock, so there is no seconds constant for it. The
#: writer keeps its last few such thoughts on the surface row under
#: `NOTICED_RECENT`; with none fresh the standing rule above stands.
NOTICED_FRESH_MIN_STRENGTH = 3
NOTICED_RECENT = "recent"
#: **BRIEF 463 (2): A THOUGHT RIDES ONE REPLY.** The turn engine writes this
#: row when a reply that carried a line is persisted: the carried thoughts'
#: ledger ids (newest last, `NOTICED_CARRIED_MAX` kept), the reply's `turns`
#: id and run id. A thought whose id is here is spent and never rendered again.
#: Declared here for the reason `SUBCONSCIOUS_SURFACE_KEY` is.
SUBCONSCIOUS_CARRIED_KEY = "mind.subconscious.carried"
NOTICED_CARRIED_MAX = 32
#: The turn triggers whose reply does NOT spend a line: the inner life's pass
#: on its own hidden session is not a reply to anyone, and spending there would
#: take the line from his next reply.
NOTICED_UNSPENDING_TRIGGERS = frozenset({"inner_life"})
#: **BRIEF 703 (5): THE LINE SAYS WHERE IT CAME FROM.** 700's read: when the
#: reply used a wrong noticed line he had to correct it ("a red box in his
#: hand" -- "No, I don't have a red box"; "Ryan is wearing glasses, new to the
#: desk" -- "No, I always wear glasses"). The writer puts what started the pass
#: on the entry under `NOTICED_SOURCE`; the line names it, and a thing the
#: camera gave is to be said as seen, not as fact. In the TAIL like the line
#: itself, so the sealed prefix is byte-identical whatever the source. An
#: entry with no source (written before 703) renders as it always did.
NOTICED_SOURCE = "source"
NOTICED_FROM_HIS = "his words"
NOTICED_FROM_CAMERA = "camera"
NOTICED_FROM_BOTH = "his words and camera"
NOTICED_FROM_OVERHEARD = "overheard"
NOTICED_FROM_OWN = "own thought"
NOTICED_SOURCE_PREFIX = {
    #: BRIEF 741 (2): each in its standing's words (`telling.STANDING_WORDS`).
    NOTICED_FROM_HIS: "Just noticed, from his words (he told me): ",
    NOTICED_FROM_CAMERA: ("Just noticed, from the camera's account, it looked like this,"
                          " which can be wrong (if you bring it up, say it as what it"
                          " looked like, never as fact): "),
    NOTICED_FROM_BOTH: ("Just noticed, from his words and the camera's account (what"
                        " the camera saw can be wrong: say that part as what it looked"
                        " like, never as fact): "),
    NOTICED_FROM_OVERHEARD: ("Just noticed, from words I overheard, not said to me (never"
                             " ask him about them as if he had said them): "),
    NOTICED_FROM_OWN: ("Just noticed, my own thought, my guess, not confirmed (not his"
                       " words, not the camera): "),
}


def noticed_line(picked: Mapping[str, Any]) -> str:
    """BRIEF 703 (5): the tail's line for a picked thought, its source named;
    `NOTICED_PREFIX` alone for a thought with no known source."""
    prefix = NOTICED_SOURCE_PREFIX.get(str(picked.get(NOTICED_SOURCE) or ""), NOTICED_PREFIX)
    return prefix + str(picked.get("text") or "")


def _noticed_key(entry: Mapping[str, Any]) -> Any:
    """A thought's identity for the spend mark: its ledger row id; a row with
    none (written before 457's id rode the surface) is its `at`."""
    lid = entry.get("ledger_id")
    if isinstance(lid, int) and not isinstance(lid, bool):
        return lid
    return f"at:{entry.get('at')}"


def _noticed_entry(entry: Any) -> dict[str, Any] | None:
    """`{text, strength, ledger_id, at}` from a surface entry, or None for
    blank text, an unreadable `at` or strength, or a `nothing`."""
    if not isinstance(entry, Mapping):
        return None
    text = str(entry.get("text") or "").strip()
    strength = entry.get("strength")
    at = as_epoch(entry.get("at"))
    if not text or at is None or isinstance(strength, bool) \
            or not isinstance(strength, (int, float)) or entry.get("kind") == "nothing":
        return None
    lid = entry.get("ledger_id")
    return {"text": text, "strength": strength,
            "ledger_id": lid if isinstance(lid, int) and not isinstance(lid, bool) else None,
            "at": at, "key": _noticed_key(entry),
            NOTICED_SOURCE: str(entry.get(NOTICED_SOURCE) or "")}


def _noticed_rides(entry: Mapping[str, Any], closed_stems: Sequence[str] = ()) -> bool:
    """BRIEF 720 (a), (c): a camera-given thought that is a passing moment
    about his body or posture does not ride the reply (it stays the
    subconscious's own); nor does one sharing a word his correction closed.
    A thought from his words or words overheard is no sighting, and rides."""
    text = str(entry.get("text") or "")
    if closed_stems and _sighting.overlaps(text, closed_stems):
        return False
    if entry.get(NOTICED_SOURCE) in (NOTICED_FROM_HIS, NOTICED_FROM_OVERHEARD):
        return True
    return not _sighting.passing(text)


def pick_noticed(surface: Mapping[str, Any] | None, *, now: float,
                 last_turn_at: float | None = None, carried: Any = (),
                 min_strength: int = NOTICED_MIN_STRENGTH,
                 max_age_s: float = NOTICED_MAX_AGE_S,
                 closed_stems: Sequence[str] = (),
                 room_unknown: bool = False) -> dict[str, Any] | None:
    """BRIEF 463: the thought the reply carries, or None.

    BRIEF 745: None while the room is unknown (a row past room-sense's
    bound): a notice is the camera's, and the reply cannot see.

    FRESH first: among the surface's `recent` thoughts, the strongest (then
    the newest) of strength `NOTICED_FRESH_MIN_STRENGTH` or more made after
    `last_turn_at`. No previous reply (`last_turn_at` None) is no edge, so
    nothing is fresh. Then STANDING: the surface's own line at `min_strength`
    or more inside `max_age_s`, as 457 rendered it. A thought whose key is in
    `carried` is spent and is neither. The result carries `rule`.

    BRIEF 720 (1): a FRESH thought is bounded by `max_age_s` too. Live
    2026-12-01 01:58Z a notice made 19 min 48 s earlier ("he stops eating and
    looks up from the bowl") rode a greeting as fresh, because the last reply
    was 48 min old. Over 387 carried lines (2026-11-25 to 12-01, results in
    `bench/720/noticed_ages.json`) the age is p50 10 s, p75 92 s, and a tail to
    39 min; the standing rule's own 600 s drops 50 of them (12.9%), every one
    a thought from before a gap. (a), (c): `_noticed_rides`.
    """
    if room_unknown or not isinstance(surface, Mapping):
        return None
    spent = set(carried or ())
    if last_turn_at is not None:
        fresh = [e for e in (_noticed_entry(x) for x in surface.get(NOTICED_RECENT) or ())
                 if e is not None and e["strength"] >= NOTICED_FRESH_MIN_STRENGTH
                 and e["at"] > float(last_turn_at) and e["key"] not in spent
                 and float(now) - e["at"] <= max(0.0, float(max_age_s))
                 and _noticed_rides(e, closed_stems)]
        if fresh:
            best = max(fresh, key=lambda e: (e["strength"], e["at"]))
            return {**best, "rule": "fresh"}
    standing = _noticed_entry(surface)
    if standing is None or standing["strength"] < min_strength \
            or standing["key"] in spent:
        return None
    if float(now) - standing["at"] > max(0.0, float(max_age_s)):
        return None
    if not _noticed_rides(standing, closed_stems):
        return None
    return {**standing, "rule": "standing"}


def render_noticed(surface: Mapping[str, Any] | None, *, now: float,
                   last_turn_at: float | None = None, carried: Any = (),
                   min_strength: int = NOTICED_MIN_STRENGTH,
                   max_age_s: float = NOTICED_MAX_AGE_S) -> str:
    """One line, "Just noticed: ...", or `""` for no slot at all.

    `pick_noticed` holds the rules: a fresh thought since the previous reply,
    else the standing line (nothing for no row, blank text, an unreadable
    `at`, a strength under `min_strength`, or an age past `max_age_s`); a
    spent thought is neither.
    """
    picked = pick_noticed(surface, now=now, last_turn_at=last_turn_at, carried=carried,
                          min_strength=min_strength, max_age_s=max_age_s)
    return "" if picked is None else noticed_line(picked)


# ------------------------------------------------- the people the robot knows

#: **281: THE NAMES, IN THE STABLE PREFIX, NOT IN THE TAIL.** Ryan, 2026-10-25:
#: *"it's not house words that are the problem, it's just mis-hearing things:
#: Eon vs Don. Who's on or \"Who's gone\" vs \"Who's Don?\" Small things that
#: throw the robot off"*, and *"if we're going to add a second or more latency
#: that's probably too much"*.
#:
#: Results 279 closed the louder route: a better second pass cannot be told
#: names, and the transcriber's errors on his short turns are ordinary
#: near-homophones of words a listener who knows the house would resolve. The
#: reply engine is that listener; it just was never told who the house holds.
#: **EVERY PATH HERE IS SPELLED FROM THE REPO ROOT, never a bare
#: filename.** `git ls-files` returns TWO `people.py` -- `mind/src/mind/people.py`
#: and `perception/src/perception/people.py` -- so a bare `people.py:861`
#: in a block that is ABOUT people resolves against whichever tree the
#: reader reaches first, and a citation auditor keying on the filename
#: cannot flag the misattribution, only print content that does not
#: match (gx10-1, 2026-10-25, found in its own tool). The line numbers
#: were re-resolved against the blob named beside them.
#: `mind.people` reaches no prompt line today -- `brain/context/views.py:17-27`
#: renders PEOPLE.md as an EXPORT ("Nothing in `brain/` opens them", pinned by
#: `test_nothing_reads_the_rendered_views`), and the only per-turn store reader
#: in this package reads `room_now`, `entities` and `enrolment.provisional`,
#: all of which answer who is IN VIEW.
#:
#: **WHY THE PREFIX AND NOT A TAIL BLOCK, which is a deviation from the brief's
#: step 1 and is argued in results 281.** The brief asks for the block "beside
#: the roster" carrying "whether each is in view now". Those two pull apart: a
#: tail block is re-sent and re-prefilled on EVERY turn, which is the latency
#: his second quotation rules out, while the prefix is sealed once by `_align`
#: and served from cache. The in-view half is already on the page -- the roster
#: names who is in view, every turn, two blocks up -- so paying per-turn tokens
#: to restate it would buy nothing. What the model cannot get anywhere else is
#: the name of someone who is NOT in view, which is exactly Ryan's case.
#:
#: The refresh falls out of the architecture rather than being added to it:
#: `prelude_for_store` already reads the store, and `rebuild_prelude_and_rewarm`
#: re-reads it at the 04:00 boundary -- the same nightly that `people.nightly`
#: writes these records in. A record that changes today is in the prefix
#: tomorrow morning, with no extra reseal.
#:
#: **This module never imports `mind`**, the rule
#: `brain/context/views.py:100-102` states for
#: the same rows: the renderer takes the payload dict the store holds, so an
#: engine that has never run renders as nothing rather than as an import error.
#: The test builds its fixture by calling `people.new_record`, which is the
#: other half of the same rule.
#: **MEASURED, NOT CHOSEN, AND THE FIRST VALUE WAS WRONG IN A WAY THAT RENDERED
#: NOTHING.** This was 60, picked before the sentence was written. The sentence
#: is the fixed cost and it is 77 tokens with ONE name, so every name popped
#: and `render_known_people` returned "" for a store holding four records --
#: a block that silently disappears rather than a block that is short, which
#: is the `ROOM_BUDGET_TOKENS` fault (rows dropped from the bottom, silently)
#: in its worst form. Measured with `approx_tokens`: 77 at one name, 92 at
#: twelve (the live population), 108 at `KNOWN_PEOPLE_MAX`. 120 is the ceiling
#: at the bound with headroom for longer names than the live store holds, and
#: the floor below is what stops the value being wrong this way again.
KNOWN_PEOPLE_BUDGET_TOKENS = 120

#: The bound the brief asks for, with its reason. The live store holds 12
#: records (gx10-1, state `mind.people`, 2026-10-25), so this does not bite
#: today and is a ceiling against growth, not a filter: at 24 the block is
#: still under its token budget, and past that the oldest-seen names are the
#: ones a near-homophone is least likely to be about.
KNOWN_PEOPLE_MAX = 24
#: BRIEF 567: how many of his words for a faceless person's relation ride
#: beside the name ("my partner"), so the block stays inside its budget.
KNOWN_RELATION_WORDS = 6

#: **NO STAMP IN THE RECORD TOTALLY ORDERS IT, so the order is spelled out.**
#: Measured on the live store (gx10-1, 2026-10-25, 12 records): `last_noted`
#: and `last_exchange` are json-null on 12 of 12; `last_seen` is a 10-character
#: DATE with four distinct values, one of which holds six records; `first_met`
#: has three; `familiarity_at` and `warmth_at` hold ONE identical value across
#: every record, because `people.nightly` calls `familiarity_step` and
#: `warmth_step` unconditionally for every record on every pass
#: (`mind/src/mind/people.py:861-862`, assigning at `:468` and `:501`;
#: blob `537c165a`) -- they are sweep
#: stamps and carry nothing about a person. `last_seen` advances only inside
#: `if key in seen` (`mind/src/mind/people.py:859-860`), which is why it
#: alone means
#: anything.
#:
#: So: `last_seen` descending, ties broken on `_seq` descending and then on the
#: slug, which is stable and unique. The tie-break is not cosmetic -- ten of
#: the twelve live records sit in ties, so without it the drop at the bound
#: would be arbitrary between runs.
def _known_people_key(item: tuple[str, Mapping[str, Any]]) -> tuple[str, int, str]:
    slug, record = item
    seen = record.get("last_seen")
    seq = record.get("_seq")
    return (str(seen) if isinstance(seen, str) else "",
            int(seq) if isinstance(seq, int) else 0,
            slug)


#: THE SENTENCE HAS ONE OWNER. It was written twice -- once for the full list
#: and once inside the budget loop -- which is two copies of the instruction
#: that has to stay identical, and the kind of pair that drifts on the edit
#: nobody makes to both.
def _known_people_text(names: Sequence[str]) -> str:
    return ("## People I know\n"
            + ", ".join(names) + ".\n"
            #: BRIEF 775: the general sentence (machine-heard, a word that
            #: sounds alike) is the prefix's own, `mind.common.MISHEARD_WORD_LINE`,
            #: said once whether or not anyone is known; this keeps the names.
            + "A word that sounds like "
            + "one of these names is probably that name, especially in a short "
            + "turn: \"who's on\" for \"who's Don\". Not everyone here is in "
            + "the room; the room model below says who is.")


def render_known_people(people: Mapping[str, Any] | None, *,
                        limit: int = KNOWN_PEOPLE_MAX,
                        budget: int | None = KNOWN_PEOPLE_BUDGET_TOKENS,
                        count_tokens: TokenCounter = approx_tokens) -> str:
    """The people the robot knows, for a transcript it knows is machine-heard.

    `people` is `state.mind.people`'s own `people` member: a dict keyed by
    slug, each value a record carrying `display`. Anything else -- a missing
    row, an empty dict, a payload of the wrong shape -- renders as the empty
    string, because **an empty block is absent and not a heading**: a heading
    over no names tells the model there is a list and that it is empty, which
    is a worse thing to say than nothing.
    """
    if not isinstance(people, Mapping) or not people:
        return ""
    #: BRIEF 402 (3): THE BACKSTOP. A record keyed by a stranger's handle, or
    #: displaying one, is not a person the robot knows (Ryan, 2026-11-08: "I don't
    #: think we should include 'anon cda8c2'"). The nightly no longer mints them
    #: and retires the ones it did; this refusal is for a store that has not had
    #: that nightly yet, so a hash never reaches the prelude.
    records = [(str(slug), rec) for slug, rec in people.items()
               if isinstance(rec, Mapping)
               and not is_stranger_key(slug) and not is_stranger_key(rec.get("display"))]
    if not records:
        return ""
    records.sort(key=_known_people_key, reverse=True)
    names: list[str] = []
    for slug, record in records[:max(0, limit)]:
        display = record.get("display")
        name = str(display).strip() if isinstance(display, str) else ""
        #: THE SLUG IS THE FALLBACK AND NOT A SKIP. A record with no `display`
        #: is still someone the robot knows, and the slug is derived from the
        #: name it was first told -- 12 of 12 carry `display` on the live store
        #: today, so this is the untested branch and is recorded as one.
        name = name or slug
        #: BRIEF 567: a person he named and no face carries how he spoke of
        #: them, in his words, and nothing about being seen or in the room.
        relation = record.get("relation") if record.get("faceless") else None
        if isinstance(relation, str) and " ".join(relation.split()):
            name = f'{name} ("{" ".join(relation.split()[:KNOWN_RELATION_WORDS])}")'
        names.append(name)
    #: The budget is a CEILING ON THE BLOCK, paid by dropping names from the
    #: END -- the oldest-seen -- and never by cutting the sentence, which is
    #: the part that does the work. A truncated instruction is worse than a
    #: shorter list, so the sentence is built ONCE, by `_known_people_text`,
    #: and only the list it wraps gets shorter.
    while len(names) > 1:
        body = _known_people_text(names)
        if budget is None or count_tokens(body) <= budget:
            return body
        names.pop()
    #: **THE LAST NAME AND THE SENTENCE ARE THE FLOOR, NOT A STEP ON THE WAY
    #: TO NOTHING.** The loop above stops at one name rather than popping it:
    #: a budget too small to hold the sentence plus one name is a budget that
    #: is wrong, and the honest reading of it is "this block costs more than
    #: you budgeted" -- not an empty string, which reads downstream as "the
    #: robot knows nobody" and is indistinguishable from an empty store. The
    #: block is returned over budget and `fit_tail`'s equivalent never sees
    #: it, because the prefix is not the tail; the cost shows up in the
    #: aligner's own count, which is where a prefix's cost belongs.
    #: This module has no logger and does not acquire one to say it: the
    #: condition is pinned instead, by
    #: `test_the_default_budget_can_hold_the_sentence_and_one_name`, which
    #: fails on the exact mistake that produced the 60 above rather than
    #: leaving a warning for someone to read in a log.
    return _known_people_text(names)


# ------------------------------------------------------------ On my mind (404)
#: **BRIEF 404: WHAT IS ON ITS MIND REACHES THE PROMPT.** Ryan, 2026-11-08:
#: "does the robot not have any of it's curiosities or things that are on it's
#: mind in the prompt?" Before this block the live turn saw the one focus goal
#: (Self, §6 line 11) and nothing else of the wanting ledgers: preoccupations
#: reached only the inner brief's `ON MY MIND`, curiosities reached no line at
#: all (§6 line 12 never got its writer) and the intentions ledger reached
#: nothing a turn reads.
#:
#: It is PREFIX, beside "People I know" and for that block's reason: a tail
#: block is re-prefilled on every turn, and these rows change a few times a
#: day. It is rebuilt with the prelude (boot, the 04:00 boundary) and re-sealed
#: off-turn at most once per `ON_MY_MIND_RESEAL_MIN_S` when the mind writes a
#: new one (`context/mind_reseal.py`).
#:
#: **A PAYLOAD OF STORE ROWS IN, TEXT OUT**, the rule `render_known_people`
#: states: no `mind` READER is called (the reads are `prelude.on_my_mind_rows`).
#: The arm vocabulary is imported from `mind.residents`, as this module already
#: imports `mind.people.is_stranger_key`; the preoccupation numbers below are
#: DELIBERATE DUPLICATES held equal to the faculty's own by
#: `tests/rules/test_404_what_is_on_its_mind_reaches_the_prompt.py`.
ON_MY_MIND_HEADER = "## On my mind"
PREOCCUPATION_STATE_KEY = "mind.preoccupation"
INTENTIONS_STATE_KEY = "mind.intentions"
#: BRIEF 943 (d): the goals' standing row (`goals.STANDING_STATE`).
GOALS_STATE_KEY = "mind.standing.goals"
CURIOSITY_KEY_PREFIX = "curiosity."
#: `mind.preoccupation.HALF_LIFE_S`, `ALIVE_AT` and `MAX_ALIVE`.
PREOCCUPATION_HALF_LIFE_S = 86400.0
PREOCCUPATION_ALIVE_AT = 0.25
ON_MY_MIND_PREOCCUPATIONS = 3
ON_MY_MIND_CURIOSITIES = 3
#: **BRIEF 412: THE ORDER IS THE LEDGER'S OWN STABLE KEYS, NEVER A FLOAT.** The
#: section is inside the sealed prefix, so every byte that moves costs the
#: warm's re-prefill (turn-latency invariant 3; about 11.8k tokens on gx10-1).
#: A preoccupation is ordered by its strength BUCKET and then its id, so a
#: strength drifting by decay inside a bucket reorders nothing and one that
#: crosses a bucket is a change. The buckets are the decayed strength's floors:
#: at or above 0.5 (inside a day of its last reinforcement at the faculty's
#: one-day half-life), then down to `PREOCCUPATION_ALIVE_AT`, below which it is
#: not carried at all. No strength, age or score is ever rendered.
PREOCCUPATION_BUCKETS = (0.5, PREOCCUPATION_ALIVE_AT)
#: A curiosity is ordered by its budget class (`residents.curiosity_budget`,
#: the ONE reader) and then its key: the questions first, the robot's own
#: musings next, an ephemeral last. Before 412 it was newest-first, so every
#: musing loom or reverie minted (gx10-1, 2026-11-08: one every 15 to 30 min)
#: took the musing slot from the one in the seal and re-sealed the prefix.
CURIOSITY_CLASS_ORDER = (
    _residents.BUDGET_DURABLE, _residents.BUDGET_REFLECTIVE, _residents.BUDGET_EPHEMERAL)
#: One item's ceiling, in characters, cut on a word. A curiosity's question
#: may run to 2,000 characters on its row (`residents.arm_curiosity`); the
#: preoccupation writer already bounds a concern at 160 (`CONCERN_CHARS`).
ON_MY_MIND_ITEM_CHARS = 160
#: **MEASURED, AND THE BRIEF'S "ABOUT 150" DID NOT HOLD THE LIVE MIND.** The
#: section rendered from gx10-1's own rows (read-only, 2026-11-08 05:51Z: two
#: concerns, one musing and two questions, the focus goal's line, no
#: perceivable intention) is **259 by `approx_tokens`, 234 by Gemma 4's
#: `/tokenize`**, 1,077 characters; the live-shaped fixture of the 404 test
#: (the same rows plus one intention) is 288. A ceiling of 150 would have
#: dropped every question -- the part Ryan asked about -- so the ceiling is the
#: live-shaped figure with headroom; the floor (the instruction plus one item)
#: is 81, so it can never empty the block. BRIEF 454: the instruction grew
#: by 33 (48 -> 81 by `approx_tokens`) to say a question or a goal may be
#: raised under the Self hint, so the ceiling grew by the same 32 and the
#: live-shaped fixture (321 with it) keeps its items; the floor is now 114.
#: BRIEF 641 (1): the asked clause (`ON_MY_MIND_ASKED`) is 53 more by
#: `approx_tokens` (127 -> 180), so the ceiling grows by the same 53 (454's
#: rule): the live-shaped fixture keeps its items, and the floor is 167.
ON_MY_MIND_BUDGET_TOKENS = 352 + 53
#: The open statuses, `mind.curiosity.OPEN_STATUSES`.
_CURIOSITY_OPEN = ("open", "pursuing")
#: A preoccupation's arm IS the preoccupation (printed above it, once), and a
#: glance is novelty the room block already shows, so neither is carried as a
#: question. The arm class is `mind.residents`' ONE vocabulary (`curiosity_budget`,
#: `curiosity_kind`, brief 295), imported and never spelled here --
#: `test_289`'s census of second copies holds this file to it.
#: The robot's own musings (loom, reverie). **AT MOST ONE** of them is
#: carried: the two faculties write several phrasings of one thought (gx10-1,
#: 2026-11-08 05:40Z: 7 open, 6 of them about one exchange of the 7th, word
#: overlap 0.46 to 0.56 between them against 0.43 between two unrelated
#: questions -- so no overlap figure separates them), and three of them would
#: fill the slots meant for what it is wondering about.
ON_MY_MIND_REFLECTIVE = 1
#: Two items saying one thing take one slot. Content words of four letters or
#: more, containment at 0.6 -- `mind.curiosity`'s own near-duplicate figure.
_NEAR_DUP_CONTAINMENT = 0.6
_STOP = frozenset(
    "that this what with from have were been they them their there which when "
    "where would could should about into than then your mine just also very "
    "only over such some more most other".split())

#: THE STANDING INSTRUCTION, WRITTEN ONCE (brief 404 (1)). Speech stays the
#: agenda's and the social decider's; the inner voice proposes no action
#: (decision 125's line), so an intention here is a reminder, never a cue.
#: BRIEF 454 (3): a question or a goal here may be brought up under the Self
#: line's hint (`mind.reach_out.SUFFIX`), once and briefly; otherwise it waits.
#: **BRIEF 502 (2): BACKGROUND, NOT A THING TO SAY.** Decision 189 ("got
#: fixated on one topic (magic card sleeves) and kept bringing it up"): 500's
#: step 0 found four replies steered onto the sleeves by this block. It now
#: says first that a reply answers what he said, and that one of these comes
#: in only where it bears on his turn.
#: **BRIEF 633 (1), planning's ruling on the hold: THE LIVELY EXCEPTION IS
#: SEALED, ONCE, IN THE SAME SENTENCE AS THE RULE** (and in AGENTS.md's "one
#: plain sentence" line): two disagreeing instructions, a sealed rule and a
#: tail clause saying the opposite, moved nothing. The tail's mood line now only
#: states the fact (`mind.engagement.TALK_CLAUSES`), so the head is the same
#: bytes in every state of the talk.
#: **BRIEF 709 (1): THE EXCEPTION IS EXACTLY ONE SENTENCE.** 633's "after
#: answering" read as leave to go on, at any length (his ordinary replies ran
#: as long as his lively ones after 693); the lively exception is now one
#: sentence after the answer and nothing after it, the wording planning took
#: from `bench/709/` (candidate B), sealed once at this landing.
#: **BRIEF 641 (1), decision 241: HIS ASKING IS HIS TURN BEARING ON THESE.**
#: Asked "what's on your mind?" the robot deflected, because nothing here
#: excepted his asking; the clause after the first sentence (`ON_MY_MIND_ASKED`)
#: is that exception, a one-time change to the sealed text.
ON_MY_MIND_ASKED = (
    "When he asks me directly what I am thinking, what is on my mind, what I "
    "have been up to or whether I have anything to talk about, that IS his turn "
    "bearing on these, and I answer from them.")
ON_MY_MIND_INSTRUCTION = (
    "This is background, not something to say: my reply answers what he just "
    "said, and I bring one of these in only where it bears on his turn, or, "
    "when my mood line says the talk is lively, in exactly one sentence after "
    "answering, where it touches what he just said, and nothing after it. "
    + ON_MY_MIND_ASKED + " An "
    "intention here reminds me what I meant to do; it is not permission to do "
    "it now. A question or goal here I may raise once, briefly, when my Self "
    "line shows \"a good moment to share/ask if it fits\"; otherwise it waits. "
    "A question with a live opportunity -- the thing it is about just came "
    "into view -- may be looked at or asked."
)

#: **BRIEF 502 (1): WHAT IT HAS LATELY SAID KEEPS AN ITEM OUT OF THE SEAL.**
#: The payload key `prelude.on_my_mind_rows` puts the conversation's lines
#: under (`mind.subject.lines_of`, the reading 500's gate prices offers with).
#: An item whose subject they press on (`mind.subject.pressure_on` at or over
#: `ON_MY_MIND_HELD_AT`: the robot spoke on it and he has not raised it) is
#: HELD: left out of the sealed section, which reaches every reply, and kept
#: on the prelude (`Prelude.on_my_mind_held`) for the tail to give a turn of
#: his that is on it (`render_on_my_mind_on_turn`). A quarter of a fresh
#: line's `W_SUBJECT`: about 8 h of a line he ignored, 1 h of one he answered.
SUBJECT_LINES_KEY = "_subject.lines"
#: BRIEF 504: the payload key the store's lexicon (`mind.subject.lexicon`)
#: is put under, for the one matcher's distinctive words and aliases.
SUBJECT_LEXICON_KEY = "_subject.lexicon"
ON_MY_MIND_HELD_AT = _subject.W_SUBJECT / 4.0
#: The tail's own section, given a turn of his on a held item's subject.
ON_MY_MIND_ON_TURN_HEADER = "## On my mind, on what he just said"
ON_MY_MIND_ON_TURN_INSTRUCTION = (
    "Background as above: I bring this in only where it bears on what he said.")


def on_my_mind_resolutions(rows: Any) -> dict[str, int]:
    """BRIEF 449 (4): the curiosities resolved, pursued apart from nightly.

    `resolved_pursued` is a row closed by a route with its source (looked,
    searched, observed or asked: `mind.curiosity.RESOLVE_ROUTES`), and
    `resolved_nightly` one the night's integrator closed (`resolve_via:
    nightly`). Counts for `/health.prelude.on_my_mind`, never rendered."""
    out = {"resolved_pursued": 0, "resolved_nightly": 0}
    if not isinstance(rows, Mapping):
        return out
    from mind.curiosity import resolutions

    return resolutions([(str(k), r) for k, r in rows.items() if isinstance(r, Mapping)])


def _clip_item(text: str, chars: int = ON_MY_MIND_ITEM_CHARS) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= chars:
        return text
    cut = text[:chars].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "…"


def _content_words(text: str) -> set[str]:
    words = "".join(c.lower() if c.isalnum() else " " for c in text).split()
    return {w for w in words if len(w) >= 4 and w not in _STOP}


def _near_dup(text: str, kept: Sequence[str]) -> bool:
    mine = _content_words(text)
    if not mine:
        return False
    for other in kept:
        theirs = _content_words(other)
        if not theirs:
            continue
        if len(mine & theirs) / min(len(mine), len(theirs)) >= _NEAR_DUP_CONTAINMENT:
            return True
    return False


def preoccupation_bucket(decayed: float) -> int | None:
    """BRIEF 412: the bucket a decayed strength sits in (0 strongest), or None
    when it is below `PREOCCUPATION_ALIVE_AT` and is not carried."""
    for index, floor in enumerate(PREOCCUPATION_BUCKETS):
        if decayed >= floor:
            return index
    return None


def _wording(key: str, text: str, wording: Mapping[str, str] | None) -> str:
    """BRIEF 412: the sealed wording of an item whose key the seal carries.

    The preoccupation faculty re-words a concern every time it reinforces it
    (gx10-1, 2026-11-08: po-1a1ba4349ff reinforced every 30 min from 08:25Z,
    eleven phrasings of "the doze-cycle question remains unresolved"), and a
    reworded item under the same key is the same item. The sealed wording
    stands until the item leaves, or until the prelude is built fresh (boot,
    the 04:00 boundary)."""
    if key and wording:
        kept = wording.get(key)
        if isinstance(kept, str) and kept:
            return kept
    return text


class _Sieve:
    """BRIEF 502 (1): subject pressure and one place per subject.

    `admit` is asked of each item in the section's own order, after that
    list's other tests. An item whose subject the conversation's lines press
    on (`ON_MY_MIND_HELD_AT`) is HELD (one per subject) and not admitted; an
    item on the subject of one already admitted -- BRIEF 504: by THE ONE
    MATCHER, `mind.subject.match_words` with the store's lexicon -- is not
    admitted either, so three items on one subject take one place and the
    next subject gets the next; each such join is on `grouped` with its
    words. Pure.
    """

    def __init__(self, payload: Mapping[str, Any] | None, now: float) -> None:
        lines = payload.get(SUBJECT_LINES_KEY) if isinstance(payload, Mapping) else None
        self.lines: list[Mapping[str, Any]] = (
            [ln for ln in lines if isinstance(ln, Mapping)]
            if isinstance(lines, Sequence) and not isinstance(lines, str) else [])
        self.now = now
        self.lexicon = _subject.as_lexicon(
            payload.get(SUBJECT_LEXICON_KEY) if isinstance(payload, Mapping) else None)
        self.taken: list[tuple[str, frozenset[str]]] = []
        self.held: list[tuple[str, str]] = []
        self._held_words: list[frozenset[str]] = []
        #: BRIEF 504: `{key, with, words, via}` of each item left out because
        #: it is on the subject of one already carried (or held).
        self.grouped: list[dict[str, Any]] = []

    def _pressed(self, words: frozenset[str]) -> bool:
        if not self.lines or not words:
            return False
        pressure, _ = _subject.pressure_on(self.lines, words, now=self.now,
                                           lexicon=self.lexicon)
        return pressure >= ON_MY_MIND_HELD_AT

    def _joins(self, words: frozenset[str], others: Sequence[frozenset[str]]) -> Any:
        return next((m for w in others
                     if (m := _subject.match_words(words, w, self.lexicon))), None)

    def admit(self, key: str, text: str) -> bool:
        words = _subject.words(text)
        if self._pressed(words):
            if self._joins(words, self._held_words) is None:
                self.held.append((key, text))
                self._held_words.append(words)
            return False
        for other, theirs in self.taken:
            found = _subject.match_words(words, theirs, self.lexicon) if words else None
            if found:
                self.grouped.append({"key": key, "with": other, **found.record()})
                return False
        if words:
            self.taken.append((key, words))
        return True


def _preoccupation_picks(row: Any, now: float, limit: int,
                         wording: Mapping[str, str] | None,
                         sieve: _Sieve | None = None) -> list[tuple[str, str, str]]:
    """(id, the row's text, the text carried), bucket then id; with a
    `sieve` (brief 502), only the items it admits, up to `limit`."""
    concerns = row.get("concerns") if isinstance(row, Mapping) else None
    if not isinstance(concerns, Sequence) or isinstance(concerns, str):
        return []
    live: list[tuple[int, str, str, str]] = []
    for concern in concerns:
        if not isinstance(concern, Mapping):
            continue
        text = _text(concern.get("concern"))
        try:
            strength = float(concern.get("strength") or 0.0)
            last = float(concern.get("last") if concern.get("last") is not None else now)
        except (TypeError, ValueError):
            continue
        decayed = strength * 0.5 ** (max(0.0, now - last) / PREOCCUPATION_HALF_LIFE_S)
        bucket = preoccupation_bucket(decayed)
        if text and bucket is not None:
            ident = str(concern.get("id") or "")
            live.append((bucket, ident or text, text, _wording(ident, text, wording)))
    live.sort(key=lambda item: (item[0], item[1]))
    if sieve is None:
        return [(ident, text, used) for _, ident, text, used in live[:max(0, limit)]]
    out: list[tuple[str, str, str]] = []
    for _, ident, text, used in live:
        if len(out) >= max(0, limit):
            break
        if sieve.admit(ident, used):
            out.append((ident, text, used))
    return out


def on_my_mind_preoccupations(row: Any, now: float,
                              limit: int = ON_MY_MIND_PREOCCUPATIONS, *,
                              wording: Mapping[str, str] | None = None) -> list[str]:
    """`preoccupation.alive`'s membership (decayed strength >= 0.25) in 412's
    order: the strength bucket, then the concern's id."""
    return [used for _, _, used in _preoccupation_picks(row, now, limit, wording)]


def _curiosity_stamp(row: Mapping[str, Any]) -> float:
    for field in ("first_seen", "created_at", "last_seen"):
        stamp = as_epoch(row.get(field))
        if stamp is not None:
            return stamp
    return as_epoch(row.get("last_touched_ts")) or 0.0


_GLANCE = object()


def _arm_kind(key: str, row: Mapping[str, Any]) -> Any:
    """`_GLANCE`, the faculty arm's kind, or None for a question (or an
    ephemeral). Through `mind.residents`' ONE budget reader,
    `curiosity_budget`, then the row's `kind`, the faculty prefix only for a
    row written before the field existed."""
    budget = _residents.curiosity_budget(key, row)
    if budget == _residents.BUDGET_GLANCE:
        return _GLANCE
    if budget != _residents.BUDGET_REFLECTIVE:
        return None
    kind, source = _residents.curiosity_kind(row)
    if source == _residents.KIND_FROM_FIELD:
        return kind
    body = key[len(CURIOSITY_KEY_PREFIX):] if key.startswith(CURIOSITY_KEY_PREFIX) else key
    for faculty, prefix in zip(_residents.FACULTY_KINDS, _residents.FACULTY_PREFIXES,
                               strict=True):
        if body.startswith(prefix):
            return faculty
    return None


def _curiosity_class(key: str, row: Mapping[str, Any]) -> int:
    budget = _residents.curiosity_budget(key, row)
    try:
        return CURIOSITY_CLASS_ORDER.index(budget)
    except ValueError:
        return len(CURIOSITY_CLASS_ORDER)


def on_my_mind_curiosities(rows: Any, now: float, *, avoid: Sequence[str] = (),
                           limit: int = ON_MY_MIND_CURIOSITIES,
                           wording: Mapping[str, str] | None = None) -> list[str]:
    """Open curiosities as the question itself, in 412's order (budget class,
    then key), at most one of the robot's own musings, and a near-duplicate of
    one already kept skipped."""
    return [used for _, _, used in _curiosity_picks(rows, now, avoid, limit, wording)]


def _curiosity_picks(rows: Any, now: float, avoid: Sequence[str], limit: int,
                     wording: Mapping[str, str] | None,
                     sieve: _Sieve | None = None) -> list[tuple[str, str, str]]:
    """(key, the row's question, the question carried); with a `sieve`
    (brief 502), only the items it admits."""
    if not isinstance(rows, Mapping):
        return []
    picked: list[tuple[int, str, str, bool, str]] = []
    for key, row in rows.items():
        if not isinstance(row, Mapping):
            continue
        if str(row.get("status") or "open") not in _CURIOSITY_OPEN:
            continue
        arm = _arm_kind(str(key), row)
        if arm is _GLANCE or arm == _residents.KIND_PREOCCUPATION:
            continue
        if row.get("retracted_by") is not None:
            continue
        #: BRIEF 408: an activity mint of a refused shape (a description, or
        #: 277's object template on a doing) is never carried, whether or not
        #: the retraction sweep has archived it yet.
        if _is_refused_mint(row):
            continue
        expires = as_epoch(row.get("expires_at"))
        if expires is not None and expires <= now:
            continue
        question = _text(row.get("question"))
        if not question:
            continue
        reflective = arm in (_residents.KIND_LOOM, _residents.KIND_REVERIE)
        picked.append((_curiosity_class(str(key), row), str(key), question, reflective,
                       _wording(str(key), question, wording)))
    picked.sort(key=lambda item: (item[0], item[1]))
    out: list[tuple[str, str, str]] = []
    musings = 0
    for _, key, question, reflective, used in picked:
        if len(out) >= limit:
            break
        if reflective and musings >= ON_MY_MIND_REFLECTIVE:
            continue
        if _near_dup(used, [*avoid, *(u for _, _, u in out)]):
            continue
        if sieve is not None and not sieve.admit(key, used):
            continue
        musings += 1 if reflective else 0
        out.append((key, question, used))
    return out


def on_my_mind_goal(row: Any) -> str:
    """The focus goal's line as its writer rendered it (`goals.goal_line`).

    BRIEF 480 (2): without the placeholder step a pre-480 row stored."""
    return _goals.bare_line(_text(row.get("goal_line"))) if isinstance(row, Mapping) else ""


def _trigger_text(trigger: Mapping[str, Any]) -> str:
    terms = [_text(t) for t in (*(trigger.get("classes") or ()), *(trigger.get("verbs") or ()))
             if isinstance(t, str) and _text(t)]
    if not terms:
        return ""
    person = _text(trigger.get("person"))
    who = f" with {person[:1].upper() + person[1:]}" if person else ""
    return f"when I notice {' or '.join(terms)}{who}"


def on_my_mind_intentions(row: Any, now: float) -> list[str]:
    """Open intentions whose trigger perception can see, as "when X, Y".

    Perceivable is a trigger that names something to see or hear -- a class
    or a verb. A promoted durable intent carries neither (`intentions.
    promote_durable`), so it has nothing to notice and is the Self block's
    "Holding an intent" line, not this one.
    """
    rows = row.get("intentions") if isinstance(row, Mapping) else None
    if not isinstance(rows, Sequence) or isinstance(rows, str):
        return []
    out: list[str] = []
    for item in rows:
        if not isinstance(item, Mapping) or item.get("status") != "open":
            continue
        #: BRIEF 513: a task is carried here while it is due, and only then.
        if _intentions.is_task(item):
            line = _intentions.task_line(item, now=now)
            if line:
                out.append(line)
            continue
        trigger = item.get("trigger") if isinstance(item.get("trigger"), Mapping) else {}
        expires = as_epoch(trigger.get("expires_ts"))
        if expires is not None and expires <= now:
            continue
        when = _trigger_text(trigger)
        do = _text(item.get("do"))
        if when and do:
            out.append(f"{when}, {do[:1].lower() + do[1:]}")
    return out


def _on_my_mind_text(preoccupations: Sequence[str], curiosities: Sequence[str],
                     goal: str, intentions: Sequence[str]) -> str:
    lines = [ON_MY_MIND_HEADER]
    if preoccupations:
        lines.append("Still on my mind:")
        lines += [f"- {_clip_item(p)}" for p in preoccupations]
    if curiosities:
        lines.append("Questions I am holding:")
        lines += [f"- {_clip_item(q)}" for q in curiosities]
    if goal:
        #: Whole, never clipped: the Self block drops its own copy only when
        #: this exact line is in the seal (`self_block._goal`, one owner).
        lines.append(goal)
    if intentions:
        lines.append("Meant to:")
        lines += [f"- {_clip_item(i)}" for i in intentions]
    lines.append(ON_MY_MIND_INSTRUCTION)
    return "\n".join(lines)


def _sieved(payload: Mapping[str, Any], now: float,
            wording: Mapping[str, str] | None
            ) -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str]], _Sieve]:
    """BRIEF 502 (1): the preoccupations and curiosities the section carries
    -- through one `_Sieve`, preoccupations first -- and the sieve, whose
    `held` are the items left out under subject pressure."""
    sieve = _Sieve(payload, now)
    preocc = _preoccupation_picks(payload.get(PREOCCUPATION_STATE_KEY), now,
                                  ON_MY_MIND_PREOCCUPATIONS, wording, sieve)
    curious = _curiosity_picks(payload.get("curiosities"), now,
                               [used for _, _, used in preocc], ON_MY_MIND_CURIOSITIES,
                               wording, sieve)
    return preocc, curious, sieve


def on_my_mind_keyed(payload: Mapping[str, Any] | None, now: float, *,
                     wording: Mapping[str, str] | None = None
                     ) -> list[tuple[str, str, str]]:
    """BRIEF 412: every carried preoccupation and curiosity as (its ledger key,
    the row's text now, the text carried). The carried texts by key are what a
    re-seal hands the next render as `wording`. Never raises."""
    if not isinstance(payload, Mapping):
        return []
    preocc, curious, _ = _sieved(payload, now, wording)
    return [*preocc, *curious]


def on_my_mind_held(payload: Mapping[str, Any] | None, now: float, *,
                    wording: Mapping[str, str] | None = None
                    ) -> tuple[tuple[str, str], ...]:
    """BRIEF 502 (1): `(key, text)` of each item left out of the section
    because the robot has lately spoken on its subject and he has not raised
    it, one per subject. The tail's to give a turn of his on it. Never raises."""
    if not isinstance(payload, Mapping):
        return ()
    try:
        return tuple(_sieved(payload, now, wording)[2].held)
    except Exception:  # noqa: BLE001 - a held list never costs a prelude
        return ()


def on_my_mind_grouped(payload: Mapping[str, Any] | None, now: float, *,
                       wording: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
    """BRIEF 504: `{key, with, words, via}` of each item the section left out
    because the one matcher put it on the subject of one it carries. For the
    prelude's counts. Never raises."""
    if not isinstance(payload, Mapping):
        return []
    try:
        return list(_sieved(payload, now, wording)[2].grouped)
    except Exception:  # noqa: BLE001 - a record never costs a prelude
        return []


def on_my_mind_on_turn_matched(held: Sequence[tuple[str, str]] | None,
                               turn: str | None, *,
                               lexicon: Any = None) -> list[dict[str, Any]]:
    """BRIEF 508: `{key, words, via}` of each held item a turn of his is ON,
    by THE ONE MATCHER's turn mode (`mind.subject.turn_on` with the store's
    `lexicon`), in held order. Was: one shared content word. Pure."""
    if not held or not turn:
        return []
    out: list[dict[str, Any]] = []
    for key, text in held:
        found = _subject.turn_on(turn, text, lexicon=lexicon) if text else None
        if found:
            out.append({"key": key, **found.record()})
    return out


def render_on_my_mind_on_turn(held: Sequence[tuple[str, str]] | None,
                              turn: str | None, *, lexicon: Any = None) -> str:
    """BRIEF 502 (1) -> 508: the held items a turn of his is ON
    (`on_my_mind_on_turn_matched`), as a small tail section; "" when his turn
    is on none of them, so a reply on another subject is built without them.
    Pure."""
    on = {row["key"] for row in on_my_mind_on_turn_matched(held, turn, lexicon=lexicon)}
    items = [text for key, text in (held or ()) if key in on]
    if not items:
        return ""
    return "\n".join([ON_MY_MIND_ON_TURN_HEADER,
                      *(f"- {_clip_item(t)}" for t in items),
                      ON_MY_MIND_ON_TURN_INSTRUCTION])


def on_my_mind_items(payload: Mapping[str, Any] | None, now: float, *,
                     wording: Mapping[str, str] | None = None
                     ) -> tuple[list[str], list[str], str, list[str]]:
    """The four lists the block is made of, before the budget. Never raises."""
    if not isinstance(payload, Mapping):
        return [], [], "", []
    preocc, curious, _ = _sieved(payload, now, wording)
    preoccupations = [used for _, _, used in preocc]
    curiosities = [used for _, _, used in curious]
    #: **BRIEF 500 (3): THE FOCUS GOAL IS NOT SEALED HERE ANY MORE.** The
    #: sealed section reaches every turn, so its goal line (with the goal's
    #: next question for him) rode into replies on every other subject --
    #: step 0's sleeve question, in answers about his forehead and about
    #: boredom. The goal is the Self block's line alone (`self_block._goal`),
    #: given to a turn on its subject. `on_my_mind_goal` stays the reader.
    goal = ""
    intentions = on_my_mind_intentions(payload.get(INTENTIONS_STATE_KEY), now)
    return preoccupations, curiosities, goal, intentions


def on_my_mind_sealed_wording(payload: Mapping[str, Any] | None, now: float, block: str, *,
                              wording: Mapping[str, str] | None = None) -> dict[str, str]:
    """BRIEF 412: the texts by ledger key that `block` (the section as
    rendered, after its ceiling) actually carries -- what the NEXT re-seal is
    handed as `wording`. An item the ceiling dropped is not in it, so it comes
    back in its row's current words. Never raises."""
    try:
        lines = set((block or "").splitlines())
        return {key: used for key, _, used in on_my_mind_keyed(payload, now, wording=wording)
                if key and f"- {_clip_item(used)}" in lines}
    except Exception:  # noqa: BLE001 - a missing map costs one re-worded re-seal, no more
        return {}


#: BRIEF 412 (1): the reseal's diff line carries at most this many lines.
ON_MY_MIND_DIFF_LINES = 20


def on_my_mind_diff(before: str, after: str, *,
                    limit: int = ON_MY_MIND_DIFF_LINES) -> list[str]:
    """BRIEF 412 (1): the unified diff of two renderings of the section, no
    context and no file headers, bounded to `limit` lines (the last says how
    many more there were). Empty when they are equal."""
    import difflib

    lines = [line for line in difflib.unified_diff(
        (before or "").splitlines(), (after or "").splitlines(), lineterm="", n=0)
        if not line.startswith(("---", "+++"))]
    if len(lines) > limit:
        more = len(lines) - (limit - 1)
        lines = [*lines[:limit - 1], f"... {more} more line(s)"]
    return lines


def render_on_my_mind(payload: Mapping[str, Any] | None, *, now: float,
                      budget: int | None = ON_MY_MIND_BUDGET_TOKENS,
                      count_tokens: TokenCounter = approx_tokens,
                      wording: Mapping[str, str] | None = None) -> str:
    """`## On my mind`: what the robot is holding, for the sealed prefix.

    `payload` maps `mind.preoccupation`, `mind.goals` and `mind.intentions`
    to their rows' decoded json and `curiosities` to `{key: row}` for the
    `curiosity.*` rows. Up to three live preoccupations in the robot's own
    words, up to three open curiosities as the question itself, the focus goal
    with its next step, and the intentions whose trigger is perceivable; then
    the one standing instruction. **Nothing to hold renders as the empty
    string, never a heading over nothing.**

    The ceiling drops whole items from the end -- curiosities first, then
    intentions, then preoccupations, the goal last -- and never cuts the
    instruction; one item and the instruction are the floor, returned over
    budget rather than emptied (`render_known_people`'s reason).

    **BRIEF 412: NOTHING HERE TELLS THE TIME.** No age, score or timestamp is
    rendered; the order is the ledgers' stable keys (`PREOCCUPATION_BUCKETS`,
    `CURIOSITY_CLASS_ORDER`), and `wording` maps a key the seal already
    carries to the text it carries, so a re-worded item under the same key
    renders byte for byte as sealed. The same mind rendered at two times is
    the same text.
    """
    preoccupations, curiosities, goal, intentions = on_my_mind_items(payload, now,
                                                                     wording=wording)
    if not (preoccupations or curiosities or goal or intentions):
        return ""
    text = _on_my_mind_text(preoccupations, curiosities, goal, intentions)
    while budget is not None and count_tokens(text) > budget:
        remaining = len(preoccupations) + len(curiosities) + len(intentions) + (1 if goal else 0)
        if remaining <= 1:
            break
        if curiosities:
            curiosities = curiosities[:-1]
        elif intentions:
            intentions = intentions[:-1]
        elif len(preoccupations) > (0 if goal else 1):
            preoccupations = preoccupations[:-1]
        else:
            goal = ""
        text = _on_my_mind_text(preoccupations, curiosities, goal, intentions)
    return text


# ------------------------------------------------------------- topic pages

#: **TOPIC PAGES (topics-design-draft 3.7): THE INDEX, IN THE PREFIX.** One
#: section beside "People I know": each active page's gist (which starts with
#: its name), ORDERED BY PAGE ID -- a stable key, never a strength (412's
#: rule: an order that moves with a number re-seals the prefix) -- then one
#: line counting the rest, under its own ceiling. It tells the robot what it
#: could ask `recall_memory(about=)` for. Built where the prelude is built
#: fresh (boot, the 04:00 boundary); an off-turn re-seal carries the sealed
#: text through unchanged (`render_prelude(pages_index=)`), so a page born at
#: noon moves no seal: it reaches a turn on it through the tail instead.
PAGES_INDEX_HEADER = "## What I keep pages on"
PAGES_INDEX_NOTE = "recall_memory with about= reads any one of them."
PAGES_INDEX_BUDGET_TOKENS = 300
#: The tail section a turn ON a page gets: the page's `short` form, under the
#: budget rule (`render_page_on_turn`).
PAGE_ON_TURN_HEADER = "## What I know about {name}"
PAGE_MISSING_PREFIX = "Not known yet: "
#: BRIEF 923 (b): THE PAGE SECTION'S OWN ROOM. The section is paid for by
#: widening the tail's budget by its own cost (`assembly`), so it is sized
#: into this, never into what the tail has left: twice a card's short form
#: (`page_cards.SHORT_TOKENS` 120), which holds the short form whole by
#: construction with its header, its view and a related line or two. Live
#: 12-07 17:38Z to 12-09: sized into what the late tail left (876), the
#: section rode on 2 of 324 turns of his (7 of 119 on 12-07 before it).
PAGE_ON_TURN_ROOM_TOKENS = 240
#: BRIEF 923 (c): why a page his turn matched did not ride (`pages_matched`).
PAGE_NO_ROOM = "no_room"
PAGE_STALE_LIST = "stale_list"
PAGE_OWN_LINE = "own_line"
PAGE_NOT_SUBJECT = "not_subject"
PAGE_DECLINES: tuple[str, ...] = (PAGE_NO_ROOM, PAGE_STALE_LIST, PAGE_OWN_LINE,
                                  PAGE_NOT_SUBJECT)


def _page_live(page: Mapping[str, Any]) -> bool:
    return bool(isinstance(page, Mapping) and page.get("id") and not page.get("forgotten")
                and not page.get("merged_into"))


def _page_quiet(page: Mapping[str, Any]) -> bool:
    return str(page.get("status") or "active") == "faded"


def render_pages_index(pages: Sequence[Mapping[str, Any]] | None, *,
                       budget: int | None = PAGES_INDEX_BUDGET_TOKENS,
                       count_tokens: TokenCounter = approx_tokens) -> str:
    """The index section, or "" when no page is active (an empty block is
    absent, not a heading). Lines are added in id order while the whole stays
    inside `budget`; what is left over, and the quiet pages, are one count."""
    return pages_index(pages, budget=budget, count_tokens=count_tokens)[0]


def pages_index(pages: Sequence[Mapping[str, Any]] | None, *,
                budget: int | None = PAGES_INDEX_BUDGET_TOKENS,
                count_tokens: TokenCounter = approx_tokens) -> tuple[str, tuple[str, ...]]:
    """`render_pages_index`'s text and the ids of the pages it LISTS, in
    order: what a forgotten person is looked for in (544: a forget re-seals
    the index only when the sealed one names the person)."""
    from mind import page_cards as _cards

    live = sorted((p for p in (pages or ()) if _page_live(p)), key=lambda p: str(p["id"]))
    active = [p for p in live if not _page_quiet(p)]
    if not active:
        return "", ()
    quiet = len(live) - len(active)

    def text(shown: Sequence[str], left: int) -> str:
        more = left + quiet
        tail = [f"And {more} more that {'is' if more == 1 else 'are'} quiet or not "
                "listed here."] if more else []
        return "\n".join([PAGES_INDEX_HEADER, *shown, *tail, PAGES_INDEX_NOTE])

    lines = [f"- {_cards.gist_of(p)}" for p in active]
    shown: list[str] = []
    for line in lines:
        trial = [*shown, line]
        if budget is not None and count_tokens(text(trial, len(lines) - len(trial))) > budget:
            break
        shown = trial
    if not shown:
        return "", ()
    return (text(shown, len(lines) - len(shown)),
            tuple(str(p["id"]) for p in active[:len(shown)]))


def forget_on_turn(entries: Sequence[Mapping[str, Any]] | None,
                   forgotten: Iterable[str]) -> tuple[Mapping[str, Any], ...]:
    """544: the assembler's in-memory list less every page `people.forget`
    has tombstoned, at once and not at the next prelude build. Pure."""
    gone = {str(i) for i in forgotten}
    return tuple(e for e in (entries or ()) if str(e.get("id")) not in gone)


def pages_on_turn(pages: Sequence[Mapping[str, Any]] | None,
                  names: Mapping[str, Sequence[str]] | None = None
                  ) -> tuple[dict[str, Any], ...]:
    """What the assembler holds IN MEMORY for the turn, built off the turn
    with the prelude: for each live page (active or quiet: a quiet page is
    still handed to a turn on it) its id, the names it goes by, its gist and
    its `short` form. A page with no card yet has nothing to hand a turn."""
    from mind import page_cards as _cards

    out = []
    for page in sorted((p for p in (pages or ()) if _page_live(p)),
                       key=lambda p: str(p["id"])):
        short = page.get("short") if isinstance(page.get("short"), Mapping) else {}
        if not _cards.has_card(page) or not (short.get("summary") or short.get("known")):
            continue
        name = str(page.get("name") or page["id"])
        also = [str(n) for n in ((names or {}).get(str(page["id"])) or ()) if str(n).strip()]
        out.append({"id": str(page["id"]), "name": name,
                    "names": tuple(dict.fromkeys([name, *also])),
                    "gist": _cards.gist_of(page),
                    #: BRIEF 741 (2): the known lines re-cut at read
                    #: (`cut_short`, pure), so a card stored before the
                    #: standing was worded reads in its words now.
                    "short": {"summary": str(short.get("summary") or ""),
                              "known": _known_now(page, short),
                              "missing": str(short.get("missing") or "")},
                    "related": tuple(page.get("related_lines") or ()),
                    #: BRIEF 961 (b): the overheard section, each line under
                    #: its mark; rides last, in room left over.
                    "overheard": tuple(_cards.overheard_lines(page)),
                    #: BRIEF 866 (2): its TESTED view's line, or "".
                    "view": _position.ride_line(page),
                    #: BRIEF 867 (b): no tested view on a page that could
                    #: hold one (not refused: a page of facts about him or
                    #: told by him, or a speaker's label, never will).
                    "no_view": not _position.ride_line(page)
                    and not _position.refusal(page)})
    return tuple(out)


def _known_now(page: Mapping[str, Any], short: Mapping[str, Any]) -> tuple[str, ...]:
    """BRIEF 741: a page's short known lines as `cut_short` words them now;
    the stored ones when the page carries no known line to re-cut. Pure."""
    from mind import page_cards as _cards

    if any(isinstance(k, Mapping) for k in (page.get("known") or ())):
        try:
            return tuple(str(k) for k in _cards.cut_short(page).get("known") or ())
        except Exception:  # noqa: BLE001 - the stored lines still stand
            pass
    return tuple(str(k) for k in (short.get("known") or ()))


def match_page_on_turn(entries: Sequence[Mapping[str, Any]] | None, turn: str | None, *,
                       lexicon: Any = None, line: str = "") -> dict[str, Any] | None:
    """The ONE page a turn of his is on, by THE ONE MATCHER's turn mode
    (`mind.subject.turn_on`) against each name a page goes by; the page
    matched on the most words, the lower id on a tie. None when his turn is
    on no page. Pure: an in-memory list, no store read, no model call.

    BRIEF 733 (B): `line` is the robot's own line his turn answers (the
    `own_line` section), when it is carried. His turn is then on the
    exchange, and a page is his turn's only when the line is on it too: live
    12-02 15:11:36Z "I literally have no idea what you're talking about"
    answered a question about "designed for C" and was handed the page
    "Literally Wonderful pistachios quality" on "literally" alone."""
    best = next((m for m in matches_on_turn(entries, turn, lexicon=lexicon, line=line)
                 if not m.get("own_line_off")), None)
    return best


def matches_on_turn(entries: Sequence[Mapping[str, Any]] | None, turn: str | None, *,
                    lexicon: Any = None, line: str = "") -> list[dict[str, Any]]:
    """BRIEF 923 (c): EVERY page his turn matched, by the one matcher, in the
    order `match_page_on_turn` ranks them (most words, then the lower id);
    the first not marked `own_line_off` is the ONE page. A page matched on
    his words whose name the robot's own line (`line`) is not on carries
    `own_line_off` (733's rule refused it). Pure: the same calls the one
    page's match made, on the in-memory list."""
    if not entries or not turn:
        return []
    ranked: list[tuple[tuple[int, str], dict[str, Any]]] = []
    for entry in entries:
        off: dict[str, Any] | None = None
        for name in entry.get("names") or ():
            found = _subject.turn_on(turn, name, lexicon=lexicon)
            if not found:
                continue
            if line and not _subject.turn_on(line, name, lexicon=lexicon):
                if off is None:
                    off = {**entry, "matched": found.record(), "own_line_off": True}
                    off_key = (-len(found.words), str(entry.get("id")))
                continue
            ranked.append(((-len(found.words), str(entry.get("id"))),
                           {**entry, "matched": found.record()}))
            off = None
            break
        if off is not None:
            ranked.append((off_key, off))
    ranked.sort(key=lambda r: r[0])
    return [m for _k, m in ranked]


def stale_on_turn(written: Iterable[str], entries: Sequence[Mapping[str, Any]] | None,
                  turn: str | None, *, lexicon: Any = None) -> list[str]:
    """BRIEF 923 (c): the pages written since the in-memory list was built
    (`written`, page ids off the store's write hook, never a read) that the
    list does not hold and his turn is on by the id's own words: a page his
    turn matched that a stale list could not hand it. Pure."""
    held = {str(e.get("id")) for e in (entries or ())}
    out = []
    for raw in written:
        pid = str(raw)
        if not pid or pid in held or not turn:
            continue
        if _subject.turn_on(turn, pid.replace("-", " "), lexicon=lexicon):
            out.append(pid)
    return sorted(out)


def render_page_on_turn(entry: Mapping[str, Any] | None, *, room: int,
                        count_tokens: TokenCounter = approx_tokens) -> str:
    """THE BUDGET RULE (3.7). The section is sized BEFORE `fit_tail`, into the
    `room` the tail has left (its budget less every slot already in it). Into
    that go, EACH ONLY IF IT FITS WHOLE and in this order: the summary, the
    known lines one at a time, the missing line, then the related lines. The
    first that does not fit ends it, so they yield in reverse. Nothing already
    in the tail is cut for any of it, and with no room for the page's own
    first line, nothing is added -- never a header alone, never a related
    line without the page's own. Each line is the card's, verbatim. Pure."""
    if not isinstance(entry, Mapping) or room <= 0:
        return ""
    short = entry.get("short") if isinstance(entry.get("short"), Mapping) else {}
    own = [str(short.get("summary") or ""),
           *(f"- {k}" for k in (short.get("known") or ())),
           (PAGE_MISSING_PREFIX + str(short["missing"])) if short.get("missing") else ""]
    own = [line for line in own if line.strip()]
    parts = [*own, *(str(r) for r in (entry.get("related") or ()) if str(r).strip())]
    lines = [PAGE_ON_TURN_HEADER.format(name=entry.get("name") or entry.get("id"))]
    added = 0
    for part in parts:
        if count_tokens("\n".join([*lines, part])) > room:
            break
        lines.append(part)
        added += 1
    if not (added and own):
        return ""
    #: BRIEF 961 (b): what was only overheard rides LAST, after everything
    #: of the page's own that fit, only in the room left over, each line
    #: under its mark word for word; the first to yield.
    heard: list[str] = []
    if added == len(parts):
        for line in (str(x) for x in (entry.get("overheard") or ()) if str(x).strip()):
            item = f"- {line}"
            if count_tokens("\n".join([*lines, *heard, item])) > room:
                break
            heard.append(item)
    #: BRIEF 866 (2): a TESTED view rides beside the card, after the page's
    #: own lines that fit and before its related ones, with the instruction
    #: under the header. Chosen AFTER the card's lines, so it costs none of
    #: them: the caller widens the budget by what it adds (`view_cost`).
    view = str(entry.get("view") or "")
    if view:
        lines.insert(min(added, len(own)) + 1, view)
        lines.insert(1, _position.RIDE_INSTRUCTION)
    elif entry.get("no_view"):
        #: BRIEF 867 (b): a card with no tested view carries the no-view
        #: clause in the one instruction line, LAST, after the card's own
        #: lines that fit: chosen after them and paid by widening
        #: (`view_cost`), and the first to yield, so it displaces none.
        lines.append(_position.NO_VIEW_INSTRUCTION)
    return "\n".join([*lines, *heard])


def view_cost(with_view: str, count_tokens: TokenCounter = approx_tokens) -> int:
    """BRIEF 866: what a block's riding views and their instruction add to
    its count: the block against itself without them. Pure."""
    if not with_view:
        return 0
    plain = "\n".join(line for line in with_view.splitlines() if not is_view_line(line))
    return max(0, count_tokens(with_view) - (count_tokens(plain) if plain else 0))


def is_view_line(line: str) -> bool:
    """A riding view ("What I think: ...", bare or as a "- " item) or its
    instruction. Pure."""
    bare = str(line or "").strip()
    bare = bare[2:] if bare.startswith("- ") else bare
    return bare.startswith(_position.RIDE_PREFIX) or bare in _position.INSTRUCTIONS


class Carried(str):
    """BRIEF 877: a rendered block that carries the page ids of the views it
    holds, `views`, named where it was rendered (a warm item's `ViewLine`
    under its kept card), so `views_rode` names them by id and never matches
    a line back to a page by its words. It is the text in every other way;
    a join of it is plain text, so a join that keeps the views says so
    (`carrying`)."""

    views: tuple[str, ...] = ()

    def __new__(cls, text: str, views: Iterable[str] = ()) -> Carried:
        out = super().__new__(cls, text)
        out.views = tuple(dict.fromkeys(str(v) for v in views if v))
        return out

    def __reduce__(self) -> tuple[Any, ...]:
        return (Carried, (str(self), self.views))


def views_of(text: object) -> tuple[str, ...]:
    """BRIEF 877: the page ids a rendered text carries (`Carried.views`),
    or (). Pure."""
    return tuple(getattr(text, "views", ()) or ()) if isinstance(text, str) else ()


def carrying(text: str, views: Iterable[str]) -> str:
    """BRIEF 877: `text` carrying `views`, or plain when there are none. Pure."""
    views = tuple(views)
    return Carried(text, views) if text and views else text


def without_views(text: str) -> str:
    """BRIEF 877: the block with every riding view line taken out WHOLE, and
    its instruction with them (a line that said both keeps the no-view half).
    The way a view yields before any card or fact line is cut. Pure."""
    out = []
    for line in str(text or "").split("\n"):
        bare = line.strip()
        bare = bare[2:] if bare.startswith("- ") else bare
        if bare.startswith(_position.RIDE_PREFIX) or line == _position.RIDE_INSTRUCTION:
            continue
        out.append(_position.NO_VIEW_INSTRUCTION
                   if line == _position.BOTH_INSTRUCTION else line)
    return "\n".join(out)


def one_view_instruction(texts: Sequence[str]) -> list[str]:
    """BRIEF 866: the view instruction ONCE per prompt: every text after the
    first that carries it loses its line. BRIEF 867 (b): the one line that
    stays says what every text's line said (a view rides, a card rides with
    none, or both: `position.instruction_for`). Pure."""
    found = {x for text in texts for x in str(text or "").split("\n")
             if x in _position.INSTRUCTIONS}
    if not found:
        return list(texts)
    line = _position.instruction_for(
        view=bool(found & {_position.RIDE_INSTRUCTION, _position.BOTH_INSTRUCTION}),
        no_view=bool(found & {_position.NO_VIEW_INSTRUCTION, _position.BOTH_INSTRUCTION}))
    seen = False
    out = []
    for text in texts:
        parts = str(text or "").split("\n")
        if not any(x in _position.INSTRUCTIONS for x in parts):
            out.append(text)
            continue
        kept = []
        for x in parts:
            if x in _position.INSTRUCTIONS:
                if not seen:
                    kept.append(line)
                    seen = True
                continue
            kept.append(x)
        out.append("\n".join(kept))
    return out
