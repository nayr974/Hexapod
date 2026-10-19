# 225: a read leg bound at start rebinds when the store arrives

Box: **gx10-1** (perception's sink and pose reader; the box with the store, the
replay recordings and the publish). Author: the planning session, 2026-10-18
22:0xZ, on gx10-1's root-cause reading of Ryan's report ("the robot is not
detecting my face, or talking to me at all, even though I see a stable track on
the camera", 21:3xZ) after the power cut. Serves
**`docs/architecture/personality.md` section 2.1** (the room model: one
perception process whose outputs the brain reads), **section 3.1** (the gaze
policy follows a person; it cannot without a frame) and section 14's rule. Third
person throughout.

## What happened

After the cold boot of 21:14Z perception started 0 s after the brain, before the
store socket existed (`store.sock` created 21:19:30.881Z, `open_ledger` run
before it). 219 step 4(a)'s sink then did its job for the WRITE leg: a
`RetryingLogLedger` that retries the socket and upgrades itself. But
`tick.py:1515-1518` binds the pose reader's READ leg once at start:

```python
get = getattr(sink, "get", None)
pose = PoseReader(get if callable(get) else _no_pose_get, clock=wall)
```

`RetryingLogLedger` has no `.get` (`StoreSocketLedger.get` True; `LogLedger` and
`RetryingLogLedger` False), so the pose reader was bound to `_no_pose_get`, which
returns None without raising, for the life of the process. Measured chain, every
link a counter: `pose.absent 24,602 of 24,602 reads`, `poses_seen 0`;
`gaze.targets_no_pose 9,890`, `targets_built 0`; `gaze.json` 41 bytes, `seq 0`,
`frames []`; the relay `frames_new 0`, `last_face_delivered_age_s None`;
`on_frame` never called, so the arrival glance was never evaluated (`glances 0`,
`glances_refused 0`); and `persons.tracker.camera_motion.skipped_no_pose 24,602
of 24,602`, so camera-motion compensation never ran, the tracker could not hold a
bearing across frames, every key churned `anon:` to `anon:` (7 enters, 0 `id:`)
and nothing earned a gallery comparison. One bug, three symptoms: no face
targets, no recognition, a head sweeping its explore pattern for 34 minutes with
him in front of it. A perception-only restart at 21:53:01Z (the socket confirmed
answering first) fixed all three in one step: `poses_seen 468`, `targets_built
479`, `frames_new 467`, `passed 459 / dropped 8`, `person.enter id: 2, anon: 0`,
the head's yaw range 24.99 deg holding a face against 92.39 sweeping. 219 step
4(a)'s own commit message named the limitation ("the sink's retry cannot help a
perception that needs the socket AT START for a read leg") and listed
`StoreIdleProbe`, the gist's speech probe and the anonymous ledger's load;
`PoseReader` was not on the list and is the one that matters most.

## Steps

0. **Re-read the premises** (`tick.py:1515-1518` and `open_ledger`, the three
   ledger classes' surfaces, `PoseReader`'s `get` contract in
   `body_pose.py:243-253`, 219 step 4(a)'s commit message and its list) and
   enumerate EVERY read leg bound from the sink at start: `getattr(sink, ...)`
   and every `sink.` attribute taken once in `tick.build_stages` or a stage's
   constructor, with the stub each falls to when the sink is log-only
   (`_no_pose_get` and its siblings). Record the list with line numbers; it is
   the population this brief repairs.

1. **A read leg follows the sink.** Each read leg takes the SINK (or a callable
   that resolves the sink's current `get` at call time), never the method
   captured at start, so the moment the retrying sink upgrades to the socket
   every reader upgrades with it; a read on the log-only sink returns the honest
   "no store yet" (the stub's behaviour) and is COUNTED per reader (`pose.absent`
   already is; the others gain their count), so a reader that never sees the
   store announces itself on the first `tick_summary`. Tests: a sink built with
   the socket absent, the pose reader asked (absent counted), the socket
   appearing, the retrying sink upgrading, the NEXT pose read landing from the
   store with no restart; by reverse-apply the pre-fix tree keeps `_no_pose_get`
   after the upgrade (the live defect). The same arm for each read leg step 0
   lists.

2. **The start is honest about its sink.** Perception's startup line names the
   sink class it chose (it already does: `ledger -> store socket` against
   `LogLedger`), and the first `tick_summary` carries whether every read leg is
   bound to the store, so a publish step line can read it instead of inferring
   it from `targets_built` an hour later.

3. **The publish step line**: a brain-and-perception restart in the ORDERED form
   (219 4c) and then, as the arm this brief exists for, ONE deliberate
   perception start with the socket absent (the brain stopped), the brain
   started after it, and the read legs upgrading without a second perception
   restart: `poses_seen` climbing from 0, `targets_built` climbing, `frames_new`
   climbing, the first face target's age on the relay; the window's cost line
   as usual (193 step 7). Counts with queries.

## Not in scope

The follower for an unnamed face (brief 224, gx10-2) and the relay's
`gaze_target()` latch (224's new step). The gallery is NOT a separate fault:
recognition returned with the pose.

## Acceptance

Results 225 with step 0's population, step 1 landed per read leg with its
reverse-apply red, step 2's line, the publish read including the deliberate
wrong-order start that now recovers, and the 2.1 audit row annotated (the boot
race and its repair) in the same push as the code. One receipt (FULL by
`perception/`), announced to gx10-2 with its tree and due time. Report once at
done. Order on gx10-1: results 219's push after gates221c, then 225, then 210
step 4 as his arrivals come.

LANDED, LIVE AND DONE 2026-10-19 11:33Z (gx10-1): code at 8d8be5d3 (gates225 FULL green), the wrong-order publish taken (results 225), records at 7ea5bf4a (results 225, 987 lines; results 227 and 229 updated; the room-model row 718 moved for 225, 227 and 229, rows 719 and 720 byte-identical to before), verified at origin by content because the rebase renamed every commit. Seven read legs, not four, declared as `tick.READ_LEGS`. Owed (results 225 section 9): the face-chain half of step 3 and 227's publish read (the Pi on and him in frame), 230 step 5 (a warm-up gap CONTAINING a turn of his; the 09:18:46Z to 09:21:36Z gap held none, so UNMEASURED, not clean), 229's closing row (his power-on). Open in results 225 section 10: the declared Tier A outage did not occur in 4 of 4 FULL receipts (`qwen38-flash` unbroken since 2026-10-18T21:14:57Z), a read of gx10-1's own wrapper owed before it is a brief.
