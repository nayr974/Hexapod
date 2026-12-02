"""BRIEF 730's bench, step 3: up to ten items per producer written by 728's
telling frame, on Tier A at the live sampling, one call at a time.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

Each item `produce.py` made is written by 728's bench machinery unchanged
(`tests/bench728/run.py`'s `one`: a private copy of the dump as of the item's
instant, the item's bench session `bench-730-<producer>-<i>`, 724's
constructor, this tree's `perform._want_of`, `_telling_of` and `l4.words`
with its checks and 715's recount search, gx10-1's Tier A by
`ssh ryan@192.168.88.1 curl` at priority 2). What 730 adds is the decision:
the producer's own item (`store_key`, `why`, `origin`) and the producer's row
as it stood (`mind.found`'s entry), put in the copy's state.

Chosen by seed 730, up to `PER_PRODUCER`; fewer when the week made fewer.

Usage: lines.py DUMP.json PRODUCE.json PRODUCER OUT.jsonl
"""
import asyncio
import importlib.util
import json
import pathlib
import random
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SEED = 730
PER_PRODUCER = 10
FEED_LINES = 5


def _run728():
    spec = importlib.util.spec_from_file_location("run728", HERE.parent / "bench728" / "run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run728"] = mod
    spec.loader.exec_module(mod)
    return mod


def state_rows(producer: str, item: dict, ts: str) -> list[tuple]:
    if producer == "found":
        body = {"cursor": item["ledger_id"], "entries": [item["entry"]]}
        return [("mind.found", ts, ts, "bench.730", json.dumps(body))]
    if producer == "feed":
        #: The story as the one that stands (planning's ruling (b)).
        h = item["entry"]["hash"]
        body = {"seen": {}, "cursor": None, "entries": [item["entry"]], "fetch": [h],
                "standing": h}
        return [("mind.feed", ts, ts, "bench.730", json.dumps(body))]
    if producer == "followups":
        body = {"entries": [item["entry"]], "nights": {}}
        return [("mind.followups", ts, ts, "bench.730", json.dumps(body))]
    raise ValueError(producer)


_NOTE = None


async def main() -> None:
    global _NOTE
    from mind import followups as fu

    _NOTE = fu.note
    dump_path, produce_path, producer, out_path = sys.argv[1:5]
    run = _run728()
    run.PREFIX = "bench-730"
    import brain
    import mind

    print("brain from", brain.__file__, "mind from", mind.__file__, flush=True)
    from brain.gateway import GatewayConfig, ModelGateway, TierConfig
    from brain.turn.sampling import TurnSampling

    dump = json.load(open(dump_path))
    made = json.load(open(produce_path))["producers"][producer]["items"]
    rng = random.Random(SEED)
    chosen = sorted(rng.sample(range(len(made)), min(PER_PRODUCER, len(made))))
    if producer == "feed":
        #: Planning's re-bench (12-02): the five highest-valued stories, each
        #: written as the one that stands.
        chosen = list(range(min(FEED_LINES, len(made))))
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
    from arms import SshTierA

    gateway = ModelGateway(config, transport=SshTierA(port))
    out = pathlib.Path(out_path)
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"b730-{producer}-", dir=str(out.parent)))
    base_state = [tuple(r) for r in dump["state"]]
    with open(out, "a") as fh:
        for n, idx in enumerate(chosen):
            made_item = made[idx]
            row = made_item["item"]
            item = {"i": n, "kind": producer, "origin": row["origin"], "ts": made_item["ts"],
                    "store_key": row["store_key"], "produced": made_item}
            decision = {"subject": row["subject"], "origin": row["origin"],
                        "store_key": row["store_key"], "candidate_why": row.get("why") or "",
                        "event_id": "", "event_text": "", "agenda_id": row["id"],
                        "why": "act"}
            run.decision_of = lambda _item, _store, _at, d=decision: dict(d)
            dump["state"] = base_state + state_rows(producer, made_item, made_item["ts"])
            dump["state"] = [r for r in dump["state"] if not (
                r[0] in ("mind.found", "mind.feed", "mind.followups") and r[3] != "bench.730")]
            if producer == "followups":
                #: The note says the date as it stands to the item's own
                #: instant (planning's ruling (5)), not to the bench's clock.
                from mind import followups as fu

                fu.note = (lambda store, key, now=None, _at=made_item["at"],
                           _orig=_NOTE: _orig(store, key, now=_at))
                #: And the wrong-day check reads the same instant.
                from brain.social import l4 as l4_mod

                l4_mod.CLOCK = lambda _at=made_item["at"]: _at
            session = f"bench-730-{producer}-{n}"
            assert session != "reachy"
            for attempt in range(3):
                try:
                    rec = await run.one(producer, item, dump, gateway, sampling, word_bias, work)
                    break
                except Exception as exc:  # noqa: BLE001 - back off, never hammer
                    print("item", n, "attempt", attempt, "failed:", repr(exc)[:300], flush=True)
                    await asyncio.sleep(30 * (attempt + 1))
            else:
                rec = dict(item, arm=producer, failed=True)
            fh.write(json.dumps(rec, default=str) + "\n")
            fh.flush()
            print(producer, n, (rec.get("l4") or {}).get("outcome"),
                  (rec.get("l4") or {}).get("reason"),
                  repr(((rec.get("attempts") or [{}])[-1]).get("speech", ""))[:160], flush=True)
    await gateway.aclose()
    work.rmdir()


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent / "bench645"))
    sys.path.insert(0, str(HERE.parent / "bench633"))
    asyncio.run(main())
