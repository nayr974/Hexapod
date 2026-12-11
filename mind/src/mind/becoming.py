"""Becoming: the night's comprehension, and the pass that integrates it.

`docs/rules/mind-faculties.md` s4 (`becoming.py`). One model call turns the
day's record into the eight-field digest of s4.3; eleven integrators then read
that digest, each stamped as it lands so a brain that dies at 03:16 resumes
what is missing rather than skipping the day forever.

What this module is, and what it is not
---------------------------------------

RRRobot's `becoming.py` is both the comprehension *and* the fan-out: it
`subprocess.run`s eleven children with a 900 s cap each (`becoming.py:307-322`)
and stamps `integrated[name]` for each that returns 0. In the port the fan-out
is the pool (`mind/nightly.py`, task 18 Part A): each integrator is a peer
`Faculty` with its own timeout and explicit `deps`, which is D1's whole point
("an `after:` dependency that failed makes becoming write `skipped` and not run
at all ... The pool design needs an explicit 'dep failed' policy").

So this module holds:

* the corpus (s4.2), the prompt (s4.3) and the comprehension (s4.4);
* the `state.mind.becoming` row, the per-faculty stamps and the re-run guard;
* the three integrators that are becoming's own code rather than another
  engine's: `mood` (the day offset), `intents` (the durable reconcile, which
  delegates to `mind/intentions.py`) and `concepts` (taste's nightly decay
  and prune);
* `call_json`, the one place a faculty's model call goes through, so every
  nightly call carries the window's tier and priority and fails the same way.

The other integrators register themselves: `people`, `rituals`, `episodic`,
`intentions` (`self_intentions`). Four of the eleven -- `lived`, `interests`,
`goals`, `curiosity` -- have no engine in this slice; they are named in
`RUN_ORDER` and `LIVE_SYSTEMS` (both carried verbatim) and reported as gaps,
never silently dropped.

Extraction bug 1, fixed here and in every faculty
-------------------------------------------------

D2 and D3. "`--yesterday` is `now − 86400` at run time ... a coalesce catch-up
that fires after noon of the following day summarizes the wrong day", and
"`people.py run --from-digest` computes `seen_today` against `iso(now)`, so at
03:15 every visitor from the digested day is 'not seen today' and their
familiarity decays instead of growing". Every function in this package that
needs a day takes `target_date`; nothing calls `date.today()`. `REF_EPOCH`
below is the rules' noon anchor, computed *from the target date*, so the
whole-day arithmetic still cannot slip across midnight or DST
(`becoming.py:62-77`).
"""

from __future__ import annotations

import datetime as _dt
import logging
import pathlib
import re
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date as _date
from typing import Any

from . import agenda, common
from . import cited as _cited
from . import drives as drives_engine

#: TASK 324. A MODULE-LEVEL IMPORT IS SAFE IN THIS DIRECTION ONLY: `goals`
#: imports `agenda` and `cooling` at module level and `becoming` lazily inside
#: its own functions, exactly so this edge can exist -- the corpus section and
#: E1's offer both need the faculty's own constants, and spelling `mind.goals`
#: or `BRAIN_MIND_GOALS` here would be a second owner of two names.
from . import goals as goals_engine
from . import mood as mood_engine
from . import taste as taste_engine
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    as_float,
    as_int,
    clamp,
    epoch,
    iso,
    local_date,
    read_state,
    row_writer,
    save_guarded,
    slug,
    truncate,
    write_state,
)
from .digest import BECOMING_STATE, PROMPT_RULES, SCHEMA_KEYS, Digest
from .position import REPLY_INDENT, cap_of

log = logging.getLogger("mind.becoming")

WRITER = "mind.becoming"
STATE = BECOMING_STATE
LEDGER_SOURCE = "becoming"

# --------------------------------------------------------------- constants

#: s4.4, `becoming.py:1013`. Verbatim, all eleven, in order. The reason is the
#: rules' own: "lived FIRST (capture Ryan's stated plans before the reflective
#: passes); interests before goals (goals reads A2); rituals after
#: relationships (reads C1); episodic LAST so concepts can cluster today's
#: freshly-admitted moments; self_intentions LAST (mints from today's fresh
#: lived plans)" (order as of 2026-06-30).
RUN_ORDER = (
    "lived",
    "mood",
    "interests",
    "goals",
    "curiosity",
    "relationships",
    "rituals",
    "intents",
    "episodic",
    "concepts",
    "self_intentions",
)

#: s4.4, `becoming.py:1016`: "all eleven". GO-LIVE 2026-06-03; rituals promoted
#: 2026-06-21 ("Ryan: turn that on"); lived and self_intentions added
#: 2026-06-30. "Gate retained so a faculty can be dropped back to
#: shadow-print" -- which is what `shadow()` below is.
LIVE_SYSTEMS = frozenset(RUN_ORDER)

#: The integrators this slice has an engine for. The rest are named in
#: `RUN_ORDER` and reported as gaps: "a failed dependency means 'run with what
#: exists and record the gap'" (brief, Part A.2) applies to a dependency that
#: was never built exactly as it does to one that failed.
IMPLEMENTED = frozenset({
    "mood", "relationships", "rituals", "intents", "episodic", "concepts",
    "self_intentions",
})

#: The pool's faculty name for each `RUN_ORDER` entry. `mind/faculties.py`'s
#: ORDER table is the authority on the numbers; this is the authority on the
#: names, so a stamp written under the pool's name and a stamp written into
#: `integrated{}` are the same fact.
FACULTY_NAMES = {
    "mood": "mood_integrate",
    "relationships": "people",
    "intents": "intentions",
    "self_intentions": "self_intentions",
    "rituals": "rituals",
    "episodic": "episodic",
    "concepts": "concepts",
}

#: s4.1, `becoming.py:62-77`: "REF_EPOCH = local noon of the target date ...
#: Noon-anchored so the whole-day arithmetic can't slip across midnight/DST"
#: (2026-06-10).
REF_HOUR = 12

#: s4.2 caps. Yesterday's log as context only at 8,000 (`becoming.py:83-102`).
#: BRIEF 853: THE DAY ITSELF HAS NO CAP. The 200,000-character cap that was
#: here (raised from 3,500 on 2026-06-14) ended note day 12-05's log at turn
#: 53300, about 23:05Z, half the day: ~290k of its characters were the inner
#: life's own session. The day is read whole now, in as many parts as its size
#: needs (`PART_CHARS`, `plan_parts`), his conversation as its spine.
PREV_LOG_CAP = 8_000
#: BRIEF 853: the characters of day text one comprehension call is given
#: (~32,000 tokens at the ~3.8 characters a token 12-05's request measured).
#: A day over it is asked in parts by its own spans, as many as its size needs.
PART_CHARS = 120_000
#: BRIEF 853: the live session (his conversation) and the inner life's own.
#: The owners are `recount.LIVE_SESSION` and `selfhood.THINKING_SESSION`
#: (held equal by `tests/rules/test_853_*`); repeated here to keep the corpus
#: free of those imports.
LIVE_SESSION = "reachy"
THINKING_SESSION = "reachy-iv"
#: The inner life's kept line: one `mind.inner_life.mull` row (the brain's
#: `inner_life.MULL_EVENT`, ledger source `route`) with what the pass `left`
#: (a step, a finding, a question, a note) and its words in `detail`.
MULL_EVENT = "mind.inner_life.mull"
MULL_SOURCE = "route"
#: BRIEF 853 (3): the turn sources that are his words to it (the rule's own
#: population, CLAUDE.md "a population about Ryan's turns").
HIS_SOURCES = ("voice", "web")
#: The gate rows (`turn.gates`, ledger source `gateway`, `kind` `gate`) whose
#: addressing verdicts replay 843's rule for a day before 843.
GATE_SOURCE = "gateway"
#: How far a gate row's stamp may lie from its turn's (they are written in the
#: same decision; 12-06's are 2 to 25 ms apart).
GATE_MATCH_S = 1.5
#: s4.2 §2, `becoming.py:106-116`: "only TODAY's nudges, the last-N window
#: otherwise drags yesterday's events into today".
MOOD_NUDGES = 8
#: s4.2 §3b, `becoming.py:148-151`: "NOT today's attendance".
ROSTER_MAX = 6
#: BRIEF 826: how many rows the roster reads for the six it keeps.
ROSTER_READ_FACTOR = 4
#: s4.2 §4, `becoming.py:156-168`.
MUSIC_ROWS = 12
#: s4.2 §4b, `becoming.py:176-195`: "real grounded events, never invented".
PERSON_EVENT_ROWS = 800
NOTICED_TARGETS = 8
#: s4.2 §5, `becoming.py:200-206`.
THREAD_TITLES = 6
#: s4.2 §7, `becoming.py:223-229`: "a chronically-unmet need is a real felt
#: state worth a relational note".
CHRONIC_DAYS = 7
CHRONIC_FLOOR = 0.45


#: s4, "Model: `call_model_json(...timeout=90)` for comprehend and each
#: integration prompt" (`becoming.py:51-52,277`). Still the deadline for the
#: eight *integration* prompts, whose inputs are the digest and whose outputs
#: are 400 tokens. The comprehension no longer uses it: see
#: `comprehend_deadline_s` below and task 18 Part F.7, finding F3.
MODEL_TIMEOUT_S = 90.0
COMPREHEND_MAX_TOKENS = 1600
INTEGRATE_MAX_TOKENS = 400

# --- the digest fits its day (BRIEF 850) -------------------------------------
#
# Note day 2026-12-05 had no digest: Tier A stopped at `finish_reason: length`
# on its 1,600th output token (model_gateway row 2026-12-06T08:47:10.497Z,
# prompt 53,164 tokens) and the cut JSON did not parse. So:
#
#   * the output budget is SIZED FROM THE REQUEST: `COMPREHEND_MAX_TOKENS` is
#     its floor (every request up to `COMPREHEND_FREE_IN_TOKENS` is asked
#     exactly as before), it grows by `COMPREHEND_OUT_PER_IN_TOKEN` per input
#     token past that (bench/03's word arithmetic, `approx_tokens`), and stops
#     at `COMPREHEND_MAX_TOKENS_CAP`;
#   * a reply cut at that limit (`finish_reason == "length"` on a reply that
#     did not parse) is never parsed as a whole: the day is asked IN PARTS,
#     split at the day's own spans (a quiet gap of `SPAN_GAP_S` between two
#     lines), a part still cut is split again, up to `MAX_SPLIT_DEPTH`, and
#     the parts' digests are joined field by field (`join_digests`);
#   * a leg that still cannot finish says why in its outcome, which the job
#     row carries, and stays owed to the next night (`mind.nightly.owed_dates`).
COMPREHEND_MAX_TOKENS_CAP = 4096
COMPREHEND_FREE_IN_TOKENS = 16_000
COMPREHEND_OUT_PER_IN_TOKEN = 1 / 24
SPAN_GAP_S = 20 * 60.0
MAX_SPLIT_DEPTH = 4
#: Why a cut leg failed, at the head of its outcome's error.
CUT_PREFIX = "cut at the length limit"

# --- the comprehension's deadline, sized from its own corpus (F3) ----------
#
# The night of 2026-09-06 measured what 90 s means on this box: `becoming
# .comprehend` spent ~34 s on prefill and was still decoding the digest at
# ~10 tokens/s when the deadline passed, so the whole 90 s bought roughly 560
# of the 1,600 tokens the digest is allowed
# (`docs/results/18-mind-slice-2.md` F.3, F.10 finding F3). The corpus is not
# shrunk and the prompt is not touched -- the planning session's ruling of
# 2026-09-07 forbids both -- so what changes is the deadline: **a floor plus an
# allowance per input token plus an allowance per output token**, exactly the
# shape task 14 Part D.10 gave the history summariser after the same defect
# (`brain/context/history.py`, `summary_deadline_s`, defect D-D1).
#
# The two rates are that function's, cited rather than re-measured, because
# they are measurements of this box's Tier A and this call runs on the same
# tier:
#
#   * input 0.0006 s/token -- task 12's ~0.48 ms per uncached prefill token
#     with a 25 % margin (`SUMMARY_S_PER_INPUT_TOKEN`);
#   * output 0.13 s/token -- the 9.5-10.3 tok/s measured across four completed
#     summaries, and the ~10.0 tok/s vLLM reported through becoming's own
#     decode on the night (`SUMMARY_S_PER_OUTPUT_TOKEN`).
#
# The floor is the rules' own 90 s rather than the summariser's 30 s: it is the
# number s4 records, and keeping it as the floor means the deadline can only
# ever be *longer* than the rule, never shorter.
#
# Each is a knob: `BRAIN_BECOMING_DEADLINE_FLOOR_S`,
# `BRAIN_BECOMING_S_PER_INPUT_TOKEN`, `BRAIN_BECOMING_S_PER_OUTPUT_TOKEN`.
COMPREHEND_FLOOR_S = MODEL_TIMEOUT_S
COMPREHEND_S_PER_INPUT_TOKEN = 0.0006
COMPREHEND_S_PER_OUTPUT_TOKEN = 0.13

#: The margin the faculty's own wall cap keeps over the call's deadline. The
#: cap is a *kill* (`FACULTY_TIMEOUT_S`, 900 s) and the deadline is a give-up:
#: if the deadline could reach the cap, a slow night would be recorded as a
#: killed faculty instead of a failed call, and the outcome record -- the whole
#: point of F2 -- would never be written. So the sized deadline is clamped to
#: `FACULTY_TIMEOUT_S - COMPREHEND_CAP_MARGIN_S`, and a test asserts it.
COMPREHEND_CAP_MARGIN_S = 120.0

#: bench/03's convention, the same ratio `brain/context/blocks.py` budgets by
#: (`WORDS_PER_TOKEN = 0.75`): tokens ~ words / 0.75. Repeated rather than
#: imported because `mind` depends on no part of `brain`.
WORDS_PER_TOKEN = 0.75

#: The knobs' names, in one place so the test and the docstring agree.
DEADLINE_ENV = (
    ("BRAIN_BECOMING_DEADLINE_FLOOR_S", "floor"),
    ("BRAIN_BECOMING_S_PER_INPUT_TOKEN", "per_input_token"),
    ("BRAIN_BECOMING_S_PER_OUTPUT_TOKEN", "per_output_token"),
)

#: s4.4, `becoming.py:307-322`: the per-child cap, which the pool makes the
#: per-faculty timeout. "launchd won't start a second copy while one is still
#: running, so an infinite hang would block EVERY future nightly run".
FACULTY_TIMEOUT_S = 900.0

#: s4.5, mood: the model's own range for the day offset. mood clamps to
#: `DAY_OFFSET_V_RANGE`/`DAY_OFFSET_A_RANGE` on the way in (`mood.py:1084-1103`),
#: which is why the prompt's range and the engine's are allowed to differ.
DAY_OFFSET_V_PROMPT = (-0.2, 0.12)
DAY_OFFSET_A_PROMPT = (-0.22, 0.12)

#: `prompts/`: the persona files becoming's voice reads. They are placeholders
#: until Ryan's own land (`prompts/README.md`, and the brief's "Ryan's parts"),
#: and a digest written against a placeholder says so rather than pretending.
PERSONA_FILES = ("SOUL.md", "IDENTITY.md")
PERSONA_MARKER = "<!-- PLACEHOLDER:"

#: BRIEF 952 (a): the digest is written as CLAIMS, each `{text, cites}` (a
#: person `{name, note, cites}`), plus its own `overheard` section, every
#: field bounded (`cited.DIGEST_SCHEMA`); code checks every cite
#: (`cited.check`) and the digest keeps s4.3's plain fields beside them.
DIGEST_SCHEMA: dict[str, Any] = _cited.DIGEST_SCHEMA
#: BRIEF 952: the comprehend call's and the join call's cap, from the bounds
#: (942r), reckoned on the indented reply.
COMPREHEND_CAP = cap_of(DIGEST_SCHEMA, indent=REPLY_INDENT)
#: BRIEF 952r (1): the second read's cap, from its schema's bounds (942r).
SECOND_READ_CAP = cap_of(_cited.READ_SCHEMA, indent=REPLY_INDENT)


# ------------------------------------------------------------------- dates


def ref_epoch(target_date: _date, *, tz: str = DEFAULT_TZ) -> float:
    """s4.1: local noon of the target date. The anchor every filter uses."""
    from zoneinfo import ZoneInfo

    return _dt.datetime(
        target_date.year, target_date.month, target_date.day, REF_HOUR,
        tzinfo=ZoneInfo(tz),
    ).timestamp()


def day_bounds(target_date: _date, *, tz: str = DEFAULT_TZ) -> tuple[float, float]:
    """`[midnight, next midnight)` of the target date, local."""
    from zoneinfo import ZoneInfo

    zone = ZoneInfo(tz)
    start = _dt.datetime(target_date.year, target_date.month, target_date.day, tzinfo=zone)
    return start.timestamp(), (start + _dt.timedelta(days=1)).timestamp()


def on_day(value: Any, target_date: _date, *, tz: str = DEFAULT_TZ) -> bool:
    """Is this timestamp (epoch or ISO) on the target *local* date?"""
    at = epoch(value)
    return at is not None and local_date(at, tz) == target_date.isoformat()


# ------------------------------------------------------------ model calls


def approx_tokens(text: str) -> int:
    """Tokens by word budget, bench/03's convention. No tokenizer, no call.

    The same arithmetic the summariser sizes its deadline with
    (`brain/context/history.approx_region_tokens`), so a prompt budgeted here
    and one budgeted there mean the same thing. The real count comes back on
    the gateway's `usage`, which is where the model gets checked.
    """
    return int(round(len(str(text or "").split()) / WORDS_PER_TOKEN))


def sized_deadline_s(
    messages: Sequence[Mapping[str, Any]] | str,
    max_tokens: int,
    *,
    floor: float,
    cap_s: float = FACULTY_TIMEOUT_S - COMPREHEND_CAP_MARGIN_S,
    per_input_token: float = COMPREHEND_S_PER_INPUT_TOKEN,
    per_output_token: float = COMPREHEND_S_PER_OUTPUT_TOKEN,
) -> float:
    """F.8.7's formula, for any nightly call: floor + input + output.

    Task 20 Part D.1. F3 sized the comprehension's deadline from its corpus and
    left the eight integration prompts on the rules' flat constant. This is the
    same arithmetic with the floor as a parameter, so each call keeps the rules'
    own number as its FLOOR and can only ever get longer, never shorter -- which
    is the property that made F3 safe to apply without re-deriving a rule.

    The two rates are not re-measured here. They are task 12's and task 14 D.10's
    measurements of this box's Tier A, and every one of these calls runs on that
    same tier, so the rates transfer and the inputs do not.

    The clamp matters as much as the sum. The faculty's wall cap is a KILL and
    the deadline is a give-up; if a sized deadline could reach the cap, a slow
    night would be recorded as a killed faculty rather than a failed call, and
    the outcome record -- the whole point of F2 -- would never be written.
    """
    text = messages if isinstance(messages, str) else "\n".join(
        str(m.get("content") or "") for m in messages)
    sized = (max(0.0, float(floor))
             + approx_tokens(text) * max(0.0, float(per_input_token))
             + max(0, int(max_tokens)) * max(0.0, float(per_output_token)))
    return round(min(sized, float(cap_s)), 1)


