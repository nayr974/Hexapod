"""BRIEF 724: a bench sends the prompt the robot sends.

717 found the shared bench harness (`tests/bench645`, used by 660, 701, 708
and 709) sending a prompt the robot never sent: (a) no conversation history,
because the copy kept today's day boundary and the seeded lines had ids 1..8
under it; (b) the old shape, the recent lines inside the system message and
the directive at its end. And no past request could be replayed: the row
kept role, length and sha per message, nothing else.

The arms, each seen to fail on the tree before 724:

* the harness seeds the day's rows with their own ids under the boundary
  that held, so the history is sent across the day boundary;
* the harness's prompt is the live shape (recent lines as real messages,
  the directive just above his words), by the brain's own construction;
* every figure the harness prints says `rebuilt`;
* the sealed prefix and the tools are stored ONCE by their sha;
* every request's tail is stored on its row, only what is new in the run,
  and a past request replays to its own system and whole-body sha;
* a secret-shaped text is withheld, never stored.

DOUBLES ONLY: a real `Store` under tmp_path, the real assembler and engine,
the harness's own dry gateway; no network, no model, no ~/.local/state.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

import pytest
from brain.context.assembly import SYSTEM_CONTEXT_HEADER, ContextAssembler, LiveBlockSource
from brain.context.blocks import approx_tokens
from brain.context.history import HistorySource
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta
from brain.row_keys import system_sha
from brain.store import Store
from brain.tools import Tool, ToolRegistry
from brain.turn import ManualClock, RunEngine, Turn
from brain.turn import rows as turn_rows

from tests.bench645 import arms, live_shape, make_copy
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.asyncio

SESSION = "bench-724-t"


def iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def a_day(now: dt.datetime | None = None) -> dict:
    """A dump of one turn of his, its day's history under a boundary of 500,
    and a store whose `state.day_boundary` (written before the turn) says 500:
    the copy keeps it, as it kept the live one. The day is derived from now."""
    now = now or dt.datetime.now(dt.UTC).replace(microsecond=0)
    boundary_at = now - dt.timedelta(hours=2)
    t = [now - dt.timedelta(seconds=s) for s in (120, 110, 60, 50)]
    turns = [
        {"id": 501, "ts": iso(t[0]), "writer": "brain", "session_id": "reachy",
         "turn_seq": 1, "role": "user", "text": "We played Twilight Imperium on Saturday.",
         "source": "voice", "run_id": "r501"},
        {"id": 502, "ts": iso(t[1]), "writer": "brain", "session_id": "reachy",
         "turn_seq": 2, "role": "assistant", "text": "That sounds like a marathon.",
         "source": None, "run_id": "r501", "speech_outcome": "spoken"},
        {"id": 503, "ts": iso(t[2]), "writer": "brain", "session_id": "reachy",
         "turn_seq": 3, "role": "user", "text": "Eight of us, around the big table.",
         "source": "voice", "run_id": "r503"},
        {"id": 504, "ts": iso(t[3]), "writer": "brain", "session_id": "reachy",
         "turn_seq": 4, "role": "assistant", "text": "A full table, then.",
         "source": None, "run_id": "r503", "speech_outcome": "spoken"},
    ]
    item = {"id": 505, "ts": iso(now), "text": "How long did that take?", "run_id": "r505",
            "tools": [], "reply": "About six hours, I think.",
            "before": [{"role": r["role"], "text": r["text"], "ts": r["ts"],
                        "source": r["source"]} for r in turns],
            "history": {"boundary_seq": 500, "boundary_at": iso(boundary_at),
                        "turns": turns, "tool_calls": [], "speaker_bindings": [],
                        "ledger": []}}
    state = [("day_boundary", iso(boundary_at), iso(boundary_at), "brain",
              json.dumps({"at": iso(boundary_at), "boundary_seq": 500}))]
    return {"read_at": iso(now), "since": iso(now), "tier_a": {"--port": "dry"},
            "populations": {"followup": [item]}, "state": state, "ledger": []}


class Capture(arms.DryGateway):
    """The harness's own dry gateway, keeping every request it was sent."""

    sent: list = []

    def stream_turn(self, req):
        Capture.sent.append(req)
        return super().stream_turn(req)


async def harness(tmp_path, monkeypatch, dump):
    """`arms.one_arm`, arm `today`, dry, on `dump`: the requests, the rows."""
    Capture.sent = []
    monkeypatch.setattr(arms, "DryGateway", Capture)
    out = tmp_path / "arms.jsonl"
    args = argparse.Namespace(dry=True, memory="as_of", limit=0, populations="",
                              session_prefix="bench-724", all_kinds=False,
                              tier_b_key_env="", tier_b_url="", tier_b_model="tier-b")
    cache = arms.CachedRoute(tmp_path / "cache.json", arms.dry_search, dry=True)
    await arms.one_arm("today", dump, None, out, args, cache)
    rows = [json.loads(x) for x in out.read_text().splitlines() if x.strip()]
    return Capture.sent, rows, out


