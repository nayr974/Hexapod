"""BRIEF 825: A DOUBT ABOUT WHAT WAS HEARD IS A REPAIR OF THE LIVE EXCHANGE,
NEVER A QUESTION KEPT FOR LATER (personality.md 3.4; 803's family).

12-05 20:53:21Z the robot said (turn 53223): "Ryan, I think I heard you
mention some names earlier that came out garbled, "Tom Deluxe" and "Dave
Nick" or maybe Dave Nichols. Did you actually say those, or was that my ears
making things up?" -- a topic raised from a curiosity's DETAIL (route
6896780, 11-20 23:53:56Z) whose source cited "turns 36869, 36872-36875", every
one `overheard`. His word: "just asking to clarify transcription, not an
interesting question ... from some random overheard conversation".

* this line's own item, seeded from its rows' shape, is refused at each
  minting site as a doubt about what was heard (`hearing_doubt` on a
  `fragment.refused` row);
* an item grounded on one addressed turn and one overheard turn still mints;
* an overheard-only item that is NOT a hearing doubt still mints: 758 stands
  (his word of 12-02; planning's ruling took 825's overheard-only refusal
  out), at the detail, the wonder, note_curiosity and the agenda;
* a same-exchange repair question is still there to be spoken.

Every time is relative to the test's own now; the goal test derives the
note's day (04:00 to 04:00 local) from the row it seeds.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as dt
import importlib.util
import json
import pathlib
import time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store

from tests.rules.live_state import no_live_state_dir  # noqa: F401

SESSION = "reachy"
WRITER = "test.825"
#: The overheard room speech of 11-20 23:39-23:40Z, as its rows read.
HEARD_TOM = "But Tom Deluxe came in and was like we can't go, yeah, I can do that for you."
HEARD_DAVE = "Um I don't know Dave Nick Dave Nichols also in the"
HEARD_ROOM = ("Don't know it's yeah, so yeah, don't know it's really pretty nice and "
              "also complicated.")
#: The robot's line of 12-05 20:53:21Z.
LINE = ("Ryan, I think I heard you mention some names earlier that came out garbled, "
        "\"Tom Deluxe\" and \"Dave Nick\" or maybe Dave Nichols. Did you actually say "
        "those, or was that my ears making things up?")
#: The detail that carried it (route 6896780), its words and source's shape.
DETAIL_TEXT = ("the garbled names came through the input channel, not the store. "
               "\"Tom Deluxe,\" \"Dave Nick or Dave Nichols\" were never candidates I could "
               "have retrieved better.")


def detail_source(room: int, tom: int, dave: int) -> str:
    return (f"recall 2026-11-19 (retrieval raises accessibility) + today's turns "
            f"{room}, {tom}-{dave} + camera 16:53 empty room")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def turn(store, text: str, source: str, run: str | None = None) -> int:
    return store.append("turns", {"session_id": SESSION, "role": "user", "source": source,
                                  "text": text, "speaker": "speaker_1", "run_id": run},
                        writer=WRITER)


def overheard_names(store) -> tuple[int, int, int]:
    """Turns 36869, 36872 and 36875's shape: room speech, not said to it."""
    room = turn(store, HEARD_ROOM, "overheard")
    tom = turn(store, HEARD_TOM, "overheard")
    turn(store, "I don't", "overheard")
    turn(store, "It's like that beginning moment when somebody starts their job.", "overheard")
    dave = turn(store, HEARD_DAVE, "overheard")
    return room, tom, dave


def refusals(store, site: str | None = None) -> list[dict[str, Any]]:
    out = [r["json"] for r in store.query("ledger", where={"source": "route"}, order="id")
           if isinstance(r.get("json"), dict) and r["json"].get("event") == "fragment.refused"]
    return [r for r in out if site is None or r.get("site") == site]


def reasons(store, site: str | None = None) -> list[str]:
    return [r.get("reason") for r in refusals(store, site)]


def state(store, key: str) -> dict[str, Any]:
    got = store.get("state", key) or {}
    body = got.get("json")
    return dict(body) if isinstance(body, dict) else {}


def _open_keys(store) -> set[str]:
    from mind import residents

    return {k for k, _r in residents.read_live_curiosities(store)}


# ---------------------------------------------------------------- the judge


