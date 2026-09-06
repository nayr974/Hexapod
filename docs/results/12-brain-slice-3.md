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

_Not started._

## Part C: the four families

_Not started._

## Part D: integrations

_Not started._

## Part E: on the robot

_Not started._

## Acceptance

_Not started._
