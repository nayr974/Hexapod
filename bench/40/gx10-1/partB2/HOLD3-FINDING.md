# Hold 3, read frame by frame — and what F.3's 8.8 degrees actually measured

**Written 2026-09-17, task 40 Part B2 item 1, from
`bench/39/gx10-1/partG/gaze.jsonl`. Every number here is a read of that file;
section 8 of `stillness.py` regenerates all of them.**

Hold 3 is the window results 39 F.3 built the finding on, and it is the only
one bounded at both ends by receipt stamps: **01:08:41.596Z → 01:08:47.783Z,
6.187 s.** F.3's reading of it: *"the journal shows 15 frames with a target in
the hold, target yaw span 3.86°, x_mid 0.480–0.508, a span of 0.028. He was
still, and the instrument says so independently of him."* Then: *"during hold
3, when he was genuinely still by two independent measures, the rolling wander
still reached 8.8° (p50 5.7°) — over the threshold, with the subject
motionless."*

**Both halves reproduce exactly. The second one is not about the hold.**

## What the 6.187 seconds actually contain

| reading | value |
|---|---|
| journal lines inside the hold | **16** — 15 targets and **1 release** |
| first target frame | 01:08:41.660Z, **+0.064 s** from the start stamp |
| last target frame | 01:08:43.412Z, **+1.816 s** |
| **tracked span** | **1.752 s of the 6.187 s** |
| the release | **01:08:43.526Z**, +1.930 s |
| next target frame after it | **after the hold ended** |
| target frame rate in the hold | **2.42 Hz**, against the journal's own 7.26 Hz |
| track ids / labels inside | **{5} / {Ryan}** — no churn, no id switch |
| target yaw span | **3.86°** (F.3: 3.86) |
| x_mid | **0.480–0.508, span 0.028** (F.3: 0.480–0.508, 0.028) |
| max \|raw demand − the window's anchor\| | **3.86°** — *inside* the 8.0 gate |
| max \|commanded (spring) − anchor\| | **1.92°** |

**The tracker had Ryan for 1.75 s of his cleanest hold and then let go of him
for the remaining 4.37 s.** The release is in the journal, at +1.930 s.

## Where the 8.8 degrees came from

The worst 5 s rolling window anywhere near hold 3 spans **8.82°** — F.3's
figure, reproduced. It is anchored at **01:08:36.661Z** and ends at
**01:08:41.660Z**.

**That window begins 4.935 s BEFORE the hold's start stamp and only 0.064 s of
its five seconds lies inside the hold.** It is a measurement of the five
seconds *before* Ryan held still — the head still converging on him, his own
x_mid still moving — attributed to the hold by the arithmetic of a rolling
window that reaches backwards.

**No 5 s window is anchored inside hold 3 at all**, because the tracker
released him 1.9 s in and no further five seconds of target frames ever
closed.

## What this changes about the item

Three things, and the third is the one that matters.

1. **The sentence "the rolling wander reached 8.8° with the subject
   motionless" is not supported by the frames.** With the subject motionless,
   by the journal's own independent witness, the demand wandered **3.86°** and
   its deviation from the window's anchor never exceeded **3.86°** — less than
   half the gate. On the signal the gate actually reads (the commanded head
   yaw, i.e. the spring's position) it was **1.92°**.

2. **Hold 3 produced zero fires, and the reason is not the jitter gate.** F.3
   attributes the zero to `DEAD_ZONE_DEG` (head-body 0.6° at the start, 2.1° at
   the end), and that is true as far as it goes. But for 4.37 s of those 6.187
   there was **no target at all**: `gaze._drive_body_follow` was calling
   `BodyFollow.hold_window()`, which by construction neither advances the
   window nor clears it. **No setting of `JITTER_DEG` or `HOLD_S` could have
   fired during hold 3**, because for most of it there was nothing to fire on.

3. **The gate needs the whole hold to survive, and a per-window pass rate is
   not a per-fire pass rate.** This is the arithmetic that turns an 8.5 %
   per-window failure into the complaint Ryan actually reported, and it is
   carried in `RESULTS.txt` section 9 with its numbers.

**The correction owed to the record**: F.3's hold-3 sentence should read that
the demand wandered 3.86° inside the hold and that the 8.8° window straddles
its start, and that the hold's four-and-a-third silent seconds are the
tracker's, not the gate's. That is a correction to a *reading*, not to a
measurement — F.3's numbers are all reproducible; the 8.8° is simply a
window's worth of the wrong five seconds.
