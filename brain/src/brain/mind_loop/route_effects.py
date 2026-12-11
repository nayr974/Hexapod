"""Route and effects: what a verdict becomes.

`mind-inner-voice.md` section 4. The pressure formula, the dampers, the gains
and the hard gates are `mind.route`'s (Part A, rules 126-144); this module is
only the two halves the orchestrator owned -- what is handed to `resolve`, and
what is written when it answers.

**The effects, one by one** (4.2), with what each became here:

* `feel`: `Popen mood.py emotion --tag --intensity --nuance --source` becomes
  `mood.raise_episode` in process -- same tag, same intensity curve.
* `note`: the line in `inner_voice_notes.jsonl` is dropped (D10: the file has
  no consumer); the `route` ledger row is the note.
* `note`/`act` -> curiosity: `compose_curiosity` (a model call that may veto)
  then `curiosity.py add` becomes `note_curiosity`'s row shape, behind the
  same env-off knob and the same three floors. The compose call is not ported;
  see the difference note below.
* `act` with a curiosity carrier: `curiosity.py spike --id` becomes
  `spike_curiosity` on the same `state` row.
* `felt_unnamed` at 0.8 or above: `moments.admit(..., source="felt_unnamed")`
  becomes `mark_moment`'s row shape with the same `source`.
* a directed bid: `mood.py emotion affectionate 0.4`, carried, and unreachable
  until perception (6.3) produces one.
* every tick: `inner_voice_thoughts.jsonl` and `inner_voice_status.json`
  become one `ledger` row, `source = "route"` (migration 0007), plus
  `state.mind.appraisal`.

**The deltas that are computed and ignored stay ignored** (D8). `route.feel_effect`
returns `(dv, da, tag)` per drive; `execute()` in RRRobot never read `dv`/`da`
and called `mood.py emotion` with a tag and a salience-derived intensity. That
is what happens here, and the two dead numbers are written onto the `route`
ledger row under `feel_deltas_ignored` so the fact is a queryable row and not
only a sentence in a document.

**Two things RRRobot does that this box cannot yet.** The vision confirm on a
bind (`IV:1059-1106`) needs a camera frame, which is perception's (6.3), and
`frame_wake` (`model:379-392`) rewrites a generic act's impulse with a model
call -- "re-derive or drop: the proposer sees the whole brief anyway", and it
is dropped.

**The curiosity bubble's compose call is not ported.** `compose_curiosity` is a
100-token model call with a prose veto that the extraction itself records as
unreliable (`model:35-40`, "#31 Layer 1"), and its output is a question the
appraiser has already written in `impulse`. So the impulse becomes the
question, the three floors (`IV_CURIOSITY_FLOOR` 4, attempt cooldown 90 s,
create refractory 1200 s) are carried verbatim, and the env default stays off
(`IV:69`, `INNER_VOICE_CURIOSITY_CREATE`, "code default off"). Recorded as a
difference.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from mind.common import (
    DEFAULT_TZ,
    append_ledger,
    as_float,
    clamp,
    epoch,
    iso,
    pressure,
    quiet_hours,
    read_state,
    row_writer,
    save_guarded,
    truncate,
    write_state,
)

from mind import gate as gate_engine
from mind import mood as mood_engine
from mind import route as route_engine
from mind import taste as taste_engine

from . import residents
from .appraise import FELT_ADMIT_CONF, Appraisal

log = logging.getLogger("brain.mind_loop.route_effects")

WRITER = "brain.mind_loop"

#: `IV:2298-2301`: `intensity = clamp(0.2 + 0.04 * salience, 0.2, 0.6)`.
FEEL_BASE = 0.2
FEEL_PER_SALIENCE = 0.04
FEEL_MIN, FEEL_MAX = 0.2, 0.6
#: `IV:1183-1187`: the nuance is the impulse, clipped at eighty.
NUANCE_CHARS = 80
#: `IV:2757-2767`: a wordless bid "must ALWAYS be met".
DIRECTED_TAG = "affectionate"
DIRECTED_INTENSITY = 0.4
DIRECTED_NUANCE = "met a wordless bid"

#: `IV:58-69`, `IV:2934-2957`, verbatim. The env default is off.
CURIOSITY_FLOOR = 4
CURIOSITY_ATTEMPT_COOLDOWN_S = 90.0
CURIOSITY_CREATE_REFRACT_S = 1200.0
#: **BRIEF 486 (seconds): THE TWO WINDOWS ARE PRESSURE** (decisions 83 and
#: 187). The 90 s attempt cooldown and the 1200 s create refractory refused a
#: bubble whatever its salience. Now the last attempt leaves
#: `CURIOSITY_ATTEMPT_W` halving every `CURIOSITY_ATTEMPT_COOLDOWN_S` and the
#: last create `CURIOSITY_CREATE_W` halving every `CURIOSITY_CREATE_REFRACT_S`
#: (the old windows as half-lives, working values; `curiosity_pressure`, the
#: larger), against the bubble's want (`curiosity_want`: salience over the
#: floor). A bubble at the floor waits about the old windows; one at twice
#: the floor is noted at any time. The floor itself is a want threshold, kept.
#: Rule 144's cold start still stamps the create, so a restart reads as a
#: create just made (pressure, not a twenty-minute hold).
CURIOSITY_ATTEMPT_W = 2.0
CURIOSITY_CREATE_W = 2.0
CURIOSITY_HELD_BY = "curiosity pressure"
#: `curiosity.py:42-46`: an ephemeral spike goes to 0.95.
CURIOSITY_SPIKE_TO = 0.95

#: `IV:2134-2157`: the told-silent capture, over utterances within two ticks.
TOLD_SILENT_WINDOW_S = 20.0

#: `brain.tools.memory`'s ledger source and family, so the effects' rows and
#: the model's own rows are one queryable shape (the brief: "mark_moment /
#: note_curiosity shapes the effects should reuse").
MEMORY_SOURCE = "memory"
MEMORY_FAMILY = "memory"

ROUTE_LEDGER_SOURCE = route_engine.LEDGER_SOURCE  # "intent", for binds
DECISION_LEDGER_SOURCE = "route"  # migration 0007
APPRAISER_LEDGER_SOURCE = "appraiser"


def build_decision_row(
    appraisal: Any,
    decision: Mapping[str, Any],
    *,
    tier: Any,
    effects: Mapping[str, Any],
    now: float,
) -> dict[str, Any]:
    """The `json` payload of one `route` decision row. Pure, so the test is cheap.

    TASK 112 B.5. Extracted from `apply_effects`' call site for the reason
    `gateway_voice/marks.py:build_turn_marks_row` says of itself -- **a reader's
    test can only be built by CALLING THE WRITER, and a writer buried in a
    140-line effects function cannot be called.** The console's route page read
    four fields no writer emits (`decision`, `floor`, `run_id`, `session_id`,
    plus the dead alternates `channel`, `reason`, `floor_score`,
    `route_pressure`, `identity_gates`), its test asserted them, and the test
    passed because its fixture invented the same names. Now the fixture calls
    this.

    Not one key changes: this is the same dict the call site built inline, moved.
    """
    return {
        "event": "decision",
        "ts": now,
        "at": iso(now),
        "salience": appraisal.salience,
        "drive": appraisal.drive,
        "suggest": appraisal.suggest,
        "impulse": appraisal.impulse,
        "addressed": appraisal.addressed,
        "tier": tier,
        "why": decision.get("why"),
        "pressure": decision.get("pressure"),
        "act_pressure": decision.get("act_pressure"),
        "drive_net": decision.get("drive_net"),
        "need_gain": decision.get("need_gain"),
        "lane": decision.get("lane"),
        "mood_gain": decision.get("mood_gain"),
        "taste_gain": decision.get("taste_gain"),
        "affect_mult": decision.get("affect_mult"),
        "dampers": decision.get("dampers"),
        "gates": decision.get("gates"),
        "effects": dict(effects),
    }


@dataclass
class LoopContext:
    """What the route reads that is neither the bid nor the engine's state."""

    now: float = 0.0
    tz: str = DEFAULT_TZ
    quiet: bool = False
    addressed: bool = False
    addressed_strong: bool = False
    private_moment: bool = False
    live_call: bool = False
    readiness: float = 0.0
    need_levels: dict[str, float] | None = None
    need_acted_at: dict[str, float] | None = None
    lane: str | None = None
    last_turn_at: float | None = None
    resting_depth: float = 0.0
    taste_signal: float = 0.0
    bind: dict[str, Any] | None = None
    curiosity: dict[str, Any] | None = None
    dup_impulse: bool = False
    dup_scene: bool = False


