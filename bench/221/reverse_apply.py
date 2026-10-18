"""221's arms, driven RED against the pre-221 tree. The seventh hand copy.

(`tools/reverse_apply.py` is task 199; six copies exist and this is the
seventh, which is the argument for 199 and not an excuse to skip the arm.)

**A FIX'S TEST REPRODUCES THE DEFECT ON THE PRE-FIX CODE** (CLAUDE.md,
2026-10-03), which a mutation audit cannot do: a mutant shows a regression
would be caught and never that the fault was ever real. Brief 221 step 2 asks
for exactly this: "by reverse-apply the pre-fix adapter raises AttributeError
on search and hands `['album', 'x']` to play_media".

**THE PROBE IS FIRST AND IT IS THE LOAD-BEARING ARM.** 209's first attempt at
a whole-file arm restored the source AND its test file together, and pytest
died at collection with twenty `ERROR: not found` lines, which the harness
scored as a reproduction -- a collection error wearing a verdict's clothes.
Here the probe loads the PRE-221 `roon.py` as its own module and drives it
against a fake generated from the installed `RoonApi`, so the two failures are
OBSERVED (the exception, and the argument `play_media` is handed) rather than
inferred from a red suite.
"""

from __future__ import annotations

import os
import subprocess
import sys
import types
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
REG = "brain/src/brain/tools/registry.py"
KEYS = "brain/src/brain/row_keys.py"
T_LIB = "tests/rules/test_roon_adapter_against_the_library.py"
T_ROW = "tests/rules/test_tool_call_row.py"
T_TRANS = "tests/rules/test_roon_transport.py"

ADAPTER_ARMS = [
    f"{T_LIB}::test_SEARCH_BROWSES_THE_NAMED_ZONE_AND_RETURNS_KEYS_THAT_NAME_THEIR_HIERARCHY",
    f"{T_LIB}::test_THE_LIMIT_IS_THE_CALLERS_AND_IS_NOT_EXCEEDED",
    f"{T_LIB}::test_AN_ITEM_WITH_NO_KEY_IS_DROPPED_RATHER_THAN_OFFERED_UNPLAYABLE",
    f"{T_LIB}::test_A_MISSING_CATEGORY_NAMES_WHAT_THE_CORE_DID_OFFER",
    f"{T_LIB}::test_PLAY_WALKS_THE_ACTION_IN_THE_HIERARCHY_THE_KEY_CAME_FROM",
    f"{T_LIB}::test_AN_ACTION_WITHOUT_AN_ACTION_LIST_IS_PLAYED_IN_ONE_STEP",
    f"{T_LIB}::test_A_LIST_IS_REFUSED_RATHER_THAN_BROWSED_INTO",
    f"{T_LIB}::test_play_path_IS_THE_ONLY_ROUTE_TO_play_media_AND_PASSES_A_REAL_PATH",
    f"{T_LIB}::test_A_KEY_FROM_AN_EARLIER_SEARCH_IS_REFUSED_AND_NEVER_PLAYED",
    f"{T_LIB}::test_A_SEARCH_IN_ONE_ZONE_DOES_NOT_INVALIDATE_ANOTHERS_KEY",
    f"{T_LIB}::test_EVERY_REFUSAL_THE_TOOLS_RAISE_CARRIES_A_DECLARED_SLUG",
    f"{T_LIB}::test_search_media_IS_NOT_ON_THE_INSTALLED_LIBRARY_AT_ALL",
]
ROW_ARMS = [
    f"{T_ROW}::test_A_CALL_THAT_WORKED_WRITES_ONE_ROW_WITH_ITS_FAMILY_AND_MS",
    f"{T_ROW}::test_THE_ARGUMENT_KEYS_TRAVEL_AND_THE_VALUES_NEVER_DO",
    f"{T_ROW}::test_A_REFUSAL_BODY_IS_NOT_A_SUCCESS_AND_CARRIES_THE_EXCEPTION_CLASS",
    f"{T_ROW}::test_A_RAISING_TOOL_CARRIES_ITS_CLASS",
    f"{T_ROW}::test_ONE_ROW_PER_CALL_AND_NOT_ONE_PER_RUN",
    f"{T_ROW}::test_OUR_OWN_REFUSAL_REASON_TRAVELS_AS_A_SLUG",
]
#: The arms that predate 221 and must stay green under every arm below, or a
#: restore that reddens everything scores as a reproduction while measuring
#: that the tree is broken.
OLD = [
    f"{T_TRANS}::test_EVERY_TRANSPORT_TOOL_HAS_A_CLOSED_SCHEMA",
    f"{T_TRANS}::test_AN_UNKNOWN_ZONE_IS_REFUSED_AND_THE_ZONES_ARE_NAMED",
    f"{T_TRANS}::test_A_CORE_THAT_DROPS_THE_CALL_IS_A_REFUSAL_AND_NEVER_A_RAISE",
]

