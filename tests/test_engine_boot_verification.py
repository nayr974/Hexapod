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


def boot_lock(tmp_path: pathlib.Path, boot: dict) -> pathlib.Path:
    """The lock in this tree, its `tier-a` lines re-rooted at the snapshot the
    recorded boot names.

    435 repinned `tier-a` to the FP8-engram snapshot (`<rev>-fp8engram`), and
    this recorded boot is the NVFP4 engine's, the way back, which served from
    `<rev>` itself. Re-rooting keeps both halves real -- the parser reads a real
    boot line, `lock_tier_a` reads the tree's own lines -- and changes only the
    snapshot directory, so the pair agrees exactly as the tree and its engine
    did at 104ed61b. Until the FP8-engram engine's own boot is recorded.
    """
    real = (REPO / MODELS_LOCK_REL).read_text(encoding="utf-8")
    current = lock_tier_a(REPO / MODELS_LOCK_REL)["snapshot"]
    assert current != boot["snapshot"] and current.startswith(boot["snapshot"])
    out = tmp_path / "models.lock"
    out.write_text(real.replace("/snapshots/" + current + "/",
                                "/snapshots/" + boot["snapshot"] + "/"), encoding="utf-8")
    return out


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
    from brain.engine_boot import UNAVAILABLE_IDENTITY_CHANGED, read_boot
    count = [0]
    def run(argv, **kw):
        if argv[1] == 'inspect':
            count[0] += 1
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                'Id': str(count[0]), 'Image': 'image',
                'State': {'Running': True, 'StartedAt': '2026-09-22T00:00:00Z'}}), '')
        return subprocess.CompletedProcess(argv, 0,
            "2026-09-22T00:00:01Z model='/hf/hub/models--a--b/snapshots/abc'\n"
            "2026-09-22T00:00:02Z Setting attention block size to 1600 tokens\n"
            "2026-09-22T00:00:03Z Application startup complete.", '')
    got = read_boot('engine', run=run)
    assert got['status'] == 'unavailable'
    assert got['reason_code'] == UNAVAILABLE_IDENTITY_CHANGED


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


def test_old_boot_read_tails_and_then_applies_the_time_filter_itself():
    """835 replaced the pre-288 rule ("never a bare --tail") with the end walk:
    every log read is a `--tail`, and the window is applied HERE by each
    line's own stamp, so a newer boot's lines later in the tail are not
    taken for this one's."""
    from brain.engine_boot import read_boot
    def run(argv, **kw):
        assert kw['timeout'] == 2.0
        if argv[1] == 'inspect':
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                'Id': 'same', 'Image': 'image',
                'State': {'Running': True, 'StartedAt': '2026-09-21T00:00:00Z'}}), '')
        assert '--tail' in argv and '--since' not in argv
        return subprocess.CompletedProcess(argv, 0,
            "2026-09-21T00:00:01Z model='/hf/hub/models--a--b/snapshots/abc'\n"
            "2026-09-21T00:00:02Z Setting attention block size to 1600 tokens\n"
            "2026-09-21T00:00:03Z Application startup complete.\n"
            "2026-09-22T00:00:01Z model='/hf/hub/models--a--b/snapshots/new'\n"
            "2026-09-22T00:00:02Z Setting attention block size to 800 tokens\n"
            "2026-09-22T00:00:03Z Application startup complete.", '')
    result = read_boot('engine', run=run)
    assert result['status'] == 'verified' and result['block'] == 1600
    assert result['snapshot'] == 'abc'


# ------------------------------- task 111 D.5: the real boot, and the sink


def test_the_parser_is_driven_once_against_the_engine_that_is_SERVING(tmp_path):
    """**THE CHECK SEEN TO PASS ON LIVE INPUT, WHICH NOTHING HERE DID.**

    This is the check that would have caught the task-58 cutover: it has a real
    snapshot on both sides, because the container's own boot line carries the
    resolved path even though `/v1/models` `root` does not. Driven against the
    recorded boot of the engine that is serving and the lock in this tree, and
    then with ONE character of the sha changed, which must flip it.
    """
    from brain.engine_boot import compare_boot, parse_boot

    boot = parse_boot(real_boot_slice())
    lock = lock_tier_a(boot_lock(tmp_path, boot))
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
    lock = lock_tier_a(boot_lock(tmp_path, boot))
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


