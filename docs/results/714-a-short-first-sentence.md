# 714: a short first sentence sounds like the voice (a measurement)
no-row-moved: a measurement on the bench copy; serves `personality.md` section 9 (the voice turn: text to voice); nothing live changed.

Ryan: "the first sentance sometimes sounds wildly different than the reference. It's always the first sentance, for example "Yeah, it does."".
Box gx10-2; gx10-1 was only read: its store through the read-only URI, and its clause-heads ring by a numpy-only script that sends back features alone.
Bench window 22:10:37Z-22:40:57Z, 2026-11-30 (box clock).
**Nothing live changed.** No live unit was started, stopped or exec'd. tts-qwen3-vc runs as the parent left it (MainPID 1433855, NRestarts 0).

## Setup

- **Bench copy.** `bench/714/start.sh.txt` runs unit `bench714-tts`: the live image by id, `127.0.0.1:8016` only, no key. It is the voice as live runs it now:
  - `run_server.py` from `/home/ryan/build/wt-704b` (the file the live 704b drop-in mounts);
  - `TTS_REF_CONTEXT_FRAMES=50`, `--max-seq-len 1024`;
  - the live `voice.wav` and `ref_voice.pt` (copies).
- **The measure route.** `launcher.py.txt` imports that server unchanged and adds `/bench/measure` only.
- **Requests** go through `/v1/audio/speech` as the brain sends them: voice, input, `instruct`, pcm.
- **Sampling arms** are extra voices in a scratch `voices.json` (`raw/bench_voices.json`): the same reference, with another `temperature` or `seed`.
- **Memory.** Two starts (22:10Z, then 22:39Z to add take voices). The 24 GiB guard never tripped; the lowest MemAvailable was 42.4 GiB.
- **Stopped.** Unit and container were stopped by name at 22:40:57Z; both are gone.
- **What ran beside.**
  - Tier B was busy on 72 of 1,758 sampled seconds. Renders are tagged and the "busy" column counts them.
  - 686's `tests/rules` suite ran in `/home/ryan/build/wt-686` from 22:03:25Z (CPU only).
  - 661b-2's FULL ran on gx10-1, the other box.
  - Pitch and similarity do not depend on timing, so no arm was re-run.
- **Versions** are as in 704: torch 2.14.0+cu130, faster-qwen3-tts 0.2.6 @5ae964a39, qwen-tts 0.1.1, live image sha256:85d459f3...44d16. Every command is in `bench/714/commands.txt`.

## Read first: what the library and the live request do with a short text

- **No special case for short text.** Neither the library (README, BLOG.md, `model.py`) nor qwen-tts has one. The only length guard is `min_new_tokens=2`.
- **The prompt ends on the reference.** ICL mode puts the whole reference (text and codes) before the target, so the talker always continues from the reference's last frames. Since 674 those frames are 0.3 s of padding silence.
- **Sampling is the same on every request.** Voice keys: seed 1234, the server's temperature 0.8, top_k 50, top_p 0.9.
  - The codebook predictor's sampling is fixed in its CUDA graph at 0.9 / 50 / 1.0 (704), so temperature reaches only codebook 0.
  - **A given text with a given instruct therefore always renders the same audio.** "Sometimes" can only come from which text and which instruct.
- **Where the instruct comes from.** `EmotionSpan.instruct()` (`brain/src/brain/context/emotion_tags.py:584`) gives a sentence after an `[EMOTION:x]` tag the "dramatic" string, then "subtle".
  - Otherwise it gives the MOOD BASELINE (`baseline()`: the mood tag, subtle register, above the intensity floor).
  - "excited, energetic" is the excited/subtle string, i.e. the baseline of an excited mood.

## (a) The instance, and every short clause 0 in two days

`q_short.py.txt` reads gx10-1's store read-only: every `tts_trace` of session reachy from 2026-11-28T22:00Z, with each run's `turn_marks`, `decode_pacing` and `commit_to_submit` (`raw/short.json`).

**The instance.** Run `rd9a9b182347c`, 21:58:38Z, clause 0 "Yeah, it does.":
- instruct "excited, energetic"; emit boundary;
- one request (`decode_pacing.one_request` true); speculation adopted (lead 437 ms);
- engine first byte 536 ms, 0.88 s of audio;
- clause 1 was asked "speak with bright, delighted happiness, energetic and warm", clause 2 "speak happily, warm and bright".

