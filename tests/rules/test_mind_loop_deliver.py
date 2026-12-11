"""Delivery against `docs/rules/mind-inner-voice.md` section 5.

Task 14 Part C: "delivery reconciliation with a fake clock and a stub gateway;
one end-to-end proposal delivered through the real `RunEngine` with a scripted
gateway". Both are here. The store is a real SQLite file in `tmp_path`, the
gateway is `ScriptedGateway` (the same double `tests/rules/test_run_engine.py`
uses), the engine's clock is `ManualClock`, and the loop's own clock is a
number this file chooses.

Nothing reaches the robot: the proposer runs on `reachy-iv`, `Hub.broadcast` is
session-scoped, and there is no hub here at all -- the sink is a list.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.gateway import TextDelta
from brain.mind_loop import deliver, residents
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.tools.registry import Tool, ToolRegistry
from brain.turn import Admission, ManualClock, RunEngine, RunState, Turn
from mind.common import read_state, write_state

pytestmark = pytest.mark.asyncio

NOW = 1_788_000_000.0


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as s:
        yield s


class ScriptedGateway:
    """`stream_turn` yields the deltas given for each successive request.

    A `None` reply parks the stream forever, which is how a test keeps a run
    ACTIVE while it submits the next one (the busy-drop cases).
    """

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list[object] = []

    def stream_turn(self, req):
        self.requests.append(req)
        reply = self.replies.pop(0) if self.replies else ""
        return self._run(reply)

    async def _run(self, reply):
        if reply is None:
            await asyncio.Event().wait()
        if reply:
            yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def make_engine(store, gateway, sink=None, **kw):
    # TASK 48 PART B: the route is off here -- a delivery colliding with an
    # active run is not a continuation of it, and these tests hold the drop.
    kw.setdefault("merge_window_s", 0.0)
    return RunEngine(
        store=store,
        gateway=gateway,
        broadcast=sink if sink is not None else (lambda s, f: None),
        clock=ManualClock(1000.0),
        **kw,
    )


def make_loop(store, engine, clock=lambda: NOW, asleep=None, **kw):
    return MindLoop(
        store=store,
        gateway=None,
        engine=engine,
        config=MindConfig(enabled=True, **kw),
        clock=clock,
        #: TASK 171's FOLLOW-UP: `None` is AWAKE, which is what every test
        #: above this line wants and what the brain did before the door.
        asleep=asleep,
    )


def spool(store, shape="comment", *, now=NOW, text="ask him about the plant", obs="something"):
    return deliver.spool(
        store, now=now, shape=shape, proposal_text=text, observation=obs, run_id="rprev"
    )


# --------------------------------------------------------------------------
# 1. the parser (5.4, `ivp:141-177`)
# --------------------------------------------------------------------------


PARSE_CASES = [
    ("a bare proposal", "PROPOSE: say hello", "", "say hello", ""),
    ("a tagged proposal", "PROPOSE[ask]: what happened", "", "what happened", "ask"),
    ("reasoning before the marker", "I think so.\nPROPOSE: hi", "I think so.", "hi", ""),
    ("the LAST marker wins", "PROPOSE: first\nPROPOSE: second", "PROPOSE: first", "second", ""),
    ("STAY_SILENT is not a proposal", "PROPOSE: STAY_SILENT", "", "", ""),
    ("HEARTBEAT_OK is not a proposal", "PROPOSE: HEARTBEAT_OK", "", "", ""),
    ("no marker at all", "just thinking", "just thinking", "", ""),
    # `ivp:212-216`: "a malformed tag still MATCHES and the payload is KEPT".
    ("a malformed tag keeps the payload", "PROPOSE[Share Thought]: hi", "", "hi", "share thought"),
]


@pytest.mark.parametrize("name,raw,reasoning,proposal,tag", PARSE_CASES,
                         ids=[c[0] for c in PARSE_CASES])
def test_parse_output(name, raw, reasoning, proposal, tag):
    got_reasoning, _effects, got_proposal, got_tag = deliver.parse_output(raw)
    assert (got_reasoning, got_proposal, got_tag) == (reasoning, proposal, tag)


def test_self_effects_are_taken_from_the_whole_output():
    """`ivp:146-147` (m6): "a GOAL/NOTE/REFLECT/REMEMBER line emitted AFTER the
    proposal is still honored"."""
    _r, effects, proposal, _t = deliver.parse_output(
        "NOTE the light came back\nPROPOSE: mention it\nREMEMBER he likes it dim\nGOAL g1 done"
    )
    assert proposal == "mention it"
    assert [e["kind"] for e in effects] == ["NOTE", "REMEMBER", "GOAL"]
    assert effects[2] == {"kind": "GOAL", "id": "g1", "op": "done"}


