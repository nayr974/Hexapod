"""The hand-rolled journald writer: the datagram, and the fall back.

The datagram is parsed back off a REAL `AF_UNIX` `SOCK_DGRAM` socket rather
than asserted against the bytes the writer produced, because the failure this
guards against is silent: journald drops a malformed entry and logs nothing
about it, so a wrong length prefix would look exactly like "the app said
nothing" -- which is the fault Pi-side item 8 already is.
"""

from __future__ import annotations

import io
import logging
import os
import socket
import struct

import pytest
from body.shell import journal


def parse_entry(payload: bytes) -> dict[str, bytes]:
    """The other half of the protocol, written independently of the encoder."""
    fields: dict[str, bytes] = {}
    i = 0
    while i < len(payload):
        nl = payload.index(b"\n", i)
        line = payload[i:nl]
        if b"=" in line:
            key, _, value = line.partition(b"=")
            fields[key.decode()] = value
            i = nl + 1
            continue
        key = line.decode()
        size = struct.unpack("<Q", payload[nl + 1 : nl + 9])[0]
        start = nl + 9
        fields[key] = payload[start : start + size]
        i = start + size + 1
    return fields


@pytest.fixture
def journal_socket(tmp_path):
    path = str(tmp_path / "socket")
    server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    server.bind(path)
    server.settimeout(2.0)
    yield path, server
    server.close()


def test_a_simple_entry_arrives_with_the_identity_stdout_could_not_give_it(journal_socket):
    path, server = journal_socket
    writer = journal.JournalWriter("hexapod-body", socket_path=path)
    assert writer.degraded is False
    assert writer.send("shell up", 6, BODY_TEST="1") is True

    fields = parse_entry(server.recv(65536))
    assert fields["MESSAGE"] == b"shell up"
    assert fields["PRIORITY"] == b"6"
    assert fields["SYSLOG_IDENTIFIER"] == b"hexapod-body"
    assert fields["BODY_TEST"] == b"1"
    writer.close()


def test_a_multiline_value_uses_the_binary_form(journal_socket):
    """A traceback is the reason this branch exists."""
    path, server = journal_socket
    writer = journal.JournalWriter("hexapod-body", socket_path=path)
    message = "Traceback (most recent call last):\n  File 'x', line 1\nValueError: no"
    writer.send(message, 3)
    fields = parse_entry(server.recv(65536))
    assert fields["MESSAGE"].decode() == message
    assert fields["MESSAGE"].count(b"\n") == 2
    writer.close()


def test_the_binary_form_is_what_is_actually_on_the_wire(journal_socket):
    """Seen to fail the other way: the `KEY=value` form cannot carry a newline.

    If the encoder ever "simplified" to `KEY=value` for everything, this is
    the assertion that goes red, because the datagram would then have a bare
    newline inside a value and `parse_entry` would read the tail as a field.
    """
    path, server = journal_socket
    writer = journal.JournalWriter("hexapod-body", socket_path=path)
    writer.send("one\ntwo", 6)
    raw = server.recv(65536)
    assert b"MESSAGE\n" in raw
    assert struct.pack("<Q", len("one\ntwo")) in raw
    assert b"MESSAGE=one" not in raw
    writer.close()


def test_a_long_message_is_truncated_not_dropped(journal_socket):
    path, server = journal_socket
    writer = journal.JournalWriter("hexapod-body", socket_path=path, max_message_bytes=64)
    writer.send("x" * 500, 6)
    fields = parse_entry(server.recv(65536))
    assert len(fields["MESSAGE"]) == 64
    assert fields["MESSAGE"].endswith(journal.TRUNCATION_MARK)
    writer.close()


def test_a_reserved_field_name_is_refused_by_the_encoder() -> None:
    """journald drops a whole entry that sets a trusted `_` field."""
    with pytest.raises(ValueError):
        journal.encode_field("_PID", "1")
    with pytest.raises(ValueError):
        journal.encode_field("3BAD", "1")
    assert journal.encode_field("MESSAGE", "ok") == b"MESSAGE=ok\n"


def test_a_bad_extra_field_costs_the_field_and_not_the_line(journal_socket):
    path, server = journal_socket
    writer = journal.JournalWriter("hexapod-body", socket_path=path)
    assert writer.send("still logged", 6, _PID="1") is True
    fields = parse_entry(server.recv(65536))
    assert fields["MESSAGE"] == b"still logged"
    assert "_PID" not in fields
    writer.close()


def test_it_degrades_to_stdout_when_the_socket_is_missing(tmp_path):
    """The path gx10-1 itself takes, and the Pi takes if journald goes away."""
    stream = io.StringIO()
    writer = journal.JournalWriter(
        "hexapod-body", socket_path=str(tmp_path / "nope"), stream=stream
    )
    assert writer.degraded is True
    assert "journald unavailable" in stream.getvalue()
    assert writer.send("shell up", 6) is False
    assert "hexapod-body: shell up" in stream.getvalue()
    assert writer.fell_back == 1


def test_it_degrades_when_the_socket_dies_under_it(journal_socket, tmp_path):
    """Latched: a robot that lost journald does not retry it per line."""
    path, server = journal_socket
    stream = io.StringIO()
    writer = journal.JournalWriter("hexapod-body", socket_path=path, stream=stream)
    assert writer.send("before", 6) is True
    server.close()
    os.unlink(path)
    # The first send after the peer is gone gets ECONNREFUSED and latches.
    for _ in range(3):
        writer.send("after", 6)
    assert writer.degraded is True
    assert writer.sent == 1
    assert writer.fell_back == 3
    assert "hexapod-body: after" in stream.getvalue()


def test_both_directions_are_distinguishable(journal_socket):
    """A check is seen to fail before it is trusted, in both directions.

    With a socket: nothing on stdout. Without: everything on stdout. If the
    writer ever wrote to both, the daemon would re-emit every line under its
    own identity as well (results 37 B.1.2) and the journal would carry each
    line twice under two identities.
    """
    path, server = journal_socket
    stream = io.StringIO()
    writer = journal.JournalWriter("hexapod-body", socket_path=path, stream=stream)
    writer.send("to journald", 6)
    server.recv(65536)
    assert stream.getvalue() == ""
    writer.close()


def test_the_logging_handler_carries_code_location_and_level(journal_socket):
    path, server = journal_socket
    logger = logging.getLogger("body.test.journal")
    logger.propagate = False
    writer = journal.install("hexapod-body", socket_path=path, logger=logger)
    logger.warning("careful")
    fields = parse_entry(server.recv(65536))
    assert fields["MESSAGE"] == b"body.test.journal: careful"
    assert fields["PRIORITY"] == b"4"
    assert fields["BODY_LEVEL"] == b"WARNING"
    assert fields["CODE_FILE"].decode().endswith("test_shell_journal.py")
    assert int(fields["CODE_LINE"]) > 0
    assert fields["LOGGER"] == b"body.test.journal"
    writer.close()
    logger.handlers.clear()
