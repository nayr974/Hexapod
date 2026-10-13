# Task 158: the decision engine as a service, and three questions in shadow (gx10-2)

**Box:** gx10-2 (the service; the brain-side client and rows are brain code,
which gx10-2 builds; gx10-1 restarts). **Written:** 2026-10-13 by the planning
session on Ryan's word. **Results:** `docs/results/158-decision-engine-shadow.md`,
raw under `bench/158/gx10-2/`. **Order:** after the 157 push; before 152 unless
152's roster hop arrives from gx10-1 first (then that fix, then this).
**Design:** `docs/architecture/social-autonomy-design.md` 3.11 and the plan's
Phase H (H1 to H3 are this brief; H4 is the planning session's reading; H5 is
a later brief per question).

## Ryan's words (2026-10-13, verbatim)

> "that decision engine result sounds genuinely useful" ... "yes let's add the
> decision engine to the overall architecture and identify where it's usage
> belongs."

## Goal

Run d3-flash as a keyed service on the speech box, give the brain one client
with a budget and a counted fail-open, and ask it three questions IN SHADOW
beside the live path on Ryan's real turns, writing one row per decision with
the live path's answer beside it. Nothing consumes an answer. The reading
(H4) is the planning session's, from the rows, after a week of his turns.

## Constraints (every one applies to every agent this brief launches, and the brief says so)

- The watchdog and memory rule of brief 157 applies to the first live load of
  the unit: a detached `--user` watchdog that kills the server BY PID under a
  stated MemAvailable floor or pressure line, floor and line printed; the 1 Hz
  sampler across the load; MemAvailable read before. 12.5 GiB resident is
  results 157's figure for Q8_0; the four speech services keep serving.
- `systemd-run --user` does not inherit the shell's cwd: every unit and
  transient takes an ABSOLUTE path and `WorkingDirectory`, and its first log
  line is read before it is called started (CLAUDE.md, 2026-10-13).
- The service binds `${HEXAPOD_BIND_ADDR}:8020` and nothing else; it is keyed
  (401 without the key, 200 with; compared against Tier B's pair, never only
  "answers"); the key is placed in the gitignored env by the worker, never
  echoed, never in a message, never `source`d (read by systemd's
  EnvironmentFile and by the brain's parser).
- The brain's client has NO code default for the address: `BRAIN_DECISION_URL`
  is read from the env or the client refuses to construct, loudly (the
  dead-host default rule, 147 B.2).
- A fail-open WRITES A ROW: a timeout, a 5xx, a connect error or a malformed
  answer falls back to the live path AND writes `social.decision` with
  `fallback: true` and a reason kind, so the degradation has a count (the
  fail-open rule, task 147).
- No text of Ryan's and no robot reply in any row, log line or results file:
  the row carries the question kind, the option vocabulary, the probabilities,
  the chosen option, the live path's answer, `consumed: false`, the run or
  turn id, and the state's LENGTH in characters. The server's own log is at a
  level that logs no request bodies (verify by sending a known string and
  grepping the log for it, then delete that test line from nothing because it
  must not be there).
- Stop processes by PID from the unit; never `pkill`.
- A new row kind lands in BOTH `brain/row_keys.py` and `perception/row_keys.py`
  in the same commit (the duplicate pair held equal by test).
- Pre-existing tests are the second population: run the whole tree, and the
  shadow calls must add nothing to any test's wall time (the client is injected
  or disabled in every test helper by the live default, which is OFF).

## Steps

