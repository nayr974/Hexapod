# The task 05 listening set

One folder per engine, `bench/05/listen/<engine>/NN-<slug>.wav`, the same forty
items and the same file names in every folder, at the engine's native rate.
This is what Ryan ranks; the numbers are the second column.

**Ryan's ranking is in `bench/05/listen/RANKING.md`** — his words verbatim —
and is folded into the "Ryan's ranking" row of `bench/05/runs/TABLE.md`. He
ranked the four folders that existed when he listened; `qwen3_tts_fq` was added
afterwards and is not ranked.

The text is `bench/05/text/manifest.tsv` and the tag vocabulary is documented
in `bench/05/text/README.md` — square-bracket Fish tags, not parentheses. A
tag-aware engine is sent `text_tagged`; an engine with no such control is sent
`text_plain` and its adapter records that.

Rows 01–25 are neutral, 26–40 emotive.

## How to listen

Take one row, play the same `NN-` file in each engine folder back to back, and
write what you hear in that engine's section under **Engine notes** below. The
per-item table is generated — do not hand-edit it; run
`python3 bench/05/listen/make_index.py` to refresh it.

## Items

| id | slug | kind | tags | text (as sent, tags included) |
|---|---|---|---|---|
| 01 | `got-it-im-on` | neutral | — | Got it, I'm on my way. |
| 02 | `yes-i-can-see` | neutral | — | Yes, I can see the workbench from here. |
| 03 | `which-of-those-two` | neutral | — | Which of those two is the one you meant? |
| 04 | `should-i-pick-the` | neutral | — | Should I pick the near one, or the one behind it? |
| 05 | `the-front-left-leg` | neutral | — | The front left leg is reporting a slightly higher current than the others, but it is still inside the normal band. |
| 06 | `i-keep-two-maps` | neutral | — | I keep two maps: a rough one that updates every few seconds, and a careful one that only updates when I stand still. When you ask me where something is, I answer from the careful one, which is why I sometimes pause before I reply. |
| 07 | `that-one-is-charging` | neutral | — | That one is charging, so I left it alone. |
| 08 | `my-hearing-works-better` | neutral | — | My hearing works better when the fan is off, because the fan sits right under the microphone and it fills the low end. If you hear me asking you to repeat things all evening, that is usually the reason, and closing the lid helps more than shouting. |
| 09 | `i-can-do-that` | neutral | — | I can do that, but it will take me a minute to turn around in this corner. |
| 10 | `okay-moving-to-the` | neutral | — | Okay, moving to the left side of the room. |
| 11 | `the-short-version-is` | neutral | — | The short version is that the left rear leg calibrates about two millimetres low, so every time I plant it the body leans a little. It is small enough that walking hides it, and obvious the moment I try to stand perfectly still. |
| 12 | `there-are-three-people` | neutral | — | There are three people in the room, and only one of them is facing me. |
| 13 | `i-can-reach-the` | neutral | — | I can reach the top shelf if I stand on the ramp, but I would rather not carry anything while I do it. |
| 14 | `done-the-battery-is` | neutral | — | Done. The battery is back on the charger. |
| 15 | `i-can-hear-you` | neutral | — | I can hear you fine from across the room as long as nobody is running water. The sink is louder than a conversation, and my microphone does not know the difference. |
| 16 | `the-reason-i-stopped` | neutral | — | The reason I stopped is that the floor sensor lost the edge of the mat, and I would rather not guess where the drop is. If you nudge the mat back into place, I can pick the path up again without a full rescan. |
| 17 | `is-this-a-good` | neutral | — | Is this a good time, or should I come back later? |
| 18 | `understood-ill-keep-the` | neutral | — | Understood. I'll keep the camera pointed at the door. |
| 19 | `the-charger-is-plugged` | neutral | — | The charger is plugged in, the light is green, and the last full cycle finished about an hour ago. |
| 20 | `do-you-want-me` | neutral | — | Do you want me to follow you, or wait here and keep watch? |
| 21 | `the-map-is-a` | neutral | — | The map is a little stale on that side, so I would rather walk it again before I answer. |
| 22 | `i-hear-you-give` | neutral | — | I hear you. Give me a second. |
| 23 | `i-did-not-move` | neutral | — | I did not move because the path I wanted crosses the cable run, and I have caught a foot on that before. Give me a moment and I will take the long way around the table instead. |
| 24 | `right-now-the-room` | neutral | — | Right now the room is twenty one degrees, and the fan on the compute box has not come on yet. |
| 25 | `i-stopped-recording-when` | neutral | — | I stopped recording when you left, and started again when you came back. |
| 26 | `i-dropped-it-i` | emotive | `very sad` | [very sad] I dropped it. I had it balanced and then the leg gave out, and I am sorry. |
| 27 | `i-think-i-have` | emotive | `thoughtful` | [thoughtful] I think I have seen that before, but I cannot place where. |
| 28 | `the-whole-loop-ran` | emotive | `super happy`, `laughing` | [super happy] The whole loop ran clean, [laughing] which almost never happens on a Friday. |
| 29 | `give-me-a-second` | emotive | `thoughtful`, `long pause` | [thoughtful] Give me a second, [long pause] I think the answer is behind the door. |
| 30 | `the-fan-came-back` | emotive | `sighs`, `sad` | [sighs] The fan came back on, [sad] so you are going to have to speak up for the rest of the evening. |
| 31 | `i-like-it-when` | emotive | `very affectionate` | [very affectionate] I like it when you sit down here to work. It is the only time I get to watch something happen slowly. |
| 32 | `what-is-that-noise` | emotive | `very curious` | [very curious] What is that noise coming from under the table? |
| 33 | `i-have-asked-twice` | emotive | `angry` | [angry] I have asked twice now, and the door is still blocked. |
| 34 | `you-asked-me-that` | emotive | `laughing` | [laughing] You asked me that four times today, and I gave you a different answer every time. |
| 35 | `there-is-somebody-standing` | emotive | `shocked` | [shocked] There is somebody standing right behind you! |
| 36 | `wait-is-that-the` | emotive | `excited`, `very curious` | [excited] Wait, is that the new leg? [very curious] Can I try it now? |
| 37 | `i-walked-straight-into` | emotive | `happy`, `laughing` | [happy] I walked straight into the chair again, [laughing] and I still cannot see it on the map. |
| 38 | `i-checked-the-shelf` | emotive | `long pause` | I checked the shelf, the bench and the floor, [long pause] and your glasses are not in this room. |
| 39 | `youre-back-i-kept` | emotive | `super happy` | [super happy] You're back! I kept the light on by the door for you. |
| 40 | `dont-wake-him-ill` | emotive | `whisper` | [whisper] Don't wake him. I'll fold the legs down and stay where I am. |

