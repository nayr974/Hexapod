# Task 138: E3, L4 words with caps, and the Tier B bench of the interpretation job (code and tests on gx10-2; landed by gx10-1)

**Box:** gx10-2 builds; gx10-1 lands. **Written:** 2026-10-03T03:2xZ by the
planning session. **Results:** `docs/results/138-l4-words-with-caps.md`; raw
under `bench/138/`. **Package:** plan E3 (`docs/architecture/social-autonomy-plan.md`
section "E3. L4 words with caps"), design 3.8 and 3.9. Depends on E2 (137, on
origin at 83c7e0f8) and E1.1 (gx10-2, 32bf8ac7, pushing after gx10-1's union).

## The plan's citation is stale; read these instead

The plan names `mind_loop/propose.py`. No such file exists. The proposer lives
in `brain/src/brain/mind_loop/deliver.py` (`proposer_turn` at about :636,
`parse_output` :276, `pick` :470, `deliver_turn` :673, the spool at :398-448)
and `loop.py` (`run_propose` about :596, the deliver job after it; `mind_propose`
and `mind_deliver` are the two ARMED jobs with no schedule). Every number here
is a locator read on 2026-10-03 and re-read before use (CLAUDE.md: a `file:line`
not read in this hour is a guess). `STAY_SILENT` is already the proposer
prompt's own decline token (`deliver.py:158, 175, 196, 203`); E3 reuses it,
never a second spelling.

## Build to design 3.8's three jobs, with these fixed points

- **`brain/src/brain/social/l4.py`:** three jobs, each with an HOURLY CAP that
  is DERIVED BY QUERY over the rows the job writes (design 3.5's rule: a
  refractory is derived by query over `social.act`, never a counter; a counter
  in memory survives no restart and a restart mid-hour must reload the hour
  from rows). The cap check is a SHUT/OPEN pair through the entry point, like
  E2's pre-checks, returning all checks with the first refusal named.
  1. **words** for a chosen rung 4 or 5: cap = the rung-4 refractory's rate
     (600 s, so 6 an hour); the call is Tier A through E2's submitter
     (`social/submit.py`: `submit`, `remark_turn`, `pre_checks`), because the
     remark is a turn of the robot's own conversation and needs its prefix;
     the model may answer `STAY_SILENT` (honoured: nothing submitted, a row
     with `reason=stay_silent`) or a LOWER RUNG (honoured: routed to
     `social/bid.py`'s rung vocabulary, `rung_for` the only vocabulary, a
     glance or `emotion curious` instead of words, the row saying so).
  2. **scene interpretation** on a confirmed activity change or a new object
     (cap 6 an hour): the call goes to Tier B (gx10-2's engine on
     192.168.200.2:8004, results 102; the ambient "LAN Qwen path",
     `loop.py:138-144`), at `AMBIENT_PRIORITY`, abortable, with NO frame in
     this task (the frame is F2's, under the gist row's never-stored rule);
     its input is the scene row and the opening row, never a transcript, and
     its output is a closed interpretation (a kind from a fixed list plus a
     one-line note that is OURS), written to a row that carries kind and
     lengths, never his words.
  3. **stream of thought** when idle and alone: unchanged (loom and reverie as
     today); E3 TOUCHES NOTHING there and the results say so.
- **Knobs, allowlist form, default off:** words under `BRAIN_SOCIAL_SPEECH`
  (E2's knob; words without the submitter are nothing, and the submitter
  without words speaks a fixed marker, so one knob governs both); the
  interpretation job under its own `BRAIN_SOCIAL_INTERPRET`, because it costs
  Tier B calls without speaking and is armed on its own measure. Every helper
  reads the live value (off); the knob-OFF arm is a TEST asserting the job
  list is unchanged (the D2 pattern, 21 jobs today).
- **Ryan's settings govern, as he ruled them, not as recommended** (RYAN-
  DECISIONS 26, his words 2026-09-30: "1. Warm ... 5. No cap"): the shared
  prior Beta(4, 4), rungs 4 and 5 cost 8 and 14 at D2's gate, NO daily cap;
  the hourly caps here are backstops on MODEL CALLS, never a daily budget on
  acting, and a cap hit is written as a row with its reason so the first week
  can read how often the backstop decided. Brief 137 said "cautious"; that was
  the recommendation, not his ruling, corrected in 137 on 2026-10-03.
