# Task 88: the scene gist to one sentence, the camera tool to a full description (gx10-1)

Box: **gx10-1** (perception's gist stage and the brain's camera tool both
run there; the gist's engine is Tier B on gx10-2 and is not touched).
Written 2026-09-24 by the planning session from Ryan's two rulings of
05:0xZ, verbatim:

> "I think the camera tool should return a much more detailed description."
>
> "otherwise the persistant scene gist is fine if shorter is useful"

## Why

The two calls share one prompt today. `perception/src/perception/gist.py:286-296`
takes `DESCRIBE_SYSTEM` verbatim from `brain/src/brain/tools/camera.py:98-103`
("two or three plain sentences") and the same `max_tokens` 220
(`gist.py:170-177`, `tools/config.py:94`), so that task 31 could compare
"the same call with a different frame source". That reason is spent, and
the two consumers now want opposite things:

- The gist runs once a minute and is 97 percent of Tier B's traffic; its
  3.9 s p50 is 97.3 percent decode of about 73 output tokens at about
  20.4 tok/s (`bench/85/gx10-2/TIER-B-GIST-LATENCY.md`, 3,898 requests;
  handoff 2026-09-24 03:47Z). Its ONLY model-facing reader is the Room
  block's Scene line, which takes the FIRST SENTENCE clamped to 140
  characters (`brain/src/brain/context/blocks.py:101`, `:354-379`; 70.6
  percent of first sentences fit, p50 111 chars, `blocks.py:96-97`,
  `:337-343`). The appraiser brief has `SCENE` and `OBJECTS` as `_absent`
  emitters (`mind_loop/brief.py:23-24`), nothing under `mind/src/mind`
  reads `gist`, the ledger row carries chars only, the console page does
  not draw it (`docs/tasks/drafts/gist-and-mind-quality-bar.md` sections
  1 to 2). Two thirds of every gist is read by nothing. A one-sentence
  gist loses no model-visible content and returns about 2 s of Tier B a
  minute.
- The camera tool is called when the person asks what the robot sees
  (`prompts/TOOLS.md:59`, `:70`, `:94-101`), and its whole result enters
  the turn as the tool's answer, unclamped (`camera.py:349-359`; no
  truncation of tool results found on the reply path, the worker
  confirms by reading it). Ryan wants that answer much more detailed.

## Part A: the gist to one sentence

A.1. The gist gets its own prompt constant in `gist.py` (`GIST_SYSTEM`),
no longer imported from or equal to the camera tool's. The ask: ONE plain
sentence naming the people present and what they are doing, then the
setting and light only if the sentence has room; only what is visible;
no preamble, no speculation, no comment about the image or the camera.
The person count must be unambiguous in the sentence (the Scene line sits
beside the roster in the same prompt; a disagreement is a contradiction
in the prompt, draft section 2.1). `max_tokens` becomes the gist's own
(`GIST_MAX_TOKENS`, 60 as a ceiling; the model stops itself, and a cap
that cuts a sentence mid-word is the wrong cap, so the ceiling is read
against the measured length in A.3 and raised if `finish_reason=length`
ever appears). The comment at `gist.py:286-289` is rewritten to say the
prompts diverged on 2026-09-24 on Ryan's word and why; `gist.py:171`'s
note about the shared constants goes with it.

A.2. A test that the gist's prompt is not the camera's and asks for one
sentence (the two constants compared as one assertion, so a future
"tidy-up" that re-unifies them fails a test), and a test that the
clamped Scene line built from a one-sentence answer ends on its full
stop, not an ellipsis (import `blocks._clamp`; do not re-implement).

A.3. Before and after, from `gist_call` rows, keys selected by name (the
row carries no text): `chars`, `completion_tokens`, `prompt_tokens`, the
call ms, `finish_reason` if the row has it; n, window and query for each
arm; the before arm is the 24 h preceding the restart, the after arm the
first 60 calls. Expected: completion tokens roughly a third of 73, call
ms roughly 1.3 to 1.8 s (the arithmetic from the bench file's rate; a
prediction until read). The Scene line's content check is by shape, not
text: over the first 60 after-calls, the count of gist first sentences
that fit 140 chars (before: 70.6 percent, `blocks.py:96-97`) and the
count whose stated person count disagrees with the roster at the same
tick (before: unmeasured; measure it on the before arm too, from the
`room_now` payload at the tick, not from the text leaving the box).
Ryan's blind read of a handful of before/after clamped lines is his, in
the morning, on the box (`ROOM.md` on disk is the place); no gist text
travels into a results file, a commit or a message.

A.4. Perception restart at the quiet gate (three clauses in one call),
step line with the commit and the knobs the new process runs with, read
from the child process.

