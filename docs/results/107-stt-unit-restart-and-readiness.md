# Task 107: the STT unit's restart and readiness (gx10-2)

Brief: `docs/tasks/107-stt-unit-restart-and-readiness.md`. Written out of results
103's incident. A publish on the speech box, taken at the step line under the
standing order; the key file, the argv and the bind address were not touched.

**Outcome: both defects are closed and both fixes were DRIVEN, not just
installed.** A SIGTERM now recovers the transcriber automatically in 7.6 s where
before it left the robot deaf indefinitely, and `active` no longer leads
`serving` by 8 s.

## A.1 — `Restart=always`, and the three units still do not agree

`on-failure` does not fire on `SIGTERM`, because a clean exit is not a failure.
That is exactly what results 103's incident hit: `NRestarts=0`, deaf until a
hand started it. The unit now reads:

    Restart=always
    RestartSec=5s

`systemctl --user stop` is still honoured under `always`, so nothing about the
intended stop path changes. A transcriber is stopped through its unit; a signal
from anything else is an outage to recover from, not a stop to honour.

RestartSec moved 15 s → 5 s to match Tier B rather than keep this unit's old
value, because the recovery window is the robot's deafness.

**Read against the other two, as the brief asks — and they do not agree:**

| unit | Restart | RestartSec | readiness barrier |
|---|---|---|---|
| `stt-nemo-speech` | `always` (was `on-failure`) | 5 s (was 15 s) | **added** |
| `tts-qwen3-vc` | `on-failure` | 15 s | **none** |
| `tier-b-qwen36-a3b` | `always` | 5 s | present |

**`tts-qwen3-vc` has the identical defect in both halves** and is out of this
task's scope. It is named in the unit header as well as here so the next reader
does not mistake this unit's fix for the chain's. A SIGTERM to the TTS engine
today leaves it stopped with no automatic recovery, and its `active` does not
mean serving either.

## A.2 — `ExecStartPost`, so `active` means serving

    ExecStartPost=/bin/sh -c 'for i in $(seq 1 120); do \
      curl -sf -m 2 http://${HEXAPOD_BIND_ADDR}:18801/health >/dev/null && exit 0; \
      sleep 1; done; echo "stt on ${HEXAPOD_BIND_ADDR}:18801 did not answer \
      /health in 120 s" >&2; exit 1'

Bounded rather than Tier B's unbounded `until`, and deliberately the same idiom
**this unit already contained** for its TTS barrier (`ExecStartPre`, `:355`), so
the file has one shape rather than two. `TimeoutStartSec` (12 min) is the outer
bound; 120 s is a 60x margin on the 2 s start this file documents.

It polls `/health` on `${HEXAPOD_BIND_ADDR}`, the address the unit binds — not
loopback. Results 105 B.9 records why that distinction is not cosmetic: a
loopback probe of this box's fabric-bound engines returns `000` and reads as an
outage.

### The gap, measured before and after

| | `ActiveEnterTimestamp` | first `/health` 200 | window where `active` was deaf |
|---|---|---|---|
| before (05:28Z, cold start after the incident) | 05:28:24Z | 05:28:32Z | **8 s** |
| after (05:35Z, warm restart) | 05:35:56.000Z | 05:35:56.059Z | **0 s, by construction** |

`systemctl restart` itself returned at 05:35:56.009Z — it did not return until
`/health` answered, which is the barrier doing its job.

**The confound, stated:** the 8 s "before" was a cold start following the kill
and the 0 s "after" a warm restart, so the two are not a like-for-like timing
comparison. They do not need to be. After the edit the window is zero *by
construction* — systemd holds the unit in `activating` until the poll returns —
and that is the property being bought, not a smaller number.

Mute across the publish restart: last 200 at 05:35:53.511Z, next at
05:35:56.059Z — **2.5 s**, against the ~10 s the step line announced.

## A.3 — the publish, and the drive that matters

The installed unit is a symlink into the repo
(`~/.config/systemd/user/stt-nemo-speech.service -> deploy/gx10-2/...`), so the
file edit *is* the unit edit; `daemon-reload` then picks it up. `make
units-install` was not run and must not be on this box — it clobbers the
overlays.

`systemd-analyze --user verify` passed with no complaint before the reload.

