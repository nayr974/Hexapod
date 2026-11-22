# 582: the conversation as messages, on a bench before it is live

no-row-moved: not landed; the bench gate passed on run 2 and section 3.3's row moves at the landing

Serves `docs/architecture/personality.md` 3.3 and the latency invariants.
Code: `tools/bench_582.py` (its docstring). Raw: `bench/582/run1/`, `run2/`.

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

`new` failed the gate on r2.2: "Can you search for when the farmers market
opens on Saturday?" got "Give me a sec, looking it up.", then `stop` on the
continuation. Its tail held no tool call anywhere, because run 1 kept tool
runs in the system history. The baseline's 1668 was the bench's own fault:
it warmed once per seal, and one pass does not cache the block it ends in
(brief 488).

The live window, 11-22 01:08-01:44Z on `reachy` (35 of his turns), was
rendered through the engine's template (`run1/render/*.tail.txt`, and
`*.req2.txt` for the continuation). 15 of the 35 live replies end with no
sentence end. The renders show two feeds under 577:
* a promise spiral (38027-38055), each promise with no call kept as an
  assistant turn;
* "What are you up" fed back as a whole turn (38106), followed by "I said
  up to. What are you up to" (38108).

The template is well formed in every shape. Every assistant turn carries
the same empty think block, and the continuation stays open inside the
assistant turn as `continue_final_message` intends. Brief cause (2) is
struck; causes (1) and (3) stand.

Fixes in 94de772b73:
* tool runs are shown with their calls in tool roles;
* a reply that stops mid-sentence stays out of the tail;
* the tail warm repeats to stable;
* the bench repeats warms and replays the live window as it stood.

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

## Latency: why the scripted baseline is faster now

`run2/turns.jsonl` gives each turn's `prompt_tokens`, `uncached_tokens` and
`warm.passes`:
* **Baseline** seals every exchange to a 1600-token block, so the warm
  caches all of it (e.g. 22417 prompt, 20800 cached). A turn then re-reads
  only his last message: 64-76 tokens.
* **New** keeps the run's exchanges in the tail, after the system message's
  boundary (17600). The engine caches whole blocks only, so the warm
  re-caches 17600 every turn (passes `(17818, 17600)` ...). The tail is
  prefilled again on every turn: uncached grows about 50 tokens per exchange
  (109, 207, 265, 306, 362, 402 in run 0) until the tail crosses a block.
  It is not the per-turn context: that is his message in both shapes.

Cost: median +174 uncached tokens, +50 ms TTFT; at the max, 1108 tokens.
The gap is bounded by one block.

It cannot be closed cheaply without giving something up:
* padding inside the conversation would be read by the model;
* rolling the tail into the sealed region every turn is the baseline shape.

The one cheap lever is a token bound on the tail. It would roll the tail
into the region when its open part passes about one block (today the cap is
16 lines). That would cap the worst case near the median, at one re-prefill
per rollover. An engine with finer prefix-cache granularity would close the
gap entirely.
