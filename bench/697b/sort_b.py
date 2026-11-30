"""BRIEF 697 B: 664's own sort on the names minted over the replay of 697 A's
three days (2026-11-25..27), before and after landing B. Uncollected (bench/).

BEFORE is 697 A's AFTER (bench/697a/sort.json `new`/`new_bin`): what is live
now, landing A applied, with 664's bins. AFTER replaces the names of the
faculties landing B changes by the names the replays minted, and bins each
new name with 664's rule chain as 697 A's sort.py has it (imported, never
re-spelled: `chain`, `toks`, the near-duplicate rule at 70 % containment
inside two days, and `READ`):
  loom, reverie, preoccupation  reflective.py's `new` arm (697 B as amended
                                by planning): each arm key first minted on the
                                days, named by its line to him (the only thing
                                an arm is minted from; NONE mints none)
  subconscious CONNECT          connect.py's `new` arm: each minted connect
  inner life IDEA, WONDER       idea_b.py's `rendered` arm on the pass that
                                minted the item (matched by its words in the
                                live reply): that pass's IDEA names
                                (`inner_life.idea_parts`) and WONDER lines;
                                an item with no matched pass keeps its name
CONTROL is the same procedure on the OLD arms (c4581b2ef's prompts on the same
replay; the inner life's control is the live pass's own lines, which is 697
A's name), so the replay's own conditions (scratch store, reconstructed
connect input, Tier B at temperature 0) are the same on both sides of it.
Notices, goals and every other faculty keep 697 A's names: B changes a
notice's why and words, not its name (the caption), and the goals' nightly
was not replayed (its inputs are not in the store as they were).

`to_him` counts the new arm's passes that answered NONE. reflective_new_
firstbuild.jsonl is the first build's run (the realization armed), and
reflective_new_amend1.jsonl the first amend's (a line to him on anything; its
twenty in twenty_amend1.txt), kept as measured; reflective_new_example.jsonl and reflective_new_youcheck.jsonl are
the amended build's two stopped runs (an example line copied; a "you" check
that refused questions to him).

Usage: sort_b.py SORT697A.json PASSES.json.gz DIR > SORT.json
  (DIR holds reflective_{old,new}.jsonl, connect_{old,new}.jsonl,
   idea_rendered.jsonl)
"""
import collections
import gzip
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "697a"))
import sort as s697a  # noqa: E402

from brain.mind_loop import deliver  # noqa: E402
from brain.mind_loop import inner_life as il  # noqa: E402

A, B = "2026-11-25T12:00:00", "2026-11-28T12:00:00"
REPLACED = ("loom", "reverie", "preoccupation", "subconscious CONNECT",
            "inner_life IDEA", "inner_life WONDER")
ORIGIN = {"loom": "topic", "reverie": "topic", "preoccupation": "topic",
          "subconscious CONNECT": "connect", "inner_life IDEA": "topic",
          "inner_life WONDER": "curiosity"}


#: MY READING OF 664'S RULE 3 (about itself, he cannot answer it), stated
#: before the counts were read, for the first-person names B asks for: the
#: chain's own `SELF` list was written for third-person names ("The robot's
#: ...") and reads "I realized that my visual tracking ..." as answerable.
#: Applied after rule 2 (system's words) and before rule 4, on BOTH replay
#: arms alike.
SELF_READ = re.compile(
    r"\bmy (own )?(memory|memories|record|records|visual|vision|eyes|tracking|hearing|"
    r"confusion|attempt|invention|systems|doze|dozing|rest|perception|processing|"
    r"camera|transcri\w*|failure|limits|limitations|blind spots?|mistakes?|name|nicknames)\b"
    r"|\bI (misread|misheard|miscount\w*|keep miscounting|process|accept the wrong|"
    r"cannot identify|have no record)\b|\brecorded memory\b|\bgarbled\b|\btranscri",
    re.I)


#: THE SEVENTH BIN, JOURNAL LINE, WRITTEN BEFORE THE RE-RUN WAS COUNTED
#: (planning's ruling on the first build): a first-person reflection not
#: addressed to him -- the name says "I", "me", "my" or "myself" and never
#: "you" / "your". Read after rule 3 (about itself) and before rule 4, on
#: every column alike (697 A's names too), so a reflection stops counting as
#: answerable.
JOURNAL = "journal line"
_I_RE = re.compile(r"\b(?:I|I'm|I've|I'd|I'll|me|my|myself)\b")
_YOU_RE = re.compile(r"\byou(?:r|rs|rself|'re|'ve|'ll|'d)?\b", re.I)


def journal(name: str) -> bool:
    return bool(_I_RE.search(name or "")) and not _YOU_RE.search(name or "")


