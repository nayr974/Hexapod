"""868 cost read: for the seeded 120 of the 357 live wrong draws, his turn, the
robot's real reply, and the wrongly drawn page's section as it renders now (card
and view line), with its token count. Read-only store; no model call. stdin:
the sample JSON; stdout: JSONL, then one summary line."""
import json
import sys

from brain.context import blocks, prelude
from brain.context.blocks import approx_tokens
from brain.store import Store

s = Store.open_read_only("/home/ryan/.local/share/hexapod/hexapod.db")
got = prelude.pages_rows(s)
by_id = {e["id"]: e for e in blocks.pages_on_turn(got["pages"], got["names"])}
c = s._conn
sample = json.load(sys.stdin)
toks = []
for t in sample["turns"]:
    pid = sample["pages"][str(t)]
    his = c.execute("select text from turns where id=?", (t,)).fetchone()[0]
    rep = c.execute("select id, text from turns where session_id='reachy' and id > ? and "
                    "role='assistant' order by id limit 1", (t,)).fetchone()
    nxt_user = c.execute("select min(id) from turns where session_id='reachy' and id > ? and "
                         "role='user'", (t,)).fetchone()[0]
    reply = rep[1] if rep and (nxt_user is None or rep[0] < nxt_user) else ""
    entry = by_id.get(pid)
    section = blocks.render_page_on_turn(entry, room=100000) if entry else ""
    n = approx_tokens(section) if section else 0
    toks.append(n)
    print(json.dumps({"turn": t, "his": his, "reply": reply, "page": pid,
                      "section": section, "tokens": n}, ensure_ascii=False))
toks.sort()
print(json.dumps({"summary": True, "n": len(toks), "median_tokens": toks[len(toks) // 2],
                  "p90_tokens": toks[int(len(toks) * 0.9)]}))