def comprehend_deadline_s(
    messages: Sequence[Mapping[str, Any]] | str,
    max_tokens: int = COMPREHEND_MAX_TOKENS,
    *,
    floor: float | None = None,
    per_input_token: float | None = None,
    per_output_token: float | None = None,
    cap_s: float = FACULTY_TIMEOUT_S - COMPREHEND_CAP_MARGIN_S,
) -> float:
    """The comprehension's deadline, sized from the corpus it is sending.

    Finding F3, and the ruling on it: "size becoming's deadline from its input
    the way the summariser's is". `floor + input_tokens x per_input_token +
    max_tokens x per_output_token`, clamped to `cap_s` so the faculty's own
    900 s wall cap is never the thing that ends the call.

    On the night that produced the finding this returns ~90 + 42 + 208 s for a
    corpus of ~70,000 tokens against the 1,600-token digest -- against a 90 s
    constant that bought about 560 of those tokens. Every term is a knob
    (`DEADLINE_ENV`) and every default is a measurement (see the constants).
    """
    import os

    values = {"floor": floor, "per_input_token": per_input_token,
              "per_output_token": per_output_token}
    defaults = {"floor": COMPREHEND_FLOOR_S,
                "per_input_token": COMPREHEND_S_PER_INPUT_TOKEN,
                "per_output_token": COMPREHEND_S_PER_OUTPUT_TOKEN}
    for env_name, key in DEADLINE_ENV:
        if values[key] is None:
            raw = os.environ.get(env_name)
            try:
                values[key] = float(raw) if raw not in (None, "") else defaults[key]
            except (TypeError, ValueError):
                log.warning("becoming: %s=%r is not a number; using %s",
                            env_name, raw, defaults[key])
                values[key] = defaults[key]
    text = messages if isinstance(messages, str) else "\n".join(
        str(m.get("content") or "") for m in messages)
    sized = (max(0.0, float(values["floor"] or 0.0))
             + approx_tokens(text) * max(0.0, float(values["per_input_token"] or 0.0))
             + max(0, int(max_tokens)) * max(0.0, float(values["per_output_token"] or 0.0)))
    return round(min(sized, float(cap_s)), 1)


#: TASK 232: the exception names that mean THE ENGINE WAS NOT THERE, as opposed
#: to a model that answered and answered badly. Matched by name, the way
#: `GatewayHeld` already is, because `mind/pyproject.toml` declares
#: `dependencies = []` -- mind can import neither `brain` nor `httpx`, so the
#: classes themselves are not importable here and an `isinstance` is not
#: available. The set is closed and a name outside it falls through to the
#: ordinary error path, which is the safe direction: an unrecognised failure
#: is stamped `error` and keeps today's behaviour rather than silently
#: becoming a retry.
#:
#: `ConnectError` is the one the record carries: `nightly:becoming@2026-10-17`
#: died on it in 0.546 s at the boot catch-up of 2026-10-18T21:19:33Z, 4.6 min
#: into the engine's weight load (results 223 section 7.2). The others are the
#: same condition by another transport: `TierUnavailable` is the brain's own
#: word for it (CLAUDE.md, "tier a dropped the connection"), and the two
#: builtins are what a bare socket raises when nothing is listening.
UNREACHABLE_EXC = frozenset({
    "ConnectError", "ConnectTimeout", "ConnectionRefusedError",
    "ConnectionError", "TierUnavailable",
})

#: Carried on the `why` so the stamp can tell the two apart without a second
#: channel. Read only by `nightly.unreachable_why`; a faculty's outcome shows
#: it verbatim, which is what a reader of `/health.nightly` wants to see.
UNREACHABLE_PREFIX = "engine unreachable: "


def call_json(
    ctx: Any,
    messages: Sequence[Mapping[str, Any]],
    schema: Mapping[str, Any],
    *,
    schema_name: str = "response",
    deadline_s: float = MODEL_TIMEOUT_S,
    max_tokens: int | None = None,
    consumer: str = "becoming",
    stream: bool = False,
    detail: dict[str, Any] | None = None,
    about: str = "",
    wait_held: bool = False,
) -> tuple[dict[str, Any] | None, str]:
    """One nightly model call. Returns `(payload, why)`; never raises.

    `why` is "" on success and the reason otherwise, and the reason is what a
    faculty puts in its outcome: "no gateway", "held", or the error. The tier
    and the priority are the pool's, not this call's -- a faculty cannot
    promote itself out of the yield rule (`mind/nightly.py`, `_serve`).

    `stream=True` asks for the **streamed** JSON path (F3). It is the same
    request with the same schema; what it buys is the first delta, which is
    where the gateway flags a call past its prefill -- and a call past its
    prefill that asked for the exemption is not aborted when the robot starts
    speaking (task 18 Part E, `EXEMPT_PAST_PREFILL`). On a non-streaming
    `complete_json` there is no such moment: F.3 watched the night's own
    90 s call report `past_prefill: false` at `age_s 87.7` after 50 s of
    decode. A gateway handle without `stream_json` (an older brain, a test's
    stub) falls back to `complete_json` rather than failing the night.

    BRIEF 553: `detail`, when given, is filled on a failure with what the
    error says of the reply: `error` (the class name, through the pool's
    pipe too), `finish_reason` and `reply_chars` (a `BadJson`'s; else None)
    and `parse` -- True when the model answered and its reply did not parse
    or was not an object, which is the one failure a caller may retry with
    the error named.

    BRIEF 555: EVERY FAILED CALL IS ONE WARNING, written here so no caller
    has to: the consumer (and `about`, a caller's own words for what was
    asked, such as a page and the call's number), the error's kind, the
    reply's length and its finish reason. WARNING because a spawned nightly
    child has no handler but logging's last resort (WARNING and above, to
    the unit's stderr, which is `brain.log`): at INFO a failure there left no
    trace. On a success, `detail` gets the call's `finish_reason`, carried
    back over the pool's pipe beside the reply.

    BRIEF 561: A HOLD IS NOT A FAILED CALL. It is the gateway giving his
    turn the model (6.1's yield rule), so it writes no WARNING (a DEBUG line;
    a pass that loops over many items writes one INFO line with its count).
    `wait_held=True` makes a held call WAIT for the hold to lift, one
    sleeping wait on the gateway's own signal (`wait_free`), and then ask
    again, for as long as the window is open; no counter caps it. BRIEF 562:
    EVERY nightly call passes it, the single-call legs as well as the ones
    that loop (`through_holds` is the wait; a census pins every caller).
    `detail` counts the holds (`held`) and the seconds waited (`waited_s`),
    which a caller with its own wall leaves out of it.
    A hold the window outlasts (or a gateway with no signal) returns "held".
    """
    gateway = getattr(ctx, "gateway", None)
    if gateway is None:
        return None, "no gateway: mechanical only"
    method = getattr(gateway, "stream_json", None) if stream else None
    reply, failure, held = through_holds(
        ctx, lambda: (method or gateway.complete_json)(
            list(messages),
            dict(schema),
            schema_name=schema_name,
            max_tokens=max_tokens,
            deadline_s=deadline_s,
            consumer=consumer,
        ), wait_held=wait_held, consumer=consumer, about=about, detail=detail)
    if held:
        return None, "held"
    if failure is not None:
        exc = failure
        name = type(exc).__name__
        if name in UNREACHABLE_EXC:
            #: TASK 232. THE ENGINE WAS NOT THERE, which is not the same outcome as
            #: a model that answered badly, and the night must not spend its one
            #: dated shot on it. Prefixed rather than given its own return value so
            #: every existing caller keeps the `(payload, why)` contract and shows
            #: the reason in its outcome exactly as before; `nightly.unreachable_why`
            #: is the one reader of the prefix.
            why = f"{UNREACHABLE_PREFIX}{name}: {exc}"
        else:
            why = f"{name}: {exc}"
        kind = str(getattr(exc, "kind", "") or name)
        failed: dict[str, Any] = {
            "error": kind, "finish_reason": getattr(exc, "finish_reason", None),
            "reply_chars": getattr(exc, "reply_chars", None), "parse": kind == "BadJson"}
        raw = getattr(exc, "raw", None)
        if failed["reply_chars"] is None and isinstance(raw, str):
            failed["reply_chars"] = len(raw)
        if detail is not None:
            detail.update(failed)
        _log_failed(consumer, about, why, failed)
        return None, why
    if not isinstance(reply, Mapping):
        failed = {"error": "not an object", "finish_reason": getattr(reply, "finish_reason", None),
                  "reply_chars": None, "parse": True}
        if detail is not None:
            detail.update(failed)
        why = "reply was not an object"
        _log_failed(consumer, about, why, failed)
        return None, why
    if detail is not None:
        detail["finish_reason"] = getattr(reply, "finish_reason", None)
    return dict(reply), ""


def through_holds(
    ctx: Any,
    ask: Callable[[], Any],
    *,
    wait_held: bool = False,
    consumer: str = "",
    about: str = "",
    detail: dict[str, Any] | None = None,
) -> tuple[Any, Exception | None, bool]:
    """BRIEF 562: THE ONE WAIT every nightly model call takes a hold through.

    `ask()` is one call on the leg's gateway handle. `(reply, failure, held)`:
    the reply; or the exception that was not a hold; or `held` True when a
    hold outlasted the window (or the gateway gives no signal to wait on, or
    the caller did not ask to wait). A hold (`GatewayHeld`, the gateway
    giving his turn the model) is never a failure: with `wait_held` it is
    ONE sleeping wait on the gateway's own signal (`wait_free`), bounded by
    the window's end, and then the call again; no counter caps it, the
    window's end does. `detail` counts the holds (`held`) and the seconds
    waited (`waited_s`). A hold writes a DEBUG line here; the pool writes the
    leg's one INFO line with the count (561). `call_json` and
    `briefing.call_text` are the two callers, and a census
    (`tests/rules/test_562_*`) pins that nothing else names `GatewayHeld`.
    Never raises."""
    holds, waited = 0, 0.0
    while True:
        try:
            return ask(), None, False
        except Exception as exc:  # noqa: BLE001 - a held call is not a failure
            if type(exc).__name__ != "GatewayHeld":
                return None, exc, False
        holds += 1
        if detail is not None:
            detail["held"] = holds
        log.debug("becoming: the %s call was held%s", consumer,
                  f" ({about})" if about else "")
        free, slept = wait_free(ctx) if wait_held else (False, 0.0)
        waited += slept
        if detail is not None:
            detail["waited_s"] = round(waited, 3)
        if free:
            continue
        if detail is not None:
            detail.update({"error": "GatewayHeld", "finish_reason": None,
                           "reply_chars": None, "parse": False})
        return None, None, True


def wait_free(ctx: Any) -> tuple[bool, float]:
    """BRIEF 561: ONE sleeping wait for the gateway's hold to lift.

    `(free, seconds waited)`. The gateway's own signal (`SpeechHold.on_release`)
    is waited on by the pool's parent (`GatewayProxy.wait_free`), bounded by
    the window's end: False is a window that ended first, or a gateway with no
    such signal, and the caller then yields. Never raises."""
    wait = getattr(getattr(ctx, "gateway", None), "wait_free", None)
    if wait is None:
        return False, 0.0
    t0 = time.monotonic()
    try:
        free = bool(wait())
    except Exception:  # noqa: BLE001 - a broken wait is a yield, not a crash
        log.warning("becoming: the wait for the gateway's hold failed", exc_info=True)
        free = False
    return free, time.monotonic() - t0


def _log_failed(consumer: str, about: str, why: str, failed: Mapping[str, Any]) -> None:
    """BRIEF 555: the one line a failed nightly call writes (`call_json`)."""
    log.warning("becoming: the %s call failed%s: %s; error %s, reply %s chars, "
                "finish_reason %s", consumer, f" ({about})" if about else "", why,
                failed.get("error"), failed.get("reply_chars"), failed.get("finish_reason"))


# ---------------------------------------------------------------- persona


def persona_note(prompts_dir: pathlib.Path | None = None) -> str:
    """"" when the persona files are real, a sentence when they are placeholders.

    The brief: "If a faculty needs the persona files ... it runs against the
    placeholder and says so." This is the saying-so, and it rides the digest
    into the results.

    `prompts_dir` is the directory to read the persona files from; the default
    is the repository's own `prompts/` (`_repo_prompts()`), which is what every
    caller in the brain uses. A test that needs a known answer -- placeholders,
    or real files -- passes a directory it wrote itself rather than patching
    this module, so the reading stays a reading and not a stub.
    """
    root = pathlib.Path(prompts_dir) if prompts_dir else _repo_prompts()
    if root is None:
        return "persona files not found; the voice ran without them"
    placeholders = []
    for name in PERSONA_FILES:
        path = root / name
        try:
            head = path.read_text(encoding="utf-8")[:400]
        except OSError:
            placeholders.append(f"{name} (missing)")
            continue
        if PERSONA_MARKER in head:
            placeholders.append(name)
    if not placeholders:
        return ""
    return "persona placeholder: " + ", ".join(placeholders) + " are not Ryan's files"


def _repo_prompts() -> pathlib.Path | None:
    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "prompts"
        if candidate.is_dir():
            return candidate
    return None


# ----------------------------------------------------------------- corpus


def gather_corpus(
    store: StoreLike, target_date: _date, *, tz: str = DEFAULT_TZ
) -> dict[str, Any]:
    """s4.2's seven sections, in order, each fail-soft.

    Fail-soft is the rule and not an accident: `becoming.py:80-232` wraps each
    section, "the off-by-one that recorded an empty new day" is what the
    anchor is for, and a section that cannot be read costs its own lines and
    nothing else.

    BRIEF 422: ONE DAY, THE NOTE'S. Every leg below that selects rows by day
    selects them by `daynotes.note_day_bounds` (04:00 to 04:00 local), so the
    corpus the digest comprehends is the day the note describes; the calendar
    `on_day` is called from none of them (asserted by an AST arm over this
    table and every function its legs reach).
    """
    sections: dict[str, Any] = {}
    for name, reader in (
        ("log", _corpus_log),
        ("mood", _corpus_mood),
        ("present", _corpus_present),
        ("roster", _corpus_roster),
        ("music", _corpus_music),
        ("actions", _corpus_actions),
        ("story", _corpus_story),
        ("goals", _corpus_goals),
        ("needs", _corpus_needs),
    ):
        try:
            sections[name] = reader(store, target_date, tz)
        except Exception:  # noqa: BLE001 - each section is fail-soft
            log.warning("becoming: corpus section %s failed", name, exc_info=True)
            sections[name] = None
    return sections


def _turns_for(store: StoreLike, target_date: _date, tz: str) -> list[dict[str, Any]]:
    """The robot's day's turns, oldest first (BRIEF 422: `note_day_bounds`, the
    calendar fallback is gone)."""
    from . import daynotes

    start, end = daynotes.note_day_bounds(target_date, tz)
    #: BRIEF 853: the note day's rows by their stamp, every one of them (the
    #: 4,000 newest rows were read before, and a day read late lost its
    #: start); an hour's margin each side, the bounds applied by epoch below.
    try:
        rows = store.query("turns", where={"ts": {">=": iso(start - 3600.0),
                                                  "<": iso(end + 3600.0)}},
                           order="id")
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        at = epoch(row.get("ts"))
        if at is None or at < start or at >= end:
            continue
        #: BRIEF 687: a line he talked past is in the merged row; the day's
        #: record carries it once.
        if common.is_superseded(row):
            continue
        out.append(row)
    return out


def speech_mark(row: Mapping[str, Any]) -> str:
    """Task 20 Part A: what became of this reply's audio, as a corpus mark.

    Migration 0009 puts `speech_outcome`, `spoken_ms` and `chunks` on every
    assistant turn. The corpus renders three of the four outcomes and leaves
    the fourth unmarked, because the mark exists to answer one question a model
    reading a day cannot otherwise ask: *was this reply actually heard?*

    A spoken reply is unmarked -- the ordinary case carries no annotation, so
    the marks that do appear stand out. `null` is also unmarked: it means the
    turn never reached the voice gateway (a web turn, a user or system row),
    which is not a fact about audio at all and must not read as one.

    Why this matters, and it is not hypothetical. Task 18's first digest read
    2026-09-06 as Ryan repeating himself and confusing identities. It was the
    robot's own replies looping, and most of them were cancelled before anyone
    heard them (`docs/results/18-mind-slice-2.md` F.8.3). Without these marks
    the corpus shows a day of the robot saying the same thing twelve times;
    with them it shows a day of the robot being cut off twelve times, which is
    a different day.
    """
    outcome = row.get("speech_outcome")
    if outcome in (None, "", "spoken"):
        return ""
    if outcome == "cancelled":
        return " [not spoken: cancelled before any audio]"
    if outcome == "silent":
        return " [not spoken: no audio]"
    if outcome == "cut":
        ms = row.get("spoken_ms")
        if isinstance(ms, int) and ms > 0:
            return f" [cut off: only {ms / 1000:.1f}s of this was heard]"
        return " [cut off: little or none of this was heard]"
    return ""  # an outcome this build does not know: say nothing rather than guess


def _render_turns(rows: Sequence[Mapping[str, Any]], tz: str, cap: int,
                  overheard: frozenset[int] = frozenset()) -> str:
    return "\n".join(line for _, line in _turn_lines(rows, tz, cap, overheard))


#: BRIEF 853 (3): the marks that keep what was not said to it, and what it did
#: not say, from reading as the conversation.
OVERHEARD_MARK = "(overheard in the room, not said to it)"
CANNED_MARK = "(its fixed fault line, not its words to him)"
#: The engine's fixed lines (`brain/context/canned.py`, `CANNED_LINES`):
#: repeated because mind imports no part of brain; held equal by test 853.
CANNED_LINES = frozenset({
    "Sorry, I lost that. Could you say it again?",
    "My thinking is offline for a few minutes, so I can't answer yet.",
    "[glanced at him; my thinking was offline]",
})


def is_canned(text: Any) -> bool:
    """A turn's text is one of the engine's fixed lines (whitespace folded)."""
    return isinstance(text, str) and " ".join(text.split()) in CANNED_LINES


def turn_line(row: Mapping[str, Any], tz: str, *, overheard: bool = False,
              token: str = "", who: str = "") -> str:
    """BRIEF 853 (3): one turn as the corpus renders it. A line the room said
    that was not to it (`source` overheard, or a line 843's rule refuses) is
    marked overheard and never his words to it; a canned fault line or an
    engine-down ack is marked as the fixed line it is, not its talk to him.
    "" for a row with no words. BRIEF 952: `token` (`t123`) leads the line it
    is cited by, and `who` is the speaker as resolved (`speaker_name`); the
    time is the row's, local, once. A canned line carries no token: it is
    not its talk, so nothing rests on it."""
    at = epoch(row.get("ts"))
    stamp = _dt.datetime.fromtimestamp(at, _tz(tz)).strftime("%H:%M") if at else "--:--"
    who = who or str(row.get("speaker") or row.get("role") or "?")
    text = " ".join(str(row.get("text") or "").split())
    if not text:
        return ""
    if row.get("role") == "assistant" and is_canned(text):
        return f"{stamp} {CANNED_MARK}"
    lead = f"[{token}] " if token else ""
    if row.get("role") == "user" and (overheard or row.get("source") == "overheard"):
        return f"{lead}{stamp} {OVERHEARD_MARK} {who}: {text}"
    return f"{lead}{stamp} {who}: {text}{speech_mark(row)}"


