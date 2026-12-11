"""The topic pages' review page (topics-design-draft 3.8, ruling 4).

READ ONLY: "No, no export. But I would be interested in a console page where
I could review what's there for debugging." Every landing of the design adds
to what the page shows; the arm that never changes is the first one: the
view registers no write route.

The fixture chain (`store`, `app`, `client`, `seeded`) is `conftest.py`'s.

541 ran them (the draft was written on the planning box and never run).
"""

from __future__ import annotations

import re
from pathlib import Path

from mind import pages
from tests.rules import pages_harness as H

from . import test_console_api as _console_api
from .test_console_api import auth

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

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
    #: Read from the OpenAPI document, as `test_console_api` does: FastAPI
    #: wraps an included router in one entry, so `app.routes` is not flat.
    found = {path: {m.upper() for m in ops}
             for path, ops in app.openapi()["paths"].items()
             if path.startswith(PAGES_PREFIX)}
    assert found, "the review page has no route at all"
    for path, methods in found.items():
        assert methods <= READ_METHODS, f"{path} answers {sorted(methods)}"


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
    assert H.forget(seeded, {"key": key})["ok"]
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
    assert H.forget(seeded, {"key": key})["ok"]

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    (version,) = body["versions"]
    assert version["why"] == pages.WHY_WITHDRAWN
    assert version["changes"]["known_removed"] == ["She is his partner"]
    assert len(version["card"]["known"]) == 2, "the card as it was, whole"
    gist = body["levels"]["gist"]
    assert gist["stale"] is True and gist["from"][0]["struck"] is True
    assert gist["text"] == "Allison: She works at a clinic"
    assert {"ref": key, "why": pages.WHY_WITHDRAWN} in body["unfiled"]


def test_every_page_view_list_it_uses_is_declared() -> None:
    """543: the draft pushed onto `PAGE_LIST_PARTS`, which nothing declared,
    so the SPA's script threw a ReferenceError at load and NO view rendered.
    Every `PAGE_*` name the script uses is declared by a `const`, and the
    list's parts are drawn. Fails on the draft's `console/index.html`."""
    script = SPA.read_text(encoding="utf-8")
    used = set(re.findall(r"\b(PAGE_[A-Z_]+)\b", script))
    declared = set(re.findall(r"(?:^const\s+|\],\s*)(PAGE_[A-Z_]+)\s*=", script, flags=re.M))
    assert used and used <= declared, sorted(used - declared)
    assert "PAGE_LIST_PARTS.forEach(" in script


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


# ------------------------------------------- landing 5: the armed questions


def test_one_page_shows_the_question_each_gap_armed(client, seeded) -> None:
    """545 (3.6, 3.8): the review page shows what the landing built: each
    missing line's question, its route (a lookup first) and nights armed,
    and the question is one of the page's rows. Fails with `asks` removed
    from `pages_views.levels`."""
    _carded(seeded)

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    (ask,) = body["levels"]["asks"]
    assert ask["line"] == "what she does there" and ask["route"] == "search"
    assert ask["n"] == 1 and ask["key"].startswith("curiosity.about-allison")
    assert ask["key"] in {m["ref"] for m in body["members"]}
    assert 'table(["line", "route", "n", "answered", "key", "at"], L.asks' in \
        SPA.read_text(encoding="utf-8")


# ------------------------------------ landing 6: want against bar, earlier


def test_the_list_shows_each_pages_want_against_its_bar(client, seeded) -> None:
    from mind import page_cards

    _carded(seeded)
    key = next(m["ref"] for m in pages.members(pages.load_page(seeded, "allison"))
               if m["ref"].endswith("allison-is-his-partner"))
    assert H.forget(seeded, {"key": key})["ok"]

    listed = client.get(PAGES_PREFIX, headers=auth()).json()

    (row,) = [p for p in listed["pages"] if p["id"] == "allison"]
    assert row["bar"] > page_cards.BAR_BASE and row["want"] >= page_cards.JUMP
    assert [j["why"] for j in row["jumps"]] == ["a cited row left the page"]
    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()
    assert body["levels"]["earlier"] == [] and body["levels"]["unsure"] == []


# ------------------------------------------------ landing 7: the digests


