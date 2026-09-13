# Task 34 results: the reverse channel, the Pi switch, one person row, and the speaker tag

Brief: `docs/tasks/34-reverse-channel-pi-switch-speaker-tag.md`.


## gx10-2 (the speech box)

### Part D.1 — how the STT service exposes diarization on the realtime path

Read-only, 2026-09-12T22:11Z. Nothing started, stopped or configured. Sources are
the shipped docs and the binary's own strings, both under
`/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13`.

**The switch is one `session.update` field.** `docs/api.md:83`, verbatim:

> | `speaker_diarization` | bool | `false` | tag words with speakers; requires a loaded diarizer |

It is sent in the single optional `session.update` event, which `api.md:67-68`
says is **"rejected once audio has started"** — so diarization is a per-session
decision made before the first frame, not something that can be turned on
mid-stream. The neighbouring field is documented as inert:

> | `max_speaker_count` | int | ignored | deprecated compatibility field; Sortformer v2 supports up to four speakers |

The non-realtime route spells the same switch differently — `api.md:48` has
`diarization` (not `speaker_diarization`) for `POST /v1/audio/transcriptions`,
and adds a second precondition: **"requires `verbose_json` and a diarizer
model"**. Two names for one feature on two routes; the realtime path wants
`speaker_diarization`.

**The speaker id rides on each word, not on the event.** `api.md:60-61`:

> `duration`, and `words[]` (`word`, `start`, `end`, `confidence`, and `speaker`
> when diarization is on)

So on `conversation.item.input_audio_transcription.completed` the id is
`words[i].speaker`. **There is no transcript-level speaker field**, which means a
final spanning two speakers is reported as one final with mixed per-word tags,
not as two events.

> **Corrected 2026-09-12T22:20Z — `word_timestamps` is NOT required.** This
> paragraph first concluded that because `words` is "emitted when requested" and
> `word_timestamps` (`api.md:82`) defaults `false`, both flags were needed. That
> was an inference from two doc lines, and the docs say otherwise elsewhere:
> `asr/customization.md:51`, of diarization, **"Word timestamps are enabled
> automatically."** Tested live against the running service with
> `word_timestamps` deliberately omitted from `session.update`
> (`diar_ttfb_no_word_timestamps.py`): **75 words returned, all 75 carrying a
> speaker.** One flag is enough. The claim was stated more firmly than the
> evidence and is withdrawn before D.2 could build on it.

Ids are **1-based** on the file route (`api.md:171`, `POST /v1/audio/diarizations`
returns `{"segments": [{"start", "end", "speaker"}]}` with "1-based speaker ids").
The binary's RTTM writer emits `speaker_%d`. The realtime path's numbering is not
documented separately.

### There is no epoch and no change signal in the engine

This is the part the brief most needs and the answer is negative. The engine's
entire realtime event vocabulary, from the binary's strings:

    session.created   session.update   session.updated
    input_audio_buffer.append  .commit  .committed  .clear  .cleared
    conversation.item.input_audio_transcription.delta   .completed
    response.cancel

**Eleven events, none of them a speaker change.** And `speaker_epoch` **does not
appear anywhere in the engine** — not in its docs, not in its strings, which carry
only `speaker`, `speaker_diarization` and the RTTM line. Searching the engine docs
for change/epoch/renumber/reconnect returns nothing.

**`speaker_epoch` is the gateway's invention, not the engine's**, and
`docs/rules/voice-gateway.md:216` says so and says why:

> `secrets.token_hex(4)` at session start and on every diarizer reconnect;
> emitted on `final` and `turn_end` … "ids renumber from speaker_0 … Alison
> arrives as speaker_0 and inherits the old speaker_0→Ryan binding"

So the engine renumbers from zero on every reconnect and offers nothing to detect
that it has done so; the epoch exists on gx10-1 precisely to make the engine's
ids safe to bind against. **Anything in this slice that treats `speaker_epoch` as
a value the STT service supplies will be reading a field the service has never
heard of.** The unit's own note says "the contract says the `speaker` and
`speaker_epoch` fields are null" — that is the *gateway's* contract; the engine
has one of those two fields and not the other.

### Diarization is not available on this box as it stands

