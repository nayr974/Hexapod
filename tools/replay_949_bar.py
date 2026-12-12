#!/usr/bin/env python3
"""Brief 949, the three bars of design 3.3 (Part C), each ONE run. READ-ONLY.

The store is opened READ-ONLY (`Store.open_read_only`); nothing is written to
it, no turn is made, and no call carries the robot's session.

THE TASTES. `mind.taste` as stored; when 947b's apply has not run
(`depth_on` unset), its depths are RECOMPUTED in memory by
`tools/catch_up_947b_depth.py`'s dry-run functions (`rebuild`,
`depth_state`), never written. The standing tastes and their vectors are
`mind.taste_raised` / `brain.context.raised_taste` exactly as the turn will
hold them: ONE VECTOR PER OCCASION, from the label and his words that drew
the reaction (his newest turn before the reacting line, in its exchange);
the label alone where no occasion has words of his (`made_from`). Embedded
by the recall embedder (bge-small, CPU, no query prefix on either side).

MODES (each writes `--out` JSON and prints one summary line):

  match      `--items F`: a JSON list of `{item, text}` (or an object
             `item -> text`). Per item: the raised taste (key, label, score,
             line) or none, and the item's best three tastes with scores.
             Bar (1): of the 20 raising a held taste at least 17 matched (to
             that taste, read by the marker), of the 20 near misses at most 2.
  landing    `--items F`: `{item, heard, said, who?}` exchanges. Per item:
             the code's match on `heard`, then ONE Tier B appraisal of the
             exchange with that taste handed over (the brain's own
             `exchange_appraisal` prompt and schema, the live mood, tastes
             and standing causes read from the store), then the push applied
             to an in-memory COPY of the live mood (each item from the same
             copy, so items do not meet each other's traces): landed,
             strength, raised, on_raised, scale, dv, moved, direction.
             Bar (2): of those marked up or down at least 80% move in the
             marked direction; of those marked plain mention at most 2 move.
  base-rate  `--days 7`: every turn of his (`source IN ('voice','web')`, the
             live session) in the last N days, matched; how many carry the
             line, and `--sample 30` of them at random (`--seed`) verbatim
             with their line, for Ryan. Bar (3) is the count, reported.
  sources    what each standing taste's vectors are built from (the DONE's
             answer): per taste, its vectors' `made_from` and texts.

Tier B (landing only): `--url`, else `BRAIN_TIER_B_URL` read (one name, a
non-executing parser) from `--env`; `BRAIN_TIER_B_MODEL`, `BRAIN_TIER_B_KEY`
likewise. Run CPU work on gx10-1 under `nice -n 19 ionice -c3`.

USAGE
    tools/replay_949_bar.py match --items match40.json --out match.json
    tools/replay_949_bar.py landing --items landing40.json --out landing.json
    tools/replay_949_bar.py base-rate --days 7 --sample 30 --out base.json
    tools/replay_949_bar.py sources --out sources.json
        [--db PATH] [--env PATH] [--floor F] [--url URL] [--seed N]
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import importlib.util
import json
import random
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DB = Path.home() / ".local/share/hexapod/hexapod.db"
ENV = Path.home() / ".config/hexapod/brain.env"
#: The bench session every call carries (CLAUDE.md: never the robot's).
SESSION = "bench949-bar"
CONSUMER = "tools.replay_949_bar"
DEADLINE_S = 20.0
TOP = 3
DAY = 86400.0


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


def catch_up() -> Any:
    spec = importlib.util.spec_from_file_location("catch_up_947b_depth",
                                                  ROOT / "tools" / "catch_up_947b_depth.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def taste_state(store: Any, *, session_id: str, now: float) -> tuple[dict[str, Any], str]:
    """The taste row with depths: as stored after 947b's apply, else the dry
    run's, recomputed in memory. Returns (state, which)."""
    from mind import taste, taste_depth

    state = taste.load(store)
    if taste.depth_on(state):
        return state, "stored"
    cu = catch_up()
    time_of, exchange_of = cu.turn_reader(store, session_id)
    rebuilt = cu.rebuild(state.get("targets") or {}, cu.verdict_rows(store),
                         time_of=time_of, exchange_of=exchange_of)
    return cu.depth_state(state, rebuilt, now=now, cfg=taste_depth.read(store)), "dry_run"


def encoder() -> Callable[[Sequence[str]], list[list[float]]]:
    from brain.gateway.embed import BgeSmallEmbedder

    return BgeSmallEmbedder().encode


def held_vectors(store: Any, state: Mapping[str, Any], *, session_id: str, now: float,
                 encode: Callable[[Sequence[str]], Any]) -> Any:
    from brain.context.raised_taste import TasteVectors

    from mind import taste_raised

    vectors = TasteVectors()
    vectors.refresh_from(state, now=now, words=lambda occ: taste_raised.drew_words(
        store, session_id=session_id, occasion=occ))
    vectors.embed_with(encode)
    return vectors


