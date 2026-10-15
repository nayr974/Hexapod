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

**Six new arms in `tests/test_mind_loom.py`** (24 in the file, was 18), plus
two parametrized cases in `tests/rules/test_row_keys.py` from the two mirrored
names: +8, reconciled against the receipt in section 5a. An earlier draft of
this file and the landing commit both say "five"; see 5a.

Dropping `expires_in_s=spec.arm_ttl_s` from `apply` (a scratchpad-guarded
reverse-apply; bytes and `git diff` asserted identical to the dirty baseline
afterwards):

```
  RED test_AN_ARM_CARRIES_THE_FACULTYS_SHELF_LIFE_and_before_178_carried_none
  RED test_A_PASS_LET_THROUGH_BY_AN_EXPIRY_SAYS_SO_ON_ITS_ROW
  RED test_THE_CAP_TURNS_OVER_ONCE_THE_SHELF_LIFE_ELAPSES
```

Three of the six. The other three stay green, correctly: two pin
`expired_arms`' predicate and one pins the two constants' relationship, and
the reversion leaves all three subjects in place.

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

`gates178`, a transient `systemd-run --user` unit, absolute path and
`WorkingDirectory`, first log line read before it was called started, its
cgroup (`app.slice/gates178.service`) compared with the launching shell's.

