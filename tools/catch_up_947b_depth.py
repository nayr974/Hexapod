#!/usr/bin/env python3
"""Brief 947b: THE DEPTH, a dry run by name, then an apply that flips the readers.

docs/research/taste-depth-design-2026-12-11.md 3.2 Part B (Migration), with
planning's restatement: every occasion enters with ONE fixed `s`; there is
NO journaled strength pass and no model call in either mode.

THE OCCASIONS are rebuilt from the ledger's verdict rows (`taste.
verdict_shadow`, minted, not `same_occasion`), not the rows' truncated
evidence lists: each is put on the row its key was written under (the plain
key for a thing in the room, `concept::` else; the other prefix when only
that row is held), grouped into exchanges (the row's `exchange`, else
`taste_origin.exchange_start` over the turns), one occasion per row per
exchange, at the exchange's OWN time (its first turn's stamp). Its sign is
the verdict's, or the row's own where the 12-11 pass corrected the row's
sign (`sign_was`). A turn the ledger does not reach (before its first
verdict row) is taken from the row's own evidence and receipts, marked
`from: row`, for a row written by the miner (an opinion's promoted copy
takes none of its own). `K` and `R` are the replay (`taste.replay_all`: a
survivor's occasions are its own and its joined rows'). NOTHING DELETED.

BRIEF 970: an exchange is ONE occasion of a taste across its joined rows
(the later row's is marked `same_exchange_of`), and an occasion whose robot
line repeats an earlier occasion's of the same taste (968's same-words rule)
is marked `repeat_of`; both are kept on the row, move no depth and are not
counted in `occasions` (`totals`: `same_exchange`, `repeats`).

DRY RUN (`--dry-run`), the store opened READ-ONLY (`Store.open_read_only`),
nothing written: the thirty deepest and the thirty shallowest held tastes by
name, each with sign, L, K, R, F and its occasion count, and the totals
(`occasions` is what `--expect` must be).

APPLY (`--apply --expect N`): refused while `brain.service` is active, and
unless the occasions rebuilt on the store it writes number exactly N; then
one guarded write of `mind.taste` (every row its `occasions` and `depth`, the
row's `depth_on` mark: FROM HERE THE READERS READ THE DEPTH) and one
`taste.depth_applied` ledger row. Undo: clear `depth_on` (the old fields are
all still on every row).

USAGE
    tools/catch_up_947b_depth.py --dry-run [--json OUT.json] [--db PATH] [--env PATH]
    tools/catch_up_947b_depth.py --apply --expect N [--db PATH] [--env PATH]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
BRAIN_UNIT = "brain.service"
SHOWN = 30
APPLIED_EVENT = "depth_applied"


def env_value(path: str | Path, name: str) -> str:
    """ONE name's value from an env file, by a non-executing parser."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return ""
    for line in lines:
        text = line.strip()
        if text.startswith("export "):
            text = text[len("export "):].strip()
        if text.startswith(f"{name}="):
            return text.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def live_session(env: str | Path) -> str:
    from brain.mind_loop.loop import MindConfig

    return env_value(env, "BRAIN_SESSION_ID") or MindConfig().session_id


def brain_active() -> str:
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


# ------------------------------------------------------------------ reads

def verdict_rows(store: Any) -> list[dict[str, Any]]:
    """Every `taste.verdict_shadow` ledger row, in id order."""
    rows = store.query("ledger", where={"source": "taste"}, order="id asc", limit=10_000_000)
    out = []
    for r in rows or ():
        body = r.get("json") if isinstance(r.get("json"), Mapping) else {}
        if body.get("event") == "verdict_shadow":
            out.append(dict(body))
    return out


def turn_reader(store: Any, session_id: str) -> tuple[Callable[[Any], float | None],
                                                       Callable[[Any], int | None]]:
    """`time_of(turn id)` and `exchange_of(turn id)`, each memoised."""
    from mind import taste_origin

    times: dict[int, float | None] = {}
    starts: dict[int, int | None] = {}

    def time_of(ref: Any) -> float | None:
        try:
            key = int(ref)
        except (TypeError, ValueError):
            return None
        if key not in times:
            got = list(store.query("turns", where={"id": key}, limit=1) or ())
            times[key] = taste_origin._stamp(got[0].get("ts")) if got else None
        return times[key]

    def exchange_of(ref: Any) -> int | None:
        try:
            key = int(ref)
        except (TypeError, ValueError):
            return None
        if key not in starts:
            starts[key] = taste_origin.exchange_start(store, session_id=session_id, ref=key)
        return starts[key]

    return time_of, exchange_of


