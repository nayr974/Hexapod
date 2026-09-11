#!/usr/bin/env python3
"""bench/28/gx10-1/partE2/speak_trace28.py -- task 28 E.2's copy of task 19 B's trace.

TASK 28 PART E.2's COPY. This is a copy of `bench/19/partB/speak_trace.py`, not
an edit of it: `bench/19/` belongs to task 19 and this task does not modify
another task's bench directory, so E.2 takes the instrument as a copy and every
path this file WRITES resolves under `bench/28/gx10-1/partE2/`. WHAT WAS ADDED,
and nothing else was changed:

  * `--busy-count N` (default 1). The busy cell is ENGINE LOAD, not concurrent
    speech: N `/robot` TEXT turns left decoding on the numbered sessions
    `busy-probe-1` ... `busy-probe-N`, all aborted at the end exactly as the
    single probe always was. `--busy-count 0` is `--no-busy`. E.2's three cells
    are that load at 0, 1 and 2 probes. NOTHING in this instrument ever stages
    two concurrently SPOKEN runs.
  * an OVERLAP COLUMN on every run -- the check proved tonight in
    `bench/28/gx10-1/partG-replay/replay_turn2.py`, whose pattern is restated
    here and NOT imported. The brain log is read, read-only, for
    `yield: ambient jobs held (first token of <run id>)` lines inside the run's
    UTC window. The LIST of run ids with their timestamps is reported, never a
    bare count, and a run that overlapped a SPOKEN run is marked `clean: false`
    and left out of the statistics while being kept in full in the output.
    The busy probes are text turns on their own sessions and are NOT spoken,
    so they are NOT overlaps: only a run SPOKEN on the robot's session
    (`--spoken-session`, default `reachy`) counts, which is established from
    the ledger's own `session_id` and not guessed from the log line.
  * the path constants resolve this file's own repo root and its own output
    directory. The one path under `bench/19/` is the fixed text, which is READ
    and never written, so the three cells speak task 19 Part B's exact reply.

Everything below is task 19 Part B's own docstring, unchanged:

Task 19 Part B, and the measurement task 15 D.3.3 said was missing: "a
per-chunk arrival trace under a fixed synthetic reply". The reply is
`bench/19/partB/fixed-text.txt`, the same text every run, and it is spoken by
**the brain's own speak path**, never by a direct call to the TTS engine.

THE THREE POINTS, and where each one comes from:

  1. the engine's first byte, as the brain's TTS adapter sees it
        `brain/src/brain/gateway_voice/tts.py`, `Qwen3TtsEngine.stream` ->
        `note_engine_first_byte`, written to the ledger row as
        `clauses[i].t_engine_first_byte_ms`
  2. every chunk the adapter yields, and the moment the brain hands that
     chunk's 20 ms frames to the socket
        `brain/src/brain/gateway_voice/session.py`, `VoiceSession._speak` ->
        `chunk_received` / `chunk_sent`, written as the row's `chunks` list,
        `[index, bytes, t_chunk_received_ms, t_sent_to_pi_ms]`
  3. the Pi's arrival and playback deficit
        its own `ws-speak summary ... ws_arrival[chunks= slow= max_gap=
        behind=]` line, read read-only over SSH and masked at capture by
        `bench/10/pi_summary.py`

Points 1 and 2 are one ledger row, `source='gateway'`, `event='tts_trace'`,
written only when the brain was started with **`BRAIN_TTS_TRACE=1`**; with the
knob off the brain writes the `turn_marks` row it always wrote and this script
says so and stops. The knob is read at session construction, so setting it
means an edit to `~/.config/hexapod/brain.env` and one `restart brain`.

TWO WAYS TO GET THE REPLY SPOKEN, and the honest difference between them:

  --via tts   (default) THE FIXED TEXT. This script opens a voice socket of
              its own -- the way `bench/10/mic_feed.py` opens one, token read
              in process from the env file and sent as a Bearer header, never
              printed, never in the URL -- and sends the text as v1 `tts`
              requests (contract 4.2), cut into clauses by the gateway's own
              `ClauseCutter` so the engine sees the same sequence of requests
              a real reply gives it. Everything from the engine to
              `send_bytes` is the deployed path byte for byte. What is NOT the
              deployed path is the socket at the far end: it is this process,
              on `gx10-1`, not the Pi over the head link. So points 1 and 2
              are exact and the Pi column is empty.

  --via run   THE PI SPEAKS. There is no frame in either contract that makes
              the robot speak a given string: the Pi opens its per-reply TTS
              socket only when a run's reply starts (voice contract 10.2), so
              the only way its speaker is on the far end of the trace is a
              real turn. This mode submits one `chat.send` on `/robot` and
              lets the Pi's driven socket speak the answer; the `tts_trace`
              row is then the Pi's socket's row, joined to its `ws-speak
              summary` by `run_id`. The text is the model's, so it is NOT
              fixed, and the run's json says `fixed_text: false`.

  Neither mode is a substitute for the other and both are recorded the same
  way, so the four cells can be read with the fixed text (production and the
  brain's send) and the head-link share can be read from the run-borne trace.

THE FOUR CELLS are the brief's: `local-idle`, `local-busy`, `remote-idle`,
`remote-busy`. `--busy` (implied by a `-busy` cell) first puts Tier A to work:
`--busy-count` `/robot` text turns on the sessions `busy-probe-1` ...
`busy-probe-N` asking for a long answer, started and left decoding while the
trace runs, then aborted. No `busy-probe-N` is the robot's session, so the Pi
neither hears one nor speaks one, and nothing on those sessions is ever
spoken at all -- they are engine load and only engine load.

WHAT THIS SCRIPT DOES NOT DO: it starts nothing, stops nothing, restarts
nothing, and writes nothing anywhere but its own output directory. Its only
contact with the Pi is one read-only `journalctl` over SSH, masked before it
touches the disk. It never touches `gx10-2`; the remote cells are the brain's
own configuration, switched by `deploy/speech-arm.sh` before this runs.

TASK 28 PART E.2's THREE CELLS, three runs each -- engine idle, one probe
decoding, two probes decoding, with TTS remote on gx10-2 throughout:

    uv run python bench/28/gx10-1/partE2/speak_trace28.py --cell remote-idle --busy-count 0 --runs 3
    uv run python bench/28/gx10-1/partE2/speak_trace28.py --cell remote-busy --busy-count 1 --runs 3
    uv run python bench/28/gx10-1/partE2/speak_trace28.py --cell remote-busy --busy-count 2 --runs 3

and the rest of task 19 Part B's own examples, with this file's path:

    # the whole cell, three runs
    uv run python bench/28/gx10-1/partE2/speak_trace28.py --cell local-idle --runs 3

    # the Pi as the speaker, so the arrival deficit has a row to join to
    uv run python bench/28/gx10-1/partE2/speak_trace28.py --cell local-idle --via run

    # everything it would do, and nothing done
    uv run python bench/28/gx10-1/partE2/speak_trace28.py --cell local-idle --dry-run

    # the summariser, the CSV join, the overlap classifier and the busy-probe
    # plumbing, all offline: nothing is connected, submitted or dialled
    uv run python bench/28/gx10-1/partE2/speak_trace28.py --self-check
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import csv
import hashlib
import json
import os
import pathlib
import platform
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime

HERE = pathlib.Path(__file__).resolve().parent
#: `bench/28/gx10-1/partE2` -> `bench/28/gx10-1` -> `bench/28` -> `bench` ->
#: the repo. Task 19's copy was two levels down (`bench/19/partB`) and said
#: `parents[2]`; this one is three, and getting it wrong is what would send an
#: output path back under `bench/19/`.
REPO = HERE.parents[3]
BENCH10 = REPO / "bench" / "10"
if str(BENCH10) not in sys.path:
    sys.path.insert(0, str(BENCH10))

#: Not task 19's `bench19-speak-trace/1`: a record written here carries the
#: busy-probe LIST and the overlap column, so it is a different shape and says
#: so. `bench/19/partB/cells.py` reads task 19's schema and is not run on these.
SCHEMA = "bench28-partE2-speak-trace/1"
CELLS = ("local-idle", "local-busy", "remote-idle", "remote-busy")

#: THE ONLY `bench/19/` PATH IN THIS FILE, and it is an INPUT: the fixed reply
#: is task 19 Part B's own text, read with `read_text()` and never written, so
#: E.2's cells speak the identical reply B's cells did. Nothing this script
#: writes goes near it.
DEFAULT_TEXT = str(REPO / "bench" / "19" / "partB" / "fixed-text.txt")
DEFAULT_ENV_FILE = "~/.config/hexapod/brain.env"
DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"
DEFAULT_VOICE_URL = "ws://127.0.0.1:18800/v1/realtime"
DEFAULT_ROBOT_URL = "ws://127.0.0.1:18792/robot"
DEFAULT_HEALTH_URL = "http://127.0.0.1:18792/health"
DEFAULT_SSH = "pollen@10.0.0.43"
#: `bench/28/gx10-1/partE2/runs`. Every file this script writes is under here.
DEFAULT_OUT = str(HERE / "runs")

#: The driver's own voice session. Deliberately NOT `reachy`: a socket on the
#: robot's session would attach to the robot's runs and could speak over a real
#: turn. Nothing else in the system uses this id, which is also how the run's
#: ledger rows are found (`session_id` in the row).
DEFAULT_SESSION = "bench19-speak"
#: The busy probes' session BASE, from the brief. The probes run on
#: `busy-probe-1` ... `busy-probe-N`: numbered even at N == 1, so the three
#: cells differ in the count and in nothing else.
DEFAULT_BUSY_SESSION = "busy-probe"
#: The robot's own session: the ONLY session whose runs are spoken out loud,
#: and so the only session an overlap can come from.
DEFAULT_SPOKEN_SESSION = "reachy"


def busy_session_name(base: str, n: int) -> str:
    """`busy-probe` -> `busy-probe-1`. Numbered at every N, including N == 1."""
    return f"{base}-{n}"
BUSY_PROMPT = (
    "Please give me a long, detailed answer, at least four hundred words, in plain "
    "prose with no lists: describe how a six-legged walking robot keeps its balance "
    "on uneven ground, what its legs and sensors have to do at each step, and how "
    "that differs from a wheeled robot on the same terrain."
)
#: `--via run`'s prompt. Long enough that the reply is worth tracing.
RUN_PROMPT = (
    "In about eighty words of plain prose, describe what a quiet room looks like "
    "early in the morning."
)

#: Task 17 Part C.2, measured ON `gx10-2` with no LAN hop and no brain in the
#: path: `POST /v1/audio/speech` to first PCM byte. The remote arm's own first
#: byte minus this is the hop's share (task 19 Part B.3).
GX10_2_STANDALONE_FIRST_CHUNK_MS = 556.2
#: Task 17 C.2 again: 78 characters produced 6.000 s of audio at 24 kHz, i.e.
#: 13.0 characters per second. That is what sizes the fixed text.
CHARS_PER_AUDIO_SECOND = 13.0

TTS_TRACE_EVENT = "tts_trace"
TURN_MARKS_EVENT = "turn_marks"

#: The brain's own log, and the scheduler line that marks a run's first token
#: (`brain/src/brain/scheduler/hold.py`). Read-only, tail only: a live writer
#: holds this file, and nothing here ever writes, truncates, rotates or
#: git-adds it.
DEFAULT_BRAIN_LOG = "/home/ryan/.local/state/hexapod/log/brain.log"
AMBIENT_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2}) (?P<time>\d{2}:\d{2}:\d{2}),(?P<ms>\d{3})\b"
    r".*yield: ambient jobs held \(first token of (?P<run_id>[A-Za-z0-9_-]+)\)"
)
#: The log's stamps are naive. `timedatectl` on gx10-1 reports `Etc/UTC` and
#: the stamps line up with the coordinator's UTC turns exactly, so they are
#: read as UTC. Same reading as `bench/28/gx10-1/partG-replay/replay_turn2.py`.
LOG_TZ = UTC
#: How much of the tail to read. A run's window is seconds to a minute wide and
#: the log grows a few MB a day; the file is never read whole.
DEFAULT_LOG_TAIL_BYTES = 8_000_000


# ---------------------------------------------------------------- utilities


def iso(epoch: float | None = None) -> str:
    return (
        datetime.fromtimestamp(time.time() if epoch is None else epoch, UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def pct(values: list[float], q: float) -> float | None:
    """The percentile `bench/10` uses: nearest-rank on the sorted list."""
    clean = sorted(v for v in values if v is not None)
    if not clean:
        return None
    index = min(len(clean) - 1, max(0, int(round(q * (len(clean) - 1)))))
    return round(clean[index], 3)


def load_env_file(path: pathlib.Path) -> dict[str, str]:
    """`KEY=value`, `#` comments, no interpolation -- systemd's shape.

    Restated here rather than imported so this script is stdlib, exactly as
    `bench/10/mic_feed.py` restates it.
    """
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


#: The voice socket's token, in `VoiceConfig.from_env`'s order.
VOICE_TOKEN_KEYS = ("BRAIN_VOICE_TOKEN", "BRAIN_TOKEN")
#: `/robot`'s. The body protocol's own key, and only it: a box that set a
#: separate `BRAIN_VOICE_TOKEN` would have the voice socket accepted and the
#: `/robot` socket closed with 4401 if this borrowed the voice one.
ROBOT_TOKEN_KEYS = ("BRAIN_TOKEN",)


def read_token(
    env_file: pathlib.Path, keys: tuple[str, ...] = VOICE_TOKEN_KEYS
) -> str | None:
    """The first of `keys` with a value, from the env file or the environment.

    The value is held in this process only: it goes into an
    `Authorization: Bearer` header and is never printed, never put in a URL
    (the query carrier is what uvicorn writes to the log) and never written to
    any output file.
    """
    env = load_env_file(env_file)
    for key in keys:
        value = env.get(key) or os.environ.get(key)
        if value:
            return value
    return None


#: The only keys this script ever reads out of the env file besides the token.
#: They carry no secret -- they are the three lines `bench/17/speech-box.env`
#: publishes -- and they are what says which arm a run was taken on.
ARM_KEYS = (
    "BRAIN_VOICE_TTS_URL",
    "BRAIN_VOICE_STT_URL",
    "BRAIN_TIER_B_URL",
    "BRAIN_TIER_A_URL",
    "BRAIN_TTS_TRACE",
)


def read_arm(env_file: pathlib.Path) -> dict[str, str]:
    env = load_env_file(env_file)
    out = {key: (os.environ.get(key) or env.get(key) or "") for key in ARM_KEYS}
    host = urllib.parse.urlsplit(out["BRAIN_VOICE_TTS_URL"] or "").hostname or ""
    out["tts_host"] = host
    out["arm"] = "local" if host in ("", "127.0.0.1", "localhost", "::1") else "remote"
    return out


def store_uri(path: pathlib.Path) -> str:
    return f"file:{path}?mode=ro"


def store_max_id(path: pathlib.Path) -> int:
    conn = sqlite3.connect(store_uri(path), uri=True)
    try:
        row = conn.execute("select coalesce(max(id), 0) from ledger").fetchone()
    finally:
        conn.close()
    return int(row[0] if row else 0)


GATEWAY_SQL = """
select id, ts, json
  from ledger
 where source = 'gateway'
   and json_extract(json,'$.event') in ('tts_trace','turn_marks')
   and id > ?
 order by id asc
