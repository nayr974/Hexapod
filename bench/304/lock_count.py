#!/usr/bin/env python3
"""Task 304 step 3: count the whole-synthesis `_model_lock` wait over the TTS log.

The question it is READ FOR: over a stated window of
`~/.local/state/hexapod/log/tts-qwen3-vc.log`, how many requests waited more
than 10 ms for `openai_server._model_lock`, how long they waited, and who held
it -- as a count WITH ITS DENOMINATOR.

The population is ALL REQUESTS. Ryan's turns are NOT separable on this box: the
log carries rid, voice, chars and speed and NO reply, turn or session id (brief
304 step 3 says so, and a field census over the file confirms it), so no filter
for his turns exists here and none is claimed.

The holder of the lock for a waiter is read from the rid sequence: walking the
log in order, the rid that acquired the lock most recently before the waiter
acquired it is the holder. Whether that holder was a clause of the SAME reply or
a PREVIOUS one is NOT a fact this log holds -- there is no reply id. The gap
between the two requests' `tts.accepted` stamps is printed as a PROXY, labelled
as one.

Usage: lock_count.py <logfile> <since-ISO> [until-ISO]
Prints the unbounded (all-time) count beside the windowed one, so a zero in the
window is read against a base rate.
"""
import re, sys, statistics as st

ACC = re.compile(r'tts\.accepted rid=(\w+) at=(\S+)')
LCK = re.compile(r'tts\.lock_acquired rid=(\w+) at=(\S+) lock_wait_ms=(\S+) since_accept_ms=(\S+)')
FIN = re.compile(r'tts\.finished rid=(\w+) at=(\S+)')

def main():
    path, since = sys.argv[1], sys.argv[2]
    until = sys.argv[3] if len(sys.argv) > 3 else "9999"
    accepted, acquires, finished = {}, [], {}
    for line in open(path, errors="replace"):
        m = ACC.search(line)
        if m: accepted[m.group(1)] = m.group(2); continue
        m = LCK.search(line)
        if m:
            acquires.append((m.group(2), m.group(1), float(m.group(3)), float(m.group(4)))); continue
        m = FIN.search(line)
        if m: finished[m.group(1)] = m.group(2)
    acquires.sort(key=lambda r: r[0])

    all_n = len(acquires)
    all_over = sum(1 for a in acquires if a[2] > 10.0)
    win = [a for a in acquires if since <= a[0] < until]
    # holder = previous acquirer in the rid sequence
    idx = {id(a): i for i, a in enumerate(acquires)}
    over = [a for a in win if a[2] > 10.0]

    print(f"log                : {path}")
    print(f"window             : {since} <= at < {until}")
    print(f"ALL-TIME denominator (every tts.lock_acquired in the file): {all_n}")
    print(f"ALL-TIME waits >10 ms                                    : {all_over}")
    print(f"log's first/last lock_acquired: {acquires[0][0]} .. {acquires[-1][0]}")
    print(f"WINDOW denominator (requests)                            : {len(win)}")
    print(f"WINDOW waits >10 ms                                      : {len(over)}"
          + (f"  ({100.0*len(over)/len(win):.2f}% of {len(win)})" if win else "  (EMPTY WINDOW)"))
    if win:
        ws = sorted(a[2] for a in win)
        print(f"WINDOW all waits ms: median {st.median(ws):.3f}  p95 {ws[int(.95*(len(ws)-1))]:.3f}  max {max(ws):.3f}")
    if over:
        ov = sorted(a[2] for a in over)
        print(f"WAITERS >10 ms  ms : median {st.median(ov):.1f}  max {max(ov):.1f}  "
              f"total {sum(ov)/1000:.2f} s")
        print(f"  deciles of the waiters: {[round(x,1) for x in ov]}" if len(ov) <= 20 else
              f"  waiter quantiles: p50 {st.median(ov):.1f} p90 {ov[int(.9*(len(ov)-1))]:.1f} max {max(ov):.1f}")
        print("  holder by rid sequence (PROXY for same-reply: gap between the two tts.accepted stamps):")
        import datetime as dt
        def t(s):
            return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=dt.timezone.utc)
        gaps = []
        for a in over:
            i = idx[id(a)]
            if i == 0: continue
            h = acquires[i-1]
            wa, ha = accepted.get(a[1]), accepted.get(h[1])
            if wa and ha:
                gaps.append(((t(wa) - t(ha)).total_seconds(), a[1], h[1], a[2]))
        gaps.sort()
        near = [g for g in gaps if g[0] <= 2.0]
        print(f"    waiters whose holder was accepted <=2.0 s earlier : {len(near)} of {len(gaps)}")
        print(f"    waiters whose holder was accepted  >2.0 s earlier : {len(gaps)-len(near)} of {len(gaps)}")
        print(f"    accept-gap seconds, min/median/max: "
              f"{gaps[0][0]:.2f} / {st.median([g[0] for g in gaps]):.2f} / {gaps[-1][0]:.2f}")


