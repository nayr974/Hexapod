"""BRIEF 697 B (2): loom, reverie and preoccupation replayed on 2026-11-25..27
(12:00Z to 12:00Z, 697 A's days), every pass the live faculties ran (602), each
at its own instant over a scratch store that holds the pulled memory rows and
his turns UP TO that instant (ids kept, so a cited id resolves as it did).
Uncollected (bench/). Tier B at priority 10 (`call.tier_b`), user
`bench-697b-<faculty>-<arm>`, temperature 0, the faculty's own schema and
token bound; nothing is written on gx10-1.

Arms: `old` -- c4581b2ef's SYSTEM (old_prompts.json, captured from that tree)
and its render (`<id> (<source>): <text>`), run with the first build's
`apply`, which armed the realization as c4581b2ef did; `new` -- this tree's
`prepare` and `apply` as amended (planning's ruling): the thought as before,
first person, and separately a line to him or NONE; only the line arms. Each arm replays on its OWN
scratch store and this tree's `apply` decides what is minted (grounding,
near-duplicate, join, re-arm), so a name is what each arm would have minted.
Not replayed: the told and raised blocks (empty on a scratch store, both arms).

Usage (in the bench unit): reflective.py PULL.json.gz OLD_PROMPTS.json OUT.jsonl
                           SCRATCH_DIR --arm old|new
"""
import argparse
import gzip
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from call import LowMemory, tier_b  # noqa: E402

from brain.store import Store  # noqa: E402
from brain.store import store as store_mod  # noqa: E402
from mind import loom, preoccupation, reverie  # noqa: E402
from mind.common import epoch, iso  # noqa: E402

SPECS = {"loom": loom.LOOM, "reverie": reverie.REVERIE}
HIS = ("voice", "web")


def old_render(beats):
    return "\n".join(f"{b.id} ({b.source}): {b.text}" for b in beats)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pull")
    ap.add_argument("old")
    ap.add_argument("out")
    ap.add_argument("scratch")
    ap.add_argument("--arm", required=True, choices=("old", "new"))
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    pull = json.load(gzip.open(a.pull))
    old = json.load(open(a.old))
    rows = sorted([("m", r) for r in pull["memory"]] + [("t", r) for r in pull["turns"]],
                  key=lambda x: (x[1]["ts"], x[1]["id"]))
    passes = sorted(pull["passes"], key=lambda r: (r["ts"], r["id"]))
    if a.limit:
        passes = passes[:a.limit]
    db = pathlib.Path(a.scratch) / f"reflective-{a.arm}.db"
    for p in db.parent.glob(db.name + "*"):
        p.unlink()
    out = open(a.out, "w")
    with Store.open(db) as store:
        #: The scratch store's own rows (the pass rows `apply` writes) are
        #: numbered above every pulled id, so a pulled id is inserted as it was.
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
                        "superseded_by) values(?,?,?,?,?,?,?,?)",
                        (r["id"], r["ts"], "bench", r["session_id"], r["role"], r["text"],
                         r["source"], r["superseded_by"]))
                i += 1
            store._conn.commit()
            store_mod.utcnow = lambda now=now: iso(now)
            fac = pr["source"]
            if fac == "preoccupation":
                pass_ = preoccupation.prepare(store, now, session_id="reachy", his_sources=HIS)
            else:
                pass_ = loom.prepare(store, now, SPECS[fac], session_id="reachy",
                                     his_sources=HIS)
            rec = {"arm": a.arm, "faculty": fac, "pass_id": pr["id"], "ts": pr["ts"],
                   "live_armed": pr["json"].get("armed"),
                   "live_text": pr["json"].get("realization") or pr["json"].get("concern")}
            if pass_ is None:
                rec["outcome"] = "no substrate"
                out.write(json.dumps(rec) + "\n")
                continue
            if a.arm == "old":
                assert pass_.user == loom.render(pass_.beats) or fac == "preoccupation"
                pass_.system = old[fac]
                pass_.user = old_render(pass_.beats)
            try:
                text = tier_b([{"role": "system", "content": pass_.system},
                               {"role": "user", "content": pass_.user}],
                              user=f"bench-697b-{fac}-{a.arm}", schema=pass_.schema,
                              schema_name=fac, max_tokens=pass_.max_tokens)
                reply = json.loads(text)
                err = ""
            except LowMemory as exc:
                rec["outcome"] = f"stopped: {exc}"
                out.write(json.dumps(rec) + "\n")
                break
            except Exception as exc:  # noqa: BLE001 - recorded, not retried
                reply, text, err = None, "", repr(exc)[:200]
            if fac == "preoccupation":
                got = preoccupation.apply(store, now, reply, pass_)
            else:
                got = loom.apply(store, now, reply, pass_)
            rec.update(reply=reply, error=err, armed=got.get("armed"),
                       why=got.get("why"), minted=bool(got.get("armed")),
                       #: 697 B amended: the line to him the arm is asked by
                       #: (absent on the `old` arm, whose arm is the thought).
                       to_him=got.get("to_him"), thought=got.get("thought"))
            out.write(json.dumps(rec) + "\n")
            out.flush()
    out.close()


if __name__ == "__main__":
    main()
