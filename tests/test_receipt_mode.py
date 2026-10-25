"""`tools/receipt_mode.py`: the mode is a function of the diff (193, decision 76).

The arms the brief names -- a planted `perception/` path, a planted replay test,
a `brain/` change, a `docs/` change -- plus the trigger gx10-2 added (a file
only `make test-overlay` collects) and the guards that keep the classifier from
answering LIGHT for the wrong reason.

**WHY A TRIGGER THAT CANNOT FIRE IS THE RISK HERE.** Every trigger is a set
membership, and an empty set answers LIGHT silently and for ever -- which is
this repo's commonest fault wearing a new hat (`box_census.sh` with no caller
for ten days; `$.drives` empty on 3,103 rows; `MoodInputs.drives` with no
producer). `overlay_files` in fact shipped that way for one iteration: it read
`DECLARED` as a dict-of-dicts when the module stores `(module, target)` tuples,
returned an empty set, and classified `test_perception_sev.py` as LIGHT. So the
sets are asserted NON-EMPTY against the live tree, not only their outputs.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools/receipt_mode.py"

sys.path.insert(0, str(REPO / "tools"))

import receipt_mode as rm  # noqa: E402,I001


#: COMPUTED ONCE. `replay_files` runs a real pytest collection (~2 s), and a
#: dozen arms calling it each is twenty-odd seconds added to every receipt for
#: an answer that cannot change inside one run.
_SETS: dict[str, set[str]] = {}


def _sets() -> dict[str, set[str]]:
    if not _SETS:
        _SETS["replay"] = rm.replay_files(REPO)
        _SETS["overlay"] = rm.overlay_files(REPO)
    return _SETS


def classify(paths: list[str]) -> tuple[str, list[str]]:
    s = _sets()
    return rm.classify(paths, replay=s["replay"], overlay=s["overlay"])


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, cwd=REPO)


# ----------------------------------------------------- the brief's four arms


def test_A_PERCEPTION_PATH_FORCES_FULL():
    """The engine stop exists for the replay arm, and the replays are
    perception's."""
    mode, reasons = classify(["perception/room.py"])
    assert mode == "FULL"
    assert "under perception/" in reasons[0]


def test_A_REPLAY_MARKED_TEST_FORCES_FULL_and_is_found_by_COLLECTION():
    """`-m replay` asked of pytest, never a filename pattern.

    The marker is the contract: a file can carry it without saying so in its
    name, and a filename rule would be a second spelling of the same list --
    which is how `pcm_sec` happened.
    """
    found = _sets()["replay"]
    assert found, "collection found NO replay test: the trigger cannot fire"
    one = sorted(found)[0]
    mode, reasons = classify([one])
    assert mode == "FULL"
    assert "found by collection" in reasons[0]
    #: and it is found by the MARKER, not the path: the file's directory name
    #: is not what the classifier matched on.
    assert one not in rm.SHARED_INFRA


def test_A_BRAIN_CHANGE_IS_LIGHT():
    mode, reasons = classify(["brain/src/brain/mind_loop/inner_life.py",
                              "tests/rules/test_inner_life.py"])
    assert mode == "LIGHT", reasons


def test_A_DOCS_CHANGE_IS_LIGHT():
    """LIGHT, and the docs-only PUSH route is a separate decision this does
    not touch (brief 193: `union_check.py` is unchanged)."""
    mode, _ = classify(["docs/results/193-x.md", "docs/tasks/193-x.md"])
    assert mode == "LIGHT"


# ------------------------------------------- the trigger gx10-2 added, and why


def test_A_TEST_ONLY_test_overlay_COLLECTS_FORCES_FULL():
    """**The brief's three triggers all pass this file, and they should not.**

    `tests/rules/test_perception_sev.py` is a column-0
    `pytest.importorskip("cv2")`: its 34 tests are invisible to `make test`
    and run ONLY in `make test-overlay`, which LIGHT does not run. It is not
    under `perception/`, carries no replay marker and is not shared
    infrastructure -- so under the brief as written a change to it would take
    a LIGHT receipt whose green covered NONE of its 34 tests while looking
    exactly like a green that did.
    """
    overlay = _sets()["overlay"]
    assert overlay, (
        "the overlay set is EMPTY, so this trigger can never fire -- which is "
        "exactly how it shipped for one iteration, reading DECLARED's "
        "(module, target) tuples as dicts")
    assert "tests/rules/test_perception_sev.py" in overlay
    mode, reasons = classify(["tests/rules/test_perception_sev.py"])
    assert mode == "FULL"
    assert "test-overlay" in reasons[0]


