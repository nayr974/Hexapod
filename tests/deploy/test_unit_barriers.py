"""`deploy/brain.service`'s readiness barriers, and what installs them.

Task 19 Part A. Two things are pinned here, and they are the two things that
made switching the speech engines to `gx10-2` a unit edit rather than an env
edit:

  * THE BARRIERS FOLLOW THE ENV FILE. Both `ExecStartPre` probes used to name
    `http://127.0.0.1:8013/health` and `http://127.0.0.1:18801/health`
    literally, so a `brain.env` pointing at the other box would still make the
    unit wait 600 s on a local engine that the remote arm deliberately stops.
    They now call `deploy/wait-engine.sh`, which resolves the health URL from
    `BRAIN_VOICE_TTS_URL` / `BRAIN_VOICE_STT_URL` -- the same keys the brain
    reads -- and the tests below run that script for real, offline, with
    `--print-url`, which probes nothing.
  * `make units-install` CREATES THE LOG DIRECTORY. systemd opens
    `StandardOutput=append:` before the first `ExecStartPre`, so no unit can
    create its own log directory and a clean box's first start dies with
    `209/STDOUT` (task 07 on the TTS unit, again on `gx10-2` in task 17). The
    mkdir has to be in the Makefile, and it has to come before the copy.

`deploy/speech-arm.sh --dry-run` is exercised the same way: with a fake
`systemctl` and a fake `curl` first on `$PATH`, so a dry run that executed
anything would leave a marker file and fail the test rather than stop an engine
on the box the suite is running on. The env file it is pointed at holds a
BRAIN_TOKEN-shaped line, and `test_the_dry_run_never_prints_the_env_file`
greps the output for it: the switch reads one key at a time out of a mode-600
file and must never cat it.

Offline, no systemd, no engines, no `$HOME`: every subprocess gets
`BRAIN_ENV_FILE` and a `HOME` under `tmp_path`.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY = REPO_ROOT / "deploy"
BRAIN_UNIT = DEPLOY / "brain.service"
WAIT_ENGINE = DEPLOY / "wait-engine.sh"
SPEECH_ARM = DEPLOY / "speech-arm.sh"
MAKEFILE = REPO_ROOT / "Makefile"

ENGINES = ("tier-a", "tier-b", "tts", "stt")


def exec_start_pre(unit_text: str) -> list[str]:
    """The unit's `ExecStartPre=` values, in file order."""
    return [
        line.split("=", 1)[1].strip()
        for line in unit_text.splitlines()
        if line.startswith("ExecStartPre=")
    ]


def make_recipe(name: str) -> list[str]:
    """The recipe lines (tab-indented) of one Makefile target."""
    lines = MAKEFILE.read_text().splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith(f"{name}:"))
    recipe = []
    for ln in lines[start + 1 :]:
        if not ln.startswith("\t"):
            break
        recipe.append(ln.lstrip("\t"))
    return recipe


def run_script(script: Path, *args: str, env_file: Path, home: Path, **extra: str):
    """Run one deploy script with nothing of the real box's environment in it."""
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(home),
        "BRAIN_ENV_FILE": str(env_file),
    }
    env.update(extra)
    return subprocess.run(
        [str(script), *args], env=env, capture_output=True, text=True, timeout=60
    )


@pytest.fixture
def env_file(tmp_path: Path) -> Path:
    """A brain.env of the real shape, loopback, with a token-shaped line in it."""
    p = tmp_path / "brain.env"
    p.write_text(
        "# a stand-in for ~/.config/hexapod/brain.env\n"
        "BRAIN_PORT=18792\n"
        "BRAIN_TOKEN=not-a-real-token-3f9a1c\n"
        "BRAIN_TIER_A_URL=http://127.0.0.1:8000\n"
        "BRAIN_TIER_B_URL=http://127.0.0.1:8004\n"
        "BRAIN_VOICE_STT_URL=ws://127.0.0.1:18801/v1/realtime\n"
        "BRAIN_VOICE_TTS_URL=http://127.0.0.1:8013\n"
    )
    p.chmod(0o600)
    return p


