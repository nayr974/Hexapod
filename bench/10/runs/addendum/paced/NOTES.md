# Addendum arm 2 — `paced` (`BRAIN_DECODE_PACING=paced`)

The arm the first run could not finish. **It finishes now: 10 of 10 turns, no
deadlock.** The flush hook from "Addendum fixes" §1 is doing what it was built
to do — including on input 3, the exact utterance whose run hung for good in
`../../d-paced/BLOCK.md`.

## The knob, and the restart

`bash bench/10/runs/addendum/set_knob_and_restart.sh paced` rewrote the one line
`BRAIN_DECODE_PACING=off` → `BRAIN_DECODE_PACING=paced` in
`~/.config/hexapod/brain.env` (600 `ryan`, still 97 lines; no other key was
read, written or printed) and restarted the unit. `restart.txt`: issued
11:15:59Z, `/health` 200 at +1 s, both robot sockets ESTAB at +2 s,
`MainPID=316748`, `NRestarts=0`. The brain's own log line confirms which mode
the process loaded:

```
2026-09-06 11:15:59,432 INFO brain.app: turn: decode_pacing=paced (burst 40 tokens, buffer 6.0 s at 15 chars/s)
```

The other three pacing knobs were left unset, i.e. `BRAIN_PACING_BURST_TOKENS=40`,
`BRAIN_PACING_BUFFER_S=6.0`, `BRAIN_PACING_CHARS_PER_S=15`,
`BRAIN_PACING_FIRST_BURST_TOKENS=24` (the last is inert in this mode).

## The command

The same as arm 1, `--out bench/10/runs/addendum/paced --label addendum-paced`,
window 11:16:26 – 11:26:45Z, the same ten inputs read back unmodified
(`cmp` clean against `bench/10/inputs.tsv`).

## The paced-engagement check: ROWS on every run, `bursts` > 1 on eight of ten

```
r03281b6b372f paced bursts=1  wait=0.00    per_burst=[14444]
r864ff6299f26 paced bursts=3  wait=22.52   per_burst=[14453, 14493, 14533]
r61562167cbaa paced bursts=2  wait=6.80    per_burst=[14448, 14488]
r07e8308c94c9 paced bursts=2  wait=4.07    per_burst=[14441, 14481]
r2363242760a6 paced bursts=13 wait=149.32  per_burst=[14450 … 14930]   (the 512-token reply cap)
r1edebfef93b1 paced bursts=2  wait=7.25    per_burst=[14447, 14487]
r974562e13a72 paced bursts=4  wait=30.30   per_burst=[14441, 14481, 14521, 14536]
r3c7afd7b9122 paced bursts=1  wait=0.00    per_burst=[14442]
rffb4c0ea288f paced bursts=3  wait=24.44   per_burst=[14455, 14495, 14535]
r74e030152e21 paced bursts=2  wait=11.46   per_burst=[14453, 14493]
```

The two one-burst runs are short replies (22 and 5 tokens) that finished inside
their first burst — correct behaviour, not a failure to engage.

`prompt_tokens_per_burst` is the field the addendum added, and it shows the
re-prefill shape directly instead of leaving it to be reconstructed from the
sum: **every burst pays a whole ~14.4 k prefix, growing by exactly the 40-token
burst each time**, because `cached_tokens` moves in 1,568-token blocks. The
13-burst reply cost **190,970 prompt tokens** for 512 completion tokens.

## The deadlock is gone, and the run that proves it is the same input

Input 3 (`6829-68769-0028`, 'He is supposed to sign all the cheques of the
concern.') is the utterance that hung run `rdd727ec05094` for 9m 25s in the
first run. Here it is `r61562167cbaa`: two bursts, 6.80 s of pacing wait, a
`FINAL` terminal 13.6 s after `PENDING`, 22.84 s of speech on the Pi with one
underrun. **No run in this arm's window is missing a terminal row**
(`ledger-audit.txt`, "any run in the window with no terminal row: NONE").

## Headline (eight clean turns; full table in `arm-summary.md`)

| span | n | p50 | p95 |
|---|---|---|---|
| eos → first TTS request | 8 | **1.856 s** | 2.351 |
| eos → first audio sent | 8 | **5.048 s** | 5.432 |
| first clause → first audio | 8 | **3.114 s** | 3.709 |
| total (eos → audio.end) | 8 | **20.91 s** | 54.62 |
| eos → final | 8 | 0.393 s | 0.393 |
| send → first delta (TTFT) | 8 | 0.254 s | 0.266 |
| Tier A tok/s while TTS runs | 8 | **3.51** (2.52–11.74 wall; 7.02–9.19 with `pacing_wait_s` subtracted) | |
| prompt tokens per turn | 8 | **28,936** (14,442–190,970) | |

Underruns **33** over the ten joined replies (0,5,1,2,15,1,3,2,2,2);
`behind` p50 **63.9 %**; 15,902 chunks and 475.16 s of Pi wall.

## What the numbers say about this arm

**It no longer hangs, and it no longer removes the underruns either.** The first
run's headline result — 0 underruns across three paced replies — does not
survive ten turns with the fix in: **33 underruns against the continuous arm's
7**, and 0.208 underruns per 100 chunks against continuous's 0.061, a 3.4×
worse rate on a length-normalised basis. The Pi's `max gap` column says why:
gaps of 3.1, 3.7, 4.9, 7.2, 8.5, 9.8, 11.0 s between chunks, which are the
pacing waits arriving at the speaker as silence. Where the first run's three
replies rode the 3000 ms high-water mark for their whole length, eight of these
ten end with `buffered_at_end = 0`.

The fix is part of the reason: `_await_buffer` now asks the speaker to flush the
clause it is holding after an idle poll interval, so text that used to sit in
the cutter (keeping the Pi busy, and deadlocking the engine) is spoken promptly
— and the Pi then runs dry while the next burst decodes. Pacing at a 6 s buffer
and a 40-token burst hands the speaker less than it can drink.

## Two endpointer splits, no human turns

Input 4 was cut into `r07e8308c94c9` 'Thinking of all this. I' and
`rceff30c619d5` 'Went to sleep.'; input 8 into `r3c7afd7b9122` 'Seeing that I am
so fine.' and `r04a1b007b855` 'I may as well go and visit the king.' Both are
phrases of the WAVs the harness streamed. **Nobody spoke to the robot**: every
`turns` row in the window is one of those phrases, and the ledger holds **37
`model_gateway` rows, all `tags.consumer='turn'`** — 37 requests for 12 runs
because a paced run makes one request per burst. Turns 4 and 8 are excluded
from the percentiles (`clean = n`).

## Nothing else was on the box

`box-before.txt` / `box-after.txt`: same five units, both robot sockets ESTAB,
`free -h` unmoved at 101 Gi, no ambient load process, and the same five GPU
clients as arm 1.

## The token in `pi-journal.txt` is masked

The brain restart made the robot reconnect, and **the Pi logs the voice token in
clear on its own reconnect line** (the known Pi-side defect recorded in the
results file). The value was replaced with `<masked>` in the saved excerpt by
`sed 's/token=[A-Za-z0-9_-]\{16,\}/token=<masked>/g'`, and a grep for an
unmasked token over the whole of `bench/10/runs/addendum/` returns nothing.
