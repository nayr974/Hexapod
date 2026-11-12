"""446: the prompt tells the robot it can search its memory.

Brief `docs/tasks/446-the-prompt-tells-the-robot-it-can-search-its-memory.md`,
on Ryan's report of the robot's line "I can't search my memory from inside the
voice loop": `prompts/AGENTS.md`'s Memory paragraph said "there is no search
tool for it" while `recall_memory` was registered on his turns, and
`prompts/TOOLS.md`'s Memory section named the three writers and never the
reader. The robot repeated its instructions back to him.
"""
from __future__ import annotations

import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
FILES = ("AGENTS.md", "TOOLS.md")


def _read(name: str) -> str:
    return (REPO / "prompts" / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", FILES)
def test_the_prompt_never_says_there_is_no_memory_search(name):
    text = _read(name).lower()
    assert "no search tool" not in text
    assert "you never fetch it" not in text


@pytest.mark.parametrize("name", FILES)
def test_the_prompt_names_recall_memory(name):
    assert "`recall_memory`" in _read(name)


def test_agents_memory_paragraph_says_what_you_did_not_search_for():
    memory = _read("AGENTS.md").split("## Memory", 1)[1].split("\n## ", 1)[0]
    assert "automatically" in memory and "`recall_memory`" in memory
    assert "what you do not see and did not search for, you do not know" in memory.lower()


def test_tools_memory_section_opens_with_the_reader_and_the_table_lists_it():
    tools = _read("TOOLS.md")
    section = tools.split("### Memory", 1)[1].split("\n### ", 1)[0]
    first = section.strip().split("\n\n", 1)[0]
    assert first.startswith("`recall_memory`"), first
    for kind in ("facts", "moments", "this conversation", "a day", "a week", "made"):
        assert kind in first, kind
    reader = section.index("`recall_memory`")
    for writer in ("`remember_fact`", "`mark_moment`", "`note_curiosity`"):
        assert section.index(writer) > reader, writer
    table = tools.split("| tool | what it does | arguments |", 1)[1].split("\n\n", 1)[0]
    assert "\n| `recall_memory` |" in table
