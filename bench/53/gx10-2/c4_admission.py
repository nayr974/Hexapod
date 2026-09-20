#!/usr/bin/env python3
"""Task 53 C.4: the ADMISSION cost of an embeds request against a pixel request.

SUPERSEDED BY C.5. THIS HARNESS PRODUCED A WRONG ANSWER. It sends the same clip
repeatedly, and Tier B's multimodal processor cache serves a repeated PIXEL
input while an embeds input bypasses the cache entirely -- so it compared a warm
cache against no cache and reported the difference as a property of the input
format. Use c5_cache_bias.py, which uses distinct clips. This file is kept
because the mistake is part of the record, and it now prints the cache counters
on every row so it cannot make the same mistake silently.

C.3 measured the clip's own end-to-end and found the embeds path 0.198 s faster
at the receiver. That is the wrong number for Part F. What V exists to remove is
not the describe request's latency -- it is the time the API server spends
holding a request BEFORE the engine ever schedules it, because that front end is
what results 50 measured on Tier A at 835 + 108 x frames ms and what results 49
measured as +2.40 s on a concurrent voice turn. A voice turn does not care how
long the describe takes; it cares how long the front end is busy.

DEFINITION USED HERE, stated before measuring:

    admission = client_total - (request_queue_time + request_inference_time)

taken from Tier B's own Prometheus counters, as a delta across one request with
nothing else in flight. `request_inference_time_seconds` covers prefill and
decode; `request_queue_time_seconds` covers the wait before scheduling. What is
left is everything the API server did on its own thread: JSON parse, base64
decode and torch.load for the embeds path, or video decode plus the whole HF
multimodal processor for the pixel path, plus chat templating and response
serialisation on both.

The arms are run STRICTLY ALTERNATING and serially, so that drift in the box
affects both equally and neither arm owns the warm-up. n=6 each by the brief.
The first pair is discarded as warm-up ONLY IF that is stated in the output --
it is not discarded here; all 12 are kept and reported.

TIERB_KEY is read from the environment and never printed.
"""

import argparse
import base64
import io
import json
import os
import statistics
import sys
import time

import requests
import torch

PROMPT = "Describe what happens in this video in one sentence."
METRICS = (
    "vllm:request_queue_time_seconds",
    "vllm:request_inference_time_seconds",
    # Added after the fact. This harness produced a wrong answer because it sent
    # one clip repeatedly and the pixels arm was served from the multimodal
    # cache while the embeds arm bypasses it. These two counters are what make
    # that visible, and they are here so this file cannot reproduce the fault it
    # was superseded for. If a row shows hits > 0, the row is warm and does not
    # belong in a cold comparison.
    "vllm:mm_cache_hits_total",
    "vllm:mm_cache_queries_total",
    "vllm:prompt_tokens_cached_total",
)


def read_sums(base, key):
    r = requests.get(f"{base}/metrics", headers={"Authorization": f"Bearer {key}"},
                     timeout=30)
    r.raise_for_status()
    out = {}
    for line in r.text.splitlines():
        if line.startswith("#"):
            continue
        for m in METRICS:
            if m.endswith("_seconds") and line.startswith(m + "_sum"):
                out[m] = float(line.rsplit(" ", 1)[1])
            elif m.endswith("_total") and (
                line.startswith(m + "{") or line.startswith(m + " ")
            ):
                out[m] = out.get(m, 0.0) + float(line.rsplit(" ", 1)[1])
    missing = [m for m in METRICS if m not in out]
    if missing:
        raise RuntimeError(f"metrics missing: {missing}")
    return out


