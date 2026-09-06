# Task 11 addendum: the measurement on the robot

Everything here was produced on `gx10-1` on **2026-09-06 between 14:12 and
14:34 UTC**, against the deployed robot (`10.0.0.43`, both sockets up), with
the four engine units untouched and only `brain.service` restarted — three
times, one per arm plus the final one that makes the running brain match the
knob this file records.

Repo state: `git rev-parse HEAD` = `11bb1f8be726a1c86d7aa69cae1a0bac4f7add62`
(task 11, committed) **plus the addendum's uncommitted working tree**,
`git status --short | wc -l` = 14 at the start. Versions: kernel
6.17.0-1032-nvidia, driver 580.173.02 / CUDA 13.0, uv 0.12.9, Python 3.12.14,
Tier A vLLM **0.28.0** serving `unsloth/Qwen3.8-27B-NVFP4` (`max_model_len`
65536, block size 1568) — `10-before-versions.txt`, 14:14:07Z.

**What this measures.** The addendum's three code items were implemented and
tested offline; nothing had run on the robot. This is Part F's procedure
repeated on the addendum code, with Part F's own scripts reused unchanged
(`set_knob_and_restart.sh`, `fixture_keepalive.sh`, `one_turn.py`,
`arm_summary.py`), the same ten inputs (`bench/10/inputs.tsv`), the same
`mic_feed.py --drive-speak 0`, the same `arm_table.py` / `pi_summary.py` /
`ledger_audit.py`, the same per-arm layout under `runs/<arm>/`.

## The files

| file | what |
|---|---|
| `10-before-versions.txt` | commit, tree, kernel/driver/uv/python, Tier A `/version` and `/v1/models` |
| `11-box-pre-restart.txt` | the box and `/health` **before** anything: the pre-addendum brain Part F left running (`MainPID=559439`, 13:27:42Z) |
| `12-final-health.json`, `13-box-final.txt` | the state the box was left in |
| `14-make-lint.txt`, `15-make-test.txt` | the tree after the one code change this pass made |
| `logs/01-restart-continuous.txt`, `logs/02-startup-continuous.txt` | arm 1's restart, whole `brain.log` tail, and the startup lines |
| `logs/03-restart-first-clause-hold.txt`, `logs/04-startup-first-clause-hold.txt` | the same for arm 2 |
| `logs/05-restart-final-off.txt` | the final restart onto the recorded knob |
| `runs/continuous/`, `runs/first_clause_hold/` | the two arms |
| `box_snapshot.sh` | Part F's by-hand `box-before.txt` / `box-after.txt`, scripted so both arms are snapshotted identically |
| `metrics_sample.sh` | Tier A's `num_requests_running` / `waiting` at 1 Hz, for the abort check |
| `probes.sh` | the two live checks the ten fed turns cannot guarantee (items 2 and 3) |
| `pacing_rows.py` | the addendum's new `decode_pacing` fields per turn |
| `verify_items.py` | items 2 and 3 read off one arm's rows, with the Pi's journal lines for the silent turn |
| `decide.py` | the peer's rule applied to the two arms' own files |
| `abort_probe.py`, `00-versions.txt`, `01`–`04` | the earlier, offline addendum pass — not this measurement |

Per arm: `box-before.txt` / `box-after.txt`, `gpu.csv` (1 Hz), `feed.jsonl`,
`inputs.tsv`, `run_ids.txt`, `store-snapshot.sqlite`, `chain.json` / `chain.txt`,
`measure.md`, `pi-journal.txt` (masked at capture), `arm-table.txt`,
`arm-summary.md`, `items.md`, `ledger-audit.txt`, `fixture-keepalive.log`,
`mic_feed.stdout.txt`, `probe-item2.txt`, `probe-item3-*.txt`, `NOTES.md`, and
the PID files the samplers and the refresher were stopped by. Arm 2 also has
`pacing-rows.md`, `vllm-metrics.csv`, `metrics-check.txt`, `tier-a-window.txt`
and `decision.txt`.

## The commands

