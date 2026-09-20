#!/usr/bin/env python3
"""Task 53 C.3: one clip through Tier B twice -- as pixels, and as embeddings.

The question is not whether the embeds path runs; C.1 settled that. It is
whether the SAME clip, with the same prompt and the same decoding, produces the
same prompt accounting and a comparable answer when the vision tower runs inside
the engine versus when it runs in our own process and only the tensor is sent.
If those diverge, V's whole premise -- that the sender can do the tower work --
divides the two boxes' notion of what the model saw.

Both paths see the same frames on purpose: the clip has 8 frames in total, so
vLLM's own loader returns all 8 whatever num_frames it is given, and the tower
program uses that same loader. The comparison is therefore about the tower, not
about frame sampling.

The third request is the timestamps trap, on the real clip rather than a
synthetic one: the tower's own tensor, correct in every other respect, with one
timestamp removed. It must come back 400 from the API server. It must not reach
the engine, because that is the path that killed it at 09:45:57Z.

TIERB_KEY is read from the environment and never printed or written.
"""

import argparse
import base64
import json
import os
import sys
import time

import requests

PROMPT = "Describe what happens in this video in one sentence."


def usage_of(j):
    u = j.get("usage") or {}
    d = u.get("prompt_tokens_details") or {}
    return {
        "prompt_tokens": u.get("prompt_tokens"),
        "completion_tokens": u.get("completion_tokens"),
        "multimodal_tokens": d.get("multimodal_tokens"),
    }


def text_of(j):
    m = j["choices"][0]["message"]
    return m.get("content") or m.get("reasoning") or m.get("reasoning_content")


def post(base, key, body, timeout=600):
    t0 = time.monotonic()
    r = requests.post(
        f"{base}/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json=body,
        timeout=timeout,
    )
    return r, time.monotonic() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--tier-b", default="http://192.168.200.2:8004")
    ap.add_argument("--tower", default="http://127.0.0.1:8010")
    ap.add_argument("--model", default="tier-b")
    ap.add_argument("--num-frames", type=int, default=8)
    ap.add_argument("--max-tokens", type=int, default=96)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    key = os.environ.get("TIERB_KEY")
    if not key:
        sys.exit("TIERB_KEY is not set")

    records = []

    # ---- way A: pixels. The engine decodes and runs its own tower. ----
    with open(args.clip, "rb") as fh:
        clip_b64 = base64.b64encode(fh.read()).decode()
    body_a = {
        "model": args.model,
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "seed": 0,
        "messages": [{"role": "user", "content": [
            {"type": "video_url",
             "video_url": {"url": f"data:video/mp4;base64,{clip_b64}"}},
            {"type": "text", "text": PROMPT},
        ]}],
    }
    r, dt = post(args.tier_b, key, body_a)
    ja = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    records.append({
        "way": "A-pixels", "status": r.status_code, "seconds": round(dt, 3),
        "usage": usage_of(ja) if r.ok else None,
        "text": text_of(ja) if r.ok else r.text[:800],
        "request_bytes": len(json.dumps(body_a)),
    })
    print(f"  A-pixels   {r.status_code} {dt:6.2f}s  {records[-1]['usage']}")

    # ---- way B: embeddings, from our own tower. ----
    t0 = time.monotonic()
    enc = requests.post(f"{args.tower}/encode",
                        json={"path": args.clip, "num_frames": args.num_frames},
                        timeout=600)
    enc.raise_for_status()
    e = enc.json()
    encode_seconds = time.monotonic() - t0

    part = {"type": "video_embeds", "video_embeds": {
        "video_embeds": e["video_embeds"],
        "video_grid_thw": e["video_grid_thw"],
        "timestamps": base64_of_timestamps(e["timestamps"]),
    }}
    body_b = {
        "model": args.model,
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "seed": 0,
        "messages": [{"role": "user", "content": [part, {"type": "text", "text": PROMPT}]}],
    }
    r, dt = post(args.tier_b, key, body_b)
    jb = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    records.append({
        "way": "B-embeds", "status": r.status_code, "seconds": round(dt, 3),
        "encode_seconds": round(encode_seconds, 3),
        "tower_meta": e["meta"], "timestamps": e["timestamps"],
        "usage": usage_of(jb) if r.ok else None,
        "text": text_of(jb) if r.ok else r.text[:800],
        "request_bytes": len(json.dumps(body_b)),
    })
    print(f"  B-embeds   {r.status_code} {dt:6.2f}s  {records[-1]['usage']}")

    # ---- the trap: the same tensor, one timestamp short. ----
    bad = dict(part["video_embeds"])
    bad["timestamps"] = base64_of_timestamps(e["timestamps"][:-1])
    body_c = dict(body_b)
    body_c["messages"] = [{"role": "user", "content": [
        {"type": "video_embeds", "video_embeds": bad},
        {"type": "text", "text": PROMPT}]}]
    r, dt = post(args.tier_b, key, body_c)
    msg = None
    try:
        msg = (r.json().get("error") or {}).get("message")
    except Exception:  # noqa: BLE001
        pass
    records.append({
        "way": "C-timestamps-trap", "status": r.status_code,
        "seconds": round(dt, 3), "text": None,
        "error": (msg or r.text)[:400],
    })
    print(f"  trap       {r.status_code} {dt:6.2f}s  {(msg or r.text)[:110]}")

    with open(args.out, "w") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")


def base64_of_timestamps(ts):
    import io

    import torch
    buf = io.BytesIO()
    torch.save(torch.tensor(ts, dtype=torch.float32), buf)
    return base64.b64encode(buf.getvalue()).decode()


if __name__ == "__main__":
    main()
