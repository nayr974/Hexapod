"""Brief 569: a named person's record says only what he said.

`docs/architecture/personality.md` 7.4 (people) and 9 (relationships). 567's
first night made Allison's record with relation "colleague" from talk about a
spreadsheet, and three facts marked speculated or inferred. Allison is his
partner. Now the `people.named` leg writes a relation only with HIS words
quoted from the turn it cites (the schema requires the quote and the turn,
and the code refuses a quote not in that turn); with none, the relation is
empty and he is asked once, by the existing ask route, who she is to him; his
answer is the relation, with his words as its source. A fact on the record
passes the same test, and a speculated `fact.*` row stays a row. The live
record is repaired by the landing's own pass (`people.repair`, at the boot),
superseding and deleting nothing.

EVERY FIXTURE IS BUILT BY CALLING THE WRITER (a turn is a `turns` append, a
fact is `remember_fact`), except the live record's defect shape, which no
writer in this tree makes any more; every day is the day of the row seeded.
"""

from __future__ import annotations

import ast
import inspect

import pytest
from brain.store import Store
from mind.common import local_date

from mind import curiosity, people
from tests.rules import pages_harness as H

SHEET = "Allison's spreadsheet is a mess, I'm fixing her work for her"
INTRO = "My partner Allison is coming home late tonight"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "569.db") as handle:
        yield handle


def said(name="Allison", *, relation="", quote="", turn=0, facts=()):
    """The call's answer for one person, in the leg's schema (569: the
    relation's quote and turn, and each fact's, are required)."""
    return {"name": name, "aliases": [], "relation": relation, "relation_quote": quote,
            "relation_turn": f"t{turn}" if turn else "", "in_his_life": True,
            "facts": [dict(f) for f in facts]}


class Gateway:
    """`people.named` answers from `named` in order; every other consumer (the
    per-person curation) an empty curation."""

    def __init__(self, *named) -> None:
        self.named = list(named)

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer=""):
        if consumer == people.NAMED_CONSUMER:
            if not self.named:
                raise AssertionError("an unscripted people.named call")
            return {"people": list(self.named.pop(0))}
        return {"add": [], "drop": [], "summary": ""}


def night(store, at, *named):
    day = H.day_of(at)
    got = people.nightly(store, H.ctx(day, Gateway(*named)), day)
    assert got["ok"], got
    return got


def record(store, key="allison"):
    return dict((people.load(store).get("people") or {}).get(key) or {})


def relation_asks(store):
    return [(k, r) for k, r in curiosity.read_curiosities(store)
            if (r.get("triggers") or {}).get(people.RELATION_OF)]


# ------------------------------------------------------------------ tests


def test_a_spreadsheet_with_no_stated_relation_yields_an_empty_relation_and_one_question(
        store) -> None:
    """THE 11-19 NIGHT: the call guessed "colleague" from talk about her
    spreadsheet. No words of his state it: the record's relation is empty and
    ONE question to him is armed by the ask route, about her by key."""
    at = H.wall(store)
    tid = H.his_turn(store, SHEET)

    #: the quote is his and in the turn, and states nothing of who she is
    got = night(store, at, [said(relation="colleague", quote="Allison's spreadsheet",
                                 turn=tid)])

    held = record(store)
    assert people.is_faceless(held)
    assert held["relation"] == "", held
    assert not held.get("summary"), "no summary made of a refused relation"
    asks = relation_asks(store)
    assert len(asks) == 1, asks
    key, row = asks[0]
    assert row["resolve_via"] == "asked" and row["status"] == "open"
    assert row["origin"] == people.NAMED_ORIGIN and row["about"] == "Allison"
    assert row["triggers"][people.RELATION_OF] == "allison"
    assert "Who is Allison to you?" in row["question"]
    assert key in got["named"]["asked"]