# ------------------------------------------------------------ the inputs


def taste_signal(store: Any, appraisal: Appraisal, kinds: tuple[str, ...]) -> float:
    """Rule 139. The gated charge of the concept the appraiser recognised.

    Only when the id was offered this tick and the recognition is at or above
    `TASTE_CONF_SOLO` (0.8): "D2: uncorroborated recognition never drives the
    gate", and the live cue that would corroborate a lower confidence is a
    perception signal (6.3) this box does not have.
    """
    concept = appraisal.instantiates_id
    conf = as_float(appraisal.instantiates_conf)
    if not concept or concept not in kinds:
        return 0.0
    #: TASK 136 D2: the gate's own constant, from `mind/gate.py` since the
    #: arithmetic moved there. Found by a FAILING TEST rather than by my grep: I
    #: searched for `route.<name>` and this module aliases it as `route_engine`,
    #: which is the "a name is searched in every spelling it takes" rule.
    if conf < gate_engine.TASTE_CONF_SOLO:
        return 0.0
    #: BRIEF 943 (d): the tastes' standing row, never the whole one.
    state = taste_engine.load_standing(store)
    if not state["targets"]:
        return 0.0
    return taste_engine.resolve_concept(state, concept) * conf


def context_for(
    store: Any,
    appraisal: Appraisal,
    meta: dict[str, Any],
    now: float,
    *,
    kinds: tuple[str, ...] = (),
    session_id: str = "reachy",
    tz: str = DEFAULT_TZ,
) -> LoopContext:
    """Assemble `route.Context`'s inputs from the brief's meta and the store."""
    flags = dict(meta.get("flags") or {})
    # `IV:2742-2744`: the orchestrator ORs the model's `addressed` into the
    # brief's flag; `IV:2745-2756` keeps `addressed_strong` stricter than that
    # ("a bare model claim alone can't cancel a private moment", MPI-3 s4c).
    addressed = bool(flags.get("addressed_to_reachy")) or appraisal.addressed
    addressed_strong = bool(flags.get("addressed_strong"))
    rest = None
    try:
        row = store.get("state", "rest")
        rest = (row or {}).get("json")
    except Exception:  # noqa: BLE001
        rest = None
    need = read_state(store, residents.NEED_STATE) or {}
    return LoopContext(
        now=now,
        tz=tz,
        quiet=bool(meta.get("quiet_hours", quiet_hours(now, tz=tz))),
        addressed=addressed,
        addressed_strong=addressed_strong,
        private_moment=bool(flags.get("private_moment")),
        live_call=bool(flags.get("live_call")),
        readiness=as_float((meta.get("mood") or {}).get("readiness")),
        need_levels=dict(need.get("levels") or {}),
        need_acted_at=dict(need.get("acted_at") or {}),
        lane=need.get("lane"),
        last_turn_at=residents.last_turn_at(store, session_id, now),
        resting_depth=gate_engine.resting_depth(
            rest if isinstance(rest, dict) else None, now
        ),
        taste_signal=taste_signal(store, appraisal, kinds),
        curiosity=meta.get("curiosity"),
    )