def test_one_page_shows_its_digests_each_line_with_its_rows(client, seeded,
                                                            monkeypatch) -> None:
    """3.9 (a), on the review page: each digest with its span, its rows, and
    every line's path to the rows under it; a withdrawn row leaves it stale."""
    from mind import page_cards

    at = _carded(seeded)
    for n, thing in enumerate(("gardening", "sailing", "pottery", "chess", "baking")):
        H.told_fact(seeded, "Allison", f"Allison likes {thing}", kind="pref",
                    run_id=f"run-l{n}")
    monkeypatch.setattr(page_cards, "INPUT_TOKENS", 60)
    monkeypatch.setattr(page_cards, "SPAN_TOKENS", 40)

    def digest(messages):
        rows = H.shown_rows(messages)
        liked = [t for t, line in rows.items() if " likes " in line] or list(rows)
        return {"lines": [{"text": "She likes several pastimes", "refs": liked}]}

    H.night(seeded, at, H.Gateway(digest, H.card_reply(
        known=[("She is his partner", ["Allison is his partner"])])))
    (made,) = pages.load_page(seeded, "allison")["digests"]
    gone = made["lines"][0]["refs"][0]
    assert len(made["refs"]) > 1, "a digest of one row would be retired, not stale"
    #: The withdrawal's own path (what `forget_fact` and `_withdraw` call).
    assert pages.withdraw(seeded, gone, now=H.night_now(at)) == ["allison"]

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    (shown,) = body["levels"]["digests"]
    assert shown["id"] == made["id"] and shown["from"] and shown["to"]
    assert shown["stale"] is True and shown["merged_into"] is None and shown["retired"] is None
    (line,) = shown["lines"]
    assert line["text"] == "She likes several pastimes"
    assert line["rows"] and all(r["ref"] != gone for r in line["rows"])
    assert "L.digests || []" in SPA.read_text(encoding="utf-8")


# ------------------------------- landing 8: links kept and refused, reasons


def _linked_allison(seeded) -> str:
    """Her page linked to a subject (the Tofino trip) and to a person (his
    page, 669): the shared fact's key."""
    from mind import interests

    at = H.wall(seeded)
    H.told_fact(seeded, "Allison", "Allison is his partner", run_id="run-a")
    seed = H.his_turn(seeded, "the Tofino trip is booked for next month")
    state = interests.load(seeded)
    interests.touch(state, "Tofino trip", source=interests.SOURCE_THEME, ref=f"turn:{seed}",
                    now=at)
    interests.save(seeded, state, now=at)
    key = H.told_fact(seeded, "Ryan", "Ryan and Allison are going on the Tofino trip in May",
                      kind="event", run_id="run-both")

    from tests.rules.test_pages_08_links import his_card

    def reply(messages):
        if "Page: Ryan" in messages[-1]["content"]:
            return his_card(messages)
        if "Page: Allison" in messages[-1]["content"]:
            return H.card_reply(known=[("She is his partner", ["is his partner"])],
                                gist="Allison: his partner", summary="His partner.")(messages)
        return H.card_reply(known=[("The Tofino trip is booked", ["is booked"])],
                            gist="Tofino trip: next month", summary="A trip.")(messages)

    H.night(seeded, at, H.Gateway(reply, reply, reply))
    H.run_pages(seeded, at)
    #: BRIEF 935: the shared row proposes; the writer keeps the pairs.
    from tests.rules.test_pages_08_links import judge_shared

    judge_shared(seeded, at, key)
    return key


def test_958_a_pages_links_to_PEOPLE_are_listed_apart_and_none_is_withdrawn(
        client, seeded) -> None:
    """BRIEF 958 (decision 403, Ryan: "Maybe show person links seperately?"):
    a page's links to people are their own list beside its links to subjects,
    each with the same fields, and moving them withdraws nothing: the page's
    count of links that stand is the two together, and nothing is not drawn.

    MUTATION: the pre-958 view, which put his page among the subjects in
    `kept` and had no `people` list."""
    from mind import pages as mind_pages

    _linked_allison(seeded)
    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()
    links = body["links"]
    subjects = {x["to"] for x in links["kept"]}
    people = {x["to"] for x in links.get("people", ())}
    assert people == {"ryan"}, links
    assert subjects == {"tofino-trip"}, links
    assert not subjects & people
    for x in links["people"]:
        assert {"to", "why", "source", "strength_now", "refs"} <= set(x), x
        other = client.get(f"{PAGES_PREFIX}/{x['to']}", headers=auth()).json()
        assert mind_pages.is_person_page(other["page"]), x
    #: Nothing withdrawn: the summary's count of links that stand is both.
    assert body["summary"]["links"]["kept"] == len(subjects) + len(people)
    assert links["not_drawn"] == []