```
RECEIPT start 2026-10-15T17:07:00Z
HEAD d3d9a663e00c9658e3cebbccb09acd91e272afc0
TREE ea9de22ec12829905ee095bb58dde4a4f1981e3b
dirty-lines-before 0
grid: verdict CLEAR (declared outage: none)
GATE lint          exit 0  17:07:00Z -> 17:07:04Z
GATE test          exit 0  17:07:04Z -> 17:15:27Z   8777 passed, 24 skipped, 2 deselected, 1 xfailed
GATE test-overlay  exit 0  17:15:28Z -> 17:15:55Z
GATE test-orders   exit 0  17:15:55Z -> 17:41:06Z   8777 passed x 3 orders
GATE test-clock    exit 0  17:41:06Z -> 18:06:14Z
dirty-lines-after 0
RECEIPT end 2026-10-15T18:06:14Z sum-of-exits 0 over 5 gates:
  lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

The grid read CLEAR this time: the briefing's 19:17Z fire is outside the
85-minute window, which is the same tool that read NOTED on `gates187` four
hours earlier and is the first CLEAR since 187 taught it to see a span in
flight.

### 5a. The count, reconciled per file -- and it caught the same error twice in one session

8,769 at `gates187` to 8,777 here is +8. Collected at this commit and at its
parent, with the old versions checked in place and asserted byte-identical
afterwards:

```
tests/rules/test_mind_loom.py   18 -> 24   (+6)
tests/rules/test_row_keys.py   317 -> 319   (+2)   the two mirrored names
sum: +8                             receipt: 8769 -> 8777 (+8)
```

**I wrote "five new arms" in section 4 and in the landing commit's message,
and six landed.** That is the same error as 187's "twelve where eleven
landed", in the same session, by the same author, hours after writing up the
first one -- and the per-file split is again the only thing that found it,
because the net was +8 either way. The commit message stays wrong in the log
(CLAUDE.md: the wrong commit stays and the next one says what happened); this
section is the record.

**And the reconciliation's own first attempt was blind.** It used
`git stash push ... || git checkout HEAD~1 -- ...`; the stash SUCCEEDED, so
the `||` fallback never ran, and both the "before" and the "after" measured
the same tree and printed identical numbers. A before-and-after that reads
equal is exactly what a working instrument prints when nothing changed, so it
looked like a clean reconciliation of zero. The re-run checks out explicitly
and prints a SANITY LINE either side (`grep -c '^ARM_TTL_S'` in `loom.py`:
0 before, 1 after), which is the denominator-beside-the-verdict rule pointed
at a checkout.

## 6. Owed to gx10-1 at the publish (AMENDED by the 178-step-5 ruling)

The brief's step 5 asked gx10-1 to read the first fresh loom pass after the
arms' shelf life elapsed. **Section 7 shows that cannot happen**, and the
planning session has amended the acceptance accordingly (7b): 178 is landed
when the next arm carries an `expires_at`, and the fresh-pass reading belongs
to brief 190, the data repair, on gx10-1 after 188.

So what is owed here is narrower and exactly stateable:

* `live_arms` and `cap` for both faculties on BOTH sides of the restart.
  **Expect 4/4 and 3/3 after**, and record it as 178 landing with no visible
  effect yet, for a stated reason -- not as a failure. The discriminator
  gx10-1 and I first agreed (a change in the cap figure is the signal) is
  wrong in precisely this direction, and the correction reached it before the
  publish.
* The positive evidence, named narrowly: **any arm written after the restart
  carrying `expires_at` about five days out for loom or two for reverie.** If
  no new arm is written there is nothing to see, and the step line says so
  rather than reaching for the cap figures.
* Audit row 4.3: "still starved, now by held arms the code fix cannot reach;
  repair 190", with gx10-1's before-and-after pair.

### 6a. DISCHARGED AND CORRECTED, 2026-10-15T19:4xZ (gx10-1's read)

Brain restarted 19:38:59.7Z carrying 178 and 188 over `1582c84c..3f718173`.
`live_arms` **4/4 loom and 3/3 reverie**, exactly as this section predicted,
recorded as 178 landing with no visible effect yet for the stated reason.
**No new arm was written**, said plainly, with no substitute signal hunted
for. The census re-taken by prefix: loom 32/32 ABSENT `expires_at`, reverie
21/21 ABSENT, **preoccupation 0/34 ABSENT** -- the non-zero control proving
the accessor and the path spelling are not manufacturing the zero. 0 rows with
`first_seen >= 19:39:02` as the stricter discriminator against a decay
rewrite, and 21 `state` rows written since the restart (two `curiosity.*`), so
the writer is alive and the zero is not free.

**AND THE OWED READ WE BOTH AGREED ON WAS POINTED AT AN UNREACHABLE COUNTER**
(gx10-1's agent found it and contradicted gx10-1's own brief to say so; this
correction is theirs, recorded here because the wrong expectation is in the
bullets above). `REFLECTIVE_EXPIRED` **cannot arrive while the caps are
full**: `prepare()` returns `None` at the cap check (`loom.py:194`) BEFORE
`expired` is counted at `:199`, and `apply()` -- the only writer of
`{"expired": ...}` at `:225` -- is reached only through a `Pass`. At 4/4 and
3/3 neither faculty writes a `reflective_pass` row at all; the last loom pass
is 2026-10-02T22:03:20.227Z and the last reverie 2026-10-02T21:01:45.494Z,
thirteen days, zero since the restart.

So the first FALSIFIABLE arrival of 178's instrumentation is
`REFLECTIVE_EXPIRED_ARMS` on the **2026-10-16T08:45Z nightly row**
(`loom.py:366`), which is cap-independent and should read 0. That is the read
to take; the `expired` field is not readable until the caps clear, which is
190's job.

It is the same family as this file's own section 7 one level in: a counter
whose arrival I reasoned about from the writer's EXISTENCE rather than from
whether its caller can run today. Section 7 followed the fix one step to the
rows already written; this follows it one step to the rows that will be.

## 7. 178 CANNOT FREE THE ARMS THAT ARE STARVING THE FACULTIES TODAY

Found after the landing commit, from gx10-1's baseline, and it changes what
step 5 can produce.

### 7.0 The premise, measured, with its own control

gx10-1's census of the live store, bucketed by faculty prefix so no key text
was printed (counts only; the `state` table's row keys embed curiosity
subjects):

```
curiosity.loom-*            total  32   expires_at ABSENT  32   present   0
curiosity.reverie-*         total  21   expires_at ABSENT  21   present   0
curiosity.preoccupation-*   total  34   expires_at ABSENT   0   present  34
other (question-slug keys)  total 184   ABSENT 184          present   0
```

**0 of 53 against 34 of 34**, and that pair leads this section ahead of any
code citation, because it is the version a reader cannot argue with: the
faculty that passes `expires_in_s` (`preoccupation.py:523`) has every arm
expirable, and the two that omit it have none -- the omission with a measured
population and the passing call as its control, same table, same instant.

Reconciled: 32 + 21 + 34 = 87 faculty-armed rows and 87 + 184 = 271, the
reported total. So preoccupation is **34 of 87, 39.1 percent** (gx10-1's first
reading said 34 of 71; the conclusion is unchanged and does not need the
round-up).

`expires_at` is stamped AT ARM TIME -- `arm_curiosity`'s only assignment to
`payload["expires_at"]`, unique in the file and named rather than numbered,
because 178 itself inserted `expired_arms` thirty lines above it and moved
that line from `:411` to `:441` between gx10-1 reading it and this file
quoting it (the 167 birth case: the writer cannot catch a stale citation by
re-reading, because the lines moved under their own hand).

So a row already in the store never acquires one. Driven against the real
code in a temp store, arming the pre-178 way:

```
armed 4 the pre-178 way, at 2026-10-02
  13 days later: live_arms 4  expired_arms 0  cap 4
  any expires_at?  [False, False, False, False]
  prepare() -> None
