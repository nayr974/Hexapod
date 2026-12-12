"""The store: one SQLite file, one writer process, four typed methods.

`docs/contracts/store.md` is the specification. The four methods are its API
verbatim -- `get`, `set`, `append`, `query` -- and they are synchronous by
design, not by omission: contract rule 5 says "No caller holds a transaction
across an `await`. Writes are single statements; batches use `executemany`
inside one call." The connection runs in SQLite's autocommit mode, so every
call here is one statement that has committed by the time it returns and
`connection.in_transaction` is never true between calls. That is what makes it
safe to call these from the brain's event loop without a thread pool, and it is
why there is no `async def` on this class. Other *processes* reach the same four
methods over the unix socket in `brain.store.server`, which is asyncio.
"""

from __future__ import annotations

import contextlib
import contextvars
import copy
import datetime as _dt
import json
import logging
import os
import re
import sqlite3
import threading
import urllib.parse
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import sqlite_vec

from . import migrate as _migrate
from .boundary import default_session_id, service_day
from .errors import (
    ColumnError,
    KnobBoundsError,
    SchemaVersionError,
    TableKindError,
    UnknownTableError,
)
from .read_clock import READS as _READS
from .read_clock import rows_read as _rows_read

log = logging.getLogger(__name__)

#: A row is a plain dict of column name to value. No ORM, by decision.
Row = dict[str, Any]


class ReadCapture:
    """BRIEF 798b (2): one synchronous pass's store reads, taken on a worker
    thread and served to the same pass run again on the loop.

    `/health` (`Brain.health`) reads the store from some forty places --
    the session id, the schema version, the mind's agenda, briefing, reach
    out, nightly, motive gains -- each beside the live in-memory state it
    reports, and it ran on the loop: 7.8 s inside `briefing.last_run_state`,
    6.0 s in `reach_out.health`, 4.7 s in `current_session_id`. Planning's
    ruling: the store reads run on a thread like any other; the live state
    is copied on the loop and serialised off it. So the pass runs twice:
    `RECORD` on a worker thread, where every read is made and kept by its
    call; then `SERVE` on the loop, where the same reads are answered from
    what was kept and nothing touches the database -- that second pass is
    the copy of the live state. A read the first pass did not make (the
    state moved between the two) is answered empty (`missed`), never read.
    Writes are not captured. Active only inside `capturing()`, so a task a
    pass schedules does not inherit it."""

    RECORD = "record"
    SERVE = "serve"

    def __init__(self) -> None:
        self.mode = self.RECORD
        self.kept: dict[tuple[Any, ...], Any] = {}
        self.missed: list[tuple[Any, ...]] = []
        self.active = False

    def take(self, key: tuple[Any, ...], read: Callable[[], Any], empty: Any) -> Any:
        if self.mode == self.RECORD:
            got = read()
            self.kept[key] = _detached(got)
            return got
        if key in self.kept:
            return _detached(self.kept[key])
        self.missed.append(key)
        return copy.copy(empty)

    @contextlib.contextmanager
    def capturing(self, mode: str) -> Iterator[ReadCapture]:
        self.mode = mode
        self.active = True
        token = _CAPTURE.set(self)
        try:
            yield self
        finally:
            self.active = False
            _CAPTURE.reset(token)


def _detached(value: Any) -> Any:
    """A copy a caller may change: dicts and lists all the way down; a
    `sqlite3.Row` (immutable) is kept as it is."""
    if isinstance(value, dict):
        return {k: _detached(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_detached(v) for v in value]
    return value


_CAPTURE: contextvars.ContextVar[ReadCapture | None] = contextvars.ContextVar(
    "brain_store_read_capture", default=None)


def _capture() -> ReadCapture | None:
    cap = _CAPTURE.get()
    return cap if cap is not None and cap.active else None

#: Called after a write that may change a rendered markdown surface, with the
#: table and (for keyed tables) the key. See `Store.register_view_hook`.
ViewHook = Callable[[str, str | None], None]

#: `face_prototypes` is keyed and not append (migration 0011): the bank is
#: twelve slots per person and an upsert of slot 3 must land on slot 3, which
#: is `set`, not `append`. Its key is "<person entity key>#<index>".
#: BRIEF 799b, migration 0031: `memory_vectors` is keyed by the warm item's
#: row (`fact:<key>`, `moment:<id>`), one vector each, replaced on change.
KEYED_TABLES = frozenset(
    {"speaker_bindings", "jobs", "state", "knobs", "entities", "face_prototypes",
     "memory_vectors"}
)
#: BRIEF 566, migration 0026: `finding_vectors` is `embeddings`' twin for the
#: robot's own findings, kept apart so the turn's vector leg never sees one.
#: BRIEF 592, migration 0027: `scene_vectors`, the notices' twin of it.
APPEND_TABLES = frozenset(
    {"turns", "runs", "tool_calls", "ledger", "embeddings", "finding_vectors",
     "scene_vectors"}
)

#: bge-small. No embedding model is loaded in this slice; the width is fixed
#: here so a wrong-width vector is rejected at the API and not at the engine.
EMBEDDING_DIM = 384

_VECTOR_COLUMN = {"embeddings": "embedding", "finding_vectors": "embedding",
                  "scene_vectors": "embedding", "turn_vectors_standing": "embedding",
                  "standing_finding_vectors": "embedding"}
#: BRIEF 942 (b2), migration 0035: the standing turns' vectors, rowid the
#: turn's id; written by `stand_turn_vector`, deleted by `mark_superseded`.
TURN_VECTORS_STANDING = "turn_vectors_standing"
#: BRIEF 943 (c1), migration 0037: the standing findings' two indexes, rowid
#: the finding's ledger id; kept by `stand_findings`/`drop_findings` (through
#: `settle_findings`, which the four writers that kill a finding call).
FINDING_VECTORS_STANDING = "standing_finding_vectors"
FINDING_FTS_STANDING = "standing_finding_fts"
#: Selectable only when the query carries a MATCH; SQLite errors on them if not.
_MATCH_COLUMNS = {
    "embeddings": ("distance",),
    "turns_fts": ("rank",),
    # (`ledger_fts`, task 11's ledger leg, was dropped by migration 0030.)
    # BRIEF 496, migration 0024: the ledger leg's index of recallable rows.
    "ledger_recall_fts": ("rank",),
    # BRIEF 566, migration 0026: the findings leg's two indexes.
    "finding_fts": ("rank",),
    "finding_vectors": ("distance",),
    # BRIEF 592, migration 0027: the notices' index.
    "scene_vectors": ("distance",),
    # BRIEF 942 (b2), migration 0035: the standing turns' vectors.
    "turn_vectors_standing": ("distance",),
    # BRIEF 943 (c1), migration 0037: the standing findings' two indexes.
    "standing_finding_fts": ("rank",),
    "standing_finding_vectors": ("distance",),
}
#: vec0's k-nearest constraint reads like a column but is not one.
_PSEUDO_COLUMNS = {"embeddings": ("k",), "finding_vectors": ("k",),
                   "scene_vectors": ("k",), "turn_vectors_standing": ("k",),
                   "standing_finding_vectors": ("k",)}

#: TASK 112 B.6. `where` keys that are not columns but SQL EXPRESSIONS over one,
#: with the expression written here and nowhere else.
#:
#: WHY IT EXISTS. `ledger` has no `event` column and deliberately is not getting
#: one: the event lives inside `json`, and a column would mean rebuilding 661,439
#: rows, editing every writer, and a CHECK listing every event name anyone will
#: ever write. But a reader that cannot put the event in `where` must take a
#: capped scan of a whole SOURCE and filter in Python -- and gx10-1 measured what
#: that costs: the `gateway` source is 416,077 `body.pose` rows against 10,237
#: `turn_marks`, so 94 percent of a scan is rows the reader discards and the same
#: cap returns 2 rows or 65 depending on what the robot was doing.
#:
#: THE EXPRESSION IS A LITERAL AND MUST BE. Migration 0016 indexes
#: `json_extract(json, '$.event')`, SQLite matches an indexed expression against
#: the query's, and a BOUND path (`json_extract(json, ?)`) is not the same
#: expression -- it would lose the index silently. So the path is part of this
#: constant, never a caller's argument, which is also why this is not an
#: injection surface: the VALUE is still bound, and the key is looked up in this
#: dict rather than interpolated.
_EXPR_COLUMNS: dict[tuple[str, str], str] = {
    ("ledger", "event"): "json_extract(json, '$.event')",
    #: BRIEF 648, migration 0028: a curiosity row's status AS ITS READERS READ
    #: IT (`mind.curiosity.is_open`: `str(row.get("status") or "open")`), so an
    #: absent or empty status is `open`. Only meaningful beside a `curiosity.`
    #: key filter, which every reader of it carries; indexed with `key` second
    #: (`state_curiosity_status`), so `IN ('open', 'pursuing')` reads the live
    #: rows and not the ledger's whole history.
    ("state", "curiosity_status"):
        "coalesce(nullif(json_extract(json, '$.status'), ''), 'open')",
    #: BRIEF 940 (decision 393): THE SAME EXPRESSION under the name a
    #: `fact.*` reader means: a fact that stands carries no `status` (only a
    #: withdrawal writes one, `tools.memory._withdraw`), so `row_status:
    #: "open"` beside the `fact.` key range SEARCHes `state_curiosity_status`
    #: for the standing facts and never reads a retracted or superseded one.
    ("state", "row_status"):
        "coalesce(nullif(json_extract(json, '$.status'), ''), 'open')",
    #: BRIEF 648, migration 0028: the JSON TYPE of a field a reader keeps the
    #: rows that carry -- `mind.topics.MERGED_INTO_FIELD` (the merged count)
    #: and `resolved_at` (the growth need's resolutions) -- NULL on a row
    #: without it, each indexed (`state_merged_into`, `state_resolved_at`), so
    #: the read is of the rows that carry it. An EQUALITY (`IN` of types) on
    #: purpose: a bound `> ?` range on the value plans as the whole scan.
    ("state", "merged_into_type"): "json_type(json, '$.merged_into')",
    ("state", "resolved_at_type"): "json_type(json, '$.resolved_at')",
    #: BRIEF 941 (a), migration 0034 (decision 393): an entity row's
    #: retirement as one value, '' while it stands (no `merged_into`, no
    #: `retired_reason`). `retired_mark: ""` beside `kind` SEARCHes
    #: `entities_person_standing (kind, mark, last_seen)`, so the roster's
    #: person read takes its LIMIT of standing people and walks no dead row.
    ("entities", "retired_mark"):
        "(coalesce(merged_into, '') || coalesce(retired_reason, ''))",
}

#: Columns the contract annotates "(json)". The store owns their encoding in
#: both directions: pass the Python value to `set`/`append` and get the Python
#: value back from `get`/`query`. Never pass an already-serialised JSON string --
#: it would be encoded twice.
_JSON_COLUMNS = frozenset(
    {
        ("tool_calls", "arguments"),
        ("tool_calls", "result"),
        ("jobs", "after_guards"),
        ("knobs", "choices"),
        ("state", "json"),
        ("ledger", "json"),
    }
)

_OPS = {
    "=": "=",
    "!=": "!=",
    "<": "<",
    "<=": "<=",
    ">": ">",
    ">=": ">=",
    "like": "LIKE",
    "match": "MATCH",
}

#: BRIEF 491: idle read connections kept for the next reader. A burst wider
#: than this opens more and closes the extras as they come back.
READ_POOL_IDLE = 8

_ORDER_TERM = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\s+(asc|desc))?$", re.IGNORECASE)


