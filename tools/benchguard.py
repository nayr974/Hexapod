"""benchguard: the ONE guard every bench that touches a live unit runs under.

WHY. 2026-12-04 01:22Z: bench/747/proof.py passed its start check (his last
voice turn 796 s old), then Ryan spoke while it ran, and two of his replies
waited 2.5 s and 4.8 s on the TTS server's lock behind the bench's requests.
A check at the start only is not enough. Decision 216: his voice turn cancels
anything that delays it -- a bench included.

WHAT IT DOES.
  1. START. Reads his last voice turn as it is now, on gx10-1's clock in the
     same read, from the store opened `?mode=ro`:
         LAST_TURN_SQL (below)
     and REFUSES (exit nonzero, nothing sent) if it is under QUIET_S old, or
     if it cannot be read.
  2. WATCH. One ssh process to gx10-1 for the whole run (on gx10-1 itself, or
     with BENCHGUARD_LOCAL=1, the same script as a local child), printing one JSON
     snapshot a second. Each snapshot carries the brain's speech-onset state
     file (`brain/speech_onset.py`: `$XDG_RUNTIME_DIR/hexapod/speech-onset.json`,
     rewritten by `OnsetWriter.note_onset` at the VAD's `speech_start`, its
     `first_voiced_wall` and `session_id`) and the newest of his user turns
     above the start's (`ts >` the last one seen: a range on the `turns_ts`
     index). The onset file is the EARLIEST signal that exists -- it is written
     at his first voiced frame, before STT, the commit or any turn row -- and the
     cheapest (a tmpfs read). The turn row is the second signal and covers web
     turns, which have no VAD.
  3. STOP. At his first onset on session `reachy` (or a new user voice/web
     turn) after the start, the guard shuts down every socket the bench has
     open through it (in-flight requests end at once) and refuses every later
     request. The bench exits nonzero with "stopped at his onset <ts>" via
     `Stopped` (a SystemExit, so a bench's `except Exception` cannot swallow
     it and a worker thread ends quietly). A stopped phase writes no result:
     a bench calls `check()` before it writes. A stopped bench is rerun, never
     resumed mid-phase. A watch that ends or dies stops the bench too.

USE (stdlib only, so a bench run under `python3 -I` loads it by path):

    sys.path.insert(0, os.path.join(REPO, "tools"))
    import benchguard
    g = benchguard.start()                 # REFUSED here, or the watch runs
    with g.urlopen(req, timeout=120) as r: # every request to a live unit
        ...
    g.check()                              # before writing a result
    g.close()

Benches wired: bench/747/proof.py, bench/748/voice748.py (before/after),
tools/bakeoff.py (787: every live arm; it resumes after a stop, item by item).
A bench that runs ON gx10-1 from ssh stdin cannot import this module by path;
its launcher prepends `preamble()` (this module's DB_URI, LAST_TURN_SQL and
QUIET_S as source) to the script it sends, so the query has one copy here:
bench/774/run.py -> bench/774/bench_interruptible.py.
`tests/test_benchguard.py` holds the guard and that list.
"""
from __future__ import annotations

import atexit
import datetime as dt
import http.client
import json
import os
import socket
import subprocess
import threading
import urllib.request

QUIET_S = 600
HOST = "ryan@192.168.88.1"
DB_PATH = "/home/ryan/.local/share/hexapod/hexapod.db"
DB_URI = f"file:{DB_PATH}?mode=ro"
SESSION = "reachy"
LAST_TURN_SQL = ("select max(ts) from turns where session_id='reachy' and role='user' "
                 "and source in ('voice','web')")
#: The watch's turn read: the same population, only rows above the last seen.
NEWER_TURN_SQL = LAST_TURN_SQL + " and ts > ?"
POLL_S = 1.0
#: The remote loop's own bound: an orphaned watch ends by itself.
WATCH_MAX_S = 6 * 3600

