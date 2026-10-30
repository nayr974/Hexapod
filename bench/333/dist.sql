-- Q7 the reply-gap distribution of the TAKEN inside-window turns (p50/p90/max)
-- Q8 how many of them exceed the PRE-296 30 s window, and each such gap
-- Q10 (last block) the turns that fell OUTSIDE, with their addressing row
.mode column
.headers on
WITH w(s) AS (VALUES('2026-10-29T14:11:19.708Z')),
base AS (
  SELECT ts AS b_ts FROM ledger, w
   WHERE source='gateway' AND json_extract(json,'$.event')='body.speaker'
     AND julianday(ts) >= julianday(w.s)
  UNION ALL
  SELECT ts AS b_ts FROM ledger, w
   WHERE source='social' AND json_extract(json,'$.event')='social.addressing'
     AND json_extract(json,'$.reason')='remark' AND julianday(ts) >= julianday(w.s)
), ut AS (
  SELECT turns.id, turns.ts, turns.source,
         (SELECT MAX(b_ts) FROM base WHERE base.b_ts <= turns.ts) AS last_end
    FROM turns, w
   WHERE session_id='reachy' AND role='user' AND turns.source IN ('voice','web')
     AND julianday(turns.ts) >= julianday(w.s) AND turns.id <> 12315
), g AS (SELECT ut.*, (julianday(ts)-julianday(last_end))*86400.0 AS gap_s FROM ut),
ins AS (SELECT gap_s, row_number() OVER (ORDER BY gap_s) rn, count(*) OVER () n
          FROM g WHERE gap_s < 94.344)
SELECT n AS taken_inside,
       round(min(CASE WHEN rn >= (n+1)/2 THEN gap_s END),3) AS p50,
       round(min(CASE WHEN rn >= CAST(0.9*n + 0.9999 AS INT) THEN gap_s END),3) AS p90,
       round(max(gap_s),3) AS max_gap
  FROM ins;
SELECT '--- how many of the inside-window taken replies exceed the PRE-296 30 s window ---';
WITH w(s) AS (VALUES('2026-10-29T14:11:19.708Z')),
base AS (
  SELECT ts AS b_ts FROM ledger, w WHERE source='gateway'
     AND json_extract(json,'$.event')='body.speaker' AND julianday(ts) >= julianday(w.s)
  UNION ALL SELECT ts AS b_ts FROM ledger, w WHERE source='social'
     AND json_extract(json,'$.event')='social.addressing'
     AND json_extract(json,'$.reason')='remark' AND julianday(ts) >= julianday(w.s)
), ut AS (
  SELECT turns.id, turns.ts,
         (SELECT MAX(b_ts) FROM base WHERE base.b_ts <= turns.ts) AS last_end
    FROM turns, w WHERE session_id='reachy' AND role='user'
     AND turns.source IN ('voice','web') AND julianday(turns.ts) >= julianday(w.s)
     AND turns.id <> 12315
), g AS (SELECT ut.*, (julianday(ts)-julianday(last_end))*86400.0 AS gap_s FROM ut)
SELECT sum(gap_s >= 30.0) AS over_30s, sum(gap_s < 30.0) AS under_30s, count(*) AS n
  FROM g WHERE gap_s < 94.344;
SELECT '--- the gaps over 30 s, individually ---';
WITH w(s) AS (VALUES('2026-10-29T14:11:19.708Z')),
base AS (
  SELECT ts AS b_ts FROM ledger, w WHERE source='gateway'
     AND json_extract(json,'$.event')='body.speaker' AND julianday(ts) >= julianday(w.s)
  UNION ALL SELECT ts AS b_ts FROM ledger, w WHERE source='social'
     AND json_extract(json,'$.event')='social.addressing'
     AND json_extract(json,'$.reason')='remark' AND julianday(ts) >= julianday(w.s)
), ut AS (
  SELECT turns.id, turns.ts, turns.speaker,
         (SELECT MAX(b_ts) FROM base WHERE base.b_ts <= turns.ts) AS last_end
    FROM turns, w WHERE session_id='reachy' AND role='user'
     AND turns.source IN ('voice','web') AND julianday(turns.ts) >= julianday(w.s)
     AND turns.id <> 12315
), g AS (SELECT ut.*, (julianday(ts)-julianday(last_end))*86400.0 AS gap_s FROM ut)
SELECT id, ts, speaker, round(gap_s,3) gap_s, last_end FROM g
 WHERE gap_s >= 30.0 AND gap_s < 94.344 ORDER BY gap_s;
SELECT '--- the 6 OUTSIDE, with the nearest addressing row ---';
WITH w(s) AS (VALUES('2026-10-29T14:11:19.708Z')),
base AS (
  SELECT ts AS b_ts FROM ledger, w WHERE source='gateway'
     AND json_extract(json,'$.event')='body.speaker' AND julianday(ts) >= julianday(w.s)
  UNION ALL SELECT ts AS b_ts FROM ledger, w WHERE source='social'
     AND json_extract(json,'$.event')='social.addressing'
     AND json_extract(json,'$.reason')='remark' AND julianday(ts) >= julianday(w.s)
), ad AS (
  SELECT ts AS ats, json_extract(json,'$.reason') AS areason,
         json_extract(json,'$.token') AS atoken,
         json_extract(json,'$.from')||'->'||json_extract(json,'$.to') AS atrans
    FROM ledger, w WHERE source='social'
     AND json_extract(json,'$.event')='social.addressing' AND julianday(ts) >= julianday(w.s)
), ut AS (
  SELECT turns.id, turns.ts,
         (SELECT MAX(b_ts) FROM base WHERE base.b_ts <= turns.ts) AS last_end
    FROM turns, w WHERE session_id='reachy' AND role='user'
     AND turns.source IN ('voice','web') AND julianday(turns.ts) >= julianday(w.s)
     AND turns.id <> 12315
), o AS (SELECT id, ts, round((julianday(ts)-julianday(last_end))*86400.0,1) gap_s
           FROM ut WHERE last_end IS NULL
              OR (julianday(ts)-julianday(last_end))*86400.0 >= 94.344),
j AS (SELECT o.id, o.ts, o.gap_s, ad.areason, ad.atoken, ad.atrans,
             abs(julianday(ats)-julianday(o.ts))*86400.0 d,
             row_number() OVER (PARTITION BY o.id ORDER BY abs(julianday(ats)-julianday(o.ts))) rn
        FROM o LEFT JOIN ad ON abs(julianday(ad.ats)-julianday(o.ts))*86400.0 <= 3.0)
SELECT id, ts, gap_s, areason reason, atoken token, atrans trans, round(d,2) dt_s
  FROM j WHERE rn=1 ORDER BY ts;
