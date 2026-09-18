#!/usr/bin/env python3
"""Task 43 Part D.2: read the night from the ledger, not by polling.

WHY THIS EXISTS AS A SCRIPT. The decay constant must be measured from the
`body.rest` rows, which are written ON the watcher's own 20 s tick. It must NOT
be measured by polling `/health`: that field advances only on the tick, so a
poll on any interval that is not a multiple of 20 s reads a value up to 20 s
stale and inflates the apparent tau by (poll / 20). On 2026-09-18 a 25 s poll
gave 2290 s against a true 1800 s and nearly became a bug report against a
working night multiplier.

Reads only. Opens the ledger read-only.
"""
import json, math, sqlite3, sys, datetime

DB = "/home/ryan/.local/share/hexapod/hexapod.db"

def rows(con, since):
    q = """SELECT ts, json FROM ledger
           WHERE json_extract(json,'$.event')='body.rest' AND ts >= ?
           ORDER BY id"""
    for ts, js in con.execute(q, (since,)):
        d = json.loads(js)
        d["ts"] = ts
        yield d

def tstamp(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))

def main(since):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rs = list(rows(con, since))
    if not rs:
        print(f"no body.rest rows since {since}")
        print("  A producer that emits nothing is indistinguishable from a quiet "
              "room -- check /health.body.rest_watch for running/ticks/errors "
              "before concluding the robot never slept.")
        return 1

    print(f"{len(rs)} body.rest rows since {since}\n")
    print(f"{'ts':26} {'reason':8} {'w':>7} {'depth':>6} {'rest':>5} {'tau_s':>7} {'sent':>5}")
    for d in rs:
        print(f"{d['ts']:26} {d.get('reason',''):8} {d.get('w',0):7.4f} "
              f"{d.get('depth',0):6.2f} {str(d.get('resting')):>5} "
              f"{d.get('tau_s',0):7.0f} {str(d.get('sent')):>5}")

    # --- the decay curve, measured per consecutive cadence pair
    print("\nMEASURED tau per consecutive pair (against the tau_s the row carries):")
    print(f"{'window':44} {'dt_s':>6} {'tau_meas':>9} {'tau_row':>8} {'ratio':>6}")
    bad = 0
    for a, b in zip(rs, rs[1:]):
        wa, wb = a.get("w"), b.get("w")
        if not wa or not wb or wb >= wa:
            continue                      # a wake, a stir, or no decay: not a decay pair
        dt = (tstamp(b["ts"]) - tstamp(a["ts"])).total_seconds()
        tau = dt / math.log(wa / wb)
        row = b.get("tau_s") or 0
        ratio = tau / row if row else float("nan")
        # A window that STRADDLES a quiet-hours boundary decays partly at the
        # old tau and is reported with the new one, so the ratio lands near
        # old/new (0.5 going into the day, 2.0 going into the night). That is
        # the multiplier working, not a fault -- verified 2026-09-18, where the
        # 07:55->08:00 window predicted 1859 s against 1864 s measured, 99.7 %.
        straddle = (a.get("tau_s") or 0) != row
        flag = ""
        if not (0.9 <= ratio <= 1.1):
            flag = "   <-- BOUNDARY (expected)" if straddle else "   <-- OFF"
            if not straddle:
                bad += 1
        print(f"{a['ts'][11:19]} -> {b['ts'][11:19]:>32} {dt:6.0f} "
              f"{tau:9.0f} {row:8.0f} {ratio:6.3f}{flag}")

    # --- the events that matter
    print("\nEVENTS:")
    prev = None
    for d in rs:
        r = d.get("resting")
        if prev is not None and r != prev:
            print(f"  {d['ts']}  resting {prev} -> {r}   (reason {d.get('reason')}, w {d.get('w')})")
        prev = r
    taus = sorted({d.get("tau_s") for d in rs if d.get("tau_s")})
    print(f"  tau_s values seen: {taus}"
          f"{'   <-- quiet-hours multiplier observed' if len(taus) > 1 else ''}")
    modes = sorted({d.get("mode") for d in rs if d.get("mode")})
    print(f"  gate modes seen:   {modes}")

    print(f"\n{bad} decay pair(s) outside +/-10 % of the tau the row itself carries."
          if bad else "\nEvery decay pair agrees with the row's own tau_s within 10 %.")
    return 0

if __name__ == "__main__":
    since = sys.argv[1] if len(sys.argv) > 1 else "2026-09-18T07:30:00Z"
    sys.exit(main(since))
