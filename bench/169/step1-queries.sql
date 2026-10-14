-- TASK 169 STEP 1: the wait on a social bid, measured from the rows.
-- WRITTEN ON gx10-2, WHICH HAS NO BRAIN STORE. gx10-1 runs these against
-- ~/.local/share/hexapod/hexapod.db and returns NUMBERS ONLY -- no `text`, no
-- `partial`, nothing text-bearing. His words stay on the box that holds them.
--
-- OPEN READ-ONLY AND WITHOUT `immutable=1`:
--     sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
-- `immutable=1` SKIPS THE WAL on a WAL database and returns a convincing empty
-- answer (store.py:176; gx10-2 nearly shipped it in tools/rearm_read.py).
--
-- THE POPULATION IS `turn_admitted` WITH `trigger='proactive'`.
-- Two wrong selectors were discarded before this one, both of which would
-- have returned a plausible number:
--   * `runs.gate='gates:not-voice'` -- gates.py:1434 sets it for ANY
--     `turn.trigger != "voice"`, so it pools proactive with presence and web.
--   * `social.submit`'s own run_id -- the social layer's record of what IT
--     submitted, which is a different population from what was ADMITTED.
-- `SOCIAL_TRIGGER` is `states.py:90`'s "proactive" and it reaches no column:
-- neither `runs` nor `turns` has a trigger field (gx10-1, measured on the
-- store). It lives on the ledger's `turn_admitted` row, which also carries
-- `run_id`, `turn_id`, `session_id` and an already-computed
-- `commit_to_admit_ms`. 88 such rows since 2026-10-05 -- that is the whole
-- population, and 88 is the denominator every figure below divides.
--
-- EVERY QUERY CARRIES A NON-ZERO CONTROL on the next line, because a zero from
-- a wrong bound and a zero from an empty window read identically. The `ts`
-- column is ISO with a `T`; `datetime('now',...)` returns a SPACE and matches
-- nothing; an epoch cutoff against this TEXT column matches EVERYTHING; and a
-- bound written with a trailing `Z` drops its own boundary second.

.headers on
.mode column

-- ========== 0. THE DENOMINATORS, FIRST, SO EVERY ZERO BELOW IS READABLE =====
SELECT 'proactive admits since 2026-10-05 (a MOVING count; print the clock)' AS what, COUNT(*) AS n
FROM ledger WHERE json_extract(json,'$.event')='turn_admitted'
  AND json_extract(json,'$.trigger')='proactive' AND ts >= '2026-10-05';
SELECT 'turn_admitted ALL TRIGGERS, same window (the control)' AS what,
       json_extract(json,'$.trigger') AS trigger, COUNT(*) AS n
FROM ledger WHERE json_extract(json,'$.event')='turn_admitted'
  AND ts >= '2026-10-05' GROUP BY trigger ORDER BY n DESC;
SELECT 'of the proactive ones, carrying a run_id' AS what, COUNT(*) AS n
FROM ledger WHERE json_extract(json,'$.event')='turn_admitted'
  AND json_extract(json,'$.trigger')='proactive'
  AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05';
SELECT 'his voice turns since 2026-10-05 (the comparison population)' AS what,
       COUNT(*) AS n
FROM turns WHERE role='user' AND source IN ('voice','web')
  AND session_id NOT LIKE 'bench%' AND ts >= '2026-10-05';

-- ========== 0b. THE KEY LISTS, BEFORE ANY FIELD BELOW IS READ ==============
-- gx10-2 wrote these queries on a box with no store and has not read the
-- writers for `social.decision` or `social.l4`. A guessed key and an absent
-- key both return NULL, so sections (b) and (d) are NOT run until these two
-- lists are back. If a name below is absent, send the list and nothing else;
-- do not substitute the nearest spelling.
SELECT 'the social event census' AS what,
       json_extract(json,'$.event') AS event, COUNT(*) AS n
FROM ledger WHERE source='social' AND ts >= '2026-10-05'
GROUP BY event ORDER BY n DESC;
SELECT 'keys on the newest social.decision row' AS what,
       j.key AS key, j.type AS type