def _turn_lines(rows: Sequence[Mapping[str, Any]], tz: str, cap: int | None = None,
                overheard: frozenset[int] = frozenset(),
                names: Mapping[int, str] | None = None) -> list[tuple[float | None, str]]:
    """BRIEF 850: the day's log as `(epoch, line)` pairs, cut at `cap` exactly
    where the joined text is (`_render_turns` is their join). BRIEF 853: the
    day itself is read with no cap (None); `overheard` holds the ids of turns
    843's rule refuses, rendered as overheard. BRIEF 952: `names` (`{turn id:
    who}`) given, each line carries its row's token and its resolved speaker;
    the context-only lines (yesterday) are rendered without, so never cited."""
    out: list[tuple[float | None, str]] = []
    used = 0
    for row in rows:
        at = epoch(row.get("ts"))
        rid = row.get("id")
        line = (turn_line(row, tz, overheard=rid in overheard,
                          token=f"{_cited.TURN_TOKEN}{rid}", who=names.get(rid, ""))
                if names is not None and rid is not None
                else turn_line(row, tz, overheard=rid in overheard))
        if not line:
            continue
        if cap is None:
            out.append((at, line))
            continue
        room = cap - used - (1 if out else 0)
        if room <= 0:
            break
        out.append((at, line[:room]))
        used += len(line[:room]) + (1 if len(out) > 1 else 0)
        if len(line) > room:
            break
    return out


def _tz(tz: str) -> Any:
    from zoneinfo import ZoneInfo

    return ZoneInfo(tz)


def _corpus_log(store: StoreLike, target_date: _date, tz: str) -> dict[str, Any]:
    """s4.2 §1: today's record whole, yesterday's as context only.

    RRRobot read `memory/<date>.md`. The port reads the day's `turns` rows:
    the store replaces `sessions.db` and the daily log both, and the digest
    fences the log carried (`<!-- digest:start/end -->`, stripped in memory so
    the model does not skip the grounded block as markup) have no analogue --
    the grounded block is the query, not a comment in a file.
    """
    rows = _turns_for(store, target_date, tz)
    #: BRIEF 853 (2): HIS CONVERSATION IS THE SPINE. The live session's turns,
    #: whole; the inner life's session is read as what it kept (`_thought_lines`),
    #: and any other session likewise by what it kept (its ledger rows, which
    #: the corpus's other sections read), never as its transcript.
    today = [r for r in rows if _session(r) == LIVE_SESSION]
    others: dict[str, int] = {}
    for row in rows:
        if _session(row) != LIVE_SESSION:
            others[_session(row)] = others.get(_session(row), 0) + 1
    yesterday = [r for r in _turns_for(store, target_date - _dt.timedelta(days=1), tz)
                 if _session(r) == LIVE_SESSION]
    refused = refused_by_843(today, _gate_rows(store, target_date, tz),
                             **_rule_inputs(store, target_date, tz))
    #: BRIEF 952: every line the day is told from carries its row's token, and
    #: the token what the row is: whose, addressed or overheard, local time.
    names, cite_rows = turn_rows(store, today, tz, refused)
    lines = _turn_lines(today, tz, None, refused, names=names)
    thoughts = _thought_lines(store, target_date, tz, cite_rows=cite_rows)
    his = [r for r in today if r.get("role") == "user" and r.get("source") in HIS_SOURCES]
    return {
        "rows": cite_rows,
        "overheard_tokens": sorted(t for t, r in cite_rows.items()
                                   if r["kind"] == _cited.KIND_OVERHEARD),
        "today": "\n".join(line for _, line in lines),
        "yesterday": _render_turns(yesterday, tz, PREV_LOG_CAP),
        "turns": len(today),
        #: BRIEF 850: the same text, line by line with each line's time, what
        #: a digest asked in parts splits by the day's own spans.
        "lines": lines,
        #: BRIEF 853: what the inner life kept, its own section (and part).
        "thoughts": "\n".join(line for _, line in thoughts),
        "thought_lines": thoughts,
        #: His words to it that day, and those 843's rule reads as overheard.
        "his_turns": len(his) - len(refused),
        "refused_843": len(refused),
        "overheard": sum(1 for r in today if r.get("source") == "overheard"),
        "other_sessions": others,
    }


def _session(row: Mapping[str, Any]) -> str:
    return str(row.get("session_id") or LIVE_SESSION)


def turn_kind(row: Mapping[str, Any], who: str, overheard: bool) -> str:
    """BRIEF 952: what a turn is to the day. A user line the room said that
    was not to it is overheard; one said to it is HIS only when it was typed
    (`web`) or its speaker resolves to him, else someone else's."""
    if row.get("role") == "assistant":
        return _cited.KIND_MINE
    if overheard or row.get("source") == "overheard":
        return _cited.KIND_OVERHEARD
    if row.get("source") == "web" or slug(who) == slug(common.HIS_NAME):
        return _cited.KIND_HIS
    return _cited.KIND_SAID


def turn_rows(store: StoreLike, rows: Sequence[Mapping[str, Any]], tz: str,
              refused: frozenset[int] = frozenset()
              ) -> tuple[dict[int, str], dict[str, dict[str, Any]]]:
    """BRIEF 952: `({turn id: who}, {token: row_info})` for the day's turns:
    the speaker resolved once (`speaker_name`; its replies are `me`), the
    time rendered once, local, from the row. A canned line has no token."""
    labels = person_labels(store)
    zone = _tz(tz)
    names: dict[int, str] = {}
    info: dict[str, dict[str, Any]] = {}
    for row in rows:
        rid = row.get("id")
        text = " ".join(str(row.get("text") or "").split())
        if rid is None or not text:
            continue
        who = ("me" if row.get("role") == "assistant"
               else speaker_name(store, row, labels))
        names[int(rid)] = who
        if row.get("role") == "assistant" and is_canned(text):
            continue
        at = epoch(row.get("ts"))
        info[f"{_cited.TURN_TOKEN}{rid}"] = _cited.row_info(
            kind=turn_kind(row, who, rid in refused), who=who,
            at=_dt.datetime.fromtimestamp(at, zone).strftime("%Y-%m-%d %H:%M") if at else "",
            text=text, table="turns", row_id=int(rid))
    return names, info


def _thought_lines(store: StoreLike, target_date: _date, tz: str, *,
                   cite_rows: dict[str, dict[str, Any]] | None = None
                   ) -> list[tuple[float | None, str]]:
    """BRIEF 853 (2): the inner life's day as what it KEPT: one line per mull
    row that left something (a step, a finding, a question, a note), with what
    it was about. Its full transcript (`reachy-iv`, ~290k characters on 12-05)
    is never the day's log. BRIEF 952: `cite_rows` given, each line leads with its
    ledger row's token (`m45`) and the row is put there."""
    from . import daynotes

    start, end = daynotes.note_day_bounds(target_date, tz)
    try:
        rows = store.query("ledger", where={"source": MULL_SOURCE,
                                            "ts": {">=": iso(start - 3600.0),
                                                   "<": iso(end + 3600.0)}}, order="id")
    except Exception:  # noqa: BLE001 - a section is fail-soft
        return []
    zone = _tz(tz)
    out: list[tuple[float | None, str]] = []
    for row in rows:
        data = _row_json(row)
        if data.get("event") != MULL_EVENT:
            continue
        at = epoch(data.get("at") or data.get("ts") or row.get("ts"))
        if at is None or at < start or at >= end:
            continue
        left = str(data.get("left") or "")
        words = " ".join(str(data.get("detail") or "").split())
        if not words or left in ("", "nothing"):
            continue
        about = str(data.get("about") or "")
        stamp = _dt.datetime.fromtimestamp(at, zone).strftime("%H:%M")
        lead = ""
        if cite_rows is not None and row.get("id") is not None:
            token = f"{_cited.MULL_TOKEN}{row['id']}"
            lead = f"[{token}] "
            cite_rows[token] = _cited.row_info(
                kind=_cited.KIND_THOUGHT, who="me (thinking)",
                at=_dt.datetime.fromtimestamp(at, zone).strftime("%Y-%m-%d %H:%M"),
                text=words, table="ledger", row_id=int(row["id"]))
        out.append((at, f"{lead}{stamp} thought ({left}{', ' + about if about else ''}): "
                        f"{words}"))
    return out


def _row_json(row: Mapping[str, Any]) -> Mapping[str, Any]:
    """A ledger row's `json`, decoded (the store decodes it; a double may not)."""
    value = row.get("json")
    if isinstance(value, str):
        import json

        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, Mapping) else {}


def _gate_rows(store: StoreLike, target_date: _date, tz: str) -> list[dict[str, Any]]:
    """The day's voice gate rows (`turn.gates`, `kind` `gate`), oldest first."""
    from . import daynotes

    start, end = daynotes.note_day_bounds(target_date, tz)
    try:
        rows = store.query("ledger", where={"source": GATE_SOURCE,
                                            "ts": {">=": iso(start - 60.0),
                                                   "<": iso(end + 60.0)}}, order="id")
    except Exception:  # noqa: BLE001 - no gate rows is no replay, never a lost day
        return []
    out = []
    for row in rows:
        data = _row_json(row)
        if data.get("kind") == "gate":
            out.append({"at": epoch(row.get("ts")), **dict(data)})
    return out


def refused_by_843(turns: Sequence[Mapping[str, Any]],
                   gates: Sequence[Mapping[str, Any]], *,
                   ends: Mapping[str, float] | None = None, ended: Sequence[float] = (),
                   known: Iterable[str] = (), lexicon: Any = None,
                   doubt_lines: float | None = None) -> frozenset[int]:
    """BRIEFS 853 (3) AND 858: the ids of his turns that the LANDED rule
    (843 as 843b and 843c left it) reads as overheard, on a day whose gate
    rows predate it. 853 replayed 843's own rule here (a line after a cut
    reply or after his one answer refused), which 843b removed; this is
    `mind.overheard.refused`, the landed rule replayed from the rows (845's
    line ends, the known names, the floor's reading for the doubt), held to
    brain's `addressing` by test 858. A turn whose gate row carries
    `renewal` was gated by 843 or after it and is never replayed. PURE."""
    from . import overheard

    if not gates:
        return frozenset()
    return overheard.refused(
        turns, gates, ends=ends, ended=ended, known=frozenset(known), lexicon=lexicon,
        canned=is_canned,
        doubt_lines=overheard.DOUBT_LINES if doubt_lines is None else doubt_lines)


#: BRIEF 858: the console's doubt level (`brain.social.doubt.DOUBT_LINES_KNOB`).
DOUBT_LINES_KNOB = "hearing.doubt_lines"
#: The ledger event the conversation-end edges are read from (`own_line`).
ENDED_EVENT = "mind.inner_life.armed"
ENDED_SOURCE = "route"


def _rule_inputs(store: StoreLike, target_date: _date, tz: str) -> dict[str, Any]:
    """BRIEF 858: what the landed rule reads besides the gate rows, for one
    note day: 845's line ends, the conversation-end edges, who it knows,
    the subject lexicon and the doubt level. Each fail-soft: an unread
    input is an empty one (`mind.overheard` says what each absence means)."""
    from . import daynotes, overheard, subject
    from . import people as _people

    start, end = daynotes.note_day_bounds(target_date, tz)
    span = {"ts": {">=": iso(start - 60.0), "<": iso(end + 60.0)}}
    out: dict[str, Any] = {}
    try:
        rows = store.query("ledger", where={"source": GATE_SOURCE, **span}, order="id")
        out["ends"] = overheard.line_ends(
            {"ts": r.get("ts"), "json": _row_json(r)} for r in rows)
    except Exception:  # noqa: BLE001 - no audio rows: each line ends at its row's sum
        out["ends"] = {}
    try:
        rows = store.query("ledger", where={"source": ENDED_SOURCE, **span}, order="id")
        edges = []
        for r in rows:
            data = _row_json(r)
            if (data.get("event") == ENDED_EVENT
                    and data.get("trigger") == "conversation_ended"):
                at = epoch(data.get("at")) or epoch(r.get("ts"))
                if at is not None:
                    edges.append(at)
        out["ended"] = sorted(edges)
    except Exception:  # noqa: BLE001
        out["ended"] = []
    try:
        out["known"] = overheard.known_from(
            labelled=_people.named_person_rows(store),
            people=read_state(store, _people.STATE))
    except Exception:  # noqa: BLE001 - nobody known: no name is evidence
        out["known"] = frozenset()
    out["lexicon"] = subject.lexicon(store)
    try:
        row = store.get("knobs", DOUBT_LINES_KNOB)
        value = row.get("value") if isinstance(row, Mapping) else None
        out["doubt_lines"] = (None if value is None else
                              min(12.0, max(float(overheard.DOUBT_LINES_MIN), float(value))))
    except Exception:  # noqa: BLE001 - the default level
        out["doubt_lines"] = None
    return out


def _addressing(gate: Mapping[str, Any] | None) -> Mapping[str, Any]:
    detail = (gate or {}).get("detail")
    value = detail.get("addressing") if isinstance(detail, Mapping) else None
    return value if isinstance(value, Mapping) else {}


def _corpus_mood(store: StoreLike, target_date: _date, tz: str) -> dict[str, Any]:
    """s4.2 §2: the last 8 nudges *dated the target day* that carry a reason.

    BRIEF 422: the target day is the robot's (`daynotes.in_note_day`)."""
    from . import daynotes

    state = read_state(store, "mind.mood") or {}
    nudges = []
    for row in state.get("recent_nudges") or []:
        if not isinstance(row, Mapping) or not row.get("reason"):
            continue
        if not daynotes.in_note_day(row.get("at"), target_date, tz):
            continue
        nudges.append({
            "at": row.get("at"),
            "reason": truncate(row.get("reason"), 160),
            "source": row.get("source"),
        })
    return {"nudges": nudges[-MOOD_NUDGES:], "line": str(state.get("line") or "")}


def _corpus_present(store: StoreLike, target_date: _date, tz: str) -> dict[str, Any]:
    """s4.2 §3a: who was actually around, grounded, never inferred.

    "identity_last_seen is the reliable signal (the cron presence-log alone is
    sparse)": the port's identity signal is `entities` rows of kind `person`
    whose `last_seen` falls on the target date, and the sparse one is the
    perception ledger's `names`. The union is what the digest may name; an
    empty union is the explicit "no one detected" line, not silence.

    BRIEF 422: the entities and the perception tail by the robot's day
    (`daynotes.in_note_day`). BRIEF 431: `seen_live_on` takes the robot's
    day too, off the record's sighting stamps; `seen_days` (calendar dates)
    is not read for it.
    """
    from . import daynotes
    from . import people as _people

    names: list[str] = []
    labels: dict[str, str] = {}
    try:
        #: BRIEF 824: every named row and every row seen from the day on, not
        #: the 200 oldest person rows (1,375 on gx10-1 12-05).
        for row in _people.named_person_rows(store):
            labels.setdefault(slug(row.get("label")), str(row.get("label")).strip())
        for row in _people.person_rows_seen_from(store, target_date, tz=tz):
            if daynotes.in_note_day(row.get("last_seen"), target_date, tz):
                label = str(row.get("label") or row.get("key") or "").strip()
                if label and label not in names:
                    names.append(label)
    except Exception:  # noqa: BLE001
        pass
    for row in _perception_rows(store, target_date, tz):
        for name in row.get("names") or ():
            text = str(name).strip()
            if text and text not in names:
                names.append(text)
    #: BRIEF 392: THE LIVE SIGHTINGS. `entities.last_seen` is overwritten by
    #: every sighting, so a person seen after local midnight and before this
    #: pass read as "not around" on the day that ended (11-06: `around: []`,
    #: Ryan seen hundreds of times); the perception tail above is the newest
    #: 800 rows and does not reach back a day. `mind.people`'s `seen_days` is
    #: written from `person.enter` as it happens.
    try:
        from . import people as _people

        state = _people.load(store)
        for key in sorted(_people.seen_live_on(state, target_date, tz=tz)):
            record = (state.get("people") or {}).get(key) or {}
            label = labels.get(key) or str(record.get("display") or key).strip()
            if label and slug(label) not in {slug(n) for n in names}:
                names.append(label)
    except Exception:  # noqa: BLE001 - a reading never costs the digest
        pass
    return {"names": sorted(names), "detected": bool(names)}


def _perception_rows(
    store: StoreLike, target_date: _date, tz: str, *, limit: int = PERSON_EVENT_ROWS,
) -> list[dict[str, Any]]:
    """The perception tail's payloads on the robot's day (BRIEF 422:
    `daynotes.in_note_day`; the calendar fallback is gone)."""
    from . import daynotes

    try:
        rows = store.query(
            "ledger", where={"source": "perception"}, order="id desc", limit=limit
        )
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        when = payload.get("ts") or payload.get("at") or row.get("ts")
        if not daynotes.in_note_day(when, target_date, tz):
            continue
        out.append(dict(payload))
    return out


def _corpus_roster(store: StoreLike, target_date: _date, tz: str) -> list[dict[str, Any]]:
    """s4.2 §3b: the six most recently seen, with their last-seen date. Background."""
    del target_date
    try:
        #: BRIEF 826: a retired row (merged, or an unnamed stranger the
        #: nightly expired) is nobody on the roster, so the read is wider than
        #: the six it keeps and the retired are skipped before the cut.
        rows = store.query("entities", where={"kind": "person"},
                           order="last_seen desc", limit=ROSTER_MAX * ROSTER_READ_FACTOR)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        if (str(row.get("merged_into") or "").strip()
                or str(row.get("retired_reason") or "").strip()):
            continue
        if len(out) >= ROSTER_MAX:
            break
        at = epoch(row.get("last_seen"))
        out.append({
            "name": str(row.get("label") or row.get("key") or ""),
            "last_seen": local_date(at, tz) if at else None,
        })
    return out


def _corpus_music(store: StoreLike, target_date: _date, tz: str) -> list[dict[str, Any]]:
    """s4.2 §4: the last twelve tracks of the day, `title — artist`.

    The scrobbler's row is `{at, artist, title, album}` (`music-scrobble.py:
    68-69`) and s20 records the bug the daily digest carries: it "filters
    `music_log.jsonl` rows on `ts`, but the scrobbler writes `at`", so its
    music row is always empty. This reader accepts either key, which is that
    bug fixed on becoming's side of it; Part D owns the digest row itself.

    BRIEF 422: the robot's day (`daynotes.in_note_day`), as the note's Music.
    """
    from . import daynotes

    try:
        rows = store.query("ledger", order="id desc", limit=400)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping) or payload.get("event") != "scrobble":
            continue
        when = payload.get("at") or payload.get("ts") or row.get("ts")
        if not daynotes.in_note_day(when, target_date, tz):
            continue
        out.append({
            "title": str(payload.get("title") or ""),
            "artist": str(payload.get("artist") or ""),
        })
        if len(out) >= MUSIC_ROWS:
            break
    out.reverse()
    return out


