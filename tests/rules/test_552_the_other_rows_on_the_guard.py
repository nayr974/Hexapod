"""BRIEF 552: the other state rows a nightly child and the brain both write go
on 551's guard.

551 closed the two-process lost update on `mind.interests` and the page rows
(`Store.set_if`, `mind.common.run_guarded`/`cas_state`) and named the rest.
Here, first, the two rows his tasks and his facts live in: `mind.intentions`
(with its sibling `mind.route_intents_durable`) and `mind.people`.

Every two-process test is two real processes on one tmp sqlite file, held by
an Event handshake, never a clock: writer A (a spawned child) is held just
after its first read of the row until writer B (another process) has run
whole; A then saves. Before the fix A's save drops B's update; after it, both
are kept. A writer that has already done a side effect when it finds the row
moved (the people nightly's model call) puts its change on the row as it now
is, and the side effect happens once.
"""

from __future__ import annotations

import ast
import asyncio
import datetime as _dt
import multiprocessing as mp
import pathlib
from typing import Any

import pytest
from brain.store import Store

from mind import common, intentions, people, receptivity
from mind import route as route_engine
from tests.rules import pages_harness as H

BOUND_S = 60.0  # a hang guard only: every wait below is released by an event
ROOT = pathlib.Path(__file__).resolve().parents[2]
TASKS = intentions.STATE
DURABLE = route_engine.DURABLE_STATE
PEOPLE = people.STATE
MORNING = "say good morning"
OLD_DAYS = 20  # past intentions' and the durable ledger's 14-day horizon


class HeldAfterRead:
    """The store, with the first read of one state row held until told to go."""

    def __init__(self, store: Any, key: str, read: Any, go: Any) -> None:
        self._store, self._key, self._read, self._go = store, key, read, go

    def get(self, table: str, key: str, *a: Any, **kw: Any) -> Any:
        got = self._store.get(table, key, *a, **kw)
        if (table, key) == ("state", self._key) and not self._read.is_set():
            self._read.set()
            assert self._go.wait(BOUND_S), "writer B never finished"
        return got

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


# ------------------------------------------------------------- the writers


def _day(at: float) -> _dt.date:
    return H.day_of(at)


def schedule(store: Any, at: float, out: str) -> None:
    """The brain's side: the `task` tool sets a daily task (a to_thread worker)."""
    row, _said, why = intentions.schedule_task(
        store, "tell him to water the plants", {"repeat": "daily", "time": "07:00"}, now=at,
        source="turn:552")
    assert row is not None, why


def fire(store: Any, at: float, out: str) -> None:
    """The brain's side: a raise fires the morning intention (perform's to_thread)."""
    assert intentions.fired(store, intentions.intention_id(MORNING), now=at) is not None


def sweep(store: Any, at: float, out: str) -> None:
    """A nightly child's side: the `self_intentions` leg's sweep expires the old row."""
    intentions.sweep(store, _day(at))


def reconcile(store: Any, at: float, out: str) -> None:
    """A nightly child's side: the `intents` leg (no gateway: the trim and expiry)."""
    day = _day(at)
    intentions.reconcile_durable(store, H.ctx(day), day)


class IntentGateway:
    async def complete_json(self, req: Any) -> dict[str, Any]:
        return {"intent": "call the dentist", "fulfilling": []}


def extract(store: Any, at: float, out: str) -> None:
    """The brain's side: the residents spin extracts a deferred intent (the loop)."""
    from brain.mind_loop import residents

    common.write_state(store, residents.UTTERANCE_STATE, {"cursor": 1, "items": [
        {"ts": at, "speaker": "Ryan", "text": "I'll call the dentist tomorrow",
         "seen": False}]}, writer="test")
    got = asyncio.run(residents.extract_intents(store, IntentGateway(), at))
    assert got["durable"] == 1, got


class CurateGateway:
    """A nightly gateway that counts its calls in a file (the side effect)."""

    def __init__(self, out: str) -> None:
        self.out = out

    def complete_json(self, messages: Any, schema: Any, **kw: Any) -> dict[str, Any]:
        path = pathlib.Path(self.out)
        path.write_text(str(int(path.read_text() or "0") + 1) if path.exists() else "1")
        return {"add": [], "drop": [], "summary": "the curated summary"}


def people_leg(store: Any, at: float, out: str) -> None:
    """A nightly child's side: the `relationships` leg, one model call per person."""
    day = _day(at)
    people.nightly(store, H.ctx(day, CurateGateway(out) if out else None,
                                day_summary="Sam came by in the afternoon."), day)


