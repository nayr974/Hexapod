"""Brief 567: a person he names gets a record.

`docs/architecture/personality.md` 7.4 (people) and 9 (relationships). As
built (558 claim 2), only a face-enrolled person got a `mind.people` record;
Allison, his partner, known by name only, was scattered `fact.*` rows and a
page. Now the people nightly's one model call (`people.named`, through
`call_json(wait_held=True)`) judges who among the people he spoke of is
someone in his life, and the leg mints a faceless record for each, inside
the same guarded pass as the enrolled ones (`people.nightly`'s
`cas_update`). The record is keyed by the one speller, so a later face
enrolment of the same name joins it; the alias path joins a name he also
uses; a name the one matcher only half-joins is held apart and asked of him
once.

EVERY FIXTURE IS BUILT BY CALLING THE WRITER (a turn is a `turns` append, a
fact is `remember_fact`, an identity is perception's `entities` row) and
every day is the day of the row seeded (`pages_harness.day_of`).
"""

from __future__ import annotations

import ast
import pathlib

import pytest
from brain.store import Store
from mind.common import iso

from mind import people
from tests.rules import pages_harness as H

ROOT = pathlib.Path(__file__).resolve().parents[2]

INTRO = ("My partner Allison is coming home late tonight, she works at the "
         "children's hospital as a nurse")
LATER = "Ally got promoted to charge nurse today"
PUBLIC = "I've been reading a Stephen King novel before bed"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "567.db") as handle:
        yield handle


def allison(*facts, aliases=(), relation="my partner", quote="", turn=0, in_his_life=True,
            name="Allison"):
    """The call's answer for one person. BRIEF 569: a relation or a fact goes
    on the record only with his words quoted from the turn it cites, so each
    carries `quote` and the turn's ref (`t<id>`, as the call is shown it); a
    fact is `(text, kind)` (no words of his: refused) or `(text, kind, quote,
    turn)`."""
    def fact(row):
        text, kind, said, tid = (*row, "", 0)[:4]
        return {"text": text, "kind": kind, "provenance": "stated", "quote": said,
                "turn": f"t{tid}" if tid else ""}

    return {"name": name, "aliases": list(aliases), "relation": relation,
            "relation_quote": quote, "relation_turn": f"t{turn}" if turn else "",
            "in_his_life": in_his_life, "facts": [fact(f) for f in facts]}


NURSE = "she works at the children's hospital as a nurse"


def partner(tid, *facts, **kw):
    """Allison, his partner, in the words of INTRO (turn `tid`)."""
    return allison(*facts, quote="My partner Allison", turn=tid, **kw)


class Gateway:
    """The nightly gateway: `people.named` answers from `named` in order,
    every other consumer (the per-person curation) an empty curation."""

    def __init__(self, *named) -> None:
        self.named = list(named)
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer=""):
        self.calls.append({"consumer": consumer, "messages": list(messages)})
        if consumer == people.NAMED_CONSUMER:
            if not self.named:
                raise AssertionError("an unscripted people.named call")
            return {"people": list(self.named.pop(0))}
        return {"add": [], "drop": [], "summary": ""}

    def asked(self, consumer=None):
        consumer = consumer or people.NAMED_CONSUMER
        return [c for c in self.calls if c["consumer"] == consumer]


def night(store, at, gateway):
    day = H.day_of(at)
    got = people.nightly(store, H.ctx(day, gateway), day)
    assert got["ok"], got
    return got


def records(store):
    return dict(people.load(store).get("people") or {})


def shown(call) -> str:
    return "\n".join(str(m.get("content") or "") for m in call["messages"])


# ------------------------------------------------------------------ tests


def test_turns_that_introduce_a_partner_by_name_yield_one_record_with_the_relation(
        store) -> None:
    at = H.wall(store)
    tid = H.his_turn(store, INTRO)
    gw = Gateway([partner(tid, ("Allison works at the children's hospital as a nurse",
                                "life", NURSE, tid))])

    got = night(store, at, gw)

    held = records(store)
    assert list(held) == ["allison"], held
    record = held["allison"]
    assert record["relation"] == "my partner"
    assert people.is_faceless(record)
    assert [f["text"] for f in record["facts"]] == [
        "Allison works at the children's hospital as a nurse"]
    #: no presence: a record with no face has never been seen
    assert record["last_seen"] is None
    assert not any(record.get(f) for f in people.SEEN_FIELDS)
    #: the one call, through the leg's call_json, was shown his words
    assert len(gw.asked()) == 1 and INTRO in shown(gw.asked()[0])
    assert got["named"]["minted"] == ["allison"]


