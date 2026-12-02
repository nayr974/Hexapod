"""BRIEF 730's FEED bench as planning ruled it (12-02, the landing condition):
a FRESH fetch, running the real fetch and the real summarise, on a private
copy of the dump.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

1. THE FETCH: `brain.integrations.briefing.fetch_handler`, the live job's own
   code, over the feeds and the weather of his configured sources (the feed
   and weather entries only, read on gx10-1 in process and handed over in a
   scratch file; no calendar entry is read or fetched, and no value is ever
   printed). It writes `briefing.cache` and one `feed_item` row per new title
   to the COPY.
2. THE SUMMARISE: `summarize_handler`, the live job's own code, so with THIS
   tree's interest frame and its relating instruction; its one Tier A call
   goes through `ssh ryan@192.168.88.1 curl` at priority 2, live sampling.
3. THE PREPARATION: `brain.mind_loop.feed.prep` (bge-small in process; no
   page read on a bench), which keeps the run's stories as `feed_story` rows
   and chooses the one that stands.

Out: every story of the run, each as the one that stands (its paragraph, its
relating clause, note and grounds), in `produce.py`'s shape, so `lines.py`
writes a line for each; and the run's summary text beside the live store's
last summary (the text without the frame).

Usage: fresh_feed.py DUMP.json DB OUT.json SOURCES_FILE
  DB is kept across runs (the second fetch sees the first's rows).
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
    dump_path, db_path, out_path, sources_path = sys.argv[1:5]
    from arms import SshTierA
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.integrations import briefing
    from brain.integrations.secrets import IntegrationEnv
    from brain.mind_loop import feed as feed_prep
    from brain.store import Store

    from mind import feed, telling

    dump = json.load(open(dump_path))
    db = pathlib.Path(db_path)
    if not db.exists():
        produce.build(dump, db)
    live_summary = next(json.loads(b) for k, _t, _u, _w, b in dump["state"]
                        if k == "briefing.summary")
    env = IntegrationEnv({briefing.SOURCES_KEY: pathlib.Path(sources_path).read_text().strip()})
    integration = briefing.build(env)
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
        #: The runner's consult, as live: the probe GETs the first feed.
        probed = await integration.probe()
        integration.status.reachable = bool(probed.ok)
        print("probe ok", bool(probed.ok), flush=True)
        fetched = await briefing.fetch_handler(integration, integration.probe, store=store)()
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
                  "without_frame": {k: live_summary.get(k) for k in ("at", "sha", "text")},
                  "producers": {"feed": {"items": items}}}
    await gateway.aclose()
    await integration.aclose()
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=1, default=str)
    print("stories", len(items), "standing", state["standing"], flush=True)


if __name__ == "__main__":
    asyncio.run(main())
