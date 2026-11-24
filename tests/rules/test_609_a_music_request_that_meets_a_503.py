"""BRIEF 609: a music request that meets a 503.

`personality.md` section 3 (the turn: tools). STEP 1 on gx10-1 since 11-17:
15 Roon tool calls, every one an inner-life pass's (12 ok, 2 `no_results`, 1
`heading_missing`), none of his and none a 503. The only 503s were two
WebSocket handshakes on 2026-11-22 (01:17:25Z, 01:17:48Z) made by `roonapi`'s
own reconnect thread while the CORE restarted, 9 min after the brain's start;
that 68 s outage wrote one set of WARNING and ERROR lines per 21 s reconnect.
And `RoonApi.__init__` starts its reconnect thread only after its blocking wait
for registration, so a FIRST socket that meets a 503 is never retried.

THE WIRING UNDER TEST:

* `roon.paced_api_class`: the library's reconnect replaced by one that starts
  with the first socket, is woken by the socket's end, and waits by the
  outage's pressure (`roon.RoonOutage`: `OUTAGE_W` per failed attempt,
  halving every `OUTAGE_HL_S`, the next attempt `RETRY_S` x pressure away);
  ONE WARNING per outage, when its pressure reaches `OUTAGE_WARN`; the
  library's per-cycle lines are INFO (`roon.LibraryLines`).
* `RoonAdapter.wait_ready`: his call waits on the route's own readiness; a
  route still down is a plain `roon.REASON_UNREACHABLE` result to the model:
  it could not reach the music system, nothing was played, and never to say
  that music is playing. The model words it.
* Decision 216: a Roon call under a deferrable scope (an inner-life pass's)
  and the scrobble's reading are tracked (`web.deferrable_read`) and cancelled
  by `ModelGateway.abort_deferrable` when a reply becomes certain; his own is
  not.

DOUBLES ONLY: an adapter double, a class with `roonapi.RoonApi`'s reconnect
shape, a scripted model gateway, a real `Store` under tmp_path. Nothing
reaches a Roon core, a bridge or the network; nothing plays.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from types import SimpleNamespace

import pytest
from brain.gateway import TextDelta, ToolCallDelta, UsageDelta, deferrable
from brain.integrations import roon
from brain.integrations.base import IntegrationStatus
from brain.mind_loop import briefing_music
from brain.scheduler.hold import SpeechHold
from brain.store import Store
from brain.tools import ToolContext, ToolRegistry, web
from brain.turn import ManualClock, RunEngine, Turn

from tests.rules.test_608_a_search_or_fetch_that_fails_does_not_end_the_looking import (
    _coming,
    gateway,
)

#: Literals, so the module collects and its arms fail on the pre-609 code.
COULD_NOT_REACH = "could not reach the music system"
NOTHING_PLAYED = "Nothing was played"
NEVER_CLAIM = "never say that music is playing"
BLOCK_S = 3.0


@pytest.fixture(autouse=True)
def library_restored():
    """`RoonAdapter.connect` installs the keepalive fix, which REBINDS a name
    inside `roonapi`, and the library-line filter on two loggers. Both are
    put back, so nothing here leaks into a later file in the process."""
    from roonapi import roonapi as roonapi_mod

    before = roonapi_mod.RoonApiWebSocket
    try:
        yield
    finally:
        roonapi_mod.RoonApiWebSocket = before
        for name in ("roonapi", "websocket"):
            logging.getLogger(name).removeFilter(roon.LIBRARY_LINES)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-609.db") as handle:
        yield handle


# --------------------------------------------------------------- doubles


class DownAdapter:
    """The adapter while the core answers 503: its link reads unlinked, and a
    call that reaches the client raises the link's error, as
    `RoonAdapter.connect` does on a construction that has not registered."""

    def __init__(self, why: str = roon.STARTING_WHY) -> None:
        self.why = why
        self.calls: list[str] = []

    def link(self):
        return {"state": roon.LINK_UNLINKED, "why": self.why}

    def wait_ready(self, wait_s=roon.REGISTER_WAIT_S):
        self.calls.append(f"wait_ready:{wait_s:g}")
        return self.link()

    def zone_names(self):
        self.calls.append("zone_names")
        raise roon.LinkError(roon.LINK_UNLINKED, self.why)

    def play_music(self, *args, **kwargs):  # pragma: no cover - never reached
        self.calls.append("play_music")
        raise AssertionError("nothing plays against a 503")


class SlowAdapter:
    """An adapter whose search is under way until released (a thread)."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()

    def link(self):
        return {"state": roon.LINK_LINKED, "why": ""}

    def wait_ready(self, wait_s=roon.REGISTER_WAIT_S):
        del wait_s
        return self.link()

    def zone_names(self):
        return ["Office"]

    def search(self, zone, query, kind, limit, marks=None):
        del zone, query, kind, limit, marks
        self.entered.set()
        self.release.wait(5.0)
        return [{"title": "Harvest", "key": "k1"}]


