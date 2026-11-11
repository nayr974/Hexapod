"""BRIEF 428: the last N voice clips are kept (decision 161).

Brief 418 could not run because the gateway kept no audio of his turns: the
clip `UtteranceBuffer.take` hands the second pass existed in memory for one
call and was gone. This writes the SAME bytes once more, as one 16 kHz mono
16-bit WAV (`second_pass._wav`), into `BRAIN_VOICE_CLIP_DIR`, named
`<turn_started_utc>_<session_id>.wav`, and the `turn_marks` row names the file
(`clip_path`) so a clip joins its streaming text, its second-pass text and his
turn without guessing.

WHAT IT WRITES. Voice sessions only: `source='voice'` on the session the
server names live (`BRAIN_SESSION_ID`); a bench socket's `?session=` and the
web path never reach a file. DEFAULT OFF: an unset or empty dir writes nothing.

THE RING. Bounded by `BRAIN_VOICE_CLIP_MAX_N` (200) and
`BRAIN_VOICE_CLIP_MAX_MB` (500, decimal megabytes), the oldest removed first,
both bounds checked after every write. Only files whose names match
`CLIP_NAME_RE` are counted or removed, so nothing else in the directory is
ever touched. The stamp sorts lexically in time order, so "oldest" is the
name order and no mtime is trusted.

WHEN. After the second-pass request, off the turn's path: `session.py` spawns
the write in a thread once `transcribe` has returned, and the turn's text goes
on without waiting for it.

FAILS OPEN. A full disk, an unwritable dir or any exception is ONE WARNING and
`None`; the turn proceeds and its row's `clip_path` stays `None`.

BRIEF 437. `<turn_started_utc>` is the arrival of the clip's first frame
(`UtteranceBuffer.started_wall`), carried on the row as `turn_started_utc`;
428's take-time-minus-length stamp is gone. Every clip kept is named on its
row: a capture with no recognised speech, and every capture on a socket that
does not submit, waits for its write before the row (`session._keep_clip`).
`kept_no_speech` counts the kept clips of no-speech captures beside `writes`.
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any

from .second_pass import _wav

log = logging.getLogger(__name__)

#: The brief's defaults.
DEFAULT_MAX_N = 200
DEFAULT_MAX_MB = 500.0
#: Decimal megabytes: `BRAIN_VOICE_CLIP_MAX_MB=500` is 500,000,000 bytes.
BYTES_PER_MB = 1_000_000

#: The source this writer accepts; the gateway's turns are `trigger`/`via`
#: `voice` (`session._submit_turn`).
SOURCE_VOICE = "voice"

_STAMP_FMT = "%Y%m%dT%H%M%S"
#: `20261110T154500.123Z_reachy.wav`. A file that does not match is not the
#: ring's and is never counted or removed.
CLIP_NAME_RE = re.compile(r"\A(\d{8}T\d{6}\.\d{3}Z)_([A-Za-z0-9._-]+)\.wav\Z")
_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def stamp(epoch_s: float) -> str:
    """`<turn_started_utc>` as a filename-safe UTC stamp with milliseconds."""
    t = _dt.datetime.fromtimestamp(float(epoch_s), _dt.UTC)
    return f"{t.strftime(_STAMP_FMT)}.{t.microsecond // 1000:03d}Z"


def parse_stamp(text: str) -> float:
    """The inverse of `stamp`, for a reader joining a file to its turn."""
    head, ms = text.rstrip("Z").split(".")
    t = _dt.datetime.strptime(head, _STAMP_FMT).replace(tzinfo=_dt.UTC)
    return t.timestamp() + int(ms) / 1000.0


def clip_name(started_wall: float, session_id: str) -> str:
    return f"{stamp(started_wall)}_{_SAFE.sub('_', str(session_id)) or '_'}.wav"


def iso_utc(epoch_s: float | None) -> str | None:
    """BRIEF 437: the row's `turn_started_utc`, the same instant as the name;
    `None` for no clip (an empty buffer has no first frame)."""
    if epoch_s is None:
        return None
    t = _dt.datetime.fromtimestamp(float(epoch_s), _dt.UTC)
    return t.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _iso_now() -> str:
    now = _dt.datetime.now(_dt.UTC)
    return now.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _write_wav(path: Path, pcm: bytes) -> None:
    """One WAV, atomically: a `.part` beside it, then `os.replace`."""
    tmp = path.with_name(f".{path.name}.part")
    try:
        with open(tmp, "wb") as fh:
            fh.write(_wav(pcm))
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        raise


def _ring_files(directory: Path) -> list[tuple[str, int]]:
    """The ring's own files, oldest first, with their sizes."""
    out = []
    for entry in os.scandir(directory):
        if entry.is_file(follow_symlinks=False) and CLIP_NAME_RE.match(entry.name):
            out.append((entry.name, entry.stat(follow_symlinks=False).st_size))
    out.sort()
    return out


