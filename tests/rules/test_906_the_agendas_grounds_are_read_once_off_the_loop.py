"""BRIEF 906: the agenda's grounds are never read on the loop, and never one
store read per ground per item.

Live 12-08 21:55:32Z the loop froze 143.6 s in `subconscious.filed_by_met` ->
`want_mark` -> `agenda.load` -> `talk_items.stamp` -> `ground_of` ->
`telling.all_grounds` -> `_finding_grounds` -> `telling.his_turn` ->
`store.query`, `_query` x5,548: 887's first touch read every cited turn of
every finding item one by one, on the loop. At 21:54:27Z `attention.connect`
-> `curiosity.open_rows` -> `residents.read_curiosities` held it 1,031 ms
under the same pass's `apply`.

* (a) the pass's mark and filing (`_filed_off_loop`) and its effects
  (`apply`) are awaited on a worker thread, and the inner life's pass builds
  its frame (`agenda.raised_block`) there too; a census holds that no
  loop-run code reaches `agenda.load` or `telling._grounds`;
* (b) `talk_items.stamp` reads the unstamped items' grounds together
  (`talk_items.OnePass`): a bounded number of reads for 500 items of 20
  grounds each, the same stamps as the per-item read, and no stamped item
  read again;
* (c) a slow load inside the pass does not hold the loop (a ticker beside it).

The day is the store's own clock: every time is derived from the rows the
test seeds.
"""

from __future__ import annotations

import ast
import pathlib
import time
from typing import Any

import pytest
from brain.store import Store
from brain.store.read_ahead import on_the_loop
from mind.common import epoch, write_state

from mind import agenda, goals, talk_items
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
WRITER = "test.906"
SESSION = "reachy"

#: 500 items, each resting on 20 cited turns (19 of the robot's, then his).
GOALS = 25
FINDINGS = 20
CITES = 20
#: The reads one stamp of all 500 may make: the agenda's learning passes
#: (the goals row, then the turns in one `IN` per 500 ids) and the replies.
READS_BOUND = 12


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-906.db") as handle:
        yield handle


class Counted:
    """The real store, counting every read made through it."""

    def __init__(self, real: Any) -> None:
        self._real = real
        self.reads = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def query(self, *args: Any, **kwargs: Any) -> Any:
        self.reads += 1
        return self._real.query(*args, **kwargs)

    def get(self, *args: Any, **kwargs: Any) -> Any:
        self.reads += 1
        return self._real.get(*args, **kwargs)


def _turn(store, role: str, text: str) -> int:
    payload: dict[str, Any] = {"session_id": SESSION, "role": role, "text": text,
                               "run_id": f"r-{role}-{time.monotonic_ns()}"}
    if role == "user":
        payload["source"] = "voice"
        payload["speaker"] = "Ryan"
    else:
        payload["speech_outcome"] = "spoken"
    return int(store.append("turns", payload, writer=WRITER))


def _seed(store) -> tuple[list[dict[str, Any]], float]:
    """GOALS goals of FINDINGS findings each; each goal cites CITES turns, his
    last, so a finding's ground read walks all of them. One item per
    finding, and a connect item on two of his turns per goal."""
    gs, items = [], []
    for g in range(GOALS):
        cites = [_turn(store, "assistant", f"I said a thing {g}.{c}") for c in range(CITES - 1)]
        his = _turn(store, "user", f"Tell me about the thing number {g}")
        cites.append(his)
        ident = f"g906{g:02d}"
        gs.append({"id": ident, "title": f"the thing {g}", "cites": [f"t{c}" for c in cites],
                   goals.FINDINGS_FIELD: [{"n": n, "text": f"finding {n} of thing {g}",
                                           "source": "https://example.org/" + ident}
                                          for n in range(1, FINDINGS + 1)]})
        for n in range(1, FINDINGS + 1):
            items.append({"id": f"finding:{ident}#{n}", "origin": "finding",
                          "store_key": f"{goals.FINDING_KEY_PREFIX}{ident}#{n}",
                          "why": f"finding {n}", "subject": f"the thing {g}"})
        items.append({"id": f"connect:{ident}", "origin": "connect",
                      "why": f"event t{his} met t{cites[0]}: he asked about it",
                      "event_text": "Tell me about it"})
    assert write_state(store, goals.STATE, {"goals": gs, "archived": []}, writer=WRITER)
    row = store.query("turns", where={"id": cites[-1]}, limit=1)[0]
    return items, float(epoch(row["ts"]))


def _findings(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in items if r["origin"] == "finding"]


# ---- (b) one pass -----------------------------------------------------------

def test_five_hundred_items_of_twenty_grounds_stamp_in_a_bounded_number_of_reads(store):
    """RED before 906: 500 x (20 `his_turn` reads + 2 goal loads) = 11,000."""
    items, _at = _seed(store)
    state = {"items": _findings(items)}
    assert len(state["items"]) == GOALS * FINDINGS == 500
    counted = Counted(store)
    assert talk_items.stamp(counted, state) == 500
    assert counted.reads <= READS_BOUND, counted.reads
    for row in state["items"]:
        grounded = row[talk_items.GROUNDED_FIELD]
        assert grounded[talk_items.HELD_KEY] is True
        assert len(grounded[talk_items.TURNS_KEY]) == 1


