# 222: an empty frame is not a message, and the music link stays up

Box: gx10-2. Brief: `docs/tasks/222-an-empty-frame-is-not-a-message-and-the-music-link-stays-up.md`.
Serves `docs/architecture/personality.md` section 9 (the Roon tools) and
section 4.4 (music as an own activity). Audit row moved: 9.

## 1. Step 0: the premises, read in the installed package

Read 2026-10-19T02:2xZ on gx10-2, `.venv` holding **`roonapi` 0.1.6**,
**`websocket-client` 1.9.2**, `websockets` 17.1 (from
`importlib.metadata.version`, pinned by an arm so the numbers cannot rot).

### 1.1 The shim, quoted

`roonapi/roonapisocket.py:122-127`:

```python
    def on_message(self, w_socket, message=None):
        """Handle message callback."""
        if not message:
            message = w_socket  # compatability fix because of change in websocket-client v0.49
        try:
            message = message.decode("utf-8")
```

The brief cites `:122-126`; the decode is `:127`.

### 1.2 Why the shim is dead code on 1.9.2, and why empty frames alone die

`websocket/_app.py:498` dispatches `self._callback(self.on_message, data)`, and
`_callback` (`:682-685`) calls `callback(self, *args)`. **So `on_message`
always receives two arguments and `message` is never `None`** — the 0.49
one-argument form the shim was written for cannot occur. But `message` can be
FALSY: an empty frame is `b""`, `if not message` is true, the `WebSocketApp` is
substituted, and `.decode` raises.

Why only empty frames: `_app.py:496-497` decodes an `OPCODE_TEXT` frame to
`str` BEFORE the callback, and `str` has no `.decode` either — so if Roon sent
text, every frame would raise. gx10-1 measured 6,240 of 6,240 failures on the
`'WebSocketApp'` branch and 0 on the `'str'` branch, which says Roon sends
**binary** frames: `bytes` keep `.decode`, so a real payload works and only
`b""` does not. The brief's two branch counts are what establish this and they
are the reason the wrapper can be narrow.

### 1.3 THE CONSTRUCTOR TAKES NO SOCKET, SO THE SEAM IS THE MODULE ATTRIBUTE

The brief's step 0 asks "whether [the constructor] accepts a socket class or
instance (or exposes the callback)". **It accepts neither.**
`roonapi/roonapi.py:842`, inside `_server_setup`, is
`self._roonsocket = RoonApiWebSocket(ws_address)` — hardcoded, and
`RoonApi.__init__` has no socket parameter (asserted by an arm over its
signature).

The callback IS reachable on the live object: `WebSocketApp` stores it as a
plain attribute (`_app.py:149`) and reads it at dispatch (`:498`), so
`api._roonsocket._socket.on_message` can be replaced after `connect()`.

**AND THAT FIX WOULD HAVE BEEN WRONG, WHICH IS THE MOST IMPORTANT THING IN
THIS FILE.** `RoonApi._socket_watcher` (`roonapi.py:1003-1013`) calls
`_server_setup` AGAIN whenever `failed_state` is set, and `_server_setup`
constructs a **new** `RoonApiWebSocket` with a **new** `WebSocketApp`. An
instance-level wrapper is therefore gone at the first reconnect — the exact
event this brief exists to stop. It would have passed every test and
evaporated in the field, on the first night, silently.

So the seam is the name `_server_setup` resolves at call time.
`roonapi/roonapi.py:15` is `from .roonapisocket import RoonApiWebSocket`,
binding it in that module, so rebinding `roonapi.roonapi.RoonApiWebSocket`
covers the first connection and every reconnection after it.

### 1.4 A LINE OF THE BRIEF THAT DOES NOT REPRODUCE

The brief says: "The exception is caught, the socket torn down, the client
reconnects, and the next keepalive repeats it."

**The first clause is right and the second is not this code path.**
`on_message`'s own broad except (`roonapisocket.py:169-170`) catches the
`AttributeError` and calls `LOGGER.exception` — nothing else. It does not
touch the socket. `failed_state`, the flag `_socket_watcher` reconnects on, is
assigned `True` in exactly ONE place in the module, `run()`
(`roonapisocket.py:52`), when `run_forever` RETURNS.

