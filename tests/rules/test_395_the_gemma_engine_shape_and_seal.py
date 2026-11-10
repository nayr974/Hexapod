"""395 stage (ii): the brain against the Gemma 4 engine's shapes -- its stream,
its boot lines, its block, its lock -- before the window, not in it.

Brief `docs/tasks/395-gemma4-nvfp4a16-as-the-live-model.md` stage (ii): "the
brain's unit tests that pin the engine's API shape and the seal, against a
fixture of the new engine's responses, each seen to fail first if the shape
differs". Four shapes, each from a record:

  * THE STREAM. `fixtures/395-gemma4-stream-{tool,prose}.sse`, rebuilt from
    stage (i)'s probe record (`bench/395/gx10-1/armB-dflash5/summary.json`,
    which is read HERE and compared, so the fixture cannot drift from it)
    over vLLM's chunk schema; the window captures the raw bytes.
  * THE BOOT. `fixtures/395-gemma4-dflash5-boot.log`, seven lines copied
    verbatim from `bench/395/gx10-1/a2-dflash5.engine.log`: no "Setting
    attention block size" line, `kv lcm block sizes 32`.
  * THE LOCK. The real `deploy/models.lock`, its `tier-a-gemma4` lines.
  * THE BLOCK. 32, against a filler header that costs 34 Gemma tokens.
"""
from __future__ import annotations

import json
import logging
import pathlib

import pytest
from brain.app import Config, lock_tier_a
from brain.context.align import ALIGN_HEAD, PrefixAligner
from brain.engine_boot import compare_boot, parse_boot
from brain.gateway.gateway import _Call, _deltas, _sse_json, _ToolCalls
from brain.gateway.types import TextDelta

REPO = pathlib.Path(__file__).resolve().parents[2]
FIX = REPO / "tests/rules/fixtures"
RECORD = json.loads((REPO / "bench/395/gx10-1/armB-dflash5/summary.json").read_text())
LOCK = REPO / "deploy/models.lock"
EXAMPLE = (REPO / "deploy/brain.env.example").read_text(encoding="utf-8")
GEMMA = "nvidia/Gemma-4-26B-A4B-NVFP4"
REV = "a19cfe00be84568a6867111c9a68c9c44fdcffe6"


class _Req:
    priority = 0
    deadline_s = None
    tags: tuple = ()


def _stream(name: str):
    call, tools, deltas = _Call("stream_turn", _Req()), _ToolCalls(), []
    for line in (FIX / name).read_text().splitlines():
        chunk = _sse_json(line)
        if chunk is not None:
            deltas.extend(_deltas(chunk, call, tools))
    return call, tools.flush(), deltas


# ------------------------------------------------------------------ the stream


def test_the_tool_turn_reads_as_the_gateway_expects():
    probe = RECORD["probe_tool_call"]
    call, calls, deltas = _stream("395-gemma4-stream-tool.sse")
    texts = [d.text for d in deltas if isinstance(d, TextDelta)]
    assert len(texts) == probe["delta_kinds"]["text"]
    assert "".join(texts) == probe["text_head"]
    assert [(c.id, c.name, json.loads(c.arguments_json)) for c in calls] == [
        (t["id"], t["name"], json.loads(t["arguments_json"])) for t in probe["tool_calls"]]
    assert (call.prompt, call.cached, call.completion) == (
        probe["usage"]["prompt"], probe["usage"]["cached"], probe["usage"]["completion"])
    assert call.finish == "tool_calls"
    assert call.request_id and call.request_id.startswith("chatcmpl-")


def test_the_prose_turn_has_no_tool_and_no_template_marker_in_its_words():
    probe = RECORD["probe_prose_stream"]
    call, calls, deltas = _stream("395-gemma4-stream-prose.sse")
    text = "".join(d.text for d in deltas if isinstance(d, TextDelta))
    assert calls == [] and len(deltas) == probe["delta_kinds"]["text"]
    assert text == probe["text_head"]
    assert call.cached == probe["usage"]["cached"] and call.finish == "stop"
    #: the reasoning/tool parsers keep Gemma's channel and turn markers out
    #: of `content` (stage (i): 0 leaks in 860 replies); a leak would be spoken.
    for marker in ("<|channel>", "<channel|>", "<|tool_call>", "<|turn>", "<turn|>",
                   "<|\"|>", "thought\n"):
        assert marker not in text, marker


# -------------------------------------------------------------------- the boot


