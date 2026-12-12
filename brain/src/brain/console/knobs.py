"""The knob catalogue, its validation, and what actually picks a change up.

`docs/contracts/store.md` rule 3: "`knobs` is the only write path for tuning at
runtime, and the console API is its only writer." `docs/contracts/console-api.md`
adds the shape: `PUT /api/knobs/{name}` with `{"value": ...}`, "validated
against `type`, `min`, `max`, `choices`; 422 with the bounds on failure;
`restart_required` knobs return 202 and a note", and rule 2: "Knob writes are
the only way to tune at runtime; env changes need a restart and the health
object says so."

TWO THINGS THIS MODULE HAD TO SETTLE, both recorded in
`docs/results/13-console-and-golden-tests.md` Part A.

1. **Nothing declared a knob.** The `knobs` table has existed since task 08 and
   no code has ever written a row to it: every setting this brain has is read
   from the environment once, at start (`brain.app.Config.from_env`,
   `GateConfig.from_env`, `PacingConfig.from_env`, `ToolsConfig.from_env`,
   `VoiceConfig.from_env`). A `PUT` against an empty table would have had no
   `type`, no `min`, no `max` and no `choices` to validate against, which is
   the whole of what the contract asks for. So the catalogue below is the
   declaration: `CATALOGUE` is seeded into `knobs` on mount, once, for any name
   that has no row, and the bounds a write is checked against are the row's --
   never the catalogue's -- so a knob whose bounds Ryan later edits in the
   store stays edited.

2. **A knob has to reach something.** `GateConfig` is frozen (and says so:
   "Read once at construction ... on this box that is the `knobs` table plus a
   restart"). `restart_required` was therefore the honest answer for every
   knob, and a console whose every write says "restart the brain" is a text
   editor with extra steps. `APPLIERS` is the other half: for the knobs whose
   live target is a plain attribute on an object the brain already holds, the
   write is applied in the same request and the next turn reads it.
   `GateStack` re-reads `self.config` on every decision, so replacing that
   frozen dataclass with `dataclasses.replace` is a live change to the three
   gate modes; `RunEngine.max_tokens`, `.max_tool_iterations` and
   `.recall_deadline_s` are read per run. Everything else is declared
   `restart_required` and answers 202, which is the contract's own path for it.

The applier list is deliberately short. A knob that claims to be live and is
not is worse than one that admits it needs a restart.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import logging
import math
import re
from collections.abc import Callable, Mapping
from typing import Any

from mind import mood as _mood
from mind import objects_expiry as _objects_expiry
from mind import people_expiry as _people_expiry
from mind import prices as _mind_prices
from mind import taste_depth as _taste_depth

from ..gateway_voice import second_pass as _second_pass
from ..social import doubt as _doubt
from ..social import overheard_talk as _overheard_talk
from ..social import unmute_evidence as _unmute_evidence
from ..turn import gates as gates_mod
from ..turn.gates import GateConfig
from ..turn.sampling import CONSOLE_KNOBS, GROUP_KNOBS
from .errors import ConsoleError

log = logging.getLogger("brain.console.knobs")

WRITER = "brain.console"

#: `knobs.type`, from `schema.sql`'s CHECK. Anything else is a 422.
TYPES = ("int", "float", "bool", "str", "enum")

#: `brain.turn.gates`: the three modes every gate takes.
GATE_MODES = ["off", "shadow", "enforce"]


@dataclasses.dataclass(frozen=True)
class KnobSpec:
    """One declared knob: what it is, what it accepts, and what reads it."""

    name: str
    type: str
    value: Any
    min: Any = None
    max: Any = None
    choices: list[Any] | None = None
    description: str = ""
    restart_required: bool = False


def _spec(name: str, **kw: Any) -> KnobSpec:
    return KnobSpec(name=name, **kw)


#: THE CATALOGUE. Every knob the console offers, with the default this brain
#: starts with and the bound that makes a wrong value impossible rather than
#: merely unlikely. `restart_required` is the truth about this build, not a
#: wish: a knob is `False` only if it has an entry in `APPLIERS` below.
CATALOGUE: tuple[KnobSpec, ...] = (
    # --- the three gates (task 11 Part B). Live: GateStack re-reads config.
    _spec(
        "gate.rest",
        type="enum",
        value="shadow",
        choices=GATE_MODES,
        description="Rest gate: off, shadow, enforce.",
    ),
    _spec(
        "gate.floor",
        type="enum",
        value="shadow",
        choices=GATE_MODES,
        description="Floor gate: off, shadow, enforce.",
    ),
    _spec(
        "gate.floor_theta0",
        type="float",
        #: TASK 244: `FLOOR_THETA0` is 0.35 and this row said 0.5. The seeded
        #: value is a DECLARATION of what exists and was never read by the
        #: turn path, so the figure was wrong on Ryan's console and nowhere
        #: else -- but it is the figure a reader would type back, which is why
        #: `LIVE_FROM_CONFIG` below now overlays the running value and this
        #: default is the gate's own constant rather than a second number.
        value=gates_mod.FLOOR_THETA0,
        min=0.0,
        max=1.0,
        description="Floor gate base threshold theta0.",
    ),
    #: TASK 244: THE FOURTH GATE, AND IT IS THE ONE THAT ENFORCES. 228 added
    #: the addressing gate with `addressing_mode` defaulting to `enforce`, and
    #: a catalogue that listed three gates meant Ryan's console could neither
    #: SHOW nor SET the only gate that decides whether the robot answers him.
    #: A mirror that cannot know about a new gate is this task's fault one
    #: level up, which is why the pin below asserts the catalogue against
    #: `GateConfig`'s own mode fields rather than against a count.
    _spec(
        "gate.addressing",
        type="enum",
        value=GateConfig().addressing_mode,
        choices=GATE_MODES,
        description=(
            "Addressing gate: off, shadow (decide and record, admit anyway), "
            "enforce. Ships ENFORCE: closed conversations overhear."
        ),
    ),
    # --- the turn (task 08/10/12). Live: RunEngine reads these per run.
    _spec(
        "turn.max_tokens",
        type="int",
        value=512,
        min=16,
        max=4096,
        description="Completion budget for one turn.",
    ),
    _spec(
        "turn.tool_max_iterations",
        type="int",
        value=8,
        min=0,
        max=8,
        description="Tool-loop cap; 0 sends no tools at all.",
    ),
    _spec(
        "turn.recall_deadline_s",
        type="float",
        value=0.4,
        min=0.0,
        max=5.0,
        description="Recall's budget on the voice turn (rules, brain-core section 11).",
    ),
    # --- decode pacing (task 10 Part D). Not live: PacingConfig is frozen and
    # its derived sizes are computed at construction.
    _spec(
        "turn.decode_pacing",
        type="enum",
        value="off",
        choices=["off", "paced", "paced_first_clause", "first_clause_hold"],
        description="Decode path. BRAIN_DECODE_PACING; needs a brain restart.",
        restart_required=True,
    ),
    # --- the robot's absolute state (body protocol 2.1, 4.7, 4.8).
    _spec(
        "robot.volume",
        type="int",
        value=70,
        min=0,
        max=100,
        description=(
            "Speaker volume 0-100. Pushed as the body v2 `volume` frame (4.14, added "
            "2026-09-15); the body applies it as a software gain in its output "
            "callback. v1 carried no such frame, which is why it was stored only."
        ),
    ),
    # --- brief 536 (decision 199): the beeps' level against speech. Each is a
    # BALANCE, 1.0 is today's level, and `robot.volume` still scales them all.
    # Pushed as the body v2 `sfx_levels` frame by the knob write itself.
    _spec(
        "robot.beep_volume",
        type="float",
        value=1.0,
        min=0.0,
        max=4.0,
        description=(
            "How loud all the robot's beeps are against its speech: every chirp "
            "and every thinking sound is multiplied by it. 1.0 is today's level, "
            "0 silences them, 4 is the most; robot.volume still scales "
            "everything, speech included."
        ),
    ),
    _spec(
        "robot.chirp_volume",
        type="float",
        value=1.0,
        min=0.0,
        max=4.0,
        description=(
            "How loud the short chirps are against speech: the 'heard you' "
            "chirp, the tool sound, the greeting, the face-lock and the mute "
            "sounds. 1.0 is today's level, 0 silences them; it multiplies with "
            "robot.beep_volume, and robot.volume still scales everything."
        ),
    ),
    _spec(
        "robot.thinking_volume",
        type="float",
        value=1.0,
        min=0.0,
        max=4.0,
        description=(
            "How loud the thinking sounds are against speech: the blips while "
            "it works out a reply and the quiet ambient loop. 1.0 is today's "
            "level, 0 silences them; it multiplies with robot.beep_volume, and "
            "robot.volume still scales everything."
        ),
    ),
    # --- brief 894: whether the antennas are fitted. False at that landing
    # (he runs the robot without them while they are replaced). Pushed as the
    # body v2 `antennas` frame by the knob write itself and on every connect.
    _spec(
        "body.antennas_present",
        type="bool",
        value=False,
        description=(
            "Whether the robot's antennas are fitted. Off: the body sends no "
            "antenna target and releases no antenna motor; the head and the "
            "emotions are otherwise unchanged. On: the antennas move as before "
            "(the right one stays offline unless BODY_RIGHT_ANTENNA=1)."
        ),
    ),
    _spec(
        "robot.mute",
        type="bool",
        value=False,
        description="Microphone mute. Pushed as the body `mute` frame.",
    ),
    _spec(
        "robot.beeps",
        type="bool",
        value=True,
        description="Robot beeps. Pushed as the body `beeps` frame.",
    ),
    #: BRIEF 971 addendum: the names it answers to (`WAKE_NAMES_KNOB`).
    _spec(
        "robot.wake_names",
        type="str",
        value=",".join(gates_mod.DEFAULT_WAKE_NAMES),
        description=(
            "The names it answers to, comma-separated: 1 to 8, letters only, 2 to 24 "
            "characters each. Its own name is always in it. Live at the next line the "
            "gate weighs; dropping its former name drops that name's mishearings too."),
    ),
    # --- the voice path (task 09 Part C). The engine object is live.
    _spec(
        "tts.voice",
        type="str",
        value="ref_voice",
        description="Voice id in the TTS unit's voices.json. Live on the next clause.",
    ),
    _spec(
        "tts.speed",
        type="float",
        value=1.0,
        min=0.5,
        max=2.0,
        description="Stored only: this TTS server takes no speed on a request. See results.",
        restart_required=True,
    ),
    _spec(
        "tts.volume",
        type="int",
        value=100,
        min=0,
        max=100,
        description="Stored only: this TTS server takes no volume on a request. See results.",
        restart_required=True,
    ),
    #: BRIEF 749: whether the second model works while the voice synthesises.
    _spec(
        "voice.tier_b",
        type="enum",
        value="share",
        choices=["share", "hold"],
        description=(
            "Tier B beside the voice. share: the second model's calls (the "
            "afterthought, the after-exchange judgement, the appraisal, the "
            "subconscious, the history fold, the early lookups) run when due "
            "while a reply is synthesised; hold: they wait for the voice and "
            "yield to its first clause, as before 749. His speech still stops "
            "them either way. Live on the next call."),
    ),
    _spec(
        "tts.instruct",
        type="str",
        value="",
        description="Default per-request `instruct` direction; empty sends none.",
    ),
    #: --- BRIEF 740 (1): what prices what it brings up (`mind.prices`). Read by
    #: the mind itself (each gate tick, each spike, each notice), so a write is
    #: live with no applier: the next tick reads the row.
    *(_spec(p.name, type="float", value=p.default, min=p.low, max=p.high,
            description=p.prices) for p in _mind_prices.SETTINGS),
    #: --- BRIEF 947b (design 3.4): a taste's depth settings (`mind.taste_depth`):
    #: s (the one fixed strength), H, tau, a, kappa, b, w. Read by the miner at
    #: each occasion and by the nightly re-render: live with no applier.
    *(_spec(p.name, type="float", value=p.default, min=p.low, max=p.high,
            description=p.prices) for p in _taste_depth.SETTINGS),
    #: --- BRIEF 746 (1): the second listen's pre-roll. Read by the voice
    #: gateway from the store at each turn's onset, so a write is live with no
    #: applier: his next turn reads the row. Default 1.0, 0.5 the way back.
    _spec(
        _second_pass.PRE_ROLL_KNOB,
        type="float",
        value=_second_pass.ONSET_PRE_ROLL_S,
        min=_second_pass.PRE_ROLL_MIN_S,
        max=_second_pass.PRE_ROLL_MAX_S,
        description=_second_pass.PRE_ROLL_DESCRIPTION,
    ),
    #: --- BRIEF 782: the voiced span at or under which the first listen's
    #: words stand when the listens differ. Read by the voice gateway from the
    #: store at each commit, so a write is live with no applier. 0 ends it.
    _spec(
        _second_pass.FIRST_STANDS_KNOB,
        type="float",
        value=_second_pass.FIRST_STANDS_UNDER_S,
        min=_second_pass.FIRST_STANDS_MIN_S,
        max=_second_pass.FIRST_STANDS_MAX_S,
        description=_second_pass.FIRST_STANDS_DESCRIPTION,
    ),
    #: --- BRIEF 801: the half-life of his console unmute as evidence that he
    #: is talking to the robot. Read by the addressing gate from the store at
    #: each line of his it weighs, so a write is live with no applier.
    _spec(
        _unmute_evidence.UNMUTE_HALF_LIFE_KNOB,
        type="float",
        value=_unmute_evidence.UNMUTE_HALF_LIFE_S,
        min=_unmute_evidence.UNMUTE_HALF_LIFE_MIN_S,
        max=_unmute_evidence.UNMUTE_HALF_LIFE_MAX_S,
        description=_unmute_evidence.UNMUTE_HALF_LIFE_DESCRIPTION,
    ),
    #: --- BRIEF 843c: how many of his lines in a row that do not fit the
    #: conversation, with nothing direct for them, close it. Read by the
    #: addressing gate from the store at each line it weighs: live with no
    #: applier.
    _spec(
        _doubt.DOUBT_LINES_KNOB,
        type="int",
        value=_doubt.DOUBT_LINES,
        min=_doubt.DOUBT_LINES_MIN,
        max=_doubt.DOUBT_LINES_MAX,
        description=_doubt.DOUBT_LINES_DESCRIPTION,
    ),
    #: --- BRIEF 826: the days after which a person row nobody named is
    #: retired by the nightly (`mind.people_expiry`). Read by the leg from the
    #: store at each night's run, so a write is live with no applier.
    _spec(
        _people_expiry.EXPIRE_DAYS_KNOB,
        type="int",
        value=_people_expiry.EXPIRE_DAYS,
        min=_people_expiry.EXPIRE_DAYS_MIN,
        max=_people_expiry.EXPIRE_DAYS_MAX,
        description=_people_expiry.EXPIRE_DAYS_DESCRIPTION,
    ),
    #: --- BRIEF 831: the days after which an object row seen on no later day
    #: and referred to by nothing is deleted by the nightly
    #: (`mind.objects_expiry`). Read by the leg at each night's run.
    _spec(
        _objects_expiry.EXPIRE_DAYS_KNOB,
        type="int",
        value=_objects_expiry.EXPIRE_DAYS,
        min=_objects_expiry.EXPIRE_DAYS_MIN,
        max=_objects_expiry.EXPIRE_DAYS_MAX,
        description=_objects_expiry.EXPIRE_DAYS_DESCRIPTION,
    ),
    #: --- BRIEF 848 (2): how hard the mood's slow layer is drawn back to rest
    #: (`mind.mood.slow_return_decay`). Read by the mood tick from the store
    #: at each tick, so a write is live with no applier.
    _spec(
        _mood.SLOW_RETURN_KNOB,
        type="float",
        value=_mood.SLOW_RETURN,
        min=_mood.SLOW_RETURN_MIN,
        max=_mood.SLOW_RETURN_MAX,
        description=_mood.SLOW_RETURN_DESCRIPTION,
    ),
    #: --- BRIEF 898 (a): the half-life of talk it overheard as a weight on
    #: its speaking first and as recent for the busy frame. Read by the social
    #: gate from the store at each tick and by each line it starts: live with
    #: no applier. 60 s from the 7-day rows (`overheard_talk`).
    _spec(
        _overheard_talk.OVERHEARD_HALF_LIFE_KNOB,
        type="float",
        value=_overheard_talk.OVERHEARD_HALF_LIFE_S,
        min=_overheard_talk.OVERHEARD_HALF_LIFE_MIN_S,
        max=_overheard_talk.OVERHEARD_HALF_LIFE_MAX_S,
        description=_overheard_talk.OVERHEARD_HALF_LIFE_DESCRIPTION,
    ),
)

CATALOGUE_BY_NAME: dict[str, KnobSpec] = {spec.name: spec for spec in CATALOGUE}
#: BRIEF 740 (1): the knobs the mind reads from the store itself, each tick:
#: live with no applier.
READ_BY_THE_MIND: frozenset[str] = frozenset(
    {*(p.name for p in _mind_prices.SETTINGS), _mood.SLOW_RETURN_KNOB,  # BRIEF 848 (2)
     *(p.name for p in _taste_depth.SETTINGS)})  # BRIEF 947b
#: BRIEF 826: the knobs a nightly leg reads from the store itself, at each
#: night's run: live with no applier.
READ_BY_THE_NIGHT: frozenset[str] = frozenset({_people_expiry.EXPIRE_DAYS_KNOB,
                                                _objects_expiry.EXPIRE_DAYS_KNOB})
#: BRIEF 746 (1): the knobs the voice gateway reads from the store itself, at
#: each turn's onset: live with no applier.
READ_BY_THE_GATEWAY: frozenset[str] = frozenset(
    {_second_pass.PRE_ROLL_KNOB, _second_pass.FIRST_STANDS_KNOB})
#: BRIEF 782: the knobs whose bad value is REFUSED AS 400 at the API (a new
#: input type at the boundary, CLAUDE.md), not the catalogue's 422: nothing
#: is stored.
REFUSED_AS_400: frozenset[str] = frozenset(
    {_second_pass.FIRST_STANDS_KNOB, _unmute_evidence.UNMUTE_HALF_LIFE_KNOB,
     _doubt.DOUBT_LINES_KNOB, _overheard_talk.OVERHEARD_HALF_LIFE_KNOB})
#: --- BRIEF 971 ADDENDUM (Ryan: "You said I could change the robots name in
#: the console, I don't see that setting"): THE NAMES IT ANSWERS TO. A list of
#: names, stored as one comma-joined string, validated at the boundary (1 to
#: `WAKE_NAMES_MAX` entries, letters only, `WAKE_NAME_MIN`..`WAKE_NAME_MAX`
#: characters each; anything else is a 400), with the robot's own name always
#: in it. Live: the write replaces `GateConfig.wake_names` on the running
#: stack (`apply_wake_names`), and a console-written row is installed at the
#: console's mount, so it survives a restart. Dropping the former name drops
#: its seeded mishearings with it (they are mishearings OF it).
WAKE_NAMES_KNOB = "robot.wake_names"
WAKE_NAMES_MAX = 8
WAKE_NAME_MIN = 2
WAKE_NAME_MAX = 24
_WAKE_NAME_RE = re.compile(rf"[^\W\d_]{{{WAKE_NAME_MIN},{WAKE_NAME_MAX}}}")


def wake_names_value(raw: Any) -> tuple[str, ...]:
    """The names, from a list or a comma-separated string; a 400 otherwise.
    Duplicates (any case) are kept once, in the order given."""
    from mind.robot_name import CANONICAL_NAME

    detail = {"name": WAKE_NAMES_KNOB, "value": raw, "max_entries": WAKE_NAMES_MAX,
              "chars": [WAKE_NAME_MIN, WAKE_NAME_MAX]}
    if isinstance(raw, str):
        parts = raw.split(",")
    elif isinstance(raw, list) and all(isinstance(p, str) for p in raw):
        parts = list(raw)
    else:
        raise ConsoleError(400, f"{WAKE_NAMES_KNOB} is a list of names", detail)
    names = [p.strip() for p in parts]
    if any(not _WAKE_NAME_RE.fullmatch(n) for n in names):
        raise ConsoleError(
            400, f"{WAKE_NAMES_KNOB}: each name is letters only, {WAKE_NAME_MIN} to "
                 f"{WAKE_NAME_MAX} of them", detail)
    kept = list(dict.fromkeys(names, None))
    seen: dict[str, str] = {}
    for n in kept:
        seen.setdefault(n.casefold(), n)
    out = tuple(seen.values())
    if not 1 <= len(out) <= WAKE_NAMES_MAX:
        raise ConsoleError(400, f"{WAKE_NAMES_KNOB}: 1 to {WAKE_NAMES_MAX} names", detail)
    if CANONICAL_NAME.casefold() not in seen:
        raise ConsoleError(
            400, f"{WAKE_NAMES_KNOB}: its own name, {CANONICAL_NAME}, is always in it",
            detail)
    return out


def apply_wake_names(brain: Any, names: tuple[str, ...]) -> str:
    """The names on the running gate stack: the next line it weighs reads them."""
    from mind.robot_name import FORMER_NAME

    gates = getattr(brain, "gates", None)
    if gates is None or getattr(gates, "config", None) is None:
        raise _unavailable("the gate stack")
    keeps_former = FORMER_NAME.casefold() in {n.casefold() for n in names}
    aliases = gates.config.wake_aliases if keeps_former else ()
    gates.config = dataclasses.replace(gates.config, wake_names=tuple(names),
                                       wake_aliases=tuple(aliases))
    return (f"gates.wake_names = {', '.join(names)}; the next line the gate weighs "
            "reads them")


def install_wake_names(store: Any, brain: Any) -> tuple[str, ...] | None:
    """At mount: a CONSOLE-written row on the running stack (a seeded row is
    the table's and leaves the boot's names). The names installed, or None."""
    row = store.get("knobs", WAKE_NAMES_KNOB)
    if not row or row.get("writer") != WRITER:
        return None
    names = wake_names_value(row.get("value"))
    apply_wake_names(brain, names)
    return names


#: BRIEF 801: the knobs the addressing gate reads from the store itself, at
#: each line it weighs: live with no applier.
READ_BY_THE_GATE: frozenset[str] = frozenset({_unmute_evidence.UNMUTE_HALF_LIFE_KNOB,
                                              _doubt.DOUBT_LINES_KNOB,
                                              #: BRIEF 898: the social gate's.
                                              _overheard_talk.OVERHEARD_HALF_LIFE_KNOB})


# ------------------------------------------------------------------ appliers

Applier = Callable[[Any, Any], str]
"""`(brain, value) -> a one-line note about what was changed.`"""


def _gate_field(field: str) -> Applier:
    """Replace the frozen `GateConfig` on the live `GateStack`.

    `GateStack.decide` reads `self.config.<mode>` on every turn (`gates.py`),
    so swapping the whole dataclass is what makes a gate knob live. It has to
    be a swap and not an assignment: `GateConfig` is `frozen=True, slots=True`.
    """

    def apply(brain: Any, value: Any) -> str:
        gates = getattr(brain, "gates", None)
        if gates is None or getattr(gates, "config", None) is None:
            raise _unavailable("the gate stack")
        gates.config = dataclasses.replace(gates.config, **{field: value})
        return f"gates.{field} = {value!r}; the next turn's decision reads it"

    return apply


def _engine_attr(field: str) -> Applier:
    def apply(brain: Any, value: Any) -> str:
        engine = getattr(brain, "engine", None)
        if engine is None:
            raise _unavailable("the run engine")
        setattr(engine, field, value)
        return f"engine.{field} = {value!r}; read on the next run"

    return apply


def _tts_attr(field: str) -> Applier:
    def apply(brain: Any, value: Any) -> str:
        tts = getattr(brain, "tts", None)
        if tts is None:
            raise _unavailable("the TTS engine client (BRAIN_VOICE_ENABLED=0?)")
        setattr(tts, field, value)
        return f"tts.{field} = {value!r}; read on the next clause"

    return apply


def _unavailable(what: str) -> ConsoleError:
    return ConsoleError(
        503,
        f"the knob was stored but {what} is not running in this process",
        {"applied": False},
    )


#: The knobs whose change reaches a running object in the same request. Every
#: name here is `restart_required = False` in the catalogue, and every name not
#: here is `True`. `robot.mute`, `robot.beeps` and `robot.volume` are absent on
#: purpose: they are pushed to the robot by `POST /api/robot/{action}`, which is
#: where the body frame belongs, and a knob write only records the intent. That
#: is still true of `robot.volume` after task 39 Part D.9 gave it a frame: the
#: ROUTE sends it, a knob write does not, and the knob row is the console's
#: mirror of `state.volume`.
APPLIERS: dict[str, Applier] = {
    "gate.rest": _gate_field("rest_mode"),
    "gate.floor": _gate_field("floor_mode"),
    "gate.floor_theta0": _gate_field("floor_theta0"),
    "gate.addressing": _gate_field("addressing_mode"),
    "turn.max_tokens": _engine_attr("max_tokens"),
    "turn.tool_max_iterations": _engine_attr("max_tool_iterations"),
    "turn.recall_deadline_s": _engine_attr("recall_deadline_s"),
    "tts.voice": _tts_attr("voice"),
    "voice.tier_b": lambda _brain, value: _tier_b_mode(value),
    "robot.wake_names": lambda brain, value: apply_wake_names(brain, wake_names_value(value)),
}


def _tier_b_mode(value: Any) -> str:
    """BRIEF 749: the hub's mode, read by every Tier B call after this."""
    from ..gateway_voice.tier_b_yield import set_mode

    return f"voice.tier_b = {set_mode(value)!r}; the next Tier B call reads it"


