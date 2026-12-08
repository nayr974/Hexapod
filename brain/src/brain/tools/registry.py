"""The tool registry: one name to one schema to one executor.

`docs/rules/archive/tools-rrrobot-2026-09-06.md` section 1 is the extraction this is built from, and
task 12 Part B is the brief. RRRobot's `brain/reachyd/tools/registry.py` is
68 lines and four of its rules are carried here verbatim in behaviour:

* **Executors never raise into the stream.** "an error becomes a
  `{"error": ...}` result body the model can recover from"
  (`registry.py:7-8`, initial commit 2026-06-09). Every exception an executor
  raises -- including a timeout and including `CancelledError` when it is the
  timeout's own -- becomes a result the model reads. `ToolResult.error` is set
  so the store row and the console can tell it from a success.
* **An unknown tool is a result, not an error**: `{"error": "unknown tool:
  <name>"}` (`registry.py:62-63`). This is also what makes a family withdrawn
  *mid-turn* safe (`docs/rules/archive/tools-rrrobot-2026-09-06.md` T9): the turn's function
  definitions were rendered before the withdrawal, so the model can and will call a tool
  that is no longer here, and the answer is a result string.
* **`specs` renders OpenAI function definitions** -- `{"type": "function",
  "function": {name, description, parameters}}` (`registry.py:56-58`).
* **An empty registry renders `None`, not `[]`** (`registry.py:51-52`, "None
  if empty so a provider that takes `tools=None` for 'no tools' is happy").
  `brain.gateway.gateway._body` omits the `tools` field for a falsy value, so
  `None` here is the whole of "the request carries no `tools`".

Four things are new in this slice and are not RRRobot's:

* **`timeout_s` per tool, enforced here**
  (`docs/rules/archive/tools-rrrobot-2026-09-06.md` T3). RRRobot
  has no per-tool timeout anywhere: the loop never wraps `execute`, five
  executors carry five different internal timeouts, and `deep_think` and
  `web_search` carry none at all, so a hung executor could only be ended by
  the 120 s run watchdog. The wait is `asyncio.wait_for` and it lives on this
  side of the boundary, not in the turn engine, so that everything which
  reaches an executor -- the loop, an integration probe, a test -- is bounded
  by the same code.
* **`family` as one string**, and `register_family` / `withdraw_family` as the
  whole mutation API. `REWRITE-PLAN.md:494-496`: an integration's family is
  "registered only while reachable". RRRobot's registry only ever adds
  (T9), and commit `0171643` (2026-06-21) is the recorded cost of that -- a
  clean-failing `briefing` tool spent "~a dozen tool calls" of the model's
  turn before it gave up.
* **`read_only`**, which RRRobot spells as membership of an `mcp_ro` family
  set that drops with MCP. `REWRITE-PLAN.md:471-472`: "The inner-voice
  proposer is the Tier A model with a read-only tool family, declared in the
  registry."
* **A context object.** RRRobot's executors are `Callable[[dict],
  Awaitable[Any]]` and reach the store, the config and the router through
  closures made at `build_registry` time. Here an executor takes the parsed
  arguments *and* a `ToolContext`, so the store, the gateway, and the session
  and run the call belongs to arrive with the call and a tool can write a row
  that says which turn asked for it.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from typing import Any

from brain import row_keys as rk

log = logging.getLogger(__name__)

#: The timeout a `Tool` gets when it names none. Designed here, not carried:
#: `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 2 records that RRRobot has no default at
#: all and its executors' own timeouts run 4 s (camera), 10 s (web fetch), 14 s and
#: 20 s (qmd), 25 s (the shell wrappers). 10 s is the middle of that and is a
#: knob (`BRAIN_TOOL_TIMEOUT_S`); it is a ceiling on a spoken turn, not a
#: budget any tool is expected to spend.
DEFAULT_TOOL_TIMEOUT_S = 10.0

#: The family a tool gets when it names none.
DEFAULT_FAMILY = "core"

#: What the model is told about a name the registry does not have. Verbatim
#: from `registry.py:62-63`.
UNKNOWN_TOOL = "unknown tool: {name}"

#: **320: WHAT THE MODEL IS TOLD ABOUT AN ARGUMENT ITS SCHEMA DOES NOT
#: DECLARE**, and the one wording for it. Every tool in the tree declares
#: `additionalProperties: false` and until 320 five of the twenty-four
#: ENFORCED it -- the memory family and `enrol_face`, each with its own copy of
#: the same four lines -- while the other nineteen took the key, dropped it,
#: and answered `{"ok": true}`.
#:
#: **AN IGNORED ARGUMENT IS A SILENTLY WRONG ANSWER.** `roon_volume(zone,
#: percent, mute=true)` reported the volume set and muted nothing, and the
#: model had no way to learn that half its call went in the bin. That is the
#: `search_input` fault family (286: a browse field Roon did not understand
#: was IGNORED by the core and every music search ran on the empty string for
#: eight days) with us as the core. So the schema is right and the nineteen
#: executors were wrong, and the gate goes HERE rather than into nineteen
#: executors: `execute` is the one place that reads every tool's schema and
#: runs before every executor, so the closed schema means the same thing for
#: all of them and a tool registered tomorrow inherits it.
#:
#: Requiredness deliberately does NOT move here: each executor's own refusal
#: names what it wanted and often what was available ("no zone given; the
#: zones are Kitchen", "entity_id must look like 'light.kitchen'"), which a
#: generic message would replace with less. `tests/rules/test_tool_contracts.py`
#: reads both halves over every registered tool.
#:
#: `brain.tools.memory._unknown` and `brain.tools.enrolment._unknown` format
#: from this same constant, so the model never sees two wordings for one
#: refusal.
#: BRIEF 669: ends in the next call, as every memory refusal does.
UNKNOWN_ARGUMENT = "unknown field(s): {fields}; allowed: {allowed}; call again with those only"


def unknown_arguments(arguments: Mapping[str, Any],
                      parameters: Mapping[str, Any]) -> str:
    """The refusal for keys a CLOSED schema does not declare, or `""`. 320.

    A schema that does not say `additionalProperties: false` is not asking for
    this and gets nothing: the gate enforces what each tool declared, and
    never a policy of its own.
    """
    if parameters.get("additionalProperties") is not False:
        return ""
    allowed = parameters.get("properties") or {}
    extra = sorted(set(arguments) - set(allowed))
    if not extra:
        return ""
    return UNKNOWN_ARGUMENT.format(fields=", ".join(extra),
                                   allowed=", ".join(allowed) or "(none)")

#: **THE WALL ON A TURN THE ROBOT STARTED ITSELF** (task 177, Ryan's decision
#: 70: "Show the full list"). From this task every turn is OFFERED every tool,
#: because the tool list sits at the HEAD of the chat template and a bid
#: rendered with a different head is a different prefix family -- it carried
#: none of his resident prefix and waited 5.8 s against his 0.8 s (results
#: 172). So the read-only guarantee moves from the OFFER to EXECUTION, where
#: it was always the only wall that counted: on 2026-09-12 the inner voice's
#: proposer was offered three tools, called `enrol_face` anyway, and the
#: engine RAN it, overwriting the provisional name the person in the room had
#: just given the conversation (`engine._not_offered`'s own docstring).
#:
#: Written as a sentence the model can act on, because the loop continues and
#: it answers without the tool.
NOT_ON_OWN_TURN = (
    "`{name}` is not available on a turn the robot started itself. Nothing "
    "was done. Think, look and search; anything that changes the world waits "
    "for a turn somebody asked for."
)

#: **BRIEF 597 (DECISION 214): ITS OWN THINKING MAY NOTE AND KEEP.** His
#: words: "I think it should be both able to note curiosities and save facts
#: it works out on its own - given that they can be revised later". On an
#: inner-life pass (`ToolContext.turn_source`, `states.ROBOT_TURN_SOURCES`'s
#: name for it, held equal by test) these two pass the wall and NOTHING ELSE
#: does: `deep_think`, `task` and every other writer stay refused there (the
#: inner voice never proposes action, decision of 2026-10-14), and every
#: other robot-started turn is refused all of them as before. The tool list
#: and the sealed prefix are untouched; only the guard's answer changes. A
#: fact kept so is the robot's own thought (`memory.remember_fact`).
INNER_LIFE_SOURCE = "inner_life"
INNER_LIFE_WRITES: frozenset[str] = frozenset({"note_curiosity", "remember_fact"})


def refused_on_own_turn(tool: Tool, turn_source: str | None) -> bool:
    """BRIEF 597: would `execute` refuse `tool` on a read-only turn from
    `turn_source`? The one answer the wall and the turn's line both read."""
    if tool.read_only:
        return False
    return not (turn_source == INNER_LIFE_SOURCE and tool.name in INNER_LIFE_WRITES)


