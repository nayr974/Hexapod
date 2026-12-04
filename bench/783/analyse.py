"""Brief 783: the cost table and the answers' agreement from the arms' JSON.
usage: python -I analyse.py <bench_dir>  -> analysis.json, disagreements.md"""
import json, sys, pathlib, statistics as st
D = pathlib.Path(sys.argv[1]); L = ("live", "qwen4-mtp0", "qwen4-mtp1")
ld = lambda a, l: json.loads((D / f"{a}-{l}.json").read_text())["result"]
med = lambda xs: round(st.median([x for x in xs if x is not None]), 3) if [x for x in xs if x is not None] else None
out = {"cost": {}, "decode": {}, "voice": {}, "agree": {}}
fr = {l: ld("frozen", l) for l in L}
for l in L:
    fams = sorted({r["family"] for r in fr[l]})
    out["cost"][l] = {f: {"n": sum(r["family"] == f for r in fr[l]),
                          "ttft_ms": med([r["ttft_s"] * 1000 for r in fr[l] if r["family"] == f and r["ttft_s"]]),
                          "total_ms": med([r["total_s"] * 1000 for r in fr[l] if r["family"] == f]),
                          "completion_tokens": med([r["completion_tokens"] for r in fr[l] if r["family"] == f]),
                          "decode_tok_s": med([r["decode_tok_s"] for r in fr[l] if r["family"] == f]),
                          "parse_errors": sum(r["answer"] is None for r in fr[l] if r["family"] == f)} for f in fams}
    dec = ld("decode", l)
    out["decode"][l] = {"decode_tok_s_median": med([r["decode_tok_s"] for r in dec]), "ttft_ms_median": med([r["ttft_s"] * 1000 for r in dec]), "n": len(dec)}
    out["voice"][l] = ld("voice", l)["median_first_byte_ms"]
KEY = {"afterthought": lambda a: (a.get("kind"), a.get("agenda_item")),
       "late_context": lambda a: (bool(a.get("web_query")), bool(a.get("memory_query"))),
       "late_context_partial": lambda a: (bool(a.get("web_query")), bool(a.get("memory_query")), bool(a.get("react"))),
       "thread_note": lambda a: (a.get("to_me"), a.get("role"), a.get("move"))}
md = ["# 783 disagreements: live (Qwen3.6-35B-A3B) against Qwen4-35B-A3B (MTP 0)", "",
      "Key per family: " + "; ".join(["afterthought (kind, agenda_item)", "late_context (web_query non-empty, memory_query non-empty)",
      "late_context_partial (web non-empty, memory non-empty, react non-empty)", "thread_note (to_me, role, move)"]), ""]
for pair in (("live", "qwen4-mtp0"), ("qwen4-mtp0", "qwen4-mtp1")):
    a, b = ({r["id"]: r for r in fr[p]} for p in pair)
    res = {}
    for f, k in KEY.items():
        ids = sorted(i for i in a if a[i]["family"] == f)
        same_key = sum(1 for i in ids if a[i]["answer"] and b[i]["answer"] and k(a[i]["answer"]) == k(b[i]["answer"]))
        same_all = sum(1 for i in ids if a[i]["answer"] == b[i]["answer"])
        res[f] = {"n": len(ids), "key_agree": same_key, "exact_agree": same_all}
        if pair == ("live", "qwen4-mtp0"):
            md.append(f"## {f}: key agrees {same_key}/{len(ids)}, exact {same_all}/{len(ids)}")
            for i in ids:
                ka = k(a[i]["answer"]) if a[i]["answer"] else None; kb = k(b[i]["answer"]) if b[i]["answer"] else None
                if ka != kb:
                    md += ["", f"### {i} (exchange {a[i].get('id')})", f"- live:  `{json.dumps(a[i]['answer'], ensure_ascii=False)}`",
                           f"- qwen4: `{json.dumps(b[i]['answer'], ensure_ascii=False)}`"]
            md.append("")
    out["agree"]["%s_vs_%s" % pair] = res
(D / "analysis.json").write_text(json.dumps(out, indent=1))
(D / "disagreements.md").write_text("\n".join(md) + "\n")
print(json.dumps(out, indent=1))
