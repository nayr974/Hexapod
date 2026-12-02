"""BRIEF 728's bench, step 3: each item written once by ONE arm's code.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Run twice, once per arm, with the arm's tree on PYTHONPATH: `old` is
origin/main at 4dc27f418 (`git archive` into scratch, never a checkout of the
live tree), `new` is this worktree. Everything the robot does between the
gate's decision and the line is that tree's own code: the item as its writer
makes it (`agenda.Item`, `topics.idea_routing`, `goals.finding_item`,
`attention.connect_item`), the decision's words (`moment._want_subject`), the
note and its marks (`perform._want_of`, `_inferred_mark`, `_seen_for`,
`_eyes_only`), on the new tree the grounds and the form (`perform._telling_of`),
and the words job itself (`l4.words`: the frame, the directive, the note's
recall on the new tree, the submit, the remark hold's checks with 715's
recount search, the one retry).

The engine is THIS TREE's `RunEngine` over a private copy of the dump: every
`state` row, the `memory` ledger and goals' lookups older than the item, and
every turn of `reachy` older than the item twice -- under `reachy` with their
own ids (what 715's recount search reads, `recount.LIVE_SESSION`) and under
the item's bench session `bench-728-<arm>-<i>` with their ids offset by
10,000,000 (what the history and recall read), the day boundary that held at
the item moved by the same offset, the day's rows walked one at a time
(`live_shape.walk_day`). 724's constructor (`live_shape.live_assembler` with
633's prelude at the item's instant). No turn goes to `reachy`: the copy is a
local file and the only session the engine runs is the bench one.

Tier A: gx10-1's live engine, its port and served name from the live argv,
by `ssh ryan@192.168.88.1 curl` (645's `SshTierA`), at priority 2, one call
at a time; the reply's live sampling and word list from the newest live
reply request (724's row). No tools are offered; recall's vector leg has no
embeddings on the copy, so both arms recall by words only. Every figure is
`rebuilt` (724 (c)).

Per item one JSON line: the item, its decision, the note, the frame and the
directive as sent, the recall block the run carried, every attempt's raw text
(a retry is a second attempt), the l4 row (outcome, reason, unspeakable,
retried), and 715's check on each attempt.

Usage: run.py ARM DUMP.json ITEMS.json OUT.jsonl [--limit N] [--only i,j]
"""
import argparse
import asyncio
import datetime as dt
import functools
import json
import pathlib
import sqlite3
import sys
import tempfile
import time
from types import SimpleNamespace

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench645"))
sys.path.insert(0, str(HERE.parent / "bench633"))

import live_shape  # noqa: E402
from arms import SshTierA, Stamps  # noqa: E402

PREFIX = "bench-728"
OFFSET = 10_000_000
PRIORITY = 2


def epoch(ts: str) -> float:
    return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()