def test_a_malformed_goal_line_is_dropped_not_half_applied():
    """`ivp:180-188`: `GOAL <id> done` only, "the engine applies a well-formed
    intent or nothing -- never half"."""
    _r, effects, _p, _t = deliver.parse_output("GOAL g1\nGOAL g2 maybe\nGOAL g3 done")
    assert effects == [{"kind": "GOAL", "id": "g3", "op": "done"}]


def test_the_anti_silent_drop_tripwire_logs(caplog):
    """`ivp:173-176`: "the house's thrice-repeated silent-parser-drop failure"."""
    with caplog.at_level("WARNING"):
        deliver.parse_output("PROPOSE ask him about it")
    assert any("PROPOSE-like line did not parse" in r.message for r in caplog.records)


# --------------------------------------------------------------------------
# 2. shapes and rows (5.4, `ivp:41-53`, `211-233`)
# --------------------------------------------------------------------------


def test_the_row_table_is_verbatim():
    """`ivp:41-49`."""
    assert deliver.ROWS["moment"]["ttl_s"] == 45.0
    assert deliver.ROWS["reflective"]["ttl_s"] == 1800.0
    assert deliver.ROWS["reflective"]["retag_ttl_s"] == 600.0
    assert deliver.ROWS["reflective"]["dedup_lookback_s"] == 120.0
    assert deliver.ROWS["ritual"]["ttl_s"] == 900.0
    assert deliver.ROW_PRIORITY == ("ritual", "reflective", "moment")
    assert deliver.RESPOOL_MAX_DECLINES == 2
    assert deliver.ROW_OF == {
        "comment": "moment", "play": "moment", "do": "moment",
        "share-thought": "reflective", "ask": "reflective", "ritual-beat": "ritual",
    }


SHAPE_CASES = [
    ("no tag keeps the hint", "", "comment", False, ("comment", False)),
    ("a legal retag is taken", "ask", "comment", False, ("ask", True)),
    ("play <-> comment stays on the moment row", "play", "comment", False, ("play", False)),
    ("share-thought from play prices at the retag TTL", "share-thought", "play", False,
     ("share-thought", True)),
    ("an unknown tag falls back to the hint", "shout", "comment", False, ("comment", False)),
    ("`do` is hint-only", "do", "comment", False, ("comment", False)),
    ("`ritual-beat` is hint-only", "ritual-beat", "comment", False, ("comment", False)),
    ("ritual is locked from outside", "ask", "comment", True, ("ritual-beat", False)),
    ("a bad hint falls back to comment", "", "nonsense", False, ("comment", False)),
]


@pytest.mark.parametrize("name,tag,hint,ritual,expected", SHAPE_CASES,
                         ids=[c[0] for c in SHAPE_CASES])
def test_shape_resolution(name, tag, hint, ritual, expected):
    """`ivp:211-233`: "a rejected retag is FORCED BACK to the hint and spooled
    anyway -- never dropped"."""
    assert deliver.resolve_shape(tag, hint, is_ritual=ritual) == expected


def test_one_slot_per_row(store):
    """`ivp:339-341`: "the freshest proposal of a row owns its one slot"."""
    first = spool(store, "comment", text="one")
    second = spool(store, "play", text="two", now=NOW + 1)
    got = deliver.read_spool(store, NOW + 1)
    assert set(got) == {"moment"}
    assert got["moment"]["proposal_text"] == "two"
    assert got["moment"]["id"] == second["id"] != first["id"]


