"""BRIEF 632: a lively exchange lowers the bar for speaking up.

HIS WORDS (decision 233): "an active back and forth exchange changes the
threshold at which the robot volunteers topics ... If I re-engage, it
continues. A couple failed attempts at sustained conversation, and it fades to
a baseline", and "A short dismissive response answering a question, 'Yes. Sure,
whatever.' shouldn't count, but a few sentances of quick back and forth
indicate more active conversation".

WHAT IT IS. ONE short-lived level, `engagement`, in [0, 1], baseline 0, kept
per SPEAKER of his turns (the turn row's `speaker`; a different speaker starts
at baseline), in memory and in one state row (`STATE`). It is NEVER written
into `mind.receptivity`'s posteriors: a bid decided at a raised level is filed
there under its own context cell (`receptivity.ENGAGED_CELL`) and moves no
quiet-room count.

ITS EVIDENCE IS HIS TURNS ONLY, read off the rows, model-free, by `fold`:

  * CONTENTFUL: the turn carries referent tokens by `mind.cooling.tokens` (the
    one tokeniser and its stop list) after `ACKNOWLEDGEMENTS`. "Yes. Sure,
    whatever." is not contentful at any length; "Miles Davis." is at two
    words. Length is never the test.
  * A COMMAND or utility turn: its run called tools and every one of them is
    of a utility family (`UTILITY_FAMILIES`: music, the house, rest, the
    briefing), read from the `tool_call` ledger rows by the run's id; or, with
    no tool, every referent token it carries is a utility word
    (`UTILITY_WORDS`: "what time is it", "louder", "set a timer").
  * THE TEMPO: from the end of the robot's last line (its row's `ts` plus its
    `spoken_ms`) to the start of his (his row's `ts` less his words at
    `HIS_WORDS_PER_S`).
  * WHAT IT ANSWERED: the robot's last line inside `ANSWER_WINDOW_S`: one it
    VOLUNTEERED (a `social` or `presence` turn's reply), a question in a reply
    to his own command (inside his task), a question in a reply to anything
    else (a follow-up to keep the talk going), a plain reply, or nothing (he
    started it).

THE MOVES (`move_for`, `apply`):

  * a contentful, non-command turn RISES: `BASE_RISE x tempo x prompted x (1 +
    momentum) x (1 + REENGAGE_W x trace)`, applied as `level += rise x (1 -
    level)`. `momentum` is 627's idiom: each rise adds one to a trace that
    halves every `MOMENTUM_HL_S`, so the first moves it a little and the third
    in a minute a lot, and three short quick exchanges count for more than one
    long monologue. Him starting it unprompted is `UNPROMPTED` times an answer.
  * a command turn, and a non-contentful answer inside his own task, are
    NEUTRAL: nothing moves.
  * a MISS is a non-contentful answer, or no answer inside `ABSENT_S`, to
    something the robot volunteered or to a follow-up it asked: the first takes
    `MISS_SHARE` of the level, the second in a row returns it to baseline.
  * "not now" / "quiet" (`mind.route.TOLD_SILENT_RE`, the one list), a barge-in
    stop (his non-contentful turn over a line it cut), the mute and rest ZERO it
    at once (they reach `receptivity` as they did; nothing here changes that).
  * each line the robot VOLUNTEERS SPENDS `SPEND_SHARE` of the level and stands
    pending until he answers, so remarks cannot chain without him.
  * 628's judgement of how an exchange landed REFINES the move made for its
    run (`refine`): a warm short answer read as no rise is lifted, a rise that
    landed badly (sarcasm) is taken back.
  * it drains with quiet, halving every `HALF_LIFE_S`; a slower trace of the
    same rises (`TRACE_HL_S`) scales the next rise, so a talk that was lively
    rebuilds in a turn or two and from cold it takes several.

No counter, timer or cap (decisions 83, 187): decays and shares only; the
answer window is the evidence's own, as the outcome rows' is. Decision 216: no
model call; nothing here is on a reply's path.

WHAT IT DOES, IN ONE PLACE: `bar_factor`, read by the one social decider
(`brain.social.moment.Gate.price`) on the bar for speech the robot starts.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from . import robot_name
from .common import (
    HIS_SOURCES,
    TURN_ROLE_HIS,
    append_ledger,
    epoch,
    is_his_words,
    iso,
    read_state,
    write_state,
)

log = logging.getLogger("mind.engagement")

WRITER = "mind.engagement"
#: The one state row (`state.mind.engagement`).
STATE = "mind.engagement"
STATE_VERSION = 1
#: Each move is one ledger row on the social source (kinds, times, numbers).
LEDGER_SOURCE = "social"
EVENT = "social.engagement"

# ------------------------------------------------------------ the figures
#
# Proposed from the replay of his turns of 11-17 to 11-25
# (`bench/632/replay_engagement.py`, `docs/results/632-engagement.md`).

#: The level drains with quiet: a half-life, so it never needs a clock rule.
HALF_LIFE_S = 180.0
#: Under this a level is gone (decay prunes it to baseline; not a cap).
RAISED_AT = 0.05
#: A rise's unit, before tempo, prompting, momentum and the trace.
BASE_RISE = 0.10
#: Quick tempo: a start this soon after its line ended counts `TEMPO_QUICK`
#: times; one `SLOW_S` or later counts once; linear between.
QUICK_S = 3.0
SLOW_S = 15.0
TEMPO_QUICK = 1.5
#: Him starting a non-command turn unprompted, against an answer.
UNPROMPTED = 1.5
#: 627's momentum: each rise adds one to this trace, which halves this fast.
MOMENTUM_HL_S = 60.0
#: The slower trace (re-engagement): the rises' sum, halving this slowly. It
#: scales a rise by `1 + REENGAGE_W x trace / (1 + trace)`: saturating, so a
#: long lively evening at most doubles a rise (a shape, not a cap).
TRACE_HL_S = 1800.0
REENGAGE_W = 1.0
#: The first miss takes this share; the second in a row returns to baseline.
MISS_SHARE = 0.6
#: Each line it volunteers spends this share of the level.
SPEND_SHARE = 0.25
#: A line of the robot's is answered by a turn of his starting this soon after
#: it ended; past it his turn starts something of his own.
ANSWER_WINDOW_S = 60.0
#: Something it volunteered (or a follow-up it asked) and no turn of his this
#: long after it ended is an absent answer: a miss.
ABSENT_S = 30.0
#: His words per second, for when his turn started (the row stamps its end).
HIS_WORDS_PER_S = 2.5
#: A robot line's speaking time when its row has no `spoken_ms` yet.
ROBOT_CHARS_PER_S = 15.0
#: A turn of his waits this long for its reply row (so its tool calls are in)
#: before it is read without one.
SETTLE_S = 20.0
#: 628: a liked exchange lifts a turn read as no rise by this much per strength.
REFINE_RISE = 0.06
#: AT FULL ENGAGEMENT THE FLOOR IS HALVED (`bar_factor`): a spoken rung the
#: robot starts pays `1 - BAR_CUT x level` of its floor, and (planning's ruling
#: (a)) `1 - level` of his turn's damper (`his_turn_factor`).
BAR_CUT = 0.5

#: The brief's acknowledgement list, and its near spellings. `cooling.tokens`
#: already drops words under three letters ("ok", "mm").
ACKNOWLEDGEMENTS = frozenset({
    "yes", "sure", "ok", "okay", "whatever", "fine", "mm", "mmm", "mhm", "hmm",
    "yeah", "yep", "yup", "nope", "alright", "right", "huh", "cool", "thanks",
    "thank", "nah", "uh-huh", "uhh", "umm",
    #: Calling it by name or saying hello carries nothing to talk about.
    "robot", *robot_name.NAMES_LOWER, "hey", "hello", "hiya", "morning", "evening",
    "night", "good",
})
#: The tool families of a utility turn: music, the house, rest, the briefing.
UTILITY_FAMILIES = frozenset({"roon", "home_assistant", "rest", "briefing"})
#: Lookups the reply makes on its own account (its memory, its camera): they
#: say nothing about what he asked for, so the test is made without them.
INCIDENTAL_FAMILIES = frozenset({"memory", "camera"})
#: The words a tool-less utility turn is made of ("what time is it", "louder").
UTILITY_WORDS = frozenset({
    "what", "what's", "time", "volume", "louder", "quieter", "softer", "turn",
    "set", "timer", "minute", "minutes", "second", "seconds", "hour", "hours",
    "stop", "pause", "play", "resume", "skip", "next", "previous", "lights",
    "light", "off", "mute", "unmute", "music", "song", "track", "alarm",
    "remind", "reminder", "weather", "briefing", "please", "can", "could",
    "would", "it's", "is", "down", "up", "again", "start", "cancel",
})
#: The user rows whose reply is a line the robot volunteered.
VOLUNTEER_SOURCES = frozenset({"social", "presence"})
#: `turns.speech_outcome` of a line he cut off.
CUT = "cut"
#: The key of a turn with no speaker label.
SOMEONE = "someone"

#: The moves, by name, and the zeroing reasons.
RISE = "rise"
NEUTRAL = "neutral"
MISS = "miss"
SPEND = "spend"
ZERO = "zero"
REFINED = "refined"
DRAIN = "drain"
MOVES = (RISE, NEUTRAL, MISS, SPEND, ZERO, REFINED)
WHY_TOLD_SILENT = "told_silent"
WHY_BARGE_IN = "barge_in_stop"
WHY_MUTED = "muted"
WHY_RESTING = "resting"
WHY_ABSENT = "absent"
#: BRIEF 774 (step 3): his "not now" or no to a check line ("have you got a
#: moment?"): ONE miss, not the zero "not now" is elsewhere; and his yes to
#: it, which neither rises nor misses (the talk it opens is what rises).
WHY_FIRST_HELD = "first_held"
WHY_FIRST_YES = "first_yes"
#: The row that names a check line's run (`brain.social.last_bid.STATE_KEY`,
#: its `first` state and `run_id`), respelled because `mind` does not import
#: `brain`; held equal by test.
FIRST_ROW_KEY = "social.last_bid"
FIRST_STATE = "first"

#: What his turn answered (`context_of`).
CTX_UNPROMPTED = "unprompted"
CTX_VOLUNTEERED = "volunteered"
CTX_FOLLOW_UP = "follow_up"
CTX_HIS_TASK = "his_task"
CTX_REPLY = "reply"

#: The reads `fold` makes, each bounded.
TURN_PAGE = 200
TOOL_SCAN = 400
EXCHANGE_SCAN = 50
#: Runs kept to join a reply row and 628's judgement to the turn they follow.
RUNS_KEPT = 64

_QUESTION = re.compile(r"\?\s*(\[[^\]]*\]\s*)*$")
_TAG = re.compile(r"\[[A-Z_]+(?::[^\]]*)?\]")


# ------------------------------------------------------------- the readings


def words_of(text: Any) -> set[str]:
    """The referent tokens of a turn: `cooling.tokens` less the acknowledgements."""
    from .cooling import tokens

    plain = _TAG.sub(" ", str(text or ""))
    return {w for w in tokens(plain) if w not in ACKNOWLEDGEMENTS}


def contentful(text: Any) -> bool:
    """Does the turn carry anything but acknowledgement? Never its length."""
    return bool(words_of(text))


def is_command(text: Any, families: Sequence[str] = ()) -> bool:
    """A tool-only utility request. With tools: every family a utility one.
    With none: every referent token a utility word (and at least one)."""
    fams = [str(f) for f in families
            if str(f or "") and str(f) not in INCIDENTAL_FAMILIES]
    if fams:
        return all(f in UTILITY_FAMILIES for f in fams)
    from .cooling import tokens

    said = tokens(_TAG.sub(" ", str(text or ""))) - ACKNOWLEDGEMENTS
    return bool(said) and said <= UTILITY_WORDS


def asks(text: Any) -> bool:
    """Does the robot's line end on a question (its tags aside)?"""
    return bool(_QUESTION.search(str(text or "").strip()))


