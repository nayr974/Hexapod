"""The map's dots as stream events: one small event per row, as it is written.

BRIEF 649 SLICE 7, the plan's gap 7.11
(`docs/tasks/drafts/console-organism-refinement.md`, "The wires and the
dots"). A dot travelling a wire of the console's map is a claim that a message
passed between two stages. Until this slice the stream had no `mood` and no
`perception` producer, so World, Perceive and Feel moved from the difference
between two five-second polls, and an emotion played or a recall drew its dot
from its card's own read, up to two minutes late.

**THE PATTERN IS `noticed`'S (`events.noticed_tap`, brief 593), UNCHANGED.**
The subconscious writes one `ledger` row per entry and a `Store` APPEND hook
publishes the chip. The hook is told the row's `source`, the row is
`store.last_append`, this thread's own write, and the store fires hooks after
the statement has committed, outside its lock, logging and swallowing what one
raises. So no writer was edited and none can be failed by this. The hook runs
on the writer's own thread, once the row is in, and what it adds there is:

* `ledger_dots` is that hook's whole judgement. A row of a source nothing here
  reads costs ONE dict lookup. A row of the five sources below costs
  `last_append` (the row's own JSON decoded once, no `SELECT`) and a second
  lookup on its event.
* `mood_moved` is the `state` half, called from `events.store_tap`, which is
  already registered for `state` writes (the `integration` event). It reads
  `store.last_set`, the row the upsert itself returned: no read.

**PERCEPTION IS ANOTHER PROCESS, AND ITS ROWS ARE PUBLISHED WHERE THE BRAIN
TAKES THEM IN.** Perception writes through the brain's store socket
(`store/server.py`: "exactly one process with the file open for writing"), so
its `ledger` rows are `Store.append` calls in THIS process, on the socket's
own thread, and the same append hook sees them. Nothing was added to
perception.

**LABELS, COUNTS AND IDS ONLY.** Every payload is built key by key from the
row's closed words (`_label`: no whitespace, no longer than a word), its
counts, its flags and its ids. `DOT_KEYS` declares each event's keys and
`tests/contract/test_console_dots.py` refuses a payload that gains one or
carries a value that is not one of those four things. A row's words (a scene
event's `text`, a pass's `gist`, an act's `want`, a cause, a transcript) are
never read here at all, and a thinking pass's event says that it ended and
what triggered it, nothing else: nothing of a pass streams.

**SCOPE.** An event about one conversation's turn (`gate`, `recall`,
`expression`) carries the row's own session under `session`, which is where
`events.event_session` reads it, so the stream's server-side scope applies to
it as to a frame; one whose row names no session is not published at all,
rather than published to everybody. The rest (`perception`, `mood`, `pass`,
`act`) are about the brain and reach every stream, as `noticed` does.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from ..row_keys import (
    BODY_EMOTION_EVENT,
    BODY_SFX_EVENT,
    EVENT,
    PERSON_ENTER,
    PERSON_LEAVE,
    PERSON_REAPPEAR,
    SEV_EMITTED,
    SEV_EVENT,
)
from .social_views import (
    ACT_EVENT,
    GATE_KIND,
    GATE_SOURCE,
    INITIATE_EVENT,
    SOURCE,
    _label,
    _verdict,
)
from .world_views import GIST_CALL, PERCEPTION

# ---- the names, each held equal to its writer's by test ---------------------
#: `tests/contract/test_console_dots.py` holds every string below equal to the
#: constant of the module that writes it, or finds it spelled at the writer.

#: `turn/engine.py:_record_recall`: `{"event": "recall", ...}` on `gateway`.
RECALL_EVENT = "recall"
#: `mind_loop/inner_life.py`: `LEDGER_SOURCE`, `LEDGER_EVENT`. One row per
#: pass, and per pass refused or declined before it ran (no `run_id`).
PASS_SOURCE = "route"
PASS_EVENT = "mind.inner_life"
#: `mind/mood.py:LEDGER_SOURCE`, `mind_loop/exchange_appraisal.py:LEDGER_EVENT`.
MOOD_SOURCE = "mood"
EXCHANGE_EVENT = "mood.exchange"
#: `mind/mood.py`: the three words an appraisal lands as; `nothing` moves
#: nothing and is not a message.
LANDED_NOTHING = "nothing"

# ---- the stream's names ------------------------------------------------------
#: The two the contract's table has always declared and nothing produced, and
#: the five this slice adds. `events.EXTRA_EVENTS` carries the five.
PERCEPTION_DOT = "perception"
MOOD_DOT = "mood"
GATE_DOT = "gate"
PASS_DOT = "pass"
ACT_DOT = "act"
RECALL_DOT = "recall"
EXPRESSION_DOT = "expression"
NEW_EVENTS: tuple[str, ...] = (GATE_DOT, PASS_DOT, ACT_DOT, RECALL_DOT, EXPRESSION_DOT)
#: Every name a tap of this module publishes: what `hello.dots` tells a page,
#: so it can stop inferring a dot the moment the brain says it sends it.
DOT_EVENTS: tuple[str, ...] = (PERCEPTION_DOT, MOOD_DOT, *NEW_EVENTS)

#: THE KEYS EACH EVENT MAY CARRY, DECLARED. A payload is these and no others,
#: and every value is a label, a number, a flag or None. No key here names a
#: field that holds words (`text`, `gist`, `want`, `cause`, `why` as a
#: sentence): the one `why` below is a closed word of the code's.
DOT_KEYS: dict[str, frozenset[str]] = {
    PERCEPTION_DOT: frozenset({"id", "kind", "who", "named"}),
    MOOD_DOT: frozenset({"id", "kind", "emotion", "valence", "arousal", "landed", "strength",
                         "feeling"}),
    GATE_DOT: frozenset({"session", "id", "admit", "gate", "why"}),
    PASS_DOT: frozenset({"id", "trigger"}),
    ACT_DOT: frozenset({"id", "did", "kind", "rung", "delivered", "why"}),
    RECALL_DOT: frozenset({"session", "id", "run_id", "hits", "reason", "ms"}),
    EXPRESSION_DOT: frozenset({"session", "id", "run_id", "kind", "tag", "n"}),
}
#: The events about one conversation's turn: published under the row's own
#: session or not at all.
SCOPED: frozenset[str] = frozenset({GATE_DOT, RECALL_DOT, EXPRESSION_DOT})

#: `perception`'s kinds, by the row's event.
PERCEPTION_KINDS = {PERSON_ENTER: "enter", PERSON_LEAVE: "leave", PERSON_REAPPEAR: "reappear",
                    SEV_EVENT: "scene", GIST_CALL: "describe"}
#: `mood`'s two kinds: the mood row moved (the `state` write), and an exchange
#: was judged to have moved it (the appraisal's own row).
MOOD_MOVED = "moved"
MOOD_EXCHANGE = "exchange"
#: How far valence or arousal moves, against the last event sent, before the
#: mood row's write is a message. The page's own rule for the same dot from
#: the poll (`POLL_FLOWS`: "a number that merely drifts is not a message"),
#: and the bound on this event's rate: the mood row is rewritten every tick.
MOOD_STEP = 0.05

Payload = dict[str, Any]
Builder = Callable[[int | None, Mapping[str, Any]], Payload | None]


def _count(value: Any) -> int | None:
    """A whole number of things, or None (a bool is not a count)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _number(value: Any, places: int = 3) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return round(float(value), places)