"""


def new_gateway_rows(path: pathlib.Path, after_id: int) -> list[dict]:
    """Every gateway row newer than `after_id`. Read-only, as task 10 reads it."""
    conn = sqlite3.connect(store_uri(path), uri=True)
    try:
        rows = conn.execute(GATEWAY_SQL, (after_id,)).fetchall()
    finally:
        conn.close()
    out: list[dict] = []
    for row_id, ts, payload in rows:
        try:
            body = json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if isinstance(body, dict):
            body["_id"] = int(row_id)
            body["_ts"] = ts
            out.append(body)
    return out


#: `/health` carries the whole brain; only these say which arm answered and
#: whether it was up. The rest is left out so a run.json stays readable.
HEALTH_KEYS = ("status", "version", "engines", "voice", "tts", "stt", "tier_a", "tier_b", "mind")


def trim_health(health) -> dict | None:
    """`/health` down to the keys that say which arm this run was taken on."""
    if not isinstance(health, dict):
        return health
    kept = {key: health[key] for key in HEALTH_KEYS if key in health}
    text = json.dumps(kept)
    if len(text) > 20000:
        return {"note": f"/health kept keys are {len(text)} bytes; only status kept",
                "status": health.get("status")}
    return kept or {"note": "none of the expected /health keys were present"}


def get_json(url: str, timeout: float = 5.0) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310
            return json.loads(response.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001 - a health probe never fails a run
        return {"error": f"{type(exc).__name__}: {exc}"}


# ------------------------------------------------------------- the clauses


def cut_clauses(text: str, arm_env: dict[str, str]) -> list[str]:
    """The clauses the gateway itself would cut this text into.

    Imported from the brain rather than reimplemented: `ClauseCutter` is the
    thing under measurement and a second copy of its rules here would be a
    second thing to get wrong. The three cut knobs are read from the same env
    file the brain reads, so a box with non-default cuts is traced with its
    own.
    """
    try:
        from brain.gateway_voice.tts import ClauseCutter  # noqa: PLC0415
    except ImportError:  # a checkout without the workspace installed
        sys.path.insert(0, str(REPO / "brain" / "src"))
        from brain.gateway_voice.tts import ClauseCutter  # noqa: PLC0415

    def knob(name: str, default: int) -> int:
        raw = os.environ.get(name) or arm_env.get(name) or ""
        try:
            return int(raw)
        except (TypeError, ValueError):
            return default

    cutter = ClauseCutter(
        first_max_chars=knob("BRAIN_VOICE_TTS_FIRST_CUT_CHARS", 70),
        later_max_chars=knob("BRAIN_VOICE_TTS_LATER_CUT_CHARS", 200),
        first_min_words=knob("BRAIN_VOICE_TTS_FIRST_MIN_WORDS", 8),
    )
    clauses = cutter.feed(text)
    clauses += cutter.flush()
    return [clause for clause in clauses if clause.strip()]


# ------------------------------------------------------------- the sockets


async def speak_over_socket(args, clauses: list[str], headers: dict) -> dict:
    """Send the clauses down a voice socket and time everything that comes back.

    The driver's own clock is `time.time()` as well as `time.monotonic()`: on
    the local arm the brain is on this box, so its row's `t0_ts` and these wall
    stamps are the same clock and `brain send -> driver receive` is a real
    number. Across the head link it would not be, which is exactly why the Pi
    is asked for its own accounting instead of being timed from here.
    """
    from websockets.asyncio.client import connect  # noqa: PLC0415

    url = f"{args.url}?session={urllib.parse.quote(args.session)}&drive=0"
    out: dict = {
        "url_without_query": args.url,
        "session": args.session,
        "clauses": len(clauses),
        "frames": [],
        "binary_frames": 0,
        "bytes": 0,
        "arrivals": [],
    }
    t0 = time.monotonic()
    async with connect(url, additional_headers=headers, max_size=None) as ws:
        out["t_connect_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
        out["t_connect_wall"] = time.time()
        for clause in clauses:
            await ws.send(json.dumps({"type": "tts", "text": clause, "flush": True}))
        out["t_requests_sent_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
        deadline = time.monotonic() + args.timeout
        cumulative = 0
        while time.monotonic() < deadline:
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=args.recv_timeout)
            except TimeoutError:
                out["error"] = "timed out waiting for a frame"
                break
            now_mono, now_wall = time.monotonic(), time.time()
            if isinstance(message, bytes | bytearray):
                cumulative += len(message)
                out["binary_frames"] += 1
                out["bytes"] = cumulative
                out.setdefault("t_first_binary_ms", round((now_mono - t0) * 1000.0, 3))
                out.setdefault("t_first_binary_wall", now_wall)
                out["t_last_binary_ms"] = round((now_mono - t0) * 1000.0, 3)
                out["t_last_binary_wall"] = now_wall
                # (cumulative bytes, wall) is what joins a driver arrival to
                # the brain's own chunk boundaries without assuming a framing.
                out["arrivals"].append((cumulative, now_wall))
                continue
            frame = json.loads(message)
            kind = frame.get("type")
            out["frames"].append(kind)
            if kind == "audio.start":
                out["t_audio_start_ms"] = round((now_mono - t0) * 1000.0, 3)
                out["sample_rate"] = frame.get("sample_rate")
            elif kind == "error":
                out["error_frame"] = frame
            elif kind in ("audio.end", "audio.cancelled"):
                out["t_audio_end_ms"] = round((now_mono - t0) * 1000.0, 3)
                out["terminal"] = kind
                if len(
                    [f for f in out["frames"] if f in ("audio.end", "audio.cancelled")]
                ) >= len(clauses):
                    break
        else:
            out["error"] = out.get("error") or "timed out waiting for audio.end"
    out["t_closed_ms"] = round((time.monotonic() - t0) * 1000.0, 3)
    rate = int(out.get("sample_rate") or 24000)
    out["audio_seconds"] = round(out["bytes"] / (2.0 * rate), 4) if rate else None
    return out


class RobotTurn:
    """One `chat.send` on `/robot`, its run id, and its terminal.

    Used twice: by `--busy` on the `busy-probe` session, and by `--via run` on
    the robot's own session, where the Pi is the speaker.
    """

    def __init__(self, url: str, session: str, headers: dict) -> None:
        self.url = url
        self.session = session
        self.headers = headers
        self.run_id: str | None = None
        self.client_msg_id = uuid.uuid4().hex
        self.deltas = 0
        self.chars = 0
        self.state: str | None = None
        self.reason: str = ""
        self.t_submit = 0.0
        self.t_ack: float | None = None
        self.t_first_delta: float | None = None
        self.t_terminal: float | None = None
        self._ws = None
        self._reader: asyncio.Task | None = None
        self._first_delta = asyncio.Event()
        self._done = asyncio.Event()

    async def start(self, text: str) -> None:
        from websockets.asyncio.client import connect  # noqa: PLC0415

        url = f"{self.url}?session={urllib.parse.quote(self.session)}"
        self._ws = await connect(url, additional_headers=self.headers, max_size=None)
        self._reader = asyncio.create_task(self._read())
        self.t_submit = time.monotonic()
        await self._ws.send(
            json.dumps(
                {
                    "type": "chat.send",
                    "client_msg_id": self.client_msg_id,
                    "text": text,
                    "speaker": None,
                }
            )
        )

    async def _read(self) -> None:
        assert self._ws is not None
        with contextlib.suppress(Exception):
            async for message in self._ws:
                if isinstance(message, bytes | bytearray):
                    continue
                frame = json.loads(message)
                kind = frame.get("type")
                if kind == "user_message_ack" and frame.get("client_msg_id") == (
                    self.client_msg_id
                ):
                    self.run_id = frame.get("run_id")
                    self.t_ack = time.monotonic()
                elif kind == "assistant_delta" and frame.get("run_id") == self.run_id:
                    self.deltas += 1
                    self.chars += len(frame.get("text") or "")
                    if self.t_first_delta is None:
                        self.t_first_delta = time.monotonic()
                        self._first_delta.set()
                elif kind == "run_state" and frame.get("run_id") == self.run_id:
                    self.state = frame.get("state")
                    self.reason = frame.get("reason") or ""
                    self.t_terminal = time.monotonic()
                    self._done.set()

    async def wait_first_delta(self, timeout: float) -> bool:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._first_delta.wait(), timeout)
            return True
        return False

    async def wait_done(self, timeout: float) -> bool:
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._done.wait(), timeout)
            return True
        return False

    async def abort(self, reason: str = "bench19-partB") -> bool:
        if self._ws is None or self.run_id is None or self._done.is_set():
            return False
        with contextlib.suppress(Exception):
            await self._ws.send(
                json.dumps({"type": "chat.abort", "run_id": self.run_id, "reason": reason})
            )
            return True
        return False

    async def close(self) -> None:
        if self._reader is not None:
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader
        if self._ws is not None:
            with contextlib.suppress(Exception):
                await self._ws.close()

    def record(self) -> dict:
        def rel(value: float | None) -> float | None:
            return None if value is None else round((value - self.t_submit) * 1000.0, 3)

        return {
            "session": self.session,
            "run_id": self.run_id,
            "client_msg_id": self.client_msg_id,
            "deltas": self.deltas,
            "reply_chars": self.chars,
            "state": self.state,
            "reason": self.reason,
            "ack_ms": rel(self.t_ack),
            "first_delta_ms": rel(self.t_first_delta),
            "terminal_ms": rel(self.t_terminal),
        }


# ------------------------------------------------------- the busy probes


async def start_busy_probes(args, robot_headers: dict, record: dict, *, factory=RobotTurn):
    """Start `--busy-count` text turns and leave them decoding. THE LOAD CELL.

    Task 19 Part B started exactly one, on `busy-probe`. This starts N, on
    `busy-probe-1` ... `busy-probe-N`, and at N == 1 does precisely what B did
    apart from the session's number. All N are started before any is waited on,
    so the load during the trace is N concurrent decodes and not one.

    They are `/robot` TEXT turns. NOTHING on these sessions is ever spoken:
    they are Tier A load, which is what E.2's "busy" cell means.

    `factory` is `RobotTurn` in every real run; `--self-check` passes a stub so
    this plumbing can be exercised with nothing connected.
    """
    count = max(0, int(args.busy_count)) if args.busy else 0
    sessions = [busy_session_name(args.busy_session, i) for i in range(1, count + 1)]
    record["busy_count"] = count
    record["busy_sessions"] = sessions
    record["busy"] = []
    if count == 0:
        return []
    probes = []
    for session in sessions:
        probe = factory(args.robot_url, session, robot_headers)
        probes.append(probe)
        await probe.start(args.busy_prompt)
    got = list(
        await asyncio.gather(*(probe.wait_first_delta(args.busy_wait) for probe in probes))
    )
    record["busy_first_delta_each"] = got
    record["busy_first_delta"] = all(got)
    for probe, ok in zip(probes, got, strict=False):
        if not ok:
            print(
                f"  ! the busy probe on {probe.session} produced no delta before the "
                "trace started"
            )
    await asyncio.sleep(args.busy_warmup)
    return probes


async def finish_busy_probes(probes, record: dict) -> None:
    """Record, abort and close EVERY probe -- all of them, not just the first."""
    rows = []
    for probe in probes:
        row = probe.record()
        row["aborted"] = await probe.abort()
        rows.append(row)
        await probe.close()
    record["busy"] = rows


# ------------------------------------------------------------------ the Pi


def pi_rows(args, since: float, until: float) -> dict:
    """The Pi's `ws-speak summary` rows in the window, read-only and masked.

    `bench/10/pi_summary.py` owns the SSH command, the parse and the masking;
    this is the same call `bench/15/partD/run_turns.sh` makes, with a window
    rather than a chain.
    """
    out: dict = {"queried": False, "ssh": args.ssh, "rows": [], "note": ""}
    if not args.pi:
        out["note"] = "--no-pi: the Pi's journal was not read"
        return out
    import pi_summary  # noqa: PLC0415

    out["queried"] = True
    try:
        text, command = pi_summary.fetch_journal(
            args.ssh, args.unit, since - args.pi_pad, until + args.pi_pad, []
        )
    except SystemExit as exc:
        out["note"] = f"journal not read: {exc}"
        return out
    out["command"] = command
    out["rows"] = pi_summary.parse_journal(text)
    return out


# ------------------------------------------------------- the overlap column


def first_token_lines(
    log_path: pathlib.Path, tail_bytes: int = DEFAULT_LOG_TAIL_BYTES
) -> tuple[list[dict], str]:
    """Every `yield: ambient jobs held (first token of <run id>)` line in the
    tail of the brain log, as `{run_id, ts, epoch, line}`.

    The pattern is `bench/28/gx10-1/partG-replay/replay_turn2.py`'s, restated
    here rather than imported: that file is another part's instrument and this
    one stands alone. The log is opened `rb` and read from an offset; it is
    never written, never truncated, never rotated and never git-added -- a live
    writer holds it.
    """
    try:
        size = log_path.stat().st_size
    except OSError as exc:
        return [], f"{type(exc).__name__}: {exc}"
    start = max(0, size - tail_bytes)
    try:
        with log_path.open("rb") as handle:
            handle.seek(start)
            blob = handle.read()
    except OSError as exc:
        return [], f"{type(exc).__name__}: {exc}"
    text = blob.decode("utf-8", "replace")
    if start:
        # the first line is probably a fragment; drop it rather than mis-parse
        text = text.partition("\n")[2]
    out: list[dict] = []
    for line in text.splitlines():
        match = AMBIENT_RE.match(line)
        if not match:
            continue
        stamp = datetime.strptime(
            f"{match.group('date')} {match.group('time')}.{match.group('ms')}",
            "%Y-%m-%d %H:%M:%S.%f",
        ).replace(tzinfo=LOG_TZ)
        out.append(
            {
                "run_id": match.group("run_id"),
                "ts": stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "epoch": stamp.timestamp(),
                "line": line.strip(),
            }
        )
    return out, ""


RUN_SESSION_SQL = """
select distinct json_extract(json,'$.session_id')
  from ledger
 where source = 'gateway'
   and json_extract(json,'$.event') in ('tts_trace','turn_marks')
   and json_extract(json,'$.run_id') = ?
