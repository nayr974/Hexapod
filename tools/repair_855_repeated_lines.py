#!/usr/bin/env python3
"""Brief 855: the open agenda lines minted again while 697c's check was dead
are merged into the first of them.

personality.md 3.4 (697c: a line already open in other words is not minted
again). From 11-30 until 854 every repeat check passed its deadline, so a
line already open in other words was minted anyway ("the rocket on the
shelf", five ways). 854 stops new ones; this merges what is held.

* THE VECTORS ARE 854's HELD ONES: the `agenda:<key>` rows of
  `memory_vectors`, each taken only while its words' hash matches the open
  item's line now (`brain.mind_loop.line_repeat`); an item with no current
  vector is not judged and is counted (`unheld`). Nothing is embedded here.
* THE ITEMS ARE THE ONES THE CHECK COMPARES (`line_repeat._held_rows`: open,
  not a glance, not merged already).
* A GROUP is every item joined to another by the check's own rule
  (`curiosity.LINE_REPEAT_BAR`, 0.87; BRIEF 854b: the whole lines AND their
  questions without a producer's head, `curiosity.question_of`, both at the
  bar; an item whose line has a head and no held question vector is not
  judged) -- transitively, so five wordings are one group. The OLDEST item
  (its `first_seen`, else `created_at`, else the row's own stamp; the key breaks a tie) is kept.
* THE MERGE IS THE ITEMS' OWN ROUTE (`topics.merge_duplicates`'): each other
  item gains `merged_into` (the kept key), which every reader already treats
  as merged (the agenda drops its item, `agenda.drop_closed_sources`); the
  kept item gains their keys on `merged` and their grounds (`cites`,
  `beat_ids`, `rests_on`) and `details`, each carried once, and a
  `repeats_merged` note per line (key, words, cosine). NOTHING IS DELETED.
  One `agenda.repeats_merged` ledger row (source `route`) names every group.

DRY RUN IS THE DEFAULT and opens the store read-only: each group in words,
the kept line and each merged line with its cosine to the kept one (and the
link that joined it to the group), and N, the items merged away. `--apply
--expect N` re-plans on the writable store and refuses unless both the dry
run's N and `--expect` equal it. `--except KEY` (repeatable) leaves an item
out of every group.

USAGE
    tools/repair_855_repeated_lines.py [--db PATH] [--json] [--except KEY ...] [--apply --expect N]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "agenda.repeats_merged"
WRITER = "tools.repair_855_repeated_lines"
BRIEF = "855"
#: The grounds a merged item's evidence is carried by (lists, unioned).
GROUND_FIELDS = ("cites", "beat_ids", "rests_on")
DETAILS_FIELD = "details"
#: On the kept item: each line merged into it, its words and cosine.
NOTE_FIELD = "repeats_merged"


def _iso(wall: float) -> str:
    from mind.common import iso

    return iso(wall)


def _held(store: Any) -> tuple[dict[str, str], dict[str, Any]]:
    """`({key: line}, {key: unit vector})`: the items the check compares and
    each one's held vector whose hash matches its line now; a prefixed line's
    question under `<key>#question` (854b)."""
    from brain.context.warm_memory import _json_list, _unit_rows, text_hash
    from brain.mind_loop import line_repeat

    rows = line_repeat._held_rows(store)
    sql, params = line_repeat._kept_sql()
    got = store.read_sql(sql, params)
    vectors: dict[str, Any] = {}
    if got and got[0][0] is not None:
        keys, hashes = _json_list(got[0][0]), _json_list(got[0][1])
        units, ok = _unit_rows(got[0][2])
        for i in range(min(len(keys), len(hashes), len(ok))):
            key = str(keys[i])[len(line_repeat.KEY_PREFIX):]
            if ok[i] and key in rows and str(hashes[i]) == text_hash(rows[key]):
                vectors[key] = units[i]
    return rows, vectors


def _age(store: Any, key: str) -> str:
    from mind import residents

    row = residents._raw(store, key) or {}
    for field in ("first_seen", "created_at"):
        if row.get(field):
            return str(row[field])
    got = store.get("state", key) or {}
    return str(got.get("ts") or got.get("updated_at") or "")


def plan(store: Any, *, leave: Sequence[str] = (), embed: Any = None) -> dict[str, Any]:
    """Every group of open lines at or over the bar, oldest kept. Reads only.
    `embed` (`--embed-missing`, a dry run before 854b's keeper has held the
    questions): `texts -> vectors` for what is not held, in this process,
    written nowhere."""
    import numpy as np

    from mind import curiosity

    bar = float(curiosity.LINE_REPEAT_BAR)
    from brain.mind_loop.line_repeat import QUESTION_SUFFIX

    held_rows, vectors = _held(store)
    made = 0
    if embed is not None:
        from brain.context.warm_memory import _unit

        todo = [k for k in held_rows if k not in vectors]
        for k, v in zip(todo, embed([held_rows[k] for k in todo]) if todo else (),
                        strict=True):
            unit = _unit(v)
            if unit is not None:
                vectors[k] = unit
                made += 1
    rows = {k: v for k, v in held_rows.items() if not k.endswith(QUESTION_SUFFIX)}
    skip = {str(k) for k in leave}

    def asked(key: str) -> Any:
        #: 854b: its question's vector; a line with no head is its own.
        if curiosity.question_of(rows[key]) == rows[key]:
            return vectors[key]
        return vectors.get(key + QUESTION_SUFFIX)

    keys = sorted(k for k in rows if k in vectors and k not in skip
                  and asked(k) is not None)
    groups: list[dict[str, Any]] = []
    if keys:
        m = np.vstack([vectors[k] for k in keys])
        q = np.vstack([asked(k) for k in keys])
        sims = m @ m.T
        both = (sims >= bar) & ((q @ q.T) >= bar)
        parent = list(range(len(keys)))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        link: dict[int, float] = {}
        ii, jj = np.nonzero(np.triu(both, k=1))
        for i, j in zip(ii.tolist(), jj.tolist(), strict=True):
            s = float(sims[i, j])
            link[i], link[j] = max(link.get(i, 0.0), s), max(link.get(j, 0.0), s)
            a, b = find(i), find(j)
            if a != b:
                parent[b] = a
        members: dict[int, list[int]] = {}
        for i in link:
            members.setdefault(find(i), []).append(i)
        for idx in members.values():
            aged = sorted(idx, key=lambda i: (_age(store, keys[i]), keys[i]))
            kept = aged[0]
            groups.append({
                "kept": {"key": keys[kept], "line": rows[keys[kept]],
                         "since": _age(store, keys[kept])},
                "merged": [{"key": keys[i], "line": rows[keys[i]],
                            "since": _age(store, keys[i]),
                            "cosine": round(float(sims[kept, i]), 4),
                            "link": round(link[i], 4)} for i in aged[1:]]})
        groups.sort(key=lambda g: (-len(g["merged"]), g["kept"]["since"]))
    count = sum(len(g["merged"]) for g in groups)
    held = sum(1 for k in rows if k in vectors and asked(k) is not None)
    return {"bar": bar, "open": len(rows), "held": held, "unheld": len(rows) - held,
            "embedded_here": made,
            "groups": groups, "count": count,
            "left_out": sorted(skip)}


def _union(mine: Any, theirs: Any) -> list[Any]:
    out = list(mine) if isinstance(mine, list) else []
    seen = {json.dumps(x, sort_keys=True, default=str) for x in out}
    for x in theirs if isinstance(theirs, list) else ():
        tag = json.dumps(x, sort_keys=True, default=str)
        if tag not in seen:
            seen.add(tag)
            out.append(x)
    return out


def apply(store: Any, *, expect: int | None = None, dry: Mapping[str, Any] | None = None,
          now: float | None = None, leave: Sequence[str] = ()) -> dict[str, Any]:
    from mind.common import append_ledger, cas_row
    from mind.topics import MERGED_FIELD, MERGED_INTO_FIELD

    from mind import curiosity

    now = time.time() if now is None else float(now)
    p = plan(store, leave=leave)
    if dry is not None and p["count"] != int(dry["count"]):
        raise SystemExit(f"refused: the store now gives {p['count']}, the dry run read "
                         f"{dry['count']}")
    if expect is not None and p["count"] != int(expect):
        raise SystemExit(f"refused: the store gives {p['count']}, --expect said {expect}")
    done: list[dict[str, Any]] = []
    for g in p["groups"]:
        kept = g["kept"]["key"]
        taken: list[dict[str, Any]] = []
        for m in g["merged"]:
            def point(row: dict[str, Any] | None, kept: str = kept) -> dict[str, Any] | None:
                if row is None or not curiosity.is_open(row) or row.get(MERGED_INTO_FIELD):
                    return None
                row[MERGED_INTO_FIELD] = kept
                row["merged_at"] = _iso(now)
                row["merged_by"] = f"brief {BRIEF}"
                return row

            row = cas_row(store, m["key"], point, writer=WRITER)
            if row is not None:
                taken.append({**m, "row": row})
        if not taken:
            continue

        def carry(row: dict[str, Any] | None,
                  taken: list[dict[str, Any]] = taken) -> dict[str, Any] | None:
            if row is None:
                return None
            for t in taken:
                for field in GROUND_FIELDS:
                    if t["row"].get(field):
                        row[field] = _union(row.get(field) or [], t["row"].get(field))
                if t["row"].get(DETAILS_FIELD):
                    row[DETAILS_FIELD] = _union(row.get(DETAILS_FIELD) or [],
                                                t["row"].get(DETAILS_FIELD))
            row[MERGED_FIELD] = sorted(set(row.get(MERGED_FIELD) or ())
                                       | {t["key"] for t in taken})
            row[NOTE_FIELD] = [*(row.get(NOTE_FIELD) or ()), *(
                {"key": t["key"], "line": t["line"], "cosine": t["cosine"],
                 "at": _iso(now), "by": f"brief {BRIEF}"} for t in taken)]
            return row

        cas_row(store, kept, carry, writer=WRITER)
        done.append({"kept": kept, "merged": [{"key": t["key"], "cosine": t["cosine"]}
                                              for t in taken]})
    merged = sum(len(d["merged"]) for d in done)
    if not merged:
        return {"written": False, "merged": 0, **p}
    by = append_ledger(store, "route", {
        "event": EVENT, "brief": BRIEF, "at": _iso(now), "bar": p["bar"],
        "groups": done, "merged": merged,
        "why": "a line already open in other words (697c), minted while the check was dead"},
        writer=WRITER)
    return {"written": True, "ledger": by, "merged": merged, **p}


def words(p: Mapping[str, Any]) -> str:
    """The dry run in words: each group, the kept line, each merged line."""
    out = [f"open items {p['open']}, judged {p['held']} (unheld {p['unheld']}, "
           f"vectors embedded here and written nowhere {p.get('embedded_here', 0)}), "
           f"bar {p['bar']}, groups {len(p['groups'])}, N = {p['count']} merged away"]
    for n, g in enumerate(p["groups"], 1):
        k = g["kept"]
        out.append(f"\n{n}. KEEP {k['key']} ({k['since'][:16]}): {k['line']}")
        for m in g["merged"]:
            out.append(f"   merge {m['cosine']:.3f} (link {m['link']:.3f}) {m['key']} "
                       f"({m['since'][:16]}): {m['line']}")
    if p["left_out"]:
        out.append(f"\nleft out: {', '.join(p['left_out'])}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's count; required to apply")
    ap.add_argument("--json", action="store_true", help="print the plan as JSON")
    ap.add_argument("--embed-missing", action="store_true",
                    help="dry run only: embed the lines with no held vector in this process "
                         "(bge-small), written nowhere")
    ap.add_argument("--except", dest="leave", action="append", default=[], metavar="KEY",
                    help="an item's key to leave out (repeatable); N is taken without it")
    args = ap.parse_args(argv)
    leave = tuple(args.leave)
    from brain.store import Store

    if args.embed_missing and args.apply:
        print("refused: --embed-missing is a dry run's; apply reads the held vectors",
              file=sys.stderr)
        return 2
    embed = None
    if args.embed_missing:
        from brain.gateway.embed import BgeSmallEmbedder

        embed = BgeSmallEmbedder().encode
    with Store.open_read_only(args.db) as store:
        dry = plan(store, leave=leave, embed=embed)
    if not args.apply:
        print(json.dumps({"dry_run": True, **dry}, indent=1, ensure_ascii=False)
              if args.json else words(dry))
        return 0
    if args.expect is None:
        print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
        return 2
    with Store.open(args.db) as store:
        out = apply(store, expect=int(args.expect), dry=dry, leave=leave)
    print(json.dumps({"dry_run": False, **{k: v for k, v in out.items() if k != "groups"}},
                     indent=1, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
