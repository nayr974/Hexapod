#!/usr/bin/env python3
"""Brief 859d (c): the existing pair, joined by the new code path, and the
kept notes a repeat pushed out, restored.

personality.md 4 (the ask paragraph), audit rows 4.2 and 3.4. Before 859d
two asks on one subject were kept as two (t55029 and t55084: the reply's
`think_over` on his turn 55084 opened a second, the shared-word rule finding
no match), and an ask's twelve kept notes were a rolling window into which a
note repeating a kept one in other words still entered, pushing out the first
reflections of the 22:50:36Z pass (run rdaa52420c313).

THE SAME CODE THE LIVE ROUTE RUNS: each `--merge SRC:DST` is
`mind.asked.merge_plan` (SRC's turns, runs, sources and notes onto DST,
DST open again if SRC was still being worked, SRC kept as `merged` naming
DST, nothing deleted), and each `--restore RUN:ID` puts the lines that pass
kept (its NOTE, REFLECT, REMEMBER and IDEA lines and its closing THOUGHT,
parsed from its reply as the pass parsed them) back through
`mind.asked.rebuild_notes`: oldest first, a line that repeats one already in
(854b's check, 707's embedder in process) entering nothing, the newest
`NOTES_KEPT` kept.

DRY RUN IS THE DEFAULT: it reads, plans on a copy and prints what it would
write. Its rows come from the store opened read-only (`--db`) or from a rows
file (`--rows`, the three reads below as JSON, made over ssh mode=ro on a box
without the store). `--apply --expect N` (N merges, from the dry run) writes
through the store (`Store.open`, the brain's own `cas_update`
compare-and-set, as `catch_up_859_asks.py` writes): ONE row write, then one
`asked.merged` ledger row per pair naming both ids, one `asked.notes_rebuilt`
row per restore, an `asked.reopened` row for a DST open again, and SRC's
agenda item taken off. No row is deleted.

THE READS (`--rows` holds their results under these keys):
    state:      SELECT json FROM state WHERE key='mind.asked'
    replies:    SELECT run_id, ts, text FROM turns WHERE role='assistant'
                AND run_id IN (<each --restore RUN>)
    passes:     SELECT json_extract(json,'$.run_id'), json_extract(json,'$.at')
                FROM ledger WHERE source='route'
                AND json_extract(json,'$.event')='mind.inner_life'
                AND json_extract(json,'$.run_id') IN (<each --restore RUN>)

USAGE
    tools/catch_up_859d_merge.py [--db PATH | --rows FILE]
        [--merge t55084:t55029 ...] [--restore rdaa52420c313:t55029 ...]
        [--json] [--apply --expect N]
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
DEFAULT_MERGES = ["t55084:t55029"]
DEFAULT_RESTORES = ["rdaa52420c313:t55029"]
WRITER = "tools.catch_up_859d_merge"
BY = "catch_up_859d"
NOTED_KINDS = ("NOTE", "REFLECT", "REMEMBER", "IDEA")


def _pairs(values: list[str]) -> list[tuple[str, str]]:
    out = []
    for v in values:
        a, sep, b = v.partition(":")
        if not sep or not a.strip() or not b.strip():
            raise SystemExit(f"refused: {v!r} is not A:B")
        out.append((a.strip(), b.strip()))
    return out


class StoreRows:
    """The three reads from a store (read-only for the dry run)."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def state(self) -> dict[str, Any]:
        from mind import asked

        return asked.copy_state(self.store)

    def reply(self, run_id: str) -> tuple[str, float | None]:
        from mind.common import epoch

        rows = self.store.query("turns", where={"run_id": run_id, "role": "assistant"},
                                order="id desc", limit=1)
        at = self.store.read_sql(
            "SELECT json_extract(json,'$.at') FROM ledger WHERE source='route' "
            "AND json_extract(json,'$.event')='mind.inner_life' "
            "AND json_extract(json,'$.run_id')=? ORDER BY id DESC LIMIT 1", (run_id,))
        stamp = float(at[0][0]) if at and at[0][0] is not None else (
            epoch(rows[0].get("ts")) if rows else None)
        return (str(rows[0].get("text") or "") if rows else ""), stamp


