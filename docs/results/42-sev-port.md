# Results 42: the SEV detector, ported — Part A (the reads before any code)

Box gx10-1, 2026-09-18. No code written, no service touched, robot asleep.
Bench scripts: `bench/42/gx10-1/mkclip.py`, `bench/42/gx10-1/probe.py`.
Engine reached **direct at `http://127.0.0.1:18300`**, never through the brain,
never on `reachy`/`reachy-iv`.

## A.1 The model's video input

### Sampling rate — VERIFIED, Ryan confirmed

`video_preprocessor_config.json` in **both** served snapshots
(`/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b719225242aacd3dbd3f9407468c2ee9a9d2594{,-fp8hybrid}/`,
byte-identical) carries **no `fps`, no `min_frames`, no `max_frames`** — only
`patch_size 16`, `temporal_patch_size 2`, `merge_size 2`,
`video_processor_type: Qwen3VLVideoProcessor`. The numbers therefore come from
the **class defaults**: `fps = 2`, `min_frames = 4`, `max_frames = 768`,
`do_sample_frames = True`
(`/home/ryan/venvs/vllm/lib/python3.12/site-packages/transformers/models/qwen3_vl/video_processing_qwen3_vl.py:124-134`).
Sampling is `int(total_num_frames / metadata.fps * 2)` clamped to
`[min_frames, max_frames, total_num_frames]` (`:178-179`; vLLM's mirror at
`vllm/model_executor/models/qwen3_vl.py:1053-1073`).

**Measured, and the measurement is the proof** — same 4 s scene, three input
rates, one token count:

| clip | frames sent | src fps | duration | prompt_tokens | wall |
|---|---|---|---|---|---|
| `clip08_2fps` | 8 | 2 | 4 s | **3615** | 3.73 s |
| `clip16_4fps` | 16 | 4 | 4 s | **3615** | 3.54 s |
| `clip32_8fps` | 32 | 8 | 4 s | **3615** | 3.98 s |
| `clip16_2fps` | 16 | 2 | 8 s | 7167 | 6.34 s |
| `clip04_4fps` | 4 | 4 | 1 s | 1839 | 3.36 s |

Cost is a function of **duration, not frame count**. At 1280x720 the arithmetic
closes exactly: `prompt_tokens = 444 x sampled_frames + 63`
(8→3615, 16→7167, 4→1839). The 1 s clip should sample 2 frames and bills 4 —
the `min_frames = 4` floor, VERIFIED. **Frames above 2 fps are pure waste on the
wire and in prefill.** Carry the old app's finding; it survives the model change.

### Container vs frame list — the section-2 rule is **REFUTED on Tier A**

