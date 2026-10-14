# Task 173: the inner-voice proposer was left registered with its only arming hand removed (gx10-2)

Box: gx10-2 (`brain/mind_loop/loop.py` is brain code it builds). After 172's
landing and its two riders. Results:
`docs/results/173-the-proposer-left-armed-with-no-hand.md`. Found by gx10-1
on 2026-10-14 (read 2 of its two live faults); ruled 12:0xZ. Author: the
planning session.

## The finding (gx10-1, measured on the store and the running brain)

- `mind_propose` (`loop.py:86`) has `schedule=None`: an ARMED job whose only
  arming path is an `act` verdict inside `tick_appraise` (`loop.py:660`,
  `:678`, `:687`, `self._arm(PROPOSE_JOB)`; the module's job table at `:20`
  says "armed by an `act` verdict"). Its last `reachy-iv` run succeeded
  (FINAL 2026-10-06T15:01:16.712Z, 37,985 ms, no error), 10 ms after the
  last `act` verdict of all time (15:00:38.716Z).
- Three dated layers: (1) 2026-10-06T15:00:38Z the last `act` verdict; (2)
  2026-10-10T06:57:55Z the appraiser goes silent (`/health.mind.last_appraisal`
  reads `route=hold, why="appraiser unreachable"`, age ~100 h); (3)
  2026-10-12T22:39:50Z **the arming hand was deregistered by a knob**:
  `superseded_jobs()` (`loop.py:1092-1110`) returns `{ROUTE_JOB,
  APPRAISE_JOB}` under `BRAIN_SOCIAL_MOMENT=1` and `attach()` (`:1248-1252`)
  skips them, while `PROPOSE_JOB` stays registered with nothing that can
  ever arm it (CORRECTED by gx10-2's read: `DELIVER_JOB` keeps a live hand,
  `tick_residents`' own `due` path at a second `_arm(DELIVER_JOB)` site, so
  what happens to it is an empty spool, not an orphaning). Four independent live readings agree
  (the frozen pair; `jobs.updated_at` for the two at 2026-10-12T22:39:50
  against eight siblings at this brain's 10:43:59Z start; the moment loaded
  and writing; `mind.last_tick` absent). The docstring still says "EMPTY WHEN
  THE KNOB IS OFF, which is every box today", stale on gx10-1.
- `quiet=True` (`loop.py:1324-1327`) means no ledger row, no error row, and
  job registration is published on no `/health` key (gx10-1 walked all 36
  top-level keys); the only detector is `jobs.updated_at` for `mind_appraise`
  being older than the current brain start. On any box with the knob on the
  inner voice retires in silence.

## Steps

1. **A job whose arming hand is superseded is superseded with it, by
   name.** `superseded_jobs()` returns the ARMED consumers of the jobs it
   removes (`PROPOSE_JOB`, `DELIVER_JOB`) alongside `ROUTE_JOB` and
   `APPRAISE_JOB`, with the reason in its docstring (a registered job nothing
   can arm is a fault wearing a healthy `last_status`); a test asserts, over
   the job table, that every job with `schedule=None` left registered has at
   least one registered job that arms it (the arming graph read from the
   source, `_arm(` call sites), so a future armed job cannot be orphaned by
   a knob. The docstring's "every box today" sentence goes.
2. **Registration is published.** `/health.scheduler` (or the existing
   block that owns jobs) gains `registered: [names]` and `superseded:
   [names]` read from the live scheduler at the call, so the detector is a
   key and not a `jobs.updated_at` comparison. A test asserts the two lists
   are disjoint and together equal the module's job table.
3. **Whether the inner voice's proposals come back through the moment gate
   is decision 71 (Ryan's).** Build nothing for it here; name in results 173
   what a re-arming would need (the moment gate arming `PROPOSE_JOB` on its
   own `act`-shaped decision, and the proposer's `read_only` run reading the
   rest scalar per 171's follow-up).
4. **Layer 2 is recorded, not fixed here**: the appraiser's "unreachable"
   from 2026-10-10T06:57:55Z predates the knob flip and would govern the
   proposer even if re-armed; its cause (Tier A, the appraiser's own client,
   or the knob's earlier arming) is a read on gx10-1's box, named for it.
5. **The stale `app.py` prefix figure and the probe cadence knob** ride this
   commit if not already landed with 172 (the 11:3xZ items).

## Acceptance

- The orphan test red on the pre-fix `superseded_jobs()`; the two `/health`
  lists with their test; results 173 with the three layers and the
  decision-71 note; one receipt announced to gx10-1; gx10-1 publishes and
  reads `/health.scheduler.superseded` at the step line.
- Report once at done.
