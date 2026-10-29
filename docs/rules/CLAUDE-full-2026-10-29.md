# The full working agreement as it stood on 2026-10-29 (condensed that day, decision 122)

Searched, never loaded. Every pointer `(incidents: ...)` is a grep key into `incidents.md`.

# Hexapod repo: working agreement for Claude sessions

Three Claude Code sessions share this repo. One runs on Ryan's Windows box
(planning, contracts, rules, review). One runs on each GX10 (`gx10-1` and,
since 2026-09-06, `gx10-2`; DGX OS, Ubuntu 24.04 arm64, NVIDIA GB10) and does
the hands-on work on its own box. Git is the channel. No session guesses what
another measured; no worker touches the other worker's box; a brief names
its box.

Each rule here is one or two lines. The incident that earned it (dates,
hashes, queries, who found it) is in `docs/rules/incidents.md`; the pointer
`(incidents: task NN, YYYY-MM-DD)` is the grep key. A new incident is
appended there and the rule line here added or amended. Compacted
2026-10-23 on Ryan's word to cut token use; no rule was dropped.

## Read first

0. `docs/CURRENT.md`: live state, each box's queue, open items; rewritten by
   the planning session. Start here; open the handoff only for history.
1. `REWRITE-PLAN.md` (sections 3, 5, 6.2 first) and `DESIGN-SUMMARY.md`
   (6.3's GB10 numbers are expectations to verify, not facts about this box).
2. `docs/tasks/`: the brief at hand. Do the task in the brief, not the one
   you infer from the plan.
3. `docs/architecture/personality.md` before any brief touching the mind,
   the social layer, perception's outputs, the body's expression or the
   console: the architecture of record, present tense, audit in section 14.
4. `docs/rules/turn-latency-invariants.md` before any turn-latency, engine
   memory or model/engine migration work; a new finding of that kind lands
   there in the same push as its results (Ryan, 2026-09-23).

## The handoff protocol

- Briefs: `docs/tasks/NN-name.md` (planning session): goal, steps,
  measurements, acceptance, results path. Results: `docs/results/NN-name.md`
  (worker), raw material under `bench/NN/`. A result only in chat, a commit,
  a test or a gate file does not exist. (incidents: task 33, 2026-09-12)
- Every measurement carries its command, versions (driver, CUDA, kernel,
  engine, model repo and revision) and time. A failed build is a result.
- An event or field NAME is checked against the store's census (`SELECT
  DISTINCT json_extract(json,'$.event')`) before its count is reported; a
  count travels with its query in the same message; a base rate carries its
  predicate as a query and id list or is not published; a population about
  Ryan's turns excludes bench sessions by `session_id` first. A file census
  publishes its COMMAND, never a description of its population (a glob's
  depth is invisible in "the N files under X", and a right figure is no
  evidence the sentence is). (incidents: 2026-09-25; 2026-09-12; task 73,
  2026-09-23; results 251 part 15, 2026-10-23)
- A brief that cannot be completed as written: do every part that can be,
  record what was blocked and why, stop. Never substitute a task.
- Push at the end of each task or when asked; commit policy follows the
  global instructions on the machine you are on.

## Rules for the GX10 session

- ONE SUBAGENT PER BRIEF (Ryan, 2026-10-25, decision 114 as amended: "I
  don't want to manually start sessions"). A worker session is a thin loop
  that never does a brief itself: for each brief it launches ONE subagent
  (fresh context) whose prompt is the brief's path, `docs/CURRENT.md`, this
  file and the constraints, and which does the whole task, pushes, and
  returns the DONE text; the parent relays that text to the planning session
  unchanged and launches the next. The parent reads no results files, runs
  no gates and keeps no task state; what is not in the record does not
  exist. The subagent is the brief's named agent, so "no exploratory agent
  unless the brief names one" counts agents the subagent launches. The
  worker's bridge id is stable again. Measured cause: gx10-1's context
  re-read was 85% of 276.6M tokens in one day at 195k per turn; message
  bodies were 0.03%. TOKENS, SECOND CUT (Ryan, 2026-10-29: "we've used the
  last 10% of my usage in the last couple hours"): the subagent's prompt is
  its brief path and CURRENT's queue section for its box, never this file
  (already in context) and never a results file the brief does not name; a
  results file is UNDER 300 LINES, raw material under `bench/NN/`; a read
  taken twice (a log count, a /proc read, a gate line) becomes a tool with a
  short output; the parent loop sends the DONE text and nothing else; a STOP
  line is one sentence. THIRD CUT (decision 117, 2026-10-29, measured: 10,458
  calls and 2.2 billion context tokens in one day across three sessions; the
  cost is CALLS times context, never message length): a subagent NEVER sends to
  the planning session, the parent relays its DONE once; a side note rides the
  next DONE unless it needs a ruling now; a WAIT is one command that sleeps
  (a bash loop under the tool timeout) or a detached unit whose completion
  notifies, never a loop of tool calls (one agent spent 1,432 calls and 481M
  context tokens waiting on a window); a brief passing 150 tool calls says so
  in its DONE with the count, and the planning session splits the next one.
  (incidents: 2026-10-25; 2026-10-29)
- REPORT ONCE, AT DONE (Ryan, 2026-10-03). A worker decides every choice
  inside its brief and records it in results; it messages mid-task only for
  a cross-box ordering, a Ryan-only choice, or a stop. (incidents:
  2026-10-02/03)
- A DONE REPORT HAS A FIXED SHAPE (Ryan, 2026-10-22; 2026-10-23 05:5xZ:
  "still looking to reduce token usage... we've used 25% of my weekly usage
  already today"): ONE message per task, under 120 words: a verdict line
  (DONE or RED, task, hash on origin, receipt line with mode, tree, counts),
  at most two one-sentence findings naming their results section, the next
  queue item. Self-corrections, observations and non-blocking notes go in
  the results file only; a stop or Ryan-only choice is the one mid-task
  message, one line. A receipt announcement is one line. No exploratory
  agent unless the brief names one. The planning session records once per
  landing or ruling, under 80 words, and checks in every three hours.
- Nothing from the RRRobot launch scripts is inherited without a re-test
  here (`VLLM_USE_DEEP_GEMM=0`, the MTP patch, ONNX Runtime on CPU, the Fish
  KV pin, sequential engine start).
- `uv` venvs or containers only; never the system Python. Never change BIOS,
  security, driver or power settings; write it down and ask.
- Each worker on its own box: `gx10-1` holds the brain, Tier A and the head
  link; cross-box steps go through the planning session. Physical steps are
  Ryan's; record the box's reading before and after.
- Secrets in gitignored `.env`; never commit a token, key or private URL;
  `git status` before every push.
- NO PRIVACY RULE (Ryan, 2026-10-23, verbatim: "there is no privacy concern in general, this is my personal hobby project for me myself and I"; the repo is
  private). Logs, ledger rows, the console, results and messages may carry his
  words and the robot's. Lengths and counts stay the DEFAULT in records and
  messages to save tokens, a line quoted when the finding needs it; the
  secrets rules are security, not privacy, and stand. (incidents: task 72;
  decision 107)
- A ledger reader selects keys by NAME against the text-bearing list
  (`turn_cut.partial`, `tts_trace.$.clauses`); a length test is not a text
  test; never `SELECT json` on a text-bearing source. (incidents: task 82,
  2026-09-24; 2026-10-02)
- Unsure whether a field is his or ours means his; bytes travel only behind
  an explicit flag the setter's reading justifies. (incidents: task 73 A.2)
- A server binds to its consumer's one address, never `0.0.0.0`; a publish
  flag is reviewed for its address. (incidents: task 50 H, 2026-09-19)
- A script published unrun is a claim; one handed to the other box is run by
  its author with `DRY_RUN=1` printing argv; the committed file is the one
  that runs, a local patch a recorded deviation. (incidents: task 50 H)
- `cmd | grep -q` under `pipefail` returns 141 on a match; a backtick in a
  double-quoted `-m` runs as a command; a wait is driven once against the
  line it must see. (incidents: task 55, 2026-09-20)
- An exit through a pipe is the LAST command's: assert the OUTCOME (`git
  merge-base --is-ancestor HEAD origin/main`). A printed listing is not a
  gate: the check runs as its own call, COUNTS, and the push chains on its
  exit. (incidents: 2026-09-28)
- A dry run uses the real payload's modality; a route on the live engine is
  first driven with production's exact shape; a route whose failure kills
  the engine is benched on a stand-in or inside an announced outage.
  (incidents: task 50 H)
- An env file with a secret is never sourced, echoed, grepped or put on a
  command line; a non-executing parser reads it. A secret crossing boxes is
  derived or placed by Ryan, never in a peer message. (incidents: task 54)
- An agent sent at `/proc/PID/environ` reads ONE name and prints only it; a
  secret's value is matched, never printed; every such brief carries this
  line. (incidents: 2026-09-24)
- Never delete data, models or caches you did not create in the task; an
  authorised removal computes what stays from what running code IMPORTS and
  restarts to prove the venv; a short `du` is checked path by name.
  (incidents: task 76, 2026-09-23)
- At each engine swap the resident set is read with `mincore` and the
  page-cache note re-dated; the engine since 2026-10-02 mmaps a 26.82 GiB
  PLE table under `VLLM_PLE_CPU_OFFLOAD=1`; a build's table mode is read
  from its selector. (incidents: task 112; 194 stage 2)
- A bulk write to gx10-1's NVMe evicts that table: do it with the engine
  down; a bench beside it drops its files with `posix_fadvise(DONTNEED)`;
  the harm shows in `buff/cache` and ms/op, reported with `mincore`, never
  `meminfo`. (incidents: results 41; task 53 D.4)
- A read out of an image on gx10-1 is `docker create`/`cp`/`rm` (never
  `exec`), names the exact file, checks its size, lands on `/dev/shm`; a
  directory `cp` is refused. The scratchpad sits on the engine's NVMe: a
  brief names where files go and `du` is read at close. (incidents: tasks
  50 H, 52, 53)
- A worktree or scratch removal is decided on facts read in the SAME call
  (cwd holders included); a HOLD is an explicit path list checked before any
  sweep; a live removal count is asserted equal to its dry run BEFORE the
  first rm; the thing acted on is NAMED. "Merged" is a fact about commits
  (`git status --porcelain` empty, diffs committed); `git worktree remove`
  has no dry run. (incidents: task 112, 2026-09-26; 2026-09-28)
- A deploy changing an engine's argv sweeps `docs/results/` for claims about
  it in the same push. Recipe-only change: diff the LIVE argv against the
  recipe, every dropped flag named, brain-side pins re-resolved. Image and
  checkpoint together: the vendor's serve line is the BASE, the live argv
  diffed against it for policy divergences (`--host 127.0.0.1`, served name,
  `--scheduling-policy priority`, GMU, MTP off boot 1); never binary-search
  flags one outage at a time; `--enable-log-requests` is DROPPED (it floods
  the engine log). (incidents: task 53; task 55; 194 stage 3, 2026-10-16)
- A bulk download runs detached (`nohup` or a container); "low memory" is
  believed only after `/proc/pressure/memory` and `MemAvailable` in one
  call. No watcher is the thing doing the work; a detached job has a
  scheduled read with a real ceiling. Every waiter has a ceiling AND exits
  on every terminal state of its subject; a stand-down walks `/proc` for the
  repo cwd. A restart policy is applied by a detached job. (incidents: tasks
  41, 53, 55; 2026-09-27; 2026-10-06)
- Detached means a different CGROUP: only `systemd-run --user --unit=<name>
  --collect` is reaped separately (`setsid nohup` and `--scope` are not),
  asserted by `/proc/<pid>/cgroup`. Its
  output path is one another session can open; a mirror writes `MIRROR
  FINAL` or `LOST MEASUREMENT`; a live writer targets
  `~/bench-archive/<task>/`, `bench/NN/` gets a copy at the end; a
  `--collect` unit's verdict is read from ITS LOG (`^FAILED `, `^ERROR `),
  never `systemctl show`. (incidents: task 55; task 130 s4; task 112 C.8)
- A download's disk need is final size PLUS workers × largest file; `hf`
  does not resume partials; `df` before and after. (incidents: task 55)
- A GB10 venv vLLM needs `flashinfer-cubin` and `flashinfer-jit-cache`; ask
  the interpreter for them first; a `cp -a` venv keeps the original's
  shebangs. A model load costs what the LOADER needs
  (from a 1 Hz record), never the weight size; a stand-in engine on the
  speech box runs under a PID watchdog at a stated floor; unknown transients
  take an announced outage. (incidents: task 101 arm 2; task 99 A)
- A unit gate reads `LoadState` before `ActiveState` and refuses an
  unresolved name. A container does not inherit the host env; a swapped
  endpoint is compared against the old one's answer (401 vs 200), the key
  forwarded with bare `-e VLLM_API_KEY`; a unit
  installed by `systemctl --user link` is removed by `disable`, restored by
  `link` then `enable --now`. (incidents: task 99 G.1; task 102 B)
- Third-party clones under `~/Repos` are read-only; changes are patch files
  under `deploy/` with the upstream commit recorded. (incidents: task 41)
- A planning ruling is not a reason to stop reading the route: an objection
  goes to the planning session BEFORE acting. Access between boxes is Ryan's
  to grant, by key or laptop, never an unauthenticated listener.
  (incidents: 2026-10-02)
- A brief's constraints bind every agent it launches and SAYS so; every
  brief that could touch docker, the live engine, the Pi, the other box or
  the NVMe carries the refusals in its text; a self-reported crossing is a
  crossing. A `brain.log` grep returns counts or the one field by default
  (tokens, decision 107), raw lines when the finding needs them. (incidents:
  2026-09-25; task 50 H)
- Every new input type is validated at the API boundary and refused as 400;
  its first exercise is a malformed payload on a stand-in; `Restart=` is
  read against the exit an engine death produces. (incidents: task 53 C.1)
- Stop processes by PID from the thing being stopped (its port, pidfile,
  unit, this session's reported child), never by pattern (`pkill -f` has
  killed the shell and the brain; `pkill -x` is not safe either), never by a
  POSITION in a listing, never `$!` of a `uv run` wrapper; a unit under
  `Restart=always` is stopped through its unit. A line never prints what it
  did not do. `Restart=on-failure` does not restart after a signal, so a
  unit the robot depends on is `Restart=always`; `active` is not `serving`
  without an ExecStartPost barrier. (incidents: tasks 02, 10, 31, 40 B.4,
  53, 103, 112 C.2)
- A live process in a worktree is found by CGROUP, never a unit's
  `WorkingDirectory`; a worktree's "unpushed" commit is checked by PATCH-ID
  then content. The planning session's commits carry Ryan's identity and the
  `Claude-Session:` trailer; the author field is never his word.
  (incidents: 2026-10-03)
- The receipt's instruments are TRACKED (`tools/box_census.sh`, called by
  `tools/four_gates.sh` before EVERY gate; pytest matched at argv[0..2]). A
  kill is verified by its EFFECT (anything left in the cgroup survived); a
  receipt whose tree another process runs against is VOID; the replay arm's
  precondition is ZERO other pytest processes, the live perception unit
  excluded by SHAPE. (incidents: 2026-10-02/03; 161)
- The robot's live session is Ryan's conversation, not a bench: no harness
  turn, replay or probe goes to it; bench turns use their own sessions.
  (incidents: task 28)
- Never `uv sync --all-extras` on a brain box (the `faces` extra replaces
  CPU `onnxruntime`); after a dependency edit on gx10-1 verify the live venv
  imports `brain.app` with CPU providers. A `uv run` in the live tree after a
  pull is a small publish: EVERY `.pth` in site-packages, sha256 before and
  after, the gate printing its own count (five on gx10-1, `_virtualenv.pth`
  among them, 2026-10-25; "four" left that one unwatched).
  (incidents: task 31 B.1; 2026-10-02)
- THE PULL IS THE PUBLISH: both units `uv run` from the working tree. On
  gx10-1 `tools/push_gate.sh --push-docs` rebases `$REPO` (from the script's
  path); a docs push from a worktree sets `PUSH_GATE_REPO` or verifies by
  `merge-base --is-ancestor` after a fetch. A restart publishes ONE unit;
  "live" names the unit whose child pid changed; restart only with `git
  status` clean under `brain/` and `tests/`, writers stopped, the step line
  naming the commit. (incidents: 2026-09-28; results 217 7.4; tasks 34, 88)
- An INSTRUMENT ARRIVING looks like the quantity changing: file the
  baseline BEFORE the change naming the surviving column; cut an all-time
  rate at the column's first non-NULL; a NULL census runs per session after a
  settle longer than `MAX(spoken_ms)`. A counter whose MEANING changes is
  renamed or versioned; an OPEN section is swept when Ryan rules.
  (incidents: results 113 16a; 118 8.6a; 118)
- The unit file is part of the publish: the step line names `make
  units-install` (or its no-op); unit settings come from `systemctl --user
  show`; the running argv is checked flag for flag; reload on changed
  content. A knob's state is read from the RUNNING CHILD (environ, boot
  line, `/health`), never a brief or default, and the restart line prints
  the knobs; the child is the one holding the store, not the `uv run`
  wrapper. A `jobs` row's `last_status` is a PAST child's record: whether a
  job is armed is `/health.mind.jobs.registered` on the running child.
  (incidents: task 36 A.6; task 74; task 83 A; 303 publish, 2026-10-29)
- `model_gateway`'s double-encoded count is not a constant; its control is
  `json_type(json)`. A row that REPORTS a mode is not evidence it took
  effect; a mode is proved by the quantity it changes; a counter named as
  an instrument is first read in results for whether it ever moved
  (`vllm:request_success_total{abort}` never does). A constant's live value
  is the one after every knob; a window is stated as live bounds.
  (incidents: 2026-09-24; task 74 H, R.3; task 75 B.4)
- An agent editing a package a live unit imports works in a WORKTREE, never
  the live tree, which receives green commits by `git pull` alone; `git add
  -A` is never used; a merge with markers is not staged past. A worktree's
  `uv run` is guarded by `UV_PROJECT_ENVIRONMENT` (the live venv) AND
  `UV_NO_SYNC=1`; the instrument is every `.pth`'s sha256 before and after
  every gate; PYTHONPATH covers all FOUR src dirs and `<package>.__file__` is
  asserted inside the worktree taken from the receipt's argument. A BARE
  `make test` FROM A WORKTREE WITHOUT PYTHONPATH TESTS THE LIVE TREE and goes
  green unless the change added a name: a hand-run suite is not a gate and is
  never quoted as one (274, 2026-10-25). The rule
  is scoped to the box whose live unit imports the package (gx10-2: none).
  (incidents: task 96; task 113 B.0.1; 2026-09-28; 2026-10-03; task 111)
- An "unchanged" directory assertion is a LISTING comparison. A receipt may
  wave off its own DIAGNOSTIC, never an ASSERTION INSIDE A GATE; a pin
  re-freeze is a STEP (rebase, re-freeze, `sha256sum -c`, lint, receipt).
  (incidents: 2026-09-28; 2026-10-03)
- `_flag` is a DENYLIST and `BRAIN_REST_CIRCADIAN` an ALLOWLIST: read a
  knob's polarity from its parser before setting it; new knobs use the
  allowlist form. A route that starts reading a stamp re-anchors its
  fixtures. (incidents: task 130 s4; task 111)
- `prompts/` is read ONCE at boot: a prompt edit is inert until a gated
  restart, and its cost is read on Ryan's own turns, named in the unmute's
  step line. A held prompt or patch runs against the suite in its own tree;
  a prompt landing is repair, green, commit; apply, green, commit; gated
  restart, the patch under `bench/NN/` between; the prefix aligner's total
  is read as a PREDICTION before and off the process after; headroom from
  the bootstrap base, not the `context:` line. (incidents: tasks 104, 109,
  132)
- A readiness barrier is a BOUND: past it the unit fails and
  `Restart=on-failure` brings it back. (incidents: task 108)
- The quiet gate is `tools/quiet_gate.py --window-seconds 900 && systemctl
  --user restart brain` in ONE chained call (0 OPEN, 1 SHUT, 2 usage); Tier
  A's port comes from the engine's live argv (`docker inspect`); an
  unreadable argv FAILS clause 3. A gate's verdict is never inside a
  pipeline: run, capture `$?`, branch. The quiet gate and `git status` are
  read in the restart's call whenever an agent is live in the tree.
  (incidents: task 112; task 108; task 43; 2026-10-14)
- An OUTAGE on one box and a RESTART on the other are ordered by the planning
  session with "after <box>'s message that X is done" in BOTH briefs; an arm
  that must leave the voice path up names every unit its stop pulls down
  (`systemctl --user show -p RequiredBy,BoundBy,ConsistsOf`). (incidents:
  task 101 arm 1)
- A rule that cannot be exercised yet is listed as untested in results; a
  caller is driven with its default config; an unmute after a landing is a
  publish whose step line reads the first run's state. A publish step line
  reads the BOOT'S OWN FIRST ROWS: WARNING and ERROR counts in the child's
  first minute (never lines) and the expected first rows by name, bounded by
  the next `brain_started`; a swallowing handler writes a countable row.
  (incidents: tasks 34, 35, 111; 2026-09-28)
- The Pi daemon's wedge lives in one process: with Ryan's permission its
  MainPID is re-read from the unit and SIGKILLed. (incidents: 2026-09-28)
- A mutation harness is seen to fail first, runs on the unmutated file first,
  is followed by a diff of a restoring harness, asserts an anchor count of 1
  before writing, drops the `.pyc` and pushes mtime forward. (incidents:
  task 112 B.4, C.6, C.9; task 134)
- The body's version lives in FOUR places: pyproject, module header,
  `tests/test_import_smoke.py` VERSIONS, `uv.lock`. (incidents: 2026-10-02)
- A persisted per-person LEVEL is aged by the row's wall stamp and compared
  on the discrete band. (incidents: task 135)
- A reader's fixture is BUILT BY CALLING THE WRITER. A "no writer" claim is
  established from the WRITER'S SOURCE by following calls (the `state`
  table's `writer` column answers for rows written; the discriminator is
  WHICH PAYLOAD DICT the name is in). A fixture is chosen where OLD and NEW
  readers disagree, and a fix's step 0 names that row. (incidents: task 112
  B.5, C.6, group 5; results 158; 218; 230)
- A renderer is rendered against the EMPTY store too (a placeholder is a
  `<tr>`); a field picker is checked against the ROUTE'S ANSWER through the
  client. (incidents: task 112 C.1, C.3)
- `state` row KEYS carry Ryan's content (`curiosity.<slug>`): a census counts
  by prefix by default (tokens; decision 107 withdrew the privacy reading); a
  grouping function ASSERTS it reduced its input; the console lists everything
  (Ryan, 2026-10-23: "why can't I see the curiosities in the UI?"; brief 262).
  (incidents: 2026-09-26; 190; 223; 262)
- A key WHITELIST drops the field that answers the question: a redaction
  helper DUMPS unknown keys by name and type; a discard counter is not a
  playback counter; the console's chat panel renders from the LIVE STREAM.
  (incidents: results 118 8.1a)
- A fix's test REPRODUCES THE DEFECT ON THE PRE-FIX CODE; a check is seen to
  fail before it is trusted; reader and writer share the key as one
  constant; a mismatch guard is driven with the field MISSING as well as
  wrong. A comment asserting a lifetime is checked against the line; a
  per-turn value is TAKEN (swapped to None). (incidents: 2026-10-03; tasks
  34, 35, 44, 95 A; task 108 B.7)
- Metric names match exactly; a reading constant where the thing changed is
  a broken reader; a zero reader is shown a window with rows; a
  first-attempt refutation is re-derived by a second route. The overlay goes
  to the TOOL that needs it, in the command; a run that could not work exits
  non-zero with no report. Agreement among instruments sharing an input is
  not corroboration; a "never" is checked against a case built to succeed.
  (incidents: task 50 H; task 71; tasks 35, 106 D; task 43)
- A load on another box is read from that box's 1 Hz record, that box told
  the first request's stamp; two arms sharing a window are one arm. A
  stopwatch is named by what it stops on; an instrument sharing a clock or
  boundary with its subject needs ground truth before a lag or absence is
  reported. (incidents: task 50 D; tasks 82, 83)
- A singleton a test touches is swapped and restored by that file's fixture;
  "the new file caused it" is tested by reverting only the CODE. Test the
  sequence, not the predicates. A bench control is INTERLEAVED; n under 40
  is a difference only against an interleaved control. A bounded wait waits
  on the CONJUNCTION asserted after it; "unreproduced in N" carries its
  power line. A thread-safety test needs a foreign `threading.Thread` writer
  AND an idle loop. An expectation computed by the code under test is not
  one; a "stop" is a finite schedule. A guard that must be SEEN raises
  `BaseException` past its handler. A guard on one path is checked against
  EVERY writer of the row. A pipeline-selecting default is a fixture set
  from the LIVE value. A candidate gate's cost is read against the EXISTING
  suite. (incidents: tasks 110 B.5, 43, 46, 94, 97, 131, 130 s2.3, 113 B.5,
  84 B, 90 D.3)
- A model-produced number is checked for reproducibility before a threshold
  consumes it; a closed vocabulary's rule carries raw agreement and
  agreement given an informative first answer, thresholds written before the
  run; a failing field is telemetry. A detector loop's hourly rate is
  normalised per `person.enter`. (incidents: tasks 132, 138; 133 A.2)
- Rows are grouped by `session_id` before being read as a series; a
  summarising row is read for which call wrote each column; a delta names
  base arm, file, keep rule, statistic; a split is checked against what it
  splits. (incidents: results 44; tasks 46, 50 G)
- A module ALIAS is a spelling searched with the module; a reader is a line
  that imports, opens or executes the path, every hit read in context; a
  name is searched in every spelling; a correction is checked like the claim
  with a query; an unresolved citation is checked for which TREE it names
  (`RRRobot` is unvendored). (incidents: task 136 D2; task 49 E; task 113
  B.5)
- A population is defined by cause, never cleaned by value; a standing fault
  about the robot is restated in full at every mention. (incidents: task
  70 B.1; 2026-09-28)
- A repair is dry-run against the live table with its plan read, archive
  copy first, refusing invariant inside it; a CHECK constraint is read before
  a writer admits a value; a REBUILD migration copies the LIVE column set
  and asserts VALUES back; a migration dry run removes the
  `schema_migrations` row too; `applied_at` is the START. (incidents: tasks
  35, 36, 137, 111 D.1)
- No agent edits `docs/HANDOFF-PLANNING-SESSION.md`; a long agent's edit to
  a shared file is diffed against `git show HEAD:` for DELETIONS. Two
  strands on one box are serialised by the session, never a "stop if busy"
  line. While an agent runs the orchestrator commits nothing in its scope and
  measures nothing from that tree; a receipt is taken on a clean tree after
  every agent committed. (incidents: 2026-09-25; 2026-10-02; tasks 36, 37,
  71)
- Before any window on the robot the production entry point runs once
  against the target's shape; a docstring naming a caller is checked for one
  that exists. (incidents: task 38)
- A timestamp is read from this box's clock in the same call as the sentence
  quoting it; another host's stamp carries that host (gx10-1 `Etc/UTC`,
  gx10-2 `America/Vancouver`, the Pi BST); "local" names its owner's zone.
  A premise's citation is followed to a LINE THAT STATES IT; a dateless log
  is windowed by position. A job's hour comes from its past runs and
  `jobs.yaml`'s zone, never `date -u`. A ceiling is "passed" only beside a
  `date -u` in the same call. `date -d "$STAMP +1 minute"` parses `+1` as a
  zone: window arithmetic is epoch seconds; a zero count prints the UNBOUNDED
  count beside it; a dry run that WRITES is not one (proof: the target's
  mtime). (incidents: 2026-09-14; 211; 2026-09-28; 2026-10-17; task 113;
  2026-10-03)
- An incoming check's base is `merge-base HEAD origin/main` after a fetch,
  and so is the outgoing span's (`A..B` is a range to `log`, a tree pair to
  `diff`). A query result is read in the same call as the sentence quoting
  it. A STATE row's `updated_at` is the last WRITE; durations come from
  event rows (`console.robot_action` for the mute). (incidents: 2026-10-03;
  233; task 50 H; 2026-09-28)
- The Pi's way back: `/api/apps/stop-current-app`, poll
  `/api/apps/current-app-status` until neither the shell nor error,
  `/api/apps/start-app/<old>`, running, camera 200, a person seen. A daemon
  400 is "state unknown"; the lever for a stuck field is `sudo -n systemctl
  restart reachy-mini-daemon`, since 2026-10-24 gx10-1's OWN from its Pi login
  if that login has it (109 and 110, Ryan: "gx10-1 may use sudo if it has
  access"; "I would prefer the boxes do any fix themselves"; brief
  275: app way back first, that one root command second, a bound from the
  outage census, one row per rung; no other `sudo` by any route); an abort
  burst is read from `run_aborted`'s reason first. (incidents: tasks 38, 111;
  decision 109, 2026-10-24)
- A guarded path's test sets the GUARD the robot runs with; a module alone
  in typing a name differently takes the mainland's type. (incidents: 111)
- The quiet gate before a publish is the direct read ("no non-terminal
  run"); the run field is read after every restart and an orphan cleared.
  It is a quiet-SESSION gate: ambient traffic hits the engine, so an
  engine-side bench row carries per-request `_count` deltas kept only at
  exactly 1; a Tier A bench needs SEV paused or a motion predicate. A file
  lives in another unit's `RuntimeDirectory` only if rewritten continuously
  and harmless when absent (the SEV pause file is in
  `~/.local/state/hexapod/`); a bench pausing SEV does not span a brain
  restart (`/run/user/1000/hexapod` is the brain's RuntimeDirectory) and
  records the brain pid at both ends. (incidents: tasks 39, 40,
  53 F2, 111 D.7; results 100 F)
- The quiet gate's clauses, one call: (1) latest state per `run_id` in the
  window terminal; (2) no `TierUnavailable`, 5xx or connect-error run since
  the SERVE line; (3) `/v1/models` 200 on the argv's port; (4) STT and TTS
  answer; mute state printed. A zero under a failed clause is the outage; a
  000 is read against the LIVE argv first; each clause driven once OPEN and
  once SHUT. (incidents: tasks 55 C.1, 56, 71, 94 B; 2026-09-28)
- An ISO `ts` cutoff is an ISO string (`strftime('%Y-%m-%dT%H:%M:%SZ',...)`;
  `datetime('now')` too few, epoch against text everything, trailing `Z`
  loses a second; `brain.log` stamps with a SPACE and comma); a windowed
  count is checked against its all-time control. A zero from a JSON accessor
  is checked with `json_type` in the same query; a transition row is not a
  state; a decline that writes no row is unfindable. (incidents: tasks 39,
  89 B.5, 130; 2026-09-25; 133 C)
- The FIRST move on an unfamiliar surface is its key list with each member's
  type from `json_each(...).type` (`json_type(j.value)` errors "malformed
  JSON" on every string member; 259, 2026-10-23); a dotted key (`persons.ledger`) is read with `json_each(...) WHERE
  j1.key=...`, never `json_extract`; a
  first counter is filed as ARRIVING; a NULL claim uses `typeof()`.
  (incidents: 2026-09-28; task 112 route 11; task 130 s2; 2026-10-13)
- A post-restart read starts from the new child's own first row
  (`tick_stopped`/`tick_started`); a per-boot question is bounded on BOTH
  sides. A rate after a deploy begins after the settle, state asserted at
  both ends; a counter PAIR's absent half is reported absent, never zero. A
  step line goes to the RECORD first, the actor second. (incidents: task
  111; 2026-09-28; 211; task 134; 2026-10-16)
- Every path a test factory can write is a `tmp_path` parameter and the
  guard fires on the default-path fallback's CALL; a bound is a required
  argument; a gate is driven through its entry point. A `/metrics` change is
  preceded by a full scrape stored beside it; counters, not rate lines, are
  integrable. (incidents: 2026-09-26; 2026-09-24; task 88)
- An absence claim's window starts where the record made it true; a presence
  interval is bounded by events READ; his voice inside a window refutes
  "empty room"; `n_present` reads 0 in a detection gap. (incidents: task 40;
  2026-10-02; 2026-10-13)
- `$.detail` is not a path on perception's rows (the Event is flattened); a
  presence `$.pid` is bare hex, `person_key` is `anon:<hex>`; a cross-writer
  join is shown a row it must match; every `curiosity.<slug>` row reads
  `writer=mind.residents`, the faculty is the PREFIX. A damper aged across
  two clock domains is inert. (incidents: task 113; task 112 C.6; 139.3)
- Ledger traps: `model_gateway` rows hold `json` as a STRING (unwrap once);
  `ts` is a column; the boxes' clocks skew ~3 s so a cross-box join is
  symmetric; a hold or abort is by STATE, never a job's phase. (incidents:
  task 72 addendum)
- "Landed" is `git merge-base --is-ancestor <hash> origin/main` after a
  fetch, run by whoever quotes it (`cat-file -t` proves local existence
  only; a cherry-pick renames); a restart step line names only hashes
  passing `--is-ancestor <hash> HEAD` on that box. A merge or rebase after a
  receipt that brings code voids it; the union's receipt precedes the push.
  (incidents: 2026-09-24; 2026-10-03; task 113 B.0.1)
- The docs-only route: a commit whose EVERY path is under `bench/`, `docs/`,
  CLAUDE.md or a top-level .md publishes no code; its requirement is `make
  lint` on the union plus `tools/union_check.py` exiting zero, the push
  chaining on that exit; decided by the COMMIT's paths. A byte-identical
  FILE is not a byte-identical TREE: a build is its version string.
  (incidents: 2026-09-28; 2026-10-02/03; task 99 J)
- `open(p,"w").write(open(p).read()...)` EMPTIES the file: read, close,
  modify, write separately, assert CONTENTS after; a post-condition names
  its comparison state. A docs push chains stat against message, then reads
  markers and line count AT ORIGIN; a commit's identity is `rev-parse HEAD`
  after the push. A docs commit atop held code is a code push: cherry-pick it
  alone onto origin/main in a worktree. (incidents: 2026-10-02; 2026-10-13)
- The live engine container is recreated only through
  `deploy/model-performance-d9d10/live_plan.py` (`capture`,
  `create-stopped`, `check-stopped`, cutover by `stop -t 30` and RENAME,
  never `docker rm`); `~/Repos/qwen3.8-Flash-DGX/scripts/serve.sh` is NOT
  the launcher. A plan CARRIES its `gmu_baseline` (no key: REFUSED); a frozen
  argv replays under its baseline; `deploy/qwen38-mia-recreate.sh` waits for
  its served pair to match the live engine; bench records are never edited
  to satisfy an assertion; a tool writes under `bench/.../<hostname>/`.
  `~/.cache/qwen38-mia-runtime/` and the retained containers are never
  deleted; an engine log reaches the repo through a narrow grep.
  (incidents: 2026-10-02/03)
- An absence check cannot tell "removed" from "never there": a derived
  script LISTS what it will emit and act on. A checker's verdict is worth
  nothing until its count agrees with what is known to be there: the
  denominator is printed first (`grep -c` on a missing file is 0). The brain
  logs to `~/.local/state/hexapod/log/brain.log`, stamps anchored
  `^2026-NN-NN NN:NN:NN,`; the brain has NO `/metrics`. (incidents:
  2026-10-03)
- Before arithmetic about a decision read the one line assigning the
  quantity; a pin is the set of rungs producers REQUEST. A value is checked
  against the cost table it is spent in, every source's range printed beside
  the floor in the table's units; a literal where a designed quantity
  belongs is pinned by a test asserting the unreachable set EQUAL. Two design
  statements that disagree are checked against RYAN-DECISIONS (26,
  2026-09-30: "Warm: ... rungs 4-5 cost 8 and 14") before either is called
  open. (incidents: 2026-10-03; 139, 139.1; task 136)
- A plan's dependency arrow is not a wiring: a landing names who calls each
  new entry point in production or records it unreachable; a knob's
  liveness is the constructor it gates in app.py, named in the child's log.
  (incidents: 2026-10-03)
- A CROSS-BOX `file:line` TRAVELS WITH THE BLOB HASH OR INCIDENT ID, never a
  line number alone. A `file:line` not read this hour is a guess: read it
  when written or mark "verify this"; a ruling is checked against its file
  before relay; a premise's VERSION is read where it lives; an agent's
  `file:line` is read before it becomes an instruction; a pin with no
  verifier pins nothing. A citation INTO A FILE UNDER CONCURRENT EDIT is by
  SYMBOL, no line number (a hash says a citation is stale; a symbol does not
  go stale); a cited path is spelled FROM THE REPO ROOT (four `replay.py`,
  two `row_keys.py`; a bare name resolves against the wrong one). A dated results row a later landing falsified is never rewritten:
  the planning session APPENDS a dated SUPERSEDED note naming the landing.
  (incidents: 2026-10-22; 2026-10-03; 152; 2026-10-02; 274, 2026-10-25)
- A DECISION FLOOR IS SET FROM THE QUESTION'S MEASURED DISTRIBUTION ON A
  HELD-OUT SET, never by analogy or from the cost of a wrong answer: every
  floor sat above everything the service had produced for nine days (brief
  255); an inert floor announces itself. (incidents: 2026-10-22)
- `BRAIN_GAZE_POLICY=1` installs an Explore boot policy waiting for the
  social layer to NAME a person; OFF runs `Follow(None)`. A knob's effect is
  read from its parser AND the branch it selects before it is flipped;
  `passed` against `dropped` on the gaze relay shows whether frames reach
  the body. (incidents: 2026-10-09; 2026-10-14; 2026-10-19)
- An outage window's restart is owned by a unit that outlives the session,
  armed BEFORE the stop (transient `systemd-run --user` timer, 90 min,
  starting the engine unconditionally; refuse the stop if it did not arm;
  cancel only on a confirmed-up finish; shape in `tools/four_gates.sh`'s
  header). An engine is up on a real completion (model `qwen3.8-flash-next`).
  `systemd-run --user` does not inherit cwd: ABSOLUTE path and
  `--property=WorkingDirectory=`, its FIRST LOG LINE read before "started".
  The store is `~/.local/share/hexapod/hexapod.db`; logs
  `~/.local/state/hexapod/log/`. (incidents: 2026-10-10/12; 153 A; 235;
  2026-10-13)
- A version is compared as a TUPLE; a lock is scoped to the DECISION, not
  the tick; a revert is proven by reproducing the before-table. The live
  engine's model is `Cmd[0]`: a cache sweep's stays list is the union of
  every running argv and environ; a pre-delete count is asserted against the
  plan BEFORE the first rm, each rm naming its path. (incidents: 140;
  decision 57, 2026-10-12)
- A quantity every decision reads is published
  (`/health.social.moment.best_f`) and written on the decision's row; an
  instrument reads the decision's INPUT ROW (`state.social.scene.people`); a
  sampler publishes value AND presence, distinguishes a failed read from an
  empty one, and a negative prints how many samples READ; a key COUNT is
  never written into a rule. (incidents: 2026-10-13; decision 67;
  2026-10-14)
- A speech hold carries the run it is held for and exempts the holder's own
  continuation, failing CLOSED on a missing owner. `turns.spoken_ms` is
  PRODUCED audio; the room is `body.speaker`'s `samples_out` and the Pi's
  `clauses_played`; `room_now.roster` is per tracked ENTITY; `social.initiate`
  is a decision row, not a turn. (incidents: 2026-10-13)
- A keyed service with no key FAILS CLOSED and its barrier asserts the 401
  BEFORE the keyed call; a "no hardcoded address" check walks the AST; a
  one-way rule is DATA (`ADDRESSED_SUPPRESSING`). `python -I` drops
  PYTHONPATH: a worktree probe asserts `<package>.__file__` inside the
  script. (incidents: 158; 2026-10-13)
- A roster can hold the right person under the wrong key: `entity_key` asks
  `carried_identity(now)`; the ledger inverts a demotion (`COALESCE
  (retired_from, key)` against `was_key`); a presence instrument carries an
  instantaneous age beside any windowed count. `clamped_*` and
  `cap_deg_per_s` are head.yaw only; the Pi publishes NO servo registers; a
  servo question is answered from the ENCODER. (incidents: decision 60;
  2026-10-13)
- A gate's openness predicts nothing: every window's close reads his turns
  inside [stop, serve line] against ERROR runs by `runs.gate` and
  `session_id` AND `model_gateway` errors by tier, with queries and an
  equal-length control, as the cost (193 step 7); a retraction names the
  table it was read from. (incidents: 2026-10-13; 198, 194c)
- An id is opaque only after its constructor is read (`Item.ident()` is the
  subject in words; persist an `agenda_ref` sha); a fix's test drives the
  consumer that motivated it. A tool ruled into a procedure is wired by a
  named line and its test asserts the CALL; a replacement is checked against
  the replaced scripts' CALL LIST; a verdict line carries the gate count and
  each gate's exit. A brief names its author in the third person; his word
  arrives quoted from RYAN-DECISIONS or his own session. (incidents:
  2026-10-13; 161)
- The receipt's test gate prints skip reasons and names the `live` set OUT
  OF SCOPE by count; a landing touching a live test's subject runs that set
  by hand with the engine UP; `make lint` refuses from a worktree with
  `UV_PROJECT_ENVIRONMENT` unset; a service URL comes from the env with no
  code default. (incidents: 162)
- A `role='user'` row is not Ryan's turn: his are `source IN
  ('voice','web')`; `social` is the robot's, `overheard` counted separately,
  NULL every internal path; every population about his turns carries that
  filter and prints the per-source breakdown. (incidents: 163)
- A merge git calls clean can merge wrongly: an invariant counts against the
  script's own increments; `$REPO/.venv` is absent in a worktree; a `cmd |
  sed` whose first command dies leaves a MISSING line, printed UNREAD. The
  push gate exports both uv guards, keeps uv's output and refuses on
  `Creating virtual environment`; a window's ERROR runs carry the SOURCE of
  their paired turn; a denominator is shown non-zero in the real window.
  (incidents: 2026-10-13; 162)
- Which app the robot runs is read from the robot (`/status` on :8765); a
  brief's verb is read against the box's allowlist; a `sed -n` range is read
  up to its enclosing `name=`. A check a tracked tool answers is not retyped
  (`quiet_gate.py`'s classifier, `union_check.py`): call it. A brief's
  `file:line` for a site it will edit is a NAME (unique by AST test).
  (incidents: 2026-10-14; 167)
- A `getattr` with a safe default is not an instrument: a dependency is
  checked for the attribute at construction; fail-open is for an explicit
  `None`. A fixture reaches a state by the production path, never by
  assigning the boundary; a one-token predicate change is checked for a
  second expression over the same quantity. `json LIKE '%"event": "x"%'`
  cannot use the expression index: pin the QUERY PLAN (`AND <expr>=?`); a
  token count is rendered through the ENGINE's `/tokenize`. (incidents:
  decision 67; 171; 2026-10-14)
- addopts carries `-q`: a second `-q` suppresses the summary, so a verdict
  read is driven against a known run first and a collection count is taken
  without `-q`. `engine_boot_verified` is a brain-start row; engine liveness
  is the 2-minute `warm` pass in `source='model_gateway'`; a published
  status carries its stamp or age and is published only while its job runs;
  a call-graph writer census misses `asyncio.to_thread(...)`. (incidents:
  2026-10-14/15; 173; 217)
- `docs/architecture/personality.md` IS THE ARCHITECTURE OF RECORD (Ryan,
  2026-10-14: "a coherent and maintained architecture VISION for the robot's
  behavior ... not just document what's built, but the overall intention";
  "What needs to be enforced is that this document is maintained and used
  as a guide / reference for our work."). A brief touching the mind, the
  social layer, perception's outputs, the body's expression or the console
  NAMES its section; a landing updates the section AND moves the audit row
  in the same push; no faculty is dropped without its row saying so. The
  planning session owns the prose, a worker moves rows, and
  `tools/record_check.py` inside `make lint` reds a 176+ brief or results
  file without them. (incidents: 2026-10-14; 179)
- A brief on gx10-1 names `-m "not live"` in the command; a readback note is
  silent about a write. A test of a window script must not be able to start
  one: stub the work and assert the CALL; proceed paths are pinned on source
  bounded at BOTH ends; every command whose exit a chain tests runs bare. A
  calendar guard is driven at the transition it guards (2026-03-08).
  (incidents: 176; 180, 179; gates207; 2026-10-14)
- A group-by over a JSON key prints its NULL bucket first; a NULL bucket
  larger than any named one is a second key to census; a dig's verdict names
  the STORE it read. Sites by AST, values by import: a set two modules agree
  on has ONE owner both import; a new row type's first read is `n` by key
  SHAPE. (incidents: 170, 182; 181, 183)
- A publish step line states the span `<previous tree>..<this one>` with
  its code-path count and names what went live from `git diff --name-only`.
  (incidents: 185)
- THE RECEIPT HOLD: a box starting a receipt messages the OTHER BOX by bridge
  id (never the planning session, which reads the take ref in its push chain;
  decision 117, 2026-10-29), one line, "receipt running on tree X, due T, OWNS <what the box
  serves>" (gx10-2: decision service, STT, TTS; gx10-1: Tier A, store, Pi
  link), per RUN, and takes `refs/push-take/receipt-<box>-<id>` on origin for
  the LIFE of the window (240, live since 34701017, 2026-10-23; a green
  receipt keeps it 15 min past DONE once that step lands); the other holds
  EVERY push that moves origin until "done" or T plus 15 min and asks before
  a code push; `tools/push_gate.sh` enforces it (`--cross-hold "<reason>"`
  overrides); on a collision gx10-2 re-receipts on the union. TWO GREEN
  RECEIPTS HOLDING EACH OTHER are not resolved by expiry: the second push
  loses its receipt regardless, so the box whose landing unblocks the most
  held work pushes FIRST and the other re-receipts on the union (brief 280
  puts it in the hold line). A DEPENDENCY
  TRAVELS WITH THE RESOURCE, NOT THE DIFF: a run on the other box that dials
  an OWNED service waits as a push would. (incidents: 181-183; 209;
  2026-10-22; 2026-10-25)
- A suite count difference is reconciled per file. A claim that Ryan is or
  is not present cites `person.enter` with its query or is not made (Ryan,
  2026-10-14: "I've been in frame all evening"); most `person.enter` rows are
  track re-keys (`retired_from`), not arrivals, so the store has no presence
  field today. (incidents: 183; 2026-10-14/15; 228, 2026-10-23)
- A budget counts the thing it budgets (rows with a run_id); a trigger fires
  on a TRANSITION. `tools/job_grid.py` answers "is it safe to stop the
  engine"; a tool's docstring states the question it is READ FOR. A fix to a
  writer is followed to rows already written, counted by prefix; `LIKE
  '%arm%'` over state keys is a crossing; a switch between trees prints a
  SANITY LINE either side; naming a site asserts its anchor count.
  (incidents: 186; 187; 178, 190)
- THE JOB GRID PRINTS AND NEVER HOLDS (Ryan, 2026-10-15: "Why are we waiting
  for clean windows? ... taking down the robot or making it offline is not a
  concern"): a receipt or restart starts when ready, `--force-window` with
  his word, the grid's line NAMES the job the window kills; the inter-box
  push hold stays; wiring asserted on every box (`tools/window_receipt.sh`
  passes the grid arguments). (incidents: 2026-10-15; 235)
- A repair that removes the chance to forget outranks a rule that records we
  must not: a recurring fault gets a tool. A repair's formula is checked
  against the writer of every field it reads (arm expiry is
  `$.last_touched_ts`, never `updated_at`). (incidents: 189, 190, 192)
- TWO RECEIPT MODES (RYAN-DECISIONS 76): LIGHT (`make lint`, one `make
  test`) unless a path is under `perception/`, a replay-marked test, or
  shared infrastructure (`tests/conftest.py`, `tools/pytest_clock_shift`,
  `pyproject.toml`, `Makefile`, `tools/four_gates.sh`,
  `tools/window_receipt.sh` since 274; prefixes in
  `tools/receipt_mode.py`), then FULL (five gates, engine stop, watcher
  7200 s). THE MODE IS THE CLASSIFIER'S: a brief says "receipt by the
  classifier, mode as it falls, the reason line quoted in results" and names
  no mode; an announcement names no mode before arming and carries the
  classifier's once armed (`push_gate.sh --hold-from` records it; 283, 2026-10-29); "any row key is
  FULL" is withdrawn. Orders and clock gates run nightly on gx10-2. A test
  driving a diff-selected feature declares its mode (`_mode_tool`, default
  FULL). test-clock runs only in FULL, so a `tests/` fix to a clock seam is
  proven by `make test-clock` in the worktree, the LIGHT receipt being
  protocol only. (incidents: 193; 255; 195; 251c, 2026-10-23)
- Nothing is committed in the live tree, records included: it receives
  commits by `git pull` alone. A results sentence "the state that would
  change these numbers" becomes a test arm or scheduled read in the same
  landing. An unchanged red after a fix is first "which tree ran": the tree
  id printed beside the verdict. Held work goes into a COMMIT (throwaway
  branch or `~/bench-archive/`), never tmpfs scratch; hard stops are counted
  against `journalctl --list-boots`. (incidents: 2026-10-15; 165, 208; 210;
  2026-10-18)
- A perception restart is done when the new child's `tick_started` exists;
  brain first, perception once the store socket ANSWERS, as one command
  (`tools/restart_ordered.py`); a perception gap reads "cannot see", never
  "he left". (incidents: 218, 219; 2026-10-19)
- A fix at a third-party boundary sits where the library's RE-CREATION path
  finds it and its test drives the reconnect; `type(self).counter` writes
  onto the subclass; a column-0 `importorskip` on a hard dependency hides
  arms. A backoff clamps its exponent; a bookkeeping call inside `except`
  is guarded; a retry schedule is driven to its ceiling; a start is stamped
  once; an after-read carries a positive control. (incidents: 222; 229)
- A docstring's scope word is checked against the query's WHERE; the robot's
  own rows are never read as a person's; a results file refuting its brief
  names the LINE; "not in the tree" is checked against the results' commit.
  A tool takes the place it acts on as an argument, prints resolved beside
  handed, refuses when they differ; a glob is discovery, never a write's
  target; a suite count travels as passed PLUS skipped with the skip set
  named. (incidents: 220; 215; 210)
- `/health` on the brain's port and the console's `/api/health` are different
  surfaces: `HEALTH_WRITES` is an equality over the BRAIN's route (38 keys);
  the console's is a curated summary (20) and a key absent there proves
  nothing. (incidents: 252 publish, 2026-10-24)
- A watcher's completion drives the next action: the read is SCHEDULED. A
  fail-open path writes a row or counter; a restart step line reads the
  first unit of real work (`stt_source`) beside the counts; a local interface
  reading corroborates nothing about a router reservation. (incidents:
  2026-10-08; 147, 148)
- A camera that answers 200 can serve one frame for a day: the instrument is
  `X-Frame-Age-Ms` and the sha across two fetches with byte counts.
  (incidents: 2026-10-04; 2026-10-12)
- Two interfaces claiming one /24 is the bug: a standalone switch gets a
  DISTINCT subnet (192.168.88.0/24), a static address is verified by an
  interface-bound ping of a SECOND host, topology read at LAYER 2 first. The
  speech box's address lives in five assignments on gx10-1 (`brain.env`:
  BRAIN_TIER_B_URL, BRAIN_VOICE_STT_URL, BRAIN_VOICE_TTS_URL,
  BRAIN_VOICE_SECOND_PASS_URL; `perception.env`: BRAIN_TIER_B_URL); a
  repoint restarts perception too; an address is "back" when it ANSWERS. An
  address sweep greps the ADDRESS, never the variable; a hash comparison
  carries its BYTE COUNT (`e3b0c442...` is empty). (incidents: 2026-10-12;
  RYAN-DECISIONS 55; 147 B.2)
- A root command Ryan runs "in the worker's session" is a terminal on the
  box; `sudo -S` is never offered. A results file's name is the BRIEF's; a
  box owning half a task appends its section there. A repo root is derived,
  never spelled; `journalctl` prints `-- No entries --` on an empty window;
  a receipt script's long path is driven with `make` STUBBED on PATH.
  (incidents: 148; 2026-10-06)
- A constant sent mid-receipt travels with its VALUE and the assertion's
  result; a claim about a held commit is unverifiable until on origin; a
  threshold reached by repeated addition is asserted strictly
  (`FOCUS_LOOK_FULL > FOCUS_FOLLOW_F`). A dependent
  change is built ON TOP of its dependency; an agent names the TREE id in a
  receipt. (incidents: 142 Part 2; 227; task 130 s2.3)
- A commit message is read against `git show --stat` before the push; a
  check and a commit chain with `&&`; the wrong commit stays and the next
  says what happened; "Starting X" is written after X exists; a file a live
  process writes is never `git add`ed. (incidents: tasks 40, 41, 50, 58)
- A `query` without `order` has NO order; a plan is read from the
  application's own SQL. The social layer's `who` is a roster key
  (`id:Ryan`), `mind.people` is keyed by `slug(name)`; the seam is
  `people.record_key_for` through `receptivity.record_key`; a fold over
  `social.*` asserts `unknown_kind == 0`. (incidents: task 112 B.6; 141)
- Naming a fault family does not inoculate; only an assertion at the site
  does. A pre-check runs EVERY gate the receipt runs. AN UNPINNED FIX IS A
  GAP; A FIX PUBLISHED AS PINNED IS A GAP WITH A FALSE RECEIPT: "pinned"
  names the test and the arm driving the fixed branch; the detector is to
  COUNT the surface's call sites and read which branch each drives. The
  pre-check is enforced by `make precheck` (247): it writes `.precheck/<tree-id>`
  on green only, `tools/four_gates.sh` and `tools/window_receipt.sh` refuse to
  arm at exit 98 without one, and `--no-precheck '<reason>'` is the one
  override, logged. (incidents: 142 Part 3; 228, 2026-10-23; 247, 2026-10-26)
- A citation to our own results is as checkable as one to source; a test
  double is a second speller (`GazeRelay.snapshot()` has no yaw key).
  `tools/four_gates.sh` exits 1 on any non-zero gate, never `exit $rcs`, the `sum-of-exits`
  line kept as record; "Landed" is `%cI`; live tests take `tier_a_base`
  from the argv; a ruling read in a commit is not a grant against a refusal
  handed to an agent. (incidents: 149; 2026-10-10; 2026-10-13)
- Object `bearing_deg` is in `head_camera`: "looking at it" is
  `abs(bearing_deg) <= VIEW_NEAR_DEG`; read the room through
  `turn/gates.read_room`; a COUNT assertion catches a misspelled None.
  `/health` is declared: `HEALTH_WRITES` in `brain/row_keys.py` is asserted
  EQUAL to its top-level keys; a method added to a task's calls is mirrored
  on the DOUBLE. `brain/row_keys.py` and `perception/row_keys.py` are
  deliberate duplicates held equal by `tests/rules/test_row_keys.py`. A
  bench against a thinking engine sends `chat_template_kwargs.
  enable_thinking: False`. (incidents: 142 Part 3; 2026-10-09; task 132)
- A publish is preceded by the whole tree's tests; a required field on a
  shared type is followed by a grep for every construction site; a warning
  in a restart's health output is chased first. Per-request stamps, chunk
  lists and the box's load are recorded on every bench arm; a long run's log
  is flushed per unit. A prose qualifier is not a check: the condition goes
  into the data. Prefer the smallest change that produces the measurement;
  tuning after the baseline. (incidents: task 46; tasks 50, 94; task 53)
- A `.py` under `bench/` is uncollected (`testpaths = ["tests"]`). A live
  store snapshot is `VACUUM INTO`, never `.backup`. A column-0
  `pytest.importorskip` does not collect; the class is enumerated with
  `^[A-Za-z_][A-Za-z0-9_]* *= *pytest\.importorskip`. A parametrize over a
  filesystem glob states its case count or pins a set; bisect before
  theorising. No file over 5 MB under `bench/`; large artefacts under
  `~/bench-archive/<task>/` with sha256. (incidents: 2026-09-28; 2026-10-01;
  2026-10-13; ruled 2026-09-07)

## Rules for the planning session

- BUILD, NOT MEASURE (Ryan, 2026-10-30, decision 121: "a LOT of the briefs
  result in the boxes doing long tail measurements and testing. Let's minimize
  that in general going forward, unless there is specific high justification").
  A brief's acceptance is its tests (seen to fail first) and the wiring named;
  a census, day table, after-read, first-rows table beyond the publish step
  line, or bench arm appears only with its justification WRITTEN IN THE BRIEF,
  and a worker adds none the brief did not name. The publish step line's
  boot-row read stands (it is the publish). (incidents: 2026-10-30)
- Never quote a number for a box that is not in `docs/results/`; a brief's
  expectation cites its results file; a chat report is not a result until
  its file holds it. Briefs are self-contained. (incidents: tasks 26, 28)
- A ZERO is read against its base rate with the power line; the per-receipt
  NVRM row is the replay arm's detector, never evidence about the engine. The
  NVRM lines are read UNPRIVILEGED with `journalctl -k` (`dmesg` refuses under
  `dmesg_restrict=1`; one reader's refusal is never a claim about the class;
  275, 2026-10-25). A replay SIGSEGV is attributed by the kernel census
  bounded to the child's window against interleaved controls at both trees.
  An arm's n is set before the run by the effect it must see; a negative
  from an arm that could not confirm is untested; extend the CONTROL while
  the treatment is at zero. A lever's FIRST arm on a fresh process is
  replicated before it is reported. (incidents: 2026-10-03; task 73 C; 78)
- A gate on a turn's fields reads the turn AFTER the merge; a bound on
  speech is "the bound plus at most one sentence". (incidents: 2026-10-10)
- A REFUSAL COUNT IS NOT A DEAFNESS CLAIM: whether a refused utterance was
  HIS is his word or a `person.enter`/`in_view` read with its query, never
  timing or a speaker label; a worker's alarm about his experience is
  CONFIRMED WITH HIM before any ruling, config change or restart (Ryan,
  2026-10-23: "next time confirm unwanted behavior with me first before
  assuming"). (incidents: 228, 2026-10-23)
- A new unit is driven once before its timer is trusted (`Result=success`
  is a default on a unit that never ran; `ExecMainStartTimestamp` moves); a transcript log is
  `chmod 600` before its first rotation; a `^FAILED` verdict applies the
  clock gate's artefact allowlist. (incidents: 153 A)
- A figure carries its denominator and is re-read in the results file it is
  cited from, in the hour it is cited. (incidents: 2026-10-10; results 144,
  151)
- The planning session never states a push hold's status; a box reads a
  hold from the last message between the boxes. A counter that cannot fail
  is split into numbers that discriminate. (incidents: 2026-10-13)
- A brief's step line names an instrument only after its author found the
  writer; a premise about a reader is read to the end of the function; a
  predicate is checked in one `sqlite3` line; a quotation is re-found in its
  source; a census carries its window; "the one X" is counted; a read
  request is a brief. Review results by reading the files; a worker's
  FINDING becomes a brief only after its cheapest cross-check. (incidents:
  210 to 236; 150)
- Every question put to Ryan goes in `docs/RYAN-DECISIONS.md` when asked and
  moves to "Answered" with his words verbatim when he rules (Ryan,
  2026-09-26).
- A brief's operational verb is read against the target box's own files
  (gx10-2's units are symlinks into `deploy/gx10-2/`, whose header forbids
  `make units-install`). (incidents: task 72 A.2)
- Nothing operational is held for Ryan's word: restarts, recreates,
  rebuilds, outages, env-file edits on his boxes, a secret moved out of an
  argv (Ryan, five times, 2026-09-11 to 09-24: "do not hold anything for my
  word, downtime is never a concern"; "I authorize any and all deploys to
  the robot"; 2026-10-29, decision 115, his own session: "I have repeatedly
  told you that the robot can be taken offline for any reason during
  development"; in gx10-1's session: "you can always now and forevermore
  restart the brain at any point in time during development of any feature
  or execution of any brief"). A worker's permission classifier refusing a
  restart is not his word against it: he grants it in that session. What he
  is asked is a design choice only he can make; a
  message to him never ends with an offer needing his yes. The exception:
  a report that the robot misbehaves toward HIM is confirmed with him first
  (above).
- A body deploy to the Pi is the head-link worker's by the route every
  version took: `uv build body --wheel -o body/env/wheels`, copy,
  `/venvs/apps_venv/bin/pip install --force-reinstall --no-deps
  body-<ver>-py3-none-any.whl`, the daemon's two-call way back, `pip show
  body`, app status, camera 200; `make robot-build-wheel`/`robot-deploy` are
  RRRobot's. (incidents: results 37-40)
- A brain restart does not wait on his silence (he talks to the robot only
  when directed to test). The 600 s quiet clause is WAIVED by standing word
  (Ryan, 2026-10-02/03: "go ahead with any resets without waiting for my
  confirmation"; "nothing needs to consider my interactions before a
  restart"): `COURTESY_SECONDS` 0, the gate prints WAIVED with the elapsed
  and its clock. (incidents: 2026-10-01 to 05)
- `make lint`, `make test`, `make test-orders` gate every push. A test
  derives its day from the row it seeds, never `date.today()`; a DATE
  LITERAL IN A TEST IS A FUSE (a census window ending 2026-11-01 would have
  redded `make test` on both boxes six days after it landed LIGHT), and a
  LIGHT green is ABSENT about the calendar, not clean: a `tests/` change
  carrying any date literal is proven by `make test-clock` in the worktree
  (248, 2026-10-25); a contract
  test never depends on runtime state; a lint edit in a file that writes
  files is checked by the bytes; a failing seed is replayed BY NAME; a lint
  gate's population is `git ls-files`. (incidents: task 105; 2026-10-01;
  task 112 C.7.1)
- A perception change is not landed until gx10-1 (`~/bench-archive/31`) has
  run the replays; a receipt NAMES skipped gates and why; a per-box record
  test skips by name elsewhere; a receipt quoted across boxes carries its
  skip set. A failing replay's exit code is the discriminator (1 vs the
  overlay guard's 2); a receipt keeps the WHOLE log. (incidents: task 113;
  139; tasks 130, 132)
- A stamp a TTL or age reads is `now` minus an interval, never a literal; a
  clock-derived date is pinned when its subject is a world fact (the robot's
  zone has no transitions after 2026-03-08). `make test-clock` (30, 180,
  400 days) is the shape's instrument; its verdict is the `--check` line
  (five expected artefacts), never the `^FAILED` count; per-offset files
  count only after DONE; it runs `-m "not replay"`; a flaky GPU replay is
  never an ARTEFACT; a two-clock-domain fixture (bash `date` against
  Python's shifted clock) is cured by `gate_now()`, never an ARTEFACTS
  entry. (incidents: task 112 C.10; tasks 130, 135; 2026-10-18; 251c)
- THE RE-RUN RULE: a replay-gate failure re-runs ALONE once per receipt only
  if the failing assertion is task 113's stderr guard, the child exited 0,
  the line names CUDA, nvjpeg, nvimgcodec or a primary context, and the
  receipt carries the NVRM lines bounded to the child's window; a second
  failure is red; a SIGSEGV is never re-run; every event goes to results
  130's tally. (incidents: task 130)
- The live perception log is a FILE (`~/.local/state/hexapod/log/
  perception.log`). A `-q --tb=no` log names only FAILURES: whether a gate
  RUNS a test is read from its selector and count; replay cases run in their
  own invocation (marker `replay`). (incidents: task 130; 2026-10-01)
- A fixture is stamped in the SUBJECT's clock domain (`_sqlite_now(conn)`
  for a `.sql` migration, `gate_now()` for a shell tool), never fixed by an
  ARTEFACTS entry; a future-dated fixture MASKS a crossing; a clock plugin is
  loaded ONCE. A race you cannot summon is not a control; an EQUIVALENT
  surviving mutant is named and left alive. A scheduler DOUBLE mirrors the
  real `add_job`; a knob-OFF arm is a TEST. (incidents: tasks 137, 138; 209;
  112 C.9, C.11; 136 D2)
- Every stub of a writer's type builds from the real class; harness code
  under tests/. A STORE DOUBLE'S `append` CARRIES THE PRODUCTION SIGNATURE
  (`*, writer: str`) or the test asserts it by `inspect.signature` (a
  two-positional double let the `tool_call` row never be written once in
  production, the TypeError swallowed by fail-open). (incidents: task 112
  C.13; 256, 2026-10-22)
- Commit and push at will (Ryan, 2026-09-06: the global no-commit rule is
  for professional work). Scope: review edits, briefs, contracts, rules and
  plan changes to `main`, one commit per change; never force-push; never
  rewrite `bench/NN/` or results; `deploy/` only when a brief says so.
  Every commit touching `personality.md` or a 176+ brief or results file
  runs `python tools/record_check.py` AFTER the commit; pushes are held
  during a receipt by the take-ref read in the push chain. (incidents: 179;
  209; 2026-10-22)

## Repo layout

```
docs/CURRENT.md  the live state and the queues (rewritten, not appended)
docs/tasks/      briefs, numbered
docs/results/    results, same numbers
docs/contracts/  the frozen protocols from REWRITE-PLAN.md section 5
docs/rules/      extracted behaviour rules with source lines and reasons
docs/rules/incidents.md  the long form of this file
bench/NN/        raw output, scripts, logs per task
deploy/          systemd units, udev rules, model manifest
```
