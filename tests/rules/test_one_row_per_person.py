"""One entity per person. Task 34 Part C.

Migration 0011 rekeys and does not delete, so on gx10-1 Ryan is two rows and
both truthfully display "Ryan"::

    anon:450ed9   label "Ryan"   enrolled_by "conversation"   pid 450ed9   19 prototypes
    id:Ryan       label "Ryan"   enrolled_by NULL             pid NULL      0 prototypes

That is 0011's design and not a bug -- it is exactly why 0011 declined a
UNIQUE index on `face_person_id` -- but a reader meeting `id:Ryan` finds an
empty bank and no pid, and the room render lists him twice.

THE THREE DECISIONS THESE TESTS PIN (migration 0012's header argues them):

  1. `id:<name>` survives. The `anon:<pid>` row is retired, not deleted --
     nothing here can delete an `entities` row, and perception legitimately
     writes that key every time the person is in frame before their face
     locks.
  2. `face_prototypes.person_key` does not move. It stays `anon:<pid>` for
     ever, because that is perception's key and `persons_store.save` writes it
     from a process that never learns the name. The JOIN moves instead:
     `gallery.load_gallery` resolves a named row's bank through
     `entities.face_person_id`.
  3. A consumer holding the old key gets its row, with `label` NULL and
     `merged_into` naming the survivor. Nothing 404s; one `get` reaches the
     name.

The repair is the migration, so it is tested by running the migration against
a database in the 0011 shape carrying the live pair. **The live store is not
touched by anything here.**
"""

from __future__ import annotations

import dataclasses
import json
import pathlib
import sqlite3
import struct
import time

import pytest
from brain.context.blocks import render_room
from brain.store import Store
from brain.store.acl import ENROLMENT
from brain.store.migrate import MIGRATIONS_DIR, migrate
from brain.tools import ToolContext
from brain.tools import enrolment as enrolment_tool
from brain.tools.config import ToolsConfig

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = REPO / "brain" / "src" / "brain" / "store" / "schema.sql"

#: The pid and the label of the live pair, so the fixture is the real one.
PID = "450ed9"
NAME = "Ryan"
ANON = f"anon:{PID}"
NAMED = f"id:{NAME}"

#: `entities` exactly as migration 0011 left it: seventeen columns, no
#: `merged_into`. Written out rather than recovered from git because this is
#: the *before* state the repair is defined against, and a test that says what
#: it is migrating from is the record of what was on the robot.
ENTITIES_0011 = """
DROP TABLE entities;
CREATE TABLE entities (
    id             INTEGER PRIMARY KEY,
    key            TEXT NOT NULL UNIQUE,
    ts             TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    writer         TEXT NOT NULL,
    kind           TEXT CHECK (kind IS NULL OR kind IN ('person', 'object', 'place')),
    label          TEXT,
    x              REAL,
    y              REAL,
    z              REAL,
    yaw            REAL,
    frame          TEXT,
    last_seen      TEXT,
    confidence     REAL,
    source         TEXT CHECK (source IS NULL OR source IN ('head', 'body', 'fused')),
    face_person_id TEXT,
    enrolled_by    TEXT CHECK (enrolled_by IS NULL OR enrolled_by IN
                       ('conversation', 'console'))
);
CREATE INDEX IF NOT EXISTS entities_kind ON entities (kind);
CREATE INDEX IF NOT EXISTS entities_face_person ON entities (face_person_id);
"""


def _vector(seed: float = 0.1) -> bytes:
    """512 float32, little-endian -- migration 0011's `length(embedding) = 2048`."""
    return struct.pack("<512f", *([seed] * 512))


def schema_11_db(path: pathlib.Path) -> sqlite3.Connection:
    """A database in the shape migration 0011 leaves, recorded as such."""
    import sqlite_vec

    conn = sqlite3.connect(path, isolation_level=None)
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)  # `embeddings` is a vec0 virtual table
    conn.enable_load_extension(False)
    conn.executescript(SCHEMA.read_text())
    conn.executescript(ENTITIES_0011)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
    )
    for version in range(1, 12):
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at)"
            " VALUES (?, ?, ?)", (version, f"fixture-{version}", "2026-09-13T00:00:00.000Z")
        )
    conn.commit()
    return conn


