# Results 149: the gaze feed survives a restart, and says which silence it is in

**Box: gx10-1's.** Built 2026-10-09 by the gx10-1 worker session against
`docs/tasks/149-the-gaze-feed-survives-a-restart.md`, from the finding at
`docs/results/gaze-feed-runtime-directory-fault.md`. Base `origin/main`
`853acb60` (re-based mid-build from `a1cec75e`; gx10-2's `/health` social block
landed in between and touched `brain/app.py` and `brain/row_keys.py`, neither of
which this change touches).

**In one paragraph.** A brain restart can no longer lose face tracking. The gaze
document moved out of `brain.service`'s `RuntimeDirectory` into perception's own
tmpfs subdirectory, **both sides in one step and by one shared default**, so
there is no env line to forget and a test asserts the producer's and the
consumer's resolved paths are *equal*; the producer now **heartbeats** the
document every 100 ms whether or not anybody is in frame, so an absent document
means the writer is not running and a stale one means it stopped; and the relay
now **names which of six conditions it is in** on `/health` with a row on each
transition, and publishes `passed` against `dropped` over a bounded window with
its denominator, so "the knob is on AND frames are reaching the body" is a
reading rather than an inference. The one thing still needed from the owner is
**removing `PERCEPTION_GAZE_PATH` from `~/.config/hexapod/perception.env`** and
one gated restart of both units -- see §5.

---

## 1. Item 1 -- the path, both sides in one step

**New default, both sides:** `$XDG_RUNTIME_DIR/hexapod-perception/gaze.json`,
with `~/.local/state/hexapod/gaze.json` as the no-`XDG_RUNTIME_DIR` fallback.

* `perception.gaze.default_gaze_path()` -- **new**, and `open_sink` now defaults
  **on**. The sentence it replaces ("NO DEFAULT, deliberately: a writer with no
  reader is the fault, and the reader is the brain-side relay that does not
  exist yet") expired when task 38 Part E landed the relay.
* `brain.body.gaze_relay.default_gaze_path()` -- the subdirectory changed from
  `hexapod` to `hexapod-perception`, transcribed as
  `PRODUCER_RUNTIME_SUBDIR` and held equal to `perception.sev`'s own constant by
  the cross-package test, which is the fifth number that file copies.
* `PERCEPTION_GAZE_PATH=` **set and empty is the OFF switch** on the producer
  side. With a default, "unset" can no longer carry "do not publish", so the
  two cases are separated where they can be told apart: `os.environ.get`
  answers `None` for absent and `""` for blank.

**Why `hexapod-perception` on tmpfs and not `~/.local/state/hexapod` where the
pause file went (task 111 D.7).** Both were available and the asymmetry is a
measurement, not a taste. A pause is a window an operator asked for and must
outlive a reboot; a gaze document is worthless 400 ms after it is written and is
now rewritten 10 times a second for as long as perception runs. On gx10-1 the
state directory is the **engine's NVMe** -- `sev.default_keyframe_dir`'s own
docstring names that device by the page cache it holds and declines to put even
a JPEG trickle on it -- and a permanent 10 Hz rewrite there is a far larger
stream than the one that argument already refused. `hexapod-perception` is the
same subdirectory D.7 moved the SEV keyframes into, and
`deploy/perception.service`'s own note already records that it needs no
`RuntimeDirectory=` line: "the directory is the user's and the writer creates
it". **So no unit file changes behaviour in this task.**

**The hazard item 1 created, and the guard.** An armed-by-default sink means a
*replay* would write the live document and command the robot's head from a room
minutes old -- the same fault `faces_path`/`frame_path` already exist to
prevent. The guard is derived rather than declared per call site, because
`bench/35`'s two call sites are exactly what gets forgotten:
`tick.gaze_sink_path(gaze_path, faces_path)` -- a run that was given a
`faces_path` is not the live robot, and its gaze document goes beside that file
as `gaze-replay.json`.

## 2. Item 2 -- the heartbeat, and which horizon it is pinned against

`HEARTBEAT_DIVISOR = 4`, `HEARTBEAT_PERIOD_MS = TARGET_TTL_MS // 4 = 100`,
`HEARTBEAT_HZ = 10.0`. `GazeDocument.heartbeat()` rewrites the envelope with an
**unchanged `seq`** and a **moving `ts`**; `GazeStage.heartbeat()` calls it when
nothing has written the document for a period, from **one call site at the end
of every tick path** -- the stale tick and the empty-room tick included, which
are the two paths that wrote nothing before.

**THE HORIZON DECISION, stated rather than discovered.** The relay's horizon is
`min(target_ttl_ms(frames) or DEFAULT_TARGET_TTL_MS, MAX_HORIZON_MS)`
(`gaze_relay.py:822`), and the two branches of that `or` are different
quantities wearing one name: `age_ms` is the **document's** age while
`target_ttl_ms` (`:614-629`) returns the newest **TARGET frame's** own `ttl_ms`
and deliberately skips HOLDs. So a heartbeat whose ring holds no target frame is
judged against the 400 ms default, and one whose ring still holds a target is
judged against that frame's TTL.

**Decision: the period is pinned against the FLOOR of both branches, so which
branch applies cannot change the reading.** Every `ttl_ms` the producer can put
on a target is `GazeStage.target_ttl_ms`, defaulting to `TARGET_TTL_MS = 400`;
the relay's no-target default is that same 400 retyped and held equal by a test;
and `MAX_HORIZON_MS = 1500` only *caps* a larger value and can never lower one.
400 ms is therefore the tightest horizon the relay can ever apply to anything
the producer writes, and the period divides it by four, so **three consecutive
heartbeats can be missed and the document still reads fresh**.

**Not derived from `POLL_HZ` (30.0), and the brief offered both.** The poll rate
says how often the reading is taken; the horizon says when the reading goes bad;
it is the second that decides how often this side must write. At 100 ms against
a 33 ms poll the relay sees every heartbeat about three times over, which is
slack in the right direction rather than the thing being chosen. The tick can
afford it: `MAX_PULL_HZ` is 15 Hz (66 ms), so a heartbeat is one write every one
or two ticks.

**It is not a repeat and it is not a frame.** No frame is appended, `seq` does
not advance, and no `ts` inside any frame is touched -- so the module
docstring's rejected option ("emit on a 12 Hz timer, repeating the last
measurement", which is a lie about a measurement and would corrupt E.3's round
trip) is not what this is: a heartbeat is a statement about a **file**. The
relay's cursor is on `seq`, so a poll that reads one counts `unchanged` and
pushes nothing.