So the 3,120 exceptions and the 3,187 socket losses are **two counts whose
causal link is unestablished**, not one mechanism observed end to end. A
plausible chain exists (roonapi drops the keepalive, never answers, the core
closes the connection) and is NOT asserted here, because nothing measured it.

Consequences, both small:

* the fix is unaffected — dropping the frame removes the exception whatever
  the downstream chain is;
* **step 3's publish read must not report a fall in socket losses as caused by
  the fix.** The brief already asks for the two counted separately, which is
  the right shape; this is a note against reading the pair as cause and
  effect.

Pinned by `test_ON_MESSAGE_DOES_NOT_TEAR_THE_SOCKET_DOWN_WHICH_THE_BRIEF_ASSUMED`,
which fails if upstream ever makes the brief's sentence true.

### 1.5 The defect is fail-open and its only symptom is a log line

`on_message` swallows and returns `None`, so no caller sees anything. 3,120 of
these ran for 140 minutes with nothing failing loudly. That is the fail-open
class, and it is why the wrapper carries a **counter**
(`KeepaliveSafeRoonSocket.empty_frames_dropped`) rather than only a repair: a
drop that is never counted is the same invisibility with a better outcome.

## 2. Step 1: the fix, at our boundary

`keepalive_safe_socket_class(base)` returns a subclass whose only override is
`on_message`: a falsy payload is **dropped** (counted, returns `None`), a real
payload is delegated to `super()` **verbatim**. The wrapper re-implements no
decode, no parse and no dispatch, because exactly one upstream line is wrong.

`install_keepalive_fix()` rebinds `roonapi.roonapi.RoonApiWebSocket` to that
subclass. It is:

* **idempotent by a marker** (`_hexapod_keepalive_safe`) and not by class
  name, so repeated `connect()` calls cannot grow a subclass chain one deep
  per call — asserted by an arm that installs six times and checks the MRO
  depth is still 1;
* **non-raising** — a library whose shape has changed is refused with one
  warning and `None`, because a music link is not worth a brain that will not
  start;
* **installed BEFORE `RoonApi` is constructed** in `RoonAdapter.connect`,
  because `RoonApi.__init__` reaches `_server_setup` on the way through and
  builds the first socket. Installing after would leave the first connection
  unwrapped until its first reconnect — a fix that only works once it has
  already failed.

The measured versions live beside the code as `ROON_WS_CLIENT_MEASURED` and
`ROON_API_MEASURED`, **with an arm that compares them to what is installed**.
A comment naming a version nobody re-reads is exactly how the `v0.49` shim
outlived its reason by a decade of releases; the arm is the re-reading.

### 2.1 A defect found by driving the counter rather than reading the line

The first cut incremented `type(self).empty_frames_dropped`. A probe through a
subclass showed the counter not moving: `type(self)` writes the attribute onto
whatever class the instance really is, so a subclass silently starts its own
count at zero and the installed class reads 0 for ever. Fixed to name the
class in the closure, and pinned by
`test_THE_COUNTER_IS_ON_THE_NAMED_CLASS_AND_NOT_ON_type_self`.

## 3. Step 3 (tests): 14 arms, all driving the INSTALLED library

`tests/rules/test_roon_keepalive.py`. The file takes no hand-written stand-in
for `roonapi` or `websocket-client`: every premise is read out of the
installed package with `inspect.getsource` or driven through the real classes,
so an upstream change breaks an arm instead of being silently assumed away.

Six arms are true of the library with or without 222 (the shim's presence, the
two-argument dispatch, the fail-open log, the missing causal link, the absent
constructor parameter, the reconnect rebuilding the socket). Eight need the
wrapper.

**The live defect is reproduced in-suite on every ordinary run**, by
`test_THE_INSTALLED_SHIM_FAILS_ON_AN_EMPTY_FRAME_AND_ONLY_A_LOG_LINE_SAYS_SO`,
which drives the unwrapped class and asserts the `AttributeError` off the log
record's own `exc_info`. That is stronger than a reverse-apply of the defect,
which is only exercised when somebody invokes the harness: the pre-fix code
here is a third-party package that is installed and stays installed.

