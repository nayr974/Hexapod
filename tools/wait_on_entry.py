#!/usr/bin/env python3
"""A process found by its ENTRY POINT, never by a pattern over a command line.

**`tools/wait_on.sh` NO LONGER CALLS THIS (brief 537)**: a box-wide lookup by
name is a listing, and `wait_on.sh pid pytest` waited on other worktrees'
suites through it. `pid` takes a number only. This module stays for its two
readers in `tests/test_wait_on.py` (`is_entry`, `ancestors`).

Brief 345, and the reason is two processes still stranded on gx10-2 tonight:
both are `pgrep -f pytest` waiters written by earlier agents, and **`pgrep -f`
matches the searcher's own command line**, which contains the pattern by
construction. Each of those waiters is its own subject. Neither can ever
release. The same shape left another agent's waiter counting live `gates*`
units with itself among them.

So the subject is named instead of matched:

  * `ps -eo pid=,args=` is read ONCE and parsed HERE, in python, so the
    comparison is against argv's own fields and not against a string that the
    reader's own argv satisfies;
  * a match is `basename(argv[0]) == <entry>` or the `-m <entry>` form
    (`python -m pytest`), which is what "entry point" means for the two
    callers this serves (`pytest`, `uv`);
  * THIS process and EVERY ANCESTOR OF IT are excluded by pid, read from
    `/proc/<pid>/stat`, because a wait on your own tree ends after you do.

It prints nothing it did not observe: each matching line is `<pid> <args>`,
one per line, and the exit code is the answer.

USAGE
    tools/wait_on_entry.py <entry-point>

    0  at least one process has that entry point (printed, one per line)
    1  none does (self and ancestors excluded)
    2  the process table could not be read -- NEVER reported as "none"
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

#: How far the ancestor walk goes before it calls the chain unreadable. A pid
#: namespace bottoms out at 1 or 0; the bound exists so a cycle in a crafted
#: `/proc` cannot hang a wait.
MAX_ANCESTORS = 64


def ancestors(pid: int) -> set[int]:
    """`pid` and every ancestor of it, by `/proc/<pid>/stat`'s ppid field.

    **FIELD 4 IS READ FROM THE RIGHT OF THE COMMAND NAME**, because a process
    whose comm contains a space or a parenthesis -- `(sd-pam)`, or any name a
    caller chose -- shifts every field a naive `split()` would index. The comm
    is parenthesised, so the text after the LAST `)` is the rest of the record
    and ppid is its second word.
    """
    seen: set[int] = set()
    cur = pid
    for _ in range(MAX_ANCESTORS):
        if cur <= 0 or cur in seen:
            break
        seen.add(cur)
        try:
            record = Path(f"/proc/{cur}/stat").read_text()
        except OSError:
            break
        tail = record.rpartition(")")[2].split()
        if len(tail) < 2 or not tail[1].lstrip("-").isdigit():
            break
        cur = int(tail[1])
    return seen


def is_entry(args: str, entry: str) -> bool:
    """Does this argv's ENTRY POINT equal `entry`?

    Two forms and no others, each a field of argv rather than a substring of
    the line: the basename of argv[0] (`.../bin/pytest`), and the module of a
    `-m` invocation (`python -m pytest`). A `pgrep -f pytest` would also match
    `grep pytest`, `vim test_pytest.py` and ITSELF; none of those three is a
    pytest run, and the middle one is somebody's editor.
    """
    argv = args.split()
    if not argv:
        return False
    if os.path.basename(argv[0]) == entry:
        return True
    for i, tok in enumerate(argv[1:], start=1):
        if tok == "-m" and i + 1 < len(argv):
            return argv[i + 1] == entry
        #: `-m<module>`, which python accepts joined.
        if tok.startswith("-m") and len(tok) > 2:
            return tok[2:] == entry
    return False


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or not args[0]:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        print("usage: tools/wait_on_entry.py <entry-point>", file=sys.stderr)
        return 2
    entry = args[0]
    #: **THE READ IS ITS OWN CALL AND ITS EXIT IS READ ON THE NEXT LINE.** A
    #: `ps | grep` here would be the fault this file exists to end, with the
    #: fault's own name on the file.
    ps = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True)
    if ps.returncode != 0:
        print(f"ps -eo pid=,args= exited {ps.returncode}: "
              f"{ps.stderr.strip()[:160] or 'no output'}", file=sys.stderr)
        return 2
    mine = ancestors(os.getpid())
    hits = []
    for line in ps.stdout.splitlines():
        head, _, rest = line.strip().partition(" ")
        if not head.isdigit():
            continue
        pid = int(head)
        if pid in mine:
            continue
        if is_entry(rest, entry):
            hits.append(f"{pid} {rest}")
    if not hits:
        return 1
    print("\n".join(hits))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
