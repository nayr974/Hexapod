import json,re
r=json.load(open("bench/720/asst.json"))
seen=set(int(l.split()[0]) for l in open("/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/720/cands.txt") if l[:1].isdigit() and len(l.split())>1)
pat=re.compile(r"\b(you look|you've got|you got|you're (holding|sitting|at|still|on|in|up|wearing|back)|holding|hand|headphones|glasses|desk|chair|screen|controller|leaning|standing|walked|left|came back|in and out|frame|camera|i can see|i see)\b",re.I)
for x in r:
    if x["out"]!="spoken" or x["id"] in seen: continue
    t=re.sub(r"\*\[unheard\].*?\*","",x["text"] or "",flags=re.S); t=re.sub(r"\[(EMOTION|LOOK):\w+\]","",t)
    if pat.search(t): print(f'{x["id"]} {x["ts"][:19]} prev={x["prev_src"]} :: {" ".join(t.split())[:260]}')
