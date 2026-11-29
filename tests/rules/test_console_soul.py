"""TASK 257: `SOUL.md` read and written through the console, by Ryan's hand.

His ask, verbatim: *"I'd like to see and be able to edit the soul.md file
through the console"*.

**THE WRITE GOES OUTSIDE THE WORKTREE**, because the live tree on gx10-1
takes commits by `git pull` alone and a console write into `prompts/` would
dirty it and break every publish after. And **the model still has no path to
either copy**: the one writer added here is behind the console's bearer
token, which is a hand and not a model, which is what section 7.1 allows.
"""

from __future__ import annotations

import pathlib

import pytest
from brain.console import soul as soulmod
from brain.context import bootstrap as bootstrapmod

from tests.rules.live_state import no_live_state_dir  # noqa: F401


@pytest.fixture
def roots(tmp_path):
    """A tree copy and an empty state dir, BOTH under `tmp_path`.

    The real override root is `~/.local/state/hexapod/prompts`, and a test
    that wrote there would edit the operator's own robot -- the shape of
    this evening's nine stray refs, pointed at a file instead of a remote.
    """
    tree = tmp_path / "prompts"
    tree.mkdir()
    (tree / "SOUL.md").write_text("the tracked snapshot\n", encoding="utf-8")
    (tree / "AGENTS.md").write_text("agents\n", encoding="utf-8")
    return tree, tmp_path / "state"


# --------------------------------------------------------------- step 1


def test_THE_OVERRIDE_IS_PREFERRED_WHEN_PRESENT_AND_IGNORED_WHEN_ABSENT(roots):
    tree, state = roots

    files = {f.name: f for f in bootstrapmod.load_bootstrap(tree, state_dir=state)}
    assert files["SOUL"].source == "tree"
    assert files["SOUL"].text.strip() == "the tracked snapshot"

    over = bootstrapmod.override_root(state)
    over.mkdir(parents=True)
    (over / "SOUL.md").write_text("Ryan's own words\n", encoding="utf-8")

    files = {f.name: f for f in bootstrapmod.load_bootstrap(tree, state_dir=state)}
    assert files["SOUL"].source == "override"
    assert files["SOUL"].text.strip() == "Ryan's own words"
    #: PER FILE, not per directory: an override for one identity file leaves
    #: the others on the tree copy.
    assert files["AGENTS"].source == "tree"


def test_AN_UNREADABLE_OVERRIDE_FALLS_BACK_AND_NEVER_DELETES_THE_FILE(roots):
    """**THE IDENTITY FILES ARE WHAT THE ROBOT IS.** A directory where the
    file should be is unreadable; the brain must come up on the tree copy
    rather than boot without a soul."""
    tree, state = roots
    over = bootstrapmod.override_root(state)
    over.mkdir(parents=True)
    (over / "SOUL.md").mkdir()

    files = {f.name: f for f in bootstrapmod.load_bootstrap(tree, state_dir=state)}
    assert files["SOUL"].source == "tree"
    assert files["SOUL"].text.strip() == "the tracked snapshot"


def test_THE_SHA_IS_OF_WHAT_WAS_LOADED_AND_NOT_OF_THE_FILE(roots):
    """They differ the moment `max_total` truncates, and the digest has to
    describe the text that reached the prefix -- that is what a reader
    comparing a running brain against a file on disk is asking about."""
    tree, state = roots
    #: `AGENTS` precedes `SOUL` in ORDER and takes its 7 characters first,
    #: so a budget of 10 leaves 3 for SOUL -- which is the truncation this
    #: arm needs and a reminder that the budget is shared across the files
    #: in order, not granted per file.
    files = {f.name: f for f in bootstrapmod.load_bootstrap(
        tree, state_dir=state, max_total=10)}

    soul = files["SOUL"]
    assert soul.bytes == len(soul.text.encode("utf-8")) == 3
    assert soul.bytes < (tree / "SOUL.md").stat().st_size


# --------------------------------------------------------------- step 2


def test_THE_GET_SEPARATES_WHAT_IS_RUNNING_FROM_WHAT_IS_ON_DISK(roots):
    """**THREE THINGS THAT CAN DISAGREE, AND THAT IS THE POINT.**

    `restart_required` is the state an edit leaves until a gated restart,
    and the one Ryan would otherwise have to infer.
    """
    tree, state = roots
    loaded = bootstrapmod.load_bootstrap(tree, state_dir=state)

    got = soulmod.describe(loaded, tree, state)
    assert got["source"] == "tree"
    assert got["text"].strip() == "the tracked snapshot"
    assert got["override"]["exists"] is False
    assert got["tree"]["exists"] is True
    assert got["restart_required"] is False

    #: An edit lands on disk and the RUNNING brain has not moved.
    soulmod.write_override("a new soul\n", state)
    got = soulmod.describe(loaded, tree, state)
    assert got["source"] == "tree", "the running brain still has the old one"
    assert got["override"]["exists"] is True
    assert got["restart_required"] is True, "the edit is pending a restart"

    #: And after a restart the two agree again.
    loaded = bootstrapmod.load_bootstrap(tree, state_dir=state)
    got = soulmod.describe(loaded, tree, state)
    assert got["source"] == "override" and got["restart_required"] is False