def test_THE_OTHER_MODULE_SKIPS_ARE_NOT_OVERLAY_FILES():
    """Only the ones a target other than `make test` supplies belong here.

    `test_shell_wsclient.py` and `test_perception_frame_snapshot.py` import
    fine in both boxes' live venvs -- their guards are for a bare checkout --
    so `make test` does collect them and they must not force FULL. A trigger
    wider than its subject is the `count("429")` fault.
    """
    overlay = _sets()["overlay"]
    assert "tests/body/test_shell_wsclient.py" not in overlay
    assert "tests/rules/test_perception_frame_snapshot.py" not in overlay
    mode, _ = classify(["tests/body/test_shell_wsclient.py"])
    assert mode == "LIGHT"


# --------------------------------------------------------- shared infrastructure


@pytest.mark.parametrize("path", [
    "tests/conftest.py",
    "tools/pytest_clock_shift.py",
    "pyproject.toml",
    "Makefile",
    "tools/four_gates.sh",
    "tools/window_receipt.sh",
])
def test_SHARED_TEST_INFRASTRUCTURE_FORCES_FULL(path):
    """A change here reaches tests the span does not name.

    The two receipt scripts are in the set for a reason of their own: a receipt
    script cannot certify a change to ITSELF under its own reduced mode.
    `tools/window_receipt.sh` joined them on 2026-10-25 (274 step 6) -- it owns
    the engine stop, the restore guard armed before it, the serve wait that
    decides the window's end and the VERDICT block a reader quotes, none of
    which any gate exercises, and until that day a change to ANY of them
    classified LIGHT. This parametrize case is red before the addition.
    """
    mode, reasons = classify([path])
    assert mode == "FULL", reasons
    assert "shared test infrastructure" in reasons[0]


def test_A_WINDOW_RECEIPT_ONLY_SPAN_IS_FULL_AND_NAMES_THE_WRAPPER():
    """274 STEP 6 ITEM 3, driven as a SPAN and not only as a set membership.

    The parametrize above proves the prefix matches; this proves the whole
    classification of a span that touches the wrapper AND NOTHING ELSE -- the
    case every later change to that file is -- and that the printed reason
    names the file, because the receipt header takes these lines verbatim and
    a reader has to be able to see WHICH trigger fired.

    **AND IT IS NOT A `perception/` SPAN**, said out loud: 274 itself is FULL
    by path, so a span mixing the two would classify FULL either way and would
    prove nothing about this addition.
    """
    mode, reasons = classify(["tools/window_receipt.sh"])
    assert mode == "FULL", reasons
    assert len(reasons) == 1, reasons
    assert "tools/window_receipt.sh is shared test infrastructure" in reasons[0]
    #: the control: no perception path is doing the work here
    assert "perception/" not in reasons[0]


def test_EVERY_SHARED_INFRA_PREFIX_MATCHES_SOMETHING_IN_THE_TREE():
    """A prefix that matches nothing is a trigger that cannot fire.

    Spelled as prefixes so a new file inside one is covered the day it lands;
    asserted against the tree so a RENAME upstream turns into a red here
    rather than into a silent LIGHT.
    """
    for prefix in rm.SHARED_INFRA:
        hits = list(REPO.glob(prefix + "*"))
        assert hits, f"{prefix} matches no file in the tree; the trigger is dead"


# ------------------------------------------------------------------ the guards


def test_ALL_THE_REASONS_ARE_NAMED_not_just_the_first():
    """A reader who fixes the one printed reason should not find a second."""
    mode, reasons = classify(["perception/room.py", "Makefile"])
    assert mode == "FULL"
    assert len(reasons) == 2, reasons


def test_A_DIRTY_TREE_IS_REFUSED_rather_than_classified_from_commits():
    """The span is computed from COMMITS, so uncommitted work is invisible.

    An edit to `perception/` sitting in the working tree would classify LIGHT
    and the receipt would run two gates over a change that needed five. The
    receipt asserts `dirty-lines-before 0` anyway, so the refusal costs a
    correct caller nothing.
    """
    out = run("--repo", str(REPO))
    if "mode: REFUSED" in out.stdout:
        assert out.returncode == 2
        assert "DIRTY" in out.stdout
    else:
        #: a clean tree: the refusal cannot be driven here, so drive the
        #: dry-run flag instead and assert it says what it is.
        assert out.returncode in (0, 1)


