"""BRIEF 972: a card's gist, summary and lines are kept whole to a guard.

personality.md 7.2. Ryan's report from the Runa page on the console: the gist
read "Runa is a name candidate I proposed, which Ryan is warming up to but
has" (exactly `GIST_WORDS` words) and a known line ended "...Old Norse for
'secret lore' and Japanese for" (at `LINE_CHARS`): code hard-cut the writer's
reply mid-sentence. The sizes stay what the writer is ASKED for; code keeps
the text whole up to twice that (the guard), and past the guard cuts at the
last sentence end (else the last whole word, marked), counted on the pass
row. The reply ceiling is measured on the guard, so 553's cut replies do not
return. The stored cards the old cut left are counted by
`tools/catch_up_972_cut_cards.py`, whose apply makes them due.

Every guard below is written as `2 *` the asked size, so each test fails on
its own assertion against the pre-972 code.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import pytest
from brain.store import Store

from mind import page_cards, pages
from tests.rules import pages_harness as H

ROOT = pathlib.Path(__file__).resolve().parents[2]
FACT = "Runa is a name candidate for me"
RUNA_GIST = ("Runa is a name candidate I proposed, which Ryan is warming up to but has "
             "not settled on yet.")
RUNA_LINE = ("Runa is a name I proposed for myself; Ryan said he likes how it sounds and "
             "that it carries a meaning in two languages, Old Norse for 'secret lore' and "
             "Japanese for 'friend', which fits what I would like to be for him.")
RUNA_SUMMARY = ("Runa is a name I proposed for myself. Ryan likes the sound of it and the "
                "two meanings it carries, Old Norse for secret lore and Japanese for "
                "friend, and he is warming up to it, but he has not chosen it yet and "
                "has said he wants to live with it for a while first.")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "972.db") as handle:
        yield handle


def _night(store, **reply):
    at = H.wall(store)
    H.told_fact(store, "Runa", FACT, run_id="run-runa")
    out = H.night(store, at, H.Gateway(H.card_reply(**reply)))
    assert out["written"] == ["runa"], out
    return out, pages.load_page(store, "runa")


def test_the_runa_gist_line_and_summary_are_kept_whole(store) -> None:
    """The two strings of Ryan's report, as the writer wrote them, are stored
    whole: past the asked size, inside the guard. MUTATION: put the hard cut
    back (`truncate(..., LINE_CHARS)`, the gist's 15 words) and they end
    mid-sentence."""
    assert len(RUNA_GIST.split()) > page_cards.GIST_WORDS
    assert page_cards.LINE_CHARS < len(RUNA_LINE) <= 2 * page_cards.LINE_CHARS
    assert len(RUNA_SUMMARY.split()) > page_cards.SUMMARY_WORDS

    out, page = _night(store, known=[(RUNA_LINE, [FACT])], gist=RUNA_GIST,
                       summary=RUNA_SUMMARY)

    assert page["gist"] == RUNA_GIST, page["gist"]
    assert [k["text"] for k in page["known"]] == [RUNA_LINE]
    assert page["summary"] == RUNA_SUMMARY, page["summary"]
    assert page_cards.gist_of(page) == RUNA_GIST
    assert (out.get("card") or {}).get("cut") == 0, out.get("card")


def test_an_over_guard_reply_is_cut_at_a_sentence_end_and_counted(store) -> None:
    """Past the guard, a line and a summary are cut at their last sentence
    end inside it, a gist with none at its last whole word with the mark; each
    cut is counted on the pass, on the `page_cards.pass` row and on the page's
    run. MUTATION: cut at the guard's character and the line ends mid-word;
    drop the count and the pass row says nothing was cut."""
    first = "Runa is a name I proposed for myself, and Ryan has heard it twice now. "
    line = first + "It means " + "a great many things in old songs " * 12
    assert len(line) > 2 * page_cards.LINE_CHARS
    told = "Runa is the name. " + " ".join(["word"] * 60) + ". " + " ".join(["more"] * 30)
    gist = "Runa " + " ".join(["named"] * 40)

    out, page = _night(store, known=[(line, [FACT])], gist=gist, summary=told)

    (kept,) = [k["text"] for k in page["known"]]
    assert kept == first.strip(), kept
    assert page["summary"] == "Runa is the name. " + " ".join(["word"] * 60) + ".", \
        page["summary"]
    words = page["gist"].split()
    assert len(words) == 2 * page_cards.GIST_WORDS and words[-1] == "named" \
        + page_cards.CUT_MARK, page["gist"]
    assert (out.get("card") or {}).get("cut") == 3, out.get("card")
    assert out["card"]["cut_ids"] == ["runa"]
    (row,) = H.events(store, page_cards.PASS_EVENT)
    assert row["card"]["cut"] == 3, row.get("card")
    assert page["run"]["cut"] == 3


def test_a_cut_is_never_mid_word() -> None:
    """With no sentence end inside the guard, a line is cut at its last whole
    word, marked, and stays inside the guard."""
    text = " ".join(["candidate"] * 100)
    got, cut = page_cards.kept_whole(text, chars=2 * page_cards.LINE_CHARS)
    assert cut and got.endswith("candidate" + page_cards.CUT_MARK), got
    assert len(got) <= 2 * page_cards.LINE_CHARS
    assert set(got.removesuffix(page_cards.CUT_MARK).split()) == {"candidate"}
    assert page_cards.kept_whole(RUNA_LINE, chars=2 * page_cards.LINE_CHARS) == \
        (RUNA_LINE, False)


def _guard_line() -> str:
    return ("word " * 2 * page_cards.LINE_CHARS)[: 2 * page_cards.LINE_CHARS]


def test_the_ceiling_holds_a_card_at_its_guard() -> None:
    """553's ceiling, re-measured on the guard: a reply with the gist, the
    summary and every line at twice the asked size (the longest code keeps
    whole), four refs a line, fits the card call's `max_tokens`, and a digest
    of lines at the guard fits the digest's. MUTATION: measure the fullest
    card at the asked sizes and a whole reply is cut by the gateway."""
    every = list(range(1, page_cards.KNOWN_MAX + 1))
    cited = {"text": _guard_line(), "refs": ["r100", "r101", "r102", "r103"]}
    reply = {"gist": " ".join(["seven"] * 2 * page_cards.GIST_WORDS), "gist_from": every,
             "summary": " ".join(["seven"] * 2 * page_cards.SUMMARY_WORDS),
             "summary_from": every, "known": [cited] * page_cards.KNOWN_MAX,
             "missing": [_guard_line()] * page_cards.MISSING_MAX,
             "unsure": [cited] * page_cards.UNSURE_MAX, "not_about": []}
    assert page_cards.reply_tokens(json.dumps(reply)) <= page_cards.card_ceiling(sent=0)
    digest = {"lines": [cited] * page_cards.DIGEST_LINES_MAX}
    assert page_cards.reply_tokens(json.dumps(digest)) <= page_cards.digest_ceiling()


# ------------------------------------------- the stored cards the old cut left


def _tool():
    path = ROOT / "tools/catch_up_972_cut_cards.py"
    spec = importlib.util.spec_from_file_location("catch_up_972_cut_cards", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed(db: pathlib.Path) -> float:
    """Two carded pages: Runa's in the old cut's shape (a 15-word gist with
    no end mark, a line at 200 characters), Allison's whole."""
    with Store.open(db) as store:
        at = H.wall(store)
        H.told_fact(store, "Runa", FACT, run_id="run-runa")
        H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
        cut_gist = " ".join(RUNA_GIST.split()[: page_cards.GIST_WORDS])
        cut_line = RUNA_LINE[: page_cards.LINE_CHARS]

        def reply(messages):
            rows = H.shown_rows(messages)
            if any(FACT in line for line in rows.values()):
                return H.card_reply(known=[(cut_line, [FACT])], gist=cut_gist,
                                    summary="My proposed name.")(messages)
            return H.card_reply(known=[("She is his partner", ["Allison is his partner"])],
                                gist="Allison is his partner.",
                                summary="His partner.")(messages)

        out = H.night(store, at, H.Gateway(reply, reply))
        assert sorted(out["written"]) == ["allison", "runa"], out
        return at


def test_the_count_finds_the_cut_cards_and_the_apply_makes_them_due(
        tmp_path, monkeypatch) -> None:
    """The dry run counts the live cards in the old cut's shape, by name,
    and writes nothing; the apply is refused while the brain is active and
    for a wrong `--expect`, and marks exactly those pages due for the
    ordinary nightly pass, without a model call."""
    db = tmp_path / "972-tool.db"
    at = _seed(db)
    tool = _tool()

    dry = tool.dry(str(db))
    assert dry["count"] == 1 and dry["blocked"] == 0, dry
    (shown,) = dry["shown"]
    assert shown["page"] == "runa" and len(shown["matched"]) == 2, shown
    with Store.open_read_only(db) as store:
        assert not page_cards.wants_card(pages.load_page(store, "runa"))

    monkeypatch.setattr(tool, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused"):
        tool.apply(str(db), expect=1, now=at)
    monkeypatch.setattr(tool, "brain_active", lambda: "inactive")
    with pytest.raises(SystemExit, match="2 pages found|1 pages found"):
        tool.apply(str(db), expect=2, now=at)

    got = tool.apply(str(db), expect=1, now=at)

    assert got == {"marked": ["runa"], "blocked": []}, got
    with Store.open_read_only(db) as store:
        assert page_cards.wants_card(pages.load_page(store, "runa"))
        assert not page_cards.wants_card(pages.load_page(store, "allison"))
        assert [p["id"] for p in page_cards.due_pages(store, now=at)] == ["runa"]