def test_a_second_pass_adds_a_fact_and_makes_no_second_record(store) -> None:
    at = H.wall(store)
    tid = H.his_turn(store, INTRO)
    first = partner(tid, ("Allison is a nurse", "life", NURSE, tid))
    night(store, at, Gateway([first]))
    later = H.his_turn(store, LATER)
    second = allison(("Allison was promoted to charge nurse", "event", LATER, later),
                     aliases=["Ally"], relation="")

    night(store, at, Gateway([second]))

    held = records(store)
    assert list(held) == ["allison"], held
    texts = [f["text"] for f in held["allison"]["facts"]]
    assert texts == ["Allison is a nurse", "Allison was promoted to charge nurse"]
    assert held["allison"]["aliases"] == ["Ally"]
    #: a name he uses for her is the alias path: "Ally" alone joins her too
    tea = H.his_turn(store, "Ally likes tea")
    night(store, at, Gateway([allison(("Ally likes tea", "pref", "Ally likes tea", tea),
                                      name="Ally", relation="")]))
    held = records(store)
    assert list(held) == ["allison"], held
    assert held["allison"]["relation"] == "my partner"
    assert "Ally likes tea" in [f["text"] for f in held["allison"]["facts"]]


def test_the_first_night_mints_her_from_the_fact_rows_and_page_already_kept(store) -> None:
    """Allison's is made the first night from what is already known: the
    `fact.allison.*` rows stay, and the record points to them. BRIEF 569:
    the call's relation, which no words of his shown state, is refused."""
    at = H.wall(store)
    key = H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.run_pages(store, at)
    before = store.get("state", key)["json"]
    gw = Gateway([allison(relation="his partner")])

    night(store, at, gw)

    record = records(store)["allison"]
    assert record["fact_keys"] == [key]
    assert "Allison is his partner" in [f["text"] for f in record["facts"]]
    assert record["relation"] == ""
    assert store.get("state", key)["json"] == before, "the fact row stays as it was"
    assert "Allison is his partner" in shown(gw.asked()[0])


def test_a_later_enrolment_with_that_name_joins_it(store) -> None:
    at = H.wall(store)
    tid = H.his_turn(store, INTRO)
    night(store, at, Gateway([partner(tid, ("Allison is a nurse", "life", NURSE, tid))]))
    assert people.is_faceless(records(store)["allison"]), "the control: faceless first"

    store.set("entities", "id:Allison", {"kind": "person", "label": "Allison",
                                         "last_seen": iso(at)}, writer="test.perception")
    night(store, at, Gateway([]))

    held = records(store)
    assert list(held) == ["allison"], held
    record = held["allison"]
    assert not people.is_faceless(record)
    assert record["relation"] == "my partner"
    assert [f["text"] for f in record["facts"]] == ["Allison is a nurse"]
    rows = [r["json"] for r in store.query("ledger", where={"source": people.LEDGER_SOURCE})
            if (r.get("json") or {}).get("event") == people.JOINED_EVENT]
    assert [(r["person"], r["via"]) for r in rows] == [("allison", "name")]


def test_an_enrolment_by_a_name_he_uses_for_her_joins_by_the_alias(store) -> None:
    at = H.wall(store)
    H.his_turn(store, INTRO)
    H.his_turn(store, "everyone calls her Ally")
    night(store, at, Gateway([allison(aliases=["Ally"])]))
    assert records(store)["allison"]["aliases"] == ["Ally"], "the control"

    store.set("entities", "id:Ally", {"kind": "person", "label": "Ally",
                                      "last_seen": iso(at)}, writer="test.perception")
    night(store, at, Gateway([]))

    held = records(store)
    assert list(held) == ["allison"], held
    assert not people.is_faceless(held["allison"])
    #: and a sighting of "Ally" stamps her record, not a second one
    assert people.note_seen(store, "Ally", at=at) is not None
    assert list(records(store)) == ["allison"]
    assert records(store)["allison"]["last_seen_ts"]


