#!/usr/bin/env python3
"""Task 88, gx10-2's side: Tier B's own view of the gist before and after
the 2026-09-24T06:18:32Z restart that put the gist on a one-sentence prompt.

WHAT THESE TWO INSTRUMENTS CAN AND CANNOT ANSWER, established first:

  * Tier B has run since 2026-09-21 10:20:32 and was NOT restarted at the
    stamp, so every Prometheus histogram is cumulative across BOTH periods. A
    single scrape cannot give a percentile for one of them. Percentiles are
    therefore NOT reported -- means are, and they are derived, not scraped.
  * The unit's log carries NO per-request lines: 41,447 of its 108,332 lines
    are the periodic `Avg prompt throughput` stat and there is no
    `Added request`, no `Finished request`, no `finished_reason`. Per-request
    token counts do not exist in it.

So the window split is built from what does exist:

  tokens per window   integrate the log's prompt and generation throughput
                      (tokens/s, one line every ~10 s) over each window
  requests per window the 1 Hz record's `tierb_ttft_count`, a cumulative
                      request counter sampled every second
  mean per request    the first divided by the second

`finished_reason` is answered exactly, because it is a plain counter and
results 72 B.8 recorded it at 05:00Z -- before the stamp.

Nothing here reads a request body; the engine logs none and this does not
enable them.
"""
import datetime as dt, pathlib, re, subprocess, sys

LOG = pathlib.Path.home() / ".local/state/hexapod/log/tier-b-vllm.log"
ONEHZ = pathlib.Path.home() / ".local/state/hexapod/1hz"
#: The log stamps local time (PDT, UTC-7) with no date year; the 1 Hz record
#: and every stamp in the briefs are UTC.
LOCAL_OFFSET_H = -7
CUT = dt.datetime(2026, 9, 24, 6, 18, 32, tzinfo=dt.timezone.utc)

#: THE LOG IS SHARED BY THIRTEEN PIDS. It is append-only across Tier B's
#: lifetimes and other vLLM processes on this box, so integrating every line
#: sums several engines at once -- the first run of this script produced 1,337
#: mean prompt tokens a request against B.8's measured 300.6, and 21,394 prompt
#: tokens for 16 requests. The live Tier B is pid 4037008 (running since
#: 2026-09-21 10:20:32) and only its lines are read.
LIVE_PID = "4037008"
LINE = re.compile(
    r"pid=" + LIVE_PID + r"\) INFO (\d\d)-(\d\d) (\d\d):(\d\d):(\d\d).*?"
    r"Avg prompt throughput: ([\d.]+) tokens/s, "
    r"Avg generation throughput: ([\d.]+) tokens/s")


def parse_log():
    out = []
    for line in LOG.read_text(errors="replace").splitlines():
        m = LINE.search(line)
        if not m:
            continue
        mo, da, hh, mm, ss, pt, gt = m.groups()
        local = dt.datetime(2026, int(mo), int(da), int(hh), int(mm), int(ss),
                            tzinfo=dt.timezone(dt.timedelta(hours=LOCAL_OFFSET_H)))
        out.append((local.astimezone(dt.timezone.utc), float(pt), float(gt)))
    out.sort(key=lambda r: r[0])
    return out


def integrate(rows, lo, hi):
    """Tokens over [lo, hi): throughput x the interval each line represents."""
    p = g = 0.0
    secs = 0.0
    for i, (ts, pt, gt) in enumerate(rows):
        if not (lo <= ts < hi):
            continue
        dtv = ((rows[i][0] - rows[i - 1][0]).total_seconds()
               if i and (rows[i][0] - rows[i - 1][0]).total_seconds() < 120 else 10.0)
        p += pt * dtv
        g += gt * dtv
        secs += dtv
    return p, g, secs


def ttft_at(date, hhmmss):
    """`tierb_ttft_count` at or before a time-of-day, from the 1 Hz record."""
    p = ONEHZ / f"{date}.tsv"
    if not p.exists():
        return None
    want = hhmmss
    last = None
    for line in p.read_text(errors="replace").splitlines():
        if line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) != 12:
            continue
        if f[0][:8] <= want:
            try:
                last = float(f[7])          # positional: tierb_ttft_count
            except ValueError:
                pass
        else:
            break
    return last


def main():
    rows = parse_log()
    now = dt.datetime.now(dt.timezone.utc)
    before_lo = CUT - dt.timedelta(hours=24)
    pb, gb, sb = integrate(rows, before_lo, CUT)
    pa, ga, sa = integrate(rows, CUT, now)
    print(f"  log lines parsed: {len(rows)}   span "
          f"{rows[0][0]:%Y-%m-%dT%H:%M:%SZ} .. {rows[-1][0]:%Y-%m-%dT%H:%M:%SZ}")
    print(f"  CUT {CUT:%Y-%m-%dT%H:%M:%SZ}   now {now:%Y-%m-%dT%H:%M:%SZ}")
    print()
    print(f"  {'window':<10} {'hours':>7} {'prompt tok':>12} {'gen tok':>10}")
    print(f"  {'before':<10} {sb/3600:7.2f} {pb:12.0f} {gb:10.0f}")
    print(f"  {'after':<10} {sa/3600:7.2f} {pa:12.0f} {ga:10.0f}")
    # requests, from the 1 Hz record
    r_cut_23 = ttft_at("2026-09-23", "23:59:59")
    r_start_23 = ttft_at("2026-09-23", "22:18:32")
    r_cut_24 = ttft_at("2026-09-24", "06:18:32")
    r_now_24 = ttft_at("2026-09-24", now.strftime("%H:%M:%S"))
    r_00_24 = ttft_at("2026-09-24", "00:00:01")
    print()
    print(f"  ttft_count 09-23 22:18:32Z {r_start_23}   09-23 23:59:59Z {r_cut_23}")
    print(f"  ttft_count 09-24 00:00:01Z {r_00_24}   06:18:32Z {r_cut_24}   now {r_now_24}")
    if None not in (r_cut_24, r_now_24):
        n_after = r_now_24 - r_cut_24
        print(f"\n  requests AFTER the cut: {n_after:.0f}")
        if n_after > 0:
            print(f"    mean prompt tokens/request  {pa/n_after:8.1f}")
            print(f"    mean gen tokens/request     {ga/n_after:8.1f}")
    if None not in (r_00_24, r_cut_24):
        n_before_partial = r_cut_24 - r_00_24
        print(f"  requests 00:00:01Z..06:18:32Z (the part of 'before' the 1 Hz "
              f"record covers): {n_before_partial:.0f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