#: BRIEF 536: the three filler-sound knobs and the `sfx_levels` field each
#: one is on the wire (contract 4.16). Outside `APPLIERS` like `robot.volume`,
#: and for its reason: the WRITE sends the frame (`console/api.py`'s knob
#: route), and `value` on the list is the BODY's report where there is one.
SFX_LEVEL_KNOBS: dict[str, str] = {
    "robot.beep_volume": "beep",
    "robot.chirp_volume": "chirp",
    "robot.thinking_volume": "thinking",
}

#: BRIEF 894: the knob the `antennas` frame carries, and the `state` row the
#: converge push reads it from (`ConvergeState.antennas_frame`).
ANTENNAS_KNOB = "body.antennas_present"
ANTENNAS_STATE_KEY = "antennas_present"

#: Why a body's levels are missing, in plain words, keyed by
#: `BodyTelemetry.sfx_levels()["why"]`. Each reads after "not applied: ".
SFX_NOT_APPLIED: dict[str, str] = {
    "no_status": "no body has reported its levels to this brain yet",
    "predates": "the body predates the sfx_levels frame (it needs body {since}, "
                "it runs {version}); it ignores the frame and keeps today's level",
    "not_reported": "the body ({version}) reports no levels; its audio is off",
}


def body_levels(brain: Any) -> dict[str, Any] | None:
    """`BodyTelemetry.sfx_levels()` off the brain, or None with no telemetry."""
    telemetry = getattr(brain, "body_telemetry", None)
    if telemetry is None:
        return None
    try:
        return telemetry.sfx_levels()
    except Exception:  # pragma: no cover - a reader bug must not 500 the list
        log.exception("knobs: the body's sfx levels could not be read")
        return None


