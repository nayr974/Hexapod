"""Brief 401: the registry prints its own inventory.

`tools/tool_inventory.py` renders the brain's core tool registry as a markdown
table, one row per tool in registration order, and `docs/rules/tools.md` holds
that table between its `tool-inventory` markers byte for byte -- so a tool
added without the doc fails `make test`. The 2026-09-06 extraction the file
used to hold is `docs/rules/archive/tools-rrrobot-2026-09-06.md`, and every
code and test citation of its sections and T-numbers points there; this file
is the one place under `brain/` and `tests/` that still spells the old path.
"""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INVENTORY = REPO / "tools/tool_inventory.py"
DOC = REPO / "docs/rules/tools.md"
OLD_PATH = "docs/rules/tools.md"
THIS_FILE = "tests/test_401_tool_inventory.py"


def load_inventory():
    spec = importlib.util.spec_from_file_location("tool_inventory_401", INVENTORY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_401_THE_INVENTORY_LISTS_RECALL_MEMORY():
    inv = load_inventory()
    names = [tool.name for tool in inv.registered_tools()]
    assert "recall_memory" in names, names
    table = inv.render()
    row = next((ln for ln in table.splitlines() if ln.startswith("| `recall_memory` |")), None)
    assert row is not None, table
    #: The one sentence the model is given, its timeout, and the inner life
    #: may call it (it is read-only).
    assert "Search your own memory on purpose" in row, row
    assert "| 10 s |" in row, row
    assert "inner life" in row, row


def test_401_THE_DOC_SECTION_EQUALS_THE_RENDERING():
    inv = load_inventory()
    section = inv.doc_section(DOC.read_text(encoding="utf-8"))
    assert section == inv.render(), (
        "docs/rules/tools.md's tool-inventory section is not the registry's "
        "rendering; run `uv run python tools/tool_inventory.py --write`")


def test_401_A_REGISTRY_WITH_ONE_EXTRA_TOOL_FAILS_THE_EQUALITY():
    from brain.tools import Tool, ToolsConfig, build_core_families

    async def _noop(args, ctx):
        return {"ok": True}

    inv = load_inventory()
    built = build_core_families(ToolsConfig())
    built["extra_401"] = [Tool(
        name="extra_401", description="An extra tool nobody documented.",
        parameters={"type": "object", "properties": {}}, executor=_noop,
        timeout_s=3.0, family="extra_401", read_only=False)]
    extra = inv.render(inv.registered_tools(built))
    assert "| `extra_401` |" in extra, extra
    assert inv.doc_section(DOC.read_text(encoding="utf-8")) != extra


def test_401_THE_OLD_PATH_IS_CITED_UNDER_BRAIN_AND_TESTS_ONLY_HERE():
    files = subprocess.run(["git", "-C", str(REPO), "ls-files", "--", "brain", "tests"],
                           capture_output=True, text=True, check=True).stdout.split()
    assert len(files) > 100, files
    hits = []
    for rel in files:
        if rel == THIS_FILE:
            continue
        p = REPO / rel
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        hits += [f"{rel}:{i}" for i, ln in enumerate(text.splitlines(), 1) if OLD_PATH in ln]
    assert hits == [], (
        f"{len(hits)} citation(s) of {OLD_PATH} (now the live registry; the old "
        f"extraction is docs/rules/archive/tools-rrrobot-2026-09-06.md): {hits[:20]}")
