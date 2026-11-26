"""Score the receipt: a reply NAMES SOMETHING FROM ITS MIND when the one
matcher (`mind.subject.turn_on`, with the copy's own lexicon) puts its words
on the words of at least one mind text read from the copy: the sealed On my
mind items, every live agenda item's words, the 10 newest findings (question
and answer), the open goals' titles, and the thoughts (the inner life's last
line and the subconscious's recent lines). Usage: score.py MASTER_DB jsonl..."""
import json
import pathlib
import shutil
import sys
import tempfile
import time

from brain.context import blocks, invited
from brain.context import prelude as pre_mod
from brain.row_keys import MIND_INNER_LIFE_STATE_KEY, MIND_LAST_THOUGHT
from brain.store import Store

from mind import agenda, goals, subject

work = pathlib.Path(tempfile.mkdtemp())
db = work / "s.db"
shutil.copyfile(sys.argv[1], db)
db.chmod(0o600)
texts = []
with Store.open(db) as store:
    now = time.time()
    rows = pre_mod.on_my_mind_rows(store, now=now)
    p, c, g, i = blocks.on_my_mind_items(rows, now)
    texts += [("sealed", t) for t in (*p, *c, *i)]
    st = (store.get("state", agenda.STATE) or {}).get("json") or {}
    for r in st.get("items") or ():
        texts.append(("agenda", invited.item_text(store, r)[0]))
    for a, t in invited._findings(store, limit=10):
        texts += [("finding", a), ("finding", t)]
    for goal in goals.load(store).get("goals") or ():
        if goal.get("status") in goals.OPEN_STATUSES:
            texts.append(("goal", str(goal.get("title") or "")))
    inner = (store.get("state", MIND_INNER_LIFE_STATE_KEY) or {}).get("json") or {}
    surf = (store.get("state", blocks.SUBCONSCIOUS_SURFACE_KEY) or {}).get("json") or {}
    if isinstance(inner.get(MIND_LAST_THOUGHT), dict):
        texts.append(("thought", inner[MIND_LAST_THOUGHT].get("text") or ""))
    texts += [("thought", str(x.get("text") or "")) for x in surf.get(blocks.NOTICED_RECENT) or ()
              if isinstance(x, dict)]
    lex = subject.lexicon(store)
texts = [(k, t) for k, t in texts if t.strip()]
print("mind texts:", len(texts), {k: sum(1 for kk, _ in texts if kk == k) for k in
                                   ("sealed", "agenda", "finding", "goal", "thought")})
for path in sys.argv[2:]:
    n = 0
    for line in open(path):
        d = json.loads(line)
        hits = [(k, t[:50], m.record().get("words")) for k, t in texts
                if (m := subject.turn_on(d["reply"], t, lexicon=lex))]
        n += bool(hits)
        print(f"{d['arm']:6} {d['i']} {'YES' if hits else 'no '} {d['phrase']!r} -> "
              f"{d['reply'][:150]!r} | {hits[:2]}")
    print("==", path.split('/')[-1], "named something from its mind:", n, "of 10")
shutil.rmtree(work)
