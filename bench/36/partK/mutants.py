"""Task 36 Part K: mutate `brain.app` in memory, so every new assertion in
tests/rules/test_brain_started_row.py is seen to fail against code that must
fail it.

A pytest plugin, not an edit. `pytest_configure` runs BEFORE the test module
is imported, so the module's own `from brain.app import ...` binds the
mutant -- and `start_rows` looks its helpers up as module globals, so the
mutation reaches both the unit under test and its callers.

MUTATING IN MEMORY RATHER THAN IN THE TREE IS DELIBERATE. Task 36 E.2 mutated
scratchpad COPIES and the box-dependent tests silently skipped, so a mutant
showed zero failures; mutating the tree instead fixed that, but the brain's
unit runs `uv run brain` from this working tree, so a mutated app.py on disk
is one restart away from being published. This gets E.2's property -- the
tests run against the real tree, with the real paths -- without ever putting
wrong bytes where a restart could pick them up.

    PYTHONPATH=bench/36/partK MUTANT=<name> \\
      uv run --no-sync pytest tests/rules/test_brain_started_row.py -p mutants
"""

from __future__ import annotations

import os
import pathlib

import brain.app as A

_REAL = {
    name: getattr(A, name) for name in (
        "compare_lock_to_engine", "lock_tier_a", "hf_repo_and_snapshot",
        "tree_provenance", "engine_identity", "start_rows",
    )
}


def _m_repo_only(lock, engine):
    """Drop the snapshot from the comparison: repo equality only."""
    out = _REAL["compare_lock_to_engine"](lock, engine)
    if out["agrees"] is not None:
        out["agrees"] = lock.get("repo") == engine.get("repo")
    return out


def _m_unknown_is_disagreement(lock, engine):
    """Make `None` collapse into `False` -- E.2's `?` merging with a known."""
    out = _REAL["compare_lock_to_engine"](lock, engine)
    if out["agrees"] is None:
        out["agrees"] = False
    return out


def _m_never_warn(**kwargs):
    """The row is written but the disagreement is swallowed."""
    return _REAL["start_rows"](**kwargs)[:1]


def _m_always_warn(**kwargs):
    rows = _REAL["start_rows"](**kwargs)
    if len(rows) == 1:
        rows.append({"event": A.MODELS_LOCK_DISAGREE_EVENT, "severity": "warning",
                     "reason": "mutant", "lock_repo": None, "engine_repo": None,
                     "engine_id": None, "engine_root": None})
    return rows


def _m_label_prefix(lock_path, label=A.MODELS_LOCK_TIER_A_LABEL):
    """Match the label as a prefix, the way check-models.sh --label does."""
    text = ""
    try:
        text = lock_path.read_text()
    except Exception:
        return _REAL["lock_tier_a"](lock_path, label)
    kept = [ln for ln in text.splitlines()
            if ln and not ln.startswith("#") and len(ln.split("\t")) >= 5
            and ln.split("\t")[4].startswith(label)]
    # A temp file, never beside the lock: a mutant must not litter deploy/.
    import tempfile
    patched = pathlib.Path(tempfile.mkdtemp(prefix="mutant-lock-")) / "models.lock"
    patched.write_text("\n".join(
        ln.split("\t")[0] + "\t-\t0\treq\t" + label + "\tx\t-" for ln in kept) + "\n")
    return _REAL["lock_tier_a"](patched, label)


def _m_root_is_the_key(root):
    """Compare the raw root string instead of (repo, snapshot)."""
    return (str(root) if root else None), None


def _m_tree_verified_true(repo_root, **kw):
    """`tree_verified` stops being "false always"."""
    out = _REAL["tree_provenance"](repo_root, **kw)
    out["tree_verified"] = True
    return out


def _m_row_verified_when_clean(**kwargs):
    """The row infers cleanliness from `git status`, which is the exact
    inference K.1 refuses: the status is read AFTER the import."""
    rows = _REAL["start_rows"](**kwargs)
    rows[0]["tree_verified"] = rows[0]["tree_dirty"] is False
    return rows


def _m_no_commit_source(**kwargs):
    """The row records a commit and stops saying where it came from."""
    rows = _REAL["start_rows"](**kwargs)
    rows[0]["commit_source"] = "git"
    return rows


def _m_engine_always_answers(base_url, **kw):
    out = _REAL["engine_identity"](base_url, **kw)
    if not out["reachable"]:
        out.update(reachable=True, error=None, id="tier-a", root="assumed")
    return out


MUTANTS = {
    "repo-only": ("compare_lock_to_engine", _m_repo_only),
    "unknown-is-disagreement": ("compare_lock_to_engine", _m_unknown_is_disagreement),
    "never-warn": ("start_rows", _m_never_warn),
    "always-warn": ("start_rows", _m_always_warn),
    "label-prefix": ("lock_tier_a", _m_label_prefix),
    "root-is-the-key": ("hf_repo_and_snapshot", _m_root_is_the_key),
    "tree-verified-true": ("tree_provenance", _m_tree_verified_true),
    "row-verified-when-clean": ("start_rows", _m_row_verified_when_clean),
    "no-commit-source": ("start_rows", _m_no_commit_source),
    "engine-always-answers": ("engine_identity", _m_engine_always_answers),
}


def pytest_configure(config):
    name = os.environ.get("MUTANT")
    if not name:
        return
    target, fn = MUTANTS[name]
    setattr(A, target, fn)
