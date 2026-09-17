"""`latest.jpg` with the header that does not exist today, and the way back.

results 31 C.5.2, re-verified in results 37 B.1.5 against the live endpoint:
the response carries `Server, Date, Content-Type, Content-Length,
Cache-Control, ETag` and nothing else -- no timestamp of any kind, which is
why "the perception/link split cannot be measured". These tests are the
other side of that sentence.
"""

from __future__ import annotations

import http.client
import json
import os
import time

import pytest
from body.shell import clock as clockmod
from body.shell import config as configmod
from body.shell.app import BodyShell


class FakeClocks:
    def __init__(self) -> None:
        self.mono_s = 1000.0
        self.wall_s = 1_789_298_174.0

    def mono(self) -> float:
        return self.mono_s

    def wall(self) -> float:
        return self.wall_s + (self.mono_s - 1000.0)

    def advance(self, seconds: float) -> None:
        self.mono_s += seconds


def make_shell(tmp_path, *, frame_source="none", synced=False, spawn=None, manual=False):
    """`manual=True` stops the background poller before it runs.

    Otherwise the poller and the test both call `store.poll()` and the
    sequence -- correctly -- counts both, which makes an assertion about
    `seq == 1` a race rather than a claim about the code.

    `camera_enabled=False` is NAMED here and is not inherited from the
    default, which task 40 B.1 turned on. These tests are about the
    `BODY_FRAME_SOURCE` path, and with the camera on the camera IS the frame
    source (`app.py`: `PushSource(JPEG_SINK)` wins and the log line says so),
    so `source` reads `push:jpeg_sink` and every `frame_source` argument
    below is ignored. A test that wants the poller says so.
    """
    fakes = FakeClocks()
    marker = tmp_path / "synchronized"
    if synced:
        marker.write_text("")
    clock = clockmod.Clock(mono=fakes.mono, wall=fakes.wall, marker_path=str(marker))
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1",),
        http_port=0,
        frame_source=frame_source,
        camera_enabled=False,
        status_period_s=60.0,
        tick_s=0.02,
        daemon_base="http://127.0.0.1:65501",
        previous_app="rrrobot",
    )
    shell = BodyShell(cfg, version="0.1.0", clock=clock, spawn=spawn, install_logging=False)
    if manual:
        shell.poller.stop()
    shell.start()
    return shell, fakes


def get(shell, path, method="GET", headers=None):
    port = shell.http_server.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(method, path, headers=headers or {})
    resp = conn.getresponse()
    body = resp.read()
    out = (resp.status, dict(resp.getheaders()), body)
    conn.close()
    return out


def test_no_frame_answers_503_which_perception_reads_as_dark(tmp_path) -> None:
    """`ingest_head.fetch`: 503 -> DARK, "the app is up, the pipeline is not"."""
    shell, _ = make_shell(tmp_path)
    try:
        status, headers, body = get(shell, "/camera/latest.jpg")
        assert status == 503
        payload = json.loads(body)
        assert payload["camera"] == "unknown"
        assert payload["source"] == "none"
        # Even with no frame the clock flag is on the wire.
        assert headers["X-Clock-Synced"] == "0"
        assert headers["X-Frame-Seq"] == "0"
        assert "X-Frame-Ts-Mono" not in headers
    finally:
        shell.stop()


def test_a_frame_carries_the_timestamp_header_the_split_needs(tmp_path) -> None:
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8" + b"x" * 100)
    shell, fakes = make_shell(tmp_path, frame_source=f"file:{jpeg}", manual=True)
    try:
        frame = shell.frames_store.poll()
        assert frame is not None
        fakes.advance(0.012)  # 12 ms between capture and the request
        status, headers, body = get(shell, "/camera/latest.jpg")
        assert status == 200
        assert headers["Content-Type"] == "image/jpeg"
        assert headers["Content-Length"] == str(len(body))
        assert headers["Cache-Control"] == "no-cache"
        assert headers["ETag"] == shell.frames_store.etag()
        # The new ones.
        assert headers["X-Frame-Seq"] == "1"
        assert float(headers["X-Frame-Ts-Mono"]) == frame.mono_s
        assert 11.0 <= float(headers["X-Frame-Age-Ms"]) <= 13.0
        assert headers["X-Clock-Synced"] == "0"
        assert float(headers["X-Body-Uptime-S"]) > 0
        # Absent, not wrong: this Pi does not know what time it is.
        assert "X-Frame-Ts" not in headers
        assert headers["Server"].startswith("hexapod-body/0.1.0")
    finally:
        shell.stop()