def transport(adapter) -> dict:
    return {t.name: t for t in roon.build_transport(
        IntegrationStatus(name="roon"), "h:9330", adapter)}


class ScriptedGateway:
    """Pass k of `script` is what the k-th request streams; the last repeats."""

    def __init__(self, script) -> None:
        self.script = [list(p) for p in script]
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.script[min(len(self.requests), len(self.script)) - 1])

    async def _run(self, deltas):
        for delta in deltas:
            yield delta
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=5)

    async def aclose(self) -> None:
        pass


class Sink:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append(dict(frame))

    def spoken(self) -> str:
        return "".join(f["text"] for f in self.frames if f["type"] == "assistant_delta")


PLAY = ToolCallDelta(id="", name="roon_play_music", arguments_json=json.dumps(
    {"zone": "Office", "query": "Harvest Neil Young", "type": "album"}))


# ---------------- (1) his play request against a 503 gets a plain result


@pytest.mark.asyncio
async def test_his_play_request_against_a_503_gets_a_plain_unreachable_result(store):
    """His turn: the model calls `roon_play_music` and the core answers 503.
    What the model is handed for its reply is a plain failure: unreachable,
    could not reach the music system, nothing played, never claim it plays.
    RED on pre-609 code: the result was `library` with the exception's text,
    which says none of that."""
    adapter = DownAdapter()
    gate = ScriptedGateway([[TextDelta(text="Let me put that on. "), PLAY],
                            [TextDelta(text="Sorry, I couldn't reach the music system.")]])
    sink = Sink()
    engine = RunEngine(store=store, gateway=gate, broadcast=sink,
                       clock=ManualClock(1_000.0),
                       tools=ToolRegistry(list(transport(adapter).values())))
    await engine.submit(Turn(text="play Harvest by Neil Young in the office"))
    await engine.settle()

    assert "play_music" not in adapter.calls, "nothing plays against a 503"
    #: The readiness gate answered; the client was not dialled behind it.
    assert "zone_names" not in adapter.calls
    (result,) = [m for m in gate.requests[1].messages if m.get("role") == "tool"]
    body = json.loads(result["content"].split("\n")[0])
    assert body["ok"] is False and body["reason"] == roon.REASON_UNREACHABLE
    assert "played" not in body and "say" not in body
    assert COULD_NOT_REACH in body["text"] and NOTHING_PLAYED in body["text"]
    assert NEVER_CLAIM in body["text"] and "503" in body["error"]
    #: The model words it; the engine adds nothing of its own.
    assert sink.spoken() == "Let me put that on. Sorry, I couldn't reach the music system."
    #: His call waited on the route's own readiness, for the bounded wait.
    assert adapter.calls[0] == f"wait_ready:{roon.REGISTER_WAIT_S:g}"


@pytest.mark.asyncio
async def test_the_unreachable_refusal_is_a_declared_slug_and_names_the_503():
    got = await transport(DownAdapter())["roon_play_music"].executor(
        {"zone": "Office", "query": "Harvest", "type": "album"}, ToolContext())
    assert got["ok"] is False and got["reason"] == roon.REASON_UNREACHABLE
    assert roon.REASON_UNREACHABLE in roon.REFUSAL_REASONS
    assert "503" in got["error"] and NOTHING_PLAYED in got["text"]


@pytest.mark.asyncio
async def test_a_link_lost_between_the_gate_and_the_call_is_unreachable_too():
    """The gate read linked and the client then refused: the call's own
    `LinkError` is the same plain result, never `library`."""

    class Dropped(DownAdapter):
        def wait_ready(self, wait_s=roon.REGISTER_WAIT_S):
            del wait_s
            return {"state": roon.LINK_LINKED, "why": ""}

    got = await transport(Dropped())["roon_play_music"].executor(
        {"zone": "Office", "query": "Harvest", "type": "album"}, ToolContext())
    assert got["reason"] == roon.REASON_UNREACHABLE and COULD_NOT_REACH in got["text"]


