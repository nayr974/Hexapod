"""Seed a scratch store (this tree's schema) with the mind rows dumped
read-only from gx10-1, then make it read-only. Usage: make_copy.py rows.json out.db"""
import json
import os
import pathlib
import sqlite3
import stat
import sys

from brain.store import Store

rows = json.load(open(sys.argv[1]))
out = pathlib.Path(sys.argv[2])
with Store.open(out):
    pass
c = sqlite3.connect(out)
c.executemany("INSERT INTO state (key, ts, updated_at, writer, json) VALUES (?,?,?,?,?)",
              [tuple(r) for r in rows["state"]])
c.executemany("INSERT INTO ledger (id, ts, writer, source, json) VALUES (?,?,?,?,?)",
              [tuple(r) for r in rows["ledger"]])
c.commit()
print("state", c.execute("select count(*) from state").fetchone()[0],
      "ledger", c.execute("select count(*) from ledger").fetchone()[0],
      "finding_fts", c.execute("select count(*) from finding_fts").fetchone()[0])
c.close()
os.chmod(out, stat.S_IRUSR | stat.S_IRGRP)
