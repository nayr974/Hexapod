import gzip,json,os,re
d=os.path.expanduser("~/.local/state/hexapod/log/")
out=[]
for f in ["perception.log.3.gz","perception.log.2.gz","perception.log.1","perception.log"]:
    op=gzip.open if f.endswith(".gz") else open
    with op(d+f,"rt",errors="replace") as h:
        for line in h:
            if "perception.gist: {" not in line: continue
            try: j=json.loads(line[line.index("{"):])
            except Exception: continue
            if j.get("text"): out.append([j.get("ts"),j["text"]])
print(json.dumps(out))