def resolve(store: Any, appraisal: Appraisal, ctx: LoopContext) -> dict[str, Any]:
    """`route.tick` with this tick's bid. Persists the route state itself."""
    bid = route_engine.Bid(
        drive=appraisal.drive,
        salience=float(appraisal.salience),
        suggest=appraisal.suggest,
        impulse=appraisal.impulse,
        bind=bool(ctx.bind),
        # `IV:2783`, `IV:2780-2790`: the two novelty gates damp the pressure.
        damp_pressure=bool(ctx.dup_impulse or ctx.dup_scene),
    )
    route_ctx = route_engine.Context(
        now=ctx.now,
        quiet=ctx.quiet,
        addressed=ctx.addressed,
        addressed_strong=ctx.addressed_strong,
        readiness=ctx.readiness,
        need_levels=ctx.need_levels or {},
        need_acted_at=ctx.need_acted_at or {},
        last_turn_at=ctx.last_turn_at,
        resting_depth=ctx.resting_depth,
        live_call=ctx.live_call,
        private_moment=ctx.private_moment,
        taste_signal=ctx.taste_signal,
        tz=ctx.tz,
    )
    decision = route_engine.tick(store, ctx.now, bid=bid, ctx=route_ctx)
    # 4.1's "dup note -> hold" (`IV:2856-2859`): a note verdict on a duplicate
    # impulse is downgraded and never filed.
    if decision.get("tier") == "note" and ctx.dup_impulse:
        decision["tier"] = "hold"
        decision["decision"] = "hold"
        decision["why"] = "dup note -> hold"
    return decision


