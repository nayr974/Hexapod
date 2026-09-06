"""Task 12 Part B wire-shape probe: three small streaming requests to Tier A.

1. tools + tool_choice=auto, a question that wants the tool  -> tool_call deltas
2. no tools at all, the flip probe's own prompt              -> does finish_reason
                                                                say tool_calls?
3. tools + tool_choice=auto, a question that wants no tool   -> plain text
"""
import json, sys, time
import httpx

URL = "http://127.0.0.1:8000/v1/chat/completions"
TOOLS = [{
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Current weather for a place. Returns a short sentence.",
        "parameters": {
            "type": "object",
            "properties": {"place": {"type": "string", "description": "City name"}},
            "required": ["place"],
            "additionalProperties": False,
        },
    },
}]


def run(label, body):
    print(f"\n### {label}")
    print("request keys:", sorted(body))
    if "tools" in body:
        print("tool_choice:", body.get("tool_choice"))
    t0 = time.monotonic()
    chunks = []
    with httpx.Client(timeout=httpx.Timeout(60.0, connect=3.0)) as c:
        with c.stream("POST", URL, json=body) as r:
            print("HTTP", r.status_code)
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                chunks.append(json.loads(payload))
    print(f"{len(chunks)} chunks in {time.monotonic()-t0:.2f}s")
    text = ""
    finish = None
    tool_chunks = []
    for ch in chunks:
        for choice in ch.get("choices") or ():
            d = choice.get("delta") or {}
            if d.get("content"):
                text += d["content"]
            if d.get("tool_calls"):
                tool_chunks.append(d["tool_calls"])
            if choice.get("finish_reason"):
                finish = choice["finish_reason"]
        if ch.get("usage"):
            usage = ch["usage"]
    print("finish_reason:", finish)
    print("content:", repr(text[:300]))
    print("tool_calls fragments:", len(tool_chunks))
    for frag in tool_chunks[:6]:
        print("   ", json.dumps(frag))
    if len(tool_chunks) > 6:
        print("    ... and", len(tool_chunks) - 6, "more")
        print("    last:", json.dumps(tool_chunks[-1]))
    print("usage:", json.dumps(usage))


base = dict(model="tier-a", priority=0, max_tokens=120, stream=True,
            stream_options={"include_usage": True},
            chat_template_kwargs={"enable_thinking": False})

run("1. tools offered, tool_choice=auto, weather question", dict(
    base, tools=TOOLS, tool_choice="auto",
    messages=[{"role": "user", "content": "What is the weather in Toronto right now?"}]))

run("2. NO tools field at all, the flip probe's prompt", dict(
    base,
    messages=[{"role": "user", "content":
               "Say three short sentences about the weather today. "
               "Keep each one under ten words."}]))

run("3. tools offered, tool_choice=auto, no tool needed", dict(
    base, tools=TOOLS, tool_choice="auto",
    messages=[{"role": "user", "content": "Say hello in five words."}]))
