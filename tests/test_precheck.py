"""`tools/precheck.sh`: `make lint` and the span's own tests, before a receipt is armed.

**EVERY ARM HERE STUBS `make` AND `uv` ON `PATH` AND DRIVES THE REAL SCRIPT IN A
FIXTURE REPO.** The subject's job is to run a lint and a pytest, and brief 180's
first end-to-end arm pointed the real `four_gates.sh` at the real tree and
launched the whole suite from inside the suite, twice. A test of a receipt tool
must not be able to start one: `test_IT_CANNOT_ARM_A_UNIT_START_A_GATE_OR_STOP_AN
_ENGINE` pins that the subject has no reach for any of it, and the fixture makes
the two programs that do real work into recorders.

**THE TARGET IS NEVER DRIVEN, THE SCRIPT IS.** `make` exits 2 on any failed
recipe whatever the recipe returned, so `make precheck` can tell GREEN from
NOT-GREEN and nothing finer. The five codes -- 0 green, 1 a red gate, 2 refused,
4 an empty set over a code span, 5 a dirty tree -- are the script's, and a caller
chaining on them calls the script.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "precheck.sh"

GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

#: `make`, as a RECORDER with two verbs. `lint` is gate 1; `print-uv` is how the
#: subject asks the Makefile for its own `$(UV)` rather than respelling
#: `command -v uv || $HOME/.local/bin/uv`. Both exits are the arm's to choose.
MAKE_STUB = r'''#!/usr/bin/env bash
{ printf 'make'; printf ' %s' "$@"; printf '\n'; } >> "$PC_CALLS"
for a in "$@"; do
  if [ "$a" = print-uv ]; then printf '%s\n' "${PC_UV:-}"; exit 0; fi
done
for a in "$@"; do
  if [ "$a" = lint ]; then
    echo "ruff: ${PC_LINT_RC:-0}"
    exit "${PC_LINT_RC:-0}"
  fi
done
echo "make stub: unknown target: $*" >&2
exit 2
'''

#: `uv`, as a RECORDER. Two shapes reach it: the collection (`--collect-only`)
#: and the run. The collection prints pytest's own `N tests collected` wording,
#: because the subject parses exactly that and a stub that printed a tidier
#: sentence would be testing the stub's grammar. `PC_COLLECT=` (SET AND EMPTY)
#: is how an arm drives "the collection printed no count at all", which is a
#: different event from "it collected zero".
UV_STUB = r'''#!/usr/bin/env bash
{ printf 'uv'; printf ' %s' "$@"; printf '\n'; } >> "$PC_CALLS"
for a in "$@"; do
  if [ "$a" = --collect-only ]; then
    if [ -n "${PC_COLLECT+x}" ] && [ -z "$PC_COLLECT" ]; then exit 0; fi
    printf '%s tests collected in 0.10s\n' "${PC_COLLECT:-7}"
    exit "${PC_COLLECT_RC:-0}"
  fi
done
echo "${PC_COLLECT:-7} passed in 0.20s"
exit "${PC_TEST_RC:-0}"
'''


#: The default span: ONE non-module path whose only test is connected to it by
#: the `named` matcher, which is the gates246 shape in miniature (a tool changed,
#: its test file not in the span).
DEFAULT_SPAN = {"tools/a_tool.sh": "#!/usr/bin/env bash\necho changed\n"}


def fixture(tmp_path: Path, *, tests: int = 60,
            span: dict[str, str] | None = DEFAULT_SPAN) -> tuple[Path, dict]:
    """A checkout holding the REAL tools, with `make` and `uv` recorded.

    **IT HAS A REAL `origin/main` AND A REAL SPAN ON TOP OF IT**, because the
    subject's default base is `origin/main` and a fixture without one would make
    every arm here a test of the UNMEASURED branch -- which is a real branch with
    an arm of its own in `tests/test_span_tests.py` and not the thing these arms
    are about. A bare repo, a push, and then the span's commit.

    The four `*/src` directories are deliberately ABSENT, so the subject's
    import-site clause reads NOT APPLICABLE by its own count rather than being
    switched off by a flag -- a state with a name, as it is in `four_gates.sh`.
    `tests/` carries 60 trivial files so the selection's population clears
    `span_tests.MIN_TRACKED` (50): below it the tool refuses rather than
    reporting a clean scan of almost nothing, which has its own arm next door.
    """
    root = tmp_path / "fix"
    (root / "tools").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "pyproject.toml").write_text('[project]\nname = "f"\nversion = "0"\n')
    (root / ".gitignore").write_text(".precheck/\n")
    for rel in ("tools/precheck.sh", "tools/span_tests.py",
                "tools/receipt_mode.py", "tools/union_check.py"):
        shutil.copy2(REPO / rel, root / rel)
    (root / "tools/precheck.sh").chmod(0o755)
    (root / "tools/a_tool.sh").write_text("#!/usr/bin/env bash\n:\n")
    (root / "tests/test_names_the_tool.py").write_text(
        'from pathlib import Path\n\nTOOL = Path("tools/a_tool.sh")\n\n\n'
        "def test_t():\n    assert TOOL\n")
    for i in range(tests):
        (root / f"tests/test_filler_{i}.py").write_text("def test_f():\n    pass\n")

    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in (("make", MAKE_STUB), ("uv", UV_STUB)):
        f = bindir / name
        f.write_text(body)
        f.chmod(0o755)
    calls = tmp_path / "calls.log"

    env = {**os.environ, **GIT_ENV,
           "PATH": f"{bindir}:{os.environ['PATH']}",
           "PC_CALLS": str(calls),
           "PC_UV": str(bindir / "uv")}
    origin = tmp_path / "origin.git"
    for cmd in (["git", "init", "-q", "-b", "main", "."],
                ["git", "add", "-A"],
                ["git", "commit", "-qm", "base"],
                ["git", "init", "-q", "--bare", "-b", "main", str(origin)],
                ["git", "remote", "add", "origin", str(origin)],
                ["git", "push", "-q", "origin", "main"]):
        subprocess.run(cmd, cwd=root, check=True, env=env, capture_output=True)
    if span:
        for rel, body in span.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(body)
        subprocess.run(["git", "add", "-A"], cwd=root, check=True, env=env,
                       capture_output=True)
        subprocess.run(["git", "commit", "-qm", "the span"], cwd=root, check=True,
                       env=env, capture_output=True)
    env["PC_ROOT"] = str(root)
    env["PC_CALLS_PATH"] = str(calls)
    return root, env


def run(root: Path, env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(root / "tools/precheck.sh"), *args],
                          capture_output=True, text=True, cwd=root, env=env)


def calls(env: dict) -> list[str]:
    """**THE DENOMINATOR IS PRINTED BY EVERY READER.** `grep -c` over a file that
    does not exist returns 0, so an arm asserting "no pytest ran" would pass on a
    run that never started."""
    p = Path(env["PC_CALLS_PATH"])
    return p.read_text().splitlines() if p.exists() else []


def pytest_runs(env: dict) -> list[str]:
    """The recorded `uv run pytest ...` lines that are RUNS, not collections.

    **ANCHORED ON THE RECORDED PROGRAM NAME, AND THAT IS A CORRECTION.** The
    first version of these arms asked `"pytest" in line`, and every recorded
    line matched: pytest's own `tmp_path` is under `/tmp/pytest-of-ryan/
    pytest-NNN/`, so the repo path inside the `make` lines carries the word.
    A pattern that matches the harness running it counts a pool and calls it a
    population -- gx10-1's census `grep` that matched its own shell, in a test
    double. Each stub writes its program name as the first word, which is the
    discriminator the substring was pretending to be.
    """
    return [ln for ln in calls(env)
            if ln.startswith("uv ") and "--collect-only" not in ln]


def marker(root: Path) -> Path | None:
    d = root / ".precheck"
    files = sorted(p for p in d.iterdir() if p.is_file()) if d.is_dir() else []
    return files[0] if len(files) == 1 else None


def tree_of(root: Path) -> str:
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD^{tree}"],
                          capture_output=True, text=True, check=True,
                          env={**os.environ, **GIT_ENV}).stdout.strip()


# --------------------------------------------------------------- the green path


def test_A_GREEN_RUN_WRITES_A_MARKER_NAMED_BY_THE_TREE_IT_CERTIFIED(tmp_path):
    """**KEYED ON THE TREE AND NOT ON HEAD.** A message amend churns the commit
    hash and changes nothing that was tested (CLAUDE.md, 2026-10-03), which is
    why the receipt prints TREE beside HEAD at all; a marker keyed on HEAD would
    send an operator back through eighty minutes of gates over a byte-identical
    tree. The FILENAME is the tree id so the gate's read is a stat, and the FIRST
    LINE repeats it so a marker copied between trees is caught by its contents."""
    root, env = fixture(tmp_path)
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 0, got.stdout + got.stderr
    m = marker(root)
    assert m is not None and m.name == tree_of(root), got.stdout
    assert m.read_text().splitlines()[0] == f"tree {tree_of(root)}"
    assert "PRECHECK GREEN tree " + tree_of(root) in got.stdout, got.stdout
    #: AND BOTH GATES REALLY RAN. A green that ran neither would be the whole
    #: fault one level up.
    assert any(ln.startswith("make ") and ln.endswith(" lint") for ln in calls(env)), \
        calls(env)
    assert pytest_runs(env), calls(env)


def test_THE_COLLECTED_COUNT_IS_PRINTED_BEFORE_THE_VERDICT(tmp_path):
    """Brief 247 step 1, in its words. A run that printed only its verdict could
    not be told from one that selected files pytest then ignored -- the same
    reason `four_gates.sh` prints `live-set OUT OF SCOPE: N deselected` rather
    than the fact alone."""
    root, env = fixture(tmp_path)
    env["PC_COLLECT"] = "42"
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 0, got.stdout + got.stderr
    lines = got.stdout.splitlines()
    count_at = next(i for i, ln in enumerate(lines) if "42 tests collected" in ln)
    verdict_at = next(i for i, ln in enumerate(lines) if ln.startswith("PRECHECK GREEN"))
    assert count_at < verdict_at, got.stdout
    assert "42 tests collected" in (marker(root).read_text()), marker(root).read_text()


def test_A_DOCS_ONLY_SPAN_IS_CERTIFIED_ON_LINT_ALONE_AND_SAYS_SO(tmp_path):
    """**AN INAPPLICABLE QUESTION IS NOT A CLEAN SCAN**, and it is also not a
    refusal: a docs-only span publishes no code, `make lint` is the whole of the
    pre-check for one (CLAUDE.md's docs-only route says the same), and refusing
    it would make the override routine on every records push -- which is how an
    override stops being read (246 step 1's amendment, in full)."""
    root, env = fixture(tmp_path, span={"docs/NOTE.md": "a note\n"})
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 0, got.stdout + got.stderr
    assert "NO TESTS TO RUN" in got.stdout, got.stdout
    assert "EMPTY (NOT APPLICABLE)" in got.stdout, got.stdout
    assert marker(root) is not None
    #: AND NO PYTEST RAN. The marker is honest about what it certifies.
    assert pytest_runs(env) == [], calls(env)
    assert "0 of " in marker(root).read_text(), marker(root).read_text()
    assert "test file(s) selected by span" in marker(root).read_text()


# ------------------------------------------------- the marker is written on green ONLY


def test_A_RED_LINT_WRITES_NO_MARKER(tmp_path):
    """Brief 247 step 3: "the marker written only on green". Gate 1."""
    root, env = fixture(tmp_path)
    env["PC_LINT_RC"] = "1"
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 1, got.stdout + got.stderr
    assert "PRECHECK RED: `make lint` exited 1" in got.stderr, got.stderr
    assert not (root / ".precheck").exists(), sorted((root / ".precheck").iterdir())
    #: AND IT STOPPED THERE. A lint that reds and a pytest that runs anyway
    #: would spend the minutes this exists to save.
    assert pytest_runs(env) == [], calls(env)


def test_A_RED_PYTEST_WRITES_NO_MARKER(tmp_path):
    """Gate 2, and the event the whole brief is about: these are the 40 failures
    gates246 paid eighty minutes of FULL window to discover."""
    root, env = fixture(tmp_path)
    env["PC_TEST_RC"] = "1"
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 1, got.stdout + got.stderr
    assert "PRECHECK RED: the span's own tests exited 1" in got.stderr, got.stderr
    assert not (root / ".precheck").exists()


def test_A_DIRTY_TREE_REFUSES_AT_5_AND_NAMES_ITS_LINES(tmp_path):
    """**THE MARKER NAMES A TREE ID, AND A DIRTY TREE'S RUN DID NOT TEST THE TREE
    THAT ID NAMES.** The span is computed from COMMITS, so uncommitted work is
    invisible to it and `receipt_mode.py` refuses for the same reason. PATHS
    NAMED AND NOT ONLY COUNTED (task 204): `dirty-lines-before 1` cost gx10-1 the
    hand-moving in gates191d because it said the tree was dirty and not WHICH
    FILE."""
    root, env = fixture(tmp_path)
    (root / "tools/a_tool.sh").write_text("#!/usr/bin/env bash\necho uncommitted\n")
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 5, got.stdout + got.stderr
    assert "the tree is DIRTY (1 line(s))" in got.stderr, got.stderr
    assert "tools/a_tool.sh" in got.stderr, got.stderr
    assert not (root / ".precheck").exists()
    assert calls(env) == [], calls(env)


def test_AN_EMPTY_SET_OVER_A_CODE_SPAN_IS_A_RED_AND_WRITES_NO_MARKER(tmp_path):
    """Exit 4 travels out of `tools/span_tests.py` as its own code and is not
    flattened into "refused": "no test reaches this change" and "I could not
    look" are opposite findings."""
    root, env = fixture(tmp_path, span={"deploy/unit.service": "[Unit]\n"})
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 4, got.stdout + got.stderr
    assert "EMPTY OVER A CODE SPAN" in got.stdout, got.stdout
    assert not (root / ".precheck").exists()


def test_A_SELECTION_THAT_COLLECTS_NOTHING_IS_UNREADABLE_AND_NOT_GREEN(tmp_path):
    """**A NON-EMPTY FILE SET THAT COLLECTS NO TESTS CERTIFIES NOTHING**, and a
    collection that printed no count at all is not a zero. Driven with the stub
    silent rather than with it printing `0 tests collected`, because the silent
    case is the one a parser reads as success."""
    root, env = fixture(tmp_path)
    env["PC_COLLECT"] = ""
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 2, got.stdout + got.stderr
    assert "reported NO" in got.stderr and "tests collected" in got.stderr, got.stderr
    assert not (root / ".precheck").exists()
    #: and the RUN never happened: a collection nobody could read must not be
    #: followed by a run whose green would be quoted.
    assert pytest_runs(env) == [], calls(env)


def test_AN_UNRESOLVABLE_UV_IS_A_REFUSAL_AND_NOT_A_PASS(tmp_path):
    """An instrument that could not run says so. `four_gates.sh`'s per-file step
    prints `UNREAD ... THIS IS NOT A PASS` for the same event; here there is a
    marker at stake, so it is a refusal rather than a line."""
    root, env = fixture(tmp_path)
    env["PC_UV"] = "/nonexistent/uv"
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 2, got.stdout + got.stderr
    assert "could not resolve a uv" in got.stderr, got.stderr
    assert not (root / ".precheck").exists()


def test_THE_TEST_SEAM_AND_THE_MAKEFILE_ARE_BOTH_NAMED_IN_THE_OUTPUT(tmp_path):
    """`PRECHECK_UV` exists so these arms can run, which is the role
    `FOUR_GATES_MODE_TOOL` and `IMPORT_SITE_PY` play one file along -- and the
    line PRINTS which of the two answered, so an operator who points it
    somewhere is choosing to rather than drifting."""
    root, env = fixture(tmp_path)
    got = run(root, env, "--repo", str(root))
    assert "from the Makefile's own $(UV)" in got.stdout, got.stdout
    root2, env2 = fixture(tmp_path / "b")
    env2["PRECHECK_UV"] = env2["PC_UV"]
    env2["PC_UV"] = "/nonexistent/uv"
    got2 = run(root2, env2, "--repo", str(root2))
    assert got2.returncode == 0, got2.stdout + got2.stderr
    assert "from PRECHECK_UV (the test seam)" in got2.stdout, got2.stdout


# ------------------------------------------------------------------ the boundaries


def test_A_HANDED_ROOT_THAT_IS_NOT_THE_RESOLVED_ONE_REFUSES(tmp_path):
    """CLAUDE.md: a tool takes the place it acts on as an argument, prints
    resolved beside handed, and refuses when they differ. A pre-check that linted
    one tree and certified another's tree id is worse than no pre-check."""
    root, env = fixture(tmp_path)
    other, _ = fixture(tmp_path / "b")
    got = run(root, env, "--repo", str(other))
    assert got.returncode == 2, got.stdout + got.stderr
    assert "repo HANDED" in got.stdout and "repo RESOLVED" in got.stdout, got.stdout
    assert "is not the tree these tools live in" in got.stderr, got.stderr
    assert not (root / ".precheck").exists()


def test_IT_CANNOT_ARM_A_UNIT_START_A_GATE_OR_STOP_AN_ENGINE():
    """**A TEST OF A WINDOW SCRIPT MUST NOT BE ABLE TO START ONE** (CLAUDE.md,
    after brief 180's first end-to-end arm launched the whole suite from inside
    the suite, twice). The pre-check is upstream of every one of those, so the
    cheapest guarantee is that it has no reach for them at all: asserted over the
    EXECUTABLE lines, because this file's own header names three of the four
    words and a whole-file grep would match the sentence forbidding them."""
    lines = TOOL.read_text().splitlines()
    code = [ln for ln in lines if not ln.lstrip().startswith("#")]
    comments = [ln for ln in lines if ln.lstrip().startswith("#")]
    assert len(code) > 60 and len(comments) > 60, (len(code), len(comments))
    #: **345 NARROWED THIS BY ONE WORD -- PRINTED, NOT RUN -- AND THE PROPERTY
    #: IT GUARANTEES IS UNCHANGED.** The brief asks the green verdict to print
    #: the EXACT detached-run and wait commands for the receipt it predicts,
    #: because decision 117 was written and was not happening and a rule with
    #: no call site is advice (the 10-30 audit: 14,048 API calls, 3.72 billion
    #: cached tokens). So these words now appear in this script -- inside
    #: `echo` STRINGS. An `echo` of a command is not reach for one, and the
    #: distinction is drawn here rather than dropped: a line holding one of
    #: these words must BEGIN with `echo` or `printf`, so the only thing the
    #: pre-check can do with a receipt tool is name it to the operator.
    printed = 0
    for word in ("systemd-run", "docker", "four_gates.sh", "arm_watcher",
                 "systemctl"):
        for ln in code:
            if word not in ln:
                continue
            assert ln.lstrip().startswith(("echo ", "printf ")), (word, ln)
            printed += 1
    #: THE DENOMINATOR FOR THE RELAXATION ITSELF: if nothing is printed, this
    #: loop is the old assertion with extra words, and the next edit that
    #: EXECUTES one of them would be caught by luck rather than by this test.
    assert printed >= 2, ("the printed-command branch is not exercised, so "
                          "this arm no longer measures what it allows", printed)
    #: the strip is load-bearing and not cosmetic: the prose DOES name them.
    assert any("four_gates.sh" in ln for ln in comments)


def test_THE_MARKER_DIRECTORY_IS_IGNORED_BY_THIS_REPO():
    """**AN INSTRUMENT MUST NOT TRIP THE ASSERTION IT EXISTS TO SERVE.** Importing
    `receipt_mode` wrote `tools/__pycache__/` and took the receipt's own
    `dirty-lines-before` from 1 to 2, naming the directory the check had just
    created (246 step 1). A tracked `.precheck/` would do the same to every
    receipt after this one, and `git check-ignore` is the question git itself
    answers."""
    got = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q",
                          ".precheck/0123456789abcdef"], capture_output=True)
    assert got.returncode == 0, "`.precheck/` is not gitignored in this repo"


def test_THE_MAKEFILE_TARGET_HANDS_THE_SCRIPT_ITS_OWN_CURDIR():
    """The `box_census.sh` no-caller shape: a tool nothing calls guards nothing,
    and `make precheck` is the way in the brief names."""
    text = (REPO / "Makefile").read_text()
    assert "tools/precheck.sh --repo $(CURDIR)" in text, text[:200]
    assert "\nprecheck:" in text


def test_THE_SCRIPT_PARSES():
    """`bash -n` checks the grammar and not the argv, which is why every path
    above is also DRIVEN."""
    assert subprocess.run(["bash", "-n", str(TOOL)]).returncode == 0


# ======= BRIEF 345: THE EXIT OF A PIPED COMMAND IS NOT THE COMMAND'S EXIT ====


def test_345_A_COLLECTOR_THAT_FAILED_IS_NOT_A_COUNT_IT_HAPPENED_TO_PRINT(tmp_path):
    """**THE THIRD INSTRUMENT THAT ANSWERED ABOUT THE WRONG SUBJECT, 2026-10-30.**

    Three times in one night an agent piped a tool through `tail` and read
    `$?` as the TOOL's exit: `make test` (where the 0 was `tail`'s and 19 of
    the 20 retained lines were the replay set) and `union_check.py` twice,
    where it printed `VERDICT: 0` while its real exit was 4 -- it came within
    one line of reporting "the union route is available" on that reading.

    The same shape was HERE, in the collected count: the collector's exit was
    never read at all, only the emptiness of what survived
    `| tail -3 | grep -oE ... | head -1`. So a `uv run pytest --collect-only`
    that CRASHED after printing a summary line left a non-empty `$COLLECTED`,
    and the pre-check went on to certify the tree.

    **THE ARM DRIVES THE PIPE'S FIRST COMMAND TO FAIL** -- the stub prints the
    count pytest prints and exits 2 -- and asserts the script NOTICES. A flag
    assertion (`set -o pipefail` is in the source) would prove nothing here:
    `pipefail` cannot help a pipeline whose status nobody reads, which is why
    the repair is the collector's exit read ON ITS OWN LINE.
    """
    root, env = fixture(tmp_path)
    env["PC_COLLECT_RC"] = "2"

    got = run(root, env, "--repo", str(root))

    assert got.returncode == 2, (got.returncode, got.stdout, got.stderr)
    assert "collect" in (got.stdout + got.stderr).lower()
    assert "exit 2" in got.stdout + got.stderr, (got.stdout, got.stderr)
    assert marker(root) is None, "a crashed collection certified the tree"
    #: AND THE RUN NEVER STARTED: the refusal is before the pytest, not after.
    assert pytest_runs(env) == [], pytest_runs(env)


def test_345_A_GREEN_COLLECTION_IS_UNCHANGED_BY_THAT_READ(tmp_path):
    """The control: exit 0 from the collector still certifies, so the arm above
    is measuring the exit and not the fixture."""
    root, env = fixture(tmp_path)

    got = run(root, env, "--repo", str(root))

    assert got.returncode == 0, (got.stdout, got.stderr)
    assert marker(root) is not None


GATE_SCRIPTS = ("push_gate.sh", "precheck.sh", "four_gates.sh",
                "window_receipt.sh", "nightly_receipt.sh")


def test_345_NO_GATE_SCRIPT_READS_A_PIPELINES_STATUS_AS_ITS_FIRST_COMMANDS(
        ):
    """**THE CROSS-SCRIPT PIN THE BRIEF ASKS FOR, AND IT IS NOT A FLAG READ.**

    Every gate script sets `pipefail`, which is necessary and is NOT the whole
    rule: `pipefail` gives a pipeline the status of its last FAILING command,
    so `tool | tail` reports the tool's failure -- but a command SUBSTITUTION
    (`X=$(tool | tail)`) swallows it, and a pipeline nobody reads reports
    nothing at all. Both shapes were live on 2026-10-30.

    So the property pinned is the one CLAUDE.md states ("never pipe a command
    whose exit gates an action"): no `$?` or `${PIPESTATUS[*]}` read in these
    five files sits under a pipeline whose first command is a tool. Asserted
    with a denominator, because a scan that matched nothing would pass on a
    file it could not read.
    """
    read_exit = 0
    for name in GATE_SCRIPTS:
        lines = (REPO / "tools" / name).read_text().splitlines()
        for i, line in enumerate(lines):
            bare = line.split("#", 1)[0].strip()
            if not bare.endswith("=$?") and bare != "rc=$?":
                continue
            read_exit += 1
            prev = ""
            for back in range(i - 1, max(i - 4, -1), -1):
                cand = lines[back].split("#", 1)[0].strip()
                if cand:
                    prev = cand
                    break
            #: A PIPE IN THE COMMAND WHOSE EXIT IS BEING READ. `|| true`,
            #: `||` and `|&` are not pipes; a bare `|` between two commands is.
            stripped = prev.replace("||", "").replace("|&", "")
            assert "|" not in stripped, (
                f"{name}:{i + 1} reads an exit code from a pipeline, so the "
                f"code it reads may be the LAST command's", prev)
    assert read_exit >= 10, (
        "this scan found almost no exit reads, so it is not measuring the "
        "five gate scripts", read_exit)


#: The classifier as a NAMED STUB. `$PUSH_RECEIPT_MODE` is the seam
#: `tools/push_gate.sh` already uses and it names WHICH TOOL ANSWERS, never
#: what it answers -- so the pre-check and the lander ask one question through
#: one seam, and an operator who redirects it redirects both.
#:
#: **IT IS NEEDED HERE FOR A MEASURED REASON AND NOT FOR CONVENIENCE.** The
#: real classifier cannot answer LIGHT in this fixture at all: its replay
#: trigger imports the tree being classified, the fixture deliberately has no
#: `*/src` directories, and an unmeasured trigger is FULL by design ("the
#: expensive mode is the only safe answer to a question nobody could ask").
#: So the LIGHT branch is reachable only through the seam, and the arm below
#: pins that the UNSTUBBED default is the real tool.
def classifier(tmp_path: Path, mode: str, rc: int | None = None) -> Path:
    out = tmp_path / f"classify_{mode.lower()}_{rc}.py"
    code = rc if rc is not None else (0 if mode == "LIGHT" else 1)
    out.write_text("import sys\n"
                   f"print('mode: {mode}')\n"
                   f"raise SystemExit({code})\n")
    return out


def test_345_THE_GREEN_VERDICT_PRINTS_THE_EXACT_WAIT_COMMAND_FOR_THE_RECEIPT_IT_PREDICTS(
        tmp_path):
    """**A RULE THAT IS WRITTEN AND NOT HAPPENING IS A RULE WITH NO CALL SITE.**

    Decision 117 has said since 2026-10-29 that a wait is one sleeping command
    or a detached unit. The 10-30 audit (14,048 API calls and 3.72 billion
    cached-context tokens across the three sessions, up from 10,458 and 2.2
    billion) says it did not happen. So the command is PRINTED where the
    operator is standing when the wait becomes necessary -- the instant a
    pre-check goes green and a receipt is next -- and it is the EXACT command,
    with this tree's own unit name in it, not a shape to be adapted.

    Both halves are asserted because a detached run with no wait is the
    thousand calls again, and a wait with no detached run is a wait on nothing.
    """
    root, env = fixture(tmp_path)
    env["PUSH_RECEIPT_MODE"] = str(classifier(tmp_path, "LIGHT"))

    got = run(root, env, "--repo", str(root))

    assert got.returncode == 0, (got.stdout, got.stderr)
    out = got.stdout
    assert "receipt LIGHT" in out, out
    assert "systemd-run --user --unit=" in out, out
    assert f"WorkingDirectory={root}" in out, out
    assert "tools/wait_on.sh unit " in out, out
    assert "--max 590" in out, out
    #: THE UNIT NAME IS THE SAME ONE IN BOTH COMMANDS, or the wait is on a unit
    #: nobody started -- which is the shape of the waiter that counted itself.
    armed = [ln for ln in out.splitlines()
             if "--unit=" in ln][0].split("--unit=")[1].split()[0]
    waited = [ln for ln in out.splitlines() if "wait_on.sh unit" in ln][0]
    assert f"{armed}.service" in waited, (armed, waited)
    #: AND IT NAMES THIS TREE, so two trees' receipts cannot collide on one
    #: unit name (`--collect` would refuse the second).
    assert tree_of(root)[:8] in armed, (armed, tree_of(root))


def test_345_A_FULL_PREDICTION_GETS_THE_RECEIPTS_OWN_WAIT(tmp_path):
    """The other branch, and it is a different command: a FULL window is armed
    through `arm_watcher.sh` and waited on by the unit it arms."""
    root, env = fixture(tmp_path)
    env["PUSH_RECEIPT_MODE"] = str(classifier(tmp_path, "FULL"))

    got = run(root, env, "--repo", str(root))

    assert got.returncode == 0, (got.stdout, got.stderr)
    assert "receipt FULL" in got.stdout, got.stdout
    assert "arm_watcher.sh" in got.stdout, got.stdout
    assert "tools/wait_on.sh unit gates-" in got.stdout, got.stdout
    #: **AND EXIT 3 IS NAMED AS NOT-A-FAILURE**, because that is the one thing
    #: a reader of a 95-minute window needs to know about a 590-second wait.
    assert "exit 3 from the wait is NOT a failure" in got.stdout, got.stdout


def test_345_AN_UNREADABLE_MODE_IS_SAID_OUT_LOUD_AND_IS_NOT_A_SILENT_OMISSION(
        tmp_path):
    """A blind instrument means ABSENT, never LIGHT. The green verdict still
    stands -- the prediction is advice and the marker above it is the
    certificate -- but the line says the mode could not be read, and it does
    not guess at the cheap one."""
    root, env = fixture(tmp_path)
    env["PUSH_RECEIPT_MODE"] = str(classifier(tmp_path, "BROKEN", rc=2))

    got = run(root, env, "--repo", str(root))

    assert got.returncode == 0, (got.stdout, got.stderr)
    assert marker(root) is not None, "the prediction became a gate"
    assert "receipt UNREADABLE" in got.stdout, got.stdout
    assert "will not guess" in got.stdout, got.stdout
    #: AND THE CLASSIFIER'S OWN WORDS TRAVEL, so the operator is not told
    #: "unreadable" with no way to find out why.
    assert "classifier mode: BROKEN" in got.stdout, got.stdout


def test_345_THE_SEAM_ONLY_NAMES_THE_TOOL_AND_THE_DEFAULT_IS_THE_REAL_ONE(tmp_path):
    """**THE MODE IS THE CLASSIFIER'S AND THE SEAM NAMES WHO ANSWERS, NEVER
    WHAT** (`receipt_mode.py`: "a mode a caller passes is a mode a caller gets
    wrong at 2 a.m."). Unstubbed, the fixture's own copy of the real tool
    answers -- FULL here, by its own unmeasured-trigger rule, since a fixture
    with no `*/src` cannot be imported by the replay trigger -- so the default
    is the real classifier and not a built-in guess."""
    root, env = fixture(tmp_path)
    assert "PUSH_RECEIPT_MODE" not in env

    got = run(root, env, "--repo", str(root))

    assert got.returncode == 0, (got.stdout, got.stderr)
    assert "receipt FULL" in got.stdout, got.stdout
    #: ITS REASON IS THE REAL TOOL'S, which is how we know which tool answered.
    assert "receipt_mode.py" in TOOL.read_text()


# ------------------------------------------- 340: the verdict says what it ran


def test_340_THE_VERDICT_AND_THE_CERTIFICATE_SAY_N_OF_M_SELECTED_BY_SPAN(tmp_path):
    """**THE WORD GREEN DID THE DAMAGE, SO THE WORD GREEN NOW CARRIES ITS
    SUBJECT.**

    338's receipt (gx10-1) went RED thirteen minutes after this script printed
    GREEN, on `tests/test_no_worktree_root_is_spelled.py` -- a whole-tree arm no
    span reaches. Nothing was wrong with the run: it was green over 46 of 411
    test files and said only "GREEN". A reader took that for a prediction about
    the receipt's suite, which is the one reading a bare numerator invites.

    So BOTH the verdict line and the marker carry N and M and the word `span`,
    and the numbers come from `span_tests.py --counts` rather than from its
    prose. The marker matters as much as the line: `four_gates.sh` and
    `window_receipt.sh` echo `sed -n '2,8p'` of it into the receipt a reader
    quotes, so that is where the two numbers have to survive -- which is also
    why the `tests` line stays ONE line and the marker stays seven.
    """
    root, env = fixture(tmp_path)
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 0, got.stdout + got.stderr
    #: the fixture is 61 tracked test files (60 fillers + the one that names the
    #: tool), and the span selects the one. READ OFF THE RUN, not typed: the
    #: assertion is the SHAPE of the sentence and its two numbers agreeing with
    #: the selection the script printed.
    verdict = next(ln for ln in got.stdout.splitlines()
                   if ln.startswith("PRECHECK GREEN over "))
    assert verdict == ("PRECHECK GREEN over 1 of 61 test file(s), selected by "
                       "span; the receipt runs all 61"), verdict
    text = marker(root).read_text()
    assert len(text.splitlines()) == 7, text
    tests_line = next(ln for ln in text.splitlines() if ln.startswith("tests "))
    assert tests_line == ("tests 1 of 61 test file(s) selected by span (1 "
                          "reached, 0 whole-tree arm(s) always); 7 tests "
                          "collected; pytest 0 over 7 tests collected; the "
                          "receipt runs all 61"), tests_line
    #: AND THE LINE THAT PRINTS THE SPLIT BEFORE THE RUN, which is what lets a
    #: reader tell an in-span file from an arm from a file in neither.
    assert "1 of 61 tracked test file(s) selected BY SPAN" in got.stdout, got.stdout
    assert "60 not in the span" in got.stdout, got.stdout
    assert "THE RECEIPT RUNS ALL 61" in got.stdout, got.stdout


def test_340_AN_UNREADABLE_DENOMINATOR_REFUSES_RATHER_THAN_PRINTING_N_ALONE(tmp_path):
    """**THE ONE SENTENCE THIS BRIEF EXISTS TO STOP CANNOT BE THE FALLBACK.** If
    the counts file comes back without its population, the verdict line would
    have to print N with no M beside it -- exactly the output 338 misread -- so
    that is a REFUSAL (exit 2, no marker) and never a quieter green. Driven by
    pointing the script at a `span_tests.py` that writes a selection and no
    counts, which is what a half-reverted tool looks like.
    """
    #: COMMITTED AS THE SPAN, because the subject refuses at exit 5 on a dirty
    #: tree and an uncommitted stub would be testing THAT refusal instead.
    root, env = fixture(tmp_path, span={"tools/span_tests.py": (
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "open(out, 'w').write('tests/test_names_the_tool.py\\n')\n"
        "print('verdict: SET -- 1 test file(s) selected for this span')\n")})
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 2, got.stdout + got.stderr
    assert "its --counts file is" in got.stderr, got.stderr
    assert "NO MARKER WRITTEN" in got.stderr, got.stderr
    assert marker(root) is None
    assert pytest_runs(env) == [], calls(env)


# ------------------------- 348 item 4: the printed command meets the real parser


def _printed_full_arm(stdout: str, nth: int = 0) -> list[str]:
    """The arm command the FULL verdict prints, joined over its `\\`
    continuations and split the way a shell would, `<NNN>` filled in."""
    import shlex

    lines = stdout.splitlines()
    starts = [i for i, ln in enumerate(lines) if "arm_watcher.sh" in ln]
    start = starts[nth]
    joined = ""
    for ln in lines[start:]:
        joined += ln.strip()
        if not joined.endswith("\\"):
            break
        joined = joined[:-1] + " "
    return shlex.split(joined.replace("<NNN>", "348"))


def _window_receipt_parser() -> str:
    """`window_receipt.sh`'s OWN positional parser, cut out of the script by
    its first and last lines -- the text that runs, not a re-spelling of it.
    Run alone it cannot arm, stop or create anything: it is three
    assignments, a `case` that refuses at 92, and a `shift`."""
    src = (REPO / "tools/window_receipt.sh").read_text()
    a = src.index('W="${1:?worktree}"')
    b = src.index("shift 3 2>/dev/null || shift $#", a)
    return src[a:b]


def _arm_watcher_flags() -> set[str]:
    """Every `--flag)` label in `arm_watcher.sh`'s argument `case`."""
    import re

    src = (REPO / "tools/arm_watcher.sh").read_text()
    return set(re.findall(r"^\s+(--[a-z-]+)\)", src, flags=re.M))


def test_348_THE_PRINTED_FULL_ARM_PARSES_IN_THE_SCRIPTS_IT_NAMES(tmp_path):
    """**A STATEMENT ABOUT AN INTERFACE THAT NOTHING CHECKED AGAINST IT.**

    345 printed `window_receipt.sh --task <NNN> --unit gates-...` as the exact
    command to arm. `window_receipt.sh` takes POSITIONALS -- `<worktree>
    <archive-dir> <guard-min>` -- so it read the worktree as `--task` and the
    guard ceiling as `--unit`, and refused at 92; 340's agent hit it on
    2026-10-31 and used the positional form by hand. The flags were
    `arm_watcher.sh`'s.

    So the PRINTED SHAPE is run: the half after `--` through the receipt
    script's own parser (cut from the script, not retyped), the half before
    `--` against `arm_watcher.sh`'s own `case` labels. The worktree it hands
    the receipt must be the tree the pre-check certified.
    """
    root, env = fixture(tmp_path)
    env["PUSH_RECEIPT_MODE"] = str(classifier(tmp_path, "FULL"))
    got = run(root, env, "--repo", str(root))
    assert got.returncode == 0, (got.stdout, got.stderr)

    #: 421: TWO ARMS ARE PRINTED -- the engine-free phase, then the window -- and
    #: both are run through the two parsers, in that order.
    assert sum("tools/arm_watcher.sh" in ln for ln in got.stdout.splitlines()) == 2, got.stdout
    for nth, ceiling in ((0, "derive"), (1, "window")):
        _check_printed_arm(_printed_full_arm(got.stdout, nth), root, ceiling)


def _check_printed_arm(argv: list[str], root, ceiling: str) -> None:
    assert argv[0].endswith("tools/arm_watcher.sh"), argv
    assert argv[argv.index("--ceiling") + 1] == ceiling, argv
    sep = argv.index("--")
    wrapper, receipt = argv[1:sep], argv[sep + 1:]

    #: THE WRAPPER HALF: every flag it was handed is one it parses.
    known = _arm_watcher_flags()
    assert {"--task", "--unit", "--ceiling", "--workdir"} <= known, known
    flags = [a for a in wrapper if a.startswith("--")]
    assert flags and set(flags) <= known, (flags, sorted(known))

    #: THE RECEIPT HALF, THROUGH THE RECEIPT'S OWN PARSER.
    assert receipt[0].endswith("tools/window_receipt.sh"), receipt
    probe = (_window_receipt_parser()
             + '\nprintf "W=%s\\nOUT=%s\\nGUARD_MIN=%s\\n" "$W" "$OUT" "$GUARD_MIN"\n')
    parsed = subprocess.run(["bash", "-c", probe, "window_receipt.sh", *receipt[1:]],
                            capture_output=True, text=True)
    assert parsed.returncode == 0, (receipt, parsed.stdout, parsed.stderr)
    got_vars = dict(ln.split("=", 1) for ln in parsed.stdout.splitlines())
    assert got_vars["W"] == str(root), got_vars
    #: 421: `derive`, the guard is derived; a number would be a typed guard.
    assert got_vars["GUARD_MIN"] == "derive" or got_vars["GUARD_MIN"].isdigit(), got_vars
    assert not got_vars["OUT"].startswith("-"), got_vars
    #: and the phase: the engine-free arm says so, the window arm does not
    assert ("--phase" in receipt) == (ceiling == "derive"), receipt
