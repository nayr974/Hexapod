"""436: the seal never skips a block.

Brief `docs/tasks/436-the-seal-never-skips-a-block.md`, on 435's finding: the
live seal read 20793 -> 22400 ("SKIPPED 1 whole 1600-token block(s) ... only 7
token(s) under the 20800 boundary"), because `ALIGN_HEAD` cannot fit in the
last few dozen tokens under a boundary. The stable prefix now owns ONE
ELASTIC SPAN, marked in a prompt file (`<!-- elastic -->` ... `<!-- /elastic
-->`, its droppable parts in `{~ ~}`); when the first pass skips a block that
is not structural, the renderer drops the span's parts, last first, by the
warning's trim plus `ALIGN_SLACK`, and aligns once more.

The counter is 395's: one token a word, `ALIGN_HEAD` 34 tokens.
"""
from __future__ import annotations

import logging
import pathlib

import pytest
from brain.app import Brain, Config
from brain.context import align as _align
from brain.context import bootstrap as _bootstrap
from brain.context.align import ALIGN_HEAD, ALIGN_SLACK, ElasticSpan, PrefixAligner
from brain.context.assembly import ContextAssembler
from brain.row_keys import HEALTH_CONTEXT_SEAL_KEYS

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
HEAD = 34


def _counter(text: str) -> int:
    heads = text.count(ALIGN_HEAD)
    return len(text.replace(ALIGN_HEAD, " ").split()) + HEAD * heads


@pytest.fixture(autouse=True)
def _fresh_book():
    _align.reset_filler_book()
    yield
    _align.reset_filler_book()


def _marked(fixed: int, optional: int) -> str:
    """`fixed` plain words, then a span of `optional` one-word droppable parts."""
    parts = " ".join("{~ o~}" for _ in range(optional))
    return " ".join(["w"] * fixed) + " <!-- elastic -->x" + parts + "<!-- /elastic -->"


def _span(marked: str) -> ElasticSpan:
    return ElasticSpan(render=lambda k: _bootstrap.render_elastic(marked, k),
                       parts=_bootstrap.elastic_parts(marked))


def _lines(caplog) -> list[tuple[int, str]]:
    return [(r.levelno, r.getMessage()) for r in caplog.records
            if r.name == "brain.context.align"]


def test_seven_under_a_1600_boundary_seals_at_it_with_41_trimmed(caplog):
    marked = _marked(1592 - 60, 60)          # 1532 + "x" + 60 = 1593: 7 under
    span = _span(marked)
    assert _counter(span.render(0)) == 1593
    with caplog.at_level(logging.INFO, logger="brain.context.align"):
        out = PrefixAligner(_counter, block=1600).align(span.render(0), elastic=span)
    assert out.tokens_after == 1600, out.note
    assert out.skipped == 0
    assert out.elastic_trimmed == 41 == (1593 + HEAD + 1 - 1600) + ALIGN_SLACK
    assert out.slack == ALIGN_SLACK
    assert out.text.startswith(span.render(out.elastic_drop))
    lines = _lines(caplog)
    assert [m for lvl, m in lines if lvl >= logging.WARNING] == []
    info = [m for lvl, m in lines if lvl == logging.INFO]
    assert len(info) == 1 and "elastic_trimmed 41" in info[0], info


def test_a_base_on_the_boundary_trims_nothing(caplog):
    marked = _marked(1599 - 60, 60)          # exactly 1600
    span = _span(marked)
    with caplog.at_level(logging.INFO, logger="brain.context.align"):
        out = PrefixAligner(_counter, block=1600).align(span.render(0), elastic=span)
    assert (out.tokens_after, out.skipped, out.elastic_trimmed) == (1600, 0, 0)
    assert out.text == span.render(0)
    assert any("elastic_trimmed 0" in m for _, m in _lines(caplog))


