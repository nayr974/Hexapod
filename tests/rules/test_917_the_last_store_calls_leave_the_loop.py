"""BRIEF 917: the last holders named since 885's sampler leave the loop.

The hold lines of 12-09 (03:35Z to 16:38Z, 124 lines; 25 after the 905-911s
landings at 11:56Z) named these as still on the loop, each now moved by the
route its neighbours took:

* (1) store calls: `RestWatcher.tick`'s `state.rest` write and its ledger
  row (the store's writer, 798b); `Subconscious.run`'s warm guard, attention
  settle and cursor write, `pass_once`'s opening reads and its standing
  inputs (`asyncio.to_thread`, 490/618); `InnerLife._mull_attempt`'s two
  reads; `Brain.start`'s camera median; a census of every coroutine and loop
  callback (`store_call_census.py`) whose allowed roots are named below;
* (2) socket reads: the STT stream's read wrote the diarization row inline
  (now on the writer); the body socket checked an inbound frame (jsonschema,
  its first use an import) and decoded a large one on the loop;
* (3) `embed.load` is built at boot on a worker.

Each arm asserts the thread by 798's `on_the_loop`, not a duration.
"""

from __future__ import annotations

import asyncio
import json
import threading
from typing import Any

import pytest
from brain.store import Store
from brain.store.read_ahead import drain_store_writer, on_the_loop

from tests.rules.live_state import no_live_state_dir  # noqa: F401
from tests.rules.store_call_census import REPO, census
from tests.rules.test_playback_gates import clean_registries  # noqa: F401


class Where:
    """A callable that records which thread called it, then calls through."""

    def __init__(self, real: Any) -> None:
        self.real = real
        self.on_loop = 0
        self.off_loop = 0

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if on_the_loop():
            self.on_loop += 1
        else:
            self.off_loop += 1
        return self.real(*args, **kwargs)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-917.db") as handle:
        yield handle


# ---- (1) the rest watcher ------------------------------------------------------


@pytest.mark.asyncio
async def test_the_rest_watchers_state_write_is_made_off_the_loop(store, monkeypatch):
    """RED before 917: `tick` -> `RestScalar.save` -> `store.set` on the loop
    (12-09 13:19:11Z 285 ms, 13:39:11Z, 16:14:15Z)."""
    from brain.turn import ManualClock
    from brain.turn.gates import REST_STATE_KEY

    from tests.rules.test_rest_watcher import build

    watcher, scalar, _sent = build(ManualClock(1_000.0), store=store)
    sets = Where(store.set)
    monkeypatch.setattr(store, "set", sets)
    watcher.tick()
    await drain_store_writer()
    assert sets.on_loop == 0 and sets.off_loop == 1, (sets.on_loop, sets.off_loop)
    assert store.get("state", REST_STATE_KEY)["json"]["w"] == round(scalar.w, 4)
    assert scalar.rest_row() is not None


# ---- (1) the subconscious ----------------------------------------------------


@pytest.mark.asyncio
async def test_the_subconscious_run_and_pass_read_and_write_off_the_loop(store, monkeypatch):
    """RED before 917: `run`'s `check_warm`, `settle_attention` and
    `read_rows` (its cursor `write_state`), `pass_once`'s `_state` and
    `_standing` (`brief.read_inputs` -> `read_curiosities`) ran on the loop."""
    from tests.rules import test_753_the_subconscious_does_not_repeat_itself as t753

    mod = t753.sc()
    #: The pass's opening reads: `_pass_reads` since 917; before it, `_state`
    #: was called there itself (and is still read by `screen` on the loop:
    #: owed, the census's `Subconscious.run`).
    opening = "_pass_reads" if hasattr(mod.Subconscious, "_pass_reads") else "_state"
    fac, _gw, _box = t753._bench(store, [t753.thought("notice", 6, text=t753.WINDOW)])
    spies = {name: Where(getattr(mod.Subconscious, name))
             for name in ("check_warm", "settle_attention", "read_rows", opening,
                          "_standing")}
    for name, spy in spies.items():
        monkeypatch.setattr(mod.Subconscious, name,
                            (lambda s: lambda self, *a, **k: s(self, *a, **k))(spy))
    await t753._pass(fac, store, "the blinds are open")
    on = {n: s.on_loop for n, s in spies.items()}
    off = {n: s.off_loop for n, s in spies.items()}
    assert not any(on.values()), on
    assert all(off.values()), off