def the_live_pair(conn: sqlite3.Connection, *, prototypes: int = 12) -> None:
    """gx10-1's two rows, and the bank under the anonymous key.

    TWELVE and not the nineteen the brief quotes, because **twelve is the most
    a bank can hold**: migration 0011 puts `CHECK (prototype_index BETWEEN 0
    AND 11)` on the column and `UNIQUE (person_key, prototype_index)` on the
    pair, which is rules 5's `K = 12`. Nineteen rows under one `person_key`
    is a state this schema cannot be in, so the live count of 19 is either the
    whole table or more than one pid. Recorded here rather than quietly
    rounded, because the repair's correctness does not depend on the number
    and somebody will come looking for it.
    """
    now = "2026-09-13T02:00:00.000Z"
    conn.execute(
        "INSERT INTO entities (key, ts, updated_at, writer, kind, label, last_seen,"
        " confidence, source, frame, face_person_id, enrolled_by)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (ANON, now, now, "brain.tools.enrolment", "person", NAME,
         "2026-09-13T02:40:00.000Z", 0.9, "head", "identity", PID, "conversation"),
    )
    conn.execute(
        "INSERT INTO entities (key, ts, updated_at, writer, kind, label, last_seen,"
        " confidence, source, frame)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (NAMED, now, now, "perception.room", "person", NAME,
         "2026-09-13T02:52:00.000Z", 0.95, "head", "identity"),
    )
    for index in range(prototypes):
        conn.execute(
            "INSERT INTO face_prototypes (key, ts, updated_at, writer, person_key,"
            " prototype_index, embedding, bucket, quality, first_seen, last_seen)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (f"{ANON}#{index}", now, now, "perception.persons", ANON,
             index, _vector(0.1 + index / 100.0), "1,1,1", 200.0, now, now),
        )
    conn.commit()


def rows(conn: sqlite3.Connection, sql: str, *args) -> list[dict]:
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute(sql, args)]


# --------------------------------------------------------------------------
# the repair: migration 0012 against the live pair
# --------------------------------------------------------------------------


def test_the_repair_leaves_one_named_row_and_one_pointer(tmp_path):
    """DECISION 1 and DECISION 3, on the pair that is actually on the robot."""
    conn = schema_11_db(tmp_path / "hexapod.db")
    the_live_pair(conn)

    migrate(conn, now="2026-09-13T03:00:00.000Z", directory=MIGRATIONS_DIR)

    people = {r["key"]: r for r in rows(conn, "SELECT * FROM entities")}
    assert set(people) == {ANON, NAMED}, "nothing is deleted -- the store has no delete"

    survivor = people[NAMED]
    assert survivor["label"] == NAME, "the named row is the one that has the name"
    assert survivor["face_person_id"] == PID, (
        "and the pid, which is the only way back to the bank (decision 2)")
    assert survivor["enrolled_by"] == "conversation", (
        "the provenance follows the name: somebody decided this, and who is "
        "the question `enrolled_by` exists to answer")
    assert survivor["last_seen"] == "2026-09-13T02:52:00.000Z", "the later of the two"

    retired = people[ANON]
    assert retired["label"] is None, "one row displays 'Ryan', not two"
    assert retired["merged_into"] == NAMED, "the pointer, which is decision 3"
    assert retired["face_person_id"] == PID, (
        "the pid stays on the retired row: perception goes on writing this key "
        "and the pid is how the row is found from a tracker holding one")