def note_sam(store: Any, at: float, out: str) -> None:
    """The brain's side: a live note about Sam."""
    assert people.note(store, "sam", "plays the cello", date=_day(at).isoformat())


def discount(store: Any, at: float, out: str) -> None:
    """A nightly child's side: the receptivity leg (its discount of `mind.people`)."""
    receptivity.nightly(store, None, None)


WRITERS = {f.__name__: f for f in (schedule, fire, sweep, reconcile, extract, people_leg, note_sam,
                                   discount)}


def _writer(db: str, name: str, at: float, held: str, read: Any, go: Any,
            out: str) -> None:
    """One process's whole life: open the store, run one writer, close."""
    store = Store.open(db)
    try:
        WRITERS[name](HeldAfterRead(store, held, read, go) if held else store, at, out)
    finally:
        store.close()


def _interleave(db: str, first: str, second: str, held: str, at: float,
                out: str = "") -> None:
    """A (`first`) reads `held` and waits; B (`second`) runs whole; A saves."""
    spawn = mp.get_context("spawn")
    read, go = spawn.Event(), spawn.Event()
    a = spawn.Process(target=_writer, args=(db, first, at, held, read, go, out))
    a.start()
    try:
        for _ in range(int(BOUND_S * 10)):
            if read.wait(0.1) or not a.is_alive():
                break
        assert read.is_set(), f"writer A ({first}) never read the row (exit {a.exitcode})"
        b = spawn.Process(target=_writer, args=(db, second, at + 2.0, "", None, None, ""))
        b.start()
        b.join(BOUND_S)
        assert b.exitcode == 0, f"writer B ({second}) failed"
    finally:
        go.set()
        a.join(BOUND_S)
    assert a.exitcode == 0, f"writer A ({first}) failed"


@pytest.fixture()
def db(tmp_path, monkeypatch):
    #: A spawned child is handed the parent's `sys.path` and imports this module.
    monkeypatch.syspath_prepend(str(ROOT))
    path = tmp_path / "state-552.db"
    with Store.open(path) as store:
        at = H.wall(store)
        old = at - OLD_DAYS * 86400.0
        intentions.add(store, intentions.new_intention(
            "look at the old fern", date=_day(old).isoformat(), now=old))
        intentions.add(store, intentions.new_intention(
            MORNING, date=_day(at).isoformat(), now=at))
        common.write_state(store, DURABLE, {route_engine.DURABLE_MEMBER: [
            {"ts": old, "date": _day(old).isoformat(), "speaker": "Ryan",
             "text": "I'll fix the gate next week", "intent": "fix the gate",
             "when_hint": "next week", "status": "open"}]}, writer="test")
        record = people.new_record("sam", date=_day(at).isoformat())
        record["receptivity"] = {"answered": {"alpha": 4.0, "beta": 2.0}}
        record.pop("cadence_days")  # the nightly pass writes it: its mark on the row
        people.save(store, {"version": people.STATE_VERSION, "people": {"sam": record},
                            "forgotten": []})
    return str(path), at


def _rows(store: Any) -> dict[str, dict[str, Any]]:
    return {str(r["id"]): r for r in intentions.load(store)["intentions"]}


# ------------------------------------------------- mind.intentions (his tasks)


@pytest.mark.parametrize(("first", "second"), [("sweep", "schedule"),
                                               ("sweep", "fire"),
                                               ("fire", "sweep")],
                         ids=["child-sweep-held-task-set", "child-sweep-held-fired",
                              "brain-fire-held"])
def test_the_intentions_row_keeps_both_processes_updates(db, first, second) -> None:
    path, at = db
    _interleave(path, first, second, TASKS, at)
    with Store.open(path) as store:
        rows = _rows(store)
    if "schedule" in (first, second):
        assert any(r.get("do") == "tell him to water the plants" for r in rows.values()), \
            "his task was lost"
    if "fire" in (first, second):
        assert rows[intentions.intention_id(MORNING)]["fired_count"] == 1, \
            "the firing was lost"
    fern = next(r for r in rows.values() if r.get("do") == "look at the old fern")
    assert fern["status"] == "expired", "the nightly sweep's expiry was lost"


@pytest.mark.parametrize(("first", "second"), [("reconcile", "extract"),
                                               ("extract", "reconcile")],
                         ids=["child-reconcile-held", "loop-extract-held"])
