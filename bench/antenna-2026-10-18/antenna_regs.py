"""Register-level antenna probe, run ON the Pi with the daemon backend STOPPED.

Drives both antenna servos (ids 17 right, 18 left) through an antiphase
sinusoid around where each sits now, and every step reads position, current
(mA), PWM (raw, +-885 = 100%) and comms errors, plus hardware error and torque
state on the left. Writes nothing to EEPROM; torque is RAM and is turned off at
the end so the daemon's start re-initialises it.
"""
import math, sys, time
from rustypot import Xl330PyController
from reachy_mini.daemon.utils import find_serial_port

DUR = float(sys.argv[1]) if len(sys.argv) > 1 else 40.0
IDS = {"right": 17, "left": 18}
ports = find_serial_port(wireless_version=True)
port = ports[0]
c = Xl330PyController(port, 1_000_000, 0.02)
print("port", port)


def r(fn, i):
    try:
        return getattr(c, fn)(i)[0]
    except Exception as e:
        return f"ERR {type(e).__name__}: {e}"


SNAP = ("hardware_error_status", "torque_enable", "present_input_voltage", "present_temperature",
        "current_limit", "pwm_limit", "goal_current", "goal_pwm", "present_position",
        "present_current", "present_pwm", "shutdown", "operating_mode")
for n, i in IDS.items():
    print("before", n, i, "ping", c.ping(i), {k: r("read_" + k, i) for k in SNAP if hasattr(c, "read_" + k)})

p0 = {n: c.read_present_position(i)[0] for n, i in IDS.items()}
for n, i in IDS.items():
    c.write_goal_position(i, p0[n])
    c.write_torque_enable(i, True)
A, f, dt = math.radians(25), 0.4, 0.04
for k in range(76):
    for n, i in IDS.items():
        c.write_goal_position(i, p0[n] * (1 - k / 75))
    time.sleep(0.04)
time.sleep(0.3)
rows, errs = [], {"right": [], "left": []}
t0 = time.time()
nxt = t0
step = 0
while True:
    t = time.time() - t0
    if t > DUR:
        break
    s = A * math.sin(2 * math.pi * f * t)
    row = {"t": t}
    for n, i in IDS.items():
        ctr = 0.0
        g = ctr + (s if n == "right" else -s)
        try:
            c.write_goal_position(i, g)
            cur, pw = c.read_present_current(i)[0], c.read_present_pwm(i)[0]
            cur = cur - 65536 if cur >= 32768 else cur
            pw = pw - 65536 if pw >= 32768 else pw
            row[n] = (g, c.read_present_position(i)[0], cur, pw)
        except Exception as e:
            errs[n].append((round(t, 2), type(e).__name__))
            row[n] = None
    if step % 5 == 0:
        row["left_hw"] = r("read_hardware_error_status", 18)
        row["left_tq"] = r("read_torque_enable", 18)
        row["left_v"] = r("read_present_input_voltage", 18)
    rows.append(row)
    step += 1
    nxt += dt
    time.sleep(max(0.0, nxt - time.time()))

for k in range(76):
    for n, i in IDS.items():
        try:
            c.write_goal_position(i, p0[n] * k / 75)
        except Exception:
            pass
    time.sleep(0.04)
time.sleep(0.8)
for n, i in IDS.items():
    print("after", n, i, "ping", c.ping(i), {k: r("read_" + k, i) for k in SNAP if hasattr(c, "read_" + k)})
    try:
        c.write_torque_enable(i, False)
    except Exception as e:
        print("torque off failed", n, e)

TICK = 2 * math.pi / 4096
med = lambda v: sorted(v)[len(v) // 2] if v else None
print("steps", len(rows), "comm_errors", {k: (len(v), v[:10]) for k, v in errs.items()})
hw = sorted({str(x.get("left_hw")) for x in rows if "left_hw" in x})
tq = sorted({str(x.get("left_tq")) for x in rows if "left_tq" in x})
vv = [x["left_v"] for x in rows if isinstance(x.get("left_v"), (int, float))]
print("left hw_error values", hw, "torque values", tq, "voltage min/max", (min(vv), max(vv)) if vv else None)
for n in IDS:
    ok = [x for x in rows if x.get(n)]
    # moving vs stalled: stalled = |goal - present| > 8 deg
    stall = [x[n] for x in ok if abs(x[n][0] - x[n][1]) > math.radians(8)]
    track = [x[n] for x in ok if abs(x[n][0] - x[n][1]) <= math.radians(3)]
    pos = [x[n][1] for x in ok]
    print(n, "range_deg", round(math.degrees(max(pos) - min(pos)), 1),
          "stalled_steps", len(stall), "of", len(ok),
          "| tracking: med|I| mA", med([abs(v[2]) for v in track]), "med|pwm|", med([abs(v[3]) for v in track]),
          "| stalled: med|I| mA", med([abs(v[2]) for v in stall]), "max|I|", max([abs(v[2]) for v in stall], default=None),
          "med|pwm|", med([abs(v[3]) for v in stall]), "max|pwm|", max([abs(v[3]) for v in stall], default=None))
# timeline of left stalls
runs, cur = [], None
for x in rows:
    v = x.get("left")
    st = v is not None and abs(v[0] - v[1]) > math.radians(8)
    if st and cur is None:
        cur = [x["t"], x["t"], []]
    if st:
        cur[1] = x["t"]
        cur[2].append(v)
    if not st and cur is not None:
        runs.append(cur)
        cur = None
if cur:
    runs.append(cur)
for a, b, vs in runs[:15]:
    print(f"left stall t={a:5.2f}-{b:5.2f}s ({b - a:4.2f}s) at {math.degrees(vs[0][1]):7.2f} deg  "
          f"err up to {max(abs(math.degrees(v[0] - v[1])) for v in vs):5.1f} deg  I(mA) {sorted({v[2] for v in vs})[:6]}  pwm {sorted({v[3] for v in vs})[:6]}..{max(v[3] for v in vs)}")