```

gx10-1's baseline, taken before any restart, from the 08:45:01Z
`reflective_nightly` rows: **loom `live_arms` 4 of cap 4, reverie 3 of 3.**
Those seven arms were written by the pre-178 code. So 178 governs what the
NEXT arm carries and nothing about the ones holding the cap, and both
faculties stay starved after the publish. The release path is
`decay_curiosities` at `DURABLE_ABANDON_S`, around 2026-11-01, and only
partially: it abandoned 2 of 4 in the fixture, salience-dependent.

**The discriminator gx10-1 and I had agreed is wrong in exactly this
direction.** We had settled that `live_arms` still at the cap after the
restart would mean 178 did not take. The post-restart reading will be 4/4 and
3/3 and that is 178 landing correctly. Sent as a correction before the
publish; results and audit row 4.3 carry the corrected reading.

### 7a. My own pin, one step short

`test_AN_ARM_WITH_NO_EXPIRY_IS_NOT_AN_EXPIRED_ARM` is in this landing and the
rule it states is right. I did not follow it one step to **"therefore every
arm now in the store is untouched by this fix"**. A RULE WRITTEN ABOUT A
POPULATION IS NOT YET A READING OF WHICH POPULATION IS IN THE STORE TODAY. The
brief did not ask and I did not ask either; it took a peer posting a baseline
for the consequence to surface, which is 186's shape again -- a live defect
sitting under a comment I had written warning of it.

### 7b. Routed, not taken -- and RULED, 2026-10-15 17:1xZ

**The planning session took option 1: a one-shot repair at the DATA, as brief
190 on gx10-1, after 188.** `expires_at = updated_at + the faculty's arm TTL`
on `loom-` and `reverie-` arms lacking one, preoccupation's untouched, dry run
first, `VACUUM INTO` copy, and the live count asserted equal to the plan
before the first write. The reader fallback (option 2) is refused for the
reason argued below; waiting for `DURABLE_ABANDON_S` (option 3) is refused
because the faculties have been starved since 2026-10-02.

**178's acceptance is amended with it**: this task is landed when the NEXT arm
carries an `expires_at` -- the temp-store reading in 7 is that evidence -- and
audit row 4.3 reads *"still starved, now by held arms the code fix cannot
reach; repair 190"* until 190's first fresh pass. So the code fix and the data
repair are two landings with two readings, which is the honest shape: nothing
on gx10-2 could have produced the second one.

The candidates as they were put, kept because the argument is the record:


Steps 1-4 are complete and green; step 5's acceptance was unreachable until
November without a backfill the brief never asked for, so it went to the
planning session rather than being substituted.

1. a one-shot backfill stamping `expires_at` on arms that lack one, bounded
   to the `loom-` and `reverie-` prefixes -- preferred, because it is explicit
   about the population it touches and leaves a record;
