import json, urllib.request
URL="http://127.0.0.1:18300/tokenize"
def post(p):
    r=urllib.request.Request(URL, json.dumps(p).encode(), {"Content-Type":"application/json"})
    with urllib.request.urlopen(r, timeout=25) as resp: return json.load(resp)
def chat(msgs, gen=True, tools=None, strs=False):
    p={"model":"qwen3.8-flash-next","messages":msgs,"add_generation_prompt":gen,
       "add_special_tokens":False,"chat_template_kwargs":{"enable_thinking":False}}
    if tools: p["tools"]=tools
    if strs: p["return_token_strs"]=True
    return post(p)
def raw(t): return post({"model":"qwen3.8-flash-next","prompt":t,"add_special_tokens":False})["count"]
S="SYSTEMBODY"; U="USERBODY"
base=chat([{"role":"system","content":S},{"role":"user","content":U}])
print("raw S",raw(S),"raw U",raw(U))
print("sys+user+gen:",base["count"])
print("=> total template overhead:", base["count"]-raw(S)-raw(U))
e=chat([{"role":"system","content":S},{"role":"user","content":""}])
print("sys + EMPTY user + gen:", e["count"], "=> overhead over raw S:", e["count"]-raw(S))
d=json.load(open('/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/r3.json'))
tail="\n\n".join(d[k].strip() for k in ("now","room","self","user_warm"))
full=chat([{"role":"system","content":S},{"role":"user","content":tail}])
print("tail raw:",raw(tail)," sys+tail+gen:",full["count"])
s=chat([{"role":"system","content":S},{"role":"user","content":U}],strs=True)
print("".join(s.get("token_strs") or []).replace("\n","\\n"))