# ---- (1) the inner life's mull ----------------------------------------------------


def test_the_mulls_recent_lefts_and_last_step_are_read_off_the_loop(store, monkeypatch):
    """RED before 917: `_mull_attempt` read `recent_mull_lefts` and
    `last_step_goal` on the loop (235-1,286 ms, 12-09 04:12Z-05:52Z)."""
    from brain.mind_loop import inner_life

    from tests.rules import test_483_the_goal_step_timer_goes as t483

    recent = Where(inner_life.recent_mull_lefts)
    last = Where(inner_life.last_step_goal)
    monkeypatch.setattr(inner_life, "recent_mull_lefts", recent)
    monkeypatch.setattr(inner_life, "last_step_goal", last)
    clock = {"t": t483.seeded_wall(store)}
    faculty, _jobs, _sent = t483._loop(store, clock)
    asyncio.run(faculty.mull("act", now=clock["t"]))
    assert recent.on_loop == last.on_loop == 0, (recent.on_loop, last.on_loop)
    assert recent.off_loop >= 1 and last.off_loop >= 1


# ---- (2) the STT stream's read writes no row on the loop --------------------------


@pytest.mark.asyncio
async def test_the_diarization_row_inside_the_stt_read_is_written_off_the_loop():
    """RED before 917: `stt._read` -> `_on_message` -> ... ->
    `_record_diarization` -> the marks sink's `store.append`, inline in the
    STT stream's read (14:54:11Z 12-09, 204 ms)."""
    from brain.gateway_voice.marks import DIARIZATION_EVENT
    from brain.gateway_voice.stt import DIAR_ACCEPTED, StubSttEngine

    from tests.rules.test_diarization_silence import make_session

    rows: list[dict] = []
    sink = Where(rows.append)
    session = make_session(StubSttEngine(), rows)
    session.ledger = sink

    class Settled:
        diarization = DIAR_ACCEPTED
        diarization_reason = "2 of 2 words carried a speaker"
        diarization_empty = 0
        speaker_epoch = "f3484d44"

    session._record_diarization(Settled())
    await drain_store_writer()
    assert sink.on_loop == 0 and sink.off_loop == 1, (sink.on_loop, sink.off_loop)
    assert [r["event"] for r in rows] == [DIARIZATION_EVENT]


@pytest.mark.asyncio
@pytest.mark.usefixtures("clean_registries")
async def test_a_closed_socket_has_its_own_rows_written_when_its_close_returns():
    """RED before 917b: the close queued its final diarization record and its
    `mic_ingest` row on the store's writer and returned before either was
    made (the land refusal at `test_playback_gates`). The close now waits for
    its own rows, which are still made off the loop and in their old order.
    No drain here: `aclose` returning is the only event the test waits on."""
    from brain.gateway_voice.marks import DIARIZATION_EVENT

    from tests.rules.test_playback_gates import PCM_100MS, mic_socket

    rows: list[dict] = []
    on_loop: dict[str, bool] = {}

    def sink(row: dict, **_kw: Any) -> None:
        on_loop[row.get("event")] = on_the_loop()
        rows.append(row)

    session = mic_socket(rows)
    session.ledger = sink
    await session.on_binary(PCM_100MS)
    await session.aclose()
    events = [r.get("event") for r in rows]
    assert events[-2:] == [DIARIZATION_EVENT, "mic_ingest"], events
    assert on_loop[DIARIZATION_EVENT] is False and on_loop["mic_ingest"] is False, on_loop


# ---- (2) a large frame on the body's socket ----------------------------------------


