"""TASK 140: the camera freeze self-heal, against a fake robot on loopback.

THE FAULT UNDER TEST. The Pi's app keeps running while its capture dies, and
`GET /camera/latest.jpg` goes on answering 200 with the last frame it ever
got. Measured twice: 22.5 h undetected from 2026-10-03T23:02:20Z
(`docs/HANDOFF-PLANNING-SESSION.md:197`) and 25.8 h from 2026-10-11T21:04:13Z,
the second found 2026-10-12 with `X-Frame-Age-Ms: 93,048,378`,
`X-Frame-Seq: 2807290`, four fetches in 12 s returning one distinct frame
(sha16 `ae1451f8011bed25`, 243,222 B) and `X-Body-Uptime-S: 280,065`.

WHY A REAL SERVER AND NOT A STUB FUNCTION. A test double is a second speller.
The shapes this code reads are the robot's, not ours:

  * the camera route's headers, as `body/src/body/shell/httpapi.py:17-27`
    declares them and as they were read off the live robot at
    2026-10-12T23:06:17Z -- `X-Frame-Seq: 8522`, `X-Frame-Age-Ms: 36.062`,
    `X-Frame-Interval-Ms: 33.671`, `ETag: "8312d120-j8522"`;
  * `current-app-status`, read off the live daemon the same minute:
    `{"info":{"name":"body","source_kind":"installed","description":"",
    "url":null,"extra":{}},"state":"running","error":null}`;
  * `stop-current-app`, which answers **200 with a `null` body** -- a JSON
    document that is not an object, and the shape that made gx10-1's own
    stop-poll print `parse_fail` twelve times on 2026-10-04 in the one state
    it was waiting for.

So `FakeRobot` serves those bytes over real HTTP on a loopback port it binds
itself, and the code under test reaches it through its own `urllib` path and
its own parsers. Nothing here invents a tidier shape, and no call site reaches
for `getattr(obj, "maybe", None)`.

AND THE FAKE DAEMON REFUSES WHAT THE REAL ONE REFUSES. `start-app` answers
**400 "An app is already running"** while the state is `running` or
`stopping`, because `is_app_running()` counts STOPPING as running
(`docs/rules/pi-daemon.md` section 1.2). That is what makes
`test_the_stop_is_confirmed_before_the_start_is_issued` a real assertion
rather than a reading of our own call log: a watcher that fired the start
without waiting gets a 400 from this fake, exactly as it would from the robot.
"""

from __future__ import annotations

import asyncio
import http.server
import json
import pathlib
import threading
from typing import Any

import pytest
from brain.body import camera_heal as ch
from brain.row_keys import CAMERA_HEAL_DECIDED_EVENT, CAMERA_HEAL_OUTCOME_EVENT, EVENT

# ---------------------------------------------------------------------------
# the measured numbers, so a fixture cannot drift from the record
# ---------------------------------------------------------------------------

#: The 2026-10-12 stall, as read: 93,048,378 ms = 25.8 h.
STALL_AGE_MS = 93_048_378.0
STALL_SEQ = 2_807_290
STALL_BYTES = 243_222

#: The healthy live feed, read 2026-10-12T23:06:17Z on the same route.
FRESH_AGE_MS = 36.062
FRESH_INTERVAL_MS = 33.671
FRESH_SEQ = 8_522


class Clock:
    """A monotonic the test advances. `sleep` advances it and never waits.

    One clock for the watcher's hysteresis AND for every injected sleep --
    `PAIR_GAP_S`, `AFTER_SETTLE_S` and `restart_app`'s own poll -- so the
    floor and the ceiling are measured against time that really passed in the
    test's terms.
    """

    def __init__(self, at: float = 1_000.0) -> None:
        self.at = float(at)
        self.slept: list[float] = []
        #: Run after every sleep. `drive_stop` puts the fake daemon's reap
        #: here, because the watcher binds `clock.sleep` in its constructor:
        #: rebinding the attribute afterwards would leave the watcher holding
        #: the old function, which is how the first draft of this file passed
        #: a wedge off as a heal.
        self.hooks: list[Any] = []

    def __call__(self) -> float:
        return self.at

    def sleep(self, seconds: float) -> None:
        self.slept.append(float(seconds))
        self.at += float(seconds)
        for hook in list(self.hooks):
            hook()

    def advance(self, seconds: float) -> None:
        self.at += float(seconds)