## Part B: the camera tool to a full description

B.1. `camera.py`'s `DESCRIBE_SYSTEM` becomes the detailed ask: describe
the frame thoroughly, in paragraphs, not a list: each person (where they
are, posture, what they hold, where they look, expression, clothing),
every object that can be made out and where it sits, any readable text,
colours and materials, the setting, the light; if a `question` was
given, answer it first and fully, then the rest; only what is visible;
no preamble, no speculation about what is out of frame, no comment about
the image or the camera. `DEFAULT_CAMERA_MAX_TOKENS` rises to a ceiling
(600) with the same rule as A.1: read the measured length and never let
the cap cut a sentence. The `DESCRIPTION` the model reads (`camera.py:146-`)
and `prompts/TOOLS.md:59`, `:94-96` say what the tool now returns (a
detailed description) and how long it takes (B.3's number, not "a few
seconds" if the number says otherwise).

B.2. Cost, named before it is measured: at Tier B's measured ~20.4 tok/s
a 300-token description is ~15 s of the person waiting behind "Let me
take a look." (`camera.py:118` `PLACEHOLDER`; `EXPECTED_S` 6.7 at `:113`
is task 12's number on an engine this box no longer runs;
`camera_deadline_s` 25.0 at `config.py:93`). Tier A (the voice engine,
`detail: true` today, `config.py:78`) decodes faster and the reply is
already waiting on the tool, so the look competes with nothing of the
same turn; but it is the voice engine, and a look in flight when the
next turn starts is the collision task 75 measured for the gist.

B.3. Measure both tiers with the production tool path at the quiet
gate (Ryan is away; his last turn's time and the gate read in the step
line): five frames from the camera URL (a read of 192.168.88.2, allowed;
nothing to the Pi's daemon), each described once on Tier B with the new
prompt and once on Tier A, through `camera.py`'s own executor (a bench
`ToolContext` and the gateway, no fake), so the row that lands is the
row the robot's turn would write. Per call: `fetch`, `downscale`, `look`
ms as the tool's own `frame` string reports them, `completion_tokens`,
`finish_reason`, chars; the engine's `_count` deltas on the Tier A rows
(exactly 1 each or the row is dropped as contaminated). BEFORE the first
Tier A call: read the ledger for any `tool=camera detail=1` call since
the current engine began serving (its SERVE line's time); if none, this
is the first image request the current engine has taken through
`/v1/chat/completions`, and the step line says so; the shape is the API
server's own multimodal chat path, validated at its boundary, not the
raw embeds route that killed the engine on 2026-09-19 (CLAUDE.md), and
the call is still made with the gate open and the outcome recorded
either way. Ten calls, two arms, no more; the frames stay under
`/dev/shm` and are removed at the close; no description text leaves the
box (chars and tokens in the results).

B.4. (SUPERSEDED 2026-09-24 06:3xZ: Ryan, "I thought we weren't going with a small model"; the camera tool's default tier becomes Tier A by BRAIN_CAMERA_TIER=a in brain.env at task 91's restart; B.3's two-tier measurement still runs for the record.) Ship the detailed prompt on the default tier (b) with `EXPECTED_S`
set to the measured Tier B look p50 and the model-facing texts saying
so, riding the brain restart task 84 Part B is waiting on. Then the
choice that is Ryan's, put to him in the morning in plain words with
B.3's two numbers: leave the detailed look on the second box and wait
that long, or move it to the voice engine and wait less. Nothing else is
held on it.

B.5. A test on the sequence: a tool result of B.3's measured length
passes through the turn to a spoken reply (the reply path handles a
~2,000-character tool result without truncation or a second clamp;
found by reading the path and by one test that drives it with a result
of that size and asserts the model request carries it whole).

## Hazards

The usual for a brain and a perception restart (clean tree under the
publish's scope, the whole tree's tests, the gate's three clauses in the
restart's call, the knobs printed from the child). The frames and every
description are of Ryan's house: chars, tokens and counts travel, text
never, into results, commits or messages; frames on `/dev/shm`, removed.
Tier B is gx10-2's; nothing on it changes (the saving is on the caller's
side). The Tier A calls are ten, at the gate, with the read of prior
`detail=1` calls first. No request to the Pi's daemon; the camera URL is
a read. `bench/88/` under 5 MB.

## Record

`docs/results/88-gist-and-camera-split.md`; queries and the ten-call
table under `bench/88/gx10-1/`; the gist's new cost into
`docs/rules/turn-latency-invariants.md` beside task 75's collision term;
a dated note in `docs/tasks/drafts/gist-and-mind-quality-bar.md` that
the coupling in 5.1 was resolved by divergence.
