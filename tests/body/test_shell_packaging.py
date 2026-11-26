"""The wheel's promises: nothing at import, a short list of guarded seams, startable.

Checked here rather than discovered on the robot, because the robot is where
none of it can be fixed cheaply: a wheel installed with `--no-deps` that
imports something apps_venv does not have is an ImportError at start,
`monitor_process` marks ERROR, the robot lock is released, and nothing
restarts the app (results 37 B.1.5).

THE RULE IS A LIST, AND THE LIST IS THREE NAMES LONG

  This is the fourth time this rule has been touched, so it is written as
  what it has become rather than as another condition on the last shape.

    Slice 1: "every import in every file is stdlib", walked with `ast.walk`.
    Slice 2: the camera needs GStreamer, which reaches Python through `gi`.
    Slice 3 (2026-09-15): motion needs the SDK, which is `reachy_mini`.
    Window 5 (2026-09-15): the LED eyes are a CDC-ACM device, which reaches
      Python through `serial` (pyserial).

  Twice the answer was to widen a condition, and an allowlist widened twice
  is one nobody checks the third time. So the allowance is no longer a
  condition with an exception bolted on: it is `SEAMS`, a literal list with
  ONE ENTRY PER NAME, each carrying the module it may appear in and the
  reason it is there. The list has now been added to once under that rule,
  which is what it is for -- a name, a module and a reason, written into a
  visibly short list, in a diff, under these paragraphs. THE LIST IS STILL
  SHORT ENOUGH TO READ IN ONE GLANCE, AND THAT IS THE PROPERTY BEING KEPT:
  the fifth person to want an entry should still feel like they are signing
  a short list, not appending to a manifest. If it is ever long, the thing
  to fix is the package, not the test.

  The two checks the list feeds:

    1. Every import at MODULE SCOPE in every file is stdlib. That is the
       promise the daemon's start actually depends on -- `-m body.main`
       executes every module-scope import before anything else, so this is
       what decides whether the app starts at all. It applies to EVERY file
       and knows nothing about the list: being on the list buys a name
       nothing at module scope.
    2. The set of non-stdlib imports in the package is EXACTLY the list, and
       each one is inside a function AND inside a `try` that catches
       `ImportError`. Four facts per entry -- name, module, scope, guard --
       so a new third-party name anywhere, a listed name in an unlisted
       module, a listed name at module scope, and a listed name imported
       without a guard are all the same failure: the allowance widening.

  Why these four are allowed at all, and why `dependencies = []` still
  stands. All four are ALREADY in the robot's `/venvs/apps_venv` (GStreamer
  1.26.2; `reachy_mini`; pyserial 3.5; `sounddevice` 0.5.5 -- ALL FOUR NOW
  MEASURED on the robot read-only, 2026-09-15; the sounddevice entry was
  written from the old wheel's `Requires-Dist` because the agent could not
  reach the Pi, and the orchestrator confirmed it imports there at 0.5.5,
  which is the stronger form of the same claim), the wheel goes in with
  `pip install --no-deps` (results 37
  B.1.5: the SD card is 91 % full with 1.3 G free), so a declared dependency
  would not be installed anyway -- and "already present in apps_venv" is a
  reason a guarded import WORKS, never a reason to declare one. None of them
  is in gx10-1's `.venv`, where every test in this repo runs, on a box with
  no camera, no robot, no eyes board and no sound card. The shell must start,
  serve `/status` and `/healthz` and run its brain link with none of them
  present, which is exactly what "inside a function, behind a guard" buys.
  `test_the_wheel_declares_no_dependencies` is unchanged and still passes.

  THE FOURTH ENTRY, ADDED 2026-09-15 (task 39 Part D). It is the first one
  added under the rule above since the rule was written, and it is the one
  the rule was written for: the standard library has no audio capture, so
  `body` cannot hear without a binding to something. `sounddevice` was chosen
  over spawning `arecord`/`aplay` because Part D.1 keeps the raw ALSA path
  through PortAudio as code, and because every timing property this slice
  carries (the 512-sample Silero-aligned block, the callback-mode streams, the
  ADC and DAC timestamps the playback position is built on) exists only in the
  callback API. NUMPY IS NOT A FIFTH ENTRY and must not become one:
  `shell/audio.py` uses `RawInputStream`/`RawOutputStream`, which hand the
  callback a plain buffer, so nothing in this package imports numpy even
  though the robot has it.
"""

