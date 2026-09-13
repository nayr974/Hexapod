# Task 36 Part B.4 — the re-measurement, written before it is run

For the orchestrator to run **after the perception restart** (the restart is a
publish and is not this session's). Nothing here was run against the live brain
by the session that wrote it: the numbers below are expectations with their
source, and the queries are the ones to read them with.

## 0. THE BRIEF'S B.3 CANNOT BE RUN AS WRITTEN. Read this first.

B.3 says: *"Measured again with task 19 Part B's instrument on `bench19-speak`
behind the quiet gate: three clean runs with a gist slot falling inside each,
RTF back to the no-overlap figure, the skips in the rows."*

**The instrument's own speech is invisible to the yield.** `speak_trace.py`'s
default `--via tts` "opens a voice socket of its own ... and sends the text as
v1 `tts` requests" — it is the speaker, not the brain, so it writes **no `runs`
row and no `turns` row**. The nine runs of results 33 A.3.6 are that path: every
one of their `tts_trace` rows carries `"run_id": null`.

    SELECT json_extract(json,'$.session_id'), json_extract(json,'$.run_id'), COUNT(*)
      FROM ledger WHERE source='gateway'
       AND json_extract(json,'$.event')='tts_trace'
       AND ts >= '2026-09-13T21:39:00Z' GROUP BY 1,2;
    -- bench19-speak | (null)        | 9     <- the nine runs of A.3.6
    -- reachy        | r4e0bc08f7c53 | 1     <- the live turn that spoiled run 8

The contrast is the whole point: the robot's own turn carries a `run_id` and is
therefore visible to the yield; the driver's nine are not.

`SpeechProbe` reads `runs` and `turns`. It will therefore **not** yield during a
`--via tts` run, the gist will land inside the stream exactly as before, and the
re-measurement will reproduce A.3.6 rather than refute it. That is not the yield
failing; it is the instrument speaking in a way the store cannot see.

**Three ways forward, in the order I would take them:**

1. **The row check in §1, which needs no instrument at all** and is the thing
   that actually matters: the robot's own turns, and no gist call starting
   inside one. Available the minute the unit is restarted, from rows.
2. **Teach the instrument to say it is speaking.** One `runs` PENDING row at
   the first `tts` request and one FINAL at the socket's close, on its own
   `--session`. `speak_trace.py`'s contamination rule already excuses "the
   driver's own voice session (`--session`, default `bench19-speak`)", so the
   rows it writes would not contaminate its own runs. **This is a change to
   `bench/19/partB/speak_trace.py`, which this session was told not to touch.**
   It is the only way to get B.3's RTF number with the fixed text.
3. `--via run` is not a substitute: its docstring is "THE PI SPEAKS", and
   `--run-session` defaults to `reachy`. That is Ryan's conversation.

## 1. The check that needs no instrument: the robot's own turns

Three `reachy` turns, any three, with a gist slot falling inside each. Run after
a restart, with `:since` the restart's timestamp.

**(a) A gist call must never START inside a turn.** This is the yield.

    WITH turn AS (SELECT run_id, session_id, MIN(ts) t0, MAX(ts) t1
                    FROM runs WHERE ts >= :since GROUP BY run_id, session_id),
         gist AS (SELECT json_extract(json,'$.started_at') g0,
                         json_extract(json,'$.at')         g1,
                         json_extract(json,'$.call_ms')    ms
                    FROM ledger WHERE writer='perception.gist'
                     AND json_extract(json,'$.event')='gist_call' AND ts >= :since)
    SELECT turn.run_id, turn.session_id, turn.t0, turn.t1, gist.g0, gist.g1, gist.ms
      FROM turn JOIN gist ON gist.g0 >= turn.t0 AND gist.g0 <= turn.t1
     ORDER BY turn.t0;

**Expected: 0 rows.** Any row is the yield not working, and the row says which
turn and which call.

**(b) At most one call per turn was already running when it began.** This is the
stated cost — "a gist already in flight is not cancelled".

    ... same CTEs ...
    SELECT turn.run_id, turn.t0, gist.g0, gist.g1, gist.ms
      FROM turn JOIN gist ON gist.g0 < turn.t0 AND gist.g1 > turn.t0;

**Expected: at most one row per `run_id`.** Two rows for one turn would mean a
second call started while the first was in flight, which `skipped_inflight`
exists to prevent.

**(c) Every collision left a row.** For each turn in (a)/(b) whose window
contains a 60 s slot boundary there should be a `gist_skipped` row inside it:

    SELECT ts, json_extract(json,'$.reason'), json_extract(json,'$.detail.run_id'),
           json_extract(json,'$.detail.session_id'), json_extract(json,'$.last_good_age_s')
      FROM ledger WHERE writer='perception.gist'
       AND json_extract(json,'$.event')='gist_skipped' AND ts >= :since
     ORDER BY id;

**Expected reasons**, in rough proportion: `run_streaming` most, `run_queued`
some (the window is only ~600 ms wide), `reply_unspoken` for the audio tail
(p50 9.3 s, p95 30.4 s after the run's terminal row), `store_unreadable` **zero**
— any of those means the socket, not speech.

## 2. The RTF re-measurement, if and when route 2 above is taken

Three clean runs on `bench19-speak`, `remote-idle`, with a gist slot falling
inside each.

| | results 33 A.3.6 | expected now |
|---|---|---|
| RTF p50, overlap >= 6 s | **0.9625** (0.8957–1.0020, n=3) | — no such runs |
| RTF p50, overlap < 6 s | **1.2383** (1.2360–1.2445, n=5) | **1.236–1.245, n=3** |
| first chunk p50 | 586.4 / 576.4 ms | **569–594 ms**, unchanged either way |
| gist overlap per run | 0.00–7.85 s | **0.00 s on all three** |

The five low-overlap runs of A.3.6 agree to within nine ten-thousandths of RTF,
which is what makes three runs enough: **any run below 1.20 is outside that band
and is the finding, not noise.**

**What would mean the yield is not working:**

* **An RTF below 1.0 on any clean run** with a `gist_call` whose
  `[started_at, at]` intersects that run's window — the effect, unfixed.
* **A non-zero gist overlap at all** on a run whose window contains a slot
  boundary: the slot should have been skipped and left a row.
* **`gist_skipped` rows but no `gist_call` rows for an hour** — the opposite
  failure, the yield stuck on. The minute row says it directly (§3), and
  `state.room_now` loses its gist fold after 180 s.
* **`store_unreadable` in the reasons** — the probe is not reading speech at
  all; it is yielding because the socket is down, and `yield_errors` on the
  minute row will be climbing.
* **`rows_lost` non-zero** — rows are being written nowhere, which is the
  A.3.5 fault returning in a new form.

Task 36 Part E's contamination check excludes a run spoiled by a live turn by
rule, so a `reachy` turn arriving mid-run marks itself and drops out of the
summary — the thing that cost A.3.6 its run 8.

## 3. The minute row, which answers both directions in one query

    SELECT ts,
           json_extract(json,'$.stage_counters.gist.handoffs')                handoffs,
           json_extract(json,'$.stage_counters.gist.ok')                      ok,
           json_extract(json,'$.stage_counters.gist.skipped_speech')          yielded,
           json_extract(json,'$.stage_counters.gist.skipped_run_streaming')   streaming,
           json_extract(json,'$.stage_counters.gist.skipped_run_queued')      queued,
           json_extract(json,'$.stage_counters.gist.skipped_reply_unspoken')  unspoken,
           json_extract(json,'$.stage_counters.gist.skipped_store_unreadable') unreadable,
           json_extract(json,'$.stage_counters.gist.yield_errors')            yield_errors,
           json_extract(json,'$.stage_counters.gist.rows_written')            rows,
           json_extract(json,'$.stage_counters.gist.rows_lost')               lost
      FROM ledger WHERE json_extract(json,'$.event')='tick_summary'
     ORDER BY id DESC LIMIT 20;

A gist that is yielding constantly is one column on the row a reader already
has, once a minute, instead of a grep of `perception.log`.

## 4. The cadence and the cost, from the store this time

A.3.5 had to parse 869 records out of `perception.log` to say "median interval
60.1 s, `call_ms` p50 3864.4 / p95 5466.1 / max 8184.8, `prompt_tokens` 306 on
every call, zero failures". The same numbers, from rows:

    SELECT COUNT(*) n,
           SUM(json_extract(json,'$.ok') = 0)                  failures,
           ROUND(AVG(json_extract(json,'$.call_ms')), 1)       mean_call_ms,
           MAX(json_extract(json,'$.call_ms'))                 max_call_ms,
           MIN(json_extract(json,'$.prompt_tokens'))           min_prompt,
           MAX(json_extract(json,'$.prompt_tokens'))           max_prompt,
           SUM(json_extract(json,'$.completion_tokens'))       completion_total
      FROM ledger WHERE writer='perception.gist'
       AND json_extract(json,'$.event')='gist_call' AND ts >= :since;

and the cadence, which is now the interval between rows rather than between log
lines — and which should be **60 s plus the slots that were yielded**, not 60 s
flat. That difference is the measurement.
