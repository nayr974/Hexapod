"""BRIEF 730's bench, FOLLOW-UPS: the items the producer would have made over
his last seven days, from rows that exist, by THIS tree's code.

A harness, not a test (no `test_` prefix, so pytest does not collect it).

* his plans: `followups.plans` over today's `mind.route_intents_durable`
  (the durable intents the promotion reads);
* his ended events: `followups.events` over the briefing cache's events at
  the dump's read (only today's and tomorrow's are kept by the integration;
  rows fetched before 730 carry no `end`, so `followups.event_end` takes a
  day after an all-day start, an hour after a timed one);
* the night's call: `followups.nightly` for each of the seven days, on a
  private copy of the store, its one Tier A call made on gx10-1 at the live
  sampling (`ssh ryan@192.168.88.1 curl`, priority 2, one at a time, thinking
  off as a reply's), so each cite is checked by the code that will run.

Each kept entry is priced at its due instant (`followups.item_for`).

Usage: followups_bench.py DUMP.json OUT.json
"""
import datetime as dt
import json
import pathlib
import subprocess
import sys
import tempfile
import time
from zoneinfo import ZoneInfo

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import produce  # noqa: E402

PRIORITY = 2


class SshJson:
    """`complete_json` as the nightly's gateway handle is called, made by one
    `ssh ryan@192.168.88.1 curl` to Tier A's loopback port."""

    def __init__(self, port: str, model: str, sampling: dict, temperature: float | None):
        self.port, self.model = port, model
        self.sampling, self.temperature = sampling, temperature
        self.calls: list[dict] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=240.0, consumer=""):
        body = {"model": self.model, "messages": list(messages), "stream": False,
                "priority": PRIORITY,
                "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": schema_name, "schema": dict(schema), "strict": True}}}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        for k in ("top_p", "top_k"):
            if self.sampling.get(k) is not None:
                body[k] = self.sampling[k]
        if max_tokens:
            body["max_tokens"] = max_tokens
        remote = (f"curl -sS -m {int(deadline_s)} -H 'Content-Type: application/json' "
                  f"--data-binary @- http://127.0.0.1:{self.port}/v1/chat/completions")
        t0 = time.monotonic()
        got = subprocess.run(["ssh", "ryan@192.168.88.1", remote], input=json.dumps(body),
                             capture_output=True, text=True, timeout=deadline_s + 30)
        took = time.monotonic() - t0
        reply = json.loads(got.stdout)
        text = reply["choices"][0]["message"]["content"]
        self.calls.append({"consumer": consumer, "took_s": round(took, 1), "text": text,
                           "usage": reply.get("usage")})
        return json.loads(text)


def main() -> None:
    dump = json.load(open(sys.argv[1]))
    out_path = pathlib.Path(sys.argv[2])
    from brain.store import Store
    from mind.common import DEFAULT_TZ

    from mind import followups, reach, residents, telling

    work = pathlib.Path(tempfile.mkdtemp(prefix="b730-followups-", dir=str(out_path.parent)))
    db = work / "copy.db"
    produce.build(dump, db)
    read_at = produce.epoch(dump["read_at"])
    zone = ZoneInfo(DEFAULT_TZ)
    today = dt.datetime.fromtimestamp(read_at, zone).date()
    days = [today - dt.timedelta(days=k) for k in range(7, 0, -1)]
    live = dump["live_request"]
    gw = SshJson(str(dump["tier_a"]["--port"]), str(dump["tier_a"]["--served-model-name"]),
                 live.get("sampling") or {}, live.get("temperature"))
    digest = type("Digest", (), {"session_id": "reachy", "gateway": gw})()
    result = {"read_at": dump["read_at"], "since": dump["since"], "nights": [],
              "producers": {"followups": {}}}
    items = []
    with Store.open(db) as store:
        store.set("state", followups.STATE, {"json": {"entries": [], "nights": {}}},
                  writer="bench.730")
        for e in followups.plans(store) + followups.events(store, now=read_at):
            st = followups.load(store)
            followups._add(st, e)
            followups.save(store, st)
        for day in days:
            t0 = time.monotonic()
            out = followups.nightly(store, digest, day)
            out["took_s"] = round(time.monotonic() - t0, 1)
            out["refused_detail"] = (followups.load(store)["nights"].get(day.isoformat())
                                     or {}).get("refused")
            result["nights"].append(out)
            print("night", day, out, flush=True)
        for e in followups.load(store)["entries"]:
            now = max(float(e.get("due_at") or read_at), 0.0) + 600.0
            ctx = reach.context(store, now=now, session="reachy")
            item = followups.item_for(e, ctx, now=now, target="id:Ryan")
            decision = {"origin": "followup", "store_key": item.store_key}
            items.append({
                "producer": "followups",
                "ts": dt.datetime.fromtimestamp(now, dt.UTC).isoformat().replace("+00:00", "Z"),
                "at": now, "entry": e, "item": item.as_row(now=now), "value": item.value,
                "why": item.why, "note": residents.note_for_key(store, item.store_key),
                "grounds": telling.ground_lines(telling.grounds(store, decision, now=now)),
                "form": telling.form_of(store, decision, now=now)})
    result["calls"] = gw.calls
    result["producers"]["followups"] = {"items": items, "rate": produce.per_hour(items)}
    with open(out_path, "w") as fh:
        json.dump(result, fh, indent=1, default=str)
    for suffix in ("", "-wal", "-shm", "-journal"):
        made = pathlib.Path(f"{db}{suffix}")
        if made.exists():
            made.unlink()
    work.rmdir()
    print("followups:", len(items), "items; max/hour", result["producers"]["followups"]["rate"]
          ["max_per_hour"])


if __name__ == "__main__":
    main()
