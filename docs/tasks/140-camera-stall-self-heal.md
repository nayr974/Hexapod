[RE-OPENED 2026-10-12: the second multi-day stall (25.8 h, served at 200 with X-Frame-Age-Ms 93,048,378; the first 22.5 h on 2026-10-04). The premise is the FRAME AGE, not a 503 or a dark frame: the self-heal watches the Pi's X-Frame-Age-Ms (or the sha across two fetches) and takes the daemon's two-call app restart after a stated minutes-frozen bound, a row per heal, the bound printed; results 140. gx10-1's, after the prune and the ~/.cache listing.]

# Task 140: a stalled camera heals itself and stops answering with a stale frame (gx10-1 builds and deploys; body 0.8.8)

**Box:** gx10-1 (gx10-2's session is offline). **Written:** 2026-10-04 by the
planning session. **Results:** `docs/results/140-camera-stall-self-heal.md`.

## Why

On 2026-10-03T23:02:20Z the Pi's `libcamerasrc` stopped delivering (both tee
branches at 0 Hz, `camera_pipeline.last_fault` "jpeg_sink: stalled") and never
recovered; the robot was blind for 22.5 h and could not wake on Ryan's arrival
(his report, 2026-10-04: "The robot has stopped waking up and detecting me").
The camera route kept answering 200 with the same 23:02Z JPEG, so the app, the
daemon and every log read healthy; only perception's `camera_ok=0` (1,347
consecutive ticks) said otherwise and nothing watches it. The only lever was an
app restart, taken by hand at 21:35Z the next day. Locators are from gx10-1's
report and are re-read before use (`camera.py:661-665`, the non-sticky stall).

## Build, three things and no more

1. **The shell rebuilds its own pipeline.** A stall that persists past a stated
   bound (derive it from the stall threshold; tens of seconds, not minutes)
   tears the capture pipeline down and rebuilds it in-process, with a bounded
   backoff and a count; if rebuilds keep failing past a stated number the shell
   exits non-zero so the daemon's own restart policy takes over. Tested by
   sequence with a source that stops delivering: stall, rebuild, frames resume;
   stall, rebuild fails N times, exit.
2. **The camera route stops lying.** A frame older than a stated age answers
   503 with the age, never 200 with a stale JPEG; perception already treats a
   non-200 as no frame. The untidy fixture is a pipeline that is `ok` in state
   and stale in fact.

   **ORDERING PRECONDITION, AND IT IS LOAD-BEARING: this item does not ship
   until the brain-side watcher is armed and PROVEN HEALING.** A 503 makes the
   watcher's observation BLIND, not frozen, so if this wheel lands first the
   self-heal never fires and the whole fault is handed silently to perception's
   dark path -- which is where it sat undetected for 22.5 h and again for
   25.8 h.

   *The mechanism, named so a reader can verify it rather than trust it.*
   `brain/src/brain/body/camera_heal.py`'s `Probe.served` is
   `self.status == 200 and self.sha16 is not None and self.age_ms is not None`.
   Both of the watcher's signals need a served frame: `observe()` takes the
   `not (first.served and second.served)` branch, sets `trigger=False` and
   `confirmed=False`, counts a `blind_observations`, and `obs.frozen` is the
   AND of the two, so the consecutive count resets on every tick and
   `CONSECUTIVE_REQUIRED` is never reached. No `decided` row, no heal, ever.
   `tests/rules/test_camera_heal.py::test_a_camera_that_will_not_answer_is_
   not_healed` drives exactly that with `status = 503` and asserts
   `heals == 0`, `rows == []` and `reading() == "blind"`. The brain-side
   module's decision 1 states the same thing from the other side: "A camera
   answering 503 or refusing connections is perception's DARK path."

   *And what "proven healing" means, stated so it cannot be read as "the
   watcher is running".* Not `BRAIN_CAMERA_HEAL_ARM=1` in the environ, not a
   `decided` row, not a green `/health`: **a `body.camera_heal_outcome` row
   from a heal that actually RAN against a real freeze, carrying
   `restart_ok: true` AND `healed: true`** -- the camera came back, which that
   row asserts on the camera's own readings (`age_after_ms` inside the bound
   and `sha_changed: true`), not on what the daemon said. `healed: false`
   beside `restart_ok: true` is the watcher working and the camera not coming
   back, and it is NOT this precondition met: it says a restart is not the fix
   for that freeze, which is a reason to hold this item rather than to ship
   it. Until such a row exists, the 503 would be removing the only instrument
   that has ever caught this fault and replacing it with the one that did not.
3. **The brain says so.** When perception's `camera_ok` has read 0 for longer
   than the rebuild bound plus a margin, the brain's `/health` shows the camera
   as down with the duration, and the console shows it. No new ledger row, no
   new counter beyond what exists (Ryan, 2026-10-03, on excess instruments);
   the question this answers is "is the robot blind right now".

Body 0.8.8 by the documented wheel route, deployed when built; brain side by
worktree, four gates, gated restart (`--courtesy-seconds 0` once Ryan has
cleared it in that session; until then the gate as it stands). Report once, at
done, plain words first.

## Not in scope

Why `libcamerasrc` stalled (record what the Pi's journal says for that minute
and stop), any change to the wake path, any change to mute.