# ------------------------------------------------------------- the effects


@row_writer
def apply_emotion(
    store: Any,
    tag: str,
    intensity: float,
    *,
    now: float,
    nuance: str = "",
    source: str = "inner_voice",
    tz: str = DEFAULT_TZ,
    cause: str | Callable[[Mapping[str, Any]], str] | None = None,
    refresh: bool = False,
) -> bool:
    """`mood.py emotion`, in process (6.4: "no `/usr/bin/python3` fan-out").

    BRIEF 628: a same-tag feeling is a raise like any other -- rule 31's
    build and 627's fast push for its cause -- so a thought that keeps
    returning builds.

    BRIEF 703 (1): `cause` is the push's cause key (default `"<source>:<tag>"`),
    or a function of the mood row that names it, so a caller can key on a
    live trace the row already holds. (2): `refresh=True` is a feeling of
    something already felt -- the duplicate guard's repeat -- and refreshes
    its episode with no push (`mood.refresh_episode`).
    """
    state = read_state(store, mood_engine.STATE)
    if not state:
        # A mood tick has not run yet. Seeding one here would race the mood
        # engine's own cold start, so the nudge is dropped and said so.
        log.info("effects: no mood state yet; the %s episode is dropped", tag)
        return False
    if refresh:
        mood_engine.refresh_episode(state, tag, intensity, now=now,
                                    nuance=truncate(nuance, NUANCE_CHARS) or None,
                                    source=source)
        return _save_mood(store, state, now)
    mood_engine.raise_episode(
        state,
        tag,
        intensity,
        now=now,
        nuance=truncate(nuance, NUANCE_CHARS) or None,
        source=source,
        cause=cause(state) if callable(cause) else cause,
        tz=tz,  # BRIEF 627: the episode's fast-layer push re-derives the lines
    )
    return _save_mood(store, state, now)


def _save_mood(store: Any, state: dict[str, Any], now: float) -> bool:
    """BRIEF 847: the mood row saved without the moves noted on it, then each
    move on the mood's ledger (`mood.write_moves`), after the save."""
    moves = mood_engine.take_moves(state)
    wrote = save_guarded(store, mood_engine.STATE, state, writer=WRITER)
    mood_engine.write_moves(store, moves, now, writer=WRITER)
    return wrote


def feel_intensity(salience: float) -> float:
    """`IV:2298-2301`, verbatim."""
    return clamp(FEEL_BASE + FEEL_PER_SALIENCE * as_float(salience), FEEL_MIN, FEEL_MAX)


def mark_moment(
    store: Any, moment: str, *, now: float, source: str, significance: str = "high",
    rests: Mapping[str, Any] | None = None,
) -> int | None:
    """`moments.admit` as `brain.tools.memory.mark_moment`'s ledger row.

    The tool's shape verbatim (`memory.py:382-401`) with `run_id` and
    `session_id` null -- no run made this -- and `source` naming which effect
    admitted it (`felt_unnamed`, `rest`), which is `moments.py`'s own column.
    """
    # Task 20 Part B.3 (task 18 C9's owed wiring): the payload is shaped in
    # `mind.residents.admit_moment` and nowhere else. This function keeps its
    # own name, its own `significance="high"` default and its own `writer`, and
    # hands the shaping over -- so the two processes still sign their rows
    # differently while the row itself can no longer drift between them.
    from mind.residents import admit_moment

    return admit_moment(
        store, moment, now=now, source=source, significance=significance, writer=WRITER,
        rests=rests,
    )


#: BRIEF 443 (3): what a note did, so the inner life's pass knows.
WONDER_MINTED = "minted"
WONDER_REARMED = "rearmed"
WONDER_REFUSED = "refused"
#: BRIEF 638 (4): a question he has already answered is not written again.
WONDER_ANSWERED = "answered"


def curiosity_target(store: Any, question: str, *, now: float) -> tuple[str, str]:
    """BRIEF 443: the row a note of `question` would land on, and how.

    Its own key when that row is open (a re-note); else an open row it
    near-duplicates (`curiosity.near_open`); else its own key, minted.
    """
    from mind.curiosity import is_open, near_open

    from ..tools.memory import curiosity_key

    key = curiosity_key(question)
    existing = _raw_state(store, key)
    if existing is not None and is_open(existing):
        return key, WONDER_REARMED
    near = near_open(store, question, now=now, exclude=(key,))
    if near is not None:
        return near[0], WONDER_REARMED
    return key, WONDER_MINTED