<!-- ENGINE NOTES: begin. Engine agents append below; nothing above is hand-edited. -->



## Engine notes

One section per engine, appended by that engine's agent when its folder is
complete. Keep the heading shape so the sections read alike.

### `<engine>` — _(pending)_

- **rendered at**: _rate, samples per chunk_
- **tags**: _honoured verbatim / mapped to `<control>` / stripped (no control)_
- **mapping**: _tag → engine control, one line per tag that needed one_
- **rendering notes**: _what the emotive items actually sound like, per item
  where it is worth saying; the ids that came out wrong_
### `kokoro` — the floor

- **rendered at**: 24 000 Hz mono PCM16, the model's native rate, **one WAV per
  sentence**. Kokoro is not a streaming engine: each sentence is produced whole
  by a single `session.run()`, so the chunk granularity of the run *is* the
  sentence (p50 3.04 s, min 0.98 s, max 6.74 s over the forty items). Nothing
  was resampled and nothing was normalised.
- **tags**: **stripped (no control).** Kokoro v1.0's graph takes three inputs —
  `input_ids`, a voice-selected 256-float `style` vector and `speed`. There is
  no tag syntax, no style prompt, no reference clip and no emotion parameter,
  so `adapters/kokoro.py` `map_text()` removes every `[tag]` before synthesis
  and `tag_map()` records `"applied": "none — stripped"` on all forty items.
  The stripped form is identical to the manifest's own `text_plain` column.
- **mapping**: none. Every one of `very sad`, `thoughtful`, `super happy`,
  `laughing`, `sighs`, `sad`, `very affectionate`, `very curious`, `angry`,
  `shocked`, `excited`, `happy`, `long pause`, `whisper` → **removed, nothing
  substituted**. Voice `af_heart` (the v1.0 default), `speed=1.0`, `lang=en-us`
  for all forty.
