"""634: the log folds what repeats.

`docs/tasks/634-the-log-folds-what-repeats.md`; personality.md section 11
(the console). HIS WORDS: "no I would not like consequtive nothing lines or
things that repeat over and over". A run of CONSECUTIVE entries that are the
same thing is drawn as ONE line with its count and the first and last times;
any other entry (a turn, a different thought) ends it; nothing is removed
from the store and no row is changed.

    1  twelve consecutive identical rows draw one line reading 12
    2  a turn in the middle makes two lines
    3  three identical noticed lines fold; two different ones do not
    4  a live entry after a folded run of its like raises its count, adding
       no node
    5  the load and the live push give the same nodes for the same rows
    6  a click lists the members, each with its time

HOW THE PAGE'S LOGIC IS TESTED (the repo has no JS runtime in its tests, as
test_593 and test_622 say): what makes two entries THE SAME THING is the
server's `mind_views.fold_key`, carried as `fold` on every entry by the ONE
serializer both the live push (`events.noticed_tap`) and the load use, so it
runs here for real. The page's drawing rule is one comparison (`fold` equal
and the run still the log's last node), pinned on the page's source below and
modelled by `_draw`, which these tests drive with the server's real entries.
Every instant is the clock seam's own step (never a literal); fixture text.

BRIEF 635 (decision 235) stopped drawing `nothing` (its rows were 634's
measured runs), so the runs here are of a drawn kind; test_635 holds that a
`nothing` row draws no node and that an identical adjacent pair still folds.
"""

from __future__ import annotations

import asyncio
import itertools
import time
from collections.abc import Callable
from typing import Any

import pytest
from mind.common import append_ledger, iso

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

SOURCE = "appraiser"
EVENT = "subconscious.thought"
SCENES = [f"he reads line {i} of the page on the screen" for i in range(12)]
#: One noticed line, repeated: what a run of 634's folds is made of.
SAME = "he is reading the page on the screen"


@pytest.fixture
def tick(monkeypatch) -> Callable[[], float]:
    """One clock, stepped a second per read, from the clock's own now: the
    store's stamps and the entries' `at` share it, so the order rows are
    written in is the order they are drawn in, never a tie."""
    from brain.store import store as store_mod

    base = time.time()
    steps = itertools.count(1)

    def step() -> float:
        return base + next(steps)

    monkeypatch.setattr(store_mod, "utcnow", lambda: iso(step()))
    return step


def _turn(store, text: str = "what are you looking at") -> None:
    store.append("turns", {
        "session_id": CONVERSATION_SESSION, "turn_seq": 1, "role": "user",
        "text": text, "source": "web"}, writer="test")


def _entry(store, tick, kind: str, thought: str) -> int:
    return int(append_ledger(store, SOURCE, {
        "event": EVENT, "kind": kind, "strength": 0 if kind == "nothing" else 6,
        "thought": thought, "at": tick()}, writer="test"))


def _load(client, turns: int) -> tuple[list[dict], list[dict]]:
    """The page's two load reads: the turns and the noticed entries."""
    got = client.get("/api/mind/inner_life", headers=auth(),
                     params={"session": "inner_life", "limit": turns})
    assert got.status_code == 200, got.text
    rows = client.get("/api/turns", headers=auth(),
                      params={"session": "conversation", "limit": turns}).json()["turns"]
    return rows, got.json()["subconscious"]


def _merged(turns: list[dict], entries: list[dict]) -> list[tuple[str, dict]]:
    """`history`'s merge: every item by its stamp, oldest first."""
    items = [(t["ts"], 0, ("turn", t)) for t in turns]
    items += [(iso(e["at"]), 2, ("noticed", e)) for e in entries]
    return [i[2] for i in sorted(items, key=lambda i: (i[0], i[1]))]


def _draw(items: list[tuple[str, dict]], log: list[dict] | None = None) -> list[dict]:
    """The page's `onNoticed` rule, as the source test below pins it: an
    entry whose `fold` equals the open run's while that run is the log's LAST
    node joins it; anything else is a node of its own (and ends the run)."""
    log = [] if log is None else log
    for what, d in items:
        last = log[-1] if log else None
        if (what == "noticed" and d.get("fold") and last is not None
                and last.get("key") == d.get("fold")):
            last["members"].append(d)
            continue
        log.append({"turn": d["id"]} if what == "turn"
                   else {"key": d.get("fold"), "members": [d]})
    return log


def _nodes(log: list[dict]) -> list[Any]:
    return [n["turn"] if "turn" in n else (n["key"], [m["id"] for m in n["members"]])
            for n in log]


def _page() -> str:
    return (REPO_ROOT / "console" / "index.html").read_text(encoding="utf-8")


def _method(name: str) -> str:
    return _page().split("    " + name + " {", 1)[1].split("\n    },", 1)[0]


# --------------------------------------- 1: twelve identical rows, one line


def test_twelve_consecutive_identical_rows_draw_one_line_reading_12(
        client, seeded, tick) -> None:
    """WHAT REDS THIS (622's code): each entry drew its own line, so twelve
    rows that are the same thing were twelve lines."""
    _turn(seeded)
    ids = [_entry(seeded, tick, "notice", SAME) for _ in range(12)]
    log = _draw(_merged(*_load(client, turns=1)))
    runs = [n for n in log if "members" in n]
    assert len(runs) == 1, _nodes(log)
    (run,) = runs
    assert [m["id"] for m in run["members"]] == ids and len(run["members"]) == 12
    #: The line reads its count and the first and last member's times.
    add = _method("foldNode(sc)")
    assert '" ×" + ms.length' in add
    assert 'at(ms[0], 16) + " to " + at(m, 16)' in add


