"""777 pre-roll arm counts. usage: python3 -I trim_counts.py preroll_trim.jsonl"""
import json, sys

rows = [json.loads(line) for line in open(sys.argv[1])]


def n(t):
    return "".join(c for c in (t or "").lower() if c.isalnum() or c == " ").split()


c = [r for r in rows if not r["echo"]]
print("rows", len(rows), "counted", len(c), "voiced 0.0", sum(r["voiced"] == 0.0 for r in c))
print("0.65 == kept", sum(n(r["kept"]) == n(r["pre065"]) for r in c),
      "| 0.5 == kept", sum(n(r["kept"]) == n(r["trimmed"]) for r in c))
print("agree with first listen: kept", sum(n(r["kept"]) == n(r["first"]) for r in c),
      "| 0.65", sum(n(r["pre065"]) == n(r["first"]) for r in c),
      "| 0.5", sum(n(r["trimmed"]) == n(r["first"]) for r in c))
