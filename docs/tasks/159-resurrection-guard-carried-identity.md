# 159 — the resurrection guard must cover a CARRIED identity, not only a voted one

**Box: gx10-1.** The measurements behind this brief were taken on gx10-1 and the
golden replay recordings exist only there (`~/bench-archive/31`), so the arms
below can only be driven on that box.

**Results path:** `docs/results/159-resurrection-guard-carried-identity.md`

## Why this exists

Ryan, 2026-10-09: the robot stopped tracking his face. Ryan, 2026-10-13: *"let's
fix that bug instead of a workaround."* RYAN-DECISIONS 60 ruled the root fix is
perception's: `entity_key`'s top rung tests `track.status == STATUS_KNOWN and
track.label` while `track.carried_identity(now)` still returns the name, so the
roster key falls to `anon:<pid>` for a person perception can still name, and the
social layer's `best_focus` gets 0.0 for a key with no history.

**That rung is held, and 159 is its prerequisite.** With the rung fixed and
nothing else changed, a different person would publish `id:Ryan` — measured, not
feared (commit `79c1fe55`, `tests/rules/test_perception_entity_key_rung.py`).
Two paths:

- **Absorption onto a live track.** Association is
  `ASSIGN_ALPHA_IOU*iou + ASSIGN_BETA_EMBEDDING*cos >= 0.30` (the bar is
  `0.6 * 0.5`, derived at `track.py:220`). An overlap of 1.0 contributes 0.4 and
  clears the bar **on geometry alone**, whatever the embedding says. A stranger
  at his bbox joins the same `track_id`, keeps his pid, `misses == 0`, and
  `carried_identity(now)` answers with his name. **159 does NOT close this.** No
  threshold can: results 36 F measured his own bank spreading to 0.4215 while 15
  of 68 phantoms clear 0.40. It is recorded here so the next reader does not
  mistake 159 for a complete answer.
- **Resurrection of a dead track.** `track.py:1125` is `if dead.status ==
  STATUS_KNOWN:`, guarding a `cosine(...) < RESURRECT_MIN_COS` refusal. The
  comment three lines above states the intent: *"a DIFFERENT person standing
  where a known track died must NOT inherit its identity history."* Task 36 H.1
  added a state that **carries** an identity and is not `known`: `uncertain`.
  **This is what 159 closes.**

Measured both arms with a synthetic stranger vector at cosine 0.0 from the
enrolled one:

| dead track's status | outcome today |
|---|---|
| `known` | correctly refused; the stranger gets a fresh `tr:` track, `was_known_as` None |
| `uncertain` | **resurrects the SAME `track_id`**, inherits `was_known_as`, inherits the pid, on overlap 0.2 alone, 30 s wide, **no cosine check at all** |

Reachable in his house: a hand or a chin on the hand for a few seconds puts the
track in `uncertain`, he leaves, somebody sits down within 30 s.

**The hazard is already partly shipped, which is the honest frame.**
`carried_identity` already reaches two live surfaces — `identity_last_seen[name]`
(`people.py`) and the ledger's `identity_pid`. So today a stranger can already
inherit his pid and his last-seen clock. 159 does not create the exposure; the
held rung would widen it onto the brain's NAMED surfaces, where the robot would
address and focus someone else as him.

## Goal

The resurrection refusal applies whenever the dead track CARRIES an identity,
not only when it was voting for one at the instant it died.

## The candidate

`track.py:1125`, `if dead.status == STATUS_KNOWN:` becomes a test on the carried
identity — `dead.carried_identity(now) is not None` is the candidate, read
against `in_identity_linger`'s two clauses before it is written:

```python
if self.was_known_as is None or self.identity_lost_at is None:
    return False
if self.dead_at is None:
    return True
return (now - self.dead_at) <= IDENTITY_LINGER_S
```

For a DEAD track the clock applies, so `carried_identity` is bounded by
`IDENTITY_LINGER_S` here — unlike the live-track case, where it returns True with
no arithmetic (deliberately: results 36, twenty minutes of a hand over the face
must not expire). **State that asymmetry in the code**, because a reader who
carries the live-track intuition into this line will think the guard never
expires.

**This changes association behaviour**, which is why it is its own task rather
than a line in the rung's commit: a dead `uncertain` track that previously
resurrected on overlap alone will now need the cosine too.

## Steps

1. **Read before writing.** `track.py`'s resurrection block whole, `RESURRECT_MIN_COS`,
   `in_identity_linger`, `carried_identity`, and every caller of the block. Every
   `file:line` in this brief was read on 2026-10-13 between 06:00Z and 06:30Z;
   **re-read each one** — this tree's line numbers moved several times that night,
   and a citation not read in the hour it is written is a guess.
2. **Apply the candidate**, with the live/dead asymmetry written at the site.
3. **Drive the three arms, red first.** The test must fail on the pre-fix line,
   with the anchored `FAILED ` line and its assertion text recorded in the
   results. `git stash` is forbidden (the stash stack is shared with every
   worktree on this box); revert from a `cp -p` copy and prove the restore with
   `diff -q` and sha256.
