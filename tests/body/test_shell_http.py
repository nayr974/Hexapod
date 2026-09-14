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
    """
    fakes = FakeClocks()
    marker = tmp_path / "synchronized"
    if synced:
        marker.write_text("")
    clock = clockmod.Clock(mono=fakes.mono, wall=fakes.wall, marker_path=str(marker))
    cfg = configmod.Config(
        brain_url="",
        http_host="127.0.0.1",
        http_port=0,
        frame_source=frame_source,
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
        brain_url="", http_host="127.0.0.1", http_port=0, http_keepalive=True,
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
        brain_url="", http_host="127.0.0.1", http_port=port,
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