class FileRows:
    """The three reads from a rows file (dry run only)."""

    def __init__(self, path: str) -> None:
        self.rows = json.loads(Path(path).read_text())

    def state(self) -> dict[str, Any]:
        from mind import asked

        got = self.rows.get("state")
        got = json.loads(got) if isinstance(got, str) else dict(got or {})
        return asked._shape(copy.deepcopy(got))

    def reply(self, run_id: str) -> tuple[str, float | None]:
        from mind.common import epoch

        text = next((str(r.get("text") or "") for r in self.rows.get("replies") or ()
                     if r.get("run_id") == run_id), "")
        at = next((r.get("at") for r in self.rows.get("passes") or ()
                   if r.get("run_id") == run_id), None)
        if at is None:
            at = next((epoch(r.get("ts")) for r in self.rows.get("replies") or ()
                       if r.get("run_id") == run_id), None)
        return text, (float(at) if at is not None else None)


def kept_lines(reply: str) -> list[tuple[str, str]]:
    """What a pass kept on the ask, as `note_pass` kept it: `(kind, text)`."""
    from brain.mind_loop import deliver

    _r, effects, _p, _t = deliver.parse_output(reply, effect_re=deliver.INNER_LIFE_RE)
    out = [("reflect", str(e.get("text") or e.get("subject") or "")) for e in effects
           if e.get("kind") in NOTED_KINDS]
    gist = deliver.parse_thought(reply)
    if gist:
        out.append(("thought", gist))
    return [(k, t) for k, t in out if t.strip()]


def embedder() -> Any:
    from brain.gateway.embed import BgeSmallEmbedder

    emb = BgeSmallEmbedder()
    if not emb.available():
        raise SystemExit("refused: no bge-small snapshot on this box (the repeat check's "
                         "embedder); nothing planned")
    return emb


def vectors_for(state: dict[str, Any], restored: dict[str, list[dict[str, Any]]],
                emb: Any) -> dict[str, list[float]]:
    from mind import asked

    texts: list[str] = []
    for item in state.get(asked.ITEMS) or ():
        texts += [str(n.get("text") or "") for n in item.get("notes") or ()]
    for notes in restored.values():
        texts += [str(n.get("text") or "") for n in notes]
    texts = asked.embed_lines(texts)
    return dict(zip(texts, ([float(x) for x in v] for v in emb.encode(texts)), strict=True))


def restored_notes(rows: Any, restores: list[tuple[str, str]]) -> dict[str, list[dict]]:
    """`{item id: [note, ...]}` from each named pass's reply."""
    from mind.common import truncate

    from mind import asked

    out: dict[str, list[dict[str, Any]]] = {}
    for run_id, ident in restores:
        reply, at = rows.reply(run_id)
        if not reply or at is None:
            raise SystemExit(f"refused: no reply (or no time) for pass {run_id}")
        for kind, text in kept_lines(reply):
            out.setdefault(ident, []).append(
                {"at": round(float(at), 3), "kind": kind, "run_id": run_id,
                 "text": truncate(" ".join(text.split()), asked.TEXT_CHARS)})
    return out


def plan(state: dict[str, Any], merges: list[tuple[str, str]],
         restored: dict[str, list[dict[str, Any]]], vectors: dict[str, list[float]], *,
         now: float) -> dict[str, Any]:
    """Every change, made on `state` (changed in place)."""
    from mind import asked

    out: dict[str, Any] = {"restores": [], "merges": []}
    for ident, notes in restored.items():
        item = asked.find(state, ident)
        if item is None:
            raise SystemExit(f"refused: no ask {ident} to restore notes onto")
        before = [str(n.get("text")) for n in item.get("notes") or ()]
        took = asked.rebuild_notes(item, notes, vectors=vectors)
        after = [str(n.get("text")) for n in item.get("notes") or ()]
        out["restores"].append({"id": ident, "runs": sorted({n["run_id"] for n in notes}),
                                "offered": len(notes), "entered": took,
                                "left_window": [t for t in before if t not in after]})
    for src, dst in merges:
        got = asked.merge_plan(state, src, dst, now=now, vectors=vectors)
        if got is None:
            raise SystemExit(f"refused: {src} cannot join {dst} (both must be held)")
        out["merges"].append(got)
    return out


