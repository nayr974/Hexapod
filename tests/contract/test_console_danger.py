"""Task 116: the console's danger ops (RYAN-DECISIONS 23).

The wipe erases "Conversation + Mind + Faces + Names, but not any settings or
config". Every test here checks both halves: what went, and that the settings
and config did NOT. The detached process's body (`run_wipe`) is driven with a
recording `systemctl`, so the stop, erase, start order is asserted, including
the start that must happen when the erase fails.

The robot app restart is the daemon's two-call way back, driven against a
stub daemon whose states move the way the real one's did on 2026-09-28
(CLAUDE.md: `null` between the stop and the start, ERROR needing a second
stop, a state stuck at "stopping").
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from brain.console import danger, mount_console
from brain.store import Store
from brain.tools import enrolment, memory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from perception.persons import AnonLedger, Person, Prototype
from perception.persons_store import LedgerStore

from perception import mint_crops as mc

TOKEN = "console-token-for-the-tests"
NOW = 1_790_000_000.0


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def _vector(i: int) -> np.ndarray:
    v = np.zeros(512, dtype=np.float32)
    v[i] = 1.0
    return v


def _fill(store: Store, mints: Path) -> None:
    """A store with something in every erased and every kept place."""
    ledger = AnonLedger()
    for i, pid in enumerate(("aa11bb", "cc22dd")):
        ledger.persons[pid] = Person(pid=pid, first_seen=NOW, last_seen=NOW, prototypes=[
            Prototype(bucket=(0, 0, 0), vector=_vector(i), ts=NOW, quality=None)])
    LedgerStore(store, wall=lambda: NOW).save(ledger, NOW)
    enrolment.write_enrolment(store, name="Ryan", pid="cc22dd", anon="anon:cc22dd")
    crops = mc.MintCrops(mints)
    assert crops.capture("aa11bb", np.full((1080, 1920, 3), 90, dtype=np.uint8),
                         (820, 380, 1020, 640))
    assert crops.flush()
    crops.close()
    for text in ("the zebra word", "another line"):
        store.append("turns", {"session_id": "reachy", "role": "user", "text": text,
                               "source": "voice"}, writer="brain.turn")
    store.append("runs", {"run_id": "r1", "session_id": "reachy", "state": "FINAL"},
                 writer="brain.turn")
    for key in ("mind.mood", "curiosity.some-slug", "enrolment.provisional",
                "history.summary.reachy", "room_now"):
        store.set("state", key, {"json": {"x": 1}}, writer="test")
    # Task 124: a fact the robot learned about a person, by the memory tool's
    # own key builder and writer (`remember_fact` calls both).
    memory._upsert_state(store, memory.fact_key("Ryan", "likes", "black coffee"),
                         {"fact": "black coffee", "last_seen": "2026-09-30T00:00:00Z"})
    for key in ("mute", "volume", "stt_substitutions", "rest", "integration.slack"):
        store.set("state", key, {"json": {"keep": True}}, writer="test")
    store.set("entities", "obj:desk:9", {"kind": "object", "label": "desk"},
              writer="perception.objects")
    store.append("ledger", {"source": "console", "json": {"event": "x"}}, writer="test")


@pytest.fixture
def rig(tmp_path: Path):
    app = FastAPI()
    with Store.open(tmp_path / "hexapod.db") as store:
        store.day_boundary(writer="test", session_id="reachy")
        api = mount_console(app, store=store, token=TOKEN, mint_crops_dir=tmp_path / "mints",
                            serve_static=False, seed_knobs=True)
        api.wipe_backup_dir = tmp_path / "backups"
        api.wipe_log = tmp_path / "wipe.log"
        launched: list[list[str]] = []
        api.danger_launch = lambda argv: (launched.append(argv) or (0, "Running as unit"))
        api.pi_sleep = lambda _s: None
        app.state.console = api
        with TestClient(app) as client:
            yield client, store, tmp_path, api, launched


# ------------------------------------------------------------------ the plan


def test_the_dry_run_counts_what_goes_and_what_stays(rig) -> None:
    client, store, tmp, _api, launched = rig
    _fill(store, tmp / "mints")
    r = client.post("/api/danger/wipe", headers=auth(), json={"dry_run": True})
    assert r.status_code == 200, r.text
    plan = r.json()
    erase = plan["erase"]
    assert erase["turns"] == 2 and erase["runs"] == 1
    assert erase["entities.person"] == 3          # two anon + id:Ryan
    assert erase["face_prototypes"] == 2 and erase["mint_crop_dirs"] == 1
    # Five seeded keys plus `perception.persons`, perception's own ledger row
    # (written by `LedgerStore.save` above), which must go too, or perception
    # would load the wiped people back from it. And (task 124) the memory
    # tool's `fact.` row, the seventh.
    assert erase["state"] == 7
    # `schema_version` lives in `state` and matches no erase prefix: the
    # keep-by-default design is what protects it.
    assert plan["kept_state_by_prefix"]["schema_version"] == 1
    assert plan["kept"]["knobs"] > 0 and plan["kept"]["entities.other"] == 1
    assert plan["kept_state_by_prefix"]["mute"] == 1
    assert plan["kept_state_by_prefix"]["integration"] == 1
    assert "curiosity" not in plan["kept_state_by_prefix"]
    # Kept keys are counted by prefix and never listed: a slug is his words.
    assert "some-slug" not in json.dumps(plan)
    assert plan["confirm_phrase"] == f"wipe {plan['total']}"
    assert launched == [], "a dry run started something"


# ----------------------------------------------------------------- the erase


def test_the_wipe_erases_the_scope_and_keeps_every_setting(rig) -> None:
    _client, store, tmp, _api, _launched = rig
    _fill(store, tmp / "mints")
    knobs_before = store.query("knobs", limit=500)
    total = danger.plan(store._conn, tmp / "mints")["total"]
    result = danger.execute(store._conn, expected_total=total, mint_dir=tmp / "mints",
                            backup_dir=tmp / "backups")
    assert all(n == 0 for n in result["left_after"].values()), result["left_after"]
    assert store.query("turns", limit=10) == []
    hits = store._conn.execute(
        "SELECT COUNT(*) FROM turns_fts WHERE turns_fts MATCH 'zebra'").fetchone()[0]
    assert hits == 0, "the search index still finds a wiped turn"
    assert store.get("entities", "id:Ryan") is None
    assert store.get("entities", "obj:desk:9")["label"] == "desk"
    for key in ("mute", "volume", "stt_substitutions", "rest", "integration.slack"):
        assert store.get("state", key) is not None, key
    for key in ("mind.mood", "curiosity.some-slug", "room_now", "perception.persons",
                memory.fact_key("Ryan", "likes", "black coffee")):
        assert store.get("state", key) is None, key
    assert store.get("state", "schema_version") is not None
    assert store.query("knobs", limit=500) == knobs_before
    # RYAN-DECISIONS 25: the ledger goes whole, and recall's index of it with
    # it (`ledger_fts` itself is gone since migration 0030, brief 797).
    assert store.query("ledger", limit=500) == []
    assert store._conn.execute("SELECT COUNT(*) FROM ledger_recall_fts").fetchone()[0] == 0
    assert not any((tmp / "mints").iterdir())
    # The backup holds what was erased, and was written before the erase.
    backup = Path(result["backup"]["path"])
    copy = Store.open(backup)
    try:
        assert len(copy.query("turns", limit=10)) == 2
        assert copy.get("entities", "id:Ryan")["label"] == "Ryan"
        assert len(copy.query("ledger", limit=500)) > 0, "the backup is the ledger's record"
    finally:
        copy.close()


def test_the_ledger_is_erased_whole_and_its_growth_never_moves_the_phrase(rig) -> None:
    """RYAN-DECISIONS 25. Perception writes ledger rows every second, so the
    ledger is outside the confirmed total: a row landing between the dry run
    and the erase changes neither the phrase nor the recount, and it goes too."""
    _client, store, tmp, _api, _launched = rig
    _fill(store, tmp / "mints")
    before = danger.plan(store._conn, tmp / "mints")
    assert before["erase_whole"]["ledger"] > 0 and "ledger" not in before["kept"]
    store.append("ledger", {"source": "perception", "json": {"event": "tick"}},
                 writer="perception.tick")
    after = danger.plan(store._conn, tmp / "mints")
    assert after["confirm_phrase"] == before["confirm_phrase"]
    assert after["erase_whole"]["ledger"] == before["erase_whole"]["ledger"] + 1
    result = danger.execute(store._conn, expected_total=before["total"],
                            mint_dir=tmp / "mints", backup_dir=tmp / "backups")
    assert result["left_after"]["ledger"] == 0
    freelist = store._conn.execute("PRAGMA freelist_count").fetchone()[0]
    assert freelist == 0, "the erased rows' pages were not vacuumed"


def test_a_wipe_whose_count_moved_erases_nothing_and_writes_no_backup(rig) -> None:
    _client, store, tmp, _api, _launched = rig
    _fill(store, tmp / "mints")
    total = danger.plan(store._conn, tmp / "mints")["total"]
    store.append("turns", {"session_id": "reachy", "role": "user", "text": "late",
                           "source": "voice"}, writer="brain.turn")
    with pytest.raises(danger.WipeRefused):
        danger.execute(store._conn, expected_total=total, mint_dir=tmp / "mints",
                       backup_dir=tmp / "backups")
    assert len(store.query("turns", limit=10)) == 3
    assert not (tmp / "backups").exists()


def test_the_detached_body_stops_both_and_always_starts_both(tmp_path: Path) -> None:
    calls: list[list[str]] = []
    lines: list[str] = []
    with Store.open(tmp_path / "h.db") as store:
        _fill(store, tmp_path / "mints")
        total = danger.plan(store._conn, tmp_path / "mints")["total"]
    ok = danger.run_wipe(db=tmp_path / "h.db", mint_dir=tmp_path / "mints",
                         backup_dir=tmp_path / "b", expected_total=total,
                         log_line=lines.append,
                         systemctl=lambda a: (calls.append(a) or 0))
    assert ok and lines[-1] == danger.WIPE_OK
    assert calls == [["stop", "perception.service"], ["stop", "brain.service"],
                     ["start", "perception.service"], ["start", "brain.service"]]

    # A unit that will not stop: nothing is erased, and both are STILL started.
    calls.clear()
    lines.clear()
    with Store.open(tmp_path / "h.db") as store:
        store.append("turns", {"session_id": "reachy", "role": "user", "text": "kept",
                               "source": "voice"}, writer="brain.turn")
    ok = danger.run_wipe(db=tmp_path / "h.db", mint_dir=None, backup_dir=tmp_path / "b",
                         expected_total=1, log_line=lines.append,
                         systemctl=lambda a: (calls.append(a)
                                              or (1 if a == ["stop", "brain.service"] else 0)))
    assert not ok and lines[-1] == danger.WIPE_FAILED
    assert calls[-2:] == [["start", "perception.service"], ["start", "brain.service"]]
    with Store.open(tmp_path / "h.db") as store:
        assert len(store.query("turns", limit=10)) == 1


def test_the_verdict_is_read_from_the_last_runs_anchored_lines(tmp_path: Path) -> None:
    log = tmp_path / "wipe.log"
    assert danger.read_verdict(log)["state"] == "none"
    log.write_text("begin 1\nWIPE_OK\nbegin 2\nstop x rc=0\n", encoding="utf-8")
    assert danger.read_verdict(log)["state"] == "running", "an old run's OK was read"
    log.write_text("begin 1\nWIPE_OK\nbegin 2\nERROR x\nWIPE_FAILED\n", encoding="utf-8")
    assert danger.read_verdict(log)["state"] == "failed"


# ------------------------------------------------------------------ the route


def test_the_route_launches_only_on_the_plans_own_phrase(rig) -> None:
    client, store, tmp, api, launched = rig
    _fill(store, tmp / "mints")
    plan = client.post("/api/danger/wipe", headers=auth(), json={"dry_run": True}).json()
    wrong = client.post("/api/danger/wipe", headers=auth(),
                        json={"confirm": f"wipe {plan['total'] + 1}"})
    assert wrong.status_code == 409 and launched == []
    assert client.post("/api/danger/wipe", headers=auth(), json={}).status_code == 422
    assert client.post("/api/danger/wipe", json={"dry_run": True}).status_code == 401
    ok = client.post("/api/danger/wipe", headers=auth(), json={"confirm": plan["confirm_phrase"]})
    assert ok.status_code == 202, ok.text
    (argv,) = launched
    assert argv[:4] == ["systemd-run", "--user", f"--unit={ok.json()['unit']}", "--collect"]
    assert argv[argv.index("--expect") + 1] == str(plan["total"])
    assert argv[argv.index("--db") + 1] == str(store.path)
    # The route erased nothing itself: the detached process does that.
    assert len(store.query("turns", limit=10)) == 2
    row = store.query("ledger", where={"source": "console"}, order="id desc", limit=1)[0]
    assert row["json"]["event"] == "wipe_launch" and row["json"]["total"] == plan["total"]
    api.wipe_log.write_text("begin now\nWIPE_OK\n", encoding="utf-8")
    assert client.get("/api/danger/wipe", headers=auth()).json()["state"] == "ok"


def test_a_second_wipe_from_the_same_brain_is_refused(rig) -> None:
    """Task 124. The unit name is per-second, so two confirms a few seconds
    apart launched two wipes into one log."""
    client, store, tmp, api, launched = rig
    _fill(store, tmp / "mints")
    phrase = client.post("/api/danger/wipe", headers=auth(), json={"dry_run": True}).json()
    ok = client.post("/api/danger/wipe", headers=auth(), json={"confirm": phrase["confirm_phrase"]})
    assert ok.status_code == 202
    again = client.post("/api/danger/wipe", headers=auth(),
                        json={"confirm": phrase["confirm_phrase"]})
    assert again.status_code == 409 and len(launched) == 1
    assert again.json()["error"]["detail"]["launched"] == ok.json()["unit"]


def test_a_launched_wipe_never_reads_as_the_last_ones_ok(rig) -> None:
    """Task 124. A wipe that dies before its first line used to leave the
    previous run's WIPE_OK as the verdict. The route's own launch line starts
    the new run."""
    client, store, tmp, api, _launched = rig
    _fill(store, tmp / "mints")
    api.wipe_log.write_text("begin earlier\nWIPE_OK\n", encoding="utf-8")
    phrase = client.post("/api/danger/wipe", headers=auth(), json={"dry_run": True}).json()
    assert client.post("/api/danger/wipe", headers=auth(),
                       json={"confirm": phrase["confirm_phrase"]}).status_code == 202
    status = client.get("/api/danger/wipe", headers=auth()).json()
    assert status["state"] == "running" and status["lines"][0].startswith("launch hexapod-wipe-")


# ---------------------------------------------------------- the app restart


class Daemon:
    """The Pi daemon's four routes as a state machine."""

    def __init__(self, script: list[Any]) -> None:
        self.script = list(script)       # states `current-app-status` answers, in turn
        self.calls: list[tuple[str, str]] = []

    def __call__(self, base: str, path: str, method: str = "GET"):
        self.calls.append((method, path.rsplit("/", 1)[-1]))
        if path.endswith("current-app-status"):
            state = self.script.pop(0) if len(self.script) > 1 else self.script[0]
            return 200, (None if state is None else {"state": state})
        return 200, {"ok": True}


