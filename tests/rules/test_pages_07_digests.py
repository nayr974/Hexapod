"""Topic pages, landing 7: digests in layers.

`docs/architecture/topics-design-draft.md` 3.9 (a) and section 5 landing 7:
more rows than one call can hold are distilled, oldest span first, into a
dated digest whose every line cites its rows. No row is dropped at any layer.

The bound is made small for the test (`INPUT_TOKENS`), so nine short facts
are "more than one call can hold"; the rule under test is the same.

DRAFT: written on a box with no pytest; none of these arms has been run.
"""

from __future__ import annotations

import pytest
from brain.store import Store

from mind import page_cards, pages
from tests.rules import pages_harness as H

THINGS = ("gardening", "sailing", "pottery", "chess", "baking", "cycling", "birdsong",
          "crosswords")
PARTNER = "Allison is his partner"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-07.db") as handle:
        yield handle


@pytest.fixture()
def small_bound(monkeypatch):
    monkeypatch.setattr(page_cards, "INPUT_TOKENS", 120)
    monkeypatch.setattr(page_cards, "SPAN_TOKENS", 60)


def card(known=None, **extra):
    return H.card_reply(known=known or [("She is his partner", [PARTNER])],
                        gist="Allison: his partner", summary="His partner.", **extra)


def digest_reply(messages) -> dict:
    """A scripted digest: one line citing every `likes` row it was shown
    (every row, when the span holds none), and one line citing nothing."""
    rows = H.shown_rows(messages)
    assert rows, "a digest call with no rows"
    liked = [t for t, line in rows.items() if " likes " in line] or list(rows)
    return {"lines": [{"text": "She likes several pastimes", "refs": liked},
                      {"text": "She is probably very busy", "refs": []}]}


