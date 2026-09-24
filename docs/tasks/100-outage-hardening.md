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

## Record

`docs/results/100-outage-hardening.md`; the gate clause into
`docs/rules/turn-latency-invariants.md`'s instrument caveats.
