# 565: local, sums the HOUR lines of main.out (run: python3 bench/565/sum_hours.py bench/565/main.out).
import json, collections, re, sys
T = collections.Counter(); n = 0; pm = 0
for l in open(sys.argv[1]):
    m = re.match(r"HOUR (\S+ \d\d) present_min (\d+) awake_min \d+ (.*)", l.strip())
    if m: pm += float(m.group(2)); T.update(json.loads(m.group(3))); n += 1
print(n, "hour buckets", round(pm / 60, 2), "present h")
for k, v in sorted(T.items()): print(k, v)
