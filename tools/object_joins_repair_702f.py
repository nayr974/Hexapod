#!/usr/bin/env python3
"""Brief 702f: the joins 702e's judge made are retracted.

702e (6baccfe12) put a near-but-below pair to Tier B as "same kind of
thing?" and applied every "same" by moving the alias's own aliases with it.
In its first live hour (2026-12-01 22:04:48-23:04:48Z) that chained (vinyl
record -> record player -> record -> records -> record collection, though
record collection / record player was judged DIFFERENT), overrode the fixed
aliases (monitor -> monitor arm, water bottle -> thermos, screen under
computer monitor) and joined parts to wholes. 702f asks "is every A a kind of
B?" both ways, keeps a one-way kind as a relation and never an alias, and joins
only spellings, mutual names and the fixed three (`perception/vocabulary.py`).
Under that question no judged join of the hour stands, so all are retracted.
This puts the live row right.

WHAT IT DOES, on `state.perception.objects.vocabulary` (perception's book),
through the book's own code (`TierBook.restore`, `TierBook.unjoin`):

* RETRACTS every applied JUDGED join made at or after `--since` (default
  22:04:48Z, 702e's repair). A NEAR-TEXT (>= 0.95) join stays unless it sits
  in a chain: its alias was moved on by a later join (it no longer points at
  the name it was joined to) or the name it was joined to is itself an
  alias. Joins are undone newest first, so each chain unwinds through its own
  records; an undone pair is NOT marked different (`unjoin(...,
  mark_different=False)`): it is judged again under the new question as it
  comes. Each record's state becomes `retracted` (rule kept, `retracted_by`
  702f).
* RESTORES THE THREE FIXED ALIASES (laptop/monitor -> screen, water bottle ->
  bottle), takes any fixed keep (screen, bottle) out of the alias table, and
  CHECKS them before writing: a row that would not hold them is refused.
* NAMED COUNTS, AS IN 702e: a look naming an alias was credited to its kept
  name (`propose` resolves first). 702e could not separate them and moved the
  kept name's whole `named` aside; 702e's own joins recorded each spelling's
  share (`named_across`), so here each spelling no longer joined to that name
  gets ITS share back on its own record, and the kept name keeps its own. The
  moves are listed on the ledger row.
* 702e's VERDICTS (`judgements`, made under the old question) move to
  `judgements_pre_702f`, rule `pre_702f`: kept as rows, never read (the book
  does the same at every restore).
* ONE ledger row (source `perception`, event `objects.joins_repair`, brief
  702f) names every retracted join with the tier its alias returned to, the
  near-text joins kept, the fixed entries restored and each named count moved.
  Nothing is deleted; nothing is spoken (no event a speaking path reads).

DRY RUN IS THE DEFAULT and opens the store read-only. `--apply` REFUSES while
perception's unit is active (the stage rewrites the row every 60 s from its own
memory and would put the joins back). Before the first write the row is read
again and its counts must equal the dry run's; `--expect J,N,F` (judged,
near-text-in-a-chain, fixed entries wrong, from the dry run's output) must
equal them too. Run once: a second run finds nothing to retract.

USAGE
    tools/object_joins_repair_702f.py [--db PATH] [--since ISO]
                                      [--apply [--expect J,N,F]]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
VOCAB_KEY = "perception.objects.vocabulary"
EVENT = "objects.joins_repair"
LEDGER_SOURCE = "perception"
WRITER = "tools.object_joins_repair_702f"
UNIT = "perception"
#: 702e's repair row, the start of 702e's first live hour.
SINCE = "2026-12-01T22:04:48Z"


def _iso(wall: float) -> str:
    import datetime as _dt
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(timespec="seconds")
            .replace("+00:00", "Z"))


def _json(store, key: str) -> dict | None:
    row = store.get("state", key)
    body = row.get("json") if isinstance(row, dict) else None
    return body if isinstance(body, dict) else None


def stage_active(run: Callable[..., Any] = subprocess.run) -> bool:
    """Is perception's unit active? Anything but a clean `inactive`/`failed`
    answer counts as active (refuse rather than race the stage)."""
    try:
        out = run(["systemctl", "--user", "is-active", UNIT],
                  capture_output=True, text=True, timeout=10)
    except Exception:  # noqa: BLE001 - unknown is not stopped
        return True
    return str(out.stdout or "").strip() not in ("inactive", "failed", "unknown")


def _at(j: Mapping[str, Any]) -> str:
    return str(j.get("at") or "")


def select(vocab: Mapping[str, Any], since: str = SINCE) -> dict[str, list]:
    """Which applied joins go, which near-text ones stay, which fixed entries
    are wrong -- read off the row as it stands."""
    from perception.vocabulary import FIXED_ALIASES, FIXED_KEEPS

    aliases = {str(k): str(v) for k, v in (vocab.get("aliases") or {}).items()}
    joins = [j for j in vocab.get("joins") or () if isinstance(j, Mapping)]
    applied = [(i, j) for i, j in enumerate(joins) if j.get("state") == "applied"]
    judged = [(i, j) for i, j in applied
              if j.get("rule") == "judged" and _at(j) >= since]
    chained, kept = [], []
    for i, j in applied:
        if j.get("rule") != "near_text":
            continue
        moved_on = aliases.get(str(j.get("alias"))) != j.get("keep")
        keep_is_alias = str(j.get("keep")) in aliases
        (chained if (moved_on or keep_is_alias) else kept).append((i, j))
    fixed = sorted({a for a, v in FIXED_ALIASES.items() if aliases.get(a) != v}
                   | {k for k in FIXED_KEEPS if k in aliases})
    return {"judged": judged, "chained": chained, "kept": kept, "fixed": fixed,
            "aliases_before": aliases}


def _repaired(vocab: Mapping[str, Any], since: str, *, at: str,
              ledger: Any = None) -> tuple[dict, dict]:
    """The row after the repair (a new dict) and what was done."""
    from perception.vocabulary import (
        FIXED_ALIASES,
        FIXED_KEEPS,
        NameRecord,
        TierBook,
    )

    sel = select(vocab, since)
    book = TierBook(())
    book.restore(vocab)
    go = sorted(sel["judged"] + sel["chained"], key=lambda t: t[0], reverse=True)
    retracted = []
    for i, j in go:
        alias, keep = str(j["alias"]), str(j["keep"])
        rec = book.joins[i]
        undone = book.unjoin(alias, mark_different=False)
        if not undone and book.aliases.get(alias) == keep and alias not in FIXED_ALIASES:
            del book.aliases[alias]
        rec.update(state="retracted", retracted_at=at, retracted_by="702f")
        if ledger is not None:
            rec["ledger"] = ledger
        a = book.records.get(alias)
        retracted.append([alias, keep, j.get("rule"),
                          FIXED_ALIASES.get(alias) or (a.tier if a else None)])
    book.aliases.update(FIXED_ALIASES)
    for k in FIXED_KEEPS:
        book.aliases.pop(k, None)
    # Each spelling's share of the namings, back on its own record.
    moved = []
    for name, rec in list(book.records.items()):
        for spelling, n in list(rec.named_across.items()):
            if book.resolve(spelling) == name:
                continue
            rec.named_across.pop(spelling)
            back = min(int(n), rec.named)
            rec.named -= back
            own = book.records.get(spelling) or book.records.setdefault(
                spelling, NameRecord(name=spelling, source="look"))
            own.named += back
            moved.append([name, spelling, back])
    bad = {a: book.aliases.get(a) for a, v in FIXED_ALIASES.items()
           if book.aliases.get(a) != v}
    if bad or any(k in book.aliases for k in FIXED_KEEPS):
        raise SystemExit(f"refused: the fixed aliases do not hold after the repair: {bad}")
    row = dict(vocab)
    row.update(
        aliases=dict(book.aliases),
        joins=[dict(j) for j in book.joins],
        judgements={k: dict(v) for k, v in book.judgements.items()},
        judgements_pre_702f={k: dict(v) for k, v in book.judgements_pre_702f.items()},
        book=[r.as_row() for r in book.records.values()
              if r.tier is not None or r.named or r.tried],
    )
    done = {
        "retracted": sorted(retracted, key=lambda r: (r[2] != "judged", r[0])),
        "near_text_kept": sorted([str(j["alias"]), str(j["keep"])] for _i, j in sel["kept"]),
        "fixed_restored": {a: FIXED_ALIASES.get(a) for a in sel["fixed"]},
        "named_moved": sorted(moved),
        "judgements_to_pre_702f": len(book.judgements_pre_702f)
        - len(vocab.get("judgements_pre_702f") or {}),
        "aliases_after": dict(sorted(book.aliases.items())),
    }
    return row, done


def plan(store, since: str = SINCE) -> dict:
    """What `--apply` would do, written nowhere."""
    vocab = _json(store, VOCAB_KEY)
    if vocab is None:
        return {"row": False, "counts": [0, 0, 0]}
    sel = select(vocab, since)
    _row, done = _repaired(vocab, since, at="dry-run")
    return {"row": True, "since": since,
            "counts": [len(sel["judged"]), len(sel["chained"]), len(sel["fixed"])],
            "aliases_before": dict(sorted(sel["aliases_before"].items())), **done}


def apply(store, *, since: str = SINCE, expect: tuple[int, int, int] | None = None,
          dry: dict | None = None, now: float | None = None) -> dict:
    """The ledger row, then the vocabulary row. `dry` is the dry run the counts
    must equal."""
    now = time.time() if now is None else now
    p = plan(store, since)
    if dry is not None and p["counts"] != dry["counts"]:
        raise SystemExit(f"refused: the row now holds {p['counts']} (judged, chained, "
                         f"fixed), the dry run read {dry['counts']}")
    if expect is not None and p["counts"] != list(expect):
        raise SystemExit(f"refused: the row holds {p['counts']} (judged, chained, fixed), "
                         f"--expect said {list(expect)}")
    if not p["row"] or not any(p["counts"]):
        return {"written": False, **p}
    at = _iso(now)
    by = store.append("ledger", {"source": LEDGER_SOURCE, "json": {
        "event": EVENT, "brief": "702f", "at": at, "since": since,
        "retracted": p["retracted"], "near_text_kept": p["near_text_kept"],
        "fixed_restored": p["fixed_restored"], "named_moved": p["named_moved"],
        "judgements_to_pre_702f": p["judgements_to_pre_702f"],
        "why": "702e's judge asked 'same kind of thing?' and its joins chained and "
               "overrode the fixed aliases; 702f: a kind is a relation, never an "
               "alias, and an alias group is one name's spellings"}}, writer=WRITER)
    vocab = _json(store, VOCAB_KEY)
    row, _done = _repaired(vocab, since, at=at, ledger=by)
    store.set("state", VOCAB_KEY, {"json": row}, writer=WRITER)
    return {"written": True, "ledger": by, **p}


def main(argv: list[str] | None = None, *, active: Callable[[], bool] = stage_active) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--since", default=SINCE)
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None,
                    help="J,N,F from the dry run's counts; with --apply, must match")
    args = ap.parse_args(argv)
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        dry = plan(store, args.since)
    if not args.apply:
        print(json.dumps({"dry_run": True, **dry}, indent=1, ensure_ascii=False))
        return 0
    if active():
        print("refused: perception's unit is active; stop it first (the stage "
              "rewrites the row every 60 s)", file=sys.stderr)
        return 2
    expect = tuple(int(x) for x in args.expect.split(",")) if args.expect else None
    with Store.open(args.db) as store:
        out = apply(store, since=args.since, expect=expect, dry=dry)
    print(json.dumps({"dry_run": False, **out}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
