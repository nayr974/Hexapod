"""BRIEF 620: 611's 129 empty searches re-run through 620's walk, sequentially,
through the process pacer (`web.PACER`, yahoo's gap), each as a research
search (under a deferrable scope, as 125 of the 129 were), on a bench context
(session_id bench-620). No model engine, no store.

  python bench/620/rerun129.py bench/611/empties-129-sorted.tsv bench/620/rerun-129.jsonl
"""

from __future__ import annotations

import asyncio
import csv
import datetime
import json
import sys
import time

from brain.gateway import deferrable
from brain.tools import ToolContext, web
from brain.tools.config import ToolsConfig


def utc() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")


async def main(tsv: str, out: str) -> None:
    with open(tsv, newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    trail: list[dict] = []

    def recording(query, *, max_results, timeout_s, route, page=1):
        at, t0 = utc(), time.monotonic()
        try:
            hits = web._route_search(query, max_results=max_results, timeout_s=timeout_s,
                                     route=route, page=page)
        except Exception as exc:
            nonlocal kept
            page_ = last.get("page")
            if isinstance(exc, web.RouteRefused) and page_ is not None and kept < 3:
                kept += 1
                with open(f"{out}.refused-{kept}.html", "w") as body:
                    body.write(page_.text)
            trail.append({"at": at, "route": route, "page": page,
                          "outcome": type(exc).__name__, "why": str(exc)[:200],
                          "ms": int((time.monotonic() - t0) * 1000)})
            raise
        trail.append({"at": at, "route": route, "page": page,
                      "outcome": "results" if hits else "empty", "n": len(hits),
                      "ms": int((time.monotonic() - t0) * 1000)})
        return hits

    #: Keep each answer so a refused page's body is written next to the output.
    http, last = web._http, {}

    def keeping(*args, **kwargs):
        last["page"] = page = http(*args, **kwargs)
        return page

    web._http = keeping
    kept = 0
    config = ToolsConfig.from_env({})
    search = {t.name: t for t in web.build(config, search=recording, pacer=web.PACER)}[
        "web_search"]
    ctx = ToolContext(session_id="bench-620", tool_name="web_search")
    with open(out, "w") as sink:
        sink.write(json.dumps({"started": utc(), "routes": list(web.SEARCH_ROUTES),
                               "gaps": dict(web.HOST_GAPS), "jitter_s": web.PACE_JITTER_S,
                               "timeout_s": config.web_search_timeout_s,
                               "n": len(rows)}) + "\n")
        for row in rows:
            trail.clear()
            t0 = time.monotonic()
            with deferrable.deferrable("bench-620"):
                got = await search.executor({"query": row["query"]}, ctx)
            sink.write(json.dumps({
                "id": int(row["tool_call_id"]), "query": row["query"], "ok": got.get("ok"),
                "count": got.get("count", 0), "route": got.get("route"),
                "resting": got.get("resting"), "ms": int((time.monotonic() - t0) * 1000),
                "trail": list(trail),
                "first": (got.get("text") or "").split("\n", 1)[0][:160]}) + "\n")
            sink.flush()
        sink.write(json.dumps({"ended": utc()}) + "\n")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]))