from __future__ import annotations

import ast
import pathlib
import sys
import tomllib
from typing import NamedTuple

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
PKG = REPO / "body" / "src" / "body"
PYPROJECT = REPO / "body" / "pyproject.toml"

#: Everything under `body/` ships in the wheel.
SOURCES = sorted(PKG.rglob("*.py"))


class Seam(NamedTuple):
    """One allowed non-stdlib name: where it may appear, and why it may."""

    name: str
    module: str
    why: str


#: THE LIST. Every non-stdlib import in the package is one of these, in the
#: module named beside it, inside a function, behind `except ImportError`.
#: Adding an entry is adding a line here, in a diff, with a reason --
#: deliberately not a condition anyone can widen from somewhere else.
SEAMS: tuple[Seam, ...] = (
    Seam(
        name="gi",
        module="shell/camera.py",
        why=(
            "GStreamer reaches Python through PyGObject. Already in the "
            "robot's apps_venv (GStreamer 1.26.2), never declared; absent on "
            "gx10-1, where the shell must still start with camera=unknown."
        ),
    ),
    Seam(
        name="reachy_mini",
        module="motion/sdk.py",
        why=(
            "The robot SDK: ReachyMini is the sink and reachy_mini.utils."
            "create_head_pose is the pose factory, both built by main() when "
            "BODY_MOTION is on; reachy_mini.media.audio_doa.AudioDoA is the "
            "microphone array's bearing (task 39 D.7), kept in THIS module "
            "rather than in shell/audio.py so the name stays in one file. "
            "Already in apps_venv, never declared; absent "
            "on gx10-1, where BODY_MOTION starts nothing and says so."
        ),
    ),
    Seam(
        name="serial",
        module="shell/eyes.py",
        why=(
            "The USB LED eyes are a CDC-ACM device: pyserial opens the port "
            "(open_serial) and finds the board by USB VID:PID "
            "(find_eyes_port). pyserial 3.5 is already in apps_venv, "
            "measured 2026-09-15, and is never declared; absent on gx10-1, "
            "where the controller disables itself and the shell runs "
            "unchanged with eyes.state `disabled`."
        ),
    ),
    Seam(
        name="sounddevice",
        module="shell/audio.py",
        why=(
            "PortAudio's binding: the microphone and the speaker "
            "(load_sounddevice), opened as RawInput/RawOutput streams so no "
            "numpy is needed anywhere in this package. The fourth entry, and "
            "it is deliberate: the standard library has no audio capture at "
            "all, and task 39 Part D.1 keeps the raw ALSA path through "
            "PortAudio as code. HOW IT WAS CHECKED, since nothing on gx10-1 "
            "can list apps_venv and the robot must not be touched: "
            "`sounddevice>=0.4.6` is a Requires-Dist of the rrrobot 0.2.566 "
            "wheel this box holds (METADATA, read 2026-09-15), that wheel is "
            "what the robot runs, and its audio path opens PortAudio streams "
            "at `audio/io.py:122-130` -- which was observed WORKING from this "
            "box on the same day, 28.3 kB/s of microphone audio arriving on "
            "the voice socket (bench/39/gx10-1/partA). Absent on gx10-1, "
            "where the shell starts and status.audio stays `unknown`."
        ),
    ),
)

#: The names a `try` must catch for an import to count as guarded. `except
#: Exception` is deliberately NOT here: a guard that wide is not a statement
#: about an optional dependency.
IMPORT_ERRORS = frozenset({"ImportError", "ModuleNotFoundError"})

ALLOWED = set(sys.stdlib_module_names) | {"body"}


class Imported(NamedTuple):
    """One import statement, and the four facts rule 2 is about."""

    name: str          # the top-level name: `gi` for `from gi.repository import Gst`
    line: int
    in_function: bool  # a class body is NOT a function; see `_imports`
    guarded: bool      # inside a `try` whose handlers catch ImportError


