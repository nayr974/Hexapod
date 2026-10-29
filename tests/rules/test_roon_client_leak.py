"""292: one Roon client per core, the old one closed, and the storm counted.

**THE DEFECT THIS FILE REPRODUCES BEFORE IT PINS THE FIX.** `roonapi`'s
`RoonApi.__init__` starts a `_socket_watcher` daemon thread and only
`RoonApi.stop()` ever ends it, and both of this module's construction sites
read `built = adapter or RoonAdapter(host, port, token)` at `origin/main`'s
blob `2b4812c0` -- a NEW adapter per call, and on its first use a new client.
The scrobble job is `*/10` (`brain/mind_loop/briefing_music.py`,
`SCROBBLE_CRON`), so clients accrued on a 600 s clock: one reconnect loop at
05:30:00Z, eight at 06:33Z, 23 cycles a minute between them, every Roon call
inside that refused `Connection is not (yet) ready!` (results 290 section
1.2a, gx10-1, 2026-10-26).

**SO THE READING IS A COUNT OVER TIME AND NOT A COUNT.** A leak that accrues
on a fixed clock is shown by watching the count across several of its
intervals: flat is the fix, one more per interval is the defect.
`test_THE_CLIENT_COUNT_OVER_SIX_INTERVALS` drives both shapes through ONE
harness and ONE counter, so the two columns differ in the code under test and
in nothing else.

**AND THE THING COUNTED IS THE LIBRARY'S OWN OBJECT.** `RoonApi` is swapped on
the installed `roonapi` package, which is where `RoonAdapter.connect` resolves
it, so the arms drive the real `connect()` and the real `close()` and count
the one object whose construction starts a thread and whose `stop()` ends it.
A counter over a stub of our own adapter would have counted our idea of the
leak.
"""

from __future__ import annotations

import inspect

import pytest
import roonapi as roonapi_pkg
from brain.integrations import roon
from brain.integrations.secrets import IntegrationEnv
from roonapi import roonapi as roonapi_mod

HOST, PORT, TOKEN = "core.lan", 9330, "tok-1"

#: SIX, because that is the span the growth was measured over: results 290
#: section 1.2a sampled one reconnect loop at 05:30:00Z and eight at 06:33Z,
#: an hour, and six 600 s intervals is that hour. Not a round number chosen
#: for a loop: fewer than three could not tell a climb from a hiccup, and the
#: arm is cheap enough to run the measured span.
INTERVALS = 6


# ----------------------------------------------------------------- fixtures


@pytest.fixture(autouse=True)
def pristine():
    """The two module singletons and the library's class name, restored.

    This file touches `roon.CLIENTS`, `roon.SOCKET_WATCH` and the module
    attribute `roonapi.roonapi.RoonApiWebSocket`. Any of the three left dirty
    would leak into every later test in the process -- and a leak that looks
    like the fix working is the one this task is about.
    """
    before = roonapi_mod.RoonApiWebSocket
    roon.CLIENTS.reset()
    roon.SOCKET_WATCH.reset()
    try:
        yield
    finally:
        roonapi_mod.RoonApiWebSocket = before
        roon.CLIENTS.reset()
        roon.SOCKET_WATCH.reset()


class Clock:
    """A hand-wound monotonic clock. Seconds, never a date."""

    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def advance(self, seconds: float) -> float:
        self.t += float(seconds)
        return self.t


@pytest.fixture
def made(monkeypatch):
    """Every `RoonApi` this process builds, and whether it was stopped.

    The swap is on the PACKAGE attribute because that is the name
    `RoonAdapter.connect` resolves -- `from roonapi import RoonApi`, inside
    the method, at call time.
    """
    built: list = []

    class CountingRoonApi:
        """The one object that leaks, counted. `stop()` is the only reaper."""

        def __init__(self, appinfo, token, host, port, blocking_init=True):
            self.appinfo, self.token = appinfo, token
            self.host, self.port = host, port
            self.blocking_init = blocking_init
            self.stopped = False
            self.zones = {}
            built.append(self)

        def stop(self) -> None:
            self.stopped = True

    monkeypatch.setattr(roonapi_pkg, "RoonApi", CountingRoonApi)
    return built


