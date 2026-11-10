#!/usr/bin/env python3
"""The live engine's container name, read from the brain's pin. Brief 399.

THE ONE SOURCE. Every script and unit that names the robot's live inference
engine reads it from `BRAIN_ENGINE_CONTAINER` in the brain's own env file
(`$BRAIN_ENV_FILE`, else `~/.config/hexapod/brain.env`, the file
`deploy/brain.service`'s `EnvironmentFile=` reads), never from a literal. 395
phase P is why: three tools spelled the Qwen container's name, so after a swap
a FULL receipt would have stopped nothing and its guard would have started the
old engine beside the new one, two engines on one box.

THE PARSER DOES NOT EXECUTE AND READS ONE NAME. The file holds secrets. This
reads the one key, by name, in the shape `tools/quiet_gate.py`'s
`read_env_file_key` and `deploy/wait-engine.sh` read a key (optional leading
whitespace, `KEY=value`, the LAST assignment wins, one layer of matching quotes
off, no interpolation). No other key's value and no line of the file is ever
printed; a diagnostic carries the path, the key name and counts.

THE LOCK IS THE FALLBACK, NOT A DEFAULT (427 (a)). When the env file is
readable and has no `BRAIN_ENGINE_CONTAINER=` line, the name is the container
column (the eighth) of `deploy/models.lock`'s lines whose label is exactly
`BRAIN_TIER_A_LOCK_LABEL` (read from the same file the same way; default
`tier-a`) -- the column the brain falls back to. An unreadable env file is
still a refusal: it is not a box that declared nothing.

THREE OUTCOMES, AND NO DEFAULT NAME:
  exit 0  the pin (or, with no pin line, the lock) names a container; the name
          is the one line on stdout.
  exit 4  the pin is present and EMPTY: the brain's own meaning ("Empty
          disables the Docker read", `deploy/brain.env.example`), i.e. this box
          declares no engine. Nothing on stdout.
  exit 2  REFUSED: the file is unreadable, it has no `BRAIN_ENGINE_CONTAINER=`
          line and the lock names no container, or the value is not a
          container name. Nothing on stdout; the
          reason on stderr. A caller that gets 2 refuses to run.

Usage: tools/engine_pin.py [--env-file PATH] [--lock PATH]
"""
from __future__ import annotations

import argparse
import os
import re
import sys

KEY = "BRAIN_ENGINE_CONTAINER"
LABEL_KEY = "BRAIN_TIER_A_LOCK_LABEL"
DEFAULT_LABEL = "tier-a"
DEFAULT_BRAIN_ENV_FILE = "~/.config/hexapod/brain.env"
DEFAULT_LOCK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "deploy", "models.lock")
#: Docker's own rule for a container name.
NAME_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")

OK, REFUSED, DECLARED_NONE = 0, 2, 4


def default_env_file() -> str:
    return os.environ.get("BRAIN_ENV_FILE") or os.path.expanduser(DEFAULT_BRAIN_ENV_FILE)


def _unquote(value: str) -> str:
    for q in ('"', "'"):
        if len(value) >= 2 and value.startswith(q) and value.endswith(q):
            return value[1:-1]
    return value


def _last(lines: list[str], key: str) -> tuple[str | None, int]:
    """The last `key=` assignment's value, one layer of quotes off, and the count."""
    prefix = f"{key}="
    value, hits = None, 0
    for raw in lines:
        stripped = raw.lstrip(" \t")
        if stripped.startswith(prefix):
            hits += 1
            value = _unquote(stripped[len(prefix):].strip())
    return value, hits


def read_lock(lock_path: str, label: str) -> tuple[str | None, str]:
    """427 (a): `(name, detail)` from the lock's container column for `label`."""
    try:
        with open(lock_path, encoding="utf-8", errors="replace") as fh:
            rows = [ln.split("\t") for ln in fh.read().splitlines()
                    if ln and not ln.startswith("#")]
    except OSError as exc:
        return None, f"{lock_path}: UNREADABLE ({type(exc).__name__})"
    names = {r[7].strip() for r in rows if len(r) > 7 and r[4] == label and r[7].strip()}
    if len(names) != 1:
        return None, f"{lock_path}: {len(names)} container name(s) on label {label!r} lines"
    (name,) = names
    if not NAME_RE.fullmatch(name):
        return None, f"{lock_path}: label {label!r}'s container is not a container name"
    return name, f"{lock_path}: label {label!r} container {name}"


def read_pin(path: str, lock_path: str | None = None) -> tuple[int, str | None, str]:
    """`(outcome, name, detail)`. `detail` never carries a value but the pin's."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        return REFUSED, None, f"{path}: UNREADABLE ({type(exc).__name__})"
    value, hits = _last(lines, KEY)
    if hits == 0:
        label = _last(lines, LABEL_KEY)[0] or DEFAULT_LABEL
        name, lock_detail = read_lock(lock_path or DEFAULT_LOCK, label)
        if name is None:
            return REFUSED, None, (f"{path}: no {KEY}= line in {len(lines)} lines, "
                                   f"and {lock_detail}")
        return OK, name, f"{path}: no {KEY}= line; {lock_detail}"
    if not value:
        return DECLARED_NONE, None, (f"{path}: {KEY}= is EMPTY ({hits} assignment(s)): "
                                     "this box declares no engine")
    if not NAME_RE.fullmatch(value):
        return REFUSED, None, f"{path}: {KEY} is not a container name ({len(value)} chars)"
    return OK, value, f"{path}: {KEY}={value}, the last of {hits} assignment(s)"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--env-file", default=None,
                   help="the brain's env file; default $BRAIN_ENV_FILE, else "
                        f"{DEFAULT_BRAIN_ENV_FILE}")
    p.add_argument("--lock", default=None,
                   help=f"the models lock the fallback reads; default {DEFAULT_LOCK}")
    args = p.parse_args(argv)
    outcome, name, detail = read_pin(args.env_file or default_env_file(), args.lock)
    if outcome == OK:
        print(name)
    elif outcome == REFUSED:
        print(f"engine_pin: REFUSED -- {detail}; no engine name is assumed", file=sys.stderr)
    else:
        print(f"engine_pin: {detail}", file=sys.stderr)
    return outcome


if __name__ == "__main__":
    raise SystemExit(main())
