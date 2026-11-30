"""BRIEF 697c: 697 B's reflective replay (bench/697b/reflective.py, its `new`
arm, the same 602 passes of 2026-11-25..27, each at its own instant over a
scratch store of the pulled rows up to it) on THIS tree: the beats show the
reply beside his turn (4), the to-him check allows a request (3), and a line
near in meaning to an open item's line reinforces it (1). Uncollected
(bench/). Tier B at priority 10 (697 B's `call.tier_b`, imported), user
`bench-697c-<faculty>`, temperature 0, the faculty's own schema and token
bound; nothing is written on gx10-1.

The vectors are made as the brain makes them (`line_repeat.line_vectors`:
the line and every open item's line, cached by words) with the store's own
embedder in process (bge-small-en-v1.5, CPU), so a repeat is judged on the
replay's own open rows. The pull is pull697c.py's (697 B's plus run ids).

Usage (in the bench unit): reflective.py PULL.json.gz OUT.jsonl SCRATCH_DIR
"""
import argparse
import asyncio
import gzip
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "697b"))
from call import LowMemory, tier_b  # noqa: E402

from brain.gateway.embed import BgeSmallEmbedder  # noqa: E402
from brain.mind_loop import line_repeat  # noqa: E402
from brain.store import Store  # noqa: E402
from brain.store import store as store_mod  # noqa: E402
from mind import loom, preoccupation, residents, reverie  # noqa: E402
from mind.common import epoch, iso  # noqa: E402

SPECS = {"loom": loom.LOOM, "reverie": reverie.REVERIE}
HIS = ("voice", "web")


class Embedder:
    """`Gateway.embed`'s signature over the in-process embedder."""

    def __init__(self):
        self.e = BgeSmallEmbedder()
        self.e.load()

    async def embed(self, texts, **_kw):
        return self.e.encode(list(texts))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pull")
    ap.add_argument("out")
    ap.add_argument("scratch")
    a = ap.parse_args()
    pull = json.load(gzip.open(a.pull))
    rows = sorted([("m", r) for r in pull["memory"]] + [("t", r) for r in pull["turns"]],
                  key=lambda x: (x[1]["ts"], x[1]["id"]))
    passes = sorted(pull["passes"], key=lambda r: (r["ts"], r["id"]))
    db = pathlib.Path(a.scratch) / "reflective-697c.db"
    for p in db.parent.glob(db.name + "*"):
        p.unlink()
    gw, cache = Embedder(), {}
    out = open(a.out, "w")
    with Store.open(db) as store:
        store._conn.execute("insert into ledger(id,ts,writer,source,json) values"
                            "(900000000,'2026-01-01T00:00:00Z','bench','console','{}')")
        i = 0
        for pr in passes:
            now = epoch(pr["ts"])
            while i < len(rows) and epoch(rows[i][1]["ts"]) <= now:
                kind, r = rows[i]
                if kind == "m":
                    store._conn.execute("insert into ledger(id,ts,writer,source,json) "
                                        "values(?,?,?,?,?)", (r["id"], r["ts"], "bench",
                                                              "memory", json.dumps(r["json"])))
                else:
                    store._conn.execute(
                        "insert into turns(id,ts,writer,session_id,role,text,source,"
                        "superseded_by,run_id) values(?,?,?,?,?,?,?,?,?)",
                        (r["id"], r["ts"], "bench", r["session_id"], r["role"], r["text"],
                         r["source"], r["superseded_by"], r.get("run_id")))
                i += 1
            store._conn.commit()
            store_mod.utcnow = lambda now=now: iso(now)
            fac = pr["source"]
            if fac == "preoccupation":
                pass_ = preoccupation.prepare(store, now, session_id="reachy", his_sources=HIS)
            else:
                pass_ = loom.prepare(store, now, SPECS[fac], session_id="reachy",
                                     his_sources=HIS)
            rec = {"faculty": fac, "pass_id": pr["id"], "ts": pr["ts"]}
            if pass_ is None:
                rec["outcome"] = "no substrate"
                out.write(json.dumps(rec) + "\n")
                continue
            try:
                text = tier_b([{"role": "system", "content": pass_.system},
                               {"role": "user", "content": pass_.user}],
                              user=f"bench-697c-{fac}", schema=pass_.schema,
                              schema_name=fac, max_tokens=pass_.max_tokens)
                reply = json.loads(text)
                err = ""
            except LowMemory as exc:
                rec["outcome"] = f"stopped: {exc}"
                out.write(json.dumps(rec) + "\n")
                break
            except Exception as exc:  # noqa: BLE001 - recorded, not retried
                reply, text, err = None, "", repr(exc)[:200]
            if isinstance(reply, dict):
                pass_.lines = asyncio.run(line_repeat.line_vectors(
                    store, gw, [reply.get(residents.TO_HIM_FIELD)], cache=cache, now=now))
            if fac == "preoccupation":
                got = preoccupation.apply(store, now, reply, pass_)
            else:
                got = loom.apply(store, now, reply, pass_)
            rec.update(reply=reply, error=err, armed=got.get("armed"), why=got.get("why"),
                       minted=bool(got.get("armed")), to_him=got.get("to_him"),
                       thought=got.get("thought"), repeat_of=got.get("repeat_of"),
                       joined=got.get("joined"), cosine=got.get("cosine"),
                       replies_shown=pass_.user.count(" -- I said: "))
            out.write(json.dumps(rec) + "\n")
            out.flush()
    out.close()


if __name__ == "__main__":
    main()
