"""424: loop count. A loop = some word 6-gram occurring >= 3 times in one output.
Words: lowercase, split on whitespace, surrounding punctuation stripped.
Usage: loops.py turns-B.jsonl [turns-C.jsonl ...]"""
import collections, json, statistics, string, sys
for path in sys.argv[1:]:
    recs = [json.loads(l) for l in open(path)]
    loops, errs, toks, tps, words, finish = [], 0, [], [], [], collections.Counter()
    for r in recs:
        if "error" in r:
            errs += 1; continue
        w = [x.strip(string.punctuation + "“”‘’—").lower() for x in (r["output"] or "").split()]
        w = [x for x in w if x]
        c = collections.Counter(tuple(w[i:i + 6]) for i in range(len(w) - 5))
        hit = [" ".join(g) for g, n in c.items() if n >= 3]
        if hit: loops.append((r["turn_id"], hit[0], c[tuple(hit[0].split())]))
        t = r.get("timings") or {}
        toks.append(t.get("predicted_n", 0)); tps.append(t.get("predicted_per_second", 0)); words.append(len(w))
        finish[r.get("finish")] += 1
    print(f"{path}: n={len(recs)} errors={errs} loops={len(loops)} finish={dict(finish)} "
          f"out_tokens median={statistics.median(toks)} max={max(toks)} words median={statistics.median(words)} "
          f"decode_tps median={statistics.median(tps):.2f}")
    for l in loops: print("  loop", l)
