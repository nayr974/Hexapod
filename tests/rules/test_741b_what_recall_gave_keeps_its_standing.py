"""BRIEF 741b: what a pass got from recall keeps its standing.

`personality.md` sections 7.2 (how a row was learned) and 8 (the telling
frame's grounds; 726's two doors for a row resting on the camera alone).

THE READ (gx10-1, read-only). The boom-mic item
`curiosity.is-the-boom-mic-giving-you-trouble-agai-8f76aabd` (8309731) was
minted by the mull r334699a06c0a, whose tool calls were 8309579
recall_memory, 8309588 web_search, 8309602 web_fetch, 8309616 recall_memory,
8309650 web_fetch. The recall rows said only which arguments were given
(`arg_keys`): what they returned, and how each returned row was known, was in
the `tool_calls` table's result text alone. Among it was the thought-fact
8254670 ("The desk boom mic has been wiped down with a white cloth ..."),
whose pass rec44a9b598a6 was armed by the camera (`seen_activity.novel`
8254204, "holding a microphone"; SEV 8254241 "wipes the microphone with a
white cloth"). 738's cites named the calls, bare, so the item's guess did not
trace to the camera.

Its JOINS answer (`ask_worth.joined` 8310366, score 2) named the held line
"You grabbed the boom again, so whatever you're recording wants it closer
than you keep it." That line is
`curiosity.you-grabbed-the-boom-again-so-whatever-6aef102f`: the robot's own
IDEA (note_curiosity 7967261), minted by the scene pass ra2a3d7b0b799 armed by
SEV 7967167 "grabs the microphone arm" (observation turn 47298: "Something
just happened in the room: grabs the microphone arm"). It carried no cites,
so 726's held list read it as not the camera's.

DOUBLES ONLY: a real `Store` under tmp_path. Every arm was seen to fail on
w740 03aed2cbd except those marked PIN.
"""

from __future__ import annotations

import dataclasses
import json
import time

import pytest
from brain.mind_loop import ask_worth, inner_life
from brain.store import Store
from brain.tools import ToolContext
from brain.tools import memory as memory_tool
from brain.tools.config import ToolsConfig
from brain.tools.registry import ToolRegistry

from brain import row_keys as rk
from mind import telling, worth

NOTE = "Is the boom mic giving you trouble again, or was that just a cleaning?"
THOUGHT = "Is the mic giving you trouble again, or was taking it off the arm just a wipe down?"
FACT = ("The desk boom mic has been wiped down with a white cloth and taken off the arm "
        "and held in hand at the desk on Dec 2.")
HELD = "You grabbed the boom again, so whatever you're recording wants it closer than you keep it."
#: The same idea as a line that passes today's line-to-him gate (715 (3)):
#: the live line, 16 words, is over its word limit and would now be kept as a
#: thought and minted as no curiosity at all.
IDEA = "Does whatever you're recording want the boom closer than you keep it?"
RUN = "r741b-mull"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-741b.db") as handle:
        yield handle


def _sev(store, text: str) -> int:
    return store.append("ledger", {"source": "perception", "json": {
        "event": "sev_event", "kind": "event", "text": text}}, writer="test")


def _turn(store, text: str, source: str = "voice", role: str = "user",
          session: str = "reachy") -> int:
    return store.append("turns", {"session_id": session, "role": role, "text": text,
                                  "source": source, "speaker": "speaker_1",
                                  "run_id": None}, writer="test")


def _thought_fact(store, rows: list[str]) -> int:
    key = "fact.the-microphone-arm.state.the-desk-boom-mic-has-been-wiped-down-w-50b25ecb"
    store.set("state", key, {"json": {
        "who": "the microphone arm", "fact": FACT, "kind": "state",
        "provenance": "inferred", "standing": "thought",
        "source": {"pass": "run:rec44a9b598a6", "rows": rows}}}, writer="test")
    return int(store.get("state", key)["id"])


def _iso(at: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))


def _ctx(store, run_id=RUN, **extra):
    return ToolContext(store=store, session_id="reachy-iv", run_id=run_id, read_only=True,
                       turn_source="inner_life", pass_kind="quiet_pressure", **extra)


def _registry():
    return ToolRegistry([*memory_tool.build(dataclasses.replace(ToolsConfig.from_env({})))])


def _calls(store):
    return [r for r in store.query("ledger", where={"source": rk.TOOL_CALL_SOURCE})
            if isinstance(r.get("json"), dict) and r["json"].get("event") == rk.TOOL_CALL_EVENT]


# ------------------------------------------------------------------ (1)


