#!/usr/bin/env python3
"""Brief 972: the stored cards code cut mid-sentence, counted, then made due.

personality.md section 7, audit row 7.2. Until 972 the card writer's reply
was HARD-CUT by code (`mind/page_cards.py`: the gist at `GIST_WORDS` words,
the summary at `SUMMARY_WORDS`, every line at `LINE_CHARS` characters), so a
stored card can end mid-sentence ("... which Ryan is warming up to but has").
The uncut replies are gone; the ordinary nightly pass, now keeping text whole
to its guard, writes such a card again once its page is due.

THE PAGES: every LIVE carded page (carded, not forgotten, not merged away)
whose gist is exactly `GIST_WORDS` words with no end mark (. ! ? and any
closing quote), or whose summary is exactly `SUMMARY_WORDS` words, or with
any known, missing or unsure line of exactly `LINE_CHARS` characters: the
shapes the old cut leaves. No model call.

--dry (the default): the count, and ten of them by page name, each with what
    matched. The store is opened READ-ONLY; nothing is written.

--apply --expect N: REFUSED while `brain.service` is active (`systemctl
    --user is-active`: the brain holds the page rows) and REFUSED unless
    exactly N pages are found. Each is marked DUE (`dirty`, the mark a page
    that gained a member carries, so `page_cards.wants_card` picks it) with
    one jump on the row saying why; the ordinary nightly pass re-cuts it, with
    no extra batch. A page the cite check refused on its members
    (`refused_unchanged`) is not made due by `dirty`; the dry run lists such
    pages as `blocked` and the apply leaves them so. No row is deleted.

USAGE
    tools/catch_up_972_cut_cards.py [--dry] [--db PATH]
    tools/catch_up_972_cut_cards.py --apply --expect N [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"
SHOWN = 10
WHY = "972: a card text cut in code at its asked size, written again whole"
_END = re.compile(r"[.!?][\"'’”)\]]*$")


def _flat(text: object) -> str:
    return " ".join(str(text or "").split())


def matched(page: Mapping[str, Any]) -> list[str]:
    """What on this page's stored card has the old cut's shape. Pure."""
    from mind import page_cards as PC

    out = []
    gist = _flat(page.get("gist"))
    if gist and len(gist.split()) == PC.GIST_WORDS and not _END.search(gist):
        out.append(f"gist at {PC.GIST_WORDS} words, no end mark")
    if len(_flat(page.get("summary")).split()) == PC.SUMMARY_WORDS:
        out.append(f"summary at {PC.SUMMARY_WORDS} words")
    lines = [("known", k.get("text")) for k in page.get("known") or ()
             if isinstance(k, Mapping)]
    lines += [("missing", m) for m in page.get("missing") or ()]
    lines += [("unsure", u.get("text")) for u in page.get("unsure") or ()
              if isinstance(u, Mapping)]
    for member, text in lines:
        if len(str(text or "")) == PC.LINE_CHARS:
            out.append(f"a {member} line at {PC.LINE_CHARS} characters")
    return out


def found(store: Any) -> list[dict[str, Any]]:
    """The pages to make due (see the module doc), by id, each `{page, name,
    matched, blocked}`. Reads only."""
    from mind import page_cards as PC
    from mind import pages

    out = []
    for page in pages.all_pages(store):
        if page.get("forgotten") or page.get("merged_into") or not PC.has_card(page):
            continue
        why = matched(page)
        if why:
            out.append({"page": str(page.get("id") or ""), "name": page.get("name"),
                        "matched": why, "blocked": PC.refused_unchanged(page)})
    return out


def report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"count": len(rows), "blocked": sum(1 for r in rows if r["blocked"]),
            "shown": [{"name": r["name"], "page": r["page"], "matched": r["matched"]}
                      for r in rows[:SHOWN]]}


def dry(db: str) -> dict[str, Any]:
    from brain.store import Store

    with Store.open_read_only(db) as store:
        return report(found(store))


def brain_active() -> str:
    """`systemctl --user is-active brain.service`'s word."""
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def mark_all(store: Any, *, expect: int, now: float) -> dict[str, Any]:
    """Mark every page `found` finds DUE, REFUSED unless there are exactly
    `expect`. Returns the ids marked and those left blocked."""
    from mind import page_cards as PC
    from mind import pages

    rows = found(store)
    if len(rows) != expect:
        raise SystemExit(f"refused: {len(rows)} pages found, --expect {expect}")
    marked, blocked = [], []
    for row in rows:
        page = pages.load_page(store, row["page"])
        if page is None:
            continue
        if row["blocked"]:
            blocked.append(row["page"])
            continue
        page["dirty"] = True
        PC.jump(page, WHY, now=now, weight=0.0)
        pages.save_page(store, page, now=now)
        if PC.wants_card(pages.load_page(store, row["page"]) or {}, now):
            marked.append(row["page"])
    if len(marked) + len(blocked) != expect:
        raise SystemExit(f"stopped: {len(marked)} marked and {len(blocked)} blocked "
                         f"of {expect}: {marked}")
    return {"marked": marked, "blocked": blocked}


def apply(db: str, *, expect: int, now: float) -> dict[str, Any]:
    from brain.store import Store

    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the page rows")
    with Store.open(db) as store:
        return mark_all(store, expect=expect, now=now)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry", action="store_true", help="count only (the default)")
    mode.add_argument("--apply", action="store_true")
    ap.add_argument("--expect", type=int, default=None)
    ap.add_argument("--db", default=str(DB))
    args = ap.parse_args(argv)
    if args.apply:
        if args.expect is None:
            ap.error("--apply needs --expect N (the dry run's count)")
        out = apply(args.db, expect=args.expect, now=time.time())
    else:
        out = dry(args.db)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