def test_a_large_frame_on_the_body_socket_holds_the_loop_for_nothing(tmp_path, monkeypatch):
    """RED before 917: `/robot`'s `receive_json` decoded every frame on the
    loop and, with `debug_frames`, `frames.validate_in` walked it there (its
    first use importing jsonschema: 219-1,170 ms after three boots on 12-09).
    A 256 KiB frame is decoded and checked on a worker; the frame still
    reaches the dispatcher."""
    from brain.body import ConvergeState, Hub, build_app, frames
    from brain.body import server as body_server
    from fastapi.testclient import TestClient

    big = {"type": "chat.telepathy", "pad": "x" * (256 * 1024)}
    text = json.dumps(big)
    real_loads = json.loads
    loads_on_loop: list[int] = []

    def loads(s: Any, *a: Any, **k: Any) -> Any:
        if isinstance(s, str) and len(s) >= len(text) and on_the_loop():
            loads_on_loop.append(len(s))
        return real_loads(s, *a, **k)

    monkeypatch.setattr(json, "loads", loads)
    checks = BySize(frames.validate_in)
    monkeypatch.setattr(frames, "validate_in", checks)
    seen: list[str] = []
    real_dispatch = body_server.dispatch

    async def dispatch(engine, session_id, frame, **kw):
        seen.append(str(frame.get("type")))
        return await real_dispatch(engine, session_id, frame, **kw)

    monkeypatch.setattr(body_server, "dispatch", dispatch)
    store = Store.open(tmp_path / "hexapod.db")
    try:
        app = build_app(engine=object(), hub=Hub(),
                        converge=ConvergeState(store, clock=lambda: 1_000.0),
                        debug_frames=True, health=lambda: {"status": "ok"})
        with TestClient(app) as client, client.websocket_connect("/robot") as ws:
            while ws.receive_json()["type"] != "beeps":
                pass
            ws.send_text(text)
            ws.send_json({"type": "chat.telepathy"})
            ws.send_json({"type": "chat.telepathy"})
            # The event (917b): the large frame checked; the bound only keeps
            # a broken socket from hanging the suite.
            assert checks.large_checked.wait(timeout=60)
    finally:
        store.close()
    assert loads_on_loop == [], loads_on_loop
    assert checks.large == [False], checks.large  # the 256 KiB one, off the loop
    assert "chat.telepathy" in seen


class BySize:
    """`frames.validate_in`, recording whether each check ran on the loop,
    split by the frame's size (a `pad` field marks the large one)."""

    def __init__(self, real: Any) -> None:
        self.real = real
        self.large: list[bool] = []
        self.small: list[bool] = []
        self.large_checked = threading.Event()

    def __call__(self, frame: Any) -> Any:
        (self.large if "pad" in frame else self.small).append(on_the_loop())
        if "pad" in frame:
            self.large_checked.set()
        return self.real(frame)


def test_a_small_frame_on_the_body_socket_reaches_the_dispatcher_with_no_hop(
        tmp_path, monkeypatch):
    """RED before 917b: 917 checked EVERY inbound frame on a worker, so each
    small frame took a thread hop between its read and `dispatch`, and a close
    in that hop cancelled a frame already read (`test_body_telemetry`'s socket
    test lost its touch, 1 run in 25 alone and once in the seam set). A small
    frame is checked on the loop (its checker built at connect), as before
    917; only a frame of `LARGE_FRAME_CHARS` or more goes to a worker."""
    from brain.body import ConvergeState, Hub, build_app, frames
    from fastapi.testclient import TestClient

    checks = BySize(frames.validate_in)
    monkeypatch.setattr(frames, "validate_in", checks)
    store = Store.open(tmp_path / "hexapod.db")
    try:
        app = build_app(engine=object(), hub=Hub(),
                        converge=ConvergeState(store, clock=lambda: 1_000.0),
                        debug_frames=True, health=lambda: {"status": "ok"})
        with TestClient(app) as client, client.websocket_connect("/robot") as ws:
            while ws.receive_json()["type"] != "beeps":
                pass
            ws.send_json({"type": "chat.telepathy"})
            ws.send_text(json.dumps({"type": "chat.telepathy",
                                     "pad": "x" * (256 * 1024)}))
            # The event: the large frame (read after the small one) checked.
            # The bound only keeps a broken socket from hanging the suite.
            assert checks.large_checked.wait(timeout=60)
    finally:
        store.close()
    assert checks.small == [True], checks.small
    assert checks.large == [False], checks.large


# ---- (3) first-use loads at boot, on a worker -------------------------------------


def test_the_embedder_and_the_camera_median_are_built_on_a_worker_at_boot():
    """RED before 917: `Brain.start` called `self._build_embedder()` (its
    `embed.load`, onnxruntime's session: 201-222 ms of CPU at three boots on
    12-09) and `look_median_ms(self.store)` (205 ms, 12:13:57Z) on the loop.
    `Brain.start` is a census BOOT root, so its two moved calls are pinned
    here by its source."""
    import ast
    import inspect
    import textwrap

    from brain.app import Brain

    tree = ast.parse(textwrap.dedent(inspect.getsource(Brain.start)))
    threaded: set[str] = set()
    inline: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
        if name == "to_thread" and node.args:
            first = node.args[0]
            threaded.add(getattr(first, "attr", getattr(first, "id", "")))
        elif name in ("_build_embedder", "look_median_ms"):
            inline.add(name)
    assert inline == set(), inline
    assert {"_build_embedder", "look_median_ms"} <= threaded, threaded