def test_the_judge_reads_the_turn_rows_addressing_verdict():
    from mind import hearing

    assert hearing.turn_ids("today's turns 36869, 36872-36875 + camera") == [
        36869, 36872, 36873, 36874, 36875]
    assert hearing.asks_about_hearing(LINE, [HEARD_TOM])
    #: A quote alone, or a cue alone, is not a doubt about the hearing.
    assert not hearing.asks_about_hearing("Who is \"Tom Deluxe\" on his team?", [HEARD_TOM])
    assert not hearing.asks_about_hearing("Did you actually say that?", [HEARD_TOM])
    #: One reason only: 758 stands for what is overheard and no such doubt.
    assert hearing.REASONS == (hearing.HEARING_DOUBT,)


# ------------------------------------------------- each minting site, this item


def test_this_lines_detail_is_not_kept_and_one_on_an_addressed_turn_too_is(store):
    """The site that made 12-05's line: the pass after the overheard talk
    wrote a DETAIL citing the overheard turns, which became a topic's work."""
    from brain.mind_loop import inner_life as il
    from brain.mind_loop import route_effects

    from mind import fragment

    room, tom, dave = overheard_names(store)
    now = time.time()
    key = route_effects.note_curiosity(
        store, "Given that Relation R grades rather than passes, what would raise my score?",
        now=now, why="inner_life", rests_on="guess")
    out = il.apply_effects(store, [{"kind": "DETAIL", "key": key, "text": DETAIL_TEXT,
                                    "source": detail_source(room, tom, dave)}], now=now)
    assert not state(store, key).get("details"), "nothing kept: a doubt about the hearing"
    assert out["drops"] == {"detail_hearing_doubt": 1}, out
    assert reasons(store, fragment.SITE_DETAIL) == ["hearing_doubt"]
    #: One addressed turn beside an overheard one: kept.
    his = turn(store, "Brandon's team is new to the build, I'm helping them.", "voice", "r1")
    il.apply_effects(store, [{
        "kind": "DETAIL", "key": key, "text": "His team is new to the build he described.",
        "source": f"turns {his}, {room}"}], now=now + 2)
    assert [d["source"] for d in state(store, key)["details"]] == [f"turns {his}, {room}"]


def test_an_overheard_only_detail_that_is_no_hearing_doubt_is_kept_758_stands(store):
    """The same overheard ground under a detail about the world is kept: what
    it only overheard may still be asked, as overheard (758)."""
    from brain.mind_loop import inner_life as il
    from brain.mind_loop import route_effects

    room, tom, _dave = overheard_names(store)
    now = time.time()
    key = route_effects.note_curiosity(store, "What is the build his team is on?",
                                       now=now, why="inner_life", rests_on="guess")
    out = il.apply_effects(store, [{
        "kind": "DETAIL", "key": key, "text": "His team is new to the build he described.",
        "source": f"turns {room}, {tom}"}], now=now)
    assert not out.get("drops"), out
    assert [d["source"] for d in state(store, key)["details"]] == [f"turns {room}, {tom}"]
    assert refusals(store) == []


def test_a_wonder_or_idea_doubting_the_hearing_mints_nothing(store):
    from brain.mind_loop import inner_life as il

    from mind import fragment

    his = turn(store, "Tom Deluxe came by the desk today.", "voice", "r1")
    now = time.time()
    before = _open_keys(store)
    out = il.apply_effects(store, [
        #: The code's backstop: a quoted stretch of his turn, asked as heard.
        {"kind": "WONDER", "text": f"Did he actually say \"Tom Deluxe\" at turn {his}?",
         "to_him": "Did you actually say \"Tom Deluxe\", or did I mishear?",
         "rests": {"on": "guess"}},
        #: The line's own field.
        {"kind": "WONDER", "text": "Whether the name he said was the one I heard.",
         "to_him": "HEARING", "rests": {"on": "guess"}},
        {"kind": "IDEA", "subject": "the name I may have misheard",
         "text": "Ask whether he really said \"Tom Deluxe\" or my ears garbled it",
         "best_moment": "any"}], now=now)
    assert _open_keys(store) == before, "nothing lasting on a doubt about the hearing"
    assert out["drops"] == {"wonder_hearing_doubt": 2, "idea_hearing_doubt": 1}, out
    assert {r["site"] for r in refusals(store)} == {fragment.SITE_WONDER, fragment.SITE_IDEA}
    assert set(reasons(store)) == {"hearing_doubt"}


