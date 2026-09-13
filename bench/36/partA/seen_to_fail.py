"""Task 36 Part A: every assertion in tests/rules/test_brain_shutdown.py, run
once against code that must fail it.

CLAUDE.md: "A check is seen to fail before it is trusted. A checker that reads
a key the writer does not use passes for ever." Results 34's `pcm_sec` against
`pcm_seconds` and results 35's `present_duration_s` against `present_s` both
printed a pass over nothing.

This harness imports THE REAL TEST FUNCTIONS by path -- not copies of them --
breaks the production code each one is about, and runs it. A case that does
not fail is reported as UNEXPECTED PASS and the harness exits 1.

    uv run --no-sync python bench/36/partA/seen_to_fail.py

Output of the run that landed: bench/36/partA/seen-to-fail.txt.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import inspect
import io
import logging
import pathlib
import sys
import tempfile
import traceback

REPO = pathlib.Path(__file__).resolve().parents[3]
TEST_FILE = REPO / "tests" / "rules" / "test_brain_shutdown.py"


def _load_tests():
    spec = importlib.util.spec_from_file_location("t36a", TEST_FILE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


T = _load_tests()

import brain.app as app_mod  # noqa: E402
import brain.body.server as body_server  # noqa: E402
import brain.gateway_voice.server as voice_server  # noqa: E402
from brain.store.server import StoreServer  # noqa: E402


class _Caplog:
    """The two things the tests use `caplog` for, without pytest."""

    def __init__(self) -> None:
        self.stream = io.StringIO()
        self._handler = logging.StreamHandler(self.stream)

    @contextlib.contextmanager
    def at_level(self, level, logger=""):
        target = logging.getLogger(logger)
        old_level, old_prop = target.level, target.propagate
        target.setLevel(level)
        target.addHandler(self._handler)
        try:
            yield self
        finally:
            target.removeHandler(self._handler)
            target.setLevel(old_level)
            target.propagate = old_prop

    @property
    def text(self) -> str:
        self._handler.flush()
        return self.stream.getvalue()


class _Monkeypatch:
    """`setattr`/`setitem` with an undo, which is all the tests ask of it."""

    def __init__(self) -> None:
        self._undo: list = []

    def setattr(self, target, name, value):
        self._undo.append((setattr, target, name, getattr(target, name)))
        setattr(target, name, value)

    def setitem(self, mapping, key, value):
        had = key in mapping
        previous = mapping.get(key)
        self._undo.append(
            (
                lambda m, k, v: (m.__setitem__(k, v) if had else m.pop(k, None)),
                mapping,
                key,
                previous,
            )
        )
        mapping[key] = value

    def undo(self):
        for fn, a, b, c in reversed(self._undo):
            fn(a, b, c)
        self._undo.clear()


# --------------------------------------------------------------------------
# the breakages: each one restores the code as it was before task 36 Part A
# --------------------------------------------------------------------------


@contextlib.contextmanager
def break_store_server_stop():
    """`StoreServer.stop` exactly as it was: close the listener, then wait for
    connections that are not going anywhere."""

    async def old_stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        if self._path.exists():
            self._path.unlink()

    saved = StoreServer.stop
    StoreServer.stop = old_stop
    try:
        yield
    finally:
        StoreServer.stop = saved


@contextlib.contextmanager
def break_shutdown_bound():
    """`Brain.shutdown` with no deadline: the pre-task-36 lifespan teardown,
    which is `await self.stop()` and nothing else."""

    async def old_shutdown(self) -> None:
        await self._teardown()

    saved = app_mod.Brain.shutdown
    app_mod.Brain.shutdown = old_shutdown
    try:
        yield
    finally:
        app_mod.Brain.shutdown = saved


@contextlib.contextmanager
def break_teardown_order():
    """The store closed before the scheduler is stopped."""

    async def wrong_order(self) -> None:
        self._shutdown_step = "stop"
        await self.stop()
        self._shutdown_step = "scheduler"
        if self.scheduler is not None:
            await self.scheduler.stop()

    saved = app_mod.Brain._teardown
    app_mod.Brain._teardown = wrong_order
    try:
        yield
    finally:
        app_mod.Brain._teardown = saved


@contextlib.contextmanager
def break_drain_share():
    """A drain share larger than the whole budget."""
    saved = T.DEFAULT_SHUTDOWN_DRAIN_S
    T.DEFAULT_SHUTDOWN_DRAIN_S = T.DEFAULT_SHUTDOWN_TIMEOUT_S + 1.0
    try:
        yield
    finally:
        T.DEFAULT_SHUTDOWN_DRAIN_S = saved


@contextlib.contextmanager
def break_uvicorn_bound():
    """`serve()` as it was: a `uvicorn.Config` with no
    `timeout_graceful_shutdown`, so `Server.shutdown` waits on `None`."""

    async def old_serve(config):
        import uvicorn

        brain_obj = app_mod.Brain(config)
        app = await brain_obj.start()
        uconfig = uvicorn.Config(app, host="127.0.0.1", port=config.port, ws="auto")
        server = uvicorn.Server(uconfig)
        await server.serve(sockets=[])
        await brain_obj.stop()

    saved = app_mod.serve
    app_mod.serve = old_serve
    try:
        yield
    finally:
        app_mod.serve = saved


@contextlib.contextmanager
def break_the_unit():
    """The unit file as it was on 2026-09-13: TimeoutStopSec=30, no KillMode,
    and the comment that called 30 s generous."""
    text = T.BRAIN_UNIT.read_text(encoding="utf-8")
    text = text.replace("TimeoutStopSec=10", "TimeoutStopSec=30")
    text = "\n".join(
        line for line in text.splitlines()
        if not line.startswith("KillMode=")
        and "21:34:19" not in line
        and "wait_closed" not in line
        and "BRAIN_SHUTDOWN_TIMEOUT_S" not in line
        and "resource_tracker" not in line
        and "bench/36/partA/repro_sigterm.sh" not in line
    )
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="a2-unit-")) / "brain.service"
    tmp.write_text(text, encoding="utf-8")
    saved = T.BRAIN_UNIT
    T.BRAIN_UNIT = tmp
    try:
        yield
    finally:
        T.BRAIN_UNIT = saved


class _OldLineLogger:
    """The pre-task-36 log line: the disconnect with no close code on it."""

    def __init__(self, real, old_format: str, keep: int) -> None:
        self._real, self._old, self._keep = real, old_format, keep

    def info(self, msg, *args, **kwargs):
        if "close %s%s" in msg:
            return self._real.info(self._old, *args[: self._keep], **kwargs)
        return self._real.info(msg, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._real, name)


@contextlib.contextmanager
def break_body_close_log():
    saved = body_server.log
    body_server.log = _OldLineLogger(
        saved, "robot %s disconnected from session %s", 2)
    try:
        yield
    finally:
        body_server.log = saved


@contextlib.contextmanager
def break_voice_close_log():
    saved = voice_server.log
    voice_server.log = _OldLineLogger(
        saved, "voice: socket closed on session %s", 1)
    try:
        yield
    finally:
        voice_server.log = saved


@contextlib.contextmanager
def break_the_shared_constant():
    """The failure the rule is named for: two spellings of one key."""
    saved = body_server.SERVICE_RESTART_CLOSE_CODE
    body_server.SERVICE_RESTART_CLOSE_CODE = 1013
    try:
        yield
    finally:
        body_server.SERVICE_RESTART_CLOSE_CODE = saved


# --------------------------------------------------------------------------

CASES = [
    ("test_the_store_socket_lets_go_of_an_idle_client_on_stop",
     break_store_server_stop, "StoreServer.stop as it was (wait_closed only)"),
    ("test_the_store_socket_ends_the_client_rather_than_waiting_for_it",
     break_store_server_stop, "StoreServer.stop as it was (wait_closed only)"),
    ("test_shutdown_returns_on_its_deadline_when_a_step_never_does",
     break_shutdown_bound, "Brain.shutdown with no deadline"),
    ("test_shutdown_names_the_step_it_reached_on_a_clean_stop",
     break_shutdown_bound, "Brain.shutdown with no deadline (logs nothing)"),
    ("test_the_teardown_stops_the_scheduler_before_the_store",
     break_teardown_order, "the store closed before the scheduler stops"),
    ("test_the_drain_share_fits_inside_the_budget",
     break_drain_share, "a drain share larger than the whole budget"),
    ("test_serve_hands_uvicorn_the_drain_bound",
     break_uvicorn_bound, "serve() with no timeout_graceful_shutdown"),
    ("test_the_units_stop_timeout_is_above_the_brains_own_budget",
     break_the_unit, "the unit as it was: TimeoutStopSec=30"),
    ("test_the_unit_states_its_kill_mode_rather_than_inheriting_it",
     break_the_unit, "the unit as it was: no KillMode line"),
    ("test_the_unit_says_why_the_bound_is_what_it_is",
     break_the_unit, "the unit as it was: the reasons stripped"),
    ("test_the_body_socket_logs_the_close_frames_code",
     break_body_close_log, "the body socket's old log line, with no code"),
    ("test_the_voice_socket_logs_the_close_frames_code",
     break_voice_close_log, "the voice socket's old log line, with no code"),
    ("test_the_close_code_is_one_constant_and_not_two_strings",
     break_the_shared_constant, "body/server.py spelling the code for itself"),
]


def _call(fn):
    kwargs = {}
    params = inspect.signature(fn).parameters
    if "caplog" in params:
        kwargs["caplog"] = _Caplog()
    patch = None
    if "monkeypatch" in params:
        patch = _Monkeypatch()
        kwargs["monkeypatch"] = patch
    try:
        result = fn(**kwargs)
        if inspect.iscoroutine(result):
            asyncio.run(asyncio.wait_for(result, timeout=20.0))
    finally:
        if patch is not None:
            patch.undo()


def main() -> int:
    bad = []
    for name, breakage, what in CASES:
        fn = getattr(T, name)
        print(f"\n=== {name}")
        print(f"    broken with: {what}")
        with breakage():
            try:
                _call(fn)
            except BaseException as exc:  # noqa: BLE001 - every failure counts
                line = traceback.format_exception_only(type(exc), exc)[-1].strip()
                print(f"    FAILED AS IT MUST: {line[:300]}")
            else:
                print("    *** UNEXPECTED PASS -- this check is not trusted ***")
                bad.append(name)
    print(f"\n{len(CASES) - len(bad)}/{len(CASES)} assertions seen to fail.")
    if bad:
        print("NOT SEEN TO FAIL: " + ", ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
