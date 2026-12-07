"""BRIEF 566: the robot can search its own findings.

personality.md 7.2. What the robot looked up for itself (`becoming`'s goal
lookups, the inner life's research on its questions) is searched by
`recall_memory` -- by FTS and by vector over their own indexes (migration
0026) -- and returned under its own heading with the day; the AUTOMATIC
recall never carries one. A retracted finding is not returned, a finding a
page keeps is returned once, by the page, and the tool keeps its latency with
2,000 findings held.

Every fixture is built by its writer (`goals.record_lookup`, `curiosity.add`,
`inner_life._detail_curiosity`, the pages leg); every stamp comes from the
store's clock (`pages_harness.wall`), and the day a line must carry is derived
from that stamp, never typed. The embedder is `HashEmbedder` behind a gateway
double with the production `embed` signature; nothing reaches an engine.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import pytest
from brain.context import findings, page_reads, recall
from brain.gateway import HashEmbedder
from brain.mind_loop import inner_life
from brain.store import Store
from brain.tools import ToolContext
from mind.common import DEFAULT_TZ

from mind import curiosity, pages
from tests.rules import pages_harness as H

SUBJECT = "Star Trek"
FOUND = "The Star Trek starter set is two forty-card decks with a quick rules sheet"
QUERY = "star trek starter decks"


class EmbedGateway:
    """The brain gateway's `embed`, deterministic: `HashEmbedder`, or a
    named vector for a text holding one of `table`'s words."""

    def __init__(self, table: dict[str, list[float]] | None = None) -> None:
        self.hash = HashEmbedder()
        self.table = dict(table or {})
        self.calls: list[dict[str, Any]] = []

    async def embed(self, texts, *, query: bool = False, deadline_s=None, priority: int = 1,
                    tags=None) -> list[list[float]]:
        self.calls.append({"n": len(list(texts)), "query": query, "priority": priority,
                           "consumer": (tags or {}).get("consumer")})
        out = []
        for text in texts:
            named = next((v for k, v in self.table.items() if k in text), None)
            out.append(list(named) if named is not None else self.hash.encode([text])[0])
        return out


class JudgeGateway(EmbedGateway):
    """BRIEF 864: the meaning leg's one call, answering `pid` for the
    starter-set finding and none for anything else."""

    ambient_hold = None

    def __init__(self, pid: str) -> None:
        super().__init__()
        self.pid = pid

    async def complete_json(self, request):
        return {"page": self.pid if "starter set" in str(request) else pages.NONE}


def unit(i: int) -> list[float]:
    v = [0.0] * 384
    v[i] = 1.0
    return v


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-566.db") as handle:
        yield handle


def ask(store, args: dict[str, Any], gateway: Any = None) -> dict[str, Any]:
    ctx = ToolContext(store=store, session_id=H.SESSION, run_id="run-566",
                      turn_source="voice", gateway=gateway)
    return asyncio.run(H.tools()["recall_memory"].executor(args, ctx))


def seeded_finding(store, at: float, text: str = FOUND, *, subject: str = SUBJECT) -> str:
    goal = H.goal(store, "Learn the Star Trek card game", subject=subject, at=at,
                  step="Look up the Star Trek starter set rules online")
    return H.finding(store, goal["id"], text, at=at)


def embed_all(store, gateway: EmbedGateway) -> int:
    return asyncio.run(findings.embed_rows(store, gateway, findings.missing_vector_ids(store)))


# ------------------------------------------- 1. found by the tool, not the prelude


def test_a_finding_from_becoming_is_returned_by_the_tool_and_absent_from_the_prelude(
        store) -> None:
    at = H.wall(store)
    seeded_finding(store, at)
    gateway = EmbedGateway()
    assert embed_all(store, gateway) == 1

    got = ask(store, {"query": QUERY}, gateway)
    assert got["ok"] and any(FOUND in m for m in got["memories"]), got

    #: THE AUTOMATIC RECALL, both legs, on the same words: no finding.
    auto = recall.recall(store, f"tell me about the {QUERY} again", session_id=H.SESSION,
                         embed=lambda t: gateway.hash.encode([t])[0], deadline_s=None)
    assert FOUND not in auto.block
    assert not any(FOUND in h.text for h in auto.hits), auto.hits


