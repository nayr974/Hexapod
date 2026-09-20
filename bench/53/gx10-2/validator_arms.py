#!/usr/bin/env python3
"""Exercise every condition of the task 53 C.1 video_embeds grammar, once each.

Each arm sends one chat completion carrying a `video_embeds` content part that
breaks exactly one condition, and records the HTTP status and the server's
message. The point is not that the requests fail -- it is that they fail at the
API server with a 400 naming the reason, rather than reaching EngineCore, where
a bad shape raises inside utils/tensor_schema.py and takes the engine down with
it. That happened once, on 2026-09-20T09:45:57Z, for 137 s.

The PASS arm is kept beside the failures deliberately: a validator that rejects
everything is indistinguishable from a validator that works, and only the pass
shows that the rewritten shaping path (_get_video_embeds_data) hands the engine
a rank-2 tensor rather than the rank-3 one _merge_embeds used to guess.

The key is read from TIERB_KEY and never printed, logged, or written to the
output file.
"""

import argparse
import base64
import io
import json
import os
import sys
import time

import torch
import requests

HIDDEN = 2560        # Qwen3.5-4B text hidden size, config.json
MERGE = 2            # vision_config.spatial_merge_size
GRID = (2, 4, 4)     # (T, H, W): prod 32, // merge**2 = 8 rows, 2 timestamps


def b64(t):
    buf = io.BytesIO()
    torch.save(t, buf)
    return base64.b64encode(buf.getvalue()).decode()


def part(embeds=None, grid=GRID, timestamps=None, drop=(), bare=False,
         hidden=HIDDEN, dtype=torch.bfloat16, ndim3=False, rows=None):
    t, h, w = grid
    n = rows if rows is not None else (t * h * w) // (MERGE * MERGE)
    e = torch.zeros((1, n, hidden) if ndim3 else (n, hidden), dtype=dtype)
    if embeds is not None:
        e = embeds
    if bare:
        return {"type": "video_embeds", "video_embeds": b64(e)}
    ts = timestamps if timestamps is not None else [float(i) for i in range(t)]
    d = {
        "video_embeds": b64(e),
        "video_grid_thw": b64(torch.tensor([[t, h, w]], dtype=torch.long)),
        "timestamps": b64(torch.tensor(ts, dtype=torch.float32)),
    }
    for k in drop:
        d.pop(k, None)
    return {"type": "video_embeds", "video_embeds": d}


ARMS = [
    ("pass",              "a well formed part: 8x2560 bf16, grid (2,4,4), 2 timestamps",
                          part()),
    ("ndim",              "rank 3 (1, 8, 2560) -- the shape that killed the engine",
                          part(ndim3=True)),
    ("hidden_size",       "hidden 1024 instead of 2560",
                          part(hidden=1024)),
    ("rows_vs_grid",      "999 rows against a grid implying 8",
                          part(rows=999)),
    ("dtype",             "float32, which numpy accepts and the wire pays 2x for",
                          part(dtype=torch.float32)),
    ("timestamps_missing","no timestamps key",
                          part(drop=("timestamps",))),
    ("timestamps_length", "3 timestamps against grid T = 2",
                          part(timestamps=[0.0, 1.0, 2.0])),
    ("grid_missing",      "no video_grid_thw key",
                          part(drop=("video_grid_thw",))),
    ("bare_string",       "the bare base64 string form, which the grammar no longer admits at all",
                          part(bare=True)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://192.168.200.2:8004")
    ap.add_argument("--model", default="tier-b")
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default=None)
    args = ap.parse_args()

    key = os.environ.get("TIERB_KEY")
    if not key:
        sys.exit("TIERB_KEY is not set; refusing to send an unauthenticated request")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    with open(args.out, "w") as fh:
        for name, why, p in ARMS:
            if args.only and name != args.only:
                continue
            body = {
                "model": args.model,
                "max_tokens": 8,
                "temperature": 0.0,
                "messages": [{"role": "user", "content": [
                    p, {"type": "text", "text": "Reply with the single word ok."}]}],
            }
            t0 = time.monotonic()
            try:
                r = requests.post(f"{args.base}/v1/chat/completions",
                                  headers=headers, json=body, timeout=180)
                status, text = r.status_code, r.text
            except Exception as exc:                      # noqa: BLE001
                status, text = None, f"{type(exc).__name__}: {exc}"
            dt = time.monotonic() - t0

            msg, param = None, None
            try:
                j = json.loads(text)
                err = j.get("error") or {}
                msg, param = err.get("message"), err.get("param")
            except Exception:                              # noqa: BLE001
                pass

            rec = {
                "arm": name, "why": why, "status": status,
                "seconds": round(dt, 3), "param": param,
                "message": (msg or text)[:2000],
                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(f"  {name:19s} {str(status):4s} {dt:6.2f}s  {(msg or text)[:110]}")


if __name__ == "__main__":
    main()
