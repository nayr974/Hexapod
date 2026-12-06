"""Brief 649 slice 7 (the plan's 7.11): the map's dots as stream events.

A dot on a wire of the console's map stands for a message between two stages.
The stream had no `mood` and no `perception` producer, so three stages moved
from the difference between two polls and two dots were drawn from a card's
read up to two minutes late. `brain.console.dot_events` and the two taps in
`brain.console.events` publish one small event per row, as the row is
written, on `noticed`'s pattern (an append hook over this thread's own write).

The rules asserted here:
  * every source, event and field a builder reads is its WRITER'S, by the
    writer's constant or by the text that spells it there;
  * each row that is a message is published ONCE, at its write, and a row
    that is not one (a describe that failed, a scene event that did not
    survive, a pass that never ran, an idle occasion) is not;
  * NO EVENT CARRIES A WORD: a payload is exactly its declared keys and every
    value is a label, a number, a flag or None, however much text the row
    holds; a pass's event is that it ended and its trigger's label;
  * a turn's events are scoped to the row's session, the rest reach every
    stream, and a turn's event with no session is not sent at all;
  * perception's rows are published where the brain takes them in (the store
    socket's own dispatch), with nothing added to perception;
  * the mood row is a message when it moves and not when it drifts;
  * a publish that fails, a bus that raises and a store that cannot say what
    it wrote never reach the writer: the row lands and the call returns;
  * the tap reads nothing, and a row of any other source costs it nothing;
  * `hello` names the dot events a tapped bus sends.

The arm that takes `app` goes through `mount_console`.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any

import pytest
from brain.console import dot_events, ledger_views, social_views, world_views
from brain.console.events import (
    CONTRACT_EVENTS,
    EXTRA_EVENTS,
    EventBus,
    dots_tap,
    sse_stream,
    store_tap,
)

from . import test_console_api as _console_api
from .test_console_api import CONVERSATION_SESSION, PROPOSER_SESSION

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"

WRITER = "test-649-s7"
BENCH_SESSION = "bench-649-s7"

#: Words that are his, the room's or the robot's own, as the fixtures write
#: them into the rows' text fields. No event carries one.
HEARD = "could you turn the lamp by the window down a little"
SCENE = "He stood up and stretched, then sat down again."
THOUGHT = "the green mug on the desk is new since this morning"
WANT = "ask him whether the plant by the door needs water"
CAUSE = "ryan:teased it about the mug"
WORDS = (HEARD, SCENE, THOUGHT, WANT, CAUSE, "lamp", "stretched", "mug", "plant", "teased")

#: A payload's value is one of these, or a label: a closed word of the code's,
#: with no whitespace in it and no longer than a word is.
LABEL = re.compile(r"\S{1,64}")
#: Names a key holding words would have. No event declares one.
WORDY = {"text", "gist", "want", "cause", "thought", "words", "transcript", "line",
         "sentence", "detail", "trace", "speaker", "nuance", "observation", "phrase"}


def _iso(at: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at)) + ".000Z"


def _led(store: Any, source: str, payload: dict[str, Any]) -> int:
    return store.append("ledger", {"source": source, "json": payload}, writer=WRITER)


def _tapped(store: Any, bus: EventBus | None = None) -> EventBus:
    """A bus with the two taps on `store`, registered as `mount_console`
    registers them (`test_mount_console_registers_the_taps` holds that)."""
    bus = bus if bus is not None else EventBus()
    store.register_view_hook("console.events", store_tap(bus, store),
                             tables=("turns", "jobs", "knobs", "state"))
    store.register_append_hook("console.dots", dots_tap(bus, store))
    return bus


def _drain(subscriber: Any) -> list[Any]:
    """What the subscriber holds. `get` waits on an `asyncio.Event`, which
    binds to the loop of its first wait, and these arms drain one subscriber
    several times, each under its own `asyncio.run`: so an empty queue is
    answered here and never waited on."""
    if not subscriber._queue:  # noqa: SLF001 - see above
        return []
    return asyncio.run(subscriber.get(0.01))


def _dots(subscriber: Any) -> list[tuple[str, dict[str, Any]]]:
    return [(e.name, e.data) for e in _drain(subscriber) if e.name in dot_events.DOT_EVENTS]


# ---- the rows, each in its writer's shape ------------------------------------


def _gate(store: Any, *, admit: bool, session: str | None = CONVERSATION_SESSION) -> int:
    """`turn/gates.py:_record`, key for key."""
    verdict = "addressing:name" if admit else "addressing:nobody-visible"
    return _led(store, "gateway", {
        "kind": "gate", "session_id": session, "speaker": HEARD, "trigger": "voice",
        "admit": admit, "gate": "rest:awake|floor:pass|" + verdict if admit else verdict,
        "reason": "" if admit else HEARD,
        "trace": ["rest:awake", "floor:pass", verdict],
        "modes": {"rest": "enforce", "floor": "enforce", "addressing": "enforce"},
        "detail": {"addressing": {"token": "lamp", "who": "id:Ryan"}},
        "rest": {"w": 0.9, "resting": False}, "ms": 1.4})


def _recall(store: Any, *, session: str = CONVERSATION_SESSION, hits: int = 3) -> int:
    """`turn/engine.py:_record_recall`, key for key."""
    return _led(store, "gateway", {
        "event": "recall", "run_id": "run-s7-recall", "session_id": session, "hits": hits,
        "legs": ["vec", "turns_fts"], "reason": "" if hits else "short", "truncated": False,
        "chars": 412, "embed_ms": 5.9, "query_ms": 1.1, "total_ms": 7.0412, "deadline_s": 0.4})


def _emotion(store: Any, *, sent: int = 2, session: str = CONVERSATION_SESSION) -> int:
    """`body/emotion.py:EmotionTap._write_row`."""
    return _led(store, "gateway", {
        "event": "body.emotion", "run_id": "run-s7-emote", "session_id": session,
        "sent": sent, "tags": ["happy", "curious"][:max(sent, 1)], "mapped": 0, "dropped": 0,
        "capped": 0, "anchored": sent, "immediate": 0, "alpha": 1.0})


def _tone(store: Any, *, stop: bool = False) -> int:
    """`body/sfx.py:SfxTap._write_row`."""
    return _led(store, "gateway", {
        "event": "body.sfx", "session_id": CONVERSATION_SESSION, "run_id": "run-s7-tone",
        "bank": "ack", "variant": None, "stop": stop, "frame_ts": _iso(time.time())})


def _pass(store: Any, *, ran: bool = True) -> int:
    """`mind_loop/inner_life.py:InnerLife._row`: a pass that ran carries its
    run and its closing thought; one refused admission carries neither."""
    row: dict[str, Any] = {"event": "mind.inner_life", "at": time.time(),
                           "trigger": "conversation_ended", "why": THOUGHT, "effects": {}}
    if ran:
        row.update(run_id="run-s7-pass", state="FINAL", effects={"note": 1}, gist=THOUGHT,
                   ms=2100, discharged=True)
    else:
        row.update(admission="held", discharged=False)
    return _led(store, "route", row)


def _act(store: Any) -> int:
    """`social/bid.py:act_row`, the real builder, with a want and a cause."""
    from brain.social import bid, rows

    return _led(store, "social", bid.act_row(
        ts=_iso(time.time()), kind=rows.ACT_GLANCE, rung=rows.RUNG_GLANCE, who="id:ryan",
        why=rows.WHY_SCENE_ARM, opening=rows.OPENING_ATTENTIVE, delivered=True, clients=1,
        openness=rows.OPENNESS_AVAILABLE, f=0.4, origin="curiosity", want=WANT,
        cause=bid.cause_row(kind="curiosity", source="curiosity.the-tap", why=CAUSE,
                            value=4.0, cost=1.0)))


def _occasion(store: Any, **over: Any) -> int:
    """`social/moment.py:initiate_row`, the real builder."""
    from brain.social import moment, rows

    args: dict[str, Any] = {
        "ts": _iso(time.time()), "occasion": "e1", "opening": rows.OPENING_ATTENTIVE,
        "who": None, "skipped_answered": 0, "drained": {"curiosity": 2}, "decided": 0,
        #: `held` is the held queue's size and is on every row, an idle one too.
        "refused": {}, "held": 3}
    args.update(over)
    return _led(store, "social", moment.initiate_row(**args))


def _exchange(store: Any, *, landed: str = "disliked", pushed: bool = True) -> int:
    """`mind_loop/exchange_appraisal.py:ExchangeAppraiser.apply`."""
    row: dict[str, Any] = {
        "event": "mood.exchange", "ts": time.time(), "run_ids": ["run-s7-x"], "covers": 1,
        "ms": 900, "tier": "b", "outcome": "appraised", "landed": landed,
        "strength": 2 if landed != "nothing" else 0, "feeling": "hurt" if pushed else ""}
    if landed != "nothing":
        row.update(cause=CAUSE, pushed=pushed, dv=-0.12, da=0.06, trace=1.8)
    return _led(store, "mood", row)


def _room(store: Any, event: str, **more: Any) -> int:
    return _led(store, "perception", {"event": event, "at": _iso(time.time()), **more})


def _mood(store: Any, valence: float, arousal: float, emotion: str = "content") -> None:
    """The mood row, with the fields a write of it carries beside the three
    the event reads: its line and its causes are words."""
    store.set("state", "mind.mood", {"json": {
        "valence": valence, "arousal": arousal, "suggested_emotion": emotion,
        "mood_line": THOUGHT, "traces": {CAUSE: {"t": 1.2}}, "updated_at": time.time()}},
        writer="mind.mood")


def _one_of_each(store: Any) -> list[tuple[str, int]]:
    """Every row that is a message, once, in an order; `(stream name, row id)`."""
    return [
        ("gate", _gate(store, admit=True)),
        ("gate", _gate(store, admit=False)),
        ("recall", _recall(store)),
        ("expression", _emotion(store)),
        ("expression", _tone(store)),
        ("pass", _pass(store)),
        ("act", _act(store)),
        ("act", _occasion(store, refused={"cost": 2, "posterior": 1})),
        ("mood", _exchange(store)),
        ("perception", _room(store, "person.enter", key="anon:b002", identity=None, pid=None)),
        ("perception", _room(store, "person.leave", key="id:Ryan", identity="Ryan",
                             pid="p1", present_s=412.5)),
        ("perception", _room(store, "person.reappear", key="id:Ryan", identity="Ryan",
                             pid="p1", away_s=31.0)),
        ("perception", _room(store, "sev_event", emitted=True, text=SCENE, kind="motion",
                             doing="stretching", salience=0.7)),
        ("perception", _room(store, "gist_call", ok=True, tier="a", call_ms=3900.0, chars=88)),
    ]


# ---- the names are the writers' ----------------------------------------------


def test_every_name_a_dot_reads_is_its_writers_own() -> None:
    """A dot over a row nothing writes never moves, and a field the writer
    renamed reads None for ever: each source, event and field is checked
    against the module that writes it."""
    from brain.mind_loop import exchange_appraisal, inner_life
    from brain.social import rows as social_rows

    from brain import row_keys
    from mind import mood

    assert (dot_events.PASS_SOURCE, dot_events.PASS_EVENT) == (
        inner_life.LEDGER_SOURCE, inner_life.LEDGER_EVENT)
    assert (dot_events.MOOD_SOURCE, dot_events.EXCHANGE_EVENT) == (
        mood.LEDGER_SOURCE, exchange_appraisal.LEDGER_EVENT)
    assert exchange_appraisal.LEDGER_SOURCE == dot_events.MOOD_SOURCE
    assert dot_events.LANDED_NOTHING == mood.LANDED_NOTHING
    assert (social_views.ACT_EVENT, social_views.INITIATE_EVENT, social_views.SOURCE) == (
        social_rows.ACT, social_rows.INITIATE, social_rows.SOURCE)
    assert set(dot_events.PERCEPTION_KINDS) == {
        row_keys.PERSON_ENTER, row_keys.PERSON_LEAVE, row_keys.PERSON_REAPPEAR,
        row_keys.SEV_EVENT, world_views.GIST_CALL}
    assert row_keys.MOOD_STATE_KEY == mood.STATE
    #: Every source is one the schema has (`ledger_views.SOURCES` is held equal
    #: to the schema's own text by its own test).
    assert set(dot_events.LEDGER_DOTS) <= set(ledger_views.SOURCES)
    assert set(dot_events.LEDGER_DOTS) == {"gateway", "perception", "route", "social", "mood"}

    #: The fields a builder reads, found spelled where the row is built.
    for rel, spelled in (
        ("brain/src/brain/turn/gates.py", ('"kind": "gate",', '"session_id": turn.session_id,',
                                           '"admit": decision.admit,', '"trace": trace,')),
        ("brain/src/brain/turn/engine.py", ('"event": "recall",', '"run_id": run.run_id,',
                                            '"session_id": run.session_id,', '"hits": len(',
                                            '"reason": getattr(result, "reason", "") or "",',
                                            '"total_ms": round(')),
        ("brain/src/brain/body/emotion.py", ('EVENT: BODY_EMOTION_EVENT,', '"sent": run.sent,',
                                             '"tags": list(run.tags),',
                                             '"session_id": run.session_id,')),
        ("brain/src/brain/body/sfx.py", ('EVENT: BODY_SFX_EVENT,', '"bank": frame.get("bank"),',
                                         '"stop": bool(frame.get("stop")),',
                                         '"session_id": session_id,')),
        ("brain/src/brain/mind_loop/inner_life.py", ('"event": LEDGER_EVENT,',
                                                     '"trigger": trigger.kind,',
                                                     "self._row(trigger, now=now, run_id=run_id,")),
        ("brain/src/brain/mind_loop/exchange_appraisal.py", (
            'row.update(outcome=APPRAISED, landed=verdict.landed, strength=verdict.strength,',
            "feeling=verdict.feeling)", 'row["pushed"] = bool(applied)')),
        ("perception/src/perception/room.py", ('row = {"event": event.type,',)),
        ("perception/src/perception/people.py", (
            'return {"type": self.type, "at": self.at, "key": self.key,',
            '"identity": self.identity, "pid": self.pid, **self.detail}')),
        ("perception/src/perception/gist.py", ('ROW_CALL = "gist_call"', '"ok": result.ok,')),
        ("mind/src/mind/mood.py", ('"suggested_emotion"',)),
    ):
        source = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for text in spelled:
            assert text in source, (rel, text)
    assert row_keys.SEV_EMITTED == "emitted"
    #: An act's and an occasion's keys, from the real builders.
    assert {"kind", "rung", "delivered"} <= social_rows.ACT_KEYS


def test_the_streams_register_carries_the_names() -> None:
    """`EXTRA_EVENTS` is the register a page's dots are checked against
    (`test_pulses_travel_only_on_messages_the_stream_carries`)."""
    assert set(dot_events.NEW_EVENTS) == {"gate", "pass", "act", "recall", "expression"}
    assert set(dot_events.NEW_EVENTS) <= set(EXTRA_EVENTS)
    assert {"perception", "mood"} <= set(CONTRACT_EVENTS)
    assert set(dot_events.DOT_EVENTS) == set(dot_events.NEW_EVENTS) | {"perception", "mood"}
    assert set(dot_events.DOT_KEYS) == set(dot_events.DOT_EVENTS)
    published = {name for shapes in dot_events.LEDGER_DOTS.values()
                 for name, _build in shapes.values()}
    assert published == set(dot_events.DOT_EVENTS)
    assert dot_events.SCOPED == {"gate", "recall", "expression"}
    for name in dot_events.SCOPED:
        assert "session" in dot_events.DOT_KEYS[name], name
    for name in set(dot_events.DOT_EVENTS) - dot_events.SCOPED:
        assert not {"session", "session_id"} & dot_events.DOT_KEYS[name], name


# ---- once, at the write ------------------------------------------------------


def test_each_row_that_is_a_message_is_published_once_as_it_is_written(seeded: Any) -> None:
    """WHAT REDS THIS (the pre-slice code): nothing published any of these
    names, so the map drew them from its polls and its cards' reads."""
    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    wrote = _one_of_each(seeded)
    got = _dots(listening)
    assert [name for name, _data in got] == [name for name, _row_id in wrote]
    #: Each event names the row it stands for, so one row is one event.
    assert [data["id"] for _name, data in got] == [row_id for _name, row_id in wrote]
    #: A write elsewhere publishes none of them again.
    _led(seeded, "scheduler", {"job": "digest"})
    _led(seeded, "gateway", {"event": "body.pose", "moving": True})
    seeded.set("state", "room_now", {"json": {"camera_ok": True}}, writer=WRITER)
    assert _dots(listening) == []
    assert {name: bus.counts.get(name) for name in dot_events.DOT_EVENTS} == {
        "perception": 5, "mood": 1, "gate": 2, "pass": 1, "act": 2, "recall": 1,
        "expression": 2}


