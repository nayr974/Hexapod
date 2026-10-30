.mode column
.headers on
-- Q11a turn_dropped key list with types (the field is `reason`; there is NO `gate` key)
SELECT je.key, je.type FROM ledger, json_each(ledger.json) je
 WHERE ledger.source='gateway' AND json_extract(ledger.json,'$.event')='turn_dropped'
   AND julianday(ledger.ts) >= julianday('2026-10-29T14:11:19.708Z')
 ORDER BY ledger.id DESC LIMIT 9;
-- Q11b turn_dropped census in the window
SELECT json_extract(json,'$.reason') reason, json_extract(json,'$.session_id') sess,
       count(*) n FROM ledger
 WHERE source='gateway' AND json_extract(json,'$.event')='turn_dropped'
   AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z')
 GROUP BY reason, sess ORDER BY n DESC;
-- Q11c the drops that are NOT the overheard refusal, with their gap to the last base
WITH w(s) AS (VALUES('2026-10-29T14:11:19.708Z')),
base AS (SELECT ts AS b_ts FROM ledger, w WHERE source='gateway'
     AND json_extract(json,'$.event')='body.speaker' AND julianday(ts) >= julianday(w.s)
  UNION ALL SELECT ts AS b_ts FROM ledger, w WHERE source='social'
     AND json_extract(json,'$.event')='social.addressing'
     AND json_extract(json,'$.reason')='remark' AND julianday(ts) >= julianday(w.s))
SELECT ts, json_extract(json,'$.reason') reason, json_extract(json,'$.text_chars') chars,
       round((julianday(ts)-julianday((SELECT MAX(b_ts) FROM base
          WHERE base.b_ts <= ledger.ts)))*86400.0,3) gap_s
  FROM ledger, w WHERE source='gateway'
   AND json_extract(json,'$.event')='turn_dropped' AND julianday(ts) >= julianday(w.s)
   AND json_extract(json,'$.reason') NOT IN ('addressing:overheard') ORDER BY ts;
-- Q11d the 220 overheard drops against the 209 overheard turn rows
WITH d AS (SELECT ts, json_extract(json,'$.text_chars') c FROM ledger
   WHERE source='gateway' AND json_extract(json,'$.event')='turn_dropped'
     AND json_extract(json,'$.reason')='addressing:overheard'
     AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z'))
SELECT count(*) drops,
  sum(EXISTS(SELECT 1 FROM turns WHERE session_id='reachy' AND source='overheard'
     AND abs(julianday(turns.ts)-julianday(d.ts))*86400.0 <= 1.0)) with_a_turn_row,
  sum(c=0) zero_chars FROM d;
