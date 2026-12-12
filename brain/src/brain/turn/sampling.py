"""The voice turn's sampling parameters, task 94 Part A, and since brief 721
THE ONE SAMPLING TABLE BY KIND OF WORK that every Tier A and Tier B caller
reads (`TABLE`, `request_kwargs`, `CALLERS`, at the end of this module).

**2026-11-30: the env knobs are the BOOT DEFAULT.** The console sets four of
these fields live (`CONSOLE_KNOBS`, at the end of this module, and
`brain/console/turn_sampling.py`); a set console field overrides its env
value on the next run, and null clears it back. The history below is task
94's and describes the env knobs alone.

**Today the voice turn sends none of them.** `gateway._body` forwards
`temperature` only when the request sets one, and until this module there was
no `top_p`, `top_k`, `min_p`, `presence_penalty` or `seed` field on any
request in the tree (verified 2026-09-24 by grep over `brain/src/brain`: the
only `temperature=` setters are the history summariser at `app.py:3534`, the
appraiser, the reflective jobs, the gates, the residents and the enrolment
wake, all of them off the voice path). So every reply Ryan hears is decoded at
whatever the served checkpoint's `generation_config.json` supplies, under
vLLM's default `--generation-config auto` -- read on this box at
`~/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/
snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram/generation_config.json`
(since 435 the served snapshot; the file is the NVFP4 snapshot's own, by inode)::

    "do_sample": true, "temperature": 1.0, "top_k": 20, "top_p": 0.95,
    "min_p": null, "repetition_penalty": null

Those are the model card's **thinking-mode** values, and this brain runs with
thinking OFF (`BRAIN_THINKING=0`, read from the live child's environ,
2026-09-24). The card's non-thinking recommendation is `temperature=0.7,
top_p=0.80, top_k=20, presence_penalty=1.5` -- recorded in this repo at
`bench/01/vllm/scoping.md:201-202` when the model was first scoped, and again
in `docs/tasks/drafts/reply-style-investigation.md` section 2.1 with the card's
own warning that "using a higher value [of presence_penalty] may occasionally
result in language mixing".

**Every field here defaults to None and None sends nothing.** With the knobs
unset, `as_request_kwargs()` is empty, the two voice-turn constructions in
`turn/engine.py` pass nothing extra, and the serialised request body is
byte-for-byte what it was before this module existed. That is load-bearing and
not a nicety: task 94 Part B's bench uses today's body as its control arm, so a
default that moved a single byte would invalidate the control before the first
request. `tests/test_turn_sampling_body.py` asserts it in both directions --
unset is byte-identical, set carries each field -- over the whole sequence
(knob -> config -> request -> serialised body) rather than over any one
predicate of it.

Per-request and on the turn path only, deliberately. An engine-wide
`--override-generation-config` would put a presence penalty under every
JSON-schema call, the describe and the gates too, and "the recipe's argv is the
recipe's" (CLAUDE.md).

**Junk is None, not a crash.** `app._int_or_none`'s doctrine: a typo in the env
file must leave the brain asking the engine the way it asked yesterday, not
refusing to start and not silently decoding differently.
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from typing import Any

log = logging.getLogger("brain.turn.sampling")

#: The knob for each field, in the order `_body` writes them. The pairing lives
#: here once so a reader and a writer share the name rather than two strings
#: (CLAUDE.md, the `pcm_sec`/`pcm_seconds` rule).
KNOBS: dict[str, str] = {
    "temperature": "BRAIN_TURN_TEMPERATURE",
    "top_p": "BRAIN_TURN_TOP_P",
    "top_k": "BRAIN_TURN_TOP_K",
    "min_p": "BRAIN_TURN_MIN_P",
    "presence_penalty": "BRAIN_TURN_PRESENCE_PENALTY",
    "seed": "BRAIN_TURN_SEED",
}

#: The card's non-thinking values, for a reader of the log line and for the
#: bench's arm B. NOT a default: nothing reads this to fill a field.
CARD_NON_THINKING: dict[str, float] = {
    "temperature": 0.7, "top_p": 0.80, "top_k": 20, "min_p": 0.0,
    "presence_penalty": 1.5,
}


def _opt_float(value: str | None, knob: str) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        return float(value.strip())
    except ValueError:
        log.warning("ignoring a non-numeric %s=%r; the turn sends no %s",
                    knob, value, knob)
        return None


def _opt_int(value: str | None, knob: str) -> int | None:
    if value is None or not value.strip():
        return None
    try:
        return int(value.strip())
    except ValueError:
        log.warning("ignoring a non-integer %s=%r; the turn sends no %s",
                    knob, value, knob)
        return None


@dataclass(frozen=True, slots=True)
class TurnSampling:
    """Six optional fields. All None -- the default -- is today's body."""

    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    min_p: float | None = None
    presence_penalty: float | None = None
    seed: int | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> TurnSampling:
        get = (os.environ if env is None else env).get
        return cls(
            temperature=_opt_float(get(KNOBS["temperature"]), KNOBS["temperature"]),
            top_p=_opt_float(get(KNOBS["top_p"]), KNOBS["top_p"]),
            top_k=_opt_int(get(KNOBS["top_k"]), KNOBS["top_k"]),
            min_p=_opt_float(get(KNOBS["min_p"]), KNOBS["min_p"]),
            presence_penalty=_opt_float(
                get(KNOBS["presence_penalty"]), KNOBS["presence_penalty"]),
            seed=_opt_int(get(KNOBS["seed"]), KNOBS["seed"]),
        )

    def as_request_kwargs(self) -> dict[str, Any]:
        """The fields that are SET, as `TurnRequest(**kwargs)`.

        Empty when nothing is set, which is what makes the unset body identical
        by construction and not by a matching pair of omissions.
        """
        return {f.name: getattr(self, f.name)
                for f in fields(self) if getattr(self, f.name) is not None}

    def describe(self) -> str:
        """The start-up line. A knob only a restart can move is named at boot
        (CLAUDE.md), and an absent line is not evidence of either state."""
        set_ = self.as_request_kwargs()
        if not set_:
            return ("turn sampling: nothing sent; the engine decodes at the "
                    "checkpoint's generation_config (today's body)")
        return "turn sampling: " + ", ".join(f"{k}={v}" for k, v in set_.items())


