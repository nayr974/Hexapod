"""Brief 647: a stage that died on the network is labelled NETWORK.

`tools/network_failure.py` reads a gate's OWN log. These arms drive it on the
three shapes gates638c2 (gx10-1, a dropped uplink) left behind, copied from
that run's `test-overlay.log` and `test-orders.log` with the paths shortened,
and on the controls that keep it from relabelling a real red.

Hermetic: no network, no uv, no real cache. `tools/` is not importable under
`uv run pytest`, so the module is loaded by path, as `test_clock_shift.py` does.
"""
from __future__ import annotations

import importlib.util
import pathlib
import re
import subprocess
import sys

TOOL = pathlib.Path(__file__).resolve().parents[1] / "tools" / "network_failure.py"


def _load():
    spec = importlib.util.spec_from_file_location("network_failure_under_test", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


NF = _load()

#: `make test-overlay` with the uplink down: uv died before pytest started.
OVERLAY_DNS = """\
/home/ryan/.local/bin/uv run --with opencv-python-headless==5.0.0.93 pytest -q \\
    tests/rules/test_perception_sev.py
error: Request failed after 3 retries in 8.0s
  Caused by: Failed to fetch: `https://pypi.org/simple/opencv-python-headless/`
  Caused by: error sending request for url (https://pypi.org/simple/opencv-python-headless/)
  Caused by: client error (Connect)
  Caused by: dns error
  Caused by: failed to lookup address information: Temporary failure in name resolution
make: *** [Makefile:149: test-overlay] Error 2
"""

WHEEL = ("tests/body/test_shell_packaging.py::"
         "test_the_tool_cues_pcm_is_inside_the_BUILT_wheel")
OTHER = "tests/test_other.py::test_a_real_red"


def _long_log(*, wheel_dns: bool = True, other: bool = False) -> str:
    """A `make test`/`test-orders` log: long tracebacks, one section per test."""
    parts = ["....F....F" if other else "....F.....",
             "=================================== FAILURES ===================================",
             "_______________ test_the_tool_cues_pcm_is_inside_the_BUILT_wheel _______________",
             "    def test_the_tool_cues_pcm_is_inside_the_BUILT_wheel() -> None:",
             "E           AssertionError: Building wheel...",
             "E               error: Failed to build `/home/ryan/build/wt/body`"]
    if wheel_dns:
        parts += ["E               Caused by: dns error",
                  "E               Caused by: failed to lookup address information: "
                  "Temporary failure in name resolution"]
    parts += ["tests/body/test_shell_packaging.py:521: AssertionError"]
    if other:
        parts += ["_______________________________ test_a_real_red _______________________________",
                  "E       assert 1 == 2",
                  "tests/test_other.py:9: AssertionError"]
    parts += ["=========================== short test summary info ============================",
              f"FAILED {WHEEL} - AssertionError: Building wheel..."]
    if other:
        parts += [f"FAILED {OTHER} - assert 1 == 2"]
    return "\n".join(parts) + "\n"


def test_647_A_STAGE_THAT_DIED_ON_DNS_BEFORE_ANY_TEST_IS_NETWORK():
    net, nodes, evidence = NF.classify(OVERLAY_DNS)
    assert net is True and nodes == []
    assert "pypi.org" in evidence or "dns" in evidence, evidence


def test_647_EVERY_FAILURE_ON_DNS_IS_NETWORK():
    net, nodes, _ = NF.classify(_long_log())
    assert net is True and nodes == [WHEEL]


def test_647_ONE_REAL_RED_BESIDE_A_DNS_ONE_IS_NOT_NETWORK():
    """One dns line in a long log must not relabel a real red beside it."""
    net, nodes, _ = NF.classify(_long_log(other=True))
    assert net is False
    assert nodes == [WHEEL], nodes


def test_647_THE_SAME_LOGS_WITHOUT_THE_EVIDENCE_ARE_NOT_NETWORK():
    assert NF.classify(_long_log(wheel_dns=False))[0] is False
    quiet = "\n".join(ln for ln in OVERLAY_DNS.splitlines()
                      if "dns" not in ln and "name resolution" not in ln
                      and "fetch" not in ln.lower() and "request" not in ln)
    assert NF.classify(quiet)[0] is False, quiet


def test_647_A_REFUSED_LOCAL_PORT_IS_NOT_NETWORK():
    """The suite talks to local ports; a refused one is a real failure."""
    log = ("=== FAILURES ===\n___ test_x ___\nE   ConnectionRefusedError: "
           "[Errno 111] Connection refused\ntests/t.py:3: ConnectionRefusedError\n"
           "=== short test summary info ===\nFAILED tests/t.py::test_x\n")
    assert NF.classify(log)[0] is False


def test_647_THE_CLOCK_VERDICT_IS_NETWORK_ONLY_WHEN_NOTHING_ELSE_IS_FOUND():
    net_only = ("=== +30 days ===\n  tests/body/x.py::t\n"
                "  1 NETWORK FAILURE(S): died on name resolution\n")
    assert NF.classify_clock(net_only) is True
    assert NF.classify_clock(net_only + "  1 CALENDAR FINDING(S): a literal\n") is False
    assert NF.classify_clock("  OK: the 5 known artefacts\n") is False


def test_647_THE_CLI_EXITS_0_ON_NETWORK_1_OTHERWISE_2_UNREADABLE(tmp_path):
    net = tmp_path / "net.log"
    net.write_text(OVERLAY_DNS)
    red = tmp_path / "red.log"
    red.write_text(_long_log(other=True))

    def run(*args):
        return subprocess.run([sys.executable, "-I", "-B", str(TOOL), *args],
                              capture_output=True, text=True)

    got = run(str(net))
    assert got.returncode == 0 and got.stdout.startswith("network: NETWORK -- "), got
    assert run(str(red)).returncode == 1
    assert run(str(tmp_path / "absent.log")).returncode == 2


# ------------------------------------------------- the replay overlays, offline
REPO = TOOL.parents[1]
REPLAY = REPO / "tests" / "replay" / "test_perception_gate.py"
UNIT = REPO / "deploy" / "perception.service"


def test_647_THE_REPLAY_INVOCATION_IS_OFFLINE():
    """Every `uv run` the replay gate builds goes through one offline prefix.

    SEEN TO FAIL before the fold-in: four `["uv", "run", "--no-sync", ...]`
    literals, none `--offline`, so a dropped uplink ended the replay arm red.
    """
    import ast

    tree = ast.parse(REPLAY.read_text(encoding="utf-8"))
    prefix = None
    literals = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", None) == "UV_RUN_OFFLINE"):
            prefix = ast.literal_eval(node.value)
        if isinstance(node, ast.List) and node.elts and isinstance(node.elts[0], ast.Constant) \
                and node.elts[0].value == "uv":
            literals.append(ast.unparse(node))
    assert prefix is not None, "no UV_RUN_OFFLINE prefix in the replay gate"
    assert prefix[:2] == ["uv", "run"] and "--offline" in prefix, prefix
    #: the prefix is the ONLY uv list literal: nothing builds a `uv` argv around it
    assert len(literals) == 1, literals
    assert REPLAY.read_text(encoding="utf-8").count("*UV_RUN_OFFLINE, *_overlay()") == 4


def test_647_THE_CACHE_CHECK_COVERS_THE_REPLAY_OVERLAYS(tmp_path):
    """`make -n` prints the rehearsal: offline, with every `--with` pin the unit's
    perception-tick ExecStart carries (the same pins the replay gate reads)."""
    line = next(ln for ln in UNIT.read_text(encoding="utf-8").splitlines()
                if ln.startswith("ExecStart=") and "perception-tick" in ln)
    pins = re.findall(r"--with\s+(\S+)", line)
    assert len(pins) >= 2, pins
    got = subprocess.run(["make", "-n", "-C", str(REPO), "uv-cache-check", "UV=uv",
                          "UV_CACHE_REPLAY=1", f"REPLAY_ARCHIVE={tmp_path}"],
                         capture_output=True, text=True)
    assert got.returncode == 0, got.stderr
    flags = " ".join(f"--with {p}" for p in pins)
    assert f"uv run --no-sync --offline {flags} python -c pass" in got.stdout, got.stdout
    fill = subprocess.run(["make", "-n", "-C", str(REPO), "uv-cache-fill", "UV=uv"],
                          capture_output=True, text=True).stdout
    assert f"uv run --no-sync {flags} python -c pass" in fill, fill
