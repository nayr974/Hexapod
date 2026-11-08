# Tools: extracted registry, loop and tool inventory

> **What this file is (2026-11-08 03:23Z).** The OLD app's tool inventory, extracted from RRRobot
> on 2026-09-06 for the port, with carry/re-derive/drop notes. It is a record, searched and
> never loaded, kept because `brain/src/brain/tools/config.py` cites its numbers. It is NOT the
> robot's current tool list: the live registry is `brain/src/brain/tools/*.py` (`recall_memory`,
> brief 254, is in `memory.py`), and brief 401 puts the live inventory, printed by the registry
> itself and held equal by test, at the top of this file. Ryan, 2026-11-08: "I thought we built
> a tool to allow the robot to search it's own memory. Looking at tools.md, I don't see it.
> Further, tools.md seems overly large and verbose, it could probably use stripping down?"

Source: `/home/ryan/Repos/RRRobot` at commit `fae7481` (2026-07-10),
`brain/reachyd/tools/` plus the loop in `brain/reachyd/turn/engine.py` and
`brain/reachyd/providers/cortex_resident.py`. Paths below are relative to
that repo. Line numbers are from that commit, read from a read-only
`git archive` of `fae7481`; nothing in RRRobot was modified.

"Plan" = this repo's `REWRITE-PLAN.md`, cited by line number. "Brain core" =
`docs/rules/brain-core.md`, the sibling extraction. Where a tool exists since
a commit whose body is empty, the reason column says "reason not recorded";
the two such commits here are `d974a34` (2026-07-07, subject "coretex", no
body) and `8cd60b7` (2026-06-09, "Initial commit").

Port note vocabulary, per `docs/tasks/12-brain-slice-3-tools-and-integrations.md`:
**carry** (the tool survives as it is), **re-derive** (the capability
survives, the executor or the schema is rebuilt against the new shape),
**drop** (do not carry).

Sixteen tools are registered. Two are carried, twelve are re-derived, two are
dropped. The MCP server and the qmd daemon are dropped as subsystems.

## 1. The registry

`brain/reachyd/tools/registry.py`, 68 lines, and the wiring point
`brain/reachyd/tools/__init__.py:16-25`.

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| `Tool` fields | `name`, `description`, `parameters` (JSON schema for the input object), `executor`, `families` | `registry.py:23-29` | `registry.py:1-2`: "one shared registry (name → schema → executor), exposed per backend family (spec §4 / C4)" | re-derive: the plan's slice adds `timeout_s`, `family` as one string, and a `read_only` flag; RRRobot has **no per-tool timeout** at all (see section 2) |
| Executor type | `Callable[[dict], Awaitable[Any]]` — every executor is async and takes one dict | `registry.py:20` | none | carry |
| Default families | `{"openai", "mcp"}` | `registry.py:29`, `41-42` | `registry.py:4-7`: "claude-CLI exposes these via MCP / `--allowedTools` and runs them inside its own process ... OpenRouter/Qwen return control on each `tool_call`, so the TurnEngine drives the loop and calls `execute()` directly. Both paths share the SAME executor — one source of truth." | re-derive: one engine-driven path only (plan 431-432), so the family set collapses to the plan's per-integration family plus `read_only` |
| Third family `mcp_ro` | read-only surface for the IV proposer process | `registry.py:53-55`; `camera.py:63`; `memory_tools.py:194`; `wrappers.py:142` | commit `2e60673` 2026-06-23: "a per-proc mcp_ro MCP config strip every actuator from its surface; a startup tools/list assertion fails closed (auto-disables the knob) unless the surface is exactly {Read,Grep,Glob}+RO MCP" | re-derive as the `read_only` flag (plan 471-472: "The inner-voice proposer is the Tier A model with a read-only tool family, declared in the registry. No process, no prover.") |
| Registration is last-write-wins | `self._tools[tool.name] = tool`, no duplicate check | `registry.py:36-37` | none | re-derive: families are registered and withdrawn at runtime by the integration probe, so the registry needs an explicit withdraw |
| `specs(family)` renders OpenAI function definitions | `{"type": "function", "function": {name, description, parameters}}` | `registry.py:56-58` | none | carry |
| `specs` renders MCP descriptors for any family starting `mcp` | `{"name", "description", "inputSchema"}` | `registry.py:53-55` | `registry.py:53`: "'mcp' and the read-only 'mcp_ro' both want MCP descriptors" | drop with MCP (section 8) |
| Empty family returns `None`, not `[]` | | `registry.py:51-52` | `registry.py:48-49`: "None if empty so a provider that takes `tools=None` for 'no tools' is happy" | carry |
| Unknown tool is a result, not an error | `{"error": f"unknown tool: {call.name}"}` | `registry.py:62-63` | see next row | carry |
| **Executors never raise into the stream** | any exception from an executor is logged at WARNING and returned as `{"error": str(e)}` | `registry.py:64-67` | `registry.py:7-8` (initial commit 2026-06-09): "Executors NEVER raise into the stream: an error becomes a `{\"error\": ...}` result body the model can recover from (mirrors audio_coordinator:1141)" | carry; this is the plan's "Tool errors are results, never exceptions" (line 432) |
| One wiring point | `build_registry(cfg, store, router)` registers camera, memory, wrappers, web, and deep_think only when a router is passed | `tools/__init__.py:16-25`; called `turn/stack.py:165` | `tools/__init__.py:3-6`: "`build_registry(cfg, store)` is the single wiring point"; `stack.py:165`: "router → deep_think (Opus escalation)" | re-derive: the wiring point stays, the router argument goes with the Claude CLI (plan 502-503) |
| Registry is built before the provider | `build_registry` at `stack.py:165`, provider armed at `:167-168` | `stack.py:165-172` | none | carry |

## 2. The tool loop

There are **two** loops at `fae7481`, both capped at eight, and which one runs
depends on a provider class attribute:

- `TurnEngine._run_turn`, `engine.py:1186-1235`, runs when
  `provider.drives_tool_loop` is true.
- `CortexResident.stream_turn`, `providers/cortex_resident.py:142-188`, runs
  its own loop internally and sets `drives_tool_loop = False` so the engine's
  loop does not also run.

