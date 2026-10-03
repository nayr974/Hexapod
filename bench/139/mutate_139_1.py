"""Task 139.1's mutation audit: the two value scales and the table that watches them.

`bench/139/mutate_139.py`'s shape: anchors asserted exactly 1 (exit 2 otherwise), the
baseline green before each mutant, the `.pyc` dropped and the mtime pushed forward so a
same-length mutant written in the same second cannot run the previous compile.

The mutants are the edits that would silently un-fix what 139.1 fixed: the conversion
removed (the original bug), either constant moved, the floor test moved to the converted
side, and the pins that make the table's verdict mean something.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"curiosity": pathlib.Path("mind/src/mind/curiosity.py"),
     "rhythm": pathlib.Path("mind/src/mind/rhythm.py")}
SNAP = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mutate1391")
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.j").write_text(OK[k])

TV = "tests/rules/test_social_value_scales.py"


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


TABLE = "test_the_value_table_every_source_against_the_floor_it_must_clear"
CURI = "test_curiosity_converts_salience_into_the_gates_units"
RHY = "test_rhythms_value_clears_rung_3_and_can_NEVER_buy_speech"

#: ONE MUTANT IS NAMED EQUIVALENT AND LEFT OUT: `value = salience * VALUE_PER_SALIENCE`
#: -> `value = VALUE_PER_SALIENCE * salience`. Multiplication commutes, so no test can
#: see it; it is not a hole.
M = [
 ("THE 139.1 BUG ITSELF: the raw salience reaches the gate", "curiosity",
  "        value = salience * VALUE_PER_SALIENCE",
  "        value = salience",
  TV, CURI),
 ("the same bug, seen by the TABLE rather than by curiosity's own test", "curiosity",
  "        value = salience * VALUE_PER_SALIENCE",
  "        value = salience",
  TV, TABLE),
 ("the scale is halved, so an armed question no longer clears rung 2", "curiosity",
  "VALUE_PER_SALIENCE = 8.0",
  "VALUE_PER_SALIENCE = 3.0",
  TV, CURI),
 ("the scale is doubled past design section 7's 0-8 band", "curiosity",
  "VALUE_PER_SALIENCE = 8.0",
  "VALUE_PER_SALIENCE = 16.0",
  TV, CURI),
 ("the pressure FLOOR moves to the converted side, admitting rows eight times quieter",
  "curiosity",
  "        if salience < PRESSURE_FLOOR_VALUE:",
  "        if salience * VALUE_PER_SALIENCE < PRESSURE_FLOOR_VALUE:",
  TV, "test_the_pressure_FLOOR_is_tested_on_the_SALIENCE_and_not_on_the_converted_value"),
 ("RHYTHM'S OLD FLAT 1.0 comes back, so a deviation can never be expressed", "rhythm",
  "RHYTHM_VALUE = 6.0",
  "RHYTHM_VALUE = 1.0",
  TV, RHY),
 ("rhythm is priced over rung 4, so a deviation alone can buy SPEECH", "rhythm",
  "RHYTHM_VALUE = 6.0",
  "RHYTHM_VALUE = 9.0",
  TV, RHY),
 ("rhythm is priced UNDER rung 3's floor by one cost unit", "rhythm",
  "RHYTHM_VALUE = 6.0",
  "RHYTHM_VALUE = 4.0",
  TV, RHY),
 ("the constant is read once and the candidate carries something else", "rhythm",
  '    return Candidate(source="rhythm", target=None, value=RHYTHM_VALUE, lowest_rung=3,',
  '    return Candidate(source="rhythm", target=None, value=1.0, lowest_rung=3,',
  TV, TABLE),
 ("a deviation asks for SPEECH outright", "rhythm",
  '    return Candidate(source="rhythm", target=None, value=RHYTHM_VALUE, lowest_rung=3,',
  '    return Candidate(source="rhythm", target=None, value=RHYTHM_VALUE, lowest_rung=4,',
  TV, TABLE),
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
