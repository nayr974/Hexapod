# Handoff to the next planning session

Written 2026-09-04 by the Windows-side planning session, which lost its
session-to-session messaging tool and is being replaced. Read this, then
`CLAUDE.md`, then `REWRITE-PLAN.md`. Project memory in
`~/.claude/projects/C--/memory/hexapod-robot-project.md` has the same facts
in short form.

## Where things stand

- Hardware: Reachy Mini Wireless in hand. Two ASUS Ascent GX10 (GB10) in
  hand; the first is set up as the worker box. Hexapod base not built.
  Servo, power and control decisions are in `DESIGN-SUMMARY.md`.
- Software decision: rewrite, not port. `REWRITE-PLAN.md` is the plan;
  Ryan has reviewed and revised its goals (section 1) and the two-body
  split (section 3.1). Do not re-open the decisions in section 10 without
  a reason.
- This repo (`github.com/nayr974/Hexapod`, branch `main`) is the channel
  between the planning session and the GX10 worker. Briefs go in
  `docs/tasks/`, results come back in `docs/results/` and `bench/`.
- Task 01 is done (commit 8cfd3a6, 2026-09-04) and reviewed. Measured
  numbers replaced the community ones in `DESIGN-SUMMARY.md` sections 5, 6
  and 8 and in `REWRITE-PLAN.md` 3.2, 6.2, 9 and 10. Headlines: everything
  loads on vLLM 0.28.0 native; decode 13.6 tok/s and warm TTFT 3.2 s on the
  16k prompt; priority forwarding is inert at this load; the floor
  classifier missed its 1 s deadline every time while sharing Tier A.
- Task 02 is done (commit 4d8ac12, 2026-09-04) and reviewed. Headlines:
  the split clears the floor deadline (0 % misses at 1 s) and costs the
  interactive turn +1.6 s TTFT while Tier B is busy, because two CUDA
  contexts time-slice on GB10; interactive TTFT is the prefill of ~4,100
  uncached tokens; Tier B's duty cycle is 47 % of wall, 96 % of it the
  appraiser and the gist; sequential engine start is required; Docker works
  through CDI with no sudo; the NGC container is a tested fallback only;
  Tier A was left on DFlash2 with quality unmeasured. Ryan has said the
  Tier B model is a placeholder and model choice is not to be optimized now.
- Task 03 is done (commit 0560645, 2026-09-05) and reviewed. Headlines:
  the floor classifier alone on Tier B costs the interactive turn 0.2 s and
  clears its deadline; ambient consumers stay on Tier A; an aligned prefix
  and a 500-token tail cut uncached tokens from 4,125 to 2,214; one uncached
  token costs about 1 ms of TTFT; with no speculator the turn is 1.0 s TTFT
  at 9.2 tok/s against 2.2 s and 12.3 tok/s with MTP, crossover about 45
  output tokens; a larger batched-token limit made TTFT worse. Tier A is on
  plain STEP=7 (MTP n=3), Tier B unchanged. Written into REWRITE-PLAN 3,
  6.1, 9, 10 (new decision 16, pending Ryan) and DESIGN-SUMMARY 8.
- Task 04 is done (commit 0dffb00, 2026-09-05) and reviewed. Headlines:
  all five STT candidates built without sudo; NVIDIA's NeMo-Speech.cpp
  beats the parakeet.cpp baseline on latency and WER and is the
  recommended runtime, model not chosen; the only learned EOU is the
  120M model in parakeet.cpp, timers are useless as a vote; a streaming
  STT context costs the interactive turn 0.03 to 0.07 s; NeMo installs
  and the ONNX Runtime CUDA provider works on sm_121, clearing two plan
  risks; CUDA context creation can fail when page cache is high. Written
  into REWRITE-PLAN 3, 6.2 and 9, DESIGN-SUMMARY 9.
