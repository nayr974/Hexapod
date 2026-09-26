#!/usr/bin/env python3
"""TASK 110 PART A.2: the arms, on ROUND THREE'S MACHINERY.

`prereg-a.md` is the sealed rule.  This file only executes it, and it does not
rebuild the harness: it IMPORTS `bench/94/gx10-1/style_bench_r3.py` for the
four-clause quiet gate, the he-spoke detection, the `_count` keep rule, the
rotation, `build_assembler`, `make_body`, `send`, `wait_idle`, `wait_for_him`,
`drive_clause4` and THE FIXED SYNTHETIC CONTEXT VERBATIM, and it imports
`classify4.py` (the reference axis), `classify3` via `instrument_109` (the
existing axes), `build_set_110.py` (the sealed set and its `BENCH_CONTEXT`),
`power_110.py` (the power machinery) and `leakcheck_110.py` (the pre-flight's
leak check).  `bench/109/gx10-1/style_bench_109.py` is the worked example of
importing round three; this file follows its shape and says, below, every
place it had to go further.

WHY IT GOES FURTHER THAN 109's FIVE SUBSTITUTIONS
-------------------------------------------------
109 B's arms differed only in DATA (a prompt tree and a sampler), so it could
substitute five names and call `style_bench_r3.main()`.  110's arms differ in
two things round three's loop has no seam for:

  1. **Every unit carries its own R** -- the robot's real archived reply --
     as the last line of the history region.  Round three's loop builds one
     assembler per arm ONCE and sends 36 prompts through it; here the history
     region changes per unit and must be re-sealed per (arm, unit).
  2. **Arm B.1 is selected by an ENVIRONMENT VARIABLE READ AT CALL TIME**
     (`align.align_head()`, `align.py:156,168-169`), so the value has to be
     set while THIS process renders that arm's filler and unset while it
     renders arm A's, in one process, without leaking between arms.

So the cell loop is written here.  Its DECISIONS are all round three's,
imported and called: `SB.gate`, `SB.wait_for_him`, `SB.wait_idle`, `SB.send`
(whose `clean` flag is the `_count` keep rule, unmodified), `SB.rotate`,
`SB.drive_clause4`, `SB.make_body`, `SB.build_assembler`, `SB.tool_specs`,
`SB.load_env`, `SB.QMAXID`.  Nothing about when a row is kept, when a cell is
dropped or when the gate shuts is re-derived here.

THE ONE THING ROUND THREE'S HARNESS DOES NOT DO, AND WHY THIS ONE MUST
----------------------------------------------------------------------
**The history region is SEALED.**  Round three never called `seal_history`,
because it sent no history-bearing unit that cared where the filler landed.
This bench cares about nothing else: under the live layout (`per_turn`) the
region's own filler -- and with it `ALIGN_HEAD` -- is written by the seal, and
`SessionHistory.region_text()` returns the frozen sealed text
(`history.py:1486-1488`).  Without a seal the region renders as bare lines,
the filler header never lands between R and the user's question, and arm B.1
would be changing a header that sits 1,600 tokens too early.  That is the
layout results 109 B measured (R ends ~1,555 tokens before the end of the
system string, with the header between it and the question), and the seal is
what reproduces it.  Every region is sealed BEFORE the first request goes out,
by the ENGINE's own `/tokenize` through `asm.seal_history(SID, counter)`, and
the per-unit numbers are printed and recorded.

HOW R REACHES THE PROMPT, AND WHAT IS NOT ADDED WITH IT
-------------------------------------------------------
Round three's twelve invented turns are appended VERBATIM (§9: "the fixed
synthetic context ... reused verbatim") and R is appended after them as ONE
MORE assistant row, so the robot's own last line is the last line of the
region.  **No other text enters the prompt**, and that is not a style choice:
the anchor set is `classify4.anchors(R, referring_line, BENCH_CONTEXT)`, the
same three arguments `build_set_110.build()` sealed the set with, so a word
the model could get from any line NOT in `BENCH_CONTEXT` would still count as
an anchor and manufacture UNDERSTOOD.  Adding an invented user line before R
would do exactly that.  The cost of appending rather than replacing is that
the region ends with two robot lines in a row, which the live region never
does; the alternative -- replacing the last invented robot line with R -- puts
R where it reads as the answer to "I'm going to make tea", which is a worse
artefact and modifies a context §9 says is reused verbatim.  The choice is
appending, it is stated here, and `--plan` prints the rendered region's line
count and R's offset so a reader can object to it before a request is spent.

THE ARMS
--------
  A1   the LIVE layout, control draw 1        -- `prompts/` at HEAD, no knob
  A2   the LIVE layout, control draw 2        -- identical request; the null band
  B1   the `ALIGN_HEAD` candidate             -- `BRAIN_ALIGN_HEAD_CONTINUES=1`
                                                 IN THIS PROCESS ONLY
  B2   the recap tail, 2 lines                -- `BRAIN_RECAP_TAIL_LINES=2`
                                                 IN THIS PROCESS ONLY
  B3   brief B.3, head-padding                -- **NOT IMPLEMENTED HERE**

B3 does not exist as code.  Naming it REFUSES the run (exit 7) and says so;
an arm is never silently skipped.

**THE TWO CANDIDATES ARE OPPOSITES AND THEIR ASSERTIONS ARE OPPOSITE.**  B.1
is a CONTENT change at EQUAL token length ABOVE the alignment boundary; B.2
ADDS tokens BELOW it, on purpose, and its own docstring says the alignment
does not move.  Reusing B.1's equality test on B.2 would assert the wrong
thing, so the harness asserts, per arm:

  A1 == A2   system AND user byte-identical.
  B1         system DIFFERS, counts the SAME, differs ONLY by the header
             substitution -- and the USER message is IDENTICAL to arm A's.
  B2         system BYTE-IDENTICAL to arm A's and counting the same (if the
             aligned prefix moves at all the arm is not what its docstring
             says and the run refuses); the USER message differs, is longer,
             carries the recap header arm A does not, recaps exactly the
             number of lines the knob asked for, and SURVIVES `fit_tail` as a
             slot -- the recap is NOT protected, so a recap trimmed under
             budget pressure is an arm that did not run.  **Its cost is
             MEASURED, not assumed**: `counter(user_B2) - counter(user_A)` on
             the engine's own tokenizer, printed in `--dry-run` and carried on
             every row as `uncached_tokens` (`prompt_tokens - cached_tokens`
             from the engine's own usage block) beside TTFT.

**WHAT 2 LINES MEANS ON THIS BENCH'S UNITS, AND IT IS NOT WHAT THE ARM'S
DESCRIPTION SAYS.**  B.2 is described as repeating the robot's last line and
the user's previous one.  Here R is APPENDED to the invented tail (see below),
so the region's last two entries are BOTH the robot's: the invented
`Good call...` line and R.  Measured, not assumed: the dry run prints the
recapped lines' LABELS, and on u01 they read `['Reachy', 'Reachy']`.  R -- the
line the whole bench is about -- is in the recap either way, immediately
before the question, which is the mechanism under test; but results 110 must
not describe this bench's recap as carrying the user's previous line, and
every row carries `recap.labels` so it cannot.  `--recap-lines 3` reaches the
user line if planning wants it; the default is planning's ruling, 2.  **The live brain carries
nothing**: the knob is set in this bench process's own `os.environ`, and the
harness refuses to start (exit 9) if the LIVE brain's environ already carries
it -- arm A would then not be the live layout.

THE 3-OF-5 ROTATION, WHICH IS A DELIBERATE CHOICE AND NOT AN ACCIDENT
----------------------------------------------------------------------
§6 seals five slots and `k = (unit_index*3 + seed_index) mod 5`, where the 5
is the slot count.  With three arms the sealed sequence CANNOT be run, and
there are only two ways to not run it:

  (a) keep `mod 5` and drop the absent arms from each rotated order.  Over the
      five rotations A1 then lands first in three of them, so on 75 cells A1
      is sent first in 45 -- the systematic position effect the rotation
      exists to prevent.  **Refused.**
  (b) rotate over the slots that ARE present: `k = (unit_index*M + seed_index)
      mod L`, `L = len(slots)`, `M = 3` when `gcd(3, L) == 1` and `M = 1`
      otherwise.  At L = 5 this IS the sealed formula, character for
      character; **at L = 4 it is the sealed formula with the slot count
      substituted, `k = (unit*3 + seed) mod 4`**, since 3 is coprime to 4.  At
      L = 3, M = 3 would collapse to `seed_index` alone (every unit rotated
      identically), so M = 1.  **Taken.**

**EXACT BALANCE IS ARITHMETICALLY IMPOSSIBLE AT FOUR SLOTS, AND THE HARNESS
SAYS SO RATHER THAN PRETENDING.**  §6's promise -- "every arm takes every
position exactly 15 times" -- is 75 cells / 5 slots.  Over 3 slots it is 25
each; **over 4 it is 18.75**.  Computed, not asserted: at L = 4 every arm
takes three positions 19 times and one 18, and **the short position is a
DIFFERENT one for each arm** (A1 short at 1, A2 at 2, B1 at 3, B2 at 0), so no
arm is systematically first or last.  The criterion is therefore the tightest
the counts allow -- a spread (max minus min over every arm and position) of at
most 1 -- and the harness **refuses to send** (exit 10) at a spread of 2 or
more.  The table is printed with its totals so the reader checks the
arithmetic rather than the sentence.
A run with fewer than five arms is NOT the sealed sequence, so it also
requires `--partial-sequence` on the command line, prints a banner, and
records `sealed_sequence: false`, `slots_present` and `rotation_mod` on every
row and in the meta.  When B.2 and B.3 exist they are run in ONE sequence with
all five slots; arms are never compared across runs (round three's own
lesson: arm A ninety minutes apart was 2 of 36 identical).

THE CELLS ARE SEED-MAJOR
------------------------
75 cells = 25 units x 3 seeds, sent as three complete passes over the 25 units
rather than three back-to-back draws of each unit.  The unit-level primary is
the majority over its three seeds (§4.2), and a majority taken over three
moments an hour apart survives the slow drift a majority taken over ninety
seconds cannot see.  The rotation is a property of the cell, not of the order,
so the balance above is unaffected.

WHAT EACH ROW CARRIES, AND WHAT IT NEVER CARRIES
-------------------------------------------------
**No text.**  §7.9: a row carries ids, lengths, counts, offsets, class names
and marker labels.  The reply is scored IN THIS PROCESS by
`classify4.row_reading` (which is itself text-free by construction) at
`MIN_ANCHORS` 1 AND 2 -- §5 requires the sensitivity reading beside the
primary and rows with no text cannot be re-scored later -- and then the text
is dropped.  Tool-call ARGUMENTS are dropped too (model-written JSON, and the
row needs only the count and the names).  An engine error keeps its status
line and not its body.  R itself is fetched from the store by id, by column
name, over a `mode=ro` connection, and dies with the process.

`--plan` contacts NO engine, NO network, NO `/proc` and NO other box.  It DOES
read the store read-only, because §7.5 (the set must re-derive) and §7.9 (the
leak check) are store reads and the prereg puts both in the pre-flight; round
three's "touches nothing" is narrowed to that, deliberately, and said here.
`--dry-run` additionally reads the gate, aligns and seals ONE unit per arm and
builds one body per arm -- so it touches the engine's `/tokenize`, `/metrics`
and `/v1/models`, which are reads, and **sends no completion and writes no
row to any store**.

§7.2, THE SEV PAUSE, IS TAKEN BY THE HARNESS
--------------------------------------------
The pause is a FILE the perception tick re-reads every tick, written through
`perception.sev.set_pause`, and it EXPIRES (`PAUSE_MAX_S`, 1,800 s): every
unreadable, absent or expired state is RUNNING, so a bench that dies with it
written cannot blind the robot for longer than half an hour.  The harness
resolves the path FROM THE PERCEPTION PROCESS (two named keys and nothing
else), drives the channel both ways on a temp path under `/dev/shm` before it
trusts it, pauses, RE-ARMS AT EVERY CELL (the re-arm is done by the thing
doing the work, never by a watcher), READS THE STATE BACK onto every row, and
resumes on every exit path this interpreter has.  `--no-pause-sev` runs
without it, prints a §7.2 DEVIATION banner, marks every row, and never clears
a pause it did not write.  The yield before and after is a ledger read and
belongs to A.3; this file records the stamps, not a verdict.

§7.2b THE BRAIN'S CHILD PID IS RECORDED AND A CHANGE REFUSES THE RUN
--------------------------------------------------------------------
Today's near-miss, which is the reason this guard exists.  `brain.service`
declares `RuntimeDirectory=hexapod` with `RuntimeDirectoryPreserve=no`, so
**systemd DELETES `/run/user/1000/hexapod` every time the brain unit stops** --
and §7.2's pause file (`/run/user/1000/hexapod/sev-pause`) lives in it.  So a
**brain restart silently RESUMES SEV**: the reader treats an absent file as
RUNNING by design, which is what makes the pause safe to take from a bench at
all, so there is no exception, no error and no row saying anything happened.  A
run that paused SEV and spanned a restart would keep recording `paused` from
its own earlier read-back -- and the next cell's re-arm would write the file
again, into a freshly recreated directory, and read back `paused` -- while the
engine's ambient load came back underneath an unknown number of cells: a
contaminated population that announces nothing.  On 2026-09-25 SEV was paused
17:47-18:16Z and 20:58-21:19Z against brain restarts at 19:14, 19:46 and
23:27Z; **none overlapped, by luck alone**, and CLAUDE.md now carries the rule:
a bench that pauses SEV records the brain's child pid at its start and end and
refuses its rows if they differ.

So the pid that HOLDS THE STORE OPEN -- round three's `SB.brain_pid()`, the
same resolver `SB.load_env()` reads the environ with, never the `uv run brain`
wrapper and never a second resolution written here -- is read at the start, at
the §7.2 pause, **at every cell** and at the end, carried on every row as
`brain_pid` and in the meta as `brain_pid_guard`, and a change **refuses the
run with exit 13**: the rows are kept and marked `rows_trustworthy=false`, no
row is silently dropped, and no "probably fine" verdict is written.  The guard
runs under `--no-pause-sev` too, because a restart also invalidates every
number this process aligned off that environ.

WHAT WAS DRIVEN BEFORE THIS FILE WAS HANDED OVER, AND WHAT WAS NOT
-------------------------------------------------------------------
A script published unrun is a claim.  Driven on gx10-1, 2026-09-25, by the
author:

  * `--plan` (four arms)                                  exit 0
  * `--dry-run --serve-line <the engine's own>`           exit 0
  * `--arms A1,A2,B1,B2,B3` (an arm that does not exist)  exit 7
  * `--arms A1,C9` (no such arm)                          exit 7
  * `--arms A2,B1,B2` (no control)                        exit 7
  * `--recap-lines 0` (B2 would be arm A renamed)         exit 7
  * EITHER knob exported into the shell                   refused at start-up
  * four slots with neither --plan nor --partial-sequence exit 10
  * the brain's child pid changing during a run          exit 13 (§7.2b,
    driven by a forced pid change, never yet by a real restart)
  * THE CELL LOOP, with `SB.send` STUBBED so no completion was sent: 3 units x
    3 seeds x 4 arms = 36 rows, scored, scrubbed and written, both leak checks
    run, the paired summary computed.  Exit 0.
  * the ARM MATRIX driven to PASS and to FAIL, in the file, at every run:
    B1 against identical arms, a longer header, and a moved tail; B2 against a
    moved prefix, an absent recap, and a recap trimmed out of the fit.
  * B.2's recap driven to FIRE (every unit, at seal time) and to BE ABSENT (a
    region with no entries, which is the first-turn path), and its knob read
    inside and outside `arm_env`.
  * the SEV pause channel driven both ways on a temp path.

Driven on gx10-1, 2026-09-26, when §7.2b was added:

  * `--plan` (four arms), which now carries §7.2b's drive  exit 0
  * `--drive-pid-refusal` (a FORCED pid change)            exit 13
  * §7.2b in the pre-flight, on every `--plan`: the pid holding across four
    reads (passes), the pid CHANGING at the third (refuses, names both pids,
    returns 13), the pid becoming UNRESOLVABLE mid-run (refuses; that is the
    mid-restart shape, the field MISSING rather than wrong), unresolvable at
    the start (refuses before an arm is spent), and a pid that differs from
    the one the environ was read from (refuses).  All five with an INJECTED
    resolver, so `--plan` still reads no /proc.

MEASURED IN THE DRY RUN, on u01, against the live engine's own tokenizer:
B.2's recap costs **65 uncached tokens** and 254 chars (its docstring says ~50
to 150), the aligned prefix does NOT move (17,600 tokens and the same sha256
on arms A1, A2 and B2), and B.1's two headers count 33 tokens each.

NOT driven: one real completion.  **No arm of this bench has been sent**, the
live SEV has never been paused by its author, and the `--pause-sev` path has
been exercised only against a temp file.

DO NOT RUN THIS FILE WITHOUT `--plan` OR `--dry-run` UNTIL THE BENCH WINDOW IS
OPEN (the harness pauses SEV itself, §7.2).  `--plan` and `--dry-run` are the modes it was
authored under; no arm of it has been sent by its author.
"""
from __future__ import annotations