def _catches_import_error(node: ast.Try) -> bool:
    """Does any handler on this `try` name ImportError (or a subclass of it)?

    `except (ImportError, ValueError)` counts -- `shell/camera.py` writes
    exactly that around `from gi.repository import Gst`. A bare `except:` or
    `except Exception:` does not: see `IMPORT_ERRORS`.
    """
    for handler in node.handlers:
        caught = handler.type
        names = caught.elts if isinstance(caught, ast.Tuple) else [caught]
        for item in names:
            if isinstance(item, ast.Name) and item.id in IMPORT_ERRORS:
                return True
    return False


def _imports(source: str, filename: str = "<test>") -> list[Imported]:
    """Every import in `source`, with its scope and whether it is guarded.

    `ast.walk` can answer neither of the last two questions -- it flattens
    the tree -- so this descends explicitly and carries both facts down.

      * SCOPE. A class body is NOT a function: it runs at import time, so an
        import there is a module-scope import for the purpose that matters
        (whether `-m body.main` can start at all).
      * GUARD. Only the `try`'s BODY is guarded. An import in an `except`,
        `else` or `finally` clause is not, which is the strict reading and
        the one that matches how the package actually imports its seams.
    """
    found: list[Imported] = []

    def visit(node: ast.AST, in_function: bool, guarded: bool) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append(
                    Imported(alias.name.split(".")[0], node.lineno, in_function, guarded)
                )
        elif isinstance(node, ast.ImportFrom):
            # relative: inside this package by construction
            if not node.level and node.module:
                found.append(
                    Imported(node.module.split(".")[0], node.lineno, in_function, guarded)
                )
        if isinstance(node, ast.Try):
            catches = _catches_import_error(node)
            for child in node.body:
                visit(child, in_function, guarded or catches)
            for child in [*node.handlers, *node.orelse, *node.finalbody]:
                visit(child, in_function, guarded)
            return
        for child in ast.iter_child_nodes(node):
            inside = in_function or isinstance(
                child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
            )
            visit(child, inside, guarded)

    visit(ast.parse(source, filename=filename), False, False)
    return found


def _imports_of(path: pathlib.Path) -> list[Imported]:
    return _imports(path.read_text(encoding="utf-8"), str(path))


def _non_stdlib(source_imports, module: str) -> set[tuple[str, str, bool, bool]]:
    """`(module, name, in_function, guarded)` for the imports rule 2 judges."""
    return {
        (module, imp.name, imp.in_function, imp.guarded)
        for imp in source_imports
        if imp.name not in ALLOWED
    }


def _declared() -> set[tuple[str, str, bool, bool]]:
    """What `SEAMS` says the package may contain: in a function, guarded."""
    return {(seam.module, seam.name, True, True) for seam in SEAMS}


def test_the_package_has_sources_to_check() -> None:
    """A walk over an empty list passes every rule it is given (task 35 R2/R4)."""
    assert len(SOURCES) >= 9, [p.name for p in SOURCES]


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: str(p.relative_to(PKG)))
def test_every_module_scope_import_is_the_standard_library(path: pathlib.Path) -> None:
    """Rule 1. What `-m body.main` executes before anything else runs.

    Knows nothing about `SEAMS`: being on the list buys a name nothing here.
    """
    offenders = [
        (imp.name, imp.line) for imp in _imports_of(path)
        if not imp.in_function and imp.name not in ALLOWED
    ]
    assert not offenders, (
        f"{path.relative_to(REPO)} imports non-stdlib {offenders} at MODULE SCOPE. "
        "apps_venv installs this wheel --no-deps, so it would be an ImportError "
        "at app start."
    )


def test_the_non_stdlib_imports_are_exactly_the_seams_on_the_list() -> None:
    """Rule 2: name, module, scope and guard, for every one of them.

    One SET equality against `SEAMS`, so that all four ways the allowance
    could widen read as the same failure with the same message:

      * a name that is not on the list, anywhere in the package;
      * a listed name in a module the list does not give it;
      * a listed name at module scope in its own module;
      * a listed name imported with no `except ImportError` around it.

    A set and not a list because a module legitimately names its seam more
    than once -- `shell/camera.py` has `import gi` and then
    `from gi.repository import Gst`, `motion/sdk.py` has `from reachy_mini
    import ReachyMini` and `from reachy_mini.utils import create_head_pose`,
    `shell/eyes.py` has `import serial` in `open_serial` and `from
    serial.tools import list_ports` in `find_eyes_port` -- and how many times
    the allowed name appears in the allowed place is not what this rule is
    about.
    """
    found: set[tuple[str, str, bool, bool]] = set()
    for path in SOURCES:
        found |= _non_stdlib(_imports_of(path), str(path.relative_to(PKG)))
    assert sorted(found) == sorted(_declared()), {
        "found": sorted(found),
        "declared by SEAMS": sorted(_declared()),
    }


