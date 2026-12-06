"""BRIEF 835: the engine's boot verification does not depend on reading the
container's log FORWARD through a torn entry.

Measured on gx10-1, 2026-12-06 ~02:00Z (container `qwen38-flash`, StartedAt
01:10:43Z): `--since` gave 0 lines, `--tail 4000` and `--tail 4628` reached
back past StartedAt to the live end, `--tail 5000` collapsed to 372 lines of
the far side of the tear, ending at 00:43:12Z. The double below is that shape:
a current file the tail can read up to its own length, an older file ending
in a torn entry, and docker's forward reader stopping at the tear.

Every time here is derived from one seeded instant; no date literal.
"""
from __future__ import annotations

import datetime
import json
import logging
import subprocess
from types import SimpleNamespace

import pytest
from brain.boot_probes import ENGINE_BOOT, BootProbes
from brain.engine_boot import (
    UNAVAILABLE_BOOT_NOT_IN_LOG,
    KeptBoot,
    compare_boot,
    read_boot,
)

#: The closed vocabulary, spelled here so the arms run (red) on pre-835 code.
MISSING_NOT_IN_LOG = "not_in_boot_log"
MISSING_NOT_YET = "not_yet_in_log"
SOURCE_ARGV = "inspect_argv"
SOURCE_ENDPOINT = "endpoint"

UTC = datetime.UTC
_SEED = datetime.datetime.now(UTC).replace(microsecond=0)
STARTED = _SEED - datetime.timedelta(minutes=50)
CID = "6ba96e0b6457" + "0" * 52
SNAP = "7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram"
REPO = "local-inference-lab/Qwen3.8-Flash-Next-NVFP4"
MODEL_PATH = (f"/root/.cache/huggingface/hub/models--{REPO.replace('/', '--')}"
              f"/snapshots/{SNAP}")
LOCK = {"error": None, "repo": REPO, "snapshot": SNAP}


def _z(at: datetime.datetime) -> str:
    return at.astimezone(UTC).isoformat().replace("+00:00", ".000000000Z")


def _at(seconds: float) -> datetime.datetime:
    return STARTED + datetime.timedelta(seconds=seconds)


def _boot(*, block: bool = True, torn_inside: bool = False) -> list[str]:
    """This boot's lines in the live engine's own shapes (gx10-1, 12-06)."""
    lines = [
        f"{_z(_at(20))} (EngineCore pid=180) INFO [core.py:122] Initializing a "
        f"V1 LLM engine (v0.1.dev20073+g8e685d198) with config: "
        f"model='{MODEL_PATH}', speculative_config=None, revision=None",
    ]
    if torn_inside:
        #: a stamp-shaped prefix that does not parse, and undecodable bytes
        lines.append(_z(_at(30))[:15] + "��(Worker pid=2")
    if block:
        lines.append(f"{_z(_at(491))} (Worker pid=254) INFO [interface.py:915] "
                     "Setting attention block size to 1600 tokens to ensure that "
                     "attention page size is >= mamba page size.")
    lines.append(f"{_z(_at(536))} (APIServer pid=1) INFO:     "
                 "Application startup complete.")
    return lines


class _TornDocker:
    """docker with the measured torn-log behaviour.

    `current` is the newest json file: `--tail n` for n <= its length is its
    last n lines. Past it, the read seeks into the older file and stops at
    its torn last entry, handing back only the far side (the 5000 -> 372
    collapse). `--since` stops at the tear: nothing of this boot.
    """

    def __init__(self, current: list[str], *, argv: bool = True) -> None:
        self.old = [f"{_z(_at(-3600 - 10 * i))} (APIServer pid=1) serving"
                    for i in range(400)][::-1]
        self.old.append(_z(_at(-1800))[:13] + "�")       # the torn entry
        self.current = current
        self.argv = argv
        self.calls: list[list[str]] = []

    def run(self, argv, **kw):
        self.calls.append(list(argv[1:]))
        if argv[1] == "inspect":
            got = {"Id": CID, "Image": "sha256:img",
                   "State": {"Running": True, "StartedAt": _z(STARTED)}}
            if self.argv and "Args" in argv[3]:
                got.update(Path="vllm", Args=["serve", MODEL_PATH, "--api-key",
                                              "not-a-real-key", "--port", "18300"])
            return subprocess.CompletedProcess(argv, 0, json.dumps(got), "")
        assert argv[1] == "logs"
        if "--since" in argv:
            return subprocess.CompletedProcess(argv, 0, "", "")
        n = int(argv[argv.index("--tail") + 1])
        if n <= len(self.current):
            text = "\n".join(self.current[-n:])
        else:
            text = "\n".join(self.old[-min(len(self.old), n - len(self.current)):])
        return subprocess.CompletedProcess(argv, 0, text, "")


