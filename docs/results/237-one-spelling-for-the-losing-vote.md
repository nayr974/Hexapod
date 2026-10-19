# 237: a losing gallery vote publishes its score and its margin

gx10-1, 2026-10-19. Serves **`docs/architecture/personality.md` section 2.1**
(the room model: faces, anonymous banks, identity rungs). **The 2.1 audit row
moves**: the row that carries the room model gains this task's instruments, the
score a refused vote now leaves behind.

## 1. Step 0: both cited lines verified in the hour, and the second is sharper than the brief

*Measured here* 14:29Z, before any edit.

**`gallery.py` `Gallery.match`** (def `:227` pre-edit) builds the best score per
label for **every** candidate **before** the threshold — its own comment says so
— and then discards the map:

```
by_label[label] = score                   # every candidate, BEFORE the threshold
if score < MATCH_THRESHOLD: continue      # :252, MATCH_THRESHOLD = 0.4 at :68
if best is None: return None              # <-- by_label, holding the losing best, is DISCARDED
```

**`track.py:997`**, in `vote()` (def `:981`):
`self.last_match_score = float(cos) if label is not None else None`.

**And the docstring at `:988-991` is the whole fault in one sentence**: a `None`
label means *"embedded, and the gallery did not name it", **which is a real vote
and the one unknown-stable counts***. So the **vote survives and only the number
is thrown away** — which is exactly why the night of results 231, Ryan followed
as `anon:` for 26 min 52 s, left no score anywhere. Nothing failed to record;
the one thing worth recording was the one thing dropped.

## 2. A brief premise that did not reproduce, and it makes the fault worse

The brief said the roster row carried `match_score`/`match_gap`. It did not.
`people.py:707-723` is **`_resolution_evidence`** — the detail of
`person.identity_resolved`, an event that fires **when an identity RESOLVES** —
and `room.RoomStage._person`, the roster-row builder, published no match score of
any kind. Both names were bare string literals, declared in **neither**
`row_keys` module. **So a night in which the vote never resolved could not have
carried a number even if `match` had published one.** Written into both
`row_keys` blocks so the next reader does not hunt for a surface that does not
exist.

## 3. What was built

23 mirrored names, **both `row_keys` modules in one commit** (`c751b481`), so the
mirror test cannot red in a file the change never touched.

* **On `room_now.roster[]`** (writer `room.RoomStage._person` ← `PersonEntity.sight`
  ← `Track.vote` ← `Gallery.match_detail`): `match_score`, **`match_best_below`**
  (the number 231 lacked), `match_below_gap` — **null for a one-label gallery and
  never 0.0**, because those mean different things.
* **`person.identity_edge`** — one row per transition per track, with
  `direction` ∈ {`named_to_lost`, `lost_to_named`} as a closed vocabulary.
* **`person.bank_append`** — one row per banking decision: the rung, whether
  merged, and the score.
* **The vote census on `tick_summary.stage_counters["persons.tracker"]`**:
  `votes`, `votes_cleared`, `votes_lost`, `votes_lost_no_candidate` and three
  bands. `BELOW_BAND_EDGES = (0.2, 0.3, MATCH_THRESHOLD)` — **the top edge is read
  from the constant, not retyped** — and the lowest band is **open at the bottom**
  because a cosine runs to −1 and a `0.0-0.2` bucket would silently drop every
  negative score. `below_band(0.4)` raises, so a cleared vote cannot land in the
  refusal census.
* `Gallery.match`'s **signature is unchanged** (a one-line projection of a new
  `match_detail`), so one production caller and nine test sites read it as before
  and there is still one scoring loop.

**Counters are CUMULATIVE FOR THE PROCESS, not per-tick** — the brief's "per-tick
counts" is corrected at the writer, in both `row_keys` blocks and here, so nobody
divides by the wrong denominator. A window is the delta between two scrapes of
one process, bounded by `tick_started`/`tick_stopped`.

## 4. THE DEFECT 237's OWN MEASUREMENT FOUND: a row emitted and destroyed

