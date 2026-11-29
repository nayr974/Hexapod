"""BRIEF 697 A: 664's own sort (bench/664/queries/bins.py, its rules copied
verbatim below: near-duplicate first, then system's words, about itself,
vague, stale, answerable) on the replay's names, before and after.

BEFORE is 664's published bin for each item (its sort, with its hand
readings). AFTER runs the same scan over the new names in the same order, over
all 549 items (so a near-duplicate of an item before the replay days is still
one), skipping an item the decider is no longer shown (one entry per record):
  - a name unchanged whose 664 bin was not near-duplicate keeps 664's bin,
    and so does a finding's fallback name ("X: what I found", 664's
    "finding of goal: X" reworded);
  - the one entry left of a record 664 saw offered twice takes the bin 664
    read the record's other item on;
  - every other name is put through 664's rule chain, then MY READING of it
    (`READ`, below, each with its reason) where the chain's regexes miss what
    the rules say (664 did the same with its `OV` list).
Usage: sort.py REPLAY.json > SORT.json
"""
import collections
import json
import re
import sys

MOM = r"\s\|\s|\|\s*(noticed|quiet_settled|any|attentive_episode)\b|^(noticed|any|quiet_settled)\s*\||\bquiet_settled\b"  # noqa: E501 - 664's rule, verbatim
SYS = r"\bthe (robot|user|human|subject)\b|\brobot's\b|speaker_\d|my_curiosity|activity-talking|\(r\d+\)|\bthat row\b|conversation store|recall tool|Relation R|\bloom\b|\banchors\b|retrieval|ASR\b|fact about Ryan|in my record|in the record"  # noqa: E501 - 664's rule, verbatim
SELF = r"^I (misinterpreted|am misattributing|constructed|have been treating|cannot identify)|\bmy (own )?(internal|dozing|doze|cycles|confusion|failure|brains|clock|score|next obs)|^The robot|^Why did I|speech recognition failed|the mind's drift|^The (persistent|rhythm|way he|doze|relentless|empty desk|shirtless|persistent cycle|ambiguity|correction|conversation|mention|unfinished|phrase)|Ryan's pride in the robot|^He is distracted and not ready"  # noqa: E501 - 664's rule, verbatim
BINS = ("answerable", "vague", "system words", "near-duplicate", "about itself", "stale")


def toks(s):
    return set(w for w in re.findall(r"[a-z]{4,}", s.lower().replace("finding of goal:", "")
                                     .replace("for the first time i've seen. what was that about?", "")
                                     .replace(": what i found", "")))  # noqa: E501 - 664's rule, verbatim


def vague(n, origin, faculty):
    n = n.strip()
    if origin in ("notice",):
        return True
    if origin == "expectation" or n == "(unresolved ref)":
        return True
    if re.search(r"[A-Za-z']$", n) and origin in ("topic", "curiosity") and len(n) < 70 \
            and "?" not in n and not n[0].isupper():
        return True
    if n in ("For T?",) or n.endswith(("tool's", "the large ones", "| next")):
        return True
    if origin == "topic" and faculty == "subconscious WONDER":
        return True
    if faculty == "page cards" and "?" not in n:
        return True
    if origin == "connect" and not re.search(r"\b(I|me|my)\b", n):
        return True
    if origin == "preoccupation" or faculty == "preoccupation":
        return True
    return False


def chain(n, origin, faculty):
    if re.search(MOM, n) or re.search(SYS, n, re.I):
        return "system words"
    if re.search(SELF, n):
        return "about itself"
    if vague(n, origin, faculty):
        return "vague"
    return "answerable"


#: MY READING, by 664's rules, of new names the chain's regexes cannot read:
#: (a substring of the new name, the bin, the rule that puts it there).
READ = json.load(open(__file__.rsplit("/", 1)[0] + "/read.json"))


def epoch(s):
    import datetime as dt
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() if s else None


def main():
    d = json.load(open(sys.argv[1]))
    items = d["items"]
    by_ref = {x["ref"]: x for x in items}
    seen = []
    for x in items:
        x["new_bin"] = None
        if x["new"] is None:
            continue
        n, t = x["new"], toks(x["new"])
        born, b = epoch(x["born"]), None
        for y, ty in ([] if n == "(unresolved ref)" else seen):
            end = epoch(y["end"])
            if end and born and end < born - 2 * 86400:
                continue
            if y["new"] == "(unresolved ref)":
                continue
            if n == y["new"] or (min(len(t), len(ty)) >= 4
                                 and len(t & ty) / min(len(t), len(ty)) >= 0.7):
                b = "near-duplicate"
                x["dup_of"] = y["ref"]
                break
        seen.append((x, t))
        if b:
            x["new_bin"], x["read"] = b, "664 rule 1"
        elif x["old_bin"] == "near-duplicate" and x.get("dup_of_664") in by_ref and \
                by_ref[x["dup_of_664"]]["new"] is None and \
                by_ref[x["dup_of_664"]]["record"] == x["record"]:
            #: the record's other item is no longer shown: this one is the
            #: record's one entry, and takes the bin 664 read that item on.
            x["new_bin"] = by_ref[x["dup_of_664"]]["old_bin"]
            x["read"] = "664's bin of the record's other item (now not shown)"
            if n != x["old"]:
                hit = next((r for r in READ if r["has"] in n), None)
                if hit:
                    x["new_bin"], x["read"] = hit["bin"], "read: " + hit["why"]
        elif n.endswith(": what I found") and x["old"].startswith("finding of goal: ") \
                and x["old_bin"] != "near-duplicate":
            #: the boundary's fallback rewords 664's own "finding of goal: X"
            #: (the same words), so it keeps the bin 664 read X on.
            x["new_bin"], x["read"] = x["old_bin"], "664's bin (fallback, same words)"
        elif n == x["old"] and x["old_bin"] != "near-duplicate":
            x["new_bin"], x["read"] = x["old_bin"], "664's bin (name unchanged)"
        else:
            hit = next((r for r in READ if r["has"] in n), None)
            if hit:
                x["new_bin"], x["read"] = hit["bin"], "read: " + hit["why"]
            else:
                x["new_bin"], x["read"] = chain(n, x["origin"], x["faculty"]), "664 chain"
    days = set(d["days"])
    sel = [x for x in items if x["day"] in days]
    before = collections.Counter(x["old_bin"] for x in sel)
    after = collections.Counter(x["new_bin"] for x in sel if x["new_bin"])
    json.dump({"days": d["days"], "n_before": len(sel),
               "n_after": sum(1 for x in sel if x["new_bin"]),
               "before": {b: before.get(b, 0) for b in BINS},
               "after": {b: after.get(b, 0) for b in BINS},
               "items": sel}, sys.stdout, indent=1)


if __name__ == "__main__":
    main()
