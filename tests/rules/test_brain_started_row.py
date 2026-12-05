"""Task 36 Part K: the engine is the record, and the manifest is not.

The finding these tests exist for is results 36 E.3 item 2. From 2026-09-11 to
2026-09-13 `deploy/models.lock` pinned `unsloth/Qwen3.8-27B-NVFP4` @
`57926baca9a82b4d6906b43f2750d55315f5b10f` as Tier A, while
`GET http://127.0.0.1:18300/v1/models` answered `qwen3.8-flash-next` rooted at
`models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b719225...-fp8hybrid`.
Both verified on gx10-1. A manifest says what is on the disk; only the engine
says what is loaded, and nothing in this repository had to be edited when the
model changed, so nothing was.

So the brain asks the engine at every start and writes the answer into a
`brain_started` ledger row beside its own commit (K.1), and writes a second,
warning row when the lock and the engine do not name the same model (K.3) --
a row, not an exception and not a refusal to start.

SEEN TO FAIL, BOTH WAYS. `test_disagreement_fires_on_the_lock_as_it_was` runs
the check against the exact bytes of `deploy/models.lock` at the commit before
Part K.2 corrected it, and asserts the warning row IS produced;
`test_no_warning_row_when_they_agree` asserts it is NOT. The two directions of
the `agrees` verdict are covered the same way, and `None` is asserted to be
distinct from `False` in both of the ways it can arise.
"""

from __future__ import annotations

import pathlib
from functools import partial

import pytest
from brain.app import (
    BRAIN_STARTED_EVENT,
    LOCK_CHECK_MODELS_PROBE,
    MODELS_LOCK_DISAGREE_EVENT,
    MODELS_LOCK_REL,
    SNAPSHOT_SOURCE_DISK,
    SNAPSHOT_SOURCE_PROBE,
    Config,
    compare_lock_to_engine,
    disk_snapshot,
    engine_identity,
    hf_repo_and_snapshot,
    hf_repo_dir,
    lock_tier_a,
    start_rows,
    tree_provenance,
)

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]

#: The served boot identity: since 435 the FP8-engram snapshot (434's arm E),
#: launched on its resolved path, so `/v1/models` `root` is cache-shaped and
#: names the snapshot. `SERVED_SNAPSHOT` stays the 40-hex upstream revision:
#: it is what `refs/main` holds (the disk fallback's arms, for an engine
#: launched on the bare repo id) and the snapshot the new one was built from.
#: The old pin stays a mismatch control.
SERVED_SNAPSHOT = "7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd"
LOCK_SNAPSHOT = SERVED_SNAPSHOT + "-fp8engram"
SERVED_ROOT = (
    "/root/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/"
    + LOCK_SNAPSHOT
)
SERVED_REPO = "local-inference-lab/Qwen3.8-Flash-Next-NVFP4"
PINNED_REPO = "unsloth/Qwen3.8-27B-NVFP4"
PINNED_SNAPSHOT = "57926baca9a82b4d6906b43f2750d55315f5b10f"

#: `deploy/models.lock` as it stood while it was wrong. Written out rather
#: than read from git so the test does not depend on a commit that rebases:
#: three of its thirteen `tier-a` lines, byte for byte.
LOCK_AS_IT_WAS = "\n".join([
    "# hexapod-models-lock/1",
    "#path\tsha256\tsize\treq\tlabel\trel\tblob",
    *[
        "\t".join([
            f"/home/ryan/.cache/huggingface/hub/models--unsloth--Qwen3.8-27B-NVFP4"
            f"/snapshots/{PINNED_SNAPSHOT}/{name}",
            sha, size, "req", "tier-a", name, "/blobs/x",
        ])
        for name, sha, size in (
            ("config.json",
             "1b3c71868d1299e52df6fc907deb202d5132b1ef0f72aae0ef6d15185dd53a5c", "22564"),
            ("model.safetensors",
             "c473512c70eace07e2256fe9fd76596ac03e3295bee7d54cfb72676416afcc05", "22568192096"),
            ("tokenizer.json",
             "06b9509352d2af50381ab2247e083b80d32d5c0aba91c272ca9ff729b6a0e523", "19989325"),
        )
    ],
]) + "\n"