def line_reader(store: Any) -> Callable[[Any], str | None]:
    """BRIEF 970: `line_of(turn id)`, the robot's line as the miner reads it
    (`taste.spoken_text`, else the stored text), memoised."""
    from mind import taste

    lines: dict[int, str | None] = {}

    def line_of(ref: Any) -> str | None:
        try:
            key = int(ref)
        except (TypeError, ValueError):
            return None
        if key not in lines:
            got = list(store.query("turns", where={"id": key}, limit=1) or ())
            lines[key] = (taste.spoken_text(got[0]) or str(got[0].get("text") or "")) \
                if got else None
        return lines[key]

    return line_of


# ------------------------------------------------------------------ the plan (pure)

def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _row_sign(row: Mapping[str, Any]) -> int:
    try:
        return 1 if float(row.get("charge") or 0.0) >= 0 else -1
    except (TypeError, ValueError):
        return 1


def placed_key(targets: Mapping[str, Any], target: Any, concept: bool) -> str | None:
    """The row a verdict was written under, or None (no row holds it)."""
    from mind.common import slug

    from mind import taste

    bare = slug(str(target or ""))
    if not bare:
        return None
    key = (taste.CONCEPT_PREFIX + bare) if concept else bare
    for k in (key, bare if concept else taste.CONCEPT_PREFIX + bare):
        if isinstance(targets.get(k), Mapping):
            return k
    return None


def rebuild(targets: Mapping[str, Any], verdicts: Sequence[Mapping[str, Any]], *,
            time_of: Callable[[Any], float | None],
            exchange_of: Callable[[Any], int | None],
            line_of: Callable[[Any], str | None] | None = None) -> dict[str, Any]:
    """Every row's occasions from the ledger (and, before the ledger, the
    row's own refs). `{"occasions": {key: [occ, ...]}, "totals": {...}}`.

    BRIEF 970: then each TASTE's occasions (its survivor's whole group, the
    rows joined into it too) are read oldest first and one that is not a new
    occasion is KEPT AND MARKED (`taste.mark_of`): its exchange already held
    by another row of the taste (`same_exchange_of`), or its robot line
    (`line_of`) the same words as an earlier occasion's (`repeat_of`; 968's
    rule). `totals["occasions"]` counts the unmarked only."""
    from mind import taste

    per: dict[str, dict[Any, dict[str, Any]]] = {}
    totals = {"verdict_rows": 0, "minted": 0, "same_occasion": 0, "unplaced": 0,
              "from_ledger": 0, "from_row": 0, "untimed": 0, "lines_in_one": 0,
              "same_exchange": 0, "repeats": 0}

    def put(key: str, turn: int, sign: int, words: str, source: str,
            ex: int | None = None) -> None:
        row = targets[key]
        if ex is None:  # the verdict row's own exchange wins over a re-read
            ex = exchange_of(turn)
        ex = turn if ex is None else ex
        at = time_of(ex)
        at = time_of(turn) if at is None else at
        if at is None:
            totals["untimed"] += 1
            return
        if row.get("sign_was"):
            sign = _row_sign(row)  # the 12-11 pass corrected this row's sign
        slot = per.setdefault(key, {})
        if ex in slot:
            if turn not in slot[ex]["turns"]:
                slot[ex]["turns"].append(turn)
            totals["lines_in_one"] += 1
            return
        slot[ex] = {"key": key, "at": at, "sign": sign, "exchange": ex, "turns": [turn],
                    "words": words, "origin": row.get("origin"), "primed": False,
                    "from": source, taste.LINE: (line_of(turn) or "") if line_of else ""}
        totals["from_" + source] += 1

    first_ledger: int | None = None
    for v in verdicts:
        totals["verdict_rows"] += 1
        turn = _int(v.get("id"))
        if turn is not None:
            first_ledger = turn if first_ledger is None else min(first_ledger, turn)
        if not v.get("minted"):
            continue
        totals["minted"] += 1
        if v.get("same_occasion"):
            totals["same_occasion"] += 1
            continue
        key = placed_key(targets, v.get("target"), bool(v.get("concept")))
        if key is None or turn is None:
            totals["unplaced"] += 1
            continue
        put(key, turn, 1 if int(v.get("polarity") or 0) > 0 else -1,
            str(v.get("target") or ""), "ledger", ex=_int(v.get("exchange")))

    #: Before the ledger: the row's own refs, for a row the miner wrote.
    for key, row in targets.items():
        if not isinstance(row, Mapping) or str(row.get("src") or "") == "opinion":
            continue
        felt_of = {_int(r.get("moment_id")): r.get("felt") for r in row.get("receipts") or ()
                   if isinstance(r, Mapping)}
        refs = {*(_int(t) for t in row.get("evidence") or ()), *felt_of}
        for turn in sorted(t for t in refs if t is not None):
            if first_ledger is not None and turn >= first_ledger:
                continue
            felt = felt_of.get(turn)
            sign = (1 if float(felt) >= 0 else -1) if isinstance(felt, (int, float)) \
                else _row_sign(row)
            put(str(key), turn, sign, str(row.get("label") or key), "row")
    occ = {k: sorted(v.values(), key=lambda o: o["at"]) for k, v in per.items()}
    groups: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for key, held in occ.items():
        groups.setdefault(taste.survivor(targets, key), []).extend((key, o) for o in held)
    for pairs in groups.values():
        earlier: list[tuple[str, Mapping[str, Any]]] = []
        for key, o in sorted(pairs, key=lambda p: (p[1]["at"], p[1]["turns"][0], p[0])):
            mark = taste.mark_of(earlier, key, o)
            if not mark:
                earlier.append((key, o))
                continue
            o.update(mark)
            totals["same_exchange" if taste.SAME_EXCHANGE_OF in mark else "repeats"] += 1
    totals["occasions"] = sum(1 for v in occ.values() for o in v if taste.counted(o))
    totals["rows_with_occasions"] = len(occ)
    return {"occasions": occ, "totals": totals}


