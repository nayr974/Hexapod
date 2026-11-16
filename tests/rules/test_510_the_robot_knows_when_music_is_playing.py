"""BRIEF 510: the robot knows when music is playing again.

`personality.md` section 2 (what the robot perceives: the music) and section 3.

STEP 0 (gx10-1, read-only, 2026-11-16 22:26Z). The link did NOT drop and was
NOT refused: on every boot from 2026-11-08 17:30Z to 2026-11-16 22:20Z
`websocket: Websocket connected` follows the first scrobble tick, the boot
probe reads `roon registered`, `state.integration.roon` reads reachable, the
two socket resets (11-11, 11-14) reconnected inside 21 s, and `roon_zones`
answered live, changing zone state on 11-11 and 11-14. Every tick read the
Office zone as `stopped` (`state.mind.music.last_check`). "Fix You" was
overheard 20:11:42Z..20:11:59Z (turns 28141-28144) and the ticks fired at
20:10:00Z and 20:20:00Z: a five-minute track between two ten-minute samples.
The fault is the code's: the scrobbler SAMPLED the zone every ten minutes
(`*/10`) from the client's cached zone dict, and never listened to the zone
subscription the client already holds, so any track shorter than the gap
between two ticks, or any play that started and stopped between them, was
never seen. Nothing for Ryan to do at Roon.

THE WIRING UNDER TEST: `roon.now_playing_source` (the tick: the core's own
`get_zones`, asked, not the cache) -> `RoonAdapter.ask_zones` / `.link()` ->
`source.link()` -> `MusicJobs.tick_scrobble` (skip reason = the link state) ->
`MusicJobs.health()["link"]` -> `MindLoop.health()["music"]` (`/health.mind
.music.link`); and the event path `RoonAdapter.connect` ->
`RoonApi.register_state_callback` -> `RoonAdapter._on_state` ->
`source.listen` -> `MusicJobs._on_track` (`call_soon_threadsafe`) ->
`MusicJobs.record_change` -> `music.scrobble`.

DOUBLES ONLY: a Roon double (`ApiDouble`, whose every name is asserted to be
on the installed `RoonApi`), a real `Store` under tmp_path, 509's engine rig.
Nobody plays music, pauses or controls Roon. Every arm but the double's
PIN was SEEN TO FAIL on the pre-510 tree (075e1a0a5).
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time

import pytest
import roonapi as roonapi_pkg
from brain.context.history import HEARD_DURING_EVENT
from brain.integrations import roon
from brain.integrations.secrets import IntegrationEnv
from brain.mind_loop import briefing_music
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.turn import Turn
from roonapi import RoonApi

from tests.rules.test_speaker_binder import EPOCH, engine_for, write_feed

HOST, PORT = "10.9.9.9", 9330
#: Not a real token: a fixture string, never printed by the code under test.
TOKEN = "fixture-token-510"
SESSION = "reachy"
LYRIC = "When you try your best but you don't succeed"
#: How long the double's unregistered constructor blocks (the library's: for
#: ever). Longer than both ticks of the unauthorised arm take post-fix.
BLOCK_S = 3.0


# ----------------------------------------------------------- the Roon double


class Sock:
    """`RoonApiWebSocket`'s one attribute the link reads."""

    def __init__(self) -> None:
        self.connected = True


class Core:
    """The Roon core the doubles talk to: zones, and whether it answers."""

    def __init__(self) -> None:
        self.zones = {"z-office": self._zone("Office", "stopped", "", "")}
        self.answers = True
        self.registers = True
        self.apis: list[ApiDouble] = []

    @staticmethod
    def _zone(name, state, title, artist):
        return {"zone_id": "z-" + name.lower(), "display_name": name, "state": state,
                "now_playing": {"three_line": {"line1": title, "line2": artist}}}

    def set(self, name, state, title="", artist=""):
        """The zone changes AT THE CORE, and a live client hears it on its
        own socket thread, as `roonapi`'s subscription does."""
        zone = self._zone(name, state, title, artist)
        self.zones[zone["zone_id"]] = zone
        for api in [a for a in self.apis if not a.stopped and a._roonsocket.connected]:
            worker = threading.Thread(target=api.deliver, args=(dict(zone),))
            worker.start()
            worker.join()


