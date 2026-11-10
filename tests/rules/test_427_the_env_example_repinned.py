"""427 part (2): `deploy/brain.env.example` is repinned to the live Qwen.

Brief `docs/tasks/427-no-bare-engine-name-the-env-example-repinned.md`: the
example names `qwen38-flash` and the lock label that engine's files carry in
`deploy/models.lock` (`tier-a`), carries no `gemma4`, and cites no
`docs/rules/tools.md` section that 401 moved to
`docs/rules/archive/tools-rrrobot-2026-09-06.md` (T2, T3, section 7).
"""
from __future__ import annotations

import pathlib
import re

from brain.app import MODELS_LOCK_TIER_A_LABEL

REPO = pathlib.Path(__file__).resolve().parents[2]
EXAMPLE = (REPO / "deploy/brain.env.example").read_text(encoding="utf-8")
ARCHIVE = "docs/rules/archive/tools-rrrobot-2026-09-06.md"


def test_the_example_carries_no_gemma4():
    hits = [n for n, line in enumerate(EXAMPLE.splitlines(), 1) if "gemma4" in line.lower()]
    assert hits == [], f"deploy/brain.env.example lines naming gemma4: {hits}"


def test_the_example_pins_the_live_qwen_and_its_lock_label():
    assert "\nBRAIN_ENGINE_CONTAINER=qwen38-flash\n" in EXAMPLE
    assert f"\nBRAIN_TIER_A_LOCK_LABEL={MODELS_LOCK_TIER_A_LABEL}\n" in EXAMPLE
    labels = {ln.split("\t")[4] for ln in
              (REPO / "deploy/models.lock").read_text(encoding="utf-8").splitlines()
              if ln and not ln.startswith("#") and ln.count("\t") >= 4}
    assert MODELS_LOCK_TIER_A_LABEL in labels


def test_no_tools_md_section_the_archive_now_owns():
    stale = re.findall(r"docs/rules/tools\.md (?:T\d+|section \d+)", EXAMPLE)
    assert stale == [], stale
    assert (REPO / ARCHIVE).is_file()
    archive = (REPO / ARCHIVE).read_text(encoding="utf-8")
    for cite in ("T2", "T3", "section 7"):
        assert f"{ARCHIVE} {cite}" in EXAMPLE, cite
    assert "| T2 |" in archive and "| T3 |" in archive and "\n## 7. web" in archive
