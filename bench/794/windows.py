# How far back the recall_memory moments/made legs reach: the ts of the 500th newest row of each source, and
# the newest mark_moment / mind.made rows that fall outside that window.
c = connect(); g = guard(c)
out = {"guard": g}
for src, ev in (("memory", "mark_moment"), ("social", "mind.made")):
    edge = c.execute("select ts from ledger where source=? order by id desc limit 1 offset 499", (src,)).fetchone()[0]
    inside = c.execute("select count(*) from (select json from ledger where source=? order by id desc limit 500) where json_extract(json,'$.event')=?", (src, ev)).fetchone()[0]
    total = c.execute("select count(*) from ledger where source=? and json_extract(json,'$.event')=?", (src, ev)).fetchone()[0]
    out[f"{src}/{ev}"] = {"window_starts": edge, "in_window": inside, "all_time": total}
print(json.dumps(out))