def told_silent(text: Any) -> bool:
    """`mind.route.TOLD_SILENT_RE`, the one phrase list, imported."""
    from .route import TOLD_SILENT_RE

    return bool(TOLD_SILENT_RE.search(str(text or "")))


def tempo_factor(gap_s: float | None) -> float:
    """`TEMPO_QUICK` at `QUICK_S` or sooner, 1.0 at `SLOW_S` or later."""
    if gap_s is None:
        return 1.0
    g = max(0.0, float(gap_s))
    if g <= QUICK_S:
        return TEMPO_QUICK
    if g >= SLOW_S:
        return 1.0
    return TEMPO_QUICK - (TEMPO_QUICK - 1.0) * (g - QUICK_S) / (SLOW_S - QUICK_S)


def _halve(value: float, dt: float, half_life: float) -> float:
    if dt <= 0.0:
        return float(value)
    return float(value) * math.pow(0.5, dt / float(half_life))


def his_turn_factor(level: float) -> float:
    """PLANNING'S RULING (a): his turn's damper, on a spoken rung the robot
    starts, times `1 - level`: gone at full engagement."""
    return 1.0 - max(0.0, min(1.0, float(level or 0.0)))


def bar_factor(level: float) -> float:
    """THE ONE FACTOR THE DECIDER READS: `1 - BAR_CUT x level`, so at full
    engagement the bar for speech the robot starts is halved."""
    return 1.0 - BAR_CUT * max(0.0, min(1.0, float(level or 0.0)))


