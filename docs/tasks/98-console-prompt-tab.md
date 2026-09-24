# Task 98: a Prompt tab in the console (gx10-1)

Box: **gx10-1**. Written 2026-09-24 by the planning session from Ryan's
words, verbatim: "put the scene jist in the console UI somewhere where I
can review it, actually why not all the context that's fed to the robot
each prompt in its own tab".

## Why

The console (`console/index.html`, served with `/api/*` on the brain's
port, `docs/contracts/console-api.md`) shows runs, turns, the room, the
mind and health, but not the prompt itself. The scene gist reaches the
console's room view JSON (`console/perception_views.py:562`) and the page
does not draw it (`blocks.py:392`). Ryan wants to read exactly what the
model was given on each turn: every block, in order, with the gist and
its clamped Scene line beside each other.

## Part A: keep the last prompts, in memory only

A.1. `ContextAssembler.build` (`brain/src/brain/context/assembly.py`,
returning `AssembledContext` at `:769`) records each assembled context
in a per-session ring of the last 20 (`BRAIN_PROMPT_RING`, default 20):
the `messages` as sent, the `slots` with names and token counts,
`prefix_tokens`, `tail_tokens`, `truncated`, the history counts, the
seal position (which message index and character offset the cached
prefix ends at), `session_id`, `run_id` when the caller has one, and the
brain-clock time. In memory only: no new persistence of prompt text
anywhere (the ledger keeps carrying lengths, not text). The ring is in
the assembler, not `turn/engine.py` (task 94 holds that file).

A.2. Tool messages appended after assembly (`turn/engine.py:3690`) are
not visible to the assembler; the ring entry gains them when the turn's
request is built, by the smallest hook that does not touch engine.py's
held regions, or the tab shows "tool messages: N (not captured)" with
the reason. Say which.

## Part B: the route

B.1. `GET /api/prompt/latest?session=reachy` and `GET /api/prompt/{run_id}`,
under `CONSOLE_TOKEN` like every console route, returning one entry as
JSON: the messages, the blocks (name, tokens, cached or not, the text),
the seal, the counts, the time; `GET /api/prompt?session=reachy` lists
the ring's entries (run_id, time, prefix/tail tokens) newest first. Added
to `docs/contracts/console-api.md` in the same commit.

B.2. Beside it, the current perception state the prompt draws from:
`room_now.gist` in full (text, ts, age, tier) and the Room block's
rendered Scene line, so the full gist and its clamped first sentence can
be compared; the same for the room roster and the Self block.

## Part C: the tab

C.1. A "Prompt" view in `console/index.html`: a picker of the last 20
turns (time, run_id, prefix/tail tokens, cached fraction); the selected
prompt rendered message by message in order, the system prompt split
into its blocks with a header per block (name, tokens, cached or
recomputed), the stable prefix collapsed by default and the volatile
tail expanded, the seal drawn as a rule between them; the history region
labelled with its turn count; tool messages shown as such; the Scene
line highlighted with the full gist and its age in a side panel, and a
note when the gist was withheld (older than 180 s) or absent.

C.2. Live: the tab refreshes on each new turn (the page's existing
polling or event route), never on a timer that re-renders while Ryan is
reading a block.

## Part D: tests and publish

D.1. Tests: the ring holds the last N per session and evicts oldest; the
route returns the latest for the named session and 404 for an unknown
run_id; the token-limited render of a fixture context lists every block
with its count; the page's view is exercised by whatever the console's
existing page tests do (say what that is).

D.2. A gated brain restart publishes it (rides task 93's, or its own if
93 is later than an hour), the step line naming the commit.

## Hazards

Read-only against the store; the ring is memory only and capped;
console routes stay behind `CONSOLE_TOKEN` (never printed); the prompt
text is Ryan's conversation and leaves the box only to his own browser
on his own console. No text of his in tests (fixtures invented), in
`bench/` or in results. Scope: `context/assembly.py` (the ring),
`console/api.py`, `console/perception_views.py`, `console/index.html`,
the contract file and tests; not `turn/engine.py`, not `session.py`.

## Record

`docs/results/98-console-prompt-tab.md` with a screenshot-free
description of the tab (a screenshot would carry his conversation) and
the contract addition's hash.
