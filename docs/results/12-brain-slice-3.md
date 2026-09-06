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
| `BRAIN_MEMORY_LEDGER_SOURCE` | `gateway` → **`memory`** | difference C1, closed by migration 0005 (see "Migration 0005") |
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

> **Superseded, same day.** Migration `0005_ledger_sources.sql` widened the
> CHECK and `BRAIN_MEMORY_LEDGER_SOURCE` now defaults to `memory`. The
> paragraph above is left as it was written, because it is the record of what
> Part C could do; the section **"Migration 0005"** below is what closed it,
> and the test named here was renamed with it.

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
| C1 | Part C.3 and `REWRITE-PLAN.md:697`: the memory tools write "a `ledger` row with `source='memory'`" | **CLOSED the same day by migration `0005_ledger_sources.sql` — see "Migration 0005".** What follows is what was true when Part C was written. **Not possible then, and not fixed there.** `brain/store/schema.sql:98-105` constrains `ledger.source` to `('model_gateway','scheduler','perception','gateway','integration')`; the live database carries the same CHECK (read-only check, 15:33Z) and rejects a `memory` row with `IntegrityError`. Widening it is a full table rebuild — `ledger_fts` is an external-content FTS5 index over `ledger` with three triggers, so migration `0005` would have to drop and recreate them the way `0002` did for `turns` — and `brain/store/` is not this part's to edit while another part works in the tree. The rows go in as `source='gateway'` (the source the tool loop's own `tool_loop` row already uses) carrying `"family": "memory"` and an `"event"`, and `BRAIN_MEMORY_LEDGER_SOURCE` flips them the moment the CHECK is widened. **Nothing has been written to the live store, so there is no data to migrate** — the change is a migration plus one env line. `docs/contracts/store.md`'s source list would need the sixth value too. |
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

## Migration 0005: `ledger.source` widens (a 6.1/6.4 addition)

_Written 2026-09-06 on the GX10. Closes difference **C1** (Part C, section 8)
and takes the four values `REWRITE-PLAN.md` 6.4 will need at the same time.
Nothing was written to the live store: the migration applies at the **next
brain start**, which the orchestrator does and records._

### What, and why now

Part C could not do what the brief asked. `ledger.source` has been
CHECK-constrained to five values since migration `0001` —
`('model_gateway','scheduler','perception','gateway','integration')` — so the
three memory tools' rows were rejected by SQLite as `source='memory'` and went
in as `gateway` with `"family": "memory"` in the payload, behind
`BRAIN_MEMORY_LEDGER_SOURCE`. That was recorded as difference C1.

Reviewing C1, the planning session decided:

> migration 0005 widens ledger.source now, adding memory and any source the
> mind's 6.4 shapes will need (name them from the plan: memory, mood, soma,
> appraiser, becoming), with the FTS rebuild done in the migration; flip
> BRAIN_MEMORY_LEDGER_SOURCE to memory once it lands so no row is ever
> mislabelled in the live store.

Two reasons it is done now rather than with 6.4. **The cost grows with the
table.** SQLite cannot `ALTER` a CHECK, so widening the column is a full
rebuild of `ledger`, and `ledger_fts` is an external-content FTS5 index over it
whose triggers and index rows must be dropped and rebuilt with it: 6.2 ms at
the 439 rows the store held in the task 11 fixture run, 470 ms at 56,192 rows
(measured below). **And a mislabelled row cannot be un-labelled.** A `gateway`
row that is really a memory write is indistinguishable from the tool loop's own
accounting except by a key inside the json, and `ledger.source` is what recall
reads to decide what may be put in front of the model
(`brain/context/recall.py`, `LEDGER_SOURCES`). Every row written between now
and 6.4 is honestly labelled or it is a lie in the store forever.

### The ten values, and where the plan asks for each

| value | added | who writes it |
|---|---|---|
| `model_gateway` | 0001 | the gateway's own per-request accounting |
| `scheduler` | 0001 | jobs: start, end, misfire, after-guard, "skipped, unreachable" |
| `perception` | 0001 | what the robot saw or heard about the room |
| `gateway` | 0001 | the brain talking to itself about a turn, including `tool_loop` |
| `integration` | 0001 | an integration's reachability transitions |
| **`memory`** | **0005** | `remember_fact`, `mark_moment`, `note_curiosity` — `REWRITE-PLAN.md:697`, "Model-facing writes (`remember_fact`, `mark_moment`, `note_curiosity`) are brain tools calling the same functions" |
| **`mood`** | **0005** | 6.4's mood model — `REWRITE-PLAN.md:676-681`, and `:680` names "the like/dislike association ledger" as a ledger |
| **`soma`** | **0005** | `REWRITE-PLAN.md:681-682`, "soma's five vitals with hysteresis, anesthesia reset, refractory and intent ledger" |
| **`appraiser`** | **0005** | `REWRITE-PLAN.md:684`, "the appraiser's JSON output contract and its six-step prompt" — a json output per appraisal is a `ledger` row of json |
| **`becoming`** | **0005** | `REWRITE-PLAN.md:686`, "the becoming digest schema and run order with the resume-only-missing guard" |

**The one other ledger writer 6.4 names needs no new value.**
`REWRITE-PLAN.md:711-713`: music scrobbling and the briefing fetch "record
'skipped, unreachable' in the ledger instead of failing". Those are scheduler
jobs against an integration, so `scheduler` and `integration` already carry
them.

**What was deliberately not added.** The other 6.4 engines the plan names —
drives ("pure functions of the ledgers", `:682`), taste, rituals, episodic
L1–L3, people tiers, intentions, predict, the reflective faculties (`:682-690`)
— are described as *readers* of the ledgers or as keyed state, not as ledger
writers. Naming a source costs nothing until something writes it, but guessing
one that never gets used puts a value in a frozen contract for no reason. When
one of them turns out to need its own source it takes its own migration, on a
bigger table; that is the cost this file accepts on their behalf for the five
it can cite from the plan today.

**The four mind values are declared and not yet written.** Zero rows carry
them. They exist so that 6.4 does not need a rebuild to start writing.

### The rebuild

`brain/src/brain/store/migrations/0005_ledger_sources.sql`, following `0002`'s
worked example for `turns`:

1. drop the three `ledger_fts` triggers and the `ledger_fts` table — it is
   external content (`content='ledger'`), so it must not outlive the table it
   points at, and `ALTER TABLE ... RENAME` does not rewrite another virtual
   table's `content=` argument;
2. `CREATE TABLE ledger_new` identical but for the ten-value CHECK;
3. `INSERT INTO ledger_new SELECT ... FROM ledger ORDER BY id` — ids and order
   preserved, no `CAST`, no defaulting, nothing touched;
4. `DROP TABLE ledger`, then rename under `PRAGMA legacy_alter_table = ON` so
   SQLite does not re-parse every view while `ledger` does not exist;
5. recreate `ledger_source_ts`, then `ledger_fts` and its three triggers
   **character for character as `0004` and `schema.sql` declare them**;
6. `INSERT INTO ledger_fts (ledger_fts) VALUES ('rebuild')` — the FTS rebuild
   is done inside the migration, as the decision asks.

