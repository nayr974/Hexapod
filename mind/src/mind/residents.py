"""The loop residents task 14 assigned to this slice, and what the five
reflective faculties share.

`docs/rules/mind-inner-voice.md` s1.2 lists ten things the RRRobot inner-voice
daemon ran **every spin, regardless of presence**, and D2 says "each 1.2 row
needs a home". Task 14 Part C.5 built four of them
(`brain/mind_loop/residents.py`: utterance mining, intent extraction, the need
lane, the idle push) and named the rest as this slice's:

| 1.2 row | here |
|---|---|
| Rest transition beats | `rest_beats` (job `mind_rest_beats`, 10 s) |
| Curiosity decay commit | `decay_curiosities` (job `mind_curiosity_decay`, 300 s) |
| The five reflective schedulers | one job each, `brain/mind_loop/reflective.py` |
| Writeback drain | `writeback_drain` (job `mind_writeback`, 10 s) |
| Drain proposer self-effects | resident already: `loop.apply_self_effects` (below) |

**The second drain.** 4.3's spool -- one `state/iv_self_effects/<uuid16>.json`
per intent, drained every spin, "apply once, unlink regardless" -- does not
exist in this port: 4.3's port note makes the proposer's writes tool calls, so
task 14 applies the grammar lines it still emits in-process at parse time
(`loop.apply_self_effects`). The rule that survived the port is *apply once,
never retry* ("a failure drops the intent rather than retry-storming",
`IV:1254-1255`), and that is where it lives. Nothing is built here for it; the
rule is tested where it runs and the placement is recorded in the results.

**Why the moment and curiosity writers are repeated here.** `mind` depends on
nothing (`mind/pyproject.toml`) and a nightly faculty runs in a *spawned*
process holding only a store, so it cannot be handed
`brain.mind_loop.route_effects.mark_moment`. The two payload shapes below are
that function's, field for field, so a reader of `ledger` cannot tell which
process wrote a moment -- which is the point. Recorded as a difference.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .common import (
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    decay,
    epoch,
    half_life_scale,
    iso,
    read_state,
    slug,
    truncate,
    write_state,
)

log = logging.getLogger("mind.residents")

WRITER = "mind.residents"

# --------------------------------------------------------------- the ledger

#: The mind's reflective faculties now each have a `ledger.source` of their
#: own. Migration 0008 (task 18 Part B) widened the CHECK on `ledger.source`
#: (`brain/store/schema.sql`) from fifteen values to twenty-five, and six of
#: the ten it added are this slice's: `predict`, `loom`, `reverie`, `replay`,
#: `preoccupation`, `belief`. Each faculty module spells its own name in its
#: `LEDGER_SOURCE`; the shared constant that used to stand here (`appraiser`,
#: carrying a `family`, task 12 Part C's shape for the memory tools) is gone,
#: because `source` is the column recall and the console filter read without a
#: join. The `family` field stays in every payload.
#:
#: The residents themselves keep no source of their own: their two writers are
#: the moment and the curiosity rows below, and those are `memory` by rule --
#: the writeback "folds back as a moment with the faculty's source"
#: (`docs/rules/mind-faculties.md:397`), the faculty naming the moment's inner
#: `source` field, not the ledger column. Neither is a forecast or a Beta tally
#: retrievable as if it were something the robot was told: none of the six new
#: values is in `brain/context/recall.py`'s `LEDGER_SOURCES`.

#: `route_effects.MEMORY_SOURCE` / `MEMORY_FAMILY`: the moment and curiosity
#: rows keep the memory tool's own source and family, because they *are* that
#: shape (`brain/tools/memory.py:26-31`) and recall is meant to find them.
MEMORY_SOURCE = "memory"
MEMORY_FAMILY = "memory"

# --------------------------------------------------------- shared vocabulary

#: `reachy_common.py:32-33`, verbatim. "`lived` must never be added"
#: (`lived.py:20-22`): a lived beat is the one non-reflective ground the
#: faculties are allowed to cite, and putting it in this set would let a
#: concern ground on nothing but the robot's own thoughts.
REFLECTIVE_SOURCES = frozenset(
    {"loom", "reverie", "replay", "preoccupation", "belief", "contradiction", "reflection"}
)

#: `inner_voice.py:582-611`: the substrate is "recent moments plus lived
#: beats", "so a realization can ground on a real thing Ryan SAID"
#: (arch.md s3.10).
MOMENT_EVENT = "mark_moment"
LIVED_EVENT = "lived_beat"
SUBSTRATE_LIMIT = 400


@dataclass(frozen=True)
class Beat:
    """One citable row of the substrate: a moment or a lived beat.

    `id` is the anchor the model must cite back (`inner_voice.py:616-667`:
    "cited anchor ids must resolve via `moments.get`/`lived.get`"). It is the
    `ledger` row id with a one-letter kind, so resolving it is one keyed read
    and a fabricated id cannot be made to resolve by luck.
    """

    id: str
    ts: float
    source: str
    text: str
    kind: str = "moment"

    @property
    def reflective(self) -> bool:
        return self.source in REFLECTIVE_SOURCES


def _ledger_rows(store: StoreLike, source: str, limit: int) -> list[dict[str, Any]]:
    try:
        rows = store.query("ledger", where={"source": source}, order="id desc", limit=limit)
    except Exception:  # noqa: BLE001 - a read must never kill a tick
        log.warning("residents: ledger(%s) could not be read", source, exc_info=True)
        return []
    return list(rows)


def substrate(
    store: StoreLike,
    now: float,
    *,
    moments_s: float,
    lived_s: float,
    limit: int = SUBSTRATE_LIMIT,
) -> list[Beat]:
    """`inner_voice.py:582-611`: recent moments and lived beats, newest last.

    Both are `ledger` rows with `source = "memory"`; a moment carries
    `event: "mark_moment"` and its own `source` column (`felt_unnamed`,
    `rest`, `inner_voice`, `reflection`, ...), a lived beat carries
    `event: "lived_beat"`. Part B's `lived` faculty is the producer of the
    second kind; with none written the substrate is moments only, which the
    caller records as a gap rather than treating as an error.
    """
    out: list[Beat] = []
    for row in _ledger_rows(store, MEMORY_SOURCE, limit):
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        event = payload.get("event")
        if event == MOMENT_EVENT:
            kind, window, text = "moment", moments_s, payload.get("moment")
        elif event == LIVED_EVENT:
            kind, window, text = "lived", lived_s, payload.get("text") or payload.get("beat")
        else:
            continue
        ts = epoch(payload.get("at")) or epoch(row.get("ts"))
        if ts is None or now - ts > window:
            continue
        out.append(
            Beat(
                id=f"{kind[0]}{row.get('id')}",
                ts=ts,
                source=str(payload.get("source") or kind),
                text=truncate(text, 400),
                kind=kind,
            )
        )
    out.sort(key=lambda b: b.ts)
    return out


def resolve(store: StoreLike, beat_id: str) -> Beat | None:
    """`moments.get`/`lived.get`: does this anchor id name a real row?"""
    text = str(beat_id or "").strip()
    if len(text) < 2 or text[0] not in ("m", "l") or not text[1:].isdigit():
        return None
    try:
        rows = store.query("ledger", where={"id": int(text[1:])}, limit=1)
    except Exception:  # noqa: BLE001
        return None
    if not rows:
        return None
    payload = rows[0].get("json")
    if not isinstance(payload, Mapping):
        return None
    if payload.get("event") not in (MOMENT_EVENT, LIVED_EVENT):
        return None
    kind = "moment" if payload.get("event") == MOMENT_EVENT else "lived"
    if text[0] != kind[0]:
        return None
    body = (
        payload.get("moment")
        if kind == "moment"
        else (payload.get("text") or payload.get("beat"))
    )
    return Beat(
        id=text,
        ts=epoch(payload.get("at")) or epoch(rows[0].get("ts")) or 0.0,
        source=str(payload.get("source") or kind),
        text=truncate(body, 400),
        kind=kind,
    )


_WORD = re.compile(r"[a-z][a-z']{3,}")


def terms_of(text: object) -> set[str]:
    """The >=4-character words a watch term must trace to (`IV:616-667`)."""
    return set(_WORD.findall(str(text or "").lower()))


def grounded(
    store: StoreLike, beat_ids: Sequence[str], watch_terms: Sequence[str]
) -> tuple[list[Beat], str]:
    """`inner_voice.py:616-667`: the anti-confabulation gate, both halves.

    "cited anchor ids must resolve via `moments.get`/`lived.get`; >=1 watch
    term must trace to a real beat's text" -- "a glib analogy armed on a
    fabricated id can never reach behavior". Returns the resolved beats and
    an empty reason, or `([], why)`.
    """
    beats = [b for b in (resolve(store, i) for i in beat_ids) if b is not None]
    if not beats:
        return [], "no cited anchor resolves"
    corpus: set[str] = set()
    for beat in beats:
        corpus |= terms_of(beat.text)
    for term in watch_terms:
        if terms_of(term) & corpus:
            return beats, ""
    return [], "no watch term traces to a cited beat"


# ------------------------------------------------------------------ moments


def admit_moment(
    store: StoreLike, text: str, *, now: float, source: str, significance: str = "normal"
) -> int | None:
    """`moments.admit`, in `brain.tools.memory.mark_moment`'s payload shape."""
    return append_ledger(
        store,
        MEMORY_SOURCE,
        {
            "event": MOMENT_EVENT,
            "family": MEMORY_FAMILY,
            "run_id": None,
            "session_id": None,
            "moment": truncate(text, 2000),
            "significance": significance,
            "at": iso(now),
            "source": source,
        },
        writer=WRITER,
    )


