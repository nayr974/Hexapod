# Task 10 Part D, addendum rerun: three decode modes, ten turns each

All three arms on `gx10-1`, 2026-09-06, on the same ten inputs
(`bench/10/inputs.tsv`, read back byte for byte; each arm's copy is
`cmp`-identical to it), the same command, the same robot
(`rrrobot-0.2.562`, `TTS_DRIVEN_BY_GATEWAY=true`, both sockets up), the same
four engines, nothing else on the box, and the same brain build — the one
restarted at 11:03:25Z with the addendum fixes (the flush hook, the driven
row's run id, the third knob value). Arms 2 and 3 are a knob edit plus a
restart on that same build; arm 1 needed neither.

```
uv run python bench/10/mic_feed.py --drive-speak 0 --out bench/10/runs/addendum/<arm> \
    --label addendum-<arm> --turn-timeout 420 --driven-grace 240
uv run python bench/10/pi_summary.py --chain <arm>/chain.json --ssh pollen@10.0.0.43 \
    --journal-out <arm>/pi-journal.txt --out <arm>/measure.md --label addendum-<arm>
python3 bench/10/runs/arm_table.py     <arm>/store-snapshot.sqlite <arm>/run_ids.txt
python3 bench/10/runs/addendum/arm_summary.py bench/10/runs/addendum/<arm>
python3 bench/10/runs/addendum/ledger_audit.py <arm>/store-snapshot.sqlite <arm>/run_ids.txt …
```

| | arm 1 | arm 2 | arm 3 |
|---|---|---|---|
| directory | `continuous/` | `paced/` | `paced_first_clause/` |
| `BRAIN_DECODE_PACING` | `off` | `paced` | `paced_first_clause` |
| brain | 11:03:25Z, `MainPID=313190` (no restart) | 11:15:59Z, `MainPID=316748` | 11:27:55Z, `MainPID=320095` |
| window | 11:07:32 – 11:14:09Z | 11:16:26 – 11:26:45Z | 11:28:05 – 11:37:18Z |
| **turns delivered of ten** | **10** | **10** | **10** (one of them `SILENT`) |

## One sentence per arm

**`continuous` (`off`).** It leaves the underruns where they were and where
they are lowest — 7 over ten replies, 0.061 per 100 chunks — reaches first audio
in a 5.648 s p50, finishes a turn in a 19.84 s p50, and pays the smallest
prompt-token bill of the three, one ~14.4 k prefix per turn (144,481 over the
arm).

**`paced`.** It no longer deadlocks — all ten turns finished, input 3's run
included, which is the one that hung for good in the first run — but it no
longer removes the underruns either: **33** over ten replies, 0.208 per 100
chunks, 3.4× the continuous rate, with 3–11 s gaps at the speaker where the
pacing waits land; it buys a slightly earlier first audio (5.048 s p50) and a
slightly later finish (20.91 s p50) for **3.3× the prompt tokens** (480,537 over
the arm, up to 190,970 on one 13-burst reply).

**`paced_first_clause`.** It cuts first audio hard and consistently — **3.656 s
p50** against continuous's 5.648 s, in a band of 3.536–3.722 s across the clean
turns, because the opening burst is a fixed 24 tokens and the decoder then
stands still while the first clause is synthesised (first clause → first audio
2.119 s against 3.688 s) — finishes every turn at a 19.32 s p50, and pays for it
with **12 underruns over nine replies** (0.209 per 100 chunks, the same rate as
`paced` and 3.4× continuous) and **2.0× the prompt tokens** (289,228 over the
arm, two ~14.4 k prefixes on a typical turn).

## The brief's metrics, side by side

p50 over each arm's *clean* turns (a turn the endpointer split leaves its second
half with no `speech_end` anchor, so its eos-anchored numbers are artefacts;
`arm-summary.md` per arm carries both the clean p50 and the all-turns p50, and
they agree closely).

| metric | `continuous` | `paced` | `paced_first_clause` |
|---|---|---|---|
| **turns that finished, of ten** | **10** | **10** | **10** (9 `FINAL` + 1 `SILENT`) |
| clean turns behind the p50 | 9 | 8 | 6 |
| eos → first TTS request, p50 | 2.231 s | **1.856 s** | 1.949 s |
| eos → first audio sent, p50 | 5.648 s | 5.048 s | **3.656 s** |
| first clause → first audio, p50 | 3.688 s | 3.114 s | **2.119 s** |
| total (eos → audio.end), p50 | 19.84 s | 20.91 s | **19.32 s** |
| **underruns, total** | **7** / 10 replies | 33 / 10 replies | 12 / 9 replies |
| underruns, per reply | 0,1,1,1,0,1,0,0,1,2 | 0,5,1,2,15,1,3,2,2,2 | 2,0,3,2,0,1,3,0,1 |
| underruns per 100 chunks | **0.061** | 0.208 | 0.209 |
| `behind` as % of the Pi's reply wall, p50 | **49.1 %** | 63.9 % | 68.4 % |
| Tier A tok/s while TTS runs, p50 | **7.25** | 3.51 wall (7.02–9.19 ex-wait) | 6.16 wall (6.09–8.53 ex-wait) |
| bursts per turn | n/a (no row) | 1,3,2,2,**13**,2,4,1,3,2 | 2,2,3,2,2,2,1,2,2,2 |
| `pacing_wait_s` per turn, p50 | n/a | 11.46 s | 0.75 s |
| **prompt tokens per turn, p50** | **14,448** | 28,936 | 28,918 |
| prompt tokens per turn, max | 14,455 | **190,970** | 43,432 |
| prompt tokens over the arm | **144,481** | 480,537 | 289,228 |
| prompt tokens per burst | n/a | one ~14.4 k prefix per burst, +40 each | one ~14.4 k prefix per burst, +24 then +40 |
| eos → final, p50 | 0.393 s | 0.393 s | 0.392 s |
| send → first delta (TTFT), p50 | 0.254 s | 0.254 s | 0.249 s |

