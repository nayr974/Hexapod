# The four in-room reads, 2026-10-13 19:28:12Z → 19:37:32Z (gx10-1)

**165 IS A RESULTS-ONLY NUMBER WITH NO BRIEF.** These four reads were carried
on this box's queue as "needing Ryan present". They have no brief of their own
and no brief numbered 165 exists or is owed. Author: the gx10-1 worker session.
Nothing here is Ryan's word.

**RENUMBERED 164 TO 165 ON 2026-10-13 BY THE PLANNING SESSION'S RULING, AND THE
REASON IS WORTH KEEPING.** This file was first filed as `164` because the work
had no brief and 164 looked free from this box. It was not: brief 164 is
gx10-2's `facing: false` task, and `docs/results/164-facing-false-has-no-caller.md`
is its results file. For a few hours two results files carried the number, which
is how a grep for a figure in "results 164" ran against one file and answered
confidently about the other — the collision was the only reason either read
looked wrong. 164 stays with the brief, which is task 148's rule (the brief's
name is canonical); this file took the next free results number instead of a
qualifier. gx10-2's §6 holds the `facing: false` discrimination; this file holds
the four in-room reads taken while Ryan was present. Neither contains the other.

**Presence held throughout.** At the last read (19:37:32Z, `room_now.updated_at`
19:37:32.466Z): `n_present` integer `1`, `people` integer `1`, `names` array
len 1, `roster` len 1 with its one entry at rung `id:`, `status=known`,
`in_view=True`, `present_s=1745.7` — continuously present ~29 min. Every
`json_type` was read before its value.

## 0. WHY THIS READ HAPPENED AT ALL, AND THE ZERO THAT DELAYED IT

The four reads were filed as blocked on Ryan's absence on the evidence that
`room_now.people` "has read `len 0` throughout". **`room_now.people` is an
INTEGER** (`1` at every sample here), and `json_array_length` on an integer
returns `0`, indistinguishable from an empty roster. `gates.py:446-456` reads
both shapes deliberately; this box read the one shape it is wrong to read, and
then reasoned from it for hours. CLAUDE.md already names that exact key as the
example of the fault.