def test_the_wall_timestamp_appears_only_once_the_clock_is_synced(tmp_path) -> None:
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8one")
    shell, _ = make_shell(tmp_path, frame_source=f"file:{jpeg}", synced=True, manual=True)
    try:
        shell.frames_store.poll()
        status, headers, _ = get(shell, "/camera/latest.jpg")
        assert status == 200
        assert headers["X-Clock-Synced"] == "1"
        assert headers["X-Frame-Ts"].endswith("Z")
        assert len(headers["X-Frame-Ts"]) == len("2026-09-14T03:12:00.004Z")
    finally:
        shell.stop()


def test_if_none_match_answers_304_so_perceptions_conditional_get_still_works(
    tmp_path,
) -> None:
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8one")
    shell, _ = make_shell(tmp_path, frame_source=f"file:{jpeg}", manual=True)
    try:
        shell.frames_store.poll()
        etag = shell.frames_store.etag()
        status, headers, body = get(
            shell, "/camera/latest.jpg", headers={"If-None-Match": etag}
        )
        assert status == 304
        assert body == b""
        assert headers["ETag"] == etag
        assert headers["X-Frame-Seq"] == "1"
        # A new capture changes the ETag, so the next conditional GET is a 200.
        jpeg.write_bytes(b"\xff\xd8two")
        os.utime(jpeg, (2000, 2000))
        shell.frames_store.poll()
        status, headers, body = get(
            shell, "/camera/latest.jpg", headers={"If-None-Match": etag}
        )
        assert status == 200
        assert headers["X-Frame-Seq"] == "2"
        assert body == b"\xff\xd8two"
    finally:
        shell.stop()


#: results 31 C.5.2, re-verified in results 37 B.1.5 against the LIVE old
#: endpoint: the full response header set, and nothing else. Typed out here
#: rather than derived from the response, because a check that reads the
#: value it is checking asserts nothing.
V1_HEADERS = frozenset(
    {"Server", "Date", "Content-Type", "Content-Length", "Cache-Control", "ETag"}
)


def test_a_v1_reader_sees_exactly_the_six_headers_it_parsed_before(tmp_path) -> None:
    """Everything slice 2 adds is an `X-` header BESIDE the six, never a change
    to one of them.

    A v1 reader is today's perception, unchanged. It parses `ETag` (shape and
    value), `Content-Type`, `Content-Length`, and probes the connection mode;
    it ignores headers it does not know. So the test is in two halves: the six
    are present with exactly their old shapes, and everything else on the
    response begins with `X-`.
    """
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8" + b"x" * 100)
    shell, _ = make_shell(tmp_path, frame_source=f"file:{jpeg}", manual=True)
    try:
        shell.frames_store.poll()
        status, headers, body = get(shell, "/camera/latest.jpg")
        assert status == 200
        assert V1_HEADERS <= set(headers)
        extra = set(headers) - V1_HEADERS
        assert all(name.startswith("X-") for name in extra), extra
        # The six, each with the shape 4.10.4 froze.
        assert headers["Content-Type"] == "image/jpeg"
        assert headers["Content-Length"] == str(len(body))
        assert headers["Cache-Control"] == "no-cache"  # NOT no-store: 304 needs it
        assert headers["ETag"].startswith('"') and "-j" in headers["ETag"]
        assert headers["Server"].startswith("hexapod-body/")
        assert headers["Date"]
        # And no `Last-Modified`, which the old endpoint did not send either:
        # adding one would give a v1 reader a wall-clock stamp from a Pi whose
        # clock may be hours wrong (results 37 B.1.5's +5 h 21 m step).
        assert "Last-Modified" not in headers

        # The 304 half: same rule, and no body.
        status, headers, body = get(
            shell, "/camera/latest.jpg", headers={"If-None-Match": shell.frames_store.etag()}
        )
        assert status == 304 and body == b""
        extra = set(headers) - V1_HEADERS
        assert all(name.startswith("X-") for name in extra), extra
    finally:
        shell.stop()