As installed, read back rather than assumed:

    Restart=always
    RestartUSec=5s
    ExecStartPost={ path=/bin/sh ; argv[]=/bin/sh -c for i in $(seq 1 120); do
                    curl -sf -m 2 http://${HEXAPOD_BIND_ADDR}:18801/health ... }

### The SIGTERM drive — seen to fire before it is trusted

One `SIGTERM`, **by the unit's `MainPID` (788157), never by a pattern** — which
is the rule the incident this task exists for broke.

    05:36:28.944Z   SIGTERM sent to MainPID 788157
    05:36:28.977Z   /health 000          <- deaf from here
    05:36:34        systemd: "Scheduled restart job, restart counter is at 1"
    05:36:36        systemd: "Started stt-nemo-speech.service"
    05:36:36.622Z   /health 200          <- serving again

**7.6 s deaf, recovered with no hand.** `NRestarts=1`. The same signal before
this change produced `NRestarts=0` and 22 s of deafness that ended only because
I noticed. The 7.6 s is `RestartSec` 5 s plus the ~2.5 s start, which is the
policy's arithmetic and not a surprise.

Final state: `/health` 200 on `192.168.200.2:18801`, `active`/`running`; TTS,
Tier B and the 1 Hz sampler all active throughout.

**Still owed:** gx10-1 confirming STT answering over the link from the brain's
side. Nothing on this box can stand in for that.

## The way back

The previous unit file is in git; restore it, `daemon-reload`, restart. No other
state changed — no model, no key file, no argv, no bind address.

# Part C — the same two edits on `tts-qwen3-vc`, and Tier B brought into line

Same shape, same drive. **The voice engine now recovers from a signal in 49.8 s
with no hand**, where before it would have stayed mute exactly as the STT did.

## C.1 — the journal figure I nearly used, and why it is the wrong quantity

The brief asks for the `ExecStartPost` bound to come from the unit's last three
starts in the journal. Those read:

    15:44:09 -> 15:45:57 = 108 s
    16:30:02 -> 16:31:42 = 100 s
    16:46:53 -> 16:48:28 =  95 s
    17:07:24 -> 17:07:24 =   0 s
    17:13:21 -> 17:13:21 =   0 s

**None of them is the container's time to `/health`.** With no `ExecStartPost`,
`Started` fires when `docker run` is spawned, so `Starting -> Started` measures
the **ExecStartPre chain** — chiefly the Tier B barrier at `:332`. The three
long ones are starts where Tier B was still coming up and the `:8004` poll
blocked; the two zeroes are starts where Tier B was already serving and it
returned at once. Sizing a container-readiness bound from those numbers would
have been a measurement of a different thing entirely.

The bound came from the budget instead, and it has to fit inside one:

| term | value |
|---|---|
| Tier B barrier `ExecStartPre` bound | 600 s |
| `TimeoutStartSec` | 780 s |
| headroom left for an `ExecStartPost` | **180 s** |
| this repo's documented TTS container start | 34 s |
| **chosen bound** | **120 s** — 600 + 120 = 720 < 780 |

Measured on the publish restart, the container actually took **44.2 s** to
`/health`, not 34 s. The bound is 2.7x the real figure, and the documented 34 s
is optimistic — worth knowing next time someone budgets a TTS restart.

## C.2 — the edits

    Restart=always
    RestartSec=5s          (was on-failure / 15 s)

    ExecStartPost=/bin/sh -c 'for i in $(seq 1 120); do \
      curl -sf -m 2 http://${HEXAPOD_BIND_ADDR}:8013/health >/dev/null && exit 0; \
      sleep 1; done; echo "tts on ${HEXAPOD_BIND_ADDR}:8013 did not answer \
      /health in 120 s" >&2; exit 1'

The URL was read from source, not memory: `brain/src/brain/console/health.py:85`
maps `tts` to `tts-qwen3-vc.service` at path `/health`. Its `127.0.0.1` there is
gx10-1's default, overridden in production by `BRAIN_VOICE_TTS_URL`
(`gateway_voice/config.py:136,197`), so the **path** is the gateway's and the
**address** is this box's bound one. `/health` is unauthenticated — verified
200 on both the fabric and loopback bindings — even though
`POST /v1/audio/speech` is keyed, so `curl -sf` is right and no key goes near
the unit line.

## C.3 — the publish and the drive

`systemd-analyze --user verify` clean; installed unit is a symlink into the
repo, so `daemon-reload` and no `make units-install`.

**Publish restart:** last 200 at 05:40:43.098Z, first 200 back at
05:41:27.340Z — **44.2 s mute**, against the ~40 s the step line announced.
`systemctl restart` returned at 05:41:27.514Z, after health answered, so the
barrier gates. `ActiveEnterTimestamp` 05:41:27 against first 200 at
05:41:27.340 — `active` now means serving.

**The drive**, one SIGTERM to `MainPID` 790260, by PID:

    05:41:52.693Z   SIGTERM sent to MainPID 790260
    05:41:52.728Z   last /health 200
    05:41:59        systemd: "Scheduled restart job, restart counter is at 1"
    05:42:43        systemd: "Started tts-qwen3-vc.service"
    05:42:42.554Z   /health 200 again

**49.8 s mute, recovered with no hand.** `NRestarts=1`. Before this edit the
same signal would have left the engine stopped indefinitely.

The 49.8 s is RestartSec 5 s plus a ~44 s container start. That is the floor for
this unit and it is an order of magnitude worse than the STT's 7.6 s — the
container is the cost, not the policy. Worth stating plainly: automatic recovery
here means the robot is mute for about 50 s, which is much better than mute
until someone notices, and is not fast.

## C.4 — the three units now agree

| unit | Restart | RestartSec | readiness barrier | bound |
|---|---|---|---|---|
| `stt-nemo-speech` | `always` | 5 s | `/health` on bound addr | 120 s |
| `tts-qwen3-vc` | `always` | 5 s | `/health` on bound addr | 120 s |
| `tier-b-qwen36-a3b` | `always` | 5 s | `/v1/models`, 401 counts as up | **600 s** |

They agree on policy and shape. Two differences remain and both are deliberate:
Tier B's probe is `/v1/models` with a 401 counted as up (it is keyed and has no
`/health`), and its bound is 600 s because its start is minutes rather than
seconds.

