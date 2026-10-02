"""Task 132's mutation audit: the parser, the vocabulary, the confirm, the fold.

`bench/131/mutate_131b.py`'s shape, which is `bench/112/gx10-2/c6_mutate.py`'s:
the BASELINE runs first and a red one stops the run, every write drops the
module's `.pyc` and pushes the source mtime forward (CPython validates bytecode
on mtime-in-whole-seconds and size, and most of these mutants keep the length),
and each file is diffed against a snapshot taken at this harness's own start.
"""
import os
import pathlib
import subprocess
import sys
import time

F = {"gist": pathlib.Path("perception/src/perception/gist.py")}
SNAP = pathlib.Path(sys.argv[1])
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.132").write_text(OK[k])

T = "tests/rules/test_gist_structured.py"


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
 # 1. the lines are left in the sentence, which puts them in front of the model
 ("the structured lines are not stripped from the sentence", "gist",
  '            kept.append(line)\n            continue\n        key, value',
  '            kept.append(line)\n            continue\n'
  '        kept.append(line)\n        key, value',
  "test_the_scene_line_renders_the_SENTENCE_and_no_structured_text"),
 # 2. the vocabulary opens: a word outside the enum becomes the activity
 ("the enum is not closed", "gist",
  '            if word in ACTIVITIES:\n                activity = word',
  '            if word:\n                activity = word',
  "test_a_word_outside_the_enum_is_unknown_AND_is_recorded"),
 # 3. the number is clamped instead of refused
 ("an out-of-range number is clamped, not refused", "gist",
  '                if 0.0 <= found <= 1.0:\n                    interruptible = found',
  '                interruptible = min(1.0, max(0.0, found))',
  "test_the_number_is_in_RANGE_or_it_is_unknown"),
 # 4. the confirm publishes the first reading
 ("one gist is enough to change the activity", "gist",
  '        if self.pending_n >= self.need:',
  '        if self.pending_n >= 1:',
  "test_a_change_needs_TWO_consecutive_gists"),
 # 5. the confirm accepts a word outside the enum
 ("the confirm is a bypass of the vocabulary", "gist",
  '        word = activity if activity in ACTIVITIES else ACTIVITY_UNKNOWN',
  '        word = activity',
  "test_a_word_outside_the_enum_cannot_be_confirmed_into_the_value"),
 # 6. a failed call votes, so an outage reads as a change
 ("a failed call votes in the confirm", "gist",
  '            self.activity.offer(result.activity)',
  '            self.activity.offer(result.activity)\n        else:\n'
  '            self.activity.offer(ACTIVITY_UNKNOWN)',
  "test_a_failed_call_does_not_vote_in_the_confirm"),
 # 7. the fold publishes the LAST reading instead of the confirmed one
 ("the fold publishes the unconfirmed reading", "gist",
  '                ACTIVITY_KEY: self.activity.value,',
  '                ACTIVITY_KEY: self.last_good.activity,',
  "test_the_folds_activity_is_the_CONFIRMED_one_not_the_last_reading"),
 # 8. the cut fragment is stripped anywhere, so prose is deleted
 ("a cut fragment is stripped anywhere, not only at the end", "gist",
  '            if (i == len(lines) - 1 and len(bare) >= 4',
  '            if (len(bare) >= 4',
  "test_a_cut_fragment_is_only_stripped_at_the_END"),
 # 9. the fragment guard drops short words too
 ("a two-letter word is read as a cut key", "gist",
  '            if (i == len(lines) - 1 and len(bare) >= 4',
  '            if (i == len(lines) - 1 and len(bare) >= 1',
  "test_a_short_word_is_never_read_as_a_cut_key"),
 # 10. THE ANCHOR ALONE IS EQUIVALENT and is named, not closed: `re.match`
 #     anchors by itself, so dropping the `^` changes nothing about behaviour.
 #     It stays in the pattern as the second guard. Driven here against the
 #     source assertion, which is the only check that can see it.
 ("the pattern loses its `^` (EQUIVALENT under `re.match`; the test that sees "
  "it is the source one)", "gist",
  'r"^\\s*[-*]?\\s*(activity|interruptible)\\s*[:=]\\s*(.*)$", re.IGNORECASE)',
  'r"\\s*[-*]?\\s*(activity|interruptible)\\s*[:=]\\s*(.*)$", re.IGNORECASE)',
  "test_the_anchor_and_the_match_are_BOTH_guards"),
 # 10b. BOTH guards removed in ONE mutant, which is the only form that eats a
 #      sentence: the anchor comes off the pattern and the call becomes
 #      `search` in the same replacement.
 ("the anchor AND the match are gone, so a sentence is eaten", "gist",
  '        match = _STRUCTURED_LINE.match(line)',
  '        match = re.compile(_STRUCTURED_LINE.pattern.lstrip("^"),\n'
  '                           re.IGNORECASE).search(line)',
  "test_a_sentence_that_CONTAINS_the_key_AND_A_COLON_is_not_eaten"),
 # 10c. the call switches to `search` with the anchor still there: also
 #      equivalent, and the source test is again the one that sees it.
 ("the call switches to `search` (the `^` still guards it)", "gist",
  '        match = _STRUCTURED_LINE.match(line)',
  '        match = _STRUCTURED_LINE.search(line)',
  "test_the_anchor_and_the_match_are_BOTH_guards"),
 # 11. `activity_raw` is unbounded, so the ledger row can carry prose
 ("the recorded word is unbounded", "gist",
  '                activity_raw = word[:32]',
  '                activity_raw = word',
  "test_the_recorded_word_is_bounded_so_the_row_cannot_carry_prose"),
 # 12. an answer with no sentence folds anyway, rendering an empty Scene line
 ("an answer with no sentence is folded", "gist",
  '            result.ok = bool(text)\n',
  '            result.ok = bool(raw)\n',
  "test_an_answer_that_is_ONLY_the_two_lines_is_not_ok_and_is_not_folded"),
 # 13. the row carries the description
 ("the ledger row carries the sentence", "gist",
  '            "chars": len(result.text),',
  '            "chars": len(result.text), "text": result.text,',
  "test_the_call_row_carries_the_enum_the_number_and_NO_description"),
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
    assert f.read_text() == (SNAP / f"{k}.132").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s), {broken} broken")
sys.exit(1 if holes or broken else 0)
