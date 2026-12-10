"""BRIEF 935 (c): the held links' catch-up and the bar replay, on a stub engine.

`tools/catch_up_935_links.py` puts each held shared or goal link not yet
judged through the new judgement (one call a pair, the card writer's tier,
a bench session), counts a vector link whose ground is gone, and on
`--apply` settles the plan by row: idempotent, nothing deleted.
`tools/replay_935_bar.py` prints one line per sampled item from the store's
current cards and grounds, on synthesized sample and key files.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.common import iso

from mind import page_links, pages
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-935b.db") as handle:
        yield handle


def _tools():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import catch_up_935_links as C
        import replay_935_bar as R
    finally:
        sys.path.remove(str(ROOT / "tools"))
    return C, R


class Stub:
    """The gateway's `complete_json`, scripted by the prompt's text."""

    def __init__(self, answer) -> None:
        self.answer, self.requests = answer, []

    async def complete_json(self, req: Any) -> dict:
        self.requests.append(req)
        return self.answer(req.messages[-1]["content"])


def _keep_if(word: str):
    return lambda body: ({"keep": True, "why": "both are about it", "refs": ["g1"]}
                         if word in body else {"keep": False, "why": "unrelated", "refs": []})


def _page(store, at, pid: str, name: str, *rows: tuple[str, str]) -> dict:
    page = pages.empty_page(pid, name=name)
    page["members"] = [{"ref": r, "kind": pages.K_TURN, "standing": pages.TOLD,
                        "held": pages.HELD_KEPT, "text": t} for r, t in rows]
    page["card_at"] = iso(at)
    return page


def _link(a: dict, b: dict, refs: list[str], at: float, *, source: str, **extra) -> None:
    for page, other in ((a, b), (b, a)):
        page.setdefault("links", []).append({
            "to": other["id"], "name": other["name"], "why": page_links.SHARED_WHY,
            "refs": list(refs), "strength": 1.0, "at": iso(at), "source": source, **extra})


def _seed(store) -> float:
    at = H.wall(store)
    both = f"t{H.his_turn(store, 'Allison is teaching me chess')}"
    stray = f"t{H.his_turn(store, 'ok sounds good')}"
    gone = f"t{H.his_turn(store, 'the kettle and the tea')}"
    allison = _page(store, at, "allison", "Allison", (both, "Allison is teaching me chess"))
    chess = _page(store, at, "chess", "Chess", (both, "Allison is teaching me chess"),
                  (stray, "ok sounds good"))
    kettle = _page(store, at, "kettle", "Kettle", (stray, "ok sounds good"))
    tea = _page(store, at, "tea", "Tea")
    tea["unfiled"] = {gone: "not about this page"}
    _link(allison, chess, [both], at, source="shared")
    _link(chess, kettle, [stray], at, source="shared")
    _link(kettle, tea, [gone], at, source="vector", judged=True)
    for page in (allison, chess, kettle, tea):
        pages.save_page(store, page, now=at)
    return at


def test_the_catch_up_judges_held_links_and_applies_by_row_once(store, capsys) -> None:
    C, _ = _tools()
    _seed(store)
    gw = Stub(_keep_if("teaching me chess"))

    held = C.held_pairs(store)
    judged = asyncio.run(C.judge_all(store, gw, held))

    by_pair = {(j["a"], j["b"]): j["verdict"] for j in judged}
    assert by_pair == {("allison", "chess"): "kept", ("chess", "kettle"): "withdrawn",
                       ("kettle", "tea"): "withdrawn"}
    assert len(gw.requests) == 2, "one call a judged pair; a gone ground needs none"
    for req in gw.requests:
        assert req.tier == "a" and req.tags["session_id"] == C.SESSION != "reachy"
        assert not req.presence_penalty and req.max_tokens
    lines = C.report(judged, held)
    assert "shared: kept 1, withdrawn 1, failed 0" in lines
    assert "vector_gone: kept 0, withdrawn 1, failed 0" in lines
    plan = C.plan_of(judged)
    done = C.apply_plan(store, plan, now=H.wall(store))
    assert done == {"kept": 1, "withdrawn": 2}
    assert page_links.link_of(pages.load_page(store, "chess"), "kettle") is None
    assert pages.load_page(store, "kettle")["retracted_links"], "withdrawn, not deleted"
    assert page_links.link_of(pages.load_page(store, "allison"), "chess")["judged"] is True
    assert C.apply_plan(store, plan, now=H.wall(store)) == {"skipped": 3}, "idempotent"
    assert C.held_pairs(store)["pairs"] == [], "nothing left to judge"


def test_the_bar_replay_prints_one_line_per_item(store, tmp_path, capsys) -> None:
    _, R = _tools()
    _seed(store)
    sample = tmp_path / "sample.json"
    key = tmp_path / "key.json"
    sample.write_text(json.dumps([
        {"item": 1, "card_a": "x", "card_b": "y", "ground": "Allison is teaching me chess"},
        {"item": 2, "card_a": "x", "card_b": "y", "ground": "ok sounds good"},
        {"item": 3, "card_a": "Bees: hives", "card_b": "Honey: jars",
         "ground": "the bees made honey"}]))
    key.write_text(json.dumps({
        "1": {"route": "shared", "page_a": "allison", "page_b": "chess"},
        "2": {"route": "shared", "page_a": "chess", "page_b": "kettle"},
        "3": {"route": "shared", "page_a": "bees", "page_b": "honey"}}))
    gw = Stub(lambda body: ({"keep": True, "why": "both", "refs": ["g1"]}
                            if "chess" in body or "honey" in body
                            else {"keep": False, "why": "unrelated", "refs": []}))

    t0 = time.monotonic()
    rows, ms = asyncio.run(R.replay(store, gw, json.loads(sample.read_text()),
                                    json.loads(key.read_text())))
    per_call = (time.monotonic() - t0) * 1000.0 / max(1, len(ms))

    assert [(r["item"], r["survives"]) for r in rows] == [(1, True), (2, False), (3, True)]
    assert all(set(r) == {"item", "survives", "why"} for r in rows)
    assert "Bees: hives" in gw.requests[2].messages[-1]["content"], "the sample stands in"
    print(f"935 link judgement, stub engine: {len(ms)} calls, {per_call:.1f} ms per call")
