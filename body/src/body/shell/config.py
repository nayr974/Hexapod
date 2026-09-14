"""The shell's configuration, and where it is allowed to come from.

THE ENV FILE IS NAMED, NEVER DERIVED

  results 37 B.1.3 found that the live `.env` at
  `/venvs/apps_venv/lib/python3.12/.env` is at that path by ACCIDENT: the
  deployed app does `Path(__file__).parent.parent.parent` (`config.py:15-16`)
  and that happens to land two directories above `site-packages`. The read's
  own warning is "any package installed into the same venv that copies this
  idiom loads the same file" -- which is true of this package, installed into
  exactly that venv, and it would be true of the NEXT one at a different
  depth for a different file.

  So the path is a literal here (`DEFAULT_ENV_FILE`), overridable by
  `BODY_ENV_FILE`, and the shell logs which file it read and how many keys it
  took. It never walks up from `__file__`.

PROCESS ENVIRONMENT WINS

  Same precedence `python-dotenv`'s `load_dotenv` gives the deployed app: a
  value already in the environment is not overwritten by the file. That is
  what lets the orchestrator run the shell with one value changed, from one
  command line, without editing the robot's `.env` -- and editing the
  robot's `.env` is a change to the robot with a way back to write first.

NO SECRET IS EVER LOGGED OR RETURNED IN A STATUS

  `token` is carried in the config object and masked by `masked_summary()`,
  which is the only thing that goes to the journal or the local surface.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

#: results 37 B.1.3, verified on the Pi 2026-09-14: the live file, 12,934
#: bytes, sha256 63cd6722...  Named, not derived (see the module docstring).
DEFAULT_ENV_FILE = "/venvs/apps_venv/lib/python3.12/.env"

#: results 37 B.1.5: free the moment the old app stops, and taking it means
#: perception's `DEFAULT_CAMERA_URL` (`perception/ingest_head.py:105`,
#: `http://192.168.88.2:8765/camera/latest.jpg`) needs no change.
DEFAULT_HTTP_PORT = 8765

#: results 37 B.1.1: the daemon's own API, unauthenticated, one app at a time.
DEFAULT_DAEMON_BASE = "http://127.0.0.1:8000"

#: The app the way-back route restarts (results 37 B.1.7).
DEFAULT_PREVIOUS_APP = "rrrobot"

#: Keys read from the robot's `.env` as the deployed app spells them
#: (results 37 B.1, `15-env.txt`: REACHYD_URL and REACHYD_TOKEN are keys 1
#: and 2 of the 40 active ones).
ENV_BRAIN_URL = "REACHYD_URL"
ENV_BRAIN_TOKEN = "REACHYD_TOKEN"

#: New in this slice. Contract 2.0: "the body checks ... `brain_id` against
#: the one value its env file names". Unset means the value is logged and
#: reported but not enforced -- see `Config.brain_id`.
ENV_BRAIN_ID = "REACHYD_BRAIN_ID"


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _as_float(value: str | None, default: float) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _as_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def parse_env_file(path: str | Path) -> dict[str, str]:
    """`KEY=value` lines, `#` comments, optional `export `, quotes stripped.

    Twenty lines instead of `python-dotenv` (which IS in apps_venv, as a
    declared dependency of the deployed rrrobot wheel) because this package
    imports the standard library only and the format is this small. Anything
    it cannot parse is skipped rather than raised on: a malformed line in the
    robot's `.env` must not be the reason the robot has no app.
    """
    out: dict[str, str] = {}
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        if not key or not (key[0].isalpha() or key[0] == "_"):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        out[key] = value
    return out


@dataclass
class Config:
    """Everything the shell reads, with the default it uses when nothing says."""

    # --- the brain link ----------------------------------------------------
    brain_url: str = ""
    token: str = ""
    #: Contract 2.0. None means "no value is named, so nothing is enforced":
    #: the identity offered is logged and put on the local surface, and the
    #: connection is kept. Enforcing an unset value would mean a body that
    #: cannot connect until someone edits the robot's `.env`, which is a
    #: change to the robot inside a measurement window that exists to change
    #: nothing. With a value set, a mismatch closes the socket and sends no
    #: frame, which is what the contract asks for and what the tests exercise.
    brain_id: str | None = None
    #: Contract 2.0 says `hello` is first on every connection. The DEPLOYED
    #: brain does not send it: v2 is not wired into `brain/body/server.py`
    #: yet (results 37 A.6, "v2 becomes live when the v2 server path is wired
    #: and the brain is restarted"). A body that BLOCKED on `hello` would
    #: therefore never talk to today's brain, so the wait is bounded and its
    #: lapse is a logged fact, not a failure.
    hello_timeout_s: float = 5.0

    # --- the local surface -------------------------------------------------
    http_host: str = "0.0.0.0"
    http_port: int = DEFAULT_HTTP_PORT
    #: The deployed debug server is `BaseHTTPRequestHandler` at its default
    #: HTTP/1.0, so perception's `HeadFetcher` probes it and settles on
    #: per-frame connections (`perception/ingest_head.py` `_note_connection`).
    #: Defaulting to the same shape keeps Part C.2's link measurement
    #: comparable with results 31 C.5.2 instead of measuring a new connection
    #: mode and a new timestamp at once. Set to 1 to measure keep-alive.
    http_keepalive: bool = False

    # --- the frame source --------------------------------------------------
    #: `none`, `dir:<path>` or `file:<path>`. See `framesource.py`; `none` is
    #: the default and it is the honest one on this robot today (the daemon
    #: runs `--no-media` and owns no camera tee).
    frame_source: str = "none"
    #: A frame older than this makes `status.camera` a fault rather than ok.
    camera_stale_s: float = 3.0

    # --- cadence -----------------------------------------------------------
    status_period_s: float = 5.0
    #: How long the link loop sleeps between polls of its inbound queue.
    tick_s: float = 0.1

    # --- the way back ------------------------------------------------------
    daemon_base: str = DEFAULT_DAEMON_BASE
    previous_app: str = DEFAULT_PREVIOUS_APP

    # --- logging -----------------------------------------------------------
    syslog_identifier: str = "hexapod-body"
    journal_socket: str = "/run/systemd/journal/socket"
    log_level: str = "INFO"

    # --- provenance --------------------------------------------------------
    env_file: str | None = None
    env_keys_read: int = 0
    #: Keys this config actually took from the file, names only.
    env_keys_used: tuple[str, ...] = field(default_factory=tuple)

    def masked_summary(self) -> dict[str, object]:
        """What may be logged. The token is a length, never a value."""
        return {
            "brain_url": self.brain_url or None,
            "token_len": len(self.token),
            "brain_id_expected": self.brain_id,
            "http": f"{self.http_host}:{self.http_port}",
            "http_keepalive": self.http_keepalive,
            "frame_source": self.frame_source,
            "status_period_s": self.status_period_s,
            "daemon_base": self.daemon_base,
            "previous_app": self.previous_app,
            "syslog_identifier": self.syslog_identifier,
            "env_file": self.env_file,
            "env_keys_read": self.env_keys_read,
            "env_keys_used": list(self.env_keys_used),
        }


def load(environ: dict[str, str] | None = None, *, env_file: str | None = None) -> Config:
    """Build a `Config` from the process environment plus the robot's `.env`.

    `environ` and `env_file` are injectable so every branch of this is
    testable off-robot with no file on this box named like the Pi's.
    """
    environ = dict(os.environ if environ is None else environ)
    path = env_file or environ.get("BODY_ENV_FILE") or DEFAULT_ENV_FILE
    file_values = parse_env_file(path)

    used: list[str] = []

    def pick(key: str) -> str | None:
        """Process environment first, then the file -- `load_dotenv`'s order."""
        if environ.get(key):
            return environ[key]
        if file_values.get(key):
            used.append(key)
            return file_values[key]
        return None

    cfg = Config()
    cfg.env_file = path if file_values else None
    cfg.env_keys_read = len(file_values)

    cfg.brain_url = pick(ENV_BRAIN_URL) or environ.get("BODY_BRAIN_URL", "")
    cfg.token = pick(ENV_BRAIN_TOKEN) or environ.get("BODY_BRAIN_TOKEN", "")
    cfg.brain_id = pick(ENV_BRAIN_ID) or environ.get("BODY_BRAIN_ID") or None

    cfg.hello_timeout_s = _as_float(environ.get("BODY_HELLO_TIMEOUT_S"), cfg.hello_timeout_s)
    cfg.http_host = environ.get("BODY_HTTP_HOST") or cfg.http_host
    cfg.http_port = _as_int(environ.get("BODY_HTTP_PORT"), cfg.http_port)
    cfg.http_keepalive = _as_bool(environ.get("BODY_HTTP_KEEPALIVE"), cfg.http_keepalive)
    cfg.frame_source = environ.get("BODY_FRAME_SOURCE") or cfg.frame_source
    cfg.camera_stale_s = _as_float(environ.get("BODY_CAMERA_STALE_S"), cfg.camera_stale_s)
    cfg.status_period_s = _as_float(environ.get("BODY_STATUS_PERIOD_S"), cfg.status_period_s)
    cfg.tick_s = _as_float(environ.get("BODY_TICK_S"), cfg.tick_s)
    cfg.daemon_base = environ.get("BODY_DAEMON_BASE") or cfg.daemon_base
    cfg.previous_app = environ.get("BODY_PREVIOUS_APP") or cfg.previous_app
    cfg.syslog_identifier = environ.get("BODY_SYSLOG_IDENTIFIER") or cfg.syslog_identifier
    cfg.journal_socket = environ.get("BODY_JOURNAL_SOCKET") or cfg.journal_socket
    cfg.log_level = (environ.get("BODY_LOG_LEVEL") or cfg.log_level).upper()
    cfg.env_keys_used = tuple(used)
    return cfg
