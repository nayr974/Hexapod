"""`tools/quiet_gate.py`: every clause driven to OPEN and to SHUT.

WHY THIS FILE EXISTS. The four-clause quiet gate has been written four times
and each copy was lost to its bench, so each rewrite re-learned the same faults
(task 55 C.1's dead engine reading as quiet; task 56's `LIKE '%tier a%'` that
matched the priority system working; task 71's count of historical PENDING rows;
2026-09-24's empty bound; 2026-09-26's wrong-port `000`). The gate is now a repo
tool and these are its receipts, promoted from
`bench/112/gx10-1/quiet_gate_receipts.py`, whose own output is
`bench/112/gx10-1/quiet_gate_receipts.txt`.

FOUR PROPERTIES THIS FILE KEEPS, each one a rule it would otherwise break:

1. EVERY CASE IS DRIVEN THROUGH THE ENTRY POINT: `quiet_gate.main(argv)`, argv
   in and exit code out, never by calling a clause function. "A gate is driven
   through its entry point" (CLAUDE.md, the empty-bound trap, 2026-09-24: a gate
   called directly, bypassing its argument parsing, ran its serve-line clause at
   `''` and counted all 16 historical rows as current). The only functions
   called directly are `tier_a_url_from_argv` and `read_engine_argv`, which are
   the argv reader's own unit tests, and the argv reader is PURE for exactly
   that reason.

2. EVERY FIXTURE ROW IS BUILT BY CALLING THE WRITER. `runs` rows go through
   `RunEngine._append_run_row` into a real `Store`, so the column set, the
   `state` spelling (`RunState.stored`) and the `ts` format are the writer's.
   The `error` strings are built by calling the gateway's own factories
   (`_map_transport`, `_engine_error`, `_Ambient.error`) and, for `AmbientHeld`,
   the raise site itself (`ModelGateway._check_ambient_hold`). Never a
   hand-written dict shaped like the row: on 2026-09-26 eleven console readers
   were green against fixtures that shared the reader's invented spelling, and
   the one series whose test imported the writer was the one that worked.
   TWO THINGS ARE HAND-WRITTEN, and both are named where they are used:
     * `error_text`, the `f"{type(exc).__name__}: {exc}"` expression at
       `brain/src/brain/turn/engine.py:2663` -- there is no function to call.
       `test_the_hand_written_error_format_is_still_the_writers_own` asserts the
       expression is still in the writer's source, which is the check the bench
       harness ran against the live store's own rows and cannot be run here
       without depending on the live box.
     * the `UPDATE runs SET ts` in `_store_with_a_coarse_ts_column`, which
       truncates a WRITER-WRITTEN stamp to drive the bound self-test's refusal.
       No writer produces a malformed column.

3. EVERY FIXTURE SITS WHERE A RIGHT GATE AND A WRONG GATE DISAGREE, never where
   they agree, "because the tidiest input usually does" (CLAUDE.md, task 112
   group 5). The wrong gate is named in each test and its reading is ASSERTED,
   not described: `_wrong_shape` runs the SQL the wrong gate would have run and
   the test asserts it answers differently. The three wrong shapes are the ones
   that really shipped (W1, W2, W3 below).

4. IT IS HERMETIC. No test probes the live engine, reads the live store or asks
   the live docker. `_no_live_docker` is autouse and makes any unstubbed docker
   call an error, so a test that forgets its stub fails instead of quietly
   measuring the box; servers bind `127.0.0.1` on an ephemeral port and are
   stopped by the handle the test holds, never by a pattern; the argv samples
   are captured text. A gate that fails on the environment trains the push past
   it (CLAUDE.md, the `date.today()` incident).

PROCESS-WIDE STATE THIS FILE TOUCHES, swapped and restored by its own fixtures
(CLAUDE.md, `test_playback_gates.py`'s leak, 2026-09-25):
  * `brain.speech_onset`'s writer singleton, because `_append_run_row` taps it
    on every transition and one fixture deliberately ends on PENDING, which
    would leave the process's onset state bound busy for whatever ran next.
    Swapped with `set_writer`, the tree's own idiom.
  * `quiet_gate._docker`, the module's one subprocess chokepoint.
Both are `monkeypatch`/fixture swaps, restored in every order; `make
test-orders` is what would catch it if they were not.

THE OUTBOUND-SOCKET GUARD. `tests/conftest.py` blocks outbound sockets, and
these tests start HTTP servers. The resolution is the mechanism the guard
itself documents: this file's path is in `NET_ALLOWLIST` with its reason. That
is not a weakening -- an allowlisted test may still reach only a loopback port
THIS process bound, so the entry cannot let a test here touch a live engine,
and `test_the_probe_of_a_dead_port_is_not_the_same_answer_as_a_non_200` proves
the dead-port idiom still works under it.
"""

from __future__ import annotations

import ast
import contextlib
import datetime as dt
import http.server
import importlib.util
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import tokenize
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from brain.gateway.errors import AmbientHeld
from brain.gateway.gateway import ModelGateway, _Ambient, _engine_error, _map_transport
from brain.store.store import Store
from brain.turn.engine import WRITER as ENGINE_WRITER
from brain.turn.engine import RunEngine
from brain.turn.states import RunState
from brain.turn.turns import Run, Turn, new_run_id

from brain import engine_boot, speech_onset

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = REPO_ROOT / "tools" / "quiet_gate.py"
#: The engine source OF THE WRITER THAT RAN, not of this tree: the venv
#: installs `brain` editable, so under a worktree the imported writer is a
#: different file from `REPO_ROOT/brain/...`, and the expression this file
#: reproduces by hand must match the writer that built its fixtures.
ENGINE_SOURCE = Path(sys.modules[RunEngine.__module__].__file__).resolve()


