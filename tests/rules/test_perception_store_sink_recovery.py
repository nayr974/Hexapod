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

import ast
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
    READ_LEGS,
    LogLedger,
    PerceptionTick,
    RetryingLogLedger,
    StoreNotYet,
    StoreSocketLedger,
    open_ledger,
    read_leg_binding,
)

from perception import row_keys as pk  # noqa: E402
from perception import tick as tick_mod  # noqa: E402

PERCEPTION_ROWS = {"source": "perception"}

#: TASK 225 step 0's census reads the tick's own source for its call sites.
TICK_PY = REPO / "perception" / "src" / "perception" / "tick.py"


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
    """The order is the product. `--dry-run` prints the commands and runs
    none; the socket is probed for real. BRIEF 390: perception is STOPPED
    before the brain and STARTED after the socket answers."""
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
    stop_at = out.index("systemctl --user stop perception.service")
    brain_at = out.index("restart brain.service")
    answered_at = out.index("ANSWERED")
    perception_at = out.index("systemctl --user start perception.service")
    assert stop_at < brain_at < answered_at < perception_at, out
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
    assert "not run: systemctl --user start perception.service" not in out
    assert "perception.service is STOPPED" in out, "BRIEF 390: said, with the way back"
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


# =====================================================================
# 8. TASK 225: a read leg bound at start rebinds when the store arrives
#
# WHAT EACH ARM BELOW WOULD FAIL ON. Driven against the UNMODIFIED tree before
# the fix as well as after, because a green whose red nobody can state is a
# green-first arm:
#
#   * `..._the_declared_read_legs_are_the_sites_in_the_tree` -- reds if a leg
#     is wired in `build_stages` or `main` and not declared in `READ_LEGS`, or
#     declared and not wired. It is step 0's population held to the code.
#   * `..._a_degraded_read_refuses_rather_than_answering_empty` -- reds on the
#     pre-fix tree (no `get`/`query` at all: AttributeError) AND reds on any
#     future sink that returns `[]` or `None` while degraded, which is the
#     false ZERO this task must not introduce.
#   * the four `..._leg_follows_the_sink_...` arms -- each reds on the pre-fix
#     tree, where the leg is bound to its stub (or not built) at start and
#     stays there after the socket answers. They assert the read LANDING from a
#     real `Store` behind a real unix socket, never that a method was called.
#   * `..._the_pre_fix_pose_leg_keeps_the_stub_after_the_upgrade` -- the live
#     defect, reproduced here rather than described: the arm BUILDS the pre-fix
#     binding (a sink with the two read legs taken off) and asserts that the
#     pose reader is still `_no_pose_get` after the upgrade. Its defect half is
#     GREEN on the pre-fix tree, on purpose -- that is what makes it a
#     reproduction and not an assertion about the fix. MEASURED, not assumed:
#     under the reverse-apply it reds at its LAST THREE LINES only
#     (`read_leg_binding(sink)[store_bound] is True` reads None there, because
#     step 2's property is part of the fix), and every assertion above those
#     passes. Said here because "green on the pre-fix tree" was this comment's
#     first wording and the reverse-apply refuted it.
#
#   * `..._the_declared_read_legs_are_the_sites_in_the_tree` and the two
#     instrument arms below ALSO pass on the pre-fix tree, and should: step 0's
#     population is a fact about the call sites, which the fix does not move,
#     and the instrument's three-state flag is testable without a sink that
#     upgrades. 18 of the 25 arms in this file are green under the
#     reverse-apply; the 7 that red are named in the verdict.
#   * `..._the_first_tick_summary_says_whether_every_read_leg_is_on_the_store`
#     -- reds on the pre-fix tree, whose `tick_summary` has no such key, and
#     reds if the reading stops being live (it is read off the LEDGER, so a row
#     written after an upgrade must report the upgrade).
#   * `..._the_reading_declares_an_undeclared_sink_as_None` -- reds if anyone
#     writes `getattr(sink, "store_bound", False)`, which is this task's own
#     subject (a getattr default cannot report ABSENT) inside its instrument.
#
# NOTHING HERE TOUCHES A SERVICE, as in every section above: every socket is
# one this process made in a tmp directory.
# =====================================================================

