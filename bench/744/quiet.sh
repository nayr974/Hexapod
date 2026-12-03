#!/bin/bash
# exits 0 when his last voice turn (live session) is >= 10 min old; prints its age
ssh ryan@192.168.88.1 'python3 -c "
import sqlite3,datetime as D,sys
c=sqlite3.connect(\"file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro\",uri=True)
ts=c.execute(\"select ts from turns where source=\x27voice\x27 and session_id=\x27reachy\x27 order by id desc limit 1\").fetchone()[0]
age=(D.datetime.now(D.timezone.utc)-D.datetime.fromisoformat(ts.replace(\"Z\",\"+00:00\"))).total_seconds()
print(ts, int(age)); sys.exit(0 if age>=600 else 1)
"'
