# Task 12 results: brain slice 3, tools, the tool loop, and integrations

Brief: `docs/tasks/12-brain-slice-3-tools-and-integrations.md`.
Box: `gx10-1`. Raw material under `bench/12/`.

## Part A

**Done 2026-09-06, 14:30–15:05 UTC.** Output: `docs/rules/tools.md`.

### What was read, and at which commit

RRRobot at `fae7481` (2026-07-10), read-only. The tree was extracted with
`git archive` into the session scratchpad and read there; nothing in
`/home/ryan/Repos/RRRobot` was modified, committed or pushed, and no branch or
worktree was created in it.

Files read at that commit:

- `brain/reachyd/tools/` — `__init__.py`, `registry.py`, `camera.py`,
  `deep_think.py`, `memory_tools.py`, `web.py`, `wrappers.py`,
  `mcp_server.py`, `qmd_daemon.py` (1,091 lines total).
- `brain/reachyd/turn/engine.py` (the loop, `_exec_tool`, `_tool_specs`, the
  message helpers), `brain/reachyd/turn/stack.py:150-194` (the wiring),
  `brain/reachyd/turn/session.py` (the `tool_calls` table and
  `record_tool_call`).
- `brain/reachyd/providers/cortex_resident.py` (the second, live tool loop),
  and the `drives_tool_loop` declarations in `resident.py` and
  `dual_resident.py`.
- `brain/reachyd/config.py` (the env key names the tools read).
- `brain/pyproject.toml` (the `ddgs` dependency line).
- `workspace-engines/AGENTS.md` (the tool mandate and the spoken-placeholder
  rule), `workspace-engines/TOOLS.md`,
  `workspace-engines/skills/home-assistant/scripts/ha.sh` and `SKILL.md`,
  `workspace-engines/skills/roon/scripts/roon_cli.py` and `roon.sh`.

In this repo: `REWRITE-PLAN.md` 6.1 and 6.4, `DESIGN-SUMMARY.md:462-468`,
`docs/rules/brain-core.md` (in full, for format and discipline),
`docs/contracts/model-gateway.md`, `docs/contracts/store.md`,
`docs/contracts/body-protocol-v1.md` 4.4, `docs/contracts/console-api.md`,
`docs/results/07-phase2-box-kickoff.md` (the Pi debug API inventory),
`deploy/brain.env.example`.

### The command list

```
git -C /home/ryan/Repos/RRRobot archive fae7481 | tar -x -C $SCRATCH/rrrobot-fae7481
git -C /home/ryan/Repos/RRRobot log --format='%h %ad %s' --date=short fae7481 -- brain/reachyd/tools/
git -C /home/ryan/Repos/RRRobot log --format='%h %ad %s' --date=short fae7481 -- brain/reachyd/tools/<each file>
git -C /home/ryan/Repos/RRRobot log -1 --format='%h %ad%n%s%n%n%b' --date=short <d974a34 2e60673 0171643 44d8620 e3d39eb 03917a3 bd98a6f>
git -C /home/ryan/Repos/RRRobot log --format='...' -S'<deep_think|memory_write|remember_fact|mark_moment|recall_episodic|roon|web_search|MAX_TOOL_ITERS|drives_tool_loop>' fae7481 -- brain/
grep -rn 'registry.add|reg.add\(|\.register\(Tool|build_registry|ToolRegistry\(' $SCRATCH/rrrobot-fae7481 --include=*.py
grep -rn 'note_curiosity' $SCRATCH/rrrobot-fae7481          # no hits
stat -c '%n %a %U:%G %s bytes %y' ~/.config/hexapod/integrations.env   # No such file or directory
stat -c '%n %a %s' /etc/hexapod/brain.env ~/.config/hexapod/*.env      # existence only, never read
curl -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health   # tier-a 200
curl -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/health   # tier-b 200
command -v qmd node people episodic claude
curl -s -m 6 -o /dev/null -w '%{http_code}' https://duckduckgo.com/ https://example.com/
```

Nothing was addressed to the robot: no packet left this box for `10.0.0.43`.
No secret file was opened; `integrations.env`, `brain.env` and
`robot-secrets.env` were tested for existence with `stat` only.

### The tally

Sixteen tools are registered by `build_registry`, across five modules, plus
two subsystems that register no tool.