class FakeRobot:
    """The shell's camera route and the daemon's app routes, on one port."""

    def __init__(self, *, app: str = "body", heals_camera: bool = True) -> None:
        self.app = app
        self.state = "running"
        self.heals_camera = heals_camera
        #: frozen: the age climbs, the sequence stands still, the bytes repeat.
        self.frozen = False
        self.age_ms = FRESH_AGE_MS
        #: When set, the age the route REPORTS regardless of what it is
        #: serving: a header that lies stale about a live feed. The fault this
        #: models is the one the conjunction exists for -- a cached-frame
        #: timestamp, a reset monotonic, a stepped clock -- and it has to be a
        #: lever on the SERVER, because a live fetch legitimately recomputes
        #: the age on every reply.
        self.lie_age_ms: float | None = None
        #: THE AGE A LIVE FEED REPORTS, when it is not the healthy 36.062 ms.
        #: `None` is the live reading. It exists for the THIRD site of the
        #: bound's seconds-to-milliseconds conversion -- `_heal`'s healed
        #: verdict, `camera_heal.py`'s `(after.age_ms or 0.0) <
        #: self.bound_s * 1000.0` -- which no other fixture here can reach: a
        #: restart either sets the age to `FRESH_AGE_MS` (36.062) or leaves it
        #: at `STALL_AGE_MS`, and 120 and 120,000 give the same answer for
        #: both, so that mutant survived all 38 tests when it was driven.
        #: Honest, not a lie like `lie_age_ms`: the frame really is 500 ms old
        #: and the header really says so -- a feed that came back slowly.
        #: Read at BOTH places a live age is produced, the live branch of
        #: `_camera` and the heal branch of `_start`, because a restart's new
        #: age is immediately overwritten by the next fetch otherwise.
        self.heal_age_ms: float | None = None
        self.seq = FRESH_SEQ
        self.body = b"\xff\xd8fresh-0" + b"0" * 64
        self.status = 200
        self._tick = 0
        #: every call, in order, for the assertions that are about order
        self.calls: list[tuple[str, str]] = []
        self.started: list[str] = []
        self.stops = 0
        #: the state `current-app-status` reported at the moment `start-app`
        #: arrived; the two-call form's whole point is that it is not "running"
        self.state_when_started: list[str | None] = []
        self.start_refusals = 0

        robot = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *args: Any) -> None:  # noqa: A003 - quiet
                return

            def _send(self, code: int, body: bytes, headers: dict[str, str]) -> None:
                self.send_response(code)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler's name
                robot.calls.append(("GET", self.path))
                if self.path.startswith("/camera/"):
                    robot._camera(self)
                    return
                if self.path.endswith("/current-app-status"):
                    robot._status(self)
                    return
                self._send(404, b"", {})

            def do_POST(self) -> None:  # noqa: N802
                robot.calls.append(("POST", self.path))
                if self.path.endswith("/stop-current-app"):
                    robot._stop(self)
                    return
                if "/start-app/" in self.path:
                    robot._start(self, self.path.rsplit("/", 1)[-1])
                    return
                self._send(404, b"", {})

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    # -- the routes --------------------------------------------------------

    def _camera(self, handler: Any) -> None:
        if self.status != 200:
            handler._send(self.status, b"", {"X-Frame-Age-Ms": "0"})
            return
        if not self.frozen:
            # A live feed: a new frame, a new sequence number, new bytes.
            self._tick += 1
            self.seq += 1
            self.body = b"\xff\xd8live-%d" % self._tick + bytes((self._tick % 251,)) * 64
            self.age_ms = (FRESH_AGE_MS if self.heal_age_ms is None
                           else self.heal_age_ms)
        # `lie_age_ms` is read AFTER the live branch, which is what makes it a
        # LIE and not a stale value: the frame really is new and the header
        # really does claim the frame is a day old.
        age = self.lie_age_ms if self.lie_age_ms is not None else self.age_ms
        handler._send(200, self.body, {
            "Content-Type": "image/jpeg",
            "ETag": f'"8312d120-j{self.seq}"',
            "X-Frame-Seq": str(self.seq),
            "X-Clock-Synced": "1",
            "X-Body-Uptime-S": "280065.000",
            "X-Frame-Ts-Mono": "2528973.103155",
            "X-Frame-Age-Ms": f"{age:.3f}",
            "X-Frame-Intake-Ms": "0.079",
            "X-Frame-Interval-Ms": f"{FRESH_INTERVAL_MS:.3f}",
            "X-Frame-Ts": "2026-10-11T21:04:13.754Z",
        })

    def _status(self, handler: Any) -> None:
        if self.state is None:
            # The daemon's bare `null` for "no current app", between a stop and
            # a start (CLAUDE.md:1810). A JSON document that is not an object.
            handler._send(200, b"null", {"Content-Type": "application/json"})
            return
        body = json.dumps({
            "info": {"name": self.app, "source_kind": "installed",
                     "description": "", "url": None, "extra": {}},
            "state": self.state,
            "error": None,
        }).encode()
        handler._send(200, body, {"Content-Type": "application/json"})

    def _stop(self, handler: Any) -> None:
        self.stops += 1
        # The real daemon takes a moment: one poll reads `stopping`, the next
        # reads the app gone. A stop confirmed in zero polls would not be a
        # confirmation.
        self.state = "stopping"
        self._stop_polls = 0
        handler._send(200, b"null", {"Content-Type": "application/json"})

    def _start(self, handler: Any, name: str) -> None:
        self.state_when_started.append(self.state)
        if self.state in ("running", "stopping"):
            # `is_app_running()` counts STOPPING as running: 400, "An app is
            # already running" (docs/rules/pi-daemon.md 1.2).
            self.start_refusals += 1
            handler._send(400, json.dumps(
                {"detail": "An app is already running"}).encode(),
                {"Content-Type": "application/json"})
            return
        self.started.append(name)
        self.app = name
        self.state = "running"
        if self.heals_camera:
            # What the real restart did on 2026-10-04 and again on 2026-10-12:
            # the age went to tens of milliseconds and the sequence counter
            # RESTARTED and then advanced.
            self.frozen = False
            self.age_ms = (FRESH_AGE_MS if self.heal_age_ms is None
                           else self.heal_age_ms)
            self.seq = 1
            self._tick += 1
        handler._send(200, b"null", {"Content-Type": "application/json"})

    # -- the test's levers -------------------------------------------------

    def freeze(self, *, age_ms: float = STALL_AGE_MS, seq: int = STALL_SEQ) -> None:
        """The measured fault: one frame for ever, the age climbing."""
        self.frozen = True
        self.age_ms = age_ms
        self.seq = seq
        self.body = b"\xff\xd8" + b"s" * (STALL_BYTES - 2)

    def stop_server(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def poll_stop_progress(self) -> None:
        """Let a `stopping` become a stopped, the way the daemon's reap does."""
        if self.state == "stopping":
            self.state = None


@pytest.fixture
def robot():
    made: list[FakeRobot] = []

    def build(**kwargs: Any) -> FakeRobot:
        bot = FakeRobot(**kwargs)
        made.append(bot)
        return bot

    yield build
    for bot in made:
        bot.stop_server()


def build_watcher(bot: FakeRobot, clock: Clock, rows: list[dict[str, Any]],
                  **kwargs: Any) -> ch.CameraHealWatcher:
    """A watcher pointed at the fake robot, with every real parser in play.

    `fetch`, `call` and `restart` are left at their defaults on purpose: the
    real `probe_camera`, the real `danger._call` and the real
    `danger.restart_app` run against the fake's bytes. The only injections are
    the clock, the sleep and the ledger.
    """
    base = f"http://127.0.0.1:{bot.port}"
    kwargs.setdefault("arm", True)
    kwargs.setdefault("pair_gap_s", 1.0)
    kwargs.setdefault("after_settle_s", 2.0)
    return ch.CameraHealWatcher(
        camera_url=f"{base}/camera/latest.jpg",
        daemon_base=base,
        ledger=rows.append,
        clock=clock,
        sleep=clock.sleep,
        **kwargs,
    )


def decided(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if r[EVENT] == CAMERA_HEAL_DECIDED_EVENT]


def outcomes(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if r[EVENT] == CAMERA_HEAL_OUTCOME_EVENT]


def drive_stop(bot: FakeRobot, clock: Clock) -> None:
    """The daemon reaps the stopped app on its second poll, not its first.

    Without this the fake never leaves `stopping`, which is the WEDGE
    (`test_the_wedge_fails_loudly_and_stops_healing` uses exactly that).
    """
    clock.hooks.append(bot.poll_stop_progress)


# ===========================================================================
# the bound, the hysteresis and the ceiling as DECLARED numbers
# ===========================================================================


def test_the_constants_are_the_decided_ones():
    """The four numbers decision 2 and 3 name, asserted where a reader looks.

    Not a tautology: these are the values the rest of this file's arithmetic
    assumes, and a change to any of them that is not a change to the reasoning
    in the module's docstring should turn something red.
    """
    assert ch.FROZEN_BOUND_S == 120.0
    assert ch.CONSECUTIVE_REQUIRED == 3
    assert ch.MIN_HEAL_GAP_S == 900.0
    assert ch.HEALS_PER_HOUR == 3


def test_the_floor_and_the_cap_leave_the_ceiling_reachable():
    """THE INVARIANT BETWEEN THE FLOOR AND THE CAP, AND IT IS THE PRODUCT.

        MIN_HEAL_GAP_S * HEALS_PER_HOUR  <  HOUR_S

    STRICTLY under, or the cap is decorative. This test was written the other
    way up on 2026-10-12, asserting the fault: the first draft of these two
    constants was 900 x 4 = 3600, dead equal, and the ceiling could never
    fire. Heals taken as early as the floor permits land at 0, 900, 1800,
    2700; the fifth decision cannot come before 3600, by which time the first
    has left the rolling window, so the count the gate reads topped out at
    three against a cap of four and the fifth heal was allowed -- for ever.
    Twelve simulated attempts produced twelve heals and no refusal.

    Ryan's fix was the CAP (3), not the floor: a floor of 870 s would be a
    number chosen to dodge an arithmetic coincidence, and it invites a later
    reader to find no reason for it in the physics and round it back to the
    clean 900, reintroducing this bug with the best of intentions.

    So the test is now the GUARD, and the arithmetic is spelled out in the
    failure message on purpose: the next person to touch either constant gets
    a red that explains itself instead of a silently decorative ceiling.
    """
    product = ch.MIN_HEAL_GAP_S * ch.HEALS_PER_HOUR
    assert product < ch.HOUR_S, (
        f"THE CEILING IS DECORATIVE: MIN_HEAL_GAP_S ({ch.MIN_HEAL_GAP_S:.0f} s) "
        f"x HEALS_PER_HOUR ({ch.HEALS_PER_HOUR}) = {product:.0f} s, which is not "
        f"STRICTLY under HOUR_S ({ch.HOUR_S:.0f} s). Heals taken as early as the "
        f"floor permits reach the cap only at t = {product:.0f} s, and at that "
        f"instant the first one has already left the rolling window "
        f"(`now - t < HOUR_S` is false at exactly {ch.HOUR_S:.0f}), so the count "
        f"the gate reads tops out at {ch.HEALS_PER_HOUR - 1} against a cap of "
        f"{ch.HEALS_PER_HOUR} and the heal is allowed -- for ever. The robot's app "
        f"would be restarted every {ch.MIN_HEAL_GAP_S / 60:.0f} minutes on a camera "
        f"a restart does not fix, which is the fault decision 3 exists to prevent. "
        f"Lower HEALS_PER_HOUR or lower MIN_HEAL_GAP_S, and read the argument above "
        f"`HEALS_PER_HOUR` in brain/body/camera_heal.py before picking which.")

    # and the gates, simulated exactly as `_decide` applies them, with the next
    # attempt always as early as the floor permits: the ceiling must fire, and
    # the margin it fires with is the second half of Ryan's reason for the cap.
    taken: list[float] = []
    at = 0.0
    refused_at: float | None = None
    for _ in range(12):
        in_hour = [t for t in taken if at - t < ch.HOUR_S]
        if taken and (at - taken[-1]) < ch.MIN_HEAL_GAP_S:
            at += 1.0
            continue
        if len(in_hour) >= ch.HEALS_PER_HOUR:
            refused_at = at
            break
        taken.append(at)
        at += ch.MIN_HEAL_GAP_S

    assert refused_at is not None, "the ceiling never fired"
    assert len(taken) == ch.HEALS_PER_HOUR == 3
    assert taken == [0.0, 900.0, 1800.0]
    assert refused_at == 2700.0
    # MARGIN, NOT A HAIR: the refusal lands 900 s before the oldest heal would
    # have left the window, so no rounding or clock jitter can slip past it.
    assert ch.HOUR_S - (refused_at - taken[0]) == 900.0


# ===========================================================================
# arm 1: a fresh feed is never healed
# ===========================================================================


def test_a_fresh_feed_is_never_healed(robot):
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)

    for _ in range(10):
        assert watcher.tick() is None
        clock.advance(30.0)

    assert watcher.heals == 0
    assert watcher.consecutive == 0
    assert bot.stops == 0 and bot.started == []
    assert rows == []
    assert watcher.reading() == ch.READING_WATCHING
    snap = watcher.snapshot()
    assert snap["observations"] == 10
    # The two signals, both read and both saying "live".
    obs = watcher.last_observation
    assert obs is not None and not obs.trigger and not obs.confirmed
    assert snap["last_frame_age_ms"] == pytest.approx(FRESH_AGE_MS, abs=0.01)