class ApiDouble:
    """Only names the installed `RoonApi` carries (asserted below)."""

    core: Core

    def __init__(self, appinfo, token, host, port, blocking_init=True):
        del appinfo, host, port, blocking_init
        self.token = token
        self.stopped = False
        self._exit = False
        self._roonsocket = Sock()
        self._zones = {k: dict(v) for k, v in self.core.zones.items()}
        self._callbacks: list = []
        self.ready = False
        self.core.apis.append(self)
        #: The library's `blocking_init`: an extension the core never
        #: registers blocks here until `stop()`. The library waits for ever;
        #: the double gives up after `BLOCK_S` so a pre-fix run fails rather
        #: than hangs the suite.
        give_up = time.monotonic() + BLOCK_S
        while not self.core.registers and not self._exit:
            if time.monotonic() > give_up:
                raise TimeoutError("the double's registration never came")
            time.sleep(0.01)
        self.ready = not self._exit

    @property
    def zones(self):
        return self._zones

    def _get_zones(self):
        #: `RoonApi._request` gives up after 50 x 50 ms and returns None.
        if not (self.core.answers and self._roonsocket.connected):
            return None
        return {k: dict(v) for k, v in self.core.zones.items()}

    def register_state_callback(self, callback, event_filter=None, id_filter=None):
        del id_filter
        self._callbacks.append((callback, event_filter))

    def deliver(self, zone):
        self._zones[zone["zone_id"]] = zone
        for callback, _ in self._callbacks:
            callback("zones_changed", [zone["zone_id"]])

    def stop(self):
        self._exit = True
        self.stopped = True


def test_the_three_link_states_are_the_modules_own():
    """PIN: the arms below spell the states; the module declares them."""
    assert roon.LINK_STATES == ("linked", "unlinked", "unauthorised")


def test_the_double_speaks_only_names_the_installed_library_has():
    """PIN: a double that grew a method the library lacks would certify a
    call that cannot happen (the 221 fault)."""
    for name in ("_get_zones", "register_state_callback", "stop", "zones",
                 "ready", "_roonsocket"):
        assert hasattr(RoonApi, name), name


@pytest.fixture
def core(monkeypatch):
    """The double in the library's place, by the name `RoonAdapter.connect`
    resolves (`from roonapi import RoonApi`, at call time), and a fresh
    holder in place of the process's one -- the leak test's seam."""
    from roonapi import roonapi as roonapi_mod

    c = Core()
    ApiDouble.core = c
    #: `connect` installs the keepalive class on the library's module and
    #: counts into `SOCKET_WATCH`; both restored, as 292's own fixture does.
    monkeypatch.setattr(roonapi_mod, "RoonApiWebSocket", roonapi_mod.RoonApiWebSocket)
    monkeypatch.setattr(roonapi_pkg, "RoonApi", ApiDouble)
    monkeypatch.setattr(roon, "CLIENTS", roon.RoonClients())
    monkeypatch.setattr(roon, "SOCKET_WATCH", roon.SocketWatch())
    yield c
    roon.CLIENTS.close_all()
    for api in c.apis:
        api.stop()


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-510.db") as handle:
        yield handle


def _env(tmp_path, *, token: bool = True) -> IntegrationEnv:
    path = tmp_path / "roon.token"
    if token:
        roon.write_token(path, TOKEN)
    return IntegrationEnv({"ROON_CORE": f"{HOST}:{PORT}", roon.TOKEN_FILE_KEY: str(path),
                           roon.MUSIC_ZONE_KEY: "Office"},
                          path="(test)", exists=True, mode=0o600)


def _reachable(store) -> None:
    store.set("state", briefing_music.ROON_STATE, {"json": {
        "name": "roon", "reachable": True, "since": None, "last_error": None,
        "detail": f"{HOST}:{PORT} answered", "line": "", "family": "roon"}},
        writer="brain.integrations")


def _loop(store, source) -> MindLoop:
    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True),
                    clock=time.time)
    briefing_music.register_jobs(_Scheduler(), loop, source=source)
    return loop


class _Scheduler:
    def add_job(self, spec, handler):
        del spec, handler


def _scrobbles(store) -> list[dict]:
    rows = store.query("ledger", where={"source": briefing_music.LEDGER_SOURCE},
                       order="id asc")
    return [r["json"] for r in rows if r["json"].get("event") == "scrobble"]


async def _settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


# ------------------------------- (1) a dropped link reconnects and scrobbles