def live(made) -> int:
    """Clients still holding a socket watcher: built and not stopped."""
    return sum(1 for api in made if not api.stopped)


def tokened(tmp_path, token: str = TOKEN) -> IntegrationEnv:
    path = tmp_path / "roon.token"
    path.write_text(token, encoding="utf-8")
    return IntegrationEnv(
        {"ROON_CORE": f"{HOST}:{PORT}", roon.TOKEN_FILE_KEY: str(path)},
        path="(test)", exists=True, mode=0o600,
    )


# =========================================================================
# 1. THE COUNT OVER TIME: the defect reproduced, the fix shown flat
# =========================================================================


def _pre_fix_interval(env, zone: str) -> None:
    """ONE interval of the shape `origin/main`'s blob `2b4812c0` had.

    Both construction sites carried `built = adapter or RoonAdapter(host,
    port, token)`, so this is that expression and the use that follows it.
    It is written out rather than reached for, because the production line is
    gone and an arm that cannot state the defect cannot show it was removed.
    """
    adapter = roon.RoonAdapter(HOST, PORT, TOKEN)
    adapter.now_playing(zone)


def _production_interval(env, zone: str) -> None:
    """ONE interval of the shape that shipped: the holder hands out the one."""
    adapter = roon.CLIENTS.get(HOST, PORT, TOKEN)
    adapter.now_playing(zone)


@pytest.mark.parametrize(
    ("shape", "run_interval", "expected"),
    [
        ("pre-fix", _pre_fix_interval, [1, 2, 3, 4, 5, 6]),
        ("production", _production_interval, [1, 1, 1, 1, 1, 1]),
    ],
)
def test_THE_CLIENT_COUNT_OVER_SIX_INTERVALS(made, tmp_path, shape,
                                             run_interval, expected):
    """**THE WHOLE TASK IN ONE READING, AND IT IS A SERIES.**

    One harness, one counter, six intervals, two shapes. The pre-fix column
    is the defect reproduced on code that is no longer in the tree; the
    production column is the fix. A flat count asserted without the climbing
    one beside it would be a number with nothing to be flat against.
    """
    env = tokened(tmp_path)
    counts = []
    for _ in range(INTERVALS):
        run_interval(env, "Kitchen")
        counts.append(live(made))
    assert counts == expected, (shape, counts)
    #: And the total ever built, which is the same reading from the other
    #: side: six constructions against one.
    assert len(made) == expected[-1]


@pytest.mark.asyncio
async def test_THE_SCROBBLER_IS_THE_600_s_CLOCK_AND_IT_HOLDS_ONE_CLIENT(
        made, tmp_path):
    """The accrual path, driven end to end through the production source.

    `now_playing_source`'s inner `source()` is what the `*/10` scrobble job
    calls, and it read `adapter or RoonAdapter(...)`. The token is still read
    on every call -- that late binding is what the Enable click needs -- and
    the client is not rebuilt for it.
    """
    source = roon.now_playing_source(tokened(tmp_path))
    counts = []
    for _ in range(INTERVALS):
        await source("Kitchen")
        counts.append(live(made))
    assert counts == [1] * INTERVALS
    assert roon.CLIENTS.built == 1


def test_THE_FAMILY_BUILDER_HOLDS_ONE_ADAPTER_ACROSS_SIX_BUILDS(made, tmp_path):
    """The other construction site: the family, rebuilt on every up-transition.

    It is counted in ADAPTERS, because the family builder opens no socket --
    the tools do, later. An adapter this holder has released can no longer
    make a client, so the two counts are the same quantity read at different
    moments.
    """
    integration = roon.build(tokened(tmp_path))
    factory = integration.families[roon.FAMILY]
    for _ in range(INTERVALS):
        assert factory()
    assert roon.CLIENTS.built == 1
    assert roon.CLIENTS.live() == 1


