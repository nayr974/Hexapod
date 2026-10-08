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

import os
import re
import shutil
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
    """Both readiness barriers are `wait-engine.sh <engine>`, tts then stt.

    Task 20 on gx10-2 loosened this to skip the prefix (its checkout is
    lower-case `repos`); task 19 replaced that with the comparison below,
    which holds on both boxes because it checks the committed string.
    The absolute prefix is the one the committed units carry (gx10-1's
    checkout), NOT this test run's `REPO_ROOT`: a checkout at another path
    installs rewritten copies (see the units-install test below), and the file
    in git keeps saying what it says.
    """
    barriers = [c for c in exec_start_pre(BRAIN_UNIT.read_text()) if "wait-engine.sh" in c]
    assert len(barriers) == 2, "the brain unit should have exactly two engine barriers"
    assert barriers[0].split() == [f"{UNIT_REPO_PATH}/deploy/wait-engine.sh", "tts"]
    assert barriers[1].split() == [f"{UNIT_REPO_PATH}/deploy/wait-engine.sh", "stt"]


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