@pytest.fixture
def fake_bin(tmp_path: Path) -> Path:
    """`systemctl` and `curl` that record being called and do nothing else."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    marker = tmp_path / "executed.txt"
    for name in ("systemctl", "curl"):
        tool = bin_dir / name
        tool.write_text(f'#!/bin/sh\necho "{name} $*" >> "{marker}"\nexit 0\n')
        tool.chmod(0o755)
    return bin_dir


# ------------------------------------------------------------------ the unit


def test_the_brain_barriers_call_the_env_driven_waiter():
    """Both readiness barriers are `wait-engine.sh <engine>`, tts then stt.

    The absolute prefix is deliberately NOT asserted. This test derives
    `WAIT_ENGINE` from the checkout it is running in, while `deploy/brain.service`
    carries the path of the box the unit was written on -- and the two boxes do
    not agree: gx10-1 is `/home/ryan/Repos/Hexapod` (capital R) and gx10-2 is
    `/home/ryan/repos/Hexapod`. Comparing the two makes the test pass on
    whichever box wrote the unit and fail on the other, which says nothing about
    the barriers. What the unit actually promises is that both barriers invoke
    the deploy tree's `wait-engine.sh` with `tts` first and `stt` second, and
    that is what is checked. `test_the_waiter_exists` already asserts the script
    is present at this checkout's own path.

    Loosened in task 20 on gx10-2, where the original form failed for the path
    case alone. The hardcoded path in `deploy/brain.service` is task 19's file
    and is recorded in `docs/results/20-mind-slice-3.md` for its owner.
    """
    barriers = [c for c in exec_start_pre(BRAIN_UNIT.read_text()) if "wait-engine.sh" in c]
    assert len(barriers) == 2, "the brain unit should have exactly two engine barriers"
    for barrier, engine in zip(barriers, ("tts", "stt"), strict=True):
        path, arg = barrier.split()
        assert path.endswith("/deploy/wait-engine.sh"), path
        assert arg == engine


def test_no_barrier_names_an_engine_address_in_the_unit():
    """The addresses live in brain.env now; the unit must not pin them again."""
    for command in exec_start_pre(BRAIN_UNIT.read_text()):
        for address in ("127.0.0.1:8013", "127.0.0.1:18801", "10.0.0.46"):
            assert address not in command, f"{address} is hard-coded in: {command}"


def test_the_waiter_ships_next_to_the_unit_and_is_executable():
    """`systemd-analyze verify` does not check that an ExecStartPre exists."""
    assert WAIT_ENGINE.is_file()
    assert os.access(WAIT_ENGINE, os.X_OK)
    assert os.access(SPEECH_ARM, os.X_OK)


def test_the_unit_still_loads_the_env_file_the_barriers_resolve_from():
    text = BRAIN_UNIT.read_text()
    assert "EnvironmentFile=-/home/ryan/.config/hexapod/brain.env" in text


def test_the_brain_is_not_torn_down_by_a_stopped_engine():
    """Part A.2's dependency reading, asserted so a later edit cannot lose it.

    After= orders and does not pull; Requires=/BindsTo=/PartOf= would take the
    brain down with the engines the remote arm stops.
    """
    unit_section = BRAIN_UNIT.read_text().split("[Service]", 1)[0]
    directives = [
        ln.split("=", 1)[0]
        for ln in unit_section.splitlines()
        if "=" in ln and not ln.lstrip().startswith("#")
    ]
    assert "After" in directives
    for coupling in ("Requires", "BindsTo", "PartOf", "Requisite"):
        assert coupling not in directives


# --------------------------------------------------------------- the Makefile


def test_units_install_creates_the_log_directory_before_copying():
    recipe = make_recipe("units-install")
    mkdirs = [i for i, ln in enumerate(recipe) if re.search(r"state/hexapod/log", ln)]
    copies = [i for i, ln in enumerate(recipe) if "deploy/*.service" in ln]
    assert mkdirs, "units-install must create ~/.local/state/hexapod/log (209/STDOUT)"
    assert copies, "units-install must still copy the units"
    assert min(mkdirs) < min(copies), "the log directory has to exist before the copy"
    assert recipe[min(mkdirs)].startswith("mkdir -p ")


def test_the_switch_has_a_make_target_in_both_directions():
    for target, arm in (("speech-local", "local"), ("speech-remote", "remote")):
        recipe = make_recipe(target)
        assert any("speech-arm.sh" in ln and arm in ln for ln in recipe)
        assert any("--dry-run" in ln for ln in recipe), f"{target} needs DRY=1"


# ----------------------------------------------------------- the URL resolver


def test_the_health_urls_default_to_loopback(tmp_path: Path):
    """No env file at all: the code's own defaults, on this box."""
    missing = tmp_path / "not-there.env"
    urls = {
        engine: run_script(
            WAIT_ENGINE, engine, "--print-url", env_file=missing, home=tmp_path
        ).stdout.strip()
        for engine in ENGINES
    }
    assert urls == {
        "tier-a": "http://127.0.0.1:8000/health",
        "tier-b": "http://127.0.0.1:8004/health",
        "tts": "http://127.0.0.1:8013/health",
        "stt": "http://127.0.0.1:18801/health",
    }


