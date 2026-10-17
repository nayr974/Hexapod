"""Task 219 step 4(a): a log-only sink retries the socket, and the tool orders the restart.

THE DEFECT THESE ARMS WERE WRITTEN AGAINST, measured rather than imagined
(`docs/results/218-...md` section 6.4, the ruling in
`docs/tasks/219-...md` "Amendments ruled 2026-10-17 22:12Z"):

On 2026-10-17 a `systemctl --user restart brain.service perception.service`
restarted both IN ONE COMMAND. The brain owns `/run/user/1000/hexapod` through
`RuntimeDirectory=hexapod` (`deploy/brain.service:234`) and no unit sets
`RuntimeDirectoryPreserve`, so systemd's default `no` deleted the directory --
and the store socket in it -- at the brain's STOP. Perception started 0 s later
inside that window; `open_ledger` connects ONCE per process and returned a
`LogLedger`; and perception then TICKED NORMALLY INTO THE LOG for 12.5
minutes. 1,662 `perception.tick` INFO lines, ERROR 0, write-failure warnings 0,
`frame.jpg` and `faces.json` still written, healthy on every surface but the
only one that mattered, until a SECOND HUMAN RESTART ended it at 19:39:09Z.
Ledger rows with `source='perception'` in [19:26:39, 19:39:12): **3** (the old
process's shutdown), against 564 in the 12.5 minutes before and 1,513 after.

WHAT EACH ARM BELOW WOULD FAIL ON, because a green whose red nobody can state
is a green-first arm:

  * `..._two_causes_are_two_classes` -- reds if `open_ledger` returns one class
    for both causes (which is the pre-fix tree: `LogLedger` either way).
  * `..._the_disabled_cause_spends_no_connect` -- reds if the disabled branch
    (`PERCEPTION_STORE_SOCKET` empty, every `--record`/`--replay` cell) starts
    polling; the control in the same arm reds if the connect counter is blind.
  * `..._upgrades_when_the_socket_answers` -- reds on the pre-fix tree, where
    the store holds ZERO rows after the socket appears. THE RULING'S NAMED
    ARM, and it asserts rows IN A REAL STORE behind a REAL unix socket.
  * `..._the_upgrade_row_is_written_once` -- reds if the socket is not latched
    and `_upgrade` runs per write (50 `store_upgraded` rows instead of one).
  * `..._not_before_the_cadence_is_due` -- reds if a connect is spent per write
    (attempts 100 instead of 1) or if the cadence never fires (attempts 0).
  * `..._only_when_a_row_lands` -- reds if the upgrade is committed on a
    successful `connect(2)` alone. The fixture is a REAL listener that accepts
    and closes without replying, so the write really fails.
  * `..._the_degraded_sink_says_so_on_the_summary_row` -- reds on the pre-fix
    tree, whose `tick_summary` carried `store: null` and
    `faults.store_writes: 0` for all 12.5 minutes.
  * the four tool arms -- red if perception is restarted before the socket
    answers, if a never-answering socket exits 0, if the probe is satisfied by
    a FILE existing, or if a unit name is taken on trust.

NOTHING HERE TOUCHES A SERVICE. The tool is driven with `--dry-run`, which
prints the two `systemctl` commands and runs neither, and with `--wait-only`,
which restarts nothing at all. Every socket is one this process made in a tmp
directory; `/run/user/1000/hexapod` is never read or written.
"""

from __future__ import annotations

import asyncio
import pathlib
import socket
import sys
import threading

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import restart_ordered  # noqa: E402
from perception.tick import (  # noqa: E402
    LogLedger,
    PerceptionTick,
    RetryingLogLedger,
    open_ledger,
)

from perception import tick as tick_mod  # noqa: E402

PERCEPTION_ROWS = {"source": "perception"}


