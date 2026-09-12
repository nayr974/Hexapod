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
