"""BRIEF 767 (3): A FACT HE TOLD, RECALLED AS A FACT, IS A HOLDER.

`telling.knows` words a fact row with no thought or overheard mark as "a fact
I keep" (`KEPT`), and `held_lines` left it out against its docstring ("what
he told it (his turns, a fact he told)"), so a line stating what he told it
was refused. Fails on d49fc9185; the second test pins that a thought-marked
fact still holds nothing.
"""

from __future__ import annotations

from types import SimpleNamespace

from brain.social import l4

from mind import telling


def _recalled(text):
    hit = SimpleNamespace(source_table="memory", text=text, ts=None, source="memory",
                          role="")
    return telling.ground_lines(telling.knows([hit]))


def test_a_told_fact_recalled_holds_a_line_that_states_it():
    lines = _recalled("[fact.ryan.work] Ryan worked at the hospital for ten years.")
    assert lines and lines[0].startswith("a fact I keep")
    assert l4.unfounded_premise("You worked at the hospital for ten years.",
                                l4.held_lines(lines)) == ""


def test_a_thought_fact_recalled_holds_nothing():
    lines = _recalled("my guess, not confirmed · [fact.ryan.work] Ryan worked at the "
                      "hospital for ten years.")
    assert l4.held_lines(lines) == []
