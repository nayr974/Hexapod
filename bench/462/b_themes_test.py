"""Brief 462 B(4): run 450's own test (mind.interests.carried_by, THEME_CARRIED)
on the 2026-11-12 digest themes and his turns of that robot-day, as pulled into
b_themes.out by q_b_themes.txt. Run: PYTHONPATH=mind/src python3 bench/462/b_themes_test.py"""
import json
import sys

from mind.common import truncate

from mind import interests

SRC = sys.argv[1] if len(sys.argv) > 1 else "bench/462/b_themes.out"
lines = open(SRC).read().splitlines()
themes = json.loads(next(x for x in lines if x.startswith("THEMES "))[7:])
FIELDS = ("id", "ts", "source", "text")
turns = [dict(zip(FIELDS, json.loads(x[5:]), strict=True))
         for x in lines if x.startswith("TURN ")]
print("his turns", len(turns), "themes", len(themes), "THEME_CARRIED", interests.THEME_CARRIED)
said = set()
for t in turns:
    said |= interests._stems(t["text"])
failed = 0
for raw in themes:
    theme = truncate(" ".join(str(raw).split()), interests.TOPIC_CHARS)
    wanted = interests._stems(theme)
    hit = sorted(wanted & said)
    ok = interests.carried_by(theme, turns) is not None
    failed += not ok
    share = len(hit) / len(wanted) if wanted else 0.0
    print(("PASS" if ok else "FAIL"), f"{len(hit)}/{len(wanted)}={share:.2f}", repr(theme))
    print("   wanted", sorted(wanted), "carried", hit)
print("FAILED", failed, "of", len(themes))