- Task 05 is done (commit 625c8cf, 2026-09-05) and reviewed. Five TTS
  engines built. Ryan ranked the listening set: Fish s2-pro first, Qwen3-TTS
  second, Kokoro third, CosyVoice 3 fourth. Fish is compute-bound at half
  real time on GB10 in vLLM-Omni's default recipe; the vendor's fp16-codec
  recipe is untested and SGLang rejects sm_121. Qwen3-TTS drifts on
  vLLM-Omni but renders byte-identically per seed on faster-qwen3-tts,
  whose published image lacks emotion control and ships a 960 ms chunk.
  Synthesis costs Tier A's decode 30 to 40 %, TTFT nothing; one TTS engine
  fits beside the tiers. End of prompt to first audio 2.7 to 3.3 s, mostly
  the LLM's first sentence. Written into REWRITE-PLAN 3, 6.1, 6.2, 9 and
  DESIGN-SUMMARY 8, 9, sources. Tier A is at 0.45 now.
- Task 06 ran (2026-09-05): Fish on the vendor fp16-codec recipe is still
  at RTF 2.09, so Fish cannot speak live on a GB10; faster-qwen3-tts
  rebuilt with instruct and chunk 4 gives 0.35 s first audio, deterministic
  per seed, emotion partly rendered. Ryan listened and chose it: REWRITE-PLAN
  decision 17, with a measured caveat: in the live turn under the ambient
  load the engine falls behind at every chunk size because the GPU is
  already at 96 % from Tier A's decode plus the ambient consumers; idle it
  keeps up. `deploy/tts-qwen3-vc.service`, `deploy/tts-qwen3-vc/` (chunk 8,
  the least bad under load) and `deploy/models.md` are drafted, untested.
  New brain rule in REWRITE-PLAN 6.1: ambient consumers yield while the
  robot speaks; measuring it is the natural first Phase 2 check.
- The engine bake-offs are complete. Ryan opened Phase 2 on 2026-09-05
  with the Reachy on its own Wi-Fi over the home LAN; the head-link
  measurement waits for the adapter and does not gate anything. Phase 0's
  planning-side deliverables were never done: `docs/contracts/` and
  `docs/rules/` are empty. They are this session's job and Phase 2's first
  dependency; the worker's first Phase 2 task is what does not depend on
  them (installing and cold-booting the four draft units, the LAN path to
  the Reachy, the code scaffold).
- Phase 0 is delivered (commit 14d7e06, 2026-09-06): six contracts, two
  rule documents, decision 18 (no replay of the old robot), and the plan
  corrected from the extractions. One extraction claim was wrong and Ryan
  caught it: the Pi's microphone stays hot during TTS playback behind the
  firmware AEC, and barge-in is decided on the Pi from Cortex's partials.
  Comments and dead code in RRRobot mislead; cite executing lines.
- Task 07 is done (commit ba2165f, 2026-09-06): the three engine units are
  installed, enabled and cold-start in 310 to 335 s in order; Tier A is at
  0.50 with a page-cache drop before the TTS container starts; unit logs
  moved out of `bench/`; the Reachy at 10.0.0.43 answers over Wi-Fi at
  7 ms median with one 110 ms outlier; the rrrobot app on the Reachy was
  not running so its endpoints are unverified; `/ws/sdk` is Pollen's SDK
  daemon, not RRRobot's, and was deliberately not connected to; the section
  4 skeleton, `deploy/models.lock` and a Makefile exist. The results file's
  "Ryan's parts" item 7 (replay corpus) predates decision 18 and is void.
- Task 08 is done (commit ab6c4e2, 2026-09-06): brain slice 1. Store,
  model gateway, run engine with the extracted state machine and ack
  shapes, the /robot server per body protocol v1, context assembly with
  the aligned prefix and 500-token tail. 190 tests. Twenty conformance
  turns under the r6 load: TTFT p50 0.57 s at 355 uncached tokens, one
  terminal per run, zero schema failures over 3,570 frames; the p95 is the
  depth-1 queue behind long replies. Decided: the daily prelude lives in
  the stable prefix, re-aligned at 04:00 (REWRITE-PLAN 6.1).
- Task 09 is `docs/tasks/09-voice-gateway-and-robot-deploy.md`: deploy
  tooling from the GX10 with the robot's .env pulled first (Ryan's
  requirement), the STT and brain units, the voice gateway per the
  contract and rules, and the first spoken conversation through the new
  brain. Robot SSH access for the GX10 was set up from the planning box.