def note_curiosity_outcome(
    store: Any, question: str, *, now: float, rests_on: str | None, rests_ref: str = "",
    why: str = "", topic: str | None = None, thought: str | None = None,
) -> tuple[str, str | None]:
    """BRIEF 957: `rests_on` (and `rests_ref`) is REQUIRED: what the
    question's premise rests on (`own_word.RESTS`), judged before anything
    is written; a guess is kept with its question marked as one.

    BRIEF 443: `note_curiosity`, saying which happened -- minted, re-armed or
    refused -- with the key it landed on.

    A near-duplicate of ANOTHER open row re-arms that row (`curiosity.rearm`:
    `times` + 1, `last_touched_ts`, this note's origin on its `why`) and writes
    no sibling; a re-note of its own open row is a re-arm by key, as before.
    """
    if not str(question or "").strip():
        return WONDER_REFUSED, None
    from mind.curiosity import answered, rearm

    #: BRIEF 638 (4): THE INNER LIFE DOES NOT MINT A QUESTION HE ANSWERED.
    #: One his stored answer covers (`curiosity.answered`) lands nowhere; a
    #: new question on the topic asks what the answer does not hold.
    if answered(store, question):
        return WONDER_ANSWERED, None
    #: BRIEF 957: WHAT THE QUESTION'S PREMISE RESTS ON, judged by code (12-11:
    #: thirteen questions on one reply's invented diary). Its own words alone
    #: are refused; a guess is kept with the row's `rests_on` saying so and
    #: its thought (the claim it wondered from) marked as one. The question
    #: is the line it may ask him and asserts nothing: its words stay.
    from mind import own_word

    verdict = own_word.gate(store, site="note_curiosity", text=question, rests_on=rests_on,
                            ref=rests_ref, now=now, writer=WRITER)
    if verdict["outcome"] == own_word.REFUSED:
        return WONDER_REFUSED, None
    if verdict["outcome"] == own_word.STORED_GUESS and thought:
        thought = own_word.marked(thought)

    from ..tools.memory import curiosity_key

    target, how = curiosity_target(store, question, now=now)
    if target != curiosity_key(question) and rearm(
            store, target, now=now, origin=str(why or "live"), writer=WRITER):
        return WONDER_REARMED, target
    key = _write_curiosity(store, question, now=now, why=why, topic=topic, thought=thought,
                           rests=own_word.row_fields(verdict))
    if key is None:
        return WONDER_REFUSED, None
    return (how if key == target else WONDER_MINTED), key


def note_curiosity(
    store: Any, question: str, *, now: float, rests_on: str | None, rests_ref: str = "",
    why: str = "", topic: str | None = None
) -> str | None:
    """The key a note landed on (BRIEF 443: possibly a near-duplicate's), or None."""
    return note_curiosity_outcome(store, question, now=now, rests_on=rests_on,
                                  rests_ref=rests_ref, why=why, topic=topic)[1]


