"""Loom, and the arm-and-fire mechanism Reverie shares with it.

`docs/rules/mind-faculties.md` s10.1 is one table for both: they have the same
substrate, the same grounding gate, the same arm and the same writeback, and
differ only in prompt, refractory, phase offset and arm cap
(`inner_voice.py:710-714` and `:737-741` run both through the same
`_maybe_run`). So the mechanism is written once, here, and `mind/reverie.py`
is the second `Spec` over it. Neither has a store script of its own in
RRRobot -- D8: "Loom and Reverie have no store script of their own; they live
entirely inside `inner_voice.py` and arm curiosities" -- so the arm *is* the
faculty's whole durable output.

The three rules that make this more than a thought generator:

* **Grounding** (`inner_voice.py:616-667`, `moments.py:98-107`): every cited
  anchor id must resolve to a real moment or lived beat, and at least one
  watch term must trace to a real beat's text. "a glib analogy armed on a
  fabricated id can never reach behavior."
* **The arm's own life** (task 178): an arm lives `arm_ttl_s` unless it is
  voiced, resolved or re-armed. BRIEF 590: the arm cap is gone (four live
  `loom-*` arms, three `reverie-*`, from `inner_voice.py:655`; from 486 the
  weakest displaced at the cap) and so is the reflective budget's ten
  (`residents.BUDGET_OFFERED_PER_TICK` is now what the gate is offered per
  tick, a view). Decisions 83 and 187: no count throws away a realization the
  robot still holds; it leaves by its shelf life.
* **The writeback** (`inner_voice.py:515-526`): a realization folds back into
  memory only once it was actually *voiced*, verified by exact run identity.
  "no confab-laundering of glib thoughts." The drain is
  `mind.residents.writeback_drain`; this module only records the pending.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from . import agenda, cooling, curiosity, fragment, hearing, recount, residents, topics
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    iso,
    read_state,
    spelled,
    truncate,
    write_state,
)
from .labels import SEEABLE_WATCH_LINE

log = logging.getLogger("mind.loom")

WRITER = "mind.loom"

#: Migration 0008 gave each of the five reflective faculties its own
#: `ledger.source`, spelled exactly as the faculty name. This module runs two
#: of them off one `Spec` (loom here, reverie in `mind.reverie`), so the write
#: sites take the source from `spec.name` and this constant is loom's own.
LEDGER_SOURCE = "loom"

#: `inner_voice.py:412-416,480-482,710-714` and `IV:480-482`: loom's row of
#: the s10 table. The knob's *code* default is False (all five are, 2026-06-30);
#: arch.md s3.9 records that Loom, Reverie and Preoccupation "have since earned
#: arm-and-fire voice paths", which is the live value the port defaults to.
REFRACTORY_S = 900.0
OFFSET_S = 0.0
#: **BRIEF 590: NO ARM CAP** (it was loom's 4 and reverie's 3; decisions 83
#: and 187). 486 had made the cap a competition -- at the cap the weakest
#: live arm was archived `displaced` by the newcomer -- and that was still a
#: count throwing away a realization inside its own life (live 11-15 to
#: 11-20, 16 reverie arms displaced). Every arm now stands until its own
#: rule: `arm_ttl_s`, voiced, resolved, or re-armed by a near-duplicate. The
#: cap seldom held the model call back (it did so only while every live arm
#: stood at a newcomer's `residents.ARM_SALIENCE`, and the decay pass lowers
#: an arm within 300 s of its birth), so the pass rate is what it was.
#: BRIEF 484: no longer a window that refuses; `mind.pursuit` reads it as the
#: half-life of the last opportunity's pressure.
OPPORTUNITY_REFRACTORY_S = 10800.0
WRITEBACK_DEFAULT = True
ENABLED_DEFAULT = True

#: `inner_voice.py:582-611`: "recent moments plus lived beats". The two windows
#: are preoccupation's (s10.3, three days of moments and five of lived beats);
#: `_reflective_substrate` shares that reader.
MOMENTS_S = 3 * 86400.0
LIVED_S = 5 * 86400.0
#: **THE SHELF LIFE OF A LOOM ARM, AND WITHOUT IT THE CAP NEVER TURNS OVER**
#: (task 178). In RRRobot an arm was consumed when its realisation was VOICED
#: (the writeback drain), so four arms were four at a time and not four ever;
#: here speech is gated, nothing voices one, and `arm_curiosity`'s
#: `expires_in_s` defaulted to None, so `DURABLE_ABANDON_S` (30 days untouched)
#: was the only release. Measured on gx10-1 2026-10-14: 4 of 4 arms held since
#: 2026-10-02 and every pass since returned `nothing to work on` -- four
#: thoughts per thirty days by construction.
#:
#: FIVE DAYS, which is `LIVED_S`, and the equality is the reason and not a
#: coincidence: an arm rests on beats drawn from that window, so when it
#: expires the lived record it was derived from has itself turned over
#: completely. A loom realisation is about a PATTERN in that record, which is
#: why it outlives a wish -- preoccupation's `ARM_TTL_S` is 2 days and
#: reverie's is the same 2 for the same reason. Turnover at the cap: 4 arms per
#: 5 days, about 24 thoughts per 30 days against the 4 measured above.
ARM_TTL_S = LIVED_S
SUBSTRATE_MIN = 3
SUBSTRATE_MAX = 16
#: BRIEF 613: the watch terms a realization (or a reverie, which `apply`
#: parses too) keeps: the clip and the prompts' "up to".
WATCH_TERMS_MAX = 4
#: `inner_voice.py:472-473`: the LAN Qwen "thinking-off 35B", which 6.4 maps
#: to Tier B. Nothing in the rules carries a priority (s2, "Priority | none
#: exists"); 6.4 puts the Tier B consumers at priority 1.
TIER = "b"
PRIORITY = 1
#: 697 B: 220 held one sentence, ids and terms; the call now also writes
#: the line to him (at most `residents.TO_HIM_WORDS` words).
MAX_TOKENS = 300
TIMEOUT_S = 20.0

SYSTEM = (
    "You are the quiet part of a robot's mind, looking for one connection "
    "between things that have actually happened here. "
    #: BRIEF 697 B (2): the beats by who, and the sentence in its voice.
    + residents.BEATS_ARE + " "
    "Answer with ONE realization in a sentence, the ids of the beats it rests "
    f"on, and up to {spelled(WATCH_TERMS_MAX)} watch terms -- concrete words from those beats that "
    "would tell you the thread is live again. Cite only ids you were given. "
    "If nothing connects, answer with an empty realization. "
    + residents.THOUGHT_LINE + " "
    #: BRIEF 740 (5): in "I", and what it is about, in the same call.
    + residents.REALISE_LINE + " "
    #: 697 B, planning's ruling: the line to him, asked separately.
    + residents.TO_HIM_LINE
    #: BRIEF 449 RULING (11): a watch term the camera can see, when it can.
    + SEEABLE_WATCH_LINE
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["realization", residents.ABOUT_FIELD, "beat_ids", "watch_terms",
                 residents.TO_HIM_FIELD],
    "properties": {
        "realization": {"type": "string"},
        #: BRIEF 740 (5): what the realisation is about, decided in the same call.
        residents.ABOUT_FIELD: {"type": "string", "enum": list(residents.ABOUTS)},
        #: 697 B, planning's ruling: the line to him, or NONE.
        residents.TO_HIM_FIELD: {"type": "string"},
        "beat_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        "watch_terms": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
    },
}


@dataclass(frozen=True)
class Spec:
    """One faculty's row of the s10 table. Loom and Reverie are two of these."""

    name: str
    prefix: str
    refractory_s: float
    offset_s: float
    opportunity_refractory_s: float
    #: Seconds an arm stays live if nothing voices it. REQUIRED, with no
    #: default: a default here would be a shelf life nobody chose, and the
    #: whole of task 178 is that the absent one read as "forever". Two
    #: construction sites, LOOM and REVERIE, both checked in this commit.
    arm_ttl_s: float
    system: str
    writer: str
    enabled_default: bool = True
    writeback_default: bool = True
    tier: str = TIER
    priority: int = PRIORITY
    max_tokens: int = MAX_TOKENS
    timeout_s: float = TIMEOUT_S