**Tier B's poll was an unbounded `until` and is now bounded** (its own commit).
An unbounded readiness poll cannot fail a start: it sits in `activating` until
`TimeoutStartSec` kills it, and what surfaces is a generic timeout instead of
the poll's own message naming the address. 300 x 2 s = 600 s inside
`TimeoutStartSec=900`, about 2.2x the 4.5 min this engine took on the swap.
**Tier B was not restarted** — file change and `daemon-reload` only, so the new
bound applies at its next start and the swap-day engine kept serving throughout.

## Still owed

gx10-1 confirming STT and TTS over the link from the brain's side. Nothing on
this box substitutes for that.

`tts-qwen3-vc` carries both defects and was not touched. That is a second
deploy brief, and after this one there is no argument left about whether the
fix works: it was driven here.


## The consumer's read, from gx10-1 (2026-09-25 05:39:21.967Z)

gx10-2 restarted its STT unit at 05:36Z under this task. Nothing on that
box can stand in for the consumer's read, so this is the brain's own
probe, over the point-to-point link, to the address the **running brain**
is configured with (`BRAIN_VOICE_STT_URL`'s host, read from the child pid
holding the store open; the value itself is not printed):

    stt      192.168.200.2:18801   answered=True   HTTP 404   0.6 ms
    tts      192.168.200.2:8013    answered=True   HTTP 200   2.4 ms
    tier_b   192.168.200.2:8004    answered=True   HTTP 401   10.1 ms

**STT is answering over the link. The clause is ANSWERS, not 200** -- the
STT root is not a route and **404 is its healthy answer**, exactly as Tier
B's healthy answer is 401. A naive `== 200` test would call two of these
three dead. The failure mode this distinguishes is a **connect error or a
timeout**: during the 104-minute outage of 2026-09-24 all three read HTTP
000 at six seconds.

**What this read does and does not cover.** It covers the consumer's
reachability of the unit after the restart, from the box that actually
consumes it, at 0.6 ms. It does **not** exercise a websocket session --
the probe is a GET on the root -- so it says the port answers, not that a
transcription session establishes. And **no voice session has been open
since 04:16:47.949Z**, so nothing here is evidence about behaviour under
an open session; that distinction is the same one drawn for the 05:28Z
incident in results 103.

### The stronger confirmation: Ryan's own turns, 05:39:41Z onward

He spoke about eighteen seconds after the probe above, which is a real
transcription session and not a GET on a root. **Counts and timings only;
no text of his was read.**

    turns.id 7551  05:39:41.563Z  user       final 10 chars
    turns.id 7553  05:39:58.593Z  user       final 34 chars

Both on `socket_id 7c8e29f4`, with a `stt_diarization` row at 05:39:33.593Z
opening the session. The STT's own legs, from each row's `speech_end`
anchor:

    7551:  first_partial 436.2 ms   commit 511.962 ms   final 553.6 ms
    7553:  first_partial -910.9 ms  commit 511.913 ms   final 558.4 ms

**So the restarted unit transcribes, not merely answers.** `commit` at
511.9-512.0 ms is `BRAIN_VOICE_MIN_SILENCE_S = 0.5` behaving exactly as
task 82/83 set it, and the final follows within 47 ms of the commit.

**AND THESE ROWS CONFIRM RESULTS 95 A's DIAGNOSIS LIVE, on turns taken
after it was written.** The `speech_end` rows report

    7551  first_heard = -4,972,457.055 ms   (-82.9 MINUTES)
    7553  first_heard =    -13,953.569 ms

while the paired `attach` rows carry the real figure, 1,370.1 ms and
1,793.7 ms after attach. Reconstructed across the pair:

    7551:  eos->attach 1,701.0 + attach->first_heard 1,370.1 =  3,071.1 ms
    7553:  eos->attach 1,850.0 + attach->first_heard 1,793.7 =  3,643.7 ms

