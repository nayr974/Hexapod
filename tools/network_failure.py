#!/usr/bin/env python3
"""Did this stage die on the NETWORK, read from the stage's own log? Brief 647.

THE INCIDENT. gx10-1's Wi-Fi uplink dropped for two hours under a FULL gate
(gates638c2). `make test-overlay` died with `uv` failing to fetch
`https://pypi.org/simple/opencv-python-headless/` ("dns error ... Temporary
failure in name resolution"); the body-wheel test died the same way fetching
`hatchling` for build isolation in `test-orders` and every `test-clock` offset;
and `make test-clock` then called that wheel test "1 CALENDAR FINDING(S): a
literal the clock has walked past". Three reds, none of them the change's.

The gates now resolve OFFLINE from the uv cache (`make uv-cache-check` refuses
a missing piece in the gate's first seconds), so this is the second line: a
stage that still dies on name resolution or an unreachable index is LABELLED
NETWORK. It stays a failure -- nothing here retries, waits or picks a mirror --
but nobody reads it as a test or a calendar finding.

ATTRIBUTED PER FAILURE, NOT PER LOG. A pytest log that names failing tests is
NETWORK only when EVERY failing test's own failure section carries the
evidence: one dns line anywhere in a 2 MB `test-orders.log` must not relabel a
real red beside it. A log with no failing test named (uv died before pytest
started, as `test-overlay` did) is NETWORK when the evidence is in it at all.

Stdlib only: `four_gates.sh` runs it under the system `python3`, and
`tools/pytest_clock_shift.py` loads it by path.

Usage: network_failure.py <log>            exit 0 NETWORK, 1 not, 2 unreadable
       network_failure.py --clock <log>    the same question of `make test-clock`'s
                                           own output (the per-offset verdicts)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

#: What uv (reqwest), pip, urllib and getaddrinfo print when the box cannot
#: reach an index. Each is a NAME-RESOLUTION or CONNECT-TO-INDEX failure;
#: a bare "Connection refused" is deliberately absent, because the suite talks
#: to local ports and a refused local port is a real test failure.
PATTERNS = (
    r"dns error",
    r"Temporary failure in name resolution",
    r"failed to lookup address",
    r"Name or service not known",
    r"No address associated with hostname",
    r"getaddrinfo failed",
    r"Network is unreachable",
    r"error sending request for url \(https?://",
    r"Failed to fetch: `https?://",
)
EVIDENCE = re.compile("|".join(PATTERNS))

_FAILED = re.compile(r"^(?:FAILED|ERROR) (\S+)")
_HEADER = re.compile(r"^_{3,} (.+?) _{3,}$")
_TB_LINE = re.compile(r"^(\S+?\.py):\d+: ")
_SECTION_END = re.compile(r"^={3,} (?:short test summary|warnings summary|\d+ )")


def _sections(text: str) -> list[tuple[str, str]]:
    """(key, body) per failure section, in both shapes the gates write.

    Long tracebacks (`make test`, `test-orders`): a `____ name ____` header
    opens each section, keyed by the header. `--tb=line` (`test-clock`): each
    section ENDS at its `<path>:<lineno>: ` line, keyed by that path.
    """
    out: list[tuple[str, str]] = []
    key, body, inside = "", [], False
    for line in text.splitlines():
        if re.match(r"^={3,} (?:FAILURES|ERRORS) ={3,}$", line):
            inside, key, body = True, "", []
            continue
        if not inside:
            continue
        if _SECTION_END.match(line):
            if key or body:
                out.append((key, "\n".join(body)))
            inside, key, body = False, "", []
            continue
        head = _HEADER.match(line)
        if head:
            if key or body:
                out.append((key, "\n".join(body)))
            key, body = head.group(1), []
            continue
        body.append(line)
        tb = _TB_LINE.match(line)
        if tb and not key:
            out.append((tb.group(1), "\n".join(body)))
            body = []
    if inside and (key or body):
        out.append((key, "\n".join(body)))
    return out


def _is_network_failure(nodeid: str, sections: list[tuple[str, str]]) -> bool:
    path = nodeid.split("::", 1)[0]
    func = nodeid.rsplit("::", 1)[-1].split("[", 1)[0]
    for key, body in sections:
        mine = (func and func in key) or key == path or key.endswith("/" + path)
        if mine and EVIDENCE.search(body):
            return True
    return False


def classify(text: str) -> tuple[bool, list[str], str]:
    """(network?, the failing nodeids that died on the network, an evidence line).

    `network?` is True only when the evidence covers every failure the log
    names, or the log names none and carries the evidence at all.
    """
    hit = EVIDENCE.search(text)
    evidence = ""
    if hit:
        start = text.rfind("\n", 0, hit.start()) + 1
        end = text.find("\n", hit.end())
        evidence = text[start:end if end != -1 else len(text)].strip()
    failed = sorted({m.group(1) for m in map(_FAILED.match, text.splitlines()) if m})
    if not failed:
        return bool(hit), [], evidence
    sections = _sections(text)
    net = [n for n in failed if _is_network_failure(n, sections)]
    return (bool(net) and len(net) == len(failed)), net, evidence


#: `make test-clock`'s own output: the verdict lines `pytest_clock_shift.py
#: --check` prints per offset. NETWORK when at least one offset reported a
#: network failure and NO offset reported anything else.
CLOCK_NETWORK = "NETWORK FAILURE(S)"
CLOCK_OTHER = ("CALENDAR FINDING", "no longer fail", "did NOT re-derive")


def classify_clock(text: str) -> bool:
    return CLOCK_NETWORK in text and not any(w in text for w in CLOCK_OTHER)


def _main(argv: list[str]) -> int:
    clock = bool(argv) and argv[0] == "--clock"
    if clock:
        argv = argv[1:]
    if len(argv) != 1:
        print(__doc__.rsplit("Usage:", 1)[1].strip(), file=sys.stderr)
        return 2
    try:
        text = Path(argv[0]).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"network: UNREAD ({exc})")
        return 2
    if clock:
        if classify_clock(text):
            print("network: NETWORK -- every offset's finding is a network failure "
                  "(pytest_clock_shift's verdict), not a calendar finding")
            return 0
        print("network: not a network failure (the clock verdict names something else)")
        return 1
    net, nodes, evidence = classify(text)
    if net:
        what = (f"{len(nodes)} of {len(nodes)} failing test(s)" if nodes
                else "the stage, before any test ran")
        print(f"network: NETWORK -- {what} died on name resolution or an "
              f"unreachable index: {evidence}")
        return 0
    if nodes:
        print(f"network: not a network failure ({len(nodes)} failing test(s) "
              f"carry network evidence, but not every failure does)")
    else:
        print("network: not a network failure (no name-resolution or index "
              "evidence in the log)")
    return 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