def _load_gate():
    """Load the tool BESIDE THIS FILE, by path, and not from anywhere else.

    This is also the proof that a run in a worktree exercised the worktree's
    gate: the module is loaded from `parents[1]/tools/quiet_gate.py`, so it is
    the copy in the same tree as this test and cannot silently be the live
    tree's (the "agreement with itself about the wrong environment" fault,
    CLAUDE.md task 106 D). It is deliberately not registered in `sys.modules`:
    the object belongs to this file.
    """
    spec = importlib.util.spec_from_file_location("quiet_gate_under_test", TOOL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GATE = _load_gate()

#: 399: the gate has NO default container -- the name is the brain's pin,
#: `BRAIN_ENGINE_CONTAINER`, read by `tools/engine_pin.py` and refused when
#: absent (`tests/test_399_engine_pin.py` drives that read for real). The arms in
#: this file are about the clauses, and their env files are about clause 4, so the
#: pin is answered here with the container they were written against.
TEST_CONTAINER = "qwen38-flash"


@pytest.fixture(autouse=True)
def _the_pin_names_the_test_container(monkeypatch):
    stub = SimpleNamespace(OK=0, read_pin=lambda path: (0, TEST_CONTAINER, "fixture pin"))
    monkeypatch.setattr(GATE, "_engine_pin", lambda: stub)


# --------------------------------------------------------------- argv samples
#
# CAPTURED, AND THE CUTOVER HAS HAPPENED. The token sequence below was captured,
# not typed: `docker inspect --format '{"path": {{json .Path}}, "args": {{json
# .Args}}}' qwen38-flash` on gx10-1, 2026-09-26T12:51:59Z.
# `--gpu-memory-utilization 0.700` WAS pending when this table was written -- the
# live engine served 0.753 from 2026-09-23T01:53:06Z -- and this comment said so
# in the future tense until 2026-10-03. THE CUTOVER RAN ON 2026-10-02: the engine
# started at 20:54:59.952887951Z and its routes came up at 21:04:51.204037161Z,
# and the live container's argv now carries 0.700 (`docker inspect qwen38-flash`,
# re-read 2026-10-03; 43 argv tokens, `--gpu-memory-utilization` = 0.700). So the
# table's value is the SERVING value and no longer a proposal, and the
# 0.753 -> 0.700 delta reviewed in deploy/model-performance-d9d10/live_plan.py is
# landed. A comment in the future tense about a thing that has happened is a
# citation that has decayed, which is why this one is now in the indicative.
# IT CHANGES NOTHING BELOW, and that is the point of recording it here rather
# than touching the table: this is a PARSER FIXTURE over captured argv samples
# and NEVER a call to the live docker, exercised for the --host/--port it carries
# and for the JSON blob sitting in it as one token. No test below asserts the
# utilisation value, so the file still passes on a box with no engine, and
# nothing here should be rewritten to ask the box what it is serving.

LIVE_ENGINE_ARGV: list[str] = [
    "vllm", "serve", "local-inference-lab/Qwen3.8-Flash-Next-NVFP4",
    "--enable-prompt-tokens-details", "--served-model-name", "qwen3.8-flash-next",
    "--tensor-parallel-size", "1", "--gpu-memory-utilization", "0.700",
    "--max-num-seqs", "4", "--max-num-batched-tokens", "2048",
    "--max-model-len", "262144", "--kv-cache-dtype", "fp8",
    "--mamba-ssm-cache-dtype", "bfloat16", "--load-format", "safetensors",
    "--safetensors-load-strategy", "lazy", "--enable-chunked-prefill",
    "--reasoning-parser", "qwen3", "--enable-auto-tool-choice",
    "--tool-call-parser", "qwen3_coder", "--distributed-executor-backend", "mp",
    "--compilation-config",
    '{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY","cudagraph_capture_sizes":[1,2,3,4]}',
    "--scheduling-policy", "priority", "--enable-log-requests",
    "--mm-processor-cache-gb", "0", "--host", "127.0.0.1", "--port", "18300",
]

#: The same box's RETAINED container (`qwen38-flash-retained-654c40bdb5f6`,
#: exited 3 days ago), captured in the same call. A second real sample, so the
#: table is not one engine's argv wearing the authority of a format. Its 41
#: tokens are the 43 above without `--mm-processor-cache-gb 0`, which is how it
#: is reproduced here rather than copied a second time; the length is asserted
#: because a derivation that silently stopped matching the capture would be a
#: sample of nothing.
#: Because it is DERIVED from the list above it carries 0.700 too, which is an
#: ANACHRONISM for this sample and stated as one: the retained container itself
#: ran 0.753, and it exited before the 2026-10-02 cutover that made 0.700 the
#: serving value. Nothing here reads that token, so the derivation stays honest
#: about shape, which is all it is a sample of.
RETAINED_ENGINE_ARGV: list[str] = [
    t for t in LIVE_ENGINE_ARGV if t not in ("--mm-processor-cache-gb", "0")
]
assert len(LIVE_ENGINE_ARGV) == 43 and len(RETAINED_ENGINE_ARGV) == 41

#: `docker inspect`'s own stdout for the live container, verbatim in shape: the
#: `--format` string is a JSON object, so this is what `read_engine_argv`
#: parses.
LIVE_INSPECT_STDOUT = json.dumps(
    {"path": LIVE_ENGINE_ARGV[0], "args": LIVE_ENGINE_ARGV[1:]}
) + "\n"


def _argv_without(argv: list[str], flag: str) -> list[str]:
    """`argv` with `--flag` and its value removed. Used to build a sample the
    reader must REFUSE, out of the one it accepts, so the two differ by exactly
    the thing under test."""
    out: list[str] = []
    skip = False
    for token in argv:
        if skip:
            skip = False
            continue
        if token == flag:
            skip = True
            continue
        out.append(token)
    return out


def _argv_with_port(argv: list[str], port: int) -> list[str]:
    """`argv` with its port replaced, so a test can point the captured sample
    at a server it started itself. Asserts the substitution happened: a sample
    that stopped carrying `--port` would otherwise make the test vacuous."""
    assert "--port" in argv, "the captured sample must carry --port"
    out = list(argv)
    out[out.index("--port") + 1] = str(port)
    return out


# --------------------------------------------------------- the writer, called

_APPEND_RUN_ROW = RunEngine._append_run_row


class _EngineShim:
    """Exactly the two attributes `_append_run_row` reads off `self`
    (`brain/src/brain/turn/engine.py:4924-4961`, `WRITER` at `:316`). The row
    dict, the `state.stored` spelling and the `ts` stamp are the writer's."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.writer = ENGINE_WRITER


def write_run_row(store: Store, run: Run, state: RunState) -> None:
    _APPEND_RUN_ROW(_EngineShim(store), run, state)


def new_run(session: str = "fixture-quiet-gate", trigger: str = "voice") -> Run:
    """A run on a FIXTURE session id. Never `reachy`: the live session is not a
    bench, and a population about Ryan's turns excludes bench sessions."""
    turn = Turn(text="", session_id=session, trigger=trigger)
    return Run(run_id=new_run_id(), session_id=session, turn=turn,
               generation=0, started_at=0.0)


def error_text(exc: BaseException) -> str:
    """HAND-WRITTEN, and the only such expression here: the one statement that
    turns an exception into `runs.error`, `engine.py:2663` (and `:2426`,
    `:2791`, `:3106`). There is no function to call.
    `test_the_hand_written_error_format_is_still_the_writers_own` is what keeps
    it honest."""
    return f"{type(exc).__name__}: {exc}"


def connect_error() -> BaseException:
    """`TierUnavailable: tier a is not answering: ...` -- gateway.py:1266."""
    return _map_transport(httpx.ConnectError("[Errno 111] Connection refused"),
                          tier="a", deadline_s=None)


def transport_error() -> BaseException:
    """`TierUnavailable: tier a dropped the connection: ...` -- gateway.py:1274."""
    return _map_transport(httpx.ReadError("peer closed connection"),
                          tier="a", deadline_s=None)


def ambient_aborted() -> BaseException:
    """The gateway's own `AmbientAborted`, message and all (gateway.py:360-367).

    Its message CONTAINS the words "tier a", which is why a `LIKE '%tier a%'`
    gate held shut indefinitely (task 56).
    """
    amb = _Ambient("stream_turn", SimpleNamespace(
        tier="a", priority=1, tags={"consumer": "appraiser"}))
    amb.abort("voice")
    return amb.error()


class _SpeakingHold:
    """The yield rule's valve, saying the robot is speaking."""

    reason = "the robot is speaking"

    def held(self) -> bool:
        return True

    def note_held(self, who: str) -> None:
        pass


def ambient_held() -> BaseException:
    """`AmbientHeld` from THE RAISE SITE (`gateway.py:646-650`), not retyped.

    There is no factory for this message, so the raise site is driven: the only
    attribute `_check_ambient_hold` reads off `self` is `ambient_hold`.
    """
    req = SimpleNamespace(tier="a", priority=1, tags={"consumer": "appraiser"})
    try:
        ModelGateway._check_ambient_hold(
            SimpleNamespace(ambient_hold=_SpeakingHold()), req)
    except AmbientHeld as exc:
        return exc
    raise AssertionError("the gateway's own hold did not raise AmbientHeld")


# ----------------------------------------------------------------- the wrong gates
#
# The shapes that really shipped. Each test that uses one asserts it DISAGREES
# with the gate, so the fixture is known to discriminate. W4 is declared inline
# in the malformed-stamp test, where its own premise has to be set up first.

W1_COUNT_PENDING_ROWS = (
    "SELECT count(*) FROM runs WHERE state IN ('PENDING','STREAMING') AND ts >= :bound"
)
W2_ANY_TERMINAL_ROW_IS_DONE = (
    "SELECT count(DISTINCT run_id) FROM runs WHERE ts >= :bound AND run_id NOT IN "
    "(SELECT run_id FROM runs WHERE state IN ('FINAL','SILENT','ABORTED','ERROR'))"
)
W3_LIKE_TIER_A = (
    "SELECT count(*) FROM runs WHERE state='ERROR' AND ts >= :serve AND error LIKE '%tier a%'"
)
#: THE CLAUSE-5 SHAPE THAT SHIPPED AND WAS WRONG UNTIL 2026-10-13: every
#: `role='user'` row is Ryan's. Migration 0020 gave the social layer
#: `role='user'` rows with `source='social'` -- the ROBOT'S OWN impulses -- so
#: this `max(ts)` names the robot's last remark whenever the robot spoke after
#: he did, which on gx10-1's live store that day was 31 of the 100 rows.
W5_EVERY_USER_ROW_IS_HIS = (
    "SELECT max(ts) FROM turns WHERE role = 'user'"
)


def _wrong_shape(db: Path, sql: str, **params: object) -> int:
    """What a wrong gate would have read off the same fixture."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    try:
        return int(con.execute(sql, params).fetchone()[0])
    finally:
        con.close()


def _sqlite_answer(sql: str) -> int:
    """A comparison asked of SQLite itself, with literals and no rows.

    Traps 1, 2 and 3 all present as a comparison that DOES NOT COMPARE, and
    whether they bite today's rows depends on what the store happens to hold
    (on 2026-09-26 the newest `runs` row was 17 h old, so two of the traps read
    0 exactly like a working bound). Asked as literals, the trap IS the
    expected answer, on any box and on any day.
    """
    con = sqlite3.connect(":memory:")
    try:
        return int(con.execute(sql).fetchone()[0])
    finally:
        con.close()


def _right_and_wrong_bound_counts(db: Path, raw: str, normalised: str) -> tuple[int, int]:
    """The ERROR rows a raw bound admits, against the ones the gate's own
    normalised bound admits. Trap 1, 2 and 3 all present as a comparison that
    does not compare, so the comparison is asked of SQLite directly."""
    sql = "SELECT count(*) FROM runs WHERE state='ERROR' AND ts >= :bound"
    return (_wrong_shape(db, sql, bound=raw), _wrong_shape(db, sql, bound=normalised))


# --------------------------------------------------------------------- servers


class _FixedStatus(http.server.BaseHTTPRequestHandler):
    """Answers every GET with one status and no body."""

    status = 200

    # `do_GET` is BaseHTTPRequestHandler's own spelling, not ours to rename.
    def do_GET(self) -> None:
        self.send_response(self.status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args: object) -> None:
        """Silent: a test's server log is noise, and a request line can carry
        a path somebody typed."""


@contextlib.contextmanager
def answering(status: int = 200):
    """A server on `127.0.0.1` and an EPHEMERAL port, stopped by the handle.

    `127.0.0.1`, never `0.0.0.0`: "a server a bench or a task brings up binds
    to the one address its consumer is on" (CLAUDE.md). Stopped by the object
    this function holds, never by a pattern -- `pkill -x` killed the live
    transcriber for 22 s on 2026-09-25.
    """
    handler = type("_Answering", (_FixedStatus,), {"status": status})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True,
                              name=f"quiet-gate-test-{status}")
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def dead_port() -> int:
    """A port nothing listens on, and one THIS process bound -- which is what
    makes it reachable under the outbound-socket guard and what proves nothing
    else was there (`tests/conftest.py`, `_bound_here`)."""
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


# -------------------------------------------------------------------- fixtures


@pytest.fixture(autouse=True)
def _own_onset_writer(tmp_path):
    """Swap the process's speech-onset writer, and put it back.

    `_append_run_row` taps `speech_onset.writer().note_run_state` on every
    transition (`engine.py:4942-4944`), and `_store_shut_on_a_new_pending`
    deliberately ends on PENDING -- which would leave the process's onset state
    bound busy for whatever test ran next, exactly the defect
    `test_playback_gates.py` left for `test_yield.py` in two of three shuffled
    orders (CLAUDE.md, 2026-09-25). `set_writer` is the tree's own idiom for
    it (`tests/rules/test_playback_gates.py:542-552`).
    """
    previous = speech_onset.set_writer(
        speech_onset.OnsetWriter(str(tmp_path / "speech-onset.json")))
    try:
        yield
    finally:
        speech_onset.set_writer(previous)


@pytest.fixture(autouse=True)
def _no_live_docker(monkeypatch):
    """No test reaches the live docker; one that tries FAILS.

    The gate's whole subprocess surface is `_docker`, so this is the one seam.
    A test that needs an argv or a serve line installs its own stub over this
    one and `monkeypatch` restores both in order. Without this fixture a test
    that forgot `--serve-since` would quietly measure the box and pass on
    gx10-1 alone -- and a test that depends on the live box is the fault this
    file is under instruction to avoid.
    """
    def _refuse(args: list[str], timeout: float):
        raise AssertionError(
            "a test reached the live docker: docker " + " ".join(str(a) for a in args[:2]))

    monkeypatch.setattr(GATE, "_docker", _refuse)


@pytest.fixture(scope="module")
def tier_a_ok():
    """One server answering 200, used as Tier A, STT and TTS by the store
    tests, so that THE OTHER THREE CLAUSES ARE OPEN and an exit code of 1 is
    attributable to the clause under test."""
    with answering(200) as url:
        yield url


@pytest.fixture
def all_open(tier_a_ok):
    """The argv that makes clauses 3 and 4 OPEN without touching the box."""
    return ["--tier-a-url", tier_a_ok, "--stt-url", tier_a_ok, "--tts-url", tier_a_ok]


# ------------------------------------------------------------- the entry point

EARLY = "2026-01-01T00:00:00.000Z"


def run_gate(capsys, argv: list[str]) -> tuple[int, dict | None]:
    """`main(argv)` -> `(exit code, the printed JSON)`. The entry point, and
    nothing but: argv in, exit code out. argparse's own `SystemExit` is an exit
    code too, which is how the usage cases are read."""
    try:
        code = int(GATE.main(["--json", *argv]))
    except SystemExit as exc:
        code = 2 if exc.code is None else int(exc.code)
    out = capsys.readouterr().out
    start = out.find("\n{\n")
    payload = None
    if start >= 0:
        with contextlib.suppress(json.JSONDecodeError):
            payload = json.loads(out[start + 1:])
    return code, payload


def run_gate_text(capsys, argv: list[str]) -> tuple[int, str]:
    """`main(argv)` -> (exit code, everything it PRINTED). The same entry point
    as `run_gate`; this one keeps the RENDERED block, which `run_gate` discards
    once it has pulled the JSON out of it. Two helpers rather than one, because
    `capsys.readouterr()` drains the buffer and a test that called both would
    read the second as empty -- which is how this file's own clause-5 render
    test first failed (2026-10-03)."""
    try:
        code = int(GATE.main(argv))
    except SystemExit as exc:
        code = 2 if exc.code is None else int(exc.code)
    return code, capsys.readouterr().out


def clause(payload: dict | None, number: int) -> dict:
    assert payload is not None, "the gate printed no JSON reading"
    return payload["clauses"][number - 1]


def verdicts(payload: dict | None) -> list[str]:
    assert payload is not None
    return [c["verdict"] for c in payload["clauses"]]


# ------------------------------------------------------------- store fixtures


def _open_store(path: Path) -> Store:
    return Store.open(path)


def _store_open_on_a_finished_run(path: Path) -> str:
    """PENDING, STREAMING, then FINAL, all in the window: the shape every
    completed run leaves behind for ever. A right gate reads the LATEST state
    per `run_id` and is OPEN; W1, which counts rows in PENDING or STREAMING,
    reads 2 and is SHUT. 3,921 PENDING and 3,764 STREAMING rows sat in the live
    store on 2026-09-26 and the wrong shape was read at every gate of a night
    (CLAUDE.md, task 71)."""
    with _open_store(path) as store:
        run = new_run()
        write_run_row(store, run, RunState.PENDING)
        run.state = RunState.STREAMING
        write_run_row(store, run, RunState.STREAMING)
        run.total_ms = 1234
        write_run_row(store, run, RunState.FINAL)
        return run.run_id


def _store_shut_on_a_new_pending(path: Path) -> str:
    """A terminal row FOLLOWED BY a new PENDING. The other side of the same
    disagreement: W2, which calls a `run_id` finished once it has any terminal
    row, reads this as quiet. (The engine emits no second PENDING for one run;
    this is an ORDER the writer does not produce, and it is here because it is
    where the two readings differ.)"""
    with _open_store(path) as store:
        run = new_run()
        run.total_ms = 900
        write_run_row(store, run, RunState.FINAL)
        write_run_row(store, run, RunState.PENDING)
        return run.run_id


def _store_with_three_finished_runs(path: Path) -> int:
    """Three completed runs: six PENDING/STREAMING rows in the window, none in
    flight. The live store's 7,685-row shape, hermetically."""
    with _open_store(path) as store:
        for _ in range(3):
            run = new_run()
            write_run_row(store, run, RunState.PENDING)
            write_run_row(store, run, RunState.STREAMING)
            run.total_ms = 700
            write_run_row(store, run, RunState.FINAL)
    return 6


def _error_run(store: Store, exc: BaseException, trigger: str = "proactive") -> str:
    run = new_run(trigger=trigger)
    run.error = error_text(exc)
    write_run_row(store, run, RunState.ERROR)
    return run.run_id


def _wrong_shape_text(db: Path, sql: str) -> object:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    try:
        return con.execute(sql).fetchone()[0]
    finally:
        con.close()


def _store_with_errors_either_side_of_a_serve_line(path: Path) -> dict[str, str]:
    """Engine-side errors, then a serve line, then the designed aborts.

    Task 56's fault as a fixture: a warm that hit a LOADING engine logged
    `TierUnavailable` 81 s before the serve line and held the gate shut for
    ever. The two bounds are taken from the ROWS' OWN STAMPS, never from a
    clock this test reads separately -- the store's `ts` carries milliseconds
    and these writes take far less than one, so a stamp read beside them can
    land on the same millisecond and the fixture stops discriminating (which is
    what the bench harness's first run reported, 2026-09-26 12:06Z).
    """
    with _open_store(path) as store:
        quiet = new_run()
        write_run_row(store, quiet, RunState.PENDING)
        quiet.total_ms = 800
        write_run_row(store, quiet, RunState.FINAL)          # clause 1 stays OPEN
        engine_ids = {
            _error_run(store, exc) for exc in (
                connect_error(), transport_error(),
                _engine_error("a", 503, b'{"error":{"message":"engine overloaded"}}'))
        }
        # ONE MILLISECOND IS THE WHOLE FIXTURE. Without this the six rows land
        # on the same stamp, `serve_before` and `serve_after` are equal and
        # neither clause-2 exercise discriminates anything -- which is what the
        # first run of this file reported, as the bench harness's first run had
        # (2026-09-26 12:06Z and 13:04Z). The assertions below are the
        # instrument; the sleep is not.
        time.sleep(0.005)
        benign_ids = {
            _error_run(store, exc) for exc in (
                ambient_aborted(), ambient_held(),
                # A 4xx WHOSE BODY CONTAINS "503": a gate that hunts for a 5xx
                # anywhere in the text calls this engine-side, and the
                # structural parse of the writer's own format does not.
                _engine_error("a", 400, b'{"error":{"message":"upstream said HTTP 503"}}'))
        }
        rows = store.query("runs", where={"state": "ERROR"}, order="id asc")
        engine_side = [str(r["ts"]) for r in rows if r["run_id"] in engine_ids]
        benign = [str(r["ts"]) for r in rows if r["run_id"] in benign_ids]
    # The fixture is CHECKED, not assumed: with the bounds taken off the rows,
    # `serve_after` must exclude every engine-side row and include no benign one.
    assert len(engine_side) == 3 and len(benign) == 3, (engine_side, benign)
    assert max(engine_side) < min(benign), (engine_side, benign)
    return {"serve_before": min(engine_side), "serve_after": min(benign)}


def _store_with_only_designed_aborts(path: Path) -> str:
    """Only `AmbientAborted` and `AmbientHeld` rows. The priority system and
    the yield rule working, both carrying the words "tier a" in their message.
    A `LIKE '%tier a%'` gate reads SHUT here -- and on gx10-1 right now, on 7
    such rows (3 AmbientAborted, 4 AmbientHeld since the engine's serve line,
    read 2026-09-26 12:51Z)."""
    with _open_store(path) as store:
        for exc in (ambient_aborted(), ambient_aborted(), ambient_held()):
            _error_run(store, exc)
        rows = store.query("runs", where={"state": "ERROR"}, order="id asc")
        return str(rows[0]["ts"])


def _store_with_a_coarse_ts_column(path: Path, expression: str) -> str:
    """A writer-written row whose `ts` is then coarsened by `expression`.

    HAND-WRITTEN, and the only SQL write in this file: no writer produces a
    malformed column, and the bound self-test's refusal ("a bound of a
    different precision is refused, not silently used") cannot otherwise be
    driven through the entry point.

    TWO EXPRESSIONS, because one of them could not tell the self-test's checks
    apart. `substr(ts,1,19)` trips the PRECISION check and the trailing-`Z`
    check at once, so deleting either one left the test green: a mutant that
    dropped the precision comparison survived (2026-09-26 13:2xZ, this file's
    own seen-to-fail run). `substr(ts,1,19)||'Z'` is 20 characters and still
    ends in `Z`, so only the precision comparison can refuse it. "A test per
    guard cannot see a fault in their composition" runs the other way too: a
    fixture that trips two guards proves neither.
    """
    run_id = _store_open_on_a_finished_run(path)
    con = sqlite3.connect(path)
    try:
        con.execute(f"UPDATE runs SET ts = {expression}")  # noqa: S608 - a literal, above
        con.commit()
    finally:
        con.close()
    return run_id


# =========================================================== the bound, traps


def test_the_window_bound_is_a_required_argument(capsys, tmp_path, all_open):
    """Trap 4. `ts >= ''` admits every row ever written, and on 2026-09-24 a
    gate run without its argument parsing counted all 16 historical
    `TierUnavailable` rows as current. There is no default to fall back to."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    code, payload = run_gate(capsys, ["--db", str(db), "--serve-since", EARLY, *all_open])
    assert code == 2
    assert payload is None, "a usage error produces no verdict at all"


def test_a_window_of_zero_seconds_is_refused(capsys, tmp_path, all_open):
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    code, payload = run_gate(capsys, ["--window-seconds", "0", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 2
    assert payload is None


def test_an_empty_serve_bound_is_refused(capsys, tmp_path, all_open):
    """Trap 4 again, on the other bound: the 2026-09-24 gate's own input."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", "", *all_open])
    assert code == 2
    assert payload is None


def test_an_epoch_serve_bound_is_refused(capsys, tmp_path, all_open):
    """Trap 2, the dangerous direction: an epoch cutoff against a TEXT column
    returns EVERYTHING, because any text compares greater than any integer in
    SQLite, and a 7-day window written that way returned the all-time count
    and looked like data (task 89 B.5)."""
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    epoch = int(dt.datetime.now(dt.UTC).timestamp())
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", str(epoch), *all_open])
    assert code == 2
    assert payload is None
    # The disagreement, asserted: the epoch bound as an INTEGER admits every
    # ERROR row in the store, while the real bound admits only the three after
    # the serve line.
    sql = "SELECT count(*) FROM runs WHERE state='ERROR' AND ts >= :bound"
    assert _wrong_shape(db, sql, bound=epoch) == 6
    assert _wrong_shape(db, sql, bound=bounds["serve_after"]) == 3


def test_a_space_separated_serve_bound_is_normalised_to_the_stores_T_shape(
        capsys, tmp_path, all_open):
    """Trap 1. `datetime('now',...)` returns a SPACE where the column has a
    `T`, and `T` sorts above a space, so the comparison silently does not
    filter: 63 rows were reported in a fifteen-minute window that held none
    (task 39). The gate uses no SQLite date function at all and normalises the
    operator's bound to the column's own shape."""
    db = tmp_path / "runs.db"
    _store_with_errors_either_side_of_a_serve_line(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", "2020-01-01 00:00:00", *all_open])
    assert code == 1, "every ERROR row is after a bound in 2020, so clause 2 is SHUT"
    assert verdicts(payload) == ["OPEN", "SHUT", "OPEN", "OPEN", "OPEN"]
    c2 = clause(payload, 2)
    assert c2["serve_line"] == "2020-01-01T00:00:00.000Z"
    assert len(c2["serve_line"]) == 24
    assert c2["engine_side_since_serve"] == 3
    # The disagreement, as the comparison itself: a row three hours BEFORE a
    # space-separated bound is admitted by it, because `T` (0x54) sorts above a
    # space (0x20); the normalised bound excludes it.
    assert _sqlite_answer("SELECT '2026-09-26T09:00:00.000Z' >= '2026-09-26 11:51:57'") == 1
    assert _sqlite_answer("SELECT '2026-09-26T09:00:00.000Z' >= '2026-09-26T11:51:57.000Z'") == 0


def test_a_second_precision_Z_bound_keeps_its_own_boundary_second(capsys, tmp_path, all_open):
    """Trap 3, one second short. `'.'` (0x2E) sorts below `'Z'` (0x5A), so
    `'...41.475Z' >= '...41Z'` is FALSE and a bound written with a trailing `Z`
    at a coarser precision drops every row in its own boundary second
    (2026-09-24, 27 rows against 28).

    THE DISCRIMINATING CASE: the serve line is given at second precision WITH
    the `Z`, in the same second as the first engine-side ERROR row. The gate
    truncates to the column's precision and SEES the row -- clause 2 SHUT. A
    gate that passed the operator's bound through would read the row as older
    than the serve line and call the engine quiet.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    coarse = bounds["serve_before"][:19] + "Z"
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", coarse, *all_open])
    assert code == 1
    assert verdicts(payload) == ["OPEN", "SHUT", "OPEN", "OPEN", "OPEN"], \
        "the SHUT must come from clause 2 alone"
    c2 = clause(payload, 2)
    assert c2["serve_line"] == bounds["serve_before"][:19] + ".000Z"
    assert c2["engine_side_since_serve"] == 3
    trap, right = _right_and_wrong_bound_counts(db, coarse, c2["serve_line"])
    assert trap < right, (trap, right)


@pytest.mark.parametrize(
    ("expression", "length"),
    [
        # 20 characters and STILL ending in `Z`, so the precision comparison is
        # the only check that can refuse it. See the fixture's docstring.
        ("substr(ts, 1, 19) || 'Z'", 20),
        ("substr(ts, 1, 19)", 19),
    ],
)
def test_a_bound_of_a_precision_the_column_does_not_carry_is_refused(
        capsys, tmp_path, all_open, expression, length):
    """The bound self-test, driven to FAIL. It runs on every invocation inside
    the connection that will answer the clauses, and a gate that cannot trust
    its bound produces no verdict: exit 2, not a comfortable OPEN."""
    db = tmp_path / "runs.db"
    _store_with_a_coarse_ts_column(db, expression)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 2
    assert payload is not None and payload["bound_self_tests_passed"] is False
    assert payload["bound_self_tests"][0]["column_length"] == length
    assert payload["bound_self_tests"][0]["bound_length"] == 24


def test_the_bound_self_test_passes_on_a_store_the_writer_wrote(capsys, tmp_path, all_open):
    """The control for the test above: the same self-test on the writer's own
    column shape. A refusal that fires on everything is not a check."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    assert payload is not None and payload["bound_self_tests_passed"] is True
    assert all(t["column_length"] == t["bound_length"] for t in payload["bound_self_tests"])


# ================================================================== clause 1


def test_clause_1_is_open_when_a_runs_latest_state_is_terminal(capsys, tmp_path, all_open):
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    assert verdicts(payload) == ["OPEN"] * 5
    assert clause(payload, 1)["in_flight"] == 0
    # W1, the shape that shipped: it counts the two non-terminal rows this
    # finished run left behind and would hold the gate shut.
    assert _wrong_shape(db, W1_COUNT_PENDING_ROWS, bound=EARLY) == 2


def test_clause_1_is_shut_when_a_runs_latest_state_is_non_terminal(capsys, tmp_path, all_open):
    db = tmp_path / "runs.db"
    run_id = _store_shut_on_a_new_pending(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 1
    assert verdicts(payload) == ["SHUT", "OPEN", "OPEN", "OPEN", "OPEN"], \
        "the SHUT must come from clause 1 alone"
    c1 = clause(payload, 1)
    assert c1["in_flight"] == 1
    assert [r["run_id"] for r in c1["in_flight_runs"]] == [run_id]
    assert c1["in_flight_runs"][0]["state"] == "PENDING"
    # W2, the other shape: this run HAS a terminal row, so a gate asking that
    # question calls it finished and opens.
    assert _wrong_shape(db, W2_ANY_TERMINAL_ROW_IS_DONE, bound=EARLY) == 0


def test_clause_1_does_not_count_historical_pending_and_streaming_rows(
        capsys, tmp_path, all_open):
    """`runs` holds one row per state TRANSITION, so every completed run leaves
    a PENDING and a STREAMING row behind for ever -- 7,685 of them in the live
    store on 2026-09-26. The clause is the LATEST state per `run_id`."""
    db = tmp_path / "runs.db"
    left_behind = _store_with_three_finished_runs(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    assert clause(payload, 1)["in_flight"] == 0
    assert _wrong_shape(db, W1_COUNT_PENDING_ROWS, bound=EARLY) == left_behind == 6


def test_clause_1_reports_the_window_against_its_all_time_control(capsys, tmp_path, all_open):
    """"A windowed count is checked against its all-time control in the same
    call; equal is the instrument, not the answer" -- so the gate prints both
    and flags the equality."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    c1 = clause(payload, 1)
    assert c1["rows_in_window"] == 3 and c1["rows_all_time"] == 3
    assert c1["window_equals_all_time"] is True


# ================================================================== clause 2


def test_clause_2_is_open_for_engine_side_errors_before_the_serve_line(
        capsys, tmp_path, all_open):
    """Task 56: a fixed window false-positives on every planned boot, which is
    exactly when the brain most needs restarting. The bound is the engine's own
    serve line."""
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", bounds["serve_after"], *all_open])
    assert code == 0
    c2 = clause(payload, 2)
    assert c2["engine_side_since_serve"] == 0
    assert c2["error_rows_since_serve"] == 3 and c2["error_rows_all_time"] == 6
    # W3 reads the three rows AFTER the serve line -- two designed aborts and
    # our own 400 -- and holds the gate shut.
    assert _wrong_shape(db, W3_LIKE_TIER_A, serve=bounds["serve_after"]) == 3


def test_clause_2_is_shut_for_engine_side_errors_since_the_serve_line(
        capsys, tmp_path, all_open):
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", bounds["serve_before"], *all_open])
    assert code == 1
    assert verdicts(payload) == ["OPEN", "SHUT", "OPEN", "OPEN", "OPEN"], \
        "the SHUT must come from clause 2 alone"
    c2 = clause(payload, 2)
    assert c2["engine_side_since_serve"] == 3
    # Class names and counts, never the error text.
    assert sorted(c2["breakdown"]) == [
        "ENGINE-SIDE EngineError HTTP 503 (tier a)",
        "ENGINE-SIDE TierUnavailable (tier a)",
        "not engine-side AmbientAborted",
        "not engine-side AmbientHeld",
        "not engine-side EngineError HTTP 400 (tier a)",
    ]


def test_clause_2_does_not_count_the_designed_aborts_or_the_yield_rule(
        capsys, tmp_path, all_open):
    """`AmbientAborted ... aborted_for_voice` is the priority system working
    and `AmbientHeld` is the yield rule, raised before anything is sent. A
    `LIKE '%tier a%'` pattern matched them and held a gate shut indefinitely
    (CLAUDE.md, task 56); both messages contain the words "tier a", which is
    why this fixture discriminates and a tidier one would not."""
    db = tmp_path / "runs.db"
    first = _store_with_only_designed_aborts(db)
    serve = first[:19] + ".000Z"
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", serve, *all_open])
    assert code == 0
    c2 = clause(payload, 2)
    assert c2["engine_side_since_serve"] == 0
    assert c2["error_rows_since_serve"] == 3
    assert c2["breakdown"] == {"not engine-side AmbientAborted": 2,
                               "not engine-side AmbientHeld": 1}
    # The wrong gate, on the same rows: SHUT, indefinitely.
    assert _wrong_shape(db, W3_LIKE_TIER_A, serve=serve) == 3


@pytest.mark.parametrize(
    ("status", "body", "engine_side"),
    [
        # OUR OWN bad request, not the engine failing. Its body carries "503"
        # on purpose: a gate that hunts for three digits anywhere in the text
        # calls this engine-side. The status is taken from the writer's own
        # FIXED POSITION instead.
        (400, b'{"error":{"message":"upstream said HTTP 503"}}', 0),
        (404, b'{"error":{"message":"no such model"}}', 0),
        (500, b'{"error":{"message":"internal"}}', 1),
        (503, b'{"error":{"message":"engine overloaded"}}', 1),
    ],
)
def test_clause_2_reads_an_engine_errors_status_from_its_fixed_position(
        capsys, tmp_path, all_open, status, body, engine_side):
    db = tmp_path / "runs.db"
    with _open_store(db) as store:
        _error_run(store, _engine_error("a", status, body))
        rows = store.query("runs", where={"state": "ERROR"}, order="id asc")
        serve = str(rows[0]["ts"])[:19] + ".000Z"
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", serve, *all_open])
    c2 = clause(payload, 2)
    assert c2["engine_side_since_serve"] == engine_side
    assert code == (1 if engine_side else 0)
    assert f"HTTP {status}" in " ".join(c2["breakdown"])


def test_clause_2_fails_when_the_serve_line_cannot_be_established(
        capsys, monkeypatch, tmp_path, all_open):
    """"A clause that cannot be evaluated is not a clause that passed." The
    stub answers the way `docker inspect` answered for a name that does not
    resolve on gx10-1 (`exit 1`, `error: no such object: ...`)."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)

    def _missing(args, timeout):
        return 1, "", "error: no such object: no-such-container-quiet-gate\n"

    monkeypatch.setattr(GATE, "_docker", _missing)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--engine-container", "no-such-container-quiet-gate",
                                      *all_open])
    assert code == 1
    c2 = clause(payload, 2)
    assert c2["verdict"] == "FAILED"
    assert c2["serve_line"] is None
    assert "could not establish" in c2["reason"]


def test_the_serve_line_is_read_from_stderr_as_well_as_stdout(
        capsys, monkeypatch, tmp_path, all_open):
    """uvicorn writes `Application startup complete` to the container's STDERR,
    and the gate's first run (2026-09-26 12:01Z) read clause 2 as FAILED
    because it scanned stdout alone while the hand command that found the line
    had merged the two with `2>&1`."""
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = "2026-09-26T00:00:00.000000000Z"
    stderr_line = f"{bounds['serve_after']} INFO:     Application startup complete.\n"

    def _docker(args, timeout):
        if args[0] == "inspect":
            return 0, started + "\n", ""
        return 0, "", stderr_line          # logs: the serve line on STDERR only

    monkeypatch.setattr(GATE, "_docker", _docker)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db), *all_open])
    assert code == 0
    c2 = clause(payload, 2)
    assert c2["serve_line"] == bounds["serve_after"]
    assert c2["engine_side_since_serve"] == 0


