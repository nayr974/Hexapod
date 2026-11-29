"""BRIEF 697 A (1), planning's ruling: MEASURE the IDEA frame wording on the
replay days' own passes. Uncollected (bench/); model calls, Tier A at
priority 2 by the bench route (`ssh ryan@192.168.88.1 curl` to its loopback
port, tests/bench645/arms.py's), user `bench-697a-idea-<arm>`; nothing is
written on gx10-1 and nothing is applied.

The passes: every `reachy-iv` assistant turn on the replay days (2026-11-25..27
robot days, 12:00Z to 12:00Z) whose reply has an IDEA line (187), each with the
pass's own user row and the eight `reachy-iv` turns before it (`passes.json.gz`,
pulled read-only). Each is sent with this tree's `inner_life.frame()` as the
system prompt in the arm's wording, no tools (the bench has none); the
reply's IDEA lines are parsed by this tree's `deliver.parse_output`.

Arms: `live` (the reply the pass actually wrote, no call), `old` (the frame's
IDEA lines before 697 A), `say` (the frame's first 697 A wording), `sentence`
(the slot asks for ONE sentence it could say to him). Every third pass. count.py sorts each
IDEA subject: a SAYABLE sentence or question, or a bare noun phrase.

Usage: idea_pass.py PASSES.json.gz OUT.jsonl --arms old,say,sentence --port P --model M
"""
import argparse
import gzip
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

from brain.mind_loop import deliver
from brain.mind_loop import inner_life as il

#: The frame's IDEA lines before 697 A, verbatim (bae005cd9).
OLD_IDEA = ("  IDEA <subject> | <moment> something to raise later, and when it fits\n")


#: 697 A's first wording, measured and replaced (arm `say`).
SAY_IDEA = ("  IDEA <subject> | <moment> something to raise later, and when it fits;\n"
            "      the subject as you would say it to him, the moment after the pipe\n")
#: The re-measure's wording (planning: "the thing it wants to raise, as ONE
#: SENTENCE it could say to him, then ' | ' and the moment"), as the frame
#: now has it (arm `sentence`).
SENTENCE_IDEA = ("  IDEA <the thing you want to raise, as ONE sentence you could say to "
                 "him> | <moment>   something to raise later, and when it fits\n")


def frame_for(arm: str) -> str:
    """The arm's frame: `inner_life.frame()` with the arm's IDEA lines."""
    text = il.frame()
    start = text.index("  IDEA ")
    end = text.index("      the moments are:")
    assert text[start:end] == SENTENCE_IDEA, "the frame's IDEA line moved"
    lines = {"old": OLD_IDEA, "say": SAY_IDEA, "sentence": SENTENCE_IDEA}[arm]
    return text[:start] + lines + text[end:]


def call(messages, *, port, model, arm):
    body = {"model": model, "messages": messages, "priority": 2,
            "chat_template_kwargs": {"enable_thinking": False}, "max_tokens": 900,
            "temperature": 0.0, "user": f"bench-697a-idea-{arm}"}
    remote = (f"curl -sS -m 240 -H 'Content-Type: application/json' -H 'Expect:' "
              f"--data-binary @- http://127.0.0.1:{int(port)}/v1/chat/completions")
    got = subprocess.run(["ssh", "ryan@192.168.88.1", remote], input=json.dumps(body),
                         capture_output=True, text=True, timeout=300)
    return json.loads(got.stdout)["choices"][0]["message"]["content"]


def ideas(text: str) -> list[dict]:
    """Each IDEA line: its subject, and its NAME as 697 A mints it
    (`inner_life.idea_parts`: everything before the bar, a moment in the
    subject's slot read past)."""
    _r, effects, _p, _t = deliver.parse_output(text, effect_re=deliver.INNER_LIFE_RE)
    return [{"subject": e["subject"], "moment": e.get("best_moment", ""),
             "name": il.idea_parts(e["subject"], e.get("text") or e["subject"])[0]}
            for e in effects if e.get("kind") == "IDEA"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("passes")
    ap.add_argument("out")
    ap.add_argument("--arms", default="old,say,sentence")
    ap.add_argument("--port", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    #: Every third pass by turn id (63 of 187): 47 s a call measured on the
    #: first, so the whole set is three hours on his engine.
    passes = json.load(gzip.open(a.passes))[::3]
    arms = a.arms.split(",")
    out = open(a.out, "a")

    def one(p, arm):
        msgs = [{"role": "system", "content": frame_for(arm)}]
        msgs += [{"role": r, "content": t or ""} for r, t in p["history"]]
        msgs.append({"role": "user", "content": p["user"]})
        try:
            reply = call(msgs, port=a.port, model=a.model, arm=arm)
            err = ""
        except Exception as exc:  # noqa: BLE001 - a lost call is recorded, not retried
            reply, err = "", repr(exc)[:200]
        return {"arm": arm, "assistant_id": p["assistant_id"], "ts": p["ts"],
                "ideas": ideas(reply), "reply": reply, "error": err}

    for p in passes:
        out.write(json.dumps({"arm": "live", "assistant_id": p["assistant_id"],
                              "ts": p["ts"], "ideas": ideas(p["reply"]),
                              "reply": p["reply"], "error": ""}) + "\n")
    out.flush()
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        jobs = [pool.submit(one, p, arm) for arm in arms for p in passes]
        for j in jobs:
            out.write(json.dumps(j.result()) + "\n")
            out.flush()
    out.close()


if __name__ == "__main__":
    main()
