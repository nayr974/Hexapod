"""Brief 399: the engine's name comes from the pin.

Every script and unit that names the robot's live engine container reads it
from `BRAIN_ENGINE_CONTAINER` in the brain's env file (`tools/engine_pin.py`,
a non-executing one-name parser) or from a `live_plan.py` plan, never from a
literal; a script that cannot read the pin refuses. The window receipt's and
the four gates' own arms live beside their harnesses in
`tests/test_window_receipt.py` and `tests/test_four_gates.py` (`test_399_*`).
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PIN = REPO / "tools/engine_pin.py"
RESTORE = REPO / "tools/engine_restore.sh"
STAGE2 = REPO / "bench/395/scripts/restore-stage2.sh"
MEMWATCH = REPO / "tools/engine_memwatch.sh"
UNIT = REPO / "deploy/hexapod-memwatch.service"

#: Decoys: the file the pin lives in holds secrets, and none may be printed.
DECOYS = ("BRAIN_TOKEN=decoy-brain-token-399", "CONSOLE_TOKEN=decoy-console-399",
          "BRAIN_TIER_B_KEY=decoy-tier-b-399")


def pin_file(tmp_path: Path, *lines: str, name: str = "brain.env") -> Path:
    p = tmp_path / name
    p.write_text("\n".join([*DECOYS, "# BRAIN_ENGINE_CONTAINER=commented-out", *lines]) + "\n")
    return p


def run_pin(env_file: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(["python3", str(PIN), "--env-file", str(env_file), *extra],
                          capture_output=True, text=True)


def load_quiet_gate():
    spec = importlib.util.spec_from_file_location("quiet_gate_399", REPO / "tools/quiet_gate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def assert_no_decoy(text: str) -> None:
    for d in DECOYS:
        assert d.split("=", 1)[1] not in text, text


# ------------------------------------------------------------------ the parser


def test_399_THE_PIN_RESOLVES_GEMMA_FROM_A_BRAIN_ENV_FIXTURE(tmp_path):
    got = run_pin(pin_file(tmp_path, "BRAIN_ENGINE_CONTAINER=gemma4-a4b"))
    assert got.returncode == 0, got.stderr
    assert got.stdout == "gemma4-a4b\n"
    assert_no_decoy(got.stdout + got.stderr)


def test_399_THE_LAST_ASSIGNMENT_WINS_AND_ONE_LAYER_OF_QUOTES_COMES_OFF(tmp_path):
    got = run_pin(pin_file(tmp_path, "BRAIN_ENGINE_CONTAINER=qwen-old",
                           '  BRAIN_ENGINE_CONTAINER="gemma4-a4b"'))
    assert (got.returncode, got.stdout) == (0, "gemma4-a4b\n"), got.stderr


@pytest.mark.parametrize("case", ["no-file", "no-key"])
def test_399_NO_PIN_REFUSES_AND_NAMES_NO_ENGINE(tmp_path, case):
    path = tmp_path / "absent.env" if case == "no-file" else pin_file(tmp_path)
    #: 427 (a): a missing key now falls back to the lock's Tier A container, so
    #: the refusal is a lock that names none (the fallback's own arms are in
    #: `tests/rules/test_427_the_env_example_repinned.py`).
    bare = tmp_path / "bare.lock"
    bare.write_text("# hexapod-models-lock/1\n")
    got = run_pin(path, "--lock", str(bare))
    assert got.returncode == 2, got
    assert got.stdout == ""
    assert "REFUSED" in got.stderr and "no engine name is assumed" in got.stderr
    assert_no_decoy(got.stderr)


def test_399_AN_EMPTY_PIN_DECLARES_NO_ENGINE_AND_IS_NOT_A_REFUSAL(tmp_path):
    got = run_pin(pin_file(tmp_path, "BRAIN_ENGINE_CONTAINER="))
    assert (got.returncode, got.stdout) == (4, ""), got
    assert "declares no engine" in got.stderr


def test_399_A_VALUE_THAT_IS_NOT_A_CONTAINER_NAME_IS_REFUSED(tmp_path):
    got = run_pin(pin_file(tmp_path, "BRAIN_ENGINE_CONTAINER=a b;rm -rf x"))
    assert (got.returncode, got.stdout) == (2, ""), got


def test_399_THE_DEFAULT_FILE_IS_BRAIN_ENV_FILE(tmp_path):
    pin = pin_file(tmp_path, "BRAIN_ENGINE_CONTAINER=gemma4-a4b")
    env = {**os.environ, "BRAIN_ENV_FILE": str(pin)}
    got = subprocess.run(["python3", str(PIN)], capture_output=True, text=True, env=env)
    assert (got.returncode, got.stdout) == (0, "gemma4-a4b\n"), got.stderr


# ------------------------------------------------------------------ quiet_gate


def test_399_THE_QUIET_GATE_RESOLVES_ITS_CONTAINER_FROM_THE_PIN(tmp_path, monkeypatch):
    gate = load_quiet_gate()
    env_file = pin_file(tmp_path, "BRAIN_ENGINE_CONTAINER=gemma4-a4b")
    args = gate.parse_args(["--window-seconds", "900", "--brain-env-file", str(env_file)])
    assert args.engine_container == "gemma4-a4b"


def test_399_THE_QUIET_GATE_REFUSES_WITH_NO_PIN(tmp_path, capsys):
    gate = load_quiet_gate()
    with pytest.raises(SystemExit) as exc:
        gate.parse_args(["--window-seconds", "900",
                         "--brain-env-file", str(tmp_path / "absent.env")])
    assert exc.value.code == 2
    assert "BRAIN_ENGINE_CONTAINER" in capsys.readouterr().err


def test_399_THE_PIN_RESOLVES_QWEN38_FLASH_FROM_THE_FP8_ENGRAM_LOCK(tmp_path):
    """435: the repinned lock's `tier-a` lines name the FP8-engram snapshot and
    still carry `qwen38-flash`, so a brain env with no key resolves the same
    engine through the lock fallback (427 (a))."""
    lock = REPO / "deploy/models.lock"
    rows = [ln.split("\t") for ln in lock.read_text().splitlines()
            if ln and not ln.startswith("#") and ln.split("\t")[4] == "tier-a"]
    assert rows and {r[0].split("/snapshots/")[1].split("/")[0] for r in rows} == {
        "7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram"}
    got = subprocess.run(["python3", str(PIN), "--env-file", str(pin_file(tmp_path)),
                          "--lock", str(lock)], capture_output=True, text=True)
    assert (got.returncode, got.stdout) == (0, "qwen38-flash\n"), got.stderr
    assert_no_decoy(got.stdout + got.stderr)


# ------------------------------------------------------------------ the restore

DOCKER_STUB = r'''#!/usr/bin/env bash
{ printf 'docker'; printf ' %s' "$@"; printf '\n'; } >> "$R_CALLS"
#: Containers that exist are the words of $R_EXIST; each one's state is a file.
name=""; for a in "$@"; do name=$a; done
case "${1:-}" in
  inspect)
    for a in "$@"; do case " $R_EXIST " in *" $a "*) name=$a ;; esac; done
    case " $R_EXIST " in *" $name "*) ;; *) echo "Error: No such object: $name" >&2; exit 1 ;; esac
    case "$*" in
      *State.Status*) if [ -f "$R_STATE/$name.up" ]; then echo running; else echo exited; fi ;;
      *.Args*) printf '["serve","--host","127.0.0.1","--port","18300"]\n' ;;
      *) printf '\n' ;;
    esac ;;
  start) : > "$R_STATE/$name.up" ;;
  stop)  rm -f "$R_STATE/$name.up" ;;
  update) ;;
esac
exit 0
'''
CURL_STUB = '#!/usr/bin/env bash\nprintf 200\n'
SYSTEMCTL_STUB = r'''#!/usr/bin/env bash
{ printf 'systemctl'; printf ' %s' "$@"; printf '\n'; } >> "$R_CALLS"
case "$*" in
  *is-enabled*) echo "${R_ENABLED:-disabled}"; [ "${R_ENABLED:-}" = enabled ] ;;
  *) exit 0 ;;
esac
'''


@pytest.fixture
def stubs(tmp_path):
    b = tmp_path / "bin"
    b.mkdir()
    for name, body in (("docker", DOCKER_STUB), ("curl", CURL_STUB),
                       ("systemctl", SYSTEMCTL_STUB), ("systemd-run", SYSTEMCTL_STUB)):
        (b / name).write_text(body)
        (b / name).chmod(0o755)
    state = tmp_path / "state"
    state.mkdir()
    calls = tmp_path / "calls.log"

    def env(**extra):
        return {**os.environ, "PATH": f"{b}:{os.environ['PATH']}", "R_CALLS": str(calls),
                "R_STATE": str(state), "RESTORE_SLEEP": "0", "HOME": str(tmp_path), **extra}
    env.calls = lambda: calls.read_text().splitlines() if calls.exists() else []  # type: ignore[attr-defined]
    env.state = state  # type: ignore[attr-defined]
    return env


def plan_file(tmp_path, source, candidate):
    p = tmp_path / "plan.json"
    p.write_text(json.dumps({"schema": 2, "source_name": "/" + source,
                             "candidate_name": candidate, "memwatch": "/x/memwatch.sh"}))
    return p


def _mutations(lines):
    return [ln for ln in lines if re.match(r"docker (start|stop|update|kill|rm)\b", ln)]


@pytest.mark.parametrize("how", ["args", "plan"])
def test_399_A_RESTORE_WITH_IDENTICAL_NAMES_REFUSES(tmp_path, stubs, how):
    argv = (["--stop", "gemma4-a4b", "--start", "gemma4-a4b"] if how == "args"
            else ["--plan", str(plan_file(tmp_path, "gemma4-a4b", "gemma4-a4b"))])
    got = subprocess.run(["bash", str(RESTORE), *argv], capture_output=True, text=True,
                         env=stubs(R_EXIST="gemma4-a4b"))
    assert got.returncode == 2, got.stdout + got.stderr
    assert "the same container" in got.stdout + got.stderr
    assert _mutations(stubs.calls()) == [], stubs.calls()


@pytest.mark.parametrize("missing", ["stop", "start"])
def test_399_A_RESTORE_WITH_AN_ABSENT_CONTAINER_REFUSES_BEFORE_ANY_STOP(stubs, missing):
    exist = "engine-new" if missing == "start" else "engine-old"
    got = subprocess.run(["bash", str(RESTORE), "--stop", "engine-new", "--start", "engine-old"],
                         capture_output=True, text=True, env=stubs(R_EXIST=exist))
    assert got.returncode == 2, got.stdout + got.stderr
    assert "ABSENT" in got.stdout + got.stderr
    assert _mutations(stubs.calls()) == [], stubs.calls()


def test_399_A_RESTORE_WITH_A_NAME_MISSING_REFUSES(stubs):
    got = subprocess.run(["bash", str(RESTORE), "--stop", "engine-new"],
                         capture_output=True, text=True, env=stubs(R_EXIST="engine-new"))
    assert got.returncode == 2, got.stdout + got.stderr
    assert stubs.calls() == []


def test_399_A_PLAN_RESTORE_STOPS_THE_CANDIDATE_AND_STARTS_THE_SOURCE(tmp_path, stubs):
    (stubs.state / "gemma4-a4b.up").write_text("")
    plan = plan_file(tmp_path, "engine-old", "gemma4-a4b")
    got = subprocess.run(["bash", str(RESTORE), "--plan", str(plan)], capture_output=True,
                         text=True, env=stubs(R_EXIST="engine-old gemma4-a4b"))
    assert got.returncode == 0, got.stdout + got.stderr
    muts = _mutations(stubs.calls())
    assert muts == ["docker update --restart no gemma4-a4b",
                    "docker stop -t 30 gemma4-a4b",
                    "docker start engine-old"], muts
    assert "RESTORED" in got.stdout


def test_399_THE_RESTORE_RESTARTS_THE_PERSISTENT_MEMWATCH_ONLY_WHEN_THE_PIN_FOLLOWS(
        tmp_path, stubs):
    env_file = pin_file(tmp_path, "BRAIN_ENGINE_CONTAINER=engine-old")
    got = subprocess.run(["bash", str(RESTORE), "--stop", "gemma4-a4b", "--start", "engine-old"],
                         capture_output=True, text=True,
                         env=stubs(R_EXIST="engine-old gemma4-a4b", R_ENABLED="enabled",
                                   BRAIN_ENV_FILE=str(env_file)))
    assert got.returncode == 0, got.stdout + got.stderr
    assert "systemctl --user restart hexapod-memwatch.service" in stubs.calls()
    #: The pin still names the engine just stopped: the restore says so, does not restart
    #: the watchdog onto the wrong container, and exits 6.
    calls_before = len(stubs.calls())
    env_file.write_text("BRAIN_ENGINE_CONTAINER=gemma4-a4b\n")
    got = subprocess.run(["bash", str(RESTORE), "--stop", "gemma4-a4b", "--start", "engine-old"],
                         capture_output=True, text=True,
                         env=stubs(R_EXIST="engine-old gemma4-a4b", R_ENABLED="enabled",
                                   BRAIN_ENV_FILE=str(env_file)))
    assert got.returncode == 6, got.stdout + got.stderr
    assert not any("restart hexapod-memwatch" in ln for ln in stubs.calls()[calls_before:])


def test_399_RESTORE_STAGE2_REFUSES_IDENTICAL_NAMES(tmp_path, stubs):
    plan = plan_file(tmp_path, "gemma4-a4b", "gemma4-a4b")
    got = subprocess.run(["bash", str(STAGE2)], capture_output=True, text=True,
                         env=stubs(R_EXIST="gemma4-a4b", RESTORE_REC=str(tmp_path),
                                   RESTORE_PLAN=str(plan), RESTORE_REPO=str(REPO)))
    assert got.returncode == 2, got.stdout + got.stderr
    assert _mutations(stubs.calls()) == [], stubs.calls()


def test_399_RESTORE_STAGE2_REFUSES_WITH_NO_PLAN(tmp_path, stubs):
    got = subprocess.run(["bash", str(STAGE2)], capture_output=True, text=True,
                         env=stubs(R_EXIST="gemma4-a4b", RESTORE_REC=str(tmp_path),
                                   RESTORE_REPO=str(REPO)))
    assert got.returncode == 2, got.stdout + got.stderr
    assert "RESTORE_PLAN" in got.stdout + got.stderr
    assert _mutations(stubs.calls()) == [], stubs.calls()


# ------------------------------------------------------------------ the memwatch


def _fake_memwatch(tmp_path):
    mw = tmp_path / "memwatch.sh"
    mw.write_text('#!/bin/bash\necho "memwatch-args: $*"\n')
    return mw


def test_399_THE_MEMWATCH_WATCHES_THE_PINNED_CONTAINER(tmp_path):
    pin = pin_file(tmp_path, "BRAIN_ENGINE_CONTAINER=gemma4-a4b")
    env = {**os.environ, "BRAIN_ENV_FILE": str(pin),
           "MEMWATCH_SCRIPT": str(_fake_memwatch(tmp_path))}
    got = subprocess.run(["bash", str(MEMWATCH)], capture_output=True, text=True, env=env)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "memwatch-args: gemma4-a4b 6 5" in got.stdout


def test_399_THE_MEMWATCH_REFUSES_WITH_NO_PIN(tmp_path):
    env = {**os.environ, "BRAIN_ENV_FILE": str(tmp_path / "absent.env"),
           "MEMWATCH_SCRIPT": str(_fake_memwatch(tmp_path))}
    got = subprocess.run(["bash", str(MEMWATCH)], capture_output=True, text=True, env=env)
    assert got.returncode == 2, got.stdout + got.stderr
    assert "memwatch-args" not in got.stdout


def test_399_THE_MEMWATCH_UNIT_IS_PERSISTENT_AND_READS_THE_PIN():
    text = UNIT.read_text()
    body = [ln.strip() for ln in text.splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]
    assert "Restart=always" in body, body
    assert "WantedBy=default.target" in body, body
    assert "StartLimitIntervalSec=0" in body, body
    exec_start = [ln for ln in body if ln.startswith("ExecStart=")]
    assert exec_start == [
        "ExecStart=/bin/bash /home/ryan/Repos/Hexapod/tools/engine_memwatch.sh"], exec_start
    assert not any(ln.startswith("Environment=MEMWATCH_CONTAINER") for ln in body)


# ------------------------------------------------------------------ one source

#: The engine's OWN artefacts may name it: the lock files and manifest, the
#: `live_plan.py` plan family (the Qwen and successor specs), the Qwen engine's
#: own recreate/build files (named for it) and the index of those.
ALLOWED = re.compile(
    r"^deploy/(models\.lock|gx10-2/models\.lock|models\.md|README\.md"
    r"|model-performance-d9d10/.*|qwen38-[^/]*)$")
#: The container name as a bare word: an image tag (`:qwen38-flash-next`), a file
#: name (`qwen38-flash-recreate.sh`) or a glob (`qwen38-flash*`) is not it.
LITERAL = re.compile(r"qwen38-flash(?![-\w*])")
#: 427: the pin's own template may carry the pin, on its one assignment line
#: (`deploy/brain.env.example`, `BRAIN_ENGINE_CONTAINER=qwen38-flash`); nowhere
#: else in that file.
PIN_TEMPLATE, PIN_LINE = "deploy/brain.env.example", re.compile(r"^BRAIN_ENGINE_CONTAINER=")


def test_399_THE_ENGINE_NAME_IS_A_LITERAL_NOWHERE_UNDER_TOOLS_OR_DEPLOY():
    files = subprocess.run(["git", "-C", str(REPO), "ls-files", "--", "tools", "deploy"],
                           capture_output=True, text=True, check=True).stdout.split()
    assert len(files) > 50, files
    hits = []
    for rel in files:
        if ALLOWED.match(rel):
            continue
        p = REPO / rel
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        hits += [f"{rel}:{i}" for i, ln in enumerate(text.splitlines(), 1) if LITERAL.search(ln)
                 and not (rel == PIN_TEMPLATE and PIN_LINE.match(ln))]
    assert hits == [], f"{len(hits)} literal(s) of the engine's container name: {hits[:20]}"


def test_399_THE_ALLOWLIST_STILL_HOLDS_A_LITERAL_SO_THE_GREP_CAN_SEE_ONE():
    text = (REPO / "deploy/model-performance-d9d10/live_plan.py").read_text()
    assert LITERAL.search(text)


# ------------------------------------------------------------------ receipt_mode (part 4)


@pytest.mark.parametrize("pin", ["qwen38-flash", "gemma4-a4b"])
def test_399_THE_CLASSIFIER_NAMES_NO_ENGINE_AND_ITS_FULL_STAYS_RIGHT_UNDER_EITHER_PIN(
        tmp_path, pin):
    """A holding arm (the brief's amended part 4): FULL comes from the span alone."""
    spec = importlib.util.spec_from_file_location("receipt_mode_399",
                                                  REPO / "tools/receipt_mode.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    os.environ["BRAIN_ENV_FILE"] = str(pin_file(tmp_path, f"BRAIN_ENGINE_CONTAINER={pin}"))
    try:
        full = mod.classify(["perception/src/perception/x.py"], replay=set(), overlay=set())
        light = mod.classify(["docs/x.md"], replay=set(), overlay=set())
    finally:
        del os.environ["BRAIN_ENV_FILE"]
    assert full[0] == "FULL" and light[0] == "LIGHT", (full, light)
    assert not re.search(r"qwen38|gemma4|BRAIN_ENGINE_CONTAINER",
                         (REPO / "tools/receipt_mode.py").read_text())
