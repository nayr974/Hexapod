"""Task 57 D: exact boot identity, not the metrics block-size heuristic."""
import json
import pathlib
import subprocess
from types import SimpleNamespace

import pytest
from brain.app import (
    ENGINE_BOOT_VERIFIED_EVENT,
    LOCK_CHECK_BOOT_LOG,
    MODELS_LOCK_DISAGREE_EVENT,
    MODELS_LOCK_REL,
    Brain,
    lock_tier_a,
)
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[1]

#: THE REAL BOOT OF THE ENGINE THAT IS SERVING, and the three lines
#: `parse_boot` actually matches, taken verbatim out of the recorded log rather
#: than hand-written: the resolved `model='...'` path (`grep -n` line 40), the
#: attention block (:170) and the startup line the parser refuses to work
#: without (:259). Every fixture in this file before task 111 D.5 used a
#: `models--a--b/snapshots/abc` stub, so nothing in the suite had ever driven
#: this parser with a real one.
#:
#: SELECTED BY CONTENT, NOT BY INDEX, and that is not fussiness: the log carries
#: bare carriage returns from the loader's progress bars, so
#: `str.splitlines()` splits where `grep -n` does not and the same three numbers
#: address three different lines depending on which reader you use. An index
#: into this file is not a stable citation; the pattern is.
BOOT_LOG = REPO / "bench" / "58" / "gx10-1" / "B-first-boot-20260921T191422Z.log"
BOOT_ANCHORS = ("model='", "Setting attention block size", "Application startup complete")


def real_boot_slice() -> str:
    text = BOOT_LOG.read_text(encoding="utf-8", errors="replace")
    lines = [ln for ln in text.split("\n") if any(a in ln for a in BOOT_ANCHORS)]
    assert len(lines) == 3, f"the recorded boot no longer has one line each: {len(lines)}"
    return "\n".join(lines) + "\n"


def test_boot_parse_requires_serve_block_and_snapshot():
    from brain.engine_boot import parse_boot
    text = ("Initializing a V1 LLM engine "
            "model='/hf/hub/models--local-inference-lab--M/snapshots/abc'\n"
            "Setting attention block size to 1600 tokens\nApplication startup complete.")
    got = parse_boot(text)
    assert got['block'] == 1600 and got['repo'] == 'local-inference-lab/M'
    assert got['snapshot'] == 'abc'
    with pytest.raises(ValueError):
        parse_boot(text.replace('Application startup complete.', 'still loading'))


def test_docker_failure_is_unavailable_not_agreement():
    from brain.engine_boot import read_boot
    def unavailable(*a, **kw):
        raise subprocess.TimeoutExpired('docker', 1)
    got = read_boot('engine', run=unavailable)
    assert got['status'] == 'unavailable'
    assert got['block'] is None


def test_changed_container_during_read_is_not_verified():
    from brain.engine_boot import read_boot
    count = [0]
    def run(argv, **kw):
        if argv[1] == 'inspect':
            count[0] += 1
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                'Id': str(count[0]), 'Image': 'image',
                'State': {'Running': True, 'StartedAt': '2026-09-22T00:00:00Z'}}), '')
        return subprocess.CompletedProcess(argv, 0,
            "model='/hf/hub/models--a--b/snapshots/abc'\n"
            "Setting attention block size to 1600 tokens\nApplication startup complete.", '')
    assert read_boot('engine', run=run)['status'] == 'unavailable'


def test_warning_distinguishes_mismatch_agreement_and_unavailable():
    from brain.engine_boot import compare_boot
    boot = dict(status='verified', block=1600, repo='local/model', snapshot='abc')
    lock = dict(error=None, repo='local/model', snapshot='abc')
    assert compare_boot(boot, 1600, lock)['warnings'] == []
    got = compare_boot(boot, 800, lock)
    assert got['block_agrees'] is False and got['lock_agrees'] is True
    assert '800' in got['warnings'][0] and '1600' in got['warnings'][0]
    assert compare_boot(boot, 1600, {**lock, 'snapshot': 'old'})['lock_agrees'] is False
    unavailable = compare_boot({'status': 'unavailable'}, 1600, lock)
    assert unavailable['block_agrees'] is None and unavailable['lock_agrees'] is None


def test_old_boot_read_does_not_tail_before_time_filter():
    from brain.engine_boot import read_boot
    def run(argv, **kw):
        assert kw['timeout'] == 2.0
        if argv[1] == 'inspect':
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                'Id': 'same', 'Image': 'image',
                'State': {'Running': True, 'StartedAt': '2026-09-21T00:00:00Z'}}), '')
        assert '--tail' not in argv  # Docker tail then until can discard the entire boot
        return subprocess.CompletedProcess(argv, 0,
            "model='/hf/hub/models--a--b/snapshots/abc'\n"
            "Setting attention block size to 1600 tokens\nApplication startup complete.", '')
    result = read_boot('engine', run=run)
    assert result['status'] == 'verified' and result['block'] == 1600


# ------------------------------- task 111 D.5: the real boot, and the sink


