# The task 06 listening set

One folder per engine, `bench/06/listen/<engine>/NN-<slug>.wav`, **the same
forty items and the same file names as `bench/05/listen/`**, at the engine's
native rate. Play a task 06 folder against the task 05 folder for the same
engine, item by item. This is what Ryan ranks; the numbers are the second
column (`bench/06/runs/TABLE.md`).

The text is `bench/05/text/manifest.tsv` (reached here as `bench/06/text/`) and the tag vocabulary is documented
in `bench/05/text/README.md` — square-bracket Fish tags, not parentheses. A
tag-aware engine is sent `text_tagged`; an engine with no such control is sent
`text_plain` and its adapter records that.

Rows 01–25 are neutral, 26–40 emotive.

## How to listen

Take one row, play the same `NN-` file in each engine folder back to back, and
write what you hear in that engine's section under **Engine notes** below. The
per-item table is generated — do not hand-edit it; run
`python3 bench/06/listen/make_index.py` to refresh it.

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

### `qwen3_tts_fq2` — faster-qwen3-tts, built locally, `instruct` on, `chunk_size: 4`

- **rendered at**: 24 000 Hz mono PCM16, native, no resampling anywhere.
  Streamed as `response_format: "pcm"`; the server's own chunk is **4 codec
  frames = 320 ms** (the repo's v2 changelog value; task 05's row ran the
  shipped 12 = 960 ms). Measured socket granularity p50 **160 ms**.
- **tags**: **mapped to `instruct`, stripped from the text.** 0 of 40 items had
  a tag spoken aloud. This is the first row of either task where this engine
  had emotion control at all: task 05's `qwen3_tts_fq` used the published
  image, whose `SpeechRequest` has no `instruct` field, so its tags were
  stripped and nothing was substituted. Here `GET /openapi.json` shows
  `SpeechRequest.properties = ['input', 'instruct', 'model', 'response_format',
  'speed', 'voice']` and the adapter set `emotion_control = "style_prompt"`.
- **mapping**: the table is `TAG_INSTRUCTIONS` in `bench/05/adapters/qwen3_tts.py`,
  **imported, not re-typed**, so this folder and `bench/05/listen/qwen3_tts/`
  were given the same words for the same tag. 14 of the 15 emotive items
  carried a string; item 38's only tag is `long pause`, which is adapter-side
  silence and never becomes an instruction. Pause tags stay adapter-side
  silence (`pause` 400 ms, `short pause` 250 ms, `long pause` 700 ms), per
  `bench/05/scoping.md` §6, so they cost nothing for or against any engine.
- **what to listen for, and why the numbers cannot settle it**: level says the
  direction is *partly* rendered — the per-tag level ordering now tracks Fish
  s2-pro's about four times as well as the no-instruct row (ρ +0.357 vs
  +0.093), `28 super happy,laughing` is +3.12 dB over the neutral median and
  `29 thoughtful,long pause` is −2.88 dB under it — but the neutral→emotive
  *median* barely moves (−0.24 dB against Fish's +1.42 dB), and **40 whisper
  comes out 1.89 dB LOUDER than neutral**, which is the wrong direction and
  the clearest miss. Level is a proxy for delivery, not delivery. The items
  worth playing against `bench/05/listen/qwen3_tts_fq/` (same engine, same
  weights, no instruct) are **26 very sad, 28 super happy + laughing,
  29 thoughtful, 35 shocked, 39 super happy, 40 whisper**.
- **the cost, if any**: round-trip WER on the emotive half rose 0.97 % → 1.45 %
  (neutral is unchanged at 0.81 %), i.e. asking the model to perform costs a
  little articulation. Clone similarity did not move (p50 0.8597 vs 0.8590).
  Nothing clipped; loudest peak −3.16 dBFS.
- **consistency**: three renders of item 31 at one seed are **byte-identical
  with `instruct` on** — `bench/06/runs/drift/qwen3_tts_fq2/`. This is the
  engine whose task 05 note read "voice characteristics inconsistent from
  generation to generation" on the *vLLM-Omni* runtime; on this runtime the
  same seed reproduces bit for bit, emotion field included.

<!-- ENGINE NOTES: end -->
