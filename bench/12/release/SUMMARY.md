# `BRAIN_FIRST_CLAUSE_RELEASE`: two arms on the robot

`bench/12/ttft/ANALYSIS.md` **Phase 2**, run on `gx10-1` 2026-09-06
16:49–17:30 UTC against the deployed robot at `10.0.0.43`. Ten turns per arm on
`bench/10/inputs.tsv`, `--drive-speak 0`, the addendum's scripts unchanged.

| | arm A | arm B |
|---|---|---|
| `BRAIN_DECODE_PACING` | `first_clause_hold` | `first_clause_hold` |
| `BRAIN_FIRST_CLAUSE_RELEASE` | **`poll`** (set explicitly) | **`event`** |
| brain restart | 16:49:15Z, `MainPID=790536` | 17:08:42Z, `MainPID=861290` |
| code | HEAD **386821a**, tree clean | 386821a **+ another session's uncommitted realign/camera/placeholder work** — see "The build difference" |
| turns | 16:57:58–17:06:24Z, `runs/poll/` | 17:18:44–17:27:16Z, `runs/event/` |

`runs/event-perturbed/` is arm B's **first** attempt (17:09:26–17:15:16Z). It
was discarded, not analysed as clean: another session's live tests put 18
chat completions through Tier A between 17:08 and 17:15
(`bench/08/live/20260906T17*`), three of the ten turns had one land inside
their own request window (`runs/event-perturbed/perturbation.txt`), and
`/metrics` read `running=2` four times. Its files are kept because its numbers
agree with the rerun's on every primary metric, which is itself evidence.

## The knob took, on both arms, before any number was read

| check | arm A | arm B |
|---|---|---|
| start-up line | `decode_pacing=first_clause_hold (request 1 40 tokens, abort on, hold 4.0 s max, release poll)` | `... release event` |
| `/health` `decode_pacing.release` | `"poll"` | `"event"` |
| every `decode_pacing` ledger row | `hold_release_mode: "poll"`, 13 of 13 | `hold_release_mode: "event"`, 12 of 12 |

## The decision: `event`

`decision.txt` (`arm_compare.py`), aborted turns only — a `decode_pacing` row
whose `hold_release` is `audio_sent`.

| metric | arm A `poll` | arm B `event` | ANALYSIS.md predicted | verdict |
|---|---|---|---|---|
| burst 2 started X s **after** `first_audio`, p50 | **0.207** | **0.001** | < 0.02 | **met** |
| the same, p90 / max | 0.213 / 0.213 | 0.002 / 0.003 | | |
| `hold_s` p50 | **1.004** | **0.795** | ≈ 0.79 | **met** |
| `hold_s` min–max | 1.003–1.507 | 0.788–0.811 | | |
| longest text gap at the Pi, p50 | 1.578 | 1.488 | ≈ 1.47 | met |
| `eos → first audio` p50 (clean turns) | 4.670 | 3.378 | must not regress | **not regressed** |
| request 2 TTFT p50 | 0.563 | 0.690 | must not move | moved +0.13 s — see below |
| underruns per 100 chunks, 10 joined turns | 0.351 (22 / 6265) | 0.224 (27 / 12070) | falls toward 0.173 | falls |

**The two arms agree on the same underlying wait, which is the cleanest
evidence the knob does only what it says.** `poll`'s `hold_s` is
1.003–1.006 s on eight of its ten aborted turns (the other two, 1.255 and 1.507, are five and six ticks) — four ticks of `PACING_POLL_S =
0.25` — and `event`'s is 0.788–0.811 s, which is what those four ticks were
rounding up. The saving is the quantisation and nothing else: **0.209 s p50**,
against the 0.213 s `ANALYSIS.md` predicted from the addendum's recorded
files.

**Request 2's TTFT moved and the knob is not why.** Arm B's requests carry
226–268 uncached tokens each against arm A's 168–196, because the build under
arm B re-aligns the prefix with the tools text counted (below), so the
prefill is longer. At the fitted 0.48–0.93 ms per uncached token that is
+60–120 ms, which is the difference.

## The build difference, and what it does and does not touch

Arm A ran on HEAD `386821a` with a clean tree. **Arm B's restart at 17:08:42Z
picked up another session's in-flight work**, which was already in the working
tree (`WorkingDirectory=/home/ryan/Repos/Hexapod`, `ExecStart=uv run brain`).
Its start-up says so:

