"""The wheel's promises: nothing at import, one name in one function, startable.

Checked here rather than discovered on the robot, because the robot is where
none of it can be fixed cheaply: a wheel installed with `--no-deps` that
imports something apps_venv does not have is an ImportError at start,
`monitor_process` marks ERROR, the robot lock is released, and nothing
restarts the app (results 37 B.1.5).

WHY THE STDLIB CHECK IS NOW TWO CHECKS AND NOT ONE

  Slice 1's rule was "every import in every file is stdlib", walked with
  `ast.walk`, which sees imports inside functions too. Slice 2's camera needs
  GStreamer, and GStreamer reaches Python through `gi`. The rule is narrowed
  rather than deleted, into the pair that is strictly stronger than the one
  sentence it replaces:

    1. Every import at MODULE SCOPE in every file is stdlib. That is the
       promise the daemon's start actually depends on -- `-m body.main`
       executes every module-scope import before anything else, so this is
       what decides whether the app starts at all. Unchanged in strength;
       now explicit about scope, where before the scope was implied by the
       walker.
    2. `gi` is the ONLY non-stdlib name anywhere in the package, it appears
       only in `shell/camera.py`, and only inside a function body. That is a
       narrower statement than "no third-party imports": it names the
       module, the name and the scope, so a second one -- or the same one at
       module scope, or in another file -- fails.

  Why `gi` is allowed at all, and why `dependencies = []` still stands:
  `gi` is already installed in the robot's `/venvs/apps_venv` (GStreamer
  1.26.2), the wheel goes in with `pip install --no-deps` (results 37 B.1.5:
  the SD card is 91 % full with 1.3 G free), so a declared dependency would
  not be installed anyway, and `gi` is NOT in gx10-1's `.venv` -- where every
  test in this repo runs, on a box with no camera. The shell must therefore
  start, serve `/status` and `/healthz` and run its brain link with no `gi`
  present at all, which is exactly what rule 2's "inside a function body"
  buys. `test_the_wheel_declares_no_dependencies` is unchanged and still
  passes.
"""

from __future__ import annotations

import ast
import pathlib
import sys
import tomllib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
PKG = REPO / "body" / "src" / "body"
PYPROJECT = REPO / "body" / "pyproject.toml"

#: Everything under `body/` ships in the wheel.
SOURCES = sorted(PKG.rglob("*.py"))


#: The one exception, named in all three of its parts. Read by both checks
#: and by nothing else, so the allowance cannot widen by accident.
GI = "gi"
GI_MODULE = "shell/camera.py"

ALLOWED = set(sys.stdlib_module_names) | {"body"}


def _imports(source: str, filename: str = "<test>") -> list[tuple[str, int, bool]]:
    """`(top-level name, line, is it inside a function)` for every import.

    `ast.walk` cannot answer the third question -- it flattens the tree -- so
    this descends explicitly and carries the scope down. A class body is NOT
    a function: it runs at import time, so an import there is a module-scope
    import for the purpose that matters (whether `-m body.main` can start).
    """
    found: list[tuple[str, int, bool]] = []

    def visit(node: ast.AST, in_function: bool) -> None:
        for child in ast.iter_child_nodes(node):
            inside = in_function or isinstance(
                child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
            )
            if isinstance(child, ast.Import):
                for alias in child.names:
                    found.append((alias.name.split(".")[0], child.lineno, in_function))
            elif isinstance(child, ast.ImportFrom):
                # relative: inside this package by construction
                if not child.level and child.module:
                    found.append((child.module.split(".")[0], child.lineno, in_function))
            visit(child, inside)

    visit(ast.parse(source, filename=filename), False)
    return found


def _imports_of(path: pathlib.Path) -> list[tuple[str, int, bool]]:
    return _imports(path.read_text(encoding="utf-8"), str(path))


