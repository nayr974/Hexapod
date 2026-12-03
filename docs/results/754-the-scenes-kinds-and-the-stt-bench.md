# 754: the scene's kinds scored, and the STT bench (a read, no build)

Brief 754 (planning, 2026-12-02), the follower design (`docs/research/the-thread-note-design-2026-12-02.md`) section 6, items 1 and 5 (that design's F0). gx10-1 read only, store opened `mode=ro`; nothing restarted; no request went to the live STT or Tier B. No `personality.md` audit row changed: a read moves none, and the scene-interpretation row (3.6) stays as it is, since neither kind is wired.

## 1. The scene's kinds, a week of rows

**Command.** `ssh ryan@192.168.88.1 python3 - < bench/754/scene_kinds.py > bench/754/scene_kinds.json` (stdlib Python, gx10-1's clock read in the same call: 2026-12-03T03:03:01Z).

**Window.** Ledger ids 7417117..8381886 (ts from 2026-11-26T03:03Z, the last seven days); his turns from the same instant: session `reachy`, role user, `source IN ('voice','web')`, 999 turns. No bench session is in that population.

**Population.** 1,444 kinded `social.l4` rows with `job = 'interpret'`: unclear 1,205, resting 102, settled_in 69, looking_for_something 36, focused_on_something 21, about_to_leave 10, with_someone_else 1. A further 460 were refused by pressure and 59 failed. Those are not in the population.

**Outcomes, each within 600 s after the row's own `json.ts`.**
- *leave*: any `person.leave` (314 in the week).
- *departure*: a `person.leave` whose key does not `person.enter` again within 600 s (147).
- *where-ask*: a turn of his whose text asks where something is, by the regex in the script (13 turns, 4 inside any interpretation's window).

**Bases.** Each kind is set against two bases:
- every other kinded row;
- every other kind that sees someone (`unclear` left out), to remove the empty room.

p is a one-sided Fisher exact test ("better than the base").

| kind | n | outcome | hits | rate | base (all others) | p | base (others that see someone) | p |
|---|---|---|---|---|---|---|---|---|
| about_to_leave | 10 | departure | 1 | 0.10 | 0.114 | 0.70 | 0.166 | 0.84 |
| about_to_leave | 10 | any leave | 1 | 0.10 | 0.218 | 0.91 | 0.428 | 1.00 |
| looking_for_something | 36 | where-ask | 0 | 0.00 | 0.003 | 1.00 | 0.000 | 1.00 |
| looking_for_something | 36 | departure | 4 | 0.11 | 0.114 | 0.60 | 0.172 | 0.88 |

**Verdict, by the design's own rule** ("a kind that does no better than chance is not wired"):
- **`about_to_leave` is not wired.** In a week it fired 10 times. One was followed by a departure (row 7451809), against 11 to 17% for the other kinds.
- **`looking_for_something` is not wired.** None of its 36 rows was followed by his asking where something was. Only 13 of his 999 turns ask that at all (4 of them inside any interpretation's window), so the outcome is too rare to score the kind. A week cannot show it better than chance either way.

**Beside the brief: what the other kinds show.**

| kind | n | departure rate | p vs others that see someone | any leave | p |
|---|---|---|---|---|---|
| resting | 102 | 0.176 | 0.38 | 0.49 | 0.027 |
| settled_in | 69 | 0.174 | 0.46 | 0.36 | 0.88 |
| focused_on_something | 21 | 0.143 | 0.70 | 0.48 | 0.35 |

- `resting` predicts a `person.leave` but not a departure. Most of the 314 leaves come back within ten minutes: 167 of 314 are not departures. A face lost while he is still and found again would produce exactly this pattern. That reading is a guess, not checked.
- Read as a departure, no kind beats the base.
- `unclear` is 83% of interpretations. The kinds the follower would act on are 4.6% of rows together.

**Two further findings.**
- Turns 44422..44432 are eleven of his voice turns that open with the same 120 characters ("Hello. We were about to cancel it or finish it up ... my phone has fallen into a"). Their full texts differ (13 distinct where-ask texts in 13 rows), so it looks like one utterance re-committed as it grew. This was not read further; ids are in `scene_kinds.json`.
- 10 `about_to_leave` rows in a week give F4's "last chance" pricing too few occasions to test, even if the kind were accurate.

## 2. The STT bench: not run, blocked on where the audio is

**What the design asks** (item 1): the first STT pass on recorded audio, measured with a Tier B call in flight and with none, on a session that is not his. The follower runs through his speech only if STT is unchanged under overlap.

**Why it was not run.**
- The recorded audio named for it is gx10-1's ring, `/home/ryan/voice-clips`: 1,000 `*_reachy.wav`, 110 MB, 2026-12-02T17:22Z to 2026-12-03T02:55Z. Only `ls` and `du` were read; no clip was opened.
- The STT under test runs on gx10-2: `stt-nemo-speech.service`, NeMo-Speech.cpp streaming on :18801, sharing the GPU with `tier-b-qwen36-a3b.service`. GPU contention is the very thing being measured, and it exists only on gx10-2.
- So a clip from the ring can only be transcribed by sending its audio from gx10-1 to gx10-2. Streaming it to :18801 from gx10-1 is the same move. Per the brief, the audio does not leave gx10-1, and nothing was sent.
- Because no request was made, the gate (his last voice turn, then 10 quiet minutes) was never reached. His last turn was not read for it.

**What would unblock it. One of these, planning's or Ryan's choice:**
1. **Ryan allows a stated set of ring clips to be copied to gx10-2** for this bench and deleted after, with the count and path named. This is the faithful test: his voice and his room's noise.
2. **Recorded audio that already lives on gx10-2.** The repo holds TTS-made WAVs (for example `bench/05/engines/cosyvoice/out/*.wav`). These are clean, synthetic speech. They would show GPU contention on STT latency but not accuracy on his voice. I did not substitute this for the brief's source.
   - `deploy/tts-*/voice.wav` are voice-clone references and are not proposed.
3. Ryan records a short set on gx10-2 itself. gx10-2 has no microphone, so this needs hardware. It is listed for completeness only.

**The bench, once a source is chosen** (about 40 tool calls, not written tonight):
- A replay client for :18801 that streams each clip at real time on its own socket. It must never use `reachy`'s socket or session.
- Recorded per clip:
  - onset to first partial;
  - speech end to final;
  - final text;
  - GPU busy share.
- Two arms, alternated clip by clip:
  - none in flight;
  - one Tier B request (priority 2, own session, about 60 output tokens, the follower's full pass) started at the clip's onset.
- One request at a time. The run starts only after his last voice turn on gx10-1 is 10 minutes old, and that read is re-checked before each arm.
- Falsifier, written before the run: the median speech-end-to-final under overlap exceeds none by more than 50 ms, or WER (against the second pass, Parakeet on :18804, as the reference) rises by more than 2 points. In either case the follower runs only between utterances.

## 2b. Planning's ruling (2026-12-03): run it on the repo's TTS WAVs. Not run; both arms are blocked by the STT's key

**The limit, stated as ruled.** The source is synthetic speech already in the repo, `bench/05/listen/cosyvoice/*.wav` (24 kHz mono, resampled to 16 kHz). No clip of his moved. The run could answer contention only: partial timing, final latency and step time, with a Tier B call in flight against none. It could not answer accuracy on his voice.

**The gate was met.**
- gx10-1's clock read 2026-12-03T03:10:45Z, and his last voice turn on `reachy` was 51044 at 02:55:26.829Z, more than 10 minutes earlier. Read-only, with the same query as the 756 bench.

**What happened.**
- **The "in flight" arm.** Tier B (`192.168.88.3:8004`) answers `401 Unauthorized` without its key. Reading that key was denied earlier tonight, and it was not tried again.
- **The "against none" arm.**
  - The live STT, `ws://192.168.88.3:18801/v1/realtime`, refuses the upgrade with `HTTP 401` when no key is sent. Command: one keyless `websockets.connect` from the live venv, closed at once, no audio sent.
  - So this arm needs the STT's key too. The unit keeps it in `~/.config/hexapod/stt-api-key.yaml`.
  - The bench (`bench/754/stt_bench.py`) reads that key with a non-executing parser and never prints it. Running it was **denied** by this session's permission check.
  - Per the ruling, that denial was not routed around. **No request carrying audio reached the STT, and there are no numbers.**

**What would unblock it.**
- Permission for this bench to read `stt-api-key.yaml` gives the "none" arm. Run it with `python -I bench/754/stt_bench.py bench/754/stt_none.jsonl bench/05/listen/cosyvoice/*.wav` after the 10-quiet-minute check.
- The "in flight" arm needs permission to read Tier B's key as well.
- The harness is written and has not been run. Per clip it records:
  - audio seconds;
  - the first non-empty delta and every delta's time from the first frame;
  - send overrun;
  - `commit` to `completed` ms;
  - the final text;
  - GPU utilisation before the clip.
- "Step time" is not exposed on the socket. It would have to come from the STT's own log, which is not read here.

## Raw

- `bench/754/scene_kinds.py`: the query and the scoring. Stdlib only, run on gx10-1 from stdin.
- `bench/754/scene_kinds.json`: every count above, per kind and per outcome, with the about_to_leave and looking_for_something row ids and their hits.
- `bench/754/stt_bench.py`: the STT harness for 2b. Not run, because the key read was denied.
