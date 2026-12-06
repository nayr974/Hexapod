"""BRIEF 845: WHEN DID THE ROBOT'S LINE END -- read from its audio.

personality.md 3.2, the reply window. A line's window runs from the END of
the robot's speech (RYAN-DECISIONS 103), and the `turns` row cannot say when
that was: the engine writes the assistant row at `_finalize`, when the TEXT
ends (`turn/engine.py:_persist_assistant_turn`), and `spoken_ms` is the whole
reply's audio, applied to the row afterwards (`store.set_speech_outcome`,
`mind_loop/speech_outcome.py` point 4). A reply whose audio streams while the
run is still going -- a long reply, a tool's narration -- had played part of
that audio before its row was written, so `ts + spoken_ms` counts it twice.
Turn 12156 (2026-10-29, 296's music reply): written 03:50:48.093 with about
23.8 s of audio, so read as ending 03:51:11.9; the Pi drained at 03:50:57.08,
14.8 s earlier. Ages read short and a window read open past its end.

THE END HE HEARD is the room's: the `body.speaker` row the brain writes on
the Pi's `speaker_report` for the run, after the device drained or was
cancelled -- the instant 260's amendment made the reply window's base
(`addressing.step_speaker_drained`, the `speaker` base). Its `ts` is the
brain's receipt, never the Pi's `frame_ts` (another host's clock,
`body/telemetry.py`'s trap 3). Where no report came, the `speech_outcome_set`
row (`mind_loop/speech_outcome.py`, at `audio.end` or the cancel) is the
gateway's end of the same audio, 1.5 to 2 s earlier: the window's `gateway`
base. Where neither row names the run (rows written before either existed, or
a store double), the row's own `ts + spoken_ms` is the one figure left, and
it is said to be that (`SOURCE_ROW`).

One helper, read by every reader of "when did the robot's line end" that took
the sum: `question_floor._age` (the reply window of 532's `spoke`, the
`replied` place 843 reads through it). Never raises; bounded reads.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from typing import Any

from ..mind_loop.speech_outcome import LEDGER_EVENT as _OUTCOME_EVENT
from ..row_keys import BODY_SPEAKER_EVENT

log = logging.getLogger("brain.social.line_end")

#: Which instant `line_end` returned.
SOURCE_SPEAKER = "speaker"
SOURCE_GATEWAY = "gateway"
SOURCE_ROW = "row"

#: The event each audio end is read from, newest first.
#: Both imported from their writers and not re-spelled.
SPEAKER_EVENT = BODY_SPEAKER_EVENT
GATEWAY_EVENT = _OUTCOME_EVENT
#: How many of an event's newest rows one read looks through for the run:
#: bounded by rows, never by time, like `l4._ledger_of_run`.
SCAN = 200


def _ledger_ts(store: Any, event: str, run_id: str) -> float | None:
    """The receipt `ts` of the newest gateway row of `event` for `run_id`."""
    from mind import common

    try:
        found = store.read_sql(
            "SELECT ts, json FROM (SELECT id, ts, json FROM ledger WHERE source = 'gateway' "
            "AND json_extract(json, '$.event') = ? ORDER BY id DESC LIMIT ?) "
            "ORDER BY id DESC", (event, SCAN))
    except Exception:  # noqa: BLE001 - an unread row is no row
        log.debug("line_end: %s unread", event, exc_info=True)
        return None
    for ts, payload in found or ():
        try:
            body = json.loads(payload) if isinstance(payload, str) else payload
        except (TypeError, ValueError):
            continue
        if isinstance(body, Mapping) and body.get("run_id") == run_id:
            return common.epoch(ts)
    return None


def row_end(row: Mapping[str, Any]) -> float | None:
    """The row's own figure, `ts + spoken_ms`: the fallback, and the sum
    845 replaces wherever the audio's own end can be read."""
    from mind import common

    stamp = common.epoch(row.get("ts"))
    if stamp is None:
        return None
    try:
        spoken = max(0.0, float(row.get("spoken_ms") or 0) / 1000.0)
    except (TypeError, ValueError):
        spoken = 0.0
    return stamp + spoken


def line_end(store: Any, row: Mapping[str, Any]) -> tuple[float | None, str]:
    """`(epoch, source)`: when the robot's line in `row` (an assistant
    `turns` row) ended, and which record said so. Never raises."""
    run_id = row.get("run_id")
    if store is not None and run_id:
        for event, source in ((SPEAKER_EVENT, SOURCE_SPEAKER),
                              (GATEWAY_EVENT, SOURCE_GATEWAY)):
            at = _ledger_ts(store, event, str(run_id))
            if at is not None:
                return at, source
    return row_end(row), SOURCE_ROW


__all__ = ["GATEWAY_EVENT", "SCAN", "SOURCE_GATEWAY", "SOURCE_ROW", "SOURCE_SPEAKER",
           "SPEAKER_EVENT", "line_end", "row_end"]