def test_NEITHER_CONSTRUCTION_SITE_STILL_BUILDS_ITS_OWN_ADAPTER():
    """**COUNT THE CALL SITES AND READ WHICH BRANCH EACH DRIVES.**

    Naming a fault family does not inoculate; the two sites that carried the
    leak are asserted at the source, so a third one added later with the old
    expression is caught by the shape and not by another storm.
    """
    for fn in (roon.build, roon.now_playing_source):
        body = inspect.getsource(fn)
        assert ".get(host, port, token)" in body, fn.__name__
        #: The pre-fix expression, verbatim. A comment above each site quotes
        #: it, so the test excludes comment lines rather than the whole body.
        code = "\n".join(line for line in body.splitlines()
                         if not line.lstrip().startswith("#"))
        assert "or RoonAdapter(" not in code, fn.__name__


# =========================================================================
# 2. THE OLD CLIENT IS CLOSED, which is the leak in a new place if it is not
# =========================================================================


def test_A_TOKEN_CHANGE_REBUILDS_AND_STOPS_THE_CLIENT_IT_REPLACES(made):
    """Ryan's Enable click, which is the one rebuild that happens in normal life."""
    roon.CLIENTS.get(HOST, PORT, None).now_playing("Kitchen")
    first = made[-1]
    roon.CLIENTS.get(HOST, PORT, TOKEN).now_playing("Kitchen")

    assert len(made) == 2 and first.stopped is True
    assert live(made) == 1
    assert roon.CLIENTS.stopped == 1


def test_THE_SAME_TOKEN_IS_NOT_A_REBUILD(made):
    before = roon.CLIENTS.get(HOST, PORT, TOKEN)
    before.now_playing("Kitchen")
    assert roon.CLIENTS.get(HOST, PORT, TOKEN) is before
    assert len(made) == 1 and roon.CLIENTS.stopped == 0


def test_CLOSE_IS_IDEMPOTENT_AND_SAYS_WHAT_IT_DID(made):
    adapter = roon.RoonAdapter(HOST, PORT, TOKEN)
    assert adapter.close() is False, "nothing connected yet is nothing to stop"
    adapter.now_playing("Kitchen")
    assert adapter.close() is True
    assert made[-1].stopped is True
    assert adapter.close() is False


def test_AN_INJECTED_CLIENT_IS_NOT_STOPPED_BY_OUR_REAPER():
    """A repair does not reach outside the object it is repairing.

    The pairing script and every adapter-level test hand `api=` in; stopping
    one would close a socket this adapter never opened.
    """

    class Theirs:
        stopped = False

        def stop(self):
            type(self).stopped = True

    adapter = roon.RoonAdapter(HOST, PORT, TOKEN, api=Theirs())
    assert adapter.close() is False
    assert Theirs.stopped is False


def test_A_CLIENT_WITH_NO_stop_IS_A_LOGGED_FALSE_AND_NEVER_A_RAISE(made, caplog):
    """`roonapi`'s shape changing must not take the probe down with it."""

    class Shapeless:
        zones: dict = {}

    adapter = roon.RoonAdapter(HOST, PORT, TOKEN)
    adapter._api, adapter._owned = Shapeless(), True
    with caplog.at_level("WARNING", logger="brain.integrations.roon"):
        assert adapter.close() is False
    assert "no stop()" in caplog.text


@pytest.mark.asyncio
async def test_SHUTDOWN_CLOSES_THE_CLIENTS_RATHER_THAN_LEAVING_THREADS(
        made, tmp_path):
    integration = roon.build(tokened(tmp_path))
    roon.CLIENTS.get(HOST, PORT, TOKEN).now_playing("Kitchen")
    assert live(made) == 1
    assert integration.aclose is not None
    await integration.aclose()
    assert live(made) == 0 and roon.CLIENTS.live() == 0


# =========================================================================
# 3. THE DETECTOR: three states where there are three, and a proven subject
# =========================================================================


def test_BEFORE_THE_CLASS_IS_INSTALLED_THE_ANSWER_IS_unreadable_AND_NOT_ZERO():
    """**A FAILED FETCH IS NOT A FACT ABOUT THE BASELINE.**

    Nothing reports a disconnect until the keepalive subclass is bound, so a
    count of zero taken before that is a statement about our own wiring and
    not about the sockets. `reconnects` is None rather than 0 for the same
    reason: a number there reads as "none happened".
    """
    watch = roon.SocketWatch()
    reading = watch.reading()
    assert reading["state"] == roon.STORM_UNREADABLE
    assert reading["reconnects"] is None
    assert reading["why"]