def _session(fields: Mapping[str, Any]) -> str | None:
    """The ROW's own session, as `events.event_session` will read it back.
    (Not a request body: the parameter is not `body`, so task 188's census of
    request-body session readers does not count a row read as one.)"""
    value = fields.get("session_id")
    return value if isinstance(value, str) and value else None


# ---- the builders: one row's closed words, counts and ids --------------------


def _gate(row_id: int | None, body: Mapping[str, Any]) -> Payload:
    """A gate decision (`turn/gates.py:_record`): a line taken or a line left,
    by which gate and for which of its closed reasons. `_verdict` is the
    "Was that for me?" page's own reading of the row, so the dot and the page
    cannot name two reasons for one decision."""
    gate, _, why = _verdict(body).partition(":")
    return {"session": _session(body), "id": row_id, "admit": body.get("admit") is True,
            "gate": _label(gate), "why": _label(why)}


def _recall(row_id: int | None, body: Mapping[str, Any]) -> Payload:
    """What recall brought into one turn: how many, in how long, and the
    row's own word for why it found nothing."""
    return {"session": _session(body), "id": row_id, "run_id": _label(body.get("run_id"), 64),
            "hits": _count(body.get("hits")), "reason": _label(body.get("reason")),
            "ms": _number(body.get("total_ms"))}


