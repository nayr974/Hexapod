DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
BOOT=1792817460.867108
CAP=3743709
q(){ echo "### $1"; echo "QUERY: $2"; sqlite3 -readonly "$DB" "$2"; echo; }
q "4h: social.addressing key list with each member's type (the first move on this key), over the same span" \
"SELECT je.key, je.type, COUNT(*) FROM ledger l, json_each(l.json) je WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.addressing' AND unixepoch(l.ts) >= $BOOT AND l.id <= $CAP GROUP BY je.key, je.type ORDER BY je.key;"
q "4i: social.addressing transition census over the span: from -> to by reason, with the token" \
"SELECT json_extract(l.json,'\$.from') AS frm, json_extract(l.json,'\$.to') AS too, json_extract(l.json,'\$.reason') AS reason, COALESCE(json_extract(l.json,'\$.token'),'(NULL)') AS token, COUNT(*) AS n FROM ledger l WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.addressing' AND unixepoch(l.ts) >= $BOOT AND l.id <= $CAP GROUP BY frm, too, reason, token ORDER BY n DESC;"
q "4j: WHY A JOIN BY TURN IS NOT AVAILABLE -- how many addressing rows exist at all against 1,276 asks (a transition writes a row; an utterance inside one open conversation does not)" \
"SELECT (SELECT COUNT(*) FROM ledger l WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.addressing' AND unixepoch(l.ts) >= $BOOT AND l.id <= $CAP) AS addressing_rows, (SELECT COUNT(*) FROM ledger l WHERE l.source='social' AND json_extract(l.json,'\$.event')='social.decision' AND json_extract(l.json,'\$.kind')='addressed' AND json_extract(l.json,'\$.ts') >= $BOOT AND l.id <= $CAP) AS asks;"