def one_match(vectors: Any, text: str, encode: Callable[[Sequence[str]], Any], *,
              floor: float, now: float) -> dict[str, Any]:
    """The code's choice for one utterance, and its best three tastes."""
    from brain.context.raised_taste import match

    words = " ".join(str(text or "").split())
    if not words:
        return {"raised": None, "top": []}
    (vec,) = encode([words])
    got = match(vectors, words, encode, floor=floor, now=now, vector=vec)
    best: dict[str, float] = {}
    for key, score in vectors.scores(vec):
        best[key] = max(best.get(key, -1.0), score)
    labels = {k: str((vectors.state.get("targets") or {}).get(k, {}).get("label") or k)
              for k in best}
    top = sorted(best.items(), key=lambda ks: -ks[1])[:TOP]
    return {"raised": got.as_row() if got is not None else None,
            "top": [{"key": k, "label": labels[k], "score": round(s, 4)} for k, s in top]}


def read_items(path: str | Path) -> list[dict[str, Any]]:
    got = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(got, Mapping):
        return [{"item": str(k), **(v if isinstance(v, Mapping) else {"text": v})}
                for k, v in got.items()]
    return [dict(r) for r in got if isinstance(r, Mapping)]


# ------------------------------------------------------------------ modes

def run_match(vectors: Any, items: Sequence[Mapping[str, Any]], encode: Any, *,
              floor: float, now: float) -> dict[str, Any]:
    rows = []
    for it in items:
        got = one_match(vectors, str(it.get("text") or ""), encode, floor=floor, now=now)
        rows.append({"item": it.get("item"), "text": it.get("text"), **got})
    return {"mode": "match", "floor": floor, "items": rows,
            "counts": {"items": len(rows), "matched": sum(1 for r in rows if r["raised"])}}


def tier_b(args: argparse.Namespace) -> Any:
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig

    url = args.url or env_value(args.env, "BRAIN_TIER_B_URL")
    if not url:
        raise SystemExit("refused: no Tier B url (--url or BRAIN_TIER_B_URL in --env)")
    tier = TierConfig(base_url=url,
                      served_model_name=env_value(args.env, "BRAIN_TIER_B_MODEL") or "tier-b",
                      api_key=env_value(args.env, "BRAIN_TIER_B_KEY"))
    return ModelGateway(GatewayConfig(a=tier, b=tier))


def landing_request(store: Any, ex: Any, *, now: float) -> Any:
    from brain.gateway import JsonRequest
    from brain.mind_loop import exchange_appraisal as ea
    from brain.turn import sampling

    raised = ea.raised_of([ex]) is not None
    return JsonRequest(
        tier=ea.TIER, priority=ea.PRIORITY, deadline_s=DEADLINE_S,
        messages=[{"role": "system", "content": ea.SYSTEM},
                  {"role": "user", "content": ea.user_message(store, [ex], now=now)}],
        schema=ea.schema(raised), schema_name="exchange_appraisal",
        max_tokens=ea.MAX_TOKENS_RAISED if raised else ea.MAX_TOKENS,
        **sampling.request_kwargs(sampling.JUDGING),
        tags={"consumer": CONSUMER, "session": SESSION})


def landed_on(mood_state: Mapping[str, Any], verdict: Any, raised: Mapping[str, Any] | None,
              who: str, *, now: float) -> dict[str, Any]:
    """The appraisal's push on a COPY of the mood (the brain's own arithmetic)."""
    from brain.mind_loop import exchange_appraisal as ea

    from mind import mood, taste_raised

    dvda = mood.exchange_push(verdict.landed, verdict.strength)
    scale = taste_raised.scale(float(raised.get("L") or 0.0)) \
        if raised is not None and verdict.on_raised else 1.0
    if dvda is None:
        return {"scale": scale, "dv": 0.0, "moved": False, "direction": "none"}
    state = copy.deepcopy(dict(mood_state))
    applied = mood.push(state, dvda[0], dvda[1], cause=f"{ea.who_key(who)}:{verdict.cause}",
                        now=now, scale=scale)
    dv = float(applied.get("dv") or 0.0)
    return {"scale": round(scale, 4), "dv": round(dv, 5), "moved": dv != 0.0,
            "direction": "up" if dv > 0 else "down" if dv < 0 else "none"}