def test_a_row_that_is_no_message_publishes_nothing(seeded: Any) -> None:
    """A describe that failed, a scene event its filters dropped, a stop
    frame, a reply whose every tag was dropped, a pass that never ran, an
    exchange that landed as nothing, and occasions with nothing to say."""
    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    _room(seeded, "gist_call", ok=False, error="timeout")
    _room(seeded, "sev_event", emitted=False, text=SCENE)
    _room(seeded, "sev_call", result_class="non_event", raw_chars=80)
    _room(seeded, "person.minted", key="anon:b003")
    _tone(seeded, stop=True)
    _emotion(seeded, sent=0)
    _pass(seeded, ran=False)
    _exchange(seeded, landed="nothing")
    _exchange(seeded, landed="liked", pushed=False)
    _occasion(seeded)                                        # nothing offered
    _occasion(seeded, decided=1, refused={"cost": 1})        # its act has its own row
    _led(seeded, "gateway", {"kind": "pacing", "session_id": CONVERSATION_SESSION})
    _led(seeded, "social", {"event": "social.outcome", "verdict": "positive"})
    assert _dots(listening) == []


def test_what_each_event_says(seeded: Any) -> None:
    """The payloads, value for value: the row's closed words and its counts."""
    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    wrote = _one_of_each(seeded)
    got = [data for _name, data in _dots(listening)]
    ids = [row_id for _name, row_id in wrote]
    assert got[0] == {"session": CONVERSATION_SESSION, "id": ids[0], "admit": True,
                      "gate": "addressing", "why": "name"}
    assert got[1] == {"session": CONVERSATION_SESSION, "id": ids[1], "admit": False,
                      "gate": "addressing", "why": "nobody-visible"}
    assert got[2] == {"session": CONVERSATION_SESSION, "id": ids[2], "run_id": "run-s7-recall",
                      "hits": 3, "reason": None, "ms": 7.041}
    assert got[3] == {"session": CONVERSATION_SESSION, "id": ids[3], "run_id": "run-s7-emote",
                      "kind": "emotion", "tag": "happy", "n": 2}
    assert got[4] == {"session": CONVERSATION_SESSION, "id": ids[4], "run_id": "run-s7-tone",
                      "kind": "tone", "tag": "ack", "n": 1}
    assert got[5] == {"id": ids[5], "trigger": "conversation_ended"}
    assert got[6] == {"id": ids[6], "did": True, "kind": "glance", "rung": got[6]["rung"],
                      "delivered": True, "why": None}
    assert isinstance(got[6]["rung"], int)
    assert got[7] == {"id": ids[7], "did": False, "kind": "refused", "rung": None,
                      "delivered": None, "why": "cost"}
    assert got[8] == {"id": ids[8], "kind": "exchange", "emotion": None, "valence": None,
                      "arousal": None, "landed": "disliked", "strength": 2, "feeling": "hurt"}
    assert got[9] == {"id": ids[9], "kind": "enter", "who": "anon:b002", "named": False}
    assert got[10] == {"id": ids[10], "kind": "leave", "who": "Ryan", "named": True}
    assert got[11] == {"id": ids[11], "kind": "reappear", "who": "Ryan", "named": True}
    assert got[12] == {"id": ids[12], "kind": "scene", "who": None, "named": None}
    assert got[13] == {"id": ids[13], "kind": "describe", "who": None, "named": None}


