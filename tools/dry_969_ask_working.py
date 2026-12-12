#!/usr/bin/env python3
"""Brief 969: the ask working block under the OLD and the NEW rule. READ-ONLY.

personality.md 6 (the ask working block; 888/926). Before 969 a line of his
was on an ask when the exchange (his line and the line before it) matched
ANY of the ask's texts (subject, what he asked, its standing text, each kept
note) by THE ONE MATCHER's turn mode. 969 (after planning's rework, 12-12):
a line is on an ask only by its `subject` field's terms or a candidate it
names as a whole word (`mind.asked.on_subject`), and the block rides by THE
CHAIN (`mind.asked.rides`): his line on it, or a CARRY (his previous turn
rode and the robot's reply between is on it).

DEFAULT MODE (no model, `Store.open_read_only`): over the last `--days` of
session `--session`'s turns, with the name ask (`--ask`) given the
candidates DERIVED from the standing texts it held over those days
(`derive_candidates`, below; printed with how they were derived):
* totals: his turns the OLD rule rode an ask on, those still riding, those
  no longer riding, and those riding under the NEW rule only;
* `kept_risk`: the `--show` highest-risk KEPT (carries first, each with his
  line, the robot line between and his previous line; then his own lines
  on it by the fewest terms); `new`: ALL the new; `dropped`: `--show` of
  them;
* `said`: the name ask's "what he has said on it" under 969 (d)
  (`mind.asked.resort_his` on a copy holding the derived candidates): the
  kept count and each of `SAID_LINES` marked kept, dropped, or not on the
  row; and `five_recent_on`, his five newest turns on it.
The asks are read as the standing row holds them NOW: the old rule's count
is the old rule run on today's row.

CANDIDATES FROM THE STANDING TEXT'S HISTORY (`derive_candidates`): the
`asked.standing` ledger rows (`mind.asked.EV_STANDING`) of the ask since the
window began, each row's new `text` and the `old` it replaced; with none in
the ledger, the row's current standing text (and the output says so). A
NAME is a token of those texts that (1) is spelled Title-case (a capital
then lowercase letters, hyphenated parts allowed), three letters or more;
(2) never appears all-lowercase in those texts; (3) has a content word
(`mind.subject.words`: "What", "The" are none); (4) is not one of the
ask's own subject words ("Reachy"). Nothing else: no word list.

--cosines MODE (gx10-2, the real bge-small embedder, no store): the ask's
NEW warm vector (`mind.asked.warm_words`) against `COSINE_LINES` and the
`five_recent_on` of a default-mode JSON output (`--dry-json`), each cosine
with the old vector's beside it, and whether the line is ON the ask by (a)
(the warm search returns the ask when it is, or at `ASKED_MIN_SCORE`). The
row comes from `--row`: the `mind.standing.asked` state row's json (or one
item); `--dry-json`'s derived candidates are put on it when given.

USAGE
    tools/dry_969_ask_working.py [--db PATH] [--days 7] [--session reachy]
                                 [--ask t55029] [--show 15]
    tools/dry_969_ask_working.py --cosines --row ROW.json [--dry-json DRY.json]
"""

from __future__ import annotations

import argparse
import copy
import json
import re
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
#: The most ledger rows read for the standing text's history.
LEDGER_MAX = 2000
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
#: Planning's sixteen lines of "what he has said on it", each marked.
SAID_LINES = (
    "Could be EB.", "To be NYB.", "I meant to say Enya-B",
    "Well, let's keep thinking it over. There's some good options.",
    "Still ruin, huh?", "Is Runa the, the one that also means moon?", "Runa.",
    "Well, I'm warning up to Runa.", "No new competitors?", "Have we settled on Runa?",
    "Do you know how you found Runa?", "Or Runa.", "Runa", "So you'd still want to be Runa?",
    "Maybe I should get one of these Runa plushes.", "Well, that's good at least.",
)
_TITLE_RE = re.compile(r"\b[A-Z][a-z]{2,}(?:-[A-Za-z][a-z]+)*\b")
_LOWER_RE = re.compile(r"\b[a-z][a-z-]*\b")


# ------------------------------------------------------------- the OLD rule


def old_texts_on(item: Mapping[str, Any]) -> list[str]:
    """Before 969 (`asked._texts_on`): subject, what, standing text, notes."""
    from mind import asked

    texts = [str(item.get("subject") or ""), str(item.get("what") or "")]
    texts.append(str(item.get(asked.STANDING_TEXT) or ""))
    texts += [str(n.get("text") or "") for n in item.get("notes") or () if isinstance(n, Mapping)]
    return [t for t in dict.fromkeys(texts) if t.strip()]


def old_own_words(item: Mapping[str, Any]) -> frozenset[str]:
    """Before 969 (`asked._own_words`): subject and what, contractions kept."""
    from mind import asked, subject

    own = subject.words(f"{item.get('subject') or ''} {item.get('what') or ''}")
    return frozenset(own - subject.words(" ".join(sorted(asked._ASKING_WORDS | asked._FILLER))))