def test_the_durable_intents_row_keeps_both_processes_updates(db, first, second) -> None:
    path, at = db
    _interleave(path, first, second, common.state_key(DURABLE), at)
    with Store.open(path) as store:
        rows = store.get("state", common.state_key(DURABLE))["json"][
            route_engine.DURABLE_MEMBER]
    by = {r["intent"]: r for r in rows}
    assert "call the dentist" in by, "the extraction's durable intent was lost"
    assert by["call the dentist"]["status"] == "open"
    assert by["fix the gate"]["status"] == "expired", "the reconcile's expiry was lost"


# ------------------------------------------------------ mind.people (his facts)


@pytest.mark.parametrize(("first", "second"), [("people_leg", "note_sam"),
                                               ("note_sam", "people_leg"),
                                               ("discount", "note_sam")],
                         ids=["child-leg-held", "live-note-held", "child-discount-held"])
def test_the_people_row_keeps_both_processes_updates(db, first, second) -> None:
    path, at = db
    _interleave(path, first, second, common.state_key(PEOPLE), at)
    with Store.open(path) as store:
        sam = people.load(store)["people"]["sam"]
    assert any(n.get("text") == "plays the cello" for n in sam.get("notes") or ()), \
        "the live note was lost"
    if "people_leg" in (first, second):
        assert "cadence_days" in sam, "the nightly pass was lost"
    if "discount" in (first, second):
        assert sam["receptivity"] != {"answered": {"alpha": 4.0, "beta": 2.0}}, \
            "the discount was lost"


def test_a_moved_people_row_reapplies_the_curation_and_asks_the_model_once(
        db, tmp_path) -> None:
    """THE SIDE EFFECT HAPPENS ONCE. The nightly has asked the model about Sam
    when it finds the row moved (a live note landed after its read): its pass
    is put on the row as it now is with the answer it already has, so the
    model is asked once, the note is kept and the curated summary lands."""
    path, at = db
    calls = str(tmp_path / "curate-calls")
    _interleave(path, "people_leg", "note_sam", common.state_key(PEOPLE), at, out=calls)
    assert pathlib.Path(calls).read_text() == "1", "the model was asked more than once"
    with Store.open(path) as store:
        sam = people.load(store)["people"]["sam"]
        nightly_rows = [r for r in store.query("ledger", where={"source": "people"})
                        if (r.get("json") or {}).get("event") == "nightly"]
    assert sam.get("summary") == "the curated summary", "the curation was lost"
    assert any(n.get("text") == "plays the cello" for n in sam.get("notes") or ())
    assert len(nightly_rows) == 1


def test_a_people_row_that_keeps_moving_is_given_up_loudly(tmp_path, monkeypatch,
                                                           caplog) -> None:
    with Store.open(tmp_path / "moving.db") as store:
        at = H.wall(store)
        people.save(store, {"version": people.STATE_VERSION, "forgotten": [], "people": {
            "sam": people.new_record("sam", date=_day(at).isoformat())}})
        before = store.get("state", PEOPLE)["json"]
        monkeypatch.setattr(store, "set_if", lambda *a, **kw: False)
        caplog.set_level("ERROR", logger="mind")
        got = people.nightly(store, H.ctx(_day(at)), _day(at))
        assert got["ok"] is False
        assert store.get("state", PEOPLE)["json"] == before, "a give-up overwrote the row"
        assert any(PEOPLE in r.getMessage() and "gave up" in r.getMessage()
                   for r in caplog.records)


# ------------------------------------------- every writer on the guarded path

#: Each guarded row: its module, the module's own save helper(s) for it, and
#: the writers that must be found (so the census cannot pass by finding none).
GUARDED: dict[str, dict[str, Any]] = {
    TASKS: {"module": "intentions", "saves": {"save"},
            "writers": {"add", "arm", "fired", "unfired", "sweep", "change_task",
                        "remove_task", "claim_timer", "release_timer", "fired_timer",
                        "refresh_tasks", "record_task_finding", "closed_with"}},
    PEOPLE: {"module": "people", "saves": {"save"},
             "writers": {"note_seen", "note", "withdraw_fact", "forget"}},
}

#: The rows whose writers hold a side effect when they save, and so put their
#: change on the row as it now is (`common.cas_update`), never re-run.
REAPPLIED = {
    ("intentions", "_reconcile_onto"): DURABLE,
    ("residents", "extract_intents"): DURABLE,
    ("people", "nightly"): PEOPLE,
    ("people", "archive_onto"): people.ARCHIVE_STATE,
}


