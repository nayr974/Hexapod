.mode column
.headers on
-- Q12 THE STRUCTURAL CONTROL. Every `unanswered` close in the window against the
-- speech end before it and the speech end after it, and the NEXT reply's played_s:
-- played_s >= before_s would mean the close fired while that reply's audio was
-- already playing -- the pre-296 fault signature (results 296 3.1: 4 of 4).
WITH w(s) AS (VALUES('2026-10-29T14:11:19.708Z')),
spk AS (SELECT ts AS e, json_extract(json,'$.played_s') p,
               json_extract(json,'$.window_base') wb FROM ledger, w
         WHERE source='gateway' AND json_extract(json,'$.event')='body.speaker'
           AND julianday(ts) >= julianday(w.s)),
cl AS (SELECT ts FROM ledger, w WHERE source='social'
        AND json_extract(json,'$.event')='social.addressing'
        AND json_extract(json,'$.reason')='unanswered' AND julianday(ts) >= julianday(w.s)),
j AS (SELECT cl.ts cts,
        (SELECT MAX(e) FROM spk WHERE e <= cl.ts) pe,
        (SELECT MIN(e) FROM spk WHERE e >  cl.ts) ne FROM cl)
SELECT j.cts, round((julianday(j.cts)-julianday(j.pe))*86400.0,3) after_prev_end_s,
       round((julianday(j.ne)-julianday(j.cts))*86400.0,3) before_next_end_s,
       spk.p played_s, spk.wb window_base,
       CASE WHEN spk.p IS NULL THEN 'played_s ABSENT'
            WHEN spk.p >= (julianday(j.ne)-julianday(j.cts))*86400.0 THEN 'MID-SENTENCE'
            ELSE 'in silence' END verdict
  FROM j LEFT JOIN spk ON spk.e = j.ne ORDER BY before_next_end_s;
