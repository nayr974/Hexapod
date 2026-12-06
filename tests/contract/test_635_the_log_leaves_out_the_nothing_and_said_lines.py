"""635: the log leaves out the nothing and said lines.

`docs/tasks/635-the-log-leaves-out-the-nothing-and-said-lines.md`;
personality.md section 11 (the console); decision 235, which withdraws 221.
HIS WORDS, on seeing 622 and 634 live: "I don't think I want these noticed
said nothing lines at all, I misunderstood what they were in reference to".

    1  a `nothing` row draws no node, live or on load
    2  a robot turn draws its bubble and no said line
    3  a `feel` row still draws
    4  two identical adjacent `notice` rows still fold
    5  no row can draw "noticed · said ? · (nothing)", the line he saw: the
       pre-622 drawer (`noticed · kind strength · thought || "(nothing)"`)
       in a page open from before 622's restart, fed `said` entries (no
       strength, no thought) by the 622 and 634 server

Drawing only: no row is removed or changed, and the subconscious still
writes every entry it makes (the `nothing` rows are asserted present in the
store below). The page's rule is tested as test_634 tests it: the server's
real entries, driven through `_draw` (634's model of `onNoticed`), and the
page's source pinned. Every instant is the store's own stamp or the clock
seam's step, never a literal; fixture text only.
"""

from __future__ import annotations

import asyncio
import importlib
import itertools
import json
import re
import time
from collections.abc import Callable
from typing import Any

import pytest
from mind.common import append_ledger, epoch, iso

from . import test_console_api as _console_api
from .test_593_the_noticed_chips_arrive_as_they_happen import _faculty
from .test_634_the_log_folds_what_repeats import (
    EVENT,
    SOURCE,
    _draw,
    _load,
    _merged,
    _method,
    _nodes,
    _page,
    _turn,
)
from .test_console_api import CONVERSATION_SESSION, auth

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

QUIET = "nothing worth a thought in the hallway"
MUG = "the green mug is back on the desk"


@pytest.fixture
def tick(monkeypatch) -> Callable[[], float]:
    """634's clock: stepped a second per read from the clock's own now, the
    store's stamps and the entries' `at` sharing it, so rows draw in the
    order they are written, never on a tie."""
    from brain.store import store as store_mod

    base = time.time()
    steps = itertools.count(1)

    def step() -> float:
        return base + next(steps)

    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(step()))
    return step


def _sc():
    return importlib.import_module("brain.mind_loop.subconscious")


def _exchange(store) -> tuple[float, int]:
    """His turn and the robot's spoken reply to it: the reply's own instant
    and its turn id."""
    store.append("turns", {
        "session_id": CONVERSATION_SESSION, "turn_seq": 91, "role": "user",
        "text": "is that a new mug", "source": "web", "run_id": "run-635"},
        writer="test")
    reply = store.append("turns", {
        "session_id": CONVERSATION_SESSION, "turn_seq": 92, "role": "assistant",
        "text": "It is new, I spotted it this morning.", "run_id": "run-635"},
        writer="test")
    (row,) = store.query("turns", where={"id": reply}, limit=1)
    at = epoch(row["ts"])
    assert at, "the seeded reply carries a readable ts"
    return float(at), int(reply)


def _live(subscriber) -> list[dict[str, Any]]:
    return [e.data for e in asyncio.run(subscriber.get(0.01)) if e.name == "noticed"]


def _entry(store, tick, kind: str, thought: str) -> int:
    return int(append_ledger(store, SOURCE, {
        "event": EVENT, "kind": kind, "strength": 0 if kind == "nothing" else 6,
        "thought": thought, "at": tick()}, writer="test"))


def _kinds_in_store(store) -> list[str]:
    rows = store.query("ledger", where={"source": SOURCE}, order="id asc")
    return [(r["json"] if isinstance(r["json"], dict) else json.loads(r["json"]))["kind"]
            for r in rows]


def _on_noticed_refuses(kind: str) -> bool:
    """The page's drawer returns before drawing an entry of this kind."""
    body = _method("onNoticed(sc)")
    head = body.split("t.noticed.add", 1)[0]
    return bool(re.search(r'if \(!sc[^\n]*sc\.kind === "' + kind + r'"[^\n]*\) return;', head))