def depth_state(state: Mapping[str, Any], rebuilt: Mapping[str, Any], *, now: float,
                cfg: Mapping[str, float] | None = None) -> dict[str, Any]:
    """The whole row as the apply writes it: every row its rebuilt
    occasions (and any live ones of other exchanges), the replay, the mark,
    the lines. Pure."""
    from mind.common import iso

    from mind import taste

    out =json.loads(json.dumps(state))
    targets = out.setdefault("targets", {})
    for key, row in targets.items():
        if not isinstance(row, dict):
            continue
        mine = [dict(o) for o in (rebuilt["occasions"].get(key) or ())]
        seen = {o["exchange"] for o in mine}
        live = [o for o in row.get(taste.OCCASIONS) or ()
                if isinstance(o, Mapping) and o.get("exchange") not in seen]
        row[taste.OCCASIONS] = sorted([*mine, *live], key=lambda o: float(o.get("at") or 0.0))
    taste.replay_all(out, cfg)
    out[taste.DEPTH_ON] = {"at": iso(now), "by": "947b",
                           "occasions": rebuilt["totals"]["occasions"]}
    taste.refresh_lines(out, now=now)
    return out


def held_view(state: Mapping[str, Any], *, now: float) -> list[dict[str, Any]]:
    """Every held taste (not retired, not joined) with its numbers."""
    from mind import taste

    out = []
    for key, row in (state.get("targets") or {}).items():
        if not isinstance(row, Mapping) or taste.retired(row) or row.get(taste.JOINED):
            continue
        v = taste.depth_view(row, now)
        out.append({"key": str(key), "label": str(row.get("label") or key),
                    "sign": v["sign"], "L": v["L"], "K": v["K"], "R": v["R"], "F": v["F"],
                    "occasions": v["occasion_count"]})
    return out


