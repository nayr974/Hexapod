#!/usr/bin/env python3
"""bench/22/check_engine.py -- task 22 Part D, the `gx10-1` half of the cutover.

Part D keys the three engines on `gx10-2` one at a time. This box's job is the
other half of each step: show that the brain still reaches the engine *with*
its key, and that a caller *without* the key is refused. This script is the
whole of that half, one subcommand per engine, plus a `pre` that takes the
keyless half of the record BEFORE the engines are keyed so the before/after
pair exists.

    uv run python bench/22/check_engine.py pre        # run first, engines keyless
    uv run python bench/22/check_engine.py tier-b     # after gx10-2 keys Tier B
    uv run python bench/22/check_engine.py tts        # after gx10-2 keys TTS
    uv run python bench/22/check_engine.py stt        # after gx10-2 keys STT

Each writes `bench/22/1x-<name>-gx10-1.txt` and prints the same lines.

WHAT EACH SUBCOMMAND DOES

  `pre`     the keyless probes of all three engines, and nothing else. No turn,
            no harness, no restart. Expect 200 / open on every one, because
            nothing is keyed yet; that is the "before" of the pair.

  `tier-b`  (a) provokes ONE Tier B call from the brain and reads the row it
                wrote, then (b) a keyless probe of Tier B and (c) a keyed one.
  `tts`     (a) one spoken harness reply through the brain's own speak path and
                its `tts_trace` row, then (b) keyless and (c) keyed probes.
  `stt`     (a) one harness turn that is transcribed, its STT session-open line
                and its transcript, then (b) a keyless websocket connect and
                (c) two keyed ones -- header only, and query parameter only --
                which is the observation Part A said only the window can make.

HOW TIER B IS PROVOKED, AND WHY THIS TRIGGER

  The floor classifier is the obvious candidate and it is the wrong one: it
  runs only inside a turn's gates, needs a present `room` row for its
  `n_present`, and its call carries `tags={"kind": "floor-classify"}` with no
  `consumer` at all (`brain/src/brain/turn/gates.py:1473`).

  `mind.intent` is the reliable one. `mind_residents` is a 10 s job
  (`mind_loop/loop.py:88`, `TICK_S = 10`). Every spin it tails `turns` for rows
  with `role='user'` and `source in ('voice','web')` above its cursor
  (`mind_loop/residents.py:158-205`), and up to three unseen utterances per
  spin become one Tier B `complete_json` each, tagged
  `{"consumer": "mind.intent"}` (`residents.py:309`). A `chat.send` on `/robot`
  is submitted with `via="voice"` (`brain/body/server.py:272`), so it lands as
  exactly such a row. So: one `/robot` text turn on the probe session, a
  sentence stating an intention and over `INTENT_MIN_CHARS` (12) so
  `extractable()` accepts it, and the next spin makes the call. Observed on
  this box before the cutover: turns at 18:54Z, `mind.intent` rows at 18:56Z.

  The fallback is in the script anyway: if no Tier B row appears within
  `--wait` seconds of the turn, it keeps polling for the next NATURAL Tier B
  row (`mind.preoccupation` fires on its own every 30 minutes) up to
  `--max-wait`, and records which of the two it got.

SECRETS

  The three keys are read in-process out of `~/.config/hexapod/brain.env` and
  never leave it: no key is ever printed, written to the output file, put in a
  URL that is printed, or passed on a command line where `ps` could read it
  (which is why the probes are `urllib.request` in this process rather than
  `curl` with an `-H` argument). Every output line is checked against every
  secret value before it is printed or written, and a hit is a hard failure.

WHAT IT NEVER DOES

  Starts, stops or restarts nothing here and touches nothing at all on
  `gx10-2` beyond the requests above -- the same requests the brain makes. It
  sends no turn on the robot's own session `reachy`; the probe session is
  `t22-probe`, which the Pi is not on, so the robot neither hears nor speaks
  any of this.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
BENCH19B = REPO / "bench" / "19" / "partB"
BENCH10 = REPO / "bench" / "10"
for extra in (str(BENCH19B), str(BENCH10)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

SCHEMA = "bench22-check-engine/1"

DEFAULT_ENV_FILE = "~/.config/hexapod/brain.env"
DEFAULT_STORE = "~/.local/share/hexapod/hexapod.db"
DEFAULT_SESSION = "t22-probe"
ROBOT_URL = "ws://127.0.0.1:18792/robot"

#: The engines, as `brain.env` names them. Read from the env file at run time;
#: these are the fallbacks and the values task 19 left in place.
TIER_B_URL = "http://10.0.0.46:8004"
TTS_URL = "http://10.0.0.46:8013"
STT_URL = "ws://10.0.0.46:18801/v1/realtime"

#: The turn that makes `residents.extract_intents` fire: an utterance that
#: states an intention, over `INTENT_MIN_CHARS` and not a backchannel.
PROBE_TEXT = (
    "I am going to check the speech box keys after dinner and then "
    "write the results file."
)

#: `mind_residents` is a 10 s job; three spins is the honest budget for one
#: utterance to be mined and extracted.
DEFAULT_WAIT_S = 60.0
#: `mind.preoccupation` fires every 30 minutes on its own, so three minutes is
#: not a guarantee -- it is the brief's cap, and a miss is recorded as a miss.
DEFAULT_MAX_WAIT_S = 180.0


# --------------------------------------------------------------------------
# time
# --------------------------------------------------------------------------


def now_utc() -> datetime:
    return datetime.now(UTC)


def iso_z(when: datetime | None = None) -> str:
    """The store's shape: UTC ISO 8601 with milliseconds and a `Z`."""
    when = when or now_utc()
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z"