# ===========================================================================
# arm 2: a frozen feed heals after exactly three observations, not two
# ===========================================================================


def test_a_frozen_feed_heals_after_exactly_three_observations(robot):
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)
    bot.freeze()

    assert watcher.tick() is None
    assert watcher.consecutive == 1
    assert watcher.reading() == ch.READING_FROZEN
    assert watcher.tick() is None
    assert watcher.consecutive == 2
    # TWO IS NOT THREE. Nothing has been posted to the daemon yet.
    assert bot.stops == 0 and bot.started == []
    assert rows == []

    out = watcher.tick()
    assert out is not None and out["healing"] is True
    assert out["reason"] == ch.REASON_FROZEN
    assert out["consecutive"] == 3
    assert bot.stops == 1 and bot.started == ["body"]
    assert watcher.heals == 1
    assert watcher.reading() == ch.READING_HEALED

    # Both rows, and the outcome says what the heal ACHIEVED.
    assert len(decided(rows)) == 1 and len(outcomes(rows)) == 1
    row = outcomes(rows)[0]
    assert row["restart_ok"] is True
    assert row["healed"] is True
    assert row["age_before_ms"] == pytest.approx(STALL_AGE_MS)
    assert row["age_after_ms"] < ch.FROZEN_BOUND_S * 1000.0
    assert row["sha_changed"] is True
    assert row["seq_before"] == STALL_SEQ
    assert row["seq_after"] != STALL_SEQ
    assert row["elapsed_s"] > 0


# ===========================================================================
# arm 3: a FRESH age with identical shas does NOT heal
# ===========================================================================


def test_a_fresh_age_with_identical_shas_does_not_heal(robot):
    """The age header is trusted for the TRIGGER only.

    This is the live measurement of 2026-10-12T23:06:17Z turned into a test:
    two fetches 22 ms apart on a healthy 33.671 ms feed came back
    byte-identical with the same `X-Frame-Seq: 8522`. A detector that healed on
    repeated bytes would restart the robot's app for a still scene.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    # frozen bytes, HONEST fresh age: the frame is not changing and the Pi says
    # so correctly -- a camera pointed at a wall, or a pair of fetches inside
    # one capture interval.
    bot.freeze(age_ms=FRESH_AGE_MS, seq=FRESH_SEQ)

    for _ in range(6):
        assert watcher.tick() is None
        clock.advance(30.0)

    obs = watcher.last_observation
    assert obs is not None
    assert obs.confirmed is True, "the two fetches really were byte-identical"
    assert obs.trigger is False
    assert obs.frozen is False
    assert watcher.consecutive == 0
    assert watcher.heals == 0 and bot.stops == 0
    assert rows == []
    assert "a still scene is not a frozen one" in obs.why


# ===========================================================================
# arm 4: a STALE age with DIFFERING shas does NOT heal
# ===========================================================================


def test_a_stale_age_with_differing_shas_does_not_heal(robot):
    """The one that stops a lying header causing a restart.

    The feed is live -- every fetch is a different frame -- and the age header
    claims 25.8 hours. On the age alone this would restart the robot's app by
    itself, for ever, on a camera that is working.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    # A live feed -- every fetch is a new frame and a new sequence number --
    # under a header that claims 25.8 hours.
    bot.frozen = False
    bot.lie_age_ms = STALL_AGE_MS

    for _ in range(6):
        assert watcher.tick() is None
        clock.advance(30.0)

    obs = watcher.last_observation
    assert obs is not None
    assert obs.trigger is True, "the age header really was over the bound"
    assert obs.confirmed is False, "and the two fetches really did differ"
    assert obs.frozen is False
    assert watcher.consecutive == 0
    assert watcher.heals == 0
    assert bot.stops == 0 and bot.started == []
    assert rows == []
    assert "the feed is live" in obs.why


# ===========================================================================
# arm 5: the ceiling
# ===========================================================================


def test_the_ceiling_stops_at_the_cap_and_says_so(robot, caplog):
    """A feed that stays frozen through `HEALS_PER_HOUR` heals stops there.

    The cap is read from the constant, not written out as a literal, so Ryan's
    change from 4 to 3 moved this test with it instead of leaving a stale
    number to be re-derived. The floor is shortened to 1 s here so the heals
    fit inside one rolling hour under a test clock; the real pair is held by
    `test_the_floor_and_the_cap_leave_the_ceiling_reachable`, and the floor
    has its own arm below.
    """
    cap = ch.HEALS_PER_HOUR
    bot = robot(heals_camera=False)
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, min_heal_gap_s=1.0)
    drive_stop(bot, clock)
    bot.freeze()

    # three observations to arm, then a heal; the camera stays frozen, so every
    # tick after that decides again.
    watcher.tick()
    watcher.tick()
    for _ in range(cap):
        bot.state = "running"      # the fake app is back up, still blind
        bot.freeze()
        out = watcher.tick()
        assert out is not None and out["healing"] is True
        clock.advance(5.0)

    assert watcher.heals == cap
    assert watcher.heals_not_healed == cap
    assert len(outcomes(rows)) == cap
    assert all(r["restart_ok"] is True and r["healed"] is False for r in outcomes(rows))

    with caplog.at_level("CRITICAL"):
        bot.state = "running"
        bot.freeze()
        out = watcher.tick()
    assert out is not None
    assert out["healing"] is False
    assert out["reason"] == ch.REASON_REFUSED_CEILING
    assert out["heals_in_hour"] == cap
    # and it STOPPED: no further restart was issued.
    assert watcher.heals == cap
    assert bot.stops == cap and len(bot.started) == cap
    assert watcher.refused_ceiling == 1
    assert watcher.reading() == ch.READING_CEILING
    assert "CEILING HIT" in caplog.text
    assert watcher.snapshot()["reading"] == ch.READING_CEILING


# ===========================================================================
# arm 6: the minimum interval
# ===========================================================================


def test_the_minimum_interval_is_enforced(robot):
    bot = robot(heals_camera=False)
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)
    bot.freeze()

    watcher.tick()
    watcher.tick()
    first = watcher.tick()
    assert first is not None and first["healing"] is True
    assert watcher.heals == 1

    bot.state = "running"
    bot.freeze()
    clock.advance(60.0)                      # one minute, floor is fifteen
    second = watcher.tick()
    assert second is not None
    assert second["healing"] is False
    assert second["reason"] == ch.REASON_REFUSED_INTERVAL
    assert 0 < second["next_allowed_in_s"] <= ch.MIN_HEAL_GAP_S
    assert watcher.heals == 1 and bot.stops == 1
    assert watcher.refused_interval == 1

    # past the floor, it heals again
    clock.advance(ch.MIN_HEAL_GAP_S)
    bot.state = "running"
    bot.freeze()
    third = watcher.tick()
    assert third is not None and third["healing"] is True
    assert watcher.heals == 2 and bot.stops == 2


# ===========================================================================
# arm 7: a heal that does not unfreeze the camera, asserted on the ROW
# ===========================================================================


def test_a_heal_that_does_not_unfreeze_writes_the_row_that_says_so(robot):
    """THE ATTEMPT IS NOT THE RESULT, and the assertion is on the result.

    The retired `AppRestarter`'s whole operational history is one
    `app_restart_requested` row with `status: None`, from which whether the
    camera healed cannot be derived (`perception/src/perception/ingest_head.py`'s `CameraHealth`).
    This test never looks at whether a POST was made.
    """
    bot = robot(heals_camera=False)
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)
    bot.freeze()

    watcher.tick()
    watcher.tick()
    watcher.tick()

    assert len(outcomes(rows)) == 1
    row = outcomes(rows)[0]
    # the restart itself WORKED -- that is the point of the row
    assert row["restart_ok"] is True
    assert row["app"] == "body"
    # and the camera did not come back
    assert row["healed"] is False
    assert row["sha_changed"] is False
    assert row["seq_advanced"] is False
    assert row["age_before_ms"] == pytest.approx(STALL_AGE_MS)
    assert row["age_after_ms"] == pytest.approx(STALL_AGE_MS)
    assert row["sha16_before"] == row["sha16_after"]
    assert row["seq_before"] == row["seq_after"] == STALL_SEQ
    assert row["elapsed_s"] >= watcher.after_settle_s

    # the two cases are distinguishable IN THE ROWS ALONE
    worked = {"restart_ok": True, "healed": True}
    did_not = {"restart_ok": row["restart_ok"], "healed": row["healed"]}
    assert worked != did_not

    assert watcher.heals == 1 and watcher.heals_not_healed == 1
    assert watcher.reading() == ch.READING_NOT_HEALED
    assert watcher.snapshot()["last_heal"]["healed"] is False


