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
  * `make units-install` REWRITES THE REPO PATH INTO THE COPY. The committed
    units spell out one absolute checkout, gx10-1's; the install substitutes
    `$(CURDIR)` for it on the WorkingDirectory and Exec* lines of the installed
    copy, so a checkout at another path (gx10-2's is lower-case `repos`) gets
    units that point at themselves. Installed for real into a temp `UNIT_DIR`
    from a temp checkout at a different path, and read back.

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

import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY = REPO_ROOT / "deploy"
BRAIN_UNIT = DEPLOY / "brain.service"
WAIT_ENGINE = DEPLOY / "wait-engine.sh"
SPEECH_ARM = DEPLOY / "speech-arm.sh"
MAKEFILE = REPO_ROOT / "Makefile"

ENGINES = ("tier-a", "tier-b", "tts", "stt")

#: A HOST THAT IS NOT A BOX. 192.0.2.0/24 is RFC 5737 TEST-NET-1, reserved for
#: documentation and guaranteed unroutable, so the pass-through tests below can
#: never be read as a claim about where anything runs and can never go stale
#: with an address. They carried the 200G fabric's `192.168.200.2` until that
#: cable came out on 2026-10-07/08 (task 147), and `10.0.0.46`, which was the
#: speech box's address in task 17 Part C.3 and had moved to `10.0.0.45` by
#: then -- two fixtures stale at once, which is why neither is a real address
#: any more.
FIXTURE_HOST = "192.0.2.42"


def _speech_host_default() -> str:
    """`SPEECH_HOST ?= …` out of the Makefile, by name.

    READ, NEVER RETYPED. The live default belongs in one place; a copy here is
    a second thing to go stale, which is exactly what happened to the three
    addresses in this file.
    """
    for line in MAKEFILE.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("SPEECH_HOST") and "?=" in stripped:
            return stripped.split("?=", 1)[1].strip()
    raise AssertionError("the Makefile no longer defines SPEECH_HOST ?= …")


SPEECH_HOST_DEFAULT = _speech_host_default()


def _script_remote_default() -> str:
    """`REMOTE_HOST="${SPEECH_HOST:-${SPEECH_REMOTE_HOST:-…}}"` out of the
    script, by name. The default a HAND run of `deploy/speech-arm.sh remote`
    gets; `make` passes `--host $(SPEECH_HOST)` and so gets the Makefile's.
    `test_the_makefile_and_the_script_name_the_same_default_host` asserts the
    two are equal, which is why either may be read below."""
    hosts = re.findall(
        r'REMOTE_HOST="\$\{SPEECH_HOST:-\$\{SPEECH_REMOTE_HOST:-([^}]+)\}\}"',
        SPEECH_ARM.read_text())
    assert len(hosts) == 1, f"one REMOTE_HOST default, found {hosts}"
    return hosts[0]


SCRIPT_REMOTE_DEFAULT = _script_remote_default()

# The absolute path the COMMITTED units spell out: gx10-1's checkout. Read from
# the Makefile, because that is the string `units-install` rewrites; the two
# have to agree, and one test below asserts they do.
UNIT_REPO_PATH = re.search(
    r"^UNIT_REPO_PATH\s*\?=\s*(\S+)$", MAKEFILE.read_text(), re.MULTILINE
).group(1)


def exec_start_pre(unit_text: str) -> list[str]:
    """The unit's `ExecStartPre=` values, in file order."""
    return [
        line.split("=", 1)[1].strip()
        for line in unit_text.splitlines()
        if line.startswith("ExecStartPre=")
    ]


def repo_path_lines(unit_text: str) -> list[str]:
    """The lines `units-install`'s sed rewrites: the functional ones.

    A unit directive continues onto lines that begin with whitespace (the
    docker `-v` mounts inside tts-qwen3-vc's ExecStart are the case here), so
    those count too. `Documentation=` lines and comments are prose about this
    repo and are deliberately left alone.
    """
    return [
        line
        for line in unit_text.splitlines()
        if line.startswith(("WorkingDirectory=", "Exec"))
        or (line[:1].isspace() and line.strip())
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
    """All three readiness barriers are `wait-engine.sh <engine>`, in chain order.

    Task 20 on gx10-2 loosened this to skip the prefix (its checkout is
    lower-case `repos`); task 19 replaced that with the comparison below,
    which holds on both boxes because it checks the committed string.
    The absolute prefix is the one the committed units carry (gx10-1's
    checkout), NOT this test run's `REPO_ROOT`: a checkout at another path
    installs rewritten copies (see the units-install test below), and the file
    in git keeps saying what it says.

    WAS TWO, tts then stt, UNTIL 243 (2026-10-22), which put the Tier A
    barrier in front of them: the brain's every turn is answered by Tier A and
    nothing on this unit waited for it. This test is what went red first when
    that barrier was added -- it asserted `len(barriers) == 2` -- and that is
    the right behaviour for a pin on a list of barriers. The ORDER assertion
    and the TimeoutStartSec arithmetic that has to move with the count are
    pinned again, together, in `test_the_three_barriers_are_in_chain_order_…`
    below; this test keeps the absolute-prefix half, which that one does not.
    """
    barriers = [c for c in exec_start_pre(BRAIN_UNIT.read_text()) if "wait-engine.sh" in c]
    assert len(barriers) == 3, "the brain unit should have exactly three engine barriers"
    waiter = f"{UNIT_REPO_PATH}/deploy/wait-engine.sh"
    assert barriers[0].split() == [waiter, "tier-a"]
    assert barriers[1].split() == [waiter, "tts"]
    assert barriers[2].split() == [waiter, "stt"]


def test_the_units_carry_one_absolute_repo_path_and_the_makefile_knows_it():
    """`units-install`'s substitution source is what the units actually say.

    `UNIT_REPO_PATH` in the Makefile is the string the install-time `sed`
    replaces. If a unit's WorkingDirectory or Exec* line ever spelled the repo
    some other way, the rewrite would silently miss it and the installed unit
    would point at another box's tree.
    """
    assert Path(UNIT_REPO_PATH).is_absolute()
    assert BRAIN_UNIT.read_text().count(f"WorkingDirectory={UNIT_REPO_PATH}\n") == 1
    for unit in sorted(DEPLOY.glob("*.service")):
        for line in repo_path_lines(unit.read_text()):
            assert UNIT_REPO_PATH in line or "Hexapod" not in line, (
                f"{unit.name} names the repo some other way: {line}"
            )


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


def test_units_install_rewrites_the_repo_path_into_the_installed_units(
    tmp_path: Path, fake_bin: Path
):
    """The installed COPY points at the checkout it was installed from.

    Run for real, into a temp `UNIT_DIR`, from a temp checkout at a path that
    is NOT the committed one -- lower-case `repos`, which is what gx10-2 has --
    with a fake `systemctl` on `$PATH` so the `daemon-reload` at the end of the
    recipe touches nothing. Nothing of this box's own unit directory, home or
    systemd is involved.
    """
    repo = tmp_path / "repos" / "Hexapod"
    (repo / "deploy").mkdir(parents=True)
    for unit in sorted(DEPLOY.glob("*.service")):
        shutil.copy(unit, repo / "deploy" / unit.name)
    shutil.copy(MAKEFILE, repo / "Makefile")
    unit_dir = tmp_path / "units"
    home = tmp_path / "home"
    home.mkdir()

    done = subprocess.run(
        [
            "make",
            "-C",
            str(repo),
            "units-install",
            f"UNIT_DIR={unit_dir}",
            f"HOME={home}",
        ],
        env={"PATH": f"{fake_bin}:{os.environ.get('PATH', '')}", "HOME": str(home)},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stdout + done.stderr

    installed = sorted(unit_dir.glob("*.service"))
    assert [u.name for u in installed] == [u.name for u in sorted(DEPLOY.glob("*.service"))]

    brain = (unit_dir / "brain.service").read_text()
    assert f"WorkingDirectory={repo}\n" in brain
    assert f"ExecStartPre={repo}/deploy/wait-engine.sh tts\n" in brain
    assert f"ExecStartPre={repo}/deploy/wait-engine.sh stt\n" in brain

    for unit in installed:
        for line in repo_path_lines(unit.read_text()):
            assert UNIT_REPO_PATH not in line, (
                f"{unit.name} still points at the committed checkout: {line}"
            )

    # The mkdir the target exists for, done for real rather than read off the
    # recipe: systemd opens StandardOutput=append: before the first Exec line.
    assert (home / ".local" / "state" / "hexapod" / "log").is_dir()

    # The source units are untouched: the rewrite happens on the copy.
    assert (repo / "deploy" / "brain.service").read_text() == BRAIN_UNIT.read_text()


def test_units_install_rewrites_after_it_copies():
    """A sed before the `cp` would be overwritten by it."""
    recipe = make_recipe("units-install")
    copies = [i for i, ln in enumerate(recipe) if "deploy/*.service" in ln]
    seds = [i for i, ln in enumerate(recipe) if ln.startswith("sed ")]
    assert seds, "units-install must rewrite the repo path into the copy"
    assert min(copies) < min(seds)
    assert all("$(CURDIR)" in recipe[i] for i in seds)


def test_the_switch_has_a_make_target_in_both_directions():
    for target, arm in (("speech-local", "local"), ("speech-remote", "remote")):
        recipe = make_recipe(target)
        assert any("speech-arm.sh" in ln and arm in ln for ln in recipe)
        assert any("--dry-run" in ln for ln in recipe), f"{target} needs DRY=1"


def _remote_command(**overrides: str) -> str:
    """`make -n speech-remote ...`: the command the target would run."""
    got = subprocess.run(
        ["make", "-n", "speech-remote", *(f"{k}={v}" for k, v in overrides.items())],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert got.returncode == 0, got.stderr
    lines = [ln for ln in got.stdout.splitlines() if "speech-arm.sh" in ln]
    assert len(lines) == 1, got.stdout
    return lines[0]


def test_the_remote_arm_takes_its_address_from_speech_host():
    """Moving speech to another address is one variable, not an edit.

    THE DEFAULT IS THE SPEECH BOX'S LAN ADDRESS AND IS ASSERTED AGAINST THE
    MAKEFILE'S OWN VALUE, not against a literal retyped here: the point of the
    test is that `SPEECH_HOST` reaches the script and that `ARGS` beats it, and
    a second copy of the address in this file is a second thing to go stale.
    It had gone stale: this test asserted `--host 10.0.0.46` (gx10-2's address
    in task 17 Part C.3) and offered `192.168.200.2` as "the 200G fabric", and
    on 2026-10-08 the fabric cable is out and the speech box answers at
    10.0.0.45 (task 147).
    """
    default = SPEECH_HOST_DEFAULT
    assert default and default != "", "the Makefile must name a default host"
    assert f"--host {default}" in _remote_command()
    assert f"--host {FIXTURE_HOST}" in _remote_command(SPEECH_HOST=FIXTURE_HOST)
    #: AND THE DEFAULT IS NOT THE DEAD FABRIC. The /30 came out on
    #: 2026-10-07/08; a default of `192.168.200.x` would write an unreachable
    #: address into brain.env on a bare `make speech-remote` and the brain's
    #: barrier would wait 600 s on nothing.
    assert not default.startswith("192.168.200."), default


def test_the_makefile_and_the_script_name_the_same_default_host():
    """TWO FILES CARRY THE REMOTE DEFAULT AND THEY MUST AGREE.

    `make speech-remote` passes `--host $(SPEECH_HOST)` explicitly, so the
    Makefile's value is what a `make` user gets; a hand run of
    `deploy/speech-arm.sh remote` with no flag gets the script's own
    `REMOTE_HOST` default. Two spellings of one address is how one of them goes
    stale -- which is how `10.0.0.46` survived in both after the box moved to
    `10.0.0.45` (task 147, 2026-10-08). Neither is read from `brain.env`, and
    deliberately: this script is the WRITER of those keys, so reading the
    address out of the file it exists to set would be circular (its header says
    so, and `tools/quiet_gate.py`'s clause 4, which is a READER, does read it).
    """
    assert SCRIPT_REMOTE_DEFAULT == SPEECH_HOST_DEFAULT, (
        SCRIPT_REMOTE_DEFAULT, SPEECH_HOST_DEFAULT)
    #: And neither is on the dead /30.
    assert not SCRIPT_REMOTE_DEFAULT.startswith("192.168.200."), SCRIPT_REMOTE_DEFAULT


def test_args_still_reaches_the_switch_and_wins_over_speech_host():
    """The script takes the last --host it is given, so ARGS is last on the line."""
    cmd = _remote_command(SPEECH_HOST=FIXTURE_HOST, ARGS="--host 192.0.2.99")
    assert cmd.index(f"--host {FIXTURE_HOST}") < cmd.index("--host 192.0.2.99")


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
    # THE SCRIPT'S OWN DEFAULT, READ, NOT RETYPED. This test asserted
    # `10.0.0.46` until 2026-10-08 and that address had moved to `10.0.0.45`
    # (task 147): a literal here is a second copy of a live value, and the
    # property under test is that a bare `remote` writes the three keys at ONE
    # host, whatever that host is.
    host = SCRIPT_REMOTE_DEFAULT
    assert sum(f"BRAIN_VOICE_STT_URL=ws://{host}:18801/v1/realtime" in ln for ln in edits) == 1
    assert sum(f"BRAIN_VOICE_TTS_URL=http://{host}:8013" in ln for ln in edits) == 1
    assert sum(f"BRAIN_TIER_B_URL=http://{host}:8004" in ln for ln in edits) == 1
    assert not any("BRAIN_TIER_A_URL" in ln for ln in edits), "Tier A stays on this box"


def test_speech_host_writes_the_three_urls_at_that_address(
    tmp_path: Path, env_file: Path, fake_bin: Path
):
    """The fabric address reaches the script through the env, and only the
    three keys move with it."""
    got = run_script(
        SPEECH_ARM,
        "remote",
        "--dry-run",
        env_file=env_file,
        home=tmp_path,
        PATH=f"{fake_bin}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        SPEECH_HOST=FIXTURE_HOST,
    )
    assert got.returncode == 0, got.stderr
    edits = [ln for ln in got.stdout.splitlines() if ln.startswith("would: sed -i")]
    assert len(edits) == 3
    assert (
        sum(f"BRAIN_VOICE_STT_URL=ws://{FIXTURE_HOST}:18801/v1/realtime" in ln for ln in edits) == 1
    )
    assert sum(f"BRAIN_VOICE_TTS_URL=http://{FIXTURE_HOST}:8013" in ln for ln in edits) == 1
    assert sum(f"BRAIN_TIER_B_URL=http://{FIXTURE_HOST}:8004" in ln for ln in edits) == 1
    assert not any("BRAIN_TIER_A_URL" in ln for ln in edits), "Tier A stays on this box"
    # The operator can read the host off the output without opening the file.
    assert f"host={FIXTURE_HOST}" in got.stdout


def test_the_host_flag_beats_speech_host_which_beats_the_older_name(
    tmp_path: Path, env_file: Path, fake_bin: Path
):
    path = f"{fake_bin}:{os.environ.get('PATH', '/usr/bin:/bin')}"

    def host_of(*args: str, **env: str) -> str:
        got = run_script(
            SPEECH_ARM,
            "remote",
            "--dry-run",
            *args,
            env_file=env_file,
            home=tmp_path,
            PATH=path,
            **env,
        )
        assert got.returncode == 0, got.stderr
        return re.search(r"host=(\S+)", got.stdout).group(1)

    assert host_of(SPEECH_REMOTE_HOST="192.0.2.77") == "192.0.2.77"
    assert host_of(SPEECH_HOST=FIXTURE_HOST, SPEECH_REMOTE_HOST="192.0.2.77") == FIXTURE_HOST
    assert host_of("--host", "192.0.2.99", SPEECH_HOST=FIXTURE_HOST) == "192.0.2.99"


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


# ----------------------------------------------- task 21 Part D.1: the stop
#
# `stt-nemo-speech` cost 60 s and ended `failed (Result: timeout)` on every
# stop, because the engine catches SIGTERM and does not finish its shutdown
# while a client socket is open, so systemd's escalation to SIGKILL is what
# ends it (task 19 B.2's journal; the disassembly of the serve path is quoted
# in the unit header -- one handler for SIGINT and SIGTERM both). The unit now
# asks with SIGINT and lets the escalation happen at 10 s instead of 60. These
# pin the three lines that make that true, so an edit cannot quietly put the
# minute back; the numbers themselves are measured by
# bench/21/partD/measure_stt_stop.sh, which this suite does not run (it starts
# and stops a real unit).

STT_UNIT = DEPLOY / "stt-nemo-speech.service"


def _directive(unit_text: str, name: str) -> list[str]:
    return [
        line.split("=", 1)[1].strip()
        for line in unit_text.splitlines()
        if line.startswith(f"{name}=")
    ]


def test_the_stt_unit_asks_the_engine_to_stop_before_systemd_kills_it():
    """An ExecStop that sends the signal the vendor documents, by PID."""
    stop = _directive(STT_UNIT.read_text(), "ExecStop")
    assert stop == ["-/bin/kill -INT $MAINPID"], stop
    # `-` so a race with an already-exited process is not a failed stop, and
    # $MAINPID because CLAUDE.md's rule is to stop a process by PID, never by
    # pattern.
    assert stop[0].startswith("-"), "a stop must not fail on an already-dead engine"


def test_the_stt_stop_timeout_is_bounded_and_says_why():
    """60 s is a minute of every arm switch; 10 s is 2.5x the longest stop
    that ever completed (under 4 s, bench/09/partB/10-smoke-serve.txt)."""
    text = STT_UNIT.read_text()
    timeouts = _directive(text, "TimeoutStopSec")
    assert timeouts == ["10"], timeouts
    header = text.split("[Unit]", 1)[0]
    for reason in ("THE STOP", "SIGKILL", "bench/21/partD/measure_stt_stop.sh"):
        assert reason in text, f"the unit does not say {reason!r}"
    assert "60 s" in header or "60 s" in text


def test_the_stt_unit_does_not_paper_over_the_kill_with_a_success_status():
    """`SuccessExitStatus=SIGKILL` cannot clear `Result=timeout` -- the
    escalation sets it -- and it would make an OOM kill a success, so
    `Restart=on-failure` would stop bringing the microphone back."""
    text = STT_UNIT.read_text()
    assert not _directive(text, "SuccessExitStatus")
    assert _directive(text, "Restart") == ["on-failure"]


def test_the_stop_measurement_script_ships_and_is_executable():
    """The unit change is written here; the measurement is run by hand."""
    script = REPO_ROOT / "bench" / "21" / "partD" / "measure_stt_stop.sh"
    assert script.is_file()
    assert os.access(script, os.X_OK)
    text = script.read_text()
    assert "systemctl --user stop" in text
    assert "--yes" in text, "a script that starts a unit asks first"


# ---------------------------------------- 243: the Tier A barrier and its clock
#
# Brief 243. `deploy/brain.service` had no readiness barrier on Tier A: step 0
# counted two `wait-engine.sh` ExecStartPre entries on the LOADED unit, tts and
# stt, and the loaded, live-tree and `origin/main` copies were byte-identical.
# `After=tier-a-vllm.service` orders the engine first but does not wait for it
# to ANSWER, and under the remote speech arm the TTS and STT barriers clear
# against gx10-2 while this box's Tier A is still loading its model (n=3 cold
# loads, 532-543 s). The brain came up and dropped its first turns into an
# engine that was not there.
#
# Two things are pinned below, and they are the two a future edit can break
# independently:
#
#   * THE THREE BARRIERS, IN CHAIN ORDER, AND THE CLOCK THAT PAYS FOR THEM.
#     systemd charges the whole ExecStartPre chain to one `TimeoutStartSec`, so
#     the count and the timeout have to move together; 243 raised it 1260 ->
#     1860 and 265 raised it 1860 -> 2676 with the bound. The pin derives the
#     expected timeout FROM THE BARRIERS IT COUNTS,
#     so removing a barrier or adding a fourth without touching the directive
#     fails. Modelled on item 149's `RuntimeDirectory` pin
#     (`tests/rules/test_body_gaze_relay.py`,
#     `test_the_default_path_is_out_of_the_brains_own_runtime_directory`): the
#     TRACKED unit is read and asserted on rather than described, because "the
#     unit declares it" is the premise the whole item rests on.
#   * TIER A'S URL RESOLUTION, through fixture env files in a `tmp_path`.
#     THIS REPLACES THE ARM BRIEF 243 ASKED FOR, which was resolution driven
#     against a fake `docker inspect`. 243's decision 1 made that the wrong
#     test: the barrier resolves Tier A through `BRAIN_TIER_A_URL`, the key the
#     BRAIN itself dials, not through the container's argv, so that it barriers
#     on what the brain will actually reach. There is no `docker` call in the
#     path under test and a fake one would pin a mechanism that is deliberately
#     absent. The real resolution order is three-deep and first-hit-wins, and
#     each of its three levels plus a malformed value is driven here.
#
# The nominal is READ from the script, never retyped: it is the barrier's own
# `tries=`, and if that default ever moves, this arithmetic has to follow.
# Note that it is PROBES and not SECONDS -- 872 probes is ~877 s against
# loopback Tier A, up to ~2616 s against an unreachable LAN host -- so 2676 is
# a nominal convention and not a worst case. The unit says so at
# `TimeoutStartSec`.
#
# TASK 265 DERIVED THE BOUND, 600 -> 872 PROBES. The figures below are that
# derivation's two constants, and both are citations rather than opinions:
# `docs/results/265-the-barrier-bound-from-the-measured-loads.md` section 2
# (the population, n=42, and its max) and section 1.2 (the rule, committed
# before the population was measured). They live here so that LOWERING the
# barrier's `tries=` back under the rule is a red test and not a quiet edit.

TIMEOUT_SLACK_S = 60

#: Wall seconds a probe costs against a loopback REFUSAL: 5.4 ms of connect
#: plus the 1 s interval. 243 section 2.7 measured 603.6 s for 600 probes on
#: this box; 603.6 / 600 = 1.006. Not the LAN cost, which is the full `-m 2`.
PROBE_WALL_COST_S = 603.6 / 600

#: The worst cold load in the record, `docs/results/265` section 2: container
#: `StartedAt` -> the engine's own `Application startup complete`, over the 42
#: served cold loads in the engine log. A MEASUREMENT, frozen here on purpose.
WORST_COLD_LOAD_S = 584.464

#: The rule, written before the figures (`docs/results/265` section 1.2):
#: `ceil(1.5 x max(P))`. Spelled as the arithmetic, not as its answer.
RULE_BOUND_S = math.ceil(1.5 * WORST_COLD_LOAD_S)


def _waiter_default_tries() -> int:
    """The `tries=` default out of `deploy/wait-engine.sh`, by name.

    872 since task 265, where it was derived from 42 measured cold loads; 600
    before that, where it was inherited. The VALUE is never written here.

    READ, NEVER RETYPED, like `SPEECH_HOST_DEFAULT` above. The per-barrier
    nominal is one number in one place; a copy here is a second thing to go
    stale, and the whole point of the pin below is that the unit's arithmetic
    cannot drift from the barrier's.
    """
    found = re.findall(r"^tries=(\d+)$", WAIT_ENGINE.read_text(), re.MULTILINE)
    assert len(found) == 1, f"one `tries=` default in wait-engine.sh, found {found}"
    return int(found[0])


def test_the_three_barriers_are_in_chain_order_and_the_timeout_pays_for_them():
    """Tier A, then tts, then stt -- and `TimeoutStartSec` = 3 x 600 + 60.

    ORDER IS CHAIN ORDER, which is what the unit's own START ORDER comment
    already keeps the two speech barriers in. It is not about wall time: the
    engines come ready roughly together, so whichever barrier runs first
    absorbs the wait and the rest clear on their first probe. It is about which
    engine a refusal NAMES -- Tier A is the root of the chain, so a down chain
    is refused by the barrier naming the cause and not a symptom.

    THE ARITHMETIC IS DERIVED FROM THE BARRIERS THIS TEST COUNTS, not written
    out, so the failure mode the pin exists for is covered: a future edit that
    drops a barrier, or adds a fourth, without moving the directive fails here.
    """
    text = BRAIN_UNIT.read_text()
    barriers = [c for c in exec_start_pre(text) if "wait-engine.sh" in c]
    engines = [c.split()[1] for c in barriers]
    assert engines == ["tier-a", "tts", "stt"], engines

    # Every barrier names an engine the script actually knows; a typo'd target
    # falls off `wait-engine.sh`'s `case` and exits 2 at start, not at verify.
    for engine in engines:
        assert engine in ENGINES, f"{engine} is not one of {ENGINES}"

    nominal = _waiter_default_tries()
    # 872 since 265, where it was DERIVED; 600 before that, where it was
    # inherited. Pinned as a literal so that moving the bound is a deliberate
    # edit to this line and not a side effect somewhere else; what the bound
    # has to COVER is pinned separately, and by arithmetic, below.
    assert nominal == 872, nominal
    timeouts = _directive(text, "TimeoutStartSec")
    assert timeouts == [str(len(barriers) * nominal + TIMEOUT_SLACK_S)], (
        f"{len(barriers)} barriers x {nominal} + {TIMEOUT_SLACK_S} slack, "
        f"but the unit says TimeoutStartSec={timeouts}"
    )

    # AND THE DERIVATION IS WRITTEN DOWN BESIDE THE NUMBER. 243 moved 1260 ->
    # 1860, 265 moved it 1860 -> 2676; the arithmetic in the comment is what
    # the next reader lowers or raises it from, so a bare number is a
    # regression even when it is right.
    assert "872 + 872 + 872 + 60" in text
    assert "NOMINAL CONVENTION, NOT A WORST CASE" in text


def test_the_barrier_bound_covers_the_rule_over_the_measured_cold_loads():
    """`tries=` x 1.006 s must reach `ceil(1.5 x worst measured cold load)`.

    THIS IS THE ARM THE BOUND ITSELF HANGS ON, and it is the one 243 did not
    have. 243 inherited 600 probes and checked the margin by hand against five
    loads; 265 measured 42 and found the margin was 3.3%, not 8.8%, with the
    record's per-phase maxima already summing ABOVE the old bound. So the
    barrier's job is written here as arithmetic over two cited constants
    instead of as a number to trust:

        bound_wall = tries x PROBE_WALL_COST_S   >=   ceil(1.5 x max(P))

    READ, NEVER RETYPED, like the nominal above: `tries` comes out of
    `deploy/wait-engine.sh` by name, so this arm reds if the script's default
    is lowered back under the rule -- which is exactly the edit that would put
    a legitimate cold load back inside the barrier's reach. It reds against the
    pre-265 default (600 x 1.006 = 603.6 s < 877 s) and that is how it was
    checked.

    IT DOES NOT PIN THE PER-PROBE CEILING, which is 243's pin and is asserted
    where 243 put it; `--max-time` is untouched by 265.
    """
    tries = _waiter_default_tries()
    bound_wall_s = tries * PROBE_WALL_COST_S
    assert bound_wall_s >= RULE_BOUND_S, (
        f"{tries} probes x {PROBE_WALL_COST_S:.3f} s = {bound_wall_s:.1f} s of "
        f"bound, but the rule over n=42 cold loads (worst "
        f"{WORST_COLD_LOAD_S} s) asks for {RULE_BOUND_S} s"
    )
    # And it is not absurdly over the rule either: a bound more than twice the
    # rule would be a number nobody derived. 265 applied 872, the smallest
    # probe count that reaches 877 s.
    assert bound_wall_s < 2 * RULE_BOUND_S, bound_wall_s


def test_the_unit_names_no_tier_a_address_either():
    """The addresses live in brain.env; 243's barrier must not re-pin one.

    `test_no_barrier_names_an_engine_address_in_the_unit` above covers the two
    speech ports by value. Tier A's live port is not written here on purpose --
    a fixture port is a thing to go stale (see FIXTURE_HOST) -- so this asserts
    the shape instead: no barrier line carries a scheme or a colon-port at all.
    """
    for command in exec_start_pre(BRAIN_UNIT.read_text()):
        if "wait-engine.sh" not in command:
            continue
        assert "://" not in command, f"an address is hard-coded in: {command}"
        assert not re.search(r":\d{2,5}\b", command), f"a port is in: {command}"


# -------------------------------------------- 243: Tier A's URL resolution
#
# Driven with `--print-url`, which probes nothing, against env files written
# into a `tmp_path`. The real `~/.config/hexapod/brain.env` is never read: it
# is mode 600 and holds BRAIN_TOKEN, and `run_script` above hands the script a
# bare environment with `BRAIN_ENV_FILE` pointed at the fixture.


def _tier_a_url(tmp_path: Path, env_text: str | None, **env: str):
    """`wait-engine.sh tier-a --print-url` over one fixture env file."""
    env_file = tmp_path / "brain.env"
    if env_text is None:
        env_file = tmp_path / "no-such-file.env"
    else:
        env_file.write_text(env_text)
        env_file.chmod(0o600)
    return run_script(
        WAIT_ENGINE, "tier-a", "--print-url", env_file=env_file, home=tmp_path, **env
    )


def test_tier_a_takes_the_explicit_health_knob_first(tmp_path: Path):
    """Level 1 of three: `BRAIN_TIER_A_HEALTH_URL` wins outright.

    It wins even against a service URL that is set and would derive a
    DIFFERENT url -- that is what "first hit wins" has to mean, and the knob
    exists for the engine that ever serves health somewhere other than its
    service address. Nothing needs it today.
    """
    got = _tier_a_url(
        tmp_path,
        f"BRAIN_TIER_A_HEALTH_URL=http://{FIXTURE_HOST}:9100/healthz\n"
        f"BRAIN_TIER_A_URL=http://{FIXTURE_HOST}:9999\n",
    )
    assert got.returncode == 0, got.stderr
    assert got.stdout.strip() == f"http://{FIXTURE_HOST}:9100/healthz"


@pytest.mark.parametrize(
    ("service_url", "health_url"),
    [
        # A BARE AUTHORITY on a non-default port: the common shape.
        (f"http://{FIXTURE_HOST}:18300", f"http://{FIXTURE_HOST}:18300/health"),
        # WITH A PATH, so `derive_health` is actually exercised rather than
        # having /health appended to something that happens to end at the
        # authority. The live arm's URL has a path on it.
        (f"http://{FIXTURE_HOST}:18300/v1", f"http://{FIXTURE_HOST}:18300/health"),
        (f"http://{FIXTURE_HOST}:18300/v1/", f"http://{FIXTURE_HOST}:18300/health"),
        # A query and a fragment are dropped with the path.
        (f"http://{FIXTURE_HOST}:18300/v1?k=1", f"http://{FIXTURE_HOST}:18300/health"),
        (f"http://{FIXTURE_HOST}:18300/v1#f", f"http://{FIXTURE_HOST}:18300/health"),
        # https survives; the scheme is carried, not assumed.
        (f"https://{FIXTURE_HOST}:18300/v1", f"https://{FIXTURE_HOST}:18300/health"),
    ],
)
def test_tier_a_derives_health_from_the_service_url(
    tmp_path: Path, service_url: str, health_url: str
):
    """Level 2 of three: only `BRAIN_TIER_A_URL` is set, /health is derived.

    This is the level the barrier runs at in production, and it is the reason
    243 chose the env route over the container's argv: the barrier waits on
    the address the BRAIN will dial, which is the invariant that matters for
    "a turn is answered, never dropped into an engine that is not there".

    The port here is the shape the live arm uses, on an RFC 5737 host that is
    not a box, so this can neither be read as a claim about where Tier A runs
    nor go stale with an address.
    """
    got = _tier_a_url(tmp_path, f"BRAIN_TIER_A_URL={service_url}\n")
    assert got.returncode == 0, got.stderr
    assert got.stdout.strip() == health_url


def test_tier_a_falls_back_to_the_scripts_own_literal_when_neither_key_is_set(
    tmp_path: Path,
):
    """Level 3 of three, both ways: an env file without the keys, and no file.

    The literal `http://127.0.0.1:8000` is the SCRIPT's fallback and not the
    brain's default -- 147 B.2 deleted `app.py`'s `DEFAULT_TIER_A_URL` and
    `config_from` now refuses to start without the key
    (`deploy/wait-engine.sh:121-133`). It is kept because a barrier must have
    something to probe, and one on the wrong port fails CLOSED.

    Brief 243's "never a literal" is satisfied by this being the only way to
    reach one: the unit's ExecStartPre names no address at all.
    """
    present = _tier_a_url(tmp_path, "BRAIN_PORT=18792\nBRAIN_TOKEN=not-a-real-token\n")
    assert present.returncode == 0, present.stderr
    assert present.stdout.strip() == "http://127.0.0.1:8000/health"

    absent = _tier_a_url(tmp_path, None)
    assert absent.returncode == 0, absent.stderr
    assert absent.stdout.strip() == "http://127.0.0.1:8000/health"


def test_a_tier_a_url_with_no_scheme_is_refused_and_prints_no_url(tmp_path: Path):
    """A malformed value: exit 2, and NOTHING on stdout.

    The empty-stdout half is the one that matters. `url="$(derive_health …)"
    || exit 2` leaves `url` empty on the failure path, and a barrier that went
    on to print or probe an empty URL would be a refusal wearing a
    measurement's clothes.
    """
    got = _tier_a_url(tmp_path, f"BRAIN_TIER_A_URL={FIXTURE_HOST}:18300\n")
    assert got.returncode == 2, got.stdout
    assert "no scheme" in got.stderr
    assert got.stdout.strip() == ""


def test_an_empty_tier_a_assignment_falls_back_rather_than_probing_nothing(
    tmp_path: Path,
):
    """`BRAIN_TIER_A_URL=` with no value is the DEFAULT argument, concretely.

    The unit's "WHY A SCRIPT AND NOT `${VAR}` IN THIS LINE" comment turns on
    this: systemd has no `${VAR:-default}` and treats an unset variable as an
    empty string, so `${BRAIN_TIER_A_URL}` on the ExecStartPre line would hand
    curl an EMPTY url -- a barrier that fails on a box that is fine. The script
    reaches its fallback instead.
    """
    got = _tier_a_url(tmp_path, "BRAIN_TIER_A_URL=\n")
    assert got.returncode == 0, got.stderr
    assert got.stdout.strip() == "http://127.0.0.1:8000/health"


def test_the_environment_beats_the_env_file_for_tier_a_too(tmp_path: Path):
    """Under systemd both are the same thing; a hand probe can override."""
    got = _tier_a_url(
        tmp_path,
        f"BRAIN_TIER_A_URL=http://{FIXTURE_HOST}:18300\n",
        BRAIN_TIER_A_URL=f"http://{FIXTURE_HOST}:19300",
    )
    assert got.returncode == 0, got.stderr
    assert got.stdout.strip() == f"http://{FIXTURE_HOST}:19300/health"


def test_the_last_tier_a_assignment_in_the_file_wins(tmp_path: Path):
    """systemd's EnvironmentFile= shape: last assignment wins, no shell.

    Pinned because the barrier reads the file ITSELF rather than relying on
    systemd having exported it, so the two have to agree on this.
    """
    got = _tier_a_url(
        tmp_path,
        f"BRAIN_TIER_A_URL=http://{FIXTURE_HOST}:18300\n"
        f"BRAIN_TIER_A_URL=http://{FIXTURE_HOST}:19300\n",
    )
    assert got.returncode == 0, got.stderr
    assert got.stdout.strip() == f"http://{FIXTURE_HOST}:19300/health"


# ------------------------------------------- task 243 amendment: the barrier's
# ------------------------------------------- own clock, and the probe's ceiling
#
# WHY THESE ARMS EXIST. `deploy/wait-engine.sh` reported `$((i * interval))` as
# the time it had waited: the sum of its own sleeps, which equals wall time only
# when every probe is instant -- i.e. never in the case the refusal exists for.
# On 2026-10-23 the tier-a barrier refused SEVEN times between 03:52:19Z and
# 05:03:15Z and printed "600 s" every time, against 603.6 s from systemd's own
# per-exec stamps (results 243 section 2.7). The error was small there because a
# closed loopback port refuses in ~6 ms; on the LAN arm, where a dropped SYN
# makes each probe cost its whole `--max-time`, the same line would print
# "600 s" against a true ~1806 s.
#
# NOTHING HERE CAN START A REAL ENGINE OR A REAL WAIT. Every arm puts a `curl`
# of its own first on `$PATH`, points the barrier at RFC 5737 TEST-NET-1 through
# `BRAIN_TIER_A_HEALTH_URL`, hands it a `BRAIN_ENV_FILE` under `tmp_path` so the
# real `~/.config/hexapod/brain.env` is never opened, and drives the script
# BARE -- `subprocess.run([script, ...])`, never a shell pipeline whose exit
# would be the last command's. The stub RECORDS ITS ARGV, and the arms assert on
# that recording: `--max-time` is pinned by reading what the probe was actually
# called with, not by grepping the script.
#
# WHY NO `gate_now` HERE. `tools/pytest_clock_shift` moves Python's calendar
# clock and not `time.monotonic` (`tools/pytest_clock_shift.py:89-90`), and
# these arms compare a DURATION the script computed from bash's `date -u +%s`
# against a DURATION measured with `time.monotonic`. A constant offset cancels
# out of both, so there is no two-clock-domain crossing to cure: `gate_now` is
# for a fixture that builds a STAMP a shell tool will read, which none of these
# do.

#: `in <N> s elapsed` on the refusal line, and `probe <i>, <N> s elapsed` on the
#: success line. Anchored on the word `elapsed`, which the pre-fix script does
#: not print at all: an arm below that silently matched `in 3 s (` would pin
#: nothing, so the pattern is deliberately one the unfixed script cannot satisfy.
_REFUSED_ELAPSED = re.compile(r"did not answer \S+ in (\d+) s elapsed")
_HEALTHY_ELAPSED = re.compile(r"healthy at \S+ \(probe (\d+), (\d+) s elapsed\)")

#: A `curl` that answers from the environment and never opens a socket.
#: `STUB_SLEEP` is how long the probe BLOCKS, which is what makes the loop
#: counter and the wall clock diverge; `STUB_SUCCEED_ON` is the probe number it
#: finally answers on. Written for `/bin/sh`, with every expansion defaulted
#: because the stub runs with no `set -u` of its own.
_CURL_STUB = """#!/bin/sh
printf '%s\\n' "$*" >> "$STUB_ARGV_LOG"
sleep "${STUB_SLEEP:-0}"
n=$(wc -l < "$STUB_ARGV_LOG")
if [ -n "${STUB_SUCCEED_ON:-}" ] && [ "$n" -ge "${STUB_SUCCEED_ON}" ]; then
    exit 0
fi
exit 1
"""


@pytest.fixture
def probe_stub(tmp_path: Path):
    """A `curl` first on `$PATH` that records its argv and never dials."""
    bin_dir = tmp_path / "stub-bin"
    bin_dir.mkdir()
    stub = bin_dir / "curl"
    stub.write_text(_CURL_STUB)
    stub.chmod(0o755)
    log = tmp_path / "curl-argv.log"
    log.write_text("")
    return bin_dir, log


def _run_barrier(
    tmp_path: Path,
    probe_stub,
    *args: str,
    sleep: str = "0",
    succeed_on: str = "",
    timeout: float = 60.0,
) -> tuple[subprocess.CompletedProcess, float, list[str]]:
    """Drive `wait-engine.sh tier-a` bare, with the probe stubbed.

    Returns the completed process, the wall seconds the run took measured with
    `time.monotonic` (NOT a calendar clock), and the stub's recorded argv lines.
    """
    bin_dir, log = probe_stub
    env = {
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        "HOME": str(tmp_path),
        # Never the real file: this one holds nothing and is read instead.
        "BRAIN_ENV_FILE": str(tmp_path / "absent.env"),
        # Unroutable by construction, and the stub would not dial it anyway.
        "BRAIN_TIER_A_HEALTH_URL": f"http://{FIXTURE_HOST}:18300/health",
        "STUB_ARGV_LOG": str(log),
        "STUB_SLEEP": sleep,
        "STUB_SUCCEED_ON": succeed_on,
    }
    t0 = time.monotonic()
    got = subprocess.run(
        [str(WAIT_ENGINE), "tier-a", *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    wall = time.monotonic() - t0
    lines = [ln for ln in log.read_text().splitlines() if ln.strip()]
    return got, wall, lines


def test_the_barrier_in_these_arms_never_reaches_a_real_engine(
    tmp_path: Path, probe_stub
):
    """THE CONTROL, with its denominator: every probe went to the stub.

    An arm that asserted the figures while the barrier quietly talked to the
    live engine on :18300 would be measuring the box, not the script. The stub
    records one line per call, so `3 tries -> 3 recorded calls` is the proof
    that the real `curl` was never the one that ran.
    """
    got, _, lines = _run_barrier(tmp_path, probe_stub, "--tries", "3", "--interval", "0")
    assert got.returncode == 1, got.stderr
    assert len(lines) == 3, lines
    assert all(f"http://{FIXTURE_HOST}:18300/health" in ln for ln in lines), lines


def test_every_probe_carries_an_explicit_max_time_ceiling(tmp_path: Path, probe_stub):
    """`--max-time` on EVERY probe, read off what the probe was called with.

    A readiness barrier is a BOUND (CLAUDE.md, task 108): past it the unit fails
    and `Restart=on-failure` brings it back. A probe with no ceiling of its own
    can hold an `ExecStartPre` open indefinitely against a hung endpoint, which
    is not a bound at all. Pinned by the stub's argv rather than by grepping the
    script, so a ceiling that is present in the source but not passed to the
    process cannot satisfy it.
    """
    got, _, lines = _run_barrier(tmp_path, probe_stub, "--tries", "4", "--interval", "0")
    assert got.returncode == 1, got.stderr
    assert len(lines) == 4, lines
    for ln in lines:
        assert "--max-time 2" in ln, ln


def test_the_ceiling_is_the_probe_timeout_and_not_a_literal(tmp_path: Path, probe_stub):
    """`--probe-timeout N` reaches the probe as `--max-time N`."""
    got, _, lines = _run_barrier(
        tmp_path, probe_stub, "--once", "--probe-timeout", "7"
    )
    assert got.returncode == 1, got.stderr
    assert len(lines) == 1, lines
    assert "--max-time 7" in lines[0], lines[0]
    assert "--max-time 2" not in lines[0], lines[0]


def test_the_refusal_reports_the_clock_and_not_the_sum_of_its_sleeps(
    tmp_path: Path, probe_stub
):
    """THE ARM THE AMENDMENT ASKS FOR: the counter and the clock DIVERGE.

    The stub blocks 1.5 s, longer than `--interval 1`, so with 3 tries the loop
    arithmetic `i * interval` is **3** while the wall clock is about
    `3 * 1.5 + 2 * 1 = 6.5` s. The pre-fix script printed the 3. The assertions
    are two-sided: the figure must be at least the blocking time (so the counter
    cannot satisfy it) and no more than the measured wall plus a second (so a
    raw epoch second, or the stamp itself, cannot satisfy it either).
    """
    got, wall, lines = _run_barrier(
        tmp_path, probe_stub, "--tries", "3", "--interval", "1", sleep="1.5"
    )
    assert got.returncode == 1, got.stderr
    assert len(lines) == 3, lines
    m = _REFUSED_ELAPSED.search(got.stderr)
    assert m is not None, got.stderr
    reported = int(m.group(1))
    assert reported >= 6, (reported, wall, got.stderr)
    assert reported <= wall + 1, (reported, wall, got.stderr)
    # The COUNT is still beside the clock: they are different quantities and
    # the line names both. `3 probes at 1 s` is not `3 s`.
    assert "3 probes at 1 s" in got.stderr, got.stderr


def test_the_elapsed_figure_is_the_clock_when_the_counter_says_zero(
    tmp_path: Path, probe_stub
):
    """The sharpest mutant: `i * interval` is **0** and the wall is ~2.1 s.

    With `--interval 0` the sum of the sleeps is zero no matter how long the
    probes took, so the pre-fix line read "in 0 s" -- a barrier reporting that
    it waited no time at all after waiting. Nothing about the loop counter can
    produce the figure this asserts.
    """
    got, wall, lines = _run_barrier(
        tmp_path, probe_stub, "--tries", "3", "--interval", "0", sleep="0.7"
    )
    assert got.returncode == 1, got.stderr
    assert len(lines) == 3, lines
    m = _REFUSED_ELAPSED.search(got.stderr)
    assert m is not None, got.stderr
    reported = int(m.group(1))
    assert reported >= 2, (reported, wall, got.stderr)
    assert reported <= wall + 1, (reported, wall, got.stderr)


def test_the_success_line_reports_the_clock_too(tmp_path: Path, probe_stub):
    """The cleared barrier says how long it waited, beside the probe number.

    This is the figure the live arm wanted and did not have: on 2026-10-23 the
    tier-a barrier cleared on probe 407 and `brain.log` recorded the 407 but not
    the 408.6 s (results 243 section 2.7). The probe number is a count of
    attempts; the seconds are the brain's absence.
    """
    got, wall, lines = _run_barrier(
        tmp_path, probe_stub, "--tries", "9", "--interval", "0",
        sleep="0.5", succeed_on="3",
    )
    assert got.returncode == 0, got.stderr
    assert len(lines) == 3, lines
    m = _HEALTHY_ELAPSED.search(got.stdout)
    assert m is not None, got.stdout
    assert int(m.group(1)) == 3, got.stdout
    reported = int(m.group(2))
    assert reported >= 1, (reported, wall, got.stdout)
    assert reported <= wall + 1, (reported, wall, got.stdout)


def test_the_timeout_path_still_exits_nonzero_and_names_its_subject(
    tmp_path: Path, probe_stub
):
    """THE CONTRACT THIS CHANGE MUST NOT MOVE, pinned because it is load-bearing.

    `exit 1` past the bound is what makes this a barrier: the start fails and
    `Restart=on-failure` (`deploy/brain.service`) brings the unit back. A
    timeout silently converted into `exit 0` would start the brain against a
    dead engine, which is the whole fault task 243 exists to remove. This arm
    was GREEN on the unfixed script and pins nothing new; it is here so that the
    clock change cannot take the contract with it.
    """
    got, _, _ = _run_barrier(tmp_path, probe_stub, "--once")
    assert got.returncode == 1, (got.returncode, got.stdout, got.stderr)
    assert got.stdout == "", got.stdout
    assert "did not answer" in got.stderr, got.stderr
    assert f"http://{FIXTURE_HOST}:18300/health" in got.stderr, got.stderr
    assert "refusing to start" in got.stderr, got.stderr
    assert "tier-a" in got.stderr, got.stderr


def test_the_help_text_survived_the_header_edit(tmp_path: Path):
    """`usage ()` prints `sed -n '2,30p'` OF ITS OWN SOURCE.

    The amendment's explanatory paragraph was first written into the header and
    pushed the Exit-status block out of that range, so `--help` truncated
    mid-sentence with no test to notice. The paragraph now sits BELOW the
    banner. This pins the coupling: any future comment inserted above line 30
    silently rewrites the help text.
    """
    got = subprocess.run(
        [str(WAIT_ENGINE), "--help"],
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
             "HOME": str(tmp_path),
             "BRAIN_ENV_FILE": str(tmp_path / "absent.env")},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert got.returncode == 0, got.stderr
    assert got.stderr == "", got.stderr
    assert "Exit status:" in got.stdout, got.stdout
    assert "the engine answered /health" in got.stdout, got.stdout
    assert "--print-url" in got.stdout, got.stdout