@pytest.mark.asyncio
async def test_a_recall_call_row_records_the_ids_and_standings_it_returned(store):
    """(1) RED: the tool_call row carried `arg_keys` alone; which rows the
    call returned, and how each was known, was nowhere but the result text."""
    sev = _sev(store, "wipes the microphone with a white cloth")
    state_id = _thought_fact(store, [f"ledger:{sev}"])
    his = _turn(store, "The boom mic holds the microphone for meetings.")
    res = await _registry().execute("recall_memory", json.dumps(
        {"query": "boom mic microphone wiped", "kind": "any"}), _ctx(store))
    assert res.result["ok"] is True, res
    assert "_returned" not in res.result, "the model is never shown the ids"
    (row,) = [r["json"] for r in _calls(store)]
    returned = row[rk.TOOL_CALL_RETURNED]
    assert {"table": "state", "id": state_id, "standing": "thought"} in returned, returned
    assert {"table": "turns", "id": his, "standing": "told"} in returned, returned
    for ref in returned:
        assert set(ref) == {"table", "id", "standing"}, "ids and standings only"
    assert set(row) == rk.TOOL_CALL_WRITES


def test_a_page_read_records_its_members_ids_and_standings(store):
    """(1), the page read: `recall_memory(about=<page>, depth=rows)` names
    the rows of the page's members, each in its standing."""
    import asyncio

    from tests.rules.test_pages_03_the_card_its_levels_and_its_versions import written

    page = written(store)
    keys = [m["ref"] for m in page["members"] if m.get("kind") == "fact"]
    ids = {int(store.get("state", k)["id"]) for k in keys}
    assert len(ids) == 2, page["members"]
    res = asyncio.run(_registry().execute("recall_memory", json.dumps(
        {"about": "Allison", "depth": "rows"}),
        ToolContext(store=store, session_id="reachy", run_id="r741b-page")))
    assert res.result["ok"] is True and res.result.get("page"), res
    (row,) = [r["json"] for r in _calls(store) if r["json"].get("run_id") == "r741b-page"]
    returned = row[rk.TOOL_CALL_RETURNED]
    assert {(r["table"], r["id"], r["standing"]) for r in returned} >= {
        ("state", i, "told") for i in ids}, returned


# ------------------------------------------------------------------ (2)


def _recall_call(store, returned: list[dict], run_id=RUN) -> int:
    return store.append("ledger", {"source": rk.TOOL_CALL_SOURCE, "json": {
        "event": rk.TOOL_CALL_EVENT, "tool": "recall_memory", "run_id": run_id,
        rk.TOOL_CALL_RETURNED: returned}}, writer="test")


def _web_call(store, tool: str, args: dict, result: dict, run_id=RUN) -> tuple[int, int]:
    lid = store.append("ledger", {"source": rk.TOOL_CALL_SOURCE, "json": {
        "event": rk.TOOL_CALL_EVENT, "tool": tool, "family": "web", "run_id": run_id,
        rk.TOOL_CALL_RETURNED: []}}, writer="test")
    tid = store.append("tool_calls", {"run_id": run_id, "name": tool, "arguments": args,
                                      "result": result, "ms": 5}, writer="test")
    return lid, tid


def test_a_guess_on_a_thought_fact_on_a_seen_row_traces_to_the_seen_row(store):
    """(2) RED: the item cited the bare recall call, so its grounds held
    nothing seen and it was not the camera's."""
    sev = _sev(store, "wipes the microphone with a white cloth")
    state_id = _thought_fact(store, [f"ledger:{sev}"])
    other = _turn(store, "Lunch is at noon.")
    call = _recall_call(store, [{"table": "state", "id": state_id, "standing": "thought"},
                                {"table": "turns", "id": other, "standing": "told"}])
    cites = memory_tool.pass_cites(store, RUN, "quiet_pressure", note=f"{NOTE} {THOUGHT}")
    assert {"table": "state", "id": state_id, "standing": "thought", "via": call} in cites
    assert not any(c.get("table") == "turns" for c in cites), "no shared word, not cited"
    assert not any(c.get("kind") == "tool_call" and c.get("id") == call for c in cites), \
        "in place of the bare call"
    row = {"question": NOTE, "thought": THOUGHT, "origin": "live", "status": "open",
           "kind": "question", "cites": cites}
    grounds = telling.record_grounds(store, row)
    assert [g.standing for g in grounds] == [telling.SEEN], grounds
    assert grounds[0].text == "wipes the microphone with a white cloth"
    assert worth.camera_only(store, row, "curiosity.boom")


def test_a_told_row_recall_returned_on_the_point_is_his(store):
    """(2) each cited row keeps its own standing: his turn is told."""
    his = _turn(store, "I'm cleaning the boom mic today.")
    call = _recall_call(store, [{"table": "turns", "id": his, "standing": "told"}])
    cites = memory_tool.pass_cites(store, RUN, "quiet_pressure", note=NOTE)
    assert {"table": "turns", "id": his, "standing": "told", "via": call} in cites
    grounds = telling.record_grounds(store, {"question": NOTE, "cites": cites})
    assert [g.standing for g in grounds] == [telling.TOLD]


