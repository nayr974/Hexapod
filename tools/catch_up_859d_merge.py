#!/usr/bin/env python3
"""Brief 859d (c): the asks on one subject, folded into one by the new code
path, and the kept notes a repeat pushed out, offered back.

personality.md 4 (the ask paragraph), audit rows 4.2 and 3.4. Before 859d
four asks on his one subject ("a new name for itself") were kept as four:
t55029 (the backstop, 12-06 19:29Z), t55084 (the reply's `think_over` on his
turn 55084, the shared-word rule finding no match), t55227 and t55255 (his
word to keep thinking, 12-07 00:20Z and 00:36Z, each opened as new). And an
ask's twelve kept notes were a rolling window into which a note repeating a
kept one in other words still entered, pushing out the reflections of the
22:50:36Z pass (run rdaa52420c313).

THE SAME CODE THE LIVE ROUTE RUNS. Each `--merge SRC:DST` is
`mind.asked.merge_plan`: SRC's turns, runs and sources onto DST; HIS WORDS
on SRC onto DST's own list, apart from the twelve and never pushed out
(`asked.add_his`: the words of each asking turn of SRC that carry more than
the asking, and, for his word to keep at it, his words in the exchange just
before it, `asked.his_lines_from`, as the backstop takes them); DST open
again if SRC was still being worked (what it came to kept as a note); SRC
kept as `merged`, naming DST. Nothing is deleted. Each `--restore RUN:ID`
offers the lines that pass kept (its NOTE, REFLECT, REMEMBER and IDEA lines
and its closing THOUGHT, parsed from its reply as the pass parsed them).

THE NOTES (planning's ruling, 859d): every note on DST and on each SRC and
every restored line, in ONE rebuild (`asked.rebuild_notes`): repeats leave
first (854b's check, 707's embedder in process), then the NEWEST twelve
distinct stay. Every note that leaves is named in full in the dry run and in
the first merge's ledger row.

DRY RUN IS THE DEFAULT: it reads, plans on a copy and prints what it would
write. Its rows come from the store opened read-only (`--db`) or from a rows
file (`--rows`, the reads below as JSON, made over ssh mode=ro on a box
without the store). `--apply --expect N` (N merges, from the dry run) is
REFUSED while `brain.service` is active (`systemctl --user is-active`: the
brain holds `mind.asked` and a write under it can be undone); with the brain
stopped it writes through the store (`Store.open`, `cas_update`): ONE row
write, one `asked.merged` ledger row per fold naming both ids, an
`asked.notes_rebuilt` row per restore, an `asked.reopened` row for a DST
open again, each SRC's agenda item taken off. No row is deleted.

THE READS (`--rows` holds their results under these keys):
    state:      SELECT json FROM state WHERE key='mind.asked'
    turns:      SELECT id, ts, role, source, session_id, run_id, text FROM turns
                WHERE session_id='reachy' AND id BETWEEN <each SRC turn - 40>
                AND <that turn>
    replies:    SELECT run_id, ts, text FROM turns WHERE role='assistant'
                AND run_id IN (<each --restore RUN>)
    passes:     SELECT json_extract(json,'$.run_id') AS run_id,
                json_extract(json,'$.at') AS at FROM ledger WHERE source='route'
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
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
DEFAULT_MERGES = ["t55084:t55029", "t55227:t55029", "t55255:t55029"]
DEFAULT_RESTORES = ["rdaa52420c313:t55029"]
BY = "catch_up_859d"
BRAIN_UNIT = "brain.service"
NOTED_KINDS = ("NOTE", "REFLECT", "REMEMBER", "IDEA")
TURNS_BEFORE = 40


def _pairs(values: list[str]) -> list[tuple[str, str]]:
    out = []
    for v in values:
        a, sep, b = v.partition(":")
        if not sep or not a.strip() or not b.strip():
            raise SystemExit(f"refused: {v!r} is not A:B")
        out.append((a.strip(), b.strip()))
    return out


class StoreRows:
    """The reads from a store (read-only for the dry run)."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def state(self) -> dict[str, Any]:
        from mind import asked

        return asked.copy_state(self.store)

    def turn(self, ident: int) -> dict[str, Any] | None:
        got = self.store.query("turns", where={"id": int(ident)}, limit=1)
        return dict(got[0]) if got else None

    def before(self, row: dict[str, Any]) -> list[dict[str, Any]]:
        return [dict(r) for r in self.store.query(
            "turns", where={"session_id": str(row.get("session_id") or ""),
                            "id": {"<": int(row["id"])}}, order="id desc", limit=TURNS_BEFORE)]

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
    """The reads from a rows file (dry run only)."""

    def __init__(self, path: str) -> None:
        self.rows = json.loads(Path(path).read_text())
        self.turns = {int(r["id"]): dict(r) for r in self.rows.get("turns") or ()}

    def state(self) -> dict[str, Any]:
        from mind import asked

        got = self.rows.get("state")
        got = json.loads(got) if isinstance(got, str) else dict(got or {})
        return asked._shape(copy.deepcopy(got))

    def turn(self, ident: int) -> dict[str, Any] | None:
        return self.turns.get(int(ident))

    def before(self, row: dict[str, Any]) -> list[dict[str, Any]]:
        return [self.turns[k] for k in sorted(self.turns, reverse=True)
                if k < int(row["id"]) and self.turns[k].get("session_id")
                == row.get("session_id")][:TURNS_BEFORE]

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


