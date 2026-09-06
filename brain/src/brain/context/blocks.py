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
import math
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

DEFAULT_TZ = "America/Vancouver"
TAIL_BUDGET_TOKENS = 500

#: `docs/rules/brain-core.md` section 8, "Room model freshness":
#: ``ROOM_NOW_FRESH_S`` 360 s, port note "verbatim rule; re-derive 360". The
#: value is carried until perception exists to re-derive it against.
ROOM_FRESH_S = 360.0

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
ROOM_BUDGET_TOKENS = 110
SELF_BUDGET_TOKENS = 130

#: The roster is cut by entities before it is cut by words: five is what a
#: room the robot is standing in holds before the list stops being a room and
#: starts being a database.
ROOM_MAX_ENTITIES = 5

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


def ago(seconds: float | None) -> str:
    """"12 s ago", "4 min ago", "3 h ago". Coarse on purpose: a per-turn block
    that changes every second is a per-turn block that is never cached."""
    if seconds is None:
        return "at an unknown time"
    seconds = max(0.0, seconds)
    if seconds < 90:
        return f"{int(round(seconds))} s ago"
    if seconds < 5400:
        return f"{int(round(seconds / 60))} min ago"
    if seconds < 172_800:
        return f"{int(round(seconds / 3600))} h ago"
    return f"{int(round(seconds / 86_400))} days ago"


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
               count_tokens: TokenCounter) -> str:
    """`header` plus as many of `lines`, in order, as `budget` holds.

    Whole lines, from the end: the order the rules give is a priority order,
    so what falls off the bottom is what the rule ranked last.
    """
    body = [line for line in lines if line.strip()]
    if not body:
        return ""
    if budget is None:
        return header + "\n" + "\n".join(body)
    kept: list[str] = []
    for line in body:
        candidate = header + "\n" + "\n".join([*kept, line])
        if kept and count_tokens(candidate) > budget:
            break
        kept.append(line)
    if not kept:
        return ""
    return header + "\n" + "\n".join(kept)


# -- `## Room model (live)` --------------------------------------------------
ROOM_HEADER = "## Room model (live)"


def render_room(room: Mapping[str, Any] | None, entities: Sequence[Mapping[str, Any]] = (),
                *, now: float, fresh_s: float = ROOM_FRESH_S,
                budget: int | None = ROOM_BUDGET_TOKENS,
                count_tokens: TokenCounter = approx_tokens,
                max_entities: int = ROOM_MAX_ENTITIES) -> str:
    """The room the robot believes it is in, or the blind block.

    `docs/rules/brain-core.md` section 8, "Room model freshness":
    ``ROOM_NOW_FRESH_S`` 360 s, "blind -> whole body withheld". The reason is
    dated 2026-06-10 and is the whole of why the roster is not simply headed
    with a staleness note: "The 06-10 camera outage put a 21-min-old ghost
    roster in front of the model under a stale header."

    ``room`` is the `state.room_now` row's `json` -- the shape task 11 Part B
    froze in `docs/contracts/store.md` (`ts`, `camera_ok`, `people`,
    `unknowns`, and the optional `last_present_ts`, `gaze`, `names`) -- and
    ``entities`` are `entities` rows, which the contract names as the roster's
    home ("the roster the `Room model` block renders comes from `entities`").

    Blind means: no row at all, a payload that is not an object, no usable
    `ts`, a `ts` older than ``fresh_s``, or ``camera_ok`` false. In every one
    of those the body is withheld and the block says so, which is information
    the roster is not.

    Note the difference from the presence *gate*, which fails open on exactly
    these conditions (contract, "Staleness and the fail-open rule"): the gate
    admits the turn, and this block tells the model it cannot see. Failing
    open and speaking honestly are the same policy from two sides.
    """
    if not isinstance(room, Mapping):
        return ROOM_HEADER + "\nBlind: no room model has been written yet."
    seen = as_epoch(room.get("ts"))
    age = None if seen is None else max(0.0, now - seen)
    if not bool(room.get("camera_ok", False)):
        return (ROOM_HEADER + "\nBlind: the camera is not ok. The roster is "
                f"withheld (last observation {ago(age)}).")
    if age is None or age > fresh_s:
        return (ROOM_HEADER + f"\nBlind: the room model is stale ({ago(age)}, "
                f"the freshness window is {int(fresh_s)} s). The roster is withheld.")

    known = _count(room.get("people"))
    unknown = _count(room.get("unknowns"))
    occupancy = known + unknown
    head = f"Seen {ago(age)}. "
    if occupancy == 0:
        head += "The room is empty."
    else:
        head += f"{occupancy} " + ("person" if occupancy == 1 else "people")
        head += f" ({known} known, {unknown} unidentified)." if unknown else " in view."
    lines = [head]
    ordered = sorted(entities, key=_entity_sort_key(now))[:max_entities]
    lines += [_entity_line(e, now=now) for e in ordered]
    dropped = max(0, len(entities) - len(ordered))
    if dropped:
        lines.append(f"({dropped} more not listed.)")
    return _cap_lines(lines, ROOM_HEADER, budget, count_tokens)


