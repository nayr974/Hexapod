"""The socket's writer ACL: `brain/store/acl.py`, task 31 Part B.6.

The finding these tests hold shut is `docs/results/31-head-perception-slice-1.md`
Part B.3.9: `Store.set` had no writer ACL and no key-namespace check, so any
client on the store socket could write `state.mind.proposal.ritual` and have the
robot speak that text within about ten seconds.

Nothing here starts a model, a turn or an engine. The first test runs the
brain's own `StoreServer` against the brain's own `StoreClient` over a real unix
socket in `tmp_path`; the rest check the rule table directly.
"""

from __future__ import annotations

import logging

import pytest
from brain.store import ENROLMENT, PERCEPTION, Store, StoreClient, StoreServer, WriteRefused
from brain.store.acl import ClientAcl, KeyRule

#: The row B.3.9 found: `residents.idle_push_due`'s first branch is
#: `if "ritual" in rows: return True` and `ritual`'s dedup lookback is 0.0.
RITUAL_KEY = "mind.proposal.ritual"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as opened:
        yield opened


@pytest.mark.asyncio
async def test_a_perception_client_write_to_state_mind_proposal_ritual_is_refused_and_logged(
    store, tmp_path, caplog
):
    """The one test the brief names, end to end over the real socket.

    Refused: the client raises `WriteRefused` and the row is not in the store.
    Logged: one WARNING naming the method, the table, the key and the writer, so
    an attempt leaves a trace even though it changed nothing.
    """
    sock = tmp_path / "store.sock"
    server = StoreServer(store, sock)
    await server.start()
    try:
        with caplog.at_level(logging.WARNING, logger="brain.store.server"):
            async with StoreClient(sock) as client:
                with pytest.raises(WriteRefused) as refusal:
                    await client.set(
                        "state",
                        RITUAL_KEY,
                        {"json": {"text": "say this out loud", "shape": "ritual"}},
                        writer="perception.room",
                    )
    finally:
        await server.stop()

    assert "state.mind" in str(refusal.value) or RITUAL_KEY in str(refusal.value)
    assert store.get("state", RITUAL_KEY) is None
    assert server.refused == 1

    lines = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any(
        "store acl: refused set" in line
        and RITUAL_KEY in line
        and "perception.room" in line
        for line in lines
    ), lines


@pytest.mark.asyncio
async def test_the_socket_still_carries_every_write_perception_actually_makes(store, tmp_path):
    """The ceiling is above the room model's own writes, or the slice is broken.

    `state.room_now`, an `entities` row of kind person, and a `ledger` row --
    the three writes `perception/room.py` makes on a live tick (Part B.3.1).
    """
    sock = tmp_path / "store.sock"
    server = StoreServer(store, sock)
    await server.start()
    try:
        async with StoreClient(sock) as client:
            await client.set(
                "state", "room_now", {"json": {"ts": "now", "n_present": 1}},
                writer="perception.room",
            )
            await client.set(
                "state", "perception.tick", {"json": {"frames": 480}},
                writer="perception.tick",
            )
            await client.set(
                "entities", "anon:15b0c1",
                {"kind": "person", "confidence": 0.5, "source": "head"},
                writer="perception.room",
            )
            row_id = await client.append(
                "ledger",
                {"source": "perception", "json": {"event": "wake", "kind": "unknown:a1:dwell"}},
                writer="perception.room",
            )
    finally:
        await server.stop()

    assert server.refused == 0
    assert store.get("state", "room_now")["json"]["n_present"] == 1
    assert store.get("entities", "anon:15b0c1")["kind"] == "person"
    assert row_id > 0


