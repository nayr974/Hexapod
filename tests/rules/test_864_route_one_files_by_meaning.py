"""BRIEF 864: route 1 files by 863b2's mechanism, and its rows are re-filed.

`docs/architecture/personality.md` section 7 (the position row); the
reasoned-opinions design, sections 2 and 3. A question, goal, finding or note
that route 1 would put on an EXISTING subject page by one shared word
(`interests.subject_entry`, or the evidence `interests.touch` kept by the same
matcher) is not filed there by the nightly pass nor by its writer on a tool
thread: it waits for the brain's leg (`page_reads.file_reads`), where the
nearest pages, the phrase nominees and its pass's own link are the
candidates, ONE Tier B call picks one or none, the code holds it to them,
nothing is minted and no speaker-marked page is ever a candidate. The catch-up
moves an existing member with ledger rows naming both pages; nothing is
deleted.

RIDER (planning): FORM's and TEST's user messages are in the first person;
the other side's search is built from the page's SHORT subject; a position's
reasons, case against and what would change it are stored whole.

The embedder and the model are stubs on the brain gateway's own surface
(`embed`, `complete_json`). Every stamp is the store's own (`H.wall`); the
night's target day is derived from it.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import pytest
from brain.context import page_reads
from brain.store import Store
from mind.common import DEFAULT_TZ

from mind import interests, pages
from mind import position as P
from tests.rules import pages_harness as H

AXES = ("heat", "garden", "chess", "goose", "antenna", "butter", "kettle")


def _vec(text: str) -> list[float]:
    low = text.lower()
    out = [1.0 if a in low else 0.0 for a in AXES]
    return out + [0.0] * (383 - len(out)) + [0.0 if any(out) else 1.0]


class Gateway:
    ambient_hold = None

    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.requests: list[Any] = []

    async def embed(self, texts, **_kw):
        return [_vec(t) for t in texts]

    async def complete_json(self, request):
        self.requests.append(request)
        got = self.answer(request) if callable(self.answer) else self.answer
        if isinstance(got, BaseException):
            raise got
        return got


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-864.db") as handle:
        yield handle


def _page(store, name: str) -> dict:
    at = H.wall(store)
    state = interests.load(store)
    interests.touch(state, name, source=interests.SOURCE_THEME, ref=f"seed:{name}", now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), name)
    assert entry is not None, name
    page = pages.empty_page(entry[interests.ID_FIELD], name=name)
    page["summary"] = f"What I know about {name}."
    pages.save_page(store, page, now=at)
    return page


def _evidence(store, pid: str, ref: str) -> None:
    """`ref` kept as evidence of entry `pid`, as the matcher's `touch` keeps it."""
    at = H.wall(store)
    state = interests.load(store)
    entry = interests.by_id(state, pid)
    entry["evidence"] = [*(entry.get("evidence") or []), ref]
    interests.save(store, state, now=at)


def _both_legs(store, gw: Gateway) -> dict:
    at = H.wall(store)
    H.run_pages(store, at)
    return asyncio.run(page_reads.file_reads(store, gw, target_date=H.day_of(at),
                                             now=H.night_now(at), tz=DEFAULT_TZ))


def _where(store, ref: str) -> list[str]:
    return sorted(str(p["id"]) for p in pages.all_pages(store)
                  if pages.member(p, ref) is not None)


def _shown(gw: Gateway, k: int = -1) -> list[str]:
    return list(gw.requests[k].schema["properties"]["page"]["enum"])


def _ids(store) -> list[str]:
    return sorted(str(e.get(interests.ID_FIELD)) for e in
                  interests.entries(interests.load(store), status=None))


# ------------------------------------------------------ route 1 by meaning


