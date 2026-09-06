# Addendum arm 1 — `continuous` (`BRAIN_DECODE_PACING=off`)

The rerun of Part C.3's arm, so that all three addendum arms share one box
state: the same brain process, the same engines, the same robot, the same ten
inputs, back to back within 32 minutes.

## The knob, and the brain it ran on

`BRAIN_DECODE_PACING=off` was already the value in `~/.config/hexapod/brain.env`
when this arm started (`box-before.txt`), set by the addendum restart at
11:03:25Z that loaded the flush hook, the run-id fix and the third knob value
(`bench/10/logs/brain-restart-addendum.txt`). **No restart was made for this
arm** — the brain running it is `MainPID=313190`, `NRestarts=0`,
`ActiveEnterTimestamp=2026-09-06 11:03:25 UTC`, unchanged in `box-after.txt`.

## The command

```
uv run python bench/10/mic_feed.py --drive-speak 0 \
    --out bench/10/runs/addendum/continuous --label addendum-continuous \
    --turn-timeout 420 --driven-grace 240
uv run python bench/10/pi_summary.py --chain bench/10/runs/addendum/continuous/chain.json \
    --ssh pollen@10.0.0.43 --journal-out bench/10/runs/addendum/continuous/pi-journal.txt \
    --out bench/10/runs/addendum/continuous/measure.md --label addendum-continuous
python3 bench/10/runs/arm_table.py     .../store-snapshot.sqlite .../run_ids.txt  > arm-table.txt
python3 bench/10/runs/addendum/arm_summary.py bench/10/runs/addendum/continuous   > arm-summary.md
python3 bench/10/runs/addendum/ledger_audit.py .../store-snapshot.sqlite .../run_ids.txt \
    --ledger-baseline 110 --runs-baseline 121 --since 2026-09-06T11:07            > ledger-audit.txt
```

The two raised harness defaults (`--turn-timeout 420`, `--driven-grace 240`) and
the reason for them are in `../../c3-continuous/NOTES.md`; they are identical on
all three addendum arms and they bound only how long the harness waits.

Window 11:07:32 – 11:14:09Z. Ten inputs read back from `bench/10/inputs.tsv`
unmodified (`cmp` against the copy in this directory is clean).

## What the run produced

**10 of 10 turns finished** — ten `FINAL` terminal `runs` rows, `drive_row=y
driven_row=y` on every line of `mic_feed.stdout.txt`, and no run in the window
without a terminal (`ledger-audit.txt`).

`--drive-speak 0` did its job: every `drive` row has `pcm_s=0.0` and
`measure.md` reports "10 spoken by the Pi's driven socket, 0 by the gateway's
own drive socket". The reply was synthesised once.

## The paced-engagement check: NO ROWS, as this arm requires

The README's query returns **no `decode_pacing` rows at all** over the window
(`ledger-audit.txt`), which is what says "continuous" from the store rather
than only from the env file.

## Headline (six/nine clean turns; all ten in the `p50 (all)` column)

Full table in `arm-summary.md`.

| span | n | p50 | p95 |
|---|---|---|---|
| eos → first TTS request | 9 | **2.231 s** | 5.187 |
| eos → first audio sent | 9 | **5.648 s** | 12.190 |
| first clause → first audio | 9 | **3.688 s** | 7.003 |
| total (eos → audio.end) | 9 | **19.84 s** | 69.03 |
| eos → final | 9 | 0.393 s | 0.406 |
| send → first delta (TTFT) | 9 | 0.254 s | 0.529 |
| Tier A tok/s while TTS runs | 9 | 6.16–10.45, **p50 7.25** | |
| prompt tokens per turn | 9 | **14,448** (14,441–14,455) | |

Underruns **7** over the ten joined replies (0,1,1,1,0,1,0,0,1,2);
`behind` p50 **49.1 %** of the Pi's own reply wall; 11,394 chunks and 410.03 s
of Pi wall over the arm.

## The one anomaly: utterance 8 split into two turns, again

Input 8 (`7021-85628-0005`) was cut by the endpointer in the same place as in
the first run: `r14abb0134972` 'Seeing that I am so fine.' at 11:12:20.474Z and
`rf2e619b52316` 'I may as well go and visit the king.' at 11:12:27.431Z.

**This is not a human turn.** Both halves are phrases of the WAV the harness
streamed, they arrive 7 s apart inside that utterance's window, every other run
in the window is one of the ten, and the ledger holds **11 `model_gateway` rows,
all `tags.consumer='turn'`** — eleven turns for eleven runs, no ambient
traffic. Nobody spoke to the robot.

The harness recorded the second half as utterance 8, so that row's mic anchor is
`first_delta` rather than `speech_end` and its eos-anchored numbers are anchor
artefacts. **Turn 8 is excluded from the percentiles** (`clean = n` in
`arm-summary.md`) and kept in the per-turn table.

## Nothing else was on the box

`box-before.txt` / `box-after.txt`: the same five units active before and after,
both robot sockets ESTAB on the same ports and the same peer, `free -h` unmoved
(101 Gi used), no `loadgen` / `gpu_sample` / `stream_feed` / `tts_feed`
process, and `nvidia-smi --query-compute-apps` showing only Tier A
(55,853 MiB), Tier B (20,356 MiB), NeMo-Speech (1,114 MiB), the TTS container
(5,949 MiB) and the desktop's remote-desktop daemon.

## What is in this directory

`mic_feed.stdout.txt`, `feed.jsonl`, `run_ids.txt`, `summary.json`,
`inputs.tsv` (`cmp`-identical to `bench/10/inputs.tsv`),
`store-snapshot.sqlite` (a read-only copy of the live store),
`chain.json` / `chain.txt`, `measure.md`, `arm-table.txt`, `arm-summary.md`,
`ledger-audit.txt`, `pi-journal.txt`, `box-before.txt`, `box-after.txt`.

`pi-journal.txt` for this arm carries **no** token: there was no brain restart
in its window, so the robot did not reconnect and the Pi did not write its
reconnect line. (The Pi logs the voice token in clear on that line — see the
other two arms' notes and the Pi-side follow-up in the results file.)
