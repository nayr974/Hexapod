# Results 301: the phantom survived 297, and the `speaker_1` label was never a demotion

**Serves `docs/architecture/personality.md` section 2.5 (Hearing).** Box: **gx10-1**, read-only
on the live store (`file:...hexapod.db?mode=ro`; `Store.open` never called, no restart, no knob,
nothing spoken or played). Brief: `docs/tasks/301-the-phantom-survived-297.md`. Raw and the
reader tool: `bench/301/` (`read.sh <section>`, `301-reads.txt`).

**Window.** Every count below is bounded `[2026-10-29T18:12:15.437Z, 2026-10-29T18:59:46Z]`,
the right bound read from this box's clock (`Etc/UTC`) in the call that produced the table. He
was in live conversation throughout and muted the robot at **18:56:51.345Z**
(`source='console'`, `robot_action`), so the window is closed at the mute in fact but is stated
at the measured bound. A count here is not a claim about any later minute.

**Per-source breakdown** (his are `source IN ('voice','web')`; `overheard` separate):
`voice`/user **14**, `(null)`/assistant **14**, `overheard`/user **1**. No `web` turns. One of
the 14 voice rows is the phantom, so **13 are his**.

## 1. Verdict

**The phantom's cause is NOT the unreset buffer.** 297 step 2 is in force and fired on this
very event, and the phantom came anyway. **Clip length was never the whole cause**: the
18:40:25.984Z turn's clip was **2.944 s**, twenty times under the 60 s cap, and by the VAD's own
numbers it contained **no speech at all**. The author is the second pass (Granite); the occasion
is **the unmute**, not a long clip.

Second, independent finding: **297's trim is inert whenever no `speech_start` fires inside the
clip's span**, and two turns inside this same conversation (18:51:26Z, 18:56:46Z) are back at the
**60 s cap with `second_pass_lead_s` 0.0 and `second_pass_truncated` 1** — the exact pre-297
occasion, live, with music playing. Section 4.

Third: **`speaker_1` on his real words is not a demotion and not new.** It is the raw engine
diarisation tag that **43 of his 45** voice turns since 2026-10-26T05:15Z already carry. The
anomaly is the phantom, which carried **no tag** and therefore rendered as **"you"**. Section 5.

## 2. 297 is in force, verified from the child and from rows, not from say-so

* Live brain: `uv run` wrapper pid **3966077**, the child holding the store **3966080**
  (`/home/ryan/Repos/Hexapod/.venv/bin/python3 .../bin/brain`, started 2026-10-29 17:50:42 UTC,
  cwd `/home/ryan/Repos/Hexapod`, 3 fds on `hexapod.db`).
* Bytecode: `brain/src/brain/gateway_voice/__pycache__/second_pass.cpython-312.pyc` mtime
  **2026-10-29T14:11:20.026Z**, newer than `second_pass.py` at 14:07:05.753Z. Unmarshalled, it
  carries `mark_onset`, `ONSET_PRE_ROLL_S`, `lead_s`, `_onset_marked`, `_drop_head` — all True.
* Rows: the two 297 fields exist on **16** `turn_marks` rows and nowhere else in the store
  (`json_type` control over every `turn_marks` row: **16 real**, 16 `null` on non-final rows,
  **13,715 with the key absent**). These 16 are their first rows ever, as the brief expected.
* The trim demonstrably works: **11 of 16** rows carry `lead_s > 0`, two of them at exactly
  **59.5** — a capped buffer trimmed to the 0.5 s pre-roll, which is the fix doing its whole job.

## 3. The 18:40:25Z event: the author and the occasion

One table, each row read in the call that quoted it (`bench/301/read.sh cut|marks|mute|admit`).