def _emotion(row_id: int | None, body: Mapping[str, Any]) -> Payload | None:
    """The emotions one reply sent the body (`body/emotion.py`): how many
    frames, and the first tag, one of the eleven."""
    sent = _count(body.get("sent"))
    if not sent:
        return None  # every tag was dropped: nothing went out to the room
    tags = body.get("tags")
    first = tags[0] if isinstance(tags, list) and tags else None
    return {"session": _session(body), "id": row_id, "run_id": _label(body.get("run_id"), 64),
            "kind": "emotion", "tag": _label(first), "n": sent}


def _tone(row_id: int | None, body: Mapping[str, Any]) -> Payload | None:
    """One tone frame sent (`body/sfx.py`), by its bank. A `stop` frame ends
    a sound and plays none."""
    if body.get("stop") is True:
        return None
    return {"session": _session(body), "id": row_id, "run_id": _label(body.get("run_id"), 64),
            "kind": "tone", "tag": _label(body.get("bank")), "n": 1}


def _room(row_id: int | None, body: Mapping[str, Any]) -> Payload | None:
    """An arrival, a departure, a return, a scene event that survived its
    filters, or a scene description that came back."""
    event = body.get(EVENT)
    kind = PERCEPTION_KINDS[event]
    if event == SEV_EVENT and body.get(SEV_EMITTED) is not True:
        return None
    if event == GIST_CALL and body.get("ok") is not True:
        return None
    out: Payload = {"id": row_id, "kind": kind, "who": None, "named": None}
    if event in (PERSON_ENTER, PERSON_LEAVE, PERSON_REAPPEAR):
        name = body.get("identity")
        named = isinstance(name, str) and bool(name.strip())
        #: The name perception gave, or the roster key: `world_views._who`'s
        #: choice. A name that is more than a word is left out, and `named`
        #: still says there is one.
        out["who"] = _label(name.strip()) if named else _label(body.get("key"))
        out["named"] = named
    return out


def _pass(row_id: int | None, body: Mapping[str, Any]) -> Payload | None:
    """A thinking pass that RAN and ended: that it ended, and its trigger's
    label. Nothing of a pass streams: not its closing thought (`gist`), not
    its effects, not how it ended. A row with no `run_id` is a pass that was
    refused or declined before it ran, which is not a pass ending."""
    if not isinstance(body.get("run_id"), str) or not body.get("run_id"):
        return None
    return {"id": row_id, "trigger": _label(body.get("trigger"))}


def _act(row_id: int | None, body: Mapping[str, Any]) -> Payload:
    """An act of its own that it tried (`social/bid.py:act_row`): which kind,
    which rung, and whether it reached a body."""
    return {"id": row_id, "did": True, "kind": _label(body.get("kind")),
            "rung": _count(body.get("rung")), "delivered": body.get("delivered") is True,
            "why": None}


def _leading(counts: Any) -> str | None:
    """The reason with the highest count in a `{reason: count}` mapping."""
    if not isinstance(counts, Mapping):
        return None
    pairs = [(n, str(k)) for k, n in counts.items() if _count(n)]
    return _label(max(pairs)[1]) if pairs else None


def _occasion(row_id: int | None, body: Mapping[str, Any]) -> Payload | None:
    """An occasion at which it wanted to act and did not
    (`social/moment.py:initiate_row`): held by a pressure term, refused by the
    gate, or declined at its early door, with the leading reason. The
    standings are `social_views.decision_sentence`'s, read off the same two
    mappings (the row's `held` is the size of the held queue, on every row,
    and says nothing of this occasion). An occasion that decided an act has
    its own `social.act` row, and one with nothing offered is not a message."""
    if body.get("kind") == "declined":
        return {"id": row_id, "did": False, "kind": "declined", "rung": None,
                "delivered": None, "why": _label(body.get("why"))}
    if _count(body.get("decided")):
        return None
    held = _leading(body.get("held_by"))
    refused = _leading(body.get("refused"))
    if held is None and refused is None:
        return None
    return {"id": row_id, "did": False, "kind": "held" if held is not None else "refused",
            "rung": None, "delivered": None, "why": held or refused}


def _exchange(row_id: int | None, body: Mapping[str, Any]) -> Payload | None:
    """One exchange judged to have moved the mood: liked or disliked, how
    strongly, and the one emotion it left. Never its cause, which is words."""
    landed = _label(body.get("landed"))
    if body.get("pushed") is not True or landed in (None, LANDED_NOTHING):
        return None
    return {"id": row_id, "kind": MOOD_EXCHANGE, "emotion": None, "valence": None,
            "arousal": None, "landed": landed, "strength": _count(body.get("strength")),
            "feeling": _label(body.get("feeling"))}