# --------------------------------------------------------------- curiosities

#: `curiosity.py:34,47-59,576-591`: three budgets, each sorted by salience,
#: the overflow abandoned. Ephemeral went 6 -> 10 on 2026-06-14; the reflective
#: cap arrived 2026-07-03 ("26 arms went straight to archived, the second loop
#: rendered none yet").
ACTIVE_CAP = 8
REFLECTIVE_CAP = 10
EPHEMERAL_CAP = 10
#: `curiosity.py:35,41,538-567`: "repeated commits compose EXACTLY, no
#: double-counting" -- the half-life is in days and `last_decay_ts` advances on
#: every commit.
SALIENCE_HALFLIFE_D = 10.0
#: `curiosity.py:42-46,569-573`: the ephemeral shape. Promote 3 -> 2 on
#: 2026-06-13, "so a genuinely RECURRING wondering sticks sooner".
EPHEMERAL_HALFLIFE_S = 2700.0
EPHEMERAL_ABANDON_S = 10800.0
EPHEMERAL_PROMOTE_SPIKES = 2
#: `curiosity.py:36,572-574`: a durable curiosity untouched this long is gone.
DURABLE_ABANDON_S = 30 * 86400.0
#: `curiosity.py:50-59`: a reflective arm is minted at this salience.
ARM_SALIENCE = 0.5
#: `IV:2551-2555`: the decay commit's cadence in the daemon loop.
DECAY_EVERY_S = 300.0

