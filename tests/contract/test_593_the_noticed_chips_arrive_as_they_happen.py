"""593: the noticed chips arrive as they happen.

`docs/tasks/593-the-noticed-chips-arrive-as-they-happen.md`; personality.md
sections 12 (the console) and 4 (the subconscious's stream). HIS WORDS: "there
was a big batch of them and then I haven't seen them since". The console drew
the stream only at a history load, from `state.mind.subconscious`'s `stream`,
which `reset_stream` empties when the room empties or the budget is spent.

    1  an entry written while a console is connected is pushed once
    2  after `reset_stream` the load still returns the earlier entries
    3  an entry is never a turn: not in `/api/turns`, never a `turn` event,
       and the page draws it as a chip, never through `onRow`

The entries are the faculty's own: every one is written by
`Subconscious.apply`, the one writer, and the instant each arm runs on is a
seeded row's `ts`, never typed. Fixture text only.
"""

from __future__ import annotations

import asyncio
import importlib
import re
from typing import Any

import pytest
from mind.common import epoch, iso

from . import test_console_api as _console_api
from .test_console_api import CONVERSATION_SESSION, REPO_ROOT, auth

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

THOUGHT = "the green mug on the desk is new since this morning"
QUIET = "nothing worth a thought in the hallway"


def _sc():
    return importlib.import_module("brain.mind_loop.subconscious")


class _Mind:
    def __init__(self, store, now: float) -> None:
        from brain.mind_loop.loop import MindConfig

        self.store = store
        self.gateway = None
        self.config = MindConfig(subconscious=True, session_id="bench-593")
        self._now = now
        self.camera_config = None

    def now(self) -> float:
        return self._now


def _turn(store, text: str = "is that a new mug") -> float:
    """One conversation turn, and ITS OWN instant: the period the log shows
    begins here, and every arm below runs on it."""
    row_id = store.append("turns", {
        "session_id": CONVERSATION_SESSION, "turn_seq": 90, "role": "user",
        "text": text, "source": "web"}, writer="test")
    at = epoch(store.query("turns", where={"id": row_id}, limit=1)[0]["ts"])
    assert at, "the seeded turn carries a readable ts"
    return float(at)


def _faculty(store, now: float):
    store.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan"}, writer="test")
    store.set("state", "room_now", {"json": {
        "ts": iso(now), "camera_ok": True, "people": 1, "names": ["Ryan"],
        "unknowns": 0}}, writer="test")
    return _sc().Subconscious(_Mind(store, now), onset=lambda: (False, 1),
                              speaking=lambda: False,
                              room_text=lambda _now: "ROOM: Ryan at the desk")


def _event(store):
    from mind.common import append_ledger

    sc = _sc()
    text = "a green mug appears on the desk"
    row = append_ledger(store, "perception", {"event": "sev_event", "emitted": True,
                                              "text": text, "salience": 0.7}, writer="test")
    return sc.Event(sc.EV_SEV, "ledger", int(row), text, 0.7, 0.0, labels=("mug",))


def _write(fac, store, state: dict, *, kind: str, strength: int, text: str, now: float):
    thought = _sc().Thought(text, kind, strength, "mug", "")
    fac.apply(state, thought, [_event(store)], now=now, frame=False)
    fac._save(state)


def _drain(subscriber) -> list[Any]:
    return asyncio.run(subscriber.get(0.01))


# --------------------------------------------- 1: pushed once, while connected


