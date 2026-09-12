# Results 34: the reverse channel, the Pi switch, one row per person, the speaker tag — gx10-1

Task `docs/tasks/34-reverse-channel-and-the-speaker.md`. Follows task 33, which
enabled perception under systemd and **deferred** the Pi's switch because it
would have silenced two things the Pi derives from the same URL.

## Part D.1 received from gx10-2 (`3ae1c62`), and one hazard it creates

**What the STT service exposes**, as gx10-2 read it:

* `session.update` takes **`speaker_diarization: true`** and
  **`word_timestamps: true`**, and **only before the first audio frame** — it is
  **rejected once audio starts**. So it is a per-session decision taken **at open
  and at every rotation**.
* The id arrives **per word** on the completed-transcription event. **There is no
  transcript-level speaker, and no epoch or change signal.**
* Therefore the gateway must **reduce the word tags to one turn speaker** —
  majority by word count, with the mixed case recorded as a **split turn** — and
  **keep minting `speaker_epoch` itself** at session start and every rotation, as
  rules 216 already says.

### The hazard: this box rotates its STT socket every 30 minutes, and the window is one frame wide

`BRAIN_VOICE_STT_MAX_SESSION_S=1800` is **set in the live environment**, not left
at its default of 0. Task 30 put it there and `stt.py:168-186` records why:
nothing but a new socket resets the service's byte cap, so the gateway closes and
reopens — **about 48 times a day**.

**Every one of those reopens must re-send `session.update` with
`speaker_diarization: true` before its first audio frame.** And because the
service **rejects the field once audio has started**, a rotation whose first
frame beats its `session.update` does not error in a way the turn sees: **it
simply produces untagged words for the next thirty minutes**, and the only
symptom is `turns.speaker` going NULL again — which is **exactly the state we
have been in since the store was created**, so it would look like nothing had
changed rather than like something had broken.

**This is the same shape as tonight's other quiet failures** — the room heartbeat
nulling an enrolled name, the gallery read once per process, `[LOOK:<object>]`
failing into a log that goes nowhere. **It must be built with a positive check
rather than an absence:** the gateway should record, per session, whether
diarization was accepted, and a session that did not get it should say so in the
ledger rather than be indistinguishable from today.

**D.2 waits for gx10-2's announced restart and its own cost figure**, then
measures end-to-end first-token cost through the gateway against today's.

## When Ryan is back — the list, so it does not block the rest

**Ryan, 2026-09-12 22:30Z:** *"let's continue through Phase 4. I won't be around
for any testing, so hold that until I am back without blocking work."*

Everything that is code, a measurement on **bench** sessions, or a read proceeds.
These four need **him**, and each is recorded here rather than left as a silent
gap in a results file:

| owed | what it needs from him | why it cannot be faked |
|---|---|---|
| **task 33 B.2** — does the Pi track better with the feed or without | **his judgement**, watching the head follow him | the Pi logs nothing per poll (`WideFaceClient` writes a start line, a failure line and a recovery line and nothing else; staleness is computed and discarded), and the app writes no log at all. There is no telemetry to substitute for a person watching. |
| **task 32 D.2's last step** — the greeting **by name** on a return | him leaving frame for **more than the 600 s identity linger** and coming back | `arrival:Ryan` fires from the gallery label after the linger; a shorter absence is a different event, and the linger is the thing under test |
| **task 34 C** — the arrival-by-name check after the rows are merged | the same ten-minute absence, after the merge | it is the merge's acceptance, not the merge's unit test |
| **task 31 C.3** — the person sequences | **his choice among the three options for how the head is held** | the head pans uncommanded; a sequence recorded under an uncommanded pan is not reproducible, which is why C.3 has been owed since 2026-09-12 |

**Nothing on this list blocks anything else.** The Pi switch (Part B.1) proceeds
without him once Part A's routes exist — **announced, way back first** — because
it is reversible by a recorded step and does not need a person in frame. Its
**judgement** (B.2) is what waits.

## D.2's shape, fixed before it is built

Three decisions taken now rather than left to the implementation:

1. **A positive check, not an absence.** The gateway records **per session**
   whether diarization was **accepted**, and a session that did not get it
   **writes a ledger row saying so**. A lost field is then one query, not six more
   days of NULL that look exactly like the six days before them.
2. **The end-to-end cost is measured across at least one rotation**, not inside a
   single session — measuring within one session measures the only case that
   cannot fail.
3. **The reduce rule: majority by word count; a tie or a split binds nobody and
   is recorded as a split.** Stated in advance because on short turns a tie is
   common — *"yes"* and *"no"* are one word each — and a rule chosen silently at
   implementation time is a rule nobody agreed to.

## Part D.2 and D.3 built (gx10-1, 2026-09-12, on disk only)

**Nothing was restarted.** Brain PID 3052959 is still the process that started
before this change, so **none of this is live**: it takes effect at the next
brain restart, which is Ryan's or a later slice's to do. `BRAIN_VOICE_STT_URL`
is `ws://192.168.200.2:18801/v1/realtime` — gx10-2's service, which has carried
a diarizer since D.1b — and `BRAIN_VOICE_STT_DIARIZATION` is unset, so the
default (on) applies at that restart.