# ---------------- (2) a 503 while coming up is retried by the route's readiness


class Core:
    """What the doubled socket meets on each attempt: '503' or 'ok'."""

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.attempts = 0
        #: Cycles of the library's own fixed-period watcher.
        self.library_cycles = 0

    def answer(self) -> str:
        self.attempts += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


class Sock:
    """`RoonApiWebSocket`'s state the client reads, and its end."""

    def __init__(self) -> None:
        self.connected = False
        self.failed_state = False

    def end(self, why: str = roon.STARTING_WHY) -> None:
        """The socket thread's end, as `KeepaliveSafeRoonSocket.run` reports
        it: the library's line, `failed_state`, then the client's hook."""
        logging.getLogger("roonapi").warning("Session unexpectedly disconnected!")
        self._hexapod_why = why
        self.connected = False
        self.failed_state = True
        ended = getattr(self, "_hexapod_ended", None)
        if callable(ended):
            ended(self)


class LibraryShape:
    """`roonapi.RoonApi`'s reconnect SHAPE and only that (0.1.6,
    `roonapi.py:800-818` and `:1003-1014`): `__init__` opens the first socket,
    blocks until registered, and only THEN starts `_socket_watcher`, which
    polls `failed_state` and opens another socket after its fixed wait,
    logging its WARNING each cycle. The double gives up blocking after
    `BLOCK_S` so a pre-fix run fails rather than hangs."""

    core: Core
    lib_wait_s = 0.02

    def __init__(self, appinfo, token, host, port, blocking_init=True):
        del appinfo, blocking_init
        self.token = token
        self._exit = False
        self.ready = False
        self._host, self._port = host, port
        self._zones: dict = {}
        self._roonsocket = None
        self._server_setup(host, port)
        give_up = time.monotonic() + BLOCK_S
        while not self.ready and not self._exit:
            if time.monotonic() > give_up:
                raise TimeoutError("the double's registration never came")
            time.sleep(0.005)
        threading.Thread(target=self._socket_watcher, daemon=True).start()

    @property
    def zones(self):
        return self._zones

    def _server_setup(self, host, port):
        del host, port
        sock = Sock()
        self._roonsocket = sock
        if self.core.answer() == "ok":
            sock.connected = True
            self._server_registered({"token": self.token})
        else:
            sock.end()

    def _server_registered(self, reginfo):
        del reginfo
        self.ready = True

    def _socket_watcher(self):
        while not self._exit:
            if self._roonsocket is not None and self._roonsocket.failed_state:
                self.core.library_cycles += 1
                logging.getLogger("roonapi").warning(
                    "Socket connection lost! Will try to reconnect in 20s")
                time.sleep(self.lib_wait_s)
                if not self._exit:
                    self._server_setup(self._host, self._port)
            time.sleep(0.005)

    def stop(self):
        self._exit = True


@pytest.fixture
def fast(monkeypatch):
    """The pressure's unit wait, shortened so an outage of many attempts
    runs in a moment. The pressure, its weight and its half-life are as
    shipped."""
    monkeypatch.setattr(roon, "RETRY_S", 0.005)


def library(core: Core) -> type:
    return type("LibraryShapeFor", (LibraryShape,), {"core": core})


def _loud(caplog) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_a_first_socket_that_meets_a_503_is_retried_and_is_not_a_fault(fast, caplog):
    """The brain starts while the core is still coming up: its first two
    handshakes answer 503. RED on pre-609 code: the library's reconnect
    starts only after registration, so the first socket was never retried and
    the client never connected."""
    caplog.set_level(logging.INFO)
    core = Core("503", "503", "ok")
    adapter = roon.RoonAdapter("h", 9330, "t", api_class=library(core),
                               register_wait_s=2.0)
    try:
        api = adapter.connect()
        assert api.ready and core.attempts == 3
        assert adapter.link()["state"] == roon.LINK_LINKED
        assert _loud(caplog) == [], caplog.text
    finally:
        adapter.close()


def test_his_call_waits_on_the_routes_readiness_while_it_comes_up(fast):
    core = Core("503", "ok")
    adapter = roon.RoonAdapter("h", 9330, "t", api_class=library(core),
                               register_wait_s=0.0)
    try:
        assert adapter.wait_ready(2.0)["state"] == roon.LINK_LINKED
    finally:
        adapter.close()