**The cost was the quiet kind** (gx10-2's framing): it blocked nothing loudly,
it filed four tasks as waiting on an absence that was a type error. Two of the
four turn out not to have needed his presence at all, and one of those is
already complete.

## 1. THE RUNG'S DEMOTION ARM — **FIXED AND LIVE. THE PREMISE WAS WRONG.**

This box's own brief said "that rung is held". It is not.
`perception/src/perception/people.py:526-530`, function `entity_key` (declared
`:378`), read in this hour:

```python
    if (name := track.carried_identity(now)) is not None:
        return f"id:{name}"
    if track.pid is not None:
        return f"anon:{track.pid}"
    return f"tr:{track.track_id}"
```

The top rung asks `carried_identity(now)`, not the status word — which is
exactly the fix decision 60 called for. Provenance, same call: commit
**`5c39abd9` 2026-10-13 06:54:20Z** *"the entity-key rung asks the name the
track can still CARRY, not the one it is voting this tick"*, on `3b0c6ce2`
06:31:16Z; `people.py` mtime 07:54:52.503Z; **perception child PID 1095587
started 2026-10-13T12:25:43.650Z** (from `/proc/stat` btime + field 22), cwd the
live tree the four `.pth` files point at. **Live ~7.2 h.**

### The census, read with the ledger's RAW direction

`_ledger_event` canonicalises `key` and stamps `retired_from`, so a demotion
`id:Ryan -> anon:X` is written `key=id:Ryan retired_from=anon:X
was_key=id:Ryan` — **which reads as a promotion.** The raw direction is
`COALESCE(retired_from, key)` against `was_key`, by rung.

* Denominator: **81,872 ledger rows today**, 169 carrying `was_key` or
  `retired_from`; all-time control 5,941.
* **Raw-direction demotions today: exactly 12**, every one `person.key_migrated`,
  all between 01:53:42.865Z and 07:30:53.717Z — i.e. **all before the fix
  reached disk at 07:54:52Z.** These are the 12 previously measured.
* **Since the last one: 0 demotions against 25 `person.enter`. Since the restart
  that loaded the fix: 0 against 21.**
* **Non-zero controls, same window, same table, same writer:**
  `person.identity_resolved` 6, `person.key_migrated` 6, 33,324 ledger rows. The
  identity pipeline is alive and writing migrations; the zero is measured.
* Rate before the cut: **12/48 = 0.250 demotions per `person.enter`** (prior
  0.30, same order).
* **The state that would change this number:** a track whose gallery vote lets
  go while `carried_identity(now)` still answers. A revert of `5c39abd9`, or a
  perception restart on a tree without it, brings the 12-per-6-hours back.

### Live sampling, with an instantaneous witness beside every windowed count

Two 1 Hz samplers (`mode=ro`, never `immutable=1`): 450 samples
19:29:26→19:37:02Z and 368 samples 19:30:56→19:37:03Z. Exhaustive cross-tab,
3 cells over 368 samples:

| n_present | `in_view` | `status` | `names` len | `identity_states` | scene `who` rung | n |
|---|---|---|---|---|---|---|
| 1 | True | `known` | 1 | non-empty | `['id']` | **322** |
| 0 | **False** | **`known`** | **0** | **empty** | **`['id']`** | **38** |
| 0 | — | roster EMPTY | 0 | empty | `[]` | 8 |

Raw-direction demotions in the window: **0**. Non-zero control that the sampler
sees writes at all: `person.attentive_flip` 12, `social.initiate` 5,
`social.opening` 5, `social.l4` 4, `social.act` 4, `social.gaze_policy` 4,
`social.decision` 2, `social.openness` 2, `social.outcome` 2, `person.leave` 1,
`person.reappear` 1. The instantaneous witness is the roster entry's own
`in_view` plus `last_seen_age_s` (p50 0.0, max 40.9 s), read per sample beside a
monotone `present_s` (505.2 → 1716.0, no restart inside the window).

### **A SECOND, DIFFERENT "NOBODY HERE" SURVIVES THE RUNG FIX — NEW, UNCLAIMED**

One `n_present==0` episode, **19:31:49 → 19:32:35Z (46 s)**, `person.leave`
19:32:27.281Z, `person.reappear` 19:32:35.565Z. **For 38 of those 46 s the
roster still held the `id:` key at `status=known` with identity set, and the
scene row still read `who` at rung `id:`, while `n_present`=0, `people`=0,
`names` EMPTY and `identity_states` EMPTY.**

So the brain's context block can still say "nobody here" about a named, rostered
man — **by the `in_view` detection-gap path (`age_s <= 4.0`), not by a key
demotion.** CLAUDE.md already records that `n_present 0` is a different zero
from the keying fault's; what is new is that **`names` emptying and `people`
reading 0 on that same path is the part that reaches the brain's context
block**, and `occupancy`/`names` bucketing is explicitly OUT of 159's scope.
This is a finding for whoever owns the next rung task and is claimed nowhere.

## 2. TASK 159'S RESURRECTION ARM — **THERE IS NO IN-ROOM ARM. MY BRIEF WAS WRONG.**

`docs/tasks/159-resurrection-guard-carried-identity.md` (192 lines) read whole;
`docs/results/159-...md` (399 lines) read at its arms and Declined sections.
`grep -niE 'in-room|in room|live arm|with ryan|present'` over the results →
**0 matches**; the task names no in-room arm.

The criterion, verbatim: *"**Arm C is the acceptance criterion, not arm A.** Arm
A alone is satisfied by a guard that refuses everything, which would break
re-identification after every blink and is a worse robot than the bug."* And
the task **forbids** a live arm by construction: *"All vectors **synthetic**. No
embedding, gallery vector or per-person cosine about a real person goes into a
fixture or a results file."*

**The criterion is already met and recorded** — results 159: *"ARM C IS THE
ACCEPTANCE CRITERION AND IT PASSES."* A/B refused at cos 0.0, C resurrects at
1.0, C2 refused at cos 0.30, E structurally unreachable
(`RESURRECT_WINDOW_S 30.0 < IDENTITY_LINGER_S 600.0` off the same stamp).

**So his presence buys this arm nothing, and it should come off any list of
reads that need him.** What the live box adds: the guard is live (`track.py`
mtime 12:25:41.798Z, commit `428e55ed` 11:02:25Z, perception started
12:25:43.650Z) and no resurrection-shaped event occurred in the window.

## 3. THE HELD QUEUE'S FIRST WAITING WANT — **STILL WAITING, AND ITS INSTRUMENT IS WRONG**

Criterion verbatim, `docs/results/158-decision-engine-shadow.md:655-662`:

> **Three changes are new on the live act path and have never run on a box:**
> the candidate on the decision dict, the held row's `agenda_ref` with its
> flush-site resolution, and the openness threading. […] the held-queue one is
> the only one whose effect needs a want to WAIT for an opening before it can be
> read at all — so its first evidence is an `l4` row carrying a non-empty
> `agenda_id` on a want that was held, which is a query and not an absence of
> errors.

Reading at 19:36:23Z, presence `n_present=1`, roster 1 at rung `id:`,
`present_s=1618.0`:

* **Queue depth 0.** The moment state row's `held` is `json_type` **array, len
  0**, `updated_at` 19:35:00.456Z, 24 s before the read. Non-zero control on the
  same row: `openness=engaged`, 12 top-level keys each printed with its type,
  4,139 bytes — the row is live and the reader is not blind.
* **The hold mechanism IS running with him present: 79 holds in the hour**
  (`social.initiate.held` 299 @18:35:12.934Z → 378 @19:34:36.731Z; 26 rows in
  60 min, 6 in 10 min, `refused {}` on every row).
* **THE CRITERION'S NAMED QUERY IS A CONVINCING ZERO BY CONSTRUCTION.**
  `social.l4` has **4,404 rows all-time and `$.agenda_id` non-null on 0 of
  them** — the key has never existed on that row type. Its live key set:
  `admitted, call_ms, cap, event, job, kind, note_chars, opening, reason, rung,
  run_id, tier, ts, used, who`. **Non-zero control for the identical query
  shape: `social.submit` carries a non-empty `agenda_id` on 1,931 of 1,931**
  (`submit.py:258,275` ← `l4.py:496,522` ← `perform.py:165`).
* Three performances with him present — `social.submit` 19:01:19.618Z,
  19:17:04.841Z, 19:27:44.019Z — each with a non-empty `agenda_id` (**length 33
  reported, value withheld**: `agenda.Item.ident()` carries his subject text)
  and a non-null `run_id`, each in the same second as an initiate row with
  `decided=2`. `social.act` in 60 min: 18 composed/standin_tick delivered, 3
  remark delivered, 6 remark not delivered.
* **NOT CLOSED, and not reported as closed.** Nothing on the performed path
  records that a want *was held*: `agenda_ref` lives only on the state row's
  held entries (`candidates.py:282,372`) and appears on 0 ledger rows in 60 min;
  `agenda_id` is non-empty on 1,931/1,931 submits **including before the fix
  landed**, so it cannot discriminate a held-then-flushed want from a fresh one;
  a source grep over `brain/src/brain/social` and `mind/src/mind` finds no
  `was_held`/`flushed` field anywhere on the act path. **The
  drain-at-an-opening half is UNREADABLE with today's rows — neither confirmed
  nor refuted.** That is the finding: 158's first-evidence query cannot produce
  its own evidence, and a reader running it gets a zero that means ABSENT.
* Window denominators: 1,839 ledger rows in 10 min (all-time 1,564,960), 7,076
  in 60 min, with a full event census printed.

### Two corrections this arm produced

1. **`held` NAMES TWO DIFFERENT QUANTITIES ON TWO SURFACES.** The
   `social.initiate` ledger row's `held` is the **process-lifetime cumulative
   count** (`self.held = 0` at `moment.py:1613`, `+= 1` at `:2090`, passed at
   `:1967`); the **depth** is the state row's `held` ARRAY (`held=list(self._held)`,
   `:1326`). **378 against 0.** A reader taking 378 as a depth sees a 378-deep
   queue against a cap of 5. This is the `a-name-two-components-both-spell`
   family, inside the surface built to measure the thing.