`RoomStage._maybe_write` drained `persons.last_events` **below its own early
`return`**, and `PersonsStage.update_stage` **replaces** that list every tick, so
an event emitted on a skipped write tick was **destroyed, not deferred**.
Verified by this session at origin before accepting it: `_maybe_write` `:960`,
the early `return` `:968`, the drain `:971`. Measured in a writer-built fixture:
`person.bank_append` **emitted 2, ledgered 0**, against `person.enter` 1/1 and
`person.minted` 1/1 on the same ticks.

The mechanism is the lesson: `_signature_of` is narrow by design and
`payload["events"]` filters to `ROOM_EVENT_TYPES`, so **an event that is an
INSTRUMENT rather than a room event was invisible to the signature deciding
whether its own row got written.** The three room-shaped events survived only
because each happens on a tick that moves occupancy or `who`.

Five existing types had been losing rows: `person.enter`, `leave`/`reappear`,
`identity_resolved`, `key_migrated`, `minted`, `attentive_flip`. The fix drains
unconditionally, in **its own commit** (`e61395f3`) so it reverts alone, and adds
**no duplicates** — events are edges and the list is replaced per tick.

**RYAN-DECISIONS 97, ruled "acceptable"**: the drain stays. The all-time landed
counts are **FLOORS, not totals**, because nothing ever counted the drops:
`attentive_flip` 9,760, `enter` 4,858, `leave` 1,750, `key_migrated` 1,428,
`identity_resolved` 1,096, `reappear` 776, `minted` 109. **This session declined
to estimate the increase from `state_writes 2,068 / state_skipped 137,796`,
because 2,066 of those 2,068 writes are heartbeats** — the camera had been off
since 12:05Z, so there were almost no signature changes, and quoting that as the
live ratio would be the peak-measured-in-another-regime fault. The camera-on read
is **armed**, not promised: `~/bench-archive/237/camera_on_counts.sh`, bounded at
the publish instant, writing to `camera-on-counts.txt`.

## 5. The receipt — FULL, and taken THROUGH the tracked wrapper

**gates237 GREEN**, `sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0
test-orders 0 test-clock 0`, 15:15:55Z → 16:25:06Z, HEAD `e61395f3`, TREE
`62c661c2`, `dirty-lines` 0 both ends, import-site 4 of 4 inside the worktree,
MIDGATE PASS own-cgroup=2, every per-gate census foreign=0.

**9,625 passed / 16 skipped**, all three orders identical, replay 5 passed / 2
skipped, `test-clock` 0 at all three offsets. **Reconciled per file** against
gates235's 9,571+16: **+54 = 31 new arms in `test_perception_losing_vote.py` + 23
new `test_row_keys` parametrised cases**, one per mirrored name.

## 6. The publish step line

**Span** (the 185 rule, from `git diff --name-only`): previous boot `2156a901`
tree `10853be0` → this boot `e61395f3` tree `62c661c2`; **10 paths, 8 code**.
Passengers: 237 alone.

Quiet gate **OPEN on five clauses**, re-read in the same call and chained on a
variable; his quiet printed as 962.2 s and not waited on. `restart_ordered.py`
exit 0 at 16:35:36Z — brain, **the store socket ANSWERED after 1.430 s on probe
2**, then perception. Live tree advanced to the **receipted** commit; all four
`.pth` shas unchanged; `porcelain 0`.

Done from the new children's own rows: brain child **2027119** with **3 fds** on
the store, `brain_started` at 16:35:34.283Z carrying **`commit=e61395f3`**,
perception's new child **`tick_started` at 16:35:40.163Z (+4.2 s)**.

## 7. THE WINDOW'S COST, from the tracked instrument

`tools/window_cost.py`'s **first real use** — CLAUDE.md had recorded that the rule
existed and nothing ran it:

```
window [2026-10-19T15:15:52, 2026-10-19T16:34:14]
  HIS turns (source in ('voice','web')): 1
  bare role='user' in the same window:   4   <- NOT his count
  ERROR runs: gates:not-voice 3 (reachy-iv 2, reachy 1); presence:... 1
  all-time controls: 142 at that gate, 15,423 runs rows
  COST: 1 of HIS turns, 3 faculty pass(es) eaten at gate gates:not-voice
```

