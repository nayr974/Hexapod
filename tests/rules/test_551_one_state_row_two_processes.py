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


# ------------------------------------- the card leg (543): applied once


def _card_child(db: str, at: float, read: Any, go: Any, out: str) -> None:
    """Leg 62 in its own process. `apply_reply` is counted, and the first
    one is held AFTER it ran (the writer has read the interests row and
    changed it in memory) until writer B has saved."""
    from mind import page_cards

    real, count = page_cards.apply_reply, []

    def counted(*a: Any, **kw: Any) -> Any:
        got = real(*a, **kw)
        count.append(1)
        if not read.is_set():
            read.set()
            assert go.wait(BOUND_S), "writer B never finished"
        return got

    page_cards.apply_reply = counted
    store = Store.open(db)
    try:
        reply = H.card_reply(known=[("Work has been busy this week", ["busy this week"])],
                             gist="his work: busy lately", summary="Busy.",
                             not_about=[("work out the answer", "a puzzle, not his job",
                                         "crossword puzzles")])
        H.run_cards(store, at, H.Gateway(reply))
    finally:
        store.close()
        pathlib.Path(out).write_text(str(len(count)))


def test_an_interests_conflict_in_write_card_applies_the_reply_once(tmp_path,
                                                                    monkeypatch) -> None:
    """The card writer saves the page row, THEN the interests row. When
    another process moved the interests row in between, the reply is not
    applied again (it would find its rulings already made and drop the mint);
    its interests changes are put on the row as it now is."""
    monkeypatch.syspath_prepend(str(ROOT))
    path, out = str(tmp_path / "card-551.db"), str(tmp_path / "applied")
    with Store.open(path) as store:
        at = H.wall(store)
        seed = H.his_turn(store, "my work has been busy this week")
        state = interests.load(store)
        interests.touch(state, "his work", source=interests.SOURCE_THEME, ref=f"turn:{seed}",
                        now=at)
        interests.save(store, state, now=at)
        turn = H.his_turn(store, "give me a minute to work out the answer")
        H.run_pages(store, at)
        pid = str(interests.find(interests.load(store), "his work")[interests.ID_FIELD])
    spawn = mp.get_context("spawn")
    read, go = spawn.Event(), spawn.Event()
    a = spawn.Process(target=_card_child, args=(path, at, read, go, out))
    a.start()
    try:
        for _ in range(int(BOUND_S * 10)):
            if read.wait(0.1) or not a.is_alive():
                break
        assert read.is_set(), f"the card leg never applied a reply (exit {a.exitcode})"
        b = spawn.Process(target=_writer, args=(path, "mint_bea", at + 2.0, "", None, None))
        b.start()
        b.join(BOUND_S)
        assert b.exitcode == 0
    finally:
        go.set()
        a.join(BOUND_S)
    assert a.exitcode == 0
    assert pathlib.Path(out).read_text() == "1", "the reply was applied more than once"
    with Store.open(path) as store:
        state = interests.load(store)
        minted = interests.find(state, "crossword puzzles")
        assert minted is not None, "the reply's mint was lost"
        assert interests.by_id(state, "bea") is not None, "the other process's mint was lost"
        other = str(minted[interests.ID_FIELD])
        assert sorted((pid, other)) in state[interests.APART_MEMBER]
        assert len([r for r in H.events(store, pages.EV_UNFILED)
                    if r["ref"] == f"t{turn}"]) == 1
        assert len(H.events(store, pages.EV_APART)) == 1
        assert pages.member(pages.load_page(store, other), f"t{turn}") is not None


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


ROW_WRITES = {"save_page", "pages.save_page", "interests.save",
              "interests.save_reapplied"}


def _calls(fn: ast.FunctionDef) -> set[str]:
    return {ast.unparse(n.func) for n in ast.walk(fn) if isinstance(n, ast.Call)}


def _writes_a_row(fn: ast.FunctionDef, module: str) -> bool:
    calls = _calls(fn)
    return bool(calls & ROW_WRITES) or (module == "interests" and "save" in calls)


def _guarded(fn: ast.FunctionDef) -> bool:
    return any(ast.unparse(d) in ("one_writer", "interests.one_writer")
               for d in fn.decorator_list)


