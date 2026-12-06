"""Brief 839: every table from the raw files (no number typed by hand).

  BENCH839_SCRATCH=<dir> python3 -I bench/839/report839.py   -> markdown on stdout,
      bench/839/raw/analysis.json, pairs.jsonl + pairs_key.json, disagreements-f8-n4.md

(1) 783's frozen set: per family and build, medians of TTFT / total / decode
    tok/s / completion tokens, parse errors; agreement on 783's key fields and
    exact answers for F8-N4, F8-live, N4-live (MTP 0, as 783), and the
    same-build MTP 0 / MTP 1 pairs as the sampling-noise line. Blind pairs:
    for every request, the three pairings with the sides shuffled by a seeded
    RNG (Random(839)); no build name in pairs.jsonl, the key in pairs_key.json.
(2) 787's A4 arms: right/n on the seven columns (n under 5 says so), totals,
    and the interruptible confusion table (his label x the arm's answer), on his
    labels as read now (store_rows.json); 787's own A0/A4off/A4low rows rescored
    on the same labels for reference.
(3) 802's G1: per prompt, gestures right of 16, lookalikes called a gesture of 6.
(4) decode, voice, memory and load lines.
"""
from __future__ import annotations

import json
import pathlib
import random
import statistics as st
import sys
from collections import Counter

D = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(D))
import common839 as C  # noqa: E402

RAW = C.RAW
MIN_N = 5
BUILDS = ("live", "f8-mtp0", "f8-mtp1", "n4-mtp0", "n4-mtp1")
KEY = {"afterthought": lambda a: (a.get("kind"), a.get("agenda_item")),
       "late_context": lambda a: (bool(a.get("web_query")), bool(a.get("memory_query"))),
       "late_context_partial": lambda a: (bool(a.get("web_query")), bool(a.get("memory_query")),
                                          bool(a.get("react"))),
       "thread_note": lambda a: (a.get("to_me"), a.get("role"), a.get("move"))}


def ld(arm, label):
    p = RAW / f"{arm}-{label}.json"
    return json.loads(p.read_text())["result"] if p.exists() else None


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(st.median(xs), 1) if xs else None


def cell(r, n):
    return f"too few to score (n={n})" if n < MIN_N else f"{r}/{n} ({100 * r / n:.0f}%)"


