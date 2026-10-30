.mode column
.headers on
-- Q9 THE ONE NAMED EXCHANGE: the only two of his utterances inside the window that
-- were refused, and the rows that say why.  2026-10-30T03:18:49Z..03:19:35Z.
SELECT id, ts, source, speaker, substr(text,1,60) t60, length(text) chars FROM turns
 WHERE session_id='reachy' AND julianday(ts) >= julianday('2026-10-30T03:18:40Z')
   AND julianday(ts) <= julianday('2026-10-30T03:19:40Z') ORDER BY ts;
SELECT '-- social.addressing:';
SELECT ts, json FROM ledger WHERE source='social'
   AND json_extract(json,'$.event')='social.addressing'
   AND julianday(ts) >= julianday('2026-10-30T03:18:00Z')
   AND julianday(ts) <= julianday('2026-10-30T03:21:00Z') ORDER BY ts;
SELECT '-- the gateway refusals:';
SELECT ts, json_extract(json,'$.event') ev, json_extract(json,'$.gate') gate,
       json_extract(json,'$.reason') reason, json_extract(json,'$.speaker') who,
       json_extract(json,'$.transcript_chars') chars FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.event') IN ('turn_null_run','turn_dropped')
   AND julianday(ts) >= julianday('2026-10-30T03:18:00Z')
   AND julianday(ts) <= julianday('2026-10-30T03:21:00Z') ORDER BY ts;
SELECT '-- Q13 social.addressing reason census in the window:';
SELECT json_extract(json,'$.from') f, json_extract(json,'$.to') t,
       json_extract(json,'$.reason') reason, count(*) n,
       sum(json_extract(json,'$.token') IS NOT NULL) with_token FROM ledger
 WHERE source='social' AND json_extract(json,'$.event')='social.addressing'
   AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z')
 GROUP BY f,t,reason ORDER BY n DESC;
