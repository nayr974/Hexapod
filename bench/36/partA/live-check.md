# Task 36 Part A.3: the live check. WRITTEN, NOT RUN.

**Ryan runs this, not the worker.** Every command here stops or starts a
systemd unit, and a restart of the brain is a publish (CLAUDE.md). The worker
session that wrote it is forbidden from running any of it.

What it proves: **two stops in a row both end `inactive` inside the bound**,
the store opens clean afterwards, and the Pi's socket saw a close frame —
read from the brain's own log, not asked of the Pi.

Before anything: this is a publish. Announce it, and the step line names the
commit the tree sits on.

---

## 0. The pre-conditions, all four

```bash
cd /home/ryan/Repos/Hexapod
git status --porcelain                 # must be EMPTY under brain/ and tests/
git rev-parse --short HEAD             # the commit this publish puts in the robot
systemctl --user show brain -p ActiveState -p SubState -p MainPID -p NRestarts
systemd-analyze --user verify deploy/brain.service ; echo "verify rc=$?"
```

* `git status` not clean under `brain/` or `tests/` → **stop**. The unit runs
  `uv run brain` from this tree; whatever is on disk is what goes live.
* `ActiveState` must be `active`, `SubState` `running`.
* `verify` must print nothing and exit 0.

The installed copy is not this file — verified 2026-09-13 22:0XZ:
`systemctl --user show brain -p TimeoutStopUSec` said **`30s`**. Install it,
or the stop still waits 30 s and the measurement is of the old unit:

```bash
diff -u ~/.config/systemd/user/brain.service deploy/brain.service
# `make units-install` copies ALL SIX deploy/*.service. On this box that is
# safe and was checked: every other installed unit is byte-identical to the
# repo's right now --
for u in perception stt-nemo-speech tier-a-vllm tier-b-vllm tts-qwen3-vc; do
  diff -q deploy/$u.service ~/.config/systemd/user/$u.service; done
# ...and the sed it runs is a no-op here (CURDIR == UNIT_REPO_PATH ==
# /home/ryan/Repos/Hexapod). If any of those diffs is not silent, copy just
# the one unit instead:
#     cp deploy/brain.service ~/.config/systemd/user/ && systemctl --user daemon-reload
make units-install
systemctl --user show brain -p TimeoutStopUSec -p KillMode
```

* Must read `TimeoutStopUSec=10s` and `KillMode=control-group`.
  Anything else (`30s`, `control-group` absent) → **stop**: systemd is still
  running the old unit and the measurement would be of the old unit.

## 1. Mark the log, so the two stops are findable

```bash
date -u +%Y-%m-%dT%H:%M:%S.%3NZ | tee /tmp/a3-t0
tail -n 0 -F ~/.local/state/hexapod/log/brain.log > /tmp/a3-brain-tail.log &
echo $! > /tmp/a3-tail-pid                 # stop it by PID at the end, never by pattern
```

## 2. Stop number one, timed by systemd itself

```bash
time systemctl --user stop brain
systemctl --user show brain -p ActiveState -p SubState -p Result -p ExecMainStatus
journalctl --user -u brain --since "$(cat /tmp/a3-t0)" --no-pager | tail -20
```

**Pass:**
* `time` reports **under 10 s** real. On the box's own measurement of a
  throwaway brain the whole path costs 0.21–0.31 s
  (`bench/36/partA/sigterm-timings.txt`), so expect well under a second.
* `ActiveState=inactive`, `SubState=dead`, **`Result=success`**.
* `ExecMainStatus=143` — a clean uvicorn exit, cleared to success by the
  unit's `SuccessExitStatus=143`.
* The journal has **no** `State 'stop-sigterm' timed out`, **no**
  `Killing process ... with signal SIGKILL`, and **no**
  `Failed with result 'timeout'`.

**Failure, and what each one means:**
* `Result=timeout` plus the three `Killing process` lines → the shutdown path
  did not return inside 10 s. Read step 4's log lines: the ERROR line names
  the step it died on.
* `ActiveState=failed` with `Result=exit-code` and a status other than 143 →
  the teardown raised on the way out; the `brain: shutdown failed at step`
  line says where.
* `time` real ≥ 10 s → the bound was reached. Do **not** raise
  `TimeoutStopSec` to make it pass; the number it died on is the finding.

## 3. The store opens clean, with the unit down

```bash
sqlite3 ~/.local/share/hexapod/hexapod.db "PRAGMA integrity_check;"
sqlite3 ~/.local/share/hexapod/hexapod.db "PRAGMA journal_mode;"
sqlite3 ~/.local/share/hexapod/hexapod.db \
  "SELECT value FROM state WHERE key='schema_version';"
ls -la ~/.local/share/hexapod/hexapod.db*
ls -la /run/user/1000/hexapod/ 2>&1
```