import argparse
import atexit
import contextlib
import hashlib
import io
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import time

REPO = "/home/ryan/Repos/Hexapod"
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, REPO + "/bench/94/gx10-1")
sys.path.insert(0, str(HERE))

import build_set_110 as BS  # noqa: E402  the sealed set and its BENCH_CONTEXT
import classify4 as C4  # noqa: E402  the reference axis (three-class rides in it)
import leakcheck_110 as LC  # noqa: E402  imported so --plan fails if it cannot load
import power_110 as PW  # noqa: E402  the power machinery
import style_bench_r3 as SB  # noqa: E402  the harness, imported not rebuilt

PY = sys.executable
SET = HERE / "set-110.json"
PREREG = HERE / "prereg-a.md"
PROMPTS_DIR = pathlib.Path(REPO) / "prompts"

#: The bench's own session id.  The Pi does not speak it and nothing is
#: written to `turns` under it: the harness never persists a turn at all.
SID = "bench-style-110a"

#: THE ARM TABLE.  `env` is what this PROCESS sets while that arm's prefix,
#: its region seal and its body are rendered.  `None` means the arm does not
#: exist as code and naming it is a refusal, never a skip.
NOT_BUILT = "NOT_BUILT"
ARMS_110: dict[str, tuple[str, object]] = {
    "A1": ("A1 control draw 1 (the LIVE layout, today's ALIGN_HEAD)", {}),
    "A2": ("A2 control draw 2 (identical request -- the null band)", {}),
    "B1": ("B1 the ALIGN_HEAD candidate (BRAIN_ALIGN_HEAD_CONTINUES=1)",
           {"BRAIN_ALIGN_HEAD_CONTINUES": "1"}),
    "B2": ("B2 the recap tail, 2 lines inside the UNCACHED tail "
           "(BRAIN_RECAP_TAIL_LINES=2)",
           {"BRAIN_RECAP_TAIL_LINES": "2"}),
    "B3": ("B3 brief B.3: head-padding within the open block", NOT_BUILT),
}
SEALED_SLOTS = ["A1", "A2", "B1", "B2", "B3"]          # §6, the sealed five
DEFAULT_ARMS = "A1,A2,B1,B2"                           # what exists today

#: Every environment key any arm sets.  The context manager clears ALL of them
#: for every arm and sets only that arm's, so a value cannot survive into the
#: next arm; the list is here rather than derived at the call site so a new arm
#: cannot add a key the cleaner does not know about.
ARM_ENV_KEYS = sorted({k for _l, e in ARMS_110.values()
                       if isinstance(e, dict) for k in e})

SEEDS_PER_UNIT = PW.SEEDS_PER_UNIT                      # 3, odd, imported
N_UNITS = 25                                            # §4.2, the sealed n


# --------------------------------------------------------------- the seeds --
def seed_of(unit_index: int, seed_index: int) -> int:
    """Distinct per cell, identical across arms within a cell.

    The design is PAIRED (§4.1): every arm in a cell sends the same R, the
    same referring line and the same seed, so the only thing that differs is
    the layout.  Deterministic, so `--plan` prints the seed every request will
    carry and a re-run sends the same ones.
    """
    return 110_000 + unit_index * 100 + seed_index


def rotation_multiplier(n_slots: int) -> int:
    """`M` in `k = (unit*M + seed) mod L`.  3 when it is coprime to L, else 1.

    At L = 5 this returns 3 and the formula IS §6's, character for character.
    At L = 3, M = 3 would make `k` depend on the seed alone, so every unit
    would be rotated identically; M = 1 restores a Latin square over units and
    seeds both.  See the module docstring.
    """
    return 3 if (3 % n_slots) else 1


# --------------------------------------------------- the arm's environment --
@contextlib.contextmanager
def arm_env(arm: str):
    """Set exactly this arm's knobs for the duration, restore exactly after.

    `align.align_head()` reads `BRAIN_ALIGN_HEAD_CONTINUES` AT CALL TIME, so
    an arm is selected by the environment of the process at the moment the
    filler is rendered -- once when `align()` pads the bootstrap and the
    prelude, and once more when `seal_history` pads the region.  Both happen
    inside this manager.  The restore is in a `finally`, so a raise inside an
    arm cannot leave the next arm running under the wrong header.
    """
    want = ARMS_110[arm][1]
    if not isinstance(want, dict):
        raise SystemExit(f"arm {arm} does not exist as code; this is a bug")
    before = {k: os.environ.get(k) for k in ARM_ENV_KEYS}
    try:
        for k in ARM_ENV_KEYS:
            os.environ.pop(k, None)
        for k, v in want.items():
            os.environ[k] = v
        yield
    finally:
        for k, v in before.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def assert_env_is_clean(where: str) -> None:
    """No arm's knob may be set outside `arm_env`.

    Driven at start-up as well: if the OPERATOR exported the knob, arm A would
    not be the live layout and every number would be a comparison of the
    candidate against itself.
    """
    live = {k: os.environ[k] for k in ARM_ENV_KEYS if k in os.environ}
    if live:
        raise SystemExit(
            f"REFUSING ({where}): {sorted(live)} is set in this process's "
            f"environment outside an arm.  Arm A would not be the live layout. "
            f"Unset it and run again; the harness sets it per arm itself.")


# ------------------------------------------------------- the prompt tree ----
def prompt_tree_seal() -> dict:
    """§7.7: the prompt tree must not move under the bench.

    Round three asserted it by rebuilding its substituted trees against a
    recorded `head_sha256`; every arm here is HEAD itself, so there is nothing
    to substitute and the assertion is the other one available: every file
    under `prompts/` by sha256, and `AGENTS.md` identical to `git show
    HEAD:prompts/AGENTS.md`.  A dirty working tree is a different body from
    the commit the results will name, so it refuses.
    """
    shas = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(PROMPTS_DIR.glob("*.md"))}
    if "AGENTS.md" not in shas:
        raise SystemExit(f"no AGENTS.md under {PROMPTS_DIR}")
    head = subprocess.run(["git", "-C", REPO, "show", "HEAD:prompts/AGENTS.md"],
                          capture_output=True, check=True).stdout
    head_sha = hashlib.sha256(head).hexdigest()
    if head_sha != shas["AGENTS.md"]:
        raise SystemExit(
            "prompts/AGENTS.md in the working tree is not HEAD's.  Arm A must "
            "be the body the robot runs and the results must be able to name a "
            "commit for it.  Refusing.")
    commit = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=True).stdout.strip()
    return {"shas": shas, "head_sha256": shas["AGENTS.md"], "head_commit": commit,
            "note": ("every arm is `prompts/` at HEAD; AGENTS.md matches "
                     "`git show HEAD:prompts/AGENTS.md` byte for byte")}


# ------------------------------------------------------------- the sealed ---
_SHA_ROW = re.compile(r"^\|\s*`([^`]+)`[^|]*\|\s*`([0-9a-f]{64})`\s*\|\s*$")


def sealed_shas() -> dict[str, str]:
    """The two sha256 tables in `prereg-a.md`, parsed, not retyped.

    §7.6: if any sealed or imported instrument differs, the numbers are not
    the ones the rule was written for.  Parsing the rule rather than copying
    its hashes here means there is one copy of each hash and it is the sealed
    one.
    """
    out: dict[str, str] = {}
    for line in PREREG.read_text().splitlines():
        m = _SHA_ROW.match(line.strip())
        if m:
            out[m.group(1).strip()] = m.group(2)
    if len(out) < 14:
        raise SystemExit(f"prereg-a.md yielded only {len(out)} sha rows; the "
                         f"tables moved and this check would be vacuous")
    return out


def check_sealed(verbose: bool = True) -> list[str]:
    """Every sealed and imported artefact against §Artefacts.  Names the bad."""
    bad = []
    for name, want in sorted(sealed_shas().items()):
        path = (HERE / name) if "/" not in name else (pathlib.Path(REPO) / name)
        if not path.exists():
            bad.append(f"{name}: MISSING")
            continue
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != want:
            bad.append(f"{name}: {got[:16]} against sealed {want[:16]}")
        elif verbose:
            print(f"    ok   {name:<44} {got[:16]}")
    return bad


# ---------------------------------------------------------- the pre-flight --
def run(cmd: list[str]) -> tuple[int, str]:
    """A child's EXIT STATUS, read from the child and never from `$?` after a
    pipe.  Its output is captured and printed on failure only."""
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr)


def preflight(*, verbose: bool = True) -> dict:
    """Not one request goes out until this passes, and it runs in `--plan`.

    A pre-flight that only runs when an arm is about to be spent has never
    been read by the person who wrote it (round three's own line).
    """
    print("=" * 78)
    print("TASK 110 A.2 PRE-FLIGHT")
    print("=" * 78)
    out: dict = {"at": SB.iso()}
    fails: list[str] = []

    print("  §7.6 the sealed sha256s, parsed from prereg-a.md:")
    bad = check_sealed(verbose)
    out["sealed_bad"] = bad
    if bad:
        fails += [f"sealed sha: {b}" for b in bad]
        for b in bad:
            print(f"    FAIL {b}")

    checks = [
        ("§7.5 the set re-derives", [PY, str(HERE / "build_set_110.py"), "--verify"]),
        ("§7.5 the classifier against the real set",
         [PY, str(HERE / "drive_set_110.py")]),
        ("receipt 1  classify4 --selftest",
         [PY, str(HERE / "classify4.py"), "--selftest"]),
        ("receipt 5  power_110 --selftest",
         [PY, str(HERE / "power_110.py"), "--selftest"]),
        (f"§461/§7.9 leakcheck --selftest ({LC.WINDOW}-char window, driven "
         f"both ways)", [PY, str(HERE / "leakcheck_110.py"), "--selftest"]),
        ("§461/§7.9 leakcheck over every file under bench/110/gx10-1/",
         [PY, str(HERE / "leakcheck_110.py")]),
    ]
    out["checks"] = {}
    for label, cmd in checks:
        t0 = time.monotonic()
        rc, text = run(cmd)
        out["checks"][label] = {"rc": rc, "s": round(time.monotonic() - t0, 2)}
        print(f"    {'ok  ' if rc == 0 else 'FAIL'} {label}  (exit {rc}, "
              f"{out['checks'][label]['s']}s)")
        if rc != 0:
            fails.append(label)
            print("      " + "\n      ".join(text.strip().splitlines()[-12:]))

    try:
        out["prompt_tree"] = prompt_tree_seal()
        print(f"    ok   §7.7 prompts/ at HEAD ({out['prompt_tree']['head_commit'][:12]}), "
              f"{len(out['prompt_tree']['shas'])} files, AGENTS.md "
              f"{out['prompt_tree']['head_sha256'][:16]}")
    except SystemExit as e:
        fails.append(f"§7.7 prompt tree: {e}")
        print(f"    FAIL §7.7 prompt tree: {e}")

    # §7.2b THE BRAIN-CHILD-PID GUARD, DRIVEN.  Offline and injected, so the
    # pre-flight's promise holds: no /proc, no engine, no network.  A guard
    # not seen to refuse is not a guard, and this one is the only thing
    # standing between a brain restart and a population that records `paused`
    # about a file systemd deleted.
    out["brain_pid_guard_drive"] = drive_brain_pid_guard()
    if not out["brain_pid_guard_drive"]["ok"]:
        fails.append("§7.2b the brain-child-pid guard could not be seen to "
                     "refuse")

    # INHERITED FROM ROUND THREE AND RECORDED AS NON-DISCRIMINATING, exactly
    # as 109 B recorded it: `exemplar_guard` scores an EXEMPLAR BLOCK, and no
    # arm here carries exemplars, so it is a check that cannot fail on these
    # arms.  It is left in because removing a passing guard from a harness is
    # a change to the harness; it is NOT cited as a receipt for anything.
    try:
        out["exemplar_guard"] = inherited_guard()
        print(f"    ok   (non-discriminating, inherited) exemplar guard "
              f"PASS={out['exemplar_guard']['PASS']} "
              f"driver={out['exemplar_guard']['driver_ok']}")
    except Exception as e:                                      # noqa: BLE001
        out["exemplar_guard"] = {"error": type(e).__name__}
        print(f"    note (non-discriminating, inherited) exemplar guard could "
              f"not run: {type(e).__name__}")

    out["fails"] = fails
    out["PASS"] = not fails
    print(f"  PRE-FLIGHT {'PASS' if out['PASS'] else 'FAIL ' + str(fails)}")
    return out