def test_seen_to_fail_the_header_check_would_notice_a_seventh_plain_header(
    tmp_path,
) -> None:
    """The check above run once against a response that must fail it.

    Without this it would pass for ever on a server that sent nothing at all,
    or one whose extra headers happened to be absent -- the task 34/35 shape.
    """
    fabricated = {
        "Server": "hexapod-body/0.1.0",
        "Date": "Sun, 14 Sep 2026 03:12:00 GMT",
        "Content-Type": "image/jpeg",
        "Content-Length": "102",
        "Cache-Control": "no-cache",
        "ETag": '"abc-j1"',
        "Last-Modified": "Sun, 14 Sep 2026 03:11:59 GMT",
    }
    extra = set(fabricated) - V1_HEADERS
    assert extra == {"Last-Modified"}
    assert not all(name.startswith("X-") for name in extra)


def test_the_interval_header_is_the_pis_own_clock_differenced_with_itself(
    tmp_path,
) -> None:
    """C.2, and the one number that needs no cross-host assumption at all.

    A consumer cannot compute this for itself: a poller that answers 304 or
    drops a poll never sees the frames in between, so its own arrival deltas
    measure its polling and not the camera. The Pi differences two readings of
    ITS OWN monotonic clock, and what crosses the wire is a duration.
    """
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8one")
    shell, fakes = make_shell(tmp_path, frame_source=f"file:{jpeg}", manual=True)
    try:
        shell.frames_store.poll()
        _, headers, _ = get(shell, "/camera/latest.jpg")
        # No interval on the FIRST frame: there is nothing to difference
        # against, and a zero would be a measurement.
        assert "X-Frame-Interval-Ms" not in headers

        fakes.advance(0.128)  # 8 fps: ~128 ms, the JPEG branch's rate
        jpeg.write_bytes(b"\xff\xd8two")
        os.utime(jpeg, (2000, 2000))
        shell.frames_store.poll()
        fakes.advance(0.007)
        _, headers, _ = get(shell, "/camera/latest.jpg")
        assert float(headers["X-Frame-Interval-Ms"]) == pytest.approx(128.0, abs=0.01)
        # ...and the age is a DIFFERENT duration on the same clock: capture to
        # this reply, which is the Pi's half of the C.2 split.
        assert float(headers["X-Frame-Age-Ms"]) == pytest.approx(7.0, abs=0.01)
    finally:
        shell.stop()


# ==========================================================================
# The cache boundary: the header that makes the split nest (Part C.5)
# ==========================================================================


