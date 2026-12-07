"""863b2 proof report (uncollected): reads `plan.json` (written by proof.py)
and the streamed rows, prints the samples, the table, the cost, the eligible
pages and the fifteen cases.

    python bench/863b2/report.py WORKDIR/plan.json ROWS.jsonl [SEED [OLD_PLAN]]

SEED (default 863) draws the filed sample; with OLD_PLAN the nowhere sample is
the SAME 50 reads OLD_PLAN's `random.Random(8634)` drew, shown with today's verdict.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict

TABLE = ["slay-the-spire", "magic-the-gathering", "bc-conservation-officer-complaints-system",
         "mouse-charger-led", "coldplay", "engage-with-the-unboxed-star-trek-mtg-starter-se",
         "headphones-wired-vs-wireless", "code-review", "voice-model-precision",
         "feature-testing"]
CASES = ["Hypnagogia", "office staff work location", "hoverboard self-balancing",
         "Phone-Controlled Wheels", "butter", "Time-of-Day", "John Funk",
         "Customizable Card Game", "Rune", "Slide this fire", "Sets | Magic",
         "WCAG 2.2", "Slay the Spire Board Game Rules", "Italian racial laws",
         "Yekatit 12"]


def line(read: dict) -> str:
    return f"{read['ref']:17} Q: {read['query'][:110]} | T: {read['title'][:80]}"


def main(plan_path: str, rows_path: str, seed: int = 863, old: str = "") -> None:
    plan = json.load(open(plan_path))
    names = plan["names"]
    cards = {}
    for raw in open(rows_path):
        item = json.loads(raw)
        if item["t"] == "state" and item["key"].startswith("mind.page."):
            page = item["json"]
            cards[str(page["id"])] = " ".join(str(page.get("summary") or page.get("gist")
                                                  or "").split())[:140]
    filings, nowhere, failed = plan["filings"], plan["nowhere"], plan["failed"]
    total = len(filings) + len(nowhere) + len(failed)
    print(f"reads judged {total} (to {plan['upto']}): filed {len(filings)}, nowhere "
          f"{len(nowhere)}, failed {len(failed)}; calls {plan['calls']}, median "
          f"{plan['median_ms']} ms")
    ms = sorted(plan["ms"])
    if ms:
        print(f"ms p10 {ms[len(ms) // 10]:.0f} p50 {ms[len(ms) // 2]:.0f} "
              f"p90 {ms[9 * len(ms) // 10]:.0f} max {ms[-1]:.0f}")
    days = Counter(f["read"]["of"][:10] for f in [*filings, *nowhere, *failed])
    per = sorted(days.values())
    print(f"reads per UTC day over {len(days)} days: median {per[len(per) // 2]}, max "
          f"{per[-1]} (one call each at the night's leg)")
    by_page = Counter(f["page"] for f in filings)
    print(f"\nfiled on {len(by_page)} pages:")
    for pid, n in by_page.most_common():
        print(f"  {n:4}  {pid}")
    print("\n== THE TEN TABLE PAGES ==")
    per_page = defaultdict(list)
    for f in filings:
        per_page[f["page"]].append(f["read"])
    for pid in TABLE:
        got = per_page.get(pid, [])
        print(f"{pid} ({names.get(pid, '?')}): {len(got)}")
        for read in got[:6]:
            print(f"     {line(read)}")
    print(f"\n== SAMPLE: random.Random({seed}).sample(filed, 100) ==")
    for k, f in enumerate(random.Random(seed).sample(filings, min(100, len(filings))), 1):
        print(f"{k:3} {line(f['read'])}\n      -> {f['page']} :: {cards.get(f['page'], '')[:120]}")
    if old:
        was = json.load(open(old))["nowhere"]
        now = {f["read"]["ref"]: f"FILED {f['page']}" for f in filings}
        now.update({f["read"]["ref"]: "NOWHERE" for f in nowhere})
        print("\n== THE SAME NOWHERE SAMPLE (old plan's random.Random(8634), 50), today ==")
        for k, f in enumerate(random.Random(8634).sample(was, min(50, len(was))), 1):
            ref = f["read"]["ref"]
            print(f"{k:3} {line(f['read'])}\n      {now.get(ref, 'FAILED')}  cands "
                  f"{plan['candidates'].get(ref)}")
    else:
        print("\n== SAMPLE: random.Random(8634).sample(nowhere, 50) ==")
        for k, f in enumerate(random.Random(8634).sample(nowhere, min(50, len(nowhere))), 1):
            print(f"{k:3} {line(f['read'])}\n      cands {f['candidates']}")
    print("\n== THE FIFTEEN CASES (live verdict) ==")
    every = [(f["read"], f"FILED {f['page']}", plan["candidates"].get(f["read"]["ref"]))
             for f in filings]
    every += [(f["read"], "NOWHERE", f["candidates"]) for f in nowhere]
    every += [(f["read"], f"FAILED {f['why']}", None) for f in failed]
    for case in CASES:
        hits = [x for x in every if case.lower() in (x[0]["query"] + " " + x[0]["title"]).lower()]
        print(f"[{case}] {len(hits)} read(s)")
        for read, verdict, cands in hits[:4]:
            print(f"     {line(read)}\n        {verdict}  cands {cands}")
    print(f"\neligible before {len(plan['eligible_before'])}: {plan['eligible_before']}")
    print(f"eligible after {len(plan['eligible_after'])}: {plan['eligible_after']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 863,
         sys.argv[4] if len(sys.argv) > 4 else "")
