# Results 178: loom and reverie are starved by arms that never expire

Box: gx10-2. Brief: `docs/tasks/178-the-starved-faculties-arms-that-never-expire.md`
(planning session, 2026-10-14). **Serves `docs/architecture/personality.md`
section 4.3**, the reflective faculties. Worker: gx10-2, 2026-10-15.

**No audit row moved in this push, and the brief says who moves it.** The
`4.3 | loom, reverie | LIVE | starved ...` row changes at gx10-1's next gated
brain restart, when it reads the first fresh loom pass after the shelf life
elapses -- a measurement of the faculty working, not of code landing. `mind/`
is built here and no unit on gx10-2 imports it, so nothing published from this
box can move that row honestly.

## 1. The fault

`apply` armed a durable curiosity through `residents.arm_curiosity(...)` and
passed no `expires_in_s`. The writer's default is `None`
(`residents.py:371`), `live_arms` drops an arm only when `expires_at` is set
and past, so a loom or reverie arm was live until `DURABLE_ABANDON_S` -- 30
days untouched -- or until it was VOICED.

**Nothing voices one.** In RRRobot the writeback drain consumed an arm when
its realisation was spoken, so a cap of four meant four AT A TIME. Here speech
is gated, the agenda is the arms' only consumer and the agenda is collected
only behind the speech knob, so a cap of four meant four EVER. gx10-1
measured it on 2026-10-14: 4 of 4 and 3 of 3 arms held since 2026-10-02, every
pass since returning `nothing to work on`. Four and three thoughts per thirty
days, by construction.

Not an outage, and not a consequence of the inner voice's retirement, which
was 2026-10-12 and ten days later.

## 2. The two shelf lives, and why they differ

| faculty | `ARM_TTL_S` | tied to | turnover at the cap |
|---|---|---|---|
| loom | 432,000 s (5 d) | `LIVED_S`, its own substrate window | 4 per 5 d, ~24 per 30 d (was 4) |
| reverie | 172,800 s (2 d) | `preoccupation.ARM_TTL_S` | 3 per 2 d, ~45 per 30 d (was 3) |

A loom realisation is about a PATTERN in the lived record, so it keeps for as
long as that record spans. The equality with `LIVED_S` is the reason and not a
coincidence: when a loom arm expires, the beats it rested on have themselves
left the window, so the faculty cannot simply re-derive the same thought -- it
needs new life to have happened. **That turned up in the tests rather than in
the design** (section 4).

Reverie is the drifting half -- its own system text asks "what it reminds you
of, what it might become, what you would want to notice next time" -- so its
arm is a wish, and a wish nobody acted on in two days has been answered by
silence. 172,800 s is preoccupation's constant, and preoccupation's arms are
wishes too; the test asserts reverie's against preoccupation's SOURCE rather
than retyping the number, so moving one moves the other's pin.

Both are asserted `reverie.ARM_TTL_S < loom.ARM_TTL_S` with the reason in the
test's name: a wish must not outlive a pattern.

## 3. The change

* `Spec` gains `arm_ttl_s: float`, **required, with no default**. A default
  would be a shelf life nobody chose, and 178 is entirely about the absent one
  reading as "forever". Two construction sites, `LOOM` and `REVERIE`, both
  checked in this commit (`grep "Spec("` over `mind/` and `tests/` returns
  exactly those two outside class and def lines).
* `residents.expired_arms(store, prefix, now)` -- `live_arms`' mirror, the
  same predicate with the sign flipped. **Not the complement of `live_arms`**:
  an archived, abandoned or resolved arm is excluded because those were
  disposed of, and an arm with NO `expires_at` is excluded because that is
  preoccupation's population and was loom's and reverie's entire population
  before this task. Both exclusions have their own arm.
* `Pass` gains `expired: int`, counted at the cap check in `prepare` -- the
  instant the expiry mattered, and before the new arm is written.
* The pass row carries `expired` **on every outcome of `apply`**, not only the
  armed one: a pass let through by an expiry that then fails its grounding
  gate is exactly the row an audit of "how many thoughts expired unspoken"
  must not lose.