def test_the_rule_table_is_the_one_the_contract_names():
    """(table, key-prefix, column) per client kind, as `docs/contracts/store.md`
    rule 7 says -- the column leg added by task 32 Part A.1."""
    assert PERCEPTION.kind == "perception"
    assert set(PERCEPTION.set_rules) == {"state", "entities", "face_prototypes"}
    assert PERCEPTION.set_rules["state"].exact == frozenset({"room_now"})
    assert PERCEPTION.set_rules["state"].prefixes == ("perception.",)
    assert PERCEPTION.set_rules["state"].columns is None  # `state` is unrestricted
    assert PERCEPTION.set_rules["entities"].kinds == frozenset({"person", "object"})
    assert PERCEPTION.append_tables == frozenset({"ledger", "embeddings"})

    entities = PERCEPTION.set_rules["entities"]
    assert entities.columns == frozenset(
        {"kind", "label", "x", "y", "z", "yaw", "frame", "last_seen", "confidence",
         "source",
         # Migration 0017 / task 111 D.1: the bearing through the head pose and
         # the pose it used. Perception's numbers, taken by perception's own
         # reader at perception's own tick -- the brain cannot compute them
         # afterwards, because `state.body_pose` is one replaced row with no
         # history, and that is why this ceiling has to allow them.
         "body_yaw_deg", "yaw_frame", "head_yaw_deg", "pose_age_s"}
    )
    # The pid, on a person and on nothing else. `enrolled_by` is in neither set.
    assert entities.allowed_columns("person") == entities.columns | {"face_person_id"}
    assert entities.allowed_columns("object") == entities.columns
    assert "enrolled_by" not in entities.allowed_columns("person")

    assert PERCEPTION.set_rules["face_prototypes"].columns == frozenset(
        {"person_key", "prototype_index", "embedding", "bucket", "quality",
         "first_seen", "last_seen"}
    )


def test_the_enrolment_kind_is_exactly_the_merge_on_a_person():
    """Task 32 Part A.1's second kind. Naming someone is a decision a *person*
    makes, so it is not on perception's ceiling and this is where it lives.

    **Task 34 Part C widened it by two columns and no more.** `face_person_id`
    because the enrolment now CREATES the surviving `id:<name>` row and the
    pid has to go on it at that moment -- without it the named row has no way
    back to its prototype bank, which is 0011's `id:Ryan` with an empty bank
    all over again. `merged_into` because the retirement pointer is the
    enrolment's to write, and **deliberately not perception's**: perception
    re-writes the retired `anon:<pid>` row every time that person is in frame
    before their face locks, and a column it cannot name is a column it cannot
    clear.
    """
    assert ENROLMENT.kind == "enrolment"
    assert set(ENROLMENT.set_rules) == {"entities"}
    assert ENROLMENT.append_tables == frozenset()
    rule = ENROLMENT.set_rules["entities"]
    assert rule.kinds == frozenset({"person"})
    # TASK 35 PART C.2 ADDED A THIRD COLUMN AND THIS ASSERTION WAS LEFT BEHIND:
    # `retired_reason` (migration 0015) is why a row was retired when there is
    # no survivor to point `merged_into` at -- an anonymous bank whose pid never
    # resolved to anybody. Held to `merged_into`'s rule and for `merged_into`'s
    # reason: perception re-writes the retired `anon:<pid>` row on every tick
    # that pid is in frame, and a column it cannot name is a column it cannot
    # clear. Found red by task 35 Part D's run of this file (`afd4700` did not
    # run it), fixed here rather than left red.
    assert rule.columns == frozenset({"kind", "label", "enrolled_by", "merged_into",
                                      "retired_reason"})
    assert rule.allowed_columns("person") == frozenset(
        {"kind", "label", "enrolled_by", "merged_into", "retired_reason",
         "face_person_id"})
    ENROLMENT.check(
        "set",
        {"table": "entities", "key": "id:ryan",
         "value": {"kind": "person", "label": "Ryan", "enrolled_by": "conversation",
                   "face_person_id": "p1"},
         "writer": "brain.tools.enrol_face"},
    )
    ENROLMENT.check(
        "set",
        {"table": "entities", "key": "anon:p1",
         "value": {"kind": "person", "label": None, "merged_into": "id:ryan"},
         "writer": "brain.tools.enrol_face"},
    )
    assert "merged_into" not in PERCEPTION.set_rules["entities"].allowed_columns("person")


