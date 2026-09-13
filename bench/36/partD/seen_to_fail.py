"""Task 36 Part D: run each new assertion once against code that must fail it.

A mutation is applied to a COPY of the perception package under the scratchpad
and put first on PYTHONPATH; the real tree is never edited, and the live
perception process (PID 43402) is never touched.
"""
import pathlib, shutil, subprocess, sys

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
SRC = REPO / "perception" / "src" / "perception"
SCR = pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad")
MUT = SCR / "mutant"
TEST = "tests/rules/test_perception_tombstone_writes.py"

MUTATIONS = [
    ("M1 room._set_entity does not resolve the tombstone", "room.py",
     "        target = self._redirect(key)\n        if target != key:\n            self.counters.retired_entity_writes += 1",
     "        target = key\n        if target != key:\n            self.counters.retired_entity_writes += 1"),
    ("M2 room._ledger_event does not resolve the tombstone", "room.py",
     "            target = self._redirect(key)\n            if target != key:\n                self.counters.retired_events += 1",
     "            target = key\n            if target != key:\n                self.counters.retired_events += 1"),
    ("M3 the redirect count is never published to the ledger", "room.py",
     "        if not (self._redirected_entity_writes or self._redirected_events):\n            return",
     "        if True:\n            return"),
    ("M4 load_gallery drops the merged_into pointer again", "gallery.py",
     "            retired[key] = into\n            continue",
     "            continue"),
    ("M5 canonical_key redirects EVERYTHING (over-firing)", "gallery.py",
     "        current = str(key)\n        seen = {current}",
     "        return 'id:Ryan'\n        current = str(key)\n        seen = {current}"),
    ("M6 the state entry does not move with the bank", "persons_store.py",
     "    carried = 0\n    for pid in sorted(retired):",
     "    carried = 0\n    for pid in ():"),
    ("M8 a departure on a retired key is redirected blindly", "room.py",
     "                if target != key and target in live_targets:\n                    self.counters.retired_departures_dropped += 1\n                    continue",
     "                if target != key and target in live_targets:\n                    self.counters.retired_departures_dropped += 1"),
    ("M7 a consolidate merge leaves no retirement behind", "persons.py",
     '                self.merged[gone.pid] = {\n                    "pid": gone.pid, "into": keep.pid, "at": now,',
     '                _unused = {\n                    "pid": gone.pid, "into": keep.pid, "at": now,'),
]

def reset():
    shutil.rmtree(MUT, ignore_errors=True)
    MUT.mkdir(parents=True)
    shutil.copytree(SRC, MUT / "perception")

for name, filename, old, new in MUTATIONS:
    reset()
    path = MUT / "perception" / filename
    text = path.read_text()
    assert text.count(old) == 1, (name, filename, text.count(old))
    path.write_text(text.replace(old, new, 1))
    print("=" * 72)
    print(name, f"  [{filename}]")
    print("=" * 72)
    out = subprocess.run(
        ["uv", "run", "--no-sync", "pytest", TEST, "-q", "--no-header",
         "-x" if False else "--tb=line"],
        cwd=REPO, capture_output=True, text=True,
        env={**__import__("os").environ, "PYTHONPATH": str(MUT)})
    tail = [ln for ln in out.stdout.splitlines() if ln.strip()]
    print("\n".join(tail[-14:]))
    print()
reset()
print("mutant tree restored to the real sources")
