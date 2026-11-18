"""The hypothesis ledger: one Beta per (time-of-day, event), and an honest bar.

`docs/rules/mind-faculties.md` s10.4 (`beliefs.py`, `inner_voice.py:920-924`).
No model runs here. Every 900 s the faculty tiles one window of the predict
vocabulary, adds a success or a failure to a Beta per `<bucket>:<event>` and a
marginal per event, and asks whether any cell has earned a sentence.

**It is measured inert, and it ships anyway.** arch.md, quoted in the rules:
"under these constants nothing graduates on realistic behavior (best in-gate
edge ~= 0.068 vs the 0.25 bar)", and the port note is "Honest but inert; the
rewrite can keep it as a ledger only". So the graduation rule is implemented
exactly as written and tested against a *fixture* -- a store hand-built to sit
just over the bar -- because the only alternative is a rule with no test and
the extraction's own measurement says live data will not produce one.

The base band `[0.02, 0.30]` is the reason the bar is never met and the reason
it is right: 2026-07-03, it "excludes the tautologies (desk_activity ~0.40 /
quiet ~0.60, the only cells that ever cleared MARGIN)". The decay is
mean-preserving on purpose (2026-07-03): "edges hold, n shrinks, so the store
stops freezing".
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import date
from typing import Any

from . import predict
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    iso,
    local_date,
    local_dt,
    read_state,
    row_writer,
    save_guarded,
)

log = logging.getLogger("mind.belief")

WRITER = "mind.belief"
STATE = "mind.belief"
#: Migration 0008 gave this faculty its own `ledger.source`, spelled exactly
#: as the faculty name; the `family` field stays in the payload.
LEDGER_SOURCE = "belief"
FAMILY = "belief"

#: `inner_voice.py:434-438,509-510,920-924`: the refractory is one tally
#: window, so a pass that fires late still tiles.
REFRACTORY_S = 900.0
OFFSET_S = 600.0
#: **BRIEF 332, 2026-10-30: ON. It was `False` until then and the PASS half
#: had never executed in 53 days.** The old comment read: "Code default False
#: (`iv_hypothesis_ledger`); arch.md s3.9 names Loom, Reverie and
#: Preoccupation as having earned voice paths and NOT this one, so the live
#: value the rules record is the code default: off." Kept, because the
#: reading was right and only the authority over it changed: Ryan's decision
#: 83, "There should be no hard gate on inner life ... only triggers and
#: pressure". What 263 measured is the state this ends -- the NIGHTLY half
#: live 44 of 44 nights with `cells: 0`, the PASS half with no
#: `last_tally_at` at all and `outcomes.belief = {"knob off": 2}`.
#:
#: **AND THE SECOND REASON IT WAS OFF STILL STANDS, UNCHANGED.** Graduation
#: is measured inert under these constants (module docstring; best in-gate
#: edge ~0.068 against the 0.25 bar), so switching this on buys a LEDGER and
#: not a voice: cells that earn, a marginal per event, and almost certainly
#: nothing that ever graduates. That is the whole of what 332 turns on, and
#: the honest expectation for the first live week is conjectures with
#: `status: earning` and an empty `graduated` list. Nothing here moves the
#: bar; moving it would be a separate decision with its own measurement.
#:
#: `BRAIN_MIND_BELIEF` keeps its ALLOWLIST form, so `=0` is the way back.
#: Driven before it was flipped, end to end through the real `reflective`
#: harness over a real store, in
#: `tests/rules/test_332_the_two_built_off_faculties_run.py` -- and that arm
#: needs no model double of any kind, because no model runs here. The cost
#: is one deterministic pass per 900 s under `mind_belief`'s existing 30 s
#: `wall_cap_s`: no tier, no engine time, no Tier A, whatever brief 332's own
#: prose says.
ENABLED_DEFAULT = True

#: `predict.py:92-105`: "the ONE new closed-grammar predicate axis".
BUCKETS = (
    ("morning", 5, 11),
    ("afternoon", 12, 16),
    ("evening", 17, 21),
    ("night", 22, 4),
)
#: `beliefs.py:31,79-111`: one 900 s window per pass, skip under 450 s,
#: windows tile -- "anti double-count on a post-restart re-fire".
WINDOW_S = 900.0
MIN_GAP_S = 450.0
#: `beliefs.py:32-39,114-151`: the graduation bar.
MIN_SAMPLES = 48
MARGIN = 0.25
BASE_LO, BASE_HI = 0.02, 0.30
#: `beliefs.py:35,134-140`: "a graduate can still die", and this arm is not
#: gated by the base band.
DEMOTE_BELOW = 0.15
#: `beliefs.py:36,159-189`: once per calendar date, mean-preserving.
DECAY = 0.98

EARNING = "earning"
GRADUATED = "graduated"

#: The verdict's phrase per event. `beliefs.py:114-151` renders "In the
#: <bucket>, <phrase> usually|rarely (seen a/n; base b%)"; the vocabulary is
#: predict's (`predict.py:86-89`) and the phrases are this port's wording,
#: recorded as new text -- the RRRobot strings are in a file the extraction
#: did not carry.
PHRASES = {
    "music_start": "music starts",
    "leaves_room": "he leaves the room",
    "arrives": "someone arrives",
    "exchange": "we talk",
    "desk_activity": "there's desk activity",
    "quiet": "it stays quiet",
    "drinks": "he drinks something",
}


def bucket_of(now: float, *, tz: str = DEFAULT_TZ) -> str:
    """`predict.py:92-105`: the four buckets, the night one wrapping."""
    hour = local_dt(now, tz).hour
    for name, start, end in BUCKETS:
        if start <= end:
            if start <= hour <= end:
                return name
        elif hour >= start or hour <= end:
            return name
    return "night"


def load(store: StoreLike) -> dict[str, Any]:
    state = read_state(store, STATE) or {}
    state.setdefault("conjectures", {})
    state.setdefault("marginals", {})
    return state


#: **THE SENTENCE FIELD, AND BELIEF IS THE ONE THAT NEEDS A FALLBACK.** A
#: conjecture carries no `verdict` until it graduates (`:225` fills it,
#: `:216` clears it on demotion), so this module has always rendered an
#: un-graduated cell as its KEY -- `graduations()` did it inline. That
#: expression now has ONE owner, `cell_sentence()` below, which both
#: `graduations()` and the console call rather than spelling it twice.
SENTENCE_FIELD = "verdict"


def cell_sentence(cell: Mapping[str, Any], key: str) -> str:
    """A conjecture's sentence: its verdict, or its key until it graduates.

    **262 amendment.** This was `str(cell.get("verdict") or key)` written out
    at `graduations()` and nowhere else, which made it unavailable to the
    console -- so the console had no way to render an un-graduated cell and
    would have shown a blank line for every conjecture still earning. Lifted
    here so the two readers cannot drift: the console asserts equality with
    this function rather than reproducing the `or`.
    """
    return str(cell.get("verdict") or key)


def cell_key(bucket: str, event: str) -> str:
    return f"{bucket}:{event}"


@row_writer
def tally(store: StoreLike, now: float, *, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """`beliefs.py:31,79-111`: one tiling window, one update per event.

    "window = [max(now-900, last), now] so windows tile; bucket taken at
    window start" -- the bucket is the window's, not the pass's, so a pass
    that fires at 05:02 for a window that began at 04:47 tallies it as night.
    """
    state = load(store)
    last = as_float(state.get("last_tally_at"), 0.0)
    if last and now - last < MIN_GAP_S:
        return {"skipped": f"only {now - last:.0f} s since the last tally"}
    t0 = max(now - WINDOW_S, last) if last else now - WINDOW_S
    bucket = bucket_of(t0, tz=tz)
    occurred, observable = predict.truth(store, t0, now)
    conjectures = dict(state.get("conjectures") or {})
    marginals = dict(state.get("marginals") or {})
    for event in predict.EVENTS:
        if event not in observable:
            continue
        hit = event in occurred
        marginal = dict(marginals.get(event) or {"occ": 0.0, "tot": 0.0})
        marginal["tot"] = as_float(marginal.get("tot")) + 1.0
        if hit:
            marginal["occ"] = as_float(marginal.get("occ")) + 1.0
        marginals[event] = marginal
        key = cell_key(bucket, event)
        cell = dict(conjectures.get(key) or {"alpha": 0.0, "beta": 0.0, "status": EARNING})
        cell["alpha"] = as_float(cell.get("alpha")) + (1.0 if hit else 0.0)
        cell["beta"] = as_float(cell.get("beta")) + (0.0 if hit else 1.0)
        cell["last"] = now
        conjectures[key] = cell
    state["conjectures"] = conjectures
    state["marginals"] = marginals
    state["last_tally_at"] = now
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    return {
        "bucket": bucket,
        "t0": t0,
        "t1": now,
        "occurred": sorted(occurred),
        "observable": list(observable),
    }


def stats(cell: Mapping[str, Any], marginal: Mapping[str, Any]) -> dict[str, float]:
    alpha, beta = as_float(cell.get("alpha")), as_float(cell.get("beta"))
    samples = alpha + beta
    tot = as_float(marginal.get("tot"))
    return {
        "alpha": alpha,
        "beta": beta,
        "samples": samples,
        "cond": (alpha / samples) if samples else 0.0,
        "base": (as_float(marginal.get("occ")) / tot) if tot else 0.0,
    }


def verdict_text(bucket: str, event: str, s: Mapping[str, float]) -> str:
    """`beliefs.py:114-151`: "In the <bucket>, <phrase> usually|rarely
    (seen a/n; base b%)"."""
    phrase = PHRASES.get(event, event)
    lean = "usually" if s["cond"] > s["base"] else "rarely"
    return (
        f"In the {bucket}, {phrase} {lean} "
        f"(seen {int(s['alpha'])}/{int(s['samples'])}; base {round(s['base'] * 100)}%)"
    )