def _engine(root=SERVED_ROOT, *, reachable=True, error=None, model_id="qwen3.8-flash-next"):
    repo, snapshot = hf_repo_and_snapshot(root) if reachable else (None, None)
    return {
        "url": "http://127.0.0.1:18300/v1/models",
        "reachable": reachable,
        "error": error,
        "id": model_id if reachable else None,
        "root": root if reachable else None,
        "repo": repo,
        "snapshot": snapshot,
        "max_model_len": 131072 if reachable else None,
        "probe_ms": 11.9,
    }


# ------------------------------------------------------------------ parsing


def test_hf_root_splits_into_repo_and_snapshot():
    assert hf_repo_and_snapshot(SERVED_ROOT) == (SERVED_REPO, LOCK_SNAPSHOT)


def test_a_root_that_is_not_cache_shaped_is_not_guessed_at():
    """`vllm serve unsloth/Qwen3.8-27B-NVFP4` with the hub up answers the repo
    id itself. That is a repo with no snapshot, not a snapshot invented from
    a path that has none."""
    assert hf_repo_and_snapshot("unsloth/Qwen3.8-27B-NVFP4") == (
        "unsloth/Qwen3.8-27B-NVFP4", None,
    )
    assert hf_repo_and_snapshot(None) == (None, None)
    assert hf_repo_and_snapshot("") == (None, None)


def test_the_container_path_and_the_host_path_compare_equal():
    """The engine reports `/hf/hub/...` (the bind mount inside container
    `qwen38-flash`); the lock records `/var/tmp/hf-qwen28/hub/...` (the host).
    The comparison is on repo and snapshot for exactly this reason -- on the
    path it would report a disagreement on every start."""
    host = "/var/tmp/hf-qwen28/hub/" + SERVED_ROOT.split("/hub/", 1)[1]
    assert host != SERVED_ROOT
    assert hf_repo_and_snapshot(host) == hf_repo_and_snapshot(SERVED_ROOT)


# ------------------------------------------------------- reading the lock


def test_the_lock_in_this_tree_names_the_served_model(tmp_path):
    """K.2's correction, asserted against the file itself."""
    lock = lock_tier_a(REPO / MODELS_LOCK_REL)
    assert lock["error"] is None
    assert lock["repo"] == SERVED_REPO
    assert lock["snapshot"] == LOCK_SNAPSHOT
    assert lock["files"] > 0


def test_the_unserved_unit_model_is_still_recorded_under_its_own_label():
    """Nothing was deleted and nothing was re-downloaded: the model
    `deploy/tier-a-vllm.service` would load is still on this disk and still in
    the lock. Only the label is corrected, because the label is what lied."""
    unit = lock_tier_a(REPO / MODELS_LOCK_REL, label="tier-a-unit-not-served")
    assert unit["error"] is None
    assert unit["repo"] == PINNED_REPO
    assert unit["snapshot"] == PINNED_SNAPSHOT
    assert unit["files"] == 13


def test_the_label_is_matched_exactly_not_as_a_prefix():
    """`check-models.sh --label` matches prefixes, so `--label tier-a` selects
    both blocks. This must not: folding them together would report a
    disagreement that is really two manifests agreeing about two models."""
    served = lock_tier_a(REPO / MODELS_LOCK_REL, label="tier-a")
    unit = lock_tier_a(REPO / MODELS_LOCK_REL, label="tier-a-unit-not-served")
    assert served["files"] + unit["files"] > served["files"]
    assert served["repo"] != unit["repo"]
    assert served["error"] is None


def test_a_lock_with_no_tier_a_lines_says_so_rather_than_reporting_nothing(tmp_path):
    empty = tmp_path / "models.lock"
    empty.write_text("# header only\n")
    lock = lock_tier_a(empty)
    assert lock["files"] == 0
    assert "no line in the lock carries label" in lock["error"]


def test_a_lock_naming_two_snapshots_under_one_label_says_so(tmp_path):
    mixed = tmp_path / "models.lock"
    mixed.write_text(LOCK_AS_IT_WAS + "\t".join([
        f"/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4"
        f"/snapshots/{SERVED_SNAPSHOT}/config.json",
        "-", "1", "req", "tier-a", "config.json", "-",
    ]) + "\n")
    lock = lock_tier_a(mixed)
    assert len(lock["repos"]) == 2
    assert "2 different snapshots" in lock["error"]
    assert lock["repo"] is None   # never one of the two, picked at random