def _restart(client, daemon, **extra):
    client.app.state.console.pi_call = daemon
    return client.post("/api/robot/app_restart", headers=auth(), json=extra)


def test_the_app_restart_is_the_two_call_way_back(rig) -> None:
    client, *_ = rig
    daemon = Daemon(["running", "stopping", None, "starting", "running"])
    r = _restart(client, daemon)
    assert r.status_code == 200, r.text
    posts = [c for c in daemon.calls if c[0] == "POST"]
    assert posts == [("POST", "stop-current-app"), ("POST", "body")]
    stop_i = daemon.calls.index(("POST", "stop-current-app"))
    start_i = daemon.calls.index(("POST", "body"))
    assert any(c == ("GET", "current-app-status") for c in daemon.calls[stop_i:start_i]), \
        "the start was not preceded by a status read after the stop"


def test_an_app_held_in_error_is_stopped_a_second_time(rig) -> None:
    client, *_ = rig
    daemon = Daemon(["running", "error", None, "running"])
    assert _restart(client, daemon).status_code == 200
    assert [c for c in daemon.calls if c[0] == "POST"][:2] == [
        ("POST", "stop-current-app"), ("POST", "stop-current-app")]


def test_a_wedged_stop_names_the_sudo_repair_and_never_starts(rig) -> None:
    client, *_ = rig
    daemon = Daemon(["running", "stopping"])
    r = _restart(client, daemon)
    assert r.status_code == 502
    detail = r.json()["error"]["detail"]
    assert detail["repair"] == danger.WEDGE_REPAIR
    assert ("POST", "body") not in daemon.calls