class ClipRing:
    """The writer and its counters. One per process, like `offline.OFFLINE`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        #: Clips written and writes that failed open, since this process began.
        self.writes = 0
        self.failures = 0
        #: BRIEF 437: of `writes`, the clips of captures with no recognised
        #: speech -- the case 418 most wants to hear.
        self.kept_no_speech = 0
        #: The ring as the LAST write left it. `None` until a write: not
        #: measured, which is not the same fact as an empty ring.
        self.count: int | None = None
        self.bytes: int | None = None
        self.last_write: str | None = None
        self.removed = 0

    def keep(self, pcm: bytes, *, clip_dir: str | None, session_id: str,
             source: str, live_session_id: str | None, started_wall: float,
             max_n: int = DEFAULT_MAX_N,
             max_mb: float = DEFAULT_MAX_MB,
             no_speech: bool = False) -> str | None:
        """Write one clip and bound the ring; the path, or `None`.

        Never raises. `None` is "not written": the knob off, not a voice clip
        on the live session, no audio, or a failure (one WARNING).
        """
        if not clip_dir or not pcm:
            return None
        if source != SOURCE_VOICE or not live_session_id or session_id != live_session_id:
            return None
        try:
            with self._lock:
                path = self._keep(pcm, Path(clip_dir), session_id, started_wall,
                                  max(1, int(max_n)),
                                  max(0, int(float(max_mb) * BYTES_PER_MB)))
                if path is not None and no_speech:
                    self.kept_no_speech += 1
                return path
        except Exception as exc:  # noqa: BLE001 - the clip never breaks a turn
            self.failures += 1
            log.warning("voice: the clip ring could not keep a clip in %s (%s: %s); "
                        "the turn proceeds", clip_dir, type(exc).__name__, exc)
            return None

    def _keep(self, pcm: bytes, directory: Path, session_id: str,
              started_wall: float, max_n: int, max_bytes: int) -> str | None:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / clip_name(started_wall, session_id)
        _write_wav(path, pcm)
        files = _ring_files(directory)
        total = sum(size for _, size in files)
        while files and (len(files) > max_n or total > max_bytes):
            name, size = files.pop(0)
            (directory / name).unlink(missing_ok=True)
            total -= size
            self.removed += 1
        #: BOTH BOUNDS, after every write.
        if len(files) > max_n or total > max_bytes:  # pragma: no cover - the loop
            raise RuntimeError(f"ring over its bounds: {len(files)} files, {total} bytes")
        self.writes += 1
        self.count, self.bytes, self.last_write = len(files), total, _iso_now()
        #: A single clip over the byte bound is itself the oldest-too-many.
        return str(path) if path.exists() else None

    def health(self, config: Any = None) -> dict[str, Any]:
        """`/health.gateway.clip_ring`: the knobs as this child read them, and
        the ring as the last write left it."""
        clip_dir = (getattr(config, "clip_dir", "") or "") if config is not None else ""
        return {
            "enabled": bool(clip_dir),
            "dir": clip_dir or None,
            "max_n": getattr(config, "clip_max_n", DEFAULT_MAX_N),
            "max_mb": getattr(config, "clip_max_mb", DEFAULT_MAX_MB),
            "count": self.count,
            "bytes": self.bytes,
            "last_write": self.last_write,
            "writes": self.writes,
            "kept_no_speech": self.kept_no_speech,
            "failures": self.failures,
            "removed": self.removed,
        }


CLIP_RING = ClipRing()

__all__ = ["CLIP_NAME_RE", "CLIP_RING", "ClipRing", "clip_name", "iso_utc",
           "parse_stamp", "stamp"]
