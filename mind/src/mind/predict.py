"""Predict: a fifteen-minute forecast, scored against the rhythm null.

`docs/rules/mind-faculties.md` s9 (`predict.py`), with `mind-affect.md` rules
162-164 for the null and the consume gate. The whole faculty is one sentence:
*every five minutes, while someone is here, guess what happens in the next
fifteen minutes, and keep score against a forecaster that only knows what this
house usually does.*

**The null it scores against is `mind.rhythm.null_probabilities`** -- task 14
Part A's explicit definition of it, and nothing here re-derives a probability
of its own. Rule 162 is the formula; the port's docstring in `rhythm.py` says
why it had to be *stated*: in RRRobot `_expected_coarse` never returned
`heard_per_hr`, so `exchange` was the constant 0.25 by omission, and a Brier
comparison against a forecaster that is partly an accident means nothing.
`HEARD_PER_HR_NULL = 0.5` reproduces the same 0.25 by decision.

**The gate.** `REWRITE-PLAN.md` 6.4 as corrected by discrepancy D7: "'Brier
scoring against the rhythm null' is correct; 'gated by it' is not what the
code does" -- in RRRobot `consume_eligible` was advisory and the
`predict_consume` knob alone decided. The port makes the gate real, which is
what 6.4 says and what rule 164 states: `rhythm.consumes(n, llm, null,
knob=...)` is `knob AND n_scored >= 100 AND llm_brier < null_brier`. When the
knob is on and the skill test fails, `below_skill_gate` is recorded on the
consumable, verbatim from `predict.py:346-432`, so the advisory the old code
kept is still there -- it just no longer opens the door on its own.

**Where the rows live.** `state/predictions.jsonl` (ring 4000) and
`state/prediction_consume_log.jsonl` (ring 4000) are JSONL ledgers, and the
store contract replaces those with `ledger` rows. The *open* forecasts -- at
most a handful, since a 900 s horizon at a 300 s cadence leaves three -- and
the skill summary stay in `state`, because scoring mutates them and `ledger`
is append-only. `KEEP_ROWS = 4000` is recorded and not implemented: the brain
never prunes `ledger` (store contract rule 2), the same ruling `rhythm.py`
records for its own rotation constant.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from . import residents, rhythm
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    clamp,
    epoch,
    iso,
    local_dt,
    read_room,
    read_state,
    row_writer,
    save_guarded,
    spelled,
    truncate,
)

log = logging.getLogger("mind.predict")

WRITER = "mind.predict"
STATE = "mind.predict"
#: Migration 0008 gave this faculty its own `ledger.source`, spelled exactly
#: as the faculty name; the `family` field stays in the payload.
LEDGER_SOURCE = "predict"
FAMILY = "predict"

#: `predict.py:86-89,511-527`. `music_stop` was removed 2026-06-12 ("the
#: scrobbler logs track CHANGES, not stops"); `verb:ACTION:OBJECT` collapsed to
#: `desk_activity` 2026-06-13 ("reached_for:mug alone was 70% of windows");
#: `drinks` was un-collapsed 2026-07-02 ("the belief tally needed a mid-rate
#: embodied event"). Anything outside this set is dropped at parse.
EVENTS = (
    "music_start",
    "leaves_room",
    "arrives",
    "exchange",
    "desk_activity",
    "quiet",
    "drinks",
)

#: `predict.py:39`: 15-minute forecasts (2026-06-12).
HORIZON_S = 900.0
#: `predict.py:40,520`: "hedging is punished by Brier anyway".
P_FLOOR, P_CEIL = rhythm.P_FLOOR, rhythm.P_CEIL
#: `predict.py:42,223-234,438-445`: "no predictions of an empty room".
ROOM_FRESH_S = 60.0
PERSON_EVENT_S = 1800.0
#: `predict.py:43,446-476`: the digest. "inputs are deterministic digests only,
#: NEVER its own prior predictions (loop-safety)".
MUSIC_RECENT_S = 2700.0
DIGEST_EVENTS = 12
ENGAGEMENT_FRESH_S = 120.0
DIGEST_CURIOSITIES = 2
#: `predict.py:912-914`: the LAN Qwen path, which 6.4 maps to Tier B.
MAX_TOKENS = 120
TIMEOUT_S = 8.0
ATTEMPTS = 1
TIER = "b"
PRIORITY = 1
#: `predict.py:44-45,268-322`: the scoring window.
HISTORY_WINDOW = 400
#: `predict.py:33-37`: the two rings. Recorded, not implemented -- the store
#: never prunes `ledger` (contract rule 2), as `rhythm.ROTATE_KEEP_LINES` is.
KEEP_ROWS = 4000
#: `predict.py:58-66,252-265`: the surprise exclusions. 2026-06-25:
#: "desk_activity + arrives were 78% of surfaced surprises (~17/day over 12d)
#: but aren't experientially surprising in a continuously-present household".
SURPRISE_AT_OR_BELOW = 0.05
SURPRISE_QUIET_AT = 0.8
SURPRISE_NEVER = frozenset({"quiet", "desk_activity", "arrives", "drinks"})
SURPRISES_KEPT = 5
#: `predict.py:56-57,67,69,346-432`: consumption.
SURPRISE_FRESH_S = 360.0
LIKELY_NEXT_AT = 0.6
LIKELY_NEXT_NEVER = frozenset({"quiet", "desk_activity"})
OFFER_AT = 0.7
OFFER_EVENT = "music_start"
OFFER_ACTION = "music_pick"
OFFER_ENGAGEMENT = "receptive"
OFFER_FRESH_S = 120.0
#: `predict.py:142-174`: the ground-truth actions that read as desk activity,
#: and the one that also reads as a drink.
DESK_ACTIONS = frozenset({"reached_for", "drank", "ate", "touched", "picked_up", "placed_down"})
DRINK_ACTION = "drank"


# ------------------------------------------------------------------- gate


@dataclass(frozen=True)
class Gate:
    open: bool
    why: str


def gate(store: StoreLike, now: float) -> Gate:
    """`predict.py:42,223-234,438-445`: "no predictions of an empty room".

    Open when the room row is fresh (<= 60 s), the camera is up and an
    identity is present, or when a person event with an identity landed in the
    last 1,800 s. Note the freshness window: 60 s here against the presence
    gate's 360 s (`IV:103-122`) -- a forecast is a claim about the next
    quarter hour and is held to the tighter read.
    """
    payload = read_room(store)
    if isinstance(payload, Mapping):
        ts = epoch(payload.get("ts"))
        fresh = ts is not None and now - ts <= ROOM_FRESH_S
        identities = as_int(payload.get("people")) + len(list(payload.get("names") or []))
        if fresh and payload.get("camera_ok") is not False and identities > 0:
            return Gate(True, "present")
    if person_event_at(store, now) is not None:
        return Gate(True, "a person event within 1800 s")
    return Gate(False, "no one present")


def person_event_at(store: StoreLike, now: float) -> float | None:
    """The newest identified person event inside `PERSON_EVENT_S`, or None."""
    for row in _perception(store, limit=40):
        payload = row.get("json")
        if not isinstance(payload, Mapping) or not payload.get("identity"):
            continue
        ts = epoch(payload.get("at")) or epoch(row.get("ts"))
        if ts is not None and 0 <= now - ts <= PERSON_EVENT_S:
            return ts
    return None


def _perception(store: StoreLike, limit: int = 200) -> list[dict[str, Any]]:
    try:
        return list(store.query("ledger", where={"source": "perception"}, order="id desc",
                                limit=limit))
    except Exception:  # noqa: BLE001
        return []


# ----------------------------------------------------------------- digest


@dataclass
class Forecast:
    """One row of `state/predictions.jsonl`, before it is scored."""

    id: str
    ts: float
    t0: float
    t1: float
    cell: str
    p: dict[str, float]
    null: dict[str, float]
    observable: tuple[str, ...] = EVENTS
    why: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "ts": self.ts,
            "at": iso(self.ts),
            "t0": self.t0,
            "t1": self.t1,
            "cell": self.cell,
            "p": dict(self.p),
            "null": dict(self.null),
            "observable": list(self.observable),
            "why": self.why,
        }


def digest(store: StoreLike, now: float, *, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """`predict.py:43,446-476`, field for field.

    "local time, present, music (scrobble within 45 min), last 12 events,
    rhythm baseline for the half-hour, engagement state (<=120 s), up to 2 open
    curiosities" -- and, by the same line's reason, never a prior prediction of
    its own: "inputs are deterministic digests only, NEVER its own prior
    predictions (loop-safety)".
    """
    when = local_dt(now, tz)
    baseline = read_state(store, rhythm.BASELINE_STATE) or rhythm.empty_baseline()
    cell = rhythm.cell_key(now, tz=tz)
    observed = _observed(store, now, tz=tz)
    events = [
        truncate((r.get("json") or {}).get("text") or (r.get("json") or {}).get("event"), 90)
        for r in _perception(store, limit=DIGEST_EVENTS)
    ]
    curiosities = [
        truncate(row.get("question"), 90)
        #: BRIEF 648: the live rows, by key as before, not the whole ledger.
        for _key, row in residents.read_live_curiosities(store)
        if row.get("status") in (None, "open", "pursuing")
    ][:DIGEST_CURIOSITIES]
    engagement = read_state(store, "mind.engagement") or {}
    engagement_ts = epoch(engagement.get("at")) or as_float(engagement.get("ts"), 0.0)
    return {
        "local_time": when.strftime("%a %H:%M"),
        "present": observed.present,
        "music": observed.music_recent,
        "events": [e for e in events if e][:DIGEST_EVENTS],
        "cell": cell,
        "expected": rhythm.expected_for(baseline, cell),
        "engagement": (
            engagement.get("state") if now - engagement_ts <= ENGAGEMENT_FRESH_S else None
        ),
        "curiosities": curiosities,
    }


def _observed(store: StoreLike, now: float, *, tz: str = DEFAULT_TZ) -> rhythm.Observed:
    """One `observe`, rhythm's (rule 163's port note: "re-derive to one")."""
    room = read_room(store)
    return rhythm.observe(
        room,
        now,
        identities_present=rhythm.identities_in(room),
        last_music_at=last_music_at(store),
        utterance_ts=utterance_ts(store),
    )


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


def last_music_at(store: StoreLike) -> float | None:
    """When the scrobbler last saw a track start (the newest of `music_starts`)."""
    starts = music_starts(store)
    return starts[-1] if starts else None


def utterance_ts(store: StoreLike, limit: int = 60) -> list[float]:
    """The mined utterance timestamps (`brain.mind_loop.residents`' state row)."""
    state = read_state(store, "mind.utterances") or {}
    out = []
    for item in list(state.get("items") or [])[-limit:]:
        ts = as_float(item.get("ts"), 0.0)
        if ts:
            out.append(ts)
    return out


# ----------------------------------------------------------------- prompt

SYSTEM = (
    #: BRIEF 613: the horizon and the odds' range are the ones the score and
    #: the clamp apply, read.
    f"You forecast what happens in a home in the next {spelled(HORIZON_S / 60)} "
    "minutes. You are "
    "given a deterministic digest of the room and the baseline odds this house "
    f"usually runs at. Answer with a probability between {P_FLOOR:g} and {P_CEIL:g} for each "
    "event you have a reason to move. START from the baseline odds and move UP "
    "or DOWN ONLY when a specific fact in the digest gives a concrete reason. "
    "Never invent an event outside the list."
)


def prompt(digest_row: Mapping[str, Any], null: Mapping[str, float]) -> str:
    """`predict.py:479-506`: the null's odds are given as the prior."""
    lines = [f"TIME: {digest_row.get('local_time')}"]
    lines.append(f"PRESENT: {digest_row.get('present')}")
    lines.append(f"MUSIC: {'playing recently' if digest_row.get('music') else 'none'}")
    if digest_row.get("engagement"):
        lines.append(f"ENGAGEMENT: {digest_row['engagement']}")
    for event in digest_row.get("events") or []:
        lines.append(f"RECENT: {event}")
    for question in digest_row.get("curiosities") or []:
        lines.append(f"OPEN QUESTION: {question}")
    lines.append("BASELINE ODDS (start here):")
    for event in EVENTS:
        lines.append(f"  {event}: {null.get(event, P_FLOOR):.2f}")
    return "\n".join(lines)


SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        event: {"type": "number", "minimum": 0.0, "maximum": 1.0} for event in EVENTS
    },
}


