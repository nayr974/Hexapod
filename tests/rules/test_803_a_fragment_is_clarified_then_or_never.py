"""BRIEF 803: A FRAGMENT OF HIS IS CLARIFIED IN THE EXCHANGE IT WAS HEARD IN,
OR NEVER (personality.md 3.4, 6.2).

12-05 04:31:28Z the robot said "Ryan, did you ever get to the game thing from
this afternoon? The ask got cut off and I never heard the rest." -- a topic
raised from a curiosity's detail (`curiosity.finding` 6967974, 11-21 21:06Z,
source "briefing_read calendar 2026-11-21 + turn 37641") that rested on his
turn 37641, "How about". His ruling: "we should try to prevent questions about
small fragments of words, these things make sense to clarify in the immediate
moment, not days later".

* the fragment test reads how the turn ended from its own record;
* a cut-off turn mints nothing lasting at each site, while a complete turn on
  the same subject does (two different turns, one whole and one cut);
* the reply to a fragment can still ask in the moment;
* the repair's dry run equals its run and deletes nothing, this item first;
* a topic line saying "this afternoon" on a ground dated days earlier is
  refused as `wrong_day` and asked again once.

Each test failed first on 2205e6f18. Every day is derived from a row the test
seeded or the clock the check reads; no date literal.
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

SESSION = "reachy"
WRITER = "test.803"
CUT = "How about"
WHOLE = "How about we play some games on Saturday afternoon?"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


def his(store, text: str, run: str) -> int:
    return store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                                  "text": text, "run_id": run}, writer=WRITER)


def gateway(store, **row: Any) -> int:
    return store.append("ledger", {"source": "gateway", "json": dict(row)}, writer=WRITER)


def refusals(store, site: str | None = None) -> list[dict[str, Any]]:
    out = [r["json"] for r in store.query("ledger", where={"source": "route"}, order="id")
           if isinstance(r.get("json"), dict) and r["json"].get("event") == "fragment.refused"]
    return [r for r in out if site is None or r.get("site") == site]


def state(store, key: str) -> dict[str, Any]:
    got = store.get("state", key) or {}
    body = got.get("json")
    return dict(body) if isinstance(body, dict) else {}


# ------------------------------------------------------- the fragment test


DECAYED = [0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 0.3, 0.1, 0.05, 0.01, 0.0]


def test_how_a_turn_ended_is_read_from_its_own_record(store):
    """Each way a turn of his ends cut, from its own rows; a whole turn on the
    same subject, ended by silence with its words closed, is none of them."""
    from mind import fragment

    whole = his(store, WHOLE, "r-whole")
    gateway(store, event="turn_marks", run_id="r-whole", reason="final", from_partial=False,
            transcript_words=9)
    #: The REPLY's row under the same run, ended by his barge into it: no words
    #: heard on it, so it says nothing of how his turn ended.
    gateway(store, event="turn_marks", run_id="r-whole", reason="barge", transcript_words=0)
    gateway(store, event="turn_cut", run_id="r-whole", prob=DECAYED, commit_index=5,
            vad_threshold=0.5, short=[], recommits=0)
    assert fragment.ending(store, whole) == ""

    words = his(store, CUT, "r-words")
    assert fragment.ending(store, words) == fragment.MID_CLAUSE

    partial = his(store, "We should play games", "r-partial")
    gateway(store, event="turn_marks", run_id="r-partial", reason="final", from_partial=True,
            transcript_words=4)
    assert fragment.ending(store, partial) == fragment.FROM_PARTIAL

    barge = his(store, "We should play games", "r-barge")
    gateway(store, event="turn_marks", run_id="r-barge", reason="barge_in",
            transcript_words=4)
    assert fragment.ending(store, barge) == fragment.BARGE

    gone = his(store, "We should play games", "r-socket")
    gateway(store, event="turn_cut", run_id="r-socket", prob=DECAYED, commit_index=5,
            vad_threshold=0.5, short=["post"], recommits=0)
    assert fragment.ending(store, gone) == fragment.SOCKET

    voiced = his(store, "We should play games", "r-cut")
    gateway(store, event="turn_cut", run_id="r-cut",
            prob=[0.9] * 6 + [0.2, 0.7, 0.8, 0.4], commit_index=5, vad_threshold=0.5,
            short=[], recommits=0)
    assert fragment.ending(store, voiced) == fragment.TURN_CUT

    head = his(store, "We should play", "r-head")
    gateway(store, event="turn_marks", run_id="r-head", reason="final", transcript_words=3,
            first_text="We should play", second_text="We should play games this afternoon.")
    assert fragment.ending(store, head) == fragment.HEAD_ONLY

    #: The robot's own line and room speech are not his turns.
    own = store.append("turns", {"session_id": SESSION, "role": "assistant", "text": CUT,
                                 "run_id": "r-own"}, writer=WRITER)
    assert fragment.ending(store, own) == ""


@pytest.mark.parametrize("text,cut", [
    ("How about", True), ("I was", True), ("so we could...", True), ("Wait -", True),
    ("How about.", False), ("What are you thinking about?", False), ("Turn it on", False),
    ("Thank you", False), ("Yeah", False), (WHOLE, False),
])
def test_words_that_end_mid_clause(text, cut):
    from mind import fragment

    assert fragment.ends_mid_clause(text) is cut


def test_the_watchdog_close_is_on_the_turns_marks_row():
    """Contract ambiguity 4: "no field marks such a final". The commit
    watchdog's close from the latest partial is `from_partial` on the row."""
    from brain.gateway_voice.marks import build_turn_marks_row
    from brain.gateway_voice.turn_end import TurnEndpointer
    from brain.row_keys import MARKS_FROM_PARTIAL, TURN_MARKS_WRITES

    from mind import fragment

    assert fragment.FROM_PARTIAL_FIELD == MARKS_FROM_PARTIAL in TURN_MARKS_WRITES
    timers: list[Any] = []

    class Clock:
        def call_later(self, delay, fn):
            timers.append(fn)

            class H:
                def cancel(self_inner):
                    if fn in timers:
                        timers.remove(fn)
            return H()

    finals: list[tuple[str, str]] = []
    ep = TurnEndpointer(send_commit=lambda: None,
                        emit_final=lambda text, reason, rejected: finals.append((text, reason)),
                        clock=Clock())
    ep.note_partial("how about we")
    ep._finalize("silence:0.50")
    while timers:
        timers.pop(0)()
    assert finals == [("how about we", "silence:0.50")]
    assert ep.last_from_partial is True
    row = build_turn_marks_row({"final": 1.0}, session_id="s", socket_id="k",
                               now_monotonic=1.0, now_wall=time.time(), from_partial=True)
    assert row[MARKS_FROM_PARTIAL] is True
    assert build_turn_marks_row({"final": 1.0}, session_id="s", socket_id="k",
                                now_monotonic=1.0, now_wall=time.time())[MARKS_FROM_PARTIAL] \
        is False