LOOM = Spec(
    name="loom",
    prefix="loom-",
    refractory_s=REFRACTORY_S,
    offset_s=OFFSET_S,
    opportunity_refractory_s=OPPORTUNITY_REFRACTORY_S,
    arm_ttl_s=ARM_TTL_S,
    system=SYSTEM,
    writer=WRITER,
    enabled_default=ENABLED_DEFAULT,
    writeback_default=WRITEBACK_DEFAULT,
)


@dataclass
class Pass:
    """The call to make, and what the answer will be judged against."""

    spec: Spec
    system: str
    user: str
    schema: dict[str, Any] = field(default_factory=lambda: dict(SCHEMA))
    beats: tuple[residents.Beat, ...] = ()
    #: How many of this faculty's arms had expired unspoken at `prepare` --
    #: carried to the row (task 178 step 2).
    expired: int = 0
    max_tokens: int = MAX_TOKENS
    timeout_s: float = TIMEOUT_S
    tier: str = TIER
    priority: int = PRIORITY
    #: BRIEF 697c (1): the vectors the brain makes at minting -- the line to
    #: him and every open item's line, by their words
    #: (`brain.mind_loop.line_repeat`); None, no repeat is judged.
    lines: Mapping[str, Sequence[float]] | None = None


def render(beats: Sequence[residents.Beat]) -> str:
    #: BRIEF 697 B (2): by who, not by source name (`residents.render_beats`).
    return residents.render_beats(beats)