def test_a_keyed_question_waits_for_the_leg_and_files_where_the_verdict_says(store) -> None:
    heat = _page(store, "Heat pumps")
    garden = _page(store, "Garden soil")
    _page(store, "Chess openings")
    asked = H.call(store, "note_curiosity", {"question": "How warm must garden soil be?",
                                             "topic": "garden soil heat"})
    assert asked["ok"], asked
    ref = asked["key"]
    #: Its writer, on the tool thread, made no call and filed nothing by the word.
    assert _where(store, ref) == []
    before = _ids(store)
    gw = Gateway(lambda req: {"page": heat["id"]})
    got = _both_legs(store, gw)
    assert _where(store, ref) == [heat["id"]], got
    member = pages.member(pages.load_page(store, heat["id"]), ref)
    assert member["kind"] == pages.K_CURIOSITY and member["via"] == pages.VIA_MEANING
    assert member["held"] == pages.HELD_KEPT
    #: The call was held to candidates (targets, in id order) plus none.
    shown = _shown(gw)
    assert shown[-1] == pages.NONE and garden["id"] in shown and heat["id"] in shown
    assert shown[:-1] == sorted(shown[:-1])
    assert _ids(store) == before, "the mechanism never mints"
    assert got["keyed"] == 1 and got["keyed_filed"] == 1


def test_the_code_holds_the_verdict_and_never_mints(store) -> None:
    _page(store, "Garden soil")
    _page(store, "Heat pumps")
    asked = H.call(store, "note_curiosity", {"question": "Is garden soil alive?",
                                             "topic": "garden soil life"})
    ref = asked["key"]
    before = _ids(store)
    gw = Gateway(lambda req: {"page": "garden-soil-life"})
    _both_legs(store, gw)
    assert gw.requests, "the row was judged"
    assert _where(store, ref) == []
    assert _ids(store) == before
    nowhere = [r for r in H.events(store, pages.EV_READ_NOWHERE) if r["ref"] == ref]
    assert len(nowhere) == 1
    #: Judged: the next night asks nothing again.
    again = Gateway(lambda req: {"page": pages.NONE})
    _both_legs(store, again)
    assert not again.requests


def test_a_speaker_page_is_never_a_candidate(store) -> None:
    _page(store, "Garden soil")
    speaker = _page(store, "someone")
    asked = H.call(store, "note_curiosity", {"question": "What did someone plant?",
                                             "topic": "someone garden soil"})
    gw = Gateway(lambda req: {"page": speaker["id"]})
    _both_legs(store, gw)
    assert gw.requests
    assert all(speaker["id"] not in _shown(gw, k) for k in range(len(gw.requests)))
    assert speaker["id"] not in _where(store, asked["key"])


def test_a_failed_call_writes_nothing_and_the_row_is_asked_again(store) -> None:
    heat = _page(store, "Heat pumps")
    asked = H.call(store, "note_curiosity", {"question": "Do heat pumps hum?",
                                             "topic": "heat pumps hum"})
    _both_legs(store, Gateway(TimeoutError("slow")))
    assert _where(store, asked["key"]) == []
    gw = Gateway(lambda req: {"page": heat["id"]})
    _both_legs(store, gw)
    assert _where(store, asked["key"]) == [heat["id"]]


@pytest.mark.parametrize("page_name, question", [
    ("The robot's internal reflection on the unread offer to read something, which it",
     "About The goose and sandwich story: Did Ryan ask for a goose-sandwich story?"),
    ("Head wobbles/Earthquakes",
     "About My hardware status: When was the antenna last checked?"),
    ("self",
     "About self: Which word or phrase was originally misspoken to generate "
     "'Butter believe it'?"),
])
def test_the_briefs_three_wrong_filings_are_not_made(store, page_name: str,
                                                      question: str) -> None:
    """The sample's three quoted cases, kept by the word matcher as evidence of
    the wrong entry: with the verdict NONE none is filed on that page, or any."""
    page = _page(store, page_name)
    _page(store, "Kettle descaling")
    key = H.question(store, question, at=H.wall(store))
    _evidence(store, page["id"], key)
    gw = Gateway(lambda req: {"page": pages.NONE})
    _both_legs(store, gw)
    assert _where(store, key) == []
    assert gw.requests, "it was judged by the call"