def b64(t):
    buf = io.BytesIO()
    torch.save(t, buf)
    return base64.b64encode(buf.getvalue()).decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--tier-b", default="http://192.168.200.2:8004")
    ap.add_argument("--tower", default="http://127.0.0.1:8010")
    ap.add_argument("--model", default="tier-b")
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--max-tokens", type=int, default=16)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    key = os.environ.get("TIERB_KEY")
    if not key:
        sys.exit("TIERB_KEY is not set")
    headers = {"Authorization": f"Bearer {key}"}

    with open(args.clip, "rb") as fh:
        clip_b64 = base64.b64encode(fh.read()).decode()

    enc = requests.post(f"{args.tower}/encode",
                        json={"path": args.clip, "num_frames": 8}, timeout=600)
    enc.raise_for_status()
    e = enc.json()
    embeds_part = {"type": "video_embeds", "video_embeds": {
        "video_embeds": e["video_embeds"],
        "video_grid_thw": e["video_grid_thw"],
        "timestamps": b64(torch.tensor(e["timestamps"], dtype=torch.float32)),
    }}
    pixels_part = {"type": "video_url",
                   "video_url": {"url": f"data:video/mp4;base64,{clip_b64}"}}

    def body(part):
        return {"model": args.model, "max_tokens": args.max_tokens,
                "temperature": 0.0, "seed": 0,
                "messages": [{"role": "user", "content":
                              [part, {"type": "text", "text": PROMPT}]}]}

    records = []
    for i in range(args.n):
        for name, part in (("pixels", pixels_part), ("embeds", embeds_part)):
            before = read_sums(args.tier_b, key)
            t0 = time.monotonic()
            r = requests.post(f"{args.tier_b}/v1/chat/completions",
                              headers=headers, json=body(part), timeout=600)
            total = time.monotonic() - t0
            after = read_sums(args.tier_b, key)
            if not r.ok:
                print(f"  {name} iteration {i} failed {r.status_code}: {r.text[:200]}")
                continue
            queue = after[METRICS[0]] - before[METRICS[0]]
            infer = after[METRICS[1]] - before[METRICS[1]]
            rec = {
                "arm": name, "i": i, "status": r.status_code,
                "client_total": round(total, 4),
                "queue_time": round(queue, 4),
                "inference_time": round(infer, 4),
                "admission": round(total - queue - infer, 4),
                "mm_cache_hits": int(after[METRICS[2]] - before[METRICS[2]]),
                "mm_cache_queries": int(after[METRICS[3]] - before[METRICS[3]]),
                "prompt_tokens_cached": int(after[METRICS[4]] - before[METRICS[4]]),
                "prompt_tokens": r.json()["usage"]["prompt_tokens"],
                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            records.append(rec)
            print(f"  {name:7s} {i}  total {rec['client_total']:6.3f}  "
                  f"queue {rec['queue_time']:6.3f}  infer {rec['inference_time']:6.3f}"
                  f"  -> admission {rec['admission']:6.3f}"
                  f"  [mm_hits {rec['mm_cache_hits']}/{rec['mm_cache_queries']}"
                  f" prefix {rec['prompt_tokens_cached']}]")

    with open(args.out, "w") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")

    print()
    for name in ("pixels", "embeds"):
        vals = [r["admission"] for r in records if r["arm"] == name]
        tot = [r["client_total"] for r in records if r["arm"] == name]
        if vals:
            print(f"  {name:7s} n={len(vals)}  admission median {statistics.median(vals):.3f}s "
                  f"mean {statistics.fmean(vals):.3f}s  min {min(vals):.3f}  max {max(vals):.3f}"
                  f"   | total median {statistics.median(tot):.3f}s")
    pa = [r["admission"] for r in records if r["arm"] == "pixels"]
    ea = [r["admission"] for r in records if r["arm"] == "embeds"]
    if pa and ea:
        print(f"\n  ADMISSION DELTA (worst against worst): "
              f"pixels {max(pa):.3f}s - embeds {max(ea):.3f}s = {max(pa) - max(ea):.3f}s")
        print(f"  ADMISSION DELTA (median):  {statistics.median(pa) - statistics.median(ea):.3f}s")


if __name__ == "__main__":
    main()