def test_AN_INSTALL_THAT_FAILED_IS_ALSO_unreadable_AND_CARRIES_ITS_REASON():
    watch = roon.SocketWatch()

    class Shapeless:
        RoonApiWebSocket = "not a class"

    assert roon.install_keepalive_fix(Shapeless(), watch=watch) is None
    reading = watch.reading()
    assert reading["state"] == roon.STORM_UNREADABLE
    assert "RoonApiWebSocket" in reading["why"]


def test_INSTALLED_BUT_NO_CLIENT_IS_not_applicable_AND_NOT_no_storm():
    """**A CONTROL WHOSE SUBJECT NEVER EXISTED AGREES WITH EVERY VERDICT.**

    Every box with no Roon core, and every minute before the first probe, is
    this state. Reporting it as "no storm" would make the detector's quiet
    unfalsifiable -- it would read the same on a healthy core, on an absent
    one and on a brain that never dialled out.
    """
    watch = roon.SocketWatch()
    watch.note_install(True)
    reading = watch.reading()
    assert reading["state"] == roon.STORM_NOT_APPLICABLE
    assert reading["clients"] == 0


def test_A_CLIENT_SEEN_TO_CONNECT_IS_WHAT_MAKES_no_storm_A_READING(made):
    """`ok` is reachable only after `connect()` has built one. The proof that
    the subject exists is taken at the one line that opens a socket."""
    watch = roon.SocketWatch()
    watch.note_install(True)
    assert watch.reading()["state"] == roon.STORM_NOT_APPLICABLE
    watch.note_client()
    reading = watch.reading()
    assert reading["state"] == roon.STORM_OK
    assert reading["reconnects"] == 0 and reading["clients"] == 1


def test_THE_PRODUCTION_connect_IS_WHAT_PROVES_THE_SUBJECT(made):
    """And it is the real path that does it, not a test calling note_client."""
    assert roon.SOCKET_WATCH.reading()["state"] == roon.STORM_UNREADABLE
    roon.CLIENTS.get(HOST, PORT, TOKEN).now_playing("Kitchen")
    reading = roon.SOCKET_WATCH.reading()
    assert reading["state"] == roon.STORM_OK
    assert reading["clients"] == 1


@pytest.mark.parametrize(("n", "state"), [
    (roon.STORM_RECONNECTS - 1, roon.STORM_OK),
    (roon.STORM_RECONNECTS, roon.STORM_ACTIVE),
])
def test_THE_THRESHOLD_IS_SEEN_TO_NOT_FIRE_BEFORE_IT_IS_TRUSTED_TO_FIRE(n, state):
    """Eight is the most two concurrent reconnect loops can produce in the
    window (`ceil(60 / 21.014) + 1` each), which is why the threshold is
    nine; the negative arm is the half that makes the positive one mean
    something."""
    clock = Clock()
    watch = roon.SocketWatch(clock=clock)
    watch.note_install(True)
    watch.note_client()
    for _ in range(n):
        watch.note_disconnect()
        clock.advance(1.0)
    assert watch.reading()["state"] == state


def test_THE_WINDOW_IS_A_WINDOW_AND_OLD_CYCLES_LEAVE_IT():
    clock = Clock()
    watch = roon.SocketWatch(clock=clock)
    watch.note_install(True)
    watch.note_client()
    for _ in range(roon.STORM_RECONNECTS):
        watch.note_disconnect()
    assert watch.reading()["state"] == roon.STORM_ACTIVE
    clock.advance(roon.STORM_WINDOW_S + 1.0)
    reading = watch.reading()
    assert reading["state"] == roon.STORM_OK and reading["reconnects"] == 0
    #: The boot-wide total is NOT a window and never falls.
    assert reading["disconnects"] == roon.STORM_RECONNECTS


def test_clear_window_DOES_NOT_CLEAR_THE_COUNTER_THAT_SHOWS_THE_REPAIR_RAN():
    watch = roon.SocketWatch()
    watch.note_install(True)
    watch.note_client()
    watch.note_disconnect()
    watch.clear_window()
    reading = watch.reading()
    assert reading["reconnects"] == 0 and reading["disconnects"] == 1