CURIOSITY_PREFIX = "curiosity."
#: The three reflective arm prefixes (`curiosity.py:47-59`, the REFLECTIVE_CAP
#: membership test). `replay` and `belief` never arm a curiosity.
ARM_PREFIXES = ("loom-", "reverie-", "preoccupation-")

DECAY_STATE = "mind.curiosity_decay"


def curiosity_key(question: str, prefix: str = "") -> str:
    """`brain/tools/memory.py:147`'s grammar: `curiosity.<slug>`, hyphenated."""
    body = "-".join(slug(question).split())[:48].strip("-") or "unnamed"
    return f"{CURIOSITY_PREFIX}{prefix}{body}"


def read_curiosities(store: StoreLike, limit: int = 200) -> list[tuple[str, dict[str, Any]]]:
    """Every `curiosity.<slug>` state row, as `(key, payload)`."""
    try:
        rows = store.query(
            "state", where={"key": {"like": f"{CURIOSITY_PREFIX}%"}}, order="key", limit=limit
        )
    except Exception:  # noqa: BLE001
        log.warning("residents: curiosities could not be read", exc_info=True)
        return []
    out: list[tuple[str, dict[str, Any]]] = []
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, dict):
            out.append((str(row.get("key")), payload))
    return out


def is_arm(key: str) -> bool:
    body = key[len(CURIOSITY_PREFIX):] if key.startswith(CURIOSITY_PREFIX) else key
    return body.startswith(ARM_PREFIXES)


