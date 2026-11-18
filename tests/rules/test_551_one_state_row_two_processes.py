"""BRIEF 551: a state row written from two PROCESSES loses no update.

542 put every writer of `mind.interests` (and the page rows) on
`interests.LOCK`, a lock inside one process; the nightly legs run in spawned
child processes, each with its own connection to the store, so a write from
the brain landing between a child's read and its save was still lost. 551's
guard is at the store: a compare-and-set (`Store.set_if`, one `BEGIN
IMMEDIATE` read-and-write) that a guarded writer's save must pass, re-run
from its read (the interests row) or merged onto the newer row (a page row)
when the row moved.

Every test here is two real processes on one tmp sqlite file. The
interleaving is a handshake, never a clock: writer A (a spawned child) is
held just after its first read of the row until writer B (another process)
has saved; A then saves. Before the fix A's stale save drops B's update; in
both orders, after it, both are kept.
"""

from __future__ import annotations

import ast
import multiprocessing as mp
import pathlib
from typing import Any

import pytest
from brain.store import Store

from mind import common, interests, pages
from tests.rules import pages_harness as H

ROW = "mind.interests"
BOUND_S = 60.0  # a hang guard only: every wait below is released by an event
ROOT = pathlib.Path(__file__).resolve().parents[2]


class HeldAfterRead:
    """The store, with the first read of one row held until told to go."""

    def __init__(self, store: Any, key: str, read: Any, go: Any) -> None:
        self._store, self._key, self._read, self._go = store, key, read, go

    def get(self, table: str, key: str, *a: Any, **kw: Any) -> Any:
        got = self._store.get(table, key, *a, **kw)
        if (table, key) == ("state", self._key) and not self._read.is_set():
            self._read.set()
            assert self._go.wait(BOUND_S), "writer B never finished"
        return got

    def query(self, table: str, where: Any = None, *a: Any, **kw: Any) -> Any:
        """`ledger:<source>` holds the first read of that source's series."""
        got = self._store.query(table, where, *a, **kw)
        if table == "ledger" and self._key == f"ledger:{(where or {}).get('source')}" \
                and not self._read.is_set():
            self._read.set()
            assert self._go.wait(BOUND_S), "writer B never finished"
        return got

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


# ------------------------------------------------------------- the writers


def _file(store: Any, at: float, ref: str, who: str = "allison") -> None:
    pages.file_written(store, ref, kind=pages.K_FACT, standing=pages.TOLD, now=at, pid=who,
                       name=who.title(), page_kind=interests.KIND_PERSON, may_mint=True)


def mint_bea(store: Any, at: float) -> None:
    """The brain's side: a memory tool's filing mints Bea's page entry."""
    _file(store, at, "fact.bea.relation.x", who="bea")


def interests_leg(store: Any, at: float) -> None:
    """A nightly child's side: leg 44 stamps `last_pass`."""
    day = H.day_of(at)
    interests.nightly(store, H.ctx(day), day, now=H.night_now(at))


def file_two(store: Any, at: float) -> None:
    _file(store, at, "fact.allison.relation.two")


def file_three(store: Any, at: float) -> None:
    _file(store, at, "fact.allison.relation.three")


def pages_leg(store: Any, at: float) -> None:
    """A nightly child's side: leg 45 rebuilds every page row."""
    H.run_pages(store, at)


WRITERS = {f.__name__: f for f in (mint_bea, interests_leg, file_two, file_three, pages_leg)}


def _writer(db: str, name: str, at: float, held: str, read: Any, go: Any) -> None:
    """One process's whole life: open the store, run one writer, close."""
    store = Store.open(db)
    try:
        WRITERS[name](HeldAfterRead(store, held, read, go) if held else store, at)
    finally:
        store.close()


