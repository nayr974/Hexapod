#!/usr/bin/env python3
"""Brief 944's bar: the person-page link judgement replayed on its sample.

`<sample.json>` is a list of `{item, page_a: {name, card}, page_b: {name,
card}, ground}`; `<key.json>` is `{item: {page_a_id, page_b_id, source}}`.
Each item is judged by the NEW JUDGEMENT (`catch_up_935_links.judge_pair`:
`page_links.judge_messages` with 944's person rule on a pair with a person's
page, `page_links.judge_verdict`) on EXACTLY WHAT THE MARKER SAW: the
sample's two cards (`<name>: <card>`) and its one ground, shown as on both
pages for a `shared` source and on page A otherwise. The key's ids are read
only to know which page is a person's (`pages.is_person_page` on the store's
row, else on the bare id: his page by its id). ONE line per item:
`{"item": .., "survives": bool, "why": ..}`; stderr carries the calls and
the median ms.

READ-ONLY: the store is opened by `Store.open_read_only`; nothing is written.
The engine as the catch-up tool's (Tier A: `--url`, else `BRAIN_TIER_A_URL`
in `--env`); bench session `bench-944`; each call bounded by `--deadline`.

USAGE
    tools/replay_944_bar.py SAMPLE.json KEY.json [--db PATH] [--env PATH] [--url URL]
                            [--deadline S]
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

#: A bench session: never his ('reachy').
SESSION = "bench-944"
KEY_FIELDS = ("page_a_id", "page_b_id", "source")
SAMPLE_FIELDS = ("item", "page_a", "page_b", "ground")


def _side(store: Any, pid: str, shown: Any) -> tuple[dict[str, Any], str]:
    """The page as the judgement sees it (the store's row for its kind, else
    the bare id) and the sample's card line for it."""
    from mind import pages

    shown = shown if isinstance(shown, Mapping) else {}
    name = " ".join(str(shown.get("name") or pid or "?").split())
    row = pages.load_page(store, pid) if pid else None
    page = dict(row) if row else pages.empty_page(pid or name, name=name)
    card = " ".join(str(shown.get("card") or "").split()) or "(no card yet)"
    return page, f"{name}: {card}"


async def replay(store: Any, gw: Any, sample: Sequence[Mapping[str, Any]],
                 key: Mapping[str, Mapping[str, Any]], *, deadline_s: float = C.DEADLINE_S
                 ) -> tuple[list[dict[str, Any]], list[float]]:
    from mind import page_links

    out, ms = [], []
    for raw in sample:
        got = {k: raw.get(k) for k in SAMPLE_FIELDS}
        item = str(got["item"])
        k = {f: (key.get(item) or {}).get(f) for f in KEY_FIELDS}
        a, card_a = _side(store, str(k["page_a_id"] or ""), got["page_a"])
        b, card_b = _side(store, str(k["page_b_id"] or ""), got["page_b"])
        on = [str(a["id"]), str(b["id"])] if k["source"] == "shared" else [str(a["id"])]
        grounds = [{"token": "g1", "ref": f"sample:{item}", "on": on, "rollup": False,
                    "text": " ".join(str(got["ground"] or "").split())[
                        :page_links.GROUND_CHARS]}]
        verdict = await C.judge_pair(store, gw, a, b, [], card_a=card_a, card_b=card_b,
                                     grounds=grounds, session=SESSION,
                                     deadline_s=deadline_s)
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
    ap.add_argument("--deadline", type=float, default=C.DEADLINE_S,
                    help="seconds a call (default %(default)s)")
    args = ap.parse_args(argv)
    from brain.store import Store

    sample = json.loads(Path(args.sample).read_text())
    key = json.loads(Path(args.key).read_text())
    gw = C.gateway_from(args)
    with Store.open_read_only(args.db) as store:
        rows, ms = asyncio.run(replay(store, gw, sample, key, deadline_s=args.deadline))
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))
    ms.sort()
    print(json.dumps({"calls": len(ms), "median_ms": round(ms[len(ms) // 2], 1) if ms else None}),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