#: **BRIEF 512: THE READ-ONLY TURN IS TOLD, IN ITS TAIL, WHAT WILL BE REFUSED.**
#: The offer stays the full list (decision 70: the list is the head of the
#: prompt, and a shorter list is a second prefix family), so the model on a
#: turn the robot started itself was shown `remember_fact` and
#: `note_curiosity` and called them: 31 refusals on 2026-11-15..17, every one
#: an inner-life pass. This line names the tools that would be refused, and it
#: rides the turn's directive, past the sealed prefix, so the head stays
#: byte-identical to his. The guard above stays the wall.
READ_ONLY_TURN_LINE = (
    "On this turn, which the robot started itself, these tools are refused "
    "and do nothing if called: {names}. Do not call them."
)

#: **One second**: the threshold above which a tool is announced before it
#: runs (task 12, closing addition 3, and the rule it implements).
#: `docs/rules/archive/tools-rrrobot-2026-09-06.md` line 85 carries it from
#: `workspace-engines/AGENTS.md:162` -- "**Before any tool call that may take
#: more than ~1s** (web search/fetch, exec, multiple reads, skill or camera
#: calls), always emit one short line of visible text first" -- and
#: `prompts/TOOLS.md` ("Voice placeholders before tool calls") repeats it to
#: the model with the same number and the same four tools. So the number is
#: not chosen here; it is the rule's, and `Tool.expected_s` is measured
#: against it.
SLOW_TOOL_S = 1.0