def test_a_finding_is_found_by_its_vector_when_no_word_is_shared(store) -> None:
    at = H.wall(store)
    seeded_finding(store, at)
    gateway = EmbedGateway({"Star Trek": unit(7), "card game deck size": unit(7)})
    embed_all(store, gateway)
    got = ask(store, {"query": "card game deck size"}, gateway)
    assert any(FOUND in m for m in got["memories"]), got
    assert any(c["consumer"] == findings.CONSUMER_QUERY and c["query"] for c in gateway.calls)


def test_the_inner_lifes_thoughts_are_not_searched(store) -> None:
    """Its session's turns and its thought rows are thoughts, not findings."""
    H.his_turn(store, "the star trek starter decks puzzle me", session="reachy-iv")
    store.append("ledger", {"source": inner_life.LEDGER_SOURCE, "json": {
        "event": inner_life.LEDGER_EVENT, "thought": "star trek starter decks again"}},
        writer="test")
    got = ask(store, {"query": QUERY}, EmbedGateway())
    assert not any("star trek" in m.lower() for m in got["memories"]), got


# ------------------------------------------------- 2. its heading and its day


def test_it_carries_the_own_research_heading_and_its_day(store) -> None:
    at = H.wall(store)
    seeded_finding(store, at)
    got = ask(store, {"query": QUERY}, EmbedGateway())
    memories = got["memories"]
    (line,) = [m for m in memories if FOUND in m]
    assert findings.HEADING in memories
    assert memories.index(findings.HEADING) == memories.index(line) - 1
    assert "looked it up myself" in line
    assert line.startswith(H.day_of(at).isoformat()), line
    assert memories.count(findings.HEADING) == 1


# ----------------------------------------------------- 3. retracted, never


def test_a_retracted_finding_is_not_returned(store) -> None:
    at = H.wall(store)
    key = H.question(store, "what is in the Star Trek starter set?", at=at)
    words = "Each Star Trek starter deck holds forty cards and a rules insert"
    assert inner_life._detail_curiosity(store, {"key": key, "text": words,
                                                "source": H.SOURCE_URL}, now=at)
    gateway = EmbedGateway()
    embed_all(store, gateway)
    before = ask(store, {"query": QUERY}, gateway)
    assert any(words in m for m in before["memories"]), before

    by = int(store.append("ledger", {"source": "memory", "json": {"event": "test.retract"}},
                          writer="test"))
    assert curiosity.retire(store, key, now=at + 1, by=by, why="a test retraction")
    after = ask(store, {"query": QUERY}, gateway)
    assert not any(words in m for m in after["memories"]), after


# -------------------------------------------------- 4. once, by the page


def test_a_finding_a_page_keeps_appears_once(store) -> None:
    at = H.wall(store)
    ref = seeded_finding(store, at)
    other = "Star Trek booster packs hold fifteen cards and one rare"
    H.finding(store, H.goal(store, "Collect the Star Trek boosters", subject="boosters",
                            at=at)["id"], other, at=at)
    H.run_pages(store, at)
    #: BRIEF 864: a finding reaches its subject page by its meaning, in the
    #: brain's `page_reads` leg: one judging call, here answering the Star Trek
    #: page for the starter-set finding and none for the boosters one.
    page = pages.lookup(store, SUBJECT)
    assert page is not None, page
    asyncio.run(page_reads.file_reads(
        store, JudgeGateway(page["id"]), target_date=H.day_of(at), now=H.night_now(at),
        tz=DEFAULT_TZ))
    page = pages.lookup(store, SUBJECT)
    assert page is not None and ref in H.refs(page), page

    asked = ask(store, {"query": QUERY}, EmbedGateway())
    lines = [m for m in asked["memories"] if FOUND in m]
    assert len(lines) == 1, asked
    assert f"page about {page.get('name')}" in lines[0]

    by_page = ask(store, {"about": SUBJECT, "depth": "rows"}, EmbedGateway())
    assert sum(FOUND in m for m in by_page["memories"]) == 1, by_page
    #: A finding on the subject the page does not keep comes after its rows.
    assert any(other in m for m in by_page["memories"]), by_page


