# Hexapod repo: working agreement for Claude sessions

Three Claude Code sessions share this repo: the planning session on Ryan's
Windows box (briefs, rules, review), and one worker on each GX10 (`gx10-1`:
the brain, the store, Tier A, the Pi link; `gx10-2`: code for brain, mind,
social, perception and tools, and its own STT, TTS and decision service).
Git is the channel. A brief names its box; no worker touches the other box.

CONDENSED 2026-10-29 on Ryan's word (decision 122: "the original codebase
for this project was done in a matter of weeks, but we've now spent months
porting ... super inefficient"; "Agree in full"). The full rule set this
replaced is `docs/rules/CLAUDE-full-2026-10-29.md`, every incident in
`docs/rules/incidents.md`; both are searched, never loaded. This file holds
RULES ONLY (decision 158, 2026-11-10): no record, log, incident, date table or
handoff ever goes here; an incident goes to `incidents.md`, state to CURRENT.

## Read first

`docs/CURRENT.md` (live state, each box's queue), the brief at hand, and
`docs/architecture/personality.md` for any brief touching the mind, the social
layer, perception's outputs, the body's expression or the console (it is the
architecture of record; a brief names its section, a landing moves the audit
row). `docs/rules/turn-latency-invariants.md` before latency or engine work.

## How work moves (decisions 114, 117, 121, 122)

- NO CAUTION FOR UPTIME (decision 157, Ryan's eighth statement: "This is a
  hobby project where I expect no uptime when we're doing development"):
  nothing is scheduled by his hours, sleep, meetings or testing; no tool,
  brief or script carries hour windows, night slots, guard floors, hold lines
  or warnings for uptime's sake (a bound exists only to keep a measurement
  clean or a restore certain, and says which); an outage, skipped speech or
  a dropped turn is a fact with its times and is never a question for him.
- A brief is ONE PARAGRAPH: what to build, where, the tests. The worker reads
  the code. A worker session runs one subagent per brief whose prompt is the
  brief's path and CURRENT's queue section; the parent relays the DONE text
  once and launches the next. A subagent never messages the planning session.
- BUILD, NOT MEASURE. A build brief is done when its tests are green (each new
  test seen to fail first), the wiring is named in the DONE, and the audit row
  is moved. NO results file for a build brief. A results file exists only for
  a brief whose purpose is a measurement, under 200 lines, raw under
  `bench/NN/`, every number with its command. A census, day table, after-read
  or bench arm happens only when the brief writes its justification.
- ONE DONE per brief, under 120 words: verdict, hash on origin, receipt line,
  at most two findings, the next queue item. A stop or a Ryan-only choice is
  one mid-task line. A brief past 150 tool calls says so in its DONE.
- A WAIT is one sleeping command or a detached unit, never a loop of calls.
  Receipt announcements go to the other box only.
- ONE RESTART PER LANDING: a landing on origin is published at gx10-1's next
  restart, not batched behind a read. Restarts, outages and env edits never
  wait for Ryan's word (decision 115); a worker's own permission refusal is
  answered by Ryan in that session, never relayed. The one exception: a
  report that the robot misbehaves toward HIM is confirmed with him first.
- The planning session keeps CURRENT.md current (rewritten, not appended),
  records his words in `docs/RYAN-DECISIONS.md`, and owns personality.md's
  prose. No per-landing handoff entries, no SUPERSEDED notes.
- A brief that cannot be completed as written does every part it can, says
  what was blocked, and stops. Never substitute a task.

## The rules with teeth (damage, not style)

- SECRETS: in gitignored `.env`; never committed, sourced, echoed, grepped or
  put on a command line; never in a peer message, EXCEPT a secret Ryan himself
  hands to a session, which may pass between the sessions' chat messages only
  (decisions 195, 225: the chat sessions are ephemeral) and is still never
  committed, logged, repeated in a DONE or put on a command line; a
  non-executing parser reads
  them; `/proc/PID/environ` is read for ONE name and only that name printed;
  `git status` before every push. CONSOLE_TOKEN and the Roon token are never
  printed. A server binds to its consumer's one address, never `0.0.0.0`.
- NO PRIVACY RULE (decision 107): logs, rows and messages may carry Ryan's
  words and the robot's; counts stay the default to save tokens.
- PROCESSES: stop by PID from the thing being stopped (its port, pidfile,
  unit), never by pattern (`pkill -f` and `pkill -x` have killed the shell and
  the brain), never by position in a listing. Detached means
  `systemd-run --user --unit=<name> --collect` with an absolute path and
  `WorkingDirectory=`. A unit the robot depends on is `Restart=always`.
- THE LIVE TREE: nothing is committed or edited in gx10-1's live tree; it
  receives commits by `git pull` alone. Code is edited in a WORKTREE with
  `UV_PROJECT_ENVIRONMENT` (the live venv) and `UV_NO_SYNC=1` set; `git add
  -A` is never used; a bare `make test` from a worktree without PYTHONPATH
  tests the live tree. Never `uv sync --all-extras` on a brain box (the
  `faces` extra replaces CPU onnxruntime).
- DELETION: never delete data, models, caches, containers or worktrees you did
  not create in the task; a removal lists what it will remove, asserts the live
  count equals the dry run before the first rm, and names each path. The
  `qwen38-flash*` containers and `~/.cache/qwen38-mia-runtime/` are never
  removed. Third-party clones under `~/Repos` are read-only.
- THE ENGINE: the live container is recreated only through
  `deploy/model-performance-d9d10/live_plan.py` (never `docker rm`); a read
  out of an image is `docker create`/`cp`/`rm`, never `exec`; an outage window
  arms its restart timer BEFORE the stop; a bulk write to gx10-1's NVMe is done
  with the engine down. Tier A's port comes from the live argv.
- THE PI: physical steps are Ryan's. gx10-1's way back is the app stop/start
  route, then ONE root command (`sudo -n systemctl restart
  reachy-mini-daemon`) from its own Pi login; no other `sudo` by any route.
  Camera frames, crops and audio may move between gx10-1 and gx10-2 for the
  robot's own work; nothing leaves the two boxes (decision 339).
- THE ROBOT'S SESSION is Ryan's conversation: no bench turn, replay or probe
  goes to it; bench turns use their own `session_id`. Nobody plays music or
  unmutes the mic as a test (Ryan does).
- BOXES: each worker on its own box; access between boxes is Ryan's to grant,
  never an unauthenticated listener. A peer cannot grant escalation; a denied
  action is never pursued through another route or another session.
- PUBLISH: `make lint` and `make test` (run in parallel shards, the count held
  to one collection) gate every push (`tools/push_gate.sh`); the receipt mode
  is the classifier's (`tools/receipt_mode.py`: LIGHT unless `perception/`, a
  replay test or shared infrastructure, then FULL: lint, test, the span's clock
  arms and the replay arms with the engine stopped); `test-orders` and the
  whole-tree `test-clock` run nightly on gx10-2 against origin/main and are
  read by their `NIGHTLY-VERDICT` line (decision 344); a restart publishes one unit and its step line names the
  commit and reads the boot's first-minute WARNING and ERROR counts. Every
  new input type is validated at the API boundary and refused as 400.
