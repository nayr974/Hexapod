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

**Done 2026-09-06, 15:25–16:05 UTC.** Code: `brain/src/brain/tools/config.py`,
`camera.py`, `deep_think.py`, `memory.py`, `web.py`, `families.py` and the
package `__init__.py` — six new modules, no change to `registry.py`'s API.
Prompts: `prompts/TOOLS.md` rewritten, `prompts/AGENTS.md`'s tool passages,
`prompts/PROVENANCE.md`'s divergence note. Dependencies: `ddgs` and `pillow`
into `brain/pyproject.toml` and `uv.lock`. Knobs:
`deploy/brain.env.example`, a new "THE TOOLS" section. Tests:
`tests/rules/test_tools_camera.py`, `_deep_think.py`, `_memory.py`, `_web.py`,
`_families.py`. Raw material: `bench/12/partC/`.

**Nothing was restarted and nothing was installed outside the uv venv.**
`brain.service` and both engine units are the ones Part B left running. What
left this box: one HTTP **GET** of the Pi's camera endpoint (read-only; the
robot was sent nothing else), one DuckDuckGo search, and one HTTPS GET of
`example.com`. What reached Tier A: **eight** `/v1/chat/completions` requests
(two camera describes, five deep_think runs and calibrations, one thinking
length probe) and the `/tokenize` calls of the two prefix measurements. No
secret file was opened, and no row was written to the live store.

### 1. The wiring point, and what Part D has to add

```python
# brain/src/brain/tools/families.py
def register_core_families(
    registry: ToolRegistry, *, store: Any, gateway: Any, config: Any
) -> list[str]
```

`config` is `brain.app.Config`. It returns the family names it registered, in
order — `["camera", "deep_think", "memory", "web"]` when everything is
available — which is what `/health` and the start-up log should say. From
`app.py`:

```python
from .tools import ToolRegistry, register_core_families

registry = ToolRegistry()
families = register_core_families(
    registry, store=self.store, gateway=self.gateway, config=self.config
)
self.engine = RunEngine(..., tools=registry,
                        max_tool_iterations=self.config.tool_max_iterations)
```

Three decisions in that signature:

- **The store and the gateway are arguments but are not captured.** They ride
  each call on the `ToolContext` the loop builds
  (`engine._execute_tool`), so a family built at start does not close over a
  store that may be re-opened. They are arguments because they decide what can
  be registered *at all*: no gateway means no `camera` and no `deep_think`
  (both are Tier A calls), no store means no `memory`. A family that cannot
  work is **absent**, not clean-failing per call — `REWRITE-PLAN.md:494-498`,
  and `docs/rules/tools.md` section 6 records what the other way costs (commit
  `0171643`, a clean-failing `briefing` tool that spent "~a dozen tool calls"
  of a turn).
- **Integrations are not here.** `brain/integrations/` (Part D) registers and
  withdraws `home_assistant`, `roon` and `briefing` against the same registry,
  and `register_family` already raises if two families claim one name.
- **`build_core_families(config, *, have_store, have_gateway)`** answers "what
  tools would this brain have" without mutating a registry, for the console
  and for tests.

**The knobs, and the one field Part D should add to `Config`.** `Config` has
no generic `env` mapping, so the families read their own names through
`brain.tools.ToolsConfig.from_env`. `ToolsConfig.resolve(config)` prefers
`config.tools` when it exists and falls back to `os.environ` when it does not,
**so it works against `Config` with or without a change**. The tidy version —
one env read per process — was handed to Part D as the only field it needed
to add, and **Part D added it**:

```python
# brain/src/brain/app.py, Config
tools: Any = None                       # brain.tools.ToolsConfig
# Config.from_env(...)
tools=ToolsConfig.from_env(env),        # guarded by an ImportError fallback
```

Nothing else is required of `Config`. `config.token` is already read
(`BRAIN_TOKEN`) and is what the camera tool sends as its bearer. Verified
after Part D landed: `Config.from_env({}).tools` is a `ToolsConfig` carrying
this part's defaults.

Sixteen knobs, all `BRAIN_*`, all in `deploy/brain.env.example` under "THE
TOOLS", all with a working default:

| knob | default | what it is |
|---|---|---|
| `BRAIN_TOOL_FAMILIES` | (all four) | comma-separated subset |
| `BRAIN_CAMERA_URL` | `http://10.0.0.43:8765/camera/latest.jpg` | the frame endpoint |
| `BRAIN_CAMERA_TIMEOUT_S` | 4.0 | the fetch (carried, `camera.py:24`) |
| `BRAIN_CAMERA_MAX_BYTES` | 4000000 | the frame cap (carried, `camera.py:25`) |
| `BRAIN_CAMERA_MAX_PX` | 640 | the downscale (`DESIGN-SUMMARY.md:467`) |
| `BRAIN_CAMERA_JPEG_QUALITY` | 85 | the re-encode |
| `BRAIN_CAMERA_DEADLINE_S` | 25.0 | the describe call — **measured**, see 2 |
| `BRAIN_CAMERA_MAX_TOKENS` | 220 | the description — **measured**, see 2 |
| `BRAIN_DEEP_THINK_DEADLINE_S` | 90.0 | the thinking call — **measured**, see 3 |
| `BRAIN_DEEP_THINK_MAX_TOKENS` | 960 | reasoning **and** answer — see 3 |
| `BRAIN_MEMORY_LEDGER_SOURCE` | `gateway` | difference C1 |
| `BRAIN_WEB_SEARCH_TIMEOUT_S` | 8.0 | new; RRRobot has none |
| `BRAIN_WEB_FETCH_TIMEOUT_S` | 10.0 | carried (`web.py:21`) |
| `BRAIN_WEB_MAX_BYTES` | 2000000 | re-derived down from 3 MB |
| `BRAIN_WEB_MAX_TEXT` | 4000 | re-derived down from 12,000 |
| `BRAIN_WEB_MAX_RESULTS` | 5 | carried (`web.py:76`) |

**What the model sees.** Seven tools, `read_only` on three:

| tool | family | schema | timeout_s | read_only |
|---|---|---|---|---|
| `camera` | camera | `question` (optional string) | 32.0 | **yes** |
| `deep_think` | deep_think | `question` (required string) | deadline + 3 | no |
| `remember_fact` | memory | `who`, `fact` required; `kind` enum of six, `provenance`, `pin` bool, `valid_until` `YYYY-MM-DD` | 5.0 | no |
| `mark_moment` | memory | `moment` required; `significance` enum `normal`\|`high` | 5.0 | no |
| `note_curiosity` | memory | `question` required; `topic`, `why` | 5.0 | no |
| `web_search` | web | `query` required; `max_results` int 1–20 | 12.0 | **yes** |
| `web_fetch` | web | `url` required | 12.0 | **yes** |

Every one declares `additionalProperties: false`, and the memory tools
**enforce** it in the executor as well: vLLM's tool-call parser does not
validate arguments against the schema (Part B's probe 5 is the extreme case —
it reported a call to a tool that was never offered), so an invented field
arrives as a plain dict key and the model is told which one it invented.

The read-only surface (`specs(read_only=True)`, the inner-voice proposer's
family, `REWRITE-PLAN.md:471-472`) is `camera`, `web_fetch`, `web_search`.
`deep_think` is deliberately **not** on it: RRRobot kept it out of `mcp_ro`
too (`deep_think.py:60`), and a proposer that can escalate every stray thought
to a priority-0 thinking call is the opposite of a cheap background loop.

### 2. camera

`brain/src/brain/tools/camera.py`. Fetch → downscale → one Tier A call with
the frame as an image part → return the model's description.

