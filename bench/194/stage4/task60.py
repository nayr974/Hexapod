"""Stage 4 LOADS task 60's frozen harness. It does not copy it.

`bench/60/gx10-1/` is a byte-frozen control artefact -- its own
`MANIFEST.md`, and `bench/69/gx10-1/manifest.md:5-8` ("Nothing in
`bench/60/gx10-1/` is modified"). Its corpus and hashes are the control for a
comparison across weeks, so stage 4 imports task 60's `suite` and `run`
modules from their frozen location and repairs them FROM THE OUTSIDE. Every
byte on the measurement path -- the keep rule, the counter scrape, the body
construction, the oracles -- is still task 60's own bytes, loaded from disk.
Nothing under `bench/60/` is written.

R1 is installed here. R2 lives in `engine_identity.py` and is wired by
`run_arm.py`.

R1, the fault
-------------
`bench/60/gx10-1/suite.py:62` calls `GatewayConfig.default()`, which task 147
B.2 DELETED: `brain/src/brain/gateway/types.py:86-92`, "**THERE IS
DELIBERATELY NO `default()`.** It existed, it invented loopback :8000 and
:8004, and it was REMOVED rather than made to raise". The suite therefore
raises `AttributeError` on its very first body and the harness does not run
today.

R1, the repair
--------------
`suite.body()` uses exactly one thing from the config -- `GatewayConfig
.default().a` (`suite.py:62`) -- and `_body` reads exactly one field off that,
`served_model_name` (`brain/src/brain/gateway/gateway.py:1232`). `suite.py:63`
then overwrites `result['model']` with `MODEL` regardless. So the config's
content CANNOT reach the wire.

We therefore replace the name `GatewayConfig` **in task 60's `suite` module
namespace only** with a two-field stand-in that spells the tier out. We do
NOT re-add `default()` to `brain.gateway.types.GatewayConfig`: re-opening 147
B.2's hole for every other importer in the process is exactly what 147
removed, and `assert_147_intact()` below is the live control that we did not.

The proof that this changes nothing is `rebuild_bodies.py`: all 90 frozen
bodies rebuild byte-identical against `freeze.json`.
"""

from __future__ import annotations

# bench/194/stage4/ is committed; a stray interpreter run must not
# leave __pycache__ in the tree beside it.
import sys as _sys

_sys.dont_write_bytecode = True

import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path

STAGE4 = Path(__file__).resolve().parent
REPO = STAGE4.parents[2]  # bench/194/stage4 -> bench/194 -> bench -> <repo>
TASK60 = REPO / "bench" / "60" / "gx10-1"

#: Spelled out, because this module has no default for an address either.
#: Both arms of stage 4's bracket serve on this port (R3 in the design doc:
#: the candidate's own argv pins `--port 18300`,
#: `bench/194/stage3/standin_create_c.sh:369`), so `suite.BASE` needs no
#: change and `run_arm.py` asserts the two agree rather than assuming it.
BASE_URL = "http://127.0.0.1:18300"
SERVED_MODEL_NAME = "qwen3.8-flash-next"


class Stage4HarnessError(RuntimeError):
    pass


class _Stage4TierPair:
    """What `suite.py:62` needs, and nothing else.

    Deliberately NOT `brain.gateway.types.GatewayConfig`: this class exists so
    that the only process in which a `default()` factory is reachable is this
    bench process, and only through task 60's `suite` module.
    """

    __slots__ = ("a", "b")

    def __init__(self, a, b):
        self.a = a
        self.b = b

    @classmethod
    def default(cls) -> "_Stage4TierPair":
        from brain.gateway.types import TierConfig

        tier = TierConfig(base_url=BASE_URL, served_model_name=SERVED_MODEL_NAME)
        return cls(tier, tier)


