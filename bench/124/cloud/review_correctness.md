# Correctness review: console danger ops, enrolment, relabel, voice clone, units

Read-only review of /home/user/Hexapod at 390cfd3 (2026-09-30). No repo file was
modified. Runs made: `uv run --no-sync pytest tests/contract/test_console_danger.py
-p no:randomly -q` (rc 0, 11 passed, 0 anchored FAILED/ERROR lines), and one
scratchpad script (`scratchpad/demo.py`, a temp-dir store; output quoted under H1, H2
and M5). No server, network, .env or live store was touched.

Severity key: HIGH = wrong outcome on a normal use of the op; MEDIUM = wrong outcome on
a plausible sequence, or the op breaks a CLAUDE.md rule; LOW = an edge case, or a
hardening gap.

---

## HIGH

### H1. The wipe keeps what the robot remembered about people (`fact.*` state rows)
- **Where:** `brain/src/brain/console/danger.py:81-84`
  ```python
  WIPE_STATE_PREFIXES = ("mind.", "curiosity.", "enrolment.", "history.", "briefing.",
                         "perception.persons", "room_now")
  ```
- **The writer it misses:** the memory tool writes `state` rows keyed
  `fact.<who>.<kind>.<slug>`:
  - `brain/src/brain/tools/memory.py:142-144`: `return f"fact.{slug(who, limit=24)}.{kind}.{slug(fact)}"`;
  - `:385`: `key = fact_key(who, kind, fact)`;
  - `:237`: `store.set("state", key, ...)`. The payload carries `who` and `fact`.