# ------------------------------------------------------------- the verdict


def test_the_verdict_agrees_when_repo_and_snapshot_match():
    verdict = compare_lock_to_engine(
        {"repo": SERVED_REPO, "snapshot": LOCK_SNAPSHOT}, _engine(),
    )
    assert verdict["agrees"] is True


def test_the_verdict_disagrees_on_the_divergence_that_was_live():
    verdict = compare_lock_to_engine(
        {"repo": PINNED_REPO, "snapshot": PINNED_SNAPSHOT}, _engine(),
    )
    assert verdict["agrees"] is False
    assert PINNED_REPO in verdict["reason"]
    assert SERVED_REPO in verdict["reason"]


def test_same_repo_different_snapshot_is_a_disagreement():
    """The fp8hybrid suffix is the whole difference between the snapshot the
    conversion produced and the snapshot it was converted from, and both sit
    in the same repo directory. A check on the repo alone would pass here."""
    verdict = compare_lock_to_engine(
        {"repo": SERVED_REPO, "snapshot": "7b719225242aacd3dbd3f9407468c2ee9a9d2594"},
        _engine(),
    )
    assert verdict["agrees"] is False
    assert "different snapshot" in verdict["reason"]


@pytest.mark.parametrize("lock,engine,why", [
    ({"repo": SERVED_REPO, "snapshot": SERVED_SNAPSHOT},
     _engine(reachable=False, error="ConnectError: [Errno 111] Connection refused"),
     "the engine did not answer"),
    ({"repo": None, "snapshot": None, "error": "no line in the lock carries label 'tier-a'"},
     _engine(),
     "the lock could not be read"),
])
def test_unknown_is_a_value_and_never_equals_disagreement(lock, engine, why):
    """Task 36 E.2's `?`, in boolean form. `None` can never be counted as
    `False`, so "we did not ask" can never be read as "they disagree"."""
    verdict = compare_lock_to_engine(lock, engine)
    assert verdict["agrees"] is None
    assert verdict["agrees"] is not False
    assert why in verdict["reason"]


def test_two_unknown_snapshots_are_UNKNOWN_and_not_a_disagreement(tmp_path):
    """**CORRECTED 2026-09-26, task 111 D.5. THIS ASSERTED `False`.**

    "Two `None` snapshots are equally unknown, not equal" was the old
    docstring, and the verdict it asserted was `False` -- a DISAGREEMENT, from
    two sides that had each said nothing. That is the one thing this function's
    own contract forbids ("we did not ask" must never be counted as "they
    disagree", task 36 E.2's `?`, and the task-99 G.1 rule in boolean form),
    and it is the shape that made the every-boot warning: 48 rows reading "same
    repo ... different snapshot: the engine has None", which is the check
    reporting its own blind spot as a finding.

    `False` here also lost nothing worth keeping: the REPO comparison is
    untouched and still answers `False` on a real divergence, which is what
    task 36 K.1's fault actually was.

    The lock has no `repo_dir` in this shape either, so the disk is asked
    nothing it can answer and `disk_snapshot` stays `None`.
    """
    verdict = compare_lock_to_engine(
        {"repo": "unsloth/Qwen3.8-27B-NVFP4", "snapshot": None},
        _engine(root="unsloth/Qwen3.8-27B-NVFP4"),
    )
    assert verdict["agrees"] is None
    assert verdict["agrees"] is not False
    assert verdict["engine_snapshot_source"] is None
    assert verdict["disk_snapshot"] is None
    assert "no snapshot to compare" in verdict["reason"]


# ----------------------------------------- task 111 D.5: the second source


#: The cache directory the lock's column 1 points into, as it is on this host:
#: `.../hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4`, which holds
#: `refs/main` beside `snapshots/`.
SERVED_REPO_DIR = (
    "/home/ryan/.cache/huggingface/hub/"
    "models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4"
)
OTHER_SNAPSHOT = "0123456789abcdef0123456789abcdef01234567"


def _cache_dir(tmp_path, sha: str | None, *, repo: str = SERVED_REPO) -> str:
    """A hub repo directory, with or without a readable `refs/main`."""
    directory = tmp_path / "hub" / ("models--" + repo.replace("/", "--"))
    (directory / "refs").mkdir(parents=True, exist_ok=True)
    if sha is not None:
        (directory / "refs" / "main").write_text(sha + "\n")
    return str(directory)


