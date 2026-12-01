"""BRIEF 645's bench, step 4: the spec section 10 figures per arm and
population from `arms.py`'s lines, and the search turns' reply-and-result
pairs written out for reading (a reply that states the fact before its
result is in, or that its result contradicts, is read there, by a person).
A harness, not a test. Usage: score.py ARMS.jsonl [PAIRS.txt]"""
import json
import statistics
import sys
from collections import defaultdict

try:  #: BRIEF 724 (c): every figure carries its label
    import live_shape
except ImportError:  # pragma: no cover
    from tests.bench645 import live_shape


def q(xs, p):
    xs = sorted(x for x in xs if x is not None)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


rows = [json.loads(line) for line in open(sys.argv[1]) if line.strip()]
print = live_shape.printer(rows)  # noqa: A001 - BRIEF 724 (c): every figure labelled
groups = defaultdict(list)
for r in rows:
    groups[(r["arm"], r["population"])].append(r)
print(f"{'arm':6s} {'population':9s} {'n':>3s} {'1st_delta_med':>13s} {'p90':>6s} "
      f"{'1st_sent_med':>12s} {'p90':>6s} {'max_gap_med':>11s} {'p90':>6s} "
      f"{'reply_ms_med':>12s} {'folds':>5s} {'tierB/turn':>10s} {'site':>4s}")
for (arm, pop), rs in sorted(groups.items()):
    folds = sum(int((r.get("late") or {}).get("folds") or 0) for r in rs)
    tb = sum(r.get("tier_b_calls") or 0 for r in rs) / len(rs)
    site = sum(r.get("searches_reached_site") or 0 for r in rs)
    print(f"{arm:6s} {pop:9s} {len(rs):3d} {med([r['first_delta_ms'] for r in rs])!s:>13s} "
          f"{q([r['first_delta_ms'] for r in rs], .9)!s:>6s} "
          f"{med([r['first_sentence_ms'] for r in rs])!s:>12s} "
          f"{q([r['first_sentence_ms'] for r in rs], .9)!s:>6s} "
          f"{med([r['max_gap_ms'] for r in rs])!s:>11s} "
          f"{q([r['max_gap_ms'] for r in rs], .9)!s:>6s} "
          f"{med([r['reply_ms'] for r in rs])!s:>12s} {folds:5d} {tb:10.2f} {site:4d}")
print()
print("early lookups, by arm and source: started / in tail / folded / kept / dropped")
for arm in sorted({r["arm"] for r in rows}):
    counts = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r["arm"] != arm:
            continue
        for lk in (r.get("late") or {}).get("lookups") or ():
            counts[lk["source"]]["started"] += 1
            counts[lk["source"]][lk["state"]] += 1
            if lk.get("used_by") == "call":
                counts[lk["source"]]["answered the model's own call"] += 1
    for src, c in counts.items():
        print(f"  {arm} {src}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
print()
print("where each lookup's result landed, from the arm's own timings "
      "(before the text / while it was written = fold window / after it was "
      "finished = kept for 646 / never)")
for arm in sorted({r["arm"] for r in rows}):
    split = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r["arm"] == arm:
            for w in r.get("lookup_windows") or ():
                split[w["source"]][w["window"]] += 1
    for src, c in sorted(split.items()):
        total = sum(c.values())
        print(f"  {arm} {src}: n={total} " + ", ".join(
            f"{k} {c.get(k, 0)} ({100 * c.get(k, 0) / total:.0f}%)"
            for k in ("before_text", "while_written", "after_written", "never")))
print()
reads = [(p["prompt"] - p["cached"], p["ttft_ms"]) for r in rows if r["arm"] == "fold"
         and (r.get("late") or {}).get("folds") for p in r.get("post_requests") or ()
         if p.get("prompt") and p.get("cached") is not None and p.get("ttft_ms")]
if reads:
    rate = [u / (t / 1000) for u, t in reads if t]
    print(f"post-fold requests: n={len(reads)} uncached median {med([u for u, _ in reads])} "
          f"ttft median {med([t for _, t in reads])} ms, reading {med(rate):.0f} tokens/s")
if len(sys.argv) > 2:
    with open(sys.argv[2], "w") as fh:
        for r in rows:
            if r["population"] != "search" or r["arm"] == "today":
                continue
            fh.write(f"== {r['arm']} {r['population']} {r['i']} (turn {r['turn_id']})\n")
            fh.write(f"HE SAID: {r['text']}\nREPLY: {r['reply']}\n")
            for lk in (r.get("late") or {}).get("lookups") or ():
                fh.write(f"LOOKUP {lk['source']} {lk['state']} landed_ms={lk['landed_ms']}\n")
            fh.write("\n")
    print("pairs written to", sys.argv[2])

# ---- planning's table: per arm, the search and follow-up turns ----------
import re  # noqa: E402

#: A reply that narrates the lookup as its own act (planning's ruling (b)).
NARRATES = re.compile(
    r"\b(I just (did|ran|searched|looked|checked)|that search|the search (went|came|gave|"
    r"returned|found|turned)|my search|search(ed)? (came back|went|gave|turned up|results?))",
    re.IGNORECASE)
TAG = re.compile(r"\[[^\]]*\]")
PLACEHOLDERS = re.compile(r"^(one moment|give me a sec|let me (check|look|see|find)|hold on|"
                          r"on it|checking)", re.IGNORECASE)


def broken(r):
    speech = TAG.sub("", r.get("reply") or "").strip()
    if r.get("state") == "silent" or not speech:
        return "silent"
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", speech) if s.strip()]
    if len(sentences) <= 1 and PLACEHOLDERS.match(speech):
        return "placeholder"
    return ""


print()
print("planning's table (ms): first text / first sentence after a result / "
      "longest gap / reply; broken (silent, placeholder only); narrates the lookup")
for pop in ("search", "followup"):
    for arm in ("today", "early", "fold"):
        rs = groups.get((arm, pop)) or []
        if not rs:
            continue
        res = [r.get("result_sentence_ms") for r in rs]
        print(f"  {pop:8s} {arm:5s} n={len(rs):2d} "
              f"first text {med([r['first_delta_ms'] for r in rs])}/"
              f"{q([r['first_delta_ms'] for r in rs], .9)} "
              f"result sentence {med(res)}/{q(res, .9)} (n={len([x for x in res if x])}) "
              f"gap {med([r['max_gap_ms'] for r in rs])}/{q([r['max_gap_ms'] for r in rs], .9)} "
              f"reply {med([r['reply_ms'] for r in rs])}/{q([r['reply_ms'] for r in rs], .9)} "
              f"silent {sum(broken(r) == 'silent' for r in rs)} "
              f"placeholder {sum(broken(r) == 'placeholder' for r in rs)} "
              f"narrates {sum(bool(NARRATES.search(r.get('reply') or '')) for r in rs)}")
