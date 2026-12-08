"""902 part 4 analysis: hub = first_delta wall - gateway first-token wall, split by what can stand between (D)."""
import json, sys, collections as C, datetime as dt
H = json.load(open(sys.argv[1]))
def T(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
def pct(a, q):
    a = sorted(a); return None if not a else round(a[min(len(a) - 1, int(q * len(a)))], 1)
def fmt(a): return f"n {len(a):4d} p50 {pct(a,.5)} p90 {pct(a,.9)}" if a else "n 0"
by = C.defaultdict(list)
for g in H["gw"]:
    if g["tier"] != "a" or g["ttft"] is None or g["tot"] is None: continue
    g["start"] = T(g["ts"]) - g["tot"] / 1000; g["ft"] = g["start"] + g["ttft"] / 1000
    by[g["run"]].append(g)
def outcome(s):
    if not isinstance(s, dict): return "none" if s is None else str(s)[:20]
    return str(s.get("outcome") or s.get("state") or "?")
print("spec shapes:", C.Counter(tuple(sorted(s)) if isinstance(s, dict) else repr(s)[:10] for s in H["spec"].values()).most_common(3))
rows = []
for r, mk in H["marks"].items():
    L = sorted(by.get(r, []), key=lambda g: g["start"])
    if not L: continue
    fd = T(mk["anchor_ts"]) + mk["m"]["first_delta"] / 1000
    first = L[0]
    deliv = [g for g in L if g["ft"] <= fd + 0.0005]
    d = deliv[-1] if deliv else None
    rows.append({"run": r, "h899": (fd - first["ft"]) * 1000, "hdel": (fd - d["ft"]) * 1000 if d else None,
                 "nreq": len(L), "spec": outcome(H["spec"].get(r)), "open": H["open"].get(r, {}),
                 "dp": (H["dp"].get(r) or {}).get("mode"), "fc": mk["m"].get("first_clause"), "fdm": mk["m"]["first_delta"],
                 "commit_after_ft": None})
print("runs with first_delta and a Tier A row:", len(rows))
print("hub, 899 definition (first Tier A row of the run by start):", fmt([x["h899"] for x in rows]))
print("hub, delivering row (latest first token at or before first_delta):", fmt([x["hdel"] for x in rows if x["hdel"] is not None]),
      "| first_delta before any first token:", sum(x["hdel"] is None for x in rows))
print("\nby speculation outcome (899 def | delivering row):")
for k, v in C.Counter(x["spec"] for x in rows).most_common():
    xs = [x for x in rows if x["spec"] == k]
    print(f"  {k:14s} {fmt([x['h899'] for x in xs])} | {fmt([x['hdel'] for x in xs if x['hdel'] is not None])}")
print("\nby Tier A requests on the run:")
for k in sorted(C.Counter(min(x["nreq"], 3) for x in rows)):
    xs = [x for x in rows if min(x["nreq"], 3) == k]
    print(f"  {k}{'+' if k==3 else ' '} {fmt([x['h899'] for x in xs])} | {fmt([x['hdel'] for x in xs if x['hdel'] is not None])}")
print("\nby reply opening (counts only; classes from the assistant row, delivering-row hub), single-request non-speculated runs:")
base = [x for x in rows if x["nreq"] == 1 and x["hdel"] is not None]
for cls in ("lead_tag", "say_prefix", "label_colon", "opens_question"):
    yes = [x["hdel"] for x in base if x["open"].get(cls)]; no = [x["hdel"] for x in base if x["open"] and not x["open"].get(cls)]
    print(f"  {cls:15s} yes {fmt(yes)} | no {fmt(no)}")
print("  no assistant row:", sum(1 for x in base if not x["open"]))
print("\nby decode mode (single request):", {k: fmt([x["hdel"] for x in base if x["dp"] == k]) for k in C.Counter(x["dp"] for x in base)})
print("asked_again rows:", len(H["asked"]), "check_ms", fmt([a["check_ms"] for a in H["asked"] if a.get("check_ms") is not None]),
      C.Counter(a["outcome"] for a in H["asked"]))
# first_delta -> first_clause (voice side, after the mark) for context
print("\nvoice side after the mark: first_delta -> first_clause ms", fmt([x["fc"] - x["fdm"] for x in rows if x["fc"] is not None]))

# ---- his turns only (a decode_pacing row: first_clause_hold), single Tier A request, with the filter replay
if len(sys.argv) > 2:
    TH_ = json.load(open(sys.argv[2]))
    tok = []
    for g in H["gw"]:
        if g["tier"] == "a" and g["ttft"] is not None and g["tot"] and (g["o"] or 0) > 5 and not g["err"]:
            tok.append((g["tot"] - g["ttft"]) / (g["o"] - 1))
    print("\n## his turns (first_clause_hold), Tier A decode interval ms/token (rows o>5):", fmt(tok))
    his = [x for x in rows if x["dp"] == "first_clause_hold" and x["hdel"] is not None]
    print("his turns, all requests:", fmt([x["hdel"] for x in his]), "| 899-def", fmt([x["h899"] for x in his]))
    for k in ("none", "aborted", "adopted"):
        print(f"  spec {k:8s}", fmt([x["hdel"] for x in his if x["spec"] == k]))
    one = [x for x in his if x["nreq"] == 1]
    print("single request:", fmt([x["hdel"] for x in one]))
    def hb(x): t = TH_.get(x["run"]); return None if not t or t["held"] is None else t["held"]
    print("  think-filter hold, word-pieces held before release (replay):", dict(sorted(C.Counter(min(hb(x), 6) if hb(x) is not None else -1 for x in one).items())))
    for lab, f in (("held 1 piece (first word completes on the next)", lambda h: h == 1),
                   ("held 0", lambda h: h == 0), ("held 2-3", lambda h: h in (2, 3)), ("held 4+", lambda h: h is not None and h >= 4)):
        print(f"    {lab:48s}", fmt([x["hdel"] for x in one if f(hb(x))]))
    st_ = [x["hdel"] for x in one if TH_.get(x["run"], {}).get("starter")]
    ns_ = [x["hdel"] for x in one if x["run"] in TH_ and not TH_[x["run"]]["starter"]]
    print(f"    first word in HEAD_STARTERS {fmt(st_)} | not {fmt(ns_)}")
    print("    lead stage tag:", fmt([x["hdel"] for x in one if x["open"].get("lead_tag")]), "| opens with a question:", fmt([x["hdel"] for x in one if x["open"].get("opens_question")]))
    ns = [x for x in one if x["run"] in TH_ and not TH_[x["run"]]["starter"] and not x["open"].get("lead_tag")]
    sx = [x for x in one if TH_.get(x["run"], {}).get("starter") or x["open"].get("lead_tag")]
    tot = sum(x["hdel"] for x in one)
    print(f"    plain opening (no starter, no lead tag): {fmt([x['hdel'] for x in ns])} p10 {pct([x['hdel'] for x in ns], .1)}")
    print(f"    starter or lead tag: {len(sx)} turns ({100*len(sx)/len(one):.1f}%), carry {100*sum(x['hdel'] for x in sx)/tot:.1f}% of summed hub ms; "
          f"share of turns with hub > 238 ms that are starter/tag: {sum(1 for x in sx if x['hdel']>238)}/{sum(1 for x in one if x['hdel']>238)}")
