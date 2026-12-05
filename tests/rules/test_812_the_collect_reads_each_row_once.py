"""BRIEF 812 (personality.md 3.4, the agenda): the collect reads each row by
its id once.

What was left of the agenda's 7 s collect on live (gx10-1, 810 landed,
14:59Z and 15:09Z 12-05, the job's own `stages`) was row-by-row reads that
wait on the GIL: `add` 42,650 rows and `worth` 6,367. A read-only collect on
gx10-1 (15:2xZ 12-05) put them on `telling`: `add`'s `on_fragment` ->
`all_grounds` -> `_fact_grounds` -> `_traced_seen` -> `_seen_row` made
38,351 ledger reads of 779 rows and 3,700 fact reads of 122; `worth`'s
`restamp_camera` 5,642 of 602 and 584 of 85 through the same two. A fact's
pass names some nine ledger rows (`source.rows`), most of them gateway rows
that are not the camera's, each read twice (once for its words, once for
what its recall returned), and every item citing the fact traced it again.

Now the collect's one cache (808's) holds a row memo (`common.row_memo_for`):
a ledger or fact row read by its id is read once a collect, the rows a
fact's pass names are read in one `IN` read and what their recalls returned
in one more a table, and a fact's trace at a depth is kept for the collect.
Nothing read through the memo is written through it: a `cas_row` write goes
to the store as it did, and the row it wrote is read again afterwards.

The seed is the live shape at live size (gx10-1 mode=ro 12-05): 126 items
offered, 122 facts (103 with a pass's rows, nine a fact), 779 ledger rows
(gateway rows, 67 memory rows whose recall returned seven or so rows, a few
perception rows).
"""

from __future__ import annotations

import contextlib
import random
import time
import types
from collections.abc import Mapping

import pytest
from brain.store import Store

from mind import agenda, common, telling, worth

WRITER = "test-812"
#: The collect's clock, from the wall clock (no day is derived here).
NOW = float(int(time.time()))
LIVE_ITEMS = 126
LIVE_FACTS = 122
LIVE_FACTS_TRACED = 103
LIVE_GATEWAY = 700
LIVE_MEMORY = 67
LIVE_SEEN = 12
ROWS_A_FACT = 9
NOUNS = ("lamp hallway bulb garden tomato bicycle chain guitar kettle window shelf "
         "river bridge coffee grinder printer cable desk chair keyboard monitor "
         "sweater jacket camera tripod battery charger router piano oven "
         "violin recipe pasta bread flour yeast garage ladder paint brush canvas "
         "sketch notebook calendar meeting deadline project robot servo motor "
         "sensor wheel bracket screw drill solder board circuit display speaker").split()


def _sentence(rng: random.Random, n: int) -> str:
    picks = rng.sample(NOUNS, n)
    return "the " + " and the ".join(picks)


def _seed(store) -> list[str]:
    """The live shape, deterministic. Returns the curiosity keys the stub
    faculty offers, in order."""
    rng = random.Random(812)
    gateway = [store.append("ledger", {"source": "gateway",
                                       "json": {"event": "gateway.call", "n": i}},
                            writer=WRITER) for i in range(LIVE_GATEWAY)]
    seen = [store.append("ledger", {"source": "perception",
                                    "json": {"event": "scene",
                                             "text": "a " + " beside the ".join(
                                                 rng.sample(NOUNS, 3))}},
                         writer=WRITER) for _ in range(LIVE_SEEN)]
    facts = {}
    for i in range(LIVE_FACTS):
        key = f"fact.ryan.thing.f{i:03d}"
        store.set("state", key, {"json": {"fact": _sentence(rng, 3), "who": "ryan"}},
                  writer=WRITER)
        facts[key] = int(store.get("state", key)["id"])
    ids = list(facts.values())
    memory = []
    for _ in range(LIVE_MEMORY):
        returned = [{"table": "state", "id": rng.choice(ids), "standing": "thought"}
                    for _ in range(3)]
        returned += [{"table": "state", "id": rng.choice(ids), "standing": "told"}
                     for _ in range(2)]
        returned += [{"table": "ledger", "id": rng.choice(gateway), "standing": "thought"}
                     for _ in range(2)]
        if rng.random() < 0.5:
            returned.append({"table": "ledger", "id": rng.choice(seen), "standing": "seen"})
        memory.append(store.append("ledger", {"source": "memory",
                                              "json": {"event": "recall",
                                                       "returned": returned}},
                                   writer=WRITER))
    for n, (key, _ident) in enumerate(facts.items()):
        if n >= LIVE_FACTS_TRACED:
            continue
        rows = rng.sample(gateway, ROWS_A_FACT - 2) + rng.sample(memory, 2)
        if rng.random() < 0.1:
            rows.append(rng.choice(seen))
        body = store.get("state", key)["json"]
        store.set("state", key, {"json": {**body, "source": {
            "rows": [f"ledger:{r}" for r in rows]}}}, writer=WRITER)
    keys = []
    for i in range(LIVE_ITEMS):
        key = f"curiosity.q812-{i:03d}"
        cites = [{"table": "state", "id": rng.choice(ids), "standing": "thought"}
                 for _ in range(4)]
        if rng.random() < 0.3:
            cites.append({"table": "ledger", "id": rng.choice(seen + gateway[:20]),
                          "standing": "thought"})
        store.set("state", key, {"json": {
            "question": f"Did the {rng.choice(NOUNS)} move?", "kind": "thing",
            "status": "open", "origin": "live", "cites": cites,
            "first_seen": common.iso(NOW - 86400.0)}}, writer=WRITER)
        keys.append(key)
    return keys