# --------------------------------------------------------------------------
# THE CONSOLE'S SETTING (Ryan, 2026-11-30, through planning: "add a setting
# and I can adjust it to experiment"). Four of the six fields above are a
# console setting for the VOICE REPLY. The env knob stays the BOOT DEFAULT:
# a field the console has set overrides it, and a field the console has
# cleared (null) falls back to it. The values live in the `knobs` table,
# store contract rule 3's one write path for runtime tuning, as the four rows
# `CONSOLE_KNOBS` names; `PUT /api/turn/sampling` (and `PUT /api/knobs/{name}`
# for these names) is the only writer. A row is written on the first set and
# its NULL value is "unset", which is why these four are not in the console's
# seeded catalogue: a seeded default would be a value, and the point of the
# row is that it may have none.
#
# WHERE IT APPLIES (brief 721): the SPEAKING runs of the turn engine
# (`engine._sampling_for`) -- the spoken reply, its speculative start and the
# unprompted lines. The inner voice's passes were turns on that same engine
# and took this setting until 721; they now take THINKING from the table
# below (`work_for_turn`), and every other caller reads its row of the table.
# --------------------------------------------------------------------------

#: The console's fields and the `knobs` row each lives in.
CONSOLE_KNOBS: dict[str, str] = {
    "temperature": "turn.temperature",
    "top_p": "turn.top_p",
    "top_k": "turn.top_k",
    "presence_penalty": "turn.presence_penalty",
}