def _store_and_socket(tmp_path):
    """A real `Store` behind a real `StoreServer` on a real unix socket."""
    from brain.store.server import StoreServer
    from brain.store.store import Store

    return Store, StoreServer, tmp_path / "store.sock"


def test_the_declared_read_legs_are_the_sites_in_the_tree():
    """STEP 0'S POPULATION, HELD TO THE CODE BY A CLOSED COUNT.

    `READ_LEGS` is a declared table, which is the right shape (a grid is built
    from a declaration, never by enumerating what this process happened to
    build -- `StoreIdleProbe` under a log-only sink is a leg that exists and is
    not built). The price of a declaration is that it can drift, so this arm is
    the census that bounds it, and it PRINTS WHAT IT MATCHED rather than a
    count: the three denominators are in the assertion messages.

    The census is by DATAFLOW and not by name: it walks `tick.py`'s AST for
    every use of the local `sink` inside `build_stages` and `main`, which is
    every place the sink can leave those functions at all.
    """
    tree = ast.parse(TICK_PY.read_text())
    fns = {n.name: n for n in ast.walk(tree)
           if isinstance(n, ast.FunctionDef)}

    # (a) every Load use of the local name `sink` in the two functions that
    #     hold it. This is the closed set the legs must come out of.
    uses: dict[str, list[str]] = {}
    for fname in ("build_stages", "main"):
        for node in ast.walk(fns[fname]):
            if isinstance(node, ast.Name) and node.id == "sink" and isinstance(
                    node.ctx, ast.Load):
                uses.setdefault(fname, []).append(str(node.lineno))
    assert len(uses["build_stages"]) >= 7, uses
    assert len(uses["main"]) >= 5, uses

    # (b) the READ legs among them: a `getattr(sink, "<m>", ...)` or a bare
    #     `sink.<m>` for a method that reads. Both forms, because the two in
    #     the tree today are one of each.
    readers = {"get", "query"}
    found: set[str] = set()
    # BRIEF 393: the pose leg's `getattr(sink, "get")` moved into
    # `pose_reader_for`, which `build_stages` hands the sink to.
    for fname in ("build_stages", "main", "pose_reader_for"):
        for node in ast.walk(fns[fname]):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "getattr" and len(node.args) >= 2
                    and isinstance(node.args[0], ast.Name)
                    and node.args[0].id == "sink"
                    and isinstance(node.args[1], ast.Constant)
                    and node.args[1].value in readers):
                found.add(node.args[1].value)
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id == "sink" and node.attr in readers):
                found.add(node.attr)
    assert found == readers, (
        f"the sink's read methods reached in build_stages/main are {sorted(found)}; "
        f"the table declares {sorted({leg.method for leg in READ_LEGS})}")

    # (c) the declared table is exactly those methods, with no leg naming a
    #     method the sinks do not have, and every name distinct.
    assert {leg.method for leg in READ_LEGS} == readers
    names = [leg.name for leg in READ_LEGS]
    assert len(names) == len(set(names)) == 8, names
    for leg in READ_LEGS:
        assert hasattr(StoreSocketLedger, leg.method), leg
        assert leg.reader and leg.counted, leg

    # (d) the two legs that read ONCE are named as such, because `bound ==
    #     legs` must not be read as "every leg holds the store's answer".
    assert sorted(leg.name for leg in READ_LEGS if not leg.follows) == [
        "anon_ledger", "objects_rehydrate", "room_seed"]