# ===========================================================================
# arm 8: the two-call form, and the name that was running
# ===========================================================================


@pytest.mark.parametrize("app", ["body", "demo-app"])
def test_the_app_is_started_back_by_the_name_that_was_running(robot, app):
    """`demo-app` is here so a hardcoded `body` fails.

    `danger.DEFAULT_APP` is `"body"` and the Pi runs `body` today, but the
    daemon's current app lives in its own memory and nowhere else, so the name
    is read and never assumed.
    """
    bot = robot(app=app)
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)
    bot.freeze()

    watcher.tick()
    watcher.tick()
    out = watcher.tick()

    assert out is not None and out["healing"] is True
    assert bot.started == [app]
    assert outcomes(rows)[0]["app"] == app
    assert outcomes(rows)[0]["healed"] is True


def test_the_stop_is_confirmed_before_the_start_is_issued(robot):
    """Two calls with the stop confirmed between them (CLAUDE.md:1793-1797).

    The fake daemon answers 400 to a `start-app` issued while the state is
    `running` or `stopping`, as the real one does, so an unconfirmed start
    cannot pass this silently.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)
    bot.freeze()

    watcher.tick()
    watcher.tick()
    watcher.tick()

    assert bot.start_refusals == 0, "the start was issued before the stop confirmed"
    assert bot.state_when_started == [None], (
        "the start must be issued only once `current-app-status` has stopped "
        "reporting a running app")

    # the order on the wire, with the status polled between the two calls
    paths = [path for _, path in bot.calls if "/api/apps/" in path]
    stop_at = paths.index("/api/apps/stop-current-app")
    start_at = next(i for i, p in enumerate(paths) if p.startswith("/api/apps/start-app/"))
    assert stop_at < start_at
    between = paths[stop_at + 1:start_at]
    assert between and all(p == "/api/apps/current-app-status" for p in between)
    # and the name was read BEFORE the stop
    assert paths[:stop_at].count("/api/apps/current-app-status") >= 1


# ===========================================================================
# the gates that are not heals, and the readings
# ===========================================================================


def test_a_disarmed_watcher_records_where_a_heal_would_have_fired(robot, caplog):
    """`arm=False` detects, writes the dated row, and posts NOTHING."""
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, arm=False)
    bot.freeze()

    watcher.tick()
    watcher.tick()
    with caplog.at_level("WARNING"):
        out = watcher.tick()

    assert out is not None
    assert out["healing"] is False
    assert out["reason"] == ch.REASON_DISARMED
    assert out["armed"] is False
    assert out["age_ms"] == pytest.approx(STALL_AGE_MS)
    assert out["sha16"] and out["seq"] == STALL_SEQ
    assert bot.stops == 0 and bot.started == []
    assert outcomes(rows) == []
    assert watcher.would_have_healed == 1
    assert watcher.reading() == ch.READING_DISARMED
    assert "this is where a heal would have fired" in caplog.text


def test_a_camera_that_will_not_answer_is_not_healed(robot):
    """A 503 is perception's DARK path, not this watcher's heal (decision 1).

    Both signals need a served frame: a non-200 cannot produce an age over the
    bound AND two identical bodies, and reading one is not reading the other.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    bot.status = 503

    for _ in range(5):
        assert watcher.tick() is None
        clock.advance(30.0)

    assert watcher.heals == 0 and bot.stops == 0
    assert rows == []
    assert watcher.blind_observations == 5
    assert watcher.reading() == ch.READING_BLIND
    assert "no readable frame" in (watcher.last_observation or object()).why


def test_the_daemon_naming_no_app_stops_the_heal_and_says_why(robot):
    """No name, no heal: the app to start back cannot be guessed.

    `current-app-status` reading a bare `null` is the daemon's "no current
    app". A watcher that fell back to `body` here would stop nothing and start
    an app of its own choosing.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    bot.freeze()
    bot.state = None

    watcher.tick()
    watcher.tick()
    out = watcher.tick()

    assert out is not None and out["healing"] is True
    row = outcomes(rows)[0]
    assert row["app"] is None
    assert row["restart_ok"] is False and row["healed"] is False
    assert "named no current app" in row["why"]
    assert bot.stops == 0, "nothing was stopped"
    assert watcher.restarts_failed == 1


def test_the_wedge_fails_loudly_and_stops_healing(robot, caplog):
    """A daemon stuck at `stopping` is Ryan's `sudo`, and never a retry.

    On 2026-09-28 04:52:37Z `stop-current-app` answered 400, took effect, and
    left the field at "stopping" for good; the only lever is the daemon
    process. So the code must carry that line and STOP, not retry into it.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, min_heal_gap_s=1.0)
    bot.freeze()
    # no `drive_stop`: the fake never reaps, so the state stays `stopping` and
    # `restart_app` returns its wedge repair past the stop budget.
    watcher.tick()
    watcher.tick()
    with caplog.at_level("CRITICAL"):
        out = watcher.tick()

    assert out is not None
    row = outcomes(rows)[0]
    assert row["restart_ok"] is False
    assert row["healed"] is False
    assert row["repair"] and "systemctl restart reachy-mini-daemon" in row["repair"]
    assert watcher.wedged is True
    assert watcher.reading() == ch.READING_WEDGED
    assert "WEDGED" in caplog.text or "wedged" in caplog.text

    # and the NEXT frozen observation refuses rather than retrying
    clock.advance(1_000.0)
    stops_before = bot.stops
    again = watcher.tick()
    assert again is not None
    assert again["reason"] == ch.REASON_REFUSED_WEDGED
    assert again["repair"]
    assert bot.stops == stops_before, "a wedged daemon must not be retried into"


def test_health_tells_the_five_readings_apart(robot):
    """Decision 6: one field, five answers, no log dive.

    Walked in one test on one watcher, because the thing being asserted is
    that they are DIFFERENT -- five separate tests could each pass with the
    same string.
    """
    bot = robot(heals_camera=False)
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, min_heal_gap_s=1.0)
    drive_stop(bot, clock)
    seen: dict[str, dict[str, Any]] = {}

    # watching and healthy
    watcher.tick()
    seen[watcher.reading()] = watcher.snapshot()

    # watching and frozen
    bot.freeze()
    watcher.tick()
    seen[watcher.reading()] = watcher.snapshot()
    assert watcher.snapshot()["consecutive"] == 1

    # healed and it did not work
    watcher.tick()
    bot.state = "running"
    bot.freeze()
    watcher.tick()
    seen[watcher.reading()] = watcher.snapshot()

    # healed and it worked
    bot.heals_camera = True
    bot.state = "running"
    bot.freeze()
    clock.advance(5.0)
    watcher.tick()
    seen[watcher.reading()] = watcher.snapshot()

    # stopped healing, ceiling hit -- the camera stops coming back, so every
    # tick decides again until the rolling-hour cap closes it
    bot.heals_camera = False
    for _ in range(2 * ch.HEALS_PER_HOUR + 2):
        bot.state = "running"
        bot.freeze()
        watcher.tick()
        seen[watcher.reading()] = watcher.snapshot()
        if watcher.reading() == ch.READING_CEILING:
            break
        clock.advance(2.0)

    assert set(seen) == {
        ch.READING_WATCHING, ch.READING_FROZEN, ch.READING_NOT_HEALED,
        ch.READING_HEALED, ch.READING_CEILING,
    }, seen.keys()
    # every reading carries the numbers its decision rests on
    for reading, snap in seen.items():
        assert snap["bound_s"] == ch.FROZEN_BOUND_S, reading
        assert snap["consecutive_required"] == ch.CONSECUTIVE_REQUIRED, reading
        assert snap["heals_per_hour"] == ch.HEALS_PER_HOUR, reading
        assert "last_frame_age_ms" in snap and "last_heal" in snap, reading
    assert seen[ch.READING_HEALED]["last_heal"]["healed"] is True
    assert seen[ch.READING_NOT_HEALED]["last_heal"]["healed"] is False
    assert seen[ch.READING_CEILING]["heals_in_hour"] == ch.HEALS_PER_HOUR
    assert seen[ch.READING_WATCHING]["restart_lock_shared"] is False


def test_no_frame_bytes_reach_a_row_or_the_snapshot(robot):
    """PRIVACY. The JPEG is hashed and discarded; nothing derived from the
    image reaches a row, a snapshot or a log line. Only a sha16, a byte count
    and the Pi's own header numbers."""
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)
    bot.freeze()
    watcher.tick()
    watcher.tick()
    watcher.tick()

    marker = b"s" * 32
    blob = (json.dumps(rows) + json.dumps(watcher.snapshot())).encode()
    assert marker not in blob
    assert b"\xff\xd8" not in blob
    probe = watcher.last_probe
    assert probe is not None
    assert not hasattr(probe, "body") and not hasattr(probe, "frame")
    assert probe.sha16 is not None and len(probe.sha16) == 16


