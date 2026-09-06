"""Follow-up: does a CONTINUATION with no tools produce finish_reason tool_calls?

The flip probe (bench/11/addendum/flip/probe-hold.txt) is `first_clause_hold`:
request 1 is aborted at the clause and request 2 is a `continue_final_message`
continuation of the text so far, with NO tools field. Its ledger row says
finish_reason "tool_calls". Probe 2 of 00-wire-shape-probe.txt did not
reproduce that with a fresh (non-continuation) request, so the continuation is
the variable under test here.
"""
import json, time
import httpx

URL = "http://127.0.0.1:8000/v1/chat/completions"


def run(label, body):
    print(f"\n### {label}")
    print("request keys:", sorted(body))
    t0 = time.monotonic()
    text, finish, frags, usage = "", None, [], None
    with httpx.Client(timeout=httpx.Timeout(60.0, connect=3.0)) as c:
        with c.stream("POST", URL, json=body) as r:
            print("HTTP", r.status_code)
            if r.status_code >= 400:
                print(r.read().decode()[:500]); return
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                ch = json.loads(payload)
                for choice in ch.get("choices") or ():
                    d = choice.get("delta") or {}
                    if d.get("content"):
                        text += d["content"]
                    if d.get("tool_calls"):
                        frags.append(d["tool_calls"])
                    if choice.get("finish_reason"):
                        finish = choice["finish_reason"]
                if ch.get("usage"):
                    usage = ch["usage"]
    print(f"{time.monotonic()-t0:.2f}s  finish_reason: {finish}")
    print("content:", repr(text[:400]))
    print("tool_calls fragments:", len(frags))
    for f in frags[:8]:
        print("   ", json.dumps(f))
    print("usage:", json.dumps(usage))


base = dict(model="tier-a", priority=0, max_tokens=120, stream=True,
            stream_options={"include_usage": True},
            chat_template_kwargs={"enable_thinking": False})

USER = ("Say three short sentences about the weather today. "
        "Keep each one under ten words.")
HEAD = "Let me check the latest weather for you.\n\n"

run("4. CONTINUATION, no tools field, the flip probe's exact shape", dict(
    base, continue_final_message=True, add_generation_prompt=False,
    messages=[{"role": "user", "content": USER},
              {"role": "assistant", "content": HEAD}]))

run("5. same continuation, but the head does not deflect", dict(
    base, continue_final_message=True, add_generation_prompt=False,
    messages=[{"role": "user", "content": USER},
              {"role": "assistant", "content": "The sky is clear today.\n\n"}]))
