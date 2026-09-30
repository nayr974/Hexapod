# Task 118: the head tap needs the accelerometer; the console's units are this box's

Ryan, 2026-09-30, in the cloud session: "I'd rather you work directly in main
versus opening PRs. Let's tackle all four in order." These are the first two of
the four:
1. fix the phantom head taps (RYAN-DECISIONS 20);
2. make the console's unit table match gx10-1's real units.

The other two, the voice clone brief and the relabel view with the health dot,
have their own numbers.

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `7e40b12`.
- **Repo only:** no box, unit, live store, Pi or robot was touched. Both
  halves go live only by the steps in section 4.

## 1. The head tap (RYAN-DECISIONS 20)

**His ruling:** option (a), "a knock counts only when the accelerometer
agrees", and for the second half, "Keep the double-tap toggle". It is recorded
under Answered in `docs/RYAN-DECISIONS.md` with his words.

**What was wrong** (results 111 and 115): the touch reporter OR-ed two
channels. The pose-jerk channel alone produced 1,095 of 1,111 spikes on
2026-09-28 and 33 phantom double taps in fifteen minutes: the robot's own head
motion, every 20 s, read as a knock.

**What changed** (`body/src/body/motion/touch.py`, body 0.8.4 → **0.8.5**):
- `REQUIRE_ACCEL = True`, a new `TouchReporter(require_accel=...)` parameter
  whose default is that constant. Nothing on the robot passes it.
- In `sample()`, a pose spike with no accelerometer spike beside it is counted
  in `pose_only_ignored` and dropped. It never reaches `_press`, so it never
  goes on the wire.
- A knock both channels see is still one press, counted as `accel`.
- With no IMU, the status line now says no tap can be felt until the
  accelerometer reads, instead of "the pose-jerk channel alone".
- `snapshot()` (the `/status` touch block) carries `require_accel` and
  `pose_only_ignored`. The second is the number that shows phantoms still
  happening and being refused.
- The double tap is unchanged: the brain's `GestureRecogniser` still pairs two
  presses 0.15 to 1.4 s apart into the mute toggle.

Task 115's open weakness (the settle gate does not cover the 20 s motion) no
longer reaches the wire, because that motion is seen by the pose channel only.

**Tests** (`tests/rules/test_body_touch_out.py`, 16 pass):
- The two tests of the pose channel itself now build `require_accel=False`,
  since that channel is what they test.
- New:
  - `test_the_default_is_the_decision`;
  - `test_the_robots_own_head_motion_every_twenty_seconds_never_mutes_it`;
  - `test_a_real_knock_still_mutes_and_unmutes`;
  - `test_a_knock_both_channels_see_is_one_press`;
  - `test_with_no_imu_no_tap_can_be_felt_and_status_says_why`.
- Seen to fail: two hand mutants (the guard deleted, and the default flipped
  to `False`) were both caught, with 2 and 3 anchored `FAILED` lines between
  them. The file was restored, checked by sha256, and read 0 failures
  unmutated.

`uv.lock` was regenerated with `uv lock`. Its diff is the body version line
only.

## 2. The console's units and engines

**What was wrong** (results 116 section 3 item 2): `/api/health` and the unit
routes listed five "units":
- `tts`, `stt` and `tier-b` run on gx10-2 since the speech box moved;
- `tier-a-vllm.service` is retired, and Tier A is the `qwen38-flash` container
  on 127.0.0.1:18300;
- `perception.service`, which does run on gx10-1, was missing.

So the start / stop / restart buttons ran gx10-1's user manager against units
it does not have, and the probes hit loopback ports where nothing listens.

**What changed:**
- `brain/console/health.py`:
  - `UNITS` holds this box's own two units, `perception.service` and
    `brain.service`.
  - A new `engines` list covers Tier A, Tier B, TTS and STT. Each is probed at
    the address the RUNNING BRAIN's config names (`engines_from(brain)`:
    `config.tier_a_url`, `tier_b_url`, `voice.tts_url`, `voice.stt_url`),
    never at a remembered port. `ENGINES` holds the defaults for a brain
    without that config.
  - `health_url()` turns STT's `ws://…/v1/realtime` into `http://…/health`.
  - The engine probes run concurrently and share the 3 s cache with the
    units.
- `brain/console/api.py`: `UNIT_ALIASES` is `{perception, brain}`. `tts`,
  `stt`, `tier_b` and `tier_a` now answer 422 instead of running `systemctl`
  on the wrong box.