def prepare(store: StoreLike, now: float, spec: Spec = LOOM, *, session_id: str = "",
            his_sources: Sequence[str] = ()) -> Pass | None:
    """The substrate. `None` when there is nothing to do.

    BRIEF 590: no arm cap is checked (it refused the pass or displaced the
    weakest arm); the substrate and the refractory decide whether it runs.
    """
    #: Counted HERE and not in `apply`, so a count is never taken after the
    #: new arm was written.
    expired = len(residents.expired_arms(store, spec.prefix, now))
    beats = residents.substrate(store, now, moments_s=MOMENTS_S, lived_s=LIVED_S,
                                session_id=session_id, his_sources=his_sources)
    if len(beats) < SUBSTRATE_MIN:
        return None
    #: BRIEF 443: HIS TURNS KEEP THEIR PLACE. The newest sixteen by time are
    #: mostly doze beats (556 `rest` moments in 14 days on the live store
    #: against 50 the robot marked itself), so the turns are taken first and
    #: the moments fill the rest; with no turns this is the old cut exactly.
    turns = [b for b in beats if b.kind == residents.TURN_KIND]
    others = [b for b in beats if b.kind != residents.TURN_KIND]
    beats = tuple(sorted(turns + others[-(SUBSTRATE_MAX - len(turns)):],
                         key=lambda b: b.ts))
    #: BRIEF 368 (amendment 17:03Z): THE PASS IS SHOWN WHAT HAS BEEN RAISED,
    #: and whether he took it up, so it does not re-derive the same subject
    #: from the same record. "" when nothing was raised: the prompt is then
    #: exactly what it was.
    raised = agenda.raised_block(store, now=now)
    #: BRIEF 638c: AND WHAT HE HAS TOLD IT ON THE BEATS' TOPIC, in his words,
    #: so it stops circling a question he settled (the glow he said is a
    #: mouse charger drew fourteen realizations after his answer). "" when he
    #: told nothing on it: the prompt is then exactly what it was.
    text = render(beats)
    told = curiosity.told_block(store, text)
    return Pass(
        spec=spec,
        system=spec.system,
        user=text + (f"\n\n{told}" if told else "") + (f"\n\n{raised}" if raised else ""),
        beats=beats,
        expired=expired,
        max_tokens=spec.max_tokens,
        timeout_s=spec.timeout_s,
        tier=spec.tier,
        priority=spec.priority,
    )