def test_the_stamps_equal_the_per_item_read_on_a_seeded_store(store):
    """The grounds read together are the grounds read item by item. (Green
    before 906 too, where they WERE read item by item: the guard on (b).)"""
    items, _at = _seed(store)
    state = {"items": [dict(r) for r in items]}
    talk_items.stamp(store, state)
    for row in state["items"]:
        assert row[talk_items.GROUNDED_FIELD] == talk_items.ground_of(store, row), row["id"]
        assert row[talk_items.POINTS_AT_FIELD] == talk_items.points_at(
            talk_items.line_texts(row))


def test_a_second_load_reads_no_stamped_items_grounds(store, monkeypatch):
    """A stamped item is never read again: the second load asks `telling`
    for no grounds, and stamps nothing. (Green before 906 too: the stamps
    were already saved; this holds the batched stamp to it.)"""
    from mind import telling

    items, at = _seed(store)
    assert agenda.save(store, {**agenda.empty_state(), "items": [dict(r) for r in items]})
    first = agenda.load(store, now=at)
    assert all(talk_items.GROUNDED_FIELD in r for r in first["items"])
    asked: list[str] = []
    real = telling._grounds

    def counting(store_: Any, decision: Any, **kw: Any) -> Any:
        asked.append(str(decision.get("agenda_id") or ""))
        return real(store_, decision, **kw)

    monkeypatch.setattr(telling, "_grounds", counting)
    counted = Counted(store)
    again = agenda.load(counted, now=at + 1.0)
    assert asked == []
    was = {r["id"]: r[talk_items.GROUNDED_FIELD] for r in first["items"]}
    assert {r["id"]: r[talk_items.GROUNDED_FIELD] for r in again["items"]} == was


# ---- (a) and (c) the pass, off the loop -------------------------------------

class Spy:
    def __init__(self, real: Any, *, sleep_s: float = 0.0) -> None:
        self.real = real
        self.sleep_s = sleep_s
        self.on_loop = 0
        self.off_loop = 0

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if on_the_loop():
            self.on_loop += 1
        else:
            self.off_loop += 1
        if self.sleep_s:
            time.sleep(self.sleep_s)
        return self.real(*args, **kwargs)


@pytest.mark.asyncio
async def test_the_passes_mark_and_effects_run_off_the_loop(store, monkeypatch):
    """RED before 906: `pass_once` called `filed_by_met` (its `want_mark`
    loads the agenda) and `apply` (attention's connect: the curiosities, the
    pursuit's agenda) on the loop."""
    from tests.rules import test_753_the_subconscious_does_not_repeat_itself as t753

    mod = t753.sc()
    met = Spy(mod.Subconscious.filed_by_met)
    applied = Spy(mod.Subconscious.apply)
    loads = Spy(agenda.load)
    monkeypatch.setattr(mod.Subconscious, "filed_by_met",
                        lambda self, *a, **k: met(self, *a, **k))
    monkeypatch.setattr(mod.Subconscious, "apply",
                        lambda self, *a, **k: applied(self, *a, **k))
    monkeypatch.setattr(agenda, "load", loads)
    fac, _gw, _box = t753._bench(store, [t753.thought("notice", 6, text=t753.WINDOW)])
    await t753._pass(fac, store, "the blinds are open")
    assert met.off_loop == 1 and applied.off_loop == 1, (met.off_loop, applied.off_loop)
    assert met.on_loop == applied.on_loop == loads.on_loop == 0, \
        (met.on_loop, applied.on_loop, loads.on_loop)


@pytest.mark.asyncio
async def test_a_slow_agenda_load_inside_the_pass_does_not_hold_the_loop(store, monkeypatch):
    """(c) RED before 906: a 0.5 s mark held every tick beside it 0.5 s."""
    from tests.rules import test_753_the_subconscious_does_not_repeat_itself as t753
    from tests.rules import test_895_the_last_two_holders_leave_the_loop as t895

    mod = t753.sc()
    slow = Spy(mod.Subconscious.filed_by_met, sleep_s=t895.SLOW_S)
    monkeypatch.setattr(mod.Subconscious, "filed_by_met",
                        lambda self, *a, **k: slow(self, *a, **k))
    fac, _gw, _box = t753._bench(store, [t753.thought("notice", 6, text=t753.WINDOW)])
    t753.present(store, fac.now())
    t753._sev(store, "the blinds are open")
    got = await fac.run()
    assert got["started"], got
    _done, gaps = await t895.ticked(fac._task)
    assert slow.on_loop + slow.off_loop == 1
    t895.assert_loop_free(gaps)


# ---- (a) the census ----------------------------------------------------------