class FakeClock:
    """A clock that only moves when a test moves it."""

    def __init__(self, t: float = 1000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class ConnectCounter:
    """Counts AF_UNIX sockets this process opens, without replacing one.

    Not a mock: `socket.socket` is still the real constructor and every
    connect still really happens. This only answers "was a connect spent",
    which is the question the cadence arms ask.
    """

    def __init__(self, monkeypatch) -> None:
        self.n = 0
        real = socket.socket

        def counting(family=socket.AF_INET, *a, **kw):
            if family == socket.AF_UNIX:
                self.n += 1
            return real(family, *a, **kw)

        monkeypatch.setattr(socket, "socket", counting)


def _store_rows(store) -> list[dict]:
    return store.query("ledger", where=PERCEPTION_ROWS, order="id asc")


def _events(rows: list[dict]) -> list[str]:
    return [r["json"]["event"] for r in rows]


# =====================================================================
# 1. the two causes
# =====================================================================


def test_the_two_log_ledger_causes_are_two_classes(tmp_path, monkeypatch):
    """A socket that was asked for and did not answer is not a socket nobody wanted.

    The ruling: "A `LogLedger` chosen for a different reason -- the socket
    deliberately disabled -- must not start retrying." The cause is the reason
    string `open_ledger` already returns, and the two causes are two classes,
    so the disabled one has no retry code to reach.
    """
    absent, where_absent = open_ledger(str(tmp_path / "not-there.sock"))
    assert isinstance(absent, RetryingLogLedger), type(absent)
    assert "retrying" in where_absent, where_absent
    assert "not-there.sock" in absent.why

    monkeypatch.setenv("PERCEPTION_STORE_SOCKET", "")
    disabled, where_disabled = open_ledger()
    assert type(disabled) is LogLedger, type(disabled)
    assert not isinstance(disabled, RetryingLogLedger)
    assert where_disabled == "log (socket disabled)"
    assert not hasattr(disabled, "attempts")


def test_the_disabled_cause_spends_no_connect_and_the_retrying_one_does(
        tmp_path, monkeypatch):
    """The disabled sink polls nothing, and the counter that says so can see a connect.

    A blind control would make the first half of this arm meaningless, so the
    retrying sink is driven through the SAME counter in the same test: if the
    counter cannot see a connect, the second assertion reds.
    """
    counter = ConnectCounter(monkeypatch)

    # The cadence is 0.0 for this arm ON PURPOSE: with the shipped 5 s, 200
    # writes in a fast test all fall inside the first cadence and the arm would
    # pass even if the disabled branch HAD started retrying -- it would be
    # counting the clock, not the behaviour. At 0.0 a retrying sink attempts a
    # connect on its first write, so this arm reds the moment the disabled
    # cause gets a retry.
    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    monkeypatch.setenv("PERCEPTION_STORE_SOCKET", "")
    disabled, _ = open_ledger()
    before = counter.n
    for i in range(200):
        disabled.append({"event": "tick_summary", "ticks": i})
        disabled.set("state", "room_now", {"ticks": i}, writer="perception.room")
    assert counter.n == before, (
        f"the disabled sink spent {counter.n - before} connect(s); it must spend none")
    assert len(disabled.rows) == 200 and len(disabled.sets) == 200

    retrying = RetryingLogLedger("test", path=str(tmp_path / "not-there.sock"),
                                 retry_every_s=0.0)
    retrying.append({"event": "tick_summary", "ticks": 1})
    assert counter.n > before, "the connect counter is blind; the arm above proves nothing"
    assert retrying.attempts == 1


# =====================================================================
# 2. the cadence
# =====================================================================


def test_a_write_spends_no_connect_before_the_cadence_is_due(tmp_path):
    """Bounded, and NOT per write. The tick runs at 14 Hz; 1,662 ticks happened
    in the outage and a connect on each of them would be the fix costing more
    than the fault."""
    clock = FakeClock()
    sink = RetryingLogLedger("test", path=str(tmp_path / "not-there.sock"),
                             retry_every_s=5.0, clock=clock)

    for i in range(100):
        sink.append({"event": "tick_summary", "ticks": i})
    assert sink.attempts == 0, "the first retry is one whole cadence after open_ledger's"

    clock.advance(5.0)
    sink.append({"event": "tick_summary", "ticks": 100})
    assert sink.attempts == 1
    assert "FileNotFoundError" in (sink.last_attempt_error or "")

    for i in range(99):
        sink.append({"event": "tick_summary", "ticks": 200 + i})
    assert sink.attempts == 1, f"{sink.attempts} attempts for 100 writes in one cadence"

    clock.advance(4.999)
    sink.append({"event": "tick_summary", "ticks": 300})
    assert sink.attempts == 1
    clock.advance(0.001)
    sink.append({"event": "tick_summary", "ticks": 301})
    assert sink.attempts == 2

    # Nothing was dropped on the way: every write is still in the log sink.
    assert len(sink.rows) == 202


def test_the_cadence_bound_is_declared_and_is_not_a_busy_wait():
    """The figure is pinned, so a later edit that makes it 0.0 reds here."""
    assert tick_mod.STORE_RETRY_EVERY_S == 5.0
    assert tick_mod.STORE_PROBE_CONNECT_TIMEOUT_S == 0.25
    sink = RetryingLogLedger("test", path="/nonexistent/store.sock")
    assert sink.retry_every_s == tick_mod.STORE_RETRY_EVERY_S


# =====================================================================
# 3. THE RULING'S NAMED ARM: absent, then appearing, then landing
# =====================================================================


@pytest.mark.asyncio
async def test_the_sink_upgrades_when_the_socket_answers_and_the_write_lands(
        tmp_path, monkeypatch):
    """Built with the socket ABSENT, the socket then APPEARS, the next write
    LANDS IN THE STORE -- the ruling's arm, through a real `StoreServer` on a
    real unix socket in a tmp directory.

    The assertion is the EFFECT (rows in the store read back through the
    brain's own `Store`), never that a method was called.
    """
    from brain.store.server import StoreServer
    from brain.store.store import Store

    # The cadence is read off the module AT CONSTRUCTION, so a test sets it
    # there and never by poking `_next_try`: with 0.0 every write may spend one
    # attempt, which is what makes this arm fast instead of 5 s long.
    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sock = tmp_path / "store.sock"
    sink, where = open_ledger(str(sock))           # the socket is NOT there yet
    assert isinstance(sink, RetryingLogLedger), where
    assert sink.retry_every_s == 0.0

    # Degraded: this row goes to the log and nowhere else.
    await asyncio.to_thread(sink.append, {"event": "tick_started", "ticks": 0})
    assert sink.sock is None
    assert len(sink.rows) == 1

    with Store.open(tmp_path / "hexapod.db") as store:
        assert _store_rows(store) == []
        server = StoreServer(store, sock)
        await server.start()
        try:
            await asyncio.to_thread(
                sink.append, {"event": "tick_summary", "frames_fresh": 407})
            # The keyed leg in the shape its real writer uses
            # (`room.py:984`: the payload under `json`).
            await asyncio.to_thread(
                sink.set, "state", "room_now", {"json": {"present": 1}},
                writer="perception.room")
            rows = _store_rows(store)
            room = store.get("state", "room_now")
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    assert sink.sock is not None, "the sink did not upgrade when the socket answered"
    assert sink.upgraded_after_s is not None

    # The upgrade row, then the write that triggered it, then the keyed write.
    assert _events(rows) == ["store_upgraded", "tick_summary"], _events(rows)
    assert rows[1]["json"]["frames_fresh"] == 407
    assert all(r["source"] == "perception" for r in rows)
    assert rows[0]["writer"] == "perception.tick"
    assert room is not None and room["json"]["present"] == 1
    assert room["writer"] == "perception.room"

    # The row written while degraded is NOT in the store and is NOT replayed:
    # it is in the log, and the upgrade row counts it.
    assert "tick_started" not in _events(rows)
    up = rows[0]["json"]
    assert up["replayed"] == 0
    assert up["logged_rows"] == 1 and up["logged_sets"] == 0
    # Two attempts: the degraded write above spent one against the absent
    # socket (the cadence is 0.0 here), and this one is the attempt that
    # answered. The row carries the count rather than a bare "it recovered".
    assert up["attempts"] == 2
    assert up["retry_every_s"] == 0.0
    assert isinstance(up["degraded_s"], float)
    assert set(up) == {"event", "attempts", "degraded_s", "retry_every_s",
                       "logged_rows", "logged_sets", "replayed"}


@pytest.mark.asyncio
async def test_the_upgrade_row_is_written_once_and_not_per_write(tmp_path, monkeypatch):
    """One upgrade, one row. A sink that re-ran the upgrade per write would put
    fifty of them in the ledger and make the recovery unreadable."""
    from brain.store.server import StoreServer
    from brain.store.store import Store

    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sock = tmp_path / "store.sock"
    sink, _ = open_ledger(str(sock))

    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            for i in range(50):
                await asyncio.to_thread(
                    sink.append, {"event": "tick_summary", "ticks": i})
            rows = _store_rows(store)
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    events = _events(rows)
    assert events.count("store_upgraded") == 1, events.count("store_upgraded")
    assert events[0] == "store_upgraded"
    assert len(events) == 51
    assert sink.attempts == 1, f"{sink.attempts} connect attempts for 50 writes"


# =====================================================================
# 4. the upgrade is a landed row, not a returned connect
# =====================================================================


class AcceptAndHangUp:
    """A REAL unix listener that accepts a connection and closes it unanswered.

    This is the fixture that tells "connected" from "the store took the row":
    `StoreSocketLedger._write_call` swallows and counts its own transport
    failures and never raises, so an upgrade that asserted the CALL would
    commit here and the sink would hold a socket that writes nothing.
    """

    def __init__(self, path: pathlib.Path) -> None:
        self.path = str(path)
        self.accepted = 0
        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(self.path)
        self._srv.listen(8)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        self._srv.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self._srv.accept()
            except (TimeoutError, OSError):
                continue
            self.accepted += 1
            conn.close()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)
        self._srv.close()