def test_958_the_page_view_draws_subjects_and_lists_people_apart() -> None:
    """BRIEF 958: the diagram draws the subject links by default and the
    people as their own group behind a toggle; the lists are two sections.

    MUTATION: the pre-958 bundle, whose graph and table read `kept` alone."""
    src = SPA.read_text(encoding="utf-8")
    assert "K.people" in src
    assert "links to people" in src and "links to subjects" in src
    assert re.search(r"linkGraph\([^)]*,\s*K,\s*[\w.]+\)", src), "the graph takes the toggle"
    assert 'type: "checkbox"' in src and "draw the people" in src


def test_one_page_shows_its_links_with_their_reasons(client, seeded) -> None:
    from mind import page_links
    from tests.rules.test_pages_08_links import JUDGED_WHY

    key = _linked_allison(seeded)
    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    #: BRIEF 669: the row is on his page too, so she is linked to him as well;
    #: BRIEF 958: his is a person's page, listed under `people`.
    assert [x["to"] for x in body["links"]["kept"]] == ["tofino-trip"]
    assert [x["to"] for x in body["links"]["people"]] == ["ryan"]
    (link,) = body["links"]["kept"]
    assert link["to"] == "tofino-trip" and link["why"] == JUDGED_WHY
    assert link["source"] == page_links.SOURCE_SHARED and link["refs"] == [key]
    assert 0 < link["strength_now"] <= page_links.LINK_STRENGTH
    #: BRIEF 937: nothing refused, withdrawn or proposed, so nothing not drawn.
    assert body["links"]["not_drawn"] == []
    assert body["links"]["apart"] == []
    assert pages.EV_LINK_KEPT in {s["event"] for s in body["series"]}


def test_one_page_shows_the_pages_it_is_held_apart_from_by_the_interests_row(
        client, seeded) -> None:
    """BRIEF 548: `apart` was read from the page's newest series rows
    (`SERIES_LIMIT`), so a ruling older than the newest rows fell off it. It
    is the interests row's own list (`interests.APART_MEMBER`), as the
    matcher reads it."""
    from mind import interests

    _carded(seeded)
    state = interests.load(seeded)
    state[interests.APART_MEMBER] = [["allison", "tofino-trip"], ["other", "zed"]]
    interests.save(seeded, state, now=H.wall(seeded))

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    assert body["links"]["apart"] == ["tofino-trip"]


def test_one_page_shows_the_names_it_goes_by_each_with_its_rows(client, seeded) -> None:
    """Landing 10 (BRIEF 550): the list and the page carry the names a page
    goes by (the one matcher's aliases), and the page each name's rows."""
    at = H.wall(seeded)
    H.told_fact(seeded, "Allison", "Allison is his partner", run_id="run-a")
    ally = H.told_fact(seeded, "Allison", "Allison goes by Ally with her friends",
                       kind="trait", run_id="run-b")
    build = H.card_reply(known=[("She is his partner", ["is his partner"])],
                         gist="Allison: his partner", summary="His partner.")
    H.night(seeded, at, H.Gateway(lambda m: {**build(m), "names": ["Ally"]}))

    listed = client.get(PAGES_PREFIX, headers=auth()).json()
    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()

    (row,) = [p for p in listed["pages"] if p["id"] == "allison"]
    assert row["names"] == ["Ally"] and body["summary"]["names"] == ["Ally"]
    (named,) = body["levels"]["names"]
    assert named["name"] == "Ally" and [r["ref"] for r in named["rows"]] == [ally]
    assert "goes by Ally" in named["rows"][0]["line"]
    assert "Also called: " in SPA.read_text(encoding="utf-8")


def test_a_forgotten_page_shows_nothing_that_was_on_it(client, seeded) -> None:
    """BRIEF 550: a tombstone's page view showed its earlier cards (the
    `page.revised` rows hold each previous card whole) and the series rows'
    words: what he had forgotten, on the review page. It shows the mark,
    the ids, and no words of hers."""
    from mind import people

    at = H.wall(seeded)
    partner = H.told_fact(seeded, "Allison", "Allison is his partner", run_id="run-a")
    H.told_fact(seeded, "Allison", "Allison sings in a choir", kind="pref", run_id="run-b")
    reply = H.card_reply(known=[("She is his partner", ["is his partner"]),
                                ("She sings in a choir", ["in a choir"])],
                         gist="Allison: his partner", summary="His partner, a singer.")
    H.night(seeded, at, H.Gateway(reply))
    assert H.forget(seeded, {"key": partner})["ok"]
    before = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()
    assert before["versions"] and "choir" in str(before), "the control: her card shows"

    people.forget(seeded, "Allison", now=at + 5.0)

    body = client.get(f"{PAGES_PREFIX}/allison", headers=auth()).json()
    assert body["summary"]["state"] == "forgotten"
    assert body["versions"] == []
    assert "choir" not in str(body) and "partner" not in str(body), body