def test_the_latest_serve_line_is_taken_so_an_in_container_restart_is_seen(
        capsys, monkeypatch, tmp_path, all_open):
    """Two serve lines, one at boot and one from a later restart inside the
    container: the LATER one bounds the clause, or every error from before it
    holds the gate shut for ever."""
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    early = "2026-09-26T00:00:00.000Z INFO:     Application startup complete.\n"
    late = f"{bounds['serve_after']} INFO:     Application startup complete.\n"

    def _docker(args, timeout):
        if args[0] == "inspect":
            return 0, "2026-09-26T00:00:00.000000000Z\n", ""
        # The gate reads TWO bounded slices: the boot slice (`--since`
        # StartedAt) sees the boot's line only, and the backwards `--tail` read
        # sees both -- which is exactly why the tail read exists.
        return (0, early, "") if "--since" in args else (0, early + late, "")

    monkeypatch.setattr(GATE, "_docker", _docker)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db), *all_open])
    assert code == 0
    c2 = clause(payload, 2)
    assert c2["serve_line"] == bounds["serve_after"], "the LATER serve line bounds the clause"
    assert "3 serve line(s) seen; latest taken" in c2["serve_line_note"]
    assert c2["engine_side_since_serve"] == 0


# ================================================================== clause 3


def test_clause_3_is_open_when_tier_a_answers_200_and_an_override_says_so(capsys, tmp_path):
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    with answering(200) as url:
        code, payload = run_gate(capsys, [
            "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
            "--tier-a-url", url, "--stt-url", url, "--tts-url", url])
    assert code == 0
    c3 = clause(payload, 3)
    assert c3["verdict"] == "OPEN" and c3["reading"] == "answered 200"
    assert "OPERATOR OVERRIDE" in c3["tier_a"]["source"], \
        "an override is labelled one, so nobody reads it as a measurement"
    assert c3["probe"]["probed"].endswith("/v1/models")


def test_clause_3_probes_the_port_it_read_from_the_engines_argv(
        capsys, monkeypatch, tmp_path, tier_a_ok):
    """The fault this closes: on 2026-09-26 a probe of `:8000` against an
    engine serving on `--port 18300` read `000`, indistinguishable from a dead
    service. The port comes out of the container's live argv, and the argv used
    here is the captured sample with ONE token changed -- the port of a server
    this test started."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    port = int(tier_a_ok.rsplit(":", 1)[1])
    argv = _argv_with_port(LIVE_ENGINE_ARGV, port)
    assert "18300" not in argv, "the sample's own port must have been replaced"

    def _docker(args, timeout):
        if "{{json .Args}}" in args[2]:
            return 0, json.dumps({"path": argv[0], "args": argv[1:]}), ""
        return 0, "2026-09-26T00:00:00.000000000Z\n", ""

    monkeypatch.setattr(GATE, "_docker", _docker)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--stt-url", tier_a_ok, "--tts-url", tier_a_ok])
    assert code == 0
    c3 = clause(payload, 3)
    assert c3["verdict"] == "OPEN"
    assert c3["tier_a"]["url"] == f"http://127.0.0.1:{port}"
    assert c3["tier_a"]["source"] == "docker inspect qwen38-flash"
    assert c3["tier_a"]["argv_tokens"] == len(argv)
    assert f"--port {port}" in c3["tier_a"]["detail"]


def test_clause_3_fails_and_assumes_nothing_when_the_argv_cannot_be_read(
        capsys, monkeypatch, tmp_path, tier_a_ok):
    """"I could not find it" and "it is not running" are different answers
    (task 99 G.1). The clause FAILS -- and 18300 appears nowhere in the
    reading, because a fallback that happens to be right today is a gate that
    is silently wrong at the next swap."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)

    def _docker(args, timeout):
        return 1, "", "error: no such object: qwen38-flash\n"

    monkeypatch.setattr(GATE, "_docker", _docker)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--stt-url", tier_a_ok, "--tts-url", tier_a_ok])
    assert code == 1
    c3 = clause(payload, 3)
    assert c3["verdict"] == "FAILED"
    assert c3["tier_a"]["url"] is None and c3["probe"] is None
    assert "18300" not in json.dumps(c3) and "8000" not in json.dumps(c3)


def test_clause_3_fails_when_the_argv_carries_no_port(
        capsys, monkeypatch, tmp_path, tier_a_ok):
    """An absent `--port` is unreadable, not vLLM's default: that default is
    8000, which is the exact wrong port the whole clause exists to stop."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    argv = _argv_without(LIVE_ENGINE_ARGV, "--port")
    assert "--port" not in argv

    def _docker(args, timeout):
        if "{{json .Args}}" in args[2]:
            return 0, json.dumps({"path": argv[0], "args": argv[1:]}), ""
        return 0, "2026-09-26T00:00:00.000000000Z\n", ""

    monkeypatch.setattr(GATE, "_docker", _docker)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--stt-url", tier_a_ok, "--tts-url", tier_a_ok])
    assert code == 1
    c3 = clause(payload, 3)
    assert c3["verdict"] == "FAILED"
    assert "no --port" in c3["tier_a"]["detail"]
    assert c3["tier_a"]["argv_tokens"] == len(argv)
    assert "8000" not in json.dumps(c3)


def test_the_probe_of_a_dead_port_is_not_the_same_answer_as_a_non_200(
        capsys, tmp_path, tier_a_ok):
    """The two readings the whole gate turns on, side by side in one test so
    they cannot drift into each other: a server that ANSWERED non-200 is a
    server that is there, and a port nothing listens on is `000`. Conflating
    them is how a wrong port reads as a dead engine."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    base = ["--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
            "--stt-url", tier_a_ok, "--tts-url", tier_a_ok]

    dead = f"http://127.0.0.1:{dead_port()}"
    code_dead, payload_dead = run_gate(capsys, [*base, "--tier-a-url", dead])
    with answering(503) as url:
        code_503, payload_503 = run_gate(capsys, [*base, "--tier-a-url", url])

    assert code_dead == 1 and code_503 == 1
    c3_dead, c3_503 = clause(payload_dead, 3), clause(payload_503, 3)
    assert c3_dead["verdict"] == c3_503["verdict"] == "SHUT"
    assert c3_dead["reading"].startswith("DID NOT ANSWER")
    assert c3_dead["probe"]["answered"] is False and c3_dead["probe"]["status"] == "000"
    assert c3_503["reading"] == "ANSWERED 503, not 200"
    assert c3_503["probe"]["answered"] is True and c3_503["probe"]["status"] == 503
    assert c3_dead["reading"] != c3_503["reading"]


# ================================================================== clause 4


@pytest.mark.parametrize("status", [401, 404, 426, 200])
def test_clause_4_reads_any_http_status_as_answering(capsys, tmp_path, status):
    """With the speech box dead (gx10-2 wedged 2026-09-24 16:41Z) Ryan's words
    never reached the brain, no `runs` row was created to be in flight or to
    fail, Tier A answered 200, and the first three clauses read OPEN through
    the whole hour. So the fourth clause asks whether a turn can BEGIN -- and
    ANY status means a server is there.

    THE BRIEF THAT ORDERED THIS SAID 426/400/404 AND WAS NOT EXHAUSTIVE: the
    live STT and TTS both answer 401 (gx10-1, 2026-09-26 12:51Z), which is why
    this is a parametrised test and not a comment.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    with answering(status) as url, answering(200) as tier_a:
        stt = "ws://" + url.removeprefix("http://") + "/v1/realtime"
        code, payload = run_gate(capsys, [
            "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
            "--tier-a-url", tier_a, "--stt-url", stt, "--tts-url", url])
    assert code == 0
    c4 = clause(payload, 4)
    assert c4["verdict"] == "OPEN"
    assert c4["stt"]["answered"] is True and c4["stt"]["status"] == status
    assert c4["tts"]["answered"] is True and c4["tts"]["status"] == status
    # A `ws://` URL is probed over HTTP at the same authority and path.
    assert c4["stt"]["probed"].startswith("http://") and \
        c4["stt"]["probed"].endswith("/v1/realtime")


@pytest.mark.parametrize("dead_side", ["stt", "tts"])
def test_clause_4_is_shut_when_either_speech_endpoint_does_not_answer(
        capsys, tmp_path, dead_side):
    """BOTH sides, because a clause that checks the STT and forgets the TTS
    passes every test written for the STT."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    dead = f"http://127.0.0.1:{dead_port()}"
    # Tier A answers 200 and the live speech endpoint answers 401, as both
    # really do on this box: clause 3 wants a 200 and clause 4 wants an answer.
    with answering(200) as tier_a, answering(401) as alive:
        stt = dead if dead_side == "stt" else alive
        tts = dead if dead_side == "tts" else alive
        code, payload = run_gate(capsys, [
            "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
            "--tier-a-url", tier_a, "--stt-url", stt, "--tts-url", tts])
    assert code == 1
    assert verdicts(payload) == ["OPEN", "OPEN", "OPEN", "SHUT", "OPEN"], \
        "the SHUT must come from clause 4 alone"
    c4 = clause(payload, 4)
    assert c4[dead_side]["answered"] is False
    assert c4["stt" if dead_side == "tts" else "tts"]["answered"] is True
    assert "NOT ANSWERING" in c4["reading"]


# ==================== clause 4's two addresses, read and not remembered
#
# TASK 147 PART B.2, 2026-10-08. Until that day `tools/quiet_gate.py` carried
# `DEFAULT_STT = "ws://192.168.200.2:18801/v1/realtime"` and `DEFAULT_TTS =
# "http://192.168.200.2:8013"` -- the 200G fabric's /30, which Ryan unplugged
# on 2026-10-07/08. Both became unreachable, and an unreachable address probes
# `000`, which is INDISTINGUISHABLE from the dead speech box clause 4 exists to
# catch. So the clause reads `BRAIN_VOICE_STT_URL` and `BRAIN_VOICE_TTS_URL`
# from the brain's own env, in `deploy/wait-engine.sh`'s order, and FAILS when
# it cannot -- clause 3's discipline, which these tests mirror case for case.

#: A brain.env SHAPED LIKE THE REAL ONE, DECOYS AND ALL. The live file is mode
#: 600 and holds `BRAIN_TOKEN`, `CONSOLE_TOKEN`, `BRAIN_VOICE_TTS_KEY`,
#: `BRAIN_VOICE_STT_KEY` and `BRAIN_TIER_B_KEY`; the gate reads two URLs out of
#: it and must leak nothing else, so every fixture below carries secrets whose
#: values are unmistakable in a diff of stdout.
DECOYS = {
    "BRAIN_TOKEN": "decoy-brain-token-55f0a1",
    "CONSOLE_TOKEN": "decoy-console-token-7c31b9",
    "BRAIN_VOICE_TTS_KEY": "decoy-tts-key-9ab42e",
    "BRAIN_VOICE_STT_KEY": "decoy-stt-key-10c7dd",
    "BRAIN_TIER_B_KEY": "decoy-tier-b-key-2f88a0",
    # A key whose NAME begins with one of the two the gate wants: a prefix
    # match would take this line's value instead, and the anchor plus `=` is
    # what stops it.
    "BRAIN_VOICE_STT_URL_HEALTH": "http://decoy.invalid:1/health",
}


def _env_file(path: Path, stt: str | None = None, tts: str | None = None,
              extra: str = "") -> Path:
    """A `KEY=value` EnvironmentFile, the decoys first so an unanchored or
    last-line-wins-by-accident reader is caught by the ones before."""
    lines = [f"# {path.name}, written by the test", *(f"{k}={v}" for k, v in DECOYS.items())]
    if stt is not None:
        lines.append(f"BRAIN_VOICE_STT_URL={stt}")
    if tts is not None:
        lines.append(f"BRAIN_VOICE_TTS_URL={tts}")
    if extra:
        lines.append(extra)
    lines.append("BRAIN_PORT=18792")
    path.write_text("\n".join(lines) + "\n")
    return path


@pytest.fixture
def no_speech_env(monkeypatch):
    """Neither key in the environment, so the FILE decides.

    The suite inherits the shell's environment and this box's own shell may
    carry these keys; a test that read them would pass for the wrong reason
    and, worse, would PROBE THE LIVE SPEECH BOX from a unit test.
    """
    # THE NAMES ARE SPELLED HERE, not taken from `GATE.SPEECH_URL_KEYS`: a
    # fixture that reads the constant under test cannot run against the
    # pre-change source, and the RED-BEFORE run is by reverse-applying the
    # source, never by mutating a test. `SPEECH_URL_KEYS` is pinned by
    # `test_the_gate_carries_no_speech_address_of_its_own` instead, which is
    # where a disagreement between these two spellings would show.
    for key in ("BRAIN_VOICE_STT_URL", "BRAIN_VOICE_TTS_URL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("BRAIN_ENV_FILE", raising=False)


def test_clause_4_reads_both_addresses_from_the_brains_own_env_file(
        capsys, tmp_path, no_speech_env, tier_a_ok):
    """THE READABLE CASE: both keys present, both endpoints answering, OPEN.

    The addresses come out of the file and the reading SAYS SO, so nobody reads
    a resolved address as a constant in the tool.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    stt = "ws://" + tier_a_ok.removeprefix("http://") + "/v1/realtime"
    env = _env_file(tmp_path / "brain.env", stt=stt, tts=tier_a_ok)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(env)])
    assert code == 0, verdicts(payload)
    c4 = clause(payload, 4)
    assert c4["verdict"] == "OPEN"
    assert c4["stt_resolved"]["url"] == stt and c4["tts_resolved"]["url"] == tier_a_ok
    for side, key in (("stt", "BRAIN_VOICE_STT_URL"), ("tts", "BRAIN_VOICE_TTS_URL")):
        r = c4[f"{side}_resolved"]
        assert r["key"] == key
        assert str(env) in r["source"] and key in r["source"]
        assert "OPERATOR OVERRIDE" not in r["source"], "a read is not an override"
        assert c4[side]["answered"] is True


@pytest.mark.parametrize("missing", ["BRAIN_VOICE_STT_URL", "BRAIN_VOICE_TTS_URL"])
def test_clause_4_FAILS_and_names_the_key_it_could_not_read(
        capsys, tmp_path, no_speech_env, tier_a_ok, missing):
    """BOTH SIDES, because a clause that fails for the STT and falls back for
    the TTS passes every test written for the STT.

    AND IT FAILS RATHER THAN PROBING A REMEMBERED ADDRESS. This is the whole of
    task 147 Part B.2: hours went on this box reading a wrong-port `000` as two
    dead services (CLAUDE.md, task 112), so "I could not find the address" and
    "the speech box is dead" must not be the same answer.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    present = {"BRAIN_VOICE_STT_URL": "stt", "BRAIN_VOICE_TTS_URL": "tts"}
    kwargs = {present[k]: tier_a_ok for k in present if k != missing}
    env = _env_file(tmp_path / "brain.env", **kwargs)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(env)])
    assert code == 1
    assert verdicts(payload) == ["OPEN", "OPEN", "OPEN", "FAILED", "OPEN"], \
        "the gate must be SHUT, and by clause 4 alone"
    c4 = clause(payload, 4)
    assert missing in c4["reading"], c4["reading"]
    assert f"no {missing}= line" in c4["reading"]
    assert str(env) in c4["reading"]
    # NOTHING WAS PROBED. Not the missing side and not the present one: a
    # half-evaluated clause is not a clause.
    assert c4["stt"] is None and c4["tts"] is None
    # AND NO ADDRESS IS SUGGESTED, the same rule clause 3's message follows:
    # a remembered address beside a failed read is how the wrong one gets
    # copied out of a log and into the next probe.
    assert "192.168.200" not in c4["reading"]
    assert ":18801" not in c4["reading"] and ":8013" not in c4["reading"]


def test_clause_4_FAILS_when_a_key_is_there_but_EMPTY(
        capsys, tmp_path, no_speech_env, tier_a_ok):
    """`BRAIN_VOICE_TTS_URL=` is not an address.

    `deploy/wait-engine.sh:138` reads an empty value as absent and falls back to
    loopback; this clause reads it as absent and FAILS. The two differ on
    purpose and `resolve_speech_url`'s docstring says why: the barrier's
    fallback is LOUD (600 s and a refusal to start) and this one's would be
    silent. An empty value is also the shape CLAUDE.md's `_flag` denylist
    warns about -- `=` is not "unset", it is a value somebody typed.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    env = _env_file(tmp_path / "brain.env", stt=tier_a_ok, tts="")
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(env)])
    assert code == 1
    assert clause(payload, 4)["verdict"] == "FAILED"
    reading = clause(payload, 4)["reading"]
    assert "BRAIN_VOICE_TTS_URL= is EMPTY" in reading, reading


def test_clause_4_FAILS_when_the_env_file_cannot_be_READ(
        capsys, tmp_path, no_speech_env, tier_a_ok):
    """No file, and the clause names the PATH it could not open.

    A gate on a box whose env file has been moved or chmod-ed must say that,
    not probe a remembered address and report the speech box dead.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    missing = tmp_path / "not-there.env"
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(missing)])
    assert code == 1
    c4 = clause(payload, 4)
    assert c4["verdict"] == "FAILED"
    assert str(missing) in c4["reading"] and "UNREADABLE" in c4["reading"]
    # BOTH keys are named, not just the first: the operator fixes one thing.
    for key in ("BRAIN_VOICE_STT_URL", "BRAIN_VOICE_TTS_URL"):
        assert key in c4["reading"], key
    assert c4["stt"] is None and c4["tts"] is None


def test_the_environment_beats_the_env_file_as_wait_engine_does(
        capsys, tmp_path, no_speech_env, tier_a_ok, monkeypatch):
    """Resolution step 2 beats step 3, `deploy/wait-engine.sh:94-98`.

    Under systemd the two are the same thing -- `brain.service`'s
    `EnvironmentFile=` has already put the file's keys in the environment -- so
    this only shows which wins when they DISAGREE, which is what a hand run
    with an exported override is.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    dead = f"http://127.0.0.1:{dead_port()}"
    env = _env_file(tmp_path / "brain.env", stt=dead, tts=dead)
    monkeypatch.setenv("BRAIN_VOICE_STT_URL", tier_a_ok)
    monkeypatch.setenv("BRAIN_VOICE_TTS_URL", tier_a_ok)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(env)])
    assert code == 0, verdicts(payload)
    c4 = clause(payload, 4)
    assert c4["stt_resolved"]["url"] == tier_a_ok != dead
    assert "environment" in c4["stt_resolved"]["source"]


def test_an_EMPTY_environment_value_falls_through_to_the_file(
        capsys, tmp_path, no_speech_env, tier_a_ok, monkeypatch):
    """`wait-engine.sh:95` tests `-n "$v"`, so an exported empty string is NOT
    an answer there and is not one here either. Driven because the two readers
    must agree on the edge, not only on the common case."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    env = _env_file(tmp_path / "brain.env", stt=tier_a_ok, tts=tier_a_ok)
    monkeypatch.setenv("BRAIN_VOICE_STT_URL", "")
    monkeypatch.setenv("BRAIN_VOICE_TTS_URL", "")
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(env)])
    assert code == 0, verdicts(payload)
    c4 = clause(payload, 4)
    assert str(env) in c4["stt_resolved"]["source"]
    assert c4["stt_resolved"]["url"] == tier_a_ok


