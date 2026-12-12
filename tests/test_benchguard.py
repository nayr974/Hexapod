"""benchguard: his voice turn stops any bench that would delay it (decision 216).

2026-12-04 01:22Z: bench/747/proof.py passed its start check (his last voice
turn 796 s old), then Ryan spoke while it ran and two of his replies waited
2.5 s and 4.8 s on the TTS server's lock behind the bench's requests. These
tests hold the one helper (`tools/benchguard.py`) to: refuse under 600 s at the
start, stop the bench's own requests (in flight and to come) at his onset with
"stopped at his onset <ts>", write no result for a stopped phase, and be the
ONE copy every live bench uses.

Doubles only: the watch is a scripted source, the "live unit" is an HTTP
server this test binds on 127.0.0.1 that holds each request as the TTS lock
would. Nothing here reaches gx10-1 or a live unit.
"""
from __future__ import annotations

import ast
import datetime as dt
import http.server
import importlib.util
import pathlib
import queue
import sys
import threading
import time
import urllib.request

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import benchguard  # noqa: E402

#: Every bench that sends to a live unit and so carries the guard.
GUARDED_BENCHES = ("bench/747/proof.py", "bench/748/voice748.py", "tools/bakeoff.py")


@pytest.fixture(autouse=True)
def _no_ssh(monkeypatch):
    """No test here reaches gx10-1: an ssh from any code under test is an error."""
    import subprocess

    real_run, real_popen = subprocess.run, subprocess.Popen

    def refuse(argv):
        first = argv[0] if isinstance(argv, (list, tuple)) else str(argv).split()[0]
        if "ssh" in str(first):
            raise AssertionError(f"a test tried to ssh: {argv!r}")

    def run(argv, *a, **k):
        refuse(argv)
        return real_run(argv, *a, **k)

    def popen(argv, *a, **k):
        refuse(argv)
        return real_popen(argv, *a, **k)

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "Popen", popen)


