"""Brief 786: self-agreement pooled over every pair of runs per wording.
usage (from bench/786): python3 -I pool.py > pooled.txt"""
import json, itertools, sys
F = ("to_me", "role", "move")
QLAST = {"thread_note-03", "thread_note-04", "thread_note-05", "thread_note-09", "thread_note-10", "thread_note-11"}
sets = {"old wording (step 0 + base2)": ["run-1.json", "run-2.json", "base2-run-1.json", "base2-run-2.json"],
        "try2/3 (short ask clause)": ["try2-run-3.json", "try2-run-4.json", "try3-run-3.json", "try3-run-4.json"],
        "try1 (to_me+ask, not kept)": ["try1-run-3.json", "try1-run-4.json"],
        "try4/5 (ask clause of try1, to_me as was)": ["try4-run-3.json", "try4-run-4.json", "try5-run-3.json", "try5-run-4.json"]}
for name, files in sets.items():
    runs = [json.load(open(f)) for f in files]
    pairs = list(itertools.combinations(range(len(runs)), 2))
    def agree(f):
        return sum(sum(runs[i][k]["answer"][f] == runs[j][k]["answer"][f] for k in range(12)) for i, j in pairs) / len(pairs)
    allt = sum(sum(all(runs[i][k]["answer"][f] == runs[j][k]["answer"][f] for f in F) for k in range(12)) for i, j in pairs) / len(pairs)
    per_pair = [sum(all(runs[i][k]["answer"][f] == runs[j][k]["answer"][f] for f in F) for k in range(12)) for i, j in pairs]
    asks = sum(r[k]["answer"]["move"] == "ask" for r in runs for k in range(12) if r[k]["id"] in QLAST)
    print(f"{name}: runs={len(runs)} pairs={len(pairs)} mean agree of 12: to_me={agree('to_me'):.2f} role={agree('role'):.2f} move={agree('move'):.2f} all_three={allt:.2f} per_pair={per_pair}; ask on question-last items {asks}/{6*len(runs)}")
