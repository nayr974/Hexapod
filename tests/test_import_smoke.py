"""Import smoke tests: the section 4 packages exist, import, and are empty.

One test per Python package in `REWRITE-PLAN.md` section 4. This is the whole
of the suite at task 07 -- it proves the workspace is wired (a single
`uv sync` puts all four on the path) without asserting any behaviour that has
not been designed yet.
"""

from __future__ import annotations

import importlib

import pytest

# The four uv workspace members. console/ and base/ are not Python packages;
# see their READMEs.
PACKAGES = ["brain", "mind", "perception", "body"]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    module = importlib.import_module(name)
    assert module.__name__ == name
    assert module.__version__ == "0.0.0"
    assert module.__doc__ and name in module.__doc__
