"""Task 138 E3's mutation audit: the caps, the two outs, and what must not widen.

`bench/136/mutate_136d2.py`'s shape, including the UNIQUENESS PRE-CHECK that has
earned itself three times now (134's four-way anchor, 135's two that D3 made
ambiguous, and 136's): every anchor matches exactly once or the run exits 2 rather
than patching whichever came first. The baseline is run before each mutant and a red
one exits 2, because a failing baseline proves nothing and looks like proving
everything (task 112's entity pages).

Each mutant is a thing a careless edit would plausibly do, paired with the ONE test
that must catch it. A surviving mutant is a hole in the tests, not a bug.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"l4": pathlib.Path("brain/src/brain/social/l4.py"),
     "moment": pathlib.Path("brain/src/brain/social/moment.py"),
     "loop": pathlib.Path("brain/src/brain/mind_loop/loop.py")}
SNAP = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/mutate138")
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.e3").write_text(OK[k])

T4 = "tests/rules/test_social_l4.py"
TG = "tests/rules/test_social_gate.py"
TL = "tests/rules/test_mind_loop.py"


def write(f: pathlib.Path, text: str) -> None:
    f.write_text(text)
    cache = f.parent / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob(f"{f.stem}.*.pyc"):
            pyc.unlink()
    #: The same-second `.pyc` trap (task 112 C.9): CPython validates bytecode on the
    #: source's mtime in WHOLE SECONDS and its size, so a same-length mutant written
    #: in the same second as the restore runs the PREVIOUS compile.
    stamp = time.time() + 2.0
    os.utime(f, (stamp, stamp))


def run(tf, test):
    return subprocess.run([".venv/bin/python", "-m", "pytest", f"{tf}::{test}",
                           "-p", "no:warnings", "-q"], capture_output=True, text=True)


M = [
 # ---- the cap, which is the whole of this task's rate discipline
 ("the cap counts REFUSALS too, so a capped hour caps itself harder", "l4",
  '        if body.get("job") != job or body.get("admitted") is not True:',
  '        if body.get("job") != job:',
  T4, "test_a_REFUSED_call_does_NOT_count_against_the_cap"),
 ("the cap ignores the window, so the hour never rolls", "l4",
  '        if float(stamp) >= cutoff:',
  '        if True:',
  T4, "test_THE_HOUR_CROSSED_and_the_seventh_is_admitted"),
 ("the cap ages against the LEDGER column, not the job's own stamp", "l4",
  '        stamp = body.get("ts")',
  '        stamp = None',
  T4, "test_SIX_CALLS_AN_HOUR_ADMITTED_AND_THE_SEVENTH_REFUSED"),
 ("an unreadable ledger reads as an EMPTY hour", "l4",
  '        return int(rows.L4_CAPS.get(job, 0))',
  '        return 0',
  T4, "test_an_UNREADABLE_LEDGER_fails_CLOSED"),
 ("the cap is shared between the two jobs", "l4",
  '        if body.get("job") != job or body.get("admitted") is not True:',
  '        if body.get("admitted") is not True:',
  T4, "test_the_TWO_JOBS_CAPS_ARE_INDEPENDENT"),
 ("the cap is off by one and admits a seventh", "l4",
  '        "capped": used < cap,',
  '        "capped": used <= cap,',
  T4, "test_SIX_CALLS_AN_HOUR_ADMITTED_AND_THE_SEVENTH_REFUSED"),
 ("the words cap is typed rather than derived from the refractory", "l4",
  '    "capped": used < cap,'.replace('    "', '        "'),
  '        "capped": used < 7,',
  T4, "test_SIX_CALLS_AN_HOUR_ADMITTED_AND_THE_SEVENTH_REFUSED"),
 # ---- the two outs
 ("STAY_SILENT no longer outranks a lower rung", "l4",
  '    if SENTINELS[0] in body:\n        return "stay_silent", None',
  '    if False:\n        return "stay_silent", None',
  T4, "test_STAY_SILENT_uses_DELIVERS_OWN_TOKEN_and_outranks_a_lower_rung"),
 ("an empty reply is not read as silence", "l4",
  '    if not body.strip():',
  '    if False:',
  T4, "test_STAY_SILENT_uses_DELIVERS_OWN_TOKEN_and_outranks_a_lower_rung"),
 ("INSTEAD matches anywhere in a line, not at its start", "l4",
  r'INSTEAD_RE = __import__("re").compile(r"(?im)^[ \t]*INSTEAD[ \t]*:[ \t]*([0-5])\b")',
  r'INSTEAD_RE = __import__("re").compile(r"(?im)INSTEAD[ \t]*:[ \t]*([0-5])")',
  T4, "test_INSTEAD_is_ANCHORED_and_the_rung_is_a_NUMBER"),
 ("a speech rung in an INSTEAD is acted on as if it were smaller", "l4",
  '    if rung not in rows.ACT_RUNGS + (rows.RUNG_COMPOSED, rows.RUNG_VALENCE):\n'
  '        return "words", None',
  '    if False:\n        return "words", None',
  T4, "test_a_RUNG_THE_ROBOT_CANNOT_PERFORM_reads_as_WORDS"),
 # ---- the interpretation job
 ("the prompt copies the scene row through, transcript and all", "l4",
  '    lines = [f"{name}: {value}" for name, value in keys.items() if value is not None]',
  '    lines = [f"{name}: {value}" for name, value in body.items() if value is not None]',
  T4, "test_the_PROMPT_CARRIES_COUNTS_AND_ENUMS_AND_NEVER_A_TRANSCRIPT"),
 ("an unknown kind is mapped to `unclear` instead of refused", "l4",
  '    if kind not in rows.INTERPRET_KINDS:\n        return None, ""',
  '    if kind not in rows.INTERPRET_KINDS:\n        return rows.INTERPRET_UNCLEAR, ""',
  T4, "test_a_KIND_OUTSIDE_THE_VOCABULARY_is_UNPARSEABLE_not_unclear"),
 ("the note's text reaches the row", "l4",
  '                   kind=kind, note_chars=len(note), call_ms=call_ms,',
  '                   kind=kind, note_chars=note, call_ms=call_ms,',
  T4, "test_the_ROW_carries_the_notes_LENGTH_and_never_the_note"),
 ("an empty scene is interpreted anyway", "l4",
  '    if not isinstance(scene, Mapping) or not scene:',
  '    if False:',
  T4, "test_NO_SCENE_is_a_REFUSAL_WITH_A_REASON_not_an_empty_result"),
 ("the interpretation goes to Tier A, the engine Ryan's turns ride", "l4",
  'INTERPRET_TIER = "b"',
  'INTERPRET_TIER = "a"',
  T4, "test_the_REQUEST_is_TIER_B_ambient_with_the_CLOSED_schema"),
 ("an abort is reported as a failure", "l4",
  '                       reason="aborted" if aborted else "call_failed",',
  '                       reason="call_failed",',
  T4, "test_an_ABORT_is_named_apart_from_a_FAILURE"),
 # ---- the widening, and what must not come with it
 ("MUTE BECOMES A VETO on the speech rungs, which 27 forbids", "moment",
  '        if rung not in rows.BUILT_RUNGS:',
  '        if rung not in rows.BUILT_RUNGS or (rung >= 4 and muted):',
  TG, "test_the_SPEECH_RUNGS_are_reachable_and_MUTE_IS_NOT_A_VETO_on_them"),
 ("the gate accepts any rung at all", "moment",
  '        if rung not in rows.BUILT_RUNGS:',
  '        if False:',
  TG, "test_a_rung_THAT_IS_NOT_BUILT_is_refused_with_a_reason"),
 ("the speech rungs are priced at the stale table's 12 and 20", "moment",
  'rows.RUNG_COMPOSED: 3.0, rows.RUNG_VALENCE: 5.0, 4: 8.0, 5: 14.0}',
  'rows.RUNG_COMPOSED: 3.0, rows.RUNG_VALENCE: 5.0, 4: 12.0, 5: 20.0}',
  TG, "test_THE_RUNG_COST_IS_A_LADDER_and_a_FLOOR_not_a_discount"),
 # ---- the knobs
 ("the interpret job registers with its knob off", "loop",
  '        if self.config.social_interpret:',
  '        if True:',
  TL, "test_the_INTERPRET_KNOB_OFF_registers_NO_interpret_job"),
 ("arming speech starts the interpretation job too", "loop",
  '        if self.config.social_interpret:',
  '        if self.config.social_interpret or self.config.social_speech:',
  TL, "test_the_SPEECH_AND_INTERPRET_KNOBS_are_INDEPENDENT"),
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
    assert f.read_text() == (SNAP / f"{k}.e3").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s)")
sys.exit(1 if holes else 0)