def test_my_partner_allison_yields_relation_partner_with_the_quote_as_source(store) -> None:
    at = H.wall(store)
    tid = H.his_turn(store, INTRO)

    night(store, at, [said(relation="my partner", quote="My partner Allison", turn=tid)])

    held = record(store)
    assert held["relation"] == "my partner"
    assert held[people.RELATION_SOURCE_FIELD] == {"quote": "My partner Allison",
                                                  "turn": f"turn:{tid}"}
    assert relation_asks(store) == [], "his words said it: nothing to ask"


def test_a_relation_whose_quote_is_not_in_the_cited_turn_is_refused_by_code(store) -> None:
    """The call quotes words that are not in the turn it cites (here, words
    no turn of his holds): the code drops the relation, whatever it said."""
    at = H.wall(store)
    tid = H.his_turn(store, SHEET)

    night(store, at, [said(relation="my partner", quote="my partner Allison", turn=tid)])

    assert record(store)["relation"] == ""
    #: and the pure check, every way a quote fails: not in the turn, a turn
    #: the call was not shown, the relation's words not in the quote, the
    #: quote not naming her
    turns = {str(tid): SHEET, "7": INTRO}
    names = ["Allison"]
    good = {"relation": "my partner", "relation_quote": "My partner Allison",
            "relation_turn": "t7"}
    assert people.relation_from(good, turns, names) == (
        "my partner", {"quote": "My partner Allison", "turn": "turn:7"})
    for bad in ({**good, "relation_turn": f"t{tid}"}, {**good, "relation_turn": "t8"},
                {**good, "relation": "colleague"},
                {**good, "relation_quote": "My partner"},
                {**good, "relation_quote": ""}, {**good, "relation_turn": ""}):
        assert people.relation_from(bad, turns, names) is None, bad
    schema = people.NAMED_SCHEMA["properties"]["people"]["items"]
    assert {"relation_quote", "relation_turn"} <= set(schema["required"])
    assert {"quote", "turn"} <= set(schema["properties"]["facts"]["items"]["required"])


def test_a_speculated_fact_row_is_not_copied_to_the_record(store) -> None:
    """A `fact.allison.*` row the model wrote speculated stays a row with its
    standing; the call's speculated fact, and its stated fact with no words
    of his, are not put on the record. His stated, quoted fact is."""
    at = H.wall(store)
    key = H.told_fact(store, "Allison", "The spreadsheet is Allison's", kind="state",
                      provenance="speculated")
    before = store.get("state", key)["json"]
    tid = H.his_turn(store, SHEET)
    facts = [{"text": "The work belongs to Allison", "kind": "state",
              "provenance": "speculated", "quote": "her work", "turn": f"t{tid}"},
             {"text": "Allison keeps a spreadsheet", "kind": "state",
              "provenance": "stated", "quote": "", "turn": ""},
             {"text": "Allison's spreadsheet is a mess", "kind": "state",
              "provenance": "stated", "quote": "Allison's spreadsheet is a mess",
              "turn": f"t{tid}"}]

    night(store, at, [said(facts=facts)])

    held = record(store)
    assert [f["text"] for f in held["facts"]] == ["Allison's spreadsheet is a mess"]
    assert held["facts"][0]["turn"] == f"turn:{tid}"
    assert key not in (held.get("fact_keys") or ())
    assert store.get("state", key)["json"] == before, "the row stays as it was"
    assert before["provenance"] == "speculated"


