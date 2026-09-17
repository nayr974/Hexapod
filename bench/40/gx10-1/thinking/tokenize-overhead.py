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
        return {"error": e.code, "detail": e.read().decode()[:120]}
probe = "The quick brown fox jumps over the lazy dog."
print("utc", datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"))
plain = post({"model": MODEL, "prompt": probe, "add_special_tokens": False})
print("plain prompt form:", plain.get("count", plain))
def chat(text, thinking):
    return post({"model": MODEL,
                 "messages": [{"role": "system", "content": text},
                              {"role": "user", "content": ""}],
                 "add_generation_prompt": False, "add_special_tokens": False,
                 "chat_template_kwargs": {"enable_thinking": thinking}})["count"]
for thinking in (False, True):
    overhead = chat(probe, thinking) - plain["count"]
    text = "one two three four five six seven eight nine ten"
    print(f"thinking={thinking}: chat(probe)={chat(probe, thinking)} "
          f"overhead={overhead} counter(text)={chat(text, thinking) - overhead}")
