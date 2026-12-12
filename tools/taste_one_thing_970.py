#!/usr/bin/env python3
"""Brief 970 (3): ONE TASTE, ONE THING -- how near a taste's occasions are to
each other. READ-ONLY, no model call, NO FLOOR CHOSEN (planning rules after
reading the list).

Two halves, so the store is read on its own box and the embedding runs on
gx10-2:

EXPORT (`--export OUT.json`, or `-` for stdout; on gx10-1, the store opened
READ-ONLY by `Store.open_read_only`, nothing written): 947b's rebuild with
970's marks (`tools/catch_up_947b_depth.py`: `rebuild`, `depth_state`), and
for every held taste (not retired, not joined) with TWO OR MORE counted
occasions over its survivor's group (its own and its joined rows', one per
exchange, `same_exchange_of` and `repeat_of` left out): its key, label, K
(from 947b's replay) and each occasion's exchange, first robot turn, HIS LINE
and THE ROBOT'S LINE. Only the taste row, the verdict rows and turns are
read (no perception, person or face data).

  * the robot's line: the `turns.text` of the occasion's first turn (the
    line the verdict was mined from), as stored;
  * his line: the `turns.text` of the LAST `role='user'` turn of the live
    session before that turn and inside its exchange (id at or over the
    exchange's first turn), as stored; none when the exchange holds none.

NEARNESS (`--nearness IN.json`; on gx10-2): each occasion's EXCHANGE TEXT
(`exchange_text`: his line, one newline, the robot's line; the robot's line
alone when he has none) embedded with the repo's `BgeSmallEmbedder` (its 512
tokens, truncated), every pair's cosine within a taste, and ONE list sorted
by the LOWEST pair cosine (ascending): label, occasion count, lowest and
median pair cosine, K.

USAGE
    ssh ryan@192.168.88.1 'cd /home/ryan/repos/Hexapod && nice -n 19 env UV_NO_SYNC=1 \\
        uv run python tools/taste_one_thing_970.py --export -' > rows970.json
    tools/taste_one_thing_970.py --nearness rows970.json [--json OUT.json]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from itertools import combinations
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"


def depth_tool() -> Any:
    """`tools/catch_up_947b_depth.py`, loaded by path."""
    name = "catch_up_947b_depth"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ export

def taste_occasions(after: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every held taste with two or more counted occasions over its group:
    `{key, label, K, occasions: [{key, exchange, turn, at}]}`, one per
    exchange, oldest first. Pure on the state `depth_state` returns."""
    from mind import taste

    targets = after.get("targets") or {}
    out = []
    for key, row in targets.items():
        if not isinstance(row, Mapping) or taste.retired(row) or row.get(taste.JOINED):
            continue
        seen: set[Any] = set()
        occ = []
        for k, o in taste.group_occasions(targets, str(key)):
            if o.get("exchange") in seen or not o.get("turns"):
                continue
            seen.add(o.get("exchange"))
            occ.append({"key": k, "exchange": o.get("exchange"), "turn": o["turns"][0],
                        "at": o.get("at")})
        if len(occ) < 2:
            continue
        out.append({"key": str(key), "label": str(row.get("label") or key),
                    "K": taste.depth_view(row)["K"], "occasions": occ})
    return sorted(out, key=lambda t: t["key"])


def texts_of(store: Any, session_id: str, turn: Any, exchange: Any) -> dict[str, str]:
    """`{his, mine}` for one occasion, each `turns.text` as stored. Reads only."""
    at = int(turn)
    lo = int(exchange) if exchange is not None else at
    mine = list(store.query("turns", where={"id": at}, limit=1) or ())
    his = list(store.query("turns", where={"session_id": session_id, "role": "user",
                                           "id": {">=": lo, "<": at}},
                           order="id desc", limit=1) or ()) if lo < at else []
    return {"his": str(his[0].get("text") or "") if his else "",
            "mine": str(mine[0].get("text") or "") if mine else ""}


def export(store: Any, *, session_id: str, now: float) -> dict[str, Any]:
    """The export's rows (see the module doc). Reads only."""
    from mind import taste, taste_depth

    tool = depth_tool()
    state = taste.load(store)
    time_of, exchange_of = tool.turn_reader(store, session_id)
    rebuilt = tool.rebuild(state.get("targets") or {}, tool.verdict_rows(store),
                           time_of=time_of, exchange_of=exchange_of,
                           line_of=tool.line_reader(store))
    after = tool.depth_state(state, rebuilt, now=now, cfg=taste_depth.read(store))
    tastes = taste_occasions(after)
    for t in tastes:
        for o in t["occasions"]:
            o.update(texts_of(store, session_id, o["turn"], o["exchange"]))
    return {"mode": "970-one-thing-export", "totals": rebuilt["totals"], "tastes": tastes}


# ------------------------------------------------------------------ nearness

def exchange_text(o: Mapping[str, Any]) -> str:
    """What is embedded for one occasion: his line, a newline, the robot's
    line (the robot's line alone when he has none). Pure."""
    his, mine = str(o.get("his") or "").strip(), str(o.get("mine") or "").strip()
    return f"{his}\n{mine}" if his else mine


def nearness(tastes: Sequence[Mapping[str, Any]],
             encode: Callable[[Sequence[str]], Sequence[Sequence[float]]]
             ) -> list[dict[str, Any]]:
    """One row per taste: label, occasions, lowest and median pair cosine, K;
    sorted by the lowest (ascending), then the label. Pure but for `encode`."""
    from mind.page_same import cosine

    out = []
    for t in tastes:
        occ = list(t.get("occasions") or ())
        if len(occ) < 2:
            continue
        vectors = list(encode([exchange_text(o) for o in occ]))
        pairs = [c for c in (cosine(a, b) for a, b in combinations(vectors, 2))
                 if c is not None]
        if not pairs:
            continue
        out.append({"label": t.get("label"), "key": t.get("key"), "occasions": len(occ),
                    "lowest": round(min(pairs), 4),
                    "median": round(statistics.median(pairs), 4), "K": t.get("K")})
    return sorted(out, key=lambda r: (r["lowest"], str(r["label"])))


def render(rows: Sequence[Mapping[str, Any]]) -> str:
    lines = ["label\toccasions\tlowest\tmedian\tK"]
    for r in rows:
        k = "-" if r["K"] is None else f"{float(r['K']):.3f}"
        lines.append(f"{r['label']}\t{r['occasions']}\t{r['lowest']:.3f}\t"
                     f"{r['median']:.3f}\t{k}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--export", default="")
    mode.add_argument("--nearness", default="")
    ap.add_argument("--json", default="")
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    args = ap.parse_args(argv)
    if args.export:
        from brain.store import Store

        tool = depth_tool()
        with Store.open_read_only(args.db) as store:
            got = export(store, session_id=tool.live_session(args.env), now=time.time())
        text = json.dumps(got, ensure_ascii=False) + "\n"
        if args.export == "-":
            sys.stdout.write(text)
        else:
            Path(args.export).write_text(text, encoding="utf-8")
        return 0
    from brain.gateway.embed import BgeSmallEmbedder

    got = json.loads(Path(args.nearness).read_text(encoding="utf-8"))
    rows = nearness(got.get("tastes") or (), BgeSmallEmbedder().encode)
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n",
                                   encoding="utf-8")
    print(render(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
