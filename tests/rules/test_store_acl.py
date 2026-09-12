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
from brain.store import PERCEPTION, Store, StoreClient, StoreServer, WriteRefused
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
    """(table, key-prefix) per client kind, as `docs/contracts/store.md` says."""
    assert PERCEPTION.kind == "perception"
    assert set(PERCEPTION.set_rules) == {"state", "entities"}
    assert PERCEPTION.set_rules["state"].exact == frozenset({"room_now"})
    assert PERCEPTION.set_rules["state"].prefixes == ("perception.",)
    assert PERCEPTION.set_rules["entities"].kinds == frozenset({"person", "object"})
    assert PERCEPTION.append_tables == frozenset({"ledger", "embeddings"})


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