- `brain/console/voice.py`: `restart_required` no longer names
  `POST /api/robot/restart {"unit": "tts"}`. It names the box and unit that
  would need it (gx10-2, `deploy/gx10-2/tts-qwen3-vc.service`). The route
  itself is unchanged; getting a clip there is item 3.
- `console/index.html`:
  - a new `enginesTable()` (engine, host, health, ms), with no buttons;
  - Overview shows the units, then the engines;
  - Health's card is "Units and engines", with each engine's probe body.
- `docs/contracts/console-api.md`: the health row gains `engines`, and the
  restart units carry a dated correction.

**Tests:**
- `test_console_api.py`: the health test reads units `{perception, brain}` and
  engines `{tier_a, tier_b, tts, stt}`; the unit actions refuse the four
  engines with 422; and a new
  `test_the_engines_are_probed_where_the_brain_actually_talks_to_them` gives
  the brain a config with non-default addresses and asserts each probe went
  there.
- `test_console_spa.py`: new
  `test_the_engines_are_readings_beside_the_units_never_buttons`.
- Contract suites: 844 passed and 4 skipped before the SPA test was added.

**Seen to fail** (hand mutants, each file restored and checked by sha256, with
the `.pyc` dropped and the mtime pushed forward for the Python ones):

| mutant | result |
|---|---|
| `engines_from` ignores the config and returns the defaults | 1 failed |
| STT's configured URL dropped | 1 failed |
| a restart button planted in `enginesTable` | 1 failed |
| Overview stops drawing `enginesTable(h.engines)` | 1 failed |

## 3. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 488 files
  (population `git ls-files`).
- **The first `make test` was RED,** 2026-09-30 from 01:41:42Z: 6,863
  passed and 2 failed. Both are recorded here because a receipt that failed is
  a result:
  1. **`tests/test_import_smoke.py::test_package_imports[body]`** was mine.
     The test pins body's version, and it still read 0.8.4. It now reads
     0.8.5, which is the point of pinning it.
  2. **`tests/test_prefix_warm_periodic.py::test_the_real_warm_stamps_the_field_the_interval_guard_reads`**
     is a latent defect of the test, older than this change and touching no
     file this change edits:
     - The test builds its fake clock at the REAL `time.monotonic()` of the
       warm, advances it by exactly 120.0, and asserts the loop may fire.
     - The guard computes `since = (a + 120.0) - a`. In floats that is one
       ulp short of 120.0 whenever the sum crosses a power of two. In
       [904, 1024) that is 23,020 of 100,000 values, and in [200, 800) it is
       5,581 of 100,000.
     - This container had booted at about 01:32:51Z, so late in the run its
       monotonic clock sat in that band.
     - **Reproduced deterministically** with `time.monotonic` pinned by a
       pytest plugin: it fails at 957.939 and passes at 1000.3.
     - **The fix is in the test:** it advances by `120.0 + 1e-6`, past the
       boundary rather than on it. The whole file then passes with the clock
       pinned at 957.939.
     - The guard itself is left alone: firing one ulp after 120 s is correct
       for the robot.
- **`make test`** on the final tree, 2026-09-30 01:51:39Z to 01:59:32Z:
  - **6,865 passed, 30 skipped, 1 xfailed, exit 0**, with zero anchored
    `^FAILED `/`^ERROR ` lines;
  - no file was written during the run;
  - the 30 skips are results 114 section 6's population (this box is neither
    GX10).

## 4. For gx10-1

**The tap (body 0.8.5)** is a body deploy, which is gx10-1's (CLAUDE.md, the
route every body version has taken):
1. `uv build body --wheel -o body/env/wheels`;
2. copy the wheel to the Pi and install it with
   `/venvs/apps_venv/bin/pip install --force-reinstall --no-deps body-0.8.5-py3-none-any.whl`;
3. the app's two-call way back;
4. `pip show body`, then the app status and the camera's 200.

After that, `BODY_TOUCH` goes back on. The first read is the `/status` touch
block: `require_accel: true` and `pose_only_ignored` rising while the head
moves. Then one real double knock should mute, and a second should unmute.

**The console change** is brain code (`health.py`, `api.py`, `voice.py`), live
after a gated brain restart. The bundle is live on pull, but until that restart
the old brain's `/api/health` has no `engines` key: the engines table reads
empty and the units table still shows the five old entries. The first read
after the restart:
- Overview's engines table shows four rows at the config's addresses;
- Tier A on 127.0.0.1:18300 answers 200;
- the three gx10-2 engines answer at their configured hosts.

An engine reading "down" at an address the brain really uses is a real
finding. It is not a console fault.
