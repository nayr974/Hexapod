"""BRIEF prefix: build `tests/rules/fixtures/head_rules_split.json`, the
property test's recorded texts, each with the `asked` the engine would hand.

Sources (every one read-only, the commands in each script's docstring):
  * `since670`: every text voiced since 670 (`bench/prefix/texts_since_670.json`,
    `fetch_since_670.py.txt`) and 398's two retry-path texts.
  * `tagged`: every voiced (spoken/cancelled/cut) assistant row since
    2026-09-01 opening with a tag and a head starter (`fetch_tagged_heads.py.txt`).
  * `none701`: every request of brief 701's none-arm replies
    (`git show origin/review/701:bench/701/replies.jsonl`), asked = his words
    on a voice/web turn, as `bench/suspect/replay_none_arm.py` hands them.
  * `store`: rule exemplars read by id with the same fetch (3324, 9537,
    19511; 13110 also after the three turns that are not his why).
  * `rule`: rows carrying a planning form no other source had
    (`fetch_rule_heads.py.txt`: 3486, 7705, 8086, 22000).
  * `test`: the rule tests' own texts where the store has none (515's
    `<think>` forms: zero literal tags in the store; 670's two leaks).

    uv run python bench/prefix/build_fixture.py texts_since_670.json tagged.json \
        replies.jsonl rule_heads.json > tests/rules/fixtures/head_rules_split.json
"""

from __future__ import annotations

import json
import sys

STORE_IDS = (3324, 9537, 19511, 13110)
RULE_IDS = (3486, 7705, 8086, 22000)
NOT_WHY = ["okay real hot", "Mm-hmm.", "Tell me about the octopus."]
TEST = [
    ("515 tag pair", "<think>He wants a song. Keep it short.</think>Sure, one song."),
    ("515 tag pair mid-reply", "Okay then, <think>pick jazz</think>here is jazz."),
    ("515 unclosed", "<think>He is asking about the weather, so"),
    ("515 close tag after a held head", "I need to plan the answer.</think>It is sunny."),
    ("515 close tag after a released head", "planning the answer.</think>It is sunny."),
    #: Task 26's DeepSeek leak (tests/rules/test_decode_pacing.py), verbatim.
    ("515 close tag after a digit", "48273.</think>The calibration constant is 48273."),
    ("670 LEAK_ACT_10", "Ryan's asking me to forget something about a woodchuck joke. I have a "
                        "forget_fact tool available, so I should use it."),
    #: 515's step-0 forms the store never had at a head.
    ("515 a short reply", "A short, warm reply that takes what he said and turns it back."),
    ("515 respond briefly", "Respond briefly and warmly, then let it sit."),
    ("670 LEAK_MEMORY_9", "I need to check what I can see. The user is asking what they said "
                          "right before the antenna question, but I can't find it in the recall."),
    #: BRIEF close tag: a head held to its sentence's end, released, then a lone tag.
    ("515 close tag after a held-then-released head",
     "So the answer is yes, and it is sunny today. </think>Done."),
]
EXTRA_398 = [
    ("398-greeting", "Hey Ryan, good to see you back at the desk."),
    ("398-read-back", "Ryan's back at the desk and I'm not meant to greet him."),
]


def main() -> int:
    since, tagged_path, replies, rule_heads = sys.argv[1:5]
    out: list[dict] = []
    seen: set[tuple[str, str | None]] = set()

    def add(src: str, rid: str, text: str, asked: str | None) -> None:
        if (text, asked) in seen or not text:
            return
        seen.add((text, asked))
        out.append({"id": rid, "source": src, "text": text, "asked": asked})

    for r in json.load(open(since)):
        add("since670", str(r["id"]), r["text"], r.get("asked"))
    for rid, t in EXTRA_398:
        add("since670", rid, t, None)
    tagged = json.load(open(tagged_path))
    for r in tagged:
        if r["outcome"] in ("spoken", "cancelled", "cut"):
            add("tagged", str(r["id"]), r["text"], r["asked"])
    by_id = {r["id"]: r for r in tagged}
    for i in STORE_IDS:
        r = by_id[i]
        add("store", str(i), r["text"], r["asked"])
    for asked in NOT_WHY:
        add("store", f"13110 after {asked!r}", by_id[13110]["text"], asked)
    rules = {r["id"]: r for v in json.load(open(rule_heads)).values() for r in v}
    for i in RULE_IDS:
        add("rule", str(i), rules[i]["text"], rules[i]["asked"])
    for line in open(replies):
        r = json.loads(line)
        if r["arm"] != "none":
            continue
        asked = r["he"] if r.get("source") in ("voice", "web") else None
        for k, q in enumerate(r["requests"]):
            add("none701", f"none {r['i']} request {k}", q["raw"], asked)
    for rid, t in TEST:
        add("test", rid, t, None)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=0)
    print(f"fixtures: {len(out)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