# ===========================================================================
# ONE RESTART AT A TIME: the console's lock, and the SCOPE it is held with
# ===========================================================================


class RecordingLock:
    """An `asyncio.Lock` that records what the watcher did while holding it.

    Mirrors the surface the watcher and the console's route both use --
    `async with` and `.locked()` -- because `console/api.py:2309` reads
    `app_restart_lock.locked()` to answer 409, and a double that did not carry
    `locked()` would be a tidier shape than the real one.
    """

    def __init__(self, bot: FakeRobot) -> None:
        self._lock = asyncio.Lock()
        self._bot = bot
        self.takes = 0
        self.stops_at_acquire: list[int] = []
        self.stops_at_release: list[int] = []

    async def __aenter__(self) -> RecordingLock:
        await self._lock.acquire()
        self.takes += 1
        self.stops_at_acquire.append(self._bot.stops)
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        self.stops_at_release.append(self._bot.stops)
        self._lock.release()
        return False

    def locked(self) -> bool:
        return self._lock.locked()


@pytest.mark.asyncio
async def test_a_healthy_observation_never_takes_the_shared_lock(robot):
    """THE SCOPE IS THE DECISION, NOT THE OBSERVATION.

    `app.py` hands this watcher the console's own `app_restart_lock`, and the
    console's route answers 409 "an app restart is already in progress" the
    moment it finds that lock held (`console/api.py:2309-2310`). An
    observation is two HTTP GETs with a 1 s gap between them, every 30 s, on a
    perfectly healthy robot, for ever -- so a lock held across the observation
    would make Ryan's console button fail for no reason about 7 percent of the
    time. This is the arm that stops that.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    lock = RecordingLock(bot)
    watcher = build_watcher(bot, clock, rows, lock=lock)

    for _ in range(3):
        assert await watcher.once() is None

    assert watcher.observations == 3
    assert lock.takes == 0, "a healthy observation must not hold the shared lock"
    assert not lock.locked()
    assert watcher.snapshot()["restart_lock_shared"] is True


@pytest.mark.asyncio
async def test_the_heal_runs_inside_the_shared_lock(robot):
    """And the restart really does happen while the lock is held.

    Two interleaved stop/start sequences against this daemon are how its own
    field wedges at "stopping" for good (task 124, 2026-09-28, where the only
    lever left was `sudo systemctl restart reachy-mini-daemon`). So the
    assertion is not that the lock was taken -- it is that the POST happened
    BETWEEN the acquire and the release.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    lock = RecordingLock(bot)
    watcher = build_watcher(bot, clock, rows, lock=lock)
    drive_stop(bot, clock)
    bot.freeze()

    assert await watcher.once() is None
    assert await watcher.once() is None
    assert lock.takes == 0, "two observations are not a decision"

    out = await watcher.once()
    assert out is not None and out["healing"] is True
    assert lock.takes == 1
    assert lock.stops_at_acquire == [0], "nothing was stopped before the lock"
    assert lock.stops_at_release == [1], "the stop happened inside the lock"
    assert not lock.locked(), "and the lock was released"
    assert bot.started == ["body"]


def test_app_py_hands_the_watcher_the_consoles_own_lock():
    """THE WIRING, asserted against `app.py`'s own source.

    A header comment saying "a wiring should share the lock" is what this
    replaced, and it is exactly the shape of hazard that stops being latent
    the week someone arms `BRAIN_CAMERA_HEAL_ARM` and does not read the
    header. The object identity cannot be asserted without starting a brain,
    so the assignment itself is.
    """
    from brain.console.api import ConsoleAPI

    # the attribute the wiring names must still be the one the console builds
    assert "app_restart_lock" in ConsoleAPI.__init__.__code__.co_names, (
        "the console no longer builds `app_restart_lock`, so app.py's wiring "
        "names an attribute that does not exist")

    app_py = pathlib.Path(__file__).resolve().parents[2] / "brain/src/brain/app.py"
    source = app_py.read_text()
    assert "self.camera_heal.lock = self.console.app_restart_lock" in source, (
        f"{app_py} must hand the camera-heal watcher the console's own "
        "app_restart_lock: two locks exclude nothing, and two interleaved "
        "stop/starts are how the Pi's daemon wedges at 'stopping'")
    # and it must be bound BEFORE the loop is started, or the first turns run
    # unlocked
    assert source.index("self.camera_heal.lock = self.console.app_restart_lock") \
        < source.index("self.camera_heal.start()")


# ===========================================================================
# THE BOUND'S UNIT. Found by a mutation audit 2026-10-13: the mutant
# `self.bound_s * 1000.0` -> `self.bound_s` SURVIVED the whole file.
# ===========================================================================

#: AN AGE INSIDE THE BOUND'S OWN UNIT, and the hole it closes.
#:
#: Every test above this line uses the default `bound_s=120.0`, and the only
#: two fixture ages in the file are `FRESH_AGE_MS = 36.062` and
#: `STALL_AGE_MS = 93,048,378`. Those two STRADDLE BOTH 120 and 120,000, so
#: NO fixture age fell anywhere in the legitimate 120 ms .. 120,000 ms range
#: and nothing in the file could tell the seconds-to-milliseconds conversion
#: from its absence. The mutant survived every one of the 21 tests.
#:
#: WHAT THAT MUTANT DOES IN PRODUCTION, demonstrated live 2026-10-13: a
#: watcher built with `bound_s=0.120` (arithmetically identical to the mutant
#: at the shipped 120.0) against a feed 500 ms stale with repeating bytes
#: RESTARTED THE APP, where the correct bound refuses. On the live link
#: `X-Frame-Interval-Ms` measured 100.035, so a 120 ms "bound" is about ONE
#: FRAME INTERVAL: two fetches inside one capture interval already return
#: byte-identical bodies by design (the reason `PAIR_GAP_S` exists), so the
#: confirmation signal cannot save it and the robot's app would be restarted
#: every half-second of ordinary jitter.
#:
#: 500 ms is chosen inside the interval and ~5 frame intervals on that link:
#: far enough above 120 ms that the mutant certainly fires, and three orders
#: of magnitude below the real bound.
MID_AGE_MS = 500.0


def test_an_age_inside_the_bounds_own_unit_does_not_trigger(robot):
    """A 500 ms age with repeating bytes is NOT a freeze. The unit is ms.

    This is the arm the whole file was missing: the bytes really are
    byte-identical (`confirmed` is True, so the conjunction's second signal is
    satisfied and only the UNIT of the first can refuse), and the age is
    inside the legitimate range no other fixture reaches.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)
    # repeating bytes, and an honest age of 500 ms: a slow feed, or a pair of
    # fetches that straddled one dropped frame. Not a day-long freeze.
    bot.freeze(age_ms=MID_AGE_MS, seq=FRESH_SEQ)

    for _ in range(2 * ch.CONSECUTIVE_REQUIRED):
        assert watcher.tick() is None
        clock.advance(ch.WATCH_PERIOD_S)

    obs = watcher.last_observation
    assert obs is not None
    assert obs.confirmed is True, (
        "the two fetches really were byte-identical, so the only thing that "
        "can refuse this observation is the UNIT of the age bound")
    assert obs.trigger is False, (
        f"{MID_AGE_MS} ms is inside the {ch.FROZEN_BOUND_S} s bound: the "
        f"bound is SECONDS and the header is MILLISECONDS, so the comparison "
        f"is against {ch.FROZEN_BOUND_S * 1000.0} ms, not "
        f"{ch.FROZEN_BOUND_S} ms")
    assert obs.frozen is False
    assert watcher.consecutive == 0
    assert watcher.heals == 0
    assert bot.stops == 0 and bot.started == []
    assert rows == []
    assert watcher.reading() == ch.READING_WATCHING


@pytest.mark.parametrize(
    ("age_ms", "triggers"),
    [
        # the interval no fixture in this file reached, both ends and a middle
        (121.0, False),
        (MID_AGE_MS, False),
        (60_000.0, False),
        (ch.FROZEN_BOUND_S * 1000.0 - 1.0, False),
        # the bound itself is inclusive (`>=`), and one millisecond past it
        (ch.FROZEN_BOUND_S * 1000.0, True),
        (ch.FROZEN_BOUND_S * 1000.0 + 1.0, True),
    ],
)
def test_the_trigger_is_the_age_in_milliseconds_against_the_bound_in_seconds(
        robot, age_ms, triggers):
    """The conversion, driven across the interval and over the edge.

    Spelled as `FROZEN_BOUND_S * 1000.0` rather than as 120000, because an
    expectation computed by the code under test is not an expectation and a
    literal here would drift from the constant the next time the bound moves.
    The two numbers that ARE literal -- 121.0 and 60,000.0 -- are inside the
    interval at any plausible bound and are the point of the case.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, arm=False)
    bot.freeze(age_ms=age_ms, seq=FRESH_SEQ)

    obs = watcher.observe()
    assert obs.confirmed is True, "the bytes repeat in every case here"
    assert obs.trigger is triggers, (
        f"age {age_ms} ms against a {ch.FROZEN_BOUND_S} s bound "
        f"({ch.FROZEN_BOUND_S * 1000.0} ms): expected trigger={triggers}")
    assert obs.frozen is triggers