def _write_curiosity(
    store: Any, question: str, *, now: float, why: str = "", topic: str | None = None,
    thought: str | None = None, rests: Mapping[str, Any] | None = None,
) -> str | None:
    """`curiosity.py add --ephemeral --origin live` as `note_curiosity`'s rows.

    The tool writes one `state` row keyed `curiosity.<slug>` and one `ledger`
    row (`memory.py:403-441`); this writes the same two, with `origin: "live"`
    and `ephemeral: true` so the curiosity engine (task 15) can tell a question
    the robot was asked from one it bubbled up on its own.
    """
    from mind.residents import KIND_FIELD, KIND_QUESTION

    from ..tools.memory import CURIOSITY_CARRIED, curiosity_key

    key = curiosity_key(question)
    payload = {
        "question": truncate(question, 2000),
        "topic": topic,
        "why": truncate(why, 2000) or None,
        "status": "open",
        #: **295 STEP 1: A QUESTION, AND IT SAYS SO.** This writer builds a
        #: FRESH payload on every note, so the field is written here rather
        #: than carried: a row this path rewrote would otherwise lose a kind
        #: another writer had set, which is the `CURIOSITY_CARRIED` shape
        #: (task 258) in its other direction. The constant is imported from
        #: the one owner -- reader and writer share the key as one constant.
        KIND_FIELD: KIND_QUESTION,
        "origin": "live",
        "ephemeral": True,
        "salience": CURIOSITY_SPIKE_TO,
        "run_id": None,
        "session_id": None,
        "last_seen": iso(now),
        #: **439: A NOTE IS A TOUCH.** Minted or re-noted (`times` + 1), the
        #: question was just thought about, so the decay pass's 3 h ephemeral
        #: abandon counts from here (`curiosity.touched_at`). Without it every
        #: row this writer made read its staleness off the decay pass's own
        #: stamp and could never age out.
        "last_touched_ts": now,
        #: BRIEF 697c (2): a WONDER's own words, beside the line to him the
        #: row is asked by (697 B's `thought`); absent for every other note.
        **({"thought": truncate(thought, 2000)} if thought else {}),
        #: BRIEF 957: what its premise rests on.
        **dict(rests or {}),
    }
    # `store.set` directly, not `mind.common.write_state`: the curiosity rows
    # are the memory tool's keys (`curiosity.<slug>`, `memory.py:147`) and are
    # read by the same tool, so they must NOT take the mind's `mind.` prefix.
    existing = _raw_state(store, key) or {}
    payload["first_seen"] = existing.get("first_seen") or payload["last_seen"]
    payload["times"] = int(as_float(existing.get("times"))) + 1
    #: **TASK 258: THE FIELDS THIS WRITER DOES NOT OWN SURVIVE IT.** The
    #: payload above is built fresh every call, so until now a re-ask of a
    #: question dropped everything another writer had put on the row. That
    #: was invisible while `first_seen` and `times` were the only such
    #: fields -- both carried here by hand -- and becomes data loss the
    #: moment `details` exists: four tool calls of research, erased by the
    #: next mention of the same question, with the pass's own row still
    #: counting the DETAIL it wrote. The set is `tools/memory.py`'s, imported
    #: by both writers, so a third one is not left to rediscover this.
    for _name in CURIOSITY_CARRIED:
        if _name not in payload and _name in existing:
            payload[_name] = existing[_name]
    try:
        store.set("state", key, {"json": payload}, writer=WRITER)
    except Exception:  # noqa: BLE001 - a refused write is not a lost tick
        log.warning("effects: curiosity %s could not be written", key, exc_info=True)
        return None
    append_ledger(
        store,
        MEMORY_SOURCE,
        {
            "event": "note_curiosity",
            "family": MEMORY_FAMILY,
            "run_id": None,
            "session_id": None,
            "key": key,
            **{
                k: v
                for k, v in payload.items()
                if k not in ("last_seen", "times", "first_seen", "last_touched_ts")
            },
        },
        writer=WRITER,
    )
    return key


def _raw_state(store: Any, key: str) -> dict[str, Any] | None:
    """One `state` row by its literal key, with no `mind.` prefix."""
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001
        return None
    payload = (row or {}).get("json")
    return payload if isinstance(payload, dict) else None


def spike_curiosity(store: Any, key: str, now: float) -> bool:
    """`curiosity.py spike --id`: back to 0.95, and the touch is stamped."""
    row = _raw_state(store, key)
    if not row:
        return False
    #: BRIEF 740 (1): the in-view salience is the console's setting, read now.
    from mind import prices as mind_prices

    row["salience"] = mind_prices.one(store, mind_prices.IN_VIEW_SALIENCE)
    row["last_spiked"] = iso(now)
    row["status"] = row.get("status") or "open"
    try:
        store.set("state", key, {"json": row}, writer=WRITER)
    except Exception:  # noqa: BLE001
        return False
    return True


def capture_told_silent(store: Any, now: float) -> bool:
    """`IV:2134-2157`: "be quiet", "not now", "shut up" stamp `told_silent_at`."""
    heard = residents.heard_window(store, now)
    recent = [h for h in heard if now - as_float(h.get("ts")) <= TOLD_SILENT_WINDOW_S]
    if not any(route_engine.TOLD_SILENT_RE.search(str(h.get("text") or "")) for h in recent):
        return False
    return stamp_told_silent(store, now)


def stamp_told_silent(store: Any, now: float) -> bool:
    """The stamp itself: `told_silent_at = now` on the route state. BRIEF 886:
    `capture_told_silent`'s write, and the one `GateStack.note_quiet_tool`
    makes when the reply's `go_quiet` read his "be quiet" in other words."""
    state = route_engine.load(store, now)
    state["told_silent_at"] = now
    return write_state(store, route_engine.STATE, state, writer=WRITER)