def test_the_records_names_are_brains():
    from brain import row_keys as rk
    from mind import fragment

    assert (fragment.MARKS_EVENT, fragment.CUT_EVENT) == (rk.TURN_MARKS_EVENT,
                                                          rk.TURN_CUT_EVENT)


# --------------------------------------------- each minting site, cut and whole


def test_a_detail_on_a_cut_turn_is_not_kept_and_one_on_a_whole_turn_is(store):
    """The site that made 12-05's item: the pass after a talk wrote a DETAIL
    citing `turn 37641` ("How about"), which became a topic's work."""
    from brain.mind_loop import inner_life as il
    from brain.mind_loop import route_effects

    from mind import fragment

    cut, whole = his(store, CUT, "r1"), his(store, WHOLE, "r2")
    now = time.time()
    key = route_effects.note_curiosity(store, "does he keep the monitor off on a call",
                                       now=now, why="inner_life", rests_on="guess")
    out = il.apply_effects(store, [{
        "kind": "DETAIL", "key": key, "text": "The ask itself came through truncated.",
        "source": f"briefing_read calendar + turn {cut}"}], now=now)
    assert not state(store, key).get("details"), "nothing kept on a cut turn"
    assert out["drops"] == {"detail_on_fragment": 1}, out
    assert [(r["site"], r["turn_id"], r["ending"]) for r in refusals(store)] == [
        (fragment.SITE_DETAIL, cut, fragment.MID_CLAUSE)]
    il.apply_effects(store, [{
        "kind": "DETAIL", "key": key, "text": "He wants to play games on Saturday.",
        "source": f"turn {whole}"}], now=now + 1)
    assert [d["source"] for d in state(store, key)["details"]] == [f"turn {whole}"]