def not_applied_note(report: Mapping[str, Any] | None) -> str:
    """The "not applied: ..." words for a report that carries no levels."""
    why = (report or {}).get("why") or "no_status"
    words = SFX_NOT_APPLIED.get(why, SFX_NOT_APPLIED["no_status"])
    return "not applied: " + words.format(
        since=(report or {}).get("since") or "?",
        version=(report or {}).get("app_version") or "an unknown version",
    )


def overlay_body(out: dict[str, Any], report: Mapping[str, Any] | None) -> dict[str, Any]:
    """Brief 536: a filler-sound knob row shows the BODY's own value.

    With a report, `value` is what the body holds, `source` is `"body"`, the
    row's figure is kept as `stored_value`, and `applied` says whether the two
    agree. Without one, `value` stays the stored figure, `source` `"stored"`,
    `applied` False and `note` says why in words -- the knob says it is not
    applied rather than letting a stored number read as the robot's.
    """
    field = SFX_LEVEL_KNOBS.get(out.get("key"))
    if field is None:
        return out
    levels = (report or {}).get("levels")
    if isinstance(levels, Mapping) and field in levels:
        stored = out.get("value")
        out["stored_value"] = stored
        out["value"] = levels[field]
        out["source"] = "body"
        try:
            out["applied"] = abs(float(levels[field]) - float(stored)) < 1e-9
        except (TypeError, ValueError):
            out["applied"] = False
        out["note"] = ("applied: the body holds this level" if out["applied"] else
                       f"the body holds {float(levels[field]):g}, not the stored "
                       f"{stored}; it is re-sent at the next connect")
        return out
    out["source"] = "stored"
    out["applied"] = False
    out["note"] = not_applied_note(report)
    return out