def test_the_three_rows_coexist(store):
    spool(store, "comment")
    spool(store, "ask")
    spool(store, "ritual-beat")
    assert set(deliver.read_spool(store, NOW)) == {"moment", "reflective", "ritual"}


TTL_CASES = [("comment", 45.0), ("play", 45.0), ("ask", 1800.0), ("ritual-beat", 900.0)]


@pytest.mark.parametrize("shape,ttl", TTL_CASES)
def test_a_proposal_dies_at_its_rows_ttl(store, shape, ttl):
    record = spool(store, shape)
    assert record["expires_at"] == NOW + ttl
    assert deliver.read_spool(store, NOW + ttl - 1)
    assert deliver.read_spool(store, NOW + ttl) == {}


def test_a_moment_to_reflective_retag_prices_at_the_reduced_ttl(store):
    """`ivp:353`: "a moment→reflective retag prices at 600 s"."""
    record = deliver.spool(
        store, now=NOW, shape="ask", proposal_text="t", observation="o",
        run_id="r", retagged=True,
    )
    assert record["expires_at"] == NOW + 600.0


# --------------------------------------------------------------------------
# 3. referents and supersession (`ivp:124-133`, `258-273`)
# --------------------------------------------------------------------------


def test_the_referent_carries_tokens_and_family_tags():
    got = deliver.referent("the record stopped", "put the album back on")
    assert "music" in got["families"]
    assert "the" not in got["tokens"] and "album" in got["tokens"]


def test_a_family_overlap_supersedes():
    """`ivp:124-125` (plan M1): the family tag is "the load-bearing dedup
    signal for the music/HA case"."""
    record = {"referent": deliver.referent("the music stopped", "put it back on")}
    assert deliver.is_superseded(record, [{"name": "roon_play", "args": '{"album":"x"}'}])
    assert not deliver.is_superseded(record, [{"name": "camera_look", "args": "{}"}])


def test_two_shared_tokens_supersede():
    """`ivp:270`: "named the same specific thing (e.g. a song)"."""
    record = {"referent": deliver.referent("", "ask about the blue chipped mug")}
    assert deliver.is_superseded(record, [{"name": "x", "args": "chipped blue"}])
    assert not deliver.is_superseded(record, [{"name": "x", "args": "chipped"}])


def test_a_superseded_proposal_is_cleared_at_pick(store):
    spool(store, "comment", text="put the music back on", obs="the record stopped")
    store.append(
        "tool_calls",
        {"run_id": "r1", "name": "roon_play", "arguments": {"album": "x"}, "result": {}},
        writer="test",
    )
    assert deliver.pick(store, NOW) is None
    assert deliver.read_spool(store, NOW) == {}


# --------------------------------------------------------------------------
# 4. the pick (`ivp:453-479`)
# --------------------------------------------------------------------------


def test_the_pick_order_is_ritual_then_reflective_then_moment(store):
    spool(store, "comment", text="moment one")
    spool(store, "ask", text="reflective one")
    spool(store, "ritual-beat", text="ritual one")
    assert deliver.pick(store, NOW)["row"] == "ritual"
    deliver.clear(store, "ritual")
    assert deliver.pick(store, NOW)["row"] == "reflective"
    deliver.clear(store, "reflective")
    assert deliver.pick(store, NOW)["row"] == "moment"


def test_a_blocked_reflection_stays_pending_and_does_not_block_a_moment(store):
    """`ivp:453-464`, spec s4.4."""
    spool(store, "ask", text="a reflection")
    spool(store, "comment", text="a remark")
    picked = deliver.pick(store, NOW, reflective_open=False)
    assert picked["row"] == "moment"
    assert "reflective" in deliver.read_spool(store, NOW)


def test_the_render_block_and_directive_are_the_rules_texts(store):
    spool(store, "ask", text="what happened to the plant", obs="the sill is bare")
    picked = deliver.pick(store, NOW)
    assert picked["block"] == (
        "## An impulse surfaced (yours — decide whether it still fits)\n"
        "what happened to the plant\n(it came from: the sill is bare)"
    )
    assert picked["directive"] == deliver.DIRECTIVES["ask"]
    assert picked["shape"] == "ask"


