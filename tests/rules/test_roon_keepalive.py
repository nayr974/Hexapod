"""222: an empty frame is not a message, and the music link stays up.

`brain/integrations/roon.py`'s keepalive wrapper, driven against the INSTALLED
`roonapi` and `websocket-client` rather than against a hand-written idea of
them -- the 221 bargain, kept: a test that fakes the library is asserting our
idea of someone else's package.

**THE ARM THAT MATTERS MOST IS THE RECONNECT ONE.** The obvious fix -- wrap the
callback on the live socket after `connect()` -- is reachable and would have
passed a test and then evaporated in the field, because `_socket_watcher`
builds a NEW socket on a lost connection. A fix for a reconnect loop that is
undone by a reconnect is worse than none, so the seam is driven here.
"""

from __future__ import annotations

import inspect

import pytest
from brain.integrations import roon

#: PLAIN IMPORTS, NOT `pytest.importorskip`, AND THE WHOLE-TREE GATE IS WHY.
#: The first cut of this file opened with three column-0 `importorskip` calls,
#: which `tests/rules/test_module_level_skips.py` caught at once: a
#: module-level importorskip STOPS COLLECTION, so these 14 arms would have
#: been invisible to every `make test` total the day the import ever failed --
#: the fault that hid 34 cv2 tests from both boxes for the project's life.
#:
#: They are not optional here. `roonapi>=0.1.6` is a hard dependency of the
#: brain (`brain/pyproject.toml:32`) and `websocket-client` arrives with it,
#: so an ImportError at collection is the honest loud failure and the right
#: one: this file's whole subject is the installed library, and a run that
#: cannot import it has nothing to say rather than nothing to test.
from roonapi import roonapi as roonapi_mod
from roonapi import roonapisocket
from websocket import _app as websocket_app


@pytest.fixture
def restored():
    """The module attribute put back, whatever an arm does to it.

    This file REBINDS a name inside a third-party module. Left behind, it
    would leak into every later test in the process -- the process-wide
    singleton rule -- and the leak would look like the fix working.
    """
    before = roonapi_mod.RoonApiWebSocket
    try:
        yield before
    finally:
        roonapi_mod.RoonApiWebSocket = before


def _instance(cls):
    """An instance with no socket and no thread: `__init__` would dial out."""
    return cls.__new__(cls)


# --------------------------------------------------------- the upstream fault


def test_THE_SHIM_IS_STILL_THERE_AND_STILL_SUBSTITUTES_THE_SOCKET():
    """The premise, read in the installed package, not quoted from the brief.

    If upstream ever fixes this, this arm fails and the wrapper comes out --
    which is the point of pinning a premise you are working around rather than
    only the behaviour you added.
    """
    src = inspect.getsource(roonapisocket.RoonApiWebSocket.on_message)
    assert "if not message:" in src
    assert "message = w_socket" in src
    assert 'message.decode("utf-8")' in src


def test_THE_INSTALLED_SHIM_FAILS_ON_AN_EMPTY_FRAME_AND_ONLY_A_LOG_LINE_SAYS_SO(
        caplog):
    """The defect reproduced on the UNWRAPPED library, and its REAL shape.

    **IT DOES NOT PROPAGATE.** `on_message`'s own broad except
    (`roonapisocket.py:169-170`) catches the `AttributeError` and calls
    `LOGGER.exception`, so the caller sees a clean return and the only
    evidence is a log line -- the fail-open class, where a degradation's sole
    symptom is something no counter reads. That is why 3,120 of these ran for
    140 minutes without anything failing loudly.

    The first version of this arm asserted `pytest.raises` and was wrong; the
    library's own handler is between the raise and any caller.
    """
    raw = _instance(roonapisocket.RoonApiWebSocket)
    app = websocket_app.WebSocketApp("ws://127.0.0.1:9330/api")
    with caplog.at_level("ERROR", logger="roonapi"):
        assert raw.on_message(app, b"") is None, "it swallows, it does not raise"
    records = [r for r in caplog.records if r.levelname == "ERROR"]
    assert records, "the defect left no ERROR line at all"
    assert "Error while parsing message" in records[-1].getMessage()
    #: The cause, off the record's own exc_info, so the arm pins the
    #: substitution and not merely that something went wrong.
    exc = records[-1].exc_info[1]
    assert isinstance(exc, AttributeError)
    assert "decode" in str(exc) and "WebSocketApp" in str(exc)


