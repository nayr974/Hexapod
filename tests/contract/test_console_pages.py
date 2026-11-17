"""The topic pages' review page (topics-design-draft 3.8, ruling 4).

READ ONLY: "No, no export. But I would be interested in a console page where
I could review what's there for debugging." Every landing of the design adds
to what the page shows; the arm that never changes is the first one: the
view registers no write route.

The fixture chain (`store`, `app`, `client`, `seeded`) is `conftest.py`'s.

DRAFT: written on a box with no pytest; none of these arms has been run.
"""

from __future__ import annotations

import re
from pathlib import Path

from mind import pages
from tests.rules import pages_harness as H

from .test_console_api import auth

PAGES_PREFIX = "/api/mind/pages"
READ_METHODS = {"GET", "HEAD", "OPTIONS"}
SPA = Path(__file__).resolve().parents[2] / "console" / "index.html"


def _seed(store) -> float:
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner")
    H.question(store, "What does Allison do for work?", about="Allison", at=at)
    H.run_pages(store, at)
    return at


def test_the_review_page_registers_no_write_route(app) -> None:
    """Ruling 3 and 4: nobody files, unfiles, merges or splits by hand. Every
    route under the pages prefix is a read, and there is at least one."""
    found = [r for r in app.routes if str(getattr(r, "path", "")).startswith(PAGES_PREFIX)]
    assert found, "the review page has no route at all"
    for route in found:
        methods = set(getattr(route, "methods", None) or ())
        assert methods <= READ_METHODS, f"{route.path} answers {sorted(methods)}"


def test_the_spa_view_calls_only_the_two_read_routes() -> None:
    """The view's own block fetches `/api/mind/pages` and nothing else, and
    never passes a method or a body to `api()`."""
    script = SPA.read_text(encoding="utf-8")
    block = script.split('VIEWS.push({ id: "pages"', 1)[1].split("VIEWS.push(", 1)[0]
    paths = set(re.findall(r'["\'](/api/[A-Za-z0-9_./\-]*)', block))
    assert paths and all(p.startswith(PAGES_PREFIX) for p in paths), paths
    assert "method:" not in block and "body:" not in block


def test_the_routes_need_the_token(client) -> None:
    assert client.get(PAGES_PREFIX).status_code == 401
    assert client.get(f"{PAGES_PREFIX}/allison").status_code == 401


def test_the_list_renders_on_an_empty_store(client) -> None:
    r = client.get(PAGES_PREFIX, headers=auth())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pages"] == [] and "mind.page.*" in body["missing"]


def test_the_list_shows_every_page_with_its_kind_state_and_rows(client, seeded) -> None:
    _seed(seeded)

    body = client.get(PAGES_PREFIX, headers=auth()).json()

    (row,) = [p for p in body["pages"] if p["id"] == "allison"]
    assert row["name"] == "Allison" and row["kind"] == "person"
    assert row["state"] == "active"
    assert row["rows"] == {pages.K_FACT: 1, pages.K_CURIOSITY: 1}
    assert body["last_pass"]["ok"] is True and "filed" in body["last_pass"]
    assert [p["id"] for p in body["pages"]] == sorted(p["id"] for p in body["pages"])


def test_one_page_shows_each_row_and_why_it_is_there(client, seeded) -> None:
    _seed(seeded)

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    by_kind = {m["kind"]: m for m in body["members"]}
    assert by_kind[pages.K_FACT]["why"] in ("by key", "by the writer, as it was written")
    assert by_kind[pages.K_CURIOSITY]["why"] == "by key"
    assert by_kind[pages.K_FACT]["standing"] == pages.TOLD
    assert by_kind[pages.K_FACT]["held"] == pages.HELD_KEPT
    assert "Allison is his partner" in by_kind[pages.K_FACT]["line"]
    assert "What does Allison do for work?" in by_kind[pages.K_CURIOSITY]["line"]
    assert {s["event"] for s in body["series"]} == {pages.EV_FILED}
    assert body["unfiled"] == []