#: What a slow tool says when it declares no line of its own. The rules give
#: three examples -- "Let me take a look", "Give me a sec", "One moment,
#: checking" -- and every core tool names the one that fits it; this is the
#: backstop for a tool that did not, an integration family's above all, and it
#: is the most neutral of the three.
DEFAULT_PLACEHOLDER = "One moment."


#: ===================================================================
#: TASK 221: ONE LEDGER ROW PER TOOL CALL.
#: ===================================================================


def _error_class(text: str) -> str:
    """The leading `ClassName` of a `"ClassName: message"` string, or `""`.

    **THE CLASS AND NEVER THE MESSAGE.** A message carries whatever the
    exception carried -- a path, a host, an argument, in the Roon case a
    search query that is Ryan's own words -- and this row is a service record.
    The token is returned only if it LOOKS like an exception class
    (identifier, initial capital), so a free-text refusal cannot smuggle its
    first word in as a class name.
    """
    head, sep, _ = text.partition(": ")
    if not sep or not head.isidentifier() or not head[:1].isupper():
        return ""
    return head


def _body_refusal(result: Any) -> str | None:
    """`""` or a class name when the RESULT body says the call did not do it.

    **A TOOL THAT RETURNS `{"ok": false}` HAS NOT SUCCEEDED, AND THE REGISTRY'S
    OWN `ok` CANNOT SEE IT.** `ToolResult.ok` is "the executor did not raise",
    which is exactly what the Roon tools did for a month: `_refusal` turns
    every `AttributeError` into a well-formed `{"ok": false, "error":
    "AttributeError: ..."}` body and returns it, so the registry saw a clean
    success on a tool that could never work. A row built on `res.ok` alone
    would have recorded those calls as fine -- the instrument agreeing with
    the defect. This reads the body the model reads.
    """
    if not isinstance(result, Mapping) or result.get("ok") is not False:
        return None
    return _error_class(str(result.get("error") or ""))


def _body_reason(result: Any) -> str:
    """Our own refusal reason, only if it is a SLUG.

    A tool that returns prose under `reason` contributes nothing rather than
    smuggling a sentence -- and a sentence is where a zone name, a path or a
    search query would ride into a service record.
    """
    if not isinstance(result, Mapping):
        return ""
    value = result.get(rk.TOOL_CALL_REASON)
    return value if isinstance(value, str) and re.match(
        rk.TOOL_CALL_REASON_RE, value) else ""


def _body_flag(result: Any, key: str) -> bool:
    """A BOOLEAN the executor set under `key`, and nothing else. 287.

    `is True` and not truth: an executor that answered `"yes"`, `1` or a
    COUNT under this name would otherwise be recorded as a flag it never
    set, which is the second-speller fault with the row as the second
    speller. A tool that sets nothing reads `False`, which is the honest
    answer and not a missing value.
    """
    return isinstance(result, Mapping) and result.get(key) is True


#: BRIEF 741b (1): where an executor hands the registry the rows its read
#: returned (`rk.TOOL_CALL_RETURNED`). Taken off the result before the model
#: or the `tool_calls` row sees it: ids are the census's, not the model's.
RETURNED_RESULT_KEY = "_returned"


def returned_refs(refs: Any) -> list[dict[str, Any]]:
    """BRIEF 741b (1): the well-formed refs of `refs`, first-seen order, none
    twice, at most `rk.TOOL_CALL_RETURNED_MAX`: `{table, id, standing}` with a
    table and a standing of the declared sets and an integer id. PURE."""
    out: list[dict[str, Any]] = []
    for ref in refs or ():
        if not isinstance(ref, Mapping):
            continue
        table, ident, standing = ref.get("table"), ref.get("id"), ref.get("standing")
        if (table not in rk.TOOL_CALL_RETURNED_TABLES
                or standing not in rk.TOOL_CALL_RETURNED_STANDINGS
                or isinstance(ident, bool) or not isinstance(ident, int)):
            continue
        item = {"table": str(table), "id": int(ident), "standing": str(standing)}
        if item not in out:
            out.append(item)
        if len(out) >= rk.TOOL_CALL_RETURNED_MAX:
            break
    return out


def _take_returned(result: Any) -> tuple[Any, tuple[Any, ...]]:
    """BRIEF 741b (1): `(result without RETURNED_RESULT_KEY, the refs)`."""
    if not isinstance(result, Mapping) or RETURNED_RESULT_KEY not in result:
        return result, ()
    refs = result.get(RETURNED_RESULT_KEY)
    body = {k: v for k, v in result.items() if k != RETURNED_RESULT_KEY}
    return body, tuple(refs) if isinstance(refs, (list, tuple)) else ()