def test_the_upgrade_is_committed_only_when_a_row_lands(tmp_path, monkeypatch):
    """A connect that returns and a store that takes a row are two facts."""
    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sock = tmp_path / "store.sock"
    sink, _ = open_ledger(str(sock))            # nothing is listening yet
    assert isinstance(sink, RetryingLogLedger)

    listener = AcceptAndHangUp(sock)
    try:
        sink.append({"event": "tick_summary", "ticks": 1})
    finally:
        listener.stop()

    assert listener.accepted >= 1, "the fixture never accepted; the arm proved nothing"
    assert sink.sock is None, "the sink upgraded onto a socket that takes no rows"
    assert sink.attempts == 1
    assert sink.last_attempt_error
    # And the row was not lost on the way: it is in the log sink.
    assert sink.rows[-1]["ticks"] == 1


# =====================================================================
# 5. the instrument the outage did not have
# =====================================================================


def test_a_degraded_sink_says_so_on_the_summary_row(tmp_path, monkeypatch):
    """12.5 minutes of `tick_summary` rows carried `store: null` and
    `faults.store_writes: 0` while not one row reached the store. Both now read
    the fault."""
    sink = RetryingLogLedger("the socket was not there", path=str(tmp_path / "no.sock"),
                             retry_every_s=5.0, clock=FakeClock())
    tick = PerceptionTick(stages=[], ledger=sink)

    for i in range(7):
        sink.append({"event": "tick_summary", "ticks": i})
    row = tick.summary_row()

    assert row["store"] is not None, "the degraded sink reported no store client at all"
    assert row["store"]["ok"] is False
    assert row["store"]["last_ok_ts"] is None
    assert row["store"]["consecutive_failures"] == 7
    assert row["store"]["last_failure"]
    assert row["faults"]["store_writes"] == 7

    # The six keys and no new ones: `row_keys.TICK_STORE`'s comment names them
    # and no reader of the row needs anything it has not seen.
    assert set(row["store"]) == {"calls", "failures", "consecutive_failures",
                                 "ok", "last_ok_ts", "last_failure"}