#: TASK 244: WHICH KNOBS ARE A VIEW OF THE RUNNING CONFIGURATION, and the
#: `GateConfig` field each one shows. ONE declaration, used by the overlay, by
#: the seeder and by the contract test, so a fifth gate cannot arrive in the
#: catalogue without arriving here.
#:
#: WHY AN OVERLAY AND NOT A WRITE-BACK. `GateConfig.from_env` reads the
#: ENVIRONMENT at `app.py`'s build and never this table, so the row's value and
#: the running value have two sources and drift the moment `brain.env` differs
#: from the catalogue -- which is what 244 measured: `gate.rest` read `shadow`
#: on the console while the robot ran `BRAIN_GATE_REST=enforce` and really
#: refused 5 of his voice turns that week. A write-back at boot would fix the
#: display for exactly as long as nothing changed it afterwards; an applier
#: (`APPLIERS` above) changes the live config without touching the row, so the
#: display has to be read from the live object or it goes stale again on the
#: first write. The seeder uses this map too, so a fresh store starts true.
LIVE_FROM_CONFIG: dict[str, str] = {
    "gate.rest": "rest_mode",
    "gate.floor": "floor_mode",
    "gate.addressing": "addressing_mode",
    "gate.floor_theta0": "floor_theta0",
}


def live_config(brain: Any) -> Any:
    """The running `GateConfig`, or None when there is no gate stack.

    None is NOT a value: a console reading a brain that has not built its
    gates yet must say so rather than publish the stored mirror as live.
    """
    gates = getattr(brain, "gates", None)
    return getattr(gates, "config", None) if gates is not None else None


