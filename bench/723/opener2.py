import sqlite3
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
for r in c.execute("select id,ts,speech_outcome,substr(text,1,80) from turns where session_id='reachy' and role='assistant' and id>40000 and (text like 'On another subject%' or text like 'SAY: On another subject%' or text like 'Changing the subject%' or text like '%On another subject%')"):
    print(r)