def _stamp(state: dict[str, Any], key: str) -> float | None:
    value = as_float(state.get(key), float("-inf"))
    return value if value != float("-inf") else None


def curiosity_pressure(state: dict[str, Any], now: float) -> float:
    """BRIEF 486: the larger of what the last attempt and the last create
    leave on the next bubble. PURE."""
    return max(pressure(_stamp(state, "last_curiosity_attempt_at"), now=now,
                        weight=CURIOSITY_ATTEMPT_W, half_life=CURIOSITY_ATTEMPT_COOLDOWN_S),
               pressure(_stamp(state, "last_curiosity_create_at"), now=now,
                        weight=CURIOSITY_CREATE_W, half_life=CURIOSITY_CREATE_REFRACT_S))


def curiosity_want(salience: int | float) -> float:
    """BRIEF 486: a bubble's want: its salience over the floor. PURE."""
    return float(salience) / float(CURIOSITY_FLOOR)


def curiosity_allowed(state: dict[str, Any], salience: int, now: float) -> tuple[bool, str]:
    """`IV:2916-2920`: the floor, then (BRIEF 486) the attempt's and the
    create's pressure against the bubble's want (was the two windows)."""
    if salience < CURIOSITY_FLOOR:
        return False, f"salience {salience} < floor {CURIOSITY_FLOOR}"
    pressed, want = curiosity_pressure(state, now), curiosity_want(salience)
    if pressed > want:
        return False, f"{CURIOSITY_HELD_BY} {pressed:.2f} > want {want:.2f}"
    return True, ""


# ------------------------------------------------------------- the pass


def apply(
    store: Any,
    appraisal: Appraisal,
    decision: dict[str, Any],
    ctx: LoopContext,
    *,
    curiosity_create: bool = False,
) -> dict[str, Any]:
    """Every effect a verdict earns, and the `route` ledger row that records it.

    Returns what was done, so `/health.mind` and the tests can read it without
    re-querying the store.
    """
    now = ctx.now
    tier = str(decision.get("tier") or "hold")
    # D8: computed here, on the row below, and never passed to the mood engine.
    ignored = route_engine.feel_effect(appraisal.drive, appraisal.salience, appraisal.impulse)
    done: dict[str, Any] = {
        "tier": tier,
        "feel": None,
        "moment": None,
        "curiosity": None,
        "spiked": None,
        "feel_deltas_ignored": {"dv": ignored["dv"], "da": ignored["da"]},
    }

    if tier == "feel":
        intensity = feel_intensity(appraisal.salience)
        if apply_emotion(
            store,
            str(ignored["tag"]),
            intensity,
            now=now,
            nuance=appraisal.impulse,
            tz=ctx.tz,
        ):
            done["feel"] = {"tag": ignored["tag"], "intensity": round(intensity, 3)}

    # `IV:1830-1844`, "Record-only; never behaviour": regardless of tier.
    if (
        appraisal.felt_unnamed_gist
        and as_float(appraisal.felt_unnamed_conf) >= FELT_ADMIT_CONF
    ):
        done["moment"] = mark_moment(
            store, appraisal.felt_unnamed_gist, now=now, source="felt_unnamed"
        )

    if tier in ("note", "act") and curiosity_create:
        state = route_engine.load(store, now)
        ok, why = curiosity_allowed(state, appraisal.salience, now)
        state["last_curiosity_attempt_at"] = now
        if ok and appraisal.impulse:
            #: BRIEF 957: an appraiser's impulse is its guess (no ref of what
            #: happened is in its reply), kept marked as one.
            from mind import own_word

            key = note_curiosity(
                store, appraisal.impulse, now=now, rests_on=own_word.GUESS,
                why=f"{appraisal.drive} impulse"
            )
            if key:
                state["last_curiosity_create_at"] = now
                done["curiosity"] = key
        else:
            done["curiosity"] = {"skipped": why or "no impulse"}
        write_state(store, route_engine.STATE, state, writer=WRITER)

    if tier == "act":
        carrier = ctx.curiosity or {}
        if carrier.get("id"):
            # `IV:2923-2926`, off the wake's critical path.
            if spike_curiosity(store, str(carrier["id"]), now):
                done["spiked"] = carrier["id"]
        residents.mark_lane_acted(store, decision.get("lane") or ctx.lane, now)

    append_ledger(
        store,
        DECISION_LEDGER_SOURCE,
        build_decision_row(appraisal, decision, tier=tier, effects=done, now=now),
        writer=WRITER,
    )
    return done