| | count |
|---|---|
| tools registered | 16 |
| carry | 2 (`web_fetch`, `web_search`) |
| re-derive | 12 |
| drop | 2 (`lcm_expand_query`, `memory_get`) |
| subsystems dropped by the plan | 2 (the stdio MCP server, the qmd daemon) |
| discrepancies with the plan or the brief | 9 (T1–T9) |
| items not found | 6 |

By family, as the rewrite will hold them: camera 1, deep_think 1, memory 8,
web 2, integrations 3 (`home_assistant`, `roon`, `briefing`), perception 1
(`face`, a later slice).

### What could not be traced

- **Whether the Pi debug API answers today.** The brief asked to confirm
  `camera/latest.jpg` now that the app runs. Task 07 recorded connection
  refused on all six `:8765` routes; no result since has re-probed it, and
  this task sends nothing to the robot. Part C has to establish it.
- **`note_curiosity`.** Named by `REWRITE-PLAN.md:691` as one of the three
  model-facing writes, but no tool of that name exists in RRRobot at
  `fae7481`. It is designed in this slice, not ported.
- **Recorded reasons for most constants.** `MAX_TOOL_ITERS = 8`, every
  executor timeout, and every size cap carry no derivation in a comment,
  design doc or commit body; the four introducing commits have empty bodies.
  Listed individually in `docs/rules/tools.md` section 11.

## Part B: the registry and the loop

**Done 2026-09-06, 15:00–15:21 UTC.** Code: `brain/src/brain/tools/`,
`brain/src/brain/turn/engine.py`, `brain/src/brain/turn/turns.py`,
`brain/src/brain/app.py`. Tests: `tests/rules/test_tool_loop.py` and three
additions to `tests/contract/test_model_gateway.py`. Raw material:
`bench/12/partB/`.

Nothing was restarted. `brain.service` and both engine units are the ones
that were running when Part A finished; this part sent five small requests to
Tier A and wrote no file outside the repo.

### 1. The registry, `brain/src/brain/tools/registry.py`

```python
@dataclass(frozen=True, slots=True)
class ToolContext:
    store: Any = None; gateway: Any = None
    session_id: str = ""; run_id: str = ""
    tool_name: str = ""; timeout_s: float = DEFAULT_TOOL_TIMEOUT_S

Executor = Callable[[Mapping[str, Any], ToolContext], Awaitable[Any]]

@dataclass(frozen=True, slots=True)
class Tool:
    name: str; description: str; parameters: Mapping[str, Any]
    executor: Executor
    timeout_s: float = DEFAULT_TOOL_TIMEOUT_S     # 10.0
    family: str = DEFAULT_FAMILY                  # "core"
    read_only: bool = False
    def spec(self) -> dict[str, Any]: ...         # the OpenAI function definition

@dataclass(frozen=True, slots=True)
class ToolResult:
    name: str; arguments: Any; result: Any; ms: int
    error: str | None = None; timed_out: bool = False
    @property
    def ok(self) -> bool: ...
    def content(self) -> str: ...                 # the `tool` message body

class ToolRegistry:
    def __init__(self, tools: Iterable[Tool] = ()) -> None
    def register_family(self, family: str, tools: Iterable[Tool]) -> None
    def withdraw_family(self, family: str) -> None
    def specs(self, *, read_only: bool = False) -> list[dict] | None
    async def execute(self, name, arguments_json, context=None) -> ToolResult
    def get(self, name) -> Tool | None
    def names(self) -> tuple[str, ...]
    def families(self) -> tuple[str, ...]
    # __contains__, __len__, __iter__

def error_result(name, message, *, ms=0, timed_out=False, arguments=None) -> ToolResult
def parse_arguments(arguments_json: str) -> tuple[Any, str | None]
```

Carried verbatim in behaviour from RRRobot's 68-line `registry.py`, each with
its citation in the module docstring: OpenAI function definitions from
`registry.py:56-58`; `None` and not `[]` for an empty registry
(`registry.py:51-52`); `unknown tool: <name>` as a result
(`registry.py:62-63`); and "Executors NEVER raise into the stream"
(`registry.py:7-8`, the 2026-06-09 initial commit).

Four things are new and are marked as such in the code:

- **`timeout_s` per tool, enforced in `execute` with `asyncio.wait_for`**
  (T3). It is on the registry side of the boundary, not in the turn engine, so
  everything that reaches an executor -- the loop, a Part D probe, a test --
  is bounded by one piece of code. The brief puts the `wait_for` "in the
  loop"; this is the same enforcement one call deeper, and the loop's own test
  asserts a timing-out tool through the engine.
- **`family` as one string, with `register_family` / `withdraw_family` as the
  whole mutation API** (T9). Registering a family replaces it wholesale;
  withdrawing one that is not there is a no-op, because the Part D probe will
  call it on every failure including the first.
- **`read_only`**, `specs(read_only=True)` for the inner-voice proposer's
  surface (`REWRITE-PLAN.md:471-472`).
- **The context object.** RRRobot's executors are `Callable[[dict],
  Awaitable[Any]]` reaching the store through closures; here an executor gets
  the parsed arguments *and* `ToolContext`, so a tool can write a row that
  says which run asked for it.

One deliberate departure from RRRobot's registry: registration is **not**
last-write-wins. `registry.py:36-37` lets one family silently shadow
another's tool; `register_family` raises `ValueError` when a name is already
owned by a different family. That is a wiring bug at start, not a runtime
condition, and Parts C and D are about to register five families.

### 2. The loop, `brain/src/brain/turn/engine.py`

`RunEngine(..., tools=registry, max_tool_iterations=8)`. Both default to the
pre-slice values (`None`, 8), so a brain with no registry takes the previous
path byte for byte: no `tools` field on any request, no loop, no ledger row.

`_stream` is now the loop and the three streaming shapes moved intact into
`_stream_once`:

1. `_tool_specs()` renders the turn's function definitions **once**, before
   the first request, and they ride every request of the turn. Neither of
   RRRobot's two loops does this -- one re-computes per stream, the other
   caches at build (`docs/rules/tools.md` section 2) -- and neither is right
   for a family that comes and goes with a probe.
2. Per pass: one request through `_stream_once`; the gateway yields its
   `tool_call` deltas complete at the end of the stream; `_consume` emits the
   contract's `tool_call` frame (4.4, the `k=v` preview) **before** anything
   is executed, flushes the head-hold as speech (`engine.py:1198-1206`, "A
   tool call means this is a WORKING turn"), and queues the call.
3. No calls, or a provider error, or a structural-silence decline: the turn
   is over.
4. Otherwise every call runs under its own `timeout_s`; **one** assistant
   message carrying this pass's text and **all** of the pass's `tool_calls`
   is appended (`cortex_resident.py:168-172`), then one `tool` message per
   result; `tool_calls` rows are written; round again.

**The cap ends in a final assistant turn without tools.** `MAX_TOOL_ITERATIONS
= 8`, one constant (RRRobot has two independent literals). After the eighth
executed iteration the next request is issued with `tools=None`, so the model
must answer with what it has. Both of RRRobot's loops instead fall out of
their `for` and finalize with whatever was already spoken
(`engine.py:1232-1235`, `cortex_resident.py:188`) -- `docs/rules/tools.md` T2,
the rule the plan states and RRRobot never implemented.

**Tool errors are results, never exceptions** (plan 432). Unknown tool,
withdrawn family, executor raised, executor timed out, arguments that are not
a JSON object: five ways to fail and all five reach the model as the `tool`
message body `{"error": ...}` and the run reaches `FINAL`. A *provider* error
still ends the turn as `ERROR`: a dead engine is a run failure, not something
the model can narrate.

**Store writes.** One `tool_calls` row per call with the contract's six
columns, and one `ledger` row per turn that was offered tools,
`source='gateway'`, `event: "tool_loop"`, with `tools_offered`, `iterations`,
`calls`, `ms`, `cap_hit`, `final_no_tools`, `max_iterations`. Both are
best-effort: a store that refuses a row must not cost the turn a tool result
the model is already holding.

#### The migration that was not needed

`docs/contracts/store.md` prescribes `tool_calls(run_id, name, arguments,
result, ms, error)`. `brain/store/schema.sql:83-93` already declares exactly
that and has since `0001`, and the live database carries it:

```
$ python3 -c "import sqlite3; c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True); ..."
CREATE TABLE tool_calls (id INTEGER PRIMARY KEY, ts TEXT NOT NULL,
    writer TEXT NOT NULL, run_id TEXT NOT NULL, name TEXT NOT NULL,
    arguments TEXT, result TEXT, ms INTEGER, error TEXT)