@pytest.mark.parametrize(
    "table,key,value",
    [
        # The face bank is perception's, not the tool's.
        ("face_prototypes", "id:ryan#0", {"person_key": "id:ryan", "prototype_index": 0}),
        # The tool names a person; it does not move them or judge the camera.
        ("entities", "id:ryan", {"kind": "person", "confidence": 0.99}),
        # `face_person_id` became the enrolment's in task 34 Part C (it writes
        # the surviving row), so the column next door is now `last_seen`: the
        # tool names a person, it does not say when the camera saw them.
        ("entities", "id:ryan", {"kind": "person", "label": "Ryan",
                                 "last_seen": "2026-09-13T00:00:00.000Z"}),
        # ...and it does not name a chair.
        ("entities", "obj:kettle", {"kind": "object", "label": "kettle"}),
        ("state", "room_now", {"json": {}}),
    ],
)
def test_what_the_enrolment_kind_may_not_set(table, key, value):
    with pytest.raises(WriteRefused):
        ENROLMENT.check("set", {"table": table, "key": key, "value": value, "writer": "tool"})


def test_the_enrolment_kind_may_not_append_anything_at_all():
    """Its ledger row is the brain's own accounting, written in process."""
    for table in ("ledger", "embeddings", "turns"):
        with pytest.raises(WriteRefused):
            ENROLMENT.check("append", {"table": table, "value": {}, "writer": "tool"})


def test_perception_may_write_the_face_bank_and_a_pid_on_a_person():
    """The ceiling is above what task 32 Part A.2 will actually write."""
    PERCEPTION.check(
        "set",
        {"table": "face_prototypes", "key": "anon:15b0c1#3",
         "value": {"person_key": "anon:15b0c1", "prototype_index": 3,
                   "embedding": b"\x00" * 2048, "bucket": "1,0,2", "quality": 0.7,
                   "first_seen": "t", "last_seen": "t"},
         "writer": "perception.persons"},
    )
    PERCEPTION.check(
        "set",
        {"table": "entities", "key": "anon:15b0c1",
         "value": {"kind": "person", "confidence": 0.5, "source": "head",
                   "face_person_id": "15b0c1"},
         "writer": "perception.room"},
    )


def test_perception_may_not_write_enrolled_by_even_on_a_person():
    """The column records that a *person* decided this label. A camera cannot
    decide it, so the process holding the camera cannot claim it did."""
    with pytest.raises(WriteRefused) as refusal:
        PERCEPTION.check(
            "set",
            {"table": "entities", "key": "id:ryan",
             "value": {"kind": "person", "label": "Ryan", "enrolled_by": "conversation"},
             "writer": "perception.room"},
        )
    assert "enrolled_by" in str(refusal.value)


def test_perception_may_not_put_a_face_on_a_thing_that_is_not_a_person():
    """`face_person_id` is `kind_columns`, not `columns`: an object row with a
    pid on it is either a bug or an attempt to give a chair a face."""
    with pytest.raises(WriteRefused) as refusal:
        PERCEPTION.check(
            "set",
            {"table": "entities", "key": "obj:kettle",
             "value": {"kind": "object", "label": "kettle", "face_person_id": "15b0c1"},
             "writer": "perception.room"},
        )
    assert "face_person_id" in str(refusal.value)


@pytest.mark.parametrize(
    "value",
    [
        {"person_key": "p", "prototype_index": 0, "writer": "sneaky"},
        {"person_key": "p", "prototype_index": 0, "enrolled_by": "console"},
        {"person_key": "p", "prototype_index": 0, "label": "Ryan"},
    ],
)
def test_a_column_the_face_bank_rule_does_not_name_is_refused(value):
    """The column list is an allow-list, so a column a later migration adds is
    closed until someone widens the rule."""
    with pytest.raises(WriteRefused):
        PERCEPTION.check(
            "set", {"table": "face_prototypes", "key": "p#0", "value": value, "writer": "p"}
        )