def test_ON_MESSAGE_DOES_NOT_TEAR_THE_SOCKET_DOWN_WHICH_THE_BRIEF_ASSUMED():
    """STEP 0, A LINE THAT DOES NOT REPRODUCE. Recorded, not smoothed over.

    Brief 222 says "The exception is caught, the socket torn down, the client
    reconnects". The first clause is right and the second is not this code
    path: `on_message`'s except only logs, and `failed_state` -- the flag
    `RoonApi._socket_watcher` reconnects on -- is set in exactly one place,
    `run()` (`roonapisocket.py:52`), when `run_forever` RETURNS.

    So the 3,120 exceptions and the 3,187 socket losses are two counts whose
    link is unestablished, not one mechanism. The fix is unaffected (dropping
    the frame removes the exception either way), but a publish read must not
    report the socket losses as caused by it.
    """
    on_message_src = inspect.getsource(roonapisocket.RoonApiWebSocket.on_message)
    assert "failed_state" not in on_message_src, (
        "on_message now touches failed_state; the brief's causal chain may "
        "have become true and this arm's reasoning needs re-reading")
    whole = inspect.getsource(roonapisocket.RoonApiWebSocket)
    assert whole.count("self.failed_state = True") == 1
    run_src = inspect.getsource(roonapisocket.RoonApiWebSocket.run)
    assert "self.failed_state = True" in run_src
    assert "run_forever" in run_src


def test_WEBSOCKET_CLIENT_ALWAYS_PASSES_TWO_ARGUMENTS_SO_THE_SHIM_IS_DEAD_CODE():
    """Why the 0.49 shim cannot help on this version: `message` is never None.

    `_app.py` dispatches `self._callback(self.on_message, data)` and
    `_callback` calls `callback(self, *args)`. Read from the source so the
    claim moves with the installed package.
    """
    dispatch = inspect.getsource(websocket_app.WebSocketApp)
    assert "self._callback(self.on_message, data)" in dispatch
    cb = inspect.getsource(websocket_app.WebSocketApp._callback)
    assert "callback(self, *args)" in cb


# ------------------------------------------------------------- the wrapper


def test_AN_EMPTY_FRAME_IS_DROPPED_AND_THE_SOCKET_IS_NOT_TORN_DOWN(restored):
    """The fix: no exception, no return, nothing handed to the parser."""
    cls = roon.install_keepalive_fix()
    sock = _instance(cls)
    app = websocket_app.WebSocketApp("ws://127.0.0.1:9330/api")
    before = cls.empty_frames_dropped
    assert sock.on_message(app, b"") is None
    assert sock.on_message(app, "") is None
    assert sock.on_message(app, None) is None
    assert cls.empty_frames_dropped - before == 3


def test_A_REAL_PAYLOAD_GOES_TO_THE_LIBRARY_VERBATIM(restored):
    """The wrapper re-implements NOTHING: one line is wrong, one line changes.

    Driven by watching what the library's own `on_message` receives, because
    asserting that the wrapper "decodes correctly" would be asserting a second
    implementation of the parse we deliberately did not write.
    """
    cls = roon.install_keepalive_fix()
    base = cls.__mro__[1]
    seen: list = []
    original = base.on_message
    base.on_message = lambda self, w, m=None: seen.append(m)
    try:
        payload = b"MOO/1 COMPLETE Success\nRequest-Id: 7\n\n"
        _instance(cls).on_message(object(), payload)
    finally:
        base.on_message = original
    assert seen == [payload], "the payload was altered or never delegated"


def test_THE_COUNTER_IS_ON_THE_NAMED_CLASS_AND_NOT_ON_type_self(restored):
    """A subclass must not start its own count at zero.

    `type(self).empty_frames_dropped += 1` writes the attribute onto whatever
    class the instance really is, so the installed class would read 0 for ever
    while the drops happened. Found by driving the counter through a subclass
    rather than by reading the line, which is why the arm exists.
    """
    cls = roon.install_keepalive_fix()

    class Subclassed(cls):
        pass

    before = cls.empty_frames_dropped
    _instance(Subclassed).on_message(object(), b"")
    assert cls.empty_frames_dropped - before == 1, (
        "the drop was counted somewhere other than the installed class")


# ------------------------------------------- the seam, and why it is the class


