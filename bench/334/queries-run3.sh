DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
BOOT=1792817460.867108
CAP=3743709
A="FROM ledger l WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.decision' AND json_extract(l.json,'\$.kind')='addressed' AND json_extract(l.json,'\$.ts') >= $BOOT AND l.id <= $CAP"
TP="json_extract(l.json,'\$.probs.\"' || json_extract(l.json,'\$.chosen') || '\"')"
SUP="json_extract(l.json,'\$.chosen') IN ('room','other_person','self')"
LIVE="COALESCE(json_extract(l.json,'\$.live_answer'),'(NULL)')"
q(){ echo "### $1"; echo "QUERY: $2"; sqlite3 -readonly "$DB" "$2"; echo; }
echo "POPULATION FROZEN: ledger id <= $CAP (max id at 2026-10-30T18:22:11Z), json \$.ts >= $BOOT (the first boot that carried the knob)"; echo
q "P1: the frozen population, and that NOTHING precedes the boot" \
"SELECT (SELECT COUNT(*) FROM ledger l WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.decision' AND json_extract(l.json,'\$.kind')='addressed' AND l.id <= $CAP) AS all_time_capped, (SELECT COUNT(*) $A) AS since_boot, (SELECT COUNT(*) FROM ledger l WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.decision' AND json_extract(l.json,'\$.kind')='addressed' AND json_extract(l.json,'\$.ts') < $BOOT) AS before_boot, (SELECT MIN(l.ts) $A) AS first_ts, (SELECT MAX(l.ts) $A) AS last_ts;"
q "3a: CONTROL -- chosen IS the argmax on every row and probs sums to 1 (top_p is probs[chosen], client.py:167)" \
"SELECT COUNT(*) AS n, SUM(CASE WHEN ABS($TP - (SELECT MAX(je.value) FROM json_each(l.json,'\$.probs') je)) < 1e-9 THEN 1 ELSE 0 END) AS chosen_is_argmax, ROUND(MIN((SELECT SUM(je.value) FROM json_each(l.json,'\$.probs') je)),6) AS min_sum, ROUND(MAX((SELECT SUM(je.value) FROM json_each(l.json,'\$.probs') je)),6) AS max_sum, SUM(CASE WHEN (SELECT COUNT(*) FROM json_each(l.json,'\$.probs') je)=4 THEN 1 ELSE 0 END) AS four_options $A;"
q "3b: chosen census with its top_p range" \
"SELECT json_extract(l.json,'\$.chosen') AS chosen, COUNT(*) AS n, ROUND(MIN($TP),4) AS min_tp, ROUND(AVG($TP),4) AS mean_tp, ROUND(MAX($TP),4) AS max_tp $A GROUP BY chosen ORDER BY n DESC;"
q "3c: posterior distribution of top_p: p10/p50/p90 nearest-rank, min, max" \
"WITH d AS (SELECT $TP AS tp $A ORDER BY tp), n AS (SELECT COUNT(*) c FROM d) SELECT (SELECT c FROM n) AS n, (SELECT ROUND(tp,6) FROM d LIMIT 1 OFFSET CAST((SELECT c FROM n)*0.10 AS INT)) AS p10, (SELECT ROUND(tp,6) FROM d LIMIT 1 OFFSET CAST((SELECT c FROM n)*0.50 AS INT)) AS p50, (SELECT ROUND(tp,6) FROM d LIMIT 1 OFFSET CAST((SELECT c FROM n)*0.90 AS INT)) AS p90, (SELECT ROUND(MIN(tp),6) FROM d) AS mn, (SELECT ROUND(MAX(tp),6) FROM d) AS mx;"
q "3d: floor counts: cleared, would-suppress (cleared AND chosen in ADDRESSED_SUPPRESSING, questions.py:131), cleared-but-robot (can never suppress)" \
"SELECT 0.5 AS floor, SUM(CASE WHEN $TP>=0.5 THEN 1 ELSE 0 END) AS cleared, SUM(CASE WHEN $TP>=0.5 AND $SUP THEN 1 ELSE 0 END) AS would_suppress $A
UNION ALL SELECT 0.7, SUM(CASE WHEN $TP>=0.7 THEN 1 ELSE 0 END), SUM(CASE WHEN $TP>=0.7 AND $SUP THEN 1 ELSE 0 END) $A
UNION ALL SELECT 0.8, SUM(CASE WHEN $TP>=0.8 THEN 1 ELSE 0 END), SUM(CASE WHEN $TP>=0.8 AND $SUP THEN 1 ELSE 0 END) $A
UNION ALL SELECT 0.9, SUM(CASE WHEN $TP>=0.9 THEN 1 ELSE 0 END), SUM(CASE WHEN $TP>=0.9 AND $SUP THEN 1 ELSE 0 END) $A;"
q "4a: live_answer census (gates.py's two-valued live vocabulary; NULL = the gate did not judge)" \
"SELECT $LIVE AS live, COUNT(*) $A GROUP BY live ORDER BY live;"
q "4b: ANSWER AGREEMENT, FLOOR-FREE -- the engine's four options folded to the live path's two (robot vs not_robot). This is the CEILING any floor can reach" \
"SELECT $LIVE AS live, CASE WHEN $SUP THEN 'not_robot' ELSE 'robot' END AS engine, COUNT(*) AS n $A GROUP BY live, engine ORDER BY live, engine;"
q "4c: THE TWO-BY-TWO AT 0.9 -- the engine's EFFECT as a consumer (suppress only when cleared AND suppressing; otherwise the live path stands, which in effect answers 'robot')" \
"SELECT $LIVE AS live, CASE WHEN $TP>=0.9 AND $SUP THEN 'not_robot' ELSE 'robot' END AS engine_effect, COUNT(*) AS n $A GROUP BY live, engine_effect ORDER BY live, engine_effect;"
q "4d: AGREEMENT SWEEP -- the floor's agreement with the live path, 0.30 to 1.00 in 0.05 steps, so 'best separating' is a number and not a choice" \
"WITH f(v) AS (VALUES(0.30),(0.35),(0.40),(0.45),(0.50),(0.55),(0.60),(0.65),(0.70),(0.75),(0.80),(0.85),(0.90),(0.95),(1.00)), r AS (SELECT $TP AS tp, $SUP AS sup, $LIVE AS live $A) SELECT f.v AS floor, COUNT(*) AS n, SUM(CASE WHEN (CASE WHEN r.tp>=f.v AND r.sup THEN 'not_robot' ELSE 'robot' END)=r.live THEN 1 ELSE 0 END) AS agree, ROUND(100.0*SUM(CASE WHEN (CASE WHEN r.tp>=f.v AND r.sup THEN 'not_robot' ELSE 'robot' END)=r.live THEN 1 ELSE 0 END)/COUNT(*),2) AS agree_pct, SUM(CASE WHEN r.tp>=f.v AND r.sup AND r.live='robot' THEN 1 ELSE 0 END) AS would_silence_an_admitted_turn FROM r CROSS JOIN f GROUP BY f.v ORDER BY f.v;"
q "5a: LATENCY -- do the rows carry their own timing? latency_ms on the addressed rows" \
"SELECT COUNT(*) AS n, SUM(CASE WHEN json_extract(l.json,'\$.latency_ms') IS NULL THEN 1 ELSE 0 END) AS null_ms, MIN(json_extract(l.json,'\$.latency_ms')) AS min_ms, ROUND(AVG(json_extract(l.json,'\$.latency_ms')),1) AS mean_ms, MAX(json_extract(l.json,'\$.latency_ms')) AS max_ms $A;"
q "5b: latency percentiles of the extra question, nearest-rank" \
"WITH d AS (SELECT json_extract(l.json,'\$.latency_ms') AS ms $A ORDER BY ms), n AS (SELECT COUNT(*) c FROM d) SELECT (SELECT c FROM n) AS n, (SELECT ms FROM d LIMIT 1 OFFSET CAST((SELECT c FROM n)*0.50 AS INT)) AS p50_ms, (SELECT ms FROM d LIMIT 1 OFFSET CAST((SELECT c FROM n)*0.90 AS INT)) AS p90_ms, (SELECT ms FROM d LIMIT 1 OFFSET CAST((SELECT c FROM n)*0.99 AS INT)) AS p99_ms;"