# ========================= TASK 288: the boot that is in the log and unreadable
#
# **THE MEASURED SHAPE, 2026-10-29, gx10-1, container `qwen38-flash`.** Docker's
# time-filtered log read walks the json-file log FORWARD and stops at the last
# entry it can decode; on this box that is 2026-10-24T10:00:33.376640517Z, the
# final line written before the power cut at 10:00:00Z. The consequence, both
# halves measured with the same container serving:
#
#   docker logs --timestamps --since 2026-10-24T09:00:00Z --until 09:30:00Z
#                                                            915 lines
#   docker logs --timestamps --since <StartedAt 2026-10-26T04:57:55Z> --until +30m
#                                                              0 lines, 0 bytes
#   docker logs --timestamps --tail 120000 | that same boot's three anchors
#                     block 1600 @ 05:06:13.800Z, startup complete 05:06:56.590Z
#
# So `read_boot` returned `unavailable` with `ValueError: boot identity
# unavailable` on every one of 3,069 `engine_boot_verified` rows from
# 2026-10-24T18:30:12Z to 2026-10-29T01:19:59Z while the engine served, and
# `BootProbes` re-attempted for five days with `errors: 0`.
#
# The double below IS that shape: a log the windowed read cannot see past and
# the tail can. It is driven against the pre-fix step and the fixed reader in
# the same arm, which is the only way the arm says anything.

#: Two boots in one log, so the window filter has something to get wrong. The
#: anchors are `parse_boot`'s own three, by content.
def _boot_lines(stamp_prefix: str, block: int, snapshot: str) -> list[str]:
    return [
        f"{stamp_prefix}:00.100000000Z Initializing a V1 LLM engine "
        f"model='/hf/hub/models--local-inference-lab--M/snapshots/{snapshot}'",
        f"{stamp_prefix}:10.200000000Z Setting attention block size to {block} tokens",
        f"{stamp_prefix}:20.300000000Z Application startup complete.",
    ]


OLD_BOOT = "2026-10-24T03:20"      # readable by the windowed read: before the stop
NEW_BOOT = "2026-10-26T04:58"      # the live one: after it
STOPS_AT = "2026-10-24T10:00:33"   # docker's forward read gets no further


def _docker_double(started: str, *, serving_lines: int = 0,
                   calls: list | None = None):
    """A `run` double with docker's MEASURED log behaviour.

    `--since/--until` delivers only lines stamped before `STOPS_AT`, whatever
    the window asks for; `--tail n` delivers the last n lines of the whole
    log. Both boots are in the log and only one is in any given window.
    """
    log = (_boot_lines(OLD_BOOT, 800, "0ld" + "a" * 37)
           + [f"2026-10-24T09:5{i}:00.000000000Z serving" for i in range(5)]
           + _boot_lines(NEW_BOOT, 1600, "new" + "b" * 37)
           + [f"2026-10-26T06:0{i}:00.000000000Z serving"
              for i in range(min(serving_lines, 10))])

    def run(argv, **kw):
        if calls is not None:
            calls.append(list(argv[1:]))
        if argv[1] == "inspect":
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                "Id": "same", "Image": "image",
                "State": {"Running": True, "StartedAt": started}}), "")
        assert argv[1] == "logs"
        if "--since" in argv:
            kept = [ln for ln in log if ln[:len(STOPS_AT)] < STOPS_AT]
            i = argv.index("--since") + 1
            j = argv.index("--until") + 1
            kept = [ln for ln in kept
                    if argv[i][:19] <= ln[:19] <= argv[j][:19]]
            return subprocess.CompletedProcess(argv, 0, "\n".join(kept), "")
        depth = int(argv[argv.index("--tail") + 1])
        return subprocess.CompletedProcess(argv, 0, "\n".join(log[-depth:]), "")

    return run


