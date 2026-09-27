"""The mint story's shape as it was BEFORE task 113 C.2's fix, reconstructed
from `perception_views.py`'s own comment: `row` is the person's entities row,
`for row in rows:` 100 lines below rebinds it, and every field of the answer
then reads the last ledger row."""


def person(store, key, *, now=None):
    row = store.get("entities", key)
    pid = (row or {}).get("pid")
    rows = store.query("ledger", where={"source": "perception"})

    minted = None
    for row in rows:
        if row.get("event") != "person.minted":
            continue
        minted = {"best_cos": row.get("best_cos"), "reason": row.get("reason")}

    return {"label": (row or {}).get("label"), "pid": pid, "minted": minted}