def test_THE_LIBRARY_TAKES_NO_SOCKET_CLASS_SO_THE_SEAM_MUST_BE_THE_MODULE_NAME():
    """`RoonApi` has no injection point: the construction is hardcoded.

    This is step 0's finding, pinned. If upstream ever adds a parameter, this
    arm fails and the wrapper should become an argument instead of a rebind.
    """
    src = inspect.getsource(roonapi_mod.RoonApi._server_setup)
    assert "RoonApiWebSocket(ws_address)" in src, (
        "the construction moved; the rebind may no longer cover it")
    params = inspect.signature(roonapi_mod.RoonApi.__init__).parameters
    assert not {"socket", "socket_class", "websocket", "ws_class"} & set(params), (
        f"RoonApi now takes a socket parameter: {sorted(params)}")


def test_A_RECONNECT_BUILDS_A_NEW_SOCKET_WHICH_IS_WHY_AN_INSTANCE_FIX_FAILS():
    """THE REASON THE FIX IS ON THE CLASS. Read in the library's own source.

    `_socket_watcher` calls `_server_setup` again on a lost connection, and
    `_server_setup` constructs a fresh `RoonApiWebSocket` -- so a wrapper
    installed on `api._roonsocket._socket.on_message` is gone at the first
    reconnect, which is precisely the event 222 is about. The wrapper would
    have tested green and died in the field.
    """
    watcher = inspect.getsource(roonapi_mod.RoonApi._socket_watcher)
    assert "_server_setup" in watcher, (
        "the reconnect no longer rebuilds the socket; the class-level install "
        "may be heavier than it needs to be")
    setup = inspect.getsource(roonapi_mod.RoonApi._server_setup)
    assert "self._roonsocket = RoonApiWebSocket" in setup


def test_THE_REBIND_COVERS_EVERY_FUTURE_SOCKET_INCLUDING_A_RECONNECTS(restored):
    """What `_server_setup` would resolve, before and after the install."""
    base = restored
    assert roonapi_mod.RoonApiWebSocket is base
    cls = roon.install_keepalive_fix()
    assert roonapi_mod.RoonApiWebSocket is cls, (
        "the name `_server_setup` resolves was not rebound, so a reconnect "
        "would build an unwrapped socket")
    assert issubclass(cls, base)
    #: The second construction a reconnect would make, taken through the same
    #: name, is keepalive-safe too -- which is the whole claim.
    assert _instance(roonapi_mod.RoonApiWebSocket).on_message(object(), b"") is None


def test_THE_INSTALL_IS_IDEMPOTENT_AND_DOES_NOT_GROW_A_SUBCLASS_CHAIN(restored):
    """`connect()` may run many times; the class must not deepen each time."""
    base = restored
    first = roon.install_keepalive_fix()
    depth = first.__mro__.index(base)
    for _ in range(5):
        again = roon.install_keepalive_fix()
        assert again is first, "a second install wrapped the wrapper"
    assert first.__mro__.index(base) == depth == 1


def test_A_LIBRARY_WHOSE_SHAPE_CHANGED_IS_REFUSED_AND_NEVER_RAISES():
    """A music link is not worth a brain that will not start.

    Driven with a module that has no `RoonApiWebSocket`, which is what an
    upstream rename looks like from here.
    """

    class Empty:
        pass

    assert roon.install_keepalive_fix(Empty()) is None


def test_connect_INSTALLS_BEFORE_IT_CONSTRUCTS_THE_CLIENT():
    """Installing after would leave the FIRST connection unwrapped.

    A fix that only takes effect once the fault has already fired is not a
    fix. Asserted on the source order, because driving `connect` would dial a
    core this box does not have.
    """
    src = inspect.getsource(roon.RoonAdapter.connect)
    #: BRIEF 510: the client is built as `cls.__new__(cls)` and initialised on
    #: its own thread (`_construct`), so the construction's first token is
    #: the `__new__`, and the thread is started after it.
    assert src.index("install_keepalive_fix()") < src.index(".__new__("), (
        "the keepalive fix is installed after the client is built")
    assert src.index(".__new__(") < src.index("self._construct"), (
        "the client is initialised before the fix is installed")


def test_THE_MEASURED_VERSIONS_ARE_DECLARED_AND_STILL_WHAT_IS_INSTALLED():
    """The version range beside the wrapper, checked rather than asserted.

    A comment naming a version nobody re-reads is how the `v0.49` shim
    outlived its reason by a decade of releases. This arm is the re-reading.
    """
    import importlib.metadata as md

    assert md.version("websocket-client") == roon.ROON_WS_CLIENT_MEASURED
    assert md.version("roonapi") == roon.ROON_API_MEASURED