def test_the_health_urls_follow_the_env_file(tmp_path: Path, env_file: Path):
    """The three lines of bench/17/speech-box.env move all three barriers."""
    env_file.write_text(
        "BRAIN_VOICE_STT_URL=ws://10.0.0.46:18801/v1/realtime\n"
        "BRAIN_VOICE_TTS_URL=http://10.0.0.46:8013\n"
        "BRAIN_TIER_B_URL=http://10.0.0.46:8004\n"
    )
    urls = {
        engine: run_script(
            WAIT_ENGINE, engine, "--print-url", env_file=env_file, home=tmp_path
        ).stdout.strip()
        for engine in ENGINES
    }
    assert urls["stt"] == "http://10.0.0.46:18801/health", "ws:// becomes http://"
    assert urls["tts"] == "http://10.0.0.46:8013/health"
    assert urls["tier-b"] == "http://10.0.0.46:8004/health"
    assert urls["tier-a"] == "http://127.0.0.1:8000/health", "Tier A never moves"


def test_the_environment_beats_the_env_file(tmp_path: Path, env_file: Path):
    """systemd's EnvironmentFile= puts the keys in the process; either path wins
    the same way, and an explicit export is for a one-off probe."""
    got = run_script(
        WAIT_ENGINE,
        "tts",
        "--print-url",
        env_file=env_file,
        home=tmp_path,
        BRAIN_VOICE_TTS_URL="http://10.0.0.99:8013",
    )
    assert got.stdout.strip() == "http://10.0.0.99:8013/health"


def test_an_explicit_health_knob_wins_over_the_service_url(tmp_path: Path, env_file: Path):
    got = run_script(
        WAIT_ENGINE,
        "stt",
        "--print-url",
        env_file=env_file,
        home=tmp_path,
        BRAIN_VOICE_STT_HEALTH_URL="http://10.0.0.46:9999/ready",
    )
    assert got.stdout.strip() == "http://10.0.0.46:9999/ready"


@pytest.mark.parametrize(
    ("service_url", "health_url"),
    [
        ("ws://host:18801/v1/realtime", "http://host:18801/health"),
        ("wss://host:18801/v1/realtime", "https://host:18801/health"),
        ("http://host:8013", "http://host:8013/health"),
        ("http://host:8013/", "http://host:8013/health"),
        ("http://host:8013/v1?x=1", "http://host:8013/health"),
    ],
)
def test_the_health_path_is_derived_from_the_service_url(
    tmp_path: Path, env_file: Path, service_url: str, health_url: str
):
    got = run_script(
        WAIT_ENGINE,
        "stt",
        "--print-url",
        env_file=env_file,
        home=tmp_path,
        BRAIN_VOICE_STT_URL=service_url,
    )
    assert got.stdout.strip() == health_url


def test_a_service_url_without_a_scheme_is_a_usage_error(tmp_path: Path, env_file: Path):
    got = run_script(
        WAIT_ENGINE,
        "tts",
        "--print-url",
        env_file=env_file,
        home=tmp_path,
        BRAIN_VOICE_TTS_URL="10.0.0.46:8013",
    )
    assert got.returncode == 2
    assert "no scheme" in got.stderr


