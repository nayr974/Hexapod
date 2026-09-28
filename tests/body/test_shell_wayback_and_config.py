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
    """Seen to fail: the same file with the key ABSENT leaves the default.

    Without this the test above would pass against a switch that was simply
    always on, which is the shape of check this project keeps finding -- and
    since task 40 B.1 the default IS on, so the file has to be shown moving
    the value in the direction that now matters. `BODY_CAMERA=0` is the kill
    switch; an absent key is the default.
    """
    env_file = tmp_path / ".env"
    env_file.write_text("SOMETHING_ELSE=1\n", encoding="utf-8")
    assert configmod.load(environ={}, env_file=str(env_file)).camera_enabled is True

    off = tmp_path / "off.env"
    off.write_text("BODY_CAMERA=0\n", encoding="utf-8")
    assert configmod.load(environ={}, env_file=str(off)).camera_enabled is False, (
        "the robot's .env must be able to turn the camera OFF, which is the "
        "only direction a default-on switch can be set in"
    )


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


def test_the_old_apps_camera_keys_are_never_read_from_the_process_environment() -> None:
    """Task 40 C.4: the walk above does NOT cover these keys, and this one does.

    C.4 closes Pi-side item 16 -- `REACHY_CAMERA_MODE` and the old app's other
    process-environment reads -- "with the AST walk from task 38 (eca8169)
    cited as the shell's guard". Run verbatim, that walk answers
    `offenders == []` for a `load` that reads `REACHY_CAMERA_MODE` straight
    out of `os.environ`, because its filter is `key.startswith("BODY_")`.
    **It is the guard for the shell's own keys and for no others.**

    The property that actually holds is stronger and is worth a check of its
    own: the four `OLD_APP_CAMERA_KEYS` are read from `file_values` alone
    (`config.py`, "Read, never obeyed"), never through `pick` and never
    through `environ.get`. That is deliberate -- reading them from the
    process environment would report the daemon's inherited value as though
    the robot's `.env` had set it, and `REACHY_CAMERA_MODE` really is set in
    the daemon's systemd drop-in (`Environment="REACHY_CAMERA_MODE=
    R2304x1296at30fps"`, read on the Pi 2026-09-17) and really is copied into
    every app the daemon starts (`manager.py:189`, `app_env =
    os.environ.copy()`, a Pi path). So this is the key most likely to be
    "helpfully" wired to `environ.get` by someone who notices it reads empty.
    """
    import ast
    import inspect

    source = inspect.getsource(configmod.load)
    offenders = _environ_get_keys(ast.parse(textwrap.dedent(source)))
    caught = sorted(set(offenders) & set(configmod.OLD_APP_CAMERA_KEYS))
    assert caught == [], (
        f"{caught} are read from the process environment. The old app's camera "
        "keys are REPORTED, never obeyed, and they are reported from the "
        "robot's .env file only: a value the daemon passed down is not a value "
        "the robot's config set, and collapsing the two is the reading this "
        "block exists to keep apart."
    )


def test_the_old_app_camera_key_rule_is_seen_to_fail() -> None:
    """The same walk over a `load` that reads one of them the wrong way.

    And the second assertion is the point of the whole test: the task 38 walk,
    run on this same source, finds nothing to complain about.
    """
    import ast

    bad = textwrap.dedent(
        """
        def load(environ=None):
            cfg = Config()
            cfg.old_app_camera = {"REACHY_CAMERA_MODE": environ.get("REACHY_CAMERA_MODE")}
            return cfg
        """
    )
    tree = ast.parse(bad)
    keys = _environ_get_keys(tree)
    assert sorted(set(keys) & set(configmod.OLD_APP_CAMERA_KEYS)) == [
        "REACHY_CAMERA_MODE"
    ], keys
    body_offenders = [k for k in keys if k.startswith("BODY_") and k != "BODY_ENV_FILE"]
    assert body_offenders == [], (
        "the task 38 BODY_* walk passes this source, which is why it cannot be "
        "the guard C.4 cites"
    )


def _environ_get_keys(tree) -> list[str]:
    """Every constant key read as `environ.get("...")` anywhere in `tree`.

    The same node shape as task 38's walk with the `BODY_` filter lifted out,
    so the two tests above disagree about the filter and not about the walk.
    """
    import ast

    keys: list[str] = []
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
        if isinstance(node.args[0].value, str):
            keys.append(node.args[0].value)
    return keys


def test_a_rate_key_can_now_come_from_the_robots_env_file(tmp_path) -> None:
    """The exact key window 3 could not set, set the way the robot sets it.

    The value in the file is NOT 15 any more, and that matters. Task 40 B.1
    made 15.0 the default, so a file saying 15 and a config reading 15 would
    be a check that cannot fail -- the shape this project keeps finding. 8 is
    used instead because it is the one value that is certainly not the
    default: it is the number B.1 replaced.
    """
    env_file = tmp_path / ".env"
    env_file.write_text("BODY_CAMERA_JPEG_FPS=8\n", encoding="utf-8")
    cfg = configmod.load(environ={}, env_file=str(env_file))
    assert cfg.camera_jpeg_fps == 8.0
    # and absent leaves the default, so the assertion above is a claim about
    # the file and not about a constant.
    (tmp_path / "empty.env").write_text("X=1\n", encoding="utf-8")
    assert configmod.load(
        environ={}, env_file=str(tmp_path / "empty.env")
    ).camera_jpeg_fps == 15.0


# ==========================================================================
# Task 40 B.1: the window keys ARE the configuration
# ==========================================================================

