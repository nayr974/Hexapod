"""BRIEF 868: THE BAR'S ARM (uncollected: `.py` under `bench/` is never run
by pytest). Read-only.

Usage (from a checkout with 868, on the box that holds the store):

    PYTHONPATH=brain/src:mind/src:body/src:perception/src \\
      python bench/868/arm.py draws.jsonl [--store PATH] [--reps N]

`draws.jsonl`: one `{"turn": <turn id>, "his": <his words>, "page": <page id
the words drew>}` per line (any other member, e.g. a mark, is printed back).

What it does, as the brain does it:

* THE STORE: `Store.open_read_only` only (a `mode=ro` URI; no migration, no
  lock, no write). Default path `~/.local/share/hexapod/hexapod.db`.
* THE PAGES: `prelude.pages_rows` (the page rows, their names, the lexicon
  and, 868, each page's own vector by one key-range read) into
  `blocks.pages_on_turn(pages, names, vectors)`: the list the assembler holds.
* HIS TURN'S VECTOR: `ModelGateway.embed([query], query=True, priority=0)`,
  the warm route's own call (`MemoryLegs`), over bge-small in process
  (`BgeSmallEmbedder`). The gateway has NO ledger (nothing is written) and
  an httpx transport that refuses every request (no engine is reachable);
  its consumer tag is this bench's own, `bench.868.arm`. The query is his
  words cut as `late_context._query` cuts them; a turn under 24 characters
  is searched by the warm route with the thread's subject in front, which
  this arm cannot read, so it embeds his words alone and marks it `short`.
* THE CHECK: `blocks.match_page_on_turn(entries, his, lexicon, vector)`.
  Printed per draw: the word matcher's nominee, whether it rests on one word
  of a longer name (`thin`), the similarity to the drawn page, and KEPT or
  DROPPED (and why).
* THE ADDED COST, per turn, p50/p95 over `--reps` repeats each: (a) `added`
  = the vector lookup the assembler makes (`MemoryLegs.vector_for`, a dict
  read, on a legs object holding this turn's vector) plus the meaning check
  of every one-word nominee (`page_nearness`); (b) `matcher` = the whole new
  `match_page_on_turn` with the vector, an upper bound on what 868 adds.
  BOTH EXCLUDE THE TURN'S EMBED: the warm route already makes it on every
  turn it searches (`MemoryLegs.__call__`), so 868 adds no embed. The embed
  itself is printed apart (`embed`) for reference.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

CONSUMER = "bench.868.arm"
DEFAULT_STORE = Path.home() / ".local/share/hexapod/hexapod.db"


def _gateway():
    import httpx
    from brain.gateway.embed import BgeSmallEmbedder
    from brain.gateway.gateway import ModelGateway
    from brain.gateway.types import GatewayConfig, TierConfig

    def refuse(request):  # no engine call can leave this process
        raise httpx.ConnectError("bench 868: no engine call", request=request)

    tier = TierConfig(base_url="http://127.0.0.1:9/v1", served_model_name="none")
    embedder = BgeSmallEmbedder()
    if not embedder.available():
        raise SystemExit("no bge-small snapshot on this box")
    embedder.load()
    return ModelGateway(GatewayConfig(a=tier, b=tier), ledger=None,
                        transport=httpx.MockTransport(refuse), embedder=embedder)


def _pct(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("draws")
    ap.add_argument("--store", default=str(DEFAULT_STORE))
    ap.add_argument("--reps", type=int, default=200)
    args = ap.parse_args()

    from brain.context import blocks
    from brain.context.prelude import pages_rows
    from brain.context.warm_memory import MemoryLegs, short
    from brain.store import Store
    from brain.turn.late_context import _query

    from mind import subject

    draws = [json.loads(x) for x in Path(args.draws).read_text().splitlines() if x.strip()]
    with Store.open_read_only(args.store) as store:
        t0 = time.perf_counter()
        built = pages_rows(store) or {}
        entries = blocks.pages_on_turn(built.get("pages"), built.get("names"),
                                       built.get("vectors"))
        build_ms = (time.perf_counter() - t0) * 1000.0
    lexicon = built.get("lexicon")
    with_vec = sum(1 for e in entries if e.get("vector") is not None)
    print(f"# pages on turn {len(entries)}, with a vector {with_vec}; built in "
          f"{build_ms:.1f} ms (off the turn, with the prelude); floor "
          f"{blocks.PAGE_NEAR_FLOOR}; consumer {CONSUMER}")
    gateway = _gateway()
    by_id = {str(e["id"]): e for e in entries}

    class _Warm:  # MemoryLegs' own holder for the turn vectors; no store
        store = None

    legs = MemoryLegs(_Warm(), None)
    counts = {"kept": 0, "dropped": 0}
    added_all, matcher_all, embed_all = [], [], []
    print("turn\tverdict\tsim\tthin\tnominee\tdrawn\tshort\this\textra")
    for draw in draws:
        his = str(draw.get("his") or "")
        query = _query(his)
        t0 = time.perf_counter()
        got = await gateway.embed([query], query=True, priority=0, deadline_s=5.0,
                                  tags={"consumer": CONSUMER})
        embed_all.append((time.perf_counter() - t0) * 1000.0)
        legs._keep_vector("bench", query, got[0])
        vector = legs.vector_for("bench", his)
        drawn = str(draw.get("page") or "")
        page = by_id.get(drawn)
        sim = blocks.page_nearness(vector, page.get("vector")) if page else None
        #: The word matcher's nominee as before 868 (no meaning check).
        nominee, thin = None, False
        for e in entries:
            for name in e.get("names") or ():
                found = subject.turn_on(his, name, lexicon=lexicon)
                if found and e["id"] == drawn:
                    nominee = drawn
                    thin = thin or blocks.one_word_of_longer(found, name)
        picked = blocks.match_page_on_turn(entries, his, lexicon=lexicon, vector=vector)
        kept = picked is not None and str(picked["id"]) == drawn
        if kept:
            verdict = "KEPT"
        elif page is None:
            verdict = "DROPPED(page not on turn)"
        elif page.get("vector") is None and thin:
            verdict = "DROPPED(no page vector)"
        elif picked is not None:
            verdict = f"DROPPED(drew {picked['id']})"
        else:
            verdict = "DROPPED(below floor)" if thin else "DROPPED(no word match)"
        counts["kept" if kept else "dropped"] += 1
        thins = []
        for e in entries:
            for name in e.get("names") or ():
                found = subject.turn_on(his, name, lexicon=lexicon)
                if found and blocks.one_word_of_longer(found, name):
                    thins.append(e.get("vector"))
                    break
        added, whole = [], []
        for _ in range(max(1, args.reps)):
            t0 = time.perf_counter()
            v = legs.vector_for("bench", his)
            for pv in thins:
                blocks.page_nearness(v, pv)
            added.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter()
            blocks.match_page_on_turn(entries, his, lexicon=lexicon,
                                      vector=legs.vector_for("bench", his))
            whole.append((time.perf_counter() - t0) * 1000.0)
        added_all.append(statistics.median(added))
        matcher_all.append(statistics.median(whole))
        extra = {k: v for k, v in draw.items() if k not in ("turn", "his", "page")}
        print(f"{draw.get('turn')}\t{verdict}\t"
              f"{'' if sim is None else f'{sim:.4f}'}\t{int(thin)}\t{nominee or ''}\t"
              f"{drawn}\t{int(short(his))}\t{json.dumps(his)}\t"
              f"{json.dumps(extra) if extra else ''}")
    print(f"# draws {len(draws)}: kept {counts['kept']}, dropped {counts['dropped']}")
    for label, values in (("added (lookup + meaning check)", added_all),
                          ("matcher (whole new match_page_on_turn)", matcher_all),
                          ("embed (NOT added: the warm route makes it)", embed_all)):
        print(f"# {label}: p50 {_pct(values, 0.5):.3f} ms, p95 {_pct(values, 0.95):.3f} ms "
              f"(n={len(values)})")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
