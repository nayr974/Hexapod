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
#     1860. The pin derives the expected timeout FROM THE BARRIERS IT COUNTS,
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
# The nominal 600 is READ from the script, never retyped: it is the barrier's
# own `tries=`, and if that default ever moves, this arithmetic has to follow.
# Note that it is 600 PROBES and not 600 s -- ~603 s against loopback Tier A,
# up to ~1806 s against an unreachable LAN host -- so 1860 is a nominal
# convention and not a worst case. The unit says so at `TimeoutStartSec`.

TIMEOUT_SLACK_S = 60


def _waiter_default_tries() -> int:
    """`tries=600` out of `deploy/wait-engine.sh`, by name.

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
    assert nominal == 600, nominal  # the tested shape; see the section note
    timeouts = _directive(text, "TimeoutStartSec")
    assert timeouts == [str(len(barriers) * nominal + TIMEOUT_SLACK_S)], (
        f"{len(barriers)} barriers x {nominal} + {TIMEOUT_SLACK_S} slack, "
        f"but the unit says TimeoutStartSec={timeouts}"
    )

    # AND THE DERIVATION IS WRITTEN DOWN BESIDE THE NUMBER. 243 moved 1260 ->
    # 1860; the arithmetic in the comment is what the next reader lowers or
    # raises it from, so a bare number is a regression even when it is right.
    assert "600 + 600 + 600 + 60" in text
    assert "NOMINAL CONVENTION, NOT A WORST CASE" in text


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