def test_every_seam_on_the_list_names_a_module_that_exists_and_says_why() -> None:
    """An entry may not go stale, and may not be added without a reason.

    The module check is the same family this slice is fixing: a list naming
    a file that is not there is a rule about nothing, and it would pass the
    set equality above only by also having no imports to find. The `why` is
    what makes the fourth entry cost something to add.
    """
    for seam in SEAMS:
        assert (PKG / seam.module).is_file(), f"{seam.module} is not in the package"
        assert len(seam.why) >= 60, f"{seam.name}: say why, in a sentence"
    assert len({s.name for s in SEAMS}) == len(SEAMS), "one entry per name"


def test_rule_two_is_seen_to_fail_on_each_of_the_four_ways_it_can_widen() -> None:
    """Every new assertion run once against input that MUST fail it.

    The inputs are the four failures the set equality is supposed to catch,
    built the way the real check builds its set, plus the negative control:
    the two real seam modules, which must pass.
    """
    real = _declared()

    def guarded(name: str, catching: str = "ImportError") -> str:
        """A seam-shaped import: in a function, in a `try`, with a handler."""
        return (
            f"def go():\n"
            f"    try:\n"
            f"        import {name}\n"
            f"    except {catching}:\n"
            f"        raise\n"
        )

    # (a) a name that is not on the list at all, guarded, in a listed module.
    new_name = _non_stdlib(_imports(guarded("numpy")), "motion/sdk.py")
    assert new_name == {("motion/sdk.py", "numpy", True, True)}
    assert new_name != real and not new_name <= real

    # (b) a LISTED name, correctly guarded, in a module the list does not
    #     give it. This is the shape the second entry could have taken.
    wrong_module = _non_stdlib(_imports(guarded("reachy_mini")), "shell/link.py")
    assert wrong_module == {("shell/link.py", "reachy_mini", True, True)}
    assert not wrong_module <= real

    # (c) a listed name, in its own module, but at MODULE scope.
    module_scope = _non_stdlib(
        _imports("import gi\n\ndef load():\n    return gi\n"), "shell/camera.py"
    )
    assert module_scope == {("shell/camera.py", "gi", False, False)}
    assert not module_scope <= real

    # (d) a listed name, in its own module, inside a function, with NO guard
    #     -- or with one too wide to be a statement about an optional
    #     dependency. Both must fail, and `except Exception` is the one that
    #     would otherwise look right.
    unguarded = _non_stdlib(
        _imports("def go():\n    import reachy_mini\n    return reachy_mini\n"),
        "motion/sdk.py",
    )
    assert unguarded == {("motion/sdk.py", "reachy_mini", True, False)}
    assert not unguarded <= real

    too_wide = _non_stdlib(
        _imports(guarded("reachy_mini", catching="Exception")), "motion/sdk.py"
    )
    assert too_wide == {("motion/sdk.py", "reachy_mini", True, False)}
    assert not too_wide <= real

    # The negative control: the modules the allowance is FOR pass both rules.
    for seam in SEAMS:
        found = _non_stdlib(_imports_of(PKG / seam.module), seam.module)
        assert found == {(seam.module, seam.name, True, True)}, seam.module


def test_rule_one_is_seen_to_fail_on_a_module_scope_third_party_import() -> None:
    """(a) a third-party import at module scope; (b) a seam name at one."""
    module_scope = [
        (imp.name, imp.line)
        for imp in _imports("import numpy\nfrom websockets import connect\n")
        if not imp.in_function and imp.name not in ALLOWED
    ]
    assert module_scope == [("numpy", 1), ("websockets", 2)]

    seam_at_module_scope = [
        (imp.name, imp.line)
        for imp in _imports("import gi\n\ndef load():\n    return gi\n")
        if not imp.in_function and imp.name not in ALLOWED
    ]
    assert seam_at_module_scope == [("gi", 1)]


