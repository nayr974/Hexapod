#!/usr/bin/env python3
"""Per-clip abort analysis: what work remained on Tier B at the abort instant.

Reads sockdetail.tsv (5 Hz per-socket) and a windows file of
  k,clip_port,clip_send,abort_instant
lines (gx10-1's clock; this box's line pairs to a SEND, +/-12 ms).

The question is NOT "had the engine begun responding" -- with a 1.0 s lead that
is true by construction. It is how much work REMAINED at the abort:

  * time from clip send to the first CONTENT DELTA -- the cache gate. Under
    ~300 ms means the clip was served, not computed; ~600 ms is gx10-1's
    measured cold figure.

    NOT the first byte on the wire. CORRECTED 2026-09-19T21:33Z after this
    tool's first use nearly failed a valid arm: `bytes_sent` goes to exactly
    149 -- the HTTP RESPONSE HEADERS -- and then SITS there for two or three
    200 ms samples, with `lastsnd` climbing to prove nothing is being sent,
    before the body starts. Counting the header put arm (7)'s ten clips at a
    median of 0.180 s, "cache-served", when their real first delta was
    0.671 s, cold, matching gx10-1's 0.617 s.

    The trap has a second face, found the same evening: the TTS probe that was
    supposed to demonstrate the mechanism had it too. It read r.read(65536) and
    stamped the clock when that returned, so its "+1.556 s first PCM byte" was
    time to the first 64 KB. Measured with read1(1) the true first byte is
    +0.551 s. gx10-1's bench carried the identical defect at the identical
    buffer size, which is why the two agreed -- two instruments sharing one bug,
    not two instruments corroborating. Stamp on read1, never on read(n).

    So the first delta is the first sample whose bytes_sent EXCEEDS the
    header plateau -- computed as the first observed nonzero value, not
    hardcoded to 149, because the header size is per-response.
  * was bytes_sent STILL GROWING across the abort instant.
  * total response bytes against a completed cold description.
  * did the engine keep sending AFTER the abort -- `lastsnd` and bytes_sent
    growth, NOT `lastrcv`, which reports the clip UPLOAD (bytes the engine
    received) and answers the opposite question.

Resolution: 5 Hz = 200 ms. Nothing under ~200 ms is resolvable; a first byte at
617 ms against a 1,000 ms abort is comfortably inside it.
"""
import csv, sys, datetime, argparse

def ep(t):
    ts = t.rstrip("Z")
    d, tm = ts.split("T") if "T" in ts else ("2026-09-19", ts)
    h, m, s = tm.split(":")
    b = datetime.datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
    return b.timestamp() + int(h) * 3600 + int(m) * 60 + float(s)

ap = argparse.ArgumentParser()
ap.add_argument("sockdetail"); ap.add_argument("windows")
ap.add_argument("--date", default="2026-09-19")
a = ap.parse_args()

rows = [r for r in csv.DictReader(open(a.sockdetail), delimiter="\t") if r["state"] == "est"]
for r in rows:
    r["_t"] = ep(r["utc"])
    r["_peerport"] = r["peer"].rsplit(":", 1)[-1] if r.get("peer", "-") not in ("-", "?") else None

have_ports = any(r["_peerport"] for r in rows)
print("join key: %s\n" % ("CLIP PORT" if have_ports else "TIME ONLY (peer port absent -- weaker join)"))

W = []
for ln in open(a.windows):
    ln = ln.strip()
    if not ln or ln.startswith("#"): continue
    p = [x.strip() for x in ln.replace(",", " ").split()]
    W.append((p[0], p[1], ep(a.date + "T" + p[2]), ep(a.date + "T" + p[3])))

print("%-3s %-7s %9s %10s %10s %9s %9s  %s" % (
    "k", "port", "1st delta", "tx@abort", "tx final", "grew?", "after", "verdict"))
print("-" * 92)
for k, port, cs, ab in W:
    if have_ports:
        mine = [r for r in rows if r["_peerport"] == port]
    else:
        mine = [r for r in rows if cs - 0.3 <= r["_t"] <= ab + 3.0]
    if not mine:
        print("%-3s %-7s   NO SOCKET SAMPLES -- clip not observed" % (k, port)); continue
    tx = [(r["_t"], int(r["bytes_sent"]) if r["bytes_sent"] else 0, r["lastsnd"]) for r in mine]
    # the header plateau: the first nonzero bytes_sent. The first CONTENT delta
    # is the first sample that exceeds it. See the docstring -- counting the
    # header instead reads ~0.18 s and calls a cold arm cache-served.
    hdr = next((v for _, v, _ in tx if v > 0), 0)
    firstb = next((t for t, v, _ in tx if v > hdr), None)
    ttfb = (firstb - cs) if firstb else None
    hdr_t = next((t for t, v, _ in tx if v > 0), None)
    before = [v for t, v, _ in tx if t <= ab]
    after = [(t, v, l) for t, v, l in tx if t > ab]
    tx_at = before[-1] if before else 0
    tx_fin = tx[-1][1]
    grew = "yes" if after and after[-1][1] > tx_at else ("no" if after else "n/a")
    aft = "%d smpl" % len(after) if after else "none"
    if ttfb is None:            v = "HEADERS ONLY, no content delta observed"
    elif ttfb < 0.300:          v = "CACHE-SERVED (ttfb < 300 ms) -- arm invalid for this clip"
    elif after and after[-1][1] > tx_at: v = "COLD, engine KEPT SENDING past the abort"
    elif after:                 v = "COLD, engine stopped at the abort"
    else:                       v = "COLD, socket gone by next sample"
    print("%-3s %-7s %9s %10d %10d %9s %9s  %s" % (
        k, port, ("%.3f s" % ttfb) if ttfb else "-", tx_at, tx_fin, grew, aft, v))