def _open_keys(store) -> set[str]:
    from mind import residents

    return {k for k, _r in residents.read_live_curiosities(store)}


def test_a_wonder_or_idea_naming_a_cut_turn_mints_nothing_and_a_whole_one_does(store):
    from brain.mind_loop import inner_life as il

    from mind import fragment

    cut, whole = his(store, CUT, "r1"), his(store, WHOLE, "r2")
    now = time.time()
    before = _open_keys(store)
    out = il.apply_effects(store, [
        {"kind": "WONDER", "text": f"He began an ask at turn {cut} and it stopped.",
         "to_him": "What game did you want to play on Saturday?", "rests": {"on": "guess"}},
        {"kind": "IDEA", "subject": "the game he began to ask about",
         "text": f"the game he began to ask about (turn {cut})", "best_moment": "any"}],
        now=now)
    assert _open_keys(store) == before, "nothing lasting on a cut turn"
    assert out["drops"] == {"wonder_on_fragment": 1, "idea_on_fragment": 1}, out
    assert {r["site"] for r in refusals(store)} == {fragment.SITE_WONDER, fragment.SITE_IDEA}
    il.apply_effects(store, [
        {"kind": "WONDER", "text": f"He asked to play games on Saturday (turn {whole}).",
         "to_him": "Which game do you want to play on Saturday?", "rests": {"on": "guess"}}],
        now=now + 1)
    assert len(_open_keys(store) - before) == 1


def _registry():
    from brain.tools import memory as memory_tool
    from brain.tools.config import ToolsConfig
    from brain.tools.registry import ToolRegistry

    return ToolRegistry([*memory_tool.build(dataclasses.replace(ToolsConfig.from_env({})))])


def test_note_curiosity_on_a_cut_turn_keeps_nothing_and_tells_the_reply_to_ask_now(store):
    """The reply to a fragment can still ask in the moment: the tool keeps
    nothing for later and says to ask him now; a whole turn's question is
    noted."""
    from brain.tools import ToolContext

    from mind import fragment

    his(store, CUT, "r-cut")
    his(store, WHOLE, "r-whole")
    before = _open_keys(store)
    res = asyncio.run(_registry().execute("note_curiosity", json.dumps(
        {"question": "What game did he want to play?"}),
        ToolContext(store=store, session_id=SESSION, run_id="r-cut")))
    assert res.result["ok"] is False and res.result["status"] == "refused", res.result
    assert "ask him what he meant now" in res.result["error"]
    assert _open_keys(store) == before
    assert [r["site"] for r in refusals(store)] == [fragment.SITE_NOTE_CURIOSITY]
    res = asyncio.run(_registry().execute("note_curiosity", json.dumps(
        {"question": "Which game does he want to play on Saturday?", "rests_on": "guess"}),
        ToolContext(store=store, session_id=SESSION, run_id="r-whole")))
    assert res.result["ok"] is True, res.result
    assert len(_open_keys(store) - before) == 1


def _moment(store, text: str, at: float) -> str:
    from mind import residents

    return f"m{residents.admit_moment(store, text, now=at, source='inner_life')}"