def test_an_occasion_it_held_or_declined_says_which_and_why(seeded: Any) -> None:
    """The occasion row's three ways of not acting, from the real builder:
    a pressure term held it, the gate refused it, or it declined at its early
    door. The reason is the leading one of the row's own counts."""
    from brain.social import rows

    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    _occasion(seeded, refused={"cost": 2}, held_by={"said": 1})
    _occasion(seeded, refused={"posterior": 1, "cost": 4})
    _occasion(seeded, kind=rows.INITIATE_KIND_DECLINED, why=rows.DECLINE_ASLEEP,
              declined_since_last={"speaking": 4, "first": "a", "last": "b"})
    got = [data for _name, data in _dots(listening)]
    assert [(d["did"], d["kind"], d["why"]) for d in got] == [
        (False, "held", "said"), (False, "refused", "cost"),
        (False, "declined", rows.DECLINE_ASLEEP)]


# ---- no event carries a word -------------------------------------------------


def _is_closed(value: Any) -> bool:
    if value is None or isinstance(value, bool | int | float):
        return True
    return isinstance(value, str) and LABEL.fullmatch(value) is not None


def test_no_event_carries_a_word(seeded: Any) -> None:
    """**Labels, counts and ids only.** Every row above holds words in the
    fields its writer puts them in (a line's speaker tag and a drop's reason
    sentence, a scene event's text, a pass's thought, an act's want and its
    cause, the mood row's line). A payload is EXACTLY its declared keys, so a
    key added to a builder fails here until it is declared, and a declared
    key's value is a label, a number, a flag or None, so a sentence cannot
    ride one. WHAT REDS THIS: a builder that copies a text field, under any
    name."""
    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    _mood(seeded, 0.10, 0.20)
    _one_of_each(seeded)
    _mood(seeded, 0.31, 0.20, "pleased")
    events = [e for e in _drain(listening) if e.name in dot_events.DOT_EVENTS]
    assert {e.name for e in events} == set(dot_events.DOT_EVENTS)
    for event in events:
        assert set(event.data) == dot_events.DOT_KEYS[event.name], (event.name, event.data)
        for key, value in event.data.items():
            assert _is_closed(value), (event.name, key, value)
        wire = json.dumps(event.data) + event.sse()
        for word in WORDS:
            assert word not in wire, (event.name, word)
    #: And no declared key is the name of a field that holds words.
    for name, keys in dot_events.DOT_KEYS.items():
        assert not keys & WORDY, (name, keys & WORDY)