At `fae7481` every provider that ships sets `drives_tool_loop = False`
(`resident.py:364`, `cortex_resident.py:104`, `dual_resident.py:35`), so the
engine's own loop is dead code on the deployed path and the cortex adapter's
loop is the live one.

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| `MAX_TOOL_ITERS` (engine) | 8 | `engine.py:43`, `1190` | `engine.py:43`: "OpenAI-backend loop cap (claude-CLI self-caps)"; design doc line 625: "Confirm 8 is enough for the camera-fetch→Read→answer chain plus a memory_search" — never confirmed in the record (brain core D14) | carry the number; the plan states eight (line 431-432) |
| `MAX_TOOL_ITERS` (cortex adapter) | 8, a second literal | `cortex_resident.py:25`, `148` | reason not recorded (`d974a34` 2026-07-07, empty body) | drop the duplicate: one loop, one constant |
| Cap behaviour | falling out of the `for` finalizes with whatever was spoken; engine records a health failure and logs `hit MAX_TOOL_ITERS`; the adapter only logs | `engine.py:1232-1235`; `cortex_resident.py:188` | `engine.py:1232`: "iteration cap hit → finalize with whatever was spoken" | re-derive: the plan's slice ends the cap with **a final assistant turn without tools**, which neither loop does today |
| Loop step | on `tool_call`: execute, append the assistant tool-call message and the tool result message, re-open the stream with the same system prompt and specs | `engine.py:1220-1231`; `cortex_resident.py:170-187` | `engine.py:1187-1188`: "claude-CLI self-drives tools (one pass); OpenAI backends return control on each tool_call so the engine re-opens the stream (C2.1.6)" | carry |
| Exit condition | an iteration that produced no tool call returns | `engine.py:1228-1229`; `cortex_resident.py:164-167` | `engine.py:1229`: "turn complete → classify FINAL/SILENT" | carry |
| One assistant message per iteration | the adapter batches **all** of an iteration's calls into one assistant message with unique ids; the engine appends one pair per call | `cortex_resident.py:170-172` vs `engine.py:1223-1224` | `cortex_resident.py:168-169`: "ONE assistant message carrying the pre-tool text (preserved, or the model re-says it and the user hears it twice) + ALL of this iteration's tool_calls with UNIQUE ids (empty ids collide)" | carry the adapter's shape; parallel calls in one iteration are the normal case |
| Tool-call ids | `tool.id or f"call_{i}"` | `cortex_resident.py:170` | same comment ("empty ids collide") | carry |
| **Tool errors are results** | `_exec_tool` returns `{"error": ...}`; no registry exception reaches the emit path; a missing registry is `{"error": "no tool registry"}` | `engine.py:1237-1245`; `cortex_resident.py:174-175` | `engine.py:1238-1239`: "errors are returned as a tool_result body, not raised (the model decides whether to recover — mirrors audio_coordinator:1141-1152)" | carry (plan 432) |
| Provider errors are **not** results | an `error` event raises `ProviderError` out of the loop (engine) or is yielded and ends the turn (adapter) | `engine.py:1225-1226`; `cortex_resident.py:161-163` | none | carry: a dead engine is a run failure, not a tool result |
| Tool result serialisation | `{"role": "tool", "tool_call_id": id, "content": json.dumps(result)}`; a string result passes through | `engine.py:1715-1718`; `cortex_resident.py:51-53` | none | carry |
| Head-hold flush on the first tool call | a non-sentinel held head is emitted as speech, `classifying` ends, and the rest of the turn streams | `engine.py:1202-1206` | `engine.py:1198-1201` (2026-06-14): "A tool call means this is a WORKING turn ... flush it as speech NOW and drop to pass-through — so the preamble shows BEFORE the ⚙ chip and the post-tool followup streams, instead of the whole turn queuing to the end" | carry (brain core section 4, "Tool call flushes the head") |
| A `tool_call` frame is broadcast **before** execution | `{"type": "tool_call", "run_id", "name", "args"}` | `engine.py:1207-1213` | `engine.py:1207-1209`: "Surface the call AS IT HAPPENS (web console ⚙ chip) ... for the engine-driven loop, broadcast first so the chip shows during execution" | carry; the frame is already frozen in `docs/contracts/body-protocol-v1.md` 4.4 (`type`, `run_id`, `name`, `args`) |
| `args` on the frame is a preview, not JSON | one-line `k=v`, cut at 80 chars plus `…`, `""` when there is no input | `engine.py:1697-1706` | `engine.py:1698`: "One-line human summary of a tool's input for the console chip — never the full payload" | carry (body contract 4.4) |
| Every call is persisted as it happens | `store.record_tool_call(run_id, session_id, name, args)` on a thread | `engine.py:1214-1219`; `session.py:401-407` | `engine.py:1214-1218`: "AUDIT TRAIL (execution gap) ... a wake claiming it acted with zero rows here is provably confabulating. Best-effort; the store write is a synchronous sqlite commit (an fsync) under a lock, so run it OFF the event loop" | re-derive: the row carries `run_id, session_id, name, args, created_at` only. `docs/contracts/store.md:52` requires `run_id, name, arguments, result, ms, error` — the result, the duration and the error are **new**, and they are what the slice's timings come from |
| Superseded mid-iteration | the loop returns as soon as `run.generation != session._generation` | `engine.py:1193-1194` | brain core section 1, generation guard | carry |
| Specs are computed per stream in the engine, cached once in the adapter | `_tool_specs(engine)` each call vs `self._specs` fixed at build | `engine.py:1617-1623` vs `cortex_resident.py:111` | `cortex_resident.py:111`: "fixed at build → cache once" | re-derive: a family that registers and withdraws at runtime (plan 494-496) cannot be cached at build |
| Tools are withheld from a non-driving provider | `_tool_specs` returns `None` unless `drives_tool_loop` | `engine.py:1617-1623` | `engine.py:1618-1619`: "claude-CLI gets its tools from `--mcp-config` at spawn, so it is passed tools=None per stream_turn call" | drop with the CLI |
| A prompt appendix tells the model the tools are the only way to act | `_TOOL_NOTE` appended to cortex's system prompt only | `cortex_resident.py:30-42`, `146` | `cortex_resident.py:27-29`: "The shared bootstrap tells the CLAUDE resident to actuate via built-in Bash/Write; cortex actuates via these registry tools instead ... Closes the 'says logged but never called the tool' execution gap" | re-derive: one persona prompt, one tool table; the note's routing table ("Music → roon. Lights/devices → home_assistant. See what's in front of you → camera.") is the content to keep |
| Spoken placeholder before a slow tool | prompt rule, not code | `workspace-engines/AGENTS.md:162`: "**Before any tool call that may take more than ~1s** (web search/fetch, exec, multiple reads, skill or camera calls), always emit one short line of visible text first" | same | carry as a prompt rule; the plan keeps it for `deep_think` (line 473-474, "behind the same spoken placeholder") |
| **No per-tool timeout in the loop** | neither loop wraps `registry.execute` in `wait_for`; the only timeouts are inside individual executors (4 s camera, 10 s web fetch, 25 s wrappers, 20 s qmd CLI, 14 s qmd daemon), and `deep_think` has none at all | `engine.py:1243`; `cortex_resident.py:174`; `registry.py:60-67` | none | re-derive: `timeout_s` per tool in the `Tool` record, enforced by the loop, is new in this slice. A hung executor today can only be ended by the 120 s run watchdog (brain core D6) |

