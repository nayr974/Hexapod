"""Golden: the session store and the 04:00 boundary.

Ported from RRRobot `brain/tests/golden/test_session_store.py` and
`brain/tests/golden/test_reset.py` at commit `fae7481`.

Disposition: `test_session_store.py` 16 tests -- 4 carried, 2 re-derived, 10
dropped; `test_reset.py` 2 tests -- 2 carried. Full mapping in
`bench/13/golden/dispositions.tsv`.

`SessionStore` was a purpose-built object with `add_turn`, `message_log`,
`grep`, `bind_speaker` and a render-join. `docs/contracts/store.md` replaced
it with one generic store over declared tables -- `get`, `set`, `append`,
`query`, `day_boundary` -- and moved the turn-writing to
`brain.turn.RunEngine`. So each carried test asserts the same rule through
whichever of the two now owns it, and `tests/contract/test_store.py` holds
the schema conformance this file does not repeat.

The eight dropped tests are the speaker-binding render join
(`bind_speaker_render_join`, `unbound_speaker_falls_back_never_null`,
`binding_is_retroactive`, `grep_renders_label`,
`reset_preserves_pre_reset_bindings`, `epoch_scopes_bindings_no_stale_inherit`,
`purge_clears_bindings`, `render_kill_switch_off_returns_raw_speaker`) and
`read_only_db_without_table`. The `speaker_bindings` table exists
(`docs/contracts/store.md`) and `RunEngine.bind_speaker` / `label_for` write
and read it, but nothing joins it onto `turns` at read time, so the
retroactive-render rules those eight pin have no implementation to test.
That is a coverage gap, not a passing test; it is listed in
`docs/results/13-...`, Part C.

**Both halves of the scoping those tests named do now exist**, and neither is
the render join: task 34 Part C keys the binding on `<speaker_epoch>:<tag>`,
which is `epoch_scopes_bindings_no_stale_inherit`'s rule in the key rather
than in a join, and migration 0013 stores `seq_floor`, which is the mint
speaker gate's (`mind/intentions.speaker_is_ryan`,
`tests/rules/test_speaker_binding_seq_floor.py`). Note that `seq_floor` there
is the OPPOSITE of `binding_is_retroactive`: rendering an old turn's label
under a new name is a display choice, while quoting a person's words back to
them as verified is not, and s8 says the mint's binding must not reach back.
"""

from __future__ import annotations

import pytest
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import ManualClock, RunEngine, RunState, Turn

pytestmark = pytest.mark.asyncio


class ScriptedGateway:
    def __init__(self, text: str = "hi") -> None:
        self.text = text
        self.calls = 0

    def stream_turn(self, request):
        self.calls += 1
        return self._run()

    async def _run(self):
        if self.text:
            yield TextDelta(text=self.text)

    async def aclose(self) -> None:
        pass


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def make_engine(store, clock, text: str = "hi"):
    gateway = ScriptedGateway(text)
    frames: list[dict] = []
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=lambda session_id, frame: frames.append(dict(frame)),
        clock=clock,
    )
    return engine, gateway, frames


def turns_of(store, session_id: str) -> list[dict]:
    return store.query("turns", where={"session_id": session_id}, order="id asc")


# ==========================================================================
# turns: append-only, per-session seq
# ==========================================================================


async def test_turns_append_with_incrementing_seq(store, clock):
    """CARRIED from `test_session_store.py::test_turns_append_with_incrementing_seq`.

    RE-TARGETED writer: `SessionStore.add_turn(session, role, text, speaker=,
    via=)` became `RunEngine`'s own write (`docs/contracts/store.md`, the
    `turns` row), and `via` became `source`. The rule -- append-only, one
    incrementing sequence per session, the speaker and the channel kept on the
    row -- is the assertion.
    """
    engine, _gateway, _frames = make_engine(store, clock, "hi there")
    await engine.submit(Turn(text="hello", speaker="ryan", trigger="voice"))
    await engine.settle()
    await engine.submit(Turn(text="weather?", trigger="web", via="web"))
    await engine.settle()

    rows = turns_of(store, "reachy")
    assert [r["turn_seq"] for r in rows] == [1, 2, 3, 4]
    assert [r["role"] for r in rows] == ["user", "assistant", "user", "assistant"]
    assert rows[0]["speaker"] == "ryan" and rows[0]["source"] == "voice"
    assert rows[2]["source"] == "web"


