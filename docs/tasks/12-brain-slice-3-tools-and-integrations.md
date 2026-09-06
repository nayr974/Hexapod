# Task 12: brain slice 3, tools, the tool loop, and integrations

Slice 2 gave the brain its gates, recall and blocks. This slice gives it
hands: the tool registry and the engine-driven tool loop, the four tool
families RRRobot's brain carries that survive the rewrite (camera,
deep_think, memory, web), and the integration shape from `REWRITE-PLAN.md`
6.1: one module per integration behind a reachability probe with backoff, a
tool family registered only while reachable, and a status row the console
and the self block can read. Home Assistant is the first real integration
if Ryan supplies its address and token; Roon and the briefing fetch get
their probe and status rows with their tool families stubbed until their
own slices.

Specification: `REWRITE-PLAN.md` 6.1 (tool loop, integrations) and 6.4
(model-facing writes are brain tools), `docs/contracts/model-gateway.md`
(`tool_call` deltas), `docs/contracts/store.md` (`tool_calls`, `ledger`,
`state`), `docs/contracts/console-api.md` (integration status). Tools are
extracted from RRRobot's `brain/reachyd/tools/` at fae7481 with citations,
the same way the rules were; MCP and the qmd daemon are dropped by the plan.

Results go to `docs/results/12-brain-slice-3.md`. Logs and measurements
under `bench/12/`.

## Part A: extraction

`docs/rules/tools.md`: every tool RRRobot's brain registers (`registry.py`,
`camera.py`, `deep_think.py`, `memory_tools.py`, `web.py`, `wrappers.py`),
with name, description, parameter schema, executor behaviour, timeouts,
error handling, which model tier or process it calls, and the dated reason
where recorded; a port note per tool (carry, re-derive, drop); MCP and qmd
listed as dropped with the plan's reason. Also the tool-loop rules the
plan states (engine-driven, eight iterations max, tool errors are results)
traced to their source lines. Same format and discipline as
`docs/rules/brain-core.md`.

## Part B: the registry and the loop

1. `brain/tools/registry.py`: `Tool(name, description, parameters,
   executor, timeout_s, family)`, OpenAI function definitions rendered
   from it, families that can be registered and withdrawn at runtime
   (integrations do this), and a `read_only` flag per tool for the
   inner-voice proposer's family later.
2. The loop in the run engine: `stream_turn` with `tools`; on a `tool_call`
   delta, execute with the tool's timeout, append the result as the tool
   message, continue the turn; at most eight iterations, then a final
   assistant turn without tools; every call is a `tool_calls` row with
   arguments, result, milliseconds and error; a tool error is returned to
   the model as a result string, never raised into the emit path. The
   `tool_call` frame goes to the body per the contract.
3. Tests: table-driven over the loop rules with a stub gateway that
   scripts tool calls, including the eight-iteration cap, a timing-out
   tool, and a tool that raises.

## Part C: the four families

1. **camera**: one frame on demand from the Reachy through whatever
   endpoint the deployed Pi app serves it on (task 07's inventory names
   the debug API's `camera/latest.jpg`; confirm it answers now that the
   app runs), downscaled to 640 px, sent to Tier A as an image part; the
   tool returns the model's description. Frames on demand only, per
   `DESIGN-SUMMARY.md` 8.
2. **deep_think**: a Tier A call with `thinking` on and a larger token
   budget, behind the same spoken placeholder the rules describe, priority
   0, deadline from a knob.
3. **memory**: `remember_fact`, `mark_moment`, `note_curiosity` as brain
   tools writing to the store in the shapes 6.4 will read (a `ledger` row
   with `source='memory'` and a `state` row per fact key), so the mind's
   engines find them later without a migration.
4. **web**: carried if RRRobot's `web.py` needs no key; if it needs one,
   carried behind the integration probe shape with the key in the secrets
   file, and stubbed when absent.

## Part D: integrations

`brain/integrations/`: the common shape, `Integration(name, probe,
families, status)`. The probe runs on the scheduler with exponential
backoff between 10 s and 10 min, registers the tool family on the first
success and withdraws it on the first failure, and writes
`state.integration.<name>` (`reachable`, `since`, `last_error`, `detail`)
that the self block renders as one line ("music control unavailable").
Three integrations:

1. **home_assistant**: real if `HA_URL` and `HA_TOKEN` exist in
   `~/.config/hexapod/integrations.env` (600, never printed). Probe:
   `GET /api/`. Family: list areas and entities the token can see, read a
   state, call a service on a named entity, each a tool with a strict
   schema; no free-form service calls. Test against a stub HA server;
   record the live probe result and one read if Ryan supplies the
   credentials.
2. **roon**: probe against the Roon core address Ryan supplies, family
   stubbed to `roon_status` only; the transport control family is its own
   slice.
3. **briefing**: the fetch job shape from 6.4 with the source list empty;
   probe is network reachability of the first configured source; family
   stubbed.

Tests: the probe state machine with a fake clock and a flapping stub;
registration and withdrawal reflected in the registry and the self block.

## Part E: on the robot

Restart the brain unit with the slice, warm, and run ten harness-fed turns
where five of the ten inputs invite a tool (a "what do you see" for the
camera, a "remember that" for memory, a "think hard about" for deep_think,
a "what is the light in the kitchen" for Home Assistant if live), taking
the timings from the ledger and `tool_calls`. Report per turn the tool
calls made, their latency, and end of speech to first audio, against task
11's continuous arm. If Ryan is at the robot, the same five spoken.

## Acceptance

- `docs/rules/tools.md` exists with citations and port notes.
- Registry, loop, four families and three integrations with their tests;
  `make test` and `make lint` clean.
- Part E's table, with at least the camera and memory tools exercised live.
- Home Assistant either live with one read recorded, or stubbed with the
  reason (credentials absent).

## Ryan's parts, none blocking

- Home Assistant's URL and a long-lived access token, and Roon's core
  address, into `~/.config/hexapod/integrations.env` on the GX10, when
  convenient. Without them the integrations run against stubs and report
  unreachable, which is a tested path.
- The persona files, still open.

## Out of scope

The mind's engines (the appraiser, mood, soma, the inner voice), perception,
the console API beyond the status row's shape, body protocol v2, Roon
transport control, and any engine or model change. If something blocks a
step, record it and continue.