#: The bounds a console value is refused outside, at the API boundary (400).
#: `low_open` marks an exclusive lower bound. temperature: Ryan's 0.1-1.5.
#: top_p: vLLM's own `(0, 1]`. top_k: a whole number of candidates, at least
#: one (vLLM's "disabled" spellings 0 and -1 are what CLEARING is for, here).
#: presence_penalty: vLLM's `[-2, 2]`.
CONSOLE_BOUNDS: dict[str, dict[str, Any]] = {
    "temperature": {"type": "float", "min": 0.1, "max": 1.5, "low_open": False},
    "top_p": {"type": "float", "min": 0.0, "max": 1.0, "low_open": True},
    "top_k": {"type": "int", "min": 1, "max": None, "low_open": False},
    "presence_penalty": {"type": "float", "min": -2.0, "max": 2.0, "low_open": False},
}


def bounds_words(field: str) -> str:
    """`0.1 <= temperature <= 1.5`, as the 400 and the page say it."""
    b = CONSOLE_BOUNDS[field]
    low = f"{b['min']} {'<' if b['low_open'] else '<='} {field}"
    kind = " (a whole number)" if b["type"] == "int" else ""
    return low + (f" <= {b['max']}" if b["max"] is not None else "") + kind


class SamplingValueError(ValueError):
    """A console value outside its field's bounds, or of the wrong type."""

    def __init__(self, field: str, value: Any, why: str) -> None:
        super().__init__(f"{field}={value!r} is refused: {why}; "
                         f"the bounds are {bounds_words(field)}")
        self.field = field
        self.value = value


def check_console_value(field: str, value: Any) -> float | int | None:
    """The typed value, or `SamplingValueError`. None is CLEAR and passes."""
    if field not in CONSOLE_BOUNDS:
        raise KeyError(field)
    if value is None:
        return None
    b = CONSOLE_BOUNDS[field]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SamplingValueError(field, value, "not a number")
    if b["type"] == "int":
        if isinstance(value, float) and not value.is_integer():
            raise SamplingValueError(field, value, "not a whole number")
        typed: float | int = int(value)
    else:
        typed = float(value)
        if not math.isfinite(typed):
            raise SamplingValueError(field, value, "not a finite number")
    low, high = b["min"], b["max"]
    if typed < low or (b["low_open"] and typed == low):
        raise SamplingValueError(field, value, "below the bound")
    if high is not None and typed > high:
        raise SamplingValueError(field, value, "above the bound")
    return typed


def console_from_rows(rows: Mapping[str, Any]) -> dict[str, Any]:
    """`{field: value}` for every console row that holds a value in bounds.

    `rows` is `{knob name: knobs row (or None)}`. A NULL value is unset and
    contributes nothing; a value the bounds now refuse (a row edited by hand)
    is skipped with a warning, so the env default stands rather than a value
    the API would never have accepted.
    """
    out: dict[str, Any] = {}
    for field, name in CONSOLE_KNOBS.items():
        row = rows.get(name)
        raw = None if row is None else row.get("value")
        if raw is None:
            continue
        try:
            out[field] = check_console_value(field, raw)
        except SamplingValueError as exc:
            log.warning("knobs.%s ignored: %s", name, exc)
    return out


def overlay(base: TurnSampling, console: Mapping[str, Any]) -> TurnSampling:
    """`base` (the env default) with each console field that is set on top."""
    set_ = {k: v for k, v in (console or {}).items()
            if k in CONSOLE_KNOBS and v is not None}
    return replace(base, **set_) if set_ else base


