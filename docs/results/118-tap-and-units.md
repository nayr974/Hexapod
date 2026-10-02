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

**Dated correction, 2026-10-01:** the store says **37** phantom double taps, not
33, and 18 of them landed muted, not 17. The query and the breakdown are in
section 5.6; the 33 above is the figure that circulated and it is superseded.
Nothing else in this section depends on it.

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

## 5. The mute path, end to end (2026-10-01, before the 0.8.5 wheel)

Ryan ruled on entry 20 before the wheel was built. **His ruling, verbatim:** "I
would like the same action to mute and unmute, a double tap to the head detected
by the accelerometer, and the mute should mute in one place (not two different
mute mechanisms, one on the robot and one in the brain for example)". Planning
made the trace below the first step, on the grounds that 37 of his turns had
landed while `state.mute` read true.

- **Who and where:** gx10-1, a read-only analyst session, repo at `af5a6b85`.
  Nothing was edited but this file; no code, no unit, no Pi, no restart.
- **The store** was opened read-only (`file:…?mode=ro`, `uri=True`) at
  `~/.local/share/hexapod/hexapod.db`. Every count below is next to the query
  that produced it. `ledger` has no `event` column; the event name is
  `json_extract(json,'$.event')`.

### 5.1 There is one mute, so there is nothing to unify

**The ruling's "one place" requirement is already met in the code.** A reader
skimming for a re-plumb will not find one, and should not look for one.

| role | where |
|---|---|
| the state | `state.mute`, bare-scalar json — `brain/body/mute.py:85-86`, written at `:217-219` |
| the only writer | `brain/body/mute.py:197-245` (`MuteSwitch.set` / `.toggle`) |
| the only enforcement | `body/shell/audio.py:1911-1915`, `MuteGate.send` |
| reader, the wire | `brain/body/server.py:199`, `ConvergeState.frames()` re-push on every reconnect |
| reader, the display | `brain/console/overview_views.py:179-184`, via `muted_from_row` |
| reader, the robot | `body/shell/audio.py:3925` |
| derived flag | `body/frames.py:764-765` — `state.muted`, written only from the brain's frame |
| mirror | `knobs.robot.mute` (`mute.py:92`, `console/knobs.py:166-170`), deliberately absent from `APPLIERS` (`knobs.py:267-276`) |

`tests/rules/test_one_mute.py:206-212` already pins this by walking every file
under `brain/src/brain` with `ast` and asserting `("state","mute")` is written in
exactly one file, exactly once. The double tap is already the same toggle as the
console's button: `brain/body/gesture.py:409-411` calls
`switch.toggle(source="gesture")` on the one object `app.py:2081` builds.

**The robot side was searched and is clean.** No independent mic gate, no VAD
suppression, no capture stop, no local toggle anywhere under `body/src/body/`.
The old app's 1.5 s TTS self-mute window and its text/echo gates were
deliberately not carried, and `body/shell/audio.py:18-45` says so. The body holds
no mute opinion of its own.

### 5.2 What the mute actually gates: the uplink, and capture is not stopped

`MuteSwitch` gates nothing in the brain. It writes the row, mirrors the knob,
pushes a `mute` frame and logs. The only thing that stops audio is the robot's
own `MuteGate.send`, which drops the PCM **before** `ws.send_bytes`
(`body/shell/audio.py:1911-1915`); `MicUplink` is handed `gate.send` and never
holds a socket (`:2544-2545`).

- **Nothing in `brain/turn/`, `brain/gateway_voice/` or `brain/mind_loop/` reads
  the mute row.** Every `mute` hit in those three packages is the English word in
  a docstring (`turn/gates.py:14,563`; `turn/gate.py:14`;
  `gateway_voice/ingest.py:20,24,42`; `gateway_voice/session.py:182,932`;
  `gateway_voice/floor.py:31,178`; `gateway_voice/gates.py:650-655`).
  `brain/mind_loop/` returns nothing at all.
- **Capture is not stopped.** The `RawInputStream` stays open and the queue keeps
  filling; mute stops the send. "Muted" and "the microphone is closed" are
  different facts and only the second is a privacy claim.
- STT output reaching the turn loop is therefore not gated. It is simply never
  produced, because no audio arrived.

### 5.3 The robot spoke for two days while muted. That is a scope decision for Ryan, not a defect

This is the paragraph that explains the complaint. With the microphone shut, the
robot still talked:

```sql
select coalesce(speech_outcome,'NULL'), count(*), sum(coalesce(spoken_ms,0))
  from turns where role='assistant' and ts >= '2026-09-29T18:47:55.292Z' group by 1;
-- ('silent', 3, 0)   ('spoken', 34, 198670)
```

**34 of 37 replies spoken, 198.67 s of speech, across two days with
`state.mute` true.** From the room that is indistinguishable from a mute that
does not work, and it is almost certainly what the ruling is reacting to.

It is not a second mechanism and not a stale row. These are robot-INITIATED
turns: `brain/mind_loop/presence.py:457-470` builds them with `via=None`,
`trigger="presence"`, and nothing on that path consults the mute. The mute's
scope is the uplink, by construction.

**RULED 2026-10-02 05:2xZ, entry 27 closed. His words: "muting should not
silence speech."** So mute means **stop listening, and only that**; the
self-start path is unchanged and there is no build. The 34 spoken replies below
are **intended behaviour**, not a defect -- a muted robot that still talks is
what he wants, and the complaint his report was really about was the repeat.

**The paragraph as written before the ruling, kept because the reasoning stands:**
whether "mute" should also stop the robot's own voice is outside his words and
is not assumed here. It is a decision, and it is being put to him. If the
answer is yes it is a new gate on the mind-loop path, not a unification, and it
is not part of the 0.8.5 deploy.

### 5.4 The 37 turns, and what a state row can answer

