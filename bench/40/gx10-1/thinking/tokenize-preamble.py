import json, urllib.request, datetime
URL = "http://127.0.0.1:18300/tokenize"
MODEL = "qwen3.8-flash-next"
def post(body):
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"error": e.code, "body": e.read().decode()[:200]}
def shape(text, thinking, *, with_user, gen, strs=False):
    msgs = [{"role": "system", "content": text}]
    if with_user:
        msgs.append({"role": "user", "content": ""})
    b = {"model": MODEL, "messages": msgs, "add_generation_prompt": gen,
         "add_special_tokens": False,
         "chat_template_kwargs": {"enable_thinking": thinking}}
    if strs:
        b["return_token_strs"] = True
    return post(b)
print("utc", datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"))
short = "You are Reachy, a robot. Answer briefly."
long = short + " " + " ".join(f"word{i}" for i in range(2000))
print("system-only, no user turn:", {k: v for k, v in shape(short, False, with_user=False, gen=False).items() if k in ("count", "error")})
for name, text in (("short", short), ("long-2000w", long)):
    a = shape(text, False, with_user=True, gen=False)["count"]
    b = shape(text, True, with_user=True, gen=False)["count"]
    print(f"{name}: aligner-form false={a} true={b} delta={b-a}")
r = shape(short, True, with_user=True, gen=False, strs=True)
toks = r.get("token_strs")
if toks:
    print("head (thinking=true):", "".join(toks[:60]).replace("\n", "\\n"))
    r0 = shape(short, False, with_user=True, gen=False, strs=True)
    print("head (thinking=false):", "".join(r0["token_strs"][:30]).replace("\n", "\\n"))
else:
    print("no token_strs:", list(r)[:5])
