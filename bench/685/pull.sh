#!/bin/sh
# Brief 685: the read-only pulls from gx10-1 into gx10-2 scratch ($1), as run.
# Every gx10-1 command is ssh ...; the store is opened mode=ro under timeout 120.
set -eu
S=$1; mkdir -p "$S/meta" "$S/clips" "$S/heads"
scp -q 'ryan@192.168.88.1:/home/ryan/voice-clips/*.wav' "$S/clips/"
scp -q 'ryan@192.168.88.1:/home/ryan/.local/state/hexapod/clause-heads/*' "$S/heads/"
ssh ryan@192.168.88.1 'timeout 120 python3 -I -c "
import sqlite3,json,os
names=set(os.listdir(\"/home/ryan/voice-clips\"))
c=sqlite3.connect(\"file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro\",uri=True)
out=[]
for id_,ts,j in c.execute(\"select id,ts,json from ledger where source=\x27gateway\x27 and json_extract(json,\x27\$.event\x27)=\x27turn_marks\x27 and json_extract(json,\x27\$.clip_path\x27) is not null\"):
    r=json.loads(j); b=os.path.basename(r[\"clip_path\"])
    if b not in names: continue
    keep={k:r.get(k) for k in (\"run_id\",\"reason\",\"anchor\",\"speech_end_key\",\"anchor_ts\",\"transcript_chars\",\"stt_source\",\"streaming_chars\",\"second_pass_chars\",\"second_pass_status\",\"second_pass_model\",\"second_pass_clip_s\",\"second_pass_lead_s\",\"second_pass_reason\",\"second_pass_vad_peak\",\"second_pass_bound\",\"turn_started_utc\",\"driven\",\"drive\",\"session_id\")}
    keep[\"clip\"]=b; keep[\"ledger_id\"]=id_; keep[\"ledger_ts\"]=ts
    out.append(keep)
print(json.dumps(out))
"' > "$S/meta/rows.json"
ssh ryan@192.168.88.1 'timeout 120 python3 -I -c "
import sqlite3,json
c=sqlite3.connect(\"file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro\",uri=True)
print(json.dumps(c.execute(\"select id,ts,role,text,source,session_id,run_id,speech_outcome,spoken_ms from turns where ts>=\x272026-11-26T22:00\x27 order by id\").fetchall()))
"' > "$S/meta/turns.json"
python3 -I "$(dirname "$0")/join.py" "$S/meta/rows.json" "$S/meta/turns.json" "$S/meta/joined.json"