**Every clause 0.** 269 replies have one, and **127 (47%) are three words or fewer**:
- 125 of the 127 carry an instruct: "excited, energetic" 75, the delighted-happiness string 14, warm/gentle 9, thoughtful 8, warm-affectionate 7, curious 7, others 5. Two had none.
- One request on 104 (the other 23 predate it); speculation adopted 44, aborted 17, none 66.
- Pre-synthesis (663) is not recorded per run, only as `/health.voice.first_clause_presynth` counts.

**Its audio.** The ring (`ring_features.py.txt` via `ring_run.py.txt`) returned features for 195-199 of the 200 slots. The ring rolls, so the count moved by four between two reads.
- For each slot: the speaker encoder's 128-bin log-mel and the YIN pitch (`ring_table.py.txt` -> `raw/ring_table.txt`).
- Speaker similarity by clause-0 length: 1 word 0.927 median / 0.890 worst tenth (0.40 s); 2 words 0.958 / 0.936; 3 words 0.971 / 0.954; 4-8 words 0.976-0.977 / 0.963-0.968.
- Pitch, as |semitones from the reference's 243.9 Hz|, median / worst tenth: **1 word 6.1 / 9.3; 2 words 2.7 / 8.3; 3 words 5.4 / 7.5; 4+ words 2.2 / 5.7.**
- **The instance:** similarity 0.954 at 0.80 s, inside the voice's own range at that length (see (b)). Pitch **168 Hz, -6.5 st** from the reference.

## (b) The measure