2. **D3 cannot be the drain path today:** all 9 `social.decision` rows in 60 min
   (48 all-time) read `consumed: 0`, `fallback_reason: not_configured`, `chosen`
   NULL. The decision engine has no client on this box, so D3 has never held or
   dropped anything here.

## 4. THE HOLD FIX'S TWO-REQUEST SOCIAL RUN — **LIVE, AND IT WORKED**

**Is the fix live? From the running child's provenance, not assumed.** Brain
wrapper PID 1328110 (`uv run brain`), **child PID 1328114 started
2026-10-13T16:09:27.870Z** (`/proc/stat` btime + field 22), cwd the live tree,
imports via `_editable_impl_brain.pth`. `gateway.py` mtime **05:33:45.438Z**,
its `.pyc` 05:33:57.997Z — **both before the child started.** Fix commit
**`f79bf1c5` 2026-10-13 04:33:47Z** *"the speech hold knows whose it is: a
social run's own continuation is no longer held by its own hold"*.

The code reads as designed: `_check_ambient_hold` asks
`_is_holder_continuation(hold, req)` **after** `held()` says yes, exempting on
**OWNER + BURST** (`hold.is_held_for(tags["run_id"])` AND `BURST_TAG` tested for
PRESENCE, not truthiness), and **fails CLOSED** — absent or unreadable tags
leave the request held. That direction is load-bearing because
`SpeechHold.admission` is a fifth holder that never calls `hold()`
(`held()` True with `since is None` and no owner), so an exemption that did not
fail closed on a missing owner would have been a blanket exemption by accident.

