#!/usr/bin/env python3
"""Per-cell fabric deltas from the marks rdma_mark.sh wrote.

Pairs each "<cell>:start" with its "<cell>:stop" and reports the bytes that
crossed the fabric in between, per HCA and summed.

NOTE ON UNITS: the InfiniBand port_*_data counters are in 4-BYTE WORDS, not
bytes (IB spec). Multiplying by 4 is not optional -- reading them as bytes
understates the traffic fourfold, which would make a busy cell look idle.

  python3 bench/28/gx10-2/rdma_cells.py <marks.tsv>
"""
import sys, collections

rows = []
for i, line in enumerate(open(sys.argv[1])):
    if i == 0 or not line.strip():
        continue
    f = line.rstrip("\n").split("\t")
    rows.append(dict(utc=f[0], ep=float(f[1]), label=f[2], hca=f[3],
                     xd=int(f[4]), rd=int(f[5]), xp=int(f[6]), rp=int(f[7])))

marks = collections.defaultdict(dict)
for r in rows:
    cell, _, phase = r["label"].rpartition(":")
    marks[cell or r["label"]].setdefault(phase, []).append(r)

print(f"{'cell':22} {'s':>7}  {'HCA':14} {'xmit MB':>10} {'rcv MB':>10} {'xmit pkt':>10} {'rcv pkt':>10}")
print("-" * 92)
for cell, ph in marks.items():
    if "start" not in ph or "stop" not in ph:
        print(f"{cell:22} INCOMPLETE — have {sorted(ph)}")
        continue
    # A reused label pairs first-start with first-stop and reports a duration
    # spanning both runs. Seen in a dry run: a leftover mark made a 6 s cell read
    # as 186.3 s, silently. Refuse rather than report a plausible wrong number.
    n_start = len(ph["start"]) // 2   # two rows per mark, one per HCA
    n_stop = len(ph["stop"]) // 2
    if n_start != 1 or n_stop != 1:
        print(f"{cell:22} AMBIGUOUS — {n_start} start marks and {n_stop} stop marks "
              f"for one label; refusing to pair. Use a unique label per run.")
        continue
    dur = ph["stop"][0]["ep"] - ph["start"][0]["ep"]
    tx = rx = 0
    for a in ph["start"]:
        b = next((x for x in ph["stop"] if x["hca"] == a["hca"]), None)
        if not b:
            continue
        dx, dr = (b["xd"] - a["xd"]) * 4, (b["rd"] - a["rd"]) * 4
        tx += dx; rx += dr
        print(f"{cell:22} {dur:7.1f}  {a['hca']:14} {dx/1e6:10.2f} {dr/1e6:10.2f} "
              f"{b['xp']-a['xp']:10,} {b['rp']-a['rp']:10,}")
    print(f"{'':22} {'':7}  {'BOTH PLANES':14} {tx/1e6:10.2f} {rx/1e6:10.2f}")
