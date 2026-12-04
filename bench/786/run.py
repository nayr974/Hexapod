"""Brief 786 step 0: the 12 thread_note requests of bench/783/frozen_requests.json,
sent twice to the LIVE Tier B with the family's own sampling (brain/turn/sampling.py
TABLE[JUDGING], what thread_note.py:869 sends), priority 10, under tools/benchguard.py.
usage: python -I run.py <base_url>          -> run-1.json, run-2.json, agreement.json
       python -I run.py <base_url> --after  -> run-3.json, run-4.json, agreement-after.json:
       the same requests with the system message replaced by this tree's thread_note.SYSTEM
       (brief 786's new wording); the user message, schema, max_tokens and sampling unchanged."""
import json, pathlib, sys, time, urllib.request
D = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent.parent / "tools"))
import benchguard  # noqa: E402
LOCK = pathlib.Path("/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/783-arms.lock")
ENV = pathlib.Path("/home/ryan/.config/hexapod/speech-box.env")
BASE = sys.argv[1].rstrip("/")
def env_value(name):
    for line in ENV.read_text().splitlines():
        s = line.strip().removeprefix("export ")
        if s.startswith(name + "="):
            return s.split("=", 1)[1].strip().strip("'\"")
    return ""
KEY = env_value("VLLM_API_KEY")
reqs = [r for r in json.loads((D / "frozen_requests.json").read_text()) if r["family"] == "thread_note"]
assert len(reqs) == 12
AFTER = "--after" in sys.argv[2:]
NAMES = ("run-3.json", "run-4.json", "agreement-after.json") if AFTER else ("run-1.json", "run-2.json", "agreement.json")
if AFTER:
    for sub in ("brain/src", "mind/src"):
        sys.path.insert(0, str(D.parent.parent / sub))
    from brain.social import thread_note  # noqa: E402
    for r in reqs:
        assert r["messages"][0]["role"] == "system"
        r["messages"][0]["content"] = thread_note.SYSTEM
if LOCK.exists():
    raise SystemExit("REFUSED: lock held")
G = benchguard.start()
LOCK.write_text("786 thread_note x2\n")
try:
    runs = []
    for n in (1, 2):
        out = []
        for r in reqs:
            body = {"model": "tier-b", "messages": r["messages"], "priority": 10,
                    "chat_template_kwargs": {"enable_thinking": False}, "max_tokens": r["max_tokens"],
                    "response_format": {"type": "json_schema", "json_schema": {"name": "thread_note", "schema": r["schema"], "strict": True}},
                    **r["sampling"]}
            q = urllib.request.Request(BASE + "/v1/chat/completions", data=json.dumps(body).encode(),
                                       headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY}, method="POST")
            t = time.monotonic()
            with G.urlopen(q, timeout=120) as resp:
                j = json.loads(resp.read())
            ans = json.loads(j["choices"][0]["message"]["content"])
            out.append({"id": r["id"], "sampling": r["sampling"], "total_s": round(time.monotonic() - t, 3), "answer": ans})
        G.check()
        (D / NAMES[n - 1]).write_text(json.dumps(out, ensure_ascii=False, indent=1))
        runs.append(out)
    F = ("to_me", "role", "move")
    agree = {f: sum(a["answer"].get(f) == b["answer"].get(f) for a, b in zip(*runs)) for f in F}
    agree["all_three"] = sum(all(a["answer"].get(f) == b["answer"].get(f) for f in F) for a, b in zip(*runs))
    dis = [{"id": a["id"], "run1": {f: a["answer"].get(f) for f in F}, "run2": {f: b["answer"].get(f) for f in F}}
           for a, b in zip(*runs) if any(a["answer"].get(f) != b["answer"].get(f) for f in F)]
    (D / NAMES[2]).write_text(json.dumps({"agree_of_12": agree, "disagreements": dis}, indent=1))
    print(json.dumps(agree)); [print(json.dumps(d)) for d in dis]
finally:
    LOCK.unlink(missing_ok=True)
    G.close()