Multi-request runs identified by `decode_pacing.$.requests` (written only when
`run.bursts > 0`, `engine.py:5126`; `bursts is null` means not paced).
Denominators: all-time 3,685 rows carry the field, 2,216 are `>= 2`; **since the
child started, 17 carry it and 4 are `>= 2`**.

| run | FINAL at | gate | admission_priority | state | room (`body.speaker`) |
|---|---|---|---|---|---|
| `rba45ccb659d5` | 16:41:18.181Z | `gates:not-voice` | **20 (social)** | **FINAL** | 142,336 samples, **8.896 s played** |
| `r7f9411395e35` | 17:13:29.514Z | `gates:not-voice` | **20 (social)** | **FINAL** | 80,896 samples, **5.056 s played** |
| `rbc3cd52021cf` | 19:01:36.929Z | `gates:not-voice` | **20 (social)** | **FINAL** | 95,232 samples, **5.952 s played** |
| `r2ac1f83581aa` | 19:02:03.172Z | `presence:present rest:awake floor:solo` | 100 (voice) | FINAL | 139,264 samples, 8.704 s played |

All four `mode=first_clause_hold`, `requests=2`, `abort_used=True`,
`continuation_bound_hit=None`. **3 of 3 two-request SOCIAL runs reached FINAL,
none ERROR, and the room heard all three.** `spoken_ms` was deliberately NOT
used — it is PRODUCED audio; the room is `body.speaker`'s
`samples_out`/`played_s` (10 such rows since, 224 all-time). `$.clauses_played`
exists on 0 rows all-time, so the Pi-side field is not in this store and was not
fetched from the Pi.

