"""BRIEF 884: what each voice capture became, written onto its `turn_marks` row.

Results 880: `turn_marks.run_id` was null on 971 of 992 rows, so a kept clip
(`clip_path`) could be joined to its turn only by time and text, and 52 were
lost. The deployed microphone is `drive=0`: `gateway_voice/session.py` writes
the capture's row as soon as its final goes out, and the turn it becomes is
admitted later, when the Pi's `chat.send` reaches `RunEngine.submit`. Nothing
went back to the row.

The two halves meet here, keyed by THE CAPTURE'S COMMIT INSTANT -- the same
float the gateway notes in `committed.COMMITS` and the engine keys the
submission by (`RunEngine._ruling_key`, brief 390), so the key is the
utterance's own and not a time window:

- `row` (the gateway): this capture's row is `marks_id`, and `became` is how
  to write onto it (`marks._StoreMarksSink.became`).
- `became` (the engine): admitted as run R, merged into run R, overheard, or
  dropped by gate G.

Whichever arrives second writes `run_id`, `became` and `became_why` onto the
row by the store's update (`Store.set_turn_marks_became`), never a new row.
A merge arrives again, later, naming the joined run; it rewrites the row.

ON THE TURN PATH, OFF THE LOOP: `became` is called from `RunEngine._submit`
and `_record_turn_admitted` on the loop, and `row` from `_finish_turn`. Both
only touch this dict under a lock; the store write is handed to one worker
thread (`run_in_executor`, in order) and nothing awaits it, so neither the admission
nor the final waits on the disk. Without a running loop it is written inline.
Never raises.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

#: How long one half waits for the other. A merge re-points a capture up to
#: the merge window (12 s) after its admission; the Pi's round trip is well
#: under a second. Bounded so an unmatched half cannot accumulate.
MAX_AGE_S = 120.0
#: Per session, the newest captures held.
MAX_HELD = 64

Updater = Callable[..., Any]


def _key(at: float) -> float:
    return round(float(at), 6)


class CaptureFates:
    """(session, commit instant) -> the row, and what its capture became."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        #: session -> {at: {"row": int|None, "update": Updater|None,
        #:                  "fate": (run_id, became, why)|None, "t": float}}
        self._held: dict[str, dict[float, dict[str, Any]]] = {}
        self._pending: set[Any] = set()
        #: ONE worker, so the writes land in the order they were handed off:
        #: a merge's re-point never lands under the admission it replaces.
        self._worker: concurrent.futures.ThreadPoolExecutor | None = None

    def row(self, session_id: str, at: float | None, marks_id: int | None,
            update: Updater | None) -> None:
        """The gateway wrote this capture's `turn_marks` row."""
        if not session_id or at is None or marks_id is None or not callable(update):
            return
        with self._lock:
            entry = self._entry(session_id, at)
            entry["row"], entry["update"] = int(marks_id), update
            ready = self._ready(entry)
        if ready is not None:
            self._apply(*ready)

    def became(self, session_id: str, at: float | None, *, run_id: str | None,
               became: str, why: str | None = None) -> None:
        """The engine knows what this capture became."""
        if not session_id or at is None:
            return
        with self._lock:
            entry = self._entry(session_id, at)
            entry["fate"] = (run_id, became, why)
            ready = self._ready(entry)
        if ready is not None:
            self._apply(*ready)

    def _entry(self, session_id: str, at: float) -> dict[str, Any]:
        now = time.monotonic()
        held = self._held.setdefault(session_id, {})
        for k in [k for k, e in held.items() if now - e["t"] > MAX_AGE_S]:
            del held[k]
        entry = held.get(_key(at))
        if entry is None:
            entry = {"row": None, "update": None, "fate": None, "t": now}
            held[_key(at)] = entry
            while len(held) > MAX_HELD:
                del held[next(iter(held))]
        return entry

    @staticmethod
    def _ready(entry: dict[str, Any]) -> tuple[Updater, int, tuple] | None:
        if entry["row"] is None or entry["fate"] is None or entry["update"] is None:
            return None
        return entry["update"], entry["row"], entry["fate"]

    def _apply(self, update: Updater, row_id: int, fate: tuple) -> None:
        run_id, became, why = fate

        def write() -> None:
            try:
                update(row_id, run_id=run_id, became=became, why=why)
            except Exception:  # noqa: BLE001 - a record never costs the turn
                log.warning("capture fate: row %s was not updated", row_id,
                            exc_info=True)

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            write()
            return
        with self._lock:
            if self._worker is None:
                self._worker = concurrent.futures.ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="capture-fate")
            worker = self._worker
        future = loop.run_in_executor(worker, write)
        self._pending.add(future)
        future.add_done_callback(self._pending.discard)

    async def drain(self) -> None:
        """Tests, and nothing else: the updates handed off, landed."""
        while self._pending:
            await asyncio.gather(*list(self._pending), return_exceptions=True)

    def clear(self) -> None:
        """Tests, and nothing else."""
        with self._lock:
            self._held.clear()


#: The one registry. `gateway_voice/session.py` writes rows, `turn/engine.py`
#: says what they became.
CAPTURES = CaptureFates()