# --------------------------------------- 1: `nothing` draws no node, live or load


def test_a_nothing_row_draws_no_node_live_or_on_load(
        app, client, seeded, tick) -> None:
    """WHAT REDS THIS (622/634's code): `noticed_entry` passed every kind, so
    a `nothing` row was pushed live, returned on load and drawn as a line."""
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    _turn(seeded)
    _live(connected)
    _entry(seeded, tick, "nothing", QUIET)
    _entry(seeded, tick, "nothing", "the hallway is still empty")

    live = _live(connected)
    turns, loaded = _load(client, turns=1)
    assert live == [], live
    assert loaded == [], loaded
    #: Drawn: the turn's bubble and nothing else.
    assert _nodes(_draw(_merged(turns, loaded))) == [turns[0]["id"]]
    #: The store keeps every row the subconscious wrote.
    assert _kinds_in_store(seeded) == ["nothing", "nothing"]
    #: The page refuses one too, should one ever arrive, and has no line for it.
    assert _on_noticed_refuses("nothing")
    assert "mchip sc quiet" not in _page()


# --------------------------------- 2: a robot turn is its bubble, no said line


def test_a_robot_turn_draws_its_bubble_and_no_said_line(
        app, client, seeded) -> None:
    """WHAT REDS THIS (622's code): the faculty hearing its own reply pushed a
    `said` entry live, and the load derived one from the robot's turn."""
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    (newest,) = seeded.query("turns", order="id desc", limit=1)
    #: The fixture's own turns were heard before this test began.
    state: dict[str, Any] = {"said_through": int(newest["id"])}
    now, reply = _exchange(seeded)
    #: The faculty still hears its own reply into its stream (untouched),
    #: and writes its state row, as `pass_once` does.
    fac = _faculty(seeded, now)
    talk = _sc().exchange(seeded, now, session=CONVERSATION_SESSION)
    assert fac.hear_own(state, talk) == 1
    fac._save(state)
    assert any(e.get("said") for e in state["stream"]), "heard into the stream"

    got = [e for e in asyncio.run(connected.get(0.01))]
    assert [e.name for e in got if e.name == "noticed"] == [], [e.data for e in got]
    #: Its bubble is the `turn` event, as it always was.
    assert reply in [e.data.get("id") for e in got if e.name == "turn"]

    loaded = client.get("/api/mind/inner_life", headers=auth(),
                        params={"session": "inner_life", "limit": 2}).json()["subconscious"]
    assert loaded == [], loaded
    turns = client.get("/api/turns", headers=auth(),
                       params={"session": "conversation", "limit": 2}).json()["turns"]
    assert reply in [t["id"] for t in turns]
    #: The page: `onRow` draws the bubble; no drawer makes a said line, and
    #: no turn is marked for one to find.
    row = _method("onRow(row)")
    assert "bubble(row.role" in row and "dataset.turn" not in row
    assert _on_noticed_refuses("said")
    assert "mchip sc said" not in _page() and "data-turn" not in _page()
    from brain.console import events

    assert not hasattr(events, "said_tap")


# ------------------------------------------------- 3: a `feel` row still draws


def test_a_feel_row_still_draws(app, client, seeded, tick) -> None:
    """WHAT REDS THIS (622/634's code): the `nothing` rows around it drew a
    line each, so the feel was one node of three rather than the only one."""
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    _turn(seeded)
    _live(connected)
    _entry(seeded, tick, "nothing", QUIET)
    feel = _entry(seeded, tick, "feel", "a little restless with the room so still")
    _entry(seeded, tick, "nothing", "the hallway is still empty")

    live = _live(connected)
    turns, loaded = _load(client, turns=1)
    assert [e["id"] for e in live] == [feel], live
    assert [e["id"] for e in loaded] == [feel], loaded
    (entry,) = loaded
    assert entry["kind"] == "feel" and entry["fold"]
    assert _nodes(_draw(_merged(turns, loaded))) == [
        turns[0]["id"], (entry["fold"], [feel])]
    assert not _on_noticed_refuses("feel")


