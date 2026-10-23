# Hexapod repo: working agreement for Claude sessions

Three Claude Code sessions share this repo. One runs on Ryan's Windows box
and does planning, contracts, rule extraction and review. One runs on each
GX10 (`gx10-1` and, since 2026-09-06, `gx10-2`; DGX OS, Ubuntu 24.04
arm64, NVIDIA GB10) and does the hands-on work on its own box: bring-up,
builds, benchmarks, and the on-device code. Git is the channel between
them. No session guesses what another measured, and no worker touches the
other worker's box; a brief names the box it is for.

This file carries each rule in one to three lines. The incident that earned
every rule, with its dates, hashes, queries and the people who found it, is
in `docs/rules/incidents.md`; each bullet ends with a pointer of the form
`(incidents: task NN, YYYY-MM-DD)` to grep for there. A new incident is
appended to that file and the rule line here is added or amended.

## Read first

0. `docs/CURRENT.md`: the live state of the robot, each box's queue and the
   open items, rewritten (never appended) by the planning session; start here
   and open the handoff only for history.
1. `REWRITE-PLAN.md`: what is being built and why. Sections 3, 5 and 6.2 are
   the ones the GX10 work touches first.
2. `DESIGN-SUMMARY.md`: the hardware, power and compute decisions. Section
   6.3 has the measured GB10 numbers from the Spark community; treat them as
   expectations to verify, not facts about this box.
3. `docs/tasks/`: the brief for the task at hand. Do the task in the brief,
   not the one you infer from the plan.
3a. `docs/architecture/personality.md` before any brief that touches the mind,
   the social layer, perception's outputs, the body's expression or the
   console: the architecture of record for the robot's behaviour, intention
   in the present tense with the audit of what runs in its section 14.
4. `docs/rules/turn-latency-invariants.md` before any investigation of
   the robot's turn latency or the engine's memory, and before any model
   or engine migration: every fault found so far, its symptom in the
   ledger or the engine's log, the check that finds it, the fix taken,
   and the migration checklist. A new finding of that kind is added
   there in the same push as its results file (Ryan, 2026-09-23).

## The handoff protocol

- Briefs live in `docs/tasks/NN-name.md`, written by the planning session.
  Each has a goal, steps, the measurements to record, acceptance criteria,
  and the results path.
- Results live in `docs/results/NN-name.md`, written by the GX10 session, in
  the structure the brief asks for; raw numbers, logs and scripts go under
  `bench/NN/`. A result that exists only in chat, a commit, a test file or a
  gate file does not exist: the results file is the record. (incidents:
  task 33, 2026-09-12)
- Every measurement is recorded with the command that produced it, the
  software versions involved (driver, CUDA, kernel, engine version, model
  repo and revision), and the time. A build that did not work is a result.
- An event or field NAME is checked against the store's census before a
  count of it is reported: `SELECT DISTINCT json_extract(json,'$.event')`
  over the source and window. (incidents: 2026-09-25)
- A count is reported with the query that produced it, in the same message.
  (incidents: 2026-09-12)
- A base rate is published with its predicate as a query and its id list, or
  not at all. (incidents: task 73 Part B, 2026-09-23)
- A population about Ryan's turns excludes the bench sessions by
  `session_id` before anything is counted. (incidents: task 73, 2026-09-23)
- When a brief cannot be completed as written, do every part that can be
  done, record what was blocked and why, and stop. Do not substitute a
  different task.
- Push at the end of each task, or when asked. Commit policy follows the
  user's global instructions on the machine you are on.

## Rules for the GX10 session

- REPORT ONCE, AT DONE (Ryan, 2026-10-03 21:3xZ: "why are there so many back
  and forth reports between you and the boxes? shouldn't the boxes handle the
  assignments and simply report back when done?"). A worker decides every
  engineering choice inside its brief and records it in the results file; it
  messages the planning session mid-task only for a cross-box ordering (a
  receipt start or done, a hold), a choice that is Ryan's, or a stop (a red,
  a crossing, a blocked step). The planning session acknowledges nothing and
  records outcomes and rulings in the handoff. (incidents: 2026-10-02/03)
- A DONE REPORT HAS A FIXED SHAPE (Ryan, 2026-10-22, to cut token use; Ryan,
  2026-10-23 05:5xZ: "still looking to reduce token usage... we've used 25%
  of my weekly usage already today"): ONE message per task, at DONE, under
  120 words: one line of verdict (DONE or RED, the task, the hash on origin,
  the receipt line with its mode, tree and counts), at most two findings in
  one sentence each with the results section that holds them, the next queue
  item. Everything else, every self-correction, observation and non-blocking
  note included, goes in the results file and is read there; a stop or a
  Ryan-only choice is the one mid-task message, one line. A receipt
  announcement is one line. No exploratory agent unless the brief names one.
  The planning session records once per landing or ruling, in under 80
  words, and checks in every three hours with one line.
- Nothing from the current RRRobot launch scripts is inherited without a
  re-test on this box (`VLLM_USE_DEEP_GEMM=0`, the MTP config patch, ONNX
  Runtime pinned to CPU, the Fish KV pin, sequential engine start).
- Use `uv` virtual environments or containers; never install into the system
  Python. Never change BIOS, security, driver or power-management settings;
  if a step needs one, write it down and ask.
- Each worker works on its own box; a brief for the other box is not yours.
  `gx10-1` holds the brain, Tier A and the robot's head link; `gx10-2` is
  the second box. Cross-box steps go through the planning session, never one
  worker changing the other's box.
- Physical steps (power adapters, cables, meters, the Reachy) are Ryan's; the
  brief marks them. Record what the box reports before and after.
- Secrets go in gitignored `.env` files. Never commit a token, an API key or
  a private URL. Check `git status` before every push.
- A service log or a ledger row records the LENGTH of Ryan's text, never the
  text; his words stay in the brain's own store. (incidents: task 72)
- A ledger reader selects keys by NAME against the documented text-bearing
  list (`turn_cut.partial`, `tts_trace.$.clauses` carry his words); a length
  test is not a text test. Never `SELECT json` on a source that may carry
  text: whole rows in a transcript or results file are an echoed env file.
  (incidents: task 82 Part A, 2026-09-24; 2026-10-02)
- Unsure whether a field is his or ours means his, over any brief; bytes
  travel only behind an explicit flag the setter's own reading justifies.
  (incidents: task 73 A.2, 2026-09-23)
- A server a bench or task brings up binds to the one address its consumer
  is on, never `0.0.0.0`; `docker run -p PORT:8000` with no host address
  publishes everywhere. A publish flag is reviewed for its address.
  (incidents: task 50 Part H, 2026-09-19)
- A script published unrun is a claim; a script handed to the other box is
  run by its author first with `DRY_RUN=1` printing the assembled argv
  (`bash -n` checks grammar, not argv). The committed file is the one that
  runs; a local patch on the executing box is a recorded deviation.
  (incidents: task 50 Part H, 2026-09-19)
- `cmd | grep -q` under `pipefail` returns 141 on a SUCCESSFUL match, and a
  backtick fragment in a double-quoted `git commit -m` runs as a command. A
  wait or watch is driven once against the line it must see. (incidents:
  task 55, 2026-09-20)
- An exit code read through a pipe is the LAST command's. A step line asserts
  the OUTCOME (`git merge-base --is-ancestor HEAD origin/main`), never the
  exit of the command meant to produce it. (incidents: 2026-09-28)
- A printed listing is not a gate: the incoming-code check runs as its own
  call, COUNTS matches, and is read before the push runs, or the push chains
  on its exit code. (incidents: 2026-09-28)
- A dry run exercises the same modality as the real payload, and a route on
  the live engine is first exercised with production's exact shape. A route
  whose failure mode is the engine's death is benched beside the robot's
  engine only after a stand-in engine has taken the real shape, or inside an
  announced outage. (incidents: task 50 Part H, 2026-09-19)
- An env file holding a secret is never `source`d, echoed, grepped into
  output or put on a command line; a non-executing parser (python, systemd)
  reads it and it moves by writing. A secret moving between boxes is derived
  from a shared value or placed by Ryan, never put in a peer message.
  (incidents: task 54, 2026-09-20)
- An agent sent at `/proc/PID/environ` reads ONE name and prints only it; a
  secret's value is matched, never printed. Every brief that sends an agent
  at an environ carries this line. (incidents: 2026-09-24)
- Do not delete data, models or caches you did not create in the task. An
  authorised removal computes what stays from what the running code IMPORTS,
  read from source, never from what it declares (`body` declares none), and
  restarts the process to prove the venv. (incidents: task 76, 2026-09-23)
- A `du` that returns a short list is checked path by name before an absence
  is believed. (incidents: task 76, 2026-09-23)
- At each engine swap the resident set is read with `mincore` and the
  page-cache note in incidents.md re-dated; a bulk write's outage is decided
  by that reading. The engine serving since 2026-10-02 mmaps a 26.82 GiB PLE
  table under `VLLM_PLE_CPU_OFFLOAD=1`; a build's default table mode is read
  from its selector, never from the directory a mode would use. (incidents:
  task 112; 194 stage 2, corrected 2026-10-16)
- A bulk write to gx10-1's NVMe (a checkpoint pull, an image build, a large
  artefact) evicts the engine's mmapped table from page cache, so it happens
  while the engine is down; a bench beside the engine drops its own files
  with `posix_fadvise(DONTNEED)`. The harm shows in `buff/cache` and the
  loader's ms/op, never `MemAvailable`; a drop is reported with `mincore`
  before and after, never `meminfo`. (incidents: results 41; task 53 D.4)
- A read out of a container image on gx10-1 (`docker create`, `docker cp`,
  `docker rm`; never `docker exec`) names the exact file, checks its size in
  the image, and lands on `/dev/shm`, never `/tmp` or the engine's NVMe; a
  `docker cp` of a directory is refused (a symlink resolves to the whole
  package). (incidents: task 50 Part H, task 52, 2026-09-19/20)
- The scratchpad on gx10-1 sits on the engine's NVMe: an agent's brief names
  where its files go (`/dev/shm` for anything from an image, the scratchpad
  for small text) and `du` on it is read at each task's close. (incidents:
  task 53, 2026-09-20)
- A removal of a worktree or scratch directory is decided on facts read in
  the SAME call as the remove, including whether a process holds it as cwd;
  unregistered tmpfs scratch is removable once its results and `bench/NN`
  are committed later than its newest file. (incidents: task 112,
  2026-09-26)