def apply(
    store: StoreLike, now: float, reply: Mapping[str, Any] | None, pass_: Pass
) -> dict[str, Any]:
    """The grounding gate, then the arm (`inner_voice.py:616-667`, `:655`)."""
    spec = pass_.spec
    #: ON EVERY OUTCOME, not only the armed one: a pass that was let through by
    #: an expiry and then found nothing is exactly the row an audit of "how
    #: many thoughts expired unspoken" must not lose (task 178 step 2).
    expired = {"expired": pass_.expired}
    if not isinstance(reply, Mapping):
        return _record(store, now, spec, {"armed": None, "why": "no answer", **expired})
    realization = truncate(reply.get("realization"), 400).strip()
    if not realization:
        return _record(store, now, spec, {"armed": None, "why": "nothing connected", **expired})
    watch = [str(t).strip() for t in (reply.get("watch_terms") or [])
             if str(t).strip()][:WATCH_TERMS_MAX]
    beats, why = residents.grounded(
        store, [str(b) for b in (reply.get("beat_ids") or [])], watch
    )
    if not beats:
        return _record(store, now, spec, {"armed": None, "why": why, **expired})
    #: **BRIEF 443: SPECULATION IS NEVER EVIDENCE** (personality.md section 8).
    #: A realization every cited row of which is the inner life's own -- its
    #: notes, reflections, doze beats -- is not written, and the refusal is
    #: counted on its own ledger row.
    if not residents.outside_ground(beats):
        residents.record_refused(store, now=now, faculty=spec.name,
                                 reason=residents.WHY_INNER_LIFE_ONLY, beats=beats,
                                 writer=spec.writer)
        return _record(store, now, spec, {
            "armed": None, "why": residents.WHY_INNER_LIFE_ONLY,
            "beat_ids": [b.id for b in beats], **expired})
    #: BRIEF 803: A CITED TURN OF HIS THAT WAS CUT OFF ARMS NOTHING. A
    #: fragment is clarified in the exchange it was heard in, or never: the
    #: refusal is counted (`fragment.refused`, and 443's `curiosity.refused`).
    cut = fragment.refused_on(store, site=spec.name, refs=[b.id for b in beats],
                              now=now, writer=spec.writer)
    if cut is not None:
        residents.record_refused(store, now=now, faculty=spec.name,
                                 reason=residents.WHY_FRAGMENT, beats=beats,
                                 writer=spec.writer)
        return _record(store, now, spec, {
            "armed": None, "why": residents.WHY_FRAGMENT, "fragment": list(cut),
            "beat_ids": [b.id for b in beats], **expired})
    #: BRIEF 825: A REALIZATION THAT IS A DOUBT ABOUT WHAT WAS HEARD ARMS
    #: NOTHING (`mind.hearing`).
    line_words = str(reply.get(residents.TO_HIM_FIELD) or "")
    heard = hearing.refused_on(store, site=spec.name, text=[realization, line_words],
                               refs=[[b.id for b in beats], realization, line_words],
                               now=now, writer=spec.writer)
    if heard is not None:
        why = residents.WHY_HEARING[heard[0]]
        residents.record_refused(store, now=now, faculty=spec.name, reason=why,
                                 beats=beats, writer=spec.writer)
        return _record(store, now, spec, {
            "armed": None, "why": why, "hearing": heard[0],
            "beat_ids": [b.id for b in beats], **expired})
    #: **697 B, PLANNING'S RULING: THE THOUGHT IS KEPT, THE ARM IS THE LINE TO
    #: HIM.** The realization is the robot's own thought and is kept on this
    #: pass's row whatever follows; the curiosity arm -- and so every agenda
    #: item it becomes -- is minted ONLY from the line to him. NONE, or a line
    #: `to_him_line` refuses (over the word limit, not said to him, a reading
    #: of him), mints no arm: still a thought, not quieted.
    #: The thought is still compared with the thoughts before it (the dedup,
    #: join and re-arm below are unchanged); only what an arm is asked by is
    #: the line.
    thought = {"thought": realization}
    #: BRIEF 686 (2): A PATTERN ABOUT THE ROBOT IS OFFERED TO ITS SELF-LEDGER,
    #: the cited beats as the rows it rests on (only the lived ones count,
    #: `selfhood.resolve`). Whatever becomes of the offer, the pass goes on.
    if spec.name == LOOM.name:
        from . import selfhood

        if selfhood.about_self(realization):
            try:
                cited = " ".join(b.id for b in beats)
                #: BRIEF 957: the field from the beats it cites (`ground_of`).
                from .own_word import ground_of

                on, ref = ground_of(store, cited)
                offered = selfhood.offer(store, realization, origin=selfhood.ORIGIN_LOOM,
                                         now=now, refs=selfhood.parse_refs(cited), raw=cited,
                                         rests_on=on, rests_ref=ref)
                thought["self_offer"] = offered.get("outcome")
            except Exception:  # noqa: BLE001 - an offer lost is not a pass lost
                log.warning("loom: the self offer failed", exc_info=True)
    #: **BRIEF 740 (5): A REALISATION ABOUT ITS MACHINERY IS KEPT AS THIS
    #: ROW AND IS NOT ARMED** (decision 331, answer 4: its errors and
    #: workings stay private): no arm, no topic work, no line to him.
    about = residents.about_of(reply)
    if about:
        thought[residents.ABOUT_FIELD] = about
    if residents.about_machinery(reply):
        return _record(store, now, spec, {
            "armed": None, "why": residents.WHY_MACHINERY, **thought,
            "beat_ids": [b.id for b in beats], **expired})
    #: BRIEF 740 (2): the line in its own first person is said (an inner-life
    #: origin), never one about an error of its own.
    line, not_said = residents.to_him_line(reply.get(residents.TO_HIM_FIELD),
                                           origin=spec.name)
    #: BRIEF 715 (a): a line that recounts an exchange rests on a live turn
    #: of his among the beats it was shown, or it stays the thought.
    line, rests, why = recount.gate_line(
        store, line, shown=recount.shown_turn_ids(b.id for b in beats))
    not_said = why or not_said
    if not line:
        return _record(store, now, spec, {
            "armed": None, "why": not_said, **thought,
            "beat_ids": [b.id for b in beats], **expired})
    #: **RESULTS 309 OPTION 1: THE DEDUP AT THE ARM, BEFORE THE ROW EXISTS.**
    #:
    #: This faculty re-runs every `refractory_s` and arms a NEW curiosity each
    #: time (it was until it held its arm cap), with nothing comparing a new realization
    #: to the live ones -- so four runs in an hour over one evening's material
    #: produce four near-duplicate arms, each its own agenda item under its own
    #: opaque ident. 309 measured 10 of 11 distinct idents in 48 h as two
    #: topics, with two sibling arms 15 and 30 minutes apart saying the same
    #: thing in different words. The agenda cannot fix that downstream, because
    #: by then the topic is a store key; the only place the TEXT is still in
    #: hand is here, one line before it is written.
    #:
    #: REFUSED AND RECORDED, never silently dropped: the pass row carries the
    #: arm it duplicates and the containment score, so a census can ask whether
    #: the threshold is right without re-running the model.
    #:
    #: The population is this faculty's OWN live arms (`spec.prefix`), not
    #: every curiosity: loom and reverie are different kinds of thought by
    #: design and a realization that echoes a wish is not a duplicate of it.
    #: 697 B: thought against thought -- an arm keeps the realization it was
    #: minted from beside the line to him it is asked by.
    live = {key: str(row.get("thought") or row.get(residents.SENTENCE_FIELD) or "")
            for key, row in residents.live_arms(store, spec.prefix, now)}
    dup = cooling.near_duplicate(realization, live)
    if dup is not None:
        #: BRIEF 369: THE RE-DERIVATION IS COUNTED ON THE TOPIC IT RE-DERIVED,
        #: as work if it adds something and `rederived` if it does not. The
        #: refusal itself is 310's, unchanged.
        state = topics.note_work(store, dup[0], realization, kind=topics.KIND_REFLECTION,
                                 now=now, writer=spec.name, joined=True)
        return _record(store, now, spec, {
            "armed": None, "why": cooling.WHY_NEAR_DUPLICATE, **thought,
            "duplicate_of": dup[0], "containment": round(dup[1], 4),
            "topic_state": state, **expired})
    #: BRIEF 369 (2): ONE TOPIC, ONE ROW. A realization that matches a LIVE
    #: topic -- any writer's, not only this faculty's own arms -- joins it as a
    #: piece of work (or a re-derivation) and arms no new row.
    joined = topics.join(store, [realization], now=now, writer=spec.name)
    if joined is not None:
        return _record(store, now, spec, {
            "armed": None, "why": topics.STATE_JOINED, **thought, "joined": joined["topic"],
            "score": joined["score"], "topic_state": joined["work"], **expired})
    #: BRIEF 443 (2): A NEAR-DUPLICATE OF ANY OPEN ROW RE-ARMS IT. What reaches
    #: here scored under both bars above; more than half its words in an open
    #: row is the same question again, so that row is touched, not a sibling.
    near = curiosity.near_open(store, realization, now=now)
    if near is not None and curiosity.rearm(store, near[0], now=now, origin=spec.name,
                                            writer=spec.writer, score=near[1]):
        return _record(store, now, spec, {
            "armed": None, "why": curiosity.REARM_EVENT, **thought, "rearmed": near[0],
            "score": round(near[1], 4), "beat_ids": [b.id for b in beats], **expired})
    #: **BRIEF 697c (1): A REPEAT REINFORCES.** A line to him near in meaning
    #: to an open item's line reinforces that item and mints nothing; this
    #: pass's row says what it joined (`curiosity.repeat_of`).
    repeat = curiosity.repeat_of(store, line, pass_.lines, now=now)
    if repeat is not None and curiosity.rearm(store, repeat[0], now=now, origin=spec.name,
                                              writer=spec.writer, score=repeat[1]):
        return _record(store, now, spec, {
            "armed": None, "why": curiosity.WHY_REPEAT, **thought,
            residents.TO_HIM_FIELD: line, "repeat_of": repeat[0],
            "joined": repeat[2],
            "cosine": round(repeat[1], 4), "beat_ids": [b.id for b in beats], **expired})
    arm_id = f"{spec.prefix}{int(now * 1000):x}"
    key = residents.arm_curiosity(
        store,
        now=now,
        faculty=spec.name,
        #: 295: the faculty's own name IS its arm kind, so there is no second
        #: table to drift -- `test_295_...` asserts both specs' names are
        #: members of `residents.CURIOSITY_KINDS`.
        kind=spec.name,
        arm_id=arm_id,
        #: 697 B: asked by the line to him; the thought rides beside it.
        question=line,
        thought=realization,
        watch_terms=watch,
        refractory_s=spec.opportunity_refractory_s,
        expires_in_s=spec.arm_ttl_s,
        beat_ids=[b.id for b in beats],
    )
    recount.stamp_rests_on(store, key, rests)
    return _record(
        store,
        now,
        spec,
        {
            "armed": key,
            recount.RESTS_ON_FIELD: [f"t{i}" for i in rests],
            "arm_id": arm_id,
            "realization": realization,
            residents.TO_HIM_FIELD: line,
            **thought,
            "watch_terms": watch,
            "beat_ids": [b.id for b in beats],
            "why": "",
            **expired,
        },
    )


