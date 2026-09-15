"""The way back's two calls, and the config that must not leak a token.

results 37 B.1.1 measured the selection API, and B.1.7 wrote the way back as
a numbered procedure with a check after every step. This is that procedure as
code, against a fake daemon, so the shape of the calls is pinned before the
day it is needed.
"""

from __future__ import annotations

import json
import textwrap
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from body.shell import config as configmod
from body.shell import wayback


class FakeDaemon:
    """`/api/apps/...` with the daemon's own answers, including its 400s."""

    def __init__(self, *, running: str | None = "body") -> None:
        self.calls: list[tuple[str, str]] = []
        self.running = running
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:  # noqa: A003
                pass

            def _reply(self, status: int, payload: dict) -> None:
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                outer.calls.append(("GET", self.path))
                if self.path == "/api/apps/current-app-status":
                    if outer.running is None:
                        return self._reply(200, {"info": None, "state": None})
                    return self._reply(
                        200,
                        {"info": {"name": outer.running}, "state": "running", "error": None},
                    )
                return self._reply(404, {"detail": "nope"})

            def do_POST(self) -> None:  # noqa: N802
                outer.calls.append(("POST", self.path))
                if self.path == "/api/apps/stop-current-app":
                    if outer.running is None:
                        return self._reply(400, {"detail": "No app is currently running"})
                    outer.running = None
                    return self._reply(200, {"ok": True})
                if self.path.startswith("/api/apps/start-app/"):
                    name = self.path.rsplit("/", 1)[1]
                    if outer.running is not None:
                        return self._reply(400, {"detail": "An app is already running"})
                    outer.running = name
                    return self._reply(200, {"info": {"name": name}, "state": "running"})
                return self._reply(404, {"detail": "nope"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


def test_the_way_back_stops_then_starts_by_name() -> None:
    """B.1.1: `restart-current-app` cannot select another app. Stop, then start."""
    daemon = FakeDaemon(running="body")
    try:
        steps = wayback.run_way_back(daemon.base, "rrrobot", settle_s=0.0, sleep=lambda s: None)
        assert [call for call in daemon.calls if call[0] == "POST"] == [
            ("POST", "/api/apps/stop-current-app"),
            ("POST", "/api/apps/start-app/rrrobot"),
        ]
        assert daemon.running == "rrrobot"
        assert [s["step"] for s in steps] == ["before", "stop", "start", "after"]
        assert steps[0]["body"]["info"]["name"] == "body"
        assert steps[-1]["body"]["state"] == "running"
        assert all(s["status"] == 200 for s in steps)
    finally:
        daemon.close()


def test_it_still_starts_the_old_app_when_there_is_nothing_to_stop() -> None:
    """The DONE trap (B.1.7): a cleanly exited app answers 400 to a stop, and
    only `start-app/<name>` recovers it. The way back must survive that 400."""
    daemon = FakeDaemon(running=None)
    try:
        steps = wayback.run_way_back(daemon.base, "rrrobot", settle_s=0.0, sleep=lambda s: None)
        assert steps[1]["step"] == "stop" and steps[1]["status"] == 400
        assert daemon.running == "rrrobot"
        assert steps[-1]["body"]["state"] == "running"
    finally:
        daemon.close()


def test_a_daemon_that_is_not_answering_is_a_result_not_an_exception() -> None:
    steps = wayback.run_way_back(
        "http://127.0.0.1:9", "rrrobot", settle_s=0.0, sleep=lambda s: None
    )
    assert all(s["status"] is None for s in steps)
    assert "Error" in steps[0]["body"] or "error" in steps[0]["body"].lower()


# --------------------------------------------------------------------------
# config
# --------------------------------------------------------------------------


def test_it_reads_the_robots_env_keys_by_the_names_the_app_spells(tmp_path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "# a comment\n"
        "REACHYD_URL=ws://192.168.88.1:18792/robot\n"
        'REACHYD_TOKEN="a-very-secret-token-of-43-characters-xxxxxx"\n'
        "export ROBOT_NAME=reachy\n"
        "malformed line with no equals\n"
        "FACE_WIDE_SERVICE_URL=http://192.168.88.1:18792/api/perception/faces.json\n"
    )
    cfg = configmod.load({}, env_file=str(env))
    assert cfg.brain_url == "ws://192.168.88.1:18792/robot"
    assert len(cfg.token) == 43
    assert cfg.env_file == str(env)
    assert cfg.env_keys_read == 4
    assert set(cfg.env_keys_used) == {"REACHYD_URL", "REACHYD_TOKEN"}


def test_the_process_environment_wins_over_the_file(tmp_path) -> None:
    """`load_dotenv`'s precedence, which is what the deployed app has."""
    env = tmp_path / ".env"
    env.write_text("REACHYD_URL=ws://from-the-file/robot\n")
    cfg = configmod.load({"REACHYD_URL": "ws://from-the-env/robot"}, env_file=str(env))
    assert cfg.brain_url == "ws://from-the-env/robot"
    assert "REACHYD_URL" not in cfg.env_keys_used


def test_a_missing_env_file_is_not_a_reason_to_have_no_app(tmp_path) -> None:
    cfg = configmod.load({}, env_file=str(tmp_path / "absent"))
    assert cfg.brain_url == ""
    assert cfg.env_file is None
    assert cfg.env_keys_read == 0


def test_the_env_path_is_named_and_never_derived_from_file() -> None:
    """results 37 B.1.3: the live path is an accident of install depth, and
    'any package installed into the same venv that copies this idiom loads
    the same file'. This package names it instead."""
    import ast
    import pathlib

    assert configmod.DEFAULT_ENV_FILE == "/venvs/apps_venv/lib/python3.12/.env"
    # The AST, not the text: the module docstring QUOTES the idiom in order
    # to warn about it, and a grep cannot tell the warning from the deed.
    tree = ast.parse(pathlib.Path(configmod.__file__).read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert "__file__" not in names


def test_the_masked_summary_carries_no_secret() -> None:
    cfg = configmod.Config(token="s3cr3t-token-value", brain_url="ws://x/robot")
    summary = json.dumps(cfg.masked_summary())
    assert "s3cr3t" not in summary
    assert cfg.masked_summary()["token_len"] == len("s3cr3t-token-value")


def test_the_overrides_are_readable_from_the_environment_alone() -> None:
    cfg = configmod.load(
        {
            "BODY_BRAIN_URL": "ws://127.0.0.1:18792/robot",
            "BODY_BRAIN_TOKEN": "t" * 43,
            "BODY_BRAIN_ID": "hexapod-gx10-1",
            "BODY_HTTP_PORT": "18765",
            "BODY_HTTP_KEEPALIVE": "1",
            "BODY_FRAME_SOURCE": "dir:/run/tee",
            "BODY_STATUS_PERIOD_S": "1.5",
            "BODY_SYSLOG_IDENTIFIER": "hexapod-body",
        },
        env_file="/nonexistent",
    )
    assert cfg.brain_url == "ws://127.0.0.1:18792/robot"
    assert cfg.brain_id == "hexapod-gx10-1"
    assert cfg.http_port == 18765
    assert cfg.http_keepalive is True
    assert cfg.frame_source == "dir:/run/tee"
    assert cfg.status_period_s == 1.5
    assert cfg.syslog_identifier == "hexapod-body"


def test_a_junk_number_falls_back_instead_of_raising() -> None:
    cfg = configmod.load({"BODY_HTTP_PORT": "eight-thousand"}, env_file="/nonexistent")
    assert cfg.http_port == configmod.DEFAULT_HTTP_PORT


def test_the_camera_switch_can_come_from_the_robots_env_file(tmp_path) -> None:
    """`BODY_CAMERA` must be settable where the robot's config actually lives.

    Found 2026-09-14 while preparing window 1: `camera_enabled` was read with
    `environ.get`, and the daemon starts the app with its OWN environment, so
    there was no way to switch the camera on on the robot at all. The robot's
    config travels in the `.env` file -- that is how `REACHYD_URL` and
    `REACHYD_TOKEN` arrive -- so the switch reads through `pick` like they do.
    """
    env_file = tmp_path / ".env"
    env_file.write_text("BODY_CAMERA=1\n", encoding="utf-8")

    cfg = configmod.load(environ={}, env_file=str(env_file))
    assert cfg.camera_enabled is True, "the file must be able to turn it on"

    # And the process environment still wins, so a hand-run shell can override.
    cfg = configmod.load(environ={"BODY_CAMERA": "0"}, env_file=str(env_file))
    assert cfg.camera_enabled is False, "process environment wins over the file"


def test_the_camera_switch_is_seen_to_fail_from_the_file(tmp_path) -> None:
    """Seen to fail: the same file with the key ABSENT leaves it off.

    Without this the test above would pass against a switch that was simply
    always on, which is the shape of check this project keeps finding.
    """
    env_file = tmp_path / ".env"
    env_file.write_text("SOMETHING_ELSE=1\n", encoding="utf-8")
    assert configmod.load(environ={}, env_file=str(env_file)).camera_enabled is False


def test_every_body_key_is_read_through_pick_not_the_process_environment() -> None:
    """Made impossible, after the same bug cost two windows and nearly a third.

    `BODY_CAMERA` was `environ.get` and could not be set on the robot at all,
    found before window 1. `BODY_CAMERA_JPEG_FPS` was the same and was found
    IN window 3, where it silently ignored the rate the window existed to
    measure. Both were fixed one key at a time; the class was not. At that
    point EVERY `BODY_*` key but two was still process-environment-only --
    nineteen keys that looked settable and were not, each waiting for the
    window that would need it.

    The daemon starts the app with its OWN environment. The robot's config
    travels in the `.env` file. So a `BODY_*` key read with `environ.get` is
    unreachable on the robot BY CONSTRUCTION, and the only way to stop
    re-discovering that one window at a time is to make the wrong form fail
    here.

    `BODY_ENV_FILE` is the one exception and must stay `environ.get`: it names
    the file `pick` reads, so routing it through `pick` is a chicken and egg.
    """
    import ast
    import inspect

    source = inspect.getsource(configmod.load)
    tree = ast.parse(textwrap.dedent(source))

    offenders: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "get"):
            continue
        if not (isinstance(func.value, ast.Name) and func.value.id == "environ"):
            continue
        if not node.args or not isinstance(node.args[0], ast.Constant):
            continue
        key = node.args[0].value
        if isinstance(key, str) and key.startswith("BODY_") and key != "BODY_ENV_FILE":
            offenders.append(key)

    assert offenders == [], (
        f"{offenders} are read with environ.get, so they CANNOT be set on the "
        "robot: the daemon starts the app with its own environment and the "
        "robot's config lives in the .env file. Use pick()."
    )


def test_the_pick_rule_is_seen_to_fail() -> None:
    """The same walk over a `load` that reads one key the wrong way."""
    import ast
    import textwrap as _tw

    bad = _tw.dedent(
        """
        def load(environ=None):
            cfg = Config()
            cfg.camera_jpeg_fps = _as_float(environ.get("BODY_CAMERA_JPEG_FPS"), 8.0)
            return cfg
        """
    )
    tree = ast.parse(bad)
    offenders = [
        n.args[0].value
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "get"
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "environ"
        and n.args
        and isinstance(n.args[0], ast.Constant)
        and str(n.args[0].value).startswith("BODY_")
    ]
    assert offenders == ["BODY_CAMERA_JPEG_FPS"], offenders


def test_a_rate_key_can_now_come_from_the_robots_env_file(tmp_path) -> None:
    """The exact key window 3 could not set, set the way the robot sets it."""
    env_file = tmp_path / ".env"
    env_file.write_text("BODY_CAMERA_JPEG_FPS=15\n", encoding="utf-8")
    cfg = configmod.load(environ={}, env_file=str(env_file))
    assert cfg.camera_jpeg_fps == 15.0
    # and absent leaves the default, so the test above is not passing on a
    # value that was always 15.
    (tmp_path / "empty.env").write_text("X=1\n", encoding="utf-8")
    assert configmod.load(environ={}, env_file=str(tmp_path / "empty.env")).camera_jpeg_fps == 8.0