The rules file says the model needs a container, not a frame list, to take its
temporal path (`docs/rules/sev-detector.md:345-348` (15.5) names it an engine fact to
re-verify). **It is not true of vLLM + Qwen3.8-Flash-Next.** 16, 8 and even 2
JPEGs sent as separate `image_url` parts all answered the direction and the
growth correctly ("moves across the screen from left to right while
simultaneously increasing in height"). *Success-case built to break the
negative:* the prompt forces a falsifiable temporal claim (DIR left-to-right /
right-to-left, SIZE grow/shrink) that a pile of unordered stills cannot get
right by chance; it was run at three frame counts, and the container form was
run as the positive control. The frame list answers correctly.

What the container buys is **cost**, not capability:

| form (same 16 source frames) | prompt_tokens | wall |
|---|---|---|
| `video_url` mp4, 4 s @4fps | **3615** | 3.54 s |
| 16 x `image_url` JPEG q65 | **14173** | 10.37 s |

**3.9x cheaper and 2.9x faster** for the identical content — the container is
still the right transport, for a different reason than the rules file gives.

### The two-frame floor — VERIFIED, and it is harder than a policy

A 1-frame mp4 is an **HTTP 400** from the engine, not a soft drop:
`Failed to apply Qwen3VLProcessor ...`; the raise is
`video_processing_qwen3_vl.py:84-85` (`t:1 must be larger than
temporal_factor:2`). A 2-frame clip succeeds (951 tokens = 2x444+63). The
`len(jpegs) < 2` guard must be carried: without it the detector 400s.

### Tier B — 1 call, and it is not what the brief assumed

`BRAIN_TIER_B_URL=http://192.168.200.2:8004` (grepped, key never read aloud).
`/v1/models` reports `id: tier-b`, `owned_by: vllm`, `root: Qwen/Qwen3.5-4B`,
**`max_model_len: 16384`**. This is a **self-hosted vLLM on the second box**
(`tier-b-vllm`, the unit in results 02/11), not a metered vendor API — **no
per-token price exists anywhere in this tree**, so the marginal cost of the call
was power, not money. **Tier B calls made: 1.** It accepted the same
`video_url` container, billed **3615 prompt + 25 completion** tokens and
returned in **2.26 s** with the correct temporal answer. Two notes: the `root`
string says a text-only 4B, which the behaviour contradicts — the served weights
are a VL model under a stale root label, flag it; and **16384 ctx is the real
constraint** — a 16-image frame list (14173) nearly fills it, an 8 s clip
(7167) fits, so Tier B can only ever take the container form.

### Cost of one 16-frame clip, with the exact command

```
/home/ryan/venvs/vllm/bin/python bench/42/gx10-1/mkclip.py
/home/ryan/venvs/vllm/bin/python bench/42/gx10-1/probe.py v:clip16_4fps f:16
```

- **Tier A, container, 16 frames @0.25 s (4 s):** 3615 prompt tokens, ~3.5 s.
- **Tier A, container, 16 frames @0.5 s (8 s):** 7167 prompt tokens, ~6.3 s.
- **Tier A, frame list, 16 images:** 14173 prompt tokens, ~10.4 s.
- **Tier B, container, 4 s:** 3615 prompt tokens, 2.26 s.

**NOT MEASURED:** the clip's effect on a concurrent turn's TTFT. That needs a
second load generator against the engine while the robot is asleep and task 43's
rest watcher is live; it is deferred to Part B, where the running argv must be
read anyway. The argv **already carries** `--scheduling-policy priority` and
`--enable-prompt-tokens-details` (pid 1059511) — task 43's restart landed, so
Part B's stated dependency is satisfied.

## A.2 The frame source

### Is there a rolling window? **No — VERIFIED, and I tried to find one**

Frames are pulled by `perception/src/perception/ingest_head.py`
(`DEFAULT_CAMERA_URL = "http://192.168.88.2:8765/camera/latest.jpg"`, `:143`;
`DEFAULT_PULL_HZ = 15.0`, `:156`). The **only** frame retained anywhere is a
single slot: `self._last_frame: Frame | None = None` (`:1376`), overwritten on
every fresh decode (`:1437`) and handed out as `FrameSlot.frame` (`:1449`). The
`Frame` dataclass (`:757-758`) holds the decoded `image` and `bytes_len` — it
does **not keep `result.payload`**, so even the JPEG bytes are dropped after
decode.

*Search built to succeed, not to confirm:* I grepped every module in
`perception/src/perception/` for `deque`, `ring`, `buffer`, `history`,
`list[Frame]`, `frames: list`, `.append(frame`. Every hit is a ring of something
else — head poses (`body_pose.py:271`), track votes/centres/deltas
(`track.py:549-552`), stage timings (`tick.py:171`), gist rows
(`gist.py:561`), people events (`people.py:381`), gaze metadata dicts
(`gaze.py:532`). **Not one image buffer.** Section 15.4's claim holds on this
tree as it did on the old one.

### What owning one costs — the arithmetic

Per-frame size is measured, not guessed: results 38 window 4, quoted in
`ingest_head.py:27-29` — the shell's `jpeg_sink` sustains **14.70 Hz at
1920x1080, about 3.45 MB/s**, i.e. **~235 KB per JPEG**.

| what is buffered | per frame | x rate | x 8 s (2 s pre + 2.5 s post + margin) |
|---|---|---|---|
| decoded RGB 1920x1080 (what `Frame.image` is, on the **GPU** via nvimgcodec) | 5.93 MiB | 14.7 Hz | **697 MiB** — refuse |
| raw JPEG as served, full pull rate | 235 KB | 14.7 Hz | **27.6 MB** |
| **raw JPEG at the model's 2 fps ceiling** | 235 KB | 2 Hz | **3.8 MB** |
| 160x90 gray for the motion signal | 14.4 KB | 14.7 Hz | **1.7 MB** |

The design falls out of the table: **hold JPEG bytes at 2 Hz (3.8 MB) for the
clip, and 160x90 grays at the full 14.7 Hz (1.7 MB) for the trigger** — about
**5.5 MB** for an 8 s window, against 697 MiB for the naive decoded buffer. The
seam is `ingest_head.poll`, which must start retaining `result.payload` it
currently discards.

### Ego-compensation inputs — they already exist

`perception/src/perception/body_pose.py`. `HeadPose` (`:147`) carries
**`yaw_deg`, `pitch_deg`, `moving`, `ts`, `received_at`, `seq`** (`:157`), read
from `state.body_pose` once a tick into a ring (`:271`, `:335`). The consumer to
copy is **`HeadPoseMotion`** (`:479`), already the `track.CameraMotion` seam —
its `shift()` returns the pixel delta **since the last call** and *consumes* its
state (`:489-496`), so the SEV detector **must not call it**; `TrackManager`
owns the only instance. The detector reads the pose ring directly and computes
its own delta. Note for Part B: the pose gives yaw/pitch (rotation) only — a
hexapod also translates, so `phaseCorrelate`'s residual stays the primary
signal and the pose is the confidence check on it, exactly as
section 8's "compensate, do not gate" rule prescribes (`docs/rules/sev-detector.md:191`).

## A.3 One activity-novelty organ or two — the decision

**One organ: `mind-faculties.md` section 23's durable ledger, re-pointed from
the gist `doing` feed to the detector's `current_doing` stream; the detector's
section-9 per-clip novelty is demoted to what it already is — a term inside the
salience formula, not a verdict.** Section 23's consumer needs things a 40-row
30-minute ring structurally cannot give it: a canonicalised activity string, a
fail-closed actor ("someone" unless room_now has exactly one known person), and
**repetition across distinct observations** — pending count >=2, `confirm_new`'s
two extra votes, warmups of 10 canonicals / 48 h, daily caps of 8 events and 4
mints (`docs/rules/mind-faculties.md:623` ff.). Two organs is precisely what
A7's "coexist" deferral shipped, and `sev-detector.md:250` ff. records the bill:
by 2026-06-20 the detector had displaced section 23's engine, which was left
"render-orphaned", with neither rewired. The two also contradict each other on
one semantic that must not stay ambiguous — an empty ring is novelty **1.0** for
the detector and **not novel** for section 23's "blind != novel" gate — and
merging under section 23 settles it fail-closed, which is the direction a
curiosity mint that asks Ryan a question should always fall.

---

## Part B published, 08:30:01Z — deliberately, to close an involuntary window

**The hazard that forced the timing.** `perception.service` carries **`Restart=on-failure`**. With
2,001 lines of new code and four modified perception modules on disk while the old code ran, **any
crash would have published the tree unannounced** — no quiet gate, no announcement, no confirming
read. Every other publish tonight was ours to take; **that one would not have been.** The window
was closed by taking the publish deliberately rather than by hoping.

**Restart taken 08:30:01Z**, quiet gate's direct read in the same call (busy runs **0**),
`PERCEPTION_SEV` deliberately **unconfigured**.

### The detector came up as a RECORDED absence, which is the whole point of §15.9

    "sev": {"attached": false,
            "why": "no tier a url (PERCEPTION_SEV_URL / BRAIN_TIER_A_URL is unset)"}

**Not silence — a sentence naming what is missing.** §15.9 exists because *a producer that emits
nothing is indistinguishable from a quiet room*; this is that rule applied to the stage's own
attachment, and it means the unconfigured state cannot be mistaken for a working detector in an
uneventful room.

### A correction to the expected stage count

The publish was expected to add an **eighth** stage. It did not change the count at all: the live
list is **ten** — `pose, detect, identify, assign, update, objects, gist, room, gaze, faces_feed` —
and **`sev` is not among them, because an unattached stage does not join the list.** So task 33's
stage-count concern is moot for this publish and becomes live only at activation.

### Confirmed after, from the rows rather than from belief

    perception   active, pid 1105664 · tick_started 08:30:03.695Z
    rows in 90 s tick_started 1 · tick_summary 2 · gist_call 2 · objects.rehydrated 1
    room_now     state key fresh at 08:31:07.720Z  (still writing)
    brain        200 · both units active

**And the sleeping night is undisturbed, said from the rows and not from the architecture:**

    2026-09-18T08:20:20.040Z  cadence  w 0.0361  tau 3600
    2026-09-18T08:25:20.074Z  cadence  w 0.0332  tau 3600
    2026-09-18T08:30:20.101Z  cadence  w 0.0305  tau 3600

**The 08:30:20 row lands 19 s after perception restarted and carries the same cadence and the same
tau.** The brain's rest watcher is a different unit and was not touched — **but that is an
architectural claim, and the rows are the evidence for it.**

## Before activation — the three things that must be true first

1. **The config line, named here before it is set** (planning's decision 2): the value is **the
   model gateway's URL, not Tier A's directly**, because B.2 sends through the gateway with `tier`
   and `priority`. **The exact key and value go in this file before anyone sets them.**
2. **Activation waits for the sleeping night's morning read.** With the robot asleep in an empty
   room, the **`low_fire` trigger would call the VLM every 25 s all night** and perturb the very
   reads the night exists for. The activation restart comes **after** that read.
3. **The empty-ring term must be fixed first.** A.3 settled *"blind is not novel"* fail-closed, but
   the carried weights make the emit threshold **nearly vacuous after a restart**: empty ring →
   novelty 1.0 → 0.25, and any motion clears 0.3. **The novelty term contributes 0 until the ring
   holds three entries**, with a test seen to fail against the vacuous case, riding the activation
   restart.

`EGOMOTION_PX` 50 stays flagged in `describe()["egomotion"]["untested"]` — it belongs to a
16-frame 0.25 s clip on a different head, and is **the night's first re-derivation.**

### The authority for the activation line, settled before it is used

The planning session proposed activating on Ryan's **2026-09-12 *"You can make the Pi change at
your discretion"***, extended as *"the same principle for the brain box's env"*.

**That extension is an inference, not his sentence.** He said it about **the Pi**. Nobody has
recorded him saying it about `~/.config/hexapod/perception.env` — a file that carries a Tier B
secret and whose edit **switches on a new consumer of his models**.

Raised from this session and **accepted by the planning session**: *"the Pi delegation is his
sentence about the Pi and my extension to perception.env is an inference, so it is not the
authority… If he does not answer before the morning, activation waits, not the analogy."*

**So activation now waits on two things, not one**: the morning read **and Ryan's word on this
file.** Recorded here because the difference between *a fact* and *a fact's provenance* only
survives being written down deliberately — the same distinction made for `gate.rest`, and the same
reason.

**A standing delegation is a real thing and is being honoured all night** — every one of Ryan's
words in these tasks arrives relayed, and they are acted on. **What cannot be relayed is a
permission he was never asked for.**

### The novelty gate, built and published the same hour — 08:41:19Z

Decision (3) taken as its own publish rather than left to ride tomorrow's activation, **because
`Restart=on-failure` means code on disk is code that can ship without anyone taking it.** Waiting
would have left the fix unreviewed on disk for ~20 hours under exactly the hazard we had just
closed.

**The fix**: `NOVELTY_MIN_RING = 3` (`sev.py:231`); `salience()` contributes novelty only once the
ring holds three entries (`:762-763`). Two design points worth keeping:

**The gate is on the TERM, never on the VALUE.** The row still reports `novelty: 1.0` on an empty
ring — so **the correction is visible IN the data rather than hidden BY it**, and a reader can see
both what novelty said and that it was not counted.

**The gated term is a ZERO CONTRIBUTION, not a dropped term.** `w_novelty` stays in the
renormaliser, so the gate can only ever **lower** a salience. Had the weight been dropped instead,
the remaining terms would renormalise upward and **a fail-closed rule would have become
fail-open** — the failure mode is quiet and would have looked like a working gate.

**Re-proved independently**: setting `NOVELTY_MIN_RING = 0` restores the old arithmetic exactly and
turns **four** tests red, including `test_an_empty_ring_cannot_clear_the_emit_bar_on_motion_alone`
(`assert 0.3471 < 0.3`). `sev.py` restored byte-identical, verified by `diff`. **The pass case is
proved too** — with three priors the same clip emits at 0.3471 — so the fix cannot read as "it
never emits". 24 tests, run by the orchestrator.

### Confirmed after the publish

    perception   active · tick_started 2026-09-18T08:41:21.804Z
    stages.sev   {"attached": false, "why": "no tier a url (PERCEPTION_SEV_URL / BRAIN_TIER_A_URL is unset)"}
    rows/60 s    tick_started 1 · tick_summary 2 · gist_call 2 · objects.rehydrated 1
    brain        200

**The recorded absence is still recorded** — the publish did not quietly attach anything.

**And the sleeping night's cadence is unbroken across BOTH perception restarts** (08:30:01Z and
08:41:19Z):

    08:25:20.074Z  w 0.0332      08:35:20.114Z  w 0.0281
    08:30:20.101Z  w 0.0305      08:40:20.215Z  w 0.0259

Five-minute spacing held to under a second through two restarts of a different unit. **Nothing
unreviewed is left on disk overnight.**

### B.2's concurrent-turn read, extended before it is taken

The original B.2 read was *"the VLM's cost in tokens and seconds per clip and its effect on TTFT
during a turn"*. **It is extended, on the strength of results 44's corrected table**, to include a
second and arguably worse case:

**A turn arriving while a LONG AMBIENT PREFILL is in flight.** The measured ambient consumers are
not small: `episodic.curate` **19,479 ms**, `people.curate` **15,905 ms**, `curiosity.integrate`
**8,220 ms**, `mind.preoccupation` **16 calls, 16 misses, 4,303 ms median** — all cold by
construction, each its own short-lived session, so each re-prefills in full.

**Priority orders the queue; it does not preempt a running request.** So `--scheduling-policy
priority` — live since 07:32:20Z — **cannot help a turn that arrives after a 19-second prefill has
already started.** That is a different failure from the one the flag fixes, and the flag's presence
has been allowed to imply otherwise.

**What to measure**: TTFT for a turn issued (i) idle, (ii) during a SEV clip at priority 1, and
**(iii) during a `curate`-class ambient prefill**. The third is the one with the 19-second tail.

**If the delay shows, the remedy list is already written**: gate the big curates to an **empty
room** or to the **night**, or **chunk them below a bound** so no single ambient prefill can occupy
the engine longer than a turn is willing to wait. **Not chosen here** — the measurement decides,
and the measurement has not been taken.

**On the Phase 4 next-slice list as a scheduling item, beside perception's GPU share** — the two are
the same shape: *a background consumer competing with the robot's responsiveness, with nothing
arbitrating between them.*

---

# Part D — activation, and the first eighty-five minutes

**Ryan's word, relayed 2026-09-19, verbatim: *"yes, turn it on"*** — the thing
results 42 recorded activation as waiting on.

## The edit

`~/.config/hexapod/perception.env`, **303 → 314 lines, 11 appended, nothing else
touched and no other line read or quoted** (the file carries a Tier B key; it was
only ever grepped for the specific keys, never dumped). Stamped
**`2026-09-19T05:33:32Z`** from `date -u` in the writing call. A pre-edit copy was
taken first.

```
PERCEPTION_SEV_URL=http://127.0.0.1:18300
PERCEPTION_SEV_MODEL=qwen3.8-flash-next
```

**Two lines, and the second is not optional.** `sev.py:1166` reads
`PERCEPTION_SEV_URL` then `BRAIN_TIER_A_URL`, and his file carried neither — the
absence Part A predicted. But `:1168` resolves the model as
`PERCEPTION_SEV_MODEL` → `BRAIN_TIER_A_MODEL` → the literal **`"tier-a"`**, and
his file carried neither of those either. **With only the URL the stage would have
attached and asked the engine for a model called `tier-a` on every clip.** The
served name was read from the engine — `/v1/models` → `qwen3.8-flash-next` — not
from the example file. `PERCEPTION_SEV_KEY` was deliberately not added: it falls
back to `BRAIN_TIER_A_KEY`, and the local engine takes no key.

## The stage attached

`perception.service` restarted **05:34:06Z** at the quiet gate (last turn
05:14:00Z), announced as perception's own restart, not the brain's. The
`tick_started` row:

```
stages: [pose, detect, identify, assign, update, objects, gist, sev, room, gaze, faces_feed]
sev.attached: true
sev.client: {"url": "http://127.0.0.1:18300", "model": "qwen3.8-flash-next",
             "keyed": false, "tier": "a", "priority": 1, "max_tokens": 256}
```

**The first clip landed 17 s later**, 05:34:23.526Z: *"moves his hand from his
head down to his chin"*, actor Ryan (0.5313, `room_now`), 9 frames / 4.412 s /
1280×720 / 690 kB, **4,664 prompt + 40 completion, 6,302 ms, priority 1**,
salience **0.0687** against a threshold of 0.30 → **`emitted: false`**. A first row
that proves the threshold from the *wrong* side is worth more than one that emits.

## Eighty-five minutes, 05:34:23 → 07:00:07Z

| | |
|---|---|
| rows (all `sev_event`) | **156** |
| triggers **on the rows** | motion **148**, lowmotion **8** |
| ~~describe rate~~ **rows per hour** | **110.1/h** — see the correction below |
| emit rate | **81.2/h** — 115 of 156, **74 %** |
| salience | p10 0.233, median **0.345**, p90 0.552, max 0.709 (threshold 0.30) |
| call_ms | median **4,352**, p90 4,928, max 8,712 |
| prompt tokens | **610,368** total, 3,776 median per clip |
| ~~engine duty~~ | ~~13.6 %~~ — **wrong by 3.2×, see the correction below** |
| clips dropped for ego-motion | **0** |

## Two findings, one of them the re-derivation this part owed

**1. `EGOMOTION_PX = 50` never fires, and the rows say by how much.** Observed
`shift_px` across 156 clips: **min 0.06, median 0.23, max 12.86** — **not one
reaches the 50 px guard.** The `tick_started` row flags the constant as owed
("50 px is carried from a 16-frame 0.25 s clip on another head; this clip is ~9
frames 0.5 s apart"), and the first night's data says it is **loose by roughly a
factor of four against the largest real shift, and a factor of 200 against the
median.** The guard as it stands cannot drop anything. **What it should be is not
settled here** — 12.86 px was a real clip that may or may not have been
ego-motion, and a guard set just under it would start dropping genuine events.

**2. The emit rate is 81/h with nobody in the conversation.** Ryan last spoke at
05:14:00Z and **no voice turn overlapped any of these 156 clips**, so **the
TTFT-during-a-turn question is entirely unmeasured** and nothing here may be read
as answering it. But **13.6 % engine duty at priority 1** is the load a turn would
be arriving into, and the stage is emitting 74 % of what it describes at a median
salience of 0.345 against a 0.30 threshold — **the threshold is sitting inside the
bulk of the distribution, not at its tail.**

## What must not be quoted from Part D

* **Any TTFT claim.** Zero voice turns overlapped these clips.
* **"Ego-motion dropping works."** It has never fired; 0 drops is not a pass.
* **The 74 % emit rate as tuned.** The threshold is mid-distribution, and the
  weights re-run the brief owes ("the first fifty real clips") now has 156 to use.

## CORRECTION, 07:07Z — the describe rate and the engine duty were 3.2× low

**The table above counted `sev_event` ledger rows. Those are only the clips that
survive filtering.** The stage's own counters (`tick_summary` id **304977**,
07:03:12Z, stage uptime 5,344 s) say what it actually did:

```
described            497      <- the VLM calls it made
filtered_non_event   326      <- described, then discarded
events               158
emitted              116
fires_motion         441      fires_lowmotion 59
calls_failed           0      clips_dropped 0      dropped_egomotion 0
skipped_cooldown  17,605      (ticks, not fires)
```

| | published | **true** |
|---|---|---|
| describes | 110.1/h | **≈335/h** |
| engine duty at priority 1 | 13.6 % | **≈40.5 %** |

**So roughly two-thirds of every VLM call this stage makes — 326 of 497 — is
spent describing a clip that is then thrown away as a non-event.** The cost is
paid before the filter runs, because the filter reads the description.

**The error was mine and it is the same shape as tonight's others**: I measured
the population the *ledger* records rather than the population the *stage*
processes, and the two differ by everything the filter removes. A row is written
when something survives; the engine is occupied whether or not anything does.
**The instrument's output is not the instrument's cost.**

This also moves a number Part D leaned on: the salience threshold governs
**emission**, not **spend**. Lowering the emit rate would not reduce the engine
load at all — **the levers that touch the 40.5 % are the trigger side** (the
motion threshold, the cooldown, the low-motion cadence) and the non-event filter,
not the salience threshold.

**And it changes what "no voice turn overlapped a clip" is worth.** At 13.6 %
occupancy an unmeasured overlap was plausible bad luck. At **40.5 %**, a turn
arriving at a random moment has a ~2-in-5 chance of landing on a call already
decoding — so the contention measurement is not a formality.

## B.4 — the salience method re-run, on 156 clips instead of fifty

Population for every number: `ledger WHERE writer='perception.sev' AND
json_extract(json,'$.event')='sev_event'`, store `mode=ro`, **n=156**, span
05:34:23.526Z → 07:00:07.574Z (5,144 s). All 156 `compose:"blend"`, no null
`vl_score`. **No weights and no threshold are chosen here.**

**Sources agree three ways** — `sev.py:189-238` (code), the `tick_started` row
(running stage), `docs/rules/sev-detector.md` §10/§11 (documentation).

### Drop each term, count the emits that flip

| term dropped | no-renorm: emit→no / no→emit | **renormalised**: emit→no / no→emit |
|---|---|---|
| novelty | 55 / 0 | **44 / 0** |
| motion | 8 / 0 | **0 / 12** |
| vl | 115 / 0 | **18 / 19** |

**Renormalised is primary because the code itself renormalises when a term is
missing** (`blend_no_vl`, `sev.py:765-767`); un-renormalised measures a term's
absolute contribution against a fixed bar, which for `w_vl 0.6` mechanically
fails everything and says more about the arithmetic than the term.

### The distributions, and the term that is inert

| | min | p10 | med | p90 | max |
|---|---|---|---|---|---|
| salience | 0.0687 | 0.2374 | **0.3455** | 0.5501 | 0.7094 |
| novelty (raw) | 0.0052 | 0.2527 | 0.6025 | 0.8347 | 1.0000 |
| **motion_norm** | 0.0358 | 0.0511 | 0.0646 | 0.1025 | **0.1949** |
| motion (raw) | 3.6 | 5.1 | 6.5 | 10.2 | 19.5 |
| vl_score | 0.10 | 0.20 | 0.30 | 0.60 | 0.80 |

**The motion term is inert.** `MOTION_REF = 100.0` sits against a gradient metric
whose observed maximum is **19.5**, so `motion_norm` never exceeds **0.195** and
the term's entire range is **0–0.029 of salience — 2.9 % of the mean**. Its
renormalised drop-out flips **zero** emits off. Mean weighted contributions:
novelty **0.1370**, vl **0.2254**, motion **0.0109**. **`MOTION_REF` is a
re-derive item, against the metric's own distribution.**

`vl_score` takes only **seven** distinct values (0.1×9, 0.2×35, 0.3×41, 0.4×11,
0.5×28, 0.6×28, 0.8×4) — no 0.7, no 0.9.

### Ten highest

1. 05:44:46 · **.7094** — *"The man sits down in a chair at the desk."* / *"A shirtless man sits down at a desk with a keyboard and coffee mug."*
2. 05:43:41 · **.6825** — *"stands up and walks away from the desk"* / *"sitting at a desk with a keyboard and mugs"*
3. 06:55:31 · **.6626** — *"Raises right arm and opens mouth wide in a dramatic gesture."*
4. 05:44:31 · **.6430** — *"stands up from the chair"*
5. 05:38:33 · **.6052** — *"Crosses his right arm over his chest."*
6. 06:00:06 · **.5892** — *"room lights dim and shift to a red hue."*
7. 06:08:33 · **.5890** — *"raises both arms outward in a shrugging motion"*
8. 06:30:29 · **.5887** — *"raises a finger while talking"*
9. 06:48:35 · **.5862** — *"Raises right arm and points toward the wall."*
10. 06:38:24 · **.5837** — *"Spreads arms wide in a gesture."*

### Ten straddling 0.30 — the band that decides the emit rate

**Just above (emitted):** .3019 *"Scratches his head with his right hand."* ·
.3021 *"Scratches his head with his left hand."* · .3022 *"Scratches behind his
ear with his right hand."* · .3030 *"Turns head to the left."* · .3046 *"moves
hand from forehead to beard"*

**Just below (not emitted):** .2961 *"moves hand away from desk surface"* ·
.2957 *"Touches nose with right hand"* · .2937 *"Scratches nose and then moves
hand to rest on the desk."* · .2894 *"lowers his right hand"* · .2890 *"Touches
his chest with his left hand."*

**Both sides are scratches, nose-touches and head-turns, separated by ≤0.016.**
The threshold is not dividing events from non-events; it is cutting through the
middle of one kind of thing. **That is Ryan's read to make, and these twenty rows
are why it is his and not ours.**

### The old app's emit rate does not exist

`docs/rules/sev-detector.md` §16, verbatim: *"**Any measured emit rate,
false-positive rate or AUC from production.** `sev_eval.py` is the instrument …
but **no results file, build note or commit in this tree reports a run of it
against a production corpus.**"* `~/Repos/RRRobot` was grepped independently:
nothing. The one production figure anywhere is a 2026-07-02 ablation ("16 % of
emits flip without `vl_score`"), a different corpus — tonight's renormalised vl
drop-out is 24 %.

**So 81/h is compared to nothing.** The hypothesis that it is "the old app's
behaviour" is **resolved by absence, not by evidence**, and the threshold must be
set from tonight's rows and Ryan's read.

## The refractory, and the count I gave was the wrong population

**"148 motion triggers in 86 minutes" was the row count, not the trigger count.**
Counters at 07:03:12Z: **`fires_motion 441`, `fires_lowmotion 59` = 500 fires**,
`described 497`. **The real cadence is one fire per 10.7 s**, not one per 35 s.

Gaps between consecutive `fired_at` on the 156 rows (n=155 — **a filtered subset,
so these overstate the true inter-fire gap**): min **6.00**, p25 6.66, med 19.48,
p90 74.85, max 215.70.

| bin (s) | <6.0 | 6.0–6.5 | 6.5–7 | 7–10 | 10–25 | 25–26 | 26–60 | ≥60 |
|---|---|---|---|---|---|---|---|---|
| n | **0** | **32** | 9 | 7 | 38 | 2 | 48 | 19 |

**The 6.0 s cooldown is hard and visible**: zero gaps below 6.00 and 20.6 % pinned
into the first half-second above it. It binds past the post-roll too —
`_last_fire_at` is set at the *fire* (`sev.py:1517`) while `_armed` only blocks
for `postroll_s 2.5 s` (`:1433-1436`), so it adds **3.5 s** of suppression beyond.

**How many fires it suppressed is not recorded.** `skipped_cooldown 17,605`
counts **ticks**, and `sev.py:1438-1440` returns **before** `score_sequence` — so
those ticks were never scored and the counter cannot say how many would have
passed `motion_thresh`. **Any "n suppressed" figure would be INFERRED and there
is none.**

**The old app had no refractory at all.** `RRRobot
workspace-engines/scripts/sev_common.py:52` carries `sev_cooldown_s: 6.0`, but the
2026-07-10 dossier records the deployed detector running the **legacy**
grab-per-cycle loop with `sev_cooldown_s` **absent from the live knobs file**:
16 frames × 0.25 s then `time.sleep(3.0)`, **a ~7.0 s fixed cycle**, the motion
gate only deciding whether to dispatch. **6.0 is documentation from a dormant
path**; the old floor was ~7.0 s by construction.

## Two items recorded for tomorrow

* **The gate's motion is on no row.** The trigger compares `gate.motion` (the
  sliding window) against `MOTION_THRESH`; the row carries `clip_score.motion`,
  a different quantity by the code's own account (`sev.py:1510-1512`, *"the clip
  is scored twice"*). **The column that governs the trigger is recorded nowhere,
  for surviving or filtered clips, so the trigger cannot be tuned from data.**
  With it: `sev.py:124-125`'s constants made settable, defaults stated.
* **The non-event filter's cost**: 326 of 497 calls, **two-thirds**, paid before
  the filter runs because the filter reads the description. A cheaper pre-filter
  on the trigger side is a design question, not a knob.

## The cost a turn arrives into — measured, 07:05:12–07:10:33Z

**Does a SEV clip in flight delay a priority-0 turn? Yes, by 70 ms — not by the
clip's remainder.**

Task 46's arm 1 reused: engine-direct `:18300`, the live turn shape, priority 0,
send → first delta, aborted at the first delta.

| arm | n | p50 | span |
|---|---|---|---|
| **A — clip in flight** | 9 | **616 ms** | 553–723 |
| **B — clear air** | 9 | **545 ms** | 515–576 |

**Difference +70 ms p50 (+13 %); means +92 ms.** The spans touch (A min 553 < B
max 576). **Arm B reproduces task 46 arm 1's 558 ms**, so the probe is the same
instrument and the two tasks' numbers are comparable.

Ten fired per arm; **one excluded from each, both by an instrument rather than by
judgement**: an arm-A probe overlapped a *brain prefix warm* (a third caller,
found in `brain.log`), and an arm-B probe read 3,067 ms with a prefix-cache
queried delta of 24,424 against a clean 19,761 — a describe's prefill inside the
window.

### How "in flight" was established — three ways, none from `sev_event` rows

1. **Live, per call**: `vllm:num_requests_running` polled at **4 Hz**. Arm A
   required ≥1 at the poll immediately before send; arm B required **0 on three
   preceding polls** (~1 s of verified idle). Independent of whether a row is
   ever written.
2. **Per-call foreign-prefill detector**: the prefix-cache queried delta across
   each probe's own window — **catches a filtered describe exactly as it catches
   a row-writing one.**
3. **Post hoc where a row exists**: `started_at` + `call_ms`.

**That third reading carries the result.** A named clip sat under **3 of 10**
arm-A probes with **1,615 / 1,879 / 2,224 ms of clip still to run** — and those
probes returned first tokens in **609 / 613 / 553 ms**. **A turn arriving on top
of two seconds of remaining decode still got its first token in about 600 ms.**
The other seven overlapped describes that wrote no row, exactly as the filtered
population predicts.

### The mechanism, and why it is not the clip's remainder

`--scheduling-policy priority --max-num-seqs 8`: **a priority-0 arrival joins the
running batch rather than waiting behind it.** `sev.py:256`'s claim that speech
"never queues behind a describe" **holds in effect — by batching, not by
preemption.** The 70 ms is the cost of sharing a batch, not of waiting for a slot.

### The clip side, size-controlled

The confound is real and would have manufactured an effect: 4,664-token clips run
p50 **4,913 ms** (n=25) against 3,776-token at **4,321 ms** (n=141). Restricted to
3,776: overlapped-by-a-probe **n=2** (4,874, 4,680 ms) against not-overlapped
n=3, p50 4,278. **About +500 ms on the clip — n=2, INDICATIVE, not established.**

### The probe's actual shape, stated

**19,797 prompt tokens**; per call the engine queried **19,761** and hit
**19,200** → **561 uncached** (24 × 800). Across all 20 calls: queried
19,759–19,762, hit 19,200 every time. **Both arms identical.** (Tonight's earlier
lesson: 558 ms was once published as a floor on a probe whose uncached count was
*inferred* and wrong by 19×.)

### One caveat the measurement raised against itself

Over a probe-free window (07:10:40–07:14:14Z, 214 s) the engine ran ≥1 request on
**65 of 799 samples = 8.1 %**, and the four `sev_event` rows there sum to 17.0 s
= 7.9 % — **so filtered describes were near-absent *in that window*.** Arm B was
not scarce: all ten arm-B calls fitted in 81 s. **See the addendum: "near-absent"
is true of that window and false of the night.**

**So the describe rate is strongly activity-dependent** — it was high while Ryan
was up and moving, low once he settled. **The +70 ms is the effect's size; the
40.5 % is a lifetime average and not the odds of meeting it at any given moment.**

### The ruling

**70 ms is below the 300 ms threshold and far below the 2 s one.** Under the
amended stop rule: **the number is recorded, the stage stays running, and the
choice goes to Ryan in the morning with the cost measured.** **No `sev.py` edit
and no env revert was made tonight.**

## What must not be quoted from this measurement

* **"A clip costs a turn 70 ms" as a general figure.** n=9 per arm, one 5-minute
  window, at 8.1 % occupancy rather than the lifetime 40.5 %.
* **The +500 ms clip-side cost.** n=2.
* **"Speech never queues behind a describe" as proven.** It holds *by batching*,
  at `--max-num-seqs 8`. A batch that is full would not behave this way, and that
  case was not measured.

### Addendum — the occupancy, confirmed by an instrument that never touches the stage

**The headline is unchanged: +70 ms.** What changes is the sentence above about
filtered describes being near-absent — **true of that one window, false of the
night.**

**Engine counters, 07:14:45–07:18:45Z (240 s), `/metrics` scrapes only:** 20
requests completed, summed e2e latency **77.5 s = 32.3 % occupancy**, ~300
requests/hour. Decomposed against the records: 7 `sev_event` rows summing 31.9 s,
plus 2 brain prefix warms ≈ 0.5 s each — **9 requests, 32.9 s. That leaves 11
requests and ~44.6 s unaccounted: describes that wrote no row.**

**Filtered : rowed = 11 : 7 in that window, against 326 : 158 over the night.**
Prompt tokens corroborate from a second direction: 119,418 total, less the warms,
leaves **~4,232 per request across 18 — clip-shaped, not turn-shaped.**

**The 8.1 % was a quiet window, not a gauge failure.** Over 07:10:40–07:14:14 the
gauge measured 17.4 s busy and the four rows there summed 17.0 s — **agreement
too close to be a 4× under-read.** The describe rate is **bursty**: 4 describes in
214 s, then 18 in 240 s. **Occupancy tonight swings roughly 8 %–32 %.**

**Why arm B is safe, and why arm A holds.** The gauge is live to sub-second
precision: two arm-B probes sat inside inter-clip gaps of **5.05 s and 2.16 s**,
clearing the preceding clip by 1.69 s and 0.59 s — a stale gauge would have
dropped them inside a clip, and none landed there. And the foreign-prefill
detector **demonstrably catches unrowed describes**: arm B's excluded call fell in
a **156-second stretch during which the stage wrote no row at all**, and it was
caught anyway.

**That is the whole reason the result survives.** **Seven of the ten arm-A probes
overlapped describes that wrote no row.** A row-based "is a clip in flight" check
would have labelled those seven idle and moved them into arm B — **flattening the
difference to near zero and publishing "a clip costs a turn nothing."**

## What must not be quoted from the addendum

* **32.3 % as the occupancy.** It is one 240 s window; the night swings 8–32 %.
* **"The stage is busier than the rows say" as a surprise.** It is the same
  correction as the 40.5 %, confirmed a second way.

---

# Part D — the night read

**For Ryan.** Written 2026-09-19 13:0xZ, covering the SEV stage's first night,
activated 05:34:06Z on your word. **Three choices are at the end, with numbers
beside each and none of them made.**

Two queries produce everything. **Rows**: `writer='perception.sev'`,
`$.event='sev_event'` → **n=291**, span 05:34:23.526Z → **09:55:54.983Z**.
**Counters**: `writer='perception.tick'`, `$.stage_counters.sev`, diffed between
hourly snapshots → uptime **05:34:06Z → 13:03:30Z, 7.49 h**.

**The ledger counts survivors; the counters count spend. Where they differ, the
counters are used.**

## The night

| hour | described | d/h | events | emitted | fires m/lm | filtered | duty |
|---|---|---|---|---|---|---|---|
| 05Z (25 m) | 174 | 417 | 57 | 53 | 169/9 | 67.2 % | 49.8 % |
| 06Z | 306 | 306 | 96 | 60 | 261/45 | 68.6 % | 37.2 % |
| 07Z | 194 | 194 | 46 | 39 | 119/96 | 76.3 % | 23.6 % |
| 08Z | 266 | 266 | 45 | 41 | 418/14 | 83.1 % | 33.3 % |
| 09Z | 371 | 371 | 47 | 41 | 358/19 | 87.3 % | 43.9 % |
| **10Z** | 204 | 204 | **0** | **0** | 89/114 | **100 %** | 24.7 % |
| **11Z** | 144 | 144 | **0** | **0** | **0/144** | **100 %** | 17.4 % |
| **12Z** | 144 | 144 | **0** | **0** | **0/144** | **100 %** | 17.4 % |

**Totals**: described **1,812** · events **291** · emitted **234** ·
fires 1,414 motion + 595 lowmotion · filtered 1,487 non-event + 34 camera ·
**calls_failed 0 · clips_dropped 0 · dropped_egomotion 0**.

**Two accountings close exactly**: `events + filtered = 1,812 = described`, and
`fires − skipped_speech(182) − skipped_inflight(14) = 1,813` (one in flight).

> ### The headline
>
> **The last event was 09:55:54Z. Since 10:59Z `fires_motion` has not moved at
> all.** The 11Z and 12Z hours are **exactly 144 lowmotion fires each — one per
> 25.0 s — all described, all filtered, zero events.**
>
> **That is 144 VLM calls an hour, ~544,000 prompt tokens an hour, and 17.4 % of
> the engine, for nothing, in an empty room.**

**Duty is INFERRED**: `described × 4,358 ms` (rowed median) ÷ wall clock. Night
**29.3 %**. Hourly duty recomputed with each hour's own median lands within 1.2
points, so the proxy is stable. **The three zero-event hours contain no rows at
all** — their duty is the night median applied to counter-counted describes.

**Salience, all 291**: min 0.0687 · p10 0.2431 · **med 0.3904** · p90 0.5551 ·
max 0.7663. **The 0.30 threshold sits at about the 22nd percentile** — deeper
inside the bulk than the first 85 minutes suggested (median was 0.345 then).

**Novelty.** `novelty = 1 − novelty_sim` on every row. Med **0.6339**, max 1.0.
**`novelty = 1.0` on 3 rows — but only ONE was an empty ring** (`empty_ring_scores: 1`,
the first clip). The other two have a null `novelty_prior` because `best_prior`
stays `None` when best similarity is 0.0 — **a null prior is not an empty ring,
and reading it as one would have manufactured a 3×.** Decay verified by
reconstruction (INFERRED): implied factor `0.5^(age/1800)` med 0.911, no factor
equal to 1.0. **The ring only ever sees the 291 survivors, never the 1,521
filtered.**

**Cost.** Rowed 291 clips: **1,134,336 prompt + 10,147 completion tokens, 1,302 s
of engine**; median `call_ms` 4,358; clips 8 frames / 3.93 s / 598 kB median.
**INFERRED across all 1,812 describes: ~6.8–7.1 M prompt tokens and ~2.19 hours
of GPU inside 7.49 hours.**

**Ego-motion.** `shift_px`: min 0.06 · med **0.69** · p90 4.17 · **max 17.17**,
against a guard of **50.0**. **Nothing came within 2.9× of it**, and
`shift_conf` never fell below `min_conf`.

**Also**: **18 `sev_silent` rows and 3 `sev_recovered`** — the 75 s
describe-silence heartbeat firing and recovering correctly, longest silence
**615 s**, `calls_failed 0`.

## The ten highest-salience events

1. **09:55:54 · .7663** — *"Stands up and walks away from the desk."* / *"Sitting at a desk using a computer mouse."*
2. **09:23:41 · .7286** — *"pulls down plaid shorts to expose belly"* / *"sitting shirtless at a desk wearing headphones"*
3. **07:30:20 · .7146** — *"moves from standing to sitting"* / *"eating a red pepper"*
4. **05:44:46 · .7094** — *"The man sits down in a chair at the desk."*
5. **09:09:50 · .6963** — *"The shirtless man leans in and hugs the person in the orange hoodie."* / *"Two people are standing in a room with records and posters."*
6. **09:09:41 · .6922** — *"Stands up from the chair."*
7. **05:43:41 · .6825** — *"stands up and walks away from the desk"*
8. **06:55:31 · .6626** — *"Raises right arm and opens mouth wide in a dramatic gesture."*
9. **05:44:31 · .6430** — *"stands up from the chair"*
10. **08:42:50 · .6157** — *"crosses arms over chest"* / *"using a computer mouse while wearing headphones"*

---

# The three choices — numbers beside each, none chosen

## 1. The emit threshold — changes what is *said*, not what is *spent*

| threshold | emits / 291 | per hour (7.49 h) | per hour (active span) | top ten kept |
|---|---|---|---|---|
| 0.25 | 260 (89 %) | 34.7 | 59.7 | **10/10** |
| **0.30 — today** | **234 (80 %)** | **31.2** | **53.7** | **10/10** |
| 0.35 | 180 (62 %) | 24.0 | 41.3 | **10/10** |
| 0.40 | 139 (48 %) | 18.6 | 31.9 | **10/10** |

0.30 reproduces the counter's `emitted 234` exactly, so this is the live
arithmetic. **All four thresholds keep all ten highest.** What moves is the band:

* **0.30 keeps** *"Scratches his head with his right hand."* and **drops, by
  ≤0.007**, *"Touches nose with right hand"* — **the same gesture on both sides.**
* **0.35 newly drops** *"shifts body position while seated"* — the first dropped
  row that is arguably a posture change rather than a fidget.
* **0.40 newly drops** *"Yawns and then places a hand on the desk."* and
  *"extends right arm outward in gesture"* / *"talking to camera"*.

**This lever changes emission only. Described stays 1,812, duty stays 29.3 %,
tokens stay ~7 M. Moving it to 0.40 saves nothing on the engine.**

## 2. The trigger side — the only lever on spend, and it is not a config line

Spend is **fires 2,009 → describes 1,812 → events 291 → emits 234**. To halve
spend you halve fires.

* **`LOWMOTION_INTERVAL_S 25.0 → 50.0`** removes ~**297 of 595** lowmotion fires
  = **−16.4 % of describes**, and **in an empty room halves the hour: 144 → 72
  calls.** It cannot touch the motion side — the motion branch is tested first.
* **The other −609 must come from `MOTION_THRESH = 8.0`**, suppressing ~43 % of
  the 1,414 motion fires.

**Both are module constants (`sev.py:124-125`). They are constructor kwargs, but
`tick.py:1227-1229` passes no trigger arguments and no env key exists** — the
only three reads in the tree are `PERCEPTION_SEV_{URL,KEY,MODEL}`. **Changing
either is a code edit and a restart, not a config line.**

**And `MOTION_THRESH` cannot be sized from tonight's data.** The gate compares
`gate.motion` (the newest 3 grays, ~1 s) against 8.0; **the row's `motion` is the
whole 4 s clip — a different quantity.** The proof is an instrument reading, not
a finding: **181 of 275 motion-triggered rows (65.8 %) carry a clip `motion`
below the 8.0 threshold that fired them**, which is impossible if they are the
same number. **Sizing the threshold from the row's column would set it from the
wrong distribution.**

**What must be recorded first**: `gate.motion` at the moment of fire, on **every
fire including the ~1,521 that are filtered and write no row** — because the
population that matters is the one that never becomes a row. The cooldown is in
the same position: `skipped_cooldown` counts **ticks**, returns before scoring,
and cannot say how many fires 6.0 s suppressed.

## 3. The guard — and the reason tightening it looks worse than it sounds

`EGOMOTION_PX = 50.0`, **0 drops in 1,812 clips**, largest observed shift
**17.17 px — 34 % of the guard.**

| guard | would drop | what it takes |
|---|---|---|
| 20 px | 0 | nothing |
| 15 px | 1 | ***"Stands up from the chair."* — rank 6 of 291** |
| 12 px | 2 | + ***"The man sits down in a chair at the desk."* — rank 4** |
| 8 px | 3 | + *"Stops typing and turns head to the left."* |
| 6 px | 12 | includes ***"Stands up and walks away from the desk."* — rank 1** |
| 4 px | 34 | |
| 2 px | 80 | |

**No number is proposed.** What the rows say: **the shift distribution and the
salience distribution are correlated at the top.** Of the twelve largest shifts,
**all twelve emitted, and four are in the night's top ten** — sit-downs,
stand-ups, head-turns. **The robot's head tracks a person who stands up; the head
motion _is_ the event.** And `shift_conf` **falls** as shift rises (0.260 at
17.17 px against a median 0.941), so **a tight guard would be firing on the least
confidently measured estimates.**

## What the rows cannot answer

* **How many fires the 6.0 s cooldown suppressed**, and **what `gate.motion` was
  on any clip** — recorded nowhere, for surviving or filtered clips.
* **Per-call cost of the 1,521 filtered describes.** Every token and `call_ms`
  figure comes from the 291 rows; applying them to 1,812 is INFERRED.
* **Anything about TTFT today.** Still zero voice turns overlapping a clip; the
  **+70 ms** measured at 07:05–07:10Z stands and nothing since extends it.
* **Whether the large shifts were ego-motion or subject motion.** The rows record
  the shift, not its cause.

---

# Part E — the presence-gated low-fire: prepared, not published

**Built 2026-09-19 13:09–14:09Z. Committed and NOT restarted. This does not
publish until Ryan says yes** — it changes a carried rule.

**What it does**: the low-motion fire takes a clip every `LOWMOTION_INTERVAL_S`
**only while the room shows someone present.** The motion branch is **untouched**.

## A premise in the brief did not survive the read

The brief said to use *"the same presence signal the sleeping watcher and the
arrival wake read"*. **Neither reads presence.**

* **`brain/body/rest_watch.py` reads no presence at all** — wakefulness decays on
  wall clock. Verified: **zero** matches for `presence`, `n_present`, `room_now`
  or `in_view` in the whole file.
* **The arrival wake reads a different signal**: `people.py:844-849`, the
  in-memory `identity_last_seen`/`prior_seen` map against `REGREET_AFTER_SECONDS`
  — **a re-greet clock, not an occupancy reading.**

**That instruction came to me from the planning session and I passed it into the
brief without checking it.** The agent checked and it was false.

**What was used instead, and why it is genuinely the same signal**:
`people.Occupancy.n_present` (`perception/people.py:356-358`), from task 35 B.3's
single pass `PeopleModel.occupancy()` (`:859-877`) over `entity.in_view(now)` —
because **every other consumer is downstream of that one object**:
`room.RoomStage` publishes it as `state.room_now.n_present`;
`brain/turn/gates.py:512-524` re-derives it; `brain/mind_loop/residents.py:139-143`
is the real presence-gated idle consumer; and **the sibling stage
`gist._room_active` (`gist.py:786-791`) already reads the identical number the
identical way — and already fails open.** The precedent existed; it just was not
where the brief said.

## The setting, and fail-open

**`PERCEPTION_SEV_LOWFIRE_PRESENCE`**, default **ON**
(`LOWFIRE_NEEDS_PRESENCE = True`, `sev.py:150`); `=0` restores RRRobot's
behaviour. **This is the first trigger argument `tick.py` has ever passed.**

**`_lowfire_allowed` refuses a low-fire only when presence was *read* and says the
room has been empty for ≥ one whole interval.** `persons is None`, no accessor, a
raise, or a null all return **fire as today**.

* **Absence is a duration, not an instant** — 25 s, and the room model already
  holds a still person `IN_VIEW_GRACE_S` past their last sighting.
* **The gate never latches**: a returning motionless person waits at most one
  interval.
* **Presence lags an entry** (8 mint frames / ~5 s), so **the motion branch is
  deliberately ungated** — a person walking in fires it while `n_present` is
  still 0, and that fire restarts the cadence.

## One interaction that had to be designed around

**`SILENT_AFTER_S` is 3 × 25 s, and its premise was "the low-fire fires
regardless of the world".** Left alone, **an empty room would have written
`sev_silent` every 60 s all night.** A deliberate skip now resets the silence
clock; **a dead tick still faults.** Both directions tested.

## The counter

`skipped_lowmotion_absent` and `lowfire_failopen`, **one constant each** in
`perception/row_keys.py`, mirrored into `brain/row_keys.py` — **the whole-tree run
caught that the two modules must agree.** Counted **per refused fire, not per
tick**; `skipped_cooldown`'s 17,605 is the cautionary sibling, a counter that
cannot answer the question it looks like it answers. Visible on `health` and on
every `tick_summary`.

## The saving, if the 11Z–12Z pattern recurred

**144 → 0 calls/hour**; **≈544,000 prompt tokens/hour** (144 × 3,776 median;
the n=291 mean gives 561,000 — **both INFERRED**, rowed clips applied to unrowed
describes); **17.4 % of the engine → ~0** (144 × 4,358 ms of 3,600 s). **Motion
hours are untouched.**

## Tests

Fail-before was run two ways, and the second is the honest one: against HEAD it
is a collection `ImportError` (weak evidence); with `LOWFIRE_NEEDS_PRESENCE =
False`, **which is the old code path by construction**, **5 failed / 28 passed** —
empty-room, transition-both-ways, fail-open, counter-reaches-health, silence
watcher. **After: 33 passed.**

**Whole tree: `5694 passed, 10 skipped, 1 xfailed` with the unit's cv2 overlay.**
A plain run reports 5,660 **but skips `test_perception_sev.py` itself**, which
needs that overlay — so the plain number is not the number for this change.

One flake recorded rather than hidden: a `gateway_voice` websocket-deadline test
failed once in four whole-tree runs, passed 3/3 alone and in three subsequent
runs, and no file in this diff is on its path. **INFERRED load flake, not
reproduced at HEAD under the same load.**
