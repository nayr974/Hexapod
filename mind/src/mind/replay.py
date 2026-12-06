"""Counterfactual replay: what the robot might have said instead, banked.

`docs/rules/mind-faculties.md` s10.2 (`replay.py`, `inner_voice.py:752-806`).
The faculty reads one exchange it has not judged yet, asks for a better way to
have answered it, and records the answer as a **prior**: a signature, the
better way, and how often that same shape has come round again.

It never acts. "a prior with `seen >= 2` and not armed is marked armed
(banked, logged, never actuates)" (`replay.py:32,123-141`) -- the arm is the
whole output, and its reason is "anti one-off-glib". The only thing that
leaves this module is the residue: a felt reading strong enough to move the
mood a little, "firewalled out of day_felt; ~20 min half-life"
(`inner_voice.py:493,786-791`), which `mood.nudge`'s rule-18 firewall enforces
by source name.

Recurrence is detected without embeddings (`replay.py:33,58-76`, 2026-06-30):
a lightly stemmed set of the twelve most significant words, matched by Jaccard
at 0.40, ties going to the most-seen prior.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from . import mood as mood_engine
from . import residents
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    iso,
    local_hour,
    read_state,
    row_writer,
    save_guarded,
    truncate,
)

log = logging.getLogger("mind.replay")

WRITER = "mind.replay"
STATE = "mind.replay"
#: Migration 0008 gave this faculty its own `ledger.source`, spelled exactly
#: as the faculty name; the `family` field stays in the payload.
LEDGER_SOURCE = "replay"
FAMILY = "replay"

#: `inner_voice.py:426-429,491-493,803-806`.
REFRACTORY_S = 600.0
OFFSET_S = 150.0
#: **BRIEF 332, 2026-10-30: ON. It was `False` until then and had never once
#: run.** The old comment here read: "Code default False
#: (`iv_counterfactual_replay`, 2026-06-30) and -- unlike loom, reverie and
#: preoccupation -- arch.md s3.9 does **not** record it as having earned a
#: voice path, so the live value the rules record is the code default: off."
#: That was an honest reading of the extraction and it is kept above, because
#: what changed is not the reading but the authority over it: Ryan's decision
#: 83, "There should be no hard gate on inner life ... only triggers and
#: pressure". An `ENABLED_DEFAULT` inherited from a 2026-06-30 RRRobot flag,
#: with no decision behind it, was the hard gate -- audit row 4.3 read
#: BUILT-OFF and "never once run" for 53 days, 0 `reflective_pass` rows, 0
#: priors, while the faculty's nightly half ran every night and pruned an
#: empty list.
#:
#: `BRAIN_MIND_REPLAY` keeps its ALLOWLIST form, so `=0` is the whole way
#: back and a word from him is one restart away. The flip was driven before
#: it was made: `tests/rules/test_332_the_two_built_off_faculties_run.py`
#: fires this faculty end to end through the real `reflective` harness, the
#: real `ModelGateway` and a real store, so the first live pass is not the
#: first pass. The cost is unchanged -- Tier B at priority 1 (`TIER` below,
#: NOT Tier A, whatever brief 332's own prose says), one call per 600 s at
#: most, yielding to his voice at the tier call, under `mind_replay`'s
#: existing 90 s `wall_cap_s`.
ENABLED_DEFAULT = True
#: `inner_voice.py:493,786-791`: the residue gain and its floor.
RESIDUE_GAIN = 0.15
RESIDUE_FLOOR = 0.05
RESIDUE_SOURCE = "replay"
#: `replay.py:33,101-107`: "match by Jaccard >= 0.40 (ties to the most-seen
#: prior)".
MATCH_AT = 0.40
#: `replay.py:115-117`: the prior's shape.
BETTER_WAY_CHARS = 200
#: `replay.py:32,123-141`: "anti one-off-glib".
ARM_AT_SEEN = 2
#: `replay.py:31,149-160`: the prune.
PRUNE_AFTER_S = 30 * 86400.0
#: `inner_voice.py:472-473`, s2's "LAN Qwen path" -> Tier B; 6.4 puts the
#: Tier B consumers at priority 1.
TIER = "b"
PRIORITY = 1
MAX_TOKENS = 160
TIMEOUT_S = 20.0
#: The turns one pass reads past its cursor, newest first (BRIEF 738 (3)).
BATCH = 200

SYSTEM = (
    "You are a robot reviewing one exchange it has already had. You are given "
    "what a person said and what the robot answered. Answer with a better way "
    "the robot could have replied, in one sentence, and how that comparison "
    "feels, as a number from -1 (I did badly) to 1 (I did well). Judge the "
    "reply, not the person. If the reply was already right, say so and give a "
    "felt near zero."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["better_way", "felt"],
    "properties": {
        "better_way": {"type": "string"},
        "felt": {"type": "number", "minimum": -1.0, "maximum": 1.0},
    },
}


@dataclass
class Pass:
    system: str
    user: str
    schema: dict[str, Any] = field(default_factory=lambda: dict(SCHEMA))
    max_tokens: int = MAX_TOKENS
    timeout_s: float = TIMEOUT_S
    tier: str = TIER
    priority: int = PRIORITY
    cursor: int = 0
    user_text: str = ""
    assistant_text: str = ""


def load(store: StoreLike) -> dict[str, Any]:
    state = read_state(store, STATE) or {}
    state.setdefault("priors", [])
    state.setdefault("cursor", 0)
    return state


def prepare(store: StoreLike, now: float, *, session_id: str = "reachy") -> Pass | None:
    """`replay.py:79-89`, `inner_voice.py:752-785`: the forward-only cursor.

    "pass reads turns > cursor, picks the latest assistant turn with text and
    the user turn before it; leaves the cursor if the batch ends on an
    unreplied user turn". Leaving the cursor is the point: the next pass sees
    the same user turn once the robot has answered it.
    """
    state = load(store)
    cursor = as_int(state.get("cursor"))
    #: BRIEF 738 (3): THE NEWEST TURNS PAST THE CURSOR. Until 738 this read
    #: `order="id", limit=200` -- the session's OLDEST two hundred -- and kept
    #: those past the cursor; with the live cursor at 206 every batch was
    #: empty and the faculty judged nothing all week (737's audit). Now the
    #: read is bounded below by the cursor and takes the newest batch, oldest
    #: first, so a stale cursor jumps to the newest exchange and the next pass
    #: reads from the reply this one judged.
    try:
        rows = store.query("turns", where={"session_id": session_id, "id": {">": cursor}},
                           order="id desc", limit=BATCH)
    except Exception:  # noqa: BLE001
        return None
    batch = sorted(rows, key=lambda r: as_int(r.get("id")))
    if not batch:
        return None
    latest = None
    for index in range(len(batch) - 1, -1, -1):
        row = batch[index]
        if row.get("role") == "assistant" and str(row.get("text") or "").strip():
            latest = index
            break
    if latest is None:
        return None
    said = None
    for index in range(latest - 1, -1, -1):
        if batch[index].get("role") == "user" and str(batch[index].get("text") or "").strip():
            said = batch[index]
            break
    if said is None:
        return None
    reply = batch[latest]
    return Pass(
        system=SYSTEM,
        user=f"They said: {truncate(said.get('text'), 600)}\n"
        f"You answered: {truncate(reply.get('text'), 600)}",
        cursor=as_int(reply.get("id")),
        user_text=str(said.get("text") or ""),
        assistant_text=str(reply.get("text") or ""),
    )


def match(priors: list[dict[str, Any]], sig: tuple[str, ...]) -> dict[str, Any] | None:
    """`replay.py:101-107`: Jaccard >= 0.40, ties to the most-seen prior."""
    best: tuple[float, int, dict[str, Any]] | None = None
    for prior in priors:
        score = residents.jaccard(sig, prior.get("sig") or ())
        if score < MATCH_AT:
            continue
        seen = as_int(prior.get("seen"))
        if best is None or (score, seen) > (best[0], best[1]):
            best = (score, seen, prior)
    return None if best is None else best[2]


@row_writer
def apply(
    store: StoreLike,
    now: float,
    reply: Mapping[str, Any] | None,
    pass_: Pass,
    *,
    tz: str = DEFAULT_TZ,
) -> dict[str, Any]:
    """Record or reinforce the prior, arm it at two, and push the residue.

    "the cursor ... advances after a judgment" and not before: a model failure
    must leave the same exchange to be judged next pass
    (`replay.py:79-89`).
    """
    state = load(store)
    if not isinstance(reply, Mapping):
        return {"faculty": "replay", "skipped": "no answer", "cursor": state.get("cursor")}
    better = truncate(reply.get("better_way"), BETTER_WAY_CHARS).strip()
    if not better:
        state["cursor"] = pass_.cursor
        save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
        return {"faculty": "replay", "skipped": "no better way", "cursor": pass_.cursor}
    felt = max(-1.0, min(1.0, as_float(reply.get("felt"))))
    sig = residents.signature(f"{pass_.user_text} {better}")
    priors = [p for p in (state.get("priors") or []) if isinstance(p, dict)]
    prior = match(priors, sig)
    if prior is None:
        prior = {
            "id": f"r{int(now * 1000):x}",
            "sig": list(sig),
            "better_way": better,
            "felt": felt,
            "seen": 1,
            "first_seen": now,
            "last_seen": now,
            "armed": False,
        }
        priors.append(prior)
        outcome = "new"
    else:
        # `replay.py:91-120`: a match "increments `seen`, refreshes
        # better_way/felt/last_seen".
        prior["seen"] = as_int(prior.get("seen")) + 1
        prior["better_way"] = better
        prior["felt"] = felt
        prior["last_seen"] = now
        outcome = "seen again"
    armed = False
    if as_int(prior.get("seen")) >= ARM_AT_SEEN and not prior.get("armed"):
        prior["armed"] = True
        armed = True
    state["priors"] = prune(priors, now)
    state["cursor"] = pass_.cursor
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    residue = push_residue(store, now, felt, tz=tz)
    row = {
        "faculty": "replay",
        "ts": now,
        "at": iso(now),
        "prior": prior.get("id"),
        "outcome": outcome,
        "seen": prior.get("seen"),
        "armed": armed,
        "felt": felt,
        "residue": residue,
        "cursor": pass_.cursor,
    }
    append_ledger(
        store, LEDGER_SOURCE, {"event": "reflective_pass", "family": FAMILY, **row}, writer=WRITER
    )
    return row


def prune(priors: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    """`replay.py:31,149-160`: drop priors older than 30 days unless armed or
    seen at least twice."""
    out = []
    for prior in priors:
        age = now - as_float(prior.get("last_seen"), now)
        if age <= PRUNE_AFTER_S or prior.get("armed") or as_int(prior.get("seen")) >= ARM_AT_SEEN:
            out.append(prior)
    return out


@row_writer
def push_residue(
    store: StoreLike, now: float, felt: float, *, tz: str = DEFAULT_TZ
) -> float | None:
    """`inner_voice.py:786-792`: `|felt| >= 0.05` moves the mood by `0.15 x felt`.

    The source is `replay`, which is in `mood`'s reflective-source set, so
    rule 18's firewall keeps it out of `day_felt` -- "firewalled out of
    day_felt" (`IV:745-748`).

    The two baselines `mood.nudge` saturates toward are recomputed from the
    mood row's own stored fields, with `alone=False`: the
    tick's own inputs are not persisted, and a residue this size cannot cross
    a band either way. Recorded as a difference.
    """
    if abs(felt) < RESIDUE_FLOOR:
        return None
    state = read_state(store, mood_engine.STATE)
    if not state:
        log.info("replay: no mood state yet; the residue is dropped")
        return None
    bored = as_float(state.get("bored"))
    frust = as_float(state.get("frustration"))
    vb = mood_engine.valence_baseline(
        alone=False,
        bored=bored,
        frustration=frust,
        offset=as_float(state.get("valence_baseline_offset")),
        day_offset_v=as_float(state.get("day_offset_v")),
    )
    ab = mood_engine.arousal_baseline(
        local_hour(now, tz), bored=bored, frustration=frust,
        day_offset_a=as_float(state.get("day_offset_a")),
    )
    dv = RESIDUE_GAIN * felt
    mood_engine.nudge(
        state, dv, 0.0, now=now, vb=vb, ab=ab, reason="", source=RESIDUE_SOURCE, tz=tz
    )
    #: BRIEF 847: saved without its noted move, and the move on the mood's
    #: ledger after the save.
    moves = mood_engine.take_moves(state)
    save_guarded(store, mood_engine.STATE, state, writer=WRITER)  # BRIEF 552
    mood_engine.write_moves(store, moves, now, writer=WRITER)
    return round(dv, 4)


def tick(
    store: StoreLike,
    now: float,
    *,
    ask: Callable[[Pass], Mapping[str, Any] | None] | None = None,
    session_id: str = "reachy",
    tz: str = DEFAULT_TZ,
) -> dict[str, Any]:
    pass_ = prepare(store, now, session_id=session_id)
    if pass_ is None:
        return {"faculty": "replay", "skipped": "nothing new to replay"}
    if ask is None:
        return {"faculty": "replay", "skipped": "no model"}
    return apply(store, now, ask(pass_), pass_, tz=tz)


@row_writer
def nightly(store: StoreLike, digest_ctx: Any, day: date) -> dict[str, Any]:
    """The night's work is the prune (`replay.py:149-160`), on the target date."""
    import datetime as _dt
    from zoneinfo import ZoneInfo

    end = _dt.datetime.combine(
        day, _dt.time(23, 59, 59), tzinfo=ZoneInfo(DEFAULT_TZ)
    ).timestamp()
    state = load(store)
    before = len(state.get("priors") or [])
    state["priors"] = prune([p for p in state["priors"] if isinstance(p, dict)], end)
    row = {
        "date": day.isoformat(),
        "priors": len(state["priors"]),
        "pruned": before - len(state["priors"]),
        "armed": sum(1 for p in state["priors"] if p.get("armed")),
    }
    state["last_nightly"] = row
    save_guarded(store, STATE, state, writer=WRITER)  # BRIEF 552
    append_ledger(
        store, LEDGER_SOURCE, {"event": "reflective_nightly", "family": FAMILY, **row},
        writer=WRITER,
    )
    return row


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap: it ran on an inner-voice daemon
    #: thread with none at all. s10's 600 s (inner_voice.py:426-429) is its refractory,
    #: the gap between passes, not a kill, and the nightly half is
    #: deterministic -- arm expiry and a count -- so 60 s is this pass's own
    #: number.
    register(
        Faculty(name="replay", run=nightly, timeout_s=60.0, tier=TIER, priority=PRIORITY)
    )


__all__ = [
    "ARM_AT_SEEN",
    "ENABLED_DEFAULT",
    "MATCH_AT",
    "OFFSET_S",
    "PRIORITY",
    "PRUNE_AFTER_S",
    "REFRACTORY_S",
    "RESIDUE_FLOOR",
    "RESIDUE_GAIN",
    "STATE",
    "SYSTEM",
    "TIER",
    "Pass",
    "apply",
    "load",
    "match",
    "nightly",
    "prepare",
    "prune",
    "push_residue",
    "register_faculties",
    "tick",
]