Per-turn tables, with the run ids, are in each arm's `arm-summary.md`; the raw
is `measure.md` (the chain and the Pi's `ws-speak summary`), `arm-table.txt`
(the `runs` row and the `decode_pacing` row) and `ledger-audit.txt`.

## The prediction, and the verdict on it

The planning session predicted **~2.2 s to first audio** for the first-clause
arm: 0.4 s VAD + 0.25 s TTFT + ~1 s for a ten-token clause + 0.56 s of idle
synthesis.

**The prediction is not met: 3.656 s p50, 1.46 s over.** The front half of the
decomposition held — end of speech to the first TTS request came in at 1.949 s
against ~1.65 s predicted, with `eos → final` 0.392 s and TTFT 0.249 s exactly
where they were expected. The error is entirely in the last term: **first clause
→ first audio measured 2.119 s, not 0.56 s**, on a decoder that really was
standing still (burst 2 does not start until 0.17–0.19 s after the audio has
gone). Stopping the decoder does help the TTS — the continuous arm's same span
is 3.688 s — but the first clause still costs `tts-qwen3-vc` about two seconds,
and no amount of decode pacing will remove that. **A sub-2.5 s first audio on
this box needs a faster first clause out of the TTS engine, not a different
decode schedule.**

The prediction was right about the *direction* and about which arm would win on
first audio: `paced_first_clause` is 1.99 s p50 earlier to first audio than
continuous, and its spread is four times tighter.

## The knob's final position

**`BRAIN_DECODE_PACING=off`**, by the brief's own rule: the winner is the mode
that *removes the underruns without costing first audio and finishes every
turn*, and **neither paced mode removes the underruns**. All three now finish
every turn — the deadlock fix is real and is the addendum's main result — but
both paced modes roughly triple the underrun rate (0.208 and 0.209 per 100
chunks against 0.061), make `behind` worse, and cost 2–3.3× the prompt tokens.
`off` is the only arm that clears the first clause of the rule, so it wins even
though `paced_first_clause` beats it decisively on first audio.

Set and loaded by the restart at 11:39:18Z — `/health` 200 at +1 s, both robot
sockets ESTAB at +2 s, `MainPID=323227`, `NRestarts=0`, and no
`decode_pacing=` line in the brain's log, which is how the process says `off`
(`restart-final-off.txt`).

## The finding this rerun changes

The first run concluded "paced removes every underrun but does not finish".
With the deadlock fixed and ten turns measured instead of three, **the underrun
win does not survive**: three paced replies that happened to ride the Pi's
3000 ms high-water mark were not a distribution. The flush hook is part of the
reason — text that used to sit undelivered in `ClauseCutter` (which is what
deadlocked the engine, and incidentally kept the speaker busy) is now released
promptly, so the Pi drains it and then waits on the next burst. Pacing at a 6 s
buffer and a 40-token burst hands the speaker less than it can drink, and the
Pi's `max gap` column shows the waits arriving as 3–11 s of silence.

## What is worth returning to

1. **The first-clause win is real and is the cheapest of the three arms' effects
   to keep.** Two seconds off first audio, a four-times tighter spread, and it
   costs one extra prefill on a typical turn. If the underrun cost can be paid
   another way — a larger `BRAIN_PACING_BUFFER_S` from burst 2 on, or reverting
   to continuous after the first clause rather than staying paced — the mode
   becomes a candidate on its own.
2. **The underrun cost is a buffer-sizing question, not a mode question.** Both
   paced modes lose on the same number, and the Pi's own gaps say it is the wait
   length, not the pacing idea.
3. **First clause → first audio is now the largest single term in the latency
   budget** at 2.1 s even with an idle decoder. That is a TTS measurement to
   take next, not a brain one.
4. The 13-burst, 190,970-prompt-token reply in the `paced` arm (`r2363242760a6`,
   the 512-token reply cap) is what an unbounded paced reply costs; a burst
   count cap would bound it.
