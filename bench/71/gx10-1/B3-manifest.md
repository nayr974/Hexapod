# Task 71 B.3 manifest — the frozen suite once, as the regression control

**Frozen 2026-09-23 11:38Z on gx10-1, BEFORE any generation request.**
Task 60 §4 and task 69 §2 both require a ceiling written before execution.
This is B.3's. Nothing under `bench/60/gx10-1/` is modified; the harness,
the fixture and the protocol stay frozen exactly as they are.

## 1. Label and nonce

    label / prompt namespace   bench-71b3-54ebfa
    nonce                      54ebfa   (secrets.token_hex(3), 11:38:21Z)

Fresh, never used before. It is a prompt namespace only; the suite opens no
brain session and never touches `reachy` or `reachy-iv`.

## 2. The harness — byte-identical to task 69's

    run.py     0f6786ea92bc13841aee728b2b39203322767e4d4c7ef256a40d9c888237bc3c
    suite.py   b040d5247a0077d21077b6fee9a1d1c688c861e442e0c6258af5b90c313c64c4
    analyze.py bd00714ff452b1de2588c1f54ab79cef42f42f4524fb60cad0bb372739d82d10

All three match `bench/69/gx10-1/suite/identity.json`'s `harness_hashes`
exactly (sha256sum, 11:37Z). Fixture canonical sha asserted by run.py:55 at
startup: 4fa394584f833bd07da0a25bec58579f3ff21f8cb84dca61e70af464ba63e48a.

## 3. The engine under test — the SAME BOOT as task 69's baseline

    container id  ee687353b1c15b6de6a53393279300dbedabf3179b60e518fb083701b80e6f31
    image         sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a
    StartedAt     2026-09-23T01:43:07.271874021Z
    SERVE         2026-09-23T01:53:06.025521514Z
    RestartCount  0        policy  unless-stopped

Identical id, image, StartedAt, SERVE line and restart count to task 69's
`suite/identity.json`. The engine has not been restarted between the two
runs, and this brief forbids restarting it. Consequence for the read: the
engine side of the comparison is not merely "the same build", it is the
same PROCESS with the same KV allocation and a warm page cache.