def test_a_loom_arm_on_a_cut_turn_is_refused_and_counted_and_a_whole_one_arms(store):
    from brain.row_keys import HIS_TURN_SOURCES

    from mind import fragment, loom, residents

    cut = his(store, CUT, "r1")
    at = time.time()
    beat = _moment(store, "I kept wondering what game he meant.", at - 120)
    residents.admit_moment(store, "settled into a doze (self-doze:doze)", now=at - 90,
                           source="rest")
    pass_ = loom.prepare(store, at + 1, session_id=SESSION, his_sources=HIS_TURN_SOURCES)
    out = loom.apply(store, at + 1, {
        "realization": "He wants to play a game with me on the weekend.",
        residents.TO_HIM_FIELD: "Do you want to play a game on the weekend?",
        "beat_ids": [f"t{cut}", beat], "watch_terms": ["game"]}, pass_)
    assert out["armed"] is None and out["why"] == residents.WHY_FRAGMENT, out
    assert [r["site"] for r in refusals(store)] == [loom.LOOM.name]
    assert fragment.SITE_ARM == loom.LOOM.name
    whole = his(store, WHOLE, "r2")
    pass_ = loom.prepare(store, at + 2, session_id=SESSION, his_sources=HIS_TURN_SOURCES)
    out = loom.apply(store, at + 2, {
        "realization": "He wants to play a game with me on the weekend.",
        residents.TO_HIM_FIELD: "Do you want to play a game on the weekend?",
        "beat_ids": [f"t{whole}", beat], "watch_terms": ["game"]}, pass_)
    assert out["armed"], out


def test_a_preoccupation_on_a_cut_turn_is_refused_and_a_whole_one_is_not(store):
    from mind import fragment, preoccupation, residents

    cut, whole = his(store, CUT, "r1"), his(store, WHOLE, "r2")
    at = time.time()
    beat = _moment(store, "The game he meant keeps coming back to me.", at - 120)
    pass_ = preoccupation.prepare(store, at)
    out = preoccupation.apply(store, at, {
        "concern": "Whether he still wants to play the game he asked about.",
        "beat_ids": [f"t{cut}", beat], "watch_terms": ["game"]}, pass_)
    assert out["why"] == residents.WHY_FRAGMENT, out
    assert [r["site"] for r in refusals(store)] == [fragment.SITE_PREOCCUPATION]
    out = preoccupation.apply(store, at + 1, {
        "concern": "Whether he still wants to play the game he asked about.",
        "beat_ids": [f"t{whole}", beat], "watch_terms": ["game"]}, pass_)
    assert out.get("why") != residents.WHY_FRAGMENT, out
    assert len(refusals(store)) == 1


def test_a_follow_up_on_a_cut_turn_is_refused_and_one_on_a_whole_turn_kept(store):
    from mind.common import DEFAULT_TZ

    from mind import followups, fragment

    cut, whole = his(store, CUT, "r1"), his(store, WHOLE, "r2")
    payload = {"followups": [
        {"about": "the games he asked about", "ask": "Did the games happen?",
         "turns": [cut]},
        {"about": "the games on Saturday", "ask": "Did you play games on Saturday?",
         "turns": [whole]}]}
    now = time.time()
    day = dt.datetime.fromtimestamp(now, ZoneInfo(DEFAULT_TZ)).date().isoformat()
    kept, refused = followups.accept(store, payload, session=SESSION, now=now,
                                     day=day, shown=[cut, whole])
    assert [e["cites"] for e in kept] == [[whole]]
    assert len(refused) == 1 and refused[0]["why"].startswith(followups.REFUSED_FRAGMENT)
    assert [r["site"] for r in refusals(store)] == [fragment.SITE_FOLLOWUP]


def test_what_he_owes_on_a_cut_turn_is_not_carried_past_the_talk(store):
    from brain.social import thread_note

    from mind import followups, fragment

    cut, whole = his(store, CUT, "r1"), his(store, WHOLE, "r2")
    out = thread_note.end_talk(store, {"open": [
        {"kind": "owed_by_him", "cite": cut, "what": "what he began to ask"},
        {"kind": "owed_by_him", "cite": whole, "what": "the games on Saturday"}]})
    assert out["followups"] == 1, out
    assert [e["cites"] for e in followups.load(store)["entries"]] == [[whole]]
    assert [r["site"] for r in refusals(store)] == [fragment.SITE_THREAD_NOTE]


