# Task 18: mind slice 2, the nightly window and the reflective faculties

For `gx10-1`. Slice 1 gave the mind its awake half: the affect engines,
the self block, the inner-voice loop, the yield rule and preempt. This
slice gives it the night and the long memory: the scheduler's nightly
window as a pool with a target date, becoming and its digest, rituals,
episodic memory, people, intentions, predict against a stated null, the
five reflective faculties on their refractories, the briefing fetch and
summary, music scrobbling, and the loop residents task 14 assigned here
(rest beats, curiosity decay, the reflective schedulers, the drains). It
also implements the two rulings task 14 left for this slice: the fold
deferred to silence with the ceiling-plus-four backstop, and nothing else
from the awake path.

Specification: `docs/rules/mind-faculties.md` (280 rules, the nightly
window as a table, the becoming digest field by field, predict's formulas)
and the relevant sections of `mind-inner-voice.md` and `mind-affect.md`,
with `REWRITE-PLAN.md` 6.4 as corrected from them. Constants carry
verbatim, including the ones without recorded reasons; the two bugs the
extraction found are fixed, not carried; every discrepancy is resolved
the way 6.4 now says and recorded.

Results go to `docs/results/18-mind-slice-2.md`. Logs and derived tables
under `bench/18/`; large artefacts on the box under `~/bench-archive/18/`
with hashes recorded, per the 5 MB rule.

## Part A: the nightly window as a pool

`brain/scheduler/` and `mind/nightly.py`:

1. The window (01:45 to 04:45) runs faculties in a process pool with a
   per-faculty timeout from the rules doc, not one tree kill; the scheduler
   passes the target date into every `nightly(store, digest)` call, and
   every faculty grounds on it (the extraction found people, rituals
   review, durable intents, lived and self-intentions using wall-clock
   "today" at 03:15; none does now).
2. Dependencies are explicit: becoming waits on the digest and opinions
   the way the rules say, and a failed dependency means "run with what
   exists and record the gap", not "skip the night"; resume-only-missing
   works across dates by stamping each faculty's completion per target
   date in the `jobs` table.
3. The 04:00 boundary from task 11 stays the day boundary; the window's
   jobs carry `tier` and `priority` (Tier A at priority 2 inside the
   window, Tier B at priority 1 for taste verdicts and predict) through
   the model gateway, and the yield rule holds them like any priority-1
   or priority-2 call.

Tests: the window with a fake clock over a week, including a night where
the brain is down at 02:00 and one where a faculty times out, checking the
target dates every faculty saw.

## Part B: becoming, rituals, episodic, people, intentions

The digest schema field by field from the rules doc; the run order and the
resume guard as corrected; rituals with the unspoken-proposal bug fixed
(an honoured day needs a spoken line); episodic L1 to L3; people tiers with
familiarity decayed against the digest date; intentions and the durable
intents reconcile. Each as `mind/<engine>.py` with `tick` and `nightly`
where the rules give one, state in the store's `state` rows and `ledger`
sources (the migration adds what is missing), rendered views written by the
store's hook. Tests table-driven from the rules doc.

## Part C: predict and the reflective faculties

1. Predict with the Brier gate scoring against the null task 14 defined
   explicitly, and its consume rule; on Tier B at priority 1.
2. Loom, reverie, replay, preoccupation and belief on their refractories,
   phase offsets and caps from the rules doc, as scheduler jobs owned here
   (task 14 Part C.5), each a knob defaulting to the value the rules doc
   records as live; belief graduation tested against a fixture since the
   extraction measured it inert.
3. Curiosity decay, rest beats and the two drains as the loop residents
   this slice owns.

## Part D: briefing and music

The briefing fetch as a scheduler job that consults the integration's
reachability first and records "skipped, unreachable" when it is not; the
summary on Tier A at priority 2 inside the window when a fresh cache
exists, "no news today" otherwise. Music scrobbling the same way against
Roon's status. The daily digest's music row reads the field the scrobbler
writes. Both against stubs until Ryan supplies sources and Roon's address;
the stub path is the tested path.

## Part E: the deferred fold

The task 14 ruling: the history fold waits for 20 s of session silence (a
knob), and at ceiling plus four blocks it runs exempt from the voice abort
once past its prefill. Tests for both branches; one live check that a
long harness conversation (30 turns at 15 s spacing) never fights the
summariser and that the region is folded within a minute of the room going
quiet.

## Part F: a night on the robot

Set the window to run once tonight on the real store, with the robot idle:
record every faculty's start, end, tier, tokens and outcome from the `jobs`
and `ledger` tables, the digest written, the rendered views, GPU power at
1 Hz through the window, and any job that hit its timeout. Report the
window as one table and the digest's contents in the robot's own words.
If a faculty needs the persona files or the sources Ryan has not supplied,
it runs against the placeholder and says so.

## Acceptance

- Part A's window tests over a fake week, target dates correct on every
  faculty.
- Parts B to D with their rules tests; every rule in the faculties doc has
  a test or a reason.
- Part E's two branches tested and the live check recorded.
- Part F's table and digest in the results.
- `make test` and `make lint` clean; nothing over 5 MB under `bench/`.

## Ryan's parts, none blocking

- The persona files, still open, now the anchor for the summary's register
  and becoming's voice.
- Briefing sources and Roon's address into the integrations env file when
  convenient.
- A link unplug longer than 30 s at some point, for the reconnect cap; it
  belongs to task 15's open items, not this brief.

## Out of scope

Perception, the console beyond what already shows jobs, body protocol v2,
the two-box speech measurement (task 19, when `gx10-2` has its
credentials), and any engine or model change. If something blocks a step,
record it and continue.
