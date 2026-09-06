# Arm 1 — Part C.3, continuous decode

`BRAIN_DECODE_PACING` is **absent** from `~/.config/hexapod/brain.env`, which
`pacing.py` reads as `off` (the default; "any other value reads as `off`"). No
restart was needed or made for this arm: the brain running it is the one started
at 09:47:59Z with the pre-measurement fixes (`bench/10/logs/brain-restart-premeasure.txt`),
`MainPID=216503`, `NRestarts=0`, unchanged in `box-after.txt`.

## The command

```
uv run python bench/10/mic_feed.py --drive-speak 0 \
    --out bench/10/runs/c3-continuous --label c3-continuous \
    --turn-timeout 420 --driven-grace 240
uv run python bench/10/pi_summary.py --chain bench/10/runs/c3-continuous/chain.json \
    --ssh pollen@10.0.0.43 --journal-out bench/10/runs/c3-continuous/pi-journal.txt \
    --out bench/10/runs/c3-continuous/measure.md --label c3-continuous
python3 bench/10/runs/arm_table.py bench/10/runs/c3-continuous/store-snapshot.sqlite \
    bench/10/runs/c3-continuous/run_ids.txt          # -> arm-table.txt
```

Ten inputs from `bench/10/inputs.tsv`, read back unmodified (`inputs.tsv` in this
directory is the copy the harness made; `cmp` against the source is clean).
8 s gaps (`--gap` default), 1.0 s tail silence, one long-lived
`?drive=1&speak=0` socket, 09:52:31–09:58:19Z.

### The two defaults that were raised, and why

`--turn-timeout 420` (from 180) and `--driven-grace 240` (from 10). Both bound
only how long the **harness waits** before it moves on; neither touches the
brain, the gateway or the Pi, and both are set identically on the paced arm so
the two are comparable.

The reason is the shape of the deployed path. `mic_feed.py` treats the **drive**
row as "the turn is over" — it is written when the *run terminates*, i.e. when
decode ends — and then waits `--driven-grace` for the **Pi's** row, which is
written at `audio_end`, i.e. when the last PCM of the reply has been sent. On
this topology the gap between the two is the whole tail of the reply: Part C.2's
one turn had the run terminal at ~64 s from end of speech and the last audio at
~141 s, a 77 s gap (`bench/10/partC/02-deploy-driven.txt` §12). At the default
10 s grace every reply longer than about ten seconds would have lost its driven
row, and the driven row is where `first_audio` lives — the headline number. The
same 10 s grace plus an 8 s gap would also have started utterance *n+1* while the
robot was still speaking reply *n*, which would have put two decodes and two
syntheses on the box at once and made the underrun counts — Part D's outcome
variable — a measurement of overlap rather than of the decode mode. Both arms
therefore run one turn at a time, end to end.

## What the run produced

10/10 utterances produced a run, and every one of the ten has **both** rows
(`drive_row=y driven_row=y` on every line of `mic_feed.stdout.txt`).

`speak=0` did what it says: every `drive` row in `ledger-audit.txt` has
`pcm_s=0.0`, and `measure.md` reports "10 spoken by the Pi's driven socket, 0 by
the gateway's own drive socket" with **no** "gateway socket's own duplicate
speech" section — that section only renders when a drive row carries audio marks.
The reply was synthesised once.

## The paced-engagement check: NO ROWS, as this arm requires

```sql
select json_extract(json,'$.run_id'), json_extract(json,'$.mode'),
       json_extract(json,'$.bursts')
  from ledger
 where source='gateway' and json_extract(json,'$.event')='decode_pacing'
 order by id desc limit 10;
```

returns **no rows** over the whole snapshot (`ledger-audit.txt`). Continuous
confirmed from the store, not only from the env file.

## Nothing else was on the box

`box-before.txt` / `box-after.txt`: the five units active before and after, both
robot sockets ESTAB on the same ports and the same peer, `free -h` unmoved
(100 Gi used), no `loadgen` / `gpu_sample` / `stream_feed` / `tts_feed` process,
and `nvidia-smi --query-compute-apps` during the run showing only Tier A
(55,853 MiB), Tier B (20,356 MiB), NeMo-Speech (1,114 MiB), the TTS container
(5,949 MiB) and the desktop's remote-desktop daemon.

The ledger over the window (`id > 50`) holds **11** `model_gateway` rows, every
one `tags.consumer = 'turn'` — no ambient, no scene, no floor — and 22
`turn_marks` rows. Eleven turns, not ten, for the reason below.

## The one anomaly: utterance 8 was split into two turns by the endpointer

Input 8 is `7021-85628-0005`, reference
`SEEING THAT I AM SO FINE I MAY AS WELL GO AND VISIT THE KING` (5.015 s). The
gateway's endpointer cut it in the middle:

```
09:56:10.481Z  r523c769fb362  user  'Seeing that I am so fine.'
09:56:13.652Z  r4f5cf208b192  user  'I may as well go and visit the king.'
```

**This is not a human turn.** Nobody spoke to the robot during this run: both
transcripts are halves of the WAV the harness streamed, they arrive 3.2 s apart
inside that utterance's window, and every other run id in the window is one of
the ten. The room was quiet for all ten (see also the counts above: 11
`model_gateway` rows for 11 turns, all `consumer='turn'`).

The harness recorded the **second** half as utterance 8's run
(`r4f5cf208b192`), and the consequences for that one row are:

* its `drive` row carries `chars=0` and no `speech_end`, so `turn_chain.py`
  anchors it on `first_delta` and `pi_summary.py`'s cross-row arithmetic yields
  a **negative** `eos>tts req` of −1.274 s — an artefact of the anchor, not a
  measurement;
* two `driven` rows in the window carry that run id (one anchored 09:56:11.526Z
  with 32.0 s of PCM, one 09:56:14.097Z with 26.72 s), because the Pi's
  per-reply socket for the *first* half was still attached when the second run
  started. `split_rows` keeps one of them. The run id on a driven row is filled
  in from the session's current run, so an overlap like this mis-attributes it.
  Recorded as a finding; not patched (no edits to `brain/` in this task).

**Turn 8 is therefore excluded from the headline percentiles** and kept in the
per-turn table with the anomaly marked. The nine clean turns and all ten are
both reported; the two agree to the millisecond on both headline spans, because
turn 8's values sit outside the p50/p95 ranks either way.

## Headline (nine clean turns; all ten in brackets)

| span | n | p50 | p95 | task 09 |
|---|---|---|---|---|
| eos -> first TTS request | 9 [10] | **1.858 s** | 2.921 s | 2.07 s |
| eos -> first audio sent | 9 [10] | **5.463 s** | 6.619 s | 5.03 s |
| eos -> final | 9 | 0.393 s | 0.398 s | 0.395 s |
| send -> first delta (TTFT) | 9 | 0.264 s | 0.269 s | 0.245 s |

Underruns 12 over the ten turns; `behind` 135.8 s total, p50 52.9 % of the Pi's
own reply wall.