- **rendering notes**: the emotive items are read in the same even, pleasant
  American female voice as the neutral ones. That is the expected result — this
  is the floor, and the point of measuring it is to have a row with **no**
  emotive range to rank the others against. Three things measured rather than
  heard (`bench/05/engines/kokoro/render-notes.txt`):
  - **No dynamic range between registers.** Median level is **−22.40 dBFS**
    across the 25 neutral items and **−22.28 dBFS** across the 15 emotive ones —
    a 0.12 dB difference, i.e. none.
  - **`40-dont-wake-him-ill` (`whisper`) is not a whisper.** It sits at
    −22.31 dBFS, **+0.1 dB above the neutral median**, in full voice.
  - **`[long pause]` produces no pause.** The longest internal silence in
    `29-give-me-a-second` is 0.31 s and in `38-i-checked-the-shelf` 0.34 s,
    against a 0.31 s median over all forty items — the ordinary comma pause the
    client inserts at punctuation, nothing more.
  - The tags themselves are **not** audible anywhere: the round-trip through
    NeMo-Speech.cpp came back with **0 items with a tag spoken aloud** and
    **WER 0.43 %** (2 substitutions, 1 deletion in 701 words), so what is on
    these forty files is the plain text, cleanly articulated. Long items are as
    steady as short ones — `06` at 13.5 s and `08` at 13.4 s show no drift.
  - Clone similarity is **not meaningful for this engine** and is reported only
    to keep the column filled: Kokoro cannot clone, `af_heart` is simply a
    different speaker from the LibriSpeech reference, and the cosine comes out
    at p50 **−0.098**, *below* the different-speaker floor of **+0.142**.
  - Every item plays: 40 of 40 files, no errors, no truncation. Items `06`,
    `08` and `34` are the three that touch full scale (peak 1.000, one or two
    samples each, 4 in all) without clipping artefacts in the round-trip — the
    same three the levels table below names.
- **raw**: `bench/05/runs/kokoro/` (`items.jsonl`, `summary.json`,
  `pass-summary.txt`, `gpu.csv`, `fidelity.csv`, `intelligibility/`);
  build and versions in `bench/05/engines/kokoro/BUILD.md`.


### `fish_omni` — the baseline (Fish Audio s2-pro on vLLM-Omni)

- **rendered at**: **44 100 Hz** mono PCM16, the engine's own rate, read from its
  non-streaming WAV header rather than assumed. Nothing was resampled. Truly
  streaming: every chunk after the first is **8 186 B = 92.9 ms** of audio,
  14–59 chunks per item, and the first chunk is the same size as the rest, so
  time-to-first-audio and granularity are independent numbers here. That is
  `codec_chunk_frames: 25` in the shipped deploy recipe coming out of the socket.
- **tags**: **honoured verbatim, inline.** s2-pro takes free-form bracketed text
  in `input` and this is the one engine in the set whose native syntax *is* the
  manifest's, so `map_text()` is the identity in Fish's syntax — the tag bodies
  are passed through unchanged and only the bracket style would be rewritten.
  Nothing is stripped, nothing is moved to a parameter, and the `instructions`
  field is deliberately not used (s2-pro ignores it).
- **mapping**: none needed. `[very sad]`, `[thoughtful]`, `[super happy]`,
  `[laughing]`, `[sighs]`, `[sad]`, `[very affectionate]`, `[very curious]`,
  `[angry]`, `[shocked]`, `[excited]`, `[happy]`, `[long pause]`, `[whisper]` all
  went to the engine **as written**, in place, including the five items that
  carry a second tag mid-clause. The `sentences[].sent_text` field of
  `runs/fish_omni/items.jsonl` shows each one verbatim.
  *(Recording gap, not a rendering one: the harness calls `tag_map()` at
  `tts_feed.py:560` **before** `map_text()` at :564, so this adapter's
  `tag_mapping.applied` list comes back empty in every record. What was actually
  sent is in `sent_text`, which is what the table above is built from.)*