* **Errors since the fix: 6, and not one is `AmbientHeld`** — all six
  `TierUnavailable` at 17:25:46, 17:37:51, 17:48:21, 17:59:45, 18:11:53,
  18:22:35Z, which are this box's own receipt window and unrelated. States
  since: PENDING 17, STREAMING 11, FINAL 10, ERROR 6, ABORTED 1 over 45 rows
  (all-time 13,118). **READ AT 19:3xZ AND SUPERSEDED BY SECTION 7 THE SAME
  HOUR:** the clause-5 receipt window that carried this file added nine more
  `TierUnavailable` rows (19:43:58 to 20:35:27Z), so the count since
  `f79bf1c5` is **15, not 6**, and the state tally has moved with them. The
  claim's substance survives unchanged — all nine new errors are
  `TierUnavailable` and not one is `AmbientHeld`, so the bounded zero still
  holds — but the figures above are a reading of 19:3xZ and are quoted with
  that stamp or re-run. Section 7 carries the nine with their filter.
* **NON-ZERO CONTROL, the pre-fix population, same query:** `runs.error LIKE
  '%ambient%'` = **38 all-time**, most recent **`r6c9cee5be8a9`
  2026-10-13T04:31:20.555Z**, `state=ERROR`, `gate=gates:not-voice`,
  `admission_priority=20`, and **that run's own `decode_pacing` row carries
  `requests=2`**. The last `AmbientHeld` death is **2 min 27 s BEFORE the fix
  commit**; zero since. The zero is bounded by a population that demonstrably
  produced non-zeros under the same query.
* **The state that would change these numbers:** an `AmbientHeld` row appears
  the next time a tier-a/b request at priority ≥ `AMBIENT_PRIORITY` arrives
  under a hold it does not own — a non-burst ambient call from the holding run,
  a burst whose `run_id` tag does not match the owner, or a hold with no owner.
* **Scope caveat:** `conv.muted` read **True on 368 of 368 samples** and
  `conv.state=idle` throughout, so the three surviving runs are from
  16:41/17:13/19:01 and **no two-request social run occurred inside the 9
  minutes watched.** The verdict rests on the bounded population, not on the
  sampling window.

## 5. SCORECARD, AND WHAT THIS REFUTES

| arm | status |
|---|---|
| 1. The rung's demotion arm | **COMPLETE — refutes its own premise.** Fix landed `5c39abd9`, live since 12:25:43Z; 12 demotions today all ≤07:30:53Z, **0 since against 21–25 `person.enter`**, 6+6 non-zero controls, 818 live samples with 0 demotions. |
| 2. 159's resurrection arm | **CANNOT BE DONE — there is no in-room arm.** All vectors synthetic by the task's own rule; criterion already recorded PASSING. Comes off the list. |
| 3. The held queue's first want | **READ COMPLETE; ARM STILL WAITING.** Depth 0, 79 holds in the hour, and the criterion's named row (`social.l4.agenda_id`) **does not exist** — 0 of 4,404 against 1,931/1,931 on `social.submit`. Unreadable, not refuted. |
| 4. The hold fix's two-request run | **COMPLETE.** Live by provenance; **3 of 3 FINAL with 8.896/5.056/5.952 s played into the room**; 0 `AmbientHeld` since against 38 all-time, last at 04:31:20Z. |

**Refuted by this read:** (a) "that rung is held" — it is landed and live, and
every consequence the read was looking for did not happen in 818 samples or
7.2 h; (b) 159 has no in-room arm and never did; (c) the predicted pair
`people=0` with `n_present=1` was **not** observed — the inverse pair was, with
the roster intact at rung `id:` for 38 s, which is a different and unclaimed
fault; (d) 158's first-evidence query names a key that has never existed on the
row it names.

**Method note:** the ledger's raw-direction read
(`COALESCE(retired_from, key)` vs `was_key`) is what makes the 12-vs-0 split
visible at all; the naive reading shows those same 12 rows as **promotions**
(`anon→id`).

## 6. INDEPENDENT RE-VERIFICATION BY THE ORCHESTRATOR, 19:4xZ

The three load-bearing claims — the two that refute this box's own premise and
the one bounded zero — re-read by hand after the agent's report, in the call
that printed them:

* `perception/people.py:526-530` in the **live tree** reads
  `if (name := track.carried_identity(now)) is not None: return f"id:{name}"`.
  `git log --oneline -1 5c39abd9` → *"the entity-key rung asks the name the
  track can still CARRY, not the one it is voting this tick — the robot stops
  looking away from a face it is looking at"*. `people.py` mtime
  `07:54:52.503Z`; perception child **pid 1095587 started Tue Oct 13 12:25:43
  2026**. Fix live. **CONFIRMED.**
* `social.l4`: **4,407 rows, `agenda_id` non-null on 0.** `social.submit`:
  **1,932 rows, non-null on 1,932.** **CONFIRMED** — and the counts have moved
  since the agent's read (4,404/1,931), which is a live table behaving, not a
  disagreement. The zero is structural, not a sampling artefact.
* `runs.error LIKE '%ambient%'`: **38 all-time, newest
  2026-10-13T04:31:20.555Z, 0 since the brain child's 16:09:27Z start.**
  **CONFIRMED.**

Re-verified because these three are what the record rests on, and because an
agent handed a hypothesis tends to return it confirmed. Here it returned two of
them **refuted**, which is the opposite failure mode and the reason the reads
were delegated rather than reasoned about.

## 7. THE RECEIPT THIS WINDOW CARRIED, AND WHAT IT COST HIM

The reads above ran 19:28:12Z → 19:37:32Z and the window opened when their
agent exited, at 19:43:52Z. It has now closed GREEN. The receipt and the
window's cost are recorded here because this file is the only record that
holds both ends of the same hour.

### The receipt: GREEN

Unit `hexapod-164-receipt`, TREE `307827937a256a466a04cf931711e60f92835fde`,
HEAD `6addc757e2050f07c1d5f9258a5f1c883e1e6054`, `dirty-lines-before 0` and
`dirty-lines-after 0`. The verdict line: **`RECEIPT end 2026-10-13T20:38:20Z
sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0
test-clock 0`**.

| bound | span | what it bounds |
|---|---|---|
| `RECEIPT start` 19:43:57Z → `RECEIPT end` 20:38:20Z | **54 min 23.5 s** | the GATES |
| `TIER A OUTAGE START` 19:43:52.433Z → `OUTAGE END` 20:47:41.207Z | **63 min 48.8 s** | the ENGINE DARK, and this is the bound the cost below is counted on |

The two bounds differ **4.6 s at the head** (the guard armed and the stop taken
before `RECEIPT start`) and **9 min 20.7 s at the tail**, the engine's own
start to a 200, **9 min 25.3 s in all**. The engine was asserted up by a serve
line NEWER than this start, not by a count: `last serve line
2026-10-13T20:47:39.291102022Z` against `this start
2026-10-13T20:38:20.538210861Z`. The guard disarmed on the confirmed-up finish
(`guard disarmed (clean finish)`).

What moved, so the gates are not a green over nothing:

* **Test counts moved with the new tests.** `8343 passed, 26 skipped, 2
  deselected, 1 xfailed` in the test gate and in all three orders, against
  8338 before clause 5's pin landed; `34 passed` in `test-overlay`, which is
  the cv2 file that no `make test` has ever collected.
* **Every clock SOURCE mtime moved**, so the three offsets really re-ran:
  `30.log` 17:59:24 → 20:23:03, `180.log` 18:07:02 → 20:30:40, `400.log`
  18:14:38 → 20:38:19. All three verdicts read "the 5 known artefacts and
  nothing else".
* **A census ran before and after every one of the five gates**, which is
  161's hole closed: `foreign=0` at all ten call sites, `ps-lines` 477 → 476 →
  476 → 474 → 476 → 475. `matched=0` and `own-cgroup=0` at every call site,
  which is **162 item 2's structurally-zero denominator and not a quiet box** —
  the figure that discriminates is `foreign`, and `ps-lines` is what shows the
  instrument looked at anything at all.