def live_arms(store: StoreLike, prefix: str, now: float) -> list[tuple[str, dict[str, Any]]]:
    """The unarchived arms of one faculty, for its arm cap (`IV:710-741`)."""
    out = []
    for key, row in read_curiosities(store):
        body = key[len(CURIOSITY_PREFIX):]
        if not body.startswith(prefix):
            continue
        if row.get("status") in ("archived", "abandoned", "resolved"):
            continue
        expires = epoch(row.get("expires_at"))
        if expires is not None and now >= expires:
            continue
        out.append((key, row))
    return out


def arm_curiosity(
    store: StoreLike,
    *,
    now: float,
    faculty: str,
    arm_id: str,
    question: str,
    watch_terms: Sequence[str],
    refractory_s: float,
    expires_in_s: float | None = None,
    about: str | None = None,
    person: str | None = None,
    beat_ids: Sequence[str] = (),
) -> str:
    """`inner_voice.py:655`, `curiosity.py:50-59,290-313`: the durable arm.

    "the best candidate becomes a durable `loom-*`/`reverie-*` curiosity at
    salience 0.5 with a trigger `{verbs:[], classes: watch_terms,
    refractory_s: opp_refract}`". The trigger vocabulary is open
    (`curiosity.py:290-313`, the 2026-06-15 SEV-bind realignment: "no fixed
    taxonomy"), so `verbs` is empty by construction and the watch terms are
    the classes.
    """
    key = f"{CURIOSITY_PREFIX}{arm_id}"
    existing = _raw(store, key) or {}
    payload = {
        "question": truncate(question, 2000),
        "topic": about,
        "status": existing.get("status") or "open",
        "origin": faculty,
        "ephemeral": False,
        "salience": ARM_SALIENCE,
        "trigger": {
            "verbs": [],
            "classes": [str(t) for t in watch_terms],
            "person": person,
            "refractory_s": float(refractory_s),
        },
        "beat_ids": [str(b) for b in beat_ids],
        "last_seen": iso(now),
        "last_touched_ts": now,
        "last_decay_ts": as_float(existing.get("last_decay_ts"), now),
        "first_seen": existing.get("first_seen") or iso(now),
        "times": as_int(existing.get("times")) + 1,
    }
    if expires_in_s is not None:
        payload["expires_at"] = iso(now + expires_in_s)
    _write(store, key, payload)
    append_ledger(
        store,
        MEMORY_SOURCE,
        {
            "event": "note_curiosity",
            "family": MEMORY_FAMILY,
            "run_id": None,
            "session_id": None,
            "key": key,
            "question": payload["question"],
            "origin": faculty,
            "ephemeral": False,
            "salience": ARM_SALIENCE,
        },
        writer=WRITER,
    )
    return key


def drop_curiosity(store: StoreLike, key: str, now: float, why: str) -> None:
    """Archive one row. `curiosity.py:576-591`: the overflow is abandoned."""
    row = _raw(store, key)
    if row is None:
        return
    row["status"] = "archived"
    row["archived_at"] = iso(now)
    row["archived_why"] = why
    _write(store, key, row)


