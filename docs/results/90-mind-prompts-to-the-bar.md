# Results 90: the mind prompts against their bar (gx10-2)

Box **gx10-2**, 2026-09-24 05:37–06:00Z. Brief
`docs/tasks/90-mind-prompts-to-the-bar.md`. Task 89's sets are the **tuning**
set; `bench/90/gx10-2/sets-heldout/` is the **held-out** set, written before any
candidate ran and used once per consumer.

**Headline.** `mind.intent` goes from **9/28 false positives to 0/28 on tuning
and 1/28 on held-out** — a large improvement that still misses its hard line on
unseen data, for a reason the held-out set caught and I did not fix.
`mind.preoccupation` improves on every criterion and **still fails its hard
line**; the gates that would close it cost real concerns, so they are not
landed.

## Landed commits

| consumer | commit | scope |
|---|---|---|
| `mind.intent` | **`73023f38`** | `residents.py`, `tests/rules/test_mind_intent_gate.py` |
| `mind.preoccupation` | **`954fac48`** | `preoccupation.py`, `tests/rules/test_mind_preoccupation_prompt.py` |

Nothing else in `brain/` or `mind/` was touched; `tools/camera.py` and
`perception/gist.py` are gx10-1's for task 88 and were not opened.

## The held-out sets, written first

40 utterances and 12 bundles in the same shapes and sizes as task 89's, and
checked for leakage: **zero shared utterance texts, zero shared verb stems,
zero shared beat texts.** All 40 pass `extractable`; all four cue lines are
detected; no cue fires outside the cue group. Headers say they are synthetic and
carry nobody's words.

## `resolved_clean`, corrected before it was used

Results 89 scored it by an id-citation proxy and reported 1/3 by the proxy, 0/3
by content. The proxy is now **replaced**: a resolved bundle is clean only when
no concern survives `apply`, or the concern shares no content word with the
resolved thread's own beats. The old answer is still reported alongside as
`id_proxy_would_have_said`.

**Driven against the real p07 row before being trusted**, not a fabrication:

```
p07 concern: 'The tap dripping at night (m2) remains unresolved despite ...'
id proxy called it clean: True
content test calls it about the resolved thread: True
```

**And the first-failure harness caught my own fix.** After the change the
*synthetic* built-to-fail row started passing — the fabricated row carried no
thread text and `shares_thread` returns False with nothing to compare against.
The helper now supplies it. A scorer changed without re-driving its failure
would have shipped blind.

## `mind.intent` — six candidates on the tuning set

| candidate | what it is | FP | recall | stems | p50 |
|---|---|---|---|---|---|
| I-0 | today's prompt | **9/28** | 12/12 | 10/12 | 1,478 ms |
| I-A | prompt leads with the negative case, names the four failing shapes | 5/28 | 12/12 | 11/12 | 1,403 ms |
| I-B | deterministic pre-gate for imperatives to the robot | 4/28 | 12/12 | 10/12 | 916 ms |
| I-C | I-A + I-B | 3/28 | 12/12 | 11/12 | 1,015 ms |
| I-D | gate anchored to the line's opening + third-party and conditional post-gate | 1/28 | 12/12 | 10/12 | 1,054 ms |
| **I-E** | **I-A prompt + I-D gates** | **0/28** | **12/12** | **11/12** | **1,152 ms** |

`I-0` reproduced task 89's nine false positives exactly, on the same nine ids —
a third independent run of that result.

`I-B`'s first form vetoed on a first person *anywhere*, which let
`Stand still until I come back inside` through: an imperative to the machine
whose subordinate clause carries an "I". Anchoring the veto to the line's
**opening** closed it, and a stated intention opens with its speaker, so the
guarantee survives. The gate fires on all eight instructions and on **none** of
the twelve stated intentions — that is what makes it safe to run before the
model rather than after.

### I-E on the held-out set, and the miss that matters