def _faculty(keys: list[str]) -> types.ModuleType:
    """One faculty offering an item on each curiosity row."""
    mod = types.ModuleType("stub812")

    def agenda_items(store, *, now, tz):
        return [agenda.Item(subject=f"q812 {i}", origin="curiosity", value_asked=1.0,
                            shelf_life_s=86400.0, store_key=key)
                for i, key in enumerate(keys)]

    mod.agenda_items = agenda_items
    return mod


def _camera_all(store) -> None:
    """Every item read camera-only at its first touch, so the collect's
    `worth` reads each one's grounds again (`restamp_camera`)."""
    state = agenda.load(store)
    for row in state["items"]:
        row[worth.CAMERA_FIELD] = True
    assert agenda.save(store, state)


def _seeded(path):
    store = Store.open(path)
    keys = _seed(store)
    agenda.collect(store, now=NOW - 600, writers=(_faculty(keys),))
    _camera_all(store)
    return store, keys


@pytest.fixture
def seeded(tmp_path):
    store, keys = _seeded(tmp_path / "hexapod-812.db")
    try:
        yield store, keys
    finally:
        store.close()


class _ByIdReads:
    """The store double's count: each `(table, id)` a by-id read names."""

    def __init__(self, store) -> None:
        self.real = store.query
        self.named: dict[tuple[str, int], int] = {}
        self.reads = 0

    def __call__(self, table, where=None, order=None, limit=None):
        w = where or {}
        if set(w) == {"id"} and table in ("ledger", "state"):
            ids = w["id"] if isinstance(w["id"], list) else [w["id"]]
            self.reads += 1
            for ident in ids:
                k = (table, int(ident))
                self.named[k] = self.named.get(k, 0) + 1
        return self.real(table, where, order, limit)


@pytest.fixture
def counted(seeded, monkeypatch):
    store, keys = seeded
    tally = _ByIdReads(store)
    monkeypatch.setattr(store, "query", tally)
    return store, keys, tally


# ------------------------------------------------------------ the reads


def test_a_collect_at_live_size_reads_each_row_once(counted):
    """Each ledger and fact row read by its id is read at most once a
    collect, and the reads are a few hundred, not tens of thousands. RED on
    58556f03a: each row read many times over (each fact traced once per item
    citing it, each pass row read twice)."""
    store, keys, tally = counted
    agenda.collect(store, now=NOW, writers=(_faculty(keys),))
    over = {k: n for k, n in tally.named.items() if n > 1}
    assert not over, (len(over), sorted(over.items())[:10], tally.reads)
    assert tally.reads <= 3 * (LIVE_ITEMS + LIVE_FACTS), tally.reads


# ------------------------------------------------- the same as main's answers

def _main_seen_row(store, ledger_id):
    """58556f03a's `telling._seen_row`, verbatim."""
    try:
        rows = store.query("ledger", where={"id": int(ledger_id)}, limit=1)
    except Exception:  # noqa: BLE001
        return ""
    row = rows[0] if rows else None
    if not isinstance(row, Mapping):
        return ""
    body = row.get("json")
    if not isinstance(body, Mapping):
        return ""
    if str(row.get("source") or "") != "perception" \
            and str(body.get("event") or "") not in telling.SEEN_ACTIVITY_EVENTS:
        return ""
    text = body.get("text")
    return text.strip() if isinstance(text, str) else ""


def _main_fact_payload(store, ident):
    """58556f03a's `telling._fact_payload`, verbatim."""
    try:
        rows = store.query("state", where={"id": int(ident)}, limit=1)
    except Exception:  # noqa: BLE001
        return None
    body = (rows[0] if rows else {}).get("json")
    return body if isinstance(body, Mapping) and body.get("fact") else None


