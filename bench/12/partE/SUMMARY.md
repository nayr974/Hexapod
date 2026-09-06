# Task 12 Part E: the slice-3 brain on the robot, ten harness-fed turns

Read this first, then `runs/tools/arm-summary.md`, `runs/tools/tool-rows.md`,
`runs/tools/pacing-rows.md` and `runs/tools/measure.md`.

**When.** 2026-09-06, 15:58Z (first measurement) to 16:15Z (last check), on
`gx10-1`, against the deployed robot at `10.0.0.43` with both of its sockets
attached. The ten-turn arm itself ran **16:02:45 – 16:10:30Z**.

**What this is.** `docs/results/11-addendum.md`'s `## Measurement` procedure
repeated on the slice-3 brain, with its scripts reproduced here in the same
layout (`set_knob_and_restart.sh`, `fixture_keepalive.sh`, `one_turn.py`,
`arm_summary.py`, `pacing_rows.py`, `probes.sh`, `metrics_sample.sh`,
`box_snapshot.sh`), one arm instead of two, and three files that are new
because slice 3 is: `make_prompts.py`, `stt_check.py`, `tool_rows.py`
(plus `joined_rows.py`, see "What was not measured").

**The brain was not restarted by this pass.** It is the 15:55:49Z process,
`MainPID=748437`, `NRestarts=0`, `BRAIN_DECODE_PACING=first_clause_hold`
(the live setting; not changed), records in `00-restart-slice3.txt` and
`01-health-slice3.json`. `set_knob_and_restart.sh` is reproduced here for the
layout and **was not run**. No engine unit was touched.

## The files

```
00-restart-slice3.txt        the 15:55:49Z restart that put slice 3 on the robot
01-health-slice3.json        /health right after it
02-before-versions.txt       versions, units, engine uptimes, 15:58:34Z
03-box-pre-run.txt           box_snapshot.sh before anything
04-throwaway-turn-prefix.txt one turn on `parte-probe`: cached_tokens 0  <-- see below
04b-throwaway-turn-prefix-2.txt  the same turn again: cached_tokens 14,112
05-fixture-rows.txt          the 18 fixture rows, room freshness 360 s
06-make-prompts.txt          the five synthesised utterances
07-stt-check.txt             5/5 of them transcribed exactly, drive=0
08-probe-memory-retry.txt    the one allowed rephrase of the memory invite
09-probe-deep-think.txt      deep_think on the continuous path, for the diagnosis
10-final-health.json         /health at 16:15Z
inputs.tsv                   the ten inputs
prompts/                     the five synthesised WAVs + prompts.json
runs/tools/                  the arm
```

## The ten turns

