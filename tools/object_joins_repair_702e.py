#!/usr/bin/env python3
"""Brief 702e: the name joins 702b made by geometry are retracted.

702b joined two listed names when the detector "flipped" between them on one
box, cumulatively from boot, keeping whichever it confirmed more; live, that
made "microphone arm" an alias of "model rocket" (a seed with 3,066
confirmations). 702e removed the rule (a join is now a fact about WORDS,
`perception/vocabulary.py`). This puts the live row right.

WHAT IT DOES, on `state.perception.objects.vocabulary` (perception's book):

* RETRACTS every applied join in `aliases` except the three
  `FIXED_ALIASES` (laptop/monitor -> screen, water bottle -> bottle), which
  keep (or get back) their fixed value. Each retracted alias leaves its kept
  name's `aliases` list, and is RESTORED AS ITS OWN NAME where the book has a
  record of it: a SEED name to `standing` (its place in the seed set, which is
  the standing set until the nightly builds one), any other to NO TIER with
  `left_at` cleared, so it is a candidate the look's next naming tries (a
  name enters the list only through its trial). An alias with no record is
  only taken out of the table; it is a name again when the look names it.
  Each gets a `joins` record, rule `pre_702e_flip`, state `retracted`.
* DISCARDS every `pending_joins` pair (the nightly no longer reads it).
* `named` CREDITED ACROSS A WRONG JOIN: after a join every look naming the
  alias was counted on the kept name (`propose` resolved it first), so model
  rocket's `named` holds "microphone arm" looks. They cannot be separated
  from its own. TREATMENT: on each kept name of a retracted join, `named`
  and `last_named` MOVE to `named_across_joins` (`{named, last_named,
  aliases, brief}`), and both start again from nothing. Why move and not
  leave: 702e's per-thing rule reads `last_named` (the look's latest word on
  a label), so a stale credit would keep the wrong name winning a thing; the
  look names what is in view every ~7 minutes, so a true name's count comes
  back from the look itself. A kept name with no tier and no naming is not a
  candidate until the look names it again. The alias's own `named` (its
  namings before the join) stays.
* `state.mind.objects.standing`: ONLY IF THE ROW EXISTS, its `joins` is
  emptied (the nightly no longer writes or reads one).
* ONE ledger row (source `perception`, event `objects.joins_repair`) names
  every pair: each retracted join with the tier its alias returned to, each
  discarded pending pair, and each named count moved.

DRY RUN IS THE DEFAULT and opens the store read-only (`Store.open_read_only`).
`--apply` REFUSES while perception's unit is active (`systemctl --user
is-active perception`; the caller passes nothing, the tool asks): the stage
rewrites the row every 60 s from its own memory and would put the joins back.
Before the first write the row is read again and its counts must equal the
dry run's (`--expect JOINS,PENDING`, from the dry run's output, if given,
must equal them too). Rows are edited, never deleted. Run once: a second run
finds nothing to retract.

USAGE
    tools/object_joins_repair_702e.py [--db PATH] [--apply [--expect J,P]]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
VOCAB_KEY = "perception.objects.vocabulary"
STANDING_KEY = "mind.objects.standing"
EVENT = "objects.joins_repair"
LEDGER_SOURCE = "perception"
WRITER = "tools.object_joins_repair_702e"
UNIT = "perception"
#: `perception/vocabulary.py:FIXED_ALIASES`, held equal by the test.
FIXED_ALIASES: dict[str, str] = {"laptop": "screen", "monitor": "screen",
                                 "water bottle": "bottle"}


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


def plan(store) -> dict:
    """What `--apply` would do, written nowhere."""
    vocab = _json(store, VOCAB_KEY)
    if vocab is None:
        return {"row": False, "retract": [], "discard": [], "named": [], "fixed": {},
                "standing_row": _json(store, STANDING_KEY) is not None}
    aliases = {str(k): str(v) for k, v in (vocab.get("aliases") or {}).items()}
    book = {str(r.get("name")): r for r in vocab.get("book") or () if isinstance(r, dict)}
    retract = []
    for alias, keep in sorted(aliases.items()):
        if FIXED_ALIASES.get(alias) == keep:
            continue
        if alias in FIXED_ALIASES:
            retract.append({"alias": alias, "keep": keep, "fixed_back_to":
                            FIXED_ALIASES[alias], "record": False, "tier_after": None})
            continue
        rec = book.get(alias)
        tier = ("standing" if rec is not None and rec.get("source") == "seed" else None)
        retract.append({"alias": alias, "keep": keep, "record": rec is not None,
                        "tier_before": rec.get("tier") if rec else None, "tier_after": tier,
                        "alias_named": int(rec.get("named") or 0) if rec else None})
    gone = {r["alias"] for r in retract}
    named = []
    for keep in sorted({r["keep"] for r in retract}):
        rec = book.get(keep)
        if rec is None:
            continue
        named.append({"name": keep, "named": int(rec.get("named") or 0),
                      "last_named": rec.get("last_named"),
                      "aliases": sorted(a for a in rec.get("aliases") or () if a in gone)})
    discard = [list(p)[:2] for p in vocab.get("pending_joins") or ()]
    return {"row": True, "retract": retract, "discard": discard, "named": named,
            "fixed": {a: v for a, v in aliases.items() if FIXED_ALIASES.get(a) == v},
            "standing_row": _json(store, STANDING_KEY) is not None}


def counts(p: dict) -> tuple[int, int]:
    return len(p["retract"]), len(p["discard"])


def apply(store, *, expect: tuple[int, int] | None = None,
          dry: dict | None = None, now: float | None = None) -> dict:
    """The ledger row, then the vocabulary row, then (if it exists) the
    standing row. `dry` is the dry run the counts must equal."""
    now = time.time() if now is None else now
    p = plan(store)
    if dry is not None and counts(p) != counts(dry):
        raise SystemExit(f"refused: the row now holds {counts(p)} (joins, pending), "
                         f"the dry run read {counts(dry)}")
    if expect is not None and counts(p) != tuple(expect):
        raise SystemExit(f"refused: the row holds {counts(p)} (joins, pending), "
                         f"--expect said {tuple(expect)}")
    if not p["row"] or (not p["retract"] and not p["discard"]):
        return {"written": False, **p}
    at = _iso(now)
    by = store.append("ledger", {"source": LEDGER_SOURCE, "json": {
        "event": EVENT, "brief": "702e", "at": at,
        "retracted": [[r["alias"], r["keep"], r.get("fixed_back_to") or r["tier_after"]]
                      for r in p["retract"]],
        "discarded_pending": p["discard"],
        "named_moved": {n["name"]: n["named"] for n in p["named"]},
        "why": "702b joined names by box overlap (the flip rule); 702e: geometry "
               "never joins names"}}, writer=WRITER)
    row = store.get("state", VOCAB_KEY)
    vocab = dict(row["json"])
    aliases = {str(k): str(v) for k, v in (vocab.get("aliases") or {}).items()}
    book = [dict(r) for r in vocab.get("book") or () if isinstance(r, dict)]
    by_name = {str(r.get("name")): r for r in book}
    gone = {r["alias"] for r in p["retract"] if "fixed_back_to" not in r}
    for r in p["retract"]:
        if "fixed_back_to" in r:
            aliases[r["alias"]] = r["fixed_back_to"]
            continue
        aliases.pop(r["alias"], None)
        rec = by_name.get(r["alias"])
        if rec is not None:
            rec["tier"] = r["tier_after"]
            rec["left_at"] = None
    for rec in book:
        if rec.get("aliases"):
            rec["aliases"] = [a for a in rec["aliases"] if a not in gone]
    for n in p["named"]:
        rec = by_name[n["name"]]
        rec["named_across_joins"] = {"named": n["named"], "last_named": n["last_named"],
                                     "aliases": n["aliases"], "brief": "702e", "at": at,
                                     "ledger": by}
        rec["named"] = 0
        rec["last_named"] = None
    joins = list(vocab.get("joins") or ())
    joins += [{"alias": r["alias"], "keep": r["keep"], "rule": "pre_702e_flip",
               "state": "retracted", "retracted_at": at, "ledger": by,
               "tier_after": r.get("fixed_back_to") or r["tier_after"]}
              for r in p["retract"]]
    vocab.update(aliases=aliases, book=book, pending_joins=[], joins=joins)
    store.set("state", VOCAB_KEY, {"json": vocab}, writer=WRITER)
    standing = _json(store, STANDING_KEY)
    if standing is not None:
        standing = dict(standing)
        standing["joins_was"] = standing.get("joins") or []
        standing["joins"] = []
        store.set("state", STANDING_KEY, {"json": standing}, writer=WRITER)
    return {"written": True, "ledger": by, **p}


def main(argv: list[str] | None = None, *, active: Callable[[], bool] = stage_active) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None,
                    help="JOINS,PENDING from the dry run; with --apply, must match")
    args = ap.parse_args(argv)
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        dry = plan(store)
    if not args.apply:
        print(json.dumps({"dry_run": True, "joins_to_retract": counts(dry)[0],
                          "pending_to_discard": counts(dry)[1], **dry},
                         indent=1, ensure_ascii=False))
        return 0
    if active():
        print("refused: perception's unit is active; stop it first (the stage "
              "rewrites the row every 60 s)", file=sys.stderr)
        return 2
    expect = tuple(int(x) for x in args.expect.split(",")) if args.expect else None
    with Store.open(args.db) as store:
        out = apply(store, expect=expect, dry=dry)
    print(json.dumps({"dry_run": False, "joins_retracted": counts(out)[0],
                      "pending_discarded": counts(out)[1], **out},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
