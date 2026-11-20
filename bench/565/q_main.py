# 565: the quiet-day read. Read-only (mode=ro), streamed. Run on gx10-1 as `python3 /tmp/565_q_main.py`.
# Days: America/Vancouver local 2026-11-17, -18, -19 = [2026-11-17T08:00Z, cutoff 2026-11-20T00:40Z).
# Presence: Ryan (key id:Ryan) from person.enter to the next person.leave (perception source), as q_presence.py.
# Every social row is counted only if its ts falls inside a presence interval, bucketed by local hour.
import sqlite3, json, datetime, collections, statistics
from zoneinfo import ZoneInfo
TZ = ZoneInfo("America/Vancouver")
A, B = "2026-11-17T08:00:00.000Z", "2026-11-20T00:40:00.000Z"
con = sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)
print("now", datetime.datetime.now(datetime.timezone.utc).isoformat(), "window", A, B)
def P(ts): return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
tA, tB = P(A), P(B)
# ---- presence
ivs = []; op = None
for i, ts, ev in con.execute("""select id, ts, json_extract(json,'$.event') from ledger where source='perception'
        and json_extract(json,'$.event') in ('person.enter','person.leave') and json_extract(json,'$.key')='id:Ryan'
        and ts >= '2026-11-10' order by id"""):
    if ev == "person.enter":
        if op is None: op = P(ts)
    elif op is not None:
        a, b = max(op, tA), min(P(ts), tB)
        if a < b: ivs.append((a, b))
        op = None
if op is not None and op < tB: ivs.append((max(op, tA), tB))
import bisect
starts = [a for a, _ in ivs]
def bucket(ts):
    t = P(ts) if isinstance(ts, str) else ts
    k = bisect.bisect_right(starts, t) - 1
    if k < 0 or not (ivs[k][0] <= t < ivs[k][1]): return None
    l = t.astimezone(TZ); return "%s %02d" % (l.date(), l.hour)
pres = collections.Counter()
for a, b in ivs:
    t = a
    while t < b:
        l = t.astimezone(TZ); nxt = (l.replace(minute=0, second=0, microsecond=0) + datetime.timedelta(hours=1)).astimezone(datetime.timezone.utc)
        e = min(b, nxt); pres["%s %02d" % (l.date(), l.hour)] += (e - t).total_seconds(); t = e
print("PRESENCE intervals", len(ivs), "present_h %.2f" % (sum(pres.values()) / 3600), "hours_touched", len(pres))
# ---- rest timeline (gateway body.rest; state holds until the next row), as q_rest.py
rest = []
for ts, js in con.execute("""select ts, json from ledger where source='gateway' and json_extract(json,'$.event')='body.rest'
        and ts >= '2026-11-16T20:00:00Z' and ts < ? order by id""", (B,)):
    d = json.loads(js)
    rest.append((P(ts), "resting" if d.get("resting") else "quiet" if d.get("quiet") else "dim" if float(d.get("depth") or 0) > 0 else "awake"))
rts = [t for t, _ in rest]
def rstate(ts):
    t = P(ts) if isinstance(ts, str) else ts
    k = bisect.bisect_right(rts, t) - 1
    return rest[k][1] if k >= 0 else "?"
awake_s = collections.Counter()
for (t, st), nxt in zip(rest, rest[1:] + [(tB, None)]):
    for a, b in ivs:
        x, y = max(t, a), min(nxt[0], b)
        while x < y:
            l = x.astimezone(TZ); nh = (l.replace(minute=0, second=0, microsecond=0) + datetime.timedelta(hours=1)).astimezone(datetime.timezone.utc)
            e = min(y, nh); awake_s[("%s %02d" % (l.date(), l.hour), st)] += (e - x).total_seconds(); x = e
# ---- per-hour accumulators
H = collections.defaultdict(collections.Counter)
acts = []; outcomes = []; l4w = collections.Counter(); occ_vals = collections.defaultdict(list)
refusal_cells = collections.Counter(); offers_seen = set(); passed_src = collections.Counter(); nowant_why = collections.Counter()
dom_term = collections.Counter(); chosen_src = collections.Counter(); declined_ticks = collections.Counter()
agenda_new = collections.defaultdict(set); opening_kinds = collections.Counter()
want_rows = []; occ_rest = collections.Counter(); release = collections.Counter(); shortfall = collections.defaultdict(list)
q = """select id, ts, json from ledger where source='social' and ts >= ? and ts < ? and json_extract(json,'$.event') in
      ('social.act','social.outcome','social.initiate','social.l4','agenda.created','social.opening','agenda.taken_up','social.own_line.taken_up','agenda.raised')"""
