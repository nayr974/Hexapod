# Addendum arm 2, `first_clause_hold` (the abort path): what the rows say

Window **14:24:33 – 14:29:28Z**, brain `MainPID=628933` (restarted 14:24:02Z,
`logs/03-restart-first-clause-hold.txt`), baselines `ledger` 696 / `runs` 368.
Ten of ten utterances produced a run, all ten `FINAL`, every `decode_pacing`
row reads `"mode": "first_clause_hold"` — the knob loaded — and the live env
sets no other pacing key, so the abort ran at its shipped defaults:
`BRAIN_FIRST_CLAUSE_ABORT=1`, `request1_max_tokens` 40 (the ceiling),
`hold_max_s` 4.0.

**The abort fired on 8 of 10 turns, and this time the hold held.**
`abort_used: true` on eight; the two exceptions (`r11167eb508ff`,
`rdf5af68df2ec`) are one-request turns whose whole reply was 6–7 tokens and
ended before any clause boundary — `requests: 1`, nothing to abort, no hold, no
continuation, which is the "a reply that ends inside request 1" path.
`hold_s` p50 **1.004 s**, max 2.763 s, **0.000 only on the two unaborted
turns**, and every release is `audio_sent`. Part F's was p50 0.252 s with three
zeros among its seven two-request turns.

`ledger-audit.txt` says the same thing from the other side, per turn:

```
burst 1: started ... ended ...   started 2.0-5.3 s BEFORE first_audio
burst 2: started ...             started 0.21 s AFTER first_audio
```

Request 1 now runs **1.25–3.06 s** and **ends 0.46–2.52 s before** the first
audio frame on every aborted turn; the continuation starts 0.05–0.25 s after
it. In Part F
request 1 was a full 40-token burst that ended ~6 s in, i.e. after the audio
had already gone, which is why its hold had nothing left to wait for.

**First audio p50 3.795 s** against continuous's 5.823 s in the same session —
2.03 s better, and 2.46 s better than Part F's 6.252 s. **First clause → first
audio p50 0.906 s** against continuous's 3.698 s: the clause reaches the TTS
early, so the speaker starts on a real clause instead of on a cut made after 40
tokens.

**And it costs underruns: 18 over the 10 joined turns (6,842 chunks, 0.263 per
100 chunks) against arm 1's 11 over 10 (6,354 chunks, 0.173).** Every turn
underran at least once; `behind` p50 is 70.8 % of the Pi's reply wall against
57.5 %. The gap the continuation's re-prefill leaves is still there — it is
just now in the middle of a reply that started earlier.

**Read `uncached` on an aborted turn as ONE request, not two.** This is the
addendum's own change and it inverts Part F's rule of thumb.
`prompt_tokens_per_burst` opens with `0` on every `abort_used: true` turn,
because a stream cut off at the clause never delivers the `include_usage`
chunk, so `runs.prompt_tokens` (16,117–16,203) and `runs.cached_tokens`
(15,680 on every turn) **price request 2 alone**. Part F's arm 2 showed 32,098–
32,370 / 31,360 for the same two-request shape. `arm-summary.md` still divides
by `requests` and therefore *understates* the per-request figure on these
turns: the correct per-request number is the turn's own `uncached`, 437–523,
of which **three are over the 500-token tail budget** (`r573af2d1bc62` 522,
`r369830a8ac97` 523, `rc6aec1dbf6a9` 504) — the same template-framing overshoot
arm 1's single 506 is, recorded rather than rounded away.

`first_clause_tokens` (6–30) is an **estimate** (`len(text)//3`) on the aborted
turns, for the same reason. `first_clause_chars` 17–88, p50 60.

**The abort is clean on the robot's real prompt, not just the probe's.**
* `~/.local/state/hexapod/log/tier-a-vllm.log` gained **492 lines** over the
  arm and **0** matching `ERROR|Traceback|Exception|CRITICAL`, **0** matching
  `abort|cancel|disconnect` (`tier-a-window.txt`). Prefix cache hit rate stayed
  95.1–95.3 %.
* `/metrics` at 1 Hz (`vllm-metrics.csv`, `metrics-check.txt`): 421 samples,
  **max `num_requests_running` 1, `num_requests_waiting` never above 0**, and
  running/waiting were `0/0` within **0–1 s of every one of the ten turns'
  terminal rows**. Nothing was left decoding behind an aborted request.
* The nine deliberate `model_gateway` ledger rows with `error: "GeneratorExit"`
  (eight of the ten turns plus one split half) are the aborts, exactly as the
  addendum documents. **No other Tier A error in the window.** One
  `tier=b CancelledError` at 14:28:25 is the floor classifier's leg being
  cancelled on an overlapping turn, not a Tier A abort.
* The continuation still hits the whole cached prefix: `cached_tokens` 15,680
  on every turn, i.e. the aborted request's blocks were still in the prefix
  cache when request 2 arrived. That was the open question in the addendum's
  "what is NOT verified"; it is answered here.

**One endpointer split.** `r632ea2206044` ("I may as well go and visit the
king.") is marked `*** NOT ONE OF THE TEN ***`; the harness kept the first
half. Every one of the ten mic rows is anchored on `speech_end`, so unlike
arm 1 all ten are `clean`.

**Item 2 needed provoking here too, and took five tries.** No turn of the ten
wrote `SAY: STAY_SILENT`. `probe-item2.txt`: six probes of Part F's exact text
on session `reachy`; try 5 (`rbbb01b6cda72`, 14:31:1xZ) ended **SILENT** with
`''` persisted, 8 completion tokens, `decode_pacing` `requests: 1`,
`abort_used: false`, `first_clause_chars: 0` — the cue arrived whole inside
request 1 and the classifier held it. The Pi's journal has **exactly one line**
for that run, `chat event: state=final runId=rbbb01b6cda72 text=''`: no delta,
no `stream begin`, no `ws-speak summary`, no PCM. The other five probes are
prose, an emotion tag, and two of the visible-deliberation replies Part F
recorded as a reply-quality artefact.

**Item 3 was provoked** (no turn of the ten queued in this arm):
`raa976af81e7a`, submitted 2 s behind `r3775da54c09d` on session
`addendum-probe`, promoted 14:29:47.161Z with
`runs.gate = presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued`
from its `PENDING` row onward.

**GPU, 1 Hz:** 431 rows, power p50 33.62 W, util p50 96 %, **0** throttled rows.