def test_an_overheard_only_wonder_that_is_no_hearing_doubt_mints_758_stands(store):
    """758 stands: a wonder about the world on what it only overheard is
    minted (to be asked as overheard); one addressed turn beside it too."""
    from brain.mind_loop import inner_life as il

    heard = turn(store, "Three more plates to print for the shuffler.", "overheard")
    now = time.time()
    before = _open_keys(store)
    out = il.apply_effects(store, [
        {"kind": "WONDER", "text": f"What are the plates he printed (turn {heard}) for?",
         "to_him": "What are the three plates for?", "rests": {"on": "guess"}}], now=now)
    assert not out.get("drops"), out
    assert len(_open_keys(store) - before) == 1
    assert refusals(store) == []
    his = turn(store, "I'm printing plates for the card shuffler.", "voice", "r2")
    il.apply_effects(store, [
        {"kind": "WONDER", "text": f"What are the parts of turn {heard} and turn {his} for?",
         "to_him": "How many plates does the card shuffler need?", "rests": {"on": "guess"}}],
        now=now + 1)
    assert len(_open_keys(store) - before) == 2


def _registry():
    from brain.tools import memory as memory_tool
    from brain.tools.config import ToolsConfig
    from brain.tools.registry import ToolRegistry

    return ToolRegistry([*memory_tool.build(dataclasses.replace(ToolsConfig.from_env({})))])


def _note(store, args: dict[str, Any], run: str | None) -> dict[str, Any]:
    from brain.tools import ToolContext

    args = {"rests_on": "guess", **args}  # BRIEF 957: the field, required
    res = asyncio.run(_registry().execute("note_curiosity", json.dumps(args),
                                          ToolContext(store=store, session_id=SESSION,
                                                      run_id=run)))
    return res.result


def test_note_curiosity_refuses_a_hearing_doubt_by_its_field_and_by_the_code(store):
    from brain.tools import memory as memory_tool

    from mind import fragment, hearing

    assert hearing.DECLARED_FIELD in memory_tool.CURIOSITY_PARAMETERS["properties"]
    turn(store, "Tom Deluxe and Dave Nichols were in the meeting.", "voice", "r-live")
    before = _open_keys(store)
    got = _note(store, {"question": "Did he say the name I think he said?",
                        "about_my_hearing": True}, "r-live")
    assert got["status"] == "refused" and got["reason"] == "hearing_doubt", got
    assert "ask him now" in got["error"]
    got = _note(store, {"question": "Did he actually say \"Tom Deluxe\", or did I mishear?"},
                "r-live")
    assert got["status"] == "refused" and got["reason"] == "hearing_doubt", got
    assert _open_keys(store) == before
    assert reasons(store, fragment.SITE_NOTE_CURIOSITY) == ["hearing_doubt", "hearing_doubt"]
    got = _note(store, {"question": "What does Tom Deluxe do on his team?"}, "r-live")
    assert got["ok"] is True, got


def test_note_curiosity_on_overheard_talk_alone_is_noted_758_stands(store):
    turn(store, "Three more plates to print for the shuffler.", "overheard")
    got = _note(store, {"question": "What are \"three more plates to print\" for?"}, None)
    assert got["ok"] is True, got
    assert refusals(store) == []


def _moment(store, text: str, at: float) -> str:
    from mind import residents

    return f"m{residents.admit_moment(store, text, now=at, source='inner_life')}"


def test_a_loom_arm_doubting_the_hearing_is_refused(store):
    from brain.row_keys import HIS_TURN_SOURCES

    from mind import loom, residents

    his = turn(store, "Tom Deluxe came in and said we can't go.", "voice", "r1")
    at = time.time()
    beat = _moment(store, "I keep turning over the names from the meeting.", at - 120)
    residents.admit_moment(store, "settled into a doze (self-doze:doze)", now=at - 90,
                           source="rest")
    pass_ = loom.prepare(store, at + 1, session_id=SESSION, his_sources=HIS_TURN_SOURCES)
    out = loom.apply(store, at + 1, {
        "realization": "The name \"Tom Deluxe\" may have come through garbled.",
        residents.TO_HIM_FIELD: "Did you actually say \"Tom Deluxe\"?",
        "beat_ids": [f"t{his}", beat], "watch_terms": ["Deluxe"]}, pass_)
    assert out["armed"] is None and out.get("hearing") == "hearing_doubt", out
    assert reasons(store, loom.LOOM.name) == ["hearing_doubt"]