def test_the_intake_header_marks_where_the_cache_begins(tmp_path) -> None:
    """results 38 C.3 (second window) measured `fetch - age` at p50 -65.618 ms.

    The age is the age of a CACHED frame: the store keeps the newest frame and
    serves whatever is in hand, so it carries however long that frame sat
    waiting to be asked for. `X-Frame-Intake-Ms` ends exactly where the cache
    begins, so the age PARTITIONS:

        dwell = X-Frame-Age-Ms - X-Frame-Intake-Ms
    """
    shell, fakes = make_shell(tmp_path, manual=True)
    try:
        # The camera's shape: the capture instant is stamped on the pulling
        # thread and handed to `offer` a moment later. 4 ms of handoff.
        captured_at = fakes.mono_s - 0.004
        frame = shell.frames_store.offer(b"\xff\xd8jpeg", "test", captured_at)
        assert frame.intake_ms == pytest.approx(4.0, abs=0.001)

        fakes.advance(0.076)  # the frame sits in the cache, unasked for
        status, headers, _ = get(shell, "/camera/latest.jpg")
        assert status == 200

        age = float(headers["X-Frame-Age-Ms"])
        intake = float(headers["X-Frame-Intake-Ms"])
        dwell = age - intake
        # The signs first, because these are the two the next window can check
        # on a live response without knowing what the answer should be.
        assert intake >= 0.0, intake
        assert dwell >= 0.0, dwell
        # Then each of the three, known independently of the response.
        assert age == pytest.approx(80.0, abs=0.01)
        assert intake == pytest.approx(4.0, abs=0.01)
        assert dwell == pytest.approx(76.0, abs=0.01)

        # The intake belongs to the FRAME and the age to the REQUEST, which is
        # what makes their difference a dwell and not a second age: 40 ms
        # later the age has moved by 40 ms and the intake has not moved at all.
        fakes.advance(0.040)
        _, later, _ = get(shell, "/camera/latest.jpg")
        assert float(later["X-Frame-Intake-Ms"]) == intake
        assert float(later["X-Frame-Age-Ms"]) == pytest.approx(120.0, abs=0.01)
        assert float(later["X-Frame-Age-Ms"]) - intake == pytest.approx(116.0, abs=0.01)
    finally:
        shell.stop()


def test_seen_to_fail_window_2s_formula_is_negative_on_the_very_same_reply(
    tmp_path,
) -> None:
    """The disproved arithmetic, run once against a response that must fail it.

    `transport = fetch - age` on this reply is NEGATIVE -- the same sign
    window 2 measured on the robot -- while `dwell = age - intake` on the
    identical reply is positive. One response, two formulas, and the failing
    one is the one that was shipped.
    """
    shell, fakes = make_shell(tmp_path, manual=True)
    try:
        shell.frames_store.offer(b"\xff\xd8jpeg", "test", fakes.mono_s - 0.004)
        fakes.advance(0.076)  # 80 ms of age, 76 ms of it cache dwell

        started = time.perf_counter()
        status, headers, _ = get(shell, "/camera/latest.jpg")
        fetch_ms = (time.perf_counter() - started) * 1000.0
        assert status == 200

        age = float(headers["X-Frame-Age-Ms"])
        intake = float(headers["X-Frame-Intake-Ms"])

        # THE OLD MODEL, and it fails: a loopback fetch cannot take 80 ms.
        assert fetch_ms - age < 0.0, (fetch_ms, age)
        # THE NEW ONE, on the same two numbers, and it does not.
        assert age - intake > 0.0
        assert age - intake == pytest.approx(76.0, abs=0.01)
    finally:
        shell.stop()


def test_the_intake_rides_a_304_and_is_absent_from_a_503(tmp_path) -> None:
    """Both ends of the pair, and the reason they travel together.

    On a 304 the age and the intake describe the frame the reader ALREADY
    has: both are well defined, and the dwell derived from them is that
    frame's dwell -- which belongs to no round trip, because nothing was
    transferred. They are emitted together because suppressing one of a pair
    whose whole value is their difference leaves a reader deriving a dwell
    from a missing term. A 503 has no frame, so it carries neither.
    """
    shell, fakes = make_shell(tmp_path, manual=True)
    try:
        # 503 first: no frame at all.
        status, headers, _ = get(shell, "/camera/latest.jpg")
        assert status == 503
        assert "X-Frame-Intake-Ms" not in headers
        assert "X-Frame-Age-Ms" not in headers

        shell.frames_store.offer(b"\xff\xd8jpeg", "test", fakes.mono_s - 0.004)
        fakes.advance(0.076)
        status, headers, body = get(
            shell,
            "/camera/latest.jpg",
            headers={"If-None-Match": shell.frames_store.etag()},
        )
        assert status == 304 and body == b""
        assert float(headers["X-Frame-Intake-Ms"]) == pytest.approx(4.0, abs=0.01)
        assert float(headers["X-Frame-Age-Ms"]) == pytest.approx(80.0, abs=0.01)
    finally:
        shell.stop()


