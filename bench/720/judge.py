import json,re,datetime
K={45074:"mic|microphone|hands",45076:"sing|karaoke|warm|voice",45189:"yawn",45373:"controller|gamepad|record",45391:"controller|gamepad|curs|swear|grip",
45425:"paper|document|book|statement|letter",45473:"coffee|mug|cup",45506:"pistach|nut|screen",45527:"headphone|eat|food|bowl",45541:"finger|lick|honey|sticky",45553:"finger|lick|honey",
45767:"spoon",45787:"lean|behind|head",45795:"headphone|mouse",45877:"silver",45884:"silver",45898:"typ|keyboard",46112:"stand|walk|hop|up",46114:"hop|stand|walk|chair",
46147:"enter|leave|frame",47168:"coffee|cup|mug|empty|sink",47222:"face|tired",47241:"leav|stand|bed|walk",47287:"window|headphone|turn",47360:"window|headphone|turn",
47676:"clinic",47761:"",47792:"tooth|brush|eat",47794:"wipe|mouth|arm",47796:"arm|face",45155:"desk",45335:"desk|coffee",45343:"armchair|chair",45347:"shirtless|glasses",45349:"shirtless|glasses"}
A={x["id"]:x for x in json.load(open("bench/720/asst.json"))}
ctx=json.load(open(__import__("os").environ.get("CTX","bench/720/ctx.json"))); G=json.load(open("bench/720/gists.json")); U=json.load(open("bench/720/users.json"))
def ep(t): return datetime.datetime.fromisoformat(t.replace("Z","+00:00")).timestamp()
for o in ctx:
    i=o["id"]; t=ep(o["ts"]); k=re.compile(K.get(i) or "^$",re.I)
    txt=re.sub(r"\*\[unheard\].*?\*","",A[i]["text"],flags=re.S)
    print("="*100); print(i,o["ts"],"prev",A[i]["prev_src"],"::"," ".join(txt.split())[:300])
    if o["req"]: print("  NOTICED:",o["req"]["noticed"] and o["req"]["noticed"]["text"],"| scene_chars",(o["req"]["room"] or {}).get("scene_chars"),"| bid",o["req"]["bid"])
    for s in o["sev"]:
        if t-ep(s[1])<=180: print("  sev<=3m",s[0],s[1][11:19],s[4],repr(s[2]),"doing",repr(s[3]))
    for s in o["sev"]:
        if t-ep(s[1])>180 and (k.search(s[2] or "") or k.search(s[3] or "")): print("  sev3-10m",s[0],s[1][11:19],s[4],repr(s[2]),"doing",repr(s[3]))
    for g in G:
        dt=t-ep(g[0])
        if 0<=dt<=180 or (180<dt<=600 and k.search(g[1])): print("  gist",g[0][11:19],round(dt),repr(g[1]))
    for th in o["thoughts"]:
        if k.search(th[2] or "") or t-ep(th[1])<=300: print("  thought",th[0],th[1][11:19],repr(th[2]),th[3])
    for u in U:
        dt=t-ep(u[1])
        if 0<=dt<=900 : print("  his",u[0],u[1][11:19],u[2],repr((u[3] or "")[:150]))
    print("  room",[r[1][11:19]+" "+r[2] for r in o["room"]][-6:])