def _corpus_actions(store: StoreLike, target_date: _date, tz: str) -> dict[str, Any]:
    """s4.2 §4b: counts per action and up to eight noticed targets.

    "real grounded events, never invented. Feeds episodic beats."
    """
    counts: dict[str, int] = {}
    targets: list[str] = []
    for payload in _perception_rows(store, target_date, tz):
        action = str(payload.get("action") or "").strip()
        if not action:
            continue
        counts[action] = counts.get(action, 0) + 1
        target = str(payload.get("target") or payload.get("object") or "").strip()
        if target and target not in targets and len(targets) < NOTICED_TARGETS:
            targets.append(target)
    return {"counts": counts, "noticed": targets}


def _corpus_story(store: StoreLike, target_date: _date, tz: str) -> dict[str, Any]:
    """s4.2 §5: episodic `lately` plus up to six live thread titles. Background."""
    del target_date, tz
    state = read_state(store, "mind.episodic") or {}
    threads = []
    for thread in (state.get("threads") or {}).values():
        if not isinstance(thread, Mapping):
            continue
        if thread.get("status") in ("open", "developing"):
            threads.append(str(thread.get("title") or ""))
    return {"lately": str(state.get("lately") or ""), "threads": threads[:THREAD_TITLES]}


def _corpus_goals(store: StoreLike, target_date: _date, tz: str) -> dict[str, Any]:
    """s4.2 §6: the active and paused goals, "to RECOGNISE goal-connected events".

    **TASK 324: THE GAP CLAUSE IS GONE AND THIS READS THE REAL LIST.** It said
    "no goals engine in this slice (rules s12)" on every night since task 18,
    and it was true: `faculties.py` reserved ORDER 46 and nothing registered
    there. `mind/goals.py` now does, so the absence of a row is an ABSENCE
    again -- a night before the faculty's first pass, or its knob off -- and
    not a standing declaration about the stack.

    THE GAP IS STILL WRITTEN FOR AN ABSENT ROW, and it says which of the two it
    is, because "no goals yet" and "no engine" are different facts and a bare
    empty list is the zero-that-means-absent.
    """
    del target_date, tz
    state = read_state(store, goals_engine.STATE)
    if not isinstance(state, Mapping):
        gap = ("no goals row yet" if goals_engine.enabled() else
               f"the goals faculty is off ({goals_engine.ENABLED_ENV})")
        return {"goals": [], "gap": gap}
    goals = [
        str(g.get("title") or "")
        for g in (state.get("goals") or [])
        if isinstance(g, Mapping) and g.get("status") in ("active", "paused")
    ]
    return {"goals": goals, "gap": ""}


def _corpus_needs(store: StoreLike, target_date: _date, tz: str) -> list[str]:
    """s4.2 §7: chronic drive levels at or above 0.45, by lane name."""
    del tz
    now = ref_epoch(target_date)
    rows = drives_engine.read_history(store, now, days=CHRONIC_DAYS)
    levels = drives_engine.chronic(rows, now, days=CHRONIC_DAYS)
    out = []
    for drive, level in levels.items():
        if level >= CHRONIC_FLOOR:
            lane = drives_engine.LANE_OF_DRIVE.get(drive, drive)
            out.append(f"{lane.title()} {level:.2f}")
    return sorted(out)


def corpus_is_empty(sections: Mapping[str, Any]) -> bool:
    """s4.2: "If the corpus is empty the run prints 'thin day' and exits 0"."""
    log_section = sections.get("log") or {}
    if isinstance(log_section, Mapping) and (log_section.get("today")
                                             or log_section.get("thoughts")):
        return False
    for name in ("music", "needs"):
        if sections.get(name):
            return False
    present = sections.get("present") or {}
    if isinstance(present, Mapping) and present.get("names"):
        return False
    mood = sections.get("mood") or {}
    if isinstance(mood, Mapping) and mood.get("nudges"):
        return False
    actions = sections.get("actions") or {}
    return not (isinstance(actions, Mapping) and actions.get("counts"))


# ----------------------------------------------------------------- prompt


def render_corpus(sections: Mapping[str, Any], target_date: _date) -> str:
    """The corpus as the model sees it: s4.2's sections, labelled, in order."""
    out = [f"# The record of {target_date.isoformat()}", ""]
    log_section = sections.get("log") or {}
    #: BRIEF 952 (b): what the room said that was not to it is its own block,
    #: never among the lines said to it; the day's counts say how much of it
    #: was his to it.
    heard = set(log_section.get("overheard_tokens") or ())
    said, room = [], []
    for line in str(log_section.get("today") or "").split("\n"):
        lead = _cited.tokens_in(line[:14])[:1]
        (room if lead and lead[0] in heard and line.startswith(f"[{lead[0]}]")
         else said).append(line)
    if heard:
        his_said = sum(1 for r in (log_section.get("rows") or {}).values()
                       if r.get("kind") == _cited.KIND_HIS)
        out += [f"(He said {his_said} lines to it today; "
                f"{len(heard)} lines of talk in the room were overheard, not said to it.)",
                ""]
    #: BRIEF 952r (5): who a claim is about is the writer's own answer, its
    #: `about` field: him, me, a person these rows name as a speaker, or
    #: nobody.
    shown = _cited.tokens_in(str(log_section.get("today") or "")
                             + "\n" + str(log_section.get("thoughts") or ""))
    rows = log_section.get("rows") or {}
    people = [common.HIS_NAME]
    unknown = False
    for tok in shown:
        who = str((rows.get(tok) or {}).get("who") or "")
        unknown = unknown or slug(who) == slug(UNATTRIBUTED)
        if who and slug(who) not in {slug(p) for p in people} | {"me", "me thinking",
                                                                 slug(UNATTRIBUTED)}:
            people.append(who)
    choices = [f"{_cited.ABOUT_HIM} ({common.HIS_NAME})", _cited.ABOUT_ME, *people[1:],
               *([f"{UNATTRIBUTED} (a speaker not known, never him)"] if unknown else []),
               _cited.ABOUT_NOBODY]
    out += ["## People in these rows (for `about`)", "", ", ".join(choices), ""]
    out += ["## Today, whole", "", "\n".join(said).strip() or "(no exchanges)", ""]
    if room:
        out += ["## Overheard in the room (not said to it; never his words to it)", "",
                "\n".join(room), ""]
    if log_section.get("thoughts"):
        #: BRIEF 853 (2): the inner life's day, as what it kept.
        out += ["## What it thought today (its inner life's kept lines, said to no one)", "",
                str(log_section["thoughts"]), ""]
    if log_section.get("yesterday"):
        out += ["## Yesterday (context only, not today's events)", "",
                str(log_section["yesterday"]), ""]
    mood = sections.get("mood") or {}
    if mood.get("nudges") or mood.get("line"):
        out.append("## How the day felt")
        for nudge in mood.get("nudges") or ():
            out.append(f"- {nudge.get('reason')}")
        if mood.get("line"):
            out.append(f"- now: {mood['line']}")
        out.append("")
    present = sections.get("present") or {}
    out += ["## Who was actually here today", ""]
    out.append(", ".join(present.get("names") or ()) if present.get("detected")
               else "no one detected")
    out.append("")
    roster = sections.get("roster") or ()
    if roster:
        out += ["## Roster (background, NOT today's attendance)", ""]
        out += [f"- {r.get('name')} (last seen {r.get('last_seen')})" for r in roster]
        out.append("")
    music = sections.get("music") or ()
    if music:
        out += ["## Music played", ""]
        out += [f"- {m.get('title')} — {m.get('artist')}" for m in music]
        out.append("")
    actions = sections.get("actions") or {}
    if actions.get("counts"):
        out += ["## What was seen (grounded perception, never invented)", ""]
        out += [f"- {k}: {v}" for k, v in sorted(actions["counts"].items())]
        if actions.get("noticed"):
            out.append("- noticed: " + ", ".join(actions["noticed"]))
        out.append("")
    story = sections.get("story") or {}
    if story.get("lately") or story.get("threads"):
        out += ["## The story so far (background)", ""]
        if story.get("lately"):
            out.append(f"- lately: {story['lately']}")
        out += [f"- thread: {t}" for t in story.get("threads") or ()]
        out.append("")
    goals = sections.get("goals") or {}
    if goals.get("goals"):
        out += ["## Working toward", ""]
        out += [f"- {g}" for g in goals["goals"]]
        out.append("")
    needs = sections.get("needs") or ()
    if needs:
        out += ["## Standing needs", "", ", ".join(needs), ""]
    return "\n".join(out)


def comprehend_messages(sections: Mapping[str, Any], target_date: _date,
                        persona: str = "", *, part: str = "") -> list[dict[str, str]]:
    """s4.3's prompt: the eight keys, and the six rules that shape them.

    BRIEF 850: `part`, when given, names the stretch of the day this call is
    about (`sections` then carry only that stretch's log): the other parts
    are asked separately and joined, so this one writes only what it holds."""
    system = [
        "You are the robot, writing down what today was. Answer with bare JSON",
        f"carrying exactly these keys: {', '.join(SCHEMA_KEYS)}.",
        "",
        *(f"- {rule}" for rule in PROMPT_RULES),
        #: BRIEF 952: cites, and what was overheard kept apart.
        *(f"- {rule}" for rule in _cited.CITE_RULES),
    ]
    if part:
        system += ["", f"This is one part of the day, {part}. The other parts are written "
                   "separately and joined to this one, so write only what this part holds, "
                   "briefly."]
    if persona:
        system += ["", f"({persona}: write plainly, in no assumed voice.)"]
    return [
        {"role": "system", "content": "\n".join(system)},
        {"role": "user", "content": render_corpus(sections, target_date)},
    ]


# ------------------------------------------------------------------ state


def load_row(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, STATE)
    return dict(row) if isinstance(row, Mapping) else {}


