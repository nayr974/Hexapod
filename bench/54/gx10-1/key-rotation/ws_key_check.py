"""Task 54, gx10-1: the post-rotation STT websocket check.

Stands in for Ryan's first voice turn after the key rotation of 2026-09-20,
so it uses the gateway's own client, not a hand-rolled websocket call:

    brain.gateway_voice.config.VoiceConfig.from_env(<brain.env>)
    brain.gateway_voice.stt.NemoSpeechWsEngine(...)   # as app.py:1854 builds it
    await engine.open()                              # the dial the robot makes

Three arms, ONE open each, no audio ever pushed (this is a live speech
engine): the NEW key, the OLD key, and no key at all. The second is the one
with the evidence in it -- a handshake that succeeds proves the key works,
only a refusal on the old key proves the server is checking.

KEYS: read from disk, never printed. Identified by sha256(key)[:8] only, and
both fingerprints are asserted before any dial so a mix-up cannot silently
invert the test. Every string that leaves this file goes through `scrub()`,
which replaces either key value with a fingerprint tag; the harness carries
no key of its own.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import pathlib
import sys
import time

sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")

from brain.gateway_voice.config import VoiceConfig  # noqa: E402
from brain.gateway_voice.stt import NemoSpeechWsEngine  # noqa: E402

CFG = pathlib.Path("/home/ryan/.config/hexapod")
NEW_KEY_FILE = CFG / "stt-api-key.new"
OLD_ENV_FILE = CFG / "brain.env.pre-rotate"
LIVE_ENV_FILE = CFG / "brain.env"
STT_URL = "ws://192.168.200.2:18801/v1/realtime"

FP_NEW_EXPECTED = "87381fa3"
FP_OLD_EXPECTED = "d01fb8d4"

#: How long to watch the socket after a successful handshake before closing
#: it. A handshake that succeeds and is then closed by the server is a
#: different finding from one that stays open, and it costs one sleep.
WATCH_S = 1.5


def fp(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:8]


def parse_env(path: pathlib.Path) -> dict[str, str]:
    """Parse a KEY=VALUE env file in python. Never sourced, never echoed."""
    out: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        if name.startswith("export "):
            name = name[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[name] = value
    return out


SECRETS: dict[str, str] = {}


def scrub(text: str) -> str:
    for value, tag in SECRETS.items():
        if value and value in text:
            text = text.replace(value, f"<REDACTED key {tag}>")
    return text


def describe_failure(exc: BaseException) -> dict[str, object]:
    """Everything the refusal tells us, with the HTTP status first."""
    out: dict[str, object] = {
        "exception_type": type(exc).__name__,
        "exception": scrub(str(exc)),
    }
    cause = exc.__cause__ or exc.__context__
    if cause is not None:
        out["cause_type"] = type(cause).__name__
        out["cause"] = scrub(str(cause))
    probe = cause if cause is not None else exc
    response = getattr(probe, "response", None)
    if response is not None:
        out["http_status"] = getattr(response, "status_code", None)
        out["http_reason"] = scrub(str(getattr(response, "reason_phrase", "")))
        body = getattr(response, "body", None)
        if body:
            out["http_body"] = scrub(bytes(body).decode("utf-8", "replace"))[:512]
        headers = getattr(response, "headers", None)
        if headers is not None:
            out["http_headers"] = {
                k: scrub(str(v)) for k, v in headers.raw_items()
            }
    for attr in ("code", "reason", "rcvd", "sent"):
        if hasattr(probe, attr):
            out[f"close_{attr}"] = scrub(str(getattr(probe, attr)))
    return out


async def arm(name: str, base: VoiceConfig, key: str, key_fp: str) -> dict[str, object]:
    voice = VoiceConfig(**{**base.__dict__, "stt_key": key, "stt_url": STT_URL})
    engine = NemoSpeechWsEngine(
        url=voice.stt_url,
        language=voice.stt_language,
        punctuation=voice.stt_punctuation,
        connect_timeout=voice.stt_connect_timeout,
        api_key=voice.stt_key,
        diarization=voice.stt_diarization,
    )
    url, headers = engine.authorized()
    row: dict[str, object] = {
        "arm": name,
        "key_fingerprint": key_fp,
        "url": url,
        "auth_header_sent": "Authorization" in headers,
        "diarization_asked": engine.diarization,
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    t0 = time.monotonic()
    try:
        stream = await engine.open()
    except Exception as exc:  # noqa: BLE001 - the refusal is the measurement
        row["wall_s"] = round(time.monotonic() - t0, 4)
        row["handshake"] = False
        row.update(describe_failure(exc))
        await engine.aclose()
        return row
    row["wall_s"] = round(time.monotonic() - t0, 4)
    row["handshake"] = True
    events: list[str] = []

    async def note(ev) -> None:  # the gateway's own callback shape
        events.append(f"{ev.kind}:{len(ev.text)}ch")

    stream.on_event = note
    await asyncio.sleep(WATCH_S)
    ws = stream._ws  # noqa: SLF001 - bench: the socket the gateway just opened
    row["after_%.1fs" % WATCH_S] = {
        "ws_state": getattr(getattr(ws, "state", None), "name", str(getattr(ws, "state", None))),
        "close_code": getattr(ws, "close_code", None),
        "close_reason": scrub(str(getattr(ws, "close_reason", "") or "")),
        "stream_error": scrub(str(stream.error)) if stream.error else None,
        "diarization": stream.diarization,
        "diarization_reason": scrub(stream.diarization_reason),
        "events": events,
    }
    await stream.aclose()
    await engine.aclose()
    return row


async def main() -> int:
    new_key = NEW_KEY_FILE.read_bytes().decode()
    if new_key != new_key.strip():
        print("REFUSED: the new key file has surrounding whitespace", file=sys.stderr)
        return 2
    old_key = parse_env(OLD_ENV_FILE).get("BRAIN_VOICE_STT_KEY", "")
    live_env = parse_env(LIVE_ENV_FILE)
    live_key = live_env.get("BRAIN_VOICE_STT_KEY", "")

    fp_new, fp_old, fp_live = fp(new_key), fp(old_key), fp(live_key)
    SECRETS[new_key] = fp_new
    if old_key:
        SECRETS[old_key] = fp_old

    checks = {
        "new_key_file_bytes": len(new_key.encode()),
        "new_key_fingerprint": fp_new,
        "new_key_fingerprint_ok": fp_new == FP_NEW_EXPECTED,
        "old_key_fingerprint": fp_old,
        "old_key_fingerprint_ok": fp_old == FP_OLD_EXPECTED,
        "old_key_bytes": len(old_key.encode()),
        "live_brain_env_fingerprint": fp_live,
        "live_matches_new": fp_live == fp_new,
        "keys_differ": new_key != old_key,
    }
    print(json.dumps({"preflight": checks}, indent=2))
    if not (checks["new_key_fingerprint_ok"] and checks["old_key_fingerprint_ok"]):
        print("REFUSED: fingerprint mismatch, not dialling", file=sys.stderr)
        return 2
    if not checks["keys_differ"]:
        print("REFUSED: old and new key are the same value", file=sys.stderr)
        return 2

    base = VoiceConfig.from_env(live_env)
    rows = []
    rows.append(await arm("new_key", base, new_key, fp_new))
    rows.append(await arm("old_key", base, old_key, fp_old))
    rows.append(await arm("no_key", base, "", "none"))

    out = {
        "task": "54 gx10-1 post-rotation STT websocket check",
        "host": "gx10-1",
        "entry_point": "brain.gateway_voice.stt.NemoSpeechWsEngine.open() "
                       "(built as brain/src/brain/app.py:1854 builds it)",
        "stt_url": STT_URL,
        "preflight": checks,
        "rows": rows,
        "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    text = scrub(json.dumps(out, indent=2, default=str))
    for value in SECRETS:
        assert value not in text, "a key reached the output"
    print(text)
    pathlib.Path(
        "/home/ryan/Repos/Hexapod/bench/54/gx10-1/key-rotation/ws_key_check.json"
    ).write_text(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