def _raw(store: StoreLike, key: str) -> dict[str, Any] | None:
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001
        return None
    payload = (row or {}).get("json")
    return dict(payload) if isinstance(payload, dict) else None


def _write(store: StoreLike, key: str, payload: Mapping[str, Any]) -> None:
    # `store.set` directly, not `write_state`: a curiosity row is the memory
    # tool's key (`curiosity.<slug>`) and must NOT take the mind's prefix.
    try:
        store.set("state", key, {"json": dict(payload)}, writer=WRITER)
    except Exception:  # noqa: BLE001
        log.warning("residents: curiosity %s could not be written", key, exc_info=True)


def decay_curiosities(store: StoreLike, now: float) -> dict[str, Any]:
    """`curiosity.py:35,41,538-591`: the decay commit and the three budgets.

    One pass: decay every open row from its own `last_decay_ts` (durable by a
    ten-day half-life toward zero, ephemeral by a 2,700 s one), abandon what
    the staleness rules abandon, then enforce the three budgets independently,
    each sorted by salience with the overflow abandoned.

    "repeated commits compose EXACTLY, no double-counting" is why the stamp is
    per row and advances here: two decays 100 s apart and one decay 200 s later
    leave the same number.
    """
    counts = {"decayed": 0, "abandoned": 0, "over_cap": 0}
    open_rows: list[tuple[str, dict[str, Any], float]] = []
    for key, row in read_curiosities(store):
        if row.get("status") in ("archived", "abandoned", "resolved"):
            continue
        last = as_float(row.get("last_decay_ts"), as_float(row.get("last_touched_ts"), now))
        dt = max(0.0, now - last)
        salience = as_float(row.get("salience"), ARM_SALIENCE)
        if row.get("ephemeral"):
            salience = decay(salience, 0.0, EPHEMERAL_HALFLIFE_S, dt)
        else:
            salience = decay(salience, 0.0, SALIENCE_HALFLIFE_D * 86400.0, dt)
        row["salience"] = round(salience, 6)
        row["last_decay_ts"] = now
        counts["decayed"] += 1
        touched = as_float(row.get("last_touched_ts"), as_float(row.get("last_decay_ts"), now))
        stale = now - touched
        expires = epoch(row.get("expires_at"))
        if expires is not None and now >= expires:
            drop_curiosity(store, key, now, "expired")
            counts["abandoned"] += 1
            continue
        if row.get("ephemeral") and stale >= EPHEMERAL_ABANDON_S:
            drop_curiosity(store, key, now, "ephemeral untouched 3 h")
            counts["abandoned"] += 1
            continue
        if not row.get("ephemeral") and stale >= DURABLE_ABANDON_S:
            drop_curiosity(store, key, now, "durable untouched 30 d")
            counts["abandoned"] += 1
            continue
        _write(store, key, row)
        open_rows.append((key, row, row["salience"]))

    budgets = {
        "ephemeral": ([r for r in open_rows if r[1].get("ephemeral")], EPHEMERAL_CAP),
        "reflective": (
            [r for r in open_rows if not r[1].get("ephemeral") and is_arm(r[0])],
            REFLECTIVE_CAP,
        ),
        "durable": (
            [r for r in open_rows if not r[1].get("ephemeral") and not is_arm(r[0])],
            ACTIVE_CAP,
        ),
    }
    for name, (rows, cap) in budgets.items():
        for key, _row, _sal in sorted(rows, key=lambda t: -t[2])[cap:]:
            drop_curiosity(store, key, now, f"over the {name} budget ({cap})")
            counts["over_cap"] += 1
    write_state(store, DECAY_STATE, {"ts": now, "at": iso(now), **counts}, writer=WRITER)
    return counts


# --------------------------------------------------------------- rest beats

REST_STATE = "mind.rest_beats"
#: `brain/turn/gates.py`'s `REST_STATE_KEY`: the rest gate is the sole writer
#: of this row and the only producer of the flip this resident watches.
REST_ROW = "rest"
#: `IV:2512-2545`: the wake reason is mapped to prose. The two wordings are
#: `route_effects.rest_beat`'s, so a beat reads the same whoever admitted it.
DOZE_TEXT = "settled into a doze"
WAKE_TEXT = "came back up out of the doze"