def test_an_agenda_item_on_a_cut_turn_is_not_added_and_one_on_a_whole_turn_is(store):
    from mind import agenda, fragment

    cut, whole = his(store, CUT, "r1"), his(store, WHOLE, "r2")
    other = his(store, "The weather is nice for a hike.", "r3")

    class Writer:
        def __init__(self, ref: int) -> None:
            self.ref = ref

        def agenda_items(self, store, *, now, tz):
            return [agenda.Item(subject=f"games and the hike {self.ref}", origin="connect",
                                why=f"event t{self.ref} met t{other}: games and a hike")]

    now = time.time()
    row = agenda.collect(store, now=now, writers=[Writer(cut)])
    assert row["added"] == 0, row
    held = agenda.load(store, now=now)
    assert not held["items"] and len(held[agenda.FRAGMENT_REFUSED_KEY]) == 1, held
    agenda.collect(store, now=now + 1, writers=[Writer(cut)])
    assert len(refusals(store, fragment.SITE_AGENDA)) == 1, "one row while it stays refused"
    row = agenda.collect(store, now=now + 2, writers=[Writer(whole)])
    assert row["added"] == 1, row
    assert agenda.load(store, now=now + 2)[agenda.FRAGMENT_REFUSED_KEY] == []


def test_a_goal_citing_a_cut_turn_is_refused_and_one_citing_a_whole_turn_mints(store):
    from mind.common import DEFAULT_TZ, epoch

    from mind import goals

    cut, whole = his(store, CUT, "r1"), his(store, WHOLE, "r2")
    ts = store.query("turns", where={"id": whole}, limit=1)[0]["ts"]
    #: The note's day (04:00 to 04:00 local), as `goals.his_turns` selects it;
    #: the calendar date differs from it between local midnight and 04:00.
    from mind.daynotes import NOTE_DAY_START_HOUR
    day = (dt.datetime.fromtimestamp(epoch(ts), ZoneInfo(DEFAULT_TZ))
           - dt.timedelta(hours=NOTE_DAY_START_HOUR)).date()
    sources = goals.mint_sources(store, day, session=SESSION)
    assert sources[f"t{cut}"][goals.FRAGMENT_FIELD] == "mid_clause"
    assert not sources[f"t{whole}"][goals.FRAGMENT_FIELD]
    state_ = goals.load(store)
    counts = {"minted": 0, "meta_refused": 0, "refused": 0, "matched": 0,
              "workings_refused": 0, "new_over_cap": 0, "artefact_refused": 0}
    refused: list[dict[str, Any]] = []
    goals._take_new(state_, [
        {"title": "Find out which game he meant", "motivation": "he began to ask",
         "next_step": "look up board games for two", "cites": [f"t{cut}"]},
        {"title": "Learn a two player board game for Saturday",
         "motivation": "he asked to play games", "next_step": "read the rules of chess",
         "cites": [f"t{whole}"]}], sources, allowed=5, counts=counts, refused=refused,
        now=epoch(ts))
    assert [r["why"] for r in refused] == [goals.REFUSED_FRAGMENT]
    assert counts["minted"] == 1, counts


# ------------------------------------------------------------- the repair


REPO = pathlib.Path(__file__).resolve().parents[2]


