import json,datetime
from brain.context import blocks as B
rows=json.load(open("bench/720/sevrows.json"))
now=datetime.datetime(2026,12,1,1,58,15,200000,tzinfo=datetime.timezone.utc).timestamp()
for r in rows[:8]: print(r["id"],r["json"]["ts"],r["json"]["text"],r["json"]["salience"],r["json"]["emitted"])
ev=B.happening(rows,now=now)
print("\n".join(B.happening_lines(ev,now=now)))
# doing line candidate
d=rows[0]["json"]
print(B._doing_line({"doing":{"text":d["doing"],"ts":d["ts"]}},now=now))
scene="Scene (vlm, 48 s ago): One shirtless man is sitting in a room that is illuminated by strong green light."
known=[B.ROOM_HEADER,scene,B._doing_line({"doing":{"text":d["doing"],"ts":d["ts"]}},now=now)]+B.happening_lines(ev,now=now)
n=sum(len(x)+1 for x in known)
print("known chars incl newlines",n,"residual for Seen-line + roster",660-n)