| quantity | the phantom (`turn_marks` 3569987) | his real words (3570014) |
|---|---|---|
| `turn_marks.ts` | 18:40:25.697Z | 18:40:27.886Z |
| `turns` row | id 12315, seq 10272, `role=user`, `source=voice`, 9 chars | id 12317, seq 10274, `voice`, 21 chars |
| `speaker` / `speaker_epoch` | **empty / empty** | `speaker_1` / `7742a22d` |
| `stt_source` | `second_pass` | `second_pass` |
| `streaming_chars` | **0** | 21 |
| `second_pass_chars` | **9** (`thank you`) | 21 |
| `texts_differ` | 1 | 1 |
| `second_pass_clip_s` | **2.944** | 2.176 |
| `second_pass_lead_s` | 0.0 | 0.0 |
| `second_pass_truncated` | 0 | 0 |
| `second_pass_ms` / model | 63.4 / `granite-speech-4.1-2b` | 101.9 / same |
| `anchor` / `anchor_ts` | `speech_end` / 18:40:22.819Z | `speech_end` / 18:40:27.075Z |
| `marks_ms` | `speech_end 0, commit 2592.9, stt_final 2813.4` — **no `first_partial`** | `first_partial -508.5, commit 512.0, stt_final 708.6` |
| `turn_cut.partial_chars` | **0** (partial is the empty string) | 15 (`Tell me a story`) |
| `turn_cut` VAD `prob` max, 48 frames | **0.0018** against `vad_threshold` **0.5** | **0.9972** |
| `turn_cut` `rms` max (unit scale) | **0.0133**, body ~0.002 | **0.2347** |
| `turn_admitted.speaker` / `.speaker_epoch` | **null / null** | `speaker_1` / `7742a22d` |

**The author is the second pass.** The streaming pass produced nothing — zero characters, an
empty partial, no `first_partial` mark — and Granite replaced that nothing with `thank you` in
63.4 ms. 297's own hypothesis ("the engine is the author; length is the occasion") is confirmed
on the author and **refuted on the occasion**.

**The occasion is the unmute.** From the console's own rows: `mute` at **18:18:30.111Z** with
volume 0; then volume 74 at **18:40:21.316Z**, **`unmute` at 18:40:22.706Z**, volume 32 at
18:40:23.566Z. The `speech_end` anchor is **18:40:22.819Z — 113 ms after the unmute**: the
first frames through a reopened mic raised a `speech_start`/`speech_end` transient, which marked
the onset on an all-but-empty buffer (hence `lead_s` 0.0 legitimately), the endpointer held and
committed at 18:40:25.41Z, and the 2.944 s between the unmute and the final went to Granite.

**Did the mic hear the music?** Only as the room floor. DIIV had been playing in the `Office`
zone since `roon_play_music` at **18:16:04.064Z** (`ok: true`, `action: Shuffle`), but
`mic.seconds` moved only **407.36 -> 410.368** (3.008 s) between the 18:18:37.744Z `audio_end`
row and the phantom's row — 3 s of microphone audio in 22 minutes, because the mic was muted.
The clip is 2.944 s of that 3.008 s. Its content is near-silence at RMS ~0.002 peaking 0.0133,
scored by Silero at a maximum of 0.0018. **Granite wrote a sentence over the room's noise floor.**

**Which branch, then.** 297's reset *is* firing on this path; the premise that failed is that the
occasion was length. A 2.944 s clip carrying no speech is enough. 297's own data already said so
and was read as a minor term: **7 of 314 clips under the cap carried the phantom**. Those 7 are
this fault, and they do not go away when the clip is short.

## 4. The trim is inert with no onset, and two live turns prove it

Every final `turn_marks` row the two fields have ever carried (`bench/301/read.sh marks`):

| ts | clip_s | lead_s | trunc | str_ch | sp_ch | mic_s |
|---|---|---|---|---|---|---|
| 18:12:02.616 | 2.26 | 17.388 | 0 | 32 | 32 | |
| 18:12:15.333 | 2.388 | 10.348 | 0 | 36 | 34 | |
| 18:14:56.065 | 1.908 | **59.5** | 0 | 11 | 13 | |
| 18:15:01.588 | 2.1 | 3.468 | 0 | 16 | 16 | |
| 18:15:36.055 | 2.132 | 32.3 | 0 | 19 | 17 | |
| 18:15:45.449 | 1.652 | 7.756 | 0 | 18 | 17 | |
| 18:15:56.484 | 1.204 | 9.868 | 0 | 5 | 8 | |
| 18:16:22.953 | 2.868 | 23.372 | 0 | 47 | 47 | |
| 18:17:40.680 | 2.708 | **59.5** | 0 | 46 | 40 | |
| 18:17:53.411 | 3.348 | 9.388 | 0 | 44 | 43 | |
| 18:18:27.493 | 2.292 | 31.82 | 0 | 15 | 13 | 404.736 |
| 18:18:32.468 | 2.752 | 0.0 | 0 | 38 | 42 | 407.36 |
| **18:40:25.697** | **2.944** | **0.0** | 0 | **0** | **9** | 410.368 |
| 18:40:27.886 | 2.176 | 0.0 | 0 | 21 | 21 | 412.544 |
| **18:51:26.052** | **60.0** | **0.0** | **1** | **5** | **22** | 1070.72 |
| **18:56:46.118** | **60.0** | **0.0** | **1** | **30** | **12** | 1390.784 |

