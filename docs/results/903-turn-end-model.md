# 903 — can an audio turn-end model tell his finished turn from a pause he continued?

MEASUREMENT only. No code, knob, unit or restart touched. Raw: `bench/903/raw/`, scripts: `bench/903/scripts/`.
Arm: pipecat-ai/smart-turn **v3.2 CPU** (int8 ONNX, Whisper-tiny encoder + linear head, BSD-2), run on gx10-2
in `docker run --rm --network none --cpus 2 --memory 3g` under `strace -f -e trace=network`.
Window: rows 2026-12-07T22:00Z..now (gx10-1 store `mode=ro`), clips = the 1000-clip ring as it stood 20:35Z
(2026-12-07T22:33Z..2026-12-08T20:35Z). Q = queried, D = derived.

## Answer

**Partly, not well enough to commit early on.** On the commit-point audio it calls 88.6 % of his finished
turns finished but also 57 % of the commits he went on to continue (AUC 0.76; 0.78 at the 200 ms cut). The
fatal part is inside his turns: at the pauses of 224–480 ms he resumed from (which today's 512 ms rule never
commits on), it said "finished" on **52 of 79** at 200 ms. A "commit at 200 ms if the model says finished"
rule saves ~250 ms on 57 of 70 finished turns but adds premature commits on 5 of 70 (7 %) finished turns;
at 300 ms it saves ~173 ms and adds 3 of 70 (4 %). That is about the same trade 902 found for a plain 320 /
416 ms wait (10 % / 3 % premature), i.e. the model buys little over a shorter silence wait.

## Population (D, from Q rows; brief 884's `became` ties clips to turns)

| group | definition | n scored |
|---|---|---|
| FINISHED | his addressed capture (`became` admitted, or last capture of a merged run), a reply row on its run, silence-path commit (512 ms), no VAD onset run in the 512 ms `turn_cut` post window, next capture's onset >= 2 s after the commit | **70** (67 admitted, 3 merged-last) |
| CONTINUED | same speaker (anonymised integer compare; labels never left gx10-1), silence path: non-last capture of a merged run (27), or a barge on its run < 2 s after commit whose next capture (same speaker) was admitted/merged (8). `turn_coalesced`: 0 rows in the window | **35** (short of 60) |
| CONT_X addressed | extension: admitted/merged capture whose next capture is the same speaker with onset < 2 s after the commit | 58 |
| CONT_X overheard | same, `became` overheard/none (not addressed; shown for size only) | 238 |

- Next-capture onset: `turn_started_utc` is the buffer re-arm ~0.06 s after the previous commit, NOT his
  onset (p50 0.07 s, Q), so it was not used. Onset = next commit wall − (clip len − 512 samples)/16 k + pre-roll
  0.65 s (onset-bound clips), else bounded by clip start / first partial. CONTINUED next onset p50 0.69 s, all < 2 s.
- Commit point in each clip: the clip's own 512-sample frame RMS matched to the `turn_cut` row's recorded RMS
  (32 pre-commit + 16 post frames). Fit is exact (mean |log diff| p50 0.0001) on 401 of 465; 55 X clips did
  not fit (>= 0.49) and were dropped, 5 rotated out of the ring before the copy, 4 not copied. Clip ends p50
  512 samples (32 ms) after the commit (p90 160 ms). Speech end = commit − 8192 samples.
- Silero (repo model file, fresh state, frames on the live grid) vs the recorded 32 pre-commit probs:
  mean |diff| p50 0.068, p90 0.26 — used only to find internal pauses.
- Cuts: audio up to the commit (512 ms hold included), and to speech end + 200 / + 300 ms; last 8 s,
  zero-padded at the front, per the reference.

## Model verdict (probability > 0.5 = "finished") — finished→finished, continued→finished (premature)

| group | n | cut 200 ms | cut 300 ms | at commit (512) |
|---|---|---|---|---|
| FINISHED → finished | 70 | 62 (88.6 %) | 60 (85.7 %) | 62 (88.6 %) |
| CONTINUED → finished (premature) | 35 | 18 (51.4 %) | 20 (57.1 %) | 20 (57.1 %) |
| CONT_X addressed → finished | 58 | 37 (63.8 %) | 41 (70.7 %) | 44 (75.9 %) |
| CONT_X overheard → finished | 238 | 158 (66.4 %) | 168 (70.6 %) | 175 (73.5 %) |

At threshold 0.9: FINISHED 75.7 / 81.4 / 84.3 %, CONTINUED 31.4 / 40.0 / 40.0 % (0.7 in raw).
AUC FINISHED vs CONTINUED: 0.779 (200), 0.764 (300), 0.759 (commit); vs CONT_X addressed 0.69 / 0.68 / 0.68.
Probability is bimodal: FINISHED p50 0.97–0.98; CONTINUED p50 0.63–0.74, p10 ~0.01, p90 ~0.98.

## Inside his turns: pauses he resumed from before 512 ms (Silero runs 224–480 ms)

| group | turns with such a pause | pauses | said finished at 200 ms | at 300 ms (runs >= 320 ms) |
|---|---|---|---|---|
| FINISHED | 6 / 70 | 7 | 5 | 3 of 3 |
| CONTINUED | 18 / 35 | 30 | 23 | 13 of 16 |
| CONT_X addressed | 24 / 58 | 42 | 24 | 16 of 24 |

Today's rule commits at none of these. These are what an early-commit rule would newly cut.

## Rule: commit at C ms of silence when the model says finished (p > 0.5), else hold to 512 (today)