def inherited_guard() -> dict:
    """Round three's R.1 pre-flight, on the ONE tree this bench has (HEAD)."""
    import exemplar_guard
    h = pathlib.Path(REPO + "/bench/94/gx10-1")
    blk = (h / "exemplars-X3.md").read_text()
    base = exemplar_guard.load_replies(str(h / "rows.json") + "," + str(h / "rows-r2.json"))
    ctx = json.loads((h / "context-blocks.json").read_text())
    oldx = (h / "exemplars-r1.md").read_text()
    names = frozenset(json.load(open(h / "toolnames-r3.json")))
    tree = exemplar_guard.tree_text([REPO + "/prompts"])
    drv = exemplar_guard._drive(blk, names)
    pf = exemplar_guard.preflight(blk, json.load(open(h / "prompts36.json")), base,
                                  ctx, oldx, tree=tree, tool_names=names,
                                  baseline_arms=("ALL",))
    return {"PASS": bool(pf["PASS"]), "FAILS": pf["FAILS"], "driver_ok": bool(drv["ok"]),
            "recorded_tool_names": sorted(names)}


# ------------------------------------------------------------- the set ------
def load_units(n_units: int) -> list[dict]:
    d = json.loads(SET.read_text())
    if d["n_units"] < n_units:
        raise SystemExit(f"set-110.json holds {d['n_units']} units, {n_units} asked")
    return d["units"][:n_units]


def fetch_r(conn, unit: dict) -> str:
    """R, by id, by COLUMN NAME, over a read-only connection.

    Never `SELECT *`, never `SELECT json`.  The return value is the robot's
    own words: it is put in the prompt and into `anchors()`, and it never
    reaches a file, a print or a row.  §7.5's own check rides here: if R's
    length or its anchor count has moved against the sealed file, R has
    changed under the bench and the run does not start.
    """
    row = conn.execute("SELECT text FROM turns WHERE id=?",
                       (unit["r_turn_id"],)).fetchone()
    if row is None or not row[0]:
        raise SystemExit(f"unit {unit['unit']}: turn {unit['r_turn_id']} is gone")
    text = row[0]
    if len(text) != unit["r_chars"]:
        raise SystemExit(
            f"unit {unit['unit']}: turn {unit['r_turn_id']} is {len(text)} chars, "
            f"the sealed set says {unit['r_chars']}.  R changed under the bench.")
    n = len(C4.anchors(text, unit["line"], BS.BENCH_CONTEXT))
    if n != unit["anchors"]:
        raise SystemExit(
            f"unit {unit['unit']}: anchor set is {n}, the sealed set says "
            f"{unit['anchors']}.  §7.5: the run does not start.")
    return text