# ---- (1) the census ------------------------------------------------------------

#: BOOT: runs once in the start or the lifespan, before the robot's socket
#: carries a turn; its store work is the start's own (the store socket, the
#: views' attach, the start rows). The two boot holders the hold lines named
#: (`embed.load`, `look_median_ms`) left it in 917 and are pinned above.
BOOT = "boot: once, before a turn; its named holders left in 917"
#: TURN: the turn's own path. Its reads run inside the read-ahead's
#: `serving()` (521: the conftest guard fails any test whose read there
#: misses what was read ahead) and its appends are the turn's ordered rows;
#: no hold line since 12-09 11:56Z named one. A hold that names one moves it.
TURN = "the turn's path: served reads and its own rows; no hold named it after 11:56Z"
#: OWED: reaches a store call on the loop and no hold line since 885's
#: sampler named it at or over 200 ms after the 12-09 11:56Z landings. Named
#: here so the list only shrinks: a hold line naming it moves it by this
#: brief's routes (the read on `asyncio.to_thread`, the write on the writer).
OWED = "owed: on the loop, unnamed by any hold after 11:56Z; moves when one names it"
#: 917: `run`'s reads are taken on workers (`fetch_rows`, `offer_reads`,
#: `read_rows`); the census still sees `offer`'s and `present`'s in-line
#: branches, taken only by a caller that hands no reads.
FALLBACK = "917: reads handed in from a worker; the in-line branch is a caller's without"
#: 906/809: inside `serving()` every agenda load is handed what its worker
#: loaded ahead.
SERVED_906 = "906/809: served by the moment's worker's read-ahead"
#: 618: `_land` awaits `_file` on a worker for every item.
FILED_618 = "618: `_file` awaited on a worker; `_landed` writes only for no item"

