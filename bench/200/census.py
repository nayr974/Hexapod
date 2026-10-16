#!/usr/bin/env python3
"""Task 200: every hard counter, timer, cap and threshold in the mind.

**SITES BY AST, VALUES BY IMPORT.** A grep over `= [0-9]` would match a default
argument, a slice bound and a line of prose in a docstring; the AST asks the
question the runtime asks -- is this a module-level assignment of a number to a
NAME. And the value is read by importing the module, never re-parsed from the
source, because a constant's live value is the one after every knob that
touches it (`FIRST_CUT_MIN_CHARS = 0` was a live floor of 37).

It prints its DENOMINATORS -- files scanned, assignments seen, how many were
numeric -- before any table, so a scan pointed at nothing cannot read as a
clean one.

Read-only. Counts and names, never a subject or a payload.
"""
from __future__ import annotations

import ast
import importlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PACKAGES = [
    ("mind", ROOT / "mind/src/mind"),
    ("brain.mind_loop", ROOT / "brain/src/brain/mind_loop"),
    ("brain.social", ROOT / "brain/src/brain/social"),
]
for p in ("brain/src", "mind/src", "perception/src", "body/src"):
    sys.path.insert(0, str(ROOT / p))

#: The KINDS the brief asks for, decided by what the name says it governs.
#: Deliberately conservative: anything that does not match is reported as
#: `?` for a human to place, rather than silently binned.
def kind_of(name: str, value) -> str:
    n = name.upper()
    if n.endswith(("_CAP", "_MAX", "_LIMIT")) or "_PER_" in n or n.endswith("_BUDGET"):
        return "budget"
    if n.endswith(("_S", "_SEC", "_SECONDS", "_MS", "_D", "_DAYS", "_HALFLIFE",
                   "_HL", "_WINDOW", "_TTL", "_INTERVAL", "_COOLDOWN",
                   "_REFRACTORY", "_GAP")) or "CRON" in n or "HALFLIFE" in n:
        return "pace"
    if n.endswith(("_FLOOR", "_MIN", "_THRESHOLD", "_CEILING")) or "_MIN_" in n:
        return "door"
    if isinstance(value, bool):
        return "door"
    return "?"


def numbers(mod_name: str, path: pathlib.Path):
    tree = ast.parse(path.read_text())
    out = []
    for node in tree.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for t in targets:
            if not isinstance(t, ast.Name) or not t.id.isupper():
                continue
            out.append((t.id, node.lineno))
    return out


def main() -> int:
    files = assigns = numeric = 0
    rows = []
    for pkg, d in PACKAGES:
        for path in sorted(d.glob("*.py")):
            if path.name == "__init__.py":
                continue
            files += 1
            mod_name = f"{pkg}.{path.stem}"
            try:
                mod = importlib.import_module(mod_name)
            except Exception as exc:  # noqa: BLE001
                print(f"  SKIP {mod_name}: {type(exc).__name__}: {exc}")
                continue
            for name, line in numbers(mod_name, path):
                assigns += 1
                value = getattr(mod, name, None)
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    continue
                numeric += 1
                rel = path.relative_to(ROOT)
                rows.append((kind_of(name, value), str(rel), line, name, value))

    print(f"DENOMINATORS: {files} file(s) scanned, {assigns} upper-case "
          f"module-level assignment(s), {numeric} numeric")
    print()
    for kind in ("door", "budget", "pace", "?"):
        sel = [r for r in rows if r[0] == kind]
        print(f"=== {kind.upper()}  ({len(sel)}) ===")
        for _k, rel, line, name, value in sorted(sel, key=lambda r: (r[1], r[2])):
            print(f"  {rel}:{line}  {name} = {value!r}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