def boundary_for(boundary: dict, turns: list, ts: str) -> tuple[int, str]:
    """`dump.py`'s rule (645): the live boundary when the item is after it,
    else the same instant k days earlier and the highest turn id before it."""
    at = dt.datetime.fromisoformat(str(boundary["at"]).replace("Z", "+00:00"))
    t = dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    if t >= at:
        return int(boundary.get("boundary_seq") or 0), str(boundary["at"])
    k = -((t - at) // dt.timedelta(days=1))
    inst = at - dt.timedelta(days=k)
    inst_s = inst.strftime("%Y-%m-%dT%H:%M:%S.") + f"{inst.microsecond // 1000:03d}Z"
    seq = max((int(r["id"]) for r in turns if str(r["ts"]) < inst_s), default=0)
    return seq, inst_s


def build_copy(dump: dict, item: dict, path: pathlib.Path, session: str) -> tuple[list, dict]:
    from brain.store import Store

    with Store.open(path):
        pass
    ts = str(item["ts"])
    conn = sqlite3.connect(path)
    try:
        conn.executemany("INSERT OR REPLACE INTO state (key, ts, updated_at, writer, json) "
                         "VALUES (?,?,?,?,?)", [tuple(r) for r in dump["state"]
                                                if r[0] != "day_boundary"])
        conn.executemany("INSERT OR IGNORE INTO ledger (id, ts, writer, source, json) "
                         "VALUES (?,?,?,?,?)", [tuple(r) for r in dump["ledger"]
                                                if str(r[1]) < ts])
        before = [r for r in dump["turns"] if str(r["ts"]) < ts]
        live_shape._insert(conn, "turns", before)
        boundary = next(json.loads(b) for k, _t, _u, _w, b in dump["state"]
                        if k == "day_boundary")
        seq, at = boundary_for(boundary, dump["turns"], ts)
        older = [dict(r, id=int(r["id"]) + OFFSET, session_id=session) for r in before
                 if int(r["id"]) <= seq]
        day = [dict(r, id=int(r["id"]) + OFFSET, session_id=session) for r in before
               if int(r["id"]) > seq]
        live_shape._insert(conn, "turns", older)
        record = {"at": at, "boundary_seq": seq + OFFSET}
        conn.execute("INSERT OR REPLACE INTO state (key, ts, updated_at, writer, json) "
                     "VALUES ('day_boundary', ?, ?, 'bench.728', ?)", (at, at, json.dumps(record)))
        conn.commit()
    finally:
        conn.close()
    return day, {"turns_before": len(before), "older": len(older), "day": len(day),
                 "boundary_seq": seq, "boundary_at": at}


def decision_of(item: dict, store, at: float) -> dict:
    """The gate's decision for the item, by THIS tree's writers and words."""
    from brain.social import moment

    from mind import agenda, attention, goals, topics

    kind = item["kind"]
    if item["origin"] == "topic":
        row = store.get("state", item["store_key"])["json"]
        best, why = topics.idea_routing(row)
        it = agenda.Item(subject=item["store_key"], origin="topic", best_moment=best, why=why,
                         store_key=item["store_key"], family=item["store_key"])
    elif kind == "curiosity":
        it = agenda.Item(subject=item["store_key"], origin="curiosity", target="id:Ryan",
                         why="curiosity", store_key=item["store_key"],
                         family=item["store_key"])
    elif kind == "goal":
        state = goals.load(store)
        goal = next(g for g in [*(state.get("goals") or ()), *(state.get("archived") or ())]
                    if g.get("id") == item["goal"])
        finding = next(f for f in goal.get("findings") or () if f.get("n") == item["n"])
        it = goals.finding_item(goal, finding, now=at)
    elif kind == "connect":
        it = attention.connect_item(item["thought"], strength=7.0,
                                    event_row=item["event"] or item["meets"],
                                    met_row=item["meets"], target=item.get("target"))
    elif kind == "notice":
        from brain.mind_loop import notice

        if item.get("nearest") and float(item.get("similarity") or 0) > notice.UNRELATED_COSINE:
            words = notice.LIKE_SAID if item.get("nearest_kind") == "said" else notice.LIKE
            why = words.format(when="earlier", nearest=str(item["nearest"])[:160],
                               far=f"{float(item.get('novelty') or 0):.0%}")
        else:
            why = notice.UNLIKE
        it = agenda.Item(subject=item["text"], origin="notice", why=why,
                         event_id=str(item.get("ledger_id") or ""), event_text=item["text"])
    else:
        raise ValueError(kind)
    row = it.as_row(now=at)
    meta = dict(row, origin=row["origin"], subject=row["subject"])
    cand = SimpleNamespace(meta=meta, why=row.get("why") or "", source="agenda")
    return {"subject": moment._want_subject(cand), "origin": row["origin"],
            "store_key": row.get("store_key") or "", "candidate_why": row.get("why") or "",
            "event_id": row.get("event_id") or "", "event_text": row.get("event_text") or "",
            "agenda_id": row["id"], "why": "act"}


async def one(arm: str, item: dict, dump: dict, gateway, sampling, word_bias, work) -> dict:
    from zoneinfo import ZoneInfo

    import pairs
    from brain.context.assembly import ContextAssembler  # noqa: F401
    from brain.context.blocks import approx_tokens
    from brain.context.recall import recall_for_turn
    from brain.social import l4, perform
    from brain.store import Store
    from brain.turn import RunEngine
    from brain.turn.gates import RemarkHold

    session = f"{PREFIX}-{arm}-{item['i']}"
    assert session != "reachy" and session.startswith("bench-")
    db = work / f"item-{arm}-{item['i']}.db"
    day, copied = build_copy(dump, item, db, session)
    at = epoch(item["ts"])
    recalled: dict = {}
    frames: list = []

    class BenchEngine(RunEngine):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.sampling = sampling
            self.word_bias = word_bias

        def _wire_priority(self, run):
            return PRIORITY

        async def _prepare_recall(self, run, **kw):
            await super()._prepare_recall(run, **kw)
            recalled[run.run_id] = {"block": getattr(run, "recall_block", "") or "",
                                    "query": getattr(run.turn, "recall_text", None)
                                    or run.turn.text}

        async def submit(self, turn):
            frames.append({"system_context": turn.system_context, "text": turn.text})
            return await super().submit(turn)

    with Store.open(db) as store:
        cls = pairs.bench_assembler(at)
        asm = live_shape.live_assembler(store, cls=cls, count_tokens=approx_tokens)
        asm.align(approx_tokens)
        live_shape.walk_day(db, asm, session=session, turns=day)
        stamps = Stamps()
        engine = BenchEngine(
            store=store, gateway=gateway, assembler=asm, broadcast=stamps, tools=None,
            recall=functools.partial(recall_for_turn, tz=ZoneInfo(asm.tz)),
            priority=PRIORITY, merge_window_s=0.0,
            remark_silence=lambda: RemarkHold(speak=l4.speakable, check=l4.check_run,
                                              precheck=l4.precheck_run))
        decision = decision_of(item, store, at)
        store_key, note, want = perform._want_of(store, decision)
        if note:
            mark = perform._inferred_mark(store, store_key)
            if mark:
                note = f"{note} ({mark})"
            seen = perform._seen_for(store, store_key)
            if seen:
                from mind import sighting

                note = sighting.speak_from_look(note, seen)
            elif perform._eyes_only(store, store_key):
                from mind import worth

                note = worth.check_words(note)
        extra: dict = {}
        if hasattr(perform, "_telling_of"):
            grounds, form = perform._telling_of(store, decision, at=at)
            extra = {"grounds": grounds, "form": form}
        texts: dict = {}
        inner = gateway.stream_turn

        def stream_turn(req):
            run_id = str((req.tags or {}).get("run_id") or "")

            async def gen():
                async for d in inner(req):
                    t = getattr(d, "text", None)
                    if isinstance(t, str):
                        texts[run_id] = texts.get(run_id, "") + t
                    yield d
            return gen()

        gateway.stream_turn = stream_turn
        t0 = time.monotonic()
        try:
            row = await l4.words(
                engine, store, enabled=True, rest_factor=1.0, asleep=False, hold=None,
                tts_ok=lambda: True, answerer=None, session_id=session, who="id:Ryan",
                agenda_id=decision["agenda_id"], why="act", subject=decision["subject"],
                origin=decision["origin"], source="agenda", note=note, store_key=store_key,
                item_why=decision["candidate_why"], listener="Ryan", **extra)
        finally:
            gateway.stream_turn = inner
        took = time.monotonic() - t0
        attempts = []
        from brain.context.emotion_tags import parse_reply

        from mind import recount
        for run_id, text in texts.items():
            speech = parse_reply(text.strip(), head=True)[0].strip()
            claims = recount.is_recount(speech)
            rests = recount.rests_on(store, speech) if claims else None
            attempts.append({"run_id": run_id, "text": text, "speech": speech,
                             "claims": bool(claims),
                             "unsupported": bool(claims) and rests is None,
                             "recall": recalled.get(run_id)})
        await engine.aclose()
    for suffix in ("", "-wal", "-shm", "-journal"):
        made = pathlib.Path(f"{db}{suffix}")
        if made.exists():
            made.unlink()
    out = {k: v for k, v in item.items()}
    out.update(arm=arm, session=session, decision=decision, note=note,
               grounds=extra.get("grounds"), form=extra.get("form"),
               frames=frames, attempts=attempts, l4={k: row.get(k) for k in (
                   "admitted", "reason", "outcome", "unspeakable", "retried", "note_chars",
                   "run_id", "rung", "want", "call_ms")},
               took_s=round(took, 2), copied=copied, prompt=live_shape.REBUILT)
    return out


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("arm", choices=("old", "new"))
    ap.add_argument("dump")
    ap.add_argument("items")
    ap.add_argument("out")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    import brain
    import mind

    print("brain from", brain.__file__, "mind from", mind.__file__, flush=True)
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.turn.sampling import TurnSampling

    dump = json.load(open(args.dump))
    items = json.load(open(args.items))["items"]
    if args.only:
        keep = {int(x) for x in args.only.split(",")}
        items = [x for x in items if int(x["i"]) in keep]
    if args.limit:
        items = items[: args.limit]
    live = dump["live_request"]
    s = live.get("sampling") or {}
    sampling = TurnSampling(temperature=live.get("temperature"), top_p=s.get("top_p"),
                            top_k=s.get("top_k"))
    word_bias = {"speaking": {"logit_bias": dict(s.get("logit_bias") or {}),
                              "bad_words": list(s.get("bad_words") or []),
                              "entries": list(live.get("word_bias") or [])}}
    port = str(dump["tier_a"]["--port"])
    model = str(dump["tier_a"]["--served-model-name"])
    config = GatewayConfig(a=TierConfig(base_url=f"http://127.0.0.1:{port}",
                                        served_model_name=model),
                           b=TierConfig(base_url="http://192.168.88.3:8004",
                                        served_model_name="tier-b"))
    gateway = ModelGateway(config, transport=SshTierA(port))
    out = pathlib.Path(args.out)
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"b728-{args.arm}-", dir=str(out.parent)))
    with open(out, "a") as fh:
        for item in items:
            for attempt in range(3):
                try:
                    rec = await one(args.arm, item, dump, gateway, sampling, word_bias, work)
                    break
                except Exception as exc:  # noqa: BLE001 - back off and retry, never hammer
                    print("item", item["i"], "attempt", attempt, "failed:", repr(exc)[:300],
                          flush=True)
                    await asyncio.sleep(30 * (attempt + 1))
            else:
                rec = dict(item, arm=args.arm, failed=True)
            fh.write(json.dumps(rec, default=str) + "\n")
            fh.flush()
            print(args.arm, item["i"], item["kind"], (rec.get("l4") or {}).get("outcome"),
                  (rec.get("l4") or {}).get("reason"),
                  repr(((rec.get("attempts") or [{}])[-1]).get("speech", ""))[:120],
                  f"[{live_shape.REBUILT}]", flush=True)
    await gateway.aclose()
    #: Every copy was removed by its exact path after its item; the work
    #: directory this run made is empty and goes the same way.
    work.rmdir()


if __name__ == "__main__":
    asyncio.run(main())