| precondition | state |
|---|---|
| feature compiled in | **yes** — `doctor` reports `diarization` (unit line 42) |
| `--diar-model` on the running service | **no** (unit line 376: "no `--diar-model`… this unit is ASR and nothing else") |
| a diarizer model on disk | **no** — `find … -iname '*diar*'` under `models/` returns nothing; only `nemotron-speech-streaming-en-0.6b` and `parakeet-tdt-0.6b-v3` are present |
| pullable | **yes** — `diar_streaming_sortformer_4spk-v2` is indexed (unit line 481) |

So `speaker_diarization: true` today would meet "requires a loaded diarizer" with
no diarizer loaded. Turning it on needs a model pull and a **restart of a service
in Ryan's live speech path** — not a read, and not mine to do.

### The cost is NOT on record

Asked for: first-token time with diarization on against off. **No such figure
exists for this box.** Task 04's bakeoff names the feature three times
(`04-stt-bakeoff.md:2016-2024`) and measures it nowhere; its diarizer notes are
about *building* on arm64, not about latency. Task 09's deploy and task 10's
latency work both carry diarization only as absent — task 10 has a test named
`test_final_carries_no_diarization_fields`, which asserts the absence rather than
timing the presence.

**So gx10-1 measures it with task 04's instrument through the gateway**, as the
brief provides for. Two things worth carrying into that measurement from here:

1. **it needs `word_timestamps` as well**, or the diarizer's output has nowhere to
   land and an "on" arm would differ from "off" only by the diarizer's compute;
2. **a second model loads into a GPU already holding 28.9 GiB across three
   engines** (Tier B 21,400 MiB, TTS 5,953, STT 1,110 — `nvidia-smi
   --query-compute-apps`), and the speech path saturates that GPU for ~58 % of the
   time it is speaking. A diarization cost measured on an idle box is not the cost
   it will have beside the voice.

### Part D.1b — enabling diarization, and measuring what it costs

2026-09-12, 22:12Z–22:20Z. Authorised by the planning session under Ryan's
standing word for announced short outages. **The robot was deaf 27.7 s in total,
across two restarts, and the first of the two bought nothing.**

#### Everything provable before the outage, proven before it

| precondition | how |
|---|---|
| `--diar-model` exists | `serve --help`: "Optional Sortformer path or indexed model" |
| model on disk | 140.3 MiB pulled, size and SHA-256 verified by the puller, `.verified` written |
| in the tree the service searches | see below — the first pull went elsewhere |
| unit edit safe | `systemd-analyze --user verify` silent |
| the way back | the previous `ExecStart`, one line removed; backup in scratch, diff in the commit |
| a baseline | OFF arm measured on the **pre-load** service |

**Three things the brief's plan did not anticipate, all resolved without an
outage:**

1. **No conversion was needed.** `asr/models.md:154` documents a `convert_model.py`
   route and that script is **not on this box**; the index delivers a ready
   `q8_0.gguf`, so the pull alone sufficed. Trusting the doc's route would have
   produced a "blocked" report.
2. **The first pull landed in the wrong tree** — `~/.cache/nemo-speech/models/`,
   while the unit sets `NEMO_SPEECH_MODEL_DIR=/home/ryan/build/nemo-speech/models`.
   Re-pulled with that variable set. Disk reads **164 G avail / 82 % before and
   after**: 140 MiB is below `df -h`'s resolution, so the honest statement is *no
   measurable change*, not *no change*.
3. **`nvidia-smi` cannot report board memory on GB10** (`[N/A]`, "Not Supported"),
   but **`nemo-speech doctor --json` can.** That became the before/after
   instrument.

#### The first restart achieved nothing, and systemd said so

`systemctl --user restart` printed:

    Warning: The unit file ... changed on disk. Run 'systemctl --user daemon-reload'

**and this box read past it.** systemd restarted its *cached* unit, so the new
process carried the old `ExecStart` — confirmed from `/proc/<pid>/cmdline`, where
`--diar-model` was **absent**. The service came back healthy and transcribing in
**14.0 s**; it simply ran the old configuration.