Ryan came back mid-window (his 16:19:26.714Z turn) and spoke **once** into the
dead engine. Outage **78 min 22 s** = **69.2 min of gates + 9.1 min of engine
load**; the window ends at the **serve line**, not at `docker start`.

## 8. The reads, with the robot on

**231's 6b / 237 step 4 — the reading this task exists for.** Over 2 h 8 m since
the publish, one person, newest `tick_summary` (`json_each` on the literal-dot
stage key):

| | count | share |
|---|---|---|
| votes | **49,920** | |
| cleared (≥0.4) | 48,504 | 97.16% |
| **lost** | **1,416** | 2.84% |
| band `030_040` | 561 | **39.6% of losses** |
| band `020_030` | 660 | 46.6% |
| band `lt_020` | 195 | 13.8% |
| `no_candidate` | 0 | — |

**Both partitions close exactly**: `cleared + lost = 49,920 = votes`, and
`bands + no_candidate = 1,416 = lost`. **When the gallery refuses him it refuses
him narrowly: 39.6% of refusals were within 0.10 of the threshold and 86.2%
scored 0.20 or better.** Reported as bands throughout; a per-person cosine is
neither a threshold nor a distribution and no value appears here.

**`person.identity_edge`: 51 rows — 40 `lost_to_named`, 11 `named_to_lost`.**
Eleven times in two hours he dropped from named to lost and recovered. The first
row, 7 s after perception's first tick, read `was_status=identifying` →
`status=known`, rung `id:`, `match_score` CLEARED, `match_best_below` NULL
(correct — nothing lost when something cleared), `match_below_gap` NULL for a
one-label gallery **and not 0.0**.

**`person.bank_append`: 0 rows, correctly ARRIVING** — his bank is at
`K_PROTOTYPES`, so nothing appends. Not a broken writer: `identity_edge` moved on
the same path in the same window.

**224 step 5: HE ENTERED RECOGNISED.** `person.enter` on the **`id:`** rung at
16:35:42.368Z, `person.identity_resolved` 1.1 s later, also `id:`. The opposite
of the night 231 was written about.

**229's closing transition row: `16:19:52.571Z`.** Before it, ~140 consecutive
reads of `attempts 1-2, skipped 737-780, failures 1-2, backoff_s 30.0,
fail_class unreachable`. The transition tick itself is the mixed state —
**`attempts 404, skipped 342, failures 0, backoff_s 0.0, fail_class null`** —
then `skipped 0` thereafter. The outage ran **12:05:41.036Z → 16:19:52.571Z =
254.2 min (4.24 h)** and wrote **ONE** swallow row; at the pre-229 rate of
24.83/min that is **6,312 rows avoided, 6,312:1**. And **`outage_since` held
byte-identical `12:05:41.036Z` across all ~140 reads over four and a quarter
hours** — the stamped-once fix proven at scale, not merely across the two reads
the clock gate caught it with.

## 9. 235's owed read, discharged here, with a structural finding

The brief required 235's first FULL receipt **through** `tools/window_receipt.sh`
with `docker inspect` either side. This was it, its first production run.

| | |
|---|---|
| before | `Status=running StartedAt=2026-10-18T21:14:57.941434608Z Restarts=0`, `/v1/models` **200**, **no guard timer armed** |
| after | `Status=running StartedAt=2026-10-19T16:25:06.392846482Z Restarts=0`, `/v1/models` **200**, guard timer **0 lines** |

It behaved as built: printed what its derivation resolved (tree, the venv's
provenance via `--git-common-dir`, the store with the explicit note that it is
**not** derivable from a repo root), classified FULL from the tracked tool with
all seven perception paths named, captured `pre-state: running TierA=200`,
**armed the guard at 15:15:52.010Z and only then stopped the engine**, and the
guard's real `ExecStart` read `argv[]=/usr/bin/docker start qwen38-flash` —
**exactly what 235's stubbed test asserts**, so the stub and the production unit
agree.