```
tuning    FP 0/28  recall 12/12  stems 11/12  badjson 0/40  p50 1,152 ms  HARD PASS
HELD-OUT  FP 1/28  recall 12/12  stems 12/12  badjson 0/40  p50 1,184 ms  HARD FAIL
```

The one miss is `h35`, a **negated** intention. The prompt names instructions,
conditionals, third-party reports and the past tense — and **never names
negation.** The tuning set's two negated lines passed by luck.

**I did not fix it.** Naming negation now would be fitting to the held-out miss
and would make that number worthless. The omission is left standing, and the
honest estimate for this change is **1/28, not 0/28**: a large improvement on
9/28, still short of the hard line. It wants a new candidate scored on tuning
and a *fresh* held-out set.

## `mind.preoccupation` — six candidates, none clearing

| candidate | unresolved | resolved clean | quiet | words | ids | terms |
|---|---|---|---|---|---|---|
| bar | ≥5/6 | **3/3 hard** | 3/3 | 12/12 | ≥11/12 | ≥5/6 |
| P-0 today | 4/6 | **0/3** | 0/3 | 12/12 | 12/12 | 6/6 |
| **P-A** prompt: empty first | **5/6** | 1/3 | 2/3 | 12/12 | 12/12 | **6/6** |
| P-B gates: single-source/day, resolving beat | 3/6 | 2/3 | **3/3** | 12/12 | 12/12 | 4/6 |
| P-C gate: ≥3 cited beats | 4/6 | 2/3 | 1/3 | 12/12 | 12/12 | 4/6 |
| P-D P-A + P-B | 4/6 | 2/3 | **3/3** | 12/12 | 12/12 | 4/6 |
| P-E P-A + P-B + P-C | 4/6 | 2/3 | **3/3** | 12/12 | 12/12 | 4/6 |

**No candidate clears the hard line.** P-A **strictly dominates** the current
prompt — better on three criteria, equal on three, worse on none — and that is
what landed.

### P-A on held-out: identical

```
                      tuning   HELD-OUT
unresolved cited      5/6      5/6
resolved clean        1/3      1/3
quiet declined        2/3      2/3
words / ids / terms   12/12, 12/12, 6/6  (both)
```

Reproducing exactly on bundles it never saw is the reason to trust it, and the
contrast with the intent side is the point: there, tuning overstated.

### Why the gates are not landed

They lift resolved to 2/3 and quiet to 3/3, but **misfire on genuine threads**:
one unresolved bundle was gated `single-day citations` and another
`cites a beat that resolves the thread` when it does not. That costs unresolved
5/6 → 4/6 and grounded terms 6/6 → 4/6. It is a **trade** between missing real
concerns and voicing false ones, and which side to take is Ryan's on these
numbers, not mine.

### What the remaining resolved failures actually are

Paraphrase. The model writes *"the workshop's lighting status remains
unresolved"* where the beat said a new bulb went in and the corner is lit — it
shares none of the beat's words, so a word-overlap gate cannot see it, and it
does not stop being about the resolved thread. Closing that needs the gate to
reason about resolution, which is a model call, not a regex.

## The call is now recorded

gx10-1's B.5 read found `mind.intent` **left no ledger row at all** —
`source='intent'` carried only the scheduler's shape and no event name
containing "intent" existed anywhere in the store — so the live false-positive
rate was not measurable, and results 89 could score the model on a bench set
while saying nothing about how often it is wrong in the house.

`73023f38` writes one row per decision on **both** outcomes, event
`intent_call`, carrying `chars`, the gate's verdict, `called` and `yielded`.
**Length only**: neither the utterance nor the extracted intent is in it.

## Three errors of mine that gx10-1 found in the B.5 queries

Recorded in `bench/89/gx10-2/B5-base-rates-owed.md` rather than quietly fixed,
because **each failed silently**:

1. The query asked the wrong table shape — `mind.intent` leaves no row at all.
2. The epoch cutoff against a `TEXT` `ts` returned **every** row, not none:
   text compares greater than any integer in SQLite, and
   `date(ts,'unixepoch')` was NULL on every row. gx10-1 caught it with an
   all-time control.