def test_the_bank_does_not_move(tmp_path):
    """DECISION 2. Nineteen rows, all still keyed on the pid, none duplicated."""
    conn = schema_11_db(tmp_path / "hexapod.db")
    the_live_pair(conn)
    migrate(conn, now="2026-09-13T03:00:00.000Z", directory=MIGRATIONS_DIR)

    keys = [r["person_key"] for r in rows(conn, "SELECT person_key FROM face_prototypes")]
    assert len(keys) == 12, "no slot is copied: a rekeyed bank is a doubled bank"
    assert set(keys) == {ANON}, (
        "the bank is perception's and stays keyed `anon:<pid>` -- "
        "`persons_store.save` writes it from a process that never learns the name")


def test_a_named_row_with_no_partner_gains_one(tmp_path):
    """The other half of the seam: named by the tool, never seen by perception.

    `_confirm` used to write the label onto `anon:<pid>` and stop there, so a
    person confirmed between two gallery passes had no `id:<name>` row at all.
    The repair mints it, because the surviving key must exist for the pointer
    to point anywhere.
    """
    conn = schema_11_db(tmp_path / "hexapod.db")
    now = "2026-09-13T02:00:00.000Z"
    conn.execute(
        "INSERT INTO entities (key, ts, updated_at, writer, kind, label,"
        " face_person_id, enrolled_by) VALUES (?,?,?,?,?,?,?,?)",
        ("anon:aaa111", now, now, "brain.tools.enrolment", "person", "Sam",
         "aaa111", "conversation"),
    )
    conn.commit()
    migrate(conn, now="2026-09-13T03:00:00.000Z", directory=MIGRATIONS_DIR)

    people = {r["key"]: r for r in rows(conn, "SELECT * FROM entities")}
    assert people["id:Sam"]["label"] == "Sam"
    assert people["id:Sam"]["face_person_id"] == "aaa111"
    assert people["id:Sam"]["enrolled_by"] == "conversation"
    assert people["anon:aaa111"]["merged_into"] == "id:Sam"
    assert people["anon:aaa111"]["label"] is None


def test_the_repair_touches_no_stranger_and_no_object(tmp_path):
    """An unlabelled `anon:` row is a stranger and is not a merge candidate."""
    conn = schema_11_db(tmp_path / "hexapod.db")
    now = "2026-09-13T02:00:00.000Z"
    conn.execute(
        "INSERT INTO entities (key, ts, updated_at, writer, kind, face_person_id)"
        " VALUES (?,?,?,?,?,?)",
        ("anon:bbb222", now, now, "perception.persons", "person", "bbb222"),
    )
    conn.execute(
        "INSERT INTO entities (key, ts, updated_at, writer, kind, label)"
        " VALUES (?,?,?,?,?,?)",
        ("obj:chair:1", now, now, "perception.objects", "object", "chair"),
    )
    conn.commit()
    migrate(conn, now="2026-09-13T03:00:00.000Z", directory=MIGRATIONS_DIR)

    people = {r["key"]: r for r in rows(conn, "SELECT * FROM entities")}
    assert set(people) == {"anon:bbb222", "obj:chair:1"}, "nothing was minted"
    assert people["anon:bbb222"]["merged_into"] is None
    assert people["obj:chair:1"]["merged_into"] is None
    assert people["obj:chair:1"]["label"] == "chair"


def test_the_repair_runs_once_and_is_recorded(tmp_path):
    """The migrator's own record is the "one-time" in one-time repair."""
    conn = schema_11_db(tmp_path / "hexapod.db")
    the_live_pair(conn)
    version = migrate(conn, now="2026-09-13T03:00:00.000Z", directory=MIGRATIONS_DIR)
    assert version >= 12
    applied = [r["version"] for r in rows(conn, "SELECT version FROM schema_migrations")]
    assert 12 in applied

    # A second pass is a no-op: the row says it ran.
    migrate(conn, now="2026-09-13T04:00:00.000Z", directory=MIGRATIONS_DIR)
    people = {r["key"]: r for r in rows(conn, "SELECT * FROM entities")}
    assert people[ANON]["merged_into"] == NAMED
    assert people[NAMED]["label"] == NAME
    assert len(people) == 2


# --------------------------------------------------------------------------
# the runtime path: the confirm never makes a new pair
# --------------------------------------------------------------------------


