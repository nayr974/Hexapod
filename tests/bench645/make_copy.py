"""BRIEF 645's bench, step 2: a scratch store of this tree's schema seeded with
the memory rows `dump.py` read (all `state`, the `memory` ledger, the findings),
then made read-only: every arm copies it, nothing writes it.
A harness, not a test. Usage: make_copy.py DUMP.json OUT.db"""
import json
import os
import pathlib
import sqlite3
import stat
import sys

from brain.store import Store

dump = json.load(open(sys.argv[1]))
out = pathlib.Path(sys.argv[2])
with Store.open(out):
    pass
c = sqlite3.connect(out)
c.executemany("INSERT OR REPLACE INTO state (key, ts, updated_at, writer, json) "
              "VALUES (?,?,?,?,?)", [tuple(r) for r in dump["state"]])
c.executemany("INSERT OR IGNORE INTO ledger (id, ts, writer, source, json) VALUES (?,?,?,?,?)",
              [tuple(r) for r in dump["ledger"]])
c.commit()
print("state", c.execute("select count(*) from state").fetchone()[0],
      "ledger", c.execute("select count(*) from ledger").fetchone()[0],
      "finding_fts", c.execute("select count(*) from finding_fts").fetchone()[0])
c.close()
os.chmod(out, stat.S_IRUSR | stat.S_IRGRP)
