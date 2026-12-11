"""Topic pages, landing 7: digests in layers.

`docs/architecture/topics-design-draft.md` 3.9 (a) and section 5 landing 7:
more rows than one call can hold are distilled, oldest span first, into a
dated digest whose every line cites its rows. No row is dropped at any layer.

The bound is made small for the test (`INPUT_TOKENS`), so nine short facts
are "more than one call can hold"; the rule under test is the same.

BRIEF 547: the draft's arms run here, each seen to fail with the digest
removed; the arms marked BRIEF 547 each failed on the draft as it landed.
The draft's own setup distilled under the small bound on the setup night
(its card reply was handed to the digest call), so the bound is shrunk
AFTER the setup (`shrink`).
"""

from __future__ import annotations

from typing import Any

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
    """Shrinks the bound when called: after the setup night, so the setup's
    card is written as it would be under the real bound."""
    def shrink() -> None:
        monkeypatch.setattr(page_cards, "INPUT_TOKENS", 120)
        monkeypatch.setattr(page_cards, "SPAN_TOKENS", 60)
    return shrink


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


def distilled(store, shrink) -> tuple[float, list[str], H.Gateway]:
    """One more row makes the page due; with the small bound in force the
    night distils the oldest span and then writes the card."""
    at, keys = many_rows(store)
    shrink()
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
    _, keys, gateway = distilled(store, small_bound)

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
    _, keys, _ = distilled(store, small_bound)

    digest = pages.load_page(store, "allison")["digests"][0]
    assert keys[0] in digest["refs"], "oldest first"
    assert keys[-1] not in digest["refs"], "the newer rows stay raw"
    assert 0 < len(digest["refs"]) < len(keys) + 9


def test_no_row_is_dropped_and_the_ledgers_rows_are_unchanged(store, small_bound) -> None:
    """A digest is a view over rows. The members of the page, the `page.*`
    rows that say so, and every raw row are what they were; the digested
    rows are still read at `depth: rows`."""
    at, keys = many_rows(store)
    small_bound()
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
    at, keys, gateway = distilled(store, small_bound)

    shown = gateway.calls[1]["messages"][-1]["content"]

    digest = pages.load_page(store, "allison")["digests"][0]
    assert "[d1.1] (digest, " in shown and "She likes several pastimes" in shown
    under = [THINGS[keys.index(k)] for k in digest["refs"] if k in keys]
    assert under and not any(f"Allison likes {thing}" in shown for thing in under)
    assert PARTNER in shown, "a row a known line cites is still shown"
    #: BRIEF 547: with the bound back where no budget cuts a row, the rows a
    #: digest holds are still not shown raw (the draft's arm above passed
    #: with the exclusion removed: the small budget cut the old rows anyway).
    page_cards.INPUT_TOKENS = 100_000
    page = pages.load_page(store, "allison")
    raw = {r["ref"] for r in page_cards.rows_shown(store, page, day=H.day_of(at).isoformat())}
    assert raw and not (raw & (set(digest["refs"]) - {k for line in page["known"]
                                                       for k in line["refs"]}))


def test_a_card_line_may_rest_on_a_digest_line_and_is_stamped_from_its_rows(
        store, small_bound) -> None:
    at, keys, _ = distilled(store, small_bound)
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
    at, keys, _ = distilled(store, small_bound)
    digest = pages.load_page(store, "allison")["digests"][0]
    gone = digest["lines"][0]["refs"][0]

    assert H.forget(store, {"key": gone})["ok"]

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
    distilled(store, small_bound)

    got = H.call(store, "recall_memory", {"about": "Allison", "depth": "history"})

    assert any(line.startswith("From ") and "She likes several pastimes" in line
               for line in got["memories"]), got["memories"]


# ------------------------------------------------ the longer span (pure)


def test_when_the_digests_pass_the_bound_the_oldest_two_become_one(small_bound) -> None:
    """The same rule one layer up: the new digest's lines cite the old
    digests' lines, which stand for their rows, so the rows are still named."""
    small_bound()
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


# ----------------------------------- BRIEF 547: the draft's faults, each


def test_a_row_filed_while_the_digest_call_runs_is_kept(store, small_bound) -> None:
    """BRIEF 547: the draft applied the digest to the page it read BEFORE
    the call and saved it outside any guarded writer, so a fact the memory
    tool filed while the model answered was written over (543's rule: no
    write rests on a read made before a call)."""
    at, _ = many_rows(store)
    small_bound()
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-new")
    filed: list[str] = []

    def digest_while_he_talks(messages):
        filed.append(H.told_fact(store, "Allison", "Allison likes rowing", kind="pref",
                                 run_id="run-mid"))
        return digest_reply(messages)

    H.night(store, at, H.Gateway(digest_while_he_talks, card()))

    page = pages.load_page(store, "allison")
    assert page["digests"], "the arm did not distil anything"
    assert filed and filed[0] in H.refs(page), "the row filed during the call was lost"


