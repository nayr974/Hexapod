"""BRIEF 836: the quiet gate's serve-line reader reads the engine log from the
END, with the brain's own reader, so a torn entry does not blind it.

The shape is gx10-1's on 2026-12-06 (container `qwen38-flash`): a torn entry
from the 00:43:39Z power cut ends the older json file; docker's forward reader
(`--since`, and every `--tail` deeper than the newest file) stops at it. With
the newest file under 4,000 lines -- 00:51:47Z..01:53:49Z that day -- every
rung of the gate's old ladder (4,000, 5,000, 40,000, 120,000, 200,000)
collapsed to the far side of the tear, and the serve line read ABSENT.

`find_serve_line` is called through `_find`, which spells main's signature
too, so each arm is RED ON MAIN FOR ITS READING, never for a TypeError.
Every time here is derived from one seeded instant; no date literal.
"""
from __future__ import annotations

import ast
import datetime
import importlib.util
import inspect
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL_PATH = REPO_ROOT / "tools" / "quiet_gate.py"
LOG_END_PATH = REPO_ROOT / "brain" / "src" / "brain" / "log_end.py"
CONTAINER = "qwen38-flash"
SERVE = "INFO:     Application startup complete."

UTC = datetime.UTC
_SEED = datetime.datetime.now(UTC).replace(microsecond=0)
STARTED = _SEED - datetime.timedelta(minutes=50)