def his_on(rows: Any, item: dict[str, Any]) -> list[dict[str, Any]]:
    """His words on an ask, as the built path takes them at a join: each
    asking turn's own (when it carries more than the asking) and, for his
    word to keep at it, his words in the exchange just before it."""
    from mind import asked

    out: list[dict[str, Any]] = []
    for t in item.get("turns") or ():
        row = rows.turn(int(t))
        if row is None:
            continue
        if asked.continues(row.get("text")):
            out += asked.his_lines_from(rows.before(row), row)
        own = asked.his_words(row)
        if own is not None:
            out.append(own)
    return out


def plan(rows: Any, state: dict[str, Any], merges: list[tuple[str, str]],
         restores: list[tuple[str, str]], emb: Any, *, now: float) -> dict[str, Any]:
    """Every change, made on `state` (changed in place)."""
    from mind import asked

    restored = restored_notes(rows, restores)
    his = {src: his_on(rows, asked.find(state, src) or {}) for src, _dst in merges}
    texts: list[str] = []
    for item in state.get(asked.ITEMS) or ():
        texts += [str(n.get("text") or "") for n in item.get("notes") or ()]
        came = item.get("came_to") or {}
        texts.append(str(came.get("text") or "") if isinstance(came, dict) else "")
    for notes in restored.values():
        texts += [str(n.get("text") or "") for n in notes]
    texts = asked.embed_lines(t for t in texts if t)
    vectors = dict(zip(texts, ([float(x) for x in v] for v in emb.encode(texts)),
                       strict=True))
    out: dict[str, Any] = {"merges": [], "restores": [], "left": []}
    #: ONE rebuild per DST: every SRC's notes and the restored lines are
    #: offered at its first merge, so a note is judged against all of them.
    pooled: dict[str, list[dict[str, Any]]] = {}
    for src, dst in merges:
        pooled.setdefault(dst, [])
        a = asked.find(state, src)
        if a is None:
            raise SystemExit(f"refused: no ask {src}")
        pooled[dst] += [dict(n) for n in a.get("notes") or ()]
    for ident, notes in restored.items():
        pooled.setdefault(ident, [])
        pooled[ident] += notes
    first: set[str] = set()
    for src, dst in merges:
        offered = pooled[dst] if dst not in first else []
        first.add(dst)
        got = asked.merge_plan(state, src, dst, now=now, vectors=vectors,
                               his_notes=his[src], notes=offered)
        if got is None:
            raise SystemExit(f"refused: {src} cannot join {dst} (both must be held)")
        out["merges"].append(got)
        out["left"] += got["left"]
    for ident, notes in restored.items():
        item = asked.find(state, ident)
        if item is None:
            raise SystemExit(f"refused: no ask {ident} to restore notes onto")
        if ident not in first:
            got = asked.rebuild_notes(item, notes, vectors=vectors)
            out["left"] += got["left"]
        window = {n.get("text") for n in item.get("notes") or ()}
        out["restores"].append({"id": ident, "runs": sorted({n["run_id"] for n in notes}),
                                "offered": len(notes),
                                "in_window": sum(1 for n in notes if n["text"] in window)})
    return out