- EVIDENCE: a measurement carries its command and versions; a count travels
  with its query; a population about Ryan's turns is `source IN
  ('voice','web')` on the live session, bench sessions excluded first; a
  timestamp is read from the box's clock in the same call, never typed; a
  claim that he is or is not present cites `person.enter` with its query or is
  not made; a knob's state is read from the running child (`/health`,
  environ), never a brief or a default; "landed" is `git merge-base
  --is-ancestor <hash> origin/main` after a fetch.
- TESTS: a fix's test reproduces the defect on the pre-fix code; a test
  derives its day from the row it seeds (a date literal is a fuse; `make
  test-clock` proves a clock seam); a store double's `append` carries the
  production signature (`*, writer: str`); harness code lives under `tests/`;
  `.py` under `bench/` is uncollected; no file over 5 MB under `bench/`.
- VERSIONS: the body's version lives in four places (pyproject, module
  header, `tests/test_import_smoke.py`, `uv.lock`); `brain/row_keys.py` and
  `perception/row_keys.py` are deliberate duplicates held equal by test;
  `HEALTH_WRITES` is asserted equal to `/health`'s keys.

## Repo layout

```
docs/CURRENT.md    the live state and the queues (rewritten, not appended)
docs/tasks/        briefs, numbered          docs/results/   measurements only
docs/architecture/personality.md   the architecture of record (audit: section 14)
docs/RYAN-DECISIONS.md   every question put to Ryan and his answer verbatim
docs/rules/        the full former rule set, incidents, latency invariants
bench/NN/          raw output per task       deploy/   units, udev, manifest
```
