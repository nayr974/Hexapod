#!/usr/bin/env python3
"""Task 02 Part E. Fold one battery run into a row.

  ./analyze.py <label> [<label> ...]

Reads, per label, bench-matrix-<label>.json and snap-<label>-{pre,post}.txt
(all written by snap.sh / bench-matrix.sh in this directory) and prints the
prose/code/overall means plus the spec-decode and prefix-cache deltas across
the battery window. Stdlib only; contacts nothing.
"""
import json, os, re, sys

D = os.path.dirname(os.path.abspath(__file__))
PROSE = {"free prose (EN)", "free prose (FR)", "free prose (DE)"}
CODE  = {"code (EN)", "code (DE)"}

def counters(path):
    c = {}
    for line in open(path):
        m = re.match(r'\s*vllm:(\S+?)\{([^}]*)\}\s+([0-9.e+-]+)', line)
        if not m:
            continue
        name, labels, val = m.group(1), m.group(2), float(m.group(3))
        pos = re.search(r'position="(\d+)"', labels)
        key = f"{name}[{pos.group(1)}]" if pos else name
        c[key] = val
    return c

def meta(path):
    t = {}
    for line in open(path):
        m = re.match(r'(\w[\w -]*?)\s*:\s*(.*)', line)
        if m:
            t.setdefault(m.group(1).strip(), m.group(2).strip())
    return t

def row(label):
    res = json.load(open(os.path.join(D, f"bench-matrix-{label}.json")))["results"]
    tps = {r["probe"]: r["tok_s"] for r in res}
    # The math probe is refused by the script's own guard in some runs and not in
    # others, so a mean over "whatever survived" is not comparable across runs.
    # overall7 = mean of the seven probes that survived in EVERY run.
    def mean(keys):
        v = [tps[k] for k in keys if tps.get(k) is not None]
        return sum(v)/len(v) if v else None
    pre  = os.path.join(D, f"snap-{label}-pre.txt")
    post = os.path.join(D, f"snap-{label}-post.txt")
    a, b = counters(pre), counters(post)
    d = {k: b.get(k, 0) - a.get(k, 0) for k in b}
    drafts = d.get("spec_decode_num_drafts_total", 0)
    draft_t = d.get("spec_decode_num_draft_tokens_total", 0)
    acc = d.get("spec_decode_num_accepted_tokens_total", 0)
    per_pos = {int(k[k.index('[')+1:-1]): v
               for k, v in d.items() if k.startswith("spec_decode_num_accepted_tokens_per_pos_total[")}
    pq = d.get("prefix_cache_queries_total", 0)
    ph = d.get("prefix_cache_hits_total", 0)
    ma, mb = meta(pre), meta(post)
    return dict(
        label=label, tps=tps,
        prose=mean(PROSE), code=mean(CODE), overall=mean(tps.keys()),
        overall7=mean([k for k in tps if not k.startswith("math")]),
        math=tps.get("math (EN, eval-style)"),
        drafts=drafts, draft_t=draft_t, acc=acc,
        acceptance=(acc/draft_t if draft_t else None),
        acc_per_draft=(acc/drafts if drafts else None),
        # a draft step = one target forward; it emits the bonus token plus whatever
        # of the draft was accepted. ladder.md: 895/604 = 1.48 -> 2.48 per forward.
        per_fwd=(1 + acc/drafts if drafts else None),
        per_pos={p: (per_pos[p], per_pos[p]/drafts if drafts else None) for p in sorted(per_pos)},
        pq=pq, ph=ph, hit=(ph/pq if pq else None),
        gen=d.get("generation_tokens_total", 0), prompt=d.get("prompt_tokens_total", 0),
        t0=ma.get("when"), t1=mb.get("when"),
        load0=ma.get("loadavg"), load1=mb.get("loadavg"),
        started=ma.get("tier-a up"), pid=ma.get("tier-a pid"),
    )

def show(r):
    print(f"\n===== {r['label']} =====")
    print(f"  window   : {r['t0']} -> {r['t1']}")
    print(f"  tier-a   : pid {r['pid']}, {r['started']}")
    print(f"  loadavg  : pre {r['load0']} | post {r['load1']}")
    for k, v in r["tps"].items():
        tag = "PROSE" if k in PROSE else ("CODE " if k in CODE else "     ")
        print(f"    {tag} {k:24s} {'' if v is None else format(v,'5.1f')}")
    f = lambda x: "n/a" if x is None else f"{x:.2f}"
    print(f"  prose mean {f(r['prose'])}   code mean {f(r['code'])}   "
          f"overall {f(r['overall'])}   overall-excl-math {f(r['overall7'])}")
    print(f"  drafts {r['drafts']:.0f}  draft_tok {r['draft_t']:.0f}  accepted {r['acc']:.0f}"
          f"  acceptance {f(r['acceptance'])}")
    print(f"  accepted/draft {f(r['acc_per_draft'])}  -> tokens per target forward {f(r['per_fwd'])}")
    for p, (n, rate) in r["per_pos"].items():
        print(f"    pos{p}: {n:.0f}/{r['drafts']:.0f} = {f(rate)}")
    print(f"  prefix cache {r['ph']:.0f}/{r['pq']:.0f} = {f(r['hit'])}"
          f"   gen_tok {r['gen']:.0f}  prompt_tok {r['prompt']:.0f}")

if __name__ == "__main__":
    rows = [row(l) for l in sys.argv[1:]]
    for r in rows:
        show(r)
    if len(rows) > 1:
        print("\n| config | " + " | ".join(k for k in rows[0]["tps"]) +
              " | prose | code | overall | overall7 | acceptance | tok/forward |")
        for r in rows:
            cells = ["" if r["tps"][k] is None else f"{r['tps'][k]:.1f}" for k in rows[0]["tps"]]
            g = lambda x: "n/a" if x is None else f"{x:.2f}"
            print(f"| {r['label']} | " + " | ".join(cells) +
                  f" | {g(r['prose'])} | {g(r['code'])} | {g(r['overall'])} | {g(r['overall7'])} | {g(r['acceptance'])} | {g(r['per_fwd'])} |")
