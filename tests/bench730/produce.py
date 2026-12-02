"""BRIEF 730's bench, step 2: the items each producer would have made over his
last seven days, from rows that exist, by THIS tree's producer code.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

A private copy of the dump (every `state` row, the dumped ledger rows, every
turn of `reachy`) is built once in scratch; each producer is then run on it
at the instants it would have run, with the turns after each instant out of
its reach (`reach.context` and `found.raised_by` read only up to their `now`).

FOUND: each `inner_life.resolved` / `inner_life.detailed` row of the week is
taken by `found.entry_from` as the harvester would take it. The rows written
before 730 carry no pass stamp, so the bench names the pass that wrote each
one by the pass row the inner life wrote after it (the next `mind.inner_life`
row by id: its `trigger`), and a pass after a talk is given the talk's end as
the stamp of his newest turn before the row (the live stamp is the scene's
own; this is the nearest the rows keep). The item is priced at the collect
after the row (`+600 s`, the agenda's cadence) by `found.item_for`.

Per item one JSON object: the producer, the instant, the entry, the item's
value and its terms, its note (`residents.note_for_key`), its grounds as the
frame words them (`telling.ground_lines`). And per producer the items made
per hour, the STOP's measure ("more than a handful of items an hour at
rest").

Usage: produce.py DUMP.json OUT.json [found ...]
"""
import datetime as dt
import json
import pathlib
import sqlite3
import sys
import tempfile
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench645"))

import live_shape  # noqa: E402


def epoch(ts: str) -> float:
    return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()


def build(dump: dict, path: pathlib.Path) -> None:
    from brain.store import Store

    with Store.open(path):
        pass
    conn = sqlite3.connect(path)
    try:
        conn.executemany("INSERT OR REPLACE INTO state (key, ts, updated_at, writer, json) "
                         "VALUES (?,?,?,?,?)", [tuple(r) for r in dump["state"]])
        rows = [tuple(r) for r in dump["ledger"]]
        rows += [(r["id"], r["ts"], r["writer"], r["source"], r["json"])
                 for r in dump.get("route") or ()]
        conn.executemany("INSERT OR IGNORE INTO ledger (id, ts, writer, source, json) "
                         "VALUES (?,?,?,?,?)", rows)
        live_shape._insert(conn, "turns", dump["turns"])
        conn.commit()
    finally:
        conn.close()


def _pass_of(route: list[dict], row_id: int) -> dict:
    for r in route:
        if int(r["id"]) <= row_id:
            continue
        d = json.loads(r["json"])
        if d.get("event") == "mind.inner_life":
            return d
    return {}


def found_items(store, dump: dict) -> list[dict]:
    from mind import found, reach, residents, telling

    route = sorted(dump.get("route") or (), key=lambda r: int(r["id"]))
    his = sorted(((epoch(t["ts"]), t) for t in dump["turns"]
                  if t.get("role") == "user" and t.get("source") in ("voice", "web")),
                 key=lambda x: x[0])
    out = []
    for r in route:
        payload = json.loads(r["json"])
        if payload.get("event") not in (found.EVENT_RESOLVED, found.EVENT_DETAILED):
            continue
        p = _pass_of(route, int(r["id"]))
        stamped = dict(payload)
        stamped.setdefault("pass", str(p.get("trigger") or ""))
        at_row = epoch(r["ts"])
        if stamped["pass"] == found.PASS_ENDED:
            before = [a for a, _t in his if a <= at_row]
            stamped.setdefault("session", "reachy")
            stamped.setdefault("talk_end", before[-1] if before else at_row)
        entry = found.entry_from(store, int(r["id"]), r["ts"], stamped)
        if entry is None:
            continue
        now = float(entry["at"]) + 600.0
        ctx = reach.context(store, now=now, session="reachy")
        item = found.item_for(entry, ctx, now=now)
        key = item.store_key
        state = {"cursor": int(r["id"]), "entries": [entry]}
        store.set("state", found.STATE, {"json": state}, writer="bench.730")
        decision = {"origin": "found", "store_key": key}
        out.append({
            "producer": "found", "ts": dt.datetime.fromtimestamp(now, dt.UTC).isoformat()
            .replace("+00:00", "Z"), "at": now, "ledger_id": int(r["id"]),
            "pass": stamped["pass"], "entry": entry, "item": item.as_row(now=now),
            "value": item.value, "why": item.why,
            "note": residents.note_for_key(store, key),
            "grounds": telling.ground_lines(telling.grounds(store, decision, now=now)),
            "form": telling.form_of(store, decision, now=now)})
    return out