```sql
select key, ts, updated_at, writer, json from state where key = 'mute';
-- ('mute','2026-09-11T07:04:48.435Z','2026-09-29T18:47:55.292Z','brain.console','true')

select json_extract(json,'$.trigger'), json_extract(json,'$.via'), count(*), min(ts), max(ts)
  from ledger where json_extract(json,'$.event') = 'turn_admitted'
   and ts >= '2026-09-29T18:47:55.292Z' group by 1, 2;
-- ('presence', NULL, 37, '2026-09-29T18:48:09.124Z', '2026-10-01T19:48:30.018Z')

select count(*) from ledger where json_extract(json,'$.event') = 'turn_admitted'
   and json_extract(json,'$.via') = 'voice' and ts >= '2026-09-29T18:47:55.292Z';
-- (0)

select ts from ledger where json_extract(json,'$.event') = 'turn_admitted'
   and json_extract(json,'$.via') = 'voice' order by id desc limit 1;
-- ('2026-09-29T18:47:22.956Z')
```

All 37 are presence wakes. The last microphone turn in the store predates the
mute by 32.3 s, and there has not been one since. The mute held.

**The instrument lesson, and it was paid for three times in one day.** A `state`
row answers "what is it now" and never "how long": there is one row per key, so
`updated_at` is the last WRITE, not the last CHANGE, and a re-write of the same
value moves it. On 2026-09-28 one read of `state.mute` became "muted since
05:18:56Z" in seven messages across an unmute at 06:36Z, 20 turns and a re-mute
at 09:05Z. The same row was then read a third way in this trace. History must
come from the ledger.

**And the reason the question had no answer: a gesture toggle writes no ledger
row.** `brain/app.py:2081-2084` constructs
`MuteSwitch.for_hub(self.store, self.hub, session_id=cfg.session_id, writer=TELEMETRY_WRITER,)`
with **no `ledger=` argument**, so `self.ledger is None` at `mute.py:229` and the
line is skipped. Confirmed in the store: all 185 `mute`/`unmute` rows are the
console's, and the 37 gesture toggles of 2026-09-28 survive only as the `muted`
field on their own `body.gesture` rows.

```sql
select json_extract(json,'$.event'), json_extract(json,'$.action'), count(*), min(ts), max(ts)
  from ledger where json_extract(json,'$.action') in ('mute','unmute')
    or json_extract(json,'$.event') in ('mute','unmute','body.gesture') group by 1, 2;
-- ('robot_action','mute',   93, '2026-09-11T07:04:48.436Z', '2026-09-29T18:47:55.292Z')
-- ('robot_action','unmute', 92, '2026-09-11T15:18:39.234Z', '2026-09-29T08:40:59.066Z')
-- ('body.gesture', NULL,    37, '2026-09-28T06:58:36.915Z', '2026-09-28T12:20:18.466Z')
```

**This is the gap to close.** With it closed, "how long has it been muted" is a
ledger query from either asker instead of a guess off one row.

### 5.5 `clients` does not mean the robot heard it

The mute's answer carries a `clients` count and the console's own docstring
(`console/api.py:788-795`) claims "0 means the Reachy is not connected and the
frame went nowhere". A non-zero count proves nothing about the robot:

- `ConsoleAPI.broadcast` returns `len(self.hub.clients(session))`
  (`console/api.py:788-805`), and `Hub.clients` (`body/hub.py:128-129`) returns
  **every** client of the session including `kind="web"` console sockets.
  `Hub.broadcast` delivers to all kinds.
- All 185 rows read exactly `clients=2`:
  ```sql
  select json_extract(json,'$.clients'), count(*) from ledger
    where json_extract(json,'$.action') in ('mute','unmute') group by 1;
  -- (2, 185)
  ```
- **Whether either of those two clients was the robot is NOT ESTABLISHED**, on
  any of the 185 rows, by this trace or any other.
- Worse: the `mute` frame is not `guaranteed` — only `run_state` is
  (`body/hub.py` `broadcast`) — so on a full 256-frame robot queue it would be
  **silently dropped**, leaving the row true and the microphone live, and the
  switch could not tell. No `robot-overflow` abort exists in the store
  (`select … where json_extract(json,'$.reason') like '%overflow%'` returns no
  rows), so this has not been observed; it is a hole in the design, not an
  incident.

### 5.6 The parity numbers, corrected, and the all-history leak rate

**Superseding the 33 phantoms / 17 muted that has been circulating (mine, and
also in section 1 above and RYAN-DECISIONS 17), the store says 37 and 18:**

```sql
select json_extract(json,'$.gesture'), json_extract(json,'$.fired'),
       json_extract(json,'$.suppressed'), json_extract(json,'$.muted'), count(*)
  from ledger where json_extract(json,'$.event') = 'body.gesture' group by 1,2,3,4;
-- ('double_tap', 1, '', 0, 19)
-- ('double_tap', 1, '', 1, 18)
```

37 rows, all on 2026-09-28, all fired, none suppressed: **19 landed unmuted, 18
landed muted**, the last at 2026-09-28T12:20:18.466Z with `muted=1`. 2,248
`body.touch` edge rows, also only that one day. An odd phantom count left him
muted; an even one would not have. That is the parity gx10-2 named, in the
store's own numbers.

**The leak rate over all history: 1 in 382.** Reconstructing the 75 muted
intervals from the 185 console rows and counting voice admissions inside them,
scoped to the live session:

```sql
-- intervals built in python by pairing mute -> unmute over:
--   select ts, json_extract(json,'$.action') from ledger
--     where json_extract(json,'$.action') in ('mute','unmute') order by ts;
-- then per interval (s, e):
select count(*) from ledger where json_extract(json,'$.event') = 'turn_admitted'
   and json_extract(json,'$.via') = 'voice'
   and json_extract(json,'$.session_id') = 'reachy' and ts > s and ts < e;
-- summed: 1    (total voice turn_admitted on 'reachy', whole store: 382)
```

The one is a boundary race, not a leak: mute written 2026-09-20T00:55:36.292Z,
the turn's `commit_ts` 1789865737.289 = 00:55:37.289Z, so the speech was already
in flight 1.0 s before the row was written.

**The scoping IS the finding, and the first pass got it wrong.** Unscoped, the
same query returned **41**, and I reported 41 before checking. 40 of those were
`bench-56-A/B/C/D` harness sessions injecting synthetic `via='voice'` turns, not
the robot's microphone:

```sql
select session_id, source, count(*) from turns
  where ts > '2026-09-21T06:55:41.470Z' and ts < '2026-09-21T14:53:26.209Z' group by 1,2;
-- bench-56-A…/B…/C…/D…: 10 'voice' + 10 NULL each;  reachy: 5 NULL
```

A count over `turns` or `turn_admitted` that does not name `session_id='reachy'`
is a count over the bench as well as the robot.

### 5.7 `turns.source` NULL is by design, and the trap it sets

`brain/turn/engine.py:4551`, in `_persist_user_turn`:

```python
"source": run.turn.via if run.turn.via in ("voice", "web") else None,
```

The column's CHECK allows only `voice | web | overheard`. `via` is `"voice"` at
`gateway_voice/session.py:3406,4371` and `body/server.py:533,601`; `"web"` at
`console/api.py:1759`; and **`None`** at `mind_loop/presence.py:465` and
`mind_loop/deliver.py:642,665`. So every robot-initiated turn stores NULL, and
always has. `'overheard'` has its own path (`engine.py:1438`).

```sql
select substr(ts,1,10), coalesce(source,'NULL'), count(*) from turns
  where role = 'user' and ts >= '2026-09-25' group by 1, 2 order by 1, 2;
-- 2026-09-25  NULL 13 | voice 32
-- 2026-09-28  NULL 21 | voice 71
-- 2026-09-29  NULL 15 | voice 20
-- 2026-09-30  NULL 21
-- 2026-10-01  NULL 15
```

**This is not a regression and not the same question as the mute.** The 28th
carried `voice` because Ryan spoke; since the mute he has not, so only presence
wakes remain.

**The trap, written down because it was nearly walked into:** an after-read
filtering `source='voice'` over the last two days returns an EMPTY window, and
the emptiness would have been reported as a result. A filter on a column whose
NULL is a design choice is a filter that can manufacture a zero. The population
to name is `via`/`trigger` on the `turn_admitted` ledger row, not `turns.source`.

### 5.8 What the 0.8.5 deploy needs, and the two brain one-liners

**The wheel needs no re-plumb.** Section 4's four steps stand unchanged, then
`BODY_TOUCH=1` and the Pi `body` app restart. What kills the 20-second phantom is
already written: `body/motion/touch.py:168` `REQUIRE_ACCEL = True` and `:514`
(`pose_spike and not accel_spike and self.require_accel` → counted in
`pose_only_ignored`, sent nowhere). The toggle shape is untouched, which is the
"same action to mute and unmute" half of the ruling. No brain change, no
perception change, no store migration.

Two separate brain items, each one line, each needing a gated brain restart, and
neither blocking the wheel:

1. **`brain/app.py:2081-2084`: pass a `ledger=` sink to `MuteSwitch.for_hub`,**
   so a gesture toggle writes the same `mute`/`unmute` row the console's does.
   This is 5.4's gap and it is the one that makes the mute's history readable.
2. **Count robot-kind clients, not all clients** (`brain/body/mute.py:162-169`
   and `console/api.py:788-805`), so `clients` means what both docstrings claim.
   This is 5.5.

### 5.9 The Pi's running body version, ESTABLISHED from the Pi before the install

Section 5.9 was written as an open question and was closed thirty minutes later
by reading the robot rather than a document. Recording both, because the open
state is the lesson:

Three figures were in circulation -- **0.8.4** (`docs/HANDOFF-PLANNING-SESSION.md:19`
and `docs/RYAN-DECISIONS.md:132`), **0.8.1** (carried in a separate gx10-1 trace
the same day), **0.8.5** (`body/pyproject.toml:60`, the repo) -- and 0.8.3, 0.8.4
and 0.8.5 are all committed (`9a6ba7d0`, `84c5d24f`, `4cf1e3b9`), so the repo
could not answer which was installed.

**The Pi answers it. Read at 2026-10-01T22:52Z, before any install:**

| read | answer |
|---|---|
| `/venvs/apps_venv/bin/pip show body` over ssh | `0.8.4` |
| `http://192.168.88.2:8765/status` -> `version` | `0.8.4` |
| the same `/status` -> `config.touch_enabled` | `False` |
| -> `config.env_file`, `config.env_keys_read` | `/venvs/apps_venv/lib/python3.12/.env`, 41 |
| -> `touch_out` | `null` |

So **0.8.4 was deployed and 0.8.1 was never a deployed-version claim at all** --
it was the code-ancestry figure for the person-gaze branch (the files are
ancestors of the 0.8.0 -> 0.8.1 bump, which makes them present in 0.8.4 too).
Two traces carried two numbers that were answers to two different questions, and
only one of them was about what is installed. No body versions were skipped.

**And `config.env_file` is why this read mattered more than the version did.**
The shell DOES read an env file: `pick()` takes the process environment first and
the file second, `load_dotenv`'s order (`body/shell/config.py:587-594`), with the
path a literal `DEFAULT_ENV_FILE` overridable by `BODY_ENV_FILE`
(`config.py:42`). "The shell reads no env file" is recorded in CLAUDE.md as a
claim that would have sent `BODY_TOUCH` down a different route. The running app
names the file it read and the count of keys it got from it, so the first move is
to ask it.

## 6. The 0.8.5 deploy, taken 2026-10-01T22:52Z