def words(state: dict[str, Any], done: dict[str, Any]) -> str:
    from mind import asked

    lines = []
    for m in done["merges"]:
        lines.append(f"merge   asked.{m['id']} -> asked.{m['into']}: his words +"
                     f"{m['his_added']}, reopened={m['reopened']}, turns {m['turns']}")
    for r in done["restores"]:
        lines.append(f"restore {r['runs']} onto asked.{r['id']}: {r['offered']} lines "
                     f"offered, {r['in_window']} in the twelve")
    lines.append(f"notes that leave the twelve: {len(done['left'])}")
    for x in done["left"]:
        lines.append(f"    {x['why']:6} {x.get('at')} {str(x.get('run_id') or '')[:14]:14} "
                     f"{str(x['text'])[:90]!r}")
    for ident in sorted({m["into"] for m in done["merges"]} | {r["id"] for r in done["restores"]}):
        item = asked.find(state, ident) or {}
        lines.append(f"asked.{ident} after: state={item.get('state')}, "
                     f"{len(item.get(asked.HIS) or ())} words of his, "
                     f"{len(item.get('notes') or ())} notes kept")
        for h in item.get(asked.HIS) or ():
            lines.append(f"    his   {h.get('turn')} {str(h.get('text'))[:90]!r}")
        for n in item.get("notes") or ():
            lines.append(f"    {str(n.get('kind')):7} {n.get('at')} "
                         f"{str(n.get('run_id') or '')[:14]:14} {str(n.get('text'))[:70]!r}")
    lines.append(f"N (merges) = {len(done['merges'])}")
    return "\n".join(lines)


def brain_active() -> str:
    """`systemctl --user is-active brain.service`'s word ("active",
    "inactive", "failed", ...)."""
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def apply(db: str, merges: list[tuple[str, str]], restores: list[tuple[str, str]], *,
          expect: int, now: float) -> dict[str, Any]:
    from brain.store import Store
    from mind.common import cas_update

    from mind import asked

    word = brain_active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain (and "
                         "perception) first: the brain holds mind.asked and would undo this")
    emb = embedder()
    with Store.open(db) as store:
        rows = StoreRows(store)
        planned = plan(rows, rows.state(), merges, restores, emb, now=now)
        if len(planned["merges"]) != int(expect):
            raise SystemExit(f"refused: the plan merges {len(planned['merges'])}, not "
                             f"--expect {expect}")
        done: dict[str, Any] = {}

        def op(state: dict[str, Any]) -> None:
            done.clear()
            done.update(plan(rows, state, merges, restores, emb, now=now))

        wrote = cas_update(store, asked.STATE, [op], writer=asked.WRITER, shape=asked._shape)
        if wrote is None:
            raise SystemExit("refused: the row could not be written (it moved too often)")
        for r in done["restores"]:
            asked._ledger(store, {"event": asked.EV_NOTES, "id": r["id"], "by": BY,
                                  "runs": r["runs"], "offered": r["offered"],
                                  "in_window": r["in_window"]})
        for m in done["merges"]:
            asked._ledger(store, asked.merged_row(m, by=BY))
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
                    help=f"RUN:ID, that pass's kept lines offered on ID "
                         f"(default {DEFAULT_RESTORES})")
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
        done = plan(rows, state, merges, restores, embedder(), now=now)
    else:
        from brain.store import Store

        with Store.open_read_only(args.db) as store:
            rows = StoreRows(store)
            state = rows.state()
            done = plan(rows, state, merges, restores, embedder(), now=now)
    print(json.dumps({"dry_run": True, **done}, indent=1, ensure_ascii=False)
          if args.json else words(state, done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