## 3. camera

`brain/reachyd/tools/camera.py`. One tool. Introduced `8cd60b7` 2026-06-09;
touched only by `2e60673` 2026-06-23 (the `mcp_ro` family).

Model-facing description, verbatim (`camera.py:59-60`):

> "Capture the current camera frame from the robot's eyes. Returns a base64
> JPEG so you can see what is in front of Reachy right now. Takes no
> arguments."

| Field | Value | Source |
|---|---|---|
| Name | `camera` | `camera.py:58` |
| Parameters | `{"type": "object", "properties": {}, "additionalProperties": false}` — no arguments | `camera.py:61` |
| Families | `{"openai", "mcp", "mcp_ro"}` — read-only | `camera.py:63` |
| Executor | HTTP GET `{cfg.robot_url}/camera/latest.jpg` with `Authorization: Bearer {cfg.token}` when a token is set; returns `{ok, content_type, bytes, image_b64}` | `camera.py:23`, `28-45`, `54-56` |
| Timeout | `DEFAULT_TIMEOUT_S = 4.0`, as the `httpx.AsyncClient` timeout | `camera.py:24`, `33` |
| Guards | non-200 → `{"ok": false, "error": "camera returned HTTP <code>"}`; empty body → "camera returned an empty frame"; `> MAX_BYTES = 4_000_000` → "frame too large (<n> bytes)" | `camera.py:25`, `36-42` |
| Errors | `httpx.HTTPError` and `OSError` are logged at WARNING and returned as `{"ok": false, "error": "camera unreachable: …"}` | `camera.py:46-48` |
| Tier / process | no model call; a cross-host HTTP fetch. The frame reaches the model as an image: the MCP path turns `image_b64` into a real MCP image block (`mcp_server.py:79-83`), the cortex path strips the base64 out of the tool result and injects the frame as a follow-up **user** image message (`cortex_resident.py:176-185`) | |

Reasons, quoted:

- `camera.py:1-11` (initial commit 2026-06-09): "HTTP-GET the robot's own debug
  API (`{robot_url}/camera/latest.jpg`, which is 10.0.0.43:8765 — the robot's
  LAN IP, not a separate camera server) ... The endpoint is unauthenticated
  today; we send the shared bearer (`cfg.token`) so it keeps working once the
  robot adds auth (§4.3 'keep it, but add the shared bearer'). Fail-soft: a
  dict with `ok=False` + reason, never a raised exception (the model decides
  whether to retry / narrate)."
- `cortex_resident.py:178-179`: "OpenAI tool results are text-only → strip the
  base64 from the tool_result and inject the frame as a follow-up USER image
  message so cortex SEES it next iteration (camera tool)."
- `camera.py:63`: "read-only: visible to the read-only IV proposer proc".
- The 4 s timeout and the 4 MB cap carry no recorded reason.

**Port note: re-derive.** The tool and its no-argument schema carry. Three
things change. (1) The frame is downscaled to 640 px before it goes anywhere
— `DESIGN-SUMMARY.md:467`, "Camera frames on demand, downscaled to 640 px, as
the perception doctrine already specifies"; RRRobot does no downscale and
will hand a 4 MB base64 blob to the model. (2) The tool returns the model's
**description** of the frame rather than the base64, so the image part is one
Tier A call inside the executor instead of an image riding the conversation
(task 12 Part C.1). (3) The transport is whatever the deployed body serves;
today that is the Pi debug API's `/camera/latest.jpg` (task 07's inventory,
`docs/results/07-phase2-box-kickoff.md:596`, `robot/src/rrrobot/debug_api.py:216`),
which was **refused** when task 07 probed it and has not been re-probed in any
result since. Carry the fail-soft rule verbatim: a blind camera is a fact for
the model, never an exception.

## 4. deep_think

`brain/reachyd/tools/deep_think.py`. One tool, registered only when
`build_registry` receives a router (`tools/__init__.py:22-24`). Introduced by
`d974a34` 2026-07-07 ("coretex", empty body); reasons are the module's own.

Model-facing description, verbatim (`deep_think.py:53-57`):

> "Escalate a HARD question to your deep-reasoning faculty — a slower, more
> capable model that can use tools (memory, web) to think it through. Use for
> genuinely difficult reasoning, planning, or nuanced judgment — NOT routine
> turns. It takes a few seconds, so say a short 'let me think about that
> properly' first. Returns a considered answer to weave into your own reply."

| Field | Value | Source |
|---|---|---|
| Name | `deep_think` | `deep_think.py:53` |
| Parameters | `{"question": {"type": "string"}}`, required, `additionalProperties: false` | `deep_think.py:58-59` |
| Families | `{"openai"}` only | `deep_think.py:60` |
| Executor | streams `router.claude.stream_turn([{user: question}], system=_SYSTEM, model=_OPUS)`, concatenates `text_delta`s, returns `{ok: true, answer}` | `deep_think.py:41-51` |
| Timeout | **none** | `deep_think.py:32-51` |
| Errors | empty question → `{"ok": false, "error": "question is required"}`; no router → "deep_think unavailable (no reasoner configured)"; an `error` event → that error; any exception → `{"ok": false, "error": "deep_think failed: …"}`; empty answer → "empty reasoning" | `deep_think.py:33-51` |
| Tier / process | a **fresh Claude CLI one-shot** at `_OPUS = os.environ.get("MODEL_ID_OPUS", "claude-opus-4-8")`, carrying the reachy MCP tools, which it self-drives | `deep_think.py:22`, `40-42` |

Reasons, quoted (`deep_think.py:1-9`, `20-21`, all 2026-07-07):

- "Cortex (qwen3.6-27b) is fast but shallow; deep_think lets it delegate a
  genuinely hard sub-problem to a fresh Opus one-shot ... Fast by default,
  deep on demand."
- "`deep_think` is `families={\"openai\"}` ONLY, so the Opus reasoner (which
  sees the `mcp` family) does NOT get it → no recursion, for free."
- "Latency (~3-8s: cold claude spawn + its own tool calls) is masked by the
  model's 'let me think about that properly' placeholder (the bootstrap tells
  it to emit one)."
- "Force the DEEP tier explicitly — cfg.claude_primary_model is the last
  CLAUDE tier (sonnet/haiku), which on a cortex resident would make 'escalate
  to a more capable model' run something no better (or WEAKER)."