def test_an_entry_written_while_a_console_is_connected_is_pushed_ONCE(app, seeded) -> None:
    """WHAT REDS THIS (the pre-fix code): no event carried an entry; the page
    saw one only at a reload."""
    bus = app.state.console.bus
    #: The `/events` route's own default scope: the conversation.
    connected = bus.subscribe(sessions=frozenset({CONVERSATION_SESSION}))
    now = _turn(seeded)
    fac = _faculty(seeded, now)
    state: dict[str, Any] = {}

    _write(fac, seeded, state, kind="notice", strength=6, text=THOUGHT, now=now)
    _write(fac, seeded, state, kind="nothing", strength=0, text=QUIET, now=now + 1)

    got = [e for e in _drain(connected) if e.name == "noticed"]
    #: BRIEF 635 (withdrawing 622's): `nothing` is not pushed (635's test).
    assert [e.data["kind"] for e in got] == ["notice"], [e.data for e in got]
    pushed = got[0].data
    assert pushed["thought"] == THOUGHT and pushed["kind"] == "notice"
    assert pushed["strength"] == 6 and pushed["at"] == pytest.approx(now)
    assert isinstance(pushed["id"], int) and pushed["ts"]
    #: A later write elsewhere does not push it again.
    seeded.append("ledger", {"source": "appraiser", "json": {"event": "other"}},
                  writer="test")
    assert [e for e in _drain(connected) if e.name == "noticed"] == []


# ------------------------------------- 2: a reset does not empty his view


def test_after_reset_stream_the_load_still_returns_the_earlier_entries(
        client, seeded) -> None:
    """WHAT REDS THIS: the load read `state`'s stream, so a reset (the room
    emptied, or the budget spent) emptied the chips of a visit that happened."""
    now = _turn(seeded)
    fac = _faculty(seeded, now)
    state: dict[str, Any] = {}
    _write(fac, seeded, state, kind="notice", strength=6, text=THOUGHT, now=now)
    _write(fac, seeded, state, kind="nothing", strength=0, text=QUIET, now=now + 1)

    fac.reset_stream(state, now + 2)
    fac._save(state)
    #: The model's side is unchanged: the stream IS empty after the reset.
    assert _sc().stream_view(seeded) == []

    got = client.get("/api/mind/inner_life", headers=auth(),
                     params={"session": "inner_life", "limit": 40}).json()
    chips = got["subconscious"]
    assert [c["thought"] for c in chips] == [THOUGHT], chips
    from brain.console import mind_views

    assert (mind_views.NOTICED_SOURCE, mind_views.NOTICED_EVENT) == (
        _sc().LEDGER_SOURCE, _sc().LEDGER_EVENT)
    assert mind_views.NOTICED_NOTHING == _sc().KIND_NOTHING
    #: BRIEF 635 (withdrawing 622's): `nothing` is not drawn: not returned.
    assert all(c["kind"] != "nothing" for c in chips)
    assert chips[0]["at"] == pytest.approx(now) and chips[0]["ts"]


# ----------------------------------------------- 3: an entry is never a turn


def test_an_entry_is_never_returned_by_the_turns_query_nor_drawn_as_one(
        app, client, seeded) -> None:
    bus = app.state.console.bus
    connected = bus.subscribe(sessions=None)
    now = _turn(seeded)
    fac = _faculty(seeded, now)
    _write(fac, seeded, {}, kind="notice", strength=6, text=THOUGHT, now=now)

    for session in ("all", "conversation", "inner_life"):
        turns = client.get("/api/turns", headers=auth(),
                           params={"session": session, "limit": 200}).json()["turns"]
        assert all(THOUGHT not in str(r.get("text")) for r in turns), session
    events = _drain(connected)
    assert all(THOUGHT not in str(e.data) for e in events if e.name == "turn")
    assert [e.name for e in events if THOUGHT in str(e.data)] == ["noticed"]

    #: The page: the live `noticed` handler draws a chip, never a turn row.
    page = (REPO_ROOT / "console" / "index.html").read_text(encoding="utf-8")
    listened = page.split('for (const name of ["hello"', 1)[1].split("]) {", 1)[0]
    assert '"noticed"' in listened, "the EventSource must listen for the name"
    (sub,) = re.findall(r'stream\.on\("noticed", keep\(d => ([^)]*\))', page)
    assert "onRow" not in sub and "onNoticed" in sub
    #: 634: `onNoticed` and the two helpers it draws with.
    body = page.split("    noticedLine(sc) {", 1)[1].split(
        "\n    //: TASK 191: THE PASSES", 1)[0]
    assert "mchip sc" in body and "onRow" not in body and "bubble(" not in body
    assert '"nothing"' in body, "a `nothing` entry is refused by the drawer too (635)"