def test_the_explicit_flags_still_win_over_both_and_say_they_are_overrides(
        capsys, tmp_path, no_speech_env, tier_a_ok, monkeypatch):
    """`--stt-url` / `--tts-url` are kept and LABELLED.

    The 2026-10-08 03:00:07Z brain restart was gated with them (task 147 Part
    B), so they are not a legacy spelling; and clause 3's rule applies -- an
    override is never read as a measurement, so the source line says so.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    dead = f"http://127.0.0.1:{dead_port()}"
    env = _env_file(tmp_path / "brain.env", stt=dead, tts=dead)
    monkeypatch.setenv("BRAIN_VOICE_STT_URL", dead)
    monkeypatch.setenv("BRAIN_VOICE_TTS_URL", dead)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(env),
        "--stt-url", tier_a_ok, "--tts-url", tier_a_ok])
    assert code == 0, verdicts(payload)
    c4 = clause(payload, 4)
    for side in ("stt", "tts"):
        assert c4[f"{side}_resolved"]["url"] == tier_a_ok
        assert "OPERATOR OVERRIDE" in c4[f"{side}_resolved"]["source"]


def test_the_LAST_assignment_in_the_env_file_wins(
        capsys, tmp_path, no_speech_env, tier_a_ok):
    """systemd's `EnvironmentFile=` semantics, and `wait-engine.sh:97`'s
    `tail -n 1`. A file edited twice by `deploy/speech-arm.sh`'s append branch
    is exactly this shape, and the reader that took the FIRST line would
    resolve an address the brain is not using."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    dead = f"http://127.0.0.1:{dead_port()}"
    env = _env_file(tmp_path / "brain.env", stt=dead, tts=dead,
                    extra=f"BRAIN_VOICE_STT_URL={tier_a_ok}\n"
                          f"BRAIN_VOICE_TTS_URL={tier_a_ok}")
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(env)])
    assert code == 0, verdicts(payload)
    c4 = clause(payload, 4)
    assert c4["stt_resolved"]["url"] == tier_a_ok != dead
    assert "the last of 2 assignment(s)" in c4["stt_resolved"]["detail"]


@pytest.mark.parametrize("line", [
    "# BRAIN_VOICE_TTS_URL=http://commented.invalid:8013",
    "#BRAIN_VOICE_TTS_URL=http://commented.invalid:8013",
])
def test_a_commented_out_assignment_is_not_an_assignment(
        capsys, tmp_path, no_speech_env, tier_a_ok, line):
    """`wait-engine.sh:97`'s anchor is `^[[:space:]]*KEY=`, and `#` is not
    whitespace, so a commented line cannot match. Driven BOTH spellings,
    because "with a space" and "without" are two strings."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    env = _env_file(tmp_path / "brain.env", stt=tier_a_ok, tts=tier_a_ok, extra=line)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
        "--tier-a-url", tier_a_ok, "--brain-env-file", str(env)])
    assert code == 0, verdicts(payload)
    c4 = clause(payload, 4)
    assert c4["tts_resolved"]["url"] == tier_a_ok
    assert "commented.invalid" not in json.dumps(payload)


def test_NO_OTHER_KEY_FROM_THE_ENV_FILE_CAN_REACH_THE_GATES_OUTPUT(
        capsys, tmp_path, no_speech_env, tier_a_ok):
    """THE GATE IS READING A FILE FULL OF SECRETS TO GET TWO URLS.

    `~/.config/hexapod/brain.env` is mode 600 and holds `BRAIN_TOKEN`,
    `CONSOLE_TOKEN`, `BRAIN_VOICE_TTS_KEY`, `BRAIN_VOICE_STT_KEY` and
    `BRAIN_TIER_B_KEY`. CLAUDE.md's env-file rule was written after a worker
    SOURCED such a file and bash executed an unquoted hex key into a transcript,
    costing a rotation on both boxes (2026-09-20), and again after an agent read
    a whole `/proc/<pid>/environ` and printed the voice key (2026-09-24). So the
    parser takes two keys BY NAME and this test drives the whole entry point,
    in BOTH its text and its JSON forms, over a file whose other values are
    unmistakable -- the check is on the OUTPUT, not on the parser's intent.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    env = _env_file(tmp_path / "brain.env", stt=tier_a_ok, tts=tier_a_ok)
    args = ["--window-seconds", "900", "--db", str(db), "--serve-since", EARLY,
            "--tier-a-url", tier_a_ok, "--brain-env-file", str(env)]

    code, printed = run_gate_text(capsys, args)
    assert code == 0, printed
    for name, value in DECOYS.items():
        assert value not in printed, f"{name}'s VALUE reached stdout"
    # The decoy NAMES are not printed either, bar the two the gate asks for.
    for name in DECOYS:
        if name not in ("BRAIN_VOICE_STT_URL", "BRAIN_VOICE_TTS_URL"):
            assert name not in printed, f"{name} was named in the output"

    # AND THE SAME ON THE FAILING PATH, which is where a reader that dumps what
    # it saw would do it: the file is read, nothing matches, and the detail
    # string must still carry only the path, the key and counts.
    bare = _env_file(tmp_path / "bare.env")
    code, printed = run_gate_text(capsys, [
        *args[:-1], str(bare)])
    assert code == 1
    assert "FAILED" in printed
    for name, value in DECOYS.items():
        assert value not in printed, f"{name}'s VALUE reached stdout on the failing path"


def test_the_gate_carries_no_speech_address_of_its_own(capsys, tmp_path):
    """THE REGRESSION GUARD FOR TASK 147 PART B.2, read off the source.

    Two properties, and the first is the one a future reader will try to
    "restore" for convenience:
      * no module-level constant in `tools/quiet_gate.py` holds a URL at all.
        The deleted `DEFAULT_STT` and `DEFAULT_TTS` were exactly that, and they
        were the fabric's; `DEFAULT_DB` (a path) and `DEFAULT_CONTAINER` (a
        docker name) are not addresses and are not URLs.
      * the two keys are named, by name, and there are two of them.
    A string inside a COMMENT or a DOCSTRING is deliberately not matched: the
    old addresses are kept there as dated history, which is the point of the
    commit, and a grep-based guard would forbid the record.
    """
    source = Path(GATE.__file__).read_text()
    tree = ast.parse(source)
    offenders = []
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for const in ast.walk(node.value):
            if isinstance(const, ast.Constant) and isinstance(const.value, str) \
                    and "://" in const.value:
                offenders.append((
                    [t.id for t in node.targets if isinstance(t, ast.Name)],
                    const.value))
    assert offenders == [], f"a module constant carries a URL again: {offenders}"
    assert not hasattr(GATE, "DEFAULT_STT") and not hasattr(GATE, "DEFAULT_TTS")
    assert GATE.SPEECH_URL_KEYS == {"STT": "BRAIN_VOICE_STT_URL",
                                    "TTS": "BRAIN_VOICE_TTS_URL"}


def test_the_gate_and_wait_engine_resolve_the_SAME_ADDRESS_from_one_file(tmp_path):
    """THE DRIFT LOCK WITH THE BRAIN'S OWN READINESS BARRIER.

    `deploy/wait-engine.sh` is what `deploy/brain.service`'s two `ExecStartPre`
    barriers call, so IT decides whether the brain starts and the gate decides
    whether it is restarted. If they resolved different addresses, a gate could
    read the speech box healthy and the brain then wait 600 s on something else.
    They are held equal here by running the script FOR REAL, offline, with
    `--print-url` (which probes nothing), over the same file the gate is given,
    and comparing the AUTHORITY: the script prints the derived `/health` URL
    and the gate the service URL, which is the one documented difference
    (`resolve_speech_url`'s docstring), so the path is expected to differ and
    the host and port are not.
    """
    far = "10.11.12.13"      # not a box: only the authority is compared
    env = _env_file(tmp_path / "brain.env",
                    stt=f"ws://{far}:18801/v1/realtime", tts=f"http://{far}:8013")
    script = Path(GATE.__file__).resolve().parents[1] / "deploy" / "wait-engine.sh"
    assert script.is_file(), script
    for tag, engine in (("STT", "stt"), ("TTS", "tts")):
        got = subprocess.run([str(script), engine, "--print-url"],
                             capture_output=True, text=True, timeout=30,
                             env={**os.environ, "BRAIN_ENV_FILE": str(env),
                                  "HOME": str(tmp_path)})
        assert got.returncode == 0, got.stderr
        barrier = urllib.parse.urlsplit(got.stdout.strip())
        gate = urllib.parse.urlsplit(
            GATE.resolve_speech_url(tag, None, str(env))["url"])
        assert gate.netloc == barrier.netloc == f"{far}:{18801 if tag == 'STT' else 8013}"
        assert barrier.path == "/health", barrier.path


# ======================================= the argv reader, over captured samples


@pytest.mark.parametrize("sample", [LIVE_ENGINE_ARGV, RETAINED_ENGINE_ARGV])
def test_the_argv_reader_takes_the_port_out_of_a_captured_sample(sample):
    url, detail = GATE.tier_a_url_from_argv(sample)
    assert url == "http://127.0.0.1:18300"
    assert "--port 18300" in detail and "--host 127.0.0.1" in detail
    # The sample carries a JSON blob as one token; a token that is not a flag
    # cannot be mistaken for one.
    assert any(t.startswith("{") for t in sample)


def test_the_argv_reader_takes_the_equals_spelling_too():
    argv = ["vllm", "serve", "m", "--host=127.0.0.1", "--port=18300"]
    assert GATE.tier_a_url_from_argv(argv)[0] == "http://127.0.0.1:18300"


def test_the_last_port_wins_as_argparse_would():
    argv = ["vllm", "serve", "m", "--port", "8000", "--host", "127.0.0.1", "--port", "18300"]
    assert GATE.tier_a_url_from_argv(argv)[0] == "http://127.0.0.1:18300"


@pytest.mark.parametrize(
    ("host", "expected", "note"),
    [
        ("0.0.0.0", "http://127.0.0.1:18300", "every interface"),
        ("::", "http://[::1]:18300", "every interface"),
        ("127.0.0.2", "http://127.0.0.2:18300", ""),
    ],
)
def test_an_address_meaning_every_interface_is_probed_on_loopback(host, expected, note):
    url, detail = GATE.tier_a_url_from_argv(["vllm", "serve", "m", "--host", host,
                                             "--port", "18300"])
    assert url == expected
    assert host in detail
    assert (note in detail) if note else ("every interface" not in detail)


def test_an_absent_host_is_loopback_and_says_so():
    url, detail = GATE.tier_a_url_from_argv(["vllm", "serve", "m", "--port", "18300"])
    assert url == "http://127.0.0.1:18300"
    assert "no --host in the argv" in detail


@pytest.mark.parametrize(
    ("argv", "why"),
    [
        ([], "empty"),
        (_argv_without(LIVE_ENGINE_ARGV, "--port"), "no --port"),
        (["vllm", "serve", "m", "--host", "127.0.0.1", "--port"], "no --port"),
        (["vllm", "serve", "m", "--port", "--host", "127.0.0.1"], "no --port"),
        (["vllm", "serve", "m", "--port", "18300", "--port"], "no --port"),
        (["vllm", "serve", "m", "--port", "notaport"], "not a port number"),
        (["vllm", "serve", "m", "--port", "0"], "not a port number"),
        (["vllm", "serve", "m", "--port", "65536"], "not a port number"),
    ],
)
def test_an_argv_the_reader_does_not_understand_raises_instead_of_defaulting(argv, why):
    """Every one of these is an "I could not find it", and none of them is a
    port. A dangling `--port` ERASES an earlier value on purpose: the argv is
    then not something this function understands, and saying so is the point."""
    with pytest.raises(GATE.EngineArgvUnreadable) as excinfo:
        GATE.tier_a_url_from_argv(argv)
    assert why in str(excinfo.value)


def test_read_engine_argv_parses_the_captured_inspect_output(monkeypatch):
    """The impure half, against `docker inspect`'s own stdout for the live
    container. `.Path` + `.Args` IS the live argv."""
    seen: list[list[str]] = []

    def _docker(args, timeout):
        seen.append(list(args))
        return 0, LIVE_INSPECT_STDOUT, ""

    monkeypatch.setattr(GATE, "_docker", _docker)
    argv, source = GATE.read_engine_argv("qwen38-flash", 15.0)
    assert argv == LIVE_ENGINE_ARGV
    assert source == "docker inspect qwen38-flash"
    # The CONTAINER NAME is the handle, and `docker exec` is never reached.
    assert seen == [["inspect", "--format", GATE.INSPECT_ARGV_FORMAT, "qwen38-flash"]]


@pytest.mark.parametrize(
    ("rc", "out", "err", "why"),
    [
        (1, "", "error: no such object: qwen38-flash\n", "exit 1"),
        (0, "not json at all\n", "", "unparseable"),
        (0, '{"path": "vllm"}\n', "", "unparseable"),
    ],
)
def test_read_engine_argv_says_it_could_not_read_rather_than_guessing(
        monkeypatch, rc, out, err, why):
    monkeypatch.setattr(GATE, "_docker", lambda args, timeout: (rc, out, err))
    argv, source = GATE.read_engine_argv("qwen38-flash", 15.0)
    assert argv is None
    assert why in source
    assert "18300" not in source and "8000" not in source


def test_a_docker_that_is_not_there_is_a_reason_and_not_a_traceback(monkeypatch):
    """A gate never raises: the box may have no docker at all."""
    def _explode(args, timeout):
        raise FileNotFoundError("docker")

    monkeypatch.setattr(GATE, "_docker", _explode)
    argv, source = GATE.read_engine_argv("qwen38-flash", 15.0)
    assert argv is None and "FileNotFoundError" in source


# ============================================ the tool's own load-bearing shape


def test_the_gate_imports_nothing_from_brain():
    """LOAD-BEARING, and the reason the gate is a copy and not an import: a
    half-applied refactor leaves `brain` un-importable for about a minute
    (gx10-1, 2026-09-25 05:5xZ), and that is exactly the minute a gate is
    wanted. THE TESTS IMPORT THE WRITER; THE TOOL DOES NOT."""
    tree = ast.parse(TOOL_PATH.read_text())
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module)
    assert imported, "the AST walk found no imports at all, so it proves nothing"
    offenders = [name for name in imported if name == "brain" or name.startswith("brain.")]
    assert offenders == [], offenders


def _identifiers_and_operators(path: Path) -> str:
    """The tool's code with every string literal and comment dropped: what is
    left is names and punctuation, where a function called `pgrep_engine` would
    live."""
    with path.open() as handle:
        return " ".join(
            token.string for token in tokenize.generate_tokens(handle.readline)
            if token.type not in (tokenize.COMMENT, tokenize.STRING)
        )


def _strings_that_are_not_docstrings(path: Path) -> list[str]:
    """Every string constant in the tool except the docstrings.

    A pattern match is necessarily a STRING (`["pgrep", "-f", name]`), and the
    docstrings are the prose that FORBIDS one -- so a check over the whole file
    matches the warning and a check over the code alone matches neither. This
    file's first attempt did the latter and a mutant that added
    `["pgrep", "-f", container]` survived it (2026-09-26 13:2xZ).
    """
    tree = ast.parse(path.read_text())
    prose: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef
                          | ast.AsyncFunctionDef):
            continue
        first = node.body[0] if node.body else None
        if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            prose.add(id(first.value))
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in prose]


def test_the_gate_never_looks_for_a_process_by_pattern():
    """`pgrep -f` matches the SEARCHER's own command line and has twice
    reported nonsense on this box (task 40 B.4, and the same worker four hours
    later with the pattern inside its own command). The fix is a different tool,
    never a more careful pattern: the container NAME. `pkill` is here for the
    same reason -- the gate stops nothing, and `pkill -x` killed the live
    transcriber for 22 s on 2026-09-25."""
    code = _identifiers_and_operators(TOOL_PATH)
    literals = _strings_that_are_not_docstrings(TOOL_PATH)
    assert "subprocess" in code, "the tokenizer found no code at all, so this proves nothing"
    assert any("inspect" in s for s in literals), \
        "the AST found no payload strings, so this proves nothing"
    for forbidden in ("pgrep", "pkill", "killall"):
        assert forbidden not in code, forbidden
        assert not [s for s in literals if forbidden in s], forbidden


def test_every_docker_call_a_whole_gate_read_makes_is_a_permitted_read(
        capsys, monkeypatch, tmp_path, tier_a_ok):
    """`docker exec` is refused and stays refused; `docker inspect` and `docker
    logs` are the permitted reads. Read at RUNTIME, over a whole gate call that
    reads both the serve line and the argv, because the serve-line reader
    builds its argument lists in a variable and a source-level check would have
    to guess at them."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    port = int(tier_a_ok.rsplit(":", 1)[1])
    argv = _argv_with_port(LIVE_ENGINE_ARGV, port)
    calls: list[list[str]] = []

    def _docker(args, timeout):
        calls.append([str(a) for a in args])
        if args[0] == "inspect" and "{{json .Args}}" in args[2]:
            return 0, json.dumps({"path": argv[0], "args": argv[1:]}), ""
        if args[0] == "inspect":
            return 0, "2026-09-26T00:00:00.000000000Z\n", ""
        return 0, "", "2026-09-26T00:00:01.000Z INFO:     Application startup complete.\n"

    monkeypatch.setattr(GATE, "_docker", _docker)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db),
        "--stt-url", tier_a_ok, "--tts-url", tier_a_ok])
    assert code == 0
    assert verdicts(payload) == ["OPEN"] * 5
    #: **273 MOVED THE ORDER AND NOT THE CLAIM.** Clause 2 may now bound on the
    #: container's `StartedAt` when the serve line is ABSENT and Tier A answers
    #: 200, so `read_gate` probes clause 3 -- which reads the argv with its own
    #: `inspect` -- BEFORE the store is opened and before the serve line is
    #: looked for. The claim this arm makes is unchanged: every docker call a
    #: whole gate read makes is an `inspect` or a `logs`, never an `exec`, and
    #: every one of them names the container.
    assert [call[0] for call in calls] == ["inspect", "inspect", "logs", "logs"], calls
    assert set(call[0] for call in calls) == {"inspect", "logs"}, calls
    assert all(TEST_CONTAINER in call for call in calls), calls


def test_the_hand_written_error_format_is_still_the_writers_own():
    """The one expression this file reproduces by hand, checked against the
    writer's source. The bench harness checked it against the live store's own
    39 ERROR rows; a test cannot do that without depending on the live box, so
    it reads the statement instead."""
    source = ENGINE_SOURCE.read_text()
    assert 'run.error = f"{type(exc).__name__}: {exc}"' in source
    # And the expression this file uses produces that shape.
    assert error_text(ValueError("x")) == "ValueError: x"


def test_the_state_names_copied_into_the_gate_are_still_the_writers():
    """Every name in the gate is a COPY with its `file:line`, and a copy that
    has drifted is a reader naming a state no writer writes. So the copies are
    compared against `brain.turn.states` -- which this test imports and the
    tool must not."""
    assert GATE.ALL_STATES == tuple(state.name for state in RunState)
    assert set(GATE.TERMINAL_STATES) == {s.name for s in RunState if s.terminal}
    assert set(GATE.NON_TERMINAL_STATES) == {s.name for s in RunState if not s.terminal}
    assert GATE.NON_TERMINAL_STATES == ("PENDING", "STREAMING")
    # `runs.state` carries the member NAME (`RunState.stored`), never the wire
    # spelling, which is lowercase.
    assert {s.stored for s in RunState} == set(GATE.ALL_STATES)


def test_the_timestamp_shape_copied_into_the_gate_round_trips_the_writers_own(tmp_path):
    """The bound is built in Python to the precision the column carries. The
    proof is a stamp the WRITER wrote: normalising it must not change it."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    written = str(_wrong_shape_text(db, "SELECT max(ts) FROM runs"))
    assert GATE.normalise_store_ts(written) == written
    assert len(written) == 24 and written[10] == "T" and written.endswith("Z")
    assert len(GATE._iso_ms(dt.datetime.now(dt.UTC))) == len(written)


def test_the_tool_under_test_is_the_one_beside_this_file():
    """The receipt that a run in a worktree measured that worktree. The module
    was loaded from `parents[1]/tools/quiet_gate.py`, so if this file is the
    worktree's then so is the gate; a run whose gate came from the live tree
    would fail here (CLAUDE.md, task 106 D's "agreement with itself about the
    wrong environment")."""
    assert Path(GATE.__file__).resolve() == TOOL_PATH.resolve()
    assert Path(GATE.__file__).resolve().parents[1] == Path(__file__).resolve().parents[1]


# ===================== clause 5, Ryan's quiet -- WAIVED BY DEFAULT 2026-10-05
#
# THE DEFAULT IS 0 since 2026-10-05, on Ryan's word ("No wait. I've said
# multiple times nothing needs to consider my interactions before a restart",
# 2026-10-03 23:4xZ; "make the edit", 2026-10-05 ~23:3xZ). The clause is still
# READ and PRINTED on every run and can still FAIL on its instrument checks;
# only the WAIT is waived. So the tests below come in two kinds, and which kind
# a test is must be read off its argv:
#   * NO `--courtesy-seconds`  -> the DEFAULT, waived, OPEN with the elapsed
#     printed. This is the behaviour Ryan asked for.
#   * `--courtesy-seconds 600` -> the courtesy RULED 2026-09-18, asked for by
#     value. This is the way back, and it still bites; three tests that used to
#     inherit 600 from the default now pass it explicitly, with their intent
#     unchanged.
#
# THE FAULT THIS CLAUSE EXISTS FOR. On 2026-10-01 23:06:50Z a perception restart
# was taken 577.8 s after Ryan's last turn with the FOUR-clause gate reading
# OPEN, because clause 1 asks about runs in flight and nothing asked about his
# quiet. The 600 s was a number a worker remembered and computed by hand for the
# message; it is now a clause, which is the difference CLAUDE.md names.
#
# EVERY FIXTURE ROW HERE IS WRITTEN BY THE WRITER (`Store.append("turns", ...)`,
# the same call `brain` makes), so the column set and the `ts` format are the
# writer's. ONE THING IS HAND-WRITTEN AND NAMED HERE, the third such exception
# in this file: `turn_ts`, because `brain.store.store.utcnow()` takes no instant
# and a clause about an ELAPSED cannot be driven without choosing one.
# `test_the_hand_written_turn_stamp_is_the_writers_own` holds the two together.