def content(message) -> str:
    return str(message.get("content") or "")


# --------------------------------------------------------------------------
# (a) the history across the day boundary; (b) the live shape
# --------------------------------------------------------------------------


async def test_the_harness_sends_the_days_history_across_the_boundary(tmp_path, monkeypatch):
    """717 (a): the copy kept the day's boundary (500) and the seeded lines
    had ids 1..8 under it, so the reply was asked with no history at all."""
    dump = a_day()
    sent, rows, _ = await harness(tmp_path, monkeypatch, dump)
    first = sent[0].messages
    said = "\n".join(content(m) for m in first)
    assert "Twilight Imperium" in said and "A full table, then." in said
    assert rows[0]["history_seeded"]["boundary_seq"] == 500


async def test_the_harness_sends_the_live_shape(tmp_path, monkeypatch):
    """717 (b): the recent lines are REAL MESSAGES after the system message
    (582), not lines inside it, and his words end the last user message."""
    sent, _rows, _ = await harness(tmp_path, monkeypatch, a_day())
    first = sent[0].messages
    roles = [m["role"] for m in first]
    assert roles[0] == "system" and roles[-1] == "user"
    assert "assistant" in roles[1:-1]
    assert "Twilight Imperium" not in content(first[0])
    assert any(m["role"] == "assistant" and content(m) == "A full table, then."
               for m in first[1:-1])
    assert content(first[-1]).rstrip().endswith("How long did that take?")


async def test_a_dump_from_before_724_still_has_its_lines_inside_the_day(tmp_path,
                                                                        monkeypatch):
    """A dump with no `history` seeds its eight lines under boundary 0."""
    dump = a_day()
    del dump["populations"]["followup"][0]["history"]
    sent, rows, _ = await harness(tmp_path, monkeypatch, dump)
    said = "\n".join(content(m) for m in sent[0].messages)
    assert "Twilight Imperium" in said
    assert rows[0]["history_seeded"]["boundary_seq"] == 0


def test_the_directive_sits_just_above_his_words_by_the_brains_own_assembler(tmp_path):
    """The bench's assembler IS the brain's (`build_assembler`): the directive
    in his last message, under its header, just above his words; never in the
    system message."""
    with Store.open(tmp_path / "s.db") as store:
        asm = live_shape.live_assembler(store, count_tokens=approx_tokens)
        assert asm.history is not None and asm.history.holds_tail
        assert asm.history.tail_tokens == live_shape.LIVE_BLOCK
        built = asm.build("what now", session_id=SESSION, speaker="Ryan",
                          system_context="Answer in one sentence.")
    system, last = content(built.messages[0]), content(built.messages[-1])
    assert "Answer in one sentence." not in system
    head = last.index(SYSTEM_CONTEXT_HEADER)
    assert last.index("Answer in one sentence.") > head
    assert last.rstrip().endswith("Ryan: what now")
    assert last.index("Answer in one sentence.") < last.index("Ryan: what now")


def test_the_brain_boots_on_the_same_construction():
    """One construction: `Brain` calls `build_assembler`, so the bench's
    assembler cannot drift from the live one."""
    src = (REPO / "brain/src/brain/app.py").read_text()
    boot = src[src.index("class Brain"):]
    assert "self.assembler = build_assembler(" in boot
    assert "ContextAssembler(" not in boot.split("self.assembler = build_assembler(")[0][-400:]


# --------------------------------------------------------------------------
# (c) every figure says "rebuilt"
# --------------------------------------------------------------------------


async def test_every_figure_the_harness_outputs_says_rebuilt(tmp_path, monkeypatch, capsys):
    _sent, rows, out = await harness(tmp_path, monkeypatch, a_day())
    assert rows and all(r["prompt"] == live_shape.REBUILT for r in rows)
    printed = [ln for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    assert printed and all(ln.endswith(f"[{live_shape.REBUILT}]") for ln in printed)
    scored = subprocess.run([sys.executable, str(REPO / "tests/bench645/score.py"), str(out)],
                            capture_output=True, text=True, check=True, cwd=REPO).stdout
    lines = [ln for ln in scored.splitlines() if ln.strip()]
    assert lines and all(ln.endswith(f"[{live_shape.REBUILT}]") for ln in lines)


def test_only_a_matched_sha_is_exact():
    assert live_shape.figure("tail 6 of 20", False) == "tail 6 of 20 [rebuilt]"
    assert live_shape.figure("body 20 of 20", True) == "body 20 of 20 [exact]"
    assert live_shape.rows_label([]) == live_shape.REBUILT
    assert live_shape.rows_label([{"prompt": "exact"}, {}]) == live_shape.REBUILT
    assert live_shape.rows_label([{"prompt": "exact"}]) == live_shape.EXACT


# --------------------------------------------------------------------------
# part 2: the prefix once by its sha, the tail per request, an exact replay
# --------------------------------------------------------------------------


class Scripted:
    def __init__(self, script) -> None:
        self.script = [list(p) for p in script]
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.script[min(len(self.requests) - 1, len(self.script) - 1)])

    async def _run(self, deltas):
        for d in deltas:
            yield d
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