# --------------------------------------------------------------------------
# BRIEF 721: EACH CALL IS SAMPLED FOR THE WORK IT DOES (Ryan, through
# planning: "I think we should adjust the temperature settings appropriately
# for the systems they control").
#
# ONE TABLE BY KIND OF WORK, and every Tier A and Tier B request in the tree
# reads its row of it: `**sampling.request_kwargs(<work>)` at the request's
# construction, never a temperature of its own. `CALLERS` names every site and
# its kind; `tests/rules/test_721_each_call_is_sampled_for_the_work_it_does.py`
# walks the source and fails a construction that names its own sampling
# field, reads no row, or is missing from `CALLERS` (the census).
#
#   SPEAKING    the reply, its speculative start, the unprompted lines: the
#               console setting above (`CONSOLE_KNOBS` over `BRAIN_TURN_*`),
#               on the engine, UNTOUCHED. Not in `TABLE`: the engine owns it.
#   THINKING    the inner voice's passes; the reflective faculties (loom,
#               reverie, preoccupation, predict, goal_propose, goal_step,
#               relief, replay, say); the subconscious; deep_think's salvage.
#               The card's non-thinking values, 0.7 / 0.8 / 20, presence 1.5;
#               a structured (JSON) pass sends presence 0 (BRIEF 924 rider,
#               `JsonRequest`).
#   JUDGING     judging and filing: the after-reply check, both appraisals,
#               the answer judgement, late_context, ask_worth, the intent
#               extraction, social.interpret, the taste verdict, the nightly's
#               faculties, the gist, the briefing summary, the history fold
#               -- anything parsed as JSON or a closed choice (the enrolment
#               extractions excepted: VALIDATED). 0.2 / 0.8 / 20, NO presence.
#   DESCRIBING  the look, the camera's detail, the scene-event description:
#               temperature 0.2.
#   ON_CARD     nothing sent: the checkpoint's generation_config. deep_think's
#               thinking call (thinking on: the card's THINKING-mode values)
#               and the prefix warm (eight discarded tokens; sampling renders
#               no token of the prompt it warms).
#   VALIDATED   a value that was MEASURED, kept: the enrolment extractions at
#               0.7, the temperature their 56/56 was measured at
#               (`bench/32/route2/01-accuracy.txt`). A value that was measured
#               is not moved without a measurement.
#   PINNED      greedy, 0.0, for a pinned output: the floor classifier alone
#               (docs/rules/brain-core.md, "Classifier call shape: temperature
#               0"; one word of three, read on his reply's critical path, and
#               `tests/golden/test_gates_floor.py` holds it).
#
# THE THREE GROUPS ARE A CONSOLE SETTING TOO (Settings > Voice, the sampling
# card; `brain/console/turn_sampling.py`), field by field with the reply's
# bounds: a set field is the `knobs` row `GROUP_KNOBS[group][field]` over the
# table's default, and null clears it back. The console installs the rows on
# this process (`install_groups`), replaced WHOLE -- the engine-copy shape:
# a request reads `_GROUPS` and never the store. Perception is its own
# process and may not import `brain`; its two raw clients read the same rows
# through `perception/sampling.py`, the table mirrored by contract and held
# equal by the census test (the `row_keys` precedent).
# --------------------------------------------------------------------------

SPEAKING = "speaking"
THINKING = "thinking"
JUDGING = "judging"
DESCRIBING = "describing"
ON_CARD = "on_card"
VALIDATED = "validated"
PINNED = "pinned"

#: The groups the console sets, in the card's order.
GROUPS: tuple[str, ...] = (THINKING, JUDGING, DESCRIBING)

#: THE TABLE. A field absent from a row is not sent.
TABLE: dict[str, dict[str, float | int]] = {
    THINKING: {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "presence_penalty": 1.5},
    JUDGING: {"temperature": 0.2, "top_p": 0.8, "top_k": 20},
    DESCRIBING: {"temperature": 0.2},
    ON_CARD: {},
    #: A value that was measured is not moved without a measurement: the
    #: enrolment extractions' 56/56 at 0.7, `bench/32/route2/01-accuracy.txt`
    #: (seven utterances x 8 repeats, live Tier A, 2026-09-12).
    VALIDATED: {"temperature": 0.7},
    PINNED: {"temperature": 0.0},
}

#: Each group's console field -> its `knobs` row.
GROUP_KNOBS: dict[str, dict[str, str]] = {
    group: {field: f"sampling.{group}.{field}" for field in CONSOLE_KNOBS}
    for group in GROUPS
}

#: The console's set fields per group, installed WHOLE by `install_groups`
#: and never mutated, so a request reads one instant's setting.
_GROUPS: dict[str, dict[str, Any]] = {}