def test_a_web_cite_is_found_only_when_the_note_holds_something_from_it(store):
    """(2) RED: a web call was cited bare and was never a ground; now one
    whose logged result shares a content word with the note is `found`, and
    one that found nothing on the point is no ground."""
    url = "https://freqdeck.dev/guides/fixing-keystroke-noise-dictation-mic-setup/"
    fetch, tid = _web_call(store, "web_fetch", {"url": url}, {
        "ok": True, "text": "Fix Keystroke Noise in Your Dictation Mic Setup. FreqDeck\n\n..."})
    search, _ = _web_call(store, "web_search", {"query": "sourdough starter"}, {
        "ok": True, "text": "- Sourdough starter feeding schedule [https://bake.example/x]"})
    cites = memory_tool.pass_cites(store, RUN, "quiet_pressure", note=NOTE)
    found = [c for c in cites if c.get("standing") == "found"]
    assert found == [{"table": "ledger", "id": fetch, "kind": "tool_call",
                      "tool": "web_fetch", "standing": "found", "call": tid}], cites
    assert {"table": "ledger", "id": search, "kind": "tool_call"} in cites, "kept, bare"
    grounds = telling.record_grounds(store, {"question": NOTE, "cites": cites})
    assert [(g.standing, g.source) for g in grounds] == [(telling.FOUND, url)], grounds
    assert grounds[0].text.startswith("Fix Keystroke Noise")


@pytest.mark.asyncio
async def test_a_scene_pass_hands_its_seen_row_to_what_it_keeps(store):
    """(2) the trace's first link: a thought-fact kept by a pass the camera
    armed names that seen row in its source, and the engine hands the pass's
    seen row to its tools. RED: `ToolContext` had no `pass_seen`."""
    from brain.turn.engine import RunEngine
    from brain.turn.turns import Run, Turn

    sev = _sev(store, "wipes the microphone with a white cloth")
    engine = RunEngine.__new__(RunEngine)
    engine.store, engine.gateway = store, None
    turn = Turn(text="x", trigger="inner_life", pass_kind="scene_change", pass_seen=sev)
    run = Run(run_id="r741b-scene", session_id="reachy-iv", turn=turn, generation=0,
              started_at=time.time())
    ctx = engine._tool_context(None, run, watched=False)
    assert ctx.pass_seen == sev
    got = memory_tool.pass_source(store, "r741b-scene", seen=ctx.pass_seen)
    assert got["rows"][0] == f"ledger:{sev}"


# ------------------------------------------------------------------ (3)


def test_its_own_line_about_what_the_camera_saw_is_the_cameras(store):
    """(3) RED: the IDEA a scene pass minted carried no cites, so it was a
    held line for the JOINS door though it was the camera's; with a detail of
    its own work on his turns it still is (the line is what it saw)."""
    from mind import curiosity

    sev = _sev(store, "grabs the microphone arm")
    event = {"ledger_id": sev, "id": "sev_e85f64ef57d6", "text": "grabs the microphone arm"}
    counts = inner_life.apply_effects(
        store, [{"kind": "IDEA", "subject": IDEA, "text": f"{IDEA} | attentive_episode",
                 "best_moment": "attentive_episode"}],
        now=time.time(), event=event, run_id="r741b-scene", trigger="scene_change")
    assert counts.get("idea_new_topic") == 1, counts
    key = next(k for k, _r in curiosity.open_rows(store) if "recording-want" in k)
    row = store.get("state", key)["json"]
    assert {"table": "ledger", "id": sev, "kind": "scene"} in row["cites"], row.get("cites")
    #: Its own later work on his turns (the live row's detail) beside it.
    a = _turn(store, "The boom is for meetings at the desk.")
    row = dict(row, details=[{"text": "the boom is a desk fixture for meetings",
                              "source": f"turn {a}", "ts": time.time()}])
    store.set("state", key, {"json": row}, writer="test")
    assert worth.own_line_seen(store, row)
    held = ask_worth.held(store, skip="curiosity.is-the-boom-mic-giving-you-trouble")
    assert IDEA not in held["topics"], held["topics"]


