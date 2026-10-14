"""TASK 175 ARM 0b: the mechanism, driven DETERMINISTICALLY rather than inferred.

Arm 0 read `x-ratelimit-remaining: 0.0`, `used: 1`, `reset: 23` on a 200 from
one request with production's client. If that is the mechanism behind the
production failure (position 7 -> 200, positions 8/9/10 -> 429), then it is
summonable, and a race you can summon is one you must summon rather than
reason about (CLAUDE.md task 112 C.9).

Three requests in one process, same client, same agent:
  1. a request to spend the allowance     -> expect 200, remaining -> 0
  2. a request IMMEDIATELY after           -> expect 429, the production failure
  3. a request AFTER the reset window      -> expect 200, the recovery

If request 2 is 429 and request 3 is 200, the mechanism is established and the
recovery window is read off `x-ratelimit-reset` rather than guessed. Bounded:
the wait is `reset + 5`, capped, so this cannot sit here.

Headers and statuses only; the byte COUNT only, never bodies.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import time

import httpx

USER_AGENT = "Reachy/1.0 (briefing cache)"
FETCH_TIMEOUT_S = 15.0

#: Positions 8 and 9 of `BRIEFING_SOURCES`, the first two that 429'd live.
URL_A = "https://www.reddit.com/r/Music/.rss"
URL_B = "https://www.reddit.com/r/technology/.rss"
WAIT_CAP_S = 90.0
WANTED = ("retry-after", "x-ratelimit-remaining", "x-ratelimit-used",
          "x-ratelimit-reset")


def iso() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


async def one(client: httpx.AsyncClient, url: str, label: str) -> dict:
    t0 = time.monotonic()
    at = iso()
    try:
        r = await client.get(url, timeout=FETCH_TIMEOUT_S)
    except (httpx.HTTPError, OSError) as exc:
        return {"label": label, "at": at, "url": url,
                "error": f"{type(exc).__name__}: {exc}"}
    return {
        "label": label, "at": at, "url": url, "status": r.status_code,
        "elapsed_ms": round((time.monotonic() - t0) * 1000, 1),
        "bytes": len(r.content),
        "headers": {k: r.headers.get(k, "ABSENT") for k in WANTED},
    }


async def main() -> int:
    rows: list[dict] = []
    async with httpx.AsyncClient(
        timeout=FETCH_TIMEOUT_S, follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        rows.append(await one(client, URL_A, "1-spend"))
        rows.append(await one(client, URL_B, "2-immediate (the production failure)"))

        reset = rows[-1].get("headers", {}).get("x-ratelimit-reset", "ABSENT")
        try:
            wait = min(float(reset) + 5.0, WAIT_CAP_S)
        except (TypeError, ValueError):
            wait = 65.0
        rows.append({"label": "waiting", "seconds": round(wait, 1),
                     "from_header": reset, "at": iso()})
        await asyncio.sleep(wait)

        rows.append(await one(client, URL_B, "3-after the reset window"))

    print(json.dumps(rows, indent=2))
    s = {r.get("label"): r.get("status") for r in rows if "status" in r}
    print("\n=== VERDICT ===")
    print(f"  spend     -> {list(s.values())[0] if s else '?'}")
    for label, status in s.items():
        print(f"  {label:38s} status {status}")
    immediate = next((r for r in rows if r["label"].startswith("2-")), {})
    after = next((r for r in rows if r["label"].startswith("3-")), {})
    print()
    if immediate.get("status") == 429 and after.get("status") == 200:
        print("  MECHANISM ESTABLISHED: the second request to the host inside the")
        print("  window is 429 and the same request after the window is 200.")
    else:
        print("  NOT ESTABLISHED on this run; read the rows, do not re-run blindly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
