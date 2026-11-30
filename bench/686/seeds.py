"""Brief 686: the seeded observations, from the live SOUL.md read READ-ONLY.

    ssh ryan@192.168.88.1 'cat ~/.local/state/hexapod/prompts/SOUL.md' \
      | PYTHONPATH=mind/src python bench/686/seeds.py > bench/686/seeded_observations.json

Nothing is written on gx10-1; the text arrives on stdin. `now` is this box's
clock at the run, which only stamps the rows: every seed starts at
`selfhood.SEED_STRENGTH`.
"""

import json
import sys
import time

from mind import selfhood

text = sys.stdin.read()
now = time.time()
seeds = selfhood.seed_observations(text, now=now)
print(json.dumps({
    "source_sha256": selfhood.sha(text),
    "seeded_at": selfhood.iso(now),
    "stand": selfhood.STAND,
    "half_life_days": selfhood.HALF_LIFE_S / 86400.0,
    "budget_tokens": {k: __import__("mind.becoming", fromlist=["x"]).approx_tokens(b)
                      for k, b in selfhood.sections(text).items()},
    "observations": [{"id": o["id"], "section": o["section"], "strength": o["strength"],
                      "sentence": o["sentence"]} for o in seeds],
}, indent=1, ensure_ascii=False))