def test_a_preoccupation_doubting_the_hearing_is_refused(store):
    from mind import fragment, preoccupation, residents

    his = turn(store, "Tom Deluxe came in and said we can't go.", "voice", "r1")
    at = time.time()
    beat = _moment(store, "The names from the meeting keep coming back.", at - 120)
    pass_ = preoccupation.prepare(store, at)
    out = preoccupation.apply(store, at, {
        "concern": "Whether he really said \"Tom Deluxe\" or my ears garbled it.",
        "beat_ids": [f"t{his}", beat], "watch_terms": ["Tom"]}, pass_)
    assert out["why"] == residents.WHY_HEARING["hearing_doubt"], out
    assert reasons(store, fragment.SITE_PREOCCUPATION) == ["hearing_doubt"]


def test_a_follow_up_doubting_the_hearing_is_refused_and_an_ordinary_one_kept(store):
    from mind.common import DEFAULT_TZ

    from mind import followups, fragment

    a = turn(store, "Tom Deluxe is joining the team on Monday.", "voice", "r1")
    b = turn(store, "Tom Deluxe starts on the build Monday.", "voice", "r2")
    payload = {"followups": [
        {"about": "whether he said \"Tom Deluxe\"",
         "ask": "Did you actually say \"Tom Deluxe\", or did I mishear?", "turns": [a]},
        {"about": "Tom Deluxe starting on the build Monday",
         "ask": "How was Tom's first day on the build?", "turns": [b]}]}
    now = time.time()
    day = dt.datetime.fromtimestamp(now, ZoneInfo(DEFAULT_TZ)).date().isoformat()
    kept, refused = followups.accept(store, payload, session=SESSION, now=now, day=day,
                                     shown=[a, b])
    assert [e["cites"] for e in kept] == [[b]]
    assert len(refused) == 1 and refused[0]["why"].startswith(followups.REFUSED_HEARING)
    assert reasons(store, fragment.SITE_FOLLOWUP) == ["hearing_doubt"]


def test_a_hearing_doubt_in_the_talk_ends_with_it_and_is_there_while_it_lasts(store):
    """The same-exchange repair is untouched: while the talk is on, the note
    holds the doubt for the reply to ask ("sorry, was that Tom Deluxe?");
    at the talk's end it is carried nowhere."""
    from brain.social import thread_note

    from mind import followups, fragment

    a = turn(store, "Tom Deluxe came in and said we can't go.", "voice", "r1")
    b = turn(store, "I'll tell you about the build tomorrow.", "voice", "r2")
    note = {"on": "the build", "open": [
        {"kind": "owed_by_him", "cite": a,
         "what": "whether he said \"Tom Deluxe\" or I misheard"},
        {"kind": "owed_by_him", "cite": b, "what": "the build tomorrow"}],
        "speakers": ["Ryan"], "to_me": "yes", "role": "in", "move": "ask",
        "at": time.time()}
    try:
        assert thread_note.write(store, note)
        held = thread_note.read(store) or {}
        assert [i["cite"] for i in held.get("open") or ()] == [a, b], held
        out = thread_note.end_talk(store, held)
    finally:
        thread_note.reset()
    assert out["followups"] == 1 and out.get("hearing") == 1, out
    assert [e["cites"] for e in followups.load(store)["entries"]] == [[b]]
    assert reasons(store, fragment.SITE_THREAD_NOTE) == ["hearing_doubt"]


def _curiosity(store, key: str, question: str, cites: list[int]) -> None:
    store.set("state", key, {"json": {
        "question": question, "status": "open", "kind": "question", "origin": "live",
        "salience": 0.9, "why": "inner_life",
        "first_seen": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 600)),
        "cites": [{"table": "turns", "id": i} for i in cites]}}, writer=WRITER)