def test_a_class_body_counts_as_module_scope() -> None:
    """A class body runs at import, so an import in one starts the app or does
    not. `ast.walk` could not tell; this descent can, and the distinction is
    only trustworthy if it is exercised."""
    found = _imports("class C:\n    import numpy\n")
    assert found == [Imported("numpy", 2, False, False)]


def test_a_guard_is_only_a_guard_around_the_try_body() -> None:
    """The other half of the descent, exercised for the same reason.

    An import in an `except`/`else`/`finally` clause is NOT guarded by that
    `try` -- it runs after the handler has been chosen -- and neither is one
    after the statement. If this were not exercised, `guarded` could be True
    everywhere below a `try` and rule 2 would still pass on the real package.
    """
    source = (
        "def go():\n"
        "    try:\n"
        "        import gi\n"
        "    except ImportError:\n"
        "        import numpy\n"
        "    else:\n"
        "        import scipy\n"
        "    finally:\n"
        "        import torch\n"
        "    import cv2\n"
    )
    by_name = {imp.name: imp.guarded for imp in _imports(source)}
    assert by_name == {
        "gi": True, "numpy": False, "scipy": False, "torch": False, "cv2": False,
    }


def test_the_wheel_declares_no_dependencies() -> None:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    assert data["project"]["dependencies"] == []


def test_the_entry_point_is_the_app_name_and_a_runnable_module() -> None:
    """`get_app_module` -> `ep.module` -> `python -u -m <module>`.

    results 37 B.1, `08-manager-start.txt`: the daemon runs the MODULE, so
    the module named on the right of the colon must be importable and must
    run the app when executed with `-m`. The old app's own entry point is
    `rrrobot = rrrobot.main:RRRobotApp` and this is the same shape.
    """
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    eps = data["project"]["entry-points"]["reachy_mini_apps"]
    assert list(eps) == ["body"], eps
    name, target = next(iter(eps.items()))
    module, _, attr = target.partition(":")
    assert module == "body.main"
    assert attr == "BodyApp"
    # The app name is also the distribution name and the package directory:
    # `_find_app_main_file` looks for `site-packages/<app_name>/main.py` and
    # `uninstall_package` pip-uninstalls by the app name.
    assert name == data["project"]["name"] == PKG.name
    assert (PKG / "main.py").exists()


def test_the_module_runs_the_app_when_executed() -> None:
    """`-m body.main` must reach `main()`, not just import cleanly."""
    text = (PKG / "main.py").read_text(encoding="utf-8")
    assert 'if __name__ == "__main__":' in text
    assert "sys.exit(main())" in text


def test_the_daemons_custom_app_url_probe_finds_nothing_to_break_on() -> None:
    """`_get_custom_app_url_from_file` regexes main.py; it must not half-match.

    The daemon reads the file as TEXT (`local_common_venv`, results 37 B.1)
    and pulls out the first `custom_app_url = "..."`. A stray quoted value
    anywhere in the file would become the app's custom UI url.
    """
    import re

    text = (PKG / "main.py").read_text(encoding="utf-8")
    pattern = r'custom_app_url\s*(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']'
    assert re.search(pattern, text) is None


#: 647: A PROXY NOBODY LISTENS ON. Every HTTP(S) client uv uses honours these,
#: so a build that tried the network would fail at once with "Connection
#: refused" instead of passing on a cache that happened to be fresh.
REFUSED_PROXY = "http://127.0.0.1:9"


def network_refused_env() -> dict[str, str]:
    """This process's env with the network refused to the child (647)."""
    import os

    env = {k: v for k, v in os.environ.items()
           if k.lower() not in ("no_proxy", "uv_offline")}
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                 "http_proxy", "https_proxy", "all_proxy"):
        env[name] = REFUSED_PROXY
    return env


