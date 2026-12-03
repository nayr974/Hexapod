"""The hypothesis ledger: one Beta per (time-of-day, event), and an honest bar.

**BRIEF 713: AND THE BELIEFS.** The tally below is what this faculty was, and
nothing followed from it. What it holds now as BELIEFS is the WHEN/THEN
section at the end (`observe`): held from a first confirmation, weakened only
by a tested miss, shown in the Self block while its situation is present, and
a broken confident one is an event. The tally's prose below is its own.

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

from .common import (
    DEFAULT_TZ,
    HIS_SOURCES,
    StoreLike,
    append_ledger,
    as_float,
    epoch,
    is_his_words,
    iso,
    local_date,
    local_dt,
    read_room,
    read_state,
    row_writer,
    save_guarded,
)

log = logging.getLogger("mind.belief")


# ------------------------------------------------- the vocabulary it tallies
#
# BRIEF 739: moved here from `predict.py` when predict was retired; the tally
# is the one reader left.

#: `predict.py:86-89,511-527`, the forecast vocabulary the tally keeps.
EVENTS = (
    "music_start",
    "leaves_room",
    "arrives",
    "exchange",
    "desk_activity",
    "quiet",
    "drinks",
)

#: BRIEF 739 (2): EACH EVENT IS READ OFF THE ROW PERCEPTION WRITES FOR IT. The
#: 737 audit found `arrives`, `leaves_room`, `desk_activity` and `drinks` at 0
#: of 2,235 tallies: the port looked for an `event: presence` row and an
#: `action` field nothing in Hexapod writes, and read only the newest 200
#: perception rows, which `object.re_mint` alone fills in under ten minutes.
#: Now each event has its own row, read by `ledger.source = 'perception'` and
#: the indexed `$.event`, bounded to the window:
#:
#:   arrives        `person.enter`  (writer `perception.room`)
#:   leaves_room    `person.leave`  (writer `perception.room`)
#:   desk_activity  `gist_call` whose `activity` is `desk`, the gist's closed
#:                  enum (`perception/gist.py:ACTIVITY_DESK`; writer
#:                  `perception.gist`)
#:   drinks         `sev_event` whose `doing` or `text` says a drink
#:                  (`DRINK_WORDS`; writer `perception.sev`). Perception has
#:                  no drink row of its own: SEV's free text is the only
#:                  place a drink is seen, so this is a word read of it.
#:
#: An event is OBSERVABLE only when its source ran in the window, so a dark
#: room or a stopped stage is left out of the tally instead of counted as
#: "did not happen": the room row readable (or a person row in the window)
#: for arrives and leaves, a `gist_call` for desk, a `sev_call` for drinks.
PERCEPTION_SOURCE = "perception"
EV_ENTER = "person.enter"
EV_LEAVE = "person.leave"
EV_GIST = "gist_call"
GIST_DESK = "desk"
EV_SEV_CALL = "sev_call"
EV_SEV_EVENT = "sev_event"
DRINK_WORDS = frozenset({"drink", "drinks", "drinking", "drank", "sip", "sips",
                         "sipping", "sipped"})
#: Rows read per event per window: the busiest (`sev_call`) writes about 45 in
#: fifteen minutes on the live store, `gist_call` about 13.
EVENT_SCAN = 200


def _events(store: StoreLike, event: str, t0: float, t1: float) -> list[dict[str, Any]]:
    """One perception event's payloads stamped in `[t0, t1)`. Never raises."""
    try:
        rows = store.query("ledger", where={"source": PERCEPTION_SOURCE, "event": event},
                           order="id desc", limit=EVENT_SCAN)
    except Exception:  # noqa: BLE001 - a read never costs the pass
        return []
    out = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        at = epoch(payload.get("at")) or epoch(payload.get("ts")) or epoch(row.get("ts"))
        if at is not None and t0 <= at < t1:
            out.append(dict(payload))
    return out