def live_values(brain: Any) -> dict[str, Any]:
    """`{knob name: the running value}` for every knob in `LIVE_FROM_CONFIG`.

    Empty when there is no gate stack, so a caller splats it and the rows fall
    back to `stored` with their source named -- the 242 shape: an absent
    reading contributes NO fields rather than zeros.
    """
    config = live_config(brain)
    if config is None:
        return {}
    out: dict[str, Any] = {}
    for key, field in LIVE_FROM_CONFIG.items():
        try:
            out[key] = getattr(config, field)
        except AttributeError:
            #: A knob naming a field `GateConfig` does not have is a BUG in
            #: this map, and it must not take the whole route down with it:
            #: the row falls back to `stored` and the contract test below is
            #: what fails instead.
            log.warning("knobs: %s names no GateConfig field %r", key, field)
    #: BRIEF 971 addendum: the names the running gate answers to.
    with contextlib.suppress(AttributeError, TypeError):
        out[WAKE_NAMES_KNOB] = ",".join(config.wake_names)
    return out


def seed(store: Any, *, writer: str = WRITER + ".seed", live: Any = None) -> list[str]:
    """Write every catalogue knob that has no row yet. Returns the names added.

    Existing rows are never touched -- not their value, not their bounds. The
    catalogue is a declaration of what exists, not an assertion of what it
    should be set to.
    """
    added: list[str] = []
    #: TASK 244: a fresh row for a knob that MIRRORS the running config is
    #: seeded from that config and not from the catalogue's default, so a new
    #: store does not start by misreporting the robot. `live` is the running
    #: `GateConfig` (or a brain; both are accepted, because the mount has the
    #: brain and a test has the config).
    live_now = live_values(live) if live is not None and live_config(live) is not None else (
        {k: getattr(live, f) for k, f in LIVE_FROM_CONFIG.items()
         if live is not None and hasattr(live, f)}
    )
    for spec in CATALOGUE:
        try:
            if store.get("knobs", spec.name) is not None:
                continue
            store.set(
                "knobs",
                spec.name,
                {
                    "type": spec.type,
                    "value": live_now.get(spec.name, spec.value),
                    "min": spec.min,
                    "max": spec.max,
                    "choices": spec.choices,
                    "description": spec.description,
                    "restart_required": 1 if spec.restart_required else 0,
                },
                writer=writer,
            )
            added.append(spec.name)
        except Exception:
            log.exception("console: seeding knob %s failed", spec.name)
    return added