def _load_gate():
    spec = importlib.util.spec_from_file_location("quiet_gate_836", TOOL_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GATE = _load_gate()


def _at(seconds: float) -> datetime.datetime:
    return STARTED + datetime.timedelta(seconds=seconds)


def _z(at: datetime.datetime) -> str:
    """docker's own `--timestamps` shape, nanoseconds."""
    return at.astimezone(UTC).isoformat().replace("+00:00", ".000000000Z")


def _ms(at: datetime.datetime) -> str:
    """The store's shape, which the gate returns its serve stamp in."""
    return at.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _current(*, serves=(536,), before_serve: bool = True, after: int = 2200,
             torn_inside: bool = False) -> list[str]:
    """The newest json file: an earlier start of the same container (with ITS
    serve line, before StartedAt), this boot, then serving to the end. About
    2,500 lines, so 1,000 and 2,000 are healthy and 4,000 collapses."""
    pre = [f"{_z(_at(-900 + i))} (APIServer pid=1) earlier" for i in range(300)]
    if before_serve:
        pre[150] = f"{_z(_at(-750))} (APIServer pid=1) {SERVE}"
    boot = [f"{_z(_at(20))} (EngineCore pid=180) INFO Initializing a V1 LLM engine"]
    if torn_inside:
        #: a stamp-shaped prefix that does not parse, and replaced bytes
        boot.append(_z(_at(30))[:15] + "��(Worker pid=2")
    boot += [f"{_z(_at(s))} (APIServer pid=1) {SERVE}" for s in serves]
    post = [f"{_z(_at(600 + i))} (APIServer pid=1) serving" for i in range(after)]
    return pre + boot + post


class _TornDocker:
    """`quiet_gate._docker` with the measured torn-log behaviour.

    `--tail n` for n <= len(current) is current's last n lines (on STDERR,
    where uvicorn writes). Past it the read seeks into the older file and
    stops at its torn last entry, handing back only the far side (the
    measured 5000 -> 372 collapse). `--since` stops at the tear: nothing.
    """

    def __init__(self, current: list[str]) -> None:
        old = [f"{_z(_at(-7200 + 10 * i))} (APIServer pid=1) serving" for i in range(400)]
        old[200] = f"{_z(_at(-5200))} (APIServer pid=1) {SERVE}"
        self.old = old + [_z(_at(-1800))[:13] + "�"]       # the torn entry
        self.current = current
        self.calls: list[list[str]] = []

    def __call__(self, args, timeout):
        args = [str(a) for a in args]
        self.calls.append(args)
        if args[0] == "inspect":
            return 0, _z(STARTED) + "\n", ""
        assert args[0] == "logs", args
        if "--since" in args:
            return 0, "", ""
        n = int(args[args.index("--tail") + 1])
        if n <= len(self.current):
            lines = self.current[-n:]
        else:
            lines = self.old[-min(len(self.old), n - len(self.current)):]
        return 0, "", "\n".join(lines) + "\n"


def _find(container: str = CONTAINER):
    """`find_serve_line` in whichever signature this tree has (main's carries
    `scan_seconds` and `tail_lines`, at their CLI defaults)."""
    params = inspect.signature(GATE.find_serve_line).parameters
    if "tail_lines" in params:
        return GATE.find_serve_line(container, 3600, 4000, 15.0)
    return GATE.find_serve_line(container, 15.0)


@pytest.fixture
def torn(monkeypatch):
    def install(current: list[str]) -> _TornDocker:
        docker = _TornDocker(current)
        monkeypatch.setattr(GATE, "_docker", docker)
        return docker
    return install


def test_836_A_a_torn_entry_before_the_newest_serve_line_still_reads_it(torn):
    """THE BRIEF'S ARM. Main: `serve is None` -- every rung of the ladder is
    deeper than the newest file and lands on the far side of the tear."""
    docker = torn(_current())
    serve, source, note, reading = _find()
    assert serve == _ms(_at(536)), note
    assert source == f"docker logs {CONTAINER}"
    assert reading["serve_route"].startswith("end:"), reading
    #: the walk stopped short of the tear, and says it met one
    assert int(reading["serve_route"].split(":")[1]) <= len(docker.current)
    assert reading["torn"] is True and reading["reached"] is True
    #: the earlier boot's serve line, in the same file, is counted not taken
    assert reading["serve_lines_before_started"] == 1, note
    assert "PREVIOUS container run's" in note
    #: never the forward reader
    assert not any("--since" in c for c in docker.calls), docker.calls


def test_836_B_the_newest_in_window_serve_line_wins_past_the_tear(torn):
    """An in-container restart: two serve lines after StartedAt. The later
    one bounds clause 2. Main: no line at all."""
    torn(_current(serves=(536, 580)))
    serve, _, note, _ = _find()
    assert serve == _ms(_at(580)), note
    assert note.startswith("2 serve line(s) seen; latest taken"), note


def test_836_C_an_unparseable_line_is_skipped_and_counted(torn):
    """835's torn-line rule, in the gate: a stamp-shaped prefix that does not
    parse, carrying replaced bytes, inside the window, is skipped and counted;
    the serve line after it is still read. Main: no line."""
    torn(_current(torn_inside=True))
    serve, _, note, reading = _find()
    assert serve == _ms(_at(536)), note
    assert reading["log_skipped"] == 1, reading
    assert "1 unparseable line(s) skipped" in note, note


def test_836_D_undecodable_bytes_do_not_raise_out_of_the_docker_read(monkeypatch):
    """`_docker` decodes with `errors='replace'`. Driven through a REAL
    subprocess writing a byte that is not UTF-8, with `docker` swapped for
    this interpreter. Main: `UnicodeDecodeError` out of `subprocess.run`,
    which nothing in the gate catches."""
    real = subprocess.run
    script = "import sys; sys.stderr.buffer.write(b'2026-x \\xff\\xfe torn\\n')"

    def run(argv, **kw):
        assert argv[0] == "docker", argv
        return real([sys.executable, "-c", script], **kw)

    monkeypatch.setattr(GATE.subprocess, "run", run)
    rc, out, err = GATE._docker(["logs", "--timestamps", "--tail", "1000", CONTAINER], 15.0)
    assert rc == 0 and out == ""
    assert "�" in err, err


def test_836_E_an_absence_says_whether_it_was_MEASURED_or_BLIND(torn):
    """No serve line after StartedAt. Reached back to StartedAt: MEASURED.
    A newest file that begins AFTER StartedAt (the boot's lines are beyond
    the tear): BLIND, and the note says the absence is unmeasured. Main
    says neither word."""
    torn(_current(serves=()))
    serve, _, note, reading = _find()
    assert serve is None and reading["reached"] is True
    assert "MEASURED: the walk reached StartedAt" in note, note

    torn(_current(serves=())[400:])          # no line at or before StartedAt
    serve, _, note, reading = _find()
    assert serve is None and reading["reached"] is False and reading["torn"] is True
    assert "BLIND" in note and "UNMEASURED" in note, note
    assert "a TORN entry stops every deeper read" in note, note


def test_836_F_one_reader_the_gate_loads_the_brains_file_and_it_is_stdlib_only():
    """ONE SHARED READER, NOT A COPY. The gate's walk is loaded by path from
    `brain/src/brain/log_end.py`; the brain's boot verification imports the
    same functions; and that file imports the standard library alone, which
    is what keeps a by-path load safe while `brain` is mid-refactor. Main:
    the gate has no `_log_end` and no such file exists."""
    loaded = GATE._log_end()
    assert Path(loaded.__file__).resolve() == LOG_END_PATH.resolve()
    from brain import engine_boot, log_end
    for name in ("walk_end", "end_window", "stamp_of"):
        assert getattr(engine_boot, name) is getattr(log_end, name), name
    assert inspect.getsource(loaded.walk_end) == inspect.getsource(log_end.walk_end)

    tree = ast.parse(LOG_END_PATH.read_text())
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
    assert imported, "the AST walk found no imports, so it proves nothing"
    outside = [m for m in imported
               if m.split(".")[0] not in sys.stdlib_module_names and m != "__future__"]
    assert outside == [], outside
    #: and the gate's own source still imports nothing from `brain`
    gate_tree = ast.parse(TOOL_PATH.read_text())
    gate_imports = [n.module for n in ast.walk(gate_tree)
                    if isinstance(n, ast.ImportFrom) and n.module] + [
        a.name for n in ast.walk(gate_tree) if isinstance(n, ast.Import) for a in n.names]
    assert not [m for m in gate_imports if m == "brain" or m.startswith("brain.")]


def test_836_G_a_reader_that_cannot_load_is_a_reason_not_a_traceback(monkeypatch):
    """A gate never raises. If the shared file cannot be loaded, clause 2
    gets no serve line and no StartedAt, so it is FAILED with the reason."""
    def broken():
        raise SyntaxError("half-applied refactor")

    monkeypatch.setattr(GATE, "_log_end", broken)
    serve, source, note, reading = GATE.find_serve_line(CONTAINER, 15.0)
    assert serve is None and reading == {}
    assert "could not be loaded: SyntaxError" in note, note