- **rendering notes**: the only engine here with an audible dynamic range that
  tracks the tag.
  - **Level moves with the emotion.** Median **−24.09 dBFS** over the 25 neutral
    items and **−22.67 dBFS** over the 15 emotive ones, and the spread inside the
    emotive set is real: `36` (`excited, very curious`) **−20.66**, `35`
    (`shocked`) **−21.37**, `32` (`very curious`) **−21.83** at the loud end;
    `29` (`thoughtful, long pause`) **−28.80**, `27` (`thoughtful`) **−26.26**,
    `40` (`whisper`) **−25.75** at the quiet end. Against a neutral median of
    −24.09, the whisper item is 1.7 dB down and the thoughtful items 2–4.7 dB
    down. Kokoro's equivalent spread is 0.1 dB.
  - **`[long pause]` produces a pause.** Longest internal silence: `29` **0.74 s**
    and `38` **0.58 s**, against a 0.34 s median over all forty. This engine
    renders the pause itself; no adapter-side silence was inserted for it.
  - **Nothing clips.** rms p50 −24.00 dBFS, peak p50 0.517, max peak 0.811, zero
    samples at full scale on any of the forty.
  - **No tag is spoken aloud** — 0 of 40 flagged by the round-trip instrument —
    and round-trip WER is **0.71 %** (neutral 1.01 %, emotive **0.00 %**).
  - Item `14` is worth one listen: the one-word first sentence "Done." renders as
    about 0.2 s and the recogniser drops it. That is the "short-word onset"
    behaviour RRRobot fixed on the workstation by raising
    `initial_codec_chunk_frames` to 8; the shipped default was measured here.
- **raw**: `runs/fish_omni/`. Two earlier passes were thrown away and kept as
  `runs/fish_omni-oddbyte-invalid/` and `runs/fish_omni-interleaved-invalid/`,
  each with a `WHY-INVALID.txt`; both bugs were in the adapter, not the engine.

### `cosyvoice` — PICK A (CosyVoice 3 on vLLM-Omni)

- **rendered at**: **24 000 Hz** mono PCM16, read from the engine's own WAV
  header. Streaming, and the chunks come in **pairs** — a small one (170–190 ms)
  arriving in the same millisecond as a large one — so the measured granularity
  is p50 **684 ms** (min 184, max 827) rather than a single fixed size. 476
  chunks over the forty items.
- **tags**: **mapped to two different mechanisms**, and the choice is per tag.
  Emotion is **not** the OpenAI `instructions` field on this path (vLLM-Omni
  never reads it for CosyVoice 3); it is instruct text placed in `ref_text` and
  terminated by `<|endofprompt|>`, in front of the reference transcript.
- **mapping**, exactly as it ran (`tag_mapping.applied` in every record):
  - **instruct text** — `happy` → "Speak happily, warm and bright."; `super happy`
    → "Speak with bright, delighted joy."; `excited` → "Speak excitedly, energetic
    and quick."; `very curious` → "Speak with strong curiosity, questioning and
    interested."; `thoughtful` → "Speak thoughtfully, considered and unhurried.";
    `very affectionate` → "Speak with warm affection, gentle and fond."; `sad` →
    "Speak sadly, subdued."; `very sad` → "Speak with deep sadness, quiet and
    heavy."; `shocked` → "Sound shocked and startled."; `angry` → "Speak angrily,
    firm and sharp."; `whisper` → "Whisper softly."
  - **native inline markers**, left in the text where they stood — `laughing` →
    `[laughter]` (items 28, 34, 37), `sighs` → `[sigh]` (item 30). Both are real
    tokens in `CosyVoice3Tokenizer`'s special-token set.
  - **adapter-side silence** — `long pause` → the sentence is cut at the marker,
    the halves are two separate requests and **350 ms** of digital silence is
    emitted between them (items 29, 38). Nothing is sent to the engine for it.
  - Items 36 and 30 carry two tags; their instruct strings are joined with a
    space in manifest order.