def test_A_STORM_IS_REPORTED_EVEN_IF_NO_CLIENT_WAS_EVER_COUNTED():
    """The positive observation needs no corroboration; only the negative
    claim does. Ordering `not_applicable` first would have let nine cycles
    read as "nothing to watch"."""
    watch = roon.SocketWatch()
    watch.note_install(True)
    for _ in range(roon.STORM_RECONNECTS):
        watch.note_disconnect()
    assert watch.reading()["state"] == roon.STORM_ACTIVE


def test_EVERY_STATE_THE_DETECTOR_CAN_RETURN_IS_DECLARED():
    assert set(roon.STORM_STATES) == {
        roon.STORM_OK, roon.STORM_UNREADABLE,
        roon.STORM_NOT_APPLICABLE, roon.STORM_ACTIVE,
    }


# =========================================================================
# 4. THE SOCKET THE COUNT COMES FROM, driven against the installed class
# =========================================================================


def test_OUR_OWN_REAPING_IS_NOT_COUNTED_AS_A_FLAP():
    """**OR THE DETECTOR FEEDS ITSELF.** The rebuild stops clients, and a
    stopped socket that counted as a disconnect would push the next window
    towards the threshold the rebuild was the answer to.

    The discriminator is the library's own: `RoonApiWebSocket.run` sets
    `failed_state` True only on the branch that logs `Session unexpectedly
    disconnected!`; a socket we stopped took the `_exit` branch.
    """
    watch = roon.SocketWatch()

    class Base:
        def __init__(self):
            self.failed_state = False

        def run(self):
            return "ran"

    cls = roon.keepalive_safe_socket_class(Base, watch=watch)
    socket = cls()
    assert socket.run() == "ran"
    assert watch.disconnects == 0

    socket.failed_state = True
    socket.run()
    assert watch.disconnects == 1


def test_THE_INSTALLED_CLASS_STILL_SETS_failed_state_ON_THE_UNEXPECTED_BRANCH():
    """The premise, read in the installed package rather than quoted.

    If upstream renames this flag the counter silently reads zero for ever,
    which is the instrument-sharing-its-subject's-boundary fault; this arm is
    the ground truth that keeps the absence meaningful.
    """
    from roonapi import roonapisocket

    src = inspect.getsource(roonapisocket.RoonApiWebSocket.run)
    assert "Session unexpectedly disconnected!" in src
    assert "self.failed_state = True" in src
    assert "if not self._exit:" in src


def test_THE_INSTALLER_IS_WHAT_MAKES_THE_DETECTOR_READABLE(pristine=None):
    """And it is the production installer, not a test flipping a flag."""
    watch = roon.SocketWatch()
    assert watch.reading()["state"] == roon.STORM_UNREADABLE
    assert roon.install_keepalive_fix(watch=watch) is not None
    watch.note_client()
    assert watch.reading()["state"] == roon.STORM_OK


def test_A_RECONNECT_ON_THE_INSTALLED_LIBRARY_REACHES_THE_COUNTER():
    """The seam end to end: the class the library will build on its NEXT
    reconnect is ours, and its unexpected death reaches the watch.

    222's arm proves the rebinding survives a reconnect; this one proves the
    count rides on the same object, which is why the detector does not need
    a second seam of its own.
    """
    watch = roon.SocketWatch()
    installed = roon.install_keepalive_fix(watch=watch)
    assert installed is roonapi_mod.RoonApiWebSocket
    socket = installed.__new__(installed)
    socket.failed_state = True
    with pytest.raises(AttributeError):
        #: `run()` dies on a socket that was never constructed -- which is
        #: the point of the `finally`: a thread that ends for any reason
        #: ended, and the library's own flag says whether it was expected.
        socket.run()
    assert watch.disconnects == 1


# =========================================================================
# 5. THE SWEEP: rebuild once, then hold, then stop, and one row each time
# =========================================================================


