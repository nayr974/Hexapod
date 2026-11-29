import sqlite3, json, sys
c = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
ids = ["rb24d132e912b","rdfdefd45c70c","r054caa3d869c","re9eeac9f953e","r57e481e19fd2","rd5a2c3e47ab9","rb75cf7c4dd7b","r4a7d0dde6aec","r6d99f4dbb3a6","reb3b2febcba9","r51803e3e0486","r218572883653"]
out={}
for i in ids:
    out[i]=[(ts,state,ttft,total) for ts,state,ttft,total in c.execute("select ts,state,ttft_ms,total_ms from runs where run_id=? order by id", (i,))]
json.dump(out, sys.stdout)
