"""Task 139's mutation audit: the junction's own rules.

`bench/138/mutate_138.py`'s shape: anchors asserted exactly 1 (exit 2 otherwise), the
baseline run green before each mutant, the `.pyc` dropped and the mtime pushed forward
so a same-length mutant written in the same second cannot run the previous compile.

Each mutant is something a careless edit to the junction would plausibly do. The ones
worth naming are the ones that would be SILENT: initiating on a bare tick, initiating on
top of its own answer, holding a candidate no opening could ever help, and two gates.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"moment": pathlib.Path("brain/src/brain/social/moment.py"),
     "app": pathlib.Path("brain/src/brain/app.py"),
     "rhythm": pathlib.Path("mind/src/mind/rhythm.py")}
SNAP = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mutate139")
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.j").write_text(OK[k])

TI = "tests/rules/test_social_initiate.py"
TM = "tests/rules/test_social_moment.py"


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


#: TWO MUTANTS ARE NAMED EQUIVALENT AND LEFT OUT, rather than closed with a test that
#: could not see them (the repo's rule for an equivalent mutant):
#:
#: 1. `if not openings and not obligations: return []` -> `if False:`. The loop below it
#:    iterates `occasions`, which is empty in exactly the same case, so removing the
#:    early return changes nothing observable. It is kept in the source because it says
#:    the rule out loud, and it is redundant with the loop by construction.
#: 2. `return dict(row) | {...}` -> mutating `row` in place. `write_state` has already
#:    serialised the row to JSON by then, so a later mutation of the dict cannot reach
#:    the stored row. The copy is kept as defence against a future writer that holds the
#:    object, and the mutant cannot be caught today.
M = [
 ("it initiates on top of its OWN ANSWER", "moment",
  '            if isinstance(who, str) and who in answered:',
  '            if False:',
  TI, "test_an_OPENING_ANSWERED_THIS_TICK_initiates_nothing_for_that_person"),
 ("the answer path no longer runs first", "moment",
  "        if self._answerer is not None:\n"
  "            openings, answered = self._answer_new_openings(speaking=speaking)",
  "        if False:\n"
  "            openings, answered = self._answer_new_openings(speaking=speaking)",
  TI, "test_an_OPENING_ANSWERED_THIS_TICK_initiates_nothing_for_that_person"),
 ("speaking initiates anyway", "moment",
  '        if speaking or self._moment.rest_factor() <= 0.0:\n            return []',
  '        if False:\n            return []',
  TI, "test_SPEAKING_and_RESTING_initiate_NOTHING"),
 ("the held queue is READ rather than TAKEN, so one flush repeats for ever", "moment",
  '        queued = [c for c in (from_row(e) for e in self._moment.flush_held()) if c]',
  '        queued = [c for c in (from_row(e) for e in self._moment._held) if c]',
  TI, "test_the_HELD_QUEUE_is_flushed_FIRST_and_RE_GATED"),
 ("a cost refusal at penalty 1 is HELD, filling the queue with the impossible", "moment",
  '        if why == "cost" and float(decision.get("penalty") or 1.0) > 1.0:',
  '        if why == "cost":',
  TI, "test_a_COST_REFUSAL_AT_PENALTY_1_IS_DROPPED_not_held"),
 ("an obligation waits for an opening like everything else", "moment",
  '        if obligations and not occasions:',
  '        if False:',
  TI, "test_an_OBLIGATION_is_drawn_WITHOUT_an_opening"),
 ("one source raising kills the whole drain", "moment",
  '            except Exception:  # noqa: BLE001\n'
  '                log.warning("moment: the %s candidates could not be read", origin,\n'
  "                            exc_info=True)\n                continue",
  '            except Exception:  # noqa: BLE001\n'
  '                log.warning("moment: the %s candidates could not be read", origin,\n'
  "                            exc_info=True)\n                raise",
  TI, "test_ONE_SOURCE_RAISING_costs_its_own_candidates_and_not_the_TICK"),
 ("rhythm is COMPARED AGAIN instead of read from its ripened row", "rhythm",
  '    entries = (row or {}).get("deviations")',
  '    entries = (row or {}).get("deviations_raw")',
  TI, "test_EVERY_SOURCE_IS_COUNTED_BY_ORIGIN_in_describe"),
 ("rhythm's PROSE reaches the candidate", "rhythm",
  '    return [candidate_for(entry.get("kind")) for entry in entries',
  '    return [candidate_for(entry.get("text")) for entry in entries',
  TI, "test_RHYTHMS_PROSE_NEVER_REACHES_A_CANDIDATE"),
 ("the moment is built with its knob OFF", "app",
  '        if cfg.social_moment:',
  '        if True:',
  TI, "test_the_MOMENT_IS_BUILT_IN_START_BEHIND_ITS_KNOB_and_attached_in_the_lifespan"),
 ("the task builds its OWN gate, so the process has two", "app",
  '                gate=self.social_gate)',
  '                gate=None)',
  TI, "test_the_MOMENT_IS_BUILT_IN_START_BEHIND_ITS_KNOB_and_attached_in_the_lifespan"),
 ("the hook is registered in START, arming a queue nothing drains", "app",
  '            register_moment(self.store, self.social_moment_task)',
  '            pass  # register_moment moved to start()',
  TI, "test_the_MOMENT_IS_BUILT_IN_START_BEHIND_ITS_KNOB_and_attached_in_the_lifespan"),
 ("the answerer is built without its own knob", "app",
  '            if cfg.social_answer:',
  '            if True:',
  TI, "test_the_MOMENT_IS_BUILT_IN_START_BEHIND_ITS_KNOB_and_attached_in_the_lifespan"),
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
