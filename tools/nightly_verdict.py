#!/usr/bin/env python3
"""Brief 776: read a nightly's ONE machine verdict line.

`tools/nightly_receipt.sh` ends every run it does not abort with

    NIGHTLY-VERDICT result=<GREEN|RED|SKIPPED> date=<YYYY-MM-DD>
        gates=<g>:<exit>,... head=<sha|-> tree=<sha|-> failing=<id>,...|-

on one line (the human `NIGHTLY GREEN|RED|SKIPPED ...` line beside it is
unchanged). This is its parser, so a morning reader, a planner's script or a
test reads the verdict one way: `parse()` returns the fields, with `gates` a
{name: exit} dict and `failing` a list, or None when the text carries no such
line -- an absent verdict is never read as a green.

    tools/nightly_verdict.py <verdict.txt>
        prints `result=... gates=... failing=N` and exits 0 GREEN, 1 RED,
        3 SKIPPED, 2 no verdict line (a run that aborted or was killed).

Stdlib only.
"""
from __future__ import annotations

import re
import sys

PREFIX = "NIGHTLY-VERDICT "
RESULTS = ("GREEN", "RED", "SKIPPED")
_FIELD = re.compile(r"(\w+)=(\S*)")
REQUIRED = ("result", "date", "gates", "head", "tree", "failing")


class VerdictError(ValueError):
    """A NIGHTLY-VERDICT line that does not have the shape above."""


def parse_line(line: str) -> dict:
    if not line.startswith(PREFIX):
        raise VerdictError(f"not a verdict line: {line!r}")
    fields = dict(_FIELD.findall(line[len(PREFIX):]))
    missing = [k for k in REQUIRED if k not in fields]
    if missing:
        raise VerdictError(f"verdict line lacks {missing}: {line!r}")
    if fields["result"] not in RESULTS:
        raise VerdictError(f"result={fields['result']!r} is not one of {RESULTS}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields["date"]):
        raise VerdictError(f"date={fields['date']!r} is not YYYY-MM-DD")
    gates: dict[str, int] = {}
    if fields["gates"] not in ("", "-"):
        for part in fields["gates"].split(","):
            name, _, rc = part.rpartition(":")
            if not name or not rc.isdigit():
                raise VerdictError(f"gates entry {part!r} is not <gate>:<exit>")
            gates[name] = int(rc)
    failing = [] if fields["failing"] in ("", "-") else fields["failing"].split(",")
    out = dict(fields)
    out["gates"] = gates
    out["failing"] = failing
    if out["result"] == "GREEN" and (any(gates.values()) or failing):
        raise VerdictError(f"GREEN with a red gate or a failing id: {line!r}")
    if out["result"] == "RED" and gates and not any(gates.values()):
        raise VerdictError(f"RED with every gate at 0: {line!r}")
    return out


def parse(text: str) -> dict | None:
    """The LAST verdict line in `text`, parsed; None if there is none."""
    lines = [ln for ln in text.splitlines() if ln.startswith(PREFIX)]
    return parse_line(lines[-1]) if lines else None


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: nightly_verdict.py <verdict.txt>", file=sys.stderr)
        return 2
    try:
        with open(argv[0], encoding="utf-8") as fh:
            got = parse(fh.read())
    except (OSError, VerdictError) as exc:
        print(f"UNREADABLE: {exc}")
        return 2
    if got is None:
        print("NO VERDICT LINE: the run aborted or was killed before its end")
        return 2
    gates = ",".join(f"{k}:{v}" for k, v in got["gates"].items()) or "-"
    print(f"result={got['result']} date={got['date']} head={got['head']} "
          f"gates={gates} failing={len(got['failing'])}")
    return {"GREEN": 0, "RED": 1, "SKIPPED": 3}[got["result"]]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