def test_the_healed_verdict_reads_the_age_in_milliseconds_too(robot):
    """THE BOUND'S UNIT AT ITS SECOND SITE: `_heal`'s healed verdict.

    `self.bound_s * 1000.0` appears TWICE in `camera_heal.py` -- the trigger
    in `observe()` and the verdict in `_heal`:

        row["healed"] = bool(after.served
                             and (after.age_ms or 0.0) < self.bound_s * 1000.0
                             and row["sha_changed"] is True)

    and the verdict had the SAME fixture-straddling hole as the trigger, for
    the same reason: a restart in this file either set the age to
    `FRESH_AGE_MS` (36.062) or left it at `STALL_AGE_MS` (93,048,378), and 120
    and 120,000 give the same answer for both. Driven 2026-10-13, the mutant
    `self.bound_s * 1000.0` -> `self.bound_s` at that line passed all 38 tests
    in this file, the 17 new ones included.

    WHAT IT COSTS IN PRODUCTION. A camera that came back on a SLOW feed -- a
    post-restart frame a few hundred milliseconds old, which the shell's own
    ~29 s device reopen makes an ordinary state -- would be recorded
    `healed: false` beside `restart_ok: true`. That row's whole purpose is to
    say "a restart is not the fix for this one"; read off a camera that WAS
    fixed it would send a person after a fault that is not there, and it would
    leave `heals_not_healed` climbing on every successful heal, so the one
    counter that says the self-heal is not working would say so while it was.

    `heal_age_ms` is the lever this needed and the reason it exists: an honest
    500 ms post-restart age, INSIDE the bound in milliseconds and OVER it in
    seconds, which is the only place a wrong unit and a right one disagree.
    """
    bot = robot()                       # heals_camera=True: the camera returns
    bot.heal_age_ms = MID_AGE_MS        # ...on a feed 500 ms behind
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)
    bot.freeze()

    # THE FIXTURE IS THE DISCRIMINATING ONE, and this is why, spelled from the
    # constant rather than as 120000:
    assert MID_AGE_MS < ch.FROZEN_BOUND_S * 1000.0, (
        "the post-restart age must be INSIDE the bound read in milliseconds")
    assert MID_AGE_MS > ch.FROZEN_BOUND_S, (
        "and OVER it read in seconds -- otherwise a wrong unit and a right "
        "one give the same verdict and the fixture measures nothing")

    watcher.tick()
    watcher.tick()
    out = watcher.tick()
    assert out is not None and out["healing"] is True

    assert len(outcomes(rows)) == 1
    row = outcomes(rows)[0]
    assert row["restart_ok"] is True
    assert row["age_before_ms"] == pytest.approx(STALL_AGE_MS)
    assert row["age_after_ms"] == pytest.approx(MID_AGE_MS), (
        "the fake really did come back at the post-restart age under test")
    assert row["sha_changed"] is True, (
        "the frame moved, so the verdict turns on the AGE and nothing else")
    assert row["seq_advanced"] is True
    assert row["healed"] is True, (
        f"age_after {row['age_after_ms']} ms is inside the "
        f"{ch.FROZEN_BOUND_S} s bound ({ch.FROZEN_BOUND_S * 1000.0} ms) and "
        f"the sha changed: the camera CAME BACK. A verdict reading the bound "
        f"as {ch.FROZEN_BOUND_S} ms calls this `not_healed`")

    assert watcher.heals == 1
    assert watcher.heals_not_healed == 0, (
        "the counter that says the self-heal is not working must not move on "
        "a heal that worked")
    assert watcher.reading() == ch.READING_HEALED
    assert watcher.snapshot()["last_heal"]["healed"] is True


# ===========================================================================
# "CONSECUTIVE" MEANS CONSECUTIVE. Second hole from the same audit: no test
# drove a healthy observation BETWEEN two frozen ones, so dropping the reset
# survived.
# ===========================================================================