def test_the_repo_dir_is_parsed_out_of_the_lock_and_no_longer_thrown_away():
    """`lock_tier_a` has always parsed these paths and kept only repo and
    snapshot. The directory above `snapshots/` is where `refs/main` lives, and
    it is on this host by the lock's own first column."""
    lock = lock_tier_a(REPO / MODELS_LOCK_REL)
    assert lock["repo_dir"] == SERVED_REPO_DIR
    assert lock["repos"][0]["repo_dir"] == SERVED_REPO_DIR


def test_the_repo_dir_of_a_path_that_is_not_cache_shaped_is_not_guessed_at():
    assert hf_repo_dir(SERVED_ROOT + "/config.json") == (
        "/root/.cache/huggingface/hub/"
        "models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4"
    )
    # No `models--` segment: a directory invented here would hold some other
    # model's `refs/`.
    assert hf_repo_dir("/models/qwen/snapshots/abc/config.json") is None
    assert hf_repo_dir("unsloth/Qwen3.8-27B-NVFP4") is None
    assert hf_repo_dir(None) is None
    assert hf_repo_dir("") is None


def test_the_disk_read_never_raises_and_never_guesses(tmp_path):
    """Every failure is `None`, which the verdict keeps distinct from `False`."""
    assert disk_snapshot(_cache_dir(tmp_path, SERVED_SNAPSHOT)) == SERVED_SNAPSHOT
    # absent `refs/main` -- under its OWN repo name, because the directory
    # above is the same one and already holds the file.
    assert disk_snapshot(_cache_dir(tmp_path, None, repo="org/no-refs-main")) is None
    # absent directory
    assert disk_snapshot(str(tmp_path / "not-here")) is None
    # a branch name, a short sha, an empty file: not a resolved snapshot
    for junk in ("main", SERVED_SNAPSHOT[:12], "", SERVED_SNAPSHOT.upper()):
        directory = tmp_path / "junk" / junk.lower() / "refs"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "main").write_text(junk)
        assert disk_snapshot(str(directory.parent)) is None, junk
    assert disk_snapshot(None) is None
    # a DIRECTORY where the file should be: still None, still no raise
    hostile = tmp_path / "hostile" / "refs" / "main"
    hostile.mkdir(parents=True)
    assert disk_snapshot(str(tmp_path / "hostile")) is None


def test_the_engine_reporting_no_snapshot_is_answered_by_the_disk(tmp_path):
    """**THE LIVE BOOT, AND THIS TEST IS RED BEFORE THE CHANGE.**

    `$MODEL_ID` in the launcher's argv means `/v1/models` `root` is a bare repo
    id, so the probe's snapshot is `None` -- 48 boots of it. The repos match,
    which is the only case in which this host's cache can answer for the
    engine, and `refs/main` holds the sha the lock names.
    """
    lock = {"repo": SERVED_REPO, "snapshot": SERVED_SNAPSHOT,
            "repo_dir": _cache_dir(tmp_path, SERVED_SNAPSHOT)}
    verdict = compare_lock_to_engine(lock, _engine(root=SERVED_REPO))

    assert verdict["agrees"] is True
    assert verdict["engine_snapshot_source"] == SNAPSHOT_SOURCE_DISK
    assert verdict["disk_snapshot"] == SERVED_SNAPSHOT
    # **The probe's answer is not overwritten.** The row says the engine
    # reported nothing AND says where the snapshot that agreed came from.
    assert verdict["engine_snapshot"] is None
    assert SNAPSHOT_SOURCE_DISK in verdict["reason"]


def test_the_disk_answer_can_still_disagree(tmp_path):
    """The direction the check exists for, through the new source: the box
    holds two repos named `Qwen3.8-Flash-Next-NVFP4` differing only in the org,
    so a snapshot-level check is worth most exactly here."""
    lock = {"repo": SERVED_REPO, "snapshot": SERVED_SNAPSHOT,
            "repo_dir": _cache_dir(tmp_path, OTHER_SNAPSHOT)}
    verdict = compare_lock_to_engine(lock, _engine(root=SERVED_REPO))

    assert verdict["agrees"] is False
    assert verdict["engine_snapshot_source"] == SNAPSHOT_SOURCE_DISK
    assert verdict["disk_snapshot"] == OTHER_SNAPSHOT
    # Both values and the source, so the warning can be acted on.
    assert SERVED_SNAPSHOT in verdict["reason"]
    assert OTHER_SNAPSHOT in verdict["reason"]
    assert SNAPSHOT_SOURCE_DISK in verdict["reason"]


