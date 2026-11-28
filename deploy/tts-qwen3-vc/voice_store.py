"""The speech box's voice store: validate a cloned voice and register it.

Task 119 Part C. `run_server.py` serves `POST /voices` and `GET /voices` from
this module, so the checks and the write can be driven by tests without the
image (`run_server.py` imports upstream's `openai_server`, which exists only
inside the container). Standard library only, for the same reason.

WHAT A REGISTRATION WRITES, AND IN WHAT ORDER

    <root>/<id>-<sha8>.wav  the clip + PAD_S of silence (674b), by temp file and
                            os.replace; <sha8> is the UPLOAD's hash
    <root>/voices.json      the new entry, by temp file and os.replace

`<root>` is the directory the unit mounts as both `/voices` (read-only) and
`/config` (read-write), so the entry names the clip by its `/voices` path and
the embedding cache by its `/config/speakers` path, the shape `ref_voice`
already has. The clip goes first: a `voices.json` that names a clip not yet on
disk is the one state a reader must never see. If the `voices.json` write
fails, the clip this call wrote is removed, so the store is left as it was.

WHY THE NAMES CARRY THE CLIP'S HASH. The running server holds the voice table
it read at startup, and our streaming wrapper builds a voice's clone prompt
lazily from that entry's clip and cached embedding. A REPLACE that overwrote
`<id>.wav` or deleted `speakers/<id>.pt` would let the old process rebuild a
prompt from the new clip and the old words before the restart. So a
registration never writes or removes a file an existing entry names: the new
clip and its embedding get new names, and the running server keeps its view
until the restart. A replaced voice's old clip and `.pt` stay on disk
(`listing()` reports them as `orphans`); removing them is a person's call.

WHAT IT REFUSES, BEFORE WRITING ANYTHING (`VoiceError`, with an HTTP status)

  422  an id outside `^[a-z0-9_]{1,64}$` (the brain's `voice_id` slug);
       an empty `ref_text` (the embedding precompute skips a voice without one);
       audio that is not RIFF/WAVE by its bytes
  413  audio over `MAX_AUDIO_BYTES` (the brain's cap, 32 MiB)
  409  an id that exists, unless `replace`; `ref_voice` always (the robot's
       own voice is changed in the repo, never through an upload)

NOT LOGGED, EVER: the clip and `ref_text`. They are a person's voice and their
words. A caller logs `bytes` and `ref_text_chars`, which the result carries.

SPEAKABLE NOW? No. `run_server.py` reads `voices.json` at import and upstream's
`openai_server.voices` is loaded by `main()`, so a new voice is spoken only
at once -- upstream re-reads its voice table (results 119) -- and the result
says so (`speakable_now: True`; the
unit, the reason). Whether upstream could take a voice in process is task 119
Part A's question, unanswered from this repo.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import tempfile
import threading
import wave
from pathlib import Path
from struct import error as struct_error
from typing import Any

#: The brain's `voice_id` slug (`brain/console/voice.py`), so an id the brain
#: builds is always one this store accepts.
ID_RE = re.compile(r"^[a-z0-9_]{1,64}$")
#: The brain's `MAX_UPLOAD_BYTES`: ~11 minutes of 24 kHz mono PCM.
MAX_AUDIO_BYTES = 32 * 1024 * 1024
#: Never overwritten by an upload.
PROTECTED = frozenset({"ref_voice"})
#: 674b: seconds of digital silence appended to a cloned voice's clip before it
#: is stored. The engine builds the clone prompt lazily from the stored clip, and
#: a clip that ends on speech makes the talker open every reply on ~500 ms of
#: silence (it finishes the reference first). Results 674: 0.3 s took the robot's
#: own voice from onset p50 550 to 45 ms. ON by default; `TTS_REF_PAD_S=0` in the
#: container's environment stores clips exactly as uploaded (the way back).
PAD_S = float(os.environ.get("TTS_REF_PAD_S", "0.3"))
#: The unit's own mount points, written into `voices.json` for the server.
CONTAINER_VOICES = "/voices"
CONTAINER_CONFIG = "/config"
#: `UNIT` and `RESTART_REASON` were here until task 119 window 2. They are gone
#: rather than left unused, because `RESTART_REASON`'s text was a CLAIM that the
#: box then disproved -- "a new voice is spoken after the unit restarts" -- and a
#: dead constant whose words are wrong is worse than no constant: the next reader
#: believes it. Upstream re-reads its voice table; no restart is needed. Nothing
#: imported either name (grepped before removal).


class VoiceError(Exception):
    """A refusal, with the HTTP status the route answers."""

    def __init__(self, status: int, message: str, detail: dict[str, Any] | None = None):
        super().__init__(message)
        self.status = status
        self.detail = detail or {}


def is_wav(data: bytes) -> bool:
    """RIFF/WAVE, checked on the bytes rather than on any filename."""
    return len(data) > 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def read_voices(root: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((root / "voices.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def validate(voice_id: Any, ref_text: Any, audio: bytes, *, replace: bool,
             existing: dict[str, Any]) -> tuple[str, str]:
    """Every refusal, before anything is written. Returns `(id, ref_text)`."""
    ident = voice_id if isinstance(voice_id, str) else ""
    if not ID_RE.match(ident):
        raise VoiceError(422, "id must match ^[a-z0-9_]{1,64}$", {"id": str(voice_id)[:80]})
    text = ref_text.strip() if isinstance(ref_text, str) else ""
    if not text:
        raise VoiceError(422, "ref_text is required: the embedding precompute skips a "
                              "voice without one", {"id": ident})
    if len(audio) > MAX_AUDIO_BYTES:
        raise VoiceError(413, f"the clip is {len(audio)} bytes; the cap is {MAX_AUDIO_BYTES}",
                         {"bytes": len(audio), "max_bytes": MAX_AUDIO_BYTES})
    if not is_wav(audio):
        raise VoiceError(422, "audio must be a RIFF/WAVE file", {"bytes": len(audio)})
    if ident in PROTECTED:
        raise VoiceError(409, f"{ident!r} is the robot's own voice and is changed in the "
                              "repository, never by an upload", {"id": ident})
    if ident in existing and not replace:
        raise VoiceError(409, f"the voice {ident!r} exists; send replace to overwrite it",
                         {"id": ident, "voices": sorted(existing)})
    return ident, text


def pad_clip(audio: bytes, seconds: float) -> tuple[bytes, int]:
    """`(clip, pad_ms)`: the clip with `seconds` of zero frames after its own, at
    its own rate, width and channels. A clip the stdlib `wave` cannot read (not
    integer PCM, e.g. IEEE float) is returned as uploaded with `pad_ms` 0: the
    pad is an improvement, never a reason to refuse a voice."""
    if seconds <= 0:
        return audio, 0
    try:
        with wave.open(io.BytesIO(audio)) as r:
            params = r.getparams()
            frames = r.readframes(r.getnframes())
    except (wave.Error, EOFError, struct_error):
        return audio, 0
    n = int(round(seconds * params.framerate))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(params.nchannels)
        w.setsampwidth(params.sampwidth)
        w.setframerate(params.framerate)
        w.writeframes(frames + b"\0" * (n * params.nchannels * params.sampwidth))
    return out.getvalue(), round(n * 1000 / params.framerate)


def _atomic_write(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + "-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def register(root: Path, voice_id: Any, ref_text: Any, audio: bytes, *,
             replace: bool = False, language: str = "English", chunk_size: int = 8,
             lock: threading.Lock | None = None) -> dict[str, Any]:
    """Validate, then write the clip and the entry. The whole read-modify-write of
    `voices.json` runs under `lock`, the one `POST /voice-seed` takes, so the
    two writers of that file never interleave."""
    lock = lock or threading.Lock()
    with lock:
        voices = read_voices(root)
        ident, text = validate(voice_id, ref_text, audio, replace=replace, existing=voices)
        stem = f"{ident}-{hashlib.sha256(audio).hexdigest()[:8]}"
        wav = root / f"{stem}.wav"
        created = not wav.exists()
        stored, pad_ms = pad_clip(audio, PAD_S)
        if created:
            _atomic_write(wav, stored)
        entry = {
            "ref_audio": f"{CONTAINER_VOICES}/{stem}.wav",
            "ref_text": text,
            "language": language,
            "chunk_size": chunk_size,
            "speaker_embeddings": f"{CONTAINER_CONFIG}/speakers/{stem}.pt",
        }
        replaced = ident in voices
        voices[ident] = entry
        try:
            body = json.dumps(voices, indent=2, ensure_ascii=False) + "\n"
            _atomic_write(root / "voices.json", body.encode("utf-8"))
        except BaseException:
            if created:
                wav.unlink(missing_ok=True)
            raise
        (root / "speakers").mkdir(exist_ok=True)
    return {
        "voice": ident,
        "bytes": len(audio),
        "ref_text_chars": len(text),
        "replaced": replaced,
        "pad_ms": pad_ms,
        # TASK 119 WINDOW 2 MEASURED THIS AND IT WAS THE OTHER WAY.
        # This said False, with a `restart` block telling the caller the voice
        # would be spoken "after the unit restarts". That was a guess about
        # upstream, carried in the unit's header as UNVERIFIED pending brief 119
        # Part A. Results 119 settled it on the box: a voice registered after
        # startup spoke IMMEDIATELY, with no restart -- verified against a
        # determinism control (the same text in the default voice twice,
        # byte-identical, so the new voice's different bytes meant it was really
        # used and not a silent fallback). Upstream's `openai_server` re-reads
        # its voice table, so the reply must not ask for a restart nobody needs.
        "speakable_now": True,
    }


def listing(root: Path) -> dict[str, Any]:
    """`GET /voices`: the store as it is on disk now, not as it was at import.

    `orphans` are clips no entry names: the old clip of a replaced voice, kept
    so the running server's view never changed under it. `orphan_embeddings` is
    the same question for `speakers/*.pt`, which this did not ask until window 2
    needed it and had to list the directory instead."""
    voices = read_voices(root)
    rows, named, named_emb = [], set(), set()
    for ident in sorted(voices):
        cfg = voices[ident] if isinstance(voices[ident], dict) else {}
        clip = str(cfg.get("ref_audio") or "").rsplit("/", 1)[-1]
        emb = str(cfg.get("speaker_embeddings") or "").rsplit("/", 1)[-1]
        named.add(clip)
        named_emb.add(emb)
        rows.append({
            "voice": ident,
            "clip": bool(clip) and (root / clip).exists(),
            "embedding_cached": bool(emb) and (root / "speakers" / emb).exists(),
            "protected": ident in PROTECTED,
            "language": cfg.get("language"),
        })
    orphans = sorted(p.name for p in root.glob("*.wav") if p.name not in named)
    # TASK 119 FOLLOW-UP, earned in window 2: a stray EMBEDDING was invisible
    # here, because this globbed `*.wav` only. The probe's own cleanup had to
    # list `speakers/` by hand to find one, which is the fault of an instrument
    # that recognises only the litter it can name. Reported SEPARATELY rather
    # than merged into `orphans`, because the two want different repairs: a clip
    # with no entry is a replaced voice's old audio, kept on purpose so the
    # running server's view never changed under it; an embedding with no entry is
    # a precompute whose voice is gone.
    orphan_emb = sorted(p.name for p in (root / "speakers").glob("*.pt")
                        if p.name not in named_emb)
    return {"voices": rows, "orphans": orphans, "orphan_embeddings": orphan_emb}