def test_a_withdrawn_row_shows_as_ruled_out_with_its_reason(client, seeded) -> None:
    at = _seed(seeded)
    key = next(m["ref"] for m in pages.members(pages.load_page(seeded, "allison"))
               if m["kind"] == pages.K_FACT)
    assert H.call(seeded, "forget_fact", {"key": key})["ok"]
    H.run_pages(seeded, at)

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    assert {"ref": key, "why": pages.WHY_WITHDRAWN} in body["unfiled"]
    assert pages.EV_UNFILED in {s["event"] for s in body["series"]}


def test_a_page_id_is_validated_at_the_boundary(client) -> None:
    """A new input type is refused as 400 before the store is read."""
    for bad in ("Allison", "a..b", "a b", "-a", "a" * 80, "mind.page.x"):
        r = client.get(f"{PAGES_PREFIX}/{bad}", headers=auth())
        assert r.status_code == 400, (bad, r.status_code)
    assert client.get(f"{PAGES_PREFIX}/nobody-here", headers=auth()).status_code == 404


def test_reading_the_page_writes_nothing(client, seeded) -> None:
    _seed(seeded)
    before = H.raw_rows(seeded)
    rows = len(seeded.query("ledger", order="id"))
    view = seeded.get("state", pages.page_key("allison"))["json"]

    client.get(PAGES_PREFIX, headers=auth())
    client.get(f"{PAGES_PREFIX}/allison", headers=auth())

    H.unchanged(before, H.raw_rows(seeded))
    assert len(seeded.query("ledger", order="id")) == rows
    assert seeded.get("state", pages.page_key("allison"))["json"] == view


# ------------------------------------------- landing 2: candidates, and why


def test_a_candidate_shows_as_one_with_the_words_it_matched_on(client, seeded) -> None:
    """3.8: "by the matcher with the words matched; candidate or kept"."""
    at = H.wall(seeded)
    H.told_fact(seeded, "Allison", "Allison is his partner")
    turn = H.his_turn(seeded, "Allison and I are off to Tofino next month")
    H.run_pages(seeded, at)

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    (row,) = [m for m in body["members"] if m["ref"] == f"t{turn}"]
    assert row["held"] == pages.HELD_CANDIDATE
    assert row["why"].startswith("by the matcher on: ") and "allison" in row["why"]
    assert row["standing"] == pages.TOLD and "Tofino" in row["line"]
    listed = client.get(PAGES_PREFIX, headers=auth()).json()
    (summary,) = [p for p in listed["pages"] if p["id"] == "allison"]
    assert summary["candidates"] >= 1 and pages.K_TURN not in summary["rows"]


# ----------------------- landing 3: every level, its paths, versions, the run


def _carded(store) -> float:
    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.told_fact(store, "Allison", "Allison works at the clinic", kind="life", run_id="run-b")
    H.night(store, at, H.Gateway(H.card_reply(
        known=[("She is his partner", ["Allison is his partner"]),
               ("She works at a clinic", ["works at the clinic"])],
        missing=["what she does there"], gist="Allison: his partner",
        summary="His partner; she works at a clinic.", summary_from=(1, 2))))
    return at


def test_one_page_shows_every_level_and_each_lines_path_to_its_rows(client, seeded) -> None:
    """3.8: gist, short, card, with each line followed down to the rows it
    rests on, its standing and "not confirmed"."""
    _carded(seeded)

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    levels = body["levels"]
    assert levels["written"] is True
    assert levels["gist"]["text"] == "Allison: his partner"
    assert [f["text"] for f in levels["gist"]["from"]] == ["She is his partner"]
    assert levels["short"]["known"] == [k["line"] for k in levels["known"]]
    first = levels["known"][0]
    assert first["standing"] == pages.TOLD and first["confirmed"] is False
    assert "not confirmed" in first["line"]
    (row,) = first["rows"]
    assert row["ref"].startswith("fact.allison.") and "Allison is his partner" in row["line"]
    assert levels["missing"] == ["what she does there"]
    assert body["run"]["calls"] == 1 and body["run"]["lines_uncited"] == 0
    listed = client.get(PAGES_PREFIX, headers=auth()).json()
    (summary,) = [p for p in listed["pages"] if p["id"] == "allison"]
    assert summary["rev"] == 1 and summary["card_at"] and summary["due"] is False
    assert listed["last_cards"]["written"] == ["allison"]


