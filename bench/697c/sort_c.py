"""BRIEF 697c: 697 B's sort (bench/697b/sort_b.py: 664's rule chain as 697 A's
sort.py has it, the seventh bin JOURNAL LINE, the near-duplicate rule at 70 %
containment, `SELF_READ`; all imported, never re-spelled) on the same replay
(2026-11-25..27), with this tree's names in place of 697 B's for the
faculties 697c changes:
  loom, reverie, preoccupation  reflective_697c.jsonl: each arm key first
                                minted on the days, named by its line to him
                                (a repeat mints nothing: it is not a name)
  subconscious CONNECT          connect_names.jsonl: each minted connect of
                                697 B's `new` replay, named by the want met
  inner life IDEA, WONDER       wonder_697c.jsonl on the 24 passes 697 B's
                                sort replaced: IDEA names as before; a WONDER
                                is named by its line to him, or is no name
                                (NONE, none or refused: a thought)
Every other faculty keeps 697 A's name, as in 697 B's sort. BEFORE is 697 B's
AFTER (bench/697b/sort_b.json), so the two columns are the same procedure.
TWENTY is 697 B's rule (twenty.txt): the replayed names in mint order, the
i*n//20-th for i in 0..19.

Usage: sort_c.py SORT697A.json PASSES.json.gz > sort_c.json
"""
import collections
import gzip
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "697b"))
sys.path.insert(0, str(HERE.parent / "697a"))
import sort_b as sb  # noqa: E402

from brain.mind_loop import deliver  # noqa: E402
from brain.mind_loop import inner_life as il  # noqa: E402
from mind import residents  # noqa: E402


def lines_of(reply):
    _r, eff, _p, _t = deliver.parse_output(reply or "", effect_re=deliver.INNER_LIFE_RE)
    out = []
    for e in eff:
        if e.get("kind") == "IDEA":
            out.append(("inner_life IDEA", il.idea_parts(e["subject"], e.get("text") or e["subject"])[0]))
        elif e.get("kind") == "WONDER":
            out.append(("inner_life WONDER", residents.to_him_line(e.get("to_him"))[0]))
    return [(f, n) for f, n in out if n]


def names_c(items, passes):
    out, seen = [], set()
    for line in open(HERE / "reflective_697c.jsonl"):
        r = json.loads(line)
        key = r.get("armed")
        if key and key not in seen and sb.A <= r["ts"] < sb.B:
            seen.add(key)
            out.append({"faculty": r["faculty"], "minted": r["ts"], "name": str(r["to_him"]).strip()})
    for line in open(HERE / "connect_names.jsonl"):
        r = json.loads(line)
        out.append({"faculty": "subconscious CONNECT", "minted": r["ts"], "name": r["name"]})
    by_id = {p["assistant_id"]: p for p in passes}
    got = {json.loads(x)["assistant_id"]: json.loads(x) for x in open(HERE / "wonder_697c.jsonl")}
    matched, kept = set(), []
    for x in items:
        if x["faculty"] not in ("inner_life IDEA", "inner_life WONDER"):
            continue
        key = (x["old"] or "").split("|")[0].strip()[:40]
        hit = next((p["assistant_id"] for p in passes if key and key in (p["reply"] or "")), None)
        if hit is None:
            kept.append(x)
        else:
            matched.add(hit)
    for pid in sorted(matched):
        for fac, name in lines_of(got[pid]["reply"]):
            out.append({"faculty": fac, "minted": by_id[pid]["ts"], "name": name})
    return out, kept


def main():
    a = json.load(open(sys.argv[1]))
    passes = json.load(gzip.open(sys.argv[2]))
    b = json.load(open(HERE.parent / "697b" / "sort_b.json"))
    bins = (*sb.s697a.BINS, sb.JOURNAL)
    names, kept = names_c(a["items"], passes)
    rows = sb.binned(a["items"], names, kept)
    after = {k: sum(1 for r in rows if r["bin"] == k) for k in bins}
    n_b, n_c = sum(b["after"].values()), sum(after.values())
    replayed = sorted((r for r in rows if r.get("replayed")), key=lambda r: r["minted"])
    ran = [json.loads(x) for x in open(HERE / "reflective_697c.jsonl")]
    out = {
        "days": a["days"],
        "697b_after": b["after"], "697c_after": after,
        "near_duplicate_share": {
            "697b": round(b["after"]["near-duplicate"] / n_b, 4),
            "697c": round(after["near-duplicate"] / n_c, 4),
            "697b_of_replayed": round(sum(1 for r in b["after_items"] if r.get("replayed")
                                          and r["bin"] == "near-duplicate")
                                      / sum(1 for r in b["after_items"] if r.get("replayed")), 4),
            "697c_of_replayed": round(sum(1 for r in replayed if r["bin"] == "near-duplicate")
                                      / len(replayed), 4)},
        "answerable_share": {"697b": round(b["after"]["answerable"] / n_b, 4),
                             "697c": round(after["answerable"] / n_c, 4)},
        "items": {"697b": n_b, "697c": n_c,
                  "replayed_697b": sum(1 for r in b["after_items"] if r.get("replayed")),
                  "replayed_697c": len(replayed)},
        "reflective": {
            "passes": len(ran), "answered": sum(1 for r in ran if r.get("reply")),
            "errors": sum(1 for r in ran if r.get("error")),
            "minted": sum(1 for r in ran if r.get("minted")),
            "why_not_minted": dict(collections.Counter(
                r.get("why") for r in ran if r.get("thought") and not r.get("armed"))),
            "repeats": [{"faculty": r["faculty"], "ts": r["ts"], "line": r["to_him"],
                         "joined": r["joined"], "cosine": r["cosine"]}
                        for r in ran if r.get("repeat_of")],
            "passes_shown_a_reply": sum(1 for r in ran if r.get("replies_shown"))},
        "697c_by_faculty": {f: dict(collections.Counter(r["bin"] for r in rows
                                                        if r["faculty"] == f))
                            for f in sb.REPLACED},
        "twenty": [{k: r[k] for k in ("faculty", "minted", "bin", "name")}
                   for r in (replayed[i * len(replayed) // 20] for i in range(20))],
        "697c_items": rows,
    }
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
