"""brain.store -- one SQLite file, one writer process, one typed API.

The specification is `docs/contracts/store.md`. Read that first; this package
implements it and the docstrings cite it.

    from brain.store import Store

    with Store.open("~/.local/share/hexapod/hexapod.db") as store:
        run = store.append("runs", {"run_id": "r1", "session_id": "reachy",
                                    "state": "PENDING"}, writer="brain.turn")
        store.set("state", "mute", {"json": False}, writer="brain.body")
        recent = store.query("turns", where={"session_id": "reachy"},
                             order="id desc", limit=12)

Layout:

* `schema.sql`      every table and index the contract names
* `migrations/`     numbered SQL, applied at open, recorded in `schema_migrations`
* `migrate.py`      the migrator and the refusal on an unknown version
* `store.py`        `Store`: `get`, `set`, `append`, `query`, and the view hook
* `boundary.py`     the 04:00 day boundary as arithmetic
* `server.py`       the unix socket carrying the same four calls, and its client
* `views/`          SQL views, the only place a join lives
"""

from .acl import ENROLMENT, PERCEPTION, ClientAcl, KeyRule
from .boundary import BOUNDARY_HOUR, boundary_at, default_session_id, next_boundary, service_day
from .errors import (
    ColumnError,
    KnobBoundsError,
    SchemaVersionError,
    StoreError,
    StoreRemoteError,
    TableKindError,
    UnknownTableError,
    WriteRefused,
)
from .migrate import MIGRATIONS_DIR
from .server import DEFAULT_SOCKET_PATH, StoreClient, StoreServer
from .store import (
    APPEND_TABLES,
    EMBEDDING_DIM,
    KEYED_TABLES,
    Row,
    Store,
    ViewHook,
    utcnow,
)

__all__ = [
    "APPEND_TABLES",
    "BOUNDARY_HOUR",
    "DEFAULT_SOCKET_PATH",
    "EMBEDDING_DIM",
    "ENROLMENT",
    "KEYED_TABLES",
    "MIGRATIONS_DIR",
    "PERCEPTION",
    "ClientAcl",
    "ColumnError",
    "KeyRule",
    "KnobBoundsError",
    "Row",
    "SchemaVersionError",
    "Store",
    "StoreClient",
    "StoreError",
    "StoreRemoteError",
    "StoreServer",
    "TableKindError",
    "UnknownTableError",
    "ViewHook",
    "WriteRefused",
    "boundary_at",
    "default_session_id",
    "next_boundary",
    "service_day",
    "utcnow",
]