async def run_landing(store: Any, vectors: Any, items: Sequence[Mapping[str, Any]],
                      encode: Any, gateway: Any, *, floor: float, now: float
                      ) -> dict[str, Any]:
    from brain.mind_loop import exchange_appraisal as ea
    from mind.common import read_state

    from mind import mood

    mood_state = read_state(store, mood.STATE) or {}
    rows = []
    for it in items:
        heard, said = str(it.get("heard") or ""), str(it.get("said") or "")
        who = str(it.get("who") or "Ryan")
        got = one_match(vectors, heard, encode, floor=floor, now=now)
        ex = ea.Exchange(heard=heard, said=said, tags=(), who=who, run_id=str(it.get("item")),
                         raised=got["raised"])
        row: dict[str, Any] = {"item": it.get("item"), "heard": heard, "said": said, **got}
        try:
            reply = await gateway.complete_json(landing_request(store, ex, now=now))
            verdict = ea.validate(reply, raised=got["raised"] is not None)
        except Exception as exc:  # noqa: BLE001 - one item's failure is its row
            row.update(error=f"{type(exc).__name__}: {exc}")
            rows.append(row)
            continue
        if verdict is None:
            row.update(error="not an answer", reply=reply)
        else:
            row.update(reply=reply, landed=verdict.landed, strength=verdict.strength,
                       cause=verdict.cause, raised_yes=verdict.raised,
                       on_raised=verdict.on_raised,
                       **landed_on(mood_state, verdict, got["raised"], who, now=now))
        rows.append(row)
    return {"mode": "landing", "floor": floor, "items": rows,
            "counts": {"items": len(rows), "matched": sum(1 for r in rows if r["raised"]),
                       "moved": sum(1 for r in rows if r.get("moved")),
                       "errors": sum(1 for r in rows if r.get("error"))}}


def his_turns(store: Any, *, session_id: str, since: float) -> list[dict[str, Any]]:
    from mind.common import epoch

    rows = store.query("turns", where={"session_id": session_id, "role": "user"},
                       order="id asc", limit=200000) or []
    out = []
    for r in rows:
        if str(r.get("source") or "") not in ("voice", "web"):
            continue
        ts = epoch(r.get("ts"))
        if ts is None or ts < since:
            continue
        out.append({"id": r.get("id"), "ts": r.get("ts"), "text": str(r.get("text") or "")})
    return out


def run_base_rate(store: Any, vectors: Any, encode: Any, *, session_id: str, days: float,
                  sample: int, seed: int, floor: float, now: float) -> dict[str, Any]:
    turns = his_turns(store, session_id=session_id, since=now - days * DAY)
    carried = []
    for t in turns:
        got = one_match(vectors, t["text"], encode, floor=floor, now=now)
        if got["raised"] is not None:
            carried.append({**t, "line": got["raised"]["line"], "taste": got["raised"]["label"],
                            "score": got["raised"]["score"]})
    rng = random.Random(seed)
    shown = rng.sample(carried, min(sample, len(carried)))
    return {"mode": "base_rate", "floor": floor, "days": days,
            "counts": {"turns": len(turns), "carried": len(carried),
                       "share": round(len(carried) / len(turns), 4) if turns else None},
            "by_taste": _tally(c["taste"] for c in carried),
            "sample": sorted(shown, key=lambda c: c["id"] or 0)}


def _tally(names: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for n in names:
        out[n] = out.get(n, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def run_sources(vectors: Any) -> dict[str, Any]:
    by: dict[str, list[dict[str, Any]]] = {}
    for s in vectors.sources:
        by.setdefault(s.key, []).append({"made_from": s.made_from, "text": s.text,
                                         "exchange": s.exchange})
    label_only = sorted(k for k, v in by.items() if all(x["made_from"] == "label" for x in v))
    return {"mode": "sources", "counts": {**vectors.health(), "tastes_label_only":
                                         len(label_only)},
            "label_only": label_only, "tastes": by}


# ------------------------------------------------------------------ main

def main(argv: list[str] | None = None) -> int:
    from mind import taste_raised

    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("mode", choices=("match", "landing", "base-rate", "sources"))
    ap.add_argument("--items", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--env", default=str(ENV))
    ap.add_argument("--url", default="")
    ap.add_argument("--floor", type=float, default=taste_raised.NEAR_FLOOR)
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--sample", type=int, default=30)
    ap.add_argument("--seed", type=int, default=949)
    args = ap.parse_args(argv)
    if args.mode in ("match", "landing") and not args.items:
        raise SystemExit(f"refused: {args.mode} needs --items")

    from brain.store import Store

    now = time.time()
    session_id = live_session(args.env)
    encode = encoder()
    with Store.open_read_only(args.db) as store:
        state, which = taste_state(store, session_id=session_id, now=now)
        vectors = held_vectors(store, state, session_id=session_id, now=now, encode=encode)
        if args.mode == "match":
            got = run_match(vectors, read_items(args.items), encode, floor=args.floor, now=now)
        elif args.mode == "landing":
            gw = tier_b(args)

            async def landing() -> dict[str, Any]:
                try:
                    return await run_landing(store, vectors, read_items(args.items), encode,
                                             gw, floor=args.floor, now=now)
                finally:
                    await gw.aclose()

            got = asyncio.run(landing())
        elif args.mode == "base-rate":
            got = run_base_rate(store, vectors, encode, session_id=session_id,
                                days=args.days, sample=args.sample, seed=args.seed,
                                floor=args.floor, now=now)
        else:
            got = run_sources(vectors)
    got["depths"] = which
    got["vectors"] = vectors.health()
    Path(args.out).write_text(json.dumps(got, indent=2, ensure_ascii=False, default=str) + "\n",
                              encoding="utf-8")
    print(json.dumps({"mode": args.mode, "depths": which, **got["counts"]}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
