"""brain: the turn engine and everything that runs one turn.

REWRITE-PLAN.md section 4: turn engine, context, tools, scheduler, store,
voice gateway, integrations, nav bridge, console API.
"""

__version__ = "0.0.0"

#: The close code a stop by the unit puts on the wire (task 36 Part A.3).
#:
#: RFC 6455 1012, "service restart". It is uvicorn's, not ours: on
#: `Server.shutdown` the websocket protocol sends `close(1012)` and queues the
#: matching ASGI `websocket.disconnect` with the same code
#: (`uvicorn/protocols/websockets/websockets_sansio_impl.py:185-189`). Both of
#: the brain's sockets -- `/robot` to the Pi and `/v1/realtime` to the voice
#: client -- read it back off that message and log it, so the close frame the
#: peer received is readable from THIS process's log and does not have to be
#: asked of the peer.
#:
#: It lives here because the two servers and the test that asserts on them
#: must share ONE constant; `docs/results/34` and `docs/results/35` are both
#: about a reader and a writer that each spelled a key for themselves.
SERVICE_RESTART_CLOSE_CODE = 1012