**Port note: re-derive.** Plan 473-474: "`deep_think` becomes a Tier A call
with thinking enabled and a larger budget, behind the same spoken
placeholder." The schema, the description and the placeholder rule carry. The
Opus process, the `MODEL_ID_OPUS` env var and the router argument go with the
Claude CLI (plan 502-503). Three things are new and must be decided here, not
carried: priority 0 and a deadline from a knob (task 12 Part C.2), a
`max_tokens` budget, and the no-recursion property — today it falls out of the
family split; with one registry it has to be an explicit exclusion, or
`deep_think` can call itself. The `_SYSTEM` prompt (`deep_think.py:24-28`)
carries verbatim: "Return ONLY a clear, considered answer or line of reasoning
the robot can relay — no preamble, no meta-commentary about thinking."

## 5. Memory tools

`brain/reachyd/tools/memory_tools.py`. Five tools. `lcm_grep`,
`lcm_expand_query`, `memory_search` and `memory_get` are read-only
(`families = {"openai", "mcp", "mcp_ro"}`, `memory_tools.py:194`);
`memory_write` is `{"openai"}` only, "the claude resident writes memory via
its built-in Write; this is cortex's equivalent" (`memory_tools.py:208`).

Why they exist at all (`memory_tools.py:1-2`, initial commit): "AGENTS.md
mandates these by name, so they must exist or the prompt instructs dead
tools". `workspace-engines/AGENTS.md:27-28` is the mandate: "**`memory_search`
/ `memory_get`** — mandatory before answering anything about prior work,
decisions, dates, people, preferences, or todos" and "**`lcm_grep` →
`lcm_expand_query`** — recall the **conversation history** itself".

| Tool | Parameters | Executor, timeout, errors | Tier / process | Source | Port note |
|---|---|---|---|---|---|
| `lcm_grep` | `query` (required), `limit` (int, default 10), `spoken_only` (bool, default false) | `store.grep`; over-fetches `limit * 4` when filtering; each hit is `{role, speaker, via, spoken, text[:400], run_id}`; no timeout; errors only via the registry's catch-all | in-process SQLite FTS5 over `turns` | `memory_tools.py:39-54`, `141-143`, `190-193`, `195-200` | re-derive: the store's FTS5 leg already exists (task 11 Part C); the tool is a thin wrapper over it |
| `lcm_expand_query` | `query` (required) | three hard-coded synonym sets (`music`, `mood`, `remember`), joined with `" OR "`; no I/O | none | `memory_tools.py:21-25`, `57-64`, `201-202` | **drop**: three stubs standing in for "the lossless-claw plugin did light synonyming" (`memory_tools.py:20`). Plan 483-484 makes recall one call with a vector leg; caller-side expansion has no place in it |
| `memory_search` | `query` (required) | daemon first: POST `http://127.0.0.1:{cfg.port}/v1/qmd_search` with a 14 s HTTP timeout; `None` on any failure falls back to the CLI `qmd vsearch --no-rerank --json -n 5 --min-score 0.3` with a 20 s subprocess timeout; hits are `{path, score, snippet[:400]}`; a failed CLI returns `{count: 0, hits: [], error}` | the warm `qmd mcp` node child, or the `qmd` binary | `memory_tools.py:67-116`, `148-151`, `203-204` | re-derive: plan 483-484, "one in-process call against sqlite-vec plus FTS5 with a 0.4 s voice deadline; no node, no qmd daemon, no CLI fallback". Both timeouts and the whole fallback ladder go with it |
| `memory_get` | `path` (required) | resolves against `cfg.workspace` when relative, path-traversal guard against the resolved workspace, returns `content[:6000]`; `OSError` → `{path, error}` | filesystem | `memory_tools.py:119-131`, `153-154`, `205-207` | **drop**: it reads the markdown workspace corpus, which the rewrite does not have. `SELF.md`/`ROOM.md` are outputs the prompt never sees (`deploy/brain.env.example`, `BRAIN_VIEWS`), and the store is the log (`docs/contracts/store.md`). Keep the traversal guard as a pattern if any file-reading tool returns |
| `memory_write` | `text` (required), `scope` enum `today` \| `durable` \| `user` (default `today`) | appends `text[:2000]` plus a newline to `MEMORY.md`, `USER.md`, or `memory/<date>.md` in `America/Vancouver`; `mkdir -p` on the parent; no workspace → `{"ok": false, "error": "no workspace configured"}`; `OSError` → "write failed: …"; returns `{ok, wrote, scope, note}` | filesystem | `memory_tools.py:156-186`, `209-215` | re-derive: same capability, `ledger` row plus a `state` row per fact key (task 12 Part C.3, plan 691-692). The scope vocabulary and the "persists immediately, searchable after the nightly re-index" contract carry as behaviour the description must still be honest about |

Reasons, quoted and dated:

- `memory_tools.py:28-32` (commit `bd98a6f` 2026-06-28): `_turn_spoken` —
  "True if the turn was actually said ALOUD. An assistant turn that ended in
  STAY_SILENT carries meta.was_silent=true — a thought it DECLINED to voice,
  not speech ... Self-grounding ('did I say X?') must lean on this, because
  the silent draft is persisted as full text and is otherwise
  indistinguishable from a real utterance." The same commit's body: "The
  resident insisted it had spoken proactive lines ('Eyes are back…') that were
  never voiced — STAY_SILENT wakes whose drafts it later re-read as speech,
  then 'confirmed' via lcm_grep over its own fabricated quote." This is why
  `lcm_grep` hits carry `spoken`, why an unspoken hit is prefixed
  "[stayed silent — never said aloud] " (`memory_tools.py:48-49`), and why the
  description warns "a hit that QUOTES a past line is not proof you said that
  line" (`memory_tools.py:197-199`). **Carry this rule verbatim**; it is the
  confabulation guard, and it survives the change of storage.
- `memory_tools.py:91-96` (commit `e3d39eb` 2026-06-10, "memory_search: 20s
  timeout — cold qmd model loads blow 6s"): "`--no-rerank`: skip qmd's 1.7B
  LLM reranker. On the 8 GB box loading it swapped and timed out (3–18 s); RRF
  vector scores alone return ~1 s with the same top hits ... 20 s, not 6: a
  COLD vsearch (models evicted from page cache) can blow 6 s and
  intermittently broke the resident's memory_search ('tools blocked',
  2026-06-10); warm calls are sub-second."