**Both land inside results 95 A's reconstructed 2.6-4.8 s band (p50
3,134.6 ms), and both match what Ryan reported hearing in results 44.**
The field itself is off by 83 minutes on one of them.

**A SECOND STAMP FAULT, NOT THE ONE 95 A NAMED:** `7553` reports
**`first_partial = -910.9 ms`** -- a partial transcript arriving nine
hundred milliseconds *before* the end of speech it is anchored to. On
7551 the same leg reads +436.2 ms. A negative first_partial is not the
`_audio_run_id` fallback at `session.py:4020`; it is its own question and
is **not** diagnosed here. Recorded so it is not lost.

**What this does confirm, plainly:** the restarted STT opened a session,
produced partials, committed on the silence threshold and finalised,
twice, for a real speaker. **What it still does not confirm** is the
readiness barrier under a SIGTERM -- that remains gx10-2's own receipt.

### Part C, the consumer's read of TTS (gx10-1, 2026-09-25 05:46:52.375Z)

gx10-2 restarted the TTS unit at 05:41:52Z and had it serving at
05:42:42Z (49.8 s driven recovery, ~44 s of it the container start). The
brain's own probe, over the link, to the address the running brain is
configured with:

    tts      192.168.200.2:8013    answered=True   HTTP 200   3.1 ms
    stt      192.168.200.2:18801   answered=True   HTTP 404   1.1 ms
    tier_b   192.168.200.2:8004    answered=True   HTTP 401   1.7 ms

**The same two limits as the STT read apply**: a GET on `/health` shows
the port answers, not that a synthesis completes, and a probe taken in a
silence says nothing about behaviour under an open session.

**BUT THE STRONGER WITNESS EXISTS THIS TIME, and it is five of them.**
Ryan's spoken replies since 05:42:42Z, from each reply's `attach` anchor
(ids by `run_id`; no text read):

    run             first_clause   first_audio   first_heard   clause->byte
    r8836e582c2b0      1146.586      1870.926      1969.931       724.3 ms
    r03a3bc9083d7      1281.921      1925.063      2014.726       643.1 ms
    r9e7614b7a3fe       679.040      1361.361      1462.808       682.3 ms
    rf89fc8d5c48f      1258.436      1865.942      1931.625       607.5 ms
    rc62623f11cdd       508.544      1092.226      1175.35        583.7 ms

**Five real syntheses after the restart, every one delivering audio he
heard.** The clause-to-first-byte leg reads **583.7-724.3 ms**, which sits
on results 95 A's leg 6 for the same box (p50 **592.1**, p90 641.3) --
so the restarted unit is not merely answering, it is synthesising at its
normal cost. `first_audio` to `first_heard` is **65.7-101.4 ms**, the
Pi's own playback leg, also unchanged.

**What this still does not confirm** is the `/health` barrier under a
SIGTERM: that is gx10-2's own receipt, driven on its box. What it
confirms from here is that the consumer reached the unit and got speech
out of it, five times, for a real speaker.

> **[CORRECTION 2026-09-25, same night] The negative `first_partial` above
> is THE DEFINITION, not a fault, and I recorded it as an undiagnosed
> fault.** `session.py:1600-1602` stamps it on the first partial seen
> since the previous turn's final, under `if not
> self.endpointer.committing` -- i.e. **the first partial of THIS
> utterance, which normally arrives while he is still speaking.** So the
> leg is "first partial -> end of speech" and a negative value is the
> expected sign.
>
> Decided three ways, not asserted: **spearman(leg, transcript words) =
> -0.855**, slope -290 ms/word, with the median monotone from +607.6 ms at
> 0 words to -3224.4 ms at 15; **the carryover signature is absent** --
> 0 of 4,123 rows have |leg| within 0.5 s of the gap to the previous turn;
> and the guard that would have caused a carryover is already in the
> source.
>
> **My "now the majority case rather than an outlier" was also wrong**: it
> has been the majority EVERY day the instrument has existed, 74.7 % to
> 92.8 %, never below. What changed is who was reading it.
>
> The one positive row (7551) is positive because it is a **2-word turn**,
> not because it follows a `stt_diarization` row -- my hypothesis, refuted
> by controlling for word count. 74.2 % of one-word turns are positive; 0 %
> of eight-word turns.
>
> **The repo already knew four times** -- results 44:803, two places in
> `bench/19/partC/`, `bench/82/gx10-1/a1_distributions.py:180` -- **and
> never beside the mark.** That is why two results files re-misdiagnosed it
> in one night. Task 95 Part D's recommendation is to write the definition
> beside the writer, not to drop the field.