# ----------------------------- (3) an outage of many polls logs one WARNING


def _until(pred, wait_s: float = 3.0) -> bool:
    end = time.monotonic() + wait_s
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.002)
    return pred()


def test_an_outage_of_many_polls_logs_one_warning(fast, caplog):
    """Linked, then the core goes away and answers every attempt 503. RED on
    pre-609 code: the library's watcher logged its WARNING on every cycle,
    and each socket's end another."""
    caplog.set_level(logging.INFO)
    core = Core("ok")
    adapter = roon.RoonAdapter("h", 9330, "t", api_class=library(core),
                               register_wait_s=2.0)
    try:
        api = adapter.connect()
        caplog.clear()
        core.answers = ["503"]
        before = core.attempts
        api._roonsocket.end("[Errno 104] Connection reset by peer")
        assert _until(lambda: core.attempts - before >= 12)
        assert adapter.link()["state"] == roon.LINK_UNLINKED
        assert _until(lambda: len(_loud(caplog)) >= 1)
        loud = _loud(caplog)
        assert len(loud) == 1, [r.getMessage() for r in loud]
        assert "has not answered" in loud[0].getMessage()

        core.answers = ["ok"]
        assert _until(lambda: adapter.link()["state"] == roon.LINK_LINKED)
        #: The line follows the state on the reconnect's own thread
        #: (`RoonOutage.ready` logs after it releases its lock), so it is
        #: waited for, not read the instant the link reads linked.
        assert _until(lambda: any("answered again" in r.getMessage()
                                  for r in caplog.records)), caplog.text

        #: A second outage is a second WARNING, and only one.
        core.answers = ["503"]
        mark = core.attempts
        api._roonsocket.end()
        assert _until(lambda: core.attempts - mark >= 8)
        assert _until(lambda: len(_loud(caplog)) >= 2)
        assert len(_loud(caplog)) == 2, caplog.text
        #: Every attempt was the paced reconnect's: the library's fixed one
        #: never ran.
        assert core.library_cycles == 0
    finally:
        adapter.close()


def test_the_down_route_is_asked_less_often_as_its_pressure_grows():
    """The back-off is pressure: each failed attempt adds `OUTAGE_W`, and the
    next one is `RETRY_S` x the pressure away; an answer clears it."""
    now = [0.0]
    outage = roon.RoonOutage("h:9330", clock=lambda: now[0], retry_s=20.0)
    waits = []
    for _ in range(4):
        waits.append(outage.failed(roon.STARTING_WHY))
        now[0] += waits[-1]
    assert waits[0] == pytest.approx(20.0)
    assert waits == sorted(waits) and waits[-1] > 2 * waits[0]
    outage.ready()
    assert not outage.down() and outage.failed("x") == pytest.approx(20.0)


def test_a_come_up_that_answers_soon_stays_under_the_warning(caplog):
    """The 11-22 shape: a reset and two 503s, then an answer: no WARNING."""
    caplog.set_level(logging.INFO)
    now = [0.0]
    outage = roon.RoonOutage("h:9330", clock=lambda: now[0])
    for why in ("[Errno 104] Connection reset by peer", roon.STARTING_WHY,
                roon.STARTING_WHY):
        now[0] += outage.failed(why)
    assert outage.pressure() < roon.OUTAGE_WARN
    outage.ready()
    assert _loud(caplog) == []


def test_the_librarys_per_cycle_lines_are_info():
    roon.quiet_library_lines()
    record = logging.LogRecord("roonapi", logging.WARNING, __file__, 1,
                               "Session unexpectedly disconnected!", None, None)
    assert roon.LIBRARY_LINES.filter(record) and record.levelno == logging.INFO
    other = logging.LogRecord("roonapi", logging.WARNING, __file__, 1,
                              "something new", None, None)
    assert roon.LIBRARY_LINES.filter(other) and other.levelno == logging.WARNING
    #: `websocket` belongs to other users too: only a Roon socket's thread.
    ws = logging.LogRecord("websocket", logging.ERROR, __file__, 1, "goodbye", None, None)
    assert roon.LIBRARY_LINES.filter(ws) and ws.levelno == logging.ERROR


# ------------------- (4) a poll under way is aborted when reply_coming rises


