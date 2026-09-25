"""Task 110 B.5: each mutant is one plausible wrong implementation; the line
names the test that must catch it. A mutant nothing catches is a hole."""
import pathlib, re, subprocess, sys

SRC = pathlib.Path("brain/src/brain/context/history.py")
TEST = "tests/rules/test_history_line_stamps.py"
orig = SRC.read_text()

MUTANTS = [
    ("stamp from row_epoch (the future clamp)", "at = line_epoch(row)", "at = row_epoch(row)"),
    ("stamp from the render clock", "at = line_epoch(row)", "at = time.time()"),
    ("marker on every line", "if day != self._last_day:", "if True:"),
    #: the shape B.5 first shipped as, and the one the ruling replaced: no
    #: marker at the region's start, so the first line's date is unstated.
    ("no marker at the region's start", "if day != self._last_day:",
     "if self._last_day is not None and day != self._last_day:"),
    ("knob ignored, stamps always on", "if history_line_stamps():", "if True:"),
    ("hour not zero-padded", 'return at.strftime("%H:%M")', 'return at.strftime("%-H:%M")'),
    ("day compared in UTC, not his timezone",
     'def line_day(epoch_s: float, tz: datetime.tzinfo | None) -> str:\n    """The calendar day, for comparing one entry to the last."""\n    at = datetime.datetime.fromtimestamp(epoch_s, tz or datetime.UTC)',
     'def line_day(epoch_s: float, tz: datetime.tzinfo | None) -> str:\n    """The calendar day, for comparing one entry to the last."""\n    at = datetime.datetime.fromtimestamp(epoch_s, datetime.UTC)'),
    ("a new service day keeps the old day (the reset leak)",
     "        #: tokens and everything after them. The day belongs to the entries.\n        self._last_day = None\n",
     "        #: tokens and everything after them. The day belongs to the entries.\n"),
    ("an unparseable ts invents a stamp from the clock",
     "    return _ts_epoch(row.get(\"ts\"))", "    return _ts_epoch(row.get(\"ts\")) or time.time()"),
]

bad = 0
for name, old, new in MUTANTS:
    if orig.count(old) != 1:
        print(f"SKIP  {name}: anchor matched {orig.count(old)}x"); bad += 1; continue
    SRC.write_text(orig.replace(old, new, 1))
    try:
        proc = subprocess.run([".venv/bin/python", "-m", "pytest", TEST, "-p", "no:warnings",
                               "-q", "--tb=no"], capture_output=True, text=True, timeout=900)
        out = proc.stdout + proc.stderr
        #: a mutant that does not even IMPORT is not a caught mutant, it is a
        #: broken mutant, and it must not be scored as either (one such wrote
        #: itself into this file: `if False:` above a comment is a syntax error,
        #: and every test erroring on collection printed no FAILED line at all).
        if "errors during collection" in out or "SyntaxError" in out or "IndentationError" in out:
            print(f"BROKEN  {name}: the mutant does not parse"); bad += 1; continue
    finally:
        SRC.write_text(orig)
    caught = sorted(re.findall(r"^FAILED \S+::(\S+)", out, re.M)
                    + re.findall(r"^ERROR \S+::(\S+)", out, re.M))
    if caught:
        print(f"caught  {name}\n          by {', '.join(caught)}")
    else:
        print(f"NOT CAUGHT  {name}  <-- a hole"); bad += 1
sys.exit(1 if bad else 0)
