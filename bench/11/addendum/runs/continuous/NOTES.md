# Addendum arm 1, `continuous` (`BRAIN_DECODE_PACING=off`): what the rows say

Window **14:15:43 – 14:20:55Z**, brain `MainPID=606925` (restarted 14:14:49Z,
`logs/01-restart-continuous.txt`), baselines `ledger` 561 / `runs` 317
(`box-before.txt`). This is the control arm: the addendum's code, the pacing
knob off, so nothing here runs the abort. Ten of ten utterances produced a run
and all ten reached `FINAL` (`ledger-audit.txt`, "every run in the window
reached a terminal").

**Two endpointer splits, and the same harness quirk Part F recorded.**
`r73cbc5cdaaa5` ("Why should I rust and be stupid?") and `r1aa2ea8dd17b`
("I may as well go and visit the king.") are marked
`*** NOT ONE OF THE TEN ***` by the audit. For utterance 2 the harness kept
the **second** half (`ra203b7bf050a`, "Sit in an action because I am a girl.")
and that row is anchored on `first_delta`, so it is the arm's one `**n**` and
is out of the eos-anchored percentiles. For utterance 8 it kept the **first**
half (`rcca5cd07f342`, "Seeing that I am so fine."), which is anchored on
`speech_end` and counts as clean while describing a fragment — its 3.608 s to
first audio is short for that reason, not because the box was fast.

**Item 3 fired on its own, on turn 2.** `ra203b7bf050a` arrived while
`r73cbc5cdaaa5` was still streaming and was queued. Its `runs.gate` reads

```
presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued
```

— the gates' own trace, with the marker as one more token of the same grammar,
where Part F's three queued turns read the bare string `queued`. The `gate`
ledger row for the same turn carries the trace without the marker, which is
what `arm_summary.py` prints beside it: the two agree except for the token the
promotion adds. The same fix is checked deliberately, on a provoked queue, in
`probe-item3-*.txt` (below).

**Item 2 did not arise by itself, and had to be provoked.** The VAD did not
split utterance 4 this time: it arrived whole as "Thinking of all this, I went
to sleep." (`r3970e3a1d2e1`), which is a different input from Part F's
fragment "Went to sleep." and produced a spoken reply (47 chars, 150 chunks on
the Pi). No turn of the ten wrote `SAY: STAY_SILENT`. See `probe-item2.txt`
for the three probes that submitted Part F's exact text on the robot's own
session.

**The probes, run inside this arm's window** (`bench/11/addendum/probes.sh`,
14:20:58 – 14:22:20Z, after the ten and before the samplers were stopped):

| probe | run | state | reply | the Pi |
|---|---|---|---|---|
| item 2, try 1 | `r5c4ffd8c58d6` | FINAL | 442 chars of prose | spoke it: 510 chars, 1,668 chunks |
| item 2, try 2 | `ra4d116493719` | FINAL | `[EMOTION:sleepy]` | `ws-speak` row with **0** chunks, 0 chars |
| item 2, try 3 | `r80f47fc21800` | **SILENT**, `structural-silence` | `''` (0 chars, 9 completion tokens) | **one journal line, `state=final text=''`** — no delta, no `stream begin`, no `ws-speak summary`, no PCM |
| item 3, first | `r7aaefc25426d` | FINAL | — | not on this session |
| item 3, second | `rddbc74d83c80` | FINAL | — | not on this session |

Try 3 is item 2 on the robot: the model wrote the cue, `classify_head` held
the head, the run ended `SILENT` and **the Pi produced no audio at all**.
Part F's `re94a637bd4ae` is the before: `FINAL`, `first_audio`, 2.32 s of PCM.
Tries 1 and 2 are the honest context — the model does not write the cue on
every sample of that input, and the same input got prose once and a bare
emotion tag once.

`rddbc74d83c80` is item 3 on a provoked queue, on session `addendum-probe`
which the Pi is not on: submitted 2 s after `r7aaefc25426d`, promoted at
14:21:21.336Z, `runs.gate` =
`presence:daemon-stale rest:awake floor:solo admission:queued` from its
`PENDING` row onward.

**One turn is 6 tokens over the tail budget.** `r0b2e108342aa` is 506 uncached
against the 500-token bound, on a turn whose recall block was the arm's
largest (595 chars). Part F's arm 2 had one at 505 and made the same note:
`uncached` is the whole uncached prompt, tail *plus* the chat template's
framing, so it is an upper bound on the tail rather than the tail. Recorded,
not rounded away.

**The floor classifier is still ~0.82 s.** `tier=b consumer=(none)
total_ms=812–840, prompt 275–286, completion 15`, one per turn whose room read
as occupied, inside the 1.0 s deadline every time.

**Underruns: 11 over the 10 joined turns, 6,354 chunks, 0.173 per 100 chunks.**
