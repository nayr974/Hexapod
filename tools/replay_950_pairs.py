#!/usr/bin/env python3
"""Brief 950's bar: page_same, with the NEW code, on a list of page pairs.

`--pairs <json>` is `{item: {a_id, b_id}}` (or a list of `{item, a_id,
b_id}`); nothing else in it is read. For each pair, over the LIVE store
opened READ-ONLY (`Store.open_read_only`):

1. OFFERED: whether the `pages` leg would offer the pair for a judgement
   (`page_same.offer`, the very rule `candidates` applies), and why: the
   kind gate (a person's page and a subject page cross it only when their
   names are one person's), the names, the rows their cards cite, the
   members they share, and the record (`due_why`: a 560 hold due again
   when either page changed since it was set).
2. JUDGED: for an offered pair, the page_same judgement as the night makes
   it (`page_same.evidence`, `messages`, `page_cards.ask` with
   `page_same.SCHEMA`, `read_verdict` with the pair's last ruling), on
   Tier A with the BENCH session `bench-950` (never the robot's session):
   its verdict, what it said, why a same was refused, and the tie rows it
   cites.
3. WOULD JOIN: a same that `merge` would make one (`page_same.refusal`: two
   live pages, no chain). NOTHING IS STORED AND NO JOIN IS PERFORMED.

`--judge-settled` also judges a pair the record settles (reported, never a
join: the live path would not judge it).

Output (`--out`): `{"items": [...], "summary": {...}}`, one item a pair.

USAGE
    tools/replay_950_pairs.py --pairs KEY.json --out OUT.json
        [--db PATH] [--env PATH] [--url URL] [--judge-settled]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

SESSION = "bench-950"
CONSUMER = "bench.page_same_950"
DEADLINE_S = 180.0


# ------------------------------------------------------------- the pairs


def read_pairs(raw: Any) -> list[dict[str, str]]:
    """`{item: {a_id, b_id}}` or `[{item, a_id, b_id}]` as a list in item
    order (numeric items by number). Only `a_id` and `b_id` are read. Pure."""
    rows: list[dict[str, str]] = []
    if isinstance(raw, Mapping):
        got = [(str(k), v) for k, v in raw.items()]
    else:
        got = [(str((v or {}).get("item")), v) for v in (raw or ())]
    for item, v in got:
        if isinstance(v, Mapping):
            rows.append({"item": item, "a_id": str(v.get("a_id") or ""),
                         "b_id": str(v.get("b_id") or "")})
    return sorted(rows, key=lambda r: (not r["item"].isdigit(),
                                       int(r["item"]) if r["item"].isdigit() else 0,
                                       r["item"]))


# ----------------------------------------------------------- the gateway


class BenchGateway:
    """The nightly handle's shape (`call_json`'s `ctx.gateway`), on the
    brain's own gateway client at Tier A, every call tagged with the bench
    session. Synchronous, as a nightly child's handle is."""

    def __init__(self, gw: Any) -> None:
        self._gw = gw
        self._loop = asyncio.new_event_loop()
        self.calls: list[dict[str, Any]] = []

    def complete_json(self, messages: Sequence[Mapping[str, Any]], schema: Mapping[str, Any],
                      *, schema_name: str = "response", max_tokens: int | None = None,
                      deadline_s: float | None = None, consumer: str = "") -> Any:
        from brain.gateway import AMBIENT_PRIORITY, JsonRequest
        from brain.turn import sampling

        request = JsonRequest(
            tier="a", priority=AMBIENT_PRIORITY, deadline_s=deadline_s or DEADLINE_S,
            tags={"consumer": CONSUMER, "component": "bench", "session_id": SESSION},
            messages=[dict(m) for m in messages], schema=dict(schema),
            schema_name=schema_name, max_tokens=max_tokens,
            **sampling.request_kwargs(sampling.JUDGING))
        t0 = time.monotonic()
        try:
            reply = self._loop.run_until_complete(self._gw.complete_json(request))
        finally:
            self.calls.append({"ms": round((time.monotonic() - t0) * 1000.0, 1)})
        got = getattr(reply, "payload", reply)
        return got if isinstance(got, Mapping) else getattr(reply, "data", got)

    def close(self) -> None:
        self._loop.close()


class BenchCtx:
    """What `page_cards.ask` is handed as the night's digest: a gateway."""

    def __init__(self, gateway: Any) -> None:
        self.gateway = gateway


# ------------------------------------------------------------- one pair