def test_the_four_window_keys_are_the_shells_defaults(tmp_path) -> None:
    """B.1, in one place, so a later edit cannot move any of them silently.

    Through slices 1 to 3 each of these was a key someone had to set on the
    robot for a window, and the `.env` grew one line per window: results 39
    G.2 closed with four `BODY_` lines (`BODY_CAMERA=1`, `BODY_AUDIO=1`,
    `BODY_MOTION=1`, `BODY_CAMERA_JPEG_FPS=15`). Task 40 B.1 makes the
    defaults say all four, so the robot's `.env` carries only what no default
    can express -- the two voice keys and the brain's two.

    The fps default is 15.0 -- the SINK rate, what task 39's windows already
    ran from the `.env`, and NOT perception's `PERCEPTION_PULL_HZ` of 14,
    which is how often the consumer fetches. Part A's 8/15/14 table is pull
    rates measured with the sink pinned at 15 throughout.

    The argument for each lives in `shell/config.py` beside the field. What
    lives HERE is the number, because "a default changed in one place and
    left in another" is this project's most-repeated fault and Part A paid
    for it on 2026-09-16.
    """
    cfg = configmod.Config()
    assert cfg.camera_enabled is True
    assert cfg.audio_enabled is True
    assert cfg.motion_enabled is True
    assert cfg.camera_jpeg_fps == 15.0
    # The eyes' precedent, unchanged and now followed rather than excepted.
    assert cfg.eyes_enabled is True


def test_an_env_file_with_none_of_the_four_keys_is_the_running_configuration(
    tmp_path,
) -> None:
    """The `.env` B.1 leaves on the robot, loaded: the four are still on.

    This is the assertion that says the keys can actually COME OUT of the
    file. The file below carries what B.1 says stays -- the brain's two and
    the voice's two -- and nothing else.
    """
    env_file = tmp_path / ".env"
    env_file.write_text(
        "REACHYD_URL=ws://10.0.0.1:8000/robot\n"
        "REACHYD_TOKEN=" + "t" * 43 + "\n"
        "CORTEX_WS_URL=ws://10.0.0.1:8000/v1/realtime\n"
        "CORTEX_AUTH_TOKEN=" + "v" * 43 + "\n",
        encoding="utf-8",
    )
    cfg = configmod.load(environ={}, env_file=str(env_file))
    assert (cfg.camera_enabled, cfg.audio_enabled, cfg.motion_enabled) == (
        True,
        True,
        True,
    )
    assert cfg.camera_jpeg_fps == 15.0
    assert cfg.voice_url and cfg.voice_token, "the voice keys are what stays"
    assert cfg.brain_url and cfg.token, "and the brain's two"
    assert "BODY_CAMERA" not in cfg.env_keys_used
    assert "BODY_AUDIO" not in cfg.env_keys_used
    assert "BODY_MOTION" not in cfg.env_keys_used
    assert "BODY_CAMERA_JPEG_FPS" not in cfg.env_keys_used


def test_each_of_the_four_can_still_be_moved_from_the_robots_env_file(
    tmp_path,
) -> None:
    """Seen to fail, four times: a default that cannot be overridden is a
    constant wearing a key's name, and the OFF direction is the one that
    matters now (`docs/rules/body-motion.md` s16's kill switch).
    """
    env_file = tmp_path / ".env"
    env_file.write_text(
        "BODY_CAMERA=0\nBODY_AUDIO=0\nBODY_MOTION=0\nBODY_CAMERA_JPEG_FPS=8\n",
        encoding="utf-8",
    )
    cfg = configmod.load(environ={}, env_file=str(env_file))
    assert cfg.camera_enabled is False
    assert cfg.audio_enabled is False
    assert cfg.motion_enabled is False
    assert cfg.camera_jpeg_fps == 8.0
    assert set(cfg.env_keys_used) >= {
        "BODY_CAMERA",
        "BODY_AUDIO",
        "BODY_MOTION",
        "BODY_CAMERA_JPEG_FPS",
    }


def test_the_jpeg_rate_is_one_number_in_two_modules() -> None:
    """`shell/camera.py` carries the same default and must not drift.

    The shell always passes `cfg.camera_jpeg_fps` into `CameraConfig`, so a
    divergence is invisible on the robot and shows up only where someone
    builds a `CameraConfig()` with no rate. Part A found five places agreeing
    on 8 with nothing holding them together; this is one of the two halves
    that now holds them (`tests/body/test_shell_camera.py` is the other).
    """
    from body.shell import camera as cameramod

    assert configmod.Config().camera_jpeg_fps == cameramod.DEFAULT_JPEG_FPS
    assert configmod.Config().camera_lores_fps == cameramod.DEFAULT_LORES_FPS


def test_the_masked_summary_carries_the_touch_rate_beside_the_flag() -> None:
    """`touch_enabled` says the loop is ON; it does not say how fast.

    The live rate is already readable from `touch_out.poll_s`, so this is the
    CONFIGURED number beside the achieved one — which is the pair that says
    whether the loop is keeping up, and neither number answers that alone. A
    summary carrying the flag without the rate makes "touch is on" and "touch is
    on at the rate we meant" the same sentence.

    Staged for the NEXT body deploy; nothing is deployed for this.
    """
    cfg = configmod.Config(touch_enabled=True, touch_hz=25.0)
    summary = cfg.masked_summary()
    assert summary["touch_enabled"] is True
    assert summary["touch_hz"] == 25.0

    #: and the default travels too, so a reader never meets a missing key
    assert configmod.Config().masked_summary()["touch_hz"] == 50.0
