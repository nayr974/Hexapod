# 881: second-pass candidate -- Parakeet v2 (live) against cohere-transcribe-2.0, offline

Brief 881, gx10-2, 2026-12-07 20:01-20:40Z. A MEASUREMENT: no unit touched, no restart, no live wiring, no swap.
gx10-1 was only read (`ssh ryan@192.168.88.1 'python3 -I -'`, store `?mode=ro`). Scripts are in `bench/881/` and the raw data in
`bench/881/raw/`. There is no audio in either: transcripts of his turns only (decision 107).

**Verdict.** Blind, on the 70 of his 313 turns where the two texts differ in a content word, B (Cohere) was right
31 times and A (Parakeet v2) 2 times. Both were wrong 2 times, and 35 could not be told. On house words and names, A was wrong
7 times and B once, out of 60. Both arms stay inside the 400 ms deadline on every clip: A p95 30 ms, B p95 174 ms. Each arm's
container made no connect beyond the CUDA driver's local MPS socket.

## Audio and pre-roll

- Clips: the planner's copy of gx10-1's ring, `/home/ryan/bench-archive/881/clips/` (1000 WAV, 16 kHz mono,
  2026-12-06T03:10:11Z to 2026-12-07T18:13:57Z). Both arms read it read-only.
- The pre-roll is the same for both arms because it is already in the file. `clip_ring.py` writes "the SAME bytes"
  `second_pass._wav(pcm)` the second pass was sent. So the onset trim at `hearing.pre_roll_s` is in every clip. That knob read
  0.65 (updated 2026-12-04T04:55:53Z, before the first clip). Command: `select * from knobs where key like 'hearing.%'` over ssh,
  `mode=ro`.
- Arm A's check against live: A's text equals the stored live second-pass text on **309 of 313** of his clips
  (`python3 -I bench/881/stats.py`, `raw/stats.txt`). So arm A is the live listen.

## Population

The join is 880's: `dump.py`/`dump2.py` over ssh, then `join.py`, `classify.py` (origin/review/880). That gave 948 of 1000
joined. Groups come from `bench/881/analyze.py`.

