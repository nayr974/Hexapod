import json,re
r=json.load(open("bench/720/asst.json"))
pat=re.compile(r"\b(back from|you were|you've been|you('re| are) (now )?\w+ing|saw you|see you('re| are)?|watching you|looks like you|you just|caught you|noticed you|your (bowl|food|meal|lunch|dinner|breakfast|coffee|tea|drink|cup|phone|teeth|hands?|arm|mouth|face)|eating|drinking|brushing|typing|scratch|stretch|yawn|rub|wip|sip|chew|bite|spoon|snack|working on|reading|on the phone|on a call|in the kitchen|cooking|wash|shower|dress|nap|sleep)", re.I)
n=0
for x in r:
    t=re.sub(r"\*\[unheard\].*?\*","",x["text"] or "",flags=re.S)
    t=re.sub(r"\[EMOTION:\w+\]","",t)
    if x["out"]!="spoken": continue
    if pat.search(t):
        n+=1
        print(f'{x["id"]} {x["ts"][:19]} prev={x["prev_src"]} :: {" ".join(t.split())[:300]}')
print(n)