def test_seen_to_fail_a_frame_the_store_did_not_build_carries_no_intake(
    tmp_path,
) -> None:
    """The presence assertion above, run once against input that must fail it.

    `Frame.intake_ms` defaults to `None`, and the header is OMITTED rather
    than defaulted to zero, because a zero would read as a measurement of an
    instantaneous handoff. This plants exactly such a frame -- the shape a
    hand-built `Frame` or a future second writer would have -- and shows the
    check noticing, rather than passing on a fabricated 0.000.
    """
    from body.shell import framesource

    shell, fakes = make_shell(tmp_path, manual=True)
    try:
        planted = framesource.Frame(
            seq=1, data=b"\xff\xd8jpeg", mono_s=fakes.mono_s - 0.004, origin="by-hand"
        )
        assert planted.intake_ms is None
        with shell.frames_store._lock:  # noqa: SLF001 -- planting a state offer() cannot make
            shell.frames_store._latest = planted

        status, headers, _ = get(shell, "/camera/latest.jpg")
        assert status == 200
        # The age is still there; the intake is not, and is not a zero.
        assert float(headers["X-Frame-Age-Ms"]) == pytest.approx(4.0, abs=0.01)
        assert "X-Frame-Intake-Ms" not in headers
        with pytest.raises(KeyError):
            headers["X-Frame-Intake-Ms"]
    finally:
        shell.stop()


def test_the_etag_is_the_shape_perceptions_parser_expects(tmp_path) -> None:
    from perception.ingest_head import parse_etag

    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8one")
    shell, _ = make_shell(tmp_path, frame_source=f"file:{jpeg}", manual=True)
    try:
        shell.frames_store.poll()
        _, headers, _ = get(shell, "/camera/latest.jpg")
        salt, seq = parse_etag(headers["ETag"])
        assert salt == shell.frames_store.salt
        assert seq == 1
    finally:
        shell.stop()


def test_the_connection_mode_is_the_old_apps_unless_asked(tmp_path) -> None:
    """perception PROBES the mode on the first response (`_note_connection`).

    HTTP/1.0 is what `BaseHTTPRequestHandler` speaks by default and therefore
    what the old debug server spoke; keeping it means Part C.2 measures one
    new thing (the timestamp) and not two.
    """
    shell, _ = make_shell(tmp_path)
    try:
        port = shell.http_server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/healthz")
        resp = conn.getresponse()
        resp.read()
        assert resp.version == 10
        assert resp.will_close is True
        conn.close()
    finally:
        shell.stop()

    shell, _ = make_shell(tmp_path)
    shell.cfg.http_keepalive = True
    shell.stop()


def test_keepalive_is_one_flag_away(tmp_path) -> None:
    fakes = FakeClocks()
    cfg = configmod.Config(
        brain_url="", http_hosts=("127.0.0.1",), http_port=0, http_keepalive=True,
        status_period_s=60.0, tick_s=0.02,
    )
    clock = clockmod.Clock(
        mono=fakes.mono, wall=fakes.wall, marker_path=str(tmp_path / "nope")
    )
    shell = BodyShell(cfg, version="0.1.0", clock=clock, install_logging=False)
    shell.start()
    try:
        port = shell.http_server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/healthz", headers={"Connection": "keep-alive"})
        resp = conn.getresponse()
        resp.read()
        assert resp.version == 11
        assert resp.will_close is False
        conn.close()
    finally:
        shell.stop()