def _main_traced_seen(store, payload, depth, ident=None):
    """58556f03a's `telling._traced_seen`, verbatim (`ident` ignored)."""
    del ident
    SEEN, THOUGHT, Ground = telling.SEEN, telling.THOUGHT, telling.Ground
    out = []
    source = payload.get("source")
    refs = source.get("rows") if isinstance(source, Mapping) else None
    words = telling._content(payload.get("fact"))
    for ref in refs or ():
        text = str(ref or "")
        if not text.startswith("ledger:") or not text[7:].isdigit():
            continue
        seen = _main_seen_row(store, text[7:])
        if seen:
            out.append(Ground(standing=SEEN, text=seen, ref=text))
            continue
        if depth <= 0 or not words:
            continue
        try:
            rows = store.query("ledger", where={"id": int(text[7:])}, limit=1)
        except Exception:  # noqa: BLE001
            continue
        body = (rows[0] if rows else {}).get("json")
        returned = body.get("returned") if isinstance(body, Mapping) else None
        for got in returned or ():
            if not isinstance(got, Mapping) or got.get("standing") not in (SEEN, THOUGHT):
                continue
            if got.get("table") == "ledger" and got.get("standing") == SEEN:
                seen = _main_seen_row(store, got.get("id"))
                if seen and words & telling._content(seen):
                    out.append(Ground(standing=SEEN, text=seen, ref=f"ledger:{got.get('id')}"))
            elif got.get("table") == "state":
                inner = _main_fact_payload(store, got.get("id"))
                if inner and words & telling._content(inner.get("fact")):
                    out += _main_traced_seen(store, inner, depth - 1)
    return out


@contextlib.contextmanager
def _as_main(monkeypatch):
    """No memo, and main's three readers in place."""
    with monkeypatch.context() as m:
        m.setattr(agenda, "row_memo_for", lambda cache: contextlib.nullcontext({}))
        m.setattr(telling, "_seen_row", _main_seen_row)
        m.setattr(telling, "_fact_payload", _main_fact_payload)
        m.setattr(telling, "_traced_seen", _main_traced_seen)
        yield


#: `telling.all_grounds` itself, before any test wraps it.
ALL_GROUNDS = telling.all_grounds


class _Grounds:
    """`telling.all_grounds`, recording each item's grounds in the collect."""

    def __init__(self) -> None:
        self.real = ALL_GROUNDS
        self.seen: list[tuple[str, list]] = []

    def __call__(self, store, decision, *, now=None):
        out = self.real(store, decision, now=now)
        self.seen.append((str(decision.get("store_key") or ""), list(out)))
        return out


def _items(store) -> list[dict]:
    return sorted((dict(r) for r in agenda.load(store)["items"]), key=lambda r: r["id"])


def test_the_items_grounds_and_stamps_are_mains_item_for_item(tmp_path, monkeypatch):
    """Two stores seeded alike; one collect through the memo, one as
    58556f03a read (no memo, its readers verbatim). The saved items (every
    stamp on them), every item's grounds in the collect (`add` and `worth`,
    in order) and outside it, are the same item for item. RED on 58556f03a:
    no memo to turn off (`agenda.row_memo_for`)."""
    store_a, keys = _seeded(tmp_path / "a.db")
    store_b, keys_b = _seeded(tmp_path / "b.db")
    try:
        assert keys == keys_b
        rec_a = _Grounds()
        monkeypatch.setattr(telling, "all_grounds", rec_a)
        agenda.collect(store_a, now=NOW, writers=(_faculty(keys),))
        rec_b = _Grounds()
        monkeypatch.setattr(telling, "all_grounds", rec_b)
        with _as_main(monkeypatch):
            agenda.collect(store_b, now=NOW, writers=(_faculty(keys),))
        assert len(rec_a.seen) == len(rec_b.seen) >= LIVE_ITEMS
        for (ka, ga), (kb, gb) in zip(rec_a.seen, rec_b.seen, strict=True):
            assert (ka, ga) == (kb, gb), ka
        assert any(g for _k, g in rec_a.seen), "the seed traces no grounds"
        assert any(x.standing == telling.SEEN for _k, g in rec_a.seen for x in g)
        assert _items(store_a) == _items(store_b)
        monkeypatch.setattr(telling, "all_grounds", rec_a.real)
        for key in keys:
            decision = {"origin": "curiosity", "store_key": key}
            assert telling.record_grounds(store_a, store_a.get("state", key)["json"]) \
                == telling.record_grounds(store_b, store_b.get("state", key)["json"]), key
            with _as_main(monkeypatch):
                main = telling.all_grounds(store_b, decision, now=NOW)
            assert telling.all_grounds(store_a, decision, now=NOW) == main, key
    finally:
        store_a.close()
        store_b.close()


# ------------------------------------------------------ no row kept stale