def test_288_A_THE_EMPTY_WINDOW_IS_THE_WHOLE_PRE_FIX_ANSWER_AND_THE_FIX_READS_IT():
    """**THE DEFECT ON THE PRE-FIX CODE, AND THE FIX, ON ONE DOUBLE.**

    Pre-fix, `read_boot`'s log step was one windowed read whose text went
    straight to `parse_boot`; there was no second route, so the arm reproduces
    it by taking that one read and parsing it, exactly as the pre-fix line
    did. It raises on an empty string, which `read_boot` caught and published
    as `unavailable` with the exception's type -- the 3,069 rows.
    """
    from brain.engine_boot import UNAVAILABLE_BOOT_NOT_IN_LOG, parse_boot, read_boot

    started = NEW_BOOT + ":00.000000000Z"
    run = _docker_double(started)

    #: the pre-fix log step, verbatim in shape: one windowed read, parsed
    windowed = run(["docker", "logs", "--timestamps", "--since", started,
                    "--until", "2026-10-26T05:28:00+00:00", "x"], ).stdout
    assert windowed == "", "the double no longer reproduces the empty window"
    with pytest.raises(ValueError):
        parse_boot(windowed)

    #: and the fixed reader, same double, same container
    got = read_boot("engine", run=run)
    assert got["status"] == "verified", got
    assert got["block"] == 1600 and got["snapshot"].startswith("new")
    assert got["log_route"].startswith("end:"), got["log_route"]
    assert got["reason_code"] is None
    assert UNAVAILABLE_BOOT_NOT_IN_LOG  # the name the failing case uses


def test_288_B_THE_TAIL_ANSWERS_THE_WINDOW_IT_WAS_ASKED_AND_NOT_THE_NEWEST_BOOT():
    """**THE TRAP THE PRE-288 COMMENT REFUSED `--tail` OVER, now pinned.**

    Docker applies `--tail` BEFORE `--until`, so a tailed read can hand back a
    NEWER boot's lines for an OLDER boot's question, and `parse_boot` takes
    the last match it finds. Asked for the old boot, this must answer the old
    boot -- block 800 and the `0ld` snapshot -- although the newer one is in
    the same text and nearer the end of it.
    """
    from brain.engine_boot import read_boot

    started = OLD_BOOT + ":00.000000000Z"
    got = read_boot("engine", run=_docker_double(started))
    assert got["status"] == "verified", got
    assert got["block"] == 800, "the tail answered a boot nobody asked about"
    assert got["snapshot"].startswith("0ld")


def test_288_C_835_THE_FORWARD_READ_IS_NO_LONGER_MADE():
    """288 kept `--since` first because it was cheap and correct when docker's
    forward reader was healthy. 835: since the 2026-12-06 power cut it never
    was, and the end walk answers the healthy case too, so the forward read
    is not made at all and the route says `end:<depth>`."""
    from brain.engine_boot import read_boot

    calls: list[list[str]] = []
    started = OLD_BOOT + ":00.000000000Z"
    got = read_boot("engine", run=_docker_double(started, calls=calls))
    assert got["status"] == "verified" and got["log_route"].startswith("end:")
    logs = [c for c in calls if c[0] == "logs"]
    assert logs and all("--since" not in c for c in logs), logs


def test_288_D_A_BOOT_IN_NO_READABLE_LOG_SAYS_SO_IN_ONE_WORD():
    """The condition half: the boot is gone from every read the box can make.

    `boot_not_in_readable_log` is the reason code a give-up carries, and it is
    OUR word -- the row used to say `ValueError: boot identity unavailable`,
    which was also what "the engine is not running" said.
    """
    from brain.engine_boot import UNAVAILABLE_BOOT_NOT_IN_LOG, read_boot

    def run(argv, **kw):
        if argv[1] == "inspect":
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                "Id": "same", "Image": "image",
                "State": {"Running": True,
                          "StartedAt": "2026-10-26T04:58:00.000000000Z"}}), "")
        return subprocess.CompletedProcess(argv, 0, "", "")

    got = read_boot("engine", run=run)
    assert got["status"] == "unavailable"
    assert got["reason_code"] == UNAVAILABLE_BOOT_NOT_IN_LOG
    assert got["reason"].startswith("ValueError")