| turns | C | premature today | premature with rule (new inside a pause) | sooner on | mean saved / turn |
|---|---|---|---|---|---|
| FINISHED 70 | 200 | 0 | **5** (5) | 57 | 254 ms |
| FINISHED 70 | 300 | 0 | **3** (3) | 57 | 173 ms |
| FINISHED + CONTINUED 105 | 200 | 35 | 40 (21) | 68 | 202 ms |
| FINISHED + CONTINUED 105 | 300 | 35 | 38 (13) | 72 | 145 ms |
| + CONT_X addressed 163 | 200 | 93 | 98 (38) | 93 | 178 ms |
| + CONT_X addressed 163 | 300 | 93 | 96 (25) | 103 | 134 ms |

"Premature" counts a turn once; on CONTINUED the commit is premature today too, the rule only moves it
earlier (16 of 35 earlier, inside a mid-turn pause). Threshold 0.9 cuts the new FINISHED prematures only at
300 (2 of 70, saved 167 ms); at 200 they stay 5 (raw `an903_out.txt`).

"Or longer": when the model says unfinished at the 512 point, hold to H after speech end (with C 200):

| H | premature (FIN+CONT, today 35) | avoided by the hold | finished turns held longer | mean saved / turn |
|---|---|---|---|---|
| 1000 | 40 | 0 (his resumptions are ~0.6–1.0 s after commit) | 8 | 137 ms |
| 1500 | 32 | 8 | 8 (+988 ms each) | 146 ms |
| 2000 | 32 | 8 | 8 | 117 ms |

So the longer hold rescues ~8 of 35 continued commits at the price of ~1 s on 8 of 70 finished turns.

## Cost

- **ms per call** (features + model, 1 intra-op thread, --cpus 2): p50 30.4, p90 41.9, max 69.5 ms over 1,614
  calls (features p50 3.6 ms, model p50 26.8 ms); model with 2 threads p50 17.0, p90 21.8 ms.
- **Memory**: RSS 103 MiB after load (with transformers imported), max RSS 176 MiB. gx10-2 MemAvailable
  34.3 GiB before and 34.3 GiB after (floor 16 GiB); no GPU, no unit touched.

## Third-party checks

- Read before the run: model card (README, rev f766f81d); `inference.py` / `audio_utils.py` @ GitHub
  4e12f2bb. It reads only the ONNX path; `WhisperFeatureExtractor(chunk_length=8)` is built in code (no
  `from_pretrained`, no hub fetch); writes nothing; sends nothing. Run script = that path verbatim plus
  `intra_op_num_threads=1`; reads `/in` read-only mounts, writes one numbers-only JSON to `/out`.
- **strace verdict: no connect.** Network syscalls in the whole run: one `socket(AF_INET6)` + `bind(::1, port 0)`
  (urllib3's IPv6-availability probe at import); no connect, sendto or sendmsg.
- Weights fetched once, anonymously, before the run: `smart-turn-v3.2-cpu.onnx`
  sha256 `2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f` (8,679,182 B). No token.
- Image `smart-turn-903:local` from `python:3.12.8-slim-bookworm`, pinned numpy 1.26.4, onnxruntime 1.20.1,
  transformers 4.46.3 (tokenizers 0.20.3, safetensors 0.8.0), strace 6.1; built with network before the run.
  Mel = transformers' own WhisperFeatureExtractor (not reimplemented). Silero file sha256 in `raw/sha256.txt`.

## Data handling

Clips (480, 63 MB) copied from gx10-1 by ssh/tar into a mode-700 dir on gx10-2, mounted read-only; all 480 deleted by
name (set checked equal to the copy list first), then the clips dir and the whole work dir
`/home/ryan/build/smart-turn-903` (weights, inputs, outputs) file by file; gx10-1 helper files `livesize868/q903_*`
(8) deleted by path. Kept: docker image `smart-turn-903:local` and its base `python:3.12.8-slim-bookworm`. No audio, no transcript text, no speaker label in the repo:
raw files carry turn_marks ids, clip file names (UTC stamps), offsets and probabilities only.

## Commands (every number above comes from these; outputs in `bench/903/raw/`)

```
# gx10-1, store mode=ro (rows: numbers only; speaker -> anonymous int on the box)
ssh ryan@192.168.88.1 'cd /home/ryan/livesize868 && python3 -I q903_gather.py 2026-12-07T22:00:00Z 2026-12-09T00:00:00Z q903_rows.json'
ssh ryan@192.168.88.1 'cd /home/ryan/livesize868 && python3 -I q903_cliplen.py q903_cliplen.json'   # WAV headers only
# gx10-2 (W=/home/ryan/build/smart-turn-903, mode 700)
python3 -I scripts/an903_pop.py q903_rows.json q903_cliplen.json q903_pop2.json      # populations
python3 -I scripts/q903_align.py q903_pop.json q903_align.json q903_cutrms.json $W/clips   # commit point by RMS
docker run --rm --name smart-turn-903-run --network none --cpus 2 --memory 3g -v $W/clips:/in/clips:ro \
  -v $W/model:/in/model:ro -v ...json:/in/*.json:ro -v $W/out:/out smart-turn-903:local \
  strace -f -e trace=network -o /out/strace.txt python -I /in/run903.py                # -> run903.json
python3 -I scripts/an903.py run903.json q903_pop2.json > an903_out.txt                 # every table
```
Population is the live session `reachy`, `source='voice'` (the clip ring writes nothing else); no bench session.

**Audit:** no `personality.md` row changed. This is a measurement only; it decides whether a turn-end model is built into the commit rule, and nothing was built.
