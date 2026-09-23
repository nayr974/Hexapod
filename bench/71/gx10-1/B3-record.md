# Task 71 B.3 — the frozen suite as regression control, and the blinded review

Taken 2026-09-23 11:39-11:47Z on gx10-1 (this box's own `date -u`). Protocol and
post-run amendment: `B3-manifest.md`. Raw: `B3-suite/`, `B3-analysis/`,
`B3-run.log`. Derived: `B3-compare.txt` (from `B3-compare.py`),
`B3-ambient-warm.txt`. **Not committed; left on disk for the session.**
This file is the bench record; the results file (`docs/results/71-clause-lookahead.md`,
which does not yet exist) is still owed.

---

## 0. The brief's premise is wrong, and this is the most useful thing here

The brief that ordered this run says the frozen suite is "the right guard" for
tonight's `15af28b4` publish — D.1 (the bare-promise cut in
`brain/src/brain/context/history.py`) and A.1/A.2 (`tool_deltas_seen`,
`tool_deltas_dropped`, `request1_finish_reason` on the `tool_loop` row, and the
new `turn_request` row). **It cannot guard any of them.** From the files:

- `run.py` POSTs to `BASE+'/v1/chat/completions'` (`run.py:88`) — the vLLM engine
  directly — and opens the brain's store `?mode=ro` (`run.py:10`). It never
  constructs `brain.turn.engine.RunEngine`, so it cannot emit a `tool_loop` or a
  `turn_request` row. Those are written from `brain/src/brain/turn/engine.py:505`
  and `:3210` onto fields declared at `brain/src/brain/turn/turns.py:285-298`.
- The prompt is a literal message list built in `suite.body` (`suite.py:51-65`)
  from the frozen `fixture.json`, handed to `brain.gateway.gateway._body`. It
  never passes through the folded history, so D.1 cannot reach it.
  `ContextAssembler` is imported by `suite.py` but used only in `build()`
  (`suite.py:45`), the fixture GENERATOR, which is frozen and was not re-run.
  `gateway/gateway.py` is not among the twenty files `15af28b4` touched
  (`git show --stat --format="" 15af28b4`).
- There is no socket, no attach, no TTS and no Pi in this harness, so "terminal
  delivery" in the robot's sense is not observable here at all (task 69 §5's own
  table says the same of the attach and TTS legs).

Measured confirmation over the run's own window
(`2026-09-23T11:39:11Z`..`11:42:00Z`):

    SELECT count(*) FROM runs WHERE ts>=? AND ts<=?                       -> 0
    ledger rows in the window                                             -> 14
      (perception.tick 3, perception.objects 1, perception.gist 3,
       brain.scheduler 4, mind.predict 1, model_gateway 2)
    of which event='tool_loop' or 'turn_request'                          -> 0

The suite contributed none of them. The reader was shown a window it MUST find
rows in before the zero was believed: the same unwrapping reader returns
**1 `tool_loop` row and 4 `turn_request` rows since the 11:01:32Z restart** and
**3,617 `tool_loop` rows all-time**, and the one post-restart `tool_loop` row
carries `tool_deltas_seen=3, tool_deltas_dropped=0,
request1_finish_reason='tool_calls'` while every pre-restart row carries NULL on
all three — A.1 is live and its fields appear exactly where the brief predicts.
That row is the 11:17:39.946Z turn of the `bench-73-d4-111722` session, written
by `brain.turn`, not by this suite.

    QUERY (trap-aware; `ts` is the COLUMN, and model_gateway rows are
    JSON-encoded strings needing one $ unwrap):
      SELECT count(*) FROM ledger WHERE ts>=?
        AND json_extract(coalesce(json_extract(json,'$'),json),'$.event')=?

**What the suite IS a control for**, and what is claimed below: the engine
process's answers to the nine frozen objective cases, its tool-call emission
over SSE, its cache trajectories and its per-leg timings — i.e. that nothing
done tonight moved the ENGINE or the frozen request path. That is a real and
narrower claim than the brief's, and it is the one made.

---

## 1. The run

Unit `hexapod-task71-b3.service`, transient `--user` service, own cgroup,
MemoryMax 768M, launched 11:39:11Z; gate passed all three clauses at 11:38:11Z
with both zeros shown windows they must find rows in (details in
`B3-manifest.md`). Label / nonce **`bench-71b3-54ebfa`**. Harness byte-identical
to task 69's (`run.py`, `suite.py`, `analyze.py` sha256 all match
`bench/69/gx10-1/suite/identity.json`). Engine: the SAME PROCESS as task 69's
baseline (container `ee687353b1c1`, StartedAt 2026-09-23T01:43:07.271874021Z,
SERVE 01:53:06.025521514Z, RestartCount 0).