FROM json_each((SELECT L.json FROM ledger AS L
                WHERE L.source='social'
                  AND json_extract(L.json,'$.event')='social.decision'
                ORDER BY L.id DESC LIMIT 1)) AS j;
SELECT 'keys on the newest social.l4 row' AS what,
       j.key AS key, j.type AS type
FROM json_each((SELECT L.json FROM ledger AS L
                WHERE L.source='social'
                  AND json_extract(L.json,'$.event')='social.l4'
                ORDER BY L.id DESC LIMIT 1)) AS j;

-- ========== 0c. THE TWO TABLES' COLUMNS, FOR THE SAME REASON ===============
-- The key-list rule applied to the JSON surfaces above and NOT to the tables,
-- which is half the rule: sections 1 and 2 name `runs.ttft_ms`, `total_ms`,
-- `prompt_tokens`, `cached_tokens`, `completion_tokens` and `turns.run_id`, none
-- of which gx10-2 has read. A missing column errors loudly, so this is cheap
-- rather than load-bearing -- but it names the gap instead of discovering it.
SELECT 'runs columns' AS what, name, type FROM pragma_table_info('runs');
SELECT 'turns columns' AS what, name, type FROM pragma_table_info('turns');

-- ========== 1. THE WAIT, PER SOCIAL RUN =====================================
-- ack -> first delta is PENDING -> STREAMING on the same run_id. `runs` holds
-- one row per TRANSITION, so each leg is a self-join on run_id and never
-- "the latest row".
WITH social AS (
  SELECT DISTINCT json_extract(json,'$.run_id') AS run_id,
         json_extract(json,'$.commit_to_admit_ms') AS commit_to_admit_ms
  FROM ledger WHERE json_extract(json,'$.event')='turn_admitted'
    AND json_extract(json,'$.trigger')='proactive'
    AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05'
),
legs AS (
  SELECT s.run_id,
         MIN(CASE WHEN r.state='PENDING'   THEN r.ts END) AS t_pending,
         MIN(CASE WHEN r.state='STREAMING' THEN r.ts END) AS t_stream,
         MIN(CASE WHEN r.state IN ('FINAL','SILENT','ABORTED','ERROR')
                  THEN r.ts END)                          AS t_end,
         MAX(r.ttft_ms)           AS ttft_ms,
         MAX(r.total_ms)          AS total_ms,
         MAX(r.prompt_tokens)     AS prompt_tokens,
         MAX(r.cached_tokens)     AS cached_tokens,
         MAX(r.completion_tokens) AS completion_tokens,
         MAX(CASE WHEN r.state IN ('FINAL','SILENT','ABORTED','ERROR')
                  THEN r.state END)                       AS final_state
  FROM social s JOIN runs r ON r.run_id = s.run_id
  GROUP BY s.run_id
)
SELECT COUNT(*)                                              AS runs_n,
       SUM(t_stream IS NULL)                                 AS never_streamed,
       --: THE 28. `final_state` was computed in `legs` and then not selected,
       --: so the column that says whether a never-streamed bid was SILENT by
       --: design or lost was dropped one line before the output (gx10-1's
       --: reading, its own catch). A SILENT terminal with zero deltas is the
       --: robot choosing not to speak and is CORRECT; an ERROR or an ABORTED
       --: with no delta is a loss. Counted separately, never pooled:
       SUM(t_stream IS NULL AND final_state='SILENT')        AS unstreamed_silent,
       SUM(t_stream IS NULL AND final_state='ERROR')         AS unstreamed_error,
       SUM(t_stream IS NULL AND final_state='ABORTED')       AS unstreamed_aborted,
       SUM(t_stream IS NULL AND final_state IS NULL)         AS unstreamed_no_terminal,
       ROUND(AVG((julianday(t_stream)-julianday(t_pending))*86400.0),3) AS ack_to_delta_mean_s,
       ROUND(MAX((julianday(t_stream)-julianday(t_pending))*86400.0),3) AS ack_to_delta_max_s,
       ROUND(AVG(ttft_ms),1) AS ttft_ms_mean, MAX(ttft_ms) AS ttft_ms_max,
       ROUND(AVG(prompt_tokens),0) AS prompt_mean,
       ROUND(AVG(cached_tokens),0) AS cached_mean,
       ROUND(AVG(prompt_tokens - COALESCE(cached_tokens,0)),0) AS uncached_mean
