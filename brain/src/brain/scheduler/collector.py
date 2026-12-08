"""BRIEF 612: the garbage collector waits for a reply, and is frozen after start-up.

WHAT THE LOOP WATCH SAW. Between 11-17 and 11-24 on gx10-1, the one
`loop_watch` hold that fell between a reply's first and last audio was a
generation 2 collection (206 ms held, 181 ms of it the collection), and since
11-22 the collector was 223 of the 335 holds over 200 ms (p50 217 ms, max
352 ms). A full collection traverses every tracked object in the process
while holding the GIL, so the loop -- and every audio chunk it is forwarding
-- waits for the whole heap.

TWO THINGS, BOTH ON CPython's OWN COLLECTOR, NOTHING ADDED BESIDE IT.

* `freeze()`, once, when start-up is done (`Brain._lifespan`, before it
  yields): one collection, then `gc.freeze()`, which moves everything alive
  into the permanent generation. The stores, models, tables and caches the
  boot built are never traversed again, so a full collection afterwards
  walks only what the process made since.

* `defer()` / `resume()`, driven by `SpeechHold.reply_coming` (598's signal,
  up from a reply's start to its last audio): while any reply is coming the
  OLD generation's threshold is lifted out of reach, so CPython never chooses
  a full collection; the two young generations keep their thresholds and run
  as before. At the fall the saved thresholds are put back, and the
  collection that came due meanwhile is the collector's own next decision --
  it runs at its next young collection, by CPython's own rules (its count and
  its quarter-of-the-long-lived rule), so nothing is forbidden, nothing extra
  is run and nothing is lost. No timer, counter or cap: one saved tuple.

Never raises into the hold: a reply is never broken by its collector.
"""

from __future__ import annotations

import gc
import logging

log = logging.getLogger("brain.scheduler")

__all__ = ["CollectorHold", "OLD_GENERATION_THRESHOLD", "OUT_OF_REACH"]

#: BRIEF 885 (3): THE OLD GENERATION'S THRESHOLD AFTER START-UP, from the live
#: census of 2026-12-08 (one boot, +5 min to +2 h, 7,212 s apart, CPython
#: 3.12's default (700, 10, 10)): 76,430 generation-1 collections (636 a
#: minute) and 4,488 full ones (37 a minute), each full one walking 117,731 to
#: 284,800 unfrozen objects to find 84.5 of garbage on average (379,456 in
#: all). At 636 the measured rate allows about one full collection a minute
#: where it ran 37; what waits for it is about 37 x 84.5 = 3,100 objects of
#: cyclic garbage, which reference counting cannot free and the next full
#: collection does. A count of generation-1 collections, the collector's own
#: unit, not a timer; the young generations keep their defaults, and the
#: quarter-of-the-long-lived rule still gates each full collection.
OLD_GENERATION_THRESHOLD = 636

#: The old generation's threshold while a reply is coming: the largest a C
#: `int` takes (`gc.set_threshold` parses `i`). The old generation's count
#: rises by one per generation 1 collection, so it is never reached; the
#: threshold is put back at the fall. Not a cap on anything: the mechanism by
#: which CPython does not START a full collection.
OUT_OF_REACH = 2**31 - 1


class CollectorHold:
    """The process's collector, frozen after start-up and held for replies."""

    def __init__(self) -> None:
        #: The thresholds `defer` replaced, or None when nothing is deferred.
        self._saved: tuple[int, int, int] | None = None
        #: Objects the start-up freeze moved out of reach, for `/health`'s
        #: readers and the boot line. 0 before it ran.
        self.frozen = 0

    def freeze(self) -> int:
        """Collect once, then freeze what is alive. Called once start-up is done."""
        try:
            gc.collect()
            gc.freeze()
            self.frozen = int(gc.get_freeze_count())
            young = gc.get_threshold()
            gc.set_threshold(young[0], young[1], OLD_GENERATION_THRESHOLD)
        except Exception:  # noqa: BLE001 - a collector never breaks the boot
            log.exception("collector: the start-up freeze failed")
            return 0
        log.info("collector: %d objects frozen after start-up; full collections "
                 "every %d generation-1 collections, and they wait while a reply "
                 "is coming", self.frozen, OLD_GENERATION_THRESHOLD)
        return self.frozen

    @property
    def deferring(self) -> bool:
        return self._saved is not None

    def defer(self) -> bool:
        """A reply is coming: CPython starts no full collection until `resume`.
        Idempotent. True when it took effect."""
        if self._saved is not None:
            return False
        try:
            saved = gc.get_threshold()
            gc.set_threshold(saved[0], saved[1], OUT_OF_REACH)
        except Exception:  # noqa: BLE001
            log.exception("collector: the full collection could not be deferred")
            return False
        self._saved = (int(saved[0]), int(saved[1]), int(saved[2]))
        return True

    def resume(self, why: str = "") -> bool:
        """No reply is coming: the thresholds go back, and a full collection
        that came due meanwhile runs at the collector's next young collection.
        Idempotent. True when something was deferred."""
        saved, self._saved = self._saved, None
        if saved is None:
            return False
        try:
            gc.set_threshold(*saved)
        except Exception:  # noqa: BLE001
            log.exception("collector: the thresholds could not be restored (%s)", why)
            return False
        log.debug("collector: full collections resume (%s); old generation count %d",
                  why, gc.get_count()[2])
        return True
