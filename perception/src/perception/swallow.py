"""One `ledger` row per SWALLOWED exception, at the handler that swallowed it.

TASK 113, the perception counterpart of gx10-1's gateway row (`brain/app.py`'s
`Brain._record_swallow`, 2d62f8f2). **The two are one design on purpose**: the
same event name, the same seven keys, and `source` telling them apart, so

    SELECT source, json_extract(json,'$.site'), COUNT(*)
      FROM ledger
     WHERE json_extract(json,'$.event') = 'swallowed_exception'
     GROUP BY 1, 2;

finds every swallowed exception in the robot, from either process, in one query.

WHY PERCEPTION NEEDS ITS OWN COPY OF THE NAMES. `perception` may not import
`brain` (`row_keys.py`'s header: "brain must not import perception … and
perception has no runtime dependency on brain"), so the event name cannot be one
shared constant. It is **duplicated by contract**, the pattern already used for
the speech-onset keys, and `tests/rules/test_row_keys.py` holds the two copies
equal -- which is the rule about a reader and a writer sharing a key, met the
only way an import boundary allows.

WHAT THE CENSUS FOUND, and why this module exists. 79 `except Exception`
handlers in `perception/`, 5 of which re-raise; of the 74 that swallow, **25 are
silent and 3 log at debug, which the deployed unit does not emit**. So 28
handlers swallow with nothing reaching the log at all -- the shape of the tzinfo
outage, where a failure was invisible until somebody reconstructed it from the
absence of a row.

**THE RECORDER IS INJECTED, NEVER A MODULE SINGLETON.** Four of the eight
instrumented handlers live in objects that hold no store (`gist.RunBusy` has a
query callable and nothing else), so the recorder arrives as a constructor
argument that defaults to a no-op. A process-wide recorder would have been
fewer lines and would have needed a fixture in every test file that touches
perception -- the singleton fault `tests/rules/test_playback_gates.py` paid for.
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from .row_keys import (
    SWALLOWED_EXC_SHA8,
    SWALLOWED_EXC_TYPE,
    SWALLOWED_EXCEPTION_EVENT,
    SWALLOWED_SINCE_START_S,
    SWALLOWED_SITE,
    SWALLOWED_SOURCE,
    SWALLOWED_STAGE,
    SWALLOWED_WRITER,
)

log = logging.getLogger("perception.swallow")


def swallow_sha8(exc: BaseException) -> str:
    """First 8 hex of sha256 over `repr(exc)`.

    THE POINT IS COLLAPSE WITHOUT THE TEXT. Forty-eight identical swallows share
    one recognisable value and a different failure in the same handler is
    visibly different, while the row never carries the message -- which on this
    robot can quote Ryan (`room.py`'s luma failures name no one, but a store
    error can carry a row's contents). Not reversible, by construction.
    """
    return hashlib.sha256(repr(exc).encode("utf-8", "replace")).hexdigest()[:8]


def build_swallowed_exception_row(
    *, site: str, exc: BaseException, since_start_s: float,
    stage: str | None = None, ts: str | None = None,
) -> dict[str, Any]:
    """The row, pure, so the round trip in `tests/rules/test_row_keys.py`
    asserts `set(row) == SWALLOWED_WRITES` against the real writer."""
    return {
        "event": SWALLOWED_EXCEPTION_EVENT,
        "ts": ts or datetime.now(UTC).isoformat(timespec="milliseconds"
                                                ).replace("+00:00", "Z"),
        SWALLOWED_SITE: site,
        SWALLOWED_EXC_TYPE: type(exc).__name__,
        SWALLOWED_EXC_SHA8: swallow_sha8(exc),
        SWALLOWED_SINCE_START_S: round(max(0.0, since_start_s), 3),
        SWALLOWED_STAGE: stage,
    }


class SwallowRecorder:
    """Writes one row per swallowed exception. **Never raises.**

    It is called from inside `except` blocks whose whole contract is that the
    caller never sees the failure, so a recorder that could take a tick down
    would be worse than the defect it records.

    **AND ITS OWN FAILURE MUST NOT VANISH**, which is the fault one level up. The
    write is wrapped in its own handler -- never the bare `except Exception` that
    motivated this -- and that handler logs at **ERROR** with the site, because
    ERROR is the level the publish step line's first-minute count reads. An
    instrument that cannot write still leaves the one trace that is read.

    **THE DEPTH IS BOUNDED AT TWO BY CONSTRUCTION.** Some instrumented sites ARE
    failed ledger writes, so this is sometimes asked to write to a store that has
    just refused one. The handler below calls `log.error` and NOTHING else: it
    never calls itself and writes no second row. A store that refuses every
    insert costs exactly two attempts and one ERROR line.
    """

    def __init__(self, append: Callable[[dict[str, Any]], Any] | None, *,
                 stage: str | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._append = append
        self._stage = stage
        self._clock = clock
        #: Stamped here so a recorder that never sees `mark_start` still
        #: measures from something real, and RE-STAMPED at `tick_started` so the
        #: number on the row and that row's `ts` name the same instant rather
        #: than differing by however long the stage build took. The gateway's
        #: copy takes its zero the same way and for the same reason.
        self._zero = clock()

    def mark_start(self) -> None:
        """Called when `tick_started` is appended. See `_zero`."""
        self._zero = self._clock()

    def __call__(self, site: str, exc: BaseException) -> None:
        row = build_swallowed_exception_row(
            site=site, exc=exc, since_start_s=self._clock() - self._zero,
            stage=self._stage,
        )
        try:
            if self._append is None:
                raise RuntimeError("no ledger sink")
            self._append(row)
        except Exception:  # noqa: BLE001 - the instrument never costs a tick
            log.error(
                "swallowed: the %s row for %s at site %s could not be written",
                SWALLOWED_EXCEPTION_EVENT, row[SWALLOWED_EXC_TYPE], site,
                exc_info=True,
            )


def no_swallow_recorder(site: str, exc: BaseException) -> None:
    """The default where nothing was injected. Records nothing and says nothing.

    A test or a bench that builds a stage directly gets this, so the instrument
    is opt-in at construction rather than a global the process carries.
    """
    return None


__all__ = [
    "SWALLOWED_SOURCE",
    "SWALLOWED_WRITER",
    "SwallowRecorder",
    "build_swallowed_exception_row",
    "no_swallow_recorder",
    "swallow_sha8",
]
