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
    exit 0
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
    assert "0 file(s) selected" in marker(root).read_text()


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
    for word in ("systemd-run", "docker", "four_gates.sh", "arm_watcher",
                 "systemctl"):
        assert not any(word in ln for ln in code), (word, [ln for ln in code
                                                           if word in ln])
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