def test_the_app_restart_waits_for_a_run_in_flight_unless_forced(rig) -> None:
    client, store, *_ = rig
    store.append("runs", {"run_id": "rX", "session_id": "reachy", "state": "STREAMING"},
                 writer="brain.turn")
    daemon = Daemon(["running", None, "running"])
    held = _restart(client, daemon)
    assert held.status_code == 409 and held.json()["error"]["detail"]["runs"] == ["rX"]
    assert daemon.calls == []
    # A finished run leaves its STREAMING row behind; only the latest state counts.
    store.append("runs", {"run_id": "rX", "session_id": "reachy", "state": "FINAL"},
                 writer="brain.turn")
    assert _restart(client, Daemon(["running", None, "running"])).status_code == 200
    store.append("runs", {"run_id": "rY", "session_id": "reachy", "state": "PENDING"},
                 writer="brain.turn")
    assert _restart(client, Daemon(["running", None, "running"]), force=True).status_code == 200


def test_an_unreachable_daemon_is_reported_and_nothing_is_sent(rig) -> None:
    client, *_ = rig
    calls: list[str] = []

    def down(base, path, method="GET"):
        calls.append(method)
        return None, "URLError: refused"

    client.app.state.console.pi_call = down
    r = client.post("/api/robot/app_restart", headers=auth(), json={})
    assert r.status_code == 502 and "did not answer" in r.json()["error"]["message"]
    assert calls == ["GET"]