def rest_beats(store: StoreLike, now: float) -> dict[str, Any]:
    """`IV:2512-2545`: on a `rest.resting` flip, admit a moment.

    The daemon watched `rest.json`; here the row is `state.rest`, written by
    the rest gate (`brain/turn/gates.py:725`, "the sole writer of state.rest").
    The first sight of the row is not a flip: a brain that starts while the
    robot is already dozing has not just dozed off.
    """
    try:
        row = store.get("state", REST_ROW)
    except Exception:  # noqa: BLE001
        return {"skipped": "rest row unreadable"}
    payload = (row or {}).get("json")
    if not isinstance(payload, Mapping):
        return {"skipped": "no rest row"}
    resting = bool(payload.get("resting"))
    state = read_state(store, REST_STATE) or {}
    was = state.get("resting")
    out: dict[str, Any] = {"resting": resting, "beat": None}
    if was is None:
        out["skipped"] = "first sight"
    elif bool(was) != resting:
        reason = str(payload.get("reason") or "")
        prose = DOZE_TEXT if resting else WAKE_TEXT
        if reason:
            prose = f"{prose} ({reason})"
        out["beat"] = admit_moment(store, prose, now=now, source="rest")
    write_state(
        store, REST_STATE, {"resting": resting, "ts": now, "at": iso(now)}, writer=WRITER
    )
    return out


# ---------------------------------------------------------- the two drains

#: `IV:515-518`, verbatim: the voiced gate's horizons. "must COVER that TTL +
#: delivery lag" is why the give-up is 2,400 s and not the proposal's 1,800 s
#: TTL.
VOICED_WAIT_S = 20.0
VOICED_GIVEUP_S = 2400.0
#: `IV:519`: the pending ledger's cap.
PENDING_CAP = 24

WRITEBACK_STATE = "mind.writeback"


def record_reflective_fire(
    store: StoreLike,
    *,
    now: float,
    faculty: str,
    arm_id: str,
    run_id: str,
    text: str,
) -> dict[str, Any]:
    """`IV:2395-2403`: the reflective fire ledger the voiced gate drains.

    "a loom/reverie/preoccupation carrier that ran is appended to
    `_REFLECTIVE_FIRED` for the voiced-gate drain". The producer is the
    proposer path -- an `act` whose carrier is one of these arms -- and the
    identity it records is the proposer's `run_id`, because the gate is "an
    EXACT match -- NOT a timing/supersede heuristic" (`IV:938-948`).
    """
    state = read_state(store, WRITEBACK_STATE) or {}
    pending = [p for p in (state.get("pending") or []) if isinstance(p, dict)]
    entry = {
        "faculty": faculty,
        "arm_id": arm_id,
        "run_id": run_id,
        "text": truncate(text, 2000),
        "ts": now,
        "at": iso(now),
    }
    pending = [p for p in pending if p.get("run_id") != run_id]
    pending.append(entry)
    state["pending"] = pending[-PENDING_CAP:]
    write_state(store, WRITEBACK_STATE, state, writer=WRITER)
    return entry


def voiced_by_run(store: StoreLike, run_id: str) -> bool | None:
    """The exact-identity voiced gate: did a delivery turn *speak* this run's
    proposal? `True`, `False`, or `None` for "the store cannot say yet".

    `engine.py:1453-1470`: "the delivering turn's assistant row carries
    `source_proposal_run` (the proposer's run id), `shape`, `was_silent`,
    `structured`, `inner_voice`, `spoken`", and `IV:938-948` requires that
    exact match rather than a timing heuristic. The `turns` table in this port
    has no such column (`brain/store/schema.sql:40-53`), so this returns
    `None` and the drain holds the entry until its give-up. What it needs is
    recorded in the results; the resolver is injected, so the rule is tested
    against a fixture the way belief graduation is.
    """
    try:
        rows = store.query("turns", where={"run_id": run_id, "role": "assistant"}, limit=1)
    except Exception:  # noqa: BLE001
        return None
    for row in rows:
        meta = row.get("meta")
        if isinstance(meta, Mapping) and meta.get("source_proposal_run") == run_id:
            return bool(meta.get("spoken"))
    return None