- **rendering notes**:
  - **It is the slowest reader of the four.** Same words, much longer takes:
    item 38 is **8.71 s** here against 5.57 s on Fish and 4.22 s on Kokoro; item
    31 is 7.76 s against 5.43 s and 5.33 s. Whether that is pleasant or
    ponderous is exactly the sort of thing the ranking is for.
  - **Level is flat between registers**: neutral median **−22.23 dBFS**, emotive
    median **−22.11 dBFS**. Inside the emotive set there is a little movement —
    `28` (`super happy, laughing`) −19.52 and `34` (`laughing`) −20.46 at the top,
    `29` −23.84 and `38` −23.57 at the bottom — but nothing like Fish's range.
  - **Nothing clips**, on any item: peak p50 0.826, max 0.990, zero full-scale
    samples. **This corrects `engines/cosyvoice/BUILD.md` §7**, which reported the
    instruct path rendering ~12 dB hot and clipping in 5 of 6 emotive renders.
    That was an adapter bug (a dropped odd byte desynchronising the PCM stream),
    it is fixed, and the engine's own level is clean and consistent.
  - **The pauses are the longest of any engine**: max internal silence 1.56 s on
    both `29` and `38`, against a 0.92 s median over all forty — the 350 ms of
    inserted silence lands on top of a natural clause pause the engine already
    takes.
  - **No tag spoken aloud** (0 of 40) and round-trip WER **1.57 %** (neutral
    1.82 %, emotive 0.97 %).
  - **Clone similarity is the highest in the task**, p50 **0.893** against a
    same-speaker practical ceiling of 0.915.
- **raw**: `runs/cosyvoice/`; build, versions and the fa3-fwd result in
  `engines/cosyvoice/BUILD.md`.

### `qwen3_tts` — PICK B (Qwen3-TTS 12 Hz 1.7B Base on vLLM-Omni)

- **rendered at**: **24 000 Hz** mono PCM16 — the gateway's own down-path rate,
  so this is the one cloning engine that needs no resample. Streaming, 421 chunks
  over the forty items, granularity p50 **317 ms** (min 170.5, max 464). The
  shipped recipe emits a first chunk of **one codec frame = 80.0 ms** and then
  goes to 25 frames = 2.000 s, and that 1→25 cliff is visible in the underrun
  column (below).
- **tags**: **stripped from the text and re-sent as a natural-language style
  string** on the same request's `instructions` field, which vLLM-Omni maps to
  the model's `instruct` and prepends to the talker prompt. Qwen3-TTS has no
  inline tag vocabulary at all — a `[super happy]` left in `input` would be read
  out loud — so `map_text()` removes every tag, and the stripped text is
  byte-identical to the manifest's `text_plain`.
- **mapping**, one fixed string per tag, exactly as it ran:
  `happy` → "speak happily, warm and bright"; `super happy` → "speak with bright,
  delighted happiness, energetic and warm"; `sad` → "speak sadly, subdued";
  `very sad` → "speak with deep sadness, heavy and quiet"; `shocked` → "sound
  shocked and startled, urgent"; `whisper` → "whisper softly"; `laughing` →
  "laughing"; `sighs` → "sighing, weary"; `excited` → "excited, energetic";
  `angry` → "speak angrily, firm and clipped"; `thoughtful` → "speak
  thoughtfully, considered and unhurried"; `very affectionate` → "speak warmly
  and affectionately, gentle and close"; `very curious` → "sound curious and
  inquisitive". Two tags on one item join with `; ` in manifest order — item 28
  became "speak with bright, delighted happiness, energetic and warm; laughing",
  item 30 "sighing, weary; speak sadly, subdued", item 36 "excited, energetic;
  sound curious and inquisitive". **Zero derived tags**: the table covered the
  manifest's whole vocabulary.
  `long pause` is **adapter-side silence, 700 ms** (items 29 and 38), emitted as
  a normal audio chunk so it feeds the playback buffer and is not scored as an
  underrun. Item 38 therefore carries **no** instruct string at all — its only
  tag is the pause.
- **rendering notes**:
  - **The quietest engine of the four and the flattest between registers**:
    neutral median **−24.42 dBFS**, emotive median **−24.94 dBFS**. The whisper
    item `40` comes back **−23.46 dBFS**, i.e. about 1 dB *louder* than the
    neutral median — so whatever "whisper softly" did, it did not do it with
    level. That is a listening question, not a measurement one.
  - **Nothing clips**: peak p50 0.458, max 0.748, zero full-scale samples. It has
    the most headroom of any engine here and will sound quietest at a fixed
    volume.
  - **The pauses are long**: 1.74 s on `29` and 1.38 s on `38` against a 0.50 s
    median — the adapter's 700 ms lands on top of the engine's own clause pause.
  - **No tag spoken aloud** (0 of 40); round-trip WER **0.86 %** (neutral 0.81 %,
    emotive 0.97 %) — the tag-stripping is clean.
  - **The one thing to listen for is the chunk cliff, not the voice.** With the
    shipped chunking, 31 of 40 items dropped the playback buffer once (18.8 s of
    engine-caused gap in total) as the stream stepped from an 80 ms first chunk
    to 2 s steady-state chunks. The assembled WAVs are unaffected — the gap is in
    delivery, not in the audio — but it is what the `ADAPTIVE=1` variant in
    `runs/qwen3_tts-adaptive/` exists to test, and there it falls to 2 items and
    0.199 s.