`mark_onset` does `_drop_head(self._bytes - keep)` with `keep` = 0.5 s, and `_drop_head`
is the only writer of `lead_s`. So on a buffer at the cap the trim **must** record 59.5 — as
rows 3 and 9 do. **`clip_s` 60.0 with `lead_s` 0.0 is therefore only possible when
`mark_onset` never ran**, and that is the state of the last two rows in the table. The cause is
structural: `mark_onset` is called from one site, `session.py`'s `event.kind == "speech_start"`
branch, so a clip spanning no new VAD open is untrimmed and the pre-297 behaviour stands, exactly
as `UtteranceBuffer`'s docstring says it will ("WITH NO ONSET THE OLD BEHAVIOUR STANDS"). With
music playing and the mic open the VAD does not re-open per turn, and those are the two rows.

What it cost on those two rows, live, in his own conversation: at **18:51:26Z** Granite turned
5 streaming characters into **22** (`thank you. thank you.`), and at **18:56:46Z** it threw away
**18 of his 30 characters** and returned `thank you.`. Both are the 297 signature on a capped
clip, after 297.

**`second_pass_lead_s` 0.0 is two different facts and the row cannot tell them apart.**
`row_keys.py` warns that 0.0 means "the onset was marked and found nothing before it"; it also
reads 0.0 when no onset was marked at all. On the phantom's row it is the first; on the two 60 s
rows it is the second, and only `clip_s` discriminates. A reader that trusts `lead_s` alone to
mean "the fix fired" will be wrong on 2 of these 16 rows. This is the brief's "say which" and
the answer is: **both, in different rows.**

## 5. `speaker_1` is the engine's tag, not a person, and not a demotion

`turns.speaker` holds the raw diarisation id `gateway_voice/diarization.py` reduces from the
engine's per-word tags. `diarization.py`'s own header is explicit that across an utterance
boundary the numbering "cannot be relied on", and nothing downstream assumes it can. The console
renders it directly: `console/index.html:1742`, `(row.speaker || "you")`.

So the console's two labels say only this: **a turn with no diarisation tag renders as "you"; a
tagged turn renders as the raw `speaker_N`.**

* **43 of his 45** `source IN ('voice','web')` turns since 2026-10-26T05:15Z carry `speaker_1`;
  1 carries `speaker_2`; **1** carries no tag — and that one is the phantom. All-time control
  over the same predicate: 2,080 `speaker_1`, 82 `speaker_2`, 1 `speaker_3`, 2,549 untagged.
  `overheard` separately in the same window: 333 `speaker_1`, 23 `speaker_2`, 63 untagged.
* So **he had been rendered `speaker_1` for every voice turn of this session already** — 18:12,
  18:15, 18:17, 18:18 — and the phantom did not take his tag. There was no epoch race: both the
  phantom and his words sat in epoch `7742a22d`, and the phantom carried **no** epoch, because
  it carried no diarised words. `turn_admitted` for it reads `speaker: null, speaker_epoch: null`.
  **No `stt_diarization` row exists anywhere in his window** (all-time control: 609), which is
  itself consistent — the reduction writes nothing when the engine tags nothing.
* **The brain knew it was him.** `speaker_bindings` row `7742a22d:10274:speaker_1` — the binding
  for the very turn the console called a stranger — reads `name='Ryan'`, `face_id=450ed9`,
  `confidence=0.982`, `bound_by='face'`, written by `brain.turn` at 18:40:27.981Z. Nine more
  bindings in this epoch, all `Ryan`, all by face, 0.862–0.991. The robot's own reply used
  `[LOOK:ryan]`.