```
bash bench/11/partF/set_knob_and_restart.sh <off|first_clause_hold>
bash bench/11/addendum/box_snapshot.sh "<heading>"                        > <arm>/box-before.txt
uv run python bench/11/partD/fixture_rows.py --store ~/.local/share/hexapod/hexapod.db
bash bench/11/partF/fixture_keepalive.sh <arm>/fixture-keepalive.log 120  # by PID
bash bench/05/gpu_sample.sh 2400 <arm>/gpu.csv                            # by PID
bash bench/11/addendum/metrics_sample.sh 2400 <arm>/vllm-metrics.csv      # by PID, arm 2
uv run python bench/10/mic_feed.py --drive-speak 0 --out <arm> \
    --label addendum-<arm> --turn-timeout 420 --driven-grace 240
bash bench/11/addendum/probes.sh <arm> <arm-label>
uv run python bench/10/pi_summary.py --chain <arm>/chain.json --ssh pollen@10.0.0.43 \
    --journal-out <arm>/pi-journal.txt --out <arm>/measure.md --label addendum-<arm> \
    --until "@$(date +%s)"
python3 bench/10/runs/arm_table.py <arm>/store-snapshot.sqlite <arm>/run_ids.txt
python3 bench/11/partF/arm_summary.py <arm>
python3 bench/11/addendum/pacing_rows.py <arm>          # arm 2
python3 bench/11/addendum/verify_items.py <arm>
python3 bench/10/runs/addendum/ledger_audit.py <arm>/store-snapshot.sqlite <arm>/run_ids.txt \
    --ledger-baseline N --runs-baseline N --since ...
python3 bench/11/addendum/decide.py runs/continuous runs/first_clause_hold
```

## The two arms

| | arm 1 | arm 2 |
|---|---|---|
| directory | `runs/continuous/` | `runs/first_clause_hold/` |
| `BRAIN_DECODE_PACING` | `off` | `first_clause_hold` |
| brain | restarted 14:14:49Z, `MainPID=606925` | restarted 14:24:02Z, `MainPID=628933` |
| window | 14:15:43 – 14:20:55Z | 14:24:33 – 14:29:28Z |
| `ledger` / `runs` baseline | 561 / 317 | 696 / 368 |
| turns delivered of ten | **10**, all `FINAL` | **10**, all `FINAL` |
| clean (eos-anchored) | 9 of 10 | **10 of 10** |
| GPU, 1 Hz | 432 rows, power p50 32.36 W, util p50 95 %, **0** throttled | 431 rows, power p50 33.62 W, util p50 96 %, **0** throttled |

Both arms ran the fixture refresher at the same 120 s interval, both had the
same four engines and nothing else on the box, and both were fed
`bench/10/inputs.tsv` in the same order.

## The headline

p50 / p90, nearest rank, over each arm's clean turns.

| metric | `off` (arm 1) | `first_clause_hold` (arm 2) |
|---|---|---|
| clean turns behind the percentiles | 9 | 10 |
| eos → final | 0.393 / 0.393 s | 0.393 / 0.413 s |
| send → first delta (TTFT) | **1.199 / 1.761 s** | 1.199 / 2.588 s |
| eos → first TTS request | **2.472 / 3.358 s** | 2.883 / 4.528 s |
| **eos → first audio sent** | 5.823 / 7.067 s | **3.795 / 6.794 s** |
| **first clause → first audio** | 3.698 / 3.710 s | **0.906 / 2.266 s** |
| total (eos → audio.end) | **17.77 / 33.13 s** | 21.54 / 31.23 s |
| `behind` as % of the Pi's reply wall | **57.5 / 63.1 %** | 70.8 / 77.1 % |
| **underruns** | **11 over 10 joined turns, 0.173 per 100 chunks** | 18 over 10, 0.263 per 100 chunks |
| prompt tokens per turn | 16,143 | 16,161 (**request 2 only** — see below) |
| cached tokens per turn | 15,680 | 15,680 |
| uncached tokens per request | 463 / 506 | 481 / 523 |
| requests per turn | 1 | **2** on 8 of 10 |
| `hold_s` | — | **1.004 / 2.763 s**, every release `audio_sent` |
| `abort_used` | — | **true on 8 of 10** (the other two replies ended inside request 1) |
| recall, end to end | 22.721 / 29.724 ms | 30.792 / 33.285 ms |

