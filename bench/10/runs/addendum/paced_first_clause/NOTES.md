# Addendum arm 3 — `paced_first_clause` (`BRAIN_DECODE_PACING=paced_first_clause`)

The third knob value, measured for the first time. **10 of 10 turns finished**,
and the mode does the one thing it was built to do: it cuts end of speech to
first audio from the continuous arm's 5.648 s p50 to **3.656 s**.

## The knob, and the restart

`bash bench/10/runs/addendum/set_knob_and_restart.sh paced_first_clause` rewrote
the one line `BRAIN_DECODE_PACING=paced` → `=paced_first_clause` in
`~/.config/hexapod/brain.env` (600 `ryan`, still 97 lines; no other key read,
written or printed) and restarted the unit. `restart.txt`: issued 11:27:55Z,
`/health` 200 at +1 s, both robot sockets ESTAB at +2 s, `MainPID=320095`,
`NRestarts=0`, and the brain's own line confirming the loaded mode:

```
2026-09-06 11:27:55,341 INFO brain.app: turn: decode_pacing=paced_first_clause (burst 40 tokens, buffer 6.0 s at 15 chars/s)
```

`BRAIN_PACING_FIRST_BURST_TOKENS` was left at its shipped **24**, the other
pacing knobs at 40 / 6.0 s / 15 chars/s.

## The command

The same as arms 1 and 2, `--out bench/10/runs/addendum/paced_first_clause
--label addendum-paced-first-clause`, window 11:28:05 – 11:37:18Z, the same ten
inputs read back unmodified (`cmp` clean against `bench/10/inputs.tsv`).

## The mode engaged on every turn

Ten `decode_pacing` rows, `mode=paced_first_clause`, `first_burst_tokens=24`,
`bursts` `[2, 2, 3, 2, 2, 2, 1, 2, 2, 2]`.

## The per-turn verification the brief asks for

Both halves of the mode's contract are checked per turn in `ledger-audit.txt`,
from the `decode_pacing` row's `prompt_tokens_per_burst` and the `turn_marks`
row's `first_clause` / `first_audio` marks, against the wall clock of each
Tier A request (one `model_gateway` ledger row per burst, so a burst's start is
its row's `ts` minus its `total_ms`).

**1. Burst 1 ended at the first clause boundary.** On every turn burst 1 is
exactly 24 completion tokens with `finish=length` — the `first_burst_tokens`
cap — and burst 2's prefix is the base prefix plus 24 tokens
(`prompt_tokens_per_burst` `[14444, 14468]`, `[14448, 14472, …]`,
`[14450, 14474]` …, a growth of exactly 24), i.e. everything burst 1 produced
was carried and nothing was lost or sent twice. That the *cut* happened is
visible in what follows the burst: on eight of the ten turns the engine then
entered the first-audio wait (`wait_s` 0.752–0.754 s), which is only reachable
once a clause has been emitted.

The two turns that did not take that path are the two the mode documents:

* `r7f5994dd4183` — **the one-shot extension**: no clause boundary in the first
  24 tokens, so a second request of 15 tokens was issued **back to back with no
  wait** (burst 1 ended 11:28:49.134, burst 2 started 11:28:49.134, `wait_s`
  0.00), capped in total under `BRAIN_PACING_BURST_TOKENS`. Exactly the
  "extended once and capped" rule.
* `r6083c58d4cf4` — one burst of 24 tokens, `finish=length`, and a **`SILENT`**
  terminal: the reply was empty once tags and cues were stripped, so there was
  no clause to speak and no second burst. `SILENT` is a terminal state
  (`docs/contracts/store.md`), so this turn finished; it simply produced no
  audio, which is why it has no Pi row and no first-audio number.

**2. Burst 2 waited for first audio, not for the buffer.** On all eight turns
that took the wait, burst 2 started **0.169–0.192 s after** the `first_audio`
mark — one `PACING_POLL_S` interval, the shortest the wait can be — while burst
1 had started 3.1–5.9 s *before* it:

```
r0371f4c71900  burst 1 started 3.355 s BEFORE first_audio;  burst 2 started 0.190 s AFTER
rfc78c09d1ace  burst 1 started 3.290 s BEFORE first_audio;  burst 2 started 0.188 s AFTER
rc375be3c1321  burst 1 started 3.196 s BEFORE first_audio;  burst 2 started 0.184 s AFTER
rb7376b8cce32  burst 1 started 3.318 s BEFORE first_audio;  burst 2 started 0.169 s AFTER
r5966ac4e3775  burst 1 started 4.405 s BEFORE first_audio;  burst 2 started 0.184 s AFTER
r1d1491361518  burst 1 started 3.241 s BEFORE first_audio;  burst 2 started 0.187 s AFTER
r4aba2d85fd00  burst 1 started 3.143 s BEFORE first_audio;  burst 2 started 0.192 s AFTER
r0656c5487ee3  burst 1 started 5.884 s BEFORE first_audio;  burst 2 started 0.192 s AFTER
```

and from burst 3 on it is `paced`'s buffer rule again (`r4aba2d85fd00` burst 3
at +18.0 s, `r0656c5487ee3` bursts 3 and 4 at +19.0 s and +31.8 s).

