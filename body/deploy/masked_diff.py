#!/usr/bin/env python3
"""A unified diff of two .env files with every secret value masked.

Task 09 Part A.2 requires the masking to hold "everywhere: diff, logs,
results". A plain `diff -u` does not qualify: its three lines of context
print neighbouring keys in full, and on the robot's file the line directly
under CORTEX_WS_URL is CORTEX_AUTH_TOKEN. This tool masks the value of any
KEY|TOKEN|SECRET|PASSWORD line in context, added and removed lines alike,
before the diff text is produced.

    python3 body/deploy/masked_diff.py OLD NEW
"""

from __future__ import annotations

import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import KEY_RE, mask, split_value  # noqa: E402


def masked_lines(path: Path) -> list[str]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        m = KEY_RE.match(line.strip())
        shown_line = line
        if m and not m.group("hash"):
            key = m.group("key")
            value, comment = split_value(m.group("value"))
            shown = mask(key, value)
            if shown != value:
                shown_line = (f"{key}={shown}"
                              + (f"  {comment}" if comment else "") + "\n")
        out.append(shown_line)
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write("usage: masked_diff.py OLD NEW\n")
        return 2
    old, new = Path(argv[1]), Path(argv[2])
    diff = difflib.unified_diff(masked_lines(old), masked_lines(new),
                                fromfile=str(old), tofile=str(new), n=3)
    text = "".join(diff)
    sys.stdout.write(text)
    return 1 if text else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