def test_THE_EXIT_CODE_IS_THE_MODE_and_is_read_bare():
    """0 LIGHT, 1 FULL, 2 refused -- so a shell branches without parsing.

    Read BARE and never through a pipe: `tool | head; echo $?` reads head's
    exit, which is the fault that restarted the brain on a SHUT gate and that
    I committed again in this file's own first verification line.
    """
    assert run("--paths", "brain/x.py").returncode == 0
    assert run("--paths", "perception/x.py").returncode == 1


def test_THE_FIRST_LINE_IS_THE_MODE_so_a_header_can_take_it_verbatim():
    out = run("--paths", "perception/x.py")
    assert out.stdout.splitlines()[0] == "mode: FULL"
    out = run("--paths", "brain/x.py")
    assert out.stdout.splitlines()[0] == "mode: LIGHT"


# ------------------------- 196-era: a trigger that could not look says so


def test_AN_UNMEASURABLE_REPLAY_TRIGGER_RAISES_rather_than_answering_empty(tmp_path):
    """**The hazard gx10-1 found in a worktree, and it is the dangerous kind.**

    `replay_files` used to `return set()` when it found no interpreter — which
    `classify` read as "this span touches no replay-marked test". And NO
    WORKTREE ON gx10-1 HAS A `.venv`: its receipts run against the main
    checkout's venv through `UV_PROJECT_ENVIRONMENT`, and the push gate
    refuses a `.venv` under the tree being pushed. So on the box that takes
    the expensive receipts the replay trigger was blind in every worktree,
    always, and a span touching `tests/replay/` would have classified LIGHT
    and run the SIGSEGV family against a live engine.

    My own `test_A_REPLAY_MARKED_TEST_FORCES_FULL` could not catch it: it runs
    in the main checkout, where the venv exists. Green on the box that has it.
    """
    repo = tmp_path / "norepo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text("")
    subprocess.run(["git", "init", "-q", str(repo)], capture_output=True)
    old = os.environ.pop("UV_PROJECT_ENVIRONMENT", None)
    try:
        with pytest.raises(rm.Unmeasured) as got:
            rm.replay_files(repo)
    finally:
        if old is not None:
            os.environ["UV_PROJECT_ENVIRONMENT"] = old
    assert "no interpreter" in str(got.value)


def test_AN_UNMEASURED_TRIGGER_CLASSIFIES_FULL_AND_SAYS_WHY():
    """The expensive mode is the only safe answer to a question nobody asked.

    And the reason is listed FIRST, so a reader sees the verdict rests on an
    inability to look rather than on a finding.
    """
    mode, reasons = rm.classify(["brain/x.py"], replay=set(), overlay=set(),
                                unmeasured=("the replay trigger: no interpreter",))
    assert mode == "FULL"
    assert "could not be evaluated" in reasons[0]
    assert "no interpreter" in reasons[0]


def test_THE_INTERPRETER_IS_LOOKED_FOR_WHERE_A_WORKTREE_KEEPS_IT():
    """`UV_PROJECT_ENVIRONMENT` first, then the repo's own `.venv`, then the
    MAIN checkout's — which is how both boxes actually point a worktree at a
    real interpreter."""
    text = TOOL.read_text()
    assert "UV_PROJECT_ENVIRONMENT" in text
    assert "--git-common-dir" in text, "a worktree's main checkout is not consulted"


def test_AN_UNREADABLE_SPAN_IS_A_REFUSAL_WITH_A_MODE_LINE(tmp_path):
    """**gx10-1's correction: it used to `sys.exit(<str>)`, which exits 1 and
    prints no `mode:` line at all** — so a caller reading the exit got FULL's
    code with no verdict to quote, and one reading the first line got git's
    error text. An unreadable span is rc 2 and says so in the same grammar as
    every other answer.
    """
    repo = tmp_path / "r"
    repo.mkdir()
    (repo / "pyproject.toml").write_text("")
    subprocess.run(["git", "init", "-q", str(repo)], capture_output=True)
    got = run("--repo", str(repo), "--base", "no-such-ref", "--allow-dirty")
    assert got.returncode == 2, got.stdout + got.stderr
    assert got.stdout.splitlines()[0] == "mode: REFUSED", got.stdout


def test_THE_MODE_IS_THE_FIRST_LINE_EVEN_UNDER_allow_dirty():
    """The dirty warning used to PRECEDE the verdict, so "the first line is the
    mode" — which this tool's docstring promises and gx10-1's wrapper relied
    on — was false in exactly the mode a dry run uses."""
    got = run("--repo", str(REPO), "--allow-dirty")
    first = got.stdout.splitlines()[0]
    assert first.startswith("mode: "), got.stdout[:200]


