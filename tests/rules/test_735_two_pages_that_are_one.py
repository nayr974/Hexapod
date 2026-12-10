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

from mind import interests, page_cards, page_same, pages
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
        reply = self.verdicts.get(names, self.verdicts.get(("*", "*")))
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


def any_tie(said: str):
    """A verdict citing the first row shown as tying the two."""
    def build(rows: dict[str, str]) -> dict:
        ties = sorted((t for t in rows if t.startswith("t")), key=lambda t: int(t[1:]))
        return {"verdict": said, "reason": "as the rows say", "cites": ties[:1]}
    return build


def test_a_chain_is_never_made(store) -> None:
    """John Funk and Jon Funk are judged two; John is judged one with each.
    John joins whichever comes first and keeps his key; the other is never
    joined to him: not that night (a page merged tonight is not judged
    again), nor the next (a page merged into John was judged two with it)."""
    H.told_fact(store, "John", "built a boat-and-islands game", run_id="run-john")
    #: John has the most told rows: he keeps his key when he is merged.
    H.told_fact(store, "John", "tests his game with Ryan", run_id="run-john-b")
    H.told_fact(store, "John", "lives near the harbour", run_id="run-john-c")
    H.told_fact(store, "Jon Funk", "is someone Ryan asked whether I remembered",
                run_id="run-jon")
    H.told_fact(store, "John Funk", "is a name on a Wushu BC banquet photo",
                run_id="run-johnf")
    H.question(store, TIE_QUESTION, about="Jon Funk", at=H.wall(store))
    H.question(store, "Is Jon Funk the John Funk from the Wushu BC banquet photo?",
               about="John Funk", at=H.wall(store))
    scripted = {("John Funk", "Jon Funk"): verdict("different", "banquet photo?"),
                ("Jon Funk", "John Funk"): verdict("different", "banquet photo?"),
                ("*", "*"): any_tie("same")}
    merged, refused = [], {}
    for _ in range(3):
        out = night(store, Judge(scripted))
        merged += out["same"]["merged"]
        refused.update(out["same"]["refused"])
    assert len(merged) == 1, merged
    assert ident(entry_of(store, pid="john-funk")) != ident(entry_of(store, pid="jon-funk"))
    assert any("judged two" in str(why) for why in refused.values()), refused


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


# ------------------------------------------------- round 2: no cap, 560, ids

FIRSTS = ("Abe", "Cal", "Dov", "Eli", "Fay", "Gus", "Hal", "Ike", "Jay", "Kim", "Lou",
          "Max", "Ned")


def many_pairs(store) -> None:
    """Thirteen pairs of people, each a name and that name with a surname."""
    for n, first in enumerate(FIRSTS):
        H.told_fact(store, first, "plays chess on Sundays", run_id=f"run-{n}a")
        H.told_fact(store, f"{first} Oak", "lives on the other side of town",
                    run_id=f"run-{n}b")


def test_more_than_twelve_due_pairs_are_all_judged_with_room_in_the_leg(store) -> None:
    """No count bounds the judgements: thirteen due pairs, thirteen calls."""
    many_pairs(store)
    judge = Judge({("*", "*"): verdict("cannot_tell")})
    out = night(store, judge)
    assert len(judge.judged) == out["same"]["due"] >= len(FIRSTS) > 12
    assert out["same"]["unreached"] == []
    assert {f"{f.lower()}|{f.lower()}-oak" for f in FIRSTS} <= set(out["same"]["judged"])


