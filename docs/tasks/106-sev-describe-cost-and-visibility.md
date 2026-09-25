# Task 106: SEV's describe cost and its invisibility to the ledger (gx10-1)

Box: **gx10-1**. Written 2026-09-25 by the planning session from results
100 Part F (d6a50aac). After task 104.

## Why

Results 100 Part F: 95 percent of the brain box's ambient Tier A traffic
is perception's SEV describe, which calls the engine through its own
stdlib `http.client` (`sev.py`'s `TierAClient`), never the model
gateway, so the gateway ledger under-reports its engine calls 4.7x (108
`perception.sev` rows against 500 calls in 68 minutes; a row is written
only when a describe yields an event). Of those 500 calls, 380 (76
percent) were `filtered_non_event`: about 25 minutes of Tier A time in
68 spent on calls that produced nothing, on the engine that serves
Ryan's voice. The rate is bounded by `COOLDOWN_S = 6.0` at 10 a minute
and reads 0.5 a minute idle, 7 to 10 under sustained motion, every day
since 09-19; it is not a fault and not an outage marker.

## Part A: the cost, measured

A.1. Over a full day from the store's `perception.sev` rows and the
engine's `_count` deltas by client (the `ss` sightings method Part F
used, or the engine log's request lines if it has them): describes per
hour, the fraction filtered as non-event, the Tier A seconds they hold
(prefill + decode per describe from the engine's own timing), and how
many of Ryan's turns began while a describe was in flight (results 54's
hold and abort should make this zero; read the `sev_aborted` rows and the
first-audio cost on those turns against results 75's +814 ms for the
gist).

A.2. What the non-event describes cost that anyone notices: TTFT on
Ryan's first request when a describe finished inside the previous
second, against turns with a quiet engine, from the per-call rows with
the `_count` deltas.

## Part B: the levers, each with its cost to SEV's purpose

B.1. Read `sev.py`'s trigger chain (the motion gate, `LOWFIRE`, the
cooldown, `filtered_non_event`'s own predicate): why 76 percent of
describes find nothing, and whether a cheaper pre-filter (a frame diff
threshold, the roster's change, the gist's own cadence) would decline
them before the engine is asked. State what each lever would have missed
on the day's events (the 120 that were events), by replaying the day's
triggers against the candidate predicate offline.

B.2. The ledger row: SEV writes a `perception.sev` row per describe
(event or not) with the result class, the engine seconds and the prompt
and completion tokens, chars only, so the instrument everyone queries
sees the caller; or the calls go through the gateway with a consumer tag.
Say which, with the cost.

## Part C: the bench-quiet predicate

C.1. A quiet engine cannot be read from the four-clause gate (it read
open through 7.7 a minute). For benches on Tier A (task 104's, any
later one) the gate gains a clause or the bench a precondition: SEV
paused for the arm by its own knob (name it; if none exists, one is
added behind a default of on), or a motion/presence predicate read from
`room_now`, with the restart's quiet rule unchanged.

## Record

`docs/results/106-sev-describe-cost-and-visibility.md`; CLAUDE.md's
quiet-gate bullet already corrected (task 100 Part F); the SEV cost into
`docs/rules/turn-latency-invariants.md`.
