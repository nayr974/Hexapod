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

---

# gx10-1: the gateway commits while speech is still present

Read 2026-09-19 04:1xZ–04:5xZ. Store `mode=ro`; nothing changed; no turn sent;
gx10-2 untouched. Raw: `bench/47/gx10-1/`.

## 1. The cut cannot be measured as last-partial-minus-final

**Partials are not retained anywhere.** `gateway_voice/session.py:1457-1471` does
three things with a partial — stamps `marks["first_partial"]`, calls
`endpointer.note_partial`, relays it to the client. `turn_end.py:313-330` keeps
only `latest_text` and a high-water word count, cleared per turn at `:527-541`.
No ledger row, no file, no log line carries partial text. Confirmed against the
store: since 16:32Z the only rows matching `%partial%` are `turn_marks`' key
`eos_to_first_partial_ms`, **null on all 56**.

**So the cut is not directly measurable today.** To measure it, the last partial
(text and word count) must be recorded on the `turn_marks` row, together with the
count and VAD probability of frames fed between `speech_end` and `commit`.

## 2. Which path ends the turn

From `session.py:2549`, the only place the path string is persisted:

| path | POST 16:32Z (n=66) | PRE 09-15→09-18T16:32Z (n=1309) |
|---|---|---|
| **`silence:0.35`** | **60 (91 %)** | 898 (69 %) |
| `partial_stall` | 5 | 338 |
| `fallback_timer` | 1 | 72 |
| `max_speech` | 0 | 1 |

`engine_eou`, `max_silence` and `client_commit` fire **zero** times in either era.

`eos → commit` is **352.0 ms on 51 of 52** VAD-path turns; `eos → final` median
**394.6 ms**. `marks["speech_end"] = monotonic() - event.silence_s`
(`session.py:1281`), so the anchor is **back-dated to the last above-threshold
frame** — the 352 ms *is* the 0.35 s window.

## 3. The settings, read from the running process

`/proc/<pid>/environ` carries `BRAIN_VOICE_VAD_MODEL`, `_STT_URL`,
`_STT_MAX_SESSION_S`, `_DRIVE_TURNS` — **and no override for
`BRAIN_VOICE_MIN_SILENCE_S`, `_VAD_THRESHOLD`, `_PARTIAL_STALL_S` or
`_EOU_GRACE_S`.** The live values are therefore `turn_end.py:80-101`'s defaults:
**`VAD_MIN_SILENCE_S 0.35`, `VAD_THRESHOLD 0.5`**, `VAD_MIN_SPEECH_S 0.10`,
`VAD_STRONG_THRESHOLD 0.70`, `TURN_MAX_SILENCE_S 2.0`,
`TURN_MAX_PARTIAL_STALL_S 2.0`, `EOU_GRACE_S 0.35`, `COMMIT_TIMEOUT_S 3.0`.

Corroborated **from the process's own output**, not from the same file:
`eos_to_commit_ms = 352.0` on 897 PRE + 51 POST rows, and
`/health voice.vad_per_turn.reasons`.

## 4. Nothing is dropped after the commit

`session.py:1245-1273` forwards **every** frame to the STT socket
unconditionally; `endpointer.committing` is referenced nowhere on the audio path.
`dropped_frames` and `dropped_bytes` are **0 on all 56 POST turns** and on live
`/health`. Post-commit frames land in the *next* segment.

**And this is the row the caution demands, as a class**: the `silence:0.35` path
can only fire after ≥0.35 s of sub-threshold frames have been **fed to** the VAD
(`turn_end.py:417`). **So in 60 of 66 POST turns the mic socket was still
delivering audio when the commit went out.**

## 5. The measurement that names the stage — with its control

`turn_marks.speaker.turn[1]` is **the STT's own end-of-last-word stamp**, measured
against the audio delivered in that segment:

| path / era | n | median trail | <0.1 s | >1.0 s |
|---|---|---|---|---|
| `speech_end` POST | 51 | **+0.048 s** | 61 % | **0 %** |
| `speech_end` PRE | 305 | **−0.048 s** | 79 % | **0 %** |
| commit-anchored PRE (**control**) | 146 | +0.016 s | 73 % | **14 %**, p90 **+2.05 s** |

**The control is what makes this a finding rather than an artefact.** If word-end
stamps were simply snapped to the commit boundary, every path would read trail
≈ 0. The stall path's 2.0 s constant shows up plainly in the same metric, so they
are not snapped. **On the VAD path, across 356 turns, not one shows a second of
trailing silence: the STT is still emitting word content at the instant the
gateway commits.**

## 6. The shape of the loss — three examples

No last partial exists to place beside these; the final is all that was recorded.

* `ra5c071d540b0` 01:50:10 — **"How's the chicken doing? Would"** — a trailing
  function word left dangling.
