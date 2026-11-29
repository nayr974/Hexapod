"""Task 139.3's mutation audit: told_silent on the initiate path.

`bench/139/mutate_139_2.py`'s shape: anchors asserted exactly 1, the baseline green before
each mutant, the `.pyc` dropped and the mtime pushed forward.

**THE MUTANT THAT MATTERS IS THE CLOCK ONE.** Ageing the stamp against the monotonic clock
instead of the wall is green in every offline test built on a frozen clock and makes the
damper SILENTLY NOT EXIST in the field, on the box where somebody actually says "not now".
It is first in the list for that reason.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"moment": pathlib.Path("brain/src/brain/social/moment.py")}
SNAP = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mutate1393")
SNAP.mkdir(parents=True, exist_ok=True)
OK = {k: f.read_text() for k, f in F.items()}
for k, text in OK.items():
    (SNAP / f"{k}.j").write_text(text)

TS = "tests/rules/test_social_told_silent.py"
TP = "tests/rules/test_social_pressure.py"

SEQ = "test_a_person_who_said_NOT_NOW_damps_EVERY_initiate_and_the_robot_recovers"
WALL = "test_the_STAMP_IS_AGED_AGAINST_THE_WALL_CLOCK_and_a_monotonic_read_would_be_silent"
MEMO = "test_the_READ_IS_MEMOISED_PER_TICK_not_per_candidate"
FLOOR = "test_the_FLOOR_drops_the_damper_rather_than_leaving_a_crumb"
MISSING = "test_a_MISSING_or_UNREADABLE_stamp_is_no_damper_rather_than_a_crash"
SET = "test_EVERY_DAMPER_the_gate_applies_STARTS_ABOVE_the_steady_state"
BLAME = "test_TOLD_SILENT_TAKES_THE_BLAME_even_beside_another_damper"
RAISING = "test_A_RAISING_READ_IS_NO_DAMPER_rather_than_a_full_one"


def write(f: pathlib.Path, text: str) -> None:
    f.write_text(text)
    cache = f.parent / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob(f"{f.stem}.*.pyc"):
            pyc.unlink()
    stamp = time.time() + 2.0
    os.utime(f, (stamp, stamp))


def run(tf, test):
    return subprocess.run([".venv/bin/python", "-m", "pytest", f"{tf}::{test}",
                           "-p", "no:warnings", "-q"], capture_output=True, text=True)


#: TWO MUTANTS ARE NAMED EQUIVALENT AND LEFT OUT.
#:
#: 1. `route_engine.load(self._store, self._wall())` -> `...self._clock()`. `load` only uses
#:    its `now` to mint a `cold_start`, and `cold_start` sets `told_silent_at: None` at every
#:    clock (`route.py:355-376`), so no input reaches the difference for THIS reader -- and
#:    `load` writes nothing, so a wrongly-stamped cold start cannot persist either. The wall
#:    clock is passed anyway because it is the right domain for whatever reads that state
#:    next, which is a reason the audit cannot test.
#: 2. `float(stamp) > 0.0` -> `float(stamp) >= 0.0`.
#: A stamp of exactly 0.0 is the epoch, which no clock on this box produces and which route's
#: own `cold_start` never writes; the guard is there so a zeroed field reads as absent, and
#: no input reaches the difference.
M = [
 ("THE CLOCK DOMAIN: the stamp aged against the MONOTONIC clock, so the damper is silent "
  "in the field and green offline", "moment",
  "                age = max(0.0, self._wall() - float(stamp))",
  "                age = max(0.0, self._clock() - float(stamp))",
  TS, WALL),
 ("told_silent is not applied at all, which is the pre-139.3 gate", "moment",
  "        told = self._told_silent_damper(now)\n        if told > 0.0:",
  "        told = self._told_silent_damper(now)\n        if False:",
  TS, SEQ),
 ("the damper is applied but takes no blame, so a census reads the wrong rule", "moment",
  '            why = "told_silent"',
  '            why = why or "told_silent"',
  TS, BLAME),
 ("a read failure becomes the FULL damper rather than none, so a broken store silences "
  "the robot", "moment",
  '            log.warning("gate: told_silent could not be read", exc_info=True)\n'
  "            value = 0.0",
  '            log.warning("gate: told_silent could not be read", exc_info=True)\n'
  "            value = gate_math.W_TOLD_SILENT",
  TS, RAISING),
 ("route's FLOOR is dropped, so a decayed told_silent leaves a crumb for ever", "moment",
  "                value = scaled if scaled >= gate_math.TOLD_SILENT_FLOOR else 0.0",
  "                value = scaled",
  TS, FLOOR),
 ("the half-life becomes the PRESSURE half-life, so the damper decays twice as fast",
  "moment",
  "                    gate_math.TOLD_SILENT_HL_S, age)",
  "                    300.0, age)",
  TS, SEQ),
 ("the memo is keyed on nothing, so a later tick serves an older answer", "moment",
  "        if cached is not None and cached[0] == now:",
  "        if cached is not None:",
  TS, MEMO),
 ("the memo is dropped, so 207 candidates are 207 state reads", "moment",
  "        self._told_silent_cache = (now, value)",
  "        self._told_silent_cache = None",
  TS, MEMO),
 ("the damper's magnitude is halved from the mind loop's spelling", "moment",
  "                scaled = gate_math.W_TOLD_SILENT * gate_math.half_life_scale(",
  "                scaled = 13.0 * gate_math.half_life_scale(",
  #: THE SEQUENCE TEST, not the damper-SET test: the set test reads the CONSTANTS and so
  #: cannot see the gate hard-coding a different number. The audit found it alive there.
  TS, SEQ),
]

bad = [(n, w, OK[w].count(a)) for n, w, a, _b, _tf, _t in M if OK[w].count(a) != 1]
if bad:
    for name, which, n in bad:
        print(f"ANCHOR  {name}: {n} matches in {which} (must be exactly 1)")
    sys.exit(2)

holes = 0
for name, which, a, b, tf, test in M:
    r0 = run(tf, test)
    if r0.returncode != 0:
        print(f"BASELINE RED for {test}\n" +
              "\n".join(ln for ln in r0.stdout.splitlines()
                        if ln.startswith(("FAILED ", "ERROR "))))
        sys.exit(2)
    write(F[which], OK[which].replace(a, b, 1))
    r = run(tf, test)
    write(F[which], OK[which])
    print(("HOLE    " if r.returncode == 0 else "caught  ") + name)
    holes += r.returncode == 0

for k, f in F.items():
    write(f, OK[k])
    assert f.read_text() == (SNAP / f"{k}.j").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s)")
sys.exit(1 if holes else 0)