def test_a_healthy_observation_between_frozen_ones_resets_the_count(robot):
    """frozen, HEALTHY, frozen, frozen -- and no heal.

    THE HOLE. Every frozen test above drives an unbroken run of frozen
    observations, so `self.consecutive = 0` in `observe()`'s else branch could
    be deleted and the whole file stayed green. Without it the hysteresis
    degrades from "three IN A ROW" to "three EVER": three isolated frozen
    observations spread across days -- one proxy answering from its own cache
    on Monday, one route restarted between two fetches on Wednesday, one clock
    step on Friday -- would take an app restart on the third, which is the
    "worked once then fired 33 times by itself" failure the hysteresis exists
    to prevent.

    The sequence is the smallest one that can see it: at step 4 the correct
    code stands at 2 and refuses, and code without the reset stands at 3 and
    heals.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)
    drive_stop(bot, clock)

    # 1. frozen
    bot.freeze()
    assert watcher.tick() is None
    assert watcher.consecutive == 1
    clock.advance(ch.WATCH_PERIOD_S)

    # 2. HEALTHY -- the observation the file never drove in the middle of a run
    bot.frozen = False
    bot.age_ms = FRESH_AGE_MS
    assert watcher.tick() is None
    obs = watcher.last_observation
    assert obs is not None and obs.frozen is False, "step 2 really was healthy"
    assert watcher.consecutive == 0, (
        "a healthy observation RESETS the count; without this the hysteresis "
        "is 'three ever', not 'three in a row'")
    clock.advance(ch.WATCH_PERIOD_S)

    # 3. frozen again
    bot.freeze()
    assert watcher.tick() is None
    assert watcher.consecutive == 1
    clock.advance(ch.WATCH_PERIOD_S)

    # 4. frozen again -- THREE frozen observations have now happened, but only
    #    TWO in a row, so nothing may be posted.
    assert watcher.tick() is None
    assert watcher.consecutive == 2, (
        "three frozen observations have happened and only two were "
        "consecutive, so the count must read 2")

    assert watcher.observations == 4
    assert watcher.heals == 0
    assert watcher.would_have_healed == 0
    assert bot.stops == 0 and bot.started == [], (
        "three frozen observations that were not three IN A ROW must not "
        "restart the robot's app")
    assert rows == []
    assert watcher.reading() == ch.READING_FROZEN

    # and the third CONSECUTIVE one does heal, so the test is not merely
    # asserting that nothing ever happens
    clock.advance(ch.WATCH_PERIOD_S)
    out = watcher.tick()
    assert out is not None and out["healing"] is True
    assert watcher.consecutive == 0 and watcher.heals == 1


# ===========================================================================
# THE OPERATOR LINE'S NUMBERS COME FROM THE CONSTANTS
# ===========================================================================

#: Every spelled-out small number, so the assertion below is about the CLASS
#: and not about the one word that was wrong. The line read "a camera that
#: FOUR app restarts did not fix" while `HEALS_PER_HOUR` was 3 -- a leftover
#: of the refuted 900x4 draft, contradicting its own `%d` in the same breath.
NUMBER_WORDS = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve",
)


def test_the_ceiling_line_names_the_real_cap_and_spells_no_number_in_words(
        robot, caplog):
    """THE ASSERTION THAT WOULD HAVE CAUGHT THE WRONG NUMBER.

    An unasserted operator string is how a wrong number reaches a person: the
    CRITICAL line a human reads at 3 a.m. said FOUR restarts against a cap of
    three, and no test looked at it. So this asserts the class rather than the
    instance -- no number anywhere in the line is spelled in words, every
    digit in it is the real measured count or the real constant, and the cap
    is read from `ch.HEALS_PER_HOUR` rather than written out, so Ryan's next
    change to it moves this test instead of leaving a stale literal.
    """
    cap = ch.HEALS_PER_HOUR
    bot = robot(heals_camera=False)
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, min_heal_gap_s=1.0)
    drive_stop(bot, clock)
    bot.freeze()

    watcher.tick()
    watcher.tick()
    for _ in range(cap):
        bot.state = "running"
        bot.freeze()
        watcher.tick()
        clock.advance(5.0)

    caplog.clear()
    with caplog.at_level("CRITICAL"):
        bot.state = "running"
        bot.freeze()
        out = watcher.tick()
    assert out is not None and out["reason"] == ch.REASON_REFUSED_CEILING

    lines = [r.getMessage() for r in caplog.records if r.levelname == "CRITICAL"]
    assert len(lines) == 1, lines
    line = lines[0]
    assert "CEILING HIT" in line

    # 1. the real count, and the real cap, both present
    assert f"{cap} app restarts" in line, (
        f"the line must name the heals actually taken ({cap}); it reads: {line}")
    assert f"ceiling of {cap} an hour" in line, (
        f"the line must name the cap from HEALS_PER_HOUR; it reads: {line}")

    # THE SENTENCE THIS SITE WRITES, with the detector's interpolated `why`
    # taken out by name. `why` is `observe()`'s own description and carries
    # "two fetches byte-identical" -- the pair is a fixed property of the
    # design (`observe()` takes exactly two) and not a constant that can drift,
    # so it is excluded here rather than silently making the clause below
    # unassertable. The fault was in THIS site's format string.
    why = out["why"]
    assert why in line
    sentence = line.replace(why, " ")

    # 2. NO NUMBER IN WORDS. This is the clause that catches the fault: "four"
    #    was a word, so no digit check could ever have seen it.
    words = set(sentence.lower().replace(",", " ").replace(".", " ").split())
    spelled = sorted(words & set(NUMBER_WORDS))
    assert spelled == [], (
        f"the ceiling line spells {spelled} in words; every number in an "
        f"operator line comes from a constant or a measurement so it cannot "
        f"drift. The line reads: {line}")

    # 3. and no digit in the line is a number this watcher does not hold
    digits = {int(t) for t in sentence.replace(",", " ").split() if t.isdigit()}
    assert digits <= {cap, len(watcher._heal_times)}, (
        f"the line carries {sorted(digits)}; only the measured count and the "
        f"cap belong in it. The line reads: {line}")

    # the repair line is still the only lever, and still named
    assert "needs a person" in line


# ===========================================================================
# THE `decided` ROW WRITES ON A CHANGE OF REASON, NEVER PER TICK
# ===========================================================================


def test_a_frozen_disarmed_stall_writes_one_row_not_one_per_tick(robot):
    """MEASURED: 118 `decided` rows an hour became 1.

    The shape that ships first is HEAL on, ARM off, and its reason is
    `disarmed` for the whole stall: `self.arm` is assigned once in
    `__init__`, so no heal is taken, `_heal_times` stays empty and the floor
    and ceiling gates can never fire. Against the real 25.8 h stall the
    per-tick rule wrote about 3,044 identical rows.

    AND NOTHING IS LOST, which is the half that makes the suppression
    legitimate: `would_have_healed` still counts every tick.
    """
    ticks = 120                      # one hour at WATCH_PERIOD_S
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, arm=False)
    bot.freeze()

    for _ in range(ticks):
        watcher.tick()
        clock.advance(ch.WATCH_PERIOD_S)

    assert watcher.observations == ticks
    # the decision was taken on every tick past the hysteresis
    expected_decisions = ticks - (ch.CONSECUTIVE_REQUIRED - 1)
    assert watcher.would_have_healed == expected_decisions
    # and exactly ONE row was written for them
    assert len(decided(rows)) == 1, [r["reason"] for r in decided(rows)]
    assert outcomes(rows) == []
    row = decided(rows)[0]
    assert row["reason"] == ch.REASON_DISARMED
    assert row["run_row"] == ch.RUN_ROW_OPEN
    assert row["run_seq"] == 1
    assert row["run_ticks"] == 1
    assert row["run_suppressed"] == 0
    assert row["run_first_ts"] is not None

    # the rule's own counter reconciles with what it dropped
    assert watcher.suppressed_rows == expected_decisions - 1
    snap = watcher.snapshot()
    assert snap["run_reason"] == ch.REASON_DISARMED
    assert snap["run_ticks"] == expected_decisions
    assert snap["suppressed_rows"] == expected_decisions - 1


def test_the_close_row_carries_the_runs_extent(robot):
    """"Frozen and refused for N ticks from T1 to T2", from ONE row.

    A row written only on a change of reason says THAT the reason changed and
    not HOW LONG the run lasted, and `/health` cannot make up the difference
    because a snapshot is a snapshot -- after a brain restart the extent is
    gone. This repo's own `state.mute` read once became "muted since 05:18Z"
    in seven messages through an unmute and a re-mute for exactly that reason.
    So the close row carries the extent, and this is the assertion that it
    does.
    """
    ticks = 20
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, arm=False)
    bot.freeze()

    for _ in range(ticks):
        watcher.tick()
        clock.advance(ch.WATCH_PERIOD_S)
    assert len(decided(rows)) == 1, "the open row, and nothing repeated"
    opened = decided(rows)[0]

    # the camera comes back by some other route: the run ENDS
    bot.frozen = False
    bot.age_ms = FRESH_AGE_MS
    watcher.tick()

    assert len(decided(rows)) == 2
    closed = decided(rows)[1]
    assert closed["run_row"] == ch.RUN_ROW_CLOSE
    assert closed["run_seq"] == opened["run_seq"] == 1
    assert closed["reason"] == ch.REASON_DISARMED, (
        "the close row wears the reason of the run it closes, so a query on "
        "`reason` still finds the whole run")
    assert closed["run_closed_by"] == ch.RUN_CLOSED_RECOVERED

    # THE EXTENT. N ticks, T1, T2, and the length measured on the monotonic.
    decisions = ticks - (ch.CONSECUTIVE_REQUIRED - 1)
    assert closed["run_ticks"] == decisions
    assert closed["run_suppressed"] == decisions - 1
    assert closed["run_first_ts"] == opened["run_first_ts"]
    assert closed["run_last_ts"] is not None
    assert closed["run_last_ts"] > closed["run_first_ts"], (
        "T2 after T1, and both readable without a join")
    # the run really did span (decisions - 1) periods of 30 s plus the pair
    # gaps the observation itself slept
    assert closed["run_s"] == pytest.approx(
        (decisions - 1) * (ch.WATCH_PERIOD_S + watcher.pair_gap_s))
    assert closed["run_closed_s_ago"] == pytest.approx(
        ch.WATCH_PERIOD_S + watcher.pair_gap_s)

    # and the run is over, so `/health` says no run is open
    snap = watcher.snapshot()
    assert snap["run_reason"] is None
    assert snap["run_ticks"] == 0
    assert watcher.reading() == ch.READING_WATCHING


def test_the_close_rows_readings_are_the_runs_LAST_ones_not_its_first(robot):
    """A row stamped at close time carrying open-time readings would be a
    stale reading wearing a fresh stamp -- the fault this project paid for with
    a snapshot named for when it was WRITTEN carrying a body 7.4 min older.

    On a frozen feed the age climbs by the run's whole length, and that climb
    IS the evidence the freeze never broke, so it has to be the late reading.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, arm=False)
    bot.freeze(age_ms=STALL_AGE_MS)

    for _ in range(5):
        watcher.tick()
        # the Pi's own age field climbs while the capture stays dead
        bot.age_ms += 1_000.0
        clock.advance(ch.WATCH_PERIOD_S)
    opened = decided(rows)[0]

    bot.frozen = False
    bot.age_ms = FRESH_AGE_MS
    watcher.tick()
    closed = decided(rows)[1]

    assert closed["age_ms"] > opened["age_ms"], (
        "the close row's age is the run's LAST reading, not an echo of the "
        f"open row's ({closed['age_ms']} against {opened['age_ms']})")
    assert closed["sha16"] is not None and closed["nbytes"] == STALL_BYTES