def record_appraisal(
    store: Any,
    *,
    now: float,
    brief_key: str,
    appraisal: Appraisal | None,
    telemetry: dict[str, Any],
    present: bool,
    tier: str | None = None,
    why: str = "",
) -> None:
    """`inner_voice_thoughts.jsonl` + `inner_voice_status.json`, as two rows.

    The ledger row is the thought (one per appraisal, `source = "appraiser"`);
    the `state` row is the status the console reads, overwritten each tick.

    **`tier` is the model tier and `route` is the verdict** (defect D-D2,
    `docs/results/14-mind-slice-1.md` D.9.6). The `tier` argument is the
    routing decision -- `hold`, `note`, `feel` or `act` -- and it was written
    into a key called `tier` in both rows. In the `ledger` row the mistake was
    invisible, because `**telemetry` follows it and telemetry's own `tier`
    (`a`, the tier the appraiser called) overwrote it; in the `state` row
    telemetry is nested, so nothing overwrote it and
    `/health.mind.last_appraisal.tier` reported `"hold"`, which is not a tier.
    Both rows now carry both names, from the same two sources, and neither
    depends on the order the dict is built in.
    """
    model_tier = telemetry.get("tier")
    payload = appraisal.as_dict() if appraisal is not None else None
    append_ledger(
        store,
        APPRAISER_LEDGER_SOURCE,
        {
            "event": "appraisal",
            "ts": now,
            "at": iso(now),
            "present": present,
            "appraisal": payload,
            "route": tier,
            "why": why,
            **{k: v for k, v in telemetry.items() if k != "reply"},
            "tier": model_tier,
        },
        writer=WRITER,
    )
    write_state(
        store,
        "mind.appraisal",
        {
            "ts": now,
            "at": iso(now),
            "brief_key_len": len(brief_key),
            "present": present,
            "appraisal": payload,
            "tier": model_tier,
            "route": tier,
            "why": why,
            "telemetry": {k: v for k, v in telemetry.items() if k != "reply"},
        },
        writer=WRITER,
    )


def rest_beat(store: Any, *, now: float, resting: bool, reason: str = "") -> int | None:
    """`IV:2512-2545`: `moments.admit(source="rest")` on a doze/wake flip.

    The producer -- the rest gate's own flip -- is task 15's to wire; this is
    the effect it calls, kept here so 1.2's row has a home now.
    """
    prose = "settled into a doze" if resting else "came back up out of the doze"
    if reason:
        prose = f"{prose} ({reason})"
    return mark_moment(store, prose, now=now, source="rest", significance="normal")


def directed_bid_met(store: Any, now: float, *, tz: str = DEFAULT_TZ) -> bool:
    """`IV:2757-2767`: the affectionate nudge a wordless bid always earns.

    No producer until perception (6.3) detects the gesture; kept so the rule
    exists in one place when it does.
    """
    return apply_emotion(
        store,
        DIRECTED_TAG,
        DIRECTED_INTENSITY,
        now=now,
        nuance=DIRECTED_NUANCE,
        tz=tz,
    )


def stance_readiness(store: Any) -> float:
    return mood_engine.readiness(read_state(store, mood_engine.STATE))


def mood_age_s(store: Any, now: float) -> float | None:
    state = read_state(store, mood_engine.STATE) or {}
    ts = epoch(state.get("ts"))
    return None if ts is None else now - ts


__all__ = [
    "CURIOSITY_ATTEMPT_COOLDOWN_S",
    "CURIOSITY_CREATE_REFRACT_S",
    "CURIOSITY_FLOOR",
    "DECISION_LEDGER_SOURCE",
    "build_decision_row",
    "LoopContext",
    "apply",
    "apply_emotion",
    "capture_told_silent",
    "stamp_told_silent",
    "context_for",
    "curiosity_allowed",
    "curiosity_pressure",
    "curiosity_want",
    "CURIOSITY_ATTEMPT_W",
    "CURIOSITY_CREATE_W",
    "CURIOSITY_HELD_BY",
    "directed_bid_met",
    "feel_intensity",
    "mark_moment",
    "note_curiosity",
    "record_appraisal",
    "resolve",
    "rest_beat",
    "spike_curiosity",
    "taste_signal",
]
