"""Tasks 139.4, 139.6 and 139.5's mutation audit.

`bench/139/mutate_139_3.py`'s shape: anchors asserted exactly 1, the baseline green before
each mutant, the `.pyc` dropped and the mtime pushed forward.

The three that matter most are first: the answered-skip back to the whole occasion (the
defect the arming's first hour found), the penalty back to its default (the term that was
declared and unwired for three tasks), and the initiate row going silent again (which makes
"never asked" and "refused" one reading).
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"moment": pathlib.Path("brain/src/brain/social/moment.py"),
     "candidates": pathlib.Path("mind/src/mind/candidates.py"),
     "curiosity": pathlib.Path("mind/src/mind/curiosity.py"),
     "rows": pathlib.Path("brain/src/brain/social/rows.py")}
SNAP = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mutate139456")
SNAP.mkdir(parents=True, exist_ok=True)
OK = {k: f.read_text() for k, f in F.items()}
for k, text in OK.items():
    (SNAP / f"{k}.j").write_text(text)

TI = "tests/rules/test_social_initiate.py"
TR = "tests/rules/test_social_rungs.py"

UNTARGETED = "test_an_UNTARGETED_candidate_PROCEEDS_at_an_answered_opening"
AT_PERSON = "test_an_OPENING_ANSWERED_THIS_TICK_initiates_nothing_AT_THAT_PERSON"
ROW = "test_the_INITIATE_ROW_distinguishes_never_asked_from_refused"
REQUESTED = "test_the_rungs_PRODUCERS_REQUEST_are_exactly_2_3_and_4"
ONCE = "test_the_GATE_ASSIGNS_rung_EXACTLY_ONCE_so_there_is_no_escalation"
GONE = "test_RUNG_MAX_BUILT_IS_GONE_and_mind_keeps_no_copy_of_the_built_set"
FOCUS_BAND = "test_UNDER_FOCUS_a_full_curiosity_affords_RUNG_2_and_NOT_RUNG_3"
FOCUS_WIRE = "test_the_PENALTY_IS_THE_PERSONS_FOCUS_and_an_untargeted_want_is_never_focused"
SCAN = "test_NO_OTHER_PRODUCER_asks_for_a_rung_without_this_test_knowing"
#: The two tests written to close the audit's own holes: the call site, and the band.
REACHES = "test_the_PENALTY_REACHES_THE_DECISION_through_the_task"
TRAILING = "test_a_TRAILING_person_is_NOT_in_focus"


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


#: ONE MUTANT IS NAMED EQUIVALENT AND LEFT OUT: `initiate_row`'s `int(skipped_answered)`
#: -> `skipped_answered`. The caller always passes an int (a loop counter), so no input
#: reaches the difference; the cast is defence against a future caller.
M = [
 ("139.6: THE SKIP GOES BACK TO THE WHOLE OCCASION, which starved the initiate path on "
  "the real box", "moment",
  "                if answered_who is not None and getattr(candidate, \"target\",\n"
  "                                                        None) == answered_who:\n"
  "                    skipped += 1\n                    continue",
  "                if answered_who is not None:\n"
  "                    skipped += 1\n                    continue",
  TI, UNTARGETED),
 ("139.6: the skip stops applying at all, so it initiates AT the person it answered",
  "moment",
  "                if answered_who is not None and getattr(candidate, \"target\",\n"
  "                                                        None) == answered_who:",
  "                if False:",
  TI, AT_PERSON),
 ("139.6: the initiate row is not written, so never-asked and refused are one reading",
  "moment",
  "            self._append(initiate_row(",
  "            _unused = (initiate_row(",
  TI, ROW),
 ("139.6: the row's `who` is the opening's rather than the ANSWERED person's", "moment",
  "                opening=(opening or {}).get(\"event\"), who=answered_who,",
  "                opening=(opening or {}).get(\"event\"), who=who,",
  TI, ROW),
 ("139.5: the penalty goes back to the default, so focus costs a want nothing", "moment",
  "                                         availability_penalty=self._penalty_for(candidate))",
  "                                         availability_penalty=1.0)",
  TR, REACHES),
 ("139.5: an UNTARGETED want is treated as focused, so rhythm pays for a conversation "
  "it cannot interrupt", "moment",
  "        who = getattr(candidate, \"target\", None)\n"
  "        if not isinstance(who, str) or not who:\n"
  "            return rows.AVAILABILITY_IDLE",
  "        who = getattr(candidate, \"target\", None)\n"
  "        if not isinstance(who, str) or not who:\n"
  "            return rows.AVAILABILITY_FOCUSED",
  TR, FOCUS_WIRE),
 ("139.5: the band test becomes the continuous `f`, so a trailing person reads focused",
  "moment",
  "            in_focus = band(self._moment.focus_of(who)) == rows.FOCUS_BAND_HIGH",
  "            in_focus = self._moment.focus_of(who) > 0.0",
  TR, TRAILING),
 ("139.5: the focused penalty is raised past his ruling, so rung 2 stops being afforded",
  "rows",
  "AVAILABILITY_FOCUSED = 3.0",
  "AVAILABILITY_FOCUSED = 4.0",
  TR, FOCUS_BAND),
 ("139.4: curiosity asks for rung 3, so a question becomes a composed act", "curiosity",
  "            lowest_rung=2, why=str(key)))",
  "            lowest_rung=3, why=str(key)))",
  TR, REQUESTED),
 ("139.4: a producer asks for rung 5 and the AST scan is what sees it", "curiosity",
  "            lowest_rung=2, why=str(key)))",
  "            lowest_rung=5, why=str(key)))",
  TR, SCAN),
 ("139.4: RUNG_MAX_BUILT comes back as a copy of the built set", "candidates",
  "RUNG_MIN = 0",
  "RUNG_MIN = 0\nRUNG_MAX_BUILT = 5",
  TR, GONE),
 ("139.4: the gate escalates by one rung when drive allows", "moment",
  "        rung = int(getattr(candidate, \"lowest_rung\", 0))",
  "        rung = int(getattr(candidate, \"lowest_rung\", 0))\n"
  "        rung = min(rung + 1, 5)",
  TR, ONCE),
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