- A HOLD is an explicit list of paths checked before any sweep rule, never a
  consequence of the sweep's criterion; a live removal count that differs
  from its dry run is asserted equal BEFORE the first rm. The thing acted on
  is NAMED, never derived from a listing or a moving quantity. (incidents:
  task 112, 2026-09-26)
- "Merged" is a fact about COMMITS: a worktree is removable only after `git
  status --porcelain` in it reads empty and its diffs are committed; `git
  worktree remove` has no dry run and is never run under a heading that
  calls it one. (incidents: 2026-09-28)
- A deploy that changes an engine's argv sweeps `docs/results/` for claims
  about that argv in the same push, with a dated correction beside each.
  (incidents: task 53, 2026-09-20)
- When only the recipe changes, the new argv is the previous engine's LIVE
  argv diffed against the recipe's, every dropped flag a named deviation, and
  every brain-side pin for the old engine (`BRAIN_PREFIX_BLOCK`,
  `--scheduling-policy priority`) re-resolved at the swap. (incidents: task
  55, 2026-09-21)
- When image and checkpoint change together, the vendor's own serve line for
  that pair is the BASE and the live argv is diffed AGAINST it for the
  robot's policy divergences (`--host 127.0.0.1`, the served model name,
  `--scheduling-policy priority`, the GMU, MTP off for boot 1); inherited
  tokens are never binary-searched one outage at a time. `--enable-log-
  requests` is DROPPED: it puts his conversations in `docker logs`.
  (incidents: 194 stage 3, 2026-10-16)
- The harness kills a supervised background task on page-cache growth, so a
  bulk download runs detached (`nohup`, or a container as
  `download-weights.sh` does); a "low memory" claim is believed only after
  `/proc/pressure/memory` and `MemAvailable` are read in one call.
  (incidents: task 41, 2026-09-18)
- No watcher is the thing doing the work: a hash, download or reload runs
  detached and its poller is a separate process whose death costs only a
  notification. A detached job needs a scheduled read (a timer poll or a
  foreground wait with a real ceiling). (incidents: tasks 53, 55,
  2026-09-20)
- Every waiter carries a ceiling AND exits on every terminal state of its
  subject, including its death; a stand-down walks `/proc` for the repo's
  cwd rather than trusting the unit list. (incidents: 2026-09-27;
  2026-10-06)
- A container's restart policy is applied by a detached job with its own log
  and ceiling, never inside a harness watch. (incidents: task 55 boot 6,
  2026-09-21)
- Detached means a different CGROUP: only a transient `--user` SERVICE
  (`systemd-run --user --unit=<name> --collect …`) is reaped separately;
  `setsid nohup` and `--scope` are not. Detachment is asserted by comparing
  `/proc/<pid>/cgroup` with the shell's, never by parent or session id.
  (incidents: task 55, 2026-09-21; task 130 s4.1)
- A detached job's output path is one ANOTHER session can open (never the
  harness scratchpad); a mirror writes `MIRROR FINAL` on the source's
  terminal line and `LOST MEASUREMENT` when the unit is gone without one.
  (incidents: task 130 s4.2, 2026-10-02)
- A live writer's file does not live in the worktree: it targets
  `~/bench-archive/<task>/` and `bench/NN/` receives one copy at the end.
  (incidents: task 130 s4.3, 2026-10-02)
- A `--collect` unit's verdict is read from ITS LOG (anchored `^FAILED ` and
  `^ERROR `), never `systemctl show`, which returns defaults once collected.
  (incidents: task 112 C.8, 2026-09-27)
- A bulk download's disk need is the final size PLUS workers × the largest
  file, and a stopped `hf` download does not resume partials; room is `df`
  before and after, the worker count is chosen for the disk. (incidents:
  task 55, 2026-09-20)
- A GB10 venv vLLM carries `flashinfer-cubin` and `flashinfer-jit-cache` or
  the load dies with the GPU idle; ask the venv's interpreter for those two
  modules before blaming anything else. A `cp -a` venv copy keeps the
  original's shebangs. (incidents: task 101 arm 2, 2026-09-25)
- A model load costs the pool what the LOADER needs, read from the 1 Hz
  record of a previous load of that shape, never the weight size. A stand-in
  engine on the speech box runs only under a WATCHDOG killing it by PID at a
  stated MemAvailable floor or pressure line; an unknown transient is taken
  in an ANNOUNCED OUTAGE with the live engines stopped. (incidents: task 99
  Part A, 2026-09-24)
- A gate that checks units by name reads `LoadState` before `ActiveState`
  and refuses on a name that does not resolve. (incidents: task 99 G.1,
  2026-09-24)
- A container does not inherit the host's environment; a swapped endpoint is
  compared against the OLD one's answer (401 against 200), the key forwarded
  with bare `-e VLLM_API_KEY`. A unit installed with `systemctl --user link`
  is REMOVED by `disable`; the way back is `link`, then `enable --now`.
  (incidents: task 102 B, 2026-09-25)
- Third-party clones under `~/Repos` are read-only; a change we need is a
  patch file under `deploy/` applied at image or install time, with the
  upstream commit recorded. (incidents: task 41, 2026-09-18)
- A ruling from the planning session is not a reason to stop reading the
  route: an objection to a route crossing a standing rule goes to the
  planning session BEFORE acting. Access between the boxes is Ryan's to
  grant, by key or by his laptop, never by an unauthenticated listener.
  (incidents: 2026-10-02)
- A brief's constraints bind every agent its agent launches, and the brief
  SAYS so. `brain.log` CARRIES TRANSCRIPTS: a grep of it returns counts or
  is cut to the field wanted, never raw lines. (incidents: 2026-09-25)
- A constraint a session holds is not inherited by an agent it launches:
  every brief that could touch docker, the live engine, the Pi, the other
  box or the engine's NVMe carries the refusals in its own text, and a
  self-reported crossing is recorded as a crossing. (incidents: task 50
  Part H, 2026-09-19)
- Every new input type is validated at the API server's boundary (rank,
  width, row count, dtype, metadata) and refused as a 400; its first
  exercise is a malformed payload on a stand-in engine; a `Restart=` policy
  is read against the exit an engine death produces. (incidents: task 53
  C.1, 2026-09-20)
- Stop processes by PID, never by pattern (`pkill -f` has killed the shell
  and the brain unit). The PID is the one the process reports, never `$!` of
  a `uv run` wrapper; a process is found by PID or unit, never a pattern
  that can match the searcher; the fix is a different tool, not a more
  careful pattern. (incidents: tasks 02, 10, 31, 40 B.4, 2026-09-17)
- A process under `Restart=always` is stopped through its unit, never by
  signalling its PID. (incidents: task 53, 2026-09-20)
- A live process in a worktree is found by CGROUP, never by a unit's
  `WorkingDirectory`; a worktree's "unpushed" commit is checked by PATCH-ID,
  then by content. (incidents: 2026-10-03)
- The planning session's commits carry Ryan's git identity and the
  `Claude-Session:` trailer; the author field is never his word, which
  arrives quoted in RYAN-DECISIONS or in a worker's own session.
  (incidents: 2026-10-03)
- The receipt's instruments are TRACKED (`tools/box_census.sh`, called by
  `tools/four_gates.sh` before EVERY gate); the census matches `pytest` at
  argv[0], argv[1] or argv[2]. (incidents: 2026-10-03; 161, 2026-10-13)
- A kill is verified by its EFFECT (anything left in the cgroup is a
  survivor); a receipt whose tree another process runs against is VOID, not
  red. The replay arm's precondition is a census of ZERO other pytest
  processes, the live perception unit excluded by SHAPE (no `--replay`).
  (incidents: 2026-10-02)
- A pid comes FROM THE THING BEING STOPPED (its port, pidfile, unit, or this
  session's `$!` and its reported child), never from a POSITION in a
  listing. (incidents: task 112 C.2, 2026-09-26)
- `pkill -x` is not the safe form of `pkill -f`: a stand-in and the live
  service share an executable. A line never prints what it did not do.
  `Restart=on-failure` does not restart after a signal, so a unit the robot
  depends on is `Restart=always`, and `active` is not `serving` without an
  ExecStartPost barrier. (incidents: task 103, 2026-09-25)
- The robot's live session is Ryan's conversation, not a bench: no harness
  turn, replay or probe goes to it while the robot is live; bench turns use
  their own sessions, which the Pi does not speak. (incidents: task 28,
  2026-09-11)
- Never `uv sync --all-extras` on a box serving the brain (the `faces` extra
  replaces the CPU `onnxruntime`); after a dependency edit on gx10-1, verify
  the live venv imports `brain.app` with CPU providers only. (incidents:
  task 31 B.1, 2026-09-12)
- A `uv run` in the live tree after a pull is a small publish; the four
  `.pth` sha256s are read before and after. (incidents: 2026-10-02)
- THE PULL IS THE PUBLISH: both units run `uv run` from the working tree
  under `Restart=on-failure`. On gx10-1 the push gate advances the live tree
  (`tools/push_gate.sh --push-docs` rebases `$REPO`, derived from the
  script's own path, and answers for `$REPO`'s HEAD), so a docs push from a
  worktree sets `PUSH_GATE_REPO=<the worktree>` or verifies its hash by
  `merge-base --is-ancestor` after a fetch. The gated restart is the publish
  of the PROCESS. (incidents: 2026-09-28; results 217 7.4, 2026-10-17)
- A restart is a publish: restart the brain only when `git status` is clean
  under `brain/` and `tests/`, every writer has stopped, and the step line
  names the commit. A route committed but not restarted is not live; a
  restart publishes ONE unit, and "live" names the unit whose child pid
  changed. (incidents: task 34, 2026-09-12; task 88, 2026-09-24)
- An INSTRUMENT ARRIVING looks like the quantity changing: a baseline is
  filed BEFORE the change with the column that survives it named; an
  all-time rate is cut at the column's FIRST non-NULL; a NULL census runs per
  session_id and counts a NULL only after a settle longer than
  `MAX(spoken_ms)`. (incidents: results 113 16a; results 118 8.6a)
- A counter whose MEANING changes under one name is renamed or its section
  carries the version at the turn; a section framing a question as OPEN is
  swept when Ryan rules. (incidents: results 118, 2026-10-02)
- The unit file is part of the publish: a restart step line names `make
  units-install` (or its no-op), results record unit settings from
  `systemctl --user show`, never the file, and the running argv is checked
  against the unit flag for flag; a reload follows changed content, never
  the mtime warning. (incidents: task 36 A.6, 2026-09-13)
- A knob's state is read from the RUNNING PROCESS (its environ, boot line,
  `/health`), never a brief or a default, and the restart step line prints
  the knobs. The running process is the child holding the store open, never
  the `uv run` wrapper (the unit's MainPID). (incidents: task 74,
  2026-09-23; task 83 Part A, 2026-09-24)