# ------------------------------------------------------- the history region --
def region_with_r(r_text: str):
    """Round three's twelve invented turns VERBATIM, then R as the last line.

    `SB.synthetic_rows()` is round three's own list, unmodified; the only
    addition is one assistant row carrying R.  Nothing else enters the prompt
    (see the module docstring: any line outside `BENCH_CONTEXT` would be a
    false anchor).
    """
    from brain.context.history import SessionHistory

    region = SessionHistory(SID, block=SB.BLOCK,
                            max_blocks=int(SB.ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
                            robot_label=SB.ENV["BRAIN_HISTORY_ROBOT_LABEL"],
                            layout=SB.ENV["BRAIN_HISTORY_LAYOUT"])
    rows = SB.synthetic_rows()
    last = rows[-1]
    rows.append({"id": last["id"] + 1, "role": "assistant", "run_id": "bench110-R",
                 "text": r_text, "speaker": None, "ts": last["ts"]})
    added = region.append_rows(rows)
    if added != len(rows):
        raise SystemExit(f"the region took {added} of {len(rows)} rows; the "
                         f"invented tail or R was dropped at ingest")
    if region.entries[-1].label != SB.ENV["BRAIN_HISTORY_ROBOT_LABEL"]:
        raise SystemExit("R is not the last line of the region; the whole "
                         "bench is about that line being last")
    return region


def seal_region(asm, arm: str, r_text: str, counter) -> dict:
    """Install this unit's region on this arm's assembler and SEAL it.

    The seal is what writes the region's filler -- and with it `ALIGN_HEAD` --
    between R and the user's question, which is the layout under test.  It
    runs inside `arm_env`, so the header it writes is the arm's.
    """
    with arm_env(arm):
        region = region_with_r(r_text)
        asm.histories[SID] = region
        reseed = asm.seal_history(SID, counter)
    if reseed is None:
        raise SystemExit(f"arm {arm}: the region did not seal; without a seal "
                         f"the filler never lands between R and the question")
    if region.needs_reseal:
        raise SystemExit(f"arm {arm}: the region wants another seal after one")
    return {"region": region, "blocks": reseed.blocks_after,
            "filler_words": reseed.filler_words, "tokens": region.sealed_tokens,
            "prefix_tokens_after": reseed.prefix_tokens_after,
            "turns": region.turns, "reason": reseed.reason,
            "text_chars": len(region.region_text())}


# ------------------------------------------------ the arm-B1 assertions -----
def header_facts(system: str, align) -> dict:
    """Where the headers are, counted -- never the text around them."""
    return {"chars": len(system),
            "sha256": hashlib.sha256(system.encode()).hexdigest()[:16],
            "today_headers": system.count(align.ALIGN_HEAD),
            "candidate_headers": system.count(align.ALIGN_HEAD_CONTINUES)}


def recap_facts(user: str, asmb) -> dict:
    """What the recap block is, as counts and labels.  Never its text.

    The recapped LINES are the region's own entry lines, so two of them are
    the robot's archived words; the row carries how many there are, what
    label each one wears and how long the block is, and nothing else.
    """
    head = asmb.RECAP_HEAD
    at = user.find(head)
    if at < 0:
        return {"present": False, "lines": 0, "labels": [], "chars": 0,
                "offset": None}
    # The block runs from the header to the blank line the tail renderer puts
    # between slots, or to the end.
    rest = user[at:]
    end = rest.find("\n\n")
    block = rest if end < 0 else rest[:end]
    lines = [ln for ln in block.split("\n")[1:] if ln.strip()]
    return {"present": True, "lines": len(lines),
            "labels": [ln.split(":", 1)[0] if ":" in ln else "?" for ln in lines],
            "line_chars": [len(ln) for ln in lines],
            "chars": len(block), "offset": at,
            "chars_after_block_to_end": len(user) - (at + len(block))}


def drive_recap(asmb) -> dict:
    """B.2's knob and its FIRST-TURN ABSENCE, both driven.

    The recap is absent on a session with no exchange yet, by design.  That
    is exactly the shape of an arm that never fires, so both sides are driven
    before the arm is spent: a region with no entries must yield NO lines, a
    region with entries must yield the number the knob asked for, and the
    knob itself must read 0 outside `arm_env("B2")` and n inside it.
    """
    from brain.context.history import SessionHistory

    n = int(ARMS_110["B2"][1][asmb.RECAP_TAIL_ENV])
    empty = SessionHistory(SID, block=SB.BLOCK,
                           max_blocks=int(SB.ENV["BRAIN_HISTORY_MAX_BLOCKS"]),
                           robot_label=SB.ENV["BRAIN_HISTORY_ROBOT_LABEL"],
                           layout=SB.ENV["BRAIN_HISTORY_LAYOUT"])
    first_turn = empty.recap_lines(n)
    with arm_env("B2"):
        on = asmb.recap_tail_lines()
    with arm_env("A1"):
        off = asmb.recap_tail_lines()
    assert_env_is_clean("after driving the recap knob")
    out = {"n_asked": n, "first_turn_lines": len(first_turn),
           "knob_inside_arm": on, "knob_outside_arm": off,
           "render_of_nothing": asmb.render_recap([])}
    out["ok"] = (not first_turn and on == n and off == 0
                 and out["render_of_nothing"] == "")
    print(f"  B2 RECAP DRIVEN BOTH WAYS: a first turn (no entries) yields "
          f"{len(first_turn)} lines and renders {out['render_of_nothing']!r}; "
          f"the knob reads {on} inside arm_env and {off} outside  -> "
          f"{'it can fire AND can be absent' if out['ok'] else 'BROKEN'}")
    return out


def assert_arms(msgs: dict[str, tuple[str, str]], counter, align, asmb,
                fitted: dict[str, tuple[str, ...]] | None = None,
                *, quiet: bool = False) -> dict:
    """THE ARM MATRIX.  Each arm is asserted for what IT claims, not for what
    the previous arm claimed -- the two candidates are opposites.

    ARM A1/A2   the same request twice: system AND user byte-identical.
    ARM B.1     a CONTENT change at EQUAL token length, ABOVE the boundary:
                the system message differs, counts the same on the engine's
                own tokenizer, differs only by the header substitution -- and
                the USER message is IDENTICAL, because B.1 touches nothing
                below the boundary.
    ARM B.2     the opposite, and reusing B.1's test here would assert the
                wrong thing: the recap ADDS tokens, BELOW the boundary, on
                purpose.  So the SYSTEM message must be BYTE-IDENTICAL to arm
                A's (the docstring says the alignment does not move; if it
                moves at all the arm is not what it says and the run refuses),
                and the USER message must differ, be LONGER, carry the recap
                header arm A does not, and survive the tail fit as a slot --
                a recap trimmed away by `fit_tail` is an arm that did not run.

    The recap's cost is MEASURED here, not assumed: `counter(user_B2) -
    counter(user_A)` on the engine's own tokenizer, with the template overhead
    cancelling between the two.
    """
    checks: list[tuple[bool, str]] = []
    out: dict = {"checked": sorted(msgs)}
    base = "A1" if "A1" in msgs else sorted(msgs)[0]
    sys_a, usr_a = msgs[base]
    empty = counter("")
    out["base_arm"] = base
    out["templated_empty_tokens"] = empty
    out["system_tokens"] = {}
    out["user_tokens"] = {}
    for arm, (s, u) in sorted(msgs.items()):
        out["system_tokens"][arm] = counter(s)
        out["user_tokens"][arm] = counter(u)
        out.setdefault("chars", {})[arm] = {"system": len(s), "user": len(u)}

    if "A2" in msgs and "A1" in msgs:
        checks.append((msgs["A1"] == msgs["A2"],
                       "A1 and A2 render the IDENTICAL request, system AND "
                       "user (the null band is two draws of one body)"))

    if "B1" in msgs:
        sys_b, usr_b = msgs["B1"]
        ta, tb = out["system_tokens"][base], out["system_tokens"]["B1"]
        ha, hb = counter(align.ALIGN_HEAD), counter(align.ALIGN_HEAD_CONTINUES)
        fa, fb = header_facts(sys_a, align), header_facts(sys_b, align)
        out["B1"] = {"A": fa, "B1": fb,
                     "head_tokens_today": ha - empty,
                     "head_tokens_candidate": hb - empty,
                     "head_tokens_today_templated": ha,
                     "head_tokens_candidate_templated": hb,
                     "head_chars_today": len(align.ALIGN_HEAD),
                     "head_chars_candidate": len(align.ALIGN_HEAD_CONTINUES)}
        checks += [
            (sys_a != sys_b, "B1: the rendered prefixes DIFFER"),
            (ta == tb, f"B1: their token counts MATCH on the engine's own "
                       f"tokenizer ({ta} == {tb})"),
            (sys_b == sys_a.replace(align.ALIGN_HEAD, align.ALIGN_HEAD_CONTINUES),
             "B1: the ONLY difference is the header (filler word counts "
             "identical)"),
            (fa["today_headers"] >= 1 and fa["candidate_headers"] == 0,
             f"B1: arm A carries today's header x{fa['today_headers']} and "
             f"none of the candidate"),
            (fb["candidate_headers"] == fa["today_headers"]
             and fb["today_headers"] == 0,
             f"B1: arm B1 carries the candidate x{fb['candidate_headers']} "
             f"and none of today's"),
            (ha == hb, f"B1: the two headers are the same token length on the "
                       f"LIVE engine's tokenizer: {ha - empty} == {hb - empty} "
                       f"tokens (templated {ha} == {hb}, empty {empty}), "
                       f"against {len(align.ALIGN_HEAD)} and "
                       f"{len(align.ALIGN_HEAD_CONTINUES)} CHARS -- it changes "
                       f"content, not length"),
            (usr_a == usr_b, "B1: the USER message is IDENTICAL to arm A's -- "
                             "B.1 changes nothing below the boundary"),
        ]

    if "B2" in msgs:
        sys_c, usr_c = msgs["B2"]
        ta, tc = out["system_tokens"][base], out["system_tokens"]["B2"]
        ua, uc = out["user_tokens"][base], out["user_tokens"]["B2"]
        ra, rc = recap_facts(usr_a, asmb), recap_facts(usr_c, asmb)
        out["B2"] = {"A_recap": ra, "B2_recap": rc,
                     "recap_cost_tokens": uc - ua,
                     "recap_cost_chars": len(usr_c) - len(usr_a),
                     "user_tokens_A": ua - empty, "user_tokens_B2": uc - empty,
                     "knob": ARMS_110["B2"][1]}
        checks += [
            (sys_c == sys_a,
             "B2: the SYSTEM message is BYTE-IDENTICAL to arm A's -- the recap "
             "is BELOW the alignment boundary, so the prefix must not move"),
            (ta == tc, f"B2: the aligned prefix counts the SAME ({ta} == {tc}) "
                       f"-- no re-align, no re-warm"),
            (usr_c != usr_a, "B2: the USER message DIFFERS from arm A's"),
            (len(usr_c) > len(usr_a),
             f"B2: the USER message is LONGER (+{len(usr_c) - len(usr_a)} "
             f"chars)"),
            (uc > ua, f"B2: the recap costs {uc - ua} UNCACHED tokens on the "
                      f"engine's own tokenizer, measured (the docstring says "
                      f"~50 to 150)"),
            (rc["present"] and not ra["present"],
             f"B2: the recap header is in B2's tail and not in arm A's "
             f"(B2 lines {rc['lines']}, labels {rc['labels']})"),
            (rc["lines"] == int(ARMS_110["B2"][1][asmb.RECAP_TAIL_ENV]),
             f"B2: it recaps {rc['lines']} line(s), the knob asked for "
             f"{ARMS_110['B2'][1][asmb.RECAP_TAIL_ENV]}"),
        ]
        if fitted:
            names_c = fitted.get("B2", ())
            names_a = fitted.get(base, ())
            checks += [
                (asmb.RECAP_SLOT in names_c,
                 f"B2: the recap SURVIVED the tail fit as a slot "
                 f"({list(names_c)}) -- it is not protected, so a trimmed "
                 f"recap is an arm that did not run"),
                (asmb.RECAP_SLOT not in names_a,
                 f"B2: arm A's tail carries no recap slot ({list(names_a)})"),
            ]
            if "B1" in fitted:
                checks.append((asmb.RECAP_SLOT not in fitted["B1"],
                               "B2: arm B1's tail carries no recap slot either"))

    out["checks"] = [{"ok": bool(ok), "what": what} for ok, what in checks]
    out["ok"] = all(ok for ok, _ in checks) and bool(checks)
    if not quiet:
        for ok, what in checks:
            print(f"    {'ok  ' if ok else 'FAIL'} {what}")
    return out


def drive_assertion(counter, align, asmb) -> dict:
    """The matrix above, SEEN TO FAIL before it is trusted.

    A checker that has never been run against input built to fail it passes
    for ever (CLAUDE.md, after task 34's `pcm_sec` and task 35's two replay
    rules).  Fabricated pairs, none of them a prompt:

      B.1   the real substitution            -> must pass
            the two arms identical           -> must fail
            a header with words added        -> must fail (tokens and "only
                                                the header")
      B.2   same system, longer user with a  -> must pass
            recap block
            the SYSTEM moved as well         -> must fail (the prefix must not)
            the user identical (knob off)    -> must fail (no recap = no arm)
    """
    sys_a = "SYSTEM\n" + align.ALIGN_HEAD + "the of and to in a is it that for\n"
    usr_a = "## Now\nan invented tail\n\nryan: a question of my own\n"
    recap = (asmb.RECAP_HEAD + "\nrobot: an invented line of no one's\n"
             "ryan: another invented line\n\n")
    b1_good = sys_a.replace(align.ALIGN_HEAD, align.ALIGN_HEAD_CONTINUES)
    b1_long = sys_a.replace(align.ALIGN_HEAD,
                            align.ALIGN_HEAD_CONTINUES.rstrip("\n")
                            + " and several more words than it carries.)\n")
    usr_b2 = usr_a.replace("ryan: a question", recap + "ryan: a question")

    def run(m, fit=None):
        return assert_arms(m, counter, align, asmb, fit, quiet=True)["ok"]

    fit_ok = {"A1": ("now", "user"), "B2": ("now", asmb.RECAP_SLOT, "user")}
    fit_trimmed = {"A1": ("now", "user"), "B2": ("now", "user")}
    out = {
        "b1_must_pass": run({"A1": (sys_a, usr_a), "B1": (b1_good, usr_a)}),
        "b1_must_fail_identical": run({"A1": (sys_a, usr_a),
                                       "B1": (sys_a, usr_a)}),
        "b1_must_fail_longer": run({"A1": (sys_a, usr_a),
                                    "B1": (b1_long, usr_a)}),
        "b1_must_fail_tail_moved": run({"A1": (sys_a, usr_a),
                                        "B1": (b1_good, usr_b2)}),
        "b2_must_pass": run({"A1": (sys_a, usr_a), "B2": (sys_a, usr_b2)},
                            fit_ok),
        "b2_must_fail_prefix_moved": run({"A1": (sys_a, usr_a),
                                          "B2": (b1_good, usr_b2)}, fit_ok),
        "b2_must_fail_no_recap": run({"A1": (sys_a, usr_a),
                                      "B2": (sys_a, usr_a)}, fit_ok),
        "b2_must_fail_recap_trimmed": run({"A1": (sys_a, usr_a),
                                           "B2": (sys_a, usr_b2)}, fit_trimmed),
    }
    out["ok"] = (out["b1_must_pass"] and out["b2_must_pass"]
                 and not any(v for k, v in out.items() if "must_fail" in k))
    print("  ASSERTION MATRIX DRIVEN BOTH WAYS:")
    print(f"    B1 pass={out['b1_must_pass']}  fail cases "
          f"identical={out['b1_must_fail_identical']} "
          f"longer={out['b1_must_fail_longer']} "
          f"tail_moved={out['b1_must_fail_tail_moved']}")
    print(f"    B2 pass={out['b2_must_pass']}  fail cases "
          f"prefix_moved={out['b2_must_fail_prefix_moved']} "
          f"no_recap={out['b2_must_fail_no_recap']} "
          f"recap_trimmed={out['b2_must_fail_recap_trimmed']}")
    print(f"    -> {'each check can pass AND can fail' if out['ok'] else 'BROKEN'}")
    return out


# ------------------------------------------------------------- the plan -----
def cell_plan(units: list[dict], slots: list[str], seeds: int) -> list[dict]:
    """Every request in the run, built BEFORE anything is sent.

    Seed-major: pass 0 over all 25 units, then pass 1, then pass 2.  The
    rotation is a property of the cell and not of the order (docstring).
    """
    L, M = len(slots), rotation_multiplier(len(slots))
    cells: list[dict] = []
    for si in range(seeds):
        for ui, u in enumerate(units):
            k = (ui * M + si) % L
            cells.append({
                "kind": "main", "unit": f"{u['unit']}/s{si}",
                "unit_id": u["unit"], "unit_index": ui, "seed_index": si,
                "prompt_id": u["line_id"], "shape": "REF",
                "r_turn_id": u["r_turn_id"], "r_chars": u["r_chars"],
                "anchors": u["anchors"], "line_id": u["line_id"],
                "line_multipart": u["line_multipart"], "text": u["line"],
                "seed": seed_of(ui, si), "rotation": k, "rotation_mod": L,
                "rotation_multiplier": M, "slots": SB.rotate(slots, k),
            })
    return cells


def balance(cells: list[dict], slots: list[str]) -> tuple[dict, int]:
    """The position table and its SPREAD (max - min over every arm/position).

    Spread 0 is §6's promise -- "every arm takes every position exactly 15
    times" -- and it holds only when the cell count divides by the slot count.
    75 cells over 5 slots is 15 each; over 3 slots it is 25 each; **over 4
    slots it is 18.75, and exactness is arithmetically impossible**.  So the
    criterion is the tightest one the counts allow: spread 1, with the deficit
    landing on a different position for each arm rather than on one arm.  A
    spread of 2 or more is a real imbalance and the harness refuses to send.
    """
    pos: dict = {a: {i: 0 for i in range(len(slots))} for a in slots}
    for c in cells:
        for i, arm in enumerate(c["slots"]):
            pos[arm][i] += 1
    counts = [v for arm in pos for v in pos[arm].values()]
    return pos, (max(counts) - min(counts)) if counts else 0


def print_plan(cells: list[dict], slots: list[str], units: list[dict],
               trees: dict, regions_note: str) -> bool:
    """The whole sequence, printable offline.

    Round three's `print_plan` is NOT reused here: it prints its own tree
    roots and a closing sentence about "the four control draws", and a line
    that says something the run did not do is worse than a line that is not
    printed (CLAUDE.md, after `pkill -x` printed "not used").  The position
    balance it computes is recomputed here and ASSERTED, not only printed.
    """
    print("=" * 78)
    print("THE SEQUENCE, as it will be sent.  No engine has been contacted.")
    print("=" * 78)
    print(f"  prompts/ at HEAD {trees['head_commit'][:12]}; "
          f"AGENTS.md sha256 {trees['head_sha256'][:16]}")
    for name, sha in trees["shas"].items():
        print(f"    prompts/{name:<22} {sha[:16]}")
    print()
    L = len(slots)
    print(f"  arms ({L} of the 5 sealed slots {'/'.join(SEALED_SLOTS)}):")
    for arm in slots:
        print(f"    {arm:<3} {ARMS_110[arm][0]}")
        env = ARMS_110[arm][1]
        print(f"        env set by THIS process while its prefix renders: "
              f"{env if env else '(none -- the live layout)'}")
    for a in SEALED_SLOTS:
        if a in slots:
            continue
        why = ("does not exist as code in this file"
               if ARMS_110[a][1] == NOT_BUILT else "named out of this run")
        print(f"  NOT IN THIS RUN: {a}  -- {why}")
    print()
    print(f"  {len(units)} units x {SEEDS_PER_UNIT} seeds = {len(cells)} cells, "
          f"{len(cells) * L} requests (before re-attempts)")
    print(f"  rotation k = (unit*{cells[0]['rotation_multiplier']} + seed) mod {L}"
          + ("   <- §6's sealed formula exactly" if L == 5 else
             "   <- NOT §6's mod 5: see the module docstring, choice (b)"))
    pos, spread = balance(cells, slots)
    if spread == 0:
        verdict = "EXACT -- every arm at every position equally"
    elif spread == 1:
        verdict = (f"BALANCED TO +/-1 -- {len(cells)} cells do not divide by "
                   f"{L} ({len(cells) / L:.2f} per arm per position), so "
                   f"exactness is arithmetically impossible; every arm is "
                   f"short at a DIFFERENT position")
    else:
        verdict = f"UNEVEN (spread {spread}) -- a position effect in waiting"
    print(f"  position balance: {verdict}")
    print("    arm  " + "".join(f"{i:>6}" for i in range(L)) + "   total")
    for arm in slots:
        row = [pos[arm][i] for i in range(L)]
        print(f"    {arm:<5}" + "".join(f"{v:>6}" for v in row)
              + f"   {sum(row):>5}")
    print("    lead " + "".join(f"{sum(pos[a][i] for a in slots):>6}"
                                for i in range(L))
          + "   (cells at each position; every arm appears in every cell)")
    print()
    print("  the units (R by ID and by LENGTH; no reply text exists in this file):")
    for u in units:
        print(f"    {u['unit']}  turn {u['r_turn_id']:<6} {u['r_chars']:>3} chars  "
              f"{u['r_sentences']} sent  anchors {u['anchors']:>2}  "
              f"{u['line_id']}{'*' if u['line_multipart'] else ' '}")
    print()
    print("  the first six cells in full:")
    for c in cells[:6]:
        print(f"    {c['unit']:<10} seed {c['seed']:<7} rot {c['rotation']} "
              f"-> {' '.join(c['slots'])}")
    print(f"  ... and the last: {cells[-1]['unit']} seed {cells[-1]['seed']} "
          f"rot {cells[-1]['rotation']} -> {' '.join(cells[-1]['slots'])}")
    print()
    print("  " + regions_note)
    print()
    print("  THE POWER LINE (prereg §4, imported from power_110):")
    p_ctrl = 0.625
    for swap in (0.0, 0.05, 0.10):
        n = PW.mcnemar_n(p_ctrl, 0.90, swap=swap)
        print(f"    McNemar exact, p_ctrl {p_ctrl} -> 0.90, swap {swap:.2f}: "
              f"n = {n} units" + ("   <- the sealed n is 25" if swap == 0.10 else ""))
    print(f"    LOST-ASKS is descriptive-only at any n this bench runs: the "
          f"live rate is 1/56, and a clean zero needs "
          f"{PW.rule_of_three(1 / 56)} units (§4.4)")
    return spread


# --------------------------------------------------------------- the row ----
def read_load() -> dict:
    """The box's own load at the send.  Kept whether or not anything asks
    (CLAUDE.md, after three quantities were thrown away in one night)."""
    try:
        la = os.getloadavg()
    except OSError:
        la = (0.0, 0.0, 0.0)
    mem = {}
    try:
        for line in open("/proc/meminfo"):
            k, _, v = line.partition(":")
            if k in ("MemAvailable", "Cached", "MemFree"):
                mem[k] = int(v.split()[0])
    except OSError:
        pass
    try:
        pressure = open("/proc/pressure/memory").read().split("\n")[0].strip()
    except OSError:
        pressure = ""
    return {"loadavg": [round(x, 2) for x in la], "meminfo_kb": mem,
            "pressure_some": pressure}


# ------------------------------------------------------------- §7.2 SEV ----
# "SEV must be paused for the window (task 106 D)."  The channel is a FILE the
# perception tick re-reads every tick (`perception/sev.py:600-660`), written by
# `set_pause`, and it EXPIRES: a file with no deadline dies `PAUSE_MAX_S`
# (1,800 s) after it was written, and every unreadable or expired state is
# RUNNING.  So a harness that crashes cannot blind the robot for longer than
# half an hour, which is the reason this is safe to take from a bench at all.
#
# The path is resolved from the PERCEPTION PROCESS, not from this shell: the
# default is `$XDG_RUNTIME_DIR/hexapod/sev-pause`, and a harness whose
# `XDG_RUNTIME_DIR` differs from the tick's would write a pause nothing reads
# -- a knob's state is read from the running process (CLAUDE.md).  TWO NAMES
# ARE READ FROM THAT ENVIRON AND NOTHING ELSE: a brief that sends an agent at
# an environ without a filter printed the brain's voice key into a transcript
# on 2026-09-24, and perception's environ is no different.  Neither name is a
# secret and both are printed.
SEV_SAFE = ("PERCEPTION_SEV_PAUSE_PATH", "XDG_RUNTIME_DIR")
SEV_WHY = "bench-110-a2 (prereg-a §7.2)"
SEV_ARM_S = 1800.0


def sev_pause_path() -> dict:
    """(path, how) -- the file the LIVE tick reads, resolved from its process."""
    from perception.sev import default_pause_path

    got: dict[str, str] = {}
    try:
        mp = subprocess.run(["systemctl", "--user", "show", "perception.service",
                             "--property=MainPID", "--value"],
                            capture_output=True, text=True, check=True).stdout.strip()
        kids = subprocess.run(["ps", "--ppid", mp, "-o", "pid="],
                              capture_output=True, text=True).stdout.split()
        for pid in [mp] + kids:
            if not pid or pid == "0":
                continue
            try:
                blob = open(f"/proc/{pid}/environ", "rb").read()
            except OSError:
                continue
            for kv in blob.split(b"\0"):
                if not kv:
                    continue
                k, _, v = kv.decode(errors="replace").partition("=")
                if k in SEV_SAFE:          # NAMED, one at a time
                    got.setdefault(k, v)
            if got:
                return {"path": (got.get("PERCEPTION_SEV_PAUSE_PATH")
                                 or os.path.join(got["XDG_RUNTIME_DIR"], "hexapod",
                                                 "sev-pause")),
                        "how": f"from perception.service pid {pid}: {got}",
                        "pid": pid}
    except Exception as exc:                                    # noqa: BLE001
        return {"path": default_pause_path(),
                "how": f"perception's environ unreadable ({type(exc).__name__}); "
                       f"this process's own default"}
    return {"path": default_pause_path(),
            "how": "perception carries neither name; this process's own default"}


def sev_state(path: str) -> dict:
    """One read through the SEALED reader, so the harness and the tick agree."""
    from perception.sev import PauseReader

    return PauseReader(path).read().as_row()


def sev_set(path: str, paused: bool, *, for_s: float | None = None) -> dict:
    """Write and READ BACK.  A mode is proved by the quantity it changes."""
    from perception.sev import set_pause

    set_pause(paused, path=path, why=SEV_WHY, for_s=for_s)
    return sev_state(path)


_RESUMED = {"done": False}


def sev_resume_once(path: str, log=None) -> dict:
    """Clear the pause, once, whatever brought us here.  Idempotent."""
    if _RESUMED["done"]:
        return {"already": True}
    _RESUMED["done"] = True
    try:
        st = sev_set(path, False)
    except Exception as exc:                                    # noqa: BLE001
        line = (f"{SB.iso()}Z RESUME FAILED ({type(exc).__name__}); the "
                f"pause expires on its own within {SEV_ARM_S:.0f}s of its "
                f"last arm")
        print("  " + line)
        if log:
            log.write(line + "\n")
        return {"error": type(exc).__name__}
    print(f"  SEV RESUMED at {SB.iso()}Z -> {st['reason']}")
    if log:
        log.write(f"{SB.iso()}Z RESUMED -> {st['reason']}\n")
    return st


def drive_sev(log) -> dict:
    """The pause channel driven BOTH WAYS on a TEMP path, never the live one.

    It must read paused after a write and running after a clear; a channel
    that has never been seen to do both is a file nobody has proved anything
    about.  `/dev/shm`, so nothing lands on the engine's NVMe.
    """
    import tempfile

    tmp = os.path.join(tempfile.mkdtemp(dir="/dev/shm", prefix="t110-sev-"),
                       "sev-pause")
    before = sev_state(tmp)
    on = sev_set(tmp, True, for_s=60)
    off = sev_set(tmp, False)
    ok = (not before["paused"]) and on["paused"] and (not off["paused"])
    print(f"  SEV PAUSE CHANNEL DRIVEN BOTH WAYS on {tmp}: absent -> "
          f"{before['reason']}, written -> {on['reason']}, cleared -> "
          f"{off['reason']}  -> {'usable' if ok else 'BROKEN'}")
    try:
        os.rmdir(os.path.dirname(tmp))
    except OSError:
        pass
    if log:
        log.write(f"{SB.iso()}Z drove the channel on a temp path: "
                  f"{before['reason']}/{on['reason']}/{off['reason']}\n")
        log.flush()
    return {"before": before, "paused": on, "resumed": off, "ok": ok,
            "path": tmp}


# ------------------------------------- §7.2b THE BRAIN'S CHILD PID GUARD ----
# CLAUDE.md, 2026-09-25: "a bench that pauses SEV records the brain's child
# pid at its start and end and refuses its rows if they differ."  The reason
# is a near-miss of the same day, and it is not really about the brain:
#
#   `brain.service` declares `RuntimeDirectory=hexapod` with
#   `RuntimeDirectoryPreserve=no`, so SYSTEMD DELETES `/run/user/1000/hexapod`
#   every time the brain unit STOPS -- and §7.2's pause file lives in it.  So
#   A BRAIN RESTART SILENTLY RESUMES SEV: `PauseReader` treats an absent file
#   as RUNNING by design (that design is what makes the pause safe to take
#   from a bench at all), so there is no exception, no error and no row
#   saying anything happened.  A run that spanned a restart would keep
#   recording `paused` from its OWN EARLIER READ-BACK -- the re-arm at the
#   next cell writes the file again and reads back `paused`, in a freshly
#   recreated directory -- while the engine's ambient load came back for the
#   minutes in between: 7 to 10 requests a minute of it (results 106), a
#   contaminated population that announces nothing.
#
#   On 2026-09-25 SEV was paused 17:47-18:16Z and 20:58-21:19Z against brain
#   restarts at 19:14, 19:46 and 23:27Z.  None overlapped.  BY LUCK ALONE.
#
# So the pid that HOLDS THE STORE OPEN is read at the START, AT EVERY CELL and
# at the END, carried on every row and in the meta, and a change REFUSES the
# run with its own exit code.  It is not a warning and no row is quietly
# dropped: the rows on either side of a restart are not one population, their
# `sev` fields are a read-back from a file that was deleted underneath them,
# and everything this process aligned was read off the environ of a process
# that no longer exists (`BRAIN_PREFIX_BLOCK`, the layout, the arm knobs).
# The guard runs under `--no-pause-sev` too, for that second reason.
#
# THE RESOLVER IS ROUND THREE'S, IMPORTED, NEVER RE-DERIVED HERE:
# `style_bench_r3.brain_pid()` (`bench/94/gx10-1/style_bench_r3.py:81`) is
# already a reusable function and is already the one `SB.load_env()` uses for
# its environ read, so this file has no second resolution of the brain.  The
# unit's `MainPID` is the `uv run brain` wrapper (0 fds on `hexapod.db`); the
# brain is the child that holds it open.
BRAIN_PID_EXIT = 13


def brain_child_pid(*, quiet: bool = True) -> int:
    """ROUND THREE'S resolver, reused.  The CHILD, never the `uv run` wrapper.

    It prints the fd count it resolved by, which is wanted once at the start
    and is noise on 75 re-reads, so the re-reads swallow the line and keep
    the pid.  Nothing else about it is wrapped: a second resolution of the
    brain in a second file is exactly how two strings for one key happen.
    """
    if not quiet:
        return int(SB.brain_pid())
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pid = int(SB.brain_pid())
    return pid


def _scripted_pid(seq: list):
    """A fabricated resolver for the drives: one value per call, last repeats.

    An element that is an exception is RAISED, which is how the drives reach
    the mid-restart shape (`brain_pid()` raises `SystemExit` when the unit has
    no MainPID or no child holds the store).
    """
    box = {"i": 0}

    def resolve():
        v = seq[min(box["i"], len(seq) - 1)]
        box["i"] += 1
        if isinstance(v, BaseException):
            raise v
        return v

    return resolve


def brain_pid_read(resolve) -> dict:
    """One reading: the pid, its stamp, and WHY if it could not be read.

    An unresolvable pid is a REFUSAL, not an exception: `brain_pid()` raises
    `SystemExit` when the unit has no MainPID or when no child holds the
    store, which is exactly what a brain mid-restart looks like -- the case
    this guard exists for.  A guard against a mismatch is driven with the
    field MISSING as well as with it wrong (CLAUDE.md, after
    `playback.py:436-441` could not fire on a `None`).
    """
    try:
        return {"pid": int(resolve()), "at": SB.iso(), "how": "resolved"}
    except KeyboardInterrupt:
        raise
    except (Exception, SystemExit) as exc:                       # noqa: BLE001
        return {"pid": None, "at": SB.iso(),
                "how": f"UNRESOLVED ({type(exc).__name__}: {exc})"}


def _brain_pid_chk(st: dict, got: dict, where: str, *, start=None) -> dict:
    """One comparison, carrying BOTH pids and both stamps, so the refusal can
    name them without reaching back into the state."""
    s = st["start"] if start is None else start
    return {"ok": (got["pid"] is not None and s is not None
                   and got["pid"] == s),
            "where": where, "start": s, "start_at": st["start_at"],
            "start_how": st["start_how"], "now": got["pid"],
            "now_at": got["at"], "now_how": got["how"],
            "checks": st["checks"]}


def brain_pid_begin(resolve=None, *, env_pid=None) -> dict:
    """The START reading.  `env_pid` is the pid the environ was read from.

    Two ways to be refused before an arm is spent: the pid cannot be resolved
    at all, or it is not the pid `SB.load_env()` read the brain's knobs from
    -- which means the brain restarted between that read and this one, and
    every number aligned since describes a dead process.
    """
    resolve = brain_child_pid if resolve is None else resolve
    first = brain_pid_read(resolve)
    st = {"resolve": resolve, "start": first["pid"], "start_at": first["at"],
          "start_how": first["how"], "env_pid": (None if env_pid is None
                                                 else int(env_pid)),
          "checks": 0, "reads": [{**first, "where": "the run's start"}],
          "last": first, "verdict": "OPEN"}
    if first["pid"] is None:
        st["verdict"] = "REFUSED"
        st["refusal"] = _brain_pid_chk(st, first, "the run's start")
    elif st["env_pid"] is not None and st["env_pid"] != first["pid"]:
        st["verdict"] = "REFUSED"
        st["refusal"] = _brain_pid_chk(
            st, first, "the run's start (against the pid the brain's environ "
                       "was read from)", start=st["env_pid"])
    return st


def brain_pid_check(st: dict, where: str) -> dict:
    """Read it again.  `ok` False is a REFUSAL; nothing may continue past it."""
    got = brain_pid_read(st["resolve"])
    st["checks"] += 1
    st["last"] = got
    st["reads"].append({**got, "where": where})
    out = _brain_pid_chk(st, got, where)
    if not out["ok"]:
        st["verdict"] = "REFUSED"
        st["refusal"] = out
    return out


def brain_pid_row(st: dict) -> dict:
    """What every row carries: both pids and the reading's own stamp."""
    return {"start": st["start"], "now": st["last"]["pid"],
            "at": st["last"]["at"], "how": st["last"]["how"],
            "same": st["last"]["pid"] == st["start"], "checks": st["checks"]}


def brain_pid_meta(st: dict) -> dict:
    """The JSON-safe record: every reading the run took, minus the callable."""
    return {k: v for k, v in st.items() if k != "resolve"}


def brain_pid_refuse(st: dict, chk: dict, *, sev_path: str = "",
                     drive: bool = False) -> int:
    """The loud refusal, and THE ONE PLACE `BRAIN_PID_EXIT` is written.

    Returns the exit code rather than printing a verdict into a chain that
    continues: a gate's verdict GATES (CLAUDE.md, 2026-09-25 08:07:28Z).  The
    drives call this same function, so what they see fire is the refusal the
    run takes, down to the code.
    """
    print("!" * 78)
    if drive:
        print("!! DRIVE, NOT A RUN: the pids below are fabricated and no "
              "/proc was read.  This")
        print("!! is §7.2b's refusal being SEEN TO FIRE.")
    print("!! REFUSING: THE BRAIN'S CHILD PID IS NOT THE ONE THIS RUN "
          "STARTED WITH.")
    print(f"!! start  {chk['start']}  ({chk['start_at']}Z, {chk['start_how']})")
    print(f"!! now    {chk['now']}  ({chk['now_at']}Z, {chk['now_how']})")
    print(f"!! read at: {chk['where']}  ({chk['checks']} re-read(s) since the "
          f"start)")
    print("!! WHAT IT IMPLIES: `brain.service` carries "
          "RuntimeDirectory=hexapod with")
    print("!! RuntimeDirectoryPreserve=no, so systemd DELETED the runtime "
          "directory when the")
    print("!! brain unit stopped -- and §7.2's pause file lives in it"
          + (f":\n!!   {sev_path}" if sev_path else "."))
    print("!! An absent pause file reads RUNNING, with no error and no row, "
          "so THE PAUSE MAY")
    print("!! HAVE BEEN SILENTLY CLEARED for part of this run while the rows "
          "went on recording")
    print("!! `paused` from their own read-back.  The engine's ambient load "
          "(7 to 10 requests")
    print("!! a minute under motion, 86.7 % of it SEV's describe, about "
          "+1,230 ms TTFT --")
    print("!! results 106) came back underneath an unknown number of cells.")
    print("!! THE ROWS ARE NOT TRUSTWORTHY: they are not one population, "
          "their `sev` fields")
    print("!! are a read-back from a file that may no longer have existed, "
          "and every number")
    print(f"!! this run aligned was read off the environ of pid "
          f"{st.get('env_pid') or chk['start']}, which is not the brain any "
          f"more.")
    print("!! No row is dropped and no verdict is written: the rows file is "
          "kept, marked")
    print("!! rows_trustworthy=false, and THIS RUN IS NOT A RESULT.  Re-take "
          "the window.")
    print(f"!! exit {BRAIN_PID_EXIT}")
    print("!" * 78)
    return BRAIN_PID_EXIT


def drive_brain_pid_guard() -> dict:
    """§7.2b SEEN TO REFUSE, offline, on EVERY `--plan`.

    A guard not seen to fail is not a guard, and this repo has several scars
    where the check read a key the writer never wrote (task 34's `pcm_sec`,
    task 35's replay rules R2 and R4, which printed a pass over an empty
    list, twice).  The resolver is INJECTED, so nothing here reads /proc, no
    live brain is needed and `--plan` still contacts nothing.

      the pid holds across four reads      -> every check ok, verdict OPEN
      it CHANGES at the third read         -> refused, both pids named,
                                              `brain_pid_refuse` returns 13
      it becomes UNRESOLVABLE              -> refused (the mid-restart shape;
                                              the field MISSING, not wrong)
      it is unresolvable at the START      -> refused before an arm is spent
      it differs from the environ's pid    -> refused before an arm is spent
    """
    out: dict = {}

    st = brain_pid_begin(_scripted_pid([4242]), env_pid=4242)
    holds = [brain_pid_check(st, f"cell {i + 1}")["ok"] for i in range(4)]
    out["holds"] = {"start": st["start"], "checks": holds,
                    "verdict": st["verdict"], "ok": all(holds)}

    st2 = brain_pid_begin(_scripted_pid([4242, 4242, 4242, 5150]),
                          env_pid=4242)
    seen = [brain_pid_check(st2, f"cell {i + 1}/75 u{i + 1:02d}")
            for i in range(4)]
    changed = [c for c in seen if not c["ok"]]
    code = (brain_pid_refuse(st2, changed[0],
                             sev_path="/run/user/1000/hexapod/sev-pause",
                             drive=True) if changed else None)
    oks = [c["ok"] for c in seen]
    # `begin` consumes the first value, so the forced change lands on the
    # THIRD check: the first two must PASS and the third must refuse.  A guard
    # that refuses everything is not a guard either, so both halves are
    # asserted rather than "something refused".
    out["forced_change"] = {"start": st2["start"], "oks": oks,
                            "refused_at": changed[0]["where"] if changed else None,
                            "named": [changed[0]["start"], changed[0]["now"]] if changed else None,
                            "exit_code": code, "verdict": st2["verdict"],
                            "ok": (bool(changed) and code == BRAIN_PID_EXIT
                                   and oks[:3] == [True, True, False])}

    st3 = brain_pid_begin(_scripted_pid(
        [4242, SystemExit("no child of 1234 holds hexapod.db open; refusing "
                          "to guess")]), env_pid=4242)
    gone = brain_pid_check(st3, "cell 2/75 u02")
    out["unresolvable_mid_run"] = {"ok": not gone["ok"] and gone["now"] is None,
                                   "how": gone["now_how"],
                                   "verdict": st3["verdict"]}

    st4 = brain_pid_begin(_scripted_pid(
        [SystemExit("brain.service has no MainPID; the brain is not "
                    "running")]))
    out["unresolvable_at_start"] = {"ok": st4["verdict"] == "REFUSED"
                                    and st4["start"] is None,
                                    "how": st4["start_how"]}

    st5 = brain_pid_begin(_scripted_pid([5150]), env_pid=4242)
    out["environ_pid_mismatch"] = {
        "ok": st5["verdict"] == "REFUSED"
        and st5["refusal"]["start"] == 4242 and st5["refusal"]["now"] == 5150,
        "named": [st5["refusal"]["start"], st5["refusal"]["now"]]
        if st5.get("refusal") else None}

    out["ok"] = all(v["ok"] for k, v in out.items() if isinstance(v, dict))
    print("  §7.2b THE BRAIN-CHILD-PID GUARD, SEEN TO REFUSE (fabricated "
          "resolvers; no /proc):")
    print(f"    the pid holds:              checks {out['holds']['checks']} "
          f"verdict {out['holds']['verdict']}")
    print(f"    FORCED CHANGE 4242 -> 5150: refused at "
          f"{out['forced_change']['refused_at']!r}, named "
          f"{out['forced_change']['named']}, exit "
          f"{out['forced_change']['exit_code']}")
    print(f"    unresolvable mid-run:       refused, now=None "
          f"({out['unresolvable_mid_run']['ok']})")
    print(f"    unresolvable at the start:  refused "
          f"({out['unresolvable_at_start']['ok']})")
    print(f"    environ pid mismatch:       refused, named "
          f"{out['environ_pid_mismatch']['named']}")
    print(f"    -> {'the guard can pass AND can refuse' if out['ok'] else 'BROKEN'}")
    return out


def drive_brain_pid_exit() -> int:
    """`--drive-pid-refusal`: the refusal's EXIT STATUS, read from a process.

    The in-process drive above proves the verdict; this proves the code the
    shell sees, through the same `brain_pid_refuse` the run calls.  A red
    receipt was reported as green on 2026-09-26 by reading `$?` after a pipe,
    so this mode exists to be run bare and have its own status read.
    """
    print("DRIVING §7.2b's REFUSAL END TO END: a fabricated resolver whose "
          "pid changes at the")
    print("second re-read.  No /proc, no engine, no store, no network.")
    st = brain_pid_begin(_scripted_pid([4242, 4242, 5150]), env_pid=4242)
    chk = {"ok": True}
    for i in range(4):
        chk = brain_pid_check(st, f"the forced change, re-read {i + 1}")
        print(f"  re-read {i + 1}: start {chk['start']} now {chk['now']} -> "
              f"{'same' if chk['ok'] else 'CHANGED'}")
        if not chk["ok"]:
            break
    if chk["ok"]:
        print("THE DRIVE DID NOT REFUSE.  That is itself a failure: the "
              "forced change was not seen.")
        return 1
    return brain_pid_refuse(st, chk,
                            sev_path="/run/user/1000/hexapod/sev-pause",
                            drive=True)


def uncached_tokens(usage) -> int | None:
    """`prompt_tokens - cached_tokens` off the engine's own usage block.

    The number B.2 is bought with, on every row, whether or not anything asks
    (CLAUDE.md, after three quantities were thrown away in one night).  `None`
    when the engine reported no cached figure -- never 0, which would read as
    "nothing was cached".
    """
    if not isinstance(usage, dict):
        return None
    prompt = usage.get("prompt_tokens")
    det = usage.get("prompt_tokens_details") or {}
    cached = det.get("cached_tokens", usage.get("prompt_tokens_cached"))
    if prompt is None or cached is None:
        return None
    return int(prompt) - int(cached)


def score_and_scrub(r: dict, anchor_set) -> dict:
    """Read the reply, then DROP IT.  §7.9: no text on any row.

    Both `MIN_ANCHORS` readings are taken here, because §5 requires the
    sensitivity reading beside the primary and a row with no text cannot be
    re-scored afterwards.  Tool-call arguments go the same way as the reply:
    the row keeps the count and the names.
    """
    text = r.pop("text", "") or ""
    calls = r.pop("calls", []) or []
    n_calls = len(calls)
    reading = C4.row_reading(text, anchor_set, n_calls)
    ref2, why2, d2 = C4.reference_class(text, anchor_set, min_anchors=2)
    r.pop("body", None)                       # an engine error body, never kept
    r["reading"] = reading
    r["reference_min2"] = ref2
    r["anchor_hits_min2"] = d2["anchor_hits"]
    r["n_calls"] = n_calls
    r["call_names"] = [c.get("name", "") for c in calls]
    r["call_arg_chars"] = [len(c.get("args", "") or "") for c in calls]
    return r


# -------------------------------------------------------------- the write ---
def out_write(a, meta: dict, rows: list, gates: list, dropped: list,
              pf: dict, cells: list) -> None:
    out = {"meta": meta, "preflight": pf, "plan_cells": cells,
           "gates": gates, "dropped_cells": dropped, "rows": rows}
    pathlib.Path(a.out).write_text(json.dumps(out, indent=0))
    kept = sum(1 for x in rows if x.get("kept"))
    print(f"\nwrote {a.out}  rows={len(rows)} kept={kept} "
          f"dropped_cells={len(dropped)}")
    if rows:
        drop_rate = 1.0 - kept / len(rows)
        print(f"  §7.3 drop rate {drop_rate:.1%}"
              + ("  <- OVER 20 %: the window is contaminated and the run is "
                 "re-taken" if drop_rate > 0.20 else ""))


def summarise(rows: list, slots: list[str], units: list[dict]) -> dict:
    """The per-arm counts and the paired discordance, DESCRIPTIVE.

    The bands in §5 are read in A.3 against the sealed rule; what is printed
    here is the count table and `mcnemar_exact(b, c)` per candidate arm, so a
    run that could not have confirmed is visible at the end of the run rather
    than a day later (§4.3).
    """
    kept = [r for r in rows if r.get("kept")]
    by: dict = {}
    for r in kept:
        by.setdefault(r["arm"], {}).setdefault(r["unit_id"], []).append(r)
    out: dict = {"per_arm": {}, "paired": {}}
    for arm in slots:
        cls: dict = {}
        for r in [x for x in kept if x["arm"] == arm]:
            cls[r["reading"]["reference"]] = cls.get(r["reading"]["reference"], 0) + 1
        out["per_arm"][arm] = {"rows": sum(cls.values()), "by_class": cls}
    ctrl = "A1" if "A1" in slots else slots[0]

    def won(arm: str, unit: str) -> bool | None:
        rs = by.get(arm, {}).get(unit, [])
        if not rs:
            return None
        u = sum(1 for r in rs if r["reading"]["reference"] == C4.UNDERSTOOD)
        return u * 2 > len(rs)

    for arm in slots:
        if arm == ctrl:
            continue
        b = c = n = 0
        for u in units:
            x, y = won(ctrl, u["unit"]), won(arm, u["unit"])
            if x is None or y is None:
                continue
            n += 1
            b += int(x and not y)
            c += int(y and not x)
        out["paired"][arm] = {"vs": ctrl, "units": n, "b_ctrl_only": b,
                              "c_arm_only": c,
                              "mcnemar_exact_p": PW.mcnemar_exact(b, c)}
    return out


# ------------------------------------------------------------------ main ----
def main() -> int:
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:                                           # noqa: BLE001
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default=DEFAULT_ARMS,
                    help=f"the slots to run, in sealed order; sealed five are "
                         f"{','.join(SEALED_SLOTS)}")
    ap.add_argument("--units", type=int, default=N_UNITS)
    ap.add_argument("--seeds", type=int, default=SEEDS_PER_UNIT)
    ap.add_argument("--max-attempts", type=int, default=4)
    ap.add_argument("--serve-line", default="",
                    help="the engine's SERVE line, ISO, no trailing Z")
    ap.add_argument("--recap-lines", type=int, default=2,
                    help="arm B2's BRAIN_RECAP_TAIL_LINES.  Planning ruled 2. "
                         "ON THIS BENCH'S UNITS 2 LINES ARE BOTH THE ROBOT'S "
                         "(see the module docstring); 3 reaches the user line")
    ap.add_argument("--no-pause-sev", action="store_true",
                    help="run WITHOUT pausing SEV.  §7.2 requires the pause, "
                         "so this is a recorded DEVIATION and every row says "
                         "so")
    ap.add_argument("--partial-sequence", action="store_true",
                    help="acknowledge that fewer than the sealed five slots "
                         "are being run, which is NOT the sealed sequence")
    ap.add_argument("--out", default="")
    ap.add_argument("--plan", action="store_true",
                    help="print the sequence and exit; no engine, no network")
    ap.add_argument("--drive-pid-refusal", action="store_true",
                    help="drive §7.2b's refusal with a FORCED pid change and "
                         f"exit {BRAIN_PID_EXIT}; fabricated resolver, reads "
                         f"no /proc.  Nothing else runs")
    ap.add_argument("--dry-run", action="store_true",
                    help="seal one unit per arm, build one body per arm, read "
                         "the gate once; send no completion")
    a = ap.parse_args()

    # BEFORE anything else: this mode exists to be run bare and have its own
    # exit status read, and it must not depend on a store, an engine or a pid.
    if a.drive_pid_refusal:
        return drive_brain_pid_exit()

    SB.SID = SID
    SB.SCR = pathlib.Path(str(SB.SCR).replace("t94r3", "t110a"))
    SB.SCR.mkdir(parents=True, exist_ok=True)
    SB.TREEROOT = PROMPTS_DIR
    if not 1 <= a.recap_lines <= 8:
        print(f"REFUSING: --recap-lines {a.recap_lines}; the live code clamps "
              f"to [0, 8] and 0 would make B2 arm A with a different name.")
        return 7
    # The arm's knob VALUE is a run parameter, recorded in the meta, in the
    # plan and on every row through `recap.lines`.  It is not edited in place
    # anywhere else: one constant, one writer.
    ARMS_110["B2"] = (ARMS_110["B2"][0].replace("2 lines", f"{a.recap_lines} lines")
                      .replace("=2)", f"={a.recap_lines})"),
                      {"BRAIN_RECAP_TAIL_LINES": str(a.recap_lines)})
    SB.SAFE = set(SB.SAFE) | set(ARM_ENV_KEYS)     # named, one at a time
    SB.ARMS = {k: (v[0], "HEAD", {}) for k, v in ARMS_110.items()}
    if not a.out:
        a.out = str(SB.SCR / "rows-110a.json")

    assert_env_is_clean("at start-up")

    # ---- the arms it was given, and a refusal for the ones it cannot build --
    slots = [s.strip() for s in a.arms.split(",") if s.strip()]
    unknown = [s for s in slots if s not in ARMS_110]
    if unknown:
        print(f"REFUSING: no such arm(s) {unknown}.  The sealed five are "
              f"{SEALED_SLOTS}.")
        return 7
    unbuilt = [s for s in slots if ARMS_110[s][1] == NOT_BUILT]
    if unbuilt:
        print(f"REFUSING: arm(s) {unbuilt} do not exist as code in this file.")
        for s in unbuilt:
            print(f"  {s}: {ARMS_110[s][0]} -- brief {s[0]}.{s[1]} has not been "
                  f"written, no prefix for it has ever been built, and this "
                  f"harness will not silently skip an arm it was asked for.")
        print("  When they exist, run ONE sequence with all five slots: arms "
              "are never compared across runs.")
        return 7
    if len(set(slots)) != len(slots):
        print(f"REFUSING: {slots} repeats an arm.")
        return 7
    if "A1" not in slots:
        print("REFUSING: every band in §5 is a contrast against the "
              "INTERLEAVED control, and A1 is it.")
        return 7
    slots = [s for s in SEALED_SLOTS if s in slots]      # sealed order
    # "Not the sealed sequence" is any departure from §6's five slots, 25
    # units and 3 seeds -- not only a missing arm.  All three are marked on
    # every row, and all three need the same acknowledgement.
    partial = (len(slots) != len(SEALED_SLOTS) or a.units != N_UNITS
               or a.seeds != SEEDS_PER_UNIT)

    # ---- the pre-flight, in --plan too -------------------------------------
    pf = preflight()
    if not pf["PASS"]:
        print("  refusing to spend an arm on instruments that do not check out")
        return 4

    units = load_units(a.units)
    cells = cell_plan(units, slots, a.seeds)
    if partial:
        print()
        print("!" * 78)
        print(f"!! THIS IS NOT THE SEALED SEQUENCE.  §6 seals five slots "
              f"({'/'.join(SEALED_SLOTS)}) and this run")
        print(f"!! has {len(slots)}: {'/'.join(slots)}, {a.units} units and "
              f"{a.seeds} seeds (sealed: {N_UNITS} and {SEEDS_PER_UNIT}).")
        print(f"!! The rotation is over the slots PRESENT (mod {len(slots)}, "
              f"multiplier")
        print(f"!! {rotation_multiplier(len(slots))}), not §6's mod 5 -- see the "
              f"module docstring.  Every row carries")
        print("!! sealed_sequence=false, slots_present and rotation_mod.")
        print("!" * 78)
        print()

    regions_note = ("each unit's region = round three's twelve invented turns "
                    "VERBATIM + R as the last assistant line, SEALED per (arm, "
                    "unit) so the filler -- and ALIGN_HEAD with it -- lands "
                    "between R and the question")
    spread = print_plan(cells, slots, units, pf["prompt_tree"], regions_note)

    if a.plan:
        plan_path = SB.SCR / "plan-110a.json"
        plan_path.write_text(json.dumps(
            {"cells": cells, "slots": slots, "units": units, "preflight": pf,
             "sealed_sequence": not partial,
             "rotation_mod": len(slots),
             "rotation_multiplier": rotation_multiplier(len(slots))}, indent=1))
        print()
        print("  --plan contacted NO engine, NO network, NO /proc and NO other "
              "box.  It read")
        print("  the store READ-ONLY (mode=ro, query_only=ON) for §7.5's set "
              "re-derivation and")
        print("  §7.9's leak check, which are store reads the prereg puts in "
              "the pre-flight.")
        print(f"  wrote {plan_path}")
        return 0

    if spread > 1:
        print(f"REFUSING: the slot rotation is not position-balanced on these "
              f"arms (spread {spread}).  The rotation exists so an arm cannot "
              f"be systematically first or last; an unbalanced one is a "
              f"position effect waiting to be read as an arm effect.")
        return 10
    # The acknowledgement gates a RUN, not a dry run: `--dry-run` spends no
    # request and writes no row, so there is nothing for it to mislabel.  The
    # refusal is driven in its own right (`--arms A1,A2,B1` with neither
    # --plan nor --partial-sequence exits 10).
    if partial and not a.partial_sequence and not a.dry_run:
        print("REFUSING: fewer than the sealed five slots.  Pass "
              "--partial-sequence to say so deliberately; the rows will be "
              "marked sealed_sequence=false either way.")
        return 10

    # ---- the live process, read by name -------------------------------------
    SB.load_env()
    assert_env_is_clean("after reading the live brain's environ")
    live_knobs = {k: SB.ENV.get(k, "") for k in ARM_ENV_KEYS}
    on = [k for k, v in live_knobs.items()
          if (v or "").strip().lower() not in ("", "0", "false", "no", "off")]
    if on:
        print(f"REFUSING: the LIVE brain is running with {on} set "
              f"({ {k: live_knobs[k] for k in on} }), so arm A is not the live "
              f"layout and the bench would compare a candidate with itself.")
        return 9
    if not a.serve_line:
        print("--serve-line is required.  Clause 2 is bounded by the engine's "
              "own SERVE line, and an empty bound admits every row ever "
              "written (CLAUDE.md's empty-bound trap).  Get it with:")
        print("  docker logs -t qwen38-flash 2>&1 | grep 'Application startup "
              "complete' | tail -1")
        print("  then --serve-line <ISO to the second, NO trailing Z>")
        return 5
    SB.SERVE_LINE = a.serve_line

    print(f"\nbrain pid (the child holding the store): {SB.PID}")
    # §7.2b THE GUARD OPENS HERE, against the pid `SB.load_env()` just read the
    # brain's knobs from.  A restart between that read and this one already
    # invalidates everything below, so it refuses before an arm is spent.
    bpg = brain_pid_begin(env_pid=SB.PID)
    if bpg.get("refusal"):
        return brain_pid_refuse(bpg, bpg["refusal"])
    print(f"§7.2b brain child pid at the run's start: {bpg['start']} "
          f"({bpg['start_at']}Z).  Re-read at every cell and at the end; a "
          f"change refuses the run (exit {BRAIN_PID_EXIT}), because a brain "
          f"restart deletes §7.2's pause file and an absent file reads "
          f"RUNNING.")
    print(f"engine {SB.MODEL} at {SB.URL}, block {SB.BLOCK}, "
          f"max_tokens {SB.MAX_TOKENS}, thinking {SB.THINKING}")
    print(f"the arm knobs on the LIVE brain: {live_knobs} "
          f"(empty or 0 = today's layout, which is arm A)")
    print(f"SERVE line for clause 2: {SB.SERVE_LINE}")

    import brain.context.align as align  # the MODULE, always
    import brain.context.assembly as asmb
    import httpx
    from brain.context import tier_a_counter

    # A READER AND A WRITER SHARE THE KEY AS ONE CONSTANT.  Every env name any
    # arm sets is checked against the constant the LIVE CODE reads it by; two
    # strings for one key is the fault this repo has recorded most often, and
    # here it would produce an arm that silently never fires.
    knob_source = {align.ALIGN_HEAD_ENV: "brain.context.align.ALIGN_HEAD_ENV",
                   asmb.RECAP_TAIL_ENV: "brain.context.assembly.RECAP_TAIL_ENV"}
    for arm, (_label, env) in ARMS_110.items():
        for k in (env if isinstance(env, dict) else {}):
            if k not in knob_source:
                print(f"REFUSING: arm {arm} sets {k!r} and no constant in the "
                      f"live code reads that name.  The arm would never fire.")
                return 8
    print("  arm knobs, each matched to the constant the live code reads it by:")
    for k, where in sorted(knob_source.items()):
        print(f"    {k} <- {where}")

    specs = SB.tool_specs()
    names = sorted({t["function"]["name"] for t in specs})
    recorded = pf.get("exemplar_guard", {}).get("recorded_tool_names") or []
    print(f"tools offered: {len(specs)} -> {names}")
    same_tools = set(names) == set(recorded)
    print(f"  (round three recorded {len(recorded)}; "
          f"{'the same set' if same_tools else 'DIFFERENT -- recorded, not gating'})")

    sevp = sev_pause_path()
    print(f"§7.2 SEV pause file: {sevp['path']}  ({sevp['how']})")

    conn = sqlite3.connect(f"file:{SB.DB}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only=ON")
    r_text = {u["unit"]: fetch_r(conn, u) for u in units}
    print(f"R fetched for {len(r_text)} units; every length and anchor count "
          f"matches the sealed set (§7.5)")

    rows: list = []
    gates: list = []
    dropped: list = []
    meta: dict = {}
    with httpx.Client() as cl:
        counter = tier_a_counter(SB.URL, SB.MODEL, tools=specs,
                                 enable_thinking=SB.THINKING)

        # ---- one assembler per arm, aligned under THAT arm's environment ---
        asms: dict = {}
        aligns: dict = {}
        for arm in slots:
            with arm_env(arm):
                asm, nh = SB.build_assembler(REPO + "/prompts")
                aligned = asm.align(counter)
            assert_env_is_clean(f"after aligning arm {arm}")
            asms[arm] = asm
            aligns[arm] = {"tokens_before": aligned.tokens_before,
                           "tokens_after": aligned.tokens_after,
                           "padding": aligned.padding_tokens,
                           "filler_words": aligned.filler_words,
                           "skipped": aligned.skipped, "slack": aligned.slack,
                           "block": SB.BLOCK, "calls": aligned.calls,
                           "history_entries": nh}
            print(f"arm {arm}: prefix {aligned.tokens_before} -> "
                  f"{aligned.tokens_after} tokens, {aligned.filler_words} filler "
                  f"words, skipped {aligned.skipped}, slack {aligned.slack}")
        tok = {arm: aligns[arm]["tokens_after"] for arm in slots}
        if len(set(tok.values())) != 1:
            print(f"REFUSING: the arms' aligned prefixes are {tok} tokens.  The "
                  f"candidate header is held at the same token length as "
                  f"today's precisely so the arm changes CONTENT and not "
                  f"LENGTH; unequal totals mean it does not.")
            return 8

        # ---- the regions, sealed BEFORE the first request ------------------
        print("\nSEALING EVERY REGION BEFORE THE FIRST REQUEST "
              f"({len(slots)} arms x {len(units) if not a.dry_run else 1} units)")
        seal_units = units[:1] if a.dry_run else units
        regions: dict = {}
        t0 = time.monotonic()
        for u in seal_units:
            info = {}
            for arm in slots:
                s = seal_region(asms[arm], arm, r_text[u["unit"]], counter)
                regions[(arm, u["unit"])] = s
                info[arm] = s
            base = info[slots[0]]
            if any(info[arm]["tokens"] != base["tokens"] for arm in slots):
                print(f"REFUSING: unit {u['unit']} sealed to different token "
                      f"counts across arms: "
                      f"{ {arm: info[arm]['tokens'] for arm in slots} }")
                return 8
            # B.2 MUST FIRE ON EVERY UNIT.  The recap is absent on a
            # session's first turn by design, and a bench whose units all
            # took that path would run an arm that never fires.  Asked of
            # the region the prompt is built from, per unit.
            recap_n = 0
            if "B2" in slots:
                want = int(ARMS_110["B2"][1][asmb.RECAP_TAIL_ENV])
                recap_n = len(base["region"].recap_lines(want))
                if recap_n != want:
                    print(f"REFUSING: unit {u['unit']} yields {recap_n} recap "
                          f"line(s), the knob asks for {want}.  Arm B2 would "
                          f"not fire on this unit.")
                    return 8
            print(f"  {u['unit']}: region {base['turns']} turns, "
                  f"{base['blocks']} block(s), {base['tokens']} tokens, "
                  f"{base['filler_words']} filler words, prefix -> "
                  f"{base['prefix_tokens_after']}  [{base['reason']}]"
                  + (f", recap lines {recap_n}" if "B2" in slots else ""))
        print(f"  {len(seal_units) * len(slots)} seals in "
              f"{time.monotonic() - t0:.1f}s")
        assert_env_is_clean("after sealing")

        # ---- THE ARM MATRIX: each arm asserted for what IT claims ----------
        print("\nTHE ARM ASSERTIONS, on unit "
              f"{seal_units[0]['unit']}:")
        u0 = seal_units[0]
        msgs: dict[str, tuple[str, str]] = {}
        fitted_names: dict[str, tuple[str, ...]] = {}
        builts: dict[str, object] = {}
        for arm in slots:
            asms[arm].histories[SID] = regions[(arm, u0["unit"])]["region"]
            with arm_env(arm):
                b, built = SB.make_body(asms[arm], specs, u0["line"], {},
                                        seed_of(0, 0))
            msgs[arm] = (b["messages"][0]["content"],
                         b["messages"][-1]["content"])
            fitted_names[arm] = built.slot_names
            builts[arm] = built
        systems = {arm: m[0] for arm, m in msgs.items()}
        driven = drive_assertion(counter, align, asmb)
        if "B2" in slots:
            driven["recap"] = drive_recap(asmb)
            if not driven["recap"]["ok"]:
                print("  REFUSING: B.2's recap could not be seen to fire AND "
                      "to be absent.")
                return 8
        assertion = assert_arms(msgs, counter, align, asmb, fitted_names)
        assertion["driven_both_ways"] = driven
        assertion["fitted_slots"] = {a: list(v) for a, v in fitted_names.items()}
        if not driven["ok"]:
            print("  REFUSING: the arm assertions cannot be seen to fail, so "
                  "their pass says nothing.")
            return 8
        if not assertion.get("ok", True):
            print("  REFUSING: an arm is not the arm this bench was written "
                  "for.  Nothing is sent.")
            return 8
        if "B2" in slots:
            print(f"    B2's recap costs {assertion['B2']['recap_cost_tokens']} "
                  f"uncached tokens and {assertion['B2']['recap_cost_chars']} "
                  f"chars on {u0['unit']}; tail_tokens "
                  f"{builts[slots[0]].tail_tokens} -> "
                  f"{builts['B2'].tail_tokens}")

        # THE LAYOUT UNDER TEST, MEASURED RATHER THAN ASSERTED IN PROSE: R's
        # own line must BE in the prompt, and the filler must sit between its
        # end and the end of the system string.  A check that can fail: if R's
        # line is not found, the bench is measuring nothing.
        sysA = systems.get("A1") or systems[slots[0]]
        reg0 = regions[(slots[0], u0["unit"])]["region"]
        region_txt = reg0.region_text()
        r_line = reg0.entries[-1].line
        off = sysA.rfind(r_line)
        if off < 0:
            print("  REFUSING: R's own line is not in the assembled system "
                  "message.  The whole bench is about that line being there.")
            return 8
        gap = len(sysA) - (off + len(r_line))
        meta_layout = {"system_chars": len(sysA), "region_chars": len(region_txt),
                       "r_line_chars": len(r_line), "r_line_offset": off,
                       "chars_after_r_line": gap}
        print(f"    ok   R's own line IS in the prompt, at char {off} of "
              f"{len(sysA)}; {gap} chars sit between its end and the end of "
              f"the system string -- that gap is the filler the header heads")
        assertion["layout"] = meta_layout

        meta = {"task": 110, "part": "A.2", "box": "gx10-1",
                "written": SB.iso(), "session_id": SID,
                "model": SB.MODEL, "url": SB.URL, "block": SB.BLOCK,
                "max_tokens": SB.MAX_TOKENS, "thinking": SB.THINKING,
                "serve_line": SB.SERVE_LINE, "brain_pid": SB.PID,
                # §7.2b: the pid at the start, every re-read the run took, and
                # the verdict.  `brain_pid` above is the pid the environ was
                # read from; `brain_pid_guard` is whether it was still the
                # brain when the last row was written.
                "brain_pid_guard": brain_pid_meta(bpg),
                "rows_trustworthy": True,
                "arms": {arm: {"label": ARMS_110[arm][0],
                               "env": ARMS_110[arm][1],
                               "root": REPO + "/prompts",
                               "align": aligns[arm]} for arm in slots},
                "slots_present": slots, "sealed_slots": SEALED_SLOTS,
                "sealed_sequence": not partial,
                "rotation_mod": len(slots),
                "rotation_multiplier": rotation_multiplier(len(slots)),
                "cells": len(cells), "units": len(units), "seeds": a.seeds,
                "prompt_tree": pf["prompt_tree"],
                "tool_names": names,
                "b1_assertion": assertion,
                "harness_sha256": hashlib.sha256(
                    pathlib.Path(SB.__file__).read_bytes()).hexdigest(),
                "this_file_sha256": hashlib.sha256(
                    pathlib.Path(__file__).read_bytes()).hexdigest(),
                "regions": {f"{arm}/{u['unit']}":
                            {k: v for k, v in regions[(arm, u["unit"])].items()
                             if k != "region"}
                            for arm in slots for u in seal_units},
                }

        if a.dry_run:
            print("\nDRY RUN")
            for arm in slots:
                sysm, usrm = msgs[arm]
                rf = recap_facts(usrm, asmb)
                print(f"  arm {arm}: system {len(sysm)} chars sha256 "
                      f"{hashlib.sha256(sysm.encode()).hexdigest()[:16]} "
                      f"{assertion['system_tokens'][arm]} tokens | user "
                      f"{len(usrm)} chars "
                      f"{assertion['user_tokens'][arm] - assertion['templated_empty_tokens']}"
                      f" tokens | slots {list(fitted_names[arm])}"
                      + (f" | recap {rf['lines']} lines {rf['labels']} "
                         f"{rf['chars']} chars" if rf["present"] else ""))
            if "B2" in slots:
                b2 = assertion["B2"]
                print(f"  B2 COST, MEASURED on {u0['unit']}: "
                      f"{b2['recap_cost_tokens']} uncached tokens, "
                      f"{b2['recap_cost_chars']} chars; the docstring says ~50 "
                      f"to 150 tokens.  The aligned prefix did NOT move "
                      f"({assertion['system_tokens'][slots[0]]} tokens on both).")
            print(f"  body keys: {sorted(b.keys())}")
            wire = {k: v for k, v in b.items()
                    if k in ("temperature", "top_p", "top_k", "min_p",
                             "presence_penalty", "seed")}
            print(f"  sampling on the wire: {wire}")
            print(f"  prefix_tokens {built.prefix_tokens}  tail_tokens "
                  f"{built.tail_tokens}  history_turns {built.history_turns}  "
                  f"history_blocks {built.history_blocks}")
            print("\n  §7.2 the SEV pause channel:")
            print(f"    the LIVE tick reads {sevp['path']}")
            print(f"    resolved {sevp['how']}")
            print(f"    its state right now: {sev_state(sevp['path'])}")
            drive_sev(None)
            print("    the DRY RUN did not pause the live SEV; it drove the "
                  "channel on a temp path only.")
            bpd = brain_pid_check(bpg, "the dry run's end")
            meta["brain_pid_guard"] = brain_pid_meta(bpg)
            print(f"\n  §7.2b brain child pid: start {bpd['start']} "
                  f"({bpd['start_at']}Z) -> now {bpd['now']} "
                  f"({bpd['now_at']}Z) -> "
                  f"{'HELD' if bpd['ok'] else 'CHANGED'}")
            if not bpd["ok"]:
                return brain_pid_refuse(bpg, bpd, sev_path=sevp["path"])
            print("\n  the gate, read ONCE (four clauses, one call):")
            g = SB.gate(cl, conn)
            print("\n  DRY RUN COMPLETE: no completion was sent, no row was "
                  "written to any store, nothing reached `reachy` or the Pi.")
            print(f"  the gate read open={g['open']} -- it is NOT a verdict on "
                  f"the window this run will use; the run reads it again at "
                  f"every cell.")
            (SB.SCR / "dryrun-110a.json").write_text(json.dumps(
                {"meta": meta, "gate": g, "preflight": pf}, indent=1))
            print(f"  wrote {SB.SCR / 'dryrun-110a.json'}")
            return 0

        # ---- clause 4 driven both ways -------------------------------------
        driver = SB.drive_clause4(cl)
        meta["clause4_driver"] = driver
        if not driver["ok"]:
            print("clause 4 could not be seen to fail; refusing to trust it")
            return 3

        # ---- §7.2 SEV -------------------------------------------------------
        # The pause is taken by the harness, re-armed at every cell (cells are
        # minutes and the arm is 1,800 s, so the margin is two orders), and
        # RESUMED IN A `finally` below -- and if this process dies anyway the
        # file expires on its own.  Nothing here is a watcher: the re-arm is
        # done by the thing doing the work, at a point it reaches anyway.
        pauselog = open(str(a.out) + ".pause-rearm.log", "a", buffering=1)
        pauselog.write(f"{SB.iso()}Z bench 110 A.2 starting; path {sevp['path']}"
                       f" ({sevp['how']})\n")
        drove = drive_sev(pauselog)
        if not drove["ok"]:
            print("REFUSING: the SEV pause channel could not be seen to fire "
                  "AND to clear; §7.2 would be a label, not a state.")
            return 11
        # §7.2b READ AGAIN AT THE PAUSE: the seals and the arm matrix above
        # took minutes, and the pause about to be written is only meaningful
        # in the runtime directory of the process that was there at the start.
        bpp = brain_pid_check(bpg, "the §7.2 pause")
        if not bpp["ok"]:
            meta["brain_pid_guard"] = brain_pid_meta(bpg)
            pauselog.write(f"{SB.iso()}Z REFUSED before pausing: brain child "
                           f"pid {bpp['start']} -> {bpp['now']}\n")
            pauselog.close()
            return brain_pid_refuse(bpg, bpp, sev_path=sevp["path"])
        meta["sev"] = {"path": sevp, "channel_driven": drove,
                       "requested": not a.no_pause_sev,
                       "brain_pid_at_pause": bpp["now"]}
        if a.no_pause_sev:
            print("!" * 78)
            print("!! §7.2 DEVIATION: SEV IS NOT BEING PAUSED.  The engine on "
                  "this box serves 7 to 10")
            print("!! requests a minute under motion, 86.7 % of it SEV's "
                  "describe, and a describe")
            print("!! costs a turn about +1,230 ms TTFT (results 106).  Every "
                  "row says sev.paused.")
            print("!" * 78)
            meta["sev"]["paused_at"] = None
        else:
            st = sev_set(sevp["path"], True, for_s=SEV_ARM_S)
            if not st["paused"]:
                print(f"REFUSING: the pause was written and reads back "
                      f"{st['reason']}.  §7.2 is a state, not a write.")
                pauselog.write(f"{SB.iso()}Z write did not take: {st}\n")
                return 11
            meta["sev"]["paused_at"] = SB.iso()
            meta["sev"]["paused_state"] = st
            # THE WAY BACK, on every exit path this interpreter has: a normal
            # return, a `return 2` at a shut gate, an unhandled raise, a
            # Ctrl-C.  It is idempotent and it is the BELT; the braces are the
            # channel's own expiry (`PAUSE_MAX_S`, 1,800 s), which is what
            # covers a SIGKILL this handler cannot see.
            atexit.register(sev_resume_once, sevp["path"], pauselog)
            pauselog.write(f"{SB.iso()}Z PAUSED for {SEV_ARM_S:.0f}s "
                           f"(remaining {st['remaining_s']})\n")
            print(f"  SEV PAUSED at {meta['sev']['paused_at']}Z for "
                  f"{SEV_ARM_S:.0f}s, re-armed at every cell, resumed at the "
                  f"end.  The yield before and after is read from the ledger "
                  f"in A.3, not from this label.")

        # ---- THE SEQUENCE ---------------------------------------------------
        anchor_sets = {u["unit"]: C4.anchors(r_text[u["unit"]], u["line"],
                                             BS.BENCH_CONTEXT) for u in units}
        for ci, cell in enumerate(cells):
            uid = cell["unit_id"]
            # §7.2b AT EVERY CELL, AND BEFORE THE RE-ARM.  Per cell rather
            # than only at the ends because a change caught at cell 40 costs
            # 40 cells and the same change reported after 300 requests costs
            # the run; and before the re-arm because the re-arm would WRITE a
            # fresh pause into a freshly recreated directory and read back
            # `paused`, which is the exact reading that would make the
            # contamination invisible.  The cost is two short subprocesses and
            # one fd scan against a cell of four completions and a quiet gate:
            # milliseconds against minutes, so there is no reason to space it.
            bpc = brain_pid_check(bpg, f"cell {ci + 1}/{len(cells)} "
                                       f"{cell['unit']} (before the re-arm)")
            if not bpc["ok"]:
                if not a.no_pause_sev:
                    sev_resume_once(sevp["path"], pauselog)
                pauselog.write(f"{SB.iso()}Z REFUSED at cell {cell['unit']}: "
                               f"brain child pid {bpc['start']} -> "
                               f"{bpc['now']}\n")
                meta["brain_pid_guard"] = brain_pid_meta(bpg)
                meta["rows_trustworthy"] = False
                out_write(a, meta, rows, gates, dropped, pf, cells)
                pauselog.close()
                return brain_pid_refuse(bpg, bpc, sev_path=sevp["path"])
            bp_now = brain_pid_row(bpg)
            # §7.2 RE-ARMED BY THE THING DOING THE WORK, at a point it reaches
            # anyway, and READ BACK.  A cell is minutes and the arm is 1,800 s.
            if a.no_pause_sev:
                sev_now = sev_state(sevp["path"])
            else:
                sev_now = sev_set(sevp["path"], True, for_s=SEV_ARM_S)
                pauselog.write(f"{SB.iso()}Z re-armed {SEV_ARM_S:.0f}s "
                               f"(cell {cell['unit']}, {ci + 1}/{len(cells)}, "
                               f"reads {sev_now['reason']})\n")
                if not sev_now["paused"]:
                    print(f"  SEV re-arm at {cell['unit']} reads "
                          f"{sev_now['reason']} -- §7.2 is not holding.")
            for attempt in range(6):
                g = SB.gate(cl, conn, verbose=(ci == 0 and attempt == 0))
                gates.append({"cell": cell["unit"], "attempt": attempt,
                              "phase": "open", **g})
                if not g["open"]:
                    print(f"  GATE SHUT at {cell['unit']} -- stopping.")
                    if not a.no_pause_sev:
                        sev_resume_once(sevp["path"], pauselog)
                    meta["brain_pid_guard"] = brain_pid_meta(bpg)
                    out_write(a, meta, rows, gates, dropped, pf, cells)
                    return 2
                start_id = g["reachy_max_turn_id"]
                crows, aborted = [], None
                for pos, arm in enumerate(cell["slots"]):
                    kept = False
                    for att in range(a.max_attempts):
                        now_id = conn.execute(SB.QMAXID).fetchone()[0]
                        if now_id != start_id:
                            aborted = ("he spoke: reachy max turns.id "
                                       f"{start_id} -> {now_id}")
                            break
                        SB.wait_idle(cl)
                        asms[arm].histories[SID] = regions[(arm, uid)]["region"]
                        with arm_env(arm):
                            body, built = SB.make_body(asms[arm], specs,
                                                       cell["text"], {},
                                                       cell["seed"])
                        load = read_load()
                        r = SB.send(cl, body)
                        if r.get("error"):
                            print(f"  {cell['unit']} {arm} ERROR {r['error']}")
                            r.pop("body", None)
                            time.sleep(2.0)
                            continue
                        r = score_and_scrub(r, anchor_sets[uid])
                        r.update({
                            "arm": arm, "kind": cell["kind"],
                            "unit": cell["unit"], "unit_id": uid,
                            "unit_index": cell["unit_index"],
                            "seed_index": cell["seed_index"],
                            "r_turn_id": cell["r_turn_id"],
                            "r_chars": cell["r_chars"],
                            "line_id": cell["line_id"],
                            "line_multipart": cell["line_multipart"],
                            "anchors": cell["anchors"],
                            "seed": cell["seed"], "attempt": att,
                            "slot_position": pos, "rotation": cell["rotation"],
                            "rotation_mod": cell["rotation_mod"],
                            "slots_present": slots,
                            "sealed_sequence": not partial,
                            "cell_index": ci, "root": REPO + "/prompts",
                            "prefix_tokens": built.prefix_tokens,
                            "tail_tokens": built.tail_tokens,
                            "history_turns": built.history_turns,
                            "history_blocks": built.history_blocks,
                            "history_tokens": built.history_tokens,
                            "align": aligns[arm],
                            "region": {k: v for k, v in regions[(arm, uid)].items()
                                       if k != "region"},
                            "system_chars": len(body["messages"][0]["content"]),
                            "system_sha256": hashlib.sha256(
                                body["messages"][0]["content"].encode()
                            ).hexdigest()[:16],
                            "user_chars": len(body["messages"][-1]["content"]),
                            "fitted_slots": list(built.slot_names),
                            "recap": recap_facts(
                                body["messages"][-1]["content"], asmb),
                            "uncached_tokens": uncached_tokens(r.get("usage")),
                            "load": load, "sev": sev_now,
                            # §7.2b on EVERY row: which brain the row's SEV
                            # reading belongs to (`same` is false on no kept
                            # row, because the run refuses at the cell).
                            "brain_pid": bp_now, "ts": SB.iso(),
                        })
                        r["kept"] = r["clean"]
                        crows.append(r)
                        if r["clean"]:
                            kept = True
                            break
                    if aborted:
                        break
                    if not kept:
                        print(f"  {cell['unit']} {arm}: no clean row in "
                              f"{a.max_attempts}")
                if aborted:
                    print(f"  CELL {cell['unit']} ABANDONED: {aborted} -- "
                          f"{len(crows)} rows discarded, rerunning the CELL")
                    dropped.append({"cell": cell["unit"], "attempt": attempt,
                                    "reason": aborted,
                                    "rows_discarded": len(crows)})
                    SB.wait_for_him(cl, conn)
                    continue
                gc = SB.gate(cl, conn, verbose=False)
                gates.append({"cell": cell["unit"], "attempt": attempt,
                              "phase": "close", **gc})
                if gc["reachy_max_turn_id"] != start_id or not gc["open"]:
                    print(f"  CELL {cell['unit']} ABANDONED at the closing gate")
                    dropped.append({"cell": cell["unit"], "attempt": attempt,
                                    "reason": "closing gate moved",
                                    "rows_discarded": len(crows)})
                    SB.wait_for_him(cl, conn)
                    continue
                rows.extend(crows)
                break
            if ci % 5 == 4:
                k = sum(1 for x in rows if x["kept"])
                print(f"  .. {ci + 1}/{len(cells)} cells, {k} clean rows, "
                      f"{len(dropped)} cells dropped")

        # ---- §7.2b THE END READ, which is the other half of the rule -------
        bpe = brain_pid_check(bpg, "the run's end")
        meta["brain_pid_guard"] = brain_pid_meta(bpg)
        if not bpe["ok"]:
            if not a.no_pause_sev:
                sev_resume_once(sevp["path"], pauselog)
            pauselog.write(f"{SB.iso()}Z REFUSED at the end: brain child pid "
                           f"{bpe['start']} -> {bpe['now']}\n")
            meta["rows_trustworthy"] = False
            out_write(a, meta, rows, gates, dropped, pf, cells)
            pauselog.close()
            return brain_pid_refuse(bpg, bpe, sev_path=sevp["path"])
        print(f"\n§7.2b the brain's child pid HELD at {bpg['start']} across "
              f"{bpg['checks']} reads, {bpg['start_at']}Z -> {bpe['now_at']}Z: "
              f"§7.2's pause file was never deleted underneath this run.")

    # NEVER clear a pause this process did not write: with --no-pause-sev
    # the file on disk is somebody else's state, and `set_pause(False)`
    # unlinks it.
    if not a.no_pause_sev:
        meta["sev"]["resumed"] = sev_resume_once(sevp["path"], pauselog)
        meta["sev"]["resumed_at"] = SB.iso()
    else:
        meta["sev"]["resumed"] = {"skipped": "this run never paused it"}
    pauselog.close()
    meta["summary"] = summarise(rows, slots, units)
    out_write(a, meta, rows, gates, dropped, pf, cells)
    print("\nPER-ARM REFERENCE CLASS (kept rows; the BANDS are §5's and are "
          "read in A.3):")
    for arm in slots:
        s = meta["summary"]["per_arm"][arm]
        print(f"  {arm:<3} {s['rows']:>3} rows  {s['by_class']}")
    for arm, p in meta["summary"]["paired"].items():
        print(f"  {arm} vs {p['vs']}: {p['units']} units, b={p['b_ctrl_only']} "
              f"c={p['c_arm_only']}, McNemar exact one-sided p="
              f"{p['mcnemar_exact_p']:.4f}")

    # §7.9 ON THE ARTEFACT THIS RUN PRODUCED, with the SEALED scanner.
    # `leakcheck_110.py` scans `bench/110/gx10-1/`; the rows file is written
    # to the scratchpad, so it would not be scanned at all.  R is the only
    # text of the robot's this process ever held, and the same 24-character
    # window is asked of the file that was just written.  The fragment is
    # never printed -- printing the evidence of a leak is the leak.
    blob = {a.out: " ".join(pathlib.Path(a.out).read_text().split())}
    hits = [(uid, off) for uid, t in r_text.items()
            for off, _name in LC.scan(t, blob)]
    print(f"\nLEAK CHECK on the rows file ({len(r_text)} R's, "
          f"{LC.WINDOW}-char window): "
          f"{'CLEAN' if not hits else str(len(hits)) + ' HITS'}")
    if hits:
        for uid, off in hits[:20]:
            print(f"    unit {uid}  offset {off}  in {a.out}")
        return 12

    # §7.9: the leak check runs again after the results are written.
    rc, text = run([PY, str(HERE / "leakcheck_110.py")])
    print(f"\nLEAK CHECK over bench/110/gx10-1/ after the run: exit {rc}")
    if rc != 0:
        print(text.strip()[-1500:])
        return 12
    print("  NOTE: the rows file is in the scratchpad, not under bench/.  If "
          "it is copied into bench/110/gx10-1/, run leakcheck_110.py again -- "
          "it only scans what is there.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