def test_an_unreadable_refs_main_is_unknown_and_not_a_disagreement(tmp_path):
    lock = {"repo": SERVED_REPO, "snapshot": SERVED_SNAPSHOT,
            "repo_dir": _cache_dir(tmp_path, None)}
    verdict = compare_lock_to_engine(lock, _engine(root=SERVED_REPO))

    assert verdict["agrees"] is None
    assert verdict["agrees"] is not False
    assert verdict["engine_snapshot_source"] is None
    assert verdict["disk_snapshot"] is None


def test_an_engine_that_DID_answer_a_path_is_not_second_guessed(tmp_path):
    """`deploy/qwen38-flash-recreate.sh` is still the way back and it launches
    on a resolved path, so this branch is live on that engine. The engine's own
    word wins and the disk is not read at all -- `disk_snapshot` staying `None`
    is the record that no file was opened."""
    lock = {"repo": SERVED_REPO, "snapshot": LOCK_SNAPSHOT,
            "repo_dir": _cache_dir(tmp_path, OTHER_SNAPSHOT)}
    verdict = compare_lock_to_engine(lock, _engine())  # cache-shaped root

    assert verdict["agrees"] is True
    assert verdict["engine_snapshot_source"] == SNAPSHOT_SOURCE_PROBE
    assert verdict["disk_snapshot"] is None


def test_a_repo_mismatch_reads_no_file_at_all(tmp_path):
    """The repo answers it. A `refs/main` under the LOCK's repo dir says
    nothing about the repo the engine is serving, and reading it could only
    manufacture an agreement."""
    lock = {"repo": PINNED_REPO, "snapshot": PINNED_SNAPSHOT,
            "repo_dir": _cache_dir(tmp_path, PINNED_SNAPSHOT, repo=PINNED_REPO)}
    verdict = compare_lock_to_engine(lock, _engine(root=SERVED_REPO))

    assert verdict["agrees"] is False
    assert verdict["engine_snapshot_source"] is None
    assert verdict["disk_snapshot"] is None
    assert PINNED_REPO in verdict["reason"] and SERVED_REPO in verdict["reason"]


def test_the_agreeing_boot_writes_no_warning_row_and_records_its_source(tmp_path):
    """End to end through `start_rows`: the 48-warnings-a-boot case, gone, and
    the qualifier in the DATA rather than in the prose."""
    lock_path = tmp_path / "models.lock"
    lock_path.write_text("\n".join(
        "\t".join([
            f"{_cache_dir(tmp_path, SERVED_SNAPSHOT)}/snapshots/{SERVED_SNAPSHOT}/{name}",
            "-", "1", "req", "tier-a", name, "-",
        ])
        for name in ("config.json", "model.safetensors")
    ) + "\n")
    rows = _rows(lock_path, _engine(root=SERVED_REPO))

    assert [row["event"] for row in rows] == [BRAIN_STARTED_EVENT]
    assert rows[0]["agrees"] is True
    assert rows[0]["engine_snapshot_source"] == SNAPSHOT_SOURCE_DISK
    assert rows[0]["disk_snapshot"] == SERVED_SNAPSHOT
    # The probe's own answer is still on the row, still None.
    assert rows[0]["engine"]["snapshot"] is None


def test_the_warning_row_names_which_check_spoke(tmp_path):
    """Two checks share this event name from task 111 D.5 on, so every row
    written after it says which. The 52 rows before it have the key absent and
    every one of them is the probe's: it was the only writer."""
    was = tmp_path / "models.lock"
    was.write_text(LOCK_AS_IT_WAS)
    rows = _rows(was, _engine())
    assert rows[1]["check"] == LOCK_CHECK_MODELS_PROBE


# ----------------------------------------------------------------- the rows


def _rows(lock_path, engine):
    return start_rows(
        config=Config(tier_a_url="http://127.0.0.1:18300",
                      tier_a_model="qwen3.8-flash-next"),
        repo_root=REPO, lock_path=lock_path, version="test", pid=4242,
        probe=lambda _url: engine,
    )