@row_writer
def review(store: StoreLike, now: float) -> dict[str, Any]:
    """`beliefs.py:32-39,114-151`: graduate, then `:35,134-140`: demote.

    Graduation needs all three: `samples >= 48`, `|cond - base| >= 0.25`, and
    a base inside `[0.02, 0.30]`. Demotion needs only `|edge| < 0.15` -- "not
    gated by the base band", because a graduate whose edge collapsed is wrong
    whatever its base does.
    """
    state = load(store)
    conjectures = dict(state.get("conjectures") or {})
    marginals = state.get("marginals") or {}
    graduated: list[str] = []
    demoted: list[str] = []
    for key, raw in conjectures.items():
        cell = dict(raw)
        bucket, _, event = key.partition(":")
        s = stats(cell, marginals.get(event) or {})
        edge = abs(s["cond"] - s["base"])
        if cell.get("status") == GRADUATED:
            if edge < DEMOTE_BELOW:
                cell["status"] = EARNING
                cell["pre_demotion_verdict"] = cell.get("verdict")
                cell["pre_demotion_tilt"] = round(s["cond"] - s["base"], 4)
                cell["pre_demotion_edge"] = round(edge, 4)
                cell["verdict"] = None
                cell["demoted_at"] = now
                demoted.append(key)
        elif (
            s["samples"] >= MIN_SAMPLES
            and edge >= MARGIN
            and BASE_LO <= s["base"] <= BASE_HI
        ):
            cell["status"] = GRADUATED
            cell["verdict"] = verdict_text(bucket, event, s)
            cell["graduated_at"] = now
            graduated.append(key)
        conjectures[key] = cell
    state["conjectures"] = conjectures
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    for key in graduated:
        append_ledger(
            store,
            LEDGER_SOURCE,
            {
                "event": "belief_graduated",
                "family": FAMILY,
                "cell": key,
                "verdict": conjectures[key].get("verdict"),
                "at": iso(now),
            },
            writer=WRITER,
        )
    for key in demoted:
        append_ledger(
            store,
            LEDGER_SOURCE,
            {"event": "belief_demoted", "family": FAMILY, "cell": key, "at": iso(now)},
            writer=WRITER,
        )
    return {"graduated": graduated, "demoted": demoted}