"""


def spoken_sessions(store: pathlib.Path, run_ids: list[str]) -> dict[str, list[str]]:
    """For each run id, the sessions whose voice socket wrote a row for it.

    A gateway `tts_trace`/`turn_marks` row is written by the session that SPOKE
    a reply and carries that session's id, so:

      * a run id with a row on the robot's session WAS spoken out loud;
      * a run id with no gateway row at all was decoded and never spoken --
        which is exactly what E.2's own busy probes are.

    This is what keeps the overlap column from counting this instrument's own
    engine load as an overlap and excluding every run.
    """
    out: dict[str, list[str]] = {}
    if not run_ids:
        return out
    conn = sqlite3.connect(store_uri(store), uri=True)
    try:
        for run_id in run_ids:
            rows = conn.execute(RUN_SESSION_SQL, (run_id,)).fetchall()
            out[run_id] = sorted({row[0] for row in rows if row and row[0]})
    finally:
        conn.close()
    return out


def overlap_check(
    *,
    log_path: pathlib.Path,
    store: pathlib.Path,
    window_start: float,
    window_end: float,
    spoken_session: str,
    my_run_ids: list,
    busy_run_ids: list,
    tail_bytes: int = DEFAULT_LOG_TAIL_BYTES,
) -> dict:
    """Which OTHER runs were SPOKEN inside this run's window.

    Every first-token line in the window is classified and kept, with its id
    and its timestamp -- a bare count is not evidence and is never reported.
    A line is an OVERLAP only when its run is neither this run's nor one of
    this run's busy probes' AND the ledger says it was spoken on
    `spoken_session`. A run with an overlap is `clean: false`, is left out of
    the statistics, and is still written out in full.

    A log that cannot be read makes the run NOT clean: an unchecked window is
    not a clean window.
    """
    lines, error = first_token_lines(log_path, tail_bytes)
    inside = [row for row in lines if window_start <= row["epoch"] <= window_end]
    mine = {run_id for run_id in my_run_ids if run_id}
    probes = {run_id for run_id in busy_run_ids if run_id}
    unknown = [row["run_id"] for row in inside if row["run_id"] not in mine | probes]
    sessions = spoken_sessions(store, sorted(set(unknown)))

    classified: list[dict] = []
    overlaps: list[dict] = []
    for row in inside:
        entry = dict(row)
        run_id = row["run_id"]
        if run_id in mine:
            entry["role"] = "this run"
            entry["overlap"] = False
        elif run_id in probes:
            entry["role"] = "this run's busy probe: a text turn, never spoken"
            entry["overlap"] = False
        else:
            found = sessions.get(run_id, [])
            entry["spoken_sessions"] = found
            if spoken_session in found:
                entry["role"] = f"SPOKEN on {spoken_session}"
                entry["overlap"] = True
            elif found:
                entry["role"] = "spoken on " + ", ".join(found) + f", not {spoken_session}"
                entry["overlap"] = False
            else:
                entry["role"] = "no gateway speech row: a text turn, not spoken"
                entry["overlap"] = False
        classified.append(entry)
        if entry["overlap"]:
            overlaps.append(entry)

    return {
        "log": str(log_path),
        "log_error": error,
        "pattern": "yield: ambient jobs held (first token of <run id>)",
        "spoken_session": spoken_session,
        "window": {
            "since": iso(window_start),
            "until": iso(window_end),
            "seconds": round(window_end - window_start, 3),
        },
        "my_run_ids": sorted(mine),
        "busy_probe_run_ids": sorted(probes),
        "first_tokens_in_window": classified,
        # the LIST, with timestamps. never a count on its own.
        "overlapping_spoken_runs": [
            {"run_id": row["run_id"], "ts": row["ts"], "line": row["line"]} for row in overlaps
        ],
        "clean": (not overlaps) and not error,
        "note": (
            "the brain log could not be read; a run is NOT called clean on a failed check"
            if error
            else ""
        ),
    }


def print_overlap(check: dict) -> None:
    window = check["window"]
    print(
        f"  overlap check: window {window['since']} .. {window['until']}"
        f" ({window['seconds']:.1f} s), spoken session {check['spoken_session']}"
    )
    if check["log_error"]:
        print(f"    ! the brain log could not be read: {check['log_error']}")
    for row in check["first_tokens_in_window"]:
        print(f"      {row['ts']}  {row['run_id']:<16} {row['role']}")
    overlaps = check["overlapping_spoken_runs"]
    if not overlaps:
        print(
            "    runs SPOKEN inside this window: none"
            + ("" if check["clean"] else " -- but the check failed")
            + (" -- CLEAN" if check["clean"] else " -- NOT CLEAN")
        )
        return
    print("    runs SPOKEN inside this window -- OVERLAPPED, this run is excluded:")
    for row in overlaps:
        print(f"      {row['ts']}  {row['run_id']}   {row['line']}")


# ------------------------------------------------------------- the summary


def summarise(record: dict) -> dict:
    """The per-run numbers the cells table is built from."""
    trace = record.get("trace") or {}
    totals = trace.get("totals") or {}
    clauses = trace.get("clauses") or []
    chunks = trace.get("chunks") or []
    first = clauses[0] if clauses else {}
    arm = record.get("arm") or {}

    def gap(a, b):
        if a is None or b is None:
            return None
        return round(a - b, 3)

    lags = [
        round(chunk[3] - chunk[2], 3)
        for chunk in chunks
        if len(chunk) >= 4 and chunk[2] is not None and chunk[3] is not None
    ]
    engine_first = gap(first.get("t_engine_first_byte_ms"), first.get("t_request_ms"))
    summary = {
        # the brief's "first chunk": request out -> the engine's first byte,
        # as the adapter sees it, on the reply's FIRST clause
        "first_chunk_engine_ms": engine_first,
        # ... and the same instant measured at the session, one hand-off later
        "first_chunk_session_ms": gap(first.get("t_first_chunk_ms"), first.get("t_request_ms")),
        "first_clause_audio_seconds": first.get("audio_seconds"),
        # the brief's "real-time factor of production": audio seconds produced
        # per wall second. Above 1.0 is faster than real time.
        "produce_audio_s_per_wall_s": totals.get("audio_s_per_wall_s"),
        "produce_wall_s_per_audio_s": totals.get("wall_s_per_audio_s"),
        "audio_seconds": totals.get("audio_seconds"),
        "produce_wall_s": (
            None if totals.get("produce_ms") is None else round(totals["produce_ms"] / 1000.0, 3)
        ),
        "clauses": totals.get("clauses"),
        "chunks": totals.get("chunks"),
        "chunk_bytes_p50": pct([float(c[1]) for c in chunks], 0.5),
        # what the send itself costs: chunk received -> its frames handed over
        "send_lag_ms_p50": pct(lags, 0.5),
        "send_lag_ms_p90": pct(lags, 0.9),
        "send_lag_ms_max": max(lags) if lags else None,
        "lan_hop_ms": None,
        "lan_hop_note": "",
    }
    if arm.get("arm") == "remote" and engine_first is not None:
        # Part B.3: the brain's first byte across the LAN minus `gx10-2`'s own
        # standalone first chunk, which is the same instant with no hop.
        summary["lan_hop_ms"] = round(engine_first - GX10_2_STANDALONE_FIRST_CHUNK_MS, 3)
        summary["lan_hop_note"] = (
            f"brain-seen first byte minus gx10-2's standalone "
            f"{GX10_2_STANDALONE_FIRST_CHUNK_MS} ms (task 17 Part C.2)"
        )
    elif engine_first is not None:
        summary["lan_hop_note"] = "local arm: no LAN hop in this number"

    # the Pi's own accounting for this reply, when there is a row for it
    pi_row = record.get("pi_row")
    if pi_row:
        wall_ms = (pi_row.get("wall_s") or 0.0) * 1000.0
        behind = pi_row.get("behind_ms")
        summary["pi_behind_ms"] = behind
        summary["pi_behind_pct_of_wall"] = (
            None if not wall_ms or behind is None else round(100.0 * behind / wall_ms, 2)
        )
        summary["pi_slow"] = pi_row.get("slow")
        summary["pi_chunks"] = pi_row.get("chunks")
        summary["pi_slow_pct"] = (
            None
            if not pi_row.get("chunks")
            else round(100.0 * (pi_row.get("slow") or 0) / pi_row["chunks"], 2)
        )
        summary["pi_max_gap_ms"] = pi_row.get("max_gap_ms")
        summary["pi_underrun_chunks"] = pi_row.get("underrun_chunks")
        summary["pi_wall_s"] = pi_row.get("wall_s")
        # The brief's "brain-side minus Pi-side": the gateway handed the whole
        # reply over in `produce_wall_s`; the Pi took `wall_s` to play it and
        # says how much of that it spent waiting. What is left is the link's.
        if summary["produce_wall_s"] is not None and pi_row.get("wall_s"):
            summary["brain_minus_pi_s"] = round(
                summary["produce_wall_s"] - float(pi_row["wall_s"]), 3
            )
    else:
        summary["pi_behind_ms"] = None
        summary["pi_note"] = record.get("pi", {}).get("note") or "no ws-speak row for this reply"
    return summary


def chunk_rows(record: dict) -> list[dict]:
    """The per-chunk CSV: the row's three points, plus the driver's arrival.

    The driver's arrival is joined by CUMULATIVE BYTES, not by frame count: the
    gateway re-frames every chunk into 20 ms frames, so the instant the driver
    has as many bytes as the brain had sent by the end of chunk *i* is the
    instant chunk *i* had fully arrived.
    """
    trace = record.get("trace") or {}
    chunks = trace.get("chunks") or []
    driver = record.get("driver") or {}
    arrivals = list(driver.get("arrivals") or [])
    rate = int(trace.get("sample_rate") or 24000)
    t0_wall = None
    if trace.get("t0_ts"):
        with contextlib.suppress(ValueError):
            t0_wall = datetime.fromisoformat(trace["t0_ts"].replace("Z", "+00:00")).timestamp()
    rows: list[dict] = []
    cumulative = 0
    cursor = 0
    for chunk in chunks:
        index, nbytes, received, sent = (chunk + [None, None])[:4]
        cumulative += int(nbytes or 0)
        row = {
            "index": index,
            "bytes": nbytes,
            "t_chunk_received_ms": received,
            "t_sent_to_pi_ms": sent,
            "send_lag_ms": (
                None if received is None or sent is None else round(sent - received, 3)
            ),
            "cum_bytes": cumulative,
            "cum_audio_s": round(cumulative / (2.0 * rate), 4) if rate else None,
            "t_sent_wall": (
                None if (t0_wall is None or sent is None) else round(t0_wall + sent / 1000.0, 6)
            ),
            "driver_recv_wall": None,
            "brain_to_driver_ms": None,
        }
        while cursor < len(arrivals) and arrivals[cursor][0] < cumulative:
            cursor += 1
        if cursor < len(arrivals):
            row["driver_recv_wall"] = round(float(arrivals[cursor][1]), 6)
            if row["t_sent_wall"] is not None:
                row["brain_to_driver_ms"] = round(
                    (float(arrivals[cursor][1]) - row["t_sent_wall"]) * 1000.0, 3
                )
        rows.append(row)
    return rows


CSV_FIELDS = (
    "index",
    "bytes",
    "t_chunk_received_ms",
    "t_sent_to_pi_ms",
    "send_lag_ms",
    "cum_bytes",
    "cum_audio_s",
    "t_sent_wall",
    "driver_recv_wall",
    "brain_to_driver_ms",
)


# --------------------------------------------------------------- one run


async def one_run(args, index: int, text: str, clauses: list[str], out_dir: pathlib.Path) -> dict:
    env_file = pathlib.Path(args.env_file).expanduser()
    store = pathlib.Path(args.store).expanduser()
    arm = read_arm(env_file)
    token = read_token(env_file)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    robot_token = read_token(env_file, ROBOT_TOKEN_KEYS)
    robot_headers = {"Authorization": f"Bearer {robot_token}"} if robot_token else {}

    record: dict = {
        "schema": SCHEMA,
        "cell": args.cell,
        "run": index,
        "of_runs": args.runs,
        "via": args.via,
        "fixed_text": args.via == "tts",
        "started_ts": iso(),
        "host": platform.node(),
        "arm": arm,
        "arm_matches_cell": (args.cell.startswith(arm["arm"])),
        "auth": {
            "voice": "Bearer header" if token else "none",
            "robot": "Bearer header" if robot_token else "none",
        },
        "text": {
            "path": str(pathlib.Path(args.text_file)),
            "chars": len(text),
            "words": len(text.split()),
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "estimated_audio_seconds": round(len(text) / CHARS_PER_AUDIO_SECOND, 2),
            "clauses": clauses,
        },
        "health": trim_health(get_json(args.health_url)),
    }
    if not record["arm_matches_cell"]:
        print(
            f"  ! WARNING: --cell {args.cell} but BRAIN_VOICE_TTS_URL points at "
            f"the {arm['arm']} arm ({arm['tts_host'] or 'loopback'})"
        )
    if str(arm.get("BRAIN_TTS_TRACE", "")).strip().lower() not in ("1", "true", "yes", "on"):
        print(
            "  ! WARNING: BRAIN_TTS_TRACE is not set in the env file. If the brain "
            "was not started with it, there will be no tts_trace row."
        )

    last_id = store_max_id(store)
    busies: list = []
    turn: RobotTurn | None = None
    t_start = time.time()
    try:
        busies = await start_busy_probes(args, robot_headers, record)

        if args.via == "tts":
            record["driver"] = await speak_over_socket(args, clauses, headers)
        else:
            turn = RobotTurn(args.robot_url, args.run_session, robot_headers)
            await turn.start(args.run_prompt)
            await turn.wait_done(args.timeout)
            # The Pi's socket closes after `audio.end`, and the row is written
            # then; the reply's audio outlives the run's terminal.
            await asyncio.sleep(args.run_drain)
            record["turn"] = turn.record()
    finally:
        t_end = time.time()
        # every probe recorded, every probe aborted, every probe closed
        await finish_busy_probes(busies, record)
        if turn is not None:
            await turn.close()

    record["finished_ts"] = iso(t_end)
    record["window"] = {"since": iso(t_start), "until": iso(t_end)}

    # the ledger rows this run produced
    rows = []
    deadline = time.monotonic() + args.row_wait
    while time.monotonic() < deadline:
        rows = new_gateway_rows(store, last_id)
        if any(row.get("event") == TTS_TRACE_EVENT for row in _mine(rows, args, record)):
            break
        await asyncio.sleep(0.25)
    mine = _mine(rows, args, record)
    traces = [row for row in mine if row.get("event") == TTS_TRACE_EVENT]
    marks = [row for row in mine if row.get("event") == TURN_MARKS_EVENT]
    record["trace"] = traces[-1] if traces else None
    record["marks"] = marks[-1] if marks else None
    record["ledger_rows_seen"] = len(rows)
    if record["trace"] is None:
        record["trace_missing"] = (
            "no tts_trace row: the brain is not running with BRAIN_TTS_TRACE=1, "
            "or the reply was spoken by a socket on another session"
        )
        print(f"  ! {record['trace_missing']}")

    # the Pi's side
    record["pi"] = pi_rows(args, t_start, t_end)
    run_id = (record.get("trace") or {}).get("run_id") or (
        (record.get("turn") or {}).get("run_id")
    )
    record["pi_row"] = None
    for row in record["pi"]["rows"]:
        if run_id and row.get("run_id") == run_id:
            record["pi_row"] = row
    if record["pi"]["rows"] and record["pi_row"] is None:
        record["pi"]["note"] = (
            f"{len(record['pi']['rows'])} ws-speak row(s) in the window, none for "
            f"{run_id or 'this reply'}"
            + (
                " -- expected with --via tts: this driver is the speaker, so the "
                "rows in the window are the robot's own turns"
                if args.via == "tts"
                else ""
            )
        )
    # THE OVERLAP COLUMN. Run after the ledger wait above, so a spoken run that
    # started inside this window has had time to write the row that says which
    # session spoke it.
    record["overlap"] = overlap_check(
        log_path=pathlib.Path(args.brain_log).expanduser(),
        store=store,
        window_start=t_start,
        window_end=t_end,
        spoken_session=args.spoken_session,
        my_run_ids=[run_id, (record.get("turn") or {}).get("run_id")],
        busy_run_ids=[row.get("run_id") for row in (record.get("busy") or [])],
        tail_bytes=args.log_tail_bytes,
    )
    record["clean"] = bool(record["overlap"]["clean"])
    print_overlap(record["overlap"])

    record["summary"] = summarise(record)

    rows_csv = write_run(record, out_dir)
    print(f"  -> {out_dir}/run.json  ({len(rows_csv)} chunks)")
    print("  " + one_line(record))
    return record


def write_run(record: dict, out_dir: pathlib.Path) -> list[dict]:
    """One JSON and one per-chunk CSV. The only files this script writes."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_csv = chunk_rows(record)
    with (out_dir / "chunks.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_FIELDS))
        writer.writeheader()
        writer.writerows(rows_csv)
    # The per-frame arrival list is the CSV's join key and nothing else; it is
    # a thousand pairs for a 20 s reply, so it stays out of the json.
    if isinstance(record.get("driver"), dict):
        record["driver"]["arrival_count"] = len(record["driver"].pop("arrivals", []) or [])
    (out_dir / "run.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return rows_csv


def _mine(rows: list[dict], args, record: dict) -> list[dict]:
    """The rows this run produced: the driver's own session, or the run's id."""
    if args.via == "tts":
        return [row for row in rows if row.get("session_id") == args.session]
    run_id = (record.get("turn") or {}).get("run_id")
    return [row for row in rows if run_id and row.get("run_id") == run_id]


def one_line(record: dict) -> str:
    s = record.get("summary") or {}
    parts = [
        f"first chunk {fmt(s.get('first_chunk_engine_ms'))} ms",
        f"RTF {fmt(s.get('produce_audio_s_per_wall_s'))} audio s/wall s",
        f"audio {fmt(s.get('audio_seconds'))} s in {fmt(s.get('produce_wall_s'))} s",
        f"send lag p50 {fmt(s.get('send_lag_ms_p50'))} ms",
    ]
    if s.get("pi_behind_ms") is not None:
        parts.append(f"Pi behind {fmt(s.get('pi_behind_pct_of_wall'))}% of wall")
    if s.get("lan_hop_ms") is not None:
        parts.append(f"LAN hop {fmt(s.get('lan_hop_ms'))} ms")
    if "overlap" in record:
        overlaps = record["overlap"]["overlapping_spoken_runs"]
        parts.append(
            "clean"
            if record.get("clean")
            else (
                "EXCLUDED, overlapped by "
                + (
                    ", ".join(f"{row['run_id']}@{row['ts']}" for row in overlaps)
                    or f"an unreadable log: {record['overlap']['log_error']}"
                )
            )
        )
    return " | ".join(parts)


def fmt(value) -> str:
    return "-" if value is None else (f"{value:g}" if isinstance(value, int | float) else str(value))


# ------------------------------------------------------- the cell summary


def cell_summary(args, records: list[dict]) -> dict:
    """The cell's numbers. STATISTICS ARE OVER CLEAN RUNS ONLY.

    Every run is listed, the excluded ones with the ids that overlapped them;
    only the clean ones are in the percentiles.
    """
    kept = [record for record in records if record.get("clean")]
    excluded = [record for record in records if not record.get("clean")]

    def p50(key: str) -> float | None:
        values = [(record.get("summary") or {}).get(key) for record in kept]
        return pct([float(v) for v in values if v is not None], 0.5)

    return {
        "schema": SCHEMA,
        "cell": args.cell,
        "busy_count": args.busy_count,
        "busy_sessions": [
            busy_session_name(args.busy_session, i) for i in range(1, args.busy_count + 1)
        ],
        "via": args.via,
        "runs": len(records),
        "clean_runs": len(kept),
        "out_dir": str(pathlib.Path(args.out) / f"{args.cell}-probes{args.busy_count}"),
        "excluded_runs": [
            {
                "run": record.get("run"),
                "overlapping_spoken_runs": (record.get("overlap") or {}).get(
                    "overlapping_spoken_runs", []
                ),
                "log_error": (record.get("overlap") or {}).get("log_error", ""),
            }
            for record in excluded
        ],
        "statistics_scope": "Statistics are over clean runs only.",
        "first_chunk_engine_ms_p50": p50("first_chunk_engine_ms"),
        "produce_wall_s_per_audio_s_p50": p50("produce_wall_s_per_audio_s"),
        "produce_audio_s_per_wall_s_p50": p50("produce_audio_s_per_wall_s"),
        "expectation": (
            "task 28 Part E.2 expects about 576 ms to the first chunk and about 1.27 wall "
            "seconds per audio second in every cell, TTS being remote on gx10-2 while the "
            "engine load is local on gx10-1"
        ),
        "runs_table": [
            {
                "run": record.get("run"),
                "clean": bool(record.get("clean")),
                "first_chunk_engine_ms": (record.get("summary") or {}).get(
                    "first_chunk_engine_ms"
                ),
                "produce_wall_s_per_audio_s": (record.get("summary") or {}).get(
                    "produce_wall_s_per_audio_s"
                ),
                "overlapping_spoken_runs": [
                    f"{row['run_id']}@{row['ts']}"
                    for row in (record.get("overlap") or {}).get("overlapping_spoken_runs", [])
                ],
            }
            for record in records
        ],
    }


def print_cell_summary(summary: dict) -> None:
    print()
    print(f"# cell {summary['cell']}  busy-count {summary['busy_count']}"
          f"  ({', '.join(summary['busy_sessions']) or 'no probes: the engine is idle'})")
    print(f"  {'run':>3}  {'clean':<5}  {'first chunk ms':>14}  {'wall s / audio s':>16}"
          "  overlapped by")
    for row in summary["runs_table"]:
        print(
            f"  {row['run']:>3}  {str(bool(row['clean'])).lower():<5}"
            f"  {fmt(row['first_chunk_engine_ms']):>14}"
            f"  {fmt(row['produce_wall_s_per_audio_s']):>16}"
            f"  {', '.join(row['overlapping_spoken_runs']) or '-'}"
        )
    print(f"  clean runs: {summary['clean_runs']} of {summary['runs']}")
    for row in summary["excluded_runs"]:
        ids = ", ".join(
            f"{item['run_id']}@{item['ts']}" for item in row["overlapping_spoken_runs"]
        )
        print(f"  run {row['run']} EXCLUDED: overlapped by {ids or row['log_error']}")
    print("  Statistics are over clean runs only.")
    print(f"  first chunk, engine p50:      {fmt(summary['first_chunk_engine_ms_p50'])} ms")
    print(f"  production p50:               {fmt(summary['produce_wall_s_per_audio_s_p50'])}"
          " wall s per audio s")
    print(f"  expectation:                  {summary['expectation']}")


# ------------------------------------------------------- the self-check


def synthetic_record(*, arm: str = "remote", with_pi: bool = True) -> dict:
    """A run record shaped exactly as a real one, with numbers chosen so the
    arithmetic can be checked by hand.

    Two clauses at 24 kHz. Clause 0: request at 0 ms, the engine's first byte
    at 500 ms, then 60 chunks of 4,800 B (0.1 s of audio each) one every
    100 ms, so 6.000 s of audio is produced between 0 and 6,400 ms. Clause 1
    is the same shape 500 ms later and half as long. Each chunk is handed to
    the socket 2 ms after it is received, and the driver has it 3 ms after
    that. The Pi's row is a real `ws-speak summary` line's fields.
    """
    rate = 24000
    chunk_bytes = 4800  # 0.1 s of audio
    chunks: list[list] = []
    clauses: list[dict] = []
    index = 0
    t0_wall = 1_757_000_000.0
    arrivals: list[list] = []
    cumulative = 0
    for clause_index, (t_request, count) in enumerate(((0.0, 60), (6900.0, 30))):
        first_byte = t_request + 500.0
        first_chunk = last_chunk = None
        for i in range(count):
            received = first_byte + 100.0 * i
            sent = received + 2.0
            chunks.append([index, chunk_bytes, round(received, 3), round(sent, 3)])
            cumulative += chunk_bytes
            arrivals.append([cumulative, round(t0_wall + (sent + 3.0) / 1000.0, 6)])
            first_chunk = first_chunk if first_chunk is not None else received
            last_chunk = received
            index += 1
        clauses.append(
            {
                "index": clause_index,
                "chars": 82,
                "t_request_ms": t_request,
                "t_engine_first_byte_ms": first_byte,
                "t_first_chunk_ms": first_chunk,
                "t_last_chunk_ms": last_chunk,
                "t_end_ms": last_chunk + 2.0,
                "chunks": count,
                "bytes": count * chunk_bytes,
                "pause_ms": 200,
                "audio_seconds": round(count * chunk_bytes / (2.0 * rate), 4),
                "produce_ms": round(last_chunk - t_request, 3),
                "error": None,
            }
        )
    total_bytes = sum(c[1] for c in chunks)
    produce_ms = clauses[-1]["t_last_chunk_ms"] - clauses[0]["t_request_ms"]
    audio_s = total_bytes / (2.0 * rate)
    record: dict = {
        "schema": SCHEMA,
        "synthetic": True,
        "cell": "self-check",
        "run": 1,
        "via": "run" if with_pi else "tts",
        "fixed_text": not with_pi,
        "started_ts": iso(t0_wall),
        "arm": {"arm": arm, "BRAIN_VOICE_TTS_URL": "http://10.0.0.46:8013"},
        "arm_matches_cell": True,
        "driver": {"arrivals": arrivals, "bytes": total_bytes},
        "trace": {
            "event": TTS_TRACE_EVENT,
            "run_id": "r0123456789ab",
            "session_id": "reachy",
            "socket_id": "abcd1234",
            "sample_rate": rate,
            "t0_ts": iso(t0_wall),
            "totals": {
                "clauses": len(clauses),
                "chunks": len(chunks),
                "chunks_recorded": len(chunks),
                "truncated": False,
                "bytes": total_bytes,
                "audio_seconds": round(audio_s, 4),
                "t_first_request_ms": 0.0,
                "t_engine_first_byte_ms": 500.0,
                "t_first_chunk_ms": 500.0,
                "t_last_chunk_ms": clauses[-1]["t_last_chunk_ms"],
                "t_last_sent_ms": chunks[-1][3],
                "produce_ms": round(produce_ms, 3),
                "audio_s_per_wall_s": round(audio_s / (produce_ms / 1000.0), 4),
                "wall_s_per_audio_s": round((produce_ms / 1000.0) / audio_s, 4),
            },
            "clauses": clauses,
            "chunk_fields": list(("index", "bytes", "t_chunk_received_ms", "t_sent_to_pi_ms")),
            "chunks": chunks,
        },
        "pi": {"queried": True, "rows": [], "note": ""},
        "pi_row": None,
    }
    if with_pi:
        record["pi_row"] = {
            "run_id": "r0123456789ab",
            "wall_s": 14.0,
            "first_text_ms": 0,
            "spoken_chars": 278,
            "underrun_chunks": 1,
            "buffered_at_end": 0,
            "chunks": 700,
            "slow": 21,
            "max_gap_ms": 1097,
            "behind_ms": 1946,
        }
        record["pi"]["rows"] = [record["pi_row"]]
    record["summary"] = summarise(record)
    return record


class _StubTurn:
    """A `RobotTurn` that connects to nothing, for the offline probe check.

    Same surface as `RobotTurn` for the three calls `start_busy_probes` and
    `finish_busy_probes` make, so the plumbing can be exercised with no brain,
    no socket and no run.
    """

    def __init__(self, url: str, session: str, headers: dict) -> None:
        self.url = url
        self.session = session
        self.headers = headers
        self.run_id = f"stub-{session}"
        self.started: str | None = None
        self.aborted = False
        self.closed = False

    async def start(self, text: str) -> None:
        self.started = text

    async def wait_first_delta(self, timeout: float) -> bool:
        return True

    async def abort(self, reason: str = "bench19-partB") -> bool:
        self.aborted = True
        return True

    async def close(self) -> None:
        self.closed = True

    def record(self) -> dict:
        return {"session": self.session, "run_id": self.run_id, "state": "stub"}


def busy_probe_self_check() -> list[tuple[str, object, object]]:
    """`--busy-count` with nothing connected: the session names, the records
    kept, the aborts, and `--busy-count 0` being exactly `--no-busy`."""

    async def cell(busy: bool, count: int) -> dict:
        args = argparse.Namespace(
            busy=busy,
            busy_count=count,
            busy_session=DEFAULT_BUSY_SESSION,
            busy_prompt=BUSY_PROMPT,
            busy_wait=1.0,
            busy_warmup=0.0,
            robot_url=DEFAULT_ROBOT_URL,
        )
        record: dict = {}
        probes = await start_busy_probes(args, {}, record, factory=_StubTurn)
        await finish_busy_probes(probes, record)
        record["_sessions"] = [probe.session for probe in probes]
        record["_aborted"] = [probe.aborted for probe in probes]
        record["_closed"] = [probe.closed for probe in probes]
        return record

    no_busy = asyncio.run(cell(False, 1))  # --no-busy, whatever the count says
    zero = asyncio.run(cell(True, 0))  # --busy-count 0
    one = asyncio.run(cell(True, 1))
    two = asyncio.run(cell(True, 2))
    return [
        ("busy: --no-busy starts none", no_busy["_sessions"], []),
        ("busy: --busy-count 0 == --no-busy", zero == no_busy, True),
        ("busy: N=1 session name", one["_sessions"], ["busy-probe-1"]),
        ("busy: N=1 records kept", [r["session"] for r in one["busy"]], ["busy-probe-1"]),
        ("busy: N=1 aborted", [r["aborted"] for r in one["busy"]], [True]),
        (
            "busy: N=2 session names",
            two["_sessions"],
            ["busy-probe-1", "busy-probe-2"],
        ),
        (
            "busy: N=2 records kept",
            [r["session"] for r in two["busy"]],
            ["busy-probe-1", "busy-probe-2"],
        ),
        ("busy: N=2 all aborted", [r["aborted"] for r in two["busy"]], [True, True]),
        ("busy: N=2 all closed", two["_closed"], [True, True]),
        ("busy: N=2 sessions recorded", two["busy_sessions"], ["busy-probe-1", "busy-probe-2"]),
    ]


def overlap_self_check(out_dir: pathlib.Path) -> list[tuple[str, object, object]]:
    """The overlap classifier over a log and a ledger written here, so the
    rule can be checked without a brain: this run's own id and its busy probes
    are not overlaps, a text turn on another session is not an overlap, and a
    run SPOKEN on the robot's session is.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "fake-brain.log"
    store_path = out_dir / "fake-ledger.db"
    t0 = 1_757_000_000.0

    def line(offset: float, run_id: str) -> str:
        when = datetime.fromtimestamp(t0 + offset, LOG_TZ).strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]
        return (
            f"{when} INFO brain.scheduler.hold: "
            f"yield: ambient jobs held (first token of {run_id})"
        )

    log_path.write_text(
        "\n".join(
            [
                line(1.0, "rmine00000001"),  # this run's own spoken turn
                line(2.0, "rbusy00000001"),  # a probe, known by id
                line(3.0, "rbusy00000002"),  # a probe NOT known by id, and unspoken
                line(10.0, "rother0000001"),  # SPOKEN on reachy -- the overlap
                line(11.0, "rother0000002"),  # spoken on someone else's session
                line(600.0, "routside00001"),  # spoken, but outside the window
                "2026-09-11 06:44:31,743 INFO brain.gateway: something else entirely",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    if store_path.exists():
        store_path.unlink()
    conn = sqlite3.connect(store_path)
    try:
        conn.execute("create table ledger (id integer primary key, ts text, source text, json text)")
        rows = [
            (1, "reachy", "tts_trace", "rother0000001"),
            (2, "someone-else", "turn_marks", "rother0000002"),
            (3, "reachy", "tts_trace", "routside00001"),
            (4, "reachy", "tts_trace", "rmine00000001"),
        ]
        for row_id, session, event, run_id in rows:
            conn.execute(
                "insert into ledger (id, ts, source, json) values (?,?,?,?)",
                (
                    row_id,
                    iso(t0),
                    "gateway",
                    json.dumps({"event": event, "run_id": run_id, "session_id": session}),
                ),
            )
        conn.commit()
    finally:
        conn.close()

    kwargs = {
        "log_path": log_path,
        "store": store_path,
        "spoken_session": DEFAULT_SPOKEN_SESSION,
        "my_run_ids": ["rmine00000001"],
        "busy_run_ids": ["rbusy00000001"],
    }
    dirty = overlap_check(window_start=t0, window_end=t0 + 30.0, **kwargs)
    clean = overlap_check(window_start=t0, window_end=t0 + 5.0, **kwargs)
    roles = {row["run_id"]: row["role"] for row in dirty["first_tokens_in_window"]}
    return [
        ("overlap: log read", dirty["log_error"], ""),
        ("overlap: lines in window", len(dirty["first_tokens_in_window"]), 5),
        (
            "overlap: the ids, never a count",
            [row["run_id"] for row in dirty["overlapping_spoken_runs"]],
            ["rother0000001"],
        ),
        (
            "overlap: the id carries its ts",
            dirty["overlapping_spoken_runs"][0]["ts"],
            iso(t0 + 10.0),
        ),
        ("overlap: overlapped run not clean", dirty["clean"], False),
        ("overlap: this run is not an overlap", roles["rmine00000001"], "this run"),
        (
            "overlap: a known probe is not one",
            roles["rbusy00000001"],
            "this run's busy probe: a text turn, never spoken",
        ),
        (
            "overlap: an unspoken turn is not one",
            roles["rbusy00000002"],
            "no gateway speech row: a text turn, not spoken",
        ),
        (
            "overlap: another session is not one",
            roles["rother0000002"],
            "spoken on someone-else, not reachy",
        ),
        ("overlap: outside the window is out", "routside00001" in roles, False),
        ("overlap: a quiet window is clean", clean["clean"], True),
        ("overlap: a quiet window lists none", clean["overlapping_spoken_runs"], []),
        (
            "overlap: an unreadable log is not clean",
            overlap_check(
                window_start=t0,
                window_end=t0 + 30.0,
                **{**kwargs, "log_path": out_dir / "no-such.log"},
            )["clean"],
            False,
        ),
    ]


def self_check(out_dir: pathlib.Path) -> int:
    """Run the summariser and the CSV join over a record whose numbers are
    known, and write it out so `cells.py` can be exercised on it too.

    This is the only part of this script that can be verified without the
    brain, the engines, the robot and a measurement window; task 19 recorded
    its copy's output in `bench/19/partB/01-self-check.txt` and task 28 E.2
    records this one's under `bench/28/gx10-1/partE2/`. Nothing is written
    outside this script's own output directory, here as everywhere.
    """
    record = synthetic_record()
    s = record["summary"]
    checks: list[tuple[str, object, object]] = [
        ("first chunk (engine - request)", s["first_chunk_engine_ms"], 500.0),
        ("first chunk (session - request)", s["first_chunk_session_ms"], 500.0),
        ("audio seconds", s["audio_seconds"], 9.0),
        ("production wall s", s["produce_wall_s"], 10.3),
        ("RTF, audio s per wall s", s["produce_audio_s_per_wall_s"], 0.8738),
        ("RTF, wall s per audio s", s["produce_wall_s_per_audio_s"], 1.1444),
        ("chunks", s["chunks"], 90),
        ("send lag p50 ms", s["send_lag_ms_p50"], 2.0),
        ("send lag max ms", s["send_lag_ms_max"], 2.0),
        ("LAN hop ms (first byte - 556.2)", s["lan_hop_ms"], round(500.0 - 556.2, 3)),
        ("Pi behind ms", s["pi_behind_ms"], 1946),
        ("Pi behind %% of wall", s["pi_behind_pct_of_wall"], 13.9),
        ("Pi slow %% of chunks", s["pi_slow_pct"], 3.0),
        ("brain - Pi s", s["brain_minus_pi_s"], round(10.3 - 14.0, 3)),
    ]
    rows = chunk_rows(record)
    checks += [
        ("csv rows", len(rows), 90),
        ("csv send_lag_ms", rows[0]["send_lag_ms"], 2.0),
        ("csv cum_audio_s (last)", rows[-1]["cum_audio_s"], 9.0),
        ("csv brain_to_driver_ms", rows[0]["brain_to_driver_ms"], 3.0),
    ]
    # task 28 E.2's two additions, both offline
    checks += overlap_self_check(out_dir)
    checks += busy_probe_self_check()
    failures = 0
    print(f"# bench/28/gx10-1/partE2/speak_trace28.py --self-check  {iso()}")
    print("# a synthetic run whose numbers are known, through the same summariser")
    print("# and the same per-chunk CSV join the real runs use. Nothing is dialled.")
    print("# plus E.2's two additions: the overlap classifier over a log and a ledger")
    print("# written here, and --busy-count over a stub that connects to nothing.")
    print()
    for name, got, want in checks:
        ok = got == want
        failures += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'}  {name:36s} got {got!r:>14}  want {want!r}")
    write_run(record, out_dir)
    print()
    print(f"  wrote {out_dir}/run.json and {out_dir}/chunks.csv")
    print(f"  every path written above is under {DEFAULT_OUT}")
    print()
    print(f"# {len(checks) - failures} of {len(checks)} checks passed")
    return 1 if failures else 0


# ------------------------------------------------------------------- main


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cell", choices=CELLS, help="which of the four cells")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--start-run", type=int, default=1, help="number the first run this")
    parser.add_argument("--text-file", default=DEFAULT_TEXT)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--via", choices=("tts", "run"), default="tts")
    parser.add_argument("--cut", choices=("clause", "whole"), default="clause",
                        help="clause: the gateway's own cut, one tts request per clause")
    parser.add_argument("--url", default=DEFAULT_VOICE_URL)
    parser.add_argument("--robot-url", default=DEFAULT_ROBOT_URL)
    parser.add_argument("--health-url", default=DEFAULT_HEALTH_URL)
    parser.add_argument("--session", default=DEFAULT_SESSION)
    parser.add_argument("--env-file", default=DEFAULT_ENV_FILE)
    parser.add_argument("--store", default=DEFAULT_STORE)
    parser.add_argument("--gap", type=float, default=10.0, help="seconds between runs")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--recv-timeout", type=float, default=120.0)
    parser.add_argument("--row-wait", type=float, default=30.0,
                        help="how long to wait for the ledger rows to land")
    parser.add_argument("--run-drain", type=float, default=5.0,
                        help="--via run: seconds to wait after the terminal for the audio")
    parser.add_argument("--run-session", default="reachy")
    parser.add_argument("--run-prompt", default=RUN_PROMPT)
    busy = parser.add_mutually_exclusive_group()
    busy.add_argument("--busy", dest="busy", action="store_true", default=None)
    busy.add_argument("--no-busy", dest="busy", action="store_false")
    parser.add_argument("--busy-count", type=int, default=1,
                        help="how many text turns to leave decoding on busy-probe-1 .. -N; "
                             "0 is exactly --no-busy. Only a -busy cell or --busy starts any")
    parser.add_argument("--busy-session", default=DEFAULT_BUSY_SESSION,
                        help="the BASE name; the probes run on <base>-1 .. <base>-N")
    parser.add_argument("--busy-prompt", default=BUSY_PROMPT)
    parser.add_argument("--busy-wait", type=float, default=60.0,
                        help="how long to wait for the busy probe's first delta")
    parser.add_argument("--busy-warmup", type=float, default=3.0,
                        help="seconds of decode before the trace starts")
    parser.add_argument("--ssh", default=DEFAULT_SSH)
    parser.add_argument("--unit", default="reachy-mini-daemon.service")
    parser.add_argument("--pi-pad", type=float, default=30.0)
    parser.add_argument("--brain-log", default=DEFAULT_BRAIN_LOG,
                        help="the brain log the overlap column reads (read-only tail, never "
                             "written)")
    parser.add_argument("--log-tail-bytes", type=int, default=DEFAULT_LOG_TAIL_BYTES)
    parser.add_argument("--spoken-session", default=DEFAULT_SPOKEN_SESSION,
                        help="the only session whose runs are spoken, and so the only session "
                             "an overlap can come from")
    pi = parser.add_mutually_exclusive_group()
    pi.add_argument("--pi", dest="pi", action="store_true", default=True)
    pi.add_argument("--no-pi", dest="pi", action="store_false")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--self-check", action="store_true",
                        help="check the summariser and the CSV join against known numbers")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_check:
        return self_check(pathlib.Path(args.out) / "self-check" / "1")
    if not args.cell:
        raise SystemExit("--cell is required (or --self-check)")
    if args.busy_count < 0:
        raise SystemExit("--busy-count cannot be negative")
    if args.busy is None:
        args.busy = args.cell.endswith("-busy")
    if not args.busy:
        # --no-busy, or an -idle cell: no probes at all
        args.busy_count = 0
    elif args.busy_count == 0:
        # --busy-count 0 IS --no-busy
        args.busy = False
    text = pathlib.Path(args.text_file).expanduser().read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"no text in {args.text_file}")
    env_file = pathlib.Path(args.env_file).expanduser()
    arm = read_arm(env_file)
    clauses = cut_clauses(text, load_env_file(env_file)) if args.cut == "clause" else [text]
    # Task 19 used `<out>/<cell>`. E.2's three cells are 0, 1 and 2 probes and
    # TWO of them are the same cell (`remote-busy`), so the probe count is part
    # of the directory or the second busy cell would overwrite the first.
    out_root = pathlib.Path(args.out) / f"{args.cell}-probes{args.busy_count}"

    print(f"# bench/28/gx10-1/partE2/speak_trace28.py  cell {args.cell}  {iso()}")
    print(f"  text:      {args.text_file}  {len(text)} chars, {len(text.split())} words, "
          f"~{len(text) / CHARS_PER_AUDIO_SECOND:.1f} s at {CHARS_PER_AUDIO_SECOND} chars/s")
    print(f"  clauses:   {len(clauses)} ({args.cut})")
    for i, clause in enumerate(clauses):
        print(f"    {i}: {len(clause):3d} chars  {clause}")
    print(f"  arm:       {arm['arm']}  tts={arm['BRAIN_VOICE_TTS_URL'] or '(unset)'}")
    print(f"  trace knob:BRAIN_TTS_TRACE={arm['BRAIN_TTS_TRACE'] or '(unset)'}")
    print(f"  via:       {args.via}  ({'the fixed text down the play-only tts path'
                                       if args.via == 'tts'
                                       else 'a /robot turn, the Pi speaks'})")
    sessions = [busy_session_name(args.busy_session, i) for i in range(1, args.busy_count + 1)]
    print(f"  busy:      {args.busy}  count {args.busy_count}  "
          f"({', '.join(sessions) or 'no probes: the engine is idle'})")
    print("             the probes are /robot TEXT turns and are never spoken")
    print(f"  overlap:   {args.brain_log} (read-only), spoken session {args.spoken_session}")
    print(f"  pi:        {'journal read over ssh ' + args.ssh if args.pi else 'not read'}")
    print(f"  out:       {out_root}")
    print(f"  text in:   {args.text_file} (read only; nothing is written under bench/19/)")
    token = read_token(env_file)
    robot_token = read_token(env_file, ROBOT_TOKEN_KEYS)
    print(f"  auth:      voice {'Bearer header (token found)' if token else 'none'}"
          f"   /robot {'Bearer header (token found)' if robot_token else 'none'}"
          "   (no token value is ever printed or written)")
    if args.dry_run:
        print("  --dry-run: nothing was connected, submitted, read or written")
        return 0

    records = []
    for offset in range(args.runs):
        index = args.start_run + offset
        print(f"\n== run {index} of {args.start_run + args.runs - 1}  {iso()}")
        record = asyncio.run(one_run(args, index, text, clauses, out_root / str(index)))
        records.append(record)
        if offset + 1 < args.runs:
            time.sleep(args.gap)
    summary = cell_summary(args, records)
    print_cell_summary(summary)
    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"\n# done: {len(records)} run(s) under {out_root}, "
          f"{summary['clean_runs']} clean")
    print(f"# wrote {out_root / 'summary.json'}")
    print("# Statistics are over clean runs only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