def test_neither_kind_may_touch_a_table_it_does_not_own():
    """The refusal that matters most is still the one B.3.9 found."""
    for acl in (PERCEPTION, ENROLMENT):
        for table, key in (
            ("state", "mind.proposal.ritual"),
            ("knobs", "tts.volume"),
            ("jobs", "mind_deliver"),
            ("speaker_bindings", "spk-9"),
        ):
            if table in acl.set_rules and acl.set_rules[table].allows_key(key):
                continue  # perception's own `state` keys are tested above
            with pytest.raises(WriteRefused):
                acl.check("set", {"table": table, "key": key, "value": {}, "writer": "x"})


@pytest.mark.parametrize(
    "table,key,value",
    [
        ("state", "mind.proposal.ritual", {"json": {"text": "x"}}),
        ("state", "mind.pending_wake", {"json": {"observation": "x"}}),
        ("state", "mute", {"json": True}),
        ("state", "perceptionX.sneaky", {"json": {}}),  # a prefix is literal
        ("knobs", "tts.volume", {"value": 11}),
        ("speaker_bindings", "spk-9", {"name": "Guest"}),
        ("jobs", "mind_deliver", {"schedule": "* * * * *"}),
        ("entities", "e1", {"kind": "place", "label": "kitchen"}),
        ("entities", "e2", {"label": "no kind named"}),
    ],
)
def test_what_perception_may_not_set(table, key, value):
    with pytest.raises(WriteRefused):
        PERCEPTION.check("set", {"table": table, "key": key, "value": value, "writer": "p"})


@pytest.mark.parametrize("table", ["turns", "runs", "tool_calls"])
def test_perception_may_not_append_a_turn_or_a_run(table):
    """Appending `turns` would be turn injection by another name -- the fault
    B.3.9 rejected `chat.send` for, one table lower down."""
    with pytest.raises(WriteRefused):
        PERCEPTION.check("append", {"table": table, "value": {}, "writer": "perception"})


@pytest.mark.parametrize("method", ["get", "query"])
def test_reads_are_not_restricted(method):
    PERCEPTION.check(method, {"table": "turns", "key": "anything"})


def test_an_unknown_method_is_refused_rather_than_passed_through():
    """A fifth socket call is closed until someone writes its rule."""
    with pytest.raises(WriteRefused):
        PERCEPTION.check("set_speech_outcome", {"table": "turns"})


def test_a_prefix_rule_matches_literally_and_an_exact_rule_matches_whole_keys():
    rule = KeyRule(exact=frozenset({"room_now"}), prefixes=("perception.",))
    assert rule.allows_key("room_now")
    assert rule.allows_key("perception.anything.at.all")
    assert not rule.allows_key("room_now.extra")
    assert not rule.allows_key("perception")
    assert not rule.allows_key("mind.perception.x")


def test_a_server_built_with_no_acl_checks_nothing_and_says_so(store):
    """`acl=None` is the explicit opt-out; nothing in the brain passes it."""
    server = StoreServer(store, "/tmp/never-bound.sock", acl=None)
    assert server.acl is None
    assert StoreServer(store, "/tmp/never-bound.sock").acl is PERCEPTION


def test_a_second_client_kind_is_a_rule_table_and_not_a_framework():
    """The defence is a check: a new kind is one `ClientAcl` literal."""
    other = ClientAcl(
        kind="body",
        set_rules={"state": KeyRule(prefixes=("body.",))},
        append_tables=frozenset({"ledger"}),
    )
    other.check("set", {"table": "state", "key": "body.pose", "value": {}, "writer": "b"})
    with pytest.raises(WriteRefused):
        other.check("set", {"table": "state", "key": RITUAL_KEY, "value": {}, "writer": "b"})
