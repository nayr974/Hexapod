# 582: the conversation as messages, on a bench before it is live

no-row-moved: not landed yet; the gate failed on run 1 and run 2 is owed, section 3.3's row moves at the landing

Serves `docs/architecture/personality.md` 3.3 and the latency invariants.
Code: `tools/bench_582.py` (its docstring). Raw: `bench/582/run1/`.

## Run 1

Engine `qwen3.8-flash-next` at gx10-1 `http://127.0.0.1:18300`, block 1600.
Candidate commit 085afbe616, archived to `/tmp/bench582` and run by the parent
session as a detached unit, 21.67 min:

    PYTHONPATH=brain/src:mind/src:body/src:perception/src \
      /home/ryan/repos/Hexapod/.venv/bin/python tools/bench_582.py \
      --engine http://127.0.0.1:18300 --out <out> --shapes baseline,new,577 \
      --block 1600 --max-minutes 50 --live-db <live store>

Live knobs as the parent read them from the brain's environ:
`BRAIN_PREFIX_BLOCK=1600`, `BRAIN_DECODE_PACING=first_clause_hold`,
`BRAIN_FIRST_CLAUSE_MIN_S=1.0`, `BRAIN_THINKING=0`, no `BRAIN_TURN_*`.
The bench used its defaults (hold on, the pacing default floor, thinking off,
engine sampling defaults, priority 1). 14 tool specs were offered
(`meta.json`). Calls: 372 turn requests, 204 warms, 870 `/tokenize`, 210
`/detokenize`, 366 `/metrics` (`summary.json` `calls`).

Counts: `bench/582/run1/summary.json`; per turn, `turns.jsonl`.

| shape | his turns | cut | promise not kept | polluted | uncached median (p90) | TTFT ms median (p90) |
|---|---|---|---|---|---|---|
| baseline (pre-577) | 61 | 0 | 0 | 18 | 1668 (1672) | 1227.5 (1343.8) |
| new (582) | 61 | 0 | **1** | 13 | 198 (1664) | 396.85 (1055.0) |
| 577 (reverted) | 61 | **2** | 3 | 16 | 202 (1927) | 401.9 (1268.5) |

The gate (0 cut and 0 promises not kept on `new`) FAILED on one turn, r2.2:
"Can you search for when the farmers market opens on Saturday?" ->
"Give me a sec, looking it up." Request 1 was aborted at that clause; request
2 (`continue_final_message`) returned `stop` with no text and no call.
577's cuts: r0.1 "Yes, robot." -> "That's me. What's up" (18 tok), r0.7
"Yes." -> "Enjoy it" (8 tok).

**Polluted.** A turn whose `/metrics` delta of prefix-cache queries around
its request 1 is not that request's own prompt size (more than 2%, or 16
tokens, off) had other traffic on the engine in that window (the live
brain's turns, warms, inner life). Its uncached count cannot be attributed,
and it is left out of the uncached and TTFT columns. It is still counted for
cuts.

**The baseline's 1668 is the bench's fault, not the baseline's.** The
bench warmed once after each seal. The brain repeats a reseal's warm until
it is stable (brief 488) because one pass does not cache the block it ends
in. So every baseline turn re-paid the block its seal had added: 1668 is
1600 plus the turn's own message. Run 2 repeats every warm to stable, as the
brain does. The new shape's median, 198, is its tail plus his message above
the system message's boundary. Its p90, 1664, is a tail that crossed a
block after a one-pass warm (same cause).

## What the bench lacked: the live window, read

Each of his 35 turns in the live window, 11-22 01:08-01:44Z on `reachy`
(the live store opened `?mode=ro`), was rendered through the engine's
template under each shape (`render/index.jsonl`; `*.tail.txt` is the
rendered prompt from the system message's last 200 characters on, and
`*.req2.txt` is the continuation request after the live reply's first
clause). 15 of the 35 live replies end with no sentence end (`reply_cut_like`).
They come in two runs, and the renders show what fed them:

1. **A promise spiral** (38027-38055). "Let me look into it." -> "On it." ->
   "Right, I'm on it now" -> "Searching" -> ... -> "[". Under 577 every one
   of those promises with no call after it is an assistant turn of an
   8-message tail, so the model's own turns read "promise, then stop", and
   each reply copied the one before.
2. **A reply that stopped mid-sentence, fed back whole** (38104-38110).
   `577-turn38108.tail.txt`: the tail holds `[EMOTION:thinking] What are you
   up<|im_end|>` as a complete assistant turn, and the next live reply was
   "I said up to. What are you up to". Run 1's `new` shape still showed that
   line (`new-turn38108.tail.txt`).

The template itself is well formed in every render. Each assistant turn,
past or present, carries the same empty `<think>\n\n</think>\n\n`. The
continuation (`req2`) ends inside the assistant turn with no `<|im_end|>`,
which is what `continue_final_message` is meant to do, and it is the same in
all three shapes. So cause (2) of the brief, the template, is struck. Causes
(1) and (3) stand: tails fed with promises and unfinished lines, and
unprompted lines with nothing before them. The stand-ins answer (3).

The script could not have reproduced this. Each run starts on a fresh store,
so no tail ever held a promise spiral or a fed-back fragment. Its prompts
were 17,665-28,864 tokens against the window's 17,692-31,837, it had no
prelude, its room was blind, and 14 tools were offered against the live
registry's. 577 cut 2 of 61 scripted turns. The live window cut 15 of 35.

## Changes after run 1 (this commit)

* A run that called a tool is now shown with its call in the tail:
  assistant `tool_calls` (its first sentence before the call), one `tool`
  message per `tool_calls` row (results clipped at 1200 characters), then the
  rest of the reply. In run 1 such a run was held in the system history, so
  the tail's assistant turns never called anything, and r2.2's promise
  stopped. A bare promise still stays out of the tail.
* A reply that ends with no sentence end, when it was not cut by him, stays
  out of the tail, together with everything before it
  (`history.ends_a_sentence`). This is the 38106 -> 38108 feed.
* The tail warm repeats to stable (`warm_prefix(repeat=True)`).
* The bench repeats every warm to stable. It also REPLAYS the live window:
  each of his turns there is sent under each shape from the live conversation
  as it stood, with the live replies and never the model's new one. So
  "does this shape cut where 577 cut live" is asked of the live context
  itself.

Tests: `tests/rules/test_582_the_conversation_as_messages.py` and
`tests/test_bench_582.py`, each arm seen to fail on the reverted tree.

## Run 2 (owed)

The same command on the new commit. Run 2 reports the script and the live
replay as separate rows. The gate is 0 cut and 0 promises not kept for `new`
on both, with the uncached and TTFT columns compared against the baseline's
repeated warms.
