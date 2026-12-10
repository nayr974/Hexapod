#!/usr/bin/env python3
"""Brief 935's bar: the new link judgement replayed on a sample of pairs.

`<sample.json>` is a list of `{item, card_a, card_b, ground}`; `<key.json>`
is `{item: {route, page_a, page_b, ...}}`. For each item the pair
(`page_a`, `page_b`) is judged by the NEW JUDGEMENT
(`catch_up_935_links.judge_pair`: the writer's rule, `page_links.judge_verdict`)
with the LIVE store's current cards and grounds: the pages' own cards, and
the grounds the pair's link (or pending proposal) rests on plus the rows of
each that name the other. A page the store no longer holds, or a pair with
no ground there, falls back to the sample's card and ground (a `shared`
route's ground shown as on both pages, any other on `page_a`). ONE line per
item: `{"item": .., "survives": bool, "why": ..}`. Only the key's `route`,
`page_a` and `page_b` are read; nothing else in either file is used.

READ-ONLY: the store is opened by `Store.open_read_only`; nothing is written.
The engine as the catch-up tool's (Tier A, the card writer's: `--url`, else
`BRAIN_TIER_A_URL` in `--env`); bench session `bench-935`.

USAGE
    tools/replay_935_bar.py SAMPLE.json KEY.json [--db PATH] [--env PATH] [--url URL]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catch_up_935_links as C  # noqa: E402

KEY_FIELDS = ("route", "page_a", "page_b")
SAMPLE_FIELDS = ("item", "card_a", "card_b", "ground")


def pair_refs(a: Mapping[str, Any], b: Mapping[str, Any]) -> list[str]:
    """The rows the pair's link or pending proposal rests on now."""
    from mind import page_links

    out: list[str] = []
    for page, other in ((a, b), (b, a)):
        out += [str(r) for r in (page_links.link_of(page, str(other["id"])) or {}).get(
            "refs") or ()]
        for p in page.get("proposals") or ():
            if isinstance(p, Mapping) and str(p.get("to")) == str(other["id"]):
                out += [str(g) for g in p.get("grounds") or ()]
    return list(dict.fromkeys(out))


async def replay(store: Any, gw: Any, sample: Sequence[Mapping[str, Any]],
                 key: Mapping[str, Mapping[str, Any]]) -> tuple[list[dict[str, Any]], list[float]]:
    from mind import page_links, pages

    out, ms = [], []
    for raw in sample:
        got = {k: raw.get(k) for k in SAMPLE_FIELDS}
        item = str(got["item"])
        k = {f: (key.get(item) or {}).get(f) for f in KEY_FIELDS}
        pa, pb = str(k["page_a"] or ""), str(k["page_b"] or "")
        a = pages.load_page(store, pa) if pa else None
        b = pages.load_page(store, pb) if pb else None
        a = a or {**pages.empty_page(pa or "a", name=pa or "A")}
        b = b or {**pages.empty_page(pb or "b", name=pb or "B")}
        grounds = page_links.judge_grounds(store, a, b, pair_refs(a, b))
        if not grounds and str(got.get("ground") or "").strip():
            on = [str(a["id"]), str(b["id"])] if k["route"] == "shared" else [str(a["id"])]
            grounds = [{"token": "g1", "ref": f"sample:{item}", "on": on, "rollup": False,
                        "text": " ".join(str(got["ground"]).split())[:page_links.GROUND_CHARS]}]
        card_a = "" if page_links.live(a) and a.get("card_at") else str(got.get("card_a") or "")
        card_b = "" if page_links.live(b) and b.get("card_at") else str(got.get("card_b") or "")
        verdict = await C.judge_pair(store, gw, a, b, [], card_a=card_a, card_b=card_b,
                                     grounds=grounds)
        ms.append(verdict["ms"])
        out.append({"item": got["item"], "survives": bool(verdict["survives"]),
                    "why": verdict["why"]})
    return out, ms


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("sample")
    ap.add_argument("key")
    ap.add_argument("--db", default=str(C.DB))
    ap.add_argument("--env", default=str(C.ENV))
    ap.add_argument("--url", default="")
    args = ap.parse_args(argv)
    from brain.store import Store

    sample = json.loads(Path(args.sample).read_text())
    key = json.loads(Path(args.key).read_text())
    gw = C.gateway_from(args)
    with Store.open_read_only(args.db) as store:
        rows, ms = asyncio.run(replay(store, gw, sample, key))
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    ms.sort()
    print(json.dumps({"calls": len(ms), "median_ms": round(ms[len(ms) // 2], 1) if ms else None}),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
