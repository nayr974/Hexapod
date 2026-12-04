#!/usr/bin/env python3
"""Brief 789 (3): the self-observations already written are re-resolved.

personality.md section 7 (686, the soul). Before 789 no observation of the
robot's own got evidence: the inner life's `SELF` lines cite his turn
(`turn 47985`) or a range (`turns 48040-48046`), loom hands its beat ids
(`t51309`, his turn), and a taste's receipts were made `ledger:<turn id>`;
`selfhood.resolve` took none of them as lived, so every one stood on 0 days.
789 fixed the parse, the resolve and the taste writer; this tool re-reads,
for each non-seed observation (not his view), the row it came from, where
that row can still be found from what the observation holds:

* `inner_life`: the pass turn on `selfhood.THINKING_SESSION` whose output
  has the `SELF` line with the observation's sentence (or a wording it was
  noticed again under), its refs after the bar, parsed as the pass parses.
* `loom`: the loom pass row (`reflective_pass` with a `self_offer`) whose
  thought is that sentence, its `beat_ids`.
* `taste`: the concept taste whose sentence it is, its receipts.

Each source row's refs are resolved by today's `selfhood.resolve`; an
observation is RECOVERABLE when at least one resolves to a lived row it does
not already hold. The repair adds them by `selfhood.add_evidence` (distinct
days, `DAY_GAIN`, unchanged) through `cas_row`, which SUPERSEDES the state
row with one whose history carries a `re-resolved` entry naming the brief,
the refs, the strength before and the days added; nothing is deleted, and one
`self.repaired` ledger row (source `becoming`, family `self`) names every
observation it moved. A second run offers nothing: a ref held adds nothing.

DRY RUN IS THE DEFAULT and opens the store read-only (`mode=ro`): it prints
per source `[recoverable, found but nothing lived, source row not found]`,
how many observations would stand after it, and every row.

`--apply --expect I,L,T` (the recoverable counts for inner_life, loom,
taste) re-plans on the writable store and refuses unless both the dry run's
counts and `--expect` equal it.

USAGE
    tools/repair_789_self_evidence.py [--db PATH] [--apply --expect I,L,T]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
EVENT = "self.repaired"
WRITER = "tools.repair_789_self_evidence"
SOURCES = ("inner_life", "loom", "taste")
RECOVERABLE, NOTHING_LIVED, NOT_FOUND = "recoverable", "nothing_lived", "not_found"


def _iso(wall: float) -> str:
    import datetime as _dt
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"))


def norm(text: Any) -> str:
    """The sentence as `selfhood.offer` keeps it: spaces collapsed, the first
    sentence only."""
    from mind import selfhood

    parts = selfhood.split_sentences(" ".join(str(text or "").split()))
    return parts[0] if parts else ""


def wordings(obs: Mapping[str, Any]) -> set[str]:
    """The sentence and every wording it was noticed again under."""
    out = {norm(obs.get("sentence"))}
    out |= {norm(h.get("text")) for h in obs.get("history") or ()
            if isinstance(h, Mapping) and h.get("text")}
    return out - {""}


def inner_life_refs(store: Any) -> dict[str, list[str]]:
    """Sentence -> the raw ref texts of every `SELF` line written with it on
    the inner life's own session."""
    from brain.mind_loop import deliver

    from mind import selfhood

    matcher = deliver.effect_re(deliver.INNER_LIFE_KINDS)
    rows = store.query("turns", where={"session_id": selfhood.THINKING_SESSION,
                                       "role": "assistant", "text": {"like": "%SELF%"}},
                       order="id")
    out: dict[str, list[str]] = {}
    for row in rows:
        _r, effects, _p, _t = deliver.parse_output(str(row.get("text") or ""),
                                                   effect_re=matcher)
        for e in effects:
            if e.get("kind") == "SELF":
                out.setdefault(norm(e.get("text")), []).append(str(e.get("refs") or ""))
    return out


def loom_refs(store: Any) -> dict[str, list[str]]:
    """Sentence -> the beat ids of every loom pass that offered it."""
    rows = store.query("ledger", where={"source": "loom", "event": "reflective_pass"},
                       order="id")
    out: dict[str, list[str]] = {}
    for row in rows:
        body = row.get("json")
        if not isinstance(body, Mapping) or body.get("self_offer") not in ("new", "strengthened"):
            continue
        beats = body.get("beat_ids")
        out.setdefault(norm(body.get("thought")), []).append(
            " ".join(str(b) for b in beats) if isinstance(beats, list) else "")
    return out


def taste_refs(store: Any) -> dict[str, list[str]]:
    """Sentence -> a concept taste's receipts, for both of its wordings."""
    from mind.common import read_state

    from mind import selfhood, taste

    state = read_state(store, taste.STATE) or {}
    out: dict[str, list[str]] = {}
    for key, row in (state.get("targets") or {}).items():
        if not str(key).startswith(taste.CONCEPT_PREFIX) or not isinstance(row, Mapping):
            continue
        label = str(row.get("label") or str(key).removeprefix(taste.CONCEPT_PREFIX))
        raw = " ".join(selfhood.receipt_refs(row))
        for sentence in (f"I'm drawn to {label}.", f"I'm uneasy in {label}."):
            out.setdefault(norm(sentence), []).append(raw)
    return out


