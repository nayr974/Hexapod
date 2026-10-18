"""Antenna tracking probe, run ON the Pi against the daemon at 127.0.0.1:8000.

Usage: python3 -u - <mode> <seconds>   (mode: sweep | wiggle)
Commands both antennas through an antiphase sinusoid via /api/move/set_target,
reads present positions every step, and reports per antenna: range, distinct
encoder ticks, lag and tracking error, and STUCK episodes (measured position
inside 2 ticks for >= 0.5 s while the command moved > 5 deg). Index 0 is the
SDK's right antenna, index 1 its left (the robot's own left and right).
"""
import json, math, sys, time, urllib.request

B = "http://127.0.0.1:8000"
TICK = 2 * math.pi / 4096
NAMES = ("idx0 SDK-right", "idx1 SDK-left")


def get(p):
    with urllib.request.urlopen(B + p, timeout=2) as r:
        return json.load(r)


def post(p, body):
    req = urllib.request.Request(B + p, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=2) as r:
        return r.read()


LAST_TARGET = [None]


def ant():
    d = get("/api/state/full?with_target_antenna_positions=true&with_antenna_positions=true&with_head_pose=false&with_body_yaw=false")
    LAST_TARGET[0] = d.get("target_antennas_position")
    a = d["antennas_position"]
    if isinstance(a, dict):
        a = a.get("antennas_position") or a.get("positions") or list(a.values())[0]
    return float(a[0]), float(a[1])


def loopstats():
    s = get("/api/daemon/status")["backend_status"]
    c = s["control_loop_stats"]
    return c["nb_error"], round(c["mean_control_loop_frequency"], 1), s.get("motor_control_mode"), s.get("error")


def deg(x):
    return math.degrees(x)


def analyse(rows, i):
    t = [r[0] for r in rows]
    c = [r[1 + i] for r in rows]
    m = [r[3 + i] for r in rows]
    out = {"cmd_range_deg": round(deg(max(c) - min(c)), 2),
           "meas_range_deg": round(deg(max(m) - min(m)), 2),
           "distinct_ticks": len({round(x / TICK) for x in m})}
    best = None
    for k in range(0, 16):
        e = [m[j] - c[j - k] for j in range(k, len(m))]
        rms = math.sqrt(sum(x * x for x in e) / len(e))
        if best is None or rms < best[1]:
            best = (k, rms, max(abs(x) for x in e))
    dt = (t[-1] - t[0]) / max(1, len(t) - 1)
    out.update(lag_ms=round(best[0] * dt * 1000), rms_err_deg=round(deg(best[1]), 2),
               max_err_deg=round(deg(best[2]), 2))
    stuck, j = [], 0
    while j < len(m):
        k = j
        while k + 1 < len(m) and abs(m[k + 1] - m[j]) < 2 * TICK:
            k += 1
        dur = t[k] - t[j]
        exc = deg(max(c[j:k + 1]) - min(c[j:k + 1]))
        if dur >= 0.5 and exc > 5:
            v = (c[min(j + 2, len(c) - 1)] - c[j])
            stuck.append((round(t[j], 2), round(dur, 2), round(exc, 1), round(deg(m[j]), 2),
                          round(deg(c[j]), 1), "rest" if j == 0 else ("rev" if abs(c[j]) > 0.8 * max(abs(x) for x in c) else "mid"),
                          len({x for x in m[j:k + 1]})))
        j = k + 1
    out["stuck_episodes"] = len(stuck)
    out["stuck_total_s"] = round(sum(s[1] for s in stuck), 2)
    out["stuck_list(t,dur_s,cmd_moved_deg,at_deg,cmd_deg_at_start,where,distinct_raw)"] = stuck[:20]
    return out


def main():
    mode, dur = sys.argv[1], float(sys.argv[2])
    amp, f, dt = math.radians(25), 0.4, 0.04
    print("start", time.strftime("%H:%M:%S", time.gmtime()), "Z mode", mode, "dur", dur, "loop", loopstats())
    post("/api/move/goto", {"antennas": [0.0, 0.0], "duration": 1.0})
    time.sleep(1.5)
    base, fails = [], 0
    t0 = time.time()
    while time.time() - t0 < 3:
        try:
            base.append(ant())
        except Exception:
            fails += 1
        time.sleep(dt)
    for i in (0, 1):
        v = [b[i] for b in base]
        print("hold-at-0", NAMES[i], "mean_deg", round(deg(sum(v) / len(v)), 2),
              "spread_deg", round(deg(max(v) - min(v)), 3), "ticks", len({round(x / TICK) for x in v}))
    e0 = loopstats()
    rows, t0 = [], time.time()
    nxt, sec, last = t0, 1, 0
    while True:
        t = time.time() - t0
        if t > dur:
            break
        cmd = amp * math.sin(2 * math.pi * f * t)
        try:
            post("/api/move/set_target", {"target_antennas": [cmd, -cmd]})
        except Exception:
            fails += 1
        try:
            a = ant()
            rows.append((t, cmd, -cmd, a[0], a[1]))
            if mode == "trace" and len(rows) % 5 == 1:
                tg = LAST_TARGET[0]
                print(f"t={t:5.2f} cmdL={deg(-cmd):6.1f} daemonTargetL={deg(tg[1]) if tg else None!s:>8.8} presL={deg(a[1]):6.2f} | cmdR={deg(cmd):6.1f} presR={deg(a[0]):6.2f}")
        except Exception:
            fails += 1
        if mode == "wiggle" and t >= sec:
            w = [r for r in rows[last:]]
            last = len(rows)
            rr = [round(deg(max(r[3 + i] for r in w) - min(r[3 + i] for r in w)), 1) if w else None for i in (0, 1)]
            print(f"t={sec:4d}s  range_last_1s idx0={rr[0]} idx1={rr[1]}  loop={loopstats()}  fails={fails}")
            sec += 1
        nxt += dt
        time.sleep(max(0.0, nxt - time.time()))
    e1 = loopstats()
    post("/api/move/goto", {"antennas": [0.0, 0.0], "duration": 1.0})
    print("samples", len(rows), "http_fails", fails, "loop_before", e0, "loop_after", e1)
    for i in (0, 1):
        print(NAMES[i], json.dumps(analyse(rows, i)))
    print("end", time.strftime("%H:%M:%S", time.gmtime()), "Z")


main()