def says_drink(payload: Mapping[str, Any]) -> bool:
    """A `sev_event` whose words name a drink. PURE."""
    import re

    words = f"{payload.get('doing') or ''} {payload.get('text') or ''}".lower()
    return bool(DRINK_WORDS & set(re.findall(r"[a-z]+", words)))


def music_starts(store: StoreLike) -> list[float]:
    """Every start of play the scrobbler kept, oldest first (Part D's `music`).

    BRIEF 653: `state.mind.music` carries no top-level `at` or `ts`; its keys
    are `day`, `last`, `last_check`, `last_skip` and `recent`. A start of play
    is a scrobble: `last.at` and each `recent[].at` are written only when a
    new track begins playing (`music.scrobble`). `last_check.at` is the
    newest READING of the zone, playing or not, and is never a start.
    """
    state = read_state(store, "mind.music") or {}
    entries = [state.get("last"), *list(state.get("recent") or [])]
    out = {
        at
        for entry in entries
        if isinstance(entry, Mapping) and (at := epoch(entry.get("at"))) is not None
    }
    return sorted(out)


def truth(store: StoreLike, t0: float, t1: float) -> tuple[set[str], tuple[str, ...]]:
    """What happened in `[t0, t1)`, and what could have been seen.

    Returns the occurred events and the *observable* vocabulary; an event
    whose source did not run is left out rather than read as "did not
    happen" (the reason `predict.py:142-174` gave, kept). `exchange` is HIS
    words on the live session (`outcomes_of`' reading, BRIEF 713), never a
    bench session's or the robot's own; `quiet` is none of the others.
    """
    occurred: set[str] = set()
    observable: list[str] = ["exchange", "quiet"]

    if _his_words_in(store, t0, t1):
        occurred.add("exchange")

    #: BRIEF 653: any start inside the window, not only the newest, so a
    #: later track scrobbled before the row is scored does not hide it.
    starts = music_starts(store)
    if starts:
        observable.append("music_start")
        if any(t0 <= at < t1 for at in starts):
            occurred.add("music_start")

    entered = _events(store, EV_ENTER, t0, t1)
    left = _events(store, EV_LEAVE, t0, t1)
    if entered or left or room_of(store, t0, t1) is not None:
        observable.extend(["arrives", "leaves_room"])
    if entered:
        occurred.add("arrives")
    if left:
        occurred.add("leaves_room")

    gists = _events(store, EV_GIST, t0, t1)
    if gists:
        observable.append("desk_activity")
        if any(g.get("ok") is not False and g.get("activity") == GIST_DESK for g in gists):
            occurred.add("desk_activity")

    drinks = [e for e in _events(store, EV_SEV_EVENT, t0, t1) if says_drink(e)]
    if drinks or _events(store, EV_SEV_CALL, t0, t1):
        observable.append("drinks")
    if drinks:
        occurred.add("drinks")

    if not occurred:
        occurred.add("quiet")
    return occurred, tuple(dict.fromkeys(observable))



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
    occurred, observable = truth(store, t0, now)
    conjectures = dict(state.get("conjectures") or {})
    marginals = dict(state.get("marginals") or {})
    for event in EVENTS:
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
    #: BRIEF 713: the same window put to the beliefs (events written by `tick`).
    #: BRIEF 739: the same reading, so an outcome the tally saw is one the
    #: beliefs saw, and one it could not see tests no belief.
    events = observe(state, {"band": bucket, "room": room_of(store, t0, now),
                             "outcomes": outcomes_from(occurred),
                             "observable": outcomes_from(observable)}, now)
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    return {
        "events": events,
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
    #: BRIEF 713: a belief first held, and a confident one broken, one row each.
    for event in out["tally"].pop("events", None) or ():
        append_ledger(store, LEDGER_SOURCE,
                      {**event, "family": FAMILY, "at": iso(now)}, writer=WRITER)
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



# ---------------------------------------------------------------- BRIEF 713
#
# A BELIEF IS WHEN A SITUATION THEN AN OUTCOME, AND IT IS WEAKENED ONLY WHEN IT
# WAS TESTED. The conjectures above are a rhythm tally: every window adds a
# success or a failure to every cell, so an hour with nobody home "fails"
# `we talk`, and nothing reads them (the console alone). A belief here is
# held from its FIRST confirmation; each ARISING of its situation is one test
# (an episode, from the window the situation is first present to the window
# it is recognisably gone): the outcome following confirms it once, the
# episode closing without it is one miss. A window whose situation cannot be
# read (the room row stale or blind) tests nothing. Time without the
# situation changes nothing, until `UNTESTED_S` has passed; then its evidence
# halves every `HALF_LIFE_S`, so its confidence drifts toward the middle and
# nothing is believed firmly for ever on old evidence. No clock drops one.
# It is never a counter that gates behaviour: it is a line in the Self block
# while its situation is present, and a BROKEN confident belief is one
# `belief.broken` ledger row the subconscious reads as a departure.

#: The bands are `BUCKETS`' names; the room is read off `room_now`.
HERE = "here"
EMPTY = "empty"
ROOMS = (HERE, EMPTY)
#: The outcomes it can recognise: his words (`common.is_his_words`, the live
#: session), a scrobbled start of play, and neither.
TALK = "talk"
MUSIC = "music"
QUIET = "quiet"
#: BRIEF 739 (2): the four the tally always named and the beliefs could not
#: see, each read off its perception row (`truth`).
ARRIVES = "arrives"
LEAVES = "leaves"
DESK = "desk"
DRINKS = "drinks"
PHRASE = {TALK: "we talk", MUSIC: "music comes on", QUIET: "it stays quiet",
          ARRIVES: "someone arrives", LEAVES: "someone leaves",
          DESK: "there's work at the desk", DRINKS: "someone has a drink"}
#: The outcomes seen as they happen; QUIET is known only when the episode
#: ends, and is the opposite of every one of these (BRIEF 739 (3)).
EVENT_OUTCOMES = (TALK, MUSIC, ARRIVES, LEAVES, DESK, DRINKS)
#: The tally's event behind each outcome (`EVENTS`).
OUTCOME_OF_EVENT = {"exchange": TALK, "music_start": MUSIC, "arrives": ARRIVES,
                    "leaves_room": LEAVES, "desk_activity": DESK, "drinks": DRINKS}
BELIEFS = "beliefs"
EPISODES = "episodes"
#: Held at first confirmation at (1 + 1) / (1 + 2) = 0.67: loosely.
PRIOR = 1.0
#: A miss on a belief held at or above this is a BROKEN belief.
CONFIDENT_AT = 0.75
#: "Untested for a long while": a week, then the evidence halves every two.
UNTESTED_S = 7 * 86400.0
HALF_LIFE_S = 14 * 86400.0
#: The newest tests kept on the belief as its evidence.
EVIDENCE_KEPT = 6
#: The room row's freshness for a window (`brain.room_sight.ROOM_FRESH_S`).
ROOM_FRESH_S = 360.0
#: His turns read per pass (a window is fifteen minutes).
TURN_SCAN = 40
HELD_EVENT = "belief.held"
#: BRIEF 739 (3): on each belief, whether it is held and, when not, the key of
#: the opposite it yields to; on the row, every held belief's words.
HELD = "held"
YIELDS_TO = "yields_to"
HELD_WORDS = "held"
BROKEN_EVENT = "belief.broken"
CONFIRMED = "confirmed"
MISSED = "missed"


def _band_names() -> tuple[str, ...]:
    return tuple(name for name, _start, _end in BUCKETS)


def situation_key(situation: Mapping[str, Any]) -> str:
    room = situation.get("room")
    return f"{situation.get('band')}|{room}" if room else str(situation.get("band"))


def belief_key(situation: Mapping[str, Any], outcome: str) -> str:
    return f"{situation_key(situation)} -> {outcome}"


def as_belief(thought: Any) -> dict[str, Any] | None:
    """A thought in the WHEN/THEN form, or None: a thought that has no
    situation the robot can recognise and no outcome it can recognise stays a
    thought and is not a belief. PURE."""
    if not isinstance(thought, Mapping):
        return None
    situation = thought.get("situation")
    outcome = thought.get("outcome")
    if not isinstance(situation, Mapping) or outcome not in PHRASE:
        return None
    band = situation.get("band")
    room = situation.get("room")
    if band not in _band_names() or (room is not None and room not in ROOMS):
        return None
    if set(situation) - {"band", "room"}:
        return None
    clean = {"band": band, **({"room": room} if room else {})}
    return {"situation": clean, "outcome": outcome}


def _loosen(b: Mapping[str, Any], now: float) -> float:
    """The factor the evidence is held at now: 1 until `UNTESTED_S` after its
    last test, then halving every `HALF_LIFE_S`. Never zero."""
    idle = float(now) - as_float(b.get("last_test"), float(now)) - UNTESTED_S
    return 1.0 if idle <= 0 else 0.5 ** (idle / HALF_LIFE_S)


def confidence(b: Mapping[str, Any], now: float) -> float:
    """How firmly it is held now, 0 to 1, the middle 0.5. PURE."""
    f = _loosen(b, now)
    c, m = as_float(b.get("confirmations")) * f, as_float(b.get("misses")) * f
    return (c + PRIOR) / (c + m + 2 * PRIOR)


def situation_clause(situation: Mapping[str, Any]) -> str:
    """The situation as a bare clause: "someone's here in the evening"."""
    band = f"in the {situation.get('band')}"
    room = situation.get("room")
    if room == HERE:
        return f"someone's here {band}"
    if room == EMPTY:
        return f"the room's empty {band}"
    return band


def situation_words(situation: Mapping[str, Any]) -> str:
    """The situation as the robot says it: "when someone's here in the evening"."""
    clause = situation_clause(situation)
    return f"when {clause}" if situation.get("room") else clause


def sentence(b: Mapping[str, Any]) -> str:
    """The belief in the robot's words: "<when>, <then>"."""
    return f"{situation_words(b.get('situation') or {})}, {PHRASE.get(b.get('outcome'), '?')}"


def _test(b: dict[str, Any], seen: str, now: float) -> None:
    f = _loosen(b, now)
    b["confirmations"] = round(as_float(b.get("confirmations")) * f, 6)
    b["misses"] = round(as_float(b.get("misses")) * f, 6)
    b["confirmations" if seen == CONFIRMED else "misses"] += 1.0
    b["last_test"] = now
    b["last_" + seen] = now
    b["evidence"] = [*list(b.get("evidence") or [])[-(EVIDENCE_KEPT - 1):],
                     {"seen": seen, "at": iso(now)}]


def _confirm(beliefs: dict[str, Any], situation: Mapping[str, Any], outcome: str,
             now: float, events: list[dict[str, Any]]) -> None:
    shaped = as_belief({"situation": situation, "outcome": outcome})
    if shaped is None:
        return
    key = belief_key(shaped["situation"], outcome)
    b = beliefs.get(key)
    if b is None:
        #: BRIEF 739 (3): not yet HELD: `_settle` decides, against its
        #: opposite, and writes the `belief.held` row when it is.
        b = {**shaped, "confirmations": 0.0, "misses": 0.0, "first_at": now, "broken": False,
             HELD: False}
        _test(b, CONFIRMED, now)
        beliefs[key] = b
        return
    b = dict(b)
    _test(b, CONFIRMED, now)
    b["broken"] = False
    beliefs[key] = b


def _miss(beliefs: dict[str, Any], key: str, now: float,
          events: list[dict[str, Any]]) -> None:
    b = dict(beliefs[key])
    before = confidence(b, now)
    _test(b, MISSED, now)
    if before >= CONFIDENT_AT and not b.get("broken"):
        b["broken"] = True
        b["broken_at"] = now
        events.append({"event": BROKEN_EVENT, "belief": key, "words": sentence(b),
                       "confidence": round(before, 4),
                       "situation": dict(b.get("situation") or {}),
                       "outcome": b.get("outcome")})
    beliefs[key] = b


def _situations(facts: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    band = facts.get("band")
    if band not in _band_names():
        return {}
    out = [{"band": band}]
    if facts.get("room") in ROOMS:
        out.append({"band": band, "room": facts["room"]})
    return {situation_key(s): s for s in out}


def _gone(situation: Mapping[str, Any], facts: Mapping[str, Any]) -> bool:
    """Recognisably absent in this window (a stale room proves nothing)."""
    if situation.get("band") != facts.get("band"):
        return True
    room = situation.get("room")
    return bool(room) and facts.get("room") in ROOMS and facts.get("room") != room


def observe(state: dict[str, Any], facts: Mapping[str, Any], now: float) -> list[dict[str, Any]]:
    """One window's facts (`band`, `room`: here, empty or None, `outcomes`)
    put to the beliefs in `state`, in place. Returns the events (held,
    broken). PURE over `state`."""
    beliefs = dict(state.get(BELIEFS) or {})
    episodes = dict(state.get(EPISODES) or {})
    events: list[dict[str, Any]] = []
    outcomes = {o for o in facts.get("outcomes") or () if o in EVENT_OUTCOMES}
    #: BRIEF 739 (2): the outcomes this window COULD have seen (their source
    #: ran). Absent means all of them, which is how a window was read before.
    seeable = facts.get("observable")
    seeable = (set(EVENT_OUTCOMES) if seeable is None
               else {o for o in seeable if o in EVENT_OUTCOMES} | outcomes)
    present = _situations(facts)
    for skey, situation in present.items():
        ep = dict(episodes.get(skey) or {"situation": situation, "since": now, "saw": [],
                                         "watched": []})
        ep["watched"] = sorted(set(ep.get("watched") or ()) | seeable)
        for outcome in sorted(outcomes):
            if outcome not in ep["saw"]:
                ep["saw"] = [*ep["saw"], outcome]
                _confirm(beliefs, situation, outcome, now, events)
        episodes[skey] = ep
    for skey, ep in list(episodes.items()):
        if skey in present or not _gone(ep.get("situation") or {}, facts):
            continue
        situation = ep.get("situation") or {}
        saw = set(ep.get("saw") or ())
        #: An episode from before 739 carries no `watched`: it saw what it
        #: could, as every episode was then read.
        watched = set(ep["watched"]) if "watched" in ep else set(EVENT_OUTCOMES)
        if not saw:
            _confirm(beliefs, situation, QUIET, now, events)
        for key, b in list(beliefs.items()):
            if situation_key(b.get("situation") or {}) != skey:
                continue
            if b.get("outcome") == QUIET and saw:
                _miss(beliefs, key, now, events)
            elif (b.get("outcome") in EVENT_OUTCOMES and b["outcome"] not in saw
                  and b["outcome"] in watched):
                _miss(beliefs, key, now, events)
        del episodes[skey]
    _settle(beliefs, now, events)
    state[BELIEFS] = beliefs
    state[EPISODES] = episodes
    state[HELD_WORDS] = held_words(state)
    return events


def _strength(b: Mapping[str, Any], now: float) -> tuple[float, float, float]:
    """What the tally says of a belief, strongest last: the episodes it was
    confirmed in, then its confidence, then its newest test. PURE.

    CONFIRMATIONS FIRST, because opposites split the episodes between them:
    an episode where something happened confirms that and misses quiet, one
    where nothing did confirms quiet. A belief is only tested from its first
    confirmation, so a quiet belief first held on the third evening carries
    no miss for the two talking evenings before it, and its confidence alone
    would put one quiet evening over two talking ones."""
    return (round(as_float(b.get("confirmations")), 6), round(confidence(b, now), 6),
            as_float(b.get("last_test")))


def opposite(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    """BRIEF 739 (3): one situation, and one outcome is QUIET while the other
    is something happening. Two things happening are not opposites. PURE."""
    if situation_key(a.get("situation") or {}) != situation_key(b.get("situation") or {}):
        return False
    pair = {a.get("outcome"), b.get("outcome")}
    return QUIET in pair and len(pair & set(EVENT_OUTCOMES)) == 1


def _settle(beliefs: dict[str, Any], now: float, events: list[dict[str, Any]]) -> None:
    """BRIEF 739 (3): TWO BELIEFS WITH ONE SITUATION AND OPPOSITE OUTCOMES ARE
    NOT BOTH HELD. The tally decides (`_strength`, ties broken by key so the
    answer is one); the weaker is kept, with its counts, and is not held, and
    names the one it yields to. A belief that BECOMES held (a new one, or one
    the tally has turned back to) is one `belief.held` row. A belief written
    before 739 has no `held` and was held, so it raises no row for being so."""
    yields: dict[str, str] = {}
    keys = sorted(beliefs)
    #: BRIEF 766 (11): A BELIEF YIELDS ONLY TO ONE THAT ENDS UP HELD. Read
    #: strongest first (the same order as before: the tally, then the key), a
    #: belief yields to the strongest opposite already held; one whose every
    #: stronger opposite itself yielded is held (talk 5, quiet 3, music 2:
    #: quiet yields to talk, music is held).
    order = sorted(keys, key=lambda key: (_strength(beliefs[key], now), key), reverse=True)
    held_now: list[str] = []
    for k in order:
        over = next((h for h in held_now if opposite(beliefs[k], beliefs[h])), "")
        if over:
            yields[k] = over
        else:
            held_now.append(k)
    for key in keys:
        b = dict(beliefs[key])
        was = bool(b.get(HELD, True))
        b[HELD] = key not in yields
        if b[HELD]:
            b.pop(YIELDS_TO, None)
        else:
            b[YIELDS_TO] = yields[key]
        if b[HELD] and not was:
            events.append({"event": HELD_EVENT, "belief": key, "words": sentence(b)})
        beliefs[key] = b


def held_words(state: Mapping[str, Any]) -> list[str]:
    """Every belief held now, in its own words, sorted. PURE."""
    beliefs = state.get(BELIEFS) if isinstance(state, Mapping) else None
    if not isinstance(beliefs, Mapping):
        return []
    return sorted(sentence(b) for b in beliefs.values()
                  if isinstance(b, Mapping) and b.get(HELD, True) and as_belief(b) is not None)


def room_of(store: StoreLike, t0: float, t1: float) -> str | None:
    """Someone here in `[t0, t1)`, the room empty, or None (unreadable)."""
    room = read_room(store)
    if not isinstance(room, Mapping):
        return None
    ts = epoch(room.get("ts"))
    if ts is None or t1 - ts > ROOM_FRESH_S or room.get("camera_ok") is False:
        return None
    if as_float(room.get("people")) > 0 or as_float(room.get("n_present")) > 0:
        return HERE
    last = epoch(room.get("last_present_ts"))
    return HERE if last is not None and last >= t0 else EMPTY


def _his_words_in(store: StoreLike, t0: float, t1: float) -> bool:
    """His words on the live session in `[t0, t1)`. Never the robot's own
    turns, an overheard line or a bench session."""
    from .interests import live_session

    try:
        rows = store.query("turns", where={"role": "user", "session_id": live_session(),
                                           "source": list(HIS_SOURCES)},
                           order="id desc", limit=TURN_SCAN)
    except Exception:  # noqa: BLE001 - a read never costs the pass
        return False
    return any((at := epoch(row.get("ts"))) is not None and t0 <= at < t1
               and is_his_words(row) for row in rows)


def outcomes_from(occurred: set[str] | tuple[str, ...]) -> set[str]:
    """The tally's events as the beliefs' outcomes (`OUTCOME_OF_EVENT`). PURE."""
    return {OUTCOME_OF_EVENT[e] for e in occurred if e in OUTCOME_OF_EVENT}


def outcomes_of(store: StoreLike, t0: float, t1: float) -> set[str]:
    """What followed in `[t0, t1)`, as the beliefs' outcomes: `truth`'s events
    (BRIEF 739: his words, a start of play, an arrival, a leave, desk work, a
    drink), one reading for the tally and the beliefs."""
    return outcomes_from(truth(store, t0, t1)[0])


def self_line(row: Mapping[str, Any] | None, *, now: float, room: str | None,
              tz: str = DEFAULT_TZ) -> str:
    """BRIEF 713 (3): one line, only for a belief whose situation is present
    now and which leans toward its outcome, marked as what it thinks."""
    beliefs = (row or {}).get(BELIEFS) if isinstance(row, Mapping) else None
    if not isinstance(beliefs, Mapping):
        return ""
    band = bucket_of(now, tz=tz)
    best: tuple[float, int, float] | None = None
    pick: Mapping[str, Any] | None = None
    for b in beliefs.values():
        if not isinstance(b, Mapping) or as_belief(b) is None or not b.get(HELD, True):
            continue
        situation = b["situation"]
        if situation.get("band") != band:
            continue
        if situation.get("room") and situation.get("room") != room:
            continue
        c = confidence(b, now)
        if c <= 0.5:
            continue
        rank = (round(c, 6), len(situation), as_float(b.get("confirmations")))
        if best is None or rank > best:
            best, pick = rank, b
    if pick is None:
        return ""
    lead = "I think" if best[0] >= CONFIDENT_AT else "I half think"
    return (f"{lead} that {sentence(pick)} -- what I think, not something I know; "
            "never tell him it as a fact or correct him with it.")


def console_line(b: Mapping[str, Any], key: str = "") -> str:
    """BRIEF 713 (4): the console's line for one belief."""
    del key
    last = as_float(b.get("last_test"))
    when = iso(last)[:16].replace("T", " ") + " UTC" if last else "never"
    confirmed = int(round(as_float(b.get("confirmations"))))
    missed = int(round(as_float(b.get("misses"))))
    return (f"WHEN {situation_clause(b.get('situation') or {})} THEN "
            f"{PHRASE.get(b.get('outcome'), '?')}: confirmed {confirmed}, "
            f"missed {missed}, last tested {when}"
            + ("; broken" if b.get("broken") else "")
            + ("" if b.get(HELD, True) else f"; not held: {b.get(YIELDS_TO)} is stronger"))


def console_detail(key: str | None, b: Mapping[str, Any], now: float) -> dict[str, Any]:
    """The belief's fields beside its line, for the console's page."""
    del key
    return {"situation": situation_clause(b.get("situation") or {}),
            "outcome": PHRASE.get(b.get("outcome"), "?"),
            "confirmations": round(as_float(b.get("confirmations")), 3),
            "misses": round(as_float(b.get("misses")), 3),
            "last_test": iso(as_float(b.get("last_test"))) if b.get("last_test") else None,
            "confidence": round(confidence(b, now), 3),
            "broken": bool(b.get("broken")),
            "held": bool(b.get(HELD, True)), "yields_to": b.get(YIELDS_TO)}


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
    "ARRIVES",
    "BROKEN_EVENT",
    "CONFIDENT_AT",
    "DESK",
    "DRINKS",
    "DRINK_WORDS",
    "EVENTS",
    "HELD",
    "HELD_WORDS",
    "LEAVES",
    "OUTCOME_OF_EVENT",
    "YIELDS_TO",
    "held_words",
    "music_starts",
    "opposite",
    "outcomes_from",
    "says_drink",
    "truth",
    "EMPTY",
    "HALF_LIFE_S",
    "HELD_EVENT",
    "HERE",
    "MUSIC",
    "PHRASE",
    "QUIET",
    "TALK",
    "UNTESTED_S",
    "as_belief",
    "belief_key",
    "confidence",
    "console_detail",
    "console_line",
    "observe",
    "self_line",
    "sentence",
    "situation_clause",
    "situation_words",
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
