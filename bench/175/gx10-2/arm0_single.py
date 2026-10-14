"""TASK 175 ARM 0: ONE request, to answer "is the budget still spent?".

Why one and not four. The brief's step 1 asks for four back-to-back requests,
then four paced, then four with a descriptive agent. Those three arms contend
for ONE host's rate budget, so run in a single pass they are one arm with
three labels: the back-to-back arm spends the budget the paced arm then
measures. Separating them needs a RECOVERY WINDOW, and that window has never
been measured by anything -- `briefing.py`'s per-source row carries
`ok, status, bytes, truncated, items` and NO HEADER, so production has never
captured a `Retry-After` on either of its two observed fires (13:17:03.270Z
and 16:17:03.736Z, gx10-1, both with reddit 429 x3).

So arm 0 establishes the window with the cheapest possible probe: a SINGLE GET
to the first URL that was throttled. One request cannot contaminate the window
it is measuring, where a four-request probe would.

THE CLIENT IS PRODUCTION'S, not a stand-in: `BriefingProbe._open`
(briefing.py:235-241) builds `httpx.AsyncClient(timeout=..., follow_redirects=
True, headers={"User-Agent": USER_AGENT})` and the loop passes
`timeout=FETCH_TIMEOUT_S` per request. A dry run that does not exercise the
same modality as the real payload measures something else.

HEADERS AND STATUSES ONLY, NEVER BODIES. The byte COUNT is recorded (the
production row already carries `bytes`); no body content is read, printed or
stored. These are public subreddit RSS endpoints from the project's curated
list (decision 66), not anyone's subscriptions.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import sys
import time

import httpx

#: Verbatim from `brain/src/brain/integrations/briefing.py`, read 2026-10-14.
USER_AGENT = "Reachy/1.0 (briefing cache)"
FETCH_TIMEOUT_S = 15.0
MAX_SOURCE_BYTES = 512_000

#: Position 8 of gx10-1's `BRIEFING_SOURCES` -- the FIRST of the three that
#: returned 429 on both observed fires, with position 7 (`/r/canucks/.rss`)
#: taking the 200. Same URL, same host, one request: the single-variable read.
TARGET = "https://www.reddit.com/r/Music/.rss"

#: The headers that would answer the question, recorded when present and
#: recorded as ABSENT when not -- an absent header and an unread one are the
#: same blank otherwise.
WANTED = ("retry-after", "x-ratelimit-remaining", "x-ratelimit-used",
          "x-ratelimit-reset", "date", "server", "cache-control")


def iso() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


async def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else TARGET
    async with httpx.AsyncClient(
        timeout=FETCH_TIMEOUT_S, follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        at = iso()
        t0 = time.monotonic()
        try:
            r = await client.get(url, timeout=FETCH_TIMEOUT_S)
        except (httpx.HTTPError, OSError) as exc:
            print(json.dumps({"at": at, "url": url, "error":
                              f"{type(exc).__name__}: {exc}"}, indent=2))
            return 2
        elapsed_ms = round((time.monotonic() - t0) * 1000, 1)
        body_len = len(r.content)
        row = {
            "at": at,
            "url": url,
            "host": r.request.url.host,
            "status": r.status_code,
            "elapsed_ms": elapsed_ms,
            "bytes": body_len,
            "truncated_at_production_cap": body_len > MAX_SOURCE_BYTES,
            "redirected": str(r.url) != url,
            "final_url_path": r.url.path,
            "headers": {k: r.headers.get(k, "ABSENT") for k in WANTED},
            "agent_sent": USER_AGENT,
        }
    print(json.dumps(row, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
