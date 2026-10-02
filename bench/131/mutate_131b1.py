"""Task 131 B1.1's mutation audit: the fold reading and the activity opening.

`bench/131/mutate_131b.py`'s shape (which is `bench/112/gx10-2/c6_mutate.py`'s):
baseline first and a red one STOPS the run, the `.pyc` dropped and the mtime
pushed on every write, both files diffed against this harness's own snapshot.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"scene": pathlib.Path("brain/src/brain/social/scene.py"),
     "rows": pathlib.Path("brain/src/brain/social/rows.py")}
SNAP = pathlib.Path(sys.argv[1])
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.b11").write_text(OK[k])

T = "tests/rules/test_social_scene_activity.py"


def write(f: pathlib.Path, text: str) -> None:
    f.write_text(text)
    cache = f.parent / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob(f"{f.stem}.*.pyc"):
            pyc.unlink()
    stamp = time.time() + 2.0
    os.utime(f, (stamp, stamp))


def run(test):
    return subprocess.run([".venv/bin/python", "-m", "pytest", f"{T}::{test}",
                           "-p", "no:warnings", "-q"], capture_output=True, text=True)


M = [
 # 1. a stale fold is published as a reading
 ("a stale fold is read anyway", "scene",
  '        if seen is None or (now_wall - seen) > GIST_MAX_AGE_S:',
  '        if False:',
  "test_a_STALE_fold_is_withheld_at_the_SAME_bound_as_the_scene_line"),
 # 2. the age is taken from the fold's own age_s, perception's age at publish
 ("the age comes from the fold's age_s, not its ts", "scene",
  '        seen = as_epoch(fold.get("ts"))',
  '        seen = now_wall - float(fold.get("age_s") or 0.0)',
  "test_a_STALE_fold_is_withheld_at_the_SAME_bound_as_the_scene_line"),
 # 3. THE ONE GUARD removed: a key-less fold AND an explicit null both reach
 #    the row as None. The first version of this audit had TWO mutants here,
 #    one per guard, and the first scored a HOLE because the two guards covered
 #    the same ground -- the redundant `.get` default is now gone from the
 #    source, so this single mutant can see the property.
 ("the None coalesce is removed, so absent and null both publish None", "scene",
  '        return (rows.UNKNOWN if activity is None else activity,\n'
  '                rows.UNKNOWN if interruptible is None else interruptible)',
  '        return (activity, interruptible)',
  "test_every_withheld_state_reads_UNKNOWN_and_never_None"),
 # 5. unknown counts as a value, so every outage is an opening
 ("unknown is treated as an activity", "scene",
  '    if before == rows.UNKNOWN or after == rows.UNKNOWN:\n        return False',
  '    if False:\n        return False',
  "test_the_detector_is_driven_both_ways_on_every_pair"),
 # 6. the same word fires an opening every tick
 ("the same activity is a change", "scene",
  '    return before != after',
  '    return True',
  "test_the_detector_is_driven_both_ways_on_every_pair"),
 # 7. the remembered activity is not updated, so it fires for ever
 ("the activity is never remembered", "scene",
  '        self._activity = after\n        return out',
  '        return out',
  "test_the_sequence_the_design_names_desk_then_eating"),
 # 8. the restart does not take the activity up
 ("a restart forgets the activity", "scene",
  '        self._activity = rows.UNKNOWN if before is None else before',
  '        pass',
  "test_a_RESTART_mid_activity_does_not_fire_an_opening"),
 # 9. the opening names a person for a reading about the room
 ("the opening attributes the room's activity to a person", "scene",
  '                who=None, ts=ts))',
  '                who=(scene["people"][0]["who"] if scene["people"] else None),\n'
  '                ts=ts))',
  "test_the_sequence_the_design_names_desk_then_eating"),
 # 10. the fifth kind leaves the closed vocabulary
 ("the new kind is not in the closed tuple", "rows",
  '    OPENING_AMBIENT_GATE, OPENING_ACTIVITY_CHANGE,',
  '    OPENING_AMBIENT_GATE,',
  "test_the_fifth_kind_is_in_the_closed_vocabulary"),
 # 11. the scene stops passing the value through and hard-codes unknown
 ("the scene publishes unknown whatever the fold says", "scene",
  '                         ts=_iso(now_wall), activity=activity,\n'
  '                         interruptible=interruptible)',
  '                         ts=_iso(now_wall))',
  "test_the_scene_carries_the_CONFIRMED_activity_and_the_number"),
]

holes = broken = 0
for name, which, a, b, test in M:
    r0 = run(test)
    if r0.returncode != 0:
        print(f"BASELINE RED for {test}\n" +
              "\n".join(ln for ln in r0.stdout.splitlines()
                        if ln.startswith(("FAILED ", "ERROR "))))
        sys.exit(2)
    if a not in OK[which]:
        print(f"BROKEN  {name}: anchor not found in {which}")
        broken += 1
        continue
    write(F[which], OK[which].replace(a, b, 1))
    r = run(test)
    write(F[which], OK[which])
    print(("HOLE    " if r.returncode == 0 else "caught  ") + name)
    holes += r.returncode == 0

for k, f in F.items():
    write(f, OK[k])
    assert f.read_text() == (SNAP / f"{k}.b11").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s), {broken} broken")
sys.exit(1 if holes or broken else 0)