def test_the_reflective_open_predicate_is_120_s_of_silence(store):
    """`ivp:373-375`: "A voice turn that BREAKS a long silence is exactly the
    natural opening; a mid-thread turn is not"."""
    assert residents.reflective_open(store, "reachy", NOW) is True  # nothing said yet
    store.append(
        "turns", {"session_id": "reachy", "role": "user", "text": "hi"}, writer="test"
    )
    row = store.query("turns", order="id desc", limit=1)[0]
    at = row["ts"]
    from mind.common import epoch

    said = epoch(at)
    assert residents.reflective_open(store, "reachy", said + 60.0) is False
    assert residents.reflective_open(store, "reachy", said + 121.0) is True


# --------------------------------------------------------------------------
# 5. consume and respool (`ivp:482-503`) -- the reconciliation rule
# --------------------------------------------------------------------------


RESPOOL_CASES = [
    ("a spoken moment is consumed", "moment", True, "consumed", False),
    ("a declined moment is consumed", "moment", False, "consumed", False),
    ("a spoken reflection is consumed", "reflective", True, "consumed", False),
    ("a declined reflection is respooled", "reflective", False, "respooled(1)", True),
    ("a spoken ritual is consumed", "ritual", True, "consumed", False),
    ("a declined ritual is consumed", "ritual", False, "consumed", False),
]


@pytest.mark.parametrize("name,row,spoke,outcome,survives", RESPOOL_CASES,
                         ids=[c[0] for c in RESPOOL_CASES])
def test_respool_or_consume(store, name, row, spoke, outcome, survives):
    shape = {"moment": "comment", "reflective": "ask", "ritual": "ritual-beat"}[row]
    spool(store, shape)
    assert deliver.respool_or_consume(store, row, spoke=spoke) == outcome
    assert (row in deliver.read_spool(store, NOW)) is survives


def test_a_reflection_survives_two_silent_declines_then_dies(store):
    """`ivp:484-486`: "one mid-thread 'doesn't fit' can't destroy a 30-min
    reflection one-shot" -- capped at `RESPOOL_MAX_DECLINES`."""
    spool(store, "ask")
    assert deliver.respool_or_consume(store, "reflective", spoke=False) == "respooled(1)"
    assert deliver.read_spool(store, NOW)["reflective"]["declines"] == 1
    assert deliver.respool_or_consume(store, "reflective", spoke=False) == "declined-out"
    assert deliver.read_spool(store, NOW) == {}


def test_a_respool_keeps_the_original_expiry(store):
    """`ivp:503`: "keep original expires_at_ms -- TTL still bounds it"."""
    record = spool(store, "ask")
    deliver.respool_or_consume(store, "reflective", spoke=False)
    assert deliver.read_spool(store, NOW)["reflective"]["expires_at"] == record["expires_at"]


# --------------------------------------------------------------------------
# 6. the idle push (5.5)
# --------------------------------------------------------------------------


def test_a_ritual_pushes_at_once(store):
    spool(store, "ritual-beat")
    due, why = residents.idle_push_due(
        store, NOW, rows=deliver.read_spool(store, NOW), session_id="reachy"
    )
    assert due and why == "ritual pushes at once"


def test_a_moment_waits_for_a_25_s_lull(store):
    """`IV:78`, `IV:1347-1352`: `IDLE_DELIVER_AFTER_S`."""
    store.append("turns", {"session_id": "reachy", "role": "user", "text": "hi"}, writer="test")
    from mind.common import epoch

    said = epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
    spool(store, "comment")
    rows = deliver.read_spool(store, NOW)
    assert residents.idle_push_due(store, said + 10.0, rows=rows, session_id="reachy") == (
        False, "mid-conversation"
    )
    assert residents.idle_push_due(store, said + 26.0, rows=rows, session_id="reachy") == (
        True, "lull"
    )


def test_the_push_cooldown_is_30_s(store):
    """`IV:79`: `IDLE_DELIVER_COOLDOWN_S`."""
    spool(store, "comment")
    rows = deliver.read_spool(store, NOW)
    residents.record_push(store, NOW, rows)
    assert residents.idle_push_due(store, NOW + 5.0, rows=rows, session_id="reachy") == (
        False, "push cooldown"
    )