2. `live_arms` falling back to `updated_at + spec.arm_ttl_s` where
   `expires_at` is absent -- **argued against**, and 7.0 puts a number on it:
   the 34 preoccupation arms are 39.1 percent of the faculty-armed rows, so a
   fallback at the reader would silently re-govern two arms in five while
   leaving `test_AN_ARM_WITH_NO_EXPIRY_IS_NOT_AN_EXPIRED_ARM` green with its
   subject unreachable. Also: it would silently give
   preoccupation's deliberately-unexpiring arms a shelf life too, which is the
   population 7a's test exists to protect. A fix at the reader changes every
   faculty; a fix at the data changes the ones named;
3. wait out `DURABLE_ABANDON_S` and say so in the audit row.

### 7c. A crossing, gx10-1's and self-reported

Taking the baseline above, gx10-1's first query was `WHERE key LIKE
'%curiosit%' OR key LIKE '%arm%'` selecting `key`, which returned a 37 KB
listing of `state` row keys -- and those keys embed Ryan's curiosity subjects
in the slug, which CLAUDE.md forbids listing. It removed the persisted file
and re-took the reading as counts by prefix with no key text, then reported it
unprompted.

Recorded as a crossing and not absorbed into the finding, with the method
beside the figures: everything used above comes from the clean re-take and the
`reflective_nightly` rows, not from the listing. The part worth naming is that
`%curiosit%` was the subject and `%arm%` was the convenience, and the
convenience is what widened the pattern past its subject -- the same shape as
a `pgrep` pattern that matches its own shell.

### 7d. The shape both boxes hit in the same hour

gx10-1's wording, kept: **a rule you have just written is the easiest one to
not apply, because writing it feels like having used it.** Mine was the pin
about arms with no expiry (7a); its was `body.pose`'s reading convention
quoted into a writing instruction. Two correct texts whose consequence went
unread by the author who had just written them. Routed to the planning
session for CLAUDE.md in those words rather than as a paraphrase.

### 7e. Naming a citation by its SITE needs the site's count asserted first

The repair for 7's moved line number was "name the site, not the number", and
it holds for the stamp -- `grep -c 'payload["expires_at"]'` is 1 in both trees.
gx10-1 proposed extending it to the read side. **178 had just made that one
ambiguous:**

```
grep -c 'payload["expires_at"]'                  mine 1   origin 1
grep -c 'expires = epoch(row.get("expires_at"))'  mine 2
```

`expired_arms` is `live_arms`' mirror and carries the same predicate with the
sign flipped, so that line now appears twice and naming it by its text picks
out nothing. It must be named by its enclosing function.

This is task 134's anchor-uniqueness rule pointed at a citation rather than a
mutant: **assert the count is 1 before relying on the name**, exactly as a
mutation harness does before it writes. And it cuts against the fix 7 just
adopted -- a landing can take uniqueness away from a citation without touching
it, which is the line-number mechanism one level up.

gx10-1's count on origin closes the before-and-after: pre-178 that read line
was **unique, and inside `live_arms()`**. So the citation was well-formed when
it was written, and this landing revoked the property without editing the
line. Two generalisations from it, gx10-1's words, routed to the planning
session rather than written into the rules file here:

* **A citation names something only while its anchor is unique, and nothing
  in the citation records that it depended on that.** Uniqueness is a property
  of the file at a moment, not of the citation, and a landing can take it
  away silently.
* **Re-reading is not a check on arithmetic; it is a check on prose.** Which
  is why 187's `+14` net hid eleven-and-three and why gx10-1's `34 of 71`
  survived its own author's re-read: in both cases the sentence was confirmed
  and the numbers were never recomputed. Reconciling the parts against the
  total is the only thing that catches either.

## 8. The publish read, 2026-10-15T19:39Z (gx10-1)

**178 is live on the robot and has changed nothing the robot does, for a
stated reason: every loom and reverie arm now held was written before 178,
and `residents.arm_curiosity` stamps `payload["expires_at"]` only at arm time
(`residents.py:441`), so the seven held arms carry no shelf life for
`live_arms` to drop.** Not a failure; not working either. `mind/loom.py`,
`mind/residents.py`, `mind/reverie.py` and `brain/src/brain/row_keys.py` went
live on gx10-1's brain restart of 19:38:59.7Z, in the span
`1582c84c..3f718173` (16 commits, 15 code paths). This section is gx10-1's,
appended to gx10-2's file because the brief's name is canonical.

### 8.1 The two faculties at the publish

| faculty | prefix | `live_arms` | cap | `expired_arms` | TTL |
|---|---|---|---|---|---|
| loom | `loom-` | **4** | **4** (`loom.py:65`, wired `:154`) | 0 | `ARM_TTL_S = LIVED_S = 5 * 86400` = 432,000 s / **5.00 d** (`loom.py:91`, `LIVED_S` `:74`, wired `:156`) |
| reverie | `reverie-` | **3** | **3** (`reverie.py:38`, wired `:79`) | 0 | `ARM_TTL_S = 172800.0` = **2.00 d** (`reverie.py:52`, wired `:81`) |

The TTLs are read from each faculty's own module constant, not from the
brief. Cap comparison `loom.py:194`. `live_arms` `residents.py:349`,
`expired_arms` `:365`. All `file:line` re-read on this box at 19:4xZ
2026-10-15.

The two numbers were computed by replicating the live reader exactly:
`SELECT key, json FROM state WHERE key LIKE 'curiosity.%' ORDER BY key LIMIT
200` (`residents.read_curiosities`, default `limit=200`, `store.query` at
`brain/src/brain/store/store.py:352-383`), then the
`status not in (archived, abandoned, resolved)` and `expires_at` predicates
of `:349`.

### 8.2 The census, counts by prefix only

Re-taken 19:41Z. `state` holds 377 rows, of which `curiosity.*` is 277.

```sql
SELECT CASE
         WHEN key LIKE 'curiosity.loom-%'          THEN 'curiosity.loom-*'
         WHEN key LIKE 'curiosity.reverie-%'       THEN 'curiosity.reverie-*'
         WHEN key LIKE 'curiosity.preoccupation-%' THEN 'curiosity.preoccupation-*'
         ELSE 'curiosity.OTHER' END AS prefix,
       json_type(json,'$.expires_at') AS exp_type,
       COUNT(*) AS n
