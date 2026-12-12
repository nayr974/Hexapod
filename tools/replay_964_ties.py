#!/usr/bin/env python3
"""Brief 964 step 1: a code-only tie for each page merge, NO MODEL CALL.

For EACH live `page.merged` row (ledger source 'becoming', written by
`mind.page_same.merge` on a Tier A same) the two pages are read AS THEY STOOD
AT THE MERGE, and for each marked pair of 950 (`--key`: `{item: {a_id,
b_id}}`, only `a_id` and `b_id` are read) as they stand now, and three
numbers are computed in code:

  (i)   NAME NEARNESS: `page_same.how_near` over every name each page goes
        by, aliases included ("contained", "near" or ""; the 0.85
        `near_word` / `NEAR_NAME` measure), and `page_same.name_alike`, the
        best ratio of any two of the names;
  (ii)  SHARED ROWS: refs that are members of both pages, as a count and as
        a share of the SMALLER page's members;
  (iii) CARD NEARNESS: the cosine of the two pages' STORED card vectors
        (`mind.page_vector.<id>`, bge-small 384); each side's `card_at`
        is printed so a vector written after the merge can be told apart.
        A page with no stored vector gives `cosine: null`.

AT THE MERGE: the `page.merged` row's `before` keeps names, evidence and
charge but no members, so each page's members are rebuilt from the
`page.filed` / `page.kept` / `page.unfiled` rows BEFORE the merge row
(`pages.membership`, the pass's own fold). The kept page's names are its
entry's names then (`before.keep.names`, `before.keep_page.names`) with its
page name and topic as now; the gone page's are the row's `name` and the
names the merge added (`names`).

A live merge also carries the judge's verdict (its `page.judged` row,
`judged` on the merge row) and the first 200 chars of its reason, and
`repeat`: how many merges of this same pair came before it.

READ-ONLY: the store is opened by `Store.open_read_only`; nothing is written,
no embedder or engine is loaded.

USAGE
    tools/replay_964_ties.py --out OUT.json [--key KEY.json] [--db PATH]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
REASON_CHARS = 200
KEY_FIELDS = ("a_id", "b_id")


# ------------------------------------------------------------------- pure


def name_nearness(a_names: Sequence[str], b_names: Sequence[str]) -> dict[str, Any]:
    """(i): `how_near` ("contained" / "near" / "") and `name_alike` over
    every name of each page. Pure."""
    from mind import page_same

    return {"name_how": page_same.how_near(a_names, b_names),
            "name_alike": page_same.name_alike(a_names, b_names)}


def shared_rows(a_refs: Iterable[str], b_refs: Iterable[str]) -> dict[str, Any]:
    """(ii): refs on both pages, as a count and as a share of the SMALLER
    page's members (0.0 when either page holds none). Pure."""
    a, b = {str(r) for r in a_refs}, {str(r) for r in b_refs}
    both = a & b
    smaller = min(len(a), len(b))
    return {"shared": len(both), "shared_share": round(len(both) / smaller, 4) if smaller else 0.0,
            "members_a": len(a), "members_b": len(b)}


def cosine(u: Sequence[float] | None, v: Sequence[float] | None) -> float | None:
    """(iii): the cosine of two vectors, None when either is missing, empty,
    of another width or all zero. Pure."""
    if not u or not v or len(u) != len(v):
        return None
    dot = sum(float(x) * float(y) for x, y in zip(u, v, strict=True))
    nu = math.sqrt(sum(float(x) * float(x) for x in u))
    nv = math.sqrt(sum(float(y) * float(y) for y in v))
    if not nu or not nv:
        return None
    return round(dot / (nu * nv), 4)


def members_at(rows: Sequence[Mapping[str, Any]], pid: str, before_id: int) -> set[str]:
    """The refs `pid` held just before ledger row `before_id`: the member
    rows (oldest first, each with its `_id`) folded by the pass's own
    `pages.membership`, only those before the row. Pure."""
    from mind import pages

    held, _unfiled = pages.membership(
        r for r in rows if str(r.get("page") or "") == pid and int(r.get("_id") or 0) < before_id)
    return set((held.get(pid) or {}).keys())


def unique_names(*groups: Iterable[object]) -> list[str]:
    """The names, in order, once each (case ignored), blanks dropped. Pure."""
    out: list[str] = []
    for group in groups:
        for n in group:
            text = " ".join(str(n or "").split())
            if text and text.lower() not in [o.lower() for o in out]:
                out.append(text)
    return out


def merge_names(row: Mapping[str, Any], keep_page: Mapping[str, Any] | None,
                keep_entry: Mapping[str, Any] | None) -> tuple[list[str], list[str]]:
    """`(keep names, gone names)` as they stood at a `page.merged` row:
    the keeper's entry names before (`before.keep.names`,
    `before.keep_page.names`) with its page name and topic, and the gone
    page's `name` with the names the merge added. Pure."""
    before = row.get("before") or {}
    keep_id = str(row.get("keep") or "")
    keep = unique_names(
        [(keep_page or {}).get("name"), (keep_entry or {}).get("topic")],
        (before.get("keep") or {}).get("names") or (),
        (before.get("keep_page") or {}).get("names") or ())
    gone = unique_names([row.get("name")], row.get("names") or ())
    return keep or [keep_id], gone or [str(row.get("gone") or "")]