def report(state: Mapping[str, Any], rebuilt: Mapping[str, Any], *, now: float,
           cfg: Mapping[str, float] | None = None) -> dict[str, Any]:
    after = depth_state(state, rebuilt, now=now, cfg=cfg)
    held = held_view(after, now=now)
    with_occ = [h for h in held if h["occasions"]]
    deep = sorted(with_occ, key=lambda h: (-(h["L"] or 0.0), h["label"]))
    shallow = sorted(with_occ, key=lambda h: ((h["L"] or 0.0), h["label"]))
    totals = {**rebuilt["totals"], "held": len(held), "held_with_occasions": len(with_occ),
              "held_kept": sum(1 for h in held if (h["K"] or 0.0) > 0.0),
              "line": after.get("line") or ""}
    return {"dry_run": True, "mode": "947b-depth", "totals": totals,
            "deepest": deep[:SHOWN], "shallowest": shallow[:SHOWN]}


def render(got: Mapping[str, Any]) -> str:
    lines = [f"totals: {json.dumps(got['totals'], ensure_ascii=False)}", ""]
    for title in ("deepest", "shallowest"):
        lines.append(f"THE {SHOWN} {title.upper()} (name, sign, L, K, R, F, occasions)")
        for h in got[title]:
            sign = "+" if (h["sign"] or 0) > 0 else "-"
            lines.append(f"  {h['label']}\t{sign}\tL {h['L']:.3f}\tK {h['K']:.3f}\t"
                         f"R {h['R']:.3f}\tF {h['F']:.3f}\t{h['occasions']}")
        lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ the modes

def dry_run(store: Any, *, session_id: str, now: float) -> dict[str, Any]:
    from mind import taste, taste_depth

    state = taste.load(store)
    time_of, exchange_of = turn_reader(store, session_id)
    rebuilt = rebuild(state.get("targets") or {}, verdict_rows(store),
                      time_of=time_of, exchange_of=exchange_of, line_of=line_reader(store))
    return report(state, rebuilt, now=now, cfg=taste_depth.read(store))


def apply(db: str, *, session_id: str, expect: int | None, now: float,
          active: Callable[[], str] = brain_active) -> dict[str, Any]:
    from brain.store import Store
    from mind.common import append_ledger, row_writer

    from mind import taste, taste_depth

    if expect is None:
        raise SystemExit("refused: --apply needs --expect N (the dry run's occasions)")
    word = active()
    if word not in ("inactive", "failed"):
        raise SystemExit(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: it "
                         "holds the taste row and would write over this")
    def checked(store: Any) -> dict[str, Any]:
        state = taste.load(store)
        if taste.depth_on(state):
            raise SystemExit("refused: the depth apply has already run on this store")
        time_of, exchange_of = turn_reader(store, session_id)
        got = rebuild(state.get("targets") or {}, verdict_rows(store),
                      time_of=time_of, exchange_of=exchange_of, line_of=line_reader(store))
        if got["totals"]["occasions"] != expect:
            raise SystemExit(f"refused: the rebuild finds {got['totals']['occasions']} "
                             f"occasions; --expect is {expect}")
        return got

    with Store.open_read_only(db) as store:
        checked(store)  # refused before the store is opened for writing
    with Store.open(db) as store:
        rebuilt = checked(store)
        cfg = taste_depth.read(store)

        @row_writer
        def write(s: Any) -> dict[str, Any]:
            whole = depth_state(taste.load(s), rebuilt, now=now, cfg=cfg)
            taste.save(s, whole)
            return whole

        whole = write(store)
        append_ledger(store, taste.LEDGER_SOURCE, {
            "event": APPLIED_EVENT, **{k: v for k, v in rebuilt["totals"].items()},
            "rows": len(whole.get("targets") or {}), "ts": now}, writer=taste.WRITER)
    return {"dry_run": False, "mode": "947b-depth-apply", "totals": rebuilt["totals"],
            "line": whole.get("line") or ""}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    ap.add_argument("--expect", type=int, default=None)
    ap.add_argument("--json", default="")
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    args = ap.parse_args(argv)
    session = live_session(args.env)
    if args.apply:
        got = apply(args.db, session_id=session, expect=args.expect, now=time.time())
        print(json.dumps(got, indent=2, ensure_ascii=False))
        return 0
    from brain.store import Store

    with Store.open_read_only(args.db) as store:
        got = dry_run(store, session_id=session, now=time.time())
    if args.json:
        Path(args.json).write_text(json.dumps(got, indent=2, ensure_ascii=False) + "\n",
                                   encoding="utf-8")
    print(render(got))
    return 0


if __name__ == "__main__":
    sys.exit(main())
