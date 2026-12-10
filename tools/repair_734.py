#!/usr/bin/env python3
"""Brief 734 (5): what the page review unfiled as another named subject's is
re-filed there.

personality.md 7.2 (560): "A row the writer rules is not about the page is
unfiled and re-filed under the subject it names." Before 734 a ruling with no
`belongs_to` re-filed nothing, and a subject with no entry could not be
minted, so the review's "About identifying Jon Funk." (11-28, 11-29) left the
three Funk findings filed nowhere. 734 (1) re-files at the ruling
(`page_cards.refile_ruled`); this offers the rulings already made through
that same route.

WHAT IT OFFERS: every `page.unfiled` row (source `becoming`) at or after
`--since` (default 2026-11-17) that re-filed nowhere (no `to`), whose REASON
names another subject (`page_cards.ruled_subject`, as the ruling reads it
now), and whose row's standing, from its own `page.filed` row on that page,
is told, found or seen. A thought or heard row is not offered. Each goes
through `page_cards.refile_ruled`: found or minted under the usual refusal
(a person as `person:<name>`), filed there as a candidate, the two pages held
apart. A row already on the page its reason names is left (a second run
offers nothing).

DRY RUN IS THE DEFAULT and opens the store read-only (`Store.open_read_only`,
a `mode=ro` URI): it prints the count, every row with where it would go, the
pages it would START by name, and beside each the existing pages whose name
is contained in it, contains it, or is near it (information for 735's merge:
the repair starts them all). It also lists what the next `pages` night would
start by key from 734 (2) and (3), which this tool does not write.

`--apply --expect R,P` (rows re-filed, pages started, from the dry run)
re-reads, refuses unless both equal the dry run's, makes the filings by their
own writers (each a `page.filed` and, per pair, a `page.apart` row: the series
is the truth), then writes ONE ledger row (`page.repair_734`, source
`becoming`) naming the rows that moved (BRIEF 763 (9)); an unfiling an earlier
row named is not offered again. NOTHING IS DELETED.

USAGE
    tools/repair_734.py [--db PATH] [--since ISO] [--apply --expect R,P]
"""

from __future__ import annotations

import argparse
import copy
import difflib
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "page.repair_734"
WRITER = "tools.repair_734"
SINCE = "2026-11-17T00:00:00Z"
#: Planning's word is needed before an apply that starts more pages than this.
PAGES_WORD = 20
#: A word of an existing page's name this near a word of the new one's lists it.
NEAR_WORD = 0.85


def _iso(wall: float) -> str:
    import datetime as _dt
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"))


def offered(store: Any, since: str = SINCE) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """The unfilings to offer, oldest first, and why the rest are not."""
    from mind import page_cards, pages

    rows = pages.series(store)
    filed: dict[tuple[str, str], Mapping[str, Any]] = {}
    for row in rows:
        if row.get("event") == pages.EV_FILED:
            filed[(str(row.get("page")), str(row.get("ref")))] = row
    held, _out = pages.membership(rows)
    out: list[dict[str, Any]] = []
    passed = {"before_since": 0, "already_refiled": 0, "names_none": 0, "not_minting": 0,
              "no_filed_row": 0}
    seen: set[tuple[str, str]] = set()
    for row in rows:
        if row.get("event") != pages.EV_UNFILED:
            continue
        if str(row.get("ts") or "") < since:
            passed["before_since"] += 1
            continue
        if row.get("to"):
            passed["already_refiled"] += 1
            continue
        page, ref, why = str(row.get("page")), str(row.get("ref")), str(row.get("why") or "")
        name, person = page_cards.ruled_subject({"reason": why})
        if not name:
            passed["names_none"] += 1
            continue
        was = filed.get((page, ref))
        if was is None:
            passed["no_filed_row"] += 1
            continue
        standing = str(was.get("standing") or pages.THOUGHT)
        if standing not in pages.MINTING:
            passed["not_minting"] += 1
            continue
        if (page, ref) in seen:
            continue
        seen.add((page, ref))
        out.append({"ledger": row.get("_id"), "page": page, "ref": ref, "why": why,
                    "name": name, "person": person, "kind": str(was.get("kind") or ""),
                    "standing": standing, "of": was.get("of") or was.get("ts"),
                    "text": str(was.get("text") or ""), "_held": held})
    return out, passed


def _names(entry: Mapping[str, Any]) -> list[str]:
    from mind import interests

    return [str(entry.get("topic") or ""),
            *(str(n) for n in (entry.get(interests.NAMES_FIELD) or ()) if isinstance(n, str))]