def test_a_degraded_read_refuses_rather_than_answering_empty(tmp_path):
    """THE FALSE ZERO, REFUSED. `[]` from `query` and `None` from `get` are
    legitimate answers -- no named people, no pose row -- so a degraded sink
    that returned them would turn "I could not ask" into "I asked and there is
    nothing", which is worse than the stub this task removes."""
    sink = RetryingLogLedger("not there", path=str(tmp_path / "no.sock"),
                             retry_every_s=5.0, clock=FakeClock())
    assert sink.store_bound is False

    with pytest.raises(StoreNotYet) as g:
        sink.get("state", "body_pose")
    with pytest.raises(StoreNotYet) as q:
        sink.query("entities", where={"kind": "person"})

    # The words are the sink's own constant, so a reader of a counted row and
    # a reader of the log quote one sentence.
    for exc in (g, q):
        assert tick_mod.STORE_NOT_YET in str(exc.value)
        assert "not there" in str(exc.value), "the refusal does not carry WHY"
    # An OSError, because that is the read contract every consumer already
    # catches (`StoreSocketLedger.query` has always raised).
    assert isinstance(g.value, OSError)

    assert sink.reads_refused == 2 and sink.reads_served == 0
    # Not one connect was spent: a read does not drive the cadence, because
    # `_live()` writes the upgrade row and `PoseReader.poll` runs at the tick
    # rate.
    assert sink.attempts == 0, f"{sink.attempts} connects spent by two reads"

    # The DISABLED cause is untouched and still has neither leg: a box with no
    # brain on it degrades exactly as documented.
    disabled = LogLedger("PERCEPTION_STORE_SOCKET is empty")
    assert disabled.store_bound is False
    assert not hasattr(disabled, "get") and not hasattr(disabled, "query")


@pytest.mark.asyncio
async def test_the_pose_leg_follows_the_sink_into_the_store(tmp_path, monkeypatch):
    """THE LEG THE BOOT RACE BROKE. Absent, asked, appearing, upgrading, and the
    NEXT read landing from the store with no restart.

    THE CLOCK IS NAMED AT THE SITE AND THE ROUND TRIP IS ASSERTED AGAINST THAT
    SUBJECT'S OWN `now`: the pose row's `received_at` is a `time.time()`
    reading taken IN THE WRITER'S PROCESS (`body_pose.py`'s module docstring:
    the one cross-process comparison this file makes is against the brain's
    `time.time()` on the same box), and `PoseReader`'s staleness is measured
    with the `clock` it was handed. So this arm stamps the row from the same
    callable it gives the reader, ONCE, stores it, and asserts `latest(now=...)`
    against that stored instant plus a delta -- never a published age plus a
    published instant, which is the shape that cost task 229 a field.
    """
    from perception.body_pose import BODY_POSE_STATE_KEY, POSE_TABLE, PoseReader

    Store, StoreServer, sock = _store_and_socket(tmp_path)
    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)

    sink, where = open_ledger(str(sock))           # the socket is NOT there yet
    assert isinstance(sink, RetryingLogLedger), where

    # The reader's clock, handed in and used for every instant this arm
    # publishes or compares. `stamped_at` is taken ONCE, here, and stored.
    clock = FakeClock(1_700_000_000.0)
    stamped_at = clock()

    # THE BINDING IS THE PRODUCTION ONE, taken exactly as `build_stages` takes
    # it, because the whole defect was in this line.
    get = getattr(sink, "get", None)
    assert callable(get), "the retrying sink has no `get`; the pre-fix tree"
    pose = PoseReader(get, clock=clock)

    # Asked with the socket absent. The refusal is COUNTED, as `errors` and not
    # as `absent`: "the store is not here" is not "there is no pose row".
    assert pose.poll() is None
    assert pose.reads == 1 and pose.errors == 1 and pose.absent == 0
    assert "StoreNotYet" in (pose.last_error or "")
    assert pose.poses_seen == 0
    assert sink.reads_refused == 1

    row = {
        "pose_seq": 41,
        "yaw_deg": 3.0,
        "pitch_deg": -5.0,
        "moving": False,
        # The writer's own wall instant, taken from the reader's clock so the
        # two agree about which clock this span is in, and STORED.
        "received_at": stamped_at,
        "ts": "2026-10-19T07:00:00.000Z",
    }

    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            store.set(POSE_TABLE, BODY_POSE_STATE_KEY, {"json": row},
                      writer="brain.body")
            # The socket now answers. A WRITE is what upgrades the sink (the
            # cadence rides the writes the loop was making anyway), and the
            # upgrade is committed only when a row LANDS.
            await asyncio.to_thread(sink.append, {"event": "tick_summary", "ticks": 1})
            assert sink.sock is not None, "the sink did not upgrade"
            assert sink.store_bound is True

            # THE NEXT READ, THROUGH THE METHOD CAPTURED AT START, NO RESTART.
            got = await asyncio.to_thread(pose.poll)
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    assert got is not None, "the pose leg did not follow the sink into the store"
    assert got.seq == 41
    assert pose.poses_seen == 1
    assert pose.reads == 2 and pose.errors == 1
    assert sink.reads_served == 1

    # The round trip against the SUBJECT's own clock: fresh at the stamp, stale
    # one whole staleness window past it. `stamped_at` is the stored instant;
    # the deltas are the only arithmetic.
    assert pose.latest(now=stamped_at) is not None
    assert pose.latest(now=stamped_at + pose.stale_s + 1.0) is None
    assert pose.stale_still == 1