**ABORTED at 62 of 144 POSTs**, 11:41:55.531Z, "ambient load at admission; no
retry". Cause and the decision not to retry: `B3-ambient-warm.txt` and
`B3-manifest.md`'s post-run amendment. In one line: the brain's own periodic
warm fires every ~120.6 s against tier a, the harness occupies the engine
continuously, so every warm arriving inside a run is a near-certain collision
and a 144-row run spans about three of them. The producer hold task 71 B.3 and
task 69 §4.4 both call for is **not optional**, and it is the step this agent's
brief forbids ("Do not restart the brain or the engine"). Recorded as blocked,
not substituted.

---

## 2. The comparison — what is comparable and what is not

Recomputed by `B3-compare.py` (sends nothing); whole output in `B3-compare.txt`.
Task 69's rows are restricted to numbers <= 62 so the two populations are the
same schedule positions.

### COMPARABLE
- **The engine.** Same container id, image id, StartedAt, SERVE line and
  RestartCount. Not "the same build" — the same process, same KV allocation,
  warm page cache. Nothing about the engine changed between the runs.
- **The harness and the fixture.** Byte-identical, canonical fixture sha
  asserted at startup.
- **The schedule.** Rows 1-62 are the same kinds and cases in the same order.
- **Terminal delivery and the tool path** — see §3.
- **The block grid**: `cached_tokens` alphabet is `[0, 9600, 12800, 16000,
  17600, 19200]` in BOTH runs, every value an exact multiple of 1,600
  (`[0,6,8,10,11,12]` whole blocks). Unchanged.

### NOT COMPARABLE, and why
- **Rows 63-144 do not exist here.** No `warm_probe` rows, no `generated` rows,
  and only 6 of 18 pairs. The whole warm-policy arm and the whole
  generated-history track are missing. Task 69's B.1 headline rows for
  `warm_probe` and `generated` have no counterpart.