version ('4',)   migrations [(1, 'initial'), (2, 'speaker_epoch_text'), (4, 'recall')]
rows (0,)
```

Read-only (`mode=ro`), 2026-09-06T15:00Z, while `brain.service` held it open
for writing. **So no migration was written and `0005` is still free for Part C
or Part D.** What the columns hold is now frozen in `docs/contracts/store.md`,
"`tool_calls`: what the six columns hold", including the two differences from
RRRobot that T4 records: there is no `session_id` column (it is one join away
on `runs`), and `arguments` is the parsed object rather than the 80-character
console preview -- the preview is still exactly what the body frame carries.

#### The decision on `first_clause_hold`, the live mode

**Rule: a tool call ends the current request normally, the tool runs, and the
continuation after tools resumes on the continuous path.** In
`first_clause_hold` that means request 1 still ends at the first clause and
decode is still held for the first audio chunk; if a later request asks for a
tool, the tool runs and the reply after it streams in one request with no
second hold. Two reasons, both in `_stream`'s docstring: the turn's first
audible clause is already out by the time any tool has run, so a second
four-second hold would land in the middle of a sentence; and the messages now
end in a `tool` message, which `continue_final_message` cannot resume.
`run.bursts` keeps counting across the whole turn, so a `decode_pacing` row
for a turn that used tools counts the post-tool requests too.

One honest consequence: a `tool_call` on an **aborted** request 1 is lost
rather than executed. The gateway assembles tool-call fragments and yields
them when the stream ends, and the abort closes the stream at the clause
boundary before that. It costs nothing in practice, because the model says its
spoken placeholder before the call and the call therefore lands on the
continuation -- which is exactly the shape the live flip probe recorded
(`bench/11/addendum/flip/probe-hold.txt`). Tested:
`test_a_tool_call_in_the_hold_mode_continuation_resumes_with_no_new_hold`.

### 3. The wire-shape check against the live engine

Five small streaming requests to Tier A (`http://127.0.0.1:8000`), nothing
restarted, nothing else touched. Engines were up: `tier-a 200`, `tier-b 200`
at 2026-09-06T15:01:09Z.

```
$ uv run python bench/12/partB/probe_wire_shape.py    | tee bench/12/partB/00-wire-shape-probe.txt
$ uv run python bench/12/partB/probe_continuation.py  | tee bench/12/partB/01-continuation-no-tools-probe.txt
$ uv run python bench/12/partB/probe_finish_reason.py | tee bench/12/partB/02-finish-reason-tool-calls-probe.txt
```

(2026-09-06, 15:01–15:12 UTC. The scripts are frozen next to their output.
They post to `/v1/chat/completions` with `stream: true`,
`stream_options.include_usage`, `priority: 0` and
`chat_template_kwargs.enable_thinking: false`, which is the gateway's own
body.)

**`tools` + `tool_choice: "auto"`, a question that wants the tool** (probe 1):
HTTP 200, `finish_reason: "tool_calls"`, `content` empty, four
`delta.tool_calls` fragments:

```
{"id": "chatcmpl-tool-9fc8bafa7d59bbca", "type": "function", "index": 0,
 "function": {"name": "get_weather"}}
{"index": 0, "function": {"arguments": "{\"place\": \""}}
{"index": 0, "function": {"arguments": "Toronto"}}
{"index": 0, "function": {"arguments": "\"}"}}
```

That is exactly what `gateway._ToolCalls.add` assembles: the opening fragment
carries `id`, `type`, `index` and `function.name` and **no `arguments` key at
all**, and the later ones carry `index` and an `arguments` slice and neither
`id` nor `type`. **The gateway needed no change** -- it has parsed and
assembled `tool_call` deltas since task 08, and `_body` already omits a falsy
`tools`. The live fragments are now pinned as a regression test,
`test_stream_turn_assembles_the_live_fragment_shape`.

`tool_choice` is **not** sent by the brain and is not in
`docs/contracts/model-gateway.md`'s request table. Probe 3 shows why nothing
needs it: with `tools` offered and `tool_choice: "auto"`, a question that
wants no tool answered as plain text with `finish_reason: "stop"`. vLLM's
default for a request with `tools` is `"auto"`, so sending it would be a
second spelling of the same thing.