- **What goes wrong:** Ryan tells the robot something about someone ("Sam likes black
  coffee"). He wipes. Every such row survives, and it holds both a Name and Mind content.
  The dry run lists them only as `state fact… N` under "Kept", beside settings.
- **Demonstrated:** `fact key fact.ryan.likes.black-coffee erased? False`.
- **Fix:**
  - add `"fact."` to `WIPE_STATE_PREFIXES`;
  - seed a fact row through `memory.py`'s own writer in `_fill`, which follows the
    fixture-by-writer rule;
  - take a census of every `store.set("state", ...)` key family. The other dynamic
    families are `integration.` (config, correctly kept), `last_<name>_at` (resident run
    stamps, schedule, keep) and `mind.proposal.` (covered by `mind.`).

### H2. Console enrolment of a name that already exists moves that person's face bank
- **Where:**
  - the route guard in `api.py` `perception_enroll` checks only the ANON row
    (`if str(row.get("label") ...) or str(row.get("merged_into") ...)`);
  - `enrolment.py:663-674` then upserts `id:<name>` with `row["face_person_id"] = pid`.
- **Why that matters:** perception links a name to exactly one bank.
  `perception/src/perception/gallery.py` (load body) does `owners[f"anon:{pid}"] = key`
  from the single `face_person_id`, and skips every row with `merged_into`.
- **The sequence:**
  1. Ryan is `id:Ryan` with pid A, a full 12-prototype bank.
  2. The People page shows an unnamed stranger B, which is in fact Ryan from a bad angle.
  3. He names B "Ryan".
  4. `id:Ryan.face_person_id` becomes B, and `enrolled_by` flips to `console`.
  5. `anon:A` is already retired, so bank A is now owned by nobody. The robot recognises
     Ryan only through B's few prototypes.
- **Demonstrated:** `after 1st: aaa111 conversation` then `after 2nd: bbb222 console`.
- **Scope:** the conversation tool has the same behaviour through the same writer. The
  console makes it one click.
- **Fix:**
  - in the route, and ideally in `write_enrolment`, `get("entities", named_key(name))`
    first;
  - if it exists with a different non-empty `face_person_id`, answer 409 ("already known
    by another face; that needs a merge, which is not supported");
  - or, if the schema gains multi-pid support, add the pid instead of replacing it.

---

## MEDIUM

### M1. The wipe verdict can report a previous run's `ok` for a wipe that never ran
- **Where:**
  - `danger.py:253-261` takes the last `begin ` block;
  - the only `begin` line is written by the detached process (`danger.py:393`);
  - the route writes nothing to the log before launching (`api.py:1687-1692`);
  - `systemd-run` rc 0 (`api.py:1695`) means the unit was created, not that Python ran.
- **Sequence 1 (the wipe never runs):**
  1. A previous wipe ended `WIPE_OK`.
  2. The new unit starts, and Python fails before `begin`: an import error in the
     working tree, the log directory unwritable, or the interpreter path moved.
  3. The brain was never stopped, so the console stays up.
  4. The page's single read 20 s later (`index.html` `setTimeout(readVerdict, 20000)`)
     shows "last wipe: ok". Nothing was erased.
- **Sequence 2 (an early read):** a read in the seconds before the process writes
  `begin` also returns the old verdict. Perception's stop alone can take 15 s
  (`TimeoutStopSec=15`).
- **Fix:**
  - the route writes `launch <unit> <total>` to the log BEFORE `systemd-run`;
  - the process writes `begin <unit>`, from a new `--unit-name` argument;
  - `read_verdict(unit=...)` reads only that unit's block, and reads `launched, not
    begun` as its own state;
  - the page re-reads while the state is `running`.

### M2. The recount compares a pre-stop plan with a post-stop recount, and only by the sum
- **Where:** `danger.py:170-174`
  ```python
  live = plan(conn, mint_dir)
  if live["total"] != int(expected_total):
  ```
  `expected_total` is computed while the brain and perception still serve
  (`api.py:1676`, `1690`). The recount happens after both have stopped, which can be
  15+ s later.
- **Sequence 1 (a refusal that costs a full cycle):** any insert in between moves the
  total. Candidates:
  - a `runs` transition row (one row per state change);
  - a new `face_prototypes` slot or a new `anon:` person on perception's 60 s pass, or on
    its shutdown save;
  - a new `curiosity.` or `mind.` key.

  The result is a refusal (safe), but only after both units have been stopped and
  started. That is a brain restart, which is a publish, for nothing. The page does not
  read the log until 20 s later.

  I did not demonstrate that perception's shutdown inserts rows. This is a plausible
  sequence, not a proven one.
- **Sequence 2 (sum-only):** compensating changes pass the check. For example, one state
  key retired and one `runs` row added.
- **Fix:**
  - pass the per-category `erase` map (`--expect-json`) and compare it key by key;
  - log the per-key diff on refusal;
  - state on the page that a busy robot will usually refuse, and advise muting first;
  - or plan with the writers stopped, and confirm against that.

### M3. No mutual exclusion for the wipe or the app restart
- **The wipe:**
  - `doWipe` clears the phrase only after the POST returns, so a double-click submits
    twice;
  - the unit name has one-second resolution (`api.py:1687`). Same second: the second
    `systemd-run` fails with 502 (fine). Adjacent seconds: two wipes run;
  - both append to the same log. B's `BEGIN IMMEDIATE` can hit `busy_timeout=5000`
    behind A's long delete, and end `WIPE_FAILED`;
  - `read_verdict` takes B's `begin` block, and the verdict then depends on how the two
    runs' lines interleaved.
- **The app restart:** `api.py:2272` has no lock. Two concurrent requests interleave
  `stop` and `start-app`: B's stop lands during A's start. That produces the "start says
  already running / stop says no app" two-truth state CLAUDE.md records as the daemon
  wedge (task 111).
- **Fix:**
  - an `asyncio.Lock` per op on `ConsoleAPI`, with 409 while it is held;
  - for the wipe, also refuse while `read_verdict` is `running`, or while
    `systemctl --user is-active hexapod-wipe-*` is true;
  - a random suffix on the unit name;
  - an `flock` on the log in the process.

### M4. Unit start/stop/restart from the console time out at 2 s and report failure
- **Where:**
  - `health.py:60`: `SYSTEMCTL_TIMEOUT_S = 2.0`;
  - `health.py:155`: `await asyncio.wait_for(proc.communicate(), SYSTEMCTL_TIMEOUT_S)`
    returns rc 124;
  - `api.py:453` uses `run_systemctl` for actions too.
- **Sequence:** `restart perception` blocks for the stop job (up to `TimeoutStopSec=15`)
  plus the start. The client is killed at 2 s, the route answers 502 "exited 124", and
  the ledger `unit_action` row says rc 124. Meanwhile systemd completes the job.
- **Fix:** a separate timeout for actions (for example 60 s), or `--no-block` followed
  by polling `ActiveState`.

### M5. The enrol route accepts a retired phantom, contrary to results 116 section 1.1
- **The claim and the code:** results 116:52 says the pid must be "unnamed, unmerged,
  unretired". The route's guard checks `label` and `merged_into` only. `retired_reason`
  (migration 0015) is not read.
- **Demonstrated:** `retired phantom passes enroll route guard: True`.
- **How it happens:** the gallery hides these rows, but a stale page or a direct POST
  names a phantom ("a face on a wall"). Combined with H2, it can also move an existing
  name onto a phantom bank.
- **The same gap from perception's side:**
  - perception retires pids in its own `state.perception.persons` `merged` map
    (`persons_store.py:532`);
  - neither the gallery (`perception_views.people`, which filters only `merged_into`)
    nor the route consults that map;
  - so a perception-merged pid shows as a second stranger and can be named. The name
    then sits on a pid whose bank perception has folded into another.
- **Fix:**
  - refuse when `retired_reason` is set;
  - resolve the pid through the `merged` map, the way `persons_store._resolve_retired`
    does, and name the survivor or refuse with 409.

### M6. A key mismatch on the speech box logs Ryan out of the console
- **Where:** `voice.py:235-236`
  ```python
  status if 400 <= status < 500 else 502
  ```
  This passes the far side's 401 or 403 through as the console's own status.
- **Sequence:**
  1. `BRAIN_VOICE_TTS_KEY` and gx10-2's `TTS_API_KEY` disagree. Rotation has happened
     before (task 54).
  2. The Voice page's upload (`index.html:4398`, via `api()`) gets 401.
  3. `index.html:928` does `dropTok(); showGate("The token was refused (401)...")`.
  4. Ryan's valid console token is discarded, and re-pasting it cannot help.
- **Fix:** map a far-side 401 or 403 to 502, with `detail.status` carrying the original.

### M7. A cloned voice is written into gx10-2's git checkout, untracked and uncommitted
- **Where the root is:** the store root is `/config`, bind-mounted from
  `/home/ryan/repos/Hexapod/deploy/tts-qwen3-vc` (`deploy/gx10-2/tts-qwen3-vc.service:429-430`).
- **What a registration writes (`voice_store.py:147-163`):**
  - `<id>-<sha8>.wav`, which is not ignored. `.gitignore:35` covers only
    `deploy/tts-qwen3-vc/speakers/*.pt`;
  - a rewrite of the TRACKED `voices.json`.
- **Consequences:**
  - gx10-2's tree becomes dirty;
  - the next `git pull` that touches `voices.json` conflicts, or a
    `checkout`/`stash` silently un-registers the voice;
  - a `git add -A` commits a person's voice to the repository.

  The header notes that task 119 Part B will move the store. Until then the route is
  live and offered on the page.
- **Fix:**
  - gitignore `deploy/tts-qwen3-vc/*-????????.wav` now;
  - move `TTS_VOICE_ROOT` and `voices.json` out of the checkout before the page offers
    the upload.

### M8. The app restart stops short of the rule's confirmation, and does not check which app runs
- **The rule** (CLAUDE.md, "The way back on the Pi"): "... then `start-app/<old>`, then
  confirm running, then confirm the camera answers 200 and perception sees a person".
- **The code:** `danger.py:361-364` returns `ok: True` on the first `state == "running"`.
  - It does not read the camera or perception.
  - It does not compare the running app's name with `app`. If the daemon's
    `startup-app` or another actor starts a different app, that reads as success.
- **Fix:**
  - read the app name from `current-app-status` (`info.name` or its equivalent) and
    require it to equal `app`;
  - then read the camera (perception's frame age, or the Pi camera route) and report it
    as `camera_ok`. A false there is a warning, not an ok.

### M9. The kept ledger carries Names and some Conversation, more than results 116 discloses
- **What results 116:107-110 names:** only `turn_cut.partial`.
- **What the ledger also holds:**
  - `enrol_face.confirmed` rows carry `name=` (`enrolment.py:962`);
  - the console's own `enroll` rows carry `entity_key` `id:<name>`;
  - `speaker_relabel` rows carry `label`;
  - `ledger_fts` (`schema.sql:412`) makes all of these searchable.
- **Against the ruling:** Ryan's words were "Conversation + Mind + Faces + Names, but
  not any settings or config". The ledger is neither a setting nor config.
- **Not a code fix; a ruling.** Put the question to Ryan (RYAN-DECISIONS) with this
  fuller list. If he says wipe, delete the text-bearing events by name, keeping the
  system's counters, or delete the whole table plus `ledger_fts`.
- **Also outside the wipe's reach:**
  - `brain.log` (which carries transcripts);
  - the backup file, kept indefinitely;
  - SQLite free pages and WAL: no `secure_delete` and no `VACUUM`, so the erased text
    stays in the database file's free pages.

  The page's word "Irreversible" is also not accurate while the backup exists.

### M10. A relabel's frame reaches the robot socket, and "the robot was told" is not true
- **What the contract says:** contract v2 section 8 says `speaker_relabel` is never
  delivered to a robot client, "enforced at delivery to a robot client".
- **What the code does:**
  - `v2.reaches_robot_socket` is defined (`body/v2.py:264`) and called nowhere;
  - `api.broadcast` goes to `hub.broadcast` (`hub.py:137-157`), which queues to every
    client, robot included;
  - the body drops the frame (`body/frames.py` `NON_ROBOT_FRAMES`).
- **Consequences:**
  - The page reads `clients > 0` as "the robot was told". `clients` counts web consoles
    too, and the body ignores the frame, so the robot learns nothing.
  - On a full robot queue this non-terminal frame sets the overflow latch and calls
    `on_robot_overflow`, which aborts the active run: a console relabel can cut Ryan's
    reply.

  The same applies to the engine's `chat.bind` broadcast. The console route is new
  exposure to it.
- **Fix:** send the frame through `broadcast_web`, or enforce `reaches_robot_socket` in
  the robot pump; change the page's text to "stored".

---

## LOW

- **L1. A SIGTERM to the wipe unit skips `finally` and leaves both units stopped.**
  - Python's default SIGTERM terminates without unwinding, and `run_wipe`'s
    start-in-`finally` (`danger.py:239-242`) does not run.
  - A SIGTERM arrives on `systemctl --user stop hexapod-wipe-…` or at user-manager
    shutdown. The robot is then mute and the console down until someone starts them.
  - Fix: install a SIGTERM handler that raises `SystemExit`. Or, belt and braces, add
    `-p ExecStopPost=` lines to the `systemd-run` argv that start both units.
- **L2. A unit started by another actor mid-wipe is not prevented.** If the brain is
  started between the backup and `BEGIN IMMEDIATE` (a worker's gated restart, say), it
  loads the old memory and re-writes `mind.*` after the commit. The log still says
  `WIPE_OK`, and `left_after` is read before the re-writes.
  - Fix: `systemctl --user mask --runtime` both units for the duration and unmask in
    `finally`; re-read `plan()` after the starts.
- **L3. The route's plan blocks the event loop and bypasses the store's lock.**
  `danger.plan(api.store._conn, …)` runs synchronously on the event loop
  (`api.py:1676`): COUNT(*) over `ledger`, `turns` and `embeddings`, a scan of every
  state key, and a directory walk. It also bypasses `Store._lock`. Other heavy console
  routes use `asyncio.to_thread`.
- **L4. The backup has three small gaps.** There is no fsync of the backup directory. A
  failed backup (disk full) leaves a partial `hexapod-before-wipe-*.db` behind. There is
  no retention rule for the backups (see M9).
- **L5. The app restart's budgets count only the sleeps.** `stop_budget_s` and
  `start_budget_s` exclude `_call`'s 10 s timeout. With a daemon that hangs, each
  "30 s" phase can run about 5.5 min, in a worker thread, while the page says "up to a
  minute".
- **L6. The relabel route has three loose inputs.**
  - A full key in the path is used verbatim, with no check that it names an existing
    turn or belongs to `session`.
  - The bare-tag fallback keeps a body `epoch` and takes `turn_seq` from the newest turn
    with that tag, whose epoch may differ (`epoch = epoch or …`, `api.py:1561`). Its
    comment claims "they can never come from two different turns".
  - `session` is not type-checked: a list becomes an IN query and an unhashable hub
    key.

  The page always sends the full key and the turn's own session, so the page path is
  sound.
- **L7. Console enrolment does not drop a pending conversation provisional for the pid.**
  - Sequence: the conversation has proposed pid X as "Bob". Ryan names X "Robert" in
    the console. Next turn, the model confirms "Bob".
  - `_confirm` (`enrolment.py:929-957`) writes `id:Bob` with pid X and re-tombs
    `anon:X` into `id:Bob`. Two named rows now claim one pid, and the gallery keeps
    whichever sorts last.
  - Fix: call `drop_provisional` for the pid in the route.
- **L8. `voice_store.register` has two small hazards.**
  - A `replace` with the same clip but new `ref_text` reuses the stem, so it points at
    the old `speakers/<stem>.pt`. If that cache depends on `ref_text`, it is stale after
    the restart. This is unverified from the repo.
  - `lock = lock or threading.Lock()` gives no exclusion to a caller that omits the
    lock. The route passes `_voices_lock`, so this is only a trap for future callers.
- **L9. Both body caps can be bypassed.** `/voices`' content-length cap
  (`run_server.py:263-266`) is skipped by a chunked body with no Content-Length, and
  `request.json()` then reads it unbounded. The brain's `/api/voice/clone`
  `await request.body()` has the same gap. Both routes sit behind a key.
- **L10. The page reads the verdict once.** A `running` answer says "read again
  shortly" and nothing re-reads.

---

## Checked and sound (with the line that makes it so)

### The wipe: phrase, recount, erase
- **Phrase:** the route recomputes the plan on the confirm and requires the plan's own
  phrase: `if phrase.strip() != current["confirm_phrase"]: raise ConsoleError(409, …, {"plan": current …})`
  (`api.py:1684-1686`). A dry run launches nothing (`api.py:1677-1680`, and the test).
- **Recount before any write:** `WipeRefused` is raised before `backup()` and before any
  DELETE (`danger.py:170-175`). The test `test_a_wipe_whose_count_moved_erases_nothing_and_writes_no_backup`
  covers it.
- **Backup:** written through SQLite's backup API before the erase, which copies the
  WAL content (`danger.py:152`, `175`).
- **One transaction:**
  - the erase is one `BEGIN IMMEDIATE … COMMIT`, with ROLLBACK on any exception
    (`danger.py:176-188`);
  - that is valid because `Store.open` uses `isolation_level=None` (`store.py:173`);
  - the schema has no `REFERENCES`, so delete order cannot trip `foreign_keys=ON`;
  - `turns_fts` follows by `turns_fts_delete` (`schema.sql:388`), and the test asserts
    MATCH finds nothing.
- **Keep-by-default:** the state erase is an ERASE list (`_state_erased`,
  `danger.py:102-103`), so settings survive: `mute`, `volume`, `beeps`,
  `stt_substitutions`, `integration.*`, `schema_version`, `session_id`, `day_boundary`,
  `rest`, `body_pose`. So do the `knobs` and `jobs` tables, and object entities
  (`kind IS NOT 'person'`). Kept keys are counted by prefix and never listed, per the
  test's `"some-slug" not in json.dumps(plan)`.
- **Faces:** `perception.persons` (perception's merge and ledger row) is erased, so
  perception cannot reload wiped people. `face_prototypes`, the person `entities`, the
  mint crops and `enrolment.*` go too.

### The wipe: the process and the units
- **Detached:** the wipe runs as a transient `--user` SERVICE with `--collect`
  (`danger.py:204`). That puts it in its own cgroup, so the brain's
  `KillMode=control-group` stop does not reach it.
- **Stops:**
  - stop order is perception, then the brain;
  - a non-zero stop (including an unloaded unit, rc 5) refuses before anything is
    erased (`danger.py:227-231`);
  - `Restart=on-failure` does not re-trigger after an explicit stop;
  - perception has `After=brain.service` and no `Requires=`, so neither stop drags the
    other.
- **Starts:** both units are started in `finally` on every Python-level outcome
  (`danger.py:239-242`); the test asserts it for the unit-will-not-stop case.
- **Verdict:** read from exact anchored lines (`line == WIPE_OK`), never from
  `systemctl show` after `--collect` (`danger.py:258-261`). The last-`begin` scoping is
  correct for completed runs (see M1 for its gap).

### The app restart
- An unreachable daemon, or a non-200 at "before", sends nothing
  (`danger.py:339-342`, and the test).
- The status is polled after every POST, whatever it answered, 400 included
  (`danger.py:343-347`, `359-362`). The stop's and the start's own statuses are
  recorded and never trusted.
- `null` reads as "no current app" (`_app_state`, `danger.py:303-304`). A state of
  `done` or `stopped` also counts as gone.
- An app in `error` gets exactly one second stop (`danger.py:350-352`).
- A stop stuck at `stopping` past the budget returns the sudo repair line and never
  starts (`danger.py:353-356`, and the test).
- The routes are under `/api/apps/` on :8000, the daemon's own paths (`danger.py:270-271`).
- The in-flight gate reads the latest state per `run_id` in 900 s, not a PENDING count
  (`api.py:2264-2268`, and the test's FINAL-after-STREAMING case). `app` is regex-bound
  (`api.py:2270`). The work runs in `to_thread`.

### Console enrolment
- The name goes through the tool's own `_name`: shape plus final refusals (422). A robot
  name is 409 unless `insist`.
- There is one writer (`write_enrolment`) for `enrolled_by`.
- There is no `await` between the `get` of `anon:<pid>` and the write, so two console
  enrols of the same pid cannot interleave inside this process: the second sees
  `merged_into` and answers 409.
- The retire write is best-effort after the name lands.

### The speaker relabel
- A bare tag or a half key with no resolvable turn is 422 with no write
  (`api.py:1564-1575`).
- The page builds the key exactly as `binder.binding_key` does
  (`epoch:turn_seq:speaker`) and sends the turn's own `session_id`.
- `seq_floor` comes from the key's own turn, so the stored row and the frame agree
  (`api.py:1583`).

### The voice clone forwarder
- Nothing is written on gx10-1, and there is no fallback that would write.
- The key comes from the running brain's config and is sent as a header, never logged.
- The far side's refusals keep their status and detail; a connection failure is a 503
  naming the target.
- `voice_store`:
  - validates everything before any write (`validate`);
  - writes the clip first and `voices.json` second, both atomically, and removes the
    clip if the `voices.json` write fails (`voice_store.py:150-167`);
  - never overwrites a file an existing entry names (hash-stemmed names);
  - protects `ref_voice`;
  - runs under the same `_voices_lock` as `/voice-seed` (`run_server.py:282`).
- The route refuses writes when `TTS_API_KEY` is unset (`run_server.py:260-262`), and
  logs only id, bytes and chars.

### Units and health
- `UNIT_ALIASES` now names only this box's `perception` and `brain` (`api.py:169-172`).
- Anything else is 422.
- Stopping or restarting the console's own unit is 409 (`api.py:2513-2518`).
- `unit_state` reads `LoadState` before `ActiveState`, and reports `absent` for
  `not-found`/`masked` (`health.py:219-222`). "Could not find it" is therefore not read
  as "not running".
- The engines are probed at the running config's addresses (`engines_from`), not at
  remembered ports. The constant fallback applies only when the config lacks them.