def test_the_app_restart_fails_when_another_app_is_running(rig) -> None:
    """Task 124. `running` is not enough; when the daemon names the app, it must
    be the one asked for."""
    client, *_ = rig

    class Named(Daemon):
        def __call__(self, base, path, method="GET"):
            status, body = super().__call__(base, path, method)
            if isinstance(body, dict) and body.get("state") == "running":
                body = {**body, "info": {"name": "some_other_app"}}
            return status, body

    r = _restart(client, Named([None, None, "running"]))
    assert r.status_code == 502 and "some_other_app" in r.json()["error"]["message"]
    fine = _restart(client, Named.__bases__[0]([None, None, "running"]))
    assert fine.status_code == 200 and fine.json()["app_confirmed"] is False


def test_a_second_app_restart_while_one_runs_is_refused(rig) -> None:
    """Task 124. Two interleaved stop/start sequences are how the daemon wedges.
    A restart in flight holds `app_restart_lock`; one that finds it held is 409
    and sends the daemon nothing."""
    client, _store, _tmp, api, _launched = rig

    class Held:
        def locked(self) -> bool:
            return True

    real = api.app_restart_lock
    api.app_restart_lock = Held()
    daemon = Daemon([None, None, "running"])
    try:
        r = _restart(client, daemon)
    finally:
        api.app_restart_lock = real
    assert r.status_code == 409 and daemon.calls == []
    assert _restart(client, Daemon([None, None, "running"])).status_code == 200