- Task 09 is done (commit fb4be08, 2026-09-06): the robot talks through
  the new brain. Deploy tooling from the GX10 with the robot's .env pulled
  first, rollback tested both ways, STT and brain units, the voice gateway
  (303 tests), nine spoken turns by Ryan. Live chain 5.0 s end of speech to
  first audio; the GX10's stages are 0.65 s of it. Skipping on long replies
  is the TTS engine below real time while Tier A decodes. A trailing system
  message cost two turns. `/robot` is open on the LAN and a stale .env
  re-homed the robot to the old brain on the Mac (10.0.0.6), which is still
  running and also still serves the robot's wide-face detection. Ryan calls
  it a very solid hello world; app restarts on the robot need no
  coordination. The GX10 is on the wire at 10.0.0.42 (3 ms from the robot)
  and Wi-Fi at 10.0.0.44 (88 ms); briefs name .42.
- Task 10 is `docs/tasks/10-turn-latency-and-hardening.md`: the trailing
  system message, tokens on both sides, per-turn gateway marks, the
  rollback race, prefix warm at start, the first-clause cut on the Pi, chunk
  8 applied for real, and the paced-decode experiment; re-measured with the
  conformance client and, if Ryan is there, spoken turns.
- Task 10 is done (commits e483609 and 87f7b4c, 2026-09-06): defects
  fixed, tokens on both sides of the body socket, per-turn gateway marks,
  speech driven from the GX10 with a play-only Pi patch (0.2.562 on the
  robot, branch hexapod/tts-driven in the GX10's RRRobot clone, never
  pushed), and the paced-decode experiment: not adopted, knob off. First
  clause to first audio is 3.6 s under decode and 0.56 s idle; with decode
  held the driven first chunk still took 2.1 s, which is task 11's Part A.
  Ryan's direction: the robot never orchestrates TTS chunking.
- Task 11 is `docs/tasks/11-brain-slice-2-gates-recall-blocks.md`: the
  driven first-chunk investigation, then the three gates, recall, the live
  blocks, the daily prelude in the prefix, and the scheduler skeleton,
  all from `docs/rules/brain-core.md`.
- Task 11 is done (commit 11bb1f8, 2026-09-06): brain slice 2. The three
  gates in the code's precedence (shadow mode until perception), structural
  silence, recall with bge-small in-process (6.5 ms live), the live blocks,
  the daily prelude in the prefix, the scheduler with the 04:00 boundary;
  685 tests. Part A: the driven first chunk's 1.5 s is the TTS container
  needing eight codec frames under Tier A's decode, our path adds 1 ms.
  The prefix now aligns to the engine's reported 1,568-token block, which
  recovered 320 uncached tokens per turn. Two open items went to an
  addendum: the first-clause hold sized at the clause, and 'SAY:
  STAY_SILENT' being spoken aloud. The addendum (commit 43077d7) fixed
  both and sized the hold at the clause: first audio 3.8 s against 5.8 s.
  The planning session turned it on over the brief's rule, by decision
  16's priority; the underrun rise is the continuation's re-prefill.
- Task 12 is `docs/tasks/12-brain-slice-3-tools-and-integrations.md`: the
  tool registry and loop, camera, deep_think, memory and web tools, and the
  integration shape with Home Assistant first if Ryan supplies its URL and
  token.
- Task 12 is done (commit 6093ff3, 2026-09-06): brain slice 3. Tool
  registry and loop, camera (Tier B by default, 3.3 s), deep_think with its
  own cap and budget, memory and web tools, integrations probing with
  backoff (all unreachable, no credentials). Tool specs are in the stable
  prefix and the prefix is fully cached again (TTFT 241 ms). The
  first-clause hold with event release gives first audio 3.4 s p50 on the
  harness inputs. 1,071 tests. Open: the model calls the camera unprompted
  (policy in the tool description, untested against the model).
- Task 13 is `docs/tasks/13-console-and-golden-tests.md`: the console API
  and minimal SPA, the golden tests ported, and the Phase 2 gate stated.
  The worker posts the console URL for Ryan.
