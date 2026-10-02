"""Task 132 B2: the old prompt against the two-line prompt, INTERLEAVED.

WHAT IT MEASURES: what the two extra lines cost in `completion_tokens`, which is
the number `GIST_MAX_TOKENS` is then raised by -- measured, never guessed (brief)
-- plus the parse rate of the two lines and the `finish_reason='length'` count at
a candidate ceiling.

INTERLEAVED, NEVER TWO BLOCKS. A control is interleaved with its arm: on this box
the engine's kernels are not batch-invariant against background traffic, and two
blocks ninety minutes apart measured the same thing twice and disagreed (task 94
arm A). Each frame is sent old, then new, back to back, so a drift in the engine
falls on both arms.

WHAT IT RECORDS, AND WHAT IT REFUSES TO: per call the `completion_tokens`,
`finish_reason`, latency, the engine's own `_count` deltas (a row is KEPT only
where each is exactly 1, so a row contaminated by background traffic is dropped
rather than averaged), and the PARSED enum and number. **It never records the
sentence.** The frames are of Ryan's home; the answers describe him. The row
carries `chars` and the parse result, which is what the ceiling and the parse
rate are computed from.

THE KEY is read from the env file by a parser that does not execute, is never
printed, and never reaches a command line (CLAUDE.md, the rotated key of
2026-09-20). The frames stay where the caller points this at -- /dev/shm -- and
the removal is the caller's step, recorded in the results.

    python bench/132/bench_two_lines.py --frames /dev/shm/132-frames \
        --out bench/132 [--calls 40] [--dry-run]
"""

from __future__ import annotations

import argparse
import base64
import json
import pathlib
import re
import statistics
import sys
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "perception" / "src"))

from perception.gist import (  # noqa: E402  (after the path insert, deliberately)
    GIST_MAX_TOKENS,
    GIST_SYSTEM,
    PRIORITY,
    QUESTION,
    downscale_jpeg,
    parse_structured,
)

#: The two-line prompt, as `bench/132/gist-system-two-lines.patch` applies it.
#: Held HERE for the bench rather than in the module, because the module's copy
#: is the live prompt and a bench must not be the thing that publishes it.
TWO_LINE_SUFFIX = (
    " Then, on two further lines and nothing else, answer:\n"
    "activity: one of idle, desk, eating, talking, moving, resting, unknown\n"
    "interruptible: a number from 0 to 1, how free the person looks to be "
    "interrupted right now (1 is free, 0 is deeply occupied)"
)
GIST_SYSTEM_TWO_LINE = GIST_SYSTEM + TWO_LINE_SUFFIX

ENV_FILES = ("/home/ryan/.config/hexapod/speech-box.env",)
KEY_NAMES = ("PERCEPTION_GIST_KEY", "BRAIN_TIER_B_KEY", "VLLM_API_KEY")
URL = "http://192.168.200.2:8004"
MODEL = "tier-b"
#: A ceiling high enough that NOTHING is cut: the whole point is to measure what
#: the answer wants, so the bench must not impose the limit it is measuring.
BENCH_MAX_TOKENS = 200
_COUNT = re.compile(r"^(vllm:(?:request_queue_time_seconds|prefill_time_seconds|"
                    r"request_inference_time_seconds)_count)\{[^}]*\}\s+([0-9.e+]+)$")


def read_key() -> str:
    """The key, by a parser that does not execute. Never printed, never logged."""
    for path in ENV_FILES:
        p = pathlib.Path(path)
        if not p.exists():
            continue
        for raw_line in p.read_text().splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            if name.strip() in KEY_NAMES:
                return value.strip().strip('"').strip("'")
    raise SystemExit("no Tier B key found in the env file(s); nothing was printed")


