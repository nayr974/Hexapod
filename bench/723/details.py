import sqlite3,json,re,collections
c=sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
P=re.compile(r"\b(stand|stands|standing|stood|sit|sits|sitting|sat|lean\w*|stretch\w*|glanc\w*|gestur\w*|slouch\w*|posture|yawn\w*|rubb?\w*|touch\w*|face|arm|hand|hands)\b")
src=collections.Counter()
for k,js in c.execute("select key,json from state where key like 'curiosity.%'"):
    try: d=json.loads(js)
    except Exception: continue
    if not isinstance(d,dict): continue
    for x in d.get("details") or ():
        if not isinstance(x,dict): continue
        s=str(x.get("source") or "")
        src[re.sub(r"[0-9].*","#",s)[:30]]+=1
        t=str(x.get("text") or "")
        if P.search(t.lower()): print(k[:40],"|",s[:50],"|",t[:160])
print(src.most_common(25))