def agenda_items(store: StoreLike, *, now: float,
                 tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """TASK 137 E1: last night's digest `intentions`, as agenda items.

    **WHY THAT FIELD AND NOT ANOTHER: it is the only one of the eight nothing
    reads.** `digest.py:115-119` declares `intentions` -- "bearing on what is being
    worked toward" -- as `consumed_by ("goals",)`, and THERE IS NO GOALS MODULE in
    this stack: `faculties.py:85` reserves the slot (`"goals": 46`) and no faculty
    is ever registered under it, so the only reference to the field outside this
    package is a test asserting its `consumed_by` tuple. Checked by following the
    reads rather than by grepping one file, which is how a writer-with-no-reader
    hides (CLAUDE.md's rule, read from the other side: this is a WRITER that has
    had no reader since the field was declared). The agenda is its first consumer.

    Every other digest field already has a route to the gate: `questions` and
    `events` become curiosity rows in `curiosity.integrate` (and so rung-2
    candidates), `people` feeds people/episodic/rituals, the rest mood and
    interests. Offering those here would be one want arriving twice, so this
    offers only the orphan -- and if a goals faculty is ever built, this function
    is where the overlap would have to be settled.

    **TASK 324 SETTLES IT, AND THIS FUNCTION IS WHERE ITS OWN DOCSTRING SAID IT
    WOULD BE.** `mind/goals.py` is registered at ORDER 46 and CONSUMES
    `intentions` -- they are the four fields its one model call reads -- so the
    field is no longer an orphan and this offer STOPS. It stops on the
    REGISTRATION and not on the module existing: a goals faculty withheld by
    `BRAIN_MIND_GOALS=0` consumes nothing, and the pre-324 robot is the one
    where this offer is still the field's only reader.

    THE OFFER IS NOT MERGED INTO GOALS'. Goals offers ONE item, the focus goal,
    gated on a bright mood and a three-day cooldown; the digest's intentions
    were offered one item per line with no gate. They are different wants about
    the same field, and the brief's ruling is that the faculty that reads the
    field owns what reaches the agenda from it.

    THE DAY IS THE DIGEST ROW'S OWN. `load_row` carries the date the digest
    describes; this never asks the clock what day it is, because a digest for
    another date is not today's agenda (s4.4's own re-run guard turns on exactly
    that comparison).
    """
    if goals_engine.registered():
        return []
    row = load_row(store)
    digest = Digest.from_payload(row)
    if not digest.date or digest.date != local_date(now, tz):
        #: Last night's digest is TODAY's to raise, and nothing older is: the
        #: shelf life would expire it within the day anyway, and reading a stale
        #: digest as current is how a faculty raises last week's intentions.
        return []
    out: list[agenda.Item] = []
    for line in digest.intentions:
        subject = slug(line)[:agenda.SUBJECT_CHARS]
        if not subject:
            continue
        out.append(agenda.Item(
            #: A SLUG OF THE LINE, which is the digest's own words about the
            #: robot's own direction -- not Ryan's -- and truncated to the id
            #: bound so the item is joinable back to the digest without carrying
            #: the sentence. The sentence stays in the digest row.
            subject=subject,
            origin="becoming",
            target=None,
            best_moment=agenda.MOMENT_ATTENTIVE,
            why="becoming",
        ))
    return out


def save_digest(store: StoreLike, digest: Digest, *, integrated: Mapping[str, Any] | None = None,
                gaps: Mapping[str, Any] | None = None) -> bool:
    """s4.4: "`{date, generated_at, digest}` written before integration".

    "no round-trip through state/becoming.json" is why the in-memory digest is
    also handed to the integrators; the row is written first so a crash
    between the write and the first integrator leaves a resumable night.
    """
    return write_state(store, STATE, digest.to_state(integrated=integrated, gaps=gaps),
                       writer=WRITER)


def stamp_integrated(store: StoreLike, name: str, now: float) -> dict[str, Any]:
    """s4.4's stamp: `integrated[name] = iso()`, under the row.

    Its reason is the one incident the rules record whole: "2026-06-11 a daemon
    restart at 03:16 killed the pass right after mood, and the date-only guard
    then skipped the day forever; five faculties never consumed the digest."
    """
    row = load_row(store)
    integrated = dict(row.get("integrated") or {})
    integrated[name] = iso(now)
    row["integrated"] = integrated
    write_state(store, STATE, row, writer=WRITER)
    return integrated


def record_gap(store: StoreLike, name: str, why: str) -> None:
    """D1: "run with what exists and record the gap"."""
    row = load_row(store)
    gaps = dict(row.get("gaps") or {})
    gaps[name] = truncate(why, 200)
    row["gaps"] = gaps
    write_state(store, STATE, row, writer=WRITER)


def shadow(name: str, live: Sequence[str] | None = None) -> bool:
    """s4.4's shadow rule: a faculty not in `LIVE_SYSTEMS` applies nothing."""
    return name not in (set(live) if live is not None else LIVE_SYSTEMS)


def resume_plan(store: StoreLike, target_date: _date, *,
                wanted: Sequence[str] | None = None) -> dict[str, Any]:
    """s4.4's re-run guard, as corrected. Never raises.

    The rule verbatim: "if becoming.json `date == target date`: if all wanted
    LIVE faculties are stamped, skip (exit 0); else if the saved digest is a
    non-empty dict, re-run only the missing faculties from the saved digest
    without re-comprehending; else exit 1."

    The correction is D4's. In RRRobot the guard "only works on a same-date
    rerun ... the next night targets a new date and comprehends fresh;
    yesterday's unstamped faculties are never resumed". Here the comparison is
    against the *target date the scheduler passed*, and the pool's stamps are
    per (faculty, target date) (`mind/nightly.stamp_name`), so a window armed
    for the 7th resumes the 7th whatever night it runs on.
    """
    names = list(wanted if wanted is not None else sorted(LIVE_SYSTEMS & IMPLEMENTED))
    row = load_row(store)
    saved_date = str(row.get("date") or "")
    integrated = dict(row.get("integrated") or {})
    missing = [n for n in names if n not in integrated]
    if saved_date != target_date.isoformat():
        return {"action": "comprehend", "why": "no digest for this target date",
                "missing": names}
    saved = row.get("digest")
    if not missing:
        return {"action": "skip", "why": "every wanted faculty is stamped", "missing": []}
    if isinstance(saved, Mapping) and any(saved.get(k) for k in SCHEMA_KEYS):
        return {"action": "resume", "why": "the saved digest is non-empty",
                "missing": missing}
    return {"action": "fail", "why": "same date, faculties missing, no saved digest",
            "missing": missing}


def ledger(store: StoreLike, event: str, payload: Mapping[str, Any]) -> None:
    append_ledger(store, LEDGER_SOURCE, {"event": event, **dict(payload)}, writer=WRITER)


# ------------------------------------------------------------- the faculty


def nightly(store: StoreLike, digest: Any, target_date: _date) -> dict[str, Any]:
    """The comprehension. Writes `state.mind.becoming` and publishes the digest.

    Publishing is the mutation of `ctx.data`: `mind/nightly.py`'s child sends
    `digest.data` back to the parent, which adopts it as the context every
    later faculty is handed. That is how eleven children stop being children.
    """
    now = ref_epoch(target_date)
    plan = resume_plan(store, target_date)
    persona = persona_note()
    if plan["action"] == "skip":
        return {"ok": True, "action": "skip", "why": plan["why"], "date": target_date.isoformat()}
    if plan["action"] == "resume":
        saved = Digest.from_payload(load_row(store), date=target_date.isoformat())
        _publish(digest, saved)
        return {"ok": True, "action": "resume", "why": plan["why"],
                "missing": plan["missing"], "date": target_date.isoformat()}

    sections = gather_corpus(store, target_date)
    if corpus_is_empty(sections):
        ledger(store, "thin_day", {"date": target_date.isoformat()})
        return {"ok": True, "action": "thin day", "why": "the corpus is empty",
                "date": target_date.isoformat()}

    # BRIEF 850: the whole day first, its output budget sized from the
    # request; a reply cut at that budget is asked again in parts.
    payload, why, asked = comprehend(digest, sections, target_date, persona)
    deadline = asked["deadline_s"]
    if payload is None:
        # s4.4: "Comprehension failure: no digest written, exit 1, nothing
        # integrated." The pool reads `ok: False` and every dependant records
        # the gap rather than skipping the night (D1).
        ledger(store, "comprehend_failed", {"date": target_date.isoformat(), "why": why,
                                            "deadline_s": deadline, **_asked_fields(asked)})
        return {"ok": False, "action": "comprehend", "error": why,
                "deadline_s": deadline, "date": target_date.isoformat(),
                **_asked_fields(asked)}

    built = Digest.coerce(payload, date=target_date.isoformat(), generated_at=now,
                          persona=persona)
    gaps = dict.fromkeys(sorted(set(RUN_ORDER) - IMPLEMENTED), "no engine in this slice")
    #: **TASK 324: GOALS IS BUILT, SO ITS GENERIC GAP IS A FALSE CLAIM.**
    #: `IMPLEMENTED` is the set of integrators becoming runs AS ITS OWN
    #: CHILDREN, and `goals` is not one -- it is a PEER at ORDER 46, exactly as
    #: `curiosity` is a peer at 48 -- so `RUN_ORDER - IMPLEMENTED` still names
    #: it and the generic "no engine in this slice" would still be written. It
    #: is not true any more. The corpus section is the authority on what is
    #: missing: a reason when the row is absent or the knob is off, and NO GAP
    #: AT ALL when the row is there, because then nothing was done without it.
    #: `goals` is deliberately NOT added to `IMPLEMENTED`: `resume_plan` reads
    #: `LIVE_SYSTEMS & IMPLEMENTED` as the faculties whose stamps must be in
    #: becoming's own `integrated{}`, and the pool stamps a peer separately, so
    #: adding it would make every night resume on a stamp nothing writes.
    goals = sections.get("goals") or {}
    if isinstance(goals, Mapping):
        gap = str(goals.get("gap") or "")
        if gap:
            gaps["goals"] = gap  # the specific reason beats the generic one
        else:
            gaps.pop("goals", None)
    save_digest(store, built, integrated={}, gaps=gaps)
    ledger(store, "digest", {
        "date": target_date.isoformat(),
        "fields": {k: _size(built.get(k)) for k in SCHEMA_KEYS},
        "persona": persona,
        "turns": (sections.get("log") or {}).get("turns"),
        #: BRIEF 853: his words to it in the record, and the lines 843's rule
        #: reads as overheard on a day before it.
        "his_turns": (sections.get("log") or {}).get("his_turns"),
        "refused_843": (sections.get("log") or {}).get("refused_843"),
        **_asked_fields(asked),
    })
    _publish(digest, built)
    return {
        "ok": True,
        "action": "comprehend",
        "date": target_date.isoformat(),
        "deadline_s": deadline,
        "persona": persona,
        "fields": {k: _size(built.get(k)) for k in SCHEMA_KEYS},
        "gaps": gaps,
        **_asked_fields(asked),
    }


# ------------------------------------------- the digest fits its day (850)


def comprehend_max_tokens(messages: Sequence[Mapping[str, Any]] | str) -> int:
    """BRIEF 850: the comprehension's output budget, SIZED FROM THE REQUEST.

    `COMPREHEND_MAX_TOKENS` (the rules' 1,600) is the floor, so a day of up
    to `COMPREHEND_FREE_IN_TOKENS` input is asked exactly as before; a longer
    one gets `COMPREHEND_OUT_PER_IN_TOKEN` more per input token past that
    (`approx_tokens`, the deadline's own arithmetic), up to
    `COMPREHEND_MAX_TOKENS_CAP` (12-05's ~53,000-token request: ~3,100).
    The deadline is then sized from this budget (`comprehend_deadline_s`),
    so a longer answer is also given the time to be written."""
    text = messages if isinstance(messages, str) else "\n".join(
        str(m.get("content") or "") for m in messages)
    past = max(0, approx_tokens(text) - COMPREHEND_FREE_IN_TOKENS)
    grown = COMPREHEND_MAX_TOKENS + past * COMPREHEND_OUT_PER_IN_TOKEN
    return int(min(COMPREHEND_MAX_TOKENS_CAP, max(COMPREHEND_MAX_TOKENS, round(grown))))


def is_cut(detail: Mapping[str, Any]) -> bool:
    """BRIEF 850: a reply the length limit cut, as `call_json`'s `detail`
    says it: the model answered, the reply did not parse, and the engine's
    `finish_reason` is `length`. Any other failure is not a cut."""
    return bool(detail.get("parse")) and detail.get("finish_reason") == "length"


def day_spans(lines: Sequence[tuple[float | None, str]], *,
              gap_s: float = SPAN_GAP_S) -> list[int]:
    """BRIEF 850: where the day's own spans begin, as indexes into `lines`
    (never 0): a line that follows the one before it by `gap_s` or more
    starts a new span. A line with no time joins the span it is in."""
    starts: list[int] = []
    last: float | None = None
    for i, (at, _line) in enumerate(lines):
        if at is None:
            continue
        if last is not None and i > 0 and at - last >= gap_s:
            starts.append(i)
        last = at
    return starts


def split_part(lines: Sequence[tuple[float | None, str]], *,
               gap_s: float = SPAN_GAP_S) -> tuple[list, list] | None:
    """BRIEF 850: one part of the day in two, at the span boundary nearest
    the middle of its text; a part that is one span is cut at the line
    nearest its middle. None for a part of one line, which cannot split."""
    if len(lines) < 2:
        return None
    sizes = [len(line) + 1 for _, line in lines]
    half = sum(sizes) / 2.0
    before = [0]
    for size in sizes:
        before.append(before[-1] + size)
    cuts = day_spans(lines, gap_s=gap_s) or list(range(1, len(lines)))
    cut = min(cuts, key=lambda i: (abs(before[i] - half), i))
    return list(lines[:cut]), list(lines[cut:])


def part_label(lines: Sequence[tuple[float | None, str]], tz: str = DEFAULT_TZ) -> str:
    """`from HH:MM to HH:MM`, the part's first and last line's local times."""
    times = [at for at, _ in lines if at is not None]
    if not times:
        return f"{len(lines)} lines"
    zone = _tz(tz)

    def hhmm(at: float) -> str:
        return _dt.datetime.fromtimestamp(at, zone).strftime("%H:%M")

    return f"from {hhmm(times[0])} to {hhmm(times[-1])}"


def _part_sections(sections: Mapping[str, Any], kind: str,
                   lines: Sequence[tuple[float | None, str]], *, first: bool) -> dict[str, Any]:
    """The corpus narrowed to one part. `day` is the corpus whole; `talk`
    carries one stretch of his conversation (yesterday's context in the
    day's first stretch only); `thought` one stretch of what the inner life
    kept. Every other section is whole in every part."""
    if kind == PART_DAY:
        return dict(sections)
    log_section = dict(sections.get("log") or {})
    text = "\n".join(line for _, line in lines)
    if kind == PART_THOUGHT:
        log_section["today"] = ("(this part is what it thought; his conversation is "
                                "written in its own parts)")
        log_section["thoughts"] = text
        log_section["yesterday"] = ""
    else:
        log_section["today"] = text
        log_section["thoughts"] = ""
        if not first:
            log_section["yesterday"] = ""
    return {**dict(sections), "log": log_section}


#: BRIEF 853: what a part of the day holds.
PART_DAY = "day"
PART_TALK = "talk"
PART_THOUGHT = "thought"


def _chars(lines: Sequence[tuple[float | None, str]]) -> int:
    return sum(len(line) + 1 for _, line in lines)


def plan_chunks(lines: Sequence[tuple[float | None, str]], *,
                limit: int = PART_CHARS) -> list[list[tuple[float | None, str]]]:
    """BRIEF 853 (1): `lines` in as many stretches as their size needs, each
    within `limit` characters where a line allows, split at the day's own
    spans (`split_part`). The number of parts follows the day's size."""
    if not lines:
        return []
    if _chars(lines) <= limit:
        return [list(lines)]
    halves = split_part(lines)
    if halves is None:
        return [list(lines)]
    return plan_chunks(halves[0], limit=limit) + plan_chunks(halves[1], limit=limit)


def plan_parts(sections: Mapping[str, Any], *,
               limit: int = PART_CHARS) -> list[tuple[str, list]]:
    """BRIEF 853: the parts the day is asked in, `(kind, lines)`. A day whose
    conversation and kept thoughts fit one call is one `day` part. A longer
    day is his conversation in as many `talk` parts as its size needs (the
    spine: nothing in it is ever dropped for room), then what the inner life
    kept in its own `thought` part(s)."""
    log_section = sections.get("log") or {}
    spine = list(log_section.get("lines") or ())
    thoughts = list(log_section.get("thought_lines") or ())
    if _chars(spine) + _chars(thoughts) <= limit:
        return [(PART_DAY, spine)]
    return ([(PART_TALK, c) for c in plan_chunks(spine, limit=limit)]
            + [(PART_THOUGHT, c) for c in plan_chunks(thoughts, limit=limit)])


def _split(kind: str, lines: list, sections: Mapping[str, Any]) -> list[tuple[str, list]]:
    """A cut part, in two. The whole day splits into his conversation and its
    thoughts first, when it has both."""
    if kind == PART_DAY:
        thoughts = list((sections.get("log") or {}).get("thought_lines") or ())
        if thoughts and lines:
            return [(PART_TALK, lines), (PART_THOUGHT, thoughts)]
        kind = PART_TALK if lines else PART_THOUGHT
        lines = lines or thoughts
    halves = split_part(lines)
    return [] if halves is None else [(kind, halves[0]), (kind, halves[1])]


def _label(kind: str, lines: Sequence[tuple[float | None, str]], tz: str) -> str:
    if kind == PART_DAY:
        return ""
    what = "what it thought" if kind == PART_THOUGHT else "his conversation"
    return f"{what} {part_label(lines, tz)}"


def _ask(ctx: Any, messages: list[dict[str, str]], *, about: str = "",
         wall_left: float | None = None) -> tuple[dict[str, Any] | None, str, dict[str, Any],
                                                    float, int]:
    """One comprehend call: the deadline sized from its budget. BRIEF 952:
    the budget is the bounded schema's cap (`COMPREHEND_CAP`, 942r)."""
    budget = COMPREHEND_CAP
    deadline = comprehend_deadline_s(messages, budget)
    if wall_left is not None:
        deadline = round(max(1.0, min(deadline, wall_left)), 1)
    detail: dict[str, Any] = {}
    payload, why = call_json(
        ctx,
        messages,
        DIGEST_SCHEMA,
        schema_name="digest",
        deadline_s=deadline,
        max_tokens=COMPREHEND_CAP,
        consumer="becoming.comprehend",
        # F3: streamed so the first delta marks the call past its prefill.
        stream=True,
        detail=detail,
        about=about,
        #: BRIEF 562: a held comprehend waits for the hold to lift and is
        #: asked again, so the integrators after it run in the same window.
        wait_held=True,
    )
    return payload, why, detail, deadline, budget


def comprehend(ctx: Any, sections: Mapping[str, Any], target_date: _date,
               persona: str = "", *, tz: str = DEFAULT_TZ,
               wall_s: float = FACULTY_TIMEOUT_S - COMPREHEND_CAP_MARGIN_S,
               limit: int = PART_CHARS,
               ) -> tuple[dict[str, Any] | None, str, dict[str, Any]]:
    """BRIEF 850 and 853: the day's digest, in as many parts as it needs.

    `(payload, why, asked)`. 853: the parts are planned from the day's size
    (`plan_parts`): one call for a day that fits `limit`, else his
    conversation in stretches split at its own spans and the inner life's
    kept thoughts in their own part. 850: a reply CUT AT THE LENGTH LIMIT
    (`is_cut`) is never parsed as a whole; that part is split again
    (`_split`), up to `MAX_SPLIT_DEPTH`, and every part's digest is joined in
    the day's order (`join_digests`). Any other failure, a part that cannot
    split further, or the leg's wall (`wall_s`, under the faculty's own kill)
    running out is the leg's failure, and `why` says which, with the part."""
    started = time.monotonic()
    spine = list((sections.get("log") or {}).get("lines") or ())
    first = spine[0] if spine else None
    queue: list[tuple[str, list, int]] = [(k, ls, 0) for k, ls in plan_parts(sections,
                                                                         limit=limit)]
    asked: dict[str, Any] = {"deadline_s": 0.0, "max_tokens": 0, "parts": 0,
                             "planned": len(queue), "cut": False, "calls": 0,
                             "chars": _chars(spine) + _chars(
                                 (sections.get("log") or {}).get("thought_lines") or ())}
    done: list[dict[str, Any]] = []
    labels: list[str] = []
    rows: Mapping[str, Mapping[str, Any]] = (sections.get("log") or {}).get("rows") or {}
    if len(queue) > 1:
        log.info("becoming: the digest of %s is asked in %d parts", target_date, len(queue))
    while queue:
        kind, part, depth = queue.pop(0)
        label = _label(kind, part, tz)
        left = wall_s - (time.monotonic() - started)
        if asked["calls"] and left < COMPREHEND_FLOOR_S:
            return None, (f"out of time with {len(done)} part(s) written and "
                          f"{len(queue) + 1} owed (next {label or 'the day'})"), asked
        messages = comprehend_messages(
            _part_sections(sections, kind, part,
                           first=bool(part) and part[0] is first),
            target_date, persona, part=label)
        payload, why, detail, deadline, budget = _ask(
            ctx, messages, about=f"part {label}" if label else "",
            wall_left=left if asked["calls"] else None)
        asked["calls"] += 1
        asked["deadline_s"] = max(asked["deadline_s"], deadline)
        asked["max_tokens"] = max(asked["max_tokens"], budget)
        if payload is not None:
            #: BRIEF 952 (a): every cite checked against what THIS call was given.
            done.append(_checked(payload, _given(messages), rows, asked))
            labels.append(label)
            continue
        if not is_cut(detail):
            if not done and not queue and kind == PART_DAY:
                return None, why, asked  # the whole day failed, as before 850
            return None, f"the part {label or 'the day'} failed: {why}", asked
        asked["cut"] = True
        halves = _split(kind, part, sections) if depth < MAX_SPLIT_DEPTH else []
        if not halves:
            return None, (f"{CUT_PREFIX}: {label or 'the day'} was still cut at {budget} "
                          f"tokens after {depth} split(s): {why}"), asked
        log.info("becoming: %s of %s was cut at %d tokens; asking it in two",
                 label or "the day", target_date, budget)
        queue[:0] = [(k, ls, depth + 1) for k, ls in halves]
    asked["parts"] = len(done)
    if len(done) == 1:
        #: BRIEF 952r (1): every claim read a second time against its rows.
        read, why = _second_read(ctx, dict(done[0]), rows, asked,
                                 wall_s - (time.monotonic() - started))
        if read is None:
            return None, why, asked
        return _cited.with_day_line(read, rows), "", asked
    #: BRIEF 952 (c): THE PARTS AGREE. A day asked in parts is joined by ONE
    #: final call over the parts' cited claims, its cites checked against
    #: theirs, so two parts cannot both stand ("silent" and "playful").
    left = wall_s - (time.monotonic() - started)
    if left < COMPREHEND_FLOOR_S:
        return None, f"out of time with {len(done)} parts written and the join owed", asked
    messages = _cited.join_messages(done, labels, persona)
    deadline = round(max(1.0, min(comprehend_deadline_s(messages, COMPREHEND_CAP), left)), 1)
    detail: dict[str, Any] = {}
    payload, why = call_json(
        ctx, messages, DIGEST_SCHEMA, schema_name="digest", deadline_s=deadline,
        max_tokens=COMPREHEND_CAP, consumer="becoming.comprehend", stream=True,
        detail=detail, about="the join of the parts", wait_held=True)
    asked["calls"] += 1
    asked["joined"] = True
    asked["deadline_s"] = max(asked["deadline_s"], deadline)
    if payload is None:
        return None, f"the join of {len(done)} parts failed: {why}", asked
    given = [t for part in done for t in _cited.claim_tokens(part)]
    read, why = _second_read(ctx, _checked(payload, given, rows, asked), rows, asked,
                             wall_s - (time.monotonic() - started))
    if read is None:
        return None, why, asked
    return _cited.with_day_line(read, rows), "", asked


def _second_read(ctx: Any, checked: dict[str, Any], rows: Mapping[str, Mapping[str, Any]],
                 asked: dict[str, Any], left_s: float) -> tuple[dict[str, Any] | None, str]:
    """BRIEF 952r (1): ONE FACT PER CLAIM AND A SECOND READ. Each standing
    claim goes, with the whole text of the rows it cites (speaker, local
    time, said to it or overheard), to a second Tier A call, `READ_BATCH`
    claims a call, its cap from its schema (`SECOND_READ_CAP`, 942r); the
    verdicts are applied in code (`cited.apply_reads`). A claim the read
    gives no verdict is dropped; a read call that fails fails the digest,
    so no unread claim is stored. No claims, no call."""
    started = time.monotonic()
    verdicts: dict[tuple[str, int], tuple[str, str]] = {}
    for batch in _cited.read_batches(checked):
        left = left_s - (time.monotonic() - started)
        if left < COMPREHEND_FLOOR_S:
            return None, "out of time in the second read"
        messages = _cited.read_messages(batch, rows)
        deadline = round(max(1.0, min(comprehend_deadline_s(messages, SECOND_READ_CAP),
                                      left)), 1)
        detail: dict[str, Any] = {}
        payload, why = call_json(
            ctx, messages, _cited.READ_SCHEMA, schema_name="second_read",
            deadline_s=deadline, max_tokens=SECOND_READ_CAP,
            consumer="becoming.second_read", stream=True, detail=detail,
            about="the second read", wait_held=True)
        asked["calls"] += 1
        asked["read_calls"] = asked.get("read_calls", 0) + 1
        asked["deadline_s"] = max(asked["deadline_s"], deadline)
        if payload is None:
            return None, f"the second read failed: {why}"
        verdicts.update(_cited.verdicts_of(payload, batch))
    out = _cited.apply_reads(checked, verdicts)
    tally = out.pop("read")
    read = asked.setdefault("read", {})
    for verdict, n in tally.items():
        read[verdict] = read.get(verdict, 0) + n
    asked.setdefault("cut_back", []).extend(out.pop("cut_back", None) or ())
    asked.setdefault("dropped_claims", []).extend(out.pop("dropped_claims", None) or ())
    for why, n in (out.pop("dropped", None) or {}).items():
        asked.setdefault("dropped", {})[why] = asked.get("dropped", {}).get(why, 0) + n
    return out, ""


def _given(messages: Sequence[Mapping[str, Any]]) -> list[str]:
    """BRIEF 952: the tokens a call was shown, read from what it was sent."""
    return _cited.tokens_in("\n".join(str(m.get("content") or "") for m in messages
                                      if m.get("role") == "user"))


def _checked(payload: Mapping[str, Any], given: Sequence[str],
             rows: Mapping[str, Mapping[str, Any]], asked: dict[str, Any]) -> dict[str, Any]:
    """`cited.check`, its drops counted on `asked`."""
    out = _cited.check(payload, given, rows)
    #: Planning's change: each dropped claim, verbatim, with its reason.
    asked.setdefault("dropped_claims", []).extend(out.pop("dropped_claims", None) or ())
    for why, n in (out.pop("dropped", None) or {}).items():
        asked.setdefault("dropped", {})[why] = asked.get("dropped", {}).get(why, 0) + n
    return out


def join_digests(parts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """BRIEF 850: the parts' digests as one, in the day's order. Text fields
    are joined, lists concatenated without repeats, and `people` merged by
    name (their notes joined). `Digest.coerce` caps the result as it caps
    any digest."""
    out: dict[str, Any] = {}
    props = DIGEST_SCHEMA["properties"]
    for key in SCHEMA_KEYS:
        values = [p.get(key) for p in parts if isinstance(p, Mapping) and p.get(key)]
        if key == "people":
            merged: dict[str, dict[str, str]] = {}
            for value in values:
                for person in value if isinstance(value, list) else ():
                    if not isinstance(person, Mapping) or not str(person.get("name") or ""):
                        continue
                    name = str(person["name"]).strip()
                    note = str(person.get("note") or "").strip()
                    have = merged.setdefault(name.casefold(), {"name": name, "note": ""})
                    if note and note not in have["note"]:
                        have["note"] = f"{have['note']} {note}".strip()
            out[key] = list(merged.values())
        elif (props.get(key) or {}).get("type") == "array":
            seen: set[str] = set()
            items: list[Any] = []
            for value in values:
                for item in value if isinstance(value, list) else [value]:
                    mark = " ".join(str(item).split()).casefold()
                    if mark and mark not in seen:
                        seen.add(mark)
                        items.append(item)
            out[key] = items
        else:
            out[key] = " ".join(" ".join(str(v).split()) for v in values)
    return out


def _asked_fields(asked: Mapping[str, Any]) -> dict[str, Any]:
    """What the outcome and the ledger row say of how the digest was asked."""
    return {k: asked[k] for k in ("max_tokens", "parts", "planned", "chars", "cut", "calls",
                                  "joined", "dropped", "read", "read_calls")
            if k in asked}


def _publish(ctx: Any, built: Digest) -> None:
    data = getattr(ctx, "data", None)
    if isinstance(data, dict):
        data.clear()
        data.update(built.to_payload())
        data["date"] = built.date
        data["persona"] = built.persona


def _size(value: Any) -> int:
    return len(value) if isinstance(value, list | str) else 0


# -------------------------------------------------------- mood integrator


MOOD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "day_offset_v": {"type": "number"},
        "day_offset_a": {"type": "number"},
        "why": {"type": "string"},
    },
    "required": ["day_offset_v", "day_offset_a", "why"],
}