def test_an_agenda_item_doubting_the_hearing_is_not_added_and_overheard_ones_are(store):
    """This line's item is refused; one on overheard turns alone that is no
    such doubt is added (758 stands), as is one with an addressed turn too."""
    from mind import agenda, fragment

    room, tom, dave = overheard_names(store)
    plates = turn(store, "Three more plates to print for the shuffler.", "overheard")
    his = turn(store, "The shuffler needs plates, I'm printing them.", "voice", "r1")
    _curiosity(store, "curiosity.names", LINE, [tom, dave])
    _curiosity(store, "curiosity.plates", "Are the three plates for the card shuffler?",
               [plates])
    _curiosity(store, "curiosity.plates-mixed", "How many plates does the shuffler need?",
               [plates, his])

    class Writer:
        def __init__(self, keys: list[str]) -> None:
            self.keys = keys

        def agenda_items(self, store, *, now, tz):
            return [agenda.Item(subject=k, origin="topic", store_key=k, family=k)
                    for k in self.keys]

    now = time.time()
    row = agenda.collect(store, now=now, writers=[Writer(["curiosity.names",
                                                          "curiosity.plates"])])
    assert row["added"] == 1, row
    held = agenda.load(store, now=now)
    assert [i.get("store_key") for i in held["items"]] == ["curiosity.plates"], held
    assert len(held[agenda.HEARING_REFUSED_KEY]) == 1, held
    assert reasons(store, fragment.SITE_AGENDA) == ["hearing_doubt"]
    agenda.collect(store, now=now + 1, writers=[Writer(["curiosity.names"])])
    assert len(refusals(store, fragment.SITE_AGENDA)) == 1, "one row while it stays refused"
    row = agenda.collect(store, now=now + 2, writers=[Writer(["curiosity.plates-mixed"])])
    assert row["added"] == 1, row


def test_a_goal_doubting_the_hearing_is_refused_and_an_ordinary_one_mints(store):
    from mind.common import DEFAULT_TZ, epoch
    from mind.daynotes import NOTE_DAY_START_HOUR

    from mind import goals

    a = turn(store, "Tom Deluxe came in and said we can't go to the site.", "voice", "r1")
    b = turn(store, "We need a new plan for the site visit next week.", "voice", "r2")
    ts = store.query("turns", where={"id": b}, limit=1)[0]["ts"]
    #: The note's day (04:00 to 04:00 local), as `goals.his_turns` selects it.
    day = (dt.datetime.fromtimestamp(epoch(ts), ZoneInfo(DEFAULT_TZ))
           - dt.timedelta(hours=NOTE_DAY_START_HOUR)).date()
    sources = goals.mint_sources(store, day, session=SESSION)
    assert f"t{a}" in sources and f"t{b}" in sources, sorted(sources)
    counts = {"minted": 0, "meta_refused": 0, "refused": 0, "matched": 0,
              "workings_refused": 0, "new_over_cap": 0, "artefact_refused": 0}
    refused: list[dict[str, Any]] = []
    goals._take_new(goals.load(store), [
        {"title": "Find out whether he actually said \"Tom Deluxe\"",
         "motivation": "the name may have been misheard", "next_step": "ask him",
         "cites": [f"t{a}"]},
        {"title": "Plan the site visit next week with him",
         "motivation": "he needs a new plan", "next_step": "list the site visit's steps",
         "cites": [f"t{b}"]}], sources, allowed=5, counts=counts, refused=refused,
        now=epoch(ts))
    assert [r["why"] for r in refused] == [goals.REFUSED_HEARING]
    assert counts["minted"] == 1, counts


# ------------------------------------------------------------- the repair


REPO = pathlib.Path(__file__).resolve().parents[2]


