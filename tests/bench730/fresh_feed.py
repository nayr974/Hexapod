"""BRIEF 730's FEED bench as planning ruled it (12-02, the landing condition):
a FRESH fetch, the real fetch and the real summarise, on a private copy of the
dump.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

1. THE FETCH is the live integration's own (round 5 (4): the bench never
   reads or handles his sources): `briefing_fetch` on gx10-1, its cache read
   by the read-only dump (`dump.py`, `mode=ro`) minutes after it ran. Its
   headlines become `feed_item` rows on the COPY at the fetch's own time, as
   `fetch_handler` writes them (`mind.feed.record_fetch`).
2. THE SUMMARISE: THIS tree's `summarize_handler` over that cache (the plain
   prompt, round 5 (1)); its one Tier A call goes through `ssh
   ryan@192.168.88.1 curl` at priority 2, live sampling.
3. THE PREPARATION: `brain.mind_loop.feed.prep` (bge-small in process; no
   page read on a bench), which keeps the run's stories as `feed_story` rows
   and chooses the one that stands.

Out: every story of the run, each as the one that stands (its paragraph, note
and grounds), in `produce.py`'s shape, so `lines.py` writes a line for each;
and the summary text.

Usage: fresh_feed.py DUMP.json DB OUT.json
  DB is kept across runs (the second fetch sees the first's rows); each run
  takes the dump's `briefing.cache`.
"""
import asyncio
import dataclasses
import datetime as dt
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "bench728"))

import produce  # noqa: E402

PRIORITY = 2


class AtPriority:
    """The gateway, every call at the bench's priority (2)."""

    def __init__(self, gateway) -> None:
        self.gateway = gateway
        self.calls = 0

    async def complete(self, request):
        self.calls += 1
        return await self.gateway.complete(dataclasses.replace(request, priority=PRIORITY))


async def main() -> None:
    dump_path, db_path, out_path = sys.argv[1:4]
    from arms import SshTierA
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.integrations import briefing
    from brain.mind_loop import feed as feed_prep
    from brain.store import Store

    from mind import feed, telling

    dump = json.load(open(dump_path))
    db = pathlib.Path(db_path)
    if not db.exists():
        produce.build(dump, db)
    cache = next(json.loads(b) for k, _t, _u, _w, b in dump["state"]
                 if k == briefing.CACHE_KEY)
    live_summary = next(json.loads(b) for k, _t, _u, _w, b in dump["state"]
                        if k == briefing.SUMMARY_KEY)
    port = str(dump["tier_a"]["--port"])
    model = str(dump["tier_a"]["--served-model-name"])
    gateway = ModelGateway(GatewayConfig(a=TierConfig(base_url=f"http://127.0.0.1:{port}",
                                                      served_model_name=model),
                                         #: Tier B is never called by this bench.
                                         b=TierConfig(base_url="http://192.168.88.3:8004",
                                                      served_model_name="tier-b")),
                           transport=SshTierA(port))
    at_two = AtPriority(gateway)
    with Store.open(db) as store:
        t0 = time.time()
        #: The live fetch's cache, and its feed rows at the fetch's own time.
        store.set("state", briefing.CACHE_KEY, {"json": cache}, writer="bench.730")
        fetched_at = dt.datetime.fromisoformat(
            str(cache["fetched_at"]).replace("Z", "+00:00")).timestamp()
        feed.record_fetch(store, cache.get("items") or (), now=fetched_at)
        fetched = cache
        print("fetch", fetched.get("fetched_at"), "ok", fetched.get("ok"), "items",
              len(fetched.get("items") or ()), flush=True)
        started = dt.datetime.now(dt.UTC).isoformat().replace("+00:00", "Z")
        summary = await briefing.summarize_handler(store=store, gateway=at_two)()
        ended = dt.datetime.now(dt.UTC).isoformat().replace("+00:00", "Z")
        print("summarise", started, "to", ended, "calls", at_two.calls, "stories",
              len(summary.get("stories") or ()), flush=True)
        now = time.time()

        async def no_page(url):
            return {"ok": False, "error": "a bench reads no page"}

        got = await feed_prep.prep(store, produce.LocalBge(), now=now, read=no_page)
        state = feed.load(store)
        sha = str(summary.get("sha") or "")
        rows = [r for r in feed.day_stories(store, now=now) if r.get("sha") == sha]
        by = {e["hash"]: e for e in state["entries"]}
        items = []
        for r in rows:
            e = by.get(r["hash"]) or feed.entry_of_row(r)
            key = f"{feed.KEY_PREFIX}{e['hash']}"
            decision = {"origin": "feed", "store_key": key}
            item = feed.item_for(e, now=now)
            items.append({
                "producer": "feed", "ts": dt.datetime.fromtimestamp(now, dt.UTC).isoformat()
                .replace("+00:00", "Z"), "at": now, "entry": e, "item": item.as_row(now=now),
                "value": e.get("value"), "why": item.why,
                "stands": e["hash"] == state["standing"], "note": feed.note_of(e),
                "relating": r.get("relating") or "", "story_row": r,
                "grounds": telling.ground_lines(telling.grounds(store, decision, now=now)),
                "form": telling.form_of(store, decision, now=now)})
        result = {"read_at": dump["read_at"], "since": dump["since"],
                  "fetch": {k: fetched.get(k) for k in ("fetched_at", "ok")}
                  | {"items": len(fetched.get("items") or ())},
                  "summarise": {"started": started, "ended": ended, "priority": PRIORITY,
                                "calls": at_two.calls},
                  "prep": got, "took_s": round(time.time() - t0, 1),
                  "summary": {k: summary.get(k) for k in ("at", "for_date", "sha", "text",
                                                          "stories", "fetched_at")},
                  "live_summary": {k: live_summary.get(k) for k in ("at", "sha", "text")},
                  "producers": {"feed": {"items": items}}}
    await gateway.aclose()
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=1, default=str)
    print("stories", len(items), "standing", state["standing"], flush=True)


if __name__ == "__main__":
    asyncio.run(main())