def test_a_value_that_is_not_a_closed_word_is_left_out() -> None:
    """A reason that is a sentence, a name of two words and a tag that is not
    a string each read None: the label test is the builders' one way in."""
    name, data = dot_events.ledger_dots("gateway", {"id": 7, "json": {
        "kind": "gate", "session_id": CONVERSATION_SESSION, "admit": False,
        "gate": "floor:not his turn to speak", "reason": HEARD, "trace": []}})
    assert name == "gate" and data["gate"] == "floor" and data["why"] is None
    _name, data = dot_events.ledger_dots("perception", {"id": 8, "json": {
        "event": "person.enter", "key": "id:mary", "identity": "Mary Ann Smith"}})
    assert data == {"id": 8, "kind": "enter", "who": None, "named": True}
    _name, data = dot_events.ledger_dots("gateway", {"id": 9, "json": {
        "event": "body.emotion", "session_id": CONVERSATION_SESSION, "run_id": 12,
        "sent": 1, "tags": [{"not": "a tag"}]}})
    assert data["tag"] is None and data["run_id"] is None and data["n"] == 1
    _name, data = dot_events.ledger_dots("gateway", {"id": 10, "json": {
        "event": "recall", "session_id": CONVERSATION_SESSION, "hits": True,
        "reason": "the deadline passed before the store answered", "total_ms": "7"}})
    assert (data["hits"], data["reason"], data["ms"]) == (None, None, None)