def row_bounds(row: dict[str, Any]) -> dict[str, Any]:
    """The `type`/`min`/`max`/`choices` a 422 has to carry, from the row."""
    choices = row.get("choices")
    if isinstance(choices, str):
        try:
            choices = json.loads(choices)
        except ValueError:  # pragma: no cover - the store writes valid json
            choices = None
    return {
        "type": row.get("type"),
        "min": row.get("min"),
        "max": row.get("max"),
        "choices": choices,
    }


def coerce(name: str, knob_type: str | None, value: Any) -> Any:
    """The declared Python type, or a 422. Mirrors `Store._coerce_knob`.

    Done here as well as in the store so the failure is an HTTP 422 carrying
    the bounds rather than a `KnobBoundsError` turning into a 500, and so a
    bool knob does not silently accept the string `"maybe"` as truthy.
    """
    try:
        if knob_type == "int":
            if isinstance(value, bool):
                raise ValueError("a boolean is not an int here")
            if isinstance(value, float) and not value.is_integer():
                raise ValueError(f"{value!r} is not a whole number")
            return int(value)
        if knob_type == "float":
            if isinstance(value, bool):
                raise ValueError("a boolean is not a float here")
            number = float(value)
            #: 763 (8): NaN compares false with both bounds, and inf passes a
            #: knob with no max: neither is a setting.
            if not math.isfinite(number):
                raise ValueError(f"{value!r} is not a finite number")
            return number
        if knob_type == "bool":
            #: BRIEF 965: a real `bool`, never `1`/`0`, so a typed writer after
            #: `validate` (`_antennas_write` refuses a non-bool) gets one. The
            #: store's `_coerce_knob` still persists it as 0/1, the row its
            #: readers know; `True == 1`, so choices and bounds read the same.
            if isinstance(value, bool):
                return value
            if isinstance(value, (int, float)) and value in (0, 1):
                return bool(value)
            if isinstance(value, str) and value.strip().lower() in (
                "1", "true", "yes", "on", "0", "false", "no", "off",
            ):
                return value.strip().lower() in ("1", "true", "yes", "on")
            raise ValueError(f"{value!r} is not a boolean")
        if knob_type in ("str", "enum"):
            if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                raise ValueError(f"{value!r} is not a string")
            return str(value)
    except (TypeError, ValueError) as exc:
        raise ConsoleError(
            422,
            f"knobs.{name}: {value!r} is not a {knob_type}: {exc}",
            {"name": name, "value": value, "type": knob_type},
        ) from None
    return value


