"""784: no unit under `deploy/` puts a secret on a `docker run` command line.

`deploy/gx10-2/tts-qwen3-vc.service` passed its key as `-e TTS_API_KEY=${...}`
inside `sg docker -c "docker run ..."`. systemd expands `${...}` before exec,
so the VALUE sat in the argv of sg, of its `sh -c` and of `docker run` -- in
every process listing on the box. The fix is the bare form `-e TTS_API_KEY`
(docker copies the value from its own environment, which `sg` keeps and the
unit's EnvironmentFile sets), the same form Tier B uses for `VLLM_API_KEY`.

The rule, over EVERY unit file under `deploy/`: on a `docker run` / `docker
create` logical line (continuations joined, comments skipped), no `-e` /
`--env` flag gives a value to a NAME matching KEY, TOKEN, SECRET or PASSWORD.
A literal and a `$`-reference are both refused: expansion puts the value on
the command line either way. An empty `NAME=` is refused too, so the only
accepted form is the bare one.

THE SCANNER NEVER KEEPS A VALUE. A finding is (file, NAME, kind) with kind one
of `literal`, `reference`, `empty`, so neither the failure message nor
pytest's assertion introspection can print a secret. The last tests plant a
fake value and assert it appears in nothing the scanner returns or prints.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY = REPO_ROOT / "deploy"
UNIT_SUFFIXES = {".service", ".container", ".socket", ".timer", ".path", ".mount"}

SECRET_NAME_RE = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.IGNORECASE)
DOCKER_RUN_RE = re.compile(r"\bdocker\s+(?:container\s+)?(?:run|create)\b")
# `-e NAME=`, `-eNAME=`, `--env NAME=`, `--env=NAME=`, optionally quoted.
VALUED_ENV_RE = re.compile(
    r"""(?<![\w-])(?:-e\s*|--env(?:\s+|=))["']?([A-Za-z_][A-Za-z0-9_]*)=(\S?)"""
)


class Finding(NamedTuple):
    path: str
    line: int
    name: str
    kind: str  # "literal" | "reference" | "empty" -- never the value


def logical_lines(text: str) -> list[tuple[int, str]]:
    """systemd's view: comment lines dropped, `\\`-continuations joined."""
    out: list[tuple[int, str]] = []
    buf: list[str] = []
    start = 0
    for no, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not buf and stripped.startswith(("#", ";")):
            continue
        if not buf:
            start = no
        if stripped.endswith("\\"):
            buf.append(stripped[:-1])
            continue
        buf.append(stripped)
        out.append((start, " ".join(buf)))
        buf = []
    if buf:
        out.append((start, " ".join(buf)))
    return out


def _kind(first_char: str) -> str:
    if first_char in ("", '"', "'", "\\"):
        return "empty"
    return "reference" if first_char == "$" else "literal"


def scan_text(text: str, path: str) -> list[Finding]:
    found: list[Finding] = []
    for no, line in logical_lines(text):
        if not DOCKER_RUN_RE.search(line):
            continue
        for m in VALUED_ENV_RE.finditer(line):
            name = m.group(1)
            if SECRET_NAME_RE.search(name):
                found.append(Finding(path, no, name, _kind(m.group(2))))
    return found


def unit_files() -> list[Path]:
    return sorted(p for p in DEPLOY.rglob("*") if p.is_file() and p.suffix in UNIT_SUFFIXES)


def describe(findings: list[Finding]) -> str:
    return "\n".join(
        f"  {f.path}:{f.line}: -e {f.name}=<masked {f.kind}>  (use the bare `-e {f.name}`)"
        for f in findings
    )


# ---------------------------------------------------------------------------
# The tree
# ---------------------------------------------------------------------------

def test_no_unit_under_deploy_puts_a_secret_on_a_docker_run_line():
    findings: list[Finding] = []
    for p in unit_files():
        findings += scan_text(p.read_text(encoding="utf-8", errors="replace"),
                              str(p.relative_to(REPO_ROOT)))
    if findings:
        pytest.fail("a secret's value reaches a docker argv (value masked):\n"
                    + describe(findings), pytrace=False)


def test_the_scan_reaches_docker_run_lines_at_all():
    """A parser that matched nothing would pass the rule vacuously."""
    n = sum(
        1
        for p in unit_files()
        for _, line in logical_lines(p.read_text(encoding="utf-8", errors="replace"))
        if DOCKER_RUN_RE.search(line)
    )
    assert n >= 3, n