def raised(level: float) -> bool:
    return float(level or 0.0) >= RAISED_AT


def lull_open(state: Mapping[str, Any] | None, now: float) -> bool:
    """BRIEF 632 (rider 2): may the pause after its reply turn the topic? The
    level is raised, and nothing of its own (660's afterthought: a correction
    or an addition) has been said since his last turn."""
    if not state or state.get("volunteered_since_turn"):
        return False
    return raised(level_of(state, now))


# ------------------------------------------------- BRIEF 633: its readers
#
# "Most of what makes a conversation feel sustained is in the reply itself."
# Four readers of the one level, none with a copy of its arithmetic: the reply
# is told the state of the talk (`talk_state`, `talk_clause`), the mood hears a
# lively run and a run of misses (`mood_pushes`), and the gaze holds on him
# (`aside_period_factor`, `aside_dwell_factor`). Decision 216: no model call.

#: THE TALK IS LIVELY at one half: what 632's replay counted as a lively
#: stretch (`docs/results/632-engagement.md`), three short quick exchanges.
LIVELY_AT = 0.5
#: The three states, and no more (brief 633 (1)).
TALK_BRIEF = "brief"
TALK_ORDINARY = "ordinary"
TALK_LIVELY = "lively"
TALK_STATES = (TALK_BRIEF, TALK_ORDINARY, TALK_LIVELY)
#: The moves that say he is keeping it short: a miss (a non-contentful or
#: absent answer to something it volunteered or asked to keep the talk going)
#: and a zero ("not now", a barge-in stop, the mute, rest). Their direction is
#: down; they stand for the level's own half-life after the move.
_BRIEF_KINDS = frozenset({MISS, ZERO})

#: THE CLAUSE, in three states, in the mood line's own voice: THE FACT ONLY,
#: never an instruction (planning's ruling on 633's hold). What a lively talk
#: allows is sealed once, state-independently, beside the rules it relaxes
#: (`brain.context.blocks.ON_MY_MIND_INSTRUCTION` and AGENTS.md's "one plain
#: sentence" line, each "... or, when my mood line says the talk is lively,
#: ..."). ORDINARY says nothing: the reply is built as today.
TALK_CLAUSES: dict[str, str] = {
    TALK_BRIEF: "he is keeping his answers short",
    TALK_ORDINARY: "",
    TALK_LIVELY: "the talk is lively",
}


