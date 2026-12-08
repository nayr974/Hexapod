"""Shared pytest configuration for the Hexapod test tree.

Three pieces of wiring live here because more than one test directory needs
them.

The first is where the replay corpora live.
`docs/tasks/07-phase2-box-kickoff.md`, "Ryan's parts": the RRRobot runtime
data (``sessions.db``, the JSONL ledgers, a day of ``state/`` snapshots,
recorded microphone audio with transcripts) is wanted on the GX10 under
``~/corpora/rrrobot/`` and is **not in git**. `REWRITE-PLAN.md` section 8
makes that corpus the replay harness's oracle.

The second is where the tests marked `live` write what they measured: one
directory per pytest run under ``~/bench-archive/08-live/`` (task 204, out
of the tree), see ``live_out_dir``.

The third is the no-outbound-sockets guard of task 97 D.3, at the bottom of
this file: the suite may not open a TCP connection unless the test is marked
`live` or is in ``NET_ALLOWLIST`` with its reason, and even then only to a
loopback port this same process has itself bound. ``OFFLINE_TIER_A`` lives
there too -- what an offline test pins ``Config.tier_a_url`` to, so a bare
``Config()`` stops dialling the engine's default port.
"""

from __future__ import annotations

import datetime
import importlib.util
import ipaddress
import os
import pathlib
import socket
import sys
import tempfile
import threading

import pytest

#: BRIEF 857: onnxruntime 1.29.0's telemetry client reads ORT_DISABLE_TELEMETRY
#: when onnxruntime is IMPORTED (set later it does nothing), so the suite sets it
#: here, before any test module can import onnxruntime: a test process on either
#: box otherwise reads machine-id and opens HTTPS to Microsoft's collector.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_REPLAY_ROOT = pathlib.Path.home() / "corpora" / "rrrobot"
#: **OUTSIDE THE TREE, FROM TASK 204.** It was `bench/08/live/<stamp>/`, in
#: the tracked tree, and under LIGHT (193) the `live` tests started actually
#: running inside a receipt -- so the receipt's own `make test` left the tree
#: dirty, the push gate refused the byte-identical receipted tree
#: (`TREE DIRTY (1 lines)`), and no two receipts could run back to back,
#: because `receipt_mode.py` refuses a dirty tree at rc 2. That is the
#: long-running-writer rule from CLAUDE.md applied to a test fixture: a live
#: writer's file does not live in the worktree, and `bench/NN/` receives one
#: deliberate copy when a record is wanted.
#:
#: `~` and not the repo, so it is the same path from a worktree as from the
#: main checkout -- every receipt on gx10-1 is taken in a worktree, and a
#: repo-relative default would put one run's output in a tree that is about
#: to be deleted.
LIVE_ROOT = pathlib.Path("~/bench-archive/08-live").expanduser()


def pytest_configure(config: pytest.Config) -> None:
    """TASK 54 PART B: keep the suite off the LIVE speech-onset state file.

    `brain.speech_onset` publishes
    `$XDG_RUNTIME_DIR/hexapod/speech-onset.json` and perception's SEV stage
    reads it to decide whether Ryan is speaking. A suite run on gx10-1 beside
    the live robot that wrote that file would hold or abort the robot's real
    describes for up to the ceiling -- "the robot's live session is Ryan's
    conversation, not a bench", and a file is as much a publish as a turn.

    So both ends are pointed at this run's own directory before any module is
    imported, because the writer is a process singleton built on first use.
    A test that wants the real default path sets it back itself.
    """
    if not os.environ.get("HEXAPOD_TEST_ONSET_LIVE_PATH"):
        _onset_dir_make(config)

    # TASK 97 D.3, at the bottom of this file: install the outbound-socket
    # guard for the whole session, here and not in a fixture, so a connection
    # opened while a test module is IMPORTED is caught as well.
    socket.socket.connect = _guarded_connect
    socket.socket.connect_ex = _guarded_connect_ex
    socket.socket.bind = _guarded_bind


def pytest_unconfigure(config: pytest.Config) -> None:
    """Put the real socket methods back (task 97 D.3), and remove this run's
    onset directory (brief 661b)."""
    socket.socket.connect = _real_connect
    socket.socket.connect_ex = _real_connect_ex
    socket.socket.bind = _real_bind
    _onset_dir_remove(config)


#: BRIEF 661b (B): THE ONSET DIRECTORY IS THIS RUN'S AND GOES WITH IT. It was
#: `mkdtemp` and never removed, so every pytest run outside a gate (whose own
#: TMPDIR tree is removed whole, `tools/gate_room.sh`) left one
#: `hexapod-onset-*` in the system temp dir for good. Made in `pytest_configure`,
#: removed in `pytest_unconfigure` -- the end of the session, green or red --
#: and only the directory this run made, by the path it recorded.
_ONSET_PREFIX = "hexapod-onset-"
_ONSET_KEY = pytest.StashKey[pathlib.Path]()


def _onset_dir_make(config: pytest.Config) -> pathlib.Path:
    root = pathlib.Path(tempfile.mkdtemp(prefix=_ONSET_PREFIX))
    os.environ["BRAIN_SPEECH_ONSET_PATH"] = str(root / "speech-onset.json")
    os.environ["PERCEPTION_SEV_ONSET_PATH"] = str(root / "speech-onset.json")
    config.stash[_ONSET_KEY] = root
    return root