- **raw**: `runs/qwen3_tts/` (the folder above) and `runs/qwen3_tts-adaptive/`
  (the `codec_chunk_adaptive` variant, **numbers only — no listening folder**, to
  keep the repo small; the audio it produced was not kept). Build and versions in
  `engines/qwen3_tts/BUILD.md`.

### Levels across all five folders

`listen/levels.tsv`, written by `listen/levels.py` (stdlib `wave` + `math`).
**Nothing in the listening set is normalised** — the brief requires Ryan to hear
each engine's actual output, and level is part of what an engine does with an
emotive tag.

| engine | rms p50 | rms min / max | peak p50 | peak max | items clipping | items reaching full scale |
|---|---:|---|---:|---:|---:|---|
| `fish_omni` | −24.00 dBFS | −28.80 / −20.66 | 0.517 | 0.811 | **0** | none |
| `cosyvoice` | −22.16 dBFS | −25.99 / −19.52 | 0.826 | 0.990 | **0** | none |
| `qwen3_tts` | −24.77 dBFS | −28.64 / −22.84 | 0.458 | 0.748 | **0** | none |
| `kokoro` | −22.30 dBFS | −22.73 / −20.83 | 0.583 | 1.000 | **0** | `06`, `08`, `34` touch 1.000 |
| `qwen3_tts_fq` | −24.74 dBFS | −30.41 / −22.38 | 0.503 | 0.852 | **0** | none |

"Clipping" is peak at full scale **and** at least 0.01 % of samples there. No
folder has a clipping item. Kokoro's three full-scale peaks are single-sample
touches (0.0000 % of samples), not clipped passages. CosyVoice runs about 2 dB
hotter than Fish and Qwen3-TTS and has the least headroom; Qwen3-TTS the most.

`levels.tsv` was regenerated by `listen/levels.py` after the fifth engine's
pass and now covers **five** folders, 40 items each; the `qwen3_tts_fq` row
above is read from it. The two Qwen3-TTS runtimes sit 0.03 dB apart on rms p50
(−24.77 against −24.74), which is the level half of "same weights, different
runtime".


### `kokoro` — one addendum from the Part C pass agent

Kokoro's pass was **not** rerun; only its fidelity column was, so that all four
engines are scored against the same reference. The original column used the Part
A LibriSpeech stand-in; every other engine in this task clones Ryan's own clip.
Both are kept:

| reference | p50 | mean | min | max | floor (a different speaker) |
|---|---:|---:|---:|---:|---:|
| `ref/ref-librispeech-5105.wav` (Part A stand-in, male) | **−0.098** | −0.100 | −0.161 | −0.011 | +0.142 |
| `ref/voice.wav` (Ryan's clip, what every engine cloned) | **+0.391** | +0.387 | +0.211 | +0.470 | +0.118 |

Neither number says Kokoro clones anything — it cannot. `af_heart` is simply a
fixed voice, and it happens to sit further from a male LibriSpeech reader than
from Ryan's clip. Read the row as "no cloning", and read the +0.391 as the
reminder that a speaker-embedding cosine above the floor is not by itself
evidence of a clone. Raw: `runs/kokoro/fidelity.csv` and
`runs/kokoro/fidelity-voice.csv`.

### `qwen3_tts_fq` — the fifth engine (faster-qwen3-tts container, same weights)

**Read this folder against `qwen3_tts/`, not against the other three.** It is
the *same model at the same revision* (`Qwen/Qwen3-TTS-12Hz-1.7B-Base` @
`fd4b2543…`, the same safetensors blob) cloning the *same* `ref/voice.wav`.
The only thing that changed is the runtime: `andimarafioti/faster-qwen3-tts`
0.2.6 in `martinb78/faster-qwen3-tts-dgx-spark:latest-streaming`
(`sha256:0438723a…1316ed`) instead of vLLM-Omni 0.28.0. Every difference you
hear between these two folders is the runtime, its sampling defaults and its
seeding — not the model.

- **rendered at**: 24 000 Hz mono PCM16, the model's native rate, **streamed**.
  `response_format: "pcm"`, one continuous PCM16 stream per sentence, read in
  64 KiB socket reads; measured granularity p50 220 ms (min 170.5, max 480) is
  therefore the *socket* granularity, the same measurement as `qwen3_tts/`. The
  server's own chunk is `chunk_size: 12` codec frames = **960 ms** at the 12.5 Hz
  codec, which is what makes this folder's first audio 0.79 s against
  `qwen3_tts/`'s 0.19 s. Nothing was resampled and nothing was normalised.
- **tags**: **stripped (no control)** — and this is a fact about the *published
  image*, not about Qwen3-TTS. Per-request `instruct` on the clone server is the
  packaging repo's **v6.9** feature (2026-07-29); the newest published image tag
  was pushed **2026-06-26**, and the served request model really is only
  `model, input, voice, response_format, speed`
  (`GET /openapi.json`, and the baked `openai_server.py` agrees). The adapter
  detects this at load time rather than assuming it, sets
  `emotion_control = "none"`, and records `"applied": "none -- stripped"` on all
  forty items.
- **mapping**: none applied. Tags are still **removed from the text**, because
  Qwen3-TTS has no inline tag vocabulary and would read `[super happy]` aloud —
  and it did not: **0 of 40** items came back with a tag spoken
  (round-trip WER 0.86 %, neutral 0.81 / emotive 0.97). Each item's JSONL record
  carries `would_have_been`: the exact `instructions` string the same tag maps
  to in `adapters/qwen3_tts.py`, so a reader can see what was withheld. Pause
  tags are unaffected — they are adapter-side silence on every engine
  (`scoping.md` §6), 400 / 250 / 700 ms, and they are audible: item 29 has
  1.46 s and item 38 1.38 s of internal silence against a 0.75 s median.
- **rendering notes**: with no emotion control this folder is, by construction,
  a *voice-quality-only* comparison — the same warning `kokoro`'s section
  carries, for a different reason. Ryan is ranking it on timbre, clone
  faithfulness and naturalness, **not** on emotive range, and it should not be
  marked down for a register it was never offered. What is measurable:
  - **No dynamic range between registers.** Median level −24.74 dBFS across the
    25 neutral items and −24.81 dBFS across the 15 emotive ones — a **0.07 dB**
    difference. `qwen3_tts/`, which *did* get the style prompt, is 0.52 dB
    apart, so neither engine uses level much; the difference will be in delivery.
    Full-folder spread is 8.03 dB (−30.41 to −22.38), all of it item-to-item
    rather than register-to-register.
  - **Nothing clips.** 0 of 40 items, loudest peak −1.40 dBFS (item 39; item 40 is
    the next loudest at −2.06). Matches the 0.852 peak max in the levels table above.
  - **Clone similarity p50 0.8590** against `ref/voice.wav` (mean 0.8458, min
    0.6994 on item 20, max 0.9046 on item 06; the different-speaker floor is
    +0.1181). `qwen3_tts/` scored 0.855 on the same clip — the two runtimes
    clone the same voice about equally well.
  - **Only 2 items underran** (0.657 s of gap in total) against `qwen3_tts/`'s
    31 items and 18.8 s. Once this engine starts speaking it stays ahead of the
    playback clock; it is the *start* that is slow.
  - **The renders are reproducible.** Unlike the vLLM-Omni path, the same seed
    here gives byte-identical audio three times running — see
    `bench/05/runs/drift/qwen3_tts_fq/README.md`. The seed for this folder is
    the server's own default for the voice name,
    `md5("ref_voice") mod 2**31 = 780975343`, so the folder can be re-rendered
    exactly.
  - Nothing came out wrong: 40 of 40 items, 0 errors, 0 timeouts, no silent
    files, no truncation.

<!-- ENGINE NOTES: end -->
