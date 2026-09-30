# Task 116: the "Not yet" pages and the danger ops

Ryan, 2026-09-29, in the cloud session: "Look into 1, then move on to the 3
Not Yet pages and 4 settings". Item 1 is task 115
(`docs/results/115-phantom-tap-source.md`). This file covers items 3 and 4:
the pages the console's "Not yet" view listed, and the danger ops in
Settings.

- **Who and where:** built by a cloud Claude Code session on branch
  `claude/hexapod-development-bj93yu`, from `b41155a`.
- **Repo only:** no box, unit, live store or robot was touched.
- **Rulings recorded:** Ryan's two answers on scope are RYAN-DECISIONS entry
  23.

## 1. What was built

Four Settings pages (`console/index.html`), each over routes the contract
names:

| page | what it does | routes |
|---|---|---|
| **People** | Two halves. Known by name: no picture. Seen, not named: the crop from the moment each was first seen, and a box to name them. | `GET /api/perception/gallery` (was a 503 stub), `GET /api/perception/mint-crop`, `POST /api/perception/enroll` (was a 503 stub) |
| **Voice** | The four speech knobs (voice, speed, volume, instruct). Save sends only what changed. Cloning is explained, not offered (section 3). | `GET /api/knobs`, `PUT /api/voice/settings` |
| **Hearing** | The eight built-in hearing fixes, read-only, and an editable console table that is **live**. | `GET /api/stt/substitutions` (new), `PUT /api/stt/substitutions` (now applies) |
| **Danger** | Three ops: a new conversation, restarting the robot app, and wiping the memory. | `POST /api/session/reset`, `POST /api/robot/app_restart` (new action), `POST`/`GET /api/danger/wipe` (new) |

The "Not yet" view now lists only what is still not built: the voice clone
upload (section 3), a speaker relabel view, and the raw state views. The
Robot page's "Not built here" card points to Danger.

### 1.1 The gallery and console enrolment

**The picture rule decided the page's shape.** Task 33 left the gallery a
stub because "no face crop is stored anywhere". That stopped being true at
task 35 Part D:
- perception writes a crop when it mints an anonymous pid;
- it deletes the crop when an enrolment names that pid;
- the crop route refuses a named pid with 403 as a second check.

So the gallery shows pictures only of people the robot cannot name, and the
page says so.

**Enrolment writes through the tool's own code.** It goes through the
conversation tool's own writer, `write_enrolment`, moved out of the tool's
closure to module level for this (`brain/tools/enrolment.py`). The tool and
the console are therefore one writer of `entities.enrolled_by`, not two.
It checks:
- the tool's name rules (the shape rule and the always-refused words) give
  422;
- a robot name such as "Reachy" is 409 unless `insist` is sent. The page asks
  Ryan first;
- the pid must be an unnamed, unmerged, unretired `anon:<pid>` row.

The provisional step is not skipped by accident. It exists because a name
heard once may be misheard. Here the name is typed by the person deciding,
which is what migration 0011 defined `console` for.

### 1.2 The hearing fixes

**The old record was stale.** Task 13's contract said "this brain has no STT
substitution service", and the route stored a table nothing read. But since
task 45, `brain/turn/fixups.py` has applied eight built-in rules at voice
ingest.

**The console's table now applies too**, after the built-ins, in the same
single call per turn. The semantics are the built-ins' exactly:
- whole words, any case, and the replacement takes the case it was heard in;
- never a pattern: `cc0bd41` priced fuzzy matching and rejected it;
- no shadowing a built-in rule: those are Ryan's ruled table, changed in code
  only;
- no replacement that contains any rule's heard word, so the whole set is
  idempotent, as `fix_turn` promises;
- at most 64 rules.

**How it stays live:** it is installed on PUT, and re-installed from
`state.stt_substitutions` at the next mount. A stored table the rules refuse
is logged and not installed; the built-ins run either way.

**What a console rule does not change:**
- it is not a wake name. `WAKE_NAMES` is still derived from the built-in
  table alone; a rule that writes "Reachy" puts the name into the text, and
  the page says so;
- a typed chat message is never rewritten.

### 1.3 The danger ops (RYAN-DECISIONS 23)

**Scope.** Ryan: wipe = "Conversation + Mind + Faces + Names, but not any
settings or config"; redeploy = "Restart the robot app".