def _record_tool_call(ctx: ToolContext, tool: Tool, res: ToolResult) -> None:
    """One `ledger` row for this call. Never raises into the turn.

    **THE POPULATION IS EVERY CALL THAT NAMED A REAL TOOL**, successes,
    refusals, timeouts and read-only refusals alike -- said here because a
    census needs its denominator and "tool calls" could mean three things. A
    name no tool answers to writes nothing (there is no family to file it
    under, and the model's spelling mistakes are not tool failures).

    **ARGUMENT KEYS, SORTED, NEVER VALUES**, for the reason `row_keys` gives:
    a query is Ryan's words and this row is a service record.
    """
    store = getattr(ctx, "store", None)
    if store is None:
        return
    try:
        body_class = _body_refusal(res.result)
        ok = res.ok and body_class is None
        if res.error:
            error_class = _error_class(res.error) or (
                "Timeout" if res.timed_out else "ToolError")
        elif body_class is not None:
            error_class = body_class or "Refused"
        else:
            error_class = ""
        args = res.arguments if isinstance(res.arguments, Mapping) else {}
        store.append("ledger", {
            "source": rk.TOOL_CALL_SOURCE,
            "json": {
                "event": rk.TOOL_CALL_EVENT,
                rk.TOOL_CALL_FAMILY: str(tool.family or ""),
                rk.TOOL_CALL_NAME: str(tool.name),
                rk.TOOL_CALL_OK: bool(ok),
                rk.TOOL_CALL_ERROR_CLASS: error_class,
                rk.TOOL_CALL_REASON: _body_reason(res.result),
                rk.TOOL_CALL_MS: int(res.ms),
                rk.TOOL_CALL_ARG_KEYS: sorted(str(k) for k in args),
                rk.TOOL_CALL_RUN_ID: str(getattr(ctx, "run_id", "") or ""),
                "session_id": str(getattr(ctx, "session_id", "") or ""),
                #: 287: whether the executor had to read its service a second
                #: time. A `ms` of 2,900 is a slow call; a `ms` of 2,900 with
                #: this True is a call that was ABANDONED at 2.5 s and only
                #: answered on the re-read, which is the ceiling being
                #: approached and is countable before it is reached.
                rk.TOOL_CALL_BROWSE_RETRIED: _body_flag(
                    res.result, rk.TOOL_CALL_BROWSE_RETRIED),
                #: BRIEF 741b (1): the rows a read returned, ids and standings.
                rk.TOOL_CALL_RETURNED: returned_refs(res.returned),
            },
        },
        #: **256 STEP 3a: THIS KEYWORD WAS MISSING AND EVERY ROW WAS LOST.**
        #: `Store.append` declares `*, writer: str` -- keyword-only and
        #: required -- so this call raised `TypeError` on every tool call
        #: ever made, the handler below swallowed it, and `tool_call` rows
        #: read 0 of 0 for every source for all time across eleven tools.
        #: Brief 256 step 1 was written against this instrument.
        #:
        #: **IT WAS LOGGED, AT WARNING, 30 TIMES OUT OF 30, AND THAT IS THE
        #: FINDING.** This row exists to cure CLAUDE.md's fail-open family --
        #: "a degradation whose only symptom is an absence" -- and the cure
        #: this file's own docstring states for that family is "the path
        #: writes a row or a counter a census can read". The instrument was
        #: itself fail-open with nothing behind it but a log line, which is
        #: the very thing it was built to replace. The handler stays (an
        #: instrument must never cost the turn); what changes is that the
        #: call it guards now works.
        writer="brain.tools.registry")
    except Exception:  # noqa: BLE001 - an instrument never costs the turn
        log.warning("the tool_call row for %s was not written", tool.name,
                    exc_info=True)


