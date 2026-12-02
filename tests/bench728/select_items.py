"""BRIEF 728's bench, step 2: thirty real agenda items of his last seven days,
chosen by seed (728), five from each of topic, curiosity, goal finding, connect,
notice and reflection (the nearest that exists: a topic whose own row is a
loom, reverie or preoccupation realisation; no loom, reverie or self item was
created in the week).

A harness, not a test. Tree-independent: both arms read the same ITEMS.json.

Each item: its kind, its origin as the agenda wrote it, the ts it was made
(the as-of instant for the turns its copy holds), and the refs it carried --
the store key, the item's why, the event it was bound to.

Usage: select_items.py DUMP.json ITEMS.json
"""
import json
import random
import sys

SEED = 728
PER_KIND = 5
REFLECTIVE = ("loom", "reverie", "preoccupation")


def main() -> None:
    dump = json.load(open(sys.argv[1]))
    state = {k: json.loads(body) if body else None
             for k, _ts, _up, _w, body in dump["state"]}
    created = {}
    for r in dump["created"]:
        d = json.loads(r["json"])
        created[d["agenda_ref"]] = {"origin": d.get("origin"), "ts": d.get("ts") or r["ts"],
                                    "topic": d.get("topic")}
    pools: dict[str, list] = {k: [] for k in ("topic", "curiosity", "goal", "connect",
                                              "notice", "reflection")}
    seen = set()
    for ref, c in sorted(created.items(), key=lambda kv: kv[1]["ts"]):
        if c["origin"] == "topic" and c.get("topic") and c["topic"] not in seen:
            row = state.get(c["topic"])
            if not isinstance(row, dict):
                continue
            seen.add(c["topic"])
            kind = "reflection" if row.get("origin") in REFLECTIVE else "topic"
            pools[kind].append({"kind": kind, "origin": "topic", "store_key": c["topic"],
                                "subject": c["topic"], "ts": c["ts"], "agenda_ref": ref})
    for r in dump["closed"]:
        d = json.loads(r["json"])
        c = created.get(d.get("agenda_ref"))
        key = d.get("topic")
        if not c or c["origin"] != "curiosity" or not key or key in seen:
            continue
        if not isinstance(state.get(key), dict):
            continue
        seen.add(key)
        pools["curiosity"].append({"kind": "curiosity", "origin": "curiosity",
                                   "store_key": key, "subject": key, "ts": c["ts"],
                                   "agenda_ref": d["agenda_ref"], "target": "id:Ryan"})
    goals = state.get("mind.goals") or {}
    since, now = dump["since"], dump["read_at"]
    import datetime as dt

    def iso(v):
        if isinstance(v, (int, float)):
            return dt.datetime.fromtimestamp(v, dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        return str(v or "")
    for g in [*(goals.get("goals") or ()), *(goals.get("archived") or ())]:
        for f in g.get("findings") or ():
            at = iso(f.get("at"))
            if since <= at <= now:
                pools["goal"].append({"kind": "goal", "origin": "goal", "goal": g.get("id"),
                                      "n": f.get("n"), "title": g.get("title"),
                                      "name": f.get("name") or "", "ts": at})
    for r in dump["thoughts"]:
        d = json.loads(r["json"])
        att = ((d.get("effect") or {}).get("attention") or {})
        ref = att.get("agenda_ref")
        if not ref or not att.get("ok") or ref not in created:
            continue
        cites = d.get("cites") or []
        first = cites[0] if cites else {}
        event = (str(first.get("id")) if first.get("table") == "ledger"
                 else f"t{first.get('id')}" if first.get("table") == "turns" else "")
        meets = str(d.get("meets") or "")
        his = meets.startswith("t") and meets[1:].isdigit()
        pools["connect"].append({"kind": "connect", "origin": "connect",
                                 "thought": d.get("thought"), "event": event, "meets": meets,
                                 "target": "id:Ryan" if his or att.get("touched") == "his words"
                                 else None, "ts": created[ref]["ts"], "agenda_ref": ref})
    for r in dump["notices"]:
        d = json.loads(r["json"])
        pools["notice"].append({"kind": "notice", "origin": "notice", "text": d.get("text"),
                                "ledger_id": d.get("ledger_id"), "novelty": d.get("novelty"),
                                "nearest": d.get("nearest"), "nearest_kind": d.get("nearest_kind"),
                                "similarity": d.get("similarity"), "ts": d.get("ts") or r["ts"],
                                "agenda_ref": d.get("agenda_ref")})
    rng = random.Random(SEED)
    items = []
    for kind in ("topic", "curiosity", "goal", "connect", "notice", "reflection"):
        pool = sorted(pools[kind], key=lambda x: str(x["ts"]))
        chosen = rng.sample(pool, min(PER_KIND, len(pool)))
        for x in sorted(chosen, key=lambda x: str(x["ts"])):
            items.append(x)
        print(kind, "pool", len(pool), "chosen", len(chosen))
    for i, x in enumerate(items):
        x["i"] = i
    json.dump({"seed": SEED, "read_at": dump["read_at"], "items": items},
              open(sys.argv[2], "w"), indent=1)


if __name__ == "__main__":
    main()