def validate(name: str, row: dict[str, Any], value: Any) -> Any:
    """`type`, then `choices`, then `min`, then `max`. 422 with the bounds."""
    bounds = row_bounds(row)
    typed = coerce(name, bounds["type"], value)
    detail = {"name": name, "value": value, **bounds}
    choices = bounds["choices"]
    if choices and typed not in choices:
        raise ConsoleError(422, f"knobs.{name}: {typed!r} is not one of {choices!r}", detail)
    low, high = bounds["min"], bounds["max"]
    if low is not None and typed < low:
        raise ConsoleError(422, f"knobs.{name}: {typed!r} is below min {low!r}", detail)
    if high is not None and typed > high:
        raise ConsoleError(422, f"knobs.{name}: {typed!r} is above max {high!r}", detail)
    return typed


def public(
    row: dict[str, Any],
    *,
    live: Mapping[str, Any] | None = None,
    body: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One knob row as the API renders it: bounds decoded, flags as booleans.

    **TASK 244: `value` IS THE RUNNING VALUE WHERE THERE IS ONE, AND `source`
    SAYS WHICH.** `live` is `live_values(brain)`; for a knob in
    `LIVE_FROM_CONFIG` whose running value was read, `value` is that value,
    `source` is `"live"`, and the table's own figure is kept beside it as
    `stored_value` -- never dropped. Keeping it is the point: Ryan's console
    read `gate.rest|shadow` over a robot running `enforce`, and a reader who
    sees `value: enforce, stored_value: shadow` can tell that the mirror was
    wrong, where a silently corrected row looks like a table that was always
    right and teaches nobody.

    `source` is `"stored"` when the knob is not a view of the running config,
    or when there is no gate stack to read -- which is a different silence
    from a disagreement and says so rather than publishing the mirror as live.
    """
    out = dict(row)
    out["choices"] = row_bounds(row)["choices"]
    out["restart_required"] = bool(row.get("restart_required"))
    #: The reply's sampling rows are live too: `PUT /api/knobs/{name}` hands
    #: them to `PUT /api/turn/sampling`, which installs them on the engine.
    #: Brief 721: and the sampling table's group rows, the same way.
    out["live"] = (row.get("key") in APPLIERS or row.get("key") in CONSOLE_KNOBS.values()
                   or row.get("key") in READ_BY_THE_MIND
                   or row.get("key") in READ_BY_THE_NIGHT
                   or row.get("key") in READ_BY_THE_GATEWAY
                   or row.get("key") in READ_BY_THE_GATE
                   or any(row.get("key") in g.values() for g in GROUP_KNOBS.values()))
    key = row.get("key")
    #: BRIEF 740 (1): the default beside the value, for every declared knob.
    spec = CATALOGUE_BY_NAME.get(str(key or ""))
    out["default"] = spec.value if spec is not None else None
    out["source"] = "stored"
    if key == WAKE_NAMES_KNOB:
        #: BRIEF 971 addendum: written on the console, or the code's table
        #: (the boot's names), as `set_by` always; with a gate stack to read,
        #: `value` is the running list and `source` says which set it.
        out["set_by"] = "console" if row.get("writer") == WRITER else "table"
        if live and key in live:
            out["source"] = out["set_by"]
            out["stored_value"] = row.get("value")
            out["value"] = live[key]
    if live and key in LIVE_FROM_CONFIG and key in live:
        running = live[key]
        out["source"] = "live"
        out["stored_value"] = row.get("value")
        out["value"] = running
    if key in SFX_LEVEL_KNOBS:
        #: BRIEF 536: `body` is `body_levels(brain)`, the body's own report.
        overlay_body(out, body)
    return out


__all__ = [
    "APPLIERS",
    "CATALOGUE",
    "CATALOGUE_BY_NAME",
    "GATE_MODES",
    "LIVE_FROM_CONFIG",
    "READ_BY_THE_GATE",
    "READ_BY_THE_GATEWAY",
    "READ_BY_THE_MIND",
    "READ_BY_THE_NIGHT",
    "SFX_LEVEL_KNOBS",
    "live_config",
    "live_values",
    "TYPES",
    "WRITER",
    "KnobSpec",
    "coerce",
    "public",
    "row_bounds",
    "seed",
    "validate",
]
