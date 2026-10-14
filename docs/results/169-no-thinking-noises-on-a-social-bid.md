# Results 169: no thinking noises on the robot's own social bid

Box: gx10-2. Brief: `docs/tasks/169-no-thinking-noises-on-a-social-bid.md`.
Step 1 measured on gx10-1 (the only box with a store) from queries written
here; steps 2 and 3 built and driven here.

**Provenance is marked on every figure in this file.** `(measured here)` is
gx10-2's own run; `(gx10-1, measured there)` is a number returned by the box
that holds `hexapod.db`; `(from the record)` is a citation. gx10-2 has no
store and never will: a copy would put Ryan's transcripts on a second machine.

## 0. Ryan's words, and the two things in them

> "When the robot gets a social bid, it makes 'thinking noises' for a
> relatively long period, like 10-15s. If unavoidable, I'd rather the robot
> not make the thinking beeps on a internal social bid"

A **ruling** (no beeps on a bid, whatever the latency) and a **measurement he
made with his ears** (10 to 15 s). Both are now answered, and his ears were
right to the second.

## 1. The wait: it is the engine's prefill on a cold prefix, 7.1x his own turns

Population: ledger `turn_admitted` with `json_extract(json,'$.trigger') =
'proactive'` since 2026-10-05. **89 rows at 02:4xZ and rising** — the robot is
live, so this denominator grows while it is read, and it is quoted with its
instant rather than baked into a label (it was 88 at 02:28Z).

Two selectors were discarded first, both of which would have returned a
plausible number: `runs.gate='gates:not-voice'` (which `gates.py:1434` sets for
ANY non-voice trigger, pooling proactive with presence and web) and
`social.submit`'s own `run_id` (what the social layer SUBMITTED, a different
population from what was ADMITTED). Neither `runs` nor `turns` has a trigger
column at all (gx10-1, measured there).

### The comparison, which is the finding (gx10-1, measured there)

| arm | n | prompt_mean | cached_mean | uncached_mean | cached_frac | ttft_ms mean | ttft_ms max |
|---|---|---|---|---|---|---|---|
| social (proactive) | 89 | 19,657 | 13,127 | **6,529** | **0.6625** | **5,751.4** | **14,846** |
| his voice turns | 191 | 23,286 | 22,734 | 552 | 0.9744 | 812.0 | 3,817 |

**His turns run 97.4 % cached and answer in 812 ms. The robot's own bids run
66.3 % cached and take 5,751 ms — 7.1x slower on a prompt 3,629 tokens
SMALLER.** 6,529 uncached tokens against 552. That is a cold prefix and it is
not subtle.

### And the wait is entirely the engine's, in BOTH populations

| arm | ack -> first delta | ttft_ms |
|---|---|---|
| social | 5.748 s mean, 14.846 s max | 5,751.4 mean, 14,846 max |
| voice | 0.811 s mean, 3.816 s max | 810.7 mean, 3,817 max |

Ack-to-delta and `ttft_ms` are **the same quantity to three digits on both
arms**. So there is no brain-side hold anywhere in this: the wait is prefill,
and only the cached fraction differs between a bid and a turn.

### The distribution, which is why no mean was reported alone (gx10-1, measured there)

| band | n | lo | hi |
|---|---|---|---|
| 1–3 s | 18 | 2.04 | 2.77 |
| 3–6 s | 24 | 3.13 | 4.96 |
| 6–10 s | 2 | 9.22 | 9.75 |
| **10–20 s — his report** | **17** | **10.12** | **14.85** |
| never streamed | 28 | — | — |

**17 of 89 bids land inside the band he described.** The mean of 5.748 s would
have read as "a bit slow"; the distribution is two populations and he was
describing the upper one. A mean over a bimodal wait is the 0.5-a-minute fault.

### The three candidates the brief named, ruled out by the columns

* **Tier A busy at the submit**: 1 of 89 (gx10-1, measured there). Explains one bid.
* **The first clause's hold**: on the proactive arm only, it releases on an
  **event** every time and averages 193 ms box-wide, 4.05 s worst, `poll` 0 of
  325 (gx10-1, measured there). Not seconds.
