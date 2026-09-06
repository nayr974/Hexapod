"""The static bootstrap files: the head of the stable prefix.

`docs/rules/brain-core.md` section 8, "Static bootstrap order": ``AGENTS,
SOUL, TOOLS, IDENTITY, USER, HEARTBEAT, BOOTSTRAP, MEMORY``, port note
"verbatim order; drop the OpenClaw wrapper text". The order is carried whole
and the loader takes the files that exist, so `prompts/` holding only the
first five (task 08) needs no second list.

Two rule port-notes are honoured here rather than the RRRobot values:

* the ``# Project Context`` wrapper is dropped (rule: "drop"); the per-file
  ``## NAME.md`` header is kept, so a file's own text is still attributable
  inside the prompt;
* the 150,000-char total cap is kept only as a runaway guard. The real
  budget is tokens, and it is spent by `align.PrefixAligner`
  (REWRITE-PLAN 6.1: "the stable prefix must end on a block boundary").
"""

from __future__ import annotations

import dataclasses
import pathlib

ORDER = ("AGENTS", "SOUL", "TOOLS", "IDENTITY", "USER", "HEARTBEAT", "BOOTSTRAP", "MEMORY")

# Per-session-type filter, rules section 8. Only `main` is used this slice;
# the other two arrive with the inner voice and the scheduler.
FILTERS = {
    "main": set(ORDER),
    "cron": {"AGENTS", "TOOLS", "SOUL", "IDENTITY", "USER"},
    "subagent": {"AGENTS", "TOOLS"},
}

MAX_TOTAL_CHARS = 150_000


@dataclasses.dataclass(frozen=True)
class BootstrapFile:
    """One loaded bootstrap file, in prompt order."""

    name: str
    path: pathlib.Path
    text: str


def load_bootstrap(root: str | pathlib.Path, session_type: str = "main",
                   *, max_total: int = MAX_TOTAL_CHARS) -> list[BootstrapFile]:
    """The bootstrap files under `root`, in ORDER, skipping the absent ones."""
    ws = pathlib.Path(root)
    allow = FILTERS.get(session_type, FILTERS["main"])
    out: list[BootstrapFile] = []
    total = 0
    for name in ORDER:
        if name not in allow:
            continue
        path = ws / f"{name}.md"
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if not text.strip():
            continue
        remaining = max_total - total
        if remaining <= 0:
            break
        text = text[:remaining]
        total += len(text)
        out.append(BootstrapFile(name=name, path=path, text=text))
    return out


def render_bootstrap(files: list[BootstrapFile]) -> str:
    """The bootstrap files as one system-message body."""
    return "\n\n".join(f"## {f.name}.md\n{f.text.strip()}" for f in files)