The transport question `docs/rules/tools.md` section 11 left open ("Whether
the Pi debug API answers today: **not established**") is settled: it does.
`bench/12/partC/00-camera-probe.txt`, taken at the start of this task —
`GET http://10.0.0.43:8765/camera/latest.jpg` → **HTTP 200, `image/jpeg`,
1920x1080, ~200 KB, 30 ms**. **HEAD is 501** from that `BaseHTTP` server, on
every path including `/health`, so nothing in this module ever probes with
HEAD and Part D's integration probes should not either.

**The live check** (once, against the real Pi and the real Tier A):

```
$ uv run python bench/12/partC/live_tools.py camera | tee bench/12/partC/01-camera-live.txt
```

2026-09-06T15:39:01Z. pillow 12.3.0, httpx 0.28.1; Tier A =
`unsloth/Qwen3.8-27B-NVFP4` on vLLM 0.28.0 as `tier-a` on `127.0.0.1:8000`.

| | |
|---|---|
| frame fetched | **242,401 bytes in 54 ms** |
| downscale | **1920x1080 → 640x360, 242,401 → 57,639 bytes, 28 ms** (Pillow LANCZOS, quality 85, on a worker thread) |
| data URL | 76,875 chars |
| Tier A describe | **9,408 ms**, `finish_reason: stop` |
| tokens | **prompt 306, cached 0, completion 101** |
| tool call, end to end | **9,483 ms** |

The description it returned, verbatim, which is the check that the frame
really arrived:

> A black office chair sits in the foreground to the left, with the top of a
> can resting on the edge of a wooden desk in front of it. Behind the desk, two
> large black bookcases are packed with rows of vinyl records, flanking a
> central cabinet holding a turntable. A beige carpet covers the floor, where a
> tangle of black cables lies near the right bookcase, and three framed
> pictures hang on the white wall to the far right, all lit by bright overhead
> light.

An earlier run of the same script (15:38:47Z, 229,210 bytes) took **6,369 ms**
for the same three steps before a bug in the bench script's own ledger dump
ended it; both numbers are in the record.

**306 prompt tokens for a 640x360 frame** is the number that matters for the
design: the downscale is what keeps a camera call off the context budget
entirely. RRRobot's tool would have put up to 4 MB of base64 in the tool
result and then re-injected the frame as a user message
(`cortex_resident.py:176-185`), i.e. in the transcript, re-sent on every later
request of the turn. Here the image is inside the executor and only 101 tokens
of prose come back.

**The deadline and the token ceiling are set from that measurement**, not
guessed: 25 s (≈2.5x the observed 9.4 s, room for a busy engine) and 220
tokens (≈2x the observed 101).

Carried verbatim in behaviour: the fail-soft rule (`camera.py:1-11`, "a dict
with `ok=False` + reason, never a raised exception"), the 4 s fetch timeout,
the 4 MB cap, the three guards (non-200, empty body, too large), and the
bearer sent even though the endpoint ignores it.

### 3. deep_think

`brain/src/brain/tools/deep_think.py`. One Tier A call, `enable_thinking:
true`, `priority: 0`, deadline from `BRAIN_DEEP_THINK_DEADLINE_S`, budget from
`BRAIN_DEEP_THINK_MAX_TOKENS`, no tools offered.

Carried from RRRobot: the name, the one-string `question` schema, the
`_SYSTEM` prompt **verbatim** (`deep_think.py:24-28`, asserted by a test), the
error shapes (`question is required`, `empty reasoning`, everything else a
result), and the spoken placeholder as a **prompt rule** (see C5). Dropped
with the Claude CLI: the router, `MODEL_ID_OPUS`, the Opus one-shot.

New, and each one a decision this part had to make: priority 0 (a turn is
blocked on it and the robot has already said "let me think about that
properly" aloud); the deadline (RRRobot has none at all, T3); the token
budget; and **no recursion as a fact about the request** rather than a
side-effect of the family split — the executor calls `complete`, which offers
no tools, so the reasoning call cannot call anything including itself.

**Four live runs, and they are the most important measurement in this part.**

| # | file | deadline | max_tokens | wall | completion tokens | result |
|---|---|---|---|---|---|---|
| 1 | (in `02c`'s place, 15:39Z) | 45 s | 2048 | **45,053 ms** | — | `DeadlineExceeded` |
| 2 | `02a-deep-think-calibration.txt` | 180 s | 512 | 47,248 ms | 512, `finish=length` | **content empty** (10.8 tok/s) |
| 2 | `02a-deep-think-calibration.txt` | 180 s | 1024 | 97,464 ms | 1024, `finish=length` | **content empty** (10.5 tok/s) |
| 3 | `02b-deep-think-thinking-length.txt` | 600 s | 3072 | **156,648 ms** | **1,683**, `finish=stop` | a 307-char answer (10.7 tok/s) |
| 4 | `02c-deep-think-shipped-defaults.txt` | 90 s | 960 | 88,388 ms | 960, `finish=length` | **`empty reasoning`** |
| 5 | `02-deep-think-live.txt` | 300 s | 2048 | **68,928 ms** | **743**, `finish=stop` | a 456-char answer (10.8 tok/s) |

Run 5 is the brief's live check — a small prompt ("Why is a robot's own
unspoken draft dangerous to quote back later?"), 94 prompt tokens, 743
completion tokens, 68.9 s, `ok: true`:

> Because an unspoken draft is a provisional internal artifact, not a verified
> statement. If it is quoted back later, it gains authority it never had:
> errors, biases, hallucinations, unsafe reasoning, or hidden assumptions can
> be treated as facts, and the robot's later reasoning may be anchored to its
> own unreviewed "thought" as if it were evidence or intent. In short, quoting
> your own draft can turn unvalidated reasoning into a false record.

```
$ BRAIN_DEEP_THINK_DEADLINE_S=300 BRAIN_DEEP_THINK_MAX_TOKENS=2048 \
    uv run python bench/12/partC/live_tools.py deep_think | tee bench/12/partC/02-deep-think-live.txt
```

**Three findings, in the order they bite.**

1. **Tier A decodes at 10.5–10.8 tok/s with thinking on**, across five runs.
   That is in line with the 6–11 tok/s this box has measured for ordinary
   decode (`docs/results/10-turn-latency-and-hardening.md`,
   `docs/results/11-brain-slice-2.md`), so it is the box, not the thinking.
2. **`content` is empty until `</think>` closes.**
   `deploy/tier-a-vllm.service:271` runs `--reasoning-parser qwen3`, so the
   reasoning goes to its own field and `ModelGateway.complete` — which reads
   `message.content` — sees nothing at all until the model finishes thinking.
   A budget that runs out mid-reasoning is an empty answer *by construction*,
   which is what runs 2 and 4 are. (The field is called `reasoning` in this
   vLLM's non-streaming reply, not `reasoning_content`; the gateway's
   streaming path already reads either.)
3. **The run engine's 120 s inactivity watchdog caps every tool.**
   `brain/turn/engine.py:128` (`STALL_TIMEOUT_S = 120.0`) and `:787-788`: the
   watchdog is armed before the tool loop executes a call and re-armed only
   *after* the whole iteration's calls have returned, so **a tool that takes
   longer than 120 s aborts its own turn** with `stall-timeout`. Every tool in
   this part is inside it — camera 32 s, web 12 s, memory 5 s — and
   `deep_think` is the one that has to be squeezed to fit.

**So: on this box, `deep_think` as the brief specifies it does not reliably
fit inside a turn.** The same small question needed 743, >960 and 1,683
completion tokens on three runs — thinking length varies by more than 2x — and
the largest budget that fits under the watchdog is about 960 tokens at 10.7
tok/s. The shipped defaults are therefore
`BRAIN_DEEP_THINK_DEADLINE_S=90.0` and `BRAIN_DEEP_THINK_MAX_TOKENS=960`: the
largest that are safe, which complete *some* of the time and return
`empty reasoning` the rest. Raising them past about 110 s buys nothing until
the watchdog is addressed, and two tool calls in one iteration share that one
120 s window.

**The four ways out, none of them this part's to take:**

1. **Give the watchdog a longer arm while a tool is running** — it is an
   inactivity timer and a tool that is still running is not a stalled
   provider. One line in `engine.py`, which Part B owns.
2. **Stream the deep_think call** (`stream_turn` rather than `complete`) and
   feed the watchdog from its deltas, which also allows returning a partial
   answer instead of nothing. Wants an engine hook.
3. **Make it asynchronous**: the tool returns "I'm thinking about that",
   the answer arrives as a later proactive turn. This is the shape the mind's
   scheduler already has.
4. **Drop `enable_thinking` and buy the depth with tokens instead** — a plain
   Tier A call at 2,000 tokens is the same 190 s, so this only helps with (1)
   or (3) as well.

Recorded here rather than decided: the brief says thinking on, and thinking on
is what ships.

### 4. memory

`brain/src/brain/tools/memory.py`. Three tools, all writing the store, none
read-only. `remember_fact`'s schema is carried whole — `docs/rules/tools.md`
section 6 calls it "the best one in the file — typed, enumerated, no free text
into argv" — and `mark_moment`'s two are carried with their `high` default.

**`note_curiosity` is designed here, not ported.** `docs/rules/tools.md` T5:
it "**does not exist** in RRRobot at `fae7481`, under that or any name"; the
nearest thing is `workspace-engines/scripts/curiosity.py`, an engine with a
CLI and no registered tool. Its schema (`question` required, `topic`, `why`),
its key and its payload are this part's design, and they copy `remember_fact`
wherever they can so the mind's curiosity engine reads one grammar.

**What each call writes.**

| tool | `ledger` row | `state` row |
|---|---|---|
| `remember_fact` | yes | yes, `fact.<who>.<kind>.<slug>` |
| `note_curiosity` | yes | yes, `curiosity.<slug>` |
| `mark_moment` | yes | **no** |

`mark_moment` writes no keyed row because a marked moment is an event, not a
fact with a key; episodic L1–L3 (`REWRITE-PLAN.md:685`) reads the ledger for
exactly that kind of thing. "A `state` row per fact key" is applied where a
key exists.

**The key grammar, frozen here so 6.4 reads what this writes:**

```
fact.<who>.<kind>.<slug>       fact.ryan.pref.takes-his-coffee-black
curiosity.<slug>               curiosity.why-does-the-hall-light-flicker
```

`<who>` and `<slug>` are `memory.slug()`: lowercased, every run of
non-alphanumerics becomes one hyphen, trimmed, never empty (`""` and `"!!!"`
both become `x`). Past 48 characters the slug is truncated at a hyphen and
given an 8-hex digest of the full text, so two long facts that share their
opening words do not overwrite one another. `<who>` is capped at 24. Two calls
with the *same* text produce the same key on purpose: restating a fact updates
it rather than growing a second row, and the payload carries `first_seen`
(preserved across updates), `last_seen` and `times`.

**The `state` payload**, `remember_fact`:

```json
{"who": "Ryan", "fact": "takes his coffee black", "kind": "pref",
 "provenance": "stated", "pin": false, "valid_until": null,
 "run_id": "run-7", "session_id": "reachy",
 "first_seen": "...Z", "last_seen": "...Z", "times": 1}
```

`note_curiosity`: `question`, `topic`, `why`, `status` (`open`), `run_id`,
`session_id`, `first_seen`, `last_seen`, `times`.

**The `ledger` payload**: `{"event": "<tool name>", "family": "memory",
"run_id", "session_id", ...the arguments}`, plus `"key"` where there is one.
Writer `brain.tools.memory` on every row.

**Difference C1: `source='memory'` is not writable and the rows go in as
`gateway`.** See the table in section 8; the knob
`BRAIN_MEMORY_LEDGER_SOURCE` is the whole of the change once a migration
widens the CHECK, and the test
`test_the_ledger_source_is_the_knob_and_the_schema_refuses_memory` pins both
halves — that SQLite refuses `memory` today, and that setting the knob to it
makes every write fail cleanly rather than silently.

**One thing this gains over RRRobot.** `ledger` carries the `ledger_fts`
insert trigger (`brain/store/schema.sql:250-252`), so a fact the robot is told
is findable by recall **in the same session**. RRRobot's `memory_write`
appended markdown that was searchable only "after the nightly qmd
update/embed" (`memory_tools.py:157-159`). Asserted:
`test_a_remembered_fact_is_findable_by_the_ledger_fts_leg`.

Every store call runs on a worker thread — RRRobot's reason,
`engine.py:1214-1218`: "the store write is a synchronous sqlite commit (an
fsync) under a lock, so run it OFF the event loop".

**Not exercised live**, by the brief: the memory tools are tested against a
real `Store` in `tmp_path` (42 tests), and no row was written to
`~/.local/share/hexapod/hexapod.db`.

### 5. web

`brain/src/brain/tools/web.py`. Both tools `read_only=True`.

**The key question is settled: no key.** Part A said so from RRRobot's source;
this confirms it on this box. `ddgs` **9.16.0** installed with plain `uv sync`
and no credential (it pulled `primp` and `lxml`), the only environment
variable it reads is `DDGS_PROXY`, and the live search below ran with nothing
configured. So the family registers unconditionally and needs no integration
probe.

**The live check** (one search, one fetch):

```
$ uv run python bench/12/partC/live_tools.py web | tee bench/12/partC/03-web-live.txt
```

2026-09-06T15:42:52Z, ddgs 9.16.0, httpx 0.28.1.

| | |
|---|---|
| `web_search "Reachy Mini robot Pollen Robotics"`, `max_results: 3` | **890 ms**, `ok: true`, 3 results |
| `web_fetch https://example.com/` | **84 ms**, HTTP 200, `text/html`, **142 chars** of text, not truncated |

The three results and the extracted text are in the file. The first result was
`pollen-robotics.com/reachy-mini/`, dated "1 day ago" — a live index, not a
cache.

Three re-derivations Part A asked for, each with a test:

- **A timeout for `web_search`**, which RRRobot has none of (T3). Two bounds:
  `ddgs.DDGS(timeout=...)` inside (whole seconds, `BRAIN_WEB_SEARCH_TIMEOUT_S`,
  default 8) and `Tool.timeout_s` outside (12), a little larger so a slow
  search returns ddgs's own message rather than the registry's. **A caveat
  recorded rather than solved**: `ddgs` is synchronous and runs on a worker
  thread, and cancelling the awaiting coroutine does not stop that thread —
  the inner timeout is what actually ends the work.
- **The caps**, re-derived *down*: 12,000 → 4,000 characters and 3 MB → 2 MB.
  `docs/rules/tools.md` section 7 flags 12,000 as "large against a 500-token
  volatile tail" (`REWRITE-PLAN.md:417-425`), and a tool result rides that
  tail on every later request of the turn.
- **The stale description.** T8: RRRobot's `web_search` still tells the model
  it is "unavailable ... until a provider is configured", which stopped being
  true at `d974a34`. Rewritten, and
  `test_the_stale_web_search_description_is_gone` keeps it that way.

Two things that are new rather than carried:

- **A content-type check.** RRRobot fetches anything and runs two regexes over
  it, so a PDF or a JPEG comes back as mojibake the model then reasons about.
  Here a non-text content type is refused before the body is read, naming the
  type. An **absent** `Content-Type` is treated as text, which is RRRobot's
  behaviour and is what most bare servers need.
- **A better extractor.** Still two regexes in spirit — no parser, no
  dependency — but with comments removed, a newline where a block element ends
  (so a list is not one run-on line) and HTML entities decoded.

One behaviour change forced by the library: **ddgs 9.x raises
`DDGSException("No results found.")` where 8.x returned an empty list.**
RRRobot's carried rule is that an empty search is a fact
(`{"ok": true, "text": "no results found"}`, `web.py:84`), so that exception is
mapped back to it. Both paths tested.

### 6. The prompt fix

Part B handed this over: Tier A runs `--enable-auto-tool-choice
--tool-call-parser qwen3_coder` on **every** request
(`deploy/tier-a-vllm.service:277-278`), and the RRRobot copies in `prompts/`
advertise WebSearch, `Bash`, `Read`, skills and a row of engine CLIs this
brain does not have. Part B's probe 5
(`bench/12/partB/02-finish-reason-tool-calls-probe.txt`) is the consequence:
one request with **no `tools` field at all** came back
`finish_reason: "tool_calls"` with a call to a **`computer_use`** tool that
does not exist, and the spoken content was the placeholder line and nothing
else.

**`prompts/TOOLS.md` was rewritten** against the registry above:

- The tool table (the seven, with their arguments), and a routing table —
  RRRobot's `_TOOL_NOTE` routing (`cortex_resident.py:30-42`, "Music → roon.
  Lights/devices → home_assistant. See what's in front of you → camera.") is
  the content kept, extended to the four families.
- **"These are the only tools you have, and calling one is the only way you
  can act. There is no shell, no file access, no `Read`, no `Bash`, no skills
  and no scripts."** This is the sentence the file needed and did not have.
- The placeholder rule kept, with the examples changed to the tools that are
  actually slow here (`camera`, `deep_think`, `web_search`, `web_fetch`) and
  the instant ones named as exceptions.
- **A generic integrations paragraph Part D can point at**: extra tools that
  appear only while the thing they talk to is reachable, absent otherwise, and
  their absence is a fact to state rather than an error to work around.
- Removed: `scripts/camera-fetch.sh` + `Bash` + `Read`, the WebSearch section,
  the briefing crontab pipeline, the `roon.sh` command block and the
  `home-assistant`/`ha.sh` paragraph.
- **Unchanged: the whole "Reachy Body Controls" section** — the eleven
  `[EMOTION:*]` values, the `[LOOK:*]` grammar, `[DANCE:*]`,
  `[FACE_TRACKING:*]`, `[STOP]`. That is not a tool passage; it is a live
  contract in this repo (`brain/context/emotion_tags.py`,
  `tests/rules/test_emotion_tags.py`) and changing the vocabulary would break
  it.

**`prompts/AGENTS.md`: twenty tool passages**, and nothing else. Every passage
that named a tool, a CLI, a skill or a file-write path: the "engine CLIs are
bare commands on your PATH" paragraph, the `BRIEFING.md`/`update-cache.py`
paragraph, the qmd/`lossless-claw`/`memory-core` note, the
`memory_search`/`memory_get`/`lcm_grep`/`lcm_expand_query` retrieval mandate,
the `opinions add`/`goals`/`curiosity`/`intentions`/`rituals`/`mood
nudge`/`people`/`episodic` command blocks, the `face-recognition` skill's
`enroll-pending` and `PATCH /gallery/{old}`, the safe-to-do list, and the
`## Tools` section. The persona, the `SAY:` grammar, the mood and body
sections and the behavioural prose are untouched.

Two rules were **added** where the old text was actively wrong, both carried
from `docs/rules/tools.md`:

- Recall arrives in context and there is no search tool for it — so "what you
  don't see, you don't know".
- **"A recalled line is not proof you said it."** `memory_tools.py:28-32`
  (commit `bd98a6f`, 2026-06-28) is the confabulation guard: an unspoken draft
  is persisted as full text and is otherwise indistinguishable from speech,
  and the resident "insisted it had spoken proactive lines ... that were never
  voiced". The `spoken` flag it hangs on is not built yet, so the rule is
  carried as a prompt rule for now.

**The token count of the stable prefix, before and after.** Same method as
`bench/11/partF/block-align.py`, against the live Tier A's `/tokenize`
(read-only), block size resolved from the engine's `/metrics` at **1,568**:

```
$ uv run python bench/12/partC/prefix_tokens.py    # before: 04-prefix-before.txt
                                                   # after:  05-prefix-after.txt
```

| file (prompt form) | before | after | delta |
|---|---|---|---|
| `SOUL.md` | 2,042 | 2,042 | — |
| `IDENTITY.md` | 981 | 981 | — |
| `USER.md` | 991 | 991 | — |
| `AGENTS.md` | 6,729 | **5,743** | −986 |
| `TOOLS.md` | 2,366 | **2,202** | −164 |
| sum | 13,109 | **11,959** | **−1,150** |

| assembled (messages form) | before | after |
|---|---|---|
| bootstrap, unpadded | 13,137 | **11,987** |
| bootstrap, aligned | 14,112 (9 × 1,568, +975 padding) | **12,544 (8 × 1,568, +557 padding)** |
| + daily prelude, unpadded | 13,256 | **12,106** |
| + daily prelude, aligned | 15,680 (10 blocks) | **14,112 (9 blocks)** |

**Yes, the prefix crosses a block boundary — downward, by one whole block.**
The bootstrap falls from nine 1,568-token blocks to eight and the padded
prefix with the prelude from ten to nine, so **every turn now carries 1,568
fewer prefix tokens**, cached or not. Nothing in the aligner had to change:
it pads to the block the engine reports and the tests assert the boundary,
not the count (`prompts/PROVENANCE.md`). `prompts/PROVENANCE.md` now records
the divergence, the new sha256s and the new counts; the two files are no
longer verbatim copies of `fae7481` and the file says so.

**What this does not fix.** The parser still runs on every request, so a model
that decides to invent a tool still can. What changes is the outcome: the
registry now answers an invented name with `unknown tool: X` as a tool result
and the loop gives the model another turn (Part B, section 2), instead of the
turn ending on a placeholder with nothing behind it.

### 7. Tests

Five new files under `tests/rules/`, **156 tests**, all offline. HTTP is
`httpx.MockTransport` (`respx` is not in the venv and was not added — the
transport is enough and is one fewer dependency), Tier A is a scripted
`complete`, ddgs is a callable double, and the store is a real
`brain.store.Store` in `tmp_path`.

| file | tests | what it holds |
|---|---|---|
| `test_tools_camera.py` | 24 | the tool's shape and read-only flag; the description no longer promising base64; fetch → downscale → describe end to end; the request asserted field for field (tier a, priority 0, thinking off, the deadline and token knobs, **exactly one image part** by `count_images`); the `question` argument and its default; GET-only and the bearer; the downscale table (4 sizes, RGBA→RGB, never upscaled, always smaller); **every failure is a result** (404, 500, empty, oversize, connect error, read timeout, undecodable frame, failing describe, empty description, no gateway — and no frame is fetched without a gateway); through the registry, a timeout result and a JSON-serialisable tool message |
| `test_tools_deep_think.py` | 15 | name and schema carried; **`SYSTEM` asserted verbatim** against `deep_think.py:24-28`; the description still asking for the placeholder; not on the read-only surface; the call is tier a / priority 0 / thinking on with both knobs; **the reasoning call carries no tools, so it cannot recurse**; the two-message shape; the four failure results (no question, blank question, empty answer, gateway raised); no gateway; a bad question never reaches the engine; the backstop timeout |
| `test_tools_memory.py` | 42 | the family and its three schemas against `wrappers.py`; the exact `state` and `ledger` rows for all three tools; **difference C1 asserted** (SQLite refuses `source='memory'`; the knob set to it fails cleanly); all six optional fields round-tripping; restating updates one row and counts it; the default `kind`; ten schema violations, each a result that writes nothing; no store; a store that refuses the write; the slug and key grammar (6 cases, the digest, two long facts not colliding); `mark_moment` writing no `state` row; `note_curiosity`'s open-question payload; **the fact findable through `ledger_fts` in the same session**; the 2,000-char clip |
| `test_tools_web.py` | 52 | both read-only and on the read-only surface; **ddgs imports and reads no key**; HTML → text (script, style, comments, entities, block ends); JSON passing through; four non-http schemes refused before any request; empty url; four HTTP errors; four non-text content types refused; absent content type treated as text; both caps truncating and saying so; the caps smaller than RRRobot's; transport failure; redirects followed; the carried `- title: body [href]` format; the search timeout reaching ddgs; `max_results` clamped (4 cases); five bad arguments calling nothing; empty results and **ddgs 9.x's "No results found" exception** both `no results found`; any other failure a result; through the registry; the extractor and the content-type predicate as tables |
| `test_tools_families.py` | 23 | the signature and the returned names; seven well-formed function definitions; the read-only surface; **the four capability combinations** (store and gateway present or absent); `BRAIN_TOOL_FAMILIES` selecting a subset; an unknown family warned and ignored; re-registration idempotent; `build_core_families` without a registry; the executors not closing over the store; the documented defaults; **all sixteen knobs read from the environment**; six nonsense values falling back rather than crashing; `resolve` preferring `config.tools` and taking `config.token`; **every knob present in `deploy/brain.env.example`** |

```
$ uv run pytest tests/rules/test_tools_camera.py     -q   # 24 passed, 0.28 s
$ uv run pytest tests/rules/test_tools_deep_think.py -q   # 15 passed, 0.03 s
$ uv run pytest tests/rules/test_tools_memory.py    -q    # 42 passed, 0.29 s
$ uv run pytest tests/rules/test_tools_web.py       -q    # 52 passed, 0.06 s
$ uv run pytest tests/rules/test_tools_families.py  -q    # 23 passed, 0.03 s
$ uv run pytest tests/rules/test_tools_*.py         -q    # 156 passed
```

`make test` was **not** run: another part is working in the same tree and
concurrent pytest deadlocks this box. The four other test files that read
`prompts/` were run because this part edits those files —
`test_emotion_tags.py`, `test_context.py`, `test_turn_integration.py`,
`test_gates.py`, **222 passed**. `uv run ruff check .` (the `make lint`
target) is clean over the whole tree.

### 8. Differences from the brief and from Part A's port notes

| # | What it says | What was built, and why |
|---|---|---|
| C1 | Part C.3 and `REWRITE-PLAN.md:697`: the memory tools write "a `ledger` row with `source='memory'`" | **Not possible today, and not fixed here.** `brain/store/schema.sql:98-105` constrains `ledger.source` to `('model_gateway','scheduler','perception','gateway','integration')`; the live database carries the same CHECK (read-only check, 15:33Z) and rejects a `memory` row with `IntegrityError`. Widening it is a full table rebuild — `ledger_fts` is an external-content FTS5 index over `ledger` with three triggers, so migration `0005` would have to drop and recreate them the way `0002` did for `turns` — and `brain/store/` is not this part's to edit while another part works in the tree. The rows go in as `source='gateway'` (the source the tool loop's own `tool_loop` row already uses) carrying `"family": "memory"` and an `"event"`, and `BRAIN_MEMORY_LEDGER_SOURCE` flips them the moment the CHECK is widened. **Nothing has been written to the live store, so there is no data to migrate** — the change is a migration plus one env line. `docs/contracts/store.md`'s source list would need the sixth value too. |
| C2 | Part A section 3: "The tool and its no-argument schema carry" for `camera` | The schema gained **one optional `question` string**. RRRobot's tool returned a picture, so there was nothing to steer; this one returns *a description*, and a fixed prompt cannot answer "is the lamp on?". `question` is optional and defaults to "What is in front of you right now?", so a no-argument call — the only kind RRRobot could make — behaves exactly as before. |
| C3 | Part C.1: "sent to Tier A as an image part via the gateway's `complete`/images support (≤4 images)" | One image, through `complete`. The gateway needed no change: `count_images` and `_check_images` have enforced the four-image limit since task 08, and the `image_url` data-URL form is what vLLM takes. |
| C4 | Part C.2: "priority 0, deadline from a knob" | Both, plus two things the brief does not name and RRRobot has no answer for: a `max_tokens` budget (it must be big enough for the reasoning to *finish*, see section 3) and the no-recursion property, which in RRRobot fell out of the family split (`deep_think.py:20-21`) and here is a fact about the request — `complete` offers no tools. |
| C5 | Part C.2 and Part A: the spoken placeholder | **No engine hook was needed and none was added.** The mechanism already exists: the model emits one line of visible text before the call, and `engine._consume` flushes the held head as speech the moment a `tool_call` delta arrives (Part B section 2; RRRobot's `engine.py:1198-1206`). What was missing was the instruction, and that is `prompts/TOOLS.md`, rewritten here. The tool returns no placeholder text of its own. |
| C6 | Part C.3: `note_curiosity` | Designed here, not ported (T5), and said so in the module docstring, the results table and the tests. |
| C7 | Part C.3: "a `state` row per fact key" | Applied where a key exists: `remember_fact` and `note_curiosity` write one, `mark_moment` does not. A marked moment is an event, and episodic L1–L3 reads the ledger. |
| C8 | Part A section 7: the `web_fetch` caps are "carry ... re-derive the caps" | Re-derived **down** (4,000 chars, 2 MB) rather than kept, for the volatile-tail reason Part A gives. Also new: a content-type refusal, which RRRobot has none of. |
| C9 | Part C.4: "verify no key is needed and the package installs cleanly with uv" | Verified both ways: `uv sync` pulled `ddgs` 9.16.0 (+ `primp`, `lxml`) with no credential, and the live search ran with nothing configured. `pillow` 12.3.0 was added for the downscale — **it was absent from the venv**, which Part A did not check. |
| C10 | Part A section 7: `ddgs` behaviour on no results | ddgs **9.x raises** where the carried code expects an empty list. The carried rule ("no results found" is `ok: true`) is preserved by mapping the exception. |
| C11 | The brief: "respx if present" for the HTTP stubs | `respx` is not in the venv and was not added. `httpx.MockTransport` does everything these tests need and is one fewer dependency. |
| C12 | The brief: the prompt fix is "prompts/TOOLS.md and AGENTS.md (tool passages only)" | Also `prompts/PROVENANCE.md`, one new subsection: it asserted both files were verbatim copies of `fae7481` with sha256s that are now wrong. Leaving that standing would be a false record. |
| C13 | Part B: "`0005` is still free for Part C or Part D" | **Part C wrote no migration**, so 0005 is still free. C1 is the only thing that would have wanted one. |

### 9. Not verified

- **Nothing has run through the engine's tool loop end to end.** Every family
  is exercised directly or through `ToolRegistry.execute`; no model has yet
  *chosen* to call one of these tools. That is Part E.
- **The brain was not restarted**, so none of this is running on the robot:
  the installed unit is still task 11's build, with the old prompts and no
  registry. The prefix measurement above is what the *repo* would produce at
  the next start, not what the running process is using.
- **`register_core_families` is called from `app.py` by Part D**, which
  landed while this part was running, but **that path has never been
  executed** — no brain process has started since. What has been executed is
  the same call from this part's tests and bench script.
- **The memory tools have written nothing to the live database.** Tests use a
  real `Store` in `tmp_path`.
- **The camera tool has been exercised against one scene, once.** No claim is
  made about description quality in poor light, with people present, or at
  other frame sizes.
- **`web_search` has been run once, against one query.** Rate-limiting
  behaviour, the proxy path, and what ddgs does on a captive network are
  untested here; all three land as `search unavailable: ...` by construction.
- **The `Tool.timeout_s` on `web_search` cannot stop the ddgs thread**
  (documented in the module). The inner `DDGS(timeout=...)` is the real bound.
- **No `state` or `ledger` row shape has been agreed with the mind slices**;
  the key grammar above is this part's proposal, frozen in code, tests and
  this document so 6.4 has something to read rather than negotiate.

## Part D: integrations

**Done 2026-09-06, 15:20–15:45 UTC.** Code: `brain/src/brain/integrations/`
(new, six modules), additions to `brain/src/brain/scheduler/`
(`scheduler.py`, `jobs.py`, `ledger.py`, `jobs.yaml`), the Self block's
integration line in `brain/src/brain/context/blocks.py` and `views.py`, and
the wiring in `brain/src/brain/app.py`. Tests: `tests/rules/test_integrations.py`
(71). Contracts: `docs/contracts/store.md` (`state.integration.<name>`) and
`docs/contracts/console-api.md` (integration status). Env:
`deploy/brain.env.example`, the "THE INTEGRATIONS" section. Raw material:
`bench/12/partD/`.

Nothing was restarted. `brain.service` and both engine units are the ones that
were running when Part B finished; this part sent nothing to any network and
opened no store but its own throwaway ones in `/tmp`. No env file was read into
any output: `~/.config/hexapod/integrations.env`, `brain.env` and
`robot-secrets.env` were tested with `stat` only.

### 1. The shape, `brain/src/brain/integrations/base.py`

```python
@dataclass(frozen=True, slots=True)
class ProbeOutcome:                      # three states, not two
    ok: bool; detail: str = ""; error: str | None = None
    unconfigured: bool = False           # nothing configured to be unreachable
    @classmethod reachable(detail) / down(error, detail) / absent(detail)

class Backoff:                           # 10 s .. 600 s, x2, reset on success
    def success(self) -> float ...       # -> the floor
    def failure(self) -> float ...       # -> this wait, then double

@dataclass
class Integration:                       # the brief's (name, probe, families, status)
    name: str
    probe: Callable[[], Awaitable[ProbeOutcome]]
    families: Mapping[str, Callable[[], Sequence[Tool]]]
    status: IntegrationStatus
    unavailable_line: str                # the Self block's sentence, per integration
    aclose: Callable[[], Awaitable[None]] | None

class IntegrationRunner:
    async def probe_once(self) -> IntegrationStatus   # never raises for a failure
    def apply(self, outcome) -> IntegrationStatus     # the transition, synchronous
```

`families` is a **mapping** rather than one family, because nothing in the
plan's shape says an integration owns exactly one and `ToolRegistry`'s whole
mutation API is per family; all three here own one or none. A family's tools
are built by a callable on the first registration, so a family whose
integration is never reachable never constructs its tools -- which is what lets
`home_assistant` exist as an object on a box with no credentials.

The transitions in full, and they are transitions and not probes:

| before | probe | after |
|---|---|---|
| never probed | ok | families registered, row written `reachable: true` |
| never probed | fails | row written `reachable: false`, no family |
| reachable | ok | **nothing written** unless the detail changed |
| reachable | fails | families **withdrawn**, row written, `ledger` row |
| unreachable | ok | families **registered**, row written, `ledger` row |
| unreachable | fails | row written only if `last_error` changed |

`ToolRegistry.withdraw_family` is safe mid-turn (`docs/rules/tools.md` T9),
which is exactly what this needs: the turn's function definitions were rendered
before the withdrawal, so a call the model had already decided on comes back as
`unknown tool: ha_call_service` -- a result the model can narrate, not an
exception in the emit path. `bench/12/partD/01-stub-ha.txt` records that
happening.

**`last_error` can never carry a secret.** `sanitize_error` runs on the way
*into* the store, not on the way out to a log -- a `state` row is not a log
record and `brain.app.install_token_masking` never sees it. It strips a URL's
query, a URL's `user:password@`, any `…token=` / `api_key=` / `password=`
assignment (including `HA_TOKEN=…`, which needs no word boundary in front of
"token"), and any `Bearer …`, then caps at 200 characters. Six cases are
table-driven in the tests, and `bench/12/partD/01-stub-ha.txt` ends with a
mechanical check that the stub's token appears in no `state` or `ledger` row.

### 2. The state row, and why it is written only when it changes

Frozen in `docs/contracts/store.md`, "`state.integration.<name>` rows". Writer
`brain.integrations`, its sole writer.

```json
{"name": "roon", "reachable": false, "since": "2026-09-06T15:38:39.879Z",
 "last_error": "core address absent",
 "detail": "ROON_CORE missing from /home/ryan/.config/hexapod/integrations.env",
 "line": "Music control is unavailable: the Roon core is not answering.",
 "family": null}
```

Three fields beyond the brief's four, each earning its place. `name` makes a
queried row self-describing. `family` is what the console needs to say "the
model can call this right now" without asking the registry. `line` is the
sentence the Self block prints, and it is on the row so that the block and the
rendered `SELF.md` need no knowledge of what an integration *is*: the wording
belongs to the module (`roon.UNAVAILABLE_LINE`), which is what the brief asks
("put it in the integration definition, not the block").

**Written only when a field changes.** A reachable integration is probed every
10 s by the brief's own floor; a write per probe would fire the rendered-view
hook (`views.VIEW_TABLES = ("state", "entities")`) six times a minute per
integration for no new information, and would make `since` mean "the last
probe". So `updated_at` moves when any field changes and `since` moves only
when `reachable` does. Liveness of the probe itself is the `jobs` row of
`integration_<name>`.

`ledger` gets one row per **transition**, `source = "integration"` -- a value
`brain/store/schema.sql:98-105` already allowed and nothing had ever written.
Per transition and not per probe, because rule 2 never prunes that table.

### 3. The scheduler hook

The probe is a scheduler job, so it inherits one-instance-at-a-time, a
wall-clock cap that cancels a hung socket, a `jobs` row the console reads, and
a clean stop. What the scheduler did not have was a **variable** interval,
which is what backoff is. Three additive changes, all of them dead code for the
two jobs that already existed:

- `Scheduler.add_job(spec, handler, delay_s=)` -- register a job after start.
  Which integrations exist depends on a credentials file, so they cannot be
  declared in `jobs.yaml`; `JobsFile.add` is the one mutation that class has.
- `Scheduler.schedule_in(name, delay_s)` -- arm a job for a moment of the
  caller's choosing and **wake the loop**. The wake is load-bearing: the loop
  sleeps until the nearest due time it knew about when it went to sleep, and a
  probe re-arming itself from inside its own run is arming a job the sleeping
  loop has already forgotten. `Scheduler._sleep` is now the injected
  `Timebase.sleep` and an `asyncio.Event` under `FIRST_COMPLETED`. A job with
  neither `cron` nor `every_s` leaves the due table when it fires and comes
  back only through `schedule_in`, so a probe that stops re-arming stops rather
  than spinning.
- `JobSpec.quiet` -- keep the `jobs` row, write no `ledger` history. Three
  integrations at the 10 s floor is 8,640 runs a day each and four ledger rows
  a run; `docs/contracts/store.md` rule 2 never prunes.

The handler is one probe and then a re-arm **in a `finally`**, so a probe
cancelled at its cap still comes back; a `CancelledError` inside `probe_once`
advances the backoff and is re-raised rather than swallowed, so the row does
not stay `running` and the retry is not immediate. `test_a_probe_cancelled_at_its_cap_still_comes_back`
is that path end to end on the fake clock.

`briefing_fetch` is registered next to the integration it consults
(`REWRITE-PLAN.md:705-707`): cron `17 */3 * * *`, cap 120 s, and its first act
is to read the status row. Unreachable, or no sources, and it writes
`{"job": "briefing_fetch", "status": "skipped", "reason": …}` to `ledger` and
returns -- "record 'skipped, unreachable' in the ledger instead of failing".
With sources it fetches each under a 15 s timeout and a 512 kB cap and writes
`state.briefing`. The summarize half (Tier A, priority 2) is not here; it
belongs with the mind's engines.

### 4. The Self block

`blocks.INTEGRATION_LINES` names the three `state` keys and `render_self`
appends one line per unreachable integration **after** the thirteen the rules
doc fixes -- a new kind of line at the lowest priority, so `_cap_lines` drops
it first and `docs/rules/brain-core.md` section 8's order is untouched. A
reachable integration prints nothing (the model has its tools and does not need
to be told they work); an integration that has never been probed prints nothing
either, and has no row.

The live block on this box:

```
## Self (live)
Home control is unavailable: no lights, switches or sensors.
Music control is unavailable: the Roon core is not answering.
The news briefing is unavailable.
```

`render_self` also renders any `integration.*` key it is handed that the tuple
does not name, and `SELF.md` queries `state` for `key LIKE 'integration.%'`, so
a fourth integration is never silently swallowed by a stale tuple. `SELF.md`
lists the whole row -- `last_error` included -- because the person who opened
that file is debugging why the lights did not come on; the prompt block
deliberately shows only the sentence.

### 5. The three integrations

**`home_assistant`.** Probe `GET /api/` with the bearer token; 200 and
`{"message": "API running."}` is reachable, 401 is "the token was refused
(HTTP 401)". Four tools, all with closed schemas -- which is `docs/rules/tools.md`
T6, the discrepancy this replaces: RRRobot's `home_assistant` is
`bash …/ha.sh <args>` with a free-form string array (`wrappers.py:69-75`).

| tool | HTTP | read-only |
|---|---|---|
| `ha_list_areas` | `POST /api/template`, with a template that is a **constant in this module** | yes |
| `ha_list_entities(domain?, search?)` | `GET /api/states`, filtered to the domain allowlist, projected, capped at 60 | yes |
| `ha_get_state(entity_id)` | `GET /api/states/{entity_id}` | yes |
| `ha_call_service(domain, service, entity_id, brightness_pct?)` | `POST /api/services/{domain}/{service}` | **no** |

Areas are the one awkward case: Home Assistant's area registry is a WebSocket
API and is not in the REST surface, so the only REST answer to "what rooms can
you see" is the template endpoint. The template is a module constant, the tool
takes **no parameters at all**, and nothing the model writes is ever rendered
by Home Assistant's Jinja engine. Everything else is an allowlist: 14 domains,
a per-domain service set (so `lock.turn_on` is refused, and `sensor` has no
services at all), an `entity_id` regex that must also match the named domain,
and one optional payload -- `brightness_pct`, an integer 1..100 accepted only
by `light.turn_on`. `bench/12/partD/01-stub-ha.txt` shows four refused calls
making **zero** HTTP requests between them.

**`roon`.** `ROON_CORE` is `host` or `host:port`, port 9330 by default, and the
probe is a TCP connect with a timeout. Not HTTP and not `roonapi`: Roon's core
speaks its own WebSocket protocol to extensions and has no unauthenticated
liveness endpoint, and pairing an extension is the transport-control slice's
problem. What the plan asks for here is *reachability*, and a TCP connect
answers exactly that with no credential and no library. The family is
`roon_status` only, a read-only tool that returns the core address, whether it
answered, since when, and a note that it cannot play, pause or change anything
yet -- registered only while the core answers, so the model never meets it
during an outage.

**`briefing`.** `BRIEFING_SOURCES` is a comma-separated list and it is empty
this slice, by the brief. The probe `GET`s the first source only ("can this box
reach the news at all" is one request; a single dead feed is the fetch job's
problem). With no sources it returns `ProbeOutcome.absent("no sources
configured")`: `reachable: false`, `last_error: **null**`. The family is empty
-- with no sources a `briefing_read` tool over an empty cache would be commit
`0171643` (2026-06-21) with a new name, the "~a dozen tool calls" of
improvisation `docs/rules/tools.md` section 6 records.

### 6. The wiring in `app.py`, quoted

`Brain.start`, immediately after the registry (Part C's families first, then
Part D's integrations, both after the store and the gateway exist):

```python
        self.tools = ToolRegistry()
        ...
        try:
            from .tools import register_core_families
        except ImportError as exc:  # pragma: no cover - the pre-Part-C tree
            log.warning("tools: no core families (%s)", exc)
            self.tool_families = []
        else:
            self.tool_families = register_core_families(
                self.tools, store=self.store, gateway=self.gateway, config=cfg
            )
            log.info(
                "tools: %d core famil%s registered (%s), %d tool(s): %s",
                len(self.tool_families),
                "y" if len(self.tool_families) == 1 else "ies",
                ", ".join(self.tool_families) or "-",
                len(self.tools),
                ", ".join(self.tools.names()) or "-",
            )
        # Task 12 Part D: the three integrations. Built here and probed on the
        # scheduler, never here ...
        self.integrations = self._build_integrations()
```

and `Brain._lifespan`, where the scheduler is built:

```python
        self.scheduler = build_brain_scheduler(self)
        # Task 12 Part D: one probe job per integration, plus `briefing_fetch`,
        # registered before the loop starts. `attach` arms them and probes
        # nothing; the first probe lands a couple of seconds into the loop.
        if self.integrations is not None:
            with contextlib.suppress(Exception):
                self.integrations.attach(self.scheduler)
        await self.scheduler.start()
```

`_build_integrations` is `build_integrations(registry=self.tools,
store=self.store, config=self.config)` inside a `try` that logs and returns
`None`: the brain answers the robot without the house. `stop()` closes the
integrations' HTTP clients; `health()` gained a `tools` object (count,
families **as they are at this moment**, core families, names, cap) and an
`integrations` object (`docs/contracts/console-api.md`).

The start-up log of the whole thing, on a throwaway store
(`bench/12/partD/02-app-wiring.txt`, 2026-09-06T15:41:02Z):

```
INFO brain.tools.families tools: 4 core families registered (camera, deep_think, memory, web), 7 tool(s)
INFO brain.integrations integrations: credentials absent (/home/ryan/.config/hexapod/integrations.env does not exist) (no file): HA_URL=absent HA_TOKEN=absent ROON_CORE=absent BRIEFING_SOURCES=absent
INFO brain.app integrations: 3 built (home_assistant, roon, briefing); probes arm on the scheduler
INFO brain.scheduler job integration_home_assistant added at runtime (armed for +2.0s)
INFO brain.scheduler job integration_roon added at runtime (armed for +2.5s)
INFO brain.scheduler job integration_briefing added at runtime (armed for +3.0s)
INFO brain.scheduler job briefing_fetch added at runtime (17 */3 * * *)
INFO brain.scheduler scheduler started: 6 job(s), tz=America/Vancouver
```

```
  integration_home_assistant: schedule=None misfire=skip quiet=True cap=20.0s next=2026-09-06T08:41:04.823631-07:00
  integration_roon:           schedule=None misfire=skip quiet=True cap=20.0s next=2026-09-06T08:41:05.323917-07:00
  integration_briefing:       schedule=None misfire=skip quiet=True cap=20.0s next=2026-09-06T08:41:05.823974-07:00
  briefing_fetch:             schedule=17 */3 * * * misfire=skip quiet=False cap=120.0s next=2026-09-06T09:17:00-07:00
```

The `credentials` line is the whole of what this process ever says about the
file: key names and the words set/absent. `IntegrationEnv` has `get` and
`__contains__` and no way to iterate its values, so a stray `log.info("%s",
env)` cannot print a token; a test asserts that.

### 7. The live status on this box

```
$ stat -c '%n %a' ~/.config/hexapod/*
/home/ryan/.config/hexapod/brain.env 600
/home/ryan/.config/hexapod/robot-secrets.env 600
                                     # integrations.env: No such file or directory

$ uv run python bench/12/partD/probe_live.py | tee bench/12/partD/00-live-probe.txt
```

2026-09-06T15:38:39Z, one probe each, against a throwaway store in `/tmp`:

| integration | reachable | last_error | detail | family registered | probe |
|---|---|---|---|---|---|
| `home_assistant` | **false** | `credentials absent` | `HA_URL, HA_TOKEN missing from /home/ryan/.config/hexapod/integrations.env` | never | 0.3 ms, no socket opened |
| `roon` | **false** | `core address absent` | `ROON_CORE missing from …/integrations.env` | never | 0.1 ms, no socket opened |
| `briefing` | **false** | `null` | `no sources configured` | none this slice | 0.2 ms, no socket opened |

Registry after the three probes: `families: ()`, `tools: ()`, `specs(): None`
-- so a turn on this box carries no `tools` field from any integration, and the
Self block carries the three sentences quoted in section 4. `~/.config/hexapod/integrations.env`
does not exist, which `docs/rules/tools.md` section 9 recorded the same way in
Part A; the brief names this a tested path and it is the one the box takes.

**Home Assistant is therefore stubbed, with the reason "credentials absent"**,
which is the acceptance criterion's second branch. The reachable half is
recorded against a stub server instead:

```
$ uv run python bench/12/partD/probe_stub_ha.py | tee bench/12/partD/01-stub-ha.txt
```

2026-09-06T15:39:16Z. Probe 1 → `reachable=True`, family registered, four
tools, three of them read-only; `ha_list_areas`, `ha_list_entities`,
`ha_get_state` and `ha_call_service(light.turn_on, brightness_pct=40)` all
answered through the registry (the loop's own path); four refused calls made
zero HTTP requests; probe 2 with the server 502-ing → family withdrawn,
`specs(): None`, and a call the model had already decided on answered
`{"error": "unknown tool: ha_call_service"}`; the Self block picked up the
sentence; probe 3 → the family came back. The stub's token appears in no store
row.

### 8. Differences from the brief, and the two judgement calls

1. **The probe jobs are not in `jobs.yaml`.** They are added at runtime through
   the new `Scheduler.add_job`, because which integrations exist depends on a
   file read at start and their interval is a backoff. `jobs.yaml` says so in a
   comment; `GET /api/jobs` and `Scheduler.health()` show all six jobs.
2. **`quiet` jobs are new.** The brief did not ask for it, but a 10 s probe
   floor times three integrations times four `ledger` rows a run is ~100,000
   rows a day on a table `docs/contracts/store.md` rule 2 never prunes. The
   probes keep their `jobs` row and the transitions keep their `ledger` row.
3. **Jitter is off.** The brief calls it optional. The three probes are
   staggered deterministically instead (`STAGGER_S = 0.5` by definition order),
   which is testable; `Backoff(jitter=…)` exists and is unused.
4. **A reachable integration is re-probed every 10 s**, because "reset to 10 s
   on success" says so. That is 8,640 requests a day to a house that is up.
   `BRAIN_INTEGRATION_MIN_INTERVAL_S` is the knob and the default is the
   brief's number; this is flagged rather than changed.
5. **The state row has three fields beyond the brief's four** (`name`,
   `line`, `family`), for the reasons in section 2. `line` is what keeps the
   wording in the integration definition and out of the block.
6. **`reachable` is `null` before the first probe**, and no row is written in
   that window. `false` there would have the robot saying the music is down
   two seconds before it looked.
7. **`ha_list_areas` uses `POST /api/template`.** Areas are not in Home
   Assistant's REST surface at all. The template is a module constant and the
   tool takes no parameters; the alternative was not having the tool the brief
   names.
8. **The briefing family is empty, not stubbed with a tool.** The brief says
   "family stubbed"; with an empty source list a `briefing_read` over an empty
   cache is precisely the 2026-06-21 failure mode. `roon`'s family *is* stubbed
   to `roon_status`, as the brief names it explicitly.

### 9. Tests, lint, and what is not verified

```
$ uv run ruff check .                                            All checks passed!
$ uv run pytest tests/rules/test_integrations.py tests/rules/test_scheduler.py
                                                                 110 passed in 0.94s
$ uv run pytest tests/rules/test_context.py                       47 passed in 7.91s
$ uv run pytest tests/test_import_smoke.py tests/test_log_masking.py \
      tests/test_prefix_warm.py                                   24 passed in 0.25s
```

(`bench/12/partD/03-lint-test.txt`, 2026-09-06T15:41–15:43Z. The last three
files are run because this part edits what they cover: `test_scheduler.py` the
scheduler, `test_context.py` `blocks.py` and `views.py`, and the last three
`app.py`. Part C's own files were not run from here and `make test` was not
run: two sessions share this box and concurrent pytest deadlocks it, so each
run was preceded by an empty `pgrep -a pytest`.)

`tests/rules/test_integrations.py` is 71 tests over: the backoff ladder
(10→20→40→80→160→320→600→600 and the reset, and the same ladder walked by a
flapping probe); registration on the first success and withdrawal on the first
failure, reflected in `registry.families()`, `registry.specs()`, an
`unknown tool` result, and the Self block text, through three flips; a family
registered once and not on every probe; a probe that raises; a probe that is
cancelled; the exact `state` row shape and its seven keys; the row written only
on change; `since` moving only on a transition; one `ledger` row per
transition; a store that refuses every write not costing the probe; six
sanitiser cases; the credentials-absent path for all three; the Self block's
four cases and `SELF.md`; the scheduler job registration, the first probe being
on the scheduler and not at start, the re-arm at the backoff delay, the `quiet`
rule, and the cancelled-probe re-arm; the briefing fetch job's three paths; and
the whole Home Assistant surface against an `httpx.MockTransport` stub,
including six refusals that send nothing.

Not verified:

- **No integration has ever been reached from this box.** All three are
  credential-less or source-less, so every "reachable" path in this part is
  exercised against a stub transport or a stand-in for `open_connection`. The
  Home Assistant tool bodies have never met a real Home Assistant, and the
  area template in particular is written from its documentation, not from an
  answer.
- **`roon_status` has never spoken to a Roon core**, and the 9330 default port
  is from Roon's extension documentation, not from a probe of Ryan's core.
- **The brain was not restarted**, so none of this is running on the robot;
  the installed unit is still task 11's build. Part E is where the probe jobs
  first run under `brain.service`.
- **The console API does not exist yet**, so the integration status shape is
  frozen in the contract and served only from `Brain.health()`; the `integration`
  SSE event has no emitter.
- **The 10 s healthy-probe floor has never run against anything real**, so its
  cost to a live Home Assistant is unmeasured.

## Part E: on the robot

_Not started._

## Acceptance

_Not started._