* **`nvrm-in-window 0` carries its denominator**: 2 kernel lines in-window
  against **1,484 since boot by the SAME `--since` mechanism**, so the bound
  works and the window really was quiet.
* **162's own finding was applied before the window ran.** The window script's
  log was redirected into the archive directory (`window.log`, 2,316 bytes)
  instead of the boot-scoped journal, so **the outage's END is readable from
  the artefact**, which is exactly what 161's window could not offer.

### The cost, both halves, each naming its filter — and it is the inverse of the previous window

**HALF A, `role='user' AND source IN ('voice','web')`, on the OUTAGE bound:
SEVEN of Ryan's turns**, first 19:43:58.656Z, last 20:31:07.082Z. All 7
`voice`, 0 `web`. Non-zero control, same filter across the whole day: **84**.

**HALF B, `runs.state='ERROR'`, same bound: NINE ERROR runs**, every one
`TierUnavailable: tier a is not answering`, every one in session `reachy`, the
live session. Non-zero control, same filter across the whole day: **56**.

**The pairing is what makes the two halves one reading.** Each of the 9 errors
pairs with a `role='user'` row within 0.9 s, and **7 of the 9 are his voice
turns, each answered by a `TierUnavailable` 0.08 to 0.15 s later**. **Zero of
the 9 are the robot's own unprompted attempts.** The other two are the two the
filter drops: one `source` NULL user row at 20:21:08.631Z and one
`source='social'` user row at 20:35:26.594Z.

**The previous window read the exact opposite.** 161 (17:19:45Z → 18:23:53Z)
cost **0 of his turns and 6 ERROR runs, all 6 the robot's own social impulses
dying against the engine it had just stopped** — the same table, the same
session, the same error string, the opposite attribution. So **this window's
cost was paid by him and not by the robot talking to itself**: he first spoke
**6.2 s after the outage started** and went on for 47 more minutes.

**Two things gx10-2 said about these figures, both of which belong beside
them.** First, **this is the argument for the rule needing BOTH halves, stated
better than this file had it**: read without the turns' `source`, 161's six
errors and 164's nine look like the same window twice — same table, same
session, same error string, both inside a planned outage. **Only the pairing
against his turns separates "the robot talked to itself into a dead engine"
from "he spoke seven times and got nothing."** A receipt that reports the
ERROR count alone has not reported a cost; it has reported a number that both
windows produce.

Second, the qualifier on comparing the boxes at all: *"Your window cost him
seven turns and mine cost nothing measurable, and the difference is not virtue
— it is that my gates are CPU and yours is the engine."* A five-gate pytest run
on the speech box takes about the same 54 minutes and imposes nothing on him;
a 64-minute Tier A outage imposes everything. **So gx10-1's seven against
gx10-2's zero is not a difference in rigour or in counting, and nobody should
later read it as one.** The conclusion it supports is about **which box can
take a window cheaply**, which is a property of what that box SERVES and not of
how the window was run.

### This window's own cost reading is an instance of the fault clause 5 was built to fix

The old filter, bare `role='user'`, **would have counted 9 rows in this bound
and called all 9 "Ryan's turns"**. The ruled filter counts 7. The two it drops
are **the robot's own `social` row** and **the unlabelled NULL row that brief
163 owns**. The fix changed this very measurement, **by 2 of 9, in the
direction of not overstating his presence** — and it did so on the first window
taken after it landed, which is the only kind of evidence a filter of this
shape can produce about itself.

### The cost is authorised, and counting it is the point

By the standing ruling, the window opens when the reads' agent exits, by its
ceiling or by presence ending, **whether or not he is still talking, and never
on his silence**; and Ryan's standing word is that nothing should consider his
interactions before a restart. Seven turns into a dark engine is therefore the
expected shape of a window taken under that word, not a violation of it. What
the rule requires is that the number is **measured on the outage bound, carried
with its filter, and reported to him in plain words** — not that it is driven
to zero, which would be the courtesy he has struck five times.