def test_no_warning_row_when_they_agree():
    """The second half of "seen to fail": the check must also be seen to
    PASS, or an assertion that never fires reads as a pass for ever."""
    rows = _rows(REPO / MODELS_LOCK_REL, _engine())
    assert [row["event"] for row in rows] == [BRAIN_STARTED_EVENT]
    assert rows[0]["agrees"] is True


def test_disagreement_fires_on_the_lock_as_it_was(tmp_path):
    """SEEN TO FAIL. The bytes that were in the tree on 2026-09-13 morning,
    against the engine that was running behind them."""
    was = tmp_path / "models.lock"
    was.write_text(LOCK_AS_IT_WAS)
    rows = _rows(was, _engine())
    assert [row["event"] for row in rows] == [
        BRAIN_STARTED_EVENT, MODELS_LOCK_DISAGREE_EVENT,
    ]
    warning = rows[1]
    assert warning["severity"] == "warning"
    assert warning["lock_repo"] == PINNED_REPO
    assert warning["engine_repo"] == SERVED_REPO
    assert warning["engine_id"] == "qwen3.8-flash-next"
    assert warning["engine_root"] == SERVED_ROOT


def test_an_engine_that_does_not_answer_writes_a_row_not_a_silence():
    """Never an absent row and never a guess. `deploy/brain.service`'s two
    barriers wait on the TTS and STT engines and not on Tier A, so a start
    with Tier A down is a real state of this box -- and it is the start most
    worth having a row for."""
    rows = _rows(REPO / MODELS_LOCK_REL,
                 _engine(reachable=False, error="ConnectError: refused"))
    assert [row["event"] for row in rows] == [BRAIN_STARTED_EVENT]
    engine = rows[0]["engine"]
    assert engine["reachable"] is False
    assert engine["error"] == "ConnectError: refused"
    assert engine["id"] is None and engine["snapshot"] is None
    assert rows[0]["agrees"] is None


def test_the_row_carries_what_the_brain_asked_for_beside_what_it_got():
    """`BRAIN_TIER_A_MODEL` and the engine's `id` happen to be equal on this
    box today. The row records both rather than assuming they always will
    be -- the served name is a launch flag and the id is the engine's."""
    rows = _rows(REPO / MODELS_LOCK_REL, _engine(model_id="something-else"))
    engine = rows[0]["engine"]
    assert engine["requested_model"] == "qwen3.8-flash-next"
    assert engine["id"] == "something-else"


def test_the_commit_is_recorded_and_cleanliness_is_never_implied():
    """K.1's honesty clause. The unit runs `uv run brain` from the working
    tree, so a dirty tree publishes files no commit describes.
    `tree_verified` is false ALWAYS -- stated, not implied -- because nothing
    inside the process can bind the bytes it imported to a commit."""
    rows = _rows(REPO / MODELS_LOCK_REL, _engine())
    started = rows[0]
    assert started["tree_verified"] is False
    # False ALWAYS, on both sides of the wire: the observation itself never
    # promotes to a verification, whatever `git status` said.
    assert tree_provenance(REPO)["tree_verified"] is False
    assert started["pid"] == 4242
    assert "rev-parse HEAD" in started["commit_source"]
    assert "at start" in started["commit_source"]
    if started["commit"] is not None:
        assert len(started["commit"]) == 40
        assert isinstance(started["tree_dirty"], bool)
        assert started["tree_dirty_paths"] >= 0


def _clean_repo(tmp_path) -> pathlib.Path:
    """A throwaway checkout with nothing modified in it."""
    import subprocess

    root = tmp_path / "clean"
    root.mkdir()
    (root / "f.txt").write_text("x\n")
    git = ["git", "-C", str(root), "-c", "user.email=t@t", "-c", "user.name=t"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "c"]):
        done = subprocess.run(git + args, capture_output=True, text=True)
        if done.returncode != 0:
            pytest.skip(f"git unavailable: {done.stderr.strip()}")
    return root