def test_the_storm_guard_is_one_push_per_signature_per_300_s(store):
    """`IV:1360-1365`, observed live 2026-07-02: "24 wasted deliver turns/hr on
    ONE stuck ask"."""
    spool(store, "ask")
    rows = deliver.read_spool(store, NOW)
    residents.record_push(store, NOW, rows)
    due, why = residents.idle_push_due(
        store, NOW + 60.0, rows=rows, session_id="reachy"
    )
    assert not due and why == "storm guard: same spool signature"
    assert residents.idle_push_due(
        store, NOW + residents.IDLE_STORM_GUARD_S + 1, rows=rows, session_id="reachy"
    )[0]


def test_an_empty_spool_never_pushes(store):
    assert residents.idle_push_due(store, NOW, rows={}, session_id="reachy") == (
        False, "spool empty"
    )


# --------------------------------------------------------------------------
# 7. the two turns, through the REAL RunEngine
# --------------------------------------------------------------------------


def echo_tool(read_only: bool) -> Tool:
    async def run(arguments, ctx):
        return {"ok": True}

    return Tool(
        name="look" if read_only else "play_music",
        description="d",
        parameters={"type": "object", "properties": {}},
        executor=run,
        family="camera" if read_only else "music",
        read_only=read_only,
    )


def test_the_proposer_turn_carries_the_frame_the_directive_and_read_only(store):
    """5.3's message layout, and the one engine hook (D3b, D3c, D3d)."""
    store.append(
        "turns", {"session_id": "reachy", "role": "assistant", "text": "I put it back on"},
        writer="test",
    )
    turn = deliver.proposer_turn(store, now=NOW, observation="[inner-voice] something stirred")
    assert turn.trigger == "iv_proposal" and turn.session_id == "reachy-iv"
    assert turn.priority == 40  # `engine.py:49-50`, contract 5.2
    assert turn.read_only is True
    assert turn.text == "[inner-voice] something stirred"
    assert deliver.IV_PROPOSER_FRAME in turn.system_context
    assert deliver.WAKE_TOOL_DIRECTIVE in turn.system_context
    assert deliver.GROUNDING_HEADER in turn.system_context
    #: BRIEF 957: its own line is something it SAID.
    assert "you said (out loud): I put it back on" in turn.system_context


def test_the_delivery_turn_is_priority_15_on_the_voice_session(store):
    spool(store, "comment")
    turn = deliver.deliver_turn(deliver.pick(store, NOW))
    assert turn.trigger == "iv_proposal_deliver" and turn.session_id == "reachy"
    assert turn.priority == 15
    assert turn.read_only is False
    assert turn.text == deliver.DELIVER_TEXT
    assert deliver.DIRECTIVES["comment"] in turn.system_context


async def test_the_proposer_is_offered_the_SAME_tools_as_a_voice_turn(store):
    """**TASK 177 TURNED THIS TEST AROUND, by Ryan's decision 70: "Show the
    full list."**

    It used to assert D3d's offer-side surface -- the proposer offered only
    `specs(read_only=True)` -- and that is exactly what decision 70 ended: the
    tool list sits at the HEAD of the chat template, so a shorter head is a
    different prefix family, and the robot's own turns carried none of his
    resident prefix (5.8 s against 0.8 s, results 172). "No process, no
    prover" still holds and the registry flag is still the mechanism; it is
    read at EXECUTION now (`ToolRegistry.execute` against
    `ToolContext.read_only`), which is where it was always the only wall --
    see `test_a_tool_the_turn_was_not_offered_is_refused_not_executed` and
    task 177's arms in `tests/rules/test_tool_loop.py`.
    """
    registry = ToolRegistry([echo_tool(True), echo_tool(False)])
    gateway = ScriptedGateway("PROPOSE: say something")
    engine = make_engine(store, gateway, tools=registry)
    await engine.submit(deliver.proposer_turn(store, now=NOW, observation="obs"))
    await engine.drain()
    assert sorted(t["function"]["name"] for t in gateway.requests[0].tools) == [
        "look", "play_music",
    ]
    # A voice turn on the same registry sees the same two, which is the point.
    await engine.submit(Turn(text="hello", session_id="reachy"))
    await engine.drain()
    assert gateway.requests[1].tools == gateway.requests[0].tools