def _tool():
    path = REPO / "tools" / "repair_825_hearing_doubts.py"
    spec = importlib.util.spec_from_file_location("repair_825_hearing_doubts", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed_held(store) -> dict[str, Any]:
    from mind.common import write_state

    from mind import agenda, followups, goals, topics

    repair = _tool()
    room, tom, dave = overheard_names(store)
    his = turn(store, "Tom Deluxe came in and said we can't go.", "voice", "r1")
    plates = turn(store, "Three more plates to print for the shuffler.", "overheard")
    now = time.time()
    first = repair.FIRST_KEY
    store.set("state", first, {"json": {
        "question": "Given that Relation R grades rather than passes, what would raise "
                    "my score?", "status": "open", "kind": "question", "origin": "live",
        "salience": 0.9,
        "details": [{"text": "Self-generated items beat read ones on recall.",
                     "source": "Slamecka & Graf (1978); my day notes vs turn "
                               f"{his}", "ts": now - 60},
                    {"text": DETAIL_TEXT, "source": detail_source(room, tom, dave),
                     "ts": now - 50}],
        topics.WORK_FIELD: [{"kind": "detail", "pass": "a", "ts": round(now - 60, 3),
                             "text": "Self-generated items beat read ones."},
                            {"kind": "detail", "pass": "b", "ts": round(now - 50, 3),
                             "text": "The garbled names came through the input."}]}},
        writer=WRITER)
    _curiosity(store, "curiosity.plates", "Are the three plates for the card shuffler?",
               [plates])
    _curiosity(store, "curiosity.plates-mixed", "How many plates does the shuffler need?",
               [plates, his])
    #: This line itself, as a question row on the overheard names.
    _curiosity(store, "curiosity.names", LINE, [tom, dave])
    item = agenda.Item(subject="curiosity.names", origin="topic",
                       store_key="curiosity.names", family="curiosity.names")
    #: 758 stands: an overheard-only ask that is no hearing doubt stays.
    kept = agenda.Item(subject="curiosity.plates", origin="topic",
                       store_key="curiosity.plates", family="curiosity.plates")
    state_ = agenda.load(store, now=now)
    agenda.add(state_, item, now=now)
    agenda.add(state_, kept, now=now)
    agenda.save(store, state_)
    fstate = followups.load(store)
    for ident, about in (("f-doubt", "whether he said \"Tom Deluxe\" or I misheard"),
                         ("f-plain", "Tom Deluxe saying they can't go")):
        fstate["entries"].append({"id": ident, "kind": "talk", "about": about,
                                  "cites": [his], "due_at": now, "told_at": None})
    followups.save(store, fstate)
    gstate = goals.load(store)
    gstate["goals"] = [{"id": "g-doubt", "title": "Check he really said \"Tom Deluxe\"",
                        "status": goals.ACTIVE, "origin": "pass",
                        goals.CITES_FIELD: [f"t{his}"]},
                       {"id": "g-plain", "title": "Find another day to go",
                        "status": goals.ACTIVE, "origin": "pass",
                        goals.CITES_FIELD: [f"t{his}"]}]
    write_state(store, goals.STATE, gstate, writer=WRITER)
    return {"first": first, "item": item.ident(), "kept": kept.ident(), "his": his}


def _sizes(store) -> dict[str, int]:
    return {t: store.read_sql(f"SELECT count(*) FROM {t}")[0][0]
            for t in ("state", "ledger", "turns")}


def test_the_repairs_dry_run_equals_its_run_deletes_nothing_and_takes_this_item_first(
        tmp_path):
    from mind import followups, goals, residents

    repair = _tool()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        seeded = _seed_held(store)
    with Store.open_read_only(db) as ro:
        dry = repair.plan(ro)
        before = _sizes(ro)
    assert dry["counts"] == [1, 1, 1, 1, 1], dry
    assert dry["rows"][0]["key"] == seeded["first"], "this item first"
    assert {r["kind"]: r["reason"] for r in dry["rows"]} == {
        "detail": "hearing_doubt", "curiosity": "hearing_doubt",
        "agenda": "hearing_doubt", "followup": "hearing_doubt", "goal": "hearing_doubt"}
    with Store.open(db) as store:
        out = repair.apply(store, expect=dry["count"], dry=dry)
        after = _sizes(store)
        assert out["moved"] == dry["count"] == 5, out
        assert all(after[t] >= before[t] for t in before), (before, after)
        row = state(store, seeded["first"])
        assert [d["text"] for d in row["details"]] == [
            "Self-generated items beat read ones on recall."]
        assert [d["text"] for d in row["retracted_details"]] == [DETAIL_TEXT]
        assert len(row["work"]) == 1 and len(row["retracted_work"]) == 1
        assert state(store, "curiosity.names")["status"] == "archived"
        live = {k for k, _ in residents.read_live_curiosities(store)}
        assert {"curiosity.plates", "curiosity.plates-mixed"} <= live, "758 stands"
        raw = state(store, "mind.agenda")
        assert seeded["item"] not in {i["id"] for i in raw["items"]}
        assert seeded["kept"] in {i["id"] for i in raw["items"]}
        assert [i["id"] for i in raw[repair.AGENDA_ARCHIVE]] == [seeded["item"]]
        closed = {e["id"]: e.get("closed_why") for e in followups.load(store)["entries"]}
        assert closed == {"f-doubt": "hearing_doubt", "f-plain": None}
        status = {g["id"]: g["status"] for g in goals.load(store)["goals"]}
        assert status == {"g-doubt": goals.ABANDONED, "g-plain": goals.ACTIVE}
        assert repair.plan(store)["count"] == 0
    with pytest.raises(SystemExit):
        with Store.open(db) as store:
            repair.apply(store, expect=5)
    assert repair.main(["--db", str(db)]) == 0