def _current(*, before: int = 300, after: int = 2200, **boot) -> list[str]:
    """The newest file: lines from an earlier start of the same container
    (before StartedAt), this boot, then serving lines to the end. 2,500+
    lines, so 1,000 and 2,000 are healthy and 4,000 collapses."""
    pre = [f"{_z(_at(-600 + i))} (APIServer pid=1) earlier" for i in range(before)]
    post = [f"{_z(_at(600 + i))} (APIServer pid=1) serving" for i in range(after)]
    return pre + _boot(**boot) + post


def test_835_A_A_TORN_ENTRY_BEFORE_THIS_BOOT_STILL_VERIFIES():
    """Main: `unavailable / boot_not_in_readable_log` (every `TAIL_DEPTHS`
    rung seeks past the tear; `--since` stops at it)."""
    docker = _TornDocker(_current(torn_inside=True))
    got = read_boot("qwen38-flash", run=docker.run, now=_SEED)
    assert got["status"] == "verified", got
    assert (got["repo"], got["snapshot"], got["block"]) == (REPO, SNAP, 1600)
    src = got["field_sources"]
    assert src["repo"] == src["snapshot"] == SOURCE_ARGV
    assert src["block"].startswith("end:") and src["block"] == got["log_route"]
    #: the walk stopped short of the tear and reached back past StartedAt
    depth = int(got["log_route"].split(":")[1])
    assert depth <= len(docker.current)
    assert got["log_torn"] is True
    #: the unparseable line inside the window was skipped, not fatal
    assert got["log_skipped"] == 1
    #: the forward read is never made, and argv never leaves the reader
    assert not any("--since" in c for c in docker.calls)
    assert "not-a-real-key" not in json.dumps(got)
    verdict = compare_boot(got, 1600, LOCK)
    assert verdict["block_agrees"] is True and verdict["lock_agrees"] is True
    assert verdict["warnings"] == []


def test_835_B_THE_ENDPOINT_IS_THE_SECOND_SOURCE_AND_ITS_BUILD_IS_KEPT():
    """No argv model: the engine's `/v1/models` gives the model and that it
    serves; the log gives only the block."""
    docker = _TornDocker(_current(), argv=False)
    ident = {"reachable": True, "repo": REPO, "snapshot": SNAP,
             "version": "0.1.dev20073+g8e685d198"}
    got = read_boot("qwen38-flash", run=docker.run, now=_SEED,
                    endpoint=lambda: ident)
    assert got["status"] == "verified", got
    src = got["field_sources"]
    assert src["repo"] == src["snapshot"] == src["served"] == SOURCE_ENDPOINT
    assert src["block"].startswith("end:")
    assert got["engine_version"] == ident["version"]
    assert got["endpoint_reachable"] is True


def _no_block_docker() -> _TornDocker:
    return _TornDocker(_current(block=False))


def test_835_C_A_FIELD_TRULY_MISSING_IS_NAMED_WITH_WHY():
    got = read_boot("qwen38-flash", run=_no_block_docker().run, now=_SEED)
    assert got["status"] == "unavailable"
    assert got["reason_code"] == UNAVAILABLE_BOOT_NOT_IN_LOG
    assert got["missing"] == {"block": MISSING_NOT_IN_LOG}
    #: what WAS had is still carried
    assert (got["repo"], got["snapshot"]) == (REPO, SNAP)
    warnings = compare_boot(got, 1600, LOCK)["warnings"]
    assert warnings == [f"engine boot verification unavailable: block ({MISSING_NOT_IN_LOG})"]


