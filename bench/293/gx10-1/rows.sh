#!/bin/bash
# rows.sh -- the publish step line's row reads. Read-only, explicit source= on
# every ledger query. Marker: gx10-1 publish 293-album-leg + 295-step-2.
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
B="$1"   # ISO bound: the new brain child's start
Q(){ sqlite3 "$DB" "$1"; }
echo "## rows.sh  marker=gx10-1-publish-293album-295step2  taken $(date -u +%Y-%m-%dT%H:%M:%SZ)  bound=$B"
echo "-- boot boundary: brain_started rows, all sources, last 3 --"
Q "SELECT ts, source, json_extract(json,'\$.event') FROM ledger WHERE json_extract(json,'\$.event')='brain_started' ORDER BY id DESC LIMIT 3;"
echo "-- NEXT brain_started at/after bound (the right-hand bound; blank = none yet) --"
Q "SELECT ts FROM ledger WHERE json_extract(json,'\$.event')='brain_started' AND ts > '$B' ORDER BY id LIMIT 1;"
echo "-- perception tick_started since bound (source='perception') --"
Q "SELECT count(*), min(ts), max(ts) FROM ledger WHERE source='perception' AND json_extract(json,'\$.event')='tick_started' AND ts >= '$B';"
echo "   all-time control: $(Q "SELECT count(*) FROM ledger WHERE source='perception' AND json_extract(json,'\$.event')='tick_started';")"
echo "-- curiosity.decay rows since bound (source='memory'), with open_by_budget --"
Q "SELECT ts, json_extract(json,'\$.open_by_budget') FROM ledger WHERE source='memory' AND json_extract(json,'\$.event')='curiosity.decay' AND ts >= '$B' ORDER BY id;"
echo "   all-time control: $(Q "SELECT count(*) FROM ledger WHERE source='memory' AND json_extract(json,'\$.event')='curiosity.decay';")  with non-null open_by_budget all-time: $(Q "SELECT count(*) FROM ledger WHERE source='memory' AND json_extract(json,'\$.event')='curiosity.decay' AND json_type(json,'\$.open_by_budget') IS NOT NULL;")"
echo "-- roon tool rows: event census all-time, source='integration' --"
Q "SELECT json_extract(json,'\$.event') AS e, count(*) FROM ledger WHERE source='integration' AND e LIKE 'roon%' GROUP BY e ORDER BY 2 DESC;"
echo "-- tool_call rows naming a roon tool, all-time, by name (source='brain') --"
Q "SELECT source, json_extract(json,'\$.name') AS n, count(*), max(ts) FROM ledger WHERE json_extract(json,'\$.event')='tool_call' AND n LIKE 'roon%' GROUP BY source, n ORDER BY 3 DESC;"
echo "-- any ledger row anywhere carrying \$.offered (all-time, by source+event) --"
Q "SELECT source, json_extract(json,'\$.event'), count(*), max(ts) FROM ledger WHERE json_type(json,'\$.offered') IS NOT NULL GROUP BY 1,2;"
echo "   (blank = no row has ever carried \$.offered)"
echo "-- stt_source census since bound, then all-time (the first unit of real work) --"
Q "SELECT json_extract(json,'\$.stt_source') AS s, count(*) FROM ledger WHERE json_type(json,'\$.stt_source') IS NOT NULL AND ts >= '$B' GROUP BY s;"
echo "   all-time: $(Q "SELECT count(*) FROM ledger WHERE json_type(json,'\$.stt_source') IS NOT NULL;")"
echo "-- open curiosity rows by kind (state keys), the glance population --"
Q "SELECT json_extract(json,'\$.kind') AS k, count(*) FROM state WHERE key LIKE 'curiosity.%' AND json_extract(json,'\$.state')='open' GROUP BY k ORDER BY 2 DESC;"
echo "-- his turns since bound (source IN ('voice','web')) --"
Q "SELECT count(*), max(ts) FROM turns WHERE role='user' AND source IN ('voice','web') AND ts >= '$B';"
