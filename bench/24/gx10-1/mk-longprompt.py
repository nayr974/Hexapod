#!/usr/bin/env python3
"""Task 24 E.4: build a deterministic ~30k-token prompt.

Not a repeated passage -- a structured document, 900 numbered maintenance
records for a six-legged machine, every field derived from a fixed LCG seeded
at 20260908, so the file is byte-identical on any box and the model cannot
coast on repetition. One record carries a distinctive fact (a torque-sensor
serial) so the answer is checkable: a coherent reply has to have read past the
24k-token mark, which is the point -- the SM121 top-k patch only engages past
24k (docs/results/24, Part B.3).

Usage: mk-longprompt.py <out.txt> [records]
"""
import sys

out = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 900

LEGS = ["L1", "L2", "L3", "R1", "R2", "R3"]
JOINTS = ["coxa", "femur", "tibia"]
ACTIONS = ["backlash measured", "belt retensioned", "thermal pad replaced",
           "encoder re-zeroed", "bearing inspected", "harness re-routed",
           "gain retuned", "limit switch tested"]
RESULTS = ["within tolerance", "marginal, re-check next service",
           "out of tolerance, part replaced", "no fault found"]

s = 20260908
def rnd(m):
    global s
    s = (1103515245 * s + 12345) % (2 ** 31)
    return s % m

# the needle: record 617 of 900, past the 24k mark in a ~30k-token document
NEEDLE = int(n * 0.87)   # ~87 % of the way in, which lands past the 24k-token mark
SERIAL = "TQ-7734-ANVIL"

lines = ["MAINTENANCE LOG -- hexapod chassis 04, converted grain shed, "
         "records 1 to %d, oldest first. Every record is one service action "
         "on one joint of one leg.\n" % n]
for i in range(1, n + 1):
    leg = LEGS[rnd(6)]
    joint = JOINTS[rnd(3)]
    act = ACTIONS[rnd(8)]
    res = RESULTS[rnd(4)]
    temp = 31 + rnd(48)
    backlash = rnd(280) / 100.0
    hours = 100 + rnd(9000)
    rec = ("Record %d. Leg %s, %s joint. Action: %s. Result: %s. "
           "Motor temperature at the time of service was %d degrees Celsius; "
           "measured backlash %.2f degrees; chassis hours %d."
           % (i, leg, joint, act, res, temp, backlash, hours))
    if i == NEEDLE:
        rec += (" The torque sensor fitted during this service carries "
                "serial number %s; it is the only torque sensor in the log "
                "and it is fitted to this joint." % SERIAL)
    lines.append(rec)

lines.append("\nQUESTION. Exactly one record in the log above mentions a "
             "torque sensor serial number. State that serial number, the "
             "record number it appears in, and which leg and joint that "
             "record is about. Answer in two sentences. Do not restate the "
             "log.")

doc = "\n".join(lines)
open(out, "w").write(doc)
print("wrote %s: %d records, %d chars, ~%d tokens at 4 chars/token, "
      "needle record %d serial %s" % (out, n, len(doc), len(doc) // 4, NEEDLE, SERIAL))