def _interleave(db: str, first: str, second: str, held: str, at: float) -> None:
    """A (`first`) reads `held` and waits; B (`second`) runs whole; A saves."""
    spawn = mp.get_context("spawn")
    read, go = spawn.Event(), spawn.Event()
    a = spawn.Process(target=_writer, args=(db, first, at + 1.0, held, read, go))
    a.start()
    try:
        #: A hang guard that also notices a child that died before its read.
        for _ in range(int(BOUND_S * 10)):
            if read.wait(0.1) or not a.is_alive():
                break
        assert read.is_set(), f"writer A ({first}) never read the row (exit {a.exitcode})"
        b = spawn.Process(target=_writer, args=(db, second, at + 2.0, "", None, None))
        b.start()
        b.join(BOUND_S)
        assert b.exitcode == 0, f"writer B ({second}) failed"
    finally:
        go.set()
        a.join(BOUND_S)
    assert a.exitcode == 0, f"writer A ({first}) failed"


@pytest.fixture()
def db(tmp_path, monkeypatch):
    #: `--import-mode=importlib` keeps the repo off `sys.path`; a spawned
    #: child is handed the parent's `sys.path` and must import this module.
    monkeypatch.syspath_prepend(str(ROOT))
    path = tmp_path / "state-551.db"
    with Store.open(path) as store:
        at = H.wall(store)
        _file(store, at, "fact.allison.relation.one")  # Allison's entry and page
    return str(path), at


@pytest.mark.parametrize(("first", "second"), [("interests_leg", "mint_bea"),
                                               ("mint_bea", "interests_leg")],
                         ids=["child-leg-held", "tool-filing-held"])
def test_the_interests_row_keeps_both_processes_updates(db, first, second) -> None:
    path, at = db
    _interleave(path, first, second, ROW, at)
    with Store.open(path) as store:
        state = interests.load(store)
    assert interests.by_id(state, "bea") is not None, "the filing's mint was lost"
    assert state.get("last_pass"), "the nightly leg's pass was lost"


@pytest.mark.parametrize(("first", "second"), [("file_two", "file_three"),
                                               ("pages_leg", "file_three"),
                                               ("file_two", "pages_leg")],
                         ids=["filing-held", "child-leg-held", "filing-held-leg-second"])
def test_a_page_row_keeps_both_processes_updates(db, first, second) -> None:
    path, at = db
    _interleave(path, first, second, pages.page_key("allison"), at)
    with Store.open(path) as store:
        page = pages.load_page(store, "allison")
    assert page is not None
    want = {"fact.allison.relation.one"}
    want |= {"fact.allison.relation.two"} if "file_two" in (first, second) else set()
    want |= {"fact.allison.relation.three"} if "file_three" in (first, second) else set()
    assert want <= H.refs(page), f"a filing was lost from the row: {sorted(H.refs(page))}"
    if "pages_leg" in (first, second):
        assert "charge" in page, "the nightly leg's rebuild was lost"


def test_a_filing_after_the_leg_read_its_series_stays_on_the_row(db) -> None:
    """The leg reads the `page.*` series, then each page row: a filing in
    between is in the row and not in the series, and the rebuild keeps it."""
    path, at = db
    _interleave(path, "pages_leg", "file_three", f"ledger:{pages.LEDGER_SOURCE}", at)
    with Store.open(path) as store:
        page = pages.load_page(store, "allison")
    assert "fact.allison.relation.three" in H.refs(page), "the filing was lost from the row"
    assert "charge" in page


# ------------------------------------------------------ giving up, loudly


def test_a_row_that_keeps_moving_is_given_up_loudly_and_never_overwritten(
        tmp_path, monkeypatch, caplog) -> None:
    with Store.open(tmp_path / "moving.db") as store:
        at = H.wall(store)
        _file(store, at, "fact.allison.relation.one")
        before = store.get("state", ROW)["json"]
        calls: list[str] = []

        def moved(table: str, key: str, value: Any, *, expect: Any, writer: str) -> bool:
            calls.append(key)
            return False

        monkeypatch.setattr(store, "set_if", moved)
        caplog.set_level("ERROR", logger="mind")
        mint_bea(store, at + 1.0)
        assert calls.count(ROW) == common.ROW_ATTEMPTS
        assert store.get("state", ROW)["json"] == before, "a give-up overwrote the row"
        assert any(ROW in r.getMessage() and "gave up" in r.getMessage()
                   for r in caplog.records), "the give-up was not logged with its key"