def test_a_row_withdrawn_while_the_digest_call_runs_leaves_the_digest_stale(
        store, small_bound) -> None:
    """BRIEF 547: a row forgotten while the digest call ran is not held by a
    digest that reads as current: the digest is stale, and the row is not
    among its rows."""
    at, keys = many_rows(store)
    small_bound()
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-new")
    gone: list[str] = []

    def forgotten_meanwhile(messages):
        reply = digest_reply(messages)
        shown = H.shown_rows(messages)
        key = next(k for k, thing in zip(keys, THINGS, strict=True)
                   if any(f"likes {thing}" in line for line in shown.values()))
        assert H.forget(store, {"key": key})["ok"]
        gone.append(key)
        return reply

    H.night(store, at, H.Gateway(forgotten_meanwhile, card()))

    page = pages.load_page(store, "allison")
    (digest,) = page["digests"]
    assert gone[0] not in digest["refs"]
    assert all(gone[0] not in line["refs"] for line in digest["lines"])
    assert digest["stale"] is True, "a digest over a withdrawn row reads as current"


def test_a_digest_on_a_page_with_no_card_is_marked_stale_too(store, small_bound) -> None:
    """BRIEF 547: the draft marked a digest stale only inside `strike`, which
    `pages.unfile` calls only for a CARDED page; a digest made on a night
    whose card call then failed stayed current over a withdrawn row."""
    at = H.wall(store)
    H.told_fact(store, "Allison", PARTNER, run_id="run-p")
    keys = [H.told_fact(store, "Allison", f"Allison likes {thing}", kind="pref",
                        run_id=f"run-{n}") for n, thing in enumerate(THINGS)]
    small_bound()
    H.night(store, at, H.Gateway(digest_reply, RuntimeError("the card call broke")))
    page = pages.load_page(store, "allison")
    assert page["digests"] and not page_cards.has_card(page)
    gone = next(k for k in keys if k in page["digests"][0]["refs"])

    assert H.forget(store, {"key": gone})["ok"]

    (digest,) = pages.load_page(store, "allison")["digests"]
    assert digest["stale"] is True and gone not in digest["refs"]


def test_a_digest_whose_rows_are_all_withdrawn_is_retired_and_saved(
        store, small_bound) -> None:
    """BRIEF 547: the draft retired an emptied stale digest by changing the
    page dict in the night's loop and never saving it, so it stayed live
    (and stale) for ever. It is retired in code where the row leaves."""
    at, _, _ = distilled(store, small_bound)
    digest = pages.load_page(store, "allison")["digests"][0]

    for key in list(digest["refs"]):
        if key.startswith("fact."):
            assert H.forget(store, {"key": key})["ok"]
        else:
            #: A turn under it: the withdrawal's own path (`pages.withdraw`).
            pages.withdraw(store, key, now=H.night_now(at))

    page = pages.load_page(store, "allison")
    assert page_cards.live_digests(page) == []
    assert page["digests"][0]["retired_at"] and page["digests"][0]["stale"] is False
    shown = page_cards.extra_lines(store, page)
    assert shown == [], "a retired digest is not shown to the writer"


def test_an_oversized_page_stays_due_until_it_is_under_the_bound(store, small_bound) -> None:
    """BRIEF 547, PRESSURE THAT NEVER FIRED: one span is distilled a night,
    and the card then cleared `dirty`, so a page still over the bound was
    not due again until its want cleared its bar (weeks) while the writer
    was shown a cut of its rows. It stays due (`digest_due`) until the rows
    no digest holds fit one call.

    BRIEF 955: its digests go on a span a night, but its CARD is not cut
    again from the same members (the live nights cut it after every digest)."""
    at, keys = many_rows(store)
    small_bound()
    for n in range(4):
        H.told_fact(store, "Allison", f"Allison likes knitting pattern {n}", kind="pref",
                    run_id=f"run-k{n}")
    H.night(store, at, H.Gateway(digest_reply, card()))
    page = pages.load_page(store, "allison")
    assert len(page_cards.live_digests(page)) == 1 and page.get("digest_due") is True
    assert not page_cards.wants_card(page, H.night_now(at))
    assert page_cards.digest_owed(page)

    gateway = H.Gateway(digest_reply)
    out = H.run_cards(store, at + H.DAY, gateway)

    assert [c["consumer"] for c in gateway.calls] == [page_cards.DIGEST_CONSUMER], out
    assert out["written"] == [] and out["digested"] == ["allison"], out
    assert len(page_cards.live_digests(pages.load_page(store, "allison"))) == 2