def faces_doc(path: pathlib.Path, *, pid: str = PID, label: str = "") -> pathlib.Path:
    path.write_text(json.dumps({
        "ts": time.time(),
        "faces": [{"track_id": 1, "status": "known" if label else "unknown",
                   "label": label, "pid": pid, "attentive": True,
                   "bbox": [1, 2, 3, 4], "landmarks": None}],
    }))
    return path


async def enrol(feed, store, *, name, confirmed=False, run_id="run-1",
                session_id="reachy"):
    cfg = dataclasses.replace(ToolsConfig.from_env({}),
                              enrolment_faces_path=str(feed))
    tool = enrolment_tool.build(cfg)[0]
    return await tool.executor(
        {"name": name, **({"confirmed": True} if confirmed else {})},
        ToolContext(store=store, session_id=session_id, run_id=run_id),
    )


@pytest.mark.asyncio
async def test_the_confirm_writes_the_named_row_and_retires_the_anon_one(tmp_path):
    """The pair is never created again, which is the half a repair cannot do."""
    feed = faces_doc(tmp_path / "faces.json")
    with Store.open(tmp_path / "hexapod.db") as store:
        # perception's stranger row and its bank, as they exist before a name
        store.set("entities", ANON, {"kind": "person", "face_person_id": PID},
                  writer="perception.persons")
        store.set("face_prototypes", f"{ANON}#0",
                  {"person_key": ANON, "prototype_index": 0, "embedding": _vector(),
                   "bucket": "1,1,1", "quality": 200.0,
                   "first_seen": "2026-09-13T02:00:00.000Z",
                   "last_seen": "2026-09-13T02:00:00.000Z"},
                  writer="perception.persons")

        assert (await enrol(feed, store, name=NAME))["status"] == "provisional"
        result = await enrol(feed, store, name=NAME, confirmed=True, run_id="run-2")

    assert result["ok"] and result["status"] == "enrolled"
    assert result["entity_key"] == NAMED, "the surviving key is `id:<name>`"
    assert result["merged_from"] == ANON, "and it says which row it replaced"
    assert result["banked_prototypes"] == 1, (
        "the bank is reported through the pid: it never moved and the named "
        "row would otherwise report zero, which is 0011's `id:Ryan` again")

    with Store.open(tmp_path / "hexapod.db") as store:
        survivor = store.get("entities", NAMED)
        retired = store.get("entities", ANON)
    assert survivor["label"] == NAME
    assert survivor["face_person_id"] == PID
    assert survivor["enrolled_by"] == "conversation"
    assert retired["label"] is None and retired["merged_into"] == NAMED
    assert retired["face_person_id"] == PID


def test_the_acl_permits_exactly_the_merge_and_not_more():
    """The ceiling the tool holds itself to, widened by two columns and no more.

    `merged_into` is deliberately NOT in `acl.PERCEPTION`: perception goes on
    writing the retired `anon:<pid>` row every tick that person is in frame
    before their face locks, and `Store.set` writes only the columns it is
    given -- so a column perception cannot name is a column perception cannot
    clear. That one line is why the tombstone survives.
    """
    from brain.store.acl import PERCEPTION, WriteRefused

    ENROLMENT.check("set", {"table": "entities", "key": NAMED, "value": {
        "kind": "person", "label": NAME, "enrolled_by": "conversation",
        "face_person_id": PID}})
    ENROLMENT.check("set", {"table": "entities", "key": ANON, "value": {
        "kind": "person", "label": None, "merged_into": NAMED}})
    with pytest.raises(WriteRefused):
        PERCEPTION.check("set", {"table": "entities", "key": ANON, "value": {
            "kind": "person", "merged_into": NAMED}})


# --------------------------------------------------------------------------
# the four readers the brief names: gallery, render, person page, people index
# --------------------------------------------------------------------------