**What the wipe erases:**
- whole tables: `turns` (its search index follows by trigger), `runs`,
  `tool_calls`, `embeddings`, `face_prototypes`, `speaker_bindings`;
- rows: every person `entity`, and the `state` rows under `mind.`,
  `curiosity.`, `enrolment.`, `history.`, `briefing.`, `perception.persons`
  and `room_now`;
- files: the mint crop directories.

**What it keeps:**
- `knobs`, `jobs`, `ledger`, `schema_migrations`;
- the room's objects;
- every other `state` row.

The `state` list is an ERASE list, so an unknown key errs toward being kept.
The test fixture showed why that matters: `schema_version` lives in `state`
and survives.

**The ledger is kept, as the system's record,** and the dry run lists it as
kept so the line is visible. It does carry some of Ryan's words:
`turn_cut.partial`, 318 rows at task 47. If he wants it wiped too, that is
one more line in `WIPE_TABLES`.

**CORRECTED 2026-09-30 (RYAN-DECISIONS 25, task 127):** the ledger is now
erased whole. Ryan: "yes, erase the whole ledger. This feature is designed for
essentially a one-time go-live reset". The ledger holds part of the robot's
memory: the memory tool's marked moments, which the mind's episodic faculty
reads back, and perception's arrivals, which the people and rhythm faculties
read. The backup written before the erase is the record of what came before.

**Why the wipe runs in its own process.** Perception re-saves its person
ledger every 60 s from memory, and the brain's faculties re-write their state
rows. A wipe inside the live brain would be partly undone within a minute. So
the route only plans and confirms. `python -m brain.console.danger wipe`
runs as a transient `systemd-run --user` service, in its own cgroup, and:
1. stops perception and the brain;
2. recounts, and refuses if the total differs from the confirmed dry run
   (asserted before the first delete);
3. writes a full backup with SQLite's backup API;
4. erases, then starts both units in a `finally`, so they start even when
   the erase fails.

Its verdict is read from anchored lines in its own log, never from
`systemctl show` after `--collect`. The confirmation phrase carries the dry
run's total, so a store that changed in between answers 409 with the new
plan.

**The app restart** is CLAUDE.md's two-call way back against the Pi daemon
(`CONSOLE_PI_DAEMON_BASE`, default `http://192.168.88.2:8000`, perception's
own default):
- stop, then poll until the app is gone. An app held in ERROR gets a second
  stop, because a start after a killed app fails silently.
- start, then poll until it reads running. A 400 is read as "state unknown",
  and the status is polled after every answer.
- it is refused (409) while any run's latest state in the last 900 s is not
  terminal, unless `force`. The page puts that to Ryan.
- a stop stuck at "stopping" returns the daemon-restart line only Ryan can
  run.

`body/shell/wayback.py:run_way_back` was not reused: it treats `error` as
stopped, the case the rule says needs the second stop.

## 2. Verified

- **The four new test files and the updated ones:**
  - `test_console_people.py` (10) and `test_console_danger.py` (11) build
    their rows with the writers: perception's `LedgerStore.save` and
    `MintCrops.capture`, and the tool's `write_enrolment`. The one exception
    is the retired phantom row. Its only writer is `bench/35`'s one-off
    repair, which a test must not import, so that write is mirrored verbatim
    with the citation.
  - The STT tests restore the process-wide rules in their own fixture (the
    singleton rule).
  - The contract suites: 839 passed and 4 skipped before the final lint
    edits.
- **Fixture spelling caught one error of mine.** The fixtures first wrote run
  states in lower case; the store's CHECK constraint refused them. That is
  the invented-shape fault, caught before it could hide anything.
- **Mutation audit** (`bench/116/cloud/mutate.py`, `mutate.txt`): **23
  mutants, 23 caught**, with every source file sha256-identical afterwards.
  The first run had 19 of 23; the four:
  - two were harness faults: a stale indent in an anchor, and a mutant that
    was a syntax error;
  - the wedge mutant only lengthened a loop, and was replaced by "start
    anyway after a wedged stop";
  - one was real: no fixture held a retired phantom, so the gallery's
    `retired_reason` guard was untested. It is now tested.