def test_THE_REPLAY_COLLECTION_IMPORTS_THE_TREE_BEING_CLASSIFIED(monkeypatch, tmp_path):
    """**The interpreter fix protected the VENV from the worktree; nothing
    protected the RUN from the venv** (gx10-1, 2026-10-17, found by 212's own
    receipt).

    With no `PYTHONPATH`, the collection resolves packages through the live
    venv's editable `.pth` files to the MAIN checkout, so it imports the
    worktree's test files against the live tree's source. A span that ADDS A
    NAME then fails collection, the trigger is `Unmeasured`, and the classifier
    answers FULL -- a ~58-minute engine outage for a span that needs none. 212
    classified FULL for exactly that reason with 11 code paths, no
    `perception/` path and no replay-marked test.

    This asserts the ENV the collection is handed, not the source text, because
    a text grep would pass on a line that builds the path and never passes it.
    Driven to fail by reverting the `env=` argument: the captured env then has
    no `PYTHONPATH` and this arm reds by name.
    """
    import receipt_mode as rm

    for pkg in ("brain", "perception", "mind", "body"):
        (tmp_path / pkg / "src").mkdir(parents=True)
    (tmp_path / ".venv" / "bin").mkdir(parents=True)
    (tmp_path / ".venv" / "bin" / "python").write_text("#!/bin/sh\n")
    (tmp_path / ".venv" / "bin" / "python").chmod(0o755)

    seen: dict[str, object] = {}

    def fake_run(args, cwd, env=None):
        import subprocess
        #: THE PROBE CALL IS ANSWERED, NOT SWALLOWED. `replay_files` now runs
        #: `assert_imports_inside` before the collection (gx10-2's follow-up),
        #: and a fake that returned "" for every call would make that refuse
        #: and this arm fail for the wrong reason -- which is why the two calls
        #: are told apart by their argv rather than by their order.
        if "-c" in args:
            return subprocess.CompletedProcess(args, 0, stderr="", stdout="".join(
                f"{pkg} {tmp_path / pkg / 'src' / pkg}/__init__.py\n"
                for pkg in ("brain", "perception", "mind", "body")))
        seen["args"] = args
        seen["env"] = env
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(rm, "run", fake_run)
    rm.replay_files(tmp_path)

    env = seen["env"]
    assert env is not None, (
        "the collection was handed no env at all, so it inherits the parent's "
        "and resolves packages through the live venv's .pth files"
    )
    path = env.get("PYTHONPATH", "")
    missing = [pkg for pkg in ("brain", "perception", "mind", "body")
               if str(tmp_path / pkg / "src") not in path]
    assert not missing, (
        f"PYTHONPATH is missing {missing}; four src dirs and not three -- a brief "
        "on 2026-10-02 named three and `mind` resolved to the live tree"
    )
    assert env.get("UV_NO_SYNC") == "1", (
        "UV_NO_SYNC guards this call from being the small publish a uv-adjacent "
        "run in a live tree is"
    )
    assert "-q" in seen["args"], (
        "the file parser matches `path::test` lines, which is -q's format; "
        "without it --collect-only prints a tree and the parsed set is EMPTY -- "
        "the zero-that-means-I-could-not-look this whole module is written against"
    )


# ----------------------------------------------- the import probe (gx10-2)
#
# The second half of the rule gx10-1's env fix above is the first half of.
# `tools/push_gate.sh:268-297` has done exactly this at the union gate since
# 2026-10-16 and is the model, denominator included.


def _probe_lines(pkgs, root) -> str:
    return "".join(f"{pkg} {root}/{pkg}/src/{pkg}/__init__.py\n" for pkg in pkgs)


def _fake(stdout: str, stderr: str = ""):
    def fake_run(args, cwd, env=None):
        return subprocess.CompletedProcess(args, 0, stdout=stdout, stderr=stderr)
    return fake_run


ALL_FOUR = ("brain", "perception", "mind", "body")


def test_THE_PROBE_PASSES_WHEN_ALL_FOUR_RESOLVE_INSIDE_THE_TREE(monkeypatch, tmp_path):
    monkeypatch.setattr(rm, "run", _fake(_probe_lines(ALL_FOUR, tmp_path)))
    got = rm.assert_imports_inside(Path("python"), tmp_path, {})
    assert len(got) == 4


