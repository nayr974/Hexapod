# Task 115: where the phantom head taps' 20-second motion comes from

Ryan asked on 2026-09-29, in the cloud session: "Look into 1", meaning
RYAN-DECISIONS entries 20 and 21 (the phantom head taps). This is a
repo-only reading. It was done by a cloud Claude Code session on branch
`claude/hexapod-development-bj93yu` at `6b2e895`. No box, no store and no
robot was touched, so every robot-side number below is quoted from the
record, with its source.

## What the record already had

From `docs/tasks/111-phase-5-closure.md` (13:34Z and 17:40Z entries,
2026-09-28) and RYAN-DECISIONS 17 and 20:

- **33 phantom double taps** fired from 12:05:38Z. Their gaps were 19.96,
  20.15, 19.83, 20.02 and 20.01 s, then one of 260.01 s (13 x 20), then
  20.00 s thirty times.
- **Spikes by channel since 06:29Z:** 1,095 on the pose channel and 16 on the
  accelerometer.
- **The brain commanded no head motion in the window.**
- **`voices.py:621` `SURFACE_TIMEOUT_S` was ruled out** (no inner-voice runs
  in the window).

The open question was which body-local motion runs every 20 s.

## What this reading found

### 1. There is no fixed 20 s timer in the body package

I searched every time constant and every `sleep`, `wait`, `period`,
`interval` and `every` in `body/src/body` for 5, 10, 20 and 40 s. None drives
the head (the command lines are in `bench/115/cloud/README.md`). Two things
come close and are ruled out:

- **The idle refresh** (`motion/idle.py`): `REFRESH_PERIOD_S` 18 plus
  `GLANCE_DWELL_S` 2 is 20. But the class has **no caller outside its own
  module**, it defaults to off, and it fires with a probability rather than
  on a clock.
- **The doze nod** (`RestingVoice`, `motion/voices.py:604-610` and `:770-787`). This is the
  only head motion in the package with a cycle near 20 s. Section 2 below.

### 2. The doze nod, and why it does not fit exactly

**How the nod works.** While the brain's rest frame holds depth `d` in
[0.55, 0.95) with `resting` false, the body schedules a nod after
`period = 40 − 25 × (d − 0.55)/0.40` seconds. Each nod is a 4 s chin drift,
then a head-up "catch" impulse of −0.9 rad/s. The next cycle is scheduled
from the catch, so catches come every `period + 4 s`.

**Driving the real `MovementManager` at 47 Hz** with a fake sink
(`bench/115/cloud/nod_sim.py`) gives these catch gaps. Each is steady to
0.01 s across ten cycles:

| depth held | catch gap |
|---|---|
| 0.60 | 40.91 s |
| 0.75 | 31.53 s |
| 0.92 | 20.91 s |
| 0.93 | 20.28 s |
| 0.934 | 20.04 s |
| 0.94 | 19.66 s |
| 0.96 | no nod (above the band) |

**Why it does not match the 20.00 s gaps.** The brain sends depth rounded to
two decimals (`gates.py take_frame`: `round(self.depth, 2)`), with a 60 s
keepalive while the body is down (`FRAME_KEEPALIVE_S`). So the body holds
0.93 (20.28 s) or 0.94 (19.66 s), never a value that gives 20.00 s.

- Only the connect push (`body/server.py:203`) carries `state.rest`'s
  4-decimal depth. The next keepalive replaces it within 60 s.
- A nod cycle is steady at every held depth. It cannot produce the observed
  opening jitter (19.83 to 20.15 s) and then thirty gaps of exactly 20.00 s.

**A decomposition that fits is not one that happened** (CLAUDE.md). The nod
is recorded as the nearest candidate, and **REFUTED for the exact period**
unless the robot's `body.rest` rows show something the arithmetic above did
not assume.

### 3. A weakness in the touch gate, found on the way (untested on hardware)

`TouchReporter` treats the robot's own motion as "not a knock" only while the
manager's COMMANDED channel speed is above 0.6 rad/s, plus 0.35 s after that
(`body/motion/touch.py:467-484`). Under a doze, `RestingVoice` raises damping to 2.40x and
lowers stiffness to 0.67x at depth 0.93 (`1 + 1.5d`, `1 − 0.35d`). The simulation of one nod catch
shows:

- the commanded speed is above the gate for **one to three ticks** (peak
  0.965 rad/s, at most about 60 ms);
- the gate reopens **0.368 s** after the catch;
- the commanded head pitch is **still moving at that point**: 0.156 rad/s
  when the gate reopens, 0.101 rad/s half a second later, and 0.064 rad/s a
  second later.

The measured pose lags the command by the servo's response and the daemon's
feedback latency. So any brief impulse, from any voice, leaves the pose
channel comparing a moving command against a head still catching up, with
the gate already open. The gate keys on the command's peak speed, not on the
head's settling.

This is a mechanism by which the robot's own motion reads as a knock.
**Whether it is what fired on 2026-09-28 is not established here:** that
needs the Pi's own spike lines (item 2 below).

## What would close it (reads only, gx10-1's by the box rule)

1. **`body.rest` rows from 12:00 to 12:25Z on 2026-09-28**: `depth` and
   `resting`, selected by name.
   - If `resting` was true, or depth was outside [0.55, 0.95), the nod is
     dead.
   - If depth sat in the band, section 2's arithmetic is checked against the
     depth actually held.
2. **The Pi journal's `touch: bump spike (pose, hp=…, pose rate=… m/s / …
   rad/s)` lines for that window**, counted by channel, with the rates read.
   Translation against rotation, and how far over the floor, says what moved
   the head. These are Pi local time (BST), converted before they sit beside
   a ledger row.
3. **The same journal's `reachy-mini-daemon` lines at ±1 s of five spike
   times.** A periodic action there puts the source outside this repository,
   in the vendor's daemon, which none of the code read here can see.

## What this changes in the decision

Nothing in RYAN-DECISIONS entry 20's choice depends on finding the source:

- option (a), counting a knock only when the accelerometer agrees, removes
  a pose-only phantom whatever moved the head;
- the asymmetric toggle (a tap mutes, unmute needs something noise cannot
  produce) holds whatever the false rate is.

Section 3 adds a third lever that fixes the gate rather than the channel: key
the settle on the commanded pose having STOPPED (speed under a floor well
below 0.6 rad/s), not on the peak having passed. It is proposed, not built.
Ryan's choice in entry 20 comes first, and the tap stays off until he makes
it.

## Untested

Every statement about the physical head. The simulation reads the commanded
side only, which is all `TouchReporter` is given about the robot's own
motion. No servo model was built, and none would be evidence.