_SMALL = frozenset({"a", "an", "and", "his", "her", "in", "is", "my", "of", "on", "the", "to"})


def _words(text: str) -> frozenset[str]:
    import re

    return frozenset(w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _SMALL)


def near_names(state: Mapping[str, Any], name: str) -> list[dict[str, str]]:
    """Existing live entries whose name is contained in `name`, contains it,
    or has a word near one of its words. Information only (735 decides)."""
    from mind import interests

    mine = _words(name)
    if not mine:
        return []
    out = []
    for entry in interests.entries(state, status=None):
        if entry.get(interests.MERGED_INTO_FIELD):
            continue
        for other in _names(entry):
            theirs = _words(other)
            if not other or not theirs:
                continue
            how = ""
            if theirs <= mine or mine <= theirs:
                how = "contained"
            elif any(difflib.SequenceMatcher(None, a, b).ratio() >= NEAR_WORD
                     for a in mine for b in theirs):
                how = "near"
            if how:
                out.append({"id": str(entry.get(interests.ID_FIELD) or ""), "name": other,
                            "kind": interests.kind_of(entry), "how": how})
                break
    return out


def repaired(store: Any) -> set[int]:
    """The `page.unfiled` rows (their ledger ids) an earlier repair row named."""
    from mind import pages

    out: set[int] = set()
    for r in store.query("ledger", where={"source": pages.LEDGER_SOURCE, "event": EVENT},
                         order="id"):
        body = r.get("json")
        if not isinstance(body, dict) or body.get("event") != EVENT:
            continue
        for row in body.get("rows") or ():
            if isinstance(row, list) and row and isinstance(row[0], int):
                out.add(int(row[0]))
    return out


def plan(store: Any, since: str = SINCE) -> dict[str, Any]:
    """What `--apply` would do, written nowhere."""
    from mind import interests, pages
    from mind import subject as _subject

    state = copy.deepcopy(interests.load(store))
    interests.assign_ids(state)
    forgotten = pages.forgotten_ids(store)
    lex = _subject.lexicon(store, interests_state=state)
    rows, passed = offered(store, since)
    #: BRIEF 763 (9): an unfiling an earlier repair row named is not offered.
    done = repaired(store)
    passed["repaired_before"] = sum(1 for r in rows if r["ledger"] in done)
    rows = [r for r in rows if r["ledger"] not in done]
    #: A row naming a person goes first, so a later row naming the same name
    #: without the cue files under the person it started (as `apply_reply`
    #: moves its minting rows first).
    rows.sort(key=lambda r: not r["person"])
    started: dict[str, dict[str, Any]] = {}
    moves, refused = [], []
    planned: set[tuple[str, str]] = set()
    for r in rows:
        held = r.pop("_held")
        kind = interests.KIND_PERSON if r["person"] else interests.KIND_SUBJECT
        entry = pages.resolve_entry(state, subject=r["name"], lexicon=lex)
        #: One name, one page, person or not: `resolve_entry` finds a person
        #: page by the name's slug first.
        key = pages.person_id(r["name"])
        target = str((entry or {}).get(interests.ID_FIELD) or "")
        if not target and key in started:
            target = started[key]["id"]
        if target == r["page"]:
            refused.append({**r, "why_not": "its reason names the page it left"})
            continue
        if not target:
            why = pages.mint_refusal(store, r["name"], kind=kind, standing=r["standing"],
                                     forgotten=forgotten)
            if why:
                refused.append({**r, "why_not": why})
                continue
            target = pages.person_id(r["name"]) if r["person"] else interests.new_id(
                state, r["name"])
            started[key] = {"id": target, "name": r["name"],
                            "kind": "person:" + r["name"] if r["person"] else r["name"],
                            "near": near_names(state, r["name"])}
        if r["ref"] in held.get(target, {}) or (target, r["ref"]) in planned:
            passed["already_there"] = passed.get("already_there", 0) + 1
            continue
        planned.add((target, r["ref"]))
        moves.append({**r, "to": target})
    nightly = nightly_starts(store, state, lex, forgotten)
    return {"since": since, "counts": [len(moves), len(started)],
            "pages_to_start": sorted(started.values(), key=lambda s: s["name"].lower()),
            "over_twenty": len(started) > PAGES_WORD, "moves": moves, "refused": refused,
            "not_offered": passed, "next_night_starts": nightly}