def turn_ts(when: dt.datetime) -> str:
    """`brain/src/brain/store/store.py:125-127`'s expression, at a chosen instant."""
    return (when.astimezone(dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _store_with_a_user_turn(path: Path, ago_seconds: float | None,
                            *, role: str = "user", source: str | None = "voice",
                            at: dt.datetime | None = None) -> str:
    """One turn through the writer, then its `ts` moved to `ago_seconds` ago.

    `ago_seconds=None` leaves the writer's own stamp, which is "just now".
    """
    _store_open_on_a_finished_run(path)          # clauses 1 and 2 stay OPEN
    with _open_store(path) as store:
        store.append("turns",
                     {"session_id": "fixture-quiet-gate", "role": role,
                      "turn_seq": 1, "source": source},
                     writer="test-quiet-gate")
    if ago_seconds is None:
        con = sqlite3.connect(path)
        try:
            stamp = str(con.execute("SELECT max(ts) FROM turns").fetchone()[0])
        finally:
            con.close()
        return stamp
    now = at or dt.datetime.now(dt.UTC)
    stamp = turn_ts(now - dt.timedelta(seconds=ago_seconds))
    con = sqlite3.connect(path)
    try:
        con.execute("UPDATE turns SET ts = ? WHERE role = ?", (stamp, role))
        con.commit()
    finally:
        con.close()
    return stamp


def _append_turn(path: Path, *, source: str | None, ago_seconds: float,
                 role: str = "user", turn_seq: int = 2,
                 at: dt.datetime | None = None) -> str:
    """ONE MORE `turns` ROW THROUGH THE WRITER, at a chosen instant.

    `_store_with_a_user_turn` stamps BY ROLE and so moves every row of that
    role at once; this one stamps the row it has just written, BY `id`, which
    is what a fixture needs to hold his turn and the robot's at two different
    instants. The stamp is hand-written for the reason named at the top of this
    section (`utcnow()` takes no instant) and nothing else is: `source` is
    passed to the WRITER, so the column's own CHECK is exercised by the fixture
    rather than bypassed by an UPDATE.

    NO `text` IS WRITTEN, here or in `_store_with_a_user_turn`. `turns.text`
    carries Ryan's words and no fixture in this file has ever needed one; every
    row here is synthetic and its stamp is invented.
    """
    with _open_store(path) as store:
        store.append("turns",
                     {"session_id": "fixture-quiet-gate", "role": role,
                      "turn_seq": turn_seq, "source": source},
                     writer="test-quiet-gate")
    stamp = turn_ts((at or dt.datetime.now(dt.UTC))
                    - dt.timedelta(seconds=ago_seconds))
    con = sqlite3.connect(path)
    try:
        rowid = con.execute("SELECT max(id) FROM turns").fetchone()[0]
        con.execute("UPDATE turns SET ts = ? WHERE id = ?", (stamp, rowid))
        con.commit()
    finally:
        con.close()
    return stamp


def _turns_source_domain() -> tuple[str, ...]:
    """The `turns.source` CHECK's membership, PARSED OUT OF THE TRACKED SCHEMA.

    NOT out of the live store (`~/.local/share/hexapod/hexapod.db`): a test
    that read the box would be a test of the box, and this file is hermetic by
    design (property 4 at the top). The parse is SCOPED to the `turns` CREATE
    TABLE block, because `schema.sql` carries two other `source` CHECKs -- the
    head/body fusion column and `ledger.source` -- and a file-wide regex would
    return whichever came first.
    """
    schema = (REPO_ROOT / "brain" / "src" / "brain" / "store"
              / "schema.sql").read_text()
    block = re.search(r"CREATE TABLE IF NOT EXISTS turns \((.*?)\n\);",
                      schema, re.S)
    assert block, "the `turns` CREATE TABLE block is not in schema.sql"
    check = re.search(
        r"source\s+TEXT\s+CHECK\s*\(\s*source IS NULL OR source IN\s*\(([^)]*)\)",
        block.group(1), re.S)
    assert check, (
        "the `turns.source` CHECK is not in the shape this test parses. Re-read "
        "the column in schema.sql and fix the pattern; do NOT delete the "
        "assertion -- an absence check that cannot tell `removed` from `never "
        "there` is the fault this whole test exists to avoid.")
    return tuple(v.strip().strip("'") for v in check.group(1).split(","))


def test_the_hand_written_turn_stamp_is_the_writers_own():
    """The only hand-written stamp in this file, held against the writer's.

    Not compared instant-to-instant (that flakes on a second boundary): the
    shape is asserted on both sides, and 24 characters with `T` at index 10, a
    three-digit fraction and a trailing `Z` is the whole of the contract the
    clause's `max(ts)` depends on."""
    from brain.store.store import utcnow as writer_utcnow
    shape = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
    assert shape.match(writer_utcnow()), writer_utcnow()
    assert turn_ts(dt.datetime(2026, 1, 2, 3, 4, 5, 678000, tzinfo=dt.UTC)) \
        == "2026-01-02T03:04:05.678Z"
    assert shape.match(turn_ts(dt.datetime.now(dt.UTC)))
    assert len(writer_utcnow()) == len(turn_ts(dt.datetime.now(dt.UTC))) == 24


def test_the_role_copied_into_the_gate_is_the_writers_own():
    """`'user'` is a COPY, like every other name in the tool, so it is compared
    against the column's own CHECK rather than trusted. The tool must not import
    the schema; this file does."""
    schema = (REPO_ROOT / "brain" / "src" / "brain" / "store" / "schema.sql").read_text()
    assert "role          TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system'))" \
        in schema
    assert GATE.TURN_ROLES == ("user", "assistant", "system")
    assert GATE.RYAN_ROLE == "user"


def test_the_turns_source_domain_is_classified_into_exactly_three_buckets():
    """EVERY VALUE `turns.source` CAN HOLD HAS A BUCKET, AND THE COUNT CLOSES.

    THIS TEST EXISTS IN ORDER TO GO RED. When brief 163's migration widens the
    CHECK, the new value falls into no bucket and this fails NAMING it and
    saying what to do, which is how the next reader is HANDED the bucket
    decision instead of inheriting whatever `source IN ('voice','web')` happens
    to do with a value nobody classified. A REMOVED value fails it from the
    other side, because the domain's size is asserted against a LITERAL: a
    bucket tuple that drifted along with the schema cannot satisfy it.

    "A closed count with a denominator beats a shape to watch for." The three
    buckets are THE TOOL'S OWN CONSTANTS, the same ones clause 5's SQL is built
    from, not a second copy -- a name two components both spell will be spelled
    two ways.

    THE SCHEMA IS READ, THE STORE IS NOT. `schema.sql` is tracked; the live
    database is a fact about one box at one instant.
    """
    domain = _turns_source_domain()
    buckets = {
        "Ryan's channels": GATE.RYAN_SOURCES,
        "the robot's own": GATE.ROBOT_SOURCES,
        "another human who is not Ryan": GATE.OVERHEARD_SOURCES,
    }
    classified = [v for members in buckets.values() for v in members]

    # THE ACTIONABLE ASSERTION COMES FIRST, and the order matters: an earlier
    # draft put the exact-tuple pin at the top, so a widened CHECK failed with
    # pytest's "Left contains one more item: 'sms'" and the reader never
    # reached the message telling them what to DO. A test written to hand
    # somebody a decision has to fail on the sentence that names it (driven
    # 2026-10-13 against a schema with a fifth value; the message below is what
    # a reader now sees).
    unclassified = [v for v in domain if v not in classified]
    assert not unclassified, (
        f"turns.source has grown {unclassified} and NO bucket claims it. PICK A "
        f"BUCKET for each value in tools/quiet_gate.py: RYAN_SOURCES (one of "
        f"HIS channels -- a row on it moves his quiet timer), ROBOT_SOURCES "
        f"(the robot's own words) or OVERHEARD_SOURCES (a human who is not "
        f"Ryan, counted separately by name). Then widen the literal 7 below. "
        f"Until a bucket is picked, clause 5 treats {unclassified} as NOT HIS, "
        f"which may be the wrong answer and is nobody's decision yet. "
        f"docs/tasks/163-the-unlabelled-robot-turns.md owns this.")
    removed = [v for v in classified if v not in domain]
    assert not removed, (
        f"the tool buckets {removed}, which turns.source no longer admits. A "
        f"bucket for a value the column cannot hold is a dead branch that no "
        f"row can ever reach: remove it from tools/quiet_gate.py (RYAN_SOURCES, "
        f"ROBOT_SOURCES or OVERHEARD_SOURCES) and narrow the literal 7 below.")

    # THE COUNT CLOSES AGAINST A LITERAL, which is the half that catches a
    # REMOVAL that the bucket tuples followed: if the schema loses a value and
    # the tool loses it too, every membership check above still passes and only
    # this literal says the domain changed.
    #: TASK 163 WIDENED THIS FROM 4 TO 7, which is the edit this assertion
    #: exists to demand: `presence`, `iv_proposal` and `iv_proposal_deliver`
    #: joined the CHECK in migration 0021 and all three are ROBOT_SOURCES. The
    #: test did its job -- it went red in gx10-2's 163 receipt with the message
    #: below and handed over the bucket decision rather than letting clause 5
    #: silently treat three of the robot's own paths as not-his.
    #: BRIEF 429 WIDENED IT TO 8: `inner_life` (migration 0023), the inner
    #: life's pass, bucketed as the robot's own. BRIEF 535 WIDENED IT TO 9:
    #: `timer` (migration 0025), a timer he set firing -- the robot's own turn.
    assert len(domain) == 9, (
        f"turns.source now admits {len(domain)} values, not 9: {domain}. PICK A "
        "BUCKET for each new one in tools/quiet_gate.py -- RYAN_SOURCES, "
        "ROBOT_SOURCES or OVERHEARD_SOURCES -- then widen this literal. "
        "A brief that widens the CHECK owns that decision, as 163 did.")
    assert GATE.TURN_SOURCES == domain, (
        f"the tool's copy of the CHECK has drifted from the schema: "
        f"{GATE.TURN_SOURCES} against {domain}. The tool quotes "
        f"the turns.source CHECK in schema.sql verbatim (grep the CHECK, not "
        f"a line number) and slices its buckets out of that tuple, "
        f"so it must be re-quoted in the same commit as any migration.")
    # THE CHECK'S OWN ORDER, pinned LAST. The tool's buckets are SLICES of its
    # copy of this tuple, so a REORDER in the schema would silently re-bucket
    # every value while the size and the membership checks all still passed --
    # this is the only assertion here that can see it.
    #: TASK 163 appended three values. The ORDER matters because the tool's
    #: buckets are POSITIONAL slices of its copy of this tuple, so the new
    #: names go at the END and `ROBOT_SOURCES` becomes `[3:7]` -- an insert in
    #: the middle would silently re-bucket every value after it while the size
    #: and membership assertions above all still passed.
    assert domain == ("voice", "web", "overheard", "social",
                      "presence", "iv_proposal", "iv_proposal_deliver",
                      "inner_life", "timer"), (
        f"the CHECK's values have been REORDERED to {domain}. "
        f"tools/quiet_gate.py slices its buckets positionally "
        f"(RYAN_SOURCES = TURN_SOURCES[0:2] and so on), so a reorder "
        f"re-buckets every value silently: re-read the slices against the new "
        f"order before updating this pin.")
    assert buckets == {
        "Ryan's channels": ("voice", "web"),
        #: TASK 163: the robot's own turns are now FOUR paths, not one. A
        #: presence wake, both inner-voice turns and a remark are all the
        #: robot's and none of them is his -- so none of them may move his
        #: quiet timer, which is what this bucket decides.
        "the robot's own": ("social", "presence", "iv_proposal",
                            "iv_proposal_deliver", "inner_life", "timer"),
        "another human who is not Ryan": ("overheard",),
    }, buckets
    # EXACTLY ONE bucket each, and the count CLOSES against the domain's size.
    assert len(classified) == len(set(classified)) == len(domain) == 9, classified
    assert sorted(classified) == sorted(domain), (classified, domain)
    # NULL IS THE FOURTH STATE THE CHECK ADMITS and is in NO bucket by design:
    # `source IS NULL OR source IN (...)`. Brief 163 owns what those rows are;
    # this gate's job is that they are VISIBLE, which the breakdown does.
    assert None not in classified
    assert GATE.TURN_SOURCE_UNLABELLED not in classified
    assert GATE.TURN_SOURCE_UNLABELLED == "(NULL)", (
        "the unlabelled line must be NAMED. sqlite3's shell renders NULL and "
        "the empty string identically and this project has already paid for a "
        "reader that could not tell them apart.")


def test_the_600_is_a_copy_of_a_stated_courtesy_and_not_a_derivation():
    """600 s is a STATED courtesy with recorded provenance, and this test holds
    the copy against THE TOOL'S OWN TEXT, which carries that provenance in
    full -- not against the prose documents the provenance cites.

    WHY NOT THE PROSE. Until 2026-10-03 this test read `CLAUDE.md` and
    `docs/HANDOFF-PLANNING-SESSION.md` and asserted phrases out of them, which
    made both documents GATED CODE PATHS under the read-dependency rule: the
    handoff is appended to many times a day, and on 2026-10-03 three PROSE
    commits voided another box's forty-six-minute receipt through this read.
    A test of a copy holds the copy against something a reviewer of the copy is
    already reading, and the clause-5 docstring in `tools/quiet_gate.py` is
    that thing: it states the origin, the basis, and that the figure was
    CHOSEN. Delete that paragraph, or re-describe 600 as derived, and this test
    goes red (seen to fail, 2026-10-03: a copy of the tool with the provenance
    stripped failed assertions (1)-(5) below).

    DELIBERATELY UNHELD, and named here rather than smuggled back in as a
    read: that `CLAUDE.md`'s own 600 s paragraph still carries the rule and its
    basis, and that `docs/HANDOFF-PLANNING-SESSION.md:6603` still reads as the
    tool quotes it. Nothing in this file reads either document, so nothing here
    can tell. The tool's CITATION of them is asserted; their CONTENT is not.
    An unheld property stated is better than a gate coupled to prose.

    IT IS NOT A DERIVED BOUND, and the test says so with an assertion rather
    than a comment: a derivation was attempted (the engine's start-to-serving
    gap) and REFUTED -- a brain restart does not restart the engine, so that gap
    is not the span the courtesy covers. The table of engine measurements that
    backed it is gone from the tool, and `COURTESY_DERIVATION` must not come
    back: the absence is asserted, because a comment claiming a basis the rule
    does not have is the fault this project names most often, and a deleted
    table is re-added by the next reader who wants a number to look derived."""
    # THE RULED FIGURE, pinned where it now lives. It stopped being the DEFAULT
    # on 2026-10-05 (see `test_the_default_courtesy_is_zero_and_that_is_pinned`)
    # and survives as a named historical constant, so its provenance is still
    # ENFORCED and not merely commented: the two assertions below are the ones
    # that stood on `COURTESY_SECONDS` until the default moved, moved onto the
    # constant that still carries 600.
    assert GATE.COURTESY_SECONDS_RULED_2026_09_18 == 600
    assert GATE.COURTESY_SECONDS_RULED_2026_09_18 == 10 * 60, \
        "the ten-minute lull, in seconds"
    assert not hasattr(GATE, "COURTESY_DERIVATION"), \
        "the refuted engine-boot derivation is back in the tool"

    # NORMALISED, for the reason the next test gives: the tool's docstring
    # wraps at 79 columns, so a phrase assertion against the raw text is an
    # assertion about where the line breaks fell.
    flat = re.sub(r"\s+", " ", TOOL_PATH.read_text())

    # (1) THE TOOL STATES ITS OWN PROVENANCE, with the origin's address.
    assert "WHERE THE 600 COMES FROM" in flat
    assert "docs/HANDOFF-PLANNING-SESSION.md:6603" in flat
    assert "courtesy, not a rule: his word or a ten-minute lull" in flat, \
        "the 2026-09-18 ruling the figure is a copy of"
    assert "THE TEN-MINUTE LULL IS WHERE 600 COMES FROM" in flat

    # (2) AND STATES THAT 600 IS NOT DERIVED -- in both places a reader
    # arrives from: the clause docstring and the constant's own comment.
    assert "AND IT IS NOT A DERIVED BOUND" in flat
    assert "A STATED COURTESY, NOT A DERIVED BOUND" in flat
    assert "SO THERE IS NO DERIVATION HERE, AND THERE IS NOT MEANT TO BE ONE" in flat
    assert "There is deliberately NO table of measurements behind this number" in flat

    # (3) THE BASIS IT ACTUALLY HAS: a judgement about what a brain restart
    # costs him, not a measured span -- and the ten minutes was CHOSEN.
    assert "a brain restart mutes the robot for minutes and re-warms the prefix" in flat
    assert "the ten minutes was CHOSEN, not read" in flat
    assert "held ten minutes after his 01:43:33Z turn" in flat

    # (4) Ryan's only recorded words on it are a declining of it, which is why
    # the DEFAULT is 0 from 2026-10-05 (it was `--courtesy-seconds 0` at the
    # call site until then; the quote he gave is unchanged and still cited).
    assert "go ahead with any resets without waiting for my confirmation" in flat

    # (5) And the failure the clause exists to prevent.
    assert "577.8 s after his last turn with the four-clause gate reading OPEN" in flat


def test_the_tool_records_that_the_engine_derivation_was_refuted():
    """The refutation is kept IN THE TOOL, not only in a commit message: the
    next reader to think "600 looks arbitrary, let me derive it" has to walk
    past the measurement that was tried and the reason it is the wrong
    quantity. A retraction that lives only in history is a retraction nobody
    reads."""
    # NORMALISED, because the docstring wraps at 79 columns and a phrase
    # assertion against the raw text is an assertion about where the line
    # breaks fell (this test's own first red, 2026-10-03).
    source = re.sub(r"\s+", " ", TOOL_PATH.read_text())
    assert "A BRAIN RESTART DOES NOT RESTART THE ENGINE" in source
    assert "IT IS A STATED COURTESY WITH RECORDED PROVENANCE" in source
    assert "AND IT IS NOT A DERIVED BOUND" in source
    assert "docs/HANDOFF-PLANNING-SESSION.md:6603" in source
    # The two engine readings live where they are true, and the tool says where.
    assert "docs/results/130-phase-a-arming.md" in source
    assert "13,640 s later" in source


def test_clause_5_is_shut_while_he_has_been_quiet_for_less_than_the_window(
        capsys, tmp_path, all_open):
    """The 2026-10-01 fault, as a test: 577.8 s of quiet, every other clause
    OPEN, and the gate must still be SHUT.

    `--courtesy-seconds 600` IS NOW EXPLICIT HERE and the test's intent is
    unchanged: it drives the clause AS RULED, which from 2026-10-05 is asked
    for by value instead of inherited from the default. The same fixture under
    the DEFAULT is the subject of
    `test_the_default_courtesy_waives_and_the_gate_reads_open`, and the pair is
    the whole of the change: the clause still bites when it is asked for, and
    it is not asked for by default."""
    db = tmp_path / "runs.db"
    stamp = _store_with_a_user_turn(db, 577.8)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--courtesy-seconds", "600",
                                      "--serve-since", EARLY, *all_open])
    assert code == 1, "a four-clause gate read this OPEN and the restart was taken"
    assert verdicts(payload) == ["OPEN", "OPEN", "OPEN", "OPEN", "SHUT"]
    c5 = clause(payload, 5)
    assert 577.0 < c5["elapsed_seconds"] < 580.0, c5["elapsed_seconds"]
    assert c5["last_user_turn_ts"] == stamp
    assert "UNDER" in c5["reading"]


def test_clause_5_is_open_once_the_window_has_passed(capsys, tmp_path, all_open):
    """The courtesy asked for by value and MET. `--courtesy-seconds 600` is
    explicit since 2026-10-05 for the reason the test above records."""
    db = tmp_path / "runs.db"
    _store_with_a_user_turn(db, 601.0)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--courtesy-seconds", "600",
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    assert verdicts(payload) == ["OPEN"] * 5
    assert "past the 600 s window" in clause(payload, 5)["reading"]