#: What no loop-run code may reach without a worker thread between.
TARGETS = {("agenda", "load"), ("telling", "_grounds")}
#: Reached on the loop by a route that reads nothing there, each with why.
ALLOWED = {
    #: 809/811: inside `serving()` every `agenda.load` is handed the agenda
    #: its worker loaded ahead (`agenda.kept_ahead`); the plain-store branch
    #: is the tests' rigs (`_tick_read_ahead`'s docstring).
    ("moment", "MomentTask._tick_read_ahead"),
    #: 618: `_land` awaits `_file` on a worker thread for every item;
    #: `_landed` calls it itself only for `filed is None`, i.e. no item.
    ("say", "SayTask._land"),
    #: NOT YET OFF THE LOOP, named for its own brief: a relief deliberation's
    #: landing (one per deliberation) offers its converse bid
    #: (`_converse` -> `_bid` -> `agenda.offer`) on the loop; the same landing
    #: starts the goal step's task on the loop (`_step`), so it cannot move
    #: whole. Its bid is a new item: its load stamps that one item only.
    ("activities", "Activities._relief"),
}


def _offloaded(call: ast.Call) -> bool:
    return isinstance(call.func, ast.Attribute) and call.func.attr in (
        "to_thread", "run_in_executor")


def _calls(fn: ast.AST) -> list[ast.Call]:
    """The calls `fn`'s own body makes on its thread: not inside a nested
    def or lambda, nor an argument of `asyncio.to_thread`."""
    out: list[ast.Call] = []

    def walk(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            if isinstance(child, ast.Call):
                if _offloaded(child):
                    continue
                out.append(child)
            walk(child)

    walk(fn)
    return out


def _census() -> list[str]:
    funcs: dict[tuple[str, str], tuple[Any, str, str | None]] = {}
    names: dict[str, dict[str, str]] = {}
    for root in ("brain/src", "mind/src"):
        for path in sorted((REPO / root).rglob("*.py")):
            tree = ast.parse(path.read_text())
            al: dict[str, str] = {}
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom):
                    for a in n.names:
                        al[a.asname or a.name] = a.name
                elif isinstance(n, ast.Import):
                    for a in n.names:
                        al[a.asname or a.name.rpartition(".")[2]] = a.name.rpartition(".")[2]
            names[str(path)] = al
            for n in tree.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    funcs[(path.stem, n.name)] = (n, str(path), None)
                elif isinstance(n, ast.ClassDef):
                    for m in n.body:
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            funcs[(path.stem, f"{n.name}.{m.name}")] = (m, str(path), n.name)

    def resolve(call: ast.Call, mod: str, path: str, cls: str | None):
        f, al = call.func, names[path]
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            if f.value.id == "self" and cls:
                return (mod, f"{cls}.{f.attr}")
            return (al.get(f.value.id, f.value.id), f.attr)
        if isinstance(f, ast.Name):
            if (mod, f.id) in funcs:
                return (mod, f.id)
            return (al[f.id], f.id) if f.id in al else None
        return None

    memo: dict[tuple[str, str], str | None] = {}

    def reach(key: tuple[str, str], stack: tuple = ()) -> str | None:
        if key in TARGETS:
            return ".".join(key)
        if key in memo:
            return memo[key]
        if key in stack or key not in funcs or isinstance(funcs[key][0], ast.AsyncFunctionDef):
            return None
        node, path, cls = funcs[key]
        memo[key] = None
        for c in _calls(node):
            k = resolve(c, key[0], path, cls)
            got = reach(k, (*stack, key)) if k else None
            if got:
                memo[key] = f"{'.'.join(k)} -> {got}" if k not in TARGETS else got
                return memo[key]
        return None

    found = []
    for key, (node, path, cls) in sorted(funcs.items()):
        if not isinstance(node, ast.AsyncFunctionDef) or "brain/src" not in path \
                or key in ALLOWED:
            continue
        for c in _calls(node):
            k = resolve(c, key[0], path, cls)
            got = reach(k) if k else None
            if got:
                found.append(f"{pathlib.Path(path).relative_to(REPO)}:{c.lineno} "
                             f"{key[1]} -> {got}")
    return found


def test_no_loop_run_code_reaches_the_agendas_load_or_the_grounds():
    """RED before 906: `Subconscious.pass_once` -> `filed_by_met` ->
    `want_mark` -> `agenda.load`, and -> `apply` -> `attend` ->
    `attention.connect` -> ... -> `agenda.load`; `InnerLife._pass` ->
    `turn` -> `_frame_for` -> `_raised_block` -> `agenda.load`."""
    assert _census() == []


def test_the_census_sees_a_call_on_the_loop():
    """The census is not blind: the allowed routes do reach the load."""
    global ALLOWED
    held = ALLOWED
    try:
        ALLOWED = set()
        got = _census()
    finally:
        ALLOWED = held
    assert any("MomentTask._tick_read_ahead" in line for line in got), got
