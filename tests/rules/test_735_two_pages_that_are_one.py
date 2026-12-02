"""BRIEF 735: two pages that are one person are made one, on evidence.

personality.md 7.2. Ryan, 12-02: "There is a "John" page - which is the same
person. Hopefully this process or another nightly process will also end up
merging these in the future" and "it shouldn't be on my word though, I want
the system to do this automatically based on evidence".

The store's shape (read 12-02): a person page "John" (his friend who built a
boat-and-islands game) and, from 734's repair, `person:Jon Funk`; the
question "Who is the Jon/John Funk Ryan asked if I remembered ..." names
both. Every pair here is found by the `pages` leg and judged in the
`page_cards` leg, one scripted call a pair.
"""

from __future__ import annotations

import re

import pytest
from brain.store import Store

from mind import interests, page_same, pages
from tests.rules import pages_harness as H

TIE_QUESTION = "Who is the Jon/John Funk Ryan asked if I remembered, and how does he know him?"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-735.db") as handle:
        yield handle


class Judge:
    """A gateway: every card call gets a bare card; every `page_same` call
    is answered by `verdicts[(name A, name B)]`, a callable of the shown
    rows (`{token: line}`), and recorded."""

    def __init__(self, verdicts: dict[tuple[str, str], object] | None = None) -> None:
        self.verdicts = dict(verdicts or {})
        self.judged: list[tuple[str, str]] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer=""):
        if schema_name != "page_same":
            return {"gist": "A page.", "summary": "A page.", "gist_from": [],
                    "summary_from": [], "known": [], "missing": [], "unsure": [],
                    "not_about": []}
        body = "\n".join(str(m.get("content") or "") for m in messages if m["role"] == "user")
        names = tuple(re.findall(r"^Page [AB]: (.*?)(?: \(also goes by.*)?$", body, re.M))
        self.judged.append(names)
        reply = self.verdicts.get(names)
        if reply is None:
            raise AssertionError(f"an unscripted judgement: {names}")
        rows = dict(re.findall(r"^\[([abt]\d+)\] (.*)$", body, re.M))
        return reply(rows) if callable(reply) else reply


def verdict(said: str, *needles: str, side: str = ""):
    """A scripted verdict citing the shown rows whose line holds each needle
    (optionally only on one side: "a", "b" or "t")."""
    def build(rows: dict[str, str]) -> dict:
        cites = []
        for needle in needles:
            hits = [t for t, line in rows.items() if needle in line and t.startswith(side)]
            assert hits, (needle, rows)
            cites.append(hits[0])
        return {"verdict": said, "reason": "as the rows say", "cites": cites}
    return build


def night(store, gateway) -> dict:
    at = H.wall(store)
    H.run_pages(store, at)
    return H.run_cards(store, at, gateway)


def entry_of(store, *, pid: str = "", name: str = "") -> dict | None:
    return pages.resolve_entry(interests.load(store), pid=pid, subject=name)


def ident(entry: dict | None) -> str:
    return str((entry or {}).get(interests.ID_FIELD) or "")


def john_and_jon(store, *, tie: bool) -> None:
    """The live shape: John, his friend the game maker; Jon Funk, a name he
    asked about; with `tie`, the question naming both."""
    H.told_fact(store, "John", "built a boat-and-islands game that is not yet published",
                run_id="run-john")
    H.told_fact(store, "Jon Funk", "is someone Ryan asked whether I remembered",
                run_id="run-jon")
    if tie:
        H.question(store, TIE_QUESTION, about="Jon Funk", at=H.wall(store))


def questions(store) -> int:
    return len(store.query("state", where={"key": {"like": "curiosity.%"}}))


def judged_rows(store) -> list[dict]:
    return H.events(store, page_same.EV_JUDGED)


# --------------------------------------------------------------------- tests