```
arm A  context: prefix aligned 12114 -> 14112 tokens (+1998 padding, 9 block(s) of 1568)
arm B  context: prefix aligned 13981 -> 15680 tokens (+1699 padding, 10 block(s) of 1568,
                7 tool(s) counted)
```

`/health` gains `prefix_tools` and `realign` on arm B, and the tools registry
is built *before* the align rather than after. This was not intended and is
recorded rather than hidden.

* **It cannot touch the primary numbers.** `hold_s` and burst 2's offset from
  `first_audio` are measured inside `turn/pacing.py` and `turn/engine.py`'s
  wait, from marks the same code writes; neither depends on the prompt's
  shape. The two arms' agreement on the underlying 0.79 s wait is the check.
* **It does touch the secondary ones.** `eos → first audio`, request 2's TTFT
  and the underrun rate all move with prefill cost and reply length, so the
  A-vs-B numbers for those three are **cross-build** and are reported as such.
  The underrun fall from 0.351 to 0.224 per 100 chunks is in the direction
  §1(b) predicted, but arm B's replies were also longer (12,070 chunks against
  6,265), so it is *consistent with* the drought explanation, not a clean test
  of it.

## Health of the two runs

| | arm A | arm B |
|---|---|---|
| turns that produced a run | 10 of 10 | 10 of 10 |
| terminal state | 10 FINAL | 10 FINAL |
| `tier-a-vllm.log`, new lines / `ERROR|Traceback|Exception|CRITICAL` | 605 / **0** | 585 / **0** |
| `400 Bad Request` in the window | **0** | **0** |
| chat completions in the window | 27 | 28 (all this arm's) |
| `/metrics` 1 Hz, `running` max / `waiting` max | 1 / 0 | 1 / 0 |
| GPU 1 Hz | 34.69 W p50, 75.41 max, 96 % util, 57 C p50 | 34.55 W p50, 69.30 max, 96 % util, 55 C p50 |
| Pi journal | pulled read-only over ssh, `pi-journal.txt` | same |
| unmasked URL-query secrets written | **0** | **0** |

`pi_summary.py --ssh` masks at capture: the perturbed arm's window contained
the Pi's `cortex STT WS connected (ws://10.0.0.42:18800/v1/realtime?token=…)`
line and it was written as **`?token=<REDACTED>`**
(`runs/event-perturbed/pi-journal.txt:97`), with the tool printing
`masked 1 URL query secret(s) in the journal before writing it`. The other two
windows contained no such line, so there was nothing to mask in them.

## Tools were live in both arms, which the addendum's arms were not

Every request in both arms carries the seven tool definitions, and the model
chose to call a tool on its own three times: arm A turn 5 (`deep_think`
**158.2 s**, then `note_curiosity`), arm B turns 3 and 10. Arm A's
`deep_think` turn is the 226 s turn, the 160 s text gap and 6 of that arm's 22
underruns; it is **not** an aborted turn (`requests: 1`) so it is outside every
primary number above. Its ledger row is the live confirmation of the thinking
budget: `thinking_tokens 1199` against `thinking_budget 1200`,
`capped: false`.

## Files

```
runs/poll/            arm A: box-before, fixture, gpu.csv, vllm-metrics.csv, chain/feed,
                      measure.md, pi-journal.txt, arm-summary.md, pacing-rows.md,
                      tool-rows.md, ledger-audit.txt, arm-table.txt, gaps.txt,
                      tier-a-window.txt, metrics-check.txt, samplers.txt, store-snapshot
runs/event/           arm B, the same files
runs/event-perturbed/ arm B's discarded first run, plus perturbation.txt
logs/                 00-knob-release-event.txt, 01-restart-B.txt, 02-health-B.json
set_release_knob.sh   the BRAIN_FIRST_CLAUSE_RELEASE / BRAIN_DEEP_THINK_WALL_S anchor edit
arm_compare.py        the decision table; decision.txt is its output
gaps_arms.py          bench/12/ttft/gaps.py pointed at these arms; gaps.txt is its output
ledger_json.py        the double-encoded `ledger.json` reader the ad-hoc queries share
10-final-health.txt   the end state: knobs, PID, /health
```