**Every other instance of this pattern tonight and last night was an instrument
asserting something false. Here the report was accurate and was ignored.** What
caught it was checking argv instead of trusting `active` — and note that
`systemctl status` says "in sync" once the restart has re-stat'd the file, so
**the warning appears exactly once and then is gone.**

Before reloading: `daemon-reload` re-reads every user unit, which is why task 22
avoided it. Only three user services exist here and **only the STT unit differed
from systemd's cache**, so the reload changed one definition and left the two live
engines' untouched.

    restart 1 (no reload, no effect)   14.0 s deaf
    daemon-reload, restart 2           13.7 s deaf
    total                              27.7 s

Readiness was a **real transcription** both times, not `/health`. The engine's own
log is the cleanest proof the flag took:

    first start:   [asr] model=....q8_0.gguf head=rnnt backend=CUDA0
    second start:  [asr] model=....q8_0.gguf head=rnnt backend=CUDA0 diarization=on

The gateway reconnected on its own: one established connection to `:18801` from
`192.168.200.1` afterwards. Whether the brain *logged* the reconnect is gx10-1's
to confirm; what this box can say is that the socket is back.

#### `--diar-model` does configure the ASR path — the open risk closed well

D.1 flagged that `server.md:37-38` distinguishes standalone `diar.*` from
**`asr.diar.*`** ("use `asr.diar.*` to add speaker labels to ASR results") and
that `--diar-model`'s target was undocumented — so the outage might have bought
only `/v1/audio/diarizations`. **It did not: `speaker_diarization: true` on the
realtime WebSocket returned 75 of 75 words carrying a `speaker`.** No second flag,
and no second outage.

#### The cost: indistinguishable at n=3

Same clip throughout (`bench/05/ref/ref-librispeech-5105.wav`, 16 kHz mono,
29.14 s), fed unpaced so the number is engine latency rather than clip duration.
**Time to first partial**, which is the "first token" asked for:

| arm | runs (ms) | median | mean |
|---|---|---:|---:|
| OFF, pre-load (no diarizer in the process) | 25.4, 25.2, 31.8 | 25.4 | 27.5 |
| OFF, post-load (diarizer loaded, flag off) | 33.7, 27.9, 28.2 | 28.2 | 29.9 |
| **ON** (`speaker_diarization: true`) | 29.5, 28.8, 28.2 | **28.8** | **28.8** |

    ON - OFF on the same build: median +0.6 ms, mean -1.1 ms, pooled SE 1.57 -> 0.70 SE
    within-arm spread 5.8 ms and 1.3 ms, both larger than the difference

**Indistinguishable at n=3, with a detection floor of roughly 3 ms** — and that
floor is this box's instrument over these three runs, not a portable number.
Diarization does not move time-to-first-partial on this engine.

**GPU cost of the model, which is the real cost:**

    STT process   1,110 MiB -> 1,320 MiB   (+210 MiB)
    board free    71.35 GiB -> 70.92 GiB   (doctor --json; nvidia-smi gives N/A)

210 MiB resident for a 140 MiB artefact, on a GPU already holding 28.9 GiB across
three engines.

#### What this does not cover

One speaker in the clip, so every tag is the same id — **nothing here tests
whether two speakers separate correctly**, which is the thing task 32's binder
actually needs. One clip, three runs, an idle box. The `speaker_epoch` finding
from D.1 is unchanged: the engine still has no epoch and no change signal, so ids
renumber on reconnect and the gateway must keep minting its own.

### Part D.1c — two speakers: do they separate, how are ids assigned, what does a mixed final look like

2026-09-12T22:23Z. One request each, no outage, diarization already live from D.1b.

**The clips.** No two-speaker recording existed, so two were built from task 05's
verification refs, whose identities that task established: `ref-librispeech-5105.wav`
is speaker **5105** and `other-7021.wav` is speaker **7021**, and results 05 puts
their cosine similarity at **0.1424 — the floor of its own scale**, i.e. about as
acoustically distinct as two voices get. So this is the *easy* case, which is the
right first one. Concatenated with 0.5 s of silence between, in **both orders**,
because order is the control.

    two-speakers-5105-then-7021.wav   39.95 s
    two-speakers-7021-then-5105.wav   39.95 s

#### They separate, cleanly

