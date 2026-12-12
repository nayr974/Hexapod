"""Import smoke tests: the section 4 packages exist, import, and are empty.

One test per Python package in `REWRITE-PLAN.md` section 4. This is the whole
of the suite at task 07 -- it proves the workspace is wired (a single
`uv sync` puts all four on the path) without asserting any behaviour that has
not been designed yet.
"""

from __future__ import annotations

import importlib

import pytest

# The four uv workspace members, with the version each one is AT. console/
# and base/ are not Python packages; see their READMEs.
#
# `body` left 0.0.0 in task 37 Part B.2: it is the first of the four to ship
# anywhere, as a wheel installed into the robot's `/venvs/apps_venv`, and its
# version is what `status.app_version` puts on the wire (contract 3.10) and
# what the wheel file is named for. The other three are still placeholders,
# and this test still says so -- which is the whole of what task 07 wrote it
# to say.
# `body` is the only package with a real version, because it is the only one
# INSTALLED as a wheel rather than run from the tree: the robot reports it on
# GET /status, and that is how a window knows which bytes it is measuring.
# 0.1.0 slice 1 -> 0.2.0 the camera -> 0.2.1 the action-signal pull fix.
# 0.8.5 the accelerometer-corroborated head tap -> 0.8.6 the mute cue
# (2026-10-02). 0.8.6 went red here first, exactly as the line below
# predicts: the bump was made in body/__init__.py and body/pyproject.toml
# and not here. THREE places, and this is the one that notices.
# It went red between Part C and Part E because the bump was made here and
# not there; that is the whole point of pinning it.
#: THE THIRD PLACE THE BODY'S VERSION LIVES, and the one that notices: task 134
#: bumped `body/pyproject.toml` and `body/src/body/__init__.py` and this map went
#: red on the whole-tree gate, in a file the change never touched. `body` is the
#: only package here with a real version because it is the only one that ships as
#: a wheel to another machine -- the other three are imported in place and their
#: 0.0.0 is honest.
VERSIONS = {"brain": "0.0.0", "mind": "0.0.0", "perception": "0.0.0", "body": "0.8.35"}
PACKAGES = list(VERSIONS)


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    module = importlib.import_module(name)
    assert module.__name__ == name
    assert module.__version__ == VERSIONS[name]
    assert module.__doc__ and name in module.__doc__
