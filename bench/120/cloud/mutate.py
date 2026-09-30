"""Task 120's mutation audit: each mutant edits console/index.html once, runs
the SPA suite, reads anchored FAILED lines, and restores the file; the bundle's
sha256 is asserted identical at the end. The unmutated suite runs first and
must be green, or the audit stops (CLAUDE.md, a failing baseline proves nothing).

    uv run --no-sync python bench/120/cloud/mutate.py
"""
import hashlib
import pathlib
import re
import subprocess
import sys

B = pathlib.Path("console/index.html")
ORIG = B.read_bytes()
SHA = hashlib.sha256(ORIG).hexdigest()

MUTANTS = [
    ("the dot ignores the engines", 'for (const e of h.engines || []) {', 'for (const e of []) {'),
    ("boot never starts the dot", "  startHealthDot();        // task 120",
     "  // startHealthDot();        // task 120"),
    ("Overview draws its own brain chip again", "    healthDot(h);            // task 120",
     '    $("#c-brain").lastChild.textContent = "brain " + h.status;'),
    ("the key's order is swapped", 'return t.speaker_epoch + ":" + t.turn_seq + ":" + t.speaker;',
     'return t.speaker + ":" + t.turn_seq + ":" + t.speaker_epoch;'),
    ("the form posts the bare tag", "relabelForm(key, x.session_id, load)",
     "relabelForm(x.speaker, x.session_id, load)"),
    ("the page polls and wipes a typed name",
     "  load();\n  return null;\n}});\n\n//: The binding key",
     "  load();\n  every(15000, load);\n  return null;\n}});\n\n//: The binding key"),
    ("the relabel suffix is not a route", '+ "/relabel",', '+ "/relabelx",'),
    ("a bare second use of the speakers prefix", "function speakerKey(t) {",
     'function speakerProbe(k) { return api("/api/speakers/" + k); }\nfunction speakerKey(t) {'),
    ("worstOf picks the best reading (look-only: no text check can see it)",
     "LEVEL_RANK[p.level] > LEVEL_RANK[w]", "LEVEL_RANK[p.level] < LEVEL_RANK[w]"),
]


def run() -> int:
    argv = [sys.executable, "-m", "pytest", "-p", "no:randomly", "-rA",
            "tests/contract/test_console_spa.py"]
    out = subprocess.run(argv, capture_output=True, text=True).stdout
    return len(re.findall(r"^FAILED ", out, re.M))


base = run()
print(f"unmutated: {base} failed")
assert base == 0, "the baseline is red; the audit proves nothing"
caught = 0
for name, a, b in MUTANTS:
    src = ORIG.decode()
    assert src.count(a) == 1, (name, src.count(a))
    B.write_text(src.replace(a, b, 1), encoding="utf-8")
    n = run()
    caught += n > 0
    print(f"{'CAUGHT' if n else 'SURVIVED'} ({n} failed): {name}")
    B.write_bytes(ORIG)
assert hashlib.sha256(B.read_bytes()).hexdigest() == SHA
print(f"{caught} of {len(MUTANTS)} caught; bundle sha256 restored {SHA[:16]}")
