"""BRIEF 718's bench, the cold prefill of the sealed identity head, old and new.

A harness, not a test. The system message is the five bootstrap files as the
loader heads them (`## NAME.md`, `bootstrap.ORDER`, the ones in `prompts/`),
AGENTS.md and TOOLS.md from `--old-ref` on `old` and from this tree on `new`,
opened by a fresh random line so no block of it is in the engine's cache (a
COLD prefill by construction), then one user message, `max_tokens` 1,
thinking off, priority 2, no tools. Arms alternate, `--trials` each, one call
at a time, by `ssh ryan@192.168.88.1 curl` to the engine's loopback port (the
dump's `tier_a`, read from the live argv). Prints each call's prompt and
cached tokens and its wall time, then the medians.

Usage: prefill.py DUMP.json OUT.jsonl [--trials 6] [--old-ref REF]
"""
import argparse
import json
import pathlib
import statistics
import subprocess
import time
import uuid

REPO = pathlib.Path(__file__).resolve().parents[2]
ORDER = ("AGENTS", "SOUL", "TOOLS", "IDENTITY", "USER")


def head(arm: str, old_ref: str) -> str:
    parts = []
    for name in ORDER:
        if arm == "old" and name in ("AGENTS", "TOOLS"):
            text = subprocess.run(["git", "-C", str(REPO), "show", f"{old_ref}:prompts/{name}.md"],
                                  capture_output=True, text=True, check=True).stdout
        else:
            text = (REPO / "prompts" / f"{name}.md").read_text("utf-8")
        parts.append(f"## {name}.md\n\n{text.strip()}")
    return "\n\n".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("out")
    ap.add_argument("--trials", type=int, default=6)
    ap.add_argument("--old-ref", default="origin/main")
    a = ap.parse_args()
    tier = json.load(open(a.dump))["tier_a"]
    port, model = tier["--port"], tier["--served-model-name"]
    heads = {arm: head(arm, a.old_ref) for arm in ("old", "new")}
    got = {"old": [], "new": []}
    with open(a.out, "a") as fh:
        for k in range(a.trials):
            for arm in ("old", "new") if k % 2 == 0 else ("new", "old"):
                nonce = f"(bench-718 prefill {uuid.uuid4().hex})"
                body = {"model": model, "max_tokens": 1, "priority": 2,
                        "chat_template_kwargs": {"enable_thinking": False},
                        "messages": [{"role": "system", "content": f"{nonce}\n\n{heads[arm]}"},
                                     {"role": "user", "content": "Ryan: hi"}]}
                t0 = time.monotonic()
                p = subprocess.run(
                    ["ssh", "ryan@192.168.88.1",
                     f"curl -sS -m 240 -H 'Content-Type: application/json' --data-binary @- "
                     f"http://127.0.0.1:{port}/v1/chat/completions"],
                    input=json.dumps(body).encode(), capture_output=True, timeout=300)
                ms = (time.monotonic() - t0) * 1000.0
                usage = (json.loads(p.stdout or b"{}") or {}).get("usage") or {}
                cached = ((usage.get("prompt_tokens_details") or {}).get("cached_tokens"))
                rec = {"arm": arm, "trial": k, "ms": round(ms, 1),
                       "prompt_tokens": usage.get("prompt_tokens"), "cached": cached,
                       "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                fh.write(json.dumps(rec) + "\n")
                print(rec, "[cold, head only]")
                got[arm].append(rec)
    for arm, rs in got.items():
        print(f"{arm}: prompt tokens {rs[0]['prompt_tokens']}, wall ms median "
              f"{statistics.median(r['ms'] for r in rs):.0f} (n={len(rs)}) [cold, head only]")


if __name__ == "__main__":
    main()