def test_his_later_answer_fills_the_relation_and_retires_the_question(store) -> None:
    at = H.wall(store)
    tid = H.his_turn(store, SHEET)
    night(store, at, [said(relation="colleague")])
    [(key, _row)] = relation_asks(store)
    answer = H.his_turn(store, "She's my partner.")

    #: the asked route's one resolver, as `agenda.resolve_asked` calls it
    out = curiosity.resolve(store, key, "She's my partner.", now=at + 60, via="asked",
                            source=f"turn:{answer}")

    assert out["ok"], out
    held = record(store)
    assert held["relation"] == "my partner"
    assert held[people.RELATION_SOURCE_FIELD] == {
        "quote": "She's my partner.", "turn": f"turn:{answer}", "asked": key}
    assert curiosity._raw_row(store, key)["status"] == curiosity.RESOLVED
    #: a relation he states later replaces it; the earlier is kept
    later = H.his_turn(store, "my wife Allison says hello")
    night(store, at, [said(relation="my wife", quote="my wife Allison", turn=later)])
    held = record(store)
    assert held["relation"] == "my wife"
    assert [(e["relation"], e["source"]["turn"]) for e in
            held[people.RELATION_SUPERSEDED_FIELD]] == [("my partner", f"turn:{answer}")]
    assert tid  # the spreadsheet turn was the night's only words


def test_the_question_is_not_armed_twice(store) -> None:
    at = H.wall(store)
    H.his_turn(store, SHEET)
    night(store, at, [said(relation="colleague")])
    assert len(relation_asks(store)) == 1, "the control"
    H.his_turn(store, "Allison's spreadsheet again today")

    night(store, at, [said()])
    night(store, at, [said()])
    people.repair(store, now=at)

    assert len(relation_asks(store)) == 1
    assert record(store)[people.RELATION_ASKED_FIELD] == {"on": H.day_of(at).isoformat()}


def _live_allison(store, at, fact_key):
    """The record as gx10-1's store holds it after the 11-20 night (read
    there, read-only): the shape 567's leg wrote, which no writer in this
    tree makes any more."""
    day = local_date(at - 86400)
    fact = {"kind": "state", "provenance": "speculated", "salience": 0.3,
            "learned_at": day, "last_confirmed": day, "valid_until": None,
            "source": "named", "pinned": False}
    live = {**people.new_faceless("Allison", date=day), "familiarity": 0.02,
            "summary": "Allison: colleague", "relation": "colleague", "_seq": 3,
            "facts": [{**fact, "id": "allison-1", "text": "The spreadsheet is Allison's."},
                      {**fact, "id": "allison-2", "text": "The work belongs to Allison."},
                      {**fact, "id": "allison-3", "kind": "relation",
                       "provenance": "inferred", "salience": 0.45, "source": "remember_fact",
                       "text": "Allison is someone in Ryan's life; the only concrete "
                               "trace I have is a September 18 conversation."}],
            "fact_keys": [fact_key]}
    state = people.empty_state()
    state["people"] = {"ryan": people.new_record("ryan", date=day), "allison": live}
    store.set("state", people.STATE, {"json": state}, writer="test.live-shape")
    return live


@pytest.mark.parametrize("his_words", [False, True])
def test_the_live_record_is_superseded_by_the_landings_pass(store, his_words) -> None:
    """THE LIVE RECORD: Allison's relation and the three facts are superseded
    by `people.repair` (the boot's pass), nothing deleted; the relation is set
    from his words when the store holds them, else empty with the question
    armed. Run again, it changes nothing and asks nothing more."""
    at = H.wall(store)
    key = H.told_fact(store, "Allison", "Allison is someone in Ryan's life; the only "
                      "concrete trace I have is a September 18 conversation.",
                      provenance="inferred")
    row_before = store.get("state", key)["json"]
    H.his_turn(store, SHEET)
    mine = H.his_turn(store, INTRO) if his_words else 0
    live = _live_allison(store, at, key)
    ryan_before = people.load(store)["people"]["ryan"]
    day = local_date(at)

    got = people.repair(store, now=at)

    held = record(store)
    assert got["repaired"] == ["allison"]
    assert held["facts"] == []
    assert held["summary"] == ("Allison: my partner" if his_words else "")
    assert held["fact_keys"] == []
    assert held[people.FACT_KEYS_SUPERSEDED_FIELD] == [{"key": key, "superseded_on": day}]
    assert held[people.RELATION_SUPERSEDED_FIELD] == [{
        "relation": "colleague", "source": None, "superseded_on": day,
        "why": "no words of his were cited for it"}]
    archive = people.load_archive(store)["archive"]["allison"]
    assert [(f["text"], f["archived_as"]) for f in archive] == [
        (f["text"], "superseded") for f in live["facts"]], "moved, never deleted"
    assert store.get("state", key)["json"] == row_before, "the fact row stays"
    assert people.load(store)["people"]["ryan"] == ryan_before, "his own is not touched"
    if his_words:
        assert held["relation"] == "my partner"
        assert held[people.RELATION_SOURCE_FIELD] == {"quote": "My partner Allison",
                                                      "turn": f"turn:{mine}"}
        assert relation_asks(store) == [] and got["asked"] == []
    else:
        assert held["relation"] == ""
        [(asked, row)] = relation_asks(store)
        assert got["asked"] == [asked] and row["status"] == "open"
    #: run again (the next boot): nothing written, nothing asked
    after = store.get("state", people.STATE)["json"]
    assert people.repair(store, now=at + 60) == {"repaired": [], "asked": [],
                                                  "relations": {}}
    assert store.get("state", people.STATE)["json"] == after
    assert len(relation_asks(store)) == (0 if his_words else 1)