def _fact_on(store, key: str) -> tuple[str, int]:
    """The first fact cited by curiosity row `key`, and its id."""
    cite = next(c for c in store.get("state", key)["json"]["cites"]
                if c["table"] == "state")
    ident = int(cite["id"])
    rows = store.query("state", where={"id": ident}, limit=1)
    return str(rows[0]["key"]), ident


def _seen_now(store, fact_key: str, text: str) -> tuple[int, dict]:
    """A new perception row, made the fact's first pass row."""
    new = store.append("ledger", {"source": "perception",
                                  "json": {"event": "scene", "text": text}}, writer=WRITER)
    body = store.get("state", fact_key)["json"]
    return new, {**body, "source": {"rows": [f"ledger:{new}"]}}


def test_a_row_changed_between_two_collects_is_seen_changed(counted, monkeypatch):
    """A fact rewritten between two collects (its pass now names a camera
    row) is read changed by the second, and each collect reads each row at
    most once. RED on 58556f03a: rows read many times a collect."""
    store, keys, tally = counted
    fact_key, ident = _fact_on(store, keys[0])
    tally.named.clear()
    rec = _Grounds()
    monkeypatch.setattr(telling, "all_grounds", rec)
    agenda.collect(store, now=NOW, writers=(_faculty(keys),))
    first = dict(rec.seen)[keys[0]]
    assert not any(g.text == "a kettle on the desk" for g in first)
    assert max(tally.named.values()) == 1
    new, body = _seen_now(store, fact_key, "a kettle on the desk")
    store.set("state", fact_key, {"json": body}, writer=WRITER)
    tally.named.clear()
    rec.seen.clear()
    agenda.collect(store, now=NOW + 600, writers=(_faculty(keys),))
    second = dict(rec.seen)[keys[0]]
    assert telling.Ground(standing=telling.SEEN, text="a kettle on the desk",
                          ref=f"ledger:{new}") in second, second
    assert max(tally.named.values()) == 1
    assert tally.named[("state", ident)] == 1


def test_a_row_cas_written_in_the_collect_is_read_again_not_served(counted, monkeypatch):
    """A fact `cas_row` writes inside the collect (here by a faculty, after
    `worth` read it) is not served from the memo afterwards: `add` reads it
    again, once, and sees what was written. The write itself is the store's
    (`cas_row` reads by key, never through the memo). Every other row is
    still read once. RED on 58556f03a: rows read many times a collect."""
    store, keys, tally = counted
    fact_key, ident = _fact_on(store, keys[0])
    tally.named.clear()
    new, body = _seen_now(store, fact_key, "a tripod by the window")
    rec = _Grounds()
    monkeypatch.setattr(telling, "all_grounds", rec)
    writes = []

    def rewrite(store, *, now, tz):
        assert ("state", ident) in common.row_memo(), "worth did not read the fact"
        writes.append(common.cas_row(store, fact_key, lambda _row: body, writer=WRITER))
        return []

    agenda.collect(store, now=NOW,
                   writers=(types.SimpleNamespace(agenda_items=rewrite, __name__="rewrite"),
                            _faculty(keys)))
    assert writes == [body]
    assert store.get("state", fact_key)["json"] == body
    added = [g for k, g in rec.seen if k == keys[0]][-1]
    assert telling.Ground(standing=telling.SEEN, text="a tripod by the window",
                          ref=f"ledger:{new}") in added, added
    assert tally.named[("state", ident)] == 2
    others = {k: n for k, n in tally.named.items() if n > 1 and k != ("state", ident)}
    assert not others, sorted(others.items())[:10]


def test_outside_a_collect_there_is_no_memo(seeded):
    """The memo is the collect's: none before, none after, and a read
    outside a collect is the store's every time."""
    store, keys = seeded
    assert common.row_memo() is None
    agenda.collect(store, now=NOW, writers=(_faculty(keys),))
    assert common.row_memo() is None


def test_the_in_read_is_the_primary_key(seeded):
    """Plan pin: the store's own statement for a read of rows by id (`query`
    with a list, `common.rows_by_id`'s `IN`) is a primary-key search on each
    table (`ledger`, `state`), never a scan."""
    store, _keys = seeded
    conn = store._conn
    for table in ("ledger", "state"):
        info = store._table(table)
        clauses, params, _m, _k = store._where(info, {"id": [1, 2, 3]}, 3)
        sql = f'SELECT {info.select} FROM "{table}" WHERE ' + " AND ".join(clauses) + " LIMIT ?"
        plan = " | ".join(str(r[3]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql,
                                                          [*params, 3]))
        assert f"SEARCH {table} USING INTEGER PRIMARY KEY (rowid=?)" in plan, plan
        assert f"SCAN {table}" not in plan, plan