def wheel_build_argv(uv: str, out: str) -> list[str]:
    """The REAL wheel, built in build isolation, from the box's uv cache.

    647: gates638c2 lost this test to a dropped uplink -- the isolated build
    fetched `https://pypi.org/simple/hatchling/` and died on "dns error". A gate
    does not need the internet, so the build is `--offline`: `hatchling` comes
    from the uv cache (`make uv-cache-check` proves it is there in the gate's
    first seconds, `make uv-cache-fill` puts it there). Still build isolation,
    still the real backend: the artefact is the one the robot installs.
    """
    return [uv, "build", "--offline", "--wheel", "--out-dir", out,
            str(REPO / "body")]


def test_647_the_wheel_build_is_offline_and_the_network_is_refused_to_it() -> None:
    """The flag is in the command and the child cannot reach an index.

    SEEN TO FAIL on the pre-647 test, whose argv had no `--offline` and whose
    child inherited this process's network.
    """
    argv = wheel_build_argv("uv", "/out")
    assert argv[:2] == ["uv", "build"] and "--offline" in argv, argv
    assert "--no-build-isolation" not in argv, argv
    env = network_refused_env()
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        assert env[name] == REFUSED_PROXY, name
    assert "NO_PROXY" not in env and "no_proxy" not in env


def test_the_tool_cues_pcm_is_inside_the_BUILT_wheel() -> None:
    """The one packaging claim `sfx_tool_pcm.py` makes, checked on the artefact.

    That module embeds 78 kB of base64 in a `.py` instead of shipping a `.wav`
    beside it, and its whole argument is that a string literal travels and a
    data file does not always travel. The old app's author learned that from a
    deployed wheel with `prompts/default.txt` absent from it and `prompts.py`
    silently falling back to an inline prompt; `body/pyproject.toml` declares
    no package data either, so the same hole is open here.

    So this does not read the source tree, which would prove nothing about
    what the robot installs. It BUILDS the wheel and looks inside it: the
    module is a member, and the base64 the module holds is present in the
    member's bytes, whole. That is the artefact `pip install
    --force-reinstall --no-deps` puts in `/venvs/apps_venv`.

    SEEN TO FAIL by pointing the same assertions at the 0.8.1 wheel, which has
    no `body/shell/sfx_tool_pcm.py` member at all:
    "body-0.8.1-py3-none-any.whl has no body/shell/sfx_tool_pcm.py".
    """
    import shutil
    import subprocess
    import tempfile
    import zipfile

    uv = shutil.which("uv")
    if uv is None:  # pragma: no cover -- gx10-1 and the robot both have it
        pytest.skip("uv is not on PATH, so there is no wheel to look inside")

    from body.shell import sfx_tool_pcm

    member = "body/shell/sfx_tool_pcm.py"
    with tempfile.TemporaryDirectory() as out:
        built = subprocess.run(
            wheel_build_argv(uv, out), env=network_refused_env(),
            capture_output=True, text=True, timeout=300,
        )
        #: ONE LINE, so `--tb=line` (`make test-clock`) carries uv's whole
        #: reason and `tools/network_failure.py` can attribute it (647).
        assert built.returncode == 0, " | ".join(built.stderr.splitlines())
        wheels = sorted(pathlib.Path(out).glob("body-*.whl"))
        assert len(wheels) == 1, wheels
        wheel = wheels[0]
        with zipfile.ZipFile(wheel) as zf:
            names = zf.namelist()
            assert member in names, f"{wheel.name} has no {member}"
            source = zf.read(member).decode("utf-8")

    # The literal itself, not just the module: a wheel carrying the file with
    # the payload stripped or truncated would pass the membership check.
    blob = sfx_tool_pcm.TOOL_SAMPLES_B64
    lines = source.splitlines()
    first = lines.index("TOOL_SAMPLES_B64 = (") + 1
    last = lines.index(")", first)
    stripped = "".join(line.strip().strip('"') for line in lines[first:last])
    assert blob in stripped, (
        f"{member} is in the wheel but the {len(blob)}-character payload is "
        "not whole inside it; the cue would decode to nothing on the robot"
    )
    # And it still decodes there to the five seeks.
    namespace: dict[str, object] = {}
    exec(compile(source, member, "exec"), namespace)  # noqa: S102
    clips = namespace["decode_tool_pcm"]()
    assert tuple(len(c) for c in clips) == sfx_tool_pcm.CLIP_LENGTHS