#: Run on gx10-1 as `python3 -u -`. Read-only: the store by `?mode=ro`, the
#: onset file by open(). Prints one snapshot a second until its pipe closes.
REMOTE = r"""
import json, os, sqlite3, time
DB_URI = @DB@
LAST = @LAST@
NEWER = @NEWER@
ONSET = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/run/user/" + str(os.getuid()),
                     "hexapod", "speech-onset.json")
c = sqlite3.connect(DB_URI, uri=True)
seen = None
while True:
    snap = {}
    try:
        if seen is None:
            seen = c.execute(LAST).fetchone()[0]
        else:
            newer = c.execute(NEWER, (seen,)).fetchone()[0]
            if newer:
                seen = newer
        snap["last_turn"] = seen
    except Exception as e:
        snap["last_turn"] = seen
        snap["err"] = ("store: " + str(e))[:200]
    try:
        with open(ONSET) as f:
            o = json.load(f)
        snap["onset_wall"] = o.get("first_voiced_wall")
        snap["onset_session"] = o.get("session_id")
    except FileNotFoundError:
        snap["onset_wall"] = None
        snap["onset_missing"] = True
    except Exception as e:
        snap["onset_wall"] = None
        snap["err"] = ("onset: " + str(e))[:200]
    snap["now"] = time.time()
    print(json.dumps(snap), flush=True)
    time.sleep(@POLL@)
"""
for _k, _v in {"@DB@": DB_URI, "@LAST@": LAST_TURN_SQL, "@NEWER@": NEWER_TURN_SQL,
               "@POLL@": POLL_S}.items():
    REMOTE = REMOTE.replace(_k, repr(_v))


class Stopped(SystemExit):
    """His onset (or a lost watch) stopped the bench. Exits nonzero with its text."""