def parse(reply: Mapping[str, Any] | None, null: Mapping[str, float]) -> dict[str, float]:
    """`predict.py:86-89,511-527`: unknown keys dropped, every value clamped.

    An event the model did not answer for keeps the null's own probability:
    the prompt says "START from them", so silence is agreement, not zero.
    """
    out = dict(null)
    if not isinstance(reply, Mapping):
        return {k: round(clamp(v, P_FLOOR, P_CEIL), 2) for k, v in out.items()}
    for key, value in reply.items():
        if key not in EVENTS:
            continue
        try:
            out[key] = float(value)
        except (TypeError, ValueError):
            continue
    return {k: round(clamp(as_float(v, P_FLOOR), P_FLOOR, P_CEIL), 2) for k, v in out.items()}


# ------------------------------------------------------------ ground truth


def truth(store: StoreLike, t0: float, t1: float) -> tuple[set[str], tuple[str, ...]]:
    """`predict.py:142-174`: what actually happened in `[t0, t1)`.

    Returns the occurred events and the *observable* vocabulary. The second
    half is a re-derivation, recorded: RRRobot read five local files that this
    box does not have yet (person events and presence samples are perception,
    6.3; the music log is Part D's scrobbler), and scoring an event whose
    source cannot be read as "did not happen" would credit the forecaster with
    a truth nobody observed. An unobservable event is left out of the Brier's
    union instead.
    """
    occurred: set[str] = set()
    observable: list[str] = ["exchange", "quiet"]

    for row in _turns(store, t0, t1):
        if row.get("role") == "user":
            occurred.add("exchange")

    #: BRIEF 653: any start inside the window, not only the newest, so a
    #: later track scrobbled before the row is scored does not hide it.
    starts = music_starts(store)
    if starts:
        observable.append("music_start")
        if any(t0 <= at < t1 for at in starts):
            occurred.add("music_start")

    people = _perception(store, limit=200)
    if people:
        observable.extend(["desk_activity", "drinks", "arrives", "leaves_room"])
    present_at: list[tuple[float, bool]] = []
    for row in people:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        ts = epoch(payload.get("at")) or epoch(row.get("ts"))
        if ts is None:
            continue
        action = str(payload.get("action") or "")
        if t0 <= ts < t1 and payload.get("identity") and action in DESK_ACTIONS:
            occurred.add("desk_activity")
            if action == DRINK_ACTION:
                occurred.add("drinks")
        if payload.get("event") == "presence" and payload.get("camera_ok") is not False:
            present_at.append((ts, bool(payload.get("present"))))
    present_at.sort()
    window = [p for p in present_at if t0 <= p[0] < t1]
    before = [p for p in present_at if p[0] < t0]
    if window:
        last = before[-1][1] if before else window[0][1]
        for _ts, value in window:
            if value != last:
                occurred.add("arrives" if value else "leaves_room")
            last = value
    if not occurred:
        occurred.add("quiet")
    return occurred, tuple(dict.fromkeys(observable))


