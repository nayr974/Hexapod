# 565: Ryan's presence intervals from person.enter/person.leave (key id:Ryan), perception source,
# since 2026-11-01. An interval opens at the first enter with none open and closes at the next leave.
# Per America/Vancouver local day: total present seconds (interval split at local midnight). Read-only.
import sqlite3, json, datetime, collections
from zoneinfo import ZoneInfo
TZ = ZoneInfo("America/Vancouver")
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat())
def p(ts): return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
q = """select id, ts, json_extract(json,'$.event') from ledger
       where source='perception' and json_extract(json,'$.event') in ('person.enter','person.leave')
       and json_extract(json,'$.key')='id:Ryan' and ts >= '2026-11-01' order by id"""
ivs = []; open_ = None; n_enter = n_leave = 0
for i, ts, ev in con.execute(q):
    if ev == "person.enter":
        n_enter += 1
        if open_ is None: open_ = (i, p(ts))
    else:
        n_leave += 1
        if open_ is not None:
            ivs.append((open_[0], open_[1], i, p(ts))); open_ = None
print("enters", n_enter, "leaves", n_leave, "intervals", len(ivs), "open_at_end", open_)
day = collections.defaultdict(float); dayiv = collections.defaultdict(list)
for ei, a, li, b in ivs:
    t = a
    while t < b:
        loc = t.astimezone(TZ)
        nxt = (loc.replace(hour=0, minute=0, second=0, microsecond=0) + datetime.timedelta(days=1)).astimezone(datetime.timezone.utc)
        e = min(b, nxt)
        day[loc.date()] += (e - t).total_seconds(); dayiv[loc.date()].append((ei, li, t, e))
        t = e
for d in sorted(day):
    long_ = max((e - s).total_seconds() for _, _, s, e in dayiv[d])
    print(d, "present_h %.2f" % (day[d] / 3600), "intervals", len(dayiv[d]), "longest_h %.2f" % (long_ / 3600))