def utcnow() -> str:
    """The contract's timestamp: UTC ISO 8601 with milliseconds."""
    return _dt.datetime.now(_dt.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


@dataclass(frozen=True)
class _Table:
    name: str
    kind: str  # "keyed" | "append" | "read-only"
    columns: tuple[str, ...]
    virtual: bool
    select: str


class Store:
    """One SQLite file, opened for writing by exactly one process.

    Use `Store.open`; the constructor takes an already-configured connection and
    exists so tests and the socket server can hand one in.

    BRIEF 491: TWO KINDS OF CONNECTION. `_conn` is the WRITER, and `_lock`
    guards it alone. `get` and `query` (and `reading()`, for raw SQL) take a
    READ connection from a small pool: opened `mode=ro` with `query_only` on,
    against the same file, so in WAL a reader never waits on the writer nor
    the writer on a reader, and a worker thread's scan no longer holds the
    lock a loop-side `set` needs. One read connection serves one thread at a
    time (checked out, used, given back); the pool grows to the widest
    concurrent burst and keeps `READ_POOL_IDLE` of them idle.

    A read sees every write committed before it starts: the writer is in
    autocommit, so `set`/`append` have committed when they return, and a read
    connection holds no transaction between reads (autocommit too, and every
    statement here is run to its end or its cursor closed before the
    connection goes back), so each read is a fresh WAL snapshot.

    The pool exists only when `Store.open` opened a FILE in WAL (`read_uri`).
    An in-memory database is one database per connection, and a store handed
    a connection or opened read-only has no second connection to give; those
    read on the writer under the lock, as before.
    """

    def __init__(
        self, conn: sqlite3.Connection, path: Path, *, read_uri: str | None = None
    ) -> None:
        self._conn = conn
        self._path = path
        self._lock = threading.RLock()
        #: BRIEF 878: a store opened is one the off-loop writer serves again
        #: (a stopped brain's `stop.store_writer` refused writes to its own).
        from .read_ahead import store_writer_opened

        store_writer_opened()
        self._tables: dict[str, _Table] = {}
        self._hooks: list[tuple[str, ViewHook, frozenset[str] | None]] = []
        #: BRIEF 496: told the `source` of every append (`register_append_hook`).
        self._append_hooks: list[tuple[str, Callable[[str, Any], None]]] = []
        #: BRIEF 557: each thread's last append, as written (`last_append`),
        #: and its sets (`last_set`).
        self._appended = threading.local()
        self._closed = False
        #: BRIEF 491: the read pool. `_read_lock` guards the two collections
        #: only, never a statement.
        self._read_uri = read_uri
        self._read_lock = threading.Lock()
        self._read_idle: list[sqlite3.Connection] = []
        self._read_open: set[sqlite3.Connection] = set()

    # ------------------------------------------------------------- lifecycle

    @classmethod
    def open(cls, path: str | os.PathLike[str]) -> Store:
        """Open (creating if needed) the store at ``path`` and migrate it.

        WAL, foreign keys on, sqlite-vec loaded, migrations applied, the views
        in `brain/store/views/` (re)created. Raises `SchemaVersionError` and
        leaves nothing open if the file is newer than this build.
        """
        file = Path(path).expanduser()
        if file.parent and str(file.parent) not in ("", "."):
            file.parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None is autocommit: contract rule 5, one statement per
        # call, no transaction ever open across a caller's await.
        conn = sqlite3.connect(str(file), isolation_level=None, check_same_thread=False)
        try:
            conn.row_factory = sqlite3.Row
            mode = conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.execute("PRAGMA busy_timeout = 5000")
            conn.enable_load_extension(True)
            sqlite_vec.load(conn)
            conn.enable_load_extension(False)
            _migrate.migrate(conn, now=utcnow())
        except BaseException:
            conn.close()
            raise
        # BRIEF 491: reads get connections of their own only where SQLite
        # can share the file between them without blocking: a file in WAL.
        # `:memory:` (and an empty name, a temp db) is private to `conn`.
        read_uri = None
        if str(mode).lower() == "wal" and str(path) not in ("", ":memory:"):
            read_uri = "file:" + urllib.parse.quote(str(file.resolve())) + "?mode=ro"
        store = cls(conn, file, read_uri=read_uri)
        store._load_views()
        store._reflect()
        return store

    @classmethod
    def open_read_only(cls, path: str | os.PathLike[str]) -> Store:
        """Open an EXISTING store for reading. No creation, no migration, no write lock.

        BRIEF 282's 15:15Z AMENDMENT. `open` above is a WRITER's route three
        times over: it creates the file and its parent if absent, it sets
        `journal_mode = WAL`, and it runs the migrations. A caller that only
        wants to ask a question therefore contends for the write lock the live
        brain holds -- which is what `tools/camera_wayback.sh`'s gate 2 was
        doing under `DRY_RUN=1`, against
        `~/.local/share/hexapod/hexapod.db`, on the box whose brain owns it.

        This route connects through a `mode=ro` URI, which SQLite refuses to
        create and refuses to write, and reflects the schema from
        `sqlite_master` instead of migrating it. So:

          * THE SCHEMA IS WHATEVER IS ON DISK. No migration runs and
            `_load_views` is NOT called (it issues `CREATE VIEW`, a write), so
            a view that the file does not already carry is absent here rather
            than created. `schema_version` reads; it is not enforced.
          * WRITES RAISE. `append`/`set` reach the connection and SQLite
            answers "attempt to write a readonly database". This is a reader's
            handle and the error is the right one.
          * `FileNotFoundError` IF THE FILE IS ABSENT, raised here rather than
            left to SQLite's "unable to open database file", because "there is
            no store at this path" and "this store would not open" are
            different answers.

        MEASURED, so no caller mistakes the evidence (this box, 2026-10-25):
        on a WAL store SQLite still creates `-shm` and `-wal` beside the file
        for a read-only reader when the directory is writable, and leaves them
        there. Their presence is NOT evidence of a write; the database file's
        own size, mtime and row counts are, and they do not move (while
        `Store.open` moves the mtime, which is the control).
        """
        file = Path(path).expanduser()
        if not file.exists():
            raise FileNotFoundError(f"no store to read at {file}")
        conn = sqlite3.connect(f"file:{file}?mode=ro", uri=True,
                               isolation_level=None, check_same_thread=False)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 5000")
            # The vec module has to be loadable before `_reflect` asks a
            # virtual table for its columns: `PRAGMA table_info` on a `vec0`
            # table with the extension absent is an error, not an empty list.
            conn.enable_load_extension(True)
            sqlite_vec.load(conn)
            conn.enable_load_extension(False)
        except BaseException:
            conn.close()
            raise
        store = cls(conn, file)
        store._reflect()
        return store

    def close(self) -> None:
        """Close every read connection, then the writer. Idempotent.

        THE WRITER CLOSES LAST so that it is the file's last connection: that
        close is what checkpoints the WAL into the database file and removes
        it, and a read-only connection closing last cannot (so a store closed
        readers-second would leave its last writes in `-wal`, and the file's
        own bytes would not hold them). A read connection checked out at the
        moment of the close is closed as it comes back (`reading()`), so none
        outlives the store."""
        with self._lock:
            with self._read_lock:
                first = not self._closed
                self._closed = True
                idle, self._read_idle = self._read_idle, []
                for conn in idle:
                    self._read_open.discard(conn)
            for conn in idle:
                conn.close()
            if first:
                self._conn.close()

    # ------------------------------------------------------- the read pool

    @property
    def read_connections(self) -> int:
        """BRIEF 491: read connections open now (idle or in use)."""
        with self._read_lock:
            return len(self._read_open)

    def _open_reader(self) -> sqlite3.Connection:
        assert self._read_uri is not None
        conn = sqlite3.connect(self._read_uri, uri=True, isolation_level=None,
                               check_same_thread=False)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 5000")
            # `mode=ro` already refuses a write; this refuses it again on a
            # connection whose open mode a future edit might change.
            conn.execute("PRAGMA query_only = ON")
            conn.enable_load_extension(True)
            sqlite_vec.load(conn)
            conn.enable_load_extension(False)
        except BaseException:
            conn.close()
            raise
        return conn

    @contextlib.contextmanager
    def reading(self) -> Iterator[sqlite3.Connection]:
        """A read-only connection for this thread until the block ends.

        For a read the typed API has no method for (raw SQL). Run every
        statement to its end (`fetchall`) or close its cursor inside the
        block: a statement left open holds its snapshot, and the next read on
        that connection would not see a write made since. A store with no read
        pool (in-memory, handed a connection, opened read-only) yields its
        one connection under the lock, which is what every read did before.
        BRIEF 793 (3): on the loop thread its wall is recorded (`read_clock`)."""
        with _READS.timing("reading"), self._reading() as conn:
            yield conn

    @contextlib.contextmanager
    def _reading(self) -> Iterator[sqlite3.Connection]:
        """`reading`'s connection, untimed. (`get`, `query` and `read_sql`
        time themselves, decode included, and their `reading` inside is not
        timed again: `ReadClock` records the outermost read only.)"""
        if self._read_uri is None:
            with self._lock:
                if self._closed:
                    raise sqlite3.ProgrammingError("Cannot operate on a closed database.")
                yield self._conn
            return
        with self._read_lock:
            if self._closed:
                raise sqlite3.ProgrammingError("Cannot operate on a closed database.")
            conn = self._read_idle.pop() if self._read_idle else None
        if conn is None:
            conn = self._open_reader()
            with self._read_lock:
                self._read_open.add(conn)
        try:
            yield conn
        finally:
            with self._read_lock:
                keep = not self._closed and len(self._read_idle) < READ_POOL_IDLE
                if keep:
                    self._read_idle.append(conn)
                else:
                    self._read_open.discard(conn)
            if not keep:
                conn.close()

    #: BRIEF 793 (2): the tables the first turn after a boot read cold (the
    #: reaction's decision, the scene, the console tap, the tail).
    WARM_TABLES: tuple[str, ...] = ("state", "ledger", "entities", "turns", "jobs",
                                    "knobs", "tool_calls")

    def warm_readers(self, n: int = READ_POOL_IDLE) -> int:
        """BRIEF 793 (2): open the read pool's `n` idle connections and read
        on each the tables the first turn reads, so no read after the boot
        opens a connection (`sqlite_vec` loaded, `PRAGMA`s run) or parses
        the schema on first use. For a worker thread at boot: live 12-04
        17:41:48Z the first turn after the boot made eight reads on the loop
        on fresh connections. Returns the connections warmed; 0 with no pool.
        Never raises: a table that cannot be read is skipped."""
        if self._read_uri is None or n <= 0:
            return 0
        with contextlib.ExitStack() as stack:
            conns = [stack.enter_context(self._reading()) for _ in range(int(n))]
            for conn in conns:
                for table in self.WARM_TABLES:
                    try:
                        conn.execute(f"SELECT * FROM {_q(table)} "
                                     f"ORDER BY rowid DESC LIMIT 1").fetchall()
                    except sqlite3.Error:
                        continue
        return len(conns)

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def schema_version(self) -> int | None:
        """The `state.schema_version` row the contract requires."""
        cap = _capture()
        if cap is not None:
            return cap.take(("schema_version", str(self._path)), self._schema_version, None)
        return self._schema_version()

    def _schema_version(self) -> int | None:
        with self._lock:
            return _migrate.schema_version(self._conn)

    @property
    def tables(self) -> tuple[str, ...]:
        """Every table and view `query` will accept, in name order."""
        return tuple(sorted(self._tables))

    def columns(self, table: str) -> tuple[str, ...]:
        """The columns of ``table``, as the database reports them."""
        return self._table(table).columns

    def kind(self, table: str) -> str:
        """``"keyed"``, ``"append"`` or ``"read-only"``."""
        return self._table(table).kind

    def pragma(self, name: str) -> Any:
        """Read one PRAGMA. The only way out of the typed API, and read-only."""
        if not name.isidentifier():
            raise ColumnError(f"not a pragma name: {name!r}")
        cap = _capture()
        if cap is not None:
            return cap.take(("pragma", str(self._path), name),
                            lambda: self._pragma(name), None)
        return self._pragma(name)

    def data_version(self) -> int:
        """BRIEF 805 (b): `PRAGMA data_version` on the WRITING connection,
        under `_lock` (the lock that owns it; every write takes it). It moves
        when a commit by ANY OTHER connection to the file lands -- another
        process's, a nightly faculty's -- and never on this connection's own
        commits, so a brain write does not move it. (On a read connection
        every brain write would be another connection's.) For a worker
        thread: it waits on the writer's lock, so never on the loop."""
        with self._lock:
            row = self._conn.execute("PRAGMA data_version").fetchone()
        return int(row[0])

    def _pragma(self, name: str) -> Any:
        with self._lock:
            row = self._conn.execute(f"PRAGMA {name}").fetchone()
        return None if row is None else row[0]

    def read_sql(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        """BRIEF 491: every row of one raw read-only SELECT, on a read connection.

        For the readers that wrote SQL against `_conn` because the typed API
        has no shape for theirs (an expression filter, a correlated subquery,
        a count). The statement is run to its end, so nothing is held open."""
        cap = _capture()
        if cap is not None:
            return cap.take(("read_sql", str(self._path), sql, repr(tuple(params))),
                            lambda: self._read_sql(sql, params), [])
        return self._read_sql(sql, params)

    def _read_sql(self, sql: str, params: Sequence[Any]) -> list[sqlite3.Row]:
        with _READS.timing("read_sql"), self.reading() as conn:
            rows = conn.execute(sql, params).fetchall()
        _rows_read(len(rows))  # BRIEF 807: a stage's rows read
        return rows

    # ------------------------------------------------------------ the four

    def get(self, table: str, key: str) -> Row | None:
        """One row of a keyed table, or None. BRIEF 793 (3): timed on the
        loop thread (`read_clock`), its decode included."""
        cap = _capture()
        if cap is not None:
            return cap.take(("get", str(self._path), table, key),
                            lambda: self._timed_get(table, key), None)
        return self._timed_get(table, key)

    def _timed_get(self, table: str, key: str) -> Row | None:
        with _READS.timing("get", table):
            return self._get(table, key)

    def _get(self, table: str, key: str) -> Row | None:
        info = self._require(table, "keyed", "get")
        with self.reading() as conn:
            cur = conn.execute(
                f"SELECT {info.select} FROM {_q(table)} WHERE {_q('key')} = ?", (key,)
            )
            try:
                row = cur.fetchone()
            finally:
                cur.close()  # the statement ends here, and its snapshot with it
        if row is None:
            return None
        _rows_read(1)  # BRIEF 807: a stage's rows read
        return self._decode(info, row)

    def set(self, table: str, key: str, value: dict, *, writer: str) -> None:
        """Insert or update ``key`` in a keyed table.

        Only the columns named in ``value`` are written; the rest of the row is
        left alone. That is what makes contract rule 3 work -- a console writing
        ``{"value": 12}`` to a knob is checked against the `min`/`max` already
        stored on the row rather than erasing them.

        `ts` is the row's creation time and never changes; `updated_at` and
        `writer` are set on every write.
        """
        info = self._require(table, "keyed", "set")
        sql, params = self._upsert(info, key, value, writer)
        with self._lock:
            cur = self._conn.execute(sql, params)
            try:
                written = cur.fetchone()
            finally:
                cur.close()
        self._note_set(info, key, written)
        self._fire_view_hooks(table, key)

    def set_if(self, table: str, key: str, value: dict, *, expect: dict | None,
               writer: str) -> bool:
        """BRIEF 551: `set`, ONLY IF the row is still what the caller read.

        The compare-and-set that lets two PROCESSES (the brain and a spawned
        nightly leg, each with its own connection to this file) both
        read-modify-write one keyed row without either losing the other's
        update. `expect` maps column names to the DECODED values the caller
        read (`{"json": payload}` for a `state` row: what `get` returned), or
        is None for "the row must not exist yet". Returns True when the write
        landed, False when the row had moved (nothing written: the caller
        re-reads and re-applies its change).

        THE ONE EXCEPTION TO CONTRACT RULE 5's single statement: the read and
        the write are one `BEGIN IMMEDIATE` transaction, so no other
        connection, in this process or another, writes between them. It is
        opened and closed inside this one synchronous call (never across an
        await, a model call or any caller code) and holds the write lock for
        one indexed SELECT and one upsert. The compare is on decoded values,
        not the stored text, so a row written by another encoder still
        compares equal to what was read from it."""
        info = self._require(table, "keyed", "set_if")
        for column in expect or {}:
            if column not in info.columns:
                raise ColumnError(f"{table} has no column {column!r} to compare")
        sql, params = self._upsert(info, key, value, writer)
        written = None
        with self._lock:
            conn = self._conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    f"SELECT {info.select} FROM {_q(table)} WHERE {_q('key')} = ?", (key,)
                )
                try:
                    row = cur.fetchone()
                finally:
                    cur.close()
                now = None if row is None else self._decode(info, row)
                if expect is None:
                    same = now is None
                else:
                    same = now is not None and all(now.get(c) == v for c, v in expect.items())
                if same:
                    cur = conn.execute(sql, params)
                    try:
                        written = cur.fetchone()
                    finally:
                        cur.close()
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        if same:
            self._note_set(info, key, written)
            self._fire_view_hooks(table, key)
        return same

    def set_if_many(self, table: str,
                    writes: Mapping[str, tuple[dict, Mapping[str, Any] | None]], *,
                    writer: str) -> list[str]:
        """BRIEF 938: `set_if` for a CHUNK of keyed rows: each `key` maps to
        `(value, expect)`, and each row is written ONLY IF it is still what
        the caller read (`expect`, as `set_if`'s). A row that moved is left as
        it is. Returns the keys written. All of them in ONE `BEGIN IMMEDIATE`
        transaction (`delete_if`'s rule), so a caller chunks: the decay pass
        over 1,400 open questions was 1,400 `get`s and 1,400 transactions, one
        GIL hand-back each. Not a socket method (`acl` refuses it)."""
        info = self._require(table, "keyed", "set_if_many")
        for _value, expect in writes.values():
            for column in expect or {}:
                if column not in info.columns:
                    raise ColumnError(f"{table} has no column {column!r} to compare")
        landed: list[tuple[str, Any]] = []
        with self._lock:
            conn = self._conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                for key, (value, expect) in writes.items():
                    cur = conn.execute(
                        f"SELECT {info.select} FROM {_q(table)} WHERE {_q('key')} = ?",
                        (key,))
                    try:
                        row = cur.fetchone()
                    finally:
                        cur.close()
                    now = None if row is None else self._decode(info, row)
                    if expect is None:
                        same = now is None
                    else:
                        same = now is not None and all(
                            now.get(c) == v for c, v in expect.items())
                    if not same:
                        continue
                    sql, params = self._upsert(info, key, value, writer)
                    cur = conn.execute(sql, params)
                    try:
                        landed.append((str(key), cur.fetchone()))
                    finally:
                        cur.close()
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        for key, written in landed:
            self._note_set(info, key, written)
            self._fire_view_hooks(table, key)
        return [key for key, _ in landed]

    def delete_if(self, table: str, expect_by_key: Mapping[str, Mapping[str, Any]]
                  ) -> list[str]:
        """BRIEF 831: delete each keyed row ONLY IF it is still what the caller
        read. The store's first delete, and its only one: Ryan's "unless
        objects can be consistently identified they should truly expire and be
        deleted" (`mind.objects_expiry`, and the one-time
        `tools/repair_831_object_expiry.py`).

        `expect_by_key` maps each key to the DECODED columns the caller read,
        as `set_if`'s `expect`; a row that moved (or is gone) since is left as
        it is. Returns the keys deleted. All of them in ONE `BEGIN IMMEDIATE`
        transaction, so a caller chunks (`objects_expiry.CHUNK`): a chunk
        holds the write lock for its own indexed SELECTs and DELETEs and
        nothing else. Not a socket method: `acl` refuses any method it does
        not know, so only an in-process caller (the nightly's child, a tool
        with the file open) can delete."""
        info = self._require(table, "keyed", "delete_if")
        for expect in expect_by_key.values():
            for column in expect:
                if column not in info.columns:
                    raise ColumnError(f"{table} has no column {column!r} to compare")
        gone: list[str] = []
        with self._lock:
            conn = self._conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                for key, expect in expect_by_key.items():
                    cur = conn.execute(
                        f"SELECT {info.select} FROM {_q(table)} WHERE {_q('key')} = ?",
                        (key,))
                    try:
                        row = cur.fetchone()
                    finally:
                        cur.close()
                    if row is None:
                        continue
                    now = self._decode(info, row)
                    if all(now.get(c) == v for c, v in expect.items()):
                        conn.execute(f"DELETE FROM {_q(table)} WHERE {_q('key')} = ?",
                                     (key,))
                        gone.append(str(key))
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        for key in gone:
            self._note_set(info, key, None)
            self._fire_view_hooks(table, key)
        return gone

    def _note_set(self, info: _Table, key: str, written: Any) -> None:
        """BRIEF 557: the row this thread's write to `(table, key)` left, as
        the statement itself returned it (`RETURNING`), for `last_set`.

        BRIEF 885 (3): KEPT UNTIL THIS THREAD'S NEXT WRITE, NOT FOR THE LIFE OF
        THE THREAD. Its readers are the view hooks this same write fires and
        the caller that made it (`ReadAhead._wrote`, `console.events._written`),
        each reading it before the thread writes again; nothing reads an older
        one. Kept per key for the thread's life, every worker thread (the
        default executor's, the door's, each own thread, the store writer, the
        loop) held its own decoded copy of every row it had ever set: the
        live census of 12-08 named `['sets'][('jobs', 'mind_timers')]`
        among the +89,011 lists and +66,853 dicts of two hours. So a write
        made outside any view hook starts the thread's record afresh; a
        write a hook makes (`_firing`) adds to it, so the outer write's row is
        still there for its caller when the hooks return."""
        row = None if written is None else self._decode(info, written)
        sets = getattr(self._appended, "sets", None)
        if sets is None or not getattr(self._appended, "firing", 0):
            sets = self._appended.sets = {}
        sets[(info.name, key)] = row

    def last_set(self, table: str, key: str) -> Row | None:
        """BRIEF 557: the row this THREAD's last `set` (or landed `set_if`) of
        `(table, key)` left, exactly as `get` would return it then (the upsert
        returns it: no read), or None. The read-ahead answers the tick's own
        read of that key with it, so a tick reads its own write without a
        read on the loop."""
        sets = getattr(self._appended, "sets", None)
        written = None if sets is None else sets.get((table, key))
        return None if written is None else dict(written)

    def _upsert(self, info: _Table, key: str, value: dict, writer: str
                ) -> tuple[str, list[Any]]:
        """`set`'s statement and parameters (shared with `set_if`). BRIEF 557:
        it returns the row it leaves (`RETURNING`, the same columns `get`
        selects), which `_note_set` keeps for `last_set`."""
        table = info.name
        payload = self._payload(info, value, ("id", "key", "ts", "updated_at", "writer"))
        if table == "knobs":
            payload = self._check_knob_bounds(key, payload)
        now = utcnow()
        names = ["key", "ts", "updated_at", "writer", *payload]
        params: list[Any] = [key, now, now, writer, *payload.values()]
        updates = ", ".join(
            f"{_q(c)} = excluded.{_q(c)}" for c in ("updated_at", "writer", *payload)
        )
        sql = (
            f"INSERT INTO {_q(table)} ({', '.join(_q(n) for n in names)}) "
            f"VALUES ({', '.join('?' * len(names))}) "
            f"ON CONFLICT({_q('key')}) DO UPDATE SET {updates} "
            f"RETURNING {info.select}"
        )
        return sql, params

    def append(self, table: str, value: dict, *, writer: str) -> int:
        """Add one row to an append-only table; return its id."""
        info = self._require(table, "append", "append")
        payload = self._payload(info, value, ("id", "ts", "writer"))
        if table in _VECTOR_COLUMN:
            payload = self._prepare_vector(table, payload)
        names = ["ts", "writer", *payload]
        stamp = utcnow()
        params: list[Any] = [stamp, writer, *payload.values()]
        sql = (
            f"INSERT INTO {_q(table)} ({', '.join(_q(n) for n in names)}) "
            f"VALUES ({', '.join('?' * len(names))})"
        )
        with self._lock:
            cur = self._conn.execute(sql, params)
            rowid = cur.lastrowid
            if rowid is None:  # virtual tables do not always set it
                rowid = self._conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        self._appended.last = (table, int(rowid), stamp, writer, payload)
        for name, hook in self._append_hooks:
            try:
                hook(table, payload.get("source"))
            except Exception:
                log.exception("append hook %r failed after a write to %s", name, table)
        self._fire_view_hooks(table, None)
        return int(rowid)

    def last_append(self, table: str) -> Row | None:
        """BRIEF 557: the row this THREAD's last `append` wrote to `table`, as
        `query` returns it, or None (another table last, no append yet, or a
        row the store fills a column of itself: a vector table, or a column
        the value left to its default). Reads nothing: the read-ahead patches
        the tick's own rows into an answer with it, on the loop."""
        last = getattr(self._appended, "last", None)
        if last is None or last[0] != table or table in _VECTOR_COLUMN:
            return None
        _table, rowid, stamp, writer, payload = last
        info = self._table(table)
        row: dict[str, Any] = {**payload, "id": rowid, "ts": stamp, "writer": writer}
        if set(row) != set(info.columns):
            return None
        return self._decode(info, {c: row[c] for c in info.columns})

    #: Migration 0009's four outcomes. The store rejects anything else rather
    #: than letting a typo reach a CHECK constraint as an opaque IntegrityError.
    SPEECH_OUTCOMES = frozenset({"spoken", "cut", "cancelled", "silent"})

    def set_speech_outcome(
        self,
        turn_id: int,
        *,
        outcome: str,
        spoken_ms: int | None = None,
        chunks: int | None = None,
        writer: str,
    ) -> bool:
        """Record what happened to one assistant turn's audio. Migration 0009.

        The one exception to `turns` being append-only, and it is deliberate.
        What became of a reply's audio is not known when the turn is written:
        the row lands as the reply is persisted, and `audio.end` or
        `audio.cancelled` arrives seconds later. The alternatives were a second
        table keyed by `turns.id` -- a join the contract forbids `query` from
        doing -- or a `ledger` row the corpus would have to correlate per turn.
        A column set once, by one writer, on a row that already exists is the
        smaller thing.

        `writer` is NOT overwritten: the turn's writer is whoever produced the
        turn, and this call is an annotation by the gateway, not a rewrite of
        authorship. It is passed for the log line and for symmetry with the
        other writes.

        Returns True if a row was updated, False if `turn_id` matched nothing --
        a reply whose turn was never persisted is a real case (a gate dropped
        it) and is not an error here.
        """
        if outcome not in self.SPEECH_OUTCOMES:
            raise ValueError(
                f"unknown speech outcome {outcome!r}; "
                f"expected one of {sorted(self.SPEECH_OUTCOMES)}"
            )
        for name, value in (("spoken_ms", spoken_ms), ("chunks", chunks)):
            if value is not None and (not isinstance(value, int) or value < 0):
                raise ValueError(f"{name} must be a non-negative integer or None, got {value!r}")
        with self._lock:
            cur = self._conn.execute(
                "UPDATE turns SET speech_outcome = ?, spoken_ms = ?, chunks = ? WHERE id = ?",
                (outcome, spoken_ms, chunks, int(turn_id)),
            )
            changed = cur.rowcount
        if changed:
            log.debug(
                "store: turn %s speech_outcome=%s spoken_ms=%s chunks=%s (by %s)",
                turn_id, outcome, spoken_ms, chunks, writer,
            )
            self._fire_view_hooks("turns", None)
        return bool(changed)

    def set_turn_marks_became(
        self,
        row_id: int,
        *,
        run_id: str | None,
        became: str,
        why: str | None = None,
        writer: str,
    ) -> bool:
        """BRIEF 884: what one capture became, on its `turn_marks` row.

        The one exception to `ledger` being append-only, on
        `set_speech_outcome`'s ground: the deployed microphone writes the row
        as its final goes out, and the turn it becomes is admitted later, when
        the Pi's `chat.send` reaches the engine (results 880: `run_id` null on
        971 of 992 rows). Three keys of the row's `json` are set -- `run_id`,
        `became`, `became_why` -- on a `turn_marks` row and nothing else; a
        merge sets them again, to the joined run. `writer` is not written.
        Returns True if a row was updated.
        """
        with self._lock:
            cur = self._conn.execute(
                "UPDATE ledger SET json = json_set(json, '$.run_id', ?, "
                "'$.became', ?, '$.became_why', ?) WHERE id = ? "
                "AND json_extract(json, '$.event') = 'turn_marks'",
                (run_id, str(became), why, int(row_id)),
            )
            changed = cur.rowcount
        if changed:
            log.debug("store: turn_marks %s became %s run %s (by %s)",
                      row_id, became, run_id, writer)
            self._fire_view_hooks("ledger", None)
        return bool(changed)

    def mark_superseded(
        self,
        run_ids: Sequence[str],
        *,
        by: int,
        session_id: str,
        writer: str,
    ) -> list[int]:
        """BRIEF 687, migration 0029: mark the user rows of `run_ids` as
        replaced by the row `by`. Returns the ids marked.

        The second exception to `turns` being append-only, on
        `set_speech_outcome`'s ground: what became of a line is not known when
        it is written. His row is written at its run's start; a second final
        inside the merge window folds it into the next run, whose row carries
        the joined words, and only then is the first one a line he talked
        past. A column set once, on a row that already exists, is the smaller
        thing; the row is never deleted and its text never touched.

        Only a `role='user'` row of the same session, older than `by` and not
        yet marked, is marked: the first mark stands (a chain A -> B -> C marks
        A by B and B by C), and a row cannot be replaced by itself or by an
        older one. `writer` is not written, as in `set_speech_outcome`.
        """
        runs = [str(r) for r in run_ids if r]
        if not runs:
            return []
        marks = ", ".join("?" for _ in runs)
        with self._lock:
            found = [int(r[0]) for r in self._conn.execute(
                f"SELECT id FROM turns WHERE run_id IN ({marks}) AND role = 'user' "
                "AND session_id = ? AND superseded_by IS NULL AND id < ? ORDER BY id",
                (*runs, str(session_id), int(by)),
            ).fetchall()]
            if found:
                self._conn.execute(
                    f"UPDATE turns SET superseded_by = ? WHERE id IN "
                    f"({', '.join('?' for _ in found)})",
                    (int(by), *found),
                )
                #: BRIEF 942 (b2): the turn's standing vector goes with the
                #: mark, by rowid (the turn's id); `embeddings` keeps its row.
                self._conn.execute(
                    f"DELETE FROM {TURN_VECTORS_STANDING} WHERE id IN "
                    f"({', '.join('?' for _ in found)})", tuple(found))
        for turn_id in found:
            log.debug("store: turn %s superseded_by=%s (by %s)", turn_id, by, writer)
            #: Keyed: the console's tap re-publishes THIS row, so a transcript
            #: that drew it strikes it (`console/events.store_tap`).
            self._fire_view_hooks("turns", str(turn_id))
        return found

    def stand_turn_vector(self, turn_id: int, embedding: Sequence[float], text: str, *,
                          writer: str) -> bool:
        """BRIEF 942 (b2), migration 0035: the turn's vector in the standing
        side table (`turn_vectors_standing`, rowid the turn's id), written
        only while the turn stands: under the store's lock, so a supersede
        mark (`mark_superseded`, which deletes the row) and this write never
        cross. A turn embedded again keeps one row. Returns whether written."""
        blob = _serialize_vector(list(embedding), f"{TURN_VECTORS_STANDING}.embedding")
        with self._lock:
            got = self._conn.execute(
                "SELECT superseded_by FROM turns WHERE id = ?", (int(turn_id),)).fetchone()
            if got is None or got[0] is not None:
                return False
            self._conn.execute(f"DELETE FROM {TURN_VECTORS_STANDING} WHERE id = ?",
                               (int(turn_id),))
            self._conn.execute(
                f"INSERT INTO {TURN_VECTORS_STANDING} (id, embedding, source_table, source_id, "
                "text, ts, writer) VALUES (?, ?, 'turns', ?, ?, ?, ?)",
                (int(turn_id), blob, int(turn_id), str(text), utcnow(), writer))
        return True

    def stand_findings(self, ids: Iterable[int], *, writer: str) -> int:
        """BRIEF 943 (c1), migration 0037: the findings `ids` (ledger ids)
        put back in the standing indexes: the words from `finding_fts`, the
        newest vector from `finding_vectors`, each only where not held. The
        caller has decided they stand (`findings.settle`). Returns the rows
        added (words and vectors)."""
        want = sorted({int(i) for i in ids})
        if not want:
            return 0
        marks = ", ".join("?" for _ in want)
        with self._lock:
            words = self._conn.execute(
                f"INSERT INTO {FINDING_FTS_STANDING} (rowid, text, event) "
                f"SELECT rowid, text, event FROM finding_fts WHERE rowid IN ({marks}) "
                f"AND rowid NOT IN (SELECT rowid FROM {FINDING_FTS_STANDING} "
                f"WHERE rowid IN ({marks}))", (*want, *want)).rowcount
            held = {int(r[0]) for r in self._conn.execute(
                f"SELECT id FROM {FINDING_VECTORS_STANDING} WHERE id IN ({marks})",
                tuple(want)).fetchall()}
            vectors = 0
            for eid, sid in self._conn.execute(
                    f"SELECT max(id), source_id FROM finding_vectors WHERE "
                    f"source_table = 'ledger' AND source_id IN ({marks}) GROUP BY source_id",
                    tuple(want)).fetchall():
                if int(sid) in held:
                    continue
                self._conn.execute(
                    f"INSERT INTO {FINDING_VECTORS_STANDING} (id, embedding, source_table, "
                    "source_id, text, ts, writer) SELECT source_id, embedding, 'ledger', "
                    "source_id, text, ?, ? FROM finding_vectors WHERE id = ?",
                    (utcnow(), writer, int(eid)))
                vectors += 1
        return max(int(words or 0), 0) + vectors

    def drop_findings(self, ids: Iterable[int]) -> int:
        """BRIEF 943 (c1), migration 0037: the findings `ids` (ledger ids)
        taken out of the standing indexes; `finding_fts`, `finding_vectors`
        and the ledger keep them. Returns the rows removed."""
        gone = sorted({int(i) for i in ids})
        if not gone:
            return 0
        marks = ", ".join("?" for _ in gone)
        with self._lock:
            words = self._conn.execute(
                f"DELETE FROM {FINDING_FTS_STANDING} WHERE rowid IN ({marks})",
                tuple(gone)).rowcount
            vectors = self._conn.execute(
                f"DELETE FROM {FINDING_VECTORS_STANDING} WHERE id IN ({marks})",
                tuple(gone)).rowcount
        return max(int(words or 0), 0) + max(int(vectors or 0), 0)

    def settle_findings(self, *, ids: Iterable[int] = (), goals: Iterable[str] = (),
                        keys: Iterable[str] = (), refs: Iterable[str] = (),
                        writer: str) -> dict[str, int]:
        """BRIEF 943 (c1): what the four writers that kill a finding call (a
        retracted goal or goal finding, a retired or archived question, a
        forgotten page): the findings named (ledger ids, goal ids, question
        keys, finding refs) are read again by the one rule that withdraws a
        finding (`brain.context.findings.standing`) and the standing indexes
        made to match: the dead taken out, any that stand again put back."""
        from ..context import findings

        return findings.settle(self, ids=ids, goals=goals, keys=keys, refs=refs,
                               writer=writer)

    def mark_overheard(self, *, run_id: str, writer: str) -> list[int]:
        """BRIEF 904 (a): his line of `run_id` was not addressed to the robot
        (the reply's own `not_for_me`): its `role='user'` row is re-marked
        `source='overheard'`, the value the gate's own drop writes, so every
        reader that builds on his words (`row_keys.is_his_words`, the
        history, the thread note) leaves it as overheard. Only a `voice` row
        is marked; the text is never touched and the row never deleted, on
        `mark_superseded`'s ground. `writer` is not written. Returns the ids
        marked."""
        with self._lock:
            found = [int(r[0]) for r in self._conn.execute(
                "SELECT id FROM turns WHERE run_id = ? AND role = 'user' "
                "AND source = 'voice' ORDER BY id", (str(run_id),)).fetchall()]
            if found:
                self._conn.execute(
                    f"UPDATE turns SET source = 'overheard' WHERE id IN "
                    f"({', '.join('?' for _ in found)})", tuple(found))
        for turn_id in found:
            log.debug("store: turn %s marked overheard (by %s)", turn_id, writer)
            self._fire_view_hooks("turns", str(turn_id))
        return found

    def query(
        self,
        table: str,
        where: dict | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> list[Row]:
        """Read rows. Never joins -- a join is a view under `brain/store/views/`.

        ``where`` keys are column names. A scalar means ``=``; a list means
        ``IN``; a dict is operators, one of ``= != < <= > >= like
        match``, ANDed when there are several (BRIEF 795: a key range). On
        the virtual tables the table's own name is a key meaning ``MATCH``
        (`turns_fts`), and on `embeddings` a vector value on the `embedding`
        column is a k-nearest MATCH whose ``k`` is ``limit`` unless
        ``where["k"]`` says otherwise. BRIEF 793 (3): timed on the loop thread
        (`read_clock`), its decode included.
        """
        cap = _capture()
        if cap is not None:
            return cap.take(("query", str(self._path), table, repr(where), order, limit),
                            lambda: self._timed_query(table, where, order, limit), [])
        return self._timed_query(table, where, order, limit)

    def _timed_query(self, table: str, where: dict | None, order: str | None,
                     limit: int | None) -> list[Row]:
        with _READS.timing("query", table):
            return self._query(table, where, order, limit)

    def _query(self, table: str, where: dict | None, order: str | None,
               limit: int | None) -> list[Row]:
        info = self._table(table)
        clauses, params, matched, k_governs = self._where(info, where or {}, limit)
        select = info.select
        if matched:
            select += "".join(f", {_q(c)}" for c in _MATCH_COLUMNS.get(table, ()))
        sql = f"SELECT {select} FROM {_q(table)}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        if order:
            sql += " ORDER BY " + self._order(info, order, matched)
        # vec0 rejects a LIMIT alongside `k`: the neighbour count is the limit.
        if limit is not None and not k_governs:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self.reading() as conn:
            rows = conn.execute(sql, params).fetchall()
        _rows_read(len(rows))  # BRIEF 807: a stage's rows read
        return [self._decode(info, r) for r in rows]

    def query_one_row(
        self,
        table: str,
        where: dict | None = None,
        order: str | None = None,
        limit: int | None = None,
        *,
        keys: Sequence[str] | None = None,
    ) -> tuple[list[Row], int]:
        """BRIEF 805: `query`'s rows, read as ONE stepped row (799c's form).

        sqlite3 hands the GIL back around every row it steps, so beside busy
        threads each row waits its turn back; this steps one. The statement is
        `query`'s own (the same `WHERE`, `ORDER BY` and `LIMIT`, so the same
        plan) inside one `json_group_array`, in its order. `keys` narrows it
        to those keys of a keyed table (`AND "key" IN (...)`, the key's own
        unique index): the read-ahead's read of only the rows a hook marked
        changed. Returns the rows -- equal to `query`'s, json columns decoded
        as `_decode` does, a REAL column exact (`printf('%!.17g')`, which
        round-trips a double; `json_array` would round it to 15 digits) -- and
        the bytes of the one text read. Not for a virtual table or a MATCH."""
        info = self._table(table)
        if info.virtual:
            raise ColumnError(f"{table} is virtual; query_one_row reads plain tables")
        clauses, params, matched, _k = self._where(info, where or {}, limit)
        if matched:
            raise ColumnError("query_one_row does not read a MATCH")
        if keys is not None:
            if "key" not in info.columns:
                raise ColumnError(f"{table} has no key column to narrow by")
            keys = list(keys)
            clauses.append(f"{_q('key')} IN ({', '.join('?' * len(keys))})")
            params.extend(keys)
        names = info.columns if "id" in info.columns else ("id", *info.columns)
        inner = f"SELECT {info.select} FROM {_q(table)}"
        if clauses:
            inner += " WHERE " + " AND ".join(clauses)
        if order:
            inner += " ORDER BY " + self._order(info, order, False)
        if limit is not None:
            inner += " LIMIT ?"
            params.append(int(limit))
        cells = ", ".join(self._one_row_cell(info, n) for n in names)
        sql = f"SELECT json_group_array(json_array({cells})) FROM ({inner})"
        with _READS.timing("query_one_row", table), self.reading() as conn:
            cur = conn.execute(sql, params)
            try:
                got = cur.fetchone()
            finally:
                cur.close()
        text = got[0] if got is not None and got[0] is not None else "[]"
        found = json.loads(text)
        return [self._one_row_decode(info, names, cells) for cells in found], len(text)

    @staticmethod
    def _one_row_cell(info: _Table, name: str) -> str:
        """BRIEF 805: one column's cell in `query_one_row`'s array. A json
        column is `[its document]` when SQLite finds it valid (799c's CASE;
        `json()` keeps a number's own text) and its raw value otherwise, which
        Python decodes as `_decode` does (a `NaN` `json.dumps` wrote); a REAL
        is `[text]` and a BLOB `[hex, 0]`, told apart from plain values on
        the way back (`_one_row_decode`)."""
        col = _q(name)
        if (info.name, name) in _JSON_COLUMNS:
            return (f"CASE WHEN typeof({col}) = 'text' AND json_valid({col}) "
                    f"THEN json_array(json({col})) ELSE {col} END")
        return (f"CASE typeof({col}) WHEN 'real' THEN json_array(printf('%!.17g', {col})) "
                f"WHEN 'blob' THEN json_array(hex({col}), 0) ELSE {col} END")

    @staticmethod
    def _one_row_decode(info: _Table, names: Sequence[str], cells: list[Any]) -> Row:
        out: dict[str, Any] = {}
        for name, cell in zip(names, cells, strict=True):
            value = cell
            if (info.name, name) in _JSON_COLUMNS:
                if isinstance(cell, list):
                    value = cell[0]
                elif isinstance(cell, str):
                    with contextlib.suppress(json.JSONDecodeError):
                        value = json.loads(cell)
            elif isinstance(cell, list):
                value = float(cell[0]) if len(cell) == 1 else bytes.fromhex(cell[0])
            out[name] = value
        return out

    # ------------------------------------------------------- rendered views

    def register_view_hook(
        self, name: str, hook: ViewHook, *, tables: Iterable[str] | None = None
    ) -> None:
        """Register a rendered-markdown renderer, called after matching writes.

        Contract rule 4: "Rendered markdown views are regenerated on a timer and
        on the writes that change them; a render failure is logged and never
        blocks a write." Hooks run after the statement has committed, and an
        exception is logged and swallowed, so a broken renderer cannot cost a
        turn. ``tables`` limits the hook; None means every write.

        Nothing registers a hook in this slice -- `SELF.md`, `STORY.md`,
        `ROOM.md` and `memory/*.md` are later slices. This is the point they
        attach to.
        """
        self._hooks.append((name, hook, None if tables is None else frozenset(tables)))

    def register_append_hook(self, name: str, hook: Callable[[str, Any], None]) -> None:
        """BRIEF 496: `hook(table, source)` after every committed `append`.

        The `source` the row was written with (None for a table without one),
        before the view hooks fire. For a reader that keeps answers per source
        (`store.read_ahead.ReadAhead`): a ledger row of one source cannot change
        a read filtered to another, and a view hook's `(table, None)` cannot say
        which source was written. Same rules as a view hook: it runs after the
        commit, outside the lock, and a raise is logged and swallowed."""
        self._append_hooks.append((name, hook))

    @property
    def view_hooks(self) -> tuple[str, ...]:
        """The names of the registered hooks, in registration order."""
        return tuple(name for name, _, _ in self._hooks)

    def _fire_view_hooks(self, table: str, key: str | None) -> None:
        #: BRIEF 885 (3): how deep this thread is in view hooks, so a write a
        #: hook makes keeps the outer write's `last_set` row (`_note_set`).
        local = self._appended
        local.firing = getattr(local, "firing", 0) + 1
        try:
            for name, hook, tables in self._hooks:
                if tables is not None and table not in tables:
                    continue
                try:
                    hook(table, key)
                except Exception:
                    log.exception("view hook %r failed after a write to %s", name, table)
        finally:
            local.firing -= 1

    # -------------------------------------------------------- 04:00 boundary

    def day_boundary(
        self,
        *,
        writer: str,
        session_id: str | None = None,
        now: _dt.datetime | None = None,
        tz: _dt.tzinfo | None = None,
    ) -> Row:
        """Close the robot's day and open the next one. Deletes nothing.

        Contract rule 1 and `docs/rules/brain-core.md` section 9: writes a
        `state.day_boundary` row and starts a new `session_id`. The boundary key
        is the highest turn id at the moment of the boundary, not a timestamp
        (`session.py:181`, "monotonic, unambiguous regardless of ms
        granularity"), so history queries scope with ``id > boundary_seq``.

        ``tz`` is the zone the 04:00 boundary is read in, a **tzinfo** and
        never a name. `None` means the robot's own zone, never the box's
        (task 211 step 2b; `boundary._local_now`). THE SCHEDULER PASSES ITS
        OWN: `jobs.yaml`'s `timezone:` is overridable by config
        (`jobs.py:161,177`), so the job's zone is authoritative for the job
        and may legitimately differ from `DEFAULT_TZ`; the default carries
        the other two callers (`console/api.py`'s on-demand reset and
        `app.py`'s first boot), neither of which owns a zone.

        Returns the `state.day_boundary` row it wrote.
        """
        day = service_day(now, tz)
        new_session = session_id or default_session_id(now, tz)
        previous_row = self.get("state", "session_id")
        previous = previous_row["json"] if previous_row else None
        with self._lock:
            seq = self._conn.execute("SELECT COALESCE(MAX(id), 0) FROM turns").fetchone()[0]
        record = {
            "at": utcnow(),
            "service_day": day.isoformat(),
            "session_id": new_session,
            "previous_session_id": previous,
            "boundary_seq": int(seq),
        }
        self.set("state", "day_boundary", {"json": record}, writer=writer)
        self.set("state", "session_id", {"json": new_session}, writer=writer)
        row = self.get("state", "day_boundary")
        assert row is not None
        return row

    def current_session_id(self) -> str | None:
        """The session id the last boundary opened, or None before the first."""
        row = self.get("state", "session_id")
        return None if row is None else str(row["json"])

    # ------------------------------------------------------------- internals

    def _load_views(self) -> None:
        views = Path(__file__).parent / "views"
        if not views.is_dir():
            return
        for sql in sorted(views.glob("*.sql")):
            self._conn.executescript(sql.read_text(encoding="utf-8"))

    def _reflect(self) -> None:
        rows = self._conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type IN ('table', 'view')"
        ).fetchall()
        virtual = {
            r["name"] for r in rows if (r["sql"] or "").upper().startswith("CREATE VIRTUAL TABLE")
        }
        shadow_prefixes = tuple(f"{name}_" for name in virtual)
        for row in rows:
            name = row["name"]
            if name.startswith("sqlite_") or name.startswith(shadow_prefixes):
                continue
            cols = tuple(
                c["name"] for c in self._conn.execute(f"PRAGMA table_info({_q(name)})").fetchall()
            )
            if name in KEYED_TABLES:
                kind = "keyed"
            elif name in APPEND_TABLES:
                kind = "append"
            else:
                kind = "read-only"
            # A virtual table with no `id` column still has a rowid, and the
            # contract's "every table has id" is what callers expect back.
            select = ", ".join(_q(c) for c in cols)
            if "id" not in cols:
                select = f"rowid AS {_q('id')}" + (f", {select}" if select else "")
            self._tables[name] = _Table(name, kind, cols, name in virtual, select)

    def _decode(self, info: _Table, row: sqlite3.Row) -> Row:
        """Undo `_JSON_COLUMNS` encoding, so a json column round-trips."""
        out = dict(row)
        for column in info.columns:
            if (info.name, column) in _JSON_COLUMNS and isinstance(out.get(column), str):
                try:
                    out[column] = json.loads(out[column])
                except json.JSONDecodeError:
                    pass  # written by hand or by an older build; hand it back raw
        return out

    def _table(self, table: str) -> _Table:
        try:
            return self._tables[table]
        except KeyError:
            raise UnknownTableError(
                f"no table or view {table!r}; the store has {', '.join(self.tables)}"
            ) from None

    def _require(self, table: str, kind: str, method: str) -> _Table:
        info = self._table(table)
        if info.kind != kind:
            article = "an" if info.kind[0] in "aeiou" else "a"
            raise TableKindError(
                f"{table!r} is {article} {info.kind} table; {method}() is for {kind} tables "
                "(docs/contracts/store.md, API)"
            )
        return info

    def _payload(self, info: _Table, value: dict, reserved: Sequence[str]) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ColumnError(f"value must be a dict, got {type(value).__name__}")
        out: dict[str, Any] = {}
        for name, item in value.items():
            if name in reserved:
                raise ColumnError(f"{info.name}.{name} is written by the store, not the caller")
            if name not in info.columns:
                raise ColumnError(
                    f"{info.name} has no column {name!r}; columns are {', '.join(info.columns)}"
                )
            stored = item
            if (info.name, name) in _JSON_COLUMNS and item is not None:
                stored = json.dumps(item)
            out[name] = stored
        return out

    def _prepare_vector(self, table: str, payload: dict[str, Any]) -> dict[str, Any]:
        column = _VECTOR_COLUMN[table]
        raw = payload.get(column)
        if raw is None:
            raise ColumnError(f"{table}.{column} is required and must be {EMBEDDING_DIM} floats")
        # Contract rule 6: an embedding "carries its table and id". vec0 also
        # refuses a NULL metadata column, so this is the readable version of
        # that refusal.
        for required in ("source_table", "source_id"):
            if payload.get(required) is None:
                raise ColumnError(
                    f"{table}.{required} is required: an embedding carries the table and id of "
                    "the row it came from (docs/contracts/store.md rule 6)"
                )
        payload[column] = _serialize_vector(raw, f"{table}.{column}")
        return payload

    def _check_knob_bounds(self, key: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Contract rule 3: reject a value outside `min`/`max` or `choices`."""
        if "value" not in payload:
            return payload
        if payload["value"] is None:
            #: NULL is UNSET, and an unset value has no bound to break: the
            #: reply's sampling rows (`brain/turn/sampling.py`,
            #: `CONSOLE_KNOBS`) are cleared back to their env default so.
            return payload
        stored = self.get("knobs", key) or {}
        knob_type = payload.get("type", stored.get("type"))
        value = _coerce_knob(key, knob_type, payload["value"])
        low = payload.get("min", stored.get("min"))
        high = payload.get("max", stored.get("max"))
        raw_choices = payload.get("choices", stored.get("choices"))
        choices = json.loads(raw_choices) if isinstance(raw_choices, str) else raw_choices
        bounds = f"min={low!r}, max={high!r}, choices={choices!r}"
        if choices and value not in choices:
            raise KnobBoundsError(f"knobs.{key}: {value!r} is not one of {choices!r} ({bounds})")
        if low is not None and value < low:
            raise KnobBoundsError(f"knobs.{key}: {value!r} is below the bounds ({bounds})")
        if high is not None and value > high:
            raise KnobBoundsError(f"knobs.{key}: {value!r} is above the bounds ({bounds})")
        return {**payload, "value": value}

    def _where(
        self, info: _Table, where: dict, limit: int | None
    ) -> tuple[list[str], list[Any], bool, bool]:
        clauses: list[str] = []
        params: list[Any] = []
        matched = False
        vector_column = _VECTOR_COLUMN.get(info.name)
        pseudo = _PSEUDO_COLUMNS.get(info.name, ())
        for name, value in where.items():
            if name == info.name and info.virtual:
                clauses.append(f"{_q(name)} MATCH ?")
                params.append(value)
                matched = True
                continue
            if name in pseudo:
                clauses.append(f"{_q(name)} = ?")
                params.append(value)
                continue
            expr = _EXPR_COLUMNS.get((info.name, name))
            if expr is not None:
                #: The expression verbatim from `_EXPR_COLUMNS`, the value bound.
                #: A list is an `IN`, matching a real column's behaviour below so
                #: a caller does not have to know which kind of key it holds.
                if isinstance(value, (list, tuple, set)):
                    items = list(value)
                    clauses.append(f"{expr} IN ({', '.join('?' * len(items))})")
                    params.extend(items)
                else:
                    clauses.append(f"{expr} = ?")
                    params.append(value)
                continue
            if name not in info.columns:
                raise ColumnError(
                    f"{info.name} has no column {name!r}; columns are {', '.join(info.columns)}"
                )
            if isinstance(value, dict) and value:
                #: BRIEF 795: several operators on one column are ANDed, so a
                #: key PREFIX is a range (`{">=": "fact.", "<": "fact/"}`) that
                #: SEARCHes the column's index where `LIKE` scans the table.
                for op, given in value.items():
                    if op not in _OPS:
                        raise ColumnError(
                            f"unknown operator {op!r}; one of {', '.join(_OPS)}")
                    operand = given
                    if op == "match":
                        matched = True
                        if name == vector_column:
                            operand = _serialize_vector(given, f"{info.name}.{name}")
                    clauses.append(f"{_q(name)} {_OPS[op]} ?")
                    params.append(operand)
            elif name == vector_column:
                clauses.append(f"{_q(name)} MATCH ?")
                params.append(_serialize_vector(value, f"{info.name}.{name}"))
                matched = True
            elif isinstance(value, (list, tuple, set)):
                items = list(value)
                clauses.append(f"{_q(name)} IN ({', '.join('?' * len(items))})")
                params.extend(items)
            else:
                clauses.append(f"{_q(name)} = ?")
                params.append(value)
        k_governs = bool(vector_column) and matched
        if k_governs and "k" not in where:
            # vec0 requires a k with every MATCH. `limit` is the natural one.
            if limit is None:
                raise ColumnError(
                    f"a {info.name} MATCH needs a neighbour count: pass limit=, or where={{'k': n}}"
                )
            clauses.append(f"{_q('k')} = ?")
            params.append(int(limit))
        return clauses, params, matched, k_governs

    def _order(self, info: _Table, order: str, matched: bool) -> str:
        allowed = set(info.columns) | {"id"}
        if matched:
            allowed |= set(_MATCH_COLUMNS.get(info.name, ()))
        terms: list[str] = []
        for raw in order.split(","):
            term = _ORDER_TERM.match(raw.strip())
            if term is None or term.group(1) not in allowed:
                raise ColumnError(
                    f"cannot order {info.name} by {raw.strip()!r}; "
                    f"orderable: {', '.join(sorted(allowed))}"
                )
            direction = (term.group(2) or "asc").upper()
            terms.append(f"{_q(term.group(1))} {direction}")
        return ", ".join(terms)


def _serialize_vector(value: Any, what: str) -> bytes:
    if isinstance(value, bytes):
        if len(value) != EMBEDDING_DIM * 4:
            raise ColumnError(
                f"{what}: {len(value)} bytes is not {EMBEDDING_DIM} float32s "
                f"({EMBEDDING_DIM * 4} bytes)"
            )
        return value
    floats = [float(v) for v in value]
    if len(floats) != EMBEDDING_DIM:
        raise ColumnError(f"{what}: {len(floats)} floats, expected {EMBEDDING_DIM} (bge-small)")
    return sqlite_vec.serialize_float32(floats)


def _coerce_knob(key: str, knob_type: str | None, value: Any) -> Any:
    """Make ``value`` the Python type the knob's `type` column declares.

    A `bool` knob is PERSISTED as 0/1 (brief 965): the console's
    `knobs.coerce` hands its writers a real bool, and this keeps the stored
    row the integer every existing reader of `knobs.<bool>.value` knows.
    """
    try:
        if knob_type == "int":
            return int(value)
        if knob_type == "float":
            return float(value)
        if knob_type == "bool":
            if isinstance(value, str):
                return int(value.strip().lower() in ("1", "true", "yes", "on"))
            return int(bool(value))
        if knob_type in ("str", "enum"):
            return str(value)
    except (TypeError, ValueError) as exc:
        raise KnobBoundsError(f"knobs.{key}: {value!r} is not a {knob_type}: {exc}") from None
    return value


__all__ = [
    "APPEND_TABLES",
    "EMBEDDING_DIM",
    "KEYED_TABLES",
    "ColumnError",
    "KnobBoundsError",
    "Row",
    "SchemaVersionError",
    "Store",
    "TableKindError",
    "UnknownTableError",
    "ViewHook",
    "utcnow",
]
