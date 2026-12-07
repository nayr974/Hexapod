"""864 sample (uncollected): random.Random(864).sample(moves, 50) from the
live dry plan, each with its text, old page and new page, for marking.

    python bench/864/sample.py bench/864/live_dry_plan.json
"""
import json
import random
import sys

plan = json.load(open(sys.argv[1]))
moves = plan["moves"]
for n, mv in enumerate(random.Random(864).sample(moves, 50), 1):
    print(f"{n:2} {mv['kind']:9} {mv['ref'][:60]}")
    print(f"   ROW: {mv['show'][:260]}")
    print(f"   FROM {mv['from']} ({mv['from_name'][:70]})")
    print(f"   TO   {mv['to'] or '(no page)'} {('(' + mv['to_name'][:70] + ')') if mv['to'] else ''}")
    print(f"   CANDIDATES {', '.join(mv['candidates'])}")