async def test_seq_is_per_session(store, clock):
    """CARRIED from `test_session_store.py::test_seq_is_per_session`."""
    engine, _gateway, _frames = make_engine(store, clock)
    await engine.submit(Turn(text="a0", session_id="A"))
    await engine.settle()
    await engine.submit(Turn(text="b0", session_id="B"))
    await engine.settle()
    await engine.submit(Turn(text="a1", session_id="A"))
    await engine.settle()

    assert [r["turn_seq"] for r in turns_of(store, "A")] == [1, 2, 3, 4]
    assert [r["turn_seq"] for r in turns_of(store, "B")] == [1, 2]


async def test_message_log_filters_to_user_assistant(store, clock):
    """RE-DERIVED from `test_session_store.py::test_message_log_filters_to_user_assistant`.

    Decision: `docs/contracts/store.md` gives `turns.role` three values --
    `user`, `assistant`, `system` -- and puts tool I/O in its own `tool_calls`
    table rather than as a fourth role. RRRobot's `message_log` filtered
    `role IN ('user','assistant')` out of four; the same filter is one
    `query` here, and there is no `tool` role to exclude.
    """
    engine, _gateway, _frames = make_engine(store, clock)
    await engine.submit(Turn(text="u1"))
    await engine.settle()
    store.append(
        "turns",
        {"session_id": "reachy", "turn_seq": 99, "role": "system", "text": "injected ctx"},
        writer="test",
    )

    log = [r for r in turns_of(store, "reachy") if r["role"] in ("user", "assistant")]
    assert [r["role"] for r in log] == ["user", "assistant"]


async def test_fts_grep_finds_a_past_turn(store, clock):
    """RE-DERIVED from `test_session_store.py::test_fts_grep_finds_tool_output`.

    Decision: same one. RRRobot's `grep` searched `turns` including the `tool`
    rows -- "lcm_grep recalls tool I/O too". The contract's `turns_fts` is an
    external-content index over `turns` only (`brain/store/schema.sql:219-237`),
    and tool I/O lives in `tool_calls`, so the tool half has no index behind
    it. The half that survives -- FTS over the transcript -- is the
    assertion.
    """
    engine, _gateway, _frames = make_engine(store, clock)
    await engine.submit(Turn(text="ha.sh ma-play tidal track: Bohemian Rhapsody"))
    await engine.settle()

    hits = store.query("turns_fts", where={"turns_fts": "Bohemian"})
    assert len(hits) == 1 and "Bohemian" in hits[0]["text"]


# ==========================================================================
# the run ledger
# ==========================================================================


async def test_run_ledger_and_orphan_reconcile(store, clock):
    """CARRIED from `test_session_store.py::test_run_ledger_and_orphan_reconcile`.

    `docs/rules/brain-core.md` section 1, "Boot reconcile": non-terminal runs
    in the store become `error` at startup. Verbatim, and idempotent.
    """
    engine, _gateway, _frames = make_engine(store, clock)
    done, _ = await engine.submit(Turn(text="a finished turn"))
    await engine.settle()
    assert store.query("runs", where={"run_id": done}, order="id asc")[-1]["state"] == "FINAL"

    store.append(
        "runs",
        {"run_id": "r0000dangling", "session_id": "reachy", "state": RunState.STREAMING.stored},
        writer="test",
    )
    assert engine.reconcile_boot() == ["r0000dangling"]  # dangling -> error
    rows = store.query("runs", where={"run_id": "r0000dangling"}, order="id asc")
    assert rows[-1]["state"] == "ERROR" and rows[-1]["error"] == "boot-reconcile"
    assert (
        store.query("runs", where={"run_id": done}, order="id asc")[-1]["state"] == "FINAL"
    ), "a finished run is untouched"
    assert engine.reconcile_boot() == []  # idempotent


