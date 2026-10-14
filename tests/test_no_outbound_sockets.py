"""Task 97 D.3: the no-outbound-sockets guard, driven against sockets.

CLAUDE.md: "A check is seen to fail before it is trusted." A guard that has
never fired has not been tested, so this file is the guard's own receipt --
every branch of `tests/conftest.py`'s `_guard` is driven here by a REAL
`connect` call through the patched method, not by calling the predicate.

The guard already owes one of these to itself: for one run `_net_lock` was a
plain `threading.Lock` and `_guard` held it while calling `_served_here`,
which takes it too, so the very first outbound connection of the audit run
deadlocked the interpreter (fixed to an `RLock`, 2026-09-24).
"""

from __future__ import annotations

import os
import socket

import pytest

from tests.conftest import OutboundSocketBlocked, _bound_here

#: `HEXAPOD_TEST_NET_AUDIT=1` turns the guard into a recorder that blocks
#: nothing. Under it these tests would not only fail -- they would be the one
#: thing in the tree actually dialling 127.0.0.1:8000, which is the whole
#: point of not running them there.
pytestmark = pytest.mark.skipif(
    bool(os.environ.get("HEXAPOD_TEST_NET_AUDIT")),
    reason="the guard is in audit mode and refuses nothing",
)


def test_a_connection_to_a_port_nothing_here_serves_is_refused() -> None:
    """The defect this closes: an offline unit test dialling the engine's port."""
    with pytest.raises(OutboundSocketBlocked) as excinfo:
        socket.create_connection(("127.0.0.1", 8000), timeout=0.5)
    message = str(excinfo.value)
    # The two things the next person needs, and the reason the wording matters.
    assert "tests/test_no_outbound_sockets.py::" \
           "test_a_connection_to_a_port_nothing_here_serves_is_refused" in message
    assert "127.0.0.1:8000" in message
    assert "NET_ALLOWLIST" in message


def test_an_address_off_this_box_is_refused_as_well() -> None:
    with pytest.raises(OutboundSocketBlocked) as excinfo:
        socket.create_connection(("1.1.1.1", 443), timeout=0.5)
    assert "1.1.1.1:443" in str(excinfo.value)
    assert "not loopback" in str(excinfo.value)


def test_the_guard_is_not_an_exception_so_a_probe_cannot_swallow_it() -> None:
    """The reason `OutboundSocketBlocked` derives from `BaseException`.

    `Brain._prefix_cache_totals` -- the method whose probe opened loopback:8000
    on sixteen offline tests -- ends `except Exception: return None`, with the
    comment "a probe never costs a warm". Every gateway call has an
    `httpx.ConnectError` path of the same shape. A guard raised as an `OSError`
    would be caught by exactly the code it exists to catch, and the suite would
    go on reaching the engine while the guard reported nothing. This test is
    that probe, and it must NOT be able to swallow the guard.
    """

    def probe_shaped_like_the_real_one():
        try:
            socket.create_connection(("127.0.0.1", 8000), timeout=0.5)
        except Exception:  # noqa: BLE001 - deliberately the shipped shape
            return None
        return "connected"

    with pytest.raises(OutboundSocketBlocked):
        probe_shaped_like_the_real_one()


def test_a_unix_socket_is_not_touched(tmp_path) -> None:
    """Production's store socket is AF_UNIX (`BRAIN_STORE_SOCKET=.../store.sock`)
    and two test files drive real unix sockets. The guard checks AF_INET and
    AF_INET6 only.
    """
    path = str(tmp_path / "guard.sock")
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(path)
        server.listen(1)
        client.connect(path)          # not blocked, and not recorded
        assert client.getpeername() == path
    finally:
        client.close()
        server.close()


def test_a_socketpair_is_not_a_connect() -> None:
    """asyncio's selector loop builds its self-pipe with `socketpair()`.

    It is a socketpair(2) syscall and calls `connect` on nothing, so the guard
    cannot break an event loop. Asserted rather than assumed.
    """
    a, b = socket.socketpair()
    try:
        a.sendall(b"x")
        assert b.recv(1) == b"x"
    finally:
        a.close()
        b.close()


def test_a_bind_is_what_makes_an_address_ours() -> None:
    """The narrowing that makes an allowlist entry safe.

    The kernel refuses a bind on a port another process holds, so a successful
    bind is already the proof the guard wants: nothing else was there. An
    engine's port is therefore never `_bound_here`, whatever the allowlist
    says -- which is asserted here for the live engine's own default port.
    """
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    port = server.getsockname()[1]
    try:
        assert _bound_here("127.0.0.1", port) is True
        # Any loopback address with that port, not just the one bound: the
        # shell binds 127.0.0.1 and 127.0.0.2 as one surface.
        assert _bound_here("127.0.0.2", port) is True
        assert _bound_here("127.0.0.1", 8000) is False
        assert _bound_here("10.0.0.1", port) is False
    finally:
        server.close()


def test_an_allowlisted_test_reaches_its_own_server() -> None:
    """The allowlist path, driven. This nodeid is in `NET_ALLOWLIST`.

    It proves two things at once: an allowlisted test CAN talk to the server it
    started, and the entry is nodeid-granular -- every other test in this file
    is still blocked, as the tests above show.
    """
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    try:
        client = socket.create_connection(("127.0.0.1", port), timeout=2)
        client.close()
    finally:
        server.close()


def test_even_an_allowlisted_test_cannot_reach_the_engines_port() -> None:
    """The allowlist is not a blanket pass.

    This nodeid IS allowlisted, and 8000 is still refused, because nothing in
    this process is listening there. That is the whole point of the narrowing:
    a file that legitimately starts a local server does not thereby get to
    scrape a live vLLM.
    """
    with pytest.raises(OutboundSocketBlocked) as excinfo:
        socket.create_connection(("127.0.0.1", 8000), timeout=0.5)
    #: The label moved with 147 B.2: `DEFAULT_TIER_A_URL` no longer exists, so
    #: `_KNOWN_SERVICE_PORTS` names the env name that carries the address. The
    #: assertion is on the PORT and the name a reader would act on, not on the
    #: whole sentence, which is prose.
    assert "Port 8000 is BRAIN_TIER_A_URL" in str(excinfo.value)