**The decision, by the peer's rule** (leave the hold on only if its first-audio
p50 is under 3 s *and* its underruns are no worse): **`BRAIN_DECODE_PACING=off`**
(`runs/first_clause_hold/decision.txt`). First audio is **3.795 s** — 0.795 s
over the bar — and underruns are **18 against 11** (0.263 vs 0.173 per 100
chunks). Neither half is met. The knob was set back and the brain restarted a
third time at **14:33:11Z** (`MainPID=655573`), so the running process, which
*is* the addendum code, matches the recorded setting.

**OVERRIDDEN by the planning session, 2026-09-06 — the knob is ON.** Its
reason, verbatim: *"Ryan's decision 16 priority is time to first audio, the
hold takes 2.0 s off it, and the underrun rise (0.263 vs 0.173 per 100 chunks)
is small and has a named cause."* `BRAIN_DECODE_PACING=first_clause_hold` (env
line 97), brain restarted at **14:42:35Z** (`MainPID=657886`, `flip/`), and
again at **14:51:20Z** (`MainPID=660428`) for the one code change the flip
needed: the mode was not observable on a running brain — the start-up line was
logged only for the two burst-loop modes and `/health` did not carry it, while
the `decode_pacing` ledger row is written per *paced turn* and a text-only
probe session takes the continuous path (`engine.py:677`, no `SpeechProgress`).
`app.py` now logs `turn: decode_pacing=…` in every mode and `/health` reports
`decode_pacing {mode, hold_max_s, abort, request1_max_tokens}` —
`{"mode": "first_clause_hold", "hold_max_s": 4.0, "abort": true,
"request1_max_tokens": 40}` (`flip/health-2.json`). Positive evidence that the
process really decodes in the mode: `flip/probe-hold.txt` and
`flip/probe-2.txt`, one probe turn each on session `addendum-probe` with a
silent voice socket held open by `flip/voice_hold.py` (`?speak=0&drive=0`, so
it submits nothing and speaks nothing; the Pi is on `reachy`) — two
`model_gateway` rows per turn, `burst 1` ending `error: "GeneratorExit"`, and a
`decode_pacing` row with `mode: first_clause_hold`, `requests: 2`,
`abort_used: true`, `hold_s: 4.001`, `hold_release: "cap"` (`cap`, not
`audio_sent`, because nothing on that session speaks). `make lint` clean,
`make test` **727 passed** (`flip/16-make-lint.txt`, `flip/17-make-test.txt`).

**But the fix worked, and that is the finding.** Part F's verdict was "the mode
did not hold decode; it just split every reply into two full-prefix requests…
the lever is the size of request 1, not the wait." Sizing request 1 at the
clause did exactly what was predicted of it:

| | Part F (40-token burst) | this pass (abort at the clause) |
|---|---|---|
| eos → first audio p50 | 6.252 s | **3.795 s** |
| first clause → first audio p50 | 3.259 s | **0.906 s** |
| `hold_s` p50 | 0.252 s (3 of 7 at 0.000) | **1.004 s** (0.000 only on the 2 turns with no abort) |
| request 1 | a 40-token burst, ~6 s, ending **after** first audio | 1.25–3.06 s, ending **0.46–2.52 s before** first audio |
| `runs.prompt_tokens` on a 2-request turn | 32,098–32,370 | 16,117–16,203 (request 1 unpriced) |
| underruns | 17 / 9 joined turns, 0.277 per 100 | 18 / 10, 0.263 per 100 |

