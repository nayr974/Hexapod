"""No test reads the live state directory: the prompt override, pinned to tmp.

**THE FAULT.** `brain.context.bootstrap.load_bootstrap` prefers
`<state>/prompts/<NAME>.md` over the tree's `prompts/<NAME>.md` (task 257), and
`<state>` defaults to `~/.local/state/hexapod` -- resolved from `HOME` at call
time, so from whatever box the suite runs on. `ContextAssembler` calls it with
no `state_dir`, and so does `Brain.start()`. gx10-1 carries Ryan's live
`SOUL.md` override there and gx10-2 carries none, so a test that assembled a
prompt on its own fixture soul read the REAL one on gx10-1 instead: 633's and
687's derived-golden tests went red there (land 664) and green here. 436 hit
the same file in 476 and pinned it in that one test; this is the one place
every such module now gets it from.

**THE GUARD (`no_live_state_dir`).** Imported into a test module, it is
autouse for that module and does two things for every test in it:

* points `bootstrap.STATE_DIR` at the test's own `tmp_path`, so the default
  override root -- the ONLY spelling of it, `bootstrap.override_root` -- is
  under tmp;
* wraps `override_root` so a resolution that lands under the live state dir
  (the real `HOME`'s, read when this module is imported, or the current
  `HOME`'s) FAILS the test rather than reading it. An explicit `state_dir`
  still passes through, so `test_console_soul`'s own roots work unchanged.

**WHY A HELPER AND NOT `tests/conftest.py`.** An autouse fixture there would
cover every test without an import, but `tests/conftest.py` is shared test
infrastructure and makes a span FULL (`tools/receipt_mode.py`). So each module
that assembles a prompt imports this fixture, and
`test_no_test_reads_the_live_state_dir.py` holds the census: a module
that names an assembling call and does not import the guard is red.
"""

from __future__ import annotations

import os
import pathlib

import pytest
from brain.context import bootstrap as _bootstrap

#: The live state dir AS THE REAL HOME SPELLS IT, read once at import -- before
#: any test can monkeypatch `HOME` -- so a test that points `HOME` somewhere
#: else cannot also hide the real directory from the guard.
LIVE_SPELLING = _bootstrap.STATE_DIR
LIVE_STATE_DIR = pathlib.Path(LIVE_SPELLING).expanduser().resolve()

#: What the guard's message says, so the census and the red test can match it.
REFUSAL = "the live state dir was resolved under test"

#: The unwrapped function, for the red test's "the hazard is real" leg.
REAL_OVERRIDE_ROOT = _bootstrap.override_root


def _live_dirs() -> list[pathlib.Path]:
    """The real HOME's state dir and the current HOME's: both are live to a
    loader that expands `~` at call time."""
    return [LIVE_STATE_DIR, pathlib.Path(os.path.expanduser(LIVE_SPELLING)).resolve()]


def _under(path: pathlib.Path, root: pathlib.Path) -> bool:
    try:
        path.resolve().relative_to(root)
    except ValueError:
        return False
    return True


def pin_state_dir(monkeypatch: pytest.MonkeyPatch, root: pathlib.Path) -> pathlib.Path:
    """Point the loader's state dir at `root` and arm the guard. Returns the
    state dir, so a test can write an override of its own under it."""
    state = pathlib.Path(root) / "hexapod-state"
    monkeypatch.setattr(_bootstrap, "STATE_DIR", str(state))

    def guarded(state_dir=None):
        out = REAL_OVERRIDE_ROOT(state_dir)
        for live in _live_dirs():
            if _under(out, live):
                raise AssertionError(
                    f"{REFUSAL}: {out} is under {live}. Pin the state dir to "
                    "tmp (tests/rules/live_state.py) -- a test that reads it "
                    "reads the box's own prompt overrides.")
        return out

    monkeypatch.setattr(_bootstrap, "override_root", guarded)
    return state


@pytest.fixture(autouse=True)
def no_live_state_dir(monkeypatch, tmp_path) -> pathlib.Path:
    """Autouse in every module that imports it: see the module docstring."""
    return pin_state_dir(monkeypatch, tmp_path)