def test_the_tts_unit_forwards_its_key_bare():
    lines = logical_lines(
        (DEPLOY / "gx10-2" / "tts-qwen3-vc.service").read_text(encoding="utf-8"))
    run = [line for _, line in lines
           if line.startswith("ExecStart=") and DOCKER_RUN_RE.search(line)]
    assert len(run) == 1
    # A bool, so a red never introspects (and prints) the argv line itself.
    bare = re.search(r"(?<![\w-])-e\s+TTS_API_KEY(?=\s)", run[0]) is not None
    run.clear()
    assert bare, "bare `-e TTS_API_KEY` missing from the docker run line"
    # The value comes from the unit's environment, which sets it from the
    # mode-600 file outside the repo.
    has_file = any(line == "EnvironmentFile=-/home/ryan/.config/hexapod/speech-box.env"
                   for _, line in lines)
    lines.clear()
    assert has_file, "the unit no longer reads speech-box.env"


# ---------------------------------------------------------------------------
# The scanner itself
# ---------------------------------------------------------------------------

FAKE = "TESTONLY784zzzz-_0123456789abcdefghijk"


@pytest.mark.parametrize("flag, kind", [
    (f"-e TTS_API_KEY={FAKE}", "literal"),
    ("-e TTS_API_KEY=${TTS_API_KEY}", "reference"),
    ("-e TTS_API_KEY=$TTS_API_KEY", "reference"),
    (f"-eHF_TOKEN={FAKE}", "literal"),
    (f"--env DB_PASSWORD={FAKE}", "literal"),
    (f"--env=X_SECRET={FAKE}", "literal"),
    (f"-e 'VLLM_API_KEY={FAKE}'", "literal"),
    ("-e TTS_API_KEY=", "empty"),
])
def test_a_valued_secret_flag_is_found(flag, kind):
    unit = ('ExecStart=/usr/bin/sg docker -c "/usr/bin/docker run --rm \\\n'
            f"    {flag} \\\n"
            '    img:tag"\n')
    name = re.search(r"([A-Z][A-Z_]*)=", flag).group(1)
    assert scan_text(unit, "x.service") == [Finding("x.service", 1, name, kind)]


@pytest.mark.parametrize("unit", [
    'ExecStart=/usr/bin/docker run -e TTS_API_KEY -e HOME=/tmp img\n',
    'ExecStart=/usr/bin/docker run -e HF_HUB_OFFLINE=1 -e TTS_PRECISION=${TTS_PRECISION} img\n',
    f'Environment=TTS_API_KEY={FAKE}\nExecStart=/usr/bin/docker run -e TTS_API_KEY img\n',
    f'# ExecStart=/usr/bin/docker run -e TTS_API_KEY={FAKE} img\n',
    f'ExecStartPre=/bin/sh -c "curl -H X-KEY={FAKE} http://x"\n',
])
def test_the_bare_form_and_non_docker_lines_pass(unit):
    assert scan_text(unit, "x.service") == []


def test_the_value_appears_in_nothing_the_scanner_returns_or_prints(tmp_path):
    unit = ('ExecStart=/usr/bin/sg docker -c "/usr/bin/docker run --rm \\\n'
            f"    -e TTS_API_KEY={FAKE} \\\n"
            f"    --env=HF_TOKEN={FAKE} \\\n"
            '    img:tag"\n')
    findings = scan_text(unit, "deploy/x.service")
    assert [(f.name, f.kind) for f in findings] == [
        ("TTS_API_KEY", "literal"), ("HF_TOKEN", "literal")]
    assert FAKE not in repr(findings)
    msg = describe(findings)
    assert FAKE not in msg
    assert "TTS_API_KEY" in msg and "deploy/x.service" in msg


def test_the_tree_failure_message_does_not_leak_a_planted_value(tmp_path, monkeypatch):
    """The tree test's own failure path, on a planted unit, prints no value."""
    (tmp_path / "gx10-2").mkdir()
    (tmp_path / "gx10-2" / "planted.service").write_text(
        f'ExecStart=/usr/bin/docker run -e TTS_API_KEY={FAKE} img\n', encoding="utf-8")
    monkeypatch.setitem(globals(), "DEPLOY", tmp_path)
    monkeypatch.setitem(globals(), "REPO_ROOT", tmp_path)
    with pytest.raises(pytest.fail.Exception) as exc:
        test_no_unit_under_deploy_puts_a_secret_on_a_docker_run_line()
    text = str(exc.value)
    assert FAKE not in text
    assert "gx10-2/planted.service" in text and "TTS_API_KEY" in text