def _count(value: Any) -> int:
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _entity_sort_key(now: float):
    def key(e: Mapping[str, Any]) -> tuple:
        seen = as_epoch(e.get("last_seen"))
        kind_rank = 0 if (e.get("kind") or "person") == "person" else 1
        return (kind_rank, -(seen or 0.0), str(e.get("label") or e.get("key") or ""))
    return key


def _entity_line(e: Mapping[str, Any], *, now: float) -> str:
    label = _text(e.get("label")) or str(e.get("key") or "someone")
    kind = e.get("kind") or "person"
    seen = as_epoch(e.get("last_seen"))
    parts = [f"- {label} ({kind})"]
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

#: `docs/rules/brain-core.md` section 8, "Self line order", verbatim:
#: "mood line, Stance, Needs, Body (soma, fresh <= 1500 s, knob-gated), Rest,
#: Overheard, taste line, concept line, Lately, Realign (<= 10 days), goal /
#: question, Holding an intent, With you". Each entry is (state key, label);
#: an empty label is a bare line (the mood, taste and concept lines are prose,
#: not fields). Order is priority order: `_cap_lines` drops from the end.
#: One key is not under `self.`: `state.rest` is the rest gate's own row,
#: frozen in `docs/contracts/store.md` (task 11 Part B) with `brain.turn.gates`
#: as its sole writer. The Self block reads it rather than keeping a second
#: copy, so what the robot says about being tired is what the gate decided.
#: `INTEGRATION_LINES` is appended, and is the only addition to the order.
SELF_LINES: tuple[tuple[str, str], ...] = (
    ("self.mood", ""),
    ("self.stance", "Stance"),
    ("self.needs", "Needs"),
    ("self.soma", "Body"),
    ("rest", "Rest"),
    ("self.overheard", "Overheard"),
    ("self.taste", ""),
    ("self.concept", ""),
    ("self.lately", "Lately"),
    ("self.realign", "Realign"),
    ("self.goal", "Wondering"),
    ("self.intent", "Holding an intent"),
    ("self.with_you", "With you"),
    *INTEGRATION_LINES,
)