@row_writer
def _day_offset_onto(store: StoreLike, payload: Mapping[str, Any], now: float) -> dict[str, Any]:
    """BRIEF 552: the answer's offsets on `mind.mood`, one guarded run (the
    brain ticks the row all day; the call was made before this read, so a
    re-run applies the same answer to the row as it now is)."""
    state = read_state(store, mood_engine.STATE) or {}
    mood_engine.apply_day_offset(
        state, as_float(payload.get("day_offset_v")), as_float(payload.get("day_offset_a")),
        str(payload.get("why") or ""), now,
    )
    save_guarded(store, mood_engine.STATE, state, writer=WRITER)
    return state


def nightly_mood(store: StoreLike, digest: Any, target_date: _date) -> dict[str, Any]:
    """s4.5, mood: one call for the day's offsets, then `mood.apply_day_offset`.

    "skipped if neither texture nor summary" (`becoming.py:325-366`), and the
    engine clamps to `DAY_OFFSET_V_RANGE=(-0.20,0.12)` and
    `DAY_OFFSET_A_RANGE=(-0.22,0.12)` with a 1080-minute half-life
    (`mood.py:42-44,1084-1103`), so the prompt's range and the store's agree by
    construction rather than by trust.
    """
    d = Digest.of(store, digest, target_date)
    if not (d.emotional_texture or d.day_summary):
        return {"ok": True, "skipped": "no texture and no summary"}
    now = ref_epoch(target_date)
    body = [
        f"The day was: {d.day_summary}",
        f"It felt: {d.emotional_texture}",
        "Themes: " + ", ".join(d.themes[:8]),
        "",
        f"Give day_offset_v in [{DAY_OFFSET_V_PROMPT[0]}, {DAY_OFFSET_V_PROMPT[1]}] and",
        f"day_offset_a in [{DAY_OFFSET_A_PROMPT[0]}, {DAY_OFFSET_A_PROMPT[1]}],",
        #: BRIEF 613: "at most 12 words" was a bound nothing kept; the why is
        #: clipped to `mood.WHY_CHARS` characters, so that is what is said.
        f"with why in at most {mood_engine.WHY_CHARS} characters.",
    ]
    messages = [
        {"role": "system", "content": "You set tomorrow's felt baseline from today."},
        {"role": "user", "content": "\n".join(body)},
    ]
    payload, why = call_json(
        digest,
        messages,
        MOOD_SCHEMA,
        schema_name="day_offset",
        # Task 20 D.1: the last of the eight integration prompts to be sized.
        deadline_s=sized_deadline_s(messages, INTEGRATE_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
        max_tokens=INTEGRATE_MAX_TOKENS,
        consumer="becoming.mood",
        wait_held=True,  # BRIEF 562: a hold is waited out, never a deferral
    )
    if payload is None:
        record_gap(store, "mood", why)
        return {"ok": False, "error": why}
    state = _day_offset_onto(store, payload, now)
    stamp_integrated(store, "mood", now)
    ledger(store, "mood_day_offset", {
        "date": target_date.isoformat(),
        "day_offset_v": state.get("day_offset_v"),
        "day_offset_a": state.get("day_offset_a"),
        "why": state.get("day_offset_why"),
    })
    return {"ok": True, "day_offset_v": state.get("day_offset_v"),
            "day_offset_a": state.get("day_offset_a"), "why": state.get("day_offset_why")}


# ----------------------------------------------------- concepts integrator


def nightly_concepts(store: StoreLike, digest: Any, target_date: _date) -> dict[str, Any]:
    """s4.5, concepts: the deterministic half, which is all this slice has.

    Every night, live only: `taste.decay_and_prune_concepts(today)` then
    `moments.reconcile_refs(live concept keys)` (`becoming.py:838-924`). The
    decay is here and runs on the **target date**, not wall-clock today.

    The clustering half needs the moments store (s16), which no part of task 18
    owns, and its firewall -- "only moments whose `source ∉ REFLECTIVE_SOURCES`"
    -- is the reason it cannot be faked from the ledger: a `mark_moment` row
    has no `source` field in that vocabulary. So the gap is recorded and the
    concepts that exist keep decaying, which is the half that must not stop
    ("the self stops asserting a feeling it no longer lives").
    """
    del digest
    day = target_date.isoformat()
    before, after = _decay_concepts(store, day)
    gap = "no moments store in this slice: concepts decay, none are minted (rules s16)"
    record_gap(store, "concepts", gap)
    stamp_integrated(store, "concepts", ref_epoch(target_date))
    ledger(store, "concepts", {"date": day, "pruned": before - after, "gap": gap})
    return {"ok": True, "pruned": before - after, "gap": gap}


@row_writer
def _decay_concepts(store: StoreLike, day: str) -> tuple[int, int]:
    """BRIEF 552: the concepts' decay on `mind.taste`, one guarded run (the
    brain's verdict miner writes the row too)."""
    state = taste_engine.load(store)
    before = len(state.get("targets") or {})
    taste_engine.decay_and_prune_concepts(state, day, day_index=_day_index)
    taste_engine.save(store, state)
    return before, len(state.get("targets") or {})


def _day_index(date_str: str) -> float:
    try:
        return float(_dt.date.fromisoformat(str(date_str)).toordinal())
    except ValueError:
        return 0.0


# ------------------------------------------------------ intents integrator


def nightly_intents(store: StoreLike, digest: Any, target_date: _date) -> dict[str, Any]:
    """s4.5, intents: the durable ledger reconcile, which `intentions` owns.

    The rule lives in `mind/intentions.py` (`reconcile_durable`) because the
    ledger it reconciles is the *spoken* intent ledger -- `route`'s
    `mind.route_intents_durable` -- and the two intent shapes belong next to
    each other. This is the pool's entry point for it.
    """
    from . import intentions as intentions_engine

    return intentions_engine.reconcile_durable(store, digest, target_date)


# ------------------------------------------------- becoming's two deps
#
# s1.2 makes becoming wait on two jobs, and s1's `after:` guard makes a failed
# one fatal today: "a job runs only if every dep has a `success` row whose
# `ended_at` is within 26 h; else a `skipped` row is written and the job does
# not run". D1 replaces that with "run with what exists and record the gap", so
# both deps have to *exist* as faculties or every night records two gaps that
# are really "nobody built this".
#
# Neither has an engine module of its own in this slice, and both are small and
# deterministic where they touch becoming, so they live here, next to the
# faculty that needs them:
#
#   `daily_digest`  s20: the grounded block, "the personality passes distill
#                   from actual life instead of the dream prose" (G2). It is
#                   becoming's corpus, written down: the same readers, the same
#                   target date. D6 says the job runs at 23:30 outside the
#                   window "by design"; with the target date now explicit that
#                   design is unnecessary -- the block for the day that ENDED
#                   can be written at 01:45 of the night that follows it, and
#                   the port does, which is also what lets it be a faculty with
#                   a stamp instead of a cron job with a 26-hour guard.
#   `opinions`      s14: "job `opinions` 01:45, deterministic, no model". The
#                   nightly half only -- dedup, staleness, the taste promotion.

#: s14, `opinions.py:17-24,50,252-256`: the entry's fields.
#: **THE SENTENCE FIELD FOR AN OPINION ROW** (262 amendment). Written at
#: `:1463` as `summary=summary`. Named `OPINION_SENTENCE_FIELD` and not
#: `SENTENCE_FIELD` because this module writes several row types and a bare
#: name here would not say which one it belongs to.
OPINION_SENTENCE_FIELD = "summary"

OPINION_KINDS = ("opinion", "preference", "how-to")
OPINION_SUBJECTS = ("reachy", "ryan")
#: s14, `opinions.py:49,51,87-98,295-331`: "untouched >180 d → archived unless a
#: word overlaps a strong (|charge| ≥ 0.5) A2 interest; archive cap 200".
OPINION_STALE_DAYS = 180.0
OPINION_ARCHIVE_CAP = 200
OPINION_STRONG_INTEREST = 0.5
#: s14, `opinions.py:207-228`: "reachy-subject |stance| ≥ 0.5 → taste.note(...,
#: 'opinion')", and the guard: "must NOT re-note nightly, that would ratchet
#: conf toward 1.0" (2026-06-22).
OPINION_PROMOTE_STANCE = 0.5
OPINION_RENOTE_EPSILON = 0.05
#: s14, `opinions.py:46-47`: the add rule's two steps.
OPINION_MIN_GROWTH = 0.15
OPINION_MAX_GROWTH = 0.3
OPINIONS_STATE = "mind.opinions"
#: s20, `daily-digest.py:32-114`: the five rows and their budgets.
DIGEST_MOOD_REASONS = 5
DIGEST_NEWS_LINES = 3
DIGEST_OBJECTS = 12
#: BRIEF 415 (2): THE SIGHTING. The objects stage writes one `object.enter`
#: ledger row (source `perception`) each time it admits an object it is
#: seeing, stamped `at`, and one `object.leave` row, same `key`, when the
#: track ends. Repeated, not imported -- `mind` imports neither `brain` nor
#: `perception` -- and held equal to `row_keys.OBJECT_ENTER`/`OBJECT_LEAVE`
#: by a test.
OBJECT_SIGHTING_EVENT = "object.enter"
OBJECT_LEAVE_EVENT = "object.leave"
#: BRIEF 420: the room's sightings of a person, the rows `mind.people`'s
#: `seen_days` is written from (`brain.mind_loop.presence.SIGHTING_EVENTS`),
#: read here by the note's own day rather than through `seen_days`, whose
#: entries are calendar dates. Held equal to `row_keys` by a test.
PERSON_SIGHTING_EVENTS = ("person.enter", "person.leave")
#: BRIEF 420 (2): ONE ROW PER INTERVAL IN WHICH THE OBJECTS STAGE SAW NOTHING,
#: `{stage, start, end, s, reason, reasons_s, at}` (ISO `start`/`end`; `at`
#: is the end). Written by brief 414 (`row_keys.STAGE_BLIND`), which is built
#: and NOT yet on main: so the name is repeated here, as the two above are,
#: and a test holds it equal to `row_keys.STAGE_BLIND` once that exists. With
#: no such rows (before 414, or a gap the stage did not write), the note
#: infers the interval from the objects themselves (`_stage_gaps`).
STAGE_BLIND_EVENT = "stage.blind"
#: How many rows of ONE event one day's read may walk, newest first. 11-08
#: had 4,966 `object.enter` rows and about 9,000 `object.leave` rows (four
#: bulk sweeps of 1,000 stale keys among them); the re-run path reads the day
#: before the night being written, so it walks about two days. The cap bounds
#: a read on a store whose perception ran away, and a capped read says so.
OBJECT_SIGHTING_SCAN = 60_000
OBJECT_SIGHTING_PAGE = 2_000
#: BRIEF 419: AN OBJECT'S DAY IS A SPAN. 415 counted the day's enters and
#: the note read `glasses (945), bottle (657)`: honest admissions, mostly
#: re-admission churn (one glasses track lives about 90 s), and a number in a
#: memory note is a number the model repeats. The note says WHEN it was there.
#:
#: The frame is the robot's day, 04:00 to 04:00 local (`nightly`'s
#: `DAY_BOUNDARY_HOUR`, repeated because `nightly` imports this module; held
#: equal by a test), so "evening" runs past midnight as the day does.
OBJECT_DAY_START_HOUR = 4
#: Two presences of one object closer than this are one span ("a gap under
#: 15 min closes"), and a span shorter than this is `briefly at HH:MM`.
OBJECT_SPAN_GAP_S = 15 * 60
OBJECT_BRIEF_S = 15 * 60
#: THE WORDS. (word, lo, hi, core_lo, core_hi), in hours of the frame's
#: calendar date (28 is 04:00 the next morning). A span earns the word when
#: it lies inside [lo, hi] and covers all of [core_lo, core_hi]: `all day`
#: is in view from 10:00 to 20:00 at least, `morning` is 08:00 to 11:00 and
#: nothing past noon. A span that earns none is `from 14:10 to 16:40`.
OBJECT_SPAN_WORDS: tuple[tuple[str, float, float, float, float], ...] = (
    ("all day", 4, 28, 10, 20),
    ("morning", 4, 12, 8, 11),
    ("afternoon", 12, 17, 13, 16),
    ("evening", 17, 28, 18, 22),
)
#: At most this many spans per object, the longest ones, told in the order
#: they happened; the rest are `+N more`. Keeps an item under
#: `daynotes.NOTE_ITEM_WORDS` (label + 3 x 4 words + 2).
OBJECT_SPANS_SHOWN = 3
#: BRIEF 420 (2): A BLIND GAP IS BRIDGED. 11-08's every object broke at 15:02
#: and came back at 16:28: the room was dark and the stage saw nothing, so the
#: spans described perception's absence and not the objects'. A gap between
#: two spans of one object is no gap when, once the time the stage was blind
#: is taken out of it, every piece left is under `OBJECT_SPAN_GAP_S`. The
#: blind time is a `stage.blind` row's interval, or -- with no such row --
#: an interval of at least `OBJECT_SPAN_GAP_S` in which the stage admitted
#: and released nothing at all, with at least `STAGE_GAP_MIN_OBJECTS` objects
#: leaving just before it (`_stage_gaps`: one object alone cannot tell its own
#: absence from the camera's). A gap one object has alone, while others come
#: and go, still splits.
STAGE_GAP_MIN_OBJECTS = 2
#: How far past the frame's end a `stage.blind` row may be stamped (its `at`
#: is its end, the first sighting after) and still close a gap in the frame.
STAGE_BLIND_READ_PAST_S = 3600.0
#: The foot line names at most this many intervals, then `+N more`.
OBJECT_AWAY_SHOWN = 3
DAILY_DIGEST_STATE = "mind.daily_digest"


def nightly_daily_digest(store: StoreLike, digest: Any, target_date: _date, *,
                         tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """s20's grounded block for the target date. No model, ever.

    The rows are s20's: who was around, music played, the last five mood
    reasons, the news, the objects in view, and a "quiet day" line when there
    is nothing. The music row is where s20's recorded bug lived -- it "filters
    `music_log.jsonl` rows on `ts`, but the scrobbler writes `at`, so the Music
    row is always empty" -- and `_corpus_music` reads either key, which is the
    fix `REWRITE-PLAN.md` 6.4 requires ("both are fixed in the port, not
    carried").
    """
    del digest
    from . import daynotes

    day = target_date.isoformat()
    #: BRIEF 411 (4): THE RE-RUN PATH, before this night's row replaces it.
    #: The stored digest is the previous night's; its note is rendered again
    #: under this build's rules (sets, speech by person, News), so a note
    #: written by an older build is not read for another service day as it
    #: was written. Only a note that exists is rewritten.
    rerendered = rerender_prior_note(store, target_date, tz=tz)
    rows = note_rows(store, target_date, tz)
    quiet = not any(rows.values())
    log.info("becoming: the note for %s takes the robot's day (%s to %s): %s",
             day, *(iso(t) for t in daynotes.note_day_bounds(target_date, tz)),
             ", ".join(f"{k}={len(v)}" for k, v in rows.items()))
    payload = {"date": day, "rows": rows,
               "line": "A quiet day." if quiet else "", "quiet": quiet}
    write_state(store, DAILY_DIGEST_STATE, payload, writer=WRITER)
    #: BRIEF 392 (3): THE DAY NOTE THE PRELUDE READS. Nothing wrote
    #: `memory/<date>.md` since the port moved this block into the store, so
    #: the prelude fenced 0 files while its guard said nightly notes followed.
    note = daynotes.write_note(store, day, rows, quiet=quiet)
    ledger(store, "daily_digest", {"date": day, "quiet": quiet,
                                   "counts": {k: len(v) for k, v in rows.items()},
                                   "note": note.get("path"),
                                   **({"note_error": note["error"]}
                                      if note.get("error") else {}),
                                   **({"note_rerendered": rerendered["path"],
                                       "note_rerendered_date": rerendered.get("date")}
                                      if rerendered.get("path") else {})})
    return {"ok": True, "date": day, "quiet": quiet,
            "counts": {k: len(v) for k, v in rows.items()},
            "note": note.get("path"), "note_error": note.get("error"),
            "note_rerendered": rerendered.get("path")}


def note_rows(store: StoreLike, target_date: _date, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """BRIEF 420 (1): every row of the note, each selected by the ROBOT'S day.

    One day for the note: `daynotes.note_day_bounds` (04:00 to 04:00 local)
    is the only day selection any row below makes, so a sighting, a reply, a
    song or a mood nudge at 00:30 is in the previous day's note in every row
    alike. The calendar `on_day` is not called from here (asserted by a
    test). News is the briefing written FOR the night's date, which is the
    robot's day already (`nightly.service_day`). `away` is the note's foot.
    """
    from . import daynotes
    from . import music as music_engine

    objects, away = _objects_day(store, target_date, tz)
    rows: dict[str, Any] = {
        "around": _note_around(store, target_date, tz),
        "music": daynotes.as_set(music_engine.digest_row(
            music_engine.played(store, target_date, tz=tz, limit=music_engine.LOG_KEEP))),
        #: BRIEF 411 (1): one line per reason, with its span.
        "mood": _mood_lines(store, target_date, tz),
        "news": _news_lines(store, target_date.isoformat()),
        #: BRIEF 419: the objects in view on the robot's day, as spans.
        "objects": objects,
        #: Task 20 A.3, BRIEF 411 (2): replies spoken against replies
        #: attempted, per PERSON (was per session: `reachy:` on 11-07).
        "speech": _speech_lines(store, target_date, tz),
    }
    if away:
        rows[daynotes.NOTE_FOOT_ROW] = away
    return rows


def _note_around(store: StoreLike, target_date: _date, tz: str) -> list[str]:
    """BRIEF 420: who was around on the robot's day, grounded, never inferred.

    s4.2 §3a's union (`_corpus_present`), each source read by the note's day:
    person entities whose `last_seen` is in it, the perception tail's `names`,
    and the room's own `person.enter` / `person.leave` rows (the rows
    `mind.people.seen_days` is written from; `seen_days` itself holds calendar
    dates and is not read). A sighting's name is its `identity`, else its
    roster key's record (`people.record_key_for`: the entities table, never
    the key's suffix), spelled as the person entity spells it.
    """
    from . import daynotes
    from . import people as _people

    start, end = daynotes.note_day_bounds(target_date, tz)
    names: list[str] = []
    labels: dict[str, str] = {}

    def add(name: Any) -> None:
        text = str(name or "").strip()
        if not text:
            return
        text = labels.get(slug(text)) or text
        if slug(text) not in {slug(n) for n in names}:
            names.append(text)

    try:
        #: BRIEF 824: as `_corpus_present`, every named row and every row seen
        #: from the day on, not the 200 oldest person rows.
        for row in _people.named_person_rows(store):
            labels.setdefault(slug(row.get("label")), str(row.get("label")).strip())
        for row in _people.person_rows_seen_from(store, target_date, tz=tz):
            if daynotes.in_note_day(row.get("last_seen"), target_date, tz):
                add(row.get("label") or row.get("key"))
    except Exception:  # noqa: BLE001 - a reading never costs the digest
        pass
    for row in _perception_rows(store, target_date, tz):
        for name in row.get("names") or ():
            add(name)
    resolved: dict[str, str | None] = {}
    for event in PERSON_SIGHTING_EVENTS:
        try:
            sightings, _, _ = _object_rows(store, event, start, end)
        except Exception:  # noqa: BLE001
            log.warning("becoming: %s rows for %s could not be read", event, target_date,
                        exc_info=True)
            continue
        for payload in sightings:
            name = payload.get("identity")
            if not name:
                key = str(payload.get("key") or "")
                if key not in resolved:
                    resolved[key] = _people.record_key_for(store, key)
                name = resolved[key]
            add(name)
    return sorted(names)


def rerender_prior_note(store: StoreLike, target_date: _date, *,
                        tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """BRIEF 411 (4): the stored digest's note, rendered again. Never raises.

    The stored row is the one the last nightly wrote (for an earlier date
    than `target_date`; the same date is this night's own write and is not
    touched). Its rows are re-rendered as stored -- `render_note` makes every
    one a set -- except the three a pre-411 row got wrong in a way a set
    cannot mend, each re-derived from its own durable source when that source
    still covers the day: Speech from `turns` (the only place the speaker's
    name is; the old row carries the session id), News from the briefing row
    when it is that day's (the old row is three raw lines, a heading among
    them), and Mood from the mood engine's nudges (for the spans). A source
    that no longer covers the day leaves the stored row as it was.
    """
    from . import daynotes

    try:
        prior = read_state(store, DAILY_DIGEST_STATE) or {}
        day = str(prior.get("date") or "")
        if not day or day >= target_date.isoformat():
            return {"skipped": "no earlier stored digest"}
        that_day = _date.fromisoformat(day)
        rows = dict(prior.get("rows") or {})
        #: BRIEF 420: EVERY ROW IS RE-DERIVED BY THE ROBOT'S DAY. The stored row
        #: was written at about 01:45, before that day's 04:00, and -- before
        #: 420 -- by the calendar day; the re-run reads the whole robot's day.
        #: A source that no longer covers the day (it comes back empty while
        #: the stored row is not) leaves the stored row as it was.
        again = note_rows(store, that_day, tz)
        for key in ("around", "music", "speech", "mood"):
            if again.get(key) or not rows.get(key):
                rows[key] = again.get(key) or []
        #: BRIEF 415: News and Objects are ALWAYS re-derived, even to empty.
        #: A stored News row from 411 is the briefing model's sentences ("Because
        #: you enjoy gaming, you ...") and a stored Objects row counted entity
        #: rows; neither may stand. News is the headlines the briefing stored
        #: for that day (none on a pre-415 briefing row: the cache that held
        #: them is gone, so no row); Objects are that day's spans in view
        #: (BRIEF 419), from the enter and leave rows the ledger keeps.
        rows["news"] = again["news"]
        rows["objects"] = again["objects"]
        rows.pop(daynotes.NOTE_FOOT_ROW, None)
        if again.get(daynotes.NOTE_FOOT_ROW):
            rows[daynotes.NOTE_FOOT_ROW] = again[daynotes.NOTE_FOOT_ROW]
        return daynotes.rewrite_from_digest(store, prior, rows=rows)
    except Exception as exc:  # noqa: BLE001 - last night's note never costs tonight's
        log.warning("becoming: the prior note could not be re-rendered", exc_info=True)
        return {"error": f"{type(exc).__name__}: {exc}"}


def _mood_lines(store: StoreLike, target_date: _date, tz: str) -> list[str]:
    """BRIEF 411 (1): the day's mood reasons, each ONCE, a recurring one with its span.

    11-07's note carried "the room's quiet now" five times: the tick nudges
    the mood with the same reason every half hour of an empty room, and the
    row was the last five nudges. Now it is the last `DIGEST_MOOD_REASONS`
    DISTINCT reasons (by their last occurrence), and a reason that recurred
    reads `the room's quiet now (from 14:00 to 19:00)`, local time.

    BRIEF 420: the robot's day (`daynotes.in_note_day`), so 11-08's `from
    01:52 to 22:40` -- a quiet that began in 11-07's night -- is two days' worth
    no longer.
    """
    from . import daynotes

    state = read_state(store, "mind.mood") or {}
    groups: dict[str, list[float]] = {}
    for row in state.get("recent_nudges") or []:
        if not isinstance(row, Mapping) or not row.get("reason"):
            continue
        if not daynotes.in_note_day(row.get("at"), target_date, tz):
            continue
        reason = " ".join(str(truncate(row.get("reason"), 160)).split())
        at = epoch(row.get("at"))
        groups.setdefault(reason, []).append(at if at is not None else 0.0)
    ranked = sorted(groups.items(), key=lambda kv: max(kv[1]))[-DIGEST_MOOD_REASONS:]
    zone = _tz(tz)
    out = []
    for reason, stamps in ranked:
        first = _dt.datetime.fromtimestamp(min(stamps), zone).strftime("%H:%M")
        last = _dt.datetime.fromtimestamp(max(stamps), zone).strftime("%H:%M")
        out.append(f"{reason} (from {first} to {last})"
                   if len(stamps) > 1 and first != last else reason)
    return out


#: Task 20 Part A.3. The outcomes that mean a reply was attempted out loud.
#: `silent` is not among them: a tag-only reply never tried to speak, so
#: counting it as an attempt would make every quiet day look like a failure.
SPEECH_ATTEMPTED = ("spoken", "cut", "cancelled")


def speech_counts(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    """Per session: replies spoken against replies attempted (task 20 A.3).

    Reads `turns.speech_outcome`, the same column becoming's corpus marks and
    episodic's beats read, so the three can never disagree. Turns with a NULL
    outcome are not counted at all: NULL means the turn never reached the voice
    gateway, and a web conversation is not a session of unspoken replies.

    A `cut` reply counts as attempted AND as spoken: some of it was heard. The
    number this feeds is "how much of what the robot tried to say landed", and
    on the day this exists for -- 2026-09-06 -- what went wrong is that most
    replies were `cancelled`, heard not at all.
    """
    out: dict[str, dict[str, int]] = {}
    for row in rows:
        if str(row.get("role") or "") != "assistant":
            continue
        outcome = row.get("speech_outcome")
        if outcome not in SPEECH_ATTEMPTED:
            continue
        session = str(row.get("session_id") or "?")
        bucket = out.setdefault(session, {"attempted": 0, "spoken": 0, "cut": 0, "cancelled": 0})
        bucket["attempted"] += 1
        if outcome in ("spoken", "cut"):
            bucket["spoken"] += 1
        if outcome in ("cut", "cancelled"):
            bucket[outcome] += 1
    return out


#: BRIEF 411 (2): the label of a reply whose listener is not known.
UNATTRIBUTED = "someone"
_DIARIZER_TAG = re.compile(r"^speaker_\d+$")


def speaker_name(store: StoreLike, turn: Mapping[str, Any],
                 labels: Mapping[str, str] | None = None) -> str:
    """BRIEF 411 (2): the person a user turn was, spelled as the people record spells them.

    The diarizer's tag (`speaker_1`) is resolved through `speaker_bindings`
    by the turn's own key (`intentions.binding_key`: epoch, seq, tag) and
    only by a binding not newer than the turn (`seq_floor <= turn_seq`, the
    E5c rule); a tag that is already a name is that name. The spelling is the
    person entity's `label` (`id:Ryan` -> `Ryan`), else the people record's
    `display`, else the name as bound. Anything unresolved is `someone`.
    """
    from . import intentions

    tag = str(turn.get("speaker") or "").strip()
    if not tag:
        return UNATTRIBUTED
    name = ""
    if _DIARIZER_TAG.match(tag) or intentions.SPEAKER_KEY_SEP in tag:
        key = intentions.binding_key(tag, turn.get("speaker_epoch"), turn.get("turn_seq"))
        try:
            row = store.get("speaker_bindings", key) if key else None
        except Exception:  # noqa: BLE001 - an unread binding is an unknown speaker
            row = None
        if row and row.get("name") and row.get("seq_floor") is not None and \
                as_int(row.get("seq_floor")) <= as_int(turn.get("turn_seq")):
            name = str(row.get("name")).strip()
    else:
        name = tag
    if not name or slug(name) == UNATTRIBUTED:
        return UNATTRIBUTED
    if labels is None:
        labels = person_labels(store)
    return labels.get(slug(name)) or name


def person_labels(store: StoreLike) -> dict[str, str]:
    """`{slug: spelling}` from the person entities, then the people record."""
    out: dict[str, str] = {}
    from . import people as _people

    try:
        #: BRIEF 824: every named row, not the 200 oldest person rows.
        for row in _people.named_person_rows(store):
            out.setdefault(slug(row.get("label")), str(row.get("label")).strip())
    except Exception:  # noqa: BLE001
        pass
    try:
        for key, record in ((_people.load(store) or {}).get("people") or {}).items():
            display = str((record or {}).get("display") or "").strip()
            if display:
                out.setdefault(slug(key), display)
    except Exception:  # noqa: BLE001
        pass
    return out


def speech_counts_by_person(store: StoreLike,
                            rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    """`speech_counts`, keyed by the person each reply answered (BRIEF 411 (2)).

    A reply answers the newest user turn before it in its own session; that
    turn's speaker is the person (`speaker_name`). A reply with no user turn
    before it, or an unbound one, is `someone`'s.
    """
    labels = person_labels(store)
    last_user: dict[str, Mapping[str, Any]] = {}
    out: dict[str, dict[str, int]] = {}
    for row in rows:
        session = str(row.get("session_id") or "?")
        role = str(row.get("role") or "")
        if role == "user":
            last_user[session] = row
            continue
        if role != "assistant" or row.get("speech_outcome") not in SPEECH_ATTEMPTED:
            continue
        asked = last_user.get(session)
        who = speaker_name(store, asked, labels) if asked else UNATTRIBUTED
        counted = speech_counts([row])
        for c in counted.values():
            bucket = out.setdefault(who, {"attempted": 0, "spoken": 0, "cut": 0,
                                          "cancelled": 0})
            for k, v in c.items():
                bucket[k] += v
    return out


def _speech_lines(store: StoreLike, target_date: _date, tz: str) -> list[str]:
    """s20's grounded block gains one line per PERSON a reply was spoken to.

    BRIEF 411 (2): per person, not per session -- 11-07's note read
    `reachy: 98 of 104 replies spoken`, the session id where a name belongs.
    Most replies first; `someone` (unattributed) last.

    Nothing is written for a day with no voice turns, so a text-only day keeps
    the digest as quiet as it was before this row existed.
    """
    #: BRIEF 420: the robot's day, as every row of the note (BRIEF 422:
    #: `_turns_for` takes no other day).
    counts = speech_counts_by_person(store, _turns_for(store, target_date, tz))
    lines = []
    for person, c in sorted(counts.items(),
                            key=lambda kv: (kv[0] == UNATTRIBUTED, -kv[1]["attempted"], kv[0])):
        line = f"{person}: {c['spoken']} of {c['attempted']} replies spoken"
        if c["cancelled"]:
            line += f", {c['cancelled']} cancelled before any audio"
        if c["cut"]:
            line += f", {c['cut']} cut off part-way"
        lines.append(line)
    return lines


def _news_lines(store: StoreLike, day: str | None = None) -> list[str]:
    """s20's News row: the feed headlines the briefing stored (`headlines`).

    BRIEF 415 (1): NEVER THE SUMMARY. 411 read `today` (the model's prose)
    and took its stories' first sentences; this reads the `headlines` field
    the briefing writes from the cache (`briefing.headlines`). A briefing row
    written before 415 has no such field and so no News row: its headlines
    went with the cache it was summarised from.

    BRIEF 411 (3): with `day`, a briefing for ANOTHER date is no news for
    this one -- at 08:45:00Z on 11-08 this read 11-06's briefing (the 11-07
    one was written twelve seconds later, by the faculty that runs after this
    one and merges its own row). Empty until a briefing exists, which is the
    "no news today" state rather than a failure.
    """
    row = read_state(store, "briefing") or {}
    if day is not None and str(row.get("date") or "") != day:
        return []
    found = row.get("headlines")
    if not isinstance(found, list):
        return []
    return [str(h) for h in found if str(h or "").strip()][:DIGEST_NEWS_LINES]


def _object_day_frame(target_date: _date, tz: str) -> tuple[float, float]:
    """BRIEF 419: the robot's day, `[04:00 target, 04:00 next)` local.

    BRIEF 420: the note's one day selection, `daynotes.note_day_bounds`."""
    from . import daynotes

    return daynotes.note_day_bounds(target_date, tz)


def _frame_hour(target_date: _date, hour: float, tz: str) -> float:
    """`hour` (may exceed 24) of `target_date`'s wall clock, as an epoch."""
    from zoneinfo import ZoneInfo

    base = _dt.datetime(target_date.year, target_date.month, target_date.day,
                        tzinfo=ZoneInfo(tz))
    return (base + _dt.timedelta(hours=hour)).timestamp()


def _object_rows(store: StoreLike, event: str, start: float,
                 end: float, *, source: str = "perception"
                 ) -> tuple[list[dict[str, Any]], int, bool]:
    """One event's ledger payloads (`source`, default perception) with `at` in `[start, end)`.

    Walked newest first through the `(source, event, id)` index, a page at a
    time, until a whole page is before `start` or `OBJECT_SIGHTING_SCAN` rows
    have been read. Each payload carries `_at`, its epoch. Raises on a store
    error; the caller logs it.
    """
    found: list[dict[str, Any]] = []
    scanned, cursor, capped = 0, None, False
    while True:
        where: dict[str, Any] = {"source": source, "event": event}
        if cursor is not None:
            where["id"] = {"<": cursor}
        page = store.query("ledger", where=where, order="id desc",
                           limit=OBJECT_SIGHTING_PAGE)
        if not page:
            break
        older = 0
        for row in page:
            payload = row.get("json")
            if not isinstance(payload, Mapping):
                continue
            at = epoch(payload.get("at") or payload.get("ts") or row.get("ts"))
            if at is None:
                continue
            if at < start:
                older += 1
                continue
            if at < end:
                found.append({**payload, "_at": at})
        scanned += len(page)
        cursor = page[-1].get("id")
        if older == len(page) or len(page) < OBJECT_SIGHTING_PAGE or cursor is None:
            break
        if scanned >= OBJECT_SIGHTING_SCAN:
            capped = True
            break
    return found, scanned, capped


_Track = tuple[float, float, bool]


def _object_presences(enters: Sequence[Mapping[str, Any]],
                      leaves: Sequence[Mapping[str, Any]]) -> dict[str, list[_Track]]:
    """Per label, each track's `(enter, leave, open)`.

    A track is its `key`: the enter opens it and the FIRST leave of that key
    after it (and before the key's next enter) closes it; later leaves of the
    same key are the stage's stale sweeps (11-08: 1,000 keys re-left four
    times) and close nothing. A leave whose enter is not in the frame is not a
    presence this day. An enter with no leave is open: `(enter, enter, True)`.
    """
    by_key: dict[str, list[float]] = {}
    for row in leaves:
        key = str(row.get("key") or row.get("label") or "")
        by_key.setdefault(key, []).append(row["_at"])
    for times in by_key.values():
        times.sort()
    enters_by_key: dict[str, list[tuple[float, str]]] = {}
    for row in enters:
        label = " ".join(str(row.get("label") or "").split())
        if not label:
            continue
        key = str(row.get("key") or label)
        enters_by_key.setdefault(key, []).append((row["_at"], label))
    out: dict[str, list[_Track]] = {}
    for key, opened in enters_by_key.items():
        opened.sort()
        gone = by_key.get(key, [])
        for i, (at, label) in enumerate(opened):
            until = opened[i + 1][0] if i + 1 < len(opened) else float("inf")
            leave = next((t for t in gone if at <= t < until), None)
            out.setdefault(label, []).append(
                (at, leave, False) if leave is not None else (at, at, True))
    return out


_Interval = tuple[float, float]


def _merge_intervals(intervals: Iterable[_Interval]) -> list[_Interval]:
    out: list[list[float]] = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _bridged_by(gap_start: float, gap_end: float,
                blind: Sequence[_Interval]) -> list[_Interval]:
    """BRIEF 420 (2): the blind intervals that close this gap, or `[]`.

    With the blind time taken out of `[gap_start, gap_end]`, every piece left
    must be under `OBJECT_SPAN_GAP_S`: the object was seen within 15 minutes
    of the stage going blind and within 15 minutes of its coming back.
    """
    used = [(a, b) for a, b in blind if a < gap_end and b > gap_start]
    if not used:
        return []
    cursor = gap_start
    for a, b in used:
        if max(a, gap_start) - cursor >= OBJECT_SPAN_GAP_S:
            return []
        cursor = max(cursor, min(b, gap_end))
    if gap_end - cursor >= OBJECT_SPAN_GAP_S:
        return []
    return used


def _object_spans(presences: Sequence[_Track], blind: Sequence[_Interval] = (), *,
                  bridged: set[_Interval] | None = None) -> list[_Track]:
    """Presences joined into spans: a gap under `OBJECT_SPAN_GAP_S` closes.

    A span is open when its latest moment is an open presence's enter (the
    object came back and has not left); an open presence inside a span is
    only a moment of it.

    BRIEF 420 (2): a longer gap closes too when `blind` (merged, sorted
    intervals in which the stage saw nothing) accounts for it
    (`_bridged_by`); the intervals that closed one are added to `bridged`.
    """
    spans: list[list[Any]] = []
    for start, end, is_open in sorted(presences):
        closes = bool(spans) and start - spans[-1][1] < OBJECT_SPAN_GAP_S
        if spans and not closes and blind:
            used = _bridged_by(spans[-1][1], start, blind)
            if used:
                closes = True
                if bridged is not None:
                    bridged.update(used)
        if closes:
            span = spans[-1]
            if end > span[1] or (end == span[1] and is_open):
                span[1], span[2] = end, is_open
            continue
        spans.append([start, end, is_open])
    return [(s, e, o) for s, e, o in spans]


def _span_words(span: _Track, target_date: _date, tz: str) -> str:
    """BRIEF 419 (1): one span in the note's words. Third person, no count."""
    from zoneinfo import ZoneInfo

    start, end, is_open = span
    zone = ZoneInfo(tz)

    def hhmm(at: float) -> str:
        return _dt.datetime.fromtimestamp(at, zone).strftime("%H:%M")

    if is_open:
        return f"from {hhmm(start)}"
    if end - start < OBJECT_BRIEF_S:
        return f"briefly at {hhmm(start)}"
    for word, *hours in OBJECT_SPAN_WORDS:
        lo, hi, core_lo, core_hi = (_frame_hour(target_date, h, tz) for h in hours)
        if lo <= start <= core_lo and core_hi <= end <= hi:
            return word
    return f"from {hhmm(start)} to {hhmm(end)}"


def _blind_rows(store: StoreLike, start: float, end: float) -> list[_Interval]:
    """BRIEF 420 (2): the `stage.blind` rows' intervals that touch `[start, end)`.

    None before brief 414 lands, and that is the ordinary case: `[]`.
    """
    rows, _, _ = _object_rows(store, STAGE_BLIND_EVENT, start, end + STAGE_BLIND_READ_PAST_S)
    out: list[_Interval] = []
    for row in rows:
        if str(row.get("stage") or "objects") != "objects":
            continue
        a, b = epoch(row.get("start")), epoch(row.get("end"))
        if a is None or b is None or b <= a or b <= start or a >= end:
            continue
        out.append((a, b))
    return out


def _stage_gaps(presences: Mapping[str, Sequence[_Track]]) -> list[_Interval]:
    """BRIEF 420 (2): with no `stage.blind` row, the gaps EVERY object shared.

    The stage's own events are its tracks' enters and (first) leaves, every
    label together; an interval of at least `OBJECT_SPAN_GAP_S` between two of
    them, with at least `STAGE_GAP_MIN_OBJECTS` labels leaving within
    `OBJECT_SPAN_GAP_S` before it, is an interval the stage saw nothing in:
    the camera went away from several objects at once and nothing arrived or
    left until it came back. A track held across the gap (a key the stage
    kept without seeing it: 11-08's shelf, 14:50 to 18:18, through the
    15:02 to 16:28 darkness) is not a sighting and does not break it. A gap
    one object has alone has one label leaving before it and never qualifies.
    """
    events: list[float] = []
    ends: list[tuple[float, str]] = []
    for label, tracks in presences.items():
        for s, e, is_open in tracks:
            events.append(s)
            if not is_open:
                events.append(e)
                ends.append((e, label))
    events.sort()
    out: list[_Interval] = []
    for gap_start, gap_end in zip(events, events[1:], strict=False):
        if gap_end - gap_start < OBJECT_SPAN_GAP_S:
            continue
        before = {label for e, label in ends if gap_start - OBJECT_SPAN_GAP_S <= e <= gap_start}
        if len(before) >= STAGE_GAP_MIN_OBJECTS:
            out.append((gap_start, gap_end))
    return out


def _away_words(intervals: Iterable[_Interval], tz: str) -> list[str]:
    """BRIEF 420 (2): the foot's intervals, `15:02 to 16:28`, at most `OBJECT_AWAY_SHOWN`."""
    zone = _tz(tz)

    def hhmm(at: float) -> str:
        return _dt.datetime.fromtimestamp(at, zone).strftime("%H:%M")

    merged = _merge_intervals(intervals)
    told = [f"{hhmm(a)} to {hhmm(b)}" for a, b in merged[:OBJECT_AWAY_SHOWN]]
    if len(merged) > OBJECT_AWAY_SHOWN:
        told.append(f"+{len(merged) - OBJECT_AWAY_SHOWN} more")
    return told


def _objects_seen(store: StoreLike, target_date: _date, tz: str = DEFAULT_TZ, *,
                  now: float | None = None) -> list[str]:
    """The Objects row alone (`_objects_day`, without its foot)."""
    return _objects_day(store, target_date, tz, now=now)[0]


def _objects_day(store: StoreLike, target_date: _date, tz: str = DEFAULT_TZ, *,
                 now: float | None = None) -> tuple[list[str], list[str]]:
    """s20's "Objects in view", BRIEF 419: WHEN each object was in view.

    411 listed the newest object entity rows; 415 counted the day's
    `object.enter` rows, and the count was churn (`glasses (945)`). Now each
    object seen in the robot's day (`_object_day_frame`, 04:00 to 04:00) is
    rendered with its spans in words: its tracks (enter to leave, by `key`)
    joined where the gap is under 15 minutes, each span `all day`,
    `morning`, `afternoon`, `evening` (`OBJECT_SPAN_WORDS`), `from HH:MM to
    HH:MM`, `briefly at HH:MM` (under 15 minutes), or `from HH:MM` when it
    is still open. Objects by hours in view, descending (an open span counts
    to `now` or the frame's end, whichever is first), ties by first seen; the
    top `DIGEST_OBJECTS`. An object with entity rows and no enter in the frame
    is absent. Never raises.

    BRIEF 420 (2): a gap the stage was blind for does not split a span
    (`_object_spans`' `blind`: the `stage.blind` rows, else `_stage_gaps`),
    and the intervals that closed one come back as the note's foot, `(camera
    away 15:02 to 16:28)`. Returns `(rows, away)`.
    """
    start, end = _object_day_frame(target_date, tz)
    stop = min(end, time.time() if now is None else float(now))
    enters: list[dict[str, Any]] = []
    leaves: list[dict[str, Any]] = []
    scanned, capped = 0, False
    try:
        enters, n_in, cap_in = _object_rows(store, OBJECT_SIGHTING_EVENT, start, end)
        leaves, n_out, cap_out = _object_rows(store, OBJECT_LEAVE_EVENT, start, end)
        scanned, capped = n_in + n_out, cap_in or cap_out
    except Exception:  # noqa: BLE001 - a reading never costs the digest
        log.warning("becoming: object sightings for %s could not be read", target_date,
                    exc_info=True)
    presences = _object_presences(enters, leaves)
    blind_rows: list[_Interval] = []
    try:
        blind_rows = _blind_rows(store, start, end)
    except Exception:  # noqa: BLE001 - a reading never costs the digest
        log.warning("becoming: stage.blind rows for %s could not be read", target_date,
                    exc_info=True)
    inferred = [] if blind_rows else _stage_gaps(presences)
    blind = _merge_intervals(blind_rows or inferred)
    bridged: set[_Interval] = set()
    ranked: list[tuple[float, float, str, list[_Track]]] = []
    for label, tracks in presences.items():
        spans = _object_spans(tracks, blind, bridged=bridged)
        held = sum((max(e, stop) if o else e) - s for s, e, o in spans)
        ranked.append((-held, spans[0][0], label, spans))
    ranked.sort()
    rows: list[str] = []
    for _, _, label, spans in ranked[:DIGEST_OBJECTS]:
        shown = sorted(sorted(spans, key=lambda sp: -(sp[1] - sp[0]))[:OBJECT_SPANS_SHOWN])
        told = [_span_words(sp, target_date, tz) for sp in shown]
        if len(spans) > len(shown):
            told.append(f"+{len(spans) - len(shown)} more")
        rows.append(f"{label} ({', '.join(told)})")
    away = _away_words(bridged, tz)
    log.info("becoming: objects for %s: %d label(s), %d span(s) from %d enter(s) and "
             "%d leave(s), %d row(s) scanned%s", target_date.isoformat(), len(presences),
             sum(len(r[3]) for r in ranked), len(enters), len(leaves), scanned,
             " (capped)" if capped else "")
    log.info("becoming: blind gaps for %s: %d stage.blind row(s), %d inferred, %d bridged "
             "(camera away %s)", target_date.isoformat(), len(blind_rows), len(inferred),
             len(bridged), ", ".join(away) or "none")
    return rows, away


def opinions_load(store: StoreLike) -> dict[str, Any]:
    """The `mind.opinions` row, or an empty one. TASK 300.

    `opinion_add` is a pure function over a state dict and `nightly_opinions`
    was the only thing that knew how to get one, inline -- so 300's second
    caller would have been a second spelling of the row's shape and its
    writer. The pair below is that knowledge, named once: CLAUDE.md's "a set
    two modules agree on has ONE owner both import".
    """
    row = read_state(store, OPINIONS_STATE)
    return dict(row) if isinstance(row, Mapping) else {"opinions": {}, "archived": []}


def opinions_save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    """Write `mind.opinions` through ITS OWN writer (`mind.becoming`).

    The taste miner mints opinions and must not stamp them `mind.taste`: the
    `state` table's `writer` column is what answers "who wrote this row" for
    every later census, and two writers on one key would make that question
    unanswerable (CLAUDE.md, the `writer` column rule).
    """
    #: BRIEF 552: a compare-and-set inside a guarded writer (`row_writer`).
    return save_guarded(store, OPINIONS_STATE, state, writer=WRITER)


def opinion_add(state: dict[str, Any], target: str, *, kind: str, subject: str,
                stance: float, summary: str = "", source: str = "", date: str,
                ref: Any = None) -> dict[str, Any]:
    """s14, `opinions.py:258-285`: how a stance moves. "a deliberate
    mind-change, keep the receipt trail".

    Same sign: `|stance|` grows by at least 0.15 (or to the stated value), and
    never by more than 0.3 in one event. Opposite sign: revise to the new
    stance and clear the summary unless one was given.
    """
    key = slug(target)
    rows = dict(state.get("opinions") or {})
    row = dict(rows.get(key) or {})
    stance = clamp(stance, -1.0, 1.0)
    if row:
        old = as_float(row.get("stance"))
        if old * stance > 0:
            grown = old + (OPINION_MIN_GROWTH if stance > 0 else -OPINION_MIN_GROWTH)
            candidate = stance if abs(stance) > abs(grown) else grown
            if abs(candidate - old) > OPINION_MAX_GROWTH:
                candidate = old + (OPINION_MAX_GROWTH if candidate > old
                                   else -OPINION_MAX_GROWTH)
            row["stance"] = clamp(candidate, -1.0, 1.0)
            if summary:
                row["summary"] = summary
        else:
            row["stance"] = stance
            row["summary"] = summary
    else:
        row.update(target=str(target), kind=kind if kind in OPINION_KINDS else "opinion",
                   subject=subject if subject in OPINION_SUBJECTS else "reachy",
                   stance=stance, summary=summary, source=source, formed_at=date,
                   status="active", evidence=[])
    row["last_seen"] = date
    evidence = [e for e in (row.get("evidence") or ()) if e != ref]
    if ref is not None:
        evidence.append(ref)
    row["evidence"] = evidence[-3:]
    rows[key] = row
    state["opinions"] = rows
    return row


@row_writer
def _opinions_pass(store: StoreLike, day: str, *, now: float | None = None
                   ) -> tuple[list[str], list[str], list[dict[str, Any]], int]:
    """BRIEF 552: `nightly_opinions`' dedup, staleness, archive cap and the
    promotion's marks on `mind.opinions`, one guarded run (the brain's verdict
    miner writes the row too). Returns the archived and promoted keys, the
    taste notes the promotion owes (put on `mind.taste` by its own guarded
    run, `_promote_onto_taste`) and the count still active."""
    state = opinions_load(store)
    rows = dict(state.get("opinions") or {})
    archived = list(state.get("archived") or ())

    strong = _strong_interest_words(store, now)
    stale: list[str] = []
    for key, opinion in list(rows.items()):
        if opinion.get("status") != "active":
            continue
        age = _days_between(opinion.get("last_seen") or day, day)
        if age <= OPINION_STALE_DAYS:
            continue
        words = {w for w in slug(opinion.get("target")).split() if len(w) > 2}
        if words & strong:
            continue
        archived.append({**opinion, "archived_on": day})
        rows.pop(key)
        stale.append(key)

    promoted: list[str] = []
    notes: list[dict[str, Any]] = []
    for key, opinion in rows.items():
        stance = as_float(opinion.get("stance"))
        if opinion.get("subject") != "reachy" or abs(stance) < OPINION_PROMOTE_STANCE:
            continue
        ref = (opinion.get("evidence") or [None])[-1]
        # "skipped when the same ref and stance within 0.05 is already there".
        # The comparison is against what was last *promoted*, not against the
        # taste row's charge: taste steps its EMA toward the stance rather than
        # storing it (`taste.py:95-130`), so a charge-based guard would re-note
        # every night until the EMA converged -- which is the exact ratchet the
        # rule exists to prevent ("must NOT re-note nightly, that would ratchet
        # conf toward 1.0", 2026-06-22).
        if opinion.get("promoted_ref") == ref and abs(
                as_float(opinion.get("promoted_stance")) - stance) < OPINION_RENOTE_EPSILON:
            continue
        notes.append({"target": str(opinion.get("target")),
                      "kind": str(opinion.get("kind") or "topic"), "stance": stance,
                      "ref": ref})
        opinion["promoted_ref"] = ref
        opinion["promoted_stance"] = stance
        promoted.append(key)

    state.update(opinions=rows, archived=archived[-OPINION_ARCHIVE_CAP:])
    opinions_save(store, state)
    return stale, promoted, notes, len(rows)


@row_writer
def _promote_onto_taste(store: StoreLike, notes: Sequence[Mapping[str, Any]], *,
                        now: float) -> None:
    """BRIEF 552: the promoted opinions noted on `mind.taste`, one guarded run."""
    taste_state = taste_engine.load(store)
    for n in notes:
        taste_engine.note(taste_state, n["target"], n["kind"], n["stance"], "opinion",
                          now=now, turn_id=n["ref"])
    taste_engine.save(store, taste_state)


def nightly_opinions(store: StoreLike, digest: Any, target_date: _date, *,
                     tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """s14's nightly run: dedup, staleness, archive cap, then the promotion.

    No model call: "job `opinions` 01:45, deterministic, no model"
    (`opinions.py:295-331`; the job's `model: true` flag is a lie the
    extraction caught). The A2 exemption reads the interests engine
    (`mind.interests`, registered at ORDER 44): a stale opinion sharing a word
    with an active interest whose charge, decayed to tonight, is strong is
    kept. BRIEF 653: this denied the interests engine while the
    engine ran; the one gap left is the USER.md prefs promotion, unported.
    """
    del digest
    day = target_date.isoformat()
    now = ref_epoch(target_date, tz=tz)
    stale, promoted, notes, active = _opinions_pass(store, day, now=now)
    if notes:
        _promote_onto_taste(store, notes, now=now)
    gap = ("the USER.md prefs promotion is not ported (rules s14,"
           " opinions.py:178-205)")
    record_gap(store, "opinions", gap)
    ledger(store, "opinions", {"date": day, "archived": stale, "promoted": promoted,
                               "active": active})
    return {"ok": True, "date": day, "archived": stale, "promoted": promoted,
            "active": active, "gap": gap}


def _strong_interest_words(store: StoreLike, now: float | None = None) -> set[str]:
    """s13's strong interests (|charge| ≥ 0.5), read off the interests engine.

    BRIEF 653: written while the engine was believed absent, this read every
    entry at its stored charge. The engine's row also holds FADED entries
    (an interest it let go) and a charge last committed at its own pass, so
    only an ACTIVE entry counts, at its charge decayed to `now`
    (`interests.decayed_charge`, the engine's own rule).
    """
    from . import interests as interests_engine

    row = read_state(store, interests_engine.STATE)
    if not isinstance(row, Mapping):
        return set()
    words: set[str] = set()
    for interest in interests_engine.entries(row):
        charge = (as_float(interest.get("charge")) if now is None
                  else interests_engine.decayed_charge(interest, now))
        if abs(charge) >= OPINION_STRONG_INTEREST:
            words.update(w for w in slug(interest.get("topic")).split() if len(w) > 2)
    return words


def _days_between(a: str, b: str) -> float:
    try:
        return float((_dt.date.fromisoformat(str(b)) - _dt.date.fromisoformat(str(a))).days)
    except (TypeError, ValueError):
        return 0.0


# --------------------------------------------------------------- registry


def register_faculties() -> None:
    """becoming, its two deps, and the two integrators it owns.

    `daily_digest` and `opinions` are registered here rather than left to the
    pool's "not registered" gap because they *are* becoming's `after:` guards
    (s1.2), and D1's policy only makes sense for a dependency that exists.
    """
    from .nightly import Faculty, register

    #: Rule s4.4, becoming.py:307-322: 900 s is the wall cap every child of the
    #: nightly pass ran under, and the reason is the one the pool inherits ("an
    #: infinite hang would block EVERY future nightly run"). The rules' only
    #: other timeout, s1's per-job 1800 s (scheduler.py:34,255-258), is the
    #: ceiling for the window as a whole, not for one faculty; daily_digest
    #: (s1.1, jobs.yaml:88-92) and opinions (jobs.yaml:79-83) ran under it as
    #: their own jobs and take the same 900 s as peers here. The per-faculty
    #: numbers in s4/s6/s7 (90 s, 60 s) are `call_model_json` deadlines, carried
    #: as each module's MODEL_TIMEOUT_S, never a kill: becoming alone makes one
    #: comprehend plus up to eight integration calls at 90 s.
    register(Faculty(name="daily_digest", run=nightly_daily_digest,
                     timeout_s=FACULTY_TIMEOUT_S, deps=(), tier="a", priority=2, order=5))
    register(Faculty(name="opinions", run=nightly_opinions, timeout_s=FACULTY_TIMEOUT_S,
                     deps=(), tier="a", priority=2, order=10))
    register(Faculty(name="becoming", run=nightly, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("opinions", "daily_digest"), tier="a", priority=2, order=30))
    register(Faculty(name="mood_integrate", run=nightly_mood, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming",), tier="a", priority=2, order=42))
    register(Faculty(name="concepts", run=nightly_concepts, timeout_s=FACULTY_TIMEOUT_S,
                     deps=("becoming", "episodic"), tier="a", priority=2, order=58))


__all__ = [
    "DAILY_DIGEST_STATE",
    "DIGEST_SCHEMA",
    "FACULTY_TIMEOUT_S",
    "IMPLEMENTED",
    "LIVE_SYSTEMS",
    "COMPREHEND_CAP_MARGIN_S",
    "COMPREHEND_FLOOR_S",
    "COMPREHEND_MAX_TOKENS",
    "COMPREHEND_MAX_TOKENS_CAP",
    "COMPREHEND_S_PER_INPUT_TOKEN",
    "COMPREHEND_S_PER_OUTPUT_TOKEN",
    "DEADLINE_ENV",
    "MODEL_TIMEOUT_S",
    "approx_tokens",
    "comprehend_deadline_s",
    "RUN_ORDER",
    "STATE",
    "call_json",
    "comprehend",
    "comprehend_max_tokens",
    "comprehend_messages",
    "day_spans",
    "is_cut",
    "join_digests",
    "split_part",
    "corpus_is_empty",
    "day_bounds",
    "gather_corpus",
    "load_row",
    "nightly",
    "OPINIONS_STATE",
    "opinions_load",
    "opinions_save",
    "nightly_concepts",
    "nightly_daily_digest",
    "nightly_opinions",
    "opinion_add",
    "nightly_intents",
    "nightly_mood",
    "on_day",
    "persona_note",
    "record_gap",
    "ref_epoch",
    "register_faculties",
    "render_corpus",
    "resume_plan",
    "save_digest",
    "shadow",
    "stamp_integrated",
]