2.46 s came off first audio against Part F's arm 2 and 2.03 s against this
session's own continuous arm. What did **not** move is the underrun rate: the
continuation's 16,000-token re-prefill still lands in the middle of the reply,
and the speaker still starves at about the same rate. The mode now buys real
latency and still pays for it in gaps; the rule says the gaps decide, so it
stays off until the second prefill is cheaper (a shorter continuation prompt,
or a continuation that does not re-send the whole prefix).

## What the arms verified about the three items

1. **The abort is clean under the robot's real 15,680-token cached prefix.**
   8 aborts in the arm, 9 `GeneratorExit` `model_gateway` rows (the deliberate
   ones), **0** `ERROR|Traceback|Exception|CRITICAL` and **0**
   `abort|cancel|disconnect` lines in the 492 lines `tier-a-vllm.log` gained,
   `num_requests_running` back to 0 within 0–1 s of every turn and
   `num_requests_waiting` never above 0, and `cached_tokens` 15,680 on every
   continuation — the aborted request's blocks were still in the prefix cache.
2. **`SAY: STAY_SILENT` is no longer spoken.** Provoked in both arms
   (`runs/*/probe-item2.txt`): `r80f47fc21800` (arm 1) and `rbbb01b6cda72`
   (arm 2) both ended **SILENT**, persisted `''`, and left **one** line each in
   the Pi's journal — `chat event: state=final … text=''`, no delta, no
   `stream begin`, no `ws-speak summary`, no PCM. Part F's `re94a637bd4ae` is
   the before: `FINAL`, `first_audio`, 2.32 s of PCM.
3. **A queued turn keeps its gate trace.** Arm 1's turn 2 queued on its own and
   reads `presence:daemon-stale rest:awake floor:shadow:margin:ambient
   admission:queued`; the provoked queues `rddbc74d83c80` (arm 1) and
   `raa976af81e7a` (arm 2) read the same shape. **No new row anywhere reads the
   bare `queued`** — the 36 that do in the snapshots all predate 14:14Z.

## Deviations, and what is not verified

* **Spoken turns skipped.** Ryan is not at the robot; the ten spoken turns and
  the wake-name-while-resting turn were not run. Recorded as skipped.
* **Items 2 and 3 had to be provoked.** The VAD did not split utterance 4 into
  Part F's "Went to sleep." fragment in either arm, and no turn of either ten
  wrote the cue; arm 2's ten never queued. `probes.sh` submitted the exact text
  on the robot's own session (item 2) and two back-to-back turns on a probe
  session the Pi is not on (item 3), inside each arm's window, with that arm's
  knob and brain. Item 2 took 3 tries in arm 1 and 5 in arm 2 — the model does
  not write the cue on every sample of that input.
* **One code change, and it is a security fix.** `bench/10/pi_summary.py` now
  masks URL-query secrets (`mask_secrets`, applied inside `fetch_journal`)
  before the journal is written, which is what Part F's post-hoc redaction of
  its own `pi-journal.txt` asked for. Both arms' journals report
  `masked 1 URL query secret(s)` and contain `token=<REDACTED>` and nothing
  else. `make lint` and `make test` were re-run once because of it.
* **`arm_summary.py`'s `uncached / requests` column is wrong for an aborted
  turn** and was left as it is rather than edited mid-measurement: request 1 is
  unpriced, so the turn's whole `uncached` is already the per-request figure.
  Read the arm 2 budget line as 437–523 per request, three over 500, not
  223–450.
* **The `behind` and underrun numbers carry the doubled-TTS caveat** task 10
  recorded for `mic_feed`, unchanged here.
* Both arms' `presence:daemon-stale` / `floor:solo` traces are the fixture's
  120 s refresh lapsing past the gates' 60 s / 90 s windows, as in Part F.
* **Still not verified:** no gate has run in `enforce`; no real perception row;
  no spoken turn, barge-in or rest-wake by name; the 04:00 boundary has still
  only been seen as boot catch-up (both restarts here scheduled it for
  2026-09-07). The reply-quality artefacts Part F recorded are still present —
  four of this pass's probe replies are visible deliberation spoken aloud.
* The pre-existing untracked `bench/08/live/2026…/` directories were left alone.