def test_the_boundary_second_is_the_window_being_MET_and_not_exceeded(
        capsys, tmp_path, all_open):
    """`elapsed < courtesy` is SHUT, so exactly 600 s is OPEN. Driven from both
    sides of the same bound with a one-second step, because an off-by-one here
    is the difference between the clause the rule describes and a clause that
    waits for ever on a 600 s rule.

    The bound is passed by value since 2026-10-05: this is a test about the
    COMPARISON, and it must keep driving a non-zero courtesy whatever the
    default is -- a default of 0 takes the `courtesy_seconds == 0` branch and
    never reaches the comparison this test is about."""
    seen = {}
    for ago in (599.0, 600.5):
        db = tmp_path / f"runs-{ago}.db"
        _store_with_a_user_turn(db, ago)
        code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                          "--courtesy-seconds", "600",
                                          "--serve-since", EARLY, *all_open])
        seen[ago] = (code, clause(payload, 5)["verdict"])
    assert seen == {599.0: (1, "SHUT"), 600.5: (0, "OPEN")}, seen


def test_a_store_with_no_user_turn_is_open_and_says_the_instrument_answered(
        capsys, tmp_path, all_open):
    """"I could not find it" and "it is not there" are different answers (task
    99 G.1). An empty `turns` table is the second: there is no last turn, so no
    courtesy is owed, and that is a MEASUREMENT and not a clause that passed by
    failing to evaluate."""
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    c5 = clause(payload, 5)
    assert c5["verdict"] == "OPEN"
    assert c5["user_turns_all_time"] == 0
    assert c5["elapsed_seconds"] is None
    assert "instrument ANSWERED" in c5["reading"]


def test_an_assistant_turn_is_not_his_turn(capsys, tmp_path, all_open):
    """The robot talking is not Ryan talking. A clause that counted any turn
    would hold the gate shut on the robot's own voice -- and the robot speaks
    LAST, so it would never open."""
    db = tmp_path / "runs.db"
    _store_with_a_user_turn(db, 1.0, role="assistant")
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    c5 = clause(payload, 5)
    assert c5["verdict"] == "OPEN"
    assert c5["user_turns_all_time"] == 0, "an assistant row was counted as his"


def test_a_social_row_is_the_robots_own_impulse_and_not_his_turn(
        capsys, tmp_path, all_open):
    """THE FAULT, DRIVEN. A `role='user'`/`source='social'` row is the ROBOT
    talking to itself, and until 2026-10-13 it reset Ryan's quiet timer.

    Migration 0020 (task 137 E2) writes the social layer's own impulses with
    `role='user'` because they stand where a person's turn goes -- the
    user/assistant pairing is what every reader of the history is built on.
    `brain/src/brain/context/history.py:205-222` calls that row "THE ONE PLACE
    A WRONG LABEL PUTS THE ROBOT'S WORDS IN RYAN'S MOUTH"; this clause was the
    second such place. On gx10-1's live store on 2026-10-13 the clause read his
    quiet as 255 s when his last VOICE turn was 71 minutes old, and under
    `--courtesy-seconds 600` that would have held a restart SHUT indefinitely
    on the robot's own activity.

    THE FIXTURE SITS WHERE THE WRONG GATE AND THE RIGHT ONE DISAGREE, and the
    wrong gate's reading is ASSERTED (W5) rather than described. The courtesy
    is passed BY VALUE so the VERDICT discriminates too: at the waived default
    both gates read OPEN and only the elapsed would differ.

    RED BEFORE (2026-10-13, the pre-change tool): `assert
    c5["last_user_turn_ts"] == his` fails -- the clause names the robot's row,
    reads 5 s of quiet, and the gate exits 1 on a SHUT clause 5.
    """
    db = tmp_path / "runs.db"
    his = _store_with_a_user_turn(db, 3600.0)            # voice, an hour ago
    robot = _append_turn(db, source="social", ago_seconds=5.0)
    assert robot > his, "the premise: the robot spoke after he did"
    assert _wrong_shape_text(db, W5_EVERY_USER_ROW_IS_HIS) == robot, \
        "the premise: the robot's row IS the newest role='user' row"

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--courtesy-seconds", "600",
                                      "--serve-since", EARLY, *all_open])
    c5 = clause(payload, 5)
    assert c5["last_user_turn_ts"] == his, \
        "the robot's own impulse was read as Ryan's last turn"
    assert c5["elapsed_seconds"] > 3000, c5["elapsed_seconds"]
    assert c5["verdict"] == "OPEN"
    assert code == 0, "a 600 s courtesy was held on the robot talking to itself"
    # NOT DROPPED -- COUNTED, under the robot's own name, with the denominator.
    assert c5["ryan_turns_all_time"] == 1
    assert c5["user_turns_all_time"] == 2
    lines = {r["label"]: r for r in c5["turns_by_source"]}
    assert lines["social"]["turns"] == 1
    assert lines["social"]["bucket"] == "the robot's own"
    assert lines["voice"]["turns"] == 1


def test_an_overheard_row_is_another_human_and_lands_in_its_own_count(
        capsys, tmp_path, all_open):
    """AN OVERHEARD TURN IS NOT RYAN'S EITHER, and is counted BY NAME.

    `overheard` is a person who was not addressed to the robot and is not
    necessarily him. The pre-2026-10-13 clause counted it as his, which reads
    as "he has just spoken" when somebody else in the room did; the ruling of
    2026-10-13 counts it separately rather than in either of the other two
    buckets, because folding it into the robot's would be as wrong as folding
    it into his.

    RED BEFORE (2026-10-13): `assert c5["last_user_turn_ts"] == his` fails --
    the clause names the overheard row, reads 7 s, and the gate exits 1.
    """
    db = tmp_path / "runs.db"
    his = _store_with_a_user_turn(db, 3600.0)
    heard = _append_turn(db, source="overheard", ago_seconds=7.0)
    assert _wrong_shape_text(db, W5_EVERY_USER_ROW_IS_HIS) == heard, \
        "the premise: the overheard row IS the newest role='user' row"

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--courtesy-seconds", "600",
                                      "--serve-since", EARLY, *all_open])
    c5 = clause(payload, 5)
    assert c5["last_user_turn_ts"] == his, \
        "another human's turn was read as Ryan's last turn"
    assert c5["elapsed_seconds"] > 3000, c5["elapsed_seconds"]
    assert c5["verdict"] == "OPEN"
    assert code == 0
    assert c5["ryan_turns_all_time"] == 1, "an overheard turn was counted as his"
    assert "overheard" not in c5["ryan_sources"]
    lines = {r["label"]: r for r in c5["turns_by_source"]}
    assert lines["overheard"]["turns"] == 1
    assert lines["overheard"]["bucket"] == "another human, not Ryan", \
        "an overheard turn was folded into his bucket or the robot's"


def test_an_unlabelled_turn_gets_its_own_breakdown_line_and_is_not_folded(
        capsys, tmp_path, all_open):
    """NULL IS NOT LEGACY, NOT THE EMPTY STRING, AND NOT ANYBODY'S BUCKET.

    Four `role='user'`/`source IS NULL` rows were written by `brain.turn` on
    2026-10-13 itself, so these are not pre-column history and the predicate is
    NOT widened to cover the uncertainty.
    `docs/tasks/163-the-unlabelled-robot-turns.md` owns what they ARE; this
    clause's job is that they are VISIBLE and that 163 cannot land silently.

    The empty-string check is not pedantry: sqlite3's shell renders `''` and
    NULL identically and this project has already shipped a reader that
    filtered `IS NULL` against a column of `''` and matched nothing for ever
    (`intent_call.gate`, 2026-09-25).

    RED BEFORE (2026-10-13): `assert "turns_by_source" in c5` fails -- clause 5
    published no per-source breakdown at all, so an unlabelled row was
    invisible unless it happened to be the newest one.
    """
    db = tmp_path / "runs.db"
    his = _store_with_a_user_turn(db, 3600.0)
    _append_turn(db, source=None, ago_seconds=9.0)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    c5 = clause(payload, 5)
    assert "turns_by_source" in c5, "clause 5 publishes no per-source breakdown"
    labels = [r["label"] for r in c5["turns_by_source"]]
    assert GATE.TURN_SOURCE_UNLABELLED in labels, labels
    assert "" not in labels, "a NULL source was rendered as the empty string"
    assert None not in labels, "the NULL line is NAMED, not left as None"
    null_line = next(r for r in c5["turns_by_source"] if r["source"] is None)
    assert null_line["turns"] == 1
    assert null_line["label"] == GATE.TURN_SOURCE_UNLABELLED == "(NULL)"
    assert "163" in null_line["bucket"], (
        "the unlabelled line must point at the brief that owns it, so a reader "
        "of the gate's own output knows the decision is pending: "
        f"{null_line['bucket']!r}")
    # AND IT IS NOT HIS: his quiet is still an hour, not nine seconds.
    assert c5["last_user_turn_ts"] == his
    assert c5["ryan_turns_all_time"] == 1
    assert c5["user_turns_all_time"] == 2

    # THE PRINTED BLOCK CARRIES THE LINE, NAMED, WITH ITS DENOMINATOR -- so the
    # filtered count can never be read as the total off a pasted receipt.
    code2, out = run_gate_text(capsys, ["--window-seconds", "900", "--db", str(db),
                                        "--serve-since", EARLY, *all_open])
    assert code2 == 0
    assert "(NULL)" in out, out
    assert "1 of 2" in out, "the filtered count is printed without a denominator"


def test_the_per_source_breakdown_is_a_closed_count_against_its_denominator(
        capsys, tmp_path, all_open):
    """A CLOSED COUNT WITH A DENOMINATOR, not a shape to watch for.

    One row on every value the CHECK admits, plus one NULL, plus an assistant
    row that must not enter the census at all. The breakdown's lines SUM to the
    all-time `role='user'` total, which is what makes it a census rather than a
    list: a breakdown whose parts do not close against a denominator cannot
    tell a missing bucket from an empty one.

    RED BEFORE (2026-10-13): `assert "turns_by_source" in c5` fails, and so
    does `c5["ryan_turns_all_time"] == 2` -- the clause had one number and it
    was the broad one.
    """
    db = tmp_path / "runs.db"
    _store_with_a_user_turn(db, 3600.0)                              # voice
    web = _append_turn(db, source="web", ago_seconds=1800.0, turn_seq=2)
    _append_turn(db, source="overheard", ago_seconds=20.0, turn_seq=3)
    _append_turn(db, source="social", ago_seconds=10.0, turn_seq=4)
    _append_turn(db, source=None, ago_seconds=5.0, turn_seq=5)
    _append_turn(db, source=None, ago_seconds=1.0, role="assistant", turn_seq=6)

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    c5 = clause(payload, 5)
    assert "turns_by_source" in c5, "clause 5 publishes no per-source breakdown"
    rows = c5["turns_by_source"]

    # THE DENOMINATOR CLOSES: five user rows, five counted, the assistant out.
    assert c5["user_turns_all_time"] == 5, \
        "an assistant row entered the role='user' census"
    assert sum(r["turns"] for r in rows) == c5["user_turns_all_time"] == 5
    assert c5["turns_by_source_sum"] == 5
    assert {r["label"] for r in rows} == {
        "voice", "web", "overheard", "social", "(NULL)"}, rows
    assert [r["label"] for r in rows][-1] == GATE.TURN_SOURCE_UNLABELLED, \
        "NULL is its own LAST line, never folded and never first"

    # HIS TWO CHANNELS, AND ONLY THOSE, ARE HIS -- so his last turn is the WEB
    # row at 1,800 s, not the social one at 10 s nor the NULL one at 5 s.
    assert c5["ryan_turns_all_time"] == 2
    assert tuple(c5["ryan_sources"]) == ("voice", "web")
    assert c5["last_user_turn_ts"] == web
    assert 1700.0 < c5["elapsed_seconds"] < 1900.0, c5["elapsed_seconds"]

    # FOUR DISTINCT BUCKET LABELS over four kinds of row: his, the robot's,
    # another human's, and the unlabelled one brief 163 owns.
    buckets = {r["label"]: r["bucket"] for r in rows}
    assert buckets["voice"] == buckets["web"] == "HIS", buckets
    assert buckets["social"] == "the robot's own", buckets
    assert buckets["overheard"] == "another human, not Ryan", buckets
    assert "163" in buckets["(NULL)"], buckets
    assert len(set(buckets.values())) == 4, buckets

    # THE DIAGNOSTIC STAYS BROAD: the newest role='user' row of ANY source is
    # the unlabelled one, which is the line that caught the fault live. A
    # narrowed diagnostic would read 'web' here and see nothing.
    assert c5["latest_turn_source"] is None, c5["latest_turn_source"]
    assert "163" in c5["latest_turn_bucket"], c5["latest_turn_bucket"]


def test_a_malformed_stamp_makes_the_clause_failed_rather_than_open(
        capsys, tmp_path, all_open):
    """THE UNSAFE DIRECTION, driven. `max()` on a TEXT column is lexicographic:
    a space-form stamp (`2026-10-03 01:23:33.020Z`, `brain.log`'s shape) sorts
    BELOW a `T`-form one, so a recent turn written that way is NOT the max, the
    elapsed reads LARGER than the truth, and the clause would read OPEN while he
    was mid-sentence. The wrong gate's reading is ASSERTED, not described."""
    db = tmp_path / "runs.db"
    recent = _store_with_a_user_turn(db, 5.0)
    # BOTH STAMPS MUST SHARE A DATE, and that is the trap's real condition. The
    # first version of this test put the old turn 9,000 s back, which crossed
    # midnight: `2026-10-03 02:08` beat `2026-10-02T23:38` on the DATE, so the
    # space-form stamp was the max after all and the premise was false. ' ' only
    # loses to 'T' once everything to the left of them is equal, so the older
    # turn is placed at the start of the recent turn's own day.
    same_day = recent[:10]
    old = f"{same_day}T00:00:00.001Z"
    con = sqlite3.connect(db)
    try:
        # the OLD turn keeps the store's shape; the RECENT one gets brain.log's
        con.execute("UPDATE turns SET ts = ? WHERE role = 'user'", (recent.replace("T", " "),))
        con.execute(
            "INSERT INTO turns (ts, writer, session_id, role) VALUES (?, ?, ?, 'user')",
            (old, "test-quiet-gate", "fixture-quiet-gate"))
        con.commit()
        # W4, the wrong gate: trust max(ts). It names the OLD turn, so a gate
        # without the shape control reads most of a day of quiet and opens.
        wrong = str(con.execute("SELECT max(ts) FROM turns WHERE role='user'").fetchone()[0])
    finally:
        con.close()
    assert wrong == old, "the premise: the space-form stamp is not the max"
    assert wrong[:10] == recent[:10], "the premise: one date, so T vs ' ' decides"

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 1
    c5 = clause(payload, 5)
    assert c5["verdict"] == "FAILED", "a column of two shapes produced a verdict"
    assert c5["malformed_stamps"] == 1
    assert "EARLIER" in c5["reading"]


def test_a_turn_stamped_ahead_of_this_boxs_clock_is_refused_not_clamped(
        capsys, tmp_path, all_open):
    """Both stamps come from this box, so a negative elapsed is a real
    disagreement. Clamping it to zero would read SHUT for ever; calling it OPEN
    would be the clock deciding. It is FAILED, with the figure."""
    db = tmp_path / "runs.db"
    _store_with_a_user_turn(db, -300.0)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 1
    c5 = clause(payload, 5)
    assert c5["verdict"] == "FAILED"
    assert c5["elapsed_seconds"] < 0
    assert "AHEAD of this box's clock" in c5["reading"]


def test_zero_waives_the_courtesy_and_says_so_in_the_reading(
        capsys, tmp_path, all_open):
    """Ryan declined the wait ("go ahead with any resets without waiting for my
    confirmation", 2026-10-02 01:5xZ), and from 2026-10-05 0 is the DEFAULT. An
    EXPLICIT zero still reads the same, which is this test: a caller that spells
    the waiver out is not a different decision from one that inherits it, and
    the reading is worded to be true of both.

    THE WORDING CHANGED WITH THE DEFAULT. It said `COURTESY WAIVED (OPERATOR
    OVERRIDE)`, borrowed from clause 3's explicit `--tier-a-url`. A DEFAULT IS
    NOT AN OVERRIDE, so that phrase would have been false on every ordinary run
    from 2026-10-05; `OPERATOR OVERRIDE` is asserted ABSENT here for that
    reason. What the test still holds is the part that mattered: the waiver is
    LABELLED, so nobody reads it as a measurement, and the elapsed is still
    PRINTED, which is what CLAUDE.md asks for."""
    db = tmp_path / "runs.db"
    _store_with_a_user_turn(db, 12.0)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--courtesy-seconds", "0",
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    c5 = clause(payload, 5)
    assert c5["verdict"] == "OPEN"
    assert "COURTESY WAIVED" in c5["reading"]
    assert "OPERATOR OVERRIDE" not in c5["reading"], \
        "a default is not an override; the reading must be true of both paths"
    assert 11.0 < c5["elapsed_seconds"] < 15.0, "the figure is printed, not dropped"


def test_the_default_courtesy_is_zero_and_that_is_pinned():
    """THE NEW DEFAULT, pinned the way 600 was pinned while it was the default.

    Ryan, 2026-10-03 23:4xZ, after this clause held one arming restart fourteen
    times over thirteen minutes: "No wait. I've said multiple times nothing
    needs to consider my interactions before a restart." He authorised the edit
    in this box's own session on 2026-10-05 ~23:3xZ ("make the edit").

    A bare default nobody asserts is how a number drifts back, and this one has
    a specific way of drifting back: a reader who finds `COURTESY_SECONDS = 0`
    beside `COURTESY_SECONDS_RULED_2026_09_18 = 600` and "tidies" the two into
    one restores the fourteen-holds failure. Both ends are therefore pinned, and
    the ASYMMETRY between them is pinned too: they must not be equal."""
    assert GATE.COURTESY_SECONDS == 0, \
        "clause 5's default is WAIVED (0) on Ryan's standing word"
    assert GATE.COURTESY_SECONDS != GATE.COURTESY_SECONDS_RULED_2026_09_18, \
        "the ruled courtesy has been made the default again"
    # The flag's own default is the constant, not a second copy of the number.
    args = GATE.parse_args(["--window-seconds", "900"])
    assert args.courtesy_seconds == GATE.COURTESY_SECONDS == 0


def test_the_default_courtesy_waives_and_the_gate_reads_open(
        capsys, tmp_path, all_open):
    """WHAT RYAN ASKED FOR, DRIVEN THROUGH THE ENTRY POINT. His last turn is
    SECONDS old, no `--courtesy-seconds` is passed at all, and the gate reads
    OPEN with his quiet printed.

    The same fixture read SHUT until 2026-10-05
    (`test_clause_5_is_shut_while_he_has_been_quiet_for_less_than_the_window`,
    which now asks for the courtesy by value). It is driven through
    `main(argv)` and not by calling `clause5()` directly, because the thing
    under test is the DEFAULT -- and a default only exists in the argument
    parser. A test that called `clause5(db, at, 0)` would pass with the default
    still at 600 and prove nothing.

    RED BEFORE: with `COURTESY_SECONDS` put back to 600 in the source, this
    test fails on `assert code == 0` with `assert 1 == 0` (captured
    2026-10-05)."""
    db = tmp_path / "runs.db"
    stamp = _store_with_a_user_turn(db, 3.0)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0, "the default held the gate shut on his quiet"
    assert verdicts(payload) == ["OPEN"] * 5
    c5 = clause(payload, 5)
    assert c5["courtesy_seconds"] == 0, "the default did not reach the clause"
    # WAIVED IS NOT DELETED: the elapsed and its instant are still measured.
    assert 2.0 < c5["elapsed_seconds"] < 10.0, c5["elapsed_seconds"]
    assert c5["last_user_turn_ts"] == stamp
    assert c5["at"] == payload["at"]
    assert "COURTESY WAIVED" in c5["reading"]
    assert "MEASURED and PRINTED and not waited on" in c5["reading"]


def test_the_way_back_to_the_ruled_courtesy_still_bites(
        capsys, tmp_path, all_open):
    """THE WAIVER IS A WAIVER AND NOT A DELETION, driven on the SAME fixture as
    the test above: three seconds of quiet, `--courtesy-seconds 600`, SHUT.

    If the way back were not held by a test the courtesy would be effectively
    deleted, which is not what was ruled -- Ryan declined the WAIT, and the
    ruling of 2026-09-18 stays available by flag. The value is taken from the
    tool's own historical constant rather than retyped, so the flag and the
    constant cannot drift apart."""
    db = tmp_path / "runs.db"
    _store_with_a_user_turn(db, 3.0)
    code, payload = run_gate(
        capsys,
        ["--window-seconds", "900", "--db", str(db),
         "--courtesy-seconds", str(GATE.COURTESY_SECONDS_RULED_2026_09_18),
         "--serve-since", EARLY, *all_open])
    assert code == 1, "--courtesy-seconds 600 did not hold the gate"
    assert verdicts(payload) == ["OPEN", "OPEN", "OPEN", "OPEN", "SHUT"]
    c5 = clause(payload, 5)
    assert c5["courtesy_seconds"] == 600
    assert "UNDER" in c5["reading"]
    assert "past the 600 s window" not in c5["reading"]


