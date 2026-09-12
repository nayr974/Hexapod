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
not as two events. And `words` is only emitted when asked for:
`word_timestamps` (`api.md:82`) defaults `false`, so **`speaker_diarization`
without `word_timestamps` has nowhere to put its answer.** Both flags are needed.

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