def test_RESTART_REQUIRED_COMPARES_AGAINST_WHAT_IS_LOADED_NOT_THE_TREE(roots):
    """An override identical to the RUNNING text needs no restart even
    though it differs from the tree copy."""
    tree, state = roots
    soulmod.write_override("identical\n", state)
    loaded = bootstrapmod.load_bootstrap(tree, state_dir=state)

    got = soulmod.describe(loaded, tree, state)
    assert got["source"] == "override"
    assert got["tree"]["sha256"] != got["sha256"], "it differs from the tree"
    assert got["restart_required"] is False, "but not from what is running"


# --------------------------------------------------------------- step 3


def test_THE_WRITE_IS_ATOMIC_AND_LEAVES_NO_TEMP_BEHIND(roots):
    _, state = roots
    soulmod.write_override("first\n", state)
    soulmod.write_override("second\n", state)

    over = bootstrapmod.override_root(state)
    assert (over / "SOUL.md").read_text() == "second\n"
    assert [p.name for p in over.iterdir() if p.name.startswith(".")] == []


def test_THE_PREVIOUS_OVERRIDE_IS_KEPT_AND_NOTHING_HERE_DELETES_ONE(roots):
    """Every state the file has been in is recoverable by a hand, and none
    of it by a model. The route has no delete; the way back is a PUT."""
    _, state = roots
    soulmod.write_override("first\n", state)
    result = soulmod.write_override("second\n", state)

    over = bootstrapmod.override_root(state)
    kept = [p for p in over.iterdir() if p.name.startswith("SOUL.2")]
    assert len(kept) == 1 and kept[0].name == result["kept"]
    assert kept[0].read_text() == "first\n"
    assert not hasattr(soulmod, "delete_override")


def test_A_BYTE_IDENTICAL_BODY_IS_A_NO_OP_AND_SPENDS_NOTHING(roots):
    """A console that re-saves an untouched editor has asked for nothing;
    writing would spend a kept copy and a ledger row on it."""
    _, state = roots
    soulmod.write_override("same\n", state)
    before = sorted(p.name for p in bootstrapmod.override_root(state).iterdir())

    result = soulmod.write_override("same\n", state)

    assert result["written"] is False and result["kept"] is None
    assert sorted(p.name for p in bootstrapmod.override_root(state).iterdir()) == before


def test_THE_SIZE_BOUND_REFUSES_RATHER_THAN_LETTING_IT_TRUNCATE(roots):
    """**THE PREFIX PAYS PER TURN.** And the bound exists to keep him out of
    `MAX_TOTAL_CHARS`, which would silently TRUNCATE the file instead."""
    _, state = roots
    with pytest.raises(soulmod.SoulWriteError) as caught:
        soulmod.write_override("x" * (soulmod.MAX_BYTES + 1), state)

    assert caught.value.status == 413
    assert soulmod.MAX_BYTES < bootstrapmod.MAX_TOTAL_CHARS
    assert not (bootstrapmod.override_root(state) / "SOUL.md").exists()


def test_AN_EMPTY_SOUL_IS_REFUSED(roots):
    _, state = roots
    with pytest.raises(soulmod.SoulWriteError) as caught:
        soulmod.write_override("   \n", state)
    assert caught.value.status == 422


# --------------------------------------------------------------- step 5


def test_NO_MODEL_REACHABLE_WRITER_NAMES_EITHER_COPY():
    """**184's PIN, EXTENDED TO THE OVERRIDE PATH.**

    184 counted 26 filesystem-write primitives across the four src trees and
    0 reaching `prompts/`. 257 adds exactly one writer and it is the console
    route; this asserts no other module in `brain/src` names the override
    file, so the new door did not quietly become reachable from a tool or
    the mind.
    """
    import ast

    src = pathlib.Path(bootstrapmod.__file__).resolve().parents[2]
    allowed = {"soul.py", "bootstrap.py"}
    writers = []
    for path in sorted(src.rglob("*.py")):
        if path.name in allowed:
            continue
        text = path.read_text()
        if "OVERRIDE_DIRNAME" in text or "override_root" in text \
                or "override_path" in text:
            for node in ast.walk(ast.parse(text, filename=str(path))):
                if isinstance(node, ast.Call):
                    name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                    if name in ("write_text", "write_bytes", "replace", "open"):
                        writers.append(f"{path.name}:{node.lineno}")
    assert writers == [], f"a second writer reaches the override: {writers}"

    #: AND THE MIND STILL HAS NONE, which is 184's original arm.
    from mind import reflect

    assert not hasattr(reflect, "apply_to_soul")
    assert not hasattr(reflect, "write_soul")


def test_THE_TREE_COPY_IS_NEVER_WRITTEN_AT_RUNTIME(roots):
    """7.1: the tree copy is the snapshot of record. Every write in this
    module goes to the state directory, so the worktree stays clean and
    `git pull` on the live tree keeps working."""
    tree, state = roots
    before = (tree / "SOUL.md").read_bytes()

    soulmod.write_override("an edit\n", state)

    assert (tree / "SOUL.md").read_bytes() == before
    assert soulmod.override_path(state).is_relative_to(state)
    assert not soulmod.override_path(state).is_relative_to(tree)
