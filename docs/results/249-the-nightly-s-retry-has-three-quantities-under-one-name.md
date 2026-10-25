# 249: the nightly's retry has three quantities under one name

Box gx10-2 (the code half), 2026-10-25. Brief
`docs/tasks/249-the-nightlys-retry-has-three-quantities-under-one-name.md`
(planning, 2026-10-22 10:50Z). Serves `docs/architecture/personality.md`
**section 7.3**, whose row moves with this landing. The data half — the two
frozen legs against the live store — is **gx10-1's step 2**, after this is on
origin.

**TWO BLOBS, AND SECTION 1'S NUMBERS ARE THE PRE-FIX ONES.** Section 1
describes where the fault *was*, so every line it cites resolves against
`mind/src/mind/nightly.py` **before** this change, blob `d543fe96`. The file
after the split is blob `c52ea8e8`, where the same four sites are `:755`
(the ceiling in `retryable`), `:785` (the abandon lookback), `:795` (the
ceiling inside the abandon walk) and `:839` (the retry lookback). Said here
because a single blob line over a file this change edits is the stale
citation in its purest form — a reader would resolve section 1's `:721`
against the post-fix file and land on a different statement.

## 1. Step 0: the premises, and the three that do not reproduce

**(a) Both of the brief's citations have moved.** The attempt ceiling is at
`mind/src/mind/nightly.py:721`, not `:664` (which is now a docstring
paragraph), and the abandon lookback is at `:745`, not `:689`. The brief
was written 2026-10-22 10:50Z and the file was edited the same day. This is
the stale-citation family 274 step 6 spent itself on, in a brief rather than
a results file.

**(b) There is a third site, and the brief names two.** Four sites across
three meanings, each named by its symbol so the list survives the next edit
to the file:

| symbol | pre-fix site | the quantity it meant |
|---|---|---|
| `retryable` | `:721` | attempt ceiling |
| `abandon_exhausted` | `:745` | abandon lookback |
| `abandon_exhausted` | `:755` | attempt ceiling (**again, same function**) |
| `owed_dates` | `:798` | retry lookback |

Planning recorded this as the brief's 2026-10-25 11:29Z amendment.

**(c) The sharpest form of the fault is inside one function, and the brief
describes it as three constants.** `abandon_exhausted` used its single
`max_days` parameter for **both** its lookback (`range(max_days + 1, 0,
-1)`) **and** its attempt ceiling (`attempts_of(row) < max_days`). That is
a conflation **no caller could undo**, because there was only one argument to
pass. A reader who wanted a wider abandon walk could not have one without
also raising the ceiling, whatever they passed.

What does reproduce, exactly as the brief has it: `attempts_of` reads an
absent key as 0 (`:664-668`, "absent reads as 0, and the direction is
over-offering"), which is why a legacy leg is offered for ever and retired
never; and the split's design was already argued in the source at
`:447-458`, including why the abandon lookback must be derived.

## 2. Step 1: the split

```python
RETRY_MAX_ATTEMPTS = 3      # the ceiling: a CHOICE, not a measurement
RETRY_LOOKBACK_DAYS = 3     # how far back a leg may still be OFFERED
ABANDON_LOOKBACK_DAYS = RETRY_LOOKBACK_DAYS + 1   # DERIVED
```

**Derived and not a third independent constant.** The argument is the
source's own, at `nightly.py:447-458` (blob `d543fe96`), and is **cited
rather than re-made** per the amendment: in one line, two independent day
bounds make "abandon narrower than retry" reachable by editing one of them,
and that state is a leg that spent its last offer and is never retired.
Derived, it is **unreachable rather than reviewed**.

**The old name is removed, not aliased.** An alias would let a reader keep
moving one number and still move three things, which is the fault itself.

**The ceiling says it is unmeasured.** Its docstring states that three is a
choice and not a measurement until a leg has actually been retried three
times: the value was inherited from a quantity measured in DAYS, and the
sentence that read as evidence for it was a counterfactual the record refutes
for both frozen legs.

`abandon_exhausted` now takes `max_attempts` and `lookback_days`
separately, which is what (c) above made necessary, and the `+ 1` moved out
of the walk and into the derived constant — it read as part of the loop,
which is how one parameter came to mean two things in one function.

**A bug the split exposed, which the brief does not name.** `owed_dates`
called `retryable(..., max_days=max_days)`, handing its own **lookback** to
a parameter that wanted the **attempt ceiling**. Both were 3, so it never
showed; widening the lookback alone would have silently raised every leg's
ceiling with it. `owed_dates` now carries `max_attempts` and passes it.

**A justification retired rather than deleted.** `retryable`'s docstring
argued that the lookback "cannot move without moving the ceiling, since
`RETRY_MAX_DAYS` is also an ATTEMPT count". That was true, and it was a
property of the conflation rather than of the design. It is marked retired
in place, because a justification that stops holding is worth a reader seeing
struck — and it is the **second** sentence in that one docstring to outlive
its reason.

Behaviour at today's numbers is unchanged, and an arm asserts that rather
than leaving it to be assumed.

## 3. Step 3: the arms

`tests/rules/test_nightly_retry.py`, **30 arms, all green** (23 before).
The six existing uses of the old constant were retargeted by the quantity
each actually meant — five were attempts, one was days — which is itself
evidence for the split's assignment.

- `..._THE_ABANDON_LOOKBACK_IS_DERIVED_AND_IS_WIDER_BY_EXACTLY_ONE` asserts
  the strict inequality the brief asks for, not only the arithmetic, so the
  **relation** fails if someone later makes it independent.
- `..._THE_THREE_CONSTANTS_ARE_SEPARATE_NAMES_AND_THE_OLD_ONE_IS_GONE`
- `..._THE_CEILING_AND_THE_LOOKBACK_MOVE_INDEPENDENTLY` drives the property
  the conflation denied: before 249 this call was not expressible.
- `..._OWED_DATES_NO_LONGER_PASSES_ITS_LOOKBACK_AS_THE_ATTEMPT_CEILING`
  drives the bug above by giving the two different values, with a control
  showing the row is not failing for want of a stamp.
- `..._A_LEGACY_LEG_WITH_NO_ATTEMPTS_KEY_IS_OFFERED_AND_NEVER_RETIRED` and
  `..._A_LEG_OUTSIDE_THE_ABANDON_LOOKBACK_IS_NEITHER_OFFERED_NOR_RETIRED`
  pin the two mechanisms that freeze a leg. **249 does not fix either**; they
  are pinned so the gap is a measured fact rather than a recollection.
- `..._THE_PRE_249_SINGLE_CONSTANT_CONFLATED_THE_THREE` is the reverse-apply:
  it re-implements the one-number reader and shows the state it could not
  express.

## 4. What is NOT done here

**The two frozen legs are not repaired.** `nightly:becoming@2026-09-28` and
`nightly:people@2026-09-12` sit far outside either walk, so neither
`owed_dates` nor `abandon_exhausted` visits them at all — the second of
the two mechanisms above. Widening a nightly constant permanently to reach
two September rows is the wrong instrument: they are two rows against 869
`nightly:%` legs, every other one `success` (gx10-1's measurement, results
232). The repair is **gx10-1's step 2** against the live store, with the dry
run, the presence-beside-value print (absent is not 0), the `VACUUM INTO`
archive first and the read-back after. gx10-2 has no store and takes no
reading of its own here.

**The ceiling of three remains unmeasured**, and is now labelled as such
rather than carried as though it had been measured. It becomes measurable the
first time a leg is retried three times and the outcome is read.