- Task 13 is done (commit a239fb8, 2026-09-06): the console API and SPA
  live at http://10.0.0.42:18792/console/ (CONSOLE_TOKEN in
  ~/.config/hexapod/brain.env on the GX10); 157 golden tests ported with
  five rulings; session history built with its cost measured (TTFT 1.2 to
  1.4 s with history against 0.24 s without); preempt implemented but
  unreachable until the mind's lower-priority runs exist; the Phase 2
  gate stated: golden, rules and contracts hold, TTFT not called at 1.44 s
  (floor classifier 0.8 s of it, solo bypass being checked), integrations
  half until credentials. 1,385 tests.
- Next: the mind (Phase 3). Three extraction agents are writing
  docs/rules/mind-affect.md, mind-inner-voice.md and mind-faculties.md
  from workspace-engines; task 14 is the first mind slice and makes the
  yield rule and preempt real.
- A second worker exists since 2026-09-06 on `gx10-2` (ListAgents row
  `gx10-2-<words>`, ref e5ac5b at first sight). Task 17 is its first brief:
  baseline and parity from the first box's scripts and lockfiles, the
  speech engines on the LAN for the two-box contention measurement
  (`gx10-1`'s task 18), and the DeepSeek V4 Flash pair prepared for the
  cable. It needs a docker group and its own deploy key from Ryan.
- Tasks 14, 15 (A to C) and 16 pushed at f287ace on 2026-09-06. Task 14:
  the affect engines, the self block, the inner-voice loop as scheduler
  jobs, per-turn sealed history with a background summary, the yield rule
  as one gate on every priority-1 Tier A call (first audio 6.4 s with it
  against 9.8 s without), preempt passing on the wire; two rulings pending
  in its review pass (summary in the robot's register, mid-call abort).
  Task 15: the direct head link measured at 1.8 ms and 150 to 180 Mbps
  from the robot; static addresses 192.168.88.1 (GX10) and .2 (robot);
  the robot's sockets moving onto it. Task 16: both depth-camera drivers
  build from packages on Jazzy arm64; Ryan leans OAK 4 D Pro wide.
- Task 15 is closed (commit a548401, 2026-09-07): the robot's sockets on
  the direct link at 192.168.88.1, 1.8 ms; Ryan's 21 spoken turns at
  2.9 s first audio p50 with eight of them through camera pulls at no
  cost; the unplug too short to exercise reconnect (3.3 s, TCP rode it);
  the camera premise corrected in 3.2 (the RRRobot app owns the pipeline,
  the daemon runs media-off; H.264 needs a tee branch in the app, Phase 5).
  Task 16 closed: both depth-camera drivers build on Jazzy arm64.
- Task 18 is closed (82236c1, 2026-09-07): the nightly window as a pool
  with a target date, becoming, rituals, episodic, people, intentions,
  predict, the five reflective faculties, briefing and music against
  stubs, the deferred fold (live check passed: 30 turns, no fight, fold
  30 s after silence), and the first night on the robot (18 faculties in
  93 s; no digest because becoming's 90 s deadline was too short here;
  fixed, sized from the input and streamed, re-run the same morning and
  the digest written). 2,648 tests. Findings F1 to F4 fixed and in 6.4.
  Open for the next mind slice: becoming's corpus does not carry what
  happened to each reply's audio, so the first digest blamed Ryan for the
  robot's own looping; episodic's integration deadline is still the
  rules' 90 s and used 50 s; the five faculties downstream of the digest
  never saw 2026-09-06's; a cold comprehension is measured by tonight's
  cron window; the persona files remain the anchor for the digest's
  voice. Tonight's window (01:45 local, target 2026-09-07) runs on cron
  untouched.
- Task 20 (`docs/tasks/20-mind-slice-3-speech-outcomes-and-loose-ends.md`)
  is for gx10-2, code and tests only while its engines serve task 19:
  migration 0009 puts each reply's spoken outcome on the turn so
  becoming's corpus can see the robot's own looping; the wiring task 18
  left owed (nightly stubs, ON MY MIND line, admit_moment, the curiosity
  engine, source_proposal_run); the weekly jobs; the integration
  deadlines sized. Ownership is stated in the brief so the two workers do
  not collide on one branch. Task 20 closed at 83c7184 (2026-09-07),
  2,749 tests; seven files outside its ownership list changed, each with
  its reason in the results. Task 21
  (`docs/tasks/21-live-verification-of-slice-3.md`) is gx10-1's brief
  after task 19 closes: the tree live (migration 0009 on the live store,
  copied to ~/bench-archive/21 first), a marked reply of each outcome,
  the drain on a live proposal, tonight's window with the sizing on, and
  three unit items (STT's SIGTERM, the absolute repo path that has broken
  three things on gx10-2's lower-case checkout, the console's jobs
  filter for both stamp prefixes).
- Task 19 is closed at fd4b024 (2026-09-07); decision 19 and the numbers
  are in REWRITE-PLAN 3 and 10 and DESIGN-SUMMARY 6.3 and 8. Task 21 is
  running on gx10-1. Task 19 ended on the remote arm at 14:14Z and stays
  there: Tier A on gx10-1, STT, TTS and Tier B on gx10-2 at 10.0.0.46
  (Wi-Fi at both ends), the three local units stopped, `make
  speech-local` flips back. Four arms: first audio 2.96 / 1.99 / 4.03 /
  2.46 s (local, remote, local after cold starts, remote), underruns per
  100 chunks 0.39 / 0.25 / 0.27 / 0.02, eos to final unchanged. Part B's
  four cells: local busy first chunk 3,953 ms against remote busy 576 ms;
  the LAN hop's share 20 ms. gx10-2 is therefore in the robot's speech
  path: nothing restarts there without a window from the planning
  session; a reboot of that box costs about four and a half minutes of
  voice (cold chain 218 + 40 + 2 s); moving its bind to the wired port
  when Ryan restores it is one line in `deploy/gx10-2/box.env` plus a
  scheduled restart of all three. Task 22
  (`docs/tasks/22-speech-box-keys.md`, gx10-2) puts a key on each engine
  and in the brain's voice clients; Parts A to C restart nothing, Part D
  is the cutover on a named window, one engine at a time, with gx10-1's
  worker restarting the brain. The keys never pass through the planning
  session; Ryan or gx10-1's worker copies the file.
- Ryan hears frequent TTS cut-outs when talking to the robot (2026-09-07).
  It is the measured single-box contention (0.64 underruns per 100 chunks
  on his 21 link turns), possibly worsened by live tests during his
  session; not to be troubleshot now, since a model switch and the
  two-box layout are both pending. Ryan declined a quiet rule; tests and
  his sessions may overlap, and the audit in task 18's results says what
  overlapped what.
- gx10-2 is unblocked as of 2026-09-06 23:30 local: docker group, its
  own write deploy key (generated on the box at Ryan's request, recorded
  in the results), SSH origin, git-lfs installed, clone at 4b92107. Its
  worker is reachable at `bridge:session_01KNtoHe3YfdyCAYqRBQWZdT`
  (ListAgents name `gx10-2-hidden-stearns`); the send after its first
  session ended returned 409 but the same address worked once it was
  back. Task 17 is running there, Parts A to D, checkpoint commit and
  push per part; rulings sent: bind engines on enP7s7 10.0.0.45 only,
  DGX OS lineage differs (7.5.0 native, platform "DGX Server for KVM")
  and goes in the parity table, no audio hardware on the box and none
  needed, stop before Part D's checkpoint download if it would leave
  under 100 GB free, nothing touches gx10-1 during tonight's nightly
  window. Task 17 Parts A to C are pushed (6b729eb, 6d1aca8, e8b478b):
  parity is byte-identical on firmware, driver, CUDA, kernel and all 76
  model files; gx10-2's wired port has no carrier since its 23:30 boot,
  so it is on Wi-Fi (10.0.0.46) and the LAN hop is Wi-Fi at both ends
  (p50 6.7 ms, p95 75 ms); STT, TTS and Tier B serve on 10.0.0.46 only,
  addresses in `bench/17/speech-box.env`; Part D (the pair prepared) is
  running. Task 19 (`docs/tasks/19-two-box-speech.md`, bfb852c) is
  briefed for gx10-1 to run after task 18's write-up: two arms, the
  per-chunk three-point trace, ABAB harness turns; remote windows are
  named to gx10-2's worker through the planning session so its download
  and its logging do not collide with the runs. gx10-1 reaches the LAN only
  over Wi-Fi (74 ms from gx10-2); a USB Ethernet adapter on gx10-1 for
  the LAN is recommended before task 19. A 0.5 m 200G QSFP56 DAC is on
  order for the pair.
- Ryan's standing authorisation (2026-09-06): the planning session commits
  and pushes at will in this repo (CLAUDE.md, planning rules). Ryan wants
  technical decisions reported with their reasoning, not put to him;
  product, hardware, spend and direction are his calls.

## The worker

- A Claude Code session on the GX10 with Remote Control on. It appears in
  `ListAgents` under Ryan's account as `gx10-1-<words>` (it was
  `gx10-1-twinkly-barto [b39eb4]` at handoff; the suffix may change if the
  session is restarted). It is not visible to the desktop app's local
  session list, so use the agent list, not the app's session tools.
- **Reaching the worker needs two things (traced 2026-09-04, corrected by the
  replacement session):**
  1. `SendMessage` must exist. Desktop-app Code-tab sessions launch the CLI
     with `--disallowedTools SendMessage`, so they can list the worker but
     never send. Start the planning session from a terminal (`claude` in
     Windows Terminal). The agent-teams env var is not the cause; it is set
     in `~/.claude/settings.json` anyway and is harmless.
  2. Remote Control must be connected on this session. Without it,
     `ListAgents` shows only local peers (other Claude sessions on the
     Windows box) and the GX10 worker is invisible. Verify on start with
     `ToolSearch select:SendMessage`, then `ListAgents`, and look for a
     `gx10-1-*` row. A `claude-<n>` row is a local session, not the worker.
  If either is missing, Ryan relays the start line himself from
  claude.ai/code or the phone:

  ```
  git pull, read CLAUDE.md, then do docs/tasks/01-gx10-baseline-and-tier-a.md.
  Record results to the paths in the brief and push when done. Part C needs
  Ryan at the box; stop and say so when you reach it.
  ```

- The worker reports by pushing files. When it says it has pushed, run
  `git pull` here and read `docs/results/NN-*.md` and `bench/NN/`.
- The worker's `ListAgents` row is titled by its current session title,
  not `gx10-1-...`; the ref `[b39eb4]` is the stable part. Its replies
  arrive from a `bridge:session_...` address; reply to that `from` value.
- Push from the box works since 2026-09-04: `origin` is the SSH remote and
  a deploy key with write access is registered on the repo. The worker's
  permission classifier will not run `ssh-keygen` or change remotes, so
  key rotation is Ryan's step at the box.

## Git on this machine

- `git push` needs `GIT_TERMINAL_PROMPT=0` in the Bash tool (the credential
  manager cannot prompt without a TTY). `gh` is not installed.
- Ryan's global rule is no commits or pushes unless asked. He asked this
  session to coordinate, and that covered committing and pushing the
  handoff files. Confirm the same for the new session before pushing.
- Never commit secrets. Two are already tracked in the *RRRobot* repo
  (`robot/.env.cleanup-bak`, `workspace-engines/scripts/calendars.txt`);
  Ryan has been told to rotate and untrack them. Nothing secret is in
  this repo.

## Reviewing task 01 when it lands

Check, in this order, and write corrections into `DESIGN-SUMMARY.md` where
a measured number replaces a community one:

1. Part A: anything that differs from the spec in `DESIGN-SUMMARY.md`
   (memory, ports, Wi-Fi chipset and whether it supports AP mode; the AP
   answer matters for `REWRITE-PLAN.md` 3.2).
2. Part B: idle watts and temperature. Update section 5 runtime estimates
   if idle is not about 22 W.
3. Part C: the 28 V result decides the power station (TRAIL 300 DC if it
   boots and does not cap; Anker C300 on AC if not). Update section 5 and
   the memory file.
4. Part D: which vLLM build and flags worked on GB10. Note every workaround
   that turned out to be needed, and every one that did not.
5. Part E: the three priority runs. The conclusion sentence is what
   matters: does forwarding `priority` cut interactive TTFT under ambient
   load. This validates `REWRITE-PLAN.md` decision 8.

Then write task 02.

## Task 06, sketched

The head link (`REWRITE-PLAN.md` 3.2): H.264 tee branch on the Reachy,
RTP to the GX10, NVDEC, gaze round-trip latency, and whether the extra
branch wedges the shared camera pipeline. Needs the USB Ethernet adapter
Ryan is ordering and the Reachy powered on the desk.

## Open items Ryan owns

- Order a USB Ethernet adapter for the Reachy's USB-C host port and a
  depth camera for the base (OAK-D Pro or RealSense D455 class).
- Rotate the two tracked secrets in RRRobot.
- Buy a 140 W 28 V USB-C GaN adapter for Part C (still not run).
- `sudo usermod -aG docker ryan` on gx10-1, then a new login; unblocks the
  NGC container cross-check in task 02 Part G.
- Wall-meter readings: deferred, Ryan has no meter available (2026-09-04).
  The blanks in tasks 01 and 02 stay blank until one exists.
- Confirm by eye that the GX10 has two QSFP ports on the back panel.
- Plug the GX10's Ethernet into the LAN (`enP7s7` has had no carrier).
- The rrrobot app on the Reachy exits if Cortex on the Mac (10.0.0.26:18800)
  is unreachable, and its debug API never binds; the task 07 Part B probes
  of port 8765 are still unverified for that reason. It comes back in task 09
  when `REACHYD_URL` and `CORTEX_WS_URL` point at the GX10. The Wi-Fi 110 ms
  outlier was intermittent: a second sample maxed at 16 ms.
- Optional: `sudo nmcli` or the router, to run the no-network cold start.
- The old reachyd on the Mac (10.0.0.6) is still running and accepts the
  robot's body socket without a credential; consider stopping it once task
  10's tokens are in place. The robot's wide-face detection still polls it
  at 4 Hz until perception moves in Phase 4.
- Rotate the worker's `CLAUDE_CODE_MESSAGING_TOKEN`: during task 04 it was
  written into eight log files by an `export -p` dump and scrubbed before
  commit; nothing pushed contains it (grep of tree and history on the
  planning side agrees), but it was on disk and must be treated as exposed.
- Look up the four licences task 04 left blank before any adoption: NeMo
  toolkit, `nvidia/canary-1b-flash`, ONNX Runtime and sherpa-onnx with
  their model bundles, and CTranslate2.
- The GNOME remote-desktop session on gx10-1 held `gnome-shell` above
  400 % CPU for 14 hours through task 02; every absolute tok/s in tasks 01
  and 02 is depressed by an unknown amount. Ryan logged it out on
  2026-09-04 before task 03, and task 03's box was clean.
- Weigh a bare GX10 board against the cased unit (DESIGN-SUMMARY 9, item
  10). This gates the pair-on-robot option, which now has two frontier
  candidates on record (DESIGN-SUMMARY 6.3).
- No speech corpus is needed from Ryan: task 04's confirmation step uses
  VOiCES (CC BY 4.0) and SLURP (audio CC BY-NC 4.0, evaluation only).
- Ask Memory Express about sale inclusion for the GX10 (may be moot now).

## Things this session learned the hard way

- Ryan tracks the NVIDIA Spark forum closely and corrects stale numbers.
  Quote nothing about GB10 performance that is not in `docs/results/`.
- Do not re-propose a Mac or MLX. Do not propose Strix Halo or Thor.
- Pi-side VAD was tried and failed; everything on the Pi is a compromise.
  The Pi is a thin endpoint in the rewrite.
- Roon, Home Assistant, the briefing fetch and a full console are goals,
  not cruft. Earshot, the Claude CLI paths, macOS and Windows are the only
  non-goals.
- The Reachy looks at people and above-ground objects; the base's depth
  camera handles terrain. Never mix those roles.
