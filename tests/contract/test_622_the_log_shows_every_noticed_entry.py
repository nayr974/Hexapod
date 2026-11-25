"""622: the log shows every noticed entry.

`docs/tasks/622-the-log-shows-every-noticed-entry.md`; personality.md section
11 (watching the mind work: the console). HIS WORDS: "Yes, I want those
entries in the log." 593 drew the subconscious's entries from its ledger row
and stopped drawing two kinds: `nothing` (it came up with nothing) and `said`
(the robot's own spoken line, heard into the stream).

    1  a `nothing` entry and a `said` entry each reach `/api/events` ONCE,
       and the page draws every kind (`nothing` one quiet line, `said` beside
       the turn that spoke it)
    2  on load `nothing` comes from the ledger and `said` from the robot's
       own turns, since the oldest shown turn; no row carries a `said`
    3  a reload shows the same entries, in time order, as the live view
    4  a long quiet stretch costs the log none of its turns

No new row or field (planning's ruling (b)): a `said` entry is live the
faculty's own stream entry (`Subconscious.hear_own`, on its state row's
write) and on load the robot's turn itself. The drawing is tested on the
page's source, as test_593 and test_console_spa do (the repo has no JS
runtime in its tests). Every instant is the store's own stamp (a stepped
clock seam, never a literal); fixture text only.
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
from mind.common import append_ledger, epoch, iso, write_state

from .test_593_the_noticed_chips_arrive_as_they_happen import _faculty, _write
from .test_console_api import CONVERSATION_SESSION, REPO_ROOT, auth

QUIET = "nothing worth a thought in the hallway"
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


# ------------------------------------------- 1: each pushed once, and drawn


def test_a_nothing_and_a_said_entry_each_reach_the_stream_ONCE(
        app, seeded, stepped) -> None:
    """WHAT REDS THIS (593's code): the tap refused `nothing`, and nothing
    pushed the robot's spoken line, so neither kind was ever pushed."""
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    state = _state(seeded)
    now, reply = _exchange(seeded)
    fac = _faculty(seeded, now)

    assert _hear(fac, seeded, state, now) == 1
    _write(fac, seeded, state, kind="nothing", strength=0, text=QUIET, now=now + 1)

    got = _noticed(connected)
    assert sorted(e["kind"] for e in got) == ["nothing", "said"], got
    (said,) = [e for e in got if e["kind"] == "said"]
    (nothing,) = [e for e in got if e["kind"] == "nothing"]
    assert said["turn_id"] == reply and said["at"] == pytest.approx(now)
    assert said["ts"] == iso(now), "tied to the turn: its own stamp"
    assert nothing["thought"] == QUIET and nothing["at"] == pytest.approx(now + 1)

    #: Heard again, it is not said again; the next entry pushes itself alone.
    assert _hear(fac, seeded, state, now + 2) == 0
    _write(fac, seeded, state, kind="notice", strength=6, text=THOUGHT, now=now + 2)
    assert [e["kind"] for e in _noticed(connected)] == ["notice"]


def _page() -> str:
    return (REPO_ROOT / "console" / "index.html").read_text(encoding="utf-8")


def test_the_page_draws_every_kind_and_tells_them_apart() -> None:
    """WHAT REDS THIS: `onNoticed` returned on `nothing` before drawing, and
    had no `said` line."""
    #: 634: `onNoticed` and the two helpers it draws with.
    body = _page().split("    noticedLine(sc) {", 1)[1].split(
        "\n    //: TASK 191: THE PASSES", 1)[0]
    #: No kind is refused: the only early return is the missing entry, and
    #: the id seen twice.
    assert not re.search(r'kind\s*===\s*"nothing"\s*\)\s*return', body)
    assert not re.search(r'kind\s*===\s*"said"\s*\)\s*return', body)
    #: `nothing`: one quiet line of its own class.
    assert re.search(r'"nothing"[^\n]*\n[^\n]*"mchip sc quiet"', body), body
    #: `said`: its own class, named by the turn, and put beside that turn's
    #: bubble, which `onRow` marks with its id.
    assert re.search(r'"said"[^\n]*\n[^\n]*"mchip sc said"', body), body
    assert 'data-turn="' in body and "sc.turn_id" in body and ".after(" in body
    row = _page().split("    onRow(row) {", 1)[1].split("\n    },", 1)[0]
    assert "dataset.turn = row.id" in row


# ----------------------- 2: on load, `nothing` from the ledger, `said` from turns


def test_on_load_nothing_comes_from_the_ledger_and_said_from_the_turns(
        client, seeded, stepped) -> None:
    """WHAT REDS THIS: the load dropped `nothing` and had no `said`; then
    (d494ac9d) the `said` was read from a field on the ledger row."""
    #: An exchange and an entry from BEFORE the shown period: not in it.
    first, first_reply = _exchange(seeded)
    _write(_faculty(seeded, first), seeded, {}, kind="notice", strength=6,
           text=BEFORE, now=first)

    now, reply = _exchange(seeded)
    #: The faculty never hears this reply: on load it is the turn's own.
    _write(_faculty(seeded, now), seeded, {}, kind="nothing", strength=0,
           text=QUIET, now=now + 1)
    write_state(seeded, _sc().STATE, {}, writer="test")
    rows = seeded.query("ledger", where={"source": _sc().LEDGER_SOURCE})
    assert rows and all("said" not in (r["json"] if isinstance(r["json"], dict)
                                       else json.loads(r["json"])) for r in rows)

    #: The newest two conversation turns: the second exchange.
    chips = _load(client, limit=2)
    assert [c["kind"] for c in chips] == ["said", "nothing"], chips
    said, nothing = chips
    assert said["turn_id"] == reply and said["ts"] == iso(now)
    (turn,) = seeded.query("turns", where={"id": reply}, limit=1)
    assert turn["role"] == "assistant" and said["ts"] == turn["ts"]
    (row,) = seeded.query("ledger", where={"id": nothing["id"]}, limit=1)
    payload = row["json"] if isinstance(row["json"], dict) else json.loads(row["json"])
    assert payload["event"] == _sc().LEDGER_EVENT and payload["thought"] == QUIET
    from brain.console import mind_views

    assert mind_views.NOTICED_STATE == _sc().STATE
    #: A wider period takes the earlier ones back, in time order.
    wide = _load(client, limit=4)
    assert [(c["kind"], c.get("turn_id")) for c in wide] == [
        ("notice", None), ("said", first_reply), ("said", reply), ("nothing", None)]


# --------------------------------------------- 3: a reload is the live view


def test_a_reload_shows_the_same_entries_as_the_live_view(
        app, client, seeded, stepped) -> None:
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    state = _state(seeded)
    now, _ = _exchange(seeded)
    fac = _faculty(seeded, now)
    assert _hear(fac, seeded, state, now) == 1
    _write(fac, seeded, state, kind="nothing", strength=0, text=QUIET, now=now + 1)
    _write(fac, seeded, state, kind="notice", strength=6, text=THOUGHT, now=now + 2)

    live = json.loads(json.dumps(_noticed(connected)))
    assert sorted(e["kind"] for e in live) == ["nothing", "notice", "said"], live
    loaded = _load(client, limit=2)
    assert [e["at"] for e in loaded] == sorted(e["at"] for e in loaded)
    assert loaded == sorted(live, key=lambda e: e["at"])


# ------------------------------- 4: a quiet stretch costs the log no turns


QUIET_STRETCH = 350


def test_a_long_quiet_stretch_keeps_every_turn_the_log_showed(
        client, seeded, stepped) -> None:
    """WHAT REDS THIS (d494ac9d): every entry drawn into a log whose budget
    (`opts.max`, 300 nodes) counted them, so a quiet stretch pushed his turns
    and the robot's off the top. The budget is turns, as before 622 when
    `nothing` was not drawn."""
    now, _ = _exchange(seeded)
    turns = client.get("/api/turns", headers=auth(),
                       params={"session": "conversation", "limit": 40}).json()["turns"]
    for i in range(QUIET_STRETCH):
        append_ledger(seeded, _sc().LEDGER_SOURCE, {
            "event": _sc().LEDGER_EVENT, "kind": "nothing", "strength": 0,
            "thought": QUIET, "at": now + 1 + i}, writer="test")
    #: The server: the same turns, and every quiet entry of the period.
    after = client.get("/api/turns", headers=auth(),
                       params={"session": "conversation", "limit": 40}).json()["turns"]
    assert [t["id"] for t in after] == [t["id"] for t in turns]
    chips = _load(client, limit=len(turns))
    assert sum(c["kind"] == "nothing" for c in chips) == QUIET_STRETCH
    assert QUIET_STRETCH > 300, "more quiet lines than the log's whole budget"
    #: The page: only a turn's bubble counts against the budget, and no
    #: noticed line is one.
    put = _page().split("  const put = (node, follow) => {", 1)[1].split("\n  };", 1)[0]
    (budget,) = re.findall(r"while \((.*)\) log\.removeChild\(log\.firstChild\)", put)
    assert '":scope > .msg"' in budget and "children.length" not in budget, budget
    #: 634: `onNoticed` and the two helpers it draws with.
    body = _page().split("    noticedLine(sc) {", 1)[1].split(
        "\n    //: TASK 191: THE PASSES", 1)[0]
    assert '"msg' not in body and "bubble(" not in body