def test_the_status_surface_reports_what_the_run_is_doing(tmp_path) -> None:
    shell, _ = make_shell(tmp_path)
    try:
        status, _, body = get(shell, "/status")
        payload = json.loads(body)
        assert status == 200
        assert payload["app"] == "body"
        assert payload["version"] == "0.1.0"
        assert payload["health"]["camera"] == "unknown"
        assert payload["health"]["audio"] == "unknown"
        assert payload["health"]["motion"] == "unknown"
        assert payload["health"]["brain_reachable"] is False
        assert payload["link"]["connected"] is False
        assert payload["clock"]["wall_clock_synced"] is False
        assert payload["http"]["bound"] is True
        # No secret anywhere on the surface.
        assert "token" not in json.dumps(payload).lower().replace("token_len", "")
    finally:
        shell.stop()


def test_nothing_that_moves_the_robot_is_exposed(tmp_path) -> None:
    """The old debug API's routes moved the robot. This slice serves none."""
    shell, _ = make_shell(tmp_path)
    try:
        for path in ("/emotion/happy", "/look/left", "/stop", "/audio/events",
                     "/commanded_pose.json", "/movement/status"):
            status, _, body = get(shell, path)
            assert status == 404, path
            assert "Unknown path" in json.loads(body)["error"]
    finally:
        shell.stop()


def test_the_way_back_is_post_only_and_spawns_the_helper_detached(tmp_path) -> None:
    spawned: list[list[str]] = []

    def spawn(argv):
        spawned.append(argv)
        return 4242

    shell, _ = make_shell(tmp_path, spawn=spawn)
    try:
        # A GET must not trip it: a browser, a poller or a health check
        # must not be able to stop the app.
        status, _, _ = get(shell, "/app/restart-previous")
        assert status == 404
        assert spawned == []

        status, _, body = get(shell, "/app/restart-previous", method="POST")
        assert status == 202
        payload = json.loads(body)
        assert payload["accepted"] is True
        assert payload["helper_pid"] == 4242
        assert payload["will_start"] == "rrrobot"
        assert spawned and spawned[0][1:] == [
            "-m", "body.shell.wayback",
            "--base", "http://127.0.0.1:65501",
            "--app", "rrrobot",
        ]
    finally:
        shell.stop()


def test_a_taken_port_is_reported_and_does_not_exit(tmp_path) -> None:
    """Port 8765 taken means the old app is still up (B.1.5).

    The app says so and keeps running, because an app that exits is not
    restarted -- there would then be no app AND no way to ask for one over
    this surface.
    """
    first, _ = make_shell(tmp_path)
    port = first.http_server.server_address[1]
    fakes = FakeClocks()
    cfg = configmod.Config(
        brain_url="", http_hosts=("127.0.0.1",), http_port=port,
        status_period_s=60.0, tick_s=0.02,
    )
    clock = clockmod.Clock(
        mono=fakes.mono, wall=fakes.wall, marker_path=str(tmp_path / "nope")
    )
    second = BodyShell(cfg, version="0.1.0", clock=clock, install_logging=False)
    try:
        second.start()
        assert second.http_server is None
        assert "Address already in use" in (second._http_error or "")
        assert second.snapshot()["http"]["bound"] is False
    finally:
        second.stop()
        first.stop()


@pytest.mark.parametrize("path", ["/camera/latest.jpg", "/status", "/healthz"])
def test_head_is_answered_without_a_body(tmp_path, path) -> None:
    jpeg = tmp_path / "latest.jpg"
    jpeg.write_bytes(b"\xff\xd8one")
    shell, _ = make_shell(tmp_path, frame_source=f"file:{jpeg}", manual=True)
    try:
        shell.frames_store.poll()
        status, headers, body = get(shell, path, method="HEAD")
        assert status in (200, 503)
        assert body == b""
        assert "Content-Length" in headers
    finally:
        shell.stop()

def a_free_port() -> int:
    """One port free on EVERY loopback address, for the two-address tests.

    `http_port=0` gives each server its OWN ephemeral port, so a shell bound
    to two addresses on port 0 is listening on two different ports and
    `http_server.server_address[1]` is only the first one's. On the robot the
    port is 8765 for both. These tests pin one so the two sockets are the
    same port on two addresses, which is the shape being tested.
    """
    import socket as _socket

    sock = _socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