| clip | runs | ids | words |
|---|---:|---|---|
| 5105 then 7021 | **2** | 1 then 2 | 75 then 26 |
| 7021 then 5105 | **2** | 1 then 2 | 26 then 75 |

**Exactly two contiguous runs in each, no interleaving**, on a 40-second clip with
101 words.

#### The ids are 1-based and POSITIONAL, not identity-bearing

Planning asked whether they are "0 and 1 in order of first speech". **They are 1
and 2**, and the reversed clip is the proof that they are positional:

    clip A (5105 first):  speaker 1 = 5105 (75 words),  speaker 2 = 7021 (26 words)
    clip B (7021 first):  speaker 1 = 7021 (26 words),  speaker 2 = 5105 (75 words)

**The same two voices, ids swapped, because the order of first speech changed.**
So an id means "the nth voice to speak in this session" and carries no identity
across sessions or reconnects. **This is the empirical basis for the gateway's
`speaker_epoch`** — D.1 found the field exists only on gx10-1 and that
`voice-gateway.md:216` justifies it by ids renumbering; this is that renumbering
demonstrated rather than cited.

#### The shape of a mixed final, for D.2's reduce rule

    final keys:  audio_processed, event_id, transcript, type, words
    word keys:   confidence, end, speaker, start, word

**One final for the whole 40 s, not one per speaker**, and **no transcript-level
speaker field** — confirming D.1 from the wire rather than the docs. So a reduce
rule has only the per-word tags to work from.

**The boundary is exact at word granularity: zero misattributed words in either
order.**

    clip A, true change 29.64 s
      28.32-30.80  speaker 1  'amphitheatre.'     <- last of 5105
      30.72-30.80  speaker 2  'So'                <- first of 7021
    clip B, true change 10.81 s
      10.72-10.80  speaker 1  'there'             <- last of 7021
      11.60-11.68  speaker 2  'to'                <- first of 5105

No word that *starts* after the true change is tagged to the earlier speaker, in
either clip. One caution on reading the timestamps: clip A's last speaker-1 word
has `end` 30.80, which is 1.16 s past the true change — that is a long final
word's span running into the silence, **not** a misattribution, since its `start`
(28.32) is correctly before the change. **A reduce rule keyed on word `end` would
see an overlap that is not there; one keyed on `start` would not.**

#### What this still does not cover

Two voices at the floor of a similarity scale, not two similar ones; no overlap
(the speakers take turns with silence between, where Ryan and a second person in
a room would interrupt); a clean 16 kHz file, not a live mic; and 4 speakers is
Sortformer v2's documented ceiling, untested here. **"They separate" is
established for the easy case and should not be read further than that.**

### Part D.1d — the numbering restarts per commit, and that is a second fault

2026-09-13T05:21Z. Read-only, one session per run, no outage. Asked for because
Ryan's turn and another person's turn both came back tagged `speaker_1`, which
D.1c could not explain: D.1c had put both voices inside **one** commit.

**Three runs, one session each, diarization on:**

| run | commit 1 | commit 2 |
|---|---|---|
| 1 | 5105 → 75 words, **all speaker 1** | 7021 → 26 words, **all speaker 1** |
| 2 | 7021 → 26 words, **all speaker 1** | 5105 → 75 words, **all speaker 1** |
| 3 | 7021 → 26 words, **all speaker 1** | 5105+7021 → **speaker 1 ×75, then speaker 2 ×26** |

**Two different voices, two commits, one session, one epoch — both `speaker_1`.
Three times, including reversed order.** Ryan's symptom, reproduced on a bench.

**Run 3 settles the mechanism.** In commit 2 the voice that *was* speaker 1 in
commit 1 (7021) returns as **speaker 2**, while 5105 — absent from commit 1 — is
**speaker 1**. So the id is assigned **by order of first speech within that
commit, with no memory of the previous commit.** `asr.diar.spkcache` (160 frames)
does not survive a commit boundary.

