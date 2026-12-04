#!/usr/bin/env python3
"""Which receipt a span needs: LIGHT or FULL, decided by the DIFF and never by hand.

Task 193, RYAN-DECISIONS 76 ("sure let's adopt 76"). Every landing has run five
gates -- about 58 minutes at 8,800 tests -- and on gx10-1 a receipt stops Tier A
for the replay arm's GPU collision. Most spans do not need either.

    FULL   `make lint`, `make test`, the span's clock arms (`make
           test-clock-span`) and the window's replay arms (`make test-replay`,
           with the engine stopped)
    LIGHT  `make lint`, one `make test`, and `make test-clock` over the
           span's OWN test files (`test-clock-span`, 348); no engine stop,
           no outage declared

**776: `test-orders` AND THE WHOLE-TREE `test-clock` ARE IN NEITHER.** They run
nightly on gx10-2 against origin/main (`tools/nightly_receipt.sh --gates
"test-orders test-clock"`, its timer made by `tools/nightly_orders_clock_unit.sh`),
whose `NIGHTLY-VERDICT` line `tools/nightly_verdict.py` parses. A FULL's extra
weight over LIGHT is now the replay arms and the engine stop, nothing else.

**WHAT A LIGHT LANDING CERTIFIES, AND WHAT IT STILL DOES NOT** (348). Until
348 a LIGHT land ran no clock shift at all, so 345 landed two arms that read
a ref's expiry off the test's SHIFTED clock and handed it to an unshifted
subprocess, and 340's FULL receipt -- someone else's span -- went red on
them 98 minutes later. `tools/push_gate.sh --land` now runs the shift (+30,
+180, +400 days) over the files `tools/span_tests.py` says the span reaches,
WITHOUT the whole-tree arms, and refuses before the push on a red. So LIGHT
certifies: the span's own test files pass shifted. It does NOT certify:

  * the whole-tree arms, or any file the span does not reach, under the
    shift -- that is the nightly's whole-tree `test-clock` (776);
  * that the span has no clock seam. A shifted run catches a seam only when
    an arm's own arithmetic puts an instant NEAR the boundary. An arm whose
    instant stays on one side of now under any shift (an expiry an hour
    ahead stays ahead whether the clock is shifted or not) passes shifted
    and unshifted alike while sitting on the seam -- `873e216e5` found two
    such arms in 345's file beside the two the shift did catch. A green
    `test-clock-span` is "no arm here crosses a boundary under the shift",
    which is weaker than "no seam here".

**THE MODE IS A FUNCTION OF THE SPAN'S PATHS, COMPUTED, PRINTED WITH ITS
REASONS, AND NOT AN ARGUMENT.** A mode a caller passes is a mode a caller gets
wrong at 2 a.m., and the whole evening of 2026-10-15 is the argument: the one
red receipt of the night was a span that would have been LIGHT, and finding its
1-in-1000 timestamp collision cost a 58-minute engine outage and a killed
briefing summary.

WHAT FORCES FULL, and why each one:

  1. **A path under `perception/`.** The engine stop exists for the replay
     arm, and the replays are perception's.

  2. **A replay-marked test, FOUND BY COLLECTION.** `-m replay` asked of
     pytest, never a filename pattern: the marker is the contract and a file
     can carry it without saying so in its name. This is the SIGSEGV family
     (`Failed to retain CUDA primary context`), which is why it wants the
     engine down.

  3. **Shared test infrastructure**, where a change reaches tests the span
     does not name: `tests/conftest.py`, `tools/pytest_clock_shift*`,
     `pyproject.toml` (its pytest section sets `addopts` and `testpaths`),
     the `Makefile` (it IS the gate targets), and BOTH receipt scripts --
     `tools/four_gates.sh` and `tools/window_receipt.sh` -- on the one ground
     that a receipt script cannot certify a change to ITSELF under its own
     reduced mode. The wrapper joined the list on 2026-10-25 (274 step 6,
     the 05:14Z amendment) for exactly the reason `four_gates.sh` was in it:
     it owns the engine stop, the restore guard and the serve wait, and a
     LIGHT green over a change to any of those is a receipt certifying its
     own instrument with two gates. 274 is FULL by path, so the addition
     costs that landing nothing and makes every later change to the wrapper
     FULL.

  4. **A file `make test` CANNOT COLLECT** (gx10-2's addition to the brief's
     three, recorded in results 193). `tests/rules/test_perception_sev.py` is
     a column-0 `pytest.importorskip("cv2")`: its 34 tests are invisible to
     `make test` and run ONLY in `make test-overlay`, which LIGHT does not
     run. That file is not under `perception/`, is not replay-marked and is
     not shared infrastructure, so the brief's three triggers all pass it --
     and a LIGHT green over a change to it would cover none of its 34 tests
     while looking exactly like a green that did. The set is not retyped
     here: `tools/module_level_skips.py` already declares every such file and
     the target that supplies it, and this asks that tool.

Anything else is LIGHT. A docs-only span is LIGHT too, but the push gate's
docs-only route is a separate decision and is unchanged by this.

USAGE
    tools/receipt_mode.py [--base REF] [--head REF] [--repo DIR] [--verbose]
    tools/receipt_mode.py --paths path [path ...]      classify a literal list

It prints `mode: FULL` or `mode: LIGHT` as its FIRST line and one `reason:`
line per trigger, so a receipt header can take its first lines verbatim. Exit
0 on LIGHT, 1 on FULL (a status a shell can branch on without parsing), 2 on
usage. The exit codes are NOT a verdict about the tree: they are the mode.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


class Unmeasured(Exception):
    """A trigger that could not be evaluated. NEVER an empty answer.

    The whole point of this type is that it cannot be mistaken for a negative
    result at a call site: `except Unmeasured` is a decision, `== set()` is an
    accident.
    """


PERCEPTION = "perception/"

#: Spelled as prefixes and matched as such, so a new file inside one is covered
#: the day it lands rather than the day somebody remembers to add it.
SHARED_INFRA = (
    "tests/conftest.py",
    "tools/pytest_clock_shift",
    #: 776: THE SHARD DRIVER, ITS PLUGIN AND THE CLOCK ARMS' DRIVER run every
    #: gate's pytest, so a change to one is a change to every gate.
    "tools/test_shards.py",
    "tools/pytest_shard.py",
    "tools/clock_arms.py",
    "pyproject.toml",
    "Makefile",
    "tools/four_gates.sh",
    #: **AND THE WRAPPER, ON THE SAME GROUND AS THE GATES** (274 step 6). It
    #: owns the engine stop, the restore guard armed before it, the serve wait
    #: that decides the window's end and the VERDICT block a reader quotes --
    #: none of which any gate exercises. A LIGHT span over a change to it is a
    #: receipt certifying its own instrument with `make lint` and one `make
    #: test`, which is the thing rule 3 exists to refuse.
    "tools/window_receipt.sh",
    #: AND THE NETWORK LABELLER (647): it decides whether a red gate is read
    #: as the change's fault or as the box's uplink, so it gates on FULL too.
    "tools/network_failure.py",
    #: AND THE GATES' ROOM, TEMP TREE AND END LINE (661): sourced by four_gates.sh,
    #: so a change to it is a change to the gates.
    "tools/gate_room.sh",
)


#: The four editable packages, which is what `.venv/lib/.../*.pth` installs and
#: what both the union gate and this module must resolve inside the tree being
#: judged. FOUR AND NOT THREE: a brief on 2026-10-02 named three and `mind`
#: resolved to the live tree.
PACKAGES = ("brain", "perception", "mind", "body")


def assert_imports_inside(py: Path, repo: Path, env: dict[str, str]) -> list[str]:
    """Refuse unless all four packages import from `repo`. Returns the lines.

    MODELLED ON `tools/push_gate.sh:268-297`, which has done exactly this at
    the union gate since 2026-10-16, down to the denominator: a check that
    says how many packages it LOOKED AT as well as how many were inside, because
    a filter over printed lines passes when fewer lines are printed than there
    are packages (two of four, both inside, reads clean). Read before writing
    rather than after, on gx10-1's pointer.

    It fails CLOSED: `Unmeasured` is what `classify` turns into FULL with the
    reason named, so an unanswerable question costs a slow receipt and never a
    wrong cheap one. That is the same bargain as the interpreter refusal above.

    It also catches the edit nothing else here can see. `python -I` implies
    `-E` and drops `PYTHONPATH` -- this repo has paid for that once already,
    and `-I` is a form a reader has reason to add -- so the env arm would stay
    green while the collection went back to the live tree. Here the probe
    reports the live tree and the trigger goes `Unmeasured` instead of quietly
    answering from the wrong source.
    """
    root = str(Path(repo).resolve())
    probe = run([str(py), "-c",
                 "import brain, perception, mind, body\n"
                 "for m in (brain, perception, mind, body):\n"
                 "    print(m.__name__, m.__file__)\n"], repo, env=env)
    lines = [ln.strip() for ln in probe.stdout.splitlines() if ln.strip()]
    examined = [ln for ln in lines if " /" in ln]
    inside = [ln for ln in examined if ln.split(" ", 1)[1].startswith(root + "/")]
    if len(examined) != len(PACKAGES) or len(inside) != len(PACKAGES):
        raise Unmeasured(
            f"the replay collection would not have imported the tree being "
            f"classified: {len(inside)} of {len(examined)} resolved inside "
            f"{root}, {len(PACKAGES)} expected"
            + (" [" + "; ".join(examined) + "]" if examined else
               " (the probe printed nothing: "
               + (probe.stderr or "no output").strip().splitlines()[-1][:120] + ")"))
    return examined


def run(args: list[str], cwd: Path,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                          env=env)


def span_paths(repo: Path, base: str, head: str) -> list[str]:
    """The span's paths, as the push gate computes them.

    `merge-base` and not `HEAD`, because an incoming check's base is the merge
    base: the same session read its own unpushed work as "CODE ARRIVED" three
    times before that was written down.
    """
    #: **A FAILURE HERE USED TO `sys.exit(<str>)`, WHICH EXITS 1 AND PRINTS NO
    #: `mode:` LINE AT ALL** -- so a caller reading the exit saw FULL's code
    #: with no verdict to quote, and a caller reading the first line saw git's
    #: error (gx10-1, 2026-10-16, reading the tool rather than my notes). An
    #: unreadable span is a REFUSAL: rc 2, and it says so in the same grammar
    #: as every other answer.
    mb = run(["git", "merge-base", head, base], repo)
    if mb.returncode != 0:
        raise Unmeasured(f"cannot find a merge base for {head} and {base}: "
                         f"{mb.stderr.strip()[:160]}")
    out = run(["git", "diff", "--name-only", f"{mb.stdout.strip()}..{head}"], repo)
    if out.returncode != 0:
        raise Unmeasured(f"git diff failed: {out.stderr.strip()[:160]}")
    return [p for p in out.stdout.splitlines() if p.strip()]


def replay_files(repo: Path) -> set[str]:
    """Files holding a `-m replay` test, ASKED OF PYTEST.

    By collection and never by filename: the marker is the contract. `-o
    addopts=` clears the ini flags and they are re-passed by hand, because
    `pyproject.toml` carries `-q` and a second one makes `-qq`, which
    suppresses the very output this parses -- the doubling that read ZERO
    collected on both sides of a reconciliation and reported a tidy +0.
    """
    #: **AN EMPTY SET IS NOT "NO REPLAY TEST", AND RETURNING ONE HERE WAS A
    #: HAZARD, NOT A TIDY DEFAULT** (gx10-1, 2026-10-16). The first version
    #: returned `set()` when it could not find an interpreter, which the
    #: classifier read as "this span touches no replay-marked test" -- and NO
    #: WORKTREE ON gx10-1 HAS A `.venv`: its receipts run against the main
    #: checkout's venv by `UV_PROJECT_ENVIRONMENT`, and the push gate refuses
    #: a `.venv` under the tree being pushed. So the replay trigger was BLIND
    #: in every worktree on the box that takes the expensive receipts, always,
    #: and a span touching `tests/replay/` there would have classified LIGHT
    #: and run the SIGSEGV family against a live engine.
    #:
    #: It is the fault this whole file is written against -- a zero that means
    #: "I could not look" wearing the face of one that means "there is nothing
    #: there" -- and my own test asserting the sets non-empty could not catch
    #: it, because that test runs in the main checkout where the venv exists.
    #: Green on the box that has it, blind on the box that does not.
    #:
    #: So it RAISES, and `classify` turns an unmeasured trigger into FULL with
    #: the reason named. `UV_PROJECT_ENVIRONMENT` is honoured first, because
    #: that is how both boxes actually point a worktree at a real interpreter.
    candidates = []
    env_venv = os.environ.get("UV_PROJECT_ENVIRONMENT")
    if env_venv:
        candidates.append(Path(env_venv) / "bin/python")
    candidates.append(repo / ".venv/bin/python")
    #: the MAIN checkout's venv, which is where a worktree's interpreter lives
    common = run(["git", "rev-parse", "--git-common-dir"], repo).stdout.strip()
    if common:
        root = (repo / common).resolve().parent if not Path(common).is_absolute() \
            else Path(common).parent
        candidates.append(root / ".venv/bin/python")
    py = next((c for c in candidates if c.is_file()), None)
    if py is None:
        raise Unmeasured(
            "no interpreter to collect with (tried " +
            ", ".join(str(c) for c in candidates) + ")")
    #: **AND THE RUN MUST IMPORT THE TREE BEING CLASSIFIED** (gx10-1,
    #: 2026-10-17, found by 212's own receipt). The interpreter fix above
    #: protects the VENV from the worktree and NOTHING HERE PROTECTED THE RUN
    #: FROM THE VENV: with no `PYTHONPATH`, the packages resolve through the
    #: live venv's editable `.pth` files to the MAIN checkout, so collection
    #: imports the worktree's test files against the live tree's source. Any
    #: span that ADDS A NAME then fails collection, the trigger is Unmeasured,
    #: and the classifier answers FULL -- a ~58-minute engine outage for a span
    #: that needs none. 212 (11 code paths, no `perception/` path, no
    #: replay-marked test) classified FULL for exactly this reason, and the
    #: replay collection exits 0 with its 2 tests the moment the path is set.
    #:
    #: It is the SAME SENTENCE as the comment above, one layer in: green in a
    #: span that adds no name, blind in a span that does. `UV_NO_SYNC` is set
    #: with it so this call can never be the small publish a bare `uv`-adjacent
    #: run in a tree would be.
    srcs = [repo / pkg / "src" for pkg in PACKAGES]
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(s) for s in srcs if s.is_dir()] + [env["PYTHONPATH"]]
        if env.get("PYTHONPATH") else [str(s) for s in srcs if s.is_dir()])
    env["UV_NO_SYNC"] = "1"
    #: **AND THE PATH IS ASSERTED, BECAUSE PYTHONPATH ALONE CAN STILL LOSE**
    #: (gx10-2, 2026-10-17, the follow-up gx10-1's fix above named). The rule
    #: this module keeps breaking has TWO halves -- a run sets the path AND
    #: asserts `<package>.__file__` resolves inside the tree before its first
    #: verdict is believed -- and the env above is only the first.
    #:
    #: THE WEAKER ARM WAS PROPOSED FIRST AND MEASURED NOT TO DISCRIMINATE.
    #: "The parsed set is non-empty and a collected path lies under `repo`"
    #: passes under the defect, because pytest walks the filesystem from
    #: `cwd=repo` and the collected id is worktree-relative WHATEVER the
    #: imports did. Measured in a throwaway worktree with PYTHONPATH unset:
    #: all four packages resolved to the live tree, collection still exited 0
    #: with `2/9114 tests collected`, and `tests/replay/test_perception_gate.py`
    #: existed under the worktree -- every clause of that arm green with every
    #: import coming from somewhere else. The collected path is a fact about
    #: the filesystem walk; only an import can report where an import went.
    assert_imports_inside(py, repo, env)
    out = run([str(py), "-m", "pytest", "-o", "addopts=",
               "--import-mode=importlib", "-p", "no:cacheprovider",
               "-p", "no:randomly", "-q", "--collect-only", "-m", "replay"], repo, env=env)
    if out.returncode not in (0, 5):  # 5 == no tests collected, a real answer
        raise Unmeasured(
            f"the replay collection exited {out.returncode}: " +
            (out.stderr or out.stdout).strip().splitlines()[-1][:160]
            if (out.stderr or out.stdout).strip() else "no output")
    files = set()
    for raw in out.stdout.splitlines():
        line = raw.strip()
        if "::" in line and not line.endswith(")"):
            files.add(line.split("::", 1)[0])
    return {f for f in files if f.endswith(".py")}


def overlay_files(repo: Path) -> set[str]:
    """Declared module-level-skip files whose tests `make test` cannot collect.

    Asked of `tools/module_level_skips.py` rather than retyped: it already
    declares each file, the module it needs and THE TARGET THAT SUPPLIES IT.
    Only the ones a target other than `make test` supplies matter here -- the
    other two import fine in both boxes' live venvs and their guards are for a
    bare checkout.
    """
    sys.path.insert(0, str(repo / "tools"))
    try:
        import module_level_skips as mls  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return set()
    #: THE SHAPE IS READ FROM THE MODULE, NOT ASSUMED: `DECLARED` maps a
    #: TESTS-RELATIVE path (`rules/test_perception_sev.py`) to a
    #: `(module, target)` tuple. The first version of this function assumed a
    #: dict-of-dicts and would have returned an empty set in silence -- a
    #: trigger that can never fire, which is the fault this whole file exists
    #: to prevent one level up.
    out = set()
    for name, entry in getattr(mls, "DECLARED", {}).items():
        target = entry[1] if isinstance(entry, (tuple, list)) and len(entry) > 1 else str(entry)
        if "test-overlay" in str(target):
            out.add(name if name.startswith("tests/") else f"tests/{name}")
    return out


def classify(paths: list[str], *, replay: set[str], overlay: set[str],
             unmeasured: tuple[str, ...] = ()) -> tuple[str, list[str]]:
    """(mode, reasons). Every trigger that fires is named, not just the first.

    All of them, because a reader who fixes the one reason printed and re-runs
    should not discover a second: the receipt header carries the whole set.
    """
    reasons: list[str] = []
    #: **AN UNMEASURED TRIGGER IS FULL, FIRST AND BY NAME.** It is listed
    #: before the measured ones so a reader sees that the verdict rests on an
    #: inability to look, not on a finding.
    for why in unmeasured:
        reasons.append(f"FULL: a trigger could not be evaluated -- {why}. The "
                       f"expensive mode is the only safe answer to a question "
                       f"nobody could ask.")
    for p in paths:
        if p.startswith(PERCEPTION):
            reasons.append(f"FULL: {p} is under {PERCEPTION} (the replay arm's subject)")
    for p in paths:
        if p in replay:
            reasons.append(f"FULL: {p} holds a `-m replay` test (found by collection)")
    for p in paths:
        for infra in SHARED_INFRA:
            if p == infra or p.startswith(infra):
                reasons.append(
                    f"FULL: {p} is shared test infrastructure ({infra}), which "
                    f"reaches tests this span does not name")
                break
    for p in paths:
        if p in overlay:
            reasons.append(
                f"FULL: {p} is collected only by `make test-overlay` (a column-0 "
                f"importorskip), which LIGHT does not run -- a LIGHT green here "
                f"would cover none of its tests and look like one that did")
    if reasons:
        return "FULL", reasons
    return "LIGHT", [
        "LIGHT: no perception path, no replay-marked test, no shared test "
        "infrastructure, and nothing collected only by test-overlay"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--base", default="origin/main")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--paths", nargs="*", default=None,
                    help="classify this literal list instead of a git span")
    ap.add_argument("--allow-dirty", action="store_true",
                    help="classify anyway with a dirty tree (a dry run; the "
                         "uncommitted work is NOT in the span)")
    ap.add_argument("--verbose", action="store_true",
                    help="also print the span's paths")
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve() if args.repo else Path(__file__).resolve().parents[1]
    if not (repo / "pyproject.toml").is_file():
        print(f"not a repo root: {repo}", file=sys.stderr)
        return 2

    dirty_note = None
    if args.paths is None:
        #: **A DIRTY TREE UNDER-REPORTS THE SPAN, AND SILENTLY.** The span is
        #: computed from COMMITS, so uncommitted work is invisible to it: an
        #: edit to `perception/` sitting in the working tree classifies LIGHT
        #: and the receipt that follows runs two gates over a change that
        #: needed five. A receipt asserts `dirty-lines-before 0` anyway, so
        #: refusing here costs a correct caller nothing and catches the one
        #: who asks before committing. `--allow-dirty` is for a dry run and
        #: says so in the output rather than passing quietly.
        dirty = run(["git", "status", "--porcelain"], repo).stdout.strip()
        if dirty and not args.allow_dirty:
            n = len(dirty.splitlines())
            print("mode: REFUSED")
            print(f"reason: the tree is DIRTY ({n} line(s)), so the span computed "
                  f"from commits does not include the uncommitted work and the "
                  f"mode below it would be a guess. Commit first, or pass "
                  f"--allow-dirty for a dry run.")
            return 2
        if dirty:
            #: PRINTED AFTER THE VERDICT, NOT BEFORE IT. It used to precede the
            #: `mode:` line, so "the first line is the mode" -- which this
            #: file's own docstring promised and a wrapper relied on -- was
            #: false under `--allow-dirty` (gx10-1's second correction).
            dirty_note = (f"warning: DIRTY TREE ({len(dirty.splitlines())} lines) "
                          f"not in this span -- dry run only")

    unmeasured: list[str] = []
    try:
        paths = (args.paths if args.paths is not None
                 else span_paths(repo, args.base, args.head))
    except Unmeasured as exc:
        print("mode: REFUSED")
        print(f"reason: {exc}")
        return 2
    try:
        replay = replay_files(repo)
    except Unmeasured as exc:
        replay = set()
        unmeasured.append(f"the replay trigger: {exc}")
    mode, reasons = classify(paths, replay=replay, overlay=overlay_files(repo),
                             unmeasured=tuple(unmeasured))
    print(f"mode: {mode}")
    for r in reasons:
        print(f"reason: {r}")
    if dirty_note:
        print(dirty_note)
    print(f"span: {len(paths)} path(s) "
          f"({args.base}..{args.head})" if args.paths is None else
          f"span: {len(paths)} path(s) (given on the command line)")
    if args.verbose:
        for p in paths:
            print(f"  path: {p}")
    return 1 if mode == "FULL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