# --------------------------------------------------------------- re-filing


def _keyed_on(store, page: dict, ref: str) -> None:
    at = H.wall(store)
    live = pages.load_page(store, page["id"])
    assert pages.file(store, live, ref, kind=pages.K_CURIOSITY, via=pages.VIA_KEY,
                      standing=pages.THOUGHT, now=at)
    pages.save_page(store, live, now=at)


def _rows(store) -> int:
    return len(store.query("ledger", where={"source": pages.LEDGER_SOURCE}, order="id"))


def test_a_refile_moves_with_rows_naming_both_pages_and_deletes_nothing(store) -> None:
    old = _page(store, "Garden soil")
    new = _page(store, "Heat pumps")
    key = H.question(store, "Do heat pumps work in winter?", at=H.wall(store))
    _keyed_on(store, old, key)
    item = {"ref": key, "kind": pages.K_CURIOSITY, "standing": pages.THOUGHT,
            "text": "", "hosts": []}
    n = _rows(store)
    assert pages.refile(store, item, old["id"], new["id"], now=H.night_now(H.wall(store))
                        ) == "moved"
    assert _where(store, key) == [new["id"]]
    unfiled = [r for r in H.events(store, pages.EV_UNFILED) if r["ref"] == key]
    filed = [r for r in H.events(store, pages.EV_FILED) if r["ref"] == key]
    assert unfiled[-1]["page"] == old["id"] and unfiled[-1]["to"] == new["id"]
    assert filed[-1]["page"] == new["id"] and filed[-1]["from"] == old["id"]
    assert _rows(store) == n + 2
    assert store.get("state", key) is not None, "the question's own row is kept"


def test_a_refile_to_no_page_keeps_the_row_and_marks_it_judged(store) -> None:
    old = _page(store, "Garden soil")
    key = H.question(store, "What colour is a kettle?", at=H.wall(store))
    _keyed_on(store, old, key)
    item = {"ref": key, "kind": pages.K_CURIOSITY, "standing": pages.THOUGHT}
    assert pages.refile(store, item, old["id"], "", now=H.night_now(H.wall(store))
                        ) == "nowhere"
    assert _where(store, key) == []
    assert store.get("state", key) is not None
    assert key in pages.judged_refs(store, prefix="")
    unfiled = [r for r in H.events(store, pages.EV_UNFILED) if r["ref"] == key]
    assert unfiled[-1]["page"] == old["id"] and "to" not in unfiled[-1]


def test_the_catch_up_apply_refuses_while_the_brain_runs(store, tmp_path, monkeypatch) -> None:
    from tools import catch_up_864_refile as T

    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"moves": []}))
    monkeypatch.setattr(T, "brain_active", lambda: "active")
    with pytest.raises(SystemExit, match="refused"):
        T.apply(str(tmp_path / "x.db"), str(plan), expect=0, now=1.0)
    monkeypatch.setattr(T, "brain_active", lambda: "inactive")
    with pytest.raises(SystemExit, match="--expect"):
        T.apply(str(tmp_path / "x.db"), str(plan), expect=3, now=1.0)


# --------------------------------------------------------------- the rider

_SECOND = re.compile(r"\b(you|your|yours|yourself)\b", re.I)


def test_form_and_test_user_messages_are_in_the_first_person() -> None:
    page = {"id": "heat-pumps", "name": "Heat pumps"}
    row = {"token": "r1", "hosts": ["a.example"], "when": "", "text": "a row", "ref": "x"}
    own = [{**row, "token": "m1"}]
    form = P.form_messages(page, [row], [], "heat pumps criticism and the case against",
                           state=["calm"], own=own)
    user = form[-1]["content"]
    assert "This is how I am at the moment" in user
    assert "Rows I read:" in user and "My own earlier thinking" in user
    assert not _SECOND.search(user), user
    position = {"claim": "I hold it.", "reasons": [{"text": "a reason"}],
                "against": {"text": "a case"}}
    test = P.test_messages(page, position, [{"token": "a1", "text": "an argument"}],
                           [row], [{**row, "token": "w1"}], state=["calm"])
    assert not _SECOND.search(test[-1]["content"]), test[-1]["content"]
    assert not _SECOND.search(test[0]["content"]), test[0]["content"]


