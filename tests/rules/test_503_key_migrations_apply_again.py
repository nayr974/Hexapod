"""BRIEF 503: person-key migrations apply again, and no read-ahead copies a row object.

Live on gx10-1 from 2026-11-15 23:34:54Z: `_migration_rows` handed the tick's
read-ahead a list of `sqlite3.Row`, `ReadAhead._read` deep-copied it to serve
it, and `TypeError: cannot pickle 'sqlite3.Row' object` was raised about once a
second from the first `person.key_migrated` row after each boot until the next
restart; the drain's cursor never moved and no migration applied. This file:

  1. `_apply_migrations` through `read_via` with real `sqlite3.Row` rows
     applies the migration; `_migration_rows` returns plain dicts, and
     `read_ahead` itself returns a dict for any row object it is given.
  2. A read-ahead that fails is logged ONCE with its cause and the caller still
     gets its answer: a direct read, taken on the prefetch's worker thread.
  3. The drain's cursor is kept in the store, so a restart resumes where the
     last process stopped; a store with no kept cursor starts at the newest row
     before `MIGRATIONS_STRANDED_SINCE`, so the rows the defect stranded apply
     at the first boot with this build -- and the first read never replays the
     store's oldest rows (it took `id > 0 ORDER BY id ASC LIMIT 64` before).
  4. `tools/hexapod-bootcount.py` reads a ten-minute window beside the first
     minute.
  5. A "mute yourself" whose queued turn is dropped at the 30 s age cap mutes.

Test doubles only; nobody mutes or unmutes the live mic as a test.
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import importlib.util
import logging
import sqlite3
import threading
import time
import types
from pathlib import Path

import pytest
from brain.app import Brain
from brain.body.mute import MuteSwitch
from brain.row_keys import PERSON_KEY_MIGRATED
from brain.social import addressing as addr
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from brain.store.read_ahead import ReadAhead, read_via
from brain.turn import Admission, ManualClock, RunEngine, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, GateConfig, GateStack

REPO = Path(__file__).resolve().parents[2]
PERCEPTION = "perception.room"
SESSION = "reachy"


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def migration_row(store, *, key, retired_from):
    payload = {"event": PERSON_KEY_MIGRATED, "at": "x", "key": key,
               "identity": "Ryan", "pid": "450ed9", "retired_from": retired_from}
    return store.append("ledger", {"source": rows.PERCEPTION_SOURCE, "json": payload},
                        writer=PERCEPTION)


def _tick(ahead: ReadAhead, task) -> int:
    """`MomentTask._tick_read_ahead`'s two halves around the drain alone: the
    prefetch on a worker thread, then the drain served from it."""
    worker = threading.Thread(target=ahead.prefetch)
    worker.start()
    worker.join()
    with ahead.serving():
        return task._apply_migrations()


# ======================================================================= 1


def test_the_drain_through_the_read_ahead_applies_a_migration(store, caplog):
    ahead = ReadAhead(store)
    moment = moment_mod.Moment(store, clock=lambda: 1000.0)
    task = moment_mod.MomentTask(ahead, moment, clock=lambda: 1000.0)
    migration_row(store, key="anon:nobody", retired_from="anon:gone")
    assert _tick(ahead, task) == 0, "the first read adopts the present"
    assert _tick(ahead, task) == 0
    assert _tick(ahead, task) == 0, "the empty answer is taken ahead and served"

    moment.note("anon:450ed9", rows.FOCUS_RAISED_ADDRESSED)
    migration_row(store, key="id:Ryan", retired_from="anon:450ed9")
    with caplog.at_level(logging.WARNING):
        moved = _tick(ahead, task)
    assert not [r for r in caplog.records
                if "key migrations could not be read" in r.getMessage()]
    assert moved == 1
    assert moment.focus_of("id:Ryan") == 1.0
    assert moment.focus_of("anon:450ed9") == 0.0
    assert ahead.served >= 1, "the drain was answered from the read-ahead"


def test_migration_rows_are_plain_dicts(store):
    migration_row(store, key="id:Ryan", retired_from="anon:450ed9")
    found = moment_mod._migration_rows(store, PERSON_KEY_MIGRATED, 0)
    assert found and all(type(r) is dict for r in found), [type(r) for r in found]
    assert set(found[0]) == {"id", "json"}


def test_the_read_ahead_returns_a_dict_for_a_row_object(store):
    ahead = ReadAhead(store)

    def one_row(s):
        return s.read_sql("SELECT 1 AS a, 'b' AS b")

    def bare_row(s):
        return s.read_sql("SELECT 2 AS a")[0]

    assert type(store.read_sql("SELECT 1 AS a")[0]) is sqlite3.Row, "the store's own type"
    #: Off the serving thread, live, served, and on a read never made before.
    assert read_via(ahead, one_row, tables=("ledger",)) == [{"a": 1, "b": "b"}]
    for _ in range(3):
        ahead.prefetch()
        with ahead.serving():
            got = read_via(ahead, one_row, tables=("ledger",))
            single = read_via(ahead, bare_row, tables=("ledger",))
        #: BRIEF 579: served as the snapshot's frozen dict (a `dict`
        #: subclass), never the row object.
        assert got == [{"a": 1, "b": "b"}] and isinstance(got[0], dict)
        assert single == {"a": 2} and isinstance(single, dict)
        assert not isinstance(got[0], sqlite3.Row) and not isinstance(single, sqlite3.Row)
    assert ahead.served >= 2


# ======================================================================= 2


class _Uncopyable:
    def __init__(self, n: int) -> None:
        self.n = n

    def __deepcopy__(self, memo):
        raise TypeError("cannot pickle '_Uncopyable' object")


def test_an_answer_that_cannot_be_served_is_logged_once_and_still_answers(store, caplog):
    ahead = ReadAhead(store)
    threads: list[int] = []
    count = iter(range(1, 10_000))

    def fresh(s):
        threads.append(threading.get_ident())
        return [_Uncopyable(next(count))]

    got = []
    with caplog.at_level(logging.WARNING, logger="brain.store.read_ahead"):
        for _ in range(6):
            worker = threading.Thread(target=ahead.prefetch)
            worker.start()
            worker.join()
            with ahead.serving():
                got.append(read_via(ahead, fresh, tables=("ledger",)))
    logged = [r for r in caplog.records if r.name == "brain.store.read_ahead"]
    assert len(logged) == 1, [r.getMessage() for r in logged]
    assert "cannot pickle" in logged[0].getMessage(), "the cause is in the line"
    assert all(isinstance(a, list) and len(a) == 1 for a in got)
    ns = [a[0].n for a in got]
    assert ns == sorted(ns) and len(set(ns)) == len(ns), "each answer is a fresh read"
    main = threading.get_ident()
    #: After the one failure the answer is a direct read on the worker thread,
    #: handed over once: the last ticks' answers were not read on the loop.
    late = [a[0].n for a in got[-3:]]
    assert all(threads[n - 1] != main for n in late), (late, threads, main)


def test_a_read_that_raises_on_the_worker_is_logged_once_and_read_live(store, caplog):
    ahead = ReadAhead(store)
    main = threading.get_ident()

    def loop_only(s):
        if threading.get_ident() != main:
            raise RuntimeError("no read connection on this thread")
        return [{"ok": True}]

    with caplog.at_level(logging.WARNING, logger="brain.store.read_ahead"):
        for _ in range(5):
            worker = threading.Thread(target=ahead.prefetch)
            worker.start()
            worker.join()
            with ahead.serving():
                assert read_via(ahead, loop_only, tables=("ledger",)) == [{"ok": True}]
    logged = [r for r in caplog.records if r.name == "brain.store.read_ahead"]
    assert len(logged) == 1, [r.getMessage() for r in logged]
    assert "no read connection" in logged[0].getMessage()


# ======================================================================= 3


def test_a_restart_resumes_at_the_kept_cursor(store):
    moment = moment_mod.Moment(store, clock=lambda: 1000.0)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    migration_row(store, key="anon:nobody", retired_from="anon:gone")
    assert task._apply_migrations() == 0
    seen = task._seen_migration_id
    kept = store.get("state", rows.MIGRATION_CURSOR_STATE)
    assert kept and kept["json"]["id"] == seen

    #: The process stops; a re-key lands while it is down; a new one boots.
    moment.note("anon:450ed9", rows.FOCUS_RAISED_ADDRESSED)
    migration_row(store, key="id:Ryan", retired_from="anon:450ed9")
    again = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    assert again._apply_migrations() == 1, "the row that landed while down is applied"
    assert moment.focus_of("id:Ryan") == 1.0
    assert store.get("state", rows.MIGRATION_CURSOR_STATE)["json"]["id"] > seen


def test_with_no_kept_cursor_the_stranded_rows_apply_and_history_does_not(store, monkeypatch):
    moment = moment_mod.Moment(store, clock=lambda: 1000.0)
    #: History: more rows than one batch, every one before the defect.
    for i in range(moment_mod.MIGRATION_BATCH + 5):
        migration_row(store, key=f"anon:h{i}", retired_from=f"anon:old{i}")
    moment.note("anon:old0", rows.FOCUS_RAISED_ADDRESSED)
    time.sleep(0.002)
    stranded = migration_row(store, key="id:Ryan", retired_from="anon:450ed9")
    #: The cut is DERIVED from the row it seeds: the stranded row's own stamp.
    cut = store.query("ledger", where={"id": stranded})[0]["ts"]
    monkeypatch.setattr(moment_mod, "MIGRATIONS_STRANDED_SINCE", cut)
    moment.note("anon:450ed9", rows.FOCUS_RAISED_ADDRESSED)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    assert task._apply_migrations() == 1
    assert moment.focus_of("id:Ryan") == 1.0
    assert moment.focus_of("anon:old0") == 1.0, "history was replayed"
    assert task._seen_migration_id == stranded


def test_a_fresh_store_adopts_its_newest_row_and_not_its_oldest_batch(store):
    moment = moment_mod.Moment(store, clock=lambda: 1000.0)
    ids = [migration_row(store, key=f"anon:h{i}", retired_from=f"anon:old{i}")
           for i in range(moment_mod.MIGRATION_BATCH + 5)]
    moment.note(f"anon:old{moment_mod.MIGRATION_BATCH + 1}", rows.FOCUS_RAISED_ADDRESSED)
    task = moment_mod.MomentTask(store, moment, clock=lambda: 1000.0)
    assert task._apply_migrations() == 0
    assert task._seen_migration_id == ids[-1]
    assert task._apply_migrations() == 0, "the second read replays nothing"
    assert moment.focus_of(f"anon:old{moment_mod.MIGRATION_BATCH + 1}") == 1.0


# ======================================================================= 4


def _bootcount():
    spec = importlib.util.spec_from_file_location(
        "hexapod_bootcount", REPO / "tools" / "hexapod-bootcount.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


LOG = """\
2026-11-15 23:30:00,000 INFO brain: boot
2026-11-15 23:30:30,000 INFO brain: first minute, quiet
2026-11-15 23:34:54,000 WARNING brain.social.moment: moment: the key migrations could not be read
Traceback (most recent call last):
2026-11-15 23:35:10,000 ERROR brain.x: a late error
2026-11-15 23:39:59,999 ERROR brain.x: a late error
2026-11-15 23:40:00,000 ERROR brain.x: outside the ten minutes
2026-11-15 23:41:00,000 INFO brain: the log goes on
"""


def test_the_bootcount_reads_the_ten_minutes_after_boot(tmp_path, capsys):
    bc = _bootcount()
    lines = LOG.splitlines(keepends=True)
    boot = bc.parse(lines[0])
    name = boot.strftime("%Y-%m-%dT%H:%M:%SZ")
    seen, hits = bc.count(lines, {name: boot}, window=bc.TEN_MINUTES)
    assert len(hits[name]["ERROR"]) == 2 and len(hits[name]["WARNING"]) == 1
    first, first_hits = bc.count(lines, {name: boot})
    assert first_hits[name] == {"WARNING": [], "ERROR": []}, "the first minute was clean"

    log = tmp_path / "brain.log"
    log.write_text(LOG)
    assert bc.main([name, "--log", str(log)]) == 0
    out = capsys.readouterr().out
    assert "WARNING 0  ERROR 0" in out
    assert "ten minutes" in out and "WARNING 1  ERROR 2" in out
    assert "ten minutes NOT CLEAN" in out and "not closed" not in out
    assert "    2x ERROR brain.x: a late error" in out, "one entry with its count"


def test_the_bootcount_says_when_its_ten_minutes_have_not_closed(tmp_path, capsys):
    bc = _bootcount()
    lines = LOG.splitlines(keepends=True)
    boot = bc.parse(lines[0])
    log = tmp_path / "brain.log"
    log.write_text("".join(lines[:3]))
    assert bc.main([boot.strftime("%Y-%m-%dT%H:%M:%SZ"), "--log", str(log)]) == 0
    assert "not closed" in capsys.readouterr().out


# ======================================================================= 5


class _Hub:
    def __init__(self) -> None:
        self.frames: list = []

    def broadcast(self, frame, session=None) -> int:
        self.frames.append(frame)
        return 1


class _Hang:
    def __init__(self) -> None:
        self.release = asyncio.Event()

    def stream_turn(self, req):
        return self._run()

    async def _run(self):
        from brain.gateway import TextDelta

        await self.release.wait()
        yield TextDelta(text="Sure.")

    async def aclose(self) -> None:
        pass


T0 = 1_000.0


def _his(text: str, n: int) -> Turn:
    return Turn(text=text, trigger="voice", via="voice", speaker="id:Ryan",
                speaker_epoch="e1", session_id=SESSION, client_msg_id=f"m{n}")


@pytest.mark.asyncio
@pytest.mark.parametrize("where", ["admission", "promotion"])
async def test_mute_yourself_dropped_at_the_age_cap_still_mutes(store, where):
    switch = MuteSwitch(store, broadcast=_Hub().broadcast, writer="brain.body")
    cfg = dataclasses.replace(GateConfig(), presence_mode=MODE_OFF, rest_mode=MODE_OFF,
                              floor_mode=MODE_OFF, addressing_mode=MODE_ENFORCE)
    clock = ManualClock(T0)
    stack = GateStack(config=cfg, store=store, clock=clock,
                      wall_clock=lambda: 1_761_000_000.0)
    stack.addressing = addr.step_wake(addr.closed(T0), who="id:Ryan", now=T0).state
    stack.bind(withdraw=lambda who, for_s: None,
               mute_by_voice=functools.partial(Brain._voice_mute,
                                               types.SimpleNamespace(mute=switch)))
    gateway = _Hang()
    engine = RunEngine(store=store, gateway=gateway, broadcast=lambda sid, f: None,
                       clock=clock, gate=stack, merge_window_s=0.0)
    await engine.submit(_his("tell me about the weather", 1))
    await asyncio.sleep(0)
    request = _his("mute yourself", 2)
    _, admission = await engine.submit(request)
    assert admission is Admission.QUEUED
    clock.advance(engine.queue_age_cap_s + 1.0)
    if where == "admission":
        await engine.submit(_his("Reachy, what time is it", 3))
    else:
        gateway.release.set()
        await engine.drain()
    aborted = [r for r in store.query("runs", where={"run_id": request.run_id})
               if r["state"] == "ABORTED"]
    assert aborted and aborted[0]["gate"] == "queue-age-cap", "it was the age cap"
    assert switch.read() is True, "the request was dropped unspoken, and still mutes"
    gateway.release.set()
    await engine.drain()