def _turns(store: StoreLike, t0: float, t1: float, limit: int = 200) -> list[dict[str, Any]]:
    try:
        rows = store.query("turns", order="id desc", limit=limit)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        ts = epoch(row.get("ts"))
        if ts is not None and t0 <= ts < t1:
            out.append(row)
    return out


# ----------------------------------------------------------------- scoring


def brier(p: Mapping[str, float], occurred: Sequence[str] | set[str]) -> float:
    """`predict.py:240-249`, verbatim.

    "over the union of predicted and occurred events: mean of
    (p - 1[occurred])^2, where an occurred but unpredicted event counts as
    p = 0.05" -- "you said ~nothing would happen; it did". Rounded 4 dp.
    """
    keys = set(p) | set(occurred)
    if not keys:
        return 0.0
    total = 0.0
    for key in keys:
        prob = as_float(p.get(key), P_FLOOR)
        total += (prob - (1.0 if key in occurred else 0.0)) ** 2
    return round(total / len(keys), 4)


def surprises(p: Mapping[str, float], occurred: set[str]) -> list[str]:
    """`predict.py:58-66,252-265`: what counts as a surprise, and what never
    does. "an occurred event with predicted p <= 0.05, or unforecast while
    quiet >= 0.8"."""
    quiet_p = as_float(p.get("quiet"), 0.0)
    out = []
    for event in sorted(occurred):
        if event in SURPRISE_NEVER:
            continue
        prob = p.get(event)
        if prob is None:
            if quiet_p >= SURPRISE_QUIET_AT:
                out.append(event)
        elif as_float(prob) <= SURPRISE_AT_OR_BELOW:
            out.append(event)
    return out