- The `model_gateway` double-encoded count is not a constant; its control is
  `json_type(json)` (`text` against `object`). (incidents: 2026-09-24)
- A row that REPORTS a mode is not evidence it took effect; a mode is proved
  by the quantity it changes. A counter named as an instrument is first read
  in `docs/results/` for whether it has ever moved
  (`vllm:request_success_total{abort}` never does). (incidents: task 74
  Part H; task 75 B.4, 2026-09-23)
- A constant's live value is the one after every knob that touches it; a
  window is stated as its live bounds. (incidents: task 74 R.3, 2026-09-23)
- An agent editing `brain/` (or any package a live unit imports) on the box
  that runs it works in a WORKTREE (sparse, on tmpfs or the scratchpad),
  never the live tree, which receives only a committed green result by `git
  pull`. `git add -A` is never used; files are added by name, and a merge
  with markers is not staged past. (incidents: task 96, 2026-09-25)
- A worktree's `uv run` is guarded by BOTH `UV_PROJECT_ENVIRONMENT` (the live
  venv) and `UV_NO_SYNC=1`; the instrument is the sha256 of the four `.pth`
  files before and after every gate. (incidents: task 113 B.0.1,
  2026-09-26)
- A worktree run sets PYTHONPATH to all FOUR src dirs (`brain`,
  `perception`, `mind`, `body`) and asserts `<package>.__file__` resolves
  inside the worktree before any verdict, the worktree taken from the
  receipt's argument, never a literal. (incidents: 2026-09-28; 2026-10-03)
- An "unchanged" assertion on a directory is a LISTING comparison, not a sha
  of the files already there. (incidents: 2026-09-28)
- A receipt can wave off its own DIAGNOSTIC but never an ASSERTION INSIDE A
  GATE; a pin re-freeze is a STEP (rebase, re-freeze, `sha256sum -c`, lint,
  receipt). (incidents: 2026-10-03)
- `_flag` is a DENYLIST (a typo turns a knob ON) and `BRAIN_REST_CIRCADIAN`
  an ALLOWLIST: a knob's polarity is read from its parser before its value
  is set, and a new knob uses the allowlist form. (incidents: task 130 s4,
  2026-10-02)
- The worktree rule is scoped to the box whose LIVE UNIT imports the package
  (on gx10-2 none does). A route that starts reading a stamp re-anchors the
  fixtures that feed it. (incidents: task 111, 2026-09-28)
- `prompts/` is read ONCE at brain boot, so a saved prompt edit is inert
  until a gated restart; a prompt arm's cost is READ ON RYAN'S OWN TURNS when
  they resume, named in the unmute's step line. (incidents: task 109,
  2026-09-28)
- A prompt or patch held for later is run against the suite in the tree that
  holds it; a proxy assertion moving opposite to its subject is replaced.
  (incidents: task 132, 2026-10-05)
- A prompt landing is repair, green, commit; apply, green, commit; gated
  restart, the patch held under `bench/NN/` between. The prefix aligner's
  total is read as a PREDICTION before and off the process after; headroom
  is read from the bootstrap base, never the `context:` line. (incidents:
  task 104, 2026-09-25)
- A readiness barrier is a BOUND: past it the unit fails and
  `Restart=on-failure` brings it back, so that policy stays; the publish
  hazard's fix is the worktree rule. (incidents: task 108, 2026-09-25)
- The quiet gate is `tools/quiet_gate.py`, run in the SAME chained call as
  the restart: `python3 tools/quiet_gate.py --window-seconds 900 &&
  systemctl --user restart brain` (0 OPEN, 1 SHUT, 2 usage). Tier A's port
  comes from the engine's live argv (`docker inspect` `.Path`/`.Args`); an
  unreadable argv FAILS clause 3. (incidents: task 112, 2026-09-26)
- A gate's verdict GATES and is never inside a pipeline: run it, capture
  `$?`, branch on the variable. (incidents: task 108, 2026-09-25;
  2026-10-14)
- An OUTAGE on one box and a RESTART on the other are ordered by the planning
  session with "after <box>'s message that X is done" in BOTH briefs; an arm
  that must leave the voice path up first names every unit its stop pulls
  down (`systemctl --user show -p RequiredBy,BoundBy,ConsistsOf <unit>`).
  (incidents: task 101 arm 1, 2026-09-25)
- The quiet gate and `git status` are read in the same call as the restart
  whenever an agent is live in the tree. (incidents: task 43, 2026-09-18)
- A rule that cannot be exercised yet is recorded as untested in the
  results' list of untested rules. A test of a component's caller drives the
  CALLER with its default config; an unmute after a landing is a publish
  whose step line reads the first run's state. (incidents: tasks 34, 35;
  task 111, 2026-09-28)
- A publish's step line reads the BOOT'S OWN FIRST ROWS: WARNING and ERROR
  counts in the new child's first minute (never lines) and the expected
  first rows by name, bounded by the next `brain_started`; an absent reseed
  row with no swallow row is healthy. A swallowing handler writes a ledger
  row the step line can count. (incidents: 2026-09-28)
- The Pi daemon's wedge lives in one process: with Ryan's permission its
  MainPID is re-read from the unit and SIGKILLed; systemd brings it back.
  (incidents: 2026-09-28)
- A mutation harness is seen to fail first (break one route by hand, watch
  its tests fail); it runs on the UNMUTATED file first and stops if red; a
  restoring harness is followed by a diff of the file; an anchor's count is
  asserted 1 before the mutant is written; the module's `.pyc` is dropped
  and the mtime pushed forward on every write. (incidents: task 112 B.4,
  C.6, C.9, 2026-09-25/26; task 134, 2026-10-02)
- The body's version lives in FOUR places: pyproject, the module header,
  `tests/test_import_smoke.py`'s VERSIONS map and `uv.lock`. (incidents:
  2026-10-02)
- A per-person LEVEL persisted as a number is aged by the row's wall stamp,
  the gap subtracted from every remainder, compared on the discrete band.
  (incidents: task 135, 2026-10-02)
- A reader's test fixture is BUILT BY CALLING THE WRITER, never by
  hand-writing a dict shaped like the row. (incidents: task 112,
  2026-09-26)
- A "no writer" claim is established from the WRITER'S SOURCE by following
  the calls, never from a row census, a comment, a one-file grep or a
  call-site AST census alone (the `state` table's `writer` column answers
  for rows ever written); the discriminator is WHICH PAYLOAD DICT the name
  is in. (incidents: task 112 B.5, C.6; results 158; 218, 2026-10-17)
- A fixture is chosen where the OLD reader and the NEW one disagree (the
  untidy row); a fix's step 0 names that row and asks whether any arm holds
  it. (incidents: task 112 group 5, 2026-09-26; 230, 2026-10-19)
- A renderer is rendered against the EMPTY store as well as the seeded one;
  an emptiness check is shown an empty input first (a "no rows" placeholder
  is a `<tr>`); a field picker is checked against the ROUTE'S ANSWER through
  the client. (incidents: task 112 C.1, C.3, 2026-09-26)
- The `state` table's row KEYS carry Ryan's content (`curiosity.<slug>`; arm
  keys are opaque hex): a census counts them by prefix and never lists them,
  and a grouping function ASSERTS it reduced its input before printing.
  (incidents: 2026-09-26; 190, 2026-10-15; 223, 2026-10-19)
- A reader's key WHITELIST drops the field that answers the question: a
  redaction helper DUMPS unknown keys by name and type. A discard counter is
  not a playback counter; the console's chat panel renders from the LIVE
  STREAM, so "removed from the log" is checked against what it renders from.
  (incidents: results 118 8.1a, 2026-10-02)
- A fix's test REPRODUCES THE DEFECT ON THE PRE-FIX CODE (reverse-apply the
  source and watch the fixture produce the live defect), not only kills a
  mutant; an audit's last hole is often the fixture. (incidents: 2026-10-03)
- A check is seen to fail before it is trusted: a new assertion is run once
  against input that must fail it; a reader and a writer share the key as
  one constant; a mismatch guard is driven with the field MISSING as well as
  wrong. (incidents: tasks 34, 35, 44; task 95 Part A, 2026-09-24)
- A comment that asserts a lifetime is checked against the line; a per-turn
  value is TAKEN (swapped to None), never read. (incidents: task 108 B.7,
  2026-09-25)
- Metric names are matched exactly; a reading constant across arms where the
  thing changed is a broken reader; a reader returning zero is shown a
  window it must find rows in; a first-attempt refutation is re-derived by a
  second route before it leaves the box. (incidents: task 50 Part H,
  2026-09-19; task 71, 2026-09-23)
- The overlay goes to the TOOL that needs it, never the whole suite, and is
  in the command, never assumed; a run that could not do its work exits
  non-zero with no report; a report is read against its own log.
  (incidents: task 35; task 106 D, 2026-09-25)
- Agreement among instruments that share an input is not corroboration; a
  "never" read is checked against a case built to succeed. (incidents: task
  43, 2026-09-18)
- A load placed on another box is read from that box's own 1 Hz record, and
  that box is told the first request's stamp before the run; two arms that
  share a window are one arm. (incidents: task 50 Part D, 2026-09-19)
- A stopwatch is named by what it stops on; an instrument sharing a clock or
  boundary with its subject cannot see its bias, so ground truth (a
  constructed clip, a stamp on the far side) is built before a lag or an
  absence is reported. (incidents: task 50, 2026-09-19; tasks 82, 83,
  2026-09-24)
- A process-wide singleton a test file touches is swapped and restored by
  that file's own fixture; "the new file caused it" is tested by reverting
  only the CODE. (incidents: task 110 B.5, 2026-09-25)
