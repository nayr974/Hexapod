"""Contract tests for the store: `docs/contracts/store.md`.

One test per sentence of the contract that says something checkable, named after
the sentence so the mapping is auditable. `docs/results/08-brain-slice-1.md`
Part A carries the table.

The one case that is recorded rather than asserted is the last conformance
bullet: "Recall query over 50,000 synthetic embeddings plus FTS5 returns in
under 0.4 s on the GX10 (recorded, not asserted, on the Windows side)." The
50,000-row run is `bench/08/store_timing.py`; its output is
`bench/08/store-timing.txt`. What is asserted here is that the query shape works
and that the record exists.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
import sqlite3
import sys
from pathlib import Path

import pytest
import sqlite_vec
from brain.store import (
    APPEND_TABLES,
    EMBEDDING_DIM,
    KEYED_TABLES,
    MIGRATIONS_DIR,
    ColumnError,
    KnobBoundsError,
    SchemaVersionError,
    Store,
    StoreClient,
    StoreServer,
    TableKindError,
    UnknownTableError,
    utcnow,
)
from brain.store.migrate import migrate as apply_migrations

REPO_ROOT = Path(__file__).resolve().parents[2]

#: `docs/contracts/store.md`, the Tables table, in its own order.
CONTRACT_TABLES = (
    "turns",
    "runs",
    "tool_calls",
    "speaker_bindings",
    "jobs",
    "state",
    "ledger",
    "embeddings",
    "knobs",
    "entities",
    "face_prototypes",
)

ISO_MS = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$"

#: The migrations this build carries, read off the directory rather than typed
#: out. Task 11 adds files to `migrations/` from three agents at once and the
#: brief assigns their numbers, so the numbers are not contiguous and the newest
#: one moves; what the contract actually promises is that the schema version is
#: the newest file's number and that every file was applied exactly once. Both
#: are checked below, and `0001` and `0002` are still asserted by name.
MIGRATION_FILES = sorted(path.name for path in MIGRATIONS_DIR.glob("*.sql"))
MIGRATION_VERSIONS = [int(name[:4]) for name in MIGRATION_FILES]
MIGRATION_NAMES = [name[5:-4] for name in MIGRATION_FILES]
SCHEMA_VERSION = MIGRATION_VERSIONS[-1]


@pytest.fixture
def store(tmp_path: Path):
    """A fresh store in a tmp file, closed at the end of the test."""
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


def _rand_vector(rng: random.Random) -> list[float]:
    return [rng.uniform(-1.0, 1.0) for _ in range(EMBEDDING_DIM)]


def _pids_holding(path: Path) -> set[int]:
    """Every pid of this user with ``path`` open. The contract's /proc check.

    Other users' `/proc/<pid>/fd` is not readable, so this proves it for the
    processes this test could have started, which is what the test is about.
    """
    target = str(path.resolve())
    pids: set[int] = set()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            # `Path.iterdir` is a generator, so the `os.listdir` of this pid's
            # fd directory happens on the first step of the loop, not at the
            # call. That listing is the only thing this guard is for: it fails
            # when the pid is another user's (PermissionError) or has already
            # exited (FileNotFoundError, ProcessLookupError), and either way
            # there is nothing to prove about that pid.
            fds = (entry / "fd").iterdir()
            while True:
                try:
                    fd = next(fds)
                except StopIteration:
                    break
                try:
                    link = os.readlink(fd)
                except (
                    PermissionError,
                    FileNotFoundError,
                    ProcessLookupError,
                    OSError,
                ):
                    # One descriptor closed between the listing and the
                    # readlink. That costs us that fd and nothing more: a
                    # transient error inside a pid's own fd walk must never
                    # abandon the pid, or a live holder reads as absent.
                    continue
                if link == target:
                    pids.add(int(entry.name))
                    break
        except (PermissionError, FileNotFoundError, ProcessLookupError, OSError):
            continue
    return pids


@pytest.mark.parametrize("injected", [OSError, FileNotFoundError])
def test_pids_holding_survives_a_transient_error_inside_one_pids_own_fd_walk(
    store: Store,
    monkeypatch: pytest.MonkeyPatch,
    injected: type[OSError],
) -> None:
    """One bad descriptor costs one descriptor, never the whole pid.

    The flake this guards, measured at roughly one full-suite run in four:
    `_pids_holding` wrapped the entire inner fd loop in a single
    `except (... OSError): continue`, so a descriptor that closed between the
    directory listing and its `readlink` -- routine while the rest of the suite
    is churning fds -- abandoned that pid, and
    `test_conformance_socket_form_a_second_process_performs_all_four_calls`
    read `assert set() == {<pid>}` on a database this process demonstrably
    still held open.

    The injection is the real failure shape: exactly one `readlink` raises,
    only for a descriptor under this process's own `/proc/<pid>/fd`, and the
    walk must still find this pid. Extra read-only handles on the same file
    mean the one skipped descriptor can never be the only link to the target,
    so a pass here is the fix and not the draw of the listing order.
    """
    target = store.path.resolve()
    assert os.getpid() in _pids_holding(target), "control: this pid holds it"

    own_fd_dir = f"/proc/{os.getpid()}/fd/"
    real_readlink = os.readlink
    fired: list[str] = []

    def readlink_failing_once_under_own_fd(path, *args, **kwargs):  # type: ignore[no-untyped-def]
        if not fired and str(path).startswith(own_fd_dir):
            fired.append(str(path))
            raise injected(f"injected transient error on {path}")
        return real_readlink(path, *args, **kwargs)

    with open(target, "rb"), open(target, "rb"), open(target, "rb"):
        monkeypatch.setattr(os, "readlink", readlink_failing_once_under_own_fd)
        holders = _pids_holding(target)

    assert fired, f"the injection never fired: nothing walked {own_fd_dir}"
    assert os.getpid() in holders, (
        f"one {injected.__name__} on {fired[0]} dropped the whole pid: "
        f"{holders or 'set()'}"
    )


# --------------------------------------------------------------------- Scope
# "One database file, `hexapod.db`, WAL mode, owned by the brain process."


def test_scope_one_file_in_wal_mode_with_foreign_keys_on(store: Store) -> None:
    assert store.pragma("journal_mode") == "wal"
    assert store.pragma("foreign_keys") == 1
    assert store.path.name == "hexapod.db"


# -------------------------------------------------------------------- Tables


def test_tables_every_table_the_contract_names_exists(store: Store) -> None:
    missing = [t for t in CONTRACT_TABLES if t not in store.tables]
    assert missing == []


def test_tables_every_table_has_id_and_ts_keyed_tables_add_key_and_updated_at(
    store: Store,
) -> None:
    for table in CONTRACT_TABLES:
        columns = store.columns(table)
        assert "id" in columns, table
        assert "ts" in columns, table
        if table in KEYED_TABLES:
            assert "key" in columns, table
            assert "updated_at" in columns, table


def test_tables_the_keyed_and_append_split_is_the_contract_s(store: Store) -> None:
    #: BRIEF 799b (migration 0031): `memory_vectors`, the warm memory's kept vectors.
    assert KEYED_TABLES == {
        "speaker_bindings", "jobs", "state", "knobs", "entities", "face_prototypes",
        "memory_vectors",
    }
    #: BRIEF 566 (migration 0026): `finding_vectors`, `embeddings`' twin.
    #: BRIEF 592 (migration 0027): `scene_vectors`, the notices' index.
    assert APPEND_TABLES == {"turns", "runs", "tool_calls", "ledger", "embeddings",
                             "finding_vectors", "scene_vectors"}
    for table in CONTRACT_TABLES:
        expected = "keyed" if table in KEYED_TABLES else "append"
        assert store.kind(table) == expected, table


def test_tables_keyed_tables_have_a_unique_key(store: Store) -> None:
    store.set("entities", "e1", {"kind": "person", "label": "Ryan"}, writer="perception")
    store.set("entities", "e1", {"label": "Ryan again"}, writer="perception")
    assert len(store.query("entities")) == 1


def test_tables_embeddings_is_a_sqlite_vec_table_of_384_floats(store: Store) -> None:
    rng = random.Random(1)
    row_id = store.append(
        "embeddings",
        {"embedding": _rand_vector(rng), "source_table": "turns", "source_id": 7, "text": "hi"},
        writer="brain.recall",
    )
    stored = store.query("embeddings", where={"source_id": 7})
    assert len(stored) == 1
    assert stored[0]["id"] == row_id
    assert len(stored[0]["embedding"]) == EMBEDDING_DIM * 4  # float32 blob


def test_tables_fts5_indexes_the_turns_text(store: Store) -> None:
    store.append(
        "turns",
        {"session_id": "reachy", "role": "user", "text": "the kettle is boiling"},
        writer="brain.body",
    )
    hits = store.query("turns_fts", where={"turns_fts": "kettle"}, order="rank", limit=5)
    assert [h["text"] for h in hits] == ["the kettle is boiling"]


# ----------------------------------------------------------------------- API
# "get, set are for keyed tables ... append is for append-only tables ...
#  query is read-only and never joins ... writer is ... stored on every write."


def test_api_get_and_set_are_for_keyed_tables(store: Store) -> None:
    store.set("speaker_bindings", "spk-1", {"name": "Ryan"}, writer="brain.body")
    assert store.get("speaker_bindings", "spk-1")["name"] == "Ryan"
    assert store.get("speaker_bindings", "nobody") is None
    with pytest.raises(TableKindError):
        store.get("turns", "1")
    with pytest.raises(TableKindError):
        store.set("turns", "1", {"text": "no"}, writer="x")


def test_api_append_is_for_append_only_tables_and_returns_the_row_id(store: Store) -> None:
    first = store.append("ledger", {"source": "gateway", "json": {"n": 1}}, writer="brain.gateway")
    second = store.append("ledger", {"source": "gateway", "json": {"n": 2}}, writer="brain.gateway")
    assert second == first + 1
    with pytest.raises(TableKindError):
        store.append("state", {"json": 1}, writer="x")


def test_api_query_is_read_only_and_never_joins(store: Store) -> None:
    store.append("turns", {"session_id": "s", "role": "user", "text": "a"}, writer="w")
    before = store.query("turns")
    store.query("turns", where={"role": "user"}, order="id desc", limit=1)
    assert store.query("turns") == before
    # No join reaches the caller: `where` keys are columns of one table only.
    with pytest.raises(ColumnError):
        store.query("turns", where={"runs.state": "FINAL"})


def test_api_writer_is_stored_on_every_write(store: Store) -> None:
    store.append("turns", {"session_id": "s", "role": "user", "text": "a"}, writer="brain.body")
    store.set("state", "mute", {"json": False}, writer="brain.body")
    store.append(
        "embeddings",
        {"embedding": _rand_vector(random.Random(2)), "source_table": "turns", "source_id": 1},
        writer="brain.recall",
    )
    assert store.query("turns")[0]["writer"] == "brain.body"
    assert store.get("state", "mute")["writer"] == "brain.body"
    assert store.query("embeddings")[0]["writer"] == "brain.recall"


def test_api_timestamps_are_utc_iso8601_with_milliseconds(store: Store) -> None:
    store.append("turns", {"session_id": "s", "role": "user", "text": "a"}, writer="w")
    store.set("state", "k", {"json": 1}, writer="w")
    row = store.get("state", "k")
    for stamp in (store.query("turns")[0]["ts"], row["ts"], row["updated_at"]):
        assert re.match(ISO_MS, stamp), stamp


# --------------------------------------------------------------------- Rules


def test_rule_1_the_04_00_reset_is_a_boundary_not_a_delete(store: Store) -> None:
    for seq in range(3):
        store.append(
            "turns",
            {"session_id": "day-one", "turn_seq": seq, "role": "user", "text": f"t{seq}"},
            writer="brain.body",
        )
    before = store.query("turns")
    boundary = store.day_boundary(writer="brain.scheduler", session_id="day-two")
    record = boundary["json"]
    assert record["session_id"] == "day-two"
    assert record["previous_session_id"] is None
    assert record["boundary_seq"] == before[-1]["id"]
    assert store.current_session_id() == "day-two"
    # "Nothing is removed."
    assert store.query("turns") == before
    # And the next one carries the previous id forward.
    again = store.day_boundary(writer="brain.scheduler", session_id="day-three")
    assert again["json"]["previous_session_id"] == "day-two"


def test_rule_1_the_boundary_hour_is_04_00_local(store: Store) -> None:
    import datetime as dt

    from brain.store import BOUNDARY_HOUR, next_boundary, service_day

    assert BOUNDARY_HOUR == 4
    assert service_day(dt.datetime(2026, 9, 6, 3, 59)) == dt.date(2026, 9, 5)
    assert service_day(dt.datetime(2026, 9, 6, 4, 0)) == dt.date(2026, 9, 6)
    assert next_boundary(dt.datetime(2026, 9, 6, 3, 59)).hour == 4
    assert next_boundary(dt.datetime(2026, 9, 6, 3, 59)).date() == dt.date(2026, 9, 6)
    assert next_boundary(dt.datetime(2026, 9, 6, 4, 1)).date() == dt.date(2026, 9, 7)


def test_rule_2_retention_the_brain_never_prunes_the_append_tables(tmp_path: Path) -> None:
    path = tmp_path / "hexapod.db"
    with Store.open(path) as first:
        for table, value in (
            ("turns", {"session_id": "s", "role": "user", "text": "keep me"}),
            ("runs", {"run_id": "r", "session_id": "s", "state": "FINAL"}),
            ("tool_calls", {"run_id": "r", "name": "camera", "arguments": {}}),
            ("ledger", {"source": "scheduler", "json": {"job": "digest"}}),
        ):
            first.append(table, value, writer="w")
    # The API has no way to remove an APPEND row: no prune, no truncate, and
    # its one delete (BRIEF 831, Ryan's "should truely expire and be
    # deleted", for object rows) takes keyed tables only.
    assert [n for n in dir(Store) if n.split("_")[0] in ("delete", "prune", "truncate")] \
        == ["delete_if"]
    with Store.open(path) as second:
        for table in ("turns", "runs", "tool_calls", "ledger"):
            with pytest.raises(TableKindError):
                second.delete_if(table, {"1": {}})
            assert len(second.query(table)) == 1, table


def test_rule_3_knobs_bounds_survive_a_value_only_set(store: Store) -> None:
    store.set(
        "knobs",
        "floor_theta0",
        {"type": "float", "value": 0.35, "min": 0.0, "max": 1.0, "description": "the bar"},
        writer="console",
    )
    store.set("knobs", "floor_theta0", {"value": 0.5}, writer="console")
    knob = store.get("knobs", "floor_theta0")
    assert (knob["value"], knob["min"], knob["max"]) == (0.5, 0.0, 1.0)
    assert knob["description"] == "the bar"
    with pytest.raises(KnobBoundsError):
        store.set("knobs", "floor_theta0", {"value": 1.5}, writer="console")


def test_rule_4_a_render_failure_is_logged_and_never_blocks_a_write(store: Store) -> None:
    seen: list[tuple[str, str | None]] = []

    def broken(table: str, key: str | None) -> None:
        raise RuntimeError("SELF.md render failed")

    store.register_view_hook("broken", broken)
    store.register_view_hook("state-only", lambda t, k: seen.append((t, k)), tables=["state"])

    store.set("state", "mood", {"json": "calm"}, writer="brain.mind")
    row_id = store.append("turns", {"session_id": "s", "role": "user", "text": "a"}, writer="w")

    assert store.get("state", "mood")["json"] == "calm"
    assert row_id == 1
    assert seen == [("state", "mood")]  # the filtered hook did not see the turn


def test_rule_4_register_view_hook_is_the_registration_point_and_starts_empty(
    store: Store,
) -> None:
    assert store.view_hooks == ()
    store.register_view_hook("SELF.md", lambda t, k: None, tables=["state"])
    assert store.view_hooks == ("SELF.md",)


def test_rule_5_no_transaction_is_held_across_a_call(store: Store) -> None:
    conn = store._conn  # noqa: SLF001 - the point of the test is the connection state
    assert not conn.in_transaction
    store.append("turns", {"session_id": "s", "role": "user", "text": "a"}, writer="w")
    assert not conn.in_transaction
    store.set("state", "k", {"json": 1}, writer="w")
    assert not conn.in_transaction
    store.query("turns")
    assert not conn.in_transaction


def test_rule_6_embeddings_carry_their_source_table_and_id(store: Store) -> None:
    turn_id = store.append(
        "turns", {"session_id": "s", "role": "user", "text": "the kettle"}, writer="brain.body"
    )
    store.append(
        "embeddings",
        {
            "embedding": _rand_vector(random.Random(3)),
            "source_table": "turns",
            "source_id": turn_id,
            "text": "the kettle",
        },
        writer="brain.recall",
    )
    row = store.query("embeddings", where={"source_table": "turns"})[0]
    assert row["source_id"] == turn_id
    assert store.query("turns", where={"id": row["source_id"]})[0]["text"] == "the kettle"


# ------------------------------------------------------- Conformance tests
# The bulleted list at the end of docs/contracts/store.md, in its order.


def test_conformance_schema_creates_from_empty(tmp_path: Path) -> None:
    path = tmp_path / "hexapod.db"
    assert not path.exists()
    with Store.open(path) as store:
        assert set(CONTRACT_TABLES) <= set(store.tables)
    assert path.exists()


def test_conformance_schema_version_is_set(store: Store) -> None:
    assert store.schema_version == SCHEMA_VERSION
    row = store.get("state", "schema_version")
    assert row is not None and row["json"] == SCHEMA_VERSION


def test_conformance_a_second_open_with_a_newer_version_refuses(tmp_path: Path) -> None:
    path = tmp_path / "hexapod.db"
    with Store.open(path) as store:
        known = store.schema_version
        store.set("state", "schema_version", {"json": known + 1}, writer="a-newer-brain")
    with pytest.raises(SchemaVersionError) as excinfo:
        Store.open(path)
    assert str(known + 1) in str(excinfo.value)
    assert str(known) in str(excinfo.value)


def test_conformance_set_on_a_bounded_knob_outside_its_bounds_raises_with_the_bounds(
    store: Store,
) -> None:
    store.set(
        "knobs",
        "rest_tau_min",
        {"type": "int", "value": 60, "min": 1, "max": 600},
        writer="console",
    )
    with pytest.raises(KnobBoundsError) as excinfo:
        store.set("knobs", "rest_tau_min", {"value": 9000}, writer="console")
    message = str(excinfo.value)
    assert "min=1" in message and "max=600" in message
    with pytest.raises(KnobBoundsError):
        store.set("knobs", "rest_tau_min", {"value": 0}, writer="console")
    # The rejected write did not land.
    assert store.get("knobs", "rest_tau_min")["value"] == 60


def test_conformance_set_on_an_enum_knob_outside_its_choices_raises_with_the_choices(
    store: Store,
) -> None:
    store.set(
        "knobs",
        "speaker_labels",
        {"type": "enum", "value": "auto", "choices": ["auto", "always", "off"]},
        writer="console",
    )
    with pytest.raises(KnobBoundsError) as excinfo:
        store.set("knobs", "speaker_labels", {"value": "sometimes"}, writer="console")
    assert "auto" in str(excinfo.value) and "always" in str(excinfo.value)


def test_conformance_append_to_turns_round_trips_every_column(store: Store) -> None:
    value = {
        "session_id": "reachy",
        "turn_seq": 12,
        "role": "assistant",
        "text": "the kettle is on",
        "speaker": "spk-1",
        "speaker_epoch": "aosc-7f3a",
        "source": "voice",
        "run_id": "run-abc",
    }
    row_id = store.append("turns", value, writer="brain.turn")
    row = store.query("turns", where={"id": row_id})[0]
    for column, expected in value.items():
        assert row[column] == expected, column
    assert row["writer"] == "brain.turn"
    assert re.match(ISO_MS, row["ts"])


def test_conformance_append_to_runs_round_trips_every_column(store: Store) -> None:
    value = {
        "run_id": "run-abc",
        "session_id": "reachy",
        "state": "FINAL",
        "admission_priority": 100,
        "gate": "floor:respond margin=0.42",
        "ttft_ms": 980,
        "total_ms": 4210,
        "prompt_tokens": 4800,
        "cached_tokens": 3200,
        "completion_tokens": 47,
        "error": None,
    }
    row_id = store.append("runs", value, writer="brain.turn")
    row = store.query("runs", where={"id": row_id})[0]
    for column, expected in value.items():
        assert row[column] == expected, column


def test_conformance_query_with_where_order_limit_returns_the_expected_rows(
    store: Store,
) -> None:
    for seq, (session, role, text) in enumerate(
        [
            ("a", "user", "one"),
            ("a", "assistant", "two"),
            ("b", "user", "three"),
            ("a", "user", "four"),
        ]
    ):
        store.append(
            "turns",
            {"session_id": session, "turn_seq": seq, "role": role, "text": text},
            writer="w",
        )
    assert [r["text"] for r in store.query("turns", where={"session_id": "a"})] == [
        "one",
        "two",
        "four",
    ]
    assert [r["text"] for r in store.query("turns", where={"session_id": "a", "role": "user"})] == [
        "one",
        "four",
    ]
    assert [r["text"] for r in store.query("turns", order="id desc", limit=2)] == ["four", "three"]
    assert [r["text"] for r in store.query("turns", where={"role": ["user", "assistant"]})] == [
        "one",
        "two",
        "three",
        "four",
    ]
    assert [r["text"] for r in store.query("turns", where={"turn_seq": {">=": 2}})] == [
        "three",
        "four",
    ]
    assert store.query("turns", where={"session_id": "nothing"}) == []


def test_conformance_two_writer_names_on_the_same_key_the_last_one_wins(store: Store) -> None:
    store.set("state", "mute", {"json": False}, writer="brain.body")
    first = store.get("state", "mute")
    store.set("state", "mute", {"json": True}, writer="brain.console")
    second = store.get("state", "mute")
    assert second["writer"] == "brain.console"
    assert second["json"] is True
    assert second["updated_at"] >= first["updated_at"]
    assert second["ts"] == first["ts"]  # ts is the creation time, updated_at moves
    assert second["id"] == first["id"]


# ---------------------------------------------------------- the socket form
# "The socket form is the same four calls as JSON lines, one request per line,
#  one reply per line, over /run/hexapod/store.sock. Perception is the only
#  planned client." and "There is exactly one process with the file open for
#  writing."

# The four calls are made on the tables a perception client may actually write:
# task 31 Part B.6 put a (table, key-prefix) ACL on the socket
# (`brain/store/acl.py`), so `turns` and `speaker_bindings` -- which this script
# used before, and which no perception has ever written -- are now refused. What
# the conformance test asserts is unchanged: a second process performs all four
# calls and only one process holds the file open for writing.
CLIENT_SCRIPT = """
import asyncio, json, os, sys
from brain.store import StoreClient


