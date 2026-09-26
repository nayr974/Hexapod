"""Task 111 next-slice 26: each mutant removes one drop path's row or its guard.

A row nobody has seen missing is a row nobody has tested. Reports a mutant that
does not parse as BROKEN rather than as a hole (results 110's lesson).
"""
import pathlib, re, subprocess, sys

ENGINE = pathlib.Path("brain/src/brain/turn/engine.py")
ROUTE = pathlib.Path("brain/src/brain/turn/turn_route.py")
TESTS = ["tests/rules/test_turn_route.py", "tests/contract/test_body_protocol_v1.py"]
orig = {p: p.read_text() for p in (ENGINE, ROUTE)}

MUTANTS = [
    (ENGINE, "the gate drop writes no row",
     '            self._turn_dropped(turn, reason=str(decision.which or "gate"),\n'
     '                               phase_idle=True)\n', ''),
    (ENGINE, "the idle empty drop writes no row",
     '                        self._turn_dropped(turn, reason=DROPPED_EMPTY_REASON,\n'
     '                                           phase_idle=True)\n', ''),
    (ENGINE, "the in-flight empty drop writes no row",
     '                        self._turn_dropped(turn, reason=DROPPED_EMPTY_REASON,\n'
     '                                           phase_idle=False)\n', ''),
    (ENGINE, "the idle branch stops asking (the defect restored)",
     "                    if is_empty_final(turn.text):",
     "                    if False:"),
    (ENGINE, "both paths report the same phase",
     "                                           phase_idle=False)",
     "                                           phase_idle=True)"),
    (ROUTE, "route_final answers NEW for an empty final again",
     "    if is_empty_final(i.text):\n        # PART C.0 POINT 6",
     "    if i.phase_idle:\n        return Route.NEW\n    if is_empty_final(i.text):\n        # PART C.0 POINT 6"),
]

bad = 0
for path, name, old, new in MUTANTS:
    if orig[path].count(old) != 1:
        print(f"SKIP  {name}: anchor matched {orig[path].count(old)}x"); bad += 1; continue
    path.write_text(orig[path].replace(old, new, 1))
    try:
        proc = subprocess.run([".venv/bin/python", "-m", "pytest", *TESTS, "-p",
                               "no:warnings", "-q", "--tb=no"],
                              capture_output=True, text=True, timeout=900)
    finally:
        path.write_text(orig[path])
    out = proc.stdout + proc.stderr
    if "errors during collection" in out or "SyntaxError" in out or "IndentationError" in out:
        print(f"BROKEN  {name}: the mutant does not parse"); bad += 1; continue
    caught = sorted(set(re.findall(r"^FAILED \S+::(\S+)", out, re.M))
                    | set(re.findall(r"^ERROR \S+::(\S+)", out, re.M)))
    if caught:
        print(f"caught  {name}\n          by {', '.join(caught)}")
    else:
        print(f"NOT CAUGHT  {name}  <-- a hole"); bad += 1
sys.exit(1 if bad else 0)
