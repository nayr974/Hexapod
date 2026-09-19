# The TTS is single-core-bound — the victim's half of the preprocessing question

Measured 2026-09-19T21:56Z on a quiet box, no clips, nothing armed. One
synthesis driven from this box, `cpuload.py` sampling at 2 Hz either side.

## The reading

| sample | apiserver % | enginecore % | **tts %** | cores >50 % | box CPU % | runq |
|---|---|---|---|---|---|---|
| 21:56:50.984 | 0.0 | 2.0 | 0.0 | 0 | 0.3 | 6 |
| 21:56:51.485 | 0.0 | 4.0 | **91.8** | 1 | 5.4 | 2 |
| 21:56:51.987 | 0.0 | 2.0 | **99.7** | 1 | 5.4 | 3 |
| 21:56:52.488 | 0.0 | 4.0 | **99.8** | 1 | 6.4 | 2 |
| 21:56:52.988 | 0.0 | 2.0 | **101.8** | 1 | 5.5 | 3 |
| 21:56:53.489 | 0.0 | 4.0 | **99.9** | 1 | 6.0 | 2 |
| 21:56:53.990 | 0.0 | 0.0 | **99.8** | 1 | 5.3 | 3 |
| 21:56:54.491 | 0.0 | 4.0 | **57.9** | 1 | 4.0 | 1 |
| 21:56:54.992 | 0.0 | 2.0 | 0.0 | 0 | 0.4 | 2 |

Synthesis ran 21:56:51.011 → 21:56:54.284, 3.272 s, 207,360 B.

**The TTS holds one full core for the entire synthesis and never more than one.**
Box-wide CPU is **5–6 % of twenty cores**; exactly **one** core above 50 %; run
queue **1–3** against 20 cores, so nothing is waiting.

## Why this constrains gx10-1's hypothesis rather than supporting it

The proposal is that clips cost the voice through CPU contention: multimodal
preprocessing runs in the vLLM **API-server** process, a cache hit skips the GPU
encode but not the CPU work, so the load arm's continuously-running 4–6 clips
loaded the CPU of the box the TTS lives on.

For that to cost 2.51×, a single-core-bound victim on a 20-core box at 5 %
utilisation has to actually *wait*. The scheduler has nineteen free cores and no
reason to make it. So the mechanism needs one of two things, and both are
measurable in the next clip window:

1. **The run queue exceeds the core count** — something really is waiting.
2. **The preprocessing is multi-threaded** enough that 4–6 concurrent decodes
   saturate the *box* rather than 4–6 cores of it. `apiserver_pct` above 100
   shows this directly, since 100 is one core.

**So the discriminator is not "is the CPU busy" but "was anything waiting for a
core"**, and run queue against 20 is the number that settles it.

## The aliasing that the arms already run cannot resolve

The load arm differs from arms (7) and (8) in **two** ways, not one: its clips
were **cache-warm** *and* its chain ran **4–6 deep**, where (7) and (8) had
exactly **one** clip in flight. Cold-vs-warm and concurrent-vs-serial are
**aliased** across those arms, so neither the GPU tail inversion nor any CPU
result can be attributed to cache state alone from what has been run. The
cheapest separating pair is the load arm's 4–6-deep shape with **cold** clips,
against arm (8)'s serial cold shape already on the record.

## Not measured here

The API-server side. It needs clips, the clips are gx10-1's, and unprompted load
on a live Tier B is not this box's to start. `cpuload.py` is armed and waiting
for a clip window.
