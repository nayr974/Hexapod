#!/usr/bin/env python3
"""A day's contention on gx10-2, from the 1 Hz record and the TTS timing log.

So the morning's read is one file rather than four joins. Run by hand or by a
timer:  daily_contention.py [--date YYYY-MM-DD] [--out FILE]

SOURCES
  ~/.local/state/hexapod/1hz/<date>.tsv     the 1 Hz record (task 78 Part D)
  ~/.local/state/hexapod/log/tts-qwen3-vc.log   the live TTS's task 72 timing
                                                lines (length only, never text)

THE 1 Hz FILE IS READ POSITIONALLY, DELIBERATELY. Its header carried 13 names
while the writer emitted 12 from 2026-09-23T23:24Z until the fix at ec9f79c2 --
`tierb_kv_usage` was declared and never written -- so reading by header name is
off by one from position 8 on every row written in that window. This script
therefore uses the positional schema below and REFUSES a file whose rows do not
have 12 fields, rather than silently mapping the wrong columns.
"""
import argparse, datetime as dt, pathlib, re, statistics as st, sys
from collections import defaultdict

ONEHZ = pathlib.Path.home() / ".local/state/hexapod/1hz"
TTSLOG = pathlib.Path.home() / ".local/state/hexapod/log/tts-qwen3-vc.log"

# positional, 12 fields; see the docstring
UTC, PROCS, MEM_TOT, GPU_UTIL, MEM_UTIL, TB_RUN, TB_WAIT, TB_TTFT, \
    TB_TTFT_MINUS_Q, MEM_AVAIL, MEM_FREE, PRESSURE = range(12)
NFIELDS = 12
SLOW_MS = 700.0


def f(x, d=None):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def read_1hz(date):
    p = ONEHZ / f"{date}.tsv"
    if not p.exists():
        return None, f"no 1 Hz record at {p}"
    rows, last_procs, bad = [], "", 0
    for line in p.read_text(errors="replace").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != NFIELDS:
            bad += 1
            continue
        procs = parts[PROCS]
        if procs == "=":
            procs = last_procs
        else:
            last_procs = procs
        rows.append((parts, procs))
    return rows, (f"{bad} malformed rows skipped" if bad else None)


def read_tts(date):
    """Per-rid: accepted ts, first-chunk since_accept_ms, finished ts."""
    if not TTSLOG.exists():
        return {}
    acc, first, fin = {}, {}, {}
    for line in TTSLOG.read_text(errors="replace").splitlines():
        if "tts.timing:" not in line:
            continue
        m = re.search(r"tts\.(\w+) rid=(\w+) at=(\S+)", line)
        if not m:
            continue
        kind, rid, ts = m.groups()
        if not ts.startswith(date):
            continue
        if kind == "accepted":
            acc[rid] = ts
        elif kind == "finished":
            fin[rid] = ts
        elif kind == "chunk" and " idx=0 " in line:
            sa = re.search(r"since_accept_ms=([\d.]+)", line)
            if sa:
                first[rid] = float(sa.group(1))
    return {r: (acc[r], first.get(r), fin.get(r)) for r in acc}