WHOLE = [
    ("1  the adapter alone: every 221 adapter arm red on the pre-221 roon.py",
     [ROON], ["grep", "-c", "play_key"], ADAPTER_ARMS),
    ("2  the row's writer and its declaration: every tool_call arm red without them",
     [REG, KEYS], ["grep", "-c", "TOOL_CALL_"], ROW_ARMS),
]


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


def probe_pre221_cannot_search_or_play() -> bool:
    """**THE BRIEF'S OWN SENTENCE, OBSERVED.** The pre-221 adapter, loaded as its
    own module and driven against a fake generated from the INSTALLED `RoonApi`.

    Returns True only when BOTH halves are seen: `search` raises `AttributeError`
    for `search_media`, and `play` hands `play_media` the two-element list
    `['album', 'x']`. A probe whose halves disagree has measured nothing.
    """
    import inspect as _inspect

    from roonapi import RoonApi

    real = {n for n, _ in _inspect.getmembers(RoonApi) if not n.startswith("_")}

    class Fake:
        """Only what the installed class has; anything else raises as it would."""

        def __init__(self) -> None:
            self.zones = {"z1": {"display_name": "Kitchen",
                                 "outputs": [{"output_id": "o1"}]}}
            self.played: list = []

        def __getattr__(self, name):
            raise AttributeError(
                f"{name!r} is not on the installed RoonApi" if name not in real
                else f"{name!r} exists but this probe scripts no answer")

        def play_media(self, zone_or_output_id, path, action=None,
                       report_error=True):
            self.played.append((zone_or_output_id, list(path)))
            return True

    src = sh(["git", "show", f"{BASE}:{ROON}"])
    assert src, f"could not read {BASE}:{ROON}"
    mod = types.ModuleType("roon_pre221")
    mod.__file__ = str(REPO / ROON)
    mod.__package__ = "brain.integrations"
    #: Executed with the real package's `__package__`, so its relative imports
    #: resolve. The module is NOT installed in `sys.modules` under the live
    #: name: nothing else in this process must see the old adapter.
    exec(compile(src, str(REPO / ROON), "exec"), mod.__dict__)  # noqa: S102

    api = Fake()
    adapter = mod.RoonAdapter("h", 9330, "t", api=api)

    search_raised = ""
    try:
        adapter.search("harvest", "album", 5)
    except AttributeError as exc:
        search_raised = str(exc)
    except TypeError as exc:
        search_raised = f"TypeError (the pre-221 signature): {exc}"

    adapter.play("Kitchen", "x", "album")
    handed = api.played[-1][1] if api.played else None

    print(f"  PRE-221 search  AttributeError: {search_raised[:72]!r}")
    print(f"  PRE-221 play    play_media was handed {handed!r}")
    ok = ("search_media" in search_raised) and handed == ["album", "x"]
    print("  REPRODUCES: search calls a method the library does not have, and "
          "play hands a kind as the first element of a path" if ok else
          "  ^^ the probe did not reproduce: one half did not happen, so it "
          "has measured nothing")
    return ok