- Test the sequence, not the predicates: a state a component only observes
  is changed from outside it in at least one test, and a guard is tested
  against the state sequence that ordered it, not only its deletion.
  (incidents: tasks 43, 46, 2026-09-18/19)
- A bench control is INTERLEAVED with its arms; a line with n under 40 is a
  difference only against an interleaved control. (incidents: task 94,
  2026-09-24)
- A bounded wait in a test waits on the CONJUNCTION of everything asserted
  after it; "unreproduced in N runs" carries its power line. (incidents:
  task 97 C.2, 2026-09-24)
- A thread-safety test needs BOTH a foreign `threading.Thread` writer and an
  idle loop. (incidents: task 131, 2026-10-02)
- An expectation computed BY THE CODE UNDER TEST is not one; a "stop" is a
  finite schedule asserted finite, never `math.inf`. (incidents: task 130
  s2.3, 2026-10-02)
- A guard that must be SEEN raises `BaseException` past the handler it
  guards, and is driven once through that handler. (incidents: task 97 D.3)
- A guard on one path is checked against EVERY path that writes the same
  row; the writer census is every call that reaches the table. (incidents:
  task 113 B.5, 2026-09-28)
- A default that selects a PIPELINE is a fixture: every test helper sets the
  knob from the LIVE value; the dataclass default is the way back.
  (incidents: task 84 B, 2026-09-24)
- A candidate gate's cost is read against the EXISTING suite as a second
  population before it is reported. (incidents: task 90 D.3, 2026-09-24)
- A model-produced number is checked for reproducibility on identical input
  before any threshold consumes it; a closed vocabulary's rule carries raw
  agreement and agreement given an informative first answer, thresholds
  written before the run; a field that fails is telemetry. (incidents: task
  132, 138, 2026-10-02/03)
- A per-hour rate of a detector loop's event is normalised by the event that
  produces it (per `person.enter`) before it is compared or built on.
  (incidents: 133 A.2, 2026-10-03)
- Rows are grouped by their identity column (`session_id`) before they are
  read as a series; a row summarising several calls is read for which call
  wrote each column. (incidents: results 44, 2026-09-18; task 46)
- A delta names its base arm, file, keep rule and statistic; a split is
  checked against the quantity it claims to split. (incidents: task 50 Part
  G, task 46 Part Q, 2026-09-19)
- A module ALIAS is a spelling, searched with the module; a reader is a line
  that imports, opens or executes the path, every grep hit read in context;
  a name is searched in every spelling (path, target, module, env key) and a
  behaviour change is verified by the whole tree. (incidents: task 136 D2;
  2026-10-03; 2026-09-24)
- A correction is checked like the claim it corrects, with a query.
  (incidents: task 49 Part E, 2026-09-19)
- A citation that does not resolve is checked for which TREE it names
  (`RRRobot` citations are deliberately unvendored); a NEW upstream citation
  carries the repo name at the site. (incidents: task 113 B.5, 2026-09-28)
- A population is defined by cause (its identity field), never cleaned by
  value. A standing fault about the robot is restated in full at every
  mention (what, since when, who can fix it). (incidents: task 70 B.1,
  2026-09-23; 2026-09-28)
- A repair is dry-run against the live table and its printed plan read; the
  archive copy precedes the write; an invariant that refuses the plan is part
  of the repair. (incidents: tasks 35, 36, 2026-09-13)
- A column's CHECK constraint is read before a writer admits a new value; a
  REBUILD migration copies the LIVE column set and its test asserts VALUES
  back. (incidents: task 137, 2026-10-03)
- A migration's dry run removes the `schema_migrations` row too;
  `applied_at` is the migration's START. (incidents: task 111 D.1,
  2026-09-26)
- No agent edits `docs/HANDOFF-PLANNING-SESSION.md`. A long-running agent's
  edit to a shared file is diffed against `git show HEAD:` for DELETIONS
  before commit; a brief's two rules are checked against each other before
  it is sent. (incidents: 2026-09-25)
- Two strands one session starts on one box are serialised by that session,
  never by a "stop if busy" line in the second's brief. (incidents:
  2026-10-02)
- While an agent runs, the orchestrator commits nothing in its scope (a
  results file it writes is in scope) and MEASURES nothing from that tree; a
  receipt is taken on a clean tree after every agent has committed, never
  from an archive copy. (incidents: tasks 36, 37, 2026-09-13; task 71)
- Before any window on the robot, the production entry point is run once
  against the target's shape; a docstring naming an injection or caller is
  checked for a caller that exists. (incidents: task 38, 2026-09-14)
- A timestamp is read from this box's clock in the same call as the sentence
  quoting it; another host's stamp carries that host or is converted (gx10-1
  is `Etc/UTC`, gx10-2 `America/Vancouver`, the Pi BST); a conversion into
  "local" names its zone from the owner, never the box. (incidents:
  2026-09-14; 211, corrected 2026-10-16)
- A premise's citation is followed to a LINE THAT STATES IT (two files citing
  each other have no source). A log whose lines carry no DATE is windowed by
  position before a time pattern is applied. (incidents: 2026-09-28;
  2026-10-17)
- A job's hour is read from its record of past runs and the scheduler's zone
  (`jobs.yaml`'s `timezone: America/Vancouver`), never `date -u`; the
  observed stamp is recorded beside every constant. (incidents: task 113,
  2026-09-27)
- A ceiling is called passed only beside a `date -u` read in the same call.
  (incidents: 2026-10-03)
- `date -d "$STAMP +1 minute"` parses `+1` as a timezone: window arithmetic is
  done in epoch seconds, and a zero count prints the UNBOUNDED count beside
  it. A dry run that WRITES is not a dry run; the proof is the target's
  mtime. (incidents: 2026-10-03)
- An incoming check's base is `merge-base HEAD origin/main` after a fetch,
  never HEAD, and so is the outgoing span's (`A..B` is a range to `git log`
  and a tree pair to `git diff`). (incidents: 2026-10-03; 233, 2026-10-19)
- A query result is read in the same call as the sentence quoting it, and
  re-run if older. (incidents: task 50 Part H, 2026-09-19)
- A STATE row's `updated_at` is the last WRITE, not the last change:
  duration questions go to append-only event rows (`console.robot_action`
  for the mute). (incidents: 2026-09-28)
- The Pi's way back: `/api/apps/stop-current-app`, poll
  `/api/apps/current-app-status` (null between) until neither the shell nor
  in error, `/api/apps/start-app/<old>`, confirm running, camera 200,
  perception seeing a person (all under `/api/` on :8000). (incidents: task
  38, 2026-09-15; task 111, 2026-09-28)
- A daemon 400 is "state unknown"; the only lever for a stuck field is `sudo
  systemctl restart reachy-mini-daemon` (Ryan's), so an app restart is taken
  only while he is reachable, status polled after every answer. An abort
  burst after an app restart is read from `run_aborted`'s reason field
  first. (incidents: task 111, 2026-09-28)
- A test of a guarded path sets the GUARD the robot runs with; a module
  alone in giving a name a different type is an island that takes the
  mainland's type. (incidents: task 111, 2026-09-28)
- The quiet gate before a publish is the direct read ("no non-terminal
  run"), not the proxy; the run field is read after every restart and an
  orphan cleared. (incidents: tasks 39, 40, 2026-09-16)
- The quiet gate is a quiet-session gate, not a quiet-engine gate: ambient
  traffic the brain's tables cannot see hits the engine, so an engine-side
  bench row carries the engine's per-request `_count` deltas (queue, prefill,
  inference) and is kept only when each is exactly 1; a Tier A bench needs
  SEV paused or a motion predicate. (incidents: task 53 F2; results 100 F)
- A file lives in ANOTHER unit's `RuntimeDirectory` only if rewritten
  continuously AND harmless when absent; the SEV pause file is in
  `~/.local/state/hexapod/`. A bench that pauses SEV does not span a brain
  restart (`/run/user/1000/hexapod` is the brain's RuntimeDirectory) and
  records the brain's pid at both ends. (incidents: task 111 D.7)
- The quiet gate's clauses, in one call: (1) the LATEST state per `run_id`
  in the window is terminal; (2) no `TierUnavailable`, 5xx or connect-error
  run since the engine's SERVE line (never its own `AmbientAborted`); (3)
  `/v1/models` 200 on the port from the argv; (4) STT and TTS each answer;
  the mute state printed beside them. A zero under a failed clause is the
  outage, never quiet; a 000 is read against the LIVE argv before it is read
  as dead; each clause is driven once OPEN and once SHUT. (incidents: task
  55 C.1; task 56; task 71; task 94 B; 2026-09-28)
- An ISO `ts` cutoff is an ISO string (`strftime('%Y-%m-%dT%H:%M:%SZ',...)`):
  `datetime('now',...)` returns too few, an epoch against the text column
  returns everything, a trailing `Z` loses a second; `brain.log` stamps with
  a SPACE and comma. A windowed count is checked against its all-time
  control in the same call. (incidents: task 39; task 89 B.5; task 130)
- A zero from a JSON accessor is checked with `json_type(json,'$.field')` in
  the same query; a transition row is not a state; `updated_at` is the
  as-of. A decline that writes no row is an outcome no reader can find.
  (incidents: 2026-09-25; task 133 Part C, corrected 2026-10-13)
- The FIRST move on an unfamiliar surface is its key list, each key with
  `type()` beside it (a present null is not absent). A key with a literal
  dot (`persons.ledger`) is read with `json_each(...) WHERE j1.key=...`,
  never `json_extract`; a first counter is filed as ARRIVING. sqlite3's
  shell shows `''` and NULL alike, so a NULL claim uses `typeof()`.
  (incidents: 2026-09-28; task 112 route 11; task 130 s2; 2026-10-13)
- A post-restart read starts from the new child's own first row
  (`tick_stopped`/`tick_started` settle which child wrote it), never the
  second the restart was ordered; a per-boot question is bounded on BOTH
  sides by that boot's markers. (incidents: task 111; 2026-09-28; 211)
- A rate after a deploy begins after the settle, the counter flat across two
  reads, the window's state asserted at both ends; a counter PAIR's absent
  half is reported absent, never zero. (incidents: task 134, 2026-10-03)
- A step line goes to the RECORD first and to the actor second. (incidents:
  2026-09-28; 2026-10-16)
- Every path a test factory's product can write is a parameter from
  `tmp_path`, and the guard fires on the CALL of the default-path fallback.
  (incidents: 2026-09-26)
- A bound is a required argument, and a gate is driven through its entry
  point. (incidents: 2026-09-24)
- A change read from an engine's `/metrics` is preceded by a full scrape
  stored beside it; a log's rate line is not integrable, the counters are.
  (incidents: task 88, 2026-09-24)
- An absence claim's window starts where the record made it true. A presence
  interval is bounded at both ends by events READ, his voice inside a window
  refutes "empty room", and `n_present` (gated on `in_view`) reads 0 in a
  detection gap. (incidents: task 40, 2026-09-17; 2026-10-02, 2026-10-13)
- `$.detail` is not a path on perception's ledger rows (the Event is
  flattened); a presence `$.pid` is bare hex while `person_key` is
  `anon:<hex>`; a cross-writer join is shown a row it must match. Every
  `curiosity.<slug>` row reads `writer=mind.residents`; the faculty is the
  PREFIX. (incidents: task 113, 2026-09-26; task 112 C.6)
- A damper aged across two clock domains is inert: a fixture's base comes
  from the clock its subject reads (a wall stamp beside a monotonic
  `_clock`). (incidents: 139.3, 2026-10-03)
- Ledger traps: `model_gateway` rows hold `json` as a STRING (unwrap once
  with `json_extract(json,'$')`); `ts` is a column, not a key; the boxes'
  clocks skew ~3 s, so a cross-box join is symmetric. A hold or abort is by
  STATE, never a periodic job's phase. (incidents: task 72 addendum,
  2026-09-23)