def secs(ts):
    """'2026-09-24T04:09:23.309Z' -> seconds since midnight UTC."""
    t = ts.split("T")[1].rstrip("Z")
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def hhmmss(ts):
    return ts.rstrip("Z").split(":")[0] + ":" + ts.rstrip("Z").split(":")[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"))
    ap.add_argument("--out", help="write the report to this exact path")
    ap.add_argument("--out-dir", help="write to <out-dir>/<date>.txt; systemd\n                    cannot expand strftime, so the DATE IS BUILT HERE")
    ap.add_argument("--yesterday", action="store_true",
                    help="summarise the day that just ended -- what a timer\n                         firing just after midnight UTC actually wants")
    a = ap.parse_args()
    date = a.date
    if a.yesterday:
        date = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime("%Y-%m-%d")
    out = []

    def say(s=""):
        out.append(s)

    rows, note = read_1hz(date)
    tts = read_tts(date)
    say(f"# gx10-2 contention, {date} (UTC)")
    say(f"  generated {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
    say()
    if rows is None:
        say(f"  {note}")
        print("\n".join(out))
        return 1
    # COVERAGE BEFORE FINDING. The 1 Hz record may cover only part of a day --
    # on 2026-09-23 it ran 22:18-23:59 while 420 syntheses spanned 08h-22h, so
    # an overlap computed over 1 Hz samples had 364 syntheses it could not see
    # and read 0.00 min. "No signal" and "no instrument" are the same output
    # unless coverage is stated, so it is stated, and the overlap below counts
    # ONLY syntheses inside the window.
    cov_lo = secs("T" + rows[0][0][UTC])
    cov_hi = secs("T" + rows[-1][0][UTC])
    cov_h = (cov_hi - cov_lo) / 3600.0
    say(f"  1 Hz record: {len(rows)} rows" + (f"  ({note})" if note else ""))
    say(f"  1 Hz COVERAGE: {rows[0][0][UTC]} to {rows[-1][0][UTC]}"
        f"  = {cov_h:.2f} h ({cov_h/24*100:.0f} % of the day)")
    in_cov = {r: v for r, v in tts.items() if cov_lo <= secs(v[0]) <= cov_hi}
    say(f"  TTS timing:  {len(tts)} syntheses in the day, "
        f"**{len(in_cov)} inside the 1 Hz window**")
    if len(in_cov) < len(tts):
        say(f"  -> sections 1 and 2 below use the {len(in_cov)} inside the window; "
            f"{len(tts)-len(in_cov)} are outside it and unmeasurable here")
    say()
    tts = in_cov

    # ---- 1. Tier B busy during a live TTS request -------------------------
    intervals = []
    for rid, (acc, fb, fin) in tts.items():
        if fin:
            intervals.append((secs(acc), secs(fin)))
    def in_tts(t):
        return any(lo <= t <= hi for lo, hi in intervals)
    busy_both = tts_any = tb_any = 0
    for parts, _ in rows:
        t = secs("T" + parts[UTC])
        run = f(parts[TB_RUN], 0) or 0
        during = in_tts(t)
        if during:
            tts_any += 1
        if run > 0:
            tb_any += 1
        if during and run > 0:
            busy_both += 1
    say("## 1. Tier B busy while the live TTS was mid-request")
    say(f"   {busy_both/60:6.2f} min   ({busy_both} of {len(rows)} 1 Hz samples)")
    say(f"   for reference: TTS mid-request {tts_any/60:.2f} min, "
        f"Tier B busy {tb_any/60:.2f} min")
    if tts_any:
        say(f"   Tier B was busy for {busy_both/tts_any*100:.1f} % of the "
            f"time the TTS was speaking")
    say("   HOW TO READ THIS. A near-zero overlap is NOT evidence that Tier B")
    say("   never delays a reply. Task 75 Part A measured a per-event cost on the")
    say("   rare replies whose first byte met a gist in flight, each lasting a few")
    say("   seconds; a day of near-zero overlap is that same rarity seen from the")
    say("   other end, and is compatible with it rather than against it. What this")
    say("   section CAN do is show whether that rare event still happens at all --")
    say("   the gist has aborted at voice onset since 2026-09-23T23:01Z -- so read")
    say("   it as a trend across days, never as one day's verdict. The coverage")
    say("   and synthesis count above bound what a single day can say.")
    say()

    # ---- 2. slow first byte ----------------------------------------------
    fbs = sorted(v[1] for v in tts.values() if v[1] is not None)
    slow = [x for x in fbs if x > SLOW_MS]
    say(f"## 2. Live syntheses with first byte over {SLOW_MS:.0f} ms")
    say(f"   {len(slow)} of {len(fbs)}" + (f"  ({len(slow)/len(fbs)*100:.1f} %)" if fbs else ""))
    if fbs:
        say(f"   first byte p50 {st.median(fbs):.1f} ms   "
            f"p90 {fbs[min(len(fbs)-1,int(.9*len(fbs)))]:.1f}   max {fbs[-1]:.1f}")
    say()

    # ---- 3. the gist abort floor -----------------------------------------
    idle = [f(p[TB_TTFT_MINUS_Q]) for p, _ in rows
            if (f(p[TB_RUN], 0) or 0) == 0 and f(p[TB_TTFT_MINUS_Q]) is not None]
    say("## 3. Gist abort floor (ttft_count - queue_count, engine idle)")
    if idle:
        say(f"   min {min(idle):.0f}   median {st.median(idle):.0f}   max {max(idle):.0f}"
            f"   over {len(idle)} idle samples")
        say(f"   day's increment: {max(idle)-min(idle):.0f}")
        say("   (cumulative counters; the INCREMENT is the day's aborts, not the level)")
    else:
        say("   no idle samples with both counters")
    say()

    # ---- 4. GPU memory high-water per process ----------------------------
    hi = defaultdict(float)
    for _, procs in rows:
        for item in (procs or "").split(";"):
            if ":" in item:
                pid, mib = item.split(":", 1)
                v = f(mib)
                if v is not None:
                    hi[pid] = max(hi[pid], v)
    # Resident vs transient. On 2026-09-23 this section printed 22 pids, because
    # every bench stand-in started and removed that night is its own ~6 GiB pid,
    # and the four processes that actually live here were buried among them. A
    # morning read wants the residents first and the churn summarised.
    _, last_procs = rows[-1]
    resident = {i.split(":", 1)[0] for i in (last_procs or "").split(";") if ":" in i}
    say("## 4. GPU memory high-water per process")
    if hi:
        res = [(k, v) for k, v in hi.items() if k in resident]
        tra = [(k, v) for k, v in hi.items() if k not in resident]
        say(f"   resident at the end of the day ({len(res)}):")
        for pid, mib in sorted(res, key=lambda kv: -kv[1]):
            say(f"     pid {pid:>9}  {mib:9.0f} MiB")
        say(f"     sum of residents' high-waters {sum(v for _, v in res):.0f} MiB")
        if tra:
            say(f"   transient, started and gone within the day ({len(tra)}):")
            say(f"     max {max(v for _, v in tra):.0f} MiB, "
                f"median {st.median([v for _, v in tra]):.0f} MiB, "
                f"largest pid {max(tra, key=lambda kv: kv[1])[0]}")
            say("     (bench containers and one-off processes; NOT simultaneous)")
    else:
        say("   no process lines in the record")

    text = "\n".join(out)
    print(text)
    dest = a.out
    if not dest and a.out_dir:
        d = pathlib.Path(a.out_dir).expanduser()
        d.mkdir(parents=True, exist_ok=True)
        dest = d / f"{date}.txt"
    if dest:
        pathlib.Path(dest).write_text(text + "\n")
        print(f"\n  written to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