def test_a_pass_says_that_it_ended_and_its_trigger_and_nothing_else(seeded: Any) -> None:
    """**Nothing of a pass streams.** The row holds the pass's closing thought
    (`gist`), why it was triggered in words (`why`), what it wrote down and
    how it ended; the event holds the row's id and the trigger's label."""
    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    row_id = _pass(seeded)
    ((name, data),) = _dots(listening)
    assert name == "pass" and data == {"id": row_id, "trigger": "conversation_ended"}
    assert dot_events.DOT_KEYS["pass"] == {"id", "trigger"}


# ---- scope -------------------------------------------------------------------


def test_a_turns_event_goes_to_its_session_and_the_rest_reach_every_stream(
        seeded: Any) -> None:
    """The `/events` route's default scope is the conversation
    (`events.Subscriber.offer`). A gate decision, a recall and an expression
    of a bench session's turn stay off it; what is about the brain reaches
    it."""
    bus = _tapped(seeded)
    conversation = bus.subscribe(sessions=frozenset({CONVERSATION_SESSION}))
    inner = bus.subscribe(sessions=frozenset({PROPOSER_SESSION}))
    _gate(seeded, admit=True, session=BENCH_SESSION)
    _recall(seeded, session=BENCH_SESSION)
    _emotion(seeded, session=BENCH_SESSION)
    assert _dots(conversation) == [] and _dots(inner) == []
    _gate(seeded, admit=True)
    _recall(seeded, session=PROPOSER_SESSION)
    _pass(seeded)
    _act(seeded)
    _room(seeded, "person.enter", key="id:Ryan", identity="Ryan")
    assert [name for name, _d in _dots(conversation)] == ["gate", "pass", "act", "perception"]
    assert [name for name, _d in _dots(inner)] == ["recall", "pass", "act", "perception"]