| group | clips | what |
|---|---|---|
| his, addressed, bound to his face (880's HIS; one of 880's 209 is in robot_echo) | 208 | |
| his, addressed, n_present >= 1, unbound/standing binding | 77 | |
| his face, overheard, outside the music stretch | 28 | |
| **his turns used (1), (4)** | **313** | <2 s 124, 2-4 s 138, >4 s 51 |
| music stretch, overheard, 12-06 17:14-19:00Z | 470 + 6 song (880) | song lyrics read by eye ("Fix You", "Winter Song", ...) |
| no speech (live `second_pass_no_speech`) | 2 | |
| live second-pass error, no text | 3 | |
| robot-echo candidates (880's rule) | 2 | read as him, not the robot (below) |
| other: overheard unbound or n_present 0 | 166 | not used |
| not joined | 38 | counted only for house words, where an arm has text |

**For planning (correcting 880):** 880's "his face, overheard" is mostly not him talking: 240 of the 268 overheard clips bound
to his face with n_present 1 (pop2.json) fall in 12-06 17:14-19:00Z, where the overheard texts read as song lyrics. 880's scrobble window ended at 17:19:50Z. Music played on
for another 1 h 40 min with no scrobble row, and the clips got bound to his face.

## (1) Content-word disagreements, BLIND

Method (`analyze.py`): texts lower-cased and tokenised (digits as words), aligned with `difflib`; a disagreement is a
differing token outside a function-word/filler list (incl. `alright gonna wanna kinda`). Each pair became X/Y by a seeded coin
(`random.Random(881)`), beside the robot's line before, its reply and his next turn. A separate subagent judged, seeing only
`judge/blind_items.json` and `judge/house_items.json`, never the key (kept in a separate 700 dir); `python3 -I
bench/881/unblind.py` unblinded (`raw/unblind.txt`). **Bias, named:** the reply was generated from the live text, A's on 309
of 313, so the context favours A; B still won.

| his 313 turns | count |
|---|---|
| content-word disagreements | 70 |
| A right | **2** |
| B right | **31** |
| both wrong | 2 |
| cannot tell | 35 (the judge said 14 of them are the same words or a stammer) |

**Ten worst, arm A (Parakeet v2):** wrong in 33 (B right 31, both wrong 2). Verbatim, sorted by the judge's severity:

| id | s | A | B | his next turn |
|---|---|---|---|---|
| i049 | 10.0 | `` (empty) | Hey, robot. | No, I'm just saying hi. |
| i062 | 4.3 | To my last view of work for permission. | It's my last week of work for professionals. Pardon? | My last week over. |
| i033 | 2.8 | `` (empty) | unique. | And the company that made your kit named you after a bigger... |
| i045 | 2.7 | No, let's not put them hot. | No, what's up, robot? | No, I was asking you what you wanted. |
| i019 | 2.6 | The Lake Alsen. | Is it like Allison? | That last one? |
| i014 | 2.2 | Is it like worn out | Is it like four note? | Four notes that go up. |
| i039 | 2.1 | Mariusad. | Why are you sad? | Well, it's not something we should rush. |
| i011 | 1.5 | Does chance code | Those chimes go... | That goes up. |
| i052 | 5.7 | The only part I didn't do was take a picture of the cards right then. So here I'll have to do that. | The only part I didn't do was take a picture of the cards that I sent. So this year I'll have to do that. | Take a picture of which part... |
| i022 | 5.3 | That means you need to go back in the noisy off hole. | That means you need to go back in the noisy, awful room. | For white. |

**Worst, arm B (Cohere):** wrong in only 4 (A right 2, both wrong 2), so all four are listed:

| id | s | A | B | verdict, next turn |
|---|---|---|---|---|
| i048 | 1.5 | N B | M. B. | A right; next "or Enby" |
| i031 | 1.4 | Yeah. | Of course. | both wrong; next "No, it's for a course." |
| i008 | 4.9 | I can go like bomb bomb bomb boom bomb bomb bomb boom. | I can go like boom, boom, boom, boom, boom, boom, boom, boom. | A right (severity 1) |
| i029 | 3.1 | This was a nice way to wake up this morning and reach you thanks. | This was a nice way to wake up this morning, Michi. Thanks. | both wrong; next "Reachy, this was a nice way..." |

## (2) House words and names

`bench/881/house.py` picks every clip of his where either arm or the live text names the robot, says "robot", Allison, Rosa
or Ryan: 313 joined clips plus unjoined clips with text, 60 items. The robot's names are Reachy and the forms
`brain/turn/fixups.py` writes over to it, plus "VG". The same blind judge marked each text right / wrong / cannot tell.
Results are in `raw/unblind.txt` and `raw/house_unblinded.json`.

| word (items) | A right / wrong / ? | B right / wrong / ? |
|---|---|---|
| robot name (21) | 20 / 0 / 1 | 20 / 0 / 1 |
| "robot" (22) | 17 / **4** / 1 | 21 / 0 / 1 |
| Allison (8) | 6 / **2** / 0 | 8 / 0 / 0 |
| Rosa (7) | 6 / **1** / 0 | 7 / 0 / 0 |
| Ryan (2) | 1 / 0 / 1 | 0 / **1** / 1 |
| **all (60)** | **50 / 7 / 3** | **56 / 1 / 3** |

A's misses: "Hey robot" as "Here about", "Hero but", "Hero button"; "what's up, robot?" as "let's not put them hot";
Allison as "the Lake Alsen" and "Elsin's mug"; "Okay, Rosa, you're in there." as "Okay, it was a here and there."
B's one miss: "Ryan" where A has "man" (the judge: the speaker is Ryan himself).
Spellings, all 1000 clips: "Reachy" A 1, B 0; the forms fixups correct: A Richie 14, Ricci 10, Ricie 1; B Richie 17, Ricci 9,
plus one "Michi" (i029). Allison A 5 (+Alison 1), B 9; Rosa A 5 (+Rosar 1), B 7.

Commands: `python3 -I bench/881/house.py`, then `unblind.py`; spellings: `stats.py` (`raw/stats.txt`, last lines).

## (3) Non-speech and the robot's own voice

These groups are small, as 880 found: 2 no-speech, 3 live errors with no text, and 2 robot-echo candidates. No clip is a
confirmed robot voice. Both echo candidates, "There's a button there." and "On the piano?", read as him repeating the robot.

| group (n) | A: clips with any output | B: clips with any output |
|---|---|---|
| live no speech (2) | 0 | 0 |
| live error, no text (3) | 0 | **1** ("Thank you." at 2.8 s) |
| robot-echo candidates (2) | 2 | 2 |
| 880's song clips (6) | 6 | 6 |
| music stretch, overheard (470) | 452 | 468 |

B emits "Thank you." on a clip with no text from either live listen, the shape of a silence hallucination. In one other unjoined
clip B wrote "Thank you." where A wrote "Yeah." There is too little non-speech kept to give a rate.

B drops whole clips that A hears, and this concentrates on the 10.0 s clips that `MAX_NO_ONSET_CLIP_S` bounds (the VAD never
opened). Of the 156 such clips, A is empty on 11 and B on 20. B is empty where A has text on 27 clips in all; 14 of those are
10.0 s clips. Among his 313 turns, A is empty on 4 and B on 3. Command: `python3 -I bench/881/stats.py` (`raw/stats.txt`).

## (4) Time per clip and memory

| his 313 clips | A p50 / p95 / max ms | B p50 / p95 / max ms |
|---|---|---|
| <2 s (124) | 19.6 / 24.8 / 29.6 | 68.0 / 90.2 / 241.7 |
| 2-4 s (138) | 21.5 / 27.7 / 30.9 | 101.0 / 139.9 / 230.9 |
| >4 s (51) | 26.6 / 36.7 / 41.6 | 145.2 / 227.1 / 266.9 |
| all 313 | 21.2 / 30.0 / 41.6 | 89.3 / 174.4 / 266.9 |
| all 1000 | 21.9 / 31.8 / 44.8 | 92.6 / 159.5 / 298.7 |
| over 400 ms | 0 | 0 |

Timed: **A** the gateway's own POST (`_post`'s multipart body) to a bench `nemo-speech serve` on 127.0.0.1 in the container
(HTTP included, not the LAN hop from gx10-1); **B** in process, `apply_transcription_request` + `generate` + `decode` +
`cuda.synchronize`, batch 1, bf16, greedy, after 3 untimed warm-ups (no HTTP; a server adds its own). Both under strace
(file/network calls only), GPU shared with the live STT, second pass, D3, Tier B and TTS, all serving.