@pytest.mark.asyncio
async def test_a_roon_poll_under_way_is_aborted_when_reply_coming_rises():
    """An inner-life pass's `roon_search` is under way (every Roon call since
    11-17 was one). RED on pre-609 code: nothing tracked it, the abort did
    not reach it, and the pass never knew it had lost its call."""
    hold = SpeechHold()
    gate = gateway(hold)
    adapter = SlowAdapter()
    search = transport(adapter)["roon_search"]
    try:
        with deferrable.deferrable("inner_life pass", nested=True) as scope:
            task = asyncio.ensure_future(search.executor(
                {"zone": "Office", "query": "Harvest", "type": "album"},
                ToolContext(gateway=gate)))
            for _ in range(400):
                if adapter.entered.is_set():
                    break
                await asyncio.sleep(0.005)
            assert adapter.entered.is_set()
            stopped = _coming(hold, gate)
            got = await asyncio.wait_for(task, 1.0)
    finally:
        adapter.release.set()
    assert "roon_search" in stopped and scope.lost == ["roon_search"]
    assert got["ok"] is False and got["aborted"] == web.ABORTED_FOR_REPLY


@pytest.mark.asyncio
async def test_his_own_music_request_is_not_aborted_by_his_reply():
    hold = SpeechHold()
    gate = gateway(hold)
    adapter = SlowAdapter()
    search = transport(adapter)["roon_search"]
    with deferrable.outside():
        task = asyncio.ensure_future(search.executor(
            {"zone": "Office", "query": "Harvest", "type": "album"},
            ToolContext(gateway=gate)))
        for _ in range(400):
            if adapter.entered.is_set():
                break
            await asyncio.sleep(0.005)
    stopped = _coming(hold, gate)
    adapter.release.set()
    got = await asyncio.wait_for(task, 2.0)
    assert "roon_search" not in stopped
    assert got["ok"] is True and got["results"][0]["title"] == "Harvest"


@pytest.mark.asyncio
async def test_the_brains_own_call_does_not_wait_on_a_route_that_is_down():
    adapter = DownAdapter()
    with deferrable.deferrable("inner_life pass", nested=True):
        got = await transport(adapter)["roon_zones"].executor({}, ToolContext())
    assert adapter.calls == ["wait_ready:0"] and got["reason"] == roon.REASON_UNREACHABLE


class Source:
    """The scrobbler's source: the first read is under way until cancelled."""

    def __init__(self) -> None:
        self.asked = 0
        self.entered = asyncio.Event()
        self.cancelled = False

    async def __call__(self, zone):
        self.asked += 1
        if self.asked == 1:
            self.entered.set()
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                self.cancelled = True
                raise
        return {"state": "playing", "title": "Harvest", "artist": "Neil Young",
                "album": "", "zone": zone}


@pytest.mark.asyncio
async def test_a_scrobble_under_way_is_aborted_and_read_again_after_the_reply(store):
    """RED on pre-609 code: the scrobble's read was nobody's deferrable work,
    so the abort did not reach it."""
    store.set("state", briefing_music.ROON_STATE, {"json": {
        "name": "roon", "reachable": True, "detail": "h:9330 answered"}},
        writer="brain.integrations")
    hold = SpeechHold()
    gate = gateway(hold)
    source = Source()
    mind = SimpleNamespace(store=store, now=time.time, gateway=gate)
    jobs = briefing_music.MusicJobs(mind, briefing_music.MusicConfig(), source=source)

    tick = asyncio.ensure_future(jobs.tick_scrobble())
    await asyncio.wait_for(source.entered.wait(), 1.0)
    stopped = _coming(hold, gate)
    for _ in range(20):
        await asyncio.sleep(0)
    assert briefing_music.SCROBBLE_JOB in stopped and source.cancelled
    assert not tick.done(), "it waits out the reply, it is not dropped"
    hold.reply_over("r-his-reply")
    outcome = await asyncio.wait_for(tick, 2.0)
    assert source.asked == 2 and outcome["status"] == "scrobbled"


def test_the_installed_roonapi_is_paced_not_passed_through():
    """The three names the paced class overrides are the installed library's,
    so an upgrade that renames one goes red here instead of leaving the
    library's fixed reconnect silently in place."""
    from roonapi import RoonApi

    paced = roon.paced_api_class(RoonApi)
    assert paced is not RoonApi and issubclass(paced, RoonApi)
    for name in ("_server_setup", "_socket_watcher", "_server_registered"):
        assert callable(getattr(RoonApi, name, None)), name
        assert getattr(paced, name) is not getattr(RoonApi, name), name
    assert roon.paced_api_class(paced) is paced