def talk_state(state: Mapping[str, Any] | None, now: float) -> str:
    """BRIEF 633 (1): the state of the talk with the person it is talking
    with, from the level and its direction. BRIEF while his last move was a
    miss or a zero inside the level's own half-life (the direction is down);
    LIVELY at `LIVELY_AT` or over; ORDINARY otherwise, and with no one."""
    if not state:
        return TALK_ORDINARY
    who = state.get("current")
    if not who:
        return TALK_ORDINARY
    entry = person(state, who)
    at = entry.get("at")
    if entry.get("last_kind") in _BRIEF_KINDS and isinstance(at, (int, float)) \
            and now - float(at) <= HALF_LIFE_S:
        return TALK_BRIEF
    if level_of(state, now) >= LIVELY_AT:
        return TALK_LIVELY
    return TALK_ORDINARY


def talk_clause(state: Mapping[str, Any] | None, now: float) -> str:
    """The clause for the state of the talk, "" when it is ordinary."""
    return TALK_CLAUSES[talk_state(state, now)]


#: BRIEF 633 (3): THE MOOD HEARS IT, through 627's fast layer and its momentum
#: (`mind.mood.push`): a rise that leaves the talk lively lifts it, with half
#: of 628's `LIKE` unit; a miss sours it with half of its `DISLIKE` unit. Half
#: a unit is under a twentieth of the scale, so one miss is nothing (under
#: `mood.FEEL_V_STEP`, the line's word does not move); the cause's trace
#: compounds, so a run of them sours it and a sustained lively talk builds.
MOOD_UNIT_SHARE = 0.5
#: The causes, `"<who>:<what>"` (627's form). BRIEF 944 (rider): keys of
#: engagement's OWN, never the exchange appraisal's: a lively rise was
#: `"<who>:talking with me"`, the key the appraisal mints for a liked talk, and
#: on 12-06 260 rises compounded that shared trace before the appraisal's
#: push met it. The appraisal is not shown these as standing causes and keeps
#: one it mints in these words under their line words (`exchange_appraisal`);
#: the mood line still says them in the words they always had (`CAUSE_WORDS`,
#: read by `mood.cause_words`).
LIVELY_CAUSE = "lively talk"
MISS_CAUSE = "left hanging"
CAUSE_WORDS: dict[str, str] = {LIVELY_CAUSE: "talking with me",
                               MISS_CAUSE: "leaving me hanging"}


def heard(row: Mapping[str, Any]) -> tuple[float, float, str] | None:
    """`(dv, da, cause)` the mood hears for one move, or None. Pure."""
    from . import mood

    who = str(row.get("who") or SOMEONE).lower()
    move = row.get("move")
    if move == RISE and float(row.get("level") or 0.0) >= LIVELY_AT:
        dv, da = mood.LIKE
        return dv * MOOD_UNIT_SHARE, da * MOOD_UNIT_SHARE, f"{who}:{LIVELY_CAUSE}"
    if move == MISS:
        dv, da = mood.DISLIKE
        return dv * MOOD_UNIT_SHARE, da * MOOD_UNIT_SHARE, f"{who}:{MISS_CAUSE}"
    return None


def mood_pushes(moves: Sequence[Mapping[str, Any]]) -> list[tuple[float, float, str]]:
    """`(dv, da, cause)` for each move the mood hears, in order. Pure."""
    return [p for p in (heard(r) for r in moves) if p is not None]


def feel(store: Any, moves: Sequence[Mapping[str, Any]], *, now: float) -> int:
    """Each move the mood hears, pushed onto the mood row at the move's own
    time (628's entry, `mood.push_row`). How many took. Never raises."""
    from . import mood

    took = 0
    for row in moves:
        push = heard(row)
        if push is None:
            continue
        at = epoch(row.get("ts"))
        try:
            took += bool(mood.push_row(store, float(at if at is not None else now),
                                       push[0], push[1], cause=push[2]))
        except Exception:  # noqa: BLE001 - the mood never costs the fold
            log.warning("engagement: the mood push failed", exc_info=True)
    return took


#: BRIEF 633 (4): THE BODY ATTENDS. At full engagement the look-aside comes
#: half as often (its period band is divided by `1 - GAZE_CUT x level`) and
#: the look away is half as long, so the head is back on him sooner (its dwell
#: is times `1 - GAZE_CUT x level`); at baseline both are 1.0, as today. The
#: right antenna is not driven harder (decision 226): nothing here reaches it.
GAZE_CUT = 0.5


def aside_period_factor(level: float) -> float:
    """The look-aside period's factor: 1.0 at baseline, 2.0 at full."""
    return 1.0 / (1.0 - GAZE_CUT * max(0.0, min(1.0, float(level or 0.0))))


def aside_dwell_factor(level: float) -> float:
    """The look-aside dwell's factor: 1.0 at baseline, 0.5 at full."""
    return 1.0 - GAZE_CUT * max(0.0, min(1.0, float(level or 0.0)))


# ------------------------------------------------------------- the state


def fresh() -> dict[str, Any]:
    return {"version": STATE_VERSION, "people": {}, "current": None, "cursor": 0,
            "exchange_cursor": 0, "robot": None, "pending": None, "runs": {},
            "last": None}


def person(state: Mapping[str, Any], who: str | None) -> dict[str, Any]:
    entry = (state.get("people") or {}).get(str(who or ""))
    return dict(entry) if isinstance(entry, Mapping) else {
        "level": 0.0, "at": None, "trace": 0.0, "momentum": 0.0, "last_kind": None}