def look_registry() -> ToolRegistry:
    async def look(args, ctx):
        return {"saw": "a kitchen with a long table"}

    return ToolRegistry([Tool(name="look", description="the look tool",
                              parameters={"type": "object", "properties": {},
                                          "additionalProperties": False},
                              executor=look, timeout_s=5.0, family="demo")])


def gateway_rows(store, event) -> list[dict]:
    out = []
    for row in store.query("ledger", where={"source": "gateway"}, order="id asc"):
        body = row["json"] if isinstance(row["json"], dict) else json.loads(row["json"])
        if body.get("event") == event:
            out.append(body)
    return out


def assembler(store):
    """The live shape, built here directly so the part-2 arms test the
    ENGINE's rows and not the bench's construction."""
    return ContextAssembler(REPO / "prompts", count_tokens=approx_tokens,
                            live=LiveBlockSource(store),
                            history=HistorySource(store, tail=True, tail_tokens=1600))


async def three_turns(store, script, *, session: str = SESSION,
                      kept: bool = True) -> RunEngine:
    asm = assembler(store)
    engine = RunEngine(store=store, gateway=Scripted(script), broadcast=lambda *_: None,
                       clock=ManualClock(1_000.0), tools=look_registry(), assembler=asm)
    if kept:
        #: The test's own session stands for the live one.
        engine.replay_sessions = frozenset({session})
    for words in ("what is on the table", "and the chairs", "thanks"):
        await engine.submit(Turn(text=words, session_id=session, via="voice",
                                 speaker="Ryan"))
        await engine.settle()
    return engine


SCRIPT = [[ToolCallDelta(id="c1", name="look", arguments_json="{}")],
          [TextDelta(text="A long table. ")], [TextDelta(text="Four chairs. ")],
          [TextDelta(text="Any time. ")]]


async def test_the_sealed_prefix_and_the_tools_are_stored_once_by_their_sha(tmp_path):
    with Store.open(tmp_path / "s.db") as store:
        await three_turns(store, SCRIPT)
        requests = gateway_rows(store, turn_rows.TURN_REQUEST_EVENT)
        texts = gateway_rows(store, turn_rows.PROMPT_TEXT_EVENT)
        #: A second process on the same store does not store them again.
        await three_turns(store, SCRIPT)
        again = gateway_rows(store, turn_rows.PROMPT_TEXT_EVENT)
    assert len(requests) >= 4
    systems = {r["messages"][0]["sha"] for r in requests}
    tools = {r["tools_sha"] for r in requests if r["tools_sha"]}
    kept = [(t["kind"], t["sha"]) for t in texts]
    assert sorted(kept) == sorted({("system", s) for s in systems}
                                  | {("tools", s) for s in tools})
    assert len(kept) == len(set(kept))
    for t in texts:
        if t["kind"] == "system":
            assert turn_rows.digest(t["text"]) == t["sha"]
        else:
            assert turn_rows.tools_digest(t["text"]) == t["sha"]
    assert {(t["kind"], t["sha"]) for t in again} == set(kept) and len(again) == len(kept)


async def test_each_requests_tail_is_on_its_row_and_replays_to_its_own_shas(tmp_path):
    with Store.open(tmp_path / "s.db") as store:
        engine = await three_turns(store, SCRIPT)
        requests = gateway_rows(store, turn_rows.TURN_REQUEST_EVENT)
        texts = {t["sha"]: t["text"] for t in gateway_rows(store, turn_rows.PROMPT_TEXT_EVENT)}
        sent = engine.gateway.requests
    assert len(requests) == len(sent)
    runs: dict[str, list[dict]] = {}
    for row, req in zip(requests, sent, strict=True):
        chain = runs.setdefault(row["run_id"], [])
        replayed = turn_rows.replay_request(row, texts, chain=chain)
        assert replayed is not None
        assert replayed["messages"] == json.loads(json.dumps(req.messages))
        got = live_shape.body_matches(row, messages=replayed["messages"],
                                      tools=replayed["tools"])
        assert got == {"system": True, "body": True}
        assert system_sha(replayed["messages"], replayed["tools"]) == row["system_sha"]
        chain.append(row)
    #: The tool round keeps what its run's first request carried.
    second = [r for r in requests if r["request_index"] == 2]
    assert second and second[0]["tail"]["keep"] >= 1
    first = [r for r in requests if r["request_index"] == 1 and r["run_id"] == second[0]["run_id"]]
    assert len(second[0]["tail"]["messages"]) < (len(first[0]["tail"]["messages"])
                                                 + len(second[0]["tail"]["messages"]))


