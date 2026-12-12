#!/usr/bin/env python3
"""Brief 969: the ask working block under the OLD and the NEW rule. READ-ONLY.

personality.md 6 (the ask working block; 888/926). Before 969 a line of his
was on an ask when the exchange (his line and the line before it) matched
ANY of the ask's texts (subject, what he asked, its standing text, each kept
note) by THE ONE MATCHER's turn mode; 969 puts a line on an ask only by the
ask's subject terms (`mind.asked.on_subject`), and the exchange only when the
line before his is itself on it (`mind.asked.talk_on`).

DEFAULT MODE (no model, `Store.open_read_only`): over the last `--days` of
session `--session`'s turns, each of HIS turns (his own channel) on which an
ask's working block rode under the OLD rule (recomputed here, `old_talk_on`)
and whether it still rides under the NEW one: counts both ways and up to
`--show` of each verbatim (his line, the line before it, the ask's display);
then, for the ask `--ask` (the name ask), its "he said on it" words kept and
dropped by 969 (d) (`mind.asked.resort_his` on a copy), and his five newest
turns the new rule puts on it (`five_recent_on`). The asks are read as the
standing row holds them NOW (not as of each turn): its standing text and
notes have grown since the oldest turns, so the old rule's count is the
old rule run on today's row.

--cosines MODE (gx10-2, the real bge-small embedder, no store): the ask's
NEW warm vector (`mind.asked.warm_words`: subject and what he asked) against
the brief's lines and the `five_recent_on` of a default-mode JSON output
(`--dry-json`), each cosine printed with the old vector's beside it, and
`brain.context.warm_memory.ASKED_MIN_SCORE` (planning's to set). The row
comes from `--row`: the `mind.standing.asked` state row's json (or one item).

USAGE
    tools/dry_969_ask_working.py [--db PATH] [--days 7] [--session reachy]
                                 [--ask t55029] [--show 15]
    tools/dry_969_ask_working.py --cosines --row ROW.json [--dry-json DRY.json]
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
SESSION = "reachy"
NAME_ASK = "t55029"
SHOW = 15
RECENT_ON = 5
#: The most turns read back (newest first), whatever `--days` asks.
SCAN_MAX = 40000
#: The brief's lines for --cosines.
COSINE_LINES = (
    "I think you could be a live streamer like on Twitch or YouTube.",
    "Uh no, I've been trying to think of that",
    "I know, I've been trying to think of that.",
    "Volumes at zero reach E.",
    "the broccoli slaw should be raw",
    "What time is it?",
    "Nice weather today.",
    "Been thinking you might need a new name, Reachy.",
)


# ------------------------------------------------------------- the OLD rule


def old_texts_on(item: Mapping[str, Any]) -> list[str]:
    """Before 969 (`asked._texts_on`): subject, what, standing text, notes."""
    from mind import asked

    texts = [str(item.get("subject") or ""), str(item.get("what") or "")]
    texts.append(str(item.get(asked.STANDING_TEXT) or ""))
    texts += [str(n.get("text") or "") for n in item.get("notes") or () if isinstance(n, Mapping)]
    return [t for t in dict.fromkeys(texts) if t.strip()]


def old_own_words(item: Mapping[str, Any]) -> frozenset[str]:
    """Before 969 (`asked._own_words`): contractions kept."""
    from mind import asked, subject

    own = subject.words(f"{item.get('subject') or ''} {item.get('what') or ''}")
    return frozenset(own - subject.words(" ".join(sorted(asked._ASKING_WORDS | asked._FILLER))))


def old_talk_on(items: Iterable[Mapping[str, Any]], texts: Sequence[str], *,
                lexicon: Any = None) -> list[Mapping[str, Any]]:
    """Before 969 (`asked.talk_on`, its reply left out as the block's read
    left it): his line sharing one own word, or the exchange (his line and
    the line before) on any of the ask's texts. PURE."""
    from mind import asked, subject

    texts = [str(t or "") for t in texts if str(t or "").strip()]
    if not texts:
        return []
    exchange = " ".join(texts[:2]).strip()
    his = subject.words(texts[0])
    return [item for item in items
            if item.get("state") in asked.TALK_STATES
            and (bool(his & old_own_words(item))
                 or any(subject.turn_on(exchange, a, lexicon=lexicon)
                        for a in old_texts_on(item)))]


