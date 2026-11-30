"""BRIEF 697c (2): the inner life's names on THIS tree's frame (a WONDER
carries its line to him after the bar, or NONE). 697 B's `rendered` arm
(bench/697b/idea_b.py: the same pull `passes.json.gz`, bench/697a/
pull_passes.py; the history through `history.idea_examples`; 697 B's
`call.tier_a`, imported), on the passes 697 B's sort replaced (the 24 that
minted one of the replay days' IDEA or WONDER names, matched by its words in
the live reply, as sort_b.py matches them). Uncollected (bench/); Tier A at
priority 2, user `bench-697c-wonder`, one call at a time; nothing is written
on gx10-1 and nothing is applied.

Usage: wonder.py PASSES.json.gz SORT697A.json OUT.jsonl
"""
import argparse
import gzip
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "697b"))
from call import tier_a  # noqa: E402

from brain.context import history  # noqa: E402
from brain.mind_loop import inner_life as il  # noqa: E402


def matched(passes, items):
    out = set()
    for x in items:
        if x["faculty"] not in ("inner_life IDEA", "inner_life WONDER"):
            continue
        key = (x["old"] or "").split("|")[0].strip()[:40]
        hit = next((p["assistant_id"] for p in passes if key and key in (p["reply"] or "")), None)
        if hit is not None:
            out.add(hit)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("passes")
    ap.add_argument("sort")
    ap.add_argument("out")
    a = ap.parse_args()
    allp = json.load(gzip.open(a.passes))
    want = matched(allp, json.load(open(a.sort))["items"])
    done = set()
    if pathlib.Path(a.out).exists():
        done = {json.loads(line)["assistant_id"] for line in open(a.out)}
    out = open(a.out, "a")
    system = il.frame()
    for p in allp:
        if p["assistant_id"] not in want or p["assistant_id"] in done:
            continue
        msgs = [{"role": "system", "content": system}]
        for role, text in p["history"]:
            text = text or ""
            if role == "assistant":
                text = history.idea_examples(text)
            msgs.append({"role": role, "content": text})
        msgs.append({"role": "user", "content": p["user"]})
        try:
            reply, err = tier_a(msgs, user="bench-697c-wonder"), ""
        except Exception as exc:  # noqa: BLE001 - a lost call is recorded, not retried
            reply, err = "", repr(exc)[:200]
        out.write(json.dumps({"assistant_id": p["assistant_id"], "ts": p["ts"],
                              "reply": reply, "error": err}) + "\n")
        out.flush()
    out.close()


if __name__ == "__main__":
    main()
