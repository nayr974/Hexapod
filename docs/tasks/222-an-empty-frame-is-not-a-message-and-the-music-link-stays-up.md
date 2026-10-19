# 222: an empty frame is not a message, and the music link stays up

Box: **gx10-2** (brain code, after 221 lands). Author: the planning session,
2026-10-18 02:5xZ, on gx10-1's measurement of the Roon socket churn and gx10-2's
reading of brief 221 step 4, which ruled this outcome in advance ("if it continues
with no calls made, it is the library against this core and becomes its own
brief"). Serves **`docs/architecture/personality.md` section 9** (the Roon tools)
and **section 4.4** (music as an own activity), and section 14's rule. Third
person throughout.

## The fault, measured (gx10-1, 2026-10-18 02:3xZ, `brain.log` by line position)

`roonapi` 0.1.6's `roonapisocket.py:122-126` carries a shim written for
`websocket-client` 0.49:

```python
if not message:
    message = w_socket  # compatability fix because of change in websocket-client v0.49
try:
    message = message.decode("utf-8")
```

The live venv holds `websocket-client` 1.9.2 (and `websockets` 17.1). A frame with
a FALSY payload, which is what Roon's keepalives are, makes the shim substitute the
`WebSocketApp` object for the message, and `.decode` raises
`AttributeError: 'WebSocketApp' object has no attribute 'decode'`. The exception is
caught, the socket torn down, the client reconnects, and the next keepalive
repeats it. Between 00:09:10Z and 02:28:54Z: 31,618 roon-tagged lines, 3,120 such
exceptions (each logged twice, 6,240 frames) and 3,187 `Socket connection lost`,
about 22 and 23 a minute, against 0 in the previous day's rotated log; 6,240 of
6,240 are the `'WebSocketApp'` branch and 0 the `'str'` branch, so real payloads
decode and only empty frames kill the socket. In the 11.3 minutes after the
02:28:57Z restart: 1 and 1, on the minute, a 250x drop whose cause is NOT
established and is not claimed. The churn ran for 140 minutes with NO tool call
reaching a frame (221's `search_media` raised before any was sent), which is step
4's second branch.

What is NOT established: that a request and response complete between
keepalives. gx10-2's 221 arm proved the adapter's call shape against a generated
fake, not a round trip to the core (gx10-1's first sentence about it said otherwise
and was withdrawn); the only live evidence is the zero `'str'`-branch failures.

## Steps

0. **Re-read the premises in the installed package**: the shim's lines, the
   `RoonApi` constructor and whether it accepts a socket class or instance (or
   exposes the callback), the installed `websocket-client` version and what its
   `on_message` delivers for an empty frame (bytes, str, or the call shape the
   0.49 comment refers to), each quoted with its file and line.

1. **The fix at OUR boundary, a wrapper and not a pin.** Ruled by the planning
   session on gx10-2's three reasons: a `websocket-client` pin moves `uv.lock`,
   which is both boxes' venv, and pins the whole brain to a version for one
   library's comment; the wrapper is the fault fixed where we can test it. So:
   our own socket class (a subclass or a wrapped callback, whichever the
   constructor allows, from step 0) in which a falsy payload is DROPPED, never
   substituted, and a real payload is decoded as the library does; handed to
   `RoonApi` at `RoonAdapter.connect`. Beside it, in the code, the
   `websocket-client` version range the wrapper is known correct for and the
   upstream lines it replaces, with the date, so it does not become the next
   `v0.49` comment. Tests: an empty frame through the wrapper leaves the socket
   up with no exception and no teardown; a real frame decodes; by reverse-apply
   the installed shim raises `AttributeError` on the empty frame (the live defect
   reproduced). The generated-surface test from 221 covers the constructor's
   name too.

2. **A round trip is proven once, by gx10-1's hand, before the fix is called
   working.** One bench `roon_search` after the publish (221's owed read),
   with the frames in its window counted first: an `AttributeError` at
   `roonapisocket.py:127` in the window is the transport and the read is
   UNMEASURED; a search error naming a hierarchy or heading is 221's; a result
   with keys is both landed. Results 222 carries the three outcomes as a table
   with the one that occurred.

3. **The publish read** (gx10-1 takes the restart): exceptions and socket
   losses per minute in `brain.log` for the hour before and the hour after,
   counted by line position with the before-control non-zero (gx10-1's method:
   the boundary located by its own timestamped marker, never a field compare
   over lines that lack the field), and the 250x drop after the 02:28:57Z
   restart explained or recorded as unexplained with what was tried.

## Acceptance

Results 222 with step 0's quotes, step 1 landed with its reverse-apply red and the
version range written beside the wrapper, step 2's table, step 3's counts with the
queries, and the section 9 audit row annotated (the transport churn named and
closed) in the same push as the code. One receipt (LIGHT unless the span says
FULL), announced to gx10-1 with its tree and due time. Report once at done. Order
on gx10-2: 221, then 222, then 209's receipt on the union, then 207, 199, results
205's open section.

LANDED AND DONE 2026-10-19 03:15Z (gx10-2): on origin at f77061bc (no rebase, the receipted hash), gates222b LIGHT green on tree f26a1ed6 (03:03:38Z to 03:13:02Z, 2 gates 0, 9,405 passed plus 14 skipped). The fix is a subclass rebound at `roonapi.roonapi.RoonApiWebSocket` before `RoonApi` is constructed, because `roonapi.py:842` hardcodes the construction (neither of this brief's offered forms is allowed) and `_socket_watcher` rebuilds the socket on every lost connection, so an instance-level wrapper on `on_message` would have vanished at the first reconnect, the event the brief exists to stop. Premise corrected: the exception's catch is real but the TEARDOWN is not this code path (`on_message`'s except only logs, `:169-170`; `failed_state` is set only in `run()` at `:52`), so the 3,120 exceptions and 3,187 socket losses are two counts with no established causal link; step 3's publish read may not read a fall in losses as caused by the fix. The first receipt was red on three column-0 `importorskip` calls in the new test file (caught by `test_module_level_skips.py`; `roonapi` is a hard dependency, so the guard protected an impossible condition and paid in invisibility), and a `type(self).counter += 1` that would have read zero for ever on the installed class. 9's Roon row IN THE TREE, NOT YET LIVE; steps 2 and 3 are gx10-1's at the publish.
