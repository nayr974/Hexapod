"""Brief 662d: the head ring -- clause 0's first 1.6 s, as received.

The onset rule (`tts.ClauseSilenceTrim`, `CLAUSE_TRIM_BED_*`) was derived on
the stand-in's stored clips, because the live brain stored NO voice-model
audio. This keeps the evidence to re-derive it on HIS replies: the first
`HEAD_RING_CLIP_MS` of clause 0's audio exactly as the voice model sent it
(before the trim), for the most recent `HEAD_RING_SLOTS` replies, with the
run id and the trim's decision beside each. Nothing else of a reply's audio is
kept, and nothing here ever leaves this box.

**THE BOUND.** `HEAD_RING_SLOTS` slots, each one WAV (44-byte header plus at
most `HEAD_RING_CLIP_BYTES`) and one JSON sidecar (at most
`HEAD_RING_META_MAX_BYTES`): 200 x (44 + 76,800 + 1,024) = 15,573,600 bytes.
A clip is cut at 1.6 s of its own rate AND at the byte cap, so a higher rate
holds less time and never more bytes. Slot = seq mod slots, so the oldest is
overwritten in place and the file count is fixed.

**OFF THE AUDIO PATH.** `offer` copies nothing it was not handed and only
`put_nowait`s onto a bounded queue; one daemon thread writes. A full queue
DROPS the clip and counts it (`dropped`): the ring is evidence, the reply is
the product, and the reply never waits for the ring.

FORMAT: `<dir>/slot-NNN.wav` (mono PCM16 at the engine's rate) and
`<dir>/slot-NNN.json`: seq, slot, ts (UTC), run_id, sample_rate, ms, and the
trim's fields (decision, head_trim_ms, bed_db, threshold_db, onset_ms,
onset_level_db, head_max_db, head_trim_bounded). Each file is written to a
temporary name and renamed, so a reader never sees half a clip.
"""

from __future__ import annotations

import io
import json
import logging
import os
import pathlib
import queue
import threading
import time
import wave
from typing import Any

from ..body import camera_heal

log = logging.getLogger(__name__)

#: The ring's switch. ON (decision 220).
HEAD_RING_ENV = "BRAIN_CLAUSE_HEAD_RING"
HEAD_RING_DIR = "~/.local/state/hexapod/clause-heads"
HEAD_RING_SLOTS = 200
HEAD_RING_CLIP_MS = 1600
#: 1.6 s at the voice's 24 kHz PCM16: the byte cap whatever the rate.
HEAD_RING_CLIP_BYTES = 24000 * 2 * HEAD_RING_CLIP_MS // 1000
HEAD_RING_META_MAX_BYTES = 1024
_WAV_HEADER = 44
_RUN_ID_MAX = 64
_FALSE = ("0", "false", "no", "off")
_TRIM_KEYS = (
    "decision",
    "head_trim_ms",
    "bed_db",
    "threshold_db",
    "onset_ms",
    "onset_level_db",
    "head_max_db",
    "head_trim_bounded",
)


def head_ring_enabled(env: Any = None) -> bool:
    value = (env if env is not None else os.environ).get(HEAD_RING_ENV, "")
    return str(value).strip().lower() not in _FALSE


class HeadRing:
    """A fixed-size on-disk ring of clause-0 heads. See the module."""

    def __init__(
        self,
        directory: pathlib.Path | str,
        *,
        slots: int = HEAD_RING_SLOTS,
        queue_max: int = 8,
        start: bool = True,
    ) -> None:
        self.directory = pathlib.Path(directory).expanduser()
        self.slots = max(1, int(slots))
        self.bound_bytes = self.slots * (
            _WAV_HEADER + HEAD_RING_CLIP_BYTES + HEAD_RING_META_MAX_BYTES
        )
        self.dropped = 0
        self.written = 0
        self._queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=max(1, queue_max))
        self._seq: int | None = None
        self._start = start
        self._thread: threading.Thread | None = None

    # -- the audio path: never blocks

    def offer(self, *, run_id: str | None, pcm: bytes, sample_rate: int, trim: Any) -> bool:
        rate = int(sample_rate or 24000)
        cap = min(HEAD_RING_CLIP_BYTES, rate * 2 * HEAD_RING_CLIP_MS // 1000) & ~1
        item: dict[str, Any] = {
            "run_id": str(run_id or "")[:_RUN_ID_MAX],
            "pcm": bytes(pcm[:cap]),
            "sample_rate": rate,
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        for key in _TRIM_KEYS:
            value = getattr(trim, key, None) if trim is not None else None
            item[key] = value if isinstance(value, (int, float, str, bool)) else None
        if isinstance(item["decision"], str):
            item["decision"] = item["decision"][:32]
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            self.dropped += 1
            return False
        if self._start and self._thread is None:
            self._thread = threading.Thread(
                target=self._run, name="head-ring", daemon=True
            )
            self._thread.start()
        return True

    # -- the writer thread

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                self._write(item)
            except Exception:  # noqa: BLE001 -- evidence, never the reply
                log.warning("head ring: write failed", exc_info=True)
            finally:
                self._queue.task_done()

    def drain(self) -> None:
        """Write everything queued, on THIS thread when there is no writer
        (tests); wait for the writer otherwise."""
        if self._thread is None:
            while True:
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    return
                try:
                    self._write(item)
                finally:
                    self._queue.task_done()
        self._queue.join()

    def _next_seq(self) -> int:
        if self._seq is None:
            best = -1
            if self.directory.is_dir():
                for path in self.directory.glob("slot-*.json"):
                    try:
                        best = max(best, int(json.loads(path.read_text())["seq"]))
                    except (OSError, ValueError, KeyError, TypeError):
                        continue
            self._seq = best + 1
        seq = self._seq
        self._seq += 1
        return seq

    def _write(self, item: dict[str, Any]) -> None:
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        seq = self._next_seq()
        slot = seq % self.slots
        stem = self.directory / f"slot-{slot:03d}"
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(item["sample_rate"])
            w.writeframes(item["pcm"])
        meta = {
            "seq": seq,
            "slot": slot,
            "ts": item["ts"],
            "run_id": item["run_id"],
            "sample_rate": item["sample_rate"],
            "ms": round(len(item["pcm"]) / 2 / item["sample_rate"] * 1000, 1),
            **{key: item[key] for key in _TRIM_KEYS},
        }
        blob = json.dumps(meta, sort_keys=True).encode()
        if len(blob) > HEAD_RING_META_MAX_BYTES:  # by construction never
            blob = json.dumps({"seq": seq, "slot": slot, "run_id": ""}).encode()
        for suffix, data in ((".wav", buf.getvalue()), (".json", blob)):
            tmp = stem.with_suffix(suffix + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, stem.with_suffix(suffix))
        self.written += 1


_DEFAULT: HeadRing | None = None


def default_ring() -> HeadRing | None:
    """The process's one ring, or None with the switch off.

    **None under a test run, whatever the switch says**, by the brain's own
    unliftable test gate (`camera_heal.under_test`: `PYTEST_CURRENT_TEST`,
    `pytest` imported, or a pytest argv[0]). This is the ONE place the
    production directory is resolved, so no test that drives
    `VoiceSession._speak` can write his ring's path; the ring's own tests
    build a `HeadRing` on their own `tmp_path`, and the wiring test hands
    the session one by patching this function.
    """
    global _DEFAULT
    if not head_ring_enabled() or camera_heal.under_test():
        return None
    if _DEFAULT is None:
        _DEFAULT = HeadRing(HEAD_RING_DIR)
    return _DEFAULT