def render_self(state: Mapping[str, Any], *, now: float,
                budget: int | None = SELF_BUDGET_TOKENS,
                count_tokens: TokenCounter = approx_tokens,
                soma_enabled: bool = True) -> str:
    """The thirteen conditional lines, in the rules' order, inside a budget.

    Plus, after them, one line per unreachable integration (task 12 Part D):
    ``state.integration.<name>`` rows whose `reachable` is false, each printing
    the sentence its own module wrote.

    ``state`` maps `state` keys (`self.mood`, `rest`, ...) to the decoded
    `json` of the row. A key that is missing, empty, or whose freshness rule
    fails contributes nothing -- an absent line is the rule, not a placeholder.

    Two lines carry their own rule rather than only their text:

    * ``Body`` is written only when `self.soma` was updated within
      ``SOMA_FRESH_S`` and the knob is on ("never speak a stale `degraded`
      through a dead soma-tick");
    * ``Realign`` is written only when the note is <= ``REALIGN_MAX_DAYS`` old.
    """
    lines: list[str] = []
    for key, label in SELF_LINES:
        value = state.get(key)
        if value is None:
            continue
        if key == "self.soma":
            if not soma_enabled:
                continue
            seen = as_epoch(_field(value, "ts", "updated_at", "last_seen"))
            if seen is None or now - seen > SOMA_FRESH_S:
                continue
        if key == "self.realign":
            seen = as_epoch(_field(value, "ts", "at", "updated_at"))
            if seen is None or (now - seen) > REALIGN_MAX_DAYS * 86_400:
                continue
        text = _self_line_text(key, value)
        if not text:
            continue
        lines.append(f"{label}: {text}" if label else text)
    named = {key for key, _ in SELF_LINES}
    for key in sorted(state):
        if key.startswith(INTEGRATION_PREFIX) and key not in named:
            text = _self_line_text(key, state[key])
            if text:
                lines.append(text)
    return _cap_lines(lines, SELF_HEADER, budget, count_tokens)


def _field(value: Any, *names: str) -> Any:
    if isinstance(value, Mapping):
        for name in names:
            if value.get(name) is not None:
                return value[name]
    return None


def _self_line_text(key: str, value: Any) -> str:
    """The one line a state row is worth.

    `self.rest` is the only one with a shape of its own: rest is "a continuous
    scalar with hysteresis, not an enum" (REWRITE-PLAN 6.1), so the line
    carries both the band the gate is in and the number it came from.
    """
    if key == "rest" and isinstance(value, Mapping):
        # `state.rest`: `w` wakefulness in [0, 1], `resting` the hysteresis-gated
        # flag, `depth` the derived depth. Rest is "a continuous scalar with
        # hysteresis, not an enum" (REWRITE-PLAN 6.1), so the line carries the
        # flag the gate acts on *and* the number it came from.
        w = value.get("w")
        resting = value.get("resting")
        band = "resting" if resting else ("awake" if resting is not None else "")
        if isinstance(w, (int, float)) and not isinstance(w, bool):
            return f"{band} (wakefulness {float(w):.2f})" if band else f"wakefulness {float(w):.2f}"
        return band or _text(value)
    if key.startswith(INTEGRATION_PREFIX):
        # Task 12 Part D. A reachable integration says nothing: the model has
        # its tools and does not need to be told they work. An unreachable one
        # says the sentence its own module wrote, which is what turns
        # `REWRITE-PLAN.md:497-498` into text -- "The model sees 'music control
        # unavailable' as a FACT, not an error." A row that has never been
        # probed (`reachable` absent) also says nothing: the brain does not
        # claim the music is down before it has looked.
        if not isinstance(value, Mapping) or value.get("reachable") is not False:
            return ""
        return _text(value.get("line")) or f"{_text(value.get('name')) or key} is unavailable"
    if key == "self.overheard" and isinstance(value, Sequence) and not isinstance(value, str):
        parts = [f'"{t}"' for t in (_text(v) for v in value) if t]
        return " / ".join(parts)
    return _text(value)


@dataclasses.dataclass
class TailBlock:
    """One slot of the volatile tail. Present even when empty, so the order
    is visible and a later slice fills it without moving anything."""

    name: str
    text: str = ""
    protected: bool = False  # trimmed only after every unprotected slot is gone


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


def render_tail(blocks: Sequence[TailBlock]) -> str:
    """The fitted tail as one user-message body; empty slots contribute
    nothing to the text but stay in the list."""
    return "\n\n".join(b.text.strip() for b in blocks if b.text.strip())