The first version of that arm asserted `pytest.raises` and was wrong — the
library's own handler sits between the raise and any caller. Recorded because
the corrected arm is the one that discovered 1.4.

## 4. Reverse-apply: the arms are load-bearing

`bench/222/reverse_apply.py`, the NINTH hand copy of the harness task 199
would own. Against `origin/main`:

```
CONTROL   221's arms on the post-222 tree      46 passed
sanity    grep -c install_keepalive_fix        post-222 3 -> pre-222 0
wrapper arms   REPRODUCED                      8 failed
library arms   still green                     6 passed
221's arms     still green                     46 passed
restored bytes-equal True  diff-identical-to-before True
```

The three green rows are what make the red one mean something: the library
arms staying green with our file reverted proves they were reading the
installed package and not our wrapper, and 221's 46 staying green proves the
revert did not simply break the tree.

## 5. What is still owed, and to whom

* **Step 2, the round trip, is gx10-1's** and is not claimed here. One bench
  `roon_search` after the publish, with the transport frames in its own window
  counted FIRST: an `AttributeError` at `roonapisocket.py:127` inside the
  window means the read is UNMEASURED, never "221 is wrong".
* **Step 3's publish read is gx10-1's**: exceptions and socket losses per
  minute for the hour before and after, counted by line position with the
  before-control non-zero, and the 250x drop after the 02:28:57Z restart
  explained or recorded as unexplained with what was tried. Read with 1.4: the
  two counts are not cause and effect on anything measured so far.
* Not live until gx10-1's restart; this lands in the tree only.

## 6. gates222 RED, earned, and what it caught

The first receipt on this span was RED and the red was mine.

```
RECEIPT start 2026-10-19T02:51:52Z   tree 5289020a
GATE lint  exit 0
GATE test  exit 2   anchored-FAILED 1
  1 failed, 9404 passed, 14 skipped, 13 deselected, 1 xfailed in 554.08s
RECEIPT end  sum-of-exits 2 over 2 gates: lint 0 test 2
FAILED tests/rules/test_module_level_skips.py::test_THE_SET_OF_FILES_THAT_STOP_COLLECTION_IS_THE_DECLARED_SET
  AssertionError: undeclared: ['rules/test_roon_keepalive.py']
```

**THE NEW TEST FILE HAD JOINED THE CLASS OF FILES THAT HIDE THEMSELVES.** It
opened with three column-0 `pytest.importorskip` calls — `roonapi.roonapi`,
`roonapi.roonapisocket`, `websocket._app`. A module-level `importorskip` does
not collect, so on any run where the import failed, all 14 arms would have
vanished from the suite total with nothing in a `-q` log to say so: the exact
fault that kept 34 cv2 tests out of every `make test` either box has ever
quoted.

**The fix is NOT to add the file to the declared set.** `roonapi>=0.1.6` is a
hard dependency of the brain (`brain/pyproject.toml:32`) and
`websocket-client` arrives with it, so the import cannot legitimately fail;
`importorskip` was guarding against a condition that does not exist and
paying for the guard with invisibility. The three became plain imports, which
collect always and fail loudly at collection if the dependency ever goes —
the honest outcome for a file whose entire subject is the installed library.
Declaring it instead would have made a permanent hole to avoid a transient
error that cannot occur.

Two things worth keeping from it:

* **The gate did exactly its job**, and it is an equality rather than a
  containment for precisely this reason — `found == set(DECLARED)` catches a
  new file, where `<=` would have let it in silently. The choice made when
  that test was written is what caught this one.
* **A per-file run could never have seen it.** `pytest tests/rules/test_roon_keepalive.py`
  was green throughout, 14 passed, because the file imports fine on this box.
  Only the whole tree asks whether the file collects as part of a declared
  set. That is the third time in this project's record a defect has been
  invisible to the run its author would naturally do.

Re-receipted as **gates222b** after the fix; the red log is kept at
`~/bench-archive/222/gates222/` as the record of the attempt.