#: THE REGISTRY: `source -> {the row's event -> (the stream's name, builder)}`.
#: A row that carries no event is keyed by its kind, as `kind:<kind>`: a gate
#: decision is `{"kind": "gate", ...}` (`ledger_views`' header has the story).
#: The outer lookup is the whole cost of this module on a row of any other
#: source.
LEDGER_DOTS: dict[str, dict[str, tuple[str, Builder]]] = {
    GATE_SOURCE: {
        "kind:" + GATE_KIND: (GATE_DOT, _gate),
        RECALL_EVENT: (RECALL_DOT, _recall),
        BODY_EMOTION_EVENT: (EXPRESSION_DOT, _emotion),
        BODY_SFX_EVENT: (EXPRESSION_DOT, _tone),
    },
    PERCEPTION: dict.fromkeys(PERCEPTION_KINDS, (PERCEPTION_DOT, _room)),
    PASS_SOURCE: {PASS_EVENT: (PASS_DOT, _pass)},
    #: `social_views.SOURCE`: the social layer's own source.
    SOURCE: {ACT_EVENT: (ACT_DOT, _act), INITIATE_EVENT: (ACT_DOT, _occasion)},
    MOOD_SOURCE: {EXCHANGE_EVENT: (MOOD_DOT, _exchange)},
}


def ledger_dots(source: Any, row: Mapping[str, Any] | None) -> tuple[str, Payload] | None:
    """`(stream name, payload)` for one `ledger` row as it was appended, or
    None for the many that are no dot. PURE: it reads the row and nothing
    else."""
    shapes = LEDGER_DOTS.get(source) if isinstance(source, str) else None
    if shapes is None or row is None:
        return None
    body = row.get("json")
    if not isinstance(body, Mapping):
        return None
    event = body.get(EVENT)
    key = event if isinstance(event, str) and event else f"kind:{body.get('kind')}"
    found = shapes.get(key)
    if found is None:
        return None
    name, build = found
    payload = build(_count(row.get("id")), body)
    if payload is None:
        return None
    if name in SCOPED and payload.get("session") is None:
        return None  # a turn's event with no session would reach every stream
    return name, payload


def mood_moved(row: Mapping[str, Any] | None,
               last: tuple[str | None, float, float] | None,
               ) -> tuple[Payload | None, tuple[str | None, float, float] | None]:
    """`(payload or None, the reading to hold)` for one write of the mood row.

    `last` is the reading the previous event carried (the caller holds it).
    The first write seen is the baseline and no message: there is nothing for
    it to have moved from. After that the row is a message when its emotion
    word changed, or valence or arousal moved `MOOD_STEP` from `last`; a write
    that is neither leaves `last` as it was, so a slow drift adds up to one.
    The three fields are `/api/overview`'s `feel` three, read the same way.
    """
    body = (row or {}).get("json")
    if not isinstance(body, Mapping):
        return None, last
    valence, arousal = _number(body.get("valence"), 4), _number(body.get("arousal"), 4)
    if valence is None or arousal is None:
        return None, last
    emotion = _label(body.get("suggested_emotion"))
    now = (emotion, valence, arousal)
    if last is None:
        return None, now
    #: Rounded before the comparison: the readings are four places, and in
    #: floats 0.25 - 0.20 is 0.04999..., which would hold a move of exactly
    #: the step back.
    if (emotion == last[0] and round(abs(valence - last[1]), 4) < MOOD_STEP
            and round(abs(arousal - last[2]), 4) < MOOD_STEP):
        return None, last
    return {"id": None, "kind": MOOD_MOVED, "emotion": emotion, "valence": valence,
            "arousal": arousal, "landed": None, "strength": None, "feeling": None}, now


__all__ = [
    "ACT_DOT", "DOT_EVENTS", "DOT_KEYS", "EXCHANGE_EVENT", "EXPRESSION_DOT", "GATE_DOT",
    "LANDED_NOTHING", "LEDGER_DOTS", "MOOD_DOT", "MOOD_EXCHANGE", "MOOD_MOVED", "MOOD_SOURCE",
    "MOOD_STEP", "NEW_EVENTS", "PASS_DOT", "PASS_EVENT", "PASS_SOURCE", "PERCEPTION_DOT",
    "PERCEPTION_KINDS", "RECALL_DOT", "RECALL_EVENT", "SCOPED", "ledger_dots", "mood_moved",
]
