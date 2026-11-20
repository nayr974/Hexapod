# 565: his turns in the window (role='user', source IN ('voice','web'), session_id='reachy'), per local day;
# and those that ask for quiet/sleep (LIKE '%quiet%' / '%sleep%' / '%nap%' / '%shut up%' / '%silen%'). Read-only.
import sqlite3, datetime, collections
from zoneinfo import ZoneInfo
TZ = ZoneInfo("America/Vancouver")
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat())
c = collections.Counter()
cols = [r[1] for r in con.execute("pragma table_info(turns)")]
print("cols", cols)
for ts, text in con.execute("""select ts, text from turns where role='user' and source in ('voice','web') and session_id='reachy'
        and ts >= '2026-11-17T08:00:00Z' and ts < '2026-11-20T00:40:00Z' order by id"""):
    d = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(TZ).date(); c[d] += 1
    t = (text or "").lower()
    if any(w in t for w in ("quiet", "sleep", "nap", "shut up", "silen")): print("ASK", ts, (text or "")[:100])
print("his turns per local day", dict(c))