class Store:
    """The ledger, as much of it as this path uses."""

    def __init__(self, *, fail: bool = False) -> None:
        self.rows: list[dict] = []
        self.fail = fail

    def append(self, table, row, *, writer):
        if self.fail:
            raise RuntimeError("the store is down")
        self.rows.append({"table": table, "writer": writer, **row})

    def events(self) -> list[str]:
        return [r["json"]["action"] for r in self.rows]


def _storm(watch) -> None:
    watch.note_install(True)
    watch.note_client()
    for _ in range(roon.STORM_RECONNECTS):
        watch.note_disconnect()


def test_A_QUIET_SWEEP_WRITES_NOTHING_AND_INVENTS_NO_VERDICT(made):
    watch = roon.SocketWatch()
    clients = roon.RoonClients(watch=watch)
    store = Store()
    watch.note_install(True)
    watch.note_client()
    reading = clients.sweep(store=store)
    assert reading["state"] == roon.STORM_OK and reading["action"] == ""
    assert store.rows == []


def test_A_STORM_REBUILDS_ONCE_AND_WRITES_ONE_COUNTABLE_ROW(made):
    clock = Clock()
    watch = roon.SocketWatch(clock=clock)
    clients = roon.RoonClients(watch=watch, clock=clock)
    store = Store()

    first = clients.get(HOST, PORT, TOKEN)
    first.now_playing("Kitchen")
    _storm(watch)

    reading = clients.sweep(store=store)
    assert reading["state"] == roon.STORM_ACTIVE
    assert reading["action"] == roon.STORM_ACTION_REBUILT
    assert made[0].stopped is True, "the client it replaced is CLOSED"
    assert clients.live() == 0, "and the next caller builds the one"
    assert clients.get(HOST, PORT, TOKEN) is not first

    assert len(store.rows) == 1
    row = store.rows[0]
    assert row["table"] == "ledger" and row["source"] == roon.STORM_SOURCE
    assert row["json"]["event"] == roon.STORM_EVENT
    assert row["json"]["reconnects"] == roon.STORM_RECONNECTS
    assert row["json"]["window_s"] == roon.STORM_WINDOW_S
    assert row["json"]["action"] == roon.STORM_ACTION_REBUILT


def test_THE_REBUILD_CLEARS_THE_WINDOW_SO_IT_DOES_NOT_TRIP_ON_ITS_OWN_REPAIR(made):
    clock = Clock()
    watch = roon.SocketWatch(clock=clock)
    clients = roon.RoonClients(watch=watch, clock=clock)
    clients.get(HOST, PORT, TOKEN).now_playing("Kitchen")
    _storm(watch)
    clients.sweep(store=Store())
    assert watch.reading()["reconnects"] == 0


def test_A_SECOND_STORM_INSIDE_THE_HOLD_STOPS_TRYING_AND_SAYS_SO(made):
    """One rebuild per hold. A second storm inside it is a storm the rebuild
    did not cure, so the adapter stops and the Self block says the music is
    unreliable rather than silently rebuilding for ever."""
    clock = Clock()
    watch = roon.SocketWatch(clock=clock)
    clients = roon.RoonClients(watch=watch, clock=clock)
    store, status = Store(), roon.IntegrationStatus(name=roon.NAME)

    clients.get(HOST, PORT, TOKEN).now_playing("Kitchen")
    _storm(watch)
    assert clients.sweep(store=store, status=status)["action"] == (
        roon.STORM_ACTION_REBUILT)

    clock.advance(roon.STORM_HOLD_S - 1.0)
    _storm(watch)
    second = clients.sweep(store=store, status=status)
    assert second["action"] == roon.STORM_ACTION_HALTED
    assert clients.halted is True and clients.rebuilds == 1
    assert status.line == roon.STORM_HALTED_LINE
    assert store.events() == [roon.STORM_ACTION_REBUILT, roon.STORM_ACTION_HALTED]

    #: And it stops writing, because `ledger` is never pruned and one row per
    #: sweep for ever is a worse instrument than one row per decision.
    _storm(watch)
    assert clients.sweep(store=store, status=status)["action"] == (
        roon.STORM_ACTION_HALTED)
    assert len(store.rows) == 2


