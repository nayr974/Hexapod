"""The migrator: numbered SQL files, a `schema_migrations` table, and a refusal.

`docs/contracts/store.md`: "Migrations are numbered SQL files applied at start;
the brain refuses to start on a version it does not know." and "a
`schema_version` row in `state`".

Every file in `migrations/` is `NNNN_name.sql`. The number is the version. The
migrator applies the ones the database has not recorded, in order, each in its
own transaction, and writes both the `schema_migrations` row and the
`state.schema_version` row. A database recording a version higher than the
newest file this build carries raises `SchemaVersionError` -- that is the
refusal, and it happens before any statement runs.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from .errors import SchemaVersionError

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

_FILENAME = re.compile(r"^(\d{4})_(.+)\.sql$")
_INCLUDE = re.compile(r"^--\s*include:\s*(\S+)\s*$", re.MULTILINE)

_MIGRATIONS_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    applied_at TEXT NOT NULL
)
"""


def discover(directory: Path = MIGRATIONS_DIR) -> list[tuple[int, str, Path]]:
    """Every migration this build carries, as ``(version, name, path)``, in order."""
    found: list[tuple[int, str, Path]] = []
    for path in sorted(directory.iterdir()):
        match = _FILENAME.match(path.name)
        if match:
            found.append((int(match.group(1)), match.group(2), path))
    return found


def render(path: Path) -> str:
    """A migration's SQL, with any ``-- include: NAME`` line spliced in.

    The one directive, and the reason it exists: the contract puts the schema at
    `brain/store/schema.sql` while the brief asks for numbered migrations, and
    one copy of the SQL has to satisfy both.
    """
    text = path.read_text(encoding="utf-8")
    return _INCLUDE.sub(
        lambda m: (path.parent.parent / m.group(1)).read_text(encoding="utf-8"), text
    )


def applied_version(conn: sqlite3.Connection) -> int:
    """The newest migration the database records, or 0 for an empty file."""
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    ).fetchone()
    if row is None:
        return 0
    return conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0]


def migrate(conn: sqlite3.Connection, *, now: str, directory: Path = MIGRATIONS_DIR) -> int:
    """Bring ``conn`` up to the newest migration this build carries; return it.

    Raises `SchemaVersionError` if the database is newer than this build.
    """
    migrations = discover(directory)
    if not migrations:  # pragma: no cover - the package always ships 0001
        raise SchemaVersionError(f"no migrations found in {directory}")
    known = migrations[-1][0]

    current = applied_version(conn)
    # Both markers count. `schema_migrations` is how the migrator tracks itself;
    # `state.schema_version` is the marker the contract names, and a database
    # written by a newer brain will have raised either or both.
    recorded = max(current, _state_version(conn) or 0)
    if recorded > known:
        raise SchemaVersionError(
            f"database is at schema version {recorded}; this build knows up to {known}. "
            "Refusing to start (docs/contracts/store.md, Tables)."
        )

    conn.execute(_MIGRATIONS_TABLE)
    for version, name, path in migrations:
        if version <= current:
            continue
        conn.executescript(render(path))
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (version, name, now),
        )
        conn.commit()

    conn.execute(
        "INSERT INTO state (key, ts, updated_at, writer, json) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET json = excluded.json, updated_at = excluded.updated_at, "
        "writer = excluded.writer",
        ("schema_version", now, now, "brain.store.migrate", json.dumps(known)),
    )
    conn.commit()
    return known


def _state_version(conn: sqlite3.Connection) -> int | None:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'state'"
    ).fetchone()
    if row is None:
        return None
    return schema_version(conn)


def schema_version(conn: sqlite3.Connection) -> int | None:
    """The `state.schema_version` row, the contract's own version marker."""
    row = conn.execute("SELECT json FROM state WHERE key = 'schema_version'").fetchone()
    return None if row is None else int(json.loads(row[0]))