def test_a_turns_event_with_no_session_is_not_sent_at_all(seeded: Any) -> None:
    """An event with no session reaches every subscriber, so a turn's event
    whose row names none is dropped rather than widened."""
    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    _gate(seeded, admit=False, session=None)
    _led(seeded, "gateway", {"event": "recall", "run_id": "r", "hits": 1, "total_ms": 1.0})
    _led(seeded, "gateway", {"event": "body.sfx", "bank": "ack", "stop": False})
    assert _dots(listening) == []


# ---- perception, where the brain takes its rows in ---------------------------


def test_perceptions_rows_are_published_where_the_brain_takes_them_in(
        seeded: Any, tmp_path: Path) -> None:
    """Perception is another process and writes through the brain's store
    socket. `StoreServer._dispatch_now` is that socket's own handling of one
    request line, under perception's ACL: the row it appends is published by
    the same hook, and nothing was added to perception."""
    from brain.store.server import StoreServer

    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=frozenset({CONVERSATION_SESSION}))
    server = StoreServer(seeded, tmp_path / "store.sock")
    line = json.dumps({"id": 1, "method": "append", "args": {
        "table": "ledger", "writer": "perception",
        "value": {"source": "perception", "json": {
            "event": "person.enter", "at": _iso(time.time()), "key": "id:Ryan",
            "identity": "Ryan", "pid": "p1"}}}}).encode()
    reply = server._dispatch_now(line)
    assert reply["ok"] is True, reply
    ((name, data),) = _dots(listening)
    assert name == "perception"
    assert data == {"id": reply["result"], "kind": "enter", "who": "Ryan", "named": True}
    #: Nothing in perception knows of the stream.
    for path in (REPO_ROOT / "perception/src/perception").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert "dot_events" not in source and "EventBus" not in source, path.name


# ---- the mood row ------------------------------------------------------------


def test_the_mood_row_is_a_message_when_it_moves_and_not_when_it_drifts(
        seeded: Any) -> None:
    """The mood row is rewritten on every tick. The first write seen is the
    baseline; after it a write is a message when the emotion word changes or
    valence or arousal has moved `MOOD_STEP` from the LAST EVENT's reading,
    so a slow drift adds up to one and a rewrite of the same values is none."""
    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    step = dot_events.MOOD_STEP
    _mood(seeded, 0.10, 0.20)                                # the baseline
    _mood(seeded, 0.10, 0.20)                                # the same values again
    _mood(seeded, 0.10 + step * 0.4, 0.20)                   # a drift
    assert _dots(listening) == []
    _mood(seeded, 0.10 + step * 0.8, 0.20)                   # more of it: still under
    assert _dots(listening) == []
    _mood(seeded, 0.10 + step * 1.2, 0.20)                   # the drift has added up
    ((name, data),) = _dots(listening)
    assert name == "mood" and data == {
        "id": None, "kind": "moved", "emotion": "content", "valence": round(0.10 + step * 1.2, 4),
        "arousal": 0.2, "landed": None, "strength": None, "feeling": None}
    _mood(seeded, 0.10 + step * 1.2, 0.20, "pleased")        # the word changed
    _mood(seeded, 0.10 + step * 1.2, 0.20 + step, "pleased")  # arousal moved, by the step exactly
    assert [(d["emotion"], d["arousal"]) for _n, d in _dots(listening)] == [
        ("pleased", 0.2), ("pleased", round(0.20 + step, 4))]
    #: A row with no reading is no message and does not move the baseline.
    seeded.set("state", "mind.mood", {"json": {"mood_line": THOUGHT}}, writer="mind.mood")
    seeded.set("state", "mind.drives", {"json": {"levels": {"rest": 0.9}}}, writer=WRITER)
    assert _dots(listening) == []