@pytest.mark.asyncio
async def test_the_gallery_leg_follows_the_sink_into_the_store(tmp_path, monkeypatch):
    """The gallery's `query`, absent then landing, through `FaceStage`'s own
    60 s reload -- which is the path `tick.consolidate_hook` drives.

    The pre-fix tree passes `None` here (`callable(query)` is False on a
    retrying sink with no `query`), and `reload_gallery` returns False on the
    first line for a `None` query, so the gallery could never arrive for the
    life of the process however long the socket was up.
    """
    from perception.faces_stage import FaceStage

    Store, StoreServer, sock = _store_and_socket(tmp_path)
    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sink, _ = open_ledger(str(sock))

    query = getattr(sink, "query", None)
    assert callable(query), "the retrying sink has no `query`; the pre-fix tree"
    # `embed=False` and a stub detector: this leg is the store read, and the
    # models are not on every box this suite runs on.
    faces = FaceStage(detector=object(), embed=False, query=query)

    # Built with the socket absent: the gallery is empty AND SAYS WHY, with
    # `queried` False -- never `queried: True, person_rows: 0`, which is the
    # claim a sink returning `[]` would have published.
    assert len(faces.gallery) == 0
    assert faces.gallery.provenance["queried"] is False
    assert "StoreNotYet" in faces.gallery.provenance.get("error", "")
    assert faces.gallery_reloads == 0

    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            store.set("entities", "id:Ryan",
                      {"kind": "person", "label": "Ryan",
                       "face_person_id": "anon:abc123"},
                      writer="brain.console")
            await asyncio.to_thread(sink.append, {"event": "tick_summary", "ticks": 1})
            assert sink.sock is not None
            # The 60 s consolidate pass, with no restart in between.
            reloaded = await asyncio.to_thread(faces.reload_gallery)
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    assert reloaded is True, "the gallery leg did not follow the sink"
    assert faces.gallery.provenance["queried"] is True
    assert faces.gallery.provenance["person_rows"] == 1
    assert faces.gallery_reloads == 1