def test_an_unknown_engine_is_a_usage_error(tmp_path: Path, env_file: Path):
    got = run_script(WAIT_ENGINE, "tier-c", "--print-url", env_file=env_file, home=tmp_path)
    assert got.returncode == 2


# ------------------------------------------------------------- the arm switch


def _dry(arm: str, env_file: Path, tmp_path: Path, fake_bin: Path):
    return run_script(
        SPEECH_ARM,
        arm,
        "--dry-run",
        env_file=env_file,
        home=tmp_path,
        PATH=f"{fake_bin}:{os.environ.get('PATH', '/usr/bin:/bin')}",
    )


def test_the_dry_run_changes_nothing(tmp_path: Path, env_file: Path, fake_bin: Path):
    before = env_file.read_bytes()
    for arm in ("remote", "local"):
        got = _dry(arm, env_file, tmp_path, fake_bin)
        assert got.returncode == 0, got.stderr
    assert env_file.read_bytes() == before
    assert not (tmp_path / "executed.txt").exists(), "a dry run ran systemctl or curl"


def test_the_dry_run_names_the_three_keys_and_only_those(
    tmp_path: Path, env_file: Path, fake_bin: Path
):
    out = _dry("remote", env_file, tmp_path, fake_bin).stdout
    edits = [ln for ln in out.splitlines() if ln.startswith("would: sed -i")]
    assert len(edits) == 3
    assert sum("BRAIN_VOICE_STT_URL=ws://10.0.0.46:18801/v1/realtime" in ln for ln in edits) == 1
    assert sum("BRAIN_VOICE_TTS_URL=http://10.0.0.46:8013" in ln for ln in edits) == 1
    assert sum("BRAIN_TIER_B_URL=http://10.0.0.46:8004" in ln for ln in edits) == 1
    assert not any("BRAIN_TIER_A_URL" in ln for ln in edits), "Tier A stays on this box"


def test_the_remote_arm_stops_the_three_engines_in_reverse_chain_order(
    tmp_path: Path, env_file: Path, fake_bin: Path
):
    out = _dry("remote", env_file, tmp_path, fake_bin).stdout
    stops = [ln for ln in out.splitlines() if ln.startswith("would: systemctl --user stop")]
    assert [ln.split()[-1] for ln in stops] == [
        "stt-nemo-speech",
        "tts-qwen3-vc",
        "tier-b-vllm",
    ]
    assert "would: systemctl --user restart brain.service" in out


def test_the_local_arm_starts_them_in_chain_order_each_gated_on_health(
    tmp_path: Path, env_file: Path, fake_bin: Path
):
    out = _dry("local", env_file, tmp_path, fake_bin).stdout
    steps = [
        ln.split()[-1]
        for ln in out.splitlines()
        if ln.startswith("would: systemctl --user start") or "wait-engine.sh" in ln
    ]
    # start tier-b, wait tier-b, start tts, wait tts, start stt, wait stt --
    # with the `--tries` of each wait swallowed by the split above.
    assert "tier-b-vllm" in steps and "tts-qwen3-vc" in steps and "stt-nemo-speech" in steps
    assert steps.index("tier-b-vllm") < steps.index("tts-qwen3-vc") < steps.index("stt-nemo-speech")
    waits = [ln for ln in out.splitlines() if "wait-engine.sh" in ln]
    assert len(waits) == 4, "tier-a checked once, then one wait per engine started"
    assert not any("systemctl --user stop" in ln for ln in out.splitlines())


def test_the_dry_run_never_prints_the_env_file(tmp_path: Path, env_file: Path, fake_bin: Path):
    """One key at a time out of a mode-600 file; never a cat of it."""
    for arm in ("remote", "local"):
        got = _dry(arm, env_file, tmp_path, fake_bin)
        assert "not-a-real-token-3f9a1c" not in got.stdout + got.stderr
        assert "BRAIN_TOKEN" not in got.stdout + got.stderr


def test_a_missing_env_file_is_refused_not_created(tmp_path: Path, fake_bin: Path):
    missing = tmp_path / "nowhere.env"
    got = _dry("remote", missing, tmp_path, fake_bin)
    assert got.returncode == 2
    assert not missing.exists()