4. **Run the perception replays on gx10-1** and read their report against their
   own log, not instead of it. `faces_feed.rebuilds` must EQUAL the fresh-frame
   count or the detector did not run on every fresh frame; stderr's byte count
   and sha against the known-healthy 826-byte string; the overlay applied to the
   tool and never around pytest.
5. **The four gates**, engine-stopped, announced to gx10-2 before the stop, with
   the restart owned by a transient timer armed before the `docker stop`.
6. **Results**, then the rung as the next task.

## The arms, and the legitimate case is the one that decides it

| arm | input | required |
|---|---|---|
| A | dead track `uncertain`, carrying a name; stranger at cosine 0.0, overlap 0.2 | **REFUSED** — fresh `tr:` track, `was_known_as` None, pid not inherited |
| B | dead track `known`; stranger at cosine 0.0 | refused (unchanged today) |
| C | dead track `uncertain`, carrying a name; **the SAME face** returning inside 30 s at cosine >= `RESURRECT_MIN_COS` | **RESURRECTS** — same `track_id`, `was_known_as` intact |
| D | dead track with no carried identity (`was_known_as` None) | unchanged by this guard; whatever it does today, pinned |
| E | dead `uncertain` track whose linger has EXPIRED | the carried identity is already None, so the guard does not apply; pinned so the expiry's meaning cannot drift |

**Arm C is the acceptance criterion, not arm A.** Arm A alone is satisfied by a
guard that refuses everything, which would break re-identification after every
blink and is a worse robot than the bug. A test where a correct guard and a
refuse-everything guard agree proves nothing; C is where they part.

**Arm D is the untidy one** and must not be skipped: the fixture where a wrong
reader and a right one agree is usually the tidiest, and this is the case that
says whether the change is scoped to carried identities or has quietly become a
change to all resurrection.

## Measurements to record

- The three stranger arms with the cosine used and the overlap used — **as a
  threshold crossing or a distribution, never as a position**: a bbox is a
  coordinate about his home.
- All vectors **synthetic**. No embedding, gallery vector or per-person cosine
  about a real person goes into a fixture or a results file; report thresholds
  and distributions only.
- The fixtures are built by **calling the writer** (task 36 H's rig,
  `_rig`/`_run`/`_roster_row`, imported not copied). Nothing sets `status`,
  `label`, `was_known_as` or `pid` by hand; the demotion is driven by feeding a
  drifting embedding until the real clause lets go. A hand-written stand-in for a
  writer's type has broken eight call sites at once on this repo.
- `identity_let_go` and `key_demoted_from_id` before and after, from
  `tick_summary.stage_counters` — the pair landed in `79c1fe55`.
- The replay counters pre- and post-change, with **byte-identical stated as such
  if that is what happens**: on `79c1fe55` the golden recording was byte-identical
  across the change, so the replays did not exercise it and the unit test is what
  did. Say so rather than letting a green replay imply coverage.

## Acceptance

- Arms A and B refuse, **arm C resurrects**, D and E pinned.
- The red run on pre-fix code is in the results with its assertion text.
- Perception replays green on gx10-1, read against their own log.
- Four gates green, `sum-of-exits 0`, on the union tree after any rebase.
- `make lint` 0. The four `.pth` sha256s unchanged across every gate.
- The results file states plainly that **absorption onto a live track is NOT
  closed by this task**, with the geometry-alone measurement, so nobody reads 159
  as making the rung safe by itself.

## THE STOP CONDITION

**If arm C cannot be made to pass while A and B refuse — i.e. if no criterion
separates the same face returning from a stranger arriving — STOP AND REPORT
rather than shipping either.** A guard that refuses the legitimate return is a
robot that forgets him every time he turns his head; a guard that admits the
stranger is the robot calling someone else by his name. Neither is shippable, and
the finding that they cannot be separated at this layer is a result worth more
than a guess at a threshold.

**And if the fix requires touching the association scoring itself** (the
`0.4*iou + 0.6*cos` bar rather than the resurrection refusal), stop and report:
that is a change to how every track is matched, it would reach phantom
suppression and the churn metric, and it is not in this brief's scope.

## Out of scope, named so it is not drifted into

- `entity_key`'s rung — the next task, and it waits on this one.
- The absorption path.
- `occupancy` bucketing on `identity` and `room_now.people` reading 0 — a
  separate decision about what `people` should count for a carried identity. The
  key fix does **not** restore it; `occupancy` buckets on `identity`, not on the
  key.
- `brain/social/moment.py`'s migration follower and `room.py`'s roster redirect —
  both ruled workarounds (RYAN-DECISIONS 60).
- The ledger's inverted migration direction — real, mine, its own commit.

## Ryan's open judgement

RYAN-DECISIONS 62: should the robot keep a carried-but-unvoted name on a
continuous track, or drop it as today? **The rung waits on this brief, not on
62** — the guard is right either way, because a stranger inheriting his pid and
his last-seen clock is wrong under both answers.
