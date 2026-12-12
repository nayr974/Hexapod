"""BRIEF 925: the live gist reader's arm, on Tier B, the same 120 frames.

  python -I bench/925/live925.py <items925.json> <g640 dir> <out.jsonl>
  (live venv; PYTHONPATH not read under -I, so the path is set below)

The request is `perception.gist.TierBClient`'s body, unchanged: `GIST_SYSTEM` +
`QUESTION` (`describe_messages`) over the very bytes prep925.py made with the
gist's own `downscale_jpeg`, `max_tokens` `GIST_MAX_TOKENS`, thinking off, the
JUDGING sampling row at its defaults (no store: `request_fields(JUDGING)`).
Two fields differ, both for the bench: `priority` 10 (787's bench priority; the
live gist sends 1, a turn 0) and `user` "bench-925", the bench session id (the
gist itself sends none; never 'reachy'). Straight to the engine, not through
the brain. Tier B: 192.168.88.3:8004, model `tier-b`, its key by a
non-executing parse of ONE name (`VLLM_API_KEY`, speech-box.env), never printed.

Mappings as 787 (fixed before any run): interruptible free >= 0.67, occupied
<= 0.33, else partly; people 0/1/2+; activity as said.
"""
import json
import os
import pathlib
import sys
import time
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "perception/src"))

from perception import gist as G  # noqa: E402
from perception import sampling as S  # noqa: E402

URL = "http://192.168.88.3:8004/v1/chat/completions"


def key():
    for line in open(os.path.expanduser("~/.config/hexapod/speech-box.env")).read().splitlines():
        k, _, v = line.strip().partition("=")
        if k == "VLLM_API_KEY":
            return v.strip().strip("'\"")
    return ""


def inter_bin(x):
    if x is None:
        return None
    return "free" if x >= 0.67 else "occupied" if x <= 0.33 else "partly"


def main(items_path, g640, out):
    k = key()
    items = json.load(open(items_path))
    with open(out, "w") as fo:
        for it in items:
            jpg = pathlib.Path(g640, it["clip"] + ".jpg").read_bytes()
            body = {"model": "tier-b", "messages": G.describe_messages(jpg), "priority": 10,
                    "chat_template_kwargs": {"enable_thinking": False},
                    "max_tokens": G.GIST_MAX_TOKENS, **S.request_fields(S.JUDGING),
                    "user": "bench-925"}
            req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
                "Content-Type": "application/json", "Authorization": f"Bearer {k}"})
            row = {"arm": "live", "clip": it["clip"], "kind": it["kind"], "error": None}
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.loads(r.read())
                wall = time.perf_counter() - t0
                text = (data["choices"][0]["message"].get("content") or "").strip()
                a = G.parse_answer(text)
                u = data.get("usage") or {}
                row.update({"people": None if a.people_in_frame is None else
                            ("2+" if a.people_in_frame >= 2 else str(a.people_in_frame)),
                            "doing": a.activity_raw or a.activity,
                            "interruptible": inter_bin(a.interruptible),
                            "inter_raw": a.interruptible, "description": a.text,
                            "ms": round(wall * 1000, 1),
                            "tokens": {"in": u.get("prompt_tokens"), "out": u.get("completion_tokens")},
                            "finish": data["choices"][0].get("finish_reason"),
                            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
            except Exception as e:  # noqa: BLE001
                row["error"] = f"{type(e).__name__}: {str(e)[:250]}"
            fo.write(json.dumps(row) + "\n")
            fo.flush()
    print("sampling", json.dumps(S.request_fields(S.JUDGING)), "max_tokens", G.GIST_MAX_TOKENS)


if __name__ == "__main__":
    main(*sys.argv[1:4])
