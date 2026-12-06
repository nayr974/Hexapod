#!/usr/bin/env python3
"""821: `tools/window_receipt.sh`'s serve-line read, from the END of the log.

`start_engine` read `docker logs --timestamps --tail 3000 <engine>`. Docker's
forward reader stops at a torn entry, so behind one (830's window,
2026-12-06T01:19:45Z) that read collapsed to the far side of the tear and the
receipt's end read "NOT A SERVE LINE ... rc=6" over an engine that had served.
This reads with `brain/src/brain/log_end.py`'s END WALK, loaded BY PATH the way
`tools/quiet_gate.py` loads it (836): the one file, not the `brain` package --
it imports the standard library alone, and
`tests/rules/test_836_the_quiet_gate_reads_past_a_torn_log.py` pins that.

    serve_line.py CONTAINER STARTED_AT [--timeout S]

prints ONE line of `key=value` words (no log text leaves this tool):

    serve=<raw stamp|-> reached=<yes|no> torn=<yes|no> depth=<N|-> entries=<N>
    oldest=<raw stamp|-> newest=<raw stamp|-> reads=<N> errors=<N> skipped=<N>

`serve` is the NEWEST `Application startup complete` line stamped at or after
STARTED_AT (an earlier one is a previous run's); `reached` is whether the walk
read back to STARTED_AT, so an absent serve line is MEASURED only when it is
`yes`. Stamps are printed as docker wrote them; they are compared as TIMES
here, never as text. Exit 0 with the line; 2 on bad arguments; 3 when the
reader cannot be loaded (the receipt then says UNMEASURABLE, with the reason).
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import os
import re
import subprocess
import sys
from typing import Any

SERVE_PATTERN = "Application startup complete"
LOG_END_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "brain", "src", "brain", "log_end.py")
_FOREVER = dt.datetime.max.replace(tzinfo=dt.UTC)


def load_log_end() -> Any:
    """`brain/src/brain/log_end.py` as a module, loaded by path (836's way)."""
    spec = importlib.util.spec_from_file_location("log_end_for_window_receipt",
                                                  LOG_END_PATH)
    if spec is None or spec.loader is None:      # pragma: no cover
        raise ImportError(LOG_END_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_started(text: str) -> dt.datetime:
    """docker's `.State.StartedAt` (nanoseconds) as a time."""
    trimmed = re.sub(r"(\.\d{6})\d+", r"\1", text.strip()).replace("Z", "+00:00")
    return dt.datetime.fromisoformat(trimmed)


def read(container: str, started: dt.datetime, timeout: float,
         log_end: Any) -> dict[str, Any]:
    def command(args: list[str]) -> str:
        p = subprocess.run(["docker", *args], capture_output=True, text=True,
                           errors="replace", timeout=timeout, check=False)
        if p.returncode != 0:
            raise RuntimeError(f"docker logs exit {p.returncode}")
        return p.stdout + p.stderr

    def serves(text: str) -> list[tuple[dt.datetime, str]]:
        window, _ = log_end.end_window(text, started, _FOREVER)
        out = []
        for line in window.split("\n"):
            if SERVE_PATTERN not in line:
                continue
            at = log_end.stamp_of(line)
            if at is not None and at >= started:
                out.append((at, line.split(" ", 1)[0]))
        return out

    walk = log_end.walk_end(command, container, started,
                            enough=lambda text: bool(serves(text)))
    got: dict[str, Any] = dict(
        serve="-", reached="yes" if walk["reached"] else "no",
        torn="yes" if walk["torn"] else "no",
        depth=walk["depth"] if walk["depth"] is not None else "-",
        entries=0, oldest="-", newest="-", reads=walk["reads"],
        errors=walk["errors"], skipped=0)
    text = walk["text"]
    if text is None:
        return got
    _, skipped = log_end.end_window(text, started, _FOREVER)
    stamped = [(at, line.split(" ", 1)[0]) for line in text.split("\n")
               if (at := log_end.stamp_of(line)) is not None]
    got.update(entries=sum(1 for line in text.split("\n") if line.strip()),
               skipped=skipped)
    if stamped:
        got.update(oldest=min(stamped)[1], newest=max(stamped)[1])
    found = serves(text)
    if found:
        got["serve"] = max(found)[1]
    return got


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("container")
    ap.add_argument("started")
    ap.add_argument("--timeout", type=float, default=60.0)
    args = ap.parse_args(argv)
    try:
        started = parse_started(args.started)
    except ValueError:
        print(f"serve_line: unparseable StartedAt {args.started!r}", file=sys.stderr)
        return 2
    try:
        log_end = load_log_end()
    except Exception as exc:  # noqa: BLE001 - a reader that cannot load is a reason
        print(f"serve_line: the shared log reader {LOG_END_PATH} could not be loaded:"
              f" {type(exc).__name__}", file=sys.stderr)
        return 3
    got = read(args.container, started, args.timeout, log_end)
    print(" ".join(f"{k}={v}" for k, v in got.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