### 4. The `finish_reason: "tool_calls"` investigation

The flip probe (`bench/11/addendum/flip/probe-hold.txt`, 2026-09-06T14:48:53Z)
recorded request 2 of a `first_clause_hold` turn finishing `tool_calls`, with
a deflection reply ("Let me check the latest weather for you.") and
`completion_tokens: 42` that produced no content deltas. **Result: the brain
was not sending a `tools` field, and it still is not. The engine's tool-call
parser runs anyway.**

What the request carried: `_burst_request` builds a `TurnRequest` with
`tools=None`, and `gateway._body` adds `tools` only `if getattr(req, "tools",
None)`, so a `None` or an empty list produces a body with no `tools` key. Both
halves are now asserted --
`tests/contract/test_model_gateway.py::test_no_tools_means_no_tools_field`
(`None` and `[]` alike) and
`tests/rules/test_tool_loop.py::test_no_tools_means_no_tools_field_on_the_request`
(no registry and an empty registry alike).

Why it happened anyway, in two steps and both reproduced:

1. **The engine parses tool calls whether or not the request offered any.**
   `deploy/tier-a-vllm.service:277-278` runs Tier A with
   `--enable-auto-tool-choice --tool-call-parser qwen3_coder`. Probe 5
   (`02-finish-reason-tool-calls-probe.txt`): one request with **no `tools`
   and no `tool_choice`**, whose system message only *tells* the model it has
   a `get_weather` tool and to emit a placeholder line first. HTTP 200,
   `finish_reason: "tool_calls"`, `content` exactly `'Let me check that.\n\n'`,
   and 16 `tool_calls` fragments for a **`computer_use`** tool that was never
   offered and does not exist. The parser stripped the invented markup out of
   `content` and reported the choice as a tool call.
2. **The prompt is what invites it.** `prompts/TOOLS.md` and
   `prompts/AGENTS.md` are RRRobot copies (`prompts/PROVENANCE.md:23-25`
   says so) that tell the model it has WebSearch, camera, exec and skills, and
   `TOOLS.md:91` is the placeholder rule the deflection reply is quoting
   almost verbatim. Probes 2 and 4 -- the flip probe's own prompt, once fresh
   and once as a `continue_final_message` continuation, both with no tools and
   no such system message -- came back `finish_reason: "stop"` with ordinary
   prose. The variable is the prompt, not the continuation.

Consequences, and what was done about each:

- **Nothing to fix in the gateway or the request builder.** They were already
  right; the two tests above pin it.
- **The engine now logs it.** A `tool_call` delta on a request that offered no
  tools is logged at WARNING with the tool's name, and the contract's
  `tool_call` frame still goes to the body. Before this slice it was silent:
  the run ended `FINAL` with a placeholder for a reply and nothing in the log
  said why.
- **The real fix is the prompt, and it is not Part B's.** Until the bootstrap
  files stop advertising tools this brain does not have, a turn like the flip
  probe's ends with the robot saying "let me check" and then nothing. Once
  Part C registers the camera, memory, deep_think and web families the loop
  answers such a call -- with the tool if it exists, with `unknown tool: X` if
  the model invented it -- and either way the model gets another turn to
  finish the sentence. **Part C should rewrite `prompts/TOOLS.md` against the
  registry it registers**, and the routing table
  `docs/rules/tools.md` extracts from `cortex_resident.py:30-42` is the
  content to keep.

### 5. Tests

`tests/rules/test_tool_loop.py`, 35 tests, all offline: a scripted gateway
that yields one delta list per request, a real SQLite store in `tmp_path` so
the rows are checked against the real schema, a list for a broadcast sink and
`ManualClock`.