def test_the_tool_says_the_waiver_is_a_default_and_not_a_deletion():
    """A reader must be able to tell WAIVED from DELETED, and must find the
    reason the waiver lives in the default rather than in each call site --
    otherwise the next reader "tidies" it out into the callers, which is the
    rule-the-worker-remembers failure the clause itself was written to end.

    Held against THE TOOL'S OWN TEXT for the reason
    `test_the_600_is_a_copy_of_a_stated_courtesy_and_not_a_derivation` gives:
    nothing in this file reads `CLAUDE.md` or the handoff, and nothing here
    should start."""
    flat = re.sub(r"\s+", " ", TOOL_PATH.read_text())
    # (1) WAIVED, and said to be the default rather than an override.
    assert "WAIVED BY DEFAULT" in flat
    assert "WAIVED, NOT DELETED" in flat
    assert "a default is not an override" in flat
    # (2) Ryan's own words and the date he gave them.
    assert "nothing needs to consider my interactions before a restart" in flat
    assert "2026-10-05" in flat
    # (3) The measurement survives the waiver -- the distinction between a
    # clause that is not WAITED on and a clause that was removed.
    assert "MEASURED AND PRINTED on every run, and not waited on" in flat
    assert "It is the WAIT that is waived, not the MEASUREMENT" in flat
    # (4) WHY THE DEFAULT AND NOT THE CALL SITES, in the file, as prose a
    # "tidying" reader has to walk past.
    assert "WHY THE DEFAULT AND NOT EACH CALLER'S FLAG" in flat
    assert "not a rule the worker remembers" in flat
    assert "THE WAIVER INHERITS THAT LOGIC EXACTLY" in flat
    # (5) And the way back, named with its value.
    assert "THE WAY BACK, documented and tested: `--courtesy-seconds 600`" in flat
    assert "--window-seconds 900 --courtesy-seconds 600" in flat, \
        "the usage block must show how to ask for the courtesy"


def test_a_negative_courtesy_is_a_usage_error(capsys, tmp_path, all_open):
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--courtesy-seconds", "-1",
                                      "--serve-since", EARLY, *all_open])
    assert code == 2
    assert payload is None, "a usage error produces no verdict at all"


def test_clause_5_uses_the_same_instant_as_the_window_bound(
        capsys, tmp_path, all_open):
    """ONE `now()` per gate read. Two would let the window bound and the elapsed
    disagree, and a duration computed from a second clock reading is the fault
    that made a correct 1,598 s read as impossible (CLAUDE.md, 2026-10-02
    00:04Z). The instant is also printed beside the duration."""
    db = tmp_path / "runs.db"
    _store_with_a_user_turn(db, 1200.0)
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-since", EARLY, *all_open])
    assert code == 0
    c5 = clause(payload, 5)
    assert c5["at"] == payload["at"]
    bound = dt.datetime.fromisoformat(payload["host_window_bound"].replace("Z", "+00:00"))
    at = dt.datetime.fromisoformat(payload["at"].replace("Z", "+00:00"))
    assert (at - bound).total_seconds() == payload["window_seconds"]


def test_the_rendered_reading_prints_the_duration_with_its_instant(
        capsys, tmp_path, all_open):
    """"A duration quoted without its instant is unreadable by anyone else and
    unverifiable later." So the printed block carries both, and the step line
    that quotes the gate can copy them together."""
    db = tmp_path / "runs.db"
    stamp = _store_with_a_user_turn(db, 1500.0)
    code, out = run_gate_text(capsys, ["--window-seconds", "900", "--db", str(db),
                                       "--serve-since", EARLY, *all_open])
    assert code == 0
    assert "CLAUSE 5" in out
    assert stamp in out, "the turn's own stamp"
    assert "read at " in out
    assert "elapsed " in out


def test_no_turn_text_is_selected_anywhere_in_the_gate():
    """`turns.text` carries Ryan's words. The gate names `ts` and `role` and
    nothing else, and that is asserted over the SOURCE rather than trusted: a
    clause that grew a `SELECT *` would leak a transcript into every receipt and
    every `docs/results` page that pasted one."""
    source = TOOL_PATH.read_text()
    # Over the SQL LITERALS, via the AST, and not over the file as text: a bare
    # `", text" not in source` matched `capture_output=True, text=True` in
    # `_docker` and failed this test on its first run (2026-10-03). A guard that
    # fires on an unrelated keyword argument is a guard that gets deleted.
    tree = ast.parse(source)
    # `startswith("SELECT")` excludes the module DOCSTRING, which quotes clause
    # 5's query in prose and is one `ast.Constant` holding the whole file's
    # commentary -- bullet `*`s and all. The docstring failed this test's own
    # `*` check on its second run (2026-10-03); the rule it taught is that a
    # source guard names the node kind it means.
    statements = [node.value for node in ast.walk(tree)
                  if isinstance(node, ast.Constant) and isinstance(node.value, str)
                  and "FROM turns" in node.value
                  and node.value.strip().upper().startswith("SELECT")]
    assert statements, "clause 5's SQL was not found as a literal"
    # FIVE SINCE 2026-10-13, and the number is asserted rather than bounded:
    # a sixth query over `turns` is a new reader of the table Ryan's words live
    # in, and it must be walked by the allowlist below before it ships.
    assert len(statements) == 5, (
        "clause 5 has five queries -- his count, the broad denominator, the "
        "per-source census, the shape control and the newest row's source -- "
        f"found {len(statements)}")
    for sql in statements:
        assert "SELECT *" not in sql.upper(), sql
        # `count(*)` is an aggregate and not a column list; the thing refused is
        # a `*` that STANDS FOR COLUMNS. Asserting a bare `*` caught `count(*)`
        # on this test's third run (2026-10-03) -- three self-inflicted reds in
        # one guard, all the same shape: a source check that matched text it did
        # not mean.
        selected = sql.split("FROM turns")[0].replace("count(*)", "")
        assert "*" not in selected, sql
        # Stronger than a denylist: every identifier the statement names, against
        # an allowlist. A clause that grew a `text` or a `speaker` column fails
        # here even if it spelled it in a way no denylist anticipated.
        names = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", sql.lower()))
        assert names <= {
            "select", "count", "max", "from", "turns", "where", "role", "and",
            "or", "length", "ts", "substr", "t", "z", "order", "by", "desc",
            "limit", "source", "id",
            # 2026-10-13, clause 5's population. `in`, `group`, `is` and `null`
            # come from the source filter and the census's grouping; `value`,
            # `json_each` and `sources` are how `RYAN_SOURCES` reaches the
            # query as DATA instead of as an interpolated IN list -- which is
            # what keeps these statements single `ast.Constant`s that this
            # allowlist can still see. NO CHANNEL NAME IS IN THE SQL at all,
            # so 'voice' and 'web' are deliberately absent from this set.
            "in", "group", "is", "null", "value", "json_each", "sources",
        }, sorted(names)
        assert "text" not in names and "speaker" not in names, sql
    # And no `SELECT *` anywhere in the tool, on any table.
    assert "SELECT *" not in source and "select *" not in source


def test_the_clause_count_in_the_docstring_matches_the_clauses_read():
    """The docstring is the file's contract and it has been wrong before. Five
    clause sections, five readings, and the exit-status block agreeing."""
    source = TOOL_PATH.read_text()
    assert "THE FIVE CLAUSES" in source
    assert "all five clauses OPEN" in source
    for n in (1, 2, 3, 4, 5):
        assert f"\nCLAUSE {n} --" in source, n
    assert "\nCLAUSE 6 --" not in source


# ============ 273: AN ABSENT SERVE LINE OVER AN ENGINE THAT IS SERVING ======
#
# Measured on gx10-1 after the 18:21:18Z power-cut boot: the engine container
# came back SERVING -- `/v1/models` 200 at the port read from its own argv, 107
# runs since that boot with one ERROR -- with NO `Application startup complete`
# line anywhere after its `StartedAt`; the newest readable one is
# 2026-10-24T03:20:52Z, from 270's restart, before the 10:00Z hard-down. Clause
# 2's SUBJECT was absent and the clause reported that as FAILED, which shuts the
# gate and blocks every restart and receipt on the box.
#
# A SECOND, INDEPENDENT READING FROM THE SAME NIGHT, which is why repair 2 is
# about coverage rather than about one wider window: on this container
# `docker logs --since <anything>` returns ZERO entries (driven for `1h`, `3h`
# and three spellings of StartedAt) while `--tail 4000` returns 4,000 spanning
# 19:35Z..21:32Z, and `--tail 64000` returns only PRE-CRASH entries ending
# 10:00:33Z. So neither widening is trustworthy here and the gate has to SAY
# what its windows actually covered.


SERVE_TEXT = "INFO:     Application startup complete."


def _plus(ts: str, seconds: float) -> str:
    """`ts` shifted, in the store's own 24-character shape."""
    base = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return GATE._iso_ms(base + dt.timedelta(seconds=seconds))


def _tail_depth(args) -> int:
    """The depth a `--tail` call asked for. The stub's own reader, so an arm
    can answer each RUNG of 294's ladder differently."""
    flat = [str(a) for a in args]
    return int(flat[flat.index("--tail") + 1])


def _wide_calls(calls) -> list[list[str]]:
    """The `--since`-to-now reads 273 adds when the two cheap windows do not
    meet: a `logs` call carrying neither `--until` nor `--tail`.

    294: THE SHAPE, NEVER A COUNT OF THE WHOLE SURFACE. The arm that asked
    "was the wide slice read" by counting every `logs` call went red when the
    tail became a ladder -- a true number about a subject it was not asking
    about.
    """
    return [c for c in ([str(a) for a in call] for call in calls)
            if c[0] == "logs" and "--until" not in c and "--tail" not in c]


def _logs_stub(started: str, *, boot=(), tail=(), wide=(), tails=None,
               argv=None, calls=None):
    """A `_docker` double that answers the THREE slices separately.

    The slices are told apart the way `docker` itself would: `--until` present
    is the boot window, `--tail` is the backwards read, and `--since` with no
    `--until` is the wide read 273 adds when the first two leave a hole. Each
    is a list of `(stamp, text)` pairs, so an arm can put a line in exactly one
    of them -- which is the only way to drive the hole.

    **294: `tails` ANSWERS ONE RUNG AT A TIME.** `{120_000: rows}` gives that
    depth its own text and every other depth falls back to `tail`, which is
    how an arm drives a log that only a DEEP read can see -- and how it drives
    the shape measured on this container, where the deepest rung returns FEWER
    entries than the one above it and lands in a previous boot's log.
    """
    def _docker(args, timeout):
        if calls is not None:
            calls.append([str(a) for a in args])
        if args[0] == "inspect" and "{{json .Args}}" in args[2]:
            return 0, json.dumps({"path": argv[0], "args": argv[1:]}), ""
        if args[0] == "inspect":
            return 0, started + "\n", ""
        if "--tail" in args:
            depth = _tail_depth(args)
            rows = tails[depth] if (tails and depth in tails) else tail
        elif "--until" in args:
            rows = boot
        else:
            rows = wide
        return 0, "", "".join(f"{ts} {text}\n" for ts, text in rows)
    return _docker


def test_273_clause_2_bounds_on_StartedAt_when_the_serve_line_is_absent(
        capsys, monkeypatch, tmp_path, all_open):
    """**REPAIR 1, AND THE ARM THAT IS RED ON THE PRE-FIX FILE.**

    No serve line anywhere, Tier A answering 200: the clause bounds on the
    container's own `StartedAt` instead of refusing, because `StartedAt` is read
    from `docker inspect` rather than from the log -- it survives exactly the
    failure that lost the serve line -- and a run older than the container
    cannot be evidence about the process now serving.

    The fixture's engine-side errors are all BEFORE `StartedAt`, which is the
    shape the live box had: the bound must exclude them.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_after"]
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started,
        boot=[(_plus(started, 1), "INFO:     nothing like a serve line")],
        tail=[(_plus(started, 2), "INFO:     nor here")]))

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db), *all_open])

    c2 = clause(payload, 2)
    assert c2["verdict"] == "OPEN", c2
    assert code == 0
    assert c2["serve_line"] is None, "there is no serve line and the field says so"
    assert c2["serve_bound"] == started
    assert c2["serve_bound_is"] == "StartedAt (serve line ABSENT)"
    assert c2["sql_params"] == {"serve": started}
    assert c2["engine_side_since_serve"] == 0


def test_273_the_rendered_line_says_ABSENT_and_names_the_bound(
        capsys, monkeypatch, tmp_path, all_open):
    """The printed line matters as much as the arithmetic: `serve line: None`
    beside a count is the one reading a reader could take for "a serve line of
    zero errors", and `ABSENT (bounded on StartedAt)` is a different claim about
    the same number. The bound stamp is on the next line, with the reason it is
    allowed."""
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_after"]
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[(_plus(started, 1), "INFO:     x")],
        tail=[(_plus(started, 2), "INFO:     y")]))

    code, out = run_gate_text(capsys, ["--window-seconds", "900", "--db", str(db), *all_open])

    assert code == 0, out
    assert "serve line: ABSENT (bounded on StartedAt)" in out, out
    assert f"bound       {started}" in out, out
    assert "clause 3 answered 200" in out, out
    #: AND THE SELF-TEST NAMES WHICH BOUND IT RAN ON. A self-test labelled "the
    #: serve bound" over a StartedAt bound would be a true PASS about a subject
    #: nobody asked about.
    assert "clause 2 bound (StartedAt (serve line ABSENT)): PASS" in out, out


def test_273_the_StartedAt_bound_still_discriminates(
        capsys, monkeypatch, tmp_path, all_open):
    """**NOT A RUBBER STAMP.** The same absence with `StartedAt` EARLIER than
    the engine-side errors: the clause must SHUT. A substitution that opened the
    gate whatever the rows said would be worse than the FAILED it replaced.

    `StartedAt` is earlier than any true serve line, so this is the direction
    the repair errs in: the window is wider than the one the clause wants, and
    wider can only SHUT more readily.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_before"]
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[(_plus(started, 1), "INFO:     x")],
        tail=[(_plus(started, 2), "INFO:     y")]))

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db), *all_open])

    c2 = clause(payload, 2)
    assert c2["verdict"] == "SHUT", c2
    assert code == 1
    assert c2["engine_side_since_serve"] == 3, c2["breakdown"]


def test_273_an_absent_serve_line_is_still_FAILED_when_tier_a_is_not_answering(
        capsys, monkeypatch, tmp_path, tier_a_ok):
    """**THE GATE ON THE REPAIR.** "The engine never came up" and "it came up
    and the line was lost" are different claims, and only the second licenses a
    bound. With no 200 there is no evidence it is serving, so the clause stays
    the honest FAILED it always was.

    Driven with a port THIS process bound and closed, which is what makes it
    reachable under the outbound-socket guard.

    **IT IS RED ON THE PRE-FIX FILE FOR A FIELD AND NOT FOR A VERDICT, and the
    difference is recorded rather than left for a reader to assume.** Pre-fix
    the verdict here was already FAILED -- correctly -- so what reds is
    `c2["serve_bound"]`, a key the old clause did not write. The behaviour this
    arm pins is therefore unchanged by 273; what it pins is that the repair did
    not reach a case it has no licence for.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    started = "2026-09-26T00:00:00.000Z"
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[(_plus(started, 1), "INFO:     x")],
        tail=[(_plus(started, 2), "INFO:     y")]))

    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db),
        "--tier-a-url", f"http://127.0.0.1:{dead_port()}",
        "--stt-url", tier_a_ok, "--tts-url", tier_a_ok])

    c2 = clause(payload, 2)
    assert c2["verdict"] == "FAILED", c2
    assert c2["serve_bound"] is None
    assert c2["sql_params"] is None, "nothing was counted, so no window is claimed"
    assert code == 1


def test_273_a_serve_line_in_THE_HOLE_between_the_two_windows_is_found(
        capsys, monkeypatch, tmp_path, all_open):
    """**REPAIR 2, AND THE SECOND ARM THAT IS RED ON THE PRE-FIX FILE.**

    The boot window ends at `StartedAt + scan_seconds`; the tail window begins
    wherever `tail_lines` entries reach back to, which MOVES WITH THE ENGINE'S
    LOG RATE. Measured on gx10-1 at 21:2xZ: the 4,000-entry tail reached back
    only to 19:34:50Z while the boot window ended at 19:21:18Z -- an 812 s hole
    in which a serve line is invisible to both reads. (At 19:3xZ the same two
    windows still MET, which is why this is a hole that opens as the log
    grows rather than a constant.)

    Here the only serve line in the container is stamped INSIDE that hole:
    after the boot window's end, before the tail's oldest entry. The pre-fix
    reader cannot see it; the wide slice 273 adds when the windows do not meet
    does, and the note says what it did and why.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_before"]
    scan = 60
    in_the_hole = _plus(started, scan + 10)          # past the boot window's end
    tail_oldest = _plus(started, scan + 20)          # the tail begins after it
    assert bounds["serve_after"] < tail_oldest, "the fixture must leave room"
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started,
        boot=[(_plus(started, 1), "INFO:     the boot window, no serve line")],
        tail=[(tail_oldest, "INFO:     the tail, no serve line")],
        wide=[(in_the_hole, SERVE_TEXT)]))

    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db),
        "--serve-scan-seconds", str(scan), *all_open])

    c2 = clause(payload, 2)
    assert c2["serve_line"] == in_the_hole, (
        "a serve line stamped between the boot window's end and the tail's "
        f"oldest entry was missed: {c2}")
    assert c2["serve_bound"] == in_the_hole
    assert c2["serve_bound_is"] == "the engine's own serve line"
    assert "HOLE" in c2["serve_line_note"], c2["serve_line_note"]
    assert c2["engine_side_since_serve"] == 0
    assert code == 0


def test_273_the_wide_slice_is_read_ONLY_when_the_windows_do_not_meet(
        capsys, monkeypatch, tmp_path, all_open):
    """**THE COST IS CONDITIONAL, and that is the decision this arm pins.**

    One window `StartedAt`..now was the shape asked for; on a container up for
    days that is the whole log -- 231 bytes/entry measured (929,681 / 4,000) and
    about 2,200 entries/h from this engine, so ~85 MB after a week, read through
    the page cache the engine's 26.82 GiB PLE table lives in. Paying it only
    when the cheap pair leaves a hole costs nothing in the ordinary case.

    Two drives of the same stub shape, differing only in where the tail reaches
    back to: windows that MEET read NO wide slice, windows that do not read
    exactly one.

    **294 NARROWED THIS ARM'S INSTRUMENT, and the reason is recorded rather
    than quietly fixed.** It used to count the TOTAL number of `logs` calls (2
    against 3) as a proxy for "the wide slice was read". Neither fixture has a
    serve line anywhere, so 294's tail ladder now climbs on both of them and
    the totals became 6 and 7 -- a true count about a subject this arm is not
    asking about. The property it exists for is unchanged and is now asserted
    DIRECTLY, by the shape of the call rather than by an arithmetic on the
    whole surface: `_wide_calls` picks out the `--since` read that carries
    neither `--until` nor `--tail`.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    started = "2026-09-26T00:00:00.000Z"
    scan = 60

    meets: list[list[str]] = []
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[(_plus(started, 1), "INFO:     x")],
        tail=[(_plus(started, scan - 10), "INFO:     inside the boot window")],
        calls=meets))
    run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                      "--serve-scan-seconds", str(scan), *all_open])
    assert _wide_calls(meets) == [], meets
    assert [c[0] for c in meets].count("logs") >= 2, "the two cheap reads still happen"

    apart: list[list[str]] = []
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[(_plus(started, 1), "INFO:     x")],
        tail=[(_plus(started, scan + 30), "INFO:     past the boot window")],
        calls=apart))
    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      "--serve-scan-seconds", str(scan), *all_open])
    wide = _wide_calls(apart)
    assert len(wide) == 1 and "--since" in wide[0], wide
    note = clause(payload, 2)["serve_line_note"]
    assert "HOLE 30s" in note, note


def test_273_each_slice_reports_its_OWN_ENTRY_COUNT(
        capsys, monkeypatch, tmp_path, all_open):
    """**THE EMPTY INSTRUMENT, in the function whose answer bounds clause 2.**

    The pre-fix reader collected serve-pattern matches and nothing else, so a
    slice that returned NO ENTRIES AT ALL and a slice that returned thousands
    with no match were the same reading -- and on this box the boot slice is the
    first of those on every run. The note now carries each slice's entry count
    and stamp range, which is the denominator of the sentence "no serve line".
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    started = "2026-09-26T00:00:00.000Z"
    newest = _plus(started, 5)
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[],
        tail=[(_plus(started, 1), "INFO:     a"), (newest, "INFO:     b")]))

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db), *all_open])

    note = clause(payload, 2)["serve_line_note"]
    assert "boot StartedAt..+3600s: 0 entries" in note, note
    assert f"tail 4000 entries: 2 entries {_plus(started, 1)}..{newest}" in note, note
    assert note.startswith("no 'Application startup complete' line."), note