# ---------------------------------------------- 5. the budget, 2,000 held


def test_the_tools_latency_budget_holds_with_two_thousand_findings(store) -> None:
    at = H.wall(store)
    for i in range(2000):
        store.append("ledger", {"source": findings.LOOKUP_SOURCE, "json": {
            "event": findings.LOOKUP_EVENT, "goal": f"g{i}", "n": 1, "found": 1,
            "at": at, "step": f"look up topic {i}",
            "finding": f"Topic {i} note about subject{i} and its history"}},
            writer="test")
    seeded_finding(store, at)
    gateway = EmbedGateway()
    assert embed_all(store, gateway) == 2001
    tool = H.tools()["recall_memory"]
    ask(store, {"query": QUERY}, gateway)
    best = float("inf")
    for _ in range(3):
        t0 = time.perf_counter()
        got = ask(store, {"query": QUERY}, gateway)
        best = min(best, time.perf_counter() - t0)
    assert any(FOUND in m for m in got["memories"]), got
    assert not tool.announced and tool.expected_s == 0.3
    assert best <= tool.expected_s, f"recall_memory took {best:.3f} s with 2,001 findings"


# ---------------------------------------------- the backfill and the index


def test_the_nightly_backfill_writes_old_details_and_embeds_what_has_no_vector(store) -> None:
    at = H.wall(store)
    seeded_finding(store, at)
    key = H.question(store, "how many cards are in a Star Trek deck?", at=at)
    #: A DETAIL kept before 566: on the question's row only.
    row = store.get("state", key)["json"]
    row["details"] = [{"text": "Forty cards make a Star Trek deck", "source": H.SOURCE_URL,
                       "ts": at}]
    store.set("state", key, {"json": row}, writer="test")
    gateway = EmbedGateway()
    out = asyncio.run(findings.backfill(store, gateway, now=at))
    assert out["materialized"] == 1 and out["embedded"] == 2 and out["error"] is None, out
    assert {c["consumer"] for c in gateway.calls} == {findings.CONSUMER_BACKFILL}
    again = asyncio.run(findings.backfill(store, gateway, now=at))
    assert again["materialized"] == 0 and again["embedded"] == 0, again
    got = ask(store, {"query": "cards star trek deck"}, gateway)
    assert any("Forty cards make a Star Trek deck" in m for m in got["memories"]), got


def test_the_index_condition_is_the_modules() -> None:
    from brain.store import migrate

    sql = migrate.render(migrate.MIGRATIONS_DIR / "0026_findings_index.sql")
    sources = ", ".join(f"'{s}'" for s in findings.FINDING_SOURCES)
    events = ", ".join(f"'{e}'" for e in findings.FINDING_EVENTS)
    assert sql.count(f"source IN ({sources})") == 3
    assert sql.count(f"'$.event') IN ({events})") == 3
    #: and none of them is a source the automatic recall reads.
    assert not set(findings.FINDING_SOURCES) & set(recall.LEDGER_SOURCES)


def test_a_detail_is_embedded_at_its_write_by_the_inner_lifes_pass(store) -> None:
    """The wiring the pass takes (`_finding_mark` before `apply_effects`,
    `_embed_findings` after): the DETAIL's finding has its vector at once."""
    at = H.wall(store)
    key = H.question(store, "what is in the Star Trek starter set?", at=at)
    effects = [{"kind": "DETAIL", "key": key, "text": "Two decks of forty cards each",
                "source": H.SOURCE_URL}]
    mark = inner_life._finding_mark(store, effects)
    assert mark is not None
    inner_life.apply_effects(store, effects, now=at)
    gateway = EmbedGateway()
    asyncio.run(inner_life._embed_findings(store, gateway, mark))
    assert findings.missing_vector_ids(store) == []
    assert [c["consumer"] for c in gateway.calls] == [findings.CONSUMER_WRITE]
    assert inner_life._finding_mark(store, [{"kind": "NOTE"}]) is None