async def test_end_to_end_a_proposal_is_made_delivered_and_consumed(store):
    """The whole of section 5, through the real engine: an `act` verdict arms
    the proposer, the proposer's PROPOSE line spools, the idle push delivers
    it, and a FINAL consumes it."""
    gateway = ScriptedGateway(
        "The sill is bare and he looked at it.\nNOTE the pothos is gone\n"
        "PROPOSE[ask]: ask him what happened to the pothos",
        "SAY: what happened to the little plant?",
    )
    engine = make_engine(store, gateway)
    loop = make_loop(store, engine)
    write_state(
        store,
        "mind.pending_wake",
        {"ts": NOW, "observation": "[inner-voice] the sill is bare", "hint": "comment",
         "drive": "care", "salience": 6, "is_ritual": False},
        writer="test",
    )

    made = await loop.run_propose()
    assert made["state"] in ("FINAL", "SILENT")
    assert made["shape"] == "ask" and made["proposal"]
    assert made["self_effects"]["NOTE"] == 1
    spooled = deliver.read_spool(store, NOW)
    assert spooled["reflective"]["proposal_text"] == "ask him what happened to the pothos"
    assert spooled["reflective"]["run_id"] == made["run_id"]
    # `IV:2364-2382` + `ivp:211-233`: hint `comment`, tag `ask` -> retagged.
    assert spooled["reflective"]["retagged"] is True

    delivered = await loop.run_deliver()
    assert delivered["state"] == "FINAL" and delivered["outcome"] == "consumed"
    assert deliver.read_spool(store, NOW) == {}
    assert loop.counters.proposals_made == 1
    assert loop.counters.proposals_delivered == 1
    assert loop.counters.proposals_consumed == 1

    # The proposer's whole text -- reasoning, the NOTE and the PROPOSE line --
    # is persisted on its OWN session, which is what makes thoughts chain (D3a).
    rows = store.query("turns", where={"session_id": "reachy-iv", "role": "assistant"})
    assert "The sill is bare" in rows[0]["text"] and "PROPOSE[ask]" in rows[0]["text"]
    assert store.query("turns", where={"session_id": "reachy", "role": "assistant"})[0]["text"]


async def test_a_silent_delivery_of_a_reflection_respools_it(store):
    """5.4's reconciliation, on the delivery side."""
    spool(store, "ask")
    engine = make_engine(store, ScriptedGateway(""))  # no deltas -> SILENT
    loop = make_loop(store, engine)
    got = await loop.run_deliver()
    assert got["state"] == "SILENT" and got["outcome"] == "respooled(1)"
    assert deliver.read_spool(store, NOW)["reflective"]["declines"] == 1
    assert loop.counters.proposals_declined == 1


async def test_a_preempted_delivery_keeps_the_proposal(store):
    """5.2 / `ivp:466-468`: "consumed ONLY on a real render"; an abort between
    the prep and the render re-offers it next turn."""
    spool(store, "comment")
    engine = make_engine(store, ScriptedGateway("half a "))
    picked = deliver.pick(store, NOW)
    run_id, admission = await engine.submit(deliver.deliver_turn(picked))
    assert admission is Admission.RUN_NOW
    await engine.abort("reachy", run_id, reason="preempt")
    await engine.drain()
    outcome = await deliver.await_terminal(store, run_id, timeout_s=1.0, poll_s=0.01)
    assert outcome.state == RunState.ABORTED.stored
    assert outcome.state not in deliver.COMMITTED
    # Nothing consumed it: the moment row is still there for the next turn.
    assert deliver.read_spool(store, NOW)["moment"]["id"] == picked["id"]