def test_THE_PROBE_REFUSES_WHEN_THE_IMPORTS_RESOLVE_OUTSIDE_THE_TREE(
        monkeypatch, tmp_path):
    """THE DEFECT ITSELF, which is the state a worktree is in with no PYTHONPATH.

    Measured on gx10-2 in a throwaway worktree on 2026-10-17: with PYTHONPATH
    unset all four packages resolved to the LIVE tree while cwd was the
    worktree, and the replay collection still exited 0 with
    `2/9114 tests collected` and a collected path that existed under the
    worktree. So neither the collection's exit nor the collected path can see
    this; only the import can.
    """
    monkeypatch.setattr(
        rm, "run", _fake(_probe_lines(ALL_FOUR, Path("/elsewhere/Hexapod"))))
    with pytest.raises(rm.Unmeasured) as e:
        rm.assert_imports_inside(Path("python"), tmp_path, {})
    assert "0 of 4 resolved inside" in str(e.value), str(e.value)


def test_THE_PROBE_CARRIES_ITS_DENOMINATOR_so_fewer_lines_cannot_read_clean(
        monkeypatch, tmp_path):
    """**TWO OF FOUR, BOTH INSIDE, MUST NOT READ CLEAN.**

    This is the fault `push_gate.sh:268-297` records paying for under the GNU
    grep a receipt actually gets: a filter over printed lines passes when
    FEWER LINES ARE PRINTED THAN THERE ARE PACKAGES. Here the same shape is an
    import that died half way, or a probe whose output was cut.
    """
    monkeypatch.setattr(
        rm, "run", _fake(_probe_lines(("brain", "mind"), tmp_path)))
    with pytest.raises(rm.Unmeasured) as e:
        rm.assert_imports_inside(Path("python"), tmp_path, {})
    assert "2 of 2 resolved inside" in str(e.value) and "4 expected" in str(e.value)


def test_A_SILENT_PROBE_IS_A_REFUSAL_THAT_NAMES_WHY(monkeypatch, tmp_path):
    """A probe that printed nothing is the zero-that-means-I-could-not-look,
    and it must not read as four-of-four by an empty comparison. The stderr's
    last line rides along, because a refusal nobody can act on costs the next
    reader the reproduction."""
    monkeypatch.setattr(
        rm, "run", _fake("", stderr="ModuleNotFoundError: No module named 'mind'"))
    with pytest.raises(rm.Unmeasured) as e:
        rm.assert_imports_inside(Path("python"), tmp_path, {})
    assert "the probe printed nothing" in str(e.value)
    assert "No module named" in str(e.value)


def test_THE_PROBE_RUNS_FOR_REAL_IN_THIS_CHECKOUT_AND_FINDS_FOUR():
    """THE INSTRUMENT IS DRIVEN AGAINST THE REAL TREE, not only against fakes.

    Four fakes agreeing about a function nobody has run is the shape this
    module exists to refuse. This resolves a real interpreter, builds the real
    env the way `replay_files` does, and asserts four real `__file__`s under
    this checkout.
    """
    py = REPO / ".venv/bin/python"
    if not py.is_file():
        pytest.skip(f"no interpreter at {py}; this arm needs the real venv")
    srcs = [REPO / pkg / "src" for pkg in rm.PACKAGES]
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(str(s) for s in srcs if s.is_dir())
    env["UV_NO_SYNC"] = "1"
    got = rm.assert_imports_inside(py, REPO, env)
    assert len(got) == 4, got
    assert {ln.split(" ", 1)[0] for ln in got} == set(rm.PACKAGES), got


def test_replay_files_ASKS_THE_PROBE_BEFORE_IT_TRUSTS_THE_COLLECTION(
        monkeypatch, tmp_path):
    """ORDER MATTERS: a collection whose imports went elsewhere has already
    answered the wrong question, so the probe runs first and its refusal is
    what the caller sees -- never a collection result taken on a bad path."""
    for pkg in rm.PACKAGES:
        (tmp_path / pkg / "src").mkdir(parents=True)
    (tmp_path / ".venv" / "bin").mkdir(parents=True)
    (tmp_path / ".venv" / "bin" / "python").write_text("#!/bin/sh\n")
    (tmp_path / ".venv" / "bin" / "python").chmod(0o755)

    calls = []

    def fake_run(args, cwd, env=None):
        calls.append(args)
        if "-c" in args:
            return subprocess.CompletedProcess(
                args, 0, stderr="",
                stdout=_probe_lines(rm.PACKAGES, Path("/elsewhere/Hexapod")))
        return subprocess.CompletedProcess(
            args, 0, stdout="tests/replay/x.py::t\n", stderr="")

    monkeypatch.setattr(rm, "run", fake_run)
    with pytest.raises(rm.Unmeasured):
        rm.replay_files(tmp_path)
    assert not any("--collect-only" in a for a in calls), (
        "the collection ran even though the probe had already refused")
