"""222's arms, driven RED against the pre-222 tree. The NINTH hand copy.

(`tools/reverse_apply.py` is task 199; eight copies exist and this is the
ninth, which is the argument for 199 and not an excuse to skip the arm.)

**THE DEFECT ITSELF NEEDS NO REVERSE-APPLY HERE, AND THAT IS WORTH SAYING.**
For every other task the pre-fix code is ours and has to be restored to be
seen. 222's defect is in a THIRD-PARTY package that is installed and stays
installed, so `test_roon_keepalive.py` drives the unwrapped
`RoonApiWebSocket.on_message` on every ordinary run and reproduces the live
failure in-suite, permanently, rather than only when somebody invokes a
harness. That is strictly stronger than a reverse-apply of the defect.

What this harness adds is the other half: that our ARMS are load-bearing --
they go red when the wrapper is taken away. Without it, a test file that
passed for some reason other than the fix would look identical.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE = "origin/main"
_args: list[str] = []
_rest = list(sys.argv[1:])
while _rest:
    _a = _rest.pop(0)
    if _a == "--base":
        BASE = _rest.pop(0) if _rest else sys.exit("--base needs a ref")
    elif not _a.startswith("--"):
        _args.append(_a)
REPO = Path(_args[0]).resolve() if _args else Path(__file__).resolve().parents[2]
assert (REPO / "pyproject.toml").is_file(), f"not a repo root: {REPO}"
PY_EXE = REPO / ".venv/bin/python"
assert PY_EXE.is_file(), f"no interpreter at {PY_EXE}"

ROON = "brain/src/brain/integrations/roon.py"
T_KEEP = "tests/rules/test_roon_keepalive.py"

#: The arms that need the wrapper. NOT the whole file: the arms that read the
#: installed library (the shim, the two-argument dispatch, the reconnect, the
#: declared versions) are TRUE WITHOUT OUR CHANGE and must stay green, or a
#: revert that reddens everything would score as a reproduction.
WRAPPER_ARMS = [
    f"{T_KEEP}::test_AN_EMPTY_FRAME_IS_DROPPED_AND_THE_SOCKET_IS_NOT_TORN_DOWN",
    f"{T_KEEP}::test_A_REAL_PAYLOAD_GOES_TO_THE_LIBRARY_VERBATIM",
    f"{T_KEEP}::test_THE_COUNTER_IS_ON_THE_NAMED_CLASS_AND_NOT_ON_type_self",
    f"{T_KEEP}::test_THE_REBIND_COVERS_EVERY_FUTURE_SOCKET_INCLUDING_A_RECONNECTS",
    f"{T_KEEP}::test_THE_INSTALL_IS_IDEMPOTENT_AND_DOES_NOT_GROW_A_SUBCLASS_CHAIN",
    f"{T_KEEP}::test_A_LIBRARY_WHOSE_SHAPE_CHANGED_IS_REFUSED_AND_NEVER_RAISES",
    f"{T_KEEP}::test_connect_INSTALLS_BEFORE_IT_CONSTRUCTS_THE_CLIENT",
    f"{T_KEEP}::test_THE_MEASURED_VERSIONS_ARE_DECLARED_AND_STILL_WHAT_IS_INSTALLED",
]
#: True of the INSTALLED LIBRARY, with or without 222. Green on both trees.
LIBRARY_ARMS = [
    f"{T_KEEP}::test_THE_SHIM_IS_STILL_THERE_AND_STILL_SUBSTITUTES_THE_SOCKET",
    f"{T_KEEP}::test_THE_INSTALLED_SHIM_FAILS_ON_AN_EMPTY_FRAME_AND_ONLY_A_LOG_LINE_SAYS_SO",
    f"{T_KEEP}::test_WEBSOCKET_CLIENT_ALWAYS_PASSES_TWO_ARGUMENTS_SO_THE_SHIM_IS_DEAD_CODE",
    f"{T_KEEP}::test_ON_MESSAGE_DOES_NOT_TEAR_THE_SOCKET_DOWN_WHICH_THE_BRIEF_ASSUMED",
    f"{T_KEEP}::test_THE_LIBRARY_TAKES_NO_SOCKET_CLASS_SO_THE_SEAM_MUST_BE_THE_MODULE_NAME",
    f"{T_KEEP}::test_A_RECONNECT_BUILDS_A_NEW_SOCKET_WHICH_IS_WHY_AN_INSTANCE_FIX_FAILS",
]
#: 221's arms, which 222 must not disturb.
OLD = ["tests/rules/test_roon_adapter_against_the_library.py",
       "tests/rules/test_roon_transport.py"]


def sh(args: list[str], cwd: Path = REPO) -> str:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True).stdout


def diff_of(paths: list[str]) -> str:
    return sh(["git", "diff", "--", *paths])


def drop_pyc(path: str) -> None:
    src = REPO / path
    cache = src.parent / "__pycache__"
    if cache.is_dir():
        for f in cache.glob(f"{src.stem}.*.pyc"):
            f.unlink()
    st = src.stat()
    os.utime(src, (st.st_atime, st.st_mtime + 2))


def run(nodes: list[str]) -> tuple[int, str]:
    out = subprocess.run(
        [str(PY_EXE), "-m", "pytest", *nodes, "--tb=line", "-p", "no:randomly"],
        cwd=REPO, capture_output=True, text=True)
    return out.returncode, out.stdout + out.stderr


def summary(text: str) -> str:
    for line in reversed(text.splitlines()):
        if " passed" in line or " failed" in line or " error" in line:
            return line.strip()
    return "(NO SUMMARY LINE -- the -q doubling, or the run died)"


print("=" * 78)
print("CONTROL: 221's arms on the POST-222 tree")
print("=" * 78)
_code, _out = run(OLD)
print(f"  {'PASS' if _code == 0 else 'RED '}  {summary(_out)}")
if _code != 0:
    print(_out[-2000:])
    sys.exit("222 disturbed 221; nothing below would mean anything")

print()
print("=" * 78)
print(f"PRECONDITION: the {BASE} blob must DIFFER from the working file")
print("=" * 78)
head, live = sh(["git", "show", f"{BASE}:{ROON}"]), (REPO / ROON).read_text()
assert head != live, f"{ROON}: {BASE} and the working tree are identical"
print(f"  differs  {ROON}  ({BASE} {len(head)} bytes, working {len(live)})")

print()
print("=" * 78)
print("BASELINE: every arm on the POST-222 tree, which must be green")
print("=" * 78)
code, out = run(WRAPPER_ARMS + LIBRARY_ARMS)
print(f"  {'PASS' if code == 0 else 'RED '}  {summary(out)}")
if code != 0:
    print(out[-3000:])
    sys.exit("a failing baseline proves nothing and looks like proving everything")

still_green = 0
print()
print("=" * 78)
print(f"THE ARM: the PRE-222 `roon.py` ({BASE}) restored")
print("=" * 78)
snapshot = (REPO / ROON).read_text()
diff_before = diff_of([ROON])
cmd = ["grep", "-c", "install_keepalive_fix"]
before = int(sh([*cmd, ROON]).strip() or 0)
(REPO / ROON).write_text(sh(["git", "show", f"{BASE}:{ROON}"]))
drop_pyc(ROON)
after = int(sh([*cmd, ROON]).strip() or 0)
try:
    print(f"  sanity `{' '.join(cmd)}`  post-222 {before}  ->  pre-222 {after}")
    assert before != after, (
        "THE SWITCH DID NOT SWITCH: both sides read the same, which is 178's "
        "honest count of the wrong tree. The run stops rather than print +0.")

    code, out = run(WRAPPER_ARMS)
    print(f"  wrapper arms   {'REPRODUCED' if code != 0 else 'STILL GREEN'}  "
          f"{summary(out)}")
    if code == 0:
        still_green += 1
        print("  ^^ the arms do not pin the wrapper: they pass without it")
    else:
        reds = [ln for ln in out.splitlines() if ln.startswith(("FAILED", "ERROR"))]
        for line in reds[:10]:
            print(f"    {line}")
        errors = [ln for ln in reds if ln.startswith("ERROR")]
        if errors and not [ln for ln in reds if ln.startswith("FAILED")]:
            still_green += 1
            print("  ^^ EVERY red is a collection ERROR and none a FAILED: this "
                  "measured pytest's inability to collect, not the defect.")

    #: THE HALF THAT MUST NOT MOVE: the library is the library either way.
    lcode, lout = run(LIBRARY_ARMS)
    print(f"  library arms   {'still green' if lcode == 0 else 'ALSO RED'}  "
          f"{summary(lout)}")
    if lcode != 0:
        still_green += 1
        print("  ^^ the arms that read the INSTALLED library went red with only "
              "our file reverted, so they were not reading the library at all.")

    ccode, cout = run(OLD)
    print(f"  221's arms     {'still green' if ccode == 0 else 'ALSO RED'}  "
          f"{summary(cout)}")
    if ccode != 0:
        still_green += 1
        print("  ^^ reverting our file reddened 221 too; these reds say nothing "
              "about 222.")
finally:
    (REPO / ROON).write_text(snapshot)
    drop_pyc(ROON)

restored = (REPO / ROON).read_text() == snapshot
diff_after = diff_of([ROON])
print(f"  restored bytes-equal {restored}  "
      f"diff-identical-to-before {diff_after == diff_before}  "
      f"(baseline was {'DIRTY' if diff_before.strip() else 'CLEAN'})")
assert restored and diff_after == diff_before, "the file DID NOT COME BACK"

print()
print("=" * 78)
print(f"1 arm, {1 - still_green if still_green <= 1 else 0} reproduced, "
      f"{still_green} scoring failure(s)")
print("=" * 78)
sys.exit(1 if still_green else 0)