#### The corrected model

    within one commit   ids 1, 2, … by order of first speech; boundary exact on word start
    across commits      numbering RESTARTS at 1 -- no identity carried, same epoch or not
    across sessions     no identity carried (D.1c's reversed-clip control)

**An id is meaningful only inside one utterance.**

#### Two faults, not one

The planning session read its own rows — *"the other person's turn tagged
`speaker_2` with 27 words against Ryan's 3 **in the same utterance**"* — as showing
the numbering had not restarted, and attributed the symptom to the gateway's
reduce rule treating any multi-voice turn as a split.

**Those rows and these runs do not disagree; they are about different cases.** A
single utterance containing two voices separates correctly — that is D.1c, and it
is run 3's second commit. **The rows contain no instance of the cross-commit
case**, so they cannot speak to it, and *"the numbering did not restart"* is true
of that sample and false in general.

**The consequence is the part that matters.** If bindings key on `(epoch, id)` and
the epoch changes only on diarizer reconnect, then **two different people speaking
in two consecutive turns are both `(epoch, 1)`**, and the binder gives the second
person the first person's name. That is task 32's failure mode and it is not
reachable by fixing a reduce rule. The reduce rule may also be wrong — the rows
show it — but these are two faults and only one of them is in the gateway.

#### The docs say nothing either way

`asr/customization.md` and `asr/configuration.md` were searched for any tie
between diarizer state and commits: **nothing**. The speaker cache is
configurable (`asr.diar.spkcache` 160 frames, `asr.diar.update_period` 80) and its
lifetime is undocumented. So this is behaviour that had to be measured rather than
read, and the measurement says it does not span a commit.

Probe: `bench/34/gx10-2/diar_two_commits.py`, which also reports whether the
second commit is accepted at all — `api.md:67-68` says a session "finish[es] with
`input_audio_buffer.commit`" and the vendor's playground closes the socket on
`committed`, so a refusal would itself have been the answer. It is accepted: two
`.completed` events arrive on one socket.

### Part D.1e — "utterance-positional" had two readings; the stronger one holds

2026-09-13T05:23Z. Read-only, unasked, because D.1d left an ambiguity that the
corrected claim in this file depends on and nothing run so far distinguished.

**The ambiguity.** *Utterance-positional* can mean either:

    (a) the id tracks IDENTITY within the utterance  -> A-B-A yields 1, 2, 1
    (b) the id counts SWITCHES                       -> A-B-A yields 1, 2, 3

D.1c and D.1d's run 3 each contained **one** switch, so both are consistent with
either reading. Under (b), even within-utterance reduction would be unsafe and
D.2's key would still be wrong.

**Tested with an A-B-A clip** — 10 s of 5105, 0.5 s silence, 8 s of 7021, 0.5 s
silence, 10 s of 5105 again, as one commit:

    speaker 1   26 words    0.64-11.76 s   'To the surprise of all, and especially …'
    speaker 2   22 words   11.68-18.88 s   'So saying, she led the way on …'
    speaker 1   26 words   19.68-28.64 s   'to the surprise of all. And especially …'

    3 runs, 2 distinct ids

**Reading (a). The returning voice gets its original id back.** So within one
commit the id is a **stable identity handle**, not a switch counter — the speaker
cache works *within* a commit and resets *at* one. Three runs, two ids.

**This strengthens the corrected claim rather than qualifying it:**
within-utterance reduction is safe, a voice that speaks twice in one utterance is
one speaker and not two, and the only thing that does not survive is the commit
boundary. Which is exactly where D.2 now puts the key.

### Part D.1f/g — the gap hypothesis is refuted, and the real cause is a leading sliver

2026-09-13T05:26–05:31Z. Read-only, no outage.

#### The gap does not matter, and neither does how many speakers were established

The planning session's hypothesis was that the speaker cache survives a short gap
between commits and not a long one. **Tested as a grid rather than a line**,
because gx10-1's observation and D.1d's differed in a second way — how many
speakers existed when the second commit landed — and testing the gap alone would
have left that untested:

| gap | arm A: commit1 = A+B, commit2 = B alone | arm B: commit1 = A alone, commit2 = B alone |
|---:|---|---|
| 0 s | `[1,2]` then `[1]` → **reset** | `[1]` then `[1]` → **reset** |
| 1 s | `[1,2]` then `[1]` → **reset** | `[1]` then `[1]` → **reset** |
| 3 s | `[1,2]` then `[1]` → **reset** | `[1]` then `[1]` → **reset** |
| 10 s | `[1,2]` then `[1]` → **reset** | `[1]` then `[1]` → **reset** |
| 30 s | `[1,2]` then `[1]` → **reset** | `[1]` then `[1]` → **reset** |

**Ten runs, every one a reset.** Arm A is the discriminating read: "B stays 2"
cannot be produced by a reset, and it never happened. **The gap is not the
variable and neither is the established-speaker count.**

#### And the engine emits no final without a commit

If the commit is what resets, perhaps the gateway does not commit between turns.
Tested: voice A, then 3 s of silence frames, then voice B, then silence, **no
`commit` at any point, `endpointing_ms: 800`**. Result: **zero finals.** The engine
finalises only on commit — consistent with the unit running **no `--vad-model`**
("No VAD", unit line 480+), which plausibly leaves `endpointing_ms` inert. So the
gateway must be committing per turn, and the cache must be resetting per turn.

#### The resolution: a leading sliver of the previous voice

If every commit renumbers from 1, a lone turn can only be tagged `speaker_2` when
**its own audio begins with another voice.** Tested by prepending slivers of 5105
to all of 7021, one commit each:

| leading sliver | result |
|---|---|
| 100 ms | one run, `[1]` — the sliver is below the threshold to be heard at all |
| 300 ms | one run, `[1]` — same |
| **1000 ms** | **speaker 1 × 3 words ("To the surprise"), speaker 2 × 26 words** |

**gx10-1's rows read: "the other person's turn tagged `speaker_2` with 27 words
against Ryan's 3 in the same utterance."** The bench reproduces **3 words against
26** from a one-second leading fragment. That is the same shape to the word count.

**So the 13 lone turns carrying `speaker_2` are turns whose committed audio
includes roughly a second of the previous speaker, and the one carrying
`speaker_3` carries two such fragments.** Nothing is wrong with the diarizer, and
nothing about it survives a commit: **the fault is in what audio the gateway puts
inside each commit.** That is gx10-1's turn windowing, and it is a third fault
distinct from both the reduce rule and the per-commit renumbering.

It also explains why the symptom looks like a conversation: a turn that begins
with someone else's tail is *correctly* reported as containing two speakers, and a
reduce rule that takes the majority would get the right answer while a rule that
takes the first tag would get the wrong one — **which is the same `start`-versus-`end`
class of error as D.1c's word boundary, one level up.**

#### The model, now complete

    within one commit   ids 1, 2, … by order of first speech; stable (A-B-A -> 1,2,1)
    across commits      ALWAYS restart at 1 -- at every gap 0-30 s, regardless of
                        how many speakers were established
    no commit           no final at all; this engine has no VAD loaded
    a lone turn tagged 2  means its audio began with ~1 s of another voice

### Part D.1h — the wordless seat is real, and it is the robot's own voice

2026-09-13T05:33Z. Read-only, one TTS synthesis and six STT probes, no outage.

gx10-1's 13 rows are **lone by id and still `speaker_2`** — no speaker-1 words at
all — which the 1 s speech sliver of D.1g does not reproduce, since that always
yields 3 words for speaker 1. So the question was whether the diarizer will seat a
speaker for audio that produces **no word of its own**.

**Attenuated speech does not do it.** 1 s of 5105 at −12, −20, −30 and −40 dB
(RMS 490 down to 20, i.e. −64 dBFS) **still gives 3 words** — "To the surprise" —
and still seats speaker 1. The ASR is far more robust to level than expected.

**White noise does not do it either.** 1 s at RMS 115 and RMS 35 gives **one** run:
the real voice as speaker 1. Noise seats nothing.

**Real TTS output at echo-residue level does it exactly.** A 0.96 s synthesis of
`"Ryan."` from this box's own TTS engine, prepended to 7021 at three levels:

| leading fragment | result |
|---|---|
| TTS at 0 dB (RMS 1446) | speaker 1 × **1 word** "Brian.", speaker 2 × 26 |
| TTS at −20 dB (RMS 145) | speaker 1 × **1 word** "Ryan,", speaker 2 × 26 |
| **TTS at −35 dB (RMS 26)** | **one run: speaker 2 × 27 words, NO speaker 1** |

**At −35 dB the numbering starts at 2.** The transcript is *"Ryan so saying she led
the way…"* — the TTS word survives into the text but is attributed to **speaker 2**
along with the human's, while **id 1 has been consumed by audio that contributed no
word.** 27 words, lone by id, speaker 2.

**gx10-1's rows read "speaker_2 with 27 words."** This is 27 words, all speaker 2,
no speaker 1. The match is exact.

**So the mechanism is that speech-like audio too degraded for the recogniser still
seats the first diarizer slot**, silently taking id 1 and pushing the human to 2.
Not a diarizer fault, not a gap, not the reduce rule.

> **Corrected 2026-09-13T05:36Z — the source is NOT the robot's own voice.** This
> paragraph first read *"the mechanism is the robot hearing itself"* and named the
> TTS echo as the cause. gx10-1 then measured each of the 14 lone
> non-`speaker_1` turns against the last `tts_trace`: **13 sit between one and
> thirty-six minutes after the robot last spoke**, so its own voice is excluded as
> the room's source for all but one.
>
> **The mechanism stands; the source was mine to leave open and I closed it.** The
> TTS clip was used because it was the suggested way to reach echo-residue *level*,
> and the level is what matters — I let the source travel with it. Two paragraphs
> later this same section says the bench "does not establish that this is what
> happened in Ryan's room", and then the headline said it anyway. **A correct
> observation, a plausible cause, and a conclusion one step past the evidence** —
> the shape this pair of boxes has now caught nine or ten times, and the TTS
> engine's own output was a more seductive cause than most because it produced the
> signature exactly.
>
> **The live source is open**: faint speech from something the Pi's echo
> cancellation does not touch and which never opened a turn of its own — the far
> end of a phone call, a person elsewhere in the house, a television. All fit the
> bench result, which is about level and speech-likeness and says nothing about
> whose voice it is.

#### What this does and does not establish

It establishes that **a wordless seat exists**, and that the audio which produces it
is **speech-like but too degraded to recognise** — TTS residue at −35 dB does it
where clean speech attenuated to −64 dBFS does not (still 3 words) and where noise
does not (seats nothing). **The threshold is bracketed only between −20 dB (1 word,
id 1) and −35 dB (0 words, id skipped)**, on one phrase, one synthetic voice, one
clip.

**It establishes nothing about whose voice.** The clip is TTS because TTS was the
suggested route to that *level*; the result turns on level and speech-likeness, not
on the speaker. gx10-1's timing excludes the robot for 13 of the 14 live rows.

**The two halves, and neither box could produce both:** this bench has the
mechanism and no access to the room; gx10-1 has the room and could not make a
wordless seat to look for. The mechanism needed the engine; the exclusion needed
the ledger.

#### The design depends on none of this

The binding key is `epoch:turn_seq:speaker`, bindings do not outlive their
utterance, and the face is the durable anchor. **Every finding in D.1f, D.1g and
D.1h is about why a row looked wrong, not about whether the key is right.** The key
was already correct before any of it, and remains so: a turn whose id-1 slot was
taken by an echo is still one turn with one `turn_seq`, and the face still says who
it was.

#### D.1 closing summary: three faults, one design unaffected

| # | fault | where | evidence |
|---|---|---|---|
| 1 | reduce rule treats any multi-voice turn as a split | gateway | gx10-1's rows |
| 2 | ids renumber from 1 at every commit — at gaps 0–30 s, one or two speakers established | engine, by design | this bench, D.1d/D.1f, 10 runs |
| 3 | a **wordless seat**: faint speech-like audio takes id 1 and pushes the human to 2 | the room, reaching the mic | this bench, D.1h; the live source open, the robot excluded by gx10-1's timing for 13 of 14 |

**The fix for 3 is Pi-side or in the gateway's turn windowing** — not on gx10-2,
and not in the engine, which is behaving correctly in every measurement here.

**And the design depends on none of the three.** The binding key is
`epoch:turn_seq:speaker`, bindings do not outlive their utterance, and the face is
the durable anchor. A turn whose id-1 slot was taken by a television is still one
turn with one `turn_seq`, and the face still says who spoke. Every finding in D.1f,
D.1g and D.1h explains why a row *looked* wrong; none of them moves the key.
