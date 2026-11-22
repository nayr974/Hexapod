# 582: the conversation as messages, on a bench before it is live

no-row-moved: 582 landed (1616403d); 583 not landed, the bench decides; section 3.3 moves at its landing

Serves `docs/architecture/personality.md` 3.3 and the latency invariants.
Code: `tools/bench_582.py` (its docstring). Raw: `bench/582/run1/`, `run2/`, `bench/583/`.

## How it was run

Engine `qwen3.8-flash-next`, gx10-1 `:18300`, block 1600; each commit run
by the parent from a `git archive` copy, detached:

    PYTHONPATH=brain/src:mind/src:body/src:perception/src \
      /home/ryan/repos/Hexapod/.venv/bin/python tools/bench_582.py \
      --engine http://127.0.0.1:18300 --out <out> --shapes baseline,new,577 \
      --block 1600 --max-minutes 50 --live-db <live store> [--first-min-chars 21]

The parent read these live knobs from the brain's environ:
`BRAIN_PREFIX_BLOCK=1600`, `BRAIN_DECODE_PACING=first_clause_hold`,
`BRAIN_FIRST_CLAUSE_MIN_S=1.0` (21 characters, the floor run 2 passed),
`BRAIN_THINKING=0`, and no `BRAIN_TURN_*`. The bench used priority 1 and
offered 14 tool specs (`meta.json`).

Definitions:
* **Cut:** the last request's finish is `stop`, the reply is under 20
  completion tokens, and it ends with no sentence end.
* **Promise not kept:** the reply opens with a look-it-up promise and no
  call was made.
* **Polluted:** the turn's `/metrics` prefix-cache query delta around its
  request 1 is more than 2% (or 16 tokens) off that request's own prompt
  size. Other engine traffic (the live brain) fell in the window, so the
  turn is left out of the uncached and TTFT columns. It is still counted
  for cuts.

## Run 1 (085afbe616, 21.67 min; `bench/582/run1/summary.json`)

| scripted shape | turns | cut | not kept | polluted | uncached med (p90) | TTFT ms med (p90) |
|---|---|---|---|---|---|---|
| baseline | 61 | 0 | 0 | 18 | 1668 (1672) | 1227.5 (1343.8) |
| new | 61 | 0 | **1** | 13 | 198 (1664) | 396.85 (1055.0) |
| 577 | 61 | 2 | 3 | 16 | 202 (1927) | 401.9 (1268.5) |

`new` failed on r2.2: "Give me a sec, looking it up." then `stop` (its
tail held no tool call; tool runs were kept in the history). The baseline's
1668 was the bench warming once per seal (one pass does not cache the block
it ends in, brief 488). The renders of the live window (11-22 01:08-01:44Z,
35 of his turns, `run1/render/`) show 577's cuts fed by a promise spiral
(38027-38055) and by "What are you up" fed back whole (38106 -> 38108).
The template is well formed in every shape, so brief cause (2) is struck.
Fixes in 94de772b73: tool runs with their calls in tool roles; a reply that
stops mid-sentence kept out of the tail; warms to stable; a live replay arm.

## Run 2 (94de772b73, `--first-min-chars 21`, 29.4 min; `run2/summary.json`)

| shape | turns | cut | not kept | polluted | uncached med (p90, max) | TTFT ms med (p90) |
|---|---|---|---|---|---|---|
| scripted baseline | 61 | 1 | 0 | 10 | 68 (73, 458) | 362.1 (451.2) |
| scripted **new** | 61 | **0** | **0** | 5 | 242 (598, 1108) | 412.1 (579.7) |
| scripted 577 | 61 | 1 | 4 | 6 | 198 (328, 384) | 375.2 (442.6) |
| replay baseline | 35 | 2 | 1 | 18 | 485 (1312) | 583.9 (875.2) |
| replay **new** | 35 | 1 | 2 | 16 | 296 (1729) | 470.2 (1245.3) |
| replay 577 | 35 | **14** | 2 | 10 | 598 (1875) | 698.6 (2015.4) |

**The gate passes on the script**: `new` has 0 cut and 0 not kept over 61
turns. The baseline's one cut is r0.4 "Okay." -> "" (12 tokens).

**The replay reproduces the live fault**: 577 cut 14 of 35, against 13 of
33 live (581). `new` cut 1. Its residual is all inside the promise spiral:
* 38051 -> "Let me search" (9 tokens, cut and not kept);
* 38037 -> "Checking the Times Colonist now." (not kept).

The baseline fails in the same stretch: 38039 "Fair enough. I'll actually do
it now" (cut) and 38047 "One sec." (cut and not kept). That conversation
is his repeated "you didn't search" against a robot that would not call.
The pull comes from the context itself, whichever shape carries it.

## Latency: 582 re-reads its tail; 583 pads it to the block edge

The engine caches whole 1600-token blocks. 582's tail sat past the system
message's boundary, so each turn prefilled the whole tail again (run 2: 109,
207, 265 ... in run 0, `run2/turns.jsonl` `uncached_tokens`). 583
(4afcadeb41, `BRAIN_TAIL_PAD`) pads the system message after each reply so
that it and the tail through the reply end on a block, warms those bytes,
and rolls the tail into the seal past about one block. The floor is his
message, this turn's context and his words: below it the block grid allows
nothing.

## Run 583 (4afcadeb41, `--shapes baseline,new,583 --render-shapes baseline,new,583`, 24.16 min; `bench/583/summary.json`)

| shape | turns | cut | not kept | polluted | uncached med (p90, max) | TTFT ms med (p90) |
|---|---|---|---|---|---|---|
| scripted baseline | 61 | 0 | 0 | 1 | 68 (74, 480) | 306.8 (332.0) |
| scripted new (582) | 61 | 1 | 2 | 2 | 233 (545, 1151) | 391.6 (549.0) |
| scripted **583** | 61 | 1 | **0** | 2 | **68 (74, 97)** | **293.1 (326.7)** |
| replay baseline | 35 | 1 | 1 | 0 | 682 (3269) | 625.7 (1823.9) |
| replay new | 35 | 0 | 1 | 0 | 804 (2288) | 627.8 (1459.4) |
| replay 583 | 35 | 0 | 1 | 0 | 1664 (1707) | 912.7 (1076.3) |

583 reaches the floor on the script: 68 uncached, the baseline's figure.
The two "cuts" are not truncations: new r0.4 "Okay." and 583 r0.7 "Yes."
were both answered `[EMOTION:..] [LOOK:..]`, stage tags and no words, a
wordless act (`turns.jsonl` `text`). The bench now counts those apart as
`wordless`. So the gate holds: 0 cut, 0 not kept on 583.

Replay 583's 1664 is a bench artefact. The replay never warmed after the
live replies, so each turn met a pad the engine had never cached and
re-read the block it sat in (`uncached` 1660-1710 on 17 of 35 turns, a block or more on 20). Live,
the per-turn seal warms after the pad. The real case behind it is a turn
that arrives before that warm completes. The pad is now sent by a turn only
after its warm has completed (`ContextAssembler.confirm_tail_pad`); before
that, the turn sends 582's bytes. The replay now seals, pads and warms after
each live reply, as the brain does. That needs one more run.