def test_what_is_still_on_its_mind_is_in_the_first_person(store, monkeypatch) -> None:
    from brain.context import blocks
    from brain.mind_loop import position_pass

    monkeypatch.setattr(blocks, "on_my_mind_items",
                        lambda rows, now: (["the kettle"], [], None, None))
    lines = position_pass.state_lines(store, H.wall(store))
    assert "Still on my mind: the kettle" in lines


def test_the_other_side_is_searched_by_the_short_subject() -> None:
    long = {"id": "x", "name": "The robot's internal reflection on the unread offer to "
                               "read something, which it"}
    q = P.opposing_query(long)
    assert q == "The robot's internal reflection criticism and the case against"
    pistachio = {"id": "y", "name": "Literally Wonderful pistachios quality"}
    assert P.opposing_query(pistachio) == \
        "Literally Wonderful pistachios quality criticism and the case against"
    assert P.opposing_query({"id": "z", "name": "Long name, with clauses",
                             "subject": "pistachios"}) == \
        "pistachios criticism and the case against"
    assert P.opposing_query({"id": "m", "name": "Magic: The Gathering"}) == \
        "Magic: The Gathering criticism and the case against"
    assert P.short_subject({"id": "h", "name": 'Whether the "hard manager" line he '
                                                "struggled with is a lyric"}) == \
        'Whether the "hard manager" line'
    #: Still never read as a read.
    assert q.lower().endswith(pages.READ_OPPOSING)


def test_a_position_is_stored_whole() -> None:
    """The live pistachio position's case against was cut mid-word at 300."""
    against = ("Critics argue the quality is inconsistent, pointing to low customer "
               "ratings (2.3 stars on one site) and legal disputes over product liability "
               "or labeling [s1, s2, s5]. There are also reports of shrinkflation affecting "
               "value [s3]. This doesn't carry because the independent ranking specifically "
               "praises the roasted-and-salted variety for consistent flavour across many "
               "bags, and a single site's low rating is a small sample against it.")
    reason = ("Independent rankings place the roasted-and-salted variety in the top two "
              "spots out of eight brands, citing consistent flavor and dependable crunch, "
              "and a second tasting panel on another site agreed on the same two points "
              "after a blind comparison of every brand it could buy that month, salted and "
              "unsalted alike [r1].")
    would = ("If I found data showing widespread failure in the specific roasted-and-salted "
             "variety I favor, or if the consistency praised in rankings was contradicted by "
             "recent, verified quality control failures reported by more than one buyer, "
             "or by the brand itself in a recall notice that named the roasted-and-salted "
             "bags by their lot.")
    assert len(against) > 300 and len(reason) > 300 and len(would) > 300
    rows = [{"token": "r1", "ref": "a", "hosts": ["one.example"]},
            {"token": "r2", "ref": "b", "hosts": ["two.example"]}]
    reply = {"verdict": P.A_VIEW, "claim": "I hold that they are good.",
             "reasons": [{"text": reason, "refs": ["r1"]},
                         {"text": "A second site agrees [r2].", "refs": ["r2"]}],
             "against": {"text": against, "refs": ["s1"]}, "would_change": would}
    got, why = P.read_form(reply, rows, [{"token": "s1", "url": "https://c.example/"}])
    assert got is not None, why
    assert got["against"]["text"] == against
    assert got["reasons"][0]["text"] == reason
    assert got["would_change"] == would
    #: Past what the call can write, cut at a sentence's end, never mid-word.
    huge = "This is one sentence. " * (P.WHOLE_CHARS // 10)
    got, _why = P.read_form({**reply, "would_change": huge}, rows, [])
    assert got["would_change"].endswith("sentence.")
