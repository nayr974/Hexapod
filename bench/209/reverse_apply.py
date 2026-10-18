"""Reverse-apply for task 209: the push gate announces, refuses a hold, and takes.

**THE SIXTH COPY OF THIS SHAPE** (152/164, 189, 192, 202, 220, now this), and the
one before `tools/reverse_apply.py` -- brief 199, the very next item in this
box's queue -- makes it the last. 202's header said three weeks ago that the
signal to extract it had arrived; 220's said it again. This copy is deliberate
and it is the last one I intend to type.

**WHY THE ARMS ARE WHOLE-FILE ONLY.** 209's change is not a constant: it is a
set of new functions plus four call sites in three routes, and the tests import
nothing from the script -- they DRIVE it. So a line-level mutation of one call
site would prove a call site reachable and say nothing about whether the gate
refuses; the honest arm is the pre-209 script entire. `tests/test_push_gate.py`
is restored with it, because the 26 new arms do not exist before 209 and a test
file carried forward onto an older script would red for "the flag is unknown"
rather than for the behaviour.

What the arms claim:

  THE PROBE  the brief's own sentence, measured and not inferred: the PRE-209
     gate PUSHES STRAIGHT THROUGH a live hold record. Driven against a
     throwaway bare origin by running each script in turn, because the claim
     is about BEHAVIOUR and there is no pytest node for it on the old tree.
  1  the script alone, with 209's tests kept: every arm that drives
     `--hold-from`, the ANNOUNCE line, the exit-7 refusal and the take fails
     against the old script.

**AND THE ARM THIS HARNESS DOES NOT HAVE, because the first version had it and
it was worthless.** Restoring the gate AND its test file together "reproduced"
with twenty `ERROR: not found` lines -- the 209 arms do not exist on the old
tree, so pytest exited on collection and the harness scored a refusal. This
module's own docstring had predicted that in the paragraph above the arm, and
the arm was written anyway; it is gone, and THE PROBE is what replaced it. A
reproduction that is a collection error is the blind-instrument family wearing
a verdict's clothes.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE, _args = "origin/main", []
_rest = list(sys.argv[1:])
while _rest:
    _a = _rest.pop(0)
    if _a == "--base":
        BASE = _rest.pop(0) if _rest else sys.exit("--base needs a ref")
    elif not _a.startswith("--"):
        _args.append(_a)
REPO = Path(_args[0]).resolve() if _args else Path(__file__).resolve().parents[2]
assert (REPO / "pyproject.toml").is_file(), f"not a repo root: {REPO}"
PY = REPO / ".venv/bin/python"
assert PY.is_file(), f"no interpreter at {PY}"

T = "tests/test_push_gate.py"
G = "tools/push_gate.sh"

#: The 209 arms, by name. Collected from the file would be shorter and is NOT
#: done, because a collected list is whatever happens to be there: an arm that
#: collected ZERO names would run zero tests and score green, and a renamed test
#: would drop out of the set in silence. These are the names the arm must SEE
#: FAIL, so they are spelled, and the BASELINE run below is what asserts they all
#: still resolve -- pytest exits non-zero on a node id that does not exist, which
#: stops the run there rather than letting a missing name read as a refusal.
NEW = [
    f"{T}::test_THE_HOLD_RECORD_IS_WRITTEN_AND_READ_BACK_BY_THE_SAME_TOOL",
    f"{T}::test_THE_RECORD_LIVES_OUTSIDE_THE_WORKTREE_AND_SAYS_WHERE",
    f"{T}::test_AN_EXPIRED_HOLD_REFUSES_NOTHING_and_says_how_long_ago",
    f"{T}::test_EVERY_ROUTE_THAT_MOVES_ORIGIN_REFUSES_A_LIVE_HOLD",
    f"{T}::test_AN_EXPIRED_HOLD_DOES_NOT_REFUSE_ANY_ROUTE",
    f"{T}::test_A_CROSSING_IS_ALLOWED_WITH_A_REASON_AND_IS_COUNTED",
    f"{T}::test_A_CROSSING_WITH_NO_REASON_IS_A_USAGE_ERROR",
    f"{T}::test_THE_OVERRIDE_COMPOSES_WITH_EVERY_ROUTE_AND_IS_STRIPPED_FROM_ARGV",
    f"{T}::test_EVERY_ROUTE_PRINTS_THE_ANNOUNCEMENT_BEFORE_IT_PUSHES",
    f"{T}::test_THE_ANNOUNCEMENT_COMES_BEFORE_THE_WORK_AND_NOT_AFTER_IT",
    f"{T}::test_A_RECEIPTED_PUSH_TAKES_ORIGIN_AND_RELEASES_IT",
    f"{T}::test_A_DOCS_PUSH_YIELDS_TO_ANOTHER_BOXS_LIVE_TAKE",
    f"{T}::test_AN_EXPIRED_TAKE_IS_SWEPT_AND_REFUSES_NOTHING",
    f"{T}::test_A_BOX_IS_NOT_BLOCKED_BY_ITS_OWN_TAKE",
    f"{T}::test_THE_TAKE_IS_CROSSABLE_WITH_THE_SAME_ONE_OVERRIDE",
    f"{T}::test_THE_OTHER_BOX_CAN_DRIVE_THE_SAME_GATE_WITH_ITS_OWN_RECORD",
    f"{T}::test_AN_ARM_THAT_INHERITS_A_HOLD_RECORD_ANSWERS_7_WHERE_IT_WANTED_13",
    f"{T}::test_NO_TWO_REFUSALS_WITH_DIFFERENT_REMEDIES_SHARE_AN_EXIT_CODE",
]
#: The arms that existed BEFORE 209 and must stay green under every arm: the
#: refusals this change must not have broken. Without them an arm that reddened
#: the whole file would score as "reproduced" while saying nothing.
OLD = [
    f"{T}::test_A_WRONG_RECEIPTED_TREE_IS_REFUSED",
    f"{T}::test_THE_USAGE_REFUSALS",
    f"{T}::test_THE_GRAMMAR_IS_CHECKED_and_every_mode_is_also_DRIVEN",
]

#: (label, [paths restored whole], sanity cmd, [test nodes])
WHOLE = [
    ("1  the gate alone, with 209's tests kept: every new arm red on the old "
     "script -- the probe's single verdict read arm by arm, so a refusal that "
     "survives on the old gate is named rather than averaged into one boolean",
     [G],
     ["grep", "-c", "assert_no_hold"],
     NEW),
]

#: No line arms. 209 is new functions plus four call sites, and a one-token
#: mutation of a call site would prove the site reachable rather than the gate
#: refusing -- the expectation-computed-by-the-code-under-test fault, in a
#: harness.
LINES: list = []


def sh(args: list[str], cwd: Path = REPO) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True).stdout


def diff_of(paths: list[str]) -> str:
    return sh(["git", "diff", "--", *paths])


def drop_pyc(path: str) -> None:
    if not path.endswith(".py"):
        return
    src = REPO / path
    cache = src.parent / "__pycache__"
    if cache.is_dir():
        for f in cache.glob(f"{src.stem}.*.pyc"):
            f.unlink()
    st = src.stat()
    os.utime(src, (st.st_atime, st.st_mtime + 2))


def run(nodes: list[str]) -> tuple[int, str]:
    out = subprocess.run(
        [str(PY), "-m", "pytest", *nodes, "--tb=line", "-p", "no:randomly"],
        cwd=REPO, capture_output=True, text=True)
    return out.returncode, out.stdout + out.stderr


def summary(text: str) -> str:
    for line in reversed(text.splitlines()):
        if " passed" in line or " failed" in line or " error" in line:
            return line.strip()
    return "(NO SUMMARY LINE -- the flag doubling, or the run died)"


def probe_pre209_crosses_a_hold() -> bool:
    """**THE BRIEF'S OWN SENTENCE, DRIVEN.** Does the pre-209 gate push through a
    live hold record? Each script is run against its OWN throwaway bare origin, so
    neither can be helped or hindered by the other's state.

    Returns True when the pair DISCRIMINATES: old pushes, new refuses. A probe whose
    two halves agree has measured nothing and says so.
    """
    import tempfile

    def one(script_text: str, label: str) -> tuple[int, bool]:
        root = Path(tempfile.mkdtemp(prefix=f"probe-{label}-"))
        bare, work = root / "origin.git", root / "work"
        hold = root / "hold"
        subprocess.run(["git", "init", "--bare", "-b", "main", str(bare)],
                       check=True, capture_output=True)
        subprocess.run(["git", "clone", "-q", str(bare), str(work)],
                       check=True, capture_output=True)
        for k, v in (("user.email", "p@example.invalid"), ("user.name", "p"),
                     ("commit.gpgsign", "false")):
            subprocess.run(["git", "config", k, v], cwd=work, check=True,
                           capture_output=True)
        (work / "tools").mkdir()
        (work / "tools" / "union_check.py").write_bytes(
            (REPO / "tools" / "union_check.py").read_bytes())
        for i in range(55):
            (work / "tools" / f"filler_{i:02d}.py").write_text(f"X = {i}\n")
        (work / "docs").mkdir()
        (work / "docs" / "note.md").write_text("one\n")
        for pkg in ("brain", "mind", "perception", "body", "console", "tests",
                    "deploy", "prompts"):
            (work / pkg).mkdir()
            (work / pkg / "keep.txt").write_text("k\n")
        (work / "Makefile").write_text("lint:\n\t@true\n")
        (work / "pyproject.toml").write_text("[tool.x]\n")
        (work / "uv.lock").write_text("lock\n")
        subprocess.run(["git", "add", "-A"], cwd=work, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=work, check=True,
                       capture_output=True)
        subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=work,
                       check=True, capture_output=True)

        #: THE HOLD THE OTHER BOX ANNOUNCED, written in the post-209 FORMAT because
        #: that is the only format there is; the pre-209 gate cannot read it and
        #: that is precisely the finding.
        hold.mkdir()
        due = int(subprocess.run(["date", "-u", "+%s"], capture_output=True,
                                 text=True).stdout.strip()) + 600
        (hold / "push-hold").write_text(f"deadbeef FULL {due} 2026-10-17T23:00:00Z\n")

        (work / "docs" / "note.md").write_text("two\n")
        subprocess.run(["git", "add", "docs/note.md"], cwd=work, check=True,
                       capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", "docs"], cwd=work, check=True,
                       capture_output=True)

        script = root / "push_gate.sh"
        script.write_text(script_text)
        env = {k: v for k, v in os.environ.items()
               if k not in ("UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC")}
        env.update({"PUSH_GATE_REPO": str(work), "PUSH_HOLD_DIR": str(hold),
                    "PUSH_BOX": "probe", "PYTHONPATH": ""})
        got = subprocess.run(["bash", str(script), "--push-docs"], cwd=work,
                             capture_output=True, text=True, env=env)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work,
                              capture_output=True, text=True).stdout.strip()
        remote = subprocess.run(["git", "ls-remote", str(bare), "refs/heads/main"],
                                capture_output=True, text=True).stdout.split()
        landed = bool(remote) and remote[0] == head
        return got.returncode, landed

    old_text = sh(["git", "show", f"{BASE}:{G}"])
    new_text = (REPO / G).read_text()
    assert old_text != new_text, "the two scripts are identical; nothing to compare"

    old_rc, old_landed = one(old_text, "pre209")
    new_rc, new_landed = one(new_text, "post209")
    print(f"  PRE-209   exit {old_rc}  pushed-through-the-hold {old_landed}")
    print(f"  POST-209  exit {new_rc}  pushed-through-the-hold {new_landed}")
    ok = old_landed and old_rc == 0 and (not new_landed) and new_rc == 14
    if ok:
        print("  DISCRIMINATES: the old gate crossed a live hold and the new one "
              "refused it at exit 14")
    else:
        print("  ^^ the probe did not discriminate: the two halves agree, so it "
              "has measured nothing")
    return ok


ALL_NODES = sorted({n for _l, _p, _c, nodes in WHOLE for n in nodes}
                   | {n for _l, _p, _o, _n2, nodes in LINES for n in nodes})

#: THE CONTROL, FIRST AND NOT LAST: the pre-209 arms must be green on the
#: post-209 tree, or an arm below that reddens everything scores as a
#: reproduction while measuring that the script is broken.
print("=" * 78)
print("CONTROL: the arms that predate 209, on the POST-209 tree")
print("=" * 78)
_code, _out = run(OLD)
print(f"  {'PASS' if _code == 0 else 'RED '}  {summary(_out)}")
if _code != 0:
    print(_out[-2000:])
    sys.exit("209 broke a refusal that predates it; nothing below would mean anything")

print()
print("=" * 78)
print(f"PRECONDITION: the {BASE} blob must DIFFER from the working file")
print("=" * 78)
for _label, paths, _cmd, _nodes in WHOLE:
    for path in paths:
        head, live = sh(["git", "show", f"{BASE}:{path}"]), (REPO / path).read_text()
        assert head != live, (
            f"{path}: {BASE} and the working tree are identical -- 209 has landed, "
            f"or nothing changed. Either way this would measure one tree twice.")
        print(f"  differs  {path}  ({BASE} {len(head)} bytes, working {len(live)})")
for _label, path, old, _new, _nodes in LINES:
    n = (REPO / path).read_text().count(old)
    assert n == 1, f"{path}: the anchor appears {n} times, not 1"
    print(f"  anchor   {path}  x1")

print()
print("=" * 78)
print("BASELINE: every arm's tests on the POST-209 tree, which must be green")
print("=" * 78)
code, out = run(ALL_NODES)
print(f"  {'PASS' if code == 0 else 'RED '}  {summary(out)}")
if code != 0:
    print(out[-3000:])
    sys.exit("a failing baseline proves nothing and looks like proving everything")

still_green = 0
print()
print("=" * 78)
print("THE PROBE: does the PRE-209 gate push through a live hold record?")
print("=" * 78)
if not probe_pre209_crosses_a_hold():
    still_green += 1

print()
print("=" * 78)
print(f"WHOLE-FILE ARMS: the PRE-209 source ({BASE}) restored as a SET")
print("=" * 78)
for label, paths, cmd, nodes in WHOLE:
    snapshots = {p: (REPO / p).read_text() for p in paths}
    diff_before = diff_of(paths)
    before = sum(int(sh([*cmd, p]).strip() or 0) for p in paths)
    for p in paths:
        (REPO / p).write_text(sh(["git", "show", f"{BASE}:{p}"]))
        drop_pyc(p)
    after = sum(int(sh([*cmd, p]).strip() or 0) for p in paths)
    print(f"\n{label}")
    print(f"  sanity `{' '.join(cmd)}` over the set  post-209 {before}  ->  pre-209 {after}")
    assert before != after, (
        "THE SWITCH DID NOT SWITCH: both sides read the same. This is 178's fault "
        "(an honest count of the wrong tree), and the run stops rather than print +0.")
    code, out = run(nodes)
    print(f"  {'REPRODUCED' if code != 0 else 'STILL GREEN'}  {summary(out)}")
    if code == 0:
        still_green += 1
        print("  ^^ the arm did not reproduce: the tests do not pin what they claim")
    else:
        for line in out.splitlines():
            if line.startswith(("FAILED", "ERROR")):
                print(f"    {line}")
    for p, text in snapshots.items():
        (REPO / p).write_text(text)
        drop_pyc(p)
    restored = all((REPO / p).read_text() == t for p, t in snapshots.items())
    diff_after = diff_of(paths)
    print(f"  restored bytes-equal {restored}  "
          f"diff-identical-to-before {diff_after == diff_before}  "
          f"(baseline was {'DIRTY' if diff_before.strip() else 'CLEAN'})")
    assert restored and diff_after == diff_before, "the set DID NOT COME BACK"

#: NO LINE ARMS HERE, and the heading is not printed for an empty list: a section
#: header over nothing is how a reader concludes a class was checked. The reason is
#: in the module docstring.
if LINES:
    print()
    print("=" * 78)
    print("LINE ARMS")
    print("=" * 78)
for label, path, old, new, nodes in LINES:
    src = REPO / path
    snapshot, diff_before = src.read_text(), diff_of([path])
    assert snapshot.count(old) == 1, f"{path}: the anchor moved under this run"
    src.write_text(snapshot.replace(old, new))
    drop_pyc(path)
    print(f"\n{label}")
    print(f"  sanity  the `where` dict now reads  {new!r}")
    assert src.read_text().count(new) == 1, "the write did not take"
    code, out = run(nodes)
    print(f"  {'REPRODUCED' if code != 0 else 'STILL GREEN'}  {summary(out)}")
    if code == 0:
        still_green += 1
        print("  ^^ the arm did not reproduce: the tests do not pin what they claim")
    else:
        for line in out.splitlines():
            if line.startswith(("FAILED", "ERROR")):
                print(f"    {line}")
    src.write_text(snapshot)
    drop_pyc(path)
    restored, diff_after = src.read_text() == snapshot, diff_of([path])
    print(f"  restored bytes-equal {restored}  "
          f"diff-identical-to-before {diff_after == diff_before}  "
          f"(baseline was {'DIRTY' if diff_before.strip() else 'CLEAN'})")
    assert restored and diff_after == diff_before, f"{path} DID NOT COME BACK"

total = len(WHOLE) + len(LINES) + 1  # +1: the probe
print()
print("=" * 78)
print(f"{total} arm(s), {total - still_green} reproduced, {still_green} still green")
print("=" * 78)
sys.exit(1 if still_green else 0)
