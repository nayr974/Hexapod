#!/usr/bin/env python3
"""Pull the head's own throughput/acceptance lines out of the rank 0 docker log
with their UTC timestamps, so gx10-1's Part D cell boundaries can be aligned
against what the engine actually did.

Emits TSV: utc, prompt_tok_s, gen_tok_s, running, waiting, kv_pct, accept_len

  python3 bench/26/gx10-2/head_throughput.py <rank0-docker.log> [since_utc] [until_utc]
"""
import re, sys

LOG = sys.argv[1]
since = sys.argv[2] if len(sys.argv) > 2 else ""
until = sys.argv[3] if len(sys.argv) > 3 else "9"

ts = re.compile(r"^(\d{4}-\d\d-\d\dT[\d:.]+Z)")
thr = re.compile(r"Avg prompt throughput: ([\d.]+) tokens/s, Avg generation throughput: ([\d.]+) tokens/s, "
                 r"Running: (\d+) reqs, Waiting: (\d+) reqs, GPU KV cache usage: ([\d.]+)%")
acc = re.compile(r"Mean acceptance length: ([\d.]+)")

print("utc\tprompt_tok_s\tgen_tok_s\trunning\twaiting\tkv_pct\taccept_len")
last_acc = ""
for line in open(LOG, errors="replace"):
    m = ts.match(line)
    if not m:
        continue
    t = m.group(1)
    if not (since <= t <= until):
        continue
    a = acc.search(line)
    if a:
        last_acc = a.group(1)
        continue
    d = thr.search(line)
    if d:
        print("\t".join([t, *d.groups(), last_acc]))
