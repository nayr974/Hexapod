#!/usr/bin/env python3
"""Brief 932's bar: replay the new route's judgement on marked memberships.

For each line of `<marked.jsonl>` (`{n, page, ref, kind, via, member_text,
context, ...}`), the membership is judged by the NEW ROUTE against the LIVE
candidates (`catch_up_932_one_word_members.judge`: `page_reads.plan_matched`,
the nearest pages by embedding plus the member's own page, a turn with its
neighbours from the store, else the line's `context`), and ONE line per `n`
is printed: `{"n": .., "kept": bool, "pages_answered": [...]}`. `kept` is
whether the call answered the line's own page.

THE MARKS ARE NEVER READ: a line is cut to `FIELDS` before anything else
reads it, so a `mark` or `reason` field is neither used nor printed.

READ-ONLY: the store is opened by `Store.open_read_only`; nothing is written.
Tier B as the catch-up tool's (`--url`, else `BRAIN_TIER_B_URL` in `--env`).

USAGE
    tools/replay_932_bar.py MARKED.jsonl [--db PATH] [--env PATH] [--url URL]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catch_up_932_one_word_members as C  # noqa: E402

#: The only fields a line is read for.
FIELDS = ("n", "page", "ref", "kind", "via", "member_text", "context", "standing", "of")


def lines(raw: Iterable[str]) -> list[dict[str, Any]]:
    """Each line cut to `FIELDS` (the marks dropped unread)."""
    out = []
    for text in raw:
        if text.strip():
            got = json.loads(text)
            out.append({k: got[k] for k in FIELDS if k in got})
    return out


def member_of(line: Mapping[str, Any]) -> dict[str, Any]:
    return {"page": str(line.get("page") or ""), "ref": str(line.get("ref") or ""),
            "kind": str(line.get("kind") or ""), "standing": str(line.get("standing") or ""),
            "of": line.get("of"), "word": "", "via": str(line.get("via") or ""),
            "page_name": "", "text": " ".join(str(line.get("member_text") or "").split())}


async def replay(store: Any, gw: Any, todo: list[dict[str, Any]]
                 ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    got = await C.judge(store, gw, [member_of(x) for x in todo],
                        contexts=[x.get("context") for x in todo])
    return [{"n": x.get("n"), "kept": r["verdict"] == "kept",
             "pages_answered": sorted(r["answered"])}
            for x, r in zip(todo, got["rows"], strict=True)], got


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("marked")
    ap.add_argument("--db", default=str(C.DB))
    ap.add_argument("--env", default=str(C.ENV))
    ap.add_argument("--url", default="")
    args = ap.parse_args(argv)
    from brain.store import Store

    todo = lines(Path(args.marked).read_text().splitlines())
    gw = C.gateway_from(args)
    with Store.open_read_only(args.db) as store:
        rows, got = asyncio.run(replay(store, gw, todo))
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    ms = sorted(got["ms"])
    print(json.dumps({"calls": got["calls"],
                      "median_ms": round(ms[len(ms) // 2], 1) if ms else None}),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
