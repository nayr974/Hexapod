"""No test reads the live state dir: the guard, its census, and the red case.

Land 664 on gx10-1: 633's and 687's derived-golden tests went red there and
green on gx10-2, because `load_bootstrap` prefers `<state>/prompts/SOUL.md`
and gx10-1 carries Ryan's live override at `~/.local/state/hexapod/prompts/`.
The third time (273 pinned `test_context`, 476 pinned 436). The guard is
`tests/rules/live_state.py`; this file is what keeps it on.

Two layers. The production one is `bootstrap.override_root`: under
`camera_heal.under_test()` (662d's gate) it never answers inside the live
state dir. The test-side one is the helper's pin and wrapper, each module's
import of which the census holds. Each arm is red on the tree before it: the
census found 79 modules without the guard, and with a fake override in the
test's own `HOME` the unpinned assembler sealed the fake soul.
"""

from __future__ import annotations

import pathlib
import re
import shutil

import pytest
from brain.context import bootstrap
from brain.context.assembly import ContextAssembler

from tests.rules import live_state
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
FIXTURE_SOUL = "# Soul\n\nA fixture soul, owned by the live-state guard's test.\n"
LIVE_SOUL = "# Soul\n\nA LIVE override that no test may read.\n"

#: A module that names any of these assembles a prompt or resolves the
#: override, and so reads `<state>/prompts` unless the state dir is pinned.
#: `Brain(` is here because `Brain.start()` builds the `ContextAssembler`.
ASSEMBLES = re.compile(
    r"ContextAssembler\(|load_bootstrap\(|\bBrain\(|soulmod\.|"
    r"soul\.(describe|write_override|override_path)\(|override_root\(")
GUARD_IMPORT = "from tests.rules.live_state import no_live_state_dir"


def _counter(text: str) -> int:
    return len(text.split())


def _fixture_prompts(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "prompts"
    shutil.copytree(REPO / "prompts", root)
    (root / "SOUL.md").write_text(FIXTURE_SOUL, "utf-8")
    return root


@pytest.fixture
def live_home(tmp_path, monkeypatch) -> pathlib.Path:
    """gx10-1, simulated: a `HOME` of the test's own holding a live SOUL
    override where the loader's default looks. The real `~` is never touched."""
    home = tmp_path / "home"
    over = home / ".local" / "state" / "hexapod" / "prompts"
    over.mkdir(parents=True)
    (over / "SOUL.md").write_text(LIVE_SOUL, "utf-8")
    monkeypatch.setenv("HOME", str(home))
    return home


def test_every_module_that_assembles_a_prompt_imports_the_guard():
    tests = REPO / "tests"
    missing = []
    for path in sorted(tests.rglob("test_*.py")):
        text = path.read_text("utf-8")
        if ASSEMBLES.search(text) and GUARD_IMPORT not in text:
            missing.append(str(path.relative_to(REPO)))
    assert missing == [], (
        "these modules assemble a prompt (or resolve the soul override) and do "
        "not pin the state dir, so on a box with a live override they read it: "
        f"add `{GUARD_IMPORT}  # noqa: F401`:\n" + "\n".join(missing))


def test_with_a_live_override_in_home_the_prompt_is_the_fixtures(live_home, tmp_path):
    asm = ContextAssembler(_fixture_prompts(tmp_path), count_tokens=_counter, block=1600)
    assert "A fixture soul, owned by the live-state guard's test." in asm.bootstrap_prefix
    assert "A LIVE override" not in asm.bootstrap_prefix
    soul = {f.name: f for f in asm.files}["SOUL"]
    assert soul.source == "tree"
    resolved = bootstrap.override_root()
    assert resolved.is_relative_to(tmp_path) and not resolved.is_relative_to(live_home)


def _unpinned(monkeypatch) -> None:
    """Undo both of the helper's patches: the production `override_root` at
    the production `STATE_DIR`, which is what a module without the guard ran."""
    monkeypatch.setattr(bootstrap, "STATE_DIR", live_state.LIVE_SPELLING)
    monkeypatch.setattr(bootstrap, "override_root", live_state.REAL_OVERRIDE_ROOT)


def test_under_test_the_production_root_is_never_the_live_one(live_home, tmp_path,
                                                              monkeypatch):
    """THE PRODUCTION GUARD (662d's way, `camera_heal.under_test`). With the
    helper's patches undone and a fake live override where the loader's
    default looks, the assembler still seals the tree copy: under a test run
    `override_root` answers `UNDER_TEST_ROOT`, which does not exist. Red on
    ca8b7b50c, where this sealed the fake live soul (the gx10-1 failure)."""
    _unpinned(monkeypatch)
    asm = ContextAssembler(_fixture_prompts(tmp_path), count_tokens=_counter, block=1600)
    assert "A LIVE override" not in asm.bootstrap_prefix
    assert "A fixture soul, owned by the live-state guard's test." in asm.bootstrap_prefix
    assert {f.name: f for f in asm.files}["SOUL"].source == "tree"
    assert bootstrap.override_root() == bootstrap.UNDER_TEST_ROOT
    assert not bootstrap.UNDER_TEST_ROOT.exists()
    #: AND THE PASSWD HOME, so moving `HOME` (as `live_home` does) is not a
    #: way past it: the passwd home's state dir, named explicitly, is refused
    #: too (read from passwd, so it holds even when the run's own HOME moved).
    import os
    import pwd

    real = pathlib.Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local/state/hexapod"
    assert live_state.REAL_OVERRIDE_ROOT(real) == bootstrap.UNDER_TEST_ROOT
    #: A state dir outside the live one is untouched (the tests' own roots).
    assert live_state.REAL_OVERRIDE_ROOT(tmp_path / "s") == tmp_path / "s" / "prompts"


def test_off_test_the_live_path_is_resolved_as_before(live_home, tmp_path, monkeypatch):
    """PRODUCTION IS UNCHANGED. `under_test()` False (simulated the way
    `test_perception_ingest` simulates its own gate): the same build resolves
    the real default path and seals the live override, as the brain on gx10-1
    does. This is also the hazard, reproduced: without the production guard
    and without the helper's pin, a test reads the box's own soul."""
    from brain.body import camera_heal

    monkeypatch.setattr(camera_heal, "under_test", lambda: False)
    _unpinned(monkeypatch)
    expect = pathlib.Path("~/.local/state/hexapod").expanduser() / "prompts"
    assert bootstrap.override_root() == expect
    assert expect.is_relative_to(live_home)
    asm = ContextAssembler(_fixture_prompts(tmp_path), count_tokens=_counter, block=1600)
    assert "A LIVE override that no test may read." in asm.bootstrap_prefix
    assert "A fixture soul" not in asm.bootstrap_prefix
    assert {f.name: f for f in asm.files}["SOUL"].source == "override"


def test_the_helper_guard_refuses_the_live_state_dir(live_home, tmp_path, monkeypatch):
    """The test-side layer, with the production gate simulated off: undo the
    pin and keep the wrapper, and the assembler FAILS rather than read it."""
    from brain.body import camera_heal

    monkeypatch.setattr(camera_heal, "under_test", lambda: False)
    monkeypatch.setattr(bootstrap, "STATE_DIR", live_state.LIVE_SPELLING)
    with pytest.raises(AssertionError, match=live_state.REFUSAL):
        ContextAssembler(_fixture_prompts(tmp_path), count_tokens=_counter, block=1600)
    with pytest.raises(AssertionError, match=live_state.REFUSAL):
        bootstrap.override_root(live_state.LIVE_STATE_DIR)