def test_the_minds_own_writer_moves_it(seeded: Any) -> None:
    """Through the mood's real writer (`mind.mood.exchange_row`, brief 628): a
    clear dislike pushes the fast valence by two units, which is a message."""
    from mind.common import write_state

    from mind import mood

    now = time.time()
    write_state(seeded, mood.STATE, mood.fresh_state(now, alone=False), writer=mood.WRITER)
    bus = _tapped(seeded)
    listening = bus.subscribe(sessions=None)
    #: The tap's baseline is the first write it sees: the row as it stands.
    write_state(seeded, mood.STATE, dict(seeded.get("state", mood.STATE)["json"]),
                writer=mood.WRITER)
    before = seeded.get("state", mood.STATE)["json"]["valence"]
    applied = mood.exchange_row(seeded, now, landed=mood.LANDED_DISLIKED, strength=2,
                                cause=CAUSE)
    assert applied, "the appraisal pushed nothing"
    after = seeded.get("state", mood.STATE)["json"]["valence"]
    assert abs(after - before) >= dot_events.MOOD_STEP, (before, after)
    ((name, data),) = _dots(listening)
    assert name == "mood" and data["kind"] == "moved"
    assert data["valence"] == pytest.approx(after, abs=1e-4)
    assert CAUSE not in json.dumps(data)


# ---- a failure never reaches the writer --------------------------------------


class _BusThatRaises(EventBus):
    def publish(self, name: str, data: Any) -> Any:
        raise RuntimeError("the bus is broken")


def test_a_publish_that_fails_does_not_break_the_writer(seeded: Any) -> None:
    """The store calls a hook after the row has committed and swallows what it
    raises, and each tap catches its own: with a bus whose `publish` raises,
    every write still lands and returns what it always returned."""
    _tapped(seeded, _BusThatRaises())
    before = seeded.query("ledger", order="id desc", limit=1)[0]["id"]
    wrote = _one_of_each(seeded)
    assert [row_id for _n, row_id in wrote] == list(range(before + 1, before + 1 + len(wrote)))
    _mood(seeded, 0.1, 0.2)
    _mood(seeded, 0.9, 0.2)
    assert seeded.get("state", "mind.mood")["json"]["valence"] == 0.9
    assert seeded.query("ledger", order="id desc", limit=1)[0]["id"] == before + len(wrote)


def test_a_store_that_cannot_say_what_it_wrote_publishes_nothing_and_raises_nothing() -> None:
    """The taps ask the store for this thread's own write. A store that
    raises there, or has no such method, costs the event and nothing else."""
    bus = EventBus()

    class Broken:
        def last_append(self, table: str) -> Any:
            raise RuntimeError("no")

        def last_set(self, table: str, key: str) -> Any:
            raise RuntimeError("no")

    for store in (Broken(), object()):
        dots_tap(bus, store)("ledger", "gateway")
        dots_tap(bus, store)("ledger", "perception")
        store_tap(bus, store)("state", "mind.mood")
    assert bus.last_id == 0


def test_a_subscriber_that_raises_costs_the_writer_nothing(seeded: Any) -> None:
    """`publish` swallows a subscriber that refuses an event, so one broken
    console cannot fail the append that fed it."""
    bus = _tapped(seeded)

    class Exploding:
        def offer(self, event: Any) -> None:
            raise RuntimeError("dead socket")

    bus._subscribers.add(Exploding())  # noqa: SLF001 - the point of the test
    healthy = bus.subscribe(sessions=None)
    row_id = _gate(seeded, admit=True)
    assert seeded.query("ledger", where={"id": row_id}, limit=1)[0]["id"] == row_id
    assert [name for name, _d in _dots(healthy)] == ["gate"]


def test_a_tap_is_built_on_a_bus_that_cannot_hold_the_names(seeded: Any) -> None:
    """`mount_console` registers each tap under `contextlib.suppress`, so a
    raise while one is BUILT would leave the console without it and say
    nothing. A bus that cannot record what its taps send still gets them."""

    class Bare:
        def __init__(self) -> None:
            self.sent: list[str] = []

        def publish(self, name: str, data: Any) -> None:
            self.sent.append(name)

    bus = Bare()
    seeded.register_append_hook("console.dots", dots_tap(bus, seeded))
    seeded.register_view_hook("console.events", store_tap(bus, seeded), tables=("state",))
    _gate(seeded, admit=True)
    _mood(seeded, 0.1, 0.2)
    _mood(seeded, 0.5, 0.2)
    assert bus.sent == ["gate", "mood"]


# ---- what the tap costs ------------------------------------------------------


class _Counting:
    """A store that counts what a tap asks of it and reads nothing."""

    def __init__(self, row: dict[str, Any] | None = None) -> None:
        self.row = row
        self.asked: list[str] = []

    def last_append(self, table: str) -> Any:
        self.asked.append("last_append")
        return self.row

    def last_set(self, table: str, key: str) -> Any:
        self.asked.append("last_set")
        return self.row

    def __getattr__(self, name: str) -> Any:
        def call(*args: Any, **kwargs: Any) -> Any:
            self.asked.append(name)
            raise AssertionError(f"the tap called store.{name}")
        return call