def _record(store: StoreLike, now: float, spec: Spec, row: Mapping[str, Any]) -> dict[str, Any]:
    out = {"faculty": spec.name, "ts": now, "at": iso(now), **row}
    append_ledger(
        store,
        spec.name,
        {"event": "reflective_pass", "family": spec.name, **out},
        writer=spec.writer,
    )
    return out


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ,
                 spec: Spec = LOOM) -> list[agenda.Item]:
    """TASK 137 E1: this faculty's LIVE ARMS, as agenda items. Reverie's too.

    `residents.live_arms` is the faculty's own answer to "what is still open" --
    status, the arm's own expiry and the prefix all applied there -- so this adds
    no rule of its own beyond which MOMENT a realization suits.

    **THE MOMENT IS `attentive_episode`.** A loom realization is one connection
    between things that have happened here, and saying it to a person who is not
    attending is talking at the room. An arrival or an ambient gate is the wrong
    moment for it even though it is an opening.

    **THE SAME ARM ALREADY REACHES THE GATE AT RUNG 2** through
    `curiosity.candidates()`, which offers every OPEN curiosity row -- and
    `arm_curiosity` writes one of those (`residents.py:362`). This is not a
    duplicate: rung 2 is a glance with no words, and this is the rung-4 want to
    actually raise it. They cannot both act in one episode at one rung (136 D2's
    one draw per (person, rung, episode)), and the item's `store_key` carries the
    curiosity key so a reader can join the two routes instead of guessing --
    **`meta` DID NOT, and this docstring said it did** until task 219 step 1:
    `as_row` persists ten keys and `meta` is not one of them, so the key died at
    the first `collect` and nothing in the tree ever read it. The consequence was
    not only a lost join: 213's `WANT_FRAME` then quoted the SLUGGED subject to
    the model as the thing the robot had been meaning to say, and the robot said
    so out loud (7 of 7 post-213 loom and reverie remarks). Whether
    the pair reads as "showed interest, then raised it" or as one want counted
    twice is a question for the arming, and it is named in results 137 as such.

    **BRIEF 369: NO LONGER A `collect` WRITER.** Loom and reverie are out of
    `loop.tick_agenda`'s tuple: an arm is a topic with no work on it, and a
    topic reaches the agenda only through `mind.topics.agenda_items` once it
    has been worked. This stays the one builder of an arm's keyed item, which
    219's, 355's and 367's arms drive.
    """
    out: list[agenda.Item] = []
    for key, row in residents.live_arms(store, spec.prefix, now):
        out.append(agenda.Item(
            #: The curiosity KEY, which is already a slug, and never the
            #: realization text -- that sentence is the robot's own and lives in
            #: the curiosity row.
            subject=key,
            origin=spec.name,
            target=row.get("person") if isinstance(row.get("person"), str) else None,
            best_moment=agenda.MOMENT_ATTENTIVE,
            why=spec.name,
            #: TASK 219 step 1: THE KEY, PERSISTED AND VERBATIM. `subject` above
            #: is the same string but `as_row` slugs it, so the stored subject is
            #: `curiosity loom <hex>` and cannot be looked up; this field is what
            #: `residents.note_for_key` resolves at the act site.
            store_key=key,
            #: TASK 310 (results 309 option 5): THE TOPIC HASH, from the
            #: curiosity's own `question` -- the one string on this row that
            #: says what the want is about. `subject` above is the store key
            #: and `ident()` is built from it, so without this the cooling
            #: would be keyed on a minted id and two arms saying one thing
            #: would cool separately, which is the whole fault 309 found.
            topic_key=cooling.topic_key(str(row.get(residents.SENTENCE_FIELD) or "")),
            #: `meta` IS NOT PERSISTED (`agenda.Item.as_row` writes ten keys and
            #: this is not one) and it has no reader anywhere, so it is a
            #: structure for this tick only. It is kept because it costs nothing
            #: and it is the shape the two-route join above describes; it is NOT
            #: the join itself, and the docstring above used to say it was.
            meta={"curiosity_key": key, "arm_id": row.get("arm_id")},
        ))
    return out