## 4. Ceilings — this run's own

    request ceiling   144 generation POSTs (the harness's own hard ceiling, run.py:121)
    attempts          at most 2 launches; every attempt recorded, aborted or not
    time ceiling      1800 s per attempt (the harness's own, run.py:68)
    unit RuntimeMax   2100 s
    per-request       60 s read, 3 s connect (run.py:148)
    retries           NONE, anywhere

Task 60's 317-POST ceiling and task 69's 160-POST ceiling are NOT drawn on.

## 5. The load exclusion rule

Unchanged from task 69 §3 and `suite.py:97` — the three CLAUDE.md counter
deltas plus `request_success_total`, each exactly 1, and the five further
detectors (abort on load at admission; exclude on load at completion; on
any preemption delta; on generated-token metric disagreement; on
prompt-token metric disagreement). Nothing is added to the request path.

## 6. Declared deviations from task 69's run

1. **NO PRODUCER HOLD.** Task 71 B.3 and task 69 §4.4 both call for one
   (`brain.service` and `perception.service` stopped for the run's length).
   This agent's brief forbids it in its own words — "Do not restart the
   brain or the engine" — so the hold is NOT taken and this is recorded as
   a blocked step, not silently dropped. The run is attempted against live
   producers instead. Measured basis for attempting it anyway, taken
   11:35:47-11:37:17Z: engine busy duty cycle 1 busy sample in 222 at 0.4 s
   spacing = 0.0045, one background completion in 60 s, and 0 `runs` rows
   in the last 15 minutes. Expected admission collisions over 144
   admissions = 0.0045 x 144 = 0.65, i.e. roughly even odds of a clean
   144-row run and a certainty of a recorded abort point if not.
   Task 69's own no-hold attempt (2026-09-22, results 60) got one row in;
   it ran at a busier hour and is not this measurement.
2. Everything else in task 69 §4 (single arm, no `blind.py`, post-hoc load
   join, no CPU sample) carries over unchanged.

## 7. What this run can and cannot guard — the brief's premise, checked

The launching brief says this suite is "the right guard" for tonight's
`15af28b4` changes: D.1 (the bare-promise cut in
`brain/src/brain/context/history.py`) and A.1/A.2 (the new `tool_loop`
fields and the `turn_request` ledger row). **It is not, and the claim is
refused rather than reported around.** Evidence, all from the files:

- `run.py` POSTs to `BASE+'/v1/chat/completions'` (`run.py:88`) — the vLLM
  engine directly. It opens the brain's store `?mode=ro` (`run.py:10`) and
  writes nothing to it. It never constructs `brain.turn.engine.RunEngine`,
  so no `tool_loop` row, no `turn_request` row and none of
  `tool_deltas_seen` / `tool_deltas_dropped` / `request1_finish_reason`
  can be produced by it. Those are fields on `Run`
  (`brain/src/brain/turn/turns.py:285-298`) written from
  `brain/src/brain/turn/engine.py:505,3210`.
- The prompt is a literal message list built in `suite.body`
  (`suite.py:51-65`) from the frozen `fixture.json` and handed to
  `brain.gateway.gateway._body`. It never passes through the folded
  history, so D.1 cannot reach it. `ContextAssembler` is imported by
  `suite.py` but used only in `build()` (`suite.py:45`), the fixture
  GENERATOR, which is frozen and not re-run. `gateway/gateway.py` is not
  among the twenty files `15af28b4` touched.
- There is no socket, no attach, no TTS and no Pi in this harness
  (task 69 §5's own table), so "terminal delivery" in the robot's sense
  is not observable here at all.

What it IS a control for is stated positively in the results: the engine
process's answers to the nine frozen objective cases, its tool-call
emission over SSE (`tool`, `tool_result`), its cache trajectories and its
per-leg timings, against task 69's rows on the same engine process — i.e.
that nothing done tonight moved the ENGINE or the frozen request path.

## 8. Output

`/dev/shm/hexapod-task71-b3/suite`, never `/tmp` and never the engine's
NVMe. Derived tables and logs copied under `bench/71/gx10-1/B3-*`; the
`/dev/shm` tree removed at the end.

---

# Post-run amendment, 2026-09-23 11:46Z — attempt 1, and why there is no attempt 2

## The launch

    unit      hexapod-task71-b3.service   (transient --user service, --collect)
    cgroup    /user.slice/user-1000.slice/user@1000.service/app.slice/hexapod-task71-b3.service
    launched  2026-09-23T11:39:11Z   invocation 53547923ef6f4dbeb71bd927ff7f7b25
    MemoryMax 805306368 (768M, as hexapod-task60-initial.service had)
    RuntimeMax 35min   WorkingDirectory /home/ryan/Repos/Hexapod/bench/60/gx10-1
    argv      /home/ryan/Repos/Hexapod/.venv/bin/python run.py
              --out /dev/shm/hexapod-task71-b3/suite --label bench-71b3-54ebfa

Started by systemd into its own cgroup, as CLAUDE.md requires after the fifth
harness kill of 2026-09-21 took a `setsid nohup` session leader. Its log was
polled on a timer from a separate process; no work lived in the watcher.

## The gate

`run.py`'s own `gate()` at 11:38:11Z, and again inside the harness at startup:

    current        []        (latest state per run_id in PENDING/STREAMING)
    errors         0         (engine-side ERROR runs since SERVE 2026-09-23T01:53:06.025521514Z)
    models_status  200
    latest         11178
    passed         True

Both zeros were shown a window they MUST find rows in before being believed:

  - `SELECT count(*) FROM runs WHERE state IN ('PENDING','STREAMING')` — the
    WRONG shape, a count of transition rows — returns **7,401**. The same
    latest-per-run_id reader with the state filter dropped returns
    **ABORTED 948, ERROR 35, FINAL 2,780, SILENT 14**. The reader is not blind;
    there is genuinely nothing in flight.
  - the error reader over the same `since` finds **3 ERROR rows**, all
    `AmbientAborted`/`AmbientHeld`, which `run.py:error()` correctly classifies
    as NOT engine-side; widened to `since 2026-09-21T00:00:00Z` the same reader
    finds **18, of which 12 engine-side `TierUnavailable`**. It can find engine
    errors; there are none since this SERVE line.
  - `/v1/models` answered 200 at the read, so the zero is quiet, not an outage.

## The outcome: ABORTED at 62 of 144 POSTs

    status.json  {"status": "Abort: ambient load at admission; no retry",
                  "utc": "2026-09-23T11:41:55.531042+00:00", "posts": 62}

62 rows retained in `B3-suite/rows.json`; nothing deleted. Two rows carry
exclusions, both from the same cause:

    row  8  quality/tool      ['load counters','generated token metric mismatch','prompt token metric mismatch']
    row 62  warm/reasoning    ['load at completion','generated token metric mismatch','prompt token metric mismatch']

## Why, and why there is no attempt 2

`B3-ambient-warm.txt` carries the queries. The ambient consumer is **the brain's
own periodic warm** (`writer='model_gateway'`, `tags.consumer='warm'`,
`periodic=1`, tier a), firing on a metronome at **~120.6 s** (31 consecutive
gaps, min 120.4 s, median 120.6 s, max 125.3 s). It is not perception:
`perception.gist` rows in the same window carry `tier='b'` and Tier B is served
off-box. Exactly two warms fell inside the run's 164 s window and **both hit it**
— 11:39:51.309Z contaminated row 8, and 11:41:55.743Z was still running at row
63's admission, which is the abort.

Because the harness occupies the engine continuously, every periodic warm that
arrives during a run is a near-certain collision. A 144-row run is about 380 s,
i.e. about three warms. **A retry aborts at the next warm.** The second launch
this manifest permits is therefore NOT taken: it would consume up to 144 more
generation POSTs for a near-certain repeat, and would impose a second
prefix-cache eviction on the live warm path for nothing.

**This is the producer hold's whole justification, measured rather than
asserted**, and the hold is the step this agent's brief forbids. Recorded as
blocked, not substituted.

## The cost the run imposed on the robot, and its recovery

The warm at 11:41:55.743Z read **ttft 4,046.7 ms, uncached 9,404,
uncached_clean 0**, against 206-300 ms and uncached 17 on every other periodic
warm of the hour: the suite's 62 requests evicted about 9,387 tokens of the
warm's prefix. The next cycle, 11:43:56.325Z, read **ttft 224.8 ms, uncached 17,
clean 1**. One warm cycle of harm, recovered without intervention. No turn of
Ryan's was in flight — `SELECT count(*) FROM runs WHERE ts>=? AND ts<=?` over
the run's window returns **0**, and his last turn was 08:27:14.010Z.