def part1(out):
    fr = {b: ld("frozen", b) for b in BUILDS}
    fr = {b: v for b, v in fr.items() if v}
    print("## (1) frozen set: TTFT ms / total ms / decode tok/s / completion tokens (medians of 12)\n")
    print("| family | " + " | ".join(fr) + " |")
    print("|---|" + "---|" * len(fr))
    out["cost"] = {}
    for f in KEY:
        cells = []
        for b, rows in fr.items():
            rs = [r for r in rows if r["family"] == f]
            c = {"n": len(rs), "ttft_ms": med([r["ttft_s"] * 1000 for r in rs if r["ttft_s"]]),
                 "total_ms": med([r["total_s"] * 1000 for r in rs]),
                 "decode_tok_s": med([r["decode_tok_s"] for r in rs]),
                 "completion_tokens": med([r["completion_tokens"] for r in rs]),
                 "parse_errors": sum(r["answer"] is None for r in rs)}
            out["cost"].setdefault(b, {})[f] = c
            cells.append(f"{c['ttft_ms']} / {c['total_ms']} / {c['decode_tok_s']} / {c['completion_tokens']}"
                         + (f" ({c['parse_errors']} parse err)" if c["parse_errors"] else ""))
        print(f"| {f} | " + " | ".join(cells) + " |")
    pairs = [("f8-mtp0", "n4-mtp0"), ("f8-mtp0", "live"), ("n4-mtp0", "live"),
             ("f8-mtp0", "f8-mtp1"), ("n4-mtp0", "n4-mtp1")]
    pairs = [p for p in pairs if p[0] in fr and p[1] in fr]
    print("\n### agreement: key fields / exact answer (n=12 per family)\n")
    print("| family | " + " | ".join(f"{a} vs {b}" for a, b in pairs) + " |")
    print("|---|" + "---|" * len(pairs))
    out["agree"] = {}
    for f, k in KEY.items():
        cells = []
        for a, b in pairs:
            A = {r["id"]: r for r in fr[a] if r["family"] == f}
            B = {r["id"]: r for r in fr[b] if r["family"] == f}
            ids = sorted(A)
            kk = sum(1 for i in ids if A[i]["answer"] and B[i]["answer"] and k(A[i]["answer"]) == k(B[i]["answer"]))
            ex = sum(1 for i in ids if A[i]["answer"] == B[i]["answer"])
            out["agree"].setdefault(f"{a}_vs_{b}", {})[f] = {"n": len(ids), "key": kk, "exact": ex}
            cells.append(f"{kk}/{len(ids)} / {ex}/{len(ids)}")
        print(f"| {f} | " + " | ".join(cells) + " |")
    # blind pairs (MTP 0, as 783's pairs), seeded shuffle, key held apart
    blind = [p for p in (("f8-mtp0", "n4-mtp0"), ("f8-mtp0", "live"), ("n4-mtp0", "live"))
             if p[0] in fr and p[1] in fr]
    rng = random.Random(839)
    plist, key, md = [], {"seed": 839, "pairs": {}}, ["# 839: F8 against N4 (MTP 0), the requests whose key fields differ", ""]
    by = {b: {r["id"]: r for r in fr[b]} for b in fr}
    n = 0
    for rid in sorted(by[blind[0][0]]) if blind else []:
        for a, b in blind:
            sides = [a, b]
            rng.shuffle(sides)
            n += 1
            pid = f"p{n:03d}"
            plist.append({"pair": pid, "request": rid, "family": by[a][rid]["family"],
                          "A": by[sides[0]][rid]["answer"], "B": by[sides[1]][rid]["answer"]})
            key["pairs"][pid] = {"A": sides[0], "B": sides[1]}
        a, b = "f8-mtp0", "n4-mtp0"
        if a in by and b in by:
            fa, fb = by[a][rid]["answer"], by[b][rid]["answer"]
            k = KEY[by[a][rid]["family"]]
            if (k(fa) if fa else None) != (k(fb) if fb else None):
                md += [f"## {rid}", f"- F8: `{json.dumps(fa, ensure_ascii=False)}`",
                       f"- N4: `{json.dumps(fb, ensure_ascii=False)}`", ""]
    if plist:
        with open(RAW / "pairs.jsonl", "w") as fh:
            for p in plist:
                fh.write(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n")
        (RAW / "pairs_key.json").write_text(json.dumps(key, indent=1, sort_keys=True) + "\n")
        (RAW / "disagreements-f8-n4.md").write_text("\n".join(md) + "\n")
        print(f"\nblind pairs: {len(plist)} in pairs.jsonl (key in pairs_key.json)")


def part2(out):
    rows_json = C.SCR / "data/store_rows.json"
    if not rows_json.exists():
        print("\n(2) skipped: no store_rows.json")
        return
    d = json.loads(rows_json.read_text())
    ids, labels = d["sample"]["clip_ids"], d["labels"]
    arms = {}
    for a in ("F8off", "N4off", "F8low", "N4low"):
        p = RAW / f"{a}.jsonl"
        if p.exists():
            arms[a] = {r["clip"]: r for r in map(json.loads, p.read_text().splitlines())}
    for a in ("A0", "A4off", "A4low"):
        p = C.REPO / f"bench/787/raw/{a}.jsonl"
        if p.exists():
            arms[f"787 {a}"] = {r["clip"]: r for r in map(json.loads, p.read_text().splitlines())}
    cols = [("people", "0"), ("people", "1"), ("doing", "desk"), ("doing", None),
            ("interruptible", "free"), ("interruptible", "partly"), ("interruptible", "occupied")]
    hdr = []
    for q, v in cols:
        n = sum(1 for c in ids if (labels[c]["doing"] not in ("other",) if v is None else labels[c][q] == v))
        hdr.append(f"{q}={v or 'all non-other'} ({n})")
    print("\n## (2) 787's A4 arms on his labels: right/n\n")
    print("| arm | rows | errors | " + " | ".join(hdr) + " | people total | interruptible total |")
    print("|---|---|---|" + "---|" * (len(cols) + 2))
    out["vision"] = {}
    for a, rows in arms.items():
        cells = []
        for q, v in cols:
            if v is None:
                cs = [c for c in ids if labels[c]["doing"] != "other" and c in rows]
                r = sum(rows[c].get("doing") == labels[c]["doing"] for c in cs)
            else:
                cs = [c for c in ids if labels[c][q] == v and c in rows]
                r = sum(rows[c].get(q) == v for c in cs)
            cells.append(cell(r, len(cs)))
            out["vision"].setdefault(a, {})[f"{q}={v}"] = [r, len(cs)]
        tot = {q: (sum(rows[c].get(q) == labels[c][q] for c in ids if c in rows), sum(c in rows for c in ids))
               for q in ("people", "interruptible")}
        errs = sum(1 for r in rows.values() if r.get("error"))
        print(f"| {a} | {len(rows)} | {errs} | " + " | ".join(cells) +
              f" | {tot['people'][0]}/{tot['people'][1]} | {tot['interruptible'][0]}/{tot['interruptible'][1]} |")
    print("\n### interruptible confusion (rows: his label; columns: the arm's answer)\n")
    for a, rows in arms.items():
        print(f"**{a}**\n\n| his label | free | partly | occupied | none |\n|---|---|---|---|---|")
        for lab in ("free", "partly", "occupied"):
            cnt = Counter(str(rows[c].get("interruptible")) for c in ids if labels[c]["interruptible"] == lab and c in rows)
            print(f"| {lab} ({sum(cnt.values())}) | {cnt.get('free', 0)} | {cnt.get('partly', 0)} | "
                  f"{cnt.get('occupied', 0)} | {cnt.get('None', 0)} |")
            out["vision"].setdefault(a, {}).setdefault("confusion", {})[lab] = dict(cnt)
        print()
    for x, y in (("F8off", "N4off"), ("F8low", "N4low")):
        if x in arms and y in arms:
            same = {q: sum(arms[x][c].get(q) == arms[y][c].get(q) for c in ids if c in arms[x] and c in arms[y])
                    for q in ("people", "doing", "interruptible")}
            print(f"- {x} and {y} give the same answer: " + ", ".join(f"{q} {v}/{len(ids)}" for q, v in same.items()))
    other = [c for c in ids if labels[c]["doing"] == "other"]
    for a, rows in arms.items():
        w = [r["wall_s"] for r in rows.values() if r.get("wall_s") and not r.get("error")]
        to = [r["tokens"]["out"] for r in rows.values() if r.get("tokens") and r["tokens"].get("out")]
        dist = Counter(str(rows[c].get("doing")) for c in other if c in rows)
        print(f"- {a}: wall median {med(w)} s (n={len(w)}), out tokens median {med(to)}; on his `other` "
              f"({len(other)}): " + ", ".join(f"{k} {v}" for k, v in dist.most_common()))


def part3(out):
    gs = {}
    for a in ("G1-f8", "G1-n4"):
        p = RAW / f"{a}.jsonl"
        if p.exists():
            gs[a] = [json.loads(x) for x in p.read_text().splitlines()]
    p = C.REPO / "bench/802/raw/G1.jsonl"
    if p.exists():
        gs["802 G1"] = [json.loads(x) for x in p.read_text().splitlines()]
    if not gs:
        return
    print("\n## (3) 802's G1 on the 22 holds (NEAR, one hold each: every per-gesture cell is ONE sample)\n")
    names = list(gs)
    ans = {a: {r["row"]: r.get("answer") for r in gs[a]} for a in names}
    base = gs[names[0]]
    print("| prompt | truth | " + " | ".join(names) + " |\n|---|---|" + "---|" * len(names))
    for r in base:
        print(f"| {r['prompt']} | {r['truth']} | " + " | ".join(str(ans[a].get(r["row"])) for a in names) + " |")
    out["g1"] = {}
    for a in names:
        g = [r for r in gs[a] if r["truth"] != "none"]
        lk = [r for r in gs[a] if r["truth"] == "none"]
        right = sum(r.get("answer") == r["truth"] for r in g)
        fa = sum(r.get("answer") not in ("none", None) and not str(r.get("answer")).startswith("unparsed") for r in lk)
        w = sorted(r["wall_s"] for r in gs[a] if r.get("wall_s") and not r.get("error"))
        out["g1"][a] = {"right": right, "n": len(g), "false_alarms": fa, "n_lookalike": len(lk)}
        print(f"- {a}: gestures right {right}/{len(g)}; lookalikes called a gesture {fa}/{len(lk)}; "
              f"wall median {med(w)} s, max {w[-1] if w else None}")


def part4(out):
    print("\n## (4) decode (256 tokens, ignore_eos, 5 runs) and voice first byte (medians of 6, ms)\n")
    print("| build | decode tok/s | TTFT ms | voice alone | voice with a Tier B call |\n|---|---|---|---|---|")
    out["decode"] = {}
    for b in BUILDS:
        dec, vo = ld("decode", b), ld("voice", b)
        if not dec and not vo:
            continue
        dm = med([r["decode_tok_s"] for r in dec]) if dec else None
        tm = med([r["ttft_s"] * 1000 for r in dec]) if dec else None
        v = vo["median_first_byte_ms"] if vo else {}
        out["decode"][b] = {"decode_tok_s": dm, "ttft_ms": tm, "voice": v}
        print(f"| {b} | {dm} | {tm} | {v.get('alone', '-')} | {v.get('with_tier_b', '-')} |")
    p = RAW / "mem.jsonl"
    if p.exists():
        print("\nmemory (bench/839/raw/mem.jsonl):")
        for r in map(json.loads, p.read_text().splitlines()):
            print(f"- {r['label']} {r['at']}: MemAvailable {r['mem_available_kib'] / 1048576:.1f} GiB; "
                  f"cgroup {r['docker_stats']}; GPU apps {r['gpu_apps']}; units {r['units']}")


def main():
    out = {}
    part1(out)
    part2(out)
    part3(out)
    part4(out)
    (RAW / "analysis.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