def fired(
    store: StoreLike, now: float, *, arm_id: str, run_id: str, text: str, spec: Spec = LOOM
) -> dict[str, Any]:
    """`IV:2395-2403`: this arm's carrier reached a proposer run.

    The producer is the propose path (an `act` whose carrier is this arm); the
    entry it leaves is what `residents.writeback_drain` resolves against the
    exact run identity.
    """
    return residents.record_reflective_fire(
        store, now=now, faculty=spec.name, arm_id=arm_id, run_id=run_id, text=text
    )


def tick(
    store: StoreLike,
    now: float,
    *,
    ask: Callable[[Pass], Mapping[str, Any] | None] | None = None,
    spec: Spec = LOOM,
) -> dict[str, Any]:
    """One pass, refractory already checked by the job that called it."""
    pass_ = prepare(store, now, spec)
    if pass_ is None:
        return {"faculty": spec.name, "skipped": "no substrate or cap reached"}
    if ask is None:
        return {"faculty": spec.name, "skipped": "no model"}
    return apply(store, now, ask(pass_), pass_)


# ------------------------------------------------------------- the nightly

#: `inner_voice.py`, s10 preamble: "Nightly retention for the three stores
#: rides `episodic._admit_moments`". Loom and reverie keep no store beyond
#: their arms, so the night's work is the arms' own expiry -- which
#: `residents.decay_curiosities` performs -- plus the count for the digest.
NIGHTLY_STATE = "mind.loom"