@pytest.mark.asyncio
async def test_the_speech_probe_legs_follow_the_sink_into_the_store(
        tmp_path, monkeypatch):
    """`gist.SpeechProbe`, which is the ONE object both the gist and SEV build
    off `getattr(store, "query", None)` at construction (`gist.py:1273`,
    `sev.py:2441` -- "one rule, one spelling"), so one arm covers both legs and
    the arm says so rather than being run twice over the same class.

    While degraded the probe is BUSY with `store_unreadable` and counts the
    refusal, which is the designed direction ("unknown is not quiet"): the gist
    yields and no speech is taken from the robot's mouth. After the upgrade it
    reads the real `runs` table.
    """
    from perception.gist import REASON_UNREADABLE, SpeechProbe
    from perception.sev import SpeechProbe as SevSpeechProbe

    assert SevSpeechProbe is SpeechProbe, (
        "SEV's yield is no longer gist's SpeechProbe; this arm covers one leg, "
        "not two, and a second arm is owed")

    Store, StoreServer, sock = _store_and_socket(tmp_path)
    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sink, _ = open_ledger(str(sock))

    query = getattr(sink, "query", None)
    assert callable(query), "the retrying sink has no `query`; the pre-fix tree"
    probe = SpeechProbe(query)

    busy, reason, detail = probe.busy()
    assert busy is True and reason == REASON_UNREADABLE, (busy, reason)
    assert "StoreNotYet" in detail["error"]
    assert probe.reads == 1 and probe.read_errors == 1

    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            await asyncio.to_thread(sink.append, {"event": "tick_summary", "ticks": 1})
            assert sink.sock is not None
            # An empty `runs` table is the honest "nothing speaking", and it is
            # reachable only now that the read lands.
            got = await asyncio.to_thread(probe.busy)
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    assert got == (False, "", {}), got
    assert probe.reads == 2 and probe.read_errors == 1, (
        "the probe did not follow the sink; it refused again")


@pytest.mark.asyncio
async def test_the_idle_probe_follows_the_sink_and_is_never_assumed_idle(
        tmp_path, monkeypatch):
    """`StoreIdleProbe` is the leg results 219 named FIRST, and `main` gated it
    out with `isinstance(sink, StoreSocketLedger)`, so a boot race left
    `NeverIdle()` for the life of the process and the camera self-heal's idle
    gate could never pass.

    The direction while degraded is the safe one and this arm asserts it: a
    refused read is NOT idle, which is `NeverIdle`'s own answer, so the change
    cannot make the self-heal fire on a store it could not read.
    """
    from perception.ingest_head import NeverIdle, StoreIdleProbe

    Store, StoreServer, sock = _store_and_socket(tmp_path)
    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sink, _ = open_ledger(str(sock))

    # The gate `main` now applies: a capability, not a class.
    assert callable(getattr(sink, "query", None))
    assert not isinstance(sink, StoreSocketLedger), (
        "the pre-fix gate would have built the probe; this arm proves nothing")
    probe = StoreIdleProbe(sink.query)

    idle, why = probe.idle()
    assert idle is False, "a refused read was read as idle"
    assert "StoreNotYet" in why and "not assumed idle" in why, why
    # The same verdict `NeverIdle` gives, which is what makes the swap safe.
    assert NeverIdle().idle()[0] is False

    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            await asyncio.to_thread(sink.append, {"event": "tick_summary", "ticks": 1})
            assert sink.sock is not None
            got = await asyncio.to_thread(probe.idle)
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    # An empty store IS idle, and that answer is reachable only after the
    # upgrade -- the gate restored, with no restart.
    assert got[0] is True, got
    assert sink.reads_served >= 1


