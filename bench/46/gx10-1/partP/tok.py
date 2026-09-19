import json, sys, urllib.request
def tok(text):
    body = json.dumps({"model":"qwen3.8-flash-next","prompt":text,"add_special_tokens":False}).encode()
    r = urllib.request.Request("http://127.0.0.1:18300/tokenize", body, {"Content-Type":"application/json"})
    with urllib.request.urlopen(r, timeout=20) as resp:
        return json.load(resp)["count"]
d = json.load(open(sys.argv[1]))
out={}
for k in ("now","room","self","user_warm"):
    out[k]=tok(d[k])
sep = tok("\n\n")
out["_sep"]=sep
tail = "\n\n".join(d[k].strip() for k in ("now","room","self","user_warm"))
out["_tail_total"]=tok(tail)
print(json.dumps(out,indent=1))
