# elicit-coupled — both criteria pass, and the floor still did not reach the speaker

Armed `2026-09-11T18:50:14.264Z`, **75.736 s ahead** of gx10-1's 18:51:30Z start,
gap 0.000 s. Stopped 18:56:00.934Z.
`tts_posts_live=33 tts_posts_merged=33 backfilled_extra=0`.

The coupled change (`d764e1a`) live: one knob, floor **derived** from the affine
fit rather than configured — `ceil((2000 − (697.8 − 913.9)) / 60.146) = 37` —
with `first_clause_spoken_chars` recorded beside `first_clause_chars`.

gx10-1's result: **3 of 3 on both stated criteria**, and it led with the hole
rather than the table.

| run | raw | spoken | ≥37 | **speaker cl0** | audio | slack | ≤0 |
|---|---:|---:|---|---:|---:|---:|---|
| `r8c74dd10464e` | 114 | 94 | PASS | 39 | 4,000 ms | −800.9 | PASS |
| `r0a69ee7a339b` | 68 | 48 | PASS | 67 | 6,160 ms | −1,393.3 | PASS |
| `rc6c907da4b13` | 82 | 63 | PASS | **15** | 3,120 ms | −521.5 | PASS |

## Three layers, and the criteria read the wrong one

| layer | field | owner | run values |
|---|---|---|---|
| raw model text | `first_clause_chars` | engine | 114 / 68 / 82 |
| after `parse_tags` | `first_clause_spoken_chars` | engine | 94 / 48 / 63 |
| **what the speaker got** | `tts_trace` clause 0 | **speaker** | 39 / 67 / **15** |

The tag criterion reads row 2; the floor's guarantee lives in row 3. **Tonight
closed *raw versus spoken* and kept *engine versus speaker*** — the same class of
error one layer further in, with the new column on the wrong side of the
remaining boundary. Run 3 reads 63 where the speaker received 15, and passes.

The missing check needs no new measurement — the number is already in gx10-1's
table: **`tts_trace` clause 0 spoken length ≥ 37**, stated about the consumer
rather than about any producer.

## The pattern, named rather than left as two incidents

Every acceptance written today was anchored **one layer short of the consumer**:
`decode_pacing` instead of `tts_trace`; the engine's cut instead of the
speaker's; raw characters instead of spoken; audio against a design target
instead of margin against a natural zero. Each fix moved the anchor one layer
closer and stopped there.

**Anchor the check at the last consumer, not at the last thing that was easy to
instrument.**

And run 3 passes for a reason neither criterion tests: 15 characters bought
3,120 ms because the affine fixed term is ~698 ms. A mechanism that
over-delivers by 2x cannot fail a bar set at its design target — the same
objection that retired the 2,000 ms audio bar two hours earlier, recurring one
layer in.

## What this box can and cannot contribute here

**Cannot:** anything about clause content or length. The access log carries no
payload and port 8013 is `UNOBSERVABLE` in `portbytes.py` (port-mapped
container, docker owns the socket). Every character count above is gx10-1's.

**Can, and it is one weak corroboration:** run 3's 15-character clause 0 bought
**3,120 ms** — identical, to the value, to `elicit-engine-only` run 2's
15-character clause 0. Different replies, different arms, same stripped length,
same audio. Consistent with a deterministic engine, and it establishes that the
15 is a real 15 rather than a mis-recorded count. It does **not** distinguish a
`_flush_cutter` route from any other.

## Series

33 completions, 18:51:33.300Z .. 18:54:24.210Z, with exactly two gaps over 12 s
(22.319 s at 18:52:40Z, 22.778 s at 18:53:43Z). Those are very likely the run
boundaries, giving 12 / 10 / 11 — **not asserted**, for the reason recorded in
`elicit-both-floors/README.md`: an inter-clause pause and an inter-run gap are
the same shape from this box, and one reached 8.4 s in an earlier arm. Slice
against `bench/30/gx10-1/t29B-affine/` when it is pushed.