# ------------------------------------------------------------- the compare


def his_turns_with_before(rows_asc: Sequence[Mapping[str, Any]], *,
                          since: float) -> list[tuple[dict[str, Any], list[str]]]:
    """Each of his turns at or after `since` with its texts as the block
    reads them (`asked.talk_texts`: his line, then the talk before it,
    newest first). PURE."""
    from mind.common import as_float, epoch

    from mind import asked

    out: list[tuple[dict[str, Any], list[str]]] = []
    for n, row in enumerate(rows_asc):
        if not asked._his(row):
            continue
        at = as_float(epoch(row.get("ts")))
        if at < since:
            continue
        mine = " ".join(str(row.get("text") or "").split())
        if not mine:
            continue
        earlier = list(reversed(rows_asc[max(0, n - asked.HIS_NOTES_MAX * 4):n]))
        out.append((dict(row), [mine, *asked.talk_before(earlier, after=at)]))
    return out


def compare(items: Sequence[Mapping[str, Any]], turns: Sequence[tuple[dict[str, Any], list[str]]],
            *, lexicon: Any = None, show: int = SHOW) -> dict[str, Any]:
    """Per his turn the old rule rode an ask's block on: kept or dropped by
    the new one. PURE."""
    from mind import asked

    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    added: list[dict[str, Any]] = []
    for row, texts in turns:
        old = {str(i.get("id")) for i in old_talk_on(items, texts, lexicon=lexicon)}
        new = {str(i.get("id")) for i in asked.talk_on({asked.ITEMS: list(items)}, texts,
                                                       lexicon=lexicon)}
        for item in items:
            ident = str(item.get("id"))
            if ident not in old and ident not in new:
                continue
            seen = {"turn": row.get("id"), "ts": row.get("ts"), "his": texts[0],
                    "before": texts[1] if len(texts) > 1 else "", "ask": asked.display(item)}
            if ident in old and ident in new:
                seen["how"] = asked.talk_how(item, texts, lexicon=lexicon)
                kept.append(seen)
            elif ident in old:
                dropped.append(seen)
            else:
                added.append(seen)
    return {"old_rode": len(kept) + len(dropped), "still_rides": len(kept),
            "no_longer_rides": len(dropped), "new_only": len(added),
            "kept": kept[-show:], "dropped": dropped[-show:], "added": added[-show:]}


def his_said(item: Mapping[str, Any], *, lexicon: Any = None, now: float) -> dict[str, Any]:
    """969 (d) on a COPY of the ask: its "he said on it" words kept and those
    the re-sort would mark off. PURE."""
    from mind import asked

    held = copy.deepcopy(dict(item))
    before = [h for h in asked.his_on(held) if h.get("text")]
    marked = asked.resort_his(held, now=now, lexicon=lexicon)
    gone = {(h.get("turn"), h.get("text")) for h in marked}
    return {"said_before": len(before),
            "kept": [{"turn": h.get("turn"), "text": h.get("text")} for h in before
                     if (h.get("turn"), h.get("text")) not in gone],
            "dropped": [{"turn": h.get("turn"), "text": h.get("text")} for h in marked]}


def recent_on(item: Mapping[str, Any], turns: Sequence[tuple[dict[str, Any], list[str]]], *,
              lexicon: Any = None, limit: int = RECENT_ON) -> list[str]:
    """His newest `limit` turns ON the ask by 969 (a) (his line alone),
    verbatim, newest first. PURE."""
    from mind import asked

    out: list[str] = []
    for row, texts in reversed(turns):
        if row.get("source") in ("voice", "web") and asked.on_subject(item, texts[0],
                                                                       lexicon=lexicon):
            out.append(texts[0])
        if len(out) >= limit:
            break
    return out


