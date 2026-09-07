"""Does vLLM abort a NON-STREAMING request when httpx cancels it?

Task 14 Part F.6. The yield rule's second half aborts an in-flight ambient
Tier A call when a voice turn is admitted. A streaming call is aborted by
closing the stream (task 11); `complete`/`complete_json` are non-streaming, so
the only lever is cancelling the pending request. This asks whether that
cancellation actually reaches the engine -- whether the connection closes and
vLLM stops computing -- or whether the tokens keep being generated with nobody
listening.

Two arms, one small priority-1 request each, on the tier the brain uses:

* `cancel`: start the request, cancel the task after 1 s, then watch
  `vllm:num_requests_running` until it returns to the baseline it had before.
* `control`: the same request, left to finish, for the wall time the engine
  needs when nobody cancels it.

Everything measured is written to stdout as JSON. Nothing is restarted and
nothing else on the box is touched.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time

import httpx

RUNNING = re.compile(r"^vllm:num_requests_running\{[^}]*\}\s+([0-9.]+)", re.M)
WAITING = re.compile(r"^vllm:num_requests_waiting\{[^}]*\}\s+([0-9.]+)", re.M)


async def metrics(client: httpx.AsyncClient, url: str) -> tuple[float, float]:
    resp = await client.get(url + "/metrics", timeout=5.0)
    body = resp.text
    run = RUNNING.search(body)
    wait = WAITING.search(body)
    return (float(run.group(1)) if run else -1.0,
            float(wait.group(1)) if wait else -1.0)


def body(model: str, marker: str, max_tokens: int) -> dict:
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": "You write long, careful answers."},
            {"role": "user",
             "content": (f"Probe {marker}. Count slowly from one to two hundred "
                         "in words, one number per line, and do not stop early.")},
        ],
        "priority": 1,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "chat_template_kwargs": {"enable_thinking": False},
    }


async def sample(client: httpx.AsyncClient, url: str, seconds: float,
                 every: float, out: list) -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        run, wait = await metrics(client, url)
        out.append({"t": round(time.monotonic() - t0, 3), "running": run, "waiting": wait})
        await asyncio.sleep(every)


async def arm_cancel(url: str, model: str, marker: str, max_tokens: int,
                     cancel_after: float, watch_s: float) -> dict:
    async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5.0)) as client:
        before = await metrics(client, url)
        t0 = time.monotonic()
        send = asyncio.ensure_future(
            client.post(url + "/v1/chat/completions", json=body(model, marker, max_tokens)))
        await asyncio.sleep(cancel_after)
        during = await metrics(client, url)
        send.cancel()
        cancelled_at = time.monotonic() - t0
        try:
            await send
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # noqa: BLE001
            return {"arm": "cancel", "error": f"{type(exc).__name__}: {exc}"}
        samples: list = []
        back_at = None
        while time.monotonic() - t0 < watch_s:
            run, wait = await metrics(client, url)
            samples.append({"t": round(time.monotonic() - t0, 3),
                            "running": run, "waiting": wait})
            if back_at is None and run <= before[0]:
                back_at = round(time.monotonic() - t0, 3)
            await asyncio.sleep(0.5)
        return {
            "arm": "cancel", "marker": marker, "max_tokens": max_tokens,
            "cancel_after_s": cancel_after, "cancelled_at_s": round(cancelled_at, 3),
            "running_before": before[0], "waiting_before": before[1],
            "running_during": during[0], "waiting_during": during[1],
            "running_back_to_baseline_at_s": back_at,
            "samples": samples,
        }


async def arm_control(url: str, model: str, marker: str, max_tokens: int) -> dict:
    async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5.0)) as client:
        before = await metrics(client, url)
        t0 = time.monotonic()
        samples: list = []
        watcher = asyncio.ensure_future(sample(client, url, 120.0, 0.5, samples))
        try:
            resp = await client.post(url + "/v1/chat/completions",
                                     json=body(model, marker, max_tokens))
        finally:
            watcher.cancel()
        wall = time.monotonic() - t0
        data = resp.json()
        usage = data.get("usage") or {}
        return {
            "arm": "control", "marker": marker, "max_tokens": max_tokens,
            "wall_s": round(wall, 3), "status": resp.status_code,
            "running_before": before[0],
            "completion_tokens": usage.get("completion_tokens"),
            "prompt_tokens": usage.get("prompt_tokens"),
            "finish_reason": (data.get("choices") or [{}])[0].get("finish_reason"),
            "peak_running": max((s["running"] for s in samples), default=None),
        }


async def wait_idle(url: str, timeout_s: float = 120.0) -> bool:
    """Block until the engine reports nothing running, so the probe's own
    request is the only one the gauge can be counting."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(None, connect=5.0)) as client:
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout_s:
            run, _wait = await metrics(client, url)
            if run == 0.0:
                return True
            await asyncio.sleep(0.5)
    return False


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="tier-a")
    ap.add_argument("--max-tokens", type=int, default=300)
    ap.add_argument("--cancel-after", type=float, default=1.0)
    ap.add_argument("--watch", type=float, default=30.0)
    ap.add_argument("--arm", choices=("cancel", "control", "both"), default="both")
    ap.add_argument("--wait-idle", action="store_true",
                    help="wait for the engine to report 0 running first")
    args = ap.parse_args()

    if args.wait_idle:
        await wait_idle(args.url)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out: list = []
    if args.arm in ("cancel", "both"):
        out.append(await arm_cancel(args.url, args.model, f"cancel-{stamp}",
                                    args.max_tokens, args.cancel_after, args.watch))
    if args.arm in ("control", "both"):
        if args.wait_idle:
            await wait_idle(args.url)
        out.append(await arm_control(args.url, args.model, f"control-{stamp}",
                                     args.max_tokens))
    print(json.dumps({"at": stamp, "url": args.url, "arms": out}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