def old_talk_on(items: Iterable[Mapping[str, Any]], texts: Sequence[str], *,
                lexicon: Any = None) -> list[Mapping[str, Any]]:
    """Before 969 (`asked.talk_on`, its reply left out as the block's read
    left it): his line sharing one own word, or the exchange (his line and
    the line before, either side's) on any of the ask's texts. PURE."""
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


# ------------------------------------------------------------- candidates


def derive_candidates(texts: Sequence[str], item: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The module docstring's rule over `texts` (the standing texts): each
    name with the number of texts it is in, first seen first. PURE."""
    from mind import subject

    lower = {w for t in texts for w in _LOWER_RE.findall(t)}
    own = set(subject.words(str(item.get("subject") or "")))
    seen: dict[str, int] = {}
    for t in texts:
        for tok in dict.fromkeys(_TITLE_RE.findall(t)):
            got = set(subject.words(tok))
            if tok.lower() in lower or not got or got <= own:
                continue
            seen[tok] = seen.get(tok, 0) + 1
    return [{"name": n, "texts": c} for n, c in seen.items()]


def standing_history(store: Any, ask: str, *, since: float) -> list[str]:
    """The ask's standing texts from its `asked.standing` ledger rows since
    `since` (each row's new text and the old it replaced). Never raises."""
    from mind.common import as_float, epoch

    from mind import asked

    try:
        rows = store.query("ledger", where={"event": asked.EV_STANDING}, order="id desc",
                           limit=LEDGER_MAX)
    except Exception:  # noqa: BLE001 - no history is the current text's turn
        return []
    out: list[str] = []
    for r in rows:
        body = r.get("json") if isinstance(r.get("json"), Mapping) else {}
        if str(body.get("id")) != ask or as_float(epoch(r.get("ts"))) < since:
            continue
        out += [str(body.get(k) or "") for k in ("text", "old")]
    return [t for t in dict.fromkeys(out) if t.strip()]


# ------------------------------------------------------------- the compare


def his_turns(rows_asc: Sequence[Mapping[str, Any]], *,
              since: float) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """Each of his turns at or after `since` with the talk as the block reads
    it (`asked.talk_texts`: his line, then the talk before it, newest first,
    `{role, text, at}`). PURE."""
    from mind.common import as_float, epoch

    from mind import asked

    out: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for n, row in enumerate(rows_asc):
        if not asked._his(row):
            continue
        at = as_float(epoch(row.get("ts")))
        if at < since:
            continue
        mine = " ".join(str(row.get("text") or "").split())
        if not mine:
            continue
        earlier = list(reversed(rows_asc[max(0, n - asked.TALK_LINES * 2):n]))
        out.append((dict(row), [{"role": asked.ROLE_HIS, "text": mine, "at": at},
                                *asked.talk_before(earlier, after=at)]))
    return out


def _carry_lines(lines: Sequence[Mapping[str, Any]]) -> tuple[str, str]:
    """For a carry: the robot line(s) between his turn and his previous one,
    and his previous line. PURE."""
    from mind import asked

    robot: list[str] = []
    for x in lines[1:]:
        if x.get("role") == asked.ROLE_HIS:
            return " / ".join(reversed(robot)), str(x.get("text") or "")
        robot.append(str(x.get("text") or ""))
    return " / ".join(reversed(robot)), ""


def compare(items: Sequence[Mapping[str, Any]],
            turns: Sequence[tuple[dict[str, Any], list[dict[str, Any]]]], *,
            lexicon: Any = None, show: int = SHOW) -> dict[str, Any]:
    """Per his turn the old or the new rule rode an ask's block on. PURE."""
    from mind import asked

    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    added: list[dict[str, Any]] = []
    for row, lines in turns:
        texts = [str(x.get("text") or "") for x in lines]
        old = {str(i.get("id")) for i in old_talk_on(items, texts, lexicon=lexicon)}
        for item in items:
            ident = str(item.get("id"))
            how = asked.talk_how(item, lines, lexicon=lexicon)
            if ident not in old and not how:
                continue
            seen: dict[str, Any] = {"turn": row.get("id"), "ts": row.get("ts"),
                                    "his": texts[0], "ask": asked.display(item)}
            if how == asked.ON_CARRY:
                seen["robot"], seen["his_before"] = _carry_lines(lines)
            elif how:
                seen["hits"] = asked.subject_hits(item, texts[0], lexicon=lexicon)
            else:
                seen["before"] = texts[1] if len(texts) > 1 else ""
            seen["how"] = how
            (kept if ident in old and how else dropped if ident in old else added).append(seen)
    risk = sorted(kept, key=lambda k: (k["how"] != asked.ON_CARRY, len(k.get("hits") or ()),
                                       -int(k["turn"] or 0)))
    return {"old_rode": len(kept) + len(dropped), "still_rides": len(kept),
            "no_longer_rides": len(dropped), "new_only": len(added),
            "carries_kept": sum(k["how"] == asked.ON_CARRY for k in kept),
            "kept_risk": risk[:show], "new": added, "dropped": dropped[-show:]}


def his_said(item: Mapping[str, Any], *, lexicon: Any = None, now: float) -> dict[str, Any]:
    """969 (d) on a COPY of the ask: its "he said on it" words kept and those
    the re-sort would mark off; each of `SAID_LINES` marked. PURE."""
    from mind import asked

    held = copy.deepcopy(dict(item))
    before = [h for h in asked.his_on(held) if h.get("text")]
    marked = asked.resort_his(held, now=now, lexicon=lexicon)
    gone = {h.get("text") for h in marked}
    have = {h.get("text") for h in before}
    return {"said_before": len(before), "kept": len(before) - len(marked),
            "dropped": len(marked),
            "lines": [{"text": t, "mark": ("not on the row" if t not in have
                                           else "dropped" if t in gone else "kept")}
                      for t in SAID_LINES]}


def recent_on(item: Mapping[str, Any],
              turns: Sequence[tuple[dict[str, Any], list[dict[str, Any]]]], *,
              lexicon: Any = None, limit: int = RECENT_ON) -> list[str]:
    """His newest `limit` turns ON the ask by 969 (a) (his line alone),
    verbatim, newest first. PURE."""
    from mind import asked

    out: list[str] = []
    for row, lines in reversed(turns):
        text = str(lines[0].get("text") or "")
        if row.get("source") in ("voice", "web") and asked.on_subject(item, text,
                                                                      lexicon=lexicon):
            out.append(text)
        if len(out) >= limit:
            break
    return out


def run(db: str, *, days: float, session: str, ask: str, show: int, now: float) -> dict[str, Any]:
    from brain.store import Store

    from mind import asked, subject

    since = now - days * 86400.0
    with Store.open_read_only(db) as store:
        items = [dict(i) for i in asked.load_standing(store).get(asked.ITEMS) or ()]
        lexicon = subject.lexicon(store)
        history = standing_history(store, ask, since=since)
        rows = [dict(r) for r in store.query("turns", where={"session_id": session},
                                             order="id desc", limit=SCAN_MAX)]
    rows.reverse()
    named = next((i for i in items if str(i.get("id")) == ask), None)
    derived: dict[str, Any] = {}
    if named is not None:
        source = (f"{len(history)} standing texts from asked.standing ledger rows since "
                  f"{time.strftime('%Y-%m-%d %H:%MZ', time.gmtime(since))}")
        if not history:
            history = [str(named.get(asked.STANDING_TEXT) or "")]
            source = "the row's current standing text (no asked.standing ledger rows in range)"
        names = derive_candidates(history, named)
        derived = {"source": source, "rule": "Title-case, 3+ letters; never lowercase in "
                   "those texts; has a content word; not one of the ask's subject words",
                   "names": names}
        named[asked.CANDIDATES] = [n["name"] for n in names]
    turns = his_turns(rows, since=since)
    out: dict[str, Any] = {"dry_run": True, "session": session, "days": days,
                           "his_turns": len(turns), "asks": [i.get("id") for i in items],
                           "candidates": derived,
                           **compare(items, turns, lexicon=lexicon, show=show)}
    if named is not None:
        out["said"] = {"id": ask, **his_said(named, lexicon=lexicon, now=now)}
        out["five_recent_on"] = recent_on(named, turns, lexicon=lexicon)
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
    """Each line's cosine with the ask's NEW warm vector (and the OLD one's:
    subject, what, why and context), and whether it is ON the ask by (a).
    `encode(texts, query=)` is the embedder's. PURE but for `encode`."""
    import numpy as np

    from mind import asked

    old_words = " ".join(str(item.get(k) or "")
                         for k in ("subject", "what", "why", "context")).strip()
    docs = np.asarray(encode([asked.warm_words(item), old_words]), dtype=np.float64)
    docs /= np.linalg.norm(docs, axis=1, keepdims=True)
    qs = np.asarray(encode(list(lines), query=True), dtype=np.float64)
    qs /= np.linalg.norm(qs, axis=1, keepdims=True)
    return [{"line": line, "new": round(float(docs[0] @ q), 4), "old": round(float(docs[1] @ q), 4),
             "on": asked.on_subject(item, line)}
            for line, q in zip(lines, qs, strict=True)]


def run_cosines(row_path: str, dry_path: str | None, ask: str) -> dict[str, Any]:
    from brain.context.warm_memory import ASKED_MIN_SCORE
    from brain.gateway.embed import BgeSmallEmbedder

    from mind import asked

    item = item_from(json.loads(Path(row_path).read_text()), ask)
    extra: list[str] = []
    if dry_path:
        dry = json.loads(Path(dry_path).read_text())
        extra = list(dry.get("five_recent_on") or ())
        names = [n.get("name") for n in ((dry.get("candidates") or {}).get("names") or ())]
        if names and not asked.candidates_of(item):
            item[asked.CANDIDATES] = names
    emb = BgeSmallEmbedder()
    if not emb.available():
        raise SystemExit("refused: no bge-small snapshot on this box")
    return {"ask": ask, "warm_words": asked.warm_words(item), "asked_min_score": ASKED_MIN_SCORE,
            "candidates": asked.candidates_of(item),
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