Memory comes from `nvidia-smi --query-compute-apps`, sampled every 5 s by `guard_run.py` into `raw/<arm>/watch.log`:

| process | GPU MiB |
|---|---|
| live: second pass (Parakeet v2) | 1,069 |
| live: streaming STT | 1,320 |
| live: D3 llama-server | 9,289 |
| live: Tier B EngineCore | 43,228 |
| live: TTS | 6,022 |
| arm A bench server | 972-1,064 |
| **arm B** | **4,695** steady (torch peak allocated 4,209, reserved 4,478; 2,147,146,103 parameters; load 24.8 s) |

MemAvailable was lowest at 39.1 GiB during A and 33.9 GiB during B, against a floor of 16 GiB. As a swap B would cost about
+3.6 GiB over the second pass it replaces.

## Network and writes (method: 860/875)

Each arm ran as `docker run --network none` under host `strace -f` (6.8) inside, traced with `-e trace=%network,%file,execve`.
Commands: `python3 -I bench/860/tally_writes.py <strace.log> /work/` -> `raw/<arm>/tally.txt`.

**A** (`run_a.sh`, Parakeet v2 q8_0 GGUF and nemo-speech 0.1.0 read-only, bench key): **no connect** (the one `connect` is
`/tmp/nvidia-mps/control`, ENOENT, the CUDA driver); its one AF_INET socket is its own listener `bind 127.0.0.1:18895`; exec
nemo-speech only; writes outside /work: GPU device nodes, `/proc/self/task/*/comm`, the driver's failed `/dev/char` links (as 875).

**B** (`run_b.sh`; TTS image `85d459f30d60` with torch 2.14.0+cu130; overlay transformers 5.28.0.dev0 =
git main `4d3c8dcf`, huggingface-hub 2.6.0, tokenizers 0.23.3; no `kernels`):
**No connect**: only `/tmp/nvidia-mps/control` and `/var/run/nscd/socket` (ENOENT, uid lookup); no AF_INET socket, no send.
Exec: `/sbin/ldconfig -p` once. Writes outside /work, all in the container's own layer (gone with `--rm`): the hub's symlink
probe `/tmp/tmp*/probe-{source,link}` and `/tmp/l486skcu` (made and removed), `/tmp/torchinductor_ubuntu/`, `/tmp/perf-61.map`,
`/dev/shm/sem.*` (unlinked), GPU nodes. Read before the first run: `models/cohere_asr_v2/*` has no I/O and no URL path for
arrays; `@use_kernel_forward_from_hub` fetches only with the `kernels` package (absent; `USE_HUB_KERNELS=NO`); offline switches
`HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`, `HF_HUB_DISABLE_TELEMETRY` and `local_files_only=True`. A CPU-only processor check
(`b0`) under the same strace showed the same nscd/probe pattern only.

**Fetch, once, apart from the run** (no token; the repo is not gated): `curl` of `CohereLabs/cohere-transcribe-2.0` at
`48365bd792a8542f8a833ee468c261106a9dc80d`; `model.safetensors` 4,294,823,566 bytes, sha256 `fa297096...19e30` = the hub's
`x-linked-etag`; `git clone --depth 1` of transformers, `uv pip install --target` (PyPI).

## Guard

`bench/881/run_all.sh` ran both arms under `bench/881/guard_run.py` (`tools/benchguard.py`: refuses unless his last voice turn
is >= 600 s old; stops the container by exact name at his onset or MemAvailable under 16 GiB). A was refused 3 times (his turn
20:03:12Z), then ran 20:13:24-20:13:50Z; B 20:13:50-20:16:05Z; neither stopped (`raw/run_all.log`).

## Not done / open

- No server form of B: the vLLM repo was not tried. B's time is in-process, and A's is over HTTP.
- No rate for non-speech: 5 clips. No confirmed robot-voice clip exists in the kept audio.
- The blind judge is one model. The 35 cannot-tell items are not resolved.

## Audit row

No audit row in `docs/architecture/personality.md` changed: a measurement, and no swap follows from it.
