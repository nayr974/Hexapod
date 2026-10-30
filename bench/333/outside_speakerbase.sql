.mode column
.headers on
WITH spk AS (
  SELECT ts AS end_ts FROM ledger
   WHERE source='gateway' AND json_extract(json,'$.event')='body.speaker'
     AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z')
), ad AS (
  SELECT ts AS ats, json_extract(json,'$.reason') AS areason,
         json_extract(json,'$.token') AS atoken,
         json_extract(json,'$.from')||'->'||json_extract(json,'$.to') AS atrans
    FROM ledger WHERE source='social'
     AND json_extract(json,'$.event')='social.addressing'
     AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z')
), ut AS (
  SELECT id, ts,
         (SELECT MAX(end_ts) FROM spk WHERE spk.end_ts <= turns.ts) AS last_end
    FROM turns
   WHERE session_id='reachy' AND role='user' AND source IN ('voice','web')
     AND julianday(ts) >= julianday('2026-10-29T14:11:19.708Z') AND id <> 12315
), out21 AS (
  SELECT id, ts, round((julianday(ts)-julianday(last_end))*86400.0,1) AS gap_s
    FROM ut
   WHERE last_end IS NULL
      OR (julianday(ts)-julianday(last_end))*86400.0 >= 94.344
), j AS (
  SELECT out21.id, out21.ts, out21.gap_s, ad.areason, ad.atoken, ad.atrans,
         abs(julianday(ad.ats)-julianday(out21.ts))*86400.0 AS d,
         row_number() OVER (PARTITION BY out21.id
            ORDER BY abs(julianday(ad.ats)-julianday(out21.ts))) AS rn
    FROM out21 LEFT JOIN ad
      ON abs(julianday(ad.ats)-julianday(out21.ts))*86400.0 <= 3.0
)
SELECT id, ts, gap_s, areason AS reason, atoken AS token, atrans AS trans, round(d,2) AS dt_s
  FROM j WHERE rn=1 ORDER BY ts;