class LocalBge:
    """bge-small in THIS process (the brain's own `BgeSmallEmbedder`, 133 MB of
    ONNX on two CPU threads), behind the gateway's `embed` shape."""

    def __init__(self) -> None:
        from brain.gateway.embed import BgeSmallEmbedder

        self.model = BgeSmallEmbedder()
        assert self.model.available(), "no bge-small snapshot on this box"
        self.model.load()
        self.texts = 0

    async def embed(self, texts, **_kw):
        self.texts += len(texts)
        return self.model.encode(list(texts))


def feed_items(store, dump: dict) -> list[dict]:
    """FEED, as ruled in round 3 (12-02): the stories are the briefing
    summariser's. What exists on the store: the newest summarise run's row
    (`briefing.summary`: its text and its stories; each run overwrites it, and
    the ledger keeps counts and a sha per run, never the text) and the fetch
    it read (`briefing.cache`, whose `fetched_at` the summary names). The
    fetch's headlines are recorded as feed rows at their own `fetched_at`, and
    THIS tree's `brain.mind_loop.feed.prep` takes the summary's stories (bge-
    small in process for each story's headline and his turns; no model call),
    chooses the one that stands, and the cache's rows carrying links, reads
    nothing (a bench reads no page). Every story is returned, the one that
    stands first, then in the producer's own rank."""
    import asyncio

    from brain.mind_loop import feed as feed_prep

    from mind import feed, telling

    cache = next(json.loads(b) for k, _t, _u, _w, b in dump["state"] if k == "briefing.cache")
    summ = next(json.loads(b) for k, _t, _u, _w, b in dump["state"] if k == "briefing.summary")
    at = epoch(cache["fetched_at"])
    rows = [i for i in cache.get("items") or () if i.get("kind") != "weather" and i.get("title")]
    feed.record_fetch(store, rows, now=at)
    now = epoch(summ["at"]) + 600.0
    bge = LocalBge()

    async def no_page(url):
        return {"ok": False, "error": "a bench reads no page"}

    got = asyncio.run(feed_prep.prep(store, bge, now=now, read=no_page))
    state = feed.load(store)
    ranked = sorted(state["entries"], key=lambda e: (e["hash"] != state["standing"],
                                                     -float(e.get("value") or 0.0),
                                                     int(e.get("order") or 0)))
    out = []
    for e in ranked:
        key = f"{feed.KEY_PREFIX}{e['hash']}"
        decision = {"origin": "feed", "store_key": key}
        item = feed.item_for(e, now=now)
        out.append({
            "producer": "feed", "ts": dt.datetime.fromtimestamp(now, dt.UTC).isoformat()
            .replace("+00:00", "Z"), "at": now, "entry": e, "item": item.as_row(now=now),
            "value": e.get("value"), "why": item.why, "stands": e["hash"] == state["standing"],
            "note": feed.note_of(e),
            "grounds": telling.ground_lines(telling.grounds(store, decision, now=now)),
            "form": telling.form_of(store, decision, now=now)})
    print("feed: summary", summ.get("at"), "stories", got.get("stories"), "headlines",
          got.get("headlines"), "standing", state["standing"], flush=True)
    SUMMARY.update({"at": summ.get("at"), "for_date": summ.get("for_date"),
                    "fetched_at": summ.get("fetched_at"), "sha": summ.get("sha"),
                    "text": summ.get("text"), "stories": summ.get("stories")})
    return out


SUMMARY: dict = {}


def per_hour(items: list[dict]) -> dict:
    hours = Counter(dt.datetime.fromtimestamp(i["at"], dt.UTC).strftime("%Y-%m-%dT%H")
                    for i in items)
    return {"items": len(items), "hours_with_items": len(hours),
            "max_per_hour": max(hours.values(), default=0),
            "hours_over_5": sorted(h for h, n in hours.items() if n > 5),
            "by_hour": dict(sorted(hours.items()))}


def main() -> None:
    dump = json.load(open(sys.argv[1]))
    out_path = pathlib.Path(sys.argv[2])
    producers = sys.argv[3:] or ["found"]
    from brain.store import Store

    work = pathlib.Path(tempfile.mkdtemp(prefix="b730-produce-", dir=str(out_path.parent)))
    db = work / "copy.db"
    build(dump, db)
    result = {"read_at": dump["read_at"], "since": dump["since"], "producers": {},
              "summary": SUMMARY}
    with Store.open(db) as store:
        for name in producers:
            items = {"found": found_items, "feed": feed_items}[name](store, dump)
            result["producers"][name] = {"items": items, "rate": per_hour(items)}
            print(name, json.dumps(per_hour(items)["items"]),
                  "max/hour", per_hour(items)["max_per_hour"], flush=True)
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=1, default=str)
    for suffix in ("", "-wal", "-shm", "-journal"):
        made = pathlib.Path(f"{db}{suffix}")
        if made.exists():
            made.unlink()
    work.rmdir()


if __name__ == "__main__":
    main()
