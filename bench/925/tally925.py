"""BRIEF 925: every label-free number in the results doc, from the raw rows.

  python3 -I bench/925/tally925.py bench/925/raw > bench/925/raw/tally.txt
"""
import collections
import json
import re
import statistics as st
import sys

R = sys.argv[1]
PERSON = {"person", "man", "woman", "boy", "girl", "child", "people", "human", "adult"}


def rows(name):
    return [json.loads(x) for x in open(f"{R}/{name}")]


def q(v):
    v = sorted(v)
    return f"median {st.median(v):.0f} ms, p90 {v[int(0.9 * len(v))]:.0f} ms, max {v[-1]:.0f} ms (n {len(v)})"


def dcount(r):
    m = re.search(r"objects: ([^;]*)", r.get("description") or "")
    n = sum(1 for x in (m.group(1).split(",") if m else []) if x.strip().lower() in PERSON)
    return "2+" if n >= 2 else str(n)


live = {r["clip"]: r for r in rows("live.jsonl")}
mall = rows("mirage_t1.jsonl")
mir = {r["clip"]: r for r in mall if r["kind"] != "dark"}
ids = list(live)
print("## time per frame")
print("live Tier B gist, all:", q(x["ms"] for x in live.values()))
for k in ("gist", "clip"):
    print(f"live Tier B gist, {k} items:", q(x["ms"] for x in live.values() if x["kind"] == k))
print("live tokens in/out median:", st.median(x["tokens"]["in"] for x in live.values()),
      st.median(x["tokens"]["out"] for x in live.values()), "finish", dict(collections.Counter(x["finish"] for x in live.values())))
for name, f in (("mirage 1 thread (scored run)", "mirage_t1.jsonl"), ("mirage 4 threads, ptrace-every-call strace", "mirage_t4_ptrace.jsonl")):
    rr = [x for x in rows(f) if x["kind"] != "dark"]
    print(f"{name}: describe {q(x['describe_ms'] for x in rr)}; form {q(x['form_ms'] for x in rr)}; "
          f"both {q(x['describe_ms'] + x['form_ms'] for x in rr)}")
print("## answers over the 120")
for name, d in (("live", live), ("mirage form", mir)):
    for f in ("people", "doing", "interruptible"):
        print(f"{name} {f}: {dict(collections.Counter(str(x.get(f)) for x in d.values()))}")
print("mirage interruptible raw:", dict(collections.Counter(str(x["inter_raw"]) for x in mir.values())))
print("mirage best non-abstain: people", dict(collections.Counter(x["people_best"][0] for x in mir.values())),
      "doing", dict(collections.Counter(x["doing_best"][0] for x in mir.values())),
      "interruptible", dict(collections.Counter(x["inter_best"][0] for x in mir.values())))
ab = sorted(x["doing_abstain"] for x in mir.values())
print(f"mirage activity abstain mass: median {st.median(ab):.3f}, min {ab[0]:.3f}")
print("mirage describe-count people:", dict(collections.Counter(dcount(x) for x in mir.values())))
print("## mirage against live (same frame)")
for f in ("people", "doing", "interruptible"):
    print(f"{f}: equal {sum(mir[c].get(f) == live[c].get(f) for c in ids)}/120")
print(f"describe-count people equal to live: {sum(dcount(mir[c]) == live[c]['people'] for c in ids)}/120; "
      f"live 1 and a person noun in objects: {sum(live[c]['people'] == '1' and dcount(mir[c]) != '0' for c in ids)}"
      f"/{sum(live[c]['people'] == '1' for c in ids)}; live 0 and none: "
      f"{sum(live[c]['people'] == '0' and dcount(mir[c]) == '0' for c in ids)}/{sum(live[c]['people'] == '0' for c in ids)}")
print("## dark and black frames (mirage)")
for x in mall:
    if x["kind"] == "dark":
        print(f"{x['clip']}: people {x['people']} doing {x['doing']} interruptible {x['interruptible']} ({x['inter_raw']}) | {x['description']}")
t1 = [json.loads(x) for x in open(f"{R}/mirage_t4_ptrace.jsonl")]
same = sum((a["people"], a["doing"], a["interruptible"], a["description"]) ==
           (b["people"], b["doing"], b["interruptible"], b["description"]) for a, b in zip(t1, mall))
print(f"## mirage 4-thread run and 1-thread run give identical answers: {same}/{len(mall)}")