def test_the_repair_runs_at_the_boot_through_the_guard_with_no_model_call() -> None:
    """WHEN IT RUNS: `MindLoop.attach` (once per boot, the lifespan's
    startup) starts `people.repair` on a worker thread; the repair writes
    `mind.people` only through `cas_update` and makes no model call."""
    from brain.mind_loop.loop import MindLoop

    attach = inspect.getsource(MindLoop.attach)
    assert "self._start_people_repair()" in attach
    start = inspect.getsource(MindLoop._start_people_repair)
    assert "people_engine.repair(self.store" in start and "to_thread" in start
    tree = ast.parse(inspect.getsource(people.repair))
    calls = {ast.unparse(c.func) for c in ast.walk(tree) if isinstance(c, ast.Call)}
    assert "cas_update" in calls
    assert not calls & {"call_json", "save", "save_guarded", "store.set", "write_state"}


# ------------------------------- 569 (b): his reply to the robot's question


def _robots_question(store, text="Ryan, quick question. Who's Allison? She keeps "
                     "showing up in what you've mentioned."):
    return int(store.append("turns", {"session_id": H.SESSION, "role": "assistant",
                                      "text": f"[EMOTION:curious] {text}"},
                            writer=H.WRITER))


@pytest.mark.parametrize("path", ["repair", "nightly"])
def test_an_overheard_reply_to_the_robots_question_is_his_words(store, path) -> None:
    """THE 11-17 EXCHANGE: the robot asked "Who's Allison?" (29630) and his
    reply came in tagged overheard (29631), "She's my partner." By the reply
    attribution that exists (`cooling._reply` in the asked window), whatever
    its source tag, that is his words about her: relation "my partner",
    sourced to his words, both turns cited, and no question armed."""
    at = H.wall(store)
    question = _robots_question(store)
    reply = H.his_turn(store, "She's my partner.", source="overheard")
    if path == "repair":
        _live_allison(store, at, "fact.allison.relation.none")
        got = people.repair(store, now=at)
        assert got["asked"] == []
    else:
        night(store, at, [said(relation="my partner", quote="She's my partner.",
                               turn=reply)])
    held = record(store)
    assert held["relation"] == "my partner", held
    assert held[people.RELATION_SOURCE_FIELD] == {
        "quote": "She's my partner.", "turn": f"turn:{reply}",
        "question": f"turn:{question}"}
    assert relation_asks(store) == []
    #: the quote-in-turn check still holds on the reply turn
    turns = {str(reply): "She's my partner."}
    asked = {str(reply): {"id": question, "question": "Who's Allison?"}}
    bad = {"relation": "my partner", "relation_quote": "my partner Allison",
           "relation_turn": f"t{reply}"}
    assert people.relation_from(bad, turns, ["Allison"], asked) is None