print("=" * 78)
print("CONTROL: the arms that predate 221, on the POST-221 tree")
print("=" * 78)
_code, _out = run(OLD)
print(f"  {'PASS' if _code == 0 else 'RED '}  {summary(_out)}")
if _code != 0:
    print(_out[-2000:])
    sys.exit("221 broke something that predates it; nothing below would mean anything")

print()
print("=" * 78)
print(f"PRECONDITION: the {BASE} blobs must DIFFER from the working files")
print("=" * 78)
for _label, paths, _cmd, _nodes in WHOLE:
    for path in paths:
        head, live = sh(["git", "show", f"{BASE}:{path}"]), (REPO / path).read_text()
        assert head != live, f"{path}: {BASE} and the working tree are identical"
        print(f"  differs  {path}  ({BASE} {len(head)} bytes, working {len(live)})")

print()
print("=" * 78)
print("BASELINE: every arm's tests on the POST-221 tree, which must be green")
print("=" * 78)
_all = sorted({n for _l, _p, _c, nodes in WHOLE for n in nodes})
code, out = run(_all)
print(f"  {'PASS' if code == 0 else 'RED '}  {summary(out)}")
if code != 0:
    print(out[-3000:])
    sys.exit("a failing baseline proves nothing and looks like proving everything")

still_green = 0
print()
print("=" * 78)
print("THE PROBE: can the PRE-221 adapter search or play at all?")
print("=" * 78)
if not probe_pre221_cannot_search_or_play():
    still_green += 1

print()
print("=" * 78)
print(f"WHOLE-FILE ARMS: the PRE-221 source ({BASE}) restored as a SET")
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
    print(f"  sanity `{' '.join(cmd)}` over the set  post-221 {before}  ->  pre-221 {after}")
    assert before != after, (
        "THE SWITCH DID NOT SWITCH: both sides read the same, which is 178's "
        "honest count of the wrong tree. The run stops rather than print +0.")
    code, out = run(nodes)
    print(f"  {'REPRODUCED' if code != 0 else 'STILL GREEN'}  {summary(out)}")
    if code == 0:
        still_green += 1
        print("  ^^ the arm did not reproduce: the tests do not pin what they claim")
    else:
        reds = [ln for ln in out.splitlines() if ln.startswith(("FAILED", "ERROR"))]
        for line in reds[:6]:
            print(f"    {line}")
        if len(reds) > 6:
            print(f"    ... and {len(reds) - 6} more")
        #: **A COLLECTION ERROR IS NOT A REPRODUCTION.** 209's deleted arm 0
        #: scored twenty `ERROR: not found` lines as one, so the distinction is
        #: printed here rather than left to a reader of the summary.
        errors = [ln for ln in reds if ln.startswith("ERROR")]
        if errors and not [ln for ln in reds if ln.startswith("FAILED")]:
            still_green += 1
            print("  ^^ EVERY red is a collection ERROR and none is a FAILED: "
                  "this arm measured pytest's inability to collect, not the "
                  "defect. It does not count.")
    for p, text in snapshots.items():
        (REPO / p).write_text(text)
        drop_pyc(p)
    restored = all((REPO / p).read_text() == t for p, t in snapshots.items())
    diff_after = diff_of(paths)
    print(f"  restored bytes-equal {restored}  "
          f"diff-identical-to-before {diff_after == diff_before}  "
          f"(baseline was {'DIRTY' if diff_before.strip() else 'CLEAN'})")
    assert restored and diff_after == diff_before, "the set DID NOT COME BACK"

print()
print("=" * 78)
n = len(WHOLE) + 1
print(f"{n} arm(s), {n - still_green} reproduced, {still_green} still green")
print("=" * 78)
sys.exit(1 if still_green else 0)
