"""`deploy/perception.service`: what task 31 Part A.3 asked the unit to be.

The brief: "the unit: `deploy/perception.service` on gx10-1, after the brain's
unit, with the same env-file pattern, a `uv` venv, no system Python; started by
hand for the measurements and `enable`d only in Part E."

Each of those five is one assertion here, plus the two that matter more than the
shape: the unit must not be able to raise the pull rate past what the Pi was
measured tolerating, and the key that arms the app-restart POST must ship OFF in
the committed template. Offline; no systemd, no robot.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UNIT = REPO_ROOT / "deploy" / "perception.service"
ENV_EXAMPLE = REPO_ROOT / "deploy" / "perception.env.example"
BRAIN_UNIT = REPO_ROOT / "deploy" / "brain.service"


def directives(text: str, key: str) -> list[str]:
    return [
        line.split("=", 1)[1].strip()
        for line in text.splitlines()
        if line.startswith(f"{key}=")
    ]


def test_the_unit_ships_and_systemd_would_parse_its_sections():
    text = UNIT.read_text()
    for section in ("[Unit]", "[Service]", "[Install]"):
        assert f"\n{section}\n" in text, section


def test_it_is_ordered_after_the_brains_unit_but_does_not_depend_on_it():
    """After=, never Requires=.

    The fault line's whole purpose is to record a dark camera that nothing else
    notices; a perception that only runs when the brain is healthy would have
    been silent through the fourteen-hour fault of 2026-09-11. And perception
    must never be able to take the brain down.
    """
    text = UNIT.read_text()
    after = " ".join(directives(text, "After"))
    assert "brain.service" in after
    assert not directives(text, "Requires")
    assert not directives(text, "BindsTo")
    assert not directives(text, "PartOf")


def test_it_runs_under_uv_and_never_the_system_python():
    """CLAUDE.md: "Use `uv` virtual environments ... Never install into the
    system Python"."""
    exec_start = directives(UNIT.read_text(), "ExecStart")
    assert len(exec_start) == 1
    command = exec_start[0]
    assert command.startswith("/home/ryan/.local/bin/uv run ")
    assert command.endswith(" perception-tick")
    assert "/usr/bin/python" not in command
    assert "python3" not in command


def test_the_decoders_are_a_pinned_overlay_and_not_a_workspace_dependency():
    """`--with`, so the live brain's .venv and uv.lock are not changed.

    perception/pyproject.toml declares no runtime dependencies for this reason;
    the extras there name the same wheels, and the two must agree.
    """
    command = directives(UNIT.read_text(), "ExecStart")[0]
    withs = re.findall(r"--with (\S+)", command)
    assert withs, "the decoders come in as an overlay"
    names = {w.split("==")[0] for w in withs}
    assert names == {"nvidia-nvimgcodec-cu13", "opencv-python-headless",
                     "tensorrt", "cuda-python"}
    assert all("==" in w for w in withs), "pinned to what was measured"

    pyproject = (REPO_ROOT / "perception" / "pyproject.toml").read_text()
    assert "dependencies = []" in pyproject
    for name in names:
        assert name in pyproject, f"{name} is not named in perception's extras"


def test_the_gpu_inference_runtime_is_in_the_overlay_and_onnxruntime_gpu_is_not():
    """Task 31 Part C's precondition, and CLAUDE.md's one forbidden wheel.

    Part B.6's live check ran the whole tick on the CPU execution provider --
    the overlay carried the two decoders and no inference runtime, so the tick
    logged "CUDAExecutionProvider is not in available provider names" and no
    latency from that run was usable. TensorRT is what goes in, because it beat
    the CUDA EP at both input sizes and for both models (results 31 B.1.4) and
    because it needs neither `onnxruntime-gpu` nor cuDNN.

    `onnxruntime-gpu` must never appear on this line: it installs over the same
    `onnxruntime` package directory `brain/pyproject.toml` puts CPU
    `onnxruntime` in for the live brain's Silero VAD and bge-small (CLAUDE.md,
    "Never `uv sync --all-extras` on a box serving the brain").
    """
    command = directives(UNIT.read_text(), "ExecStart")[0]
    withs = re.findall(r"--with (\S+)", command)
    names = {w.split("==")[0] for w in withs}
    assert "tensorrt" in names, "the tick must not run inference on the CPU EP"
    assert "cuda-python" in names, "TensorRTRunner needs cuda.bindings.runtime"
    assert "onnxruntime-gpu" not in names
    assert "onnxruntime" not in names


