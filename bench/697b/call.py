"""BRIEF 697 B: the two bench routes (uncollected, bench/).

Tier A: gx10-1's live engine at priority 2, by `ssh ryan@192.168.88.1 curl`
to its loopback port (697 A's route; port and served name from the live argv:
18300, qwen3.8-flash-next on 2026-11-30). Tier B: gx10-2's tier-b service
(192.168.88.3:8004, served name `tier-b`) at priority 10 (planning: behind
live work's 0-2), its key read from THIS process's environment (`VLLM_API_KEY`,
the unit's EnvironmentFile), never on a command line, never printed. Every
call is sequential and is refused when gx10-2's MemAvailable is under 24 GiB
(planning's guard; Tier B's watchdog floor is 16).
"""
import json
import os
import subprocess
import urllib.request

TIER_B_URL = "http://192.168.88.3:8004/v1/chat/completions"
TIER_B_PRIORITY = 10
TIER_A_PRIORITY = 2
MEM_FLOOR_GIB = 24.0


class LowMemory(RuntimeError):
    pass


def mem_available_gib() -> float:
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024 / 1024
    return 0.0


def tier_b(messages, *, user, schema=None, schema_name="reply", max_tokens=220, timeout=180):
    free = mem_available_gib()
    if free < MEM_FLOOR_GIB:
        raise LowMemory(f"MemAvailable {free:.1f} GiB under {MEM_FLOOR_GIB}")
    body = {"model": "tier-b", "messages": messages, "priority": TIER_B_PRIORITY,
            "temperature": 0.0, "max_tokens": int(max_tokens), "user": user,
            "chat_template_kwargs": {"enable_thinking": False}}
    if schema is not None:
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": schema_name, "schema": dict(schema), "strict": True}}
    req = urllib.request.Request(TIER_B_URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ["VLLM_API_KEY"]})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())["choices"][0]["message"]["content"] or ""


def tier_a(messages, *, user, port=18300, model="qwen3.8-flash-next", max_tokens=900):
    body = {"model": model, "messages": messages, "priority": TIER_A_PRIORITY,
            "chat_template_kwargs": {"enable_thinking": False}, "max_tokens": max_tokens,
            "temperature": 0.0, "user": user}
    remote = (f"curl -sS -m 240 -H 'Content-Type: application/json' -H 'Expect:' "
              f"--data-binary @- http://127.0.0.1:{int(port)}/v1/chat/completions")
    got = subprocess.run(["ssh", "ryan@192.168.88.1", remote], input=json.dumps(body),
                         capture_output=True, text=True, timeout=300)
    return json.loads(got.stdout)["choices"][0]["message"]["content"] or ""
