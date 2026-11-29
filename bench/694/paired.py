"""Paired first-voice differences between the model's arms (bench/694/fv_*.json)."""
import json, statistics as st
A = {a: json.load(open(f"bench/694/fv_{a}.json")) for a in ("old", "new", "notrim")}
for x, y in (("new", "old"), ("notrim", "old"), ("new", "notrim")):
    dd = [A[x][k][0] - A[y][k][0] for k in A[x] if A[x][k][0] is not None and A[y][k][0] is not None]
    print(x, "-", y, "median", round(st.median(dd)), "mean", round(st.mean(dd)), "n", len(dd),
          "later", sum(1 for v in dd if v > 1), "earlier", sum(1 for v in dd if v < -1))
for a in A:
    v = [x[0] for x in A[a].values() if x[0] is not None]
    print(a, "mean", round(st.mean(v)), "p90", round(sorted(v)[int(.9 * len(v))]))
