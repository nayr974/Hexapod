"""Brief 904 (personality.md 3.2, openness; 843c's doubt): an open conversation
closes when the talk is plainly not for the robot.

(a) the reply's own reading counts: `not_for_me` says nothing, closes the
conversation `doubt` and marks his turn's row overheard; offered on a reply to
a voice turn only. (b) evidence against adds to the doubt by weight (a reply
aborted before its audio because talk went on over it; a voice matched to
nobody in view), and a reply cut by a barge no longer renews the window.
(c) a speaking mark whose gateway falling edge was lost ends at the Pi's drain
report for its run, not 180 s after it rose.

The engine arms run through a real `RunEngine` with the real `GateStack` over
a scripted gateway and a SQLite store in `tmp_path` (886's rig); the weight
arms drive `social/addressing.py` directly, over talks SHAPED like the three
named ones (the real replay is `bench/904/replay_openness.py`, run on the
live store); the last arm runs that script on a tiny synthetic store.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib
import json
import os
import sqlite3
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.social import addressing as addr
from brain.social import rows as srows
from brain.store import Store
from brain.tools import ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

from tests.rules.live_state import no_live_state_dir  # noqa: F401

T0 = 1_000.0
WALL = 1_765_000_000.0
TOOL = "not_for_me"
NAMES = ("reachy", "robot")
LEVEL = 4.0
ROOT = Path(__file__).resolve().parents[2]

#: The fixture pair: one line of a meeting, one line to it.
MEETING_LINE = "Okay, let's get started, can everyone see the slides for Q3?"
TO_IT_LINE = "What do you think we should have for dinner tonight?"


def _tool_module():
    try:
        return importlib.import_module("brain.tools.not_for_me")
    except ImportError:
        return None


class ScriptedGateway:
    """Request k streams `script[k]`; the last repeats."""

    def __init__(self, script) -> None:
        self.script = [list(p) for p in script]
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.script[min(len(self.requests) - 1, len(self.script) - 1)])

    async def _run(self, deltas):
        for delta in deltas:
            yield delta
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


def call() -> ToolCallDelta:
    return ToolCallDelta(id="n1", name=TOOL, arguments_json=json.dumps({}))


@contextlib.contextmanager
def make_rig(path):
    with Store.open(path) as store:
        cfg = dataclasses.replace(GateConfig(), rest_mode=MODE_OFF, floor_mode=MODE_OFF,
                                  addressing_mode=MODE_ENFORCE)
        stack = GateStack(config=cfg, store=store, clock=ManualClock(T0),
                          wall_clock=lambda: WALL)
        stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
        yield types.SimpleNamespace(store=store, stack=stack)


@pytest.fixture()
def rig(tmp_path):
    with make_rig(tmp_path / "hexapod.db") as built:
        yield built


async def drive(rig, turn: Turn, script):
    module = _tool_module()
    assert module is not None, "brain.tools.not_for_me: no not_for_me tool on this tree"
    reg = ToolRegistry()
    reg.register_family(module.FAMILY, module.build(lambda: rig.stack))
    gateway = ScriptedGateway(script)
    engine = RunEngine(store=rig.store, gateway=gateway, broadcast=lambda s, f: None,
                       gate=rig.stack, clock=ManualClock(T0), tools=reg)
    run_id, _admission = await engine.submit(turn)
    await engine.settle()
    assert run_id is not None
    return gateway, run_id


def his(text: str, *, via: str = "voice") -> Turn:
    return Turn(text=text, trigger=via, via=via, speaker="id:Ryan")


def closes(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", order="id asc")
            if r["json"].get("event") == srows.ADDRESSING_EVENT
            and r["json"].get(srows.ADDRESSING_REASON) == srows.ADDRESSING_BY_DOUBT]


def user_row(store, run_id: str) -> dict:
    [row] = [r for r in store.query("turns", order="id asc")
             if r.get("run_id") == run_id and r.get("role") == "user"]
    return row


def said(store, run_id: str) -> str:
    return "".join(str(r.get("text") or "") for r in store.query("turns", order="id asc")
                   if r.get("run_id") == run_id and r.get("role") == "assistant")


def offered(gateway) -> set[str]:
    return {spec["function"]["name"] for spec in (gateway.requests[0].tools or [])}


def tool_results(gateway) -> list[dict]:
    return [json.loads(m["content"].split("\n")[0])
            for m in gateway.requests[-1].messages if m.get("role") == "tool"]


# =========================================================================
# (a) the tool
# =========================================================================


@pytest.mark.asyncio
async def test_a_the_tool_closes_the_window_and_marks_the_turn_overheard(rig):
    gateway, run_id = await drive(rig, his(MEETING_LINE),
                                  [[call()], [TextDelta(text="I'll hold off.")]])
    assert TOOL in offered(gateway)
    assert len(gateway.requests) == 1, "the turn ends at the call: no further pass"
    assert said(rig.store, run_id).strip() == "", "nothing is spoken"
    assert rig.stack.addressing.state == srows.ADDRESSING_CLOSED
    [close] = closes(rig.store)
    assert close[srows.ADDRESSING_RUN_ID] == run_id
    assert user_row(rig.store, run_id)["source"] == "overheard"
    #: overhearing again: an unaddressed line is overheard, its name reopens
    nxt = addr.step_voice(rig.stack.addressing, text="And the second slide.",
                          speaker="id:Ryan", names=NAMES, now=T0 + 5.0, roster="fresh")
    assert nxt.admit is False
    named = addr.step_voice(rig.stack.addressing, text="Reachy, are you there?",
                            speaker="id:Ryan", names=NAMES, now=T0 + 6.0, roster="fresh")
    assert named.admit is True and named.state.open


@pytest.mark.asyncio
async def test_a_a_reply_to_his_real_question_does_not_call_it(rig):
    """The fixture pair: the meeting's line is read as not for it, his line
    to it is answered; the turn row stays his and the window stays open."""
    gateway, run_id = await drive(rig, his(TO_IT_LINE),
                                  [[TextDelta(text="Pasta sounds good. [EMOTION:happy]")]])
    assert TOOL in offered(gateway), "offered on his voice turn; the reply did not call it"
    assert rig.stack.addressing.state == srows.ADDRESSING_OPEN
    assert closes(rig.store) == []
    assert user_row(rig.store, run_id)["source"] == "voice"
    _g2, run2 = await drive(rig, his(MEETING_LINE), [[call()], [TextDelta(text="Ok.")]])
    assert rig.stack.addressing.state == srows.ADDRESSING_CLOSED
    assert user_row(rig.store, run2)["source"] == "overheard"
    assert user_row(rig.store, run_id)["source"] == "voice", "only its own line is marked"


@pytest.mark.asyncio
async def test_a_a_typed_turn_is_refused(rig):
    gateway, _run_id = await drive(rig, his(MEETING_LINE, via="web"),
                                   [[call()], [TextDelta(text="Ok.")]])
    [result] = tool_results(gateway)
    assert result.get("ok") is False and result.get("refused") is True, result
    assert rig.stack.addressing.state == srows.ADDRESSING_OPEN


# =========================================================================
# (b) the weights, over talks shaped like the three named ones
# =========================================================================


def _named(now: float) -> addr.Addressing:
    s = addr.step_voice(addr.closed(now), text="Reachy, hello.", speaker="id:Ryan",
                        names=NAMES, now=now, roster="fresh").state
    s = addr.step_speech_started(s, now=now + 1.0, run_id="r0").state
    return addr.step_speech_ended(s, now=now + 3.0, run_id="r0").state


def _talk(lines: list[dict], *, start: float = T0) -> tuple[addr.Addressing, float | None]:
    """Each item: a line at `at` (speaker, n_present, fits), then either a
    reply heard to its end or an abort before audio. Returns the state and
    the second the conversation closed (None: open to the end)."""
    s = _named(start)
    for i, ln in enumerate(lines):
        at = start + ln["at"]
        s = addr.step_tick(s, now=at).state
        if not s.open:
            return s, at - start
        step = addr.step_voice(s, text="and then the next item on the list",
                               speaker=ln["speaker"], names=NAMES, now=at, roster="fresh",
                               n_present=ln["n"], fits=ln.get("fits"), doubt_lines=LEVEL)
        s = step.state
        if not s.open:
            return s, at - start
        if ln.get("abort"):
            stepper = getattr(addr, "step_aborted_over_talk", None)
            if stepper is not None:
                s = stepper(s, now=at + 2.0, doubt_lines=LEVEL).state
                if not s.open:
                    return s, at + 2.0 - start
        else:
            rid = f"r{i + 1}"
            s = addr.step_speech_started(s, now=at + 2.0, run_id=rid).state
            s = addr.step_speech_ended(s, now=at + 5.0, run_id=rid).state
    return s, None


def test_b_the_weights_close_a_call_shaped_talk_inside_two_minutes():
    #: 12-08 20:00: every line an unbound voice, one person (or none) in view,
    #: a line every ~5 s, two runs in five aborted before any audio.
    lines = [{"at": 5.0 * k, "speaker": "speaker_1", "n": 1 if k % 3 else 0,
              "abort": k % 5 in (1, 3)} for k in range(1, 160)]
    _s, closed_at = _talk(lines)
    assert closed_at is not None and closed_at <= 120.0, closed_at


def test_b_the_weights_leave_a_two_voice_talk_open():
    #: 12-03 22:12: two tags, two in view, abort runs of at most four.
    lines = []
    for k in range(1, 188):
        lines.append({"at": 6.0 * k, "speaker": "speaker_1" if k % 2 else "speaker_2",
                      "n": 2, "abort": (k % 9) in (1, 2, 3, 4)})
    s, closed_at = _talk(lines)
    assert closed_at is None, closed_at


def test_b_the_weights_leave_a_one_voice_talk_open_through_a_run_of_aborts():
    #: 12-06 03:01: his voice, one in view; a run of eight aborts (a count of
    #: five would have closed it), between replies heard to their end.
    lines = []
    for k in range(1, 120):
        lines.append({"at": 7.0 * k, "speaker": "id:Ryan", "n": 1,
                      "abort": (k % 20) < 8})
    s, closed_at = _talk(lines)
    assert closed_at is None, closed_at


def test_b_a_cut_reply_does_not_renew_the_window():
    s = _named(T0)
    s = addr.step_voice(s, text="Tell me about otters.", speaker="id:Ryan", names=NAMES,
                        now=T0 + 10.0, roster="fresh").state
    s = addr.step_speech_started(s, now=T0 + 12.0, run_id="r1").state
    s = addr.step_speech_ended(s, now=T0 + 20.0, run_id="r1").state
    base = s.spoke_at
    s = addr.step_speech_started(s, now=T0 + 60.0, run_id="r2").state
    s = addr.step_speech_ended(s, now=T0 + 62.0, run_id="r2",
                               line=srows.ADDRESSING_LINE_CUT).state
    assert s.spoke_at == base, "a cut reply moved the window's base"
    shut = addr.step_tick(s, now=base + addr.REPLY_WINDOW_S + 1.0)
    assert shut.state.state == srows.ADDRESSING_CLOSED
    assert shut.transition is not None
    assert shut.transition.reason == srows.ADDRESSING_BY_UNANSWERED


# =========================================================================
# (c) the speaking mark whose falling edge was lost
# =========================================================================


def test_c_the_drain_report_ends_a_mark_whose_falling_edge_was_lost():
    s = _named(T0)
    base = s.spoke_at
    s = addr.step_speech_started(s, now=T0 + 20.0, run_id="r9").state
    #: the gateway's falling edge for r9 never arrives; the Pi's report does
    s = addr.step_speaker_drained(s, now=T0 + 24.0, run_id="r9").state
    assert not s.speaking(T0 + 25.0), "the mark outlived the room's own end"
    at = max(base, T0 + 24.0) + addr.REPLY_WINDOW_S + 1.0
    assert at - (T0 + 20.0) < addr.SPEAKING_HOLD_S, "inside the old 180 s hold"
    shut = addr.step_tick(s, now=at)
    assert shut.state.state == srows.ADDRESSING_CLOSED


# =========================================================================
# the replay script runs on a tiny synthetic store
# =========================================================================


def _iso(epoch: float) -> str:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def test_the_replay_script_runs_read_only_on_a_synthetic_store(tmp_path):
    path = tmp_path / "replay-904.db"
    with Store.open(path) as store:
        del store
    #: a call shaped like 12-08 20:00Z, opened by its name, in the window
    t0 = 1_796_760_000.0  # 2026-12-08T20:00:00Z
    con = sqlite3.connect(path)
    rows = [("user", "Reachy, are you there?", "id:Ryan", "voice", "ra0", None, 0.0),
            ("assistant", "I am.", None, None, "ra0", "spoken", 3.0)]
    for k in range(1, 40):
        rows.append(("user", "the next slide please", "speaker_1", "voice", f"rb{k}",
                     None, 10.0 + 5.0 * k))
    for role, text, spk, src, rid, oc, dt in rows:
        con.execute("insert into turns (ts, writer, session_id, role, text, speaker, "
                    "source, run_id, speech_outcome, spoken_ms) values (?,?,?,?,?,?,?,?,?,?)",
                    (_iso(t0 + dt), "test", "reachy", role, text, spk, src, rid, oc,
                     2000 if oc else None))
    for k in range(1, 40):
        if k % 2:
            con.execute("insert into ledger (ts, writer, source, json) values (?,?,?,?)",
                        (_iso(t0 + 11.0 + 5.0 * k), "test", "gateway", json.dumps(
                            {"event": "run_aborted", "run_id": f"rb{k}", "why": "superseded",
                             "trigger": "voice", "streamed": False})))
        con.execute("insert into ledger (ts, writer, source, json) values (?,?,?,?)",
                    (_iso(t0 + 10.0 + 5.0 * k), "test", "gateway", json.dumps(
                        {"kind": "gate", "session_id": "reachy", "trigger": "voice",
                         "speaker": "speaker_1",
                         "detail": {"floor": {"n_present": 1},
                                    "addressing": {"why": "open", "room": "seen"}}})))
    con.execute("insert into ledger (ts, writer, source, json) values (?,?,?,?)",
                (_iso(t0 + 0.1), "test", "social", json.dumps(
                    {"event": "social.addressing", "reason": "name", "from": "closed",
                     "to": "open", "who": "id:Ryan"})))
    con.execute("insert into ledger (ts, writer, source, json) values (?,?,?,?)",
                (_iso(t0 + 400.0), "test", "social", json.dumps(
                    {"event": "social.addressing", "reason": "unanswered", "from": "open",
                     "to": "closed"})))
    con.commit()
    con.close()
    before = path.stat().st_mtime_ns
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(
        str(ROOT / d) for d in ("brain/src", "mind/src", "body/src", "perception/src"))}
    out = subprocess.run([sys.executable, "-I", str(ROOT / "bench/904/replay_openness.py"),
                          str(path)], capture_output=True, text=True, env=env, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    assert "open_at" in out.stdout and "replayed_close" in out.stdout, out.stdout[-2000:]
    [row] = [ln for ln in out.stdout.splitlines() if ln.startswith("2026-12-08T20:00:00Z\t")]
    cells = row.split("\t")
    #: anchored on the live gate: 843c alone keeps it open to its live close
    #: (fidelity ok), and 904's weights close the unmatched talk by doubt
    assert cells[3] == "unanswered" and cells[4] == "-" and cells[8] == "ok", row
    assert cells[7] == "doubt" and float(cells[6]) < 120.0, row
    assert "MISMATCH" not in out.stdout.split("# fidelity")[0]
    assert "next slide" not in out.stdout, "numbers only, no turn text"
    assert path.stat().st_mtime_ns == before, "the store was written"