- **Speaker similarity** is the cosine to the reference's embedding from the model's OWN speaker encoder (`extract_speaker_embedding`, the x-vector the prompt is built from), on the clip with silence trimmed at -40 dB.
- **Validation** (`raw/validate.json`):
  - the reference against itself: 1.000;
  - live8's three sentences: 0.988-0.991; r50: 0.993;
  - three other speakers (upstream's `ref_audio*.wav` in the image): 0.913-0.939.
- **Short clips score low whatever the voice.** Slices of the voice's own 15-word renders (`floor.py.txt`, 60 each):

| slice length | 0.25 s | 0.35 s | 0.5 s | 0.7 s | 1.0 s | 1.4 s |
|---|---|---|---|---|---|---|
| median | 0.916 | 0.938 | 0.950 | 0.961 | 0.971 | 0.976 |
| p10 | 0.873 | 0.895 | 0.916 | 0.936 | 0.954 | 0.965 |

  So a short clause is read as **dsim** = similarity less this floor at its own duration.
- **The ring's mel** (numpy, on gx10-1) equals the model's own: 9 clips agree to 4 decimals (`ring_embed.py.txt`).
- **Pitch:** YIN in numpy (`ring_features.py.txt` `pitch`), the same function on the ring and the bench. The reference is 243.9 Hz (pyin 241.4). Against pyin on 120 renders: median 0.06 st (p10 -1.5, p90 +2.8).

## (c) The spread on the bench copy

Texts are his own (`raw/texts.json`): clause 0s of 1, 2 and 3 words (26, 30, 29) and clauses of 5, 8 and 14-16 words (30 each). One render per text; the seed arms are one text with 30 seeds.
Table: `analyse.py.txt` -> `raw/spread_table.txt`. Columns are median / worst tenth.

| arm | busy | dur s | dsim | pitch |dst| st | f0 Hz |
|---|---|---|---|---|---|
| 1 word, live instruct "excited, energetic" | 0 | 0.42 | -0.016 / -0.084 | **6.2 / 10.6** | 344 |
| 1 word, none | 0 | 0.43 | -0.018 / -0.085 | 4.4 / 9.4 | 232 |
| 2 words, excited | 0 | 0.67 | -0.001 / -0.021 | **4.4 / 7.9** | 282 |
| 2 words, none | 0 | 0.66 | -0.003 / -0.030 | 2.2 / 6.7 | 234 |
| 3 words, excited | 3 | 1.14 | -0.004 / -0.014 | **5.3 / 9.4** | 280 |
| 3 words, none | 0 | 1.04 | -0.003 / -0.026 | 3.2 / 6.4 | 240 |
| 5 words, excited / none | 0 / 2 | 1.5 | +0.004 / +0.003 | 2.4 / 6.2 vs 2.1 / 5.9 | 223 / 236 |
| 8 words, excited / none | 2 / 4 | 2.2 | +0.007 / +0.007 | 1.9 / 6.0 vs 2.0 / 4.9 | 231 / 233 |
| 15 words, excited / none | 4 / 1 | 4.3-4.5 | +0.013 / +0.013 | 2.1 / 3.4 vs 1.7 / 3.6 | 217 / 226 |
| 2 words, each of the other 20 emotion strings | 0-8 | 0.63-0.71 | -0.001 to +0.002 (w10 -0.010 to -0.026) | median 1.9-4.8, worst tenth 6.3-11.0 | 227-283 |
| 2 words, temperature 0.6 / 0.4 / 0.2, excited | 2 / 3 / 2 | 0.65-0.69 | 0.000 to +0.003 | 3.3 / 6.4, 3.5 / 8.6, 2.5 / 6.4 | 244-270 |
| 2 words, temperature 0.6 / 0.4 / 0.2, none | 4 / 0 / 0 | 0.67-0.70 | -0.001 to -0.006 | 1.9 / 6.6, 1.9 / 6.4, 1.9 / 6.0 | 235-242 |
| "Yeah, it does." x 30 seeds, excited | 1 | 1.14 | -0.003 / -0.016 | 3.8 / 8.9 | 298 |
| "Yeah, it does." x 30 seeds, none | 1 | 1.05 | -0.009 / -0.024 | 2.6 / 7.0 | 239 |

**The same texts paired**, the excited render further from the reference's pitch than the no-instruct render:

| words | 1 | 2 | 3 | 5 | 8 | 15 |
|---|---|---|---|---|---|---|
| texts | 18 / 25 | 19 / 30 | 19 / 29 | 15 / 30 | 17 / 30 | 18 / 30 |
| median difference | +1.8 st | +0.8 | +1.5 | -0.1 | +0.4 | +0.3 |

## (d) What makes the tail

1. **The base is length.** Even with no instruct, the pitch tail is 6.4-9.4 st at 1-3 words against 3.6 at 15 words. A clip of one to three words is one intonation contour, and nothing averages it toward the voice's register.
2. **The instruct moves short texts, and only short ones.** The live mood baseline "excited, energetic":
   - lifts the 1-3 word median by 2-3 st (f0 280-344 Hz against 232-240) and the worst tenth by 1.2-3.0 st;
   - at 5-15 words it moves neither.
   - Every emotion string does the same at 2 words (worst tenths 6.3-11.0). 125 of his 127 short openings were sent with one.
3. **Not the speaker identity, by this measure.** dsim does not move with instruct, temperature or seed (all medians within ±0.01 of the voice's own floor). The ring's short heads, the instance included, sit inside the voice's own duration-matched range. What differs is the pitch register, up and down: the instance was -6.5 st.
4. **Temperature and seed are minor.** Lower temperature at 2 words with no instruct gives a worst tenth of 6.0-6.6 against 6.7. The seed is already fixed per voice, which is why a given text always sounds the same.

## Part 2: the fixes, and clips

**Instruct withheld on a short clause 0:**
- median |dst| 4.4 -> 2.2 (2 words), 5.3 -> 3.2 (3 words), 6.2 -> 4.4 (1 word);
- worst tenth 7.9 -> 6.7, 9.4 -> 6.4, 10.6 -> 9.4;
- cost: none in time. The emotion's tag still plays on the body, and the next clause still gets its string.

**Softened:** no string helps. Each of the 20 strings at 2 words has a median of 1.9-4.8 and a worst tenth of 6.3-11.0, against none's 2.2 / 6.7.

**Lower temperature (codebook 0 only):** none at 0.2 gives 1.9 / 6.0 against 2.2 / 6.7, a small gain. The live seed is already fixed.

**Voiced with the following sentence in one request** (`merged.py.txt`, 30 of his real pairs; the head is read over the short sentence's own duration):
- excited: 5.6 / 9.4 alone -> 4.7 / 8.3 merged;
- none: 2.8 / 8.3 -> 3.4 / 6.8.
- First audio waits for clause 1's text: **median about 550 ms** later at each run's own decode rate (engine first byte +2 ms). The p90 of 7.4 s is an artefact of the rate estimate on runs with a slow first clause, so I give the median only. Too dear for the gain.

**The reference's closing frames as a prefix:** this is already how ICL works. The prompt ends on the reference's own last frames, padded with 0.3 s since 674. There is no further prefix to add, so it was not run.

**Clips**, `bench/714/clips/`. Three of his real openings, five takes each (seeds 1001-1005), joined with 600 ms of silence:
- `yeah-it-does_{live_excited,none,none_t02}.wav`
- `fair-enough_{...}.wav`
- `sounds-good_{...}.wav`

`live_excited` is today's request. `none` and `none_t02` are the two best arms. Their figures are in `raw/clips_table.txt`, five takes each, so small: "Yeah, it does." 5.3 -> 2.5 / 2.9 st median; "Sounds good." 6.0 -> 1.9 / 1.9; "Fair enough." 6.1 -> 5.5 / 6.1 (no gain on that text).

## RECOMMENDATION

**Send no instruct on a clause 0 of three words or fewer**, all else as live. In the brain, `EmotionSpan.instruct()`, or where the session asks it for clause 0 (`gateway_voice/session.py:4470`, `presynth.py:320`), returns None when the clause's spoken words number three or fewer.
- It takes the short opening's pitch from 4.4-5.3 st off the reference to 2.2-3.2 (median), and its worst tenth from 7.9-9.4 to 6.4-6.7 at 2-3 words, at no cost in time.
- It leaves a residual tail of about 6.5 st at 1-3 words. That is the short text itself, and no candidate here removes it cheaply.
- Lower temperature is not recommended: the gain is small and it would reach every clause unless it went through a second voice entry.
- Merging with the next sentence is not recommended: about 550 ms of first audio for less gain.
- Ryan's ear on the clips decides. It is a build brief if he agrees.

## Round two: the short clause itself (Ryan: "neither the live / excited OR the none clips sound like the refernce voice")

Withholding the instruct is NOT the fix, and is not to be built. The bench copy ran as in round one at 22:48-23:19Z, with prompt variants built by the model's own `create_voice_clone_prompt` (`prep2.py.txt`, `/bench/build_prompt`).
- **Beside:** Tier B busy on 38 of 1,726 sampled seconds (renders tagged); wt-715's and wt-686's `pytest` suites from 23:11Z / 23:19Z (CPU only). Every clip is read over its FIRST 0.8 s only. Raw data and tables in `raw2/` (`spread2_table.txt`, `ring_head.txt`, `round2.txt`).

**The floor: long clauses' first 0.8 s**, as median / worst tenth.

| source | similarity | pitch \|dst\| (st) |
|---|---|---|
| live ring, 4+ word clause 0s (n 105, `ring_head.py.txt`) | 0.967 / 0.954 | 3.0 / 7.0 |
| bench, 8-15 words (90) | 0.964-0.966 / 0.942-0.948 | 2.2-3.0 / 6.9-7.1 |
| live ring, 2-3 word clause 0s | 0.957 / 0.943 | 3.7 / 8.1 |
| bench, 2-3 words, as live (excited) | 0.959 / 0.941 | 4.9 / 8.5 |
| bench, 2-3 words, no instruct | 0.955 / 0.930 | 2.4 / 6.8 |

- **Every clause starts slightly off the voice** (long clauses 0.964-0.967 over their first 0.8 s, against 0.988-0.991 whole), and **a short clause is all start**, only 0.005-0.010 below that floor. His "Yeah, it does." (0.954, -6.5 st) is at the floor's worst tenth.
- **So these two measures cannot hear what he hears**: they sit at the floor on clips his ear rejects. The clips decide; the numbers only say what each arm moved.

| arm (2-3 words, 59 of his texts unless stated; no instruct) | similarity | pitch \|dst\| (st) | first-audio cost |
|---|---|---|---|
| (1) live prompt: reference + 0.3 s pad | 0.955 / 0.930 | 2.4 / 6.8 | - |
| (1) padding removed / 0.8 s / 1.5 s | 0.956-0.961 / 0.923-0.945 | 3.0-3.5 / 7.3-8.4 | none |
| (1) cut to end mid-sentence ("...what you'd like to do,", +1.2 st) | 0.963 / 0.935 | 3.0 / 6.9 | none |
| (1) re-ordered, tail "Hello there. I'm your robot assistant," | 0.966 / 0.949 | 3.0 / 9.2 | none |
| (4) speaker embedding only (x-vector mode) | 0.965 / 0.939 | 2.7 / 7.6 | first byte -45 ms (386 against 431) |
| (2) inside a longer request, cut back out (30 pairs) | 0.949 / 0.888 | 3.8 / 7.0 | about +550 ms (waits for the next sentence) |
| (2) the same 30, alone | 0.946 / 0.887 | 4.4 / 8.3 | - |
| (3) best of three seeds | 0.961 / 0.941 | 2.4 / 5.9 | about +1.7 s (three renders 2,092 ms, against a first byte of 418) |
| (3) one take of the same | 0.959 / 0.936 | 3.7 / 6.9 | - |
| (5) pitch-shifted to 243.9 Hz (rubberband, formants preserved) | **0.925 / 0.893** | 0.1 / 2.1 | the whole clause first, +44 ms |

**(1) Where the reference leaves the voice.** The reference's LAST SECOND sits at its median: f0 245 Hz (+0.1 st), p10 207, p90 290, at -24 dB (the whole clip is -23.8). Only the final ~150 ms of "help" falls, to about 163 Hz.
- The reference does not end low, so the -6.5 st is not inherited from its tail. Re-cut, re-ordered or re-padded prompts move nothing beyond noise (similarities within 0.011); on long clauses they score as live (whole 0.988-0.990 against 0.989; first 0.8 s 0.967 against 0.964).

**(2) Inside a longer request:** a small pitch gain and no similarity gain, for about 550 ms of first audio.

**(3) Best of three:** helps pitch (worst tenth 6.9 -> 5.9), barely moves similarity, and is optimistic (the pick is scored by the same measure). The library has no batch (`generate_voice_clone_streaming` is batch 1; batched cloning is upstream's open PR #150), so the three run back to back and first audio waits for all.

**(4) The other cloning mode exists.** The README's "Simple (x-vector)" mode: speaker embedding only, a shorter prefill, no `ref_text`. Built with qwen-tts's `create_voice_clone_prompt(x_vector_only_mode=True)` and accepted by `model.py` `_resolve_precomputed_voice_clone_prompt`.
The README warns `instruct` "behaved much more predictably in ICL mode". Measured: as live on short and long clauses (long whole clip 0.990), 45 ms faster to first byte.

**(5) Pitch shift (measured only):** it puts pitch on the reference (0.1 st) but takes similarity BELOW every other arm and the floor (0.925 / 0.893). The shifted clip is 16.8 dB LSD from the original (p90 22.9). By this measure it sounds less like the voice; it is not a fix.

**Clips**, `bench/714/clips2/`. "Yeah, it does.", "Sounds good." and "Fair enough.", five takes each (seeds 1001-1005), joined with 600 ms of silence, one file per arm: `<opening>_{midphrase,tailother,pad15,xvec,inside,pitchshift}.wav`. Five-take medians are in `raw2/round2.txt` (e.g. "Yeah, it does." x-vector 0.6 st / 0.962, re-ordered tail 2.4 st / 0.970). Round one's `clips/` has the live and no-instruct takes of the same openings.

**RECOMMENDATION: NONE clears his ear's bar by measure.** Similarity and pitch cannot separate a short clause he rejects from the voice's own long-clause starts, and no arm moves similarity beyond about 0.01.
- The two to put to his ear are `*_xvec.wav` (speaker embedding only) and `*_tailother.wav` (the reference re-ordered to end on "I'm your robot assistant,").
- Each is one voice-prompt swap with no first-audio cost (x-vector: -45 ms). Either would change every clause, which measures the same as live on long clauses.
- Not recommended: inside a longer request (+550 ms), best of three (+1.7 s), the pitch shift (measures less like the voice).
- If neither clip passes his ear, the remaining lever is outside this brief: a different reference recording.
