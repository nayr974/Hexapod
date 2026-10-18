"""Rest-then-move antenna probe, run ON the Pi with the daemon backend STOPPED.

Freezes so far start after the antenna has rested, so each cycle: hold still,
then move to a new angle with a short smooth ramp, and check it arrived. On a
miss (error > 4 deg 1 s after the ramp) it logs the left servo every 0.1 s for
up to 15 s: position, PWM, current, velocity, torque, hardware error, voltage.
Signatures: PWM high + current ~0 -> open circuit (motor dead spot / broken
lead); PWM high + current high -> mechanical bind; torque off -> the servo
reset (power blip); read errors -> lost bus contact. Right antenna = control.
"""
import math, sys, time
from rustypot import Xl330PyController
from reachy_mini.daemon.utils import find_serial_port

c = Xl330PyController(find_serial_port(wireless_version=True)[0], 1_000_000, 0.02)
IDS = {"right": 17, "left": 18}
D = math.radians
s16 = lambda v: v - 65536 if v >= 32768 else v


def r(fn, i):
    try:
        return getattr(c, fn)(i)[0]
    except Exception as e:
        return f"ERR {type(e).__name__}"


SNAP = ("hardware_error_status", "torque_enable", "present_input_voltage", "present_temperature",
        "position_p_gain", "position_i_gain", "position_d_gain", "goal_current", "pwm_limit", "operating_mode")
for n, i in IDS.items():
    print("before", n, {k: r("read_" + k, i) for k in SNAP if hasattr(c, "read_" + k)})

p0 = {n: c.read_present_position(i)[0] for n, i in IDS.items()}
for n, i in IDS.items():
    c.write_goal_position(i, p0[n])
    c.write_torque_enable(i, True)
# ramp both to 0 (straight up)
for k in range(76):
    for n, i in IDS.items():
        c.write_goal_position(i, p0[n] * (1 - k / 75))
    time.sleep(0.04)
time.sleep(1.0)

TARGETS = [20, -20, 5, -30, 30, 0, -10, 25, -25, 10, -5, 35, -35, 15, -15, 0, 30, -30, 8, -8,
           22, -22, 0, 28, -28, 12, -12, 33, -33, 0]
REST = [3.0, 1.0, 5.0, 2.0, 4.0]
cur = {"right": 0.0, "left": 0.0}
misses, t_start = [], time.time()
errs = {"right": 0, "left": 0}


def read_left():
    try:
        return (c.read_present_position(18)[0], s16(c.read_present_pwm(18)[0]), s16(c.read_present_current(18)[0]),
                s16(c.read_present_velocity(18)[0]), c.read_torque_enable(18)[0], c.read_hardware_error_status(18)[0],
                c.read_present_input_voltage(18)[0])
    except Exception as e:
        errs["left"] += 1
        return ("ERR", type(e).__name__)


for cyc, tgt_deg in enumerate(TARGETS):
    time.sleep(REST[cyc % len(REST)])          # rest: where freezes have started
    tgt = {"left": D(tgt_deg), "right": D(-tgt_deg)}
    for k in range(1, 13):                      # ~0.5 s smooth ramp
        a = (1 - math.cos(math.pi * k / 12)) / 2
        for n, i in IDS.items():
            try:
                c.write_goal_position(i, cur[n] + (tgt[n] - cur[n]) * a)
            except Exception:
                errs[n] += 1
        time.sleep(0.04)
    cur = dict(tgt)
    time.sleep(1.0)
    pres = {}
    for n, i in IDS.items():
        try:
            pres[n] = c.read_present_position(i)[0]
        except Exception:
            errs[n] += 1
            pres[n] = None
    miss = {n: pres[n] is None or abs(pres[n] - tgt[n]) > D(4) for n in IDS}
    tag = " ".join(f"{n}={'MISS' if miss[n] else 'ok'}({math.degrees(pres[n]) if pres[n] is not None else None:.1f})" for n in IDS)
    print(f"t={time.time() - t_start:6.1f}s cycle {cyc:2d} target L={tgt_deg:+4d} {tag}")
    if miss["left"]:
        t0 = time.time()
        log = []
        while time.time() - t0 < 15:
            v = read_left()
            log.append((round(time.time() - t0, 1),) + tuple(v))
            if v[0] != "ERR" and abs(v[0] - tgt["left"]) < D(4):
                break
            time.sleep(0.1)
        released = log[-1][1] != "ERR" and abs(log[-1][1] - tgt["left"]) < D(4)
        misses.append((cyc, tgt_deg, released, log[-1][0]))
        print(f"   LEFT FREEZE: {'released by itself after ' + str(log[-1][0]) + ' s' if released else 'still frozen after 15 s'}")
        print("   (s, pos_deg, pwm, mA, vel, torque, hw_err, volt) samples:")
        for row in log[:3] + log[3:-3:10] + log[-3:]:
            if row[1] == "ERR":
                print("    ", row)
            else:
                print(f"     {row[0]:5.1f} {math.degrees(row[1]):7.2f} {row[2]:5d} {row[3]:5d} {row[4]:5d} {row[5]!s:5} {row[6]:3d} {row[7]:3d}")

# park back at sleep pose, torque off
for k in range(1, 76):
    for n, i in IDS.items():
        try:
            c.write_goal_position(i, cur[n] + (p0[n] - cur[n]) * k / 75)
        except Exception:
            pass
    time.sleep(0.04)
time.sleep(0.8)
for n, i in IDS.items():
    print("after", n, {k: r("read_" + k, i) for k in SNAP[:4]})
    try:
        c.write_torque_enable(i, False)
    except Exception:
        pass
print("cycles", len(TARGETS), "left freezes", misses, "read/write errors", errs)
