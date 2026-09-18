#!/usr/bin/env python3
"""Task 41 Part D arm 1 -- the loader's own gather rate, converted to B.2's unit.

Input: lines of `docker logs qwen38-flash` matching "PLE mmap stats".  The
loader (`~/Repos/qwen3.8-Flash-DGX/src/vllm_ple_mmap.py`, `_stats_log` at :399)
prints, per window:

    N ops, op X ms total (x ms/op), gather Y ms total (y ms/op), R rows, Z MiB read

  * an "op" is ONE `ple_mmap_lookup` call = one PLE lookup for one model
    forward step, over every token in that step (`_STATS["calls"] += 1` in
    `_lookup_impl`).
  * "rows" is the count of ids handed to `MmapPleTable.gather` -- the UNIQUE
    rows after `np.unique`, not 16 x tokens (`_STATS["rows"] += ids.size` in
    `gather`, called with `uniq`).
  * `gather_ms` is the mmap read alone.  `op_ms` wraps the whole lookup and
    its first act is `ids.to("cpu", non_blocking=False)`, a SYNCHRONISING D2H
    copy -- so op_ms carries the wait for whatever GPU work was queued before
    it and is NOT a CPU cost.  Only gather_ms is comparable to B.2.

B.2's unit is microseconds per token at 16 rows per token.  So:

    us/token@16 = (gather_ms/op * 1000) / (rows/op) * 16
                = us per row * 16

which is a per-row cost rescaled, and is exact only insofar as per-row cost is
flat in the number of rows gathered (it is not: see the report).
"""
import re, sys, statistics as st

PAT = re.compile(
    r"INFO (\d\d-\d\d \d\d:\d\d:\d\d) \[vllm_ple_mmap.py:\d+\] PLE mmap stats "
    r"\(last ([\d.]+)s\): (\d+) ops, op ([\d.]+) ms total \(([\d.]+) ms/op\), "
    r"gather ([\d.]+) ms total \(([\d.]+) ms/op\), (\d+) rows, ([\d.]+) MiB read")


def parse(path):
    out = []
    for line in open(path):
        m = PAT.search(line)
        if not m:
            continue
        ts, el, ops, opms, opper, gms, gper, rows, mib = m.groups()
        ops, rows = int(ops), int(rows)
        out.append(dict(ts=ts, elapsed=float(el), ops=ops, op_ms=float(opms),
                        gather_ms=float(gms), rows=rows, mib=float(mib),
                        rows_per_op=rows / ops,
                        us_per_row=float(gms) * 1000 / rows,
                        us_token16=float(gms) * 1000 / rows * 16,
                        op_ms_per_op=float(opms) / ops))
    return out


def band(name, rs):
    if not rs:
        print(f"{name}: no windows")
        return
    ops = sum(r["ops"] for r in rs)
    rows = sum(r["rows"] for r in rs)
    g = sum(r["gather_ms"] for r in rs)
    o = sum(r["op_ms"] for r in rs)
    per_row = g * 1000 / rows
    print(f"{name}: windows={len(rs)} ops={ops} rows={rows} rows/op={rows/ops:.1f} "
          f"gather={g:.0f} ms -> {per_row:.2f} us/row -> {per_row*16:.1f} us/token@16 "
          f"| op {o/ops:.2f} ms/op (contains a device sync)")
    v = sorted(r["us_token16"] for r in rs)
    print(f"    per-window us/token@16: p50 {st.median(v):.1f} min {v[0]:.1f} max {v[-1]:.1f}")


if __name__ == "__main__":
    for path in sys.argv[1:]:
        rs = parse(path)
        print(f"== {path}  ({len(rs)} windows, {rs[0]['ts']} .. {rs[-1]['ts']})" if rs else f"== {path}: none")
        band("  all", rs)
        band("  decode-shaped (rows/op <= 24)", [r for r in rs if r["rows_per_op"] <= 24])
        for r in rs:
            print(f"    {r['ts']}  ops={r['ops']:5d} rows/op={r['rows_per_op']:7.1f} "
                  f"gather={r['gather_ms']:7.0f} ms  {r['us_per_row']:6.2f} us/row  "
                  f"{r['us_token16']:8.1f} us/token@16  op={r['op_ms_per_op']:6.2f} ms/op")