# ==========================================================================
# the 04:00 boundary
# ==========================================================================


async def test_reset_starts_new_session_keeping_old_turns(store, clock):
    """CARRIED from `test_session_store.py::test_reset_starts_new_session_keeping_old_turns`
    and `test_reset.py::test_reset_scopes_history_but_keeps_corpus`.

    `docs/rules/brain-core.md` section 9, "Boundary, not delete", verbatim:
    "Turns are RETAINED (the corpus is corpus-wide, never reset); history
    queries scope to turns at/after the boundary." RRRobot keyed the boundary
    on `sessions.reset_seq`; `docs/contracts/store.md` keys it on
    `state.day_boundary.boundary_seq`, and for the same recorded reason
    (`session.py:181`, "monotonic, unambiguous regardless of ms granularity").
    """
    engine, _gateway, _frames = make_engine(store, clock)
    await engine.submit(Turn(text="old turn", session_id="day1"))
    await engine.settle()

    row = store.day_boundary(writer="test", session_id="day2")
    boundary = row["json"]
    assert boundary["previous_session_id"] is None  # nothing had opened a session yet
    assert boundary["session_id"] == "day2"
    assert store.current_session_id() == "day2"

    await engine.submit(Turn(text="new turn", session_id="day2"))
    await engine.settle()

    # the old day's rows are still there -- a boundary, not a delete
    assert [r["text"] for r in turns_of(store, "day1")][0] == "old turn"
    assert [r["text"] for r in turns_of(store, "day2")][0] == "new turn"
    # ...and the boundary key scopes the new day
    after = store.query("turns", where={"id": {">": boundary["boundary_seq"]}}, order="id asc")
    assert [r["text"] for r in after][0] == "new turn"
    assert "old turn" not in [r["text"] for r in after]


async def test_the_boundary_key_is_the_max_turn_id_not_a_timestamp(store, clock):
    """CARRIED from `test_reset.py::test_reset_scopes_history_but_keeps_corpus`,
    second half. `docs/rules/brain-core.md` section 9, "Boundary key",
    verbatim: max seq, not a timestamp.
    """
    engine, _gateway, _frames = make_engine(store, clock)
    await engine.submit(Turn(text="one"))
    await engine.settle()
    highest = store.query("turns", order="id desc", limit=1)[0]["id"]

    record = store.day_boundary(writer="test")["json"]
    assert record["boundary_seq"] == highest
    assert isinstance(record["boundary_seq"], int)


async def test_reset_aborts_inflight_run(store, clock):
    """CARRIED from `test_reset.py::test_reset_aborts_inflight_run`.

    `docs/rules/brain-core.md` section 9, "Reset action": abort the in-flight
    run first ("verbatim minus respawn"). RRRobot's `TurnEngine.daily_reset`
    did the abort and the boundary in one call; here the store owns the
    boundary and the engine owns the abort, so the test does what the 04:00
    handler does -- abort, then boundary -- and asserts the same terminal.
    """
    import asyncio

    class Hanging(ScriptedGateway):
        async def _run(self):
            yield TextDelta(text="half a reply")
            await asyncio.Event().wait()

    gateway = Hanging()
    frames: list[dict] = []
    engine = RunEngine(
        store=store,
        gateway=gateway,
        broadcast=lambda s, f: frames.append(dict(f)),
        clock=clock,
    )
    run_id, _ = await engine.submit(Turn(text="tell me a long story"))
    await engine.drain()

    assert await engine.abort("reachy", run_id, reason="daily-reset") is True
    await engine.settle()
    store.day_boundary(writer="test")

    terminals = [f for f in frames if f["type"] == "run_state"]
    assert terminals == [
        {"type": "run_state", "run_id": run_id, "state": "aborted", "reason": "daily-reset"}
    ]
    assert engine._sessions["reachy"].active is None
