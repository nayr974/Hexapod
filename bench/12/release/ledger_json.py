"""Shared reader: the ledger's `json` column is a JSON string of a JSON object
on this store, so a row needs decoding twice. Read-only, never writes."""
import json, sqlite3

STORE = str(__import__("pathlib").Path("~/.local/share/hexapod/hexapod.db").expanduser())

def rows(where="1", args=(), store=STORE):
    c = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    for rid, ts, src, js in c.execute(
        f"select id, ts, source, json from ledger where {where} order by id", args
    ):
        d = json.loads(js)
        if isinstance(d, str):
            d = json.loads(d)
        yield rid, ts, src, d