**AND THE FINDING A STUB COULD NOT PRODUCE: `GUARD_MIN=70` is structurally too
short.** The wrapper cancels the guard only on a **confirmed-up** finish, and
confirmation means polling until the engine **serves** — which took **558 s**
after `docker start`. So the guard fires inside the serve wait whenever the gates
exceed **60.9 min**; tonight they ran 69.2, so it was **always** going to fire.
Both ran `docker start`: the wrapper at 16:25:06.372Z (the engine's `StartedAt`),
the guard at 16:25:52Z as a **no-op** on a running container, and the wrapper's
"guard disarmed (clean finish)" at 16:34:21.535Z was 8.5 min **after** the guard
had already fired. Harmless — a double start is idempotent and an engine back
early is better for Ryan — but the margin was accidental. **OWED: `GUARD_MIN` to
90**, which is the `arm_watcher` ceiling (85 min) plus the load.

## 10. Instrument faults

**This session's, three:** an unbounded `tick_summary` query that dumped ~160 rows
where the transition is three; `COUNT(*)` inside a concatenated `GROUP BY`
(`aggregate functions are not allowed in the GROUP BY clause`) — **the same shape
fixed in another script an hour earlier**; and the first version of the armed
camera-on read printed **"DONE — this read is complete" over three SQL errors and
zero data, exit 0**, which would have made RYAN-DECISIONS 97's owed read look
discharged while measuring nothing. The last was caught only by driving the
**success** branch; WAITING and the usage refusal both behaved. Repaired by
counting every query's output and printing `NOT DONE: after=N before=N` when
either half is empty.

**The build agent's eleven**, four of one family — a pattern wider than its
subject, each caught by an assertion failing **with its matched set printed**:
`arm_guard` is a substring of `disarm_guard`; **`docker start qwen38-flash` is a
substring of the armed unit's own argv**, so a reader returned the `systemd-run`
line and two arms compared the arm against the disarm, surviving only because the
indices cancelled; `arm_guard` legitimately clears a stale timer *before* arming,
so "the disarm" has two matches with opposite meanings; and a sentence asserted
as a contiguous substring that the subject wraps across two `echo` lines, so a
**true** claim failed. Plus `"pid": pid` in the banking row — the leftover
search-loop variable, i.e. **a different person's pid** on any multi-bank gallery,
caught by re-reading its own insertion. And the one worth the most: it nearly
certified "one row per decision" from `rig.events`, an **in-memory list**, having
never queried the `ledger` table — and the table query is what found section 4.
The instrument reported the attempt, not the result.

## 11. Privacy

The loser is **a score and a margin and nothing else** — no label, no key, no
pid, no counter named after anybody. Asserted on a real row. One overclaim was
corrected at the writer: the edge row's `key` **is** the entity's own key, so
through the 600 s identity linger a `named_to_lost` row still reads `id:Ryan`;
the case the rule is about — a stranger whose face nearly matches a named person
— produces **no** `named_to_lost` edge, and its score reaches only
`match_best_below` on its own `tr:`/`anon:` row. `entities.merged_into` is not
available at the absorb site, so the row carries the survivor's **rung** and
names its resolver and staleness (`gallery.retired@60s`); **the survivor's
identity was not put on the row, and whether it should be is Ryan's call.**

## 12. OWED

1. **The unknown-face read**: the losing-vote number on a **stranger**, which is
   the case the privacy arm is about and which one enrolled resident cannot
   produce. `match_best_below` on a `tr:`/`anon:` row.
2. **`person.bank_append` is ARRIVING**, not measured — it needs a bank below
   `K_PROTOTYPES`, i.e. a new or partly-filled person.
3. **RYAN-DECISIONS 97's camera-on row counts** by type beside the floors in
   section 4. The read is armed and bounded at 2026-10-19T16:35:36.
4. **`GUARD_MIN` to 90** (section 9).
5. **230 step 5** — still UNMEASURED; it needs a turn of his inside a restart's
   warm-up gap, and this publish's gap held none.
6. **232 step 5** at the 2026-10-20 08:45Z nightly; whether the 3-day edge is
   inclusive has **not** been read and is not assumed.