def _tool():
    path = REPO / "tools" / "repair_803_fragments.py"
    spec = importlib.util.spec_from_file_location("repair_803_fragments", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed_held(store) -> dict[str, Any]:
    from mind.common import write_state

    from mind import agenda, followups, goals, topics

    repair = _tool()

    cut, whole = his(store, CUT, "r1"), his(store, WHOLE, "r2")
    now = time.time()
    #: This item: a topic whose detail rested on the cut turn, worked twice.
    first = repair.FIRST_KEY
    store.set("state", first, {"json": {
        "question": "Does he keep the monitor off while he's on a call?", "status": "open",
        "kind": "question", "origin": "live", "salience": 0.4,
        "details": [{"text": "The ask itself came through truncated.",
                     "source": f"briefing_read calendar + turn {cut}", "ts": now - 50},
                    {"text": "The screen is dark while he is seated at it.",
                     "source": "room model", "ts": now - 40}],
        topics.WORK_FIELD: [{"kind": "detail", "pass": "a", "ts": round(now - 50, 3),
                             "text": "The ask itself came through truncated."},
                            {"kind": "detail", "pass": "b", "ts": round(now - 40, 3),
                             "text": "The screen is dark."}]}}, writer=WRITER)
    #: A question that cites the cut turn itself, and one that cites the whole.
    for name, ref in (("curiosity.which-game-cut", cut), ("curiosity.which-game-whole", whole)):
        store.set("state", name, {"json": {
            "question": "Which game?", "status": "open", "kind": "question",
            "origin": "live", "salience": 0.4,
            "cites": [{"table": "turns", "id": ref}]}}, writer=WRITER)
    item = agenda.Item(subject=first, origin="topic", store_key=first, family=first)
    state_ = agenda.load(store, now=now)
    agenda.add(state_, item, now=now)
    agenda.save(store, state_)
    fstate = followups.load(store)
    for ident, ref in (("f-cut", cut), ("f-whole", whole)):
        fstate["entries"].append({"id": ident, "kind": "talk", "about": "games",
                                  "cites": [ref], "due_at": now, "told_at": None})
    followups.save(store, fstate)
    gstate = goals.load(store)
    gstate["goals"] = [{"id": "g-cut", "title": "Which game", "status": goals.ACTIVE,
                        "origin": "pass", goals.CITES_FIELD: [f"t{cut}"]},
                       {"id": "g-whole", "title": "Games on Saturday",
                        "status": goals.ACTIVE, "origin": "pass",
                        goals.CITES_FIELD: [f"t{whole}"]}]
    write_state(store, goals.STATE, gstate, writer=WRITER)
    return {"cut": cut, "whole": whole, "first": first, "item": item.ident()}


def _sizes(store) -> dict[str, int]:
    return {t: store.read_sql(f"SELECT count(*) FROM {t}")[0][0]
            for t in ("state", "ledger", "turns")}


def test_the_repairs_dry_run_equals_its_run_deletes_nothing_and_takes_this_item_first(
        tmp_path):
    from mind import agenda, followups, goals, residents

    repair = _tool()

    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        seeded = _seed_held(store)
    with Store.open_read_only(db) as ro:
        dry = repair.plan(ro)
        before = _sizes(ro)
    assert dry["counts"] == [1, 1, 1, 1, 1], dry
    assert dry["rows"][0]["key"] == seeded["first"], "this item first"
    with Store.open(db) as store:
        out = repair.apply(store, expect=dry["count"], dry=dry)
        after = _sizes(store)
        assert out["moved"] == dry["count"] == 5, out
        #: Nothing deleted: every table holds at least what it held.
        assert all(after[t] >= before[t] for t in before), (before, after)
        row = state(store, seeded["first"])
        assert [d["source"] for d in row["details"]] == ["room model"]
        assert [d["source"] for d in row["retracted_details"]] == [
            f"briefing_read calendar + turn {seeded['cut']}"]
        assert len(row["work"]) == 1 and len(row["retracted_work"]) == 1
        assert state(store, "curiosity.which-game-cut")["status"] == "archived"
        assert "curiosity.which-game-whole" in {k for k, _ in
                                                residents.read_live_curiosities(store)}
        raw = state(store, "mind.agenda")
        assert seeded["item"] not in {i["id"] for i in raw["items"]}
        assert [i["id"] for i in raw[repair.AGENDA_ARCHIVE]] == [seeded["item"]]
        assert agenda.load(store) is not None
        closed = {e["id"]: e.get("closed_why") for e in followups.load(store)["entries"]}
        assert closed == {"f-cut": "fragment", "f-whole": None}
        status = {g["id"]: g["status"] for g in goals.load(store)["goals"]}
        assert status == {"g-cut": goals.ABANDONED, "g-whole": goals.ACTIVE}
        #: A second run offers nothing.
        assert repair.plan(store)["count"] == 0
    with pytest.raises(SystemExit):
        with Store.open(db) as store:
            repair.apply(store, expect=5)


def test_a_held_item_left_out_by_except_is_listed_counted_out_and_untouched(tmp_path):
    """Planning 12-05: an item that may be a cut request of his (not a stray
    fragment) is left out by `--except` until he answers; the count, and so
    `--expect`, is taken without it, and its row is not touched."""
    from mind import goals

    repair = _tool()
    db = tmp_path / "hexapod.db"
    with Store.open(db) as store:
        _seed_held(store)
    with Store.open_read_only(db) as ro:
        dry = repair.plan(ro, leave=("g-cut",))
    assert dry["count"] == 4 and dry["counts"] == [1, 1, 1, 1, 0], dry
    assert [r["id"] for r in dry["left_out"]] == ["g-cut"]
    with Store.open(db) as store:
        out = repair.apply(store, expect=4, dry=dry, leave=("g-cut",))
        assert out["moved"] == 4, out
        status = {g["id"]: g["status"] for g in goals.load(store)["goals"]}
        assert status["g-cut"] == goals.ACTIVE, status
    assert repair.main(["--db", str(db), "--except", "g-cut"]) == 0


# ------------------------------------------------ (3) wrong_day on every line


def test_a_topic_line_saying_this_afternoon_on_a_ground_days_old_is_wrong_day():
    from brain.social import l4
    from mind.common import DEFAULT_TZ

    now = time.time()
    had = dt.datetime.fromtimestamp(now - 13 * 86400.0, ZoneInfo(DEFAULT_TZ)).date()
    line = ("Ryan, did you ever get to the game thing from this afternoon? "
            "The ask got cut off and I never heard the rest.")
    note = l4.dated_note([had.isoformat()])
    assert l4.wrong_day(line, [], note, now=now, past_only=True) == l4.UNSPEAKABLE_WRONG_DAY
    today = dt.datetime.fromtimestamp(now, ZoneInfo(DEFAULT_TZ)).date()
    assert l4.wrong_day(line, [], l4.dated_note([today.isoformat()]), now=now,
                        past_only=True) == ""
    #: A day word about now, or one ahead, is not held to a ground's stamp.
    assert l4.wrong_day("Any plans for this afternoon?", [], note, now=now,
                        past_only=True) == ""
    assert l4.wrong_day("Is the game still on tomorrow?", [], note, now=now,
                        past_only=True) == ""


class _Engine:
    """The engine's `submit`, with the remark hold's check at the run's
    terminal (`gates.precheck_hold` then `RemarkHold.check`): the run is
    SILENT with its words when the check refuses them, else FINAL."""

    def __init__(self, store: Any, said: list[str]) -> None:
        self.store, self.said = store, list(said)
        self.turns: list[Any] = []

    async def submit(self, turn: Any):
        from brain.social import l4
        from brain.turn.states import Admission

        self.turns.append(turn)
        said = self.said.pop(0)
        run_id = f"r803-{len(self.turns)}"

        def finish() -> None:
            l4.precheck_run(run_id, said)
            refused = l4.check_run(run_id, said)
            for one in ("PENDING", "SILENT" if refused else "FINAL"):
                self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                           "state": one}, writer="brain.turn.engine")
            self.store.append("turns", {"session_id": SESSION, "turn_seq": len(self.turns),
                                        "role": "assistant", "text": said,
                                        "run_id": run_id}, writer="brain.turn.engine")

        asyncio.get_running_loop().call_later(0.05, finish)
        return run_id, Admission.RUN_NOW