**Pass:** `integrity_check` → `ok`; `journal_mode` → `wal`; the schema version
is the one the brain last logged (15 at 21:35:12Z). `hexapod.db-wal` may exist
and may be non-empty — WAL is normal, and a clean close usually leaves it
small. `/run/user/1000/hexapod/` is gone or empty: systemd removes
`RuntimeDirectory=` on stop, and `StoreServer.stop` unlinks the socket itself.

**Failure:** anything but `ok` from `integrity_check`. A `store.sock` file
still present with the unit down means `StoreServer.stop` did not reach its
unlink — read the shutdown line in step 4.

*(Read-only `sqlite3` on this file is explicitly allowed by the unit's header;
no `.mode` writes, no migrations.)*

## 4. The shutdown path's own account of itself

```bash
grep -n "Shutting down\|Waiting for application shutdown\|scheduler stopped\|brain stopped\|shutdown finished\|did not finish inside\|shutdown failed at step\|disconnected from session\|voice: socket closed" \
  ~/.local/state/hexapod/log/brain.log | tail -20
```

**Pass — this is the whole of A.3's evidence, and it is the brain's own log:**

```
INFO:     Shutting down
brain.body.server: robot <id> disconnected from session reachy (close 1012 service restart)
brain.gateway_voice.server: voice: socket closed on session reachy (close 1012 service restart)
INFO:     Waiting for application shutdown.
brain.scheduler: scheduler stopped
brain.app: brain stopped
brain.app: brain: shutdown finished in 0.0XX s (budget 3.0 s, last step 'stop')
INFO:     Application shutdown complete.
```

* **`(close 1012 service restart)` on the body line is the close frame.** It
  is not an inference about what the Pi received: uvicorn's websocket protocol
  writes the CLOSE frame to the socket and queues the matching ASGI
  `websocket.disconnect` with the same code in the same three statements
  (`uvicorn/protocols/websockets/websockets_sansio_impl.py:185-189`), and the
  handler logs the code off that message. 1012 is RFC 6455 "service restart".
* The voice line is the same, on `/v1/realtime`.
* `shutdown finished in` must be present **and** `did not finish inside its`
  must be absent.

**Failure:**
* `(close none)` on either line → the socket ended some other way than the
  unit's stop; say which and do not read it as A.3's close frame.
* the body line missing entirely → the Pi was not connected when the stop
  happened, so **A.3's close-frame half is untested, not passed**. Record it
  that way (CLAUDE.md: a rule that cannot be exercised is recorded as
  untested) and re-run when the Pi is up.
* `did not finish inside its N s budget; last step 'X'` → the path is still
  wedged; `X` names the step, and that is the next finding.

## 5. Start, and confirm it is the tree you named

```bash
systemctl --user start brain
systemctl --user show brain -p ActiveState -p SubState -p MainPID -p NRestarts
curl -sf http://127.0.0.1:18792/health | head -c 400 ; echo
```

**Pass:** `active`/`running`, `NRestarts=0`, `/health` 200.

## 6. Stop number two — the point of the exercise

A path that works once and not twice is the failure this part exists to
catch, so do it again from a running brain, with perception still up (it is
perception's store-socket connection that caused the original hang, and it
must be connected for the second stop to mean anything):

```bash
systemctl --user is-active perception          # must say "active"
ss -x | grep hexapod/store.sock                # must show an ESTAB pair
time systemctl --user stop brain
systemctl --user show brain -p ActiveState -p SubState -p Result -p ExecMainStatus
sqlite3 ~/.local/share/hexapod/hexapod.db "PRAGMA integrity_check;"
systemctl --user start brain
systemctl --user show brain -p ActiveState -p SubState -p MainPID -p NRestarts
```

**Pass:** the same as steps 2 and 3, and `NRestarts=0` again.

**This is the assertion that would have failed before the fix**: with
perception connected the first stop hung for the full 30 s and was killed. If
`ss -x` shows no ESTAB pair, the check is weaker than it looks — say so rather
than counting it.

## 7. Tidy up

```bash
kill "$(cat /tmp/a3-tail-pid)"     # by PID; never pkill -f
rm -f /tmp/a3-tail-pid /tmp/a3-t0
journalctl --user -u brain --since "$(date -u -d '20 min ago' +%Y-%m-%d\ %H:%M:%S)" \
  --no-pager > bench/36/partA/live-stop-journal.txt
```

## What to record in results 36

Per stop: the `time` real, `ActiveState`, `SubState`, `Result`,
`ExecMainStatus`, the `shutdown finished in` line, the two close-frame lines,
and `PRAGMA integrity_check`. Each with the command beside it. A stop where
the Pi was not connected is recorded with its close-frame half marked
**untested**, not passed.
