#!/usr/bin/env python3
"""Task 41 Part D.4 read 3: the twelve prompts, marked on CHECKABLE facts.

Hits the engine directly on :18300. This is a BENCH read -- it never touches the
live session and never goes through the brain.

The manifest says full_model_serving: "not run" and complete_expert_calibration:
false, with unobserved_fallback scales on named layer/expert pairs. A model with
bad expert scales stays FLUENT and becomes WRONG. So grammar is not evidence:
each answer is marked right or wrong against `expect`, and the count of wrong
answers is the read.
"""
import json, re, sys, time, urllib.request, datetime, pathlib

BASE = pathlib.Path(__file__).resolve().parent
URL = "http://127.0.0.1:18300/v1/chat/completions"
SPEC = json.loads((BASE / "twelve_prompts.json").read_text())

def ask(prompt, max_tokens=400):
    body = json.dumps({
        "model": "qwen3.8-flash-next", "temperature": 0, "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"], time.time() - t0, d.get("usage", {})

def norm(s):
    return re.sub(r"[^a-z0-9.\-]", "", (s or "").strip().lower())

def mark(item, answer):
    """Return True/False/None. None = needs a human, and says so.

    A SHORT expect (e.g. "W" for tungsten) must never be substring-matched: "w"
    occurs in almost any English sentence, which would make the check incapable
    of failing. Short answers are matched on a whole token instead.
    """
    e, k = item["expect"], item["kind"]
    a = (answer or "").strip()
    if not (k in ("arithmetic", "date", "fact", "reasoning") or item["id"] in (8, 9)):
        return None                      # ids 10 and 12 are judged by a human
    if len(e) <= 3:                      # token match, case-insensitive, no substrings
        toks = re.findall(r"[A-Za-z0-9]+", a)
        return any(t.lower() == e.lower() for t in toks)
    return norm(e) in norm(a)

def main():
    out = {"generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "engine": URL, "results": []}
    right = wrong = human = 0
    for item in SPEC["prompts"]:
        try:
            ans, wall, usage = ask(item["prompt"])
            err = None
        except Exception as ex:                      # a refusal or a crash is a result
            ans, wall, usage, err = None, None, {}, f"{type(ex).__name__}: {ex}"
        verdict = None if err else mark(item, ans)
        if verdict is True: right += 1
        elif verdict is False: wrong += 1
        else: human += 1
        out["results"].append({
            "id": item["id"], "kind": item["kind"], "prompt": item["prompt"],
            "expect": item["expect"], "answer": ans, "wall_s": wall,
            "completion_tokens": usage.get("completion_tokens"),
            "verdict": {True: "RIGHT", False: "WRONG", None: "HUMAN"}[verdict],
            "error": err,
        })
        v = out["results"][-1]["verdict"]
        head = (ans or err or "").replace("\n", " ")[:88]
        print(f"[{item['id']:2}] {v:5} {item['kind']:11} {head}")
    out["tally"] = {"right": right, "wrong": wrong, "needs_human": human}
    (BASE / "twelve_results.json").write_text(json.dumps(out, indent=2))
    print(f"\nRIGHT {right}   WRONG {wrong}   NEEDS HUMAN {human}")
    if wrong:
        print("\nAt least one checkable answer is WRONG. Name the unobserved_fallback")
        print("experts from export-manifest.json beside it in the results file.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