* `ra65172cc61b0` 04:11:12 — **"That's right. The chicken is handled"** — trail
  +0.416 s, no terminal punctuation.
* `rb16a170893f1` 22:29:14 — **"Rich"** — trail +0.912 s, **mid-word truncation of
  *Richie*/*Reachy***. Compare `r1eb233c9ea07` **"Y."** (80 ms of speech) and
  `r456d080b603c` **"No mystery. R."**

Mostly a **short trailing word or the closing punctuation**; mid-word truncation
is the minority and clusters on one-word turns. Finals with no terminal
punctuation: **11/55 POST (20 %)**, 155/451 PRE (34 %).

## 7. The candidates, ranked by the rows

1. **SUPPORTED — the gateway's own 0.35 s silence window commits while speech is
   still present.** The commit leaves 352 ms after Silero's last frame above
   `VAD_THRESHOLD 0.5`; audio is still arriving at that moment (the path that
   fired *requires* it); and the STT's last word ends at the edge of the committed
   audio in **100 %** of VAD-path turns. **Soft trailing syllables fall below 0.5
   and are counted as silence.**
2. **RULED OUT — a final taken before the STT's last chunk (engine-side).**
   gx10-2's section: the engine never finalises on its own.
3. **RULED OUT — audio dropped at the gateway after `eos`.** Zero dropped frames
   or bytes on every row, and no post-commit gate exists in the code.
4. **UNSUPPORTED — the shell's capture (body 0.8.0).** Across 16:32Z: PRE median
   −0.048 s / 79 % under 0.1 s (n=305) against POST +0.048 s / 61 % (n=51). **No
   degradation; marginally more margin after.** Ryan's report is not of a new
   regression.

## What the rows cannot distinguish

**Whether the tail is lost because Silero called silence early, or because the
shell stopped sending voiced audio early.** Both produce trail ≈ 0. The shell is
*constrained* — frames kept arriving for ≥0.35 s — but **not excluded**.

**The instrument that would settle it**: per turn, record the last partial, the
per-frame VAD probability across the window straddling the commit, and the PCM RMS
of that window.

**This stays open until the RMS column can show voiced energy after the commit.**
Until then the shell is *constrained* — frames demonstrably kept arriving for
≥0.35 s — and **not excluded**, and no section of this file may treat it as
excluded. The instrument is being built (task 47 item 1); the question is answered
when its rows exist, not before.

## No fix is proposed here, and the reason is a cost

Every candidate lever spends what task 46 just bought. **A longer silence window
pays on every turn. A post-trigger grace pays on every turn.** Only a **threshold
hysteresis** — once speaking, a lower probability required to call silence, so
soft trailing syllables stay speech — adds **no wait at all**, and whether it
catches *his* syllables is unknown until the recorded probability series exist.

So the order is: instrument, then **offline replay** of the recorded series
against candidate `(threshold, min_silence)` pairs and the hysteresis variant —
**cut rate against added wait per turn**, with the old app's values from
`docs/rules/voice-gateway.md` among the candidates, since parity is Ryan's
standard — then **the trade-off table goes to Ryan and he chooses the point.**
**Nothing changes on the robot until he does.**

## What must not be quoted from this section

* **"0.35 s is too short."** It is too short *against Ryan's pauses and his soft
  syllables*; the number alone is not the finding, the 100 %-at-the-edge is.
* **The shell exonerated.** It is unsupported as a cause and not excluded.
* **Any measured value for the cut.** Partials are not retained; no one has
  measured how many words are lost.

## Item 1 — the instrument, built

`gateway_voice/cut.py` (new): `CutTap` — a ring buffer, a commit mark, and a read
— plus `build_turn_cut_row`. The tap is hooked as `vad.on_frame` **inside**
`SileroVad.feed`'s 512-sample loop, on a frame the ONNX session has already run.

**A sibling `turn_cut` row, not four more `turn_marks` fields**: `turn/why.py`,
`bench/10`, `bench/19/partC` and `bench/21/partB` all read `turn_marks`, and
widening it would have reached all of them. Joined by `ledger.id`,
`source='gateway'` — which `context/recall.py:LEDGER_SOURCES` **excludes, so a
retained partial never reaches the model.** 29 `CUT_*` constants in
`row_keys.py`, registered with `row_keys_lint` under a `turn_cut` surface.

**It cannot perturb the voice path, measured rather than argued.** Per frame: one
`deque.append`, one compare, and that frame's RMS over the same 512 float32 the
probability came from — **68.24 µs → 72.19 µs, +3.95 µs, 0.0123 % of one 32 ms
frame's budget** (n=1000 per arm, real model, `bench/47/gx10-1/01-*.txt`). Per
commit: five assignments **after** the commit is already scheduled, with an `ast`
test asserting `mark_commit` is the last statement of `_request_commit`.
Everything else runs after `_finish_turn`. The buffer cannot grow
(`deque(maxlen=50)`, 1.6 s).

**A finding that changed the design.** The deployed microphone is **`drive=0`**,
so `_emit_final` ends the turn the moment the engine's final returns and
`_finish_turn` runs a few hundred ms after the commit. **A window taken there
would have carried ~0.1 s of post-commit audio on every turn** — a whole
population too short to show anything, looking exactly like evidence that nothing
follows the commit. The row is instead written by a spawned task that waits for
the tap to close the window; a closing socket writes inline, because `aclose`
cancels spawned tasks.

**Short windows are recorded, never padded**: `pre_have_s`, `post_have_s`,
`complete`, and `short: ["pre"|"post"|"vad"]`. **A zero in the RMS series would be
a claim that the microphone went silent — the exact thing under measurement** —
and there is a seen-to-fail test showing that zero-padding *inverts* the answer.

**The test that is the point**: two arms, same commit, same trail; one row's
post-commit RMS holds at **0.244**, the other collapses to **0.0012**. That is the
shell-versus-Silero discriminator, as far as it can be taken before real turns
exist.

Cost **1,300 B/turn** (48 frames: 32 pre at 1.024 s, 16 post at 0.512 s); 452 kB
over this task's whole 356-turn population.

Tests: `tests/rules/test_turn_cut.py`, 21 tests, **10 failing before** (all four
required among them, the readbacks on *"no `turn_cut` row reached the store"*),
**21/21 after**; every readback goes **out of the store**, one of them a second
time through raw `sqlite3` + `json_extract`. Whole tree: **5626 passed, 12
skipped, 1 xfailed, 0 failed.**

## The first instrumented turns — and Ryan's own word beside them

**Ryan, on these turns, verbatim:** *"I didn't notice any issues with the
conversation, no slow turns and no cut sentances"*.

**21 `turn_cut` rows, 05:03:47–05:13:56Z. `complete=True` on all 21, `pre_have_s`
1.024 and `post_have_s` 0.512 on all 21** — so the spawned-waiter design holds on
the live `drive=0` microphone, which was the part built against a finding rather
than a spec.

### The cut, counted for the first time: zero

Pairing the last partial with the final (20 rows with a non-empty partial):
**words in the partial absent from the final: 0 on 20 of 20.** In most rows the
final is *longer* — `'Reach you'` → `'Reach you. Wake up.'`, `'Really'` →
`'Really.'`. **The finalisation loses nothing.**

**And a join error of mine nearly published the opposite.** The `turn_cut` row
that carries the partial has **`run_id = None`**, so a first pass joining by
`run_id` matched nothing, read every final as `''`, and produced *"median cut 6
words, >0 on 20 of 21"* — a fabricated result that would have contradicted Ryan's
own report with an artefact. The correct pairing is by timestamp (or
`turn_marks_id`). **`run_id` being null on the row that matters is an instrument
defect** and is the next small fix.

### What this measurement can and cannot show

**It cannot detect a cut in the audio.** The last partial and the final are both
produced by the STT **from the same committed audio** — if speech was truncated
before the engine ever heard it, **the partial lacks those words too**, and
partial-minus-final is 0 whether or not a cut occurred. *Zero here means
finalisation is clean, not that nothing was lost.*

**The measure for audio truncation is the post-commit window**, and it reports:

| | n | value |
|---|---|---|
| post-commit RMS, median | 20 | **0.0018** (pre-commit 0.0021) |
| turns with **any** post-commit frame above `VAD_THRESHOLD 0.5` | 20 | **2** |

The two: **05:08:54** (`'Depends on the attempt'`, post-RMS **0.0155**, 11 frames
above threshold) and **05:12:24** (`'Yep, if you are a smart robot'`, post-RMS
**0.0282**, 12 frames). **On those two turns the microphone was still delivering
voiced speech that the detector had called silence** — the shell-versus-Silero
discriminator, firing for the first time, **and it points at Silero**, not at the
shell: the audio did not stop, the detector stopped counting it.

**Both of those finals are complete** (`'Depends on the attempt.'`, `'Yep, if you
are a smart robot.'`), so on this sample the commit fired early **without costing
a word** — 0.512 s of window was enough for the STT to finish what it had.

### What this does and does not settle

* **It does not reproduce the cut.** Twenty turns, zero words lost, and Ryan
  noticed nothing. **A cut the rows count that he did not notice would still be a
  cut — but the rows count none.**
* **It does not refute results 47's finding.** The gateway still commits while
  speech is present (2 of 20 with voiced energy after the commit, and 91 % of
  turns on the 0.35 s path). *"Sometimes"* means these twenty turns are not the
  sample that shows it.
* **It does narrow the cause**: on the two turns where audio continued past the
  commit, **the audio was there** — so the shell was delivering. That is evidence
  against candidate 4, from the column that was built to produce it.

**Thirty rows are not yet reached (21). The replay is not run short.**