def test_the_tap_reads_nothing_and_a_row_of_another_source_costs_it_nothing() -> None:
    """Nothing is added to a turn's path but this: for a `ledger` row of a
    source no dot is drawn from, the hook returns on one lookup and asks the
    store nothing; for one of the five, it asks for this thread's own write,
    once, and never queries. The mood row's write asks for its own upsert."""
    bus = EventBus()
    for source in set(ledger_views.SOURCES) - set(dot_events.LEDGER_DOTS):
        store = _Counting()
        dots_tap(bus, store)("ledger", source)
        assert store.asked == [], source
    store = _Counting()
    hook = dots_tap(bus, store)
    hook("turns", None)
    hook("runs", None)
    hook("ledger", None)
    assert store.asked == []
    store = _Counting({"id": 3, "json": {"kind": "gate", "session_id": "s", "admit": True,
                                        "gate": "addressing:name", "trace": []}})
    dots_tap(bus, store)("ledger", "gateway")
    assert store.asked == ["last_append"] and bus.counts == {"gate": 1}
    store = _Counting({"json": {"valence": 0.1, "arousal": 0.1}})
    hook = store_tap(bus, store)
    hook("state", "mind.drives")
    hook("state", "social.scene")
    assert store.asked == []
    hook("state", "mind.mood")
    assert store.asked == ["last_set"]


def test_publishing_writes_nothing(seeded: Any) -> None:
    """Publishing is not a write: no ledger row for an event sent."""
    _tapped(seeded)
    wrote = _one_of_each(seeded)
    assert seeded.query("ledger", order="id desc", limit=1)[0]["id"] == wrote[-1][1]


# ---- hello -------------------------------------------------------------------


def _hello(bus: EventBus) -> dict[str, Any]:
    async def first() -> bytes:
        stream = sse_stream(bus, heartbeat_s=0.05)
        try:
            return await stream.__anext__()
        finally:
            await stream.aclose()

    chunk = asyncio.run(first()).decode()
    assert chunk.startswith("event: hello\n")
    return json.loads(chunk.split("data: ", 1)[1])


def test_hello_names_the_dots_a_tapped_bus_sends(seeded: Any) -> None:
    """A page drew these dots from its polls because the stream had no such
    event. `hello.dots` is the brain saying which it sends, so the page stops
    inferring the moment it connects; a bus with no tap says none."""
    assert _hello(EventBus())["dots"] == []
    bus = _tapped(seeded)
    assert _hello(bus)["dots"] == sorted(dot_events.DOT_EVENTS)
    only_state = EventBus()
    store_tap(only_state, seeded)
    assert _hello(only_state)["dots"] == ["mood"]


def test_mount_console_registers_the_taps(app: Any, seeded: Any) -> None:
    """The running brain's own wiring: `mount_console` registers both taps on
    its store, so a row written to it is on the bus."""
    bus = app.state.console.bus
    assert bus.produces == set(dot_events.DOT_EVENTS)
    listening = bus.subscribe(sessions=frozenset({CONVERSATION_SESSION}))
    row_id = _gate(seeded, admit=False)
    _mood(seeded, 0.1, 0.2)
    _mood(seeded, 0.4, 0.2)
    got = _dots(listening)
    assert [name for name, _d in got] == ["gate", "mood"]
    assert got[0][1]["id"] == row_id and got[0][1]["why"] == "nobody-visible"
    source = (REPO_ROOT / "brain/src/brain/console/__init__.py").read_text(encoding="utf-8")
    assert 'store.register_append_hook("console.dots", dots_tap(bus, store))' in source
    assert 'tables=("turns", "jobs", "knobs", "state"),' in source


# ---- the contract ------------------------------------------------------------


def test_the_contract_carries_the_events_and_their_keys() -> None:
    """`docs/contracts/console-api.md` gains a section: each event, each of
    its keys, the rule that none carries a word, the scope, and `hello.dots`."""
    text = CONTRACT.read_text(encoding="utf-8")
    section = text.split("## The map's dots as events (brief 649 slice 7)", 1)
    assert len(section) == 2, "the contract has no section for the dot events"
    body = section[1].split("\n## ", 1)[0]
    for name, keys in dot_events.DOT_KEYS.items():
        assert f"| `{name}` |" in body, name
        for key in keys:
            assert f"`{key}`" in body, (name, key)
    for said in ("`hello`", "`dots`", "labels, counts and ids", "Nothing of a pass streams",
                 "store socket", "`last_append`", "`last_set`", "never raises into the writer",
                 "`person.enter`", "`sev_event`", "`gist_call`", "`mood.exchange`",
                 "`social.act`", "`social.initiate`", "`mind.inner_life`", "`body.emotion`",
                 "`body.sfx`", "`kind: \"gate\"`"):
        assert said in body, f"the contract does not say {said}"
    assert f"{dot_events.MOOD_STEP}" in body
