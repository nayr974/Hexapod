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