- **Tests:** caps as SEQUENCES (six calls inside an hour admitted, the seventh
  refused with its row; the hour boundary crossed and the seventh admitted;
  a restart between the fifth and sixth reloads five from rows, not zero;
  rows seeded by calling the writer, stamps derived from `now`, never a
  literal a window reads); `STAY_SILENT` honoured (nothing reaches the
  submitter, the row says why); a lower-rung answer routes to `bid.py` (the
  act row carries the lower rung and the words job's id); the interpretation
  job never receives a transcript (a fixture carrying `turn_cut.partial`-shaped
  text in the store is NOT in the prompt; asserted by the prompt's key list);
  every new row key in BOTH row_keys modules in one commit; the mutation audit
  on a green baseline with anchor counts asserted 1; the whole-tree gates on
  a still tree, the receipt retaken on the union, the skipped replays named.
- **Privacy:** the words are the robot's own and may be recorded as lengths
  and kinds; the directive is ours and may be recorded verbatim behind the
  per-setter flag; the history the words render beside is HIS and never
  printed; the interpretation's note is ours; `brain.log` is read for counts.

## Rulings 2026-10-03 04:5xZ (gx10-2's questions)

- **The words job is ONE Tier A call (reading a):** E2's submitter puts the
  remark turn on the session and the run's reply IS the words; `STAY_SILENT`
  is parsed from that reply with `deliver.parse_output`'s own token and a
  silent run speaks nothing (the brain already persists `""`); a lower-rung
  answer is read from the same reply and routed to `bid.py`. The brief's
  "nothing submitted" is withdrawn: a second deliberation call would cost a
  Tier A call the brief never priced, while Ryan may be mid-sentence. The row
  records `stay_silent` from the run's own terminal.
- **Row keys:** the `social.l4` keys live in `brain/social/rows.py` beside
  `SUBMIT`; the two mirrored row_keys modules are untouched (nothing in
  perception reads them, 137's `SUBMIT` went the same way), so the mirror
  test is a control here, not a gate. The carried rule binds only when a key
  is added to a mirrored module.

- **D2's gate learns rungs 4 and 5 in THIS task (reading i, 2026-10-03
  05:0xZ):** `moment.Gate._refuse`'s `rung_not_built` set widens from 0-3 to
  0-5, the words job the only performer of 4 and 5, so the agenda's rung-4
  candidates reach it; shipping a job nothing can choose would be the third
  reader-less landing of the phase. WITH ONE CARRY-OVER STRUCK: the plan's
  "mute blocks rungs 4-5" does NOT come in with the widening. RYAN-DECISIONS
  27 ("muting should not silence speech") and 137's ruling make mute a
  stop-listening state with D2's 1800 s post-unmute damper and nothing more;
  a test drives a muted robot with a rung-4 candidate through the gate to the
  words job. Everything else about 4 and 5 at the gate is the existing
  machinery at costs 8 and 14.
- Noted from Part A: the cap ages rows against the job's OWN `ts` (epoch
  seconds it writes), never `ledger.ts`, which the store stamps from a clock
  the job was not given; the three invented scene keys were caught by reading
  the writer's module; the interpretation prompt carries counts and enums
  built by `l4.py`, never the scene row copied through.

## Part B: the Tier B bench of the interpretation job (gx10-2, its own box)

- **Question:** what one interpretation call costs on Tier B (call_ms p50,
  p90, max; completion tokens; parse failures), and whether the closed
  vocabulary survives the model's variance.
- **Shape:** the exact production request (the same body key for key,
  `chat_template_kwargs.enable_thinking: False`, CLAUDE.md's n = 1 lesson),
  on bench scene rows built by calling the scene writer (131's), interleaved
  with a DUPLICATE-INPUT control (the same bytes twice, nonadjacent), because
  a model-produced field is checked for reproducibility before any threshold
  consumes it (132's `interruptible`, 3 of 19). n: 40 distinct scenes and 20
  duplicate pairs, with the power line beside it (a kind that agrees with
  itself under 17 of 20 is read as unstable, the binomial bound stated).
- **Instruments:** gx10-2's own 1 Hz record across the run; `/metrics`
  scraped before and after on :8004; the per-request `_count` deltas kept
  only when each is exactly 1; the box's STT and TTS units untouched and
  named before the run (`systemctl --user show -p RequiredBy,BoundBy,ConsistsOf`).
  Expectation, cited not assumed: results 102's classifier on this engine read
  call_ms p50 370, p90 525, max 710; an interpretation call is longer and the
  figure is the measurement, not a pass mark.
- **Reading rule, written before the run:** the vocabulary is CONSUMED by
  anything only if the duplicate arm agrees with itself on at least 17 of 20;
  otherwise the kind is telemetry (the 135 ruling's shape) and E3 ships with
  the interpretation job writing rows nothing reads, said in the results.

## Ruled 2026-10-03 06:5xZ on Part B's result: the kind is TELEMETRY

The bench (fbebf677; 59 of 60 kept, call_ms p50 859 / p90 1131 / max 1346,
0 parse failures) passed the pre-registered 17 of 20 by degeneracy: 14 of 17
agreements both `unclear`, 3 of 6 informative firsts reproduced, every
disagreement a collapse to `unclear`. The rule stands as written and its
verdict is recorded; the CONSUMPTION decision is this ruling: the
interpretation kind is telemetry, consumed by nothing, and E3 ships saying so.
The degeneracy may be the prompt being honest (nothing in the count-and-enum
input separates `resting` from `settled in`), so design 3.8's vocabulary may be
wider than its evidence; which it is, the bench's synthetic scenes cannot say.
Added to the arming list below: the `unclear` share per hour on real scenes,
and agreement conditioned on an informative first answer. The next closed-
vocabulary rule carries both clauses before its run (CLAUDE.md).

## Landed 2026-10-03 07:25:54Z (gx10-2), and E3.1 opened

On origin, verified by merge-base after the push: e24f9877 (Part A: l4.py,
the caps, the gate at 0-5), e925dd64 (Part A's record, Part B's
pre-registration), 2ee1ecb1 (the bench and the degeneracy finding), 62b32834
(the receipt, the arming list). Receipt gates138 on tree a87bbead: lint 0,
test 0 (7,525 passed, 23 skipped), orders 0 x3, clock 0 x3. The hashes quoted
inside those commits' messages (9879e1e5, 321256f3, fbebf677) were rewritten
by the final rebase and resolve nowhere; the tree id is what was tested.

**E3.1 (gx10-2, next): the hand-off.** Nothing calls `l4.words`: the gate
chooses 4 and 5 and `bid.compose` returns no parts for them, so the words
path is complete and unreachable (results 138 s4a, the first untested rule).
The caller is ONE site, the moment's act path where D2's decision is handed
to `bid.compose` today: when the chosen rung is 4 or 5 and `BRAIN_SOCIAL_SPEECH`
is on, call `l4.words` (which runs E2's submitter) instead, and write the
`social.act` row with the words job's id and `delivered` from the run's
terminal; knob off, the decision is recorded as refused with `reason=
speech_off` and nothing else changes (the knob-off arm a TEST, the 21/22/22/23
job table unchanged). Test the SEQUENCE: opening, gate picks 4, words, the
submitter's fake engine answers, the act row; the same with `STAY_SILENT`
(row, nothing spoken); the same with `INSTEAD: 1` (routed to bid.compose at
rung 1); the same muted (reaches the words job). The telemetry marker on the
interpretation kind (135's shape) rides this commit. Results 138 s4a's first
untested rule is then struck, with the sequence test named.

**E3.1 CORRECTED 2026-10-03 07:2xZ (gx10-2's read): the site does not exist.**
`Gate.decide` has no production caller; `bid.compose` is called only inside
`bid.py` and `bid.initiate` only from `l4.py`'s INSTEAD route; the one live
path is C2's answer (`MomentTask._answer_openings` to `Answerer.answer`). The
initiate path was never built. RULED (c): E3.1 is the HAND-OFF FUNCTION only,
`social/perform` (a `Gate.decide` dict routed: rungs 0-3 to `bid.initiate`, 4
and 5 to `l4.words`, `speech_off` with the knob off, the `social.act` row with
the words job's id and `delivered` from the run's terminal), the four sequence
tests driving it directly, the telemetry marker riding it; results 138 s4a's
rule is NARROWED (the hand-off exists and is tested; nothing yet produces a
decision), never struck. The initiate path itself is brief 139.

## Measure at the arming (gx10-1, later, not this task)

L4 calls per hour per job against its cap; `stay_silent` share; lower-rung
reroutes; TTFT of Ryan's turns that collide with a words call (results 106's
collision instrument); a `/metrics` snapshot before the landing. Nothing
speaks until gx10-1 arms `BRAIN_SOCIAL_SPEECH` in its own announced restart,
after 135/136's knobs have their measures and the scene is armed.

## Not in scope

F (activities, music, the Glance frame), G, the Pi, any change to loom or
reverie, any daily cap.