def nightly_for(store: StoreLike, day: date, spec: Spec) -> dict[str, Any]:
    """Retire the arms of a faculty that are no longer live, and count."""
    end = _end_of(day)
    live = residents.live_arms(store, spec.prefix, end)
    row = {
        "date": day.isoformat(),
        "faculty": spec.name,
        "live_arms": len(live),
        #: BESIDE `live_arms`, never instead of it (task 178 step 4). Before
        #: the shelf life existed this was 0 for ever and `live_arms` sat at
        #: the cap; the digest could not tell a faculty thinking four thoughts
        #: a month from one thinking none, because both read `live_arms: 4`.
        "expired_arms": len(residents.expired_arms(store, spec.prefix, end)),
        "arm_ttl_s": spec.arm_ttl_s,
    }
    state = read_state(store, f"mind.{spec.name}") or {}
    state["last_nightly"] = row
    write_state(store, f"mind.{spec.name}", state, writer=spec.writer)
    append_ledger(
        store,
        spec.name,
        {"event": "reflective_nightly", "family": spec.name, **row},
        writer=spec.writer,
    )
    return row


def _end_of(day: date) -> float:
    import datetime as _dt
    from zoneinfo import ZoneInfo

    from .common import DEFAULT_TZ

    return _dt.datetime.combine(
        day, _dt.time(23, 59, 59), tzinfo=ZoneInfo(DEFAULT_TZ)
    ).timestamp()


def nightly(store: StoreLike, digest_ctx: Any, day: date) -> dict[str, Any]:
    return nightly_for(store, day, LOOM)


def register_faculties() -> None:
    from .nightly import Faculty, register

    #: No rule gives this faculty a wall cap: it ran on an inner-voice daemon
    #: thread with none at all. s10's 900 s (inner_voice.py:412-416) is its refractory,
    #: the gap between passes, not a kill, and the nightly half is
    #: deterministic -- arm expiry and a count -- so 60 s is this pass's own
    #: number.
    register(
        Faculty(name="loom", run=nightly, timeout_s=60.0, tier=TIER, priority=PRIORITY)
    )


__all__ = [
    "ENABLED_DEFAULT",
    "LIVED_S",
    "LOOM",
    "MOMENTS_S",
    "OFFSET_S",
    "OPPORTUNITY_REFRACTORY_S",
    "PRIORITY",
    "REFRACTORY_S",
    "SUBSTRATE_MIN",
    "SYSTEM",
    "TIER",
    "WRITEBACK_DEFAULT",
    "Pass",
    "Spec",
    "apply",
    "fired",
    "nightly",
    "nightly_for",
    "prepare",
    "register_faculties",
    "render",
    "tick",
]
