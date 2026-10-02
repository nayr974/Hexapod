"""`POST /api/voice/clone`: the clip goes to the speech box, which owns the store.

TASK 119 PART D (2026-09-30). This route used to write `<id>.wav` and a
`voices.json` entry into `deploy/tts-qwen3-vc/` in the checkout of the box the
brain runs on, gx10-1. The live speech engine runs on gx10-2 and reads gx10-2's
own store, so an uploaded voice landed where it was never read (results 116
section 3 item 1). The route now:

1. checks what it can without the far side (the slug, the words, the size,
   RIFF/WAVE by its bytes), so a bad upload is refused here with the same
   statuses as before;
2. forwards the clip, base64 in JSON, to `POST <tts_url>/voices` with the key
   the brain already speaks with (`BRAIN_VOICE_TTS_URL`,
   `BRAIN_VOICE_TTS_KEY`, read from the RUNNING brain's config), where
   `deploy/tts-qwen3-vc/voice_store.py` validates it again and writes it;
3. returns gx10-2's answer. A refusal there is passed through with its status
   and detail; an engine that does not answer is a 503 naming the address.

Nothing is written on this box, and there is no fallback that would: a
fallback writing where nothing reads is the fault this replaced.

WHAT RESTART. gx10-2's server reads its voice table at startup, so a new voice
is spoken AT ONCE: upstream re-reads its voice table, measured on the box in
task 119 window 2 against a determinism control, so the route answers
`speakable_now: true` and asks for no restart. (This said the opposite until
2026-10-01, and `restart_required` below is kept for a route that ever answers
false again.) The console could not restart it anyway: that unit is not on this
box, and the unit routes refuse it (task 118). Whether the engine could take a
voice without a restart is task 119 Part A's question.

WHY THE MULTIPART PARSER IS HERE. FastAPI's `File`/`Form` (and Starlette's
`request.form()`) need `python-multipart`, which this workspace does not
depend on. Adding a dependency for one route would have changed
`brain/pyproject.toml` and `uv.lock`, and the next `uv run brain` -- which is
how `deploy/brain.service` starts the live brain -- would re-sync the
environment. The parser below is ~40 lines of stdlib against a body this
route already has to size-cap, so the cost of not adding the dependency is
smaller than the cost of adding it. Recorded as a difference.
"""

from __future__ import annotations

import base64
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Any

from .errors import ConsoleError

log = logging.getLogger("brain.console.voice")

#: The unit on gx10-2 that must restart before a new voice is spoken.
TTS_UNIT = "tts-qwen3-vc.service"
#: The speech server's route (`deploy/tts-qwen3-vc/run_server.py`, task 119 C).
VOICES_PATH = "/voices"
#: A 32 MiB clip is ~43 MiB of base64 over the link; generous, and bounded.
FORWARD_TIMEOUT_S = 60.0

#: An upload cap. The reference clip that every task 05/06 measurement cloned
#: from is 464,684 bytes of 24 kHz mono PCM (9.68 s); 32 MB is ~11 minutes of
#: the same and far more than a clone needs.
MAX_UPLOAD_BYTES = 32 * 1024 * 1024

#: A voice id: what a person typed, lowercased, with everything else collapsed.
_SLUG = re.compile(r"[^a-z0-9]+")
_NAME_PARAM = re.compile(rb'name="([^"]*)"')
_FILENAME_PARAM = re.compile(rb'filename="([^"]*)"')


class Part:
    """One decoded multipart field."""

    __slots__ = ("name", "filename", "content_type", "data")

    def __init__(self, name: str, filename: str | None, content_type: str | None, data: bytes):
        self.name = name
        self.filename = filename
        self.content_type = content_type
        self.data = data

    @property
    def text(self) -> str:
        return self.data.decode("utf-8", "replace").strip()


def parse_multipart(content_type: str | None, body: bytes) -> dict[str, Part]:
    """`multipart/form-data` into `{field name: Part}`. Last field of a name wins.

    Splitting is on `CRLF--<boundary>`, never on the bare boundary, so binary
    audio that happens to contain the token is not cut at it.
    """
    if not content_type or "multipart/form-data" not in content_type.lower():
        raise ConsoleError(
            415,
            "this route takes multipart/form-data",
            {"content_type": content_type},
        )
    boundary = None
    for chunk in content_type.split(";"):
        key, _, value = chunk.strip().partition("=")
        if key.strip().lower() == "boundary":
            boundary = value.strip().strip('"')
    if not boundary:
        raise ConsoleError(400, "the multipart body declares no boundary", None)
    marker = b"\r\n--" + boundary.encode("latin-1")
    segments = (b"\r\n" + body).split(marker)
    parts: dict[str, Part] = {}
    for segment in segments[1:]:
        if segment[:2] == b"--":  # the closing delimiter
            break
        stripped = segment[2:] if segment[:2] == b"\r\n" else segment
        head, sep, data = stripped.partition(b"\r\n\r\n")
        if not sep:
            continue
        name = _NAME_PARAM.search(head)
        if name is None:
            continue
        filename = _FILENAME_PARAM.search(head)
        ctype = None
        for line in head.split(b"\r\n"):
            if line.lower().startswith(b"content-type:"):
                ctype = line.partition(b":")[2].decode("latin-1").strip()
        parts[name.group(1).decode("utf-8", "replace")] = Part(
            name.group(1).decode("utf-8", "replace"),
            filename.group(1).decode("utf-8", "replace") if filename else None,
            ctype,
            data,
        )
    return parts


