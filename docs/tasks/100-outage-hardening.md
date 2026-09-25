# Task 100: what the speech-box outage taught the brain (gx10-1)

Box: **gx10-1**. Written 2026-09-24 by the planning session from
gx10-1's reads during the gx10-2 outage of 16:41Z. After the outage is
over and task 94 Part B has run.

## Part A: the quiet gate's fourth clause

A.1. The gate helper the benches and restarts use gains a fourth clause:
one request each to the STT and TTS endpoints on gx10-2 answering (their
`/health` or the cheapest route each has), read in the same call as the
other three; a zero under a failed fourth clause is reported as the
outage, never as quiet. Driven once against a live box (opens) and once
against an unreachable address (closes) before it is trusted. The
CLAUDE.md gate bullet's 2026-09-24 addition is the source.

## Part B: SEV bounded when the voice gateway is dead

B.1. During the outage `perception.sev` rose from 12 to 169 calls an
hour (14x) because its speech gates fail open when the voice gateway is
dead and the describe free-runs at its 6 s cooldown, loading the healthy
box's engine at about 8 calls a minute against the "about two" the gate
bullet assumes. Read the gates by file:line, then make an unreachable
gateway hold the describe (a closed gate, not an open one), with a
bounded fallback cadence (the low-motion interval, `sev_lowmotion_interval_s`
25 s, or slower) so the room is still described while the gateway is
gone. A test on the sequence: gateway up (normal cadence), gateway gone
(the bounded cadence), gateway back (normal again).

B.2. The same read for every other consumer whose cadence depends on a
speech-side signal (the warm loop, the gist's yield, the mind jobs'
speech hold): which fail open and which fail closed when gx10-2 is
unreachable, in a table, with the rate each showed during 16:42 to the
recovery from the store.

## Part C: the record of the outage itself

C.1. A dated section in `docs/results/99-tier-b-27b-bench.md` (or a
results 100 if 99 is never written) with the bracket (last healthy gist
16:41:05Z, first failure 16:42:29Z), the brain-side symptoms by writer
(the table of B.2), the gate's four readings, the duration, and the
cause once gx10-2's own logs are read. Nothing from the other box is
guessed; the cause is a read.

## Part D: the reflective start-up line (added 2026-09-24 20:17Z)

D.1. The brain's boot prints the reflective enabled set (preoccupation,
recheck, loom, predict, reverie, belief, replay) at the point the config
is built and used, each entry marked `(env)` or `(default)`, so a
faculty that is on by default with no env line is visible; the
mind-loop-off case keeps its line with a test. Built by gx10-1 on
2026-09-24 (`mind_loop/reflective.py`, `tests/rules/test_mind_loop_reflective.py`),
held for the next commit window. On this box every entry reads
`(default)`: `deploy/brain.env.example` sets all six, the live env file
sets none.

## Part E: a tier-b job that records success against an unreachable tier (added the same hour)

E.1. After the 19:42:46Z restart, `jobs` shows `mind_preoccupation`
last_start 19:50:17.703Z, last_end .710Z, `last_status=success`, a 7 ms
run, with zero preoccupation rows in the ledger, while Tier B was inside
an announced outage. `last_status=success` is what both a correct
decline (refractory, the 2-alive cap) and a swallowed tier failure
produce, so the field cannot discriminate. Find a quantity that reads
differently in the two cases (a decline reason on the row, a tier
attempt count, the gateway's error rows keyed by consumer) and make the
job record it; a tier failure is never recorded as success. Controls:
`mind_predict` 5.7 s of real work in the same period against `mind_loom`
2 ms and `mind_belief` 1 ms; `mind_belief` running at all wants
explaining, since belief reads off in the enabled set. If a tier outage
can land as success, tonight's three outages sit in the record as clean
job runs, and C.1's outage record says so.

E.2. (Answered 2026-09-24 20:24Z: it is the swallowed failure.) The
tier call's `except` at `reflective.py:441-444` logs to brain.log and
writes a gateway ledger row (consumer=mind.preoccupation, error
TierUnavailable, 1.3 ms), and `Scheduler._run_capped`
(`scheduler/scheduler.py:415-419`) reads only `work.exception()`, so six
outcomes (knob off, refractory, nothing to work on, held, tier
unreachable, a real pass) write one indistinguishable `success` row.
Ship, without a policy question: clear `<faculty>_error` on a clean
stamp; fix the false comment at `reflective.py:696` (a reflective_pass
row is NOT written on the five non-apply paths); a per-outcome counter
per faculty in `/health.mind.reflective` (`self.counters` counts
successes only today), so "firing or declining, and why" has an answer
outside a 452 MB log.

E.3. The real fault: a dead tier burns the whole refractory, because
the failure path stamps `last_<faculty>_at` (the `_Held` branch two
lines above deliberately does not); measured: preoccupation failed
19:50:17Z and did not fire again until 20:20:17Z though Tier B was back
at 20:12:53Z, while `mind_predict`, which does not stamp, recovered
within five minutes. RULED by the planning session: a separate
`last_<faculty>_attempt_at` on failure, `last_<faculty>_at` untouched,
and `_rearm` returning `min(refractory, RETRY_S)` after a failed
attempt with RETRY_S = 300 s (at most twelve attempts an hour per
faculty against a dead tier, far from task 18 F4's 1 s floor that
hammered it at 116.8 log lines a minute; predict's own recovery time is
the precedent). A test on the sequence: fail, re-arm at 300 s, succeed,
the normal refractory resumes. Ryan may move RETRY_S.

## Part F: the ambient Tier A rate (added 2026-09-25 01:38Z from round three's run)

F.1. During round three (00:19 to 01:27Z, no outage, clause 4 open at all
191 gate reads) the brain's background Tier A traffic ran at 7.6 calls a
minute (517 completions in 68 minutes) against CLAUDE.md's "about two a
minute" and results 94's 2 to 5; the outage-signature rate with no
outage. First reconcile: subtract the bench's own non-arm requests (the
per-unit warm/counter call at `style_bench_r3.py:812`, any gate-read
request) from the 517, from the gateway ledger by consumer tag and by the
bench's session id; then, if the rate stands, the table of consumers by
calls per minute over that hour against the same hour the day before
(SEV, the warm loop, the appraiser, the gist's Tier A path if any,
predict, the recheck), and which one rose. A rate that rose with the 4B
to 35B swap at 00:14Z (faster Tier B answers letting a loop spin faster)
is a candidate to check by time of onset.

## Record

`docs/results/100-outage-hardening.md`; the gate clause into
`docs/rules/turn-latency-invariants.md`'s instrument caveats.