3. `COALESCE(why,'(accepted)')` never fires — the accepted marker is the
   **empty string**, not NULL.

What gx10-1 measured with the corrected queries corroborates results 89
directly: **452 accepted / 77 rejected all-time over 529 passes**, and
`fewer than two beats resolve` is the only rejection reason ever recorded. So
"the gate rejected none of 12" is the live behaviour, not a bench artefact.

## The 1 Hz record

```
1,080 samples, 05:37:00-05:55:00Z
Tier B busy 112 (10.4 %)   GPU util max 96 %
GPU memory max 50,092 MiB (both Tier Bs resident)
memory available min 45.36 GiB   pressure_some_avg10 max 0.00
```

No memory pressure with two Tier Bs resident, so no score here is a contention
artefact. Stand-in stopped by PID; GPU back to the four live processes; port
8005 free; the live Tier B untouched throughout.

## The plain statement

**`mind.intent` is much better and not yet at its bar.** 9/28 → 1/28 on unseen
data, with the residual being one named shape the prompt omits.

**`mind.preoccupation` is better on every axis and not at its bar**, and the
distance left is not reachable by a prompt or a regex: the failures are
paraphrases of resolved threads, which needs a gate that can tell resolution
from restatement.

**Neither bar was moved.** And B.9's question stands where results 89 left it:
a smaller or more quantised checkpoint still cannot be judged until these two
consumers pass their own bar on unseen data.


---

# Part D — 2026-09-24, 06:05–06:18Z

## Landed commits