@dataclasses.dataclass(frozen=True, slots=True)
class ToolContext:
    """What an executor is handed besides its arguments.

    Small on purpose: the store and the gateway are the two capabilities a
    brain tool has, and the session and run ids are what let a tool's own
    writes say which turn asked for them. `timeout_s` is the tool's own
    budget, passed in so an executor that makes a model call can hand it on as
    a `deadline_s` rather than inventing a second number.
    """

    store: Any = None
    gateway: Any = None
    session_id: str = ""
    run_id: str = ""
    tool_name: str = ""
    timeout_s: float = DEFAULT_TOOL_TIMEOUT_S
    #: "I am still working" (task 12, the `deep_think` 6.1 additions). The run
    #: engine passes a callable that re-arms the run's 120 s **inactivity**
    #: watchdog; a tool that makes its own streaming model call ticks it on
    #: every delta, so the outer run sees the inner call's reasoning tokens as
    #: the provider events they are. `None` off the engine (a probe, a test,
    #: a direct call), so every caller of it is `if ctx.progress: ...` or the
    #: `_tick` helper a tool keeps.
    progress: Any = None
    #: TASK 177. True on a turn the robot started itself (`Turn.read_only`),
    #: and the registry refuses any tool whose own `read_only` is false.
    #:
    #: **A DECLARED FIELD AND NOT A `getattr`**, by the brief and by
    #: CLAUDE.md's 2026-10-14 entry: `app.py:2575` handed `Moment` the wrong
    #: object and `getattr(self._rest, "depth", 0.0)` read 0 at every depth
    #: for ever, because the reading that means BROKEN was spelled the same as
    #: the reading that means AWAKE. Here the default False is the LOOSE
    #: direction, so a caller that forgets to set it gets the old behaviour
    #: rather than a silent refusal -- which is why the engine sets it at both
    #: of its `ToolContext` sites and a test asserts the field reaches the
    #: registry from a read-only run.
    read_only: bool = False
    #: BRIEF 406. The asking turn's `turns.source` (`engine._turn_source`):
    #: `voice` or `web` on his conversation, an internal path's name or None
    #: everywhere else. A tool whose cost lands on the turn reads it --
    #: `recall_memory` sizes a whole-day answer by it. None, the default, is
    #: the TIGHT direction: a caller that never sets it is treated as not his
    #: turn, which costs a shorter answer and never a longer prefill.
    turn_source: str | None = None
    #: BRIEF 621: the searches already made for the goal this run's step is
    #: on that came back empty or could not be read (`web.search_key` each),
    #: off the run's `Turn.searched_empty`; `web_search` does not make them
    #: again. Empty on every turn but a goal's reading pass.
    searched_empty: tuple[str, ...] = ()
    #: BRIEF 738 (1): the inner-life pass this run is (`Turn.pass_kind`: the
    #: trigger's kind, "conversation_ended", "quiet_pressure" ...), so a row
    #: its pass writes says which pass wrote it. None on every other turn.
    pass_kind: str | None = None
    #: BRIEF 741b (2): the ledger id of the row the camera armed this pass on
    #: (`Turn.pass_seen`: a scene event, a seen activity), so what the pass
    #: keeps names it among its grounds (`memory.pass_source`). None on every
    #: other turn.
    pass_seen: int | None = None
    #: BRIEF 882: his turn's words as transcribed (`Turn.text`, and
    #: `Turn.text_raw` when a name fixup rewrote it), on a reply to his voice
    #: or web turn that is not read-only; empty on every other run, which is
    #: the TIGHT direction: a tool that acts only on his words finds none.
    his_text: tuple[str, ...] = ()
    #: BRIEF 882: the asking turn's speaker (`Turn.speaker`), for a row's
    #: `who`. None where the turn names nobody.
    speaker: str | None = None
    #: BRIEF 886: rule his turn's silence (`Turn.silence_ruled`), as the
    #: gate's dismissal phrase does; set only where `his_text` is, else None.
    rule_silence: Callable[[str], None] | None = None


#: `registry.py:20`, with the context added: every executor is async, and it
#: takes the parsed arguments object and the call's context.
Executor = Callable[[Mapping[str, Any], ToolContext], Awaitable[Any]]


