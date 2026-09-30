"""`POST /api/voice/clone`: the reference clip, `voices.json`, and the restart.

The one design decision the task brief left open: *where* the clone route
writes, and *what restart* the TTS unit needs. Both answers are read off
`deploy/tts-qwen3-vc.service` and `deploy/tts-qwen3-vc/run_server.py`, not
chosen here.

WHERE. The unit binds one host directory into the container twice:

    -v /home/ryan/Repos/Hexapod/deploy/tts-qwen3-vc:/voices:ro
    -v /home/ryan/Repos/Hexapod/deploy/tts-qwen3-vc:/config:rw

and starts the server with `--voices /config/voices.json`. So the voices
directory is `deploy/tts-qwen3-vc/` in this repo; a clip written there as
`<id>.wav` is `/voices/<id>.wav` inside the container, which is exactly the
form the existing `ref_voice` entry uses. `speakers/` beside it is where the
server caches the computed speaker embedding (`speaker_embeddings`), and the
unit's fifth `ExecStartPre` creates it.

WHAT RESTART. `run_server.py` reads `/config/voices.json` **once, at import**
(`voices_data`, and the packaging module's own `openai_server.voices`), and
precomputes every voice's speaker embedding on the ASGI lifespan
(`_precompute_all_embeddings`). Its one runtime writer, `POST /voice-seed`,
rewrites the `seed` key of a voice that already exists. There is therefore no
hot-reload path for a NEW voice: adding one needs

    systemctl --user restart tts-qwen3-vc.service

and, because the unit declares `Requires=tier-b-vllm.service` and barriers on
Tier B's `/health`, that restart is not free -- roughly 35 s of engine time
with the chain already up. This module never performs it. It writes the files,
returns `restart_required`, and leaves the restart to a person. (Task 118:
this named `POST /api/robot/restart {"unit": "tts"}`, which since the speech
box moved acts on a box that does not run the unit and now answers 422; the
unit runs on gx10-2, and results 116 section 3 records that this route writes
on the wrong box too.)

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

import json
import logging
import os
import pathlib
import re
import tempfile
from typing import Any

from .errors import ConsoleError

log = logging.getLogger("brain.console.voice")

#: `deploy/tts-qwen3-vc`, from this file: brain/src/brain/console/voice.py ->
#: parents[4] is the repo root. `CONSOLE_TTS_VOICES_DIR` overrides it.
DEFAULT_VOICES_DIR = pathlib.Path(__file__).resolve().parents[4] / "deploy" / "tts-qwen3-vc"
#: The unit's own mount points, used to write container-side paths into
#: `voices.json` -- the file is read by the server, not by us.
CONTAINER_VOICES = "/voices"
CONTAINER_CONFIG = "/config"
#: The unit that must be restarted before a new voice can be spoken.
TTS_UNIT = "tts-qwen3-vc.service"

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


def voices_dir(override: str | os.PathLike[str] | None = None) -> pathlib.Path:
    raw = override or os.environ.get("CONSOLE_TTS_VOICES_DIR") or DEFAULT_VOICES_DIR
    return pathlib.Path(raw).expanduser()


def read_voices(directory: pathlib.Path) -> dict[str, Any]:
    path = directory / "voices.json"
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ConsoleError(
            500, f"the TTS unit's voices.json could not be read: {exc}", {"path": str(path)}
        ) from None
    return loaded if isinstance(loaded, dict) else {}


def write_voices(directory: pathlib.Path, voices: dict[str, Any]) -> pathlib.Path:
    """Rewrite `voices.json` atomically, in the shape the server writes itself.

    `json.dump(..., indent=2, ensure_ascii=False)` is `run_server.py`'s own
    `POST /voice-seed` formatting, so a console write and a seed write leave
    the file looking the same. The temporary file is in the same directory, so
    `os.replace` is atomic and the server can never read half a file.
    """
    path = directory / "voices.json"
    fd, tmp = tempfile.mkstemp(dir=str(directory), prefix=".voices-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(voices, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return path


def clone(
    *,
    directory: pathlib.Path,
    name: str,
    ref_text: str,
    audio: bytes,
    replace: bool = False,
    language: str = "English",
    chunk_size: int = 8,
) -> dict[str, Any]:
    """Write the clip, register the voice, and say what restart it needs.

    Nothing is enabled by this: the contract says so in as many words --
    "nothing is enabled until `PUT /api/knobs/tts.voice`" -- and the returned
    object repeats it, because a person who has just uploaded a voice and heard
    the old one is otherwise looking at a bug that is not one.
    """
    identifier = voice_id(name)
    text = (ref_text or "").strip()
    if not text:
        raise ConsoleError(
            422,
            "ref_text is required: run_server.py skips the speaker-embedding "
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
    if not directory.is_dir():
        raise ConsoleError(
            503,
            "the TTS unit's voices directory does not exist on this box",
            {"path": str(directory)},
        )
    voices = read_voices(directory)
    existed = identifier in voices
    if existed and not replace:
        raise ConsoleError(
            409,
            f"the voice {identifier!r} already exists; pass replace=1 to overwrite it",
            {"name": identifier, "voices": sorted(voices)},
        )
    wav_path = directory / f"{identifier}.wav"
    wav_path.write_bytes(audio)
    voices[identifier] = {
        "ref_audio": f"{CONTAINER_VOICES}/{identifier}.wav",
        "ref_text": text,
        "language": language,
        "chunk_size": chunk_size,
        "speaker_embeddings": f"{CONTAINER_CONFIG}/speakers/{identifier}.pt",
    }
    json_path = write_voices(directory, voices)
    (directory / "speakers").mkdir(exist_ok=True)
    log.info(
        "console: voice %s registered (%d bytes) in %s; %s needs a restart",
        identifier,
        len(audio),
        json_path,
        TTS_UNIT,
    )
    return {
        "voice": identifier,
        "audio_path": str(wav_path),
        "audio_bytes": len(audio),
        "container_path": voices[identifier]["ref_audio"],
        "voices_json": str(json_path),
        "voices": sorted(voices),
        "replaced": existed,
        "enabled": False,
        "enable_with": "PUT /api/knobs/tts.voice",
        "restart_required": {
            "unit": TTS_UNIT,
            "command": f"systemctl --user restart {TTS_UNIT}",
            "box": "gx10-2 (deploy/gx10-2/tts-qwen3-vc.service); not this console's",
            "why": (
                "run_server.py reads /config/voices.json at import and precomputes "
                "the speaker embeddings on startup; there is no hot-reload for a new voice"
            ),
        },
    }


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
    "CONTAINER_CONFIG",
    "CONTAINER_VOICES",
    "DEFAULT_VOICES_DIR",
    "MAX_UPLOAD_BYTES",
    "SETTINGS_KNOBS",
    "TTS_UNIT",
    "Part",
    "clone",
    "is_wav",
    "parse_multipart",
    "read_voices",
    "voice_id",
    "voices_dir",
    "write_voices",
]