async def test_a_delivery_that_collides_with_an_active_run_is_dropped(store):
    """`engine.py:737-748`: priority 15 against an active run is BUSY, and the
    proposal is untouched (`IV:2404-2408`: "the next tick is the retry")."""
    spool(store, "comment")
    engine = make_engine(store, ScriptedGateway(None))
    loop = make_loop(store, engine)
    await engine.submit(Turn(text="hello", session_id="reachy"))  # priority 100, and it hangs
    await engine.drain()
    assert engine.active_run_id("reachy") is not None
    got = await loop.run_deliver()
    assert got["admission"] == "busy"
    assert deliver.read_spool(store, NOW)["moment"]
    await engine.aclose()


async def test_a_proposer_collision_on_its_own_session_is_dropped(store):
    """`IV:2404-2408`, on `reachy-iv`: 40 against 40 is a drop, never a queue."""
    engine = make_engine(store, ScriptedGateway(None))
    loop = make_loop(store, engine)
    write_state(
        store, "mind.pending_wake",
        {"ts": NOW, "observation": "obs", "hint": "comment"}, writer="test",
    )
    await engine.submit(
        deliver.proposer_turn(store, now=NOW, observation="an earlier one")
    )
    await engine.drain()
    got = await loop.run_propose()
    assert got["admission"] == "busy"
    await engine.aclose()


async def test_the_propose_job_does_nothing_with_nothing_pending(store):
    engine = make_engine(store, ScriptedGateway())
    got = await make_loop(store, engine).run_propose()
    assert got == {"skipped": "nothing pending"}


async def test_the_deliver_job_does_nothing_with_an_empty_spool(store):
    engine = make_engine(store, ScriptedGateway())
    got = await make_loop(store, engine).run_deliver()
    assert got == {"skipped": "nothing to deliver"}


def test_the_self_effects_note_source_follows_the_carrier(store):
    """`IV:1282-1287` (act-shapes s4.4): a NOTE on a `share-thought` carrier is
    a `reflection`, not an `inner_voice` moment."""
    from brain.mind_loop.loop import apply_self_effects

    apply_self_effects(store, [{"kind": "NOTE", "text": "a thing"}], NOW, "share-thought")
    apply_self_effects(store, [{"kind": "NOTE", "text": "another"}], NOW, "comment")
    rows = store.query("ledger", where={"source": "memory"}, order="id asc")
    assert [r["json"]["source"] for r in rows] == ["reflection", "inner_voice"]


def test_the_observation_templates_are_the_rules_texts(store):
    """`IV:2322-2359`."""
    text, hint = deliver.observation_for(
        "care", "the sill is bare", heard={"speaker": "Ryan", "text": "where did it go"}
    )
    assert text.startswith("[inner-voice] Something stirred worth your attention (care):")
    assert 'Grounded context — last heard — Ryan: "where did it go".' in text
    assert hint == "comment"
    play, hint = deliver.observation_for("play", "a bit")
    assert hint == "play" and "Grounded context" not in play
    curious, hint = deliver.observation_for(
        "curiosity", "x", curiosity={"question": "why does the hall light flicker"}
    )
    assert "A question you've been chewing on" in curious and hint == "ask"


def test_health_lists_the_pending_proposals(store):
    record = spool(store, "ask")
    engine = make_engine(store, ScriptedGateway())
    health = make_loop(store, engine).health()
    assert health["proposals"]["pending"] == {"reflective": record["id"]}
    # Part D's valve, reported here since Part C (`tests/rules/test_yield.py`).
    assert health["hold"]["held"] is False and health["hold"]["held_count"] == 0


def test_a_stale_proposal_is_cleared_when_it_is_read(store):
    spool(store, "comment")
    assert read_state(store, deliver.row_key("moment"))["id"]
    assert deliver.read_spool(store, NOW + 46.0) == {}
    assert read_state(store, deliver.row_key("moment")) == {}


# --------------------------------------------------------------------------
# 11. TASK 171's FOLLOW-UP: the producer-side sleep door
#
# The gate's refusal (`turn/gates.py`, task 171) is the backstop and it works:
# a robot-origin turn is refused above the `gates:not-voice` return, so no run
# exists and nothing is spoken. What it cannot give back is what the loop SPENT
# getting there -- `run_propose` clears `mind.pending_wake` before it submits,
# and `run_deliver` picks a proposal out of the spool. These four arms are
# about the spending, which is why each one asserts the STORE and not only the
# return value.
#
# The `asleep` callable here is a real `RestScalar` wherever one will do
# (`tests/conftest.py::rest_scalar_at`), because task 171's own defect was a
# hand-written double with a bare `depth` that could not answer `asleep` at
# all.
# --------------------------------------------------------------------------