def test_the_parser_is_driven_once_against_the_engine_that_is_SERVING():
    """**THE CHECK SEEN TO PASS ON LIVE INPUT, WHICH NOTHING HERE DID.**

    This is the check that would have caught the task-58 cutover: it has a real
    snapshot on both sides, because the container's own boot line carries the
    resolved path even though `/v1/models` `root` does not. Driven against the
    recorded boot of the engine that is serving and the lock in this tree, and
    then with ONE character of the sha changed, which must flip it.
    """
    from brain.engine_boot import compare_boot, parse_boot

    boot = parse_boot(real_boot_slice())
    lock = lock_tier_a(REPO / MODELS_LOCK_REL)
    assert lock["error"] is None
    assert boot["repo"] == lock["repo"], "the recorded boot and the lock disagree"
    assert boot["snapshot"] == lock["snapshot"]
    assert boot["block"] == 1600

    verdict = compare_boot({**boot, "status": "verified"}, boot["block"], lock)
    assert verdict["lock_agrees"] is True
    assert verdict["warnings"] == []

    # One character of the sha, and the verdict must flip and NAME BOTH VALUES.
    bent = lock["snapshot"][:-1] + ("a" if lock["snapshot"][-1] != "a" else "b")
    got = compare_boot({**boot, "status": "verified"}, boot["block"],
                       {**lock, "snapshot": bent})
    assert got["lock_agrees"] is False
    assert bent in got["warnings"][0] and boot["snapshot"] in got["warnings"][0]


def test_a_lock_that_cannot_be_read_is_unknown_not_a_disagreement():
    """**CHANGED 2026-09-26, task 111 D.5.** `lock_agrees` was `False` here.

    `not lock.get('error') and ...` made an unreadable manifest and a wrong one
    the same verdict, which is the one thing this module's three outcomes exist
    to keep apart (task 99 G.1: "I could not find it" and "it is not running"
    are different answers).
    """
    from brain.engine_boot import compare_boot

    boot = dict(status='verified', block=1600, repo='local/model', snapshot='abc')
    got = compare_boot(boot, 1600, {"error": "no line in the lock carries label 'tier-a'",
                                    "repo": None, "snapshot": None})
    assert got["lock_agrees"] is None
    assert got["lock_agrees"] is not False
    assert "could not be read" in got["warnings"][0]


def _record(store, verdict, lock, pin):
    """`Brain._record_engine_boot` reads `self.store` and nothing else, so the
    sink is testable without building a brain, an engine or a docker."""
    Brain._record_engine_boot(SimpleNamespace(store=store), verdict, lock=lock, pin=pin)
    return [
        r["json"] for r in store.query("ledger", where={"source": "gateway"}, order="id asc")
    ]


def test_the_boot_verdict_now_HAS_a_durable_sink(tmp_path):
    """Until task 111 D.5 it had none: `json like '%lock_agrees%'` was 0 rows
    across the whole store, and the verdict lived only on `/health`, which the
    next restart replaces. One row per verification, agreeing or not, because
    "has this check ever agreed" is the question a sink exists to answer.
    """
    from brain.engine_boot import compare_boot, parse_boot

    boot = parse_boot(real_boot_slice())
    lock = lock_tier_a(REPO / MODELS_LOCK_REL)
    verdict = compare_boot({**boot, "status": "verified", "started_at": "2026-09-21T19:14:22Z",
                            "container_id": "sha256:abc", "image_id": "sha256:def"},
                           boot["block"], lock)
    with Store.open(tmp_path / "hexapod.db") as store:
        rows = _record(store, verdict, lock, boot["block"])
        assert [r["event"] for r in rows] == [ENGINE_BOOT_VERIFIED_EVENT], (
            "an AGREEING verification must still leave a row"
        )
        row = rows[0]
        assert row["lock_agrees"] is True
        assert row["block_agrees"] is True
        assert row["boot_snapshot"] == lock["snapshot"]
        assert row["lock_snapshot"] == lock["snapshot"]
        assert row["prefix_block_pin"] == boot["block"]
        assert row["status"] == "verified"
        assert row["warnings"] == []


def test_a_boot_disagreement_escalates_under_the_name_an_operator_greps(tmp_path):
    from brain.engine_boot import compare_boot, parse_boot

    boot = parse_boot(real_boot_slice())
    lock = lock_tier_a(REPO / MODELS_LOCK_REL)
    bent = {**lock, "snapshot": "0123456789abcdef0123456789abcdef01234567"}
    verdict = compare_boot({**boot, "status": "verified"}, boot["block"], bent)
    with Store.open(tmp_path / "hexapod.db") as store:
        rows = _record(store, verdict, bent, boot["block"])
        assert [r["event"] for r in rows] == [
            ENGINE_BOOT_VERIFIED_EVENT, MODELS_LOCK_DISAGREE_EVENT,
        ]
        warning = rows[1]
        # WHICH of the two checks spoke, so the count of this event stays
        # readable now that it has two writers.
        assert warning["check"] == LOCK_CHECK_BOOT_LOG
        assert warning["engine_snapshot_source"] == LOCK_CHECK_BOOT_LOG
        assert warning["severity"] == "warning"
        assert warning["engine_snapshot"] == boot["snapshot"]
        assert warning["lock_snapshot"] == bent["snapshot"]
        assert bent["snapshot"] in warning["reason"]
        assert boot["snapshot"] in warning["reason"]


def test_an_unavailable_verification_records_that_and_escalates_nothing(tmp_path):
    """`unavailable` is not a disagreement, and the row says which it is."""
    from brain.engine_boot import compare_boot

    lock = lock_tier_a(REPO / MODELS_LOCK_REL)
    verdict = compare_boot({"status": "unavailable", "block": None, "repo": None,
                            "snapshot": None, "reason": "TimeoutExpired: boot identity "
                            "unavailable"}, 1600, lock)
    with Store.open(tmp_path / "hexapod.db") as store:
        rows = _record(store, verdict, lock, 1600)
        assert [r["event"] for r in rows] == [ENGINE_BOOT_VERIFIED_EVENT]
        assert rows[0]["lock_agrees"] is None
        assert rows[0]["block_agrees"] is None
        assert rows[0]["status"] == "unavailable"
        assert rows[0]["unavailable_reason"].startswith("TimeoutExpired")