def test_a_topic_line_on_the_wrong_day_is_asked_again_once_and_the_good_one_said(store):
    """12-05's line, raised on a topic whose ground was had 13 days before:
    refused `wrong_day` (RED: a topic's line carried no grounds to the day
    check), asked once more with the reason, and the second line said."""
    from brain.social import l4
    from mind.common import DEFAULT_TZ

    now = time.time()
    had = dt.datetime.fromtimestamp(now - 13 * 86400.0, ZoneInfo(DEFAULT_TZ)).date()
    bad = ("Ryan, did you ever get to the game thing from this afternoon? "
           "The ask got cut off and I never heard the rest.")
    good = "I have been turning over the question of the dark monitor."
    engine = _Engine(store, [bad, good])
    out = asyncio.run(l4.words(
        engine, store, enabled=True, rest_factor=1.0, asleep=False, hold=None,
        tts_ok=lambda: True, session_id=SESSION, who="id:Ryan", why="act",
        subject="curiosity.does-he-keep-the-monitor-off", origin="topic",
        item_why="", grounds=["my guess, not confirmed: the screen is dark while he sits"],
        ground_days=[had.isoformat()], now=now))
    assert len(engine.turns) == 2, "asked again, once"
    assert l4.RETRY_WORDS[l4.UNSPEAKABLE_WRONG_DAY] in engine.turns[1].system_context
    assert out["outcome"] == "spoken" and out["text"] == good, out