# -------------------------------------------- 2: a turn ends the run


def test_a_turn_in_the_middle_makes_two_lines(client, seeded, tick) -> None:
    _turn(seeded)
    first = [_entry(seeded, tick, "notice", SAME) for _ in range(6)]
    _turn(seeded, "are you still there")
    second = [_entry(seeded, tick, "notice", SAME) for _ in range(6)]
    turns, entries = _load(client, turns=2)
    log = _draw(_merged(turns, entries))
    older, newer = sorted(t["id"] for t in turns)
    key = entries[0]["fold"]
    assert _nodes(log) == [older, (key, first), newer, (key, second)]
    #: The page: a run continues only while it is the LAST node, so a turn's
    #: bubble (or a pass, a chip, any line) drawn after it ends it.
    body = _method("onNoticed(sc)")
    assert "run.node === log.lastElementChild" in body
    assert "run.key === sc.fold" in body


# ------------------------------ 3: identical lines fold, different ones do not


def test_three_identical_noticed_lines_fold_and_two_different_do_not(
        client, seeded, tick) -> None:
    from brain.console.mind_views import fold_key

    _turn(seeded)
    same = [_entry(seeded, tick, "notice", t) for t in (
        "the green mug is back on the desk", "The green  mug is back on the DESK",
        "  the green mug is back on the desk ")]
    other = [_entry(seeded, tick, "notice", t) for t in (
        "the lamp by the window is on", "the lamp by the door is on")]
    log = _draw(_merged(*_load(client, turns=1)))
    runs = [n for n in log if "members" in n]
    assert [[m["id"] for m in n["members"]] for n in runs] == [same, other[:1], other[1:]]
    #: The same kind is required as well as the same text.
    assert fold_key({"kind": "feel", "thought": "x"}) != fold_key(
        {"kind": "notice", "thought": "x"})
    #: An entry with no kind never folds.
    assert fold_key({"thought": "x"}) is None


# -------------------------------- 4: a live entry raises the count in place


def _live(subscriber) -> list[dict[str, Any]]:
    return [e.data for e in asyncio.run(subscriber.get(0.01)) if e.name == "noticed"]


def test_a_live_entry_after_a_folded_run_of_its_like_raises_its_count(
        app, client, seeded, tick) -> None:
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    _turn(seeded)
    ids = [_entry(seeded, tick, "notice", SAME) for _ in range(3)]
    log = _draw(_merged(*_load(client, turns=1)))
    assert len(log) == 2, _nodes(log)
    _live(connected)
    late = _entry(seeded, tick, "notice", SAME)
    (pushed,) = _live(connected)
    assert pushed["id"] == late
    _draw([("noticed", pushed)], log)
    assert len(log) == 2 and [m["id"] for m in log[-1]["members"]] == [*ids, late]
    #: The page: the raise path returns before `put`, so no node is added.
    body = _method("onNoticed(sc)")
    raise_path = body.split("run.node === log.lastElementChild", 1)[1].split("return;", 1)[0]
    assert "run.add(sc)" in raise_path and "put(" not in raise_path


# ------------------------------------- 5: load and live give the same nodes


def test_load_and_live_give_the_same_nodes_for_the_same_rows(
        app, client, seeded, tick) -> None:
    connected = app.state.console.bus.subscribe(
        sessions=frozenset({CONVERSATION_SESSION}))
    _turn(seeded)
    for kind, text in [("wonder", SCENES[0]), ("wonder", SCENES[0]),
                       ("notice", "the green mug"), ("notice", "The Green Mug"),
                       ("feel", "the green mug"), ("wonder", SCENES[2])]:
        _entry(seeded, tick, kind, text)
    live = _live(connected)
    _, loaded = _load(client, turns=1)
    assert [e["fold"] for e in live] == [e["fold"] for e in loaded]
    assert _nodes(_draw([("noticed", e) for e in live])) == _nodes(
        _draw([("noticed", e) for e in loaded]))
    assert len(_draw([("noticed", e) for e in live])) == 4
    #: ONE drawing function: the load's merge and the live stream both call
    #: `onNoticed`, and only it builds a noticed node.
    page = _page()
    assert "() => t.onNoticed(sc)]" in page
    assert 'stream.on("noticed", keep(d => t.onNoticed(d)))' in page
    assert page.count("t.foldNode(") == 1 and "t.foldNode(" in _method("onNoticed(sc)")


# ------------------------------------------ 6: a click lists the members


def test_a_click_lists_the_members_with_their_times(client, seeded, tick) -> None:
    _turn(seeded)
    for _ in range(4):
        _entry(seeded, tick, "notice", SAME)
    log = _draw(_merged(*_load(client, turns=1)))
    (run,) = [n for n in log if "members" in n]
    ats = [m["at"] for m in run["members"]]
    assert len(ats) == 4 and ats == sorted(ats) and len(set(ats)) == 4
    node = _method("foldNode(sc)")
    #: Each member is a line of its own, its time first, inside the folded
    #: node (never a log child: the budget counts a run as one node).
    assert ('body.appendChild(el("div", { class: "foldmember" }, '
            'at(m) + " · " + t.noticedLine(m)));') in node
    assert 'body.prepend(el("div", { class: "foldmember" }, at(ms[0])' in node
    assert "put(" not in node
    #: The click opens it, and the open node shows its members.
    assert ('addEventListener("click", () => { if (node.run.members.length > 1) '
            'node.classList.toggle("open"); });') in node
    assert ".mchip.sc.fold.open .foldbody{display:block}" in _page()
    assert ".mchip.sc .foldbody{display:none" in _page()