def test_it_reads_its_env_file_the_way_the_brains_unit_does():
    unit = UNIT.read_text()
    files = directives(unit, "EnvironmentFile")
    assert files == ["-/home/ryan/.config/hexapod/perception.env"]
    # The same shape as the brain's, outside the repository, optional.
    brain_files = directives(BRAIN_UNIT.read_text(), "EnvironmentFile")
    assert brain_files[0].startswith("-/home/ryan/.config/hexapod/")
    assert ENV_EXAMPLE.is_file()


def test_the_committed_template_ships_the_restart_disarmed():
    """The one key that lets this process change the robot is off by default."""
    env = ENV_EXAMPLE.read_text()
    assert "PERCEPTION_ALLOW_APP_RESTART=0" in env
    assert "PERCEPTION_ALLOW_APP_RESTART=1" not in env
    # The template ships the rate the encoder was measured sustaining (results
    # 38 window 4: jpeg_sink 14.70 Hz at 1080p), raised from 8 by task 40 A.1.
    assert "PERCEPTION_PULL_HZ=15" in env
    assert "PERCEPTION_PULL_HZ=8" not in env
    # The other half of "one number in two files" -- that this literal equals
    # ingest_head.MAX_PULL_HZ -- is asserted in tests/rules/test_perception_ingest.py,
    # which may import perception; this file deliberately imports nothing.


#: A secret-shaped NAME assigned a NON-EMPTY value: `X_TOKEN=abc123`,
#: `api-key: hunter2`, or the same line commented out -- a commented-out key
#: is still a leaked key. The name must END in one of the four words, so
#: `..._MAX_TOKENS=8` is a count, not a credential.
#:
#: WHY THIS IS A REGEX AND NOT `key in env.upper()`. The old scan uppercased
#: the whole file and substring-matched, so the PROSE tripped it:
#: `perception.env.example:276` says "bills 3,615 prompt tokens on both",
#: and "TOKENS" contains "TOKEN". There is no secret in that file. A scan that
#: fires on the word `tokens` in a comment teaches the reader to reword
#: comments, which leaves it exactly as blind to a real key as it was.
#:
#: The old scan also carried `.replace("BRAIN_TOKEN", "")`. That exempted ONE
#: spelling of one legitimately-named variable -- `deploy/brain.env.example:55`,
#: `BRAIN_TOKEN=`, which ships EMPTY -- by deleting the string, which also
#: blinded the scan to a real `BRAIN_TOKEN=<secret>` and did nothing for
#: `CONSOLE_TOKEN=` (`brain.env.example:931`) or `BRAIN_VOICE_TOKEN=`
#: (`:490`). This rule covers all three on their merits: a declared-but-empty
#: key is a template, a key with a value is a secret. (INFERRED: `BRAIN_TOKEN`
#: has never appeared in `perception.env.example` -- `git log -S` over its
#: whole history is empty -- so the `.replace` was carried in from the brain's
#: template at birth, task 31 A, and has been dead here ever since.)
SECRET_ASSIGNMENT = re.compile(
    r"^[ \t]*#?[ \t]*([A-Za-z0-9_.-]*(?:TOKEN|KEY|SECRET|PASSWORD))"
    r"[ \t]*[=:][ \t]*(\S[^\n]*)$",
    re.IGNORECASE | re.MULTILINE,
)