def _defs() -> list[tuple[str, pathlib.Path, ast.FunctionDef]]:
    out: list[tuple[str, pathlib.Path, ast.FunctionDef]] = []
    for src in sorted((ROOT / "mind/src/mind").glob("*.py")) + \
            sorted((ROOT / "brain/src/brain").rglob("*.py")):
        out += [(src.stem, src, n) for n in ast.walk(ast.parse(src.read_text()))
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    return out


def _calls(fn: ast.AST) -> set[str]:
    return {ast.unparse(n.func) for n in ast.walk(fn) if isinstance(n, ast.Call)}


def _guarded(fn: ast.AST) -> bool:
    return any(ast.unparse(d).split(".")[-1] in ("row_writer", "one_writer")
               for d in getattr(fn, "decorator_list", ()))


def test_every_writer_of_the_rows_is_a_guarded_writer() -> None:
    """THE CENSUS, from the source: every production function that calls a
    guarded row's own save helper is a `row_writer` (one guarded run, re-run
    from its read), or is called only by such writers; the helpers are the
    exceptions. MUTATION: drop one decorator, or add a writer without one."""
    defs = _defs()
    bare, found = [], set()
    for row, spec in GUARDED.items():
        module = spec["module"]
        names = {f"{module}.{s}" for s in spec["saves"]} | \
            {f"{module}_engine.{s}" for s in spec["saves"]}
        for mod, src, node in defs:
            calls = _calls(node)
            own = mod == module and bool(calls & spec["saves"])
            if not (own or calls & names) or (mod == module and node.name in spec["saves"]):
                continue
            found.add((module, node.name))
            if _guarded(node):
                continue
            callers = [c for _, _, c in defs if c is not node and any(
                n.split(".")[-1] == node.name for n in _calls(c))]
            if not callers or not all(_guarded(c) for c in callers):
                bare.append(f"{row}: {src.relative_to(ROOT)}:{node.lineno} {node.name}")
        missing = {(module, w) for w in spec["writers"]} - found
        assert not missing, f"the census found no writer {sorted(missing)} of {row}"
    assert not bare, f"a writer of a guarded row is not guarded: {bare}"


def test_no_guarded_row_is_written_around_the_guard() -> None:
    """No production code writes a guarded row with `write_state` or a bare
    `store.set`: the module's save (`save_guarded`) or `cas_update` only
    (a seed helper, `people.save_archive`, is named and has no production
    caller)."""
    keys = {TASKS: ("intentions.STATE", "STATE"), PEOPLE: ("PEOPLE_STATE", "STATE"),
            DURABLE: ("DURABLE_STATE", "route_engine.DURABLE_STATE"),
            people.ARCHIVE_STATE: ("ARCHIVE_STATE",)}
    owners = {TASKS: {"intentions"}, PEOPLE: {"people", "receptivity"},
              DURABLE: {"intentions", "residents", "route"},
              people.ARCHIVE_STATE: {"people"}}
    bad = []
    for mod, src, node in _defs():
        if (mod, node.name) == ("people", "save_archive"):
            continue
        for call in (n for n in ast.walk(node) if isinstance(n, ast.Call)):
            name = ast.unparse(call.func).split(".")[-1]
            if name != "write_state" or len(call.args) < 2:
                continue
            arg = ast.unparse(call.args[1])
            for row, spells in keys.items():
                if mod in owners[row] and arg in spells:
                    bad.append(f"{src.relative_to(ROOT)}:{call.lineno} {node.name} -> {row}")
    assert not bad, f"a guarded row is written around the guard: {bad}"
    callers = [f"{s.relative_to(ROOT)}:{n.lineno}" for m, s, n in _defs()
               if "people.save_archive" in _calls(n) or (m == "people" and
                                                         "save_archive" in _calls(n))]
    assert not callers, f"the seed helper has a production caller: {callers}"


def test_the_reapplying_writers_put_their_change_on_the_row_as_it_is() -> None:
    """The writers with a side effect done before they save use
    `common.cas_update` (ops on the row as it is now, never a re-run)."""
    defs = {(m, n.name): n for m, _s, n in _defs()}
    for (mod, name), _row in REAPPLIED.items():
        assert "cas_update" in {c.split(".")[-1] for c in _calls(defs[(mod, name)])}, \
            f"{mod}.{name} does not put its change on the row as it is"
