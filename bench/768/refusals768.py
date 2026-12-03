"""Brief 768 READ FIRST: the matcher's refusals, from gx10-1's rows (mode=ro, stdlib).

    ssh ryan@192.168.88.1 'python3 - --since 2026-11-30T00:00:00Z' < bench/768/refusals768.py

Prints: (1) re-mints per UTC hour since --since, by cause, beside enters, with
perception's `tick_started` rows (each a restart, i.e. a publish) marked;
(2) for the newest 100 model_airplane refusals (held, prior_sighted): how many
share their tick with another model_airplane mint, the gap to the previous
model_airplane mint, renames touching the name within 2 s before, and
prior_keys; (3) the same newest refusals' neighbours in time: which other names
were minted or renamed in the same second.
"""
import argparse
import datetime as dt
import json
import os
import sqlite3
import statistics as st
from collections import Counter, defaultdict

ap = argparse.ArgumentParser()
ap.add_argument("--since", required=True)
ap.add_argument("--name", default="model_airplane")
ap.add_argument("--n", type=int, default=100)
a = ap.parse_args()
DB = os.path.expanduser("~/.local/share/hexapod/hexapod.db")
c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
print(f"read at {now}; since {a.since}")
EV = ("object.re_mint", "object.enter", "object.rename", "tick_started")
Q = ("SELECT id, ts, json_extract(json,'$.event'), json FROM ledger WHERE ts >= ? "
     "AND writer LIKE 'perception%' AND json_extract(json,'$.event') IN (?,?,?,?) ORDER BY id")
rows = [(i, ts, e, json.loads(j)) for i, ts, e, j in c.execute(Q, (a.since, *EV))]
print(f"query: {Q} -> {len(rows)} rows")


def cause(r):
    if r.get("prior_sighted") is False:
        return "rehydrated"
    return "refused" if r.get("held") else "forgot"


per = defaultdict(Counter)
starts = []
for _, ts, e, r in rows:
    h = ts[:13]
    if e == "object.re_mint":
        per[h][cause(r)] += 1
        if r.get("label") == a.name:
            per[h]["name"] += 1
    elif e == "object.enter":
        per[h]["enter"] += 1
        if r.get("label") == a.name:
            per[h]["name_enter"] += 1
    elif e == "tick_started":
        starts.append(ts)
print("(1) hour: refused forgot rehydrated enter | name re-mints name enters | restarts")
sh = Counter(s[:13] for s in starts)
for h in sorted(per):
    p = per[h]
    print(f"  {h}Z {p['refused']} {p['forgot']} {p['rehydrated']} {p['enter']} | "
          f"{p['name']} {p['name_enter']} | {sh.get(h, '')}")
print("perception tick_started:", ", ".join(starts))

mints = [(i, ts, r) for i, ts, e, r in rows if e == "object.re_mint"]
renames = [(ts, r) for _, ts, e, r in rows if e == "object.rename"]
target = [(i, ts, r) for i, ts, r in mints if r.get("label") == a.name and cause(r) == "refused"][-a.n:]
same_label_by_at = Counter(r.get("at") for _, _, r in mints if r.get("label") == a.name)
mints_by_sec = defaultdict(list)
for _, ts, r in mints:
    mints_by_sec[(r.get("at") or ts)[:19]].append(r.get("label"))
ren_by_sec = defaultdict(list)
for ts, r in renames:
    ren_by_sec[(r.get("at") or ts)[:19]].append(r)


def t(x):
    return dt.datetime.fromisoformat(x.replace("Z", "+00:00")).timestamp()


name_times = [t(r.get("at") or ts) for _, ts, r in mints if r.get("label") == a.name]
print(f"(2) newest {len(target)} {a.name} refusals, {target[0][1] if target else '-'} .. "
      f"{target[-1][1] if target else '-'}")
dup = sum(1 for _, _, r in target if same_label_by_at[r.get("at")] > 1)
print(f"  share their `at` with another {a.name} mint (two boxes one tick): {dup}")
gaps = []
for _, ts, r in target:
    x = t(r.get("at") or ts)
    prev = [y for y in name_times if y < x]
    if prev:
        gaps.append(x - prev[-1])
if gaps:
    print(f"  gap to the previous {a.name} mint, s: p10 {sorted(gaps)[len(gaps)//10]:.2f} "
          f"p50 {st.median(gaps):.2f} p90 {sorted(gaps)[9*len(gaps)//10]:.2f}")
near = 0
kinds = Counter()
for _, ts, r in target:
    x = t(r.get("at") or ts)
    for ts2, rr in renames:
        y = t(rr.get("at") or ts2)
        if 0 <= x - y <= 2.0 and a.name in (rr.get("from"), rr.get("to")):
            near += 1
            kinds[(rr.get("from"), rr.get("to"), rr.get("why"))] += 1
            break
print(f"  a rename touching {a.name} within 2 s before: {near}; top: {kinds.most_common(5)}")
pk = [r.get("prior_keys") for _, _, r in target]
print(f"  prior_keys: min {min(pk)} max {max(pk)}; since_last_seen_s: "
      f"{Counter(round(r.get('since_last_seen_s') or 0) for _, _, r in target).most_common(6)}")
co = Counter()
for _, ts, r in target:
    for lab in mints_by_sec[(r.get("at") or ts)[:19]]:
        if lab != a.name:
            co[lab] += 1
print(f"(3) other names minted in the same second: {co.most_common(8)}")
rn = Counter()
for _, ts, r in target:
    for rr in ren_by_sec[(r.get("at") or ts)[:19]]:
        rn[(rr.get("from"), rr.get("to"))] += 1
print(f"    renames in the same second: {rn.most_common(8)}")
