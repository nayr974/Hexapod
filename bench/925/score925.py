"""BRIEF 925: both arms against his labels, per field, plus the verbatim
disagreements, the empty room and the dark frames. Stdlib only.

  python3 -I bench/925/score925.py LABELS.json live.jsonl mirage.jsonl items925.json

LABELS.json is read_labels925.py's output (the parent's read on gx10-1).
Scoring as 787 (`tools/bakeoff.score`): an answer is right only if it equals his
label; a missing answer (Mirage's abstain) is wrong; `doing` is scored on the
items he did NOT label `other` (no arm can answer `other`), and what each arm
said on his `other` items is shown as a distribution.
SECONDARY rows (not the score, named as such): Mirage's best non-abstain choice
for `doing`, and a people count from describe()'s objects, counting the
generic person nouns PERSON (fixed before the read, not from his sample).
"""
import collections
import json
import re
import sys

PERSON = {"person", "man", "woman", "boy", "girl", "child", "people", "human", "adult"}
FIELDS = ("people", "doing", "interruptible")


def load(p):
    return {r["clip"]: r for r in map(json.loads, open(p)) if r.get("kind") != "dark"}


def desc_people(r):
    m = re.search(r"objects: ([^;]*)", r.get("description") or "")
    names = [n.strip().lower() for n in (m.group(1).split(",") if m else [])]
    n = sum(1 for x in names if x in PERSON)
    return "2+" if n >= 2 else str(n)


def cell(rows, labels, field, pick):
    right = n = 0
    for c, lab in labels.items():
        if field == "doing" and lab["doing"] == "other":
            continue
        n += 1
        right += int(pick(rows[c]) == lab[field])
    return right, n


def fmt(rn):
    return f"{rn[0]}/{rn[1]} ({100 * rn[0] / rn[1]:.0f}%)" if rn[1] else "0/0"


def main(lp, livep, mirp, itemsp):
    L = json.load(open(lp))
    items = {i["clip"]: i for i in json.load(open(itemsp))}
    labels = {c["clip"]: c for c in L["clips"] if c.get("skip") is False}
    live, mir = load(livep), load(mirp)
    bad_mid = [c["clip"] for c in L["clips"] if items.get(c["clip"], {}).get("mid") != c["mid"]]
    print(f"sample frozen_at {L.get('frozen_at')} version {L.get('version')}: "
          f"{len(L['clips'])} items, labelled {len(labels)}, frame mismatches {len(bad_mid)} {bad_mid[:3]}")
    print(f"label counts: " + "; ".join(
        f"{f} {dict(collections.Counter(l[f] for l in labels.values()))}" for f in FIELDS))
    arms = [("live (Tier B gist)", live, {f: (lambda r, f=f: r.get(f)) for f in FIELDS}),
            ("mirage (form)", mir, {f: (lambda r, f=f: r.get(f)) for f in FIELDS}),
            ("mirage SECONDARY (best non-abstain / describe count)", mir,
             {"people": desc_people, "doing": lambda r: (r.get("doing_best") or [None])[0],
              "interruptible": lambda r: r.get("interruptible")})]
    print("\n| arm | " + " | ".join(FIELDS) + " | by label value |")
    print("|---|---|---|---|---|")
    out = {}
    for name, rows, pick in arms:
        cells = {f: cell(rows, labels, f, pick[f]) for f in FIELDS}
        per = []
        for f in FIELDS:
            for v in sorted({l[f] for l in labels.values()} - {"other"}):
                sub = {c: l for c, l in labels.items() if l[f] == v}
                rn = cell(rows, sub, f, pick[f])
                if rn[1] >= 5:
                    per.append(f"{f}={v} {rn[0]}/{rn[1]}")
        out[name] = {f: cells[f] for f in FIELDS}
        print(f"| {name} | " + " | ".join(fmt(cells[f]) for f in FIELDS) + " | " + "; ".join(per) + " |")
    print("\nOn his `other` items (doing):")
    for name, rows, pick in arms:
        print(f"- {name}: {dict(collections.Counter(str(pick['doing'](rows[c])) for c, l in labels.items() if l['doing'] == 'other'))}")
    print("\nAnswer distributions over all 120:")
    for name, rows, pick in arms[:2]:
        print(f"- {name}: " + "; ".join(f"{f} {dict(collections.Counter(str(r.get(f)) for r in rows.values()))}" for f in FIELDS))
    # disagreements: ten each way, verbatim, in sample order
    order = [c["clip"] for c in L["clips"] if c["clip"] in labels]
    for a_name, a, b_name, b in (("live", live, "mirage", mir), ("mirage", mir, "live", live)):
        print(f"\n### {a_name} right, {b_name} wrong (first ten, sample order)")
        k = 0
        for c in order:
            lab = labels[c]
            wrong = [f for f in FIELDS if not (f == "doing" and lab["doing"] == "other")
                     and a[c].get(f) == lab[f] and b[c].get(f) != lab[f]]
            if not wrong:
                continue
            k += 1
            if k > 10:
                continue
            print(f"{k}. {c} [{', '.join(wrong)}] his: {lab['people']}/{lab['doing']}/{lab['interruptible']}; "
                  f"live: {live[c].get('people')}/{live[c].get('doing')}/{live[c].get('interruptible')} "
                  f"\"{live[c].get('description')}\"; mirage: {mir[c].get('people')}/{mir[c].get('doing')}/"
                  f"{mir[c].get('interruptible')} \"{(mir[c].get('description') or '')[:160]}\"")
        print(f"(total items with at least one such field: {k})")
    empty = [c for c, l in labels.items() if l["people"] == "0"]
    print(f"\nEmpty room (his people=0, n={len(empty)}): live says 0 on "
          f"{sum(live[c].get('people') == '0' for c in empty)}, mirage form 0 on "
          f"{sum(mir[c].get('people') == '0' for c in empty)}, mirage describe-count 0 on "
          f"{sum(desc_people(mir[c]) == '0' for c in empty)}")
    json.dump(out, open(sys.argv[5], "w"), indent=1) if len(sys.argv) > 5 else None


if __name__ == "__main__":
    main(*sys.argv[1:5])