* `nightly_for` carries `expired_arms` beside `live_arms`, and `arm_ttl_s`.
  Before the shelf life the digest could not tell a faculty thinking four
  thoughts a month from one thinking none: both read `live_arms: 4`.
* `REFLECTIVE_EXPIRED` and `REFLECTIVE_EXPIRED_ARMS` declared in BOTH
  `row_keys` modules in this commit. `MIRRORED` is built from `vars(pk)`, so a
  name added to brain alone is never checked and one added to perception alone
  reds; both halves land together.

## 4. Seen to fail on the pre-fix code

Dropping `expires_in_s=spec.arm_ttl_s` from `apply` (a scratchpad-guarded
reverse-apply; bytes and `git diff` asserted identical to the dirty baseline
afterwards):

```
  RED test_AN_ARM_CARRIES_THE_FACULTYS_SHELF_LIFE_and_before_178_carried_none
  RED test_A_PASS_LET_THROUGH_BY_AN_EXPIRY_SAYS_SO_ON_ITS_ROW
  RED test_THE_CAP_TURNS_OVER_ONCE_THE_SHELF_LIFE_ELAPSES
```

The two distinction arms stay green, correctly: they pin `expired_arms`'
predicate, which the reversion leaves in place.

### 4a. `prepare` has two refusal clauses and the test nearly conflated them

`test_THE_CAP_TURNS_OVER...` asserts `prepare` is not None after the shelf
life. It was None -- for the SUBSTRATE, because loom's shelf life is `LIVED_S`
and the beats had left the window with the arms. A test that had simply
asserted "not None" would have been red for the right reason and then, once
"fixed" by extending the clock, green for a reason it never named.

It now asserts BOTH clauses in order: None at `later` (the substrate), three
fresh beats admitted, then not None (the cap, the clause 178 changed). The
confound is named rather than discovered, and the behaviour it exposes is
real: a loom arm expires exactly as its own substrate turns over, so the
faculty replaces a thought only when new life has happened.

### 4b. Three faults in my own fixtures, each caught by the next assertion

1. **The helper used the module's `beats()`, which hardcodes `NOW`**, so at
   `NOW + ARM_TTL_S` `prepare` refused for the substrate and the cap test read
   it as the cap. A right answer from the wrong clause, which would have
   passed as evidence for the fix.
2. **The helper did not assert the arm was written.** `answer()` defaults its
   watch terms to `("kettle",)`, the grounding gate requires the terms to
   appear in the cited beats, and my beat text said "a pattern he repeats" --
   so every arm was refused with `armed: None` and the cap test read
   `live_arms == 0` as the cap failing to fill. A helper that builds the state
   a test depends on asserts it built it, or the test measures the helper. It
   now asserts, with an `expect_armed` opt-out for the one arm that wants a
   refusal.
3. **`later` was past the FIRST arm's expiry, not the last's.** The four are
   armed a second apart, so `NOW + ARM_TTL_S + 1` expired exactly two of them
   and `expired` read 2 against a cap of 4. The test caught its own
   arithmetic.

All three are the same shape: a fixture that reaches a state by assertion
rather than by the production path, or that does not check it got there.

## 5. The receipt

TO BE FILLED AT THE VERDICT.

## 6. Owed to gx10-1 at the publish

The brief's step 5: gx10-1 publishes at its next gated brain restart and reads
the first fresh loom pass **after the arms' shelf life elapses -- a clock, not
Ryan**. The live arms are held from 2026-10-02, so they are already past both
shelf lives and the first pass after the restart should arm immediately; the
reading wanted is that pass's row with `expired` on it, and the count of arms
freed. The audit row moves with that figure.

One caution for that read, from section 4a: the first pass needs SUBSTRATE as
well as a free cap. If gx10-1 reads `nothing to work on` after the restart,
the discriminator is `prepare`'s two clauses -- `live_arms` at the cap means
178 did not take, and an empty substrate with the cap free means it did and
the box has simply been quiet.