async def main(sock):
    async with StoreClient(sock) as client:
        appended = await client.append(
            "ledger",
            {"source": "perception", "json": {"event": "second process was here"}},
            writer="perception",
        )
        await client.set(
            "entities", "person-9",
            {"kind": "person", "label": "Guest", "confidence": 0.5},
            writer="perception",
        )
        got = await client.get("entities", "person-9")
        rows = await client.query(
            "ledger", where={"source": "perception"}, order="id desc", limit=1
        )
    print(json.dumps({"pid": os.getpid(), "append": appended, "get": got, "query": rows}))
    sys.stdout.flush()
    sys.stdin.readline()  # stay alive so the parent can inspect /proc


asyncio.run(main(sys.argv[1]))
"""


@pytest.mark.asyncio
async def test_conformance_socket_form_a_second_process_performs_all_four_calls(
    tmp_path: Path,
) -> None:
    db = tmp_path / "hexapod.db"
    sock = tmp_path / "s.sock"
    with Store.open(db) as store:
        async with StoreServer(store, sock):
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                CLIENT_SCRIPT,
                str(sock),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                line = await asyncio.wait_for(proc.stdout.readline(), timeout=60)
                assert line, (await proc.stderr.read()).decode()
                payload = json.loads(line)

                # "the file is opened for writing by one process only", checked
                # by /proc while the second process is still alive, and by the
                # locking mode the store runs in.
                assert payload["pid"] != os.getpid()
                assert _pids_holding(db) == {os.getpid()}
                # WAL needs NORMAL locking for its shared-memory index; the one
                # writer is enforced by this architecture (everyone else comes
                # through the socket), not by an exclusive file lock.
                assert store.pragma("locking_mode") == "normal"
            finally:
                proc.stdin.close()
                await proc.wait()

        # All four calls landed in the one file.
        assert payload["append"] == 1
        assert payload["get"]["label"] == "Guest"
        assert payload["get"]["writer"] == "perception"
        assert payload["query"][0]["json"]["event"] == "second process was here"
        assert store.query("ledger")[0]["writer"] == "perception"
        assert store.get("entities", "person-9")["confidence"] == 0.5


@pytest.mark.asyncio
async def test_socket_form_is_json_lines_one_request_and_one_reply_per_line(
    tmp_path: Path,
) -> None:
    with Store.open(tmp_path / "hexapod.db") as store:
        sock = tmp_path / "s.sock"
        async with StoreServer(store, sock):
            reader, writer = await asyncio.open_unix_connection(str(sock))
            requests = [
                {"id": 1, "method": "append", "args": {
                    "table": "ledger",
                    "value": {"source": "perception", "json": {"seen": 1}},
                    "writer": "perception",
                }},
                {"id": 2, "method": "query", "args": {"table": "ledger"}},
                {"id": 3, "method": "nope", "args": {}},
            ]
            writer.write(b"".join(json.dumps(r).encode() + b"\n" for r in requests))
            await writer.drain()
            replies = [json.loads(await reader.readline()) for _ in requests]
            writer.close()
        assert [r["id"] for r in replies] == [1, 2, 3]
        assert replies[0] == {"id": 1, "ok": True, "result": 1}
        assert replies[1]["result"][0]["json"] == {"seen": 1}
        assert replies[2]["ok"] is False
        assert replies[2]["error"]["type"] == "StoreError"


@pytest.mark.asyncio
async def test_socket_form_re_raises_the_store_s_own_error_classes(tmp_path: Path) -> None:
    with Store.open(tmp_path / "hexapod.db") as store:
        sock = tmp_path / "s.sock"
        store.set("knobs", "k", {"type": "int", "value": 1, "min": 0, "max": 5}, writer="console")
        # `acl=None`: this test is about the error classes crossing the wire,
        # and the contract's named example is a knob out of bounds -- which the
        # perception ACL (task 31 B.6) would refuse one layer earlier, with a
        # different class. The ACL has its own tests in
        # `tests/rules/test_store_acl.py`; nothing in the brain passes acl=None.
        async with StoreServer(store, sock, acl=None), StoreClient(sock) as client:
            with pytest.raises(KnobBoundsError) as excinfo:
                await client.set("knobs", "k", {"value": 9}, writer="console")
            assert "max=5" in str(excinfo.value)
            with pytest.raises(UnknownTableError):
                await client.query("nowhere")


@pytest.mark.asyncio
async def test_socket_form_carries_an_embedding_vector_across_json(tmp_path: Path) -> None:
    with Store.open(tmp_path / "hexapod.db") as store:
        sock = tmp_path / "s.sock"
        vector = _rand_vector(random.Random(4))
        async with StoreServer(store, sock), StoreClient(sock) as client:
            await client.append(
                "embeddings",
                {"embedding": vector, "source_table": "turns", "source_id": 1},
                writer="perception",
            )
            hits = await client.query("embeddings", where={"embedding": vector}, limit=1)
        assert hits[0]["source_id"] == 1
        assert isinstance(hits[0]["embedding"], bytes)


# ------------------------------------------------------ recall, and its cost
# "Recall query over 50,000 synthetic embeddings plus FTS5 returns in under
#  0.4 s on the GX10 (recorded, not asserted, on the Windows side)."


def test_conformance_recall_over_embeddings_and_fts5_returns_the_planted_rows(
    store: Store,
) -> None:
    rng = random.Random(5)
    planted = _rand_vector(rng)
    for index in range(500):
        turn_id = store.append(
            "turns",
            {"session_id": "s", "turn_seq": index, "role": "user", "text": f"filler line {index}"},
            writer="w",
        )
        store.append(
            "embeddings",
            {"embedding": _rand_vector(rng), "source_table": "turns", "source_id": turn_id},
            writer="brain.recall",
        )
    needle_id = store.append(
        "turns",
        {"session_id": "s", "turn_seq": 500, "role": "user", "text": "the kettle is boiling"},
        writer="w",
    )
    store.append(
        "embeddings",
        {"embedding": planted, "source_table": "turns", "source_id": needle_id},
        writer="brain.recall",
    )
    # The two legs of recall (docs/rules/brain-core.md section 8, "Recall: legs").
    nearest = store.query("embeddings", where={"embedding": planted}, limit=3)
    assert nearest[0]["source_id"] == needle_id
    assert len(nearest) == 3
    hits = store.query("turns_fts", where={"turns_fts": "kettle"}, order="rank", limit=2)
    assert [h["id"] for h in hits] == [needle_id]


def test_conformance_the_50000_row_recall_timing_is_recorded_not_asserted() -> None:
    """The contract records this number rather than asserting it. This checks the record."""
    record = REPO_ROOT / "bench" / "08" / "store-timing.txt"
    assert record.is_file(), f"{record} is missing; run bench/08/store_timing.py on the box"
    text = record.read_text()
    assert "50000" in text.replace(",", "")
    assert "sqlite-vec" in text and "FTS5" in text


# ------------------------------------------------------------- migrations


def test_migrations_are_numbered_and_recorded_in_schema_migrations(store: Store) -> None:
    applied = store.query("schema_migrations", order="version")
    assert [row["version"] for row in applied] == MIGRATION_VERSIONS
    assert [row["name"] for row in applied] == MIGRATION_NAMES
    assert all(re.match(ISO_MS, row["applied_at"]) for row in applied)
    names = sorted(path.name for path in MIGRATIONS_DIR.glob("*.sql"))
    assert names[:2] == ["0001_initial.sql", "0002_speaker_epoch_text.sql"]
    assert all(re.match(r"^\d{4}_.+\.sql$", name) for name in names)
    assert store.schema_version == SCHEMA_VERSION == MIGRATION_VERSIONS[-1]


def test_migrations_are_not_reapplied_on_a_second_open(tmp_path: Path) -> None:
    path = tmp_path / "hexapod.db"
    with Store.open(path) as first:
        first.append("turns", {"session_id": "s", "role": "user", "text": "survive"}, writer="w")
        first_rows = first.query("schema_migrations", order="version")
        applied_at = [row["applied_at"] for row in first_rows]
    with Store.open(path) as second:
        rows = second.query("schema_migrations", order="version")
        assert [row["applied_at"] for row in rows] == applied_at
        assert len(rows) == len(MIGRATION_VERSIONS)
        assert second.query("turns")[0]["text"] == "survive"


# ------------------------------------------- migration 0002: speaker_epoch TEXT


def _column_type(path: Path, table: str, column: str) -> str:
    """The declared type of one column, straight from `PRAGMA table_info`."""
    conn = sqlite3.connect(str(path))
    try:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    finally:
        conn.close()
    return next(row[2] for row in rows if row[1] == column)


def _turns_indexes(path: Path) -> list[str]:
    conn = sqlite3.connect(str(path))
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'turns' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    finally:
        conn.close()
    return [row[0] for row in rows]


#: The rows the v1 fixture plants: two integer epochs and a NULL.
V1_TURNS = (
    ("the kettle is on", 3),
    ("hello there", 7),
    ("no epoch at all", None),
)


def _v1_database(tmp_path: Path) -> Path:
    """A database at schema version 1, written by the real migrator.

    Version 1's `turns` differed from head in exactly one column, so instead of
    a second copy of the whole schema this takes today's `schema.sql` and puts
    `speaker_epoch` back to INTEGER. Everything else -- the tables, the
    indexes, the FTS5 index and its triggers, the `schema_migrations` row and
    `state.schema_version` -- is written by `brain.store.migrate` against a
    migrations directory holding only 0001, so what comes out is a real v1
    database and not a hand-built approximation of one.
    """
    head = (MIGRATIONS_DIR.parent / "schema.sql").read_text(encoding="utf-8")
    v1_schema = re.sub(
        r"^(\s*speaker_epoch\s+)TEXT,.*$", r"\1INTEGER,", head, count=1, flags=re.MULTILINE
    )
    assert "speaker_epoch INTEGER," in v1_schema, "schema.sql no longer matches the v1 patch"
    root = tmp_path / "v1"
    (root / "migrations").mkdir(parents=True)
    (root / "schema.sql").write_text(v1_schema, encoding="utf-8")
    (root / "migrations" / "0001_initial.sql").write_text(
        "-- include: schema.sql\n", encoding="utf-8"
    )

    path = tmp_path / "hexapod.db"
    conn = sqlite3.connect(str(path), isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        assert apply_migrations(conn, now=utcnow(), directory=root / "migrations") == 1
        for seq, (text, epoch) in enumerate(V1_TURNS, start=1):
            conn.execute(
                "INSERT INTO turns (ts, writer, session_id, turn_seq, role, text, speaker, "
                "speaker_epoch, source, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (utcnow(), "brain.turn", "reachy", seq, "user", text, "spk-1", epoch, "voice",
                 f"r{seq}"),
            )
    finally:
        conn.close()
    assert _column_type(path, "turns", "speaker_epoch") == "INTEGER"
    return path


def test_migration_0002_a_fresh_database_declares_speaker_epoch_text(tmp_path: Path) -> None:
    path = tmp_path / "hexapod.db"
    with Store.open(path) as store:
        assert store.schema_version == SCHEMA_VERSION
        applied = store.query("schema_migrations", order="version")
        assert [row["version"] for row in applied] == MIGRATION_VERSIONS
    # 0002 runs on a fresh database too -- `schema.sql` already has TEXT, and
    # the rebuild is written to be a no-op there (see the migration's header).
    assert _column_type(path, "turns", "speaker_epoch") == "TEXT"
    assert _turns_indexes(path) == [
        "turns_proposal", "turns_run", "turns_session_id", "turns_session_seq",
        "turns_speech", "turns_ts",
    ]  # turns_speech is 0009's, turns_proposal is 0010's, turns_session_id is
    # 0030's (brief 797); the rest are 0001's


def test_migration_0002_converts_a_version_1_database_and_keeps_its_rows(tmp_path: Path) -> None:
    path = _v1_database(tmp_path)
    with Store.open(path) as store:
        assert store.schema_version == SCHEMA_VERSION
        rows = store.query("turns", order="id")
        # The integers come back as the strings the protocol says they are.
        assert [row["speaker_epoch"] for row in rows] == ["3", "7", None]
        assert all(isinstance(row["speaker_epoch"], str) for row in rows[:2])
        # And nothing else on the row moved.
        assert [row["text"] for row in rows] == [text for text, _ in V1_TURNS]
        assert [row["turn_seq"] for row in rows] == [1, 2, 3]
        assert [row["run_id"] for row in rows] == ["r1", "r2", "r3"]
        assert {row["speaker"] for row in rows} == {"spk-1"}
        assert {row["writer"] for row in rows} == {"brain.turn"}
        assert all(re.match(ISO_MS, row["ts"]) for row in rows)
    assert _column_type(path, "turns", "speaker_epoch") == "TEXT"
    assert _turns_indexes(path) == [
        "turns_proposal", "turns_run", "turns_session_id", "turns_session_seq",
        "turns_speech", "turns_ts",
    ]  # turns_speech is 0009's, turns_proposal is 0010's, turns_session_id is
    # 0030's (brief 797); the rest are 0001's


def test_migration_0002_rebuilds_the_fts_index_over_the_new_turns_table(tmp_path: Path) -> None:
    path = _v1_database(tmp_path)
    with Store.open(path) as store:
        kettle = store.query("turns", where={"text": V1_TURNS[0][0]})[0]["id"]
        # The index the migration rebuilt still finds the pre-migration row...
        hits = store.query("turns_fts", where={"turns_fts": "kettle"}, order="rank")
        assert [hit["id"] for hit in hits] == [kettle]
        assert hits[0]["text"] == V1_TURNS[0][0]
        # ...and the recreated triggers still index a row written afterwards.
        fresh = store.append(
            "turns",
            {"session_id": "reachy", "role": "user", "text": "the kettle is loud"},
            writer="brain.turn",
        )
        found = store.query("turns_fts", where={"turns_fts": "kettle"})
        assert {hit["id"] for hit in found} == {kettle, fresh}


def test_migration_0002_a_string_speaker_epoch_round_trips_as_a_string(store: Store) -> None:
    row_id = store.append(
        "turns",
        {"session_id": "reachy", "role": "user", "text": "hi", "speaker_epoch": "7"},
        writer="brain.turn",
    )
    epoch = store.query("turns", where={"id": row_id})[0]["speaker_epoch"]
    assert epoch == "7"
    assert isinstance(epoch, str)
    # The protocol's own shape (`body-protocol-v1.md` 3.1), for good measure.
    hexy = store.append(
        "turns",
        {"session_id": "reachy", "role": "user", "text": "hi", "speaker_epoch": "aosc-7f3a"},
        writer="brain.turn",
    )
    assert store.query("turns", where={"id": hexy})[0]["speaker_epoch"] == "aosc-7f3a"


# ---------------------------------------- migration 0005: ledger.source widens

#: The twenty-five values `ledger.source` takes from migration 0008 on. The first
#: five are task 08's; `memory` is what the task 12 memory tools write
#: (`REWRITE-PLAN.md:697`) and the next four are the 6.4 shapes that keep a
#: ledger of their own (`REWRITE-PLAN.md:676-686`), all five added by 0005.
#: `console` was added by migration 0006 for the console API's rule 4, "Every
#: write is a `ledger` row with `source: console`"
#: (`docs/contracts/console-api.md`, task 13 Part A). The last four were added
#: by migration 0007 for the mind's own engines (task 14 Part A): `taste` (the
#: verdict miner's shadow log), `rhythm` (the occurrence ledger of ripe
#: deviations), `intent` (the *spoken* intent ledger's binds -- not soma's
#: robot on/off intent) and `route` (the inner-voice route's per-tick
#: decision). Migration 0008 added the last five for the nightly faculties
#: (task 18 Part B): `rituals` (the beat log and its lifecycle transitions),
#: `episodic` (a night's episode and its L2/L3 transitions), `people` (the
#: curator's per-person outcome and the fact archive events), `intentions`
#: (the robot's OWN "when X, do Y" ledger -- never `intent`, which is the
#: *spoken* one), `predict` (the forecast ring and consume log) and the five
#: reflective faculties `loom`, `reverie`, `replay`, `preoccupation` and
#: `belief` (Part C), one value each because `source` is the column recall and
#: the console filter on. Typed out here rather than read off
#: `schema.sql`, because this list *is* the contract
#: (`docs/contracts/store.md`, Tables) and a test that reads the value it is
#: checking asserts nothing.
LEDGER_SOURCES = (
    "model_gateway",
    "scheduler",
    "perception",
    "gateway",
    "integration",
    "memory",
    "mood",
    "soma",
    "appraiser",
    "becoming",
    "console",
    "taste",
    "rhythm",
    "intent",
    "route",
    "rituals",
    "episodic",
    "people",
    "intentions",
    "predict",
    "loom",
    "reverie",
    "replay",
    "preoccupation",
    "belief",
    "social",
)

#: The five `ledger` rows a v4 database is built with below: every source that
#: existed before 0005, so the copy is proved to preserve all of them.
V4_LEDGER = (
    ("model_gateway", {"method": "chat", "note": "the kettle boiled over"}),
    ("gateway", {"event": "tool_loop", "calls": 2}),
    ("scheduler", {"job": "digest", "state": "ok"}),
    ("perception", {"seen": "a face at the door"}),
    ("integration", {"transition": "reachable"}),
)


def _ledger_check(path: Path) -> str:
    """The CHECK clause SQLite actually stored for `ledger`, whitespace flattened."""
    conn = sqlite3.connect(str(path))
    try:
        sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'ledger'"
        ).fetchone()[0]
    finally:
        conn.close()
    return " ".join(sql.split())


def _ledger_sources(path: Path) -> list[str]:
    body = _ledger_check(path).split("CHECK (source IN (", 1)[1].split("))", 1)[0]
    return [part.strip().strip("'") for part in body.split(",")]


def _v4_database(tmp_path: Path) -> Path:
    """A database at schema version 4, written by the real migrator.

    Version 4's `ledger` differed from head in exactly one place -- the CHECK on
    `source` listed five values -- so, as `_v1_database` does for 0002, this
    takes today's `schema.sql` and puts that clause back, then runs the real
    0001, 0002 and 0004 against it. What comes out is a real v4 database: the
    tables, the indexes, both FTS5 indexes and their triggers, the
    `schema_migrations` rows and `state.schema_version`.
    """
    head = (MIGRATIONS_DIR.parent / "schema.sql").read_text(encoding="utf-8")
    v4_schema = head.replace(
        "    source TEXT NOT NULL CHECK (source IN (\n"
        "               'model_gateway', 'scheduler', 'perception', 'gateway', 'integration',\n"
        "               'memory', 'mood', 'soma', 'appraiser', 'becoming', 'console',\n"
        "               'taste', 'rhythm', 'intent', 'route',\n"
        "               'rituals', 'episodic', 'people', 'intentions', 'predict',\n"
        "               'loom', 'reverie', 'replay', 'preoccupation', 'belief',\n"
        "               'social')),",
        "    source TEXT NOT NULL CHECK (source IN (\n"
        "               'model_gateway', 'scheduler', 'perception', 'gateway', 'integration')),",
        1,
    )
    assert "'memory', 'mood'" not in v4_schema, "schema.sql no longer matches the v4 patch"
    root = tmp_path / "v4"
    (root / "migrations").mkdir(parents=True)
    (root / "schema.sql").write_text(v4_schema, encoding="utf-8")
    (root / "migrations" / "0001_initial.sql").write_text(
        "-- include: schema.sql\n", encoding="utf-8"
    )
    # 0002 and 0004 are the real files: a v4 database is what they produce.
    for name in ("0002_speaker_epoch_text.sql", "0004_recall.sql"):
        (root / "migrations" / name).write_text(
            (MIGRATIONS_DIR / name).read_text(encoding="utf-8"), encoding="utf-8"
        )

    path = tmp_path / "hexapod.db"
    conn = sqlite3.connect(str(path), isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        assert apply_migrations(conn, now=utcnow(), directory=root / "migrations") == 4
        for source, payload in V4_LEDGER:
            conn.execute(
                "INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
                (utcnow(), "brain.test", source, json.dumps(payload)),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO ledger (ts, writer, source, json) VALUES (?, ?, ?, ?)",
                (utcnow(), "brain.test", "memory", "{}"),
            )
    finally:
        conn.close()
    assert _ledger_sources(path) == list(LEDGER_SOURCES[:5])
    return path


def test_migrations_0005_to_0008_a_fresh_database_declares_all_twenty_five_sources(
    tmp_path: Path,
) -> None:
    path = tmp_path / "hexapod.db"
    with Store.open(path) as store:
        assert store.schema_version == SCHEMA_VERSION
        applied = store.query("schema_migrations", order="version")
        assert [row["version"] for row in applied] == MIGRATION_VERSIONS
        # 0005 to 0008 run on a fresh database too -- `schema.sql` already
        # carries the twenty-five values and each rebuild is a no-op in content
        # (their headers).
        for source in LEDGER_SOURCES:
            store.append("ledger", {"source": source, "json": {"s": source}}, writer="w")
    assert _ledger_sources(path) == list(LEDGER_SOURCES)


def test_migration_0005_the_memory_tools_source_is_accepted_and_a_bogus_one_is_not(
    store: Store,
) -> None:
    """Difference C1, closed. `docs/results/12-brain-slice-3.md` "Migration 0005"."""
    row_id = store.append(
        "ledger",
        {"source": "memory", "json": {"event": "remember_fact", "family": "memory"}},
        writer="brain.tools.memory",
    )
    assert store.query("ledger", where={"id": row_id})[0]["source"] == "memory"
    with pytest.raises(sqlite3.IntegrityError):
        store.append("ledger", {"source": "bogus", "json": {}}, writer="w")


def test_migration_0005_widens_a_version_4_database_and_keeps_its_ledger_rows(
    tmp_path: Path,
) -> None:
    path = _v4_database(tmp_path)
    with Store.open(path) as store:
        assert store.schema_version == SCHEMA_VERSION
        rows = store.query("ledger", order="id")
        # Same rows, same ids, same order, same everything.
        assert [row["id"] for row in rows] == [1, 2, 3, 4, 5]
        assert [row["source"] for row in rows] == [source for source, _ in V4_LEDGER]
        assert [row["json"] for row in rows] == [payload for _, payload in V4_LEDGER]
        assert {row["writer"] for row in rows} == {"brain.test"}
        assert all(re.match(ISO_MS, row["ts"]) for row in rows)
        # And the values the four rebuilds were for are now accepted, on the
        # same table: 0005's `memory`, 0006's `console`, 0007's four and
        # 0008's ten.
        store.append("ledger", {"source": "memory", "json": {"m": 1}}, writer="w")
        store.append("ledger", {"source": "console", "json": {"c": 1}}, writer="w")
        for source in ("taste", "rhythm", "intent", "route",
                       "rituals", "episodic", "people", "intentions", "predict",
                       "loom", "reverie", "replay", "preoccupation", "belief"):
            store.append("ledger", {"source": source, "json": {"s": source}},
                         writer="mind." + source)
    assert _ledger_sources(path) == list(LEDGER_SOURCES)


def test_migration_0005_keeps_the_index_and_the_rows_and_0030_drops_ledger_fts(
    tmp_path: Path,
) -> None:
    """0005 rebuilt `ledger_fts` over its new table; BRIEF 797's 0030 drops it
    (Ryan: "Drop the index."). What still holds at the head: the row the old
    index found is in `ledger` unchanged, and a `memory` write is findable by
    recall's own index (`ledger_recall_fts`, 0024) in the same session."""
    path = _v4_database(tmp_path)
    conn = sqlite3.connect(str(path))
    try:
        before = conn.execute(
            "SELECT COUNT(*) FROM ledger_fts WHERE ledger_fts MATCH 'kettle'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert before == 1

    with Store.open(path) as store:
        assert "ledger_fts" not in store.tables
        row = store.query("ledger", where={"id": 1})[0]
        assert row["source"] == "model_gateway"
        assert "kettle" in json.dumps(row["json"])
        fresh = store.append(
            "ledger",
            {"source": "memory", "json": {"event": "remember_fact", "fact": "kettle is loud"}},
            writer="brain.tools.memory",
        )
        found = store.query("ledger_recall_fts", where={"ledger_recall_fts": "kettle"})
        assert [hit["id"] for hit in found] == [fresh]

    conn = sqlite3.connect(str(path))
    try:
        indexes = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'ledger' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        #: TASK 112 B.6 added `ledger_source_event_id`, and 0005's own claim is
        #: unchanged by it: what this test is for is that 0005's rebuild does not
        #: LOSE `ledger_source_ts`, which it does not. Asserted as a superset so
        #: a future index does not fail a test about a different migration, with
        #: `ledger_source_ts` still named explicitly because that is the one 0005
        #: is about.
        names = [row[0] for row in indexes]
        assert "ledger_source_ts" in names, names
        assert names == sorted(names), "listed in name order, as the query asks"
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        conn.close()

# ------------------------------ migration 0011: the face bank (task 32 Part A.1)
#
# `face_prototypes` is new and `entities` gains `face_person_id` and
# `enrolled_by`. The rule these tests hold is `schema.sql`'s header: a fresh
# database and a migrated one are the same database.


def _table_shape(path: Path, table: str) -> list[tuple]:
    """(name, type, notnull, default, pk) per column, as SQLite reports them."""
    conn = sqlite3.connect(str(path))
    try:
        return [tuple(row[1:]) for row in conn.execute(f'PRAGMA table_info("{table}")')]
    finally:
        conn.close()


def _indexes_on(path: Path, table: str) -> list[tuple[str, int, list[str]]]:
    """(name, unique, columns) for every named index on ``table``."""
    conn = sqlite3.connect(str(path))
    try:
        out = []
        for _, name, unique, _origin, _partial in conn.execute(f'PRAGMA index_list("{table}")'):
            if name.startswith("sqlite_autoindex"):
                continue
            cols = [row[2] for row in conn.execute(f'PRAGMA index_info("{name}")')]
            out.append((name, unique, cols))
        return sorted(out)
    finally:
        conn.close()


#: The entity rows the pre-0011 fixture plants: a named person, a stranger and
#: an object, so the rebuild is proved to carry all three kinds across.
V10_ENTITIES = (
    ("id:ryan", "person", "Ryan", 0.91, "head"),
    ("anon:15b0c1", "person", None, 0.5, "head"),
    ("obj:kettle", "object", "kettle", 0.8, "fused"),
)


def _v10_schema() -> str:
    """Today's `schema.sql` with 0011's additions taken back out.

    Version 10's schema differed from head in exactly two places -- `entities`
    had neither face column, and `face_prototypes` did not exist -- so, as
    `_v1_database` does for 0002 and `_v4_database` for 0005, this patches the
    head rather than keeping a second copy of the whole schema, and asserts the
    patch still matches.
    """
    head = (MIGRATIONS_DIR.parent / "schema.sql").read_text(encoding="utf-8")

    # BRIEF 648: 0028's two `state` indexes were not in v10 (0028 adds them),
    # and one names the `$.merged_into` path the entity assertion below reads.
    start = head.index("-- Migration 0028 (BRIEF 648)")
    end = head.index("-- Replaces reachyd.env tunables", start)
    head = head[:start] + head[end:]

    # `entities` loses 0011's two columns, 0012's `merged_into`, 0015's
    # `retired_reason` and 0017's four -- one contiguous block since task 34
    # Part C, and still one -- and the comma that introduced them.
    start = head.index("    -- Migration 0011: who this is")
    end = head.index("    pose_age_s     REAL\n", start) + len(
        "    pose_age_s     REAL\n"
    )
    head = head[:start] + head[end:]
    head = head.replace(
        "    source     TEXT CHECK (source IS NULL OR source IN ('head', 'body', 'fused')),\n",
        "    source     TEXT CHECK (source IS NULL OR source IN ('head', 'body', 'fused'))\n",
        1,
    )
    # `face_prototypes`, its two indexes and `entities_face_person` all sit
    # between `entities_kind` and the search-index divider.
    start = head.index("-- Migration 0011: pid -> the row")
    end = head.index("-- ------------------------------------------------------------- search")
    head = head[:start] + head[end:]

    assert "face_prototypes" not in head, "schema.sql no longer matches the v10 patch"
    assert "enrolled_by" not in head, "schema.sql no longer matches the v10 patch"
    assert "face_person_id" not in head, "schema.sql no longer matches the v10 patch"
    assert "merged_into" not in head, "schema.sql no longer matches the v10 patch"
    assert "retired_reason" not in head, "schema.sql no longer matches the v10 patch"
    for column in ("body_yaw_deg", "yaw_frame", "head_yaw_deg", "pose_age_s"):
        assert column not in head, "schema.sql no longer matches the v10 patch"
    assert "entities_kind" in head, "the v10 patch cut too much"
    return head


def _v10_database(tmp_path: Path) -> Path:
    """A database at schema version 10, written by the real migrator."""
    root = tmp_path / "v10"
    (root / "migrations").mkdir(parents=True)
    (root / "schema.sql").write_text(_v10_schema(), encoding="utf-8")
    (root / "migrations" / "0001_initial.sql").write_text(
        "-- include: schema.sql\n", encoding="utf-8"
    )
    # 0002 through 0010 are the real files: a v10 database is what they produce.
    for name in MIGRATION_FILES:
        if name.startswith("0001") or int(name[:4]) > 10:
            continue
        (root / "migrations" / name).write_text(
            (MIGRATIONS_DIR / name).read_text(encoding="utf-8"), encoding="utf-8"
        )

    path = tmp_path / "hexapod.db"
    conn = sqlite3.connect(str(path), isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        assert apply_migrations(conn, now=utcnow(), directory=root / "migrations") == 10
        for key, kind, label, confidence, source in V10_ENTITIES:
            conn.execute(
                "INSERT INTO entities (key, ts, updated_at, writer, kind, label, confidence, "
                "source, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (key, utcnow(), utcnow(), "perception.room", kind, label, confidence,
                 source, utcnow()),
            )
    finally:
        conn.close()
    assert [c[0] for c in _table_shape(path, "entities")][-1] == "source"
    return path


def test_migration_0011_up_on_a_v10_store_keeps_every_entity_row(tmp_path: Path) -> None:
    """The rebuild is a rebuild: three rows in, three rows out, unchanged."""
    path = _v10_database(tmp_path)
    with Store.open(path) as store:
        assert store.schema_version == SCHEMA_VERSION
        rows = store.query("entities", order="id")
        assert [r["key"] for r in rows] == [key for key, *_ in V10_ENTITIES]
        assert [r["kind"] for r in rows] == [kind for _, kind, *_ in V10_ENTITIES]
        assert [r["label"] for r in rows] == [label for _, _, label, *_ in V10_ENTITIES]
        assert [r["confidence"] for r in rows] == [c for *_, c, _ in V10_ENTITIES]
        assert [r["source"] for r in rows] == [s for *_, s in V10_ENTITIES]
        # The new columns exist and are NULL on every carried row: nobody has
        # been enrolled yet, which is exactly the state slice 1 left behind.
        assert [r["face_person_id"] for r in rows] == [None, None, None]
        assert [r["enrolled_by"] for r in rows] == [None, None, None]

    assert _indexes_on(path, "entities") == [
        ("entities_face_person", 0, ["face_person_id"]),
        ("entities_kind", 0, ["kind"]),
        # BRIEF 393: migration 0022, the roster read's range index.
        ("entities_kind_last_seen", 0, ["kind", "last_seen"]),
        # BRIEF 824: migration 0032, the named person rows (partial).
        ("entities_person_label", 0, ["kind", "label"]),
        # BRIEF 826: migration 0033, the merged person rows (partial).
        ("entities_person_merged", 0, ["kind", "merged_into"]),
        # BRIEF 941 (a): migration 0034, the standing person rows (partial,
        # its middle column the retirement mark, an expression).
        ("entities_person_standing", 0, ["kind", None, "last_seen"]),
    ]
    conn = sqlite3.connect(str(path))
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        conn.close()


def test_migration_0011_a_fresh_database_and_a_migrated_one_are_the_same_shape(
    tmp_path: Path,
) -> None:
    """`schema.sql`'s header, asserted: "a fresh database is created with the
    new shape, and ... a new numbered migration brings an existing database to
    the same shape".

    Compared structurally and not as DDL text, because a rebuilt table comes
    back from SQLite quoted, reindented and stripped of its comments -- `turns`
    and `ledger` already do, from 0002 and 0005-0010 -- and none of that is a
    difference in the database.
    """
    migrated = _v10_database(tmp_path)
    with Store.open(migrated) as store:
        assert store.schema_version == SCHEMA_VERSION
    fresh = tmp_path / "fresh.db"
    with Store.open(fresh) as store:
        assert store.schema_version == SCHEMA_VERSION

    for table in ("entities", "face_prototypes"):
        assert _table_shape(fresh, table) == _table_shape(migrated, table), table
        assert _indexes_on(fresh, table) == _indexes_on(migrated, table), table


def test_migration_0011_face_prototypes_is_a_bank_of_twelve_slots_not_an_append_log(
    store: Store,
) -> None:
    """The UNIQUE index is the constraint: an upsert of slot 3 lands on slot 3."""
    vector = b"\x00" * 2048
    other = b"\x01" * 2048
    store.set(
        "face_prototypes",
        "anon:15b0c1#3",
        {"person_key": "anon:15b0c1", "prototype_index": 3, "embedding": vector,
         "bucket": "1,0,2", "quality": 0.72, "first_seen": utcnow(), "last_seen": utcnow()},
        writer="perception.persons",
    )
    store.set(
        "face_prototypes",
        "anon:15b0c1#3",
        {"person_key": "anon:15b0c1", "prototype_index": 3, "embedding": other,
         "bucket": "2,0,2", "quality": 0.81, "last_seen": utcnow()},
        writer="perception.persons",
    )
    rows = store.query("face_prototypes")
    assert len(rows) == 1
    assert rows[0]["embedding"] == other
    assert rows[0]["bucket"] == "2,0,2"

    # A second *key* claiming the same slot is the case the UNIQUE index is for.
    with pytest.raises(sqlite3.IntegrityError):
        store.set(
            "face_prototypes",
            "anon:15b0c1#3-again",
            {"person_key": "anon:15b0c1", "prototype_index": 3, "embedding": vector},
            writer="perception.persons",
        )
    assert _indexes_on(store.path, "face_prototypes") == [
        ("face_prototypes_last_seen", 0, ["last_seen"]),
        ("face_prototypes_person", 1, ["person_key", "prototype_index"]),
    ]


def test_migration_0011_a_write_of_a_slot_writes_the_whole_slot(store: Store) -> None:
    """The trap the migration's header names, pinned here so task 32 Part A.2
    meets it in a test and not on the robot.

    `Store.set` is `INSERT ... ON CONFLICT(key) DO UPDATE` and SQLite checks
    NOT NULL on the *insert* attempt, before the conflict resolves. So a partial
    write to an existing slot raises rather than touching one column -- which is
    not how `set` behaves on any other keyed table. Accepted: a prototype
    without its vector is not a prototype, and the bank is saved whole slots at
    a time by the 60 s consolidate pass.
    """
    whole = {"person_key": "anon:1", "prototype_index": 0, "embedding": b"\x00" * 2048,
             "bucket": "0,0,0", "quality": 0.5, "first_seen": utcnow(), "last_seen": utcnow()}
    store.set("face_prototypes", "anon:1#0", whole, writer="perception.persons")
    with pytest.raises(sqlite3.IntegrityError) as excinfo:
        store.set("face_prototypes", "anon:1#0", {"last_seen": utcnow()},
                  writer="perception.persons")
    assert "person_key" in str(excinfo.value)
    # The row is untouched, and rewriting the whole slot is the way through.
    assert store.get("face_prototypes", "anon:1#0")["quality"] == 0.5
    store.set("face_prototypes", "anon:1#0", {**whole, "last_seen": "2026-09-12T06:00:00.000Z"},
              writer="perception.persons")
    assert store.get("face_prototypes", "anon:1#0")["last_seen"] == "2026-09-12T06:00:00.000Z"


def test_migration_0011_there_is_no_delete_so_the_14_day_drop_has_no_api_yet(
    store: Store,
) -> None:
    """Recorded, not worked around. `docs/rules/perception.md` section 5 drops a
    person unseen for 14 days; the store's API is `get`, `set`, `append`,
    `query` and the socket ACL refuses a fifth method rather than passing it
    through (`brain/store/acl.py`). `face_prototypes_last_seen` makes finding
    them cheap; who reaps them is task 32 Part A.2's decision to make.
    """
    from brain.store.server import METHODS

    assert METHODS == ("get", "set", "append", "query")
    assert not hasattr(store, "delete")
    #: BRIEF 831: the store's one delete, a compare-and-delete of keyed rows
    #: for an in-process caller (`mind.objects_expiry`); never a socket method.
    assert [name for name in dir(store) if not name.startswith("_")
            and (name.startswith("delete") or name.startswith("remove"))] == ["delete_if"]
    assert "delete_if" not in METHODS


@pytest.mark.parametrize(
    "value",
    [
        {"person_key": "p", "prototype_index": 12, "embedding": b"\x00" * 2048},
        {"person_key": "p", "prototype_index": -1, "embedding": b"\x00" * 2048},
        {"person_key": "p", "prototype_index": 0, "embedding": b"\x00" * (384 * 4)},
        {"person_key": "p", "prototype_index": 0, "embedding": b""},
        {"person_key": "p", "prototype_index": 0},           # no vector at all
        {"prototype_index": 0, "embedding": b"\x00" * 2048},  # nobody's prototype
    ],
)
def test_migration_0011_the_face_bank_checks_hold(store: Store, value: dict) -> None:
    """`K = 12` and 512 float32 are CHECKs, so a 384-d text vector, a
    thirteenth slot or a prototype belonging to nobody is an IntegrityError at
    the insert and not a bad row that survives in the bank."""
    with pytest.raises(sqlite3.IntegrityError):
        store.set("face_prototypes", "p#x", value, writer="perception.persons")


def test_migration_0011_enrolled_by_is_a_closed_set(store: Store) -> None:
    store.set("entities", "id:ryan", {"kind": "person", "label": "Ryan",
                                      "enrolled_by": "conversation"}, writer="brain.tools")
    store.set("entities", "id:x", {"kind": "person", "enrolled_by": None}, writer="perception")
    with pytest.raises(sqlite3.IntegrityError):
        store.set("entities", "id:y", {"kind": "person", "enrolled_by": "guessed"},
                  writer="brain.tools")


def test_the_migrator_has_no_down_migration_and_this_repo_never_had_one(tmp_path: Path) -> None:
    """Recorded because task 32's brief asks for "the migration up and down".

    There is no down. `brain/store/migrate.py` is one direction: `discover`
    reads `NNNN_name.sql`, `migrate` applies every file past `MAX(version)` and
    records it, and the only other thing it does is *refuse* -- a database
    newer than the build raises `SchemaVersionError` rather than being walked
    back. No migration file carries a down section, and nothing in the package
    names one. Rolling back is restoring the file, which is what
    `docs/contracts/store.md`'s retention rule assumes.
    """
    import brain.store.migrate as migrate_module

    names = {name for name in dir(migrate_module) if not name.startswith("_")}
    assert not {n for n in names if "down" in n.lower() or "rollback" in n.lower()}
    assert not {n for n in names if "revert" in n.lower() or "undo" in n.lower()}
    for _version, _name, path in migrate_module.discover():
        body = path.read_text(encoding="utf-8").lower()
        assert "-- down" not in body, path.name
        assert "downgrade" not in body, path.name


# ------------------------------------------------------------- typed guards


def test_an_unknown_table_raises(store: Store) -> None:
    with pytest.raises(UnknownTableError):
        store.query("sessions")
    with pytest.raises(UnknownTableError):
        store.append("jsonl", {}, writer="w")


def test_an_unknown_or_store_owned_column_raises(store: Store) -> None:
    with pytest.raises(ColumnError):
        store.append("turns", {"session_id": "s", "role": "user", "colour": "red"}, writer="w")
    with pytest.raises(ColumnError):
        store.append("turns", {"session_id": "s", "role": "user", "ts": "now"}, writer="w")
    with pytest.raises(ColumnError):
        store.set("state", "k", {"json": 1, "writer": "sneaky"}, writer="w")


def test_a_check_constraint_holds_the_contract_s_enumerations(store: Store) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        store.append("turns", {"session_id": "s", "role": "narrator", "text": "no"}, writer="w")
    with pytest.raises(sqlite3.IntegrityError):
        store.append("runs", {"run_id": "r", "session_id": "s", "state": "THINKING"}, writer="w")
    with pytest.raises(sqlite3.IntegrityError):
        store.append("ledger", {"source": "somewhere", "json": {}}, writer="w")


def test_embeddings_reject_a_vector_that_is_not_384_floats(store: Store) -> None:
    with pytest.raises(ColumnError) as excinfo:
        store.append(
            "embeddings",
            {"embedding": [0.1] * 10, "source_table": "turns", "source_id": 1},
            writer="brain.recall",
        )
    assert "384" in str(excinfo.value)
    with pytest.raises(ColumnError):
        store.append("embeddings", {"source_table": "turns", "source_id": 1}, writer="brain.recall")


def test_rule_6_embeddings_without_a_source_row_are_refused(store: Store) -> None:
    with pytest.raises(ColumnError) as excinfo:
        store.append(
            "embeddings", {"embedding": _rand_vector(random.Random(6))}, writer="brain.recall"
        )
    assert "source_table" in str(excinfo.value)


def test_order_and_where_reject_anything_that_is_not_a_column(store: Store) -> None:
    with pytest.raises(ColumnError):
        store.query("turns", order="text; DROP TABLE turns")
    with pytest.raises(ColumnError):
        store.query("turns", order="1")
    with pytest.raises(ColumnError):
        store.query("turns", where={"text": {"regexp": "x"}})
    assert store.query("turns", order="session_id asc, turn_seq desc") == []
