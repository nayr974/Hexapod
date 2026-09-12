"""Route 2 probe 1: does `enable_thinking: false` actually turn thinking off
on this vLLM, and what does a schema-constrained extraction then cost?

Literal request body printed, literal response printed. No brain imports.
"""
import json, sys, time
import httpx

URL = "http://127.0.0.1:18300"
MODEL = "qwen3.8-flash-next"

SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": ["string", "null"]},
        "refused": {"type": "boolean"},
    },
    "required": ["name", "refused"],
    "additionalProperties": False,
}

SYSTEM = (
    "Extract the speaker's own name from one line of speech. "
    "`name` is the name they give for THEMSELVES, as they said it, or null. "
    "Null when the line names somebody else, names nobody, or is not an "
    "answer to 'what is your name'. `refused` is true only when they decline "
    "to give it. Nothing else."
)

def body(text, thinking, max_tokens):
    return {
        "model": MODEL,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": text}],
        "priority": 0,
        "chat_template_kwargs": {"enable_thinking": thinking},
        "max_tokens": max_tokens,
        "temperature": 0.7,
        "response_format": {"type": "json_schema", "json_schema":
                            {"name": "spoken_name", "schema": SCHEMA, "strict": True}},
    }

def call(text, thinking, max_tokens):
    b = body(text, thinking, max_tokens)
    t0 = time.perf_counter()
    r = httpx.post(f"{URL}/v1/chat/completions", json=b, timeout=120.0)
    ms = (time.perf_counter() - t0) * 1000.0
    return b, r, ms

if __name__ == "__main__":
    text = sys.argv[1] if len(sys.argv) > 1 else "Ryan."
    thinking = sys.argv[2] == "on" if len(sys.argv) > 2 else False
    mt = int(sys.argv[3]) if len(sys.argv) > 3 else 512
    b, r, ms = call(text, thinking, mt)
    print("--- REQUEST BODY ---")
    print(json.dumps(b, indent=2))
    print("--- STATUS", r.status_code, f"{ms:.0f} ms ---")
    print(json.dumps(r.json(), indent=2)[:4000])
