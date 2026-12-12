"""Brief 968 (planning 12-12): the prompt follows the code.

968 gives `[same words as line k]` only between two lines of the same side
and speaker (`subconscious.same_line`). The noticing prompt's own examples
must teach that mark and no other: every example line that carries a mark
names an earlier line of the SAME speaker, and the rule text says two
speakers' lines never carry one.
"""
from __future__ import annotations

import re
from pathlib import Path

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "subconscious.md"
#: An example talk line as the prompt quotes it: `"<n>. <ago>, <who> (<how>): <words>"`.
LINE = re.compile(r'"(\d+)\. [^",]+, ([^"(]+?) \(([^)]*)\): ([^"]*)"')
MARK = re.compile(r"\[same words as line ([\d, ]+)\]")


def test_every_marked_example_line_repeats_its_own_speaker():
    text = PROMPT.read_text(encoding="utf-8")
    checked = 0
    for para in text.split("\n"):
        lines = {int(n): who.strip() for n, who, _how, _words in LINE.findall(para)}
        for n, who, _how, words in LINE.findall(para):
            mark = MARK.search(words)
            if not mark:
                continue
            for k in (int(x) for x in mark.group(1).replace(" ", "").split(",") if x):
                assert k in lines, f"line {n}'s mark names line {k}, not shown: {para[:120]}"
                assert lines[k] == who.strip(), (
                    f"line {n} ({who}) is marked against line {k} ({lines[k]}): a cross-speaker "
                    f"mark the code no longer gives: {para[:160]}")
                checked += 1
    assert checked >= 2, "the prompt should still teach the mark with examples"


def test_the_rule_text_says_two_speakers_never_carry_a_mark():
    text = " ".join(PROMPT.read_text(encoding="utf-8").split())
    assert "SAME SPEAKER saying the same whole line again" in text
    assert "Two speakers' lines never carry a mark between them" in text
    assert "`same_utterance`)" not in text