@pytest.mark.asyncio
async def test_the_pre_fix_pose_leg_keeps_the_stub_after_the_upgrade(
        tmp_path, monkeypatch):
    """THE LIVE DEFECT, REPRODUCED. The one arm here that is GREEN on the
    pre-fix tree, by construction: it BUILDS the pre-fix binding by taking the
    two read legs off a real `RetryingLogLedger` subclass, and asserts that the
    pose reader is still `_no_pose_get` after the socket answers.

    Without this, every arm above could pass over a fix that happened to work
    and nobody would have seen the fault happen.
    """
    from perception.body_pose import BODY_POSE_STATE_KEY, POSE_TABLE, PoseReader

    class PreFixSink(RetryingLogLedger):
        """`RetryingLogLedger` as it stood before task 225: the write legs and
        the cadence, and NO read legs (the class docstring's old paragraph,
        'THE READ LEGS DO NOT UPGRADE')."""

        get = None        # type: ignore[assignment]
        query = None      # type: ignore[assignment]

    Store, StoreServer, sock = _store_and_socket(tmp_path)
    monkeypatch.setattr(tick_mod, "STORE_RETRY_EVERY_S", 0.0)
    sink = PreFixSink("the socket was not there", path=str(sock), retry_every_s=0.0)

    # `build_stages`' line, verbatim, against the pre-fix surface.
    get = getattr(sink, "get", None)
    assert not callable(get), "PreFixSink still has a `get`; the arm is void"
    pose = PoseReader(get if callable(get) else tick_mod._no_pose_get, clock=FakeClock())
    assert pose._get is tick_mod._no_pose_get

    with Store.open(tmp_path / "hexapod.db") as store:
        server = StoreServer(store, sock)
        await server.start()
        try:
            store.set(POSE_TABLE, BODY_POSE_STATE_KEY,
                      {"json": {"pose_seq": 7, "yaw_deg": 1.0, "pitch_deg": -5.0,
                                "moving": False, "received_at": 1_700_000_000.0,
                                "ts": "2026-10-19T07:00:00.000Z"}},
                      writer="brain.body")
            await asyncio.to_thread(sink.append, {"event": "tick_summary", "ticks": 1})
            assert sink.sock is not None, "the WRITE leg did not upgrade either"
            got = await asyncio.to_thread(pose.poll)
        finally:
            await asyncio.to_thread(sink.close)
            await server.stop()

    # THE DEFECT: the socket is up, the row is in the store, the sink upgraded,
    # and the reader is still on the stub.
    assert got is None, "the pre-fix binding read a pose; the defect is not reproduced"
    assert pose.absent == 1 and pose.poses_seen == 0
    assert pose._get is tick_mod._no_pose_get
    # And nothing says so on `tick_summary` except the counters, which is the
    # 34 minutes: `read_leg_binding` reports the sink as store-bound while two
    # of its legs do not resolve at all.
    reading = read_leg_binding(sink)
    assert reading[pk.READ_LEGS_STORE_BOUND] is True
    assert reading[pk.READ_LEGS_BOUND] == 0
    assert reading[pk.READ_LEGS_UNBOUND] == sorted(leg.name for leg in READ_LEGS)


def test_the_first_tick_summary_says_whether_every_read_leg_is_on_the_store(
        tmp_path):
    """STEP 2. The startup line names the sink class in a LOG FILE; this is the
    same fact on the row a reader already has, so a publish step line reads it
    instead of inferring it from `targets_built` an hour later."""
    sink = RetryingLogLedger("the socket was not there", path=str(tmp_path / "no.sock"),
                             retry_every_s=5.0, clock=FakeClock())
    tick = PerceptionTick(stages=[], ledger=sink)

    row = tick.summary_row()
    assert pk.TICK_READ_LEGS in row, "the summary row does not say; the pre-fix tree"
    legs = row[pk.TICK_READ_LEGS]

    # The declared keys and no others: the `*_WRITES` discipline one level
    # down, which `faults` and `store` do not have.
    assert set(legs) == pk.TICK_READ_LEGS_WRITES, (
        set(legs) ^ pk.TICK_READ_LEGS_WRITES)
    assert pk.TICK_READ_LEGS in pk.TICK_SUMMARY_WRITES

    # The boot race, legible on the FIRST row.
    assert legs[pk.READ_LEGS_STORE_BOUND] is False
    assert legs[pk.READ_LEGS_SINK] == "RetryingLogLedger"
    assert legs[pk.READ_LEGS_BOUND] == 0
    assert legs[pk.READ_LEGS_N] == len(READ_LEGS) == 8
    # Every leg's METHOD resolves (that is this task's fix); none is on the
    # store yet (that is the sink's state). The two readings are distinct and
    # the row carries both.
    assert legs[pk.READ_LEGS_UNBOUND] == []
    assert legs[pk.READ_LEGS_ONCE] == ["anon_ledger", "objects_rehydrate", "room_seed"]
    assert legs[pk.READ_LEGS_WHY] == "the socket was not there"

    # NO INSTANT AND NO AGE. The sink's `store_upgraded` row carries
    # `degraded_s`, stamped once by its writer, and `store.last_ok_ts` is the
    # client's own; a third derivation here is the shape that invites "this
    # published instant plus this published age equals now".
    for key, value in legs.items():
        assert not isinstance(value, float), (key, value)
        assert "_ts" not in key and not key.endswith("_s"), key

    # LIVE, not a boot constant: the same function on a store-bound sink reads
    # the other way. A field frozen at the restart beside a live sibling is its
    # own fault family.
    tick.ledger = StoreSocketLedger(str(tmp_path / "no.sock"))
    after = tick.summary_row()[pk.TICK_READ_LEGS]
    assert after[pk.READ_LEGS_STORE_BOUND] is True
    assert after[pk.READ_LEGS_BOUND] == 8
    assert after[pk.READ_LEGS_SINK] == "StoreSocketLedger"