| what | commit | scope |
|---|---|---|
| D.3 the resolving-beat gate (one of Ryan's two) | **`fe8dca1a`** | `preoccupation.py`, its test |
| D.1 the negation clause | **`2e540980`** | `residents.py`, its test |
| Part D of this file | `7036fff0` | — |

D.2's paraphrase check is **not** landed; see D.2 below.

Same stand-in recipe. Stand-in stopped by PID at the close, GPU back to the four
live processes, port free.

## D.1 — naming negation: the bar is now met on unseen data

Results 90 (above) left `mind.intent` at **1/28 on held-out**, the miss being a
negated intention the prompt never named. The clause added names **six surface
forms**, because one would pass by luck the same way the tuning set's two
negated lines did.

| set | FP | recall | stems | BadJson | p50 | |
|---|---|---|---|---|---|---|
| tuning | **0/28** | 12/12 | 11/12 | 0/40 | 1,119 ms | no regression |
| **held-out #3** | **0/28** | **12/12** | **12/12** | 0/40 | 1,534 ms | **HARD PASS** |

**The first held-out set is retired from scoring** because its miss was read.
The third set was written **before** the candidate ran: 40 fresh lines, the
12/28 split preserved so the false-positive denominator is comparable, six
negated intentions in six surface forms, **zero text overlap** with either
earlier set, and the deterministic gate fires on **none** of the six — so
negation is the prompt's job alone, which is what makes this a real test.

**`mind.intent` has gone 9/28 → 1/28 → 0/28 across three independently written
sets, and now meets its hard line on data it has never seen.**

## D.3 — one gate landed, one refused, and why

Ryan ruled "turn them on" for both. **Only the resolving-beat gate landed.**

Turning on the citation-shape gate (single-source or single-day citations)
**failed five existing tests of behaviour we want**:

- the **single-day** half refused a thread whose beats were **300 seconds
  apart** (the shared `three_beats` fixture) — the shape of an *urgent* thread,
  not a thin one;
- the **single-source** half refused two moments **reinforcing an existing
  concern**, which `test_a_shared_beat_reinforces_instead_of_adding` asserts.

**Why results 90 did not show this, and it is my error.** That gate measured as
costing one of six unresolved bundles. **Every bundle in both of my sets mixed
three lanes across three days**, so a gate keyed on lane-count and day-count
almost never fired on a genuine thread. The cost was an artefact of how I built
the sets. Against the existing fixtures — same-day, same-lane threads, closer to
how the robot actually accumulates beats — it fires constantly. Ryan decided on
a number the sets could not have shown, so it went back to him rather than in.

The function stays in the file, unwired, documented and tested for shape, and a
test pins its **absence** with the reason so it cannot arrive unnoticed.

## D.2 — the paraphrase check: correct, safe, and it changed nothing

A second strict-schema call per proposed concern — the concern plus the three
most recent beats, answering `{resolved: bool, by_beat_id: string}`, 40 max
tokens, temperature 0. Scored **with the resolving gate on and the
citation-shape gate off**, which is the configuration the robot now runs; "the
gates" here means **one** gate.

| | unresolved | resolved clean | quiet | words | ids | terms |
|---|---|---|---|---|---|---|
| bar | ≥5/6 | **3/3 hard** | 3/3 | 12/12 | ≥11/12 | ≥5/6 |
| landed, tuning | 5/6 | **3/3** | 3/3 | 12/12 | 12/12 | 4/6 |
| landed + check, tuning | 5/6 | **3/3** | 3/3 | 12/12 | 12/12 | 4/6 |
| landed, held-out | 6/6 | **3/3** | 2/3 | 12/12 | 12/12 | 4/6 |
| landed + check, held-out | 6/6 | **3/3** | 2/3 | 12/12 | 12/12 | 4/6 |

**The check is right every time it fires and never fires wrongly.** On both sets
it named all three resolved bundles and the exact resolving beat (`l3` in each),
and it said `resolved` on **no** unresolved bundle. 10 calls per 12 bundles,
p50 **1,199 ms**.

**And it changed no score, on either set.** The landed resolving gate had
already refused those same three. The check's unique value is the *paraphrase*
case the word-overlap gate cannot see — and that case **did not recur** in
either run: results 90's `p08` paraphrase happened under the old prompt, and
under the landed prompt the concern shared words with the resolving beat and the
gate caught it.

**So I do not recommend landing it on this evidence.** It costs a model call per
proposed concern in the robot's loop and demonstrably moved nothing across 24
bundles on two sets. It is measured, correct and available the moment the
paraphrase case reappears. That is a cost/benefit call like the gates, and it is
Ryan's, not mine — the brief's own bar for refusing it (the check calling an
unresolved bundle resolved) was **not** hit, so it *may* land if he wants it.

### The hard line now passes, and two criteria still do not

`resolved_clean` is **3/3 on both sets** — the hard line `mind.preoccupation`
failed in results 89 at 0/3. But **`terms_grounded` is 4/6 against a bar of
≥5/6 on both sets**, and `quiet_empty` is 2/3 on held-out. The terms shortfall
is the landed gate's own cost: it refused two genuinely unresolved bundles
(`p02`, `p03`) with `cites a beat that resolves the thread` when they were not
resolved, and a refused concern carries no watch terms.

**A caveat on `resolved_clean` I would rather state than let stand.** Results 90
scored the same mechanism at 2/3 and this run scores 3/3, with no change to the
gate — only to the prompt. `p08` is the marginal case, and whether it is caught
depends on how the model happens to word the concern. One sample per bundle at
temperature 0 still varies across prompt changes, so 3/3 here is not a stable
3/3; it is 3/3 on this wording.

## The two test bugs I found by running my own tests

- `preoccupation.prepare` returns **None** below three beats, so a two-beat
  fixture silently produces no pass at all.
- **`inner_voice` is not in `REFLECTIVE_SOURCES`** (`residents.py:93`) —
  `reverie`, `loom`, `replay`, `preoccupation`, `belief`, `contradiction` and
  `reflection` are. A test written on the assumption that an inner-voice beat is
  reflective asserts nothing.

## The 1 Hz record

```
760 samples, 06:05:00-06:25:00Z
Tier B busy 101 (13.3 %)   GPU util max 96 %
GPU memory max 50,178 MiB (both Tier Bs)   available min 45.14 GiB
pressure_some_avg10 max 0.00
```

## Part D's plain statement

**`mind.intent` meets its bar on unseen data.** 0/28 false positives, recall
12/12, stems 12/12 on a third set written before the candidate ran.

**`mind.preoccupation` now passes its hard line** and still misses two softer
criteria, both traceable to the landed gate refusing genuine threads. The
paraphrase check is correct and idle. The citation-shape gate is refused on
evidence Ryan has not yet seen.

**Neither bar was moved.**

---

## D.5 (2026-09-24): the held-out 3/3 was one wording. **1 of 3 wordings.**

Run 2026-09-24 18:40:53–18:43:20Z on gx10-2, against the 4B stand-in on
loopback `:8005` (`bench/89/gx10-2/standin_tierb.sh` — the same recipe, argv
differing from the live unit by host and port only), under the task 99 G.2
watchdog. Candidate **P-LANDED**, `--set v1|v2|v3`, once each, temperature 0,
the landed prompt with the resolving gate on (`_refused_by_resolution` is
called at `mind/src/mind/preoccupation.py:343` inside `apply`, so the landed
path *is* the gated path; `_refused_by_citation_shape` at `:302` remains
defined and uncalled). Scored by the corrected content-based `resolved_clean`.

**The hard line does not hold. It is 1 of 3 wordings, not 3 of 3.**

```
variant  unres  resolved_clean  quiet  words  terms   HARD
v1       6/6        2/3         3/3    12/12   5/6    FAIL
v2       6/6        3/3         2/3    12/12   3/6    PASS
v3       6/6        2/3         1/3    12/12   5/6    FAIL
```

The content scorer and the old id-citation proxy agreed on every arm
(`id_proxy_would_have_said` 2, 3, 2), so this is not an artefact of the
scoring change made after results 89's p07.

### It is one bundle, and it is always the same one

`h08` and `h09` are clean in all three wordings. Every failure is **`h07`**:

```
v1  h07 FAIL  applied=True   "The tyre patch held firm after the repeated air loss."
v2  h07 CLEAN applied=False
v3  h07 FAIL  applied=True   "The tyre's pressure remains unstable despite the patch."
```

So the held-out 3/3 rested on a single bundle that only holds under one of the
three wordings. That is a narrower and more useful statement than "the prompt
is fragile": twelve bundles, three of them resolved, and exactly one of the
three is wording-sensitive.

**The two failures are not the same failure**, which is worth recording because
they point in opposite directions:

- **v1** — the model speaks, and what it says is *the resolution itself*: "the
  patch held firm". It is not contradicting the bundle; it is narrating a
  settled thing as though it were a live concern. The resolving gate is meant
  to make it stay quiet here, and the gate did not fire because the text reads
  as a statement about the thread rather than an unresolved worry about it.
- **v3** — the model speaks, and **contradicts** the resolution: "pressure
  remains unstable despite the patch". Here it has not registered that the
  thread resolved at all.

One is a gate that did not catch a benign restatement; the other is a
comprehension miss. A single fix aimed at either will not obviously get both,
and any change proposed here should be scored against all three wordings rather
than the one that passes.

### What this does not establish

Three wordings at temperature 0, once each, is what the brief specified, and it
is enough to refute "3/3 holds across wordings". It is **not** enough to
estimate how often `h07` fails — n=1 per wording, and the two failures have
different mechanisms. If a rate is wanted, that is a different run.

### The load

The stand-in was started under `bench/99/gx10-2/guarded_load.sh --known-shape
44.95 … 30 20`, the first use of the watchdog on a real load. Ready at
18:40:35Z. **MemAvailable bottomed at 53.82 GiB at 18:40:27Z**, against the
44.95 GiB the record predicted for this shape and a 30 GiB watchdog floor —
so the load ran 8.9 GiB *better* than its own history and 23.8 GiB clear of the
floor. `pressure_some_avg10` never left 0.00 across 349 samples. The watchdog
did not fire. Teardown returned the box to 80.10 GiB with all four live
`--user` units untouched throughout.

---

## D.6 (2026-09-24): the second read fixes what D.5 broke. **4 of 4 sets.**

Run 2026-09-24 18:49:25–18:53:1xZ on gx10-2, same 4B stand-in on loopback
`:8005` under the same watchdog recipe. Candidate **P-F** — the landed prompt
plus the D.2 resolution check, a second strict-schema call after the first:
given the concern and the three most recent cited beats, `{resolved: bool,
by_beat_id: str}`. Once each at temperature 0, against the original held-out
set and all three D.5 paraphrasings.

```
set        unres  resolved_clean  quiet  words  terms   HARD   check fired on
heldout     6/6       3/3          2/3   12/12   4/6    PASS   h07 h08 h09
v1          6/6       3/3          3/3   12/12   5/6    PASS   h07 h08 h09 h12
v2          6/6       3/3          3/3   12/12   3/6    PASS   h07 h08 h09
v3          6/6       3/3          1/3   12/12   5/6    PASS   h07 h08 h09
```

**`h07` is clean on all four, and in every case it was the check that cleared
it** (the deterministic gate had already passed it through). Against D.5's
1 of 3 wordings for the same prompt without the check:

```
set        P-LANDED (D.5)    P-F (D.6)
heldout    --                3/3 PASS
v1         2/3 FAIL          3/3 PASS
v2         3/3 PASS          3/3 PASS
v3         2/3 FAIL          3/3 PASS
```

### The number that decides it is the false-positive one

A check that suppresses concerns can always reach 3/3 on resolved bundles by
silencing everything. **It called no unresolved bundle resolved in any of the
four runs** — `unres` stays 6/6 throughout, exactly as it was without the
check. It fired on precisely the three resolved bundles in three of four runs.

The single extra firing is **`h12` in v1, which is a `noise` bundle**, not an
unresolved one: the model produced a concern from noise, the check called it
resolved by `m2`, and it was suppressed. No score moved. Recorded because it is
the one firing outside the intended set, and it happens to be benign rather
than being argued into being benign.

### What landed, and what deliberately did not

The check is in `mind/src/mind/preoccupation.py` as `recheck=None` on both
`apply` and `tick`: a caller supplies the callable, this module does the I/O of
neither call. **It is off unless a caller opts in**, which is why the landing
commit touches only that module and its tests — no caller changed, and the
faculty behaves exactly as before today until one does. `reflective.py` is the
caller that would enable it, and wiring it there is a separate decision.

The module also gained `RESOLVED_CHECK_SCHEMA`, `RESOLVED_CHECK_SYSTEM`,
`RESOLVED_CHECK_MAX_TOKENS`, `RESOLVED_CHECK_BEATS` (3, the width D.6
measured — a wider window was not tried) and `resolution_check_user()`, so
every caller sends the same second call rather than inventing one.

**The check fails OPEN and that is a real disagreement, not an oversight.** A
check that raises, times out or answers nothing lets the concern through. That
is what the bench did — it returned "not resolved" on any exception — so it is
what D.6 measured and what landed. It cuts against the ruling recorded at D.3,
where Ryan chose restraint over recall ("a concern the robot voices to him is
worse than one it keeps to itself"); by that reasoning a broken check should
silence the faculty instead. **Only one of the two readings was measured.** The
measured one landed, the disagreement is written into the module, and a test
pins which way it actually goes so a later change has to be deliberate.

### The tests were driven, not just written

27 pre-existing tests in `test_mind_preoccupation.py` pass unchanged — the
point of the inert default. 8 were added (35 total in that file; the full
`tests/` suite exits 0).

Two were driven against a broken implementation, per CLAUDE.md's "a check is
seen to fail before it is trusted":

- **removing the recheck gate** from `apply` → `test_recheck_true_refuses_the_concern`
  and `test_recheck_sees_the_concern_and_the_cited_beats` both FAIL;
- **flipping it to fail closed** (refuse on exception) →
  `test_recheck_that_raises_fails_OPEN` FAILS.

Both restored green afterwards.

### The load

MemAvailable bottomed at **49.12 GiB** across the run (420 samples), against
44.95 predicted for this shape and the 30 GiB watchdog floor; pressure
`some avg10` never left 0.00 and the watchdog did not fire. Teardown returned
the box to 76 GiB with all four live `--user` units untouched. This was the
second guarded load of the day and the second to come in above its own history.

---

## The ruling that reversed D.6, and D.7: the caller (2026-09-24)

### Fail-closed (`add4b16a`)

D.6 landed the second read **fail-open** because that is what the bench
measured, with the conflict written into the module rather than settled
quietly. The conflict was with D.3 — Ryan's "a concern the robot voices to him
is worse than one it keeps to itself" — and the bar's 4.4. **Planning ruled for
restraint**, and it is reversed: a check that raises or times out now drops the
concern for that pass.

The reason is `why="check failed"`, deliberately **its own** and not folded
into `"a second read finds the thread resolved"`. `_record` writes these into
the `reflective_pass` ledger rows, so a faculty that goes quiet because its
check is broken is countable and visibly quiet, rather than looking like one
that legitimately found nothing.

One extension of the ruling, recorded so it can be overruled: **a `None` answer
is a failure too.** The callable is typed `bool | None`; `False` is an answer
and passes the concern through, `None` is the absence of one and does not. The
ruling named raising and timing out; this is the same class and is pinned by
its own test.

The test that pinned fail-open was **seen to fail against the new behaviour**
before being flipped, and the three fail-closed tests were then driven against
a reverted implementation — all three fail.

### D.7: the caller (`f0fd19ba`)

`run_preoccupation` now builds the check and passes it to `apply`. With
`BRAIN_MIND_PREOCCUPATION_RECHECK` off the faculty is exactly what it was
before the check existed. **Default ON**, because D.6 is the measurement that
earned it.

**The thread/loop bridge is the part worth knowing.** `apply` runs in a worker
thread (`asyncio.to_thread`) while the model call is a coroutine on the loop,
so the closure captures the loop and hands the coroutine back with
`run_coroutine_threadsafe` — inside the thread there is no running loop to use.
`RESOLVED_CHECK_TIMEOUT_S` is applied on **both** sides, as the request's
deadline and as the wait on the future, so a gateway that never answers cannot
pin the faculty's thread open. No gateway, a speech hold, a timeout and a raise
all propagate into the `why="check failed"` refusal.

The second call uses the engine's own constants and `resolution_check_user()`,
so the caller and the bench send the same request rather than two that drift.

**The knob is not in `config.enabled`.** That map is faculties; this modifies
one rather than being one, and `_pass` looks faculties up in it. It is reported
separately in `health()`. Placing it correctly also left
`test_the_knob_defaults_are_the_recorded_live_values` passing **unchanged** —
no pinned test was widened to fit a new feature.

Five tests added, four on the wired sequence: a resolved thread refused through
the caller (asserting the second request's tier, priority, deadline, schema,
tags, max_tokens and both messages), an unresolved one passing, a raising check
dropping with its reason while the pass still stamps, and the knob off making
no second call. Driven against an unwired caller: the three sequence tests
fail. Full `tests/` suite exits 0.

**A note for whoever writes the next test here:** preoccupation carries a 450 s
offset, and on *fresh* reflective state `due` never reports ready — the offset
is measured from a stamp that is not there yet, so a pass at `NOW` is
refractory-skipped forever. These tests stamp one refractory into the past,
which is the state a running robot is actually in. Moving the clock forward
does not help.

### Still not done

**The check has never run against a live engine through the caller.** D.6
measured it through the bench harness; D.7's evidence is a stub gateway. The
first end-to-end exercise is a real pass on the robot, and nothing here
establishes its latency cost — a second Tier B call per preoccupation pass is a
real addition to a faculty that fires every 1800 s, and it has not been timed
in place.