def _iso(epoch: float) -> str:
    return (dt.datetime.fromtimestamp(epoch, dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


class ScriptedSource:
    """The watch's double: snapshots handed over one at a time by the test."""

    def __init__(self, first: dict):
        self.q: queue.Queue = queue.Queue()
        self.q.put(first)
        self.closed = False

    def push(self, snap: dict) -> None:
        self.q.put(snap)

    def __iter__(self):
        while True:
            item = self.q.get()
            if item is None:
                return
            yield item

    def close(self) -> None:
        self.closed = True
        self.q.put(None)


def _quiet_snapshot(now: float, age_s: float = 900.0) -> dict:
    return {"now": now, "last_turn": _iso(now - age_s), "onset_wall": now - age_s - 5,
            "onset_session": "reachy"}


class _HeldServer:
    """An HTTP server that holds every POST until released, as the TTS lock does."""

    def __init__(self):
        self.received = 0
        self.release = threading.Event()
        owner = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                n = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(n)
                owner.received += 1
                owner.release.wait(10)
                body = b"\x01\x02" * 1000
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.release.set()
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def held():
    s = _HeldServer()
    yield s
    s.close()


def _post(url: str) -> urllib.request.Request:
    return urllib.request.Request(f"{url}/v1/audio/speech", data=b"{}",
                                  headers={"Content-Type": "application/json"})


# ---- (1) the start check -------------------------------------------------


def test_the_start_check_refuses_a_turn_under_600_s_old():
    now = time.time()
    src = ScriptedSource(_quiet_snapshot(now, age_s=300.0))
    with pytest.raises(SystemExit) as e:
        benchguard.start(source=src)
    assert "REFUSED" in str(e.value.code)
    assert "300 s old" in str(e.value.code)
    assert src.closed


def test_the_start_check_passes_a_turn_600_s_old_or_more():
    now = time.time()
    src = ScriptedSource(_quiet_snapshot(now, age_s=601.0))
    g = benchguard.start(source=src)
    try:
        assert g.last_turn == _iso(now - 601.0)
        assert g.age_s == pytest.approx(601.0, abs=0.01)
    finally:
        g.close()


def test_the_start_check_refuses_when_his_last_turn_cannot_be_read():
    src = ScriptedSource({"now": time.time(), "last_turn": None, "err": "no store"})
    with pytest.raises(SystemExit) as e:
        benchguard.start(source=src)
    assert "REFUSED" in str(e.value.code)


def test_the_query_is_the_briefs_and_opens_the_store_read_only():
    q = benchguard.LAST_TURN_SQL
    assert "max(ts)" in q and "from turns" in q
    assert "session_id='reachy'" in q and "role='user'" in q
    assert "source in ('voice','web')" in q
    assert "?mode=ro" in benchguard.DB_URI


# ---- (2)+(3) the watch, and the stop --------------------------------------


def test_an_onset_during_a_run_cancels_the_request_in_flight_and_sends_no_more(held):
    now = time.time()
    src = ScriptedSource(_quiet_snapshot(now))
    g = benchguard.start(source=src)
    errs: list[BaseException] = []

    def one():
        try:
            with g.urlopen(_post(held.url), timeout=30) as r:
                r.read()
        except BaseException as e:  # noqa: BLE001 - the test records what stopped it
            errs.append(e)

    t = threading.Thread(target=one)
    t.start()
    deadline = time.time() + 5
    while held.received < 1 and time.time() < deadline:
        time.sleep(0.01)
    assert held.received == 1, [str(e) for e in errs]
    onset = now + 2.0
    t0 = time.monotonic()
    src.push({"now": now + 2.5, "last_turn": _iso(now - 900), "onset_wall": onset,
              "onset_session": "reachy"})
    t.join(5)
    assert not t.is_alive()
    assert time.monotonic() - t0 < 2.0, "the in-flight request was not cancelled at once"
    assert errs and isinstance(errs[0], benchguard.Stopped)
    assert f"stopped at his onset {_iso(onset)}" in str(errs[0].code)
    # and nothing more is sent
    with pytest.raises(benchguard.Stopped) as e:
        g.urlopen(_post(held.url), timeout=30)
    assert "stopped at his onset" in str(e.value.code)
    assert held.received == 1
    with pytest.raises(SystemExit) as e2:
        g.check()
    assert e2.value.code != 0
    g.close()
    assert src.closed


def test_a_new_voice_or_web_turn_row_stops_it_too():
    now = time.time()
    src = ScriptedSource(_quiet_snapshot(now))
    g = benchguard.start(source=src)
    src.push({"now": now + 1, "last_turn": _iso(now + 0.5), "onset_wall": now - 905,
              "onset_session": "reachy"})
    assert g.wait_stopped(5)
    with pytest.raises(benchguard.Stopped) as e:
        g.check()
    assert f"stopped at his onset {_iso(now + 0.5)}" in str(e.value.code)
    g.close()


def test_an_onset_on_a_bench_session_does_not_stop_it():
    now = time.time()
    src = ScriptedSource(_quiet_snapshot(now))
    g = benchguard.start(source=src)
    src.push({"now": now + 1, "last_turn": _iso(now - 900), "onset_wall": now + 0.5,
              "onset_session": "bench-748"})
    src.push({"now": now + 2, "last_turn": _iso(now - 900), "onset_wall": now + 0.5,
              "onset_session": "bench-748"})
    assert not g.wait_stopped(0.5)
    g.check()
    g.close()


def test_a_lost_watch_stops_the_bench():
    now = time.time()
    src = ScriptedSource(_quiet_snapshot(now))
    g = benchguard.start(source=src)
    src.push(None)  # the ssh reader ended
    assert g.wait_stopped(5)
    with pytest.raises(benchguard.Stopped) as e:
        g.check()
    assert "watch" in str(e.value.code)
    g.close()


# ---- BRIEF 968: a bench ON gx10-1 watches locally (no ssh to itself) ----------


class _Started:
    """Popen's double for the source choice: records the argv, runs nothing."""

    argv: list = []

    def __init__(self, argv, *a, **k):
        type(self).argv = list(argv)
        self.stdin = self

    def write(self, text):
        assert text == benchguard.REMOTE

    def close(self):
        pass


def test_on_gx10_1_the_watch_is_the_remote_script_as_a_local_child(monkeypatch, tmp_path):
    """The store is a local file (gx10-1) or BENCHGUARD_LOCAL=1: no ssh, the same
    `REMOTE` run as `timeout WATCH_MAX_S python3 -u -`."""
    import subprocess

    monkeypatch.setattr(subprocess, "Popen", _Started)
    store = tmp_path / "hexapod.db"
    store.write_bytes(b"")
    monkeypatch.setattr(benchguard, "DB_PATH", str(store))
    monkeypatch.delenv(benchguard.LOCAL_ENV, raising=False)
    src = benchguard.default_source()
    assert isinstance(src, benchguard.LocalSource)
    assert _Started.argv == ["timeout", str(benchguard.WATCH_MAX_S), "python3", "-u", "-"]
    monkeypatch.setattr(benchguard, "DB_PATH", str(tmp_path / "absent.db"))
    monkeypatch.setenv(benchguard.LOCAL_ENV, "1")
    assert isinstance(benchguard.default_source(), benchguard.LocalSource)


def test_off_gx10_1_the_watch_is_the_ssh_one(monkeypatch, tmp_path):
    """No store here (gx10-2) and no BENCHGUARD_LOCAL: the watch ssh-es to gx10-1."""
    import subprocess

    monkeypatch.setattr(subprocess, "Popen", _Started)
    monkeypatch.setattr(benchguard, "DB_PATH", str(tmp_path / "absent.db"))
    monkeypatch.delenv(benchguard.LOCAL_ENV, raising=False)
    src = benchguard.default_source()
    assert isinstance(src, benchguard.SshSource)
    assert _Started.argv[0] == "ssh" and benchguard.HOST in _Started.argv
    assert _Started.argv[-1] == f"timeout {benchguard.WATCH_MAX_S} python3 -u -"


# ---- a stopped phase writes no result file, through the benches themselves ----


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("rel,name", [("bench/747/proof.py", "proof747_under_test"),
                                      ("bench/748/voice748.py", "voice748_under_test")])
def test_a_phase_stopped_at_his_onset_writes_no_result(rel, name, held, tmp_path, monkeypatch):
    now = time.time()
    src = ScriptedSource(_quiet_snapshot(now))
    monkeypatch.setattr(benchguard, "default_source", lambda: src)
    mod = _load(rel, name)
    monkeypatch.setattr(mod, "RAW", str(tmp_path))
    p747 = getattr(mod, "p747", mod)
    monkeypatch.setattr(p747, "tts_key", lambda: "k")
    monkeypatch.setattr(p747, "tierb_key", lambda: "k", raising=False)
    monkeypatch.setattr(mod, "TTS_URL", held.url, raising=False)
    monkeypatch.setattr(mod, "LIVE_URL", held.url, raising=False)
    monkeypatch.setattr(sys, "argv", [rel, "before"])

    def onset_after_first_request():
        deadline = time.time() + 5
        while held.received < 1 and time.time() < deadline:
            time.sleep(0.01)
        src.push({"now": now + 3, "last_turn": _iso(now - 900), "onset_wall": now + 2,
                  "onset_session": "reachy"})

    threading.Thread(target=onset_after_first_request, daemon=True).start()
    with pytest.raises(SystemExit) as e:
        mod.main()
    assert "stopped at his onset" in str(e.value.code)
    assert e.value.code != 0
    assert held.received == 1, "a request was sent after his onset"
    assert list(tmp_path.iterdir()) == [], "a stopped phase wrote a result"


# ---- one helper, no second copy ------------------------------------------


@pytest.mark.parametrize("rel", GUARDED_BENCHES)
def test_each_live_bench_uses_the_one_helper(rel):
    src = (REPO / rel).read_text()
    assert "import benchguard" in src
    assert "benchguard.start(" in src
    assert "from turns" not in src, f"{rel} carries its own copy of the turn query"
    assert "?mode=ro" not in src


def test_no_second_copy_of_the_start_check_anywhere_in_bench_or_tools():
    """The 747 copy (`his_last_turn_age_s`, its `order by id desc` query) and any
    other spelling of the 600 s start check live only in the helper."""
    hits = []
    for root in ("bench", "tools"):
        for p in (REPO / root).rglob("*.py"):
            if p.name == "benchguard.py":
                continue
            text = p.read_text(errors="replace")
            if "his_last_turn_age_s" in text or "def his_last_turn" in text:
                hits.append(str(p.relative_to(REPO)))
            if "max(ts) from turns" in text and "role='user'" in text:
                hits.append(str(p.relative_to(REPO)))
    assert hits == []


def test_the_774_stdin_bench_takes_the_guards_query_from_its_launcher():
    """bench/774 runs ON gx10-1 from ssh stdin, so it cannot import the guard by
    path: its launcher prepends `benchguard.preamble()`, and the script itself
    carries no query, no store URI and no 600 s of its own."""
    bench = (REPO / "bench/774/bench_interruptible.py").read_text()
    assert "from turns" not in bench and "?mode=ro" not in bench
    assert "600" not in bench
    spec = importlib.util.spec_from_file_location("run774", REPO / "bench/774/run.py")
    run774 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run774)
    sent = run774.script()
    assert sent.startswith(benchguard.preamble())
    assert sent.count(repr(benchguard.LAST_TURN_SQL)) == 1
    ns: dict = {}
    exec(compile(benchguard.preamble(), "preamble", "exec"), ns)
    assert ns["LAST_TURN_SQL"] == benchguard.LAST_TURN_SQL
    assert ns["DB_URI"] == benchguard.DB_URI and ns["QUIET_S"] == benchguard.QUIET_S
    compile(sent, "bench_interruptible", "exec")


def test_the_helper_is_stdlib_only_for_isolated_python():
    """`proof.sh` runs `python3 -I`: the helper must load by path, stdlib only."""
    tree = ast.parse((REPO / "tools/benchguard.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        for name in names:
            mod = name.split(".")[0]
            assert mod in sys.stdlib_module_names or mod == "__future__", name
