"""365: the engine's identity is verified after its boot lines have rotated away.

The live shape, gx10-1 2026-11-05: container `qwen38-flash` up 7 days, its
boot in no log read the brain can make (docker's `--since` forward reader
stops at 288's power-cut entry; the deepest tail, 200,000 lines, no longer
reaches back), so `/health` read `unavailable` / `boot_not_in_readable_log`
and `engine_boot` was re-attempted on the 120 s cadence toward 30 attempts.

Every time here is DERIVED from one seeded instant (`_SEED`), never typed, so
`make test-clock` moves all of them together. Nothing calls real docker: the
`run` doubles below answer `docker inspect` and `docker logs` in the shapes
`read_boot` asks for.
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
    BOOT_WINDOW_MIN,
    KEPT_ABSENT,
    KEPT_CORRUPT,
    KEPT_MISMATCH,
    SOURCE_KEPT,
    SOURCE_LOG,
    UNAVAILABLE_BOOT_NOT_IN_LOG,
    KeptBoot,
    compare_boot,
    read_boot,
)

UTC = datetime.UTC
#: The one seeded instant every other time is derived from.
_SEED = datetime.datetime.now(UTC).replace(microsecond=0)
STARTED = _SEED - datetime.timedelta(days=7)
STARTED_S = STARTED.isoformat().replace("+00:00", ".725796191Z")
CID = "5d9efa00382d" + "0" * 52
LOCK = {"error": None, "repo": "local-inference-lab/M", "snapshot": "s" * 40}


def _stamp(at: datetime.datetime) -> str:
    return at.isoformat().replace("+00:00", ".000000000Z")


def _boot_text(at: datetime.datetime) -> str:
    return "\n".join([
        f"{_stamp(at)} Initializing a V1 LLM engine "
        f"model='/hf/hub/models--local-inference-lab--M/snapshots/{'s' * 40}'",
        f"{_stamp(at + datetime.timedelta(seconds=10))} "
        "Setting attention block size to 1600 tokens",
        f"{_stamp(at + datetime.timedelta(seconds=20))} Application startup complete.",
    ])


def _docker(*, cid: str = CID, started: str = STARTED_S, boot_in_log: bool,
            calls: list | None = None):
    """`docker inspect` answers the key; `docker logs` holds the boot or not."""
    begin = datetime.datetime.fromisoformat(started[:19] + "+00:00")

    def run(argv, **kw):
        if calls is not None:
            calls.append(argv[1])
        if argv[1] == "inspect":
            return subprocess.CompletedProcess(argv, 0, json.dumps({
                "Id": cid, "Image": "sha256:img",
                "State": {"Running": True, "StartedAt": started}}), "")
        text = _boot_text(begin + datetime.timedelta(seconds=30)) if boot_in_log else ""
        return subprocess.CompletedProcess(argv, 0, text, "")
    return run


def _verify(kept: KeptBoot, run, now: datetime.datetime | None = None):
    now = now or _SEED
    return kept.resolve(read_boot("qwen38-flash", run=run, now=now), now)


def test_365_A_A_LOG_WITHOUT_THE_BOOT_AND_A_MATCHING_RECORD_VERIFIES_AS_KEPT(tmp_path):
    kept = KeptBoot(tmp_path / "state" / "engine-boot-identity.json")
    first_read = STARTED + datetime.timedelta(minutes=BOOT_WINDOW_MIN + 1)
    got = _verify(kept, _docker(boot_in_log=True), first_read)
    assert got["status"] == "verified" and got["source"] == SOURCE_LOG
    assert kept.path.exists()

    got = _verify(kept, _docker(boot_in_log=False))
    assert got["status"] == "verified", got
    assert got["source"] == SOURCE_KEPT
    assert got["block"] == 1600 and got["snapshot"] == "s" * 40
    assert got["verified_at"] == first_read.isoformat()
    assert got["kept_age_s"] == (_SEED - first_read).total_seconds()
    assert compare_boot(got, 1600, LOCK)["warnings"] == []


@pytest.mark.parametrize("change", ["id", "started_at"])
def test_365_B_A_CHANGED_KEY_IS_UNAVAILABLE_AND_SETTLED(tmp_path, change):
    """Docker restarting the same container changes `StartedAt`; a recreate
    changes `Id`. Either way the record cannot vouch, and the verdict says no
    later read can succeed (`retryable: False`)."""
    kept = KeptBoot(tmp_path / "k.json")
    _verify(kept, _docker(boot_in_log=True), STARTED + datetime.timedelta(hours=1))
    later = (STARTED + datetime.timedelta(days=1)).isoformat().replace(
        "+00:00", ".1Z")
    run = (_docker(cid="f" * 64, boot_in_log=False) if change == "id"
           else _docker(started=later, boot_in_log=False))
    got = _verify(kept, run)
    assert got["status"] == "unavailable"
    assert got["reason_code"] == UNAVAILABLE_BOOT_NOT_IN_LOG
    assert got["kept_record"] == KEPT_MISMATCH
    assert got["retryable"] is False
    assert got["source"] is None


def test_365_C_NO_RECORD_IS_UNAVAILABLE_AS_TODAY(tmp_path):
    got = _verify(KeptBoot(tmp_path / "absent.json"), _docker(boot_in_log=False))
    assert got["status"] == "unavailable"
    assert got["reason_code"] == UNAVAILABLE_BOOT_NOT_IN_LOG
    assert got["reason"] == "ValueError: boot identity unavailable"
    assert got["kept_record"] == KEPT_ABSENT
    assert got["retryable"] is False
    #: 835: the warning names each field no source had, and why
    [warning] = compare_boot(got, 1600, LOCK)["warnings"]
    assert warning.startswith("engine boot verification unavailable: ")
    assert "block (log_empty)" in warning


def test_365_D_A_LOG_WITH_THE_BOOT_REWRITES_THE_RECORD(tmp_path):
    kept = KeptBoot(tmp_path / "k.json")
    kept.path.write_text(json.dumps({
        "version": 1, "container_id": "old", "started_at": "old",
        "image_id": "old", "block": 800, "repo": "o/o", "snapshot": "o",
        "verified_at": STARTED.isoformat()}))
    got = _verify(kept, _docker(boot_in_log=True))
    assert got["source"] == SOURCE_LOG
    rec = json.loads(kept.path.read_text())
    assert (rec["container_id"], rec["started_at"]) == (CID, STARTED_S)
    assert rec["block"] == 1600 and rec["verified_at"] == _SEED.isoformat()
    assert not [p for p in kept.path.parent.iterdir() if ".tmp." in p.name]
    assert "Env" not in rec and "Config" not in rec


@pytest.mark.parametrize("raw", ["{not json", "[]", '{"version": 1}',
                                 '{"version": 1, "container_id": 3}'])
def test_365_E_A_CORRUPT_RECORD_IS_ABSENT_AND_COUNTED(tmp_path, raw):
    kept = KeptBoot(tmp_path / "k.json")
    kept.path.write_text(raw)
    got = _verify(kept, _docker(boot_in_log=False))
    assert got["status"] == "unavailable"
    assert got["kept_record"] == KEPT_CORRUPT
    assert got["kept_corrupt"] == 1
    _verify(kept, _docker(boot_in_log=False))
    assert kept.corrupt == 2


def test_365_F_A_BOOT_STILL_LOADING_IS_NOT_SETTLED(tmp_path):
    """The cold load 288's bound exists for: the window is still open, so the
    missing startup line may yet be written and the probe keeps trying."""
    now = STARTED + datetime.timedelta(minutes=5)
    got = _verify(KeptBoot(tmp_path / "k.json"), _docker(boot_in_log=False), now)
    assert got["status"] == "unavailable" and got["retryable"] is True


# ------------------------------------------------- the probe, and the wiring


class _Store:
    def __init__(self):
        self.rows: list[dict] = []

    def append(self, table, value, *, writer):
        self.rows.append({"writer": writer, **value})
        return len(self.rows)


class _EngineBrain:
    """The real attribute names `BootProbes` reads, verifying through the
    production `read_boot` and `KeptBoot` against a docker double."""

    def __init__(self, kept: KeptBoot, run):
        self.config = SimpleNamespace(align=False)
        self.aligned = object()
        self.store = _Store()
        self.kept, self.run = kept, run
        self.calls: list[str] = []
        self.now = 0.0
        self.engine_verification = {"status": "pending", "warnings": []}

    async def _verify_engine_boot(self):
        self.engine_verification = compare_boot(
            self.kept.resolve(read_boot("e", run=self.run, now=_SEED), _SEED),
            1600, LOCK)

    async def _engine_boot_key(self):
        from brain.engine_boot import read_key
        return read_key("e", run=self.run)


@pytest.mark.asyncio
async def test_365_G_A_SETTLED_UNAVAILABLE_STOPS_THE_PROBE_AT_ONCE(tmp_path, caplog):
    calls: list[str] = []
    brain = _EngineBrain(KeptBoot(tmp_path / "k.json"),
                         _docker(boot_in_log=False, calls=calls))
    await brain._verify_engine_boot()          # the startup read
    startup_logs = calls.count("logs")
    probes = BootProbes(brain, period_s=120.0, tick_s=1.0, max_attempts=30,
                        clock=lambda: brain.now)
    with caplog.at_level(logging.INFO, logger="brain.boot_probes"):
        for i in range(40):
            brain.now = i * 120.0
            await probes.tick()
    snap = probes.snapshot()
    assert snap["gave_up"] == {ENGINE_BOOT: UNAVAILABLE_BOOT_NOT_IN_LOG}
    assert snap["attempts"].get(ENGINE_BOOT, 0) == 0, "it re-read a settled log"
    assert calls.count("logs") == startup_logs, "the log was read again"
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []
    rows = [r["json"] for r in brain.store.rows]
    assert len(rows) == 1 and rows[0]["gave_up"] is True and rows[0]["settled"] is True


@pytest.mark.asyncio
async def test_365_H_A_LATER_ENGINE_RESTART_RE_ARMS_AND_THE_FRESH_BOOT_LANDS(tmp_path):
    kept = KeptBoot(tmp_path / "k.json")
    brain = _EngineBrain(kept, _docker(boot_in_log=False))
    await brain._verify_engine_boot()
    probes = BootProbes(brain, period_s=120.0, tick_s=1.0, clock=lambda: brain.now)
    await probes.tick()
    assert ENGINE_BOOT in probes.gave_up
    restarted = (STARTED + datetime.timedelta(days=6)).isoformat().replace(
        "+00:00", ".5Z")
    brain.run = _docker(started=restarted, boot_in_log=True)
    brain.now = 120.0
    await probes.tick()
    assert brain.engine_verification["status"] == "verified"
    assert brain.engine_verification["source"] == SOURCE_LOG
    assert probes.gave_up == {} and ENGINE_BOOT in probes.recovered
    assert json.loads(kept.path.read_text())["started_at"] == restarted


@pytest.mark.asyncio
async def test_365_I_THE_BRAIN_WIRES_THE_RECORD_AND_SAYS_ITS_WARNING_ONCE(
        tmp_path, monkeypatch, caplog):
    """`Brain._verify_engine_boot` is the production wiring: `read_boot`, then
    `KeptBoot.resolve` on the configured path, then `compare_boot`; `/health`
    `engine_verification` carries `source` and `verified_at`."""
    import brain.engine_boot as eb
    from brain.app import Brain

    path = tmp_path / "k.json"
    run = {"r": _docker(boot_in_log=True)}
    monkeypatch.setattr(eb, "read_boot",
                        lambda c: read_boot(c, run=run["r"], now=_SEED))
    rows: list = []
    ns = SimpleNamespace(
        config=SimpleNamespace(engine_container="e", engine_boot_kept_path=str(path),
                               prefix_block=1600),
        block_size=None, engine_verification={"status": "pending", "warnings": []},
        _record_engine_boot=lambda v, **kw: rows.append(v))
    await Brain._verify_engine_boot(ns)
    assert ns.engine_verification["source"] == SOURCE_LOG
    assert ns.engine_verification["verified_at"] == json.loads(
        path.read_text())["verified_at"]

    run["r"] = _docker(boot_in_log=False)
    await Brain._verify_engine_boot(ns)
    assert ns.engine_verification["source"] == SOURCE_KEPT

    ns._engine_kept = KeptBoot(tmp_path / "none.json")
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="brain.app"):
        await Brain._verify_engine_boot(ns)
        await Brain._verify_engine_boot(ns)
    warns = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(warns) == 1, [r.getMessage() for r in warns]
    assert ns.engine_verification["status"] == "unavailable"