def test_a_leg_cut_short_leaves_the_rest_due_in_order(store, monkeypatch) -> None:
    """The leg's own turn (`page_cards.turn_s`) ends the calls: what is not
    reached stays due and is judged next, in the order it was left."""
    many_pairs(store)
    at = H.wall(store)
    H.run_pages(store, at)
    day = H.day_of(at)
    ticks = iter(range(10_000))
    monkeypatch.setattr(page_cards, "turn_clock", lambda: float(next(ticks)))
    monkeypatch.setattr(page_cards, "turn_s", lambda: 2.5)
    judge = Judge({("*", "*"): verdict("cannot_tell")})
    first = page_same.judge(store, H.ctx(day, judge), now=H.night_now(at),
                            day=day.isoformat(), started=lambda: 0.0,
                            closed=lambda: False, waited=lambda tries, key: None)
    assert len(first["judged"]) == 2 and first["turned"]
    assert first["unreached"] == first["order"][2:]
    monkeypatch.setattr(page_cards, "turn_s", lambda: 1e9)
    second = page_same.judge(store, H.ctx(day, judge), now=H.night_now(at),
                             day=day.isoformat(), started=lambda: 0.0,
                             closed=lambda: False, waited=lambda tries, key: None)
    assert list(second["judged"]) == first["unreached"]


def _hold_apart_by_560(store) -> None:
    """The card writer's ruling (560, `page_cards.refile_ruled`): a row of
    John's page is "About identifying Jon Funk." and goes there; the two
    are held apart."""
    at = H.wall(store)
    state = interests.load(store)
    john = pages.load_page(store, "john")
    row = next(m for m in pages.members(john) if m["kind"] == pages.K_TURN)
    ops: list = []
    _to, moved, _changed = page_cards.refile_ruled(
        store, state, john, row, {"reason": "About identifying Jon Funk."}, now=at,
        forgotten=set(), ops=ops)
    #: BRIEF 932: Jon Funk's page exists, so the re-file waits for the
    #: judgement by meaning (here the harness's stub, which agrees with it).
    assert moved is None
    interests.save_reapplied(store, state, ops, now=at)
    assert H.nominees_judge(store, H.day_of(at), now=at) >= 1
    assert pages.member(pages.load_page(store, "jon-funk"), row["ref"]) is not None
    state = interests.load(store)
    assert interests.held_apart(state, interests.by_id(state, "john"),
                                interests.by_id(state, "jon-funk"))


def test_a_pair_560_held_apart_is_a_verdict_and_old_evidence_never_merges_it(store) -> None:
    """Held apart by the re-file, with the tie row older than the ruling: not
    judged at all; judged again on a new told row, a same citing only the
    old tie is refused; a new told row tying them may make them one."""
    john_and_jon(store, tie=True)
    H.run_pages(store, H.wall(store))
    _hold_apart_by_560(store)
    old_same = verdict("same", "Jon/John Funk", side="t")
    quiet = Judge({("John", "Jon Funk"): old_same})
    night(store, quiet)
    assert quiet.judged == [], "a pair 560 held apart was judged on nothing new"
    assert ident(entry_of(store, pid="jon-funk")) == "jon-funk"
    H.told_fact(store, "John", "lives in Victoria near the harbour", run_id="run-john-2")
    again = Judge({("John", "Jon Funk"): old_same})
    out = night(store, again)
    assert again.judged == [("John", "Jon Funk")]
    assert out["same"]["merged"] == []
    assert judged_rows(store)[-1]["refused"] == page_same.REFUSED_OLD_EVIDENCE
    H.told_fact(store, "John", "John is the Jon Funk he asked me about", run_id="run-john-3")
    tied = Judge({("John", "Jon Funk"): verdict("same", "is the Jon Funk he asked", side="t")})
    out = night(store, tied)
    assert tied.judged == [("John", "Jon Funk")]
    assert len(out["same"]["merged"]) == 1, out["same"]


def test_mint_refuses_an_id_already_held(store) -> None:
    """A person minted under an id a subject already holds: refused, and the
    subject that holds it is not fed."""
    at = H.wall(store)
    state = interests.load(store)
    interests.touch(state, "Jo-Jo the cat", source=interests.SOURCE_FILED, ref="t1",
                    now=at, ident="jo", kind=interests.KIND_SUBJECT)
    held = dict(interests.by_id(state, "jo"))
    made = pages.mint(store, state, "Jo", kind=interests.KIND_PERSON, ref="fact.jo.x",
                      now=at, standing=pages.TOLD)
    assert made is None
    assert interests.by_id(state, "jo") == held
    assert [e[interests.ID_FIELD] for e in interests.entries(state, status=None)] == ["jo"]
