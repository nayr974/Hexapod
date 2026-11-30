"""BRIEF 697 B (7) and the inner life's names: 697 A's IDEA-pass bench
(bench/697a/idea_pass.py, the same pull `pull_passes.py`, the same route and
parser) with planning's item (7): the pass's history RENDERED so it does not
teach the bare IDEA shape (`brain.context.history.idea_examples`, a rendering
change only). Uncollected (bench/); Tier A at priority 2 (`call.tier_a`),
user `bench-697b-idea-<arm>`, one call at a time; nothing is written on
gx10-1 and nothing is applied.

Arms, both with THIS tree's frame (`inner_life.frame()`, 697 B's): `bare` --
the history as 697 A sent it (the stored turns); `rendered` -- each earlier
assistant turn's text through `history.idea_examples` (a bare IDEA line left
out, judged by the words it is named by, `history.idea_name`). Two earlier
`rendered` runs are kept as measured and rejected: idea_reformed.jsonl showed
a bare line as "(a thing I meant to raise: ...)" and the pass copied that form
in place of IDEA lines; idea_dropall.jsonl judged a line by what is before its
bar, so every moment-first line ("noticed | Ask ...") was dropped too and the
pass wrote IDEAs on 10 of 63 passes. `templated` (idea_templated.jsonl, not
landed) showed a bare line as "IDEA Could I ask you about <subject>?". Passes: every third
(697 A's 63), and for `rendered` also each pass that minted one of the replay
days' IDEA or WONDER names (matched by its words in the live reply; --extra).

Usage: idea_b.py PASSES.json.gz OUT.jsonl --arm bare|rendered [--extra IDS]
"""
import argparse
import gzip
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from call import tier_a  # noqa: E402

from brain.context import history  # noqa: E402
from brain.mind_loop import inner_life as il  # noqa: E402


#: A THIRD RENDERING, measured and not landed: a bare earlier IDEA line shown
#: as a sentence by a fixed template (no model call), "IDEA Could I ask you
#: about <subject>? | <moment>". Every third pass only.
def templated(text: str) -> str:
    import re

    out = []
    for line in text.split("\n"):
        m = re.match(r"^\s*IDEA\b(.*)$", line)
        subject, bar, rest = (m.group(1).partition("|") if m else ("", "", ""))
        subject = subject.strip()
        if m and subject and not history.idea_is_sentence(subject):
            line = f"IDEA Could I ask you about {subject}?" + (f" |{rest}" if bar else "")
        out.append(line)
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("passes")
    ap.add_argument("out")
    ap.add_argument("--arm", required=True, choices=("bare", "rendered", "templated"))
    ap.add_argument("--extra", default="")
    a = ap.parse_args()
    allp = json.load(gzip.open(a.passes))
    want = {p["assistant_id"] for p in allp[::3]}
    want |= {int(x) for x in a.extra.split(",") if x.strip()}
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
            if a.arm == "rendered" and role == "assistant":
                text = history.idea_examples(text)
            elif a.arm == "templated" and role == "assistant":
                text = templated(text)
            msgs.append({"role": role, "content": text})
        msgs.append({"role": "user", "content": p["user"]})
        try:
            reply, err = tier_a(msgs, user=f"bench-697b-idea-{a.arm}"), ""
        except Exception as exc:  # noqa: BLE001 - a lost call is recorded, not retried
            reply, err = "", repr(exc)[:200]
        out.write(json.dumps({"arm": a.arm, "assistant_id": p["assistant_id"], "ts": p["ts"],
                              "every_third": p["assistant_id"] in {q["assistant_id"]
                                                                   for q in allp[::3]},
                              "reply": reply, "error": err}) + "\n")
        out.flush()
    out.close()


if __name__ == "__main__":
    main()
