"""BRIEF 697c: the exact user message a replayed reflective pass was shown
(no model call) on THIS tree: the scratch store built as reflective.py builds it (with
run ids, pull697c.py), up to the
pass's instant, and this tree's `prepare`. Uncollected (bench/).

Usage: input_of.py PULL.json.gz SCRATCH_DIR PASS_ID > OUT.txt
"""
import gzip
import json
import pathlib
import sys

from brain.store import Store
from brain.store import store as store_mod
from mind import loom, preoccupation, reverie
from mind.common import epoch, iso


def main():
    pull = json.load(gzip.open(sys.argv[1]))
    pid = int(sys.argv[3])
    pr = next(p for p in pull["passes"] if p["id"] == pid)
    now = epoch(pr["ts"])
    db = pathlib.Path(sys.argv[2]) / f"input-{pid}.db"
    with Store.open(db) as store:
        for r in pull["memory"]:
            if epoch(r["ts"]) <= now:
                store._conn.execute("insert into ledger(id,ts,writer,source,json) values"
                                    "(?,?,?,?,?)", (r["id"], r["ts"], "bench", "memory",
                                                   json.dumps(r["json"])))
        for r in pull["turns"]:
            if epoch(r["ts"]) <= now:
                store._conn.execute(
                    "insert into turns(id,ts,writer,session_id,role,text,source,superseded_by,run_id)"
                    " values(?,?,?,?,?,?,?,?,?)", (r["id"], r["ts"], "bench", r["session_id"],
                                                 r["role"], r["text"], r["source"],
                                                 r["superseded_by"], r.get("run_id")))
        store._conn.commit()
        store_mod.utcnow = lambda: iso(now)
        fac = pr["source"]
        if fac == "preoccupation":
            p = preoccupation.prepare(store, now, session_id="reachy", his_sources=("voice", "web"))
        else:
            spec = loom.LOOM if fac == "loom" else reverie.REVERIE
            p = loom.prepare(store, now, spec, session_id="reachy", his_sources=("voice", "web"))
    for f in db.parent.glob(db.name + "*"):
        f.unlink()
    print(f"pass {pid} ({fac}) at {pr['ts']}; the user message it was shown:\n")
    print(p.user if p else "(no substrate)")


if __name__ == "__main__":
    main()
