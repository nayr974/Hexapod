#!/usr/bin/env python3
"""291 step 2: per-request first-chunk latency and buffer underruns, from the
live TTS service's own timing lines.

The instrument is `run_server.py`'s `tts.timing` log (invariants, task 72 A.1):
one `tts.accepted` per request with `chars`, one `tts.chunk` per chunk with
`steps`, `decode_ms`, `audio_ms` and `since_accept_ms`, one `tts.finished`.
`steps` on idx=0 IS the voice's `chunk_size` for that request, so the arm a row
belongs to is read off the row and never assumed from the config file.

UNDERRUN IS THE CUMULATIVE BUFFER MINIMUM, not a per-chunk comparison
(invariants, "MEASURE THE BUFFER, NOT THE CHUNK"): per request, the minimum over
chunks k >= 1 of (audio delivered before k) minus (wall from the first chunk to
k). A request of one chunk has no k >= 1 and so no reading at all -- it is
counted separately and never as a zero.

Usage: chunk_read.py <logfile> [--since ISO] [--until ISO] [--steps N]
                     [--label L] [--json OUT]
Prints one summary line per arm plus the underrun rows. Short by design: this
read is taken before and after the change.
"""
import json
import re
import statistics as st
import sys

ACC = re.compile(r"tts\.accepted rid=(\w+) at=(\S+) voice=(\S+) chars=(\d+)")
CH = re.compile(r"tts\.chunk rid=(\w+) at=(\S+) idx=(\d+) steps=(\d+) "
                r"prefill_ms=([\d.]+) decode_ms=([\d.]+) pcm_bytes=(\d+) "
                r"audio_ms=([\d.]+) is_final=(\w+) since_accept_ms=([\d.]+)")


def rows(path):
    """One dict per request, in log order, keyed by the service's own rid."""
    req, order = {}, []
    for line in open(path, errors="replace"):
        m = ACC.search(line)
        if m:
            rid = m.group(1)
            if rid not in req:
                order.append(rid)
            req[rid] = {"rid": rid, "at": m.group(2), "voice": m.group(3),
                        "chars": int(m.group(4)), "chunks": []}
            continue
        m = CH.search(line)
        if m:
            r = req.get(m.group(1))
            if r is None:
                continue
            r["chunks"].append({"idx": int(m.group(3)), "steps": int(m.group(4)),
                                "decode_ms": float(m.group(6)),
                                "audio_ms": float(m.group(8)),
                                "since_accept_ms": float(m.group(10))})
    out = []
    for rid in order:
        r = req[rid]
        cs = r["chunks"]
        if not cs:
            continue
        r["steps"] = cs[0]["steps"]
        r["n_chunks"] = len(cs)
        r["first_chunk_ms"] = cs[0]["since_accept_ms"]
        r["audio_ms"] = round(sum(c["audio_ms"] for c in cs), 1)
        t0 = cs[0]["since_accept_ms"]
        worst = None
        for k in range(1, len(cs)):
            delivered = sum(c["audio_ms"] for c in cs[:k])
            v = delivered - (cs[k]["since_accept_ms"] - t0)
            worst = v if worst is None else min(worst, v)
        r["cumulative_min_ms"] = None if worst is None else round(worst, 1)
        r["slack_min_ms"] = (None if len(cs) < 2 else
                             round(min(sum(c["audio_ms"] for c in cs[:k])
                                       - cs[k]["decode_ms"]
                                       for k in range(1, len(cs))), 1))
        del r["chunks"]
        out.append(r)
    return out


def summarise(label, rs):
    n = len(rs)
    if not n:
        print(f"{label}: n=0 -- NO REQUESTS IN WINDOW (subject not observable)")
        return
    fb = [r["first_chunk_ms"] for r in rs]
    cm = [r["cumulative_min_ms"] for r in rs if r["cumulative_min_ms"] is not None]
    single = n - len(cm)
    under = [r for r in rs if r["cumulative_min_ms"] is not None
             and r["cumulative_min_ms"] < 0]
    steps = sorted({r["steps"] for r in rs})
    print(f"{label}: n={n} steps={steps} window {rs[0]['at']}..{rs[-1]['at']}")
    print(f"  chars p50 {st.median(r['chars'] for r in rs):.0f} "
          f"min {min(r['chars'] for r in rs)} max {max(r['chars'] for r in rs)}; "
          f"chunks p50 {st.median(r['n_chunks'] for r in rs):.0f}")
    print(f"  first_chunk_ms p50 {st.median(fb):.1f} min {min(fb):.1f} "
          f"max {max(fb):.1f}"
          + (f" p95 {sorted(fb)[max(0, round(0.95 * n) - 1)]:.1f}" if n >= 5 else ""))
    print(f"  cumulative_min_ms: measurable {len(cm)}/{n} "
          f"(single-chunk, no reading: {single})"
          + (f" p50 {st.median(cm):.1f} min {min(cm):.1f}" if cm else ""))
    print(f"  UNDERRUNS (cumulative_min < 0): {len(under)}/{len(cm)}")
    for r in under:
        print(f"    rid={r['rid']} at={r['at']} steps={r['steps']} "
              f"chars={r['chars']} cum_min={r['cumulative_min_ms']}")


def main():
    args = sys.argv[1:]
    path = args[0]
    opt = {}
    i = 1
    while i < len(args):
        opt[args[i].lstrip("-")] = args[i + 1]
        i += 2
    rs = rows(path)
    if "since" in opt:
        rs = [r for r in rs if r["at"] >= opt["since"]]
    if "until" in opt:
        rs = [r for r in rs if r["at"] <= opt["until"]]
    if "steps" in opt:
        rs = [r for r in rs if r["steps"] == int(opt["steps"])]
    summarise(opt.get("label", path), rs)
    if "json" in opt:
        with open(opt["json"], "w") as fh:
            json.dump(rs, fh, indent=1)
        print(f"  rows -> {opt['json']}")


if __name__ == "__main__":
    main()