async def test_a_sleeping_robot_does_not_SPEND_its_pending_observation(store):
    """ASLEEP: the propose tick refuses and the observation is still there.

    The assertion that matters is the second one. Without this door the tick
    clears `mind.pending_wake`, submits, and the gate refuses the turn -- so
    the robot loses the one thing it had to say and says nothing, and the next
    tick reads "nothing pending".
    """
    from tests.conftest import rest_scalar_at

    scalar = rest_scalar_at(1.0)
    assert scalar.asleep is True, "the fixture must reach sleep by the production path"

    engine = make_engine(store, ScriptedGateway())
    loop = make_loop(store, engine, asleep=lambda: scalar.asleep)
    pending = {"ts": NOW, "observation": "the sill is bare", "hint": "comment"}
    write_state(store, "mind.pending_wake", pending, writer="test")

    got = await loop.run_propose()

    assert got == {"skipped": "asleep"}
    assert loop.counters.asleep_skips == 1
    still = read_state(store, "mind.pending_wake") or {}
    assert still.get("observation") == "the sill is bare", (
        "a sleeping robot must not consume its pending observation")
    assert store.query("runs") == [], "nothing was submitted"


async def test_a_sleeping_robot_does_not_TAKE_a_proposal_out_of_the_spool(store):
    """ASLEEP: the deliver tick refuses and the spool is untouched."""
    from tests.conftest import rest_scalar_at

    scalar = rest_scalar_at(1.0)
    engine = make_engine(store, ScriptedGateway())
    loop = make_loop(store, engine, asleep=lambda: scalar.asleep)
    spool(store)
    before = deliver.read_spool(store, NOW)
    assert before.get("moment"), "the fixture must spool something to take"

    got = await loop.run_deliver()

    assert got == {"skipped": "asleep"}
    assert loop.counters.asleep_skips == 1
    assert deliver.read_spool(store, NOW) == before, "the spool must be untouched"
    assert store.query("runs") == []


async def test_awake_is_the_DEFAULT_and_both_doors_are_open(store):
    """THE OTHER WAY, and it is the arm that proves the door is a door rather
    than a stop: the same two ticks with the scalar AWAKE do their work.

    A knob-off arm is a test, never an assumed no-op (CLAUDE.md, task 84 B).
    """
    from tests.conftest import rest_scalar_at

    scalar = rest_scalar_at(0.0)
    assert scalar.asleep is False

    engine = make_engine(store, ScriptedGateway())
    loop = make_loop(store, engine, asleep=lambda: scalar.asleep)
    spool(store)

    got = await loop.run_deliver()

    assert got.get("skipped") != "asleep"
    assert loop.counters.asleep_skips == 0
    #: And with no callable at all -- every test above this section -- the door
    #: is open too, which is what makes those tests about what they say.
    plain = await make_loop(store, make_engine(store, ScriptedGateway())).run_propose()
    assert plain == {"skipped": "nothing pending"}


async def test_an_unreadable_asleep_read_lets_the_TICK_THROUGH_and_is_counted(store):
    """FAIL OPEN, AND COUNTED WHERE A CENSUS CAN SEE IT.

    A mind loop that stops because a read raised is worse than one that
    proposes while the robot dozes -- the gate's refusal is still behind it.
    But "the robot is never asleep" and "nobody could tell" must not be the
    same zero, which is why there are two counters and `/health.mind.proposals`
    carries both (CLAUDE.md: a fail-open path increments something a census can
    read, never only a line below ERROR).
    """
    def raises() -> bool:
        raise RuntimeError("no scalar here")

    engine = make_engine(store, ScriptedGateway())
    loop = make_loop(store, engine, asleep=raises)

    got = await loop.run_propose()

    assert got == {"skipped": "nothing pending"}, "the tick proceeded"
    assert loop.counters.asleep_skips == 0
    assert loop.counters.asleep_reads_failed == 1
