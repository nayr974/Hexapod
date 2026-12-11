"""BRIEF 943 (c1, decision 393): `recall_memory`'s findings leg
(`brain.context.findings.search`) searches the STANDING findings' side
tables (`standing_finding_fts`, `standing_finding_vectors`, migration 0037),
so its k is k standing findings and no withdrawn one is read. The four
writers that kill a finding tell the store (`Store.settle_findings`): a
retracted goal or goal finding (`goals.save`), a retired or archived question
(`residents.drop_curiosity`, `curiosity.retire`, `curiosity.take_back`), a
forgotten page (`pages.write_index`). `ledger`, `finding_fts` and
`finding_vectors` keep every row for the off-turn readers. The nightly
backfill embeds standing findings only. The catch-up
(`tools/catch_up_943_finding_standing.py`) is dry by default, refused while
the brain is active, and idempotent.

Real store (tmp), a hashed bag-of-words embedder: no engine, no gateway.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import re
import time
from pathlib import Path

import pytest
from brain.context import findings
from brain.store import Store
from sqlite_vec import serialize_float32

from mind import goals, pages, residents
from tests.rules.live_state import no_live_state_dir  # noqa: F401

WRITER = "tests.943c1"
QUERY = "which bracket fits the rear servo on the left leg"
NEAR = "the rear servo bracket on the left leg fits the M3 screw"
STANDING = "a bracket for the servo: the left leg takes the long one"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-943c1.db") as handle:
        yield handle


def _vec(text: str) -> list[float]:
    out = [0.0] * 384
    for word in re.findall(r"[a-z0-9]{2,}", text.lower()):
        out[int(hashlib.sha1(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = math.sqrt(sum(x * x for x in out))
    return [x / norm for x in out] if norm else out


def _now() -> float:
    return time.time()


def _lookup(store, goal: str, n: int, text: str) -> int:
    rid = store.append("ledger", {"source": "becoming", "json": {
        "event": findings.LOOKUP_EVENT, "goal": goal, "n": n, "finding": text,
        "step": "look it up", "at": _now()}}, writer=WRITER)
    _embed(store, [(rid, text)])
    return rid


def _detail(store, key: str, text: str, at: float) -> int:
    rid = findings.record_curiosity_finding(store, key, question="which bracket?",
                                            text=text, source="", at=at, writer=WRITER)
    _embed(store, [(rid, text)])
    return rid


def _embed(store, batch) -> None:
    """`findings.embed_rows`' two steps, with the hashed embedder."""
    findings._write_vectors(store, batch, [_vec(t) for _, t in batch])
    findings._stand_written(store, [rid for rid, _ in batch])


def _question(store, key: str) -> None:
    store.set("state", key, {"json": {"question": "which bracket?", "status": "open"}},
              writer=WRITER)


def _search(store, k: int) -> list[int]:
    return [f.row_id for f in findings.search(store, QUERY, vector=_vec(QUERY), k=k)]


def _side(store) -> tuple[set[int], set[int]]:
    words = {int(r[0]) for r in store.read_sql("SELECT rowid FROM standing_finding_fts")}
    vectors = {int(r[0]) for r in store.read_sql("SELECT id FROM standing_finding_vectors")}
    return words, vectors


def test_a_retired_question_s_finding_nearer_the_query_is_absent(store):
    _question(store, "curiosity.bracket")
    _question(store, "curiosity.leg")
    dead = _detail(store, "curiosity.bracket", NEAR, 1.0)
    live = _detail(store, "curiosity.leg", STANDING, 2.0)
    residents.drop_curiosity(store, "curiosity.bracket", _now(), "retracted")
    assert _search(store, 1) == [live]
    assert _side(store) == ({live}, {live})
    #: The record keeps both.
    assert {int(r["source_id"]) for r in store.query("finding_vectors")} == {dead, live}


def test_a_retracted_goal_and_a_retracted_goal_finding_leave_by_the_goals_writer(store):
    dead_goal = _lookup(store, "g-dead", 1, NEAR)
    dead_one = _lookup(store, "g-live", 2, f"{NEAR} again")
    live = _lookup(store, "g-live", 1, STANDING)
    state = goals.empty_state()
    state["goals"] = [
        {"id": "g-dead", "title": "brackets", "status": "active", "retracted_by": 4},
        {"id": "g-live", "title": "servos", "status": "active",
         "findings": [{"n": 1, "text": STANDING},
                      {"n": 2, "text": NEAR, "retracted_by": 5}]}]
    assert goals.save(store, state, now=_now())
    assert _search(store, 1) == [live]
    assert dead_goal not in _search(store, 5) and dead_one not in _search(store, 5)
    assert _side(store) == ({live}, {live})


def test_a_forgotten_page_takes_its_findings_and_a_woken_page_gives_them_back(store):
    _question(store, "curiosity.bracket")
    dead = _detail(store, "curiosity.bracket", NEAR, 1.0)
    ref = f"curiosity.bracket@{1.0}"
    page = pages.empty_page("brackets")
    page["name"] = "brackets"
    page["members"] = [{"ref": ref, "kind": pages.K_FINDING, "text": NEAR}]
    assert pages.save_page(store, dict(page), now=_now())
    assert _search(store, 1) == [dead]
    page["forgotten"] = True
    assert pages.save_page(store, dict(page), now=_now() + 1)
    assert _side(store) == (set(), set())
    assert _search(store, 3) == []
    page["forgotten"] = False
    assert pages.save_page(store, dict(page), now=_now() + 2)
    assert _side(store) == ({dead}, {dead})