**3. The mark order.** Every `turn_marks` row in the arm has `first_clause`
before `first_audio`, by 0.9–3.9 s.

## Headline (six clean turns; full table in `arm-summary.md`)

| span | n | p50 | p95 |
|---|---|---|---|
| eos → first TTS request | 6 | **1.949 s** | 2.638 |
| eos → first audio sent | 6 | **3.656 s** | 3.722 |
| first clause → first audio | 6 | **2.119 s** | 2.793 |
| total (eos → audio.end) | 6 | **19.32 s** | 24.57 |
| eos → final | 7 | 0.392 s | 0.393 |
| send → first delta (TTFT) | 6 | 0.249 s | 0.252 |
| Tier A tok/s while TTS runs | 6 | **6.16** (3.29–6.61; 6.09–8.53 with `pacing_wait_s` subtracted) | |
| prompt tokens per turn | 7 | **28,918** (14,442–43,432) | |

The first-audio distribution is remarkably tight — 3.536 to 3.722 s across the
six clean turns — because the opening burst is a fixed 24 tokens rather than
however long the model takes to reach a sentence end in a 512-token stream.

Underruns **12** over the nine joined replies (2,0,3,2,0,1,3,0,1);
`behind` p50 **68.4 %**; 5,736 chunks and 188.92 s of Pi wall.

## Against the planning session's prediction

The prediction was **~2.2 s to first audio** = 0.4 s VAD + 0.25 s TTFT + ~1 s
for a ten-token clause + 0.56 s of idle synthesis. Measured p50 **3.656 s**, so
the prediction is **1.46 s low**, and the error is not where it was expected:

| component | predicted | measured (p50) |
|---|---|---|
| eos → first TTS request (VAD + STT + TTFT + the opening clause) | ~1.65 s | **1.949 s** |
| first clause → first audio (synthesis with the decoder idle) | 0.56 s | **2.119 s** |
| **eos → first audio** | **~2.2 s** | **3.656 s** |

The front half was nearly right. The back half was not: synthesising the first
clause on `tts-qwen3-vc` takes **2.1 s** even with the decoder deliberately
stopped and waiting, against the 0.56 s the prediction assumed for an idle
engine. Pausing the decoder does help it — the continuous arm's same span is
3.688 s — but it does not get anywhere near 0.56 s, so the remaining second and
a half is the TTS engine's own first-clause latency, not decode contention.

## Two endpointer splits and one silent reply, no human turns

Input 2 was cut into `r4d63ef044890` 'Why should I rust and be stupid?' and
`r7f5994dd4183` 'Sit in an action because I am a girl.'; input 8 into
`rb7376b8cce32` 'Seeing that I am so fine.' and `r0656c5487ee3` 'I may as well
go and visit the king.'; input 7 arrived as one turn with an internal cut,
'The letter. Ran as follows.', whose reply came back empty (`SILENT`).
Everything in the window is a phrase of a WAV the harness streamed. **Nobody
spoke to the robot**: the ledger holds **26 `model_gateway` rows, all
`tags.consumer='turn'`** — 26 requests for 12 runs, because a
`paced_first_clause` run makes one request per burst. Turns 2, 8 and 9 are
excluded from the percentiles (`clean = n`), and turn 7 has no audio to
contribute.

## Nothing else was on the box

`box-before.txt` / `box-after.txt`: the same five units, both robot sockets
ESTAB, `free -h` at 101 Gi used before and after, no ambient load process, the
same five GPU clients as arms 1 and 2.

## The token in `pi-journal.txt` is masked

Same as arm 2: the restart made the robot reconnect and the Pi logged the voice
token in clear on its own reconnect line. Replaced with `<masked>` in the saved
excerpt; a grep for an unmasked token over `bench/10/runs/addendum/` returns
nothing.