def test_john_and_jon_funk_merge_on_the_row_that_ties_them(store) -> None:
    """The question naming both is shown as a tie and cited; the two become
    one page; each name and each id resolves to it; nothing is deleted."""
    john_and_jon(store, tie=True)
    judge = Judge({("John", "Jon Funk"): verdict("same", "Jon/John Funk", side="t")})
    out = night(store, judge)
    assert judge.judged == [("John", "Jon Funk")]
    assert len(out["same"]["merged"]) == 1, out["same"]
    rows = judged_rows(store)
    assert rows[-1]["verdict"] == page_same.SAME and not rows[-1]["refused"]
    assert any(str(r).startswith("curiosity.") for r in rows[-1]["ties"]), rows[-1]
    one = {ident(entry_of(store, pid="john")), ident(entry_of(store, pid="jon-funk")),
           ident(entry_of(store, name="John")), ident(entry_of(store, name="Jon Funk"))}
    assert len(one) == 1, one
    merged = H.events(store, page_same.EV_MERGED)[-1]
    keep = pages.load_page(store, merged["keep"])
    gone = pages.load_page(store, merged["gone"])
    assert merged["refs"] and set(merged["refs"]) <= H.refs(keep)
    #: The page that went keeps every row it had: nothing deleted.
    assert set(merged["refs"]) <= H.refs(gone)
    assert gone["merged_into"] == merged["keep"]
    #: Both facts are on the one page now.
    assert {pages.fact_who(r) for r in H.refs(keep) if r.startswith("fact.")} >= \
        {"john", "jon-funk"}


def test_the_same_two_with_only_names_alike_stay_two(store) -> None:
    """No row ties them: a same citing each page's own row rests on nothing
    beyond the names, is refused in code, kept as cannot tell, no merge."""
    john_and_jon(store, tie=False)
    judge = Judge({("John", "Jon Funk"): verdict("same", "boat-and-islands", "remembered")})
    before = questions(store)
    out = night(store, judge)
    assert judge.judged == [("John", "Jon Funk")]
    assert out["same"]["merged"] == []
    row = judged_rows(store)[-1]
    assert row["said"] == page_same.SAME and row["verdict"] == page_same.CANNOT_TELL
    assert row["refused"] == page_same.REFUSED_NAMES_ONLY
    assert ident(entry_of(store, pid="john")) == "john"
    assert ident(entry_of(store, pid="jon-funk")) == "jon-funk"
    assert questions(store) == before


def test_two_different_johns_stay_two_and_are_held_apart(store) -> None:
    """John the game maker and John Smith the dentist: judged different on
    their contradicting rows, held apart, and not asked again until either
    page gains a told or found row."""
    H.told_fact(store, "John", "built a boat-and-islands game", run_id="run-john")
    H.told_fact(store, "John Smith", "is Ryan's dentist and has never made a game",
                run_id="run-smith")
    judge = Judge({("John", "John Smith"): verdict("different", "boat-and-islands",
                                                   "dentist")})
    out = night(store, judge)
    assert out["same"]["judged"] == {"john|john-smith": page_same.DIFFERENT}
    state = interests.load(store)
    assert interests.held_apart(state, interests.by_id(state, "john"),
                                interests.by_id(state, "john-smith"))
    assert ident(entry_of(store, pid="john-smith")) == "john-smith"
    #: Nothing new: not judged again.
    again = Judge()
    night(store, again)
    assert again.judged == []
    #: A told row on either page: judged again.
    H.told_fact(store, "John Smith", "works on Fort Street", run_id="run-smith-2")
    third = Judge({("John", "John Smith"): verdict("different", "dentist")})
    night(store, third)
    assert third.judged == [("John", "John Smith")]


def test_a_chain_is_never_made(store) -> None:
    """John and John Funk judged two; John and Jon Funk judged one (merged,
    Jon Funk keeps its key); John Funk and Jon Funk judged one. John Funk is
    not merged: the same night because Jon Funk merged tonight, the next
    because John, merged into Jon Funk, was judged two with it."""
    H.told_fact(store, "John", "built a boat-and-islands game", run_id="run-john")
    H.told_fact(store, "Jon Funk", "is someone Ryan asked whether I remembered",
                run_id="run-jon")
    H.told_fact(store, "Jon Funk", "may be a kung fu teacher in Victoria", run_id="run-jon2")
    H.told_fact(store, "John Funk", "is a name on a Wushu BC banquet photo",
                run_id="run-johnf")
    H.question(store, TIE_QUESTION, about="Jon Funk", at=H.wall(store))
    H.question(store, "Is Jon Funk the John Funk from the Wushu BC banquet photo?",
               about="John Funk", at=H.wall(store))
    scripted = {("John", "John Funk"): verdict("different", "boat-and-islands", "Wushu"),
                ("John", "Jon Funk"): verdict("same", "Jon/John Funk", side="t"),
                ("John Funk", "Jon Funk"): verdict("same", "banquet photo?", side="t")}
    first = Judge(scripted)
    out = night(store, first)
    assert [(m["keep"], m["gone"]) for m in out["same"]["merged"]] == [("jon-funk", "john")]
    assert ("John Funk", "Jon Funk") not in first.judged
    second = Judge(scripted)
    out2 = night(store, second)
    assert second.judged == [("John Funk", "Jon Funk")]
    assert out2["same"]["merged"] == []
    assert "judged two" in str(out2["same"]["refused"].get("john-funk|jon-funk"))
    state = interests.load(store)
    funk = interests.by_id(state, "john-funk")
    assert not funk.get(interests.MERGED_INTO_FIELD)
    assert ident(entry_of(store, pid="john-funk")) == "john-funk"


