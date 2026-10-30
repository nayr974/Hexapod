DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
BOOT=1792817460.867108
CAP=3743709
q(){ echo "### $1"; echo "QUERY: $2"; sqlite3 -readonly -header -column "$DB" "$2"; echo; }
JOIN="WITH d AS (
  SELECT l.ts AS dts, json_extract(l.json,'\$.ts') AS depoch,
         json_extract(l.json,'\$.chosen') AS chosen,
         ROUND(json_extract(l.json,'\$.probs.\"' || json_extract(l.json,'\$.chosen') || '\"'),4) AS top_p,
         json_extract(l.json,'\$.live_answer') AS live,
         json_extract(l.json,'\$.state_chars') AS chars,
         json_extract(l.json,'\$.latency_ms') AS ms
  FROM ledger l
  WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.decision'
    AND json_extract(l.json,'\$.kind')='addressed'
    AND json_extract(l.json,'\$.ts') >= $BOOT AND l.id <= $CAP
    AND json_extract(l.json,'\$.chosen') IN ('room','other_person','self')
    AND json_extract(l.json,'\$.live_answer')='robot'),
a AS (
  SELECT a.ts AS ats, unixepoch(a.ts) AS aepoch,
         json_extract(a.json,'\$.from')||' -> '||json_extract(a.json,'\$.to') AS transition,
         json_extract(a.json,'\$.reason') AS reason,
         COALESCE(json_extract(a.json,'\$.token'),'-') AS token,
         json_extract(a.json,'\$.overheard') AS overheard,
         COALESCE(json_extract(a.json,'\$.roster'),'-') AS roster,
         json_extract(a.json,'\$.chars') AS achars
  FROM ledger a
  WHERE a.source='social' AND json_extract(a.json,'\$.event')='social.addressing' AND a.id <= $CAP),
j AS (
  SELECT d.*, a.ats, a.transition, a.reason, a.token, a.overheard, a.roster, a.achars,
         ROW_NUMBER() OVER (PARTITION BY d.dts ORDER BY ABS(a.aepoch - d.depoch)) AS rn
  FROM d LEFT JOIN a ON ABS(a.aepoch - d.depoch) <= 2)"
q "4k: EVERY disagreement at or above 0.9 that would SILENCE an admitted turn -- both rows' fields, the addressing row matched by nearest ts within 2 s (neither row carries turn_id: 5d), '-' / NULL = no transition row, i.e. the state machine wrote none for that utterance" \
"$JOIN SELECT dts, chosen, top_p, live, chars, ms, ats AS addr_ts, transition, reason, token, overheard, roster FROM j WHERE rn=1 AND top_p >= 0.9 ORDER BY dts;"
q "4l: THE TEN MOST RECENT disagreements at or above 0.5 that would silence an admitted turn, by timestamp" \
"$JOIN SELECT dts, chosen, top_p, live, chars, ms, ats AS addr_ts, transition, reason, token, overheard FROM j WHERE rn=1 AND top_p >= 0.5 ORDER BY dts DESC LIMIT 10;"
q "4n: the full count of that disagreement class by floor, so the ten above have a denominator" \
"$JOIN SELECT COUNT(*) AS all_sup_and_admitted, SUM(CASE WHEN top_p>=0.5 THEN 1 ELSE 0 END) AS at_0_5, SUM(CASE WHEN top_p>=0.7 THEN 1 ELSE 0 END) AS at_0_7, SUM(CASE WHEN top_p>=0.8 THEN 1 ELSE 0 END) AS at_0_8, SUM(CASE WHEN top_p>=0.9 THEN 1 ELSE 0 END) AS at_0_9, SUM(CASE WHEN ats IS NULL THEN 1 ELSE 0 END) AS no_transition_row FROM j WHERE rn=1;"