def test_the_gemma_boot_is_read_off_its_lcm_line_and_its_snapshot():
    boot = parse_boot((FIX / "395-gemma4-dflash5-boot.log").read_text())
    assert boot == {"block": 32, "repo": GEMMA, "snapshot": REV}


def test_the_qwen_boot_still_reads_its_attention_line_first():
    text = ("x model='/root/.cache/huggingface/hub/models--local-inference-lab--"
            "Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1'\n"
            "Setting attention block size to 1600 tokens\nkv lcm block sizes 16\n"
            "Application startup complete.\n")
    assert parse_boot(text)["block"] == 1600


def test_the_pins_and_the_lock_agree_with_the_engine_only_when_re_pinned():
    boot = dict(parse_boot((FIX / "395-gemma4-dflash5-boot.log").read_text()),
                status="verified")
    cfg = Config.from_env({"BRAIN_PREFIX_BLOCK": "32",
                           "BRAIN_TIER_A_LOCK_LABEL": "tier-a-gemma4"})
    lock = lock_tier_a(LOCK, cfg.tier_a_lock_label)
    assert (lock["repo"], lock["snapshot"], lock["error"]) == (GEMMA, REV, None)
    agreed = compare_boot(boot, cfg.prefix_block, lock)
    assert agreed["block_agrees"] is True and agreed["lock_agrees"] is True
    assert agreed["warnings"] == []
    #: and the way back's pins, against this engine, say so in both halves
    old = compare_boot(boot, 1600, lock_tier_a(LOCK, Config.from_env({}).tier_a_lock_label))
    assert old["block_agrees"] is False and old["lock_agrees"] is False


def test_the_way_back_s_lock_lines_are_unchanged_and_still_name_qwen():
    lock = lock_tier_a(LOCK)
    assert lock["repo"] == "local-inference-lab/Qwen3.8-Flash-Next-NVFP4"
    assert lock["snapshot"].startswith("7c4f1bc1")


# ------------------------------------------------------------------- the block


def _gemma_counter(tools: int = 4216):
    """Words are one Gemma token each (counted, gx10-2, all 63 filler words);
    the header is 34; the tools render AFTER the system text and are a constant."""
    def count(text: str) -> int:
        heads = text.count(ALIGN_HEAD)
        return len(text.replace(ALIGN_HEAD, " ").split()) + 34 * heads + tools
    return count


def test_a_32_token_block_aligns_without_a_warning_per_seal(caplog):
    caplog.set_level(logging.INFO, logger="brain.context.align")
    aligner = PrefixAligner(_gemma_counter(), block=32)
    for words in (5, 31, 60, 777, 2049):
        out = aligner.align(" ".join(["w"] * words))
        assert out.tokens_after % 32 == 0
    warned = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert warned == [], [r.getMessage() for r in warned]
    assert any("structural" in r.getMessage() for r in caplog.records)


def test_the_1600_block_still_warns_inside_the_header_window(caplog):
    caplog.set_level(logging.INFO, logger="brain.context.align")
    aligner = PrefixAligner(_gemma_counter(tools=0), block=1600)
    aligner.align(" ".join(["w"] * 1590))
    assert any(r.levelno == logging.WARNING and "SKIPPED" in r.getMessage()
               for r in caplog.records)


# ---------------------------------------------------------- the template pins


#: 427 retired the `BRAIN_ENGINE_CONTAINER=gemma4-a4b` and
#: `BRAIN_TIER_A_LOCK_LABEL=tier-a-gemma4` lines: the example names the live
#: Qwen (`tests/rules/test_427_the_env_example_repinned.py`).
@pytest.mark.parametrize("line", [
    "BRAIN_PREFIX_BLOCK=32", "BRAIN_HISTORY_MAX_BLOCKS=400",
    "BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS=200"])
def test_the_fresh_box_template_carries_the_successor_pins(line):
    assert "\n" + line + "\n" in EXAMPLE


def test_the_pins_are_the_same_token_span_and_the_spec_s_own_numbers():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "live_plan_395b", REPO / "deploy/model-performance-d9d10/live_plan.py")
    lp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lp)
    s = lp.SUCCESSOR_SPECS["gemma4"]
    assert s.expected_block == 32 and s.candidate_name == "gemma4-a4b"
    assert 400 * 32 == 8 * 1600 == 12_800      # BRAIN_HISTORY_MAX_BLOCKS
    assert 200 * 32 == 4 * 1600                # BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS
    argv = s.argv
    assert argv[argv.index("--served-model-name") + 1] == s.served_model_name
    assert "--speculative-config" in argv and not any("mtp" in a for a in argv)