def decayed(entry: Mapping[str, Any], now: float) -> dict[str, Any]:
    """The person's numbers aged to `now`, each by its own half-life."""
    out = dict(entry)
    at = entry.get("at")
    if isinstance(at, (int, float)):
        dt = max(0.0, now - float(at))
        out["level"] = _halve(float(entry.get("level") or 0.0), dt, HALF_LIFE_S)
        out["trace"] = _halve(float(entry.get("trace") or 0.0), dt, TRACE_HL_S)
        out["momentum"] = _halve(float(entry.get("momentum") or 0.0), dt, MOMENTUM_HL_S)
    if out.get("level", 0.0) < RAISED_AT:
        out["level"] = 0.0
    out["at"] = now
    return out


def level_of(state: Mapping[str, Any] | None, now: float, who: str | None = None) -> float:
    """The level of the person it is talking with (the speaker of his newest
    turn), or of `who`, at `now`. 0.0 when there is none."""
    if not state:
        return 0.0
    key = who if who is not None else state.get("current")
    if not key:
        return 0.0
    return float(decayed(person(state, key), now)["level"])


def trace_of(state: Mapping[str, Any] | None, now: float, who: str | None = None) -> float:
    if not state:
        return 0.0
    key = who if who is not None else state.get("current")
    if not key:
        return 0.0
    return float(decayed(person(state, key), now)["trace"])


def _move(state: dict[str, Any], who: str, entry: dict[str, Any], *, move: str,
          why: str, before: float, now: float, turn_id: Any = None,
          run_id: Any = None) -> dict[str, Any]:
    state.setdefault("people", {})[who] = entry
    row = {"event": EVENT, "ts": iso(now), "who": who, "move": move, "why": why,
           "before": round(before, 4), "level": round(float(entry["level"]), 4),
           "delta": round(float(entry["level"]) - before, 4),
           "trace": round(float(entry.get("trace") or 0.0), 4),
           "momentum": round(float(entry.get("momentum") or 0.0), 4),
           "turn_id": turn_id, "run_id": run_id}
    state["last"] = {k: row[k] for k in ("ts", "who", "move", "why", "delta", "level")}
    return row


def rise(state: dict[str, Any], who: str, *, now: float, tempo: float = 1.0,
         prompt: float = 1.0, why: str = CTX_REPLY, turn_id: Any = None,
         run_id: Any = None, amount: float | None = None) -> dict[str, Any]:
    """A contentful turn: compounding by momentum and scaled by the trace."""
    entry = decayed(person(state, who), now)
    before = float(entry["level"])
    if amount is None:
        amount = (BASE_RISE * tempo * prompt * (1.0 + float(entry["momentum"]))
                  * (1.0 + REENGAGE_W * float(entry["trace"]) / (1.0 + float(entry["trace"]))))
    gained = float(amount) * (1.0 - before)
    entry["level"] = min(1.0, before + gained)
    entry["momentum"] = float(entry["momentum"]) + 1.0
    entry["trace"] = float(entry["trace"]) + gained
    entry["last_kind"] = RISE
    return _move(state, who, entry, move=RISE, why=why, before=before, now=now,
                 turn_id=turn_id, run_id=run_id)


def neutral(state: dict[str, Any], who: str, *, now: float, why: str,
            turn_id: Any = None, run_id: Any = None) -> dict[str, Any]:
    entry = decayed(person(state, who), now)
    before = float(entry["level"])
    return _move(state, who, entry, move=NEUTRAL, why=why, before=before, now=now,
                 turn_id=turn_id, run_id=run_id)


def miss(state: dict[str, Any], who: str, *, now: float, why: str,
         turn_id: Any = None, run_id: Any = None) -> dict[str, Any]:
    """The first miss takes `MISS_SHARE`; the second in a row is baseline."""
    entry = decayed(person(state, who), now)
    before = float(entry["level"])
    if entry.get("last_kind") == MISS:
        entry["level"] = 0.0
        entry["momentum"] = 0.0
    else:
        entry["level"] = before * (1.0 - MISS_SHARE)
        entry["momentum"] = 0.0
    entry["last_kind"] = MISS
    return _move(state, who, entry, move=MISS, why=why, before=before, now=now,
                 turn_id=turn_id, run_id=run_id)


def zero(state: dict[str, Any], who: str, *, now: float, why: str,
         turn_id: Any = None, run_id: Any = None) -> dict[str, Any]:
    """At once to baseline. "Not now" takes the trace with it."""
    entry = decayed(person(state, who), now)
    before = float(entry["level"])
    entry["level"] = 0.0
    entry["momentum"] = 0.0
    if why == WHY_TOLD_SILENT:
        entry["trace"] = 0.0
    entry["last_kind"] = ZERO
    return _move(state, who, entry, move=ZERO, why=why, before=before, now=now,
                 turn_id=turn_id, run_id=run_id)


def spend(state: dict[str, Any], who: str, *, now: float, why: str = CTX_VOLUNTEERED,
          run_id: Any = None) -> dict[str, Any]:
    """A line the robot volunteered: it spends; it never raises."""
    entry = decayed(person(state, who), now)
    before = float(entry["level"])
    entry["level"] = before * (1.0 - SPEND_SHARE)
    return _move(state, who, entry, move=SPEND, why=why, before=before, now=now,
                 run_id=run_id)


