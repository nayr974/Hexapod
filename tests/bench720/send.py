"""BRIEF 720's bench: each population's replies, both arms, five samples each, Tier A.

REBUILT PROMPTS, said plainly: the system message is the persona files in
`bootstrap.ORDER` that exist in `prompts/` (AGENTS, SOUL, TOOLS, IDENTITY, USER; the
pre-720 arm's AGENTS.md is a1f1e9665's, 720's is this tree's), each under its `## NAME.md`
header -- NOT the live sealed prefix (no memory sections, no On-my-mind, no history fold);
the conversation is the eight rows before the reply as messages (his voice/web turns and
the robot's lines); the last user message is the arm's rendered room block and noticed
line (`prompts.py`) above his words. No tools are offered. Tier A on gx10-1 by
`ssh ryan@192.168.88.1 curl` to the engine's loopback port (from `docker inspect`),
priority 2, thinking off as the live voice turn has it, max_tokens 512, one call at a
time. Each call is tagged `bench-720-<population>-<turn>-<arm>-s<k>`; nothing goes to a
brain session, `reachy` least of all. A harness, not a test.

Usage: send.py DUMP.json OLD.json NEW.json POPULATIONS.json OUT.jsonl OLD_AGENTS.md
"""
import json
import pathlib
import subprocess
import sys
import time

PORT, MODEL, PRIORITY, SAMPLES = 18300, "qwen3.8-flash-next", 2, 5
ORDER = ("AGENTS", "SOUL", "TOOLS", "IDENTITY", "USER")


def system(agents: str) -> str:
    parts = []
    for name in ORDER:
        text = agents if name == "AGENTS" else pathlib.Path(f"prompts/{name}.md").read_text()
        parts.append(f"## {name}.md\n\n{text.strip()}")
    return "\n\n".join(parts)


def messages(item, arm, sysmsg):
    msgs = [{"role": "system", "content": sysmsg}]
    hist = item["history"]
    #: the last of his turns is the one the reply answered
    last_his = max((i for i, h in enumerate(hist) if h["role"] == "user"
                    and h.get("source") in ("voice", "web")), default=None)
    for i, h in enumerate(hist):
        if h["role"] == "assistant":
            role, text = "assistant", h["text"] or ""
        elif h.get("source") in ("voice", "web"):
            role, text = "user", h["text"] or ""
        else:
            continue
        if i == last_his:
            tail = "\n\n".join(t for t in (arm["room"], arm["noticed"]) if t)
            text = f"{tail}\n\nRyan: {text}"
        if msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n" + text
        else:
            msgs.append({"role": role, "content": text})
    if last_his is None:
        tail = "\n\n".join(t for t in (arm["room"], arm["noticed"]) if t)
        msgs.append({"role": "user", "content": tail})
    if msgs[-1]["role"] != "user":
        msgs = msgs[:-1] if len(msgs) > 2 else msgs
    return msgs


def call(body):
    t0 = time.time()
    p = subprocess.run(["ssh", "ryan@192.168.88.1",
                        f"curl -sS -m 240 -H 'Content-Type: application/json' --data-binary @- "
                        f"http://127.0.0.1:{PORT}/v1/chat/completions"],
                       input=json.dumps(body).encode(), capture_output=True, timeout=300)
    out = json.loads(p.stdout or b"{}")
    text = ((out.get("choices") or [{}])[0].get("message") or {}).get("content")
    return text, int((time.time() - t0) * 1000), out.get("usage")


def main():
    dump, old, new, pops = (json.load(open(a)) for a in sys.argv[1:5])
    items = {str(i["turn"]): i for i in dump["items"]}
    systems = {"old": system(pathlib.Path(sys.argv[6]).read_text()),
               "new": system(pathlib.Path("prompts/AGENTS.md").read_text())}
    with open(sys.argv[5], "a") as fh:
        for pop in ("instance", "gesture", "lasting"):
            for rec in pops[pop]:
                k = str(rec["turn"])
                for s in range(SAMPLES):
                    for arm, rendered in (("old", old[k]), ("new", new[k])):
                        msgs = messages(items[k], rendered, systems[arm])
                        body = {"model": MODEL, "messages": msgs, "max_tokens": 512,
                                "priority": PRIORITY,
                                "chat_template_kwargs": {"enable_thinking": False}}
                        text, ms, usage = call(body)
                        fh.write(json.dumps({
                            "session": f"bench-720-{pop}-{k}-{arm}-s{s}", "population": pop,
                            "turn": rec["turn"], "arm": arm, "sample": s, "reply": text,
                            "ms": ms, "usage": usage,
                            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
                        fh.flush()


if __name__ == "__main__":
    main()
