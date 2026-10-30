DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
BOOT=1792817460.867108
CAP=3743709
TCAP=$(sqlite3 -readonly "$DB" "SELECT MAX(id) FROM turns WHERE unixepoch(ts) <= (SELECT unixepoch(MAX(l.ts)) FROM ledger l WHERE l.id <= $CAP);")
A="FROM ledger l WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.decision' AND json_extract(l.json,'\$.kind')='addressed' AND json_extract(l.json,'\$.ts') >= $BOOT AND l.id <= $CAP"
TP="json_extract(l.json,'\$.probs.\"' || json_extract(l.json,'\$.chosen') || '\"')"
SUP="json_extract(l.json,'\$.chosen') IN ('room','other_person','self')"
LIVE="COALESCE(json_extract(l.json,'\$.live_answer'),'(NULL)')"
q(){ echo "### $1"; echo "QUERY: $2"; sqlite3 -readonly "$DB" "$2"; echo; }
echo "TURNS CAP (same instant as the ledger cap): id <= $TCAP"; echo
q "2c-capped: DENOMINATOR -- his voice turns, 'reachy', role='user', source IN ('voice','web'), phantom id 12315 excluded BY ID, since BOOT, turns id <= $TCAP" \
"SELECT COUNT(*) AS his_turns, MIN(ts), MAX(ts) FROM turns WHERE session_id='reachy' AND role='user' AND source IN ('voice','web') AND id <> 12315 AND unixepoch(ts) >= $BOOT AND id <= $TCAP;"
q "2e-capped: the wider utterance stream the addressing gate judges on 'reachy' (voice/web/overheard), phantom excluded" \
"SELECT COALESCE(source,'(NULL)') AS src, COUNT(*) FROM turns WHERE session_id='reachy' AND role='user' AND source IN ('voice','web','overheard') AND id <> 12315 AND unixepoch(ts) >= $BOOT AND id <= $TCAP GROUP BY src ORDER BY src;"
q "4e: DOES CONFIDENCE PREDICT CORRECTNESS? top_p on the rows where the engine's folded answer AGREES with the live path vs where it DISAGREES (the whole of ruling 61's worry, results 157's n=1)" \
"SELECT CASE WHEN (CASE WHEN $SUP THEN 'not_robot' ELSE 'robot' END)=$LIVE THEN 'agree' ELSE 'disagree' END AS verdict, COUNT(*) AS n, ROUND(AVG($TP),4) AS mean_tp, ROUND(MIN($TP),4) AS min_tp, ROUND(MAX($TP),4) AS max_tp, SUM(CASE WHEN $TP>=0.8 THEN 1 ELSE 0 END) AS at_or_above_0_8, SUM(CASE WHEN $TP>=0.9 THEN 1 ELSE 0 END) AS at_or_above_0_9 $A GROUP BY verdict;"
q "4f: the same split's medians, nearest-rank, computed separately so the two distributions are comparable" \
"WITH r AS (SELECT $TP AS tp, CASE WHEN (CASE WHEN $SUP THEN 'not_robot' ELSE 'robot' END)=$LIVE THEN 'agree' ELSE 'disagree' END AS verdict $A) SELECT 'agree' AS verdict, (SELECT COUNT(*) FROM r WHERE verdict='agree') AS n, (SELECT ROUND(tp,6) FROM r WHERE verdict='agree' ORDER BY tp LIMIT 1 OFFSET (SELECT COUNT(*)/2 FROM r WHERE verdict='agree')) AS p50 UNION ALL SELECT 'disagree', (SELECT COUNT(*) FROM r WHERE verdict='disagree'), (SELECT ROUND(tp,6) FROM r WHERE verdict='disagree' ORDER BY tp LIMIT 1 OFFSET (SELECT COUNT(*)/2 FROM r WHERE verdict='disagree'));"
q "4g: TWO-BY-TWO AT 0.5 (the best-separating floor among the brief's four candidates, by 4d)" \
"SELECT $LIVE AS live, CASE WHEN $TP>=0.5 AND $SUP THEN 'not_robot' ELSE 'robot' END AS engine_effect, COUNT(*) AS n $A GROUP BY live, engine_effect ORDER BY live, engine_effect;"
q "5c: CONTROL for the latency figure -- worth rows' own latency_ms over the same span, the other live question on the same service" \
"SELECT json_extract(l.json,'\$.kind') AS kind, COUNT(*) AS n, SUM(CASE WHEN json_extract(l.json,'\$.latency_ms') IS NULL THEN 1 ELSE 0 END) AS null_ms, MIN(json_extract(l.json,'\$.latency_ms')), ROUND(AVG(json_extract(l.json,'\$.latency_ms')),1), MAX(json_extract(l.json,'\$.latency_ms')) FROM ledger l WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.decision' AND json_extract(l.json,'\$.kind') IN ('worth','response') AND json_extract(l.json,'\$.ts') >= $BOOT AND l.id <= $CAP GROUP BY kind;"
q "5d: is a PER-TURN total carried anywhere on these rows? the full key list again, with turn_id/run_id's types (a NULL cannot join a turn)" \
"SELECT je.key, je.type, COUNT(*) FROM ledger l, json_each(l.json) je WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.decision' AND json_extract(l.json,'\$.kind')='addressed' AND json_extract(l.json,'\$.ts') >= $BOOT AND l.id <= $CAP AND je.key IN ('turn_id','run_id','latency_ms','state_chars') GROUP BY je.key, je.type ORDER BY je.key;"