def refine(state: dict[str, Any], *, run_ids: Sequence[str], landed: str,
           strength: int, now: float) -> dict[str, Any] | None:
    """628's judgement corrects the move made for its run: a liked exchange
    whose turn was read as no rise is lifted; a disliked one whose turn rose
    gives that rise back. None when it changes nothing."""
    runs = state.get("runs") or {}
    made = next((runs[r] for r in reversed(list(run_ids)) if r in runs), None)
    s = max(0, min(2, int(strength or 0)))
    if not made or s <= 0 or landed not in ("liked", "disliked"):
        return None
    who = str(made.get("who") or "")
    kind = str(made.get("move") or "")
    entry = decayed(person(state, who), now)
    before = float(entry["level"])
    if landed == "liked" and kind in (NEUTRAL, MISS):
        entry["level"] = min(1.0, before + REFINE_RISE * s * (1.0 - before))
        entry["last_kind"] = RISE
    elif landed == "disliked" and kind == RISE:
        entry["level"] = max(0.0, before - max(0.0, float(made.get("delta") or 0.0)))
    else:
        return None
    made["move"] = REFINED
    return _move(state, who, entry, move=REFINED, why=landed, before=before, now=now,
                 run_id=next(iter(run_ids), None))


# ------------------------------------------------------------- one turn


def context_of(robot: Mapping[str, Any] | None, start: float) -> str:
    """What his turn starting at `start` answered: the robot's last line, if it
    ended inside `ANSWER_WINDOW_S`."""
    if not robot:
        return CTX_UNPROMPTED
    end = float(robot.get("end") or 0.0)
    if start - end > ANSWER_WINDOW_S:
        return CTX_UNPROMPTED
    if robot.get("volunteered"):
        return CTX_VOLUNTEERED
    if robot.get("question"):
        return CTX_HIS_TASK if robot.get("his_command") else CTX_FOLLOW_UP
    return CTX_REPLY


def move_for(*, text: str, families: Sequence[str], robot: Mapping[str, Any] | None,
             start: float) -> tuple[str, str, float, float]:
    """`(move, why, tempo, prompt)` for one turn of his. Pure."""
    if robot and robot.get("first") and \
            start - float(robot.get("end") or 0.0) <= ANSWER_WINDOW_S:
        #: BRIEF 774: his answer to a check line: a hold is one miss, not two.
        from .cooling import holds_off

        if holds_off(text) or told_silent(text):
            return MISS, WHY_FIRST_HELD, 1.0, 1.0
        if not contentful(text):
            return NEUTRAL, WHY_FIRST_YES, 1.0, 1.0
    if told_silent(text):
        return ZERO, WHY_TOLD_SILENT, 1.0, 1.0
    full = contentful(text)
    if robot and robot.get("outcome") == CUT and not full and \
            start - float(robot.get("end") or 0.0) <= ANSWER_WINDOW_S:
        return ZERO, WHY_BARGE_IN, 1.0, 1.0
    ctx = context_of(robot, start)
    command = is_command(text, families)
    if full and not command:
        if ctx == CTX_UNPROMPTED:
            return RISE, ctx, 1.0, UNPROMPTED
        gap = start - float((robot or {}).get("end") or start)
        return RISE, ctx, tempo_factor(gap), 1.0
    if ctx in (CTX_VOLUNTEERED, CTX_FOLLOW_UP) and not full:
        return MISS, ctx, 1.0, 1.0
    return NEUTRAL, ("command" if command else ctx), 1.0, 1.0


def take_turn(state: dict[str, Any], *, who: str, text: str, families: Sequence[str],
              at: float, turn_id: Any = None, run_id: Any = None) -> dict[str, Any]:
    """One turn of his into the state: its move, applied. `at` is his row's
    stamp (its end); his start is that less his words."""
    words = len(str(text or "").split())
    start = float(at) - words / HIS_WORDS_PER_S
    robot = state.get("robot")
    move, why, tempo, prompt = move_for(text=text, families=families, robot=robot,
                                        start=start)
    #: An unlabelled turn is no evidence of another speaker: it is the person
    #: it is talking with. A different label starts at baseline.
    who = who or str(state.get("current") or "") or SOMEONE
    state["current"] = who
    state["pending"] = None
    #: BRIEF 632 (rider 2): nothing of its own said since this turn yet.
    state["volunteered_since_turn"] = False
    if move == ZERO:
        row = zero(state, who, now=at, why=why, turn_id=turn_id, run_id=run_id)
    elif move == RISE:
        row = rise(state, who, now=at, tempo=tempo, prompt=prompt, why=why,
                   turn_id=turn_id, run_id=run_id)
    elif move == MISS:
        row = miss(state, who, now=at, why=why, turn_id=turn_id, run_id=run_id)
    else:
        row = neutral(state, who, now=at, why=why, turn_id=turn_id, run_id=run_id)
    if run_id:
        runs = state.setdefault("runs", {})
        runs[str(run_id)] = {"who": who, "move": row["move"], "delta": row["delta"],
                             "command": why == "command", "turn_id": turn_id}
        for old in list(runs)[:-RUNS_KEPT]:
            runs.pop(old, None)
    return row


