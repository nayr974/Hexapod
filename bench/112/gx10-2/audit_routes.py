#!/usr/bin/env python3
"""Task 112 B.4: does every console route have a test that would NOTICE?

**A route whose test has never failed is a route with no test.** This drives
that claim: for each route the handler in `api.py` is made to return `{}`
before doing anything, the contract suite is run, and the route is recorded
GUARDED only if something failed.

THE FIRST VERSION OF THIS HARNESS WAS WRONG AND SAID SO LOUDLY: it swapped
`route.endpoint` on the live app from a pytest fixture, which FastAPI does not
honour (the handler is captured when the route is built). It reported
`/api/overview` as having no test that noticed — a route whose tests assert
seven domain keys. Had that been believed it would have condemned the whole
suite. Mutating the SOURCE is verifiable: the same edit by hand fails three of
that route's own tests, which is how the fault was found.
"""
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
API = REPO / "brain/src/brain/console/api.py"
SUITE = REPO / "tests/contract"


def routes() -> list[tuple[str, str]]:
    src = (REPO / "tests/contract/test_console_api.py").read_text()
    m = re.search(r"CONTRACT_ROUTES: tuple\[tuple\[str, str\], \.\.\.\] = \((.*?)\n\)",
                  src, re.S)
    return re.findall(r'\("([A-Z]+)",\s*"([^"]+)"\)', m.group(1))


def break_handler(text: str, method: str, path: str) -> str | None:
    """Insert `return {}` as the first statement of the route's handler."""
    suffix = path[len("/api"):] or "/"
    verb = method.lower()
    pat = re.compile(
        r'(@router\.' + verb + r'\(\s*"' + re.escape(suffix) + r'"[^\n]*\n'
        r'(?:\s+[^\n]*\n)*?'                      # decorator continuation
        r'\s*(?:async )?def [^\n]*\n)', re.M)
    m = pat.search(text)
    if not m:
        return None
    head = m.group(1)
    indent = " " * (len(head) - len(head.rstrip("\n").split("\n")[-1].lstrip()) - 0)
    body_indent = re.match(r"\s*", head.rstrip("\n").split("\n")[-1]).group(0) + "    "
    return text[:m.end()] + f"{body_indent}return {{}}\n" + text[m.end():]


def drive(method: str, path: str, original: str) -> dict:
    broken = break_handler(original, method, path)
    if broken is None:
        return {"method": method, "path": path, "guarded": None,
                "note": "handler not found by the mutator"}
    API.write_text(broken)
    try:
        proc = subprocess.run(
            [str(REPO / ".venv/bin/python"), "-m", "pytest", str(SUITE),
             "-p", "no:warnings", "-q", "--tb=no"],
            cwd=REPO, capture_output=True, text=True, timeout=1800)
        out = proc.stdout + proc.stderr
        #: COUNT THE LINES, DO NOT PARSE THE SUMMARY. The first version
        #: regexed "(\d+) failed" out of the tail and found nothing even when
        #: four tests had failed -- it reported every route unguarded,
        #: including one whose tests assert seven domain keys. A harness that
        #: says "no test noticed" when four did would have condemned the whole
        #: suite. `FAILED `/`ERROR ` at line start is pytest's own anchored
        #: form and cannot be missed by where the summary happens to sit.
        names = [ln.split(" ")[1] for ln in out.splitlines()
                 if ln.startswith(("FAILED ", "ERROR "))]
        return {"method": method, "path": path, "failures": len(names),
                "guarded": bool(names), "first_failures": names[:4]}
    finally:
        API.write_text(original)


def main() -> None:
    only = set(sys.argv[1:]) or None
    original = API.read_text()
    results = []
    try:
        for method, path in routes():
            if only and path not in only:
                continue
            r = drive(method, path, original)
            results.append(r)
            if r["guarded"] is None:
                mark = "?? mutator could not reach it"
            elif r["guarded"]:
                mark = f"GUARDED ({r['failures']} failed)"
            else:
                mark = "*** NO TEST NOTICED ***"
            print(f"  {method:6s} {path:45s} {mark}", flush=True)
    finally:
        API.write_text(original)
    (REPO / "bench/112/gx10-2/route-audit.json").write_text(
        json.dumps(results, indent=2) + "\n")
    bad = [r for r in results if r["guarded"] is False]
    miss = [r for r in results if r["guarded"] is None]
    print(f"\n  guarded {sum(1 for r in results if r['guarded'])}/{len(results)}"
          f"   unnoticed {len(bad)}   unreachable {len(miss)}")


main()