@pytest.mark.asyncio
async def test_a_dropped_link_reconnects_and_scrobbles_the_next_track(
        core, store, tmp_path, caplog):
    """The socket stays open and the core stops answering (the silence the
    link believed was a connection): the tick ASKS the core, reads unlinked,
    drops the client, and the next tick rebuilds it. The next track is then
    scrobbled from the zone subscription, though it starts and ends between
    two ticks. Lost and regained are each said once. RED on pre-510 code:
    no link reading, no rebuild, and a track between ticks was never seen."""
    caplog.set_level(logging.INFO, logger="brain")
    _reachable(store)
    clients = roon.CLIENTS
    source = roon.now_playing_source(_env(tmp_path))
    loop = _loop(store, source)
    jobs = loop.music

    assert (await jobs.tick_scrobble())["status"] == "no change"
    assert (loop.health().get("music") or {}).get("link") == "linked"

    core.answers = False
    for _ in range(2):
        outcome = await jobs.tick_scrobble()
        assert outcome["status"] == "skipped" and outcome["reason"] == "unlinked"
    assert (loop.health().get("music") or {}).get("link") == "unlinked"
    assert core.apis[0].stopped, "the silent client is closed, not left reconnecting"

    core.answers = True
    assert (await jobs.tick_scrobble())["status"] == "no change"
    assert (loop.health().get("music") or {}).get("link") == "linked"
    assert clients.built >= 2 and not core.apis[-1].stopped

    core.set("Office", "playing", "Fix You", "Coldplay")
    await _settle()
    core.set("Office", "stopped", "Fix You", "Coldplay")
    await _settle()

    assert [r["title"] for r in _scrobbles(store)] == ["Fix You"]
    lost = [r for r in caplog.records if "lost the core" in r.getMessage()]
    regained = [r for r in caplog.records if "regained the core" in r.getMessage()]
    assert len(lost) == 1 and len(regained) == 1, caplog.text
    assert TOKEN not in caplog.text


# ----------------------------------- (2) an unauthorised link says so on /health


@pytest.mark.asyncio
async def test_no_token_reads_unauthorised_on_health(core, store, tmp_path):
    """No token file: the extension was never enabled. RED on pre-510 code:
    the skip read `no transport` and `/health.mind.music` did not exist."""
    _reachable(store)
    source = roon.now_playing_source(_env(tmp_path, token=False))
    loop = _loop(store, source)

    outcome = await loop.music.tick_scrobble()

    assert outcome["reason"] == "unauthorised"
    music = loop.health().get("music") or {}
    assert music["link"] == "unauthorised"
    assert "Extensions" in music["link_why"]
    assert core.apis == [], "no client is built without a token"


@pytest.mark.asyncio
async def test_a_core_that_never_registers_the_extension_reads_unauthorised(
        core, store, tmp_path, monkeypatch):
    """The token is there, the socket opens, and the core never registers the
    extension (it was disabled or its authorisation revoked in Roon): the
    library's constructor blocks for ever. It reads unauthorised inside the
    wait and the blocked client is not rebuilt on every tick. RED on pre-510
    code: every tick hung its 30 s cap and built one more blocked client."""
    _reachable(store)
    core.registers = False
    #: The wait is the module's knob; the library's own blocking init would
    #: hold a tick for ever without it.
    monkeypatch.setattr(roon, "REGISTER_WAIT_S", 0.2, raising=False)
    clients = roon.CLIENTS
    source = roon.now_playing_source(_env(tmp_path))
    loop = _loop(store, source)
    try:
        for _ in range(2):
            outcome = await loop.music.tick_scrobble()
            assert outcome["reason"] == "unauthorised", outcome
        assert (loop.health().get("music") or {}).get("link") == "unauthorised"
        assert len(core.apis) == 1, "one pending registration, not one per tick"
    finally:
        clients.close_all()
    assert core.apis[0].stopped


# ------------- (3) a now-playing change scrobbles and labels what is overheard


@pytest.mark.asyncio
async def test_a_now_playing_change_scrobbles_and_labels_lines_heard_meanwhile(
        core, store, tmp_path):
    """The zone starts playing between ticks: one scrobble row at once, and
    a line overheard while it plays carries `overheard.during_track`. RED on
    pre-510 code: nothing listened to the zone, so neither row was written."""
    _reachable(store)
    source = roon.now_playing_source(_env(tmp_path))
    loop = _loop(store, source)
    await loop.music.tick_scrobble()

    core.set("Office", "playing", "Fix You", "Coldplay")
    await _settle()

    (row,) = _scrobbles(store)
    assert (row["title"], row["artist"]) == ("Fix You", "Coldplay")

    feed = tmp_path / "faces.json"
    write_feed(feed, [])
    engine = engine_for(store, feed)
    engine.overheard(Turn(text=LYRIC, speaker="speaker_2", speaker_epoch=EPOCH,
                          session_id=SESSION))
    heard = [r["json"] for r in store.query("ledger", where={"source": "gateway"})
             if r["json"].get("event") == HEARD_DURING_EVENT]
    assert [h["title"] for h in heard] == ["Fix You"]

    #: And when it stops, the next line is not labelled with it.
    core.set("Office", "stopped", "Fix You", "Coldplay")
    await _settle()
    engine.overheard(Turn(text="kettle", speaker="speaker_2", speaker_epoch=EPOCH,
                          session_id=SESSION))
    heard = [r["json"] for r in store.query("ledger", where={"source": "gateway"})
             if r["json"].get("event") == HEARD_DURING_EVENT]
    assert len(heard) == 1
