"""223's arms, driven RED against the pre-223 tree. The TENTH hand copy.

(`tools/reverse_apply.py` is task 199; nine copies exist and this is the
tenth. The count is the argument for 199 and not an excuse to skip the arm.)

Brief 223 step 3: "by reverse-apply the pre-fix prompt carries the floor and
no frame." Both halves are driven here, and the PROBE observes them directly
on the pre-223 source rather than inferring them from a red suite -- the
prompt is a string, so the two claims can simply be read off it.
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

BRIEF = "mind/src/mind/briefing.py"
T_NEW = "tests/rules/test_briefing_interest_frame.py"
T_SRC = "tests/rules/test_briefing_every_source.py"
T_MIND = "tests/rules/test_mind_briefing.py"

#: 223's own arms: the frame, its bounds, its provenance, and the prompt.
FRAME_ARMS = [T_NEW]
#: The two arms 223 FLIPPED. On the pre-223 tree they must fail, because they
#: now pin the floor's ABSENCE and the "about 5" phrasing.
FLIPPED_ARMS = [
    f"{T_SRC}::test_THE_PROMPT_NAMES_THE_KINDS_AND_GROUPS_THE_HEADLINES_UNDER_THEM",
    f"{T_MIND}::test_the_prompt_asks_for_five_to_seven_stories_with_an_opener_and_highlights",
]
#: Untouched by 223 and green on both trees, or a revert that reddens the
#: whole briefing suite would score as a reproduction.
OLD = [
    f"{T_MIND}::test_the_prompt_forbids_inventing_and_forbids_padding",
    f"{T_MIND}::test_the_summary_is_clipped",
    "tests/rules/test_briefing_weather_and_family.py",
    "tests/rules/test_integrations_briefing_music.py",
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


def probe_pre223_prompt() -> bool:
    """The brief's own sentence, READ OFF the pre-223 prompt string.

    True only when BOTH halves are seen: the floor is present, and `prompt`
    cannot take a frame at all. A probe whose halves disagree has measured
    nothing.
    """
    import datetime as _dt
    import inspect
    import types

    src = sh(["git", "show", f"{BASE}:{BRIEF}"])
    assert src, f"could not read {BASE}:{BRIEF}"
    name = "briefing_pre223"
    mod = types.ModuleType(name)
    mod.__file__ = str(REPO / BRIEF)
    mod.__package__ = "mind"
    sys.modules[name] = mod
    try:
        exec(compile(src, str(REPO / BRIEF), "exec"), mod.__dict__)  # noqa: S102
        system = mod.prompt([{"title": "A storm"}],
                            _dt.date(2026, 9, 6))[0]["content"]
        takes_frame = "frame" in inspect.signature(mod.prompt).parameters
    finally:
        sys.modules.pop(name, None)

    floor = "AT LEAST ONE from every heading" in system
    chose_for_him = "what HE would most want to hear" in system
    print(f"  PRE-223 prompt carries the one-per-heading floor: {floor}")
    print(f"  PRE-223 prompt asks what HE would want:           {chose_for_him}")
    print(f"  PRE-223 `prompt` accepts a `frame` argument:      {takes_frame}")
    ok = floor and not chose_for_him and not takes_frame
    print("  REPRODUCES: the model was told to cover every heading and was "
          "never told anything about him" if ok else
          "  ^^ the probe did not reproduce: a half did not happen, so it has "
          "measured nothing")
    return ok


print("=" * 78)
print("CONTROL: the briefing arms 223 does not touch, on the POST tree")
print("=" * 78)
_code, _out = run(OLD)
print(f"  {'PASS' if _code == 0 else 'RED '}  {summary(_out)}")
if _code != 0:
    print(_out[-2000:])
    sys.exit("223 broke something it does not own; nothing below would mean anything")

print()
print("=" * 78)
print(f"PRECONDITION: the {BASE} blob must DIFFER from the working file")
print("=" * 78)
head, live = sh(["git", "show", f"{BASE}:{BRIEF}"]), (REPO / BRIEF).read_text()
assert head != live, f"{BRIEF}: {BASE} and the working tree are identical"
print(f"  differs  {BRIEF}  ({BASE} {len(head)} bytes, working {len(live)})")

print()
print("=" * 78)
print("BASELINE: 223's arms on the POST tree, which must be green")
print("=" * 78)
code, out = run(FRAME_ARMS + FLIPPED_ARMS)
print(f"  {'PASS' if code == 0 else 'RED '}  {summary(out)}")
if code != 0:
    print(out[-3000:])
    sys.exit("a failing baseline proves nothing and looks like proving everything")

still_green = 0
print()
print("=" * 78)
print("THE PROBE: what did the pre-223 prompt actually say?")
print("=" * 78)
if not probe_pre223_prompt():
    still_green += 1

print()
print("=" * 78)
print(f"THE ARM: the PRE-223 `briefing.py` ({BASE}) restored")
print("=" * 78)
snapshot = (REPO / BRIEF).read_text()
diff_before = diff_of([BRIEF])
cmd = ["grep", "-c", "interest_frame"]
before = int(sh([*cmd, BRIEF]).strip() or 0)
(REPO / BRIEF).write_text(sh(["git", "show", f"{BASE}:{BRIEF}"]))
drop_pyc(BRIEF)
after = int(sh([*cmd, BRIEF]).strip() or 0)
try:
    print(f"  sanity `{' '.join(cmd)}`  post-223 {before}  ->  pre-223 {after}")
    assert before != after, (
        "THE SWITCH DID NOT SWITCH: both sides read the same, which is 178's "
        "honest count of the wrong tree. The run stops rather than print +0.")

    for label, nodes in (("the frame's own arms", FRAME_ARMS),
                         ("the two arms 223 FLIPPED", FLIPPED_ARMS)):
        code, out = run(nodes)
        print(f"  {label:26s} {'REPRODUCED' if code != 0 else 'STILL GREEN'}  "
              f"{summary(out)}")
        if code == 0:
            still_green += 1
            print("  ^^ did not reproduce: these do not pin what they claim")
        else:
            reds = [ln for ln in out.splitlines()
                    if ln.startswith(("FAILED", "ERROR"))]
            for line in reds[:6]:
                print(f"    {line}")
            if len(reds) > 6:
                print(f"    ... and {len(reds) - 6} more")
            errors = [ln for ln in reds if ln.startswith("ERROR")]
            if errors and not [ln for ln in reds if ln.startswith("FAILED")]:
                still_green += 1
                print("  ^^ EVERY red is a collection ERROR and none a FAILED: "
                      "this measured pytest's inability to collect.")

    ccode, cout = run(OLD)
    print(f"  the controls on the PRE tree: "
          f"{'still green' if ccode == 0 else 'ALSO RED'}  {summary(cout)}")
    if ccode != 0:
        still_green += 1
        print("  ^^ the controls went red too, so these reds say nothing "
              "about 223.")
finally:
    (REPO / BRIEF).write_text(snapshot)
    drop_pyc(BRIEF)

restored = (REPO / BRIEF).read_text() == snapshot
diff_after = diff_of([BRIEF])
print(f"  restored bytes-equal {restored}  "
      f"diff-identical-to-before {diff_after == diff_before}  "
      f"(baseline was {'DIRTY' if diff_before.strip() else 'CLEAN'})")
assert restored and diff_after == diff_before, "the file DID NOT COME BACK"

print()
print("=" * 78)
print(f"3 checks, {3 - still_green} reproduced, {still_green} scoring failure(s)")
print("=" * 78)
sys.exit(1 if still_green else 0)