def install_groups(values: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Replace the console's group setting on this process. Returns it."""
    global _GROUPS
    installed = {g: {f: v for f, v in (values.get(g) or {}).items()
                     if f in CONSOLE_KNOBS and v is not None}
                 for g in GROUPS}
    _GROUPS = {g: d for g, d in installed.items() if d}
    return {g: dict(d) for g, d in _GROUPS.items()}


def installed_groups() -> dict[str, dict[str, Any]]:
    return {g: dict(d) for g, d in _GROUPS.items()}


def request_kwargs(work: str) -> dict[str, Any]:
    """The sampling fields a request for `work` carries: its row of `TABLE`
    with the console's set fields for that group over it. A fresh dict."""
    if work == SPEAKING:
        raise ValueError("SPEAKING is the engine's own (RunEngine._sampling_for)")
    out = dict(TABLE[work])
    if work in GROUPS:
        out.update(_GROUPS.get(work, {}))
    return out


def groups_from_rows(rows: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """`{group: {field: value}}` for every group row holding a value in
    bounds; a NULL is unset, a refused value is skipped with a warning."""
    out: dict[str, dict[str, Any]] = {}
    for group, names in GROUP_KNOBS.items():
        for field, name in names.items():
            row = rows.get(name)
            raw = None if row is None else row.get("value")
            if raw is None:
                continue
            try:
                out.setdefault(group, {})[field] = check_console_value(field, raw)
            except SamplingValueError as exc:
                log.warning("knobs.%s ignored: %s", name, exc)
    return out


#: The turns that are the inner voice THINKING, not the robot speaking: the
#: inner life's pass, the proposer's observation (`iv_proposal`, read-only),
#: and any private pass by kind (`Turn.pass_kind`, set by `InnerLife.turn`).
_THINKING_TRIGGERS = frozenset({"inner_life", "iv_proposal"})


def work_for_turn(turn: Any) -> str:
    """SPEAKING or THINKING for a run of the turn engine (brief 721)."""
    if getattr(turn, "pass_kind", None):
        return THINKING
    return THINKING if getattr(turn, "trigger", None) in _THINKING_TRIGGERS else SPEAKING


@dataclass(frozen=True, slots=True)
class Caller:
    """One Tier A / Tier B request site and the work it does."""

    name: str
    tier: str
    work: str
    module: str
    function: str
    sites: int = 1
    why: str = ""


#: BRIEF 924 (rider): a `complete_json` request never sends a presence
#: penalty (`brain.gateway.types.JsonRequest` sends 0 for any it is given).
STRUCTURED_WHY = ("structured (BRIEF 924 rider): its group's fields less the "
                  "presence penalty, sent as 0 by `JsonRequest`")

#: EVERY REQUEST SITE IN THE TREE. `module`/`function` are where the request
#: is constructed (the census matches them against the source); `sites` is
#: how many constructions that function holds.
CALLERS: tuple[Caller, ...] = (
    Caller("the reply (and its speculative start, the unprompted lines)", "a", SPEAKING,
           "brain.turn.engine", "_request_shape",
           why="by turn: SPEAKING, or THINKING for an inner-voice pass (work_for_turn)"),
    Caller("the reply's later bursts", "a", SPEAKING, "brain.turn.engine", "_burst_shape",
           why="the run's opening sampling, kept on the run"),
    Caller("prefix warm", "a", ON_CARD, "brain.app", "_issue",
           why="eight discarded tokens; sampling renders no token of the prompt"),
    Caller("history fold (summary)", "a", JUDGING, "brain.app", "_summary_completion"),
    Caller("briefing summary", "a", JUDGING, "brain.integrations.briefing", "_run"),
    Caller("mood appraiser", "a", JUDGING, "brain.mind_loop.appraise", "appraise"),
    Caller("ask worth (joins)", "b", JUDGING, "brain.mind_loop.ask_worth", "score_new"),
    Caller("curiosity answers (answer judgement)", "b", JUDGING,
           "brain.mind_loop.curiosity_answers", "_call"),
    Caller("exchange appraisal", "b", JUDGING, "brain.mind_loop.exchange_appraisal", "_call"),
    Caller("look", "a", DESCRIBING, "brain.mind_loop.look", "look"),
    Caller("reflective faculties (loom, reverie, preoccupation, predict, goal_propose, "
           "goal_step, relief, replay, say, project_step, project_judge, project_plan)",
           "b", THINKING, "brain.mind_loop.reflective", "_complete",
           why="the pass's own tier: BRIEF 911's project_plan asks Tier A "
               "(`projects.PLAN_TIER`), every other faculty Tier B; " + STRUCTURED_WHY),
    Caller("preoccupation's resolved check", "b", JUDGING,
           "brain.mind_loop.reflective", "_recheck_call"),
    Caller("intent extraction", "b", JUDGING, "brain.mind_loop.residents", "extract_intents"),
    Caller("his ask's subject", "b", JUDGING, "brain.mind_loop.residents",
           "derive_asked_subjects"),
    Caller("subconscious", "b", THINKING, "brain.mind_loop.subconscious", "_call",
           why=STRUCTURED_WHY),
    Caller("taste verdict", "a", JUDGING, "brain.mind_loop.taste_verdict", "_request"),
    #: BRIEF 930: a liking's origin (own / shared / caught), judged.
    Caller("taste origin", "a", JUDGING, "brain.mind_loop.taste_verdict", "origin_request"),
    #: BRIEF 947a: two held tastes, the same thing or not, judged.
    Caller("taste join", "a", JUDGING, "brain.mind_loop.taste_verdict", "join_request"),
    Caller("nightly faculties", "a", JUDGING, "brain.scheduler.nightly", "issue_now", sites=3),
    Caller("social interpret", "b", JUDGING, "brain.social.l4", "interpret_request"),
    Caller("camera detail", "b", DESCRIBING, "brain.tools.camera", "camera"),
    Caller("deep_think salvage (thinking off)", "a", THINKING,
           "brain.tools.deep_think", "salvage"),
    Caller("deep_think (thinking on)", "a", ON_CARD, "brain.tools.deep_think", "deep_think",
           why="thinking on: the card's thinking-mode values, nothing sent"),
    Caller("afterthought (the after-reply check)", "b", JUDGING,
           "brain.turn.afterthought", "_ask"),
    Caller("enrolment extraction", "a", VALIDATED, "brain.turn.enrolment_wake", "extract",
           why="measured: 56/56 at 0.7, bench/32/route2/01-accuracy.txt; a value that "
               "was measured is not moved without a measurement"),
    Caller("enrolment assent", "a", VALIDATED, "brain.turn.enrolment_wake", "extract_assent",
           why="measured: 56/56 at 0.7, bench/32/route2/01-accuracy.txt; a value that "
               "was measured is not moved without a measurement"),
    Caller("floor classifier", "b", PINNED, "brain.turn.gates", "_classify",
           why="docs/rules/brain-core.md: temperature 0; one word of three on the "
               "reply's critical path"),
    Caller("early lookup judgement (late_context)", "b", JUDGING,
           "brain.turn.late_context", "_call"),
    #: BRIEF 751: the slim pass on his stable partial.
    Caller("early lookups from a stable partial (late_context)", "b", JUDGING,
           "brain.turn.late_context", "_call_slim"),
    #: BRIEF 750: the follower's own call (its fold rides 725's `_call`).
    Caller("the follower's note (thread_note)", "b", JUDGING,
           "brain.social.thread_note", "_call"),
    #: PERCEPTION's two raw clients, through the mirror (`perception/sampling.py`).
    #: BRIEF 762: a position on a page, its two Tier A calls (form, test).
    Caller("a position on a page (position_pass)", "a", THINKING,
           "brain.mind_loop.position_pass", "ask", why=STRUCTURED_WHY),
    Caller("a read filed to its page (page_reads, 863b2), and a row of his day, "
           "an evidence turn or a re-file judged onto its pages (932)", "b", JUDGING,
           "brain.context.page_reads", "_ask"),
    Caller("a page's first card by day (page_reads, 869)", "a", JUDGING,
           "brain.context.page_reads", "card_call"),
    Caller("scene-event description (sev)", "a", DESCRIBING, "perception.sev", "complete"),
    Caller("the gist", "b", JUDGING, "perception.gist", "complete"),
)