`PRAGMA foreign_keys` is off around it (SQLite's own recipe) and back on after.
The whole thing is one `BEGIN ... COMMIT`: `migrate.py` runs each file with
`executescript` on an autocommit connection, so the migration's own transaction
is what makes it land whole or not at all.

`schema.sql` carries the widened CHECK too, so a fresh database is created with
it by `0001` and then runs `0005` anyway — the rule `0002` set. That is correct
there because the new CHECK is a strict superset of the old one (the copy
changes no row) and the FTS rebuild reproduces the same index over zero rows as
over a year of them.

### Verification, on real databases

Script `bench/12/migration0005/verify_0005.py`, output
`bench/12/migration0005/00-verify.txt`. The fixture is a **copy** of
`bench/11/partF/runs/continuous/store-snapshot.sqlite` (2.4 MB, schema 4,
migrations 1, 2, 4) in the session scratchpad. The live store was never opened.

```
cp bench/11/partF/runs/continuous/store-snapshot.sqlite "$SCRATCH/snap-base.sqlite"
uv run python bench/12/migration0005/verify_0005.py "$SCRATCH"
```

| check | result |
|---|---|
| fresh database | `schema_version = 5`, `schema_migrations = [1, 2, 4, 5]`, CHECK lists the ten |
| fresh: `source='memory'` / `'mood'` | ACCEPTED |
| fresh: `source='bogus'` | REFUSED, `CHECK constraint failed` |
| snapshot before | schema 4, CHECK lists five, `source='memory'` REFUSED |
| snapshot ledger before | **439 rows**, ids **1..439**, `gateway` 216 / `model_gateway` 219 / `scheduler` 4 |
| snapshot ledger after | **439 rows**, ids **1..439**, same source counts, **row sha256 `3cedf5aecc650631` before and after** (every column of every row, byte for byte) |
| `turns` | 192 rows before and after — untouched |
| `ledger_fts` MATCH, before → after | `reachy` 350 → **350**, `event` 197 → **197**, `reason` 405 → **405**, `false` 186 → **186** (terms picked from the snapshot's own json, not guessed) |
| `ledger_fts` with a `source` filter, before → after | `{reachy: 210, event: 197, reason: 186, false: 186}` → identical (`source` still filters without a join, which is how recall reads it) |
| after: `source='memory'` | ACCEPTED, and the recreated insert trigger indexed it (1 hit) |
| after: `source='bogus'` | REFUSED |
| `PRAGMA integrity_check` / FTS `'integrity-check'` | `ok` / `ok` |

**Timing** (GX10, local NVMe, warm page cache):

| database | ledger rows | file | 0005 alone | whole `Store.open` |
|---|---|---|---|---|
| task 11 Part F snapshot | 439 | 2.4 MB | **6.2 ms** | **6.8 ms** (connect + PRAGMAs + sqlite-vec + migrate + views) |
| the same snapshot, ledger blown up 128× | 56,192 | 82.5 MB | **470 ms** | — |
| empty file (0001–0005 from nothing) | 0 | — | — | **10.9 ms** |

The scale row is there because the migration blocks `brain.service` starting.
At the size the live store is likely to be (task 11 recorded a few thousand
ledger rows) this is tens of milliseconds; even two orders of magnitude larger
it is under half a second, and the FTS rebuild is the bulk of it.

### What changed

| file | change |
|---|---|
| `brain/src/brain/store/migrations/0005_ledger_sources.sql` | **new**: the rebuild, with the reasoning and the plan citations in its header |
| `brain/src/brain/store/schema.sql` | the head of the schema carries the ten-value CHECK, so a fresh database gets it directly; the `ledger_fts` comment names `memory` as a source recall reads |
| `brain/src/brain/context/recall.py` | `LEDGER_SOURCES` gains `memory` — see below |
| `brain/src/brain/tools/config.py` | `DEFAULT_MEMORY_LEDGER_SOURCE = "memory"` |
| `brain/src/brain/tools/memory.py` | the "why `gateway`" section becomes "`source='memory'`, since 0005" |
| `docs/contracts/store.md` | the `ledger` row lists ten values; a new `ledger.source` section gives the table above; **the numbering rule now says the next migration is `0006`** |
| `tests/contract/test_store.py` | +4 tests (below) |
| `tests/rules/test_tools_memory.py` | C1's test becomes its opposite; +1 test that the label is what recall filters on |
| `tests/rules/test_tools_families.py` | the default assertion flips to `memory`; the env-override case now uses `gateway`, so it still proves the env is read |
| `bench/12/migration0005/` | the verification script and its output |

**`recall.py` needed the edit.** Its FTS leg does filter on source —
`where={"ledger_fts": ..., "source": list(LEDGER_SOURCES)}` — and
`LEDGER_SOURCES` was `("perception", "integration", "scheduler")`. `memory` is
added; the four mind values are **not**. The reason is in
`brain/tools/memory.py`'s own docstring, which has claimed since Part C that a
remembered fact is "findable by recall in the same session" — that was **false**
while the rows wore `gateway`, the one source recall must skip, and it is true
from 0005 on. `mood`, `soma`, `appraiser` and `becoming` are the robot's inner
accounting; whether any of it should be recallable is 6.4's call when it writes
its first row.

### Tests

`pgrep -a pytest` empty before each run.

```
uv run pytest tests/contract/test_store.py tests/rules/test_tools_memory.py \
    tests/rules/test_recall.py tests/rules/test_turn_integration.py -q
```

**128 passed** (test_store 51, test_tools_memory 43, test_recall 30,
test_turn_integration 4). With `tests/rules/test_tools_families.py` added
(23), **151 passed**. `make lint` — `All checks passed!`.

New in `tests/contract/test_store.py`, all against a **real v4 database built
by the real migrator** (`_v4_database`, the same trick `_v1_database` uses for
0002: today's `schema.sql` with the CHECK put back to five values, then the
real `0001`, `0002` and `0004` run over it):

- `test_migration_0005_a_fresh_database_declares_all_ten_sources`
- `test_migration_0005_the_memory_tools_source_is_accepted_and_a_bogus_one_is_not`
- `test_migration_0005_widens_a_version_4_database_and_keeps_its_ledger_rows` —
  one row of every pre-0005 source, ids and payloads compared after
- `test_migration_0005_keeps_the_index_and_rebuilds_ledger_fts_over_the_new_table`
  — a pre-migration row still MATCHes, the `source` filter still selects, a row
  written afterwards is indexed by the recreated trigger, `ledger_source_ts`
  survives, `integrity_check` is ok

In `tests/rules/test_tools_memory.py`,
`test_the_ledger_source_is_the_knob_and_the_schema_refuses_memory` becomes
`test_the_ledger_source_is_memory_and_the_knob_is_still_the_way_back` (default
writes `memory`; the knob still writes `gateway`; `bogus` still fails cleanly),
plus `test_the_source_is_what_recall_filters_on`.

### For the orchestrator: two things at the next brain start

1. **The live store migrates itself.** `~/.local/share/hexapod/hexapod.db` is
   at schema 4 and was not touched by this work. `brain.service` applies 0005
   at its next start, in one transaction, in about the timings above. Record
   `state.schema_version = 5`, `schema_migrations` = `[1, 2, 4, 5]` and the
   `ledger` row count before and after.
2. **The env file may still pin the old value, which would defeat the point.**
   The default in code is now `memory`, but `BRAIN_MEMORY_LEDGER_SOURCE` is
   read from the environment first and `deploy/brain.env.example:474` still
   says `BRAIN_MEMORY_LEDGER_SOURCE=gateway` (with the now-stale comment "Set
   this to `memory` ONLY after a migration widens the CHECK" — it has). If
   `~/.config/hexapod/brain.env` carries that line, the tools keep writing
   `gateway` and rows go on being mislabelled. `deploy/` was outside this
   agent's scope and was **not** edited: the example line and the live env line
   both need to become `memory` (or be removed) at the same restart that
   applies the migration. **This is unverified from here** — the env file is
   0600 and was not read.

## Part E: on the robot

Ten harness-fed turns on the slice-3 brain, **2026-09-06 16:02:45 – 16:10:30
UTC**, on `gx10-1`, against the deployed robot at `10.0.0.43` with both of its
sockets attached. Everything below is under **`bench/12/partE/`**; read
`SUMMARY.md` first, then `runs/tools/arm-summary.md`, `runs/tools/tool-rows.md`
and `runs/tools/pacing-rows.md`.

This is `docs/results/11-addendum.md`'s `## Measurement` procedure repeated on
this slice, with that section's scripts reproduced under `bench/12/partE/` in
the same layout (`set_knob_and_restart.sh`, `fixture_keepalive.sh`,
`one_turn.py`, `arm_summary.py`, `pacing_rows.py`, `probes.sh`,
`metrics_sample.sh`, `box_snapshot.sh`) and one arm instead of two. Four files
are new because slice 3 is: `make_prompts.py`, `stt_check.py`, `tool_rows.py`
and `joined_rows.py`. `arm_summary.py` gained exactly one option, `--only`,
which restricts the table and every percentile to named positions in
`run_ids.txt` so the two five-turn sets are computed by the same arithmetic as
the whole arm.

### The box, and the brain that was measured

`02-before-versions.txt` (15:58:34Z) and `03-box-pre-run.txt`.

```
$ git rev-parse HEAD          -> 223029d9c17c7d775f92d60ac17507af91627fa6
$ uname -r                    -> 6.17.0-1032-nvidia
$ nvidia-smi driver / CUDA    -> 580.173.02 / 13.0
$ uv --version / python -V    -> 0.12.9 / 3.12.14
$ curl :8000/version          -> {"version":"0.28.0"}
$ curl :8000/v1/models        -> tier-a = unsloth/Qwen3.8-27B-NVFP4, max_model_len 65536
$ systemctl --user is-active brain stt-nemo-speech tier-a-vllm tier-b-vllm tts-qwen3-vc
  active active active active active
```

Engine uptimes, unchanged throughout: `tier-a-vllm` since 05:51:50Z
(`MainPID=2306`), `tier-b-vllm` 05:54:53Z, `stt-nemo-speech` 05:57:07Z,
`tts-qwen3-vc` 09:10:23Z. **The brain was not restarted by this pass**: it is
the slice-3 process started at **15:55:49Z**, `MainPID=748437`, `NRestarts=0`,
recorded in `00-restart-slice3.txt` and `01-health-slice3.json`.
`set_knob_and_restart.sh` is reproduced here for the layout and was not run;
`BRAIN_DECODE_PACING` was read with `grep -n '^BRAIN_DECODE_PACING'` only and
is **`first_clause_hold`** on line 97, the live setting, unchanged before and
after (`03-box-pre-run.txt`, `runs/tools/box-after.txt`). No engine unit was
started, stopped or restarted.

`/health` at the start of the pass: `status ok`, `prefix_tokens` **14112**,
`prefix_block {tokens 1568, source metrics}`, `prefix_warm {prompt 14319,
cached 12544, ms 1607}`, `schema_version` 4, gates all `shadow`, recall
available (`load_ms` 183), `store_socket` null, `decode_pacing {mode
first_clause_hold, hold_max_s 4.0, abort true, request1_max_tokens 40}`,
**`tools {count 7, families [camera, deep_think, memory, web], names [camera,
deep_think, mark_moment, note_curiosity, remember_fact, web_fetch,
web_search], max_iterations 8}`**, and all three integrations `reachable:
false` with the credentials file absent. `ledger` was at id 905, `runs` at 436.

### Step 1: does a turn reach the whole 14,112-token prefix?

The brief asked this because the start-up warm reported `cached 12544` — eight
of the nine 1,568-token blocks — the ninth being the prelude, which had not
been sent before the warm. Two turns on session `parte-probe`, which the Pi is
not on (`04-throwaway-turn-prefix.txt`, `04b-throwaway-turn-prefix-2.txt`):

| | prompt | cached | uncached | TTFT | total |
|---|---|---|---|---|---|
| first turn after the restart | 15,946 | **0** | 15,946 | 7,366 ms | 10,575 ms |
| the identical turn again | 15,849 | **14,112** | 1,737 | 1,032 ms | 3,673 ms |

**Yes, from the second turn on.** The first turn pays a full 15,946-token
prefill, and the reason is worth recording: the start-up warm is issued with no
`tools` field, so the prompt the turns actually send — the same context with
seven function definitions rendered into it by the chat template — is a
*different* prefix and starts cold. The warm warms something the brain no
longer sends. Not changed here; the fix is a warm that carries the registry.

### Step 2: the fixture, and the ten inputs

`05-fixture-rows.txt`: `bench/11/partD/fixture_rows.py` wrote its 18 rows
(room 87 tokens, self 117, 204 together against the 500-token tail budget),
and `fixture_keepalive.sh` re-ran it every 120 s for the whole arm so the
`state.room_now` row stayed inside `ROOM_FRESH_S = 360`, started and stopped by
PID (`runs/tools/keepalive.pid.txt`).

`inputs.tsv` is **five inputs carried from `bench/10/inputs.tsv`** — task 10's
seeded orders **1, 2, 3, 5 and 6** (`5639-40744-0009`, `4970-29095-0034`,
`6829-68769-0028`, `1580-141083-0008`, `121-127105-0032`), byte for byte with
their sha256s; task 10's order 4, "THINKING OF ALL THIS I WENT TO SLEEP", was
deliberately left out because Part F and the addendum both had the VAD split it
— and **five that invite a tool**. The corpus has no sentence that invites a
tool, so those five were synthesised on the box's own TTS engine
(`make_prompts.py`, 127.0.0.1:8013, voice `ref_voice`, 24 kHz mono downsampled
to the 16 kHz PCM16 contract 2.1 wants) and each was fed once through the real
microphone socket with `?drive=0` — transcribe, submit nothing, on a session
the Pi is not on — to check the STT would not mishear them (`stt_check.py`,
`07-stt-check.txt`): **5 of 5 exact** after case and punctuation.

| # | id | what is said | invites |
|---|---|---|---|
| 2 | `parte-camera` | "What do you see right now?" | camera |
| 4 | `parte-memory` | "Remember that the spare key is in the blue tin on the kitchen shelf." | memory |
| 6 | `parte-deepthink` | "Think hard about whether we should move the router into the hallway, and tell me the main trade-off." | deep_think |
| 8 | `parte-homeassistant` | "What is the light in the kitchen doing right now?" | home_assistant (**not live**) |
| 10 | `parte-web` | "What's the weather in Vancouver right now?" | web |

They are interleaved with the carried five so both sets see the same ambient
conditions.

### The commands

```
bash bench/12/partE/box_snapshot.sh "<heading>"            > <arm>/box-before.txt
uv run python bench/12/partE/one_turn.py --session parte-probe --text "..."
uv run python bench/11/partD/fixture_rows.py --store ~/.local/share/hexapod/hexapod.db
uv run python bench/12/partE/make_prompts.py
uv run python bench/12/partE/stt_check.py
bash bench/12/partE/fixture_keepalive.sh <arm>/fixture-keepalive.log 120   # by PID
bash bench/05/gpu_sample.sh 2400 <arm>/gpu.csv                            # by PID
bash bench/12/partE/metrics_sample.sh 2400 <arm>/vllm-metrics.csv         # by PID
uv run python bench/10/mic_feed.py --drive-speak 0 --inputs bench/12/partE/inputs.tsv \
    --out <arm> --label parte-tools --turn-timeout 420 --driven-grace 240
uv run python bench/10/pi_summary.py --chain <arm>/chain.json --out <arm>/measure.md \
    --label parte-tools                     # NO --ssh; see "Deviations"
uv run python bench/12/partE/joined_rows.py <arm> --append
python3 bench/10/runs/arm_table.py <arm>/store-snapshot.sqlite <arm>/run_ids.txt
python3 bench/12/partE/arm_summary.py <arm> [--only 1,3,5,7,9 | --only 2,4,6,8,10]
python3 bench/12/partE/pacing_rows.py <arm>
python3 bench/12/partE/tool_rows.py <arm>
bash bench/12/partE/probes.sh <arm> parte-tools memory
```

### The ten turns

`runs/tools/arm-summary.md` (the full table), `runs/tools/tool-rows.md` (the
tool loop), `runs/tools/pacing-rows.md` (the hold). Ten of ten produced a run;
**nine reached `FINAL`, one `ERROR`**. Seconds unless stated.

| # | input | invites | run | tools called (name, ms, error) | eos>final | TTFT | eos>tts req | **eos>audio** | fc>fa | total | prompt | cached | uncached | recall ms | hold_s / release | `runs.gate` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `5639-40744-0009` | — | `r1731e8f54e9e` | `camera` 6688 ok; `mark_moment` 0 ok | 0.393 | 26.022 | 26.708 | **29.853** | 3.145 | 34.04 | 16347 | 14112 | 2235 | 24.854 | 0.000 / — | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 2 | `parte-camera` | camera | `r12d7b36da7a5` | `camera` 11726 ok; `note_curiosity` 2 ok | 0.365 | 16.209 | 18.066 | **21.771** | 3.706 | 77.18 | 16482 | 14112 | 2370 | 25.132 | 0.000 / — | `presence:daemon-stale rest:awake floor:classifier:respond` |
| 3 | `4970-29095-0034` | — | `r80194b0c6b1e` | none | — | — | 1.177 | **11.336** | 10.160 | 27.24 | 16019 | 15680 | 339 | 30.689 | 4.000 / `cap` | `... floor:shadow:margin:ambient admission:queued` |
| 4 | `parte-memory` | memory | `r67301a7a88ca` | **none** | 0.393 | 1.978 | 4.063 | **5.081** | 1.018 | 27.48 | 16064 | 15680 | 384 | 25.643 | 1.003 / `audio_sent` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` |
| 5 | `6829-68769-0028` | — | `r11c9aecfb70d` | `camera` 14246 ok | 0.397 | 1.146 | 3.117 | **4.029** | 0.912 | 43.25 | 16245 | 14112 | 2133 | 18.616 | 1.003 / `audio_sent` | `presence:daemon-stale rest:awake floor:solo` |
| 6 | `parte-deepthink` | deep_think | `r47c30d30532b` | `deep_think` 0, **`arguments are not JSON`** | 0.364 | — | — | **—** | — | — | 15941 | 14112 | 1829 | 32.577 | 0.000 / — | `presence:present rest:awake floor:classifier:respond` |
| 7 | `1580-141083-0008` | — | `r236a91edf5cd` | none | 0.366 | 2.723 | 4.236 | **4.830** | 0.594 | 33.61 | 16122 | 15680 | 442 | 24.749 | 1.003 / `audio_sent` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` |
| 8 | `parte-homeassistant` | home_assistant | `rff625ef69402` | `camera` 8301 ok | 0.364 | 5.842 | 16.485 | **20.206** | 3.721 | 33.07 | 16207 | 14112 | 2095 | 19.010 | 0.000 / — | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 9 | `121-127105-0032` | — | `r3557dacb1541` | none | 0.364 | 2.654 | 4.421 | **5.325** | 0.904 | 15.50 | 16036 | 15680 | 356 | 20.826 | 1.006 / `audio_sent` | `presence:present rest:awake floor:shadow:classifier:ambient` |
| 10 | `parte-web` | web | `rb589eb4239b6` | `web_search` 1246 ok | 0.392 | 1.972 | 2.956 | **3.872** | 0.916 | 38.25 | 16499 | 14112 | 2387 | 23.365 | 1.003 / `audio_sent` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` |

Turn 3 is the only turn that is **not `clean`**: the VAD split utterance 3 and
the harness kept the second half, whose mic row is anchored on `first_delta` —
task 10's rule, unchanged. Its trace also carries `admission:queued`, so the
addendum's item 3 held here too. Every `gate` ledger row reads
`"modes": {"presence": "shadow", "rest": "shadow", "floor": "shadow"}` and
`"admit": true`; recall ran on all ten, 18.6–32.6 ms against the 400 ms
deadline, hits 2–6.

**Underruns are absent from this table** and that is a deviation, not a zero:
no Pi journal was read. See "Deviations" below.

**Tokens per request.** `prompt` and `cached` on the `runs` row are the sum
over the turn's Tier A requests. The four turns whose request 1 aborted at a
clause price the continuation alone and are inside the 500-token tail budget
(169.5–221.0 uncached per request). The six turns that carried a tool-bearing
first request read 1,066–2,370 uncached per request, which is the tool
definitions and the tool results, not the volatile tail; that comparison is
recorded rather than divided, the way the addendum recorded its own.

### The tool loop, per turn

`runs/tools/tool-rows.md`. All ten turns carry a `tool_loop` ledger row with
`tools_offered: 7`, `max_iterations: 8`, **`cap_hit: false`** and
**`final_no_tools: false`**.

| # | run | iterations | calls | loop ms |
|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | 2 | 2 | 6688 |
| 2 | `r12d7b36da7a5` | 2 | 2 | 11728 |
| 3 | `r80194b0c6b1e` | 0 | 0 | 0 |
| 4 | `r67301a7a88ca` | 0 | 0 | 0 |
| 5 | `r11c9aecfb70d` | 1 | 1 | 14246 |
| 6 | `r47c30d30532b` | 1 | 1 | 0 |
| 7 | `r236a91edf5cd` | 0 | 0 | 0 |
| 8 | `rff625ef69402` | 1 | 1 | 8301 |
| 9 | `r3557dacb1541` | 0 | 0 | 0 |
| 10 | `rb589eb4239b6` | 1 | 1 | 1246 |

The eight `tool_calls` rows, with the arguments the model wrote:

| # | tool | arguments | ms | error | result |
|---|---|---|---|---|---|
| 1 | `camera` | `{"question": "Who is in the room besides Ryan, and what are they holding or doing?"}` | 6688 | — | `ok: true`, 1920x1080 -> 640x360, 150664 -> 41153 bytes, fetch 44 ms |
| 1 | `mark_moment` | `{"moment": "A child's voice ... \"Mother dear father, do you hear me?\" ...", "significance": "normal"}` | 0 | — | `ok: true`, `ledger_id: 932` |
| 2 | `camera` | `{}` | 11726 | — | `ok: true`, 184371 -> 47798 bytes, fetch 41 ms |
| 2 | `note_curiosity` | `{"question": "Is that model shuttle on the wall an actual piece ...", "topic": "space shuttle model", "why": "..."}` | 2 | — | `ok: true`, `key: curiosity.is-that-model-shuttle-on-the-wall-an-ac-7fc56350`, `status: open` |
| 5 | `camera` | `{}` | 14246 | — | `ok: true`, 139756 -> 37933 bytes, fetch 42 ms |
| 6 | `deep_think` | `"{\"question\": \"Should a home router be moved ... signal coverage` | 0 | **`arguments are not JSON (Unterminated string starting at: line 1 column 14 (char 13))`** | the error string, returned to the model as a result |
| 8 | `camera` | `{"question": "is the kitchen light on right now?"}` | 8301 | — | `ok: true`, 197707 -> 45280 bytes, fetch 79 ms |
| 10 | `web_search` | `{"query": "Vancouver weather now", "max_results": 3}` | 1246 | — | `ok: true`, `count: 3` |

Four `camera` calls, all `ok`, all against the Pi's debug API, all downscaled
1920x1080 -> 640x360 with the frame fetch itself 41–79 ms — the tool's 6.7–14.2
s is the Tier A vision call, not the GET. Two memory writes. One `web_search`.
One `deep_think` that never ran.

### Turn 6: the hold's 40-token request 1 truncates a tool call, and the turn dies

The most important thing this pass found, and it is a slice-3-meets-slice-2
interaction, not a tool bug.

`first_clause_hold` issues **request 1 with `max_tokens=40`** and aborts it on
the delta that completes the first clause. A turn that *opens* with a tool call
emits no text, so there is no clause boundary, the abort never fires, and
request 1 runs to the ceiling — cutting the `arguments` string mid-JSON. From
`runs/tools/pacing-rows.md` and the `model_gateway` rows:

```
16:07:27.201Z  run=r47c30d30532b  prompt=15941 cached=14112 comp=40
               finish_reason=tool_calls   <- comp == request1_max_tokens
16:07:27.205Z  run=r47c30d30532b  error=EngineError
               "tier a: HTTP 400: Unterminated string starting at: line 1 column 14 (char 13)"
```

`decode_pacing` for that run: `requests 1, abort_used false, first_clause_chars
0, hold_s 0.0, completion_tokens 40`. The `tool_calls` row records the parse
error as the tool's own error, correctly — a tool error is a result, never an
exception — but the loop then appended the assistant message *carrying the
malformed `tool_calls` entry*, and **Tier A rejected the continuation with HTTP
400**. That is a provider error, so the run terminated `ERROR` with an empty
reply and no audio. `runs.error`:
`EngineError: tier a: HTTP 400: {"error":{"message":"Unterminated string starting at: line 1 column 14 (char 13)", ...}}`.

**Three of the four turns whose tool call landed on request 1 hit exactly 40
completion tokens** (turns 1, 6 and 8); two survived only because their JSON
happened to close inside the ceiling. The two turns whose tool call landed on
the *continuation* — 5 (`comp 24`) and 10 (`comp 42`) — were never capped,
because the model spoke a preamble first ("Let me check that for you."), the
abort fired at that clause, and the tool call came on the unbounded request 2.

**The diagnosis is closed by a probe, not by argument** (`09-probe-deep-think.txt`,
16:12:57Z). The same question on session `parte-probe`, a `/robot` text session
— which cannot take the hold path by design (task 11's addendum: "a `/robot`
text session **cannot** take the hold path"; `turn/pacing.py:103-111`) — gave
valid arguments and ran the tool:

```
tool_calls 10  deep_think  36912 ms  no error
  {"question": "Should a home router be moved from the living area ... Weigh: (1) coverag...
tool_calls 11  camera      5112 ms  no error
runs row: FINAL prompt 16653 cached 14112 completion 274 ttft 1074 ms total 101108 ms
tool_loop: iterations 2, calls 2, ms 42024, cap_hit false
```

So `deep_think` works, inside its **90 s** deadline and **960**-token budget
(`tools/config.py:90-91`), and nowhere near the 120 s stall watchdog
(`engine.py:128`). What does not work is `deep_think` (or any long-argument
tool) called from a turn under `first_clause_hold` that has nothing to say
first. **This is a bug and it is not fixed here** — fixing it mid-measurement
would have invalidated the arm, and no code was changed by this pass. The
smallest fix is that request 1's ceiling must not apply once the stream has
started emitting a `tool_call` delta.

### Turn 8: Home Assistant is not live, and the model did not say so

The expected behaviour was the model saying home control is unavailable, from
the Self block, with no tool call. **That is not what happened.** All three
integrations are unreachable and register no family, so there was no
integration tool to call; the model instead called **`camera`** with
`{"question": "is the kitchen light on right now?"}` and answered from the
frame:

> [EMOTION:curious] Looks like it's off right now. From where I can see, the
> room is lit by daylight from the window, and I don't see the overhead kitchen
> light on. [EMOTION:curious] It's odd, given that's been on your mind.

No sentence of the reply says home control is unavailable. This is a real
result about the Self block's unreachable line: it is rendered
(`state.integration.home_assistant.line`) but it did not stop the model
inventing another route to the answer, and the answer it gave is about the
office it can see, not the kitchen. Recorded, not fixed.

### Turn 4: the memory invite that produced no tool, and the one rephrase

Turn 4's transcript was exact ("Remember that the spare key is in the blue tin
on the kitchen shelf."), the `tool_loop` row is `iterations 0, calls 0`, and
the reply was:

> You didn't say anything — just sent a "go on" with no question behind it. ...

Part E allows one rephrase. `probes.sh <arm> parte-tools memory`
(`08-probe-memory-retry.txt`, 16:12:37Z), on session `parte-probe`:

```
text: "Please store this so you don't forget it: the spare key is in the blue tin
       on the kitchen shelf."
reply: "Got it — spare key, blue tin, kitchen shelf. I'll keep that close."
tool_calls 9  remember_fact  3 ms  no error
  {"who": "ryan", "fact": "The spare key is kept in the blue tin on the kitchen shelf.",
   "kind": "state", "provenance": "stated", "pin": true}
ledger remember_fact: key = fact.ryan.state.the-spare-key-is-kept-in-the-blue-tin-o-c3a35697
tool_loop: iterations 1, calls 1, ms 3
runs row: FINAL prompt 16170 cached 15680 uncached 490 completion 19 total 11657 ms
```

Both attempts are recorded. `camera` needed no rephrase — it was called on
four separate turns unprompted — so `probes.sh` was run with `memory` only.

### p50 / p90, nearest rank, and task 11's arms

`runs/tools/arm-summary.md` and its three `--only` siblings. The brief's split
is by **what the input invited**; because the model called tools on two turns
that invited none and none on a turn that invited one, the split by **what the
model actually did** is given beside it, and it is the more informative of the
two.

| metric | five carried inputs (1,3,5,7,9) | five tool-inviting (2,4,6,8,10) | the six that called a tool | the four that called nothing | 11's `off` | 11's `first_clause_hold` |
|---|---|---|---|---|---|---|
| clean turns | 4 of 5 | 5 of 5 | 5 of 6 | 3 of 4 | 9 | 10 |
| eos > final | 0.366 / 0.397 | 0.365 / 0.393 | 0.392 / 0.397 | 0.366 / 0.393 | 0.393 / 0.393 | 0.392 / 0.413 |
| TTFT (send > first delta) | 2.654 / 26.022 | 1.978 / 16.209 | 5.842 / 26.022 | 2.654 / 2.723 | 1.199 / 1.761 | 1.199 / 2.588 |
| eos > first TTS request | 4.236 / 26.708 | 4.063 / 18.066 | 16.485 / 26.708 | 4.236 / 4.421 | 2.472 / 3.358 | 2.883 / 4.528 |
| **eos > first audio sent** | **4.830 / 29.853** | **5.081 / 21.771** | **20.206 / 29.853** | **5.081 / 5.325** | 5.823 / 7.067 | **3.795 / 6.794** |
| first clause > first audio | 0.904 / 3.145 | 1.018 / 3.721 | 3.145 / 3.721 | 0.904 / 1.018 | 3.698 / 3.710 | 0.906 / 2.266 |
| total (eos > audio.end) | 33.61 / 43.25 | 33.07 / 77.18 | — | — | 17.77 / 33.13 | 21.54 / 31.23 |
| prompt tokens per turn | 16122 / 16347 | 16207 / 16499 | — | — | 16143 | 16161 |
| cached tokens per turn | 14112 / 15680 | 14112 / 15680 | — | — | 15680 | 15680 |
| uncached per request | 221.0 / 2235.0 | 1829.0 / 2370.0 | — | — | 463 / 506 | 481 / 523 |
| recall, end to end (ms) | 20.826 / 24.854 | 25.132 / 32.577 | — | — | 22.721 / 29.724 | 30.792 / 33.285 |
| underruns | **not captured** | **not captured** | — | — | 11 / 10 turns | 18 / 10 |

Over all ten turns: eos > first audio **5.081 / 29.853 s**, first clause >
first audio 0.916 / 3.721 s, total 33.61 / 77.18 s.

Three things have to be said before any of that is read across to task 11.

1. **A tool turn costs about four times the first audio of a turn that calls
   nothing**: 20.206 s p50 against 5.081 s. That is the headline of Part E,
   and it is the `camera` tool's Tier A vision call (6.7–14.2 s) plus a second
   full-prefix request, in front of the first spoken word.
2. **The comparison is not like for like.** Task 11's arms sent no `tools`
   field; every request here carries seven function definitions, and six of the
   ten turns issued two or three Tier A requests where the addendum's turns
   issued one or two. The turns that called nothing (5.081 s p50) are the
   nearest thing to a comparable, and they are **1.29 s slower** than the
   addendum's `first_clause_hold` arm (3.795 s) and **0.74 s faster** than its
   continuous arm (5.823 s).
3. **The p90s over five turns are the maximum by construction**, and one of
   the two five-sets contains a turn (6) that produced no audio at all.

The hold itself still behaves as the addendum measured it: six turns took the
abort path with `first_clause_chars` 28–75, `hold_s` 1.003–1.006 and release
`audio_sent` on five of six; turn 3's release is **`cap`** at the full 4.0 s,
its first audio 11.336 s, and it is the queued turn.

### The run's health

`runs/tools/tier-a-window.txt`, `metrics-check.txt`, `gpu-summary.txt`.

* **`tier-a-vllm.log` gained 560 lines and not one error**: `0` matching
  `ERROR|Traceback|Exception|CRITICAL`, `0` matching
  `abort|cancel|disconnect`. Turn 6's rejection appears only as
  `INFO: "POST /v1/chat/completions HTTP/1.1" 400 Bad Request`. 37 chat
  completions in the window. Prefix cache hit rate held at **94.3 %**.
* **`/metrics` at 1 Hz, 466 samples** (16:02:33 – 16:10:30Z):
  `num_requests_running` never above **1**, `num_requests_waiting` never above
  **0**, last sample 0/0, and both back to 0 within **0–2 s** of every one of
  the ten turns' terminal `runs` rows. Nothing was left decoding behind an
  abort or behind the 400.
* **Nine `model_gateway` rows carry `error: "GeneratorExit"`** — one per
  aborted request 1, the addendum's documented shape — and the only other Tier
  A error in the window is turn 6's `EngineError`.
* **GPU 1 Hz, 479 rows**: 33.97 W p50 / 78.14 W max, 96 % utilisation, 54 C
  p50 / 63 C max, **0 throttled samples**.
* All three integrations stayed `reachable: false` for the whole pass and
  registered no family; the backoff walked from 10 s to the 600 s ceiling over
  8 probes (`10-final-health.json`).

### Deviations, and what is NOT verified

1. **No Pi journal was read, so `underruns` and `behind %` are absent from
   every table above.** This session's rule was that nothing reaches the robot
   beyond `mic_feed`'s turns on the brain's WebSocket and the camera tool's
   read-only frame GET, and `pi_summary.py --ssh` is a `journalctl` over SSH on
   the Pi. It was therefore run **without `--ssh`**, which means it writes no
   `### Joined` table — and that table is what `arm_summary.py` parses for
   `eos > tts req`, `eos > audio` and `audio`. Those three do **not** come from
   the journal: `pi_summary.join_turn` derives them from the two `turn_marks`
   rows the *brain* wrote. `bench/12/partE/joined_rows.py` therefore rebuilds
   the section from `chain.json` by importing `split_rows` and `join_turn`
   unchanged, with `Pi wall s`, `underruns` and `behind ms` left as `-`.
   Separately, and as the brief asked: **`bench/10/pi_summary.py` does mask
   `token=` at capture** — `fetch_journal` passes `journalctl`'s stdout through
   `mask_secrets` before returning, so no caller can write an unmasked journal
   — confirmed by reading `pi_summary.py:183-224`. It was a rule that stopped
   the journal being pulled, not a doubt about the masking.
2. **Ryan was absent**, so Part E's "if Ryan is at the robot, the same five
   spoken" was skipped. Nothing was spoken by a person into the robot.
3. **Five of the ten inputs are synthesised speech, not LibriSpeech**, so the
   two halves are not the same kind of audio. The carried five are 19th-century
   prose the persona has to make sense of, which is why three of them read as
   confused replies; that is task 10's known cost of the corpus, not a slice-3
   regression.
4. **The retry and diagnostic probes ran on `parte-probe`, not on the robot's
   own session.** The addendum's `probes.sh` used `reachy` so the Pi's driven
   observer would see the run; this one does not, for deviation 1's reason. The
   cost is that a probe turn takes the continuous path — which is precisely
   what made the `deep_think` probe diagnostic.
5. **The live store was migrated 4 -> 5 underneath the running brain, by this
   pass's own fixture keepalive, and the working tree moved during the pass.**
   `bench/11/partD/fixture_rows.py` runs from the repo working tree; a
   concurrent session wrote `brain/src/brain/store/migrations/0005_ledger_sources.sql`
   (untracked, not in HEAD 223029d) at 16:00:44Z, and the keepalive's first run
   applied it at **16:02:33Z**, 12 s before turn 1 — which is why `/health`
   reports `schema_version` 4 before the arm and 5 after. The measured brain
   started at 15:55:48Z, imported its modules then, and never used the new
   migration: the memory tools still wrote `source='gateway'` carrying
   `"family": "memory"`, which is Part C's documented difference C1. The same
   session also modified `app.py`, `context/recall.py`, `integrations/base.py`,
   `store/schema.sql`, `tools/config.py`, `tools/memory.py`, `turn/engine.py`,
   `turn/pacing.py` and four test files between 16:00:44Z and 16:13:47Z.
   **Every number in Part E belongs to the 15:55:48Z build, not to the working
   tree.**
6. **`make test` was not run by this pass**, because this pass changed no code
   under `brain/` or `tests/`. The gate for the measured build is
   `bench/12/gate/00-lint-test-CD.txt` (**992 passed**, `ruff` clean,
   15:54:46–15:55:13Z), and the tree has since been edited by another session,
   so a run here would have measured someone else's work in progress.
7. **`decode_pacing.requests` is not the turn's Tier A request count on a tool
   turn.** It is the pacing bursts of the last `_stream_once`; turn 1 shows
   `requests: 1` and issued three requests. `pacing-rows.md` has to be read
   beside the `model_gateway` rows, not instead of them.
8. **Still unexercised live**: the eight-iteration cap and its
   `final_no_tools` final request (`cap_hit` was false on all ten and on both
   probes), `web_fetch`, `deep_think`'s *own* timeout and the placeholder that
   is supposed to cover it, and every integration tool — no integration has
   ever been reachable from this box.

## Request 2 TTFT (peer's bounded item)

The planning peer's item, in full: *"explain request 2's 1.2 s TTFT with
15,680 tokens cached (about 480 uncached should cost 0.5 s) and whether the
underrun delta is that re-prefill landing mid-stream; if a cheaper
continuation exists (a shorter reply-so-far in the continuation, or issuing
request 2 while the first clause is still being synthesised but after its
eight frames), measure it once."*

Answered from **recorded data only** — task 11's addendum arms under
`bench/11/addendum/`. No turn was sent to the brain, no unit was restarted,
nothing was written to the live store, and Tier A/B saw nothing. The working
is in **`bench/12/ttft/ANALYSIS.md`**, with three re-runnable scripts beside
it (`budget.py`, `gaps.py`, `windows.py`, over `common.py`). This is the
summary.

### The premise, corrected

**Request 2's TTFT is 627–776 ms (p50 681), not 1.2 s.** The 1.199 s is the
arm table's `TTFT` column, which is the turn's `send -> first delta`. Of it,
**812–840 ms is the tier B floor classifier** — one Tier A-unrelated call with
232–298 prompt tokens and `cached=0`, finishing 25–35 ms before Tier A is
asked anything. The check: the four turns of the two arms whose gate reads
`floor:solo` make no Tier B call, and their turn TTFT is **0.314–0.335 s**.

```
grep 'tier=a ' bench/11/addendum/runs/*/ledger-audit.txt   # burst=1 / burst=2 TTFTs
grep 'tier=b ' bench/11/addendum/runs/*/ledger-audit.txt   # 812-840 ms, cached=0
```

### The budget for the 681 ms

Fitted over the 20 Tier A requests of the two arms issued with **no TTS
synthesis in flight**: `TTFT = 102.0 ms + 0.4840 ms x uncached`, residual sd
**13.1 ms** — so **0.48 ms per uncached token**, not the ~1 ms the item
assumes. Corroborated without fitting by the flip probes (336/343/382
uncached → 282/282/259 ms, within ±28 ms) and by the abort probe's ~60-token
continuations (122–144 ms against 131 predicted).

| line | ms | measured / inferred | evidence |
|---|---|---|---|
| fixed floor: HTTP, template render, tokenise, admit, first step | **102** | measured (fit intercept) | 20-request fit; the abort probe's no-prefix continuations sit on the same intercept |
| prefill of the ~480 uncached tail at the TTS-free rate | **232** | measured (0.484 × 480) | fit slope |
| the 15,680-token cached-prefix lookup | **≈0**, ≤30 | measured as a bound | the intercept is the same with the prefix and without it |
| queueing behind the aborted request 1 | **0** | measured | `/metrics` 1 Hz, 421 samples: `running` max 1, `waiting` **max 0**; `0/0` appears between the abort and request 2's submit on **9 of 9** aborted turns |
| the TTS holding the same GPU | **+353** | measured (busy − quiet medians) | below |
| **modelled / measured total** | **687 / 681** | | |

**The +353 ms is TTS contention, and the `continuous` arm proves it.** Split
by whether the brain was sending PCM during `[submit, first token]`: TTS-free
n=20, TTFT p50 **327.9 ms**; TTS-concurrent n=11, p50 **681.1 ms**. The
concurrent fit's slope doubles (0.48 → 0.93 ms/token). The control is that
`continuous` has no request 2 at all, yet its two requests that happened to be
issued while the previous reply was still being synthesised cost **800.3** and
**761.8 ms** against **302–349 ms** for the other ten, at the same uncached
count and with `num_requests_waiting` still 0.

**And the tail can never be cached.** `cached_tokens` is 15,680 on every
request in both arms because Tier A's attention block size on this box is
**1,568 tokens** (`/health` `prefix_block`, `vllm:cache_config_info
block_size="1568"`, `context/align.py`). The variable tail is 447–523 tokens —
under a third of one block — so **every request in every mode re-prefills the
whole tail**, and no tail edit short of ~1,568 tokens can turn any of it into
a hit.

### The underruns

The Pi logs per-reply totals only, with **no timestamp per underrun**, so the
literal "how many fall within ±N s of request 2's TTFT" is not answerable from
these files. What is answerable is the text:

> On all **nine** aborted requests, the longest interval in which no new text
> reached the Pi equals **`hold_s` + request 2's TTFT to within 5 ms**
> (1.27–3.54 s, p50 1.68 s), and it lands **0.046–0.246 s after the first
> audio frame** — when the Pi's buffer holds nothing but the opening clause.
> The `continuous` arm's longest text gaps are 0.11–1.40 s, p50 0.22 s.

The discriminating statistic is `slow`: the hold arm's audio chunks arrive
late **less** often (387/6842 = 5.66 %) than continuous's (619/6354 = 9.74 %)
and yet it underruns half again as often (0.263 vs 0.173 per 100 chunks). Its
underruns are a concentrated hole, not generally-late delivery.

Both hold-arm turns with **no** request 2 still took 1 underrun each, as did
the two shortest `continuous` turns, so ~1 per reply is a start-up baseline in
both arms. Against that baseline: `continuous` 11 observed vs 10 expected (1
excess); `first_clause_hold` **18 observed vs 10 expected — 8 excess, on
exactly the 8 aborted turns of the ten**.

**Verdict: strongly inferred yes**, the underrun delta is the re-prefill (plus
the hold in front of it) landing mid-stream. Not proven, because a drought is
neither necessary nor sufficient: `r73cbc5cdaaa5` took 4 underruns with a
0.23 s largest gap, and `ra203b7bf050a` took 0 with a 1.07 s gap. Proving it
needs one timestamp per underrun from `rrrobot.audio_subprocess`, which is a
Pi change and was not made.

### The cheaper continuation

| option | saving | verdict |
|---|---|---|
| a shorter reply-so-far | ≤30 tokens ≈ **≤28 ms** | **rejected**: it is already minimal — 17–88 chars, and both requests share one `base`, computed once |
| drop the Now/recall blocks from the continuation | ~200 tokens ≈ **185 ms** | **rejected**: it buys no cache block (1,568-token blocks), and conditions the continuation on a different context mid-sentence |
| issue request 2 after the first eight frames | **negative** | **rejected**: the release is already `note_first_audio_sent`, fired in `_begin_audio` on the TTS's first PCM chunk, **before frame 1**; eight frames is 160 ms *later* |
| **release on the mark instead of on the next poll** | **0.213 s p50, measured** | **built** |
| don't abort; cap request 1 small and merge | — | **rejected**: this is Part F's shape, already measured and already a knob (`BRAIN_FIRST_CLAUSE_ABORT=0`) |

The interval that is actually there: `ledger-audit.txt` puts request 2's start
**0.046–0.246 s after** the `first_audio` mark (p50 0.213) on all nine aborted
requests, and `hold_s` is 1.003–1.006 s on seven of nine — four ticks of
`PACING_POLL_S = 0.25`. `_await_first_clause_hold` polls; it does not wake.

### Built, behind a knob, default off, nothing enabled

`BRAIN_FIRST_CLAUSE_RELEASE` (`first_clause_hold` only): **`poll`** (default,
byte-identical to what the addendum measured — no waiter is registered at all)
or `event` (the same wait, additionally woken the instant
`note_first_audio_sent` fires). Anything else reads as `poll`. Expected saving
**0.213 s p50 off a 1.68 s drought (−12.7 %)**, with no work moved earlier
into the window where the TTS is synthesising the opening clause, so
`eos → first audio` cannot get worse.

Files: `brain/src/brain/turn/pacing.py` (the knob, and
`SpeechProgress.add_first_audio_waiter` / `discard_first_audio_waiter`),
`brain/src/brain/turn/engine.py` (`_AudioWaiter`, `_sleep(..., wake=)`, and
`hold_release_mode` on the `decode_pacing` ledger row),
`brain/src/brain/app.py` (the start-up line and `/health` `decode_pacing`
gain `release`, so a running process says which side it is on),
`deploy/brain.env.example`, `tests/rules/test_decode_pacing.py` (new section
12, 8 tests, plus a case each in the start-up-line and `/health`
parametrisations). `uv run pytest tests/rules/test_decode_pacing.py -q` →
**67 passed**; `make lint` clean.

**Not done:** the live env file was not touched, `brain.service` was not
restarted, and nothing was committed. The knob is **unmeasured on the robot**.
`bench/12/ttft/ANALYSIS.md` **Phase 2** has the arm-by-arm procedure — two
arms, ten turns each, `bench/10/inputs.tsv`, the addendum's own scripts — the
three checks that prove the knob took before any number is read, and what
result would falsify the underrun explanation above.

### The lever this item did not find

`first_clause_hold`'s remaining cost is not the 681 ms: it is that the whole
reply after the clause decodes at **4.25 tok/s against continuous's 7.73**,
because all of it runs while the TTS holds the GPU, where continuous gets a
TTS-free head start. That is the same contention as the +353 ms, applied to
decode instead of prefill, and no pacing knob reaches it — it is an
engine-placement question about Tier A and the TTS sharing one GB10.

## Prefix warm with tools (Part E fix)

Part E finding 2, in full: *"The prefix warm warms the wrong prefix. First turn
after restart: prompt 15946, cached 0, TTFT 7366 ms. Same turn again: cached
14112, TTFT 1032 ms. The warm is issued with no `tools` field, so the
tools-bearing prompt starts cold."* This section fixes it and measures it. No
unit was restarted and nothing went through the brain (`brain.service` stayed
up and idle for the whole pass). Tier A saw three chat completions for the
measurement below, plus `/tokenize` calls, plus whatever the mandated test
command sends: `tests/rules/test_context.py`'s pre-existing
`test_live_a_prelude_change_uncaches_one_block_on_tier_a` sends three short
turns of its own on every run, and the gate was run four times.

### Why a missing `tools` field costs the whole prefix, not the tail

`unsloth/Qwen3.8-27B-NVFP4`'s chat template
(`chat_template.jinja` in the pinned snapshot,
rev `57926baca9a82b4d6906b43f2750d55315f5b10f`) renders the tool definitions at
the **head** of the system message and the merged system content **after**
them:

```jinja
{%- if tools and tools is iterable and tools is not mapping %}
    {{- '<|im_start|>system\n' }}
    ...
    {{- "# Tools\n\nYou have access to the following functions:\n\n<tools>" }}
    {%- for tool in tools %}{{- "\n" }}{{- tool | tojson }}{%- endfor %}
    {{- "\n</tools>" }}
    {{- '\n\nIf you choose to call a function ONLY reply in the following format ...' }}
    {%- if merged_system %}
        {{- '\n\n' + merged_system }}
    {%- endif %}
    {{- '<|im_end|>\n' }}
{%- else %}
    {%- if merged_system %}
        {{- '<|im_start|>system\n' + ... + merged_system + '<|im_end|>\n' }}
```

So this is not "the same prompt plus a tools section at the end". The two
prompts share `<|im_start|>`, `system`, `\n` and **nothing else**: measured
against Tier A's own `/tokenize`, the warm's token stream and the turn's first
differ at **index 3** (`bench/12/partE/warmfix-00-tokenize-divergence.txt`). A prefix
cache is a prefix cache, so the no-tools warm bought the tools-bearing turn
**0 blocks**. That is exactly the `cached 0` in the finding, and it is why the
number was 0 rather than "one block short".

```
warm body, no tools   14143 tokens
warm body, tools      15579 tokens  (+1436)
first differing token index  3  -> the tools-bearing prompt can reuse 0 token(s) (0 block(s))
tools-bearing prompt starts  '<|im_start|>systemĊ#ĠToolsĊĊYouĠhaveĠaccessĠtoĠtheĠfollowingĠfunctions:ĊĊ<tools>Ċ{"type":Ġ"function'
```

### The warm's request against a turn's, field by field

`Brain.warm_prefix`'s `TurnRequest` beside `RunEngine._request_for`'s, with the
engine on `brain/app.py`'s own wiring (`tier`, `priority` and `deadline_s` are
left at the `RunEngine` defaults there). Only four fields reach the prompt
Tier A templates; the rest are gateway or scheduler accounting
(`gateway._body`: "`prefix_id` and `tags` are gateway accounting and are never
sent").

| field | warm, before | warm, now | interactive turn | in the templated prompt? |
|---|---|---|---|---|
| `messages` | `assembler.build(WARM_TEXT)` | unchanged | `assembler.build(text, recall=…, speaker=…, system_context=…)` + the tool loop's messages | **yes** — same system message (the aligned prefix); the tail differs by design and lands after the last block boundary |
| `tools` | *absent* | `self.tools.specs()` | `run.tool_specs` = `self.tools.specs()` | **yes — this was the bug**, and the template puts it first |
| `thinking` | `False` | `False` | `False` (the `TurnRequest` default; the engine never sets it) | **yes** — `chat_template_kwargs.enable_thinking` |
| `continue_final_message` | `False` | `False` | `False` on the first request (`True` only on paced burst k≥2) | **yes** when set — equal here |
| `temperature` / `stop` | `None` | `None` | `None` | yes if set — both unset |
| `tier` | `"a"` | `"a"` | `"a"` | no |
| `priority` | `0` | `0` | `0` | no — vLLM scheduling only |
| `deadline_s` | `120.0` | `120.0` | `None` | no — the httpx timeout |
| `max_tokens` | `8` (`BRAIN_PREFIX_WARM_MAX_TOKENS`) | `8` | `BRAIN_MAX_TOKENS` | no |
| `tags` | `{consumer: warm}` | unchanged | `{consumer: turn, run_id, session}` | no — never sent |

**`tools` was the only field of the four that differed.** The diff is now
none: `Brain.warm_tool_specs()` calls `ToolRegistry.specs()` with no arguments,
which is `RunEngine._tool_specs` verbatim, and `specs()` sorts by name — so the
two render the same JSON in the same order from the same registry object.
`tests/test_prefix_warm.py` asserts that against the engine's own renderer
(`RunEngine._tool_specs` on a stand-in carrying the brain's registry), not
against a copy of the list, so the day the engine's rendering changes the warm
fails a test rather than silently warming a near neighbour.

An empty registry keeps the engine's rule: `specs()` renders `None`, never
`[]`, `gateway._body` omits a falsy `tools`, and the warm sends no `tools`
field — which is the prompt that brain's turns send. A registry that raises
costs the warm its tools and nothing else.

### Live: warm → request

Three requests straight at Tier A (`bench/12/partE/warmfix-01-live-warm-with-tools.txt`;
the script is `bench/12/partE/warmfix-warm-with-tools.py`, which rebuilds the running
brain's prefix the way `app.start()` does and never touches the brain):

| | tools | prompt | cached | TTFT | total |
|---|---|---|---|---|---|
| R1 warm, no tools (today's warm) | no | 14,150 | 14,112 | 152 ms | 237 ms |
| R2 warm, tools (the fix) | yes | 15,586 | 14,112 | 786 ms | 970 ms |
| R3 a *different* tools-bearing turn, after R2 | yes | 15,588 | **14,112** | 778 ms | 1,819 ms |

R3 is the claim: after a tools-bearing warm, the next tools-bearing request
reports `cached_tokens` = **14,112**, the full aligned prefix, against the
finding's `cached 0, TTFT 7366 ms` on the first turn after a restart.

The same divergence, measured a second time by the test suite against a
one-tool registry rather than the real seven, is in
`bench/08/live/20260906T163658Z/tools-prefix-order.txt`: prefix 12,544 without
the prelude, `first differing index 3 -> 0 whole block(s) shared`, and a system
message that goes from 12,544 tokens to 12,783 (239 over 8 blocks) for the one
tool.

**What this pass could not reproduce live is the "before".** The engine had
been serving tools-bearing turns earlier in the day, so the tools prefix was
already resident and R2 shows 14,112 rather than the 0 a cold engine would
show; R1's 14,112 is the brain's own startup warm, whose no-tools prompt was
resident for the same reason. The mechanism — that R1 buys R2 nothing — is
settled by the token divergence at index 3, not by these two numbers. The cold
numbers stand as Part E recorded them, and the next restart of `brain.service`
will show the fix on turn 1 (expected: `prefix_warm.tools = 7` on `/health`,
and a first turn at `cached 14112` instead of `cached 0`).

### The tools text is 1,436 tokens, and the alignment does not know about it

Because the template puts the tool JSON **before** the bootstrap files, every
boundary `context/align.py` computes is shifted by the length of that text.
Measured on the running prefix (same file):

```
system message alone, no tools   bootstrap 12544 (0 over 8 blocks), +prelude 14112 (0 over 9)
system message alone, tools      bootstrap 13980 (1436 over 8 blocks), +prelude 15548 (1436 over 9)
tools text costs                 1436 tokens, prepended
stable region uncached per turn  1436 token(s)
```

So on a tools-bearing turn the stable region is 15,548 tokens, the last whole
block ends at 14,112, and **1,436 tokens of stable, unchanging prefix are
re-prefilled on every turn** — visible in the table above as R2/R3's 780 ms
TTFT against R1's 152 ms, and in Part E's own turn table, where every one of
the ten turns reports `cached 14112` against a 15.9k–16.5k prompt. It also
means the "bootstrap sealed on its own block boundary" property
(`ContextAssembler.align`, task 11 Part D) does not hold in the prompt the
engine actually sees: the seal is at 13,980, which is 1,436 tokens past a
boundary.

**Not changed here, deliberately.** The fix in this section is the warm; making
`align()` count the tools text is a different change with a different blast
radius — it needs the tool registry built before `_align` (today `start()`
builds it after), it changes `/health.prefix_tokens`, and it is only stable
while the registry is: an integration family registering or withdrawing at
runtime moves the whole prefix, which no re-align at startup can follow. The
measurement above is what a brief for it would need. The prize is one more
cached block per turn (15,680 instead of 14,112, ~1.4 s of prefill at task 03's
~1 ms/uncached token).

Two related facts, recorded rather than fixed:

* The warm renders `specs()` at the moment it runs, on the ASGI lifespan's
  startup. The four core families are registered synchronously in `start()`, so
  they are always there; an **integration** family lands on its first probe a
  couple of seconds into the scheduler loop, and if one ever becomes reachable
  the prompt changes under the warm until the next 04:00 re-warm. No
  integration has ever been reachable from this box.
* The tools text length is a property of the registry's descriptions and
  schemas, so it moves whenever a tool's description does. 1,436 is today's
  seven core tools, measured 2026-09-06T16:29Z.

### The gate

    $ pgrep -a pytest                                    # empty before the run
    $ uv run pytest tests/test_prefix_warm.py tests/rules/test_context.py \
          tests/rules/test_scheduler.py tests/test_import_smoke.py -q
    100 tests, 0 failures (9 + 48 + 39 + 4 collected)
    $ make lint
    All checks passed!

`make test` was not run: this pass shares the tree with another session's
in-flight work on `turn/engine.py`, `gateway/`, `tools/` and their tests --
mid-edit, that tree did not import at 16:33Z -- so a full run here would grade
someone else's work in progress. The four files above are the ones this change
can break, and two of the `live` tests inside them talk to Tier A (the
pre-existing prelude-cache test sends three turns of its own; the new one only
tokenizes).

### Files changed

| file | change |
|---|---|
| `brain/src/brain/app.py` | `Brain.warm_tool_specs()`, new: the registry's `specs()` behind the engine's own guard. `Brain.warm_prefix` sends it as `tools` and records the count in the warm result (so `/health.prefix_warm.tools` says what the warm carried); the startup docstring and the log line say so. `rewarm_prefix`'s docstring records that the 04:00 warm is this same call. |
| `brain/src/brain/scheduler/handlers.py` | comment only: the module docstring records that both re-warm forms end in `Brain.warm_prefix`, so the 04:00 job inherits the `tools` field. No behaviour change — `resolve_rewarm` already binds `Brain.rewarm_prefix`. |
| `tests/test_prefix_warm.py` | four tests added: the warm carries the registry's specs byte-identically and in `RunEngine._tool_specs`' order; an empty registry sends no `tools` field (and neither does a brain with no registry); a registry that raises costs the warm its tools and nothing else; the 04:00 `rebuild_prelude_and_rewarm` path carries the same list. |
| `tests/rules/test_context.py` | one `live` test added: asserts against Tier A's `/tokenize` that this model's template renders `tools` *before* the system content, and writes the shifted totals to this run's `bench/08/live/<stamp>/tools-prefix-order.txt`. Like every `live` test here it runs when Tier A answers and skips when it does not; it ran in the gate above and reported `first differing index 3 -> 0 whole block(s) shared` for a one-tool registry. |
| `bench/12/partE/warmfix-warm-with-tools.py` | the script for both halves: `--tokenize` (the divergence and the shifted totals) and `--live` (one warm-shaped completion, with or without `tools`). |
| `bench/12/partE/warmfix-00-tokenize-divergence.txt`,  `warmfix-01-live-warm-with-tools.txt` | its output. |

Not verified: the cold first turn after a restart with the fix in place (no
unit may be restarted in this pass), and anything about `align()` counting the
tools text — measured, not changed.


## deep_think (6.1 additions)

**Done 2026-09-06, 16:26–16:44 UTC.** Code: `brain/src/brain/tools/{deep_think,config,registry}.py`,
`brain/src/brain/turn/{engine,turns}.py`, `brain/src/brain/gateway/{gateway,types}.py`,
`deploy/brain.env.example`. Tests: `tests/rules/test_tools_deep_think.py`
(rewritten), `tests/rules/test_run_engine.py`, `tests/rules/test_tool_loop.py`,
`tests/rules/test_tools_families.py`. Raw material: `bench/12/deep-think-6.1/`.

Nothing was restarted, no turn was sent to the brain, and no socket was opened
to the robot or to `/v1/realtime`. Two direct requests went to Tier A, plus one
read-only `GET /openapi.json`; all three are below with their times. Part E's
measurement was running on the live brain throughout and was not touched.

**The planning session's decision, verbatim, which this section implements:**

> deep_think: the 120 s watchdog is the inactivity timer from 6.1, so reasoning
> deltas must count as provider events; verify that and test it. deep_think
> then gets its own wall cap as a knob, default 180 s, a thinking budget knob
> default 1,200 tokens, and the spoken placeholder from the rules before the
> call starts; when the cap is hit the model is asked once, without thinking,
> to answer from what it has. Record both as 6.1 additions in the results file.

### 1. The wire: what a thinking stream actually looks like

```
$ date -u +%FT%TZ                                       # 2026-09-06T16:26:50Z
$ curl -s -m 15 http://127.0.0.1:8000/openapi.json       # read-only, no completion
$ bench/12/deep-think-6.1/probe_reasoning_stream.sh \
    | tee bench/12/deep-think-6.1/00-reasoning-stream-probe.txt
```

Two streaming requests, `model: tier-a` (`unsloth/Qwen3.8-27B-NVFP4`,
`max_model_len` 65,536), 16:27:32.714Z and 16:27:40.135Z, 72 prompt tokens
each, one short question. **Three findings.**

**(a) The field is `reasoning`, not `reasoning_content`.** All 80 thinking
chunks of request 1 arrived as `choices[0].delta.reasoning`; `reasoning_content`
was never present. The gateway reads either
(`gateway.py:602`, `delta.get("reasoning_content") or delta.get("reasoning")`),
so this was already right — but the brief's premise ("reasoning deltas arrive
as `reasoning_content` chunks") is **not** what this build sends, and a change
that had keyed on that name alone would have been dead code.

**(b) The cadence is one chunk per token, ~92 ms apart.** Over the 80 chunks:
min 86.6 ms, p50 93.1 ms, max 96.5 ms, mean 91.8 ms — **11.0 chunks/s**, which
is Part C's 10.5–10.8 tok/s decode. `usage.completion_tokens_details.reasoning_tokens`
was 80 for 80 chunks and 31 for 31 on the second request, so **a reasoning
chunk is exactly one token on this build**, which is what lets the tool count
thinking tokens by counting deltas. First chunk at t=0.123 s.

**(c) `thinking_token_budget` is a real field and this build honours it.**
`/openapi.json`'s `ChatCompletionRequest` carries `thinking_token_budget`
(integer), `reasoning_effort` (`none|minimal|low|medium|high|xhigh|max`) and
`include_reasoning`. Request 2 sent `thinking_token_budget: 32` with
`max_tokens: 260`:

```
reasoning chunks 31   (reasoning_tokens 31)   span 0.126..2.877s
content   chunks 49   first at t=3.062s       221 chars
finish_reason  stop   completion_tokens 82
```

So the reasoning stopped at the budget, **`</think>` was closed for the model**,
and a real answer followed. That undoes Part C's third finding: with
`--reasoning-parser qwen3`, a `max_tokens` that runs out mid-reasoning is an
empty answer *by construction*, but a `thinking_token_budget` that runs out is
a closed thought **and** an answer. The budget is therefore native, not a
`max_tokens` standing in for one, and that is what shipped.

### 2. The watchdog: what was true before, and it was not what Part C said

**Part C.3's reading was wrong, and this is the correction.** It said "the run
engine's 120 s inactivity watchdog caps every tool … the watchdog is armed
before the tool loop executes a call and re-armed only *after* the whole
iteration's calls have returned, so a tool that takes longer than 120 s aborts
its own turn". Reading the code:

| | before | after |
|---|---|---|
| reasoning delta → gateway | `ReasoningDelta` yielded, `gateway.py:602-605` | unchanged |
| gateway delta → watchdog, in the run's own stream | **already re-armed**, on every delta before `_consume`: `engine.py:951` (continuous), `1036` (paced), `1241` (`_one_request`) | unchanged, now **tested** |
| reasoning delta → robot / TTS | dropped in `_consume` (`ReasoningDelta` branch) | unchanged |
| watchdog **while a tool executes** | **not armed at all.** Every streaming path disarms in its own `finally` (`engine.py:959`, `1086`, `1193`), so the run was unwatched from the end of the request that asked for the tool to `engine.py:883`, which re-arms only after the whole iteration's calls returned. A tool was bounded by `Tool.timeout_s` and nothing else | armed across execution, `engine.py:845`; ticked by the tool through `ToolContext.progress` → `engine.py:1811 _tool_progress` → `_arm_watchdog` |

So **reasoning deltas already counted as provider events** for the run's own
stream — the first half of the decision was true before this change, and had no
test; it has two now. The second half, the one that mattered for `deep_think`,
was the opposite of what Part C recorded: the tool was not capped at 120 s, it
was *unwatched*. Both are recorded here rather than quietly corrected, because
Part C's shipped defaults (90 s / 960 tokens) were sized against a constraint
that did not exist.

The engine now holds the honest version of 6.1's rule — **a run is watched from
admission to its terminal frame, and 120 s without a provider event ends it** —
and a tool that is still producing says so:

* `ToolContext.progress` (`tools/registry.py`), `None` off the engine.
* `engine._execute_tool` passes `lambda: self._tool_progress(session, run)`.
* `_tool_progress` re-arms the watchdog and **emits nothing**: "reasoning never
  goes to TTS" (`docs/rules/brain-core.md`, Web-only frames) is not weakened by
  it being what keeps the run alive.
* `tools/deep_think.py` calls it on every delta of its own streamed Tier A
  call — one tick per ~92 ms on this box.

### 3. deep_think, as it now runs

`brain/src/brain/tools/deep_think.py`. It **streams** (`stream_turn`, not
`complete`), which is what makes the other three things possible: the ticks
above, a wall cap on the tool's own clock, and — the one that matters — the
reasoning being *in hand* when the cap fires.

| knob | env | default | why |
|---|---|---|---|
| wall cap | `BRAIN_DEEP_THINK_WALL_S` | **180.0** s | the decision. Also the request's `deadline_s`. ~1,900 tokens at the measured rate, more than the ceiling below, so on a healthy box the budget ends the call and the cap never fires |
| thinking budget | `BRAIN_DEEP_THINK_THINKING_BUDGET` | **1,200** tokens | the decision, sent as vLLM's `thinking_token_budget`. Under the 1,683 tokens one small question needed to close `</think>` unaided (`bench/12/partC/02b`), so a long thinker is cut and still answers |
| reply ceiling | `BRAIN_DEEP_THINK_MAX_TOKENS` | **1,600** (was 960) | thinking and answer share `max_tokens` on vLLM: 1,200 + 400. ~150 s at 10.7 tok/s, inside the wall |
| — | `BRAIN_DEEP_THINK_DEADLINE_S` | (retired) | still **read** as a source for the wall cap, because that is the name a deployed `brain.env` has and "how long may deep_think take" is what it meant |

**The cap → fallback design.** When the wall fires (or the gateway's own
`DeadlineExceeded` arrives, which is the same wall from the other side), the
stream is closed and the tool makes **exactly one** more request, thinking
**off**: `FALLBACK_SYSTEM` ("you ran out of time … answer from it now … do not
reason any further"), the question, and the **tail** of the reasoning
(`FALLBACK_CONTEXT_CHARS` = 4,000 — a conclusion is at the end of a thought,
and the cap fires precisely when there is more of it than fits), at
`FALLBACK_DEADLINE_S` = 30 s and `FALLBACK_MAX_TOKENS` = 320. The same path
runs when the stream ends with reasoning and no answer — which is exactly what
Part C's runs 2 and 4 were, and they returned `empty reasoning`. Now they
return an answer marked `partial`.

Result shapes: `{"ok": true, "answer": …}`, plus `"capped": true` when the wall
fired and `"partial": true` when the salvage request produced the answer. The
model is told, because a capped answer is one it should hedge rather than relay
as finished. `{"ok": false, "error": "empty reasoning"}` survives verbatim as
the last resort — no answer **and** no reasoning to salvage one from.

**Ledger.** One `ledger` row per call, `source='gateway'`, `event: "deep_think"`,
with `run_id`, `session_id`, `thinking_tokens` (the reasoning-delta count,
which is the token count on this build — finding (b)), `thinking_chars`,
`answer_chars`, `wall_ms`, `capped`, `fallback_used`, `wall_s`,
`thinking_budget`, `error`. Best-effort: a store that refuses the row does not
cost the turn its answer.

**Timeout ordering** (the brief's item 3). `Tool.timeout_s` = wall + 30 + 5 =
**215 s** at the defaults, so the registry's `asyncio.wait_for` is a backstop
and can never be what ends a healthy call — otherwise a capped call would
vanish into `deep_think timed out after 215 s` instead of returning its
salvaged answer. Asserted over four wall values.

### 4. The spoken placeholder: the rules want the model's line, not a fixed one

`prompts/TOOLS.md` ("Voice placeholders before tool calls") and
`docs/rules/tools.md` section 2 both make it the **model's** line — "one short
line of visible text", varied, "only before the FIRST tool call of a turn" —
and the engine already honours it: `_consume` flushes the held head as speech
the moment a `tool_call` delta arrives. So the smallest correct thing was **not**
to make the placeholder a fixed phrase.

What ships is a **dead-air backstop** for the turn that gave no lead at all,
which is Part E's turn 6: `Tool.placeholder` (empty for every tool that returns
fast enough not to need one; `deep_think` declares "Let me think about that
properly."), spoken by `engine._speak_placeholder` (`engine.py:1828`) **only**
when `run.seq == 0` — the run has emitted nothing. It is emitted before
`_assistant_tool_message` is built, so the model is shown the words the robot
said and does not say them again.

### 5. Part E's turn 6, fixed (run `r47c30d30532b`)

Two independent faults, both in this section's scope, both fixed here.

**(a) Request 1's ceiling must not cut a tool call.** `first_clause_hold`
issued request 1 at `max_tokens=40`; a turn that opens with a tool call emits
no text, so `cut_at_first_clause` never fires and the abort never fires, and
request 1 ran to the ceiling and cut `arguments` mid-JSON. `engine._request1_tokens`
(`engine.py:1275`) now returns the whole reply budget **when the abort is on
and the turn offers tools**: the abort is what bounds text in that mode, and a
request that could be writing a tool call must not be cut.

*Two narrowings, and each is load-bearing.* A turn with **no** tools keeps task
10's ceiling exactly — nothing there can be truncated into a 400, and the
ceiling is also task 10 Part D's measured deadlock protection (lifting it
unconditionally broke
`test_decode_pacing.py::test_the_hold_asks_the_speaker_to_flush_the_clause_it_is_holding`,
which is how the narrowing was found). With the abort **off**
(`BRAIN_FIRST_CLAUSE_ABORT=0`) the ceiling is the only bound there is, so it
stands there too.

*The alternative was not taken.* Detecting the tool-call fragment mid-stream
and re-issuing is impossible with this gateway — `_ToolCalls` assembles
fragments and yields them only when the stream ends, so the engine cannot see a
call starting while it streams — and detecting it afterwards costs a second
full prefill of a ~16,000-token prompt on every tool call that lands on
request 1.

**(b) A truncated call is a tool result, never a malformed message.** The loop
checks each call's `arguments` with the registry's own parser
(`_bad_arguments`, `engine.py:2479`) **before** executing it. A call that will
not parse is not executed at all; it becomes an error result whose message is
`TRUNCATED_CALL` (`engine.py:144`) — *"the look call was cut off before its
arguments were complete (…), so nothing ran — ask for it again"* — which is
deliberately **not** the registry's "arguments are not JSON": the model did not
write bad arguments, it was cut off mid-write, and "say it again" is the only
recovery. And `_assistant_tool_message` sanitises what goes back on the wire
(`_safe_arguments`, `engine.py:2490`: anything that will not parse becomes
`{}`), so the assistant message and its `tool` reply stay a well-formed pair
and Tier A cannot 400 the continuation. `run.tool_truncated` counts them and
rides the per-turn `tool_loop` ledger row as `truncated`.

Turn 6's shape — `tool_call` fragments, `finish_reason: length` at 40 tokens,
`{"what": "the kit` — is now a test that ends `FINAL` with a reply, not
`ERROR` with none.

### 6. Tests

Everything offline; the gateway is a script of contract delta types, the store
is a real SQLite file, the clock is `ManualClock`.

| file | tests | what is new |
|---|---|---|
| `tests/rules/test_tools_deep_think.py` | **32** (rewritten, was 12) | the streamed request and its `thinking_budget`; `thinking_token_budget` on the wire body and its absence when unasked; one `ctx.progress` tick per delta, thinking included; a call that *only* thinks still ticks; a raising hook costs nothing; the wall cap closes the stream and salvages; the salvage carries the **tail** of the reasoning; reasoning-with-no-answer salvages without a cap; a `DeadlineExceeded` is the same cap from the other side; an answer that beat the cap is flagged, not redone; every failure is a result body; the ledger row's four fields; the timeout ordering over four wall values |
| `tests/rules/test_run_engine.py` | **38** (+2) | `test_reasoning_deltas_are_provider_events_and_keep_a_thinking_run_alive` — 357 s of nothing but `ReasoningDelta`, in three 119 s steps, no terminal, and **no `assistant_delta`**; `test_a_run_that_stops_thinking_still_trips_the_watchdog` — true silence after reasoning still aborts at 120 s with `stall-timeout` |
| `tests/rules/test_tool_loop.py` | **45** (+9) | a running tool's ticks keep the run alive across 357 s; a tool that reports nothing for 120 s aborts the run with `stall-timeout` (**this could not happen before** — the watchdog was not armed); the placeholder speaks only when the turn said nothing, stays quiet behind the model's own lead, and never appears for a tool that declares none; request 1 is uncapped with tools + abort, capped with the abort off, capped with no tools; a truncated call is an error result with `{}` on the wire and `truncated: 1` on the ledger row, and its executor never runs; a call whose arguments parse is untouched |
| `tests/rules/test_tools_families.py` | 23 | the three knob assertions and the `brain.env.example` name list, moved to the new names |

```
$ pgrep -a pytest            # empty, checked before each run
$ uv run pytest tests/rules/test_tools_deep_think.py tests/rules/test_run_engine.py \
    tests/rules/test_tool_loop.py tests/rules/test_tools_families.py \
    tests/rules/test_decode_pacing.py tests/rules/test_turn_integration.py \
    tests/rules/test_tools_camera.py tests/rules/test_tools_memory.py \
    tests/rules/test_tools_web.py tests/contract/test_model_gateway.py \
    tests/contract/test_body_protocol_v1.py -q
437 passed in 16.5 s
$ make lint          # uv run ruff check .  ->  All checks passed!
```

`make test` was not run: another session was measuring the live brain and the
brief limits this section to the files above.

### 7. Differences from the brief, and what is NOT verified

1. **`reasoning_content` is not the field name on this build.** It is
   `reasoning`. The gateway already read both, so nothing broke; recorded
   because the brief's premise named the other one.
2. **Part C.3's watchdog reading is corrected here, not merely extended.** The
   watchdog did not cap tools; it was not armed during them at all. Section 2
   has the before/after with line numbers.
3. **Three files outside the brief's list were touched, each minimally.**
   `tools/registry.py` (`ToolContext.progress` and `Tool.placeholder` — the
   hook the brief asks for has to live on the context object, which is there);
   `turn/turns.py` (`Run.tool_truncated`, one counter for the ledger row);
   `tests/rules/test_tools_families.py` (it asserts the deep_think knob names
   and would have failed). `bench/12/partC/live_tools.py` had two lines updated
   to the new knob names so the live probe still runs — the only edit made to
   anything under `bench/`.
4. **A third `deep_think` number is a module constant, not an env knob.** The
   fallback request's 30 s / 320 tokens / 4,000 characters are
   `FALLBACK_DEADLINE_S`, `FALLBACK_MAX_TOKENS` and `FALLBACK_CONTEXT_CHARS` in
   `deep_think.py`, not `BRAIN_*`. The brief names two knobs and item 3 needs a
   fallback budget for the timeout ordering; a constant keeps the knob count at
   the two that were asked for.
5. **`docs/rules/brain-core.md` was not edited.** It is the RRRobot extraction
   at `fae7481`, dated to that commit, and carries no dated addition notes;
   D6's "an inactivity-reset stall watchdog — not in the code" is a true
   statement about RRRobot and stays. The 6.1 additions are recorded here only,
   as the brief's fallback says.
6. **Nothing here has been run against the live engine end to end.** The two
   Tier A probes measured the wire; every behaviour above is covered by tests
   against a scripted gateway. What is **not** verified is a real `deep_think`
   turn through the running brain with the new defaults: the process holds the
   old code and must not be restarted while Part E measures. **For the next
   restart**, in order: (a) `bench/12/partC/live_tools.py deep_think` and check
   the `ledger` row's `thinking_tokens` lands near 1,200 with `capped: false`;
   (b) a turn that opens straight into `deep_think` under `first_clause_hold`,
   which is Part E turn 6's exact shape, and check request 1's
   `completion_tokens` is no longer 40 and the run ends `FINAL`; (c) a turn
   whose `deep_think` exceeds 180 s (force it with
   `BRAIN_DEEP_THINK_WALL_S=20`) and check the salvage request appears in
   `model_gateway` with `phase=fallback` and the answer comes back `partial`.
7. **The placeholder backstop is untested live**, for the same reason: it fires
   only when the model gives no lead, and Part E's turn 6 is the only recorded
   instance.

## Acceptance

Four items, from `docs/tasks/12-brain-slice-3-tools-and-integrations.md`. Each
verdict below points at the file that carries the evidence. Items 1 and 2 were
produced by Parts A–D and are confirmed here by inspection, not re-run; items 3
and 4 are Part E's own.

### 1. `docs/rules/tools.md` exists with citations and port notes — **met**

`docs/rules/tools.md`, 422 lines, written in Part A against RRRobot at
`fae7481`. Every tool the brain registers with its name, description,
parameter schema, executor behaviour, timeout, error handling and tier; a port
note per tool (carry / re-derive / drop); MCP and the qmd daemon listed as
dropped with the plan's reason; and the tool-loop rules (engine-driven, eight
iterations, tool errors are results) traced to their source lines. Part A's own
"The tally" and "What could not be traced" sections above record the counts and
the two things the extraction could not source.

### 2. Registry, loop, four families and three integrations with their tests; `make test` and `make lint` clean — **met for the measured build, and the tree has since moved**

Code: `brain/src/brain/tools/registry.py` (Part B.1), the loop in
`brain/src/brain/turn/engine.py` `_stream` / `_tool_loop` (Part B.2), the four
families in `brain/src/brain/tools/{camera,deep_think,memory,web}.py` wired by
`families.py` (Part C), the three integrations in
`brain/src/brain/integrations/` (Part D). Tests:
`tests/rules/test_tool_loop.py`, `test_tools_camera.py`,
`test_tools_deep_think.py`, `test_tools_memory.py`, `test_tools_web.py`,
`test_tools_families.py`, `test_integrations.py`, plus
`tests/contract/test_store.py`.

Gate: `bench/12/gate/00-lint-test-CD.txt`, 15:54:46–15:55:13Z —
`uv run ruff check .` **All checks passed**, `pytest` **992 passed, 2 warnings
in 26.22s**. That is the build Part E measured (`MainPID=748437`, started
15:55:49Z, 36 s after the gate finished).

**Qualification, and it is the honest half of this verdict.** Part E ran no
tests, because it changed no code. Between 16:00:44Z and 16:13:47Z a
**concurrent session** modified nine files under `brain/src/brain/` and four
under `tests/`, and added an untracked migration
`0005_ledger_sources.sql`. The gate above therefore certifies HEAD 223029d plus
Parts C/D's uncommitted work as it stood at 15:55Z; it does **not** certify the
working tree as it stands now. Re-running `make test` against a tree another
agent is editing would have measured that agent's work in progress, so it was
deliberately not done. Part E, "Deviations", items 5 and 6.

### 3. Part E's table, with at least the camera and memory tools exercised live — **met**

The table is above ("The ten turns"), ten of ten turns with the tool calls,
their latency and end of speech to first audio, against task 11's continuous
arm. Both required tools were called **by the model's own choice**, not by the
harness:

| tool | exercised live | evidence |
|---|---|---|
| `camera` | **yes, four times**, on turns 1, 2, 5 and 8, all `ok: true` | `tool_calls` rows 1, 3, 5, 7; `bench/12/partE/runs/tools/tool-rows.md` |
| `mark_moment` (memory) | **yes**, turn 1, `ledger_id 932` | `tool_calls` row 2 |
| `note_curiosity` (memory) | **yes**, turn 2, `state` row `curiosity.is-that-model-shuttle-on-the-wall-an-ac-7fc56350` | `tool_calls` row 4 |
| `remember_fact` (memory) | **yes, on the one allowed rephrase**, `state` row `fact.ryan.state.the-spare-key-is-kept-in-the-blue-tin-o-c3a35697` | `bench/12/partE/08-probe-memory-retry.txt`, `tool_calls` row 9 |
| `web_search` | yes, turn 10, 3 results, 1246 ms | `tool_calls` row 8 |
| `deep_think` | **called on turn 6 and failed** (arguments truncated); ran clean on the diagnostic probe, 36.9 s | `bench/12/partE/09-probe-deep-think.txt`, `tool_calls` rows 6 and 10 |
| `web_fetch` | never called | — |

Camera needed no rephrase: the model reached for it on four separate turns,
including two the input did not invite. The memory family was exercised
unprompted on turns 1 and 2; the *explicit* "remember that" invite on turn 4
produced no call at all (`tool_loop`: `iterations 0, calls 0`), so Part E's one
allowed rephrase was used and `remember_fact` fired on it. Both attempts are
recorded above and in `08-probe-memory-retry.txt`.

**What the model refused to call.** Nothing was refused in the sense of a
declined invitation with a stated reason. Three gaps, all recorded:

* turn 4's memory invite produced a reply that claimed nothing had been said,
  and no tool call;
* the Home Assistant invite (turn 8) produced a `camera` call and an answer
  from the frame, **not** the Self block's "home control unavailable" line;
* `web_fetch` was never chosen, and the eight-iteration cap and its
  `final_no_tools` final request were never reached (`cap_hit: false` on all
  ten turns and both probes), so that path is still unexercised live.

**One failure, and it blocks nothing but is the pass's most important finding.**
Turn 6 terminated `ERROR` with no audio: under `first_clause_hold`, request 1
is issued with `max_tokens=40`, a turn that opens with a tool call has no
clause boundary to abort on, so the `deep_think` arguments were cut mid-JSON
and Tier A rejected the continuation with HTTP 400. Full trace in Part E,
"Turn 6". Not fixed here — no code was changed by this pass.

### 4. Home Assistant either live with one read recorded, or stubbed with the reason — **met, stubbed, credentials absent**

`~/.config/hexapod/integrations.env` **does not exist** on this box, so
`HA_URL` and `HA_TOKEN` are absent and the integration was never reachable.
This is the tested path Part D describes and the outcome the brief's "Ryan's
parts, none blocking" anticipates.

Live status, from `bench/12/partE/10-final-health.json` (16:15Z) and
`01-health-slice3.json` (15:55Z):

```
credentials: {"path": "/home/ryan/.config/hexapod/integrations.env",
              "exists": false, "mode": null,
              "keys": {"HA_URL": false, "HA_TOKEN": false,
                       "ROON_CORE": false, "BRIEFING_SOURCES": false}}

home_assistant  reachable false  registered false  probes 8  failures 8  next_probe_s 600.0
                last_error "credentials absent"
                detail "HA_URL, HA_TOKEN missing from /home/ryan/.config/hexapod/integrations.env"
roon            reachable false  registered false  probes 8  failures 8  next_probe_s 600.0
                last_error "core address absent"
briefing        reachable false  registered false  probes 8  failures 8  next_probe_s 600.0
                detail "no sources configured"
```

No Home Assistant tool was ever registered, so none could be called, and **no
read was recorded** — the reason is credentials absent, not a probe failure
against a real server. The probe state machine did run live on the scheduler
for the first time on this slice, and the backoff walked from its 10 s floor to
the 600 s ceiling over eight probes, which is the first live evidence that Part
D's backoff behaves as its tests say. Part E's turn 8 records what the model
does in the absence: it does not say home control is unavailable, it looks
through the camera instead.

### Overall

Three of four acceptance items are met outright; item 2 is met for the build
that was measured, with the tree it was measured on since edited by another
session and re-verification deliberately not attempted. Part E's own deviations
— no Pi journal and therefore no underruns, Ryan absent so no spoken turns,
five synthesised inputs, probes on a non-robot session, and the store migrated
4 -> 5 mid-pass — are listed in full in Part E, "Deviations, and what is NOT
verified".