* **The decision call (D3)**: `latency_ms` is non-null on **6 of 116** decision
  rows, because 110 are fallbacks with no live call to time (gx10-1, measured
  there). If the engine answers 6 times in 116, the decision call is not what
  makes a bid slow. The six live readings are 104 / 103 / 117 / 106 ms and two
  others — a consistency control, not a population for a quantile.

### THE 28 NEVER-STREAMED ARE OUR OWN OUTAGES, NOT LOST BIDS

The split `final_state` makes possible (gx10-1's catch: the column was computed
in the `legs` CTE and then not selected, so it was dropped one line before the
output) reads **0 silent, 0 aborted, 28 ERROR, every one `TierUnavailable`**
(gx10-1, measured there). By day: 27 on 2026-10-13, 1 on 2026-10-14, none at
all on 10-05 through 10-12. 13 of the 28 are provably inside receipt windows
gx10-1 can name; the other 15 cluster — five in 45 minutes, then five in 44
minutes — which is the signature of an engine deliberately stopped for a gate
run, not of random loss.

**"31 % of the robot's social bids are lost" would have been a false finding
about the robot**, and it was withdrawn by its author within the hour. There is
no evidence of a defect in the bid path. Every one of the 28 is us.

### Where a slope is NOT claimed (gx10-1, measured there)

| uncached band | n | ttft_ms mean | lo | hi |
|---|---|---|---|---|
| under 1k | 1 | 14,359 | 14,359 | 14,359 |
| 1k–3.2k | 17 | 4,012 | 2,036 | 10,528 |
| 3.2k–6.4k | 16 | 3,568 | 3,133 | 4,236 |
| 6.4k–12.8k | 1 | 4,964 | 4,964 | 4,964 |
| over 12.8k | 9 | 11,650 | 10,124 | 14,846 |
| no token counts | 45 | 5,964 | 2,329 | 13,997 |

**It is not monotonic**: the 3.2k–6.4k band is FASTER than the 1k–3.2k band
despite more uncached tokens, and the single slowest reading in the table sits
in the *under 1k* band. And **45 of 89 runs carry no token counts at all** (52
of 191 on the voice arm), sitting at essentially the overall mean, so they are
not a dismissible tail. The high band supports the mechanism; the middle does
not. Between-arm evidence and within-arm dose-response are different claims and
only the first is strong here, so (a) is the finding and (a2) is recorded as
"consistent at the high end, non-monotonic in the middle, half the arm
unmeasured".

### Method notes that are load-bearing

* **`julianday()` parses our `Z`-suffixed fractional stamps** (gx10-1,
  pre-flighted). Had it returned NULL, every `wait_s` would have been NULL and
  the whole distribution above would have read "never streamed: 89" — a
  confident, completely wrong finding with no error anywhere. That query's
  correctness rests on a stamp format neither box chose.
* **The queries were handed over unrun and three of them were broken.** See
  section 4; `bench/169/dry_run_queries.py` is the repair.
* Bench sessions are excluded by `session_id` before anything is counted, and
  his turns are `source IN ('voice','web')` — `social` rows are the robot's own
  and carry `role='user'` too.

## 2. The ruling, built: the filler is not armed for a social bid

`brain/src/brain/body/sfx.py`. The filler arms on `user_message_ack` and loops
the `ambient` bank after `THINKING_DELAY_S = 1.0` until the first reply delta,
so a 5.75 s mean wait is **4.75 s of beeping on average and 13.85 s at worst**.

**The seam is the `user_message` frame, and the choice was made by reading
rather than assuming.** The ack carries `run_id` and nothing that classifies
the turn (asserted against `frames.user_message_ack`'s own output, so if the
ack ever gains a trigger the test goes red and the suppression can move to
`_arm`, which is the simpler design). `frames.user_message` is the only frame
carrying `trigger` (contract 4.2), and the engine emits it **synchronously on
the same broadcast immediately after the ack** — adjacent statements in one
function, pinned on the AST, so the armed window is zero-length against a 1.0 s
delay. `_arm` stays at the ack because its cancel-and-replace stops a previous
turn's loop.