# ---------------------------------------------------------------------------
# Appended for the caution in brief 304: "a wait of 0 on a request that never
# contended is not evidence the lock is cheap." The population that answers
# "how expensive is the whole-synthesis lock" is the CONTENDED requests -- the
# ones accepted while another rid still held the lock -- not all requests.
# A request is contended when its tts.accepted stamp falls before the previous
# holder's tts.finished stamp. Run as: lock_count.py <log> <since> --contended
# ---------------------------------------------------------------------------
def contended():
    import datetime as dt, statistics as st
    path, since = sys.argv[1], sys.argv[2]
    until = "9999"
    accepted, acquires, finished = {}, [], {}
    for line in open(path, errors="replace"):
        m = ACC.search(line)
        if m: accepted[m.group(1)] = m.group(2); continue
        m = LCK.search(line)
        if m:
            acquires.append((m.group(2), m.group(1), float(m.group(3)))); continue
        m = FIN.search(line)
        if m: finished[m.group(1)] = m.group(2)
    acquires.sort(key=lambda r: r[0])
    def t(s):
        return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=dt.timezone.utc)
    rows = []
    for i, a in enumerate(acquires):
        if not (since <= a[0] < until): continue
        if i == 0: continue
        h = acquires[i-1]
        wa, hf = accepted.get(a[1]), finished.get(h[1])
        if not (wa and hf): continue
        rows.append((t(wa) < t(hf), a[2], a[1], h[1],
                     (t(hf) - t(wa)).total_seconds()))
    con = [r for r in rows if r[0]]
    free = [r for r in rows if not r[0]]
    print(f"window             : {since} onward")
    print(f"requests with a readable predecessor        : {len(rows)}")
    print(f"  CONTENDED (accepted before holder finished): {len(con)}"
          + (f"  ({100.0*len(con)/len(rows):.2f}%)" if rows else ""))
    print(f"  UNCONTENDED (lock was free on arrival)     : {len(free)}")
    if con:
        cw = sorted(r[1] for r in con)
        print(f"  CONTENDED lock_wait_ms: median {st.median(cw):.1f}  max {max(cw):.1f}  "
              f">10 ms on {sum(1 for x in cw if x > 10)} of {len(cw)}")
        print(f"  CONTENDED overlap s (holder's remaining synthesis at arrival): "
              f"median {st.median([r[4] for r in con]):.2f}  max {max(r[4] for r in con):.2f}")
    if free:
        fw = sorted(r[1] for r in free)
        print(f"  UNCONTENDED lock_wait_ms: median {st.median(fw):.3f}  max {max(fw):.3f}"
              f"  >10 ms on {sum(1 for x in fw if x > 10)} of {len(fw)}")


if __name__ == "__main__":
    if "--contended" in sys.argv:
        contended()
    else:
        main()