- "Landed" is `git merge-base --is-ancestor <hash> origin/main` after a
  fetch, run by whoever quotes it (`cat-file -t` proves local existence
  only; a cherry-pick renames); a restart step line names only hashes that
  pass `--is-ancestor <hash> HEAD` on that box. (incidents: 2026-09-24;
  2026-10-03)
- A merge or `pull --rebase` after a receipt that brings code voids the
  receipt; the union's receipt precedes the push. (incidents: task 113
  B.0.1, 2026-09-26)
- The docs-only route: a commit whose EVERY path is under `bench/`, `docs/`,
  CLAUDE.md or a top-level .md publishes no code; its union requirement is
  `make lint` on the union plus `tools/union_check.py` exiting zero, the
  push chaining on that exit. The route is decided by the COMMIT's paths,
  never by what the step called it. (incidents: 2026-09-28; 2026-10-02/03)
- A byte-identical FILE is not a byte-identical TREE: a build is identified
  by its version string. (incidents: task 99 Part J, 2026-09-24)
- `open(p,"w").write(open(p).read()...)` EMPTIES the file: a record edit
  reads, closes, modifies, writes in a separate `with`, and asserts the
  CONTENTS after. A post-condition names the state it compares to (the
  snapshot's bytes and the pre-arm `git diff`). (incidents: 2026-10-02;
  2026-10-13)
- A docs push chains stat against message, then reads markers and line count
  AT ORIGIN; a commit's identity is `git rev-parse HEAD` after the push,
  never the hash before a rebase. (incidents: 2026-10-02)
- A docs commit on top of held code commits is a code push: cherry-pick it
  alone onto origin/main in a worktree and push THAT. (incidents:
  2026-10-02)
- The live engine container is recreated only through
  `deploy/model-performance-d9d10/live_plan.py` (`capture`,
  `create-stopped`, `check-stopped`, cutover by `stop -t 30` and RENAME,
  never `docker rm`); `~/Repos/qwen3.8-Flash-DGX/scripts/serve.sh` is NOT
  the launcher (its line 136 is `docker rm -f`). (incidents: 2026-10-02)
- The tooling's baseline follows the reviewed engine: a plan CARRIES its
  `gmu_baseline` (dated `GMU_BASELINES` table; no key: REFUSED), a frozen
  argv replays under the baseline it was frozen under, and
  `deploy/qwen38-mia-recreate.sh` is not run until its served pair matches
  the live engine. Bench records are never edited to satisfy an assertion; a
  tool writes under `bench/.../<hostname>/`. (incidents: 2026-10-03)
- `~/.cache/qwen38-mia-runtime/` and the retained containers are never
  deleted. An engine's log reaches the repo only through a narrow grep.
  (incidents: 2026-10-02)
- An absence check cannot tell "removed" from "never there": a derived
  script is checked by LISTING what it will emit and act on. (incidents:
  2026-10-03)
- A checker's verdict is worth nothing until its count agrees with what is
  known to be there: the denominator is printed first (`grep -c` on a
  missing file returns 0). The brain logs to
  `~/.local/state/hexapod/log/brain.log`; a bound anchors the stamp
  (`^2026-NN-NN NN:NN:NN,`). The brain has NO `/metrics`. (incidents:
  2026-10-03)
- Before any arithmetic about a decision, read the one line that assigns the
  decided quantity; a pin is the set of rungs producers REQUEST.
  (incidents: 2026-10-03)
- A value is checked against the cost table it is spent in: every source's
  range is printed beside the floor it must clear, in the table's units; a
  literal passed where a designed quantity belongs is pinned by a test
  asserting the unreachable set EQUAL. (incidents: 139, 139.1, 2026-10-03)