def plan(store: Any, *, now: float | None = None) -> dict[str, Any]:
    from mind import selfhood

    now = time.time() if now is None else float(now)
    found = {"inner_life": inner_life_refs(store), "loom": loom_refs(store),
             "taste": taste_refs(store)}
    every = selfhood.observations(store)
    counts = {s: {RECOVERABLE: 0, NOTHING_LIVED: 0, NOT_FOUND: 0} for s in SOURCES}
    rows: list[dict[str, Any]] = []
    after: dict[str, dict[str, Any]] = {}
    for oid, obs in sorted(every.items()):
        origin = str(obs.get("origin") or "")
        if origin not in SOURCES or obs.get("his_view"):
            continue
        raws = [r for w in sorted(wordings(obs)) for r in found[origin].get(w, ())]
        if not raws:
            counts[origin][NOT_FOUND] += 1
            rows.append({"obs": oid, "origin": origin, "status": NOT_FOUND})
            continue
        held = {str(e.get("ref")) for e in obs.get("evidence") or ()}
        refs = list(dict.fromkeys(r for raw in raws for r in selfhood.parse_refs(raw)))
        items: dict[str, dict[str, Any]] = {}
        for ref in refs:
            got = selfhood.resolve(store, ref)
            if got is not None and got["ref"] not in held:
                items.setdefault(got["ref"], got)
        status = RECOVERABLE if items else NOTHING_LIVED
        counts[origin][status] += 1
        moved = json.loads(json.dumps(obs))
        days = selfhood.add_evidence(moved, items.values(), now=now) if items else 0
        after[oid] = moved
        rows.append({"obs": oid, "origin": origin, "status": status, "raw": raws[:4],
                     "refs": refs, "lived": sorted(items), "days": days,
                     "distinct_days": sorted(selfhood._days(moved))})
    whole = {**every, **after}
    stand = selfhood.standing(whole, now)
    own = {oid for oid in stand if str(whole[oid].get("origin")) != selfhood.ORIGIN_SEED}
    return {"counts": [counts[s][RECOVERABLE] for s in SOURCES], "by_source": counts,
            "would_stand": len(stand), "own_would_stand": sorted(own), "rows": rows}


def apply(store: Any, *, expect: tuple[int, ...] | None = None,
          dry: Mapping[str, Any] | None = None, now: float | None = None) -> dict[str, Any]:
    from mind.common import append_ledger, cas_row

    from mind import selfhood

    now = time.time() if now is None else float(now)
    p = plan(store, now=now)
    if dry is not None and p["counts"] != list(dry["counts"]):
        raise SystemExit(f"refused: the store now gives {p['counts']}, the dry run read "
                         f"{list(dry['counts'])}")
    if expect is not None and p["counts"] != list(expect):
        raise SystemExit(f"refused: the store gives {p['counts']}, --expect said "
                         f"{list(expect)}")
    moved: list[dict[str, Any]] = []
    for r in p["rows"]:
        if r["status"] != RECOVERABLE:
            continue
        items = [e for e in (selfhood.resolve(store, ref) for ref in r["refs"]) if e]

        def change(row: dict[str, Any] | None, items=items, r=r) -> dict[str, Any] | None:
            if row is None:
                return None
            before = round(selfhood.strength(row, now), 4)
            held = len(row.get("evidence") or ())
            days = selfhood.add_evidence(row, items, now=now)
            if len(row.get("evidence") or ()) == held:
                return None
            row.setdefault("history", []).append({
                "at": _iso(now), "event": "re-resolved", "by": WRITER, "brief": "789",
                "refs": r["refs"], "days": days, "strength_before": before,
                "strength": round(selfhood.strength(row, now), 4)})
            return row

        got = cas_row(store, selfhood.OBS_PREFIX + r["obs"], change, writer=WRITER)
        if got is not None:
            moved.append({"obs": r["obs"], "origin": r["origin"],
                          "days": sorted(selfhood._days(got)),
                          "strength": round(selfhood.strength(got, now), 4)})
    if not moved:
        return {"written": False, **p}
    by = append_ledger(store, selfhood.LEDGER_SOURCE, {
        "event": EVENT, "family": "self", "brief": "789", "at": _iso(now),
        "offered": p["counts"], "by_source": p["by_source"], "moved": moved,
        "why": "the refs its writers handed over now resolve to the lived rows (789)"},
        writer=WRITER)
    return {"written": True, "ledger": by, "moved": len(moved), **p}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="I,L,T from the dry run; required to apply")
    ap.add_argument("--rows", action="store_true", help="print every row, not only counts")
    args = ap.parse_args(argv)
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        dry = plan(store)
    shown = dry if args.rows else {k: v for k, v in dry.items() if k != "rows"}
    if not args.apply:
        print(json.dumps({"dry_run": True, **shown}, indent=1, ensure_ascii=False, default=str))
        return 0
    if not args.expect:
        print("refused: --apply needs --expect I,L,T from the dry run", file=sys.stderr)
        return 2
    expect = tuple(int(x) for x in args.expect.split(","))
    with Store.open(args.db) as store:
        out = apply(store, expect=expect, dry=dry)
    out = out if args.rows else {k: v for k, v in out.items() if k != "rows"}
    print(json.dumps({"dry_run": False, **out}, indent=1, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