# ==========================================================================
# Task 40 Part B3: the surface binds loopback and the head link, never the LAN
#
# Through slice 4 this bound `0.0.0.0`, which put `GET /camera/latest.jpg` -- a
# live picture of Ryan's room -- and `POST /app/restart-previous`, the one
# state-changing route and the one that stops this app, on the Pi's WiFi LAN
# address with no authentication of any kind.
#
# The hazard the change introduces, and which these tests are mostly about: a
# NAMED interface address can fail to bind for a second reason the old rule
# never covered -- the head link being down -- and under the old "a refused
# bind fails the start" rule that would have left the robot with NO APP over a
# cable. An unreachable HTTP port is an inconvenience; a robot with no app is
# an outage.
# ==========================================================================


def test_the_default_bind_is_loopback_and_the_head_link_and_not_a_wildcard() -> None:
    cfg = configmod.Config()
    assert cfg.http_hosts == ("127.0.0.1", "192.168.88.2")
    assert configmod.HTTP_LOOPBACK == "127.0.0.1"
    assert configmod.HTTP_HEAD_LINK == "192.168.88.2"
    for host in cfg.http_hosts:
        assert configmod.http_host_fault(host) is None


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "", "*"])
def test_a_wildcard_bind_fails_the_config_check_with_its_reason(host) -> None:
    fault = configmod.http_host_fault(host)
    assert fault is not None
    assert "wildcard" in fault
    assert "no authentication" in fault


def test_the_wildcard_check_is_seen_to_fail_on_the_addresses_we_do_bind() -> None:
    """The same function over the two real addresses returns None for both.

    Without this the check above would pass for a function that refused every
    string it was given, which is a checker that cannot tell the two cases
    apart -- CLAUDE.md's "a check is seen to fail before it is trusted".
    """
    for host in ("127.0.0.1", "192.168.88.2", "10.0.0.43"):
        assert configmod.http_host_fault(host) is None


def test_an_env_file_naming_the_wildcard_is_refused_and_the_default_kept(tmp_path) -> None:
    """`BODY_HTTP_HOST=0.0.0.0` was the documented way to do this before
    today, so a robot `.env` may well carry it. It must not reopen the LAN."""
    path = tmp_path / "old.env"
    path.write_text("BODY_HTTP_HOST=0.0.0.0\n")
    cfg = configmod.load(environ={}, env_file=str(path))
    assert cfg.http_hosts == configmod.DEFAULT_HTTP_HOSTS
    assert "wildcard" in (cfg.http_hosts_fault or "")
    # And it is on the surface, not only in a log line.
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    assert shell.snapshot()["http"]["config_fault"] == cfg.http_hosts_fault


def test_a_named_address_is_taken_from_the_env_file_and_reported(tmp_path) -> None:
    path = tmp_path / "ok.env"
    path.write_text("BODY_HTTP_HOST=127.0.0.1,192.168.88.2\n")
    cfg = configmod.load(environ={}, env_file=str(path))
    assert cfg.http_hosts == ("127.0.0.1", "192.168.88.2")
    assert cfg.http_hosts_fault is None


def test_a_head_link_that_is_down_is_a_status_fault_and_not_a_dead_robot(tmp_path) -> None:
    """THE HAZARD, STAGED. An address this box cannot bind stands in for the
    Pi's eth1 being down at start: `EADDRNOTAVAIL`, not a port conflict.

    The shell must come up, serve on loopback, and say on `/status` which
    address did not take. This is the test that would have caught the change
    being made the naive way.
    """
    cfg = configmod.Config(
        brain_url="",
        # 192.0.2.1 is TEST-NET-1 (RFC 5737) and is not an address of this
        # box, so `bind` answers EADDRNOTAVAIL exactly as an absent eth1 does.
        http_hosts=("127.0.0.1", "192.0.2.1"),
        http_port=0,
        camera_enabled=False,
        audio_enabled=False,
        eyes_enabled=False,
        mixer_enabled=False,
        status_period_s=60.0,
        tick_s=0.02,
    )
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    shell.start()
    try:
        # It is up, it bound the required address, and it answers.
        assert shell.http_server is not None
        assert shell._http_error is None
        status, _, _ = get(shell, "/healthz")
        assert status == 200
        http_block = shell.snapshot()["http"]
        assert [row["host"] for row in http_block["binds"]] == [
            "127.0.0.1", "192.0.2.1",
        ]
        assert [row["bound"] for row in http_block["binds"]] == [True, False]
        assert len(http_block["bind_errors"]) == 1
        assert http_block["bind_errors"][0].startswith("192.0.2.1: ")
        assert http_block["bound"] is True
    finally:
        shell.stop()