def would_join(verdict: Mapping[str, Any], state: Mapping[str, Any],
               recs: Mapping[str, Mapping[str, Any]], pa: Mapping[str, Any] | None,
               pb: Mapping[str, Any] | None, ea: Mapping[str, Any] | None,
               eb: Mapping[str, Any] | None) -> tuple[bool, str]:
    """`(joins, why not)`: the live path's rule (`apply_verdict` -> `merge`):
    a same verdict, refused by nothing in `page_same.refusal`. Pure."""
    from mind import page_same

    if verdict.get("verdict") != page_same.SAME:
        return False, f"verdict {verdict.get('verdict')}" + (
            f" ({verdict['refused']})" if verdict.get("refused") else "")
    why = page_same.refusal(state, recs, pa, pb, ea, eb)
    return (not why), why


def not_live(pid: str, page: Mapping[str, Any] | None,
             entry: Mapping[str, Any] | None) -> str:
    """Why a page is no live page (`page_same._live`), or "". Pure."""
    from mind import interests, page_same, pages

    if page_same._live(page, entry):
        return ""
    if page is None:
        return "no page"
    if entry is None:
        return "no interest entry"
    if page.get("merged_into") or entry.get(interests.MERGED_INTO_FIELD):
        return f"merged into {page.get('merged_into') or entry.get(interests.MERGED_INTO_FIELD)}"
    if page.get("forgotten"):
        return "forgotten"
    if str(page.get("id") or pid) == pages.PRIMARY:
        return "his own page"
    return "no members"


def consider(a_id: str, b_id: str, *, state: Mapping[str, Any],
             recs: Mapping[str, Mapping[str, Any]], later: Any,
             load: Callable[[str], Mapping[str, Any] | None]) -> dict[str, Any]:
    """Step 1 for one pair: `page_same.offer`'s answer, or why the pair is
    no pair of live pages. Reads pages through `load` only."""
    from mind import interests, page_same

    pa, pb = load(a_id), load(b_id)
    ea, eb = interests.by_id(state, a_id), interests.by_id(state, b_id)
    out: dict[str, Any] = {"a_id": a_id, "b_id": b_id,
                           "names": [str((pa or {}).get("name") or ""),
                                     str((pb or {}).get("name") or "")],
                           "kinds": [interests.kind_of(ea) if ea else "",
                                     interests.kind_of(eb) if eb else ""]}
    why = [f"{pid}: {dead}" for pid, p, e in ((a_id, pa, ea), (b_id, pb, eb))
           for dead in (not_live(pid, p, e),) if dead]
    if why:
        out.update({"offered": False, "refused": "not live: " + "; ".join(why),
                    "_pages": (pa, pb, ea, eb)})
        return out
    assert pa is not None and pb is not None and ea is not None and eb is not None
    got = page_same.offer(page_same.side_of(pa, ea), page_same.side_of(pb, eb),
                          recs.get(page_same.pair_key(a_id, b_id)), later)
    out.update({"offered": got["due"], "refused": got["refused"], "how": got["how"],
                "kind": got["kind"], "cross": got["cross"], "why": got["why"],
                "settled": got["settled"], "shared_cards": got["shared_cards"],
                "shared_members": got["shared_members"], "_pages": (pa, pb, ea, eb)})
    return out


def judge_one(store: Any, ctx: Any, pa: Mapping[str, Any], pb: Mapping[str, Any],
              ea: Mapping[str, Any], eb: Mapping[str, Any], *, kind: str,
              rec: Mapping[str, Any] | None, day: str, extra: Sequence[Mapping[str, Any]],
              later: Any, cache: dict[str, Any]) -> dict[str, Any]:
    """Step 2: the night's one call on the pair (`page_same.judge`'s, less
    the write). `{verdict, said, refused, reason, ties, tie_rows, cites,
    failed, calls}`. Writes nothing."""
    from mind import page_cards, page_same

    na, nb = page_same.names_of(pa, ea), page_same.names_of(pb, eb)
    shown = page_same.evidence(store, pa, pb, na=na, nb=nb, day=day, extra=extra,
                               cache=cache, later=later)
    asked = page_same.messages(pa, pb, na=na, nb=nb, kind=kind, shown=shown)
    reply, why, tries = page_cards.ask(
        ctx, asked, page_same.SCHEMA, schema_name="page_same",
        max_tokens=page_same.MAX_TOKENS, consumer=page_same.CONSUMER,
        pid=page_same.pair_key(str(pa["id"]), str(pb["id"])), started=page_cards.turn_clock())
    base = {"shown_ties": sum(1 for r in shown if r["side"] == "t"), "calls": len(tries)}
    if reply is None:
        return {**base, "verdict": None, "failed": why}
    verdict = page_same.read_verdict(
        reply, shown, ruled_at=float((rec or {}).get("_ruled_at") or 0.0),
        ruled_id=int((rec or {}).get("_ruled_id") or 0))
    by_ref = {str(r["ref"]): r for r in shown if r["side"] == "t"}
    return {**base, **{k: verdict[k] for k in ("verdict", "said", "refused", "reason",
                                               "cites", "ties")},
            "tie_rows": [{"ref": t, "text": str(by_ref[t].get("text") or "")}
                         for t in verdict["ties"] if t in by_ref],
            "failed": ""}