def words(state: dict[str, Any], done: dict[str, Any]) -> str:
    from mind import asked

    lines = []
    for r in done["restores"]:
        lines.append(f"restore {r['runs']} onto asked.{r['id']}: {r['offered']} lines, "
                     f"{r['entered']} entered; {len(r['left_window'])} left the window")
        for t in r["left_window"]:
            lines.append(f"    out: {t[:90]!r}")
    for m in done["merges"]:
        lines.append(f"merge   asked.{m['id']} -> asked.{m['into']}: turns {m['turns']}, "
                     f"{m['notes_taken']} notes taken, reopened={m['reopened']}")
    for ident in sorted({m["into"] for m in done["merges"]} | {r["id"] for r in done["restores"]}):
        item = asked.find(state, ident) or {}
        lines.append(f"asked.{ident} after: state={item.get('state')}, "
                     f"{len(item.get('notes') or ())} notes kept:")
        for n in item.get("notes") or ():
            lines.append(f"    {n.get('at')} {n.get('kind'):8} {n.get('run_id', '')[:14]:14} "
                         f"{str(n.get('text'))[:80]!r}")
    lines.append(f"N (merges) = {len(done['merges'])}")
    return "\n".join(lines)


def apply(db: str, merges: list[tuple[str, str]], restores: list[tuple[str, str]], *,
          expect: int, now: float) -> dict[str, Any]:
    from brain.store import Store
    from mind.common import cas_update

    from mind import asked

    emb = embedder()
    with Store.open(db) as store:
        rows = StoreRows(store)
        restored = restored_notes(rows, restores)
        vectors = vectors_for(rows.state(), restored, emb)
        done: dict[str, Any] = {}

        def op(state: dict[str, Any]) -> None:
            done.clear()
            done.update(plan(state, merges, restored, vectors, now=now))

        planned = plan(rows.state(), merges, restored, vectors, now=now)
        if len(planned["merges"]) != int(expect):
            raise SystemExit(f"refused: the plan merges {len(planned['merges'])}, not "
                             f"--expect {expect}")
        wrote = cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
        if wrote is None:
            raise SystemExit("refused: the row could not be written (it moved too often)")
        for r in done["restores"]:
            asked._ledger(store, {"event": asked.EV_NOTES, "id": r["id"], "by": BY,
                                  "runs": r["runs"], "offered": r["offered"],
                                  "entered": r["entered"],
                                  "left_window": len(r["left_window"])})
        for m in done["merges"]:
            asked._ledger(store, {"event": asked.EV_MERGED, "id": m["id"], "into": m["into"],
                                  "by": BY, "turns": m["turns"],
                                  "notes_taken": m["notes_taken"], "reopened": m["reopened"]})
            asked._take_off_agenda(store, m["id"], now=now)
            if m["reopened"]:
                asked._reopened(store, m["into"], turn=None, by=BY, now=now)
        return {"dry_run": False, "written": True, **done}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--rows", default=None, help="the reads as JSON (dry run only)")
    ap.add_argument("--merge", action="append", default=None,
                    help=f"SRC:DST, SRC joins DST (default {DEFAULT_MERGES})")
    ap.add_argument("--restore", action="append", default=None,
                    help=f"RUN:ID, that pass's kept lines back on ID (default {DEFAULT_RESTORES})")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--expect", default=None, help="N, the dry run's merges; required to apply")
    args = ap.parse_args(argv)
    merges = _pairs(args.merge if args.merge is not None else DEFAULT_MERGES)
    restores = _pairs(args.restore if args.restore is not None else DEFAULT_RESTORES)
    now = time.time()
    if args.apply:
        if args.rows:
            print("refused: --apply writes the store; --rows is the dry run's", file=sys.stderr)
            return 2
        if args.expect is None:
            print("refused: --apply needs --expect N from the dry run", file=sys.stderr)
            return 2
        out = apply(args.db, merges, restores, expect=int(args.expect), now=now)
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 0
    if args.rows:
        rows: Any = FileRows(args.rows)
        state = rows.state()
        restored = restored_notes(rows, restores)
        done = plan(state, merges, restored, vectors_for(state, restored, embedder()), now=now)
    else:
        from brain.store import Store

        with Store.open_read_only(args.db) as store:
            rows = StoreRows(store)
            state = rows.state()
            restored = restored_notes(rows, restores)
            done = plan(state, merges, restored, vectors_for(state, restored, embedder()),
                        now=now)
    print(json.dumps({"dry_run": True, **done}, indent=1, ensure_ascii=False)
          if args.json else words(state, done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