for i, ts, js in con.execute(q, (A, B)):
    h = bucket(ts)
    if h is None: continue
    d = json.loads(js); ev = d["event"]; rs = rstate(ts)
    if ev == "social.act":
        acts.append((i, P(ts), h, d))
    elif ev == "social.outcome":
        outcomes.append((P(ts), d))
    elif ev in ("agenda.taken_up", "social.own_line.taken_up", "agenda.raised"):
        H[h][ev] += 1
    elif ev == "social.opening":
        opening_kinds[(str(d.get("kind")), rs)] += 1; H[h]["open:" + str(d.get("kind"))] += 1
    elif ev == "agenda.created":
        agenda_new[(h, str(d.get("origin")))].add(d.get("agenda_ref"))
    elif ev == "social.l4" and d.get("job") == "words":
        r = ("spoke" if d.get("admitted") and not d.get("reason") else ("refused:" if not d.get("admitted") else "") + str(d.get("reason")))
        l4w[r] += 1; H[h]["l4:" + r] += 1
    elif ev == "social.initiate":
        dsl = d.get("declined_since_last") or {}
        for k in ("asleep", "speaking", "quiet"):
            if isinstance(dsl.get(k), int): declined_ticks[k] += dsl[k]; H[h]["dtick:" + k] += dsl[k]
        if d.get("kind") == "declined":
            H[h]["declined:" + str(d.get("why"))] += 1; continue
        snap = json.dumps(d.get("drained_total"), sort_keys=True)
        if snap not in offers_seen:
            offers_seen.add(snap)
            for k, v in (d.get("drained") or {}).items(): H[h]["drain:" + k] += v
        occ = str(d.get("occasion") or "")[:2]
        c, p = d.get("chosen"), d.get("passed_over")
        H[h]["occ"] += 1
        for k, v in (d.get("refused") or {}).items(): H[h]["ref:" + k] += v
        if c and int(c.get("rung") or 0) != 6:
            cls = "acted_visible"; chosen_src[(c.get("source"), c.get("origin"), c.get("rung"))] += 1
        elif c:
            cls = "acted_mull_only"; chosen_src[(c.get("source"), c.get("origin"), c.get("rung"))] += 1
        elif p and float(p.get("want") or 0) > 0:
            cls = "want_refused"
        else:
            cls = "no_want"
        H[h]["cls:" + cls] += 1; occ_rest[(cls, occ, rs)] += 1
        if p and cls in ("want_refused", "no_want"):
            vis = "mull" if int(p.get("rung") or 0) == 6 else "visible"
            pr = p.get("pressures") or {}; want = float(p.get("want") or 0); floor = float(p.get("floor") or 0)
            val = float(p.get("value") or 0) + float(p.get("pressure") or 0) if "pressure" in p else float(p.get("value") or 0)
            if cls == "no_want":
                release[("no_want", vis, str(p.get("damper_why") or "-"), "clears_without_damper" if float(p.get("value") or 0) > floor else "not")] += 1
            else:
                for term, v in pr.items():
                    if term != "rung_cost" and float(v or 0) > 0 and want > floor - float(v):
                        release[("want_refused", vis, "drop:" + term)] += 1
                if p.get("why") == "posterior": release[("want_refused", vis, "posterior:act_p>floor")] += 1
                if p.get("why") == "resting": release[("want_refused", vis, "resting:would_clear" if want > floor else "resting:not")] += 1
                if p.get("why") == "cost": release[("want_refused", vis, "cost:short_by_median")] += 0; shortfall[vis].append(floor - want)
        if cls in ("want_refused", "acted_mull_only") and p and float(p.get("want") or 0) > 0:
            why = str(p.get("why")); hb = str(p.get("held_by") or "")
            pr = p.get("pressures") or {}
            top = max(pr.items(), key=lambda kv: float(kv[1] or 0))[0] if pr else "-"
            tag = cls
            refusal_cells[(tag, why, hb or "-", top)] += 1
            passed_src[(tag, str(p.get("source")), str(p.get("origin")), int(p.get("rung") or 0), why)] += 1
            occ_vals[(tag, why)].append((float(p.get("value") or 0), float(p.get("want") or 0), float(p.get("floor") or 0)))
            _vis = "mull" if int(p.get("rung") or 0) == 6 else "visible"
            occ_vals[(tag + ":" + _vis, "ALL")].append((float(p.get("value") or 0), float(p.get("want") or 0), float(p.get("floor") or 0)))
            occ_vals[(tag + ":" + _vis, why)].append((float(p.get("value") or 0), float(p.get("want") or 0), float(p.get("floor") or 0)))
            occ_vals[(tag, "ALL")].append((float(p.get("value") or 0), float(p.get("want") or 0), float(p.get("floor") or 0)))
            if cls == "want_refused": H[h]["wr:" + why] += 1
        if cls == "no_want":
            if p: nowant_why[(str(p.get("why")), str(p.get("damper_why") or "-"), str(p.get("source")), int(p.get("rung") or 0))] += 1
            else: nowant_why[("decided_0", "-", "-", -1)] += 1
