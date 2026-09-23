# B.2 + the fourth control — `context_frames` does nothing, and B.1's headline was an artifact

## The negative result

Four measurements of `context_frames` 25 at `chunk_size` 4 now exist. Three agree.

| source | pacing | container | cum_min p50 | draining |
|---|---|---|---|---|
| task 72 B.5 | 30 s | live service | +8.8 | 19/54 |
| **B.1 run 1** | back-to-back | stand-in | **−54.8** | **12/12** |
| run 2 (accidental replication) | back-to-back | stand-in | +30.6 | 2/12 |
| **B.2 control (this run)** | **30 s** | stand-in | **+33.0** | **1/12** |

And the other two settings, twice each:

| `context_frames` | run 1 | run 2 |
|---|---|---|
| 12 | +33.5 | +33.2 |
| 6 | +34.3 | +34.0 |

**25, 12 and 6 all give ≈ +33 ms.** `context_frames` has **no measurable effect**
on the cumulative buffer minimum at `chunk_size` 4. B.1's "12/12 draining at 25,
0/12 at 6" was one anomalous arm, not the constant.

Both candidates I offered for the B.1/B.5 discrepancy are also eliminated:
pacing is not it (30 s and back-to-back both give +33 at 25), and the second
container is not it (run 2 and the control are both the stand-in). B.1 run 1's
25-arm was simply the first arm of the session on a freshly started container,
and it was anomalous.

**So the calibration lever should not go into a design.** It changes the audio
(below) and buys nothing measurable.

## How the artifact was found

By accident, and that is worth recording. `b1_context_frames.py` ended with a
bare `sys.exit(main())` and no `__main__` guard, so
`b2_control_and_audio.py`'s `from b1_context_frames import start, speak, …`
**re-ran all three B.1 arms on import**, overwrote `B1-rows.json`, and consumed
four minutes of a called window before its own first line executed.

That accident is the only reason the anomaly surfaced: it produced an
unrequested replication of the exact arms, minutes apart, on the same box. Had
the import been correct, B.1's finding would have been published as a working
lever. The guard is now in place and the import verified side-effect free; run 1
is restored from `e293e4a5` and run 2 kept as `B1-rows-run2.json`.

## B.2, the audio

Four clauses rendered at 25, 12 and 6, PCM kept:

| chars | bytes (all arms) | identical @12 | identical @6 | max abs diff @6 | samples differing @6 |
|---|---|---|---|---|---|
| 25 | 103,680 | No | No | 6,512 | 35,299 |
| 34 | 126,720 | No | No | 21,344 | 45,683 |
| 29 | 111,360 | No | No | 14,304 | 39,343 |
| 64 | 195,840 | No | No | 3,008 | 79,778 |

**Byte length is identical at every setting; the samples differ substantially** —
peak differences up to 21,344 of a 32,768 full scale, on tens of thousands of
samples. So the change moves the waveform, not the duration, exactly as
`model.py:949-952`'s "boundary artifacts (pops)" comment implies.

Listening pair written for completeness: `~/bench-archive/78/listening/`,
`cf25-chunk4.wav` and `cf6-chunk4.wav`, 4.08 s each, 195,884 B, shas in
`B2-listening-index.json`. **Given the lever buys nothing, this is a comparison
of a change with no benefit against its cost, and I would not spend Ryan's ear
on it** unless the planning session wants it for the record.

Seed stability was IDENTICAL at all three settings in both runs, so the renders
are reproducible.