def test_288_E_THE_FIVE_REASONS_ARE_FIVE_WORDS_AND_NOT_ONE_EXCEPTION_TYPE():
    """`engine is not running` and `the boot is unreadable` were ONE string.

    Both raise `ValueError` inside `read_boot`, and the row carried the type
    alone, so 3,069 rows could not say which had happened. The codes are a
    closed vocabulary and this arm drives three of the five against the
    production entry point (the fourth and fifth are the no-container case and
    a docker call that fails, below).
    """
    from brain.engine_boot import (
        UNAVAILABLE_DOCKER,
        UNAVAILABLE_NO_CONTAINER,
        UNAVAILABLE_NOT_RUNNING,
        read_boot,
    )

    assert read_boot(None)["reason_code"] == UNAVAILABLE_NO_CONTAINER

    def stopped(argv, **kw):
        return subprocess.CompletedProcess(argv, 0, json.dumps({
            "Id": "same", "Image": "image",
            "State": {"Running": False,
                      "StartedAt": "2026-10-26T04:58:00.000000000Z"}}), "")
    got = read_boot("engine", run=stopped)
    assert got["status"] == "unavailable"
    assert got["reason_code"] == UNAVAILABLE_NOT_RUNNING

    def refuses(argv, **kw):
        raise subprocess.TimeoutExpired("docker", 2.0)
    assert read_boot("engine", run=refuses)["reason_code"] == UNAVAILABLE_DOCKER


def test_288_F_A_WINDOWED_READ_THAT_TIMES_OUT_DOES_NOT_TAKE_THE_FALLBACK_WITH_IT():
    """The windowed call is 1.035 s on this container's log -- about 646,000
    lines, 514,327 to the stopping point plus the 132,000 the tail reaches
    past it -- against a 2.0 s ceiling (measured 2026-10-29, gx10-1), so it is
    one slow day from raising
    `TimeoutExpired` -- and before 288 that exception would have propagated
    out of the route that exists for its failure."""
    from brain.engine_boot import read_boot

    inner = _docker_double(NEW_BOOT + ":00.000000000Z")

    def run(argv, **kw):
        if argv[1] == "logs" and "--since" in argv:
            raise subprocess.TimeoutExpired("docker", 2.0)
        return inner(argv, **kw)

    got = read_boot("engine", run=run)
    assert got["status"] == "verified" and got["log_route"].startswith("end:")


def test_288_G_A_LADDER_THAT_DELIVERS_LESS_AS_IT_GOES_DEEPER_STILL_LANDS():
    """**THE DEPTH LADDER IS NOT MONOTONE, measured**: `--tail 132000` reached
    2026-10-24T18:37:08Z and ran to the live line, `--tail 133000` collapsed
    to 128 lines ending at the stopping point. So "did this read reach back far
    enough" does not grow with the depth, and the ladder takes the first depth
    whose WINDOW PARSES rather than the first that looks deep enough.
    """
    from brain.engine_boot import read_boot
    from brain.log_end import END_WALK_DEPTHS

    started = NEW_BOOT + ":00.000000000Z"
    inner = _docker_double(started)
    collapse_at = END_WALK_DEPTHS[-1]

    def run(argv, **kw):
        if argv[1] == "logs" and "--tail" in argv:
            if int(argv[argv.index("--tail") + 1]) >= collapse_at:
                #: the deepest read seeks past the stopping point and hands
                #: back only the far side of it
                return subprocess.CompletedProcess(argv, 0, "\n".join(
                    _boot_lines(OLD_BOOT, 800, "0ld" + "a" * 37)), "")
        return inner(argv, **kw)

    got = read_boot("engine", run=run)
    assert got["status"] == "verified" and got["block"] == 1600


def test_288_H_THE_WINDOW_FILTER_KEEPS_AN_UNSTAMPED_CONTINUATION_WITH_ITS_LINE():
    """The loader's progress bars write bare carriage returns, so a split on
    `\\n` yields fragments carrying no stamp. A fragment is a continuation of
    the line before it; `stamp_of` returns None and the filter inherits,
    because None is not a time and is never treated as one."""
    from brain.engine_boot import stamp_of, window_lines

    begin = stamp_of("2026-10-26T05:00:00.000000000Z x")
    until = stamp_of("2026-10-26T05:30:00.000000000Z x")
    text = ("2026-10-26T04:00:00.000000000Z before\nbefore-fragment\n"
            "2026-10-26T05:10:00.000000000Z inside\ninside-fragment\n"
            "2026-10-26T06:00:00.000000000Z after\nafter-fragment")
    kept = window_lines(text, begin, until).split("\n")
    assert kept == ["2026-10-26T05:10:00.000000000Z inside", "inside-fragment"]
    assert stamp_of("not a stamp at all") is None