def test_the_versions_and_a_struck_line_show_on_the_page(client, seeded) -> None:
    _carded(seeded)
    key = next(m["ref"] for m in pages.members(pages.load_page(seeded, "allison"))
               if m["ref"].endswith("allison-is-his-partner"))
    assert H.call(seeded, "forget_fact", {"key": key})["ok"]

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    (version,) = body["versions"]
    assert version["why"] == pages.WHY_WITHDRAWN
    assert version["changes"]["known_removed"] == ["She is his partner"]
    assert len(version["card"]["known"]) == 2, "the card as it was, whole"
    gist = body["levels"]["gist"]
    assert gist["stale"] is True and gist["from"][0]["struck"] is True
    assert gist["text"] == "Allison: She works at a clinic"
    assert {"ref": key, "why": pages.WHY_WITHDRAWN} in body["unfiled"]


# --------------------------------------------- landing 4: the prefix index


def test_the_list_shows_the_index_as_it_would_be_sealed(client, seeded) -> None:
    from brain.context import blocks

    _carded(seeded)

    body = client.get(PAGES_PREFIX, headers=auth()).json()

    index = body["index"]
    assert index["text"].startswith(blocks.PAGES_INDEX_HEADER)
    assert "- Allison: his partner" in index["text"]
    assert 0 < index["tokens"] <= index["budget"] == blocks.PAGES_INDEX_BUDGET_TOKENS
    assert index["on_turn"] == ["allison"]


# ------------------------------------ landing 6: want against bar, earlier


def test_the_list_shows_each_pages_want_against_its_bar(client, seeded) -> None:
    from mind import page_cards

    _carded(seeded)
    key = next(m["ref"] for m in pages.members(pages.load_page(seeded, "allison"))
               if m["ref"].endswith("allison-is-his-partner"))
    assert H.call(seeded, "forget_fact", {"key": key})["ok"]

    listed = client.get(PAGES_PREFIX, headers=auth()).json()

    (row,) = [p for p in listed["pages"] if p["id"] == "allison"]
    assert row["bar"] > page_cards.BAR_BASE and row["want"] >= page_cards.JUMP
    assert [j["why"] for j in row["jumps"]] == ["a cited row left the page"]
    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()
    assert body["levels"]["earlier"] == [] and body["levels"]["unsure"] == []


# ------------------------------- landing 8: links kept and refused, reasons


def test_one_page_shows_its_links_with_their_reasons(client, seeded) -> None:
    from mind import interests, page_links

    at = H.wall(seeded)
    H.told_fact(seeded, "Allison", "Allison is his partner", run_id="run-a")
    seed = H.his_turn(seeded, "the Tofino trip is booked for next month")
    state = interests.load(seeded)
    interests.touch(state, "Tofino trip", source=interests.SOURCE_THEME, ref=f"turn:{seed}",
                    now=at)
    interests.save(seeded, state, now=at)
    key = H.told_fact(seeded, "Ryan", "Ryan and Allison are going on the Tofino trip in May",
                      kind="event", run_id="run-both")

    def reply(messages):
        if "Page: Allison" in messages[-1]["content"]:
            return H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
        return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                            gist="Tofino trip: next month", summary="A trip.")(messages)

    H.night(seeded, at, H.Gateway(reply, reply))
    H.run_pages(seeded, at)

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    (link,) = body["links"]["kept"]
    assert link["to"] == "tofino-trip" and link["why"] == page_links.SHARED_WHY
    assert link["source"] == page_links.SOURCE_SHARED and link["refs"] == [key]
    assert 0 < link["strength_now"] <= page_links.LINK_STRENGTH
    assert body["links"]["refused"] == [] and body["links"]["proposed"] == []
    assert body["links"]["apart"] == []
    assert pages.EV_LINK_KEPT in {s["event"] for s in body["series"]}