1. **The unit.** `deploy/gx10-2/decision-d3-flash.service`: `llama-server`
   from the pinned build results 157 names (`~/build/llama.cpp-d3/`, its tag
   and commit recorded again here), `ggml-org/vllm-d3-flash-GGUF` Q8_0 (NOT the
   Livesport GGUF; results 157's `pplx-decider` finding), `--host
   ${HEXAPOD_BIND_ADDR} --port 8020`, `-b`/`-ub` covering the longest state
   the brain will send (state the bound and assert it in the client), the API
   key flag in the bare `-e`-style form the Tier B unit uses so the value is
   forwarded and never written, `Restart=always`, `ExecStartPost` driving one
   real question through `/v1/systemone` and asserting a probability vector
   (not `/health`), installed by `systemctl --user link` (the way back is
   `link` then `enable --now`, four commands, in the header). Record
   `systemctl --user show` after the install. Update `deploy/gx10-2/
   models.lock` and `deploy/models.md` with the GGUF's sha256 and revision.
2. **First live load** under the watchdog; the 1 Hz record across it; the
   four speech endpoints read 401/200/404/404 before and after; MemAvailable
   before, at steady state, and the resident size.
3. **The client.** `brain/src/brain/decision/client.py`: `decide(state: str,
   questions: list[Question]) -> Decision | None` where each `Question` has a
   kind (a closed enum this module owns), a prompt string and 2 to 6 options;
   a 250 ms total budget; one connection reused; the address and key from the
   env with no default; `None` on any failure WITH the fallback row written by
   the caller's row helper. A dry run from the brain's box against the live
   service with the exact request shape production will send (gx10-1 runs it;
   the modality rule). Tests: the request body byte-compared to a fixture; a
   stub server returning each failure shape drives the `None` path and the row.
4. **The row.** `social.decision` on the `social` ledger source: `kind`,
   `options`, `probs`, `chosen`, `live_answer`, `consumed: false`, `fallback`,
   `fallback_reason`, `latency_ms`, `state_chars`, `turn_id` or `run_id`.
   `row_keys` in both modules. A reader helper that selects keys by name; a
   test that the row builder refuses a `state` or `text` key.
5. **Shadow D1, addressed.** On every final transcript of a `voice` turn, in
   parallel with the existing gate evaluation and never on its path: options
   `robot`, `room`, `other_person`, `self`; state = the transcript plus who is
   present (names or `stranger`), the conversation state from the scene row,
   and whether the robot spoke in the last 10 s. `live_answer` is the gate
   row's trace class (`floor:shadow:*` or `floor:classifier:ambient`).
6. **Shadow D2, response class.** Inside every response window the outcome
   writer already evaluates (design 3.6; `bid.py` / the outcome row), on the
   person's first utterance in the window: options `engaged`, `brush_off`,
   `unrelated`; state = the act kind and rung, and the utterance. `live_answer`
   is the writer's class (`positive`, `negative`, `none`) with the regex hit
   as a sibling flag.
7. **Shadow D3, worth it now.** Before every L4 job 1 call (words for a rung
   4 or 5): options `raise`, `hold`, `drop`; state = the agenda item's subject
   and origin (ours, not his), the openness, the conversation state, the time
   since his last turn. `live_answer` is filled AFTER the L4 call returns:
   `spoke`, `stay_silent`, `lower_rung`, `aborted`.
8. **Knobs.** One master `BRAIN_DECISION_SHADOW` (allowlist form, default OFF
   in code; ON in gx10-1's brain.env is gx10-1's step line) and nothing per
   question yet. With the knob off, no call is made and no row written (a
   test asserts zero rows and zero sockets on a seeded turn).
9. **Restart.** gx10-1 takes the brain restart on its step line (the pull is
   the publish; the four gates on the union first); the step line reads the
   first `social.decision` row of each kind as the publish's work, not the
   absence of errors.

## Measurements to record

- H1: the 1 Hz record across the load; resident size; the readiness barrier's
  first real answer; the four speech endpoints before and after.
- Per question, over the first evening of his turns: rows, fallbacks by
  reason, p50/p95 latency as the brain saw it, the distribution of `chosen`,
  the agreement with `live_answer` (D1 and D2) with the query that produced
  each count, and the state length distribution against the `-b` bound.
- The whole-tree receipt and the test-time assertion (no added wall time).

## Acceptance

- The service answers one real question with a probability vector that sums
  to 1 within 1e-3, bit-identical over 5 repeats; 401 without the key.
- Rows exist for all three kinds from his real turns, none carrying text (a
  reader over every row asserts the key set).
- Fallback count after the first hour: 0, or each one explained by kind.
- Nothing consumed: `consumed: false` on every row; the gate rows, outcome
  rows and L4 calls unchanged against the previous day's counts.
- The results file names what is untested (D4 to D9; the vision arm) and
  carries the H4 reading rule for the planning session: agreement and
  calibration per question against the store's outcome column, named per
  question in design 3.11.