def test_the_digest_call_is_capped_inside_the_legs_wall(store, small_bound,
                                                         monkeypatch) -> None:
    """BRIEF 547: the card call's give-up is capped inside the leg's wall
    (543); the draft's digest call was not, so a digest started late could
    turn the night's record into a kill."""
    at, _ = many_rows(store)
    small_bound()
    H.told_fact(store, "Allison", "Allison likes hiking", kind="pref", run_id="run-new")
    monkeypatch.setattr(page_cards, "FACULTY_TIMEOUT_S", page_cards.LEG_MARGIN_S + 30.0)
    seen: list[float] = []

    class Timed(H.Gateway):
        def complete_json(self, messages, schema, **kw):
            seen.append(float(kw.get("deadline_s") or 0.0))
            return super().complete_json(messages, schema, **kw)

    H.night(store, at, Timed(digest_reply, card()))

    wall = page_cards.FACULTY_TIMEOUT_S - page_cards.LEG_MARGIN_S / 2
    assert seen and all(0.0 < d <= wall for d in seen), seen


def test_a_digest_token_names_the_digest_and_not_its_place(small_bound) -> None:
    """BRIEF 547: a card line cites a digest line by a token read back on
    the page as it is AFTER the call (`write_card` re-reads it). The draft's
    token was the digest's place among the live ones, so a digest retired or
    re-distilled meanwhile moved every later token onto another digest's
    rows. The token is the digest's own number (`g7` -> `d7.<line>`)."""
    small_bound()
    page = pages.empty_page("allison", name="Allison")
    page["digests"] = [
        {"id": "g1", "from": "a", "to": "b", "merged_into": "g3", "refs": ["t1"],
         "lines": [{"text": "one", "refs": ["t1"]}]},
        {"id": "g3", "from": "a", "to": "c", "refs": ["t1", "t2"],
         "lines": [{"text": "three", "refs": ["t1", "t2"]}]}]

    assert page_cards.digest_tokens(page) == {"d3.1": ["t1", "t2"]}
    assert page_cards.digest_lines_shown(page)[0].startswith("[d3.1] (digest, ")


def _layered(rows_withdrawn: set[str]) -> tuple[dict, list[dict]]:
    """A page whose g1 and g2 were distilled into g3, with members for every
    row but the withdrawn ones; `rows` as `all_rows` gives them."""
    page = pages.empty_page("allison", name="Allison")
    refs = {"g1": ["t11", "t12"], "g2": ["t21", "t22"]}
    page["digests"] = [
        {"id": g, "from": f"day{n}a", "to": f"day{n}b", "stale": False, "merged_into": "g3",
         "refs": list(r), "lines": [{"text": f"{g} line {i}", "refs": [x]}
                                    for i, x in enumerate(r, 1)]}
        for n, (g, r) in enumerate(refs.items(), 1)]
    page["digests"].append({"id": "g3", "from": "day1a", "to": "day2b", "stale": False,
                            "refs": ["t11", "t12", "t21", "t22"],
                            "lines": [{"text": "both", "refs": ["t11", "t12", "t21", "t22"]}]})
    page["digest_seq"] = 3
    every = [x for r in refs.values() for x in r]
    page["members"] = [{"ref": x, "kind": "turn", "standing": pages.TOLD, "at": f"day-{x}"}
                       for x in every if x not in rows_withdrawn]
    rows = [{"ref": x, "kind": "turn", "when": f"day-{x}", "standing": pages.TOLD,
             "held": pages.HELD_KEPT, "text": f"row {x}"}
            for x in every if x not in rows_withdrawn]
    return page, rows


def test_a_stale_layered_digest_is_distilled_again_from_its_own_layer(small_bound) -> None:
    """BRIEF 547: the draft re-distilled a stale digest from EVERY raw row
    under it, so a stale digest of digests put rows past the bound into one
    call. It is redone a layer at a time: first the stale digest of rows
    (its rows), which takes its place under the longer one; then the longer
    one from its digests' lines."""
    small_bound()
    page, rows = _layered({"t12"})
    assert page_cards.restale(page, now=0.0)
    assert [d["stale"] for d in page["digests"]] == [True, False, True]

    plan = page_cards.digest_span(page, rows)

    assert plan["kind"] == "again" and plan["replaces"] == ["g1"] and plan["into"] == "g3"
    assert [r["ref"] for r in plan["rows"]] == ["t11"]
    page_cards.apply_digest(page, {"lines": [{"text": "g1 again", "refs": ["r1"]}]}, plan,
                            now=0.0)
    redone = page["digests"][-1]
    assert redone["merged_into"] == "g3" and page["digests"][0]["merged_into"] == redone["id"]
    assert [d["id"] for d in page_cards.live_digests(page)] == ["g3"]

    plan = page_cards.digest_span(page, rows)

    assert plan["kind"] == "again" and plan["replaces"] == ["g3"] and not plan.get("into")
    assert sorted(r["text"] for r in plan["rows"]) == ["g1 again", "g2 line 1", "g2 line 2"]
    page_cards.apply_digest(page, {"lines": [{"text": "all of it", "refs": ["r1", "r2"]}]},
                            plan, now=0.0)
    (live,) = page_cards.live_digests(page)
    assert live["stale"] is False and "t12" not in live["refs"]
    assert set(live["refs"]) == {"t11", "t21", "t22"}, "every row still held, none dropped"


