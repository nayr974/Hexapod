"""BRIEF 720 (c): his correction of a sighting closes it for the exchange.

Live 2026-12-01 01:58Z: "Hey. Back from eating and brushing your teeth, I
see." -- "Why do you think I was brushing my teeth?" -- and the next reply
was built over the same camera lines, the misread toothbrush still among
them. This reads the session's last few rows and, for each line of the
robot's that he answered with a correction (`sighting.corrected`: his words
deny or question it, and the line shares a content word with a camera line it
was shown), closes the camera lines it was shown that share those words, and
the words themselves, so their neighbours in meaning close too. The frame then
drops them (`blocks.render_room`, `blocks.pick_noticed`) and the turn_request
row records what was closed (`rows.TURN_REQUEST_SIGHTINGS`).

WHAT IT WAS SHOWN is read back from the robot's own turn_request row: the
scene events' ledger ids (`sightings.happening_ids`, logged from 720 on) and
the Just-noticed line's text. A row from before 720 carries no ids, and then
his words stand in for what was shown (`sighting.corrected`'s fallback).

STATELESS: nothing is written. "For the exchange" is the session's last
`ROWS_BACK` rows inside `WINDOW_S` of the newest of them -- the Just-noticed
line's own age bound, past which nothing it closed could ride again anyway.
Read on a worker thread (`LiveBlockSource.take_ahead`); never raises.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from ..context import sighting
from ..context.blocks import NOTICED_MAX_AGE_S

log = logging.getLogger(__name__)

ROWS_BACK = 8
WINDOW_S = NOTICED_MAX_AGE_S
REQUESTS_BACK = 40
HIS_SOURCES = frozenset({"voice", "web"})
EMPTY: Mapping[str, Any] = {"ids": (), "stems": (), "by": ()}


def _shown(store: Any, run_id: str) -> tuple[list[tuple[int, str]], str]:
    """The scene events (ledger id, text) and the noticed text the reply of
    `run_id` was shown, from its first turn_request row."""
    from ..turn.rows import TURN_REQUEST_EVENT, TURN_REQUEST_NOTICED, TURN_REQUEST_SIGHTINGS

    rows = store.query("ledger", where={"source": "gateway", "event": TURN_REQUEST_EVENT},
                       order="id desc", limit=REQUESTS_BACK)
    for row in rows or ():
        body = row.get("json") or {}
        if body.get("run_id") != run_id or body.get("request_index") != 1:
            continue
        noticed = body.get(TURN_REQUEST_NOTICED) or {}
        ids = [int(i) for i in ((body.get(TURN_REQUEST_SIGHTINGS) or {})
                                .get("happening_ids") or ()) if isinstance(i, int)]
        events: list[tuple[int, str]] = []
        if ids:
            for ev in store.query("ledger", where={"id": ids}) or ():
                events.append((int(ev["id"]), str((ev.get("json") or {}).get("text") or "")))
        return events, str(noticed.get("text") or "")
    return [], ""


#: BRIEF 726: how many of the answer judgement's rows are read for denials.
DENIALS_BACK = 20


def denials(store: Any) -> frozenset[int]:
    """BRIEF 726 ruling (1): his turns the answer judgement found DENYING the
    premise of a question asked him (`curiosity_answers`' `denied`)."""
    from ..mind_loop import curiosity_answers as answers

    try:
        rows = store.query("ledger", where={"source": answers.LEDGER_SOURCE,
                                            "event": answers.LEDGER_EVENT},
                           order="id desc", limit=DENIALS_BACK) or ()
    except Exception:  # noqa: BLE001
        log.warning("sight_close: the denials were not read", exc_info=True)
        return frozenset()
    return frozenset(int(b["turn"]) for r in rows
                     if isinstance(b := (r.get("json") or {}), Mapping) and b.get("denied")
                     and isinstance(b.get("turn"), int))


def reads(store: Any, *, session_id: str, user_text: str = "") -> Mapping[str, Any]:
    """`{"ids", "stems", "by"}`: the scene events closed, the words closed and
    the robot's lines whose correction closed them; `EMPTY` for none."""
    from mind.common import epoch

    try:
        rows = list(reversed(store.query("turns", where={"session_id": str(session_id or "")},
                                         order="id desc", limit=ROWS_BACK) or ()))
        if not rows:
            return EMPTY
        newest = epoch(rows[-1].get("ts"))
        seq: list[tuple[str, Mapping[str, Any]]] = []
        for row in rows:
            at = epoch(row.get("ts"))
            if newest is not None and at is not None and newest - at > WINDOW_S:
                continue
            if row.get("role") == "assistant" and row.get("speech_outcome") in (None, "spoken"):
                seq.append(("robot", row))
            elif row.get("role") == "user" and row.get("source") in HIS_SOURCES:
                seq.append(("his", row))
        words = str(user_text or "").strip()
        if words and not (seq and seq[-1][0] == "his"
                          and str(seq[-1][1].get("text") or "").strip() == words):
            seq.append(("his", {"text": words}))
        ids: set[int] = set()
        stems: set[str] = set()
        by: list[int] = []
        denied = denials(store)
        for (who, line), (nxt, his) in zip(seq, seq[1:], strict=False):
            if who != "robot" or nxt != "his":
                continue
            events, noticed = _shown(store, str(line.get("run_id") or "")) \
                if line.get("run_id") else ([], "")
            shown = [t for _, t in events] + ([noticed] if noticed else [])
            #: BRIEF 726 ruling (1): HIS PREMISE-DENIAL of a question the line
            #: asked (the answer judgement's `denied`) is a correction of what
            #: it saw, whatever words he used ("it's a rocket").
            if not (sighting.corrected(his.get("text"), line.get("text"), shown)
                    or his.get("id") in denied):
                continue
            closed = sighting.closing_stems(line.get("text"), shown, his=his.get("text"))
            stems |= closed
            ids |= {i for i, t in events if sighting.overlaps(t, closed)}
            if isinstance(line.get("id"), int):
                by.append(int(line["id"]))
        if not stems and not ids:
            return EMPTY
        return {"ids": tuple(sorted(ids)), "stems": tuple(sorted(stems)), "by": tuple(by)}
    except Exception:  # noqa: BLE001 - nothing closed is the honest fallback
        log.warning("sight_close: the exchange was not read", exc_info=True)
        return EMPTY


__all__ = ["DENIALS_BACK", "EMPTY", "ROWS_BACK", "WINDOW_S", "denials", "reads"]