def many_rows(store) -> tuple[float, list[str]]:
    """Her page with a card over one fact and eight more facts under it."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-p")
    keys = [H.told_fact(store, "Allison", f"Allison likes {thing}", kind="pref",
                        run_id=f"run-{n}") for n, thing in enumerate(THINGS)]
    assert H.night(store, at, H.Gateway(card()))["written"] == ["allison"]
    return at, keys


def distilled(store) -> tuple[float, list[str], H.Gateway]:
    """One more row makes the page due; with the small bound in force the
    night distils the oldest span and then writes the card."""
    at, keys = many_rows(store)
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-new")
    gateway = H.Gateway(digest_reply, card())
    out = H.night(store, at, gateway)
    assert out["written"] == ["allison"] and out["calls"] == 2, out
    return at, keys, gateway


# ------------------------------------------------------------- the rule


def test_under_the_bound_no_digest_is_made(store) -> None:
    at, _ = many_rows(store)
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-new")

    out = H.night(store, at, H.Gateway(card()))

    assert out["calls"] == 1 and pages.load_page(store, "allison").get("digests") in ([], None)


def test_every_digest_line_cites_rows_and_an_uncited_line_is_refused(
        store, small_bound) -> None:
    _, keys, gateway = distilled(store)

    page = pages.load_page(store, "allison")
    (digest,) = page["digests"]
    (line,) = digest["lines"]
    assert line["text"] == "She likes several pastimes"
    assert line["refs"] and set(line["refs"]) <= set(keys), "its rows, by their own names"
    assert set(line["refs"]) <= set(digest["refs"]) <= H.refs(page)
    assert page["digest_run"] == {"at": page["digest_run"]["at"], "kind": "rows",
                                  "lines": 1, "refused": 1}
    assert digest["from"] and digest["from"] <= digest["to"]
    assert gateway.calls[0]["consumer"] == page_cards.DIGEST_CONSUMER
    assert gateway.calls[1]["consumer"] == page_cards.CONSUMER


def test_the_oldest_span_is_distilled_and_it_is_half_the_bound(store, small_bound) -> None:
    _, keys, _ = distilled(store)

    digest = pages.load_page(store, "allison")["digests"][0]
    assert keys[0] in digest["refs"], "oldest first"
    assert keys[-1] not in digest["refs"], "the newer rows stay raw"
    assert 0 < len(digest["refs"]) < len(keys) + 9


def test_no_row_is_dropped_and_the_ledgers_rows_are_unchanged(store, small_bound) -> None:
    """A digest is a view over rows. The members of the page, the `page.*`
    rows that say so, and every raw row are what they were; the digested
    rows are still read at `depth: rows`."""
    at, keys = many_rows(store)
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-new")
    H.run_pages(store, at)
    members = H.refs(pages.load_page(store, "allison"))
    filed = len(H.events(store, pages.EV_FILED, pages.EV_UNFILED))
    raw = H.raw_rows(store)

    H.run_cards(store, at, H.Gateway(digest_reply, card()))

    page = pages.load_page(store, "allison")
    assert page["digests"], "the arm did not distil anything"
    assert H.refs(page) == members
    assert len(H.events(store, pages.EV_FILED, pages.EV_UNFILED)) == filed
    H.unchanged(raw, H.raw_rows(store))
    rows = H.call(store, "recall_memory", {"about": "Allison", "depth": "rows"})
    assert any(f"Allison likes {THINGS[0]}" in line for line in rows["memories"])


def test_the_writer_is_shown_the_digest_and_not_the_rows_under_it(store, small_bound) -> None:
    _, keys, gateway = distilled(store)

    shown = gateway.calls[1]["messages"][-1]["content"]

    digest = pages.load_page(store, "allison")["digests"][0]
    assert "[d1.1] (digest, " in shown and "She likes several pastimes" in shown
    under = [THINGS[keys.index(k)] for k in digest["refs"] if k in keys]
    assert under and not any(f"Allison likes {thing}" in shown for thing in under)
    assert PARTNER in shown, "a row a known line cites is still shown"


def test_a_card_line_may_rest_on_a_digest_line_and_is_stamped_from_its_rows(
        store, small_bound) -> None:
    at, keys, _ = distilled(store)
    H.told_fact(store, "Allison", "Allison likes kayaking", kind="pref", run_id="run-k")

    #: Still over the bound, so the night distils the next span first.
    H.night(store, at, H.Gateway(digest_reply,
                                 card(known=[("She is his partner", [PARTNER]),
                                             ("She has many pastimes", ["!d1.1"])])))

    page = pages.load_page(store, "allison")
    line = next(k for k in page["known"] if k["text"] == "She has many pastimes")
    assert sorted(line["refs"]) == sorted(page["digests"][0]["lines"][0]["refs"])
    assert line["standing"] == pages.TOLD
    assert page["run"]["lines_uncited"] == 0


def test_a_withdrawn_row_marks_its_digest_stale_and_it_is_distilled_again(
        store, small_bound) -> None:
    at, keys, _ = distilled(store)
    digest = pages.load_page(store, "allison")["digests"][0]
    gone = digest["lines"][0]["refs"][0]

    assert H.call(store, "forget_fact", {"key": gone})["ok"]

    page = pages.load_page(store, "allison")
    stale = page["digests"][0]
    assert stale["stale"] is True
    assert gone not in stale["refs"] and gone not in stale["lines"][0]["refs"]

    H.told_fact(store, "Allison", "Allison likes kayaking", kind="pref", run_id="run-k")
    gateway = H.Gateway(digest_reply, card())
    H.night(store, at, gateway)

    page = pages.load_page(store, "allison")
    old, new = page["digests"][0], page_cards.live_digests(page)[0]
    assert old["merged_into"] == new["id"] and new["stale"] is False
    assert gone not in new["refs"]
    assert page["digest_run"]["kind"] == "again"
    assert f"Allison likes {THINGS[keys.index(gone)]}" not in \
        gateway.calls[0]["messages"][-1]["content"], "the withdrawn row is not shown"


def test_history_reads_the_digests_back(store, small_bound) -> None:
    distilled(store)

    got = H.call(store, "recall_memory", {"about": "Allison", "depth": "history"})

    assert any(line.startswith("From ") and "She likes several pastimes" in line
               for line in got["memories"]), got["memories"]


# ------------------------------------------------ the longer span (pure)


def test_when_the_digests_pass_the_bound_the_oldest_two_become_one(small_bound) -> None:
    """The same rule one layer up: the new digest's lines cite the old
    digests' lines, which stand for their rows, so the rows are still named."""
    page = pages.empty_page("allison", name="Allison")
    page["card_at"] = "set"
    long = "a line that says a good deal about what was going on " * 6
    page["digests"] = [
        {"id": f"g{n}", "from": f"2026-0{n}-01", "to": f"2026-0{n}-28", "stale": False,
         "refs": [f"t{n}1", f"t{n}2"],
         "lines": [{"text": long, "refs": [f"t{n}1"]}, {"text": long, "refs": [f"t{n}2"]}]}
        for n in (1, 2, 3)]
    page["digest_seq"] = 3

    plan = page_cards.digest_span(page, [])

    assert plan["kind"] == "digests" and plan["replaces"] == ["g1", "g2"]
    assert len(plan["rows"]) == 4
    got = page_cards.apply_digest(page, {"lines": [
        {"text": "The first two months", "refs": ["r1", "r4"]},
        {"text": "Nothing under this", "refs": ["r9"]}]}, plan, now=0.0)

    assert got == {"lines": 1, "refused": 1}
    live = page_cards.live_digests(page)
    assert [d["id"] for d in live] == ["g3", "g4"] or [d["id"] for d in live] == ["g4", "g3"]
    merged = next(d for d in live if d["id"] == "g4")
    assert merged["from"] == "2026-01-01" and merged["to"] == "2026-02-28"
    assert merged["lines"][0]["refs"] == ["t11", "t22"]
    assert merged["refs"] == ["t11", "t12", "t21", "t22"], "every row of both spans"
    assert [d["merged_into"] for d in page["digests"][:2]] == ["g4", "g4"]
    assert len(page["digests"]) == 4, "the old digests are kept"