FROM state WHERE key LIKE 'curiosity.%' GROUP BY 1,2 ORDER BY 1,2;
```

| prefix | total | ABSENT `expires_at` | present |
|---|---|---|---|
| `curiosity.OTHER` (NULL bucket, first) | 190 | 190 | 0 |
| `curiosity.loom-*` | 32 | 32 | 0 |
| `curiosity.reverie-*` | 21 | 21 | 0 |
| `curiosity.preoccupation-*` | 34 | **0** | **34** |

**Preoccupation at 34 of 34 present is the non-zero control**, and it is what
proves the `json_type(json,'$.expires_at')` accessor and the path spelling
are not themselves producing the zero on the other three prefixes.

Status split: loom open 4 / archived 22 / resolved 6; reverie open 3 /
archived 15 / resolved 3; preoccupation open 2 / archived 29 / resolved 3;
OTHER open 22 / archived 144 / resolved 24.

### 8.3 Has a new arm been written since the restart? NO. None was written.

Rows at or after 19:39:02Z: `curiosity.OTHER` 2, `loom-` **0**, `reverie-`
**0**, `preoccupation-` 0. Max `updated_at` on the three arm prefixes is
2026-10-15T19:34:44.566Z on all three, before the restart.

An `updated_at` bump could be the 300 s decay rewrite rather than a new arm,
so the stricter discriminator was taken too:

```sql
SELECT COUNT(*) FROM state
WHERE (key LIKE 'curiosity.loom-%' OR key LIKE 'curiosity.reverie-%')
  AND json_extract(json,'$.first_seen') >= '2026-10-15T19:39:02';