def _onset_dir_remove(config: pytest.Config) -> None:
    import shutil

    root = config.stash.get(_ONSET_KEY, None)
    if root is None or not root.name.startswith(_ONSET_PREFIX):
        return
    shutil.rmtree(root, ignore_errors=True)
    del config.stash[_ONSET_KEY]


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add ``--live`` and ``--replay-root``."""
    parser.addoption(
        "--live",
        action="store_true",
        default=False,
        help=(
            "Run the tests marked `live` even when their tier's /health is not "
            "answering, instead of letting them skip themselves (task 08)."
        ),
    )
    parser.addoption(
        "--replay-root",
        action="store",
        default=str(DEFAULT_REPLAY_ROOT),
        metavar="DIR",
        help=(
            "Root of the recorded RRRobot corpora used by tests/replay/. "
            f"Default: {DEFAULT_REPLAY_ROOT}. Not in git (task 07, Ryan's parts)."
        ),
    )


@pytest.fixture(scope="session")
def replay_root(request: pytest.FixtureRequest) -> pathlib.Path:
    """The ``--replay-root`` directory as a Path. Existence is not asserted.

    Tests that need the corpus skip themselves when it is absent; the corpus
    is Ryan's to deliver and the rest of the suite must run without it.
    """
    return pathlib.Path(request.config.getoption("--replay-root")).expanduser()


@pytest.fixture(scope="session")
def live_out_dir() -> pathlib.Path:
    """Where this run's `live` tests write: ``~/bench-archive/08-live/<stamp>/``.

    One directory per pytest run, named for the UTC time the first `live`
    test asked for it (``~/bench-archive/08-live/20260906T053000Z/``), and one
    file per
    test inside it -- ``gateway-live.txt`` from
    `tests/contract/test_model_gateway.py::test_live_smoke`,
    ``context-align.txt`` from
    `tests/rules/test_context.py::test_live_prefix_alignment_against_tier_a_tokenize`.
    Session-scoped, so the two tests of one run land in the same directory.

    Every file is written whole, never appended: a run's numbers are its own,
    and nothing outside its own directory is touched. The historical
    ``bench/08/gateway-live.txt`` and ``bench/08/context-align.txt`` are frozen
    at their committed content -- task 08 Part B's table and Part D's alignment
    record cite them -- and no test writes to them any more.

    **NOTHING THIS FIXTURE RETURNS IS INSIDE THE REPOSITORY** (task 204). The
    committed `bench/08/live/` directories stay as the record of the runs that
    produced them; new output goes to `~/bench-archive/08-live/`, and a run
    worth keeping is copied into `bench/NN/` deliberately. A receipt must not
    change the tree it certifies.

    The directory is not created here. A `live` test decides to skip itself
    inside its own body, after its fixtures have been set up, so creating the
    directory eagerly would leave an empty one behind on every offline run.
    Each test calls ``mkdir(parents=True, exist_ok=True)`` on this path once it
    knows it is going to run. ``HEXAPOD_LIVE_OUT_DIR`` overrides the whole
    path for a one-off run that wants its output somewhere else.
    """
    override = os.environ.get("HEXAPOD_LIVE_OUT_DIR")
    if override:
        return pathlib.Path(override).expanduser()
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    return LIVE_ROOT / stamp


# ===================================================================
# TASK 153 C: TIER A'S PORT, READ FROM THE ENGINE AND NEVER REMEMBERED
# ===================================================================
#
# THE FAULT THIS CLOSES. `tests/rules/test_context.py` carried
# `TIER_A_BASE = "http://127.0.0.1:8000"` -- task 08's address, and the engine
# has served on `--port 18300` since task 28. Four `live` tests probed
# `:8000/health`, got a connect refusal, and skipped saying *"Tier A is not
# answering"*. That sentence is TRUE of `:8000` and says nothing whatever about
# the engine, so four of the receipt's skips have been carried as CONDITIONAL
# -- "waiting for a quieter box" -- while being UNREACHABLE. Measured
# 2026-10-10 with Tier A up and holding ~82-88 GiB: `:8000` -> `000`,
# `:18300` -> `200`.
#
# This is the wrong-port trap this project has paid for three times: `:18802`
# for TTS, a near-miss reporting two live services dead on a `000`, and
# `tools/quiet_gate.py`'s clause 3 exists for the 2026-09-26 instance of it.
#
# **AND THE FIX IS NOT 18300.** A second hard-coded port is the same fault with
# a different number. The port comes from the thing that serves it, exactly as
# quiet_gate clause 3 does it: `read_engine_argv` asks `docker inspect` for the
# container's own `Path` + `Args` -- the live argv the process was exec'd with
# -- and `tier_a_url_from_argv`, a pure function over that list, takes `--host`
# and `--port` out of it. Those two functions are CALLED here, not copied: a
# remembered port is the fault, and so is a remembered parser.
#
# AN UNREADABLE ARGV IS A SKIP AND NEVER A FALLBACK. "I could not find it" and
# "it is not running" are different answers (`EngineArgvUnreadable`'s own
# docstring, task 99 G.1), and both are reasons a `live` test skips -- but the
# reason it prints now names the ARGV READ, so a reader can tell which.

#: `tools/quiet_gate.py` is a TOOL, not a package module, so it is loaded by
#: path. `tests/test_quiet_gate.py` has its own loader and keeps it: that file
#: needs a FRESH module per test so it can stub `_docker`, where this one wants
#: one module for the session. The thing that must not drift between them is
#: the PORT LOGIC, and neither copies it -- both call the same two functions in
#: the same file.
_QUIET_GATE_PATH = REPO_ROOT / "tools" / "quiet_gate.py"
_quiet_gate_module = None


def load_quiet_gate():
    """`tools/quiet_gate.py` as a module. Cached for the session."""
    global _quiet_gate_module
    if _quiet_gate_module is None:
        spec = importlib.util.spec_from_file_location(
            "quiet_gate_for_tests", _QUIET_GATE_PATH)
        if spec is None or spec.loader is None:      # pragma: no cover
            raise RuntimeError(f"cannot load {_QUIET_GATE_PATH}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _quiet_gate_module = module
    return _quiet_gate_module


#: The container the engine runs in on gx10-1. A NAME, not a port: the name is
#: the handle `docker inspect` takes and the port is what comes back out.
#: `HEXAPOD_TIER_A_CONTAINER` overrides it for a box that names it otherwise.
TIER_A_CONTAINER = os.environ.get("HEXAPOD_TIER_A_CONTAINER", "qwen38-flash")


def tier_a_base_from_the_engine(timeout: float = 10.0) -> tuple[str | None, str]:
    """`(base_url, how it was read)` -- Tier A's address, out of its own argv.

    `(None, reason)` when the argv cannot be read or carries no usable port.
    The reason carries the ARGV TOKEN COUNT beside the port, exactly as the
    gate's clause 3 prints it, so a blind read announces itself: a reason that
    says "43 tokens read" was a real read, and one that says `docker inspect
    exit 1` was not.
    """
    gate = load_quiet_gate()
    argv, source = gate.read_engine_argv(TIER_A_CONTAINER, timeout)
    if argv is None:
        return None, f"the engine's argv could not be read ({source})"
    try:
        url, detail = gate.tier_a_url_from_argv(argv)
    except gate.EngineArgvUnreadable as exc:
        return None, (f"the engine's argv was read ({source}, {len(argv)} "
                      f"tokens) but carries no usable port: {exc}")
    return url, f"{source}, {len(argv)} argv tokens; {detail}"


@pytest.fixture(scope="session")
def tier_a_base() -> str:
    """Tier A's base URL, or a SKIP whose reason is about the engine.

    THE SKIP IS CONDITIONAL AGAIN, and that is the whole point of the fixture.
    Three outcomes, three different sentences:
      * the argv could not be read      -> skip, naming the `docker inspect`;
      * the argv was read and the port  -> skip, naming the port that was read
        does not answer `/v1/models`       and the status it answered with;
      * it answers 200                  -> the URL, and the test runs.
    Only the third is "the engine is up", and before this fixture all three
    read as the same sentence about `:8000`.

    `/v1/models` and not `/health`: it is clause 3's own probe, and it is what
    `_live_tier_a_up` in `test_context.py` already used for the one site that
    was right.
    """
    import urllib.error
    import urllib.request

    base, how = tier_a_base_from_the_engine()
    if base is None:
        pytest.skip(how)
    url = base.rstrip("/") + "/v1/models"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310
            status = response.status
    except (urllib.error.URLError, OSError) as exc:
        pytest.skip(f"Tier A does not answer {url} ({type(exc).__name__}); "
                    f"the port was read from the engine, not assumed -- {how}")
    if status != 200:
        pytest.skip(f"Tier A answered {status} at {url}, not 200 -- {how}")
    return base


@pytest.fixture(scope="session")
def tier_a_model(tier_a_base: str) -> str:
    """The SERVED MODEL NAME, read off `/v1/models` on the engine's own port.

    **THE SAME FAULT AS THE PORT, FOUND BY FIXING THE PORT.**
    `test_context.py` also carried `TIER_A_MODEL = "tier-a"` -- task 08's
    served-model name, from the same era as `:8000`. While the probe went to
    `:8000` the tests skipped and the model name was never used, so the second
    dead constant was invisible behind the first. With the port read from the
    argv the tests RUN, and `POST /tokenize` with `{"model": "tier-a"}` answers
    **404** `{"error": ...}` on this engine, which serves `qwen3.8-flash-next`
    (measured 2026-10-10: `tier-a` -> 404, `qwen3.8-flash-next` -> 200 with
    `count`, `tokens`, `max_model_len`).
    `make test` runs `pytest -m "not replay"`, which COLLECTS `live` tests, so
    leaving the model hard-coded would have turned four silent skips into four
    gate failures.
    
    So the model comes from the engine too, for the same reason the port does:
    `/v1/models` is the engine saying what it serves. One entry is the answer;
    more than one is ambiguous and is a skip, never a guess at the first.
    """
    import json
    import urllib.error
    import urllib.request

    url = tier_a_base.rstrip("/") + "/v1/models"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:  # noqa: S310
            payload = json.load(response)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        pytest.skip(f"{url} did not answer a model list ({type(exc).__name__})")
    ids = [str(m.get("id")) for m in payload.get("data") or () if m.get("id")]
    if len(ids) != 1:
        pytest.skip(f"{url} lists {len(ids)} models {ids}; which one a test "
                    "means is then a choice and not a reading")
    return ids[0]


@pytest.fixture(autouse=True)
def _no_store_read_on_the_loop():
    """BRIEF 521: a test that made a read through the read-ahead on the loop
    thread outside `serving()` fails here, even when its caller swallowed the
    `ReadOnTheLoop` it raised (most of the social layer "never raises")."""
    from brain.store import read_ahead

    read_ahead.LOOP_READS.clear()
    yield
    seen = list(read_ahead.LOOP_READS)
    read_ahead.LOOP_READS.clear()
    if seen:
        pytest.fail("BRIEF 521: a store read on the loop outside the read-ahead's "
                    "serving():\n" + "\n".join(seen), pytrace=False)


@pytest.fixture(autouse=True)
def _empty_speech_floor():
    """Task 30 Part C: no test inherits another test's speaker.

    `gateway_voice.floor.FLOOR` is process-wide and keyed by session id, which
    is right in service -- the microphone socket, the speaking socket and the
    run engine are three objects and the first two are different sockets, so
    the floor cannot live on any of them -- and it means a test that leaves a
    driven socket attached leaves that socket holding the floor. The next test
    on the same session id (`reachy`, which is most of them) would then be
    QUEUED and would speak nothing, which is the correct behaviour and a
    useless test failure.

    Cleared after as well as before, so a failure leaves the registry empty for
    whatever runs next.
    """
    from brain.gateway_voice.floor import FLOOR

    FLOOR.clear()
    yield
    FLOOR.clear()


# ---------------------------------------------------------------------------
# TASK 97 D.3: the suite opens no outbound sockets.
# ---------------------------------------------------------------------------
#
# WHY. `tests/test_prefix_warm.py::test_the_deferred_warm_is_issued_once_when_
# the_last_chunk_is_out` builds `Brain(Config(prompts_root=...))`, so
# `tier_a_url` took the dataclass default `DEFAULT_TIER_A_URL =
# "http://127.0.0.1:8000"` (`app.py:212` on `d40358cd`; the `:199` this line
# cited was already stale, and 147 B.2 has since DELETED the constant -- the
# field now defaults to `""`, so this hazard no longer has a code default
# behind it and the guard below is what caught it), and the warm's
# prefix-cache probe (`app.py:2280`, through `asyncio.to_thread`) opened a
# real TCP connection to loopback:8000 on every run of an offline unit test.
# It cost 3.0 to 3.3 ms of connection refusal because gx10-1's engine is on
# host networking at 11000 and nothing listens on 8000. Bring any engine up on
# 8000 and that offline unit test becomes a `/metrics` scrape of a live vLLM
# under load, inside its own 1.0 s budget. CLAUDE.md's rule for the shape: a
# default that selects a pipeline is a fixture, not a default.
#
# MECHANISM. `socket.socket.connect` and `.connect_ex` are patched for the
# whole session in `pytest_configure`, not per test in a fixture, so a
# connection opened while a module is being IMPORTED is caught too -- a fixture
# has not run yet at import time, and that is exactly when a module-level
# client would dial. `socket.socket.bind` is patched with them, and refuses
# nothing: it only records which local addresses this process took, which is
# what tells a test's own server from somebody else's (see `_bound` below).
#
# WHAT IT MUST NOT BREAK, and does not:
#   * AF_UNIX. `tests/body/motion/test_coral_tracker.py` and
#     `tests/body/test_shell_journal.py` drive real unix sockets, and
#     production's store socket is one (`BRAIN_STORE_SOCKET=
#     /run/user/1000/hexapod/store.sock`). Only AF_INET and AF_INET6 are
#     checked; every other family passes untouched.
#   * `socket.socketpair()`, which asyncio's selector loop uses for its self
#     pipe: it is a socketpair(2) syscall and never calls `connect`.
#   * subprocesses, which talk over pipes, and anything in another process --
#     this patch is this interpreter's only.
#   * name resolution: `getaddrinfo` is C and opens no Python socket. A test
#     may still resolve a name; it may not connect to the result.


#: What an OFFLINE test pins `Config.tier_a_url` to.
#:
#: A bare `Config()` USED TO take `DEFAULT_TIER_A_URL =
#: "http://127.0.0.1:8000"` (`app.py:212` on `d40358cd`; the `:199` this line
#: cited was already stale), and the warm's prefix-cache probe then opened a
#: real TCP connection to loopback 8000 on every run (`app.py:2280`, through
#: `asyncio.to_thread`). An empty string makes `Brain._prefix_cache_totals`
#: return None at its first line -- which is exactly what the refused
#: connection produced anyway, at the cost of a real dial at whatever is on
#: 8000. `tests/test_prefix_warm_periodic.py` already used this shape for its
#: FakeBrain (`SimpleNamespace(tier_a_url="")`), so it is the tree's own idiom.
#:
#: **147 B.2 MADE `Config()`'s OWN DEFAULT THIS SAME EMPTY STRING**, so the
#: pin and the default now agree and this constant is belt to that braces. It
#: is KEPT, deliberately: it is the name that says WHY a test wants an empty
#: address, the `NET_ALLOWLIST` audit below refers to it, and a pin that
#: happens to equal the default is the cheapest possible guard against the
#: default drifting back to an address.
#:
#: 57 tests across seven files were found dialling 127.0.0.1:8000 this way --
#: 183 connections in one whole-tree run -- by the audit below. The brief for
#: task 97 D.3 had named one of them.
OFFLINE_TIER_A = ""


#: Tests that deliberately open a LOCAL SERVER, or dial a port chosen to be
#: dead. The key is a path relative to the repository root (the whole file) or
#: a full nodeid (one test); the value is the reason, which is the point of the
#: entry. Built by running the tree under `HEXAPOD_TEST_NET_AUDIT=1` and
#: reading what it reported -- not by guessing, and not by allowlisting
#: whatever went red.
#:
#: An entry is NOT a blanket pass. An allowlisted test may reach LOOPBACK only,
#: and only an address this process itself BOUND during this run (see
#: `_bound_here`) or one of `_DEAD_PORTS`. A live engine's port can never be
#: either, so an allowlisted file still cannot scrape Tier A on 8000 -- which
#: matters, because several of these files contain both kinds of test.
NET_ALLOWLIST: dict[str, str] = {
    "tests/contract/test_model_gateway.py":
        "Stub Tier A and Tier B engines: two uvicorn servers on ephemeral "
        "loopback ports, driven over real HTTP because the gateway's contract "
        "is an HTTP contract. Two tests also dial a port they have just freed, "
        "to see TierUnavailable raised inside the connect timeout.",
    "tests/contract/test_pool_his_turn_is_never_starved.py":
        "A stand-in Tier A on one uvicorn server on an ephemeral loopback port: "
        "the 2026-12-03 pool fault is httpx's own connection limit, which a "
        "MockTransport does not have.",
    "tests/contract/test_891_a_cancelled_call_cannot_hold_a_connection.py":
        "BRIEF 891: a stand-in chat endpoint on an asyncio server on an ephemeral "
        "loopback port; a connection left ACTIVE by a cancelled request is "
        "httpcore's own pool state, which a MockTransport does not have.",
    "tests/contract/test_console_api.py":
        "The SSE stream tests need a real server: `TestClient` cannot hold a "
        "streaming response open across a heartbeat, so these six run uvicorn "
        "on an ephemeral loopback port and read the stream with httpx.",
    "tests/body/test_shell_wsclient.py":
        "The hand-rolled RFC 6455 client against a real `websockets` server on "
        "loopback -- the file exists precisely because a protocol nobody has "
        "run against a foreign peer is an untested rule (CLAUDE.md). Six tests, "
        "not only the end-to-end one.",
    "tests/rules/test_decision_off_the_loop.py":
        "TASK 166: the decision client against REAL sockets with chosen "
        "pathologies -- a peer that accepts and dribbles one header byte every "
        "20 ms for ever (the case urllib's per-operation timeout cannot bound, "
        "because every byte resets it), one that answers correctly, one that "
        "accepts and says nothing. A monkeypatched opener would exercise every "
        "branch and never the socket, which is the one thing that fails in the "
        "field (task 50's 32x32 PNG standing in for a video payload). "
        "Ephemeral ports on 127.0.0.1, never 0.0.0.0; the live decision engine "
        "is never addressed.",
    "tests/rules/test_rearm_read.py":
        "TASK 152 item 3: `tools/rearm_read.py` against a FAKE /health -- one "
        "`http.server` on an ephemeral loopback port serving a `/health` "
        "document, driven over real HTTP because the script is stdlib "
        "`urllib` by design (it may not import `brain`, or it would measure "
        "its own tree rather than the running process) and a fake fetched "
        "through a monkeypatched opener would not exercise the one thing that "
        "can fail in gx10-1's window: the request itself. The live brain is "
        "never addressed; the store is a tmp_path database built by `Store`.",
    "tests/rules/test_perception_camera_recovery.py":
        "BRIEF 275: perception's camera recovery ladder against the SAME fake "
        "robot `tests/rules/test_camera_heal.py` binds -- its `FakeRobot` and "
        "its `robot` fixture are imported, not re-spelled -- so rung 1's four "
        "calls go over real HTTP through the ladder's own `_get`/`_post` and "
        "the real parsers read the daemon's own shapes (the bare `null`, the "
        "400 \"An app is already running\" while the state is `stopping`). "
        "Loopback and this process's own port only; the real Pi is never "
        "addressed, rung 2's ssh is refused inside `camera_recovery._run_ssh` "
        "under pytest, and the one route the fake has no handler for (the "
        "shell's `/status`) is answered inline in the test file.",
    "tests/rules/test_camera_heal.py":
        "TASK 140: the camera freeze self-heal against a FAKE ROBOT -- one "
        "`http.server` on an ephemeral loopback port serving the shell's "
        "camera route and the daemon's three app routes, driven over real "
        "HTTP because the shapes under test are the robot's own: the "
        "`X-Frame-*` headers, `current-app-status`'s `{\"info\":{\"name\"...}}` "
        "and its bare `null`, and `stop-current-app`'s 200-with-a-null-body. "
        "The real Pi is never addressed and no test here takes an app "
        "restart on it.",
    "tests/body/test_shell_http.py":
        "The shell's own `http.server` surface: the tests bind it on loopback "
        "and fetch /status, /healthz and /camera/latest.jpg over real HTTP. "
        "Two also connect AFTER the stop, to prove every bound address closed.",
    "tests/body/test_shell_gains.py":
        "The gains block on the shell's own /status, read over the shell's "
        "real HTTP server (the wiring is the thing under test).",
    "tests/body/test_shell_camera.py":
        "The shell's 503-until-the-first-frame answer, read over its own "
        "HTTP server.",
    "tests/body/test_shell_no_exit.py":
        "The body must come up and stay up with no brain: the assertion is "
        "that its own HTTP surface still answers, which means connecting to it.",
    "tests/body/test_shell_wayback_and_config.py":
        "A stub Pi daemon on an ephemeral loopback port for the two-call way "
        "back, plus 127.0.0.1:9 for 'a daemon that is not answering is a "
        "result, not an exception'.",
    "tests/body/test_shell_audio.py":
        "A real websocket server standing in for the voice gateway, for the "
        "backoff tests -- `test_the_deployed_backoff_is_seen_to_fail_on_this_"
        "input` is a seen-to-fail receipt and needs a peer that really accepts "
        "and closes.",
    "tests/rules/test_sev_speech_onset.py":
        "A local HTTP server standing in for the body, so an abort mid-flight "
        "is a real socket being torn down rather than a mocked exception.",
    "tests/rules/test_600_what_a_voice_turn_still_waits_behind.py::"
    "test_a_sev_describe_under_way_when_a_reply_becomes_certain_is_aborted":
        "The SEV sequence of `test_sev_speech_onset.py` (its local HTTP stand-in "
        "for Tier A), aborted by the brain's published reply hold instead of an "
        "onset: the abort is a real socket torn down.",
    "tests/rules/test_context.py":
        "Two of these read a block size off a local /metrics server they start "
        "themselves; two more dial 127.0.0.1:1 to exercise 'no engine and no "
        "log'. The file's `live` tests reach Tier A under their own marker, "
        "not under this entry.",
    "tests/rules/test_brain_started_row.py::"
    "test_engine_identity_on_a_dead_port_is_a_dict_not_an_exception":
        "Dials 127.0.0.1:1 on purpose: the engine identity read on a dead port "
        "must be a dict and not an exception. The port is the test.",
    "tests/rules/test_yield.py":
        "Four tests point the gateway at 127.0.0.1:9 as a deliberately dead "
        "tier. Note that this entry does NOT cover the two tests in the same "
        "file that reached 127.0.0.1:8000 -- those were the defect and were "
        "fixed, and the allowlist could not have covered them anyway.",
    "tests/test_quiet_gate.py":
        "`tools/quiet_gate.py`'s receipts, and clauses 3 and 4 of that gate ARE "
        "HTTP probes. The tests stand stub engines up on ephemeral loopback "
        "ports (one per status: 200, 401, 404, 426, 503) and drive the gate's "
        "entry point at them; three more dial a port this process bound and "
        "freed, because 'did not answer' and 'answered non-200' are the two "
        "readings the gate turns on and conflating them is how a wrong port "
        "reads as a dead engine (task 112). This entry cannot let those tests "
        "reach a live engine -- every address they probe is one this process "
        "bound -- and `_no_live_docker` in that file makes an unstubbed docker "
        "call an error for the same reason.",
    "tests/test_no_outbound_sockets.py::test_an_allowlisted_test_reaches_its_own_server":
        "The guard's own allowlist path, driven. Nodeid-granular on purpose: "
        "every other test in that file is still blocked, which is what proves "
        "the granularity works.",
    "tests/test_no_outbound_sockets.py::"
    "test_even_an_allowlisted_test_cannot_reach_the_engines_port":
        "Allowlisted, and still refused 127.0.0.1:8000. The receipt that an "
        "entry is not a blanket pass.",
    "tests/rules/test_393_the_stop_inside_its_budget.py":
        "BRIEF 393 (1): the library's own Roon client (`roonapi` 0.1.6's "
        "`RoonApiWebSocket` over `websocket-client` 1.9.2) against a "
        "`websockets` server on an ephemeral loopback port this test binds, "
        "because the defect is the library's close waiting 3 s for a close "
        "frame its own reader thread consumes -- a wait only a real socket "
        "with a real reader thread can show. No Roon core is addressed.",
    "tests/test_benchguard.py":
        "`tools/benchguard.py` must cut a bench's request IN FLIGHT at his onset "
        "(the 2026-12-04 01:22Z wait on the TTS lock), and only a real socket held "
        "by a real server shows the cut. Each test stands up one HTTP server on an "
        "ephemeral loopback port it binds, holding each request as the TTS lock "
        "does; every address dialled is one this process bound, so no live unit "
        "is reachable.",
}

def _is_loopback(host: str) -> bool:
    """Is `host` on this machine's loopback interface?

    The WHOLE of 127.0.0.0/8, not just 127.0.0.1: `tests/body/test_shell_http.py`
    binds the shell's surface on 127.0.0.1 AND 127.0.0.2 to prove a multi-address
    bind, and a first cut of this guard that compared against a set of literal
    addresses refused all three of those tests (2026-09-24, found by the whole
    tree, which is why a guard is run against the whole tree). `connect` is
    reached after `getaddrinfo`, so a host name has already become a numeric
    address by the time it gets here.
    """
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:  # pragma: no cover - a name connect() would reject anyway
        return False

#: The suite's designated dead ports, for the tests whose subject IS a refused
#: connection. 1 and 9 are both privileged, so nothing the brain, perception,
#: the voice gateway or an engine runs as can be listening there; 9 is discard
#: and 1 is tcpmux. Both are already in use as that idiom in the tree
#: (`tests/rules/test_yield.py`, `tests/rules/test_brain_started_row.py`).
#: Open to an allowlisted test only -- the entry is still where the reason is.
_DEAD_PORTS = frozenset({1, 9})

#: Ports a REAL service of ours uses on this box, named so the refusal message
#: can say which one. Diagnostic only: the rules below refuse every port this
#: process did not bind, and these are exactly the ports it cannot bind.
#:
#: **BOTH TIER ENTRIES WERE RE-LABELLED, NOT DROPPED, BY 147 B.2.** They used
#: to name `DEFAULT_TIER_A_URL` / `DEFAULT_TIER_B_URL`, and those constants no
#: longer exist: `app.py` invents no address, so there is no code default to
#: cite. Dropping the entries was the other option and is wrong, for two
#: reasons. The table does not ENFORCE anything -- a port absent from it is
#: refused exactly the same, by `_bound_here` -- so deleting a row buys no
#: safety and only costs the refusal its sentence, on the two ports an offline
#: test is most likely to dial by accident. And the hazard is not retired by
#: the constants going away: 57 tests across seven files reached 127.0.0.1:8000
#: through that default, and what stopped them was this guard, not the absence
#: of a listener. So the rows now name the ENV NAME that carries the address,
#: which is where it has always really come from on a live box.
_KNOWN_SERVICE_PORTS = {
    8000: "BRAIN_TIER_A_URL's removed loopback default (147 B.2) -- nothing "
          "of ours serves it, which is exactly why a dial of it is a bug",
    8004: "BRAIN_TIER_B_URL's port, which Tier B serves on gx10-2",
    11000: "the engine container on gx10-1 today (host networking)",
}

#: `HEXAPOD_TEST_NET_AUDIT=1` records every outbound connection and blocks
#: nothing. It is how `NET_ALLOWLIST` was built (run the tree once, read the
#: table the terminal summary prints), and how to rebuild it as the suite grows.
_AUDIT = bool(os.environ.get("HEXAPOD_TEST_NET_AUDIT"))

#: Re-entrant, because `_guard` holds it while calling `_bound_here`, which
#: takes it too. It was a plain `Lock` for one run and the audit deadlocked on
#: its first outbound connection -- the guard's own "seen to fail" receipt.
_net_lock = threading.RLock()
#: Every local address this process has successfully BOUND during this run,
#: with "*" for a wildcard bind.
#:
#: This, and not "is a socket still listening there", is the enforcement
#: signal, because a successful bind is already the proof we want: the kernel
#: refuses a bind on a port another process holds, so if this pytest process
#: bound 127.0.0.1:P then no engine, brain or gateway was on P at that moment.
#: The liveness version was tried first and cannot work: uvloop creates a real
#: `socket.socket`, binds it, hands the fd to libuv and DROPS the Python object
#: (`server.sockets` reads `uvloop.loop.PseudoSocket`), so every uvicorn server
#: in the suite -- 87 connections across `test_model_gateway` and
#: `test_console_api` -- read as "nothing is listening here" (measured,
#: 2026-09-24). A rule with a blind spot that size gets worked around, and a
#: guard that is worked around is not a guard.
_bound: set[tuple[str, int]] = set()
#: Set by `pytest_runtest_protocol` so setup, call and teardown all see it.
_current_item: object | None = None
#: The last test to have run, kept so a connection opened by a LEAKED thread
#: after its test finished still names the test that leaked it -- which is the
#: defect family task 97 was opened for.
_last_item: object | None = None
#: Audit rows: (nodeid, host, port, bound_here).
_audit_rows: list[tuple[str, str, int, bool]] = []

_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex
_real_bind = socket.socket.bind


class OutboundSocketBlocked(BaseException):
    """A test tried to open a TCP connection the suite does not allow.

    `BaseException` and not `Exception`, deliberately. The code under test is
    full of probes that swallow a connection failure BY DESIGN: the very
    method this guard was written for ends `except Exception: return None`
    with the comment "a probe never costs a warm"
    (`brain/src/brain/app.py:_prefix_cache_totals`), and every gateway call has
    an `httpx.ConnectError` path. A guard raised as an `OSError` would be
    caught by exactly the code it exists to catch and could never be seen to
    fail, which CLAUDE.md forbids. pytest's own `Skipped` and `Failed` are
    `BaseException` for the same reason.
    """


def _is_inet(sock: socket.socket) -> bool:
    try:
        return sock.family in (socket.AF_INET, socket.AF_INET6)
    except Exception:  # noqa: BLE001 - a detached or closed socket
        return False


def _peer(address) -> tuple[str, int] | None:
    """`(host, port)` out of an AF_INET or AF_INET6 sockaddr, or None."""
    if not isinstance(address, (tuple, list)) or len(address) < 2:
        return None
    host, port = address[0], address[1]
    if not isinstance(host, str) or not isinstance(port, int):
        return None
    return host, port


def _bound_here(host: str, port: int) -> bool:
    """Did THIS process bind that port at any point in this run?

    The whole strength of the guard is in this question. See `_bound` above for
    why a successful bind is the proof, and why liveness is not available.

    Matched on the PORT for any loopback address, not on the exact pair.
    `tests/body/test_shell_http.py::test_the_required_address_failing_is_still_
    fatal_to_the_surface` binds 127.0.0.1:P with one shell and then asserts
    that a second shell, whose bind on 127.0.0.1:P failed, did NOT leave
    127.0.0.2:P listening -- so the address it connects to is precisely one
    this process never bound, and that is the assertion. Binding 127.0.0.1:P
    already proves nothing held 0.0.0.0:P, and nothing of ours binds a
    127.0.0.x that is not .1, so the loosening costs nothing real.
    """
    with _net_lock:
        if (host, port) in _bound or ("*", port) in _bound:
            return True
        if _is_loopback(host):
            return any(p == port and (h == "*" or _is_loopback(h))
                       for h, p in _bound)
    return False


def _entry(item) -> tuple[str, str] | None:
    """The allowlist entry covering `item`, as `(key, reason)`, or None."""
    if item is None:
        return None
    nodeid = item.nodeid
    if nodeid in NET_ALLOWLIST:
        return nodeid, NET_ALLOWLIST[nodeid]
    path = nodeid.split("::", 1)[0]
    if path in NET_ALLOWLIST:
        return path, NET_ALLOWLIST[path]
    return None


def _refuse(item, host: str, port: int) -> None:
    if item is not None:
        who = item.nodeid
    elif _last_item is not None:
        who = (f"a thread still running after {_last_item.nodeid} finished "
               "(nothing is between tests here, so this is a leak)")
    else:
        who = "<import or collection, before any test ran>"
    service = _KNOWN_SERVICE_PORTS.get(port)
    if not _is_loopback(host):
        clause = (f"{host} is not loopback. Nothing in this suite talks off "
                  "this box; a unit test that does is reaching a real service.")
    elif service is not None:
        clause = (f"Port {port} is {service}. This is the exact hazard the "
                  "guard exists for: today the connection is refused in about "
                  "3 ms because nothing happens to be there, and the day an "
                  "engine is brought up on it this offline unit test becomes a "
                  "scrape of a live vLLM under load, inside its own budget.")
    elif not _bound_here(host, port):
        clause = (f"This pytest process never bound {host}:{port}, so the "
                  "connection would reach whatever else on the box is there -- "
                  "and on gx10-1 that is the robot's own services.")
    elif _entry(item) is None:
        clause = (f"This process DID bind {host}:{port}, so the server is very "
                  "likely this test's own -- but the test is not in "
                  "NET_ALLOWLIST, and the allowlist is where it says so.")
    else:  # pragma: no cover - the allow path returned before this
        clause = "Refused."
    raise OutboundSocketBlocked(
        f"{who} tried to open a socket to {host}:{port}.\n"
        f"\n{clause}\n"
        "\nThe suite blocks outbound sockets (task 97 D.3, tests/conftest.py)."
        "\n\n  * If the test deliberately starts a LOCAL SERVER and talks to "
        "it, add\n    its path or nodeid to NET_ALLOWLIST in "
        "tests/conftest.py WITH THE REASON.\n"
        "  * If it needs a running engine, mark it `live`; it will then skip "
        "itself\n    when the engine is down, which is the contract that "
        "marker already has.\n"
        "  * Otherwise the connection is the defect, not the inconvenience. "
        "Find the\n    address in the config it came from and pin it out. A "
        "bare `Config()` now\n    carries NO address at all (147 B.2 deleted "
        "DEFAULT_TIER_A_URL; the field\n    defaults to \"\"), so a dial of "
        "8000 from an offline test means some OTHER\n    config or fixture "
        "named it -- find that one. Or stub the client\n    "
        "(`httpx.MockTransport`).\n"
        "\nRun the tree with HEXAPOD_TEST_NET_AUDIT=1 to see every outbound "
        "connection\nit attempts, blocking none of them.\n"
    )


def _guard(sock: socket.socket, address) -> None:
    if not _is_inet(sock):
        return
    peer = _peer(address)
    if peer is None:
        return
    host, port = peer
    item = _current_item
    if _AUDIT:
        with _net_lock:
            _audit_rows.append((
                item.nodeid if item is not None else "<import or collection>",
                host, port, _bound_here(host, port)))
        return
    if item is not None and item.get_closest_marker("live") is not None:
        # The `live` marker IS an allowlist entry, with its reason in
        # pyproject.toml: "needs a running Tier A or Tier B on loopback; skips
        # when down". Reaching the engine is the whole point of these six.
        return
    if _is_loopback(host) and _entry(item) is not None:
        if port in _DEAD_PORTS or _bound_here(host, port):
            return
    _refuse(item, host, port)


def _guarded_connect(self, address):
    _guard(self, address)
    return _real_connect(self, address)


def _guarded_connect_ex(self, address):
    _guard(self, address)
    return _real_connect_ex(self, address)


def _guarded_bind(self, address):
    """Record what this process bound. Never refuses: binding is not reaching.

    Recorded AFTER the real bind, so an address only counts once the kernel
    has agreed no one else holds it -- which is the property `_bound_here`
    rests on.
    """
    result = _real_bind(self, address)
    if _is_inet(self):
        try:
            name = self.getsockname()
        except OSError:  # pragma: no cover - the socket died under us
            return result
        peer = _peer(name)
        if peer is not None:
            host, port = peer
            if host in ("0.0.0.0", "::", ""):
                host = "*"
            with _net_lock:
                _bound.add((host, port))
    return result


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    """Name the running test to the guard, for setup and teardown as well."""
    global _current_item, _last_item
    _current_item = item
    try:
        yield
    finally:
        _current_item = None
        _last_item = item


def pytest_terminal_summary(terminalreporter) -> None:
    """The declared populations, then (in audit mode) the outbound sockets.

    **TASK 160 B.2: THE POPULATION LINE, AND THIS IS THE ONLY CHANNEL THAT
    REACHES THE RECORD.** Driven 2026-10-13: `pytest_report_header` prints
    nothing under `-q`, which is what `pyproject.toml`'s addopts pins and every
    receipt runs in, and the by-name skip reasons do not print either without
    `-rs` (`grep -c '^SKIPPED'` is 0 on every receipt this box has taken). This
    hook writes under `-q`, so it is where a population that must be
    reconcilable across the two boxes goes.
    //
    **IT IS ADDED TO THE EXISTING HOOK, NOT AS A SECOND ONE.** A conftest
    cannot hold two functions of this name: the second binding would silently
    replace the first and take the socket audit with it, which is the kind of
    quiet loss this file exists to prevent. It also sits ABOVE the `_AUDIT`
    early return, or it would print only in audit mode -- the mode nobody runs.
    """
    try:
        sys.path.insert(0, str(REPO_ROOT / "tools"))
        import declared_tokenizers

        terminalreporter.write_line(declared_tokenizers.population())
    except Exception as exc:  # noqa: BLE001
        #: A population line is a report, never a gate: it must not be able to
        #: fail a run. But it says so out loud rather than vanishing, because a
        #: line that silently stops printing is indistinguishable from a
        #: population that stopped differing (the fail-open rule).
        terminalreporter.write_line(f"tokenizers: population line unavailable: {exc!r}")
    if not _AUDIT:
        return
    terminalreporter.write_sep("=", "outbound sockets (HEXAPOD_TEST_NET_AUDIT)")
    with _net_lock:
        rows = list(_audit_rows)
    if not rows:
        terminalreporter.write_line("none")
        return
    seen: dict[tuple[str, str, int, bool], int] = {}
    for row in rows:
        seen[row] = seen.get(row, 0) + 1
    for (nodeid, host, port, bound), n in sorted(seen.items()):
        flag = "bound-here" if bound else "NOT-BOUND-HERE"
        terminalreporter.write_line(f"{n:5d}x {flag:15s} {host}:{port}  {nodeid}")


def rest_sink_to(scalar, depth: float) -> None:
    """Move a live `RestScalar` to `depth`. TASK 171.

    `depth` is a PROPERTY on the real object (it is computed from `w`), so a
    test that moved a double's `depth` attribute mid-test moves `w` here
    instead. Through the scalar's own formula, never by assignment, so a change
    to the band shows up in the tests rather than being papered over by them.

    **`depth >= 1.0` MEANS ASLEEP, AND THAT NEEDS `w` STRICTLY BELOW
    `rest_at`.** Solving the formula for depth 1.0 gives `w == rest_at`
    exactly, where `resting` is still False -- the measure-zero point
    `body/gaze_policy.py:229-234` describes ("a float coincidence ... the guard
    is for correctness, not for a state the robot sits in"). A fixture that
    landed there asked for sleep and got the one `w` that is not it, which
    matters from decision 69 on, because `asleep` is now `resting` alone. The
    live robot arrives below `rest_at` by decay, so the fixture does too.

    `resting` itself is set by the scalar's OWN `_recompute`, never assigned
    here: the hysteresis is production's to apply (`gates.py:892-898`), and a
    test that wrote the boolean by hand would be the second speller again.
    """
    config = scalar.config
    span = config.rest_drowsy_at - config.rest_rest_at
    want = max(0.0, min(1.0, float(depth)))
    if want >= 1.0:
        #: Below `rest_at`, so `depth` clamps to 1.0 AND `resting` can turn
        #: true. Half of `rest_at` is the golden suite's own `force_resting`
        #: value (0.05 against a 0.15 band) rather than a new constant.
        scalar.w = config.rest_rest_at / 2.0
    else:
        scalar.w = config.rest_drowsy_at - want * span
    scalar._recompute(scalar.clock.now())  # noqa: SLF001 - production's own rule


def rest_scalar_at(depth: float = 0.0, *, mode: str | None = None):
    """A REAL `RestScalar` sunk to `depth`. TASK 171.

    **Eleven test files carried their own `_Rest` double with a bare `depth`
    attribute**, which is the stub-is-a-second-speller fault
    (`CLAUDE.md`: "a hand-written STUB of a writer's type is the fixture rule's
    fault in a class ... every stub now builds from the real class"). It cost
    exactly what that rule predicts: `RestScalar.asleep` arrived in task 171,
    the doubles did not have it, and three tests named for refusing an act
    while resting went green over a `Moment` that read `asleep` as False.

    So the doubles build this instead. `w` is solved from `depth` through the
    scalar's own formula -- `depth = clamp((drowsy_at - w) / (drowsy_at -
    rest_at), 0, 1)` -- and `resting` is set the way `tick` would, rather than
    ticking a clock the caller does not control. Nothing here re-derives
    `asleep`: that is the property under test and it is read off the real
    object.
    """
    from brain.turn.clock import ManualClock
    from brain.turn.gates import GateConfig, RestScalar

    config = GateConfig() if mode is None else GateConfig(rest_mode=mode)
    scalar = RestScalar(config, ManualClock())
    rest_sink_to(scalar, depth)
    return scalar


# --------------------------------------------------------------------------
# THE SHELL TOOLS' OWN CLOCK (task 258 follow-up; the lift gx10-1 asked for)
# --------------------------------------------------------------------------


def _gate_now() -> int:
    """`date -u +%s`, the clock the shell tools under `tools/` actually read."""
    import subprocess

    out = subprocess.run(["date", "-u", "+%s"], capture_output=True, text=True,
                         check=True)
    return int(out.stdout.strip())


@pytest.fixture(scope="session")
def gate_now():
    """**THE SUBJECT'S OWN CLOCK**, for a fixture whose subject is a shell tool.

    **ONE OWNER, AND IT IS HERE BECAUSE IT WAS TWO.** This function was written
    twice -- `tests/test_push_gate.py` on 2026-10-18 after `make test-clock`
    turned five push-gate arms red at every offset, and `tests/
    test_arm_watcher.py` on 2026-10-23 after the SAME crossing turned the
    240 take-ref arm red at exactly -29.998 days. Identical bodies, two
    docstrings, and the second was written because the first was not
    reachable from the file that needed it. A third shell tool would have
    written a third.

    **WHAT IT IS FOR.** `tools/pytest_clock_shift` moves PYTHON's clock.
    `push_gate.sh` compares with bash's `date -u +%s` and `arm_watcher.sh`
    builds a take ref's expiry as `$(( $(date -u +%s) + CEILING ))`; the
    plugin cannot move either. So a stamp built from `datetime.now()` at +30
    days is a month in the FUTURE by the tool's clock -- an "expired" hold
    reads live, a one-second-old expiry reads 2.6 M seconds in the past, and
    an arm written to prove a refusal ABSENT reads the refusal it was written
    to disprove.

    Both tools are CORRECT and unchanged: in production the two sides read one
    wall clock. What was wrong was the arms' belief about whose clock they were
    building a stamp in -- the two-clock-domains fault.

    This is CLAUDE.md's SQLite case in a shell: *"a `.sql` MIGRATION THAT READS
    `now` IS IN SQLITE'S CLOCK DOMAIN, which the clock shift cannot move ...
    fixed by building the fixture in the clock domain its subject reads
    (`_sqlite_now(conn)`), **never by an ARTEFACTS entry**, which would hide the
    next real regression inside an expected failure."* These are fixtures, not
    artefacts.

    **A FIXTURE AND NOT AN IMPORT, and that is forced rather than chosen.**
    `addopts` carries `--import-mode=importlib` and `tests/` is not a package,
    so `tests/conftest.py` is not on `sys.path` as a plain module and `import
    conftest` is `ModuleNotFoundError` -- measured, not assumed, and
    `test_four_gates.py:2956` says the same. A fixture is how one owner reaches
    two test files here. It returns the CALLABLE rather than a value, so a test
    that reads the clock twice gets two readings; session scope is the
    function, never a cached number.
    """
    return _gate_now


@pytest.fixture(scope="session")
def gate_iso(gate_now):
    """A stamp `delta_s` from the TOOL's now, in the form an announcement carries.

    EPOCH ARITHMETIC, never `date -d "<stamp> +15 minutes"`, which parses `+15`
    as a TIMEZONE -- the fault that produced a window ending before its own
    start and a clean zero over 178 lines (CLAUDE.md, 2026-10-03).

    It takes `gate_now` rather than calling `_gate_now` directly, so the two
    cannot drift to different clocks: whatever the clock fixture is, this is
    in its domain by construction.

    **`gate_iso` AND NOT `iso`, and the name is the finding.** Ten test files
    already define a module-level `iso` -- `test_mind_people.py:34`,
    `test_social_moment.py:28` and eight more -- and every one of them is a
    different thing: a FORMATTER over a timestamp the caller passes in, with
    no clock in it at all. This reads the shell's clock and adds a delta. The
    one-owner pin in `test_clock_shift.py` named all ten as offenders on its
    first run, which is the subject-mismatch family exactly: a real reading of
    a real name, about a different subject. Routing those ten here would have
    been a defect, not a lift. The name now says whose clock it is.
    """
    def _iso(delta_s: int) -> str:
        import datetime as dt

        return dt.datetime.fromtimestamp(gate_now() + delta_s, dt.UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ")

    return _iso