def nightly_starts(store: Any, state: Mapping[str, Any], lex: Any,
                   forgotten: set[str]) -> list[dict[str, Any]]:
    """Information: the pages the next `pages` night would start by key
    (734 (2), (3) and every older route), read only."""
    from mind import pages

    day = time.strftime("%Y-%m-%d", time.gmtime())
    filings, _w = pages.collect_keyed(store, state, day=day)
    out: dict[str, dict[str, Any]] = {}
    for f in filings:
        if not (f["may_mint"] and f["standing"] in pages.MINTING):
            continue
        if pages.resolve_entry(state, pid=f["pid"], subject=f["subject"], lexicon=lex):
            continue
        if pages.mint_refusal(store, f["name"], kind=f["page_kind"], standing=f["standing"],
                              forgotten=forgotten):
            continue
        got = out.setdefault(f["pid"] or f["name"].lower(), {
            "name": f["name"], "kind": f["page_kind"], "refs": [],
            "near": near_names(state, f["name"])})
        got["refs"].append(f["ref"])
    return sorted(out.values(), key=lambda s: s["name"].lower())


def apply(store: Any, *, since: str = SINCE, expect: tuple[int, int] | None = None,
          dry: Mapping[str, Any] | None = None, now: float | None = None) -> dict[str, Any]:
    """Each re-filing through `page_cards.refile_ruled`, then the ledger row
    naming the ones that moved (BRIEF 763 (9))."""
    from mind import interests, page_cards, pages
    from mind import subject as _subject

    now = time.time() if now is None else float(now)
    p = plan(store, since)
    if dry is not None and p["counts"] != list(dry["counts"]):
        raise SystemExit(f"refused: the store now gives {p['counts']} (rows, pages), "
                         f"the dry run read {list(dry['counts'])}")
    if expect is not None and p["counts"] != list(expect):
        raise SystemExit(f"refused: the store gives {p['counts']} (rows, pages), "
                         f"--expect said {list(expect)}")
    if not p["moves"]:
        return {"written": False, **p}
    state = interests.load(store)
    forgotten = pages.forgotten_ids(store)
    ops: list[Any] = []
    done = []
    rows: list[list[Any]] = []
    for m in p["moves"]:
        page = pages.load_page(store, m["page"]) or pages.empty_page(m["page"])
        member = {"ref": m["ref"], "kind": m["kind"], "standing": m["standing"],
                  "at": m["of"], "text": m["text"]}
        lex = _subject.lexicon(store, interests_state=state)
        to, moved, _changed = page_cards.refile_ruled(
            store, state, page, member, {"reason": m["why"]}, now=now, forgotten=forgotten,
            lexicon=lex, ops=ops, by_meaning=False)
        if moved is not None:
            pages.save_page(store, moved, now=now)
        done.append([m["ref"], to, moved is not None])
        if moved is not None:
            rows.append([m["ledger"], m["page"], m["ref"], to or m["to"]])
    interests.save_reapplied(store, state, ops, now=now)
    if not rows:
        return {"written": False, "done": done, **p}
    started = {s["id"]: s for s in p["pages_to_start"]}
    by = store.append("ledger", {"source": pages.LEDGER_SOURCE, "json": {
        "event": EVENT, "brief": "734", "at": round(now, 3), "ts": _iso(now),
        "since": since, "counts": [len(rows), len({r[3] for r in rows} & set(started))],
        "offered": p["counts"], "rows": rows,
        "pages_started": [started[t]["kind"] for t in dict.fromkeys(r[3] for r in rows)
                          if t in started],
        "why": "560: a row the review rules is about another named subject is "
               "re-filed under it; before 734 a ruling with no belongs_to re-filed "
               "nothing"}}, writer=WRITER)
    return {"written": True, "ledger": by, "done": done, **p}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--since", default=SINCE)
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="R,P from the dry run; required to apply")
    args = ap.parse_args(argv)
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        dry = plan(store, args.since)
    if not args.apply:
        print(json.dumps({"dry_run": True, **dry}, indent=1, ensure_ascii=False, default=str))
        return 0
    if not args.expect:
        print("refused: --apply needs --expect R,P from the dry run", file=sys.stderr)
        return 2
    expect = tuple(int(x) for x in args.expect.split(","))
    with Store.open(args.db) as store:
        out = apply(store, since=args.since, expect=(expect[0], expect[1]), dry=dry)
    print(json.dumps({"dry_run": False, **out}, indent=1, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
