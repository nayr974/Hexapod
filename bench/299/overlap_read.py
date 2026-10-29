#!/usr/bin/env python3
"""299: what overlapped this box while the TTS service produced the first byte
of one of Ryan's turns.

Reads four of this box's own records and answers, per turn of
`bench/291/legs-his-turns.csv`, how many ms of the TTS first-chunk window were
shared with a Granite second pass, a decision-service task, a Nemotron
streaming segment or a Tier B generation.

EVERY SOURCE DECLARES ITS OWN OBSERVABILITY. A source that cannot be read in a
turn's window yields "unobservable", never 0: the three states are overlap,
no-overlap and unobservable, and the summary prints all three.

  --tts        docker logs of the live TTS container (tts.timing lines)
  --granite    journalctl -o short-iso-precise --utc of stt-granite.service
  --tierb      the same for tier-b-qwen36-a3b.service
  --decision   ~/.local/state/hexapod/log/decision-d3-flash.log (llama.cpp,
               relative stamps; --decision-t0 anchors the LAST process life)
  --nemo       ~/.local/state/hexapod/log/stt-nemo-speech.log
  --hz1        ~/.local/state/hexapod/1hz/ (task 78 part D, one TSV per UTC
               day): the SECOND read of GPU occupancy and of Tier B's running
               count, taken from a record that does not share the services'
               own logging path
Short by design: the per-turn table goes to --table, the summary to stdout.
"""
import argparse
import csv
import datetime as dt
import json
import re
import statistics as st

ACC = re.compile(r"tts\.accepted rid=(\w+) at=(\S+) voice=(\S+) chars=(\d+)")
LOCK = re.compile(r"tts\.lock_acquired rid=(\w+) at=(\S+) lock_wait_ms=([\d.]+) "
                  r"since_accept_ms=([\d.]+)")
CH = re.compile(r"tts\.chunk rid=(\w+) at=(\S+) idx=(\d+) steps=(\d+) "
                r"prefill_ms=([\d.]+) decode_ms=([\d.]+) pcm_bytes=(\d+) "
                r"audio_ms=([\d.]+) is_final=(\w+) since_accept_ms=([\d.]+)")
JSTAMP = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+)([+-]\d\d:\d\d)")
DREL = re.compile(r"^(\d+)\.(\d\d)\.(\d\d\d)\.(\d\d\d) I slot\s+(\S+): id\s+\d+ \| task (-?\d+)")