def post(path: str, payload: dict, key: str, *, timeout: float = 120.0) -> dict:
    req = urllib.request.Request(
        f"{URL}{path}", method="POST",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as reply:
        return json.loads(reply.read())


def metrics(key: str) -> dict[str, float]:
    req = urllib.request.Request(f"{URL}/metrics",
                                headers={"Authorization": f"Bearer {key}"})
    out: dict[str, float] = {}
    with urllib.request.urlopen(req, timeout=30.0) as reply:
        for line in reply.read().decode().splitlines():
            found = _COUNT.match(line.strip())
            if found:
                out[found.group(1)] = out.get(found.group(1), 0.0) + float(found.group(2))
    return out


def one_call(frame_b64: str, system: str, key: str) -> dict:
    t0 = time.perf_counter()
    # PRODUCTION'S BODY, key for key (`TierBClient.complete`, gist.py:1046):
    # `model`, `messages`, `priority`, `chat_template_kwargs.enable_thinking`,
    # `max_tokens`, and NOTHING else. The first dry run of this bench sent a
    # `temperature` and no `enable_thinking`, and both arms came back with 200
    # completion tokens and an EMPTY `content`: this engine is a thinking model,
    # so without the flag every token went into the reasoning field and the
    # answer never arrived. A bench that does not send production's body
    # measures a request the robot never makes -- and it would have reported the
    # two lines as unparseable when the prompt was never the problem.
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [
                {"type": "text", "text": QUESTION},
                {"type": "image_url",
                 "image_url": {"url": f"data:image/jpeg;base64,{frame_b64}"}},
            ]},
        ],
        "priority": PRIORITY,
        "chat_template_kwargs": {"enable_thinking": False},
        "max_tokens": BENCH_MAX_TOKENS,
    }
    reply = post("/v1/chat/completions", body, key)
    latency_ms = (time.perf_counter() - t0) * 1000.0
    choice = (reply.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    raw = message.get("content") or ""
    # The LENGTH of the reasoning field, because an empty `content` beside 200
    # completion tokens is what the first dry run read and nothing in the row
    # said where the tokens went.
    reasoning_chars = len(message.get("reasoning_content") or "")
    usage = reply.get("usage") or {}
    sentence, activity, interruptible, activity_raw = parse_structured(raw)
    return {
        "latency_ms": round(latency_ms, 1),
        "completion_tokens": usage.get("completion_tokens"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "finish_reason": choice.get("finish_reason"),
        # LENGTHS AND THE PARSE, NEVER THE WORDS.
        "raw_chars": len(raw),
        "reasoning_chars": reasoning_chars,
        "sentence_chars": len(sentence),
        "activity": activity,
        "activity_raw": activity_raw,
        "interruptible": interruptible,
        "lines_found": (activity != "unknown" or activity_raw is not None
                        or interruptible is not None),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--out", default=str(REPO / "bench" / "132"))
    ap.add_argument("--calls", type=int, default=40)
    ap.add_argument("--dry-run", action="store_true",
                    help="one frame, one call per arm, and print the argv shape")
    args = ap.parse_args()

    frames = sorted(p for p in pathlib.Path(args.frames).glob("*.jpg"))
    if not frames:
        raise SystemExit(f"no *.jpg under {args.frames}")
    key = read_key()
    # PRODUCTION'S OWN PAYLOAD, not the file on disk: `GistStage._do` sends
    # `downscale_jpeg(frame)` (640 px, q85), so a bench that posted the full
    # 1920x1080 JPEG would measure a different request than the robot makes --
    # "a dry run exercises the same modality as the real payload", and
    # `prompt_tokens` is the part that would differ most.
    import numpy as np
    from PIL import Image
    encoded = []
    for path in frames:
        rgb = np.asarray(Image.open(path).convert("RGB"))
        bgr = rgb[:, :, ::-1].copy()
        jpeg = downscale_jpeg(bgr)
        encoded.append((path.name, base64.b64encode(jpeg).decode(), len(jpeg)))

    print(f"bench 132: {len(frames)} frame(s) from {args.frames}, "
          f"downscaled as production does ({encoded[0][2]} B for the first)",
          flush=True)
    print(f"  POST {URL}/v1/chat/completions  model={MODEL} "
          f"max_tokens={BENCH_MAX_TOKENS} (the live ceiling is {GIST_MAX_TOKENS}; "
          f"this bench must not impose the limit it measures)", flush=True)
    print(f"  arms: old ({len(GIST_SYSTEM)} chars) and new "
          f"({len(GIST_SYSTEM_TWO_LINE)} chars), INTERLEAVED per frame", flush=True)
    print("  the key was read by a non-executing parser and is not printed",
          flush=True)
    if args.dry_run:
        print("  DRY RUN: one frame, one call per arm", flush=True)

    per_arm = 1 if args.dry_run else max(1, args.calls)
    before = metrics(key)
    rows: list[dict] = []
    pairs = 0
    while pairs < per_arm:
        name, frame_b64, jpeg_bytes = encoded[pairs % len(encoded)]
        for arm, system in (("old", GIST_SYSTEM), ("new", GIST_SYSTEM_TWO_LINE)):
            counts_before = metrics(key)
            try:
                row = one_call(frame_b64, system, key)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                row = {"error": f"{type(exc).__name__}: {exc}"}
            counts_after = metrics(key)
            row.update({
                "arm": arm, "frame": name, "pair": pairs,
                "jpeg_bytes": jpeg_bytes,
                "count_deltas": {k: round(counts_after.get(k, 0.0)
                                          - counts_before.get(k, 0.0), 3)
                                 for k in sorted(set(counts_before) | set(counts_after))},
            })
            # A ROW IS KEPT ONLY WHERE EVERY DELTA IS EXACTLY 1: anything else is
            # background traffic inside the window (task 53 F2).
            row["clean"] = all(abs(v - 1.0) < 1e-6 for v in row["count_deltas"].values()) \
                and bool(row["count_deltas"])
            rows.append(row)
            print(f"  pair {pairs:02d} {arm}: "
                  f"tokens={row.get('completion_tokens')} "
                  f"finish={row.get('finish_reason')} "
                  f"{row.get('latency_ms')} ms clean={row['clean']} "
                  f"lines={row.get('lines_found')} act={row.get('activity')}",
                  flush=True)
        pairs += 1
    after = metrics(key)

    def tokens(arm: str, clean_only: bool = True) -> list[int]:
        return [r["completion_tokens"] for r in rows
                if r.get("arm") == arm and r.get("completion_tokens") is not None
                and (r["clean"] or not clean_only)]

    summary: dict = {"frames": [p.name for p in frames], "pairs": pairs,
                     "metrics_before": before, "metrics_after": after,
                     "bench_max_tokens": BENCH_MAX_TOKENS,
                     "live_ceiling": GIST_MAX_TOKENS,
                     "system_chars": {"old": len(GIST_SYSTEM),
                                      "new": len(GIST_SYSTEM_TWO_LINE)}}
    for arm in ("old", "new"):
        for clean_only in (True, False):
            got = sorted(tokens(arm, clean_only))
            label = f"{arm}{'_clean' if clean_only else '_all'}"
            summary[label] = {
                "n": len(got),
                "p50": (statistics.median(got) if got else None),
                "p95": (got[int(0.95 * (len(got) - 1))] if got else None),
                "max": (max(got) if got else None),
            }
    # THE SENTENCE'S OWN LENGTH, PER ARM, because the first dry run showed the
    # cost is not where the brief expected it: 25 tokens and 105 sentence chars
    # on the old prompt against 16 tokens and 18 chars on the new one. The model
    # budgets its whole answer, so asking for two more lines can buy them out of
    # the DESCRIPTION -- and the description is the only part `_gist_line` renders.
    # A ceiling raised by the measured token cost would not notice this at all.
    def sentence_chars(arm: str) -> list[int]:
        return sorted(r["sentence_chars"] for r in rows
                      if r.get("arm") == arm and r.get("sentence_chars") is not None
                      and r["clean"])

    for arm in ("old", "new"):
        got = sentence_chars(arm)
        summary[f"{arm}_sentence_chars"] = {
            "n": len(got),
            "p50": (statistics.median(got) if got else None),
            "p05": (got[int(0.05 * (len(got) - 1))] if got else None),
            "min": (min(got) if got else None),
            "max": (max(got) if got else None),
        }
    paired = [(a, b) for a, b in zip(
        [r for r in rows if r.get("arm") == "old"],
        [r for r in rows if r.get("arm") == "new"], strict=False)
        if a["clean"] and b["clean"] and a.get("frame") == b.get("frame")]
    #: PAIRED, on the identical frame, which is what interleaving buys: the
    #: per-pair difference is immune to a drift in the engine between pairs.
    summary["paired"] = {
        "n": len(paired),
        "token_delta_p50": (statistics.median(
            [b["completion_tokens"] - a["completion_tokens"] for a, b in paired])
            if paired else None),
        "sentence_delta_p50": (statistics.median(
            [b["sentence_chars"] - a["sentence_chars"] for a, b in paired])
            if paired else None),
        "sentence_shorter": sum(1 for a, b in paired
                                if b["sentence_chars"] < a["sentence_chars"]),
        "prompt_token_delta_p50": (statistics.median(
            [b["prompt_tokens"] - a["prompt_tokens"] for a, b in paired])
            if paired else None),
    }
    new_rows = [r for r in rows if r.get("arm") == "new"]
    summary["parse_rate"] = {
        "n": len(new_rows),
        "lines_found": sum(1 for r in new_rows if r.get("lines_found")),
        "activity_in_enum": sum(1 for r in new_rows
                                if r.get("activity") not in (None, "unknown")),
        "activity_raw": sum(1 for r in new_rows if r.get("activity_raw")),
        "interruptible": sum(1 for r in new_rows if r.get("interruptible") is not None),
    }
    summary["length_at_live_ceiling"] = {
        arm: sum(1 for r in rows if r.get("arm") == arm
                 and (r.get("completion_tokens") or 0) > GIST_MAX_TOKENS)
        for arm in ("old", "new")
    }

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = pathlib.Path(args.out) / f"two-lines-{stamp}.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    print(json.dumps(summary, indent=1), flush=True)
    print(f"wrote {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