# ------------------------------- 4: two identical adjacent `notice` rows fold


def test_two_identical_adjacent_notice_rows_still_fold(
        app, client, seeded, tick) -> None:
    """WHAT REDS THIS (622/634's code): with a `nothing` row between the two
    noticed lines it drew a line of its own and broke the run. Without it the
    two are adjacent in the log, as two adjacent rows are, and fold."""
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    _turn(seeded)
    _live(connected)
    pair = [_entry(seeded, tick, "notice", MUG),
            _entry(seeded, tick, "notice", "The green  mug is back on the DESK")]
    _turn(seeded, "are you still there")
    split = [_entry(seeded, tick, "notice", MUG)]
    _entry(seeded, tick, "nothing", QUIET)
    split.append(_entry(seeded, tick, "notice", MUG))

    live = _live(connected)
    turns, loaded = _load(client, turns=2)
    older, newer = sorted(t["id"] for t in turns)
    key = loaded[0]["fold"]
    want = [older, (key, pair), newer, (key, split)]
    assert _nodes(_draw(_merged(turns, loaded))) == want
    #: The live push carries the same entries the load does.
    assert [e["id"] for e in live] == [e["id"] for e in loaded] == pair + split


# --------------------- 5: no row can draw "noticed · said ? · (nothing)"


THE_FORM = "noticed · said ? · (nothing)"


def _old_line(e: dict[str, Any]) -> str:
    """The pre-622 page's line (593's `onNoticed`, still in any tab opened
    before 622's restart): no `said` branch, no fold, `nothing` alone refused."""
    return ("noticed · " + (e.get("kind") or "?") + " "
            + str(e["strength"] if e.get("strength") is not None else "?")
            + (" · " + e["touches"] if e.get("touches") else "")
            + " · " + (e.get("thought") or "(nothing)"))


def test_no_row_can_draw_the_said_question_nothing_line(app, client, seeded) -> None:
    """WHAT REDS THIS (622/634's code): the robot's turn was sent as a `said`
    entry, live (`said_tap`) and on load (`_said_turns`), with no strength
    and no thought, and a blank-thought row of any kind was sent as itself;
    a page whose drawer predates 622 drew each as THE_FORM, one node apiece
    (it has no fold), on every load of the data."""
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    (newest,) = seeded.query("turns", order="id desc", limit=1)
    state: dict[str, Any] = {"said_through": int(newest["id"])}
    now, _ = _exchange(seeded)
    fac = _faculty(seeded, now)
    talk = _sc().exchange(seeded, now, session=CONVERSATION_SESSION)
    assert fac.hear_own(state, talk) == 1
    fac._save(state)
    #: Every kind the faculty writes, a `said` and no kind at all, each with
    #: no thought to draw.
    for kind in (*_sc().KINDS, "said", None):
        for thought in (None, "", "   "):
            append_ledger(seeded, SOURCE, {"event": EVENT, "kind": kind,
                                           "thought": thought, "at": now},
                          writer="test")
    #: And a `said` that carries its line: still not a drawn kind.
    append_ledger(seeded, SOURCE, {"event": EVENT, "kind": "said", "strength": 1,
                                   "thought": "It is new.", "at": now}, writer="test")
    live = _live(connected)
    loaded = client.get("/api/mind/inner_life", headers=auth(),
                        params={"session": "inner_life", "limit": 2}).json()["subconscious"]
    assert live == [] and loaded == [], (live, loaded)
    #: Whatever is sent, no drawer of any age draws THE_FORM from it.
    assert all(_old_line(e) != THE_FORM for e in live + loaded)
    #: The page: no fallback text for a missing thought, and the drawer
    #: refuses an entry without one.
    body = _page().split("    noticedLine(sc) {", 1)[1].split(
        "\n    //: TASK 191: THE PASSES", 1)[0]
    assert '"(nothing)"' not in body
    head = _method("onNoticed(sc)").split("t.noticed.add", 1)[0]
    assert "!String(sc.thought || \"\").trim()" in head