def take_robot_line(state: dict[str, Any], *, text: str, at: float, spoken_ms: Any,
                    outcome: Any, volunteered: bool, run_id: Any = None,
                    first: bool = False) -> dict[str, Any] | None:
    """One line of the robot's: remembered for his next turn; a volunteered
    line spends the level and stands pending, as does a follow-up it asked."""
    speech = _TAG.sub(" ", str(text or "")).strip()
    if not speech:
        return None
    if isinstance(spoken_ms, (int, float)) and spoken_ms > 0:
        end = float(at) + float(spoken_ms) / 1000.0
    else:
        end = float(at) + len(speech) / ROBOT_CHARS_PER_S
    made = (state.get("runs") or {}).get(str(run_id or "")) or {}
    question = asks(speech)
    state["robot"] = {"end": end, "volunteered": bool(volunteered), "question": question,
                      "his_command": bool(made.get("command")),
                      "outcome": str(outcome or ""), "run_id": run_id,
                      #: BRIEF 774: a check line, whose answer `move_for` reads.
                      "first": bool(first)}
    who = state.get("current")
    row = None
    if volunteered:
        #: An addition, a correction or a remark since his last turn.
        state["volunteered_since_turn"] = True
    if volunteered and who:
        row = spend(state, str(who), now=float(at), run_id=run_id)
    if who and (volunteered or (question and not made.get("command"))):
        state["pending"] = {"who": who, "deadline": end + ABSENT_S,
                            "why": CTX_VOLUNTEERED if volunteered else CTX_FOLLOW_UP}
    return row


def take_absent(state: dict[str, Any], now: float) -> dict[str, Any] | None:
    """A pending line whose window closed with no turn of his: a miss."""
    pending = state.get("pending")
    if not isinstance(pending, Mapping):
        return None
    if now < float(pending.get("deadline") or 0.0):
        return None
    state["pending"] = None
    return miss(state, str(pending.get("who") or SOMEONE), now=float(pending["deadline"]),
                why=WHY_ABSENT)


def take_quiet(state: dict[str, Any], *, now: float, muted: bool = False,
               resting: bool = False) -> dict[str, Any] | None:
    """The mute and rest zero the level of the person it is talking with."""
    who = state.get("current")
    if not who or not (muted or resting):
        return None
    if level_of(state, now, who) <= 0.0:
        return None
    return zero(state, str(who), now=now, why=WHY_MUTED if muted else WHY_RESTING)


# ------------------------------------------------------------- the fold


def load(store: Any) -> dict[str, Any]:
    held = read_state(store, STATE)
    if not isinstance(held, dict) or held.get("version") != STATE_VERSION:
        return fresh()
    return held


def save(store: Any, state: Mapping[str, Any]) -> bool:
    return write_state(store, STATE, state, writer=WRITER)


def _families_by_run(store: Any) -> dict[str, list[str]]:
    from .receptivity import SOCIAL_SOURCE  # noqa: F401 - the same store contract

    try:
        found = store.query("ledger", where={"source": "gateway", "event": "tool_call"},
                            order="id desc", limit=TOOL_SCAN)
    except Exception:  # noqa: BLE001 - a reading never costs the fold
        log.warning("engagement: the tool calls could not be read", exc_info=True)
        return {}
    out: dict[str, list[str]] = {}
    for row in found or ():
        body = row.get("json") if isinstance(row.get("json"), Mapping) else {}
        run = str(body.get("run_id") or "")
        if run:
            out.setdefault(run, []).append(str(body.get("family") or ""))
    return out


def fold_rows(state: dict[str, Any], turns: Sequence[Mapping[str, Any]], *,
              families: Mapping[str, Sequence[str]], now: float,
              first_runs: Sequence[str] = ()) -> list[dict[str, Any]]:
    """The turns past the cursor, in id order, into the state; the moves made.

    A turn of his is read once its reply row is in (its tool calls are then
    recorded) or `SETTLE_S` after it, and the fold stops at the first that is
    not yet: the order is the conversation's. Pure but for the state."""
    moves: list[dict[str, Any]] = []
    ordered = sorted((t for t in turns if isinstance(t.get("id"), int)),
                     key=lambda t: t["id"])
    replied = {str(t.get("run_id")) for t in ordered
               if t.get("role") == "assistant" and t.get("run_id")}
    volunteer_runs = {str(t.get("run_id")) for t in ordered
                      if t.get("role") == TURN_ROLE_HIS and t.get("run_id")
                      and str(t.get("source") or "") in VOLUNTEER_SOURCES}
    held = set(state.get("volunteer_runs") or ()) | volunteer_runs
    for t in ordered:
        if int(t["id"]) <= int(state.get("cursor") or 0):
            continue
        at = epoch(t.get("ts"))
        if at is None:
            state["cursor"] = int(t["id"])
            continue
        if t.get("role") == "assistant":
            if t.get("speech_outcome") is None and now - at < SETTLE_S:
                break
            absent = take_absent(state, at)
            if absent:
                moves.append(absent)
            row = take_robot_line(state, text=str(t.get("text") or ""), at=at,
                                  spoken_ms=t.get("spoken_ms"),
                                  outcome=t.get("speech_outcome"),
                                  volunteered=str(t.get("run_id") or "") in held,
                                  run_id=t.get("run_id"),
                                  first=bool(t.get("run_id"))
                                  and str(t.get("run_id")) in set(first_runs))
            if row:
                moves.append(row)
        elif is_his_words(t):
            run = str(t.get("run_id") or "")
            if run and run not in replied and now - at < SETTLE_S:
                break
            absent = take_absent(state, at)
            if absent:
                moves.append(absent)
            moves.append(take_turn(state, who=str(t.get("speaker") or ""),
                                   text=str(t.get("text") or ""),
                                   families=families.get(run, ()), at=at,
                                   turn_id=t.get("id"), run_id=run or None))
        state["cursor"] = int(t["id"])
    state["volunteer_runs"] = sorted(held)[-RUNS_KEPT:]
    absent = take_absent(state, now)
    if absent:
        moves.append(absent)
    return moves