def test_the_live_held_line_as_it_stands_is_still_held(store):
    """(3) PIN, 8310366: the live row 6aef102f was minted before any cite was
    stamped (no cites; one detail sourced "turn 40879, turn 45935, fact...").
    741b reads it as it is: nothing on it says the camera, so it is still a
    held line, and that JOINS answer would still have been given."""
    a = _turn(store, "It holds the microphone for meetings.")
    row = {"question": HELD, "topic": HELD, "why": "inner_life idea", "status": "open",
           "kind": "question", "origin": "live", "salience": 0.97,
           "details": [{"text": "the boom is a desk fixture for meetings",
                        "source": f"turn {a}, fact.ryan.state.x", "ts": time.time()}]}
    store.set("state", "curiosity.you-grabbed-the-boom-again-so-whatever-6aef102f",
              {"json": row}, writer="test")
    assert not worth.own_line_seen(store, row)
    assert HELD in ask_worth.held(store)["topics"]


def test_a_told_fact_is_cited_on_his_words_never_on_its_own_question(store):
    """(2) RED: a told fact's own question ("Is the arm-pointing while
    speaking into the mic ...") shared "mic" and "arm" with the note, so the
    fact was cited though his words ("It was going to record me singing for
    an assignment.") hold nothing of the point (the live recall 8309616)."""
    key = "fact.ryan.state.asked-is-the-arm-pointing-while-speakin-199fb322"
    store.set("state", key, {"json": {
        "who": "ryan", "kind": "state", "provenance": "stated",
        "fact": ('Asked "Is the arm-pointing while speaking into the mic him singing '
                 'again?", he said: "It was going to record me singing for an assignment."')}},
        writer="test")
    told = int(store.get("state", key)["id"])
    _recall_call(store, [{"table": "state", "id": told, "standing": "told"}])
    cites = memory_tool.pass_cites(store, RUN, "quiet_pressure", note=f"{NOTE} {THOUGHT}")
    assert not any(c.get("table") == "state" for c in cites), cites


# ------------------------------------------- planning's ruling: by the form

ARTICLE = ("Fix Keystroke Noise in Your Dictation Mic Setup. FreqDeck\n\nKeystroke noise "
           "enters a mic two ways: mechanical vibration through the desk into the mic body, "
           "and airborne clatter. A shock mount fixes the vibration path.")


def test_the_boom_mic_ask_is_the_cameras_whatever_it_searched(store):
    """Ruling (a) RED: the boom-mic item, re-read: its guess traces to the
    camera's row and its own three web reads shared "mic", "boom" and "arm"
    with it, so 726c let them clear camera-only. An ask about him is not
    answered by what it read about boom-arm noise: camera-only, 726's doors."""
    sev = _sev(store, "holding a microphone")
    state_id = _thought_fact(store, [f"ledger:{sev}"])
    _recall_call(store, [{"table": "state", "id": state_id, "standing": "thought"}])
    _web_call(store, "web_fetch", {"url": "https://freqdeck.dev/guides/x/"},
              {"ok": True, "text": ARTICLE})
    _web_call(store, "web_fetch", {"url": "https://attackshark.com/x"},
              {"ok": True, "text": "Keyboard Vibration Dampening Guide for Boom Arm Mics"})
    cites = memory_tool.pass_cites(store, RUN, "quiet_pressure", note=f"{NOTE} {THOUGHT}")
    row = {"question": NOTE, "thought": THOUGHT, "origin": "live", "status": "open",
           "kind": "question", "cites": cites}
    standings = sorted(g.standing for g in telling.record_grounds(store, row))
    assert standings == [telling.FOUND, telling.FOUND, telling.SEEN], standings
    assert worth.camera_only(store, row, "curiosity.boom")


def _tell(store, line: str, seen: str, read: str) -> dict:
    sev = _sev(store, seen)
    fetch, tid = _web_call(store, "web_fetch", {"url": "https://freqdeck.dev/guides/x/"},
                           {"ok": True, "text": read})
    return {"question": line, "origin": "live", "status": "open", "kind": "note",
            "cites": [{"table": "ledger", "id": sev, "kind": "scene"},
                      {"table": "ledger", "id": fetch, "kind": "tool_call", "tool": "web_fetch",
                       "standing": "found", "call": tid}]}


def test_a_tell_of_what_it_read_about_mic_vibration_is_not_the_cameras(store):
    """Ruling (b): a tell that states the finding (two content words or more
    shared with the logged result, one not in the seen row) is cleared."""
    row = _tell(store, "A shock mount fixes the vibration that reaches a mic through the desk",
                "holding a microphone", ARTICLE)
    assert not worth.camera_only(store, row, "curiosity.mount")


def test_a_tell_that_restates_the_sighting_is_the_cameras(store):
    """Ruling (b) RED: a tell that only restates the sighting, one word
    shared with what it read, was cleared by that one word."""
    row = _tell(store, "He wiped the mic with a white cloth",
                "wipes the microphone with a white cloth", ARTICLE)
    assert worth.camera_only(store, row, "curiosity.wiped")