def test_273_a_since_slice_that_reads_nothing_while_the_tail_reads_entries_is_CONTRADICTED(
        capsys, monkeypatch, tmp_path, all_open):
    """**A `--since` SLICE IS A SUPERSET OF THE TAIL'S WINDOW BY CONSTRUCTION,
    so fewer entries is a contradiction and not a quiet container.**

    Measured on gx10-1 2026-10-24: both `--since` slices return 0 entries while
    the tail returns 4,000 inside the same span. Whatever docker is doing with
    that container's rotated log, the gate must not report an ABSENCE it did not
    read -- so it says UNMEASURED, and repair 1 bounds on `StartedAt`, which
    needs no log at all.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    started = "2026-09-26T00:00:00.000Z"
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[], wide=[],
        tail=[(_plus(started, 4000), "INFO:     entries the --since slices cannot see")]))

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db), *all_open])

    note = clause(payload, 2)["serve_line_note"]
    assert "`--since` IS CONTRADICTED on this container" in note, note
    assert "UNMEASURED, not a quiet engine" in note, note
    #: and the clause still gets its verdict, from the bound that does not
    #: depend on the log.
    assert clause(payload, 2)["serve_bound"] == started
    assert code == 0


# ===== 294: THE SERVE LINE IS READ THE WAY 288 READS THE BOOT =================
#
# 273 made the gate SAY that its serve-line read was unmeasured. It could not
# make the read succeed, and on this container it never does: every `--since`
# window after the 2026-10-24T10:00:33Z power-cut line returns ZERO entries
# (288 section 1.3) while a tail reads the same span. The 4,000-entry tail
# reaches back about 1.5 h; the serve line clause 2 wanted was 2.8 DAYS old.
# So the clause fell back to `StartedAt` on every read and swept two ERROR runs
# from the engine's own cold load -- 16872 (2026-10-26T05:05:53.632Z) and 16874
# (05:05:54.211Z), both 63 s BEFORE that boot's serve line at 05:06:56.590Z,
# both inside gates280's outage window [03:34:24, 05:06:56]. That shut the gate
# three times in three days and was ruled an exception three times.
#
# MEASURED ON THE LIVE CONTAINER 2026-10-29T02:48:45Z, by driving the gate's own
# `_read_log_slice` at each rung (results 294 section 1):
#
#   tail   4,000:   4,000 entries  2026-10-29T01:20:24Z..now   0 serve lines
#   tail   5,000:   5,000 entries  2026-10-29T00:28:53Z..now   0 serve lines
#   tail  40,000:  40,000 entries  2026-10-28T01:05:54Z..now   0 serve lines
#   tail 120,000: 120,394 entries  2026-10-25T06:57:01Z..now   6 serve lines,
#                 ONE in [StartedAt, now]: 2026-10-26T05:06:56.590Z
#   tail 200,000:  63,722 entries  2026-10-22T17:58:47Z..2026-10-24T10:00:33Z
#                 4 serve lines, NONE in [StartedAt, now]
#
# Two facts the fixtures below are built from, and both of them are why the
# ladder is a ladder: the DEEPEST read is BLIND (fewer entries than the rung
# above it, stopping at the power-cut instant), and most of the serve lines a
# deep read returns belong to a PREVIOUS container run.


def _depths_read(calls) -> list[int]:
    """Every `--tail` depth a drive actually asked docker for, in order."""
    return [_tail_depth(c) for c in calls if str(c[0]) == "logs" and "--tail" in
            [str(a) for a in c]]


def test_294_A_a_serve_line_only_a_deep_tail_can_see_bounds_the_clause(
        capsys, monkeypatch, tmp_path, all_open):
    """**THE STALE SWEEP, AND THE ARM THAT IS RED ON THE PRE-FIX FILE.**

    The live shape: the serve line sits INSIDE the boot window (so a healthy
    `--since` read would have found it), the `--since` slices return nothing,
    the shallow tail reaches back only past it, and the engine-side ERROR runs
    sit between `StartedAt` and that serve line -- which is where 16872 and
    16874 sat. Bounded on the serve line the clause is OPEN; bounded on
    `StartedAt` it SHUTS on the engine's own cold load.

    PRE-FIX THIS IS `code == 1`, `serve_line is None`, `serve_bound_is
    "StartedAt (serve line ABSENT)"` and `engine_side_since_serve == 3`: there
    was one tail depth and it was 4,000.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_before"]          # the errors are AFTER StartedAt
    serve = bounds["serve_after"]             # ... and BEFORE the serve line
    scan = 60
    calls: list[list[str]] = []
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started,
        boot=[],                              # `--since` reads nothing: 288
        wide=[],                              # ... and neither does the widening
        tail=[(_plus(serve, 3600), "INFO:     the last 4000 lines, an hour on")],
        tails={120_000: [(serve, SERVE_TEXT)]},
        calls=calls))

    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db),
        "--serve-scan-seconds", str(scan), *all_open])

    c2 = clause(payload, 2)
    assert c2["serve_line"] == serve, c2
    assert c2["serve_bound"] == serve
    assert c2["serve_bound_is"] == "the engine's own serve line"
    assert c2["serve_line_route"] == "tail:120000", "the route the bound came by"
    assert c2["verdict"] == "OPEN"
    assert c2["engine_side_since_serve"] == 0, c2["breakdown"]
    assert code == 0
    #: THE WRONG GATE'S READING, ASSERTED AND NOT DESCRIBED: the same store
    #: bounded on `StartedAt` is the SHUT this fix removes.
    assert _wrong_shape(
        db, "SELECT count(*) FROM runs WHERE state='ERROR' AND ts >= :bound",
        bound=started) == 6
    #: and the ladder stopped at the rung that answered.
    assert _depths_read(calls) == [4000, 5000, 40_000, 120_000], calls
    #: the contradiction 273 reports is STILL reported -- the fix does not
    #: silence the instrument that found it.
    assert "`--since` IS CONTRADICTED" in c2["serve_line_note"]


def test_294_B_the_ladder_is_exhausted_before_an_ABSENCE_is_reported(
        capsys, monkeypatch, tmp_path, all_open):
    """**THE DENOMINATOR OF THE WORD "ABSENT".** 273's fallback stays, and it
    is now reached only when EVERY rung found nothing: the note prints which
    depths were read, so "no serve line" carries the population it was read
    over instead of being a sentence about one 4,000-line window.

    The fallback's own behaviour is unchanged (273): `StartedAt`, labelled,
    gated on clause 3's 200. What is new is that `serve_line_route is None` --
    "no read answered" is a different claim from `since` or `tail:<n>`.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_after"]           # every engine-side row is older
    calls: list[list[str]] = []
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[], wide=[],
        tail=[(_plus(started, 10), "INFO:     no serve line at any depth")],
        calls=calls))

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      *all_open])

    c2 = clause(payload, 2)
    assert c2["serve_line"] is None
    assert c2["serve_line_route"] is None, "no read answered, and the field says so"
    assert c2["serve_bound"] == started
    assert c2["serve_bound_is"] == "StartedAt (serve line ABSENT)"
    assert c2["verdict"] == "OPEN"
    assert code == 0
    assert _depths_read(calls) == [4000, 5000, 40_000, 120_000, 200_000], calls
    note = c2["serve_line_note"]
    assert note.startswith("no 'Application startup complete' line."), note
    assert "tail rungs read [4000, 5000, 40000, 120000, 200000]" in note, note
    assert "UNMEASURED, not a quiet engine" in note, note


def test_294_C_an_exhausted_ladder_with_no_200_is_a_REFUSAL_WITH_A_REASON(
        capsys, monkeypatch, tmp_path, tier_a_ok):
    """**THE ABSENT CASE FAILS CLOSED AND SAYS WHY.** A guard whose verdict is
    a typed constant, or that prints only on success, fails into silence
    (CLAUDE.md). With no serve line at any depth AND no 200 from Tier A there
    is no evidence the engine is serving, so nothing licenses a bound: the
    clause is FAILED, claims no window, and its reason names the read.

    This is the arm that says the fix cannot open the gate on nothing. 273
    pinned the same boundary against its own repair; 294 re-drives it with the
    ladder behind it, because a fix that widened the read would be exactly the
    way to reach past this refusal by accident.
    """
    db = tmp_path / "runs.db"
    _store_open_on_a_finished_run(db)
    started = "2026-09-26T00:00:00.000Z"
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[], wide=[],
        tail=[(_plus(started, 10), "INFO:     nothing at any depth")]))

    code, out = run_gate_text(capsys, [
        "--window-seconds", "900", "--db", str(db),
        "--tier-a-url", f"http://127.0.0.1:{dead_port()}",
        "--stt-url", tier_a_ok, "--tts-url", tier_a_ok])

    assert code == 1, out
    assert "CLAUSE 2  FAILED" in out, out
    assert "could not establish the engine's serve line" in out, out
    assert "tail rungs read [4000, 5000, 40000, 120000, 200000]" in out, out


def test_294_D_a_serve_line_BEFORE_StartedAt_is_a_previous_boots_and_is_dropped(
        capsys, monkeypatch, tmp_path, all_open):
    """**THE SECOND ARM RED ON THE PRE-FIX FILE, and it is red for the OPPOSITE
    reason from `test_294_A`: the old read would have found a serve line and
    the stamp would have been WRONG.**

    Measured on this container at depth 200,000: four `Application startup
    complete` lines, every one of them stamped BEFORE this container's
    `StartedAt`, the newest 2026-10-24T03:20:52Z -- 2.03 days too early. The
    pre-fix reader pooled every slice's matches and took `max()`, so that stamp
    is returned as "the engine's own serve line", with no ABSENT label, no
    fallback, and clause 2's window silently widened by two days. A reading
    about the wrong subject is worse than no reading, because it parses.

    Here the deep rung holds exactly one such line. It must be DROPPED, COUNTED
    in the note, and must not stop the ladder.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_after"]
    stale_serve = _plus(started, -175_632)     # 2.03 days, this box's own case
    calls: list[list[str]] = []
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[], wide=[],
        tail=[(_plus(started, 10), "INFO:     no serve line here")],
        tails={200_000: [(stale_serve, SERVE_TEXT)]},
        calls=calls))

    code, payload = run_gate(capsys, ["--window-seconds", "900", "--db", str(db),
                                      *all_open])

    c2 = clause(payload, 2)
    assert c2["serve_line"] is None, "a previous boot's serve line is not this one's"
    assert c2["serve_bound"] == started, c2
    assert c2["serve_bound_is"] == "StartedAt (serve line ABSENT)"
    note = c2["serve_line_note"]
    assert f"1 serve line(s) read were stamped BEFORE StartedAt {started}" in note, note
    assert "PREVIOUS container run's" in note, note
    #: the drop did not stop the climb: every rung was read.
    assert _depths_read(calls) == [4000, 5000, 40_000, 120_000, 200_000], calls
    #: AND THE WRONG BOUND WOULD HAVE SHUT THE GATE. The pre-fix reader's
    #: stamp admits every engine-side row in the store; the fixture is where
    #: the two readers disagree, not where they agree.
    sql = "SELECT count(*) FROM runs WHERE state='ERROR' AND ts >= :bound"
    assert _wrong_shape(db, sql, bound=stale_serve) == 6
    assert _wrong_shape(db, sql, bound=started) == 3
    assert c2["verdict"] == "OPEN" and code == 0


def test_294_E_the_first_rung_that_finds_one_wins_and_the_deeper_rungs_are_not_read(
        capsys, monkeypatch, tmp_path, all_open):
    """**COVERAGE IS NOT MONOTONE IN THE DEPTH, so "deepest" is not "best".**

    Measured on this container: `--tail 200000` returns 63,722 entries where
    `--tail 120000` returns 120,394, and ends at the power-cut instant (288
    section 1.3 found the same boundary at 132,000 against 133,000). A reader
    that climbed to the bottom and pooled, or that preferred the deepest rung,
    would read a blind window and -- with `test_294_D`'s shape underneath it --
    a previous boot's stamp.

    So the ladder stops at the first rung that finds an in-window serve line.
    The instrument is the CALL LIST: the rungs past the answer are never asked
    for. The fixture puts a DIFFERENT, older serve line at the depths below,
    so a pooling reader would also be visibly wrong here.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_before"]
    serve = bounds["serve_after"]
    calls: list[list[str]] = []
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[], wide=[],
        tail=[(_plus(serve, 3600), "INFO:     the shallow rung, no serve line")],
        tails={40_000: [(serve, SERVE_TEXT)],
               120_000: [(_plus(started, -3600), SERVE_TEXT)],
               200_000: [(_plus(started, -7200), SERVE_TEXT)]},
        calls=calls))

    code, payload = run_gate(capsys, ["--window-seconds", "60", "--db", str(db),
                                      "--serve-scan-seconds", "60", *all_open])

    c2 = clause(payload, 2)
    assert c2["serve_line"] == serve
    assert c2["serve_line_route"] == "tail:40000"
    assert _depths_read(calls) == [4000, 5000, 40_000], calls
    assert 120_000 not in _depths_read(calls), "the rungs past the answer were asked for"
    assert c2["serve_bound_is"] == "the engine's own serve line"
    assert code == 0


def test_294_F_a_rung_that_fails_does_not_take_the_rungs_after_it_down(
        capsys, monkeypatch, tmp_path, all_open):
    """**288 SECTION 2.1'S HOLE, IN THIS FUNCTION.** There, the primary
    windowed read's exception propagated out of `read_window` and disabled the
    fallback that existed FOR its failure. The same shape is available to every
    rung of this ladder: a deep `docker logs` is the call most likely to time
    out (29 MB at 120,000 entries, 1.157 s measured against a 15 s ceiling),
    and a `return` where a `continue` belongs would make one slow rung the
    reason the next one never ran.

    The failing rung is NAMED in the note rather than swallowed: a rung that
    could not be read and a rung that read nothing are different answers.
    """
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_before"]
    serve = bounds["serve_after"]
    stub = _logs_stub(
        started, boot=[], wide=[],
        tail=[(_plus(serve, 3600), "INFO:     the shallow rung")],
        tails={120_000: [(serve, SERVE_TEXT)]})

    def _docker(args, timeout):
        flat = [str(a) for a in args]
        if "--tail" in flat and _tail_depth(flat) == 40_000:
            return 1, "", "error: docker logs read failed on this rung\n"
        return stub(args, timeout)

    monkeypatch.setattr(GATE, "_docker", _docker)
    code, payload = run_gate(capsys, [
        "--window-seconds", "900", "--db", str(db),
        "--serve-scan-seconds", "60", *all_open])

    c2 = clause(payload, 2)
    assert c2["serve_line"] == serve, "the rung after the failure was still read"
    assert c2["serve_line_route"] == "tail:120000"
    assert "rung errors: tail 40000:" in c2["serve_line_note"], c2["serve_line_note"]
    assert code == 0


def test_294_G_the_gate_and_the_brains_boot_reader_agree_on_one_table():
    """**THE NAME THIS FILE AND THE BRAIN BOTH SPELL, HELD EQUAL BY THE TEST.**

    `brain/src/brain/engine_boot.py` (288) asks the same question of the same
    container: find a boot in a log docker's time filter cannot read. Brief 294
    step 1 asks for ONE reader, imported. THE GATE CANNOT IMPORT IT, and the
    refusal is this file's own standing contract, not a convenience:
    `test_the_gate_imports_nothing_from_brain` pins it, the tool's docstring
    carries the reason (a half-applied refactor leaves `brain` un-importable
    for about a minute, and that is exactly the minute a gate is wanted), and
    the arrangement for a shared name is "THE TESTS IMPORT THE WRITER; THE TOOL
    DOES NOT" -- already used for the TTS probe (task 143 item 1,
    `tests/rules/test_social_tts_probe.py`). So this arm is the import, and it
    drives both readers over one table.

    THE ONE INTENDED DIVERGENCE, NAMED RATHER THAN ASSERTED AWAY: the gate
    works in the store's MILLISECOND shape (timestamp trap 3 -- a bound at a
    finer precision than the column drops its own boundary row) and the brain
    in microseconds. So the two agree exactly at millisecond granularity, and
    below it the gate's verdict is a SUPERSET: it keeps a serve line stamped
    inside `StartedAt`'s own millisecond, which is trap 3's safe direction --
    an earlier bound is a WIDER window and the clause can only shut more
    readily. The subset relation is asserted, not assumed.
    """
    #: 1. THE LADDER IS ONE TUPLE, in two files, asserted equal.
    assert GATE.SERVE_TAIL_DEPTHS == engine_boot.TAIL_DEPTHS, (
        GATE.SERVE_TAIL_DEPTHS, engine_boot.TAIL_DEPTHS)
    #: 2. THE PATTERN IS ONE STRING. The brain's parser requires it by name.
    brain_source = Path(engine_boot.__file__).read_text()
    assert f"'{GATE.SERVE_PATTERN}' not in text" in brain_source, GATE.SERVE_PATTERN

    def gate_in_window(started: str, stamp: str) -> bool:
        return (GATE._as_time(GATE.normalise_store_ts(stamp))
                >= GATE._as_time(GATE.normalise_store_ts(started)))

    def brain_in_window(started: str, stamp: str) -> bool:
        return engine_boot.stamp_of(stamp) >= engine_boot.stamp_of(started)

    #: 3. ONE TABLE, BOTH READERS. `StartedAt` here is MILLISECOND-EXACT, which
    #: is where the two readers have to agree exactly: docker's own nanosecond
    #: spelling, a bare millisecond one, an offset instead of `Z`, and the two
    #: stamps this box's own case turns on.
    started = "2026-10-26T04:57:55.290000000Z"
    table = [
        ("2026-10-26T05:06:56.590556448Z", True),    # the live serve line
        ("2026-10-24T03:20:52.161000000Z", False),   # 270's, 2.03 days early
        ("2026-10-26T04:57:55.290000000Z", True),    # StartedAt itself
        ("2026-10-26T04:57:55.289000000Z", False),   # one ms before it
        ("2026-10-26T04:57:55.291000000Z", True),    # one ms after it
        ("2026-10-26T04:57:55.289999999Z", False),   # just under that ms
        ("2026-10-26T04:57:55.290000001Z", True),    # just over it
        ("2026-10-26T05:06:56.590Z", True),          # millisecond spelling
        ("2026-10-26T06:06:56.590000000+01:00", True),   # the same instant, offset
        ("2026-10-26T04:57:55.290000000+01:00", False),  # an hour earlier, offset
    ]
    for stamp, expected in table:
        assert gate_in_window(started, stamp) is expected, stamp
        assert brain_in_window(started, stamp) is expected, stamp
        assert gate_in_window(started, stamp) == brain_in_window(started, stamp), stamp

    #: 4. AND THE DIVERGENCE, driven on the LIVE `StartedAt`, whose fraction is
    #: sub-millisecond: `2026-10-26T04:57:55.290192328Z`, read off this
    #: container 2026-10-29T02:48:45Z. The gate truncates it to `.290` (trap 3)
    #: and the brain keeps `.290192`, so a serve line stamped inside that
    #: millisecond but before `.290192` is IN-window for the gate and OUT for
    #: the brain. `brain => gate` over the set, with the discriminating case
    #: named so the claim is not vacuous.
    live_started = "2026-10-26T04:57:55.290192328Z"
    for stamp in ("2026-10-26T04:57:55.290100000Z",
                  "2026-10-26T04:57:55.290900000Z",
                  "2026-10-26T04:57:55.289900000Z",
                  "2026-10-26T05:06:56.590556448Z"):
        assert (not brain_in_window(live_started, stamp)) \
            or gate_in_window(live_started, stamp), stamp
    inside_the_boundary_ms = "2026-10-26T04:57:55.290100000Z"
    assert brain_in_window(live_started, inside_the_boundary_ms) is False
    assert gate_in_window(live_started, inside_the_boundary_ms) is True, (
        "the gate's ms truncation keeps StartedAt's own millisecond, which is "
        "trap 3's safe direction: a wider window, never a narrower one")


def test_294_H_the_rendered_clause_line_carries_the_route_that_answered(
        capsys, monkeypatch, tmp_path, all_open):
    """**THE PRINTED LINE IS WHAT A READER OF A GATE ACTS ON.** 273 learned
    that about `serve line: None`; the same holds for the route. A stamp with
    no provenance beside it is the reading that cost three rulings: nobody
    looking at `serve line: <stamp>` could tell whether docker's time filter
    answered or whether the gate had to tail for it, and on this container only
    the second ever will."""
    db = tmp_path / "runs.db"
    bounds = _store_with_errors_either_side_of_a_serve_line(db)
    started = bounds["serve_before"]
    serve = bounds["serve_after"]
    monkeypatch.setattr(GATE, "_docker", _logs_stub(
        started, boot=[], wide=[],
        tail=[(_plus(serve, 3600), "INFO:     the shallow rung")],
        tails={120_000: [(serve, SERVE_TEXT)]}))

    code, out = run_gate_text(capsys, [
        "--window-seconds", "900", "--db", str(db),
        "--serve-scan-seconds", "60", *all_open])

    assert code == 0, out
    assert f"serve line: {serve}  [docker logs qwen38-flash]  read by tail:120000" in out, out
    assert "clause 2 bound (the engine's own serve line): PASS" in out, out