ALLOWED: dict[str, str] = {
    "activities.Activities._play_refused": OWED,
    "activities.Activities.start": OWED,
    "activities.Activities.stop": OWED,
    "afterthought.Afterthought._run": TURN,
    "api._antennas_write": OWED,
    "api._robot_action": OWED,
    "api._sfx_level_write": OWED,
    "app.Brain._lifespan": BOOT,
    "app.Brain._reseal_regions": OWED,
    "app.Brain._seal_before_warm": OWED,
    "app.Brain._start_store_socket": BOOT,
    "app.Brain._verify_engine_boot": BOOT,
    "app.Brain.health_off_the_loop": OWED,
    "app.Brain.reseal_history": OWED,
    "app.Brain.start": BOOT,
    "app.Brain.summarise_history": OWED,
    "app.Brain.warm_prefix": OWED,
    "app.Brain.warm_store_reads": BOOT,
    "base.IntegrationRunner.probe_once": OWED,
    "boot_probes.BootProbes.tick": OWED,
    "briefing_music.MusicJobs.record_change": OWED,
    "briefing_music.MusicJobs.tick_scrobble": OWED,
    "curiosity_answers.AnswerJudge.sweep": OWED,
    "engine.RunEngine._answer_after_calls": TURN,
    "engine.RunEngine._answer_presence_wake_inner": TURN,
    "engine.RunEngine._answer_silent": TURN,
    "engine.RunEngine._confirm_presence_wake": TURN,
    "engine.RunEngine._drive_turn": TURN,
    "engine.RunEngine._enrol_provisionally": TURN,
    "engine.RunEngine._execute_tool": TURN,
    "engine.RunEngine._finalize": TURN,
    "engine.RunEngine._one_request": TURN,
    "engine.RunEngine._prepare_recall": TURN,
    "engine.RunEngine._promote": TURN,
    "engine.RunEngine._retry_without_directive": TURN,
    "engine.RunEngine._run_speculation": TURN,
    "engine.RunEngine._settle_asked": TURN,
    "engine.RunEngine._speculative_recall": TURN,
    "engine.RunEngine._stall_line": TURN,
    "engine.RunEngine._stream": TURN,
    "engine.RunEngine._stream_continuous": TURN,
    "engine.RunEngine._stream_first_clause_hold": TURN,
    "engine.RunEngine._stream_his": TURN,
    "engine.RunEngine._stream_one_request": TURN,
    "engine.RunEngine._stream_paced": TURN,
    "engine.RunEngine._submit": TURN,
    "engine.RunEngine._tool_loop": TURN,
    "engine.RunEngine.abort": TURN,
    "exchange_appraisal.ExchangeAppraiser._appraise": OWED,
    "exchange_appraisal.ExchangeAppraiser._call": OWED,
    "findings.backfill": OWED,
    "findings.embed_rows": OWED,
    "gates.GateStack._addressed_late": TURN,
    "gates.GateStack._classify": TURN,
    "gates.GateStack._decide": TURN,
    "gates.GateStack._dismissal_confirmed": TURN,
    "gates.GateStack.decide": TURN,
    "health.HealthMonitor.health": OWED,
    "inner_life.InnerLife._daily_goal_step": OWED,
    "inner_life.InnerLife._glance": OWED,
    "inner_life.InnerLife._held_goal_propose": OWED,
    "inner_life.InnerLife._held_goal_step": OWED,
    "inner_life.InnerLife._idle_goal_step": OWED,
    "inner_life.InnerLife._mull": OWED,
    "inner_life.InnerLife._pass": OWED,
    "inner_life.InnerLife.mull": OWED,
    "inner_life.InnerLife.run": OWED,
    "l4._follow": TURN,
    "l4._words": TURN,
    "l4.interpret": TURN,
    "last_bid.TakeUpWatch.take_up": OWED,
    "line_repeat.line_vectors": OWED,
    "loop.MindLoop.run_propose": OWED,
    "loop.MindLoop.tick_appraise": OWED,
    "memory._query_vector": OWED,
    "moment.MomentTask._tick_read_ahead": SERVED_906,
    "nightly.NightlyWindow._finding_vectors": OWED,
    "nightly.NightlyWindow._page_vectors": OWED,
    "nightly.NightlyWindow._scene_vectors": OWED,
    "perform._words": TURN,
    "prelude.rebuild_prelude_and_rewarm": OWED,
    "recall.embed_turn": OWED,
    "reflective.ReflectiveJobs._belief_once": OWED,
    "reflective.ReflectiveJobs._reading_once": OWED,
    "reflective.ReflectiveJobs._rearm_off_loop": OWED,
    "reflective.ReflectiveJobs.run_asked": OWED,
    "registry.ToolRegistry.execute": TURN,
    "residents.extract_intents": OWED,
    "say.SayTask._land": FILED_618,
    "session.VoiceSession._maybe_second_pass": TURN,
    "session.VoiceSession._speculate": TURN,
    "subconscious.Subconscious._chain": OWED,
    "subconscious.Subconscious._look": OWED,
    "subconscious.Subconscious.pass_once": OWED,
    "subconscious.Subconscious.run": FALLBACK,
    "submit.submit": TURN,
}

#: The roots 917 cleared: none of them may come back.
CLEARED = ("rest_watch.RestWatcher.run", "inner_life.InnerLife._mull_attempt")


def test_no_new_loop_run_code_reaches_a_store_call():
    """RED before 917: `RestWatcher.run` -> `tick` -> hands the store to
    `save`; `InnerLife._mull_attempt` -> `recent_mull_lefts`,
    `last_step_goal`. A new route from a coroutine or loop callback to a
    store call reddens this until it is moved or named above."""
    assert census(ALLOWED) == []


def test_every_allowed_root_still_reaches_the_store():
    """The list only shrinks: a root that no longer reaches a store call is
    taken off it, so the census keeps seeing what is still owed."""
    reached = {line.split(" ")[1] for line in census({})}
    assert set(ALLOWED) - reached == set()
    assert not reached & set(CLEARED), reached & set(CLEARED)


def test_the_census_reddens_with_one_store_call_restored():
    """The census is not blind: the rest watcher's write put back on the
    loop is found."""
    rel = "brain/src/brain/body/rest_watch.py"
    src = (REPO / rel).read_text()
    moved = "write_off_the_loop(self.rest.save, self.store, row=self.rest.snapshot())"
    assert moved in src
    got = census(ALLOWED, {rel: src.replace(moved, "self.rest.save(self.store)")})
    assert any("rest_watch.RestWatcher.run" in line for line in got), got