def test_a_clean_tree_is_still_not_a_verified_tree(tmp_path):
    """THE MUTANT THIS EXISTS FOR. `tree_verified` must be false even when
    `git status` is empty, and the tree this repository is checked out in is
    usually dirty -- so an assertion taken only against it would pass for a
    brain that inferred verification from cleanliness, and would never fire.
    (CLAUDE.md: a checker that reads what the writer never produces passes for
    ever.) Asserted here against a tree that IS clean.

    The reason it must still be false: `git status` is read after the import,
    so a file written between import and this line reads clean and ran anyway.
    Nothing inside the process closes that gap."""
    root = _clean_repo(tmp_path)
    tree = tree_provenance(root)
    assert tree["dirty"] is False and tree["dirty_paths"] == 0
    assert tree["tree_verified"] is False

    rows = start_rows(
        config=Config(tier_a_url="http://127.0.0.1:18300", tier_a_model="m"),
        repo_root=root, lock_path=REPO / MODELS_LOCK_REL, version="t", pid=1,
        probe=lambda _url: _engine(),
    )
    assert rows[0]["tree_dirty"] is False
    assert rows[0]["tree_verified"] is False


def test_tree_provenance_on_a_directory_that_is_not_a_repo(tmp_path):
    """A brain run from an unpacked artefact rather than a checkout gets a row
    that says the commit is unknown, not a row with no commit field."""
    out = tree_provenance(tmp_path)
    assert out["commit"] is None
    assert out["tree_verified"] is False
    assert out["error"]


def test_engine_identity_on_a_dead_port_is_a_dict_not_an_exception():
    """The one call that actually touches the network here. Port 1 is not
    bound; the probe must come back as a value."""
    out = engine_identity("http://127.0.0.1:1", timeout=1.0)
    assert out["reachable"] is False
    assert out["error"]
    assert out["id"] is None
    assert out["probe_ms"] is not None


# ----------------------------------------------- the method, not just the rows
#
# `Brain.start()` is not called by any test in this tree -- every other test
# constructs a `Brain` and reaches into it -- so `_record_start` would have
# reached the robot having only ever been read. These two exercise the method
# itself against a real store: the row landing, and the store refusing it.


def _brain_with_store(tmp_path):
    from brain.app import Brain
    from brain.store import Store

    brain = Brain(Config(prompts_root=str(REPO / "prompts"),
                         tier_a_url="http://127.0.0.1:18300",
                         tier_a_model="qwen3.8-flash-next"))
    brain.store = Store.open(tmp_path / "throwaway.db")
    return brain


def test_record_start_lands_a_row_in_a_real_ledger(tmp_path, monkeypatch):
    """`ledger.source` is CHECK-constrained, so an unknown value is an
    IntegrityError at the insert. `gateway` is an existing value -- the one
    `reseal_history` already uses for "this side of the process" -- and this
    asserts the row survives the constraint and the FTS trigger over it,
    rather than trusting that it would."""
    import sqlite3

    import brain.app as app_module

    # start_rows binds its default probe at definition time. Replacing the
    # module's engine_identity leaves that bound callable hitting the real API.
    monkeypatch.setattr(app_module, "start_rows", partial(start_rows, probe=lambda _url: _engine()))
    brain = _brain_with_store(tmp_path)
    brain._record_start()
    brain.store.close()

    con = sqlite3.connect(f"file:{tmp_path / 'throwaway.db'}?mode=ro", uri=True)
    rows = con.execute(
        "select source, json_extract(json,'$.event'), json_extract(json,'$.agrees') "
        "from ledger where json_extract(json,'$.event') = ?",
        (BRAIN_STARTED_EVENT,),
    ).fetchall()
    assert rows == [("gateway", BRAIN_STARTED_EVENT, 1)]
    # `agrees` reads back as 1/0, and an unknown as SQL NULL -- so
    # `where agrees = 0` selects disagreements only and never the unknowns.
    # BRIEF 797: no `ledger_fts` any more, so no search index pays for it.
    assert con.execute("select count(*) from sqlite_master "
                       "where name = 'ledger_fts'").fetchone() == (0,)


def test_a_store_that_refuses_the_row_does_not_stop_the_start(tmp_path, monkeypatch):
    """The instrument never takes the robot down. Same rule as
    `_record_reseed`: a missed reading beats a brain that will not start."""
    import brain.app as app_module

    monkeypatch.setattr(app_module, "start_rows", partial(start_rows, probe=lambda _url: _engine()))
    brain = _brain_with_store(tmp_path)

    def _explode(*_args, **_kwargs):
        raise RuntimeError("the store is having a day")

    monkeypatch.setattr(brain.store, "append", _explode)
    brain._record_start()          # must not raise
    brain.store.close()