- Two design statements that disagree are checked against RYAN-DECISIONS
  before either is called open (RYAN-DECISIONS 26, 2026-09-30: "Warm: ...
  rungs 4-5 cost 8 and 14"); a constant no test can reach is pinned against
  the ruling the day it is written. (incidents: task 136, 2026-10-03)
- A plan's dependency arrow is not a wiring: a landing's results name who
  calls each new entry point in production, or record it unreachable. A
  knob declared and read is not consulted: its liveness is the constructor
  it gates in app.py, named in the new child's log. (incidents: 2026-10-03)
- A CROSS-BOX `file:line` TRAVELS WITH THE BLOB HASH OR THE INCIDENT ID, never a
  line number alone: a citation moved twice between being written and pushed
  inside the section about stale citations (results 253's 7.6 part,
  2026-10-22). (incidents: 2026-10-22)
- A DECISION FLOOR IS SET FROM THE QUESTION'S MEASURED DISTRIBUTION ON A
  HELD-OUT SET, never by analogy with another question or from the cost of a
  wrong answer: every floor on the decision service sat above everything it
  had ever produced (max 0.83 in 498 decisions; `worth` 0 of 598 over 0.8;
  `addressed` never asked) and the engine changed nothing for nine days; an
  inert floor announces itself (brief 255). (incidents: 2026-10-22)
- A `file:line` not read in this hour is a guess: a brief's citation is read
  when written or carries "verify this"; a ruling is checked against its
  file before relay; a premise's VERSION is read where it lives when work
  starts. (incidents: 2026-10-03; 152, 2026-10-13)
- A `file:line` from an agent's report is read before it becomes an
  instruction; a pin with no verifier pins nothing. (incidents: 2026-10-02)
- `BRAIN_GAZE_POLICY=1` installs an Explore boot policy and waits for the
  social layer to NAME a person; OFF runs `Follow(None)`, which tracks a
  face. A knob's effect is read from its parser AND the branch it selects
  before it is flipped; `passed` against `dropped` on the gaze relay shows
  whether frames reach the body. (incidents: 2026-10-09; corrected
  2026-10-14, 2026-10-19)
- An outage window's restart is owned by a unit that outlives the session,
  armed BEFORE the stop (a transient `systemd-run --user` timer, ceiling 90
  min, starting the engine unconditionally; refuse the stop if it did not
  arm, cancel only on a confirmed-up finish; shape in `tools/four_gates.sh`'s
  header). An engine is confirmed up by a real completion (model id
  `qwen3.8-flash-next`). (incidents: 2026-10-10/12; 153 A; 235, 2026-10-19)
- A version is compared as a TUPLE, never text (`0.8.10`); a lock is scoped
  to the DECISION, not the tick; a revert is proven by reproducing the
  before-table row for row. (incidents: 140, 2026-10-12)
- The live engine's model is `Cmd[0]`, positional: a cache sweep's stays
  list is the union of what every running argv and environ names, read
  whole; a pre-delete count is asserted against the plan BEFORE the first
  rm, every rm naming its path literally. (incidents: decision 57,
  2026-10-12)
- `systemd-run --user` does not inherit the cwd: an armed unit takes an
  ABSOLUTE path and `--property=WorkingDirectory=`, and its FIRST LOG LINE is
  read before it is called started. The store is
  `~/.local/share/hexapod/hexapod.db`; logs are `~/.local/state/hexapod/log/`.
  (incidents: 2026-10-13)
- A quantity every decision reads is published
  (`/health.social.moment.best_f`); an instrument reads the decision's own
  INPUT ROW (`state.social.scene.people`). A sampler publishes the value AND
  whether the key was present; a key COUNT is never written into a rule.
  (incidents: 2026-10-13)
- A speech hold carries the run it is held for and exempts the holder's own
  continuation, never by priority, failing CLOSED on a missing owner.
  `turns.spoken_ms` is PRODUCED audio; the room is `body.speaker`'s
  `samples_out` and the Pi's `clauses_played`; `room_now.roster` is per
  tracked ENTITY, not presence; `social.initiate` is a decision row, not a
  turn. (incidents: 2026-10-13, Ryan: "went to speak but said nothing")
- A keyed service that starts with no key is the wrong service: the unit
  FAILS CLOSED and its readiness barrier asserts the 401 BEFORE the keyed
  call. A "no hardcoded address" check walks the AST; a one-way rule is DATA
  (`ADDRESSED_SUPPRESSING`). (incidents: 158, 2026-10-13)
- `python -I` implies `-E` and drops PYTHONPATH: a worktree probe asserts
  `<package>.__file__` inside the script. (incidents: 2026-10-13)
- A roster can hold the right person under the wrong key: `entity_key` asks
  `carried_identity(now)`, never the status word; the ledger inverts a
  demotion's direction (`COALESCE(retired_from, key)` against `was_key`); a
  presence instrument carries an instantaneous age beside any windowed
  count. (incidents: decision 60, 2026-10-13)
- `clamped_ticks`, `clamped_moves` and `cap_deg_per_s` are head.yaw only; the
  Pi daemon publishes NO servo registers; a servo question is answered from
  the ENCODER against a control joint. (incidents: 2026-10-13)
- A gate's openness predicts nothing: every window's close reads his turns
  inside [stop, serve line] against ERROR runs by `runs.gate` and
  `session_id` AND `model_gateway` errors by tier, each with its query and an
  equal-length control, reported as the cost (193 step 7); a retraction
  names the table the original was read from. (incidents: 2026-10-13; 198,
  194c, 2026-10-16)
- An id is called opaque only after its constructor is read (`Item.ident()`
  is the subject in words; persist an `agenda_ref` sha). A fix's test drives
  the consumer that motivated it, not the helper it added. (incidents:
  2026-10-13)
- A tool ruled into a procedure is wired by a named line in the script and
  its test asserts the CALL; a replacement is checked against the replaced
  scripts' CALL LIST; a verdict line carries the gate count and each gate's
  exit by name. (incidents: 161, 2026-10-13)
- A brief names its author in the third person; his word arrives only quoted
  from RYAN-DECISIONS or his own session. (incidents: 161, 2026-10-13)
- The receipt's test gate prints skip reasons and names the `live` set OUT OF
  SCOPE by count; a landing touching a live test's subject runs that set by
  hand with the engine UP. `make lint` refuses from a worktree with
  `UV_PROJECT_ENVIRONMENT` unset. A service URL comes from the env with no
  code default. (incidents: 162, 2026-10-13)
- A `role='user'` row is not Ryan's turn: his are `source IN
  ('voice','web')`; `social` is the robot's, `overheard` counted separately,
  NULL every internal path, labelled by name; every population about his
  turns carries that filter and prints the per-source breakdown.
  (incidents: 163, 2026-10-13)
- A merge git calls clean can merge wrongly: an invariant counts against the
  script's own increments; `$REPO/.venv` is absent in a worktree, and a `cmd
  | sed` whose first command dies leaves a MISSING line, printed as UNREAD.
  (incidents: 2026-10-13)
- The push gate exports both uv guards, keeps uv's output and refuses on
  `Creating virtual environment`; a window's ERROR runs are read with the
  SOURCE of their paired turn; a denominator is shown non-zero in the real
  window. (incidents: 162, 2026-10-13)
- Which app the robot runs is read from the running robot (the shell's
  `/status` on :8765), never a comment in a tree; a brief's verb is read
  against the box's allowlist; a `sed -n` range is read up to its enclosing
  `name=` line. (incidents: 2026-10-14)
- A check a tracked tool can already answer is not retyped (`quiet_gate.py`'s
  turn-source classifier, `union_check.py`): a one-off query CALLS it.
  (incidents: ruled 2026-10-14)
- A brief's `file:line` for a site the same brief will edit is a NAME (the
  one `emotion_tap(` call, unique by AST test), not a number. (incidents:
  167, 2026-10-14)
- A `getattr` with a safe default over a duck-typed argument is not an
  instrument: a dependency is checked for the attribute at construction;
  fail-open is for an explicit `None`; a quantity every decision reads is
  written on the decision's row. (incidents: decision 67, 2026-10-14)
- A fixture reaches a state by the production path (the scalar's own
  `_recompute`), never by assigning the boundary; a one-token predicate
  change is checked for a second expression over the same quantity.
  (incidents: 171, 2026-10-14)
- `json LIKE '%"event": "x"%'` cannot use the expression index: the pin is
  on the QUERY PLAN (`AND <expr>=?`). A token count is rendered through the
  ENGINE's template (`/tokenize`). (incidents: 2026-10-14)
- addopts carries `-q`: a second `-q` suppresses the summary count, so a
  verdict read is driven against a known run first, and a collection count
  is taken without `-q` and shown non-zero. (incidents: 2026-10-14/15)
- `engine_boot_verified` is a brain-start row; engine liveness is the
  2-minute `warm` pass in `source='model_gateway'`. A published status
  carries its stamp or age; a field is published only while its job runs
  (`loop.FIELD_JOB`, `jobs.superseded`); a call-graph writer census misses
  `asyncio.to_thread(...)`. (incidents: 173, 2026-10-14; 217, 2026-10-17)
- `docs/architecture/personality.md` IS THE ARCHITECTURE OF RECORD FOR THE
  ROBOT'S BEHAVIOUR (Ryan, 2026-10-14: "a coherent and maintained
  architecture VISION for the robot's behavior ... not just document what's
  built, but the overall intention of what will be built in the future, how
  they interact, and why"; Ryan, 2026-10-14 17:5xZ: "What needs to be
  enforced is that this document is maintained and used as a guide /
  reference for our work."). A brief touching the mind, the social layer,
  perception's outputs, the body's expression or the console NAMES its
  section; a landing updates the section AND moves the audit row in the same
  push; no faculty is dropped without its row saying so. The planning
  session owns the prose, a worker moves audit rows, and
  `tools/record_check.py` inside `make lint` reds a brief or results file
  176+ without them. (incidents: 2026-10-14; 179)
- A brief on gx10-1 names `-m "not live"` in the command, never "no POST
  anywhere" in prose. A note about a readback is silent about a write.
  (incidents: 176, 2026-10-14)
- A test of a window script must not be able to start one: stub the work and
  assert the stub was CALLED; an arm driving the receipt to completion
  cannot run inside the suite, so proceed paths are pinned on source bounded
  at BOTH ends. Every command whose exit a chain tests runs bare.
  (incidents: 180, 179, 2026-10-14; gates207, 2026-10-20)
- A calendar guard is driven at the transition it guards (the 2026-03-08
  gap); an aware datetime converted to its own zone returns itself.
  (incidents: 180, 2026-10-14)
- A sampler distinguishes a failed read from an empty one, and a negative
  verdict prints the count of samples that READ. (incidents: 2026-10-14)
- A group-by over a JSON key prints its NULL bucket first; a NULL bucket
  larger than any named one is a second key to census (`$.job` beside
  `$.event`). A dig's verdict names the STORE it read. (incidents: 170,
  182, 2026-10-14)
- Sites by AST, values by import: a set two modules must agree on has ONE
  owner both import. A new row type's first read is `n` by key SHAPE.
  (incidents: 181, 183, 2026-10-14/15)
- A publish step line states the span `<previous restart's tree>..<this
  one>` with its code-path count and names what went live from `git diff
  --name-only`, never from a sentence. (incidents: 185, 2026-10-15)
- THE RECEIPT HOLD: a box starting a receipt messages BOTH OTHER SESSIONS by
  bridge id, the planning session included, "receipt running on tree X, due
  T", per RUN (ruled 2026-10-22 after the planning session crossed three
  windows it was never told of; "the other box" dates from two boxes), and
  takes a ref on origin for the LIFE of the window (brief 240, LIVE since
  34701017, 2026-10-23 01:12Z; a green receipt keeps it 15 min past DONE for
  its push once that step lands); the other holds EVERY push that moves
  origin (docs included) until "receipt done" or T plus 15 minutes, and asks
  before a code push. `tools/push_gate.sh` enforces it (`--cross-hold
  "<reason>"` the override); on a collision gx10-2, which stops no engine,
  re-receipts on the union. A DEPENDENCY TRAVELS WITH THE RESOURCE, NOT THE
  DIFF: a receipt's announcement names the BOX and what it serves (gx10-2: the
  decision service, STT, TTS; gx10-1: Tier A, the store, the Pi link), and a
  run on the other box that dials one of them waits as a push would; "does it
  touch my span" was the wrong question when the question was "does it touch
  my box" (256/255, 2026-10-22). (incidents: 181-183, 2026-10-15; 209,
  2026-10-18; 2026-10-22)
- A suite count difference is reconciled per file, never explained as a net.
  (incidents: 183, 2026-10-15)
- A claim that Ryan is or is not present cites `person.enter` with its query
  or is not made; absence is never inferred from readings downstream of
  presence (Ryan, 2026-10-14: "I've been in frame all evening").
  (incidents: 2026-10-14/15)
- A budget counts the thing it budgets (rows with a run_id), never its own
  bookkeeping; a trigger fires on a TRANSITION, not a standing flag.
  (incidents: 186, 2026-10-15)
- `tools/job_grid.py` answers "is it safe to stop the engine", a fire in
  flight included; a tool's docstring states the question it is READ FOR.
  (incidents: 187, 2026-10-15)
- A fix to a writer is followed to the rows already written, counted by
  prefix; `LIKE '%arm%'` over state keys is a crossing. A switch between two
  trees prints a SANITY LINE either side that must differ; naming a site
  asserts its anchor count. (incidents: 178, 190, 2026-10-15)
- THE JOB GRID PRINTS AND NEVER HOLDS (Ryan, 2026-10-15 18:3xZ: "Why are we
  waiting for clean windows? I've said over and over again times that taking
  down the robot or making it offline is not a concern?"): a receipt or
  restart starts when ready, `--force-window` with his word as the reason,
  the grid's line kept to NAME the job the window kills; the inter-box push
  hold stays. Wiring is asserted on every box that runs the procedure
  (`tools/window_receipt.sh` passes the grid arguments). (incidents:
  2026-10-15; 235, 2026-10-19)
- A repair that removes the chance to forget outranks a rule that records we
  must not: a fault recurring in the hands of someone who knows the rule gets
  a tool, not a fourth statement. (incidents: 189, 192, 2026-10-15)
- A repair's formula is checked against the writer of every field it reads
  (arm expiry is based on `$.last_touched_ts`, never `updated_at`).
  (incidents: 190, 2026-10-15)
- TWO RECEIPT MODES (Ryan, RYAN-DECISIONS 76: "sure let's adopt 76"): LIGHT
  (`make lint`, one `make test`, no engine stop) unless a path is under
  `perception/`, is a replay-marked test, or is shared infrastructure
  (`tests/conftest.py`, `tools/pytest_clock_shift`, `pyproject.toml`,
  `Makefile`, `tools/four_gates.sh`; prefixes in `tools/receipt_mode.py`),
  then FULL (five gates, engine stop; its watcher ceiling 7200 s, since the
  suite outgrew 3600 on 2026-10-22 and killed a green receipt inside
  test-clock). THE MODE IS THE CLASSIFIER'S, NEVER THE BRIEF'S: a brief's
  acceptance says "receipt by the classifier, mode as it falls, the reason
  line quoted in results" and names no mode (253's brief said LIGHT and the
  perception mirror made it FULL; 255's said FULL for a row key and the
  classifier read LIGHT, since swallow-site slugs are deliberately not
  mirrored; the 2026-10-22 rule "any row key is FULL" was wrong and is
  withdrawn), and a worker's announcement names no mode before arming (the
  planning session copied a pre-arming "FULL" into the handoff, 6164e5d5).
  Orders and clock gates run nightly on gx10-2 against origin. (incidents:
  193, 2026-10-15; 255, 2026-10-22)
- A test driving a diff-selected feature declares its mode (`_mode_tool`,
  default FULL). (incidents: 195, 2026-10-16)
- Nothing is committed in the live tree, records included: it receives
  commits by `git pull` alone, and a divergence is resolved by comparing
  content. (incidents: 2026-10-15)
- A results sentence "the state that would change these numbers" becomes a
  test arm or a scheduled read in the same landing; an entry here about a
  fixed defect is read with its fix's hash. (incidents: 165, 208,
  2026-10-16)
- An unchanged red after a fix is first a question of which tree ran: a
  checkout's exit is tested, the tree id (`git rev-parse HEAD^{tree}`)
  printed beside the verdict. (incidents: 210, 2026-10-16)
- Held work goes into a COMMIT (a throwaway branch or `~/bench-archive/`),
  never a tmpfs scratch file; a tmpfs worktree's commit is anchored to a
  branch at once; hard stops are counted against `journalctl --list-boots`.
  (incidents: 2026-10-18)
- A perception restart is done when the new child's `tick_started` exists;
  the brain restarts first and perception once the store socket ANSWERS, as
  one tracked command (`tools/restart_ordered.py`), never two units on one
  line; a perception gap reads "cannot see", never "he left". (incidents:
  218, 219, 2026-10-17; 2026-10-19)
- A fix at a third-party boundary sits where the library's RE-CREATION path
  finds it (rebind the NAME the rebuild resolves) and its test drives the
  reconnect; `type(self).counter` writes onto the subclass; a column-0
  `importorskip` on a hard dependency hides arms. (incidents: 222,
  2026-10-19)
- A backoff clamps its exponent, a bookkeeping call inside an `except` is
  itself guarded, a retry schedule is driven to its ceiling; a start is
  stamped once and only the age derived; the after-read carries a positive
  control (a sibling writer non-zero on the same socket). (incidents: 229,
  2026-10-19)
- A docstring's scope word (this session, this person, this window) is
  checked against the query's WHERE; the robot's own rows are never read as
  a person's. A results file refuting its brief names the LINE and reads
  its subject; "not in the tree" is checked against the results' own
  commit. (incidents: 220, 2026-10-17; 215, 2026-10-19)
- A tool takes the place it acts on as an argument, prints what it resolved
  beside what it was handed, and refuses when they differ; a glob is
  discovery, never a write's target; a results append targets the file that
  already holds the sections. A suite count travels as passed PLUS skipped
  with the skip set named. (incidents: 210, 2026-10-17)
- A watcher's completion drives the next action: the read is SCHEDULED, and
  "I will check it" is not one. (incidents: 2026-10-08)
- A fail-open path writes a row or a counter a census can read, never only a
  line below ERROR; a restart step line reads the first unit of real work
  (the first turn's `stt_source` mark) beside the counts. A local interface
  reading corroborates nothing about a router reservation. (incidents: 147,
  148, 2026-10-08)
- A camera that answers 200 can serve one frame for a day: the instrument is
  `X-Frame-Age-Ms` and the sha across two fetches with byte counts (Ryan,
  2026-10-12: "the camera appears not working / dark"). (incidents:
  2026-10-04; 2026-10-12)
- Two interfaces claiming one /24 is the bug (`never-default` does not touch
  it): a standalone switch gets a DISTINCT subnet (192.168.88.0/24; gx10-2
  joins it), a static address is verified by an interface-bound ping of a
  SECOND host, and topology is read at LAYER 2 (ARP) first. (incidents:
  2026-10-12; RYAN-DECISIONS 55)
- The speech box's address lives in five assignments on gx10-1 (`brain.env`:
  BRAIN_TIER_B_URL, BRAIN_VOICE_STT_URL, BRAIN_VOICE_TTS_URL,
  BRAIN_VOICE_SECOND_PASS_URL; `perception.env`: BRAIN_TIER_B_URL): a repoint
  closes with no assignment naming the old address and restarts perception
  too; an address is "back" when it ANSWERS (`ping -I <iface> <gateway>`).
  (incidents: 2026-10-12)
- An address sweep greps the ADDRESS, never the variable, across code
  defaults, scripts, Makefile targets and tests; a hash comparison carries
  its BYTE COUNT (`e3b0c442...` is empty input); a `dynamic` count is read
  per address family. (incidents: 147 B.2, 2026-10-08)
- A root command Ryan runs "in the worker's session" means a terminal on the
  box; `sudo -S` is never offered. A results file's name is the BRIEF's; a
  box owning half a task appends its section there. (incidents: 148,
  2026-10-08)
- A derivation states what it cannot resolve; a repo root is derived, never
  spelled (the boxes spell `~/Repos` differently); `journalctl` prints `--
  No entries --` on an empty window (`-q -o cat`); a receipt script's long
  path is driven with `make` STUBBED on PATH. (incidents: 2026-10-06)
- A constant's form sent mid-receipt travels with its VALUE and the
  assertion's result; a claim about a held commit is unverifiable until on
  origin. A threshold reached by repeated addition is asserted strictly
  (`FOCUS_LOOK_FULL > FOCUS_FOLLOW_F`). (incidents: 142 Part 2, 2026-10-06;
  227)
- A dependent change is built ON TOP of its dependency, never re-typed into
  a commit that predates it; an agent names the TREE id in a receipt.
  (incidents: task 130 s2.3, 2026-10-03)
- A commit message is read against `git show --stat` before the push; a
  check and a commit chain with `&&`, never `;`; the wrong commit stays and
  the next says what happened. "Starting X" is written after X exists. A
  file a live process writes is never `git add`ed; a copy is. (incidents:
  tasks 40, 41, 50, 58, 2026-09-17/21)
- A `query` without `order` has NO order: a reader that needs one passes
  one; a plan is read from the application's own SQL. (incidents: task 112
  B.6, 2026-09-26)
- The social layer's `who` is a roster key (`id:Ryan`) and `mind.people` is
  keyed by `slug(name)`: the seam is `people.record_key_for` through
  `receptivity.record_key`; a fold over `social.*` rows reads only the
  PERSON's verdict and asserts `unknown_kind == 0`. (incidents: 141,
  2026-10-06)
- Naming a fault family does not inoculate; only an assertion at the site
  does. A pre-check runs EVERY gate the receipt runs. AN UNPINNED FIX IS A
  GAP; A FIX PUBLISHED AS PINNED IS A GAP WITH A FALSE RECEIPT OVER IT: a
  results sentence "pinned" names the test and the arm that drives the fixed
  branch (`window_left_s`, 228 step 1b: 0 of 2 call sites drove it); the
  detector is to COUNT the call sites of the surface under test and read
  which branch each drives. (incidents: 142 Part 3, 2026-10-09; 228,
  2026-10-23)
- A citation to our own results is as checkable as one to source; a test
  double is a second speller (`GazeRelay.snapshot()` has no yaw key).
  (incidents: 149, 2026-10-09)
- `tools/four_gates.sh` exits 1 on any non-zero gate, never `exit $rcs`; the
  `sum-of-exits` line stays as the record, and the two are one instrument.
  "Landed" is `%cI`, never `%ad`. Live tests take a `tier_a_base` fixture
  from the engine's argv. A ruling read in a commit is not a grant against a
  refusal handed to an agent. (incidents: 2026-10-10; corrected 2026-10-13)
- Object `bearing_deg` is in `head_camera`: "looking at it" is
  `abs(bearing_deg) <= VIEW_NEAR_DEG` with no head pose.
  `read_state("room_now")` prepends the mind's prefix; read the room through
  `turn/gates.read_room`. A COUNT assertion catches a misspelled None.
  (incidents: 142 Part 3, 2026-10-09)
- `/health` is a declared surface: `HEALTH_WRITES` in `brain/row_keys.py` is
  asserted EQUAL to its top-level keys; a contract in source is searched in
  source; a method added to a task's calls is mirrored on the answerer
  DOUBLE. (incidents: 2026-10-09)
- `brain/row_keys.py` and `perception/row_keys.py` are deliberate duplicates
  held equal by `tests/rules/test_row_keys.py`; a new key lands in both. A
  bench against a thinking engine sends production's body
  (`chat_template_kwargs.enable_thinking: False`). (incidents: task 132,
  2026-10-02)
- A publish is preceded by the whole tree's tests; a required field on a
  shared type is followed by a grep for every construction site; a warning
  in a restart's health output is chased first. (incidents: task 46,
  2026-09-19)
- Per-request stamps, chunk lists and the box's own load are recorded on
  every bench arm; a long run's log is flushed per unit. (incidents: task
  50; task 94, 2026-09-25)
- A prose qualifier is not a check: the condition under which a number holds
  goes into the data beside it. (incidents: task 53, 2026-09-20)
- Prefer the smallest change that produces the measurement; tuning comes
  after the baseline, never instead of it.
- A `.py` under `bench/` is uncollected because of `testpaths = ["tests"]`;
  an edit to testpaths is checked against bench/. (incidents: 2026-09-28)
- A snapshot of the LIVE store is `VACUUM INTO`, never `.backup`; a copy in
  progress is watched by its size. (incidents: 2026-10-01)
- A column-0 `pytest.importorskip` does not collect, so a whole-tree green is
  blind to that file; the class is enumerated with
  `^[A-Za-z_][A-Za-z0-9_]* *= *pytest\.importorskip`
  (`test_perception_sev.py`'s cv2 fails in both venvs). (incidents:
  2026-10-13)
- A parametrize over a filesystem glob makes coverage a function of disk
  state: the test states its case count or pins a declared set. Bisect
  before theorising. (incidents: 2026-10-13)
- No file over 5 MB goes under `bench/`; large artefacts stay under
  `~/bench-archive/<task>/` with sha256 and path in the results. (ruled
  2026-09-07)

## Rules for the planning session

- Never quote a number for this box that is not in `docs/results/`; a
  brief's expectation cites its results file. A worker's chat report is not
  a result until its file holds it. (incidents: tasks 26, 28)
- Briefs are self-contained: paths, versions, expected values with their
  source, and what "done" means.
- A ZERO is read against its base rate, with the power line, before it is
  called evidence; the per-receipt NVRM row is the replay arm's detector,
  not evidence about the engine, which is events per hour per box, never
  pooled. (incidents: 2026-10-03; corrected 2026-10-06)
- An arm's n is set before the run by the effect it must see against its
  control, the power line in the brief; a negative from an arm that could
  not confirm is untested, not refuted; a reading rule states its test per
  band before the run; extend the CONTROL while the treatment is at zero.
  (incidents: task 73 Part C, 2026-09-23)
- A lever's FIRST arm on a fresh process is replicated before it is
  reported. (incidents: task 78, 2026-09-23)
- A gate on a turn's fields reads the turn AFTER the merge; a merged-turn
  guard is tested with the real merge window; a bound on speech is "the
  bound plus at most one sentence". (incidents: 2026-10-10)
- A REFUSAL COUNT IS NOT A DEAFNESS CLAIM: whether a refused utterance was
  HIS is his word or a `person.enter`/`in_view` read with its query, never an
  inference from timing or a speaker label ("eight in 29 s is a person
  repeating himself" was a television with nobody in the room, and the gate
  was right); a worker's alarm about his experience gets its cheapest
  cross-check, asking him when he is awake, BEFORE the planning session rules
  a mode flip (Ryan, 2026-10-23 02:4xZ: "next time confirm unwanted behavior with me first before assuming": a report that the robot is
  misbehaving toward him is CONFIRMED WITH HIM before any ruling, config change
  or restart acts on it). (incidents: 228, 2026-10-23)
- A new unit is driven once before its timer is trusted: `Result=success` is
  a default on a unit that never ran (`ExecMainStartTimestamp` moves). A
  transcript-bearing log is `chmod 600` BEFORE its first rotation. A
  `^FAILED` verdict block applies the clock gate's artefact allowlist.
  (incidents: 153 A, 2026-10-10)
- A figure carries its denominator or it answers a question nobody asked.
  (incidents: 2026-10-10)
- A figure is re-read in the results file it is cited from, in the hour it
  is cited (our own retractions sound settled); no rate without its
  denominator. (incidents: results 144, 151, 2026-10-09)
- The planning session never states a push hold's status; a box reads a
  hold from the last message between the boxes. (incidents: 2026-10-13)
- A counter that cannot fail is split into numbers that discriminate, and
  the test asserts the EFFECT. (incidents: 2026-10-13)
- A brief's step line names an instrument only after its author has found
  the writer: one grep for a writer precedes the sentence; a premise about a
  reader is read to the end of the function; a predicate is checked in one
  `sqlite3` line; a quotation is re-found in its source; a census carries its
  window; a bench call names its ROUTE; "the one X" is counted. A read
  request is a brief. (incidents: 210 to 236, 2026-10-17 to 2026-10-20)
- Review results by reading the files, then write the next brief. A worker's
  FINDING becomes a numbered brief only after its cheapest cross-check (did
  it speak; did the head move) is in the report. (incidents: 150,
  2026-10-09)
- Every question put to Ryan is appended to `docs/RYAN-DECISIONS.md` when
  asked (what, the measured cost, the recommendation, what is ready) and
  moved to "Answered" with his words verbatim when he rules (Ryan,
  2026-09-26: "Keep a log of the decisions or choices I need to follow up
  on as I am away right now").
- A brief's operational verb is read against the target box's own files
  before it is written (gx10-2's units are symlinks into `deploy/gx10-2/`,
  whose header forbids `make units-install`); a file's warning about a
  command is read before the command runs. (incidents: task 72 A.2,
  2026-09-23)
- Nothing operational is held for Ryan's word: a restart, a recreate, a
  rebuild, an outage of any service, a config edit on his boxes' gitignored
  env files, a secret moved out of an argv. He has said it five times
  (2026-09-11, 09-15, 09-20 07:16Z, 09-20 19:0xZ: "as I have consistently
  insisted, do not hold anything for my word, downtime is never a concern";
  09-23 07:0xZ: "you should have a standing order that downtime is never a
  concern"; 09-23 15:5xZ, on the body deploy to the Pi: "I shouldn't need to
  be the one to do it and I authorize any and all deploys to the robot";
  09-24 19:3xZ, when the planning session held a Tier B load's outage window
  for his word: "I've stated previously that I do not care about outages").
  What he is asked is a design choice only he can make, and a message to him
  never ends with an offer that needs his yes.
- A body deploy to the Pi is taken by the worker holding the head link, by
  the route every body version has taken: `uv build body --wheel -o
  body/env/wheels`, the wheel copied, `/venvs/apps_venv/bin/pip install
  --force-reinstall --no-deps body-<ver>-py3-none-any.whl`, the daemon's
  two-call way back, `pip show body`, app status, camera 200. `make
  robot-build-wheel` and `make robot-deploy` are RRRobot's, NOT that route.
  (incidents: results 37-40; 2026-09-23/24)
- A brain restart does not wait on his silence (he talks to the robot only
  when directed to test, his word of 2026-09-23); the gate's other clauses
  keep measurements clean, not uptime.
- The 600 s quiet clause is WAIVED by standing word (Ryan, 2026-10-02 01:5xZ:
  "go ahead with any resets without waiting for my confirmation"; Ryan,
  2026-10-03 23:4xZ: "No wait. I've said multiple times nothing needs to
  consider my interactions before a restart."): `COURTESY_SECONDS` is 0 by
  default, the gate prints WAIVED with the elapsed since his last turn AND
  the clock it was measured at, and the direct gate decides. (incidents:
  2026-10-01 to 2026-10-05)
- `make lint`, `make test` and `make test-orders` gate every push. A test
  derives its day from the row it seeds, never `date.today()`; a contract
  test never depends on the box's runtime state; a lint edit in a file that
  writes files is checked by the bytes it writes; a failing seed is replayed
  BY NAME. (incidents: task 105, 2026-09-25; 2026-10-01)
- A lint gate's population is `git ls-files`, never the disk, named on green
  and red alike. (incidents: task 112 C.7.1, 2026-09-27)
- A perception change is not landed until the box holding the replay
  recordings (gx10-1, `~/bench-archive/31`) has run them; a receipt NAMES
  the gates that skipped and why; a test against a per-box committed record
  skips by name elsewhere; a receipt quoted across boxes carries its skip
  set. (incidents: task 113, 2026-09-28; 139, 2026-10-03)
- A failing replay's exit code is the discriminator (1 against the overlay
  guard's 2), not its stderr tail; a receipt keeps the WHOLE log.
  (incidents: task 130, 132, 2026-10-02)
- A stamp a TTL, window or age reads is `now` minus a stated interval, never
  a literal; a date derived from the clock is pinned when its subject is a
  fact about the world (`test_rest_circadian`'s DST year; the robot's zone
  has no transitions after 2026-03-08). (incidents: task 112, 2026-09-27;
  2026-10-01)
- `make test-clock` (30, 180, 400 days) is the instrument for the shape; its
  verdict is the `--check` line (five expected artefacts), never the
  `^FAILED ` count; its attribution is checked against the unshifted run;
  its per-offset files count only after its log says DONE; it runs `-m "not
  replay"`. A flaky GPU replay is never an ARTEFACT. (incidents: task 112
  C.10; task 130, 135, 2026-10-02/03)
- THE RE-RUN RULE: a replay-gate failure may be re-run ALONE once per receipt
  only if the failing assertion is task 113's stderr guard, the child exited
  0, the added line names CUDA, nvjpeg, nvimgcodec or a primary context, and
  the receipt carries the line with the NVRM lines (`journalctl -k`) bounded
  to the child's window; a second failure is red, a SIGSEGV is never re-run,
  every event goes to results 130's flake tally. (incidents: task 130)
- The live perception log is a FILE (`~/.local/state/hexapod/log/
  perception.log`), not journald; a by-day grep is anchored. (incidents:
  task 130, 2026-10-02)
- A `-q --tb=no` log names only FAILURES: whether a gate RUNS a test is read
  from its selector and collected count. The replay cases run in their own
  invocation after the main suite (marker `replay`). (incidents:
  2026-10-01)
- A fixture is stamped in the clock domain the SUBJECT compares against
  (`_sqlite_now(conn)` for a `.sql` migration, `gate_now()` for a shell
  tool's `date`), never fixed by an ARTEFACTS entry; a windowed row is aged
  against its writer's own stamp. A future-dated fixture MASKS a
  clock-domain crossing; a clock plugin is loaded ONCE. (incidents: task
  137, 138, 2026-10-03; 209, 2026-10-18; task 112 C.11)
- A race you cannot summon is not a control: the mechanism is proved
  deterministically. An EQUIVALENT surviving mutant is named and left alive.
  (incidents: task 112 C.9, 2026-09-26)
- A scheduler DOUBLE mirrors the real `add_job` signature; a knob-OFF arm is
  a TEST asserting the difference, never an assumed no-op. (incidents: task
  136 D2, 2026-10-02)
- Every stub of a writer's type builds from the real class; harness code
  lives under tests/, bench/ keeps tables and receipts. A STORE DOUBLE'S
  `append` CARRIES THE PRODUCTION SIGNATURE (`*, writer: str`) or the test
  asserts it equal by `inspect.signature`: a two-positional double let 19
  arms pass while the `tool_call` row was never written once in production
  (0 all-time against 1.6 M gateway rows), the `TypeError` swallowed by the
  instrument's own fail-open `except`. (incidents: task 112 C.13,
  2026-09-27; 256, 2026-10-22)
- Commit and push at will (Ryan, 2026-09-06: his global no-commit rule is
  for professional work and this is a hobby project). Scope: review edits,
  briefs, contracts, rules and plan changes to `main`, one commit per change;
  never force-push; never rewrite `bench/NN/` or the worker's results; touch
  `deploy/` only when a brief or a review says so. These pushes take no
  gate, so every commit touching `personality.md` or a 176+ brief or results
  file runs `python tools/record_check.py` AFTER the commit (it lints the
  tracked tree, so a results file being CREATED is invisible to a pre-`git
  add` run; for an amendment the denominator cannot move and proves nothing),
  and they are held during a receipt by the take-ref read in the push chain
  (240, live 2026-10-23 01:12Z). (incidents: 179, 2026-10-14; 209;
  2026-10-22)

## Repo layout (grows with the plan)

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