@pytest.mark.asyncio
async def test_835_D_THE_BRAIN_SAYS_IT_ONCE_PER_BOOT_AT_WARNING(
        tmp_path, monkeypatch, caplog):
    """Three verifications of one boot, a different warning between them:
    the missing-field warning is a WARNING once and INFO after."""
    import brain.engine_boot as eb
    from brain.app import Brain

    docker = {"d": _no_block_docker()}
    monkeypatch.setattr(eb, "read_boot",
                        lambda c: read_boot(c, run=docker["d"].run, now=_SEED))
    rows: list = []
    ns = SimpleNamespace(
        config=SimpleNamespace(engine_container="e", prefix_block=1600,
                               engine_boot_kept_path=str(tmp_path / "k.json")),
        block_size=None, engine_verification={"status": "pending", "warnings": []},
        _record_engine_boot=lambda v, **kw: rows.append(v))
    with caplog.at_level(logging.INFO, logger="brain.app"):
        await Brain._verify_engine_boot(ns)
        docker["d"] = _TornDocker([])          # a different verdict between
        await Brain._verify_engine_boot(ns)
        docker["d"] = _no_block_docker()
        await Brain._verify_engine_boot(ns)
    said = [r.getMessage() for r in caplog.records
            if r.levelno >= logging.WARNING
            and f"block ({MISSING_NOT_IN_LOG})" in r.getMessage()]
    assert said == [f"engine verification: engine boot verification "
                    f"unavailable: block ({MISSING_NOT_IN_LOG})"], said
    assert rows[-1]["missing"] == {"block": MISSING_NOT_IN_LOG}
    infos = [r for r in caplog.records if r.levelno == logging.INFO
             and f"block ({MISSING_NOT_IN_LOG})" in r.getMessage()]
    assert len(infos) == 1, "the third read of the same boot is said at INFO"


def test_835_E_THE_ROW_CARRIES_THE_FIELD_AND_ITS_SOURCES(tmp_path):
    from brain.app import ENGINE_BOOT_VERIFIED_EVENT, Brain

    class _Store:
        def __init__(self):
            self.rows: list[dict] = []

        def append(self, table, value, *, writer):
            self.rows.append(value)
            return len(self.rows)

    ns = SimpleNamespace(store=_Store())
    verdict = compare_boot(read_boot("e", run=_no_block_docker().run, now=_SEED),
                           1600, LOCK)
    Brain._record_engine_boot(ns, verdict, lock=LOCK, pin=1600)
    row = next(r["json"] for r in ns.store.rows
               if r["json"]["event"] == ENGINE_BOOT_VERIFIED_EVENT)
    assert row["missing_fields"] == {"block": MISSING_NOT_IN_LOG}
    assert row["field_sources"]["snapshot"] == SOURCE_ARGV
    assert row["log_torn"] is True


class _LoadingBrain:
    """The real chain (`read_boot`, `KeptBoot.resolve`, `compare_boot`) on a
    probe clock: an engine whose boot never writes a block line, read while
    its window is open."""

    def __init__(self, tmp_path) -> None:
        self.config = SimpleNamespace(align=False)
        self.aligned = object()
        self.now = 0.0
        self.store = SimpleNamespace(rows=[], append=lambda t, v, *, writer: None)
        self.kept = KeptBoot(tmp_path / "k.json")
        self.docker = _no_block_docker()
        self.tried: list[float] = []
        self.engine_verification = {"status": "pending", "warnings": []}

    async def _verify_engine_boot(self) -> None:
        self.tried.append(self.now)
        at = STARTED + datetime.timedelta(seconds=60 + self.now)
        self.engine_verification = compare_boot(
            self.kept.resolve(read_boot("e", run=self.docker.run, now=at), at),
            1600, LOCK)


@pytest.mark.asyncio
async def test_835_F_A_FIELD_STILL_MISSING_BACKS_OFF_INSTEAD_OF_EVERY_120_S(tmp_path):
    """Main: an attempt every 120 s for the whole open window (15 of them).
    Here the wait doubles with each attempt that ends with the field still
    missing."""
    brain = _LoadingBrain(tmp_path)
    probes = BootProbes(brain, period_s=120.0, tick_s=10.0, max_attempts=30,
                        clock=lambda: brain.now)
    for i in range(0, 1700 // 10):
        brain.now = float(i * 10)
        await probes.tick()
    gaps = [b - a for a, b in zip(brain.tried, brain.tried[1:], strict=False)]
    assert gaps == [240.0, 480.0, 960.0], brain.tried
    assert brain.engine_verification["missing"] == {"block": MISSING_NOT_YET}
    assert probes.snapshot()["backoff_s"] == {ENGINE_BOOT: 1920.0}