def fold(store: Any, state: dict[str, Any], *, now: float, session: str,
         muted: bool = False, resting: bool = False,
         write: bool = True) -> list[dict[str, Any]]:
    """BRIEF 632: the live fold, off the loop: the new turns of `session`, the
    new 628 judgements, the mute and rest. Each move one ledger row; the state
    row saved when anything moved. Never raises."""
    moves: list[dict[str, Any]] = []
    try:
        cursor = int(state.get("cursor") or 0)
        if cursor <= 0:
            #: A first fold starts at the newest turn: a history is not "now".
            newest = store.query("turns", where={"session_id": session},
                                 order="id desc", limit=1)
            state["cursor"] = int((newest or [{}])[0].get("id") or 0)
            cursor = int(state["cursor"])
        turns = store.query("turns", where={"session_id": session, "id": {">": cursor}},
                            order="id asc", limit=TURN_PAGE)
        wanted = [t for t in turns or ()
                  if t.get("role") == "assistant"
                  or (t.get("role") == TURN_ROLE_HIS
                      and str(t.get("source") or "") in (*HIS_SOURCES, *VOLUNTEER_SOURCES))]
        if wanted:
            fams = _families_by_run(store) if any(
                t.get("role") == TURN_ROLE_HIS for t in wanted) else {}
            moves.extend(fold_rows(state, wanted, families=fams, now=now,
                                   first_runs=_first_runs(store)))
        elif turns:
            state["cursor"] = max(int(t.get("id") or 0) for t in turns)
        absent = take_absent(state, now)
        if absent:
            moves.append(absent)
        moves.extend(_fold_exchanges(store, state, now=now))
        quiet = take_quiet(state, now=now, muted=muted, resting=resting)
        if quiet:
            moves.append(quiet)
    except Exception:  # noqa: BLE001 - the level never costs a tick
        log.warning("engagement: the fold failed", exc_info=True)
    if write and moves:
        for row in moves:
            append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
        save(store, state)
        #: BRIEF 633 (3): the mood hears a lively run and a run of misses.
        feel(store, moves, now=now)
    return moves


def _first_runs(store: Any) -> list[str]:
    """BRIEF 774: the run of the newest check line (`FIRST_ROW_KEY`), or []."""
    try:
        got = store.get("state", FIRST_ROW_KEY)
    except Exception:  # noqa: BLE001 - an unread row names no check line
        return []
    row = got.get("json") if isinstance(got, Mapping) else None
    if isinstance(row, Mapping) and row.get("state") == FIRST_STATE and row.get("run_id"):
        return [str(row["run_id"])]
    return []


def _fold_exchanges(store: Any, state: dict[str, Any], *, now: float
                    ) -> list[dict[str, Any]]:
    """628's `mood.exchange` rows past their cursor, each refining its run."""
    found = store.query("ledger", where={"source": "mood", "event": "mood.exchange"},
                        order="id desc", limit=EXCHANGE_SCAN)
    cursor = int(state.get("exchange_cursor") or 0)
    rows = sorted((r for r in found or () if int(r.get("id") or 0) > cursor),
                  key=lambda r: int(r.get("id") or 0))
    if cursor <= 0 and rows:
        #: A first read starts past what is there.
        state["exchange_cursor"] = int(rows[-1].get("id") or 0)
        return []
    out: list[dict[str, Any]] = []
    for r in rows:
        body = r.get("json") if isinstance(r.get("json"), Mapping) else {}
        state["exchange_cursor"] = int(r.get("id") or 0)
        if body.get("outcome") != "appraised":
            continue
        made = refine(state, run_ids=[str(x) for x in body.get("run_ids") or ()],
                      landed=str(body.get("landed") or ""),
                      strength=int(body.get("strength") or 0), now=now)
        if made:
            out.append(made)
    return out


def describe(state: Mapping[str, Any] | None, now: float) -> dict[str, Any]:
    """For the console: the level, its trace, the factor on the bar, and the
    last thing that moved it."""
    state = state or {}
    who = state.get("current")
    level = level_of(state, now)
    return {"who": who, "level": round(level, 4), "trace": round(trace_of(state, now), 4),
            "bar_factor": round(bar_factor(level), 4), "raised": raised(level),
            "pending": bool(state.get("pending")), "last": state.get("last")}


__all__ = [
    "ACKNOWLEDGEMENTS", "BAR_CUT", "BASE_RISE", "EVENT", "HALF_LIFE_S", "MISS_SHARE",
    "RAISED_AT", "SPEND_SHARE", "STATE", "TRACE_HL_S", "bar_factor", "contentful",
    "describe", "fold", "fold_rows", "fresh", "is_command", "level_of", "load",
    "move_for", "raised", "refine", "rise", "save", "spend", "take_robot_line",
    "take_turn", "trace_of", "words_of", "zero",
    # BRIEF 633: the readers.
    "GAZE_CUT", "LIVELY_AT", "MOOD_UNIT_SHARE", "TALK_BRIEF", "TALK_CLAUSES", "TALK_LIVELY",
    "TALK_ORDINARY", "TALK_STATES", "aside_dwell_factor", "aside_period_factor", "feel",
    "heard", "mood_pushes", "talk_clause", "talk_state",
]
