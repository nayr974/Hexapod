"""The mechanism behind the flip probe's `finish_reason: "tool_calls"`.

Hypothesis: the brain's stable prefix carries RRRobot's `prompts/TOOLS.md` and
`prompts/AGENTS.md` verbatim, which tell the model it HAS tools (WebSearch,
camera, exec, skills) and to emit a short placeholder line before calling one.
Tier A runs with `--enable-auto-tool-choice --tool-call-parser qwen3_coder`
(deploy/tier-a-vllm.service:277-278). If the parser runs on a request that
carried NO `tools` field, the model's invented tool-call markup is stripped
from `content` and the choice finishes `tool_calls` -- 42 decoded tokens and
zero content deltas, which is exactly the flip probe's row.

One request, no `tools` field, a system prompt that only TELLS the model it
has a tool.
"""
import json, time
import httpx

URL = "http://127.0.0.1:8000/v1/chat/completions"
SYSTEM = (
    "You are a robot with tools. You have a tool named `get_weather` that takes "
    "a `place` string and returns the current weather. Before any tool call, "
    "emit one short line of visible text first, e.g. 'Let me check that'. "
    "Always use the tool for weather questions; never guess."
)

body = dict(model="tier-a", priority=0, max_tokens=160, stream=True,
            stream_options={"include_usage": True},
            chat_template_kwargs={"enable_thinking": False},
            messages=[{"role": "system", "content": SYSTEM},
                      {"role": "user", "content": "What is the weather in Toronto right now?"}])

print("request keys:", sorted(body), "-- note: no 'tools', no 'tool_choice'")
t0 = time.monotonic()
text, finish, frags, usage = "", None, [], None
with httpx.Client(timeout=httpx.Timeout(60.0, connect=3.0)) as c:
    with c.stream("POST", URL, json=body) as r:
        print("HTTP", r.status_code)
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
print("content:", repr(text[:500]))
print("tool_calls fragments:", len(frags))
for f in frags[:8]:
    print("   ", json.dumps(f))
print("usage:", json.dumps(usage))