def test_set_if_is_one_compare_and_set(tmp_path) -> None:
    with Store.open(tmp_path / "cas.db") as store:
        assert store.set_if("state", "mind.x", {"json": {"n": 1}}, expect=None, writer="t")
        assert not store.set_if("state", "mind.x", {"json": {"n": 2}}, expect=None, writer="t")
        assert not store.set_if("state", "mind.x", {"json": {"n": 2}},
                                expect={"json": {"n": 0}}, writer="t")
        assert store.set_if("state", "mind.x", {"json": {"n": 2}},
                            expect={"json": {"n": 1}}, writer="t")
        assert store.get("state", "mind.x")["json"] == {"n": 2}


def test_merge_page_keeps_both_sides_changes() -> None:
    base = {"id": "p", "name": "P", "members": [{"ref": "a"}], "unfiled": {}}
    mine = {"id": "p", "name": "P", "members": [{"ref": "a"}, {"ref": "b"}], "unfiled": {}}
    theirs = {"id": "p", "name": "Q", "members": [{"ref": "c"}], "unfiled": {"a": "gone"},
              "charge": 1.0}
    out = pages.merge_page(base, mine, theirs)
    assert [m["ref"] for m in out["members"]] == ["c", "b"]
    assert out["unfiled"] == {"a": "gone"} and out["name"] == "Q" and out["charge"] == 1.0
    stone = dict(theirs, forgotten=True, members=[])
    assert pages.merge_page(base, mine, stone) == stone, "a tombstone was merged into"


# ------------------------------------------- every writer on the guarded path


ROW_WRITES = {"save_page", "interests.save"}


def _writes_a_row(fn: ast.FunctionDef, module: str) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            target = ast.unparse(node.func)
            if target in ROW_WRITES or target == "pages.save_page" \
                    or (module == "interests" and target == "save"):
                return True
    return False


def _guarded(fn: ast.FunctionDef) -> bool:
    return any(ast.unparse(d) in ("one_writer", "interests.one_writer")
               for d in fn.decorator_list)


def test_every_writer_of_the_rows_is_a_guarded_writer() -> None:
    """THE CENSUS, from the source: every production function that saves
    `mind.interests` (`interests.save`) or a page row (`save_page`) is an
    `interests.one_writer`, so its save is a compare-and-set in a guarded run.
    The row helpers themselves are the exceptions. MUTATION: drop one
    decorator, or add a writer without one."""
    helpers = {("interests", "save"), ("pages", "save_page")}
    found, bare = set(), []
    for src in sorted((ROOT / "mind/src/mind").glob("*.py")) + \
            sorted((ROOT / "brain/src/brain").rglob("*.py")):
        module = src.stem
        for node in ast.walk(ast.parse(src.read_text())):
            if isinstance(node, ast.FunctionDef) and _writes_a_row(node, module) \
                    and (module, node.name) not in helpers:
                found.add(f"{module}.{node.name}")
                if not _guarded(node):
                    bare.append(f"{src.relative_to(ROOT)}:{node.lineno} {node.name}")
    assert not bare, f"a writer of the row is not guarded: {bare}"
    assert {"interests.feed", "interests.nightly", "pages.nightly",
            "pages.file_written", "pages.withdraw"} <= found


def test_the_guarded_saves_are_compare_and_sets(monkeypatch) -> None:
    """Both row writers go through `common.cas_state`, and `run_guarded` is
    what `one_writer` runs, so the census above is the guard."""
    seen: list[tuple[str, bool]] = []
    real = common.cas_state

    def spy(store: Any, name: str, payload: Any, *, writer: str) -> Any:
        seen.append((name, common.guarded()))
        return real(store, name, payload, writer=writer)

    monkeypatch.setattr(interests, "cas_state", spy)
    monkeypatch.setattr(pages, "cas_state", spy)
    store = Store.open(":memory:")
    try:
        _file(store, H.wall(store), "fact.allison.relation.one")
    finally:
        store.close()
    assert (ROW, True) in seen and (pages.page_key("allison"), True) in seen
    assert hasattr(Store, "set_if")
    from brain.store.read_ahead import ReadAhead

    assert "set_if" in vars(ReadAhead), "the read-ahead front does not forward set_if"
