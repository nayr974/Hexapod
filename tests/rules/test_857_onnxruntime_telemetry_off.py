"""857: onnxruntime's telemetry is off in every process that imports it.

onnxruntime 1.29.0 carries Microsoft's 1DS telemetry client. In a network-less
bench (docs/results/857-onnxruntime-telemetry.md, raw under bench/857/raw) it
read /etc/machine-id and /proc/self/cmdline, ran `blkid` and `hostname`, and
opened TCP 443 to mobile.events.data.microsoft.com, unless
`ORT_DISABLE_TELEMETRY=1` was in the environment WHEN onnxruntime WAS IMPORTED.
Set after the import, and `disable_telemetry_events()` alone, did nothing.

So:

* every `import onnxruntime` in the product's source (and the tests') goes
  through `ort_quiet.load_onnxruntime` (brain and perception each carry a
  byte-identical copy: neither package depends on the other);
* that helper sets the variable BEFORE it imports, then makes the API call;
* the suite sets it in `tests/conftest.py` before any test module imports;
* the units set it in the process's environment from the start: brain.env and
  perception.env (their examples), and the TTS container's `-e`.
"""
from __future__ import annotations

import ast
import importlib.util
import logging
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
HELPERS = (REPO / "brain/src/brain/ort_quiet.py", REPO / "perception/src/perception/ort_quiet.py")
#: where a process that runs onnxruntime gets its code from
SCANNED = ("brain/src", "mind/src", "body/src", "perception/src", "console", "tools",
           "deploy", "tests")
ENV = "ORT_DISABLE_TELEMETRY"


def _imports_onnxruntime(tree: ast.AST) -> list[int]:
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.name == "onnxruntime" or a.name.startswith("onnxruntime.")
                   for a in node.names):
                lines.append(node.lineno)
        elif isinstance(node, ast.ImportFrom):
            if node.module and (node.module == "onnxruntime"
                                or node.module.startswith("onnxruntime.")):
                lines.append(node.lineno)
        elif isinstance(node, ast.Call):
            #: importlib.import_module("onnxruntime") / __import__("onnxruntime")
            if (node.args and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                    and node.args[0].value.split(".")[0] == "onnxruntime"):
                lines.append(node.lineno)
    return lines


def _python_files():
    for root in SCANNED:
        base = REPO / root
        if base.exists():
            yield from sorted(base.rglob("*.py"))


def test_857_every_onnxruntime_import_goes_through_the_one_helper():
    here = Path(__file__).resolve()
    offenders = []
    for path in _python_files():
        if path.resolve() in {h.resolve() for h in HELPERS} or path.resolve() == here:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        offenders += [f"{path.relative_to(REPO)}:{n}" for n in _imports_onnxruntime(tree)]
    assert not offenders, ("import onnxruntime only through ort_quiet.load_onnxruntime "
                           f"(857): {offenders}")


def test_857_the_import_sites_call_the_helper():
    """The three product sites, named, so a site that stopped importing at all is
    seen too (the scan above passes on a file that imports nothing)."""
    for rel, pkg in (("brain/src/brain/gateway/embed.py", "brain"),
                     ("brain/src/brain/gateway_voice/vad.py", "brain"),
                     ("perception/src/perception/onnx_runtimes.py", "perception")):
        text = (REPO / rel).read_text(encoding="utf-8")
        assert f"from {pkg}.ort_quiet import load_onnxruntime" in text, rel
        assert "load_onnxruntime()" in text, rel


def test_857_the_two_helpers_are_one_text():
    assert HELPERS[0].read_bytes() == HELPERS[1].read_bytes()


def _load_helper(path: Path):
    spec = importlib.util.spec_from_file_location(f"_ort_quiet_857_{path.parent.name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_FAKE = '''
import os
#: what the variable was when this module was IMPORTED (the build reads it then)
SEEN_AT_IMPORT = os.environ.get("ORT_DISABLE_TELEMETRY")
calls = []

def disable_telemetry_events():
    calls.append("disable")
'''


@pytest.fixture
def fake_ort(tmp_path, monkeypatch):
    """A fake `onnxruntime` first on the path, and the real one (imported or
    not) put back exactly as it was afterwards: the fake never outlives the test."""
    (tmp_path / "onnxruntime.py").write_text(_FAKE)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delenv(ENV, raising=False)
    real = sys.modules.pop("onnxruntime", None)
    yield tmp_path
    sys.modules.pop("onnxruntime", None)
    if real is not None:
        sys.modules["onnxruntime"] = real


@pytest.mark.parametrize("helper", HELPERS, ids=lambda p: p.parent.name)
def test_857_the_helper_sets_the_variable_before_the_import(helper, fake_ort):
    tmp_path = fake_ort
    ort = _load_helper(helper).load_onnxruntime()
    assert ort.__file__ == str(tmp_path / "onnxruntime.py")
    assert ort.SEEN_AT_IMPORT == "1", "the variable must be set BEFORE the import"
    assert ort.calls == ["disable"]


@pytest.mark.parametrize("helper", HELPERS, ids=lambda p: p.parent.name)
def test_857_an_import_that_came_first_without_the_variable_is_said(
        helper, fake_ort, caplog):
    import onnxruntime  # noqa: F401 -- the fake, imported early on purpose

    with caplog.at_level(logging.WARNING):
        _load_helper(helper).load_onnxruntime()
    assert any("telemetry is ON" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("example", ["brain.env.example", "perception.env.example"])
def test_857_the_unit_env_examples_set_it(example):
    lines = (REPO / "deploy" / example).read_text(encoding="utf-8").splitlines()
    assert f"{ENV}=1" in lines


def test_857_the_tts_container_sets_it():
    """The TTS image's python maps onnxruntime's .so; a container does not
    inherit the unit's environment, so it is an `-e` on the `docker run`."""
    text = (REPO / "deploy/gx10-2/tts-qwen3-vc.service").read_text(encoding="utf-8")
    assert f"-e {ENV}=1" in text