def test_cannot_tell_asks_him_nothing_and_is_judged_again_on_a_found_row(store) -> None:
    john_and_jon(store, tie=True)
    before = questions(store)
    first = Judge({("John", "Jon Funk"): verdict("cannot_tell")})
    night(store, first)
    assert judged_rows(store)[-1]["verdict"] == page_same.CANNOT_TELL
    assert questions(store) == before, "a cannot-tell put a question"
    quiet = Judge()
    night(store, quiet)
    assert quiet.judged == []
    #: A finding from a source, filed on Jon Funk's page: found.
    goal = H.goal(store, "identify Jon Funk", subject="Jon Funk", at=H.wall(store))
    H.finding(store, goal["id"], "Jon Funk teaches Northern Praying Mantis in Victoria.",
              at=H.wall(store))
    again = Judge({("John", "Jon Funk"): verdict("cannot_tell")})
    night(store, again)
    assert again.judged == [("John", "Jon Funk")]
    assert questions(store) == before


def test_undo_from_the_ledger_row_restores_both_pages(store) -> None:
    john_and_jon(store, tie=True)
    H.run_pages(store, H.wall(store))
    was = {pid: H.refs(pages.load_page(store, pid)) for pid in ("john", "jon-funk")}
    state = interests.load(store)
    status = {pid: interests.by_id(state, pid).get("status") for pid in was}
    night(store, Judge({("John", "Jon Funk"): verdict("same", "Jon/John Funk", side="t")}))
    row_id = store.query("ledger", where={"source": pages.LEDGER_SOURCE,
                                          "event": [page_same.EV_MERGED]})[-1]["id"]
    done = page_same.unmerge(store, row_id, now=H.night_now(H.wall(store)))
    assert done.get("unmerged") is not None, done
    for pid in was:
        page = pages.load_page(store, pid)
        assert H.refs(page) == was[pid], pid
        assert not page["merged_into"]
        assert ident(entry_of(store, pid=pid)) == pid
    state = interests.load(store)
    assert {pid: interests.by_id(state, pid).get("status") for pid in was} == status
    #: The nightly rebuild agrees with the undo (the series is the truth).
    H.run_pages(store, H.wall(store))
    for pid in was:
        assert H.refs(pages.load_page(store, pid)) == was[pid], pid
    assert page_same.unmerge(store, row_id, now=H.night_now(H.wall(store))) == \
        {"refused": "already undone"}


class Unreachable(Judge):
    """The engine is not there for a judgement (cards still answer)."""

    def complete_json(self, messages, schema, *, schema_name="response", **kw):
        if schema_name == "page_same":
            self.judged.append(("unreachable",))
            raise ConnectionRefusedError("the engine is down")
        return super().complete_json(messages, schema, schema_name=schema_name, **kw)


def test_a_judgement_no_model_answered_is_skipped_and_asked_again(store) -> None:
    """Deferrable, as the card writer's calls are: the pair is left due with
    no verdict row, the leg says why, and the next night judges it."""
    john_and_jon(store, tie=True)
    down = Unreachable()
    out = night(store, down)
    assert down.judged == [("unreachable",)]
    assert judged_rows(store) == []
    assert out["same"]["unreached"] == ["john|jon-funk"]
    assert out["same"]["deferred"] and out["gap"].startswith("engine unreachable")
    up = Judge({("John", "Jon Funk"): verdict("same", "Jon/John Funk", side="t")})
    out2 = night(store, up)
    assert up.judged == [("John", "Jon Funk")]
    assert len(out2["same"]["merged"]) == 1