def test_every_writer_of_the_rows_is_a_guarded_writer() -> None:
    """THE CENSUS, from the source: every production function that saves
    `mind.interests` (`interests.save`, `save_reapplied`) or a page row
    (`save_page`) is an `interests.one_writer`, so its save is a
    compare-and-set in a guarded run, or is called ONLY by such writers
    (`page_cards.apply_reply`, under `write_card`). The row helpers
    themselves are the exceptions. MUTATION: drop one decorator, or add a
    writer without one."""
    helpers = {("interests", "save"), ("interests", "save_reapplied"),
               ("pages", "save_page")}
    defs: list[tuple[str, pathlib.Path, ast.FunctionDef]] = []
    for src in sorted((ROOT / "mind/src/mind").glob("*.py")) + \
            sorted((ROOT / "brain/src/brain").rglob("*.py")):
        defs += [(src.stem, src, n) for n in ast.walk(ast.parse(src.read_text()))
                 if isinstance(n, ast.FunctionDef)]
    found, bare = set(), []
    for module, src, node in defs:
        if not _writes_a_row(node, module) or (module, node.name) in helpers:
            continue
        found.add(f"{module}.{node.name}")
        if _guarded(node):
            continue
        callers = [c for _, _, c in defs if c is not node and any(
            name.split(".")[-1] == node.name for name in _calls(c))]
        if not callers or not all(_guarded(c) for c in callers):
            bare.append(f"{src.relative_to(ROOT)}:{node.lineno} {node.name}")
    assert not bare, f"a writer of the row is not guarded: {bare}"
    assert {"interests.feed", "interests.nightly", "pages.nightly", "pages.file_written",
            "pages.withdraw", "page_cards.write_card", "page_cards.settle",
            #: BRIEF 545: the night's gap arming saves the page row.
            "page_cards.arm_page",
            #: BRIEF 546: the unreached mark and the night's aging save it too.
            "page_cards.mark_unreached", "page_cards.age_page",
            #: BRIEF 553: a card call that wrote no card keeps its attempt.
            "page_cards.card_failed",
            #: BRIEF 547: the digest is applied to the page as it is now.
            "page_cards.write_digest",
            #: BRIEF 548: a proposed pair, the writer's rulings on it (the
            #: other page's save) and a linked page's nudge.
            "page_links.propose_pair", "page_links.rule", "page_links.nudge_linked",
            #: BRIEF 550: forgetting a person tombstones the page, drops the
            #: ties other pages hold to it and marks the entry, at once.
            "pages.forget_page"} <= found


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


# ------------- 543's finding: a candidate filed before its fact was forgotten


def _tell(store: Any, turn_text: str, fact: str, *, run_id: str) -> tuple[int, str]:
    turn = H.his_turn(store, turn_text, run_id=run_id)
    got = H.call(store, "remember_fact", {"who": "Allison", "fact": fact, "kind": "relation"},
                 run_id=run_id)
    assert got["ok"], got
    return turn, str(got["key"])


@pytest.fixture()
def told(tmp_path):
    with Store.open(tmp_path / "told-551.db") as store:
        yield store


def test_forgetting_a_fact_unfiles_the_candidate_it_alone_put_on_the_page(told) -> None:
    """Planning's ruling: the telling turn was filed as a candidate while the
    fact stood; forgetting the fact unfiles it then (one `page.unfiled` row
    with the reason; nothing deleted), so it leaves the list."""
    at = H.wall(told)
    turn, key = _tell(told, "Allison is my partner", "Allison is his partner", run_id="run-a")
    H.run_pages(told, at)
    assert pages.member(pages.load_page(told, "allison"), f"t{turn}")["held"] \
        == pages.HELD_CANDIDATE

    assert H.call(told, "forget_fact", {"key": key})["ok"]

    page = pages.load_page(told, "allison")
    assert f"t{turn}" not in H.refs(page)
    assert page["unfiled"][f"t{turn}"] == pages.WHY_FORGOTTEN_TOLD
    (row,) = [r for r in H.events(told, pages.EV_UNFILED) if r["ref"] == f"t{turn}"]
    assert row["why"] == pages.WHY_FORGOTTEN_TOLD and row["page"] == "allison"


def test_a_candidate_that_names_the_page_on_its_own_words_stays(told) -> None:
    at = H.wall(told)
    turn, key = _tell(told, "Allison is my partner", "She is his partner", run_id="run-b")
    H.run_pages(told, at)
    assert H.call(told, "forget_fact", {"key": key})["ok"]

    got = pages.member(pages.load_page(told, "allison"), f"t{turn}")
    assert got is not None and got["held"] == pages.HELD_CANDIDATE
    assert not [r for r in H.events(told, pages.EV_UNFILED) if r["ref"] == f"t{turn}"]