def test_the_bind_error_is_seen_to_fail_when_both_addresses_are_bindable(tmp_path) -> None:
    """The same shell over two addresses this box HAS. Both bind, no fault.

    Without this the test above would pass for an implementation that
    reported a bind error for every address, including the one it is serving
    on.
    """
    port = a_free_port()
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1", "127.0.0.2"),
        http_port=port,
        camera_enabled=False,
        audio_enabled=False,
        eyes_enabled=False,
        mixer_enabled=False,
        status_period_s=60.0,
        tick_s=0.02,
    )
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    shell.start()
    try:
        http_block = shell.snapshot()["http"]
        assert [row["bound"] for row in http_block["binds"]] == [True, True]
        assert http_block["bind_errors"] == []
        # Both sockets actually accept -- a bound row with no serve thread
        # behind it would be a socket nobody answers on.
        for host in ("127.0.0.1", "127.0.0.2"):
            conn = http.client.HTTPConnection(
                host, shell.http_server.server_address[1], timeout=5
            )
            conn.request("GET", "/healthz")
            assert conn.getresponse().status == 200
            conn.close()
    finally:
        shell.stop()


def test_the_required_address_failing_is_still_fatal_to_the_surface(tmp_path) -> None:
    """The ORIGINAL rule, unchanged for the address it was written about.

    Loopback is up on any box that booted, so its bind can only fail because
    something already holds the port -- which still means the old app is
    running and this one should not pretend to be it. The shell says so and
    keeps running, because an app that exits is not restarted.
    """
    first, _ = make_shell(tmp_path)
    port = first.http_server.server_address[1]
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1", "127.0.0.2"),
        http_port=port,
        camera_enabled=False,
        audio_enabled=False,
        eyes_enabled=False,
        mixer_enabled=False,
        status_period_s=60.0,
        tick_s=0.02,
    )
    second = BodyShell(cfg, version="0.1.0", install_logging=False)
    try:
        second.start()
        assert second.http_server is None
        assert "Address already in use" in (second._http_error or "")
        assert second.snapshot()["http"]["bound"] is False
        # AND THE SECOND ADDRESS WAS NOT LEFT LISTENING. A half-open surface
        # with no owner is worse than none: `stop()` would not close it.
        assert second.http_servers == []
        conn = http.client.HTTPConnection("127.0.0.2", port, timeout=2)
        with pytest.raises(OSError):
            conn.request("GET", "/healthz")
            conn.getresponse()
    finally:
        second.stop()
        first.stop()


def test_the_stop_closes_every_bound_address(tmp_path) -> None:
    port = a_free_port()
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1", "127.0.0.2"),
        http_port=port,
        camera_enabled=False,
        audio_enabled=False,
        eyes_enabled=False,
        mixer_enabled=False,
        status_period_s=60.0,
        tick_s=0.02,
    )
    shell = BodyShell(cfg, version="0.1.0", install_logging=False)
    shell.start()
    assert shell.http_server.server_address[1] == port
    shell.stop()
    for host in ("127.0.0.1", "127.0.0.2"):
        conn = http.client.HTTPConnection(host, port, timeout=2)
        with pytest.raises(OSError):
            conn.request("GET", "/healthz")
            conn.getresponse()
