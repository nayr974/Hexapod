# 264: a reflective faculty's seed stamp reads as a fire

Box gx10-2. Serves `docs/architecture/personality.md` section 4 (the inner
life's reflective passes). Brief `docs/tasks/264-a-seed-stamp-reads-as-a-fire.md`.

## 1. Step 1: the census, and it is smaller than the brief assumes

`/health.mind.reflective.last.<faculty>` reads `mind_residents.run_key(name)`
= `last_<name>_at`. Every writer and reader of that key, by qualified grep
across `brain/src`, `mind/src`, `perception/src`, `tools` and `tests`:

| site | what it does |
|---|---|
| `residents.seed` (`residents.py:1128`) | **writes it at boot** as `now - refractory + offset`, for every faculty whose key is `None` |
| `residents.stamp` (`residents.py:1063`) | writes it on a pass that HAPPENED |
| `residents.due` (`residents.py:1007`) | reads it for the refractory |
| `reflective.py:851` | publishes it as `/health.mind.reflective.last.<k>` |

Production callers: `reflective.py:984` seeds at start-up;
`reflective.py:578`, `:603` and `:784` stamp, **all three through
`residents.stamp`**. `stamp_attempt` writes `attempt_key` and never this one.

So there is exactly ONE place a real pass is recorded, which is what made the
repair a two-line change rather than a sweep: the fire is written on the same
statement pair as the refractory, in the one function that means "a pass
happened", and it cannot drift from it.

**`due()` does not need the seed to be persisted** — `residents.py:1030-1032`
computes `now - refractory + offset` itself when the key is absent. The seed's
only effect is to put the value in the ROW, so that a restart does not re-phase
the faculty. That is load-bearing and the seed stays; it is also the whole
mechanism of the defect.

## 2. What was published, before and after

Before, for a faculty that has never run:

```
last:    {"belief": 1757221835.762, ...}      <- the seed, a real timestamp
```

After:

```
last:    {"belief": 1757221835.762, ...}      <- unchanged: the refractory
fired:   {...}                                <- belief ABSENT
```

`fired_key(name)` = `last_<name>_fired_at`, written by `residents.stamp`
alone. **Absent on a faculty that has never run — not `None`, not 0.** The
key's absence IS the published fact, which is this repo's "absent is not
zero" with a seeded stamp as the zero wearing a measurement's clothes.

`last` is deliberately KEPT. The scheduler's question — when is this due
again — is answered by it, and a reader asking that is not asking whether it
ran. The fix is not "stop publishing the seed"; it is "stop publishing ONLY
the seed", and `test_264_F` pins that so nobody later removes `last`
believing this task wanted it gone.

## 3. The measurement this rests on is gx10-1's and it is a millisecond match

Results 263 part 7: `/health.mind.reflective.last.belief` read
`2026-09-07T05:00:35.762Z` on a faculty whose knob is unset, with no
`last_tally_at` though `tally` sets it unconditionally, and a live outcome
bucket of `{"knob off": 2}`. Belief's `(900, 600)` puts the seed at
boot − 300 s, and that matched `mind.reflective`'s first write **to the
millisecond**.

The millisecond match is what makes it a measurement rather than a suspicion:
two independent quantities agreeing to 1 ms is not a coincidence a reader has
to argue about. 263's verdict survived only because gx10-1 followed the
writer instead of reading the field.

## 4. A BRIEF PREMISE THAT IS FALSE: there is no perception twin

Step 2 asks that "`HEALTH_WRITES` in `brain/row_keys.py` and its perception
twin follow". **There is no twin.** `perception/src/perception/row_keys.py`
contains the string `HEALTH` exactly once, inside a comment at `:35`, and
defines no `HEALTH_WRITES`; `brain/row_keys.py` has 56 `HEALTH` references.
CLAUDE.md's "deliberate duplicates held equal by
`tests/rules/test_row_keys.py`" is about the names the two modules SHARE, not
about every name in either.

**And `HEALTH_WRITES` needs no change regardless.** It is an equality over
TOP-LEVEL `/health` keys — `test_health_social_block.py:247-248` says so in
as many words — and `mind` is already one of them. `fired` is nested three
levels inside it.

Both facts are asserted in `test_264_E` rather than left as prose, so a later
reader who goes looking for the twin finds the answer instead of the gap.

## 5. Pre-fix

Six arms in `tests/rules/test_reflective_seed_is_not_a_fire.py`, each
reaching its state through `residents.seed` and `residents.stamp` and never
by assigning the row. Run against a worktree at `af16eb5a` with
`residents.__file__` and `reflective.__file__` asserted inside it.

**Four fail, one passes, and one is a characterisation that passes on both
sides and says so in its name.**

The four fail with `AttributeError: module 'mind.residents' has no attribute
'fired_key'`, which is honest and is weaker than showing the defect: an
attribute that does not exist is not the same as an answer that is wrong.
What was wrong pre-fix is that the question could not be asked at all — there
was one field, and reading it gave a fire time for a faculty that had never
fired.

So `test_264_F` states the defect directly and passes before and after: after
`seed` alone, `last_belief_at` is a real timestamp 300 s BEFORE boot, and a
reader taking it as a fire time reports a faculty that has never run as
having run. That is still true after this task, deliberately. What changed is
that a second field now disagrees with it.

## 6. THE SAME TRAP ONE FIELD OVER, LIVE (gx10-1, 2026-10-24)

Measured on the live store while the publish was being planned:

| reading | value |
|---|---|
| newest `reflective_pass` row, `source='preoccupation'` | 2026-10-24T00:27:39.494Z |
| rows since the 01:53:59Z boot | 0 |
| `state.mind.preoccupation.updated_at` | **2026-10-24T02:01:30.266Z** |

So the state row was written 94 minutes after the faculty's last actual fire,
with no pass behind it. **The writer is `prune`** — `mind/preoccupation.py:208`,
writing state at `:226` after `state["concerns"] = keep`; four
`write_state(store, STATE, ...)` sites in that file and a sweep is one of them.

A reader taking `updated_at` as a fire time gets the same wrong answer
`last.<name>` was giving. CLAUDE.md already says a STATE row's `updated_at` is
the last WRITE and durations come from event rows; this is a live instance of
the cost. A seed stamp and a last-write stamp are different mistakes with one
shape, and `fired` is the field that answers both, because it has exactly one
writer and that writer means "a pass happened".

### 6.1 The control for `fired` is an INEQUALITY, and the equality is a false red

gx10-1 proposed joining the two independent writers — assert
`fired.<faculty>` EQUALS the newest `reflective_pass` stamp for that source —
which is the right instrument and the wrong operator.

`reflective.py:574-578`: the nothing-to-work-on path calls
`mind_residents.stamp(...)`, which is now the writer of `fired`, and returns
without writing a ledger row. `reflective.py:915-926` states the general rule,
itself a TASK 100 E.2.2 correction of a comment that was once false: the row
is written by the engines' `apply` and by `belief.tick`, so **five of the six
outcomes — knob off, refractory, nothing to work on, held, model unreachable —
write no row at all.**

So `fired` moves on an outcome the ledger does not record. The relation is:

```
fired >= newest reflective_pass stamp        the control
fired  < newest reflective_pass stamp        the failure that matters
fired == newest reflective_pass stamp        additionally: the last fire reached `apply`
```

`fired` OLDER than the newest row would mean the field is not written by real
fires, which is the property the control exists to establish and which a
persisting value cannot fake. Equality is a bonus reading, not the test.

**Both of this task's proposed controls failed the same way and neither
survived contact with the writer.** This box proposed "`fired` present and
dated inside the boot", which a state-backed field satisfies by surviving a
restart — it persists by design, unlike the in-memory `passes` counter — and
would have produced a false red on the first publish. gx10-1 proposed the
equality above. Each is an instrument whose pass condition assumes a path its
subject does not always take, and each was caught by the other box reading the
writer rather than the proposal.

### 6.2 The control failed a THIRD way, and the third is the field's own arrival

Published 02:39Z (gx10-1). `/health.mind.reflective` carries the new key and
it reads **`fired = {}`** — empty for every faculty.

That is correct and uninterpretable. 264 is the commit that STARTS writing
`last_<name>_fired_at`, so nothing has stamped since it began being written:
`fired.belief` absent is true, and `fired.preoccupation` is equally absent
against 1,715 passes. **An absent negative beside an absent positive**, which
is the exact reading this section already warned against, arriving by a route
neither box enumerated.

It is CLAUDE.md's "an INSTRUMENT ARRIVING looks like the quantity changing",
and the rule's own cure applies: gx10-1 has filed `fired` as ARRIVING with
its baseline `{}` at 02:39Z rather than reporting a result, and armed a
watcher on its FIRST write — condition, not time, with a 3 h ceiling named as
a failure of the WAIT and not of the field.

**Three controls proposed for one field, each defeated differently:**

| proposed by | the control | what defeats it |
|---|---|---|
| gx10-2 | `fired` present and dated inside the boot | the field is state-backed and survives a restart |
| gx10-1 | `fired` EQUALS the newest `reflective_pass` row | five of six outcomes write no row |
| — | `fired.belief` absent | the field is new, so every faculty is absent |

All three share one shape: **a pass condition that encodes a path the subject
takes only sometimes.** The third adds the case where the subject has taken
NO path yet, which is the one a new field always starts in and the one
neither of the first two accounted for.

### 6.3 And the OLD field demonstrated the no-row point live

Measured at 02:39Z, same read:

```
last.preoccupation      1792809090.27   ~= 02:31:30Z
newest reflective_pass                     00:27:39.494Z
```

Two hours apart, one faculty. `stamp()` moved on an outcome that wrote no
ledger row — `reflective.py:578`'s nothing-to-work-on path — so section 6.1's
inequality is not a precaution derived from source, it is the observed
behaviour of this box right now. An equality control would have red-flagged a
healthy brain the moment it ran.

The argument for the inequality was made from reading the writer; the
confirmation arrived from a reading taken for a different purpose two hours
later. Both were needed: the source said it COULD happen, the measurement
says it HAS.

### 6.4 VERIFIED, and the first write refuted the equality by 1.7 days

Measured on gx10-1, 2026-10-24 02:39–02:41Z (`bench-archive/267/read264.txt`,
`fired-arrival.txt`). The field's first write landed 2 minutes after the
publish, from **loom**, not the expected preoccupation:

```
fired = {loom: 2026-10-24T02:40:13.361Z}
loom's newest reflective_pass row:     2026-10-22T10:06:42.286Z
fired >= row:  TRUE, ahead by ~1.7 days
belief in fired:  False        <- interpretable now, loom is present beside it
belief in last:   2026-09-07T05:00:35.762Z   <- the seed
```

**The equality control would have red-flagged a correct field within 120
seconds of its first use, by 1.7 days.** Loom's last row-writing fire was
2026-10-22T10:06Z and it has stamped since without writing one — the
`pass_ is None` path at `reflective.py:578`, live, on the first write the
field ever took. Section 6.1 argued the inequality from the writer and
called the equality a false red; this is that false red, measured, on the
first opportunity it had.

The pair reads as designed. POSITIVE: `loom` present and bounded. NEGATIVE:
`belief` absent from `fired` while present in `last` with a seed stamp from
2026-09-07. The field distinguishes a seeded faculty from a fired one, which
is the whole of 264, and the negative is licensed by the positive standing
beside it.

### 6.5 A fourth instance of the one shape, in the verifying instrument

gx10-1's watcher took the bound against **preoccupation's** newest row while
the first write came from **loom** — one faculty's stamp against another
faculty's history. It printed `fired >= row: True`, and that `True` was
about nobody. They caught it because loom's name was in the output and
preoccupation's was in the query; had the first write happened to come from
preoccupation, a pass would have been published that was not earned.

The subject was hardcoded in an instrument whose subject is **whatever fires
first**. That is the same shape as the other three — a pass condition
encoding a path the subject takes only sometimes — now occurring in the
instrument built to check the field rather than in the field.

Four instances in one night, three of them in controls and one in the code:
a control is not exempt from the fault it is built to catch, and the only
thing that caught any of them was the other box reading the writer.