def voice_id(name: str) -> str:
    """A `voices.json` key from what a person typed. 422 when nothing survives."""
    slug = _SLUG.sub("_", (name or "").strip().lower()).strip("_")
    if not slug or len(slug) > 64:
        raise ConsoleError(
            422,
            "name must contain 1-64 characters that survive [a-z0-9_]",
            {"name": name, "id": slug},
        )
    return slug


def is_wav(data: bytes) -> bool:
    """RIFF/WAVE, checked on the bytes rather than on the filename."""
    return len(data) > 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"


Poster = Callable[[str, dict[str, str], dict[str, Any], float], Awaitable[tuple[int, Any]]]


async def http_post(url: str, headers: dict[str, str], payload: dict[str, Any],
                    timeout: float) -> tuple[int, Any]:
    """`(status, parsed JSON or None)`. Raises on a connection failure."""
    import httpx

    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(url, headers=headers, json=payload)
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, None


def tts_target(brain: Any) -> tuple[str | None, str]:
    """`(base url, key)` from the RUNNING brain's voice config; `(None, "")`
    when there is no brain or no configured TTS address."""
    voice = getattr(getattr(brain, "config", None), "voice", None)
    url = getattr(voice, "tts_url", None)
    key = getattr(voice, "tts_key", "") or ""
    return (str(url).rstrip("/") if url else None), str(key)


def check(name: str, ref_text: str, audio: bytes) -> tuple[str, str]:
    """What this side can refuse without the far side. `(id, ref_text)`."""
    identifier = voice_id(name)
    text = (ref_text or "").strip()
    if not text:
        raise ConsoleError(
            422,
            "ref_text is required: the speech box skips the speaker-embedding "
            "precompute for a voice that has none",
            {"name": identifier},
        )
    if not audio:
        raise ConsoleError(422, "audio is required", {"name": identifier})
    if len(audio) > MAX_UPLOAD_BYTES:
        raise ConsoleError(
            413,
            f"the clip is {len(audio)} bytes; the cap is {MAX_UPLOAD_BYTES}",
            {"bytes": len(audio), "max_bytes": MAX_UPLOAD_BYTES},
        )
    if not is_wav(audio):
        raise ConsoleError(
            415, "audio must be a RIFF/WAVE file", {"head": audio[:4].decode("latin-1", "replace")}
        )
    return identifier, text


async def forward(
    *,
    base_url: str | None,
    key: str,
    name: str,
    ref_text: str,
    audio: bytes,
    replace: bool = False,
    post: Poster | None = None,
) -> dict[str, Any]:
    """Check, then hand the clip to the speech box. Writes nothing here.

    Nothing is enabled by this: the contract says "nothing is enabled until
    `PUT /api/knobs/tts.voice`", and the answer repeats it.
    """
    identifier, text = check(name, ref_text, audio)
    if not base_url:
        raise ConsoleError(503, "this brain has no TTS address configured", {"voice": identifier})
    target = base_url + VOICES_PATH
    payload = {
        "id": identifier,
        "ref_text": text,
        "audio_b64": base64.b64encode(audio).decode("ascii"),
        "replace": bool(replace),
    }
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        status, body = await (post or http_post)(target, headers, payload, FORWARD_TIMEOUT_S)
    except Exception as exc:  # the far side did not answer: say where
        raise ConsoleError(
            503, f"the speech box did not answer at {target}: {type(exc).__name__}",
            {"voice": identifier, "forwards_to": target},
        ) from None
    body = body if isinstance(body, dict) else {}
    if status != 200:
        detail = dict(body.get("detail") or {}) if isinstance(body.get("detail"), dict) else {}
        detail.update({"voice": identifier, "forwards_to": target, "status": status})
        # TASK 124: the far side's 401/403 is about the BRAIN'S key, and passing
        # it through as a 401 made the console drop Ryan's own token and show
        # the login gate. It is a 502: the speech box refused this brain.
        if status in (401, 403):
            raise ConsoleError(
                502, f"the speech box refused this brain's key ({status})", detail)
        raise ConsoleError(
            status if 400 <= status < 500 else 502,
            str(body.get("error") or f"the speech box answered {status}"),
            detail,
        )
    log.info("console: voice %s forwarded (%d bytes, %d chars) to %s; speakable_now=%s",
             identifier, len(audio), len(text), target, body.get("speakable_now"))
    result: dict[str, Any] = {
        **body,
        "voice": body.get("voice", identifier),
        "forwarded_to": target,
        "enabled": False,
        "enable_with": "PUT /api/knobs/tts.voice",
    }
    if not body.get("speakable_now"):
        restart = body.get("restart") or {}
        result["restart_required"] = {
            "unit": restart.get("unit", TTS_UNIT),
            "command": f"systemctl --user restart {restart.get('unit', TTS_UNIT)}",
            "box": "gx10-2 (deploy/gx10-2/tts-qwen3-vc.service); not this console's",
            "why": restart.get("reason", "the speech box reads its voice table at startup"),
        }
    return result


#: The knobs `PUT /api/voice/settings` writes, and the request key each takes.
#: Everything here is already in `knobs.CATALOGUE`, so the same validation and
#: the same bounds apply whether a value arrives through this route or through
#: `PUT /api/knobs/{name}`.
SETTINGS_KNOBS = {
    "voice": "tts.voice",
    "speed": "tts.speed",
    "volume": "tts.volume",
    "instruct": "tts.instruct",
}


__all__ = [
    "FORWARD_TIMEOUT_S",
    "MAX_UPLOAD_BYTES",
    "SETTINGS_KNOBS",
    "TTS_UNIT",
    "VOICES_PATH",
    "Part",
    "check",
    "forward",
    "http_post",
    "is_wav",
    "parse_multipart",
    "tts_target",
    "voice_id",
]
