"""BRIEF 950: page_same is offered the pairs it never saw (personality.md 7.2).

Decision 330: a judgement, never nearness alone, makes two pages one. What
changes is only what is OFFERED for that judgement:

(a) a person's page and a subject page named for the same person ("Alec"
    and "Alec Alex") cross the kind gate as candidates; made one, the
    person's page keeps its key;
(b) two pages sharing MEMBERS, not only rows their cards cite, are
    candidates (an overheard row is no shared member: 961);
(c) a 560 hold (`page.apart`) is due again once either page has changed
    since it was set: a new member, or its card cut again.

The judgement, its cited tie row and its rules are unchanged. The bar tool
(`tools/replay_950_pairs.py`) is tested here on a stub gateway: it writes
nothing and joins nothing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.common import iso

from mind import interests, page_same, pages
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]
PERSON, SUBJECT = interests.KIND_PERSON, interests.KIND_SUBJECT


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-950.db") as handle:
        yield handle


def state_of(at: float, *specs: tuple[str, str, str]) -> dict[str, Any]:
    state = interests.empty_state()
    for pid, name, kind in specs:
        interests.touch(state, name, source=interests.SOURCE_FILED, ref=f"seed.{pid}",
                        now=at, ident=pid, kind=kind)
    return state


def page(pid: str, name: str, kind: str, *refs: str | tuple[str, str],
         cited: tuple[str, ...] = (), card_at: float | None = None) -> dict[str, Any]:
    out = pages.empty_page(pid, name=name, kind=kind)
    for r in refs:
        ref, standing = (r, pages.TOLD) if isinstance(r, str) else r
        out["members"].append({"ref": ref, "kind": pages.K_TURN, "via": pages.VIA_KEY,
                               "standing": standing, "held": pages.HELD_KEPT,
                               "text": f"row {ref}"})
    if cited:
        out["known"] = [{"id": "k1", "text": "a line", "refs": list(cited)}]
    if card_at is not None:
        out["card_at"] = iso(card_at)
    return out


def due(state, *held) -> list[dict[str, Any]]:
    return page_same.candidates(None, state, {p["id"]: p for p in held}, recs={})


# ---------------------------------------------------------- (a) the kind gate


def test_a_person_and_a_subject_named_for_him_are_a_candidate(store) -> None:
    at = H.wall(store)
    state = state_of(at, ("alec", "Alec", PERSON), ("alec-alex", "Alec Alex", SUBJECT))
    got = due(state, page("alec", "Alec", PERSON, "turn.1"),
              page("alec-alex", "Alec Alex", SUBJECT, "turn.2"))
    assert [(c["a"], c["b"]) for c in got] == [("alec", "alec-alex")], got
    assert got[0]["kind"] == PERSON
    assert "kind crossed" in got[0]["how"] and "names contained" in got[0]["how"]


def test_a_person_and_a_subject_not_named_for_him_stay_gated(store) -> None:
    """A shared row is no reason to cross the gate: the names must be his."""
    at = H.wall(store)
    state = state_of(at, ("alec", "Alec", PERSON), ("boat-game", "Boat game", SUBJECT))
    a = page("alec", "Alec", PERSON, "turn.1", cited=("turn.1",))
    b = page("boat-game", "Boat game", SUBJECT, "turn.1", cited=("turn.1",))
    assert due(state, a, b) == []
    got = page_same.offer(page_same.side_of(a, interests.by_id(state, "alec")),
                          page_same.side_of(b, interests.by_id(state, "boat-game")), None)
    assert got["refused"] == page_same.NOT_KIND and not got["due"]


def test_a_person_page_keeps_its_key_over_a_subject_with_more_rows(store) -> None:
    at = H.wall(store)
    state = state_of(at, ("alec", "Alec", PERSON), ("alec-alex", "Alec Alex", SUBJECT))
    pa = page("alec", "Alec", PERSON, "turn.1")
    pb = page("alec-alex", "Alec Alex", SUBJECT, "turn.2", "turn.3", "turn.4")
    kept, gone = page_same.keeper(pa, pb, interests.by_id(state, "alec"),
                                  interests.by_id(state, "alec-alex"), now=at)
    assert (kept, gone) == ("alec", "alec-alex")


def _seed_crossed(store, at: float) -> None:
    state = state_of(at, ("alec", "Alec", PERSON), ("alec-alex", "Alec Alex", SUBJECT))
    interests.save(store, state, now=at)
    pages.save_page(store, page("alec", "Alec", PERSON, "turn.1"), now=at)
    sub = page("alec-alex", "Alec Alex", SUBJECT, "turn.2", "turn.3")
    sub["members"].append({"ref": "fact.alec-alex.1", "kind": pages.K_FACT,
                           "via": pages.VIA_KEY, "standing": pages.THOUGHT,
                           "held": pages.HELD_KEPT, "text": "a thought"})
    pages.save_page(store, sub, now=at)


def test_a_person_and_a_subject_judged_one_are_merged_and_undone(store) -> None:
    """The existing reversible route: one `page.merged` row, the person's
    page keeps its key, a thought fact stays on the subject's page (738),
    and the undo gives both back. Nothing is deleted."""
    at = H.wall(store)
    _seed_crossed(store, at)
    done = page_same.merge(store, "alec", "alec-alex", cites=["turn.2"], judged=None,
                           now=at + 1)
    assert done.get("merged") is not None, done
    assert (done["keep"], done["gone"]) == ("alec", "alec-alex")
    keep = pages.load_page(store, "alec")
    assert {"turn.2", "turn.3"} <= H.refs(keep)
    assert "fact.alec-alex.1" not in H.refs(keep)
    assert H.refs(pages.load_page(store, "alec-alex")) >= {"turn.2", "turn.3"}
    undone = page_same.unmerge(store, done["merged"], now=at + 2)
    assert undone.get("unmerged") is not None, undone
    assert H.refs(pages.load_page(store, "alec")) == {"turn.1"}
    assert not pages.load_page(store, "alec-alex")["merged_into"]


# --------------------------------------------------------- (b) shared members


def test_two_pages_sharing_a_member_are_a_candidate(store) -> None:
    """No card cites the row and the names are not near: the shared member
    alone offers the pair."""
    at = H.wall(store)
    state = state_of(at, ("sailing", "Sailing", SUBJECT), ("boat-game", "Boat game", SUBJECT))
    got = due(state, page("sailing", "Sailing", SUBJECT, "turn.1", "turn.2"),
              page("boat-game", "Boat game", SUBJECT, "turn.2", "turn.3"))
    assert [(c["a"], c["b"]) for c in got] == [("boat-game", "sailing")], got
    assert got[0]["how"] == ["members shared turn.2"]


def test_an_overheard_row_on_both_is_no_shared_member(store) -> None:
    at = H.wall(store)
    state = state_of(at, ("sailing", "Sailing", SUBJECT), ("boat-game", "Boat game", SUBJECT))
    heard = ("turn.9", pages.HEARD)
    assert due(state, page("sailing", "Sailing", SUBJECT, "turn.1", heard),
               page("boat-game", "Boat game", SUBJECT, "turn.3", heard)) == []


# ------------------------------------------------------- (c) a 560 hold, due again


def _hold(at: float) -> dict[str, Any]:
    return {"event": pages.EV_APART, "page": "a", "other": "b", "at": round(at, 3),
            "ts": iso(at), "_id": 100, "_ruled_at": round(at, 3), "_ruled_id": 100}


def test_a_560_hold_is_due_again_on_a_re_cut_card(store) -> None:
    at = H.wall(store)
    rec = _hold(at)
    a = page("a", "A", SUBJECT, "turn.1", card_at=at)
    b = page("b", "B", SUBJECT, "turn.2")
    assert page_same.due_why(rec, a, b, {}) == ""
    a["card_at"] = iso(at + 60)
    assert "re-cut card" in page_same.due_why(rec, a, b, {})


def test_a_560_hold_is_due_again_on_a_new_member_of_any_standing_but_heard(store) -> None:
    at = H.wall(store)
    rec = _hold(at)
    a = page("a", "A", SUBJECT, "turn.1", ("turn.5", pages.THOUGHT), ("turn.6", pages.HEARD))
    b = page("b", "B", SUBJECT, "turn.2")
    heard = {"a": {"turn.6": (150, pages.HEARD)}}
    assert page_same.due_why(rec, a, b, heard) == ""
    thought = {"a": {"turn.5": (150, pages.THOUGHT)}}
    assert "new member" in page_same.due_why(rec, a, b, thought)
    before = {"a": {"turn.5": (90, pages.THOUGHT)}}
    assert page_same.due_why(rec, a, b, before) == ""


# ---------------------------------------------------------------- the bar tool


def _tool():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import replay_950_pairs as R
    finally:
        sys.path.remove(str(ROOT / "tools"))
    return R


class Stub:
    """The brain gateway's async `complete_json`, scripted."""

    def __init__(self, answer) -> None:
        self.answer, self.requests = answer, []

    async def complete_json(self, req: Any) -> dict:
        self.requests.append(req)
        return self.answer(req.messages[-1]["content"])