**Recovery is bounded by one heartbeat period, not one tick**, and that is the
number pinned: the writer cannot know the file was deleted without writing, so
at most one poll falls in the gap. Measured in the test at a 10 ms tick (a tenth
of the deployed tick, i.e. the worst case): 10 absent polls out of 505, and
**`counters.stale == 0` over a window spanning more than ten horizons** with
nobody in frame the whole time.

## 3. Item 3 -- which silence, and the counter pair

**The vocabulary on `/health.body.gaze_relay.feed.condition`,** six names of
which the brief's four silences are the subset `FEED_SILENCES`:

| condition | what is true | level | harmless |
|---|---|---|---|
| `relaying` | fresh, newest frame commands a target or a hold | INFO | yes |
| `idle` | fresh, commanding nothing: **nobody is in frame** | INFO | **yes** |
| `stale` | the document is there and is not being rewritten: perception stopped | WARNING | no |
| `unarmed` | absent, and never once read since this brain started | WARNING | no |
| `vanished` | absent, and it *was* being read: something deleted it | WARNING | no |
| `faulted` | there and will not parse | WARNING | no |

`relaying` is not a silence and `faulted` already logged above INFO; they are
declared so the vocabulary is **total** and `feed.entries` is a true
denominator. **`unarmed` carries two of the finding's four rows** -- "the path is
wrong" and "perception has not written yet" -- and they are separated by the new
`path_source` field (`default` / `given`; in production `given` *is* the env
override) plus item 1's equality test, which makes the mismatch structurally
hard. That merge is named here rather than claimed away: the relay cannot know
the producer's resolved path, so "the path is wrong" is a two-process question
and no single field on one side can answer it.

**The two-sided pin**, copied from `tools/pytest_clock_shift.py:189-190`: one
test walks a single relay through all six conditions and computes
`unexpected = reached - FEED_CONDITIONS` **and**
`missing = FEED_CONDITIONS - reached`, so a name this relay can emit and has not
declared is red **and so is a declared name no path can reach any more**. The
same shape pins the five `REACH_VERDICTS`.