**So the real defect in the label is the console's, and it is task 163's default in its fourth
site, inverted.** 163 found `row.speaker || "you"` attributing to Ryan everything it did not
recognise. Here that default gave **Ryan's own label to the phantom** (untagged, so "you") while
his real words got the engine's raw integer, because the chat panel never consults
`speaker_bindings`, which held his name at that exact `turn_seq`. The label that moved is not
evidence about who spoke; it is evidence that the renderer has two sources of truth and reads the
weaker one.

**What the robot did with "tell me a story robot"**: it answered. `turns` 12318, seq 10275,
`role=assistant`, 18:40:34.840Z, run `r253a58b883fe`, the hermit-crab story, 440 chars. The
phantom was answered too: 12316 at 18:40:27.758Z, "Anytime. Enjoy the music.",
`speech_outcome='cancelled'`, `spoken_ms=0`, `chunks=1` — cancelled by his real words arriving
223 ms later, so he heard part of a reply to a sentence he never said.

## 6. What a fix would have to change — a reading for the next brief, not built here

Three separate changes, in the order their evidence is strongest. None is made in this brief.

1. **The second pass must not be allowed to invent a turn.** The discriminator is already on the
   rows: `streaming_chars == 0` with `turn_cut.prob` max 0.0018 against a 0.5 threshold. A clause
   that refuses to *replace* the streaming text when the streaming pass returned nothing and the
   VAD never scored a frame over threshold would have dropped this turn and cost nothing else —
   the other 15 rows all have `streaming_chars > 0`. This is the one that fixes the reported fault.
2. **`mark_onset` needs a second driver, or the clip needs a left bound that does not depend on a
   VAD edge.** Two of 16 live rows are at the 60 s cap untrimmed. 297's `0 of 35` fixture result
   stands for clips where an onset exists; it is silent about clips where none does, and the
   fixture set could not have shown this.
3. **The console should render the binding, not the tag** — `speaker_bindings` by
   `<epoch>:<turn_seq>:<speaker_N>` already holds `Ryan` at 0.982 — and should stop rendering an
   untagged voice turn as "you". That one change would have made this event legible at a glance:
   the phantom would have shown as untagged and his words as Ryan.

## 7. What is ABSENT, and corrections of my own

* **ABSENT, not zero:** no `stt_diarization` row in the window (609 all-time); no `body.speaker`
  row between 18:39:00Z and 18:40:40.307Z, so **whether the robot was still audibly speaking at
  18:40:25Z is not answered by a row** — the nearest row is at 18:40:40.307Z and reports the
  *later* reply (`samples_out` 188,416, `played_s` 11.776, `end_reason` `drained`). The brief
  asked for `samples_out` at 18:40:25Z and the store does not carry it; what stands in its place
  is the volume/mute trail and `pcm_seconds` 0.0 on both rows.
* **ABSENT:** no `second_pass_*` value for any turn before 18:12:02.616Z — 13,715 `turn_marks`
  rows do not carry the keys. The earlier all-time zero gx10-2 cited was a correct reading of an
  absent subject and is not evidence about today; it is not cited as such anywhere above.
* **A premise of the brief I could not confirm and did not assume:** the brief said 297 had been
  in force "since 17:24:00.822Z on brain child 3952667". The child holding the store now is
  **3966080**, started 17:50:42 UTC, and the bytecode that proves the code is dated **14:11:20Z**.
  I verified the fix against *this* child and the rows, which is what the brief asked for, and I
  make no claim about 3952667, which is gone.
* Two `swallowed_exception` rows sit either side of the event (18:39:59.883Z and 18:41:26.291Z),
  both `site=history.reseal`, `exc_type=StaleAlignmentError`, `exc_sha8=b0bb5b4a`. They bracket
  the event rather than fall inside it and I did not pursue them; they are noted so a later reader
  does not have to rediscover them.
* `gateway_voice/gates.py` is the **barge** gate, not the admission gate the brief's step 2
  pointed at; admission is `brain/turn/gates.py` and its row is `turn_admitted`. The step's
  streaming-pass branch did not apply, so no gate clause is argued here.

## 8. Section 2.5's audit row

Moved by this results file: the row's "THE CLIP MOVED BY 297 STEP 2 ... IN THE TREE and NOT YET
LIVE" clause is superseded as LIVE, and its "cured 14 of 14" clause is annotated with the live
refutation. The earlier dated text is appended to, never rewritten.
