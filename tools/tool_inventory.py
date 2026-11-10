#!/usr/bin/env python3
"""The brain's tool registry, printed as a markdown table. Brief 401.

THE DOC IS PRINTED BY THE CODE. `docs/rules/tools.md` holds this table between
its `<!-- tool-inventory:begin -->` and `<!-- tool-inventory:end -->` markers,
and `tests/test_401_tool_inventory.py` asserts that section equals `render()`
byte for byte -- so a tool registered without the doc fails `make test`.

ONE ROW PER TOOL, IN REGISTRATION ORDER: the core families in `CORE_FAMILIES`
order, each family's tools in the order its builder returns them, registered
into a fresh `ToolRegistry` exactly as `register_core_families` does (so a name
two families both claim raises here as it would at start). Built from
`ToolsConfig()`, the shipped defaults, and never from this box's environment:
a doc held equal by test cannot depend on which knobs a shell exported.

The columns: the name; the FIRST SENTENCE of the description the model is
given (the whole is in the registration); the tool's own `timeout_s`; who may
call it; and the brief that built it when the registration names one (a
`brief` field on the `Tool`; `-` when it does not).

WHO MAY CALL IT is read off `Tool.read_only`, because that is the only wall
there is (task 177): every turn is OFFERED every tool, and
`ToolRegistry.execute` refuses a tool that is not read-only on a turn the robot
started itself (the inner-life pass, the inner-voice proposer, the social
bid). The nightly runs no tool loop at all.

Usage: tools/tool_inventory.py            print the table
       tools/tool_inventory.py --write    rewrite docs/rules/tools.md's section
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs/rules/tools.md"
BEGIN = "<!-- tool-inventory:begin -->\n"
END = "<!-- tool-inventory:end -->"

#: A sentence ends at `.`, `!` or `?` followed by white space and a capital.
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")

VOICE = "voice turn"
INNER = "inner life"

NOTE = (
    "Core families only, at `ToolsConfig()` defaults. The integrations "
    "(`home_assistant`, `roon`, `briefing`) register while reachable and are "
    "not listed. A voice turn is any turn somebody asked for; the inner life is "
    "a turn the robot started itself, where `ToolRegistry.execute` runs only "
    "read-only tools; the nightly runs no tool loop. Printed by "
    "`tools/tool_inventory.py --write`; `tests/test_401_tool_inventory.py` "
    "holds it equal to the registry.\n"
)


def registered_tools(built: dict[str, list[Any]] | None = None) -> list[Any]:
    """The tools in registration order, through a real `ToolRegistry`."""
    from brain.tools import ToolRegistry, ToolsConfig, build_core_families

    if built is None:
        built = build_core_families(ToolsConfig())
    registry = ToolRegistry()
    for family, tools in built.items():
        registry.register_family(family, tools)
    return [registry.get(tool.name) for tools in built.values() for tool in tools]


def first_sentence(text: str) -> str:
    flat = " ".join(text.split())
    return SENTENCE_END.split(flat, maxsplit=1)[0]


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def callers(tool: Any) -> str:
    return f"{VOICE}, {INNER}" if tool.read_only else VOICE


def render(tools: list[Any] | None = None) -> str:
    """The section between the markers, ending in a newline."""
    if tools is None:
        tools = registered_tools()
    lines = ["| Tool | What the model is told (first sentence) | Timeout | Called on | Brief |",
             "|---|---|---|---|---|"]
    for tool in tools:
        brief = str(getattr(tool, "brief", "") or "-")
        lines.append(f"| `{tool.name}` | {_cell(first_sentence(tool.description))} "
                     f"| {tool.timeout_s:g} s | {callers(tool)} | {_cell(brief)} |")
    return "\n".join(lines) + "\n\n" + NOTE


def doc_section(text: str) -> str:
    """What lies between the markers. Raises when either is missing."""
    start = text.index(BEGIN) + len(BEGIN)
    return text[start:text.index(END, start)]


def write(path: Path = DOC) -> bool:
    """Rewrite the section in place. True when the file changed."""
    text = path.read_text(encoding="utf-8")
    old = doc_section(text)
    new = render()
    if old == new:
        return False
    start = text.index(BEGIN) + len(BEGIN)
    path.write_text(text[:start] + new + text[start + len(old):], encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true",
                    help="rewrite docs/rules/tools.md between its markers")
    args = ap.parse_args(argv)
    if args.write:
        changed = write()
        print(f"{DOC.relative_to(REPO)}: {'rewritten' if changed else 'already current'}")
    else:
        sys.stdout.write(render())
    return 0


if __name__ == "__main__":
    sys.exit(main())
