"""Brief 821: the land's test step and a FULL receipt's are built by ONE function.

818's four `tests/test_push_gate.py` arms asserted `TEST_SHARDS_LOAD_RERUN`
ABSENT. They were green in 818's FULL receipt (`four_gates.sh` never set it) and
red in every land (`push_gate.sh --land` sets it to 3), because the two gates ran
the suite under two environments and nothing said so. Now:

* `tools/gate_room.sh`'s `gate_test_env ROLE` builds the test step's `env` argv
  for both gates; `receipt` REMOVES the rerun ask, `land` adds it, and that is
  the only difference.
* a FULL receipt of a span that changes a land-path file runs
  `tests/test_push_gate.py` and the span's own gate test files once more under
  `gate_test_env land` (its `land-env` gate), so an 818-shaped test is red in
  the receipt, before the push; a span that changes none adds no gate.

Every receipt here is the sandboxed `four_gates.sh` of `tests/test_four_gates.py`
with `make` stubbed: no real suite runs. The one nested pytest is the planted
one-test file the `land-env` gate names. Nothing here reads or depends on the
outer run's own `TEST_SHARDS_LOAD_RERUN`: each subprocess's environment sets or
removes it explicitly.
"""
from __future__ import annotations

import pathlib
import re
import shlex
import subprocess
import sys

from tests.test_four_gates import (
    _NOT_A_PRECHECK_ARM,
    _NOT_AN_INFRA_ARM,
    _sandbox,
    _stub_make,
)

REPO = pathlib.Path(__file__).resolve().parents[1]
GATE_ROOM = REPO / "tools" / "gate_room.sh"
PUSH_GATE = REPO / "tools" / "push_gate.sh"
FOUR_GATES = REPO / "tools" / "four_gates.sh"
RERUN = "TEST_SHARDS_LOAD_RERUN"
#: a hang guard on a tiny sandboxed receipt, never an order
CEILING_S = 300

#: The pre-fix 818 shape: a gate test that asserts the land's rerun ask absent.
PRE_FIX_818 = ("import os\n\n"
               "def test_the_land_asks_for_no_rerun():\n"
               f"    assert {RERUN!r} not in os.environ\n")
#: b0f288d59's shape: the same test, not reading the variable at all.
FIXED_818 = "def test_the_land_asks_for_no_rerun():\n    pass\n"


def _env_of(role: str, *guards: str) -> list[str]:
    script = (f". {shlex.quote(str(GATE_ROOM))}; gate_test_env {role} "
              + " ".join(shlex.quote(g) for g in guards)
              + '; rc=$?; printf "%s\\n" "${GATE_TEST_ENV[@]}"; exit $rc')
    got = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                         timeout=CEILING_S)
    assert got.returncode == 0, got.stderr
    return got.stdout.splitlines()


def test_821_ONE_FUNCTION_BUILDS_BOTH_ENVIRONMENTS_AND_THEY_DIFFER_ONLY_IN_THE_ASK():
    guards = ("UV_PROJECT_ENVIRONMENT=/v", "UV_NO_SYNC=1", "PYTHONPATH=/p")
    land = _env_of("land", *guards)
    receipt = _env_of("receipt", *guards)
    assert land == ["-u", RERUN, *guards, f"{RERUN}=3"], land
    assert receipt == ["-u", RERUN, *guards], receipt
    assert [w for w in land if w not in receipt] == [f"{RERUN}=3"]


def test_821_BOTH_GATES_CALL_IT_AND_NEITHER_SPELLS_THE_ASK_ITSELF():
    push = PUSH_GATE.read_text()
    gates = FOUR_GATES.read_text()
    for name, text in (("push_gate.sh", push), ("four_gates.sh", gates)):
        code = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
        spelled = [ln for ln in code if re.search(rf"{RERUN}=", ln)]
        assert spelled == [], f"{name} spells the rerun ask itself: {spelled}"
    #: the land's test step is the builder's, and only it
    assert re.search(r'gate_test_env land "\$\{guards\[@\]\}"\n', push)
    assert re.search(r'out=\$\(env "\$\{GATE_TEST_ENV\[@\]\}" make test ', push)
    assert not re.search(r'env "\$\{guards\[@\]\}"[^\n]*make test[ )"]', push)
    #: the receipt's gate loop is the builder's
    assert "\n  gate_test_env receipt\n" in gates
    assert re.search(r'\n    env "\$\{GATE_TEST_ENV\[@\]\}" make "\$g" ', gates)