def utc(epoch: float) -> str:
    return (dt.datetime.fromtimestamp(epoch, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _parse_ts(ts: str) -> float:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


class _PipeSource:
    """The watch over one child running `REMOTE` from its stdin: yields its snapshots."""

    def __init__(self, argv: list[str]):
        self.proc = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True)
        self.proc.stdin.write(REMOTE)
        self.proc.stdin.close()

    def __iter__(self):
        for raw in self.proc.stdout:
            line = raw.strip()
            if line.startswith("{"):
                yield json.loads(line)

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()  # our own child, by its handle
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class SshSource(_PipeSource):
    """The watch over one ssh process to gx10-1."""

    def __init__(self, host: str = HOST):
        super().__init__(["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=5", host,
                          f"timeout {WATCH_MAX_S} python3 -u -"])


class LocalSource(_PipeSource):
    """BRIEF 968: the same `REMOTE` watch as a local child, for a bench that runs ON
    gx10-1 (it cannot ssh to itself: "Host key verification failed"; 12-12 04:39Z
    tools/catch_up_947a_joins.py ran under a launcher patching this in)."""

    def __init__(self):
        super().__init__(["timeout", str(WATCH_MAX_S), "python3", "-u", "-"])


#: `BENCHGUARD_LOCAL=1` asks for the local watch on any host.
LOCAL_ENV = "BENCHGUARD_LOCAL"


def is_local() -> bool:
    """Is this host gx10-1 (the store is a local file here) or the local watch asked
    for? No ssh: gx10-2 has no store at DB_PATH, gx10-1 does."""
    return os.environ.get(LOCAL_ENV) == "1" or os.path.exists(DB_PATH)


def default_source():
    return LocalSource() if is_local() else SshSource()


class Guard:
    def __init__(self, source, first: dict, it):
        self.source = source
        self._it = it
        self.start_now = float(first["now"])
        self.last_turn = first.get("last_turn")
        self.age_s = (self.start_now - _parse_ts(self.last_turn)) if self.last_turn else None
        self.stopped: str | None = None
        self._stopped_evt = threading.Event()
        self._lock = threading.Lock()
        self._socks: set[socket.socket] = set()
        self._closing = False
        self._thread = threading.Thread(target=self._watch, name="benchguard", daemon=True)
        self._thread.start()

    # ---- the watch ------------------------------------------------------

    def _onset_in(self, snap: dict) -> str | None:
        wall = snap.get("onset_wall")
        if wall is not None and float(wall) > self.start_now \
                and snap.get("onset_session") in (SESSION, None):
            return utc(float(wall))
        turn = snap.get("last_turn")
        if turn and (self.last_turn is None or turn > self.last_turn):
            return turn
        return None

    def _watch(self) -> None:
        try:
            for snap in self._it:
                if snap is None:
                    break
                ts = self._onset_in(snap)
                if ts:
                    self.stop(f"stopped at his onset {ts}; the bench's requests were cancelled "
                              f"and no result was written; rerun the phase")
                    return
        except Exception as e:  # noqa: BLE001 - any watch failure stops the bench
            if not self._closing:
                self.stop(f"stopped: his onset watch failed ({type(e).__name__}: {e}); rerun")
            return
        if not self._closing:
            self.stop("stopped: his onset watch was lost; rerun the phase")

    def stop(self, why: str) -> None:
        with self._lock:
            if self.stopped is None:
                self.stopped = why
            socks, self._socks = list(self._socks), set()
        for s in socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._stopped_evt.set()

    def wait_stopped(self, timeout: float) -> bool:
        return self._stopped_evt.wait(timeout)

    def check(self) -> None:
        """Raise `Stopped` if his onset has come. Call before every write."""
        if self.stopped is not None:
            raise Stopped(self.stopped)

    # ---- the bench's requests -------------------------------------------

    def _register(self, sock: socket.socket) -> None:
        with self._lock:
            if self.stopped is None:
                self._socks.add(sock)
                return
        sock.close()
        raise Stopped(self.stopped)

    def _forget(self, sock) -> None:
        with self._lock:
            self._socks.discard(sock)

    def urlopen(self, req, timeout: float):
        """`urllib.request.urlopen` whose socket the guard can shut at his onset."""
        self.check()
        guard = self

        class Conn(http.client.HTTPConnection):
            def connect(self):
                super().connect()
                guard._register(self.sock)

        class Handler(urllib.request.HTTPHandler):
            def http_open(self, r):
                return self.do_open(Conn, r)

        opener = urllib.request.build_opener(Handler)
        try:
            resp = opener.open(req, timeout=timeout)
        except Stopped:
            raise
        except BaseException:
            self.check()
            raise
        return _Response(self, resp)

    def close(self) -> None:
        self._closing = True
        try:
            self.source.close()
        except Exception:  # noqa: BLE001
            pass


class _Response:
    """The response, read through the guard: a read after his onset raises."""

    def __init__(self, guard: Guard, resp):
        self._g, self._r = guard, resp
        try:
            self._sock = resp.fp.raw._sock
        except AttributeError:
            self._sock = None

    def read(self, *a):
        self._g.check()
        try:
            b = self._r.read(*a)
        except Stopped:
            raise
        except BaseException:
            self._g.check()
            raise
        self._g.check()
        return b

    def __iter__(self):
        while True:
            line = self.readline()
            if not line:
                return
            yield line

    def readline(self, *a):
        self._g.check()
        try:
            line = self._r.readline(*a)
        except BaseException:
            self._g.check()
            raise
        self._g.check()
        return line

    def close(self):
        if self._sock is not None:
            self._g._forget(self._sock)
        self._r.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def __getattr__(self, name):
        return getattr(self._r, name)


def start(source=None, quiet_s: float = QUIET_S) -> Guard:
    """The start check, then the watch. Exits "REFUSED: ..." before anything is sent."""
    src = source if source is not None else default_source()
    it = iter(src)
    try:
        first = next(it, None)
    except Exception as e:  # noqa: BLE001
        first = None
        err = f"{type(e).__name__}: {e}"
    else:
        err = (first or {}).get("err") if first else "the watch printed nothing"
    if not first or not first.get("last_turn"):
        _close(src)
        raise SystemExit(f"REFUSED: his last voice turn could not be read ({err}); "
                         f"nothing was sent")
    age = float(first["now"]) - _parse_ts(first["last_turn"])
    print(f"his last voice turn {first['last_turn']} ({age:.0f} s ago, gx10-1's clock)",
          flush=True)
    if first.get("onset_missing"):
        print("benchguard: the brain's speech-onset file is absent; watching his turn rows only",
              flush=True)
    if age < quiet_s:
        _close(src)
        raise SystemExit(f"REFUSED: his last voice turn is {age:.0f} s old (< {quiet_s:.0f} s); "
                         f"nothing was sent")
    g = Guard(src, first, it)
    atexit.register(g.close)
    return g


def preamble() -> str:
    """The start check's constants as Python source, for a bench run on gx10-1 from
    ssh stdin: its launcher prepends this, so the script carries no copy of its own."""
    return (f"DB_URI = {DB_URI!r}\nLAST_TURN_SQL = {LAST_TURN_SQL!r}\n"
            f"QUIET_S = {float(QUIET_S)!r}\n")


def _close(src) -> None:
    try:
        src.close()
    except Exception:  # noqa: BLE001
        pass