FROM legs;

-- the distribution, because a mean over a bimodal wait is the 0.5-a-minute
-- fault: his report is 10-15 s and a mean would hide it.
WITH social AS (
  SELECT DISTINCT json_extract(json,'$.run_id') AS run_id FROM ledger
  WHERE json_extract(json,'$.event')='turn_admitted'
    AND json_extract(json,'$.trigger')='proactive'
    AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05'),
legs AS (
  SELECT s.run_id,
         (julianday(MIN(CASE WHEN r.state='STREAMING' THEN r.ts END))
        - julianday(MIN(CASE WHEN r.state='PENDING' THEN r.ts END)))*86400.0 AS wait_s
  FROM social s JOIN runs r ON r.run_id=s.run_id GROUP BY s.run_id)
SELECT CASE WHEN wait_s IS NULL THEN 'never streamed'
            WHEN wait_s <  1 THEN 'a: under 1 s'
            WHEN wait_s <  3 THEN 'b: 1-3 s'
            WHEN wait_s <  6 THEN 'c: 3-6 s'
            WHEN wait_s < 10 THEN 'd: 6-10 s'
            WHEN wait_s < 20 THEN 'e: 10-20 s   <-- his report'
            ELSE                  'f: over 20 s' END AS band,
       COUNT(*) AS n, ROUND(MIN(wait_s),2) AS lo, ROUND(MAX(wait_s),2) AS hi
FROM legs GROUP BY band ORDER BY band;

-- ========== 2. THE SAME LEG ON HIS VOICE TURNS (the control arm) ============
WITH voice AS (
  SELECT DISTINCT run_id FROM turns
  WHERE role='user' AND source IN ('voice','web') AND run_id IS NOT NULL
    AND session_id NOT LIKE 'bench%' AND ts >= '2026-10-05')
SELECT COUNT(*) AS runs_n,
       ROUND(AVG((julianday(t_stream)-julianday(t_pending))*86400.0),3) AS ack_to_delta_mean_s,
       ROUND(MAX((julianday(t_stream)-julianday(t_pending))*86400.0),3) AS ack_to_delta_max_s,
       ROUND(AVG(ttft_ms),1) AS ttft_ms_mean
FROM (SELECT v.run_id,
             MIN(CASE WHEN r.state='PENDING'   THEN r.ts END) AS t_pending,
             MIN(CASE WHEN r.state='STREAMING' THEN r.ts END) AS t_stream,
             MAX(r.ttft_ms) AS ttft_ms
      FROM voice v JOIN runs r ON r.run_id=v.run_id GROUP BY v.run_id);

-- ========== 3. SEPARATING THE FIVE CANDIDATE CAUSES =========================
-- (a) A COLD PREFIX: uncached tokens on the social run against his.
WITH social AS (
  SELECT DISTINCT json_extract(json,'$.run_id') AS run_id FROM ledger
  WHERE json_extract(json,'$.event')='turn_admitted'
    AND json_extract(json,'$.trigger')='proactive'
    AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05')
SELECT 'social' AS arm, COUNT(*) AS n,
       ROUND(AVG(r.prompt_tokens - COALESCE(r.cached_tokens,0)),0) AS uncached_mean,
       MAX(r.prompt_tokens - COALESCE(r.cached_tokens,0))          AS uncached_max
FROM social s JOIN runs r ON r.run_id=s.run_id WHERE r.prompt_tokens IS NOT NULL;

-- (b) THE D3 CALL. **THERE ARE THREE ERAS AND NO PRE/POST COMPARISON TO BE
-- HAD** (gx10-1, measured): era 1 to 01:01:51Z has no client at all (109 rows,
-- every one `not_configured`); era 2, 01:01:51Z -> 01:36:13Z, is the
-- SYNCHRONOUS client ON the loop and is 34 min 21 s long containing **exactly
-- one** real decision, the 104 ms one, and it can never grow; era 3 from
-- 01:36:13Z is 166 live and off the loop. So n=1 against n=3: do not design a
-- comparison on it. The four live readings (104 / 103 / 117 / 106 ms) are a
-- CONSISTENCY CONTROL -- 166 changed who waits, not what the unit takes -- and
-- the absence of a difference there is the expected result, not a finding.
-- **AND `latency_ms` IS NON-NULL ON 6 OF 116 ROWS** (gx10-1, measured over ALL
-- rows and not the newest): 110 are FALLBACKS with no live call to time. So the
-- population here is n=6, of which 3 are era 3 and 1 is era 2 -- the same
-- n=1-against-n=3 problem one level down. NO QUANTILE IS COMPUTED OVER IT; the
-- six readings are listed individually with their era, and the row count with a
-- live call is printed beside the row count, because a mean over 116 rows of
-- which 110 are null is a mean of something else. `fallback_reason` (non-null on
-- 110 of 116) is the field that says WHY, and it gets its own query below.
-- `social.decision`'s latency field is the unit's response time and NOT the
-- loop stall, two quantities under one name (results 158 section 11).
SELECT CASE WHEN ts <  '2026-10-14T01:01:51' THEN '1: no client'
            WHEN ts <  '2026-10-14T01:36:13' THEN '2: sync, ON the loop (n=1)'
            ELSE                                  '3: 166 live, off the loop'
       END AS era,
       COUNT(*) AS decision_rows,
       SUM(json_extract(json,'$.latency_ms') IS NOT NULL) AS rows_with_a_live_call,
       SUM(json_extract(json,'$.fallback_reason')='not_configured') AS not_configured,
       SUM(json_extract(json,'$.fallback_reason')='deferred')       AS deferred,
       ROUND(AVG(json_extract(json,'$.latency_ms')),1)              AS latency_ms_mean,
       MAX(json_extract(json,'$.latency_ms'))                       AS latency_ms_max
FROM ledger WHERE source='social'
  AND json_extract(json,'$.event')='social.decision' AND ts >= '2026-10-05'
GROUP BY era ORDER BY era;

-- (b2) WHY 110 OF 116 DECIDED WITHOUT A CALL. `fallback_reason` is the key the
-- row actually carries (gx10-1's key list; `reason` is ABSENT on all 116, so the
-- spelling I first reached for would have returned NULL on every row and read as
-- "no fallbacks"). This is the denominator question for the whole D3 story: if
-- the engine is answering 6 times in 116, the decision call is not what makes a
-- bid take 10 to 15 s.
SELECT json_extract(json,'$.fallback_reason') AS fallback_reason,
       COUNT(*) AS n,
       SUM(json_extract(json,'$.latency_ms') IS NOT NULL) AS with_a_live_call
FROM ledger WHERE source='social'
  AND json_extract(json,'$.event')='social.decision' AND ts >= '2026-10-05'
GROUP BY fallback_reason ORDER BY n DESC;

-- (c) TIER A BUSY at the submit: an engine-side ERROR or a non-terminal run
-- open on ANOTHER run_id in the same second.
WITH social AS (
  SELECT json_extract(json,'$.run_id') AS run_id, ts FROM ledger
  WHERE json_extract(json,'$.event')='turn_admitted'
    AND json_extract(json,'$.trigger')='proactive'
    AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05')
SELECT COUNT(*) AS proactive_admits,
       SUM(EXISTS (SELECT 1 FROM runs o
                   WHERE o.run_id <> s.run_id AND o.state='STREAMING'
                     AND o.ts <= s.ts
                     AND o.ts >= strftime('%Y-%m-%dT%H:%M:%S', s.ts, '-30 seconds'))) AS with_another_streaming
FROM social s;

-- (d) THE THINKING BUDGET / stay_silent: an l4 row whose reason is stay_silent,
-- against the run that was nonetheless submitted. BOTH NAMES CONFIRMED PRESENT
-- (gx10-1): `reason` on 4548 of 4548, `call_ms` on 1174 of 4548 -- so the mean
-- carries its own denominator on the row, because a mean over the rows that HAVE
-- a call_ms is a different quantity from a mean over all l4 rows, and the 3,374
-- without one are the refusals that never called. `latency_ms` is ABSENT on l4
-- (0 of 4548); `call_ms` is the only timing field it has.
SELECT json_extract(json,'$.reason') AS reason, COUNT(*) AS n,
       SUM(json_extract(json,'$.call_ms') IS NOT NULL) AS n_with_call_ms,
       ROUND(AVG(json_extract(json,'$.call_ms')),1) AS call_ms_mean,
       MAX(json_extract(json,'$.call_ms'))          AS call_ms_max
FROM ledger WHERE source='social'
  AND json_extract(json,'$.event')='social.l4' AND ts >= '2026-10-05'
GROUP BY reason ORDER BY n DESC;

-- (e) THE FIRST CLAUSE'S HOLD. `decode_pacing` rows are NOT double-encoded
-- (only `model_gateway` is), so `$.` reaches their keys directly.
-- **THE FIRST VERSION OF THIS QUERY WAS BOX-WIDE AND WAS READ AS A SOCIAL
-- FIGURE** (gx10-1's catch): it filtered on the event and the window only, so
-- its 325 rows are every run on the box including Ryan's voice turns, and
-- writing 193 ms up as "the hold on a social bid" would have been the pooling
-- fault -- the same shape as the 19-prototypes and the four-bench-sessions
-- rows. `decode_pacing` carries `run_id`, so it joins to the 89. Both arms are
-- kept and LABELLED, because the box-wide number is a useful control and is
-- not an answer about bids.
-- (e1) PROACTIVE ONLY -- the arm that answers the question.
WITH social AS (
  SELECT DISTINCT json_extract(json,'$.run_id') AS run_id FROM ledger
  WHERE json_extract(json,'$.event')='turn_admitted'
    AND json_extract(json,'$.trigger')='proactive'
    AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05')
SELECT 'proactive only' AS arm, COUNT(*) AS pacing_rows,
       ROUND(AVG(json_extract(L.json,'$.hold_s')),3) AS hold_s_mean,
       MAX(json_extract(L.json,'$.hold_s'))          AS hold_s_max,
       SUM(json_extract(L.json,'$.hold_release_mode')='event') AS mode_event,
       SUM(json_extract(L.json,'$.hold_release_mode')='poll')  AS mode_poll
FROM ledger AS L JOIN social s
  ON s.run_id = json_extract(L.json,'$.run_id')
WHERE json_extract(L.json,'$.event')='decode_pacing' AND L.ts >= '2026-10-05';

-- (e2) BOX-WIDE -- the control, labelled as one.
SELECT 'box-wide (the CONTROL, not a social figure)' AS arm, COUNT(*) AS pacing_rows,
       ROUND(AVG(json_extract(json,'$.hold_s')),3) AS hold_s_mean,
       MAX(json_extract(json,'$.hold_s'))          AS hold_s_max,
       SUM(json_extract(json,'$.hold_release_mode')='event') AS mode_event,
       SUM(json_extract(json,'$.hold_release_mode')='poll')  AS mode_poll
FROM ledger WHERE json_extract(json,'$.event')='decode_pacing' AND ts >= '2026-10-05';

-- ========== (a) THE COLD PREFIX, WHICH IS NOW THE LEADING CANDIDATE =========
-- WHY THIS QUERY EXISTS. Section 1's `ttft_ms mean 5751.4` and its
-- `ack_to_delta mean 5.748 s` are the same number to three digits, so the wait
-- is not a brain-side hold at all -- it is the engine's time to first token,
-- and (c) at 1 of 89 and (e) at a 193 ms event-released hold are both ruled
-- out. What the engine is doing with those seconds is prefill: `uncached_mean`
-- 6529 against `prompt_mean` 19657, a third of the prompt recomputed.
--
-- THE COMPARISON IS AGAINST HIS OWN VOICE TURNS IN THE SAME HOURS, because a
-- cached fraction has no meaning alone: his turns grow one prefix monotonically
-- and hit 90-100 percent (results 44), and a remark submitted on his session
-- carries a DIFFERENT prompt (the DIRECTIVE stands where his words would be),
-- so the question is whether a bid diverges from the sealed prefix and pays the
-- tail. The block is 3,184 tokens on this engine, so a divergence anywhere in
-- the last block costs that whole block.
--
-- PAIRED BY HOUR, never pooled: a social bid and a voice turn an hour apart sit
-- on different prefixes, and pooling them measures the hour.
WITH social AS (
  SELECT DISTINCT json_extract(json,'$.run_id') AS run_id FROM ledger
  WHERE json_extract(json,'$.event')='turn_admitted'
    AND json_extract(json,'$.trigger')='proactive'
    AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05'),
voice AS (
  SELECT DISTINCT json_extract(json,'$.run_id') AS run_id FROM ledger
  WHERE json_extract(json,'$.event')='turn_admitted'
    AND json_extract(json,'$.trigger')='voice'
    AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05'),
per_run AS (
  SELECT r.run_id,
         CASE WHEN s.run_id IS NOT NULL THEN 'social' ELSE 'voice' END AS arm,
         MIN(r.ts)                AS t0,
         MAX(r.ttft_ms)           AS ttft_ms,
         MAX(r.prompt_tokens)     AS prompt_tokens,
         MAX(r.cached_tokens)     AS cached_tokens
  FROM runs r
  LEFT JOIN social s ON s.run_id = r.run_id
  LEFT JOIN voice  v ON v.run_id = r.run_id
  WHERE (s.run_id IS NOT NULL OR v.run_id IS NOT NULL)
    AND r.ts >= '2026-10-05'
  GROUP BY r.run_id)
SELECT arm, COUNT(*) AS n,
       ROUND(AVG(prompt_tokens),0)                              AS prompt_mean,
       ROUND(AVG(cached_tokens),0)                              AS cached_mean,
       ROUND(AVG(prompt_tokens - COALESCE(cached_tokens,0)),0)   AS uncached_mean,
       MAX(prompt_tokens - COALESCE(cached_tokens,0))            AS uncached_max,
       --: THE RATIO IS THE READING, and it is computed per run and THEN
       --: averaged, never as a ratio of the two means (which weights the long
       --: prompts and is a different quantity wearing the same name).
       ROUND(AVG(1.0 * COALESCE(cached_tokens,0) / NULLIF(prompt_tokens,0)),4)
                                                                 AS cached_frac_mean,
       ROUND(AVG(ttft_ms),1) AS ttft_ms_mean, MAX(ttft_ms) AS ttft_ms_max,
       SUM(cached_tokens IS NULL) AS rows_missing_cached
FROM per_run GROUP BY arm ORDER BY arm;

-- (a2) THE ONE SCATTER THAT SETTLES THE MECHANISM: if the wait is prefill, then
-- uncached tokens and ttft move together WITHIN the social arm. Banded rather
-- than correlated, because n=89 and a coefficient over two populations would
-- hide the shape section 1's distribution already showed.
WITH social AS (
  SELECT DISTINCT json_extract(json,'$.run_id') AS run_id FROM ledger
  WHERE json_extract(json,'$.event')='turn_admitted'
    AND json_extract(json,'$.trigger')='proactive'
    AND json_extract(json,'$.run_id') IS NOT NULL AND ts >= '2026-10-05'),
per_run AS (
  SELECT r.run_id, MAX(r.ttft_ms) AS ttft_ms,
         MAX(r.prompt_tokens) - COALESCE(MAX(r.cached_tokens),0) AS uncached
  FROM runs r JOIN social s ON s.run_id = r.run_id
  WHERE r.ts >= '2026-10-05' GROUP BY r.run_id)
SELECT CASE WHEN uncached IS NULL     THEN 'x: no token counts'
            WHEN uncached <   1000    THEN 'a: under 1k uncached'
            WHEN uncached <   3200    THEN 'b: 1k-3.2k (under one block)'
            WHEN uncached <   6400    THEN 'c: 3.2k-6.4k (one-two blocks)'
            WHEN uncached <  12800    THEN 'd: 6.4k-12.8k'
            ELSE                           'e: over 12.8k' END AS uncached_band,
       COUNT(*) AS n,
       ROUND(AVG(ttft_ms),0) AS ttft_ms_mean,
       MIN(ttft_ms) AS ttft_lo, MAX(ttft_ms) AS ttft_hi
FROM per_run GROUP BY uncached_band ORDER BY uncached_band;