def _receipt_with_span(tmp_path: pathlib.Path, span: dict[str, str], *,
                       outer_rerun: str | None = None):
    """The sandboxed FULL receipt, with an `origin/main` at the sandbox's first
    commit and `span` (path -> text) committed on top of it. `make` is a stub
    that records each target with the rerun ask it saw and, for `land-env`
    only, runs pytest over the files it is named."""
    env = _stub_make(tmp_path, mode="FULL")
    seen = tmp_path / "make-saw"
    stub = tmp_path / "bin" / "make"
    stub.write_text(
        "#!/usr/bin/env bash\n"
        f'printf "%s %s\\n" "$1" "${{{RERUN}-<unset>}}" >> {shlex.quote(str(seen))}\n'
        'if [ "$1" = land-env ]; then\n'
        '  for a in "$@"; do case "$a" in LAND_ENV_TESTS=*) t=${a#LAND_ENV_TESTS=} ;; esac; done\n'
        f'  exec {shlex.quote(sys.executable)} -m pytest -q -p no:cacheprovider $t\n'
        "fi\n"
        "echo '1 passed in 0.01s'\nexit 0\n")
    stub.chmod(0o755)
    env.pop("PYTEST_ADDOPTS", None)
    env.pop(RERUN, None)
    if outer_rerun is not None:
        env[RERUN] = outer_rerun
    script, root = _sandbox(tmp_path)
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"],
                   cwd=root, check=True)
    for rel, text in span.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        subprocess.run(["git", "add", "--", rel], cwd=root, check=True)
    subprocess.run([*git, "commit", "-qm", "the span"], cwd=root, check=True)
    out = tmp_path / "out"
    got = subprocess.run(["bash", str(script), *_NOT_AN_INFRA_ARM, *_NOT_A_PRECHECK_ARM,
                          str(out)], capture_output=True, text=True, cwd=root,
                         env=env, timeout=CEILING_S)
    receipt = (out / "receipt.txt").read_text() if (out / "receipt.txt").exists() else ""
    saw = seen.read_text().splitlines() if seen.exists() else []
    return got, receipt, saw, out


def _land_path_span(test_text: str) -> dict[str, str]:
    return {"tools/push_gate.sh": "#!/usr/bin/env bash\n# a land-path change\n",
            "tests/test_push_gate.py": test_text}


def test_821_A_PRE_FIX_818_TEST_IS_RED_IN_THE_RECEIPTS_LAND_ENV_GATE(tmp_path):
    """The 818 shape is RED in the receipt now, not first in a land.
    PRE-FIX RED (main 9d61671ef): no `land-env` gate ran; the receipt was green."""
    got, receipt, saw, out = _receipt_with_span(tmp_path, _land_path_span(PRE_FIX_818))
    assert "land-env: the span changes tools/push_gate.sh" in receipt, receipt
    assert re.search(r"^GATE land-env exit [1-9]", receipt, re.M), receipt
    assert "test_the_land_asks_for_no_rerun" in (out / "land-env.log").read_text()
    assert re.search(r"sum-of-exits [1-9]\d* over 5 gates:.* land-env [1-9]", receipt), receipt
    assert got.returncode != 0, receipt
    #: and the gate saw the land's ask, while every other gate saw none
    assert "land-env 3" in saw, saw
    assert [ln for ln in saw if ln.split()[0] in ("lint", "test", "test-clock-span")
            and not ln.endswith("<unset>")] == [], saw


def test_821_THE_FIXED_818_TEST_IS_GREEN_IN_THE_SAME_GATE(tmp_path):
    got, receipt, _saw, _out = _receipt_with_span(tmp_path, _land_path_span(FIXED_818))
    assert re.search(r"^GATE land-env exit 0 ", receipt, re.M), receipt
    assert "sum-of-exits 0 over 5 gates:" in receipt, receipt
    assert got.returncode == 0, receipt


def test_821_A_SPAN_THAT_TOUCHES_NO_LAND_PATH_FILE_ADDS_NO_GATE_AND_SAYS_SO(tmp_path):
    """PRE-FIX RED (main 9d61671ef): no `land-env none` line (main says nothing)."""
    got, receipt, saw, _out = _receipt_with_span(
        tmp_path, {"docs/note.md": "not the land path\n",
                   "tests/test_push_gate.py": PRE_FIX_818})
    assert "land-env none -- the span changes no land-path file" in receipt, receipt
    assert "GATE land-env" not in receipt, receipt
    assert not [ln for ln in saw if ln.startswith("land-env")], saw
    assert "sum-of-exits 0 over 4 gates:" in receipt, receipt
    assert got.returncode == 0, receipt


def test_821_THE_RECEIPT_NEVER_INHERITS_THE_ASK_FROM_ITS_SHELL(tmp_path):
    """A receipt started from a shell that carries the land's ask (a land's own
    suite, since 818) runs its gates without it. PRE-FIX RED (main 9d61671ef):
    every gate inherited `3`."""
    _got, receipt, saw, _out = _receipt_with_span(
        tmp_path, {"docs/note.md": "x\n"}, outer_rerun="3")
    gates = [ln for ln in saw if ln.split()[0] in ("lint", "test", "test-clock-span")]
    assert len(gates) == 3, saw
    assert all(ln.endswith(" <unset>") for ln in gates), saw
    assert f"test-env receipt: env -u {RERUN}" in receipt, receipt
