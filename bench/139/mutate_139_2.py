"""Task 139.2's mutation audit: the pressure, and the three places it can go wrong quietly.

`bench/139/mutate_139_1.py`'s shape: anchors asserted exactly 1 (exit 2 otherwise), the
baseline green before each mutant, the `.pyc` dropped and the mtime pushed forward so a
same-length mutant written in the same second cannot run the previous compile.

The mutants worth naming are the SILENT ones. Three of them are the faults this task
actually made and fixed, which is the best evidence that a test can see them: a reader with
a side effect (the stamp deleted by a read, so nothing ever accrued), the accrual on the
wrong refusal, and a dropped stamp that makes every gap zero.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"moment": pathlib.Path("brain/src/brain/social/moment.py"),
     "candidates": pathlib.Path("mind/src/mind/candidates.py"),
     "rows": pathlib.Path("brain/src/brain/social/rows.py")}
SNAP = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mutate1392")
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.j").write_text(OK[k])

TP = "tests/rules/test_social_pressure.py"
TV = "tests/rules/test_social_value_scales.py"

TABLE = "test_the_PREREGISTERED_time_to_clear"
REST = "test_the_pressure_SURVIVES_A_RESTART_aged_by_the_rows_own_stamp"
OLDROW = "test_a_PRE_139_2_ROW_RELOADS_INTACT_and_an_unknown_key_is_refused"
#: The two tests written to close the audit's own holes: a mutant pointed at a test that
#: cannot see it reads exactly like a hole, so each is named beside the one that can.
FLOOR_STAMP = "test_a_want_whose_pressure_the_FLOOR_DROPPED_keeps_its_stamp"
TWO_PEOPLE = "test_TWO_PEOPLES_wants_do_not_share_one_pressure"
#: 139.2b's three.
ROTATION = "test_a_300_WANT_ROTATION_ALL_CLIMB_and_none_is_starved"
STALE = "test_a_want_UNOFFERED_FOR_THE_TTL_is_forgotten"
CEILING = "test_THE_CEILING_IS_SEEN_TO_LOG_and_drops_the_OLDEST"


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


#: TWO MUTANTS ARE NAMED EQUIVALENT AND LEFT OUT rather than closed with a fixture no
#: writer produces:
#:
#: 1. `prune_pressure`'s `float(stamps.get(k, now))` -> `stamps.get(k, now)`. The stamps are
#:    floats by the time they are stored (`press` writes `at`), so no input reaches the
#:    difference; the cast is defence against a hand-written row and the mutant cannot be
#:    caught without inventing one.
#: 2. `_pressure_now`'s `sorted(self._pressure)` -> `self._pressure`. Dict order is
#:    insertion order and the row's own builder sorts the pressure dict again, so the
#:    stored row is identical either way. Kept because the row's shape should not depend
#:    on the order wants happened to arrive.
M = [
 ("THE FAULT THIS TASK MADE: a READ with a side effect, so no gap is ever measured",
  "moment",
  "        from mind.candidates import decay_pressure\n"
  "        value = self._pressure.get(key)\n"
  "        if value is None:\n"
  "            return 0.0\n"
  "        return float(decay_pressure({key: value}, at, self._pressure_at.get(key))\n"
  "                     .get(key, 0.0))",
  "        from mind.candidates import decay_pressure\n"
  "        value = self._pressure.get(key)\n"
  "        if value is None:\n"
  "            return 0.0\n"
  "        decayed = decay_pressure({key: value}, at, self._pressure_at.get(key))\n"
  "        if key not in decayed:\n"
  "            self._pressure.pop(key, None)\n"
  "            self._pressure_at.pop(key, None)\n"
  "        return float(decayed.get(key, 0.0))",
  TP, FLOOR_STAMP),
 ("the accrual moves to EVERY refusal, so a sleeping robot wakes at the cap", "moment",
  '        if decision["why"] == "cost":\n            self._moment.press(key, now=now)',
  '        if not decision["act"]:\n            self._moment.press(key, now=now)',
  TP, "test_only_a_COST_refusal_accrues"),
 ("the accrual reads the RAW refusal, so an epsilon act banks pressure too", "moment",
  '        if decision["why"] == "cost":',
  '        if refusal == "cost":',
  TP, "test_an_EPSILON_exploration_does_not_also_bank_pressure"),
 ("the gate goes back to the LITERAL 0.0 that 139 found", "moment",
  "        drive = gate_math.drive_net(bid_value=value, pressure=pressure,",
  "        drive = gate_math.drive_net(bid_value=value, pressure=0.0,",
  TP, TABLE),
 ("the stamp is dropped with the sub-floor value, so every gap is 0 for ever", "moment",
  "        self._pressure_at[key] = at\n"
  "        if value >= PRESSURE_FLOOR:\n"
  "            self._pressure[key] = value\n"
  "        else:\n"
  "            self._pressure.pop(key, None)",
  "        if value >= PRESSURE_FLOOR:\n"
  "            self._pressure[key] = value\n"
  "            self._pressure_at[key] = at\n"
  "        else:\n"
  "            self._pressure.pop(key, None)\n"
  "            self._pressure_at.pop(key, None)",
  TP, TABLE),
 ("the row stops carrying the pressure, so a restart forgets every want", "moment",
  "            pressure=self._pressure_now(now))",
  "            pressure=None)",
  TP, REST),
 ("the row's pressure is NOT decayed to `now`, so a restart reads it too high", "moment",
  "            pressure=self._pressure_now(now))",
  "            pressure=dict(self._pressure))",
  TP, REST),
 ("the loader ignores a stored pressure, which looks exactly like a cold start",
  "moment",
  "        stored_pressure = payload.get(\"pressure\")",
  "        stored_pressure = None",
  TP, REST),
 ("the loader stops aging the pressure by the wall gap (135's fault again)", "moment",
  "            self._pressure = dict(decay_pressure(raw, now, now - stale))",
  "            self._pressure = dict(raw)",
  TP, REST),
 ("an older row is refused again, so the first boot after this lands drops the moment",
  "moment",
  "        missing = rows.MOMENT_KEYS - set(payload)\n"
  "        if set(payload) - rows.MOMENT_KEYS or missing - rows.MOMENT_OPTIONAL_KEYS:\n"
  "            return False",
  "        if set(payload) != rows.MOMENT_KEYS:\n            return False",
  TP, OLDROW),
 ("a row from a FUTURE build is taken up, parts this build cannot read ignored",
  "moment",
  "        if set(payload) - rows.MOMENT_KEYS or missing - rows.MOMENT_OPTIONAL_KEYS:",
  "        if missing - rows.MOMENT_OPTIONAL_KEYS:",
  TP, OLDROW),
 ("the gap cap goes, so an hour away buys 72 units in one step", "candidates",
  "    add_pressure(pressure, key, PRESSURE_RATE_PER_S * max(0.0, min(float(gap_s),\n"
  "                                                                  PRESSURE_GAP_CAP_S)))",
  "    add_pressure(pressure, key, PRESSURE_RATE_PER_S * max(0.0, float(gap_s)))",
  TP, "test_ONE_refusal_cannot_be_credited_for_an_HOUR_away"),
 ("the rate doubles, so every want in the table clears twice as fast", "candidates",
  "PRESSURE_RATE_PER_S = 0.02",
  "PRESSURE_RATE_PER_S = 0.04",
  TP, TABLE),
 ("the key loses its TARGET, so two people's wants share one pressure", "candidates",
  "    return f\"{source}:{target if isinstance(target, str) and target else '-'}:{why}\"",
  "    return f\"{source}:{why}\"",
  TP, TWO_PEOPLE),
 ("THE BOUND THIS TASK GOT WRONG: the stamps capped by COUNT, so a round-robin of "
  "more wants than the cap starves every one of them", "moment",
  "        stale_before = at - PRESSURE_STAMP_TTL_S\n"
  "        for k, seen in list(self._pressure_at.items()):\n"
  "            if seen < stale_before and k not in self._pressure:\n"
  "                self._pressure_at.pop(k, None)",
  "        if len(self._pressure_at) > 32:\n"
  "            keep = set(self._pressure)\n"
  "            for k, _at in sorted(self._pressure_at.items(), key=lambda kv: -kv[1])[32:]:\n"
  "                if k not in keep:\n"
  "                    self._pressure_at.pop(k, None)",
  TP, ROTATION),
 ("139.2b: THE AGE BOUND BECOMES A COUNT CAP AGAIN, the regression this task exists to "
  "prevent -- 85 % of a 207-want rotation starved", "candidates",
  "    stale_before = float(now) - PRESSURE_STAMP_TTL_S\n"
  "    stale = [k for k in list(pressure) if float(stamps.get(k, now)) < stale_before]",
  "    stale_before = float(now) - PRESSURE_STAMP_TTL_S\n"
  "    stale = sorted(pressure, key=lambda k: float(pressure[k]))[:max(0, len(pressure) - 32)]",
  TP, ROTATION),
 ("139.2b: the ceiling trims SILENTLY, with no row and no warning", "moment",
  '        if reading.get("over_ceiling"):',
  "        if False:",
  TP, CEILING),
 ("the ceiling drops the SMALLEST instead of the oldest", "candidates",
  "        by_age = sorted(pressure, key=lambda k: float(stamps.get(k, now)))",
  "        by_age = sorted(pressure, key=lambda k: float(pressure[k]))",
  TP, CEILING),
 ("a want unoffered for the TTL is kept for ever", "candidates",
  "    for key in stale:\n        pressure.pop(key, None)",
  "    for key in stale:\n        pass",
  TP, STALE),
 ("`pressure` leaves MOMENT_KEYS, so the row this build writes is refused", "rows",
  '    "withdrawn", "episodes", "cooldowns", "boredom_s", "held", "pressure",',
  '    "withdrawn", "episodes", "cooldowns", "boredom_s", "held",',
  TP, REST),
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
