.mode column
.headers on
-- Q10: his voice/web turns in the window that fell OUTSIDE the 94.344 s window
--      (full base: speaker_report OR remark_occasion), each with the social.addressing
--      row nearest in time within 3 s -- `name` + `token` is "taken only by name".
WITH w(s) AS (VALUES('2026-10-29T14:11:19.708Z')),
base AS (
  SELECT ts AS b_ts FROM ledger, w WHERE source='gateway'
     AND json_extract(json,'$.event')='body.speaker' AND julianday(ts) >= julianday(w.s)
  UNION ALL SELECT ts AS b_ts FROM ledger, w WHERE source='social'
     AND json_extract(json,'$.event')='social.addressing'
     AND json_extract(json,'$.reason')='remark' AND julianday(ts) >= julianday(w.s)),
ad AS (SELECT ts AS ats, json_extract(json,'$.reason') AS areason,
              json_extract(json,'$.token') AS atoken,
              json_extract(json,'$.from')||'->'||json_extract(json,'$.to') AS atrans
         FROM ledger, w WHERE source='social'
          AND json_extract(json,'$.event')='social.addressing'
          AND julianday(ts) >= julianday(w.s)),
ut AS (SELECT turns.id, turns.ts,
         (SELECT MAX(b_ts) FROM base WHERE base.b_ts <= turns.ts) AS last_end
         FROM turns, w WHERE session_id='reachy' AND role='user'
          AND turns.source IN ('voice','web')
          AND julianday(turns.ts) >= julianday(w.s) AND turns.id <> 12315),
o AS (SELECT id, ts, round((julianday(ts)-julianday(last_end))*86400.0,1) gap_s FROM ut
       WHERE last_end IS NULL
          OR (julianday(ts)-julianday(last_end))*86400.0 >= 94.344),
j AS (SELECT o.id, o.ts, o.gap_s, ad.areason, ad.atoken, ad.atrans,
             abs(julianday(ats)-julianday(o.ts))*86400.0 d,
             row_number() OVER (PARTITION BY o.id
               ORDER BY abs(julianday(ats)-julianday(o.ts))) rn
        FROM o LEFT JOIN ad ON abs(julianday(ad.ats)-julianday(o.ts))*86400.0 <= 3.0)
SELECT id, ts, gap_s, areason reason, atoken token, atrans trans, round(d,2) dt_s
  FROM j WHERE rn=1 ORDER BY ts;
