"""BRIEF 715: the recounts of three days, and the live agenda's, grounded by
`mind.recount` over the live session's own turns (pull_turns.py's projection,
read-only from gx10-1). Uncollected (bench/).

Usage: census715.py <turns.jsonl> <pull2.json> <pull3.json> > census715.json
"""
import json
import sys

from mind import recount


class Turns:
    """A read-only stand-in with `Store.query`'s shape for `turns`."""

    def __init__(self, path):
        cols = ["id", "ts", "session_id", "role", "source", "speech_outcome",
                "superseded_by", "run_id", "text"]
        self.rows = [dict(zip(cols, json.loads(line), strict=True)) for line in open(path)]

    def query(self, table, where=None, order=None, limit=None):
        assert table == "turns"
        out = [r for r in self.rows if all(r.get(k) == v for k, v in (where or {}).items()
                                           if not isinstance(v, dict))]
        out.sort(key=lambda r: -r["id"])
        return out[:limit] if limit else out


store = Turns(sys.argv[1])
newest = max(r["ts"] for r in store.rows)
since = None
from datetime import datetime, timedelta  # noqa: E402

since = (datetime.fromisoformat(newest.replace("Z", "+00:00")) - timedelta(days=3)).isoformat()[:19]
by_run = {}
for r in store.rows:
    by_run.setdefault(r["run_id"], []).append(r)
lines = []
for r in store.rows:
    if r["role"] != "assistant" or r["ts"][:19] < since or not r["text"]:
        continue
    users = [u for u in by_run.get(r["run_id"], []) if u["role"] == "user"]
    if users and users[0]["source"] in ("voice", "web", "overheard"):
        continue  # a reply, not an unprompted line
    cs = recount.claims(r["text"])
    if not cs:
        continue
    rests = recount.rests_on(store, r["text"])
    lines.append({"turn": r["id"], "ts": r["ts"], "outcome": r["speech_outcome"],
                  "text": r["text"][:240], "claims": [c.words for c in cs],
                  "rests_on": rests})
items = []
agenda = json.load(open(sys.argv[3]))
for it in agenda["items"]:
    text = it["words"] or str(it.get("subject") or "")
    if not recount.is_recount(text):
        continue
    items.append({**it, "never_submitted": it["submitted"] == 0,
                  "claims": [c.words for c in recount.claims(text)],
                  "rests_on": recount.rests_on(store, text)})
json.dump({"since": since, "newest_turn": newest, "agenda_read_at": agenda["read_at"],
           "lines": lines, "lines_n": len(lines),
           "lines_grounded": sum(1 for x in lines if x["rests_on"]),
           "agenda_items": len(agenda["items"]), "agenda_recounts": items,
           "agenda_recounts_n": len(items),
           "agenda_grounded": sum(1 for x in items if x["rests_on"]),
           "agenda_recounts_never_submitted": sum(1 for x in items if x["never_submitted"]),
           "agenda_never_submitted_grounded": sum(1 for x in items
                                                  if x["never_submitted"] and x["rests_on"])},
          sys.stdout, indent=1, ensure_ascii=False)