def iso(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def ts(d):
    return d.isoformat().replace("+00:00", "Z")


def tts_rows(path):
    """One dict per TTS request, keyed by the service's own rid."""
    req, order = {}, []
    for line in open(path, errors="replace"):
        m = ACC.search(line)
        if m:
            if m.group(1) not in req:
                order.append(m.group(1))
            req[m.group(1)] = {"rid": m.group(1), "at": m.group(2),
                               "chars": int(m.group(4)), "chunks": []}
            continue
        m = LOCK.search(line)
        if m and m.group(1) in req:
            req[m.group(1)]["lock_wait_ms"] = float(m.group(3))
            continue
        m = CH.search(line)
        if m and m.group(1) in req:
            req[m.group(1)]["chunks"].append(
                {"idx": int(m.group(3)), "at": m.group(2),
                 "steps": int(m.group(4)), "prefill_ms": float(m.group(5)),
                 "decode_ms": float(m.group(6)), "pcm_bytes": int(m.group(7)),
                 "since_accept_ms": float(m.group(10))})
    out = []
    for rid in order:
        r = req[rid]
        c0 = next((c for c in r["chunks"] if c["idx"] == 0), None)
        if c0 is None:
            continue
        r["c0"] = c0
        r["t_acc"] = iso(r["at"])
        r["t_c0"] = iso(c0["at"])
        out.append(r)
    return out


def journal_points(path, needle):
    """(stamp, line) for every journal line carrying `needle`. The stamp is the
    journal's own receive time, which for a uvicorn access line is the response,
    not the request: the START of these is NOT observable from this record."""
    pts = []
    for line in open(path, errors="replace"):
        if needle not in line:
            continue
        m = JSTAMP.match(line)
        if m:
            pts.append(iso(m.group(1) + m.group(2)))
    return pts


def decision_spans(path, t0):
    """(start, end) per llama.cpp task in the LAST process life, absolute.

    `launch_slot_` is the start and `release` the end; the stamps are
    minutes.seconds.ms.us since that process started, so the file is cut at its
    last `llama_server: initializing` and only that segment is anchored."""
    lines = open(path, errors="replace").read().splitlines()
    cut = max(i for i, l in enumerate(lines) if "llama_server: initializing" in l)
    opened, spans = {}, []
    for line in lines[cut:]:
        m = DREL.match(line)
        if not m:
            continue
        mi, se, ms, us = (int(m.group(i)) for i in (1, 2, 3, 4))
        when = t0 + dt.timedelta(seconds=mi * 60 + se, milliseconds=ms,
                                 microseconds=us)
        kind, task = m.group(5), m.group(6)
        if kind.startswith("launch_slot"):
            opened[task] = when
        elif kind.startswith("release") and task in opened:
            spans.append((opened.pop(task), when))
    return spans, cut


def hz1_window(dirpath, a, b, pad=1.0):
    """max gpu_util_pct and max tierb_running over [a-pad, b+pad], with the
    number of 1 Hz samples the window actually contained. ZERO SAMPLES IS NOT
    ZERO LOAD: it is returned as None and read as unobservable."""
    import os
    lo = a - dt.timedelta(seconds=pad)
    hi = b + dt.timedelta(seconds=pad)
    util, run, n = [], [], 0
    for day in {lo.strftime("%Y-%m-%d"), hi.strftime("%Y-%m-%d")}:
        f = os.path.join(dirpath, day + ".tsv")
        if not os.path.exists(f):
            continue
        for line in open(f, errors="replace"):
            if line.startswith("#"):
                continue
            c = line.rstrip("\n").split("\t")
            if len(c) < 7:
                continue
            try:
                when = iso(day + "T" + c[0])
            except ValueError:
                continue
            if not (lo <= when <= hi):
                continue
            n += 1
            try:
                util.append(int(c[3]))
                run.append(int(c[5]))
            except ValueError:
                pass
    if not n:
        return None, None, 0
    return (max(util) if util else None), (max(run) if run else None), n


def ov_span(a, b, spans):
    """ms of [a,b] covered by any span, and how many spans touched it."""
    tot, n = 0.0, 0
    for s, e in spans:
        lo, hi = max(a, s), min(b, e)
        if hi > lo:
            tot += (hi - lo).total_seconds() * 1000.0
            n += 1
    return tot, n


def ov_points(a, b, pts, back):
    """Same, for a record that carries only the END of each request: each point
    is read as the span [point - back, point]. `back` is a BOUND taken from the
    caller's deadline, not a measurement, and the count of points whose END
    falls strictly inside [a,b] is reported beside it."""
    spans = [(p - dt.timedelta(milliseconds=back), p) for p in pts]
    tot, n = ov_span(a, b, spans)
    inside = sum(1 for p in pts if a <= p <= b)
    return tot, n, inside


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    i = (len(xs) - 1) * q
    lo, hi = int(i), min(int(i) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--csv", required=True)
    p.add_argument("--tts", required=True)
    p.add_argument("--granite")
    p.add_argument("--tierb")
    p.add_argument("--decision")
    p.add_argument("--decision-t0", help="ISO start of the LAST llama-server life")
    p.add_argument("--nemo")
    p.add_argument("--hz1")
    p.add_argument("--skew-s", type=float, default=5.0,
                   help="match half-window across the ~3 s box skew")
    p.add_argument("--granite-back-ms", type=float, default=1000.0)
    p.add_argument("--tierb-back-ms", type=float, default=1000.0)
    p.add_argument("--table")
    p.add_argument("--json")
    a = p.parse_args()

    reqs = tts_rows(a.tts)
    gran = journal_points(a.granite, "audio/transcriptions") if a.granite else None
    tierb = journal_points(a.tierb, "chat/completions") if a.tierb else None
    dec, dcut = ([], None)
    if a.decision:
        dec, dcut = decision_spans(a.decision, iso(a.decision_t0))
    nemo_lines = sum(1 for _ in open(a.nemo, errors="replace")) if a.nemo else None

    turns, unmatched = [], []
    with open(a.csv) as fh:
        for row in csv.DictReader(fh):
            l3 = row["L3 TTS request -> TTS first byte"].strip()
            if not l3:
                continue
            treq = iso(row["t_tts_request"])
            chars, fcb = int(row["clause_chars"]), int(row["first_chunk_bytes"])
            # MATCHED ON STAMP AND chars ONLY. The CSV's `first_chunk_bytes`
            # is the brain's first HTTP read, not the service's `pcm_bytes`
            # (14474 against 30720 on the first turn), so it is CARRIED for the
            # record and never used as a key.
            cand = [r for r in reqs
                    if abs((r["t_acc"] - treq).total_seconds()) <= a.skew_s
                    and r["chars"] == chars]
            if len(cand) != 1:
                unmatched.append((row["run_id"], row["t_tts_request"], chars,
                                  fcb, len(cand)))
                continue
            r = cand[0]
            t = {"run_id": row["run_id"], "turn_ts": row["turn_ts"],
                 "rid": r["rid"], "L3_ms": float(l3), "chars": chars, "csv_first_chunk_bytes": fcb,
                 "pcm_bytes": r["c0"]["pcm_bytes"],
                 "acc": ts(r["t_acc"]), "c0": ts(r["t_c0"]),
                 "lock_wait_ms": r.get("lock_wait_ms"),
                 "prefill_ms": r["c0"]["prefill_ms"],
                 "decode_ms": r["c0"]["decode_ms"],
                 "steps": r["c0"]["steps"],
                 "since_accept_ms": r["c0"]["since_accept_ms"],
                 "skew_ms": round((r["t_acc"] - treq).total_seconds() * 1000, 1)}
            w0, w1 = r["t_acc"], r["t_c0"]
            if gran is not None:
                ms, n, ins = ov_points(w0, w1, gran, a.granite_back_ms)
                t["gran_ms"], t["gran_n"], t["gran_end_in"] = round(ms, 1), n, ins
            if tierb is not None:
                ms, n, ins = ov_points(w0, w1, tierb, a.tierb_back_ms)
                t["tierb_ms"], t["tierb_n"], t["tierb_end_in"] = round(ms, 1), n, ins
            if a.decision:
                ms, n = ov_span(w0, w1, dec)
                t["dec_ms"], t["dec_n"] = round(ms, 1), n
            if a.hz1:
                u, r, n = hz1_window(a.hz1, w0, w1)
                t["gpu_util_max"], t["tierb_running_max"], t["hz1_n"] = u, r, n
            turns.append(t)

    def split(key, label):
        on = [t["L3_ms"] for t in turns if t.get(key, 0) > 0]
        off = [t["L3_ms"] for t in turns if t.get(key, 0) == 0]
        print(f"{label:9s} overlap n={len(on):2d} p50={pct(on,.5)} p95={pct(on,.95)} "
              f"max={max(on) if on else None} | none n={len(off):2d} "
              f"p50={pct(off,.5)} p95={pct(off,.95)} max={max(off) if off else None}")

    l3 = [t["L3_ms"] for t in turns]
    print(f"matched {len(turns)}/{len(turns)+len(unmatched)} turns; "
          f"unmatched {[u[0] for u in unmatched]}")
    print(f"skew acc-minus-request ms: min={min(t['skew_ms'] for t in turns)} "
          f"max={max(t['skew_ms'] for t in turns)}")
    print(f"L3 p50={pct(l3,.5)} p95={pct(l3,.95)} max={max(l3)} n={len(l3)}")
    sa = [t["since_accept_ms"] for t in turns]
    print(f"service since_accept idx0 p50={round(pct(sa,.5),1)} "
          f"p95={round(pct(sa,.95),1)} max={max(sa)}")
    lw = [t["lock_wait_ms"] for t in turns if t["lock_wait_ms"] is not None]
    print(f"lock_wait_ms n={len(lw)} p50={pct(lw,.5)} p95={pct(lw,.95)} max={max(lw)}")
    dm = [t["decode_ms"] for t in turns]
    print(f"chunk0 decode_ms p50={round(pct(dm,.5),1)} p95={round(pct(dm,.95),1)} max={max(dm)}")
    pm = [t["prefill_ms"] for t in turns]
    print(f"chunk0 prefill_ms p50={round(pct(pm,.5),1)} p95={round(pct(pm,.95),1)} max={max(pm)}")
    if a.hz1:
        seen = [t for t in turns if t["hz1_n"]]
        print(f"1hz samples present on {len(seen)}/{len(turns)} windows; "
              f"gpu_util_max p50={pct([t['gpu_util_max'] for t in seen],.5)} "
              f"max={max(t['gpu_util_max'] for t in seen)}; "
              f"tierb_running_max>0 on "
              f"{sum(1 for t in seen if t['tierb_running_max'])}/{len(seen)}")
        split("tierb_running_max", "tierb/1hz")
    if gran is not None:
        split("gran_ms", "granite")
    if a.decision:
        split("dec_ms", "decision")
    if tierb is not None:
        split("tierb_ms", "tierb")
    print(f"sources: granite_pts={len(gran) if gran is not None else 'UNREAD'} "
          f"tierb_pts={len(tierb) if tierb is not None else 'UNREAD'} "
          f"decision_spans={len(dec)} nemo_log_lines={nemo_lines} "
          f"(nemo carries no per-request line: UNOBSERVABLE)")

    if a.table:
        cols = ["run_id", "turn_ts", "rid", "chars", "L3_ms", "since_accept_ms",
                "lock_wait_ms", "prefill_ms", "decode_ms", "steps", "skew_ms",
                "pcm_bytes", "csv_first_chunk_bytes",
                "gpu_util_max", "tierb_running_max", "hz1_n",
                "gran_ms", "gran_n", "gran_end_in", "dec_ms", "dec_n",
                "tierb_ms", "tierb_n", "tierb_end_in"]
        with open(a.table, "w", newline="\n") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for t in turns:
                w.writerow(t)
    if a.json:
        json.dump({"turns": turns, "unmatched": unmatched}, open(a.json, "w"),
                  indent=1)


if __name__ == "__main__":
    main()