def tie(a_names: Sequence[str], b_names: Sequence[str], a_refs: Iterable[str],
        b_refs: Iterable[str], va: Sequence[float] | None,
        vb: Sequence[float] | None) -> dict[str, Any]:
    """The three numbers for one pair. Pure."""
    return {**name_nearness(a_names, b_names), **shared_rows(a_refs, b_refs),
            "cosine": cosine(va, vb)}


# -------------------------------------------------------------- the store


def _vector(store: Any, pid: str) -> tuple[list[float] | None, str]:
    from mind import pages

    got = store.get("state", pages.vector_key(pid))
    payload = (got or {}).get("json")
    if not isinstance(payload, Mapping):
        return None, ""
    vec = payload.get("vector")
    return ([float(x) for x in vec] if isinstance(vec, list) and vec else None,
            str(payload.get("card_at") or ""))


def _ledger(store: Any, row_id: int) -> dict[str, Any] | None:
    rows = store.query("ledger", where={"id": int(row_id)}, limit=1)
    payload = rows[0].get("json") if rows else None
    return dict(payload) if isinstance(payload, Mapping) else None


def replay(store: Any, key: Mapping[str, Mapping[str, Any]] | None = None
           ) -> list[dict[str, Any]]:
    """One item per live merge (ledger order), then one per key item."""
    from mind import interests, page_same, pages

    state = interests.load(store)
    member_rows = pages.series(store, pages.MEMBER_EVENTS)
    out: list[dict[str, Any]] = []
    seen_pairs: dict[str, int] = {}
    for row in pages.series(store, (page_same.EV_MERGED,)):
        mid = int(row.get("_id") or 0)
        keep_id, gone_id = str(row.get("keep") or ""), str(row.get("gone") or "")
        pk = page_same.pair_key(keep_id, gone_id)
        repeat = seen_pairs.get(pk, 0)
        seen_pairs[pk] = repeat + 1
        keep_names, gone_names = merge_names(row, pages.load_page(store, keep_id),
                                             interests.by_id(state, keep_id))
        va, ca = _vector(store, keep_id)
        vb, cb = _vector(store, gone_id)
        judged = _ledger(store, int(row["judged"])) if row.get("judged") else None
        out.append({
            "kind": "merge", "id": mid, "a": keep_id, "b": gone_id,
            "a_name": keep_names[0], "b_name": gone_names[0],
            "a_names": keep_names, "b_names": gone_names,
            "date": str(row.get("ts") or ""), "repeat": repeat,
            **tie(keep_names, gone_names, members_at(member_rows, keep_id, mid),
                  members_at(member_rows, gone_id, mid), va, vb),
            "card_at_a": ca, "card_at_b": cb,
            "judged": row.get("judged"),
            "verdict": (judged or {}).get("verdict"),
            "said": (judged or {}).get("said"),
            "ties": (judged or {}).get("ties"),
            "reason": str((judged or {}).get("reason") or "")[:REASON_CHARS]})
    for item, raw in (key or {}).items():
        a_id, b_id = (str((raw or {}).get(f) or "") for f in KEY_FIELDS)
        pa, pb = pages.load_page(store, a_id), pages.load_page(store, b_id)
        na = page_same.names_of(pa or {"name": a_id}, interests.by_id(state, a_id))
        nb = page_same.names_of(pb or {"name": b_id}, interests.by_id(state, b_id))
        va, ca = _vector(store, a_id)
        vb, cb = _vector(store, b_id)
        out.append({
            "kind": "marked", "id": str(item), "a": a_id, "b": b_id,
            "a_name": (na or [a_id])[0], "b_name": (nb or [b_id])[0],
            "a_names": na, "b_names": nb, "date": "",
            "a_missing": pa is None, "b_missing": pb is None,
            **tie(na, nb, {str(m["ref"]) for m in pages.members(pa or {})},
                  {str(m["ref"]) for m in pages.members(pb or {})}, va, vb),
            "card_at_a": ca, "card_at_b": cb})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--key", default="", help="950's key.json ({item: {a_id, b_id}})")
    ap.add_argument("--db", default=str(DB))
    args = ap.parse_args(argv)
    from brain.store import Store

    key = json.loads(Path(args.key).read_text()) if args.key else None
    with Store.open_read_only(args.db) as store:
        rows = replay(store, key)
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    merges = [r for r in rows if r["kind"] == "merge"]
    print(json.dumps({"merges": len(merges), "repeats": sum(1 for r in merges if r["repeat"]),
                      "marked": len(rows) - len(merges), "out": args.out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
