"""432 part (1): the history's block default is a span, not a Gemma number.

Brief `docs/tasks/432-four-small-findings-from-the-425-to-431-landings.md`:
`DEFAULT_MAX_BLOCKS` was 400, which is 12,800 tokens only at Gemma 4's
32-token block. The quantity is the span (12,800 tokens), so the default
ceiling is that span divided by the block the brain reads at boot
(`resolve_block_size(...).tokens`); `BRAIN_HISTORY_MAX_BLOCKS` stays an
override in blocks.
"""
from __future__ import annotations

import pathlib

import pytest
from brain.app import Config
from brain.context import ContextAssembler
from brain.context.align import resolve_block_size
from brain.context.history import HISTORY_SPAN_TOKENS, SessionHistory, history_ceiling

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "brain" / "prompts"


@pytest.mark.parametrize(("block", "blocks"), [("1600", 8), ("32", 400)])
def test_a_brain_reads_the_span_over_the_block_it_booted_on(block, blocks):
    cfg = Config.from_env({"BRAIN_HISTORY": "1", "BRAIN_PREFIX_BLOCK": block})
    tokens = resolve_block_size(override=cfg.prefix_block).tokens
    assert history_ceiling(cfg.history_max_blocks, tokens) == blocks
    assert ContextAssembler(PROMPTS, block=tokens).history_max_blocks == blocks
    assert SessionHistory("s", block=tokens).max_blocks == blocks
    assert blocks * tokens == HISTORY_SPAN_TOKENS == 12_800


def test_the_env_knob_is_still_an_override_in_blocks():
    cfg = Config.from_env({"BRAIN_PREFIX_BLOCK": "1600", "BRAIN_HISTORY_MAX_BLOCKS": "3"})
    assert history_ceiling(cfg.history_max_blocks, 1600) == 3
    assert ContextAssembler(PROMPTS, block=1600, history_max_blocks=3).history_max_blocks == 3
