# Aborted arm 1 (13:04:55Z – 13:06:35Z): the room block goes blind mid-arm

This directory is the first attempt at Part F's continuous arm, stopped after
two turns and kept as the reason the arms are run with a fixture refresher.

**What happened.** `bench/11/partD/fixture_rows.py` writes
`state.room_now.ts` as "12 s ago" at the moment it runs. `render_room`
(`brain/src/brain/context/blocks.py:232`) applies `ROOM_FRESH_S = 360.0`:

```python
if age is None or age > fresh_s:
    return (ROOM_HEADER + f"\nBlind: the room model is stale ({ago(age)}, "
            f"the freshness window is {int(fresh_s)} s). The roster is withheld.")
```

A ten-turn arm takes 10–15 minutes. Six minutes in, the fixture's room row
falls out of the window and the 87-token `## Room model (live)` block collapses
to the one-line blind block for every remaining turn — and the gate trace with
it (`presence:present` → `presence:daemon-stale`, `floor:shadow:margin:ambient`
→ `floor:solo`, both already visible in the two turns here). Turns 1–3 of an
arm would then be measured against a full tail and turns 4–10 against an empty
room, and the two arms would differ by however long each took.

That is a property of the fixture, not of the brain: perception, when it
exists, rewrites `room_now` continuously. So both Part F arms are run with
`bench/11/partF/fixture_keepalive.sh` re-running the fixture every 120 s, and
this run is kept as the measurement that found it.

**What is here.** `box-before.txt`, `gpu.csv` (100 s of samples),
`mic_feed.stdout.txt` (two turns, both delivered), and the run ids
`r0517a2fa8393` (FINAL, prompt 16,123 / cached 15,680) and `r8e67aa5bc495`
(FINAL, prompt 16,157 / cached 15,680). No `summary.json`, `chain.json` or
`store-snapshot.sqlite`: the harness was stopped with `kill <pid>` (PID
511316, from `mic_feed.pid.txt`) before it wrote them. The GPU sampler was
stopped the same way (PID 510971).