def test_the_search_does_not_walk_ten_thousand_dead_findings(store):
    _question(store, "curiosity.leg")
    _question(store, "curiosity.bracket")
    live = [_detail(store, "curiosity.leg", f"{STANDING} {i}", float(i + 1)) for i in range(20)]
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rows = [(stamp, WRITER, "route", json.dumps({
        "event": findings.CURIOSITY_EVENT, "key": "curiosity.bracket",
        "question": "which bracket?", "finding": f"{NEAR} take {i}", "source_url": "",
        "at": 100.0 + i})) for i in range(10_000)]
    with store._conn:
        store._conn.executemany(
            "INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)", rows)
    dead = [int(r[0]) for r in store.read_sql(
        "SELECT id FROM ledger WHERE json_extract(json, '$.key') = 'curiosity.bracket'")]
    blob = serialize_float32(_vec(NEAR))
    with store._conn:
        store._conn.executemany(
            "INSERT INTO finding_vectors (embedding, source_table, source_id, text, ts, "
            "writer) VALUES (?, 'ledger', ?, ?, ?, ?)",
            [(blob, rid, NEAR, stamp, WRITER) for rid in dead])
    #: Born standing (0037's trigger and the vector's writer), then retired.
    store.stand_findings(dead, writer=WRITER)
    assert len(_side(store)[1]) == 10_020
    residents.drop_curiosity(store, "curiosity.bracket", _now(), "retracted")
    assert _side(store) == (set(live), set(live))
    got = _search(store, 12)
    #: Each leg takes its k of standing rows (the merge may hold more).
    assert len(got) >= 12 and set(got) <= set(live), got

    def best(fn) -> float:
        out = math.inf
        for _ in range(7):
            t0 = time.perf_counter()
            fn()
            out = min(out, time.perf_counter() - t0)
        return out

    side = best(lambda: _search(store, 12))
    whole = best(lambda: (store.query("finding_fts", where={
        "finding_fts": findings.match_query(QUERY)}, order="rank", limit=12),
        store.query("finding_vectors", where={"embedding": _vec(QUERY)}, limit=12)))
    assert side * 2 < whole, (side, whole)
    #: The off-turn readers still see the record: every finding, every vector.
    assert len(store.query("finding_vectors")) == 10_020
    assert len(store.read_sql("SELECT rowid FROM finding_fts")) == 10_020


def test_the_nightly_backfill_embeds_standing_findings_only(store):
    _question(store, "curiosity.bracket")
    _question(store, "curiosity.leg")
    dead = findings.record_curiosity_finding(store, "curiosity.bracket", question="q",
                                             text=NEAR, source="", at=1.0, writer=WRITER)
    live = findings.record_curiosity_finding(store, "curiosity.leg", question="q",
                                             text=STANDING, source="", at=2.0, writer=WRITER)
    residents.drop_curiosity(store, "curiosity.bracket", _now(), "forgotten")
    assert findings.missing_vector_ids(store) == [live]
    assert dead not in findings.missing_vector_ids(store)


def _tool():
    spec = importlib.util.spec_from_file_location(
        "catch_up_943_finding_standing", ROOT / "tools/catch_up_943_finding_standing.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_catch_up_settles_dry_by_default_refused_live_idempotent(tmp_path):
    path = tmp_path / "hexapod-943c1-catch.db"
    with Store.open(path) as store:
        _question(store, "curiosity.leg")
        live = [_detail(store, "curiosity.leg", f"{STANDING} {i}", float(i)) for i in range(4)]
        #: Withdrawn before 0037's writers: the row archived with no settle,
        #: its finding still in both side tables (0037's fill).
        dead_q = {"question": "which bracket?", "status": "archived",
                  "archived_why": "retracted"}
        store.set("state", "curiosity.bracket", {"json": {"question": "q", "status": "open"}},
                  writer=WRITER)
        dead = _detail(store, "curiosity.bracket", NEAR, 9.0)
        store.set("state", "curiosity.bracket", {"json": dead_q}, writer=WRITER)
        #: And one standing finding missing from the vectors' side table.
        store._conn.execute("DELETE FROM standing_finding_vectors WHERE id = ?", (live[0],))
    tool = _tool()
    dry = tool.run(str(path), apply=False)
    assert dry["dry_run"] and dry["to_add"] == 1 and dry["to_remove"] == 1
    assert dry["findings"] == 5 and dry["standing"] == 4 and dry["withdrawn"] == 1
    with pytest.raises(SystemExit, match="refused"):
        tool.run(str(path), apply=True, active=lambda: "active")
    done = tool.run(str(path), apply=True, active=lambda: "inactive")
    assert done["added"] >= 1 and done["removed"] >= 1
    again = tool.run(str(path), apply=False)
    assert again["to_add"] == 0 and again["to_remove"] == 0
    with Store.open_read_only(path) as store:
        assert _side(store) == (set(live), set(live))
        assert dead not in _search(store, 10)