def test_a_doubtful_match_is_held_apart_and_asked_of_him_once(store) -> None:
    """"Allison Smith" shares only "Allison" with the page the store keeps:
    the one matcher joins them on a distinctive word, which is not sure.
    Two records, held apart, and one question to him by the ask route."""
    from mind import curiosity

    at = H.wall(store)
    H.told_fact(store, "Allison", "Allison is his partner", run_id="run-a")
    H.run_pages(store, at)
    night(store, at, Gateway([allison()]))
    smith = "Allison Smith from work is coming to the barbecue, she is my friend"
    tid = H.his_turn(store, smith)

    night(store, at, Gateway([allison(name="Allison Smith", relation="my friend from work",
                                      quote=smith, turn=tid)]))

    held = records(store)
    assert sorted(held) == ["allison", "allison smith"], held
    assert held["allison smith"]["apart_from"] == ["allison"]
    asked = [(k, r) for k, r in curiosity.open_rows(store)
             if r.get("origin") == people.NAMED_ORIGIN
             and not (r.get("triggers") or {}).get(people.RELATION_OF)]
    assert len(asked) == 1, asked
    assert asked[0][1]["resolve_via"] == "asked"
    assert "Allison Smith" in asked[0][1]["question"]
    #: asked ONCE: the next pass with the same name asks nothing more
    night(store, at, Gateway([allison(name="Allison Smith", relation="my friend")]))
    assert len([k for k, r in curiosity.open_rows(store)
                if r.get("origin") == people.NAMED_ORIGIN
                and not (r.get("triggers") or {}).get(people.RELATION_OF)]) == 1
    assert sorted(records(store)) == ["allison", "allison smith"]


def test_a_passing_mention_of_a_public_figure_makes_none(store) -> None:
    at = H.wall(store)
    H.his_turn(store, PUBLIC)
    gw = Gateway([allison(name="Stephen King", relation="an author I read",
                          in_his_life=False)])

    night(store, at, gw)

    assert records(store) == {}
    assert len(gw.asked()) == 1, "the one call judged it; no counter did"


def test_a_name_the_day_never_said_makes_none(store) -> None:
    """The judge names only someone the rows it was shown name."""
    at = H.wall(store)
    H.his_turn(store, PUBLIC)
    night(store, at, Gateway([allison(name="Beatrice")]))
    assert records(store) == {}


def test_the_prelude_people_i_know_carries_the_faceless_person_and_no_presence_claim(
        store) -> None:
    from brain.context.prelude import prelude_for_store

    at = H.wall(store)
    tid = H.his_turn(store, INTRO)
    night(store, at, Gateway([partner(tid, ("Allison is a nurse", "life", NURSE, tid))]))

    text = prelude_for_store(store).text
    block = text[text.index("## People I know"):].split("\n\n")[0]
    line = block.splitlines()[1]
    assert "Allison" in line and "my partner" in line, block
    for claim in ("seen", "saw", "met", "here", "room", "face", "visit"):
        assert claim not in line.lower(), (claim, line)


def test_recall_memory_reads_the_faceless_person_and_claims_no_meeting(store) -> None:
    from mind import pages

    at = H.wall(store)
    tid = H.his_turn(store, INTRO)
    night(store, at, Gateway([partner(tid, ("Allison is a nurse", "life", NURSE, tid))]))
    H.run_pages(store, at)

    page = pages.load_page(store, "allison")
    member = pages.member(page, f"{pages.PEOPLE_REF_PREFIX}allison")
    _when, text = pages.member_text(store, member)
    assert "my partner" in text and "Allison is a nurse" in text, text
    assert "met" not in text and "seen" not in text, text
    got = H.call(store, "recall_memory", {"about": "Allison", "depth": "rows"})
    assert got["ok"] and any("my partner" in m for m in got["memories"]), got


def test_the_writer_census_still_passes_and_the_mint_is_inside_the_guarded_pass() -> None:
    """THE WRITER CENSUS (551/552) holds, and the mint writes `mind.people`
    only as the nightly's guarded op: `apply_named` and `admit` change the
    row they are handed and save nothing."""
    from tests.rules import test_552_the_other_rows_on_the_guard as census

    census.test_every_writer_of_the_rows_is_a_guarded_writer()
    census.test_no_guarded_row_is_written_around_the_guard()
    census.test_the_reapplying_writers_put_their_change_on_the_row_as_it_is()
    tree = ast.parse((ROOT / "mind/src/mind/people.py").read_text())
    defs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    for name in ("apply_named", "admit"):
        calls = {ast.unparse(c.func) for c in ast.walk(defs[name]) if isinstance(c, ast.Call)}
        assert not calls & {"save", "save_guarded", "store.set", "write_state",
                            "append_ledger", "call_json"}, (name, calls)
    pass_calls = {ast.unparse(c.func) for c in ast.walk(defs["_nightly_pass"])
                  if isinstance(c, ast.Call)}
    assert {"apply_named", "admit"} <= pass_calls
    asks = [c for c in ast.walk(defs["_named_call"]) if isinstance(c, ast.Call)
            and ast.unparse(c.func) == "call_json"]
    assert len(asks) == 1
    assert any(k.arg == "wait_held" and getattr(k.value, "value", None) is True
               for k in asks[0].keywords)