def assert_147_intact() -> None:
    """Live control: task 147 B.2's removal is still in force.

    If this ever passes silently because `default()` came back, R1's shim is
    stale and shadows the real thing -- so it raises instead.
    """
    from brain.gateway.types import GatewayConfig

    if hasattr(GatewayConfig, "default"):
        raise Stage4HarnessError(
            "brain.gateway.types.GatewayConfig.default() EXISTS again. R1's "
            "shim is stale and is now shadowing the real factory inside "
            "suite. Delete the shim in bench/194/stage4/task60.py and re-read "
            "types.py:86-92 before running any arm."
        )


def brain_provenance() -> dict:
    """WHICH `brain` built the bodies, and from which checkout.

    `brain` is an editable install pointed at the LIVE tree
    (`.venv/.../_editable_impl_brain.pth` -> /home/ryan/Repos/Hexapod/brain/src),
    so `_body` comes from the live checkout no matter which worktree this file
    is run from -- and the live checkout is a deployment pointer that was 38
    commits behind origin/main on 2026-10-16. That is the right code to bench
    (it is the code `brain.service` imports) and the wrong thing to leave
    unrecorded, so it is recorded. `run.py:59`'s own `source` field is the
    BENCH revision only; it is not this one.
    """
    import brain

    brain_file = Path(brain.__file__).resolve()
    live_root = None
    for parent in brain_file.parents:
        if (parent / ".git").exists():
            live_root = parent
            break

    def head(path: Path | None) -> str | None:
        if path is None:
            return None
        try:
            return subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=str(path), text=True, timeout=10
            ).strip()
        except Exception as exc:  # recorded, never swallowed into a default
            return f"UNREADABLE: {type(exc).__name__}: {exc}"

    return {
        "brain_module_file": str(brain_file),
        "brain_checkout_root": str(live_root) if live_root else None,
        "brain_checkout_head": head(live_root),
        "bench_worktree_root": str(REPO),
        "bench_worktree_head": head(REPO),
        "note": (
            "brain (and therefore _body) is imported from the checkout named "
            "by brain_checkout_root; the bench code is read from "
            "bench_worktree_root. When the two HEADs differ, both are true "
            "and neither alone describes what ran."
        ),
    }


def task60_hashes() -> dict:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(TASK60.glob("*.py")) + sorted(TASK60.glob("*.json"))
    }


def stage4_hashes() -> dict:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(STAGE4.iterdir())
        if p.is_file()
    }


_LOADED: tuple | None = None


def load(with_run: bool = True):
    """Import task 60's `suite` (and `run`) with R1 installed.

    Order matters: `run.py:5` does `from suite import BASE, body, ...`, so the
    shim must be on `suite` before `run` is imported.
    """
    global _LOADED
    if _LOADED is not None:
        return _LOADED

    if not TASK60.is_dir():
        raise Stage4HarnessError(f"task 60's frozen harness is absent: {TASK60}")
    if str(TASK60) not in sys.path:
        sys.path.insert(0, str(TASK60))

    assert_147_intact()
    suite = importlib.import_module("suite")

    if hasattr(suite.GatewayConfig, "default"):
        raise Stage4HarnessError(
            "suite.GatewayConfig already has default(); R1 is stale (see "
            "assert_147_intact)."
        )
    suite.GatewayConfig = _Stage4TierPair  # R1

    run = importlib.import_module("run") if with_run else None
    if run is not None and run.BASE != BASE_URL:
        raise Stage4HarnessError(
            f"task 60's suite.BASE is {run.BASE!r} but stage 4 expects "
            f"{BASE_URL!r}: do not guess which one the arm used."
        )
    _LOADED = (suite, run)
    return _LOADED


def frozen_fixture(suite) -> dict:
    """Task 60's fixture, with task 60's own integrity assertion (`run.py:55`)."""
    fixture = json.loads((TASK60 / "fixture.json").read_text())
    recomputed = suite.sha({k: v for k, v in fixture.items() if k != "sha256"})
    if recomputed != fixture["sha256"]:
        raise Stage4HarnessError(
            f"fixture integrity: recomputed {recomputed} != stored {fixture['sha256']}"
        )
    return fixture