def test_the_package_has_sources_to_check() -> None:
    """A walk over an empty list passes every rule it is given (task 35 R2/R4)."""
    assert len(SOURCES) >= 9, [p.name for p in SOURCES]


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: str(p.relative_to(PKG)))
def test_every_module_scope_import_is_the_standard_library(path: pathlib.Path) -> None:
    """Rule 1. What `-m body.main` executes before anything else runs."""
    offenders = [
        (name, line)
        for name, line, in_function in _imports_of(path)
        if not in_function and name not in ALLOWED
    ]
    assert not offenders, (
        f"{path.relative_to(REPO)} imports non-stdlib {offenders} at MODULE SCOPE. "
        "apps_venv installs this wheel --no-deps, so it would be an ImportError "
        "at app start."
    )


def test_the_only_non_stdlib_name_is_gi_inside_a_function_in_the_camera_module() -> None:
    """Rule 2: the name, the module and the scope, all three.

    Stated as one SET of (module, name, scope) triples so that a second
    non-stdlib name, the same name in a second file, or the same name at
    module scope in the right file all read as the same failure -- the
    allowance widening. A set and not a list because `shell/camera.py`
    legitimately names `gi` twice on adjacent lines (`import gi`, then
    `from gi.repository import Gst`), and how many times the one allowed name
    appears in the one allowed place is not what this rule is about.
    """
    found = sorted(
        {
            (str(path.relative_to(PKG)), name, in_function)
            for path in SOURCES
            for name, _line, in_function in _imports_of(path)
            if name not in ALLOWED
        }
    )
    assert found == [(GI_MODULE, GI, True)], found


def test_the_two_checks_are_seen_to_fail() -> None:
    """Each new assertion run once against input that MUST fail it.

    Four inputs, because the pair makes four distinct promises and a check
    that only fails one way is half a check:

      a. a third-party import at module scope        -> rule 1 fails
      b. `gi` at module scope in the camera module   -> rule 1 fails
      c. `gi` inside a function in ANOTHER module    -> rule 2 fails
      d. a SECOND non-stdlib name inside a function  -> rule 2 fails

    And the negative control: the real `shell/camera.py` passes both.
    """
    module_scope = [
        (n, ln) for n, ln, inside in _imports("import numpy\nfrom websockets import connect\n")
        if not inside and n not in ALLOWED
    ]
    assert module_scope == [("numpy", 1), ("websockets", 2)]  # (a)

    gi_at_module_scope = [
        (n, ln) for n, ln, inside in _imports("import gi\n\ndef load():\n    return gi\n")
        if not inside and n not in ALLOWED
    ]
    assert gi_at_module_scope == [("gi", 1)]  # (b)

    # (c) and (d) are rule 2's shape: the triple, gathered the way the real
    # check gathers it, over sources that must not satisfy it.
    elsewhere = [
        (n, inside) for n, _, inside in _imports("def go():\n    import gi\n    return gi\n")
        if n not in ALLOWED
    ]
    assert elsewhere == [("gi", True)]
    assert [("link.py", n, s) for n, s in elsewhere] != [(GI_MODULE, GI, True)]

    two_names = [
        (n, inside)
        for n, _, inside in _imports("def go():\n    import gi\n    import numpy\n")
        if n not in ALLOWED
    ]
    assert two_names == [("gi", True), ("numpy", True)]
    assert [(GI_MODULE, n, s) for n, s in two_names] != [(GI_MODULE, GI, True)]

    # The negative control: the module the allowance is FOR passes both rules.
    camera = _imports_of(PKG / "shell" / "camera.py")
    assert sorted({(n, s) for n, _, s in camera if n not in ALLOWED}) == [(GI, True)]
    assert [(n, ln) for n, ln, inside in camera if not inside and n not in ALLOWED] == []


def test_a_class_body_counts_as_module_scope() -> None:
    """A class body runs at import, so an import in one starts the app or does
    not. `ast.walk` could not tell; this descent can, and the distinction is
    only trustworthy if it is exercised."""
    found = _imports("class C:\n    import numpy\n")
    assert found == [("numpy", 2, False)]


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