def merged_store(tmp_path) -> Store:
    """A store already in the post-merge shape, built the way the code does."""
    store = Store.open(tmp_path / "hexapod.db")
    store.set("entities", NAMED, {"kind": "person", "label": NAME,
                                  "enrolled_by": "conversation",
                                  "face_person_id": PID,
                                  "last_seen": "2026-09-13T02:52:00.000Z"},
              writer="brain.tools.enrolment")
    store.set("entities", ANON, {"kind": "person", "label": None,
                                 "merged_into": NAMED,
                                 "face_person_id": PID,
                                 "last_seen": "2026-09-13T02:52:01.000Z"},
              writer="perception.room")
    for index in range(3):
        store.set("face_prototypes", f"{ANON}#{index}",
                  {"person_key": ANON, "prototype_index": index,
                   "embedding": _vector(0.1 + index / 10.0), "bucket": "1,1,1",
                   "quality": 200.0, "first_seen": "2026-09-13T02:00:00.000Z",
                   "last_seen": "2026-09-13T02:50:00.000Z"},
                  writer="perception.persons")
    return store


def test_the_gallery_finds_the_bank_through_the_pid(tmp_path):
    """DECISION 2's consequence, and the one that costs recognition if wrong.

    A named row whose bank is keyed on the pid must still match faces. Get
    this wrong and `id:Ryan` is a named person with an empty bank -- the robot
    stops knowing him -- and the anonymous bank must still never reach `match`
    on its own, or it greets people by the string `anon:450ed9`.
    """
    from perception.gallery import load_gallery

    with merged_store(tmp_path) as store:
        gallery = load_gallery(store.query)

    assert gallery.keys() == [NAMED], "one entry, under the surviving key"
    assert gallery._labels[NAMED] == NAME
    assert len(gallery._people[NAMED]) == 3, "the pid's three vectors"
    assert gallery.provenance["merged_rows"] == 1


def test_the_render_lists_him_once(tmp_path):
    """The room render. Two rows, both fresh, and only one line."""
    now = 1_789_000_000.0
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(now))
    room = {"camera_ok": True, "ts": stamp, "people": 1, "unknowns": 0,
            "names": [NAME]}
    entities = [
        {"key": NAMED, "kind": "person", "label": NAME, "last_seen": stamp},
        {"key": ANON, "kind": "person", "label": None, "merged_into": NAMED,
         "last_seen": stamp},
    ]
    text = render_room(room, entities, now=now)
    lines = [line for line in text.splitlines() if line.startswith("- ")]
    assert lines == [f"- {NAME} (person), seen 0 s ago"], (
        f"one person, one roster line:\n{text}")
    assert "not yet introduced" not in text, (
        f"the retired row must not spend an unknown slot on him:\n{text}")
    assert ANON not in text, f"the retired key never reaches the model:\n{text}"


def test_the_person_page_follows_the_pointer(tmp_path):
    """DECISION 3 at the console: either key, one page, and the bank on it."""
    from brain.console import perception_views

    with merged_store(tmp_path) as store:
        old = perception_views.person(store, ANON)
        new = perception_views.person(store, NAMED)

    assert old["key"] == NAMED, "the old key forwards"
    assert old["merged_from"] == ANON, "and says where it came from"
    assert old["name"] == NAME
    assert old["pid"] == PID
    assert old["bank"]["banked"] == 3, "the bank is found through the pid"
    assert new["bank"]["banked"] == 3
    assert new["merged_from"] is None
    retired = [r for r in new["also_keyed"] if r["key"] == ANON]
    assert retired and retired[0]["retired"] is True, (
        "the other row is named and marked as this person's own retired key, "
        "not presented as a second person who happens to share a pid")


def test_the_people_index_and_the_room_list_him_once(tmp_path):
    from brain.console import perception_views

    with merged_store(tmp_path) as store:
        index = perception_views.people(store)
        room = perception_views.room(store)

    assert [p["key"] for p in index] == [NAMED]
    assert index[0]["prototypes"] == 3, "counted through the pid"
    assert [p["key"] for p in room["people"]] == [NAMED]
    assert room["people"][0]["prototypes"] == 3