**Rows.** One `log.log(FEED_LEVELS[condition], "gaze feed: ...")` per
transition, carrying the condition, its sentence, the policy kind, and
`passed / dropped / delivered / queue-dropped / no-client`. Not through
`_log_once`: that fires once per brain lifetime, which is the behaviour that
made twelve minutes of silence produce no line. The rate is bounded by
`CONDITION_DWELL_S = MAX_HORIZON_MS / 1000 = 1.5 s`: a candidate condition must
outlive the longest window any reading here is judged against before it is
reported, and one that does not is counted in `feed.flaps` instead. The first
reading is reported immediately, with no dwell, so `/health` is not blind for
1.5 s after a restart; the lag is named by `feed.observed` (the live reading)
and `feed.settling` (true exactly while the two differ).

**The counter pair, and it is section 0.1's reading.**
`/health.body.gaze_relay.reaching` carries a `verdict` of five values with its
sentence, `body` (a perception face target *delivered to at least one robot
client* within `horizon_ms` -- a live sample with its age beside it, not a
latch), and `pair.open` / `pair.closed`: the deltas of
`passed / policy_dropped / delivered / dropped / no_client` since the window
opened, each carrying its own `for_s` so a reader never divides by a length they
guessed, and `offered = passed + policy_dropped` as the denominator. `closed` is
the last complete `REACH_WINDOW_S = 10 s` window and successive ones are the
step line. The window rolls in `poll()` and is only read in `snapshot()`, so
curling `/health` twice cannot move it.

**The reading that would have caught §0.1 is `relaying` + `withheld`**: the feed
healthy, the knob on `follow`, and the policy dropping every frame. It is driven
in a test by exactly §0.1's mechanism -- `Follow("id:Ryan")` against frames
carrying no `label`, so `frame_who` answers `track:7` -- and asserted:
`feed.condition == relaying`, `policy.policy == follow`,
`reaching.verdict == withheld`, `policy_dropped >= 10`, `passed <= 1`.

`no_client` is a separate verdict from `withheld` because "nothing is connected
to the robot socket" is not the policy withholding, and 4.10.5 says a gaze feed
that reaches nobody is not a fault.

## 4. Item 4 -- the reproduction, and the reverse-apply red

`test_a_restart_shaped_deletion_with_nobody_in_frame_keeps_the_feed` drives the
existing end-to-end `Rig` (producer -> document -> relay -> hub -> robot client
-> body consumer, one clock dial) and does what systemd does: a **`rmtree` of
the document's directory**, not an `unlink` of the file, because the writer has
to put the directory back and that is a different code path. It is done with
**nobody in frame**, which is the whole condition. See §6 for the verbatim red.

## 5. WHAT THE OWNER MUST DO, in order

Nothing in this task is applied. The code and both `*.env.example` files are
changed; the live env files are not touched.

1. **`~/.config/hexapod/perception.env`: remove the `PERCEPTION_GAZE_PATH`
   line.** It is present and uncommented today (checked by key name only, one
   name, value never read or printed), and it points at the old
   `/run/user/1000/hexapod/` path that this change moves away from. With the
   line gone both halves resolve the new shared default and the equality test's
   no-env branch is the one running in production. *Setting it to the new path
   in that file would also work, but then it must be set in `brain.env` too, in
   the same edit -- and `brain.env` does not carry the key today (0 matches), so
   removing is the one-file change.*
2. **`~/.config/hexapod/brain.env`: nothing.** The key is absent there and must
   stay absent.
3. **Restart perception, then the brain** -- in that order, so the first
   document at the new path exists before the relay starts polling it. Either
   order recovers (the relay never latches and the heartbeat is 100 ms), but
   this one leaves no `unarmed` row.
4. **The step line to read after the restart** is the first `gaze.json` written
   at `/run/user/1000/hexapod-perception/` **with nobody in frame** -- which
   before this change could not exist until somebody walked in, so its presence
   is item 2 proving itself. Then
   `curl .../health | jq .brain.body.gaze_relay.feed` should read
   `condition: "idle"`, `harmless: true`, and
   `.reaching.verdict == "idle"`; walk into frame and it becomes `relaying` /
   `reaching` with `pair.open.passed` climbing and `policy_dropped` 0.