**THE COMPARISON IS THE ONE TRIGGER, NEVER THE COMPLEMENT OF
`person_triggers()`.** That set is voice+web, so its complement is every
robot-initiated turn: the arrival greeting, the name-ask, the inner voice and
its two delivery kinds. Ryan ruled on the social bid. Five parametrized arms
assert those five KEEP their filler, and they are what goes red if this is ever
"simplified" to `not _person_spoke(frame)` — which reads like the same thing
and silences five sounds nobody discussed.

The new counter is `social_silent`, **not** a reuse of
`cancelled_before_sound`, which means "the reply beat the delay" — the design
working. This means "there was no wait to fill". One name for both would hide
whether the robot is fast or quiet. It reads on
`/health.body.sfx.social_silent`; nested inside a declared block, so
`row_keys.HEALTH_WRITES` (asserted EQUAL to the top-level keys) needs no change.

**The one fail-open, named and pinned.** The trigger frame sits behind
`if run.turn.text:` in the engine. A social bid's text is the DIRECTIVE, so it
is non-empty by construction — and a future change moving the directive into
`system_context` would emit no trigger frame, run no suppression, and restore
the beeps silently on the one population this task exists for. A test drives
`submit.remark_turn()` and asserts its text is non-empty, its trigger is
`SOCIAL_TRIGGER` and its `via` is None.

### Driven red on the pre-fix source (measured here)

`bench/152/reverse_apply.py social_filler` reverse-applies the two-line call
and runs three of the new tests:

```
--- baseline: 3 test(s) on the unmodified tree
    baseline green
--- reverse-applied: exit 1, 3 anchored FAILED line(s)
    FAILED test_A_SOCIAL_BID_MAKES_NO_THINKING_NOISE
    FAILED test_A_BID_THAT_STAYS_SILENT_MAKES_NO_SOUND_AT_ALL
    FAILED test_THE_SUPPRESSION_IS_NOT_COUNTED_AS_A_CANCEL_BEFORE_SOUND
    | E  AssertionError: the robot made thinking noises on its own bid
    | E  Left contains one more item: {'type': 'sfx', 'bank': 'ambient', ...}
    restored: bytes match the snapshot and `git diff` is unchanged
```

The failure is the live defect itself — an `ambient` frame on the wire for a
bid — not a mutant of the fix. The anchor's uniqueness is asserted before the
write, because `_suppress_social` appears twice in the file and `_is_social_bid`
three times, so a one-line anchor would have been the four-identical-sites
shape task 134 paid for.

## 3. A silent bid stays silent — and this needed NO code