| group | what it holds |
|---|---|
| the registry alone (12) | the function-definition shape; `None` for empty; `read_only` narrowing; register and withdraw; two families cannot own one name; argument parsing (5 cases, none of which raise); **every failure is a result** (unknown, raises, times out, bad arguments); the executor gets the arguments and the context; a string result passes through unquoted; a cancellation that is not the timeout's is re-raised |
| the loop (19) | no registry and an empty registry both send no `tools` field; one call runs and the turn continues, with the assistant tool-call message and the `tool` message asserted field for field; two calls in one iteration are one assistant message with unique ids; **the eight-iteration cap with the final tools-free turn** (8 executions, 9 requests, `[True]*8 + [False]`); the cap as a knob; a timing-out tool and a tool that raises (parametrised); a family withdrawn mid-turn; the six `tool_calls` columns; the `tool_loop` ledger row, including on a turn that used no tool; no row without a registry; the `tool_call` frame ordering against the deltas and the execution; a provider error is not a tool result; the specs are rendered once per turn; a registry that raises costs the turn its tools and nothing else |
| `first_clause_hold` (2) | a tool call in the continuation resumes with no new hold and no `continue_final_message`; the hold mode with no registry is unchanged at two requests |

Plus three in `tests/contract/test_model_gateway.py`: the live fragment
shape, and `tools=None` / `tools=[]` both omitting the field (parametrised).

`make lint` clean and `make test` **765 passed** in 25.3 s, against 727 before
this part (`bench/11/addendum/flip/17-make-test.txt`): +38.
`bench/12/partB/03-make-lint-test.txt`.

### 6. Differences from the brief and the contracts

| # | The brief or the contract says | What was built, and why |
|---|---|---|
| B1 | Part B.2: "execute with the tool's timeout via `asyncio.wait_for`" in the loop | The `wait_for` is one call deeper, in `ToolRegistry.execute`, so a Part D probe and a direct call are bounded by the same code as the loop. The loop's behaviour is unchanged and is tested through the engine. |
| B2 | Part B.2: "check `schema.sql` for whether the table exists in the shape the contract states and add migration `0005` if not" | It does, and the live database has it. **No `0005` was written**; the number is still free. Verified read-only against `~/.local/share/hexapod/hexapod.db` while the brain held it open. |
| B3 | `docs/contracts/store.md` gave the six columns but not their contents | Clarified rather than changed: a failed call still has a `result` body, `arguments` is the parsed object and not the console preview, there is no `session_id` column, and the row is written after the call (with the `tool_call` frame keeping the pre-execution audit trail). New subsection in the contract. |
| B4 | `docs/rules/tools.md` section 1: registration is last-write-wins | Not carried. `register_family` raises when a name is already owned by another family. Silent shadowing between five families about to be registered is worth a startup exception. |
| B5 | The brief lists `Tool(..., timeout_s, family, read_only)` | Built as listed, plus `spec()` on the tool and `ToolResult` / `ToolContext` / `parse_arguments` / `error_result` as the executor contract's other half. |
| B6 | The brief: "a `tool_call` inside request 1 or the continuation" of the hold mode | A tool call inside an **aborted** request 1 cannot reach the engine at all -- the gateway yields assembled calls at stream end and the abort closes the stream first. Documented in `_stream` and above rather than worked around; it is the reason the live flip probe's call landed on request 2. |
| B7 | Nothing in the brief about a declined turn that also calls a tool | The loop stops on `structural-silence`: a turn the model declined to speak does not then spend tool calls, and a later iteration's deltas would break "a `silent` run has zero deltas" (contract invariant 4). The `tool_call` frames for that pass have already been broadcast. |
| B8 | The ledger row is described as per-turn | Written for every turn that was **offered** tools, including one that used none, so "the registry was live and the model reached for nothing" is as queryable as "it used four". A turn with no registry writes nothing. |

### 7. Not verified

- **Nothing was exercised against a live engine through the loop.** The
  registry has no tools until Part C, so the five probes above are raw HTTP
  and the loop is tested only against the scripted gateway. Part E is where a
  real tool call goes end to end.
- **The 8-iteration cap has never been reached by a model**, here or in
  RRRobot; the design doc's "confirm 8 is enough" was never confirmed
  (`docs/rules/tools.md` section 2, brain core D14). The number is carried
  from the plan and the cap is now a knob.
- **`BRAIN_TOOL_TIMEOUT_S` is read into `Config` and logged at start but
  nothing consumes it yet** -- it is the default a Part C family will build
  its tools with. `BRAIN_TOOL_MAX_ITERATIONS` is wired through to the engine.
- **The brain was not restarted**, so none of this is running on the robot.
  The installed unit is still task 11's build.

## Part C: the four families

_Not started._

## Part D: integrations

_Not started._

## Part E: on the robot

_Not started._

## Acceptance

_Not started._