@row_writer
def score_due(store: StoreLike, now: float) -> dict[str, Any]:
    """`predict.py:268-322`: score every open row whose horizon has passed."""
    state = read_state(store, STATE) or {}
    open_rows = [r for r in (state.get("open") or []) if isinstance(r, dict)]
    history = [h for h in (state.get("history") or []) if isinstance(h, dict)]
    still_open: list[dict[str, Any]] = []
    scored = 0
    scored_rows: list[dict[str, Any]] = []
    fresh_surprises = list(state.get("surprises") or [])
    for row in open_rows:
        t1 = as_float(row.get("t1"))
        if now < t1:
            still_open.append(row)
            continue
        occurred, observable = truth(store, as_float(row.get("t0")), t1)
        observable = tuple(o for o in observable if o in set(row.get("observable") or EVENTS))
        p = {k: v for k, v in (row.get("p") or {}).items() if k in observable}
        null = {k: v for k, v in (row.get("null") or {}).items() if k in observable}
        seen = {e for e in occurred if e in observable}
        llm, nul = brier(p, seen), brier(null, seen)
        entry = {
            "id": row.get("id"),
            "ts": t1,
            "cell": row.get("cell"),
            "llm": llm,
            "null": nul,
            "occurred": sorted(seen),
            "disagree": p != null,
        }
        history.append(entry)
        for event in surprises(p, seen):
            fresh_surprises.append({"event": event, "ts": t1, "at": iso(t1), "p": p.get(event)})
        scored_rows.append(entry)
        scored += 1
    state["open"] = still_open
    state["history"] = history[-HISTORY_WINDOW:]
    state["surprises"] = fresh_surprises[-SURPRISES_KEPT:]
    state["skill"] = skill(state["history"])
    save_guarded(store, STATE, state, writer=WRITER)
    #: BRIEF 552: each score's row AFTER the save, so a re-run (the row moved)
    #: writes them once.
    for entry in scored_rows:
        append_ledger(
            store,
            LEDGER_SOURCE,
            {"event": "predict_scored", "family": FAMILY, **entry, "at": iso(now)},
            writer=WRITER,
        )
    return {"scored": scored, "open": len(still_open), "skill": state["skill"]}