async def test_a_row_without_the_text_is_rebuilt_not_replayed(tmp_path):
    with Store.open(tmp_path / "s.db") as store:
        await three_turns(store, SCRIPT)
        row = gateway_rows(store, turn_rows.TURN_REQUEST_EVENT)[0]
    assert turn_rows.replay_request(row, {}) is None
    legacy = {k: v for k, v in row.items() if k != "tail"}
    assert turn_rows.replay_request(legacy, {"x": "y"}) is None


async def test_a_secret_shaped_text_is_withheld_never_stored(tmp_path):
    key = "sk-ant-" + "Q" * 40
    with Store.open(tmp_path / "s.db") as store:
        asm = assembler(store)
        engine = RunEngine(store=store, gateway=Scripted([[TextDelta(text="No. ")]]),
                           broadcast=lambda *_: None, clock=ManualClock(1_000.0),
                           assembler=asm)
        engine.replay_sessions = frozenset({SESSION})
        await engine.submit(Turn(text=f"my key is {key}", session_id=SESSION, via="voice",
                                 speaker="Ryan"))
        await engine.settle()
        blob = json.dumps([r["json"] for r in store.query("ledger")], default=str)
        row = gateway_rows(store, turn_rows.TURN_REQUEST_EVENT)[0]
    assert key not in blob
    assert row["tail"]["messages"] is None
    assert row["tail"]["withheld"] == turn_rows.SECRET_WITHHELD
    assert turn_rows.build_prompt_text_row(kind="system", sha="s", text=key)["text"] is None
    assert not turn_rows.secret_shaped("Ryan: the token is on the shelf by the window")


def test_make_copy_still_keeps_the_boundary_and_the_seed_replaces_it(tmp_path):
    """The copy keeps the live boundary (it is a fact of the day); the seed
    replaces it with the one that held at the turn."""
    dump = a_day()
    db = tmp_path / "c.db"
    item = dump["populations"]["followup"][0]
    make_copy.build_copy(dump, db, before=item["ts"])
    turns, counts = live_shape.seed_turn(db, item, session=SESSION)
    with Store.open(db) as store:
        assert store.get("state", "day_boundary")["json"]["boundary_seq"] == 500
    assert counts["turns"] == 4 and [t["id"] for t in turns] == [501, 502, 503, 504]
    assert all(t["session_id"] == SESSION for t in turns)


async def test_a_sha_this_process_kept_is_never_looked_for_again(tmp_path, monkeypatch):
    """The process remembers what it stored, so a text is kept once however
    far back the store's own copy has fallen (the scan is the restart's
    check, bounded at `PROMPT_TEXT_SCAN`)."""
    monkeypatch.setattr(RunEngine, "PROMPT_TEXT_SCAN", 1)
    with Store.open(tmp_path / "s.db") as store:
        await three_turns(store, SCRIPT)
        kept = [(t["kind"], t["sha"]) for t in gateway_rows(store, turn_rows.PROMPT_TEXT_EVENT)]
    assert len(kept) == len(set(kept))


@pytest.mark.parametrize("session", ["reachy-iv", "bench-724-other"])
async def test_only_the_live_sessions_text_is_kept(tmp_path, session):
    """Planning's amend: the prefix text and the tail are kept for the LIVE
    session only (`rows.REPLAY_SESSIONS`, about 17 MB a day); the inner life's
    requests and any other session's keep their shas, store no text, and a
    bench replaying one can only say `rebuilt`."""
    assert turn_rows.REPLAY_SESSIONS == frozenset({"reachy"})
    with Store.open(tmp_path / "s.db") as store:
        await three_turns(store, SCRIPT, session=session, kept=False)
        requests = gateway_rows(store, turn_rows.TURN_REQUEST_EVENT)
        texts = gateway_rows(store, turn_rows.PROMPT_TEXT_EVENT)
    assert requests and texts == []
    for row in requests:
        assert row["tail"] is None
        assert row["messages"] and all(m["sha"] for m in row["messages"])
        assert row["body_sha"] and row["system_sha"]
        assert turn_rows.replay_request(row, {}) is None


async def test_the_live_session_keeps_its_text_by_default(tmp_path):
    with Store.open(tmp_path / "s.db") as store:
        await three_turns(store, SCRIPT, session="reachy", kept=False)
        requests = gateway_rows(store, turn_rows.TURN_REQUEST_EVENT)
        texts = gateway_rows(store, turn_rows.PROMPT_TEXT_EVENT)
    assert all(isinstance(r["tail"], dict) for r in requests)
    assert {t["kind"] for t in texts} == {"system", "tools"}