# =====================================================================
# 6. the ordered restart tool
# =====================================================================


def test_the_probe_is_not_satisfied_by_a_file_that_exists(tmp_path):
    """"Connecting to it, not merely testing that the file exists" -- the ruling.
    A regular file at the path is the cheapest way to red a probe that stats."""
    plain = tmp_path / "store.sock"
    plain.write_text("I am not a socket")
    assert plain.exists()
    answered, why = restart_ordered.probe_once(str(plain))
    assert answered is False
    assert "connect:" in why, why


@pytest.mark.asyncio
async def test_the_tool_restarts_the_brain_then_waits_then_restarts_perception(
        tmp_path, capsys):
    """The order is the product. `--dry-run` prints both commands and runs
    neither; the socket is probed for real."""
    from brain.store.server import StoreServer
    from brain.store.store import Store

    sock = tmp_path / "store.sock"
    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            rc = await asyncio.to_thread(restart_ordered.main, [
                "--socket", str(sock), "--dry-run",
                "--ceiling-s", "5", "--poll-s", "0.05",
            ])
        finally:
            await server.stop()

    assert rc == 0
    out = capsys.readouterr().out
    brain_at = out.index("restart brain.service")
    answered_at = out.index("ANSWERED")
    perception_at = out.index("restart perception.service")
    assert brain_at < answered_at < perception_at, out
    assert "DRY RUN, not run: systemctl --user restart brain.service" in out
    assert "sudo" not in out