@dataclasses.dataclass(frozen=True, slots=True)
class Tool:
    """One tool: a name, a schema, an executor, a budget and a family."""

    name: str
    description: str
    parameters: Mapping[str, Any]
    executor: Executor
    timeout_s: float = DEFAULT_TOOL_TIMEOUT_S
    family: str = DEFAULT_FAMILY
    #: **How long this tool is expected to take**, in seconds, at the
    #: measurement that sized it -- not its timeout, which is a ceiling.
    #: `SLOW_TOOL_S` (1.0) is the line the rules draw: a tool above it is
    #: announced before it runs, a tool below it is not
    #: (`docs/rules/archive/tools-rrrobot-2026-09-06.md` line 85, `prompts/TOOLS.md`). 0.0 -- the
    #: default -- is "instant", which is what the three memory writes are: one local
    #: SQLite insert each.
    expected_s: float = 0.0
    #: The spoken line to fall back to when this tool is about to run and the
    #: turn has said NOTHING yet (task 12, the `deep_think` 6.1 additions,
    #: generalised to every slow tool by the closing additions).
    #:
    #: The placeholder is the model's own line and stays so: `prompts/TOOLS.md`
    #: ("Voice placeholders before tool calls") asks for one short varied line
    #: of visible text before any slow call, the engine flushes the held head
    #: as speech the moment a `tool_call` delta arrives, and a run that already
    #: emitted a delta never uses this. It is the dead-air backstop for the
    #: turn that opens straight into a slow tool with no lead at all -- which
    #: is what turn 6 of task 12 Part E did. Empty for every tool that returns
    #: fast enough not to need one; a slow tool that leaves it empty gets
    #: `DEFAULT_PLACEHOLDER` rather than silence (`spoken_placeholder`).
    placeholder: str = ""
    #: Safe for the read-only surface (`REWRITE-PLAN.md:471-472`). A tool that
    #: writes anything -- the store, the body, an integration's device -- is
    #: not read-only, and the flag is False by default so a new tool is never
    #: read-only by omission.
    read_only: bool = False

    @property
    def announced(self) -> bool:
        """Does the robot say something before this tool runs?

        The rule, verbatim (`docs/rules/archive/tools-rrrobot-2026-09-06.md` line 85): "Before any
        tool call that may take more than ~1s ... always emit one short line of
        visible text first". So the registry decides by `expected_s`, not by
        whether someone remembered to write a `placeholder` -- and a tool that
        declares a line is announced whatever it claims to cost, because
        declaring one is a statement that it is slow.
        """
        return self.expected_s > SLOW_TOOL_S or bool(self.placeholder.strip())

    @property
    def spoken_placeholder(self) -> str:
        """The line the engine speaks for this tool, or `""` for a fast one.

        The model's own lead still wins: the engine speaks this only when the
        turn has emitted nothing at all by the time the tool runs
        (`RunEngine._speak_placeholder`). This is the backstop, and the fixed
        text is the backstop's backstop.
        """
        if not self.announced:
            return ""
        return self.placeholder.strip() or DEFAULT_PLACEHOLDER

    def spec(self) -> dict[str, Any]:
        """The OpenAI function definition (`registry.py:56-58`)."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": dict(self.parameters),
            },
        }


@dataclasses.dataclass(frozen=True, slots=True)
class ToolResult:
    """One executed call, as the loop stores it and as the model reads it.

    `result` is whatever the executor returned (or the `{"error": ...}` body
    that replaced it), `error` is `None` on success and the message otherwise,
    and `ms` is the wall clock the call spent -- the three columns
    `docs/contracts/store.md` gives `tool_calls` beyond the name and the
    arguments.
    """

    name: str
    arguments: Any
    result: Any
    ms: int
    error: str | None = None
    #: True when `error` is the tool's own `timeout_s` and not the executor's
    #: own failure. Ledger and console only; the model sees the message.
    timed_out: bool = False
    #: TASK 177. True when the call was refused because the tool changes the
    #: world and the turn was one the robot started itself. A FLAG AND NOT A
    #: STRING MATCH ON THE MESSAGE: the per-turn counter is read off this, and
    #: a counter that greps its own error text breaks the day the wording is
    #: improved (CLAUDE.md's "a reader and a writer share the key as one
    #: constant, never as two strings").
    refused_read_only: bool = False
    #: BRIEF 741b (1): the rows a read returned (`RETURNED_RESULT_KEY`), for
    #: the call's ledger row alone.
    returned: tuple[Any, ...] = ()

    @property
    def ok(self) -> bool:
        return self.error is None

    def content(self) -> str:
        """The `tool` message body (`engine.py:1715-1718`, `cortex_resident.py:51-53`).

        A string result passes through unquoted -- a tool that returns prose
        should not hand the model a JSON string literal to unwrap -- and
        anything else is `json.dumps`ed. A result that will not serialise is
        `repr`ed rather than raising: this is the last place an exception could
        still reach the emit path.
        """
        if isinstance(self.result, str):
            return self.result
        try:
            return json.dumps(self.result)
        except (TypeError, ValueError):
            return json.dumps({"error": f"result of {self.name} is not JSON: {self.result!r}"})


def error_result(name: str, message: str, *, ms: int = 0, timed_out: bool = False,
                 arguments: Any = None, refused_read_only: bool = False) -> ToolResult:
    """The one shape an error takes: a result body, never an exception."""
    return ToolResult(
        name=name,
        arguments=arguments,
        result={"error": message},
        ms=ms,
        error=message,
        timed_out=timed_out,
        refused_read_only=refused_read_only,
    )


def parse_arguments(arguments_json: str) -> tuple[Any, str | None]:
    """The model's `arguments` string to an object. Never raises.

    Returns `(arguments, error)`. An empty string is `{}` -- a no-argument
    tool's call often arrives with nothing at all -- and anything that is not
    JSON is an error the model is told about, because the model is the only
    thing that can fix it.
    """
    raw = (arguments_json or "").strip()
    if not raw:
        return {}, None
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        return raw, f"arguments are not JSON ({exc})"
    if not isinstance(parsed, Mapping):
        return parsed, f"arguments are JSON but not an object: {type(parsed).__name__}"
    return parsed, None


class ToolRegistry:
    """Name to tool, grouped by family, mutated at runtime by integrations.

    Not thread-safe and not meant to be: everything here runs on the brain's
    event loop, and every mutation is a plain dict swap that cannot be
    observed half-done by a coroutine that does not await.
    """

    def __init__(self, tools: Iterable[Tool] = ()) -> None:
        self._tools: dict[str, Tool] = {}
        self._families: dict[str, tuple[str, ...]] = {}
        #: Called with the family name after every mutation that changed what
        #: is registered (task 12, closing addition 1). The brain subscribes
        #: `Brain._on_tools_changed`, because the chat template renders the
        #: tool definitions at the HEAD of the system message: a family that
        #: arrives or leaves moves the whole aligned prefix, not its tail.
        self._watchers: list[Callable[[str], None]] = []
        by_family: dict[str, list[Tool]] = {}
        for tool in tools:
            by_family.setdefault(tool.family, []).append(tool)
        for family, members in by_family.items():
            self.register_family(family, members)

    # ------------------------------------------------------------ watchers

    def subscribe(self, watcher: Callable[[str], None]) -> Callable[[], None]:
        """Call `watcher(family)` after every change. Returns an unsubscribe.

        Subscribed AFTER the core families are registered and the prefix is
        aligned, so the startup registrations -- which the alignment counts
        itself -- do not each schedule a realign of the seal they are already
        inside.
        """
        self._watchers.append(watcher)

        def unsubscribe() -> None:
            with contextlib.suppress(ValueError):
                self._watchers.remove(watcher)

        return unsubscribe

    def _notify(self, family: str) -> None:
        """Never raises. A watcher is an observer of the registry, and a
        mutation that failed because an observer did would leave an
        integration probe holding an exception it cannot act on."""
        for watcher in list(self._watchers):
            try:
                watcher(family)
            except Exception:  # noqa: BLE001 - see the docstring
                log.exception("tools: a registry watcher raised for family %s", family)

    # ---------------------------------------------------------- registration

    def register_family(self, family: str, tools: Iterable[Tool]) -> None:
        """Register (or replace) a whole family. The integration's call.

        Replacing is wholesale: a family that comes back with fewer tools than
        it had leaves none of the old ones behind. A name already owned by a
        *different* family raises -- that is a wiring bug at start, not a
        runtime condition, and the alternative (RRRobot's last-write-wins,
        `registry.py:36-37`) hides one family shadowing another's tool.
        """
        members = list(tools)
        for tool in members:
            if tool.family != family:
                raise ValueError(
                    f"tool {tool.name!r} declares family {tool.family!r} "
                    f"but is being registered under {family!r}"
                )
            owner = self._tools.get(tool.name)
            if owner is not None and owner.family != family:
                raise ValueError(
                    f"tool {tool.name!r} is already registered by family {owner.family!r}"
                )
        # `_withdraw`, not `withdraw_family`: the watchers must not see the
        # half-applied registry between the old family leaving and the new one
        # arriving. A replacement is ONE change, and on the common case -- a
        # healthy integration re-probing on its 600 s timer with the same tools
        # -- it is no change at all, which is what keeps `Brain._on_tools_
        # changed` from re-aligning the prefix on every probe. (That timer was
        # the 10 s retry floor until 2026-10-14, when a working integration
        # turned out to be polled six times a minute; this guard is why that
        # cost only requests and not realigns.)
        self._withdraw(family)
        for tool in members:
            self._tools[tool.name] = tool
        self._families[family] = tuple(tool.name for tool in members)
        log.info(
            "tools: family %s registered with %d tool(s): %s",
            family,
            len(members),
            ", ".join(tool.name for tool in members) or "-",
        )
        self._notify(family)

    def withdraw_family(self, family: str) -> None:
        """Remove a family. Safe at any moment, including mid-turn.

        `REWRITE-PLAN.md:494-496`, the integration shape: a family is
        "registered only while reachable". The turn's function definitions
        were rendered before this call, so the model may still ask for a tool
        that has just gone -- `execute` answers that with `unknown tool`,
        which is a fact the model can narrate ("music control unavailable")
        rather than an exception in the emit path.
        """
        if self._withdraw(family):
            self._notify(family)

    def _withdraw(self, family: str) -> tuple[str, ...]:
        """The removal itself, without the watchers. Returns what it removed."""
        names = self._families.pop(family, ())
        if not names:
            return ()
        for name in names:
            if self._tools.get(name) is not None and self._tools[name].family == family:
                del self._tools[name]
        log.info("tools: family %s withdrawn (%s)", family, ", ".join(names))
        return names

    # ------------------------------------------------------------- rendering

    def specs(self, *, read_only: bool = False) -> list[dict[str, Any]] | None:
        """The turn's function definitions, or `None` when there are none.

        `None` and not `[]` (`registry.py:51-52`): the gateway omits the
        `tools` field entirely for a falsy value, and "the request carries no
        `tools`" is a different thing from "the request offers zero tools".

        `read_only=True` is the inner-voice proposer's surface.
        """
        tools = [t for t in self._tools.values() if t.read_only or not read_only]
        if not tools:
            return None
        return [tool.spec() for tool in sorted(tools, key=lambda t: t.name)]

    def refused_on_read_only(self, *, turn_source: str | None = None) -> list[str]:
        """BRIEF 512: the names `execute` would refuse on a read-only turn.

        Derived from each tool's own `read_only`, the same field the wall
        reads, so the line a read-only turn is told and the refusal it would
        meet cannot name different tools. BRIEF 597: by the same
        `refused_on_own_turn` the wall asks, for the turn's own source.
        """
        return sorted(t.name for t in self._tools.values()
                      if refused_on_own_turn(t, turn_source))

    # ------------------------------------------------------------- execution

    async def execute(
        self, name: str, arguments_json: str, context: ToolContext | None = None
    ) -> ToolResult:
        """Run one call under the tool's own timeout. **Never raises.**

        Four ways this returns an error result and no other way to fail:
        the name is not here (a withdrawn family, or a hallucinated tool --
        both are real, see `bench/12/partB/02-finish-reason-tool-calls-probe.txt`),
        the arguments are not a JSON object, the executor raised, or the
        executor outlived `timeout_s`.

        The one exception that is re-raised is a `CancelledError` that is not
        this timeout's: the run being aborted or the process shutting down is
        not a tool result, and swallowing it would leave the drive task
        running after `abort` cancelled it.
        """
        tool = self._tools.get(name)
        if tool is None:
            #: NO ROW: there is no tool, so there is no family to file it
            #: under and no call was made. A row here would count the model's
            #: spelling mistakes as tool failures.
            return error_result(name, UNKNOWN_TOOL.format(name=name))
        #: TASK 177, AND IT IS BEFORE THE ARGUMENTS ARE PARSED ON PURPOSE: a
        #: call that may not run at all is refused for the reason that
        #: matters, not for the shape of arguments nobody will read. This is
        #: the wall the read-only guarantee now stands on -- the offer is the
        #: full list from this task, so a filter on the OFFER would guarantee
        #: nothing, and the 2026-09-12 enrolment overwrite is the night that
        #: proves the offer never was the wall.
        own = context or ToolContext()
        #: BRIEF 597: an inner-life pass may note a curiosity and keep a fact
        #: it worked out (`refused_on_own_turn`); nothing else changes here.
        if own.read_only and refused_on_own_turn(tool, own.turn_source):
            #: BRIEF 595: INFO, NOT WARNING. Every refusal on gx10-1 from
            #: 11-17 to 11-22 (26) was the robot's own inner-life pass, none a
            #: turn he addressed: the rule working, not a fault. The offer
            #: cannot shrink to hide the tool -- the list is the prompt's head
            #: (decision 70, `turn-latency-invariants.md`) -- so the line is
            #: quiet instead, and the row below still counts it.
            log.info("tool %s refused: a read-only turn may not change the world", name)
            refused = error_result(
                name, NOT_ON_OWN_TURN.format(name=name), refused_read_only=True
            )
            #: RECORDED (221). It named a real tool and did not run, which is a
            #: thing a census about this tool wants to count; leaving it out
            #: would make "calls" mean two populations one line apart.
            _record_tool_call(context or ToolContext(), tool, refused)
            return refused
        arguments, bad = parse_arguments(arguments_json)
        if bad is not None:
            unparsed = error_result(name, bad, arguments=arguments)
            _record_tool_call(context or ToolContext(), tool, unparsed)
            return unparsed
        #: **320: THE CLOSED SCHEMA, ENFORCED.** See `UNKNOWN_ARGUMENT`. The
        #: refusal is a result the model can fix, like every other failure
        #: here, and it is RECORDED for 221's reason: the call named a real
        #: tool and did not run, which is a thing a census about this tool
        #: wants to count.
        undeclared = unknown_arguments(arguments, tool.parameters)
        if undeclared:
            log.info("tool %s refused: %s", name, undeclared)
            refused_args = error_result(name, undeclared, arguments=arguments)
            _record_tool_call(context or ToolContext(), tool, refused_args)
            return refused_args
        ctx = dataclasses.replace(
            context or ToolContext(), tool_name=name, timeout_s=tool.timeout_s
        )
        started = time.monotonic()

        def elapsed() -> int:
            return int((time.monotonic() - started) * 1000)

        def record(res: ToolResult) -> ToolResult:
            _record_tool_call(ctx, tool, res)
            return res

        try:
            result = await asyncio.wait_for(tool.executor(arguments, ctx), tool.timeout_s)
        except TimeoutError:
            # `asyncio.TimeoutError` is `TimeoutError` on 3.11+. The executor's
            # task has been cancelled by `wait_for` already.
            message = f"{name} timed out after {tool.timeout_s:g} s"
            log.warning("tool %s timed out after %.3g s", name, tool.timeout_s)
            return record(error_result(name, message, ms=elapsed(),
                                       timed_out=True, arguments=arguments))
        except asyncio.CancelledError:
            # Not ours: the run was aborted or the loop is closing.
            raise
        except Exception as exc:  # noqa: BLE001 - registry.py:64-67, the whole point
            message = f"{type(exc).__name__}: {exc}"
            log.warning("tool %s raised", name, exc_info=True)
            return record(error_result(name, message, ms=elapsed(),
                                       arguments=arguments))
        result, returned = _take_returned(result)
        return record(ToolResult(name=name, arguments=arguments, result=result,
                                 ms=elapsed(), returned=returned))

    # --------------------------------------------------------------- reading

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._tools))

    def families(self) -> tuple[str, ...]:
        return tuple(sorted(self._families))

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)

    def __iter__(self):
        return iter(sorted(self._tools.values(), key=lambda t: t.name))