#: The real prose of `deploy/perception.env.example:276`, verbatim. The
#: negative case: this must NOT be read as a secret, and the comment is not to
#: be reworded to suit a scanner.
PROSE_WITH_THE_WORD_TOKENS = (
    "# bills 3,615 prompt tokens on both, in 3.54 s on Tier A and 2.26 s on Tier B\n"
)

#: The positive case: a scanner that cannot catch a planted secret is worse
#: than the one it replaced.
PLANTED_SECRET = "X_TOKEN=abc123\n"


def secret_assignments(text: str) -> list[str]:
    """Every line of `text` that assigns a secret-shaped name a value."""
    return [m.group(0).strip() for m in SECRET_ASSIGNMENT.finditer(text)]


def test_the_env_example_holds_no_secret():
    """The committed template declares its keys; it must never carry a value.

    Read the file, not the test's name: `perception.env.example` names TWO
    secret-shaped keys, `#PERCEPTION_PI_SSH_KEY=` at :141 and
    `#PERCEPTION_SEV_KEY=` at :368, each commented out and EMPTY (the first
    arrived with brief 275's rung 2 and moved the second from :283; both line
    numbers re-resolved against the file after that edit). Nothing in it is
    assigned a credential.
    """
    assert secret_assignments(ENV_EXAMPLE.read_text()) == []


def test_seen_to_fail_the_scan_catches_a_planted_secret_and_spares_the_prose():
    """Both halves of the scan, each shown doing its job once.

    The planted line is a secret the OLD scan would also have caught; the
    prose is the line the old scan caught WRONGLY, and it is the real text of
    `deploy/perception.env.example:276`, read back off disk so it cannot drift
    from the file it is quoting.
    """
    # The positive: a planted secret is found, in a file that is otherwise clean.
    planted = ENV_EXAMPLE.read_text() + PLANTED_SECRET
    assert secret_assignments(planted) == ["X_TOKEN=abc123"]

    # The negative: the prose is not a secret, and is still in the file.
    assert PROSE_WITH_THE_WORD_TOKENS in ENV_EXAMPLE.read_text(), "line 276 moved"
    assert secret_assignments(PROSE_WITH_THE_WORD_TOKENS) == []
    # ... and it is exactly what the old scan died on.
    assert "TOKEN" in PROSE_WITH_THE_WORD_TOKENS.upper()

    # A legitimately-named key that ships EMPTY is a template, not a secret --
    # which is what `.replace("BRAIN_TOKEN", "")` was reaching for.
    assert secret_assignments("BRAIN_TOKEN=\nCONSOLE_TOKEN=\n#PERCEPTION_SEV_KEY=\n") == []
    # ... and the same name WITH a value is caught, which the `.replace` was not.
    assert secret_assignments("BRAIN_TOKEN=s3cr3t\n") == ["BRAIN_TOKEN=s3cr3t"]
    # A token COUNT is not a credential.
    assert secret_assignments("BRAIN_PREFIX_WARM_MAX_TOKENS=8\n") == []


def test_the_unit_logs_beside_the_others_and_says_the_directory_must_exist():
    unit = UNIT.read_text()
    out = directives(unit, "StandardOutput")
    err = directives(unit, "StandardError")
    assert out == ["append:%h/.local/state/hexapod/log/perception.log"]
    assert err == out
    assert "ExecStartPre=/bin/mkdir -p %h/.local/state/hexapod/log" in unit


def test_the_unit_records_that_it_is_neither_enabled_nor_started():
    """Part A.3: "started by hand for the measurements and `enable`d only in
    Part E"."""
    unit = UNIT.read_text()
    assert "NOT ENABLED, NOT STARTED" in unit
    # `make units-install` copies and enables nothing; the unit says so too.
    makefile = (REPO_ROOT / "Makefile").read_text()
    assert "does NOT enable, start, or edit anything" in makefile