def run(db: str, *, days: float, session: str, ask: str, show: int, now: float) -> dict[str, Any]:
    from brain.store import Store

    from mind import asked, subject

    with Store.open_read_only(db) as store:
        items = [dict(i) for i in asked.load_standing(store).get(asked.ITEMS) or ()]
        lexicon = subject.lexicon(store)
        rows = [dict(r) for r in store.query("turns", where={"session_id": session},
                                             order="id desc", limit=SCAN_MAX)]
    rows.reverse()
    turns = his_turns_with_before(rows, since=now - days * 86400.0)
    out: dict[str, Any] = {"dry_run": True, "session": session, "days": days,
                           "his_turns": len(turns), "asks": [i.get("id") for i in items],
                           **compare(items, turns, lexicon=lexicon, show=show)}
    named = next((i for i in items if str(i.get("id")) == ask), None)
    if named is not None:
        out["name_ask"] = {"id": ask, "own_words": sorted(asked._own_words(named)),
                           **his_said(named, lexicon=lexicon, now=now),
                           "five_recent_on": recent_on(named, turns, lexicon=lexicon)}
    return out


# ------------------------------------------------------------- --cosines


def item_from(row: Any, ask: str) -> dict[str, Any]:
    """The ask `ask` from a state row's json (or the item itself)."""
    from mind import asked

    if isinstance(row, Mapping) and isinstance(row.get(asked.ITEMS), list):
        got = [i for i in row[asked.ITEMS] if isinstance(i, Mapping)]
        found = next((i for i in got if str(i.get("id")) == ask), None)
        if found is None:
            raise SystemExit(f"refused: {ask} is not on the row ({[i.get('id') for i in got]})")
        return dict(found)
    if isinstance(row, Mapping) and row.get("id"):
        return dict(row)
    raise SystemExit("refused: --row is neither a state row's json nor one ask")


def cosines(item: Mapping[str, Any], lines: Sequence[str], encode: Any) -> list[dict[str, Any]]:
    """Each line's cosine with the ask's NEW warm vector (and the OLD one's,
    subject, what, why and context). `encode(texts, query=)` is the
    embedder's. PURE but for `encode`."""
    import numpy as np

    from mind import asked

    old_words = " ".join(str(item.get(k) or "")
                         for k in ("subject", "what", "why", "context")).strip()
    docs = np.asarray(encode([asked.warm_words(item), old_words]), dtype=np.float64)
    docs /= np.linalg.norm(docs, axis=1, keepdims=True)
    qs = np.asarray(encode(list(lines), query=True), dtype=np.float64)
    qs /= np.linalg.norm(qs, axis=1, keepdims=True)
    return [{"line": line, "new": round(float(docs[0] @ q), 4), "old": round(float(docs[1] @ q), 4)}
            for line, q in zip(lines, qs, strict=True)]


def run_cosines(row_path: str, dry_path: str | None, ask: str) -> dict[str, Any]:
    from brain.context.warm_memory import ASKED_MIN_SCORE
    from brain.gateway.embed import BgeSmallEmbedder

    from mind import asked

    item = item_from(json.loads(Path(row_path).read_text()), ask)
    extra: list[str] = []
    if dry_path:
        dry = json.loads(Path(dry_path).read_text())
        extra = list(((dry.get("name_ask") or {}).get("five_recent_on")) or ())
    emb = BgeSmallEmbedder()
    if not emb.available():
        raise SystemExit("refused: no bge-small snapshot on this box")
    return {"ask": ask, "warm_words": asked.warm_words(item), "asked_min_score": ASKED_MIN_SCORE,
            "cosines": cosines(item, [*COSINE_LINES, *extra], emb.encode)}


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--session", default=SESSION)
    ap.add_argument("--ask", default=NAME_ASK)
    ap.add_argument("--show", type=int, default=SHOW)
    ap.add_argument("--cosines", action="store_true")
    ap.add_argument("--row")
    ap.add_argument("--dry-json")
    args = ap.parse_args(argv)
    if args.cosines:
        if not args.row:
            raise SystemExit("refused: --cosines needs --row")
        out = run_cosines(args.row, args.dry_json, args.ask)
    else:
        out = run(args.db, days=args.days, session=args.session, ask=args.ask,
                  show=args.show, now=time.time())
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