- **Headless look** (`bench/116/cloud/look_116.mjs` against `look_server.py`
  on 127.0.0.1:18796, Chromium 141.0.7390.37). The two outward edges were
  stubbed: the wipe launcher records its argv and starts nothing, and the Pi
  daemon is an in-memory state machine. Read back:
  - People: 2 pictures for the 2 strangers with crops, 0 for Ryan, and "no
    picture kept" for the third stranger.
  - Naming a stranger "Reachy" was refused, confirmed through the dialog,
    and stored as `console`.
  - Hearing: `Jon → John` read back from the server; the 8 built-ins are
    read-only.
  - Voice: 4 settings and the clone note.
  - Danger: the plan read "wipe 23". A wrong phrase gave 409 and launched
    nothing. The right phrase launched the stub with argv `systemd-run
    --user --unit=hexapod-wipe-… --collect`, and the route erased nothing
    itself. The app restart took 7 daemon calls to "running".
  - No page errors, and no horizontal scroll at 390 px.
  - Two faults the look found, both fixed: crops rendered as broken images
    (`apiBlob` returns `{blob, headers}`, not a URL), and a save's note was
    erased by the refresh after it.
- **Bundle:** 252,696 B raw and 75,534 B gzipped (caps 393,216 / 98,304);
  longest line 363 characters.
- **Gates:** section 5.

## 3. Found, not fixed (outside the ask)

1. **The voice clone route writes on the wrong box.** `POST /api/voice/clone`
   writes `deploy/tts-qwen3-vc/` in the checkout of the box the brain runs on
   (gx10-1). The live speech engine is `deploy/gx10-2/tts-qwen3-vc.service`,
   which binds gx10-2's own checkout. As the boxes are split, an uploaded
   voice lands where it is never read. Its `restart_required` also names
   `POST /api/robot/restart {"unit": "tts"}`, which runs `systemctl` on
   gx10-1, where that unit no longer runs. The console does not offer the
   upload, and the route is unchanged. Getting a clip to gx10-2 is a design
   question for the planning session.
2. **`UNIT_ALIASES` still lists `tts` and `stt` as this box's units.**
   `start`, `stop` and `restart` on them run gx10-1's user manager, which does
   not have them since the speech box moved. It is not changed here: the
   health view reads the same table.
3. **After a wipe, the brain restart publishes the working tree.** The wipe
   restarts `brain.service`, which runs `uv run brain` from the tree. That is
   a publish (CLAUDE.md), so the tree it lands on is whatever gx10-1 holds.
   This is intended (Ryan asked for the op), and the Danger page's text says
   the console disconnects for a minute.

## 4. For gx10-1, when it next pulls

**The console pages are live on pull.** Everything behind them is brain code:
- the gallery and enrolment routes;
- the STT routes and the fixups change;
- the danger routes;
- `app_restart`;
- `write_enrolment`'s move.

All of it is live only after a gated brain restart. Before that restart, the
pages answer as the old brain does (503 stubs, 404s, 422 on an unknown
robot action) and say so in their error lines.

**Three first reads after the restart:**
1. People lists the real anonymous people, and a crop loads for one of
   them.
2. `GET /api/stt/substitutions` returns the eight built-ins and an empty
   `console`.
3. The wipe's dry run on the live store. The DRY RUN ONLY: it reads counts
   and starts nothing, and its kept list is the check that no setting is in
   scope.

**The first real wipe is Ryan's Phase 5 reset (entry 14), and nobody else's.**

**The app restart's first real use needs Ryan reachable.** A wedged daemon
needs the sudo line only he can run (CLAUDE.md, task 111).

## 5. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 488 files
  (population `git ls-files`). The last lint edits were:
  - an import sort in the two new test files;
  - two wrapped lines, `danger._call`'s signature and one test lambda.

  The mutation audit ran before those edits, which reorder imports and wrap
  lines only.
- **`make test`** (the row-keys lint, then the whole `tests/` tree),
  2026-09-29 from about 23:00:32Z to 23:08:17Z (the log's close):
  - **6,854 passed, 30 skipped, 1 xfailed, exit 0**, with zero anchored
    `^FAILED `/`^ERROR ` lines;
  - the last code file was written at 23:00:21Z, before the run began;
  - the 30 skips are results 114 section 6's population (this box is neither
    GX10);
  - the mint-crop timing test that failed 2 of 10 solo runs here (results
    114 section 8.6) passed on this run.