def skill(history: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """`predict.py:268-322`: the skill file, including the disagree subset.

    The subset arrived 2026-06-17: "the aggregate Brier HIDES where the
    forecaster has signal", because the forecaster ties the null on the great
    majority of windows and the mean drowns the rest.
    """
    rows = list(history)[-HISTORY_WINDOW:]
    n = len(rows)
    llm = [as_float(r.get("llm")) for r in rows]
    nul = [as_float(r.get("null")) for r in rows]
    dis = [r for r in rows if r.get("disagree")]
    out: dict[str, Any] = {
        "n_scored": n,
        "llm_brier": round(sum(llm) / n, 4) if n else None,
        "null_brier": round(sum(nul) / n, 4) if n else None,
        "consume_eligible": bool(n >= rhythm.SKILL_MIN_N and sum(llm) < sum(nul)),
        "disagree": {
            "n": len(dis),
            "share": round(len(dis) / n, 4) if n else 0.0,
            "edge": (
                round(sum(as_float(r.get("null")) - as_float(r.get("llm")) for r in dis)
                      / len(dis), 4)
                if dis else None
            ),
            "win_rate": (
                round(sum(1 for r in dis if as_float(r.get("llm")) < as_float(r.get("null")))
                      / len(dis), 4)
                if dis else None
            ),
        },
    }
    return out


# ------------------------------------------------------------- consumption


@dataclass
class Knobs:
    """`predict.py:56-57,67,69`: three knobs, all default off.

    `consume` is authoritative (2026-06-13, "Ryan: no need for a shadow
    gate, turn it on"); `likely_next` was turned off on 2026-06-17 because
    "the forecaster ties the rhythm null ~78% of the time ... the null
    PARAPHRASED".
    """

    consume: bool = False
    likely_next: bool = False
    offers: bool = False


@row_writer
def consumable(
    store: StoreLike, now: float, *, knobs: Knobs | None = None, tz: str = DEFAULT_TZ
) -> dict[str, Any]:
    """`predict.py:346-432`: what the brief may show, written every run.

    "consumable + a log row written every run, idle or not" -- so the console
    can always answer "why is the forecaster silent?", which is the whole
    reason `below_skill_gate` is recorded rather than inferred.
    """
    knobs = knobs or Knobs()
    state = read_state(store, STATE) or {}
    skill_row = state.get("skill") or {}
    n = as_int(skill_row.get("n_scored"))
    llm = as_float(skill_row.get("llm_brier"), 1.0)
    nul = as_float(skill_row.get("null_brier"), 1.0)
    eligible = rhythm.consumes(n, llm, nul, knob=knobs.consume)
    row: dict[str, Any] = {
        "ts": now,
        "at": iso(now),
        "consume": bool(knobs.consume),
        "eligible": eligible,
        "n_scored": n,
        "llm_brier": skill_row.get("llm_brier"),
        "null_brier": skill_row.get("null_brier"),
        "likely_next": None,
        "surprise": None,
        "offer": None,
    }
    if knobs.consume and not eligible:
        # The advisory `predict.py:381-386` kept when the gate was not a gate.
        row["below_skill_gate"] = True
    if eligible:
        latest = (state.get("open") or [{}])[-1] if state.get("open") else {}
        p = {k: as_float(v) for k, v in (latest.get("p") or {}).items()}
        if knobs.likely_next:
            top = [
                (event, prob)
                for event, prob in sorted(p.items(), key=lambda kv: -kv[1])
                if event not in LIKELY_NEXT_NEVER and prob >= LIKELY_NEXT_AT
            ]
            if top:
                row["likely_next"] = {"event": top[0][0], "p": top[0][1]}
        recent = list(state.get("surprises") or [])
        if recent and now - as_float(recent[-1].get("ts")) <= SURPRISE_FRESH_S:
            row["surprise"] = recent[-1]
        if knobs.offers and as_float(p.get(OFFER_EVENT)) >= OFFER_AT:
            engagement = read_state(store, "mind.engagement") or {}
            at = epoch(engagement.get("at")) or as_float(engagement.get("ts"), 0.0)
            if engagement.get("state") == OFFER_ENGAGEMENT and now - at <= OFFER_FRESH_S:
                row["offer"] = OFFER_ACTION
    state["consumable"] = row
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    append_ledger(
        store,
        LEDGER_SOURCE,
        {"event": "predict_consume", "family": FAMILY, **row},
        writer=WRITER,
    )
    return row


# -------------------------------------------------------------- the passes


@dataclass
class Pass:
    """What `prepare` hands the caller: the call to make, and the row to keep."""

    system: str
    user: str
    schema: dict[str, Any] = field(default_factory=lambda: dict(SCHEMA))
    max_tokens: int = MAX_TOKENS
    timeout_s: float = TIMEOUT_S
    tier: str = TIER
    priority: int = PRIORITY
    null: dict[str, float] = field(default_factory=dict)
    digest: dict[str, Any] = field(default_factory=dict)
    cell: str = ""
    why: str = ""


def prepare(store: StoreLike, now: float, *, tz: str = DEFAULT_TZ) -> Pass | None:
    """The gate, the digest and the null. `None` when the room is empty."""
    opened = gate(store, now)
    if not opened.open:
        return None
    row = digest(store, now, tz=tz)
    observed = _observed(store, now, tz=tz)
    null = rhythm.null_probabilities(row.get("expected"), observed)
    return Pass(
        system=SYSTEM,
        user=prompt(row, null),
        null=dict(null),
        digest=row,
        cell=str(row.get("cell") or rhythm.cell_key(now, tz=tz)),
        why=opened.why,
    )


@row_writer
def apply(
    store: StoreLike, now: float, reply: Mapping[str, Any] | None, pass_: Pass
) -> dict[str, Any]:
    """Record one forecast: the open row, and its `ledger` line."""
    p = parse(reply, pass_.null)
    _occurred, observable = truth(store, now - 1.0, now)
    forecast = Forecast(
        id=f"f{int(now * 1000):x}",
        ts=now,
        t0=now,
        t1=now + HORIZON_S,
        cell=pass_.cell,
        p=p,
        null=dict(pass_.null),
        observable=observable,
        why=pass_.why,
    )
    state = read_state(store, STATE) or {}
    open_rows = [r for r in (state.get("open") or []) if isinstance(r, dict)]
    open_rows.append(forecast.as_dict())
    state["open"] = open_rows[-KEEP_ROWS:]
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    append_ledger(
        store,
        LEDGER_SOURCE,
        {"event": "predict_forecast", "family": FAMILY, **forecast.as_dict()},
        writer=WRITER,
    )
    return forecast.as_dict()


def tick(
    store: StoreLike,
    now: float,
    *,
    ask: Callable[[Pass], Mapping[str, Any] | None] | None = None,
    knobs: Knobs | None = None,
    tz: str = DEFAULT_TZ,
) -> dict[str, Any]:
    """One `*/5` run: score what is due, forecast if the gate is open, publish.

    The order is `predict.py`'s: scoring first (so the skill file the
    consumable reads is this run's), then the forecast, then the consumable --
    which is written "every run, idle or not".
    """
    out: dict[str, Any] = {"scored": score_due(store, now)}
    pass_ = prepare(store, now, tz=tz)
    if pass_ is None:
        out["skipped"] = "gate closed"
    elif ask is None:
        out["skipped"] = "no model"
    else:
        reply = ask(pass_)
        out["forecast"] = apply(store, now, reply, pass_)
    out["consumable"] = consumable(store, now, knobs=knobs, tz=tz)
    return out


# ------------------------------------------------------------- the nightly


@row_writer
def _stamp_nightly(store: StoreLike, day: date, end: float,
                   result: Mapping[str, Any]) -> None:
    """The night's pass on its row (BRIEF 552: one guarded write)."""
    state = read_state(store, STATE) or {}
    state["last_nightly"] = {"date": day.isoformat(), "at": iso(end), **result}
    save_guarded(store, STATE, state, writer=WRITER)


def nightly(
    store: StoreLike, digest_ctx: Any, day: date, *, tz: str = DEFAULT_TZ
) -> dict[str, Any]:
    """The window's pass: score, summarise, and say whether the gate is open.

    Model-free by construction. Predict's forecast is an awake-path claim
    about the next fifteen minutes and there is nobody to forecast for at
    03:00; what the night owes is the score. Grounded on `day` -- the target
    date the pool passes in -- and never on `date.today()` (D2, D3).
    """
    end = _end_of(day, tz=tz)
    result = score_due(store, end)
    _stamp_nightly(store, day, end, result)
    row = {
        "date": day.isoformat(),
        "scored": result.get("scored"),
        "skill": result.get("skill"),
        "tier": TIER,
        "priority": PRIORITY,
    }
    if getattr(digest_ctx, "gaps", None):
        row["gaps"] = dict(digest_ctx.gaps)
    append_ledger(
        store,
        LEDGER_SOURCE,
        {"event": "predict_nightly", "family": FAMILY, **row},
        writer=WRITER,
    )
    return row


def _end_of(day: date, *, tz: str = DEFAULT_TZ) -> float:
    """The last instant of the target day, so a horizon that closed inside it
    is scored by this night and not by the next one."""
    import datetime as _dt
    from zoneinfo import ZoneInfo

    return _dt.datetime.combine(
        day, _dt.time(23, 59, 59), tzinfo=ZoneInfo(tz)
    ).timestamp()


def register_faculties() -> None:
    """`mind/faculties.py`: predict is Tier B at priority 1 (Part A.3)."""
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap. predict ran as its own */5 job
    #: under s1's blanket 1800 s (scheduler.py:34,255-258), which is the whole
    #: window's ceiling here, and s9's 8 s (predict.py:912-914) is the Qwen
    #: deadline of the *forecast* pass, which this nightly half is not: scoring
    #: and the consumable are model-free. 120 s is this pass's own number.
    register(
        Faculty(
            name="predict",
            run=nightly,
            timeout_s=120.0,
            deps=(),
            tier=TIER,
            priority=PRIORITY,
        )
    )


__all__ = [
    "ATTEMPTS",
    "DESK_ACTIONS",
    "EVENTS",
    "HISTORY_WINDOW",
    "HORIZON_S",
    "KEEP_ROWS",
    "LIKELY_NEXT_AT",
    "MAX_TOKENS",
    "OFFER_AT",
    "PRIORITY",
    "P_CEIL",
    "P_FLOOR",
    "STATE",
    "SURPRISES_KEPT",
    "SURPRISE_NEVER",
    "TIER",
    "TIMEOUT_S",
    "Forecast",
    "Gate",
    "Knobs",
    "Pass",
    "apply",
    "brier",
    "consumable",
    "digest",
    "gate",
    "nightly",
    "parse",
    "prepare",
    "prompt",
    "register_faculties",
    "score_due",
    "skill",
    "surprises",
    "tick",
    "truth",
]