def test_the_first_row_of_a_new_run_is_never_suppressed(robot):
    """Two separate freezes are two runs, and the second one's first row is
    written.

    THE WAY THIS RULE BREAKS SILENTLY: if the run bookkeeping survived the gap
    between two episodes, the second freeze's first decided tick would carry
    the same reason as the first freeze's last one, read as a continuation,
    and be suppressed -- so a stall would produce NO row at all. The episode
    boundary clears the run for that reason, in both places it happens.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, arm=False)

    for episode in (1, 2):
        bot.freeze()
        for _ in range(ch.CONSECUTIVE_REQUIRED + 2):
            watcher.tick()
            clock.advance(ch.WATCH_PERIOD_S)
        bot.frozen = False
        bot.age_ms = FRESH_AGE_MS
        watcher.tick()
        clock.advance(ch.WATCH_PERIOD_S)
        opens = [r for r in decided(rows) if r["run_row"] == ch.RUN_ROW_OPEN]
        assert len(opens) == episode, (
            f"freeze {episode} must have written its own open row; "
            f"opens so far: {[(r['run_seq'], r['reason']) for r in opens]}")

    opens = [r for r in decided(rows) if r["run_row"] == ch.RUN_ROW_OPEN]
    closes = [r for r in decided(rows) if r["run_row"] == ch.RUN_ROW_CLOSE]
    assert [r["run_seq"] for r in opens] == [1, 2]
    assert [r["run_seq"] for r in closes] == [1, 2]
    assert all(r["reason"] == ch.REASON_DISARMED for r in decided(rows))


def test_the_shipped_constants_cannot_flip_the_reason_every_tick(robot):
    """THE STRUCTURAL HALF OF THE OSCILLATION ANSWER, driven rather than argued.

    A bare change-of-reason rule is defeated by a reason that flips every
    tick: it writes a row every tick again. At the shipped constants that is
    unreachable, and the reason is the ORDER of the gates -- `frozen` appends
    `now` to `_heal_times` before it heals, the floor is read before the
    ceiling, so the tick after a heal is inside the floor by construction and
    `refused_min_interval` then holds for ceil(900/30) = 30 ticks. This drives
    a three-hour armed stall against a camera a restart does not fix and reads
    the run lengths back, so the claim is a measurement.
    """
    bot = robot(heals_camera=False)
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows)       # the shipped floor and cap
    drive_stop(bot, clock)
    bot.freeze()

    reasons: list[str] = []
    for _ in range(360):                           # 3 h at WATCH_PERIOD_S
        bot.state = "running"
        bot.freeze()
        out = watcher.tick()
        if out is not None:
            reasons.append(out["reason"])
        clock.advance(ch.WATCH_PERIOD_S)

    # the run lengths, in order
    runs: list[tuple[str, int]] = []
    for reason in reasons:
        if runs and runs[-1][0] == reason:
            runs[-1] = (reason, runs[-1][1] + 1)
        else:
            runs.append((reason, 1))

    assert {r for r, _ in runs} == {
        ch.REASON_FROZEN, ch.REASON_REFUSED_INTERVAL, ch.REASON_REFUSED_CEILING,
    }, runs
    # `frozen` is exactly one tick, every time: the heal closes the floor.
    assert {n for r, n in runs if r == ch.REASON_FROZEN} == {1}, runs
    # and the floor then holds for a whole floor's worth of ticks, so no
    # two-value flip of period 1 or 2 exists at these constants.
    #
    # MEASURED 28 ticks at the shipped constants: the floor is 900 s and a
    # refused tick costs WATCH_PERIOD_S + PAIR_GAP_S = 31 s, less the heal
    # tick's own AFTER_SETTLE_S and the restart's poll sleeps, which the
    # clock also advances. The claim is NOT the exact figure -- it is that the
    # figure is nowhere near the 1 or 2 that would defeat a change-of-reason
    # rule -- so the assertion is a window, with an upper end so it cannot
    # pass vacuously on an absurd number. The LAST run is dropped: the drive
    # ended inside it, so its length is a property of the drive.
    interval_runs = [n for r, n in runs if r == ch.REASON_REFUSED_INTERVAL]
    completed = interval_runs[:-1]
    assert completed, runs
    assert 20 <= min(completed) <= 31, (
        f"the floor must pin tens of consecutive ticks, not one or two; "
        f"completed run lengths were {completed}")
    assert min(n for r, n in runs if r != ch.REASON_FROZEN) >= 2, runs


def test_a_reason_that_flips_every_tick_never_costs_more_than_a_row_a_tick(
        robot):
    """THE PROPERTY THAT CLOSES THE OSCILLATION TRAP, whatever the reasons do.

    The structural argument above holds at the shipped constants and an
    operator can change them, so the rule itself is made monotone rather than
    relying on the arithmetic: the close row is written ONLY when a tick was
    actually suppressed, so a run of n decided ticks of which s were
    suppressed writes `(n - s) + (1 if s else 0)` rows, which is at most n for
    every n and s. An UNCONDITIONAL open/close pair would be WORSE than the
    per-tick rule it replaces, because a one-tick run would cost two rows.

    DRIVEN AT THE RULE'S OWN ENTRY POINT, because the reasons are the input
    being varied and no fixture of the real gates can produce an arbitrary
    sequence of them: `_decided_row` is where the rule lives, and feeding it a
    sequence is the only way to assert a property quantified over sequences.
    """
    bot = robot()
    clock = Clock()
    watcher = build_watcher(bot, clock, [], arm=False)

    sequences = {
        "flipping every tick": [ch.REASON_FROZEN, ch.REASON_REFUSED_INTERVAL] * 15,
        "one long run": [ch.REASON_DISARMED] * 30,
        "three blocks": ([ch.REASON_DISARMED] * 10 + [ch.REASON_REFUSED_CEILING] * 10
                         + [ch.REASON_REFUSED_WEDGED] * 10),
        "a singleton between two runs": ([ch.REASON_DISARMED] * 5
                                         + [ch.REASON_FROZEN]
                                         + [ch.REASON_DISARMED] * 5),
    }
    for label, reasons in sequences.items():
        rows: list[dict[str, Any]] = []
        watcher.ledger = rows.append
        watcher._run_reason = None
        watcher._run_ticks = watcher._run_suppressed = 0
        for i, reason in enumerate(reasons):
            clock.advance(ch.WATCH_PERIOD_S)
            watcher._decided_row({
                EVENT: CAMERA_HEAL_DECIDED_EVENT, "reason": reason,
                "healing": False, "why": label, "age_ms": float(i),
                "seq": i, "sha16": "0" * 16, "nbytes": 1,
            })
        watcher._close_run(ch.RUN_CLOSED_STOPPED)
        assert len(rows) <= len(reasons), (
            f"{label}: {len(rows)} rows for {len(reasons)} decided ticks -- "
            "this rule must never write more than the per-tick rule it "
            f"replaces. Rows: {[(r['run_row'], r['reason']) for r in rows]}")

    # and the literal numbers for the two extremes, spelled out rather than
    # recomputed by the code under test
    rows = []
    watcher.ledger = rows.append
    watcher._run_reason = None
    watcher._run_ticks = watcher._run_suppressed = 0
    for _ in range(30):
        clock.advance(ch.WATCH_PERIOD_S)
        watcher._decided_row({EVENT: CAMERA_HEAL_DECIDED_EVENT,
                              "reason": ch.REASON_DISARMED, "healing": False})
    watcher._close_run(ch.RUN_CLOSED_STOPPED)
    assert len(rows) == 2, "one run of thirty ticks is one open and one close"
    assert [r["run_row"] for r in rows] == [ch.RUN_ROW_OPEN, ch.RUN_ROW_CLOSE]
    assert rows[1]["run_ticks"] == 30 and rows[1]["run_suppressed"] == 29


def test_a_healing_row_is_never_suppressed(robot):
    """`healing: true` is the record that a restart was ISSUED, so it is never
    dropped as a repetition.

    The module's reading "a `decided` row with `healing: true` and no matching
    `outcome` row means the process died mid-heal" is only true while the two
    are one-for-one. At the shipped constants a `frozen` run is one tick long
    and the question cannot arise; with the floor under the period it can, and
    one `decided` row against ten `outcome` rows would destroy that
    correspondence silently.
    """
    bot = robot(heals_camera=False)
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(
        bot, clock, rows, min_heal_gap_s=1.0, heals_per_hour=10_000)
    drive_stop(bot, clock)
    bot.freeze()

    for _ in range(12):
        bot.state = "running"
        bot.freeze()
        watcher.tick()
        clock.advance(ch.WATCH_PERIOD_S)

    healed_rows = [r for r in decided(rows) if r.get("healing") is True]
    assert watcher.heals == 10, watcher.heals
    assert len(healed_rows) == watcher.heals, (
        "every heal must have its own `decided` row, or 'a decided row with "
        "healing true and no outcome row' stops meaning anything")
    assert len(outcomes(rows)) == watcher.heals
    assert watcher.suppressed_rows == 0, (
        "nothing was suppressed here: every tick healed, and a healing row "
        "is never a repetition")


@pytest.mark.asyncio
async def test_stopping_the_watcher_closes_the_open_run(robot):
    """A shutdown is the one run-ending event the next tick cannot report.

    Without this flush, a stall in progress when the brain restarts leaves an
    open row whose extent nothing ever states -- and the extent is exactly
    what `/health` cannot carry across a restart.
    """
    bot = robot()
    clock = Clock()
    rows: list[dict[str, Any]] = []
    watcher = build_watcher(bot, clock, rows, arm=False)
    bot.freeze()

    for _ in range(6):
        await watcher.once()
        clock.advance(ch.WATCH_PERIOD_S)
    assert len(decided(rows)) == 1

    await watcher.stop()

    assert len(decided(rows)) == 2
    closed = decided(rows)[1]
    assert closed["run_row"] == ch.RUN_ROW_CLOSE
    assert closed["run_closed_by"] == ch.RUN_CLOSED_STOPPED
    assert closed["run_ticks"] == 6 - (ch.CONSECUTIVE_REQUIRED - 1)
    assert closed["run_first_ts"] and closed["run_last_ts"]
    assert closed["run_s"] > 0
