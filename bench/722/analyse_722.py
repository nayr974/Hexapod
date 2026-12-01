"""722 bench read: per arm, the entry word's uses per 1,000 spoken words
(action tags stripped, whole-word and case-blind: `word_bias.count_phrase`)
and the first ten replies verbatim. The unbiased arm is read for each word.

Run: UV env vars ... uv run python bench/722/analyse_722.py bench/722/calls_722.jsonl > bench/722/result_722.txt
"""
import json
import sys
from collections import defaultdict

from brain.context.emotion_tags import strip_tags
from brain.turn import word_bias as wb

calls = [json.loads(ln) for ln in open(sys.argv[1]) if ln.strip()]
meta = json.load(open(sys.argv[1].replace(".jsonl", ".meta.json")))
by = defaultdict(dict)
for c in calls:
    by[c["arm"]][c["i"]] = c
print(f"calls {len(calls)}; errors {sum(1 for c in calls if c['text'] is None)}; "
      f"box clock {meta.get('start_box_clock')} .. {meta.get('end_box_clock')}")
print(f"system chars {meta['system_chars']}; turns {len(meta['turns'])}; common words "
      f"{meta['common_words']}; sampling {meta['sampling']} + seed 722000+i, priority 2")
print()
for key, ex in meta["expansions"].items():
    print(f"expansion {key}: " + "; ".join(
        f"{f['form']!r} {f['tokens']} first={f['turned']} shared={f['shared_with']} "
        f"{'biased' if f['biased'] else 'NOT biased'}" for f in ex["forms"]))
print()
print(f"{'arm':16} {'bias sent':40} {'uses':>5} {'words':>6} {'/1000':>7} {'replies w/':>10}")
for word in ("one", "right", "still"):
    for arm in ("none", f"{word}-light", f"{word}-medium", f"{word}-strong"):
        texts = [strip_tags(c["text"] or "") for _, c in sorted(by[arm].items())]
        uses, words = wb.count_phrase(texts, word)
        with_ = sum(1 for t in texts if wb.count_phrase([t], word)[0])
        sent = json.dumps(meta["arms"][arm].get("logit_bias", {}))
        print(f"{word + ' / ' + arm:16} {sent:40} {uses:5d} {words:6d} "
              f"{wb.per_thousand(uses, words) or 0:7.2f} {with_:6d}/{len(texts)}")
    print()
for arm in by:
    print("=" * 78)
    print(f"ARM {arm}: bias {json.dumps(meta['arms'][arm])}; ten replies verbatim (turns 0-9)")
    for i in range(10):
        c = by[arm].get(i)
        print(f"--- [{i}] turn {c['turn_id'] if c else '?'}")
        print(c["text"] if c else "(missing)")
