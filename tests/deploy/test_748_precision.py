"""748: the voice's precision is one named setting on the unit, TTS_PRECISION.

`int8` is 744's arm A2 (weight-only 8-bit on the talker's and the predictor's
Linear layers, dequantised in a kernel torch.compile fuses, inside the library's
own CUDA graphs); `bf16` (or unset) is the way back, upstream's model untouched.
Any other value refuses to start. The swap happens in the server's warmup, BEFORE
the first generation captures the graphs; a model whose graphs are already
captured is refused rather than half-swapped.

`run_server.py` is imported for real (`tests/deploy/tts_server.py`); the model is a
double, and the swap itself (torch, in the image only) is replaced by a recorder.
"""

from __future__ import annotations

import re

import pytest

from tests.deploy.tts_server import KEY, load_server, seed_store


def server_with(tmp_path, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("TTS_PRECISION", raising=False)
    else:
        monkeypatch.setenv("TTS_PRECISION", value)
    root = tmp_path / "store"
    seed_store(root)
    return load_server(monkeypatch, root, KEY)


class ModelDouble:
    def __init__(self, warmed=False):
        self._warmed_up = warmed
        self.events = []

    def generate_voice_clone_streaming(self, **_kw):
        self.events.append("generate")
        yield b"", 24000, {}


def warm(mod, monkeypatch, model):
    up = mod.openai_server
    up.tts_model = model
    up.voices = {"ref_voice": {"ref_audio": "/voices/voice.wav", "ref_text": "t",
                               "language": "English"}}
    up.default_voice = "ref_voice"
    monkeypatch.setattr(mod, "quantize_int8", lambda m: m.events.append("int8") or {"swapped": 247})
    mod._do_warmup()
    return model.events


@pytest.mark.parametrize("raw,want", [
    (None, "bf16"), ("", "bf16"), ("  ", "bf16"), ("bf16", "bf16"), ("int8", "int8"),
    (" int8 ", "int8"),
])
def test_the_setting_parses(tmp_path, monkeypatch, raw, want):
    mod = server_with(tmp_path, monkeypatch, None)
    env = {} if raw is None else {"TTS_PRECISION": raw}
    assert mod.precision(env) == want


@pytest.mark.parametrize("raw", ["fp8", "int4", "INT8 please", "8", "bfloat16", "0"])
def test_an_unknown_value_is_refused(tmp_path, monkeypatch, raw):
    mod = server_with(tmp_path, monkeypatch, None)
    with pytest.raises(RuntimeError, match="748"):
        mod.precision({"TTS_PRECISION": raw})


def test_an_unknown_value_refuses_to_start(tmp_path, monkeypatch):
    with pytest.raises(RuntimeError, match="748"):
        server_with(tmp_path, monkeypatch, "fp4")


def test_int8_swaps_before_the_first_generation(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, "int8")
    assert mod.PRECISION == "int8"
    assert warm(mod, monkeypatch, ModelDouble()) == ["int8", "generate"]


@pytest.mark.parametrize("value", [None, "bf16"])
def test_bf16_and_unset_leave_the_model_untouched(tmp_path, monkeypatch, value):
    mod = server_with(tmp_path, monkeypatch, value)
    assert mod.PRECISION == "bf16"
    assert warm(mod, monkeypatch, ModelDouble()) == ["generate"]


def test_int8_refuses_a_model_whose_graphs_are_already_captured(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, "int8")
    with pytest.raises(RuntimeError, match="748"):
        warm(mod, monkeypatch, ModelDouble(warmed=True))


def test_a_failed_swap_refuses_to_start_and_is_not_swallowed_by_the_warmup(tmp_path, monkeypatch):
    mod = server_with(tmp_path, monkeypatch, "int8")
    up = mod.openai_server
    up.tts_model = ModelDouble()
    up.voices = {"ref_voice": {"ref_audio": "/voices/voice.wav", "ref_text": "t"}}
    up.default_voice = "ref_voice"

    def boom(_m):
        raise ValueError("no kernel")

    monkeypatch.setattr(mod, "quantize_int8", boom)
    with pytest.raises(ValueError, match="no kernel"):
        mod._do_warmup()


def test_the_live_unit_states_int8_names_bf16_as_the_way_back_and_its_start_holds_the_compile():
    """The unit states the setting, passes it into the container, and its start
    budget holds the compile: bench 748 in the image, docker run to /health 200
    31.6 s at bf16 and 39.9-40.9 s at int8 (bench/748/raw)."""
    import re
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    unit = (repo / "deploy" / "gx10-2" / "tts-qwen3-vc.service").read_text()
    assert "Environment=TTS_PRECISION=int8" in unit
    assert "-e TTS_PRECISION=${TTS_PRECISION}" in unit
    assert "Way back: bf16" in unit
    probes = int(re.search(r"ExecStartPost=.*seq 1 (\d+)\)", unit).group(1))
    timeout = int(re.search(r"^TimeoutStartSec=(\d+)$", unit, re.M).group(1))
    int8_start_s = 40.9
    assert probes >= 3.5 * int8_start_s  # the bound's own margin, 3.5x, kept
    assert timeout >= 600 + 5 * int8_start_s  # the Tier B barrier + 5x the engine
    assert timeout > 600 + probes


def test_an_int8_start_logs_its_tuned_kernels_identity_and_timing(tmp_path, monkeypatch, caplog):
    """Coordinate descent picks the kernel configs at each start, so two starts can
    sound different. The start log names what this start picked (a count and a hash
    of the chosen configs) and how long the warmup's compile and tuning took, so a
    bad-sounding start can be told from a good one afterwards."""
    import logging
    mod = server_with(tmp_path, monkeypatch, "int8")
    ident = {"kernels": 11, "identity": "0123456789abcdef", "configs": ["k1:XBLOCK=1"]}
    monkeypatch.setattr(mod, "int8_kernel_identity", lambda: ident)
    with caplog.at_level(logging.INFO):
        warm(mod, monkeypatch, ModelDouble())
    lines = [r.getMessage() for r in caplog.records if "748: int8 kernels" in r.getMessage()]
    assert len(lines) == 1, [r.getMessage() for r in caplog.records]
    assert "identity 0123456789abcdef" in lines[0]
    assert "11 tuned" in lines[0]
    assert re.search(r"warmup \d+\.\d s", lines[0])


@pytest.mark.parametrize("value", [None, "bf16"])
def test_a_bf16_start_logs_no_kernel_identity(tmp_path, monkeypatch, caplog, value):
    import logging
    mod = server_with(tmp_path, monkeypatch, value)
    with caplog.at_level(logging.INFO):
        warm(mod, monkeypatch, ModelDouble())
    assert not [r for r in caplog.records if "748: int8 kernels" in r.getMessage()]


def test_the_identity_hashes_the_chosen_configs_and_not_their_timings(tmp_path, monkeypatch):
    """Two starts that chose the same configs give the same identity whatever their
    tuning took; a different choice gives a different one."""
    import json
    mod = server_with(tmp_path, monkeypatch, None)
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    for d, warps, took in ((a, 4, 1.5), (b, 4, 9.0), (c, 8, 1.5)):
        (d / "x1").mkdir(parents=True)
        (d / "x1" / "k_abc.best_config").write_text(json.dumps(
            {"XBLOCK": 1, "R0_BLOCK": 2048, "num_warps": warps, "num_stages": 1,
             "found_by_coordesc": True, "time_taken_ms": took}))
    ia, ib, ic = (mod.int8_kernel_identity(str(d)) for d in (a, b, c))
    assert ia["kernels"] == 1
    assert ia["identity"] == ib["identity"] != ic["identity"]
