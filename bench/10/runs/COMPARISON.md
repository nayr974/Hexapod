# Task 10 Part D: continuous decode against paced decode

Both arms on `gx10-1`, 2026-09-06, on the same ten inputs
(`bench/10/inputs.tsv`, read back byte for byte; the copies in each run
directory are `cmp`-identical to it), the same command, the same robot
(`rrrobot-0.2.562`, `TTS_DRIVEN_BY_GATEWAY=true`, both sockets up), the same
four engines and nothing else on the box.

| | arm 1 | arm 2 |
|---|---|---|
| directory | `bench/10/runs/c3-continuous/` | `bench/10/runs/d-paced/` |
| `BRAIN_DECODE_PACING` | absent = `off` | `paced` |
| brain | started 09:47:59Z, `MainPID=216503` | restarted 10:01:38Z, `MainPID=255892` |
| window | 09:52:31 – 09:58:19Z | 10:01:58 – 10:13:37Z |
| turns asked for | 10 | 10 |
| **turns delivered** | **10** | **2 of 10, then the arm was stopped** |

```
uv run python bench/10/mic_feed.py --drive-speak 0 --out bench/10/runs/<arm> \
    --label <arm> --turn-timeout 420 --driven-grace 240
```

(the two raised defaults, and why, are in `c3-continuous/NOTES.md`; they are the
same on both arms and they bound only the harness's own waiting.)

## The result, in one sentence

**Continuous wins, because paced does not finish turns: paced removed every
underrun — 0 across all three of its replies against 12 across the continuous
arm's ten — and reached first audio slightly earlier on the one turn where both
modes are comparable (4.56 s against a 5.46 s p50), but on turn 3 of ten it
deadlocked the run for good, silenced the robot mid-sentence and blocked every
turn behind it, so `paced` does not become the 6.1 rule and the knob is left
`off`.**

## Why paced could not be measured to ten

`bench/10/runs/d-paced/BLOCK.md` has it verbatim. In short: `_await_buffer`
releases the next burst when emitted-minus-spoken falls under
`BRAIN_PACING_BUFFER_S x BRAIN_PACING_CHARS_PER_S` = **90 characters**, but
`ClauseCutter` (`gateway_voice/tts.py`) will hold text that carries no sentence
mark up to **`LATER_CUT_MAX_CHARS = 200`** characters before it forces a cut.
Text inside the cutter is emitted and not spoken. Whenever a burst ends with 91
to 200 held characters and no sentence mark, the engine waits for the cutter and
the cutter waits for the engine. `run rdd727ec05094` sat `STREAMING` for 9m 25s
with no burst, no clause, no error and no `stall-timeout` (the paced wait re-arms
the 120 s watchdog on every nap, by design), until the arm was stopped. The
release threshold is below the guaranteed-flush ceiling; that inequality is the
defect. `brain/` was not edited.

## The brief's metrics, per mode

`p50` is nearest rank. Continuous is over the **nine clean turns** (utterance 8
was split into two turns by the endpointer and its rows cannot be anchored — see
`c3-continuous/NOTES.md`); all ten give the same two headline p50s. Paced is over
the **three** replies it produced, one of which (`r53ddf690b874`) is the only one
with a clean `speech_end`-anchored mic row, so it is the only per-turn
first-audio number paced can offer.

| metric | continuous | paced | source |
|---|---|---|---|
| eos → first TTS request, p50 | **1.858 s** (p95 2.921) | 0.981 s (n=1) | `measure.md` |
| eos → first audio sent, p50 | **5.463 s** (p95 6.619) | 4.559 s (n=1) | `measure.md` |
| **underruns, total** | **12** over 10 replies | **0** over 3 replies | Pi `ws-speak summary` |
| underruns, per reply | 2, 1, 6, 0, 1, 0, 1, 0, 0, 1 | 0, 0, 0 | Pi `ws-speak summary` |
| `behind`, as % of the Pi's reply wall | p50 **52.9 %** (17.0–72.3) | 46.3 % (t1) / 87.8 % (t2a) / 24.7 % (t2b) | Pi `ws-speak summary` |
| total turn time (eos → audio.end), p50 | **14.52 s** (max 42.89) | 10.59 s (n=1) | `eos>audio` + `audio` |
| Tier A tok/s while TTS runs, p50 | **6.92** (range 6.05–11.44) | **1.89–8.34 wall**, 5.22–7.70 excluding the pacing waits | `arm-table.txt` |
| bursts per turn | n/a (no `decode_pacing` row) | **1, 2, 4** | `decode_pacing` ledger row |
| `pacing_wait_s` per turn | n/a | **0.00, 6.73, 44.42 s** | `decode_pacing` ledger row |
| prompt tokens charged per reply | 14,441–14,456 | 14,444 / 28,928 / **58,020** | `runs` terminal row |

### Per turn, continuous (arm 1, all ten)

| # | input | s | transcript (STT) | run | eos→final | →submit | TTFT | →first TTS req | →first audio | →audio.end | audio | PCM s | Pi wall | under | behind ms | tok | decode s | tok/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 5639-40744-0009 | 2.375 | Mother dear father, do you hear me? | `rcdf3da591530` | 0.393 | 0.000 | 0.265 | 1.768 | 5.463 | 34.57 | 29.108 | 28.36 | 39.98 | 2 | 27105 | 102 | 15.793 | 6.46 |
| 2 | 4970-29095-0034 | 5.810 | Why should I rust and be stupid and sit in an action because I am a girl? | `r337c32bf6bb7` | 0.393 | 0.000 | 0.260 | 0.978 | 1.765 | 2.51 | 0.749 | 1.64 | 2.93 | 1 | 667 | 5 | 0.437 | 11.44 |
| 3 | 6829-68769-0028 | 3.290 | He is supposed to sign all the checks of the concern. | `r68261f2174bf` | 0.393 | 0.000 | 0.260 | 1.858 | 5.536 | 42.89 | 37.358 | 34.56 | 48.69 | 6 | 35195 | 135 | 21.598 | 6.25 |
| 4 | 8455-210777-0029 | 3.085 | Thinking of all this, I went to sleep. | `r3db36b5cebb7` | 0.393 | 0.000 | 0.269 | 1.964 | 5.648 | 14.52 | 8.871 | 11.20 | 15.67 | 0 | 8282 | 43 | 5.222 | 8.23 |
| 5 | 1580-141083-0008 | 4.305 | The proof was in three long slips. I had left them all together. | `rd3f8a2da003b` | 0.364 | 0.000 | 0.264 | 2.921 | 6.619 | 22.88 | 16.266 | 18.32 | 25.82 | 1 | 15381 | 74 | 10.694 | 6.92 |
| 6 | 121-127105-0032 | 3.170 | Yes, but that's just the beauty of her passion. | `r1185b7a6d0b1` | 0.393 | 0.000 | 0.268 | 2.561 | 4.228 | 9.47 | 5.240 | 7.20 | 10.79 | 0 | 4889 | 29 | 2.896 | 10.01 |
| 7 | 8455-210777-0054 | 2.520 | The letter ran as follows. | `rddae7f9d0202` | 0.398 | 0.000 | 0.260 | 1.166 | 1.960 | 3.42 | 1.460 | 2.52 | 3.87 | 1 | 1358 | 7 | 0.626 | 11.18 |
| 8 | 7021-85628-0005 | 5.015 | *(split; see below)* I may as well go and visit the king. | `r4f5cf208b192` | — | — | — | *−1.274* | *1.799* | *57.37* | 55.566 | 32.00 | 87.13 | 0 | 16383 | 97 | 16.038 | 6.05 |
| 9 | 4446-2273-0001 | 4.660 | They asked him to come to see them in Chelsea, and they spoke very tenderly of Hilda. | `r2b377db23849` | 0.372 | 0.000 | 0.259 | 1.843 | 5.441 | 14.46 | 9.024 | 12.16 | 36.69 | 0 | 6226 | 39 | 4.500 | 8.67 |
| 10 | 1089-134686-0037 | 5.210 | In the silence their dark fire kindled the dusk into a tawny glow. | `r9e94a53f10f5` | 0.396 | 0.000 | 0.265 | 2.459 | 6.160 | 31.74 | 25.579 | 26.48 | 35.85 | 1 | 20298 | 92 | 13.522 | 6.80 |

Seconds unless the column says otherwise. `→audio.end` is total turn time, end of
speech to the last PCM the gateway sent. `tok/s` is `completion_tokens` over
`total_ms − ttft_ms`, i.e. first delta to last delta — on the driven topology
that whole stretch is the TTS engine synthesising the same reply. Turn 8's
italicised numbers are anchor artefacts, not measurements: the endpointer split
input 8 into `r523c769fb362` ('Seeing that I am so fine.') and `r4f5cf208b192`
('I may as well go and visit the king.'), the second's mic row therefore has no
`speech_end`, and two driven rows in the window carry that run id. It is excluded
from the p50s. **No human spoke to the robot in either window** — every
transcript in both arms is a phrase from the WAV that was streamed, and the
ledger holds one `model_gateway` row per turn, all `tags.consumer='turn'`.

### Per turn, paced (arm 2, what there is)

| # | input | s | transcript (STT) | run | bursts | `pacing_wait_s` | →first TTS req | →first audio | →audio.end | PCM s | Pi wall | under | behind ms | tok | decode s | tok/s wall | tok/s ex-wait | prompt tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 5639-40744-0009 | 2.375 | Mother dear father, do you hear me? | `r53ddf690b874` | **1** | 0.00 | 0.981 | 4.559 | 10.59 | 8.20 | 12.09 | **0** | 5600 | 30 | 3.596 | 8.34 | — | 14444 |
| 2a | 4970-29095-0034 | 5.810 | *(split)* Why should I rust? And be stupid. | `r7494ed22b522` | **2** | 6.73 | — | — | — | 53.16 | 128.44 | **0** | 112811 | 46 | 12.702 | 3.62 | 7.70 | **28928** |
| 2b | " | " | *(split)* Sit in an action because I am a girl. | `r6e7fe784f159` | **4** | 44.42 | *−12.249* | *−8.537* | — | 39.80 | 102.04 | **0** | 25246 | 132 | 69.691 | 1.89 | 5.22 | **58020** |
| 3 | 6829-68769-0028 | 3.290 | He is supposed to sign all the cheques of the concern. | `rdd727ec05094` | — | — | **never** | **never** | **never** | — | *(no summary)* | — | — | — | — | — | — |
| 4–10 | — | — | *(blocked behind turn 3; turn 4's transcript was produced at 10:11:24Z and never submitted)* | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |

Input 2 split in both arms, differently, which is why 2a/2b cannot be lined up
against arm 1's turn 2; and the same driven-row run-id mis-attribution that spoils
arm 1's turn 8 spoils 2b here, hence the italics.

## What the numbers say, beyond the sentence

**Paced does fix the underruns, and the mechanism is visible.** Zero underruns on
all three replies, against 12 on ten continuous replies (six of them on one
37 s reply). The Pi's `buffered_at_end` tells the same story from the other side:
48,128 and 48,256 samples still queued when the paced replies ended — the speaker
buffer riding its 3000 ms high-water mark for the whole reply — against 0 on
eight of the ten continuous replies. Task 09's complaint ("some skipping while
the robot speaks") is a decode-contention problem and pacing the decode is the
right shape of answer.

**It costs Tier A throughput and a great deal of prefill.** Wall decode rate
falls from a 6.9 tok/s p50 to 1.89–8.34 tok/s, most of which is the deliberate
wait (5.22–7.70 tok/s with `pacing_wait_s` subtracted, i.e. the decode itself is
no slower and is arguably faster for having the TTS engine idle beside it). The
real recurring cost is the re-prefill the Part D implementation already priced:
**58,020 prompt tokens for a four-burst 132-token reply** against 14,452 for a
92-token continuous one — four whole prefixes, because `cached_tokens` moves in
1,568-token blocks and everything past the last block boundary is re-prefilled
every burst.

**And it costs `behind`, not just first audio.** `behind` is *worse* under
pacing on the long replies (112.8 s over a 128 s reply, 87.8 % of the wall; the
worst continuous reply was 72.3 %), which is exactly what pacing is: the audio
is deliberately made to arrive later. It buys the underruns by keeping the Pi's
buffer full, not by making the pipeline faster.

**First audio is not the trade-off the brief expected.** On the one comparable
turn paced was *earlier*, not later (4.56 s against the continuous arm's 5.46 s
p50 and 5.46 s on the same input), because the first burst is 40 tokens and
reaches a sentence boundary sooner than a 512-token stream does. One turn is not
a distribution, but it is enough to say the first-audio cost is not the reason
paced loses.

**What loses it is that it does not finish.** One deadlock in ten turns, with no
timeout, no error, no recovery, a robot silent mid-sentence and every later turn
blocked, is disqualifying regardless of the underrun win.

## The follow-up this leaves

The bug is a one-line inequality, not a design fault, and the underrun result is
good enough to be worth returning to: make the paced release threshold larger
than the cutter's forced-cut ceiling (`BRAIN_PACING_BUFFER_S x
BRAIN_PACING_CHARS_PER_S` > `LATER_CUT_MAX_CHARS`, i.e. > 13.4 s at the current
15 chars/s), or — better, since a 13.4 s buffer barely paces — have
`_await_buffer` treat text held inside the cutter as spoken, or give the wait a
bound after which it decodes anyway. Then re-run these ten. Not done here: this
task's rule is no edits under `brain/`.

---

## Corrections, review pass 2026-09-06

Three numbers in this file were wrong against its own raw and are fixed above;
`docs/results/10-turn-latency-and-hardening.md` carried the same three and is
fixed there too.

1. paced wall tok/s **1.89–3.62 -> 1.89–8.34**. The prose dropped the first
   reply's 8.34; this file's own metrics table already said 1.89–8.34
   (`d-paced/arm-table.txt` rows 3-5: 8.34, 3.62, 1.89).
2. continuous replies ending with `buffered_at_end == 0`: **seven -> eight**.
   The ten table replies read 0,0,0,0,0,0,0,160,160,0 in
   `c3-continuous/pi-journal.txt`.
3. continuous prompt tokens per reply **14,440–14,456 -> 14,441–14,456**; the
   raw minimum is 14,441 (`rddae7f9d0202`).

None of the three changes the arm decision: paced still removes every underrun
and still does not finish.