def test_A_STORM_AFTER_THE_HOLD_HAS_RUN_OUT_IS_REBUILT_AGAIN(made):
    clock = Clock()
    watch = roon.SocketWatch(clock=clock)
    clients = roon.RoonClients(watch=watch, clock=clock)
    store = Store()

    clients.get(HOST, PORT, TOKEN).now_playing("Kitchen")
    _storm(watch)
    clients.sweep(store=store)

    clock.advance(roon.STORM_HOLD_S + 1.0)
    clients.get(HOST, PORT, TOKEN).now_playing("Kitchen")
    _storm(watch)
    assert clients.sweep(store=store)["action"] == roon.STORM_ACTION_REBUILT
    assert clients.rebuilds == 2 and clients.halted is False


def test_A_STORE_THAT_REFUSES_THE_ROW_DOES_NOT_COST_THE_REBUILD(made, caplog):
    clock = Clock()
    watch = roon.SocketWatch(clock=clock)
    clients = roon.RoonClients(watch=watch, clock=clock)
    clients.get(HOST, PORT, TOKEN).now_playing("Kitchen")
    _storm(watch)
    with caplog.at_level("WARNING", logger="brain.integrations.roon"):
        assert clients.sweep(store=Store(fail=True))["action"] == (
            roon.STORM_ACTION_REBUILT)
    assert roon.STORM_EVENT in caplog.text
    assert made[0].stopped is True


@pytest.mark.asyncio
async def test_THE_PROBE_RUNS_THE_SWEEP_AND_THE_SWEEP_NEVER_FAILS_THE_PROBE(
        made, tmp_path):
    """The heartbeat the detector rides. A detector that can fail a probe is
    a detector that can withdraw the music tools."""
    seen: list[str] = []

    class Exploding(roon.RoonClients):
        def sweep(self, **kwargs):
            seen.append("swept")
            raise RuntimeError("the detector is broken")

    async def answers(host, port):
        class Writer:
            def close(self): ...

            async def wait_closed(self): ...

        return object(), Writer()

    integration = roon.build(tokened(tmp_path), connect=answers,
                             clients=Exploding())
    outcome = await integration.probe()
    assert outcome.ok is True
    assert seen == ["swept"]


# =========================================================================
# 6. A PREMISE OF THE BRIEF, RE-READ AGAINST ORIGIN AND CORRECTED
# =========================================================================


@pytest.mark.asyncio
async def test_THE_FAMILY_BUILDER_RUNS_ON_A_TRANSITION_NOT_ON_EVERY_PROBE(
        made, tmp_path):
    """**292's amendment names the wrong one of the two sites.**

    It reads "each probe builds the family again through `_family` and
    `RoonAdapter(host, port, token)`". `IntegrationRunner.apply` calls
    `_register` only under `outcome.ok and not self.registered`, and
    `registered` goes True on the first success, so a steadily reachable core
    builds the family ONCE and not once per 600 s. The 600 s clock the leak
    actually accrued on is the SCROBBLE job (`*/10`), whose source built an
    adapter on every call -- the arm above. The family site leaked too, once
    per down-to-up transition, and the holder closes both.

    Driven rather than argued, because a correction is checked like a claim.
    """
    from brain.integrations.base import IntegrationRunner
    from brain.tools import ToolRegistry

    answers = {"ok": True}

    async def connect(host, port):
        if not answers["ok"]:
            raise ConnectionRefusedError("Connect call failed")

        class Writer:
            def close(self): ...

            async def wait_closed(self): ...

        return object(), Writer()

    integration = roon.build(tokened(tmp_path), connect=connect)
    factory = integration.families[roon.FAMILY]
    builds: list[int] = []
    integration.families = {
        roon.FAMILY: lambda: (builds.append(1), factory())[1]
    }
    runner = IntegrationRunner(integration, registry=ToolRegistry())

    for _ in range(INTERVALS):
        assert (await runner.probe_once()).reachable is True
    assert len(builds) == 1, "one registration, not one per probe"

    answers["ok"] = False
    assert (await runner.probe_once()).reachable is False
    answers["ok"] = True
    assert (await runner.probe_once()).reachable is True
    assert len(builds) == 2, "a down-to-up transition is the second build"
    #: AND IT IS STILL ONE CLIENT: the second registration got the held one.
    assert roon.CLIENTS.built == 1