def test_the_tool_does_not_restart_perception_when_the_socket_never_answers(
        tmp_path, capsys):
    """Exit 5, and the second unit is never reached. This is the whole point:
    a perception started against no socket is the 12.5-minute outage."""
    rc = restart_ordered.main([
        "--socket", str(tmp_path / "never.sock"), "--dry-run",
        "--ceiling-s", "0.3", "--poll-s", "0.05",
    ])
    out = capsys.readouterr().out
    assert rc == restart_ordered.EXIT_SOCKET_NEVER_ANSWERED == 5
    assert "restart brain.service" in out
    assert "restart perception.service" not in out
    assert "did NOT answer" in out


def test_the_tool_refuses_a_unit_name_it_cannot_vouch_for_and_never_shells_out(
        tmp_path, capsys):
    """No sudo by construction: the argv is built here, there is no shell, and a
    unit name that is not a plain `<name>.service` stops the tool before
    anything runs."""
    rc = restart_ordered.main(["--brain-unit", "brain.service; sudo reboot",
                               "--socket", str(tmp_path / "never.sock")])
    out = capsys.readouterr().out
    assert rc == restart_ordered.EXIT_REFUSED_UNIT == 3
    assert "REFUSED" in out
    assert "systemctl" not in out

    assert restart_ordered.restart_argv("brain.service") == [
        "systemctl", "--user", "restart", "brain.service"]
    source = (REPO / "tools" / "restart_ordered.py").read_text()
    assert "shell=True" not in source
    assert "run(argv, check=False)" in source
    assert "--systemctl" not in source, "there is no flag that can change the command"


def test_wait_only_restarts_nothing_at_all(tmp_path, capsys):
    """The probe on its own, for a caller who wants the reading without the
    restart (the publish step line's brain-only restart reads it this way)."""
    rc = restart_ordered.main(["--wait-only", "--socket", str(tmp_path / "never.sock"),
                               "--ceiling-s", "0.2", "--poll-s", "0.05"])
    out = capsys.readouterr().out
    assert rc == 5
    assert "restart brain.service" not in out
    assert "restart perception.service" not in out


def test_the_ceiling_is_mined_from_the_known_good_sequence():
    """13.5 s measured on this box, so a few seconds is too tight and the
    default is minutes. Pinned so a later edit that drops it to 5 s reds."""
    assert restart_ordered.DEFAULT_CEILING_S == 180.0
    assert restart_ordered.DEFAULT_CEILING_S > 13.5 * 5
    assert "13.5" in restart_ordered.__doc__


def test_the_first_probe_is_spent_before_any_sleep():
    """A socket that is already answering costs no delay, and the deadline is
    taken once so a slow probe cannot push the ceiling out."""
    slept: list[float] = []
    clock = FakeClock()
    answered, waited, probes, _why = restart_ordered.wait_for_socket(
        "/unused", ceiling_s=10.0, poll_s=1.0, clock=clock,
        sleep=slept.append, probe=lambda _p: (True, "answered ok"),
        out=lambda _line: None,
    )
    assert answered and probes == 1 and waited == 0.0
    assert slept == []

    tries: list[int] = []

    def never(_path: str) -> tuple[bool, str]:
        tries.append(1)
        clock.advance(0.4)
        return False, "connect: FileNotFoundError"

    answered, waited, probes, why = restart_ordered.wait_for_socket(
        "/unused", ceiling_s=2.0, poll_s=1.0, clock=clock,
        sleep=lambda s: (slept.append(s), clock.advance(s))[0],
        probe=never, out=lambda _line: None,
    )
    assert answered is False
    assert waited <= 2.4, waited
    assert len(tries) == probes >= 2
    assert "connect:" in why
