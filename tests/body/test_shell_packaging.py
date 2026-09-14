"""The wheel's two promises: stdlib only, and the daemon can start it.

Both are checked here rather than discovered on the robot, because the robot
is where neither can be fixed cheaply: a wheel installed with `--no-deps`
that imports something apps_venv does not have is an ImportError at start,
`monitor_process` marks ERROR, the robot lock is released, and nothing
restarts the app (results 37 B.1.5).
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


def _imports(path: pathlib.Path) -> list[tuple[str, int]]:
    """Every top-level module name this file imports, with its line."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((alias.name.split(".")[0], node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative: inside this package by construction
                continue
            if node.module:
                found.append((node.module.split(".")[0], node.lineno))
    return found


def test_the_package_has_sources_to_check() -> None:
    """A walk over an empty list passes every rule it is given (task 35 R2/R4)."""
    assert len(SOURCES) >= 9, [p.name for p in SOURCES]


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: str(p.relative_to(PKG)))
def test_every_import_is_the_standard_library(path: pathlib.Path) -> None:
    allowed = set(sys.stdlib_module_names) | {"body"}
    offenders = [(name, line) for name, line in _imports(path) if name not in allowed]
    assert not offenders, f"{path.relative_to(REPO)} imports non-stdlib {offenders}"


def test_the_checker_can_see_a_violation() -> None:
    """Seen to fail: the same walk over a file that DOES import a third party."""
    source = "import numpy\nfrom websockets import connect\n"
    tree = ast.parse(source)
    names = {n.names[0].name for n in ast.walk(tree) if isinstance(n, ast.Import)}
    names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    allowed = set(sys.stdlib_module_names) | {"body"}
    assert names - allowed == {"numpy", "websockets"}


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