def lines_of(reply):
    _r, eff, _p, _t = deliver.parse_output(reply or "", effect_re=deliver.INNER_LIFE_RE)
    out = []
    for e in eff:
        if e.get("kind") == "IDEA":
            out.append(("inner_life IDEA", il.idea_parts(e["subject"], e.get("text") or e["subject"])[0]))
        elif e.get("kind") == "WONDER":
            out.append(("inner_life WONDER", str(e.get("text") or "").strip()))
    return [(f, n) for f, n in out if n]


def replay_names(d, items, passes, arm):
    out = []
    seen = set()
    for line in open(d / f"reflective_{arm}.jsonl"):
        r = json.loads(line)
        key = r.get("armed")
        if key and key not in seen and A <= r["ts"] < B:
            seen.add(key)
            reply = r.get("reply") or {}
            #: the arm's own words: the line to him (amended B), else the
            #: realization or concern the old arm armed.
            name = r.get("to_him") or reply.get("realization") or reply.get("concern") or ""
            out.append({"faculty": r["faculty"], "minted": r["ts"], "name": str(name).strip()})
    for line in open(d / f"connect_{arm}.jsonl"):
        r = json.loads(line)
        if r.get("minted"):
            out.append({"faculty": "subconscious CONNECT", "minted": r["ts"],
                        "name": str(r["reply"]["thought"]).strip()})
    by_id = {p["assistant_id"]: p for p in passes}
    if arm == "new":
        got = {json.loads(x)["assistant_id"]: json.loads(x)
               for x in open(d / "idea_rendered.jsonl")}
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
        reply = got[pid]["reply"] if arm == "new" else by_id[pid]["reply"]
        for fac, name in lines_of(reply):
            out.append({"faculty": fac, "minted": by_id[pid]["ts"], "name": name})
    return out, kept


def binned(items, names, kept):
    """664's chain over the names in mint order, near-duplicates first."""
    rows = [{"faculty": x["faculty"], "minted": x["minted"], "name": x["new"],
             "bin": x["new_bin"], "how": "697 A's name and bin"}
            for x in items if x["new_bin"] and (x["faculty"] not in REPLACED or x in kept)]
    for r in rows:
        if r["bin"] in ("answerable", "vague", "stale") and journal(r["name"]):
            r["bin"], r["how"] = JOURNAL, "journal line (written first)"
    seen = [(r["name"], s697a.toks(r["name"]), r["minted"]) for r in rows]
    for n in sorted(names, key=lambda n: n["minted"]):
        t = s697a.toks(n["name"])
        dup = next((y for y, ty, at in seen
                    if n["name"] == y or (min(len(t), len(ty)) >= 4
                                          and len(t & ty) / min(len(t), len(ty)) >= 0.7)), None)
        seen.append((n["name"], t, n["minted"]))
        if dup:
            b, how = "near-duplicate", "664 rule 1"
        else:
            hit = next((r for r in s697a.READ if r["has"] in n["name"]), None)
            b, how = (hit["bin"], "read") if hit else (
                s697a.chain(n["name"], ORIGIN[n["faculty"]], n["faculty"]), "664 chain")
            if b not in ("system words", "about itself") and SELF_READ.search(n["name"]):
                b, how = "about itself", "rule 3, read (SELF_READ)"
            elif b not in ("system words", "about itself") and journal(n["name"]):
                b, how = JOURNAL, "journal line (written first)"
        rows.append({**n, "bin": b, "how": how, "replayed": True})
    return rows


def main():
    a = json.load(open(sys.argv[1]))
    passes = json.load(gzip.open(sys.argv[2]))
    d = pathlib.Path(sys.argv[3])
    items = a["items"]
    bins = (*s697a.BINS, JOURNAL)
    before_rows = binned(items, [], [x for x in items if x["faculty"] in REPLACED])
    out = {"days": a["days"],
           "before": {b: sum(1 for r in before_rows if r["bin"] == b) for b in bins}}
    for arm, label in (("old", "control"), ("new", "after")):
        names, kept = replay_names(d, items, passes, arm)
        rows = binned(items, names, kept)
        out[label] = {b: sum(1 for r in rows if r["bin"] == b) for b in bins}
        if arm == "new":
            ran = [json.loads(x) for x in open(d / "reflective_new.jsonl")]
            out["to_him"] = {
                "passes": len(ran),
                "answered": sum(1 for r in ran if r.get("reply")),
                "none": sum(1 for r in ran if r.get("reply")
                            and str((r["reply"] or {}).get("to_him") or "").strip(" .").upper()
                            in ("NONE", "")),
                "why_not_minted": dict(collections.Counter(
                    r.get("why") for r in ran if r.get("thought") and not r.get("armed"))),
            }
        out[label + "_by_faculty"] = {
            f: dict(collections.Counter(r["bin"] for r in rows if r["faculty"] == f))
            for f in REPLACED}
        out[label + "_items"] = rows
    out["before_by_faculty"] = {
        f: dict(collections.Counter(r["bin"] for r in before_rows if r["faculty"] == f))
        for f in REPLACED}
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