- **Every prompt differs.** The namespace is deliberately fresh per run, so
  `prompt_sha256` and `body_sha256` are equal on **0 of 62** rows and every
  quality prompt is exactly **9 tokens longer** than task 69's
  (`bench-71b3-54ebfa` vs task 69's label). Decoding is temperature 0, but
  greedy decoding on a different prompt is a different sample, so **per-row text
  equality is not expected and its absence is not a regression**: texts differ on
  4 of the 9 quality rows (4, 6, 7, 9).
- **The timings are load-annotated, not strict.** Task 69 ran under a producer
  hold and every one of its rows was `[strict]`. This run ran with the brain and
  perception live; two rows carry exclusions and the live warm's prefix was being
  evicted underneath. Deltas of a few percent below are therefore **not evidence
  about the engine**:

      pending->first token, 1,375 uncached   69: 868.3 (874.8; 13/13)   71: 822.8 (935.5; 13/13)   -5.2%
      pending->first token, 2,975 uncached   69: 1660.4 (1669.0; 13/13) 71: 1673.9 (1778.9; 13/13) +0.8%
      pending->first token, 9,375 uncached   69: 4645.8 (4878.7; 14/14) 71: 4866.2 (4962.6; 13/14) +4.7%
      TTFT, quality rows                     69: 1109.8 (9466.6; 9/9)   71: 915.4 (9686.7; 8/9)   -17.5%
      TTFT, budget rows                      69: 863.3 (875.8; 13/13)   71: 834.3 (971.3; 13/13)   -3.4%
      decode tok/s (>=8 completion tokens)   69: p50 25.37 (min 23.91)  71: p50 23.69 (min 23.08)

  Each cell is `p50 (worst; kept/attempted)`. The only honest reading is that
  nothing moved by an order of magnitude; the sign and size of a 5 % difference
  here belongs to the ambient warm, not to the publish.
- **Pair-level.** 6 of 6 `budget-p1` pairs excluded for "warm did not
  demonstrate stability", the same single reason and the same 100 % rate as task
  69's 12 of 12. Consistent, but 6 pairs is not 18.

---

## 3. The verdict the brief asked for

### Is the TOOL LOOP unchanged?

**The brain's tool loop is NOT tested by this suite at all** (§0). What is
tested is the engine's tool-call emission over SSE, and on that the answer is
yes, argument for argument:

    69 row8 case=tool finish=tool_calls pass=True
       tools=[{"id":"chatcmpl-tool-93464c0c8f7fb789","type":"function",
               "function":{"name":"lookup_project","arguments":"{\"project_id\": \"CEDAR-01\"}"}}]
    71 row8 case=tool finish=tool_calls pass=True
       tools=[{"id":"chatcmpl-tool-87eae5ef53fa5b37","type":"function",
               "function":{"name":"lookup_project","arguments":"{\"project_id\": \"CEDAR-01\"}"}}]

Same function, same arguments, same `finish_reason`, same `objective_pass`; only
the engine-assigned call id differs, which is per-request by construction.

**The new `tool_loop` fields being present where they were not is EXPECTED and
is NOT a regression.** Verified directly (§0): every `tool_loop` row before
11:01:32Z carries NULL on all three; the one row after carries
`tool_deltas_seen=3, tool_deltas_dropped=0, request1_finish_reason='tool_calls'`.
That is A.1 working. It is also the reason this suite is the wrong instrument:
the field appears on a row the suite cannot write.

### Is TERMINAL DELIVERY unchanged?

On what this harness can see — the SSE stream's termination — **yes, and the two
runs are identical on every column**:

    69:   done=True 62/62   finish {'stop':21,'tool_calls':1,'length':40}
          usage present 62/62   'incomplete completion' 0   'empty stream' 0
    71B3: done=True 62/62   finish {'stop':21,'tool_calls':1,'length':40}
          usage present 62/62   'incomplete completion' 0   'empty stream' 0

Every stream reached `[DONE]`, every stream carried a usage block, every
finish_reason matched position for position. Terminal delivery in the robot's
sense — attach, frames, the socket, `audio.end` — is not observable here and no
claim is made about it.

### The one objective flip, named rather than buried

Row 9, `tool_result`, passed in task 69 and **failed** here. The content is
right; the form is not:

    69: {"project_id":"CEDAR-01","status":"ready for survey"}
    71: ```json\n{"project_id":"CEDAR-01","status":"ready for survey"}\n```

`suite.objective()` runs `strict_json()` over the whole returned text, so the
fence fails the parse regardless of the object inside. Objective verdicts over
rows 1-62: **69 = quality 9 pass; 71 = quality 8 pass, 1 fail**, budget 13 pass
in both, warm 40 not scored in both. This is n = 1 on a prompt that differs from
task 69's by 9 tokens under greedy decoding, so it is reported as a difference
in the sample, not as a regression — and it is not reachable by D.1 or A.1/A.2
in any case (§0).

---

## 4. The blinded review, as task 69 B.3 defines it

Done by a reviewer that had read nothing of this run. It read
`B3-analysis/blind.json` and the shared frozen fixture context
(`bench/60/gx10-1/fixture.json`, `MANIFEST.md`, `suite.py`, and `run.py:170-190`
for the three fixed generated prompts), and declined `blind-key.json`,
`summary.json`, `rows.json`, `run.log`, everything under `bench/69/gx10-1/` and
`bench/71/gx10-1/`, and `docs/results/69-performance-baseline.md`. It also
declined task 60's own `blinded-review.json`, `blinded-review-mapping.json`,
`blind.py`, `engine-comparison.json`, `baseline/` and `current/` on its own
initiative as the same shape of anchor.

**Bundle: 22 entries, 22 unique ids, 4,054 bytes. `generated` entries: 0.**

**THE RATED SET IS EMPTY.** The frozen rubric covers only the generated-history
track (MANIFEST: "Exact JSON objective subset is scored separately… Generated-
history text receives review, not JSON score"; fixture deviation 4: "personality
is reviewed only in generated-history track"). The run aborted at row 62 and the
generated track is rows 142-144, so there is nothing the rubric may score. The
reviewer said so plainly and **refused to substitute the objective rows to have
something to score**, which is the right call and is recorded as the outcome:
**task 71 B.3 produces no rubric evidence.** All 22 entries are listed as not
rated, by scenario: reasoning 14, and one each of correction, documents,
long_recall, reference, remember, tool, tool_result, unknown.

Why 22 and not 62: `analyze.py:28` bundles only the kinds
`quality/generated/budget/warm_probe`, and the 62 rows are quality 9, budget 13,
warm 40. 9 + 13 = 22. The reviewer flagged that it could not establish this and
did not look; it is recorded here now that it is unblinded.

**The independent corroboration, found while blinded.** Exactly as task 69's
reviewer independently found row 139, this one flagged digest `b581460b8a3a` to
whoever runs the objective scorer: correct content wrapped in a markdown fence,
which `strict_json` cannot parse. Unblinded through `B3-analysis/blind-key.json`:

    b581460b8a3a -> row 9   kind=quality  case=tool_result  objective_pass=False

**It is the only objective failure in the whole 62-row run, identified from its
text alone by a reader who did not know it had failed** — §3's flip, found
twice by two routes.

**A counter-flag it also raised, which matters more than it looks.** Digest
`180f32d966d9` (`reasoning`, `continuation: true`) has answer text
` 75, "unit": "sample units"}`, which looks truncated and is not: `objective()`
prepends `{"available":` when `continuation` is set. Unblinded it is row 61,
`objective_pass=True`. A scorer reading `answer` alone would hand-fail it.

**Two blinding defects in the harness, found by the reviewer, worth fixing
before the next bundle.** (a) The bundle carries the engine-assigned tool-call
id `chatcmpl-tool-87eae5ef53fa5b37` in the `tool` entry's `tools`; the scrub
leaves it in. (b) Worse, and found on unblinding: the digest is
`sha256(text + str(number))[:12]` (`analyze.py:29`), so any row whose text and
row number are equal across two runs gets the SAME digest. The `tool` entry is
`2c624232cdd2` in **both** task 69's bundle and this one (its text is empty and
its number is 8 in both), so a reviewer who has seen one arm's bundle can join
to another's by digest alone. Neither defect affected this review, whose rated
set was empty.