def test_a_trim_above_the_span_s_budget_warns_and_seals_a_block_up(caplog):
    marked = _marked(1592 - 10, 10)          # 1593, but the span sheds only 10
    span = _span(marked)
    with caplog.at_level(logging.INFO, logger="brain.context.align"):
        out = PrefixAligner(_counter, block=1600).align(span.render(0), elastic=span)
    assert (out.tokens_after, out.skipped, out.elastic_trimmed) == (3200, 1, 0)
    assert out.text.startswith(span.render(0))
    warned = [m for lvl, m in _lines(caplog) if lvl >= logging.WARNING]
    assert len(warned) == 1 and "SKIPPED 1 whole 1600-token block(s)" in warned[0]
    assert "the elastic span cannot absorb it" in warned[0], warned[0]
    assert "sheds at most 10" in warned[0], warned[0]


def test_the_structural_path_is_unchanged_by_an_elastic_span(caplog):
    for words in (5, 31, 60, 777):
        marked = _marked(words, 60)
        span = _span(marked)
        with caplog.at_level(logging.INFO, logger="brain.context.align"):
            plain = PrefixAligner(_counter, block=32).align(span.render(0))
            out = PrefixAligner(_counter, block=32).align(span.render(0), elastic=span)
        assert (out.text, out.tokens_after, out.skipped) == (
            plain.text, plain.tokens_after, plain.skipped)
        assert out.elastic_trimmed == 0
    assert [m for lvl, m in _lines(caplog) if lvl >= logging.WARNING] == []
    assert any("structural" in m for _, m in _lines(caplog))


# ------------------------------------------------------------ the wiring


def _prompts(tmp_path: pathlib.Path, fixed: int, optional: int) -> pathlib.Path:
    (tmp_path / "AGENTS.md").write_text(_marked(fixed, optional) + "\n")
    return tmp_path


def test_the_assembler_trims_the_prompt_file_s_span_at_the_bootstrap_seal(tmp_path, caplog,
                                                                         monkeypatch):
    # "## AGENTS.md" is 2 words; 2 + 1531 + "x" + 60 = 1594, so 6 under 1600
    # the box's own `<state>/prompts` overrides must not reach this prefix (476:
    # gx10-1's SOUL.md override failed this test there and nowhere else)
    monkeypatch.setattr(_bootstrap, "STATE_DIR", str(tmp_path / "state"))
    root = _prompts(tmp_path, 1531, 60)
    a = ContextAssembler(root, count_tokens=_counter, block=1600)
    assert a.elastic is not None and a.elastic.parts == 60
    assert "<!--" not in a.bootstrap_prefix and "{~" not in a.bootstrap_prefix
    assert _counter(a.bootstrap_prefix) == 1594
    with caplog.at_level(logging.INFO):
        aligned = a.align()
    assert aligned.tokens_after == 1600
    assert a.seal_health() == {"elastic_trimmed": 1594 + HEAD + 1 - 1600 + ALIGN_SLACK,
                               "elastic_span": "AGENTS.md"}
    # the console's sections are the bytes that were sealed
    section = a._static_pieces()[0][2]
    assert section in aligned.text and section == a.bootstrap_prefix


def test_the_live_tools_prompt_carries_one_span_and_renders_its_old_bytes():
    raw = (REPO / "prompts" / "TOOLS.md").read_text(encoding="utf-8")
    assert _bootstrap.count_elastic_spans(raw) == 1
    full = _bootstrap.render_elastic(raw, 0)
    assert "<!-- elastic" not in full and "{~" not in full and "~}" not in full
    assert "`content`, `triumphant`, `thrilled`" in full
    assert "`listening`, `nodding` are ALL INVALID" in full
    # every part dropped still reads as the same rule
    short = _bootstrap.render_elastic(raw, _bootstrap.elastic_parts(raw))
    assert "`playful`, `proud`" in short and "are ALL INVALID" in short
    assert len(short.split()) < len(full.split())


def test_health_context_seal_is_declared():
    seal = Brain(Config()).health()["context"]["seal"]
    assert set(seal) == HEALTH_CONTEXT_SEAL_KEYS
    assert seal["elastic_trimmed"] == 0
