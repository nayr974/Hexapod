# Task 47: the transcriber cutting the end of an utterance

**Boxes:** gx10-1 (the voice gateway and the turn's marks) and gx10-2 (the STT
service). **Raw:** `bench/47/gx10-1/`. **Opened** 2026-09-19 04:08Z.

## What Ryan said

2026-09-19, relayed through the planning session, verbatim:

> *"I think the transcriber is cutting off the last half second or second of
> audio sometimes"*

## Scope

A read. **Nothing is changed by this task** — it decides what the next brief is
about. Population: Ryan's voice turns since **body 0.8.0 went live at
2026-09-18T16:32Z**, plus tonight's. Session `reachy`, with `reachy-iv` reported
separately and **never pooled with it**; turns before and after 16:32Z are never
pooled without saying so.

## The four candidates, to be ranked by what the rows show

1. An **endpoint firing on a within-utterance pause**.
2. A **final taken before the STT's last chunk**.
3. **Audio after `eos` dropped at the gateway.**
4. **The shell's capture** — body 0.8.0, live 16:32Z, the one change that could
   have introduced it.

## The reads

* **The cut, measured**: words present in the last partial and absent from the
  final. If partials are not retained, that is the finding.
* **Which of `docs/rules/voice-gateway.md`'s six turn-end paths fired**, per turn,
  with the `eos` → `final` gap. *A path that takes the final early is a different
  defect from one that waits.*
* **Post-`eos` audio**: did audio keep arriving after the final was taken, and was
  it forwarded to the STT or dropped — bytes and frames either side of the stamp.
* **The shape of the loss**: mid-word, or a lost short trailing word. These
  implicate different stages. Three examples quoted with their `run_id`s.

## A boundary, stated so the result is read correctly

**The live STT configuration on gx10-2 is not readable from gx10-1**: this
session's standing constraint is that no worker touches gx10-2 — no ssh, no HTTP,
no metrics scrape. Any endpointing or trailing-silence values cited in the gx10-1
sections below are **documentation, not measurements of the running process**, and
are labelled as such wherever they appear.

**Until gx10-2's section lands, candidate 1 can be neither confirmed nor ruled out
from this box**, and no gx10-1 section may claim otherwise.

## gx10-2: the STT's live configuration

Read-only, 2026-09-19T04:08–04:14Z from this box's `date -u` (the box is UTC;
local PDT is −0700). Nothing was started, stopped, restarted or configured. The
service has been running unchanged since 2026-09-14 23:11:18 PDT.

### The finding first: this engine does not cut the tail, and it cannot end a turn

**Measured, not inferred.** Same clip (`bench/05/ref/other-7021.wav`, 10.31 s),
same session settings, three tail treatments, two runs each
(`bench/47/gx10-2/trailing_cut.py`):

| tail treatment | words | `audio_processed` | transcript ends |
|---|---:|---:|---|
| commit on the last sample | **26** | 10.3149995803833 | `…to the piazza. There` |
| 250 ms silence, then commit | **26** | 10.5649995803833 | `…to the piazza. There` |
| 1000 ms silence, then commit | **26** | 11.3149995803833 | `…to the piazza there.` |

**Identical word counts in all three arms**, and `audio_processed` equals exactly
what was sent each time. **Committing immediately after the last audio sample
loses no words.** The only difference padding makes is *punctuation* — with a
second of trailing silence the capitaliser closes the sentence (`There` →
`there.`), which changes no word.

**And the engine never finalises by itself.** Fed voice, then **4 s of silence
frames**, with `endpointing_ms: 500` and **no commit**: **zero finals**. Control on
the same probe path with a commit: a final, 26 words, first partial 236.1 ms. This
reproduces task 34 D.1g on the current build.

**So every turn boundary is the client's decision.** If the last half-second of
Ryan's speech is missing, this engine was not sent it, or was not given a commit
after it — the cut is upstream of `:18801`.

### The values, each with its source

| value | as the running process has it | source |
|---|---|---|
| VAD threshold | **none — no VAD model is loaded** | argv has no `--vad-model`; `tr '\0' '\n' < /proc/1440173/cmdline` matches 0 for `vad\|endpoint\|silence\|pad` |
| min silence to end an utterance | **not configured and not effective** | no flag in argv; and measured above — 4 s of silence with `endpointing_ms: 500` produced no final |
| max-utterance / padding values | **none set** | argv, as above |
| chunk the engine consumes | **160 ms encoder-frame step**, `left=70 center=1 right=1 attention=72` | the engine's own start line, `~/.local/state/hexapod/log/stt-nemo-speech.log`, `[asr] mode=streaming …` |
| emits a final on its own endpoint? | **No. Only on `input_audio_buffer.commit`** | measured above; zero finals from silence, a final from a commit |
| ASR model | `nemotron-speech-streaming-en-0.6b.q8_0.gguf` | argv `--asr-model` |
| ASR revision | **`ebe59e5a817142986528bbbee5dba8db7b38ed50`** | the revision directory in that same argv path |
| diarizer | `diar_streaming_sortformer_4spk-v2.q8_0.gguf`, rev `5240a64075176943f677d30fa2171c780229f341` | argv `--diar-model` |
| batching | `--asr.batching.enabled=false` | argv |
| service version | **0.1.0** | `GET /health` → `{"status":"ok","version":"0.1.0"}` and `GET /version` |
| service commit | **not exposed** | no endpoint returns one; see below |

### What is NOT exposed, said rather than inferred

The service publishes **no configuration endpoint.** Probed:

    /health      200   {"status":"ok","version":"0.1.0"}
    /version     200   {"version":"0.1.0"}
    /v1/models   200   the two model ids and their devices
    /config      404     /v1/config  404     /v1/version  404     /metrics  404

**So the engine's internal defaults for anything not passed on the command line —
`asr.diar.*` aside, which argv sets — are not readable from the running process at
all.** They exist in the shipped documentation, and this section does not quote
them as live values, because documentation is not a measurement of a live system.
Where a value mattered it was **measured through the socket instead**, which is
what the table above reports.

Two consequences worth stating:

* **a build commit cannot be recovered from this service.** `0.1.0` is all it
  publishes, from a vendor tarball; there is no `/metrics` and no build metadata;
* **the settings that would matter most to a trailing cut — a VAD threshold and a
  minimum-silence value — do not exist here to be misconfigured.** No VAD model is
  loaded (the unit says so at its own line 480+: *"No VAD"*), so `endpointing_ms`
  on the wire is accepted and has nothing to act on. That is a measurement, not a
  reading of the docs: 4 s of silence produced no final.

## Rules this task is held to

* Every number carries **n, population, span, and the query that produced it.**
* **Label INFERRED where inferred**; documentation is not a measurement of a live
  system.
* This box is UTC; another host's stamps carry that host's offset.
* **An arithmetic coincidence is not a mechanism, and a decomposition that fits is
  not one that happened.** A stage named as the cause must be shown saying so in
  its own row. *(Earned in task 46 Part Q.)*
