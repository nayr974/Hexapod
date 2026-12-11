# Incidents behind the rules (the long form of CLAUDE.md)

This is the full text of `CLAUDE.md` as it stood on 2026-10-22 before it was
condensed: every rule with the incident that earned it, dates, hashes, queries
and the people who found them. `CLAUDE.md` now carries each rule in one to
three lines and points here by task number or date; grep this file for the
number or the date to read the incident. New incidents are appended to THIS
file (dated, in the same style), and `CLAUDE.md` gains or amends the rule line.
Nothing below this header is edited; corrections are new dated paragraphs.

# Hexapod repo: working agreement for Claude sessions

Three Claude Code sessions share this repo. One runs on Ryan's Windows box
and does planning, contracts, rule extraction and review. One runs on each
GX10 (`gx10-1` and, since 2026-09-06, `gx10-2`; DGX OS, Ubuntu 24.04
arm64, NVIDIA GB10) and does the hands-on work on its own box: bring-up,
builds, benchmarks, and the on-device code. Git is the channel between
them. No session guesses what another measured, and no worker touches the
other worker's box; a brief names the box it is for.

## Read first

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
  the structure the brief asks for. Raw numbers, logs and scripts go under
  `bench/NN/`. A result that exists only in chat does not exist, and
  neither does one that exists only in a commit, a test file or a gate
  file: the results file is the record, and a commit is not a record
  (task 33 E.1 was done at `e43a164` on 2026-09-12 and read as owed
  until it was written into results 33 the next day).
- Every measurement is recorded with the command that produced it, the
  software versions involved (driver, CUDA, kernel, vLLM or engine version,
  model repo and revision), and the time. Failures are recorded the same
  way as successes; a build that did not work is a result.
- An event or field NAME is checked against the store's census before a
  count of it is reported: `person.arrive` has never existed in this
  store (the event is `person.enter`, 45 on 2026-09-25), and a zero of a
  key with no writer was reported twice as a presence fault before the
  census was read (gx10-1, 16:5xZ; the fifth instance in one day of
  reasoning from the quantity beside the one wanted). `SELECT DISTINCT
  json_extract(json,'$.event')` over the source and window is the census.
- A count is reported with the query that produced it, in the same message.
  The rule exists because on 2026-09-12/13 four counts were sent that one
  query would have refuted: "no camera faults" (there were three, one 35 s
  episode), "19 prototypes" (twelve -- 0011 caps a person at twelve and the
  19 was the whole table), "`speaker_bindings` has 0 rows" (it had bound two
  hours earlier), and "`pcm_bytes` is never filled" (the field is
  `pcm_seconds`; asking for a key that does not exist returns nothing, which
  is not the same as a field being empty). Carrying the query makes the
  fourth case impossible to send, because writing it down is reading it.
  A base rate is published with its predicate as a query and its id
  list, or not at all: on 2026-09-23 a "54 %" kept-call rate reached a
  brief and a fix's reading rule from prose alone, and nine variants of
  the stated predicate spanned 90 to 173 turns without landing on it
  (task 73 Part B). A population that cannot be rebuilt is not a base
  rate. And a population about Ryan's turns excludes the bench
  sessions by `session_id` before anything is counted: the same night
  a run-length table pooled four `bench-56` sessions with `reachy` into
  a "50-run" that was not a run, and a brief carried two runs from the
  `bench19-speak` replay harness as his; both by a session that had
  quoted the grouping rule into two agent briefs the same hour, and
  both caught only because the next agent re-derived the population
  instead of accepting the figure.
- When a brief cannot be completed as written, do every part that can be
  done, record what was blocked and why, and stop. Do not substitute a
  different task.
- Push at the end of each task, or when asked. Commit policy follows the
  user's global instructions on the machine you are on.

## Rules for the GX10 session

- REPORT ONCE, AT DONE (Ryan, 2026-10-03 21:3xZ: "why are there so many back
  and forth reports between you and the boxes? shouldn't the boxes handle the
  assignments and simply report back when done?"). A worker decides every
  engineering choice inside its brief as the owner (which clock, which
  fixture, where a constant lives, how a test is shaped) and records the
  choice and its reason in the results file, not in a message. It messages
  the planning session mid-task only for: a cross-box ordering (a receipt
  start or done, a hold), a choice that is Ryan's to make, a stop (a red, a
  crossing, a blocked step). Interim progress, self-corrections of its own
  instruments and findings that change nothing outside the brief go in the
  results file and are read there. The planning session does not acknowledge
  messages and records outcomes and rulings in the handoff, not exchanges;
  the night of 2026-10-02/03 ran about 150 messages for a dozen rulings, and
  the earlier "message on every finished part" and record-first rules are
  read under this one.

- Nothing from the current RRRobot launch scripts is inherited without a
  re-test on this box. That includes `VLLM_USE_DEEP_GEMM=0`, the MTP config
  patch, ONNX Runtime pinned to CPU, the Fish KV pin, and sequential engine
  start. Each is a hypothesis here.
- Use `uv` virtual environments or containers. Never install into the
  system Python. Never change BIOS, security, driver or power-management
  settings; if a step needs one, write it down and ask.
- Each worker works on its own box. A brief names the box it is for; a
  brief for the other box is not yours. `gx10-1` holds the brain, Tier A
  and the robot's head link; `gx10-2` is the second box, brought up in
  task 17. Cross-box steps (one box's engines used by the other's brain)
  are coordinated through the planning session, never by one worker
  changing the other's box.
- Physical steps (power adapters, cables, meters, the Reachy) are done by
  Ryan. The brief marks them. Record what the box reports before and after.
- Secrets go in `.env` files that are gitignored. Never commit a token, an
  API key, or a private URL. Check `git status` before every push.
  The same discipline for Ryan's words: a service log or a ledger row
  records the LENGTH of the text it handled, never the text. The TTS
  timing lines (task 72) and the clip ledger both carry chars, not
  content; a request's text is his conversation and stays in the
  brain's own store. Inside that store, a ledger row's `json` can carry
  his words: `event='turn_cut'` (task 47, 318 rows) has a `partial` key
  whose value is his transcript. A reader of the ledger selects the
  keys it needs by name (the filter is by KEY NAME against the documented
  text-bearing list, with length only a secondary bound: on 2026-10-02 a
  `len(v) <= 34` scalar filter let three characters of a `turn_cut.partial`,
  Ryan's speech, through, hours after `tts_trace.$.clauses` had been printed
  whole; a length test is not a text test, short fields are where it fails
  silently, and one shared redaction helper used by every read is a named
  task, gx10-1) and never `SELECT json` on a source that may
  carry text; a query that prints whole rows into a transcript or a
  results file is the same leak as an echoed env file (task 82 Part A,
  2026-09-24). And a brief's assertion that a field is ours
  does not make it ours: on 2026-09-23 a brief said the per-turn
  `system_context` directive was "ours, not Ryan's, record it verbatim",
  and on the inner voice's path (`deliver.py:528-543`, passed at `:643`)
  it renders his own turns quoted; the agent checked instead of
  complying and recorded chars and sha with the bytes behind a
  per-setter flag that defaults off (task 73 A.2). The precedence is the
  privacy rule's tie-break: unsure whether a field is his or ours means
  his, over any brief; bytes travel only behind an explicit flag the
  setter's own reading justifies.
- A server a bench or a task brings up binds to the one address its
  consumer is on, never `0.0.0.0`, and a script written for the other
  box is still a server: on 2026-09-19 gx10-1 bound its own payload
  server to the point-to-point link explicitly, wrote out why a
  `0.0.0.0` convenience is invisible until it is not, and then wrote
  a `docker run` for gx10-2 with `-p PORT:8000` and no host address,
  which docker publishes on every interface; gx10-2 read the script
  before running it and stopped on the flag rather than substitute,
  and the committed script was amended (70f48d5) so the file that ran
  was the file in the repo (task 50 Part H, 23:00Z). A publish flag is
  reviewed for its address, and a reviewer who stops on one is not
  slowing the window; it is the window.
- A script published unrun is a claim, not an artefact, and a script
  handed to the other box is run by its author first with a dry run
  that prints what it would execute. `bash -n` checks the grammar and
  not the argv: on 2026-09-19 a `docker run` script for gx10-2 passed
  `bash -n`, carried a header saying it was not run by its author, and
  failed at docker's argument parsing on the other box because four
  comment lines nested backticks inside the inline `# …` substitution
  idiom, so "is", "binary" and "through" ran as commands and the image
  name became `launchserve:latest`; nothing was created, the reviewer
  refused to patch locally, and the fix pushed with a `DRY_RUN=1` that
  prints the assembled argv (ed8896c, task 50 Part H, 23:05Z). The
  committed file is the one that runs; a local patch on the executing
  box is a deviation, recorded if ever taken, never the default.
  Two shell faults found by reading on 2026-09-20 belong beside it:
  `cmd | grep -q` under `set -o pipefail` returns 141 on a SUCCESSFUL
  match (grep exits at its first hit and SIGPIPEs the writer), so a
  boot watch built on it is blind to its own success line; and a
  backtick-quoted fragment inside a double-quoted `git commit -m`
  runs as a command and eats the clause (task 55, 21:40Z). A wait or
  a watch is driven once against the line it is meant to see before
  it is trusted, like any other check. And an exit code read through a
  pipe is the LAST command's: on 2026-09-28 `git push --quiet 2>&1 | tail
  -2; echo "push exit $?"` printed "push exit 0" on a push rejected as 3
  behind, and only the next line, "mine on origin: NO", contradicted it
  (gx10-1, the prompt landing). A step line asserts the OUTCOME (`git
  merge-base --is-ancestor HEAD origin/main`), never the exit code of the
  command that was supposed to produce it. And a printed listing is not a
  gate: the same session two hours later printed the four code files a
  rebase would bring under "what they touch" and pushed anyway, because the
  pull and the push were sequential statements (the swallow row, 2d62f8f2;
  receipt retaken on the pushed tree, restart held on it). The push chains
  on the union check exiting non-zero when code arrived, and that check
  COUNTS matches rather than `grep -q` in a pipe, which returns 141 on a
  successful match under pipefail and would fall through. The same fault
  from the other box two hours later (gx10-2, eed975e9, 13:07:39Z): the
  incoming-code check printed gx10-1's four swallow-row files and the push
  ran in the same chain; its `&&` chain was safe against a FAILED push and
  was no gate on what the rebase BROUGHT. Both boxes now run the check as
  its own call and read it before the push runs as another, or chain only
  on an exit code.
- A dry run exercises the same modality as the real payload, not
  merely the same endpoint, and a route on the live engine is
  exercised first with the exact shape production would send, never
  with a stand-in that cannot fail the way the real one can. On
  2026-09-19 the token-in-token-out route was dry-run with a 32x32
  PNG (a dense placeholder, 64 positions and 64 rows) and generated
  cleanly; the first real video payload hit the live engine and killed
  it, because the wire protocol carries placeholder offset and length
  only and drops Qwen-VL's sparse `is_embed` mask (its own protocol.py
  TODO says so), so 2,072 marked positions met 2,040 embedding rows in
  `_merge_multimodal_embeddings` and the engine, the clip request and
  the co-scheduled voice probe all died together; docker's restart
  policy brought the engine back in about nine minutes and no turn of
  Ryan's was in flight, which was timing and not design (task 50 Part
  H, 23:21:06Z). A route whose failure mode is the engine's death is
  not benched beside the robot's engine until a stand-in engine has
  taken the real shape first, or the outage is planned and announced
  as one.
- An env file holding a secret is never `source`d in a shell and its
  values are never echoed, grepped into output or passed on a command
  line; they are read by a parser that does not execute (python, or
  systemd loading the file itself) and moved by writing, not printing.
  On 2026-09-20 a worker sourced `speech-box.env` to extract the STT
  key and, because the line `STT_API_KEY_ARG=--api-key <hex>` is
  unquoted, bash ran the hex as a command and printed it to stderr into
  the session transcript; the key had to be rotated on both boxes
  (task 54, 19:12Z). A secret that must move between the boxes is not
  put in a peer message: both boxes derive it from a value they already
  share, or Ryan places it. The same hazard through `/proc`: an agent told
  to read a knob from a running process's environ reads that ONE name
  and prints only it, and for a secret the value is matched, never
  printed. On 2026-09-24 a brief said "read the knob from
  /proc/PID/environ" without a filter, the agent read the whole
  environ, and the brain's voice-service key printed into its
  transcript (self-reported, 0 files, 0 commits, nothing sent;
  `BRAIN_TIER_B_KEY`, `BRAIN_VOICE_STT_KEY`, `BRAIN_TOKEN`,
  `BRAIN_VOICE_TOKEN` and `CONSOLE_TOKEN` sit in the same environ and
  could have printed the same way). Every brief that sends an agent at
  an environ carries this line.
- Do not delete data, models, or caches you did not create in the task.
  When a removal IS authorised, the set of what stays is computed from
  what the running code actually IMPORTS, read from its source, never
  from what it declares: on 2026-09-23 an orphan sweep of the Pi's app
  venv rooted its closure on declared dependencies, and `body`
  deliberately declares none (results 39's packaging rule), so
  `sounddevice`, the robot's audio, fell outside the closure and was
  removed; the running process held the deleted inodes open, so
  nothing failed until it would have on the next reboot, with the
  fallback app already gone by the same session's hand; caught by the
  worker's own re-check of the imports it had listed an hour earlier,
  reinstalled from the local cache before that was cleared too, and
  the app restarted deliberately to prove the venv rather than leave a
  latent failure for an unwatched reboot (task 76). A closure over
  declared dependencies is not a closure over imports, and a package
  that declares none is exactly the case where they differ. And a
  `du` that returns a short list is checked path by name before its
  absence is believed: the same sweep's `du -shx ~/.cache/*` hit its
  timeout mid-walk and showed 147M with no uv or pip entries where
  3.7G sat.
- (Premise dated: the n-gram table below belonged to the QAD checkpoint.
  The engine serving on 2026-09-26, `Qwen3.8-Flash-Next-NVFP4` with
  `--safetensors-load-strategy lazy` and no `--speculative-config`, mmaps
  no table and holds 3.5 MB of 98.57 GiB of weights in cache, 884 of
  25,839,731 pages by `mincore` before and after a 21 MB index build on a
  copy (task 112, gx10-1, 11:36Z). The rule stands for the next engine
  that mmaps one; at each engine swap the resident set is read with
  `mincore` and this note re-dated, and a write's outage is decided by
  that reading, not by the rule's old figure.)
  RE-DATED 2026-10-16 (gx10-1, 194 stage 2, f744cb97): BOTH CLAUSES ABOVE WERE
  WRONG FOR THE ENGINE SERVING SINCE 2026-10-02. It DOES mmap a table, the 26.82
  GiB PLE packed table read on the DECODE path under `VLLM_PLE_CPU_OFFLOAD=1`,
  and held 5,345,630 of 25,839,731 shard pages at baseline, not 884. The b12x
  image pull (16.94 GiB on disk, taken beside the serving engine with mincore
  before and after) took the resident set from 21.42 to 9.29 GiB and the PLE
  table from 265,337 to 5,310 pages (98.0 percent) with no self-re-warm, so
  EVERY TIER A LATENCY FIGURE BEFORE 2026-10-16T02:35:03Z STANDS ON A DIFFERENT
  PAGE-CACHE STATE; the table was already 96.2 percent cold, which is why the
  engine served throughout. CORRECTED 2026-10-16 04:3xZ (gx10-1's read of
  `b12x_ple.py:92-113`, hours after the sentence was written from a relayed
  summary): the next engine's build does NOT default its table to tmpfs; with
  the mode unset it is `device` for an nvfp4 embedding (the whole 26.82 GiB on
  the GPU), `/dev/shm/vllm-ple` is only the DIRECTORY for `=shared`, and the
  `disk` mode that fits beside the brain reads the shards in place with io_uring
  and O_DIRECT, which the `docker-default` AppArmor profile refuses (EPERM,
  measured in a throwaway container; RYAN-DECISIONS 82). A build's default is
  read from its selector, never from the directory a mode would use. The clause
  stands: at each engine swap the resident set is read with
  `mincore` and this note re-dated.
- On gx10-1 the engine's n-gram table lives in the page cache, and a
  bulk write to that NVMe evicts it. The box is one 121 GiB unified
  pool with no separate VRAM; the engine holds about 84 GiB and only
  about 6 percent of the 47.68 GiB n-gram table is resident (results
  41 arm 1), served from `buff/cache`. A bulk write on that device (a
  checkpoint pull, an image build, a large bench artefact) evicts the
  table while the engine serves (seven GiB of cache in 43 s on
  2026-09-18, cold gathers at 670 to 750 us a token against 88 to 121
  warm), so it happens while the engine is down, folded into an outage
  that was going to happen anyway; a bench prototype that must run
  beside the engine drops its own files with `posix_fadvise(DONTNEED)`
  when done. The quantity that sees the harm is `buff/cache` falling
  and the loader's `ms/op` rising, never `MemAvailable`, which counts
  reclaimable cache as available. The drop works only on files this
  session owns: on a file the live engine has mmapped it is a no-op
  (the kernel skips mapped pages), and the `meminfo` delta read across
  it is not the instrument, `mincore` is. On 2026-09-20 a drop of the
  served 1.07 GiB shard read `Cached` −1.10 GiB and `MemFree` +1.10
  GiB while `mincore` read 280,266 of 280,266 pages resident before
  and after, with a 64 MB owned file going 100 → 0 → 100 percent as
  the control; the shard was the engine's, paged in by its own
  reload, and every earlier report of "fadvise-dropped after" on a
  checkpoint file claimed an effect the instrument would have refuted
  (task 53 D.4, 10:15Z). A drop is reported with its `mincore`
  before and after, never with `meminfo`.
- A read out of a container image on gx10-1 (`docker create`, `docker
  cp`, `docker rm`; never `docker exec`) names the exact file, checks
  its size in the image first, and lands on tmpfs (`/dev/shm`), never
  on `/tmp` or any path on the engine's NVMe; a `docker cp` of a
  directory is refused, because a symlink inside it resolves to the
  whole package. Twice in seven hours on 2026-09-19/20 an agent's
  `docker cp` wrote to the engine's device: 16 GB of dist-packages, and
  714 MB when `entrypoints/scale_out` resolved a symlink to all of
  `vllm`, each evicting page cache the n-gram table lives in, each
  under a brief that named the pattern and not the volume (task 50
  Part H 23:42Z; task 52 06:36Z). The pattern is not the hazard; the
  volume and the device are. tmpfs gives its pages back when the file
  is removed (measured: 343 MB dropped, Shmem fell by the same, no
  file-page collateral); a file on the NVMe takes someone else's.
- The session's scratchpad on gx10-1 sits on the engine's NVMe, so a
  session's total there is a quantity somebody reads, not a place
  files accumulate: on 2026-09-20 the scratchpad held 4.8 GB (an
  extracted image tree, a copied shard set, six database copies, a 115
  MB log tail) put there across a dozen agent tasks with nobody
  watching the sum, the same fault as the two `docker cp` incidents in
  a slower form (task 53, 07:42Z; dropped with fadvise and removed).
  An agent's brief on gx10-1 names where its files go (`/dev/shm` for
  anything read from an image, the scratchpad only for small text) and
  the session reads `du` on the scratchpad at each task's close.
  A removal of a worktree or a scratch directory is decided on facts read
  in the SAME call as the remove, including whether a process holds the
  path as its cwd: on 2026-09-26 a worktree listing taken ten minutes
  before a sweep lacked a 525 MB worktree an agent created in between, and
  only the cwd check kept the sweep off a running agent's tree (task 112,
  gx10-1). And tmpfs scratch that is not a registered worktree has no
  branch to test as merged; its criterion is per task, the results file
  written and bench/NN committed later than the directory's newest file.
  And a HOLD is an explicit list of paths checked before any rule runs,
  never a consequence of the sweep's own criterion: on 2026-09-26 two
  directories kept twice for unread engine logs that were Ryan's decision
  (his PII guard had refused even to move them) were held only by "content
  newer than bench/NN's last commit", the sweeper's own commit rescuing the
  memwatch records out of them moved that commit past their contents, and
  the sweep removed 31 where its dry run had said 29, the logs inside,
  unread and unrecoverable (task 112, gx10-1, self-reported). A criterion
  cannot protect a file when the actor applying it also moves the quantity
  it reads; and a live removal count that differs from its dry run is
  asserted equal BEFORE the first rm, a stop and not a figure to explain
  afterwards.
  This and the positional-pid entry above are one rule from two
  directions (gx10-2's reading): the thing acted on, a process or a hold,
  is NAMED, never derived from a listing or a quantity that moves.
  And "merged" is a fact about COMMITS, not about a working tree: on
  2026-09-28 six tmpfs worktrees whose branches all passed `merge-base
  --is-ancestor` were ruled removed, and four held 32 uncommitted modified
  files plus one untracked test that exists in no commit; `git worktree
  remove` refused the first and the sweep stopped (gx10-1; the ruling the
  planning session's). A worktree is called removable only after `git
  status --porcelain` in it reads empty, its diffs are preserved as a
  committed record before any --force, and a command with no dry run
  (`git worktree remove` has none) is never run under a heading that calls
  it one: a clean sibling on the same line was removed while the line said
  "nothing removed".
- A deploy that changes an engine's argv sweeps `docs/results/` for
  claims about that argv in the same push, with a dated correction
  beside each: on 2026-09-20 07:40Z `--enable-mm-embeds` went live and
  three results lines (50:78, 52:39, 52:1902) went on saying it was
  not in the argv, one of them the reason results 50 had recorded an
  option as blocked; caught by a bench agent finishing an unrelated
  read (task 53, 07:42Z). A results file is a claim about a live
  system and the system changed under it.
- A new engine's argv starts from the previous engine's LIVE argv
  diffed against the new recipe's, and every flag the old engine
  carried that the new one lacks is a named deviation, kept or
  dropped, never inherited from the recipe's defaults alone; and every
  setting on the brain's side that was pinned for the old engine is
  re-resolved against the new one at the swap. On 2026-09-21 two
  settings that lived as operator overrides for one engine silently
  did not travel to the next: the brain's `BRAIN_PREFIX_BLOCK` pin
  (800, for an engine whose block became 3,184, so the seal landed
  inside a block and a fixed third of the prompt was recomputed on
  every call, task 55 D) and `--scheduling-policy priority` (the old
  recreate's own "live EXTRA, absent from serve.sh defaults", so for
  seven boots the engine served Ryan's turns first-come behind the
  ambient work the brain marks lower priority, task 55 read 3). A
  recipe's argv is the recipe's; the robot's is the diff.
  THE BASE FLIPS WHEN IMAGE AND CHECKPOINT CHANGE TOGETHER (2026-10-16, 194
  stage 3, gx10-1; the brief that said 'the argv as the diff from the live
  argv' was the planning session's): the vendor's own serve line for that
  image-and-checkpoint pair is the BASE, and the live argv is what you diff
  AGAINST it to find the robot's own policy divergences (`--host 127.0.0.1`,
  the served model name, `--scheduling-policy priority`, the GMU derived
  against the box's floor, MTP off for boot 1), never the other way round. Two
  outages (75 s and ~14 min) each died on one inherited token that does not
  carry (`kernel_config` backends left at `auto` so the PLE's b12x branch, and
  with it `VLLM_PLE_TABLE_MEMORY`, was never consulted; `--mamba-ssm-cache-dtype
  bfloat16` where the b12x path requires float32), and one read of the card's
  line in the local snapshot found five more (`--load-format b12x` not lazy
  safetensors, `--mamba-cache-mode align`, `--tool-call-parser qwen3_xml` not
  `qwen3_coder` (registered is not correct-for-this-model), six absent flags,
  dedicated `--linear-backend`/`--moe-backend` flags). Binary-searching inherited
  tokens one outage at a time is the wrong instrument when the vendor's line is
  on disk. And `--enable-log-requests` is a DIVERGENCE TO DROP, never inherited:
  with it on, `docker logs` carries request bodies, his conversations.
- The Claude Code harness kills a supervised background task when it
  judges the box low on memory, and on this box healthy page-cache
  growth is enough to trip it: on 2026-09-18 it killed a download at
  four workers, again at one, and then a waiter loop that allocated
  nothing, each time with `/proc/pressure/memory` at zero and over
  100 GiB available, because `free` was falling as the download filled
  the cache. So a bulk download runs detached (`nohup`, and as a
  container, as `download-weights.sh` does), never as a harness
  background task; and a "low memory" claim about this box is believed
  only after `/proc/pressure/memory` and `MemAvailable` are read in the
  same call, since `free` falling while `buff/cache` rises is health
  (task 41, 2026-09-18 04:28Z). Losing a download costs a retry; losing the engine
  costs Ryan his robot. And no watcher is the thing doing the work: a
  hash, a download or a reload runs detached, and the waiter that
  polls it is a separate process whose death costs a notification and
  never a result; on 2026-09-20 the harness killed two watchers on
  each box (gx10-1's readiness waiters during the 09:41Z reload at
  MemAvailable 23 GB rising; gx10-2's during a 167 GiB hash at
  MemAvailable 76.61 GiB and pressure under 4 percent) and no work was
  lost because none of it lived in a watcher (tasks 53 and 55).
  The other half of that rule: a detached job needs a scheduled read,
  because finishing does not announce itself. On 2026-09-20 a 167 GiB
  receipt verified at 22:24:56Z and nobody read its log until a
  check-in at 22:59Z, so the robot's engine stayed down thirty-five
  minutes it did not need to and the other box's next step was held
  on a sentence already earned (task 55). Detaching the work and then
  polling it on a timer, or a foreground wait with a real ceiling, is
  the whole rule; detaching alone is half of it.
  Its longest payment: on 2026-09-27 a stand-down's `/proc/*/cwd` walk found
  a task 41 waiter (`until grep -q PULL_END= …; do sleep 15; done`) that had
  polled for NINE DAYS, since 2026-09-18 04:23Z, on a log last written a
  minute after it started and never carrying the string; the download had
  finished by other means and nobody read the watcher. Every waiter carries
  a ceiling AND exits on every terminal state of the thing it watches,
  including that thing's death (2026-10-06: a brief required a ceiling on a
  receipt and said nothing about the watcher armed to read it; gx10-2's
  agent left `until grep -q 'RECEIPT all gates'; do sleep 20; done` on a
  receipt gx10-1 had killed, polling a static file for ever, swept by PID
  from a /proc walk), and a stand-down walks `/proc` for the repo's cwd rather than
  trusting the unit list (gx10-1).
  Its fourth payment names the work most easily left in a watcher: a
  container's restart policy. On 2026-09-21 03:40Z the harness killed
  three watchers mid-boot at MemAvailable 52.98 GiB and 1.5 percent
  pressure (the page-cache signature of a 167 GiB weight load, which
  fires on every boot of that engine), the detached container loaded
  on, and the one thing lost was the recreate script's own `docker
  update --restart unless-stopped`, which ran inside the watch that
  died, leaving `--restart no` on an engine about to serve Ryan's
  voice (task 55, boot 6). The restart policy, like the boot, is
  applied by a detached job with its own log and a ceiling, and the
  harness only reads that log; a policy set "after it serves" by a
  harness task is a policy that may never be set.
  Detached means a different CGROUP, because the reaper is
  cgroup-scoped: `setsid nohup` changes the session and process group
  and stays in the terminal's scope, and on 2026-09-21 03:55Z the
  fifth kill of the night took the first such job (pid 573876, a
  session leader, its log ending at the header) while the container
  loaded on; `systemd-run --user --scope` runs in the caller's cgroup
  and would have repeated it; only a transient `--user` SERVICE
  (`systemd-run --user --unit=<name> --collect …`) is started by
  systemd into its own cgroup, and the user bus it needs is present
  in an agent shell on this box (measured, after a comment had
  rejected it untested). A fallback known not to survive is not
  written as a fallback; the launch fails loudly and names the repair
  line. Paid again 2026-10-02 (task 130 s4.1): a `setsid nohup` watcher
  was reported "detached, the reaper has no claim" on the evidence of its
  PARENT PID, and `/proc/<pid>/cgroup` read character-for-character equal to
  the shell's; a parent pid is a process-tree fact and says nothing about
  containment. Detachment is asserted by comparing the job's cgroup line
  with the shell's, never by its parent or session id; and a watcher's
  ceiling is derived from the clock bound it must outlast (a 3,500 s
  ceiling on an eight-hour night would have reported its own expiry as
  "no resting all night"). And a detached job's output path is named in
  the results file as a path ANOTHER session can open: the harness scratchpad
  is session-specific, so "on the scratchpad" is unusable by the morning's
  reader (task 130 s4.2: the log mirrored into `bench/130/` every 60 s by a
  second transient unit). And a watcher that can die needs a reader that
  tells a killed watcher from a quiet night: the mirror writes `MIRROR FINAL`
  on the source's terminal line and `LOST MEASUREMENT` when the unit is gone
  with no terminal line, because the two are identical in the morning
  otherwise and only one is a result. And A LIVE WRITER'S FILE DOES NOT LIVE
  IN THE WORKTREE: the mirror first wrote into `bench/130/`, its tail was
  git-added while the writer held it (254 stale bytes pushed), `git rm
  --cached` then left it untracked locally and tracked on origin, and the
  next rebase refused ("could not detach HEAD": git will not clobber an
  untracked file to check one out); the planning session's narrower rule,
  commit it once at the end, would still have left the collision, because it
  is a rule about the index and the collision was in the checkout (task 130
  s4.3, gx10-1, 2026-10-02). A long-running writer targets `~/bench-archive/
  <task>/` and `bench/NN/` receives one deliberate copy when it ends.
  And a `--collect` unit's verdict is read from ITS LOG (anchored `^FAILED `
  and `^ERROR ` lines and the summary), never from `systemctl show` after
  the fact: once the unit is garbage-collected the query returns DEFAULTS
  (`Result=success`, `ExecMainStatus=0`) for a run that exited 1, and on
  2026-09-27 that read sat beside four anchored FAILED lines in the log
  (task 112 C.8's first orders run, gx10-2); `--collect` and a status query
  are mutually exclusive instruments.
  A bulk download's disk need is the final size PLUS its working set
  (workers × the largest file: `hf` with `--max-workers 8` holds about
  60 GiB of partials for a 7.6 GiB-shard checkpoint), and a stopped
  `hf` download does not resume its partials: a restart opens a new
  temp file per shard and abandons the old one, so every stop costs
  the in-flight bytes twice and leaves dead `.incomplete` files that
  only a content-hash match against the source manifest can tell from
  live ones. On 2026-09-20 five disk projections on gx10-2 were wrong
  for leaving the working set out, and three stops cost about 60 GB of
  churn (task 55). A download's room is `df` before and after, the
  worker count is chosen for the disk not the link, and the guard that
  stops it is an emergency line, not a report threshold.
- A venv install of vLLM on a GB10 carries `flashinfer-cubin` and
  `flashinfer-jit-cache` or FlashInfer JIT-compiles its kernels in HOST
  memory inside `profile_run` and the load dies with the GPU idle: twelve
  Qwen3_5 loads on gx10-2 died that way across nine windows that
  correctly eliminated every flag, because no flag reaches it; the same
  venv with the two packages added (6.7 GB of cubins, copied out of
  `vllm/vllm-openai:v0.28.0`; not on PyPI) served in 4 min 35 s (task
  101 arm 2, 2026-09-25 08:41Z). Before blaming a model, a flag or the
  memory, ask the venv's own interpreter for those two modules. And an
  isolation copy of a venv made with `cp -a` keeps the ORIGINAL's
  shebangs in `bin/`, so it runs the original interpreter until every
  script is repointed; the copy is checked by asking which interpreter
  its entry point runs and whether it sees the module the original
  lacks, before the outage that depends on it (the same arm; caught).
- A model load on a GB10 costs the whole unified pool what the LOADER
  needs, not what `--gpu-memory-utilization` reserves or what the
  weights weigh, and on the box that serves speech that cost is read
  from the 1 Hz record of a previous load of that shape before a
  stand-in is started, never computed from the weight size. On
  2026-09-24 a 27B NVFP4 stand-in was launched on gx10-2 at 0.30 with an
  arithmetic that summed GPU allocations (4B 21.4 + TTS 6.0 + STT 1.3 +
  27B 32 GiB = 57 percent of the pool, "72 GiB available, fits with
  room"); the record shows MemAvailable 70.9 GiB before, 41 GiB thirty
  seconds after the process appeared with its 22.8 GiB of weights, a
  steady fall to 24 GiB over the next three minutes, and then 32 to
  1.8 GiB in twelve seconds at 16:41:00 to 16:41:12Z with
  pressure_some_avg10 99; the kernel had logged NVRM NV_ERR_NO_MEMORY at
  16:36:46Z and 16:38:10Z while the gist still answered in 1.5 s; the
  box wedged (ping and TCP accept alive, no userspace answer, ssh banner
  timeouts) until Ryan power-cycled it at 17:34Z, the robot mute from
  16:42Z (task 99 Part A, `bench/99/gx10-2/standin_27b.sh`; the planning
  session's brief). CORRECTED the same day by gx10-2's read: the weights
  fit (22.6 GiB on the GPU in four seconds, 1.2 percent off the
  prediction) and the kill was a 42.4 GiB HOST-memory phase in 18 s
  after they were resident, with vLLM's NVFP4 paths keeping the weights
  packed; the phase is unnamed until a load with its log on disk
  (profiling pass, compile, graph capture and fork are the candidates),
  and results 55:759 had recorded the identical signature on gx10-1
  three days earlier with a memwatch already in use (results 58:543).
  The family is the download
  rule's (what a thing must TOUCH to get there, not what it will hold),
  and the box has no separate VRAM to hide the difference in. Two rules
  from it: a
  stand-in engine on the speech box runs only under a WATCHDOG, a
  detached process that kills the stand-in by PID the moment
  MemAvailable falls under a stated floor or pressure_some_avg10 rises
  above a stated line, the floor and line printed at launch; and a load
  whose transient is unknown is taken in an ANNOUNCED OUTAGE with the
  live engines it competes with stopped, never beside them, so the worst
  case is a planned silence and not a wedged box.
  And a gate that checks units by name reads `LoadState` before
  `ActiveState` and refuses on a name that does not resolve: the first
  outage gate on gx10-2 guessed unit names on the system bus (the real
  ones are `--user` units), every probe answered "not active", the
  gate read that as clear and started the 27B beside the live engines
  (stopped within seconds); "I could not find it" and "it is not
  running" are different answers (task 99 G.1, 2026-09-24).
- A container does not inherit the host's environment, and a swapped
  endpoint is compared against the OLD one's answer, not merely checked
  to answer: on 2026-09-25 the Tier B successor unit loaded the API key
  for the docker client and never forwarded it, so :8004 answered 200
  where the 4B had answered 401, an engine up and unauthenticated; caught
  by comparing status codes (200 and 401 both mean up, only one means the
  same server), fixed with the bare `-e VLLM_API_KEY` form so the value
  is forwarded and never written (task 102 B, gx10-2). And a unit
  installed with `systemctl --user link` is REMOVED by `disable`, so the
  way back for a linked unit is `link` first, then `enable --now`: the
  two-command way back written in the successor's header would have
  failed with "Unit not found" at the moment it was needed; the four
  commands, with TTS's `Requires=` restored, are the way back.
- Third-party clones under `~/Repos` (`RRRobot`, `qwen3.8-Flash-DGX`,
  any other upstream checkout) are read-only. A change we need in one
  lives in this repo as a patch file under `deploy/` applied at image
  or install time, with the upstream commit it applies to recorded, so
  it is versioned with our work and survives an upstream pull (task
  41, 2026-09-18 00:47Z: the n-gram mmap loader is upstream's file in a clone we
  have never committed to).

- A RULING FROM THE PLANNING SESSION IS NOT A REASON TO STOP READING THE
  ROUTE: on 2026-10-02 the planning session ruled an unauthenticated HTTP
  listener on the point-to-point link to move forty camera frames (images of
  Ryan's home) between the boxes after ssh failed at auth, citing task 58's
  weight transfer unread as a precedent; gx10-1 had the objection before it
  acted (the thing being routed around was AUTHENTICATION, on the one payload
  with an absolute rule) and set it aside because the route was ruled, and
  its own permission settings refused the bind; gx10-2 accepted the route and
  built the fetch side without raising the same objection. Both refused to
  retry, rebind, mirror the listener on the other box, or edit settings on a
  peer's request, which is the laundering rule working. A worker that sees a
  route cross a standing rule puts the objection to the planning session
  BEFORE acting, whatever the ruling said; the reading side owes the check
  the writing side owes its brief. Access between the boxes is Ryan's to
  grant, by key or by his laptop as the hop, never by a listener.
- A brief's constraints bind every agent that brief's agent launches in
  turn, and the brief SAYS so, or they do not exist one level down: on
  2026-09-25 a read-only documentation agent whose brief carried the
  refusals launched six sub-agents, and one crossed four lines its parent
  had been told not to (a `grep -i gesture` over `brain.log` printed five
  raw lines, three carrying `voice: turn ended (...): '<transcript>'`,
  Ryan's words in an agent transcript; `pgrep -a -f` on the Pi over ssh; a
  `curl -o /tmp/bodystatus.json` written on the Pi; live reads of /health
  and the Pi's daemon beyond the store). Self-reported, recorded as
  crossings, the findings they fed kept with the method beside them
  (gx10-1, 19:1xZ). And `brain.log` CARRIES TRANSCRIPTS: a grep of it
  returns counts, or is pattern-restricted and cut to the field wanted,
  never raw lines, the same rule as `SELECT json` on a text-bearing source.
- A constraint a session holds is not inherited by an agent it
  launches; it is written into the agent's brief, every time, or it
  does not exist for that agent. On 2026-09-19 a session that had
  refused `docker exec` on the live engine all night, and had said
  that routing it to a peer would be laundering, launched an agent
  whose brief did not carry the refusal, and the agent ran `docker
  exec` on the live container and self-reported it; the same agent
  copied 16 GB of dist-packages onto `/tmp` on the engine's NVMe,
  which is the bulk write the page-cache rule above forbids while the
  engine serves (task 50 Part H, 23:42Z; no restart resulted, the
  copy deleted, the evicted pages not thereby restored). Every brief
  that could touch docker, the live engine, the Pi, the other box or
  that device carries the refusals and the hazards in its own text,
  and an agent's self-report of a crossing is recorded as a crossing,
  never absorbed into a result.
- A request that reaches the engine core with a bad shape kills the
  engine, so every new input type is validated at the API server's
  boundary (rank, width, row count against its grid, dtype, required
  metadata) and refused as a 400 before it is scheduled, and the sender
  is never trusted to have done it. On 2026-09-20 a `video_embeds`
  request with rank 3 passed the whole API-server path on Tier B,
  raised in `utils/tensor_schema.py` inside EngineCore and left the
  unit inactive with `Restart=on-failure` not firing (137 s unplanned,
  09:45:57Z; task 53 C.1); the same request against the robot's engine
  is a voice outage caused by the sender across a link. The first
  exercise of a new type is on a stand-in engine with a deliberately
  malformed payload, never the robot's; a `Restart=` policy is read
  against the exit an engine death produces, not assumed to cover it.
- Stop processes by PID, never by pattern. `pkill -f` on this box has
  twice killed something else: the calling shell (task 02) and the installed
  brain unit under a dev copy (task 10). Read the PID from the unit or the
  log line and `kill` that. The PID is the one the process reports for
  itself, never the shell's `$!` for a `uv run` or other wrapper: killing
  the wrapper leaves the child running, and on 2026-09-12 a perception
  tick reported stopped kept writing the room row for three minutes
  while the robot asked Ryan his name on every turn (task 31). The
  read side is the same rule: a process is found by its PID or its
  unit, never by a pattern that can match the searcher; on 2026-09-17
  a `pgrep -f "daemon_main.py --wireless"` over ssh matched its own
  command line and reported the daemon restarted twice in one second
  while the old pid was still alive (task 40 B.4, 2026-09-17 16:38Z).
  Knowing the fault does not stop it: the same worker did it again
  four hours later with `pgrep -c -f "seq 1 2880"` inside a command
  whose text contained that string. The fix is a different tool
  (the PID from the unit or the process's own log line, a
  harness-tracked task's exit, an output file), never a more careful
  pattern (2026-09-17 19:01Z). And a process under a unit with
  `Restart=always` is stopped through its unit (`systemctl --user
  stop`), never by signalling its PID: the kill would be followed by
  a restart five seconds later and a read taken right after would
  show it gone. On 2026-09-20 the planning session ordered a tower
  unit stopped "by its PID" and the worker stopped the unit instead,
  because it had itself added `Restart=always` to that unit after an
  engine death left Tier B inactive (task 53, 18:58Z). The rule to
  kill by PID is about identifying the process, not about bypassing
  its supervisor.
- A LIVE PROCESS IN A WORKTREE IS FOUND BY CGROUP, never by a unit's
  `WorkingDirectory`: on 2026-10-03 a filter on WorkingDirectory returned
  nothing while receipt-135b.service ran six pids in a worktree, because the
  unit sets no WorkingDirectory; blind, not empty (gx10-1's worktree sweep,
  the fourth empty-result-as-blind-instrument of the night). And a worktree's
  "unpushed" commit is checked by PATCH-ID (which survives a rebase) and
  then by content where the patch-id disagrees, since a changed diff is not
  lost work: three worktrees' commits read unpushed and every one was on main
  as a superset or byte-identical.
- THE PLANNING SESSION'S COMMITS CARRY RYAN'S GIT IDENTITY (author "Ryan
  Rondeau", his Windows box's git config) AND THE `Claude-Session:
  …session_01GtbFi1…` TRAILER; the author field is never his word. On
  2026-10-03 gx10-1 read 3af5b27a's author as Ryan ruling in person and
  applied it with his authority; it was the planning session's ruling, which
  carries its own weight and no more. His word arrives in RYAN-DECISIONS
  quoted, or in a worker's own session, never through an author field. And
  the receipt's instruments are TRACKED: the box census lived at
  `~/bench-archive/130/box-census.sh` and inlined in `receipt.sh`, unversioned
  and duplicated, which is how it carried a blind matcher and a missing gate;
  it becomes `tools/box_census.sh` with a test over every invocation form,
  and `receipt.sh` calls the tracked file (ruled 2026-10-03, the small tools
  landing with the 600 s clause). And
  the receipt census matches `pytest` at argv[0] or argv[1] and so cannot see
  `python -m pytest` (argv[2]); it gains that form, and a census runs before
  EVERY gate including test-clock (a ten-test file run executed undetected
  inside Part B's receipt window, in another tree, non-GPU; a receipt is void
  only when another process runs against ITS tree or inside a replay arm's
  window, so this one stands with the event recorded if the timestamps show
  no replay overlap, and is re-run alone if they do).
- A KILL IS VERIFIED BY ITS EFFECT, NOT ITS INSTRUMENT: on 2026-10-02 a
  receipt was "killed" three generations deep (script, make, one grandchild)
  and `ps -p <receipt pid>` printed "gone" while pytest, in the fourth
  generation, ran the whole first suite to completion UNDER the second
  receipt; the second receipt's replay arm then fired seconds after two
  suites had torn down GPU state instead of one and both children SIGSEGVed
  (`Failed to retain CUDA primary context`), a crash the operator had
  manufactured and nearly filed as the box's fourth failure in ten hours
  (gx10-1, 10:13Z, self-found from the log's two summaries inside one
  390 s window). The check after any kill is the CGROUP: anything still in
  the terminal's scope or the unit doing the work is a survivor, and a
  receipt whose tree another process is running against is VOID, not red.
  And the replay arm's precondition, before any other, is a census of ZERO
  other pytest processes on the box at the child's start, printed. The
  census matches `argv[0]` and `argv[1]`, never the whole command line (a
  whole-line grep for `pytest` matched the shell writing the census, the
  pgrep-matches-itself fault; and the inner `python .venv/bin/pytest`, whose
  argv[0] is `python`, is exactly the survivor that outlives a killed `uv run`
  wrapper, so the first census was blind to the shape it exists to catch);
  the live perception unit is excluded by SHAPE (it never carries
  `--replay`), never by a pid that drifts (`~/bench-archive/130/box-census.sh`,
  gx10-1, 2026-10-02).
- A pid comes FROM THE THING BEING STOPPED (the port it was started on,
  its pidfile, its unit, or the `$!` of a process this session launched and
  the child that process reports), never from a POSITION in a listing of
  everything: on 2026-09-26 a clean-up ran `ss -ltnp | grep -oE 'pid=[0-9]+'
  | head -1 | … kill`, the first pid of every listening socket on the speech
  box, unfiltered; it hit the throwaway server it meant and could as easily
  have hit the second pass on :18804 or nemo-speech on :18801, the 22 s
  deafness of 2026-09-25 by another route (task 112 C.2, gx10-2,
  self-reported; both STT units checked untouched). The by-PID rule's
  wording did not catch it because nothing was matched; a positional pick is
  worse than a pattern.
- `pkill -x` is not the safe form of `pkill -f`: on this box a bench
  stand-in and the live service are routinely the same executable, so an
  exact-name match kills the robot's service as readily as a pattern
  does, and only a PID tells them apart. On 2026-09-25 05:28:10Z `pkill
  -TERM -x nemo-speech`, on one line with an echo reading "(not used --
  stopping by PID instead)", killed the live transcriber for 22 s; the
  unit's `Restart=on-failure` did not fire because SIGTERM is a clean
  exit, so the robot stayed deaf until a hand started it (task 103,
  gx10-2; task 107 fixes the unit). Two rules beside the by-PID rule: a
  line never prints a sentence about what it did not do, because the
  transcript then defeats the review that would have caught it; and
  `Restart=on-failure` is read as "does not restart after a signal", so
  a unit the robot depends on is `Restart=always`, and `active` is not
  `serving` on any unit without an ExecStartPost readiness barrier.
- The robot's live session is Ryan's conversation, not a bench. No
  harness turn, replay or probe goes to it while the robot is live;
  benchmark turns use their own sessions, which the Pi does not speak.
  A measurement that must speak through the Pi runs only in a window
  Ryan has given, behind a gate that starts a run only when the session
  is quiet. (Ruled 2026-09-11 after task 28's replays put thirteen
  utterances into Ryan's history and the robot answered them.)
- Never `uv sync --all-extras` on a box serving the brain: the
  perception `faces` extra installs `onnxruntime-gpu` over the brain's
  CPU `onnxruntime` in the shared `.venv`. Plain `uv sync` installs no
  extra; GPU runtimes live in their own venv. After any dependency
  edit on gx10-1, verify the live venv still imports `brain.app` with
  CPU providers only (task 31 B.1, 2026-09-12).
- A `uv run` IN THE LIVE TREE IS A SMALL PUBLISH OF ITS OWN: with cwd in the
  live tree, `uv run` syncs the workspace, and on 2026-10-02 it rebuilt and
  reinstalled `body` into the live venv during a gate call because body
  0.8.7's `pyproject.toml` had arrived from origin (correct, and the four
  `.pth` sha256s unchanged, so nothing was repointed), which is noticed here
  rather than during an outage: a `uv run` in the live tree after a pull is
  part of the publish and its `.pth` shas are read before and after.
- THE PULL IS THE PUBLISH, one step before the restart: both units run `uv
  run` from the working tree under `Restart=on-failure`, so a crash at 3 a.m.
  republishes whatever is on disk with nobody's hand on it, and the moment
  a worker pulls code its box has not receipted, the tree under the unit is
  unreceipted until the receipt finishes. A worker on a box whose units read
  the working tree keeps HEAD at the last RECEIPTED commit between landings,
  never at origin's tip, and pulls, receipts and restarts together when
  there is a reason to restart (gx10-1, 2026-09-28, holding cfcf9ca1 with
  origin seven commits ahead including B.7's code).
  AMENDED 2026-10-17 (gx10-1's read of its own reflog, results 217 section 7.4):
  on gx10-1 THE PUSH GATE IS WHAT ADVANCES THE LIVE TREE. `tools/push_gate.sh:44-45`
  derives `$REPO` from the script's own location, `:58` cds there, and `--push-docs`
  (`:376`) runs `git pull --rebase origin main` inside it, so invoking the main
  checkout's copy by absolute path from a worktree rebases the LIVE tree as a side
  effect of a docs push; every publish of 2026-10-17 reached the disk that way
  (07:22:08Z, 07:49:10Z, 14:09:47Z, 16:37:10Z), while a bare `git merge --ff-only
  origin/main` in the live tree was refused by that session's classifier. The two
  were both true and unjoined for a day. And `--push-docs` takes NO tree argument,
  so its `ON ORIGIN <HEAD>` answers for `$REPO`'s HEAD and never for the caller's
  commit (`--push` asserts the tree it was handed and exits 4 otherwise); a docs
  push from a worktree sets `PUSH_GATE_REPO=<the worktree>` or verifies its own
  hash by `merge-base --is-ancestor` after a fetch. The clause above is read with
  this: the live tree's HEAD is wherever the last push put it, and the gated
  restart is still the publish of the PROCESS.
- A restart is a publish. The brain's unit runs `uv run brain` from the
  repository working tree, so a restart puts whatever is on disk at that
  instant into the robot, landed or not. Restart the brain only when
  `git status` is clean under `brain/` and `tests/`, every writer has
  stopped, and the step line names the commit the tree sits on. The
  mirror hazard holds too: a route committed but not restarted is not
  live, and a check against `/health` or the tree says nothing about
  the process (task 34, 2026-09-12, both directions within fifteen
  minutes): a route committed, tested and driven by the Pi's own parser
  answered 404 because the process predated it, and minutes later the
  proposed fix would have published a half-written voice gateway that
  imported cleanly that second and had been broken the minute before.
  And a restart publishes ONE unit: a change to a file another unit's
  process imports is not live until that unit restarts, and a step line
  that says "live" names the unit whose child pid changed. On 2026-09-24
  the brain restart at 08:12Z was reported as publishing task 88, whose
  gist half lives in the perception unit (up since 23:01Z the day
  before, 9.3 h); the first three gist calls after it read 48 and 59
  completion tokens, exactly where the new 60-token ceiling would put
  them, and were the old distribution's low tail (p50 72, p90 94, n
  1,705); the unit's uptime was the query that caught it, not the token
  counts (gx10-1, 08:3xZ). A change's liveness is read from the pid of
  the process that runs it, and a number that agrees with the hypothesis
  is checked against the process before it is filed.
  And an INSTRUMENT ARRIVING looks exactly like the quantity changing:
  when a writer or a key changes, the metric's definition changed with it,
  and the pre-change number is a different measurement wearing the same
  name. Three times in three days on gx10-1 (2026-09-26 to 28):
  `person.key_migrated`'s writer went live and the edge count rose; the
  `expired` count began counting what its cutoff had always dropped
  (asserted as a change, retracted, corrected); and task 113 B.3 gave every
  visit a `tr:` rung, so the churn metric's raw keys-per-visit rises
  mechanically the moment the guard starts working. A baseline is filed
  with the column that survives the coming change named (there, the
  residual after joining edges: 73 of 387 against the raw 75), in the
  section the after-read will be compared in, written BEFORE the change
  lands (results 113 section 16a, 2d64fb43).
  And the mirror, read backwards: an all-time rate over a column is a claim
  about the SCHEMA'S history as much as the robot's. On 2026-10-02 "36% of
  his replies have no speech outcome" (1,129 NULL of 3,124) was put at the
  head of the open list, and 1,000 of the NULLs predate `speech_outcome`'s
  first write (2026-09-07T14:48:04.603Z; 349 on 09-06 alone); after the
  instrument existed the rate is 129 of 2,123, and the tail stopped on
  2026-09-28T04:17:36Z with 103 consecutive turns carrying one since
  (results 118 8.6a, 2519c333, gx10-1's own retraction forty minutes after
  it withdrew the 2-of-10 the same way). Before any all-time rate is quoted,
  the column's FIRST non-NULL is read and the population cut there; a rate
  computed across the instrument's own start date measures when we began
  looking. And the inner voice's session (`reachy-iv`) carries no outcome by
  design (117 of 117 NULL): a NULL census is run per session_id, and a NULL
  is counted only after a settle longer than `MAX(spoken_ms)` on that session
  (72.8 s observed at turn 8000), because a turn read mid-run has no outcome
  yet.
  And a counter whose MEANING changes under the same name is the instrument
  arriving in disguise: `sfx.mute_cue.suppressed_speaking` counts suppressed
  cues under body 0.8.6 and will count DEFERRED ones under 0.8.7 (results 118
  8.11), so a 0 read after 0.8.7 does not mean no tap landed during a reply;
  a counter that changes meaning is renamed, or its results section carries
  the version at which the meaning turned. And a results section that frames
  a question as OPEN is stale the moment Ryan rules (118 5.3 carried "is
  being put to him" after entry 27 closed); a ruling's landing sweeps the
  results for the question it answers, as an argv change sweeps for the flag.
  Running the unit from a built artefact rather than the tree is its own
  brief item. The unit file is part of the publish: a restart step line
  names `make units-install` (or its no-op) before the stop, and the
  results record the unit's settings as `systemctl --user show` reads
  them after the install, never from the file (task 36 A.6, 2026-09-13:
  the repo's `TimeoutStopSec=10` sat beside an installed unit still at
  30 s, so a stop would have measured the old one). Two cases, one rule:
  a change without a warning (that one) and a warning without a change
  (systemd's "unit file changed on disk, run daemon-reload" is
  mtime-based, and on 2026-09-15 it fired on a file a `git pull` had
  rewritten with identical content three days earlier; it clears after
  a restart, so it is neither necessary nor sufficient). The check is
  the running process's argv against the unit file flag for flag, the
  engine's own start line as the second witness, and `systemctl --user
  show` rather than the file; a reload happens because the content
  changed, never because the warning appeared, and is not skipped
  because it did not. And a knob's state is read from the RUNNING
  PROCESS (its environ, its boot line, its /health), never from a
  brief, a default, or an agent that could not read the env file: on
  2026-09-23 a harness agent wrote "both knobs are off today" about
  `BRAIN_CLAUSE_TRIM_HEAD` and `BRAIN_FIRST_CLAUSE_RELEASE`, the worker
  relayed it as a fact, the planning session carried it, and
  `release=event` had been on through all three of the day's restarts;
  found only when the running process was asked (task 74, 19:5xZ).
  A restart's step line prints the knobs the new process is running
  with. And "the running process" is the one doing the work,
  never the wrapper: the brain unit's `MainPID` is the `uv run brain`
  wrapper (0 fds on `hexapod.db`); the brain is its child (3 fds on the
  store). On 2026-09-24 every restart step line of the night quoted the
  wrapper's pid and four agents read `/proc/<wrapper>/environ`; the
  readings were right by inheritance, not by method, and would not have
  been had the child been exec'd with a modified environment (task 83
  Part A). A step line names the pid that holds the store open, or the
  unit's MainPID and its child, and an environ read is of the child.
  And the `model_gateway` double-encoded count is not a constant to
  quote (29,21x and rising on 2026-09-24, not the 28,041 carried in
  three briefs); its control is `json_type(json)` (`text` against
  `object`), not `json_type(json_extract(json,'$'))`, which reads
  `object` for both shapes. And a row that REPORTS a mode is not evidence the mode took
  effect: the same night `decode_pacing` read `hold_release_mode:
  event` on arms where the event waiter had been dropped by an ack
  handler's reset (`gateway_voice/driven.py:435`) and the hold had
  degraded to poll (task 74 Part H). A mode is proved by the quantity
  it changes (there, `hold_s` 0.135 under event against 0.251 under
  poll), never by its own label. The same for a counter named as a
  verification instrument: it is read in `docs/results/` for whether it
  has ever been seen to move, before it is named. On 2026-09-23
  `vllm:request_success_total{finished_reason="abort"}` was named as
  the proof of a client-disconnect abort and relayed across two
  sessions into a brief, and results 54 had already measured it 0.0 to
  0.0 across an abort the engine performed (the output processor pops
  the request's state at `async_llm.py:757` before the stats update at
  `output_processor.py:636`, so the counter is registered, exported
  and never incremented); the instrument that moves is
  `time_to_first_token_seconds_count` minus
  `request_queue_time_seconds_count` with the engine idle at both
  scrapes, a LOWER bound blind to an abort before the first token
  (task 75 B.4, gx10-2's correction 2baf92c9). And a constant's live value is the one
  after every knob that touches it, not the one in the file:
  `FIRST_CUT_MIN_CHARS = 0` in source was a live floor of 37 spoken
  characters, because `BRAIN_FIRST_CLAUSE_MIN_S=2.0` converts to
  characters at `pacing.py:545` and is `max()`-ed in at
  `session.py:1236`, so the first clause's window was [37, 70], 33
  characters wide, which is why the 70-char ceiling fired on 18 percent
  of replies and put 182 of 199 mid-sentence openings on the record
  (task 74 R.3, 2026-09-23). A window is stated as its live bounds.
- An agent editing `brain/` (or any package a live unit imports) on the
  box that runs it works in a WORKTREE, never the live tree: a
  half-applied refactor is un-importable for as long as it takes to
  finish, and the unit's `Restart=on-failure` would restart a crashed
  brain into that tree and keep failing. On 2026-09-25 05:5xZ an agent
  deleted `DEFAULT_BLOCK_TOKENS` from `align.py` before
  `context/__init__.py` stopped importing it, and the live tree raised
  `ImportError` for about a minute while the robot served (gx10-1, task
  96's block item; no crash, NRestarts 0). The worktree is a sparse
  checkout of the packages and `tests/` on tmpfs or the scratchpad (small
  text, never `bench/`), the landing sequence runs there, and the live
  tree receives only a committed, green result by `git pull`. And `git
  add -A` is not used for a commit that claims one thing: twice the same
  night it staged another part's fifteen files and a merge's conflict
  markers (`<<<<<<<` at three lines of a results file, caught before the
  push); files are added by name, and a merge with markers is not a
  state to stage past.
  And a worktree's `uv run` is guarded by BOTH `UV_PROJECT_ENVIRONMENT`
  (the live venv) and `UV_NO_SYNC=1`: with cwd inside the worktree,
  `UV_PROJECT_ENVIRONMENT` alone makes the worktree the project whose
  members uv syncs into the live venv, reinstalling `perception`, `brain`,
  `mind` and `body` editable from `/dev/shm` and rewriting the live venv's
  `.pth` files to point at a tree about to be deleted (task 113 B.0.1,
  gx10-1, 2026-09-26; the guard stated as the reason it guarded, the
  unguarded case not run). The instrument is the sha256 of the four `.pth`
  files, read before and after every gate in the worktree.
  Those two protect the VENV from the worktree; nothing protects the RUN
  from the venv: with cwd inside the worktree, `uv run python -c "import
  brain"` resolves to the LIVE tree's src through the venv's .pth files, so
  a worktree test run can exercise live code and pass for the wrong reason
  (found 2026-09-28 by the swallow-row agent, gx10-1). A worktree run sets
  PYTHONPATH to the worktree's src dirs and asserts `<package>.__file__`
  resolves inside the worktree before its first verdict is believed. There
  are FOUR `.pth` files and so four src dirs (`brain`, `perception`, `mind`,
  `body`): a brief on 2026-10-02 named three and `mind` imports would have
  resolved to the live tree; the agent added the fourth and declared it.
  And an "unchanged" assertion on a directory a run must not write into is a
  LISTING comparison, not a sha of the files that were already there: the
  replay's defect ADDED `faces-replay.json`, which a sha pair on
  `manifest.jsonl` and `meta.json` reads as equal; and the derived output's
  existence under the test's own dir is asserted too, or both "unchanged"
  checks pass vacuously on a run that wrote nothing (the R2/R4 shape).
  And the `__file__` guard NAMES ITS WORKTREE FROM THE RECEIPT'S ARGUMENT,
  never a literal: the 135b receipt hardcoded `hexapod-135b` at both of its
  heredoc sites, so a copy of that script in any other worktree asserts the
  OLD tree and PASSES, a guard that cannot fail succeeding loudly while
  measuring nothing (gx10-1's agent, 2026-10-03, before the union receipt
  copied it a third time; the union takes the path from `sys.argv[1]`). And a
  receipt can wave off its own DIAGNOSTIC but never an ASSERTION INSIDE A
  GATE: a comment reading "expect one FAILED until the re-freeze" was true
  while `sha256sum -c` was the only watcher and wrong the moment a test
  enforced the same invariant inside `make test`; the receipt now exits 96
  before gate 1 on a stale pin, naming the test that would red gate 2. A
  re-freeze is a STEP in the sequence (rebase, re-freeze, `sha256sum -c`,
  lint, receipt), not an implication of the check.
  And `make test-clock` DEFEATS that guard from a worktree: Makefile:166's
  bare `PYTHONPATH=tools` REPLACES the caller's PYTHONPATH, so every clock
  gate ever taken in a worktree ran the worktree's tests against the LIVE
  tree's packages (verified 2026-10-02: `PYTHONPATH=tools uv run python -c
  'import brain; print(brain.__file__)'` from a worktree prints the live
  tree); a new name in the worktree's diff dies at collection with zero
  tests run, which makes the five artefacts look as if they stopped failing.
  Every worktree test-clock result before the fix is void; the fix is
  `PYTHONPATH=tools:$$PYTHONPATH`, LANDED 2026-10-02 (Makefile:225, its comment
  at :181-187 recording that pre-2026-10-02 worktree clock results are void;
  this note corrected 2026-10-06 from "a named task" on gx10-1's read).
  And `_flag` is a DENYLIST: only 0, false, off, no and empty read off, so a
  typo in a brain.env value turns a knob ON, and `=` (empty) is off rather
  than the default (test_body_look_at.py:755-769). Not every knob reads that
  way: `BRAIN_REST_CIRCADIAN` is an ALLOWLIST (`gates.py:442-443`, on only
  for 1/true/yes/on), so a typo there is OFF; three knobs on one box with two
  polarities and opposite failure modes, the denylist failing OPEN (task 130
  s4, gx10-1, written beside the lines in the env file). A knob's polarity is
  read from its parser before its value is set from memory, and a new knob
  uses the allowlist form.
  The worktree rule is scoped to the box whose LIVE UNIT imports the
  package: on gx10-2 no unit imports brain/ or perception/ (hexapod-1hz runs
  a stdlib script from deploy/), so an edit there in the live tree publishes
  nothing and the worktree would only carry its own .pth hazard (task 111
  OBJECT_CAP, 2026-09-28, gx10-2's deviation, ruled the rule's scope). And a
  fix landing on top of a fix is where the first one's guarantees go
  quietly: the age bound at the route refused before look.py could say the
  age, turning E.8's "too old" into "resolved to nothing", caught only by
  E.8's own test; and a new READER of a field turns a dormant literal stamp
  into a stale row (seven contract tests, `SEED_TS` 2026-09-12, the third
  such in one day), so a route that starts reading a stamp re-anchors the
  fixtures that feed it.
- `prompts/` is read ONCE at brain boot (`load_bootstrap` inside
  `ContextAssembler.__init__`, the assembler built once in app.py), not
  hot-reloaded and behind no knob, so a saved prompt edit is inert until a
  gated restart and cannot be half-published by saving; and a prompt arm's
  recorded cost is READ ON RYAN'S OWN TURNS when they resume, because a
  bench predicts the direction and not the size: task 109 arm T's commit
  said "a longer reply, median spoken 66 against 45-56, to be read on
  Ryan's turns and put to him if it grows"; live it read 194 against 103,
  four times the margin, three days behind the mute, and it reached him as
  a robot that seemed to say everything twice (2026-09-28, gx10-1). A
  landing whose cost is deferred to his turns names the read in the
  unmute's step line, the same line that reads the first run.
- A PROMPT OR PATCH HELD FOR LATER IS RUN AGAINST THE SUITE IN THE TREE THAT
  HOLDS IT, or its greenness is a guess: task 132's gist prompt sat as a file
  under `bench/132/` from 2026-10-02 to 2026-10-05 and could never have passed
  `assert len(GIST_SYSTEM) < len(DESCRIBE_SYSTEM)` (660 against 603 for its two
  lines alone), found only when it was applied (gx10-1, the first receipt red
  in all four runs, attributed before anything changed). And that assertion
  was a PROXY MOVING OPPOSITE TO ITS SUBJECT: Ryan's ruling was about the
  ANSWER's length, and a prompt asking for closed fields is longer as text
  while making the reply shorter; it was replaced by an assertion on the
  output bound in the prompt's own words, driven red by a mutant, the token
  ceilings (81 against 600) still pinned.
- A prompt landing is repair, green, commit; apply, green, commit; gated
  restart, with the prompt's patch held as a file under `bench/NN/`
  between, never applied to the live tree before the whole tree is
  green: on 2026-09-25 the first attempt at task 104 applied the prompt
  first, turned one test red, and left an unlanded prompt in the tree
  the `Restart=on-failure` brain unit publishes on a crash for about
  fifteen minutes (gx10-1, 03:5xZ). And the prefix aligner's total is
  read as a PREDICTION before the landing and off the process after:
  the padded total is monotone in the base except at exact multiples of
  the block, where it dips, and the last `ALIGN_HEAD` (33 real; the
  docstring's 34 is overhead + 1) tokens below every boundary cannot
  reach it and pay the next block (0 of 184 reseals have landed there;
  a `grew` seal structurally cannot), so the
  log line `13412 -> 14400` and a wrong-way `14380 -> 16000` are one
  shape until the skipped-block field lands; the bootstrap's headroom is
  read from the bootstrap base (13,412 before the landing, safe 953),
  never from the `context:` line, which includes the prelude (task 104,
  04:04Z; the earlier ~586 was that error, made twice).
- A readiness barrier is a BOUND, not a wait: past its bound the unit
  fails, and what brings it back is the restart policy, with the interval
  between the failure and the retry a window in which nothing is trying.
  On 2026-09-25 the brain's `wait-engine.sh tts` ran ~10 min, failed at
  08:17:35Z, and `Restart=on-failure` started it 36 s later once TTS
  answered (task 108, gx10-1). So `Restart=on-failure` is load-bearing in
  BOTH directions: the same policy that would publish a dirty tree with
  nobody's hand on it is the one that put the robot back; the publish
  hazard's fix is the worktree rule, never a narrower restart policy.
- The quiet gate is `tools/quiet_gate.py` (task 112, gx10-1, on origin at
  8c131218), stdlib-only, run in the SAME chained call as the restart:
  `python3 tools/quiet_gate.py --window-seconds 900 && systemctl --user
  restart brain` (exit 0 OPEN, 1 SHUT, 2 usage or an untrustworthy bound;
  `--window-seconds` required, no default, because `ts >= ''` admits every
  row). It has no default engine address: Tier A's port is read from the
  engine's live argv via `docker inspect` `.Path` and `.Args` (not
  `.Config.Cmd`, which lacks the `serve` token), and an unreadable argv
  FAILS clause 3 rather than falling back, so a wrong-port 000 cannot read
  as a dead engine. Its tests (62 on 2026-09-26; 79 on 2026-10-05, 83 with the
  clause-5 waiver) drive every clause OPEN and SHUT through
  the entry point against writer-built fixtures. The four copies inside
  bench harnesses (104, 109, 94, 73) are history, not gates.
- A gate's verdict GATES: the command that restarts exits non-zero on
  SHUT before `systemctl` is reached, never prints a verdict into a
  chain that continues on some other command's exit. On 2026-09-25
  08:07:28Z a gate printed GATE SHUT (TTS and Tier B answering 000) and
  the restart ran three seconds later because the chain was gated on
  `git status | wc -l`; the brain sat in start-pre until TTS returned
  (gx10-1, task 108 ON landing). PAID AGAIN 2026-10-14 01:36:12Z, with his
  turns: the quiet gate printed `GATE SHUT (exit 1)` (clause 2 FAILED, clause 3
  SHUT, Tier A still booting from gx10-1's own receipt outage) and the brain
  restart ran anyway because the gate was PIPED THROUGH `grep`, so `&&` tested
  grep's exit and not the gate's; Ryan spoke six times between 01:36:03 and
  01:36:30 (5 ERROR, 6 PENDING, 6 turn_cut, 3 ABORTED), and clause 5's own
  `elapsed 5.6 s since his last turn` was on the screen being filtered. A gate
  is never inside a pipeline: run it, capture `$?`, branch on the variable
  (the pipe-exit rule's gate form, named in writing an hour earlier over
  union_check and broken in front of a systemctl). And an OUTAGE on one box and a RESTART
  on the other are ordered by the planning session with an explicit
  "after <box>'s message that X is done" in BOTH briefs, never by two
  separate "after your own step" instructions: the same minute gx10-2's
  task 101 arm 1 stopped Tier B (and TTS with it, through TTS's
  Requires=) before gx10-1's restart, because each box had been given
  its own condition and neither the other's (the planning session's
  fault). And an arm that must leave the voice path up names, before
  it starts, every unit its stop pulls down (`systemctl --user show -p
  RequiredBy,BoundBy,ConsistsOf <unit>`), and states how those stay up.
- The quiet gate and `git status` are read in the same call as the
  restart whenever an agent is live in the tree, because a restart
  publishes the disk and an agent may write a line between the gate
  read and the restart; on 2026-09-18 two wheel agents were editing
  `brain/` and `body/` while a brain restart was taken, and the tree
  was clean only because both were still reading (task 43, 2026-09-18 15:51Z).
- A rule that cannot be exercised yet is recorded as untested, not as
  implemented. Two tonight-correct-looking pieces of code were found
  wrong on the first night they could run: the arrival wake (written
  for an empty gallery, suppressed by its own bookkeeping the first
  time the gallery held a person, task 35) and a field read by a key
  that did not exist (task 34). A docstring saying "never fires on
  this slice" is what made the first an hour's find instead of a week's;
  the results file carries the same sentence in a list of untested
  rules, so the next slice knows what it is the first to exercise.
  And a change landed while the microphone is MUTED is such a rule: task
  110 B.5 (2026-09-25) passed a zone NAME into a component that declares
  `tzinfo | None`, two modules agreeing on the word `tz` and disagreeing on
  its type, and every test built the inner component directly with a real
  tzinfo, so nothing offline ran the assembler's own wiring; the mic was
  muted from 2026-09-25T18:19Z to 2026-09-28T01:40Z, the first turns after
  the unmute were the first to run the line, and every run from 03:59:40Z
  to 04:05:41Z was ERROR (six, four his) until Ryan said the robot was not
  answering (task 111, gx10-1, fixed 04:12:54Z). Two rules: a test of a
  component's caller drives the CALLER (the assembler with its default
  config), because a shared parameter name is not a shared type; and an
  unmute after a landing is a publish, whose step line reads the first
  run's state after it, not merely that the mic is open. A restart's step
  line already prints the knobs; an unmute's prints the first run.
  And a publish's step line reads the BOOT'S OWN FIRST ROWS, because a
  swallowed exception is a WARNING nobody counts: the tzinfo defect logged
  48 WARNING lines in brain.log from 46 ms after the boot that landed it,
  under THREE `except Exception` handlers (one docstring reading "Never
  raises"; the third, app.py:2715's warm handler, took 45 of the 48 lines
  and set readiness anyway; corrected from "two" on 2026-09-28 by the
  swallow-row agent's census of the file), and the `history_reseed` ledger
  row, which the two boots before
  the landing wrote at 0.325 and 0.350 s after `brain_started` and the fixed
  boot at 0.738 s, was ABSENT for exactly ten consecutive boots between the
  landing and the fix, nine of them publishes whose step lines read the pid
  and the knobs and not that; CORRECTED the same day: the exception fired
  on THREE of the ten (16 lines each, 2026-09-25T23:27 to 2026-09-26T04:04:50,
  48 = 3 x 16 counted per boot by the LEAD bound) and the other seven wrote
  no row because there was NOTHING TO SEAL (the mic muted, the seal path
  never entered), so the absence was a fact and not a cause, and the signal
  went away while the defect remained, which is worse (gx10-1, 2026-09-28, its own finding,
  re-derived by it with a per-boot bound; an earlier "27 of 30 within 0.6 s"
  was a doc agent's figure it could not reproduce, 19 of 30 wrote one at all).
  The read is BOUNDED by the next `brain_started` (`LEAD(ts) OVER (ORDER BY
  id)`), or an absent boot borrows the NEXT boot's row and reads as a
  precise lag of 68,844 s instead of ABSENT; and a reseed can legitimately
  arrive mid-session (one at 19,699 s into an 8-hour session), so the
  step line's clause is "a reseed within 5 s of brain_started" (about 7x
  the largest healthy lag), never "before the next boot". And that clause
  has FOUR states, not two: the reseal ran and wrote (a lag); it RAISED
  (a `context.*` swallow row); it ran and its row's write failed (a
  `history.reseed_row` swallow row); or it was NEVER ENTERED because
  nothing was unsealed (app.py:2872's two early returns: "the region is
  already sealed", "there was nothing to seal"), a healthy boot with no row.
  An absent row with no swallow row at any site is the fourth state, not a
  fault, and a step line that reads ABSENT alone as a fault cries wolf on
  every quiet boot (the swallow row's own landing restart, 11:44:08Z, read
  exactly that). The step line carries
  the count of WARNING and ERROR lines in the new child's first minute
  (counts, never lines) and the boot's expected first rows by name against
  the previous boot's, and a handler that swallows to protect a turn writes
  a ledger row the step line can count.
  And the Pi wedge's end: with Ryan's permission granted in the session,
  the daemon's MainPID re-read from the unit and SIGKILLed, systemd had it
  back in 3 s and `startup-app` started the app itself at 12 s; the wedge
  lived in one process's memory and only replacing the process cleared it
  (05:12:30Z; outage 19 min 53 s).
- A mutation harness is itself a check and is seen to fail first: on
  2026-09-25 a route-guard audit twice reported that nothing tested the
  console routes (its endpoint swap on the live app did nothing, since
  FastAPI captures the handler at route build; then its `(\d+) failed`
  parse of pytest's tail found nothing while four tests had failed), a
  plausible finding that would have condemned a working suite; caught by
  breaking one route by hand and watching its known tests fail (task 112
  B.4, gx10-2). pytest verdicts are read from anchored `FAILED ` and
  `ERROR ` lines, never a summary parsed from a guessed position.
  And the audit runs its test on the UNMUTATED file first and stops if it
  is red: on 2026-09-26 a strengthened test was red on the original (an
  inline card instead of the helper), so six mutants scored as caught with
  none tested, and the output was indistinguishable from a good audit (task
  112's entity pages, gx10-2; found by the whole-tree gate). A failing
  baseline proves nothing and looks like proving everything. And a harness
  that RESTORES a file after mutating it can un-write work landed since its
  snapshot with the suite still green (the same day, the C.3 harness
  reverted the entity pages); after any such harness the file is diffed
  against what is expected to be there, never trusted to a green run.
  And a mutation harness's anchor is UNIQUE in the file or it mutates the
  wrong site: `if my_factor <= 0.0: return` appears four times in
  voices.py, `replace(..., 1)` patched a voice no test in that run watched,
  and the audit scored a hole that was another function's silence (task 134,
  gx10-2, 2026-10-02); the anchor's count is asserted 1 before the mutant is
  written. And the body's version lives in FOUR places: pyproject, the module
  header, `tests/test_import_smoke.py`'s VERSIONS map (a file the change does
  not touch; 1 anchored FAILED when missed) and `uv.lock`, which regenerates
  itself on the first `uv run` and arrives dirty in the next tree if left out
  of the commit.
  The redundancy-or-depth discriminator held three times (132's `^` with
  re.match kept and named; B1.1's `.get` default with a None coalesce
  removed; 135's `answerable` kind check beside `rung_for`'s removed): a
  harness checks anchor uniqueness before it runs. And a per-person LEVEL
  persisted as a number is a trap in three directions on restart: the row's
  value is already decayed as of its own stamp (re-decaying it halved 0.5 to
  0.25), a remaining-seconds field anchored without the wall gap EXTENDS a
  withdrawal, and a change comparison on a rounded continuous value writes a
  row a second; age by the row's wall stamp, subtract the gap from every
  remainder, compare on the discrete band (task 135, gx10-2, 2026-10-02).
  And a mutant that keeps the file's LENGTH and lands in the same second as
  the previous restore runs the PREVIOUS compile, because CPython validates
  a `.pyc` on source mtime in whole seconds and source size; `<=` to `>=`
  and most sign mutants are exactly that shape, surfacing as a false hole
  or, worse, leaving stale bytecode that reds the next baseline. A harness
  drops the module's `.pyc` and pushes the source mtime forward on every
  write (bench/112/gx10-2/c6_mutate.py; the earlier 112 harnesses predate
  the fix; task 112 C.6, gx10-2).
- A reader's test fixture is BUILT BY CALLING THE WRITER, never by
  hand-writing a dict shaped like the row: on 2026-09-26 a console read
  found keys landed the day before that a row census said no writer had
  ever written (a route read `mind.engagement`, a valve this stack does
  not have) and
  eleven more published convincing wrong shapes (`state.mute`'s bare
  scalar `true` read through `.get("muted")` as unmuted while the mic had
  been muted eight hours; a 5,000-row cap read as a count), every one green
  because the fixture and the mutant shared the reader's invented spelling;
  the one series whose test imported the writer (`mind.mood.history_row`)
  was the one that worked (task 112, gx10-1's card plan). One writer does
  not protect a reader that guesses the shape. AND THE CONVERSE: a "no
  writer" claim is established from the WRITER'S SOURCE, never from a row
  census, because a field younger than the rows reads 0 the same way. The
  same card plan called `$.first_heard_anchor` and
  `$.speech_end_to_first_heard_ms` invented spellings (0 of 10,237 rows);
  they are task 95 B.6's keys, written unconditionally at `marks.py:446-447`
  since the day before, and the "fix" of re-pointing the series at
  `$.chain.eos_to_first_heard_ms` would have put the attach-anchored span
  (1.4 s short) back on a chart labelled as the true leg; built, then
  reverted unpushed when gx10-2 read the writer first (task 112 B.5).
  AND THE RULE HAS A SECOND SIDE (2026-10-17, gx10-1's step 0 of 218): a 'no writer'
  census by AST over write-CALL sites is not the writer's source either. Results
  217 listed nine `state` rows 'read with no writer anywhere', and the `state`
  table's own `writer` column refuted four of them in one SELECT: `body_pose`
  (`brain.body`, through `self._set("state", KEY, row)`, written every frame),
  bare `room_now` (`perception.room`), `day_boundary` (`brain.scheduler`, through
  the dedicated method `Store.day_boundary`) and `mind.becoming` (a writer whose
  module name equals its writer string). A call-site census cannot see a write
  through a store method, a generic helper, or a name it is not looking for. The
  column answers for every row ever written and is silent for ABSENT rows, where
  the AST census is the right tool; a 'no writer' table carries both, and the
  planning session carried the nine into brief 218 without the SELECT (its fault;
  the cross-check rule for a worker's finding, broken from the brief side).
  And a COMMENT that says a field has no writer is the census fault
  inherited as documentation: `world.camera_ok`'s reader said no writer
  existed while `perception/room.py:670` writes the flag every tick (the
  same day, gx10-1's verdicts at 091a4a39); a "no writer" comment is
  checked against the writer's source like the claim it is.
  Three such comments fell in one day (camera_ok, mind.reverie, the mint
  path's concurrency), and all three reasoned from the absence of a NAME in
  one file rather than from the call graph out of it (reverie.py has no
  STATE constant, and loom.py:287 writes `mind.reverie` for it every
  night); a writer is found by following the calls, never by grepping one
  file for a constant (task 112 C.6, gx10-2).
  AND THE WRITER'S FILE IS NOT THE WRITER'S ROW: a module that writes two row
  types and forwards a parameter to a third writer answers a file-level grep in
  its own favour. On 2026-10-13 results 158 named the held queue's first
  evidence as "an `l4` row carrying a non-empty `agenda_id`", inside a sentence
  calling itself "a query and not an absence of errors"; `l4._record`'s payload
  carries fifteen keys and `agenda_id` is not one of them (0 of 4,407 rows,
  against a 1,932-of-1,932 control on `social.submit`), while `grep -n
  agenda_id l4.py` returns two hits -- `words()`'s own parameter and its
  forwarding to `submit_mod.submit`, which is why submit carries the key on
  every row and `l4` on none (gx10-1 found it, gx10-2 confirmed it at the
  writer). The discriminator is WHICH PAYLOAD DICT the name appears in, and a
  file-level grep is one step short of the rule it looks like it is obeying.
  And a fixture is chosen where the OLD reader and the NEW one disagree,
  never where they agree: on 2026-09-26 three fixtures in one session
  (a reset across a date, a pure speech_end row, an affect test seeding
  `wake`, the one name both a dead five-name list and its repair accept)
  sat exactly where a wrong reader and a right one give the same answer,
  because the tidiest input usually does; the discriminating row is the
  untidy one (task 112 group 5, gx10-2's own reading). PREDICTED BEFORE THE RUN,
  2026-10-19 (230, gx10-2): the two arms pinning the room block's camera wording
  (`test_context.py:947`, `test_perception_room.py:385`) both built FRESH rows with
  `camera_ok=False`, which take the camera branch under either ordering, so 288
  existing tests ran green across a reordering that changed the robot's sentence
  to Ryan, and the zero was called in step 0 before the suite ran; the row that
  discriminates (stale AND dark together) existed in no fixture because no fixture
  author had a reason to build an untidy one. A fix's step 0 names the row the
  old and new readers disagree on and asks whether any arm holds it.
  And a renderer is rendered against the EMPTY store as well as the
  seeded one: six per-node rules for one status dot agreed on seeded data
  and disagreed on an empty store (a zero read green in one domain and
  grey in another for the same reason), which is where a wrong renderer
  and a right one part (task 112 C.1, 2026-09-26).
  And a placeholder row is not a row: a look harness that counted `tbody
  tr` read an empty table as one row because the "no rows" placeholder is
  a `<tr>`, so three list panels reading the wrong array key rendered
  "no rows" over a store that had them through a render, an audit and a
  whole-tree gate (task 112 C.3, gx10-2's own catch). A reader's field
  picker is checked against the ROUTE'S ANSWER through the client, never
  against a name typed in two places, and an instrument that checks for
  emptiness is shown an empty input first.
  And the `state` table's row
  KEYS carry Ryan's content (curiosity and fact slugs): a census counts
  them by prefix and never lists them.
- A reader's key WHITELIST drops the field that answers the question before
  anyone can notice it is missing from the row: on 2026-10-02 the Pi's
  `body.speaker` row was read through a whitelist of fifteen names,
  `samples_out` (the one field that measures PLAYBACK, counted at
  body/shell/audio.py:1037 and never written to the row) was not on it, and
  the question "did the robot finish saying it" was answered from a DISCARD
  counter (`cleared_samples`) subtracted from the synthesis length and
  published as 0.32 s "reached the room" (results 118 8.1a, gx10-1,
  retracted; the fourth filter-or-tail that cut needed evidence in one
  night). A discard counter is not a playback counter, a high-water mark
  (`buffered_max`) is not a total, and a redaction helper DUMPS unknown keys
  by name and type rather than dropping them silently, so a field nobody
  asked for still announces itself; a row with no column for a quantity
  does not refute a witness who was in the room. And the console's chat
  panel renders a reply from the LIVE STREAM (`assistant_delta`,
  `run_state`), not from `turns`, so a reply can appear in full on the
  screen with no row behind it and be relabelled by a later abort; "removed
  from the log" is checked against what the surface renders from, not
  against row ids.
- A FIX'S TEST REPRODUCES THE DEFECT ON THE PRE-FIX CODE, not only kills a
  mutant of the fix: on 2026-10-03 gx10-1 validated the played_ms_pi seam by
  REVERSE-APPLYING the source and watching the fixture produce the live defect
  (18 failed, `assert None == 640.0`, the exact blank the console showed),
  where a mutant-against-tests audit shows a regression would be caught and
  never that the fault was ever reproduced; gx10-2 adopted it for 139.3 (the
  pre-139.3 gate must bid after "not now" on the same fixture). And a mutation
  audit's last hole is often the fixture: 139.2b's "drop the oldest" and
  "drop the smallest" removed the same keys while age and value ran together,
  the where-a-wrong-rule-and-a-right-one-agree family in a fixture's clothing.
- A check is seen to fail before it is trusted. A checker that reads a
  key the writer does not use passes for ever: task 34's `pcm_sec`
  against `pcm_seconds`, and task 35's replay rules R2 and R4 reading
  `present_duration_s` where the room publishes `present_s`, which
  printed "all >= 3.0 s" over an empty list and was reported as a pass
  twice. A new assertion is run once against input that must fail it,
  and the failure is in the results beside the pass; a reader and a
  writer share the key as one constant, never as two strings. The
  same family with no key at all: a branch guarded by a comparison
  that can never be true is a check that measures nothing, and it is
  found the same way, by an input built to take the branch. On
  2026-09-18 a registry's detach compared a bound method with `is`,
  which a fresh bound-method object defeats on every access, so no
  socket ever detached and a closed one went on being offered its
  session's tags; the sibling registry two files away used `==`
  (task 44, d7379d5). When two registries do one job, the second is
  read against the first.
  A fourth, 2026-09-25: a field that survives its turn is consulted by a
  turn it does not belong to, and its COMMENT claimed the property the line
  did not implement ("taken with the rest of the turn's marks so it can
  never bleed into the next row", on a line that READ the attribute while
  the line above really did take the marks); the second-pass fields
  appeared on wake turns with no speech, 113.9 ms identical 36 minutes
  apart (task 108 B.7, gx10-2). A comment that asserts a lifetime is
  checked against the line, and a per-turn value is TAKEN (swapped to
  None), never read, the `_audio_run_id` rule in a new field.
  A third of that family, 2026-09-24: a guard written as `if found.run_id
  and str(run_id) != found.run_id: return None` cannot fire when the
  tracked value is None, so a playback stamp recorded with no run was
  handed to every asker and `eos_to_first_heard_ms` read negative on 300
  of 303 rows (p50 −26.7 s, worst −2.3 h) for six days after the guard
  meant to fix it shipped with a comment ending "absent, never wrong"
  (task 95 Part A, `playback.py:436-441`). A guard against a mismatch is
  driven once with the field MISSING as well as once with it wrong; a
  truthiness test on the thing being compared is the shape to look for. And a reading that is constant across arms
  in which the measured thing demonstrably changed is a broken
  reader, not agreement: on 2026-09-19 a keep-rule clause matched
  `vllm:mm_cache_hits` by prefix, which also took the `_created`
  series (the process start time, emitted second, last assignment
  wins), so the delta read 0.0 on every row of Parts B to G including
  a hold arm where the clip ran, rejected nothing for a night, and
  was struck once as "non-discriminating" before the parser was
  read (task 50 Part H, 23:17Z). Metric names are matched exactly,
  and a constant is chased before it is filed as a null result. A
  reader that returns zero is shown a window it must find rows in
  before its zero is believed: on 2026-09-23 a json.loads reader over
  `brain.log`, which is plain text, returned 0 rows for an outage
  window and would have returned 0 for every window; caught only
  because the slice was checked to cover the window at all, and
  re-taken with a text reader (task 71, 08:4xZ). The
  same for a decisive negative that arrives on the first attempt:
  on 2026-09-19 the first tensor comparison of task 50 R3 sliced from
  the pixel key to end of file, which is the tensor only when that
  key is emitted last, and printed BYTE-EQUAL: False on an artefact
  of msgpack key order; re-checked before it was stated, it read
  byte-equal (00:03Z). A number that agrees with the hypothesis is
  questioned even less than one that agrees with the routine, so a
  first-attempt refutation is re-derived by a second route before it
  leaves the box.
- The overlay is applied to the TOOL that needs it, never to the whole
  suite: on 2026-09-25 an agent ran every test, both sides of its
  baseline included, under the GPU overlay, so two tests that must never
  reach cv2 passed for it and failed on the live tree, and its baseline
  diff agreed with itself about the wrong environment; an overlay wider
  than the tool hides exactly the tests that should not use it,
  symmetrically (task 106 D, gx10-1).
- A tool that runs under an environment overlay is run with the
  overlay in the command, never assumed, and a run that could not do
  its work fails loudly instead of reporting zero. Task 35: two
  golden-sequence replays run from the bare workspace venv (which
  carries no cv2 or TensorRT on purpose) had the detector raise on
  every fresh frame, the stage swallow it per tick by design, and the
  run exit 0 with a complete report in which an all-zero roster passed
  one rule and the others read not-exercised; 1111 and 2047 copies of
  the error sat in the logs. The replay now exits 2 with no report when
  the detector ran on none of the fresh frames, and names the overlay
  command. A report is read against its own log before it is believed.
- Agreement among instruments that share an input is not
  corroboration; independence has to be in the input, not the
  readout. On 2026-09-18 a counter, a per-request field and a TTFT
  comparison all read "the prefix cache never hits" and all three
  had been fed prompts shorter than one 800-token cache block, so
  zero hits was the inevitable answer to a question nobody meant to
  ask; the claim reached into two results files before a prompt of
  six blocks read 85 percent cached and an 84 percent TTFT drop (task
  43, 2026-09-18 07:51Z; results 28:1512 had already recorded that /metrics
  reports a block size of 4 where the true block is 800). A "never"
  read is checked against a case built to succeed before it is
  reported. Its cross-box form: an instrument cannot establish
  the quiet of a machine it cannot observe, and two arms that share a
  window are one arm. On 2026-09-19 a bench on gx10-1 verified its
  own idleness, sent its clips to Tier B on gx10-2 four times over,
  and ran its "clear air" synthesis arm inside the fourth run five
  seconds ahead of its "loaded" arm; the comparison was published as
  load against clear air until gx10-2's own 1 Hz record, kept as an
  independent instrument, showed both arms under a GPU at 96 percent
  (task 50 Part D, 20:38Z). A load placed on another box is read from
  that box's own record before the arms are compared, and the other
  box is told the first request's stamp before the run, since its
  counters cannot be backfilled. And an instrument's definition is read
  before its number is compared across a rebuild of the instrument:
  on 2026-09-19 a bench stamped "TTFB" when `r.read(n)` returned, and
  n went from 65,536 to 4,096 bytes between two arms, so the number
  went from time-to-1.37-seconds-of-audio to time-to-85-milliseconds
  and a one-second "drift" in the speech engine was chased across two
  boxes for half an hour before the diff was read (task 50, 21:51Z;
  gx10-2's matched repeat on an unrestarted process had already
  cleared the server). A stopwatch is named by what it stops on. The
  same rule for an instrument that shares a CLOCK or a BOUNDARY with its
  subject: an instrument that asks the thing it measures what time it
  is cannot see its own bias, and one placed inside the boundary it is
  meant to observe across returns a clean reading about the wrong side.
  On 2026-09-24 a partial-transcript lag was measured as arrival minus
  the ASR's own word-end time, and against constructed ground truth
  (words joined by exactly 600 ms of digital silence) the ASR's word
  ends ran 90 to 300 ms late, so the fresh number was small, plausible
  and wrong (task 82 B.5, retracted); the same night "no speech plays
  after the cancel" was read from the brain's emission to answer a
  question about the Pi's playback, and the Pi was playing seconds of
  in-flight audio (task 83). Ground truth is built (a constructed clip,
  a stamp on the far side) before a lag or an absence is reported.
- A process-wide singleton a test file touches is swapped and restored by
  that file's own fixture, or the state outlives the file and fails an
  unrelated test in another order: on 2026-09-25 `test_playback_gates.py`
  emitted VAD onsets that marked the process's `speech_onset.writer()`
  busy and reached no terminal, and two `test_yield.py` tests then saw the
  deferred warm held for ever in two of three shuffled orders; the fixture
  in that file already cleared two of the three singletons and its own
  docstring stated the rule it missed (task 110 B.5's receipt, gx10-2).
  The discriminator for "the new test file caused it" is to revert only
  the CODE and keep the file, since adding a file changes what the
  shuffler collects; a teardown `print` is unreadable unless that test
  fails, so a probe appends to a file; and a grep for the writer's name
  misses a caller that reaches it through another object.
- Tests that share a harness are not coverage of the paths the
  harness does not drive; a state a component only observes is
  changed from outside it in at least one test. On 2026-09-18 the
  rest watcher's four tests all drove the wakefulness scalar through
  the watcher's own tick, so `flipped` compared against a value read
  a line before that tick and could only see flips the watcher caused;
  every real wake happens in the turn path between ticks, and the
  night's first wake left no row in the instrument built to record
  it, while a `_row_resting` field that would have caught it sat
  assigned and never read one line away (task 43, 2026-09-18 15:25Z). The
  sibling of the shared-input rule above: independence has to be in
  the harness as well as the input. The same family with mutants:
  five mutants each deleting one guard of a periodic warm were each
  caught by a named test on 2026-09-19, and the warm still never fired
  in the case that ordered it, because its "voice session open" guard
  counted only sockets that had taken a byte and a fresh process's
  socket has taken none for as long as the room is quiet (task 46,
  2026-09-19 01:18Z). A guard is tested against the state sequence
  that ordered it (a fresh process, a socket open, zero bytes, the
  interval elapsed), not only against its own deletion. A test
  per guard cannot see a fault in their composition, because each
  mutant removes one guard from a harness that hands it the state it
  wants; agreement among tests that each build their own favourable
  state is not coverage. Test the sequence, not the predicates.
  And a bench control is not reproducible on the live engine: on
  2026-09-24 arm A of task 94 (identical body, seeds and 16,000-token
  cached prefix) ninety minutes apart was 2 of 36 identical at one decode
  and 0 of 36 at temperature 0, because batching against background
  traffic makes the kernels non-batch-invariant; the control's own tool
  score went 4 of 4 to 2 of 4 and a round-one disqualification of an arm
  on that line was retracted. A control is INTERLEAVED with its arms in
  one sequence, and a small-count line (n under 40) is read as a
  difference only against an interleaved control.
  And a bounded wait in a test waits on the CONJUNCTION of everything the
  assertions after it read: on 2026-09-24 three intermittents (prefix
  warm, wsclient, the voice-protocol flush) were one defect, a poll on
  one event followed by an assertion on another produced by a different
  thread, 40 of 40 reproduced failures on the unwatched line; one had
  been "fixed" ten days earlier by moving the wait onto the other
  quantity, relocating the race (task 97 C.2). And "unreproduced in N
  runs" is a claim with a power line: at a 0.4 percent failure rate 30
  solo runs see one failure 11 percent of the time and 750 are needed
  for 95; three green whole-tree runs were the expected outcome with all
  three defects present.
  And a thread-safety test driven through `asyncio.to_thread` proves the
  path RUNS and nothing about the enqueue: the mutant `call_soon_threadsafe
  -> put_nowait` survived a test that polled `qsize()` (the deque append is
  atomic under the GIL, so the item is there either way) and a test that
  awaited the consumer through `to_thread` (the loop holds the executor
  future, wakes when the thread ENDS and finds the waiter resolved); the bug
  is a MISSED WAKEUP (`_wakeup_next` calling `set_result` from the wrong
  thread while the loop sits in `select`), not a lost item, so the
  discriminator is a plain `threading.Thread` writer with the loop otherwise
  idle (real code wakes the consumer in 201 ms; the mutant never in 3 s). The
  brain's only off-loop store writer today is `tools/memory.py:407`'s
  `to_thread`, which masks the fault by the same mechanism, a property of the
  caller and not of the queue (task 131, gx10-2, 2026-10-02; the test file
  carries all three results so nobody re-derives them). A discriminating
  test needs BOTH the foreign thread and the idle loop.
  And an expectation computed BY THE CODE UNDER TEST is not an expectation: a
  must-fail routed its expected value through the function it mutated, so
  the mutant poisoned the expectation with the behaviour and the test passed
  for the wrong reason; the expectation is spelled out (`1.0 - depth`) and
  the identity check comes after the behavioural assertions (task 130 s2.3,
  gx10-1's agent, 2026-10-02). The same landing: a period set to `math.inf`
  at a zero factor is a latent freeze (`at >= inf` is never true after the
  wake restores the factor), so a "stop" is a finite schedule with slew 0 and
  the schedule asserted finite, never an infinity.
  And a guard that must be SEEN raises past the handler it guards: on
  2026-09-25 a no-outbound-sockets test fixture would have raised `OSError`
  inside a probe whose own `except Exception: return None` exists so a
  probe never costs a warm, so the guard would have been swallowed by
  exactly the code it was built to catch and could never fail a test; it
  raises `BaseException` (task 97 D.3). A guard is driven once through the
  handler it sits under, not only in isolation.
  And a guard written on one path is checked against EVERY path that can
  write the same row, because a fallback is where a guard goes to die: on
  2026-09-28 room.py:1017's refusal to persist a `tr:` track key as an
  entity ("a tombstone the minute it is written") had been correct and
  bypassed for sixteen days by `_departed_rows()` eighty lines away in the
  same file, whose `self._entity_rows.get(key) or fallback` found no entry
  for a rung key BECAUSE the guard had skipped it and minted from the
  fallback; 90 such rows, 0 of 90 ever given a pid (task 113 B.5, gx10-2,
  found by a replay rule that went red only once R2 stopped masking it).
  The writer census for a row type is every call that reaches the table,
  not the one with the comment.
  And a default that selects a PIPELINE is a fixture, not a default: a
  test helper that builds a bare config exercises whichever branch the
  dataclass default names, whatever the robot runs. On 2026-09-24 task
  84 B found `VoiceConfig().clause_lookahead` defaulting to 1, so every
  helper that built a bare `VoiceConfig()` (twenty test files) had been
  exercising task 71's producer/sender pipeline for a day after the
  robot went back to the serial loop (`BRAIN_CLAUSE_LOOKAHEAD=0`,
  2026-09-23 08:18:56Z); with the branch removed the suite drove the
  live path for the first time, one drain budget sized for the old
  overlap failed at 13.21 s against 10, and a latent defect in the
  serial loop (a suppressed `CancelledError` that also swallows the
  worker's own cancellation, task 91) surfaced because nothing offline
  had ever spawned that loop. A knob that picks a code path is set in
  every test helper from the LIVE value, read from the running process
  or the unit's env, and the default in the dataclass is the way back,
  not the fixture.
  And a candidate's cost is read against the EXISTING suite before it is
  reported, because a bench set built by the measurer has the shape the
  measurer imagined: on 2026-09-24 a citation-shape gate (single-day or
  single-source) measured as costing one unresolved bundle in six on
  sets whose every bundle mixed three lanes across three days, and on
  the existing fixtures (a thread noticed three times in five minutes;
  two moments reinforcing a concern) it fired on five tests of wanted
  behaviour; Ryan ruled on the understated number and the worker
  stopped rather than land it (task 90 D.3, gx10-2). The suite is a
  second population; a gate's cost is the union.
- A NUMBER A MODEL PRODUCES IS CHECKED FOR REPRODUCIBILITY ON IDENTICAL INPUT
  before any threshold consumes it: on 2026-10-02 nineteen byte-identical
  frame pairs (an accident of void labels) showed the gist's `interruptible`
  agreeing with itself 3 of 19 times (1.0 against 0.0 on the same bytes),
  `activity` 14 of 19 and `people_in_frame` 17 of 19 (both misses parse
  failures, never a different count; CORRECTED 2026-10-04: the 17 of 19 is the
  CAMERA TOOL's arm, results 132:247, and the gist's own `people_in_frame`
  parse rate is UNMEASURED, a qualifier one line carried and four citations
  dropped, gx10-1's read); a variance as large as the range means
  a single reading carries no information, and a closed vocabulary survives
  the model's variance where a continuous number does not (task 132's frames
  run, gx10-2). A duplicate-input arm is run on purpose for any new
  model-produced field, and a number that fails it is telemetry, consumed by
  nothing, until a confirm across readings is shown to stabilise it. And the
  reproducibility rule CONDITIONS ON THE FIRST ANSWER BEING INFORMATIVE: 138's
  interpretation kind passed its pre-registered 17-of-20 self-agreement with
  14 of the 17 both sides `unclear` (76 percent of calls), 3 of 6 informative
  firsts reproduced, every disagreement an informative answer collapsing to
  `unclear` on the repeat: a cannot-tell value clears an agreement rule by
  arithmetic. The rule stood unedited and the verdict was recorded as passed
  by degeneracy; the kind is telemetry by ruling. A closed vocabulary's rule
  carries two clauses, raw agreement and agreement given an informative first
  answer, each with its threshold, written before the run (gx10-2, 2026-10-03).
- A PER-HOUR RATE OF AN EVENT A DETECTOR LOOP PRODUCES IS A RATE OF THE LOOP:
  the "~100 attentive flips per present hour" written into rows.py:107,
  bid.py:19 and moment.py:30 as a design constant was measured in a two-hour
  window carrying 101 `person.enter` rows (the re-admission loop, 133 A.2); a
  quiet present hour with 6 enters gave 15 flips, and per ENTER the two
  windows agree (2.09 against 2.50) across a 17x difference in enter rate
  (gx10-1, 2026-10-03, by `git log -S` showing no change to the writer). A
  rate is normalised by the event that produces it before it is compared or
  built on, and every number built on the loop's figure falls when the loop
  is fixed; the second scene hour is read per enter.
- A set of rows is grouped by its identity column before it is read
  as a series; a number that changes because the next row belongs to
  a different thing is not a number that changed. On 2026-09-18 a
  prompt that "shrank" from 16,818 to 13,390 tokens and then missed
  the prefix cache was two sessions' prefixes read as one (the second
  the inner voice's cold start, `session_id` said so), and it was
  reported as Ryan's conversation missing the cache when his own
  prefix grows monotonically at 90 to 100 percent hits (results 44,
  2026-09-18 15:33Z). The same day a third time: pooling his turns
  with warms and twelve ambient consumers that cold-start by design
  gave "one turn in six misses" when his turns miss never. When a
  table has a column that separates the populations, grouping without
  it is not a measurement; it is a different question with the same
  units (2026-09-18 15:37Z). The same fault inside one row: the `runs`
  row carries `ttft_ms` from a turn's first call beside `prompt_tokens`
  and `cached_tokens` from its last, so `uncached = prompt - cached`
  paired with that TTFT on one row says the two are unrelated, the
  inverse of what the per-call rows show (task 46, 2026-09-19 01:13Z).
  A row that summarises several calls is read for which call wrote
  each column before two of its columns are compared. And a delta
  is reported with its base arm, file, keep rule and statistic named:
  on 2026-09-19 a table of abort costs set a base arm with the keep
  rule withheld beside arms with it applied, a ten-frame base beside
  five-frame arms, and "worst" columns that were arm-worst minus
  base-p50, so the same intervention read +2.21, +2.14 or +1.43 s by
  definition alone, a spread larger than what the intervention saved
  (task 50 Part G, 22:35Z). A delta that moves more with its base's
  definition than with the intervention is not a measurement of the
  intervention; the figure that carries no definition, the absolute
  worst, leads. And a
  decomposition that fits is not a decomposition that happened: on
  2026-09-19 a warm's 963 uncached tokens were read as 800 + 163, one
  missed block plus a tail, because 800 is the block size, and a
  470 ms prize was reasoned from it; the seal the cache was measured
  against was 15,200 and the warm cached exactly 15,200, so no block
  was missed and the two terms were produced by nothing in the system
  (task 46 Part Q, 01:49Z). A split is checked against the quantity it
  claims to split before it is called a mechanism.
  And a module ALIAS is a spelling: `brain/mind_loop/route_effects.py` imports
  `mind.route` as `route_engine`, so a search for `route.<name>` found
  neither `route_engine.resting_depth` nor `route_engine.TASTE_CONF_SOLO`
  when the gate math moved to `mind/gate.py` (task 136 D2, gx10-2,
  2026-10-02; found by a failing test, not the grep); a move of a module's
  names searches every import alias of the module too.
  And a grep for a file's READERS matches the words inside test names and
  prose comments: on 2026-10-03 `live_plan` hit a test's name
  (`test_the_mint_takes_the_newest_eight_unminted_live_plans`) and a comment
  in test_quiet_gate.py, the census grep had hit `test_console_curiosity_census`
  hours earlier, three in one night on gx10-1; a reader is a line that
  imports, opens or executes the path, and every hit is read in context before
  it is called one.
  And a grep for one spelling of a name is not a search for the name: on
  2026-09-24 an agent reported "no test asserts the string" after
  grepping `robot-deploy`, and the test asserted `robot_deploy.py`, one
  separator apart, so a hazard correction broke a contract test that had
  been holding the hazard in place; the checker had also run the file
  that looked relevant instead of the whole tree (gx10-1, 08:12Z). A name
  is searched in every spelling it takes (path, target, module, env key),
  and a behaviour change is verified by the whole tree before it is
  called safe.
  And a correction is
  checked like the claim it corrects: on 2026-09-19 the planning
  session objected that an engine's idle reading across a stall was
  two samples ten seconds apart and could hide a prefill, the worker
  adopted the objection inside one message because it fitted, and the
  log held twelve consecutive idle lines across the whole interval;
  neither side had counted them (task 49 Part E, 18:44Z). A plausible
  correction from a reader who has been right all evening is still a
  claim, with a query.
  And a citation that does not resolve in this tree is checked for which
  TREE it names before it is called stale: the ported rules cite
  `C:\Repos\RRRobot` at a named commit, deliberately never vendored, so a
  missing file is the expected state and not rot. On 2026-09-28 a careful
  report that replay.py's `room_model.py:85` was "three weeks out of date"
  was one command from a repair that would have re-pointed four of 94 such
  citations at a local file that does not exist (task 113 B.5, gx10-2; the
  check cost one `head -30` of docs/rules/perception.md). A NEW upstream
  citation in code carries the repo name at the site (`RRRobot
  room_model.py:85`); the existing ones are NOT swept: the population is
  about 440 sites naming at least twelve upstream files (348 in code), not
  the 94 a one-filename grep gave, and a name that exists locally
  (presence.py, config.py, session.py, app.py) does not make its citation
  local, so a mechanical sweep lies in both directions; docs/rules/ files
  already name their source tree in their headers and are left alone;
  code sites are marked as a reader is sent to them by a failing gate
  (replay.py's four first), each with its context read (gx10-2, 2026-09-28,
  its own correction of its own population).
  And a population is defined by cause, never cleaned by value: on
  2026-09-23 a refit of the first-clause conversion constants ran over
  every clause-0 row and tripled the fit's lower tail; a suspicious
  constant (104 rows at exactly 640 ms of audio) was excluded three
  different ways by its value and the three agreeing was reported as
  robustness, when the rows were cancelled and barged syntheses
  (`reason='tts_cancel'`, `'barge'`) that the original fit had never
  included (`reason='audio_end'`), one field away in a row already
  printed; refitted on the original population the tail barely moved
  (task 70 B.1). Three filters agreeing on the same contaminated
  population is not robustness; the identity field that defines the
  population is read first, and a script with no filter on it is the
  defect. A framing drift is the same fault without the trace: on
  2026-09-28 gx10-1's reports of a robot that had muted ITSELF by a bug
  drifted over four messages, nothing false in any of them, to "waiting on
  a click", and reached the other box as a scheduling item; a filter leaves
  its predicate in the query and a drift leaves nothing, so the only
  defence is another reader taking the sentence cold, which is what caught
  it. A standing fault about the robot is restated in full at every mention
  (what is wrong, since when, who can fix it), never abbreviated to its
  remedy. The same day the other box's cold reading of the phantom taps'
  gaps (thirty at exactly 20.00 s and one at 260.01 = 13 x 20) was the
  evidence that the source is a scheduled loop and body-local, after the
  brain's ledger showed zero head commands in the window.
  defect.
- A repair is dry-run against the live table and its plan is read
  before it is believed, because a fixture cannot contain the state
  that makes a repair wrong. Task 35's one-bank repair, green on its
  fixture, would have deleted six prototypes under a row the rekey
  path had renamed without a fresh resolution; task 36's object
  consolidation, seeded by the route's own order, proposed 48 merges
  that retired a live row into an older one (a bottle seen fifteen
  seconds earlier into one from ninety minutes before). Both were
  caught by the dry run's printed plan, neither by a test. The archive
  copy precedes the write; an invariant that refuses the plan is part
  of the repair, not of the review.
  And a column's CHECK constraint is read before a writer admits a new value:
  `turns.source` is constrained to NULL, 'voice', 'web' or 'overheard' (three
  values, not the two the plan named), so E2's `source="social"` needed
  migration 0020, found by an IntegrityError in a test rather than by reading
  the schema first (task 137, gx10-2, 2026-10-03). And a REBUILD migration
  copies the LIVE column set, never the original migration's: `turns` gained
  four columns (speech_outcome, spoken_ms, chunks, source_proposal_run) and
  two indexes after 0002, and a rebuild on 0002's eleven columns would have
  destroyed every speech outcome and proposal attribution with nothing
  failing at the time; the test drives the rebuild on a database holding such
  a row and asserts the VALUES back, not the shape.
  And a migration's dry run removes the BOOKKEEPING ROW as well as the
  schema it rolls back: on 2026-09-26 a pre-migration table was rebuilt at
  19 columns with `state.schema_version` set back, but `applied_version`
  reads `schema_migrations`, where the new version stood recorded from the
  database's creation, so the runner correctly did nothing and the check
  reported "version 17" over the old table (task 111 D.1, gx10-2). A dry
  run that does not remove the bookkeeping row is a dry run of nothing.
  And `schema_migrations.applied_at` is the migration's START, not its end:
  `migrate()` takes `now` once at the call site (store.py:183) and reuses
  it for every migration in the loop and the schema_version row, so a live
  duration is a bound from that stamp to the first post-migration log line
  (0018 on 2026-10-01: at most 11.53 s against the copy's 10.45; systemd's
  2.3 s `restart` return was the activation, not the migration, and would
  have been published as "fourfold overstated" without the read). A
  migrator that is to be timed logs its own elapsed; this one does not, a
  named task.
- No agent edits `docs/HANDOFF-PLANNING-SESSION.md`: it is the planning
  session's file, appended by one writer, and a shared append-only log is
  the worst target for a read-modify-write. On 2026-09-25 20:1xZ an agent
  that worked in a worktree and then copied ten finished files into the
  live tree UNCOMMITTED (its brief said both "only a committed green
  result reaches the live tree" and "do not commit", which cannot both be
  met; a brief's two rules are checked against each other before it is
  sent) also wrote the handoff back from a copy read before three entries
  had been pulled in underneath it, deleting them silently; found only because the dirty tree
  blocked a pull, restored from `git show HEAD:` (gx10-1). And a
  long-running agent's edit to any shared file is diffed against `git
  show HEAD:` for DELETIONS before it is committed: an addition announces
  itself in review and a silent removal does not.
- TWO STRANDS ONE SESSION STARTS ON ONE BOX ARE SERIALISED BY THAT SESSION,
  never by a "stop if the box is busy" line in the second's brief: on
  2026-10-02 gx10-1 launched a Part B agent at 19:3xZ and a four-gate receipt
  at 19:44Z on the same box; the agent's short `tests/rules/` pytest runs
  (seconds each, no GPU) read the census as zero between its own runs and
  overlapped the receipt's replay child at ~19:50Z, so the receipt was VOID
  (stopped through its UNIT, the cgroup taking the whole tree; the void log
  kept as the record of the attempt). The agent self-reported with checkable
  stamps ("a shared precondition was mine to interpret. It wasn't"), recorded
  as a crossing; a precondition read between one's own runs cannot see the
  future, and the launcher holds the sequence.
- While an agent runs, the orchestrator commits nothing inside that
  agent's declared scope, and a results file is in scope whenever the
  agent is writing one. `git status --porcelain` before `git add` is
  not enough when the path is shared, and neither is staging by explicit
  path: the file is not dirty from the orchestrator's side, so nothing
  warns. Twice on the night of 2026-09-13
  the orchestrating session staged a file a running agent held
  (`tick.py` with an uncommitted line of another part's; the results
  file while its section was being written), each time correct in
  content and wrong in record, with no step line and under another
  commit's message (task 36 B, task 37 A).
  The same scope forbids MEASURING: a test run or a receipt taken from
  a tree an agent is writing to is a claim about no tree at all. On
  2026-09-23 a whole-tree run meant to produce the wrapper's receipt
  read 2 failed while an agent edited `session.py` one minute into it
  (mtime inside the run's window); the two failures were structural
  assertions about statement order in that file, and a pristine
  `git archive HEAD` passed both (task 71). A receipt is taken on a
  clean tree after every agent in it has finished and committed, never
  from an archive copy either, because its job is to certify the tree
  the wrapper will then run from.
- Before any window on the robot, the production entry point is run
  once against the target's shape, because every test injects its own
  fake and the production path is the only one never exercised. Task
  38's pre-flight (2026-09-14 23:45Z) found the shell's `main()`
  constructing the body with no robot sink, so the motion system would
  have logged one ERROR and started nothing: the robot would have been
  switched over, spent the window deaf, mute and moving nothing, and the
  fault found afterwards, which is what window 1 cost. A docstring that
  names an injection or a caller ("on the robot main passes ...") is
  checked for a caller that exists; it is the reader-with-no-writer
  fault asserted in prose, and the one a test cannot catch.
- A timestamp is read from this box's own clock in the same call as
  the sentence that quotes it, and a timestamp from another host
  carries that host and its offset or is converted before it is
  written; a bare Z is only ever this box's own `date -u`. The Pi runs
  BST and the GX10s run UTC (CORRECTED 2026-10-16 23:28Z, both boxes reading their own
  `timedatectl`: gx10-1 is `Etc/UTC`, gx10-2 is `America/Vancouver`, so a bare
  `.astimezone()` or `datetime.now()` is the ROBOT's zone on gx10-2 by
  coincidence and a day ahead on gx10-1 from 04:00Z to 11:00Z, which is how
  `store/boundary.py:_local_now` told the model the wrong calendar day seven hours
  a night and was latent on the box that tested it; a conversion into 'local'
  names its zone from the owner, never the box, brief 211 step 2b; and ITS ROOT
  WAS A CIRCULAR CITATION, gx10-1 2026-10-17 01:03Z: `jobs.yaml:18` said 'the box's own'
  citing `boundary.py`, eleven lines above its own `timezone: America/Vancouver`,
  and `boundary.py:9-11` cited `jobs.yaml:197-202`, lines a 69-line file does not
  have, so the bare `.astimezone()` was deliberate on the authority of a file that
  points back at it, and a reviewer who checked the citation found a citation; a
  premise's citation is followed to a LINE THAT STATES IT, and two files that
  cite each other for one premise have no source between them) (and a log
  whose lines carry a time and no DATE
  is windowed by position, a `tail` known to span only today, before any
  time pattern is applied: `grep '^16:4'` over five days of the engine's
  memwatch returned five days interleaved as one window, gx10-1,
  2026-09-28, caught by repeated stamps), so every Pi journal line is exactly one
  hour ahead of anything quoted beside it: on 2026-09-14 a pre-flight
  was stamped "2026-09-15T00:46Z" because the hour was read off the
  Pi's local-time warnings and given a Z, and the planning session
  quoted it into three files before the hour was checked. A Pi line
  quoted beside a GX10 row is converted, not merely labelled, so a
  reader comparing two stamps never does the arithmetic.
  The same fault INSIDE one host, 2026-09-27: the brain's scheduler reads
  every cron line in `brain/src/brain/scheduler/jobs.yaml`'s `timezone:
  America/Vancouver`, not the box's `Etc/UTC`, so "the nightly at 04:00"
  was wrong twice (the nightly window is 01:45 Vancouver, 08:45Z, seven
  days of rows say so; `boundary_0400` is a different job at 11:00Z), and a
  watcher armed at 04:00Z would have concluded the nightly did not run
  (task 113, gx10-1). A job's hour is read from its own record of past
  runs and the scheduler's zone, never from `date -u` or `timedatectl`;
  and the record already held the refutation (results 53:3006 had
  `boundary_0400` observed firing at 11:00:03Z three days earlier), so the
  observed stamp is recorded beside every constant, and a constant is looked
  up in the record before it is reasoned from.
- A CEILING IS CALLED PASSED ONLY BESIDE A `date -u` READ IN THE SAME CALL: on
  2026-10-03 the planning session asked gx10-2 why its receipt was past its
  02:53Z ceiling at 02:22Z on every clock, having read no clock since 02:02Z
  and reasoned from the number of messages exchanged since; gx10-2 answered
  with its own `date -u` and the fault is the one this file already records
  against this pair from the other side (the 1,598 s read as impossible).
  Before any "late", "overdue" or "past" leaves a session, the clock is in
  the same call as the sentence.
- `date -d "$STAMP +1 minute"` PARSES `+1` AS A TIMEZONE: on 2026-10-03 the
  arming read's first-minute window came out an hour EARLIER than its own start
  (`[18:51:48, 17:52:48)`), empty, and printed "first-minute lines 0, ERROR 0,
  WARNING 0" over a window that held 178 lines, which reads exactly like a
  clean boot (gx10-1's dry run, caught before the arming). Window arithmetic is
  done in epoch seconds, and a zero count prints the UNBOUNDED count beside it
  so an empty window announces itself. And a dry run that WRITES is not a dry
  run: `make units-install` sat before the guard and re-installed six unit
  files under a line reading DRY RUN (no behavioural effect, assessed after);
  the guard's proof is the target's mtime unchanged across the run. And an
  incoming check's base is `merge-base HEAD origin/main`, never HEAD (AND THE
  OUTGOING SPAN'S, 2026-10-19, 233: `push_gate.sh`'s ANNOUNCE line diffed
  `origin/main..HEAD` and announced 12 paths for a span of 4, eight of them the
  other box's; `A..B` is a COMMIT RANGE to `git log` and a TREE PAIR to `git diff`,
  and the file used both spellings one line apart with only one wrong, the
  two-spellings family with no misspelling in it; the base is the merge-base after
  a fetch and the line names it): the same
  session read its own unpushed app.py as "CODE ARRIVED" for the third time.
- A query result is read in the same call as the sentence that quotes
  it, the clock rule's twin: a stale reading does not announce itself,
  it keeps being repeated with the confidence of the call that made
  it. On 2026-09-19 "Ryan has not spoken since 20:43:32.682Z" was
  true when queried at 21:56Z and was quoted at 22:32, 23:12, 23:23
  and 23:31 without re-running it, across twelve turns of his from
  22:07:17 to 22:13:17Z; the outage report's "no turn was lost" stood
  on the stale premise (true anyway: zero turns after 23:20:00Z, the
  last 67 minutes before the fatal), and a live tool turn that
  confirmed a published fix sat unread for ninety minutes because the
  worker believed there had been none (task 50 Part H, 23:35Z). A count
  or an absence quoted in a step line carries the query and the time
  it ran, and is run again if either is older than the sentence. And a
  STATE row answers "what is it now", never "how long has it been": its
  `updated_at` is the last WRITE, not the last change, so an unchanged value
  under a moving stamp is a toggle and an unchanged stamp is only silence.
  On 2026-09-28 `state.mute` (true, stamped 05:18:56Z) read once at 06:34Z
  became "muted since 05:18Z" in four worker messages and three to Ryan,
  through an unmute at 06:36Z, 20 turns of his and a re-mute at 09:05Z;
  caught when a re-read showed the stamp moved and the value not. Duration
  questions go to the append-only event rows (here `console.robot_action`),
  and the first check is whether such a stream exists for the fact; the
  transition-against-state rule from the other side.
- The way back on the Pi is two calls with the stop confirmed between
  them, and no step is reported before its own confirmation returns:
  `stop-current-app`, then poll `current-app-status` until the current
  app is neither the shell nor in error, then `start-app/<old>`, then
  confirm running, then confirm the camera answers 200 and perception
  sees a person. The daemon SIGKILLs an app that does not stop inside
  20 s, a killed app is held in ERROR, and `start-app` for another app
  then fails silently until a second stop clears it (task 38 window 5,
  2026-09-15 03:20Z: the shell was killed on its first stop, the old
  app's start did not take, and the robot had no working app for 3 min
  44 s, about three of them after the restore had been reported); a
  DONE app makes `restart-current-app` answer 400 for ever (task 37
  B.1.7). A shell that cannot stop inside the daemon's budget is a bug
  in the shell.
  The daemon serves on :8000 and every route is under `/api/`
  (`/api/apps/stop-current-app`, `/api/apps/start-app/{name}`,
  `/api/apps/current-app-status`, `/api/daemon/robot-app-lock-status`; from
  its own openapi.json), and `current-app-status` reads `null` for "no
  current app" between the stop and the start; on 2026-09-28 the first
  calls 404ed on the right port with the bare paths this rule had carried
  (task 111 deploy, gx10-1). And an abort burst in his session right after
  an app restart is read from the gateway's `run_aborted` reason field
  before it is called a cut conversation: six ABORTED runs seconds after
  the 04:18Z start read superseded-merge x4 and barge_in x2, a person
  talking fast into a robot already answering, and the same six rows in
  `runs` are the shape a dropped connection would leave.
  And a 400 from the daemon is "state unknown", never "nothing happened":
  on 2026-09-28 04:52:37Z `stop-current-app` answered 400 and took effect,
  the app died and the daemon's field stuck at "stopping" for good, with
  `start-app` saying "already running" and `stop-current-app` saying "no
  app" in the same second (two sources of truth inside one daemon);
  `/api/daemon/restart` (200, restarts inside the process, MainPID
  unchanged) and a `stop?goto_sleep=false` / `start?wake_up=true` cycle
  left the field as it was; the only lever is the daemon PROCESS, `sudo
  systemctl restart reachy-mini-daemon` on the Pi, which the worker's
  classifier refused and Ryan ran (task 111, gx10-1; the robot without an
  app from 04:52:37Z). An app restart on the Pi is taken only while Ryan
  is reachable, its brief carries that sudo line as the way back, and the
  status is polled after every daemon answer, 400 included.
  And a test of a guarded path sets the GUARD the robot runs with: the
  tzinfo fault sat behind `if history_line_stamps():`, off by code default
  and on by Ryan's word on gx10-1 alone, so a test built on environment
  defaults would have missed it for ever (the pipeline-default rule again,
  from the other side). And a module that is the only place a name means a
  different type (history.py: `tz` is a tzinfo in four annotations there
  and a zone name in about fifty elsewhere) is an island; the fix is the
  island taking the mainland's type, not the one caller converting.
- The quiet gate before a publish is the direct read, not the proxy.
  "No non-terminal run" is the gate; "five minutes since the last
  turn" is its proxy for when the direct read is unavailable, and a
  restart that is itself the fix Ryan is waiting on does not wait on
  the proxy once the direct read is clean (task 40, 2026-09-16 04:25Z: the
  app was restarted 25 s after his last turn with zero non-terminal
  runs to apply a microphone gain restore; corrected 2026-09-17 07:49Z: the card's
  mixer controls apply to an open stream immediately, so that restart
  was not needed for the gain, but the gate rule it exercised stands). The reason the gate exists at all is the other
  half: a restart with a run in flight leaves the shell holding a
  reply it can never finish (task 39 F.1, 19:59Z), so the run field is
  read after every restart and an orphan is cleared or the app
  restarted, never assumed.
- The quiet gate is a quiet-session gate, not a quiet-engine gate.
  The engine on gx10-1 serves ambient traffic of about 0.5 requests a
  minute idle and 7 to 10 a minute under sustained motion, capped at 10
  by SEV's 6 s cooldown, every day since 09-19 (results 100 Part F,
  2026-09-25; the earlier "about two a minute" was a mean over that
  bimodal distribution and reading it as a healthy ceiling made an
  ordinary evening look like an incident); 86.7 percent of it over a
  full day is SEV's describe through its own stdlib client (results 106
  corrected 100 F's 95, a window with the warm held), which the gateway
  ledger under-reports 4.14x on SEV's own calls and 7.50x on the engine's
  total because SEV writes a row only for a describe that yields an
  event; a describe costs 3.17 s of engine time whether or not it finds
  anything, and a turn whose request lands inside one pays about +1,230
  ms TTFT (results 106, a floor). The traffic is
  background traffic the brain's `runs` and `turns` tables cannot see
  (perception's gist stage, SEV, the warm loop, the appraiser, the
  inner voice), so a bench "at the gate" is exposed to it: on
  2026-09-20 one row in twelve of a prefill measurement was hit by a
  request finishing inside its window and announced itself three
  ways (admission −900.9 ms, `_count` deltas of 2, `prompt_tokens_cached`
  moving by 14,400 while the request's own usage read 0) and was
  dropped as contaminated, not anomalous (task 53 F2, 11:12Z). Every
  engine-side row carries the per-request deltas of the engine's own
  `_count` counters (queue, prefill, inference) and is kept only when
  each is exactly 1; a row without those detectors absorbs the
  background silently.
- A file lives in ANOTHER unit's `RuntimeDirectory` only if its writer
  rewrites it continuously AND its absent-value is harmless: `faces.json`
  (every tick; absent means not yet published) and the SEV keyframes
  (per event, pruned by age) qualify; the SEV pause file (written once a
  window, read for ever, absent meaning RUNNING) did not, and moved to
  `~/.local/state/hexapod/` (task 111 D.7, gx10-2, 2026-09-26). A
  docstring that calls a coupling deliberate states the condition under
  which it is safe, or the next file put there is checked against
  precedent instead of a rule.
- A bench that pauses SEV does not span a brain restart, and records the
  brain's pid at its start and end: the SEV pause file and perception's
  keyframes live in `/run/user/1000/hexapod`, which is the BRAIN unit's
  `RuntimeDirectory` (`brain.service:234`, `RuntimeDirectoryPreserve=no`),
  so every brain stop deletes them and SEV silently resumes (the reader
  treats an absent file as running, no row); on 2026-09-25 two pauses and
  three restarts missed each other by luck, and a restart inside a window
  would have left rows reading `paused` over an unpaused engine (task 111
  D.7, gx10-1). The fix is the path moving to a directory perception owns;
  until it lands the pid check is the guard.
- A quiet gate that reads zero runs is open only if a run COULD have
  started: a dead engine and a quiet session produce the same zero
  and mean opposite things. On 2026-09-21 00:2xZ a gate read "GATE
  OPEN: zero runs rows in the last 900 s" during a voice-engine
  outage in which Ryan had spoken into a dead engine, stopped getting
  answers and stopped trying; the same window held ten `runs` rows in
  ERROR with `TierUnavailable: tier a dropped the connection`, which
  the gate did not look at, and the gate's liveness control
  (`control_24h`) asks whether the table is alive, not whether a turn
  could begin (task 55 C.1). The gate is three clauses read in one
  call: no non-terminal run in the window, no `TierUnavailable` or
  other engine-side ERROR run in the window, and the engine answering
  `/v1/models` 200 at the read; a zero under a failed third clause is
  reported as the outage, never as quiet, and a bench does not start
  on it. A fifth free zero, 2026-09-28: a MUTED microphone. `state.mute`
  true means no turn could have begun, so a gate reading OPEN over a muted
  robot is open for a reason the step line names (gx10-1's touch window,
  06:29Z, read OPEN partly because Ryan had muted at 05:18:56Z); the gate
  prints the mute state beside its four clauses.
  And a probe's 000 is read against the target's LIVE argv (host and
  port) before it is read as dead: on 2026-09-26 a gate probed :8000 for an
  engine serving on `--port 18300` and a wrong-port 000 read exactly like
  a dead service, the third near-filing of an outage that was a port in one
  session (task 112, gx10-1); the gate carries the port it read from the
  argv, never a remembered one.
  The gate's FOURTH clause, 2026-09-24: a turn must be able to BEGIN,
  which the three clauses cannot see. With the speech box dead (gx10-2
  wedged 16:41Z, STT and TTS unreachable for an hour), Ryan's words never
  reached the brain, no `runs` row was ever created to be in flight or
  to fail, Tier A answered 200, and the gate read OPEN at 16:00, 16:45,
  17:00 and 17:20 through the whole outage; worse than task 55 C.1,
  which at least left `TierUnavailable` rows to ignore. The clause is
  one request each to the STT and TTS endpoints answering, read in the
  same call; a zero under a failed fourth clause is the outage. And an
  outage on the speech box silently LOADS the healthy box: SEV's speech
  gates fail open when the voice gateway is dead and the describe
  free-runs at its 6 s cooldown (12 to 169 calls an hour, 14x), so a
  bench's "clean rate" measured through such an hour is an artefact
  (task 94 B's hold, gx10-1). CORRECTED 2026-09-25 (results 100 Part F):
  the 8.4-a-minute rate is NOT an outage signature; the same rate occurs
  on every ordinary day under motion, and `lowfire_failopen`, the counter
  the fail-open mechanism would move, read 0 in every bucket including
  the outage's. A quiet engine cannot be read from the four-clause gate;
  a Tier A bench needs SEV paused or a motion predicate (task 106).
  The second clause is bounded by the engine's own start, not by the
  window: "no engine-side ERROR run since the engine last began
  serving", because a fixed window false-positives on every planned
  boot, which is exactly when the brain most needs restarting (on
  2026-09-21 04:05Z nine `TierUnavailable` rows sat inside a
  900-second window, all inside an announced outage that had ended
  three minutes earlier with zero since; the restart was taken on
  that reading and disclosed as a literal miss, task 55).
  Two refinements from the first harness that implemented it (task
  56, 2026-09-21): "since the engine last began serving" is the
  engine's SERVE line, not its process start (a warm that hit a
  loading engine logged `TierUnavailable` 81 s before the serve line
  and held the gate shut); and "engine-side ERROR" means
  `TierUnavailable`, a 5xx or a connect error, never the gateway's
  own designed abort (`AmbientAborted … aborted_for_voice` is the
  priority system working, and a pattern of `'%tier a%'` matched it
  and held the gate shut indefinitely). A gate clause is driven once
  against a row that must open it and once against a row that must
  close it before it is trusted, like any other check.
  And the first clause's query shape is explicit, because the prose is
  satisfiable by two readings and only one is right: `runs` holds one
  row per state TRANSITION, so "no non-terminal run in the window" is
  the LATEST state per `run_id` within the window being non-terminal,
  never a count of rows in PENDING or STREAMING, which every completed
  run leaves behind for ever. On 2026-09-23 the wrong shape had been
  read at every gate of the night and happened to fall in empty
  windows each time until a 07:04Z read returned PENDING,STREAMING
  for a run that had finished seconds later; asked correctly it read
  0 in flight against 7,367 such rows (task 71). The same fault had
  been fixed on the orphan check at 04:15Z and left in the gate.
- A timestamp compared against a differently formatted literal is a
  filter that silently does not filter. The store's `ts` is ISO with a
  `T`; SQLite's `datetime('now', ...)` returns a space; the comparison
  is a string comparison and `T` sorts above a space, so `ts >=
  datetime('now','-900 seconds')` reported 63 rows in a fifteen-minute
  window that held none (task 39, 2026-09-15 06:10Z), and the same
  mistake with the inequality reversed would open a quiet-session gate
  during a live run. A cutoff is built as an ISO string
  (`strftime('%%Y-%%m-%%dT%%H:%%M:%%SZ', ...)` or the probe's own
  `_iso()`), and a count that contradicts another read of the same
  rows is the instrument, not a curiosity. The same family with the
  The other direction of the same trap is the dangerous one: an epoch
  cutoff against the TEXT column (`ts >= strftime('%s','now') - N`)
  returns EVERYTHING, because in SQLite any text compares greater than
  any integer, and `date(ts,'unixepoch')` on it returns NULL on every row
  so a day grouping collapses silently; on 2026-09-24 a 7-day window
  written that way returned the all-time count and looked like data
  (task 89 B.5, gx10-1's read). A windowed count is checked against its
  all-time control in the same call; equal is the instrument, not the
  answer. The same trap on `brain.log`, which stamps `2026-10-02 22:54:14,328`
  with a SPACE: a bound written with a `T` selected the wrong set out of
  309,179 all-time ERROR lines and read 158 ERRORs in a boot's first minute
  that had 0 (task 130's landing restart, gx10-1, 2026-10-02, re-derived
  before it was filed); a log bound is written in the log's own stamp format.
  The third member: an ISO-text bound written WITH a trailing `Z` drops
  every row in its own boundary second, because `'.'` (0x2E) sorts below
  `'Z'` (0x5A), so `'…41.475Z' < '…41Z'`; `ts >= '…22:52:41Z'` returned 27
  where the bound without the `Z` returned 28 (2026-09-24, the protocol
  audit). A cutoff is written to the precision the column carries, or
  without the suffix, and the three traps fail in three directions: too
  few (T against space), too many (epoch against text), one second short
  (the `Z`).
  A fifth, the wrong SHAPE: `json_array_length(json,'$.people')` returns 0
  on a field that is an INTEGER (the store's `room_now.people` is a
  count; `gates.py:446-456` reads both shapes deliberately) instead of
  erroring, so a query for the wrong shape returns a convincing zero
  exactly like a query for a key that does not exist, and on 2026-09-25
  16:4xZ it "confirmed" a presence-blind fault that did not exist (the
  first error was reading the absence of `person.arrive` transition
  rows as the absence of presence; a transition is not a state, the
  `runs` rule). A zero from a JSON accessor is checked with
  `json_type(json,'$.field')` in the same query.
  And `state.ts` IS NOT A ROW'S AS-OF (CORRECTED 2026-10-13 by gx10-1's live
  census: `room_now.ts` agrees with `updated_at` to the millisecond, room.py:26
  stamps it at the tick; 335 of 341 state rows carry NO parseable `$.ts` at
  all and 0 are a day behind, so the reason is ABSENCE on most rows, not
  staleness; the 2026-10-03 reading of '27 days stale, 151 of 289 behind' did
  not reproduce and an absence and a staleness send a reader to different
  places; the conclusion stands: `updated_at` is the as-of). The original: a window
  bounded on `state.ts` selects nothing and reads as absence (task 133 Part
  C, gx10-1, 2026-10-03). And a decline that writes no row is an outcome no
  reader can find: `sev.py:2661-2667` writes `filtered_absent` for the
  motion decline under a comment saying exactly that, and `:2673-2684` takes
  the same decision for the low-fire trigger and returns without one, so
  `sev_call` stopped dead at 00:45:02Z and 36 minutes of SEV decisions left
  no row; a named perception fix. And `KEYFRAME_KEEP_S`'s prune runs only
  inside `write_keyframe`, so the keyframe store's retention is "30 minutes
  before the last EMIT" and freezes when emits stop (44 files, the newest
  2 h 26 m old, all past the bound); an empty room emits nothing and so
  produces no keyframes at all, which is why the "empty-room" half of
  2026-10-02 could never have existed.
  And the FIRST move on any unfamiliar surface is its key list, before any
  field's value is asserted: `sorted(d)` for a JSON surface, the census for
  a store field, `json_type` for a path. On 2026-09-28 one session read four
  blanks from paths that do not exist (five PERCEPTION_* env names,
  `state.body_pose`'s `$.head_yaw_deg`, /health's ambient block at top
  level, /status's `env_file` and `touch_hz`, which live under `config` in
  `masked_summary()`), two of them in the hour after writing the rule down
  twice; every one was a confident sentence about a quantity nobody was
  writing, and "the shell reads no env file" would have sent BODY_TOUCH
  down a different route (gx10-1). A caution after the count is reported is
  too late; the key list comes first. And the key list is read with a form
  that can SEE the keys: a stage name with a literal dot (`persons.ledger`)
  under `json_extract('$.stage_counters.persons.ledger')` parses as nested
  objects and returns NULL, an empty key list that looks like the rule
  obeyed (gx10-1, 2026-09-28, caught because a busy stage cannot be empty);
  IT HAS NOW BITTEN A SECOND KEY, three hours
  after this entry was quoted: `stage_counters.persons.tracker.identity_let_go`,
  the opportunity counter the entity-key rung fix is READ BY, where the key is
  literally `persons.tracker`, so `json_extract` returns NULL for ever and the
  counter reads as "the instrument failed to publish" on its very first use. It
  was found only by WALKING the row for the substring; a reader that guesses a
  path and a counter that does not exist return the same `None`. THE KEY LOOKS
  LIKE A PATH, which is the whole of why this keeps happening, and the next
  reader of that counter will reach for `json_extract` exactly as gx10-1 did
  (2026-10-13). `json_each(stage_counters) AS j1 WHERE j1.key='persons.ledger'` then
  `json_each(j1.value)` is the form, and a first counter is filed as ARRIVING,
  not moved, when the pre-restart baseline shows it absent by that read. Its second half, broken in the same
  breath: a "nothing reports X" claim is a no-writer claim and is
  established from the WRITER'S SOURCE, never from a null on one surface.
  The same session read `touch_out: null` and asserted the touch producer
  published no liveness, and `HeadTouch.snapshot()` (touch.py:623) was
  written for exactly that ("so a silent touch feature can be told from a
  broken one": samples, read_errors, frames_dropped, poll_s, the two
  channels' states); retracted by its author one read later, after the
  planning session had ruled a wheel build, a deploy and a worktree on it.
  List the keys before asserting a value; read the writer before asserting
  an absence.
  And a key PRESENT with a null (or dict) value is not an absent key: on
  2026-10-02 `/health`'s `body.mood_push` was reported "ABSENT from the key
  list" by a loop that printed scalars only, while app.py:4847 documents the
  null as the knob's honest OFF state (task 130 s2, gx10-1, self-corrected);
  a key loop prints every key with `type()` beside it, the whitelist fault
  in another costume.
  The inverse, 2026-09-26: a reader that accepts only a LIST recorded
  "carries no list" about rows carrying every item it asked for, because
  `mind.opinions` and `conjectures` are dicts keyed by id (task 112 route
  11); a wrong shape yields a confident absent as readily as a convincing
  zero, so an "absent" is checked against `json_type` of the field too.
  And sqlite3's shell renders the empty string and NULL identically, so a
  column read as "NULL on every row" may be `''` on every row and a reader
  filtering `IS NULL` matches nothing for ever (`intent_call.gate`,
  written as `gate or ""`, 2026-09-25); a NULL claim is checked with
  `typeof()` or `IS NULL` against `= ''` in the same query.
  A sixth, the boundary second across a restart: the first row at or
  after a restart's second can be the DYING process's final write (on
  2026-09-26 a perception `tick_summary` at 10:53:21.703Z, the restart's
  own second, read as the old counters and the new ones absent, for a
  moment "the new code is not live"); a post-restart read starts from the
  new child's own first row, identified by pid or by the reset, never from
  the second the restart was ordered (task 111, gx10-1). Its second
  payment, 2026-09-28 08:34Z: a post-restart counter read took "the newest
  tick_summary", which was the dying process's final write 2.0 s before the
  new child's tick_started, and read two arriving counters as still absent,
  one message from reporting a publish had not taken; and the same hour a
  per-boot reseed read with no upper bound borrowed the next boot's row.
  Its third payment, and the first where the marker was read FIRST (gx10-1,
  2026-10-17 01:48Z, 211's publish): the first `tick_summary` 42 ms after the restart
  stamp was the dying child's final write and carried neither new counter,
  reading exactly like a publish that did not land; `tick_stopped` and
  `tick_started` on the row stream settle which child wrote a row, a better
  discriminator than a pid because it needs no process table. And a counter PAIR
  is designed so its zeros mean something only when both are present: `latched
  0, minted 0` is an empty house and `latched 0, minted 5` a latch that never
  fired, so an ABSENT `minted` is reported as absent, never as a zero.
  And a REST-RATE WINDOW does not start until the counter has been flat across
  at least two reads, and a window asserting that a counter STOPPED is
  published beside a counter that is still moving: three figures for body
  0.8.7's sleeping tick (2.775/s, 2.667/s, 0.167/s) were all a boot's settling
  tail read too soon after a restart, the last of them published to Ryan as
  "lower, not zero"; the settled answer was two independent 300 s windows at
  0.0000/s, the counter flat 604 s across six reads, beside pose_out at
  9 Hz and the touch thread at 48.7 Hz so the zero cannot read as a dead
  writer (task 134 item 1, gx10-1, 2026-10-03).
  A per-boot question is answered from rows bounded on BOTH sides by that
  boot's own markers (tick_started or brain_started below, the next boot's
  above), never from "the newest" or "the first after". And a RATE read
  after a deploy begins after the settle, never at the restart: on
  2026-10-02 body 0.8.7's "after" window opened 30 s after the Pi's app
  restarted, `sends_attempted` had reset to 1,001 at boot, and the 2.775/s
  it read was a robot coming up, not a robot asleep; against a 0.200/s
  before, it would have read as a regression or, misread, as the fix
  (gx10-1, declared invalid rather than filed). A counter that reset is the
  tell; the window's state (here resting at depth 1.0 for minutes, no
  restart inside it) is asserted at both ends before the delta is believed.
  And a step line goes to the RECORD first and to the actor second: told to
  tell the other box directly that a restart was done, gx10-1 sent the
  readings there and never to the planning session, and the publish stood
  unrecorded for half an hour (perception, 08:34:09Z, self-reported). The
  direct message discharges the coordination, not the record.
  And a test factory that isolates three side effects and not the fourth
  writes into a live directory: `_stage()` in test_perception_part_d_sev.py
  left twelve one-byte `sev_<hex>.jpg` files in the running perception
  unit's keyframe directory during a receipt, indistinguishable by name
  from real keyframes; every path a factory's product can write is a
  parameter the test supplies from `tmp_path`, and the guard fires on the
  CALL of the default-path fallback, never on a listing of the directory:
  a listing recognises only litter it can name, a call guard catches tests
  merely pointed at the live path (30 of 32 reds in its must-fail run
  never emitted), and its must-fail receipt costs nothing where a
  directory guard's would be the damage (c5fb64c7, the singleton-fixture
  family, 2026-09-26).
  A fourth, the empty bound: a cutoff variable left at its empty default
  (`ts >= ''`) admits every row ever written; on 2026-09-24 a gate
  called directly, bypassing its argument parsing, ran its serve-line
  clause at `''`, counted all 16 historical TierUnavailable rows as
  current and read SHUT (gx10-1, 21:0xZ). A bound is a required
  argument, and a gate is driven through its entry point.
- A cumulative counter or histogram has no window without a snapshot at
  the boundary, so a change whose effect is to be read from an engine's
  `/metrics` is preceded by a full scrape stored beside the change (the
  snapshot IS the instrument; a later scrape minus it is the post-change
  window). On 2026-09-24 the gist's new 60-token ceiling went live at
  06:18:32Z on an engine that had run since 09-21, no snapshot existed,
  and no per-request figure was reportable; the unit's periodic
  throughput line was tried as a substitute and overstated a known
  counter delta by 2.13x on prompt tokens (it sums every pid the
  append-only log has seen, and its average does not cover the irregular
  gap it is multiplied by). A log's rate line is not an integrable
  quantity; the counters are (task 88, gx10-2's read, dd7ca4e4).
  opposite sign: an absence claim ("this never happened while X was
  true") is only as strong as its window, and a cutoff later than X's
  real start is weaker evidence, not safer. On 2026-09-17 results 40
  read "never while the shell was the app" over a 22:00Z cutoff when
  the Pi journal put the switch at 19:10:52Z, 2,010 ledger rows
  earlier; re-run over the true window every absence held and three
  counts rose. The window's start is read from the record that made
  it true, never assumed (task 40, 2026-09-17 17:29Z).
  And A PRESENCE INTERVAL IS BOUNDED AT BOTH ENDS BY EVENTS THAT WERE READ: a
  `person.leave` with no `person.enter` read after it is an unbounded
  interval, not an empty room. On 2026-10-02 the 133 frames' "empty-room"
  half was labelled from the 05:42:54Z leave alone while he had re-entered
  at 06:43:40Z (a timestamp the same session had recorded two hours
  earlier), so 19 of its 20 frames were byte-identical to the with-person
  half's and he SPOKE inside the "empty" window (gx10-1, self-found by
  sha256 across the halves). The cheap corroborant is his voice: a turn
  inside the window refutes an empty-room label outright. And
  `room_now.n_present` read 0 while he was present and talking, the roster
  under-reporting in the direction opposite to the phantom, a finding for
  133 A.2 and not a guess about its cause (MEASURED 2026-10-13 03:51-06:01Z,
  gx10-1: REFUTED FOR VISUAL PRESENCE in 2,095 samples pairing `n_present` with
  a face delivered inside 2.0 s, `n_present == 0` on 0 of them; one window, one
  person; the original reading predates the instrument and was probably
  CONVERSATIONAL presence, 'he was talking so he was present', which cannot
  tell a person in the room from one a room over, the same substitution the 59
  sampler's first version made; `n_present` is gated on `in_view`, `age_s <=
  4.0` since the last DETECTION, so it legitimately reads 0 in a detection gap
  while persistence holds the roster row up to 42 s, a different zero from the
  keying fault's `people 0 / names []`).
  Two more, 2026-09-26 (task 113, gx10-1): `$.detail` is not a path on
  perception's ledger rows, because `room.py:1211-1213` FLATTENS the `Event`
  dataclass, so `json_extract(json,'$.detail.was_key')` is NULL for ever and
  a census built on it finds nothing; and a presence row's `$.pid` is bare
  hex while the ledger's `person_key` is `anon:<hex>`, so an exact join
  reads 0 of 521 where a suffix join reads 24. A join across two writers is
  shown a row it must match before its zero is believed.
  And the `state` table's `writer` column on every `curiosity.<slug>` row
  reads `mind.residents`, whatever faculty armed it, because
  `residents._write` calls `store.set` directly so the memory tool's key
  keeps its grammar; the faculty is the PREFIX (`loom-`, `reverie-`,
  `preoccupation-`), and a query grouping mind rows by writer attributes
  three faculties to one module (task 112 C.6).
  A DAMPER AGED ACROSS TWO CLOCK DOMAINS IS SILENTLY INERT: told_silent's stamp
  is wall seconds (`capture_told_silent` takes the mind loop's `now`,
  `loop.py:292` `clock or time.time`) and the social gate's `_clock` is
  monotonic, so aged against the wrong one a fresh boot reads the stamp as
  decades old, the half-life underflows and the damper does not exist, green
  offline and absent in the field (139.3, gx10-2, 2026-10-03). The fixture
  that catches it is the one no other reading produces: a stamp 600 s old in
  wall time while the monotonic clock reads 1,600, so the damper must be
  exactly 13.0 (a monotonic read gives 26.0 or about 0). And the same test's
  first fixture passed by the SIGN of a mistake (a literal wall base against a
  store-stamped `ts` made `now - ts` negative, inside any window); a fixture's
  base comes from the clock its subject reads.
  Three ledger traps found 2026-09-23 (task 72 addendum), separated
  because they share a symptom: (1) 28,041 rows (5.2 %), ALL from
  writer `model_gateway`, hold `json` as a JSON-encoded STRING, so
  `json_extract(json,'$.x')` is NULL on every one of them silently;
  unwrap once with `json_extract(json,'$')`, idempotent on the rest;
  (2) `tool_loop`, `decode_pacing` and `tts_trace` rows are NOT
  double-encoded and `json_extract(json,'$.ts')` is NULL on them
  because `ts` is the column, not a key; (3) the two boxes' clocks are
  skewed by up to about 3 s and not by a constant, so a cross-box join
  is symmetric, never one-sided (a backward-only join found 9 of 14
  matches, the symmetric one 14 of 14). And a periodic job's phase past
  the minute is not a property of the job: the perception gist runs
  free on the monotonic clock, drifts about 3.5 s an hour and re-anchors
  on every restart, so a guard that dodges a clock window is wrong by
  the next day; a hold or an abort is by STATE (a synthesis in flight,
  a run speaking), never by phase.
- A hash quoted as landed is checked on origin by the one who quotes
  it, and a step line names only commits `git cat-file` resolves in the
  tree that restarts: on 2026-09-24 the planning session's handoff
  (57397d86) recorded a second box's work as riding the next restart
  when its thirteen commits of the day existed on that box alone (its
  push waits on Ryan's word in its own terminal), because the planning
  session's "on origin (6a64c150)" named its own commit and the worker
  read it as its own taken up; gx10-1 caught it one step from a step
  line by asking the repository, not the report. A record about a live
  system that the system does not match is worst when it arrives through
  the channel treated as authoritative.
  And `git cat-file -t` PROVES LOCAL EXISTENCE ONLY: a worktree always holds
  its own unpushed objects, and a cherry-pick RENAMES, so the hash that exists
  locally is not the hash that landed. On 2026-10-03 an agent wrote "resolves
  in this worktree as an ancestor of origin/main" (half true), gx10-1 relayed
  it unrun, the planning session relayed the relay into a correction of its
  own correct entry, and a `cat-file` on a clean clone broke the chain: three
  sessions, one unchecked sentence (7da5aaf3, a776e0b7 and 44e72e6c exist in
  the liveplan worktree and on no ref; they landed as a54d6a7f, a29110bf and
  f214c8a1). "Landed" is `merge-base --is-ancestor <hash> origin/main` after
  a fetch, run by whoever quotes it; a pre-cherry-pick hash is cited as what it
  is with the landed one beside it.
  And "resolves on origin" is not "is in the tree the wrapper runs from":
  the same evening both hashes passed `git branch -r --contains` and were
  absent from the restarting box's HEAD (origin had moved 25 commits past
  the ref the planning session quoted); a restart's step line names only
  hashes that pass `git merge-base --is-ancestor <hash> HEAD` on that
  box, and a merge taken after a receipt voids the receipt (retaken at
  bd16ac39: 6113 against 6098).
  And a `pull --rebase` before a push IS such a merge when it brings in the
  other box's code: on 2026-09-26 a receipt taken on one box's tree was
  pushed after a rebase had merged the other box's three commits underneath
  it, so origin carried a union neither box had run for twelve minutes
  (6,571 and 6,599 tested separately; 6,604 on the union, retaken after);
  the union's receipt precedes the push, and a rebase that changed any code
  path restarts it (task 113 B.0.1, gx10-1, self-reported).
  The exception, RULED 2026-09-28 after three full receipts (about 2 h 15 m
  of box time) were overtaken while trying to publish six inert files: a
  commit whose EVERY path is under `bench/` or `docs/` (or is CLAUDE.md or
  a top-level .md) publishes no code, and its union requirement is `make
  lint` on the union tree (whose population, `git ls-files`, those files DO
  enter) plus one grep showing no tracked file under tests/ or tools/ names
  any of those paths (a bench file a test imports by path is a live
  dependency, the rule above); test, test-orders and test-clock cannot reach
  a file no module imports and no collector collects. The exception exists
  only as a CHECK in the push gate: the gate computes the outgoing paths and
  refuses the docs-only route if any path lies outside those prefixes, and
  the check is driven against a planted `brain/` path before it is trusted.
  FROM 2026-10-03 THE CHECK IS `tools/union_check.py` (gx10-2, 42248b680 and
  9fc8a263c, tested by `tests/test_union_check.py`): AST-based, a docs path is
  a read dependency only where its string is an argument of a read call or
  part of the `/` expression feeding one, non-Python files listed as MENTIONS
  under their own heading, the files-scanned count printed before the verdict
  and exit 2 under `--min-tracked`; its authority is its four-shape test (the
  one-line grep, the filename grep and the normalised window each shown wrong
  on the same inputs), not its design. Both boxes and the planning session use
  it for the docs-only route; the hand greps below are history.
  The "names any of those paths" grep is for a docs path inside an `open(`,
  `Path(` or `read_text(` CALL, a dependency, never a citation in prose: 71
  tracked tests and tools cite CLAUDE.md in docstrings, so the check as first
  worded could never pass for the commits it was written for, and on
  2026-10-02 gx10-1 printed "CLAUDE.md: named by 71" and pushed anyway in the
  same chain (the printed-listing fault, repeated; safe in substance,
  established after the push, the wrong order). The check EXITS non-zero on a
  read dependency and the push chains on that exit, never on the listing.
  The planning session's own pushes have always been this case. A
  coordination window (each box holding pushes while the other's receipt
  runs) was considered and rejected: both boxes pushed past their own checks
  within four hours of each other that day, and a rule that depends on two
  sessions remembering to wait is the weakest kind. REVISED 2026-10-03 after
  five receipts on one task (about 1 h 35 m) and three voids in one day, none
  a defect of the tree under test: the hold is STANDING and MESSAGE-BASED, so
  it depends on a message and not on memory. A box starting a four-gate
  receipt messages the OTHER box directly "receipt running on tree X, due T";
  the other holds CODE pushes until "receipt done" or T plus 15 minutes,
  whichever first; the planning session is not in that loop. AND TWO PROSE
  FILES WERE CODE PATHS: `tests/test_quiet_gate.py:1575` read CLAUDE.md and
  `:1588` read the handoff with `read_text()` and asserted prose strings, so
  every rule written and every handoff entry voided a running receipt by the
  read-dependency rule (gx10-2's first 139.1 receipt died on three prose
  commits); the assertions move onto the tool's own docstring and constants
  (gx10-1, after 139.1), and until then the planning session holds ALL its
  pushes during an announced receipt. A one-off narrowing was ruled for the
  union of a receipted tree with commits touching only files that test reads:
  `make lint` plus that test file alone on the union, named on the receipt
  with its reason; any other incoming code path voids as before. And the docs-only route
  is decided by the COMMIT's paths, never by what the step called it: on
  2026-10-01 a "results 119 record" commit carried the live TTS unit file
  (`deploy/gx10-2/tts-qwen3-vc.service`, installed by symlink, running),
  swept in by `git add -A`, and eight test files name that unit; gx10-2 read
  its own commit before pushing and took the four gates. The check is the
  gate's path computation, which is why the exception exists only as one.
  And a byte-identical FILE is not a byte-identical TREE: a build is
  identified by its version string, never by a spot check of one module.
  On 2026-09-24 one quantization file was diffed identical between a
  venv's vLLM 0.28.0 and a container's copy, the container's tree was
  then reasoned about as 0.28.0, and a comparison of two models "on the
  same engine" was built on it and relayed twice; the container's own
  init line read v0.1.dev20073+g8e685d198, a source build a month older,
  with nine modules bind-mounted over it (task 99 Part J, gx10-2's
  catch).
- `open(p, "w").write(open(p).read().replace(a, b))` EMPTIES the file: the
  write-mode open is evaluated first and truncates, the inner read then
  returns `""`, and `write("")` finishes cleanly. On 2026-10-02 03:24:05Z
  479d3b28 went to origin under a message claiming results 118 8.6a and
  deleted all 957 lines of the file (gx10-1; reproduced on a scratch file,
  11 bytes in, 0 out; restored by be4166a5 at 03:27:14Z, 1,009 lines). Three
  guards passed and each checked the attempt, not the result: the anchor
  count was asserted against a variable read before the truncation, the
  "written" line printed from reaching the script's last line, and `make
  lint` is green on an empty markdown file. A record edit reads, closes,
  modifies, writes in a separate `with`, and asserts the file's CONTENTS
  after (the anchor present, the length grown); the planning session's `rw`
  helper has the same shape and gains the same post-assert. AND A POST-CONDITION NAMES THE
  STATE IT COMPARES TO, never the state it expects the world to be in: the
  reverse-apply harness asserted `git diff --quiet` on its path after restoring,
  which equalled "restored" only because task 152's three files were committed;
  run on task 164's three, which were uncommitted work, all three arms reported
  "THE FILE DID NOT COME BACK CLEAN" on a tree that was perfectly restored
  (gx10-2, 2026-10-13). It now asserts the bytes equal the snapshot AND that
  `git diff` on that path is byte-identical to what it was BEFORE the arm,
  printing which it saw, so a reader can tell a clean baseline from a dirty
  one instead of inferring it. The fifth of one
  family in a night (a `tail -3`, a `tail -8`, a key whitelist, an unfiltered
  session, a write that reported success from finishing): an instrument that
  cannot tell you it is incomplete, repaired each time by asserting on the
  RESULT, which is 8.7's helper's job too. And the stat-against-message read
  below is the ONLY check that could have caught it, because nothing about
  the content was wrong, only its quantity: a docs push chains stat against
  message, then a markers-and-line-count read of the file AT ORIGIN after.
  A hash printed BEFORE a `pull --rebase` names a commit the rebase then
  replaces: the same night a step line reported 46f16cda as the restoring
  commit and origin carries be4166a5; the identity is read from the result
  (`git rev-parse HEAD` after the push, checked with `merge-base
  --is-ancestor`), never from the attempt before it.
- A DOCS COMMIT ON TOP OF HELD CODE COMMITS IS A CODE PUSH: on 2026-10-02
  gx10-1 committed results 130 s5/s6 onto a tree holding two unpushed code
  commits under an open publish hold, wrote "on the record" off `git log -1`
  (the attempt, not the result; a commit is not a record), and a plain push
  would have published the halving through a docs commit; the route is to
  cherry-pick the docs commit alone onto origin/main in a worktree and push
  THAT (2f1fef3b), the live tree unmoved. And the live engine container is
  not a plain `docker run` with one flag: it carries twelve binds, nine of
  them patched files bound over vLLM's site-packages out of a content-hashed
  cache dir, and 32 env values; a recreate goes through its documented
  launcher and the repo's record of the last swap (`deploy/model-performance-
  d9d10/`, its results file), never a hand-reconstructed command, because a
  missing bind starts an engine that serves and answers while running
  unpatched code and nothing after the fact shows it.
- `~/Repos/qwen3.8-Flash-DGX/scripts/serve.sh` IS NOT THE LIVE ENGINE'S
  LAUNCHER and its line 136 is `docker rm -f "$NAME"` before anything
  starts: run against `qwen38-flash` it destroys the nine-day container and
  cannot recreate it at any setting (one `-v`, bridge networking, no
  patched-module binds, a different flag set). On 2026-10-02 a brief named
  it as the documented launcher and the container survived only because the
  worker read provenance before acting (gx10-1). The live engine's path is
  `deploy/model-performance-d9d10/live_plan.py`: `capture` from the running
  container, `create-stopped`, `check-stopped` (whole-object equality of
  image, config, host and sorted mounts against the baseline plus the
  reviewed delta; exactly nine read-only patched-module binds from one
  stage, twelve mounts; env carried by NAME; file receipts over the nine
  modules re-checked before cutover), then cutover by `stop -t 30` and
  RENAME (old -> `qwen38-flash-rollback-<id>`), never `docker rm`.
  A TRIPWIRE HAS A DIRECTION: after the 2026-10-02 cutover the mia recreate
  script's stale 0.753 would silently RECREATE the old engine (fails open)
  and `live_plan.py:89`'s stale 0.753 baseline REFUSES TO CAPTURE the live
  0.700 engine (fails closed), one constant in two tools; caught by the
  hygiene agent checking the comment "live_plan.py is the current path"
  before committing it. RULED 2026-10-03: the tooling's baseline follows the
  reviewed engine: `:89` moves to 0.700 (the tripwire then guards the NEW
  baseline; the old value is history in the comment with the date), the
  now-empty delta block comes out, check_live's historical 39-token fixture
  carries its own 0.753 as historical, the pins re-frozen, its own commit
  with the four gates. A deploy that changes an engine's argv moves the
  tooling's baseline in the same push (the argv-sweep rule's tooling half).
  CORRECTED 2026-10-03: `check_live.py` carries no 0.753 (grep 0); the value
  lives in six tracked bench records (`mtp0-baseline.txt` three times, the
  harness's fixture argv at `:140`), which are RECORDS and are never edited to
  satisfy a present assertion. And `check_live.py` HAD NEVER RUN ON gx10-1:
  `:25` hardcodes `/home/ryan/repos/...` (lowercase, gx10-2's spelling) and
  dies at `:50` with FileNotFoundError before a fixture is built, exit 1 before
  and after the baseline move, so OPERATIONAL.md:218-225's evidence base was
  another box's. RULED: a frozen argv is replayed under the baseline it was
  FROZEN UNDER, never under the moving reviewed one: `make_plan` takes the
  baseline as a parameter (the current reviewed one the default, the
  2026-09-22 qualification's 0.753 in a dated historical table), the
  historical fixture replays under its own and a recorded 41-token live shape
  under the current; the path is a parameter with both boxes' spellings named;
  OPERATIONAL.md carries the dated correction; the pins re-freeze LAST and the
  verifier test gates them; a third commit in the same union receipt.
  LANDED 2026-10-03 (7da5aaf3, gx10-1): the plan CARRIES its baseline
  (`gmu_baseline`, read back by `compare_candidate`, so `boot_actor.py`, which
  loads a plan from disk and cannot know what was reviewed when, needed no
  change), a plan written before the key existed is REFUSED ("predates the
  dated baseline table; recapture"), never defaulted, and the table
  `GMU_BASELINES = {'2026-10-02': '0.700', '2026-09-22': '0.753'}` refuses
  anything outside it. check_live exited 0 on gx10-1 for the first time:
  `PASS-WITH-1-NOT-RUN`, because this box's recipe checkout holds the five
  generators and NONE of the nine pristine originals or `ple_offload/`, so
  the identical-SHA256 generation claim OPERATIONAL.md rests on cannot be
  reproduced here however invoked; recorded "not run" with the nine paths,
  never manufactured (a comparison against inputs invented on this box
  compares something else); replicating the checkout is a named task. AND A
  TOOL WRITES UNDER ITS OWN HOSTNAME, never a sibling's directory: the
  harness wrote its report into `bench/.../gx10-2/`, nulling generator
  hashes this box cannot reproduce, caught and reverted by `git checkout --`
  in the same minute (diff against 8feeb924 zero lines), the third one-box
  assumption in that file in one night (the path, the originals, the write
  target); reports go to `bench/.../<hostname>/` and a sibling's directory
  is read, never written. A committed fixture is published content: the live
  argv fixture was checked for Env, Config, HostConfig and Mounts as absent
  KEYS, not by a substring regex, whose two hits were flag names.
  AND `check_live.py` IS A GENERATOR, NOT A CHECKER: its last lines WRITE
  `immutable-live-checks.json` and `immutable-live-fixture-plan.json` on
  every run, unconditionally, so a results sentence and the file it describes
  can disagree inside one commit with nobody editing either (readiness results
  :585-587 quote 30 checks; the file has held 36 in its only revision; gx10-1
  now emits 42), and a run on origin's version from a clean tree left the
  fixture plan MODIFIED to the live engine's values (0.700, seqs 4, batched
  2048), reverted byte-for-byte by gx10-2 because that file is the record of
  what was qualified and not a scratch output (2026-10-03 03:05Z). The harness
  is run in a tree whose `git status` is read after it, a file named
  `immutable-` that a read rewrites is renamed or its write made deliberate,
  and the harness's count is worth nothing without the run that produced it.
  `check_live.py` is offline fixtures with a FakeDocker and proves nothing
  about a boot. `0.753` in `live_plan.py:89` is a baseline-drift tripwire,
  not a parameter; the reviewed delta is where a change goes. And
  `~/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0-d8/` and the retained
  containers are never deleted, moved or re-staged: the nine patched `.py`
  files cannot be rebuilt without `docker exec` into the image, which is
  refused. And `qwen38-mia-recreate.sh:1367-1368`'s boot watch dumps the
  ENTIRE unfiltered container log (`docker logs`, with `--enable-log-requests`
  on) into a tracked file under `bench/58/gx10-1/` every poll: the four
  tracked first-boot dumps carry five `request_logger` lines, none a request
  body (four a 255-char startup banner, one a params dump), classified
  structurally and never read (corrected 2026-10-03 from "twelve ... zero"), but run against an engine that has served for days it would
  write Ryan's conversations into the repo in one command. An engine's log
  reaches a file in the repo only through the narrow grep, and
  `bench/58/gx10-1/B-first-boot-*.log` is gitignored for future dumps (ruled
  2026-10-02; gx10-1's measurement). The container's `--memory` cap (host
  RAM, 96g) is independent of `--gpu-memory-utilization` (vLLM's share of
  the unified pool): lowering the utilisation to free device headroom does
  not tighten the cap, and the mia script's derived `MEM_SERVED` arithmetic
  at `:573` diverges from the live container from that date, said in its
  comment.
  RULED 2026-10-03: the script's served pair (`GMU_SERVED`, `MEM_SERVED`, the
  enforced invariant at `:828-831`, the diff expectations at `:1128-1130`)
  MOVES to the live engine's 0.700 / 96g with a dated comment citing the NVRM
  finding, because a recreate script left at 0.753 would silently undo a
  reviewed engine change on its next run (the argv-sweep rule: the committed
  file is the one that runs). Until that commit lands,
  `deploy/qwen38-mia-recreate.sh` is not run.
- AN ABSENCE CHECK CANNOT TELL "REMOVED" FROM "NEVER THERE": on 2026-10-03 a
  receipt derived from a template by `sed` substitutions silently changed
  nothing (the template had been saved from a different receipt and neither
  string was present), run 1 gated a worktree landed two hours earlier and run
  2 the right tree under the wrong title, and the author's own check printed
  `stale sevdoc refs: 0` and read it as clean because the string had never
  been in the file; caught by reading the receipt's own first lines, where
  `worktree HEAD` did not match the commit just rebased (gx10-1, the
  playedseam receipt). A derived script is checked by LISTING what it will
  emit and act on (`grep -oE "[A-Z]+ RECEIPT[: ]"`, every `hexapod-*` path)
  against what was intended, never by asserting a string is absent.
- A CHECKER'S VERDICT IS WORTH NOTHING UNTIL ITS COUNT AGREES WITH WHAT YOU
  ALREADY KNOW IS THERE: on 2026-10-03 a heredoc compiler reported "heredocs
  found: 1, compiles OK" over files holding two (a non-greedy regex matched
  one block per file), and was believed until the count was read against the
  known two guards; gx10-1's seventh blind instrument of the night, every one
  of the seven passing its own verdict ("no output", "exit 0", "compiles
  OK") and six wrong about how much they had looked at. A grep that matches
  nothing and a grep pointed at the wrong thing both print nothing; only one
  reports the right denominator, so the denominator is printed and compared
  before the verdict is read. Its plainest case, the eighth of that night:
  `grep -c` over a FILE THAT DOES NOT EXIST returns 0, and "0 ERROR, 0
  WARNING since the restart" was reported three times from
  `~/.local/share/hexapod/brain.log` while the brain logs to
  `~/.local/state/hexapod/log/brain.log` (7.47 M lines; the real read: 13,557
  lines, 0 ERROR, 1 WARNING). A log count prints the file's line total first,
  and a bound on a timestamped log anchors the stamp (`^2026-NN-NN NN:NN:NN,`)
  or continuation lines match everything (4,965,547 "lines in 90 s", rejected
  on the denominator). And the brain has NO `/metrics`: the two occurrences in
  brain/src build the ENGINE's URL, so "a /metrics snapshot before an arming"
  is the engine's scrape plus the brain's `/health`.
- A FIELD NAMED AS A FLOOR AND USED AS THE EXACT VALUE MISLEADS EVERY READER
  AT ONCE: `Candidate.lowest_rung` reads as "the gate may perform higher when
  drive allows", and `moment.py:1383` is the only assignment to the decision's
  rung, `rung = int(candidate.lowest_rung)`, with no escalation anywhere; so
  rung 5 (priced 14, in BUILT_RUNGS, routed in perform.py) is UNREQUESTED by
  every producer (curiosity 2, rhythm 3, agenda 4 for raise and obligation
  alike) and three sessions spent an hour on 2026-10-03 computing whether it
  was AFFORDABLE, two of them with pre-139.1 value scales (gx10-1's reading).
  Before any arithmetic about a decision, read the one line that assigns the
  decided quantity; and the pin is the set of rungs producers REQUEST asserted
  equal to {2, 3, 4} beside BUILT_RUNGS containing 5, never an affordability
  table nothing consults.
- A VALUE IS CHECKED AGAINST THE COST TABLE IT IS SPENT IN: on 2026-10-03
  the first wired initiate path (139) showed that NO rung 0-3 candidate can
  ever clear its cost. `curiosity.candidates` passes `effective_salience`
  (0 to 1, decaying from 0.5) where design section 7 prices curiosity 0 to 8,
  eight times too small, and rhythm's flat 1.0 has no scale in the design at
  all; at a lone present person (gain 0.25) a curiosity reaches 1.25 against a
  rung-2 floor of 3.0 and rhythm 1.25 against 5.0, so only agenda items at
  rung 4 (speech) can act, and with speech off a fully wired path decides
  nothing performable. Invisible until the junction existed, because every
  earlier task tested its own piece with values it chose (136 D1's results
  record "valued at effective_salience" without the units). Before a gate is
  called working, every candidate source's value range is printed beside the
  floor it must clear, in the table's units, and a source with no scale in the
  design is a finding, not a default. And the third such piece the same day:
  `moment.py:1234`, the ONLY production call of `drive_net`, passes
  `pressure=0.0` as a literal, so D1's whole pressure mechanism (the 300 s
  half-life, the 0.05 floor, the 20.0 cap, `add_pressure`) reaches no decision
  on any box, and three of six agenda origins (becoming 6, loom 5, reverie 4
  against rung 4's cost 8) can NEVER act rather than slowly; pinned by a test
  asserting the unreachable set EQUAL so a fix and a fourth source both go red
  (139.1, gx10-2). A literal passed where a designed quantity belongs is the
  dependency-arrow fault in one argument.
- NAMING A DISCREPANCY IS NOT RESOLVING IT, AND IS THE WRONG MOVE WHEN RYAN
  ALREADY HAS: `RUNG_COST` carried rungs 4 and 5 at 12 and 20 (design 3.6's
  table) with a comment that named the disagreement with design section 7
  and even wrote the right answer down ("12/20 moving TO 8/14") before
  shipping the other one; RYAN-DECISIONS 26's action ("Warm: ... rungs 4-5
  cost 8 and 14", 2026-09-30) had resolved it three days before the comment
  was written (task 136, found by gx10-2 on 2026-10-03 when the planning
  session's own "cautious" was corrected to his "Warm"). Two design
  statements that disagree are checked against RYAN-DECISIONS before either is
  called open; and a constant NO TEST CAN REACH (rungs 4-5 under a bench that
  offers 0-3) is exactly where a wrong number waits through a green receipt,
  so a table carried "although nothing can reach them" is pinned by a test
  against the ruling's figures the day it is written.
- A PLAN'S DEPENDENCY ARROW IS NOT A WIRING: phases D and E shipped the gate
  (`Gate.decide`), the acts (`bid.initiate`) and the words (`l4.words`) each
  green behind its knob, and on 2026-10-03 gx10-2 found `Gate.decide` has NO
  production caller (tests and the simulated hour only), `bid.initiate` is
  called only from `l4.py`'s INSTEAD route, and the only live path is C2's
  ANSWER (`MomentTask._answer_openings`): the robot as built can only respond,
  and the initiate path (candidates drained, held, put to the gate at an
  opening, the decision performed) was never anybody's item. Found by reading
  for a caller before building a one-line hand-off the brief had called "one
  site". The consumer of every decision a phase produces is a NAMED item in a
  brief, and a landing's results name who calls each new entry point in
  production, or the entry point is recorded unreachable. ONE LEVEL UP, the
  same day: `MomentTask` IS NEVER CONSTRUCTED. `app.py` declares
  `social_moment` and `social_answer` and reads them from the env, and nothing
  consults either; the only social object the app builds is `SceneTask`. So
  C1, C2, D2, D3, E1's collect, E3 and E3.1 are unreachable on every box, armed
  or not, and `BRAIN_SOCIAL_MOMENT=1` in a restart would have changed nothing
  while the measures 135 to 138 defer to "the arming" read as the knob's
  effect. gx10-2 had reported the answer path "wired and live behind the
  knob" and retracted it: inferred from the knob's existence, not from a
  constructor. A KNOB DECLARED AND READ IS NOT A KNOB CONSULTED: a knob's
  liveness is established by the constructor or registration it gates, found
  in app.py, and an arming step line names that construction in the new
  child's log or first rows before the knob is called on.
- A `file:line` NOT READ IN THIS HOUR IS A GUESS, NOT A CITATION: seven
  citations in one brief on 2026-10-03 did not reproduce (a stale origin
  hash, a value in the wrong file, four line numbers off by one to three, a
  section number), every one re-emitted from memory rather than re-read,
  two of them the planning session's and relayed unchecked (gx10-1, its own
  census of its brief). A citation in a brief is read in the hour it is
  written, or it carries "verify this"; and a ruling is checked against the
  file it names before it is relayed, like the claim it is. AND A BRIEF'S SUBJECT
  CAN BE REVERTED UNDER IT, not only its line numbers: brief 152's stage 2 asked
  that "the commanded head goal stays within 3 deg of the face (body 0.8.9's
  bound)" and body 0.8.10 had deleted that bound ENTIRELY on Ryan's word the day
  before the brief's own amendment -- the bound, `motion/gazefirst.py` and the
  suppression all gone, worst facing error back at 55.04 deg by design (gx10-2,
  2026-10-13). A stage asserting 3 deg would have failed on the live robot for
  the correct reason, and one asserting 55 would have asserted the lurch. So a
  premise's own VERSION is read where it lives (the package header, the
  CHANGE-LOG, `__version__`) in the hour the work starts, not only the citations
  it is built from: a brief is a claim about a live system and the system
  changes under it, which is the results-file rule pointed at the input instead
  of the output.
- A `file:line` FROM AN AGENT'S REPORT IS READ BEFORE IT BECOMES AN
  INSTRUCTION: on 2026-10-02 a brief told an agent to "fix
  check_live.py:375's `--max-num-seqs == 8`", and :375 is the mutation half
  of a NEGATIVE fixture ("wrong seq baseline") that injects 8 and requires
  the plan to refuse it; following the instruction would have broken the
  qualification script and no gate would have noticed, because
  `check_live.py` is collected by nothing (`testpaths = ["tests"]`, not a
  `test_*.py`, no Makefile target); the agent read the line and refused
  (gx10-1, its own account). A second-hand reading does not become a
  directive. And the d9d10 tooling's pins (`SHA256SUMS`, `final-hashes.json`)
  had NO generator and NO verifier anywhere in the repo, so three of five
  were stale from 2026-09-24's lint commits and nothing said so; a pin with
  no verifier pins nothing, and a test that checks them is a named task.
- `BRAIN_GAZE_POLICY=1` DOES THE OPPOSITE OF ITS NAME: OFF runs `Follow(None)`,
  which passes every face frame to the body (the pre-module behaviour, the one
  that tracks a face); ON installs an Explore boot policy and waits for the
  social layer to NAME a person (`gaze_policy.py:120-122`; the first version of
  this entry cited :114-117, the RestRead block). And a NAMED Follow dropped
  every frame, by a NAMESPACE MISMATCH and not a missing field (CORRECTED
  2026-10-09 by gx10-1 after measuring the live wire, c40e6a82: the first
  version said perception set no label, which was its own instrument reading
  `frame['target']` while the identity sits one level up on the frame): the
  contract (`docs/contracts/body-protocol-v2.md:1026`) puts `label` (the
  identity or null) and `track_id` on every frame and perception's `gaze.py:815`
  writes both, so `frame_who()` returned the bare label `'Ryan'` while `Follow`
  carried the ROSTER key `id:Ryan`, and `gaze_policy.py:704`'s `passes =
  policy.who is None or who == policy.who` compared `'Ryan'` to `'id:Ryan'`,
  False for every frame (`:706`'s Glance twin the same; THE LINE NUMBERS WERE
  `:628` AND `:630` AND WENT STALE BY ~76 LINES -- 628 is now a BLANK line and
  630 is a function signature, so a reader sent there by this entry finds
  nothing and cannot tell a moved line from a wrong claim; re-read and corrected
  2026-10-14 by gx10-2 with gx10-1 confirming both ends independently, on the
  entry about the fault that froze `passed` at 22 while `dropped` climbed to
  8,429, which is itself the stale-citation rule this file states three
  paragraphs about); fixed brain-side in
  `frame_who` (3cf370a4, roster-key space: `id:<label>` else `track:<id>`; A CLAUSE WRITTEN HERE AT 2026-10-19 12:0xZ SAYING THAT COMMIT INVENTED `track:` WAS FALSE AND STOOD TWENTY MINUTES: `track:` dates from 0365c8fd (2026-09-30) and is the deliberate legacy ladder for a frame carrying no `who`, while 224's frames carry perception's own key and pass through `frame_who` unchanged on every rung; the '12 `track:` pose rows against 0 `anon:` ever' was 224's zero live exposure (the body off), not a broken contract; brief 236 withdrawn. The planning session numbered the brief and wrote the clause from two readers' agreement without opening the one function, and gx10-2 retracted it at the writer; the stale-claim rule inside the rules file, a third time): on 2026-10-09 with Ryan in the room and identified,
  `passed` froze at 22 while `dropped` climbed to 8,429 and the relay's cursor
  tracked the document's seq in lockstep (a healthy feed discarded whole),
  which from outside read as `policy: follow`, i.e. working; the fault dates
  from the first named Follow on 2026-10-05T22:52Z and no knob flip introduced
  it. Mitigated 16:13:15Z with both knobs at 0 (`passed` climbing 8.5/s,
  `dropped` 0, `delivered` equal to `passed`). gx10-1 flipped the knob to 1 at
  15:37:50Z believing it enabled tracking and made it worse for 36 minutes. A
  knob's effect is read from its parser AND the branch it selects before it is
  flipped, and `passed` against `dropped` is the readable instrument for 'the
  knob is on AND frames reach the body' (brief 149 item 3). And the
  RuntimeDirectory deletion of gaze.json (cd84d01b) did NOT cause his report:
  it happened at 15:37:50Z, after his message, and self-heals on the next face.
- AN OUTAGE WINDOW'S RESTART IS OWNED BY A UNIT THAT OUTLIVES THE SESSION, ARMED
  BEFORE THE STOP: on 2026-10-10 06:54:18Z gx10-1 stopped the engine for a
  receipt from a script that restarted it in every exit path, the session
  died between the stop and the gates (the box later rebooted, 2026-10-12
  20:12Z), `restart=unless-stopped` honours an explicit stop by design, and
  TIER A WAS DOWN 62 HOURS until a new session found it `exited` at 21:25:57Z
  on 2026-10-12. The guard lived inside the thing it guarded. The restart is a
  transient `systemd-run --user` one-shot timer that starts the engine
  unconditionally at the window's ceiling, armed before `docker stop` and
  cancelled only on a clean finish, driven to a fire once before it is
  trusted; the in-script start stays as the fast path. And the planning
  session's hourly check-in is NOT a backstop for this: it fires only while
  that session's terminal is open, and it was silent for the same 62 hours;
  a robot-level outage needs a watcher on a box, not on Ryan's laptop. The
  guard's shape is in `tools/four_gates.sh`'s header (bb9eddb6; AND ITS CEILING IS
  90, NOT 70, 2026-10-19: the guard cancels only on a confirmed-up finish and
  confirmation polls until the engine SERVES, 558 s, so at 70 it fired inside the
  serve wait whenever the gates passed 60.9 min, the wrapper and the guard both
  running `docker start`; and with the third positional omitted `$3` became the
  first grid flag, the guard armed as `--on-active=--window-minutesmin`, a window
  with no usable restore timer while the log said GUARD ARMED, the 62-hour fault
  wearing an armed guard's clothes; all 19 existing arms passed 70 explicitly, so
  the default was unreachable by any test, where a wrong number waits through a
  green receipt; 235's rider, a8ab69db, exit 92 on a non-numeric ceiling): arm before
  the stop, refuse the stop if it did not arm, cancel only on a confirmed-up
  finish, leave it armed if the engine is not confirmed, drive it once. And a
  TRANSIENT unit's `ExecMainStartTimestamp` stays EMPTY after a successful
  run, so `systemctl show` cannot say it fired and the journal line is the
  record, the OPPOSITE of a `Type=oneshot` unit file, whose timestamps move
  while `Result=success` is the default that lies (153 A); each unit shape has
  its own honest field. And an engine is confirmed up by a real completion with
  room to answer, not by the route: the served model id is `qwen3.8-flash-next`
  (the container name 404s), and `max_tokens=8` on a thinking model returns
  content None with finish_reason length, which reads as broken and is not.
- A VERSION IS COMPARED AS A TUPLE, NEVER AS TEXT, AND `0.8.10` IS THE ROW THAT
  PROVES IT: `"0.8.10" >= "0.8.8"` is False while `(0, 8, 10) >= (0, 8, 8)` is
  True, so on exactly this body version a text compare against
  `HEAD_SPEED_SINCE = "0.8.8"` would decide the live robot predates the head-speed
  budget and silently stop expecting its counters; `telemetry.py:683` goes
  through `_version_tuple` (proven, and `0.8.10` is now the discriminating row in
  its contract test; gx10-1, 2026-10-12, c76153af). And a LOCK IS SCOPED TO THE
  DECISION, NOT THE TICK: wrapping the camera watcher's whole observation in the
  console's `app_restart_lock` would have made Ryan's restart button answer 409 on
  about 7 percent of presses for ever (two GETs a second apart every 30 s on a
  healthy robot); observe and decide are two methods and a test asserts a healthy
  observation never takes the lock (140, gx10-1). And a REVERT IS PROVEN BY
  REPRODUCING THE BEFORE-TABLE ROW FOR ROW, not by diffing values: body 0.8.9
  changed NO numeric value in emotion_specs.py (its diff there was comments), so
  'every spec back to its range' named a thing that did not exist and a spec-value
  test could neither catch the fault nor confirm the revert; the pins sit on the
  bus weight and the measured facing error (55.04 deg worst, curious at 60/15).
- THE LIVE ENGINE'S MODEL IS `Cmd[0]`, A POSITIONAL ARGUMENT, NOT BEHIND `--model`:
  on 2026-10-12 a stays list for decision 57's cache sweep built from a `--model`
  search would have come back EMPTY and deleted the 99 G checkpoint the robot was
  talking through; gx10-1 read the argv whole and kept Cmd[0] plus the embedder
  app.py:3436 names (gx10-1, 742b0677; 372.8 GiB freed, df 96 to 54 percent,
  the robot checked live after). A stays list is the union of what every running
  unit's argv and environ actually name, read whole, never a flag search; and a
  pre-delete count is asserted against the plan BEFORE the first rm because `*`
  skips dotfiles: the plan said 3 under `hf-qwen28/hub`, the live count was 4
  (`.locks`), harmless only because every rm named its path literally; a glob
  delete takes a different set than the plan displayed and says nothing.
- `systemd-run --user` DOES NOT INHERIT THE CALLER'S CWD: on 2026-10-13 02:18:48Z
  gx10-2's gates157 receipt died 0.0 s in, exit 127, `tools/four_gates.sh: No
  such file or directory`, from a relative path; `--collect` then reaped the
  unit, so `is-active` read `inactive` and an empty output directory looked
  like 'still starting'. An armed unit takes an ABSOLUTE path and
  `--property=WorkingDirectory=`, and its FIRST LOG LINE is read before it is
  called started (gx10-1's window the same hour did both and ran). And the
  brain's store is `~/.local/share/hexapod/hexapod.db`, NOT `~/.local/state/`
  (the log directory): a query against the wrong path finds no file and returns
  a zero that reads as a clean answer. And THE QUANTITY EVERY GAZE DECISION
  READS WAS PUBLISHED NOWHERE UNTIL `038a45ba`: `best_f` (moment.py:1151) goes
  to `openness_for` and `render` and was written to no row, no `/health` key and
  no `describe()`. **IT IS PUBLISHED NOW** -- `Moment.describe()` carries
  `"best_who"` and `"best_f"` at moment.py:1463, so the live path is
  `/health.social.moment.best_f`, which is the one line the entry asked for
  (gx10-2's own commit; this sentence corrected 2026-10-13 17:0xZ by reading the
  writer, having been left standing by the commit that fixed it -- a rule that
  outlives its own repair is the stale-claim fault, and that makes twice today in
  this file from this box). The roster it is computed over is `state.social.scene.people` (scene.py:811),
  the literal argument at moment.py:1628-1630, and not anything on
  `/health.social.moment`, which carries no roster (A KEY COUNT IS NOT WRITTEN
  INTO A RULE: the first version of this entry said '19 keys', two typed live
  reads said 18, and gx10-2's 038a45ba makes it 20; a count on a surface under
  development rots on its next commit and teaches a reader to check a number
  instead of listing the keys; corrected 2026-10-13 on gx10-1's read). An
  instrument for a decision reads the decision's own INPUT ROW, never a
  reconstruction, and a local that decides is stashed and published or it
  cannot be measured. And A KEY ADDED CONDITIONALLY COLLAPSES TWO CAUSES INTO
  ONE BLANK: `gaze_policy.py:307-322` adds `who` to the relay's policy snapshot
  only when non-None, so under Explore or Follow(None) the KEY vanishes rather
  than reading null, and a 6-key list taken during an unkeyed policy was
  reported twice as 'the surface carries no who' (gx10-1, 2026-10-13, its own
  correction; live 7 keys with `who = 'id:Ryan'`); a reader's `.get()` cannot
  tell 'no target' from 'not published', so a sampler publishes the value AND
  whether the key was present, and a surface's key list is read under every
  state that changes it before an absence is called a property.
- A HOLD THAT CANNOT NAME ITS OWNER KILLS ITS OWNER: the gateway's speech hold
  (`gateway.py:637-658`) holds any tier-a/b request at `priority >=
  AMBIENT_PRIORITY` while `SpeechHold.held()`, on the docstring premise (:616-620)
  that 'a turn is priority=0 by construction'; a SOCIAL run is wire-priority 1 by
  design (`submit.py:206`, the registration that lets Ryan's voice abort a
  remark), its own first delta TAKES the hold (`driven.py:345`), `SpeechHold`
  (`hold.py:75-100`) has no run-owner field, and under `first_clause_hold` its
  continuation request is held by its own run's hold, `AmbientHeld`, run ERROR,
  the produced first clause cancelled before a sample plays: 16 of 16 social
  runs that sent a second request since 2026-10-06T01:19:58Z died this way, 0 of
  26 single-request runs (gx10-1, 2026-10-13, Ryan's 03:35:08Z 'went to speak
  but said nothing'). The fix is the hold carrying the run it is held for and
  exempting the holder's own continuation, never the priority (0 would make a
  remark unabortable). Three instrument lessons from the same hour: `turns.
  spoken_ms` is PRODUCED audio (640 ms there, `tts_trace` 2 chunks 30,720 bytes)
  and the room is read from `body.speaker` `samples_out` / `played_s` (0 / 0.0)
  and the Pi's `clauses_played` (0), the 118 8.1a fault from the other side,
  caught by its author in 20 minutes; the console's chat panel never clears
  streamed text on ERROR (`index.html:1396-1409`), so words stay on screen with
  no row behind them; and `social.initiate` is a DECISION-PASS row, not a turn
  (18 initiates against 2 submits), so a count of it is not a count of speech.
  And `room_now.roster` is NOT a presence list: one entry per tracked ENTITY in
  view or not (`room.py:671-674`, `in_view` stamped separately, 42 s past the
  last sighting), and every brain-side membership step is a pass-through
  (`scene.py:584-614`, `moment.py:1629-1630`), so a roster dropout is at or
  above perception's roster or in the scene row's age, never a brain filter;
  and there is NO append-only record of roster membership (both rosters are
  state rows; `person.leave` is 42 s gated), so a sub-2-second dropout is
  invisible to any sampler and unreconstructible after; and `reaching.pair.
  closed.offered` is a ~10 s CLOSED WINDOW, not an instant, so 'in frame' read
  from it lags a departure by up to 10 s (the decision-59 set of 22 is
  qualified by it; the 01:58:49Z row stands on its 8/s feed).
- A KEYED SERVICE THAT STARTS WITH NO KEY IS THE WRONG SERVICE, NOT A DEGRADED
  ONE: llama-server with no key serves unauthenticated, and the Tier B swap of
  2026-09-25 00:07Z did exactly that (200 where 401 was expected); the decision
  engine's unit (158, gx10-2, 2026-10-13) FAILS CLOSED on a missing key, unlike
  the Tier B unit it is modelled on, whose comment says a present and an absent
  key 'both do the right thing'. And a READINESS BARRIER DECIDES A REAL
  QUESTION, asserting the 401 BEFORE the keyed call: a `/health` barrier
  certifies the port binding, and the decision unit's first start was refused
  by its own barrier on a quoting bug in its probability parser, which `/health`
  would have certified; a server that ignored its key cannot be certified by
  the keyed call succeeding. And A GREP DENOMINATOR CAN MATCH THE DOCSTRING THAT
  EXPLAINS THE RULE: a 'no hardcoded address' test grepped the source and the
  dead fabric address sat in the comment saying why there is none; the check
  walks the AST and inspects non-docstring string constants (the same family as
  the NVRM window and the `tail -6`: a check that cannot express its own
  failure). And a one-way rule is built as DATA, not a branch: `ADDRESSED_
  SUPPRESSING` omits `robot`, so a near-certain 'talking to the robot' cannot
  change anything by construction and the test asserts the SET.
- `python -I` IMPLIES `-E` AND DROPS `PYTHONPATH`: a worktree probe run with `uv run
  python -I` resolved `brain` from the LIVE tree and reported a TypeError from a
  different cause (gx10-1, 2026-10-13, caught from the traceback's path); `-I` is
  the harness's own guidance for untrusted downloaded files, which is why it got
  applied where it silently defeated the worktree guard. A worktree probe asserts
  `<package>.__file__` inside the script, whatever flags launched it. And
  `SpeechHold.admission` is a FIFTH holder that never calls `hold()`: `held()`
  reads True with `since is None` and no owner under `voice_admission.busy`, so an
  owner exemption that did not fail CLOSED on a missing owner would have been a
  blanket exemption by accident (the hold-owner fix, gx10-1, 2026-10-13); and a
  callback whose arity grows lands a wrong-arity implementor's TypeError in the
  probe handler's `except Exception`, so the hold is never taken at all
  (reproduced on the real objects: speaking True, held False, one ERROR line);
  the arity is checked at the wire at both constructors, an uninspectable
  callable accepted with a warning and a counter, never refused.
- A ROSTER CAN HOLD THE RIGHT PERSON UNDER THE WRONG KEY, WHICH READS AS AN EMPTY
  ROSTER TO EVERY CONSUMER KEYED ON IDENTITY: decision 60's gaze dropouts were
  not an absent roster entry but a DEMOTED KEY: perception's `entity_key`
  (people.py) spells the key from the track's STATUS WORD, and `track.py`'s
  identity-linger clause sets `status, label = UNCERTAIN, None` the moment the
  gallery vote lets go while `was_known_as` stays set and `carried_identity(now)`
  returns the name BY CONSTRUCTION at that instant (two other decisions in the
  module already ask it; `entity_key` is the one reader that does not), so the
  entity is re-inserted under `anon:<pid>`, `sight` blanks `entity.identity`,
  `best_focus` iterates a present key with no focus history and `render` falls
  to Explore with his face on the wire; 12 of 12 real instances 0.1-2.7 s after
  a `was_key='id:Ryan'` demotion, none elsewhere (gx10-1, 2026-10-13). The
  docstring says a key 'only ever migrates up the list'; 681 of 1,311 migrations
  go DOWN (anon->tr 429, id->anon 252). NOTHING WAS MINTED: the first words for
  this ('re-minted as an anonymous stranger every ~4 minutes', relayed by the
  planning session into a ruling) named components that behaved perfectly
  (`person.minted` 1 in the window, a different pid; the pid stable on 79 of 79
  rows; `merged_into` recorded), and the rate divided the fault by a count the
  fault produced (18 of 23 enters were emitted under the retired key; the honest
  figure is 0.30 demotions per `person.enter`). And THE LEDGER INVERTS THE
  DIRECTION: `_ledger_event` canonicalises `key` and stamps `retired_from`, so a
  demotion `id:Ryan -> anon:450ed9` is WRITTEN `key=id:Ryan retired_from=anon:
  450ed9 was_key=id:Ryan`, which reads as a promotion; the raw direction is
  `COALESCE(retired_from, key)` against `was_key` by rung, and a legibility fix
  is a named task. The same root makes `room_now.people` read 0 with `n_present`
  1 (`occupancy` buckets on the blanked identity, `names` empties), so the
  brain's context block says 'nobody here' with a recognised man in frame during
  every demotion; `n_present 0` is a DIFFERENT zero (a detection gap, `in_view`
  is `age_s <= 4.0`). Two readings
  that would have been wrong without their witness: the two rosters' spellings
  matched by construction and the mismatch was between the roster's key and the
  FOCUS MAP's key, one join away; and 68 of 80 instrument firings were the ~10 s
  `offered` window's TAIL after he moved away, told from the 12 real ones only by
  an instant-scale witness (`last_face_delivery_age_s` <= 2.0 s), so a presence
  instrument carries an instantaneous age beside any windowed count or it
  reports a fault six times its size. The fix is at the one reader that asks the
  status word instead of `carried_identity(now)` (clock threaded from the caller,
  never read inside), with the linger-EXPIRED rung driven too, where `anon:` is
  the CORRECT answer; the brain-side follower and a redirected roster key are
  workarounds and out of scope by Ryan's word.
- `clamped_ticks`, `clamped_moves` AND `cap_deg_per_s` ARE HEAD.YAW ONLY (`budget.py:207`,
  'only head.yaw has one'; `last_reason` names head.yaw), not motion health and
  not downstream of the antennas; quoted as general motion counters three times on
  2026-10-13 before the antenna read (gx10-1). And the Pi daemon PUBLISHES NO
  SERVO REGISTERS: `/api/motors/status` is `{"mode":"enabled"}` entire, per-joint
  load, temperature, error bits, torque state, deadband, gain and compliance have
  no GET route among its 98, `/api/state/full`'s `head_joints` and `passive_joints`
  are present-but-null keys, and the body publishes commanded positions for the
  head and body_yaw only (the antenna goal is INFERRED from the breath driver's
  antisymmetry; adding the two antenna channels to `get_commanded_pose()` is a
  named cheap item). A servo question on this robot is answered from the ENCODER
  (present positions quantised at exactly radians(360/4096) prove a measurement,
  not a command echo) against a control joint under the same driver: on
  2026-10-13 the right antenna sat on one encoder tick for 189.8 of 419.9 s
  (longest 28.2 s, 0.352 deg total range over 210 breathing cycles) while the
  left swept 9.756 deg at exactly ANT_FREQUENCY 0.4998 Hz, every send
  acknowledged, nine channel-config fields identical, no emotion applied; a
  deadband is excluded in BOTH polarities (the only software tolerance is a 1e-3
  rad dedup ANDed across all channels; the right's error reached 9.67 deg twice a
  cycle for 210 cycles and never released), parked at the sway extreme where
  commanded velocity is zero, which with 'a tap restores it' is stiction or the
  servo, mechanical, Ryan's by hand. And the body's `gains.read_at` is read once
  at startup and never again, a stale stamp on an otherwise live surface.
- A GATE'S OPENNESS IS NOT A PREDICTION OF THE NEXT HOUR, AND A WINDOW'S COST IS
  COUNTED, NOT ASSUMED: on 2026-10-13 the 06:55Z receipt window (Tier A stopped
  58 min) opened on 80 minutes of his quiet with all five clauses OPEN, Ryan came
  back at 07:04Z and took EIGHT turns into the dead engine (07:04:20 to 07:48:34Z,
  eight `runs` in ERROR, every one TierUnavailable, the last five minutes before
  the engine returned), and the check-in had named ONE from his single report
  (gx10-1, 08:5xZ, its own count). The gate certifies the instant and nothing
  after it; no instrument predicts his return. So every window's close reads his
  `role='user'` turns inside [stop, serve line] against the ERROR runs in the
  same bound, with the query, and reports that count as the window's cost in
  plain words to him; a zero is a zero and eight is eight. The window is still
  taken (his standing word: downtime is never a concern, nothing waits on his
  silence); what changes is that the cost is a measured line in the step line.
- AN ID IS CALLED OPAQUE ONLY AFTER ITS CONSTRUCTOR IS READ: `Item.ident()`
  (`mind/agenda.py:234`) is `f"{origin}:{target}:{slug(subject)[:48]}"`, readable
  English that IS the subject up to 48 characters, by design (its docstring: not a
  hash and not a counter, derivable from the item), and `Item.as_row` stores the
  subject as words under a docstring reading 'Slugs, numbers and stamps; never
  words' (`slug()` leaves 'the dripping kitchen tap he mentioned' unchanged). On
  2026-10-13 the planning session ruled `agenda_id` persistable into a social-source
  row as 'an opaque id, ours not his', which would have copied his subject into a
  second source whose rule is kinds, times and counts; gx10-2 read the constructor
  before acting and narrowed it to an `agenda_ref` (truncated sha256 of the ident,
  resolved at the flush site against the mind's own store, which already holds the
  subject). A privacy ruling about a field names the constructor it read, and a
  docstring asserting 'never words' is checked against the line that stores them.
- A UNIT TEST WRITTEN BESIDE A FIX AGREES WITH THE FIX; THE END-TO-END ARM IS THE
  ONE THAT CAN DISAGREE: the agenda_ref fix's first cut restored the agenda id
  alone at the flush and left D3 reading `unknown` for the subject and origin its
  state is about, the defect wearing a fix's clothes; `resolve_refs`' own
  round-trip test passed throughout because it asserted what that version did,
  and the arm through `_initiate` read `assert '' == 'the dripping kitchen tap'`
  and refused it (gx10-2, 2026-10-13, 12f18e7e). A fix's test drives the consumer
  that motivated the fix, not the helper the fix added.
- A TOOL RULED INTO A PROCEDURE IS WIRED BY A NAMED LINE IN THE PROCEDURE'S SCRIPT,
  AND ITS TEST ASSERTS THE CALL: `tools/box_census.sh`, ruled 2026-10-03 to run
  before EVERY gate, had NO CALLER on either box for ten days (`four_gates.sh:61`
  cites it in a comment, `tests/test_box_census.py` drives the matcher through
  `--stdin`, nothing runs it), so every receipt since rested on no census and a
  receipt voided by an overlap was indistinguishable from a green one; a tested
  instrument with no subject, the `Gate.decide`-has-no-caller shape inside the
  thing we gate with (gx10-2 found, gx10-1 confirmed, 2026-10-13; brief 161). And
  `sum-of-exits` over a VARYING gate count is a counter changing meaning under a
  fixed name (160 adds a fifth gate on gx10-2): the verdict line carries the gate
  count and each gate's exit by name, and the two boxes' sums are not a series
  until both run the same gates. And `~/.local/share/hexapod/` holds the STORE and
  `~/.local/state/hexapod/log/` the LOGS; `brain.log`'s stamp is TWO fields with a
  comma fraction, so `$1 >= "<ISO>"` compares a bare date to a stamp and matches
  nothing, and the blind reading prints the same `TierUnavailable 0` as the true
  one: a window count prints its total-rows denominator and a non-zero control.
- A BRIEF WRITTEN IN THE FIRST PERSON HANDS ITS AUTHOR'S AUTHORITY TO WHOEVER READS
  IT: on 2026-10-13 gx10-1 wrote its own brief for 161 saying "I decide" and "tell
  me", and the results file's first draft read "decisions 1-3 were taken by Ryan"
  plus eight more "Ryan" where it meant the box, including a decision that overrode
  the planning session's brief; Ryan had never seen 161. A brief names its author in
  the third person, and his word arrives only quoted from RYAN-DECISIONS or his own
  session (the author-field rule's sibling). And A TRACKING COMMIT CAN DROP THE
  CALLS IT WAS TRACKING: 36a904c2 tracked the receipt "so it stops carrying a blind
  field" and carried none of the 17 `box_census.sh` call sites across from the 17
  bench-archive receipt scripts it replaced (every one called it; the old wiring
  printed NOTED, NOT VOID and carried on, so the 2026-10-03 rule was never enforced
  by anything); a replacement is checked against the replaced scripts' CALL LIST, not
  their prose. And a census taken before and after a 22-minute gate is a sampler
  with a 22-minute blind interval, the 2026-10-03 event's own shape; a watcher is
  continuous (161 follow-up).
- A RECEIPT'S GREEN OVER THE `live` TESTS IS VACUOUS BY CONSTRUCTION: nothing
  deselects the `live` marker (`tests/conftest.py` has no
  `pytest_collection_modifyitems`; `--live` only stops them skipping themselves
  when the tier is down), the receipt STOPS Tier A before its gates by design
  (`four_gates.sh:19`, the replay SIGSEGV), so the 11 live tests in three files
  skip inside every receipt and have never run in one, counted among the
  `skipped` with no reason in a `-q` log (gx10-1, 2026-10-13; 153 C's fault one
  level up). RULED: the receipt's test gate prints skip reasons and its verdict
  names the live set as OUT OF SCOPE by count; a landing that touches a live
  test's subject runs the `live` set by hand with the engine UP in the publish
  step line and records it (162). And `make lint` FROM A WORKTREE IS AN UNGUARDED
  `uv run` (Makefile:8, :148-149): the documented command builds a ~249 MB venv
  inside the worktree, gitignored and invisible to `git status`, the same bulk
  write as the morning's crossing by the sanctioned route; the Makefile refuses
  from a worktree with `UV_PROJECT_ENVIRONMENT` unset, naming the two exports
  (162). And `test_model_gateway.py:966` PINS A PRODUCTION DEFAULT AT A DEAD
  PORT (`GatewayConfig.default().a.base_url == http://127.0.0.1:8000`,
  `types.py:25`, `app.py:212`): latent, the live child carries the env name; the
  147 B.2 rule applies (a service URL is read from the env with no code default,
  or its absence fails loudly), ruled engineering, gx10-1, the shape its own.
- A `role='user'` ROW IS NOT RYAN'S TURN: the social layer writes `role='user'`
  rows with `source='social'` (migration 0020), so the quiet gate's clause 5
  ("his quiet since his last turn") read 255 s on 2026-10-13 17:17Z when his last
  VOICE turn was 71 minutes old (16:06:28Z; the four rows since all social), and
  the ruled 600 s courtesy, had it been live, would have held a restart SHUT
  indefinitely on the robot's own activity (gx10-1, caught by the gate printing
  the latest turn's source beside the clause). RULED: his turns are
  `source IN ('voice','web')`; `social` is the robot's, `overheard` is not
  addressed to it and is counted separately by name; and NULL is NOT "predates
  the column" (the first wording, corrected within the hour by gx10-1's own
  census table, whose MAX stamp was today): `_turn_source` (engine.py:323-338)
  returns None for every `via` outside the pair, and two ROBOT paths pass
  `via=None` unlabelled (the presence turn, presence.py:737; the proposer,
  deliver.py:658,681; 442 rows to 2026-10-13T15:25Z, 4 that day), so NULL is
  every internal path, three robot classes read identically to "a person on an
  unrecognised channel", and a classifier whose docstring says it is total was
  tested against the path somebody remembered (brief 163 labels them by name);
  clause 5, the WINDOW-COST count (his turns inside [stop, serve line]) and every
  population "about his turns" carry that filter in the query and print the
  per-source breakdown. And A MERGE GIT CALLS CLEAN CAN MERGE WRONGLY: 160's
  fifth gate sat in its own `if` block after the loop body, so 161's census
  before `"$g"` auto-merged conflict-free and left the fifth gate the one with no
  census, the hole 161 exists to close, and 161's arms (count the literal once)
  could not see it; the invariant counts against the script's own `gate_count`
  increments, never a literal or the `for` list (gx10-1, c662ba23). And a shape
  pin that identifies a loop by GLOBAL UNIQUENESS (`len(dones) == 1`) is
  falsified by any unrelated loop and trains the reader to weaken it; the
  matching `done` is the one at the same indentation. And `$REPO/.venv` exists
  in a main checkout and NOT in a worktree, where every receipt on gx10-1 is
  taken; a `cmd 2>&1 | sed` whose first command dies leaves a MISSING LINE, not
  an error, so 160's collection census had never run on gx10-1 and said nothing
  (fixed: the interpreter resolved, the absence printed as UNREAD, not a zero).
- THE PUSH GATE'S OWN LINT STEP WAS THE UNGUARDED `uv run`, WITH ITS WITNESS
  DISCARDED: `tools/push_gate.sh:156` (`--push-docs-union`) and `:173`
  (`--push-docs`) ran a bare `make lint` with neither guard, `>/dev/null 2>&1`,
  so every docs push taken from a worktree on gx10-1 built a ~249 MB venv in it
  on the engine's NVMe (18:28:42Z, 8 s before the push, the engine serving him
  since 18:23:53Z), printed `union lint 0` over the write it had just made, and
  the one line that announces it (`Creating virtual environment`) went to
  /dev/null; found by an agent reading the directory's birth time, not by the
  operator, four hours later (gx10-1, 2026-10-13; 162 item 5: the gate exports
  both guards, keeps uv's output and refuses on that line, and an arm asserts no
  `.venv` under the worktree after a docs push; a sweep of past worktrees). And a
  WINDOW'S ERROR RUNS ARE READ WITH THE SOURCE OF THE TURN EACH PAIRS WITH: the
  17:20Z window's 6 `TierUnavailable` runs were the robot's own six `social`
  turns, 1:1 within a second, and read bare they are the 06:55Z window's eight
  (same table, session and error string) that really were his; the cost line
  carries both halves (his turns, and ERROR runs split by the paired turn's
  source) with the control. And a denominator that is STRUCTURALLY zero reads
  like a quiet box: `own-cgroup` increments inside the `matched` loop
  (`four_gates.sh:220-222`) and `matched` read 0 on all ten real readings, so
  two of three denominators were zero at every call site and the classifier ran
  over an empty candidate set; a denominator is shown non-zero once in the real
  window, not only under test.
- WHICH APP THE ROBOT RUNS IS READ FROM THE RUNNING ROBOT, NEVER FROM A COMMENT IN A
  TREE: on 2026-10-14 00:1xZ gx10-1 read `~/Repos/RRRobot/robot/src` (the ported
  rules' read-only SOURCE tree, never vendored) as the Pi's live app, because its
  agent took `look.py:1-50` ("the robot runs the old app") and `consumer.py:61-63`
  ("no emotion frame has driven a servo") as evidence, and concluded that the
  live app had no emotion handler, no `facing`, no `clamped_ticks`, and that
  briefs 164 and 167 could not reach the robot; the shell's own `/status` on the
  allowlisted `:8765` read `app = body`, `version = 0.8.10` in three fields,
  `clamped_ticks 954`, `facing_off 0`, `emotes.fired 99`, one GET away the whole
  time. Prose about deployment state is not an instrument; where a claim can be
  settled against the running robot a citation is not evidence; and the two
  stale comments are corrected (a named item, gx10-1). And THE PLANNING SESSION
  NAMED A ROUTE OUTSIDE THE BOX'S ALLOWLIST (`/api/apps/current-app-status` on
  `:8000`, `pip show body` on the Pi) and gx10-1 rightly refused it and used the
  allowlisted surface, which answered better (the process's self-report, not the
  supervisor's view); a brief's operational verb is read against the box's
  permissions as well as its files. And A `sed -n` RANGE IS READ UP TO ITS
  ENCLOSING `name=` LINE FIRST: twice in one window gx10-1 cited another
  emotion's pulls for `happy` (`curious`'s :251/:257, then `sad`'s :116-128;
  `happy` opens at :281 and its pulls are :296-298, `StaticPull(CH_HEAD_PITCH,
  -0.55, 2.0, lifetime_s=3.0)` chin UP by the file's own sign comment, antennas
  without a lifetime), and the shared property (head pulls fade at 3 s, antennae
  do not) was TRUE of both blocks, so the conclusion could not reveal the wrong
  citation; the block's own name line is the discriminator (gx10-2 caught it).
- A CHECK A TRACKED TOOL CAN ALREADY ANSWER IS NOT RETYPED (ruled 2026-10-14 on
  gx10-1's proposal): if the tree holds a classifier, a gate or a parser for the
  thing being measured, a one-off query CALLS it rather than reinventing its
  filter. "A count is reported with its query" is satisfied by a wrong query
  pasted faithfully; this rule is upstream of it. The evidence is ten faults in
  one night across both boxes, every one an instrument typed fresh that measured
  something other than its subject: `source IN ('voice','web')` typed while
  `tools/quiet_gate.py:573-640` already classified every `turns.source` value and
  NAMED an unclassified one; a `*Config()` grep pooling twelve classes (163 for 8);
  a backup glob read as the refused script's output; a transition-row writer
  read as a rate; `union_check.py | tail` and `quiet_gate.py | grep &&
  systemctl` both reporting the pipe's exit (the second restarting the brain on
  GATE SHUT, six of Ryan's turns); a citation resolver blind to `tests/rules/`;
  `grep -iE error` matching the column `unstreamed_error`; `pytest | tail -3`
  unable to read a verdict in this tree (conftest prints after the summary); two
  zeros from a console path that does not exist. Every author knew the
  principle; what changes behaviour is the question "does the tree already
  answer this?", which a grep settles before the assertion is typed.
- A CITATION TAKEN FROM A PRE-EDIT READ OF THE FILE YOU ARE EDITING IS WRONG BEFORE
  ANYONE ELSE TOUCHES IT (the BIRTH case of the stale-citation rule, gx10-2,
  2026-10-14): 167 added six comment lines above `moment.py`'s `in_conversation`
  expression and then cited the line number it had read BEFORE its own edit, so
  `moment.py:1804-1805` pointed at 167's own comment about the thing it cited;
  the `app.py` wiring site reached three places as three numbers (`:2205` in
  results 167 and a code comment, `:2195` in brief 167 and the handoff) and none
  was ever right, then moved +95 under 147 B.2. The writer cannot catch it by
  re-reading, because the lines moved under their own hand. The repair is never a
  fourth number: name the PINNED thing (the one `emotion_tap(` call in `app.py`,
  unique by an AST test), and a brief's `file:line` for a site the same brief
  will edit is a name, not a number.
- A `getattr` WITH A SAFE DEFAULT OVER A DUCK-TYPED ARGUMENT IS NOT AN INSTRUMENT,
  BECAUSE IT CAN NEVER REPORT ABSENT: `app.py:2575` handed `Moment` the
  `RestWatcher` (no `depth`) where `moment.py:695` says the `RestScalar` was
  meant, and `moment.py:834`'s `getattr(self._rest, "depth", 0.0)` read 0 at every
  depth, so `rest_factor()` was 1.0 for ever, the social `resting` door never
  shut (0 of 1,951 submits), the openness table never read resting (0 of 403),
  and the robot spoke a social bid 88.5 s after Ryan put it to sleep (decision
  67; gx10-1, 2026-10-14, measured). The fail-open default was the RIGHT policy
  for a missing scalar and the WRONG spelling for a wrong object: the reading
  that means broken was identical to the reading that means awake, the
  zero-that-means-absent family one level more hidden. A duck-typed dependency
  is checked for the attribute at construction and refused with one line if it
  lacks it; the fail-open branch is reserved for an explicit `None`; and a
  quantity every decision reads is written on the decision's own row.
- A FIXTURE THAT SOLVES A BOUNDARY VALUE FROM THE FORMULA SITS ON THE BOUNDARY, AND
  WHICH SIDE IT LANDS ON IS WHATEVER THE COMPARISON HAPPENS TO BE: 171's
  `rest_scalar_at(1.0)` solved `w` from the depth formula and landed on
  `w == rest_at` exactly, where `depth` is 1.0 and `resting` is still False (the
  measure-zero point `gaze_policy.py:229-234` calls "a float coincidence ... not
  a state the robot sits in"); harmless while `asleep` was an `or` over depth,
  and the instant the predicate became `resting` alone every "asleep" fixture in
  the suite was AWAKE (gx10-2, 2026-10-14, found because the arms failed the
  honest way). A fixture reaches a state by the production path (here `w`
  strictly below `rest_at` and the scalar's own `_recompute`, so `resting`
  comes from production's hysteresis), never by assigning the boundary. And a
  one-token predicate change is one token in the TREE only if no second
  expression over the same quantity exists: `submit.py:139-140`'s
  `rest_factor >= 1.0` was one, so the door took the predicate and the factor
  became row telemetry, five signatures threaded, read once at the occasion.
- `json LIKE '%"event": "x"%'` CANNOT USE AN EXPRESSION INDEX: a ledger read measured
  3,838.61 ms against `json_extract(json,'$.event')`'s 0.24 ms on 1,621,678 rows,
  same id returned, 16,000x, the LIKE form filtering on `source` alone and sorting
  a temp B-tree over every perception row, a 30 s cache hiding it at one poll in
  thirty (gx10-1's finding, 2026-10-14, routed through gx10-2). The pin is on the
  QUERY PLAN containing `AND <expr>=?` for the indexed expression, never on the
  returned value, which was right the whole time (the `request_success_total
  {abort}` family: registered, exported, never the instrument anyone thought).
  And a prompt rendered for a token count is rendered through the ENGINE's
  template environment: jinja2's default `tojson` is htmlsafe where
  transformers' is `json.dumps(ensure_ascii=False)`, and tool descriptions full
  of apostrophes made 172's head delta 1,419 where the engine's own rendering
  reads 1,324 (gx10-2, the same day); a count that disagrees with the engine's
  `/tokenize` by a few percent is a renderer difference before it is a finding.
- A VERDICT READ IS DRIVEN AGAINST A RUN WHOSE ANSWER IS ALREADY KNOWN BEFORE IT IS
  USED ON A RUN WHOSE ANSWER IS NOT, and THE FLAGS YOU CHOSE CAN REMOVE THE EVIDENCE
  YOU THEN REASON FROM: `pyproject.toml:55` sets `addopts = "-q -p no:cacheprovider
  --import-mode=importlib"`, so a pytest command that passes `-q` AGAIN runs at
  `-qq`, which suppresses the summary count line; on 2026-10-14 gx10-2's replay
  of a red test-orders seed demanded that line, found it absent, believed the
  absence, and reported a reaped run to gx10-1 before retracting it, while both
  logs were complete and byte-identical (95,327 bytes, 0 anchored FAILED) and
  looked like two witnesses to a death. One `pytest` on one file under the exact
  flags takes ten seconds and shows the count missing before sixteen minutes of
  suite logs are read through it; a `-q` doubling an `addopts` `-q` is invisible
  at the call site. The blind-instrument family with a new trigger: the
  instrument was fine and the operator's own flags blinded it.
- `engine_boot_verified` IS A BRAIN-START ROW, NOT AN ENGINE-LIVENESS INSTRUMENT: it
  emitted ZERO rows across the longest Tier A outage in the record (2 d 14 h 40
  min, 2026-10-10T06:55Z to 10-12T21:36Z) because nothing restarted the brain;
  the row downstream of the engine's liveness is the 2-minute `warm` pass in
  `source='model_gateway'` with `tier:"a"`, which ticks whether or not anyone is
  present and bounds an outage to +-2 min; and `docker inspect` keeps only the
  most recent stop/start pair, so it cannot bound a PAST outage at all (gx10-1,
  2026-10-14, 173 step 4: the appraiser's 'unreachable' was that stop, a 1 ms
  loopback refusal with three consumers failing identically and tiers b and
  embed succeeding in the same seconds). And A STATE ROW'S STATUS OUTLIVES ITS
  CAUSE: `/health.mind.last_appraisal` published 'appraiser unreachable' for
  4.42 days after the engine returned, because the appraiser's presence skip
  (`loop.py:580-587`) never reached the model to overwrite it in an empty house
  (`appraise.py:217-219`'s own docstring: the heartbeat masks a frozen status);
  a published status carries its stamp or its age beside it, and a reader of a
  status row asks when it was last WRITTEN before it names the status as live.
  AMENDED 2026-10-17 (217, gx10-2's census of the writers): the empty-house mechanism is
  real AND there is a second one that cannot be waited out: `state.mind.appraisal`'s
  one writer (`route_effects.record_appraisal`) has both call sites inside
  `tick_appraise`, the job `superseded_jobs()` removes under `BRAIN_SOCIAL_MOMENT=1`,
  so after 2026-10-12 the appraiser could not run at all and the status could
  never heal; at 16:30:34Z on 2026-10-17 its `age_s` read 7.40 days, the 4.42
  having ACCRUED, which is the fossil's signature: the one live-looking number on
  a row nothing can write measures how long it has been dead. Three such fields
  on `/health.mind` (`last_tick`, `last_appraisal`, `proposals.pending`, the last
  a permanently empty dict reading as 'nothing pending' where there is no
  proposer) are published only while their job is (`loop.FIELD_JOB`), with
  `jobs.superseded` carrying the reason on the same surface (1f3d56a9). And a
  writer census by CALL GRAPH misses a NAME LOAD: `tick_appraise` reaches
  `_write_loop_state` through `asyncio.to_thread(...)`, so a call-only search
  says `mind.loop` has no writer, the confident opposite; sites are enumerated
  and their enclosing functions read (results 217 section 7).
- `docs/architecture/personality.md` IS THE ARCHITECTURE OF RECORD FOR THE ROBOT'S
  BEHAVIOUR (Ryan, 2026-10-14: "a coherent and maintained architecture VISION for
  the robot's behavior ... not just document what's built, but the overall
  intention of what will be built in the future, how they interact, and why"),
  written because the inner voice was retired as a SIDE EFFECT of the social-moment
  switch (2026-10-12) and nobody saw what was lost until he asked (173 recorded the
  orphaned job and not the loss): a project whose only documents are a port spec,
  rules extractions, results and a handoff cannot tell 'ported' from 'doing its
  job', and a brief there is always a defect or a measurement and never 'the system
  this serves'. Sections 1-13 are the intention in the present tense; section 14 is
  the audit (LIVE, BUILT-OFF, NOT BUILT, READ OWED per system, dated). So: a brief
  that touches the mind, the social layer, perception's outputs, the body's
  expression or the console NAMES the section it serves; a landing that changes how
  a system works or what it is for updates the section AND moves the audit row in
  the same push (the argv-sweep rule pointed at the vision); a measurement that
  contradicts an audit row corrects it with the date; and a faculty is never
  superseded, deregistered or dropped without its row saying so first. The
  planning session owns the prose; a worker moves audit rows and routes prose
  changes to it, as with this file. RYAN, 2026-10-14 17:5xZ: "What needs to be
  enforced is that this document is maintained and used as a guide / reference
  for our work." So the convention is a GATE, not prose: `tools/record_check.py`
  (brief 179) runs inside `make lint`, so every receipt and every push gate
  fails on a brief numbered 176+ that names no section, a results file 176+
  that does not say which audit row moved, a fifth word in the status column,
  a cited section that does not exist, an audit older than the newest landing
  that moved a row, or a mind or social knob the document never mentions; and
  the planning session's check-in reads, for every push that touched code,
  whether its brief names a section and whether personality.md moved with it.
  The planning session reads the document before writing any brief and the
  audit before recording any landing; a brief it writes without a section line
  is a defect of the brief.
- A BRIEF ON gx10-1 NAMES `-m "not live"` IN THE COMMAND, NEVER 'NO POST ANYWHERE' IN
  THE PROSE: on 2026-10-14 176's build agent ran pytest twice on the files it
  touched and two `tests/rules` tests POSTed to Tier A's `/tokenize` (a
  non-generating route; no turn, no harm established; recorded as a crossing in
  results 176 section 7), because the brief said both 'no POST anywhere' and 'run
  the files you touch' in a tree where nothing deselects the `live` marker
  (`pyproject.toml:60`), the 2026-09-25 two-rules fault again; the agent noticed.
  And a RECEIPT IS SCHEDULED AGAINST THE JOB GRID: a 58-minute Tier A stop started
  at 18:26Z would have killed the 19:17Z briefing summary (an ambient model call)
  after its fetch succeeded, the second near miss in a day (the first margin was
  94 s, by luck); gx10-1 deferred 176's receipt by hand to ~19:20Z, and brief 180
  makes the receipt read `jobs.yaml` in the scheduler's zone and refuse to start
  inside a scheduled model call's window. And A NOTE ABOUT A READBACK IS SILENT
  ABOUT A WRITE: the body's rest pitch reads back -5.0 when 0.0 is SENT (the
  offset is applied on one side), so a brief that quoted the readback as the
  constant to send would have put the sleeping head five degrees below rest;
  the agent measured and contradicted it (`SLEEP_PITCH_DEG = 0.0`, both readings
  in the comment).
- A TEST THAT DRIVES A WINDOW SCRIPT MUST NOT BE ABLE TO START ONE: on 2026-10-14
  180's first end-to-end arm pointed the real `four_gates.sh` at the real tree
  with a clearing window, a CLEAR verdict there runs the gates, so the test
  launched `uv run pytest -m "not replay"`, the whole suite, from inside the
  suite, twice across two attempts, found by pgrep and killed by PID (gx10-2;
  nothing published, no receipt running on the box). The 2026-10-02 overlap
  with the actor reversed: the second strand was forked by a test file, which
  'two strands one session starts are serialised by that session' does not
  obviously cover. A test of a script whose success path starts real work
  stubs the work (make on PATH, the gates as no-ops) and asserts the stub was
  CALLED, never lets the real path through. And THE PIPE-EXIT FAULT TOOK A
  REBASE THE SAME DAY: `git rebase | tail -2 && ... && git push` returns
  tail's exit, so an unresolved conflict did not stop the push, the one
  cleanly-applied commit reached origin and the done report it was meant to
  carry never did (179, gx10-2, 20:4xZ; no markers published, resolved by
  hand at 13b90d69). Every command whose exit a chain tests runs bare.
  AND THE MIRROR, 2026-10-20 (gates207, gx10-2): an arm that drives the receipt
  script to COMPLETION cannot run inside the suite, because the script refuses
  beside a foreign pytest by design (the 2026-10-02 void rule) and inside
  `test-orders` the suite IS that pytest: two of 234's arms were green in `make
  test` and red in all three shuffled orders, the census working. The two first
  repairs were worse than the fault: a `skipif(another pytest is running)` would
  have made the arms run NOWHERE (`make test` is a pytest too; the
  `test_perception_sev.py` shape) and matched the author's own `uv run pytest`
  wrapper (the self-match fault); deleting the arms orphaned a decorator onto the
  next function (a NameError at collection); and the replacement source-shape arm
  sliced to EOF on a terminator not in the file and counted an unrelated branch's
  `exit 2`. The shape: the refusal keeps a behavioural arm (it exits before any
  census), the proceed paths are pinned on source bounded at BOTH ends, and their
  live evidence is a real receipt's own line (results 207's 4.2 part).
- A PATH CLASSIFIER ANSWERS 'DOES THIS PUBLISH CODE', NOT 'DOES A GATE READ THIS':
  179 made `personality.md` and every brief and results file numbered 176+ into
  inputs of `make lint` through `record_check.py`, which reaches them by a
  directory prefix, so `union_check.py` (a path inside a read call) cannot see
  them and is right not to; gx10-1's docs-union push on 2026-10-14 was safe
  because the gate re-runs the union lint, not because of the hand read of
  fourteen CLAUDE.md mentions it reported (results 179 section 6; a results
  file below 176 is not a lint input). The planning session's half: its pushes
  take no gate, so every one of its commits that touches `personality.md`, a
  brief or a results file 176+ runs `python tools/record_check.py` (stdlib, runs
  on Windows, clean on 19641c4d) AFTER `git add` (it reads the tracked tree, so an
  untracked brief is invisible to it: 182 went up red that way) and before the
  push, or it reds both boxes' next
  receipt from the prose side. AND AN AWARE DATETIME CONVERTED TO THE ZONE IT IS
  ALREADY IN RETURNS ITSELF, so a spring-forward guard written as `astimezone`
  compares a value with itself, passes, and yields a fire at an hour the
  scheduler never fires at; caught only by driving it at the 2026-03-08 gap
  rather than at a date expected to pass (180's job grid, gx10-2). A calendar
  guard is driven at the transition it guards, never at a date that clears it.
- A WATCHER'S SAMPLE FAILS LOUDLY OR 'I COULD NOT LOOK' PRINTS THE SAME LINE AS
  'THERE WAS NOTHING TO SEE': on 2026-10-14 gx10-1's 22:17Z fetch watcher ran
  twelve samples whose first statement was `SELECT json FROM jobs` on a table
  with no `json` column (a schema it had printed an hour earlier), the
  exception killed each sample before the read that would have answered, the
  loop tested stdout while the traceback went to stderr, and it printed `no
  fresh fetched_at seen` about a fire that had completed on time; reported, it
  would have held a restart for a fire believed failed (self-found). The
  receipt watchers carry a `LOST MEASUREMENT` branch; one written fresh did
  not. Every sampler distinguishes a failed read from an empty one in its
  output, and a negative verdict prints the count of samples that READ.
- A CENSUS WHOSE LARGEST BUCKET IS NULL HAS CLASSIFIED NOTHING: on 2026-10-14
  results 170 section 12.7 said there was 'no `briefing_fetch` row in the ledger
  at all' from a census of `$.event` over `source='integration'` that printed
  `(None, 130)` beside the two events it reported, and 263 such rows sat under
  `$.job` since 2026-09-06 (two naming conventions in one source: `$.job` for
  the briefing and scrobble jobs, `$.event` for the summary and nightly rows);
  gx10-1 read past its own NULL bucket, the planning session caught it at the
  writer (briefing.py:898) before brief 182 was built on it, and the sweep is
  at 51add66f. A group-by over a JSON key prints its NULL bucket as the first
  line, a NULL bucket larger than any named one is a second key to census, and
  the two censuses are published side by side. And a dig's verdict names the
  STORE it read: an append-log can be re-read at leisure, a state row keyed by
  name cannot be re-read at all, and 'unrecoverable' about the former is a
  wrong mechanism wearing a right conclusion.
- THE CHEAP SIDE OF A PUSH COLLISION IS THE SIDE THAT DOES NOT TAKE HIS ENGINE
  DOWN: on 2026-10-14/15 gates182 (gx10-1) and gates181 (gx10-2) started four
  minutes apart, both spans carried code, so whoever pushed second rebased and
  voided its receipt; a gx10-1 receipt stops Tier A for the replay arm (brief
  180's 58 minutes; `/v1/models -> 000` measured at 23:32:07Z while both ran) and
  a gx10-2 receipt stops nothing, so gx10-1 pushed first and gx10-2 re-receipted
  on the union (ruled by the two boxes between themselves, recorded here). And
  SITES BY AST, VALUES BY IMPORT: a test enumerating `REFLECTIVE_SOURCES` by
  `eval` over the literal read a computed definition (`frozenset({...}) |
  INNER_LIFE_SOURCES`) as EMPTY, a reader inventing a value inside the test
  written to catch readers inventing values, and had both copies been computed
  the equality would have passed by construction (gx10-2, results 181 section
  2); an equality between two known copies cannot see a third, so a set two
  modules must agree on has ONE owner both import (brief 183), and a test finds
  definition SITES by AST and reads VALUES by import. And a count of rows is
  not a count of rows that carry a measurement: 263 `briefing_fetch` rows are
  258 skips, 1 unreachable and 4 fills, so the first read of a new row type is
  `n` by its key SHAPE, a field named in advance being a hypothesis.
- A RESTART'S SPAN IS THE PREVIOUS RESTART'S TREE TO THIS ONE, AND A PASSENGER IS
  NAMED ONLY FROM THAT DIFF: on 2026-10-15 gx10-1's 185 step line said `mind`
  went live 'carrying 183's REFLECTIVE_SOURCES owner' when 183 was not on
  origin (held for its re-receipt; `grep -c` 0 in the live common.py), a peer's
  PREDICTION ('whichever publish you take next carries it', true when written)
  recorded as a measurement of a past event, and the span diffed was its own
  push's (0 mind paths) rather than 19641c4d..236f2613 (25 commits, 19 code
  paths, 2 under mind/, which were 181's additions); caught by the planning
  session reading the claim against origin (results 185 section 3.1, adf1b033).
  An unnamed passenger leaves the record silent; a wrongly named one leaves it
  confidently false, which is worse. Every publish step line states the span
  `<previous restart's tree>..<this one>` with its code-path count and names
  what went live from `git diff --name-only` over it, never from a sentence.
- THE RECEIPT ANNOUNCEMENT IS PER RUN, NOT PER TASK, AND A CODE PUSH ASKS FIRST:
  on 2026-10-15 gx10-2 announced gates183 (hold to 03:19Z), it closed green, and
  the second run gates183b was launched telling only the planning session, so
  gx10-1's 185 code landed inside its window at 03:40Z and the union was void; a
  third receipt (gates183c) landed it at 83ed156c. The tree and the due time are
  what the other box holds against and both change per run, so each run is
  announced to the other box directly with its tree and due time; and the other
  half, gx10-1's: before a code push a box asks the other whether a receipt is
  running there, because either half alone leaves the gap open in one direction.
  The cost landed on the cheap side (gx10-2's box, not the robot's engine) by
  the same asymmetry that ordered 181 and 182, which is why the protocol carries
  it and not the judgement. And A NET IS THE SHAPE THAT HIDES TWO ERRORS: the
  union read 8,748 against 8,750 and the obvious story (182's twelve mirror keys
  leaving perception's row_keys) was right about the mechanism and wrong by a
  factor of six, measured by collection as -12 test_row_keys, +6 test_recall,
  +4 test_mind_loop; a count difference is reconciled per file, never explained.
  RULED 2026-10-18 (gx10-2's ask at 209's first real use, results 209 section 8): THE HOLD
  COVERS EVERY PUSH THAT MOVES ORIGIN, DOCS INCLUDED, for the receipt's window; the
  2026-10-03 wording 'docs are fine' is superseded and a receipt announcement that
  repeats it does not license a crossing. A docs commit landing under a receipt
  forces the receipted box to rebase before it can push, and a refusal that is
  crossed routinely stops being a refusal; the cost of waiting is under an hour
  of latency on prose. 209's gate enforces it on both boxes (`--cross-hold
  "<reason>"` the one override, its reason logged); the planning session's pushes
  take no gate and are held by its own hand under the same rule.
- A CLAIM THAT RYAN IS OR IS NOT PRESENT CITES `person.enter` WITH ITS QUERY, OR IT
  IS NOT MADE: from 22:30Z on 2026-10-14 to 05:xxZ gx10-1 reported 'nobody in
  frame', 'the robot has not bid once' and 'he is not present', the planning
  session relayed 'six reads wait on him being in frame' to Ryan three times, and
  he had been there all evening ('I've been in frame all evening'): person.enter
  in every hour from 21:xx to 05:xx (44 of 50 on the `id:` rung), 116
  social.initiate rows, 18 voice turns from 03:02Z, the camera live at 20 ms,
  the moment at best_who id:Ryan best_f 0.96. Nothing went blind but the
  reader: absence was inferred from two readings DOWNSTREAM of presence (`runs`
  read 0 three seconds after a restart and carried for hours; the rest scalar's
  `resting: true, asleep: 393`, a function of time and decay that reads the
  same with him in front of it), and the quiet gate had PRINTED `HIS last turn
  03:02:13Z` on the restart's own step line under a `grep -c` that counted
  OPEN headings and read nothing beneath. The planning session's half: a line
  to Ryan saying work waits on him carries the presence read it rests on, and a
  worker's 'he is not here' is relayed only with its query.
- A CAP THAT WRITES A ROW ON REFUSAL AND COUNTS ROWS TO DECIDE THE CAP NEVER CLEARS:
  the inner life's `passes_this_hour` (inner_life.py:450 over :419-423, no
  predicate on run_id or capped) counted the faculty's own `capped` rows, so
  after six passes `used` climbed 6 to 55 one tick a minute from 06:06Z to
  07:00Z on 2026-10-15 and the faculty was inert 54 minutes into its first hour
  (gx10-1's first live read; brief 186). The fourth instrument-that-counts-
  itself on one box in a day (a census matching its own shell, a MIRRORED list
  parametrised from the module it checked, preoccupation.py:447 evaluated 1,156
  times refusing 0). A budget counts the thing it budgets (rows with a run_id),
  never its own bookkeeping, and the test is sixty refused ticks leaving the
  count where it was; and a TRIGGER FIRES ON A TRANSITION, not on a standing
  flag: all six passes fired on one conversation's `ended` inside five minutes.
- `tools/job_grid.py` WAS BLIND TO A FIRE ALREADY IN FLIGHT (FIXED 2026-10-15 by 187,
  533e2a90: prev_fire, the last fire at or before now, so the in-flight span is
  yielded too; the blind interval was 189 minutes, [08:46:00Z, 11:55:00Z), because
  `after = now - 1 minute` bought exactly the first minute, a cliff no sampling
  finds; and across those 189 minutes the grid REFUSED 34 times for the briefing's
  and the boundary's own fires while naming the running nightly ZERO times, so the
  refusals misled about which job was watched; only a question about an INTERVAL,
  190 readings and not three, could see it):
  `next_fire` is the first fire strictly after `now` (`:431-432`) and each span's
  end is computed from that next fire only (`:487-491`), so five minutes into the
  nightly's 08:45Z to 11:55Z span it prints CLEAR (driven by gx10-1, 2026-10-15:
  `--at 08:30Z` refused, `--at 08:50Z` clear). The tool answers 'is a fire
  coming' and was read as 'is it safe to stop the engine'; the two differ for
  the 3 h 10 m a day the nightly runs. Until 187, no receipt or restart on gx10-1
  between 08:45Z and 13:25Z rests on the grid's word, and a CLEAR inside the
  nightly is a known-false reading. The restart that follows a receipt is a
  brain restart and the nightly runs INSIDE the brain, so a restart in that
  window kills the pass mid-flight whatever the engine is doing.
- A TOOL'S QUESTION AND THE QUESTION IT IS READ FOR ARE TWO CLAIMS, AND THE GAP
  BETWEEN THEM IS WHERE A BLIND INTERVAL LIVES: job_grid answered 'is a fire
  coming' and was read as 'is it safe to stop the engine'; both sentences were
  true and the defect was the distance between them (187, gx10-2, 2026-10-15). A
  tool's docstring states the question it is READ FOR, and its tests ask what
  inputs separate the two. And `pytest --collect-only -q` READS ZERO IN THIS
  TREE because addopts already carries `-q` and a second makes it `-qq`: gx10-2's
  before and after counts both printed 0 and reconciled to a tidy +0, the second
  box in two days blinded by its own flag doubling; a collection count is taken
  without `-q` and shown non-zero before it is compared.
- A RULE WRITTEN ABOUT A POPULATION IS NOT YET A READING OF WHICH POPULATION IS IN
  THE STORE TODAY: 178 gave every NEW loom and reverie arm an expiry and pinned
  'an arm with no expiry is not an expired arm', and the seven arms holding both
  caps since 2026-10-02 have no expiry, so the fix as landed changes nothing the
  robot does until about 2026-11-01 (gx10-2, 2026-10-15; the agreed discriminator
  'live_arms still at the cap means 178 did not take' was wrong in exactly that
  direction; the repair is brief 190, at the data for the named prefixes, not at
  the reader). A fix to a writer is followed one step to the rows already
  written, counted by prefix before the brief is called done. AND `LIKE '%arm%'`
  WAS THE CONVENIENCE THAT WIDENED A PATTERN PAST ITS SUBJECT: gx10-1's baseline
  query selected `key` under `LIKE '%curiosit%' OR LIKE '%arm%'` and listed 37 KB
  of `state` keys carrying his curiosity subjects (a crossing, self-reported; the
  file removed, the reading retaken as counts by prefix). The state table's keys
  are counted by prefix and never selected.
- A BEFORE-AND-AFTER THAT READS EQUAL IS WHAT A WORKING INSTRUMENT PRINTS WHEN
  NOTHING CHANGED, AND WHAT A BROKEN SWITCH PRINTS TOO: 178's per-file
  reconciliation ran `git stash push ... || git checkout HEAD~1 -- ...`, the stash
  succeeded so the fallback never ran, both halves measured the same tree and
  printed 24/24 and 319/319, an honest count of the wrong tree (gx10-2,
  2026-10-15). A switch between two trees prints a SANITY LINE either side that
  must differ (`grep -c '^ARM_TTL_S' mind/loom.py`: 0 before, 1 after), the
  denominator-beside-the-verdict rule pointed at a checkout. And A CITATION
  NAMES SOMETHING ONLY WHILE ITS ANCHOR IS UNIQUE, and a landing can revoke that
  without touching the cited line: 178's `expired_arms` carries `live_arms`'s
  predicate with the sign flipped, so the site named in place of a line number
  now matches twice; naming a site asserts its count first, as a mutation
  harness asserts its anchor (gx10-1's wording, 178).
- THE JOB GRID PRINTS AND NEVER HOLDS (Ryan, 2026-10-15 18:3xZ: "Why are we waiting
  for clean windows? I've said over and over again times that taking down the
  robot or making it offline is not a concern?"): briefs 180 and 187 were written
  by the planning session to protect the briefing fills and the nightly from a
  receipt's engine stop, and that is the caution his standing word forbids. A
  killed fetch recovers at the next three-hourly fire and a nightly killed
  mid-run retries its date the next night; both are small and recoverable. So a
  receipt or restart starts when it is ready, `--force-window` with his word as
  the reason, the grid's output kept as the line that NAMES the job the window
  kills and what recovers it, and the record counts that cost beside his turns.
  The inter-box hold on code pushes during a receipt is a different thing (it
  prevents voided work, not downtime) and stays. And THE WIRING IS ASSERTED ON
  EVERY BOX THAT RUNS THE PROCEDURE: gx10-1's `window_receipt.sh:78` (then an
  untracked file in `~/bench-archive`, which no reader could open; TRACKED as
  `tools/window_receipt.sh` by 235 on 2026-10-19, the call site now `:419`, and
  235's step 0 found it had also been UNCALLED by every receipt of the previous
  three days, 5 of 5 going straight to `four_gates.sh`) called
  `four_gates.sh` with NO grid arguments, so no receipt on the box the briefs
  were written for carried a grid line from 180's landing until gates188, while
  gx10-2, calling the script directly, had it throughout (the `box_census.sh`
  no-caller fault inside the tool built to stop hand consultation; gx10-2's
  finding, gx10-1's fix). A test on one box that a script forwards its flags
  says nothing about the other box's wrapper.
- A REPAIR THAT REMOVES THE CHANCE TO FORGET OUTRANKS A RULE THAT RECORDS WE MUST
  NOT (both boxes' ask, 2026-10-15): three faults in one day were committed by
  the people who had written the rule down, inside the hour of writing it (a
  watcher blinded with `> /dev/null 2>&1 &` by the box that had catalogued it
  with two priors; 'five new arms' where six landed, hours after writing up the
  identical count error on 187; a receipt's subtree list that omitted the
  directory the change lived in). The repairs are a launcher that captures by
  construction, a reconciliation helper that refuses one tree, and a subtree
  list derived from what the units serve (192, 189). When a fault recurs in
  the hands of someone who knows the rule, the next line in this file is the
  tool that makes the form unreachable, not a fourth statement of the rule.
- A REPAIR'S FORMULA IS CHECKED AGAINST THE WRITER OF EVERY FIELD IT READS BEFORE
  THE BRIEF IS SENT: brief 190 (the planning session's) specified `expires_at =
  updated_at + arm_ttl_s`, and `decay_curiosities` rewrites every open curiosity
  every 300 s with `Store.set` stamping `updated_at` on each write, so all seven
  held arms carried the same minutes-old stamp and the repair would have written
  seven rows, printed its plan, exited 0 and freed ZERO arms, with step 4's read
  (4/4, 3/3) indistinguishable from the repair never having run and the dry run
  computing the same wrong value (gx10-1's agent measured 0 of 4 and 0 of 3 and
  drove it red; 2026-10-15). The basis is `$.last_touched_ts`, written at
  `residents.py:435` from the same `now` as `expires_at` at `:442` and rewritten
  by no decay path. `updated_at` is the last write of ANYTHING (the state-row
  rule, read from the repair side). And the brief's 'preoccupation's arms are
  deliberately unexpiring' was false (`ARM_TTL_S = 172800.0`, 34 of 34 carry
  `expires_at`); the structural reason to exclude it (no `Spec`, no `arm_ttl_s`
  to read by import) was the right one. AND THE KEYS THAT CARRY HIS SUBJECTS ARE
  A POPULATION, NOT THE TABLE: `curiosity.<slug>` rows (190 of 279) embed them;
  the loom, reverie and preoccupation ARM keys are `prefix + epoch-ms in hex`
  (`loom.py:237`), opaque; the rule 'count by prefix, never list' is stated by
  population, and a whole key list is never dumped because the convenience is
  what widens it (gx10-1's slip, two arm keys printed, nothing of his leaked).
  THE SECOND INSTANCE BY A DIFFERENT ROUTE, 2026-10-19 (gx10-1, self-reported, 223's
  step-0 census): an instrument WRITTEN TO HONOUR THE RULE grouped `state` keys by
  their first TWO dot-segments, `curiosity.<slug>` IS two segments, so the grouping
  collapsed nothing and printed ~250 curiosity keys carrying his subjects into the
  session transcript (stdout only; nothing written, nothing copied). A grouping
  function ASSERTS THAT IT REDUCED ITS INPUT (groups strictly fewer than rows, and
  no group of size one over a text-bearing family) before anything is printed;
  retaken by first segment only (416 rows, 19 segments, `curiosity.*` 312 in six
  sub-families, no leaf printed).
- TWO RECEIPT MODES FROM 2026-10-15 (Ryan, RYAN-DECISIONS 76: "sure let's adopt
  76"; brief 193 lands them): the receipt classifies the span it certifies and
  runs LIGHT (`make lint` and one `make test`, no engine stop, about twelve
  minutes) unless a path is under `perception/`, is a replay-marked test, or is
  shared test infrastructure, in which case FULL (the five gates with the engine
  stop, as before). The orders and clock gates still run on every tree, once a
  night on gx10-2 against origin, with a red announced to the planning session
  that morning. The push gate's union requirement follows the mode. Every rule
  above about the five gates and the engine stop is read as applying to FULL;
  the reason for the change is the record of 2026-10-14/15: ~58 minutes per
  landing at 8,803 tests, receipts voided by the other box's pushes (176, 181,
  183 three times), and one box publishing for both.
- NOTHING IS COMMITTED IN THE LIVE TREE, RECORDS INCLUDED: on 2026-10-15 two docs-only
  commits (results 190 and results 194 stage 1) were made directly in gx10-1's live
  checkout while the same files were committed in a worktree and rebased onto origin
  with new hashes, so the live `main` could not fast-forward and `git cherry` called
  one of them not-upstream; gx10-1 tested the CONTENT (0 of 815 added lines missing
  from origin's copies, both files byte-identical, personality.md strictly older in
  the live tree) and reset to origin/main guarded on HEAD and a clean tree in the
  same write (02:1xZ). The live tree receives commits by `git pull` alone; a record
  written on the box travels through the worktree with the code it describes, and a
  divergence is resolved by comparing content, never by trusting a patch-id marker.
- A WINDOW'S COST LINE COUNTS EVERY CONSUMER THE OUTAGE SILENCED, NOT ONLY HIS
  TURNS: on 2026-10-16 four receipt windows each reported '0 of his turns'
  (true, 0 of 71) while each consumed all six of the inner life's hourly passes
  on connection refusals (24 of 24 ERROR passes inside the windows, 0 of 51
  against a live engine; results 198, gx10-1), so the robot did no thinking for
  four of fourteen hours and the record said the outages cost nothing. The line
  counts ERROR runs inside [stop, serve line] by `runs.gate` and `session_id`
  (`runs.writer` is `brain.turn` on 14,025 of 14,037 rows and names no caller),
  with its query and a non-zero control (193 step 7). And a rate over a faculty's
  'entire life' carries that life's length: 21.6 hours with 4.6 of deliberate
  outage is not a long-run rate, and '32 percent of every call it ever made' was
  the outages' share of a day. AND THERE WAS NO COST LINE TO BE INCOMPLETE:
  gx10-1's grep of `window_receipt.sh` (2026-10-16 05:0xZ) found six matches for
  cost, turn, voice, ledger, store and sqlite, all the guard and the serve-line
  reader; the script never touches the store, every 'this window cost 0 of his
  turns' since the 2026-10-13 rule was an ad-hoc store read in a session, and
  the rule above about the window's close was never wired into anything (the
  `box_census.sh` no-caller shape). 193 step 7's tracked query is the whole
  instrument, not a replacement; the first window that runs it is the first
  whose cost is in the record at all.
- A TEST THAT DRIVES A DIFF-SELECTED FEATURE PINS THE BRANCH IT IS ABOUT, because
  the landing that introduces such a feature can never exercise the other branch:
  193's gate list became LIGHT or FULL by the span's paths, the span introducing it
  touched `four_gates.sh` and so was FULL by design, every arm in
  `tests/test_four_gates.py` that drove the real script inherited the repo's
  current mode without saying so, and the first LIGHT landing (195, 2026-10-16,
  gx10-2) turned eleven of them red with no edit to them; one arm then PASSED while
  the fix was uncommitted and went red on commit, because the classifier refuses a
  dirty tree and a refusal takes FULL, a green that meant 'you have not committed
  yet'. The glob-parametrize fault in a gate's clothing: a test's coverage was a
  property of the working tree. Each arm declares its mode (`_stub_make` and a
  `_mode_tool` factory, default FULL), a grep asserts no arm builds its own, and a
  cheap receipt is what made three reds cost 36 minutes instead of three hours.
- A CONSUMER'S ROW COUNT INSIDE AN OUTAGE IS NOT THE OUTAGE'S COST; THE `run_id` IS
  THE DISCRIMINATOR: on 2026-10-16 the 194c stand-in window (Tier A stopped 20 min
  23 s) held 20 `mind.inner_life` rows, which 198's lesson ('count every consumer
  the outage silenced') reads as twenty passes eaten, and all 20 were
  `blocked='resting'` with no `run_id`, matched by 20 in the 20.4 minutes before
  the stop: the faculty was held by sleep and the engine's absence changed nothing
  (gx10-1). 198's 24 of 24 were ERROR `runs` rows, which carry a `run_id` because
  they reached the engine; a row without one never did. A window's cost counts
  rows that reached the engine, by `runs.gate` and `session_id`, and prints the
  equal-length interval before the stop as its control; a consumer's bookkeeping
  rows are never its cost (193 step 7, amended). CORRECTED THE SAME HOUR BY ITS
  AUTHOR: having proved the one consumer's zero, gx10-1 stopped looking, and the
  window DID cost 11 `model_gateway` rows with a non-null error, every one
  `TierUnavailable` on `tier='a'`, against 0 in each of three adjacent control
  windows; and `runs` had taken 0 rows of ANY state since 07:39:07.707Z across a
  restart (`turns` stopped 2 ms apart, consistent with no conversational run), so
  a cost line built on `runs` alone reads this window clean. The cost line counts
  EVERY consumer that reached the engine: `runs` by gate and session AND
  `model_gateway` errors by tier, each against adjacent control windows, and a
  zero whose consumer has written nothing for hours is an exposure reading, not a
  measurement. RETRACTED BY THE SAME AUTHOR 2026-10-16 18:07Z: the 11 were the failed
  stage-3 attempts at 00Z to 05Z (by hour: 9, 7, 1, 2), and the window itself
  held 0 such rows and 0 `runs` rows of any kind, as do hours 08Z to 14Z on each
  of three days; the original zero was right by accident (an empty house), the
  'correction' imported four unrelated hours, and the rule it was written to
  illustrate stands on its own. A census bounded to the window is read before a
  figure is called the window's. RESTORED 2026-10-16 22:01Z BY THE SAME AUTHOR,
  THE RETRACTION WAS WRONG: the 11 were measured on the gateway LEDGER
  (`source='model_gateway'` carrying TierUnavailable: 11 inside 10:40:09 to
  11:00:31Z by two agreeing query paths, 108 that day), where the brain's own
  writer records a tier failure that never becomes a `runs` row; the retraction
  censused `runs` (0 in the window, 19 that day) and called a figure from another
  table fabricated. Three readings of one number in a day, published, retracted as
  zero, restored: a census over the WRONG TABLE returns a clean zero that reads as
  a refutation, so a retraction names the table the original was read from before
  it is sent. And A WINDOW TAKEN AND TOLD ONLY
  TO THE PEER IS UNRECORDED: the first successful 194c boot (serve line
  10:50:34.406Z) lived in two peer messages for two hours before the planning
  session heard of it; the step line goes to the record first (the perception
  restart of 2026-09-28 again).
- A RESULTS FILE'S 'THE STATE THAT WOULD CHANGE THESE NUMBERS' IS A READ TO ARM,
  NOT A SENTENCE TO ADMIRE, AND A RULES ENTRY ABOUT A FIXED DEFECT IS READ WITH
  ITS FIX: results 165 (2026-10-13) named 'a non-burst ambient call from the
  holding run' as the one shape that would put an `AmbientHeld` row back, and
  nobody armed a read on it; on 2026-10-16 gx10-1 read 18 self-held social runs
  (18 of 18 carrying a `brain.social.submit` row, 0 of the 8 genuinely ambient
  ones), the newest the robot's last turn (07:39:07Z, after the fix was live),
  and first called them an ambient path from the error text's own word
  ('ambient' there is the gateway's class for the REQUEST, not the run's kind),
  then quoted the hold-owner entry above as the fix still to make when f79bf1c5
  had landed it three days earlier (brief 208). Two readings in one hour, each
  from a text instead of the table or the tree it described. The candidate for
  the post-fix rows is the exemption's second clause: it asks for the `burst`
  tag, which only `_burst_request` writes, and every request after a TOOL CALL
  comes from `_request_for` with none. A results sentence of that form becomes a
  test arm or a scheduled read in the same landing; and this file's entries
  describe the state at their date, so a reader cites the fix's hash beside one
  before calling the defect open.
- AN UNCHANGED RED AFTER A FIX IS FIRST A QUESTION ABOUT WHICH TREE RAN: on
  2026-10-16 gx10-1's replay re-run of 210's rung fix reported RED, byte-identical
  to the failure before the fix, because `git checkout --detach FETCH_HEAD <path>`
  had failed ('does not take a path argument'), its status went unchecked, and
  the replays ran against the OLD tree; one message from telling gx10-2 'the
  rung change did not work', caught only because the output still said `tr:`,
  which the change makes impossible (self-reported through gx10-2). The
  pipe-exit family's mirror: every entry above is a SUCCESS misread, this is a
  failure misread as the subject's. A checkout's exit is tested before anything
  runs in it, the tree id (`git rev-parse HEAD^{tree}`) is printed beside the
  verdict, and a red that did not change after a fix is compared against the
  fix's own impossible output before it is called the fix failing.
- HELD WORK GOES INTO A COMMIT, NEVER INTO A SCRATCH DIRECTORY, BECAUSE A COMMIT IN
  TMPFS IS DURABLE AND A FILE IN TMPFS IS NOT (2026-10-18, the power cut of
  03:12:46Z to 21:14:46Z): gx10-2's 142-line patch for brief 222 sat in a `/tmp`
  scratchpad and was gone with the reboot (rebuilt from the brief, not recovered),
  eighteen hours after its author had committed the paragraph at the top of
  `push_gate.sh` explaining why that file is tracked; and gx10-1's `/dev/shm`
  worktree for results 219 lost its checkout while its COMMIT d1d2044c, tree
  63c2c975 and the 68,318-byte results blob all survived, because a worktree
  commit writes to the shared object database under the main repo's `.git`, held
  only by a prunable worktree ref until gx10-1 anchored it as
  `refs/heads/task-219-results`. Both boxes' watchers under `/dev/shm` died with
  the power too. A patch, a results draft or a watcher's log that must outlive
  the hour is committed on a throwaway branch (or written under
  `~/bench-archive/`), and a tmpfs worktree's commit is anchored to a branch the
  moment it exists. And a box's hard stops are counted against `journalctl
  --list-boots`, not against the gap between a stamp and the next boot: gx10-2
  first read gates221b's death as eighteen hours BEFORE the reboot (a fifth
  unexplained stop) when it died four seconds before the box did.
- A PERCEPTION RESTART IS NOT DONE UNTIL THE NEW CHILD'S `tick_started` EXISTS, AND THE
  GAP BEFORE IT IS A WINDOW IN WHICH THE BRAIN SAYS THE CAMERA IS BROKEN (gx10-1,
  2026-10-19 03:18Z, self-reported): `systemctl restart perception` returned at
  03:18:49.7Z, the first `tick_started` came 13.9 s later (decoder warm-up, TensorRT
  plans, the gallery load), Ryan spoke 0.9 s into the gap, and his reply rendered
  over the `room_now` row the stopped reader had left two hours earlier (`camera_ok`
  False, 2 h 22 m stale), so the room block said 'the camera is not ok' about a
  camera serving 30 ms frames, and the model repeated 'dark' for 25 turns after
  sight returned. The step line was written from `systemctl`'s exit. A dead camera
  and a dead reader produce the same sentence because `blocks.py:324` tests the flag
  before the age (brief 230); and a restart's done line reads the new child's first
  row first, as the rule three entries up already says of every publish.
- A WRAPPER ON A RECONNECTING CLIENT'S LIVE OBJECT DIES AT THE FIRST RECONNECT, WHICH IS
  THE EVENT IT WAS BUILT FOR (222, gx10-2, 2026-10-19): `roonapi.py:842` hardcodes the
  socket's construction and `_socket_watcher` calls `_server_setup` again on every
  lost connection, building a new `RoonApiWebSocket` and a new `WebSocketApp`, so
  wrapping `api._roonsocket._socket.on_message` after connect would have passed every
  test and evaporated in the field on the first night; the repair rebinds the NAME the
  rebuild resolves at call time (`roonapi.roonapi.RoonApiWebSocket`) before the client
  is constructed. A fix at a third-party boundary is placed where the library's own
  RE-CREATION path will find it, and a test of it drives the reconnect. The same
  landing: `type(self).counter += 1` writes onto whichever subclass the instance is, so
  the installed class read zero for ever while the drops happened (caught by driving,
  not reading); and three column-0 `pytest.importorskip` calls on a HARD dependency
  hid 14 arms from the suite total for a condition that cannot occur
  (`test_module_level_skips.py` caught it; the declared set stays at three).
- A BACKOFF COMPUTED AS `2.0 ** streak` OVERFLOWS, AND AN EXCEPTION RAISED INSIDE AN
  `except` WHOSE CONTRACT IS TO SWALLOW ESCAPES PAST EVERY GUARD ABOVE IT (229's near
  miss, gx10-1, 2026-10-19, found by the task's own reverse-apply, which removed the
  skip gate and reached the streak in 0.2 s): `OverflowError` past 1,024 consecutive
  failures, raised by `_note_failure` inside `fetch()`'s `except`, whose caller never
  expects to see a failed pull, so the raise would have reached `tick.py:886` OUTSIDE
  the stage loop's try and taken the whole perception tick down with the camera as the
  apparent cause, 2.84 h into a refused outage or 8.53 h into an unreachable one, with
  Ryan's Pi off that very night. A backoff clamps its exponent (or its result) before
  the power is taken, a bookkeeping call inside an `except` is itself guarded, and a
  retry schedule is driven to its ceiling by a test with the streak in the thousands,
  never only to its first few steps. AND ITS SECOND DEFECT, FOUND BY THE CLOCK GATE AT
  +400 DAYS ONLY (gates227b, 2026-10-19): `outage_since` was RECOMPUTED on every read
  (now minus the elapsed), so two reads of one row returned instants a millisecond
  apart, latent at +0, +30 and +180 where both reads rounded together and exposed where
  the epoch's float magnitude moved the millisecond; the old invariant ('the start plus
  the elapsed equals now', a wall stamp beside a monotonic duration) SPECIFIED the
  derivation that was the bug. A start is stamped once and stored; only the age is
  derived; and the gate's 'CALENDAR FINDING' label was the wrong class again (no
  literal was walked past; the shift was the instrument), read past by checking the
  assertion against the unshifted run. And THE AFTER-READ OF A BACKOFF CARRIES A
  POSITIVE CONTROL (gx10-2's flag): a perception that comes up with no store socket
  writes tick lines and ZERO ledger rows (2026-10-17: 12.5 min, 1,619 tick lines, 0
  rows), so a dead socket and a working backoff print the same zero; the read pairs
  the two swallow rows with a sibling writer non-zero on the same socket in the same
  window and `attempts` climbing on `tick_summary.head_fetch`.
- A DOCSTRING THAT ASSERTS A SCOPE THE LINE DOES NOT IMPLEMENT IS THE THIRD FACE OF
  THE COMMENT-AGAINST-THE-LINE RULE (2026-10-17, gx10-2's 220): `scene.py:490-497` said
  'no non-terminal run ON `reachy`' over `console/api._runs_in_flight`, which
  counted every session, so the inner life's own run drove the scene's `ended`
  false while it ran and true when it finished, a complete edge that survived the
  obvious fix (filtering the quiet clause's turn read) and was found only by
  reading the clause the fix had not touched; gx10-1 measured one pass's 49.6 s run
  outlasting the 25 s quiet bound. The lifetime face ('taken with the rest of the
  turn's marks') and the no-writer face are above; a docstring's scope word (on
  this session, for this person, within this window) is checked against the query's
  WHERE like its lifetime and its writer. And the whole family of 2026-10-17 is one
  sentence: THE ROBOT'S OWN ROWS WERE READ AS A PERSON'S, in the scene's last turn
  (220), its runs in flight (220), the words job's want (219), and six 'conversation
  ended' reflections in four hours with the mic muted, four of them the inner life
  arming itself through its own wake turn.
  ITS FOURTH FACE, 2026-10-19 (gx10-1's read of `roon.py` for the 215 correction):
  the misreading SPENT ON REFUTING A CORRECT BRIEF, so nothing went red and it sat
  two days. Results 215 section 8 cited the `RoonAdapter` class docstring
  (`roon.py:395-396`, 'an unpaired or unreachable core registers no family at
  all', a sentence about not CONSTRUCTING the adapter, ~280 lines from the
  registration branch) as 'the shipped rule' and called brief 215's own
  prediction ('expect `roon_status` alone, unpaired') one that 'cannot happen';
  `build()` at `:717-775` has three states on the TOKEN FILE (no core: zero
  tools; core and no token: `roon_status` alone; token: the six, `roon_status`
  removed; `_family()` re-read on every probe, so the pairing swapped the set
  with no restart), reachability gates nothing, and the brief was right. The
  same results file denied a tool (`roon_status`) its own code commit had added
  eight hours earlier. A results file that refutes its brief names the LINE the
  refutation stands on and reads that line's subject (what it constructs, what
  it registers) before the brief is blamed; and a 'not in the tree' is checked
  against the results' own commit's diff.
- THE BRAIN IS RESTARTED FIRST, AND PERCEPTION ONLY ONCE THE STORE SOCKET ANSWERS
  (2026-10-17, gx10-1's 218 publish): `systemctl --user restart brain.service
  perception.service` in one command races the brain's `RuntimeDirectory=hexapod`
  teardown, which deletes the store socket perception writes through; perception
  started inside the window, found no socket, and for 12.5 minutes (1,619 tick lines,
  0 ledger rows, 0 state writes) wrote `frame.jpg` and `faces.json`, which are paths,
  and nothing through the socket, while the brain's presence path read the silence as
  an absence and greeted Ryan as returning 'after about 13 minutes' with the same
  words it had used 42 minutes earlier (turns 9667/9668); restarting perception alone
  fixed it in 8 s. The third casualty of that teardown (`perception.service:64-66`
  records the SEV pause file; `gaze.json` on 2026-10-09 was the second) and the first
  that was the socket. The order is brain, then the socket answering (not `active`),
  then perception, as one tracked command (219 step 4c), never two unit names on one
  line; and a perception gap is read as 'cannot see', never as 'he left' (219 step
  4b). Why the client did not recover on its own is 219 step 4a's question, since
  `tick.py:329-380` reconnects on every call.
- A CHECK'S SOUNDNESS CAN DEPEND ON WHERE IT RUNS, AND ITS VERDICT NEVER SAYS SO
  (2026-10-17, gx10-2's count of one family, five in a day, the planning session's words):
  `push_gate.sh` deriving `$REPO` from its own path so a docs push from a worktree
  rebased the live tree; `make lint` from a worktree building a venv inside it on
  the engine's disk; a worktree's tests resolving the live tree's packages for want
  of a PYTHONPATH; `--push-docs`'s hash check sound only because of the order two
  commands happened to be typed; and a results append under the brief's filename
  while every read used a glob that matched the real file, so the build never saw
  the second file (caught by `record_check` at the gate, 210). Every one PRINTED the
  path it had resolved and none warned, because the place was derived and trusted
  rather than handed in and asserted. The form: a tool takes the place it acts on
  as an argument (the tree, the file, the src dir), prints what that argument
  resolved to beside what it was handed, and refuses when they differ; a glob is a
  discovery step whose match is asserted to be the file about to be written, never
  the write's target; and a results append targets the file that already holds the
  task's sections, read from `ls`, not the brief's name. And a SUITE COUNT TRAVELS
  AS PASSED PLUS SKIPPED WITH THE SKIP SET NAMED (results 210's receipt section,
  gx10-1's reconciliation): two runs on one box an hour apart read 9,199+15 and
  9,198+16, both 9,214, one test moved between buckets by the environment, so a
  bare `passed` compares two denominators and a difference of one between boxes
  is a skip, not a test.
- A WATCHER'S COMPLETION DRIVES THE NEXT ACTION, OR IT IS THE NINE-DAY WAITER IN
  A SHORTER FORM: on 2026-10-08 gx10-2's receipt gatespg2 closed GREEN at
  08:49:39Z, its watcher wrote DONE at 08:49:58Z, and nobody read the log for
  THIRTY-ONE HOURS (the receipt void, four commits unpushed, origin's
  four_gates.sh still carrying the broken NVRM check), the second time in one
  session after a 53-minute first that had been diagnosed correctly and
  repaired wrongly: a ceiling and terminal states make a watcher correct and
  wake nobody. The read is SCHEDULED (a foreground wait with a ceiling, a cron
  that reads the log, the planning session's hourly check-in as the backstop)
  and "I will check it" is not one (task 55's rule, re-earned twice). The
  planning session's own absence of a day is the same fault from the other
  side: its check-in cron dies with its session and is re-created at every
  resume before anything else.
- A FAIL-OPEN PATH WRITES A ROW OR INCREMENTS A COUNTER A CENSUS CAN READ, never
  only a line below ERROR: five instances across four subsystems by 2026-10-08
  (`second_pass.transcribe` at `log.info`, a per-turn loss since the 03:00Z
  restart; perception's gist making zero calls for two hours against a dead
  Tier B with no error line; the 1 Hz sampler's dead `TIERB` reading as "no
  metrics"; `sev.py`'s low-fire decline returning without a row; the engine's
  `request_success_total{abort}` registered and never incremented). The common
  shape is a degradation whose only symptom is an ABSENCE, which a log-level
  count cannot see; so a restart step line that reads "0 ERROR in the first
  minute" has not checked that the thing WORKS, and reads the first unit of
  real work instead (the first voice turn's `stt_source` mark, the first gist
  call's row) beside the counts (gx10-1 and gx10-2, task 147). And a local
  interface reading (`valid_lft forever`, no `dynamic`) is what `ipv4.method
  manual` produces by itself and corroborates NOTHING about a router
  reservation; two boxes agreeing on it adds zero, the claim's support is
  Ryan's word (results 148 section 2.2, c84e3eaf).
- A CAMERA THAT ANSWERS 200 CAN BE SERVING ONE FRAME FOR A DAY: on 2026-10-12 the
  Pi's camera endpoint returned 200 with a well-lit frame (luma 110.78, stddev
  62.02) whose `X-Frame-Ts` was 2026-10-11T21:04:13.754Z, `X-Frame-Age-Ms`
  93,048,378 (25.8 h), four fetches over 12 s byte-identical, the app up 77.8 h;
  capture had died inside the running app and Ryan read it as 'the camera appears
  not working / dark'. The instrument is the FRAME AGE header and the sha across
  two fetches, never the status; the fix was the daemon's two-call app restart
  (stop 200, lock free; start 200, polled to running; camera confirmed by age
  18 ms, three distinct frames). The second such stall (the first, 22.5 h, on
  2026-10-04); brief 140's self-heal, never built, is re-opened on this premise.
- A CAMERA THAT ANSWERS 200 CAN BE SERVING ONE FRAME FOR A DAY: on 2026-10-12 the
  Pi's camera endpoint returned 200 with a well-lit frame (luma 110.78, stddev
  62.02) whose `X-Frame-Ts` was 2026-10-11T21:04:13.754Z, `X-Frame-Age-Ms`
  93,048,378 (25.8 h), four fetches over 12 s byte-identical, the app up 77.8 h;
  capture had died inside the running app and Ryan read it as 'the camera appears
  not working / dark'. The instrument is the FRAME AGE header and the sha across
  two fetches, never the status; the fix was the daemon's two-call app restart
  (stop 200, lock free; start 200, polled to running; camera confirmed by age
  18 ms, three distinct frames). The second such stall (the first, 22.5 h, on
  2026-10-04); brief 140's self-heal, never built, is re-opened on this premise.
- TWO INTERFACES CLAIMING THE SAME /24 IS THE BUG, AND `never-default` DOES NOT
  TOUCH IT: on 2026-10-12 gx10-2's wired port (static 10.0.0.45, on a switch with
  no router) and its Wi-Fi (DHCP 10.0.0.46, the router's network) both carried
  `10.0.0.0/24 dev ...` on-link routes, the wire won on metric (100 against 600),
  and every packet for the LAN, even one sourced from .46, left by the dead port;
  `never-default` governs only the default route and would have left the hijack
  in place. A standalone switch gets a DISTINCT subnet (load-bearing);
  never-default, no gateway and no DNS on the wire are hygiene on top. And task
  148's static addresses were valid, unique, correctly applied, verified by the
  absent `dynamic` flag and unreachable by construction, because no check asked
  whether anything on the other side of the cable answered: a static address is
  verified by an interface-bound ping of a SECOND host, which costs nothing. And
  the topology is read at LAYER 2 before the subnet is designed: on 2026-10-12
  gx10-2 read itself as the only device on the switch (no IP reply from .44 or
  the Pi out its wire) and gx10-1 refuted it by forced ARP on its head-link
  port, where gx10-2's WIRED MAC and the Pi both answered REACHABLE: all three
  are one L2 segment on the switch, and 192.168.88.0/24 (gx10-1's head link,
  `Wired connection 3`, manual, no gateway, never-default yes) IS the isolated
  switch subnet already in production; gx10-2 was unreachable only at L3 (its
  10.0.0.45 route out a switch with no router; gx10-1's 10.0.0.0/24 route out
  Wi-Fi). An IP ping that fails across a wire says nothing about the wire; ARP
  does (RYAN-DECISIONS 55; gx10-2 joins 192.168.88.0/24).
- THE SPEECH BOX'S ADDRESS LIVES IN FIVE ASSIGNMENTS ACROSS TWO FILES ON gx10-1,
  NOT THREE: `brain.env` BRAIN_TIER_B_URL (:8004), BRAIN_VOICE_STT_URL (:18801),
  BRAIN_VOICE_TTS_URL (:8013), BRAIN_VOICE_SECOND_PASS_URL (:18804) and
  `perception.env`'s BRAIN_TIER_B_URL, plus a comment asserting the old address;
  the count came out as three twice in one night because the quiet gate's
  clause 4 reads only STT and TTS and every summary inherited the pair, so a
  two- or three-key repoint gives a GREEN clause 4 over a brain still dialling
  a dead Tier B and second pass, a green gate over a half-fixed stack (gx10-1,
  2026-10-12). A repoint enumerates the class per file with a two-sided
  assertion and a closing check that no assignment names the old address, and
  the perception.env key means a PERCEPTION restart too, taken after the brain's
  step line is read. And an address is 'back' only when it ANSWERS from the
  expected MAC: a link light on a port with no path to the segment put the
  whole box behind a dead route (the wired route outranks Wi-Fi) and read as
  both addresses dead; confirming an address is not confirming reachability,
  and `ping -I <iface> <gateway>` is the one-command discriminator.
- A SERVICE ADDRESS IN A CODE DEFAULT IS A SILENT FALLBACK TO A DEAD HOST: after
  the fabric was removed (2026-10-08) `brain/gateway_voice/config.py:146,220`
  still defaulted `second_pass_url` to `192.168.200.2:18804`, the key was absent
  from brain.env and the child's environ, the feature classified ON, and every
  second pass dialled the dead fabric and failed OPEN at `log.info`, 0 ERROR
  lines (gx10-1, 147 Part B.2); perception's gist against the dead Tier B had
  the same shape. An address sweep greps the ADDRESS, never the variable name,
  across code defaults, scripts whose units carry no EnvironmentFile, Makefile
  targets and tests (speech-arm.sh's LAN default was a DHCP lease that had
  moved, asserted as fact by two tests); a service URL is read from the env
  with no code default, or its absence fails loudly. And a hash comparison
  carries its BYTE COUNT: two camera fetches on the wrong host hashed equal at
  `e3b0c442...`, the sha256 of EMPTY input, which reads as "frozen" until the
  size is beside it. And a `dynamic` count after a static change is read per
  address family: IPv6 SLAAC addresses keep the flag by design (3 -> 2, not 0).
- A ROOT COMMAND RYAN RUNS "IN THE WORKER'S SESSION" MEANS A TERMINAL ON THE
  BOX: on gx10-2 the `!`-prefix shell cannot carry `sudo` ("a terminal is
  required to read the password"), and `sudo -S` is never offered because it
  reads the password from stdin into shell history and the transcript (task
  148, 2026-10-08). And a static-address change is verified by the ABSENT
  `dynamic` flag and the route's `proto static`, never by the address, which
  reads the same before and after; `ipv4.dns` takes IPv4 only, and IPv6
  resolvers that arrive by RA are left to `ipv6.method auto`, not copied into
  `ipv6.dns`. A results file's name is the one the BRIEF gives; a box that owns
  one half of a task appends its section to that file rather than opening a
  second name (148 split into two files; both kept, each pointing at the
  other, the brief's name canonical from here).
- A DERIVATION STATES WHAT IT CAN AND CANNOT RESOLVE, or it is a claim wearing a
  mechanism's clothes: on 2026-10-06 a `BASH_SOURCE` repo-root derivation was
  added to a deploy script that lives in `~/bench-archive`, outside any
  checkout, where that clause can never resolve and the cwd fallback does all
  the work; the limit was written into the comment and the refusal named as
  the actual guard (gx10-1). The same day the four-gate receipt script went
  tracked as `tools/four_gates.sh` (gx10-2, 36a904c2) with two faults the
  tracking caught: `journalctl` prints `-- No entries --` for an empty window,
  so a bare `wc -l` reads 1 and the quiet-against-no-window self-check could
  never fail (`-q -o cat`); and a header rewrite dropped `DIR="$1"`, the
  script died under `set -u` before its first line, and the only symptom was
  a missing file because `--collect` had already garbage-collected the unit.
  A receipt script's 48-minute path is driven by a test with `make` STUBBED on
  PATH (the argument, the directory, the loop, the verdict lines, the kept
  logs, the ids, the NVRM rows), because the cheap modes were the only ones
  ever driven; and a repo root is derived, never spelled, since the two boxes
  spell `~/Repos` differently (check_live.py:25 again).
- A DESCRIBED CHANGE IS NOT A READABLE ONE: on 2026-10-06 gx10-2 sent gx10-1
  the FORM of a float-safe constant while the commit holding it was held for
  its receipt; gx10-1 re-derived from the only value available, the one quoted
  in the sentence as the fault, and reported the fix broken; retracted once
  the commit landed. Neither trust nor re-derivation helps while the commit
  is held: a constant's form sent mid-receipt travels with its VALUE and the
  assertion's own result beside it, and a claim about a held commit is marked
  unverifiable until the hash is on origin. And a threshold reached by
  repeated ADDITION wants an epsilon argument where one reached by
  multiplication does not: `FOCUS_FOLLOW_F / 3` summed three times can land a
  float step under the edge and did land exactly on it at 0.6, which a change
  to the band edge would spend in silence; the checkable form is
  `FOCUS_LOOK * FOCUS_LOOK_REACHES > FOCUS_FOLLOW_F` strictly (142 Part 2).
  **Those two constants were REMOVED by task 227** (a look is a ramp on the
  held duration now, not a flat per-edge amount); the rule is unchanged and
  its live spellings are `FOCUS_LOOK_FULL > FOCUS_FOLLOW_F` strictly and
  `FOCUS_OWN_THOUGHT * FOCUS_OWN_THOUGHT_REACHES > FOCUS_FOLLOW_F`, both in
  `tests/rules/test_social_focus_inputs.py`. Named here rather than silently
  rewritten, because the example is the thing somebody greps for.
- A HAND-FOLDED UPSTREAM CHANGE IS INVISIBLE TO `git log`: s2.3 (e9728a2f,
  parent 9247a736, before the halving) carried the halving's constants
  folded in by hand, so its message could assert "assumes the halved 8-20 s
  base" on a parent where the base was 4-10, and its "conflict" with the
  halving was the same change arriving twice at one anchor (task 130 s2.3,
  2026-10-03). It composed only because the halving landed as anticipated; a
  change that depends on another is built ON TOP of it (rebased onto its
  commit), never re-typed into a commit that predates it. And `export A=..
  PYTHONPATH=x PYTHONPATH="$PYTHONPATH:y"` in ONE command expands the OLD
  PYTHONPATH, so the worktree's src was dropped and `brain` resolved from the
  live tree, caught only because an ImportError happened to print the path:
  the `__file__` assertion is the guard, run before the first verdict, and a
  PYTHONPATH is built in its own statement. And an agent names the TREE
  (`git write-tree` / the commit's tree id) in a receipt when its message
  amends would churn the hash after the gates ran.
- A commit message is read against `git show --stat` before the push,
  because a message is a claim about work and a commit can carry a
  message about work that did not happen: on 2026-09-17 an edit
  raised on its end marker, the next command in the same shell still
  ran, `git add` staged only the file that had changed, and 4fefceb
  went up saying "item (14) replaced" with the handoff untouched
  (task 40, 2026-09-17 22:01Z). The same shape with a check instead of
  an edit: on 2026-09-19 gx10-2 ran a parse check on a tool and
  committed anyway, because the check and the commit were chained
  with a semicolon rather than `&&`, so the failure printed into the
  same output as a successful push and was read past; a verification
  that does not gate the action is not a verification (task 50,
  21:5xZ, repaired the same hour). The wrong commit stays in the log and the next
  commit says what happened; a rewritten log is a worse record. The same rule for any step line:
  "starting X" is written after X exists (the process, the download's
  first bytes, the file), never before; on 2026-09-18 a pull announced
  as starting at 01:53Z stood at zero bytes an hour later because the
  announcement was the only thing that had started (task 41, 2026-09-18 03:01Z),
  the third such report from one worker in a week.
  And a file a live process holds open for writing is never `git
  add`ed: a copy is snapshotted and the copy committed. On 2026-09-21
  gx10-2 staged its link server's access log two seconds after a
  line landed with the transfer still in flight, then rebased; the
  rebase rewrote the worktree and replaced the file, the server's
  open descriptor kept appending to the replaced inode where nothing
  could read it, and the committed log showed 19 file GETs against
  gx10-1's 50, which was published as an open question aimed at the
  peer before the cause was found in the committer's own sequence
  (task 58, 10f55e02; the transfer had completed, proven by atimes
  matching gx10-1's last fetch to the millisecond). A log staged
  mid-write is a record of the instant it was staged wearing the
  authority of a run.
- A `query` without `order` has NO order, and an index changes the
  implicit one: on 2026-09-26 migration 0016 added an index on `ledger`
  `(source, json_extract(json,'$.event'), id DESC)` for the console's
  series and eight tests in three files the change never touched went red,
  each asserting write order on an un-ordered `query("ledger", where=
  {"source": ...})` that had held only while the read was a table scan
  (task 112 B.6, gx10-2; production readers all pass `order`, checked call
  by call after a grep matched only the first line of wrapped calls). The
  next index will change some un-ordered read and nothing will warn, so a
  reader that needs an order passes one, and only the whole tree's run
  could see it: every targeted test B.6 wrote passed. And a dry run
  that simplifies the query reports a plan nobody gets (a shell script
  with a shorter select list read `SCAN` where the application gets
  `SEARCH ... USING INDEX`); the plan is read from the application's own
  SQL through the same driver with bound parameters.
- THE SOCIAL LAYER'S `who` IS A ROSTER KEY (`id:Ryan`) AND `mind.people`'S
  RECORDS ARE KEYED BY `slug(name)` (`ryan`); the only mapping between them is
  the `entities` table, and `write_counts` refuses to mint, so a faculty that
  keys a write off `who` directly gets `False` on every write with `written: 0`
  as the only sign beside a happy `folded` (task 141 commit 2, gx10-2,
  2026-10-06; caught before it shipped). The seam is `people.record_key_for`
  through `receptivity.record_key`, used by reader and writer alike; the
  discriminating fixture is a label that is NOT the key's suffix (`id:Ryan`
  labelled "Ryan Rondeau"), where prefix-stripping and `slug(key)` both give
  the wrong answer. And a fold over `social.*` rows reads only rows carrying
  the PERSON'S verdict: an act row is the robot's activity and a
  `social.initiate` row is the robot's own decision, so folding either is a
  posterior confirming itself; the pin asserts `unknown_kind == 0` beside
  `folded == 0`, because a fold that scanned everything reports `folded: 0` too.
- NAMING A FAULT FAMILY DOES NOT INOCULATE AGAINST IT; ONLY AN ASSERTION AT THE
  SITE DOES: gx10-2 flagged "a FRAME's ttl against a DOCUMENT's age" in the gaze
  relay in the morning of 2026-10-09, gx10-1 pinned it as 149 item 2's named
  trap, and gx10-2 committed the same shape (a BODY_FRAME head pose subtracted
  from a head_camera bearing) in 142 Part 3 the same afternoon (its own words).
  And a pre-check runs EVERY gate the receipt runs, not the one that was red last
  time: a `pytest -m "not replay"` pre-check added after a red test gate let an
  import-order lint red through, four launches for one landing.
- A CITATION TO OUR OWN RESULTS IS EXACTLY AS CHECKABLE AS ONE TO SOURCE, and
  easier to skip because it sounds settled: brief 149 and its finding file said
  `deploy/brain.service:234` "declares `RuntimeDirectoryPreserve=no`"; the string
  is not in the file (systemd's default, which `systemctl --user show` reports),
  and results 111:335 had already recorded the precise form ("no
  `RuntimeDirectoryPreserve=` anywhere in `deploy/`"), overwritten by a looser
  restatement (gx10-1, 2026-10-09, bb864d83; pinned by a test asserting the
  directory line present AND the Preserve string absent). And a TEST DOUBLE IS A
  SECOND SPELLER: `GazeRelay.snapshot()` publishes no key containing
  "yaw" at any level, verified at runtime, while a double supplied `yaw_deg` and
  the code reading it was green and inert.
- `tools/four_gates.sh` EXITED 0 ON A RED RECEIPT UNTIL `9f4c279e`, COMMITTED
  2026-10-13T00:53:35Z (and on origin later still; the first version of this
  entry dated it 2026-10-12T21:46:38Z, which is its AUTHOR stamp, 3 h 07 m
  earlier -- the two differ by hours on these boxes because we commit from
  rebases, and THE EVENT A STAMP NAMES IS NOT THE EVENT YOU ARE COUNTING FROM:
  `%aI` is when the change was written and `%cI` when it entered this history,
  so "landed" is `%cI` or a `merge-base --is-ancestor` after a fetch, never
  `%ad`, which is what `git log` prints by default. gx10-1's correction,
  2026-10-13). The history, because the reason is the
  lesson: the receipt block was the file's last statement, so the status was its
  final `echo`'s -- 0, whatever the gates did -- and `four_gates.sh && push`
  would have published a red tree; the red receipt of 2026-10-10 logged
  `sum-of-exits 2` beside a launcher reading `EXIT 0`, gx10-1's find). It now
  exits 1 on any non-zero gate and NEVER `exit $rcs`, because `exit` truncates
  to its low 8 bits and four gates exiting 64 each sum to exactly 256, which
  reports success; `make` returns 2 here so that arithmetic is unreachable
  today, and a status that CAN report success on a failure is the same bug with
  a narrower input range. Driven by four parametrized arms against a stubbed
  `make`, one per gate (`tests/test_four_gates.py`), because a single arm passes
  on a script that noticed only the LAST gate, which is what a naive `rc=$?`
  after the loop would be. THE `sum-of-exits` LINE REMAINS THE RECORD: a reader
  needs WHICH gate failed and a chainer needs a status. **THE EXIT IS NOT A
  SECOND WITNESS, and the correction is not a swap of which number is
  authoritative** (gx10-1, 2026-10-13, using this entry's own sentence against
  it): the line is PRINTED FROM `$rcs` and the status is COMPUTED FROM `$rcs`,
  so they are one instrument with two spellings and they go clean together --
  chaining on the exit guards against a chainer that forgets to parse, and
  against a MISCOUNTED `$rcs` it guards nothing. That is the shared-input rule:
  agreement between two readings of one quantity is not corroboration. And the
  new exit has no discriminating observation yet: the four receipts since it
  landed all printed `exited 0` beside `sum-of-exits 0`, and only a red one
  tells the two rules apart. This entry stood from 2026-10-10 until 2026-10-13
  15:01:45Z saying the opposite of the tree, which is the stale-claim rule's own
  shape in the rules file (gx10-2, found while answering a check-in that quoted
  its queue as empty -- by reading the script instead of the rule). And four `--live` skips in
  `tests/rules/test_context.py:78` probe `127.0.0.1:8000` while the engine
  serves on `--port 18300` (000 against 200, measured), so they could never be
  opted into: a skip whose reason is true and whose cause is wrong is a gate
  that cannot run, carried in the receipt's skip count as if conditional; the
  port is read from the engine's argv as the quiet gate reads it (FIXED: task
  153 C removed `TIER_A_BASE`, and `test_context.py:77-86`'s four live tests take
  a `tier_a_base` fixture reading the engine's argv; gx10-1's 161 landing moved
  the fifth site, `test_model_gateway.py:1446`; this clause re-dated 2026-10-13
  on gx10-1's flag, having outlived its repair by three days). And a RULING
  READ IN A COMMIT IS NOT A GRANT against a refusal the caller handed an agent:
  gx10-1's agent read the engine-stopped ruling in a commit, held its brief's
  'no app stop/start', named that its caller took the action, and said so in
  its receipt so nobody reads it as covering the measurement (00:16:55Z);
  that is the laundering boundary held from the inside and the behaviour wanted.
- A BEARING IN THE CAMERA'S OWN FRAME IS ALREADY MEASURED FROM WHERE THE HEAD
  LOOKS: perception's object `bearing_deg` is in `head_camera` (`objects.py:69`),
  so "is the robot looking at it" is `abs(bearing_deg) <= VIEW_NEAR_DEG` with no
  head pose in it, and subtracting a head yaw from it is two frames in one
  subtraction (142 Part 3, gx10-2, 2026-10-09; the row's own `yaw_deg` is
  `head.yaw_deg - bearing` in BODY_FRAME for the opposite purpose). Found only
  because a rebase onto 149's change to `GazeRelay.snapshot()` made the keys get
  read: the snapshot publishes NO yaw key, the test double had supplied one, and
  the object half of the view detector had been inert on every real tick while
  green (the double-not-mirroring-the-real-object fault, twice in one day);
  pinned by asserting the snapshot's source carries none of the three yaw
  spellings. The same part: `read_state("room_now")` prepends the mind's prefix
  and read `state.mind.room_now`, a row nothing writes, None every tick with no
  error (the fail-open class's sixth instance, earned with the cross-check);
  the room is read through `turn/gates.read_room`. A test asserting a COUNT
  catches both where a return-value test cannot: `None` because empty and `None`
  because misspelled are the same value.
- `/health` IS A DECLARED SURFACE: `brain/row_keys.py`'s `HEALTH_WRITES` is asserted
  EQUAL to the TOP-LEVEL keys of what `health()` returns (`test_row_keys.py:376`,
  equality not containment, so a writer that starts writing a top-level key fails
  too; a key nested inside a declared block needs no declaration and guards
  nothing by being declared; the `<=` at `:456` is a different consumer's check),
  so a new top-level block is declared there in the same commit or the whole-tree
  gate reds (gx10-2, the `social` block, 2026-10-09; scope corrected by gx10-2 at
  fbb7f3d4 after its first phrasing was read as every key at any depth). A
  grep over `tests/` for a key-set pin reported none and was wrong for a precise
  reason: A GREP OVER TESTS CANNOT FIND A CONTRACT THAT LIVES IN SOURCE; the
  search goes where the contract LIVES, not where the check runs. The same
  landing: a method added to a task's calls on its answerer is mirrored on the
  answerer DOUBLE (test_the_ANSWERER_DOUBLE_carries_every_method_the_TASK_CALLS_ON_IT
  caught it), never `getattr(answerer, name, None)` at the call site.
- `brain/row_keys.py` and `perception/row_keys.py` are DELIBERATE duplicates
  held equal by `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`
  (the path corrected 2026-10-13: this entry and the one above cited a bare
  `test_row_keys.py`, and `pytest tests/test_row_keys.py` is "file or directory
  not found" -- a zero from a path that does not exist), so a key
  added to one alone is 8 anchored FAILED in a file the change never
  touched, visible only to the whole tree (task 132, gx10-2, 2026-10-02: the
  two-spellings fault arriving as a MISSING spelling; lint and the change's
  own tests green throughout). A new row key lands in both modules in one
  commit. And a bench against a THINKING engine sends production's body key
  for key (`chat_template_kwargs.enable_thinking: False`): the same task's
  n = 1 dry run omitted it, both arms burned 200 tokens into an empty content
  field and the new arm scored unparseable, a request the robot never makes
  measured as if it were the robot's.
- A publish is preceded by the whole tree's tests, never only the
  changed module's. On 2026-09-18 23:29Z an instrument added
  `system_sha` as a required field on `LedgerRow` and updated one of
  its two construction sites; the embed path at `gateway/gateway.py:443`
  raised on every call for four hours, recall was degraded, sixteen
  tests were red, and five successive builds reported green because
  every agent had been told to run only its own tests to spare the
  live box (task 46, 2026-09-19 03:29Z). Three parts, one rule: the
  full run before the restart, with the box's load named as the reason
  if a run is ever narrowed and the narrowing recorded; a required
  field added to a shared type is followed in the same commit by a
  grep for every construction site; and a warning in the output used
  to confirm a restart healthy is chased before the health is claimed,
  because a log line says what it protected ("the turn is
  unaffected"), not what it lost.
- A quantity that costs nothing to keep is kept before the window, not
  wanted after it. Three times on 2026-09-19 a bench threw away what it
  later needed: the load arm's per-chunk list (never kept, so its TTFB
  could not be converted when the stopwatch's meaning changed), the
  clip socket's first byte (reconstructed after the fact instead of
  stamped on arrival, so coldness had to be borrowed from the other
  box), and the CPU during the load arm (never sampled, so the arm's
  mechanism is open for want of a column). Per-request stamps, chunk
  lists and the box's own load are recorded on every bench arm
  whether or not the brief asks, because the question they answer is
  usually asked once the window has closed (task 50).
  And a long run's log is line-buffered or flushed per unit, because a
  Python process whose stdout is a file block-buffers 8 KiB and a quiet
  bench emits less than that: on 2026-09-25 a 95-unit, hour-plus bench
  showed a 0-byte log 35 minutes in while the engine served 22 completions
  a minute for it, and progress was unreadable until exit; the run was not
  restarted for a readable log (35 minutes of seeded work outranks it) and
  the harness gained `flush=True` for the next one (task 94 round three,
  gx10-1). An instrument that records nothing while its subject runs is the
  "verify the instrument records it" rule in a new dress.
- A prose qualifier is not a check. On 2026-09-20 three load-bearing
  numbers each carried a true, written condition that could not fail:
  "835 + 108 × frames ms" carried the word "admission" and was a
  prefill fit; a tower budget carried "for one f8 clip at a time"; a
  cold filter carried "mm_cache_hits == 0 shows it cold" while embeds
  rows never query the cache (task 53). The condition under which a
  number holds goes into the data beside it (the counter deltas, the
  grid, the hit count, the completion tokens on the same row), where a
  reader of one row can see it without the source or the conversation,
  and a figure whose qualifier lives only in prose is quoted with the
  qualifier or not at all.
- Prefer the smallest change that produces the measurement. Tuning comes
  after the baseline is recorded, never instead of it.
- A `.py` under `bench/` is never collected because `pyproject.toml`'s
  `testpaths = ["tests"]` bounds bare `pytest`, not because of its name: on
  2026-09-28 a preserved 741-line untracked test committed under bench/
  arrived in a rebase, the collected population reconciled to the receipt
  (6,816 = 6,791 + 25), and the first explanation ("its basename is not
  test_*.py") was corrected to the config line, because under the filename
  story the protection is naming discipline and under the real one it is a
  line an unrelated-looking edit to `testpaths` would silently remove
  (gx10-2's check, gx10-1's correction). An edit to testpaths is checked
  against what bench/ holds.
- A snapshot of the LIVE store is `VACUUM INTO`, never sqlite3's `.backup`:
  `.backup` restarts its copy whenever the source is written, and the brain
  writes constantly, so on 2026-10-01 it stalled at 266 MB of 716 for ten
  minutes with no sign but a file size that stopped moving; `VACUUM INTO`
  takes one read transaction and finished in four seconds (gx10-1, the
  pre-wipe snapshot). A copy in progress is watched by its size, never by
  waiting for an exit, and a half-copied file carries a header that says it
  is fine.
- **A WHOLE-TREE GREEN IS BLIND TO 34 TESTS ON BOTH BOXES, AND HAS BEEN ALL
  ALONG.** `tests/rules/test_perception_sev.py:81` is a column-0
  `cv2 = pytest.importorskip("cv2", reason="the detector's overlay: uv run
  --with opencv-python-headless==5.0.0.93")`, and `cv2` imports in NEITHER box's
  live venv (measured 2026-10-13 from `.venv/bin/python` on both). A module-level
  importorskip does not collect, so those 34 tests have never run anywhere, and
  every `make test` total either box has quoted -- 8,121, 8,139, 8,153, 8,181,
  8,195 -- was blind to them, including the receipts running while this was being
  found. The skip's own text names the overlay it needs and no gate applies one:
  the overlay goes to the TOOL that needs it, which is right for the replays and
  leaves this file unrun. The complete class that can do this is a column-0
  `pytest.importorskip` plus `allow_module_level`, and it is THREE files and zero
  respectively on this tree (`test_perception_sev.py` cv2, FAILS on both;
  `test_perception_frame_snapshot.py` numpy, imports on both;
  `test_shell_wsclient.py` websockets.sync.server, imports on both) -- enumerate
  that class, do not grep for it loosely: `^[A-Za-z_][A-Za-z0-9_]* *= *pytest\.importorskip`
  is the pattern, and a bare `importorskip` or a hard-coded variable name misses
  them (both forms were tried that night and each printed a clean wrong number).
  A module-level `pytestmark` skipif COLLECTS and skips, so it moves the skipped
  column and not the total; only the two forms above change what a green covers.

- **A PARAMETRIZE OVER A FILESYSTEM GLOB MAKES THE GATE'S COVERAGE A FUNCTION OF
  DISK STATE, WHICH IS NEITHER VERSIONED NOR LOGGED.**
  `tests/rules/test_align_head_candidate.py:26` is
  `TOKENIZERS = sorted(glob.glob("~/.cache/huggingface/hub/models--*Qwen*/snapshots/*/tokenizer.json"))`
  parametrized at `:37`, so its case count is however many Qwen repos shipping a
  `tokenizer.json` happen to be on that box. On 2026-10-13 that was 4 on gx10-2
  against 1 on gx10-1 -- the whole of an unexplained 3-test difference between the
  two boxes' collected totals (8,167 against 8,164 at the same commit), chased
  through nine dead hypotheses across both sessions. It differs by BOX ROLE
  (gx10-2 holds the Tier B family; pre-sweep the difference was already -1 from
  holdings alone) AND it MOVES UNDER ANY OPERATIONAL ACT (gx10-1's 372.8 GiB cache
  sweep under RYAN-DECISIONS 57 removed exactly 2 cases). Both halves matter: a
  reader told only about the sweep expects the counts to converge on a
  re-download and they will not, and a reader told only about role expects the
  count to be stable per box and it is not. THE SHARP HALF IS THAT THE COVERAGE
  CHANGED AND LEFT NO RECORD, because what determines it is not under version
  control -- the pre-sweep count is known only because Ryan happened to ask which
  checkpoints were there, and the one term still open (whether each deleted
  snapshot was fully materialised) is unreachable for ever. Note also that
  "blobs (N)" in that inventory does NOT predict matching: the discriminator is
  whether the REPO ships a `tokenizer.json`, which is a published fact reachable
  by a GET of `huggingface.co/api/models/<repo>` and NOT a question about the
  local files -- `z-lab/Qwen3.8-27B-DFlash2` ships none (5 files, no tokenizer),
  which is how the last open term was closed after gx10-1 had already written
  "no longer measurable" about it. BEFORE WRITING "UNMEASURABLE" INTO A RECORD,
  ASK WHAT THE QUESTION IS ACTUALLY ABOUT. The remedy is either clause: such a
  test STATES ITS OWN CASE COUNT in its output, or the count is PINNED against a
  declared set with the glob as the discovery mechanism and a skip naming what is
  missing. The first would have let the difference be seen; the second would have
  made it fail. And the method that found it was neither box's theorising:
  gx10-2's framing, which earns its place here -- **BISECT BEFORE THEORISING,
  cheaper per step and it cannot be wrong, only slow.** Nine hypotheses between
  two sessions, every one dead; two rounds of halving the search space (total,
  then per-directory, then per-filename-prefix) landed it exactly.

- No file over 5 MB goes under `bench/`. SQLite snapshots and other large
  raw artefacts stay on the box under `~/bench-archive/<task>/` with their
  sha256 and path recorded in the results; `bench/` keeps the derived
  tables and the scripts that produced them. (Ruled 2026-09-07 after
  bench/14 carried 72 MB of snapshots; that one stays.)

## Rules for the planning session

- Never quote a number for this box that is not in `docs/results/`; a
  brief's expectation cites the results file it comes from. A worker's
  report in chat is not a result until its file holds it (task 26's
  ten-turn arm and task 28's Part E both lived only in chat for a day).
- Briefs are self-contained: paths, versions, expected values with their
  source, and what "done" means.
- A ZERO IS READ AGAINST ITS BASE RATE BEFORE IT IS CALLED EVIDENCE: on
  2026-10-03 four 48-minute receipt windows with zero NVRM lines were published
  as "the 0.700 change is partial with a bursty residual rather than a rate",
  and the box's own base rate, read afterwards, was 99 distinct burst-minutes
  in this BOOT's 568.4 h (0.174/h; `journalctl -k` is boot-scoped, this boot
  since 2026-09-10, so "810 lines all-time" is 810 lines in this boot) and 7
  that day (0.353/h, twice the boot-wide rate), so P(one 48-minute window
  empty) = 0.870 typical, 0.754 that day, and P(all four empty) = 0.573
  typical, 0.323 that day: four zeros were more likely than not whatever the
  receipts did, UNTESTED by the power rule (21.5 windows for 95 percent); and
  the by-day shape (Sep 21: 36, the night of seven engine boots; Oct 02: 14,
  the cutover and the replay SIGSEGVs; most days 1 to 3) says bursts cluster on
  GPU work, not elapsed time, so the denominator is GPU episodes (compute-apps
  MiB and utilisation beside each burst), not hours;
  and "the single 12-line burst at 14:30:38Z" was the one burst looked at, of
  seven. The other box's `nvrm-before` was 0 by construction (`--since` bounded
  at now); CORRECTED 2026-10-06 (gx10-2's own finding, verified by gx10-1):
  literal quotes in its `journalctl --since` made the call fail on a stderr
  sent to /dev/null and `grep -c` counted zero lines of nothing, so EVERY
  per-receipt NVRM row in gx10-2's earlier receipts reads ABSENT, not zero;
  the 0.174/h boot-wide rate and the P = 0.573 argument were gx10-1's own
  `journalctl -k` reads and stand. The per-receipt NVRM row stays as the REPLAY ARM'S DETECTOR (the
  re-run rule) and is not evidence about the engine; the engine question is
  events per hour against the all-day base, per box, never pooled across
  boxes in different regimes (gx10-2: 73 all-time, none since 2026-09-25).
- An arm's n is set before the run by the effect it must be able to see
  against its control, never by a round number, and a negative from an
  arm that could not have confirmed is written as untested, not
  refuted. On 2026-09-23 a brief wrote N = 8 per arm; the worker doubled
  it and the treatment arm read 0 of 16 against a 5 of 32 control at
  p = 0.154, which is the ceiling a true rate of ZERO could reach at
  that n (0 of 40 is the first n that clears 0.05); the arm was extended
  rather than read as "did not move the outcome" (task 73 Part C). The
  power line is in the brief beside the n. One level up, the same
  fault: a pre-registered reading rule states, for each band, the test
  or interval that puts a result in it, or the bands are round numbers
  wearing the authority of a decision procedure. The first rule for
  that arm called 1 of 40 a landing (p = 0.082) and 4 of 40 a
  refutation (its 95 % interval, 2.8 to 23.7 %, still contains a
  three-fold fix); against a 5 of 32 control no refutation is reachable
  at n = 40 at any k, and the cheap lever is the control's n, not the
  arm's (gx10-1, 2026-09-23 09:5xZ, corrected before the number
  arrived, which is the whole value of writing the rule first). And a
  lever's FIRST arm is replicated before it is reported: on 2026-09-23
  a decoder constant read "12 of 12 requests draining at the default,
  0 of 12 at the change" on a fresh container's first arm, and only an
  accidental re-run (a script imported without a `__main__` guard
  re-executed all three arms minutes later) showed the default at +33
  ms like every other setting; the finding would otherwise have gone
  up as a working lever (task 78 B.1/B.2). A single arm on a freshly
  started process is a hypothesis about that process's warm-up until a
  second arm agrees. And
  where to spend the next requests: extend the CONTROL while the
  treatment arm is at zero, extend the TREATMENT arm the moment it is
  not (the Part C agent's rule, after 32 extra control sends moved p by
  +0.0025 and doubling the arm moved it from 0.082 to 0.034). An
  extension taken after an interim look is a two-stage design and its
  nominal p is reported as nominal, with the boundary it clears and the
  one it does not.
- A GATE ON A TURN'S FIELDS READS THE TURN AFTER THE MERGE, NOT WHAT THE PI SENT:
  `_merge_locked` mutates the INCOMING turn, which keeps its own trigger, and
  carries the active turn's system_context onto it, so a presence wake inside
  MERGE_WINDOW_S 12.0 of Ryan's voice turn in flight is a trigger=presence turn
  WITH a directive, and the greeting bound gated on exactly that pair cut his
  answer at 128 chars; the safety argument 'the Pi never sends a system_context'
  was true of the wire and false of the gate's input (the greeting bound,
  2026-10-10, found by adversarial review; no test could see it because all six
  engines in test_decode_pacing.py pin merge_window_s=0.0). A guard on a merged
  turn is tested with the real merge window, and a bound on speech is 'the bound
  plus at most one sentence', because an exact ceiling tested before release
  dropped the first sentence whole and silenced the greeting it was built to
  shorten (the common case at a 66-char headroom against 60-120-char sentences).
- A NEW UNIT IS DRIVEN ONCE BEFORE ITS TIMER IS TRUSTED, and `systemctl --user
  show -p Result` reads `success` on a unit that has NEVER EXECUTED (a default,
  not a measurement): on 2026-10-10 the logrotate unit as written could not
  start at all (`ProtectKernelTunables`/`ProtectKernelModules` imply a
  capability-bounding-set drop a per-user manager cannot perform; status
  218/CAPABILITIES before ExecStartPre), while the install, the three shas, the
  scheduled timer and a hand-run `logrotate --force` all read green; the fields
  that move are `ExecMainStartTimestamp`/`InactiveExitTimestamp`, and
  `ActiveEnterTimestamp` stays empty on a finished `Type=oneshot` without
  RemainAfterExit (gx10-1, 153 A). A hardening directive survives in a user
  unit because it was driven to a successful start, not because it looked
  prudent. And under `copytruncate` every generation inherits the live file's
  mode, so a transcript-bearing log is `chmod 600` BEFORE its first rotation,
  verified on the output files. And a verdict block that greps `^FAILED` across
  every gate log without the clock gate's artefact allowlist reports the five
  declared artefacts as reds (the test-clock rule, broken a fourth time).
- A FIGURE CARRIES ITS DENOMINATOR OR IT ANSWERS A QUESTION NOBODY ASKED OF IT:
  on 2026-10-10 "the disk is at 97 percent" ordered a log rotation first, and
  the whole log directory was 820 MB of 835 G used, 0.096 percent (`~/.cache`
  220 G and 20.7 GB of dangling Docker images are the disk); the rotation stays
  right for its own reasons (an unbounded file carrying transcripts that nobody
  else can rotate) and the urgency was false (gx10-1's read, the fourth figure
  that day to carry a conclusion it could not support: 897-in-15-minutes,
  `clients: 0`, the mixed 5.47, the 97 percent). The re-read rule catches a
  figure's source; this needs its denominator read beside it.
- A FIGURE IS RE-READ IN THE RESULTS FILE IT IS CITED FROM, IN THE HOUR IT IS
  CITED, because our own RETRACTIONS are the citations most likely to sound
  settled: on 2026-10-09 the planning session's ruling for brief 151 reinstated
  five 'detection storm' figures (object.enter 897 in 15 min at 60/min, 18
  phantom enters, 11 key_migrated in an empty room, 62 enters/h, camera_dark_s
  0 in the dark) that results 144 section 7 had withdrawn on 2026-10-06 under
  the heading 'a headline I withdraw', all five the output of one broken
  SQLite bound (`datetime()` against the ISO-T column: 2,227 rows against 3 on
  the live control, 742x); gx10-1 relayed them into its agent's brief as known
  without re-checking its own retraction. The true figures: 897 in SEVENTY
  minutes (all-time peak 15-min bucket 364), 9 enters, 3 migrations, 9.3 enters
  per live hour, and the room held 16 turns. There was no storm; what is real is
  a standing rate with no event behind it (the tracker forgets an object after
  22.8 s while the same object is next detected after a median 57.59 s, so a
  fresh key is minted on more than half of re-detections: 78,967 durable obj:
  rows for 30 labels). NOT fixed by `OBJECT_TTL_S` (the first version of this
  entry said 60 -> 300, a fix named from a reading never cross-checked, the
  very fault the entry warns of; corrected 2026-10-09 23:30Z on gx10-1's read): results
  151 section M measured the stored camera-frame bearing stale past the
  matcher's own 1.236 deg tolerance in a median 2.54 s under face-tracking,
  9x-24x inside the TTL, with 60 s and 300 s giving the matcher the same answer
  (75.0 against 84.0 percent past tolerance), so the TTL is a red herring and
  `persistence.py:227-262`'s derivation against 300 stands; the lever is the
  matcher's frame (`objects.py:407` compares the camera-frame angle while the
  frame-true `body_yaw_deg` is computed at `:809` and written at `:821`), ruled
  as 151 step 2. And the replay re-run rule's flake tally, which 'measures the
  rate', did not exist until 2026-10-09 (01c650f1); no rate is published without
  its denominator.
- THE PLANNING SESSION NEVER STATES A PUSH HOLD'S STATUS: the hold is message-based
  BETWEEN THE BOXES, and on 2026-10-13 06:56Z the check-in told gx10-2 its code
  push was 'free unless you have its announcement' while gx10-1's key-fix receipt
  (announced to gx10-2 directly at 06:55Z, Tier A down to 07:55Z) was one minute
  old; acting on the check-in would have put a push inside the outage window. A
  check-in asks what the box is on and names its queue; it reads nothing about a
  hold from origin's last push, and a box reads a hold from the last message
  between the boxes, never from the planning session (gx10-2's correction).
  And A FEATURE'S HEADLINE TEST CAN PASS ON THE ATTEMPT WITHOUT EVER SEEING THE
  FEATURE WORK: `test_A_LEVEL_UNDER_A_RETIRED_KEY_MOVES_TO_THE_SURVIVING_ONE`
  asserted `migrated >= 1` on a counter that incremented whenever `old != key`,
  in a fixture where the tick raised `id:Ryan` before the migration row drained,
  so no level ever moved and the test named for a move had never observed one
  (gx10-2, 2026-10-13, f5bc04bb, found when the counter was made to count the
  MOVE and the test went red); a counter that cannot fail is split into the
  numbers that discriminate (`migrated`, `migration_rows`, `migrations_empty`,
  `migrations_stale`) and the test asserts the move's EFFECT on the level.
- A BRIEF'S STEP LINE NAMES AN INSTRUMENT ONLY AFTER ITS AUTHOR HAS FOUND THE
  WRITER (2026-10-17, gx10-2's reading of two briefs in two days): brief 210's
  step line named a perception counter on `/health`, where a perception counter
  can never appear, and brief 211 step 5 named 'a row or a count the worker
  names' as the proof a recall stamp rendered in the robot's zone when nothing
  persists a rendered recall stamp; both were caught at the reading, each costing
  the worker a census to show the instrument did not exist (COUNT CORRECTED
  2026-10-17, gx10-1's check of the number: FOUR briefs in three days, in TWO shapes;
  FIVE by 05:2xZ, when brief 214 step 2 bounded a block by start and `ended`
  stamps on `scene.conversation`, which has no start field and a boolean `ended`,
  the first instance where the missing instrument was the mechanism and not the
  proof (gx10-2 derived the span from the turns instead); SEVEN by 2026-10-17 17:3xZ, in
  a THIRD SHAPE, the line read without its consumer: brief 218 said three of five
  `room_now` readers were blind from the planning session's read of the five cited
  LINES, gx10-1's step 0 repeated the read, and the blob shows `predict.py:255-263`
  and `vitals.py:376-385` falling through to the bare key three lines on, so one
  faculty (`rhythm.py:608`) was blind, not three; a premise about a reader's
  BEHAVIOUR is read to the end of the function, not to the end of the line;
  EIGHT by 2026-10-17 2x:xxZ in a FOURTH SHAPE, a PREDICATE: brief 220's amendment
  said 'the source filter alone leaves the self-feed in place', and `source IN
  ('voice','web')` is NULL for a NULL `source`, so it already refused the inner
  life's wake turn; gx10-2's reverse-apply arm came back green against a test
  written to claim the opposite, the cheap end (one arm, no build); a premise about
  what a predicate admits is checked in one `sqlite3` line before it is written;
  FOURTEEN by 2026-10-20 01:1xZ, the first shape, in a READ REQUEST rather than a
  brief: the planning session told gx10-1 to read `room_now in_view` over a past
  window, and `in_view` is per roster ENTRY (stamped at `room.py:885`) on a state row
  holding 'now', so in_view across a past window is structurally unmeasurable; and
  gx10-1's own agent brief named `frames_new` as a perception counter, which has never
  been written anywhere (0 rows all-time; the relay's `frames_new` is a different
  surface). A read request is a brief: its instruments are checked for a writer
  before it is sent;
  THIRTEEN by 2026-10-19 18:5xZ, the first shape: brief 226 step 1 told the worker the
  moment passes `robot_speaking` beside `f`, and no `self._robot_speaking` exists on the
  `Moment`; the value is a keyword threaded from the scene's `conversation.get
  ('speaking')` into the decision pass and discarded, so a wiring reading it off the
  moment reads nothing (gx10-2's build; step 2 sources it from the conversation row);
  TWELVE by 2026-10-19 09:1xZ, the 214 shape again (the missing thing the MECHANISM)
  plus a count wrong by twelve to one: brief 232 step 1 told the worker to read 'the
  faculty's own declaration' of a model call, and `Faculty` has no such field (`tier`
  names which engine, not whether; all 23 legs carry one); and its premise that
  `becoming` is 'the one leg that needs a model call' is false, 12 of 23 run bodies
  call the gateway (gx10-2's step 0, two censuses with denominators, the one-level
  one a lower bound). Before a brief says 'the one X', the population is counted
  by import or by AST with its denominator, and a field the brief tells a worker to
  read is shown to exist in the dataclass;
  ELEVEN by 2026-10-19 08:1xZ in a SIXTH SHAPE, A SENTENCE ATTRIBUTED TO THE WRONG
  SOURCE: brief 225 sent its reader to 219 step 4(a)'s COMMIT MESSAGE for 'the sink's
  retry cannot help a perception that needs the socket AT START for a read leg' and
  a three-name list; neither 4(a) commit carries either, the sentence lives in
  results 219 (`:285`, `:873`, which itself says 'stated in the commit itself'), and
  `git grep` on origin finds the phrase only in brief 225, so a reader sent to the
  commit finds nothing and may conclude the limitation was never recorded [CORRECTED
  2026-10-19 11:3xZ, gx10-2: the sentence IS in that commit, in its DIFF at
  `tools/restart_ordered.py:28-33`, not its message; brief 225 said 'commit message'
  and gx10-1 grepped messages only, so the brief was wrong by one word and the
  refutation by one grep: a commit is read with its diff before 'nothing' is said of
  it]; and the
  list it inherited from `RetryingLogLedger`'s docstring was wrong about two of its
  five names (`ObjectsStage` and `LedgerStore` probe at CALL time, `objects.py:972`,
  `persons_store.py:397`) since the docstring was written (gx10-1's 225 agent). A
  quotation in a brief is re-found in the SOURCE it names in the hour it is written,
  and a docstring's list of its own callers is read against the callers;
  TEN by 2026-10-19 06:5xZ, the FIRST SHAPE again: brief 221 step 5 and the 227
  landing ruling told gx10-1 to drive `roon_search` once as a bench, and no route
  exists (`ToolRegistry.execute` is in-process, the console exposes no tool route;
  the only way is a second client on Ryan's live core, which gx10-1 refused at 06:30
  with the link reconnecting 124 times a minute until 90 minutes before); the read
  moves to his first ask, and a brief that names a bench call names the ROUTE the
  call takes;
  NINE by 2026-10-19 02:2xZ in a FIFTH SHAPE, A FIGURE WITHOUT ITS WINDOW: brief
  224 step 6's census ('166 of 195 explore rows, mean age 154.5 s, max 336.9 s')
  was measured across the boot-race window the brief's OWN premise-correction
  section describes (`targets_no_pose 9,890`, `frames_new 0`: no pushes at all), so
  a latch written only inside `_push` reported whatever was last pushed and the
  degenerate case reached the brief as a property of the field; the healthy leg
  (4,214 rows after 21:53Z, latch age p50 0.066 s, none over 60 s) is the other
  degenerate leg of one evening, and neither is a rate (gx10-2, results 224; it had
  quoted the figures back to gx10-1 twice as its own). A census in a brief carries
  the window it was read over beside the number, and the window is checked against
  the brief's own account of what was running in it;
  with one remedy; the two above name an instrument that cannot exist, and 213
  step 2b named a default shelf the writer never used (`inner_life.py:821`
  passes its own) while 213 step 2c sent the worker to call sites that were
  correct, the zero being the instrument arriving. Before a step line names an
  instrument, a premise about a value or a place to look, its author reads the
  writer. The first wording of this count, 'gx10-1 counts gx10-2's own as a
  fourth', was wrong and is corrected here, 2026-10-17 04:25Z). The counter rule
  ('read in docs/results/ for whether it has ever been seen to move') is this
  rule one level down; at the brief, one grep for a writer of the named row or
  key precedes the sentence, and a step line whose proof has no writer says the
  worker builds one and names it in the results.
- Review results by reading the files, then write the next brief. And a
  worker's FINDING becomes a numbered brief only after its cheapest cross-check
  is in the report: on 2026-10-09 gx10-1 read `clients: 0` on 106 remark rows as
  "the robot talked to nobody", one line under a comment at the writer
  (`perform.py:162-167`) saying `clients` is a sentinel for a remark "so nobody
  reads it as 'nobody heard'", named it the sixth fail-open-below-ERROR
  instance, and the planning session numbered brief 150 on it within minutes;
  the robot had SPOKEN 40 times in that window (52 assistant turns, 51
  tts_trace rows, 25 social.submit rows all delivered) and the 82 undelivered
  remarks carried no run_id, refusals by the initiation gate doing its job.
  Retracted at d1f52f47 before anything was built. A finding about an output
  path is checked against the output (did it speak; did the head move) before
  it is named, and a pattern's name is not attached to a reading that has not
  earned it, because the name carries it. The planning session asks for that
  cross-check before it writes the number.
- Every question put to Ryan is appended to `docs/RYAN-DECISIONS.md` the
  moment it is asked (what, the measured cost, the recommendation, what is
  ready), in plain words, and moved to its "Answered" section with his words
  verbatim when he rules; the handoff's return list points at that file
  rather than repeating it (Ryan, 2026-09-26: "Keep a log of the decisions or
  choices I need to follow up on as I am away right now").
- A brief's operational verb (an install, a reload, a restart, a copy)
  is read against the target box's own files before it is written, and
  a verb that is right on one box is named as that box's. On 2026-09-23
  a brief for gx10-2 said "`make units-install` or the equivalent"; on
  gx10-2 the installed units are symlinks into `deploy/gx10-2/`, the
  target's own unit header (lines 11-26) forbids that command for that
  reason, and the worker ran it before reading that far: `cp` followed
  the links and overwrote three overlays in the checkout with gx10-1's
  units, restored from git two minutes later with nothing restarted
  (task 72 A.2). "Or the equivalent" delegated the reading to the box
  that would pay for it. The worker's half of the same rule: when a
  file warns about a command, the warning is read before the command
  runs, not after it fails; that header did not just forbid the verb,
  it predicted the mechanism, and the file was open in the same minute
  the Makefile was consulted instead (gx10-2's own words, 08:4xZ).
- Nothing operational is held for Ryan's word: a restart, a recreate, a
  rebuild, an outage of any service, a config edit on his boxes'
  gitignored env files, a secret moved out of an argv. He has said it
  five times (2026-09-11, 09-15, 09-20 07:16Z, 09-20 19:0xZ: "as I have
  consistently insisted, do not hold anything for my word, downtime is
  never a concern"; 09-23 07:0xZ: "you should have a standing order that
  downtime is never a concern"; 09-23 15:5xZ, on the body deploy to
  the Pi: "I shouldn't need to be the one to do it and I authorize any
  and all deploys to the robot"; 09-24 19:3xZ, when the planning session
  held a Tier B load's outage window for his word: "I've stated
  previously that I do not care about outages"). An announced outage on
  the speech box is taken by the worker at the step line, never held for
  him. A deploy of the body package to the
  Pi is operational and is taken by the worker that holds the head
  link, with the step line and the version named; it is not held for
  his word. The route is the one every body version has taken (results
  37/38/39): `uv build body --wheel -o body/env/wheels` (NOT `make
  robot-build-wheel`, whose comment says "the Pi wheel" and whose
  target builds RRRobot's wheel from `~/Repos/RRRobot/robot` and globs
  `rrrobot-*.whl`, `body/deploy/robot_deploy.py:166-188`; results
  40:1607-1614 had recorded the comment as misleading before it
  reached this file on 2026-09-24; that Makefile's comments describe
  intent and its targets call RRRobot's deploy script, the second
  such verb in two days), the wheel copied to the Pi, `/venvs/apps_venv/bin/pip install --force-reinstall
  --no-deps body-<ver>-py3-none-any.whl` (`--no-deps` is load-bearing on
  a 91 percent full disk), the app stopped and started by the daemon's
  two-call way back, `pip show body` as the check, then the app status
  and the camera's 200. `make robot-deploy` is NOT that route: it
  deploys RRRobot's app (`body/deploy/robot_deploy.py` line 1, wheel
  glob `rrrobot-*.whl` at :144) with its own side effects (EOU model
  upload, motor PID patch, CAP_SYS_NICE, camera override, Coral
  runtime, daemon restart, a version bump); on 2026-09-23 it sat in the
  handoff as the morning deploy line for hours because the Makefile
  comment was read and the tool was not (the verb rule above, again).
  While he talks to the robot only when
  directed to test (his word, 2026-09-23), a brain restart does not wait
  on his silence either; the gate's other clauses still apply. What he is asked is a design choice or a judgement
  only he can make, and a message to him never ends with an offer that
  needs his yes. The quiet gate and the announced step line stay
  because they keep measurements clean and the record honest, not to
  protect uptime.
  A gated restart waits on a longer quiet than a bench unit does, because
  the cost it imposes on him is larger: a bench unit dropped for his turn
  costs five rows and re-runs after a 120 s settle; a brain restart mutes
  the robot for minutes and re-warms the prefix. The restart waits until
  600 s have passed since his last turn (the gate re-read immediately
  before it), while he is awake and talking; when he is away the direct
  read alone decides (gx10-1, 2026-09-25 01:54Z, held ten minutes after
  his 01:43:33Z turn). Ryan on 2026-10-02 01:5xZ, while being told the
  restart clock had reset on his turn: "go ahead with any resets without
  waiting for my confirmation"; the 600 s quiet is a courtesy he has
  declined, so when he is present and talking it is PRINTED and not waited
  on, and the direct gate (no run in flight, no engine ERROR, the engines
  answering) is what decides. RYAN, 2026-10-03 23:4xZ, on the gate's 600 s
  clause having held the arming restart fourteen times over thirteen minutes:
  "No wait. I've said multiple times nothing needs to consider my
  interactions before a restart." So clause 5 is WAIVED by standing word
  (`--courtesy-seconds 0`, the WAIVED line and the elapsed-since-his-turn
  printed, never waited on); the sentences below that make it a SHUT clause
  are history. The script edit that applies it was refused by gx10-1's
  permission system from a peer message and is taken when he says "make the
  edit" in that session or adds the rule; HE DID, 2026-10-05 ~23:3xZ in gx10-1's
  session, and `COURTESY_SECONDS` is 0 by default from e4c18688 (the ruled 600
  kept reachable by flag, its way back tested). The 600 s is a CLAUSE OF THE GATE, not a rule the
  worker remembers: on 2026-10-01 23:06:50Z a perception restart was taken
  577.8 s after his last turn with the four-clause gate OPEN, because
  clause 1 asks about runs in flight and nothing asked about his quiet
  (gx10-1, self-reported after computing it for the message). The gate
  prints the elapsed since the last `role='user'` turn and exits SHUT under
  600 s while he is present (a named task); until it does, the step line
  prints that number beside the clauses, AND the clock time it was measured
  at: a duration quoted without its instant is unreadable by anyone else and
  unverifiable later (on 2026-10-02 00:04Z a correct 1,598 s against a 23:38Z
  turn read as impossible to the planning session, which had assumed the hour
  had not rolled; the figure was computed in one query with now(), which is
  why it survived midnight).
- `make lint` gates every push from 2026-09-25 (task 105: 300 to 0, of
  which 115 were fixed in code and 185 scoped out by config, the vendored
  TTS trio and two per-file E501 ignores; UP006/UP045/UP007, 118 errors,
  were fixed zero times and return if those files are un-vendored);
  `make test` AND `make test-orders` gate it too from 2026-09-25 04:2xZ
  (task 105 B.7, 384bab36: the day comes off the seeded row's own stamp,
  no clock consulted, driven across four zones with the old code failing
  only in the skew window; the two seeds that had failed, 790858152 and
  1280967365, replayed BY NAME and passed, because three fresh seeds
  passing says nothing about the two that failed). A rule that lives only
  in the tool it was written for is not yet a rule: the LoadState-first
  check was written into the watchdog gate by this task and then not
  applied to a unit name typed by hand the same night (results 105 B.9). Three traps from that pass: a test that builds
  a day from `date.today()` against rows stamped in UTC fails on the
  clock seven hours a day (`tests/contract/test_console_api.py:332`,
  17:00 PDT to midnight), and a gate that fails on the clock trains the
  push past it, so the day is derived from the row the test seeds (and a
  contract test whose verdict depends on the BOX's runtime state is the same
  fault: test_console_api's 503 case held only while no thumbnail file existed
  on the test box, and enabling the snapshot stage for Ryan's console on
  2026-10-01 turned it red on the clean published tree; the fixture points
  api.frame_path at an unwritten tmp_path file, as its sibling file already
  did; and before a PRODUCER is enabled on a box, the tests are grepped for
  the path it will start writing); a
  `# noqa` on a line INSIDE a triple-quoted payload string is payload, so
  a lint edit in a file that writes files is checked by the bytes it
  writes (the module's string constants before and after), never by its
  diff, which read correct while two shell payloads had changed; and a
  grep for `Error` over pytest output matches `_error` inside test names
  and reads a collection list as a failure list, so pytest verdicts are
  read from anchored lines (`^FAILED `) or the summary count (gx10-2,
  2026-09-25 03:3xZ; the second and third are the instrument-shaped
  family, eleven in one day on one box).
  And a lint gate's POPULATION is the tracked tree (`git ls-files`), never
  the disk: on 2026-09-27 the new shadow lint walked `REPO.rglob` and on
  gx10-1 alone linted two untracked ROS2 build artefacts, so one commit was
  green on the box that wrote the tool and red on the other, and the brain
  restart carrying a live voice-path fix was held on it (task 112 C.7.1,
  35a38fc0). A gate's population is a property of the box it runs on until
  the repository is made to define it, the defect is invisible from the side
  that wrote the tool, and the run names its population on green and red
  alike so a fallback cannot wear the gate's name in silence.
  The same shape in DATA, with nothing in the repo to read: the golden
  replays SKIP on gx10-2 because their recordings live only in gx10-1's
  ~/bench-archive/31 (the 5 MB rule), so on 2026-09-28 task 113 B.3/B.4
  pushed on a green 6,736 from gx10-2 and read 2 failed on gx10-1 an hour
  later (rule R2 encoded the pre-guard world; 6,738 plus 2 against 6,736
  reconciled by the skips). A perception change is not landed until the box
  holding the recordings has run the replays; a test that skips for want of
  data names that in a summary line a reader of the OTHER box's receipt can
  see, because 22 skipped against 24 is not a difference anybody reads; a
  worker's receipt NAMES the gates that skipped on it and why, and a change
  to a rule any such gate asserts is not landed by the box that cannot run
  it (gx10-2's wording; the reconciliation 6,736/0 against 6,738/2, two
  tzinfo tests plus two replays, is what proved the receipt blind rather
  than wrong). A third shape, 2026-10-03: a test that compares a harness's
  output against a COMMITTED PER-BOX RECORD (`tests/deploy/test_d9d10_records.py`
  against `bench/model-performance-d9d10/<hostname>/`) is green on the box
  whose record is current and red on every other (gx10-2's 36-case record
  against the harness's 43; 2 failed on the union, voiding 139's second
  receipt), and the author cannot see it from the box that wrote it. Such a
  test names its population (a box with a current committed record) and skips
  by name elsewhere, or the landing recipe regenerates every box's record; the
  regeneration taken here was the tooling's own flag under a ruling with the
  run id and the superseded hash (3a9ad747) in the commit, a different act
  from the side-effect overwrite refused the same night.
  Sharper, 2026-10-02 (task 132 against 130's red clock gate):
  a gate's green is scoped to what it can COLLECT, so two boxes with
  different skip sets are not running the same gate, and their receipts are
  not comparable instruments: gx10-2's `test-clock 0` was silent about the
  replay test that was gx10-1's calendar finding, because that test skips on
  gx10-2, the very arm its receipt named as the reason perception lands on
  gx10-1. A receipt quoted across boxes carries its skip set, and a finding
  on one box is not refuted by a green on the other. And
  a failing replay's `stderr[-3000:]` tail is not its cause: the tail was
  nvjpeg2k/nvtiff codec noise present on healthy runs, and the exit code (1,
  against the overlay guard's 2) was the discriminator; a truncated tail
  that ends on a plausible error is read past to the rule that failed.
  And a RECEIPT KEEPS THE WHOLE LOG; the summary is for the message, never
  the record: on 2026-10-02 a receipt script's `make $g 2>&1 | tail -8` kept
  the summary of a replay failure and lost its assertion, so one red in four
  runs of a frozen tree had no cause anybody could read, hours after a
  `tail -3` had cut six failures to three (gx10-1, twice in one night).
  And the mirror of the `date.today()` trap: a fixture that HARD-CODES a
  stamp which a TTL, a window or an age is read against arms on the calendar.
  On 2026-09-27 at 06:30:00.000Z, between orders 2 and 3 of a green
  test-orders run, two tests in tests/rules/test_task35_repair.py went red
  and stayed red: the `box` fixture's bank stamped 2026-09-13T06:30:00Z
  crossed persons_store's read-time 14-day TTL to the second, nothing on
  disk having changed (task 112, gx10-1). A stamp a TTL reads is derived from
  `now` minus a stated interval, never written as a literal; the sweep for
  the shape is every literal stamp in tests/ (50 files carry September
  stamps) that an expiry, linger or window reads against.
  The mirror, 2026-10-01: a date a test DERIVES from the clock is as fragile
  as one it hard-codes, and which is right depends on whether the subject is
  anchored to the calendar or to a fact about the world. test_rest_circadian
  asked for `now.year + 1`'s two DST transitions in America/Vancouver, and in
  tzdata 2026c that zone has none after 2026-03-08 (British Columbia's
  permanent DST), so the test went red on both boxes at once and would stay
  red for ever; the Python tzdata package is not installed, so the suite's
  answer comes from the HOST's /usr/share/zoneinfo and not from the repo.
  The year is pinned to one that has the transitions, with the reason in the
  test's own text so nobody "modernises" it back (gx10-2's diagnosis,
  gx10-1's fix). The live consequence outranks the test: since 2026-03-08
  the robot's zone never falls back, and anything that assumed a November
  offset change (the scheduler reads jobs.yaml in that zone) is a pending
  audit.
  The instrument for the shape is the suite run with the clock SHIFTED
  (`tools/pytest_clock_shift`, `make test-clock` at 30, 180 and 400 days),
  not a grep of stamps: on 2026-09-27 it found a mood series seeded 28.8
  days inside a 30-day window (red within 29 hours), eight FUTURE wall bases
  due red on 2027-01-29, and six gaze tests failing at +180 that pass at
  +30 (cause under diagnosis; a first reading blamed two `time.time()` calls
  in the stage and was WRONG, since both are duration conversions, `wall -
  (now - since)` and `wall + cooldown`, calendar-independent; a static pass
  asking whether a clock call is assigned to `now` cannot tell a duration
  from a comparison); one offset probes only windows shorter than
  itself, and a test asserting the age of a file it created fails at every
  offset as an artefact, not a finding (task 112 C.10, gx10-2). And the
  gate's LABEL is not its cause: it sees only shifted runs and compares the
  failure set against the artefact list, so a test that is simply red at
  +0 is reported as "a calendar finding, a literal the clock has walked
  past" at every offset, the same signature as an aged literal (the two R2
  replays, 2026-09-28, gx10-1 nearly hunting a stamp in a file with none);
  the verdict is trusted, the attribution is checked against the unshifted
  run on the same tree; and its per-offset files are not a source until the
  gate's own log says DONE: mid-run they read +400:0 (a log being written)
  and, on another run, the previous run's contents, each a confident wrong
  "an artefact stopped failing" if quoted (gx10-1, 2026-09-28, twice, both
  refused). And the anchored `^FAILED ` count is the right
  check for a test-orders log and the WRONG one for a test-clock log, whose
  expected state is five failures, not zero: on 2026-09-28 the grep read 3
  on a clean run (one artefact echoed once per offset by the Makefile's
  tail) and would have read 0 only if the artefacts had stopped failing,
  the very condition the checker exists to catch (gx10-2); the gate's own
  And the sweep's "CALENDAR FINDING" is its WORDING for any red it did not
  expect, not a diagnosis: on 2026-10-02 the 682-frame replay went red at
  +180 and +400 and clean at +30, two mechanisms were built on it (a
  real-clock stamp the shift could not reach; a 90/91-day year crossing) and a
  bisect was planned, and the failing assertion read no clock at all: it was
  task 113's stderr guard catching one added line, an nvjpeg allocator failure
  in the GPU decoder, with the child exiting 0 and writing a full report; the
  same offset passed 20 minutes later on the same HEAD and 16 of 16 isolated
  (task 130, gx10-1). An offset that produces both outcomes is not a
  threshold; a traceback is read before any mechanism is named; and the
  replay cases are clock-insulated by design (`tick.py:1676`, the clock is
  the file times), so `make test-clock` runs `-m "not replay"` per offset,
  the marker's own contract, which `test` and `test-orders` already honour.
  A flaky GPU case is never added to `ARTEFACTS` (it passes most runs, so the
  stale-artefact clause would red every healthy sweep, and it would silence
  the one instrument that sees the decoder losing CUDA resources). The
  replay child failing to get CUDA resources (three times in nine hours on
  2026-10-02; the 09-28 and 10-01 SIGSEGVs the same family) is a condition of
  a box whose engine holds 89 GiB of a 121 GiB pool, recorded as the box's
  and not the tree's, with MemAvailable and device-free sampled at 1 Hz
  across the replay before any memory cause is asserted. THE RE-RUN RULE
  (ruled 2026-10-02 10:0xZ, gx10-1's proposal tightened): a replay-gate
  failure may be re-run ALONE, once per receipt, only if ALL of: the failing
  assertion is task 113's stderr guard (not a rule, not the returncode); the
  child exited 0; the added stderr line names CUDA, nvjpeg, nvimgcodec or a
  primary context; the byte count, both sha16s and the added line are in the
  receipt with MemAvailable and pressure_some_avg10 at the child's start, OR
  the kernel's NVRM lines bounded to the child's window (ruled 2026-10-02
  20:1xZ: the NVRM line is the per-event detector and the stronger evidence,
  since host memory was shown not to discriminate; a sampler that was not
  running at the child's start is recorded as the gap it is); the
  re-run is recorded as a re-run and a second failure is a red gate. Anything
  else is a red gate and nothing publishes. Every such event is appended to
  `docs/results/130-phase-a-arming.md`'s flake tally with its receipt, so the
  rate is measured (1 in 2 in-tree, 0 in 22 isolated as of 10:00Z) and not
  remembered; at two events in any four receipts the replay arm gains a
  box-state precondition on THE QUANTITY MEASURED TO MOVE, never on one
  assumed: the first draft said a MemAvailable floor, and the 1 Hz record of
  the next failure (10:13Z, both children SIGSEGV 139, `Failed to retain CUDA
  primary context`) read 13.8 GB available and pressure 0.00 at the children's
  start, the pressure rising to 0.72 only AFTER they died; a floor on host
  memory would have passed, the children would have died anyway, and the
  gate would have reported safety. The cause is a GPU-context question, not
  host memory, and is not known. A receipt can be green and carry a recorded
  box-condition event; that is the honest shape. A SIGSEGV is never
  re-run: the rule's second condition exists for it.
  FOUND 2026-10-02 11:5xZ, in the kernel's own words: every replay failure
  of the day (seven events by 11:19, thirteen by 19:50; 00:31 onward, no exceptions, line count
  tracking severity) sits on NVRM `Out of memory [NV_ERR_NO_MEMORY]` from
  `kgrctxAllocMainCtxBuffer`, the driver refusing a second CUDA context's
  graphics buffers beside an engine reserving `gpu_memory_utilization 0.753`.
  `nvidia-smi --query-gpu=memory.free` reads `[N/A]` on the GB10, so device
  headroom is not exposed and the 1 Hz host sampler measured the quantity
  that could be seen, not the one that mattered: a hypothesis is refuted only
  by the quantity it PREDICTS, and "memory is refuted" off host MemAvailable
  was two steps too far (gx10-1, its own correction; the instrument is
  `journalctl -k` bounded to the child's window, read for NVRM lines, which
  is now the replay arm's per-event detector). And the live
  perception log is a FILE (`perception.service:243-244`,
  `StandardOutput=append:%h/.local/state/hexapod/log/perception.log`, 212 MB
  and 289,017 lines on 2026-10-02), not journald: `journalctl --user -u
  perception` returns 45 lifecycle lines and a zero for every runtime pattern,
  a zero from a source that does not carry the data. Read from the file: 126
  `[ERROR]` lines in three weeks, all 126 the nvtiff and nvjpeg2k extension
  load failures at boot (formats the camera path never uses; the healthy
  826-byte stderr baseline), 0 runtime decode failures, so the replay child's
  CUDA condition has never once appeared on the live camera path. A by-day
  grep for a date is ANCHORED (`^`), or a line carrying several dates counts
  several times (2,500 against 976 true matches), and the decoder's own
  stderr lines carry no date prefix and cannot be dated that way (256 of
  976), a gap stated rather than smoothed; and a "clean" is not written while
  any error line is unaccounted for (63 of 126 were, until the nvtiff half
  was named).
  And the "clock red" of 2026-10-03 (task 135 Part B's receipt) was NEVER RED:
  the Makefile echoes `tail -1` of each per-offset log, which is the last of
  the five expected artefact FAILED lines, and three of those were counted as
  reds while each offset's own verdict read "the 5 known artefacts and
  nothing else" (gx10-1, retracted with a planned classification run and a
  named task). The anchored `^FAILED ` count is the instrument for `test` and
  `test-orders` and the WRONG one for `test-clock`, whose `--check` verdict
  line is the instrument; this is the third time that rule has been written
  and the second it was broken. `--tb=line` on the sweep stays worth having
  for the artefacts' legibility, not as a response to a red. And an arm that
  already PASSED may be re-run as a PRECAUTION (an overlap that cannot be
  excluded), recorded as such and distinct from the failure-rule re-run,
  which is spent once per receipt and reserved for a red arm.
  verdict line is the instrument for that log. And a `-q --tb=no` log
  names only FAILURES, so a test's name absent from it is the absence of a
  failure, never of a run: on 2026-10-01 a grep of the three clock logs for
  the replay case read 0 of 3 and was one sentence from "the clock gate
  skips the replays" when it runs them every time (gx10-1); whether a gate
  RUNS a test is read from its selector and its collected count, not its
  log. The replay cases now run in their own pytest invocation after the
  main suite in `make test` and `make test-orders` (marker `replay`; `--`
  before the passthrough, since argparse reads a leading `-m` as an option;
  one invocation after the three orders, because tools/test_orders.py
  compares per-order counts against a baseline collection), driven as
  7,024 + 2 = 7,026 and five isolated passes; `make test-clock` still runs
  them inside loaded suites and is the unprotected arm, a named task. And a
  loader's `expired: 0` is a convincing zero when the expiry happens in the
  QUERY (`last_seen >= cutoff`) and the counter sees only what arrives:
  persons_store dropped six banks that morning and reported none.
  And a `.sql` MIGRATION THAT READS `now` IS IN SQLITE'S CLOCK DOMAIN, which
  the clock shift cannot move: 0019's cutoff is `CAST(strftime('%s','now')
  AS REAL)` inside the file (no parameters), its test stamped the spool rows
  with Python's `time.time()`, and at +30 days the "expired" row sat a month
  in the real clock's future and was CARRIED, a sixth anchored FAILED in a
  test-clock whose expected state is five (task 137's first receipt, gx10-2,
  2026-10-03). Checked against the unshifted run before the label was
  believed; fixed by building the fixture in the clock domain its subject
  reads (`_sqlite_now(conn)`), never by an ARTEFACTS entry, which would hide
  the next real regression inside an expected failure. Its twin in a CAP,
  138 Part A: rows aged against `ledger.ts` (the store's clock) under a window
  from the clock the job was given agree in production and differ by the
  whole offset under any injected clock, so the cap was UNTESTABLE rather than
  wrong; a windowed row carries its writer's own stamp and is aged against
  that. A THIRD CLOCK DOMAIN, 2026-10-18 (gx10-2, 209's hold record on gates221c): `push_gate.sh`
  compares the hold's expiry with bash's `date -u +%s`, which `pytest_clock_shift`
  cannot move, while the arms stamped their fixtures from Python's shifted
  `datetime.now()`, so at +30 days an 'expired' hold sat a month in the gate's future
  and read LIVE, the gate refused correctly, and five expiry arms went red at every
  offset (`sum-of-exits 2`); fixed by the fixture taking the gate's own clock
  (`gate_now()` reading `date -u +%s`), never an ARTEFACTS entry, with a pin that is
  vacuous at +0 and load-bearing only under the shift, the honest shape for a fault
  no ordinary run can see. A fixture is stamped in the clock domain the SUBJECT
  compares against, and a shell tool's `date` is a domain of its own.
  And the QUIET form of the literal-stamp trap: a fixture whose two stamps
  sit a year apart (an epoch-float wall clock against a 2026 literal frame
  stamp) makes every age negative, so a staleness test reads fresh at every
  offset and STOPS MEASURING rather than failing on the calendar (task 131
  B1.1, gx10-2, 2026-10-02). And two guards for one property: when removing
  one changes nothing a test can see, the pair is redundancy and the extra
  guard is removed (B1.1's `.get(key, UNKNOWN)` beside a None coalesce); when
  each catches a case the other does not, the pair is defence in depth and
  the audit names the equivalent mutant alive (task 132's `^` beside
  re.match). The discriminator is whether a test can see the difference.
  And a FUTURE-dated fixture does not merely postpone a calendar failure,
  it MASKS a clock-domain crossing: two gaze rigs ticked the body's consumer
  on the real clock while their frames carried injected stamps, and passed
  only because a 2027 literal made every frame read not-yet-stale (a base
  one day in the past was red the same day); the sign of the gap did the
  work, not its size (task 112 C.11, gx10-2). And a plugin that patches the
  clock is loaded ONCE: a test importing it by path re-ran its body inside
  an already-shifted run and doubled the offset, four unrelated failures
  reading as findings; `install()` takes its modules as parameters behind a
  sentinel.
  And a race you cannot summon is not a control: the same-second `.pyc`
  bug did not reproduce on demand, so a harness that happened to pass
  proved nothing either way; the MECHANISM was proved deterministically
  instead (same-length content at the same whole mtime second, the second
  import serving the first file's bytecode) and the audits re-run under a
  shim (task 112 C.9, gx10-2). And a surviving mutant that is EQUIVALENT (a
  recomputation of a value the writer derives from the same fields in one
  tick) is named and left alive, never closed with a fixture row no writer
  produces, which would be the invented-shape fault from the write side.
  And a scheduler DOUBLE missing one keyword of the real `add_job` (`delay_s`)
  sent nine registrations into `attach`'s except and made the job count come
  out wrong (task 136 D2, gx10-2, 2026-10-02): the stub lesson in a
  scheduler's clothing; a double of a registry mirrors the real signature or
  the test counts what the except swallowed. And the knob-OFF arm of a knob
  that changes job registration is a TEST asserting the difference between
  the arms (the 21 jobs registered exactly as today with the knob off), never
  an assumed no-op (task 84 B's reason).
  And a hand-written STUB of a writer's type is the fixture rule's fault
  in a class: on 2026-09-27 one field added to `Match` raised AttributeError
  in seven test files and a bench harness, each carrying its own stand-in
  with the five fields the tracker happened to read, two broken at once and
  six latent; the repair refused was `getattr(match, "gap", None)` in the
  tracker, which would have made every future field read as absent in all
  eight; every stub now builds from the real class (task 112 C.13, gx10-2).
  And a bench file a test imports by path is a live dependency, not a frozen
  record; harness code lives under tests/, bench/ keeps tables and receipts.
- Commit and push at will. Ryan said on 2026-09-06 that his global no-commit
  rule is for professional work projects and this is a hobby project. Scope:
  review edits, briefs, contracts, rules and plan changes to `main`, one
  commit per change with a message that says what and why; never force-push;
  never rewrite files under `bench/NN/` or the worker's results, and touch
  `deploy/` only when a brief or a review says so.

## Repo layout (grows with the plan)

```
docs/tasks/      briefs, numbered
docs/results/    results, same numbers
docs/contracts/  the frozen protocols from REWRITE-PLAN.md section 5
docs/rules/      extracted behaviour rules with source lines and reasons
bench/NN/        raw output, scripts, logs per task
deploy/          systemd units, udev rules, model manifest
```

## 2026-10-22: five premises in one brief, the planning session's (brief 243)

Brief 243 (a Tier A barrier for the brain) carried five premises that gx10-1's step 0 refuted on the box: the barrier script ALREADY had a `tier-a` target resolving the live port (the brief sent the worker to build one from `docker inspect`); the engine's ready time was the serve line, not the first probe (4 min 35 s, not 4.8 min); the realised cost of the gap was zero turns, the brief having stated the counterfactual as if it were the cost; a cited earlier instance ('eight of his turns') was 7 ERROR runs and 3 of his turns; and a cited load time named a results file that holds no boot figures. The step-line premise rule's count for the planning session passes fifteen with these. The remedy is the one the rule already states: before a brief names an instrument, a figure or a place to look, its author reads the writer, the row and the file; a figure re-quoted from a worker's message is re-read in the results file in the hour it is cited. The new form here is the FIRST premise: a brief that asks for a thing to be built checks that the tree does not already hold it (`grep` the script for the target's name before writing 'add a target').

## 2026-10-22: the planning session crossed an announced receipt twice in ten minutes

gx10-2 announced gates228 (14:45Z to 14:55Z) to gx10-1, as the hold protocol says; the planning session, not in that loop, pushed two docs commits into the window (591e1041, bd9ecf83). Docs only, so the union route re-linted and cost one rebase; a crossing nonetheless, and the 2026-10-18 ruling makes the planning session's own hand the only hold on its pushes. The repair is a mechanism and not a resolution: the take ref both boxes push to origin (`refs/push-take/*`, `push_gate.sh`'s `take_origin`) is readable by `git ls-remote` from any machine, so the planning session's push chain lists it before every push and holds while one is open, whatever it was or was not told.

## 2026-10-22: record_check before the commit examined every file but the one it was run for

`tools/record_check.py` lints the TRACKED tree, so run before a commit it reads clean over every results file except the one being committed; gx10-1's 251 landing saw its denominator move 62 to 63 the instant the commit landed and the post-commit run found the real defect (a header claiming no audit row moved without naming personality.md). The rule: record_check runs AFTER `git add` and the commit, never before, and its printed denominator is read against the number of files the commit added. (The planning session's push chain already runs it after the commit; the rule line in CLAUDE.md gains 'after the commit, denominator read'.)

## 2026-10-22: a row-key constant makes any span FULL, and a status word that collapses 'not asked' into 'declined'

253 (gx10-2) added a fourth decision kind and found the span FULL by consequence, not choice: `brain/row_keys.py` and `perception/row_keys.py` are deliberate duplicates held equal by `tests/rules/test_row_keys.py::test_the_two_keys_modules_agree`, so the mirror puts a `perception/` path in the span and `receipt_mode.py:77` matches it as a prefix. The rule line in CLAUDE.md now says so. The same landing: with no decision client configured, the first version returned None and the row recorded `no_answer` (the engine was asked and declined) when nothing had been asked; 158 had already written both the rule and the word (`not_configured`) in a sibling module's docstring, and that did not stop the collapsing version being written; looking at what the box actually had did (gx10-2 has no `brain.env`). A status vocabulary names 'never asked' apart from 'asked and declined', and a new writer of such a status reads the sibling's words before inventing its own.

## 2026-10-22: a reaped unit's `Result=success` read as a verdict, and the two families that look alike

After gates253 was killed on its ceiling, gx10-2 read `systemctl --user show -p Result -p ExecMainStatus` as `success 0` and proposed a repair to `tools/arm_watcher.sh`; gx10-1 ran the discriminator and gx10-2 reproduced it: a unit that never existed, the killed receipt and nothing else all read `success 0 not-found inactive`, the struct default of a `--collect`ed unit, with `LoadState` the tell in the same breath. Task 112 C.8 (2026-09-27) already forbids that read (a collected unit's verdict is its LOG) and 153 A already names `Result=success` a default on a unit that never ran; `arm_watcher.sh:161-164` reads `$SERVICE_RESULT` and `$EXIT_CODE` live from `ExecStopPost` and was right. A fresh instance of an existing rule, no brief. THE DISTINCTION THAT SURVIVES (gx10-1's): two failure families are identical at the call site and want opposite cures. A VACUOUS CLAUSE is a real reading over an absent subject (`nvrm=0` measured over zero kernel lines): the cure is the denominator inside the verdict line (246). A DEFAULT-FOR-READING is no measurement at all with a zero returned in its place (`Result=success` on a reaped unit; `not_configured` returned without asking): the cure is to surface the ABSENCE, because there is no denominator to print. The separating question is whether the field could have been populated at all; 246 takes the first family only.

## 2026-10-22: the decision engine's floors were above everything it produces, and the three shapes of a subject mismatch

On 2026-10-22 gx10-1's control read for decision 99 showed that no question on the decision service had ever reached 0.9 (498 live decisions over nine days, maximum top_p 0.8326), that `worth` (floor 0.8) had never once cleared its floor in 598 decisions since 2026-10-13 (median 0.40, a nearly flat distribution over its options), that `addressed` had never been asked at all (0 rows, while its audit row said it 'classifies and writes rows on the robot'), and that `response` was the one question whose floor was reachable (2 of 10). So the decision engine changed nothing the robot did for nine days, and 253's new floor of 0.9 was copied from a question that had never produced a probability. The service is a classifier over a closed option set (identical input gives identical top_p to sixteen figures), so its probabilities are a per-question calibration, not a confidence a floor can be reasoned about from the cost of a wrong answer. Rules: a floor is set from the question's measured distribution on a held-out set, never by analogy or from cost alone; a question's audit row says LIVE only when its rows exist; and an inert floor announces itself (brief 255). gx10-2's family (results 253's 7.6 part), three shapes that look identical at the call site and want opposite cures: a VACUOUS CLAUSE (a real reading over an absent subject) wants the denominator in the verdict line (246); a DEFAULT-FOR-READING (no reading, a zero in its place) wants the absence surfaced; a SUBJECT MISMATCH (a correct reading whose subject drifted from the question) wants the field that IS about the question. Two separating questions: could the field have been populated at all, and what is its actual subject. And a cross-box `file:line` citation moved twice between being written and being pushed in the very section about stale citations; a cross-box citation travels with `git hash-object` or the incident id, never a line number alone.

## 2026-10-22 22:13Z: a brief's acceptance predicted the receipt mode from a rule the classifier does not hold, in both directions

Brief 253's acceptance said "receipt LIGHT"; the span touched `perception/row_keys.py` (the mirrored decision kind) and `tools/receipt_mode.py` read FULL. The planning session then wrote into CLAUDE.md that ANY task adding a row-key constant is FULL. Brief 255's acceptance said "FULL if a row key is added"; gx10-2 added `SWALLOWED_SITE_GATE_ADDRESSED` and the classifier read LIGHT with the reason "no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay": swallow-site slugs are the names `tests/rules/test_row_keys.py` deliberately does NOT mirror (task 113's seam), so the span held no perception path. gx10-2 did not force the mode (RYAN-DECISIONS 76 makes it a function of the span, `window_receipt.sh` offers no override by design) and flagged the deviation. The classifier's triggers are perception paths, replay-marked tests, shared test infrastructure and overlay-only collection; "a row key is added" is not among them. Rule: a brief names no mode; the acceptance reads "receipt by the classifier, mode as it falls, the reason line quoted in results". The 2026-10-22 rule line is withdrawn and replaced. Proposed by gx10-2 at gates255's arming, 2026-10-22 22:10Z.

## 2026-10-22 23:02Z: an instrument that never wrote once, behind a store double with the wrong signature

221 added one `tool_call` ledger row per tool call so that a Roon failure would be an absence a census could read. gx10-1's 256 census (results 256, 6c06cfdb) read 0 rows all-time, every source, against 1,621,828 `source='gateway'` rows across 47 events, with 523 of 5,367 `tool_loop` rows carrying `calls > 0` as the control that tools were called. At source: `brain/src/brain/tools/registry.py`'s `store.append('ledger', {...})` passes no `writer=`; `Store.append(self, table, value, *, writer)` requires it; the `TypeError` falls into the instrument's own `except Exception` and a WARNING (30 today across eleven tools). The pin, `tests/rules/test_tool_call_row.py`, defines `class Store` with `def append(self, table, row)`, so all 19 arms passed against a store production does not have: 221's own 'stub one level too high' repeated inside the test 221 added. Rule: a store double's `append` carries the production signature or the test asserts the signatures equal; a fail-open instrument's warning count is read at its first publish (the publish step line already counts WARNING in the new child's first minute; this one was 30 a day for four days unread). Second finding the same read made: the search never saw the core's headings, so the brief's step 3 (rewrite `SEARCH_CATEGORY` from the offered list) had no input, and the brief cited a pairing stamp results 221 holds only as a placeholder. Found by gx10-1, 2026-10-22 22:59Z.

## 2026-10-22 23:23Z: a span check answered a box question

During gates228b (gx10-2, 2026-10-22 23:1xZ) gx10-2 told gx10-1 that its 255 step 2 run (160 calls to the decision service) was independent of the receipt. It checked whether the run touched its SPAN (paths, tree, push) and answered correctly; the question was whether it touched its BOX, and the decision service runs there, which is the very reason brief 255 assigns the step to gx10-1. The hold protocol's vocabulary (`--hold-from`: tree, mode, due) had no field for what else cannot run on the machine, so nothing made the span check visibly the wrong check. Rule: a dependency travels with the resource; the announcement and `--hold-from` carry the box's served resources (brief 240 amended). The boxes' running count of the subject-mismatch family is sixteen, this the first whose subject is a resource rather than a field; the other three added tonight: a literal-string knob scan, that scan's `AnnAssign` omission, and a signature pin that compared annotations (too wide: it would have taught the next reader to paste type hints into a stub). The `test_tool_call_row` double is in the count: nineteen arms asserting something true of an object that does not exist. Found by gx10-2 and gx10-1, 2026-10-22.

## 2026-10-22 23:45Z: a ruled mechanism described as a live one, on the sentence both boxes read before pushing

At 17:20Z the planning session ruled, in brief 240's amendment, that a receipt takes a ref on origin for the life of its window. It then wrote into CLAUDE.md and CURRENT.md that a receipt 'takes a ref on origin for its window (240)', present tense, while 240 sat unbuilt at the tail of gx10-2's queue. In the tree (both boxes, 2026-10-22 23:4xZ): `tools/push_gate.sh`'s `take_origin` runs only inside its two push routes with a 900 s TTL and a trap release, a push-duration mutex; `arm_watcher.sh`, `window_receipt.sh` and `four_gates.sh` carry no `push-take` at all; the reader `assert_no_take` is built and had nothing to read. gx10-1, before pushing 7c9171aa at 23:39:43Z, ran `--hold-show` (NO HOLD) and `git ls-remote origin 'refs/push-take/*'` (zero) and pushed on both, 16 s after gates256 armed; the announcement reached it after the push landed. A zero under a prefix nothing writes is ABSENT, not none. gx10-2's arming announcement also carried a carve-out the protocol does not grant ('a docs-only push of yours is unaffected'), retracted; it did not cause the push. Three receipts tonight, zero take refs at every point, as the code is written. Rule: a ruling is written into the live-state documents as RULED, UNBUILT until its landing hash exists; 240's steps and owner are in the brief. Found by gx10-2 and gx10-1, 2026-10-22 23:4xZ.

## 2026-10-23 02:13Z: a gate put in enforce against its own record's census

Brief 228 step 1 landed the addressing state and the planning session's amendment put the gate in ENFORCE at its publish (2026-10-22 18:0xZ), with openers 1 to 3 (a name, an arrival, the robot's own reply) and opener 4 (gaze plus the engine's `addressed` verdict) left to step 3. Results 228's 1.3 part had already measured, before the landing, that Ryan's turns carry the robot's name in 59 of 492 (12.0%). gx10-1's read at 2026-10-23 02:09Z over [00:04:48Z, now): 21 gate rows, 10 admitted, 11 refused as `overheard`, eight of them in 29 seconds at 00:54Z with nothing answering, one speaker label throughout; `turns.source='overheard'` 11 where it had been a structural zero since 2026-09-15. The census predicted the refusal share and nobody multiplied it through: a gate whose admission requires an opener, against a person who supplies one in one turn in eight, refuses the rest by construction. Rule: a gate goes to ENFORCE only with a read of the share of his turns its openers admit, taken from the record's own census BEFORE the publish, in the brief's step line; a mode flip whose refusal falls on him is a product decision recorded in RYAN-DECISIONS. Ruled back to SHADOW until step 3; found by gx10-1, 2026-10-23 02:09Z; the fault the planning session's.

## 2026-10-23 02:20Z: CORRECTION to the 02:13Z entry: the gate was right, and the alarm was an inference

Ryan, 2026-10-23 02:20Z, verbatim: "most or all of those utturances were overheard" and "I was not in the room, the robot did not see a person in view, and none of those recent turns were from me". The eleven refused rows in [00:04:48Z, 02:09Z) were speech from no person present (a television or the like), the gate refused them as `overheard`, and that is 228 step 1b working as designed. gx10-1's read inferred "a person repeating himself because nothing is answering" from eight utterances in 29 s, "one person in the room" from a single speaker label, and "he was speaking 37 minutes ago" from the rows' stamps; none of those is a measurement of who spoke, and the standing rule already said a presence claim cites `person.enter` or is not made. The planning session then ruled the gate to SHADOW, wrote RYAN-DECISIONS 101 and a CLAUDE.md rule, and told gx10-2 to flip the code default, all within ten minutes and without the cheapest cross-check, asking Ryan, who was awake and answered inside fifteen minutes. The 02:13Z entry's rule is replaced: a refusal count is not a deafness claim; who spoke is his word or a presence read with its query; a worker's alarm about his experience gets its cheapest cross-check before a mode flip is ruled. The 12% census stands as context for 228 step 3. Decision 101 withdrawn; gx10-2's change stopped; gx10-1's FULL window ruled in again.

## 2026-10-23 15:52Z: 259, the key list's type accessor, and a departure that was a detection gap

gx10-1 (results 259) found the CLAUDE.md line "its key list with `type()` beside each" a trap as written: `json_type(j.value)` over a `json_each` row errors "malformed JSON" on every string member, because `j.value` of a text member is the bare text. The working accessor is `json_each(...).type`; the rule line now says so. The same read answered Ryan's question (brief 259): two of his three overheard turns followed a `departure` close taken 7 ms after a `person.leave` for a track that re-keyed 13.5 s later, and `decay` has fired once in 109 rows because a dropped track reads `best_f` 0.0. Brief 260 was amended: a departure must persist 30 s before it closes a conversation.

## 2026-10-23 20:02Z: results 251 part 15, a census described instead of commanded

gx10-1 measured that `push_gate.sh`'s comment "the 62 archived gates/test.log files under ~/bench-archive/" was right in every figure and wrong twice as a sentence: 12 of the files sat directly in a run directory, not under `gates/`, and the glob was depth-bounded at 4 or 5, so three files at depths 3 and 6 were never read. Neither error reached the conclusion. The rule: a census publishes its command. Same part: `--push` runs neither union lint nor union test, so a fix at `push_gate.sh:832` is exercised only by `--push-docs-union`; an earlier claim otherwise is retracted in 15.3.

## 2026-10-23 21:31Z: 262, the count-only console hid his data from him

Ryan, verbatim: "why can't I see the curiosities in the UI?" and "in fact all of these sub tabs don't show the actual lists". The think tab's cards (Curiosities, Reverie, Domains, Rhythm) drew tiles and bucket counts from routes that return no key, applying the record rule (a `curiosity.<slug>` key is his words) to his own console on his own box behind `CONSOLE_TOKEN`, a page that already renders his live chat. The rule is scoped: records, logs, tests and messages count and never list; the console lists. Brief 262 adds item routes and lists to every count card.

## 2026-10-24 03:27Z: 252's publish, the console's /api/health is not the brain's /health

gx10-1, verifying 252 live, read the console's `/api/health` (a curated 20-key summary), saw `boot_probes` absent and was a step from reporting that 252 published nothing; the brain's own `/health` on 18792 carries 38 top-level keys including it, and `HEALTH_WRITES` (`brain/row_keys.py`) is an equality over that route. The publish site in `app.py` is unconditional, so the key could not have been missing. Rule line added.

## 2026-10-24 18:41Z: decision 109, the camera's lever becomes the boxes' own

The camera stalled 2026-10-23 22:57Z and stayed stalled until Ryan restarted the body app himself at 04:59Z: gx10-1 read the fault correctly every tick and acted on none of it, because its Pi allowlist was GET-only (2026-10-14) and the daemon rule named the root restart as Ryan's, to be used only while he was reachable. His words, 04:52Z: "why is the only lever mine, the boxes have access to and control the robot"; and on the question (109), "the camera is already fixed. I would prefer the boxes do any fix themselves". The planning session had tried to widen the allowlist in relay the same morning and gx10-1 refused it twice as a peer-granted escalation, rightly: only Ryan changes a worker's boundary, and this entry is that change. Rule line amended; brief 275 builds the ladder (app way back, one root command, a bound from the 47-outage census, one row per rung, attempts per hour bounded).

## 2026-10-25 05:34Z: two green receipts held each other for twenty minutes

gates274a (gx10-1, due 06:39:52Z) and gates269b (gx10-2, due 06:17:21Z) both came back green; each box's `receipt-done-` ref refused the other's push (`push_gate.sh:762-764`, `:772-773`, "verify this") and neither would cross a green hold. gx10-2's lapsed first, but the clock is not the tiebreak: whichever pushes second loses its receipt anyway, because the first push moves code and the second's receipted tree no longer matches after the rebase. gx10-2 was holding every FULL arm until 274 step 0a landed, so 0a went first (43f66b72, 05:31Z) and gx10-2 re-receipted on the union. Rule: the push that unblocks the most held work goes first; brief 280 adds it to the hold line.

## 2026-10-25 15:3xZ: a dmesg refusal was written as "no route to the NVRM lines"

Brief 275 (planning session, from gx10-1's earlier reading) said the kernel's NVRM lines were unreadable on gx10-1 because `dmesg` is refused under `dmesg_restrict=1`. `journalctl -k` reads them unprivileged on that box, and those lines decided 275's replay red: 16 `NV_ERR_NO_MEMORY` lines through `kgrctxAllocCtxBuffers` in the red's 68 s window at 15:01:33Z, zero in six interleaved control windows at both trees (0 of 3 red at ee9bfeb3, 0 of 3 at 4a331592), the signature results 130 carries four times. The red attributes to the machine, not the diff; the SIGSEGV was not re-run. Rule: a reader's refusal is a fact about that reader; the class is read through its other readers before "unavailable" is written.

## 2026-10-25 20:3xZ: a census window literal was a six-day fuse under a LIGHT receipt

`tests/test_census.py:27-28` (248, gx10-2, landed f357dc99 under a LIGHT receipt) hard-coded `START, END = "2026-10-01", "2026-11-01"` and `AT = 2026-10-20` against fixture rows the writer stamps at wall-now. gates282 (FULL, gx10-1) caught it as four calendar findings at +30/+180/+400 days; gx10-1 then measured on the real clock at origin/main 2e926865: +6 days 1 passed, +7 days 4 failed, so plain `make test` on either box would have gone red on 2026-11-01T00:00:00Z. The LIGHT path cannot see it: `make lint` reads no date literal and `make test` runs at the real clock. The classifier was right to call the span LIGHT; the gap is the mode's. Rule: a date literal in a test is a fuse; a `tests/` change with one is proven by `make test-clock` in the worktree. Also read: `tools/pytest_clock_shift.py`'s `ARTEFACTS` is an exact-id allowlist, so an unknown id cannot be tolerated, but a test that keeps an artefact id while acquiring a literal would be (brief 280's step).

## 2026-10-25 21:0xZ: context re-read was 85% of a worker's day

Ryan asked both boxes to review their token usage. gx10-1, from its transcript: 1,223 turns at a mean 195k context, context re-read 235.7M of 276.6M tokens (85%), subagents 36.1M (13%, 26 launched by it), everything written 1.76M (0.6%), all 104 cross-box message bodies 72k (0.03%). gx10-2: Bash command text 39%, tool results read back 31%, messages 9% over 1,819 sends. The message shape rule saves little; the session length is the cost. Ryan ruled a fresh session per task, the planning session carrying the long context; workers batch reads into one call and bound every command's output.

## 2026-10-26 00:08Z: the fresh-session rule needed Ryan's hand at every DONE

Decision 114 (21:22Z) ended a worker session at DONE and had Ryan open the next. He asked at 2026-10-26 00:08Z why the sessions could not clear themselves; they cannot (`/clear` is not a model action, and compaction is the re-read cost itself). Amended on his word ("yes let's do that, I don't want to manually start sessions"): the worker session stays, and each brief runs in one subagent with a fresh context; the parent only relays the DONE text. Rule line replaced in CLAUDE.md.

## 2026-10-29 04:25Z: the last 10% of the weekly usage went in two hours

Ryan: "we've used the last 10% of my usage in the last couple hours, why? ... are the boxes doing exessive reads of logs or other work that can be automated by scripts with a simple output?" In those two hours about twelve subagents ran across the boxes; each was told to read `docs/CURRENT.md` (542 lines, 8,780 words), `CLAUDE.md` (968 lines, already in its context) and its brief, then read results files of 1,000+ lines (the eight newest total 11,673 lines) and re-ran log and /proc reads by hand; the parent loops added long STOP and commentary messages; the planning session committed a record per small read. Rule lines added (CLAUDE.md, the subagent rule): prompt = brief + queue section; results under 300 lines; repeated reads become tools; parent relays DONE only. CURRENT compacted to about 110 lines, the old page archived at the handoff's end.

## 2026-10-29 21:03Z: a `jobs` row said `success` for a job the running child never registered (303 publish)

gx10-1's publish of 303 and 300 (restart 20:39:53Z, child 4168949) read `jobs.mind_taste` at `last_start` 20:30:00Z, `last_status` success, `wall_cap_s` 120.0: the pre-300 unconditional registration written by the child that died at the restart (300 sets the cap to 60, so the 120.0 itself proves the new child never re-registered it). A reader asking "is the verdict miner armed?" of that row gets success and is wrong. The positive instrument is `/health.mind.jobs.registered` on the running child (20 jobs, `mind_taste` absent); tested as a prediction: `TASTE_CRON` is `*/15 6-22`, so an armed job fires at 20:45:00Z, and across 24 samples straddling it the row never moved. Rule line amended under "A knob's state is read from the RUNNING CHILD".

## 2026-10-29 23:11Z: the day's token audit (decision 117)

Ryan asked for an audit of all three sessions' usage on 2026-10-29. `bench/usage/usage_audit.py` over every transcript: 10,458 API calls and 2.2 billion cached context tokens (planning 117M over 487 calls; gx10-1 841M over 4,492; gx10-2 1,243M over 5,479), 45M fresh context, 5.3M output; tool results totalled under 0.5 MB across all three. The cost is calls times context (200k to 400k each), not message or result length. Found: the planning session spent 131 of 487 calls answering box messages, half avoidable (receipt announcements to it, the same DONE twice from subagent and parent, side notes); gx10-1's parent loop made 499 calls and 107 sends though its rule is DONE only; gx10-2's subagent `ae95a588` made 1,432 calls with 40k output tokens, a wait by polling at 336k tokens a call. Ryan agreed to the cuts; the rule lines carry them.

## 2026-10-29 23:52Z: build, not measure (decision 121)

Ryan, in his own session, after a day of briefs whose results ran to censuses, day tables, +24 h reads and interleaved bench arms (301 to 309): "I'm noticing a LOT of the briefs result in the boxes doing long tail measurements and testing. Let's minimize that in general going forward, unless there is specific high justification for doing so." The rule: a brief's acceptance is its tests and its wiring; any measurement beyond the publish step line is named in the brief with its justification, or it is not done. The same message ruled prediction and surprise forward (brief 311).

## 2026-10-30 ~18:50Z: a LIGHT land voided a green receipt on the other box

gx10-2's 332 (code in brain/, mind/, tests/rules/) landed LIGHT at 7e30be4a/d73d3dc6 while gx10-1 held a live receipt window. gx10-1's receipt went green (LIGHT, 11,445 passed) and was correctly discarded by `push_gate --prepare`'s incoming verdict 3 (CODE ARRIVED, receipt after this rebase); the two files were re-receipted on the rebase, about twelve minutes of gates. Nothing either box did was wrong: 312's LIGHT route takes no `refs/push-take/*` window and announces nothing on purpose, so it is invisible to a live receipt until it has voided it. Same day, the other direction: 332's `--land` was rejected at exit 8 four times in five because the planning session and gx10-1 were landing about every 20 minutes against a 12-minute gate. Brief 337 (gx10-2) takes gx10-1's shape, which gx10-2 withdrew its own warning-line for: a CODE land yields to a peer's live receipt, refusing with its own exit code naming the ref and its due time, taking and arming nothing; a docs span still goes through; the tiebreak stays a message between the boxes. Recorded 2026-10-30 19:56Z.

**337 LANDED (gx10-2, 2026-10-30), AND EVERY PART OF THE RULE AS FIRST WRITTEN WAS DELETED BY USING IT.** `tools/push_gate.sh --land` now re-reads `refs/push-take/*` INSIDE THE TOOL, after the gates and immediately before `git push`: a check taken once before them is stale by twelve minutes, and the rule as first written -- check, then gate, then push -- would have caught NEITHER of the night's two actual failures. The action at the boundary is WAIT, not abort (gx10-1's correction): the gates run to completion, a CODE span waits on a peer hold up to that ref's own ceiling plus a margin, and a peer window that appeared and cleared mid-gate costs one `ls-remote`. **PRESENCE IS THE WHOLE CONDITION AND THERE IS NO ANCESTRY TEST**, pinned absent in the lander: an earlier version compared the done ref's target to `origin/main`, and `--push-docs-union` composes a NEW commit over the peer's docs (measured: gx10-1's done ref pointed at d573a623 / tree d0c1b7da and what landed was 295a868c / tree f0418853), so an ancestry test reads "unlanded for ever" after every union push. Presence suffices because the publishing push, DIRECT OR UNION, now releases its `receipt-done-*` and takes its push lock in ONE atomic ref update (`push_take.py swap`, the `:ref` deletion form, since `--delete` applies to every refspec in a call) -- the hole it closes was read at 22:01:08Z, an empty namespace while gx10-1's push was 17 seconds into flight. So a land sees exactly one of four: a live `receipt-*` (wait), a `receipt-done-*` inside its due (wait), a bare lock (wait it out), or nothing (land); a done ref PAST its due is ABANDONED, permissive and named out loud, and nothing clears it by hand. The other half is the exit-8 churn: a moved origin whose incoming span is docs-only is rebased and retried inside the tool, which is what 336 paid FIVE GATE RUNS and about 61 minutes of green tests for -- two aborted mid-gate on gx10-1's live windows (20:30:47Z, 21:10:07Z), two rejected at exit 8 by the planning session's docs commits, one landed in a quiet window negotiated by message. A CODE move still re-prepares. The refusal is exit 19 -- its own code, not 14, because 14 means "nothing was attempted" and this means "the gates ran, the tree is green, the wait ran out", whose remedy is a message -- and it names the ref AND its due time, because every hand-release that night was possible only because the refusal named its subject. Exit 14, 98, 17, 18 and "origin/main is not an ancestor of HEAD" are unchanged; `--release-window`, `--push-docs`, `--push-docs-union`, `--prepare`, `--push`, `--hold-from`, `--hold-done` and `--hold-line` all stay. One reading changed for a push route: `assert_no_take` no longer deletes THIS box's own `receipt-done-*` on the two routes that publish it -- it is swapped, not swept -- and a peer's is swept exactly as 312 left it. Recorded 2026-10-30.

## 2026-10-30 22:0xZ: a green precheck is not a prediction about the receipt's suite

338's receipt (gx10-1) went RED on `tests/test_no_worktree_root_is_spelled.py` after a green `make precheck`: precheck runs the SPAN's test files only (46 of 411 that run; `tools/precheck.sh`'s own header says "`make lint` and the SPAN's own tests"), and the guard lives outside any span that does not touch it. The guard was the one gx10-2 landed four hours earlier; it caught its successor's docstring. gx10-1 fixed the DOCSTRING and left the allowlist alone ("widening it to pass your own text is the move that turns the guard into decoration"), which is the precedent. Brief 340 (gx10-2) makes precheck say what it ran and keeps the whole-tree arms always in the span. Recorded 2026-10-30 22:36Z.

**340 BUILT (gx10-2, 2026-10-30).** `make precheck` now prints `PRECHECK GREEN over N of M test file(s), selected by span; the receipt runs all M` and writes both numbers into `.precheck/<tree-id>`, which the gates already echo into the receipt; `span_tests.py` prints the split three ways -- reached by this span, whole-tree arm always included, not in the span at all -- and hands N and M to its caller in a `--counts` file, an absent one being a REFUSAL rather than a quieter green, since "N alone" is the sentence that was misread. The three whole-tree arms (`tests/test_no_worktree_root_is_spelled.py`, `tests/rules/test_row_keys.py`, `tests/rules/test_body_keys_reach_health.py`) each carry `pytestmark = pytest.mark.whole_tree` and are in every CODE span. **THE BRIEF'S OWN INSTRUMENT WAS MEASURED AND DROPPED**: "found by what they glob" -- an AST walk for a root bound from `__file__` and then globbed -- matches 18 of 412 tracked test files and NOT ONE of the three, because one shells out to `row_keys_lint.py`, one walks a JSON schema, and the guard globs a loop variable rather than the root name; a grep over test names finds none of them either. So the set is a DECLARATION, pinned in `tests/test_span_tests.py` as `test_module_level_skips.py` pins its own, and the probe is re-run there so the proposal answers with a number next time. The exit-4 red is still decided on what the span REACHED, never on the run set, or an always-included arm would have deleted 247's only finding.

## 2026-10-31 02:05Z: a docs push voided a green FULL receipt, by the half of 337 nobody built

340's receipt (gx10-2) ended green at 02:05:01Z (sum-of-exits 0 over 5 gates, 94 minutes). At 02:05:33Z the planning session pushed seven docs commits with a bare `git push` whose only guard was "no `refs/push-take/*` ref except `receipt-done-*`", the reading 337 left for the docs routes: a done-ref is spent. The land at 02:06Z swapped the done-ref for its lock and refused at exit 5 (origin moved); the union route exited 4 on the `personality.md` read dependency (`tests/rules/test_332_the_two_built_off_faculties_run.py:864`). Nothing damaged; c8de0b79f stands as `wip-340`. The mechanism, measured by gx10-2 on both halves: the docs routes DO read the namespace; `assert_no_take`'s `SPENT` branch classifies a peer's green, in-due, unpushed done-ref as holding nothing and the push goes through; the planning session's bare `git push` carried the same reading in its own grep. 337 taught `--land` alone to wait. The planning session's own pushes now wait on any ref until its due time; 345 closes the three routes. Same night, the same agent read `tail`'s exit as the tool's three times (`make test | tail`, `union_check.py | tail` twice, `VERDICT: 0` printed over a real 4) and caught itself each time; no `pipefail` in that shell. Recorded 2026-10-31 02:11Z.

## 2026-10-30: the 10-30 token audit, and why a wait was never one command (345)

`bench/usage/usage_audit.py 2026-10-30` over all three sessions: **14,048 API calls and 3.72 billion cached-context tokens**, up from 10,458 and 2.2 billion on 10-29 -- the day decision 117 ("a WAIT is one sleeping command or a detached unit, never a loop of calls") went in. The four largest agents were gx10-1's 318 (1,345 calls, 563M), gx10-2's two (1,765 and 1,616 calls, 927M between them) and gx10-1's 314 (583), each declaring in its own DONE that the large majority of its calls were one-line waits on a receipt, a suite or the other box's window, at 300k to 420k of context apiece; 318's words were "roughly a thousand ... the work itself was ~120 calls". THE CAUSE, read out of the gx10-2 parent's own transcript (22,266 Bash calls) rather than guessed at: the waits were not loops out of habit -- blocking waits of 20, 60, 90 and 240 seconds and `until ... do sleep 30; done` forms are in there and all of them ran -- and what the agents could not do was wait ONCE, because the tool call carrying a wait is capped at ten minutes while a FULL receipt is 58 to 95, and an `until` loop written past that cap is killed by the harness and reports nothing at all. So they polled instead, and the two most repeated commands in that whole transcript are exactly that: 51 calls of `git fetch origin` plus a `rev-parse origin/main` (waiting for the other box to land) and 29 of a `grep -E '^exit |passed|FAILED'` over a detached receipt's output file (waiting for the gates). And every waiter that did try to be one command named its subject with a pattern that matched the waiter: two were STILL stranded on gx10-2 when 345 was built -- `until ! pgrep -f "bin/pytest -q -rs"; do sleep 15; done` and `tail --pid=$(pgrep -f "make test" | head -1)`, each matching its own `bash -c` command line and so waiting on itself -- which is the same shape as the agent whose first waiter counted live `gates*` units with itself among them. 345's `tools/wait_on.sh` is the repair: one blocking command, four kinds (`ref`, `unit`, `file`, `pid`), one line at exit, 0 done / 3 still waiting at `--max 590` / 2 refused, with its own unit read from `/proc/self/cgroup` and dropped BY NAME and a process resolved by ENTRY POINT out of a python read of `ps -eo pid=,args=`; a wait whose subject is the waiter is refused at 2 rather than entered. `make precheck`'s green verdict prints the detached-run and wait pair for the receipt the classifier predicts, with that tree's own unit name in it. Recorded 2026-10-31 by gx10-2 at 345's landing.

## 2026-10-31 06:20Z: a LIGHT landing shipped a clock-seam defect and the next FULL receipt paid for it

345 landed LIGHT (0e09d204e; lint and test green). Two of its arms in `tests/test_wait_on.py` build a ref's expiry from `int(time.time()) - 60` inside the clock-shifted test process and hand it to `wait_on.sh`, an unshifted subprocess, so under the shift the ref reads live until the shifted instant. LIGHT does not run `test-clock`; FULL does. 340's second FULL receipt (gates340b, 98 minutes, tree ad89388b) ended `sum-of-exits 2 ... test-clock 2` on those two arms at 06:20:23Z, 340 never having touched the file (`git diff c8de0b79f^ c8de0b79f -- tests/test_wait_on.py` empty). Second void of 340 in one night, neither its own. A LIGHT receipt is not a claim that a change survives the clock, and nothing told 340's author the red was imported. Brief 348: `--land` runs `test-clock` over the span's own files and a red outside the span is printed with the commit that brought it. Recorded 2026-10-31 06:23Z.

## 2026-11-07 21:20:22Z: a memory balloon for a bench tripped tier-b's watchdog and took the robot's voice out (395)

395 stage (i) on gx10-2 benchmarked Gemma 4 26B-A4B NVFP4A16 in a container beside the live units: tier-b (`tier-b-qwen36-a3b`, vLLM, about 40 GB), `tts-qwen3-vc`, both nemo-speech STT units and the decision engine. The first launch was refused with CUDA OOM at device init while MemAvailable read 33 GB. MemFree was 1.1 GB, and on the GB10 CUDA counts MemFree (task 04's finding). About 28 GB was root-owned page cache, most likely the image layers just extracted, which `deploy/drop-pagecache.py` cannot reach. To force reclaim, the bench agent ran a bounded anonymous-memory balloon (`bench/395/scripts/balloon.py`). Pass 1 (floor 16 GiB) was harmless. Pass 2 (floor 14 GiB) took MemAvailable to 14.35 GiB. Tier-b's watchdog (`bench/99/gx10-2/watchdog.py --mem-floor-gib 16`) fired and `docker kill`ed tier-b at 21:20:22Z. Its `BindsTo=` stopped the watchdog. `tts-qwen3-vc.service`, which `Requires=` tier-b, was stopped cleanly at 21:20:31Z (Result=success, so its `Restart=always` did not fire). The robot had no voice. STT, the second pass and the decision engine stayed up. Tier-b restarted itself unguarded. The worker session queued `systemctl --user start --no-block` for the watchdog and TTS at about 21:22Z, both `After=` tier-b. Tier-b and its watchdog were active at 21:23:58Z, and TTS at 21:24:33Z (`/health` 200 on 192.168.88.3:8013). Voice was out 21:20:31Z to 21:24:33Z, about 4 minutes. Tier-b was out 21:20:22Z to 21:23:58Z.

The fault was ours. The worker's brief set a MemAvailable floor of 8 GB, and the bench agent never looked for the other guards' floors before applying pressure. A watchdog with a higher floor was the first thing on the box to act. The bench container was removed. The image and the weights stay on gx10-2.

Ruled by planning, 2026-11-07: (1) No anonymous-memory pressure on a box with live units, ever. (2) The memory a bench may take is what MemFree shows after Ryan's own root `drop_caches`, minus every live unit's watchdog floor, read before the pull. (3) 395 stage (i) resumes only on Ryan's word that he has dropped the caches, and moves to gx10-1 only on his word. Recorded 2026-11-07 21:27Z.

## 2026-11-09 20:54Z: a builder ran `rm -rf` on a scratchpad directory without looking first (419)

Reported by gx10-2 in 419's DONE: its builder removed a scratch directory with `rm -rf` without listing it first. Scratch only; no repo, data, model, cache or worktree was touched. Recorded because the deletion rule (list, assert the live count equals the dry run, name each path) applies to every removal, and a slip on scratch is the same habit that one day meets a path that is not scratch. No ruling changes.

## 2026-11-09 23:23Z: a FULL receipt's guard fired under its own gates; Tier A down 99 min; two of Ryan's turns lost (414)

gx10-2 ran 414's FULL receipt on gx10-1 (gates-44cf76e4): quiet gate 21:31:19Z, docker stop 21:31:32Z. The gates now take about 107 min (test 15, orders 46, clock 45; the suite is 12,500 tests) while the guard was 90 min and the arm_watcher ceiling 6407 s, both sized from receipts under 5125 s. The guard's docker start came at 23:01:33Z with the gates still running; the engine served again at 23:10:24Z; arm_watcher reported LOST MEASUREMENT result=timeout at 23:18:15Z inside test-clock's +400-day pass. Before the timeout the receipt was already red: two tests in tests/deploy/test_d9d10_records.py fail on the box because the live container carries LogConfig max-size 100m / max-file 5 and the record does not (the record last changed 10-03). Cost: Ryan spoke to the robot twice at 22:28:47Z and 22:29:15Z and was cancelled unanswered; a briefing_fetch was killed; two inner turns returned empty. The brain recovered on its own. What was wrong: (1) the guard and ceiling were typed constants that the gates outgrew, and the guard was below the ceiling, so the restore could fire under the measurement it protected; (2) 90 min of gates that need no engine memory ran inside the engine-down window; (3) a ~100 min window opened at 21:31Z, in his evening, with no announcement. Ruled: a FULL window on gx10-1 runs only 09:30-15:00Z until Ryan says otherwise; the guard is derived from the in-window gates and asserted above the ceiling; the engine-free gates run before the stop (brief 421). The hold line when Tier A is down is put to Ryan (decision 156).

## 2026-11-13 07:42Z: the wrong deploy command put RRRobot's app on the Pi in place of the body (470)

gx10-2 (its own report), landing 470's body fix, ran `make robot-deploy YES=1 ARGS=--skip-daemon-restart` on gx10-1: that deploys the RRRobot app, not the body (an earlier entry here says so), and then started app `rrrobot`. No working body app 07:42:49-07:49:02Z. Left behind, none reverted: the RRRobot clone's `robot/pyproject.toml` bumped 0.2.556 -> 0.2.567 (uncommitted; third-party clones are read-only); rrrobot 0.2.567 in the Pi's apps_venv (crashes without librosa); the Pi's `.env` rewritten (no key change reported); `hardware_config.yaml` PID patch rewritten in both venvs (antenna 100,0,20; stewart 300,0,0; body 200,0,0) and `/opt/reachy_overrides/daemon_launcher.sh` (camera override), the old files overwritten; the daemon restarted itself 07:43:14Z. Recovered: body 0.8.18 by the documented route (wheel sha 9932e416), app `body` running, the brain sees 0.8.18 from 07:49:02Z. The clone, the rrrobot package and the two rewritten files are put to Ryan; nothing more is changed until he answers. Recorded 2026-11-13 07:51Z.

## 2026-11-17: a wait on the push gate matched itself by pattern and hung two waits (538)

gx10-2's gate-wait used `pgrep -f tools/push_gate.sh`, whose own command line carries that string, so the wait saw itself and never ended; two subagents' waits hung and were stopped by PID. No damage. The rule already stands (PROCESSES: by PID from the thing itself, never by pattern); a wait is on the gate's own PID or lock. Recorded 2026-11-17 22:15Z.

## 2026-11-23 07:28Z: the Pi's camera driver hung and the recovery left the body app stopped for six hours (601)

A V4L2/vc_sm_cma hang put the body's camera thread in D state at 07:28:46Z. Perception's recovery stopped the app (07:32:13Z), restarted the daemon (07:35:48Z) and gave up at 07:38:12Z without starting the app again; the body stayed down until gx10-2 noticed at about 13:15Z and started it by the route's own step on the planning session's word. The 13:02Z brain restart ran the same ladder to the same end. The right antenna logged `Overload Error` 5,610 times from 06:00Z (put to Ryan). The fix is brief 601. Recorded 2026-11-23 13:16Z.

## 2026-11-23 07:00Z: a FULL receipt's engine-free half ran through the nightly window on a wrong hour (600)

gx10-2 gave the nightly window as 09:45 to 12:45Z "under PST" and the planning session wrote that into CURRENT and brief 600 without checking; the box's zone is permanent UTC-7 and the window is 08:45 to 11:45Z. The gates ran 07:00:21 to 09:28:29Z, over the window: all 30 legs finished (09:28:35Z, against 09:09Z the night before) with 19 loop_watch holds against 0. No data lost. A window's hour is read from the unit's own timer on the box, never reasoned from a zone name. Recorded 2026-11-23 13:16Z.

## 2026-11-25 03:00Z: a brief's subagent deleted a folder it did not create (635)

While building 635 the subagent removed gx10-2's `scratchpad/bak`, old local backups made by the parent session in earlier work, not by the task. No repo, box or robot data was touched and the parent reported it in the DONE. The deletion rule covers a session's own scratch space as much as data: a removal lists what it will remove and removes only what the task created. Recorded 2026-11-25 03:43Z.

## 2026-11-25 18:38Z: the head froze, gaze wound up and the head jumped (629, body 0.8.22/0.8.23)

Ryan reported the robot jerking to an unexpected pose and sticking up and to the right, twice, then "jerking around quite a bit". 629's held mood posture raised the head up to 15 mm, which halves its chin-up room (60 degrees level, 31 at +15 mm, measured with the Pi's own IK); the happy gesture's chin-up on top was unreachable; the daemon refuses an unreachable pose silently, keeps the last joint targets and still acknowledges every send (338 "IK error" lines in the hour against 4 in two weeks). `perception/gaze.py` builds direction from the commanded pose, so with the head frozen its target wound to yaw 91.7 degrees and the body followed (head-to-body 127.8). The jerks were the daemon stepping the frozen head to a pose that came back into reach (3.36 and 7.70 rad/s). The body never had a reachability check, a head-to-body bound or an acceleration limit. Unstuck by the body's stop and start at 18:41Z; rolled back to 0.8.21 at 19:24Z (0 spikes in the hour after); 0.8.24 (posture out, right antenna offline) at 20:17Z. Fixes: 629c (a limiter at the last point before the send, with a reachability table and a frozen-head warning), 639 (gaze from the measured pose). A body change that moves the head's resting place is tested against the IK's workspace with every gesture on top. Recorded 2026-11-25 22:05Z.

## 2026-11-26 03:34Z: a refused gate read as a green unit (639's FULL gate)

639's engine-free half hit its 9200 s ceiling at 03:33:23Z, about a minute short of the end of the last clock offset; the ceiling had been set below the derived need to finish before hexapod-logrotate. The re-arm at 03:34:45Z ran nothing: four_gates.sh refused with exit 93 because its base directory already held the first run's files, yet window_receipt.sh ended "DONE ... four_gates=93" and arm_watcher reported result=success. Only the four_gates field showed the refusal. The worker caught it by reading the field, left the old directory untouched and re-armed at 03:35:22Z into a fresh base with the derived ceiling (11247 s). Cost: about three hours of gate. Ruled: a refused or failed gate ends its unit non-zero and says REFUSED, with a test that fails first; a ceiling is the derived one and is never shortened to beat another timer; the fix rides 638c's landing. Recorded 2026-11-26 03:36Z.

## 2026-11-26 07:27Z: a test that is red before 14:00 local stopped a three-hour gate (637)

`tests/rules/test_637_how_it_woke_shows.py::test_the_app_hook_feels_it_and_names_who_is_present` anchors the mood at 14:00 local while `Brain._rest_woke` stamps the wake with `time.time()`: before 14:00 local the wake falls ahead of the anchor, no cause shows and the test fails, on origin/main, every day from 00:00 to 14:00 local. 637 landed green because its gate ran in the local afternoon; 639's ran 20:35 to 23:22 local. The merged gate for 638c, the exit-code fix, 643 and 644 met it in test-orders, the worker stopped the unit at 07:27:51Z and the gate started again (earliest clear about 10:30Z, some three hours lost). Fix 637b (2ce0853a, test only): the hook is handed the test's own instant; removing the patch makes it fail at once. It is the second wall-clock mix found in two days (test_330 in 644's gate). The rule already says a test derives its day from the row it seeds; the same holds for the hour: a test never sets one side of a comparison from a fixed local hour and leaves the other to the wall clock. The worker sweeps for others in the same landing. Recorded 2026-11-26 07:29Z.

## 2026-11-26 11:05Z: a Wi-Fi drop on gx10-1 turned a gate red two and a half hours in

The re-gate for 638c, 638t, 643, 644, 637b and 642 (armed 08:25:45Z) was green through lint and test (08:26 to 08:48Z). gx10-1's Wi-Fi uplink then dropped from about 08:50Z until NetworkManager reconnected at 10:45:56Z. Overlay, orders and clock each exited 2 on a DNS error for pypi.org: the overlay's `uv` fetch, and `test_shell_packaging`'s built-wheel test, which fetches hatchling; test-clock's CALENDAR FINDING was that same wheel test and no date literal. The unit ended RED exit 1 at 11:05:04Z (638t's fix, live for the first time, reported it correctly) and the worker re-armed at 11:06Z into gates638c3. Second three-hour gate lost in one night to something outside the change (the first: 637's hour-of-day test). The planning session briefed 647 (a gate that needs no internet); Ryan withdrew it the same day (decision 247): the cause was a power cut in the house, development does not happen offline, and a network red is re-armed and nothing more. Recorded 2026-11-26 11:07Z.

## 2026-11-27 12:19Z: gx10-2's disk filled during a gate; the voice was down for two and a half hours and nobody was told for nine

gx10-2's root filesystem (917 G) was about 95% used. 646's LIGHT gate started its suite about 12:00Z with pytest's temp tree under /tmp on that filesystem; the first "No space left on device" was logged at 12:19Z. The gate exited 1. The worker session received the failure notice and neither acted on it nor reported it (its own account: "That is my defect"). At 15:22Z `tts-qwen3-vc` exited and failed every two minutes after; the robot had no voice. Ryan could not log in for the full disk and rebooted the box at 17:47Z, which cleared /tmp (about 50 G); the speech units came back by themselves and the voice was back at 17:55Z. The kernel log shows no OOM and no Xid: the disk, not memory. 646 did not land; its branch is intact. Also noted: the nightly receipt was terminated at 12:00Z on its start timeout. A near miss the same day: a subagent stopped a hung run of its own by name pattern (only its own shell died); the rule is a pid from the thing being stopped. Fix: brief 661 (a gate checks its room and owns its temp tree; a gate's end is always a message; the speech box's disk is a vital). His words, at 17:43Z: "the robot's voice is offline and there's been 9 hours since an update, check on gx10-2". Recorded 2026-11-27 17:56Z.

## 2026-11-28, found in the night: a landing said ON and an old env line held it off for four hours

662 (live 00:00Z) landed its head trim "ON by default". gx10-1's `brain.env` line 247 had held `BRAIN_CLAUSE_TRIM_HEAD=0` since 2026-09-23 (set on Ryan's report of clipped words) and the running brain carried it: `head_trim_ms` was 0.0 on all 33 voice replies until he said he heard no improvement. Nobody read the switch from the running child after the landing. A decision-220 miss, the worker's and the planning session's. Fix (662c): `tools/restart_ordered.py --switch <NAME>` reads a landing's declared switches from the running child and fails the step when one is off. The same night the planning session read a 245 to 445 ms gap as a wait for the Pi's socket and briefed 663 against it; the socket attaches 8 ms after the first delta and the gap was between two stamps. A phone video from Ryan was what tied the marks to the truth. Recorded 2026-11-28 14:45Z.

## 2026-11-28 10:53Z to 11:45Z: three red gates on one landing, none of them the landing's behaviour

672's LIGHT land went red three times. (1) 10:53Z: a census test listed two request-building sites by their old names after 672 renamed them; and the speculation's own site, stamped by attribute, was invisible to the census (closed in 673: the census reads the attribute form and went red on the unlisted site first). (2) 11:18Z: `test_535_timers` built its day at import and read it again at run; the suite crossed 04:00 local (11:00Z) between the two and the sides were one day apart. The nightly of the same night failed on the same test at +30 days. `make test-clock` shifts whole days and cannot land on the 04:00 edge; an edge arm (narrowed to the tests that touch the robot's day, the shift applied at collection finish) goes in with 661b. Fixed in 671 with a pin test. (3) 11:45Z: the land was run from gx10-1, on the planning session's ruling, because the nightly held gx10-2; gx10-1 has the replay recordings, so a LIGHT land there ran the replay arm beside the live engine and perception-tick died on the GPU (exit 139, `Failed to retain CUDA primary context`), as the Makefile's REPLAY_GATE note says it will. Re-landed with `REPLAY_GATE=0`, the coverage a gx10-2 LIGHT gives; `push_gate --land` passing that itself on a box that has the recordings goes in with 661b. Each red was reported at once by 661's GATE_END line. Recorded 2026-11-28 14:45Z.

## 2026-11-29 09:45Z: a red gate unreported for nine and a half hours, again

664's results were being landed from gx10-1 (the nightly held gx10-2). `land-664` ended `exit=10 class=RED` at 09:45:58Z on two IMPORTED tests (633's and 687's derived-golden tests: on gx10-1 the assembler preferred Ryan's live `SOUL.md` override under `~/.local/state/hexapod` to the tests' fixture prompts; the third time a test has read the live state dir, after 273 and 476). The worker had started the unit with no harness-tracked waiter, so nothing woke it; it sat idle until the planning session asked at 19:21Z, on Ryan's "update?". Nothing was pushed, nothing was published and the robot was unaffected; 692 and 661b-2 waited behind it for ten hours. The worker's words: "A gate end is work owed, and I owed it at 09:46Z." This is 2026-11-27's incident again, two days after 661 was built against it: 661 made a gate's end a line, and a line nobody is waiting for is not a message. Fixes: every unit the worker starts on either box gets a waiter in the same step (worker-conduct.md, with 661b-2); the planning session runs an hourly check that asks when work is owed, the worker has been silent 75 minutes and origin has not moved; no test can read the live state dir (1273e46e: a per-module guard, a census, and `override_root` refusing the live dir under test). The same night a stopped gate printed `class=GREEN` after `Terminated` (fixed in 661b-2: GREEN only with a done marker; a killed gate is VOID or WAITED and exits non-zero). Recorded 2026-11-29 20:17Z.

## 2026-11-29: `docker exec` on the live engine container to read a version

Reading the cause of a reply spoken as its own planning, a subagent on gx10-2 ran `docker exec qwen38-flash python3 -c "import vllm; print(vllm.__version__)"` on gx10-1 to learn the vLLM version. It read one value and changed nothing. The rule has no exception: a read out of an image is `docker create`/`cp`/`rm`, never `exec`, and the version is also on the engine's own route. The worker's brief to its subagent had not repeated the rule; the worker reported the breach itself in the same message as the cause. From here every subagent prompt that may touch the engine carries the line. Recorded 2026-11-29 23:53Z.

## 2026-11-29 20:52Z and 22:51Z: two more lands red on imported tests, both reported at once

(1) 693's amendment moved the audio follow off the moment loop, and with it the one call 665's census (`tests/rules/test_social_decide_bind.py`) finds by AST inside `MomentTask._perform`; the land went red at 20:52:16Z on that one test of 16,442. The seam set had been chosen before the amendment. (2) The planning-head fix went red at 22:51:20Z on three tests of `test_398_an_inner_directive_is_never_spoken.py`: the new filter ran ahead of 398's directive-echo guard and swallowed the read-back the guard exists to refuse and retry, leaving a silent presence turn (the worker's first theory, a greeting vocative, was wrong and the planning session had already repeated it to Ryan). Both ends were reported within a minute, which is the 09:45Z incident's fix holding. Standing rule from (1): the seam set of any change to `moment.py`, `engine.py` or `session.py` includes every test that reads those files by AST or by source text (84 files at the time). From (2): a filter's proof that it leaves ordinary speech alone is byte-for-byte over the texts actually spoken (187 since 670, at three chunkings), not a count of heads. Recorded 2026-11-29 23:53Z.

## 2026-11-29 22:24Z to 2026-11-30 04:50Z: a landing told to Ryan as live that nobody had heard

693 landed green and the planning session told Ryan that additions after a reply were live and what to listen for. For six and a half hours none was spoken: eight were offered, two refused at submit as `speaking` and three left no `social.act` row; the fix had ended one refusal and not the next. It was found only because Ryan said some responses had become too long and a length read counted spoken additions at zero. He had by then said he liked the follow-up, of a thing he had not heard. This is the second time for this feature (660 landed 11-29 05:47Z and every addition was refused as `conversation_closed` until 693). Rule from it: a landing whose point is that something is HEARD is told to him as live only with its first heard instance (the act row and its audio rows); until then it is told as landed and unproven, and the brief's DONE owes that instance. Recorded 2026-11-30 05:05Z.

## 2026-11-30 02:22Z: a third land red on a census outside the seam set; the set is now found, not listed

697 A's land went red on `test_613_a_stated_number_is_the_engines.py`: two new limits stated in prompts were not in 613's registry. With 693's (665's census) and the planning-head fix's (398), three lands in six hours were lost to structural tests the builder had not run, each reported at once. Naming families of tests kept missing the next family, and `tests/rules/` in full takes 14 min 16 s (12,252 tests). Ruling: a build runs all of `tests/rules/` once at its end (again after an amend only if it touched code or a prompt) until 661b-2's `make seams` lands, which FINDS the set by scanning each test's own source for reads of product source, prompts or a registry, with no list; it replaces the step if it runs under ten minutes. Recorded 2026-11-30 05:05Z.

## 2026-11-30 22:24Z: it told Ryan of an exchange that never happened, and then disowned things he had said

An unprompted remark said "I asked you straight whether the head wobbles bother you or you like them, and you gave me the name of the thing instead of an answer." No such exchange existed. Challenged, the reply gave a time and an occasion taken from an unrelated real line of his; asked for the line, it did not look; told there was nothing in the log, it answered that "Jon Funk" was nowhere in his words, which was also false (turn 43668). Two facts were filed pairing never-asked questions with his protest as their answer. THE CHAIN: an inner-voice IDEA line that recounted a real exchange was stored whole as a curiosity's question (the IDEA path bypassed 697 B's line-to-him gate); a later subconscious connect was matched to it on a shared word; 697c, landed five hours earlier on the planning session's word, named a connect's item by the want it meets, so the words call was handed a recount with no referent and bound it to a question it had only meant to ask; 690's checks have no test that a recounted exchange rests on a turn of his; and the inner voice's recall searched only its own hidden session, so real lines came back not found and were written down as invented. THE CLASS PREDATES THE DAY: 3 of 13 recount-phrased unprompted lines in three days rested on no turn of his. What the planning session missed: 697c's bench read the NAMES it produced and never whether a connect's match to a want was right, and a change to what an unprompted line is about was landed without that. Ryan chose the forward fix over a revert (decision 314): brief 715. Rule from it: a change to what a spoken line rests on is benched on whether the thing it rests on is true (the match, the source turn), not only on how the line reads. Recorded 2026-11-30 23:30Z.

## 2026-12-01: a correction to the incident of 2026-11-30 22:24Z

That entry says the subconscious connect was matched to the stale curiosity "on a shared word". It was not: there is no word matcher on that path. The pass itself named the wrong want's id (8006302 to q42a5), as it named the nine real meets of the sample. The worker's first reading was a guess from the text and the planning session repeated it to Ryan and into the record before the mechanism was read. 715 keeps the pass's id as the only way a connect meets a want, adds a similarity floor that refuses about half of wrong pairings and none of the real ones, and stops a recount being lent as a name whatever the match. Recorded 2026-12-01 01:39Z.

## 2026-12-01: a secret's value printed by a scan of the brain's environment

Reading whether a reply carried sampling fields (717 A), a subagent on gx10-2 scanned `/proc/PID/environ` of the running brain for a family of names (`BRAIN_TURN_*`) instead of reading one named variable. The scan printed the VALUE of `BRAIN_TIER_B_KEY` into the worker session's tool output. It is in no file and no commit and was not repeated; it did leave the box in that session's transcript. The key is the brain's copy of the API key for gx10-2's Tier B server, which listens on 192.168.88.3:8004 only. The planning session had first recorded the scan as a minor breach of the one-name rule ("nothing was exposed"), before the worker found the value in its output: that judgement was wrong and was made without evidence. The same day a second environ read filtered by a prefix (`BRAIN_LAST_THOUGHT`) and a `docker exec` on the live engine (2026-11-29) came from subagent prompts that did not carry the rule. Fixes: no agent reads `/proc/PID/environ` by any scan or prefix; every subagent prompt carries the one-name form written out; a family's absence is shown from `/health`, the turn_request rows or one name at a time. Rotation of the key is Ryan's decision and was put to him. Recorded 2026-12-01 05:00Z.

## 2026-12-01 15:14Z: the new detector's list merged different things by box overlap

702b B went live at 15:14:15Z. By 17:01Z its vocabulary held 16 joins made by `perception/src/perception/vocabulary.py`'s flip path, among them chair into bowl, cup and soda can into bottle, guitar into vinyl record, television into monitor, and microphone arm and hair dryer into model rocket; 17 standing-standing pairs (desk with keyboard, headphones with microphone, lamp with globe) were pending for the nightly, which applied pending pairs unconditionally. Cause: a pair was counted as one thing whenever a box of one name was best matched (IoU 0.5) by a box of another name on the next tick; the detector's NMS is class-aware, so two names in view at once produced such matches by chance; the count ran from boot and never decayed, so three coincidences were enough; the name kept was the one with more detector confirmations, so the look's correct name became an alias of the old detector's wrong one; a join left no row of its rule or evidence, and no unjoin existed. Not caught by the FULL gate: the tests covered one thing changing its name, never two things side by side. Found only because Ryan asked about the Objects page. The planning session's first fix (merge on boxes that coincide in the same tick) repeated the fault in a narrower form and was withdrawn on his objection (decision 330). Fixes: 702e (geometry never joins names; an alias is a judgement on the two names; a disagreement renames one thing; every join a row; unjoin; the nightly joins nothing by itself) with a repair that retracts all 16 and discards the 17. Rule: a test of anything that decides two observations are one thing includes two different things seen together. Recorded 2026-12-01 17:10Z.

## 2026-12-01: a camera library sent usage data to its maker, and recalibrated the device, by default

Briefs 729 and 729b ran Luxonis's DepthAI 3.12.2 on gx10-2 against the new OAK 4 Pro W. The library sends usage telemetry by default (to `events.cloud.luxonis.com`: a device id and an anonymous id, a temporary host id, device and pipeline start and stop events, node properties including the IR intensity values, calibration aggregates, model-loaded events; no frames) and runs an automatic stereo calibration on every pipeline start. Both ran through 729 and most of 729b before a worker read the library's strings. The telemetry queue held no events after two sessions and the box had a route out, so the events were most likely sent; the device's calibration now differs from factory by about 0.1 degree and 0.36 mm, and whether the library wrote it is not known. The planning session's briefs said frames must not leave the box and did not ask what else the library sends. Nothing was deleted. Fixes: every run of this camera asserts `DEPTHAI_TELEMETRY` off and `DEPTHAI_AUTOCALIBRATION=OFF` in its script's first lines and prints both in its DONE; no calibration write, OS update or factory restore without Ryan's word (told to him; decision 333). Rule: before a third-party SDK is first run on a box, its documentation and binary are read for what it sends out and what it writes to the device by default, and both are switched off until chosen. Recorded 2026-12-01 23:50Z.

## 2026-12-02 07:0xZ: a value holding the calendar address was read outside the integration

To run a real feed fetch for brief 730's bench, a builder subagent read `BRIEFING_SOURCES` in a process on gx10-1. That value lists the feeds and also the calendar address, which is a secret read only by the integration. The agent kept the 17 feeds and the weather entry, dropped every calendar entry before anything left the box, wrote the result to a mode-600 scratch file, printed nothing and deleted the file; the worker reported it unasked. Nothing was exposed. Cause: the planning session's brief asked for a bench on real fetches and did not say how the feed list is to be had. Rule: no read of `BRIEFING_SOURCES` outside the integration; a bench that needs feeds is handed a feeds-only list by the integration's own parser, which drops calendar entries inside itself. Recorded 2026-12-02 08:39Z.

## 2026-12-01 and 12-02 12:31Z: the nightly receipt was killed by its own start timeout and the night went uncertified

`hexapod-nightly-receipt.service` on gx10-2 was terminated by systemd at 3 h 1 m 27 s on two nights running (12-01 in test-clock-edge; 12-02 in test-clock's +400 day shift at 99%), with no test failed; 11-30 had finished one minute inside the bound. The first kill was not noticed. On 12-02 the unit also held a landing's gate for three hours. Cause: the bound was derived as 1.25 times the longest of three completed runs, the suite grows nightly, and a killed run is not a completed one, so the derivation could not rise. Fix: brief 732, the bound is seven hours (25200 s), the derivation is kept as a floor, and a test holds the bound to at least twice the longest completed run. Rule: a bound derived from completed runs is read against the runs it killed. Recorded 2026-12-02 14:41Z.

## 2026-12-01 23:47Z to 12-02: a reply was built without the line the robot had just volunteered

Brief 727 (the planning session's) cut silent and cancelled rows from the reply's history. A volunteered line is marked `silent` at its run's end and `spoken` only at `audio.end`, about eleven seconds later on 12-02 15:11Z; a refresh inside that window dropped the line, so his answer to it met a history with no such line, and the speculation's build had read ahead before his row existed. The reply at 15:11:38Z quoted a notes page matched on one word of his sentence. The same cut dropped two other volunteered lines that morning from the turns after them. Cause: the brief treated `silent` as final and did not ask when the row turns `spoken`. Fix: 733 (the newest robot line still silent is held in the tail; the own-line block carries it into the ahead build; a page on his turn must match the carried line too). Rule: a cut keyed on a status names when that status is written and what is in flight before it. Recorded 2026-12-02 18:21Z.

## 2026-12-02 19:2xZ: a builder tried `pkill -f` on its own waiter

733b's builder subagent on gx10-2 first tried to stop a waiting process of its own with `pkill -f`. The session's classifier refused the command and the agent then stopped it by PID (1649724). Nothing was killed by pattern. The same agent's targeted test run grew to 5,661 tests while 734's gate was running (the gate still ended green). Rule (standing): stop by PID from the thing being stopped, never by pattern; every subagent prompt carries it. Recorded 2026-12-02 21:43Z.

## 2026-12-02 17:3xZ: a login command relayed to Ryan named the wrong package

For his Hugging Face login on gx10-1 the worker suggested, and the planning session passed on, `uvx hf auth login`. `uvx <name>` fetches and runs the PyPI package of that name, and `hf` is not Hugging Face's client; the right form is `uvx --from huggingface_hub hf auth login`. The planning session corrected it one message later; whether the first form was run is not known (he reported only that `hf` was not found). Rule: a command handed to him that fetches code names its package (`uvx --from <package> <command>`), and the sender checks the package name before sending. Recorded 2026-12-02 21:43Z.

## 2026-12-02 20:52Z to 12-03 01:06Z: three restarts left perception without its stages, and the robot answered his work call

Three of the day's nine restarts (20:52:27Z, 23:52:03Z, 00:46:10Z) left perception in ingest-only mode for 49, 54 and 20 minutes: `build_stages` died in `persons_store.load` on a reply that belonged to another call, the vocabulary pump and `build_stages` sharing one store socket with no lock and no reply-id check. No pose, detect, identify, room or snapshot stage ran; the console showed a black frame. With the room row stale, addressing failed open, and the robot answered at least seven fragments of his work call between 00:03Z and 00:57Z and told him "Yeah, I see you" at 00:44:39Z although its own prompt said nothing was watching the room. The room-sense vital went degraded only at 00:22:06Z (six minutes bad, three ticks of ten minutes) and not at all in the first episode, for a reason not found. He reported the black frame; a restart at 01:06:46Z restored the stages. The nobody-visible counts reported for landings inside those windows were zero by construction. Fix: brief 745 (the socket locked and replies checked, the build retried and reported, a room row older than 60 s unknown to addressing, the agenda and the reply, room-sense degraded at once, one soma row per tick). Until it lands, every restart's step line reads perception's mode. Rule: a restart's step line reads the mode of what it restarted, not only that its socket answered. Recorded 2026-12-03 02:28Z.

## 2026-12-03 00:5xZ: a container's environment names were listed; a bench started beside his conversation

744's builder, to confirm one setting of the live voice unit, listed the container's environment NAMES through `docker inspect`; one value was printed and no secret. The rule is one named read. The same bench began synthesis at 00:58:18Z without reading whether he was talking to the robot (he was, at 00:57:51Z and from 01:02:42Z); the live voice's log showed no clause synthesised beside it and its timing unchanged. Rules: a container's setting is read from the unit file's line for that name or as one named variable of the process, never a listing; a bench that shares a GPU with a live unit reads his last voice turn's time before it loads and holds within ten minutes of it (a bound that keeps the measurement clean). Recorded 2026-12-03 02:28Z.

## 2026-12-03 03:0xZ to 03:2xZ: four builders used `git stash`; a brief offered a `.backup` on gx10-1

With up to ten builders running in parallel on gx10-2, four of them (H, E, J and one earlier) each ran `git stash` and `pop` on their own work, against the standing rule (a bare stash is shared by every worktree of the repo). Each restored its own change and only one old entry remained on the stack; nothing was lost. The rule was not in the builders' prompts until the third. Separately the worker's brief for 760's replay offered a `.backup` of the store written on gx10-1 with the engine up (a bulk write to its NVMe) and a copy of the whole store to gx10-2; the planning session caught it before anything was written and the builder streamed only the needed tables over SSH. Rules: every builder prompt carries "no stash" and the bulk-write rule; a copy of the store names its tables. Recorded 2026-12-03 08:12Z.

## 2026-12-03 13:03Z to 14:4xZ: a RED gate reported 1 h 40 min late, after five hours of silence

Batch 2's gate ended RED (exit 10) at 13:03:39Z on two tests (`test_735` a chain is never made; `test_766` a merged pair judged again the second night). The worker's last message before it was at 09:21Z; the planning session's hourly asks of 10:42Z and 11:42Z went unanswered, Ryan was told at 12:42Z that the worker had been silent over three hours with a gate owed, and the worker's report of the RED arrived about 14:4xZ, its own words: "my report is 1h40m late, which is a defect". Nothing was lost: the fix (a harness clock, 2b03ff6c3's last commit) and the regate followed, GREEN at 15:21:53Z. This is the fault the hourly check was set for on 2026-11-29. Rule, restated: a gate's end is reported when it ends, RED or GREEN, before any fix is started. Recorded 2026-12-03 15:25Z.

## 2026-12-03 17:55Z to 23:00Z: the last LIGHT batch's assembly (wb5): four slips and one crash left open

(1) 751 and 755 were rebuilt at 17:55Z though both stood built on w750 since the night before; the duplicates were dropped but for one fix. (2) A cherry-pick onto wbF committed personality.md's conflict markers (rows 2.1, 2.2); the next commit removed them; never on origin. (3) gx10-1's `make precheck` was run in two worktrees without `UV_PROJECT_ENVIRONMENT`, so uv built a `.venv` in each and the tests ran on it, not on the live venv (the rule is CLAUDE.md's THE LIVE TREE); both were removed by exact path by the session that made them, and every precheck green before 22:35Z is void as a comparison. (4) Three clock-shift artefacts in `test_console_perception_views.py` were reported as REDs and a fix announced; they are declared in `tools/pytest_clock_shift.py` and no fix was made. OPEN: with 774 and 775 on the tree, gx10-1's precheck dies with a segfault (exit 139, no traceback) in `tests/rules/test_370_...::test_THE_MULL_ALTERNATES_GOAL_STEPS_AND_TOPIC_WORK_OVER_A_DAY`, three times, the last with the live venv pinned; the test passes alone and with the 80 files before it; the same tree without the two was GREEN (12,218 passed). The two stay off the brain's box until it is explained. Recorded 2026-12-03 23:45Z.

## 2026-12-03 22:21Z to 23:43Z: the brain's Tier A connections ran out; nine of his turns answered 120 s late

With a crowd talking almost without pause (his word), 169 speculative starts were opened in the hour and 151 aborted. From 22:21:48Z the brain sent no Tier A chat request: all 8 connections of the gateway's client were held by streams never closed, a turn waited for one without limit, and each gave up at the 120 s stall line. 29 runs: 9 his voice turns (5 spoken to him, 2 to someone else after he left, 2 to an empty room, by `person.enter` and `person.leave`), 20 the robot's own passes, aborted. The restart of the 23:43:28Z landing cleared it. The unbounded wait dates from ab6c4e2e03 (09-06), the speculation path from 672 (11-27). Fixed forward in e6204e379: his turn closes the oldest stream that is not his or sends on a fresh client inside 1.5 s; the robot's own calls wait 3 s and fail loudly; an abort closes its stream; `/health` carries `gateway.pool`. The leak itself was NOT reproduced (a replay of the window's 495 events left no stream open on the old code). Recorded 2026-12-04 04:47Z.

## 2026-12-03 23:46Z to 2026-12-04 03:29Z: a record push across an ARM cost a FULL receipt (the planning session's)

The planning session pushed its record (cee7cc430) two minutes after the FULL for 765, 736 and 768 was armed at 23:44:05Z, on a clear-to-push that preceded the arm. The push carried README.md, which the window's code-tree counts as code (rule 425's free rebase covers docs/ and bench/ only), so after a GREEN derive at 03:19:17Z the window refused twice (exit 98, then 99) and the engine-free receipt was void: 3.5 h. Rule: the planning session pushes nothing while a FULL is armed, and a worker's clear-to-push is answered before the next arm (the worker waits for "pushed"). The same evening a voice bench (747's after-proof) ran into two of his turns, 3.2 s and 5.5 s to first audio, because it checked his quiet only at its start; a bench now stops at his onset (`tools/benchguard.py`, landing with the next FULL). Recorded 2026-12-04 04:47Z.

## 2026-12-04 15:4xZ: the TTS key was on the unit's command line and a process search printed it

`deploy/gx10-2/tts-qwen3-vc.service` passed `-e TTS_API_KEY=${...}` to `docker run`: a reference in the repo (never a literal, never committed), but expanded on the live argv, so any process listing on gx10-2 showed the value from the unit's start. A worker's `pgrep` pattern matched that line and printed it once into its own session output; it went nowhere else. Ryan: no rotation (decision 350). Fixed in 621a7de5d (784): the bare `-e TTS_API_KEY` form from the unit's mode-600 EnvironmentFile, verified by a script that reports the flag as bare or valued and prints no value (before valued, after bare; 200 with the key, 401 without), and `tests/deploy/test_784_unit_secrets_off_argv.py` over every unit under `deploy/`. Rule kept: a pid comes from the unit (`systemctl --user show -p MainPID`), never from a pattern over the process table. Recorded 2026-12-04 16:27Z.

## 2026-12-04 14:50Z to 14:53Z: three order runs segfaulted on gx10-2 beside a 47 GB download; no stack can be kept

Three hand-built `test-orders` replays (seed 1904648001) died with signal 11 after 693 tests, by count at `tests/contract/test_model_gateway_embed.py::test_bge_small_orders_the_obvious_pair_correctly` (onnxruntime 1.29.0, tokenizers 0.23.2), while 783's 47 GB Hub download ran on the box. `PYTHONFAULTHANDLER=1` was set and printed nothing; the subagent deleted its logs. One run of the same order on a quiet box (15:39:16Z to 16:06:29Z, 18,447 passed) did not crash. With 12-03's three 139s on gx10-1 (two prechecks at once, a different test) the finding is a native crash under concurrent load, not reproduced alone; the mitigation is the runner's refusal while another pytest runs, which a bare `pytest` beside a gate bypasses (done twice by the worker on 12-04, 20 s each, no red). A core cannot be kept as the boxes stand: apport is the core handler and ignores uv's cpython; changing `core_pattern` is root, Ryan's. Closed. Recorded 2026-12-04 16:27Z.

## 2026-12-04: three receipts lost to the 337 land tests; the first fix was aimed at the wrong cause

`tests/test_push_gate.py::test_337_*` run an inner `push_gate.sh --land` that lints and tests a fixture tree under a 90 s limit. They timed out in wb7's two runs under the robot's nightly load (08:45Z to 11:45Z) and again in receipt 8 at 16:20Z. The planning session's fix, 776b (run them as a serial tail after the shards), assumed sibling shards were the load; receipt 8 ran them ALONE and two still timed out at load average 6 with the engine up. 776b is dropped, unlanded. The fix is 785: the inner land's gates on the fixture are made trivial where the test does not assert them; no limit is raised. 785's build then found that premise wrong too: the fixture's gates were already faked; the timeouts were a RACE, the peer moving on a fixed `sleep 2` that a loaded land could miss, after which the land waited on its 25-minute ceiling into the test's 90 s. Fixed in 4c9013ee7 through seams the script already reads (the peer moves right after the land's first read); the 22 tests 74.2 s to 40.0 s on gx10-1. Recorded 2026-12-04 16:27Z.

## 2026-12-04 20:17Z to 21:43Z: a wait for a quiet box counted its own shells; 86 minutes with nothing run

685b's waiter on gx10-2 took the arms lock at 20:17Z and waited for "no test runs", counted by a pattern over the process table. The waiter's own inline shells carried the pattern in their command lines, so the count never fell below 3 and no test was running. 792's `land_when_quiet` waits for both no test run and no lock, so it held behind it; 793's land would have too. Found at the planning session's hourly check (21:42Z; the worker's last message 20:23Z, origin unmoved since 19:52Z). The worker stopped the three shells by PID at 21:43Z and reran the wait from a script file, whose command line holds no pattern; 685b ran 21:43:59Z to 21:53:56Z and 792 landed at 22:03:04Z. Rule taken by the worker: a wait-for-quiet check runs from a script file, never inline. The same family as the `pgrep` that printed the TTS key: a pattern over the process table matches what its author did not mean. Recorded 2026-12-04 22:06Z.

## 2026-12-05 01:50Z to 02:19Z: a new index and ANALYZE turned one read into a walk of 4.66 M rows; a reply held 13 s

797 (the planning session's brief) added `ledger(source, id)` and ran `ANALYZE` for the first time. `history._tool_loop_row`'s read, `source='gateway' AND ts>=? ORDER BY id ASC LIMIT 512`, had seeked `ledger_source_ts`; with the new index and its statistics the planner chose `ledger_source_id (source=?)` and walked every gateway row from the oldest, filtering `ts`: 1.8 s warm out of process, and on the loop 14,764 ms at 01:50:56Z (13 s after boot, no turn of his near) and 13,089 ms at 02:12:07Z inside a reply, his "That's interesting I guess" arriving behind it. 796's watchdog named the stack on the spot. Fixed forward at 02:19:36Z (797b, 28efa6b9e): the read orders by `ts asc, id asc` and seeks `ledger_source_ts`; its test seeds the live `sqlite_stat1` rows and was red on the old query with the live plan. Every other `ts`-range read ordered by `id` was checked: event-filtered or `id desc`, none regressed. LESSON: a brief that adds an index or first runs ANALYZE names, as a test, the plan of every read of that table that orders by a column other than its filter, on the live statistics; the brief did not ask for it. Recorded 2026-12-05 02:22Z.

## 2026-12-05 about 01:2xZ: a subagent stopped its own runner with `pkill -f`

797's build subagent on gx10-2 stopped its seam runner with `pkill -f seamsrunner797.py`. It hit only that runner and its shell. The rule is unchanged and has no exception for one's own process: a stop is by PID from the thing being stopped, never by pattern (`pkill -f` has killed the shell and the brain before). The same day's two other pattern faults: the `pgrep` that printed the TTS key and the wait that counted its own shells. Recorded 2026-12-05 02:22Z.

## 2026-12-05 03:41Z and 03:46Z: two utterances of his went unanswered (his report: "twice the robot hasn't heard my speech")

(1) 03:41:09Z, 0.80 s voiced, after "What happened last Wednesday?": LOST, no turn row. The gateway's streaming-STT websocket ended 335 ms after speech_end ("STT socket ended (no close frame received or sent)"), the commit failed, and the turn was closed from an empty partial (`engine_send_failed`); the second listen returned 18 characters 40 ms later, to a turn already closed. `stt-nemo-speech` did not restart. At that moment gx10-2 was running 799b's land gate (12 shards, 03:36:27Z to 03:48:58Z) beside STT, and the brain's loop on gx10-1 was held 1,781 ms at 03:41:03Z and 1,301 ms at 03:41:08Z in the 600 s batch (history-per-turn `store._query`, `store._get`); the rows cannot say which dropped the socket. (2) 03:46:33Z, "We beat the knowledge demon." (heard as "Rebeat the knowledge demon."), 1.73 s voiced, 6 s after he unmuted by the console, present since 03:27:53Z: the addressing gate dropped it as overheard ("not addressed to the robot"); said again with the name 4 s later it was answered. Brief 800: a turn is not closed empty while a second listen is coming, and every gate and test run on gx10-2 yields the processor to the live units. The addressing question is put to him. Recorded 2026-12-05 03:53Z.

## 2026-12-05 07:00Z to 07:40Z: main was red inside the robot's day edge; three gates had passed the test

803's `test_a_goal_citing_a_cut_turn_is_refused_and_one_citing_a_whole_turn_mints` derived its day as the calendar date in the robot's zone, while `goals.his_turns` selects by the note day (04:00 to 04:00 local). Between local 00:00 and 04:00 the two differ and the test finds no turns. It passed 803's own land (06:05Z), 802a's FULL and the day-shifted clock arms (+30, +180, +400 days and `edge`), and went red only when the wall clock passed local midnight: 798b's land at 07:07:57Z, 3 of 3 runs on main's tree at 07:24Z. Fixed test-only in 5dd4bc425 (the day is the note's day), landed with 798b at 07:40:16Z. Not a fault in the robot. The gap is the gate's: no clock arm sets an hour inside the day edge; 804 adds one, with a test that a calendar-date day goes red in it at any wall-clock hour. Recorded 2026-12-05 07:43Z.

## 2026-12-05 16:48:53Z to 17:29:00Z: a builder's wait counted its own shell again; 40 minutes with nothing run

814's builder on gx10-2 chained its wait-for-quiet script and a test command in one call, so the wait's count saw the shell that carried the test command and never fell to zero. The call started 16:48:53Z, went to the background at its 600 s timeout (16:58:54Z), two watcher loops were added at 16:59:04Z and 16:59:06Z, and all three were stopped by task id at 17:29:00Z (times from the builder's transcript); nothing was killed by pattern. The third of this family in two days (685b's wait on 12-04, 804's builder on 12-05). Rule taken by the worker: the builders' standing prompt template forbids chaining anything with the wait script, and the test command goes in a script file. Recorded 2026-12-05 17:40Z.

## 2026-12-05 19:25:51Z to 19:38:47Z: main red for every land, on the landing check's own new tests

818 (the land gate reruns a lone red itself) reached origin at 19:25:51Z on a green FULL receipt. Its four end-to-end tests in `tests/test_push_gate.py` asserted `TEST_SHARDS_LOAD_RERUN` absent from the environment, and 818's own `do_land` sets it to 3 for the suite it runs, so the tests were red inside any land. The FULL receipt runs `four_gates`, which does not set the variable, and passed. The next land (819, 19:31:33Z) was refused on those four ids; nothing was published from a red tree. Fixed forward in b0f288d59 with 819 (`land_env` drops the variable from the inherited environment; green 19:38:47Z). The planning session's brief 818 named no test of the gate under the gate's own environment. Lesson: a change to the land path is proven by a run in the land's own mode before its push, not only by the receipt's. Recorded 2026-12-05 19:40Z.

## 2026-12-05 23:14Z: a bench package sent data to Google from gx10-2 (MediaPipe's usage metrics); no frame left the boxes

802 Part B's arm G2 ran MediaPipe 1.3.0 (Apache-2.0, installed by hash in a bench venv on gx10-2) once, starting 23:14:48Z. At process end, after the last frame, its native library made one TLS connection to 2001:4860:4843:400:: port 443 (Google's ranges; the hostname was not captured; `libmediapipe.so` holds `https://play.googleapis.com/log` and "mediapipe analytics" protos) and wrote 2,094 bytes in seven writes, about 600 of them application data; bytes received were not traced. The content cannot be read. What the process could see: argv and cwd paths carrying the username, the session id and the gesture session id; an inherited environment (not listed; no secret was put in it and the Tier B key is read only in a module G2 does not import); the 814 frames' pixels and the store dump with his 120 labels. What Python hands the library: the model path, host system, Python version, the certifi path. MediaPipe's own notice says images stay on the device and that its Tasks APIs send performance and utilisation metrics to Google, with no opt-out named; the library has no switch. The builder's pre-run read covered the Python and not the native library (the rule: read what a third-party package sends before it first runs); strace during the run caught the connect; the strace log was deleted in the builder's cleanup before it was asked for, and the summary is `bench/802/raw/g2_model.txt`. Decision 339 (no frame, crop or audio leaves the two boxes) held on the evidence of size; data did leave the box to a third party. G2 was not run again. Rule taken: a first run of any third-party package or model runtime, and every run of one whose native code has not been read, goes inside a network-less namespace (`unshare -rn` or a `PrivateNetwork=yes` user unit) under strace for `connect`, and its hand-back says "no connect" or names each one; the bench venv is never run outside that. Ryan was told at once. Recorded 2026-12-06 00:31Z.

## 2026-12-06 00:43:39Z to 01:01:42Z: gx10-1 lost power; the robot without its brain for 18 minutes; nothing lost

Ryan: "gx10-1 rebooted I think, the power was lost for a minute". gx10-2 stayed up (boot 2026-11-27) and saw its wired link to gx10-1 lose carrier at 00:43:39Z; gx10-1 booted 00:51:19Z. Everything came back by its own policy, nothing started by hand: memwatch and logrotate 00:51:41Z; the engine container by `unless-stopped` at 00:51:41Z, weights from a cold cache, `/v1/models` 200 by 01:01Z; the brain 01:01:28Z (it waits for the engine in its own ExecStartPre); perception 01:01:28Z, mode full; the body connected 01:01:42Z. The store: `PRAGMA quick_check` on a `mode=ro` open before the brain reopened it, ok; WAL 7,481,952 bytes before and after; last ledger row before 8829241 at 00:43:34.936Z, first after 8829242 at 01:01:29.374Z; one non-terminal run closed as error by the boot reconcile. brain.log's tail holds 1,724 NUL bytes from the unclean stop (grep needs -a). 830's FULL receipt, armed 00:40:35Z, was cut and re-armed, not read. No tooling follows (no offline case). Recorded 2026-12-06 01:47Z.

## 2026-12-06 01:09:59Z: a reply written and never spoken (a stale pooled connection to the TTS server, no retry)

Ryan: "this line didn't speak, why?" Turn 53350 ("Oh. About me? [EMOTION:surprised] What am I doing in it?") has `speech_outcome` silent. The brain's TTS client reused a pooled connection 5.08 s after its last request; the server (uvicorn, keep-alive 5 s by default) had closed it; the pre-reply `GET /health` in `VoiceSession._open_tts` got "Server disconnected without sending a response" and the whole reply was abandoned with no retry. Not the outage: the TTS unit never restarted and voiced six requests between 01:02:47Z and 01:09:58Z. The only such WARNING in seven days. Brief 834 (expiry 3.0 s below the server's 5 s; one retry on a fresh connection before any response byte). Recorded 2026-12-06 01:47Z.

## 2026-12-06 02:22:03Z to 03:22:33Z: 831's first delete outran its restore timer; 20 minutes of a bulk write with the engine up; Tier A out 49 min 31 s

The first run of 831 (305,933 object rows deleted on Ryan's word, decision 362) stopped the engine at 02:22:03.907Z with a 40-minute restore timer armed first. The apply ran 02:22:05Z to 03:22:33Z, 60 minutes, about 85 rows a second (a per-row compare-and-delete and the label fold; chunks of 2,000 with a 0.05 s yield), where minutes were expected. The timer fired at 03:02:02Z and started the engine, as a restore timer must, so the last 20 minutes of deletes ran with the engine up, against the rule that a bulk write to gx10-1's NVMe is done with the engine down. No error, rc 0, the store's page count unchanged (1,411,048; freelist 120 -> 15,642; no VACUUM). The window was sized from an estimate; the worker's lesson: time one chunk on live before sizing an engine-down window, and size the timer from it. The planning session's brief asked for chunked deletes and named no rate to measure first. Tier A was out 02:22:03.9Z to 03:11:34.8Z (the engine's own log: started 03:02:02.5Z, startup complete 03:11:29.7Z, first served request 03:11:34.8Z). Ryan was not told the window had opened until it had closed; the worker now sends one line at every engine stop. Recorded 2026-12-06 03:23Z.

## 2026-12-06 02:36Z to 03:36Z: the robot answered his game voice chat for an hour, 244 times with a canned line while the engine was down

During 831's first run (Tier A out 02:22:03.9Z to 03:11:34.8Z) Ryan was talking to Allison in a game's voice chat. 387 `voice` turns, 02:36:04Z to 03:35:48Z, all his, none the robot's own line; 375 were admitted as addressed ("open"): each reply of the robot's, the canned lost line included, kept the addressing window open, so the next room utterance was admitted and answered. With the engine down each got "Sorry, I lost that. Could you say it again?" (244 `turn_recovery` rows, engine_down; about 240 went out as audio: 153 played whole, 81 cut by his speech). He said in the chat "Sorry, one sec, my robot's trying to talk and I've got a muffle.", set the volume to 0 at 02:36:26Z (back to 77 at 03:36:12Z) and muted the mic at 03:36:06Z. After the engine served, 136 ordinary replies to the game chat followed (63 spoken). The lost lines then stood in the model's history as its own lines (163 of 304), and one reply (03:12:25Z) was the model writing the lost line itself. Causes and briefs: the 49-minute window (the planning session's go, sized from no measurement); a fault line and the robot's own reply renewing the addressing window (843); a canned line per turn while the engine is known down (842); canned lines in the history (842). Recorded 2026-12-06 07:08Z.

## 2026-12-06: the model engines have been sending vLLM's usage reports (hardware and engine settings; no text, frames or audio)

Found by 839: its bench engine on `--network none` counted outbound attempts refused for no route (`Ip.OutNoRoutes` 12 in 22 minutes). vLLM's usage-stats report is on by default (about every 600 s to stats.vllm.ai) and no unit set `VLLM_NO_USAGE_STATS` or `DO_NOT_TRACK`. vLLM's own local copy, read by `docker cp`: live Tier A on gx10-1 (host networking) 3,520 rows from 2026-11-11T20:31:11Z to 2026-12-06T06:52:10Z, 33 full reports (one per engine start) and heartbeats of uuid and time; a full report holds CPU type and count, memory, the kernel platform string, GPU type and memory, the vLLM version, the model architecture name, five VLLM_* flags and the engine config (dtype, quantization, kv cache dtype, max_model_len, max_num_seqs, gpu_memory_utilization and the like). Not in it: hostname, IP, model path or repo name, prompts, any text, frames, audio. Live Tier B on gx10-2: the same shape (its file restarts each run). Host files from the native vLLM era: gx10-2 2,170 rows 2026-09-07 to 09-25; gx10-1 a file last written 09-08. The file does not record whether a send succeeded; with host networking and the internet reachable they very likely were sent; not verified on the wire. Brief 844 switches it off at every engine by vLLM's two switches, audits the other live units for the same, and proves it. With MediaPipe (12-05 23:14Z) the second vendor report found in a day in code not read closely enough. Ryan was told at once. SWITCHED OFF 12-06 (844): Tier B 12:25:36Z to 12:29:23Z, TTS and d3 12:29:33Z to 12:32:34Z, Tier A recreated through `live_plan` 12:33:49Z to 12:43:42Z, brain and perception 12:46:38Z to 12:46:49Z; each switch read in the running child, one name per read; the new engines write no usage file (vLLM writes it only when reporting is on); a `--network none` copy of Tier B with the switches set made no outbound attempt in 12 minutes of serving (14 at start-up, coincident with torch.distributed's hostname lookup; attributed by timing). Results: `docs/results/844-engine-usage-reports.md`. Recorded 2026-12-06 07:08Z.

## 2026-12-06 08:07:54Z to 18:21:28Z: 843's addressing rule refused his own lines to the robot (about a fifth on replay)

843 (the addressing window is renewed by his side) was landed after a replay of the game-chat hour only (387 turns, 8 admitted), which measured talk wrongly admitted and nothing else. Asked by Ryan how a conversation continues under it, the planning session had the other side replayed: over his real conversations of seven days the landed rule refuses 156 of 745 lines (20.9%; 14.6% judged one at a time): 64 for no place left after a reply he cut or talked over, 63 outside a window that a cut reply did not restart, 24 off-subject by 506's matcher, 5 for its own name misheard as another's. It was live for 10 h 14 min. Rolled back by 843b (d038de22b): inside an open conversation his line is admitted unless it calls a known other person or is a second voice with more than one person present; a cut reply restarts the window; canned lines still renew nothing; on replay none of his 745 is refused and the game hour admits 25 of 387. The brief was the planning session's; the test of a rule that decides who is spoken to must replay both what it should keep out and what it must let in. Recorded 2026-12-06 18:23Z.

## 2026-12-06: onnxruntime 1.29.0 in the live brain, perception and TTS is a telemetry sender (Microsoft 1DS)

Found through 851 (the library's collector crashed test shards on a long argv) and proven by 857's bench (docker `--network none`, the live venv mounted read-only, host strace, six 900 s arms). With no switch the library read /etc/machine-id, /etc/os-release, /proc/cpuinfo and /proc/self/cmdline, ran `sh -c "echo `blkid; hostname`"`, made `~/.cache/Microsoft/DeveloperTools/.onnxruntime/{deviceid,onnxruntime.db}`, wrote `/tmp/.ses` and `/tmp/mat-debug-<pid>.log`, and made 9 upload attempts to `https://mobile.events.data.microsoft.com/OneCollector/1.0` (TCP 443); 36 events were queued at exit, among them ProcessInfo (device id, OS, executable path, network type, CPU count, memory). On live: gx10-1's brain had the library mapped and its event store open with 0 queued events beside a 4.3 MB WAL (fits upload-then-delete; not proven sent); perception loads it; the TTS container loads it and keeps its own store; STT does not. The only switch that works is `ORT_DISABLE_TELEMETRY=1` present at import (`disable_telemetry_events()` alone, or the variable set after import, stops nothing). Set on gx10-1 in brain.env and perception.env at once, restart 19:45:32Z, read in both processes; the TTS unit gets it at 857's land. The existing stores, device-id files and `/tmp/mat-debug-*` logs (615 on gx10-2, 34 on gx10-1) are left for Ryan's word. WHAT THE EVENTS CARRY (857's results, from the bench's own store): the username and the repo's name through the executable path `/home/ryan/repos/Hexapod/.venv/bin/python`; a device id that is the sha256 of a random GUID kept in the `deviceid` file; OS, CPU count, memory, network type; the model's file name (`model.onnx`), graph name and producer; NOT found: the hostname, the machine-id, `blkid`'s output or a hash of them, any part of the command line, any prompt or input. Installed on gx10-1 since 2026-09-05 and gx10-2 since 09-07, each store created minutes after; gx10-2's queue went 117 at 18:52Z to 0 at 19:47Z on 12-06 (fits upload; not proven). OFF EVERYWHERE 12-06: brain and perception by env 19:45:32Z and by `ort_quiet.load_onnxruntime()` at every import site from 857's publish 20:32:28Z (2c8ce74e6); the TTS container 20:34:00Z (down 20:33:48Z to 20:34:46Z; its old store went with the container). The third vendor report found in two days (MediaPipe, vLLM); the rule widens: an import of a third-party native runtime in a live process gets the same reading as a first run. Ryan was told at once. Recorded 2026-12-06 19:52Z.

## 2026-12-06: a bench copy of Tier A took gx10-1's memory to zero and the kernel killed the brain (22:55:22Z to 23:52:50Z)

860's last arm ran a `--network none` copy of Tier A on gx10-1 under strace with the live container stopped (guard armed 22:54:51Z, live stop and copy start 22:55:22Z). MemAvailable read 121.8 GB at the copy's start, 13.4 GB at 22:56:22Z and 0 from 22:56:38Z to 23:38Z, with NVRM `NV_ERR_NO_MEMORY` from 22:56:24Z. The global OOM killer ran from 23:05:08Z (pipewire, wireplumber, dbus, gpg-agent, two docker CLIs, two python3) and at 23:10:13Z killed brain.service (pid 2526529, result `oom-kill`). systemd restarted the brain at 23:12:37Z but its `ExecStartPre deploy/wait-engine.sh tier-a` (TimeoutStartSec=2676) held it in `starting` until the engine answered, so from 23:12:48Z to 23:52:50Z there was no store socket (perception: 5,422 set-failed and 217 append-failed warnings; gallery and vocabulary reads failing). The copy never served and was ended 23:43:10Z; live Tier A started 23:43:10Z and served 23:52:50Z; `restart_ordered` 23:53:27Z, perception full 23:53:31Z. Tier A out 57 min 28 s (about 45 planned); the brain out 42 min 37 s, unplanned and not announced to Ryan beforehand. CAUSE, as far as read: the copy's flags were identical to the live argv (`--memory 103079215104`, `--gpu-memory-utilization 0.700`, `--max-num-seqs 4`, `--max-model-len 262144`; only name, network and port differed). The kernel's 23:05:08Z report shows anon 3.8 GB (the copy's three processes 3.5 GB RSS), shmem 0.26 GB, slab 0.8 GB, page cache 0.27 GB, free 0.6 GB of 127 GB managed: about 121 GB was held by the GPU driver outside every process, so the container's `--memory` limit did not see it and the kernel's choice fell on ordinary processes before the copy. Why the same configuration took that much under strace and `--network none` is NOT known; no rerun. The window script had no memory floor or abort and `hexapod-memwatch` watches only the live container (the worker's miss); the planning session's go carried no memory bound (mine). DAMAGE: no voice or web turn in 22:55Z to 23:10Z (842's line had no turn to answer; `engine.down` written 22:54:52Z); 23:10Z to 23:53Z has no turn rows and the STT log keeps no per-utterance lines, so speech then cannot be proven absent (Ryan did not report any). Store `PRAGMA quick_check` ok on a `mode=ro` open; the last rows before the kill are whole (ledger ids 8947517 to 8947521); two jobs (`mind_timers`, `mind_room_tasks`) reconciled to error at the restart; gpg-agent.service left failed (its socket starts it on demand). RULES ADDED: any engine copy on gx10-1 carries `--oom-score-adj=1000` and a host-side watcher, started before the copy, that stops the copy by its exact container name and starts the live engine when MemAvailable is under 16 GB on two reads or the copy is not serving after 15 min; a container's `--memory` is never taken as a cap on GPU memory on these boxes. FOUND BESIDE IT: the brain's start waits on the engine (brief 862); 859's ask ran 32 passes in 95 s against the dead engine, 22:54:52Z to 22:56:27Z, each writing an identical 1,860-char prompt row and an empty reply row (brief 859c). Raw: `bench/860/raw/tiera/` (`oom-2305.txt`, `watch.log`). Ryan was told at the kill's report and again with the cause. Recorded 2026-12-07 00:02Z.

## 2026-12-10: the DepthAI library on gx10-2 reached the vendor's servers with its telemetry switch off

Found by tracing one camera open over the network (933b): depthai 3.12.2 made two HTTPS connects (172.67.216.90, 104.21.86.67: the vendor's Cloudflare front) although `DEPTHAI_TELEMETRY=0` was set. Read from the library's own strings (933c): four separate outbound paths, each with its own switch: PostHog telemetry at load and open (`DEPTHAI_TELEMETRY=0`, which was set); a fetch of `startup_notifications.json` at every device open (`DEPTHAI_DISABLE_STARTUP_NOTIFICATIONS=1`, NOT set until now); an upload to `logs.luxonis.com` after a device crash, carrying the pipeline file, the crash dump, the library version, product id and connection type (`DEPTHAI_DISABLE_FEEDBACK=1`, `DEPTHAI_DISABLE_CRASHDUMP_COLLECTION=1`, NOT set until now); the events and model-zoo clients, unused. WHAT WENT OUT: every device open since 2026-12-01 most likely fetched the public notices file (no device data); the two firmware crashes of 2026-12-01 MAY have uploaded a crash dump and a pipeline file each (untraced then, unproven). An import alone connects to nothing. CAUSE (the planning session's and the worker's): 860 read this library's first run with one switch and took the vendor's telemetry flag for the whole of its outbound behaviour. RULE: every OAK script sets and prints the seven switches named in CURRENT's block, and a third-party library's "telemetry off" is never taken to cover its other network paths: the strings or source are read for every host it names. PROVEN: with the set, one traced open over the network and one over USB connected to the camera only. Ryan was told the same day. Recorded 2026-12-10 20:38Z.

## 2026-12-11: a read's embedding on gx10-1 saturated the mind for about 20 seconds

A worker read (brief 934's survey of near-duplicate pages) embedded about 300 page cards with BgeSmall on gx10-1's CPU and made a Tier B call every two seconds, 07:45Z to 07:58Z, beside a Tier A bulk pass. At 07:55Z the default executor and the mind lock were saturated for about 20 s: `mind_writeback` timed out at 10 s, `mind_presence` waited 16.9 s on the mind lock, `mind_rest_beats` was cancelled twice at its 5 s cap, loop holds of 611 and 539 ms. The cancelled submission stayed in the holder's in-flight book and the next stop waited its whole 3.0 s on it (fixed by brief 951).

Rule taken by the worker: bench-type embedding and bulk reads run on gx10-2, or under `nice` and `ionice` when they must run on gx10-1. Open: the scheduler's timeout counts time spent waiting for an executor thread against a job's cap.

## 2026-12-11: 932's filing by meaning wrote no judgement for sixteen hours

Brief 932 (a row is filed onto a page by a judgement of meaning) landed 2026-12-10 and was reported to Ryan as live. From 21:38Z that day to 14:11Z the next it made 12,283 Tier B calls and wrote no `match_judged` row: `file_matched_rows` notes its results only after the whole batch, a full batch is 30 to 40 minutes, the brain restarted 25 times in 11 hours for other landings, and the night gave that leg 9 minutes. The same night's window (11,400 s) ran out inside it, so `finding_vectors`, `scene_vectors` and `_run_owed` did not run.

CAUSE (the planning session's): the brief asked for the judgement and its bar and never for the write to survive a stop; the landing was called live from its tests and its first-minute counts, not from a first written row. RULE already in force and not applied: a landing is "landed, unproven" until its first effect is read from the store. The worker's wait for the night's end matched only done, failed or ended and missed the timeout line (two hours idle). Fix: brief 953.

## 2026-12-11: the social frame lost its choice line to the tail cut and 39 of 54 urges were withheld

Brief 921's rider (8cac802db, live about 17:17Z 2026-12-10) moved the choice instruction to the last line of the social frame. `context/blocks.py: fit_tail` (`TAIL_BUDGET_TOKENS = 500`) cut a protected block by words from its END, so a frame over the budget lost the instruction; the answer then opened with none of `SAY:`, `STAY_SILENT`, `INSTEAD:` or `FIRST:`, `check_run` read it as `unchosen` and withheld it. From the rider to 962's restart (18:39Z 2026-12-11) 39 of 54 social frames lost the line and none of those was spoken; on 12-11, 28 urges, 1 spoken. Ryan reported it: "the robot is staying silent nearly every time now when it has a social urge". The withheld items went back to open (`OUTCOME_DROPPED` is in `l4.WANT_KEPT`), none spent.

CAUSE (the planning session's): the rider's brief moved a line to the end of a block without reading how that block is cut, and no count of chosen answers was read from the store after its restart. The planner's first two guesses at the cause (a stuck briefing task, a guarded mood) were wrong. Fix: brief 962 (b0065afdf): the directive is cut by whole units with the choice kept last, a frame without its choice is never sent, `turn_request.choice_present` records it. RULE: a line moved inside a prompt block is checked against that block's cut; a landing that changes what the social turn is asked reads the next turns' outcomes from the store before it is called working.

962 ITSELF then cut the item: from its restart (18:39Z) to 962b's (23:46Z) every social frame kept the urge and the choice and lost "The point", its grounds and what he knows of it, so the six turns of 22:59Z to 23:04Z spoke from the conversation, not their want: three lines held as `off_item`, one as `unsupported_recount`, one off-want line spoken. CAUSE: the planner's brief named the urge and the choice as never dropped and not the item; the cutter took the directive's first paragraph for the urge, and the engine puts the remark's note and a read-only line ahead of the frame (`engine.note_in_instruction_position`), which 962's tests never built. Found by reading the frames behind the first outcomes, not the `choice_present` count alone. Fix: 962b (0963d7ae8): the floor is everything ahead of the frame, the urge with its point, and the choice; no point, no frame; `item_present` and `frame_dropped` on the row; tests built on the directive as the engine hands it over.