# --------------------------------------------------------------------------
# the env file, and the secrets that must never be printed
# --------------------------------------------------------------------------


def load_env_file(path: pathlib.Path) -> dict[str, str]:
    """`KEY=value`, `#` comments, no interpolation -- systemd's shape.

    Restated rather than imported, exactly as `bench/10/mic_feed.py` and
    `bench/19/partB/speak_trace.py` restate it, so this stays stdlib.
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


#: Anything whose NAME says it is a secret. Deliberately wider than the three
#: keys: the redaction check is cheap and a missed token is not.
SECRET_NAME_PARTS = ("KEY", "TOKEN", "SECRET", "PASSWORD")


def secret_values(env: dict[str, str]) -> list[str]:
    out: list[str] = []
    for name, value in env.items():
        if not value or len(value) < 8:
            continue
        if any(part in name.upper() for part in SECRET_NAME_PARTS):
            out.append(value)
    # the process environment too, in case a key was exported rather than filed
    for name, value in os.environ.items():
        if value and len(value) >= 8 and any(p in name.upper() for p in SECRET_NAME_PARTS):
            out.append(value)
    return sorted(set(out))


class SecretLeak(RuntimeError):
    """A line that would have carried a key. The script dies rather than print."""


class Recorder:
    """Every line, timestamped, checked against every secret, then kept.

    The check is the brief's "assert in the script that no output line contains
    a value", and it runs before the line reaches stdout, not only before the
    file is written -- a leak to the terminal is a leak.
    """

    def __init__(self, secrets: list[str]) -> None:
        self.secrets = [s for s in secrets if s]
        self.lines: list[str] = []

    def check(self, text: str) -> None:
        for secret in self.secrets:
            if secret in text:
                raise SecretLeak(
                    "a line was about to carry a key value; refusing to print "
                    "or write it. This is a bug in check_engine.py."
                )

    def say(self, text: str = "") -> None:
        """One record line, with the time it was taken."""
        stamp = iso_z()
        line = f"{stamp} {text}" if text else ""
        self.check(line)
        self.lines.append(line)
        print(line, flush=True)

    def bare(self, text: str = "") -> None:
        """A line with no stamp: headings and blanks."""
        self.check(text)
        self.lines.append(text)
        print(text, flush=True)

    def write(self, path: pathlib.Path) -> None:
        """Write the record, and NEVER over one that is already there.

        The four names this script writes are the brief's, and by the time it
        existed some of them had already been written by hand during the live
        cutover. A run that silently replaced one of those would destroy the
        only record of a restart. So an existing target gets a numbered
        sibling instead, and the path is printed either way.
        """
        body = "\n".join(self.lines) + "\n"
        self.check(body)
        path.parent.mkdir(parents=True, exist_ok=True)
        target = path
        n = 2
        while target.exists():
            target = path.with_name(f"{path.stem}.{n}{path.suffix}")
            n += 1
        if target != path:
            print(f"\n# {path.name} already exists and was left alone")
        target.write_text(body, encoding="utf-8")
        print(f"# written: {target}")


# --------------------------------------------------------------------------
# probes
# --------------------------------------------------------------------------


def head(text: str, limit: int = 200) -> str:
    """One line of a body, collapsed, capped. Never a key: bodies are theirs."""
    flat = " ".join(str(text).split())
    return flat[:limit] + ("..." if len(flat) > limit else "")


def http_probe(
    method: str,
    url: str,
    *,
    key: str = "",
    body: dict | None = None,
    timeout: float = 60.0,
    body_head: bool = True,
    read_bytes: int = 4096,
) -> dict:
    """One request, and what came back. The key rides in a header, never argv.

    Returns `status`, `reason`, `content_type`, `bytes_read`, `head` and `ms`.
    `head` is omitted for a body that is audio.
    """
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if key:
        request.add_header("Authorization", f"Bearer {key}")
    out: dict = {"url": url, "method": method}
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(read_bytes)
            out.update(
                status=response.status,
                reason=response.reason,
                content_type=response.headers.get("Content-Type", ""),
                bytes_read=len(raw),
            )
            if body_head:
                out["head"] = head(raw.decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raw = b""
        with contextlib.suppress(Exception):
            raw = exc.read(read_bytes)
        out.update(
            status=exc.code,
            reason=exc.reason,
            content_type=exc.headers.get("Content-Type", "") if exc.headers else "",
            bytes_read=len(raw),
            head=head(raw.decode("utf-8", "replace")),
        )
    except Exception as exc:  # noqa: BLE001 - a dead engine is a result
        out.update(status=None, reason=f"{type(exc).__name__}: {exc}")
    out["ms"] = round((time.monotonic() - t0) * 1000.0, 1)
    return out


def say_http(rec: Recorder, label: str, probe: dict) -> None:
    bits = [f"{label}: {probe['method']} {probe['url']}"]
    bits.append(f"status={probe.get('status')}")
    if probe.get("reason"):
        bits.append(f"reason={probe['reason']!r}")
    if probe.get("content_type"):
        bits.append(f"type={probe['content_type']}")
    if probe.get("bytes_read") is not None:
        bits.append(f"bytes={probe.get('bytes_read')}")
    bits.append(f"{probe['ms']} ms")
    rec.say(" ".join(bits))
    if probe.get("head"):
        rec.say(f"{label}: body head: {probe['head']}")


async def ws_probe(
    url: str,
    *,
    key: str = "",
    carrier: str = "none",
    timeout: float = 10.0,
) -> dict:
    """One websocket upgrade. `carrier` is `none`, `header`, `query` or `both`.

    The keyed URL is built here and never returned; the record carries only the
    base URL and the carrier's name.
    """
    from urllib.parse import quote

    from websockets.asyncio.client import connect

    target = url
    headers: dict[str, str] = {}
    if key and carrier in ("query", "both"):
        joiner = "&" if "?" in url else "?"
        target = f"{url}{joiner}api_key={quote(key, safe='')}"
    if key and carrier in ("header", "both"):
        headers["Authorization"] = f"Bearer {key}"

    out: dict = {"url": url, "carrier": carrier}
    t0 = time.monotonic()
    try:
        ws = await asyncio.wait_for(
            connect(target, additional_headers=headers or None, max_size=None),
            timeout=timeout,
        )
    except TimeoutError:
        out.update(opened=False, how="timeout at the upgrade")
    except Exception as exc:  # noqa: BLE001 - the refusal IS the measurement
        status = None
        response = getattr(exc, "response", None)
        if response is not None:
            status = getattr(response, "status_code", None)
        if status is None:
            status = getattr(exc, "status_code", None)
        out.update(
            opened=False,
            how=(
                f"HTTP {status} at the upgrade"
                if status is not None
                else f"{type(exc).__name__}: {exc}"
            ),
            http_status=status,
            exc_type=type(exc).__name__,
        )
    else:
        # Opened. Say the one frame the brain says, and see whether the server
        # keeps the socket or closes it -- an engine that authenticates after
        # the upgrade would close here instead of refusing above.
        try:
            await ws.send(
                json.dumps(
                    {
                        "type": "session.update",
                        "session": {
                            "sample_rate": 16000,
                            "automatic_punctuation": True,
                            "word_timestamps": False,
                        },
                    }
                )
            )
            reply = None
            with contextlib.suppress(TimeoutError):
                message = await asyncio.wait_for(ws.recv(), 2.0)
                if isinstance(message, str):
                    reply = head(message, 120)
            out.update(opened=True, how="upgrade accepted", first_frame=reply)
        except Exception as exc:  # noqa: BLE001
            out.update(
                opened=True,
                how=f"upgraded then closed: {type(exc).__name__}: {exc}",
                close_code=getattr(exc, "code", None),
            )
        finally:
            with contextlib.suppress(Exception):
                await ws.close()
    out["ms"] = round((time.monotonic() - t0) * 1000.0, 1)
    return out


def say_ws(rec: Recorder, label: str, probe: dict) -> None:
    rec.say(
        f"{label}: ws {probe['url']} key-carrier={probe['carrier']} "
        f"opened={probe.get('opened')} how={probe.get('how')} {probe['ms']} ms"
    )
    if probe.get("first_frame"):
        rec.say(f"{label}: first frame: {probe['first_frame']}")


# --------------------------------------------------------------------------
# the store
# --------------------------------------------------------------------------


def store_ro(path: pathlib.Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def tier_b_rows(conn: sqlite3.Connection, since: str) -> list[dict]:
    """Every `model_gateway` row after `since` whose tier is B, oldest first."""
    out: list[dict] = []
    for row in conn.execute(
        "select id, ts, json from ledger where source='model_gateway' and ts > ? "
        "order by id asc",
        (since,),
    ):
        try:
            payload = json.loads(row["json"])
        except Exception:  # noqa: BLE001
            continue
        if isinstance(payload, str):
            with contextlib.suppress(Exception):
                payload = json.loads(payload)
        if not isinstance(payload, dict) or str(payload.get("tier", "")).lower() != "b":
            continue
        tags = payload.get("tags") or {}
        out.append(
            {
                "id": row["id"],
                "ts": row["ts"],
                "consumer": tags.get("consumer") or tags.get("kind") or "(untagged)",
                "method": payload.get("method"),
                "error": payload.get("error"),
                "error_message": payload.get("error_message"),
                "finish_reason": payload.get("finish_reason"),
                "ttft_ms": payload.get("ttft_ms"),
                "total_ms": payload.get("total_ms"),
                "completion_tokens": payload.get("completion_tokens"),
            }
        )
    return out


def tts_trace_rows(conn: sqlite3.Connection, since: str) -> list[dict]:
    out: list[dict] = []
    for row in conn.execute(
        "select id, ts, json from ledger where source='gateway' and ts > ? order by id asc",
        (since,),
    ):
        try:
            payload = json.loads(row["json"])
        except Exception:  # noqa: BLE001
            continue
        if isinstance(payload, str):
            with contextlib.suppress(Exception):
                payload = json.loads(payload)
        if not isinstance(payload, dict) or payload.get("event") != "tts_trace":
            continue
        totals = payload.get("totals") or {}
        out.append(
            {
                "id": row["id"],
                "ts": row["ts"],
                "session_id": payload.get("session_id"),
                "run_id": payload.get("run_id"),
                "reason": payload.get("reason"),
                "clauses": totals.get("clauses"),
                "chunks": totals.get("chunks"),
                "bytes": totals.get("bytes"),
                "audio_seconds": totals.get("audio_seconds"),
                "t_engine_first_byte_ms": totals.get("t_engine_first_byte_ms"),
            }
        )
    return out


def probe_turns(conn: sqlite3.Connection, since: str, session: str) -> list[dict]:
    return [
        {
            "id": row["id"],
            "ts": row["ts"],
            "role": row["role"],
            "source": row["source"],
            "run_id": row["run_id"],
            "text": head(row["text"] or "", 160),
        }
        for row in conn.execute(
            "select id, ts, role, source, run_id, text from turns "
            "where ts > ? and session_id = ? order by id asc",
            (since, session),
        )
    ]


# --------------------------------------------------------------------------
# the journal
# --------------------------------------------------------------------------


#: Where `deploy/brain.service` sends both streams:
#: `StandardOutput=append:%h/.local/state/hexapod/log/brain.log`. The unit
#: appends rather than logging to the journal, so `journalctl --user -u
#: brain.service` is empty and this file is the only place the STT session line
#: exists. The box runs UTC, and the formatter's stamp is
#: `YYYY-MM-DD HH:MM:SS,mmm`, so a lexical compare against the cutoff works.
BRAIN_LOG = "~/.local/state/hexapod/log/brain.log"


def brain_log_grep(
    since: datetime, needle: str, *, path: str = BRAIN_LOG, unit: str = "brain.service"
) -> list[str]:
    """Brain log lines after `since` containing `needle`. Read-only, no sudo.

    Falls back to the journal if the log file is not there, so a box whose unit
    was changed back to journal logging still answers.
    """
    log_path = pathlib.Path(path).expanduser()
    cutoff = (since - timedelta(seconds=2)).astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")
    if log_path.exists():
        out: list[str] = []
        try:
            with log_path.open("r", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if needle not in line:
                        continue
                    if line[:19] >= cutoff:
                        out.append(line.rstrip())
        except OSError as exc:
            return [f"({log_path} could not be read: {exc})"]
        return out
    if shutil.which("journalctl") is None:
        return [f"({log_path} is not there and journalctl is not on PATH)"]
    try:
        proc = subprocess.run(
            ["journalctl", "--user", "-u", unit, "--since", f"{cutoff} UTC",
             "--no-pager", "-o", "cat"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        return [f"(journalctl failed: {type(exc).__name__}: {exc})"]
    return [line for line in proc.stdout.splitlines() if needle in line]


# --------------------------------------------------------------------------
# the probe turn
# --------------------------------------------------------------------------


async def one_robot_turn(
    rec: Recorder, *, session: str, text: str, token: str | None, wait_s: float
) -> dict:
    """One `chat.send` on `/robot`, awaited to its terminal. Never on `reachy`."""
    if session == "reachy":
        raise SystemExit("refusing to send a harness turn on the robot's session")
    import speak_trace  # noqa: PLC0415 - bench/19/partB, on sys.path above

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    turn = speak_trace.RobotTurn(ROBOT_URL, session, headers)
    rec.say(f"turn: chat.send on {ROBOT_URL} session={session} ({len(text)} chars)")
    await turn.start(text)
    got_delta = await turn.wait_first_delta(wait_s)
    done = await turn.wait_done(wait_s)
    record = {
        "run_id": turn.run_id,
        "first_delta": got_delta,
        "done": done,
        "state": turn.state,
        "reason": turn.reason,
        "deltas": turn.deltas,
        "chars": turn.chars,
    }
    rec.say(
        f"turn: run_id={turn.run_id} first_delta={got_delta} state={turn.state!r} "
        f"reason={turn.reason!r} deltas={turn.deltas} chars={turn.chars}"
    )
    with contextlib.suppress(Exception):
        await turn.close()
    return record


# --------------------------------------------------------------------------
# subcommands
# --------------------------------------------------------------------------


def header(rec: Recorder, args: argparse.Namespace, what: str) -> None:
    rec.bare(f"# task 22 Part D, gx10-1 half: {what}   {iso_z()}")
    rec.bare(f"# schema {SCHEMA}   host {os.uname().nodename}")
    rec.bare(f"# tier-b {args.tier_b_url}  tts {args.tts_url}  stt {args.stt_url}")
    rec.bare(
        "# keys present in brain.env: "
        + ", ".join(
            f"{name}={'yes' if args.keys.get(name) else 'NO'}"
            for name in ("BRAIN_TIER_B_KEY", "BRAIN_VOICE_TTS_KEY", "BRAIN_VOICE_STT_KEY")
        )
    )
    rec.bare("")


def keyless_tier_b(rec: Recorder, args: argparse.Namespace, label: str) -> dict:
    """Tier B without a key: `/health` (always open), `/v1/models`, one chat."""
    out = {
        "health": http_probe("GET", f"{args.tier_b_url}/health"),
        "models": http_probe("GET", f"{args.tier_b_url}/v1/models"),
        "chat": http_probe(
            "POST",
            f"{args.tier_b_url}/v1/chat/completions",
            body={
                "model": args.tier_b_model,
                "messages": [{"role": "user", "content": "hi"}],
                "max_tokens": 1,
                "temperature": 0.0,
            },
        ),
    }
    for name, probe in out.items():
        say_http(rec, f"{label} {name}", probe)
    return out


def keyless_tts(rec: Recorder, args: argparse.Namespace, label: str) -> dict:
    out = {
        "health": http_probe("GET", f"{args.tts_url}/health"),
        "speech": http_probe(
            "POST",
            f"{args.tts_url}/v1/audio/speech",
            body={
                "model": "tts-1",
                "input": "check",
                "voice": "ref_voice",
                "response_format": "pcm",
            },
            body_head=False,
            read_bytes=2048,
        ),
    }
    for name, probe in out.items():
        say_http(rec, f"{label} {name}", probe)
    return out


async def keyless_stt(rec: Recorder, args: argparse.Namespace, label: str) -> dict:
    health_url = args.stt_url.replace("ws://", "http://").split("/v1/")[0] + "/health"
    out = {"health": http_probe("GET", health_url)}
    say_http(rec, f"{label} health", out["health"])
    out["realtime"] = await ws_probe(args.stt_url, carrier="none")
    say_ws(rec, f"{label} realtime", out["realtime"])
    return out


def cmd_pre(args: argparse.Namespace, rec: Recorder) -> int:
    """The keyless half of the record, taken whenever it is taken.

    The brief expected every probe here to be a 200, because `pre` was meant to
    run before any engine was keyed. It records what it FINDS, not what it
    expected: an engine that already refuses is an engine `gx10-2` has already
    restarted with its key, and saying so is the whole point of the pair.
    """
    header(rec, args, "keyless probes of all three engines (the `pre` half of the pair)")
    rec.bare("## Tier B, keyless")
    tier_b = keyless_tier_b(rec, args, "pre tier-b keyless")
    rec.bare("")
    rec.bare("## TTS, keyless")
    tts = keyless_tts(rec, args, "pre tts keyless")
    rec.bare("")
    rec.bare("## STT, keyless")
    stt = asyncio.run(keyless_stt(rec, args, "pre stt keyless"))
    rec.bare("")
    rec.bare("## what the keyless probes say each engine is")
    verdicts = {
        "tier-b": ("keyed" if tier_b["models"].get("status") == 401 else "OPEN"),
        "tts": ("keyed" if tts["speech"].get("status") == 401 else "OPEN"),
        "stt": ("OPEN" if stt["realtime"].get("opened") else "keyed"),
    }
    for engine, verdict in verdicts.items():
        rec.say(f"pre verdict: {engine} is {verdict} to a keyless caller from gx10-1")
    rec.say(
        "pre: health is open on all three either way "
        f"(tier-b {tier_b['health'].get('status')}, tts {tts['health'].get('status')}, "
        f"stt {stt['health'].get('status')}), which is what task 19's readiness "
        "barriers need."
    )
    return 0


def cmd_tier_b(args: argparse.Namespace, rec: Recorder) -> int:
    header(rec, args, "Tier B keyed")
    since_dt = now_utc()
    since = iso_z(since_dt)
    conn = store_ro(args.store)

    rec.bare("## (a) the brain's own Tier B call")
    rec.say(f"ledger cutoff: rows after {since}")
    rec.say(
        "trigger: one /robot text turn on the probe session -> `mind_residents` "
        "(10 s job) mines it as a user utterance and extracts its intent on "
        "Tier B, tagged consumer=mind.intent"
    )
    asyncio.run(
        one_robot_turn(
            rec,
            session=args.session,
            text=args.text,
            token=args.robot_token,
            wait_s=args.turn_timeout,
        )
    )

    deadline = time.monotonic() + args.wait
    hard_deadline = time.monotonic() + args.max_wait
    rows: list[dict] = []
    provoked = False
    while time.monotonic() < hard_deadline:
        rows = tier_b_rows(conn, since)
        if rows:
            provoked = any(r["consumer"] == "mind.intent" for r in rows)
            break
        if time.monotonic() > deadline and not rows:
            rec.say(
                f"no Tier B row within {args.wait:.0f}s of the turn; now polling "
                f"for the next natural one up to {args.max_wait:.0f}s "
                "(mind.preoccupation fires every 30 min)"
            )
            deadline = hard_deadline
        time.sleep(args.poll_s)
    if not rows:
        rec.say(f"NO Tier B ledger row appeared within {args.max_wait:.0f}s. BLOCKED.")
    else:
        rec.say(f"{len(rows)} Tier B row(s) after the cutoff; the most recent last")
        for row in rows[-5:]:
            rec.say(
                f"tier-b row id={row['id']} ts={row['ts']} consumer={row['consumer']} "
                f"method={row['method']} error={row['error']!r} "
                f"error_message={head(str(row['error_message']), 120)!r} "
                f"finish={row['finish_reason']!r} ttft_ms={row['ttft_ms']} "
                f"total_ms={row['total_ms']} completion_tokens={row['completion_tokens']}"
            )
        last = rows[-1]
        rec.say(
            f"VERDICT (a): the brain reached Tier B with its key: "
            f"{'YES' if not last['error'] else 'NO -- error ' + str(last['error'])} "
            f"(trigger was {'the probe turn' if provoked else 'a natural call'})"
        )

    rec.bare("")
    rec.bare("## (b) keyless, from gx10-1 -- expect a refusal")
    keyless_tier_b(rec, args, "tier-b keyless")

    rec.bare("")
    rec.bare("## (c) keyed -- expect 200, status only")
    key = args.keys.get("BRAIN_TIER_B_KEY", "")
    if not key:
        rec.say("keyed: BRAIN_TIER_B_KEY is not in brain.env; cannot run (c)")
    else:
        for label, probe in (
            ("tier-b keyed models", http_probe("GET", f"{args.tier_b_url}/v1/models", key=key)),
            (
                "tier-b keyed chat",
                http_probe(
                    "POST",
                    f"{args.tier_b_url}/v1/chat/completions",
                    key=key,
                    body={
                        "model": args.tier_b_model,
                        "messages": [{"role": "user", "content": "hi"}],
                        "max_tokens": 1,
                        "temperature": 0.0,
                    },
                    body_head=False,
                ),
            ),
        ):
            rec.say(f"{label}: status={probe.get('status')} {probe['ms']} ms")
    conn.close()
    return 0


def cmd_tts(args: argparse.Namespace, rec: Recorder) -> int:
    header(rec, args, "TTS keyed")
    since_dt = now_utc()
    since = iso_z(since_dt)
    conn = store_ro(args.store)

    rec.bare("## (a) one spoken harness reply through the brain's own speak path")
    rec.say(f"ledger cutoff: rows after {since}")
    rec.say(
        "trigger: bench/19/partB/speak_trace.py --via tts --runs 1 on session "
        f"{args.session}. It opens its OWN voice socket with drive=0 and sends "
        "the fixed text as v1 `tts` requests, so the brain's TTS adapter calls "
        "the engine on every clause. The Pi is on `reachy` and is not on this "
        "session, so nothing is spoken in the room."
    )
    cmd = [
        sys.executable,
        str(BENCH19B / "speak_trace.py"),
        "--cell",
        args.cell,
        "--via",
        "tts",
        "--runs",
        "1",
        "--session",
        args.session,
        "--out",
        str(args.out_dir / "speak"),
    ]
    rec.say("run: " + " ".join(cmd[1:]))
    proc = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True, timeout=900)
    rec.say(f"speak_trace exit={proc.returncode}")
    for line in (proc.stdout or "").splitlines()[-25:]:
        rec.say(f"speak_trace | {line}")
    for line in (proc.stderr or "").splitlines()[-10:]:
        rec.say(f"speak_trace ! {line}")

    traces = tts_trace_rows(conn, since)
    if not traces:
        rec.say("NO tts_trace ledger row after the cutoff. BLOCKED.")
    else:
        for row in traces[-3:]:
            rec.say(
                f"tts_trace id={row['id']} ts={row['ts']} session={row['session_id']} "
                f"reason={row['reason']!r} clauses={row['clauses']} chunks={row['chunks']} "
                f"bytes={row['bytes']} audio_s={row['audio_seconds']} "
                f"engine_first_byte_ms={row['t_engine_first_byte_ms']}"
            )
        last = traces[-1]
        rec.say(
            f"VERDICT (a): audio through the keyed engine: "
            f"{'YES' if (last['chunks'] or 0) > 0 else 'NO -- chunks == 0'} "
            f"(chunks={last['chunks']})"
        )

    rec.bare("")
    rec.bare("## (b) keyless, from gx10-1 -- expect a refusal")
    keyless_tts(rec, args, "tts keyless")

    rec.bare("")
    rec.bare("## (c) keyed -- expect 200, status only")
    key = args.keys.get("BRAIN_VOICE_TTS_KEY", "")
    if not key:
        rec.say("keyed: BRAIN_VOICE_TTS_KEY is not in brain.env; cannot run (c)")
    else:
        probe = http_probe(
            "POST",
            f"{args.tts_url}/v1/audio/speech",
            key=key,
            body={
                "model": "tts-1",
                "input": "check",
                "voice": "ref_voice",
                "response_format": "pcm",
            },
            body_head=False,
            read_bytes=2048,
        )
        rec.say(
            f"tts keyed speech: status={probe.get('status')} "
            f"bytes_read={probe.get('bytes_read')} {probe['ms']} ms"
        )
    conn.close()
    return 0


def one_row_inputs(source: pathlib.Path, target: pathlib.Path) -> str:
    """The first data row of `bench/10/inputs.tsv`, with its header, alone.

    `mic_feed.resolve_inputs` refuses a file whose row count is not `--count`,
    so a one-row file plus `--count 1` is the whole of "use one input".
    """
    lines = source.read_text(encoding="utf-8").splitlines()
    comments = [ln for ln in lines if ln.startswith("#")]
    body = [ln for ln in lines if not ln.startswith("#")]
    if len(body) < 2:
        raise SystemExit(f"{source} has no data rows")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "\n".join(
            [
                "# task 22 Part D: ONE input, the first data row of "
                "bench/10/inputs.tsv, so the STT check is one turn not ten.",
                *comments,
                body[0],
                body[1],
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return body[1].split("\t")[1] if "\t" in body[1] else body[1]


def cmd_stt(args: argparse.Namespace, rec: Recorder) -> int:
    header(rec, args, "STT keyed")
    since_dt = now_utc()
    since = iso_z(since_dt)
    conn = store_ro(args.store)

    rec.bare("## (a) one harness turn that is transcribed")
    rec.say(f"ledger/turns cutoff: rows after {since}")
    inputs = args.out_dir / "stt-one-input.tsv"
    chosen = one_row_inputs(BENCH10 / "inputs.tsv", inputs)
    rec.say(f"inputs: one row ({chosen}) written to {inputs} from bench/10/inputs.tsv")
    rec.say(
        f"trigger: bench/10/mic_feed.py --count 1 --session {args.session} "
        "--drive-speak 0. `--drive` makes the gateway submit this socket's "
        "final (the deployed brain runs BRAIN_VOICE_DRIVE_TURNS=0), and "
        "`--drive-speak 0` means this socket is sent no audio. The Pi is on "
        "`reachy`, not on this session, so nothing is spoken in the room."
    )
    cmd = [
        sys.executable,
        str(BENCH10 / "mic_feed.py"),
        "--session",
        args.session,
        "--inputs",
        str(inputs),
        "--count",
        "1",
        "--drive-speak",
        "0",
        "--out",
        str(args.out_dir / "stt"),
        "--label",
        "t22",
    ]
    rec.say("run: " + " ".join(cmd[1:]))
    proc = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True, timeout=900)
    rec.say(f"mic_feed exit={proc.returncode}")
    for line in (proc.stdout or "").splitlines()[-25:]:
        rec.say(f"mic_feed | {line}")
    for line in (proc.stderr or "").splitlines()[-10:]:
        rec.say(f"mic_feed ! {line}")

    opens = brain_log_grep(since_dt, "STT session")
    if opens:
        for line in opens[-5:]:
            rec.say(f"brain log | {line}")
    else:
        rec.say("brain log: NO `voice: STT session N open on ...` line after the cutoff")

    turns = probe_turns(conn, since, args.session)
    if not turns:
        rec.say(f"NO turns on session {args.session} after the cutoff. BLOCKED.")
    else:
        for row in turns:
            rec.say(
                f"turn id={row['id']} ts={row['ts']} role={row['role']} "
                f"source={row['source']} run_id={row['run_id']} text={row['text']!r}"
            )
        user = [t for t in turns if t["role"] == "user"]
        rec.say(
            "VERDICT (a): a transcript reached the turns table: "
            f"{'YES' if user else 'NO -- no user turn'}"
        )

    rec.bare("")
    rec.bare("## (b) keyless websocket -- expect a refusal, and record HOW")
    asyncio.run(keyless_stt(rec, args, "stt keyless"))

    rec.bare("")
    rec.bare("## (c) keyed, each carrier alone -- which one does the server honour?")
    key = args.keys.get("BRAIN_VOICE_STT_KEY", "")
    if not key:
        rec.say("keyed: BRAIN_VOICE_STT_KEY is not in brain.env; cannot run (c)")
    else:

        async def carriers() -> dict[str, dict]:
            out = {}
            for carrier in ("header", "query", "both"):
                out[carrier] = await ws_probe(args.stt_url, key=key, carrier=carrier)
                await asyncio.sleep(0.5)
            return out

        results = asyncio.run(carriers())
        for carrier, probe in results.items():
            say_ws(rec, f"stt keyed {carrier}", probe)
        honoured = [c for c in ("header", "query") if results[c].get("opened")]
        rec.say(
            "VERDICT (c): the STT server honours "
            + (
                "BOTH the Authorization header and the ?api_key query parameter"
                if len(honoured) == 2
                else (f"the {honoured[0]} ONLY" if honoured else "NEITHER carrier")
            )
            + ". The brain sends both (gateway_voice/stt.py:authorized), so it "
            "is correct either way; this line is the observation Part A said "
            "only the window could make."
        )
    conn.close()
    return 0


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

OUT_NAMES = {
    "pre": "10-pre-keyless-gx10-1.txt",
    "tier-b": "11-tier-b-gx10-1.txt",
    "tts": "12-tts-gx10-1.txt",
    "stt": "13-stt-gx10-1.txt",
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="check_engine.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("command", choices=sorted(OUT_NAMES))
    parser.add_argument("--env-file", default=DEFAULT_ENV_FILE)
    parser.add_argument("--store", default=DEFAULT_STORE)
    parser.add_argument("--session", default=DEFAULT_SESSION)
    parser.add_argument("--text", default=PROBE_TEXT)
    parser.add_argument("--cell", default="remote-idle",
                        help="speak_trace's cell label; the arm is read from brain.env")
    parser.add_argument("--wait", type=float, default=DEFAULT_WAIT_S,
                        help="seconds to wait for the turn's own Tier B row")
    parser.add_argument("--max-wait", type=float, default=DEFAULT_MAX_WAIT_S,
                        help="seconds to keep polling for the next natural Tier B row")
    parser.add_argument("--poll-s", type=float, default=2.0)
    parser.add_argument("--turn-timeout", type=float, default=120.0)
    parser.add_argument("--out-dir", default=str(HERE))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    env_file = pathlib.Path(args.env_file).expanduser()
    env = load_env_file(env_file)
    rec = Recorder(secret_values(env))

    args.store = pathlib.Path(env.get("BRAIN_STORE_PATH") or DEFAULT_STORE).expanduser()
    args.out_dir = pathlib.Path(args.out_dir).expanduser()
    args.tier_b_url = (env.get("BRAIN_TIER_B_URL") or TIER_B_URL).rstrip("/")
    args.tts_url = (env.get("BRAIN_VOICE_TTS_URL") or TTS_URL).rstrip("/")
    args.stt_url = env.get("BRAIN_VOICE_STT_URL") or STT_URL
    args.tier_b_model = env.get("BRAIN_TIER_B_MODEL") or "tier-b"
    args.robot_token = env.get("BRAIN_TOKEN") or os.environ.get("BRAIN_TOKEN") or None
    args.keys = {
        name: env.get(name, "")
        for name in ("BRAIN_TIER_B_KEY", "BRAIN_VOICE_TTS_KEY", "BRAIN_VOICE_STT_KEY")
    }
    if args.session == "reachy":
        raise SystemExit("refusing to run on the robot's session")

    handlers = {"pre": cmd_pre, "tier-b": cmd_tier_b, "tts": cmd_tts, "stt": cmd_stt}
    try:
        code = handlers[args.command](args, rec)
    finally:
        rec.write(args.out_dir / OUT_NAMES[args.command])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