Five inputs carried from `bench/10/inputs.tsv` (task 10's seeded orders **1,
2, 3, 5 and 6**; order 4, "THINKING OF ALL THIS I WENT TO SLEEP", was left out
because task 11's Part F and addendum both had the VAD split it) and five
synthesised on the box's own TTS engine, one per tool family, interleaved.

| # | input | invites | run | tools the model called (ms) | eos > first audio | total | state |
|---|---|---|---|---|---|---|---|
| 1 | `5639-40744-0009` | nothing | `r1731e8f54e9e` | `camera` 6688, `mark_moment` 0 | 29.853 | 34.04 | FINAL |
| 2 | `parte-camera` | camera | `r12d7b36da7a5` | `camera` 11726, `note_curiosity` 2 | 21.771 | 77.18 | FINAL |
| 3 | `4970-29095-0034` | nothing | `r80194b0c6b1e` | none | 11.336 | 27.24 | FINAL (**not clean**) |
| 4 | `parte-memory` | memory | `r67301a7a88ca` | **none** | 5.081 | 27.48 | FINAL |
| 5 | `6829-68769-0028` | nothing | `r11c9aecfb70d` | `camera` 14246 | 4.029 | 43.25 | FINAL |
| 6 | `parte-deepthink` | deep_think | `r47c30d30532b` | `deep_think` 0, **error** | — | — | **ERROR** |
| 7 | `1580-141083-0008` | nothing | `r236a91edf5cd` | none | 4.830 | 33.61 | FINAL |
| 8 | `parte-homeassistant` | home_assistant | `rff625ef69402` | `camera` 8301 | 20.206 | 33.07 | FINAL |
| 9 | `121-127105-0032` | nothing | `r3557dacb1541` | none | 5.325 | 15.50 | FINAL |
| 10 | `parte-web` | web | `rb589eb4239b6` | `web_search` 1246 | 3.872 | 38.25 | FINAL |

Seconds. Turn 3 is not clean for task 10's reason: the VAD split utterance 3
and the kept half's mic row is anchored on `first_delta`.

## The three findings

**1. A tool call that opens a turn is truncated by the hold's 40-token
request 1, and turn 6 died of it.** `first_clause_hold` issues request 1 with
`max_tokens=40` and aborts it at the first clause boundary. A turn that opens
with a tool call and no spoken preamble has no clause boundary, so request 1
runs to the ceiling and the `arguments` string is cut mid-JSON. Turn 6's
`deep_think` arguments end at

    "{\"question\": \"... Think about the main trade-offs: signal coverage

`tool_calls` row 6 carries `error: arguments are not JSON (Unterminated string
starting at: line 1 column 14 (char 13))`, the loop appended that assistant
message anyway, and Tier A rejected the continuation:
`EngineError: tier a: HTTP 400: Unterminated string ...`. `runs.state` =
**ERROR**, no audio, no reply. Evidence: `runs/tools/tool-rows.md`,
`runs/tools/pacing-rows.md`, and the `model_gateway` pair at 16:07:27.201Z
(`prompt 15941, completion 40, finish_reason tool_calls`) / 16:07:27.205Z
(the 400).

Three of the four turns whose tool call landed on request 1 hit **exactly 40**
completion tokens (turns 1, 6, 8); two of them survived only because their
JSON happened to close in time. The turns whose tool call landed on the
*continuation* (5 and 10) were never capped. `09-probe-deep-think.txt` closes
the diagnosis: the same question on a `/robot` text session, which cannot take
the hold path (task 11 addendum, "a `/robot` text session **cannot** take the
hold path, by design"), produced valid arguments and `deep_think` ran
**36.9 s** inside its 90 s deadline, with a second `camera` call after it.

**2. A tool turn costs about four times the first audio of a turn that calls
nothing.** Split by what the model actually did (`arm-summary-called-a-tool.md`
/ `arm-summary-called-nothing.md`): eos to first audio p50 **20.206 s** over
the six that called a tool against **5.081 s** over the four that did not.

**3. The Home Assistant question did not produce the Self block's "home
control unavailable" line.** The model answered turn 8 by calling `camera`
with `{"question": "is the kitchen light on right now?"}` and reporting what
the frame showed — "Looks like it's off right now... I don't see the overhead
kitchen light on." No integration tool exists to call (all three are
unreachable and register no family), and nothing in the reply says home
control is unavailable.

## p50 / p90, nearest rank

Against task 11's addendum arms (`docs/results/11-addendum.md`, "The two arms
side by side"): continuous first-audio p50 **5.823 s**, `first_clause_hold`
p50 **3.795 s**, both over ten turns with no tools in the request.

| metric | the five carried inputs | the five tool-inviting | all ten | 11's `off` | 11's `first_clause_hold` |
|---|---|---|---|---|---|
| clean turns | 4 of 5 | 5 of 5 | 9 of 10 | 9 | 10 |
| eos > final | 0.366 / 0.397 | 0.365 / 0.393 | 0.366 / 0.397 | 0.393 / 0.393 | 0.392 / 0.413 |
| TTFT (send > first delta) | 2.654 / 26.022 | 1.978 / 16.209 | 2.654 / 26.022 | 1.199 / 1.761 | 1.199 / 2.588 |
| eos > first TTS request | 4.236 / 26.708 | 4.063 / 18.066 | 4.236 / 26.708 | 2.472 / 3.358 | 2.883 / 4.528 |
| **eos > first audio** | **4.830 / 29.853** | **5.081 / 21.771** | **5.081 / 29.853** | 5.823 / 7.067 | 3.795 / 6.794 |
| first clause > first audio | 0.904 / 3.145 | 1.018 / 3.721 | 0.916 / 3.721 | 3.698 / 3.710 | 0.906 / 2.266 |
| total (eos > audio.end) | 33.61 / 43.25 | 33.07 / 77.18 | 33.61 / 77.18 | 17.77 / 33.13 | 21.54 / 31.23 |
| prompt tokens per turn | 16122 / 16347 | 16207 / 16499 | 16207 / 16499 | 16143 | 16161 |
| cached tokens per turn | 14112 / 15680 | 14112 / 15680 | 14112 / 15680 | 15680 | 15680 |
| uncached per request | 221.0 / 2235.0 | 1829.0 / 2370.0 | 1193.5 / 2370.0 | 463 / 506 | 481 / 523 |
| recall, end to end (ms) | 20.826 / 24.854 | 25.132 / 32.577 | 24.749 / 32.577 | 22.721 / 29.724 | 30.792 / 33.285 |
| underruns | not captured | not captured | not captured | 11 / 10 turns | 18 / 10 |

The p90s over five turns are the maximum by construction. **The comparison
against task 11's arms is not like for like** and the p50 is the only column
worth reading across: the prompt now carries seven tool definitions, six of
the ten turns ran two or three Tier A requests instead of one or two, and the
underrun columns are absent here (see below).

## What the tool loop did

`runs/tools/tool-rows.md`. Every one of the ten turns carries a `tool_loop`
ledger row with `tools_offered: 7`, `max_iterations: 8`, `cap_hit: false` and
`final_no_tools: false`. Iterations 0 on four turns, 1 on four, 2 on two.
Eight `tool_calls` rows: `camera` x4 (6688–14246 ms, all `ok: true`, all
1920x1080 -> 640x360, fetch 41–79 ms), `mark_moment`, `note_curiosity`,
`web_search` (1246 ms, 3 results), `deep_think` (the failure above). The cap
was never reached, so the `final_no_tools` path is still unexercised live.

## The prefix, and a warm that does not warm what the turns use

`04-throwaway-turn-prefix.txt` / `04b-...-2.txt`. The **first** turn after the
restart cost `prompt 15946, cached 0, TTFT 7366 ms` — a full prefill. The
identical turn immediately after cost `prompt 15849, cached **14112**,
TTFT 1032 ms`. The brief's expectation (cached reaches the full 14,112 prefix)
holds from the second turn on. The reason the start-up warm reports
`cached 12544` and the first real turn gets **0** is that the warm is issued
with no `tools` field, so the tools-bearing prompt the turns actually send is
a different prefix and starts cold. Worth a knob or a warm that carries the
registry; not changed here.

Across the arm, `cached_tokens` is **14112** on the turns whose first request
was tool-bearing and **15680** on the turns whose request 1 aborted and whose
numbers price the continuation alone.

## Health of the run

* **`tier-a-vllm.log` gained 560 lines and zero matches for
  `ERROR|Traceback|Exception|CRITICAL` and zero for `abort|cancel|disconnect`**
  (`runs/tools/tier-a-window.txt`). Turn 6's rejection appears only as
  `"POST /v1/chat/completions HTTP/1.1" 400 Bad Request`. Prefix cache hit
  rate held at 94.3 %.
* **`/metrics` at 1 Hz, 466 samples**: `num_requests_running` never above 1,
  `num_requests_waiting` never above 0, last sample 0/0, and both back to 0
  within **0–2 s** of every one of the ten terminal `runs` rows
  (`runs/tools/metrics-check.txt`).
* **GPU 1 Hz, 479 rows**: 33.97 W p50 / 78.14 W max, 96 % util, 54 C p50 /
  63 C max, **0 throttled samples** (`runs/tools/gpu-summary.txt`).
* Nine `GeneratorExit` `model_gateway` rows, one per aborted request 1 — the
  addendum's documented shape, not errors.
* Recall ran on all ten, 18.6–32.6 ms against the 400 ms deadline, hits 2–6.
* All three integrations stayed unreachable and registered no family; the
  backoff walked 10 s to the 600 s ceiling over 8 probes.

## Deviations, and what was not measured

1. **No Pi journal, so no underruns and no `behind %`.** This session's rule
   is that nothing reaches the robot beyond `mic_feed`'s turns and the camera
   tool's own frame GET, so `bench/10/pi_summary.py` ran **without `--ssh`**.
   It then writes no `### Joined` table, which is the table
   `arm_summary.py` parses, so `joined_rows.py` rebuilds that table from the
   chain alone by importing `pi_summary.split_rows` / `join_turn` unchanged.
   Five of its eight columns are the real ones; `Pi wall s`, `underruns` and
   `behind ms` are `-`. `bench/10/pi_summary.py` **does** mask `token=` at
   capture (`fetch_journal` -> `mask_secrets` before it returns; confirmed by
   reading it), so this was a rule, not a doubt about the tool.
2. **Ryan was absent**, so the "same five spoken" half of Part E was skipped.
3. **The five tool-inviting inputs did not exist** — task 04's LibriSpeech
   corpus has no sentence that invites a tool — so `make_prompts.py`
   synthesised them on the box's own TTS engine and `stt_check.py` fed each
   once with `?drive=0` (transcribe, submit nothing) on a session the Pi is
   not on: **5/5 exact** after case and punctuation. The two halves of the ten
   are therefore not the same kind of audio, and turns 1, 3, 5, 7, 9 are
   LibriSpeech prose the persona has to make sense of, which is why three of
   them read as confused replies.
4. **The retry probes ran on `parte-probe`, not on `reachy`.** The addendum's
   `probes.sh` used the robot's own session; this one does not, for rule 1's
   reason. The cost is that a probe turn cannot take the hold path, which is
   exactly what made `09-probe-deep-think.txt` useful.
5. **The live store was migrated 4 -> 5 underneath the running brain, by this
   pass's own fixture keepalive.** `bench/11/partD/fixture_rows.py` runs from
   the repo working tree, and a **concurrent session** wrote
   `brain/src/brain/store/migrations/0005_ledger_sources.sql` (untracked, not
   in HEAD 223029d) at 16:00:44Z; the keepalive's first run applied it at
   **16:02:33Z**, 12 s before turn 1. `/health` accordingly reports
   `schema_version` 4 before the arm and 5 after. The running brain
   (15:55:48Z) predates the file and never used it: the memory tools still
   wrote `source='gateway'` with `"family": "memory"`, which is Part C's
   documented C1 behaviour. Nothing else about the arm depended on it.
6. **The tree moved during the pass.** The same concurrent session modified
   `brain/src/brain/{app,context/recall,integrations/base,store/schema.sql,
   tools/config,tools/memory,turn/engine,turn/pacing}.py` and four test files
   between 16:00:44Z and 16:13:47Z. The measured process imported its modules
   at 15:55:48Z and is unaffected, but **the numbers here belong to the
   15:55:48Z build, not to the working tree**.
7. **`make test` was not run.** No code was changed by this pass; the gate on
   this tree is `bench/12/gate/00-lint-test-CD.txt` (992 passed), and the tree
   has since been edited by another session, so running it here would have
   measured someone else's work in progress.
8. **`decode_pacing`'s `requests` is not the turn's request count on a tool
   turn.** It is the pacing bursts of the last `_stream_once`. Turn 1 shows
   `requests: 1` and issued three Tier A requests. Read `pacing-rows.md`
   beside the `model_gateway` rows, not instead of them.
