"""BRIEF 937: the console's page view draws links as they stand.

Ryan, 12-10: "oh they are marked as refused - but the links diagram and other
lists still shows them". The page view handed the diagram every pair the row
named (kept, proposed and refused alike), its kept table every `links` entry
(one the writer refused, one the other page withdrew with its ground, 935a),
and the counts counted them as kept. Now the server's view sends only the
links that stand under `links.kept`; a refused, withdrawn or still-proposed
pair is listed apart under `links.not_drawn` with its state and reason, which
the page draws as a collapsed list labelled as such; and the counts on the
page, the list and the home widget count kept links only.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from brain.console import pages_views
from brain.store import Store
from mind.common import iso

from mind import page_links, pages
from tests.rules import pages_harness as H

SPA = Path(__file__).resolve().parents[2] / "console" / "index.html"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-937.db") as handle:
        yield handle


def _link(page: dict, other: dict, at: float) -> None:
    page["links"] = [*(x for x in page.get("links") or () if x["to"] != other["id"]),
                     {"to": other["id"], "name": other["name"], "why": "kept",
                      "refs": [], "strength": 1.0, "at": iso(at), "source": "shared"}]


def _seed(store) -> float:
    """`hub` holds five ties: one link that stands, one the writer refused
    (still on both rows' `links`), one the other page withdrew with its
    ground, one withdrawn on this side, and one still proposed."""
    at = H.wall(store)
    hub, kept, refd, gone, prop = (pages.empty_page(pid, name=pid.title())
                                   for pid in ("hub", "kept", "refd", "gone", "prop"))
    for a, b in ((hub, kept), (hub, refd), (hub, gone)):
        _link(a, b, at)
        _link(b, a, at)
    #: The writer refused a pair both rows still hold as a link.
    assert page_links.refuse_pair(store, hub, refd, why="not the same thing", now=at)
    #: The other page withdrew its side with its ground (935a); this side has
    #: not followed yet.
    side = gone["links"].pop()
    gone["retracted_links"] = [{**side, "retracted_at": iso(at + 60),
                                "retracted_why": "its ground left gone",
                                "rule": page_links.GROUND_GONE_RULE}]
    #: Withdrawn on this side (935a's `retracted_links`), no link held.
    hub["retracted_links"] = [{"to": "old", "name": "Old", "why": "kept", "refs": [],
                               "strength": 1.0, "at": iso(at), "retracted_at": iso(at + 60),
                               "retracted_why": "its ground left hub",
                               "rule": page_links.GROUND_GONE_RULE}]
    hub["related"] = [{"to": pid, "name": pid.title(), "why": "kept", "gist": "", "strength": 1.0}
                      for pid in ("kept", "refd", "gone")]
    #: Still proposed, on both rows as `propose_pair` leaves them.
    for page, other in ((hub, "prop"), (prop, "hub")):
        page["proposals"] = [{"to": other, "score": 0.8, "at": iso(at), "n": 1}]
    for p in (hub, kept, refd, gone, prop):
        pages.save_page(store, p, now=at)
    return at


def test_a_refused_and_a_withdrawn_pair_are_not_in_the_diagrams_data(store) -> None:
    _seed(store)

    body = pages_views.page(store, "hub")

    links = body["links"]
    #: The diagram and the kept table draw `kept`: the one link that stands.
    assert [x["to"] for x in links["kept"]] == ["kept"]
    #: Nothing else the diagram could draw is sent. BRIEF 958: `people`, the
    #: links that stand to a person's page, here none.
    assert set(links) == {"kept", "people", "not_drawn", "apart"}
    assert links["people"] == []
    #: The rest are listed apart, each with its state and reason.
    by_to = {x["to"]: x for x in links["not_drawn"]}
    assert {to: x["state"] for to, x in by_to.items()} == {
        "refd": "refused", "gone": "withdrawn", "old": "withdrawn", "prop": "proposed"}
    assert by_to["refd"]["why"] == "refused: not the same thing"
    assert by_to["gone"]["why"] == "its ground left gone"
    assert by_to["old"]["why"] == "its ground left hub"
    assert "waiting on the writer" in by_to["prop"]["why"]
    #: A withdrawn pair carries its rule and when (935a's `retracted_links`).
    for to in ("gone", "old"):
        assert by_to[to]["rule"] == page_links.GROUND_GONE_RULE and by_to[to]["at"]
    assert by_to["refd"]["at"]
    #: The related list carries the kept link only.
    assert [x["to"] for x in body["page"]["related"]] == ["kept"]


def test_the_counts_count_kept_links_only(store) -> None:
    _seed(store)

    one = pages_views.page(store, "hub")["summary"]["links"]
    listed = pages_views.pages(store)
    by_id = {p["id"]: p["links"] for p in listed["pages"]}

    assert one == {"proposed": 1, "kept": 1, "refused": 1, "withdrawn": 2}
    assert by_id["hub"] == one
    assert by_id["refd"] == {"proposed": 0, "kept": 0, "refused": 1, "withdrawn": 0}
    assert by_id["gone"] == {"proposed": 0, "kept": 0, "refused": 0, "withdrawn": 1}
    assert by_id["kept"]["kept"] == 1
    #: As pairs over every page: the home widget's numbers.
    assert listed["links"] == {"proposed": 1, "kept": 1, "refused": 1, "withdrawn": 2}


def _fn(script: str, head: str) -> str:
    return script.split(head, 1)[1].split("\n}\n", 1)[0]


def test_the_page_draws_kept_only_and_lists_the_rest_collapsed_and_labelled() -> None:
    script = SPA.read_text(encoding="utf-8")
    graph = _fn(script, "function linkGraph(")
    assert "K.kept" in graph and "K.proposed" not in graph and "K.refused" not in graph
    part = script.split('box.appendChild(el("h3", null, "links"));', 1)[1].split(
        'box.appendChild(el("h3", null, "versions', 1)[0]
    assert "K.proposed" not in part and "K.refused" not in part
    assert 'el("details"' in part and "K.not_drawn" in part
    assert "not links, not drawn: refused, withdrawn or still proposed" in part
    assert '["to", "state", "why", "rule", "at"]' in part
    #: The home widget's glance and the list's count are the kept links.
    glance = script.split('["Links", {', 1)[1].split("fig:", 1)[0]
    assert re.search(r'glRows\(\[\["kept", t\.kept\]\]\)', glance)
    assert "const linkCounts = l => l ? String(l.kept) : \"\";" in script
    body = _fn(script, "function linksBody(")
    assert "t.proposed" not in body and "t.refused" not in body
