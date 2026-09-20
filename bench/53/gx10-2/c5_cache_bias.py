#!/usr/bin/env python3
"""Task 53 C.5: was C.4's pixels arm measuring a multimodal CACHE HIT?

C.4 sent the SAME clip six times to each arm and reported pixels admission
0.020 s against embeds 0.080 s, concluding that V's front end premise fails.
That comparison is only sound if both arms repeat equally. They do not:

  * `mm_processor_cache_gb` defaults to 4 (config/multimodal.py:152) and Tier B
    passes no flag, so the multimodal processor cache is ON.
  * A PIXEL input is keyed by mm_hash and cached -- so repeats 2..6 can skip the
    HF processor and the vision tower entirely.
  * An EMBEDS input is not cached at all: the bypass is before the lookup
    (results 53, A1 addendum). It pays full price every single time.

So C.4 may have compared a warm cache against no cache and called the difference
a property of the input format. C.4's own data hints at it: the first pixels
iteration cost 0.130 s and the next five cost 0.018-0.024 s.

THREE ARMS, and the cache counters are read per request so the answer does not
rest on inference:

  pixels-distinct   six DIFFERENT clips  -> every request a cache MISS
  pixels-repeat     the same clip six times -> reproduces C.4's pixels arm
  embeds-distinct   six DIFFERENT clips  -> never cached, the honest baseline

`vllm:mm_cache_hits_total` and `vllm:mm_cache_queries_total` are read as deltas
around each request, so each row says whether it hit. Prefix-cache hits are
recorded too, since repeating one clip also repeats its prompt tokens and would
shorten inference independently of the mm cache.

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
SUMS = (
    "vllm:request_queue_time_seconds",
    "vllm:request_inference_time_seconds",
    # Measured directly rather than inferred. `inference_time` is prefill PLUS
    # decode, so attributing its whole delta to the vision tower assumes decode
    # is equal across the arms. It should be -- same prompt_tokens, same
    # max_tokens, greedy -- but "should be" is how C.4 went wrong, and this
    # counter costs nothing to read.
    "vllm:request_prefill_time_seconds",
)
COUNTERS = (
    "vllm:mm_cache_hits_total",
    "vllm:mm_cache_queries_total",
    "vllm:prompt_tokens_cached_total",
)


def read_metrics(base, key):
    """Sums AND counts. The counts are the contaminated-row detector.

    Two faults make a bare `_sum` delta untrustworthy, both found by gx10-1 on
    Tier A and both applicable here:

    * The `_sum` counters only move when a request FINISHES. Reading them
      immediately after the HTTP response can catch the engine before it has
      recorded the request, so the delta lands partly or wholly in the next
      row's window. So each row polls until the `_count` deltas arrive.
    * If anything else is in flight, the delta captures that request too. A
      `_count` delta of 2 means the row measured two requests; a negative
      admission is the visible symptom. Tier A carries ~2 requests/minute of
      background traffic its quiet gate cannot see, and it corrupted 1 row in
      12 there. Whether Tier B does is checked rather than assumed -- that is
      what `count_*` in the output is for.

    A row is kept only when every `_count` delta is exactly 1.
    """
    r = requests.get(f"{base}/metrics", headers={"Authorization": f"Bearer {key}"},
                     timeout=30)
    r.raise_for_status()
    out = {}
    for line in r.text.splitlines():
        if line.startswith("#"):
            continue
        for m in SUMS:
            if line.startswith(m + "_sum"):
                out[m] = float(line.rsplit(" ", 1)[1])
            elif line.startswith(m + "_count"):
                out[m + "__count"] = float(line.rsplit(" ", 1)[1])
        for c in COUNTERS:
            if line.startswith(c + "{") or line.startswith(c + " "):
                out[c] = out.get(c, 0.0) + float(line.rsplit(" ", 1)[1])
    return out


def read_metrics_settled(base, key, before, timeout=30.0):
    """Poll until every SUMS `_count` has advanced, so the sums are complete."""
    deadline = time.monotonic() + timeout
    while True:
        after = read_metrics(base, key)
        counts = [after.get(m + "__count", 0) - before.get(m + "__count", 0)
                  for m in SUMS]
        if all(c >= 1 for c in counts):
            return after, counts
        if time.monotonic() > deadline:
            return after, counts
        time.sleep(0.05)


def b64(t):
    buf = io.BytesIO()
    torch.save(t, buf)
    return base64.b64encode(buf.getvalue()).decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", nargs="+", required=True)
    ap.add_argument("--tier-b", default="http://192.168.200.2:8004")
    ap.add_argument("--tower", default="http://127.0.0.1:8010")
    ap.add_argument("--model", default="tier-b")
    ap.add_argument("--max-tokens", type=int, default=16)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    key = os.environ.get("TIERB_KEY")
    if not key:
        sys.exit("TIERB_KEY is not set")
    headers = {"Authorization": f"Bearer {key}"}

    pixel_parts = {}
    for c in args.clips:
        with open(c, "rb") as fh:
            pixel_parts[c] = {"type": "video_url", "video_url": {
                "url": f"data:video/mp4;base64,{base64.b64encode(fh.read()).decode()}"}}

    embeds_parts = {}
    for c in args.clips:
        e = requests.post(f"{args.tower}/encode",
                          json={"path": c, "num_frames": 8}, timeout=600)
        e.raise_for_status()
        j = e.json()
        embeds_parts[c] = {"type": "video_embeds", "video_embeds": {
            "video_embeds": j["video_embeds"],
            "video_grid_thw": j["video_grid_thw"],
            "timestamps": b64(torch.tensor(j["timestamps"], dtype=torch.float32)),
        }}
        print(f"  encoded {os.path.basename(c)} -> {j['meta']['shape']} "
              f"sha {j['meta']['sha256'][:12]}")

    def body(part):
        return {"model": args.model, "max_tokens": args.max_tokens,
                "temperature": 0.0, "seed": 0,
                "messages": [{"role": "user", "content":
                              [part, {"type": "text", "text": PROMPT}]}]}

    arms = [
        ("pixels-distinct", [pixel_parts[c] for c in args.clips]),
        ("pixels-repeat", [pixel_parts[args.clips[0]]] * len(args.clips)),
        ("embeds-distinct", [embeds_parts[c] for c in args.clips]),
    ]

    records = []
    for name, parts in arms:
        print(f"\n  --- {name} ---")
        for i, part in enumerate(parts):
            before = read_metrics(args.tier_b, key)
            t0 = time.monotonic()
            r = requests.post(f"{args.tier_b}/v1/chat/completions",
                              headers=headers, json=body(part), timeout=600)
            total = time.monotonic() - t0
            after, counts = read_metrics_settled(args.tier_b, key, before)
            if not r.ok:
                print(f"  {name} {i} FAILED {r.status_code}: {r.text[:160]}")
                continue
            d = {k: after.get(k, 0) - before.get(k, 0) for k in
                 list(SUMS) + list(COUNTERS)}
            rec = {
                "arm": name, "i": i,
                "client_total": round(total, 4),
                "queue_time": round(d[SUMS[0]], 4),
                "inference_time": round(d[SUMS[1]], 4),
                "prefill_time": round(d[SUMS[2]], 4),
                "decode_time": round(d[SUMS[1]] - d[SUMS[2]], 4),
                "admission": round(total - d[SUMS[0]] - d[SUMS[1]], 4),
                "mm_cache_hits": int(d["vllm:mm_cache_hits_total"]),
                "mm_cache_queries": int(d["vllm:mm_cache_queries_total"]),
                "prompt_tokens_cached": int(d["vllm:prompt_tokens_cached_total"]),
                "prompt_tokens": r.json()["usage"]["prompt_tokens"],
                # gx10-1's Tier A inference delta was 443 ms against a real
                # 200 ms of prefill, because the pixel arm simply emitted more
                # tokens. Any inference-level comparison is meaningless without
                # this column.
                "completion_tokens": r.json()["usage"]["completion_tokens"],
                "count_queue": int(counts[0]),
                "count_inference": int(counts[1]),
                "count_prefill": int(counts[2]),
                "clean": all(c == 1 for c in counts),
                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
            records.append(rec)
            print(f"  {i}  adm {rec['admission']:6.3f}  prefill "
                  f"{rec['prefill_time']:6.3f}  decode {rec['decode_time']:6.3f}"
                  f"  ctok {rec['completion_tokens']:3d}"
                  f"  mm {rec['mm_cache_hits']}/{rec['mm_cache_queries']}"
                  f"  prefix {rec['prompt_tokens_cached']:5d}"
                  f"  counts {rec['count_queue']}/{rec['count_inference']}/"
                  f"{rec['count_prefill']}{'' if rec['clean'] else '  <-- DROP'}")

    with open(args.out, "w") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")

    print("\n  === medians over CLEAN rows (every _count delta exactly 1) ===")
    for name, _ in arms:
        rs = [r for r in records if r["arm"] == name and r["clean"]]
        dropped = sum(1 for r in records if r["arm"] == name and not r["clean"])
        if dropped:
            print(f"  {name:16s} DROPPED {dropped} contaminated row(s)")
        cold = [r for r in rs if r["mm_cache_hits"] == 0]
        a = [r["admission"] for r in rs]
        pf = [r["prefill_time"] for r in rs]
        dc = [r["decode_time"] for r in rs]
        line = (f"  {name:16s} admission {statistics.median(a):6.3f}  "
                f"prefill {statistics.median(pf):6.3f}  decode {statistics.median(dc):6.3f}  "
                f"hits {sum(r['mm_cache_hits'] for r in rs)}/{len(rs)}")
        if cold and len(cold) != len(rs):
            ca = [r["admission"] for r in cold]
            line += f"   | cold-only admission median {statistics.median(ca):6.3f} (n={len(cold)})"
        print(line)


if __name__ == "__main__":
    main()