def graduations(store: StoreLike, day: str) -> list[str]:
    """Today's verdicts. `correspond.py:100-105` lists them as candidates."""
    out = []
    for key, cell in (load(store).get("conjectures") or {}).items():
        if cell.get("status") != GRADUATED:
            continue
        at = cell.get("graduated_at")
        if at is not None and local_date(as_float(at)) == day:
            out.append(cell_sentence(cell, key))
    return out


def tick(store: StoreLike, now: float, *, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """One pass: tally, then review. Deterministic, no model call."""
    out: dict[str, Any] = {"faculty": "belief", "tally": tally(store, now, tz=tz)}
    if "skipped" in out["tally"]:
        return out
    out.update(review(store, now))
    append_ledger(
        store,
        LEDGER_SOURCE,
        {"event": "reflective_pass", "family": FAMILY, "ts": now, "at": iso(now),
         **{k: v for k, v in out.items() if k != "faculty"}},
        writer=WRITER,
    )
    return out


@row_writer
def decay_once(store: StoreLike, day: str) -> dict[str, Any]:
    """`beliefs.py:36,159-189`: x0.98 on every alpha, beta, occ and tot, once
    per calendar date. "mean-preserving; edges hold, n shrinks, so the store
    stops freezing"."""
    state = load(store)
    if state.get("last_decay_date") == day:
        return {"skipped": f"already decayed for {day}"}
    for cell in (state.get("conjectures") or {}).values():
        for field_name in ("alpha", "beta"):
            cell[field_name] = round(as_float(cell.get(field_name)) * DECAY, 6)
    for marginal in (state.get("marginals") or {}).values():
        for field_name in ("occ", "tot"):
            marginal[field_name] = round(as_float(marginal.get(field_name)) * DECAY, 6)
    state["last_decay_date"] = day
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    return {"decayed": day, "cells": len(state.get("conjectures") or {})}


def nightly(store: StoreLike, digest_ctx: Any, day: date) -> dict[str, Any]:
    """The nightly decay, stamped with the **target** date (D2, D3).

    `last_decay_date` is the target day's, not the wall clock's, so a window
    that catches up two nights later decays once per day it is catching up on
    rather than once for the night it happens to be running.
    """
    row = _stamp_nightly(store, day, decay_once(store, day.isoformat()))
    append_ledger(
        store, LEDGER_SOURCE, {"event": "reflective_nightly", "family": FAMILY, **row},
        writer=WRITER,
    )
    return row


@row_writer
def _stamp_nightly(store: StoreLike, day: date, result: Mapping[str, Any]) -> dict[str, Any]:
    """The night's decay and graduations on the row (BRIEF 552: one guarded write)."""
    state = load(store)
    row = {
        "date": day.isoformat(),
        **result,
        "graduated": [
            k for k, c in (state.get("conjectures") or {}).items()
            if c.get("status") == GRADUATED
        ],
    }
    state["last_nightly"] = row
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    return row


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap: it ran on an inner-voice daemon
    #: thread with none at all (s10's 900 s, inner_voice.py:434-438, is the
    #: tally window and the refractory, not a kill). 60 s is this pass's number.
    register(
        # No model call: the night's pass is the 0.98 decay. Tier and priority
        # are the window's defaults and are never used.
        Faculty(name="belief", run=nightly, timeout_s=60.0)
    )


__all__ = [
    "BASE_HI",
    "BASE_LO",
    "BUCKETS",
    "DECAY",
    "DEMOTE_BELOW",
    "EARNING",
    "ENABLED_DEFAULT",
    "GRADUATED",
    "MARGIN",
    "MIN_GAP_S",
    "MIN_SAMPLES",
    "OFFSET_S",
    "PHRASES",
    "REFRACTORY_S",
    "STATE",
    "WINDOW_S",
    "bucket_of",
    "cell_key",
    "decay_once",
    "graduations",
    "load",
    "nightly",
    "register_faculties",
    "review",
    "stats",
    "tally",
    "tick",
    "verdict_text",
]