**A finding rather than a shortcut.** `engine.py:_terminal_for` holds the
decline sentinel at `seq == 0` ("a run that emitted anything can never end
SILENT"), so a bid that takes the directive's last clause terminates SILENT
with **zero deltas**. There is therefore no first word for task 143 item 5's
chirp to fire at, and the `run_state` arm drops the promise and counts it
`ack_dropped_unspoken`. With section 2's change the filler is not armed either.

So the arms here ASSERT the property instead of rebuilding it, and the decisive
one drives the whole frame sequence a silent bid really produces and asserts
**the sink is empty** — not merely that the filler is absent, because a chirp
is also a sound and "no sound at all" is what was asked for. A second arm
asserts that a bid which DOES speak still chirps at its first word, so a
suppression implemented by dropping the promise would go red.

`tests/rules/test_social_bid_is_silent.py`, 17 tests, 0 anchored FAILED
(measured here).

## 4. My own faults in this task

* **I handed gx10-1 a query file I had never run.** Its two key-list queries
  died on its terminal with `ambiguous column name: json`. gx10-1 holds the only
  store, so every syntax error of mine is a round trip through another session —
  the one kind of file where "a script published unrun is a claim" is paid for
  entirely by someone else. `bench/169/dry_run_queries.py` now builds a
  synthetic store (seven planted rows, no transcript) and drives every
  statement; it found **three** faults, each hidden behind the one before:
  the ambiguous column; then `malformed JSON`, because a comma join evaluates
  `json_each` over rows the WHERE has not filtered (fixed with gx10-1's own
  proven form rather than a third guess); then `malformed JSON` again from
  `json_type(j.value)`, which raises on every STRING key because `j.value`
  hands back bare text — **`json_each` already publishes `type` as a column, so
  the question needed no function at all.** That last one is this file's own
  header warning about unread key lists, committed inside the header's query.
* **My checker was blind.** A `grep -iE "error"` over the harness output
  reported STILL FAILING on a clean run, because it matched the column name
  `unstreamed_error` that the same edit had just added. Anchored on sqlite3's
  `^Runtime error|^Parse error` now, with the statement count printed before the
  verdict so a file with no statements cannot pass quietly. A pattern wider than
  its subject, inside the instrument built to catch patterns wider than their
  subjects.
* **(e) was box-wide and read as a social figure.** The query filtered on the
  event and the window only, so its 325 rows are every run on the box including
  Ryan's voice turns. gx10-1 caught it. Split into a proactive arm and a
  labelled CONTROL.
* **I applied the key-list rule to the JSON surfaces and not to the two
  TABLES.** Sections 1 and 2 name six `runs`/`turns` columns nobody had
  verified; they exist, but by luck rather than method. Section 0c now runs
  `pragma_table_info` on both.
* **`tail` CANNOT READ A PYTEST VERDICT IN THIS TREE.** Checking my own test
  file I ran `pytest … | tail -3` and `| grep -cE "^(FAILED|ERROR) "` and got
  "0" four times, which is true and says nothing about how many tests RAN: this
  repo's conftest prints its tokenizer line AFTER pytest's summary, so the
  `N passed` line is not in the tail at all, and two attempts to count
  collected ids (`grep -c "::"`, then `grep -cE "^ *<Function"`) each returned
  a confident 0 from output that does not carry that shape. The honest read is
  `grep -oE '^[0-9]+ passed'`, and the number is **17 in this file, 39 in
  `test_body_sfx.py`, and 56 for the pair — exactly additive**, which is also
  the check that my importing helpers from another test module does not collect
  it twice. Both orders run clean. This is the `tail -3` / `tail -8` family
  CLAUDE.md already records, committed twice in one task by the person quoting
  it, and the fix is the same each time: assert on the RESULT, print the
  denominator.
* **The first `_person_spoke`-adjacent test I wrote failed for a reason the
  module never promised**: my hostile frame raised on `frame.get("type")` at the
  top of `_observe`, which has no guard and claims none. Widening a real except
  to satisfy it would have been the wrong repair; the fixture was narrowed to
  break exactly the field `_is_social_bid` reads.

## 5. Step 4: the fixable cause, named and NOT folded in here

The wait is prefill on a prompt that diverges from the sealed prefix. That is a
cause outside this task's subject and it is written up as its own item, with its
figure, in `docs/rules/turn-latency-invariants.md` in this same push — that
file's own rule. What is NOT established: **why** the divergence begins where it
does. 13,127 cached of 19,657 means the two prompts part company about two
thirds of the way in, which at this engine's 3,184-token block is roughly two
blocks recomputed; the construction difference that causes it has not been read,
and this file does not guess at one. Reading the two prompts side by side is the
next step and it belongs to whoever takes that item.

A 10 s wait on a bid that ends in silence is also a 10 s hold on the engine's
priority queue, which is the second reason the figure belongs in that file.

## 6. What this does not claim

* Nothing here ran on the robot. The suppression is asserted on the frames the
  brain BUILDS and on the engine's statement order; `social_silent` stays 0
  until the publishing restart (gx10-1's) and the first social bid after it. The
  step line reads that counter rather than "0 ERROR in the first minute", which
  a fail-open path would satisfy while doing nothing.
* The `live` tests are out of scope of any receipt by count, not by passing: the
  marker is deselected by nothing and the receipt stops Tier A before its gates.
* Step 1's figures are gx10-1's. gx10-2 wrote the queries and the traps and
  verified they RUN; it has not seen a row of the store and cannot check a
  figure against it.

## 7. The receipt

`gates169`, a transient `--user` unit with an ABSOLUTE path and
`WorkingDirectory=/home/ryan/repos/Hexapod`, its first log line read before it
was called started.

| | |
|---|---|
| window | 2026-10-14T03:38:35Z → 04:33:44Z (measured here) |
| tree | `e00915483a05016c5b7caf75e3e46d265b1b47c9`, HEAD `1864e56f`, dirty 0 |
| verdict | `sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0` |
| test | 8,449 passed, 24 skipped, 2 deselected, 1 xfailed |
| test-orders | 8,449 × 3 orders, anchored-FAILED 0, anchored-ERROR 0 |
| test-clock | its own `--check` verdict, "the 5 known artefacts and nothing else", at +30, +180, +400 |
| census | `foreign=0` at all ten gate boundaries |
| nvrm | 0 in-window against 1,531 since boot by the SAME `--since` form — the non-zero control saying the bound works |

Landed `f9da05fd` at 04:34Z, asserted by `merge-base --is-ancestor` after a
fetch and by `%cI`, never by the push command's exit.

### The collected count reconciles exactly, and only same-box

```
8,425   my own gates167b on THIS box
   +7   gx10-1's net new test defs in 2d9bf636..93fc80f2 under tests/
        (7 added, 0 removed, counted off the diff)
  +17   mine (tests/rules/test_social_bid_is_silent.py)
-----
8,449   measured by the test gate
```

Nothing silently dropped — **but the middle term was counted with the WRONG
NOUN and agreed only because of what is in that range.** `+7` is a count of
added `def test_` lines off the diff, and the subject is COLLECTED TESTS, which
differ whenever a `@pytest.mark.parametrize` arrives: one def can be two tests.
Checked afterwards: no parametrize is added anywhere under `tests/` in
`2d9bf636..93fc80f2`, and all seven defs are plain, so 7 defs really were 7
tests here. **The chain is therefore right by the data and not by the method**,
and the method is `pytest --collect-only`, which answers "how many tests" in
one call — the same rule, and the same reach for a grep, as §4's union_check
entry. gx10-1 found this in its own count in the same hour (its 14 defs plus
one parametrized def's second case = 15, closing its 8,415 → 8,430 prediction
exactly) and the finding transfers to this table unchanged: an arithmetic that
comes out exact is the weakest place to notice that it measured the wrong
quantity.

**The CROSS-box arithmetic does not close and was not
forced**: gx10-1 measured 8,430 on its box, and 8,430 + 3 (my box collects
three more cases of `test_align_head_candidate.py`'s glob parametrize — 4 Qwen
tokenizers here against 1 there) + 17 = 8,450 against the measured 8,449, off
by one. CLAUDE.md's glob rule says the two boxes' sums are not a series,
because that coverage is a function of disk state which is not versioned and
moves under any operational act. The same-box reconciliation is the instrument;
quoting the +3 as if it closed the gap would manufacture agreement between two
numbers that are not comparable. The check happened at all only because gx10-1
predicts its count and records the off-by-one rather than rounding it.

### A fault of mine in the hour the rule against it landed

Three planning-session docs commits arrived mid-receipt (`aec3022c`,
`eabc630f`, `0e1d179e`; CLAUDE.md and the handoff only). To decide whether they
voided the receipt I checked by hand whether any test READS `CLAUDE.md` —
reading all three hits in `tests/test_union_check.py` and finding every one
inside a string-literal FIXTURE passed to `uc.py_read_hits` rather than a
runtime read. Correct, and entirely redundant: `tools/union_check.py` exists to
answer exactly that question and answers it in one call (0 read dependencies
over 338 scanned files).

So I retyped a check the tree already answers, in the same hour
**`aec3022c`** landed the rule against doing it — "A CHECK A TRACKED TOOL CAN
ALREADY ANSWER IS NOT RETYPED" — whose evidence list cites three of my own
faults from this task. Nothing was lost but time, because the hand reading
agreed. The order was wrong: the tool's verdict is what goes in the record, and
a hand reading is for when that verdict is surprising.

### What the green does NOT cover

* The 11 `live` tests are OUT OF SCOPE BY COUNT, not by passing: the marker is
  deselected by nothing and the receipt stops Tier A before its gates.
* **Nothing in this receipt ran on the robot.** Every assertion is about the
  frames this tree builds and the engine's own statement order.
  `social_silent` stays 0 until the publishing restart (gx10-1's) and the first
  social bid after it, which is why the step line reads that counter rather
  than "0 ERROR in the first minute" — a fail-open path satisfies the second
  and not the first.
