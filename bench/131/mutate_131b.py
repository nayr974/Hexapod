"""Task 131 B1's mutation audit: the reload, the detach, the drain, the hold.

The shape is `bench/112/gx10-2/c6_mutate.py`'s, including the two things that
harness earned: the BASELINE runs first and a red one STOPS the run (a failing
baseline proves nothing and looks like proving everything), and every write
drops the module's `.pyc` and pushes the source mtime forward, because CPython
validates bytecode on (mtime in whole seconds, size) and most of these mutants
keep the length.

Each file is snapshotted at THIS harness's start and diffed against that
snapshot at the end: a harness that restores a file can un-write work landed
since an older snapshot (task 112 C.3 reverted the entity pages that way).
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
    (SNAP / f"{k}.131").write_text(OK[k])

TT = "tests/rules/test_social_scene_task.py"
TW = "tests/rules/test_social_scene_wiring.py"
TC = "tests/rules/test_social_scene_clauses.py"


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


M = [
 # 1. a row from an older shape is half-read instead of refused
 ("the reload accepts any dict", "scene",
  '        if not isinstance(payload, dict) or set(payload) != rows.SCENE_KEYS:',
  '        if not isinstance(payload, dict):',
  "test_an_unreadable_scene_row_leaves_a_task_that_still_works", TT),
 # 2. the gap between the row and now is dropped: the episode's age freezes
 ("the reload ignores how stale the row is", "scene",
  '        stale = _age_s(payload.get("ts"), self._wall()) or 0.0',
  '        stale = 0.0',
  "test_the_reloaded_episode_keeps_its_AGE_rather_than_restarting_it", TT),
 # 3. the episodes are not taken up: every restart is a new look
 ("the reload drops the attentive episodes", "scene",
  '                self._attentive_since[who] = now - (float(held) + stale)',
  '                pass',
  "test_a_RESTART_mid_episode_reloads_the_scene_and_fires_no_second_opening", TT),
 # 4. the last row is not taken up: the restart rewrites the scene
 ("the reload drops the last row", "scene",
  '        self._last_row = payload\n        return True',
  '        return True',
  "test_a_RESTART_over_an_unchanged_room_writes_no_second_scene", TT),
 # 5. the hold is not disarmed: one look writes an opening every tick
 ("a held look is never disarmed", "scene",
  '                self._not_attentive_since.pop(who, None)',
  '                pass',
  "test_a_held_look_after_an_absence_writes_ONE_opening_not_one_per_tick", TT),
 # 6. the scene is written on every tick, which makes a state row a log
 ("the scene is written whether or not it changed", "scene",
  '        if self._last_row is not None and _same_scene(self._last_row, row):',
  '        if False:',
  "test_the_scene_is_written_on_CHANGE_and_not_on_every_room_write", TT),
 # 7. the comparison stops rounding: every tick's drift is a change
 ("the comparison is exact, so drift is a change", "scene",
  '             "since": None if p["since"] is None else int(p["since"]),',
  '             "since": p["since"],',
  "test_a_sub_second_drift_in_since_is_not_a_change", TT),
 # 8. the drainer stops coalescing: one computation per notification
 ("the drainer does not coalesce", "scene",
  '                    self._feed.queue.get_nowait()',
  '                    break',
  "test_the_loop_coalesces_a_backlog_into_one_computation", TT),
 # 9. the detach is a no-op: the teardown leaves the hook filling a queue
 ("detach does not detach", "scene",
  '        self._detached = True\n\n    def hook',
  '        self._detached = False\n\n    def hook',
  "test_the_teardown_DETACHES_the_feed_before_it_cancels_the_drainer", TW),
 # 10. the hold drops to below s1's p25 dwell: jitter becomes an opening
 ("the attentive hold is shorter than the dwell it refuses", "rows",
  'ATTENTIVE_HELD_S = 5.0',
  'ATTENTIVE_HELD_S = 2.0',
  "test_a_brief_look_writes_no_opening", TT),
 # 11. an unseen room renders a scene, so "never seen" reads as "empty"
 ("an unseen room renders an empty scene", "scene",
  '        if not isinstance(payload, dict):\n            return None\n\n        now',
  '        if not isinstance(payload, dict):\n            payload = {}\n\n        now',
  "test_an_unseen_room_computes_NOTHING_and_an_empty_room_computes_a_SCENE", TT),
 # 12. `ended` stops reading the quiet, so a pause reads as an ending
 ("the ended clause drops its quiet threshold", "scene",
  '    return since_last_turn_end_s >= rows.ENDED_QUIET_S',
  '    return True',
  "test_the_sequence_the_brief_names_run_ends_then_audio_tail_then_quiet", TC),
]

holes = broken = 0
for name, which, a, b, test, tf in M:
    r0 = run(tf, test)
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
    r = run(tf, test)
    write(F[which], OK[which])
    print(("HOLE    " if r.returncode == 0 else "caught  ") + name)
    holes += r.returncode == 0

for k, f in F.items():
    write(f, OK[k])
    assert f.read_text() == (SNAP / f"{k}.131").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s), {broken} broken")
sys.exit(1 if holes or broken else 0)