def test_a_save_that_merged_over_a_withdrawal_still_marks_the_digest(small_bound) -> None:
    """BRIEF 547: a digest's rows are a subset of the page's members AT EVERY
    SAVE (`pages.save_page` runs `restale`), so a night's digest written over
    a withdrawal the brain made meanwhile (`merge_page` keeps the night's
    digests whole) cannot hold the withdrawn row as current."""
    small_bound()
    page, _ = _layered(set())
    page["members"] = [m for m in page["members"] if m["ref"] != "t21"]

    class Rows:
        """One process's rows: `write_state`'s `set`, nothing to compare."""

        def __init__(self) -> None:
            self.rows: dict[str, Any] = {}

        def set(self, table: str, key: str, value: Any, *, writer: str) -> None:
            self.rows[key] = value

    rows = Rows()
    assert pages.save_page(rows, page, now=1.0)

    #: BRIEF 941: the index row is written beside the page row.
    saved = rows.rows[pages.page_key(str(page["id"]))]["json"]
    g2, g3 = saved["digests"][1], saved["digests"][2]
    assert g2["stale"] is True and g3["stale"] is True
    assert "t21" not in g2["refs"] and "t21" not in g3["refs"]


def test_a_stale_child_with_no_row_left_to_show_is_retired_and_its_parent_redone(
        store, small_bound) -> None:
    """BRIEF 548 (planning's rider on 547's edge): a stale digest is redone a
    layer at a time, lowest first, and a parent waits while a child is
    stale. A stale child whose rows are still members but none of which
    renders any more (a gone turn, a fact out of force) had nothing to be
    distilled from: the draft skipped it and left it stale, so its parent
    waited for ever. It is retired, with no model call, and the parent is
    then distilled again from its own layer the same night."""
    small_bound()
    page, _ = _layered({"t12"})
    assert page_cards.restale(page, now=0.0)
    #: None of these turn refs is a row in this store, so none renders: g1's
    #: one row left (t11) cannot be shown to a call.
    assert pages.save_page(store, page, now=1.0)
    at = H.wall(store)
    gateway = H.Gateway(digest_reply, card(known=[]))

    H.run_cards(store, at, gateway)

    assert [c["consumer"] for c in gateway.calls] == [page_cards.DIGEST_CONSUMER,
                                                       page_cards.CONSUMER]
    asked = H.shown_rows(gateway.calls[0]["messages"])
    assert sorted(v.rsplit(") ", 1)[-1] for v in asked.values()) == ["g2 line 1", "g2 line 2"], \
        "g3 redone from its own layer"
    after = {d["id"]: d for d in pages.load_page(store, "allison")["digests"]}
    assert after["g1"]["retired_at"] and after["g1"]["stale"] is False
    assert after["g3"]["merged_into"] and after["g3"]["stale"] is False
    (live,) = page_cards.live_digests(pages.load_page(store, "allison"))
    assert live["stale"] is False and set(live["refs"]) == {"t21", "t22"}


def test_a_stale_digest_with_nothing_to_show_is_planned_as_a_retirement(small_bound) -> None:
    """The plan for it is a retirement (no rows, no call), and a plan the
    page no longer holds is not applied."""
    small_bound()
    page, rows = _layered({"t12"})
    page_cards.restale(page, now=0.0)
    rows = [r for r in rows if r["ref"] != "t11"]

    plan = page_cards.digest_span(page, rows)

    assert plan == {"kind": "retire", "rows": [], "replaces": ["g1"], "into": "g3"}
    assert page_cards.retire_planned(page, plan, now=5.0)
    assert page["digests"][0]["retired_at"] and page["digests"][0]["stale"] is False
    assert not page_cards.retire_planned(page, plan, now=6.0), "applied once"
    plan = page_cards.digest_span(page, rows)
    assert plan["kind"] == "again" and plan["replaces"] == ["g3"]