def test_the_read_legs_reading_declares_an_undeclared_sink_as_None():
    """A getattr default cannot report ABSENT -- which is this task's whole
    subject, so the instrument must not reintroduce it. A replay's injected
    ledger and a test fake declare nothing, and `None` there reads differently
    from a sink that says no."""

    class Fake:
        """No `store_bound`, no read legs: `tick.py --replay`'s shape."""

        def append(self, value, *, writer="perception.tick"):
            pass

    reading = read_leg_binding(Fake())
    assert reading[pk.READ_LEGS_STORE_BOUND] is None, (
        "an undeclared sink read as a definite answer")
    assert reading[pk.READ_LEGS_BOUND] == 0
    assert reading[pk.READ_LEGS_SINK] == "Fake"
    assert reading[pk.READ_LEGS_REFUSED] is None and reading[pk.READ_LEGS_SERVED] is None
    # And a sink that SAYS no is a different reading on the same key.
    assert read_leg_binding(LogLedger("x"))[pk.READ_LEGS_STORE_BOUND] is False


def test_the_read_legs_reading_is_not_a_stage_counter():
    """WHY IT IS TOP-LEVEL, asserted rather than argued. `stage_counters`
    collects SCALARS ONLY out of a dict called `counters` and counts every
    nested value it drops, so this object's two name LISTS would be dropped and
    reported as faults of their own author -- and the legs are not a stage, so
    there is no `describe()` for the walk to reach."""

    class Stage:
        name = "legs"

        def describe(self):
            return {"counters": read_leg_binding(LogLedger("x"))}

        def __call__(self, slot):
            pass

    reading = read_leg_binding(LogLedger("x"))
    tick = PerceptionTick(stages=[Stage()], ledger=LogLedger("x"))
    counters = tick.stage_counters()
    dropped = counters.get("dropped", {})

    # DERIVED, NOT COUNTED BY HAND: every non-scalar value of the reading, by
    # the walk's own rule (a bool is not a scalar there). Seven of the nine
    # keys survive the trip only as a WARNING, and the two that do not are
    # `legs` and `bound`, which is the whole argument in one assertion.
    expect = {f"legs.{k}" for k, v in reading.items()
              if isinstance(v, bool) or not isinstance(v, (int, float))}
    assert set(dropped) - {"n", "paths"} == expect, (dropped, expect)
    assert dropped["n"] == len(expect) == 7, dropped
    assert counters["legs"] == {pk.READ_LEGS_N: 8, pk.READ_LEGS_BOUND: 0}
    for key in (pk.READ_LEGS_UNBOUND, pk.READ_LEGS_ONCE, pk.READ_LEGS_STORE_BOUND):
        assert f"legs.{key}" in dropped, (key, dropped)
    # Which is why the real row carries it at the top level, beside `store`.
    assert pk.TICK_READ_LEGS in pk.TICK_SUMMARY_WRITES
    assert pk.TICK_READ_LEGS not in pk.TICK_FAULT_WRITES