def _tie_same(body: str) -> dict:
    import re

    ties = re.findall(r"^\[(t\d+)\]", body, re.M)
    return {"verdict": "same", "reason": "the row ties them", "cites": ties[:1]}


def test_read_pairs_takes_the_key_by_item_and_reads_only_the_ids() -> None:
    R = _tool()
    raw = {"10": {"a_id": "x", "b_id": "y", "mark": "ONE"}, "2": {"a_id": "p", "b_id": "q"}}
    assert R.read_pairs(raw) == [{"item": "2", "a_id": "p", "b_id": "q"},
                                 {"item": "10", "a_id": "x", "b_id": "y"}]


def test_the_bar_tool_judges_on_a_bench_session_and_writes_nothing(store) -> None:
    """A crossed pair tied by a shared row: offered, judged same on the bench
    session, would join; a pair gated by kind is not judged; a missing page
    says so. No ledger row and no state row is written."""
    R = _tool()
    at = H.wall(store)
    _seed_crossed(store, at)
    shared = page("alec-alex", "Alec Alex", SUBJECT, "turn.2", "turn.1")
    pages.save_page(store, shared, now=at)
    state = interests.load(store)
    interests.touch(state, "Boat game", source=interests.SOURCE_FILED, ref="seed.bg",
                    now=at, ident="boat-game", kind=SUBJECT)
    interests.save(store, state, now=at)
    pages.save_page(store, page("boat-game", "Boat game", SUBJECT, "turn.1"), now=at)
    before = (store.query("ledger", order="id desc", limit=1)[0]["id"],
              json.dumps(H.raw_rows(store), sort_keys=True, default=str))
    stub = Stub(_tie_same)
    gw = R.BenchGateway(stub)
    try:
        rows = R.replay(store, R.BenchCtx(gw), R.read_pairs({
            "1": {"a_id": "alec", "b_id": "alec-alex"},
            "2": {"a_id": "alec", "b_id": "boat-game"},
            "3": {"a_id": "alec", "b_id": "nobody"}}), now=at + 5)
    finally:
        gw.close()
    one, two, three = rows
    assert one["offered"] and one["cross"] and one["kind"] == PERSON
    assert one["shared_members"] == ["turn.1"]
    assert one["judged"]["verdict"] == page_same.SAME and one["judged"]["ties"] == ["turn.1"]
    assert one["judged"]["tie_rows"][0]["ref"] == "turn.1"
    assert one["joins"] is True
    assert not two["offered"] and two["refused"] == page_same.NOT_KIND and two["judged"] is None
    assert not three["offered"] and "no page" in three["refused"]
    assert len(stub.requests) == 1
    assert stub.requests[0].tags["session_id"] == R.SESSION != "reachy"
    assert stub.requests[0].tier == "a"
    after = (store.query("ledger", order="id desc", limit=1)[0]["id"],
             json.dumps(H.raw_rows(store), sort_keys=True, default=str))
    assert after == before
    got = R.summary(rows)
    assert got["offered"] == 1 and got["joins"] == 1 and got["join_items"] == ["1"]


def test_a_same_refused_in_code_does_not_join() -> None:
    R = _tool()
    joins, why = R.would_join({"verdict": page_same.CANNOT_TELL, "said": "same",
                               "refused": page_same.REFUSED_NAMES_ONLY},
                              {}, {}, None, None, None, None)
    assert not joins and page_same.REFUSED_NAMES_ONLY in why