# ---- acts: class and take-up
def act_class(d):
    c = d.get("cause") or {}
    if c.get("kind") == "answer": return None
    rung = int(d.get("rung") or 0); parts = d.get("parts") or []
    if rung in (4, 5): return "spoken"
    if c.get("kind") == "attention": return "look"
    if rung == 2 or d.get("render") == "standin_tick": return "sound"
    return "wordless"
act_rest = collections.Counter(); used = set(); census = collections.Counter(); ans = collections.Counter()
for i, t, h, d in acts:
    k = act_class(d); c = d.get("cause") or {}
    if k is None:
        ans[(d.get("kind"), d.get("why"), bool(d.get("delivered")))] += 1; H[h]["answer_acts"] += 1; continue
    reached = bool(d.get("delivered")) and (k == "spoken" or int(d.get("clients") or 0) > 0)
    took = False
    for j, (to, o) in enumerate(outcomes):
        if j in used or to < t or (to - t).total_seconds() > 180: continue
        if o.get("kind") == d.get("kind") and o.get("rung") == d.get("rung") and o.get("who") == d.get("who") and o.get("act") == d.get("why"):
            used.add(j); took = o.get("verdict") == "positive"; vb = o.get("verdict_by"); break
    cause = "%s/%s" % (c.get("kind"), (str(c.get("source") or "").split(":")[0]) or "-")
    census[(k, cause, reached, took)] += 1; act_rest[(k, rstate(t), reached)] += 1
    if reached: H[h]["act:" + k] += 1; H[h]["took"] += int(took)
    print("ACT", i, t.isoformat()[:19], h, k, d.get("kind"), d.get("rung"), cause, "reached", reached, "took", took, "| want", str(d.get("want") or c.get("why") or "")[:70])
print("\nACT_CENSUS (class, cause, reached, took_up): n")
for k, v in sorted(census.items(), key=lambda kv: -kv[1]): print("  ", k, v)
print("ANSWER_ACTS (kind, why, delivered): n  [prompted by an opening, not counted in (a)]")
for k, v in sorted(ans.items(), key=lambda kv: -kv[1]): print("  ", k, v)
print("\nL4_WORDS_IN_PRESENCE", dict(l4w))
print("CHOSEN (source, origin, rung): n", dict(chosen_src))
print("\nWANT_NOT_ACTED cells (class, why, held_by, largest floor term): n")
for k, v in sorted(refusal_cells.items(), key=lambda kv: -kv[1]): print("  ", k, v)
print("PASSED_OVER source (class, source, origin, rung, why): n")
for k, v in sorted(passed_src.items(), key=lambda kv: -kv[1]): print("  ", k, v)
print("MEDIANS (class, why): n, median value, median want, median floor(cost)")
for k, L in sorted(occ_vals.items()):
    print("  ", k, len(L), round(statistics.median(x[0] for x in L), 3), round(statistics.median(x[1] for x in L), 3), round(statistics.median(x[2] for x in L), 3))
print("\nNO_WANT (passed why, damper_why, source, rung): n")
for k, v in sorted(nowant_why.items(), key=lambda kv: -kv[1]): print("  ", k, v)
print("DECLINED_TICKS_reported_on_present_rows", dict(declined_ticks))
print("OPENINGS_IN_PRESENCE", dict(opening_kinds))
ag = collections.Counter(); 
for (h, o), s in agenda_new.items(): ag[o] += len(s)
print("AGENDA_CREATED distinct refs in presence by origin", dict(ag))
print("ACTS_BY_REST (class, rest, reached): n", dict(act_rest))
print("OCCASIONS_BY_REST (class, occasion prefix, rest): n")
for k, v in sorted(occ_rest.items(), key=lambda kv: -kv[1]): print("  ", k, v)
print("RELEASE counterfactuals on passed_over (see q_main.py):")
for k, v in sorted(release.items(), key=lambda kv: -kv[1]): print("  ", k, v)
for k, L in shortfall.items(): print("COST_SHORTFALL floor-want", k, "n", len(L), "median", round(statistics.median(L), 3))
tot = collections.Counter()
for (h, st), v in awake_s.items(): tot[st] += v
print("PRESENT_HOURS_BY_REST", {k: round(v / 3600, 2) for k, v in tot.items()})
print("\nHOURS")
keys = sorted({k for c in H.values() for k in c})
for h in sorted(pres):
    print("HOUR", h, "present_min %.0f" % (pres[h] / 60), "awake_min %.0f" % (awake_s[(h, "awake")] / 60), json.dumps({k: H[h][k] for k in keys if H[h][k]}, sort_keys=True))
