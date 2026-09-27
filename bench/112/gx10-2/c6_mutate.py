"""C.6's mutation audit. Baseline FIRST, and a red baseline STOPS the run.

A failing baseline proves nothing and looks exactly like a run that proves
everything (task 112's entity pages: six mutants scored as caught with none
tested). Every file is snapshotted at THIS harness's start and diffed against
that snapshot at the end, because a harness that restores a file can un-write
work landed since an older snapshot.
"""
import os, pathlib, subprocess, sys, time

F = {"dv": pathlib.Path("brain/src/brain/console/domain_views.py"),
     "spa": pathlib.Path("console/index.html")}
SNAP = pathlib.Path(sys.argv[1])
SNAP.mkdir(parents=True, exist_ok=True)
OK = {}
for k, f in F.items():
    OK[k] = f.read_text()
    (SNAP / f"{k}.c6").write_text(OK[k])

TC = "tests/contract/test_console_curiosity_census.py"
TS = "tests/contract/test_console_spa.py"
TD = "tests/contract/test_console_domains.py"

def write(f: pathlib.Path, text: str) -> None:
    """Write a source file so the next interpreter RECOMPILES it.

    CPython validates a `.pyc` on (source mtime in whole seconds, source size),
    so a mutant that swaps bytes without changing the length -- `<=` for `>=`,
    which is most of the interesting ones -- and lands in the same second as the
    previous write is run from the PREVIOUS COMPILE. This harness reported
    "HOLE the last-day filter is inverted" for a mutant the named test catches
    on its own, and the same mechanism can make a later baseline red from a
    mutant's leftover bytecode, so the file's stamp is pushed forward and the
    stale bytecode removed on every write.
    """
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
 # 1. the whole point: a writerless prefix reports a count
 ("a no-writer prefix reports 0 instead of null", "dv",
  '''            out.update({"n": None, "newest_age_s": None, "oldest_age_s": None,
                        "last_day": None, "no_stamp": None, "row_writers": [],
                        "reason": spec["reason"]})''',
  '''            out.update(tallies[name].row())
            out["reason"] = spec["reason"]''',
  "test_a_prefix_with_no_writer_answers_null_and_the_reason", TC),
 # 2. the discriminating row: the hyphen falls off the prefix match
 ("the arm prefix match drops the hyphen", "dv",
  '        if prefix and body.startswith(prefix):',
  '        if prefix and body.startswith(prefix.rstrip("-")):',
  "test_a_plain_slug_beginning_with_a_faculty_name_is_not_an_arm", TC),
 # 3. the age comes from the payload, which a writer's `now` can forge
 ("the age is read from the payload, not the column", "dv",
  '        age = _age(row.get("updated_at") or row.get("ts"), now)',
  '        age = _age(_payload(row).get("last_touched_ts") or row.get("updated_at"), now)',
  "test_the_ages_and_the_last_day_count", TC),
 # 4. the day filter inverted
 ("the last-day filter is inverted", "dv",
  '        if age <= DAY_S:', '        if age >= DAY_S:',
  "test_the_ages_and_the_last_day_count", TC),
 # 5. a row with no readable stamp vanishes from the count
 ("an unstamped row is dropped from the count", "dv",
  '''        if age is None:''', '''        if age is None:
            self.n -= 1''',
  "test_a_row_with_an_unreadable_stamp_is_counted_and_not_aged", TC),
 # 6. the key reaches the response
 ("the census carries the keys", "dv",
  '        "buckets": buckets,', '        "buckets": buckets, "keys": [r.get("key") for r in rows],',
  "test_the_census_counts_by_prefix_and_returns_no_key", TC),
 # 7. a payload value reaches the response
 ("a render row carries its values, not its field names", "dv",
  '            "fields": sorted(k for k in body if isinstance(k, str))[:40],',
  '            "fields": sorted(str(v) for v in body.values())[:40],',
  "test_the_two_render_rows_are_read_and_reverie_has_a_writer", TC),
 # 8. reverie's render row drops out again
 ("the reverie render row is dropped", "dv",
  '''    {"key": "mind.reverie", "writer": "mind.reverie",''',
  '''    {"key": "mind.curiosity_decay", "writer": "mind.curiosity",''',
  "test_the_two_render_rows_are_read_and_reverie_has_a_writer", TC),
 # 9. a capped scan passes itself off as a population
 ("a capped scan is not declared", "dv",
  '                                order="key", limit=CURIOSITY_SCAN + 1))',
  '                                order="key", limit=CURIOSITY_SCAN))',
  "test_a_capped_scan_says_so_instead_of_passing_off_a_count", TC),
 # 10. an unexpected row under a writerless prefix is swallowed
 ("an unexpected row is swallowed", "dv",
  '''            if found:
                out["unexpected_rows"] = found''',
  '''            if False:
                out["unexpected_rows"] = found''',
  "test_a_row_under_a_writerless_prefix_is_surfaced_not_swallowed", TC),
 # 11. the empty store loses the difference between 0 and no writer
 ("every bucket is null on an empty store", "dv",
  '        else:\n            out.update(tallies[name].row())',
  '        else:\n            out.update(tallies[name].row() if tallies[name].n\n'
  '                       else {"n": None, "newest_age_s": None, "oldest_age_s": None,\n'
  '                             "last_day": None, "no_stamp": None, "row_writers": []})',
  "test_the_census_over_an_empty_store", TC),
 # 12. the faculty is taken from the writer column
 ("the faculty is read off the writer column", "dv",
  '''            out.update(tallies[name].row())''',
  '''            out.update(tallies[name].row())
            out["faculty"] = (sorted(tallies[name].writers) or [None])[0]''',
  "test_the_writer_column_is_not_the_faculty", TC),
 # 13. the SPA draws the null count
 ("the card formats a null count", "spa",
  '''                if (b.n === null || b.n === undefined) {''',
  '''                if (false) {''',
  "test_the_curiosities_card_takes_the_no_writer_path_before_the_count", TS),
 # 14. the SPA stops naming the writer it was told did not exist
 ("the reverie card drops the writer it names", "spa",
  '''              " Written by ", el("code", null, row.writer || "?"), " at ",''',
  '''              " Written by ", el("code", null, "?"), " at ",''',
  "test_the_reverie_card_names_the_writer_it_was_told_did_not_exist", TS),
 # 15. the domain reason stops pointing at the capability that now exists
 ("the domain reason no longer names the route", "dv",
  '''                           "`GET /api/mind/curiosities` is that scan",
                  "what": "open questions it has not resolved"},''',
  '''                           "a scan that does not exist yet",
                  "what": "open questions it has not resolved"},''',
  "test_a_domain_needing_a_capability_says_so_rather_than_showing_zero", TD),
]

holes = broken = 0
for name, which, a, b, test, tf in M:
    r0 = run(tf, test)
    if r0.returncode != 0:
        print(f"BASELINE RED for {test}\n" +
              "\n".join(l for l in r0.stdout.splitlines()
                        if l.startswith(("FAILED ", "ERROR "))))
        sys.exit(2)
    if a not in OK[which]:
        print(f"BROKEN  {name}: anchor not found in {which}"); broken += 1; continue
    write(F[which], OK[which].replace(a, b, 1))
    r = run(tf, test)
    write(F[which], OK[which])
    print(("HOLE    " if r.returncode == 0 else "caught  ") + name)
    holes += r.returncode == 0

for k, f in F.items():
    write(f, OK[k])
    assert f.read_text() == (SNAP / f"{k}.c6").read_text(), f"{k} not restored"
print(f"\n{len(M)} mutants, {holes} hole(s), {broken} broken")
sys.exit(1 if holes or broken else 0)
