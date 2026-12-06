"""622: the log shows every noticed entry -- what 635 kept of it.

`docs/tasks/622-the-log-shows-every-noticed-entry.md`; personality.md section
11 (watching the mind work: the console). 622 drew every kind, `nothing` and
`said` included. BRIEF 635 (decision 235, withdrawing 221: "I don't think I
want these noticed said nothing lines at all") stopped drawing those two;
its own tests (test_635) hold that. What stands of 622, tested here:

    3  a reload shows the same entries, in time order, as the live view
    4  a long run of noticed lines costs the log none of its turns

The drawing is tested on the page's source, as test_593 and test_console_spa
do (the repo has no JS runtime in its tests). Every instant is the store's
own stamp (a stepped clock seam, never a literal); fixture text only.
"""

from __future__ import annotations

import asyncio
import importlib
import itertools
import json
import re
import time
from typing import Any

import pytest
from mind.common import append_ledger, epoch, iso

from . import test_console_api as _console_api
from .test_593_the_noticed_chips_arrive_as_they_happen import _faculty, _write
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
BEFORE = "the lamp by the window is on"
REPLY = "It is new, I spotted it this morning."


def _sc():
    return importlib.import_module("brain.mind_loop.subconscious")


@pytest.fixture
def stepped(monkeypatch):
    """The store's stamp, one second apart per write, from the clock's own
    now: rows written in order are stamped in order, never on a tie."""
    from brain.store import store as store_mod

    base = time.time()
    steps = itertools.count(1)
    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(base + next(steps)))


def _exchange(store) -> tuple[float, int]:
    """His turn and the robot's spoken reply to it. Returns his turn's own
    instant (every pass below runs on it) and the reply's turn id."""
    store.append("turns", {
        "session_id": CONVERSATION_SESSION, "turn_seq": 91, "role": "user",
        "text": "is that a new mug", "source": "web", "run_id": "run-622"},
        writer="test")
    reply = store.append("turns", {
        "session_id": CONVERSATION_SESSION, "turn_seq": 92, "role": "assistant",
        "text": REPLY, "run_id": "run-622"}, writer="test")
    (row,) = store.query("turns", where={"id": reply}, limit=1)
    at = epoch(row["ts"])
    assert at, "the seeded reply carries a readable ts"
    return float(at), int(reply)


def _state(store) -> dict[str, Any]:
    """The faculty's state with its heard cursor at the store's newest turn:
    the fixture's own reply was heard before this test began."""
    (row,) = store.query("turns", order="id desc", limit=1)
    return {"said_through": int(row["id"])}


def _hear(fac, store, state: dict, now: float) -> int:
    """The faculty hears its own reply, as `pass_once` does."""
    talk = _sc().exchange(store, now, session=CONVERSATION_SESSION)
    return fac.hear_own(state, talk)


def _noticed(subscriber) -> list[dict[str, Any]]:
    return [e.data for e in asyncio.run(subscriber.get(0.01)) if e.name == "noticed"]


def _load(client, limit: int) -> list[dict[str, Any]]:
    got = client.get("/api/mind/inner_life", headers=auth(),
                     params={"session": "inner_life", "limit": limit})
    assert got.status_code == 200, got.text
    return got.json()["subconscious"]


def _page() -> str:
    return (REPO_ROOT / "console" / "index.html").read_text(encoding="utf-8")


# --------------------------------------------- 3: a reload is the live view


def test_a_reload_shows_the_same_entries_as_the_live_view(
        app, client, seeded, stepped) -> None:
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    state = _state(seeded)
    now, _ = _exchange(seeded)
    fac = _faculty(seeded, now)
    assert _hear(fac, seeded, state, now) == 1
    _write(fac, seeded, state, kind="feel", strength=4, text=BEFORE, now=now + 1)
    _write(fac, seeded, state, kind="notice", strength=6, text=THOUGHT, now=now + 2)

    live = json.loads(json.dumps(_noticed(connected)))
    #: BRIEF 635: the `said` it heard and any `nothing` are in neither.
    assert sorted(e["kind"] for e in live) == ["feel", "notice"], live
    loaded = _load(client, limit=2)
    assert [e["at"] for e in loaded] == sorted(e["at"] for e in loaded)
    assert loaded == sorted(live, key=lambda e: e["at"])


# ------------------------- 4: a long run of noticed lines costs the log no turns


STRETCH = 350


def test_a_long_stretch_of_noticed_lines_keeps_every_turn_the_log_showed(
        client, seeded, stepped) -> None:
    """WHAT REDS THIS (d494ac9d): every entry drawn into a log whose budget
    (`opts.max`, 300 nodes) counted them, so a long stretch pushed his turns
    and the robot's off the top. The budget is turns. 635: the stretch is of
    drawn lines, each different so none folds (`nothing` is not drawn)."""
    now, _ = _exchange(seeded)
    turns = client.get("/api/turns", headers=auth(),
                       params={"session": "conversation", "limit": 40}).json()["turns"]
    for i in range(STRETCH):
        append_ledger(seeded, _sc().LEDGER_SOURCE, {
            "event": _sc().LEDGER_EVENT, "kind": "notice", "strength": 3,
            "thought": f"{THOUGHT}, look {i}", "at": now + 1 + i}, writer="test")
    #: The server: the same turns, and every entry of the period, unfolded.
    after = client.get("/api/turns", headers=auth(),
                       params={"session": "conversation", "limit": 40}).json()["turns"]
    assert [t["id"] for t in after] == [t["id"] for t in turns]
    chips = _load(client, limit=len(turns))
    assert len(chips) == STRETCH and len({c["fold"] for c in chips}) == STRETCH
    assert STRETCH > 300, "more noticed lines than the log's whole budget"
    #: The page: only a turn's bubble counts against the budget, and no
    #: noticed line is one.
    put = _page().split("  const put = (node, follow) => {", 1)[1].split("\n  };", 1)[0]
    (budget,) = re.findall(r"while \((.*)\) log\.removeChild\(log\.firstChild\)", put)
    assert '":scope > .msg"' in budget and "children.length" not in budget, budget
    #: 634: `onNoticed` and the two helpers it draws with.
    body = _page().split("    noticedLine(sc) {", 1)[1].split(
        "\n    //: TASK 191: THE PASSES", 1)[0]
    assert '"msg' not in body and "bubble(" not in body
