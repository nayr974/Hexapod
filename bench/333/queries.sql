-- 333 (296 step 3): did the robot keep listening through his quick replies.
-- Box gx10-1. Read-only:  sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
-- WINDOW START is read from the box, not typed (Q0 in read.txt):
--   journalctl --user -u brain.service -o short-iso-precise | grep 'Started brain.service'
--   -> 2026-10-29T14:11:19.708298+00:00  (the restart that published 296 step 2)
-- Every ledger query carries an explicit source=.  Every time filter is julianday(),
-- never a string compare.  id 12315 (2026-10-29T18:40:25.984Z) is the known phantom
-- voice/user row with no speech behind it and is excluded by id everywhere below.
-- THE END 296 STEP 2 ANCHORS ON: the falling edge of the one speaking predicate
-- (speaking_state.SpeakingWriter.note -> addressing.step_speech_ended), re-stamped by
-- the Pi's speaker_report (addressing.step_speaker_drained), NOT turns.spoken_ms.
-- Its store witnesses are the gateway `body.speaker` row (the report; carries
-- window_base, read at body/telemetry.py:speaker) and, for the provisional base
-- step_robot_spoke takes, the social.addressing row with reason='remark'.

-- Q1  session census in the window (bench sessions excluded by measurement, not faith)
SELECT session_id, source, role, count(*) n, min(ts), max(ts) FROM turns
 WHERE julianday(ts) >= julianday('2026-10-29T14:11:19.708Z')
 GROUP BY session_id, source, role ORDER BY n DESC;
-- Q1b control: all-time session census (the bench names exist, with 0 rows in Q1)
SELECT session_id, count(*) n, min(ts), max(ts) FROM turns
 GROUP BY session_id ORDER BY n DESC LIMIT 15;

-- Q2  the phantom row and its neighbours
SELECT id, ts, source, role, speech_outcome, spoken_ms, length(text) chars FROM turns
 WHERE session_id='reachy' AND ts LIKE '2026-10-29T18:40:2%' ORDER BY ts;

-- Q3  his channels in the window, the denominator
SELECT source, count(*) n, min(ts), max(ts) FROM turns
 WHERE session_id='reachy' AND role='user' AND source IN ('voice','web','overheard')
   AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z') GROUP BY source;

-- Q4  body.speaker: key list with each member's type, then end_reason x window_base
SELECT je.key, je.type FROM ledger, json_each(ledger.json) je
 WHERE ledger.source='gateway' AND json_extract(ledger.json,'$.event')='body.speaker'
   AND julianday(ledger.ts) >= julianday('2026-10-29T14:11:19.708Z')
 ORDER BY ledger.id DESC LIMIT 18;
SELECT json_extract(json,'$.end_reason') er, json_extract(json,'$.window_base') wb,
       count(*) n FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.event')='body.speaker'
   AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z') GROUP BY er, wb;

-- Q5  THE HEADLINE.  Each of his turns against the LATEST base witness at or before it
--     (speaker_report OR remark_occasion), banded on REPLY_WINDOW_S = 94.344 s.
WITH w(s) AS (VALUES('2026-10-29T14:11:19.708Z')),
base AS (
  SELECT ts AS b_ts, 'speaker_report' AS kind FROM ledger, w
   WHERE source='gateway' AND json_extract(json,'$.event')='body.speaker'
     AND julianday(ts) >= julianday(w.s)
  UNION ALL
  SELECT ts AS b_ts, 'remark_occasion' AS kind FROM ledger, w
   WHERE source='social' AND json_extract(json,'$.event')='social.addressing'
     AND json_extract(json,'$.reason')='remark' AND julianday(ts) >= julianday(w.s)),
ut AS (
  SELECT turns.id, turns.ts, turns.source,
         (SELECT MAX(b_ts) FROM base WHERE base.b_ts <= turns.ts) AS last_end
    FROM turns, w
   WHERE session_id='reachy' AND role='user' AND turns.source IN ('voice','web','overheard')
     AND julianday(turns.ts) >= julianday(w.s) AND turns.id <> 12315),
g AS (SELECT ut.*, (julianday(ts)-julianday(last_end))*86400.0 AS gap_s FROM ut)
SELECT source, CASE WHEN last_end IS NULL THEN 'no-base-observed'
                    WHEN gap_s < 94.344 THEN 'INSIDE' ELSE 'outside' END AS band,
       count(*) n, round(min(gap_s),3) min_gap, round(max(gap_s),3) max_gap
  FROM g GROUP BY source, band ORDER BY source, band;

-- Q6  the same with the NARROWER base (speaker_report alone, 296 step 1's instrument),
--     printed so the difference is visible and not hidden in a choice
WITH spk AS (SELECT ts AS end_ts FROM ledger WHERE source='gateway'
   AND json_extract(json,'$.event')='body.speaker'
   AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z')),
t AS (SELECT id, ts, source,
        (SELECT MAX(end_ts) FROM spk WHERE spk.end_ts <= turns.ts) AS last_end FROM turns
      WHERE session_id='reachy' AND role='user' AND source IN ('voice','web','overheard')
        AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z') AND id <> 12315),
g AS (SELECT t.*, (julianday(ts)-julianday(last_end))*86400.0 AS gap_s FROM t)
SELECT source, CASE WHEN last_end IS NULL THEN 'no-base-observed'
                    WHEN gap_s < 94.344 THEN 'INSIDE' ELSE 'outside' END AS band,
       count(*) n, round(min(gap_s),3) min_gap, round(max(gap_s),3) max_gap
  FROM g GROUP BY source, band ORDER BY source, band;

-- Q7/Q8/Q9/Q10: in bench/333/dist.sql and bench/333/outside.sql, run verbatim.