def writeback_drain(
    store: StoreLike,
    now: float,
    *,
    voiced: Callable[[StoreLike, str], bool | None] | None = None,
    enabled: Mapping[str, bool] | None = None,
    on_voiced: Callable[[StoreLike, float, Mapping[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """`IV:515-526,980-1038`: fold a *voiced* realization back as a moment.

    "only a realization FAST actually voiced (verified against the
    `iv_proposal_deliver` run, wait >= 20 s, give up after 2400 s, pending
    ledger cap 24) folds back as a moment with the faculty's source" -- "no
    confab-laundering of glib thoughts".

    Three outcomes per pending entry: too young (< 20 s, left alone), aged out
    (>= 2,400 s, dropped without a moment), or resolved by the gate --
    `True` writes the moment, `False` drops it, `None` leaves it pending.
    """
    ask = voiced or voiced_by_run
    knobs = dict(enabled or {})
    state = read_state(store, WRITEBACK_STATE) or {}
    pending = [p for p in (state.get("pending") or []) if isinstance(p, dict)]
    counts = {"pending": 0, "written": 0, "dropped": 0, "waiting": 0, "off": 0}
    keep: list[dict[str, Any]] = []
    for entry in pending[-PENDING_CAP:]:
        faculty = str(entry.get("faculty") or "")
        if not knobs.get(faculty, True):
            counts["off"] += 1
            continue
        age = now - as_float(entry.get("ts"), now)
        if age < VOICED_WAIT_S:
            counts["waiting"] += 1
            keep.append(entry)
            continue
        if age >= VOICED_GIVEUP_S:
            counts["dropped"] += 1
            continue
        answer = ask(store, str(entry.get("run_id") or ""))
        if answer is None:
            counts["pending"] += 1
            keep.append(entry)
            continue
        if answer:
            admit_moment(store, str(entry.get("text") or ""), now=now, source=faculty)
            counts["written"] += 1
            if on_voiced is not None:
                try:
                    on_voiced(store, now, entry)
                except Exception:  # noqa: BLE001 - one cool is not the drain
                    log.warning("residents: writeback hook failed", exc_info=True)
        else:
            counts["dropped"] += 1
    state["pending"] = keep[-PENDING_CAP:]
    state["ts"] = now
    state["at"] = iso(now)
    write_state(store, WRITEBACK_STATE, state, writer=WRITER)
    return counts


# ------------------------------------------------------- refractory + phase

REFLECTIVE_STATE = "mind.reflective"


def due(
    state: Mapping[str, Any],
    name: str,
    now: float,
    *,
    refractory_s: float,
    offset_s: float = 0.0,
) -> tuple[bool, float]:
    """`IV:691-707`: the per-faculty refractory and its first-fire phase.

    `state["last_<name>_at"]` is the refractory stamp and is persisted across
    restarts (`IV:2570-2573`). On the *first* sight of a faculty the stamp is
    seeded to `now - refractory + offset`, so the first fire lands one offset
    from here and every fire after it stays that far off its neighbours --
    "equal cadences don't align and stampede the 35B after a restart"
    (`IV:695-697`).

    Returns `(due, seconds_until_due)`.
    """
    key = f"last_{name}_at"
    last = state.get(key)
    if last is None:
        last = now - float(refractory_s) + float(offset_s)
    remaining = float(refractory_s) - (now - as_float(last, now))
    return remaining <= 0.0, max(0.0, remaining)


def load_reflective(store: StoreLike) -> dict[str, Any]:
    return read_state(store, REFLECTIVE_STATE) or {}


def stamp(store: StoreLike, name: str, now: float, **extra: Any) -> dict[str, Any]:
    """Advance one faculty's refractory. Written whether the pass produced
    anything or not: a pass that found nothing has still run
    (`IV:694-707` stamps around the runner, not around its result)."""
    state = load_reflective(store)
    state[f"last_{name}_at"] = now
    for key, value in extra.items():
        state[f"{name}_{key}"] = value
    write_state(store, REFLECTIVE_STATE, state, writer=WRITER)
    return state


def seed(store: StoreLike, names: Mapping[str, tuple[float, float]], now: float) -> dict[str, Any]:
    """Seed every unseen faculty's stamp so the phase offsets hold from boot."""
    state = load_reflective(store)
    changed = False
    for name, (refractory_s, offset_s) in names.items():
        key = f"last_{name}_at"
        if state.get(key) is None:
            state[key] = now - float(refractory_s) + float(offset_s)
            changed = True
    if changed:
        write_state(store, REFLECTIVE_STATE, state, writer=WRITER)
    return state


# ---------------------------------------------------------------- signature

_STOPWORDS = frozenset(
    {
        "about", "after", "again", "against", "because", "been", "before", "being",
        "between", "both", "cannot", "could", "does", "doing", "down", "during",
        "each", "from", "further", "have", "having", "here", "into", "just",
        "more", "most", "only", "other", "over", "same", "should", "some", "such",
        "than", "that", "their", "them", "then", "there", "these", "they", "this",
        "those", "through", "under", "until", "very", "were", "what", "when",
        "where", "which", "while", "with", "would", "your",
    }
)
#: `replay.py:33,58-76`: "lightly stemmed, >=4-char non-stopword words, sorted,
#: first 12".
SIG_TERMS = 12
_STEMS = ("ing", "ed", "es", "s")


def stem(word: str) -> str:
    for suffix in _STEMS:
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def signature(text: object) -> tuple[str, ...]:
    """`replay.py:58-76`: the recurrence signature, "without embeddings"."""
    words = {stem(w) for w in terms_of(text) if w not in _STOPWORDS}
    return tuple(sorted(words)[:SIG_TERMS])


def jaccard(a: Sequence[str], b: Sequence[str]) -> float:
    left, right = set(a), set(b)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


# ------------------------------------------------------------------- decay

def decayed(strength: float, last: float, now: float, *, half_life_s: float) -> float:
    """`preoccupation.py:26-27`: "strength x 0.5 per elapsed day"."""
    return float(strength) * half_life_scale(half_life_s, max(0.0, now - last))


__all__ = [
    "ACTIVE_CAP",
    "ARM_PREFIXES",
    "ARM_SALIENCE",
    "Beat",
    "CURIOSITY_PREFIX",
    "DECAY_EVERY_S",
    "DURABLE_ABANDON_S",
    "EPHEMERAL_ABANDON_S",
    "EPHEMERAL_CAP",
    "EPHEMERAL_HALFLIFE_S",
    "EPHEMERAL_PROMOTE_SPIKES",
    "MEMORY_FAMILY",
    "MEMORY_SOURCE",
    "PENDING_CAP",
    "REFLECTIVE_CAP",
    "REFLECTIVE_SOURCES",
    "REFLECTIVE_STATE",
    "SALIENCE_HALFLIFE_D",
    "SIG_TERMS",
    "VOICED_GIVEUP_S",
    "VOICED_WAIT_S",
    "WRITEBACK_STATE",
    "admit_moment",
    "arm_curiosity",
    "curiosity_key",
    "decay_curiosities",
    "decayed",
    "drop_curiosity",
    "due",
    "grounded",
    "is_arm",
    "jaccard",
    "live_arms",
    "load_reflective",
    "read_curiosities",
    "record_reflective_fire",
    "resolve",
    "rest_beats",
    "seed",
    "signature",
    "stamp",
    "stem",
    "substrate",
    "terms_of",
    "voiced_by_run",
    "writeback_drain",
]