- `memory_tools.py:69-73` (commit `03917a3` 2026-06-10, "warm qmd daemon:
  memory_search 3-15s -> 10-500ms (Ryan's call)"): "FAST PATH: reachyd's warm
  qmd daemon via POST /v1/qmd_search (10–500 ms) ... the daemon must stay
  singular (680 MB RSS), so it lives in reachyd and we hop over localhost.
  ASYNC on purpose: when this registry executes inside reachyd itself
  (OpenAI-backend turns), a sync hop to our own server would stall the event
  loop."
- `memory_tools.py:157-159` (`d974a34` 2026-07-07, empty body): `memory_write`
  — "Append a memory as markdown to the workspace. Persists immediately
  (readable by memory_get); becomes vsearch-able after the nightly qmd
  update/embed — same as the claude resident's Write path. Append-only
  (nightly passes curate/prune); path is a fixed scope → no traversal risk."
- The 400-char snippet clip, the 6,000-char `memory_get` cap, the 2,000-char
  `memory_write` cap, `n=5` and `min_score=0.3`: reason not recorded.

## 6. Shell wrappers and cortex actuators

`brain/reachyd/tools/wrappers.py`. Seven tools over one subprocess runner.

| Rule or constant | Value | Source | Reason (quoted, dated) | Port note |
|---|---|---|---|---|
| `run_shell` | `asyncio.create_subprocess_exec` with piped stdout/stderr, `wait_for(timeout_s)`, kill and reap on timeout, returns `{ok: code == 0, code, stdout, stderr}` | `wrappers.py:32-53` | `wrappers.py:34-35`: "Run an argv with a hard timeout; kill+reap on timeout so no orphan survives"; `wrappers.py:15`: "Subprocess runs with a hard timeout + kill-on-timeout (the orphan-leak fix from C1)" | drop the runner (plan 690: "No argv parsing, no `/usr/bin/python3` fan-out, no symlinked workspace, no CLIs on the model's PATH"); carry the kill-and-reap discipline wherever a subprocess remains |
| `DEFAULT_TIMEOUT_S` | 25.0 s, every wrapper | `wrappers.py:28` | reason not recorded | re-derive per tool as `Tool.timeout_s` |
| `MAX_OUTPUT` | 8,000 chars each of stdout and stderr | `wrappers.py:29` | reason not recorded | re-derive |
| Timeout result | `{"ok": false, "error": "timed out after 25.0s"}` — a result, not an exception | `wrappers.py:45-49` | as above | carry the shape |
| Missing script clean-fails | `{"ok": false, "error": "unavailable: <path> not found"}` | `wrappers.py:60-66` | `wrappers.py:13-15`: "Each resolves `{workspace}/skills/<dir>/<script>` and clean-fails (`ok=False`, 'unavailable') if the script is absent, so selecting a weak backend (or a not-yet-relocated workspace) degrades, not crashes" | **carry the rule, re-derive the mechanism**: this is the ancestor of plan 494-498, "a tool family that is registered only while reachable ... The model sees 'music control unavailable' as a fact, not an error" |
| Free-form argv schema | `home_assistant`, `face`, `briefing` and `roon` all take `{"args": {"type": "array", "items": {"type": "string"}}}` and pass it straight to bash | `wrappers.py:69-75`, `80-82` | none | **drop the schema shape.** Task 12 Part D.1: "each a tool with a strict schema; no free-form service calls." A model-authored argv reaching `bash` is the thing this slice removes |

The seven tools:

| Tool | Parameters | Executor | Families | Source | Port note |
|---|---|---|---|---|---|
| `home_assistant` | `args` (free-form string array) | `bash {ws}/skills/home-assistant/ha.sh <args>`, 25 s | `{openai, mcp}` — an actuator, kept out of `mcp_ro` | `wrappers.py:84-85`, `133-134`, `137-138` | re-derive: the wrapper drops, the capability becomes the `home_assistant` integration module — probe `GET /api/`, and typed tools for list areas/entities, read a state, call a service on a named entity (task 12 Part D.1, plan 494-498) |
| `face` | `args` | `bash {ws}/skills/face/face.sh <args>`, 25 s | `{openai, mcp}` | `wrappers.py:87-88`, `135-136` | re-derive, later slice: plan 664-665, "FRS as a separate HTTP service (enrollment becomes a brain tool calling perception over the socket)". Not this slice |
| `briefing` | `args` (ignored) | `cat {ws}/briefing/today.md`, falling back to `{ws}/BRIEFING.md`; neither present → `{"ok": false, "error": "no briefing digest yet — it refreshes every few hours"}` | `{openai, mcp, mcp_ro}` — read-only | `wrappers.py:90-100`, `139-142` | re-derive: probe plus a stubbed family this slice (task 12 Part D.3); the fetch and summarize jobs are plan 705-709 |
| `roon` | `args` | `bash {ws}/skills/roon/scripts/roon.sh <args>`, 25 s | `{openai}` | `wrappers.py:102-103`, `145-148` | re-derive: probe plus `roon_status` only this slice; transport control is its own slice (task 12 Part D.2) |
| `remember_fact` | `who`, `fact` (both required), `kind` enum `life\|trait\|pref\|relation\|state\|event`, `provenance` (default `"stated"`), `pin` (bool), `valid_until` (`YYYY-MM-DD`) | `people fact <who> <fact> [--kind] --provenance <p> [--pin] [--valid-until]` on PATH, 25 s | `{openai}` | `wrappers.py:105-118`, `149-158` | re-derive as a brain tool writing the store (plan 691-692). **This schema is the best one in the file** — typed, enumerated, no free text into argv — and it carries as the model for the rest |
| `mark_moment` | `moment` (required), `significance` enum `normal\|high` (default `high`) | `episodic mark <moment> --significance <s>`, 25 s | `{openai}` | `wrappers.py:120-125`, `159-163` | re-derive as a brain tool (plan 691-692) |
| `recall_episodic` | `query` (required) | `episodic recall <query>`, 25 s | `{openai}` | `wrappers.py:127-131`, `164-167` | re-derive: episodic L1–L3 is kept as a mind engine (plan 681); the tool becomes a store query, not a CLI shell |

Reasons, quoted and dated:

- `wrappers.py:1-2` (initial commit): "the load-bearing skills ride a Bash
  substrate, not isolated tools (spec §4/§6 C4)". This is the premise the plan
  reverses at line 690.
- `wrappers.py:137-138` (commit `2e60673` 2026-06-23): "briefing is read-only →
  visible to the read-only IV proposer proc (mcp_ro); home_assistant + face are
  side-effecting actuators and stay OUT of mcp_ro". Carry the read-only/actuator
  split as the `read_only` flag.
- `wrappers.py:91-95` and commit `0171643` 2026-06-21 ("briefing tool: return
  the prepared digest instead of a missing generator"): "The resident took ~a
  dozen tool calls to get aggregated news ... Root cause: the `briefing` tool
  ran `briefing/briefing.sh` — which doesn't exist — so it clean-failed
  ('unavailable: ... not found'), and the resident fell back to hunting the
  cache files by hand." **The lesson to carry: a clean-failing tool does not
  stop the model, it makes the model improvise around it** — which is an
  argument for the plan's status row ("music control unavailable" as a fact,
  plan 497-498) over silent unavailability.
- `wrappers.py:6-7` and commit `44d8620` 2026-06-14 ("roon: add native Roon
  skill; point music scrobbler at Roon"): "music-scrobble.py now reads Roon via
  roon.sh (swapped from the WiiM/ha.sh on 2026-06-14), not this wrapper." The
  Roon core is a LAN address recorded in that commit; the scrobble job is plan
  705-706.
- `wrappers.py:7-9` (commit `95d6c06` 2026-06-28): `face` — "the voice
  identify/enroll path was REMOVED 2026-06 with the voice-id stack; speaker
  labels now come from cortex Sortformer diarization."
- The 25 s timeout, the 8,000-char output cap, and the default
  `significance: "high"` carry no recorded reason.

## 7. web

`brain/reachyd/tools/web.py`. Two tools, `families = {"openai"}` both.

Module reason (`web.py:1-7`, initial commit, current wording from `d974a34`):
"claude-CLI has built-in WebSearch/WebFetch; OpenRouter/Qwen don't, so the
engine-driven tool loop needs orchestrator-side equivalents or current-events
answers + live URLs are 'unavailable' ... web_search is left unconfigured by
default (no key) and clean-fails until a search provider is wired — so it is
honestly 'unavailable' rather than silently wrong." Registration comment
(`web.py:86-87`): "claude-CLI has built-in WebSearch/WebFetch — exposing these
over MCP would shadow the better native ones."

| Field | `web_fetch` | `web_search` |
|---|---|---|
| Description (verbatim) | "Fetch a URL and return its text content." (`web.py:88`) | "Search the web for current information (unavailable on local/OpenRouter backends until a provider is configured)." (`web.py:92-93`) |
| Parameters | `url` (string, required), `additionalProperties: false` (`web.py:89-90`) | `query` (string, required), `additionalProperties: false` (`web.py:94-95`) |
| Executor | scheme check (`http://` or `https://` only), streaming GET with `User-Agent: reachyd/0.1`, `follow_redirects`, `MAX_REDIRECTS = 5`; HTML is squeezed to text by two regexes; returns `{ok, status, content_type, text[:12000]}` (`web.py:37-55`, `21-27`, `30-34`) | `ddgs.DDGS().text(query, max_results=5)` on `asyncio.to_thread`; formats `- title: body [href]` lines; empty query → `{"ok": false, "error": "empty query"}`; no results → `{"ok": true, "text": "no results found"}` (`web.py:68-84`) |
| Timeout | `FETCH_TIMEOUT_S = 10.0` (`web.py:21`, `42`) | **none** (`web.py:76-77`) |
| Guards | `MAX_FETCH_BYTES = 3_000_000` aborts the stream; `MAX_TEXT = 12000` clips the reply (`web.py:22-23`, `51-52`) — `web.py:45`: "stream + cap so a large/redirecting URL can't OOM the in-process daemon (M11)"; `web.py:23`: "hard cap — abort the stream past this (model-controllable → OOM guard)" | none |
| Errors | non-http(s) → `{"ok": false, "error": "url must be http(s)"}`; `httpx.HTTPError`/`OSError` logged and returned (`web.py:39-40`, `56-58`) | any exception → `{"ok": false, "error": "search unavailable: …"}`; `web.py:78`: "ddgs raises on rate-limit/network/import" |
| Tier / process | none; direct HTTP | none; a sync library call moved off the loop (`web.py:74`: "DuckDuckGo (no key). sync → run off the loop.") |

**Port note: carry, both.** Task 12 Part C.4 asks whether `web.py` needs a
key: **it does not**. `ddgs` is a declared dependency —
`brain/pyproject.toml:14`, "ddgs, # web_search for the cortex/OpenAI backends
(DuckDuckGo, no key)" — and neither tool reads a key from anywhere. What they
need is outbound internet, not a secret, so neither needs the integration
probe. Three things to re-derive: a timeout for `web_search`, whose absence
means a hung DuckDuckGo call is bounded only by the run watchdog; the caps
(12,000 chars of text is large against a 500-token volatile tail, plan
417-425); and the description of `web_search`, which still says "unavailable
... until a provider is configured" when a provider has been wired since
`d974a34` — a stale description is a lie to the model.

## 8. Dropped: MCP and the qmd daemon

Both are files under `brain/reachyd/tools/` that register no tool. They are
listed here because the plan drops them by name and because each carries a
rule worth not losing.

| Subsystem | What it is | Source | The plan's reason (cited) | Port note |
|---|---|---|---|---|
| stdio MCP server | 192 lines. `claude` spawns `mcp_server.py` as a child via a `--mcp-config` JSON rendered at every resident spawn; it speaks MCP JSON-RPC over stdin/stdout and each `tools/call` runs the **same** registry executor. Opens `sessions.db` read-only. `REACHY_MCP_FAMILY=mcp_ro` in the read-only proposer's config narrows the advertised surface | `tools/mcp_server.py:1-19`, `36-62`, `94-113`, `139-143` | `REWRITE-PLAN.md:502-503`: "Drop: every Claude CLI path (`resident.py`, `claude_cli.py`, `dual_resident.py`, `ro_assert.py`, `r6.py`, `mcp_server.py`)" | **drop.** Three rules survive it: a tool error is an in-band result with `isError`, never a dead process (`mcp_server.py:14-16`, "a tool error is an in-band `isError` result the model can narrate and recover from ... this process must not die on a bad call"); an `{"image_b64": …}` result becomes a real image block rather than base64 text (`mcp_server.py:74-76`, `79-83`) — the rewrite's camera tool needs the same idea; and a slow tool must not block a fast one (`mcp_server.py:175`, "Concurrent dispatch: a slow tool (briefing, 60s) must not block a ping/list") |
| qmd daemon | 204 lines. One persistent `qmd mcp` node child owned by reachyd at ~680 MB RSS, served to the rest of the system at `POST /v1/qmd_search` (`app.py:663-665`), with `RPC_TIMEOUT_S = 12.0` and `SPAWN_TIMEOUT_S = 20.0`. `rerank` pinned False | `tools/qmd_daemon.py:1-15`, `29-30`; `app.py:663-665` | `REWRITE-PLAN.md:484`: "Recall is one in-process call against sqlite-vec plus FTS5 with a 0.4 s voice deadline; no node, no qmd daemon, no CLI fallback." Also `:932`, "sqlite-vec plus bge-small replaces qmd and node", and `:119`, the brain "absorbs ... the qmd daemon" | **drop.** Two rules survive it: never let a reranker load itself into a latency path (`qmd_daemon.py:10-12`, "`rerank` is ALWAYS False — qmd's schema defaults it TRUE, which loads the 1.7 B reranker into the daemon (+1.1 GB resident, 18 s calls) and never unloads it"); and sanitise the query for the retrieval engine's operator grammar (`qmd_daemon.py:33-39`, commit `b86ef2c` 2026-06-23: "The vec parser reads a hyphen as a negation operator EVEN INTRA-WORD ('inner-voice' → a rejected '-voice'), so the robot's hyphen-heavy vocabulary ... made the per-turn recall fail on basically every turn"). FTS5 has its own operator grammar and the same trap |

## 9. What a tool needs from the environment, and what is here

Config keys are read from the code (`brain/reachyd/config.py:114-159`), never
from any env file. RRRobot resolves everything through `Config.load()`, which
best-effort-loads `REACHYD_ENV` (default `~/RRRobot/brain/deploy/reachyd.env`)
without overriding the real environment (`config.py:13-25`, `117`).

| Tool or subsystem | Needs | Key name in RRRobot | On gx10-1 (2026-09-06) |
|---|---|---|---|
| `camera` | the robot's debug API base URL | `ROBOT_URL` → `cfg.robot_url`, default `http://10.0.0.43:8765` (`config.py:102`, `153`) | the endpoint `/camera/latest.jpg` exists in the Pi app (`robot/src/rrrobot/debug_api.py:216`, task 07 `docs/results/07-phase2-box-kickoff.md:596`) and answered **connection refused** when task 07 probed it (`:892`). **Not re-probed here** — this task sends nothing to the robot. Part C must confirm it |
| `camera` | the shared bearer, sent even though the endpoint ignores it | `REACHYD_TOKEN` → `cfg.token` (`config.py:33`, `122`) | the rewrite's equivalent is `BRAIN_TOKEN` in `~/.config/hexapod/brain.env` (mode 600, present) |
| `deep_think` | a Claude CLI on PATH, an OAuth token, and a model id | `CLAUDE_BIN`, `CLAUDE_CODE_OAUTH_TOKEN`, `MODEL_ID_OPUS` (`config.py:124-125`; `deep_think.py:22`) | `claude` is on PATH at `~/.local/bin/claude`. **All three drop**: the rewrite's `deep_think` is a Tier A call (plan 473-474). Tier A answers on `http://127.0.0.1:8000/health` (HTTP 200) and Tier B on `:8004` (HTTP 200) |
| `memory_search` | the `qmd` binary and its nvm-installed `node` on PATH | PATH, plus `REACHYD_PORT`/`REACHYD_TOKEN` for the daemon hop (`memory_tools.py:91-96`, `138-139`) | `qmd`: **absent**. `node`: **absent**. Both are dropped by plan 484 and 932, so this is expected, not a gap |
| `memory_get`, `memory_write`, all four wrappers | the workspace tree | `WORKSPACE`, default `~/.local/share/reachyd/workspace` (`config.py:111`, `157`) | **absent** on this box. Every wrapper would clean-fail "unavailable" |
| `remember_fact`, `mark_moment`, `recall_episodic` | the `people` and `episodic` CLIs on PATH (`wrappers.py:118`: "`people` resolves via `~/.local/bin` (reachyd PATH)") | PATH | both **absent**. Their sources are `workspace-engines/scripts/people.py` and `episodic.py`; plan 690 removes CLIs from the model's PATH anyway |
| `home_assistant` | `ha.sh` reads `HA_URL` and `HA_TOKEN`, or `$HA_CONFIG` (default `~/.config/home-assistant/config.json`), and hard-fails without them (`workspace-engines/skills/home-assistant/scripts/ha.sh:7-16`) | `HA_URL`, `HA_TOKEN`, `HA_CONFIG` | task 12 Part D.1 puts `HA_URL`/`HA_TOKEN` in `~/.config/hexapod/integrations.env` (600). **That file does not exist** — checked with `stat` only, never read. `~/.config/hexapod/` exists and already holds `brain.env` and `robot-secrets.env`, both mode 600. So the Home Assistant integration runs against a stub this slice, which the brief names as a tested path |
| `roon` | `roon_cli.py` reads `ROON_HOST` or the `host` key of `$ROON_CONFIG` (default `~/.config/roon/config.json`), and a `roonapi` venv at `~/.config/roon/venv` (`workspace-engines/skills/roon/scripts/roon_cli.py:36`, `81`; `roon.sh:20`) | `ROON_HOST`, `ROON_CONFIG`, `ROON_PYTHON` | no `integrations.env`, so no core address here either. Roon's family is stubbed to `roon_status` this slice regardless |
| `web_fetch`, `web_search` | outbound internet; `ddgs` importable. **No key** (`brain/pyproject.toml:14`) | none | egress works: `https://duckduckgo.com/` HTTP 200 in 0.13 s, `https://example.com/` HTTP 200. `ddgs` is **not** in this repo's venv and is not in `pyproject.toml` — it is a dependency to add when the family is registered |
| `briefing` | `{workspace}/briefing/today.md` or `{workspace}/BRIEFING.md` | `WORKSPACE` | absent; the source list is empty this slice by the brief |
| the loop | nothing beyond the model gateway | | `docs/contracts/model-gateway.md:68` already carries the `tool_call` delta the loop consumes: "`tool_call` \| `id`, `name`, `arguments_json` \| complete only; the gateway assembles streamed tool-call fragments and yields once per call." |

No secret file was opened. `~/.config/hexapod/integrations.env` was tested for
existence with `stat` and does not exist; `brain.env` and `robot-secrets.env`
were tested the same way and were not read. RRRobot key names above come from
`config.py`, `ha.sh` and `roon_cli.py`, never from an env file.

## 10. Discrepancies with the plan and the brief

| # | Plan or brief says | Code has | Where |
|---|---|---|---|
| T1 | "Tool loop is always engine-driven (OpenAI-style function calling)." (plan 431) | At `fae7481` the engine's loop never runs: every shipped provider sets `drives_tool_loop = False`, and the live loop is inside `CortexResident`, a provider adapter. `_tool_specs` therefore returns `None` on every engine call and the engine passes `tools=None`. | `engine.py:1189`, `1617-1623`; `resident.py:364`; `cortex_resident.py:104`, `142-188`; `dual_resident.py:35` |
| T2 | "Eight iterations max." (plan 431-432) | Two independent literal `8`s, one per loop, neither derived. On the cap, both loops just stop; there is no final assistant turn without tools, so a turn that hits the cap ends with whatever was already spoken. | `engine.py:43`, `1232-1235`; `cortex_resident.py:25`, `188` |
| T3 | Task 12 Part B: "`Tool(name, description, parameters, executor, timeout_s, family)`" and "execute with the tool's timeout" | RRRobot's `Tool` has no `timeout_s` and the loop applies none. Timeouts live inside five different executors at five values (4 s, 10 s, 14 s, 20 s, 25 s) and two tools (`deep_think`, `web_search`) have none at all. | `registry.py:23-29`, `60-67`; `camera.py:24`; `web.py:21`; `memory_tools.py:77`, `90`; `wrappers.py:28` |
| T4 | Task 12 Part B: "every call is a `tool_calls` row with arguments, result, milliseconds and error" | The row is `run_id, session_id, name, args, created_at`. No result, no duration, no error — `args` is even the 80-char console preview, not the arguments. The store contract's `tool_calls` columns (`result`, `ms`, `error`) have no RRRobot ancestor. | `session.py:28-32`, `401-407`; `engine.py:1211`, `1219`; `docs/contracts/store.md:52` |
| T5 | Plan 691-692: "Model-facing writes (`remember_fact`, `mark_moment`, `note_curiosity`) are brain tools" | `note_curiosity` **does not exist** in RRRobot at `fae7481`, under that or any name. `remember_fact` and `mark_moment` do, as shell wrappers. The nearest thing is `workspace-engines/scripts/curiosity.py`, an engine with its own CLI, no registered tool. This one is designed here, not ported. | `wrappers.py:149-163`; no hit for `note_curiosity` anywhere in the tree |
| T6 | Task 12 Part D.1: "each a tool with a strict schema; no free-form service calls" | Four of the seven wrappers take a free-form `args` string array straight into `bash`. Only `remember_fact` and `mark_moment` have typed schemas. | `wrappers.py:80-82`, `133-148` |
| T7 | Task 12 Part C.1: the camera frame "downscaled to 640 px, sent to Tier A as an image part; the tool returns the model's description" | RRRobot's camera tool does no downscale, no resize, no model call: it returns up to 4 MB of JPEG as base64 in the tool result, and the base64 is then re-injected by the caller. | `camera.py:28-56`; `cortex_resident.py:176-185`; `mcp_server.py:79-83` |
| T8 | Task 12 Part C.4: "carried if RRRobot's `web.py` needs no key" | It needs no key. But `web_search`'s own description still tells the model it is "unavailable ... until a provider is configured", which was true before `d974a34` wired `ddgs` and is false now. | `web.py:6-7`, `74`, `92-93`; `brain/pyproject.toml:14` |
| T9 | Plan 494-498: a family "registered only while reachable" | RRRobot has no withdraw path: `ToolRegistry` only adds, and unreachability shows up per call as `{"ok": false, "error": "unavailable: …"}` after the model has already spent an iteration on it. Commit `0171643` (2026-06-21) is the recorded cost of that: a clean-failing `briefing` tool cost "~a dozen tool calls" of improvisation. | `registry.py:32-45`; `wrappers.py:63-64`; commit `0171643` |

## 11. Not found

| Item | Status |
|---|---|
| A tool named `note_curiosity` | Not in RRRobot at `fae7481`. See T5. |
| A per-tool timeout, anywhere | Not in the registry or either loop. See T3. |
| A `read_only` flag | Only as membership in the `mcp_ro` family set, which is an MCP concept and drops with MCP. |
| A tool registered outside `brain/reachyd/tools/` | None. `registry.add` / `registry.register` appear only in `tools/*.py` and in `brain/tests/golden/test_tools.py`; `build_registry` is called only at `turn/stack.py:165`, `tools/mcp_server.py:108`, and in tests. |
| A recorded reason for | `MAX_TOOL_ITERS = 8` beyond the never-confirmed design-doc proposal; the camera 4 s timeout and 4 MB cap; the wrapper 25 s timeout and 8,000-char output cap; `web`'s 10 s, 12,000, 3,000,000 and 5; `memory_search`'s `n=5` and `min_score=0.3`; the 400-char snippet clip; `memory_get`'s 6,000; `memory_write`'s 2,000. The introducing commits `8cd60b7` ("Initial commit"), `7215701` ("tier 1"), `3e9fa9a` ("tier 2") and `d974a34` ("coretex") carry no body. |
| Whether the Pi debug API answers today | Not established. Task 07 recorded refused; nothing since re-probed it, and this task sends nothing to the robot. Task 12 Part C must confirm before the camera tool can be exercised live. |

## 12. Port summary

Family below is the rewrite's family, not RRRobot's file: `remember_fact`,
`mark_moment` and `recall_episodic` live in `wrappers.py` today and become
memory tools here.

| Tool | Family (rewrite) | Port note |
|---|---|---|
| `camera` | camera | re-derive (640 px, Tier A image part, returns a description; transport confirmed in Part C) |
| `deep_think` | deep_think | re-derive (Tier A with thinking, priority 0, deadline from a knob) |
| `lcm_grep` | memory | re-derive (FTS5 over `turns`; the `spoken` rule carries verbatim) |
| `lcm_expand_query` | memory | drop |
| `memory_search` | memory | re-derive (sqlite-vec + FTS5, one call, no daemon, no CLI) |
| `memory_get` | memory | drop |
| `memory_write` | memory | re-derive (`ledger` row, `source='memory'`) |
| `remember_fact` | memory | re-derive (brain tool writing `state` per fact key; schema carries) |
| `mark_moment` | memory | re-derive (brain tool writing the store) |
| `recall_episodic` | memory | re-derive (store query, not a CLI) |
| `web_fetch` | web | carry (re-derive the caps) |
| `web_search` | web | carry (add a timeout; fix the stale description) |
| `home_assistant` | integration | re-derive (typed tools behind the probe) |
| `roon` | integration | re-derive (`roon_status` only this slice) |
| `briefing` | integration | re-derive (probe now, family stubbed) |
| `face` | perception | re-derive, later slice (enrollment over the perception socket, plan 664-665) |
| stdio MCP server | — | drop (plan 502-503) |
| qmd daemon | — | drop (plan 484, 932) |

Sixteen tools: **2 carry, 12 re-derive, 2 drop**, plus two dropped subsystems.