### The one thing that could only be learned by asking: `session.updated` echoes

`bench/34/gx10-1/session_update_probe.py`, no audio sent, one socket, 2 s:

    # sending {"type": "session.update", "session": {"sample_rate": 16000,
    #           "automatic_punctuation": true, "speaker_diarization": true}}
    {"...","session":{"input_audio_format":"pcm16","model":"...0.6b.q8_0.gguf",
      "sample_rate":16000},"type":"session.created"}
    {"...","session":{"automatic_punctuation":true,"sample_rate":16000,
      "speaker_diarization":true},"type":"session.updated"}

**The service echoes the accepted session back**, `speaker_diarization: true`
among it. `api.md` says only that the update is "answered with
`session.updated`", so this was not readable — and it matters: the acceptance
record resolves **at open, in one round trip, before any turn**, instead of
waiting for the first final's words. The word evidence is kept anyway and can
still **downgrade** an accepted session, because an echo is the service
repeating the request back and is not proof that a diarizer is loaded.

### What was built

| where | what |
|---|---|
| `gateway_voice/diarization.py` (new) | the reduce rule and nothing else: `reduce_words` (majority by word count, keyed on `start`; a tie or a split binds nobody), `normalize_speaker_id` (the engine's **1-based integer** ids to the contract's `^speaker_[0-9]+$`), `frame_fields` (the four contract fields, together or none) |
| `gateway_voice/stt.py` | `session.update` carries `speaker_diarization: true` on **every** session; `speaker_epoch` minted per socket (`secrets.token_hex(4)`); `SttEvent` carries `words` + `speaker_epoch`; the three-state acceptance machine; `ConnectBackoff` |
| `gateway_voice/protocol.py` | `final(text, diarization)` and `turn_end(diarization)`; a partial set **raises** rather than shipping |
| `gateway_voice/session.py` | the tags carried from the engine final to the one `final` frame that follows it; the ledger row; the `drive=1` stop fixed |
| `gateway_voice/marks.py` | `build_diarization_row`, and the turn's speaker/split on the `turn_marks` row |
| `gateway_voice/config.py`, `app.py` | `BRAIN_VOICE_STT_DIARIZATION`, default on |

### The three states, and how each is read back

One `ledger` row per **STT session** (not per turn), `source='gateway'`,
`json.event='stt_diarization'`, carrying `state`, `reason`, `session_id`,
`socket_id`, `speaker_epoch`, `rotation`, `engine`, `ts`:

    select json from ledger where source='gateway'
      and json_extract(json,'$.event')='stt_diarization'

* **accepted** — `session.updated` echoed the field, or a completed event's
  words carried speakers. Reason names which.
* **refused** — an `error` answered `session.update`; or the echo said false;
  or a final came back with words and none tagged; or the socket closed
  without ever answering. In every case the reason says which, and in every
  case the fact the row asserts is the same one: *the turns on this socket got
  no speaker*.
* **not_asked** — `BRAIN_VOICE_STT_DIARIZATION=0`. A different fact from
  "refused", and it reads as one.

A rotation writes another row: ~48 a day on this box, `rotation` counting up
from 0.

### The reduce rule, and the split

`majority by word count, keyed on start; a tie or a split binds nobody and is
recorded as a split` — the rule fixed above, plus D.1c's measurement that the
boundary is exact on word `start` while a long last word's `end` runs 1.16 s
past it. A split turn still sends a **complete** four-field set with
`speaker: null` (the contract's "the diarizer ranked no speaker"), and the
`turn_marks` row carries `speaker.split`, the per-speaker word counts and the
majority — so the refinement "bind the strict majority" is one line, with its
input already on the record.

### D.3: the backoff, against the measured event

250 ms doubling to a 5 s ceiling, reset on success, **on the engine** — one
per process — because the 47 attempts of 22:17–22:19Z were 47 *different*
`VoiceSession`s and a per-session hold would be cleared by the very event it
damps. A held attempt still answers `engine_unavailable` + close 4502; what is
held is this process's dialling.

The test replays the measured cadence: 47 reopens, 64 ms apart, 2.944 s.

    47 Pi reopens  ->  4 STT dials (t = 0, 0.256, 0.768, 1.792 s), 43 suppressed

### The test command and its result

    $ pgrep -a pytest        # empty
    $ uv run pytest tests/contract/test_voice_protocol_v1.py \
        tests/rules/test_speaker_tag_and_backoff.py tests/test_turn_marks.py -q
    ........................................................................ [ 79%]
    ...................                                                      [100%]
    rc=0   (91 tests)

and the gateway's other files, unchanged by this work but reading its ledger:

    $ uv run pytest tests/rules/test_turn_end.py tests/rules/test_tts_trace.py \
        tests/rules/test_decode_pacing.py tests/rules/test_tag_split_cut.py \
        tests/golden/test_turn_end.py tests/rules/test_clause_cut_points.py \
        tests/rules/test_clause_emit_reason.py tests/rules/test_yield.py -q
    rc=0   (345 tests)