```

-> **0**.

Control against a free zero:

```sql
SELECT COUNT(*), MAX(updated_at) FROM state WHERE updated_at >= '2026-10-15T19:39:02';
```

-> **21 rows, max 19:43:57.614Z**, two of them `curiosity.*`. The new child is
writing to `state` and to `curiosity.*` keys, so the zero on the two arm
prefixes is a real zero and not a dead instrument. The bound was written to
the second without a trailing `Z` so the boundary second is admitted (the
`'.' < 'Z'` trap).

No `expires_at` duration is reported, because there is no new arm to report
one for.

### 8.4 A CORRECTION TO THE OWED-READ TERMS: `REFLECTIVE_EXPIRED` cannot arrive while the caps are full

The brief treated `REFLECTIVE_EXPIRED` (`"expired"`, `row_keys.py:3201`,
written on the pass row at `loom.py:225`) as a counter to wait for. **It
cannot arrive while the caps are full.**

`prepare()` returns `None` at the cap check (`loom.py:194`) BEFORE `expired`
is counted at `:199`, and `apply()` -- the only writer of `{"expired": ...}`
at `:225` -- is reached only through a `Pass`. So at 4/4 and 3/3, loom and
reverie write no `reflective_pass` row at all. The last loom pass was
2026-10-02T22:03:20.227Z and the last reverie pass 2026-10-02T21:01:45.494Z,
thirteen days ago, and zero since the restart.

Measured, `reflective_pass` rows by source: preoccupation 1,409 (newest
19:18:37.756Z), loom 33 (newest 2026-10-02T22:03:20.227Z), reverie 21 (newest
2026-10-02T21:01:45.494Z). `$.expired` present on 0 of all three;
`$.expired_arms` on 0. `reflective_nightly`: loom 36 / reverie 36, newest
2026-10-15T08:45:01Z, `live_arms` present 36/36, `expired_arms` present
**0/36**.

The query plan was asserted on the indexed form,
`SEARCH ledger USING INDEX ledger_source_event_id (source=? AND <expr>=?)`,
0.02 ms over 1,794,558 rows. Control: the ledger took 373 rows between
19:39:03.279Z and 19:43:23.741Z, so the table is alive.

**So the first falsifiable arrival is `REFLECTIVE_EXPIRED_ARMS` on the
2026-10-16T08:45Z NIGHTLY row** (`loom.py:366`), which does not gate on the
cap and should appear at value 0. Both counters are ABSENT with the
pre-restart baseline also ABSENT, so there is nothing to call moved, and they
have not ARRIVED either: the honest word is **ARRIVING-pending**, and the
nightly is the read.

### 8.5 A latent hazard for brief 190: the 200-row reader is now under the population

`read_curiosities`' `limit=200` is under the 277 `curiosity.*` rows in the
store, so **77 rows are invisible to `live_arms` today**.

All 77 fall in the non-arm `OTHER` bucket: the first 200 by key order are
`{OTHER: 113, loom-: 32, preoccupation-: 34, reverie-: 21}` and rows 201+ are
`{OTHER: 77}`. The same predicate with NO limit over all 277 gives the
identical loom 4 / reverie 3, so **the limit does not bite today**. Nothing
stops it biting once `OTHER` grows past the point where an arm prefix is
pushed out of the first 200 by key order.

**190's census and its live-count-equals-the-plan assertion must not be built
on the 200-row reader.** Recorded once here rather than re-litigated in the
brief.

### 8.6 The audit row

**`personality.md` audit row 4.3 (`loom, reverie`) moved in this push**, on
gx10-1's reading: its note is rewritten to say that 178 landed
2026-10-15T19:39Z, that new arms carry a shelf life (loom 5.00 d, reverie
2.00 d), and that the faculties are still starved -- now by held arms the
code fix cannot reach -- with `live_arms` 4/4 and 3/3 at the publish read and
no new arm written since. The repair is brief 190. Status stays LIVE. Row 11
also moved in the same push for task 188, which is recorded in
`docs/results/188-the-console-shows-one-session-unless-asked.md`.