Operational, taken at the step line, not held for his word -- he has authorised
robot deploys in those terms ("I shouldn't need to be the one to do it and I
authorize any and all deploys to the robot", 2026-09-23). The route is the one
every body version has taken, NOT `make robot-build-wheel` and NOT
`make robot-deploy`, both of which drive RRRobot's wheel and deploy script.

| step | result |
|---|---|
| `uv build body --wheel -o body/env/wheels` | `body-0.8.5-py3-none-any.whl`, 463,589 bytes, sha256 `13dfe983e2c9adeb` |
| way back, written FIRST | `/venvs/apps_venv/lib/python3.12/.env.bak-20261001T2252Z`, 13,163 bytes, sha256 `33407ab368336ff6` |
| copy, sha re-read on the Pi | `13dfe983e2c9adeb`, matches |
| `pip install --force-reinstall --no-deps` | uninstalled 0.8.4, installed 0.8.5 (`--no-deps` load-bearing; the Pi has 5.9 G free, 56 % used) |
| `pip show body` | `0.8.5` |
| `BODY_TOUCH` | `0` -> `1`; still 41 assignments, 13,163 bytes, and every non-`BODY_TOUCH` line byte-identical to the backup |
| app restart, the daemon's two-call way back | 22:52:31.336Z: `stop-current-app` HTTP 200, polled to `null`, `start-app/body` HTTP 200 `starting`, polled to `running` |
| `/status` after | `version 0.8.5`, `config.touch_enabled True`, `touch_out` populated where it was `null`, `link.connected true` |
| `camera/latest.jpg` | HTTP 200 |

**The producer is alive and the guard is armed.** `touch_out` now reads
`require_accel = True`, `imu = 'ok'`, `pose = 'ok'`, `read_errors = 0`,
`poll_s = 0.02`, `settle_s = 0.35`.

### 6.1 WHAT THE FIRST 90 SECONDS DO NOT PROVE

Ninety seconds, seven samples of `/status` at 15 s intervals, 22:53:18Z to
22:54:48Z:

| | start | end |
|---|---|---|
| `samples` | 1,524 | 5,918 |
| `spikes` / `spikes_accel` / `spikes_pose` | 0 / 0 / 0 | 0 / 0 / 0 |
| `pose_only_ignored` | 1 | **1** |
| `frames_sent` / `frames_dropped` | 0 / 0 | 0 / 0 |

**This is not evidence that the phantom is cured, and it must not be read as
any.** `pose_only_ignored` did not climb and `spikes_pose` stayed at 0, which
means the guard had nothing to reject: there were no pose spikes in the window at
all. The 2026-09-28 phantoms came from **the robot's own commanded head motion**
settling like a knock, and the robot was idle throughout -- so the window did not
contain the condition the phantom needs. The single `pose_only_ignored = 1` is
from the startup settle (`unsettled_samples` was 95 at the first read), not from a
phantom refused.

What would establish the cure is a window **with** head motion and
`spikes_pose > 0` while `frames_sent` stays 0 -- i.e. the guard observed
rejecting the thing that fired 37 times. What establishes the FEATURE is Ryan
tapping: `spikes_accel` and `spikes` rising together, `frames_sent` incrementing,
one `body.gesture` row with `gesture='double_tap'`, and `state.mute` inverting
once per tap pair. `frames_sent` is the discriminator between a producer that is
silent and one that is broken, and it currently reads 0 for the first reason.

**A clean sweep in a window that could not have failed is the shape of evidence
this project has been wrong about before.** It is recorded here as a null, not a
pass.

## 6.2 The cure, observed with the condition present (2026-10-02)

Section 6.1 recorded a null. The robot answered it.

Across the 0.8.5 process and then 0.8.6, with Ryan tapping:

| read at | `frames_sent` | `spikes_accel` | `spikes_pose` | `pose_only_ignored` |
|---|---|---|---|---|
| 22:54 (first taps) | 18 | 9 | **0** | 3 |
| 02:08 (before the 0.8.6 window) | 26 | 13 | **0** | 6 |
| 02:26 (0.8.6, 17 min up) | 30 | 15 | **0** | 11 |

**`spikes_pose` is 0 at every read and `pose_only_ignored` keeps climbing** -- so the
pose channel is still firing and the guard is still refusing it, which is the
measurement 6.1 said was missing. On 2026-09-28 the same counters read
**1,095 pose against 16 accel**, and 33 of those reached the brain as phantom
`double_tap`s. Since `REQUIRE_ACCEL` went live: **twenty pose-only events
refused, zero phantoms delivered.**

## 7. body 0.8.6: the mute cue, deployed and verified 2026-10-02

Ryan, verbatim: **"the double tap action should make a sound"**.

### 7.1 The deploy

Window **02:09:02.168Z -> 02:09:20.383Z, 18.2 s**, only the Pi's `body` app
down; brain, perception, Tier A, STT and TTS all stayed up. Route as every body
version has taken (NOT `make robot-build-wheel`, NOT `make robot-deploy`, both
of which drive RRRobot's wheel and deploy script):

| step | result |
|---|---|
| `uv build body --wheel -o body/env/wheels` | `body-0.8.6-py3-none-any.whl`, 467,422 B, sha256 `7aa0dc85bd3af94f` |
| sha re-read on the Pi | matches |
| `pip install --force-reinstall --no-deps` | 0.8.5 uninstalled, 0.8.6 installed; `pip show body` -> 0.8.6 |
| env | **unchanged** -- `BODY_TOUCH=1` was already set, and the cue needs no env |
| daemon two-call | `stop-current-app` 200, polled to `null`, `start-app/body` 200, polled to `running` |
| after | banks **9 -> 11** (`mute_on`, `mute_off`), `link.connected`, health audio/motion ok, camera 200 |

Way back: the 0.8.5 wheel, sha `13dfe983e2c9adeb`, already proven on this robot.

### 7.2 Verified live: three taps, three cues, one to one

    02:25:53.428Z   double_tap  fired=1  muted -> 0   (unmuted)
    02:25:56.242Z   double_tap  fired=1  muted -> 1   (muted)
    02:25:58.982Z   double_tap  fired=1  muted -> 0   (unmuted)

`state.mute` = `false`, writer **`brain.body`**, `updated_at` **02:25:58.982Z**
-- the third gesture row to the millisecond.
`sfx.mute_cue` = `{"played": 3, "suppressed_beeps": 0, "suppressed_speaking": 0}`.

**Three state changes, three cues, one to one: no double-chirp, no missed
chirp**, in both directions, from the same gesture. Entry 20's "the same action
to mute and unmute" and "the double tap action should make a sound" are both
satisfied by one mechanism.

### 7.3 The clause that mattered, visible on the robot

The body booted at 02:09:20Z. The brain's converge pushes mute state on every
connect (`brain/body/server.py:199`, absolute state), so the body received
`muted=true` seconds after boot -- and **`mute_cue.played` sat at 0 for sixteen
minutes**, moving only on the three real changes.

**The first mute frame of a process is an observation, never a sound.** That is
the design's load-bearing clause and this is it holding in the field, not in a
test. It is also the reconnect case: a re-push is **byte-identical** to the
frame that caused the change (`frames.mute` writes no `ts` and the server stamps
none), so only a comparison against a cue-owned `bool | None` can tell them
apart. All three naive shapes were seen failing in the real handler first; the
`ts` comparison failed worst -- it chirped at boot, stayed **silent on the
actual tap**, and went blind to the real change while being quiet across ten
flaps by accident.

### 7.4 A ruling corrected by a test, and the peak that moved

The ruling was `ACK_PEAK` parity, 0.18. `tests/rules/test_body_sfx.py:518` does
not look the ack bank up by name: it measures **every** rendered bank and
asserts that **exactly one** is ascending AND 0.18 peak AND under `ACK_MAX_S`.
An ascending unmute cue at 0.18 is all three, so it joins the `ack` -- which is
sent on **every admitted turn**.

Amending that test would have deleted the only check against two sounds a
listener cannot separate. **So the peak moved instead: `MUTE_CUE_PEAK = 0.16`**,
quieter than the ack rather than louder, outside its band in the same direction
and by the same margin `greeting` already is. Tones 392/784 Hz, descending for
mute and ascending for unmute, one variant each -- a cue that reports a state
must sound the same every time or the sound carries no information.

### 7.5 NOT ESTABLISHED

- **How it sounds.** `played: 3` says the clip reached the speaker. It does not
  say the rising and falling tones are distinguishable from each other, or from
  the `ack`. 392/784 Hz at 0.16 is a first guess, marked in the code as for
  Ryan's ear and not inherited as correct -- literally true here, because the old
  app made no sound on a mute. **If it is confusable with the acknowledgement,
  that is a 0.8.7 and not something to live with.**
- **`suppressed_speaking` has never fired.** 0 across every read; he tapped into
  silence all three times. So the cost of the speaking guard -- a tap during a
  reply makes no sound -- is still unmeasured, and that counter is the thing to
  read back in a few days rather than decide now.
- **Whether the cue should leave a ledger row** rather than only a `/status`
  counter. The *cause* is attributable (`body.gesture`, and the mute row), the
  *sound* is not.

### 7.6 A two-of-three version bump, caught by the third place

`body/__init__.py` and `body/pyproject.toml` were bumped to 0.8.6 and
`tests/test_import_smoke.py`'s `VERSIONS` was not. It went red on
`assert '0.8.6' == '0.8.5'` and cost a 16-minute receipt. That pin's own comment
predicts exactly this: *"it went red because the bump was made here and not
there; that is the whole point of pinning it."*

The pin was updated and its history line extended. It was **not** taught to read
`pyproject.toml`, which would have deleted the guard. **Three places hold this
version, and the third is the one that notices** -- the same family as
`mint_withheld` and the swallow row: an instrument has to sit somewhere the
change does not naturally reach.

## 8. The open list, 2026-10-02 ~03:00Z

Ten named tasks, in the order I would take them. Each carries its evidence, so
none of them has to be re-derived from a coordination channel.

**ORDER, REVISED 2026-10-02 after 8.1a: 8.5 IS FIRST, ahead of the diariser
split.** Every abort finding of the night rests on the same missing number, and
until it exists Ryan's testimony is the only measurement of what the robot said
out loud. The rest of the order stands.

**8.5 has two halves and two publishes:**

- **(a) the body side** -- `samples_out` on the `body.speaker` ledger row, and
  the playback figure derived from it. A **body wheel on the Pi**, by the route
  every body version has taken (`uv build body --wheel`, scp,
  `pip install --force-reinstall --no-deps`, the daemon's two calls, `pip show`,
  app status and the camera's 200). Not held for Ryan's word.
- **(b) the brain side** -- `run_aborted.speaking_audio_ms` reading the Pi's
  count instead of the brain's own stamp, plus a reader in the console.

**How it is tested, which is the part that matters here.** The test calls the
**WRITER** -- `audio.py`'s snapshot -- and is **seen to fail with the field
absent**, because a test written after the field exists cannot show that the row
was ever missing it. **The untidy fixture is the one to build: an abort AFTER
playback completed, where the old reader says 0 and the new one says the full
length.** That is the case 8.1a could not distinguish and the only one that
proves the fix.

**The first live read is one deliberate barge during a BENCH session, never his.**
The live session is never a bench.

### 8.1 WAITS ON RYAN: which turn did he see vanish?

He reported, verbatim: *"Now I see it has removed turn 2 from the log but the
robot fully spoke it."* **Three mechanisms were checked and all three are
refuted:**

- the reseed dropped nothing (`dropped: 0`, `promises_cut: 0`, every row today);
- the console's `/api/turns` route (`brain/console/api.py:1133`) reads the
  **`turns` table** with `order id desc` and a limit, so the history region's
  rebuild cannot remove a row from it;
- the window cap did not reach it -- only **7** turns exist with `id > 7969`,
  well inside the panel's limit of 20 or 60.

Turn 7969 is in the table and should be on his panel. **The one genuinely
missing thing in that stretch is a REPLY, not a turn:** turn 7974 is a user turn
whose run (`rbd9b3aefa4cb`) aborted and never persisted an assistant turn, so
the panel shows him speaking twice with one answer. The open question is narrow:
**his line or the robot's reply, and the 02:26 one or the 02:29 one.** It is not
answerable from the rows.

### 8.2 The diariser has never split correctly: 6 of 6 false

Census over 135 `turn_marks` rows with a speaker block since 2026-09-25:
**6 splits, 6 of 6 with `n_present == 1`**, always exactly
`['speaker_1','speaker_2']`, `speaker_2` taking the majority five times
(0.571, 0.833, 0.714, 0.8, 0.571) and once `majority: None` at 0.0.

Cheapest mitigation, needing no diariser change: **when `n_present == 1`, refuse
the split and collapse to the single speaker.** The turn already carries
`n_present` at the moment the decision is made.

**And the fix must make them APPEAR, not merely stop them.** The console's
diariser-review panel (`console/index.html:4243`) filters to
`role === "user" && x.speaker && x.speaker_epoch && x.turn_seq != null`, so a
split turn -- which has no `speaker` -- is invisible on the one surface built to
review diarisation.

### 8.3 `second_pass_truncated` on 21.5% of his turns

**29 of 135**, including **18 on 2026-09-28 alone with zero splits** -- the day
whose transcripts we have been reading as complete. Five times more common than
the split and with no complaint attached, which is why it went unnoticed.

`second_pass_chars`, `second_pass_ms` and `second_pass_truncated` are fields
**we** write, so **read our own writer before anything is said to gx10-2**: what
does the flag bound -- a character cap, a time budget, a buffer? If the cap is
ours the fix is ours.

### 8.4 The history region collapses 20 turns to 4 at `iv_proposal` turns

    02:27:29.754   turns=20  blocks 5 -> 6
    02:27:37.610   turns= 4  blocks 0 -> 1      <- rebuild
    02:27:50.717   turns= 6  blocks 1 -> 2

Turn 7972 is an `iv_proposal` stamped 02:27:37.066Z, 544 ms earlier. Recurs
today at 00:46:53 (26->8) and 01:10:26 (22->8). `dropped` is 0 throughout, so
nothing is discarded by the reseal -- the region simply restarts. **This changes
what the MODEL sees, which is a different harm from the console's view** and is
not the cause of 8.1.

### 8.5 `run_aborted` does not record what reached the room

It carries `speaking_audio_ms: 0` while **0.32 s was audible** -- 0.64 s
synthesised, `cleared_samples: 5120` at 16 kHz discarded. I had to read the
Pi's speaker counters to find out. **Fold in two more outcome values:**
`speech_outcome = 'cut'` (turn 7986, 12,190 ms spoken then stopped) and the NULL
outcome (turns 7935, 7988). Four `spoken`, one `cut`, one NULL in his last six
replies -- a third not completing normally, and the surface his complaint lives on.

### 8.6 Re-read the recap knob at thirty to forty turns

`BRAIN_RECAP_TAIL_LINES=0` since 02:35:53Z. After-read so far: **six replies,
fifteen pair comparisons, zero cross-turn sentence overlap, zero
self-repetition** -- against turns 7969 and 7971 sharing **3 of 3/7** at a 25.6 s
gap before.

**It is a weak zero and must not be called good yet.** The base rate was one
overlapping pair in a ten-turn window, so fifteen clean comparisons do not
separate "fixed" from "did not recur". Same shape as 6.1's ninety seconds.

**ANSWERED at ten turns, 2026-10-02 03:13 — and now it can be called good.**
Ten assistant turns since the knob, 02:51:10 to 03:13:40:

    45 pair comparisons        0 cross-turn sentence overlap
    self-repetition            0 replies
    BEFORE, matched window     1 pair -- 7969 & 7971, 3 of 3/7 shared, 25.6 s gap

**With the boundary stated, because zero-in-45 is also consistent with a quiet
hour.** What makes it more than that is the SHAPE of the before case: 7971
contained **all three** of 7969's sentences while answering a question that
shared **zero words** with 7969's. That is a whole reply re-said, not a
near-miss that regression to the mean explains away, and nothing of that shape
appears in forty-five comparisons. **Good enough to close; not good enough to
stop looking at.**

**The outcome distribution across those ten is the number to carry into 8.5:**
`spoken` 8, **`cut` 1, NULL 1**. Two of ten replies did not complete normally on
an evening when nothing was wrong with the engines and he was simply talking --
a **20% rate**, not an edge case. The `cut` one (7986) spoke 12,190 ms and
stopped; the NULL one (7992) has 401 chars and no outcome sixteen minutes later.
Neither says what reached the room.

### 8.6a CORRECTED, 03:16Z: I did not filter by session, and it changed two numbers

**My after-read mixed sessions.** One of the "ten" was `session='reachy-iv'` --
the inner voice -- so the population was nine of his conversation plus one that
is not part of it, and some of the 45 pairs compared his replies against the
inner voice's. Filtered, as at 2026-10-02T03:15:50Z:

    AFTER   role='assistant' AND session_id='reachy' AND ts>='2026-10-02T02:35:53Z'
            -> 11 turns, 55 pairs, 0 overlapping; outcomes spoken 10, cut 1
    BEFORE  ... AND ts>='2026-10-02T02:25:00Z' AND ts<'2026-10-02T02:35:53Z'
            -> 6 turns, 15 pairs, 1 overlapping (7969 & 7971, 3 shared)
    overlap  sha8 of normalised sentences (>=12 chars, emotion tags stripped),
             set intersection per pair
    excluded by the filter: reachy-iv, 1 turn

**The conclusion survives and is slightly stronger** -- 55 clean pairs, not 45,
all of them his. **Two numbers do not survive:**

**(1) "Two of ten replies did not complete normally, 20%" is WITHDRAWN.** On his
session it is **1 of 11, the one `cut`** -- about 9%. The NULL I counted was an
inner-voice turn, and **`reachy-iv` has 117 assistant turns and ALL 117 have a
NULL outcome**: it is the normal state for a turn that was never spoken to him,
not a fault. **Turns 7935, 7973 and 7992 -- every NULL I named a fault tonight,
including the one I called "real" at sixteen minutes old -- are all `reachy-iv`.**
That part of the named task is retired.

**(2) And the real NULL question is far larger than the one I raised.** On
session `reachy` itself: **1,129 NULL against 1,322 `spoken`, 447 `cancelled`,
186 `cut`, 40 `silent`** -- so **36% of his assistant turns all-time have no
speech outcome**, and **1,126 of those NULLs sit on a user turn with
`source='voice'`**. That is not the inner voice -- **and it is not a fault
either. The slow query finished and dissolved it.**

**1,123 of the 1,129 have no `turn_admitted` row at all**, and by date:
`speech_outcome` was first written on **2026-09-07T14:48:04.603Z**, so
**1,000 of the 1,129 NULLs predate the instrument.** 2026-09-06 is 349 turns
with **zero** outcomes set. Those rows are not missing an outcome; the column
was not being written yet.

**After the instrument existed: 129 NULLs of 2,123 turns = 6.1%. And that tail
has already stopped.** By day: 09-15 67, 09-16 29, 09-17 8, 09-18 4, 09-19 11,
09-20 2, 09-23 2, 09-28 1, and then **zero on 09-29, 09-30, 10-01 and 10-02** --
103 consecutive turns with an outcome on every one. **The last NULL on his
session is 2026-09-28T04:17:36.583Z.**

So **the NULL-outcome question is CLOSED by the data and not by anything we
built**, and whatever ended it did so between 09-28 and 09-29. **It is not the
number 8.5 must explain and it must not go to the top of tomorrow's list.** 8.5
stands on its own evidence: `samples_out` unlogged, `speaking_audio_ms` reading 0
against audible speech, and the one `cut` in eleven.

**There is also a FIFTH outcome value I had not seen: `cancelled`, 447 on his
session.** Tonight's reading of "spoken / silent / cut / NULL" as the whole
vocabulary was wrong.

**A query note for whoever takes the 1,129:** the trigger breakdown by a
correlated `json_extract` subquery against 885,000 ledger rows ran past 400 s.
The `turns`-to-`turns` join on `run_id` answered in two seconds. **The ledger has
an expression index on `$.event` and none on `$.run_id`** -- so census this on
`turns` columns, or add the index first and say so.

**And a trap found by making this read twice: a turn read MID-RUN reports an
outcome it does not have yet.** I earlier counted 7988 as NULL; it is `spoken`,
19,270 ms, and the outcome landed after my first read. **Turn 8000 did it again
while this was being written**: NULL at 03:14:59, then `spoken` with
**spoken_ms 72,770** -- a seventy-three-second reply whose outcome could not
exist until it ended.

**So the NULL population needs a settle before it is counted**, or an in-flight
reply is indicted for a race with the reader. **I did not apply one** -- the
sixteen minutes I quoted for 7992 was how old that row happened to be, not a
rule, and it is withdrawn as a threshold. **The settle must exceed the longest
reply, and 8000 puts the observed floor at 72.8 s**, so a minute is not enough.
Derive it from `MAX(spoken_ms)` on the session, not from a guess.

### 8.7 One shared redaction helper, by key name

**Three text crossings in one night, all mine, all the same cause: I rebuilt the
filter for each query instead of having one.** `tts_trace.$.clauses` printed
whole (it is an array of clause text, not a count); `run_aborted.heard_text`
avoided only because I happened to list it; and `turn_cut.partial` -- his speech
-- through a `len(v) <= 34` gate.

**A length test is not a text test.** The rule: filter by **key name against the
documented text-bearing list**, with length as a secondary bound only. One helper
used by every read, so the next query cannot forget what the last one knew.

### 8.8 `make test-clock` replaces PYTHONPATH from a worktree, and the 600 s clause

`Makefile:166` sets `PYTEST_CLOCK_SHIFT_DAYS=$d PYTHONPATH=tools` -- a **bare
assignment**, which replaces the worktree `PYTHONPATH` rather than prepending.
Proof, run inside a worktree:

    PYTHONPATH=tools uv run python -c "import brain; print(brain.__file__)"
    -> /home/ryan/Repos/Hexapod/brain/src/brain/__init__.py

**So every worktree clock-gate result before the fix is void**, and a worktree
change adding a new name surfaces as a collection `ImportError` rather than a
clock finding -- which also makes the five registered artefacts appear to have
"stopped failing", tripping the stale-allowlist alarm for the wrong reason. Fix
is one character class: `PYTHONPATH=tools:$$PYTHONPATH`. In the live tree the
recipe is correct, so receipts taken there are unaffected.

Beside it, from my own 577.8 s violation: **the 600 s quiet belongs IN the gate**,
printing the elapsed **and the instant it was measured at**, exiting SHUT under
600 while he is present, driven once SHUT and once OPEN like every other clause.
A rule that lives in a worker's head is subject to the worker remembering it.

### 8.9 `/health` cannot say which way the look knob went

`LookAtTap.snapshot()` carries no `persons`, so the only thing in the running
process that reports it is a boot log line (`look_at: tap installed; persons ON
(BRAIN_LOOK_AT_PERSONS)`). Short of entry 17's "confirms from the running app,
not the file" standard. One key in one dict; the boot line is the pattern to
copy.

### 8.10 The model asks to look at `speaker_1` and at raw pids

Among the 488 refusals: **18 asks for `speaker_1`** and **8 for `450ed9`**, plus
single asks for `8b4914`, `f9de09`, `d5dda4`, `c514c6`, `5d0daa`. These fail for
a different reason than the flag -- an unknown ref, not a disabled branch -- so
**they will keep failing now the knob is on.** Tied to 8.2: `speaker_1` as a look
target is the same invented label the false splits produce.

### 8.11 body 0.8.7: the tap's tone DEFERRED, not suppressed -- after 8.5

**Ruled 2026-10-02 05:2xZ, entry 28. His words: "A double tap while speaking
should play the tone after."** So 0.8.6's speaking guard was the right shape and
the wrong answer: it **suppresses** the cue, and he wants it **deferred**.

**Queued AFTER 8.5, because both touch `body/shell/audio.py`** and 8.5 is first.

The behaviour: a double tap during a reply **toggles the mute at once**, exactly
as 0.8.6 does, and the matching tone is **held until that reply's audio ends and
then played -- never dropped.**

**Constraints to carry in, each of which is a way to get it wrong:**

* **The cue waits for the PLAYBACK DRAIN, not the brain's clause end.** One
  speaker, one serial FIFO, no mixing -- the brain thinking a reply is finished
  is not the speaker having finished saying it.
* **The deferred cue is a per-toggle value TAKEN when it plays** (the
  `_audio_run_id` rule). So **two taps during one reply play ONE tone, the last
  state's**, not both in sequence.
* **If the mute toggles back before the reply ends, the cue reflects the FINAL
  state.** A tap and an untap during one reply is a no-op to the ear, which is
  right: the state did not change.
* The speaking guard's test is driven with the sequence **(speaking, tap, audio
  ends, cue)** and with the untidy case **(tap, tap, audio ends)**.
* **The ack-identity test at 0.16 stays**, and the tones are unchanged.

**And a counter changes meaning, which the record should not lose:**
`sfx.mute_cue.suppressed_speaking` -- the number I said was "the one to read back
in a few days" -- **stops being a suppression count and becomes a deferral
count.** It has never fired (0 across every read on 0.8.6), so nothing is lost by
renaming it, but a reader who finds it at 0 after 0.8.7 must not conclude the tap
never landed during a reply.

**Deploy by the documented route when built, not held for his word.** Step line
names the version from `pip show body` and **the first cue after a deliberate tap
during a BENCH reply, never his** -- the live session is never a bench.

### The number worth keeping from all of it

**503 asks over eighteen days, 488 refused, and 452 of the refusals were his
name.** The object path was never broken -- it was barely used; both object
resolutions are tonight's, by coincidence of use. So for eighteen days every time
the robot decided it wanted to look at Ryan it was refused, and it never stopped
asking.

## 8.1a CORRECTION, 2026-10-02: he is not refuted, and the record cannot answer him

Ryan answered the narrow question and it overturns 8.1's framing. **His words:**
*"the head did move correctly for looking at me or looking at an object. The
reply that 'vanished' looks like at 2:29. The console now reads
'superseded-merge', but it was a full distinct turn that appeared in the chat log
originally"*, and earlier, *"the robot fully spoke it"*.

**Both halves of his account reconcile with the instruments. Neither is refuted.**

### What it was that appeared, and what relabelled it

No turn row was ever written and removed:

    SELECT id FROM turns WHERE id BETWEEN 7970 AND 7980   -> 7970..7980, CONTIGUOUS
    SELECT MAX(id), COUNT(*) FROM turns                   -> 7992 / 7992, no gaps
    grep -rn "DELETE FROM turns" brain/                    -> 0 hits

and the panel cannot hide one by state: `_query` (`brain/console/api.py`) passes
`where` straight to `store.query` with **no run-state filter**.

**But the console does not render the chat from the `turns` table alone.** It
subscribes to `assistant_delta` and `run_state` on the event stream
(`console/index.html:609`), keeps the entry on screen with only the live mark
cleared (`:1344`), and badges it from `d.state || d.run_state` (`:1398`,
`:3855`). Run `rbd9b3aefa4cb` streamed **108 chars over 18 deltas**
(`run_aborted.chars`, `.deltas`). **So the full reply appeared because the
console streams it live, and when the run went ABORTED the badge became its
reason — which is exactly what he reads now: "superseded-merge".** Nothing was
deleted; a live entry was relabelled, and there was never a row behind it.

### How much he HEARD is not established, and my 0.32 s was an inference

Three instruments agree on the **synthesis**: `tts_trace` 1 clause / 75 chars /
30,720 B / **0.640 s**, chunk delivery complete at t0+574.8 ms = 02:29:12.019;
`turn_marks` `pcm_seconds 0.64`; and the Pi's `body.speaker` at 02:29:12.330
`end_reason='cancelled'`, `cleared_samples=5120` (**0.320 s discarded** at
`device_rate` 16000), `buffered_max=10240`, `underruns=0`.

**None of them measures playback.** My "0.32 s reached the room" was
`0.640 - 0.320`, which assumes everything not cleared was played and treats
`buffered_max` — a high-water mark — as if it bounded a total. **A discard
counter is not a playback counter.**

**And the Pi already has the right number. The ledger row simply does not carry
it.** `body/src/body/shell/audio.py:1037` `self.samples_out = 0`, incremented at
`:1283` and `:1343`, exposed in the snapshot at `:1434` and `:1450`, with the
formula written out at `:1629` (`played = max(0, pushed_samples -
speaker.buffered_samples)`). Dumping **every** key on that `body.speaker` row:
fifteen fields, `samples_out` **absent**. Same for the completed run.

So: **the record says what was thrown away and never what was played, and the
one person who knows is the one who was in the room.** On his testimony against
an instrument that does not measure the quantity, his testimony wins.

### What this makes of the two faults

1. **"The merge superseded a reply already spoken"** -- **not established and not
   refuted.** It turns entirely on `samples_out`, which is unlogged. If playback
   had completed or nearly so, the merge re-answered a question already answered
   out loud, and that is the double answer he heard.
2. **"Something spoken disappears from the screen"** -- **established, with a
   different mechanism than proposed.** It is not a filter dropping a row; it is
   the console showing a streamed reply with no row behind it, so an abort can
   only relabel it. A reply that was spoken and then badged `superseded-merge` is
   indistinguishable, on that surface, from one that never spoke.

### The fix, and it is one field

**Add `samples_out` to the `body.speaker` ledger row** (and to `run_aborted`
beside `speaking_audio_ms`, which reads 0 here and is simply wrong). Then
`played = samples_out / device_rate` is a measurement rather than a subtraction,
every abort says what reached the room, and this question is answerable the next
time instead of needing him to remember.

**This supersedes 8.5 as the sharpest case of it, and supersedes 8.1's reading.**
8.1's three refutations still stand as facts -- no reseed drop, no run-state
filter, no window cap -- but they were answers to the wrong question. **The
question was never "which row was removed". It was "what did the robot say", and
the record has no column for it.**

### And one of mine, the fourth of its family

I read that row through a key whitelist of my own and **`samples_out` was not on
it** -- so the field that answers the question was dropped by my filter before I
could see it was missing from the row. Twice tonight a `tail -N` cut the evidence
I then needed; twice a key filter did. **The shape is the same: an instrument
that cannot tell me it is incomplete.** The redaction helper in 8.7 should dump
unknown keys by NAME with their types, never silently drop them, so a field I did
not think to ask for still announces itself.