def replay(store: Any, ctx: Any, pairs: Sequence[Mapping[str, str]], *, now: float,
           judge_settled: bool = False) -> list[dict[str, Any]]:
    """Every pair through steps 1-3. Reads only."""
    from mind.objects_expiry import note_day_of

    from mind import interests, page_same, pages

    day = note_day_of(now).isoformat()
    state = interests.load(store)
    recs = page_same.records(store)
    later = page_same.filed_since(store, recs)
    extra = page_same._store_rows(store, day=day)
    cache: dict[str, Any] = {}
    out: list[dict[str, Any]] = []
    for pair in pairs:
        row = consider(pair["a_id"], pair["b_id"], state=state, recs=recs, later=later,
                       load=lambda pid: pages.load_page(store, pid))
        pa, pb, ea, eb = row.pop("_pages")
        row = {"item": pair["item"], **row, "judged": None, "joins": False, "join_why": ""}
        live = not str(row.get("refused") or "").startswith("not live")
        gated = str(row.get("refused") or "") in (page_same.NOT_KIND, page_same.NOT_MET)
        if row["offered"] or (judge_settled and live and not gated):
            got = judge_one(store, ctx, pa, pb, ea, eb, kind=str(row.get("kind")),
                            rec=recs.get(page_same.pair_key(pair["a_id"], pair["b_id"])),
                            day=day, extra=extra, later=later, cache=cache)
            row["judged"] = got
            if got.get("verdict") is not None:
                joins, why = would_join(got, state, recs, pa, pb, ea, eb)
                row["joins"] = joins and bool(row["offered"])
                row["join_why"] = why if row["offered"] else "not offered (judged for the record)"
            else:
                row["join_why"] = f"no answer: {got.get('failed')}"
        else:
            row["join_why"] = "not offered"
        out.append(row)
    return out


def summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Counts over the items. Pure."""
    judged = [r["judged"] for r in rows if r.get("judged")]
    return {
        "items": len(rows),
        "offered": sum(1 for r in rows if r.get("offered")),
        "not_offered_by": dict(Counter(
            str(r.get("refused") or "").split(":")[0] for r in rows if not r.get("offered"))),
        "offered_by": dict(Counter(
            h.split(" ")[0] for r in rows if r.get("offered") for h in r.get("how") or ())),
        "crossed_kind": sum(1 for r in rows if r.get("offered") and r.get("cross")),
        "judged": len(judged),
        "verdicts": dict(Counter(str(j.get("verdict")) for j in judged)),
        "refused_same": dict(Counter(str(j.get("refused")) for j in judged
                                     if j.get("said") == "same" and j.get("refused"))),
        "failed": sum(1 for j in judged if j.get("verdict") is None),
        "joins": sum(1 for r in rows if r.get("joins")),
        "join_items": [r["item"] for r in rows if r.get("joins")],
    }


def main(argv: list[str] | None = None) -> int:
    import catch_up_935_links as C

    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--db", default=str(C.DB))
    ap.add_argument("--env", default=str(C.ENV))
    ap.add_argument("--url", default="")
    ap.add_argument("--judge-settled", action="store_true")
    args = ap.parse_args(argv)
    from brain.store import Store

    pairs = read_pairs(json.loads(Path(args.pairs).read_text()))
    gateway = BenchGateway(C.gateway_from(args))
    t0 = time.monotonic()
    try:
        with Store.open_read_only(args.db) as store:
            rows = replay(store, BenchCtx(gateway), pairs, now=time.time(),
                          judge_settled=args.judge_settled)
    finally:
        gateway.close()
    ms = sorted(c["ms"] for c in gateway.calls)
    result = {"items": rows, "summary": {
        **summary(rows), "session": SESSION, "calls": len(ms),
        "median_call_ms": ms[len(ms) // 2] if ms else None,
        "wall_s": round(time.monotonic() - t0, 1)}}
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print(json.dumps(result["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
